"""What was renamed since polanon 0.5.2 works under its old name and says what the new one is.

The older calls below are written as code for 0.5.2 wrote them, positional arguments included, and
pass on that release too. ``test_api_compatibility.py`` compares every signature with the release.
"""

import hashlib
import importlib
import inspect
import re
import subprocess
import sys
import warnings
from pathlib import Path

import pytest

import polanon
from polanon import (
    DEFAULT_ENABLED,
    Allowlist,
    AnonymizationResult,
    Anonymizer,
    DenylistGuard,
    InMemoryMappingStore,
    MaskedTurn,
    MockJudge,
    Pseudonyms,
    Span,
    StreamRestorer,
    default_guards,
    leaked_tokens,
    mask_known_values,
    merge_spans,
    stored_mapping,
    sweep,
    token_for,
    token_instructions,
    tokens_in,
)
from polanon.docs import extract_text, mask_file, mask_files, ocr
from polanon.docs.mask import masked_name
from polanon.report import replacement_report

ROOT = Path(__file__).parent.parent
TEXT = "Jan Kowalski, PESEL 50810112354"
MASKED = "<OSOBA_1>, PESEL <PESEL_1>"
KNOWN = {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": "50810112354"}


@pytest.fixture
def rules():
    return Anonymizer(default_guards(with_ner=False))


@pytest.fixture
def note(tmp_path):
    path = tmp_path / "notatka.txt"
    path.write_text(TEXT, encoding="utf-8")
    return path


# The old names: they work, warn once, name their successor and point at the caller's line.


def old_counts(anonymizer):
    turn = anonymizer.turn()
    turn.mask(TEXT)
    return turn.counts(), turn.value_counts


def old_ocr_check(anonymizer):
    return ocr.is_available(), importlib.import_module("polanon.docs").ocr_available()


DEPRECATED = {
    "MaskedTurn.counts()": (old_counts, "MaskedTurn.value_counts"),
    "polanon.docs.ocr.is_available": (old_ocr_check, "polanon.docs.ocr_available"),
}


@pytest.mark.parametrize("name", DEPRECATED)
def test_a_deprecated_name_works_and_names_the_new_one(name, rules):
    call, successor = DEPRECATED[name]
    with pytest.warns(DeprecationWarning, match=re.escape(name)) as caught:
        old, new = call(rules)
    assert old == new
    assert len(caught) == 1
    message = str(caught[0].message)
    assert message.startswith(name)
    assert message.endswith(successor)
    assert caught[0].filename == __file__


def test_the_old_ocr_check_is_imported_and_forgets_its_answer_as_before():
    with pytest.warns(DeprecationWarning, match="ocr_available") as caught:
        from polanon.docs.ocr import is_available
    assert caught[0].filename == __file__
    is_available()
    is_available.cache_clear()
    assert is_available.cache_info().currsize == 0


def test_a_name_the_ocr_module_never_had_is_still_an_error():
    with pytest.raises(AttributeError, match="no attribute 'is_there'"):
        ocr.is_there  # noqa: B018 - reading the attribute is the test


def test_a_turn_counts_values_and_a_result_the_places_they_were_masked_in(rules):
    twice = f"{TEXT}. Jan Kowalski dzwonił."
    turn = rules.turn()
    turn.mask(twice)
    assert turn.value_counts == {"PERSON": 1, "PESEL": 1}
    assert rules.anonymize_sync(twice).entity_counts == {"PERSON": 2, "PESEL": 1}


# Everything else 0.5.2 took is taken without a warning, and the library calls no old name itself.


def older_index(anonymizer, note):
    stable = Anonymizer(
        anonymizer.guards, None, pseudonyms=Pseudonyms(hashlib.sha256(b"synthetic").digest())
    )
    store = InMemoryMappingStore()
    (passage,) = stable.index_chunks([TEXT], store).texts
    question = stable.mask_query(TEXT, store, {}, lookup=False)
    return question.anonymized == passage and set(stored_mapping(store, passage)) == tokens_in(
        passage
    )


def older_files(anonymizer, note):
    one, more = note.parent / "kopia.txt", note.parent / "kopie"
    result = mask_file(note, one, anonymizer, None)
    mapping = mask_files([note], more, anonymizer, {}, text_format="txt")
    return (
        extract_text(one, max_chars=100) == MASKED
        and result.mapping == mapping == KNOWN
        and masked_name(note, "txt") == note.name
    )


def older_turn(anonymizer, note):
    turn = MaskedTurn(anonymizer, known=["Klub Orlik"], mapping={}, unknown_blocks="drop")
    masked = turn.mask_messages([{"role": "user", "content": TEXT}])
    return (
        masked == [{"role": "user", "content": MASKED}]
        and turn.mask_data({"kto": "Jan Kowalski"}) == {"kto": "<OSOBA_1>"}
        and turn.restore_data({"kto": "<OSOBA_1>"}, as_held=True) == {"kto": "Jan Kowalski"}
        and turn.restore(turn.mask("Klub Orlik")) == "Klub Orlik"
        and turn.unknown_tokens("<OSOBA_9>") == ["<OSOBA_9>"]
        and turn.sweep(TEXT).is_clean
    )


OLDER = {
    "anonymize_sync": lambda a, n: a.anonymize_sync(TEXT, {}).anonymized == MASKED,
    "restore": lambda a, n: Anonymizer.restore(MASKED, KNOWN) == TEXT,
    "stream_restorer": lambda a, n: (
        Anonymizer.stream_restorer(KNOWN).feed("<PESEL_1> ") == "50810112354 "
    ),
    "StreamRestorer": lambda a, n: (
        StreamRestorer(KNOWN, escape=str.upper).feed("<OSOBA_1> ") == "JAN KOWALSKI "
    ),
    "Anonymizer.sweep": lambda a, n: a.sweep(TEXT, KNOWN).is_clean,
    "sweep": lambda a, n: (
        sweep(TEXT, KNOWN, a.guards, set(DEFAULT_ENABLED), Allowlist(["Zorza"])).is_clean
    ),
    "mask_chunks": lambda a, n: a.mask_chunks([TEXT], None).texts == [MASKED],
    "index": older_index,
    "files": older_files,
    "turn": older_turn,
    "settings": lambda a, n: (
        Anonymizer(
            [DenylistGuard(["Wichura"])],
            MockJudge({"x": "PERSON"}),
            enabled={"ORG"},
            judge_fallback="block",
            allowlist=Allowlist(["Zorza"]),
            institutions="masked",
        ).enabled
        == {"ORG"}
    ),
    "mask_known_values": lambda a, n: mask_known_values(TEXT, KNOWN) == MASKED,
    "leaked_tokens": lambda a, n: leaked_tokens({"a": TEXT}, KNOWN) == ["<OSOBA_1>", "<PESEL_1>"],
    "report": lambda a, n: len(replacement_report(KNOWN, MASKED).rows) == 2,
    "types": lambda a, n: (
        merge_spans([Span(0, 3, "PERSON", 0.9, "x")])[0].length == 3
        and AnonymizationResult("a", "b", [], {}).entity_counts == {}
        and token_for("PERSON", 1) == "<OSOBA_1>"
        and "OSOBA_1" in token_instructions("en")
    ),
}


@pytest.mark.parametrize("name", OLDER)
def test_an_older_call_works_without_a_warning(name, rules, note):
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        assert OLDER[name](rules, note)


def test_the_library_calls_no_deprecated_name_itself():
    # Where Python finds the package: the source tree is moved aside when the wheel is tested, and
    # this passed there with nothing read.
    library = Path(polanon.__file__).parent
    files = sorted(library.rglob("*.py"))
    assert len(files) > 20
    used = [
        f"{path.relative_to(library)}:{number}"
        for path in files
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if re.search(r"\bturn\.counts\(|\bocr\.is_available\b", line) and "deprecated" not in line
    ]
    assert not used


def test_the_first_import_warns_of_nothing():
    code = (
        "import polanon, polanon.docs, polanon.report\n"
        "a = polanon.Anonymizer(polanon.default_guards(with_ner=False))\n"
        f"print(a.anonymize_sync({TEXT!r}).anonymized)"
    )
    done = subprocess.run(  # noqa: S603 - this Python, on the lines above
        [sys.executable, "-W", "error::DeprecationWarning", "-c", code],
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )
    assert (done.returncode, done.stdout.strip()) == (0, MASKED), done.stderr


# The defaults: none is shared between calls, and None is refused where it could hide a mistake.


def public_functions():
    for module in ("polanon", "polanon.docs", "polanon.report", "polanon.keyfile"):
        found = importlib.import_module(module)
        for name in getattr(found, "__all__", None) or vars(found):
            value = getattr(found, name)
            if name.startswith("_") or not getattr(value, "__module__", "").startswith("polanon"):
                continue
            if inspect.isfunction(value):
                yield f"{module}.{name}", value
            elif inspect.isclass(value):
                for member in vars(value):
                    method = getattr(value, member)
                    if inspect.isfunction(method) and (member == "__init__" or member[0] != "_"):
                        yield f"{module}.{name}.{member}", method


def test_no_default_is_shared_between_calls_and_every_name_is_in_snake_case():
    functions = dict(public_functions())
    assert {"polanon.mask", "polanon.Anonymizer.__init__", "polanon.docs.mask_file"} <= set(
        functions
    )
    wrong = [
        f"{where}({one})"
        for where, function in functions.items()
        for one in inspect.signature(function).parameters.values()
        if isinstance(one.default, list | dict | set) or not re.fullmatch(r"_?[a-z0-9_]+", one.name)
    ]
    assert not wrong


@pytest.mark.parametrize(
    "call",
    [
        lambda a: default_guards(with_ner=False, denylist=None),
        lambda a: a.turn(known=None),
    ],
)
def test_none_in_place_of_a_list_of_sensitive_values_is_refused_by_name(call, rules):
    """A setting that failed to load must not leave the names it holds in clear."""
    with pytest.raises(TypeError, match="not None: leave it out"):
        call(rules)


def test_what_holds_a_mapping_is_not_taken_for_one(rules):
    turn = rules.turn()
    turn.mask(TEXT)
    for holder in (turn, rules.mask_chunks([TEXT]), StreamRestorer(KNOWN)):
        for call in (rules.anonymize_sync, rules.restore):
            with pytest.raises(TypeError, match=r"pass the \.mapping of the") as caught:
                call(MASKED, holder)
            assert "Kowalski" not in str(caught.value)
        assert rules.restore(MASKED, holder.mapping) == TEXT
