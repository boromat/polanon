"""Code written for polanon 0.5.2 keeps working, and the newer calls give what the older ones do.

``public_api_0_5_2.json`` is the public API of the release, written by ``public_api.py`` from its
tag. Every name in it has to be there, and every call its signatures took has to be taken still.
"""

import asyncio
import hashlib
import importlib
import importlib.util
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import MappingProxyType

import pytest

import polanon
from polanon import (
    DEFAULT_ENABLED,
    WELL_KNOWN_NAMES,
    Allowlist,
    AnonymizationResult,
    Anonymizer,
    DenylistGuard,
    InMemoryMappingStore,
    MockJudge,
    NerModelUnavailableError,
    PersonNameGuard,
    Pseudonyms,
    RegexGuard,
    Span,
    StreamRestorer,
    default_guards,
    mask,
    mask_known_values,
    restore,
    sweep,
)
from polanon.docs import mask_file, mask_files
from polanon.index import mask_chunks, mask_query
from tests.public_api import described

HERE = Path(__file__).parent
RELEASED = json.loads((HERE / "public_api_0_5_2.json").read_text(encoding="utf-8"))
TEXT = "Jan Kowalski, PESEL 50810112354, prosi o fakturę."
ANSWER = "Szanowny Panie <OSOBA_1:wołacz>, PESEL <PESEL_1> i <OSOBA_9>."


@pytest.fixture(autouse=True)
def nothing_shared(monkeypatch):
    """`mask` keeps its guards for the process; a test must not get those of another."""
    monkeypatch.setattr(polanon, "_shared", {})


@pytest.fixture
def rules():
    return Anonymizer(default_guards(with_ner=False))


def problems(old, new):
    """Why a call the `old` parameters took might not be taken by the `new` ones."""
    kinds = {name: kind for name, kind, _ in new}
    defaults = {name: default for name, _, default in new}
    found = []
    for name, kind, default in old:
        if name not in kinds:
            found.append(f"{name} is gone")
        elif kinds[name] != kind:
            found.append(f"{name} was {kind} and is {kinds[name]}")
        elif default is not None and defaults[name] != default:
            found.append(f"{name} was {default} by default and is {defaults[name]}")
    old_order = [name for name, kind, _ in old if kind.startswith("POSITIONAL")]
    new_order = [name for name, kind, _ in new if kind.startswith("POSITIONAL")]
    if new_order[: len(old_order)] != old_order:
        found.append(f"the order was {old_order} and is {new_order}")
    known = {name for name, _, _ in old}
    found += [
        f"{name} is new and has no default"
        for name, kind, default in new
        if name not in known and default is None and not kind.startswith("VAR")
    ]
    return found


@pytest.mark.parametrize("module", sorted(RELEASED))
def test_every_call_the_release_took_is_taken_still(module):
    if module in ("polanon.gateway.app", "polanon.judge"):
        pytest.importorskip("httpx")
    current = importlib.import_module(module)
    broken = []
    for name, old in RELEASED[module].items():
        where = f"{module}.{name}"
        if not hasattr(current, name):
            broken.append(f"{where} is gone")
            continue
        new = described(getattr(current, name))
        if "bases" in old:
            broken += [f"{where} is no {b}" for b in old["bases"] if b not in new["bases"]]
        if "parameters" in old:
            broken += [f"{where}: {p}" for p in problems(old["parameters"], new["parameters"])]
        for member, parameters in old.get("members", {}).items():
            if member not in new["members"]:
                broken.append(f"{where}.{member} is gone")
            elif parameters is not None:
                broken += [
                    f"{where}.{member}: {p}" for p in problems(parameters, new["members"][member])
                ]
    assert not broken, "\n".join(broken)


@pytest.mark.parametrize(
    ("old", "new", "said"),
    [
        ([["a", "KEYWORD_ONLY", "1"]], [], "gone"),
        ([["a", "KEYWORD_ONLY", "1"]], [["a", "KEYWORD_ONLY", "2"]], "by default"),
        ([["a", "POSITIONAL_OR_KEYWORD", None]], [["a", "KEYWORD_ONLY", None]], "KEYWORD_ONLY"),
        ([], [["a", "KEYWORD_ONLY", None]], "no default"),
        (
            [["a", "POSITIONAL_OR_KEYWORD", None], ["b", "POSITIONAL_OR_KEYWORD", None]],
            [["b", "POSITIONAL_OR_KEYWORD", None], ["a", "POSITIONAL_OR_KEYWORD", None]],
            "order",
        ),
    ],
)
def test_the_comparison_sees_a_broken_call(old, new, said):
    assert said in " ".join(problems(old, new))


