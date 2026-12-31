"""What the performance round R74 won: what was read once is not read again for the same answer.

As in ``test_performance_r64.py``, work is counted, never seconds: those are for
``benchmarks/progi_wydajnosci.py``.
"""

from __future__ import annotations

import copy
import pickle
import random
import re
import sys
import threading
import tracemalloc
from array import array
from pathlib import Path

import pytest

from polanon import (
    Anonymizer,
    InternationalGuard,
    MaskedTurn,
    RegexGuard,
    Span,
    _matching,
    _remember_rules,
    _remembered,
    default_guards,
    merge_spans,
    pipeline,
    types,
)
from polanon._detection import detect
from polanon._remembered import RulesMemory, TextsKept, remembered_for
from polanon._view import detection_view
from polanon.gateway import _build
from polanon.gateway.__main__ import _parser
from polanon.guards.ner import NerGuard

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "benchmarks"))

import wydajnosc_audytu as wydajnosc  # noqa: E402

TEXT = "Dzwonił Jan Kowalski, PESEL 50810112354, tel. 601 234 567."


@pytest.fixture(autouse=True)
def _nothing_prepared():
    _matching.forget()
    yield
    _matching.forget()


@pytest.fixture
def read(monkeypatch):
    """The texts the guard of Polish identifiers reads."""
    texts = []
    detect_ = RegexGuard.detect

    def spy(self, text, enabled):
        texts.append(text)
        return detect_(self, text, enabled)

    monkeypatch.setattr(RegexGuard, "detect", spy)
    return texts


def _remembering(texts=100, **options):
    guards = default_guards(with_ner=False)
    limit = TextsKept(texts)
    _remember_rules(guards, limit)
    return Anonymizer(guards, **options), limit


# ---------- A469: a chat's history is read by the rules once ----------


def test_a469_a_text_sent_again_is_masked_the_same_and_not_read_again(read):
    masker, _ = _remembering()
    first = masker.anonymize_sync(TEXT)
    again = masker.anonymize_sync(TEXT)
    assert again == first
    assert again.spans == Anonymizer(default_guards(with_ner=False)).anonymize_sync(TEXT).spans
    assert read == [TEXT, TEXT]  # once by each of the two anonymizers


def test_a469_a_new_message_is_the_only_one_of_a_chat_that_is_read(read):
    masker, _ = _remembering()
    history = [{"role": "user", "content": f"{TEXT} Sprawa {n}."} for n in range(20)]
    turn = MaskedTurn(masker)
    turn.mask_messages(history[:19])
    read.clear()
    MaskedTurn(masker, mapping=turn.mapping).mask_messages(history)
    assert read == [history[19]["content"]]


def test_a469_a_type_switched_on_later_is_looked_for():
    masker, _ = _remembering(enabled={"PESEL"})
    assert masker.anonymize_sync(TEXT).mapping == {"<PESEL_1>": "50810112354"}
    masker.enabled.add("PHONE")
    assert set(masker.anonymize_sync(TEXT).mapping) == {"<PESEL_1>", "<TELEFON_1>"}
    masker.enabled.remove("PESEL")
    assert set(masker.anonymize_sync(TEXT).mapping) == {"<TELEFON_1>"}


def test_a469_what_decides_after_the_guards_is_asked_anew():
    text = "Umowa z Zorzabud sp. z o.o. z Radomia."
    guards = default_guards(with_ner=False)
    _remember_rules(guards, TextsKept(10))
    assert Anonymizer(guards).anonymize_sync(text).mapping
    allowed = Anonymizer(guards, allowlist=["Zorzabud sp. z o.o."])
    assert allowed.anonymize_sync(text).anonymized == text
    known = Anonymizer(guards).anonymize_sync(text, {"<MIEJSCE_7>": "Radomia"})
    assert "<MIEJSCE_7>" in known.anonymized


