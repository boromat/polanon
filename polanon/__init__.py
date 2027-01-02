"""polanon: reversible PII anonymization for LLM calls, Polish-first. Zero web/DB dependencies.

This package is deliberately self-contained, so it can be dropped into any project: a CLI tool, a
LangChain callback, an MCP server, an Open WebUI filter. It imports no web or database framework,
and nothing from the hub built on it (enforced by tests/test_layering.py).

Public API (stable):

    from polanon import mask

    result = mask("Jan Kowalski, PESEL 50810112354", with_ner=False)   # one text, the defaults
    result.restore("Dzień dobry <OSOBA_1>")                            # "Dzień dobry Jan Kowalski"

    from polanon import Anonymizer, default_guards                     # settings of your own

    anonymizer = Anonymizer(default_guards(with_ner=False))
    result = anonymizer.anonymize_sync("Jan Kowalski, PESEL 50810112354")  # or: await .anonymize()
    result.anonymized        # "<OSOBA_1>, PESEL <PESEL_1>"
    result.mapping           # {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": "50810112354"}
    Anonymizer.restore("Dzień dobry <OSOBA_1>", result.mapping)   # original back in the answer
    restorer = Anonymizer.stream_restorer(result.mapping)         # for token-by-token streams

    turn = anonymizer.turn(known=["Klub Orlik"])   # one call: history, question, tool results
    messages = turn.mask_messages(history)         # Anthropic or OpenAI messages, one mapping
    turn.mask_data(tool_result)                    # MaskingUnavailableError: send nothing
    turn.restore_data(tool_input), turn.restore(answer), turn.stream_restorer()

Runtime dependencies of the core: the standard library only. `NerGuard` needs spaCy and a language
model, the remote judges need httpx, and both are imported lazily so neither is required to mask
identifiers.
"""

import importlib.util
import threading
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, cast

from polanon._detection import custom_type_problem, entity_types, guard_list
from polanon._remembered import HasCacheTexts, RulesMemory
from polanon.allowlist import WELL_KNOWN_NAMES, Allowlist, allowlist_of
from polanon.guards.base import Guard
from polanon.guards.company_pl import CompanyGuard
from polanon.guards.denylist import DenylistGuard
from polanon.guards.international import InternationalGuard
from polanon.guards.names_pl import PersonNameGuard
from polanon.guards.recognizers_pl import RegexGuard
from polanon.guards.secrets import SecretsGuard
from polanon.index import (
    InMemoryMappingStore,
    MappingStore,
    MaskedChunks,
    StoredValue,
    index_chunks,
    mask_chunks,
    mask_query,
    stored_mapping,
    tokens_in,
)
from polanon.institutions import Institutions, check_institutions
from polanon.judge.base import Judge, JudgeError, JudgeFinding
from polanon.judge.mock import MockJudge
from polanon.leaks import leaked_tokens
from polanon.output_sweep import SweepReport, sweep
from polanon.pipeline import _anonymize_stage1, anonymize, mask_known_values
from polanon.policy import (
    CASED_TOKEN_PATTERN,
    ENTITY_TYPES,
    TOKEN_PATTERN,
    Mode,
    check_mode,
    token_for,
)
from polanon.pseudonyms import PseudonymCollisionError, Pseudonyms
from polanon.stream_restore import StreamRestorer, restored
from polanon.turn import MaskedTurn, UnknownBlocks, token_instructions
from polanon.types import (
    AnonymizationResult,
    JudgeFallback,
    JudgeNotRunError,
    MaskingUnavailableError,
    NerModelUnavailableError,
    Span,
    as_path,
    check_cache_texts,
    check_flag,
    check_mapping,
    check_text,
    check_texts,
    merge_spans,
)

if TYPE_CHECKING:
    from polanon.docs import BlackoutResult, RestoredFile, TextFormat

