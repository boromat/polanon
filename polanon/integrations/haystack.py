"""Haystack 3 components: mask documents and questions for a RAG pipeline, restore what comes back.

``pip install "polanon[haystack]"``. Documents are masked before the embedder with stable tokens
(see :mod:`polanon.pseudonyms`), so the document store and every embedding hold tokens only, and a
question masked with the same key meets the same tokens. What each token stands for goes to a
:class:`~polanon.MappingStore` the application keeps apart from the document store; it never goes
into a document's ``meta``. The answer of the generator and the documents found are restored for
the reader, also while the answer streams.

Pipelines built from these components in code need nothing more. To load one from YAML, allow
this module and the module of the mapping store:
``Pipeline.loads(text, allowed_modules=["polanon.integrations.haystack", "myapp.vault"])``.
"""

import dataclasses
import datetime
import decimal
import numbers
import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path, PurePath
from typing import Any, NamedTuple

try:
    from haystack import Document, component, default_from_dict, default_to_dict
    from haystack.core.errors import SerializationError
    from haystack.dataclasses import (
        ChatMessage,
        ChatRole,
        ReasoningContent,
        StreamingChunk,
        TextContent,
        ToolCall,
    )
    from haystack.utils import Secret
except ModuleNotFoundError as missing:  # pragma: no cover - the haystack job has it installed
    if missing.name is None or missing.name.split(".")[0] != "haystack":
        raise
    raise ModuleNotFoundError(
        'the Haystack components need Haystack 3: pip install "polanon[haystack]"',
        name="haystack",
    ) from None

from polanon import (
    Allowlist,
    Anonymizer,
    Institutions,
    MappingStore,
    Pseudonyms,
    StreamRestorer,
    _check_arbiter,
    default_guards,
    stored_mapping,
)
from polanon._detection import entity_types
from polanon.allowlist import allowlist_of
from polanon.guards.base import Guard
from polanon.guards.recognizers_pl import is_valid_pesel, pesel_with_its_zeros
from polanon.guards.secrets import key_words, says_about_a_value
from polanon.index import _index, check_store
from polanon.institutions import check_institutions
from polanon.leaks import digits_of
from polanon.policy import TOKEN_PATTERN, Mode, check_mode
from polanon.pseudonyms import check_scope_and_digits
from polanon.turn import _Label, _label_in, _only_holds, _with_known_values
from polanon.types import (
    Span,
    as_path,
    check_cache_texts,
    check_flag,
    check_function,
    check_items,
    check_mapping,
    check_texts,
)

#: The environment variable the key is read from unless a component is given another Secret.
KEY_VARIABLE = "POLANON_KEY"

#: The type the identifiers of documents are fingerprinted under, so none is an unkeyed hash.
_DOCUMENT_ID = "DOCUMENT_ID"

#: A document's identifier as Haystack computes it: SHA-256 in hexadecimal, of the text and meta.
_HASH = re.compile(r"[0-9a-f]{64}")

#: What a keyed fingerprint of an identifier starts with, so that it never reads as a hash again.
_KEYED = "polanon:"

#: Fields of ``meta`` that name the document a passage was cut from, in Haystack's splitters.
_SOURCE_FIELDS = ("source_id", "parent_id", "__parent_id")

_TOKEN = re.compile(TOKEN_PATTERN)

#: The longest token held back in a stream: twelve digits lengthened twice, behind a long label.
_LONGEST_TOKEN = 64


def _key(secret: Secret) -> bytes:
    """Read the key from a Secret holding it in hexadecimal, as ``secrets.token_hex(32)`` writes.

    The messages name the problem, never the value.
    """
    value = secret.resolve_value()
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            "the polanon key is not set: put 32 random bytes in hexadecimal into the environment "
            f"variable {KEY_VARIABLE}, such as the output of python -c "
            '"import secrets; print(secrets.token_hex(32))"'
        )
    try:
        return bytes.fromhex(value.strip())
    except ValueError:
        raise ValueError(
            "the polanon key is not hexadecimal: write its bytes as secrets.token_hex(32) does"
        ) from None


def _store_to_dict(store: MappingStore) -> dict[str, Any]:
    to_dict = getattr(store, "to_dict", None)
    if not callable(to_dict):
        raise SerializationError(
            f"the mapping store {type(store).__name__} has no to_dict: build this pipeline in "
            "code, or give the store a to_dict that names where it connects, never what it holds"
        )
    serialized: dict[str, Any] = to_dict()
    return serialized