def test_the_names_of_the_release_are_exported_still():
    assert set(RELEASED["polanon"]) <= set(polanon.__all__)
    assert {"mask", "restore", "Mode", "Institutions", "UnknownBlocks"} <= set(polanon.__all__)
    assert all(hasattr(polanon, name) for name in polanon.__all__)


# The newer calls beside the older ones: both work and give the same.


def test_mask_gives_what_the_anonymizer_gives(rules):
    first = mask(TEXT, with_ner=False)
    assert first == rules.anonymize_sync(TEXT)
    later = "Odpisz Janowi Kowalskiemu i Annie Nowak."
    assert mask(later, first.mapping, with_ner=False) == rules.anonymize_sync(later, first.mapping)


def test_the_three_ways_to_restore_agree(rules):
    result = rules.anonymize_sync(TEXT)
    wanted = "Szanowny Panie Janie Kowalski, PESEL 50810112354 i <OSOBA_9>."
    assert Anonymizer.restore(ANSWER, result.mapping) == wanted
    assert restore(ANSWER, result.mapping) == wanted
    assert result.restore(ANSWER) == wanted


def test_an_anonymizer_without_guards_has_the_default_ones(monkeypatch):
    built = [RegexGuard()]
    monkeypatch.setattr(polanon, "default_guards", lambda: built)
    assert Anonymizer(institutions="masked").guards == built
    assert Anonymizer(None).guards == built
    assert Anonymizer([]).guards == []  # an empty list is a choice, not an omission


def test_an_allowlist_is_taken_as_a_list_of_names_and_as_before():
    guards = [DenylistGuard(["Wichura"]), PersonNameGuard()]
    made = Allowlist(["Zorza"])
    assert Anonymizer(guards, allowlist=made).allowlist is made
    assert Anonymizer(guards, allowlist=["Zorza"]).allowlist.allows("Zorzy")
    assert Anonymizer(guards, allowlist=WELL_KNOWN_NAMES).allowlist.allows("Facebooku")
    assert Anonymizer(guards).allowlist is None


def test_an_allowlist_of_the_callers_own_is_kept():
    class Own:
        def drop_allowed(self, spans, text):
            return []

    own = Own()
    anonymizer = Anonymizer([RegexGuard()], allowlist=own)
    assert anonymizer.allowlist is own
    assert anonymizer.anonymize_sync(TEXT).anonymized == TEXT


@pytest.mark.parametrize("wrong", ["Zorza", b"Zorza", 7])
def test_an_allowlist_that_is_no_list_is_refused(wrong):
    with pytest.raises(TypeError) as caught:
        Anonymizer([], allowlist=wrong)
    assert "Zorza" not in str(caught.value)


def test_sweep_takes_a_list_of_names_and_a_frozen_set():
    class Orgs(RegexGuard):
        def detect(self, text, enabled):
            return [Span(0, 5, "ORG", 0.85, "spacy_ner")] if "ORG" in enabled else []

    for allowlist in (Allowlist(["Zorza"]), ["Zorza"]):
        assert sweep("Zorza", {}, [Orgs()], DEFAULT_ENABLED, allowlist).is_clean
    assert not sweep("Zorza", {}, [Orgs()], {"ORG"}).is_clean


def test_a_file_is_masked_the_same_by_the_function_and_the_method(rules, tmp_path):
    source = tmp_path / "notatka.txt"
    source.write_text(TEXT, encoding="utf-8")
    known = {"<OSOBA_1>": "Anna Nowak"}
    by_function = mask_file(source, tmp_path / "a.txt", rules, known)
    by_method = rules.mask_file(source, tmp_path / "b.txt", known)
    assert by_method == by_function
    assert (tmp_path / "a.txt").read_bytes() == (tmp_path / "b.txt").read_bytes()
    assert b"<OSOBA_2>" in (tmp_path / "b.txt").read_bytes()
    old = mask_files([source], tmp_path / "c", rules, known, text_format="docx")
    assert rules.mask_files([source], tmp_path / "d", known, text_format="docx") == old
    assert (tmp_path / "c" / source.name).read_bytes() == (
        tmp_path / "d" / source.name
    ).read_bytes()


# A mapping of any kind is read everywhere, never modified, and a slip is named everywhere.

