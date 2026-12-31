"""A213: a first name that is also a word, beside a surname without an ending that tells one.

The rules alone read these: with a language model the names were masked before, too. All the people
are invented.
"""

import pytest

from polanon import Anonymizer, default_guards
from polanon.guards import _noun_surnames
from polanon.guards.names_pl import (
    _FEMALE_NAMES,
    _LISTED_SURNAMES,
    _MALE_NAMES,
    AMBIGUOUS_FORMS,
    NAME_FORMS,
    PersonNameGuard,
    fold,
)

ANONYMIZER = Anonymizer(default_guards(with_ner=False))


def masked(text):
    return ANONYMIZER.anonymize_sync(text).anonymized


def found(text):
    return [text[span.start : span.end] for span in PersonNameGuard().detect(text, {"PERSON"})]


@pytest.mark.parametrize(
    "name",
    [name for name in _MALE_NAMES + _FEMALE_NAMES if fold(name.lower()) in AMBIGUOUS_FORMS]
    + [
        "Alex",
        "Sylwester",
        "Taras",
        "Dalia",
        "Dana",
        "Ida",
        "Inna",
        "Liana",
        "Lilia",
        "Lina",
        "Malina",
        "Marina",
        "Mila",
    ],
)
def test_a213_a_name_that_is_a_word_takes_the_listed_surname_after_it(name):
    assert masked(f"Klient: {name} Żółw") == "Klient: <OSOBA_1>"


@pytest.mark.parametrize(
    ("text", "names"),
    [
        ("Maja Kozioł podpisała umowę.", ["Maja Kozioł"]),
        ("umowa Róży Żółw", ["Róży Żółw"]),
        ("rozmowa z Mają Żółw", ["Mają Żółw"]),
        ("dla Maksa Żółwia", ["Maksa Żółwia"]),
        ("wniosek Konstanty Cieśla", ["Konstanty Cieśla"]),
        ("do Maksa Cieśli", ["Maksa Cieśli"]),
        ("KLIENT: MAJA ŻÓŁW, PESEL", ["MAJA ŻÓŁW"]),
        ("Klient: Żółw Maja", ["Żółw Maja"]),
        ("Klient: Maja Anna Żółw", ["Maja Anna Żółw"]),
        ("Anna Maja Żółw", ["Anna Maja Żółw"]),
        ("| Maja | Żółw |", ["Maja", "Żółw"]),
        ("Inna Żółw", ["Inna Żółw"]),
        ("Malina Kos", ["Malina Kos"]),
    ],
)
def test_a213_in_other_cases_orders_and_cells(text, names):
    assert found(text) == names


@pytest.mark.parametrize(
    "text",
    [
        "Maja to imię",
        "maja rację",
        "Klient: Maja",
        "Klient: Maja bez nazwiska",
        "od 1 maja Kos pracuje",
        "maja żółw",
        "Maja żółw",
        "Róża Wiatrów",
        "Pola Formularza",
        "Kalina Koralowa",
        "Sylwester Marzeń",
        "Maja Umowa",
        "KLIENT: MAJA PROSI O FAKTURĘ",
        "Kos Maja zadzwonił",
        "Ale Żółw uciekł",
        "Dane Pisarz",
        "Marka Kozioł",
        "MARKA KOZŁA",
        "Herbata Malina Lipa",
        "Inna Kawa",
        "Maks Żółwia",
        "| Maja | Radom |",
    ],
)
def test_a213_a_word_without_a_listed_surname_stays(text):
    assert found(text) == []


def test_a213_the_list_is_folded_and_holds_no_first_name():
    words = _noun_surnames.SURNAMES.split()
    assert words == sorted(set(words))
    assert all(fold(word.lower()) == word for word in words)
    assert not _LISTED_SURNAMES & NAME_FORMS.keys()
    assert set(_noun_surnames.SELDOM_A_NAME.split()) <= AMBIGUOUS_FORMS