class _Masker:
    """What both maskers share: the key, the store, the settings and the anonymizer they build."""

    def __init__(
        self,
        store: MappingStore,
        *,
        key: Secret = Secret.from_env_var(KEY_VARIABLE),  # noqa: B008 - Haystack's own idiom
        scope: str = "",
        digits: int = 12,
        with_ner: bool = False,
        spacy_model: str | Path = "pl_core_news_md",
        mode: Mode = "normal",
        ml_filter: bool = True,
        enabled: Iterable[str] | None = None,
        allowlist: Allowlist | Iterable[str] | None = None,
        institutions: Institutions = "readable",
        arbiter: bool = False,
        fastpdn_dir: str | Path | None = None,
        cache_texts: int = 20_000,
    ) -> None:
        """Take the settings; the key is read and the language model loaded by :meth:`warm_up`.

        Give the maskers of the documents and of the questions the same settings: a value masked in
        one and left readable in the other is not found.

        Args:
            store: the application's store of what tokens hide, kept apart from the documents.
            key: a Haystack Secret with the key in hexadecimal; the ``POLANON_KEY`` variable when
                omitted.
            scope: a name that keeps the tokens of one index apart from another's.
            digits: digits in a token's number, from 6 to 24; see :class:`~polanon.Pseudonyms`.
            with_ner: add the spaCy guard, which :func:`~polanon.default_guards` has by default
                and these components do not.
            spacy_model: the spaCy model it loads, a name or a directory.
            mode: "normal" or "paranoid", how much of what the model reads as a name is masked.
            ml_filter: let the ML filter drop more of it in the normal mode.
            enabled: the entity types to mask; :data:`~polanon.DEFAULT_ENABLED` when omitted.
            allowlist: public names left readable, as in :class:`~polanon.Anonymizer`. A saved
                pipeline holds a list of them, so put no name there that is to stay hidden; an
                :class:`~polanon.Allowlist` works, and cannot be saved. Names to mask are `known`
                of ``run``, which is never saved.
            institutions: what the names of courts and offices become: "readable",
                "readable_with_town" or "masked", which needs ``with_ner=True``, as in
                :class:`~polanon.Anonymizer`.
            arbiter: read with FastPDN too; it needs ``with_ner=True`` and what
                :func:`~polanon.default_guards` says.
            fastpdn_dir: where FastPDN was exported, for the arbiter.
            cache_texts: how many texts the guards remember what they found in, 0
                for none; see :func:`~polanon.default_guards`.

        Raises:
            TypeError: for a setting of a wrong type, such as a key given as text, or a switch
                that is None.
            ValueError: for digits outside 6 to 24, an unknown mode, entity type or value of
                `institutions`, an arbiter with settings it does not take, and a `fastpdn_dir`
                without the arbiter, which nothing would read.
        """
        check_mode(mode)
        check_store(store, "get", "add")
        if not hasattr(key, "resolve_value") or isinstance(key, type):
            raise TypeError(
                f"key is a Secret, not {type(key).__name__}: put the key into the variable "
                f'{KEY_VARIABLE} and leave `key` out, or pass Secret.from_env_var("...")'
            )
        check_scope_and_digits(scope, digits)
        check_flag("with_ner", with_ner)
        if with_ner and not isinstance(spacy_model, str | Path):
            raise TypeError(
                "spacy_model is the name of a model's package or its directory, a str or a Path, "
                f"not {type(spacy_model).__name__}"
            )
        if not isinstance(ml_filter, bool):
            raise TypeError(f"ml_filter is True or False, not {type(ml_filter).__name__}")
        check_institutions(institutions)
        check_cache_texts(cache_texts)
        check_flag("arbiter", arbiter)
        if arbiter:
            _check_arbiter(
                with_ner=with_ner, spacy_model=spacy_model, mode=mode, ml_filter=ml_filter
            )
        elif fastpdn_dir is not None:
            raise ValueError("fastpdn_dir says where the arbiter reads FastPDN: pass arbiter=True")
        self.store = store
        self.key = key
        self.scope = scope
        self.digits = digits
        self.with_ner = with_ner
        # As text, which is what a saved pipeline can hold.
        self.spacy_model = str(spacy_model) if isinstance(spacy_model, Path) else spacy_model
        self.mode: Mode = mode
        self.ml_filter = ml_filter
        # Sorted, so that one set of types is saved as one list.
        self.enabled = None if enabled is None else sorted(entity_types(enabled, frozenset()))
        # A generator is read once: checked here and then kept, it left no name to allow.
        self.allowlist = (
            allowlist
            if allowlist is None or hasattr(allowlist, "drop_allowed")
            else check_texts("allowlist", allowlist, one="name")
        )
        self._allowed = allowlist_of(self.allowlist)
        self.institutions: Institutions = institutions
        self.arbiter = arbiter
        self.fastpdn_dir = None if fastpdn_dir is None else str(as_path("fastpdn_dir", fastpdn_dir))
        self.cache_texts = cache_texts
        self._anonymizer: Anonymizer | None = None

    def warm_up(self) -> None:
        """Read the key and build the detectors, the language model too when it is asked for.

        It runs once; the pipeline calls it before a run, and ``run`` does when called alone.
        """
        if self._anonymizer is not None:
            return
        pseudonyms = Pseudonyms(
            _key(self.key),
            scope=self.scope,
            digits=self.digits,
            collisions=getattr(self.store, "collisions", None),
        )
        guards = default_guards(
            with_ner=self.with_ner,
            spacy_model=self.spacy_model,
            mode=self.mode,
            ml_filter=self.ml_filter,
            arbiter=self.arbiter,
            fastpdn_dir=self.fastpdn_dir,
            cache_texts=self.cache_texts,
        )
        self._anonymizer = Anonymizer(
            [*guards, _SurnameFields()],
            enabled=self.enabled,
            allowlist=self._allowed,
            pseudonyms=pseudonyms,
            institutions=self.institutions,
        )

    def _masking(self, known: list[str] | None) -> Anonymizer:
        self.warm_up()
        assert self._anonymizer is not None  # set by warm_up
        listed = check_texts("known", () if known is None else known, one="value")
        terms = [term for term in listed if term.strip()]
        return _with_known_values(self._anonymizer, terms) if terms else self._anonymizer

    def to_dict(self) -> dict[str, Any]:
        """Serialize the settings; the key only by the name of its variable.

        Raises:
            SerializationError: for a store without a ``to_dict``, and an allowlist not given as a
                list of names: left out without a word, it would change what the pipeline masks.
        """
        if self.allowlist is not None and not isinstance(self.allowlist, list):
            raise SerializationError(
                f"the allowlist is of type {type(self.allowlist).__name__}, which cannot be saved: "
                "give the masker the list of names itself"
            )
        return default_to_dict(
            self,
            store=_store_to_dict(self.store),
            key=self.key.to_dict(),
            scope=self.scope,
            digits=self.digits,
            with_ner=self.with_ner,
            spacy_model=self.spacy_model,
            mode=self.mode,
            ml_filter=self.ml_filter,
            enabled=self.enabled,
            allowlist=self.allowlist,
            institutions=self.institutions,
            arbiter=self.arbiter,
            fastpdn_dir=self.fastpdn_dir,
            cache_texts=self.cache_texts,
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Any:
        """Rebuild a masker from :meth:`to_dict`."""
        return default_from_dict(cls, data)


@component
class PolanonDocumentMasker(_Masker):
    """Masks documents before they are embedded and written, and stores what their tokens hide.

    Place it before the splitter and the embedder of an indexing pipeline, where it reads whole
    documents: a splitter can cut a value in two, and a piece is not always recognised. Passages
    that come split already are masked together when they name one source in ``source_id``,
    ``parent_id`` or ``__parent_id``. Every value goes to the mapping store, with the surname of
    each person.

    The documents that come out are new ones: tokens in the content and in every string of
    ``meta``, nested keys and the members of sets included; the field names of ``meta`` stay. A
    string shaped like a SHA-256 is taken for the identifier of a document, since Haystack computes
    each ``id`` as a plain hash of the original text: it is pointed to the masked twin of that
    document when the twin is in the same batch, and replaced by a keyed fingerprint otherwise. An
    ``id`` Haystack computed is computed again from the masked document, and one the caller chose is
    masked like text, so writing with ``DuplicatePolicy.OVERWRITE`` and deleting by ``id`` keep
    working. Indexing documents this masker wrote changes nothing, when all the passages of a
    document are in one batch.

    A document with a ``blob`` or an embedding is refused: both were made from the original.

    Usage:
        ``PolanonDocumentMasker(store=mappings)`` with the key in the ``POLANON_KEY`` variable.
    """

    @component.output_types(documents=list[Document])
    def run(
        self, documents: list[Document], known: list[str] | None = None
    ) -> dict[str, list[Document]]:
        """Mask the documents.

        Args:
            documents: the documents, or the passages a splitter made of them.
            known: values known to be sensitive, such as client names, masked wherever they stand.
                Given here rather than to the constructor, they never end up in a saved pipeline.

        Returns:
            ``documents``: the masked documents, in the same order.

        Raises:
            TypeError: for anything but a list of documents.
            ValueError: for a document with a blob or an embedding.
            MaskingUnavailableError: when masking fails; none of the documents may be written.
        """
        documents = check_items("documents", documents, one="Document", attribute="blob")
        for position, document in enumerate(documents):
            _check_maskable(document, position)
        anonymizer = self._masking(known)
        pseudonyms = anonymizer.pseudonyms
        assert pseudonyms is not None  # every masker is built with them
        contents: list[str | None] = [None] * len(documents)
        meta_texts: list[list[str | None]] = [[] for _ in documents]
        chosen: list[str | None] = [None] * len(documents)
        for group in _by_source(documents):
            texts = [documents[index].content or "" for index in group]
            fields = [_collected(documents[index].meta) for index in group]
            for index, values in zip(group, fields, strict=True):
                if _chosen_id(documents[index]):
                    values.append([_Piece("", documents[index].id)])
            flat = [piece for values in fields for pieces in values for piece in pieces]
            # Each read after the label of its field, and never as a passage cut from the content.
            labelled = [piece.before + piece.text + piece.after for piece in flat]
            result = _index(anonymizer, texts, self.store, apart=labelled)
            rest = iter(result.texts[len(texts) :])

            def masked(piece: _Piece, rest: Iterator[str] = rest) -> str:
                text = piece.unwrapped(next(rest))
                if text is None:
                    return _index(anonymizer, [], self.store, apart=[piece.text]).texts[0]
                return text

            for index, content, values in zip(group, result.texts, fields, strict=False):
                original = documents[index]
                contents[index] = None if original.content is None else content
                for pieces in values:
                    written = "\n".join([masked(piece) for piece in pieces])
                    # A number that was not masked stays a number.
                    same = written == "\n".join(piece.text for piece in pieces)
                    meta_texts[index].append(None if same else written)
                if _chosen_id(original):
                    chosen[index] = meta_texts[index].pop() or original.id
        return {"documents": _with_keyed_ids(documents, contents, meta_texts, chosen, pseudonyms)}


class PolanonStreamRestorer:
    """Restores a streamed answer chunk by chunk, holding back a token cut between two chunks.

    Pass it as the generator's ``streaming_callback``, and to :class:`PolanonQueryMasker` as
    ``stream`` so it learns what the question's tokens stand for; the rest it looks up in the
    mapping store as the tokens arrive. It shows each restored piece with `on_text`. With
    ``Pipeline.stream()``, feed it the chunks yourself: ``print(stream.feed(chunk.content))``.
    Take a new one for every answer.
    """

    def __init__(self, store: MappingStore, on_text: Callable[[str], object] | None = None) -> None:
        """Take the mapping store and what to do with each restored piece of text.

        Args:
            store: the store the documents were indexed into.
            on_text: called with every piece ready to show, such as ``print`` with ``end=""``.

        Raises:
            TypeError: for a store that is none, and an `on_text` that is no function.
        """
        check_store(store, "get")
        check_function("on_text", on_text, "print")
        self._lookup = _LazyMapping(store)
        self._restorer = StreamRestorer(self._lookup)
        # Tokens arrive after this is built, so the restorer cannot size what it holds back by them.
        self._restorer._max_partial = _LONGEST_TOKEN
        self.on_text = on_text

    def remember(self, mapping: Mapping[str, str]) -> None:
        """Learn what the tokens of the question stand for."""
        check_mapping(mapping, required=True)
        self._lookup.known.update(mapping)

    def __copy__(self) -> "PolanonStreamRestorer":
        """Stay one object: Haystack copies what each component gets, and this one is shared."""
        return self

    def __deepcopy__(self, memo: dict[int, Any]) -> "PolanonStreamRestorer":
        """Stay one object, so the question's mapping reaches the generator's callback."""
        return self

    def feed(self, text: str) -> str:
        """Take one piece of the answer and return what can be shown now, restored."""
        return self._restorer.feed(text)

    def flush(self) -> str:
        """Return what is still held back at the end of the answer, restored."""
        return self._restorer.flush()

    def __call__(self, chunk: StreamingChunk) -> None:
        """Restore a chunk and show it; the last chunk of a reply also shows what was held back."""
        if not hasattr(chunk, "finish_reason"):
            raise TypeError(
                f"the callback takes a StreamingChunk, not {type(chunk).__name__}: pass a text to "
                "feed()"
            )
        shown = self.feed(chunk.content or "")
        if chunk.finish_reason is not None:
            shown += self.flush()
        if shown and self.on_text is not None:
            self.on_text(shown)


class _LazyMapping(Mapping[str, str]):
    """The store, asked for each token the first time it appears, and the question's mapping.

    The store comes first, with a person's name in the nominative, as :class:`PolanonRestorer`
    gives it; the question's mapping holds what only the question named.
    """

    def __init__(self, store: MappingStore) -> None:
        self.store = store
        self.known: dict[str, str] = {}
        self._asked: dict[str, str | None] = {}

    def get(self, token: str, default: Any = None) -> Any:
        if token not in self._asked:
            self._asked[token] = stored_mapping(self.store, token).get(token)
        found = self._asked[token]
        if found is not None:
            return found
        return self.known.get(token, default)

    def __getitem__(self, token: str) -> str:
        found = self.get(token)
        if found is None:
            raise KeyError(token)
        result: str = found
        return result

    def __iter__(self) -> Iterator[str]:
        return iter(self.known)

    def __deepcopy__(self, memo: dict[int, Any]) -> "_LazyMapping":
        return self

    def __len__(self) -> int:
        return len(self.known)


@component
class PolanonQueryMasker(_Masker):
    """Masks a question with the tokens its documents were indexed under.

    Place it first in a query pipeline and send its ``query`` to the text embedder and the prompt
    builder; its ``mapping`` goes to :class:`PolanonRestorer`. A surname written alone, which no
    rule reads, is found through the mapping store.
    """

    @component.output_types(query=str, mapping=dict[str, str])
    def run(
        self,
        query: str,
        mapping: dict[str, str] | None = None,
        known: list[str] | None = None,
        stream: "PolanonStreamRestorer | None" = None,
    ) -> dict[str, Any]:
        """Mask the question.

        Args:
            query: the question as the user wrote it.
            mapping: token -> original value from earlier turns of the conversation.
            known: values known to be sensitive, masked wherever they stand.
            stream: the restorer of a streamed answer, which learns the question's values.

        Returns:
            ``query``, masked, and ``mapping``, what its tokens stand for.

        Raises:
            TypeError: for a question that is not a str, and a `stream` that restores nothing.
            MaskingUnavailableError: when masking fails; nothing of the question may be sent.
        """
        if stream is not None and not hasattr(stream, "remember"):
            raise TypeError(f"stream is a PolanonStreamRestorer, not {type(stream).__name__}")
        result = self._masking(known).mask_query(query, self.store, mapping)
        if stream is not None:
            stream.remember(result.mapping)
        return {"query": result.anonymized, "mapping": dict(result.mapping)}


@component
class PolanonRestorer:
    """Puts the original values back into the replies of a generator and the documents found.

    What comes out is for the reader only: never write these documents back to a document store,
    and never send them to a model. Values come from the mapping store, a person's name in the
    nominative, and from the question's mapping for what only the question named.
    """

    def __init__(self, store: MappingStore) -> None:
        """Take the mapping store the documents were indexed into.

        Args:
            store: the application's store of what tokens hide.
        """
        check_store(store, "get")
        self.store = store

    @component.output_types(replies=list[ChatMessage], documents=list[Document])
    def run(
        self,
        replies: list[ChatMessage] | None = None,
        documents: list[Document] | None = None,
        mapping: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Restore the replies and the documents.

        Args:
            replies: the generator's replies.
            documents: the documents a retriever found.
            mapping: the question's mapping, from :class:`PolanonQueryMasker`.

        Returns:
            ``replies`` and ``documents``, with the original values in place of the tokens.

        Raises:
            TypeError: for replies that are no list of ChatMessage, such as texts, documents that
                are no list of Document, and a whole result in place of its mapping.
        """
        check_mapping(mapping)
        if replies:
            replies = check_items("replies", replies, one="ChatMessage", attribute="is_from")
        if documents:
            documents = check_items("documents", documents, one="Document", attribute="blob")
        replies, documents = replies or [], documents or []
        texts = [text for reply in replies for text in _message_texts(reply)]
        for document in documents:
            texts.append(document.content or "")
            texts.extend(_texts(document.meta))
        values = (mapping or {}) | stored_mapping(self.store, *texts)

        def restore(text: str) -> str:
            return Anonymizer.restore(text, values)

        return {
            "replies": [_restored_message(reply, restore) for reply in replies],
            "documents": [
                dataclasses.replace(
                    document,
                    content=None if document.content is None else restore(document.content),
                    meta=_restored(document.meta, restore),
                )
                for document in documents
            ],
        }

    def to_dict(self) -> dict[str, Any]:
        """Serialize the restorer with its store."""
        return default_to_dict(self, store=_store_to_dict(self.store))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PolanonRestorer":
        """Rebuild a restorer from :meth:`to_dict`."""
        restorer: PolanonRestorer = default_from_dict(cls, data)
        return restorer


def _check_maskable(document: Document, position: int) -> None:
    """Refuse what masking text cannot cover; the message names the position, not the content."""
    if document.blob is not None:
        raise ValueError(
            f"document {position} has a blob, which holds the original file: mask documents "
            "converted to text, before anything else is attached to them"
        )
    if (
        document.embedding is not None
        or document.sparse_embedding is not None
        or getattr(document, "multivector_embedding", None) is not None
    ):
        raise ValueError(
            f"document {position} is embedded already, from its original text: place the "
            "masker before the embedder"
        )


def _by_source(documents: list[Document]) -> list[list[int]]:
    """Group the positions of documents that are passages of one source, in order."""
    groups: dict[object, list[int]] = {}
    for index, document in enumerate(documents):
        source = next(
            (
                document.meta[field]
                for field in _SOURCE_FIELDS
                if isinstance(document.meta.get(field), str) and document.meta[field]
            ),
            None,
        )
        key: object = ("source", source) if source is not None else ("alone", index)
        groups.setdefault(key, []).append(index)
    return list(groups.values())


def _is_identifier(value: str) -> bool:
    """Whether a string is the identifier of a document: a SHA-256, or a keyed fingerprint."""
    return _HASH.fullmatch(value.removeprefix(_KEYED)) is not None


#: What to put in place of a text, a number or another plain value, read under a label or None.
_Leaf = Callable[[Any, _Label | None], Any]


def _rebuilt(
    value: Any,
    leaf: _Leaf,
    identifier: Callable[[str], str],
    label: _Label | None = None,
    holder: Any = None,
    *,
    top: bool = False,
) -> Any:
    """Return a JSON-like value with each plain value in it replaced by what `leaf` gives.

    Identifiers of documents go through `identifier` instead. The keys of a nested mapping are
    text, and so are the members of a set; the keys of ``meta`` itself are the names of its fields.
    A value is read under the label its key gives it, as :class:`~polanon.MaskedTurn` reads it, and
    `holder`, the key an object or a list of objects stands under.
    """
    if isinstance(value, str) and _is_identifier(value):
        return identifier(value)
    value = _plain(value)
    if isinstance(value, Mapping):
        rebuilt: dict[Any, Any] = {}
        for key, item in value.items():
            field = key
            under = _field_label(key, holder) or (label if _only_holds(key) else None)
            if not top and isinstance(key, str):
                key = identifier(key) if _is_identifier(key) else leaf(key, None)
            elif not top and not isinstance(key, tuple | frozenset):
                key = leaf(key, None)
            rebuilt[key] = _rebuilt(item, leaf, identifier, under, field)
        return rebuilt
    if isinstance(value, list | tuple | set | frozenset):
        items = [_rebuilt(item, leaf, identifier, label, holder) for item in value]
        if isinstance(value, list):
            return items
        return tuple(items) if isinstance(value, tuple) else type(value)(items)
    return leaf(value, label)


def _texts(value: Any) -> list[str]:
    """Every text of a JSON-like value to restore: strings and paths, with no identifiers."""
    found: list[str] = []

    def collect(item: Any, _: _Label | None) -> Any:
        if isinstance(item, str | PurePath):
            found.append(str(item))
        return item

    _rebuilt(value, collect, _unchanged, top=True)
    return found


def _restored(value: Any, restore: Callable[[str], str]) -> Any:
    """Return a JSON-like value with every text in it restored."""

    def put(item: Any, _: _Label | None) -> Any:
        if isinstance(item, PurePath):
            return type(item)(restore(str(item)))
        return restore(item) if isinstance(item, str) else item

    return _rebuilt(value, put, _unchanged, top=True)


def _unchanged(identifier: str) -> str:
    return identifier


def _chosen_id(document: Document) -> bool:
    """Whether the caller chose a document's ``id``: Haystack's own is always a SHA-256."""
    return not _is_identifier(document.id)


#: What the values of a field for a surname are read after. No text says it, so the guard below
#: finds the values of such fields and nothing else.
_SURNAME = _Label("nazwisko z pola: ")
_FIRST_NAME = _Label("imię: ")
_SURNAME_KEYS = re.compile(r"nazwisk|surname|lastname|familyname|fullname|nachname")
_FIRST_NAME_KEYS = re.compile(r"^imi(?:e|ona)|firstname|givenname|vorname")


def _field_label(key: Any, holder: Any = None) -> _Label | None:
    """The label the value of a field is read after, or None for a field that says nothing."""
    if not isinstance(key, str):
        return None
    words = key_words(key)
    name = "".join(words)
    # "last_name" is a name; "password_name", for which the word is on that list, is none.
    if words[-1:] == ["name"] or not says_about_a_value(words):
        if _SURNAME_KEYS.search(name):
            return _SURNAME
        if _FIRST_NAME_KEYS.search(name):
            return _FIRST_NAME
    return _label_in(key, holder)


class _SurnameFields(Guard):
    """Reports what a field for a surname holds: "Wichrowski" alone is a name no rule reads."""

    name = "surname_fields"

    _value = re.compile(rf"(?m)^{re.escape(_SURNAME.before)}[ \t]*(\S.*?)[ \t]*$")

    def detect(self, text: str, enabled: set[str]) -> list[Span]:
        """Return the value of every such field that is text and holds no token yet."""
        if "PERSON" not in enabled:
            return []
        return [
            Span(match.start(1), match.end(1), "PERSON", 1.0, self.name)
            for match in self._value.finditer(text)
            if any(char.isalpha() for char in match[1]) and _TOKEN.search(match[1]) is None
        ]


class _Piece(NamedTuple):
    """One line of a value as it is masked: after its label, and between the label's quotes."""

    before: str
    text: str
    after: str = ""

    def unwrapped(self, masked: str) -> str | None:
        """Return the masked text without its label, or None if the masking touched the label."""
        if not masked.startswith(self.before) or not masked.endswith(self.after):
            return None
        return masked[len(self.before) : len(masked) - len(self.after)]


def _plain_number(value: Any) -> int | float:
    """A number of another library as one of Python's own, or NaN for one that is no number."""
    try:
        return int(value) if value == int(value) else float(value)
    except (ValueError, ArithmeticError):
        return float("nan")


def _plain(value: Any) -> Any:
    """Return an array of numpy's as a list, and its date as Python's; any other value as it is.

    A loader of tables leaves both in ``meta``, where nothing read them.
    """
    if hasattr(value, "tolist") and type(value).__module__.partition(".")[0] == "numpy":
        read = value.tolist()
        if isinstance(read, list | datetime.date):
            return read
        if type(value).__name__ == "datetime64":  # nanoseconds, which Python's dates do not hold
            return value.astype("datetime64[us]").tolist()
    return value


def _decoded(value: bytes | bytearray | memoryview) -> str | None:
    """Return the text of bytes, in UTF-8 or in the Polish code page of Windows, or None."""
    held = bytes(value)
    try:
        return held.decode("utf-8")
    except UnicodeDecodeError:
        pass
    try:
        text = held.decode("cp1250")
    except UnicodeDecodeError:
        return None
    # An image or an archive decodes here now and then, and has control characters no text has.
    return None if any(char < " " and char not in "\t\n\r" for char in text) else text


def _pieces(value: Any, label: _Label | None) -> list[_Piece]:
    """Return what of a plain value is masked, or nothing for one that stays as it is.

    A number and a date are masked where the field says that they identify somebody, and a number
    also when it is a PESEL; what else they may say, a page or a year, nothing here can tell.
    """
    if isinstance(value, PurePath):
        return [_Piece("", str(value))]
    if isinstance(value, bytes | bytearray | memoryview):
        value = _decoded(value)  # None for no text: nothing here can read it
    if isinstance(value, bool) or value is None:
        return []
    if isinstance(value, numbers.Real | decimal.Decimal):  # numpy's numbers are such as well
        value = _plain_number(value)
    if isinstance(value, int | float):
        digits = digits_of(value)
        if digits is None:
            return []
        if label is not None and len(digits) in label.digits:
            width = next((width for width in label.widths if len(digits) <= width), 0)
            return [_Piece(label.before, digits.zfill(width))]
        digits = pesel_with_its_zeros(digits, labelled=False)
        return [_Piece("", digits)] if is_valid_pesel(digits) else []
    if isinstance(value, datetime.date):
        if label is None or not label.before.startswith("data urodzenia"):
            return []
        if isinstance(value, datetime.datetime) and value.time() == datetime.time():
            value = value.date()
        return [_Piece(label.before, value.isoformat())]
    if not isinstance(value, str):
        return []
    if value.isdigit():
        pesel = label is not None and label.before == "PESEL: "
        value = pesel_with_its_zeros(value, labelled=pesel)
    if label is None or not label.texts:
        return [_Piece("", value)]
    lines = []
    for line in value.split("\n"):
        quote = ("'" if '"' in line else '"') if label.quoted and not line.isdigit() else ""
        lines.append(_Piece(label.before + quote, line, quote))
    return lines


def _collected(meta: Mapping[str, Any]) -> list[list[_Piece]]:
    """Return the pieces of every plain value of a ``meta``, in the order they are put back."""
    found: list[list[_Piece]] = []

    def collect(value: Any, label: _Label | None) -> Any:
        found.append(_pieces(value, label))
        return value

    _rebuilt(meta, collect, _unchanged, top=True)
    return found


def _with_masked(
    meta: Mapping[str, Any], texts: list[str | None], identifier: Callable[[str], str]
) -> dict[str, Any]:
    """Return a ``meta`` with its plain values replaced by `texts`, None keeping the value."""
    left = iter(texts)

    def put(value: Any, _: _Label | None) -> Any:
        text = next(left)
        if text is None:
            return value
        if isinstance(value, bytes | bytearray | memoryview):
            return type(value)(text.encode("utf-8"))
        return type(value)(text) if isinstance(value, PurePath) else text

    rebuilt: dict[str, Any] = _rebuilt(meta, put, identifier, top=True)
    return rebuilt


def _with_keyed_ids(
    originals: list[Document],
    contents: list[str | None],
    meta_texts: list[list[str | None]],
    chosen: list[str | None],
    pseudonyms: Pseudonyms,
) -> list[Document]:
    """Build the masked documents, with no identifier in them that is a plain hash of a text.

    A splitter writes the ``id`` of the document it split, and of the neighbouring passages, into
    ``meta``: each a plain SHA-256 of an original text, which a short document can be found from
    by hashing guesses. An identifier of a document in the batch points to its masked twin, and any
    other one becomes a keyed fingerprint. As Haystack's splitters do, each ``id`` is computed
    before the identifiers of other documents in the batch are written in, so that they can point
    both ways, and so that indexing the masked documents again gives the same ones.

    Two documents that differ only in how they write a value, "Jan Kowalski" and "Jana
    Kowalskiego", come out alike, and one would replace the other in the store. One of them keeps
    the ``id`` they share; every other gets a keyed fingerprint of its own.
    """
    inside = {original.id for original in originals}

    def keyed(identifier: str) -> str:
        if identifier.startswith(_KEYED):
            return identifier
        return _KEYED + pseudonyms.fingerprint(identifier, _DOCUMENT_ID)

    def before(identifier: str) -> str:
        return "" if identifier in inside else keyed(identifier)

    ids = [
        given
        if given is not None
        else original.id
        if original.id.startswith(_KEYED)  # given here before, to one of two alike
        else Document(content=content, meta=_with_masked(original.meta, texts, before)).id
        for original, content, texts, given in zip(
            originals, contents, meta_texts, chosen, strict=True
        )
    ]
    owners: dict[str, str] = {}
    for original, new in zip(originals, ids, strict=True):
        # The document this masker wrote keeps its id; of two others, the same one every time.
        owners[new] = min(owners.get(new, original.id), original.id, key=lambda i: (i != new, i))
    ids = [
        new if owners[new] == original.id else keyed(original.id)
        for original, new in zip(originals, ids, strict=True)
    ]
    twins = {original.id: new for original, new in zip(originals, ids, strict=True)}

    def after(identifier: str) -> str:
        return twins.get(identifier) or keyed(identifier)

    return [
        Document(
            id=new,
            content=content,
            meta=_with_masked(original.meta, texts, after),
            score=original.score,
        )
        for original, content, texts, new in zip(originals, contents, meta_texts, ids, strict=True)
    ]


def _message_texts(message: ChatMessage) -> list[str]:
    texts: list[str] = []
    for part in message._content:
        if isinstance(part, TextContent):
            texts.append(part.text)
        elif isinstance(part, ToolCall):
            texts.extend(_texts(part.arguments))
        elif isinstance(part, ReasoningContent):
            texts.append(part.reasoning_text)
    return texts


def _restored_message(message: ChatMessage, restore: Callable[[str], str]) -> ChatMessage:
    """Return an assistant's message with every text, tool argument and reasoning restored.

    Every part is kept, in its order: a reply of several texts, or with an image, keeps them all.
    """
    if not message.is_from(ChatRole.ASSISTANT):
        return message

    def part_restored(part: Any) -> Any:
        if isinstance(part, TextContent):
            return TextContent(restore(part.text))
        if isinstance(part, ToolCall):
            return dataclasses.replace(part, arguments=_restored(part.arguments, restore))
        if isinstance(part, ReasoningContent):
            return dataclasses.replace(part, reasoning_text=restore(part.reasoning_text))
        return part

    return dataclasses.replace(message, _content=[part_restored(p) for p in message._content])


__all__ = [
    "KEY_VARIABLE",
    "PolanonDocumentMasker",
    "PolanonQueryMasker",
    "PolanonRestorer",
    "PolanonStreamRestorer",
]
