"""A bare list of people with the surname first: one token each, without the model."""

from __future__ import annotations

import pytest

from polanon import Anonymizer, default_guards


@pytest.fixture(scope="module")
def anonymizer() -> Anonymizer:
    return Anonymizer(default_guards(with_ner=False))


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("KOWALSKI Jan, NOWAK Anna Maria", "<OSOBA_1>, <OSOBA_2>"),
        ("Kowalski Jan, Nowak Anna Maria", "<OSOBA_1>, <OSOBA_2>"),
        ("Obecni:\nKOWALSKI Jan\nNOWAK Anna Maria\n", "Obecni:\n<OSOBA_1>\n<OSOBA_2>\n"),
        ("1. KOWALSKI Jan\n2. NOWAK Anna", "1. <OSOBA_1>\n2. <OSOBA_2>"),
        ("ŻÓŁW Jan, WRÓBEL Anna; LIS Piotr", "<OSOBA_1>, <OSOBA_2>; <OSOBA_3>"),
        ("KOWALSKI Jan NOWAK Anna", "<OSOBA_1> <OSOBA_2>"),
        ("Pozwany: KOWALSKI Jan, zam. w Gdyni.", "Pozwany: <OSOBA_1>, zam. w Gdyni."),
    ],
)
def test_each_person_of_the_list_has_one_token(anonymizer, text, masked):
    result = anonymizer.anonymize_sync(text)
    assert result.anonymized == masked
    assert anonymizer.restore(result.anonymized, result.mapping) == text


def test_the_mapping_holds_each_name_whole(anonymizer):
    result = anonymizer.anonymize_sync("KOWALSKI Jan, NOWAK Anna Maria")
    assert result.mapping == {"<OSOBA_1>": "KOWALSKI Jan", "<OSOBA_2>": "NOWAK Anna Maria"}


@pytest.mark.parametrize("word", ["FAKTURA", "PILNE", "UWAGA"])
def test_a_heading_in_capitals_before_a_first_name_is_no_surname(anonymizer, word):
    assert word in anonymizer.anonymize_sync(f"{word} Jan, {word} Anna").anonymized