__all__ = [
    "CASED_TOKEN_PATTERN",
    "DEFAULT_ENABLED",
    "ENTITY_TYPES",
    "TOKEN_PATTERN",
    "WELL_KNOWN_NAMES",
    "Allowlist",
    "AnonymizationResult",
    "Anonymizer",
    "CompanyGuard",
    "DenylistGuard",
    "Guard",
    "InMemoryMappingStore",
    "Institutions",
    "InternationalGuard",
    "Judge",
    "JudgeError",
    "JudgeFallback",
    "JudgeFinding",
    "MappingStore",
    "MaskedChunks",
    "MaskedTurn",
    "MaskingUnavailableError",
    "MockJudge",
    "Mode",
    "NerModelUnavailableError",
    "PersonNameGuard",
    "PseudonymCollisionError",
    "Pseudonyms",
    "RegexGuard",
    "SecretsGuard",
    "Span",
    "StoredValue",
    "StreamRestorer",
    "SweepReport",
    "UnknownBlocks",
    "arbiter_available",
    "default_guards",
    "leaked_tokens",
    "mask",
    "mask_known_values",
    "merge_spans",
    "ner_available",
    "restore",
    "stored_mapping",
    "sweep",
    "token_for",
    "token_instructions",
    "tokens_in",
]

__version__ = "0.7.1"

#: The modules to import from besides this one; the names of the others may change.
_PUBLIC_MODULES = ("docs", "gateway", "integrations", "judge", "keyfile", "policy", "report")


def __dir__() -> list[str]:
    """List the public names, for completion and ``dir()``: not what this file itself imports."""
    public = {*__all__, *_PUBLIC_MODULES}
    return sorted(name for name in globals() if name in public or name.startswith("__"))


#: The entity types an Anonymizer masks unless told otherwise: every built-in type except
#: DATE and BUSINESS_DOCUMENT.
#: A date rarely identifies anyone on its own, and masking every deadline and invoice date leaves
#: the model unable to answer the question the text was sent with. The same goes for the number of
#: an invoice or an order, which names nobody. Add either back with ``DEFAULT_ENABLED | {"DATE"}``.
DEFAULT_ENABLED = frozenset(ENTITY_TYPES) - {"DATE", "BUSINESS_DOCUMENT"}


def _masked_by_default(guards: Iterable[Guard]) -> frozenset[str]:
    """What an Anonymizer of `guards` masks unless told otherwise.

    :data:`DEFAULT_ENABLED` and the custom types the guards declare in ``Guard.entity_types``. The
    command line's ``--skip`` takes types away from this, never from every type, so a type off by
    default, such as DATE, stays off, and a custom guard's type stays on.
    """
    return DEFAULT_ENABLED.union(*(guard.entity_types for guard in guards))


#: The guards that read nothing but the text and the entity types.
_RULES = (RegexGuard, SecretsGuard, CompanyGuard, PersonNameGuard, InternationalGuard)

_ARBITER_INSTALL = (
    'pip install "polanon[arbiter]", python -m spacy download pl_core_news_md, then export '
    "FastPDN once with python -m polanon.fastpdn; or call default_guards() without arbiter=True"
)

_NER_INSTALL = (
    'pip install "polanon[ner]", then python -m spacy download {model}; '
    "or call default_guards(with_ner=False) to mask with the rules alone"
)