def test_a469_the_guard_of_the_model_says_how_many_texts_live(read):
    """``guards[-1].cache_texts = 0`` was the only way to turn the memory off up to 0.5.2."""
    guards = default_guards(with_ner=False)
    model = NerGuard()
    _remember_rules(guards, model)
    enabled = {"PESEL"}
    for _ in range(2):
        detect(TEXT, None, enabled, guards)
    assert len(read) == 1
    model.cache_texts = 0
    for _ in range(2):
        detect(TEXT, None, enabled, guards)
    assert len(read) == 3
    memory = guards[0]._memory
    assert not memory._texts
    assert memory._spans == 0


def test_a469_the_rules_alone_and_a_guard_of_your_own_remember_nothing():
    assert all(guard._memory is None for guard in default_guards(with_ner=False))

    class Own(RegexGuard):
        pass

    guards = [Own(), InternationalGuard()]
    _remember_rules(guards, TextsKept(5))
    assert guards[0]._memory is None
    assert guards[1]._memory is not None


@pytest.mark.parametrize("options", [["--rules-only"], ["--rules-only", "--forget-texts"]])
def test_a469_a_gateway_of_rules_alone_remembers_unless_told_to_forget(options, read):
    args = _parser().parse_args(options)
    masker, _ = _build.anonymizer(args, {})
    for _ in range(2):
        masker.anonymize_sync(TEXT)
    assert len(read) == (2 if "--forget-texts" in options else 1)


def test_a469_one_client_learns_nothing_of_anothers_texts(read):
    masker, _ = _remembering()
    for client in ("a", "b", "a"):
        with remembered_for(client):
            masker.anonymize_sync(TEXT)
    assert len(read) == 2


def test_a469_a_text_is_kept_as_a_digest_and_places():
    masker, _ = _remembering()
    masker.anonymize_sync(TEXT)
    kept = repr(masker.guards[0]._memory._texts)
    assert "Span(" in kept
    for word in re.findall(r"\w{3,}", "Jan Kowalski 50810112354 601 234 567"):
        assert word not in re.sub(r"[0-9a-f]{64}", "", kept)


def test_a469_the_memory_has_a_limit_of_texts_and_of_spans(monkeypatch):
    memory = RulesMemory(TextsKept(3))
    keys = [memory.key(f"tekst {n}", {"PESEL"}) for n in range(5)]
    for key in keys[:3]:
        memory.keep(key, "regex_pl", [Span(0, 1, "PESEL")])
    assert memory.found(keys[0], "regex_pl") == [Span(0, 1, "PESEL")]  # used last from now on
    memory.keep(keys[3], "regex_pl", [])
    assert memory.found(keys[1], "regex_pl") is None
    assert memory.found(keys[0], "regex_pl") is not None
    assert memory._spans == 2
    monkeypatch.setattr(_remembered, "SPANS_KEPT", 5)
    memory.keep(keys[4], "regex_pl", [Span(n, n + 1, "PESEL") for n in range(4)])
    assert memory._spans <= 5
    assert memory.found(keys[4], "regex_pl") is not None
    memory.keep(keys[4], "regex_pl", [Span(n, n + 1, "PESEL") for n in range(9)])
    assert not memory._texts  # one text past the limit alone is not kept
    assert memory._spans == 0


def test_a469_a_copy_for_another_process_starts_empty():
    masker, _ = _remembering()
    masker.anonymize_sync(TEXT)
    memory = masker.guards[0]._memory
    for copied in (pickle.loads(pickle.dumps(memory)), copy.deepcopy(memory)):  # noqa: S301
        assert not copied._texts
        assert copied._limit.cache_texts == 100