MAPPING_TAKERS = {
    "anonymize": lambda a, m, d: asyncio.run(a.anonymize(TEXT, m)).anonymized,
    "anonymize_sync": lambda a, m, d: a.anonymize_sync(TEXT, m).anonymized,
    "mask": lambda a, m, d: mask(TEXT, m, with_ner=False).anonymized,
    "turn": lambda a, m, d: a.turn(mapping=m).mask(TEXT),
    "mask_chunks": lambda a, m, d: a.mask_chunks([TEXT], m).texts[0],
    "mask_chunks function": lambda a, m, d: mask_chunks(a, [TEXT], m).texts[0],
    "mask_known_values": lambda a, m, d: mask_known_values(TEXT, m),
    "mask_file": lambda a, m, d: a.mask_file(d / "n.txt", d / "k.txt", m).anonymized,
    "mask_files": lambda a, m, d: (
        a.mask_files([d / "n.txt"], d / "out", m),
        (d / "out" / "n.txt").read_text(encoding="utf-8"),
    )[1],
}
MAPPING_READERS = {
    "Anonymizer.restore": lambda a, m: a.restore("<OSOBA_1>", m),
    "restore": lambda a, m: restore("<OSOBA_1>", m),
    "stream_restorer": lambda a, m: a.stream_restorer(m).feed("<OSOBA_1>"),
    "StreamRestorer": lambda a, m: StreamRestorer(m).feed("<OSOBA_1>"),
    "Anonymizer.sweep": lambda a, m: a.sweep("Jan Kowalski", m).is_clean and "Jan Kowalski",
    "sweep": lambda a, m: sweep("Jan Kowalski", m, a.guards, a.enabled).is_clean and "Jan Kowalski",
}