def default_guards(
    *,
    denylist: Iterable[str] = (),
    with_ner: bool = True,
    spacy_model: str | Path = "pl_core_news_md",
    mode: Mode = "normal",
    ml_filter: bool = True,
    arbiter: bool = False,
    fastpdn_dir: str | Path | None = None,
    cache_texts: int = 20_000,
) -> list[Guard]:
    """Guards in recommended order. NER guard is imported lazily because spaCy is heavy/optional.

    The Polish rules come first, so where a Polish and a foreign rule read the same characters —
    a "PL" VAT number is also a NIP — the checksum-validated Polish reading keeps its label.

    Args:
        denylist: terms that must always be masked, as a list.
        with_ner: add the spaCy guard for places and the names no rule can see.
        spacy_model: the installed spaCy model's package name (underscores or hyphens), or a
            model directory. The directory must contain meta.json and config.cfg; the pipeline
            itself loads on first use.
        mode: how much of what the spaCy model reads as a name is masked. "normal" leaves out
            what it reads as a name in English prose, code and identifiers, where nearly all of
            it is ordinary words, at the price of a name opening an English sentence or a place
            typed in lowercase; "paranoid" masks all of it, and many more words of an agent's
            English become tokens. The rules are the same in both, so without the model the
            mode changes nothing.
        ml_filter: let the ML filter, a logistic regression, drop more of what the spaCy model
            reads as a name in the normal mode, weighing the span, its words and what the rules
            found; see :class:`polanon.guards.ner.NerGuard`. On by default; False leaves the
            decision to the hand-written filters alone.
        arbiter: read the Polish lines with FastPDN too, CLARIN-PL's transformer, and let the
            arbiter decide between it and the spaCy model; see :mod:`polanon.guards.arbiter`. It
            masks more people and places and fewer words that name nobody, for about 1.15 times
            the time on an agent's calls, and a person or a place the spaCy guard masks always
            stays masked. Off by default; it needs ``pip install "polanon[arbiter]"`` and FastPDN
            exported once with ``python -m polanon.fastpdn``, and it reads with
            ``pl_core_news_md`` in the normal mode, with the ML filter.
        fastpdn_dir: where FastPDN was exported, for the arbiter; ~/.cache/polanon/fastpdn by
            default.
        cache_texts: how many texts the spaCy guard, or the arbiter, remembers what it found in, by
            a keyed digest and never as written, so a chat's history is not read again with every
            call. The rules beside it remember as many. 0 remembers nothing: for a service whose
            users share one Anonymizer, where the time a text takes tells whether another sent the
            same one. Without the language model nothing is remembered, whatever the number.

    Raises:
        TypeError: when `denylist` is no list of texts, such as None, or a single string, which
            would be read letter by letter, and for a switch, such as `with_ner`, that is None, a
            text or anything else than True or False.
        ValueError: for a mode that is neither "normal" nor "paranoid", and for the arbiter
            without the spaCy model, in the paranoid mode, without the ML filter or with another
            spaCy model.
        NerModelUnavailableError: when `with_ner` is on and spaCy or the model is not installed.
            It is raised here rather than on the first text to mask, with the command that fixes
            it, and it is both a ModuleNotFoundError and a MaskingUnavailableError.
            Also raised for a model directory without `meta.json` or `config.cfg`, and with
            `arbiter` on when onnxruntime, tokenizers or the export of FastPDN is missing.
    """
    # None is refused, not read as empty: a setting that failed to load would leave its names in
    # clear.
    denylist = check_texts("denylist", denylist, one="term")
    check_mode(mode)
    check_flag("with_ner", with_ner)
    check_flag("arbiter", arbiter)
    check_flag("ml_filter", ml_filter)
    check_cache_texts(cache_texts)
    guards: list[Guard] = [
        RegexGuard(),
        SecretsGuard(),
        CompanyGuard(),
        PersonNameGuard(),
        InternationalGuard(),
        DenylistGuard(list(denylist)),
    ]
    if arbiter:
        _check_arbiter(with_ner=with_ner, spacy_model=spacy_model, mode=mode, ml_filter=ml_filter)
    if with_ner:
        try:
            _require_spacy(spacy_model)
            if arbiter:
                _require_arbiter(fastpdn_dir)
        except ModuleNotFoundError as exc:
            raise NerModelUnavailableError(str(exc)) from None
        if arbiter:
            from polanon.guards.arbiter import ArbiterGuard

            guards.append(ArbiterGuard(fastpdn_dir, cache_texts=cache_texts))
        else:
            from polanon.guards.ner import NerGuard

            guards.append(
                NerGuard(
                    spacy_model=spacy_model,
                    cache_texts=cache_texts,
                    mode=mode,
                    ml_filter=ml_filter,
                )
            )
        _remember_rules(guards, cast("HasCacheTexts", guards[-1]))
    return guards


def _remember_rules(guards: list[Guard], limit: HasCacheTexts) -> None:
    """Let the built-in guards of rules remember what they find in as many texts as `limit` says.

    The denylist is left out: its terms are its own, and looking for them costs next to nothing.
    """
    memory = RulesMemory(limit)
    for guard in guards:
        if type(guard) in _RULES:
            guard._memory = memory


def _check_arbiter(*, with_ner: bool, spacy_model: str | Path, mode: Mode, ml_filter: bool) -> None:
    """Refuse settings the arbiter was not fitted for, rather than mask otherwise than measured."""
    from polanon.guards.ner import _model_reference

    if not with_ner:
        raise ValueError("the arbiter reads with the spaCy model: pass with_ner=True")
    if mode != "normal":
        raise ValueError('the arbiter decides in the normal mode: pass mode="normal"')
    if not ml_filter:
        raise ValueError("the arbiter keeps every name the ML filter keeps: leave ml_filter on")
    if _model_reference(spacy_model) != "pl_core_news_md":
        raise ValueError(f"the arbiter was fitted with pl_core_news_md, not {spacy_model!r}")


