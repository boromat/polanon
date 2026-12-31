"""What the performance round R55 won: a conversation's values are worked out once, not per text.

As in ``test_performance_r47.py``, work is counted and memory measured, never seconds: those are for
``benchmarks/progi_wydajnosci.py``.
"""

from __future__ import annotations

import random
import sys
import tracemalloc
from pathlib import Path

import pytest

from polanon import Anonymizer, _inflection, _matching, default_guards, leaked_tokens, pipeline
from polanon.guards import _first_look, names_pl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "benchmarks"))

import wydajnosc_audytu as wydajnosc  # noqa: E402

MASKER = Anonymizer(default_guards(with_ner=False))


def _people(count, seed=55):
    names = wydajnosc.losowe_osoby(count, random.Random(seed))  # noqa: S311
    return {f"<OSOBA_{n}>": name for n, name in enumerate(names, 1)}


@pytest.fixture(autouse=True)
def _nothing_prepared():
    _matching.forget()
    yield
    _matching.forget()


@pytest.fixture
def remembered(monkeypatch):
    """Every value whose parts and forms were gone through."""
    calls = []
    remember = pipeline._Known.remember

    def spy(self, value, entity_type, *, trusted):
        calls.append(value)
        remember(self, value, entity_type, trusted=trusted)

    monkeypatch.setattr(pipeline._Known, "remember", spy)
    return calls


# ---------- A364: the known values of a mapping ----------


def test_a364_the_values_of_a_mapping_are_gone_through_once_for_many_texts(remembered):
    people = _people(200)
    for number in range(30):
        MASKER.anonymize_sync(f"Dziękujemy za przesłanie dokumentów ({number}).", people)
    assert len(remembered) == 200  # 6000 before


def test_a364_a_conversation_that_grows_goes_through_each_person_a_few_times(remembered):
    per_message = []
    for count in (20, 80):
        _matching.forget()
        remembered.clear()
        mapping = {}
        for name in _people(count).values():
            mapping = MASKER.anonymize_sync(f"Dzwonił {name}.", mapping).mapping
        per_message.append(len(remembered) / count)
    assert per_message[1] <= per_message[0] + 0.5  # it grew with the conversation before


def test_a364_values_added_to_a_grown_mapping_are_those_of_one_prepared_whole():
    entries = [*_people(60).items(), ("<EMAIL_1>", "jan.kowalski@example.com")]
    entries += [("<OSOBA_61>", "Paweł Wróbel"), ("<OSOBA_61:nazwisko:celownik>", "Wróblowi")]
    entries += [("<MIEJSCE_1>", "Wróbla"), ("<TWOJE_IMIE>", "<TWOJE_IMIE>"), ("klucz", "Radom")]
    for size in (1, 7, 40, 61, 62, 63, 64, len(entries)):
        grown = pipeline._known_from(dict(entries[:size]))
    assert len(pipeline._latest) == 1  # each took the place of the one it grew from
    _matching.forget()
    whole = pipeline._known_from(dict(entries))
    assert grown == whole
    assert list(grown.values.items()) == list(whole.values.items())
    assert "wrobla" not in whole.forms  # a known value is masked as one


def test_a364_what_one_text_adds_is_not_known_in_the_next():
    people = _people(3)
    known = pipeline._known_from(people)
    known.remember("Szczepan Żółw", "PERSON", trusted=True)
    assert not pipeline._known_from(people).holds("Szczepan Żółw", "PERSON")
    MASKER.anonymize_sync("Dzwonił Jan Wichrowski.", people)
    assert MASKER.anonymize_sync("Wichrowski", people).anonymized == "Wichrowski"


def test_a364_nothing_prepared_is_kept_after_forget():
    people = _people(5)
    MASKER.anonymize_sync("Dzwonił Jan Kowalski.", people)
    leaked_tokens("Dzień dobry", people)
    kept = (_matching._needle, pipeline._values_with_parts, _inflection._declined)
    assert pipeline._latest
    assert all(prepared.cache_info().currsize for prepared in kept)
    _matching.forget()
    assert not pipeline._latest
    assert not any(prepared.cache_info().currsize for prepared in kept)


def test_a364_only_the_latest_mappings_stay_prepared():
    for seed in range(20):
        pipeline._known_from(_people(2, seed))
    assert len(pipeline._latest) == pipeline._PREPARED