def test_a469_threads_that_ask_for_other_types_get_their_own():
    """The set of types is shared by the texts: the wrong one in a key would be a leak."""
    guards = default_guards(with_ner=False)
    _remember_rules(guards, TextsKept(1000))
    wrong = []
    alone = default_guards(with_ner=False)
    expected = {
        (kind, n): detect(f"{TEXT} {n}", None, {kind}, alone)
        for kind in ("PESEL", "PHONE")
        for n in range(5)
    }
    assert all(expected.values())

    def work(kind):
        for n in range(150):
            found = detect(f"{TEXT} {n % 5}", None, {kind}, guards)
            if found != expected[kind, n % 5]:
                wrong.append(kind)

    threads = [threading.Thread(target=work, args=(k,)) for k in ("PESEL", "PHONE") * 3]
    interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    finally:
        sys.setswitchinterval(interval)
    assert not wrong


def test_a469_the_types_of_a_key_are_read_once(monkeypatch):
    """Another thread asks for other types while this one takes the digest of its text."""
    memory = RulesMemory(TextsKept(10))
    digest = _remembered.text_digest

    def interrupted(text):
        monkeypatch.setattr(_remembered, "text_digest", digest)
        memory.key("inny", {"PHONE"})
        return digest(text)

    monkeypatch.setattr(_remembered, "text_digest", interrupted)
    assert memory.key("ten", {"PESEL"})[1] == {"PESEL"}


# ---------- A470: where the characters of a view stand ----------


def test_a470_a_text_with_a_no_break_space_takes_little_more_than_one_without():
    text = wydajnosc.korpusy()["umowa"]
    masker = Anonymizer(default_guards(with_ner=False))
    peaks = []
    for written in (text, text.replace("tel. ", "tel.\u00a0")):
        masker.anonymize_sync(written)
        _matching.forget()
        tracemalloc.start()
        try:
            masker.anonymize_sync(written)
            peaks.append(tracemalloc.get_traced_memory()[1] / 2**20)
        finally:
            tracemalloc.stop()
    assert peaks[1] - peaks[0] < 1.0  # 3.8 before
    view = detection_view("tel.\u00a0601")
    assert view.starts == array("I", range(8))
    assert view.ends == array("I", range(1, 9))


# ---------- A471: a conversation's tokens are read once ----------


def _conversation(los, people):
    """A mapping in any order, with two tokens for one value and surnames among them."""
    entries = []
    for n, name in enumerate(wydajnosc.losowe_osoby(people, los), 1):
        entries.append((f"<OSOBA_{n}>", name))
        if los.random() < 0.3:
            entries.append((f"<OSOBA_{n}:nazwisko>", name.split()[-1]))
        if los.random() < 0.3:
            entries.append((f"<OSOBA_{los.randint(100, 10**7)}>", name.upper()))
        if los.random() < 0.3:
            entries.append((f"<PESEL_{los.randint(1, 60)}>", wydajnosc.pesel(los)))
        if los.random() < 0.2:
            entries.append((f"<FIRMA_{los.randint(1, 60)}>", name))
        if los.random() < 0.1:
            entries.append((f"<MIEJSCE_{n}>", f"<MIEJSCE_{n}>"))
    los.shuffle(entries)
    return list(dict(entries).items())


def test_a471_a_mapping_read_in_parts_tells_what_it_tells_read_at_once():
    los = random.Random(471)  # noqa: S311
    for _ in range(60):
        entries = _conversation(los, los.randint(1, 25))
        at_once = pipeline._Held()
        at_once.read(entries)
        in_parts = pipeline._Held()
        cursor = 0
        while cursor < len(entries):
            size = los.randint(1, 9)
            in_parts.read(entries[cursor : cursor + size])
            cursor += size
        assert in_parts == at_once


def test_a471_only_what_is_new_in_a_mapping_is_read(monkeypatch):
    masker = Anonymizer(default_guards(with_ner=False))
    people = dict(_conversation(random.Random(1), 200))  # noqa: S311
    sizes = []
    read = pipeline._Held.read
    monkeypatch.setattr(
        pipeline._Held, "read", lambda self, new: (sizes.append(len(new)), read(self, new))[1]
    )
    first = masker.anonymize_sync("Dzwonił Szczepan Wichrowski.", people)
    masker.anonymize_sync("Dzwonił Szczepan Wichrowski.", first.mapping)
    masker.anonymize_sync("Pisał Szczepan Wichrowski.", first.mapping)
    assert sizes == [len(people), 1]