def _require_arbiter(fastpdn_dir: str | Path | None) -> None:
    """Fail now, with the commands that fix it, instead of on the first text to mask."""
    from polanon.guards._fastpdn import DEFAULT_DIRECTORY, missing_files

    for package in ("onnxruntime", "tokenizers"):
        if importlib.util.find_spec(package) is None:
            raise ModuleNotFoundError(f"the arbiter needs {package}: {_ARBITER_INSTALL}")
    directory = (
        as_path("fastpdn_dir", fastpdn_dir) if fastpdn_dir is not None else DEFAULT_DIRECTORY
    )
    missing = missing_files(directory)
    if missing:
        raise ModuleNotFoundError(
            f"FastPDN is not exported to {directory} (missing {', '.join(missing)}): "
            f"{_ARBITER_INSTALL}"
        )


def arbiter_available(fastpdn_dir: str | Path | None = None) -> bool:
    """Return whether ``default_guards(arbiter=True)`` would find everything the arbiter needs.

    It runs the same checks without loading anything: spaCy and pl_core_news_md, onnxruntime and
    tokenizers, and FastPDN's export.

    Args:
        fastpdn_dir: where FastPDN was exported; ~/.cache/polanon/fastpdn by default.
    """
    try:
        _require_spacy("pl_core_news_md")
        _require_arbiter(fastpdn_dir)
    except ModuleNotFoundError:
        return False
    return True


def _require_spacy(spacy_model: str | Path) -> None:
    """Fail now, with the command that fixes it, instead of on the first text to mask."""
    from polanon.guards.ner import _model_reference

    model = _model_reference(spacy_model)
    hint = (
        'pip install "polanon[ner]"; or call default_guards(with_ner=False)'
        if isinstance(model, Path)
        else _NER_INSTALL.format(model=model)
    )
    if importlib.util.find_spec("spacy") is None:
        raise ModuleNotFoundError(f"the language model guard needs spaCy: {hint}")
    if isinstance(model, Path):
        if not (model / "meta.json").is_file() or not (model / "config.cfg").is_file():
            raise ModuleNotFoundError(
                f"no spaCy model at {model}: give the directory that holds the model's meta.json "
                "and config.cfg, or the name of an installed model, such as pl_core_news_md"
            )
    elif importlib.util.find_spec(model) is None:
        raise ModuleNotFoundError(f"the spaCy model {model!r} is not installed: {hint}")


def ner_available(spacy_model: str | Path = "pl_core_news_md") -> bool:
    """Return whether ``default_guards(with_ner=True)`` would find spaCy and the model.

    It runs the same check as :func:`default_guards` without loading anything, so a settings page
    can show whether the language model can be switched on.

    Args:
        spacy_model: the spaCy model the guard would load, a name or a directory.
    """
    try:
        _require_spacy(spacy_model)
    except ModuleNotFoundError:
        return False
    return True