def test_a364_the_mapping_is_not_read_for_a_text_with_nothing_to_mask(monkeypatch):
    read = []
    number = pipeline._number
    monkeypatch.setattr(pipeline, "_number", lambda token: read.append(token) or number(token))
    people = _people(50)
    result = MASKER.anonymize_sync("Wpis <OSOBA_90> i <TWOJE_IMIE_7>.", people)
    assert read == []
    assert result.mapping == {
        **people,
        "<OSOBA_90>": "<OSOBA_90>",
        "<TWOJE_IMIE_7>": "<TWOJE_IMIE_7>",
    }
    result = MASKER.anonymize_sync("Wpis <OSOBA_90>, dzwonił Szczepan Żółw.", people)
    assert result.anonymized == "Wpis <OSOBA_90>, dzwonił <OSOBA_91>."  # the number is taken


# ---------- A365: the tables of the one-pass search ----------


def _naive(haystack, needle):
    found, start = [], haystack.find(needle)
    while start >= 0:
        found.append(start)
        start = haystack.find(needle, start + len(needle))
    return found


@pytest.mark.parametrize("letters", ["ab", "abc ", "abcdefgh"])
def test_a365_every_way_of_searching_finds_what_a_plain_search_does(letters):
    """Few values and many, alike in few letters and in many, in a short text and a long one."""
    los = random.Random(365)  # noqa: S311
    found_any = 0
    for _ in range(60):
        wanted = ["".join(los.choices(letters, k=los.randint(1, 14))) for _ in range(150)]
        wanted += [wanted[0], "a" * 40, *("abcd" + "a" * size for size in range(20))]
        for size in (40, 900):
            pieces = los.choices([*wanted, *letters], k=size // 6)
            haystack = "".join(pieces)[:size]
            expected = [_naive(haystack, needle) for needle in wanted]
            assert _matching.occurrences(haystack, wanted) == expected
            found_any += sum(map(bool, expected))
    assert found_any > 500


def test_a365_a_short_message_builds_no_tables():
    MASKER.anonymize_sync("Dziękujemy za przesłanie dokumentów.", _people(300))
    assert _matching._prepared_tables.cache_info().misses == 0


# ---------- A366: a list of names ----------


def test_a366_a_name_is_declined_once_for_all_its_cases(monkeypatch):
    calls = []
    decline = names_pl.decline_masculine
    monkeypatch.setattr(names_pl, "decline_masculine", lambda n: calls.append(n) or decline(n))
    forms = _inflection.surname_forms("Tadeusz Wichrowicz")
    assert [form for _, form in forms] == [
        "Wichrowicz",
        "Wichrowicz",
        "Wichrowicza",
        "Wichrowiczowi",
        "Wichrowicza",
        "Wichrowiczem",
        "Wichrowiczu",
        "Wichrowiczu",
    ]
    assert calls.count("wichrowicz") == 1  # 7 before


def test_a366_no_word_that_opens_a_person_is_passed_over(monkeypatch):
    """The first look at a word must let through every word :func:`_person_at` finds anybody at."""
    may_open = names_pl._may_open_a_person
    person_at = names_pl._person_at
    passed_over = []

    def look(words, index):
        may = may_open(words, index)
        if not may:
            passed_over.append(1)
            assert person_at(text, words, index, 0) is None, words[index]
        return may

    monkeypatch.setattr(names_pl, "_may_open_a_person", look)
    guard = names_pl.PersonNameGuard()
    los = random.Random(366)  # noqa: S311
    pieces = "pan Pani dr. mec. lek. med. prezes dyrektor J. A.M. Jan Anna maja KOT Kowalski Nowak"
    pieces += " Wróblowi Nowak-Kępa Żółw umowa Umowa faktura: , ; . \n Klient: Szanowny"
    for _ in range(3000):
        text = " ".join(los.choices(pieces.split(" "), k=9))
        guard.detect(text, {"PERSON"})
    assert len(passed_over) > 3000


# ---------- A363: the words of a text, each once ----------


def test_a363_the_words_of_a_text_come_in_its_order():
    """In the order of a set, the time a table took to read hung on the hash seed of the process."""
    text = "Miasto;Kwota\nRadom;7 Radom;8\nmiasto gdynia RADOM;7"
    assert _first_look.distinct_words(text) == "miasto;kwota radom;7 radom;8 miasto gdynia"


# ---------- the memory of a list of values ----------


@pytest.mark.parametrize(("name", "limit"), [("500 PESEL", 1.85), ("500 nazwisk", 3.45)])
def test_a365_a_list_of_values_takes_less_memory_than_it_did(name, limit):
    text = wydajnosc.korpusy()[name]
    MASKER.anonymize_sync("Rozgrzewka: Jan Kowalski, PESEL 50810112354.")
    _matching.forget()
    tracemalloc.start()
    try:
        MASKER.anonymize_sync(text)
        peak = tracemalloc.get_traced_memory()[1] / 2**20
    finally:
        tracemalloc.stop()
    assert peak < limit  # 2.0 and 3.6 before