def test_a471_what_one_text_adds_stays_out_of_what_is_prepared():
    mapping = {"<OSOBA_1>": "Jan Kowalski"}
    masker = Anonymizer(default_guards(with_ner=False))
    texts = ["Dzwoniła Anna Nowak.", "Dzwoniła Ewa Lis."]
    for text in texts:
        assert "<OSOBA_2>" in masker.anonymize_sync(text, mapping).anonymized
    assert next(held for _, held in pipeline._latest_held).counters == {"OSOBA": 1}
    _matching.forget()
    assert not pipeline._latest_held


# ---------- A472: values searched for one by one, and detections settled in groups ----------


def test_a472_a_value_is_found_where_a_pattern_finds_it():
    los = random.Random(472)  # noqa: S311
    for _ in range(3000):
        text = "".join(los.choices("ab.", k=los.randint(0, 30)))
        needle = "".join(los.choices("ab.", k=los.randint(1, 4)))
        expected = [match.start() for match in re.finditer(re.escape(needle), text)]
        assert _matching._each(text, needle) == expected


def test_a472_no_tables_are_built_where_searching_one_by_one_is_faster():
    names = [f"osobowa{n}" for n in range(1000)]
    for text, count in (("x" * 1500, 1000), ("x" * 50_000, 320)):
        _matching.occurrences(text, names[:count])
        assert _matching._prepared_tables.cache_info().currsize == 0
    _matching.occurrences("x" * 50_000, names)
    assert _matching._prepared_tables.cache_info().currsize == 1


def _merged_all_together(spans, text):
    """`merge_spans` as it was: every detection against all those kept so far."""
    kept = []
    ranked = sorted(
        types._join_same_type(types._without_parts_of_secrets(spans)),
        key=lambda item: (-item[1].score, -item[1].length, item[1].start, item[0]),
    )
    for _, candidate in ranked:
        kept = sorted([*kept, *types._uncovered_parts(candidate, kept, text)])
    return types._with_initials_joined(kept, text)


def test_a472_detections_settled_in_groups_are_settled_as_all_together():
    los = random.Random(4720)  # noqa: S311
    letters = "aB. 7\n-"
    for _ in range(4000):
        text = "".join(los.choices(letters, k=60))
        spans = []
        for _ in range(los.randint(0, 12)):
            start = los.randint(0, 59)
            end = min(60, start + los.choice([0, 1, 3, 6, 25]))
            kind = los.choice(["PERSON", "PHONE", "SECRET", "ORG"])
            spans.append(Span(start, end, kind, los.choice([0.5, 0.9, 1.0]), los.choice("xy")))
        assert merge_spans(spans, text) == _merged_all_together(spans, text)
        assert merge_spans(spans) == _merged_all_together(spans, None)


def test_a472_detections_that_stand_apart_are_not_compared(monkeypatch):
    compared = []
    parts = types._uncovered_parts
    monkeypatch.setattr(
        types, "_uncovered_parts", lambda *given: compared.append(1) or parts(*given)
    )
    apart = [Span(n * 10, n * 10 + 5, "PESEL") for n in range(1000)]
    assert merge_spans(apart[::-1]) == apart
    assert not compared


# ---------- A473: what the model is, asked once ----------


def test_a473_the_description_of_the_model_is_read_once():
    asked = []

    class Model:
        lang = "pl"

        @property
        def meta(self):
            asked.append(1)
            return {"name": "core_news_md"}

    guard = NerGuard()
    guard._nlp = Model()
    assert guard._filters_by_ml()
    assert guard._filters_by_ml()
    assert len(asked) == 1
    guard._nlp = type("Other", (), {"lang": "en", "meta": {"name": "core_news_md"}})()
    assert not guard._filters_by_ml()  # another model is asked about anew
    guard._nlp = Model()
    guard.mode = "paranoid"
    assert not guard._filters_by_ml()
