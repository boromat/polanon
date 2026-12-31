"""What the performance round R64 won: a text pays for what it may hold, not for what is known.

As in ``test_performance_r55.py``, work is counted, never seconds: those are for
``benchmarks/progi_wydajnosci.py``. The first looks added in R64 are proved with the others, in
``test_performance_r47.py``.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

import pytest

from polanon import Anonymizer, _matching, default_guards, leaked_tokens, pipeline
from polanon._view import detection_view
from polanon.guards import _first_look, names_pl, recognizers_pl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "benchmarks"))

import wydajnosc_audytu as wydajnosc  # noqa: E402

MASKER = Anonymizer(default_guards(with_ner=False))
CARD = "4111 1111 1111 1111"  # the number card makers print in examples


@pytest.fixture(autouse=True)
def _nothing_prepared():
    _matching.forget()
    yield
    _matching.forget()


def _people(count, seed=64):
    names = wydajnosc.losowe_osoby(count, random.Random(seed))  # noqa: S311
    return {f"<OSOBA_{n}>": name for n, name in enumerate(names, 1)}


@pytest.fixture
def searched(monkeypatch):
    """How many values each search of a text looked for."""
    counts = []
    find = _matching._find

    def spy(text, haystack, found):
        counts.append(len(found))
        return find(text, haystack, found)

    monkeypatch.setattr(_matching, "_find", spy)
    return counts


# ---------- A430: the values of a conversation by their first characters ----------


def test_a430_a_message_is_searched_only_for_the_values_it_may_hold(searched):
    people = _people(800)
    text = "Dziękujemy za przesłanie dokumentów w tej sprawie."
    assert MASKER.anonymize_sync(text, people).anonymized == text
    assert leaked_tokens(text, people) == []
    assert len(searched) == 2
    assert max(searched) < 100  # about 1600 before: every name and every surname


def test_a430_a_name_that_joins_the_conversation_is_indexed_beside_the_others():
    people = _people(300)
    MASKER.anonymize_sync("Dzień dobry.", people)
    before = pipeline._latest[0][1].index
    prepared = _matching._needle.cache_info().misses
    grown = {**people, "<OSOBA_301>": "Szczepan Wichrowski"}
    assert MASKER.anonymize_sync("Dzwonił Wichrowski.", grown).anonymized == (
        "Dzwonił <OSOBA_301:nazwisko>."
    )
    index = pipeline._latest[0][1].index
    assert index.needles[: len(before.needles)] == before.needles
    assert [n.written for n in index.needles[len(before.needles) :]] == [
        "Szczepan Wichrowski",
        "Wichrowski",
    ]
    # None of the 300 people is prepared again.
    assert _matching._needle.cache_info().misses - prepared <= 4


def test_a430_an_index_that_grew_leaves_the_one_it_grew_from_alone():
    first = _matching.NeedleIndex(_matching.needles([("Wichrowski", "PERSON")]))
    second = _matching.NeedleIndex(_matching.needles([("Wichura", "PERSON")]), first)
    text = "Wichrowski, Wichura"
    haystack = _matching.Haystack(text, None)
    assert [n.written for n in first.may_stand_in(text, haystack)] == ["Wichrowski"]
    assert [n.written for n in second.may_stand_in(text, haystack)] == ["Wichrowski", "Wichura"]


VALUES = [
    ("Jan Kowalski", "PERSON"),
    ("Lis", "PERSON"),
    ("Ż", "PERSON"),
    ("İlker Żuk", "PERSON"),
    ("ΣΟΦΟΣ", "PERSON"),
    ("PL61 1090 1014 0000 0712 1981 2874", "IBAN"),
    ("601 234 567", "PHONE"),
    ("6-0-1 9", "PHONE"),
    ("Zima@2026", "SECRET"),
    ("Zi", "SECRET"),
    ("(48) 22", "TAX_ID"),
    ("ul. Lipowa 5", "ADDRESS"),
]


def _spoiled(value, los):
    """A value as a text may write it: each of these the search reads as the value."""
    return los.choice(
        [
            value,
            value.upper(),
            value.lower(),
            value.replace(" ", "\u00a0"),
            value.replace(" ", "\n  "),
            value.replace(" ", "").replace("-", ""),
            value[:2] + "\u200b" + value[2:],
            value.translate(str.maketrans("aoec", "\u0430\u043e\u0435\u0441")),  # Cyrillic
            value.replace("@", "%40"),
            f"x{value}owi",
            " ".join(value.replace(" ", "")),
        ]
    )


def test_a430_the_index_never_leaves_out_a_value_the_search_finds():
    """Every value `_find` finds in a text has to be among those the index names for it."""
    los = random.Random(430)  # noqa: S311
    others = [(name, "PERSON") for name in wydajnosc.losowe_osoby(200, los)]
    everything = _matching.needles([*VALUES, *others])
    index = _matching.NeedleIndex(everything)
    held = 0
    for _ in range(1500):
        pieces = [_spoiled(los.choice(VALUES + others)[0], los) for _ in range(los.randint(1, 5))]
        filler = "Umowa z dnia " * los.choice([0, 1, 40])
        text = los.choice(["", " ", ", ", "\n"]).join([filler, *pieces])
        haystack = _matching.Haystack.of(text, detection_view(text))
        where = _matching._find(text, haystack, everything)
        found = [n for place, n in enumerate(everything) if where.holds(place)]
        named = index.may_stand_in(text, haystack)
        assert [n for n in named if n in found] == found, text
        held += len(found)
    assert held > 2000


def test_a430_a_value_that_only_the_text_as_written_holds_is_named_too():
    """The marks after a label are read as spaces, and the password that has them is still there."""
    index = _matching.NeedleIndex(_matching.needles([("** Zima2026", "SECRET")]))
    text = "**Hasło:** Zima2026"
    haystack = _matching.Haystack.of(text, detection_view(text))
    assert "** Zima2026" not in haystack.text
    assert [n.written for n in index.may_stand_in(text, haystack)] == ["** Zima2026"]


def test_a430_the_index_goes_with_the_values_after_forget():
    MASKER.anonymize_sync("Dzień dobry", _people(5))
    assert pipeline._latest[0][1].index.needles
    _matching.forget()
    assert not pipeline._latest


# ---------- A431: rules with a foreign label, and the text in lowercase ----------


def test_a431_a_text_is_put_in_lowercase_once_for_all_the_guards(monkeypatch):
    read = []

    class Spy(str):
        def lower(self):
            read.append(1)
            return str(self).lower()

        def isascii(self):
            return True  # so that it is not replaced by a plain str before it is lowered

    text = Spy("Umowa z dnia 5 maja")
    with _first_look.shared_reading(text):
        assert _first_look.lowered(text) == _first_look.lowered(text) == "umowa z dnia 5 maja"
        assert _first_look.distinct_words(text) == "umowa z dnia 5 maja"
    assert len(read) == 1


# ---------- A433: words with nothing to fold ----------


def test_a433_no_table_of_letters_changes_an_ascii_one():
    """Which is why :func:`fold` and :func:`skeleton` leave an ASCII word alone."""
    for table in (names_pl._FOLD, _matching._FOLD_FIX, _matching._LOOKALIKES):
        assert min(table) > 127
    letters = [chr(code) for code in range(0x530)]
    for text in ["Kowalski", "WIŚNIEWSKA", "Kow\u0430lski", "\u0130LKER", *letters]:
        assert names_pl.fold(text) == text.lower().translate(names_pl._FOLD)
        folded = text.lower() if len(text.lower()) == len(text) else None
        if folded is not None:
            assert _matching.fold(text) == folded.translate(_matching._FOLD_FIX)
        assert _matching.skeleton(text) == _matching.fold(text).translate(_matching._LOOKALIKES)


# ---------- A432: a card is looked for where there are digits enough for one ----------


def test_a432_the_cells_of_a_table_are_not_read_as_cards(monkeypatch):
    runs = []
    locate = recognizers_pl._locate_cards
    monkeypatch.setitem(
        recognizers_pl._LOCATORS,
        "CREDIT_CARD",
        lambda text, match: runs.append(match[0]) or locate(text, match),
    )
    rows = "\n".join(f"{n};Radom;{n * 7}" for n in range(200))
    guard = recognizers_pl.RegexGuard()
    guard.detect(f"lp;miasto;kwota\n{rows}", {"CREDIT_CARD"})
    assert runs == []  # 400 before
    text = f"{rows}\n201;{CARD};15"
    assert [text[s.start : s.end] for s in guard.detect(text, {"CREDIT_CARD"})] == [CARD]
    assert runs == [CARD]


def test_a432_every_run_with_a_card_in_it_is_still_read():
    """The rule as it was finds the same: `_locate_cards` turns down each run left out."""
    before = recognizers_pl.re.compile(r"(?<!\d)\d+(?:[ -]\d+)*")
    now = next(p for kind, p, _ in recognizers_pl.PATTERNS if kind == "CREDIT_CARD")
    los = random.Random(432)  # noqa: S311
    found = 0
    for _ in range(4000):
        size = los.randint(1, 9)
        pieces = [str(los.randrange(10 ** los.randint(1, 6))) for _ in range(size)]
        if los.random() < 0.5:
            pieces.insert(los.randrange(size), los.choice([CARD, CARD.replace(" ", "")]))
        label = los.choice(["", "", "nr karty ", "PL", "nr zamówienia "])
        text = label + los.choice([" ", "-", ", ", "  "]).join(pieces)
        extents = [
            list(recognizers_pl._extents(text, "CREDIT_CARD", pattern, None))
            for pattern in (before, now)
        ]
        assert extents[0] == extents[1], text
        look = recognizers_pl._LOOKED_FOR_FIRST[now]
        assert not extents[0] or look.search(text)
        found += bool(extents[1])
    assert found > 500