class Anonymizer:
    """Facade over the anonymization pipeline.

    Create one instance per process and pass the per-conversation `mapping` on every call. An
    instance keeps no per-call state, so threads and coroutines can share it, the language model
    included. That saves memory and no time, since Python runs one thread of a process at a time;
    to mask on more cores, start more processes. The calls of one
    conversation still go one after another, each with the mapping the one before returned: two at
    once, started from the same mapping, both give the next number out, and two people share a
    token. Texts masked at once share a :class:`MaskedTurn` instead.
    """

    def __init__(
        self,
        guards: Iterable[Guard] | None = None,
        judge: Judge | None = None,
        *,
        enabled: Iterable[str] | None = None,
        judge_fallback: JudgeFallback | str = JudgeFallback.SEND_STAGE1,
        allowlist: Allowlist | Iterable[str] | None = None,
        pseudonyms: Pseudonyms | None = None,
        institutions: Institutions = "readable",
    ) -> None:
        """Configure the guards, the optional judge and the policy this facade applies.

        Args:
            guards: stage-1 detectors, run in order; :func:`default_guards` when omitted, which
                needs spaCy and its model. With none, ``[]``, only the values of the mapping
                passed with a text are masked in it.
            judge: optional stage-2 reviewer.
            enabled: entity types to mask. When omitted, :data:`DEFAULT_ENABLED` plus the custom
                types the guards declare in ``Guard.entity_types``.
            judge_fallback: what to do when the judge fails: a :class:`JudgeFallback`, or its
                value as text ("send_stage1", "block").
            allowlist: public names left unmasked, such as :data:`WELL_KNOWN_NAMES`: a list of
                them, or an :class:`Allowlist` made once and shared. Nothing is exempt when
                omitted.
            pseudonyms: computes every new token from a secret key, so a value has the same
                token in every document, process and question, as a search index needs. Without
                it, tokens are numbered per conversation: ``<OSOBA_1>``, ``<OSOBA_2>``.
            institutions: what the names of Polish courts, prosecutors' offices and public
                authorities become, "Sąd Rejonowy w Rzeszowie, I Wydział Cywilny" among them.
                "readable" leaves them readable but for their town, which stays masked as a place
                where a guard found it: "Sąd Rejonowy w <MIEJSCE_1>, I Wydział Cywilny".
                "readable_with_town" leaves the town readable too, but for a place masked
                elsewhere in the text or the conversation, in any grammatical case: "84-230
                Rumia" masks the "Rumi" of "Urząd Miasta Rumi". "masked" masks them as any
                organisation, where the language model or a guard finds one: with the rules alone
                they stay as written, and the town in them too. A person or an identifier next to
                one is masked in all three; see :mod:`polanon.institutions`.

        Raises:
            TypeError: for guards that are not a list of guards, such as ``default_guards`` without
                its parentheses, a judge's class in place of a judge, a guard whose
                ``entity_types`` is a single string, and an allowlist or pseudonyms of another type.
            ValueError: for an entity type that is neither built in nor declared in a guard's
                ``entity_types``, such as a typo, which would otherwise switch masking off
                without a word; for a declared type that cannot label a token; for an unknown
                fallback; and for an `institutions` that is none of the three.
            NerModelUnavailableError: when `guards` is omitted and spaCy or its model is missing.
        """
        check_institutions(institutions)
        # A generator is read once: checked below and then kept, it left no guard to mask with.
        guards = default_guards() if guards is None else guard_list(guards)
        for guard in guards:
            own_types: object = guard.entity_types
            if isinstance(own_types, str):  # read letter by letter, it declared none
                raise TypeError(
                    f"guard {guard.name!r} has a single string as entity_types: write "
                    f"frozenset({{{own_types!r}}})"
                )
            for entity_type in sorted(guard.entity_types):
                problem = custom_type_problem(entity_type)
                if problem is not None:
                    raise ValueError(f"guard {guard.name!r} declares the entity type {problem}")
        declared = frozenset().union(*(guard.entity_types for guard in guards))
        self.guards = guards
        if judge is not None and (isinstance(judge, type) or not hasattr(judge, "review")):
            # Found out at the review, it was a judge that fails: stage 1 went out alone each time.
            name = getattr(judge, "__name__", None)
            raise TypeError(
                f"judge takes an instance: pass {name}(...), not {name}"
                if name is not None
                else f"judge takes a Judge, such as OllamaJudge(), not {type(judge).__name__}"
            )
        self.judge = judge
        self.enabled = entity_types(
            _masked_by_default(guards) if enabled is None else enabled, declared
        )
        if judge_fallback not in list(JudgeFallback):
            choices = " or ".join(repr(choice.value) for choice in JudgeFallback)
            raise ValueError(f"judge_fallback is {choices}, not {judge_fallback!r}")
        self.judge_fallback = JudgeFallback(judge_fallback)
        given: object = pseudonyms
        if given is not None and (isinstance(given, type) or not hasattr(given, "allocate")):
            raise TypeError("pseudonyms is a Pseudonyms: pass Pseudonyms(key), not the key")
        self.allowlist = allowlist_of(allowlist)
        self.pseudonyms = pseudonyms
        self.institutions: Institutions = institutions

    async def anonymize(
        self, text: str, mapping: Mapping[str, str] | None = None
    ) -> AnonymizationResult:
        """Mask `text`, reusing any tokens already allocated in `mapping`.

        The detectors run in a worker thread, so the event loop stays free. Without an event loop
        to await on, use :meth:`anonymize_sync`.
        """
        check_text(text)
        check_mapping(mapping)
        return await anonymize(
            text,
            enabled=self.enabled,
            guards=self.guards,
            judge=self.judge,
            existing_mapping=dict(mapping or {}),
            judge_fallback=self.judge_fallback,
            allowlist=self.allowlist,
            pseudonyms=self.pseudonyms,
            institutions=self.institutions,
        )

    def anonymize_sync(
        self, text: str, mapping: Mapping[str, str] | None = None
    ) -> AnonymizationResult:
        """Mask `text` without an event loop, reusing any tokens already allocated in `mapping`.

        The blocking twin of :meth:`anonymize`, for scripts, Django and Flask views, Celery tasks
        and notebooks. It returns the same result for the same input and never touches asyncio, so
        it works whether or not an event loop is running in the calling thread, and from several
        threads at once. Inside a coroutine prefer ``await anonymize()``, which keeps the work off
        the event loop.

        Args:
            text: the text to mask.
            mapping: token -> original value from earlier turns of the same conversation. It is
                read, never modified; the returned mapping holds it plus any new tokens.

        Returns:
            The masked text with its spans, entity counts and the conversation's full mapping.

        Raises:
            TypeError: for a `text` that is not a str, or a whole result in place of its mapping.
            RuntimeError: when this anonymizer has a stage-2 judge. Judges are asynchronous, and
                running one behind a blocking call would hide its network I/O and its failures.
        """
        check_text(text)
        check_mapping(mapping)
        if self.judge is not None:
            raise JudgeNotRunError(
                f"anonymize_sync() cannot run the stage-2 judge {self.judge.name!r}, because "
                "judges are asynchronous: use 'await anonymizer.anonymize(...)', or an Anonymizer "
                "without a judge."
            )
        return _anonymize_stage1(
            text,
            enabled=self.enabled,
            guards=self.guards,
            existing_mapping=dict(mapping or {}),
            allowlist=self.allowlist,
            pseudonyms=self.pseudonyms,
            institutions=self.institutions,
        )

    @staticmethod
    def restore(text: str, mapping: Mapping[str, str]) -> str:
        """Replace every known token with its original value. Unknown tokens are left untouched.

        A person's token with a case, ``<OSOBA_1:wołacz>``, comes back declined, as
        :meth:`MaskedTurn.restore` describes.
        """
        check_text(text)
        check_mapping(mapping, required=True)
        return restored(text, mapping)

    @staticmethod
    def stream_restorer(
        mapping: Mapping[str, str], *, escape: Callable[[str], str] | None = None
    ) -> StreamRestorer:
        """Return a restorer for a streamed provider response.

        `escape` is applied to every value put back, for a response in JSON; see
        :meth:`MaskedTurn.stream_restorer`.
        """
        check_mapping(mapping, required=True)
        return StreamRestorer(mapping, escape=escape)

    def sweep(self, restored_text: str, mapping: Mapping[str, str]) -> SweepReport:
        """Check a restored answer for invented tokens and unexpected personal data."""
        check_text(restored_text)
        check_mapping(mapping, required=True)
        return sweep(
            restored_text,
            mapping,
            self.guards,
            self.enabled,
            self.allowlist,
            institutions=self.institutions,
        )

    def mask_chunks(
        self, chunks: str | Sequence[str], mapping: Mapping[str, str] | None = None
    ) -> MaskedChunks:
        """Mask the passages of one document with one mapping.

        A value recognised in one passage is masked in every other, including the ones before it,
        so a surname that stands alone in the first passage is masked once the full name turns up
        in the third.

        Args:
            chunks: the passages, in order, or a whole document as one str.
            mapping: token -> original value from earlier, as in :meth:`anonymize_sync`.

        Returns:
            The masked passages, the mapping of each as written there, and the whole mapping.

        Raises:
            MaskingUnavailableError: when masking fails; nothing of the document may be indexed.
            ValueError: when this anonymizer has a stage-2 judge.
        """
        return mask_chunks(self, chunks, mapping)

    def index_chunks(
        self, chunks: str | Sequence[str], store: MappingStore, *, lookup: bool = True
    ) -> MaskedChunks:
        """Mask a document for a search index, and put what its tokens hide into `store`.

        It needs stable tokens (``pseudonyms=``), so a question masked later finds the same ones.
        The store gets each token's value, a name in the nominative, with its fingerprint; a
        token it already holds for another value is a collision, which is recorded, and the
        document is masked again so that value gets a longer token.

        Args:
            chunks: the passages of the document, in order, or the document as one str.
            store: the application's store of what tokens hide, kept apart from the index.
            lookup: also mask the names the store already holds a token for, such as a surname
                that stands alone here and was masked in full in another document. It asks the
                store once for every run of up to four words; pass False for a store too slow
                for that.

        Returns:
            The masked passages for the embedder and the index, and the mapping of each as written
            there, to restore a passage exactly. Neither holds anything the index may keep.

        Raises:
            MaskingUnavailableError: when masking fails; nothing of the document may be indexed.
            ValueError: without pseudonyms, or with a stage-2 judge.
            PseudonymCollisionError: when collisions keep coming back, which a working key and a
                store shared by every process do not cause.
        """
        return index_chunks(self, chunks, store, lookup=lookup)

    def mask_query(
        self,
        text: str,
        store: MappingStore,
        mapping: Mapping[str, str] | None = None,
        *,
        lookup: bool = True,
    ) -> AnonymizationResult:
        """Mask a question to a search index with the tokens the documents got.

        A token the store holds for another value is a collision: it is recorded, and the
        question is masked again, so it finds nothing rather than another person's passages.

        Args:
            text: the question.
            store: the store the documents were indexed into.
            mapping: token -> original value from earlier turns of the conversation.
            lookup: also mask the names the store holds a token for, such as "Co podpisał
                Kowalczyk?", where no rule reads the surname alone.

        Raises:
            MaskingUnavailableError: when masking fails; nothing of the question may be sent.
            ValueError: without pseudonyms, or with a stage-2 judge.
        """
        return mask_query(self, text, store, mapping, lookup=lookup)

    def mask_file(
        self, src: str | Path, dst: str | Path, mapping: Mapping[str, str] | None = None
    ) -> AnonymizationResult:
        """Write a masked copy of a file, in its own format, and return what masking it found.

        ``anonymizer.mask_file(src, dst)`` is ``polanon.docs.mask_file(src, dst, anonymizer)``; see
        :func:`polanon.docs.mask_file` for the formats and the errors. PDF, DOCX and XLSX files need
        ``pip install "polanon[docs]"``.

        Args:
            src: the file to mask; its suffix tells its format.
            dst: where to write the masked copy. It is replaced when it exists.
            mapping: token -> original value from earlier files of the same case.
        """
        from polanon.docs import mask_file

        return mask_file(src, dst, self, mapping)

    def mask_files(
        self,
        paths: Iterable[str | Path],
        out_dir: str | Path,
        mapping: Mapping[str, str] | None = None,
        *,
        text_format: "TextFormat" = "txt",
        neutral_names: dict[str, str] | None = None,
    ) -> dict[str, str]:
        """Mask the files of one case into `out_dir`, with one mapping, and return the mapping.

        ``anonymizer.mask_files(paths, out_dir)`` is ``polanon.docs.mask_files(paths, out_dir,
        anonymizer)``; see :func:`polanon.docs.mask_files`.

        Args:
            paths: the files of the case.
            out_dir: the directory for the masked copies, made when it does not exist.
            mapping: token -> original value from earlier, to go on with.
            text_format: what a PDF and a picture are written as, "txt" or "docx".
            neutral_names: a dict, to write the copies as ``dokument-1.docx`` and to get the name
                of each original in it. Keep it as you keep the mapping.
        """
        from polanon.docs import mask_files

        return mask_files(
            paths, out_dir, self, mapping, text_format=text_format, neutral_names=neutral_names
        )

    @staticmethod
    def restore_file(
        path: str | Path, out_path: str | Path, mapping: Mapping[str, str]
    ) -> "RestoredFile":
        """Put the originals back into a masked copy of a file, such as one a model edited.

        ``Anonymizer.restore_file(path, out_path, mapping)`` is
        ``polanon.docs.restore_file(path, out_path, mapping)``; see
        :func:`polanon.docs.restore_file` for the formats and the errors.

        Args:
            path: the file with tokens; its suffix tells its format.
            out_path: where to write the restored file. No file may be there yet.
            mapping: token -> original value.
        """
        from polanon.docs import restore_file

        return restore_file(path, out_path, mapping)

    def blackout_file(
        self,
        src: str | Path,
        dst: str | Path,
        mapping: Mapping[str, str] | None = None,
        *,
        dpi: int = 200,
        with_mapping: bool = False,
    ) -> "BlackoutResult":
        """Write a copy of a PDF or a picture with every value found in it blacked out for good.

        ``anonymizer.blackout_file(src, dst)`` is ``polanon.docs.blackout_file(src, dst,
        anonymizer)``; see :func:`polanon.docs.blackout_file` for what the copy holds, what is not
        promised and the errors. It needs ``pip install "polanon[blackout]"``, and OCR for scans.

        Args:
            src: the PDF or the picture.
            dst: where to write the copy, a ``.pdf``. It is replaced when it exists.
            mapping: token -> original value from other files of the same case, covered here too.
            dpi: how many dots per inch the pages are drawn with, 72 to 600.
            with_mapping: also return the originals, in ``result.mapping``.
        """
        from polanon.docs import blackout_file

        return blackout_file(src, dst, self, mapping, dpi=dpi, with_mapping=with_mapping)

    def turn(
        self,
        *,
        known: Iterable[str] = (),
        mapping: Mapping[str, str] | None = None,
        unknown_blocks: UnknownBlocks = "raise",
        plain_input: bool = False,
    ) -> MaskedTurn:
        """Start masking one call to a model: its history, question and tool results.

        ``anonymizer.turn(...)`` is ``MaskedTurn(anonymizer, ...)``; see :class:`MaskedTurn`.

        Args:
            known: values already known to be sensitive, masked wherever they appear.
            mapping: token -> original value from earlier turns of the same conversation.
            unknown_blocks: ``"raise"``, ``"drop"`` or ``"keep"`` a block that cannot be masked.
            plain_input: no text the turn masks was masked before, so token-shaped text in it
                is written in square brackets, ``[OSOBA_1]``, and never read as a token.
        """
        return MaskedTurn(
            self,
            known=known,
            mapping=mapping,
            unknown_blocks=unknown_blocks,
            plain_input=plain_input,
        )