@pytest.mark.parametrize("kind", [dict, MappingProxyType])
@pytest.mark.parametrize("name", MAPPING_TAKERS)
def test_every_masking_call_takes_any_mapping(name, kind, rules, tmp_path):
    (tmp_path / "n.txt").write_text(TEXT, encoding="utf-8")
    values = {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": "50810112354"}
    masked = MAPPING_TAKERS[name](rules, kind(values), tmp_path)
    assert masked.strip() == "<OSOBA_1>, PESEL <PESEL_1>, prosi o fakturę."
    assert values == {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": "50810112354"}


@pytest.mark.parametrize("kind", [dict, MappingProxyType])
@pytest.mark.parametrize("name", MAPPING_READERS)
def test_every_restoring_call_takes_any_mapping(name, kind, rules):
    assert MAPPING_READERS[name](rules, kind({"<OSOBA_1>": "Jan Kowalski"})) == "Jan Kowalski"


@pytest.mark.parametrize("name", [*MAPPING_TAKERS, *MAPPING_READERS])
def test_a_result_in_place_of_its_mapping_is_named(name, rules, tmp_path):
    (tmp_path / "n.txt").write_text(TEXT, encoding="utf-8")
    result = rules.anonymize_sync(TEXT)
    call, given = (MAPPING_TAKERS | MAPPING_READERS)[name], [rules, result]
    if name in MAPPING_TAKERS:
        given.append(tmp_path)
    with pytest.raises(TypeError, match=r"pass result\.mapping") as caught:
        call(*given)
    assert "Kowalski" not in str(caught.value)
    assert not (tmp_path / "k.txt").exists()


def test_a_question_to_an_index_takes_any_mapping():
    anonymizer = Anonymizer(
        [RegexGuard()], pseudonyms=Pseudonyms(hashlib.sha256(b"synthetic").digest())
    )
    known = {"<PESEL_7>": "45831523452"}
    asked = anonymizer.mask_query(TEXT, InMemoryMappingStore(), MappingProxyType(known))
    assert asked == mask_query(anonymizer, TEXT, InMemoryMappingStore(), known)
    with pytest.raises(TypeError, match=r"pass result\.mapping"):
        anonymizer.mask_query(TEXT, InMemoryMappingStore(), asked)


def test_a_restorer_reads_the_mapping_as_it_grows():
    """An application that adds to its dict after taking a restorer relies on it."""
    mapping = {}
    for restorer in (StreamRestorer(mapping), Anonymizer.stream_restorer(mapping)):
        mapping.clear()
        assert restorer.mapping is mapping
        mapping["<OSOBA_1>"] = "Jan Kowalski"
        assert restorer.feed("<OSOBA_1>") == "Jan Kowalski"


# `mask` on its own: one model for the process, and no masking with less than was asked for.


def test_mask_builds_its_guards_once_also_from_many_threads(monkeypatch):
    built = []

    def guards(*, with_ner):
        built.append(with_ner)
        time.sleep(0.02)  # as loading does: every thread is asking by then
        return [RegexGuard()]

    monkeypatch.setattr(polanon, "default_guards", guards)
    barrier = threading.Barrier(8)
    masked = []

    def work():
        barrier.wait()
        masked.append(mask("PESEL 50810112354").anonymized)

    threads = [threading.Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert masked == ["PESEL <PESEL_1>"] * 8
    assert built == [True]
    mask("x", with_ner=False)
    assert built == [True, False]


def test_mask_keeps_nothing_between_conversations():
    mask(TEXT, with_ner=False)
    result = mask("Anna Nowak", with_ner=False)
    assert result.mapping == {"<OSOBA_1>": "Anna Nowak"}


def test_mask_without_the_model_refuses_and_names_its_own_option(monkeypatch):
    monkeypatch.setattr("importlib.util.find_spec", lambda name: None)
    with pytest.raises(NerModelUnavailableError) as caught:
        mask(TEXT)
    assert "or pass with_ner=False" in str(caught.value)
    assert "default_guards" not in str(caught.value)
    assert mask(TEXT, with_ner=False).anonymized.startswith("<OSOBA_1>")


def test_a_judge_and_a_result_behave_as_before():
    with pytest.raises(RuntimeError, match="await"):
        Anonymizer([], MockJudge()).anonymize_sync(TEXT)
    made = AnonymizationResult("a", "b", [], {}, 1, True, {"PERSON": 1})
    assert (made.judge_hits, made.judge_failed, made.entity_counts) == (1, True, {"PERSON": 1})
    with pytest.raises(TypeError, match=r"pass result\.anonymized"):
        made.restore(made)


USER = """
from collections.abc import Mapping
from pathlib import Path

from polanon import (
    DEFAULT_ENABLED, WELL_KNOWN_NAMES, Allowlist, AnonymizationResult, Anonymizer, Institutions,
    MappingStore, Mode, StreamRestorer, UnknownBlocks, default_guards, leaked_tokens, mask,
    mask_known_values,
    restore, sweep,
)
from polanon.docs import TextFormat, mask_file, mask_files


def older(a: Anonymizer, m: dict[str, str], store: MappingStore, p: Path) -> None:
    a.anonymize_sync("x", m)
    a.restore("x", m)
    a.stream_restorer(m)
    a.sweep("x", m)
    a.mask_chunks(["x"], m)
    a.mask_query("x", store, m)
    a.turn(mapping=m)
    StreamRestorer(m)
    mask_known_values("x", m)
    sweep("x", m, default_guards(), {"PESEL"}, Allowlist(["Zorza"]))
    mask_file(p, p, a, m)
    mask_files([p], p, a, m)
    Anonymizer(default_guards(), allowlist=Allowlist(WELL_KNOWN_NAMES))


def newer(
    a: Anonymizer, m: Mapping[str, str], store: MappingStore, p: Path,
    mode: Mode, institutions: Institutions, blocks: UnknownBlocks, form: TextFormat,
) -> str:
    a.stream_restorer(m)
    a.sweep("x", m)
    a.mask_chunks(["x"], m)
    a.mask_query("x", store, m)
    a.turn(mapping=m, unknown_blocks=blocks)
    StreamRestorer(m)
    mask_known_values("x", m)
    leaked_tokens({"x": 1}, m, default=str)
    default_guards(spacy_model=p)
    sweep("x", m, default_guards(mode=mode), DEFAULT_ENABLED, ["Zorza"])
    mask_file(p, p, a, m)
    a.mask_file(p, p, m)
    mapping: dict[str, str] = a.mask_files([p], p, m, text_format=form)
    Anonymizer(allowlist=WELL_KNOWN_NAMES, institutions=institutions)
    result: AnonymizationResult = mask("x", mapping)
    return result.restore(restore("x", m))
"""


def test_a_strict_type_checker_accepts_the_older_calls_and_the_newer_ones(tmp_path):
    if importlib.util.find_spec("mypy") is None:
        pytest.skip("the type checker runs in the jobs that have it")
    path = tmp_path / "user.py"
    path.write_text(USER, encoding="utf-8")
    done = subprocess.run(  # noqa: S603 - the type checker, on a file written above
        [sys.executable, "-m", "mypy", "--strict", "--cache-dir", str(tmp_path / "c"), str(path)],
        capture_output=True,
        text=True,
        cwd=HERE.parent,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