#: The anonymizers :func:`mask` uses, by its `with_ner`: a language model is loaded once.
_shared: dict[bool, Anonymizer] = {}
_shared_lock = threading.Lock()


def mask(
    text: str, mapping: Mapping[str, str] | None = None, *, with_ner: bool = True
) -> AnonymizationResult:
    """Mask one text with the default settings: ``Anonymizer().anonymize_sync(text, mapping)``.

    The guards are built on the first call and kept for the next ones, so calling it for every text
    costs no more than an :class:`Anonymizer` of your own. Build one for any other setting: other
    types, a denylist, an allowlist, stable tokens, a judge, a turn with tools.

    Args:
        text: the text to mask.
        mapping: token -> original value from earlier turns of the same conversation, the
            ``result.mapping`` of the call before. It is read, never modified.
        with_ner: read the text with the spaCy model too. False masks with the rules alone, which
            miss most places and the names no rule can see, and needs nothing installed.

    Returns:
        The masked text, ``result.anonymized``, with ``result.mapping`` and ``result.restore``.

    Raises:
        NerModelUnavailableError: when `with_ner` is on and spaCy or the model is not installed.
            Nothing is masked with less than was asked for without a word.
        TypeError: for a `text` that is not a str, a whole result in place of its mapping, or a
            `with_ner` that is None or a text rather than True or False.
    """
    check_flag("with_ner", with_ner)
    with_ner = bool(with_ner)
    with _shared_lock:
        anonymizer = _shared.get(with_ner)
        if anonymizer is None:
            try:
                anonymizer = Anonymizer(default_guards(with_ner=with_ner))
            except NerModelUnavailableError as exc:
                advice = str(exc).split("; or call default_guards")[0]
                raise NerModelUnavailableError(
                    f"{advice}; or pass with_ner=False to mask with the rules alone"
                ) from None
            _shared[with_ner] = anonymizer
    return anonymizer.anonymize_sync(text, mapping)


def restore(text: str, mapping: Mapping[str, str]) -> str:
    """Put the original values back in place of the tokens; see :meth:`Anonymizer.restore`."""
    return Anonymizer.restore(text, mapping)
