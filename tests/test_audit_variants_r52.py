"""What the check of rounds R47-R51 found: docs/audyt/52-weryfikacja9.md.

Every value is made up.
"""

import json

import pytest

from polanon import Anonymizer, default_guards

ANONYMIZER = Anonymizer(default_guards(with_ner=False))


def masked(text):
    return ANONYMIZER.anonymize_sync(text).anonymized


@pytest.mark.parametrize(
    ("key", "value", "token"),
    [
        ("nr_klienta", "7741-B", "<NR_KLIENTA_1>"),
        ("nr_klienta", "77412-B", "<NR_KLIENTA_1>"),
        ("numerPacjenta", "P/77/41", "<NR_KLIENTA_1>"),
        ("nr_klienta", "K-1020", "<NR_KLIENTA_1>"),
        ("nr_umowy", "KR/77/26", "<NR_UMOWY_1>"),
        ("numerPolisy", "NL/4417/26", "<NR_UMOWY_1>"),
    ],
)
def test_a348_a_number_with_letters_is_masked_under_its_key_as_after_its_label(key, value, token):
    assert masked(json.dumps({key: value})) == json.dumps({key: token})
    assert masked(f"{key};status\n{value};aktywny") == f"{key};status\n{token};aktywny"
    assert ANONYMIZER.turn().mask_data({key: value}) == {key: token}


@pytest.mark.parametrize("value", ["", "brak", "A-12", "VIP", "do uzupełnienia"])
def test_a348_what_is_no_number_stays_under_the_key(value):
    text = json.dumps({"nr_klienta": value, "nr_umowy": value}, ensure_ascii=False)
    assert masked(text) == text


@pytest.mark.parametrize(
    "text",
    [
        "Weg 3, Kapitel",
        "Str. 5, Absatz",
        "in der Straße 4, Hinweis",
        "Seite 12 Weg 3, Tabelle",
    ],
)
def test_a349_a_part_of_a_book_is_no_town(text):
    assert masked(text) == text


def test_a349_a_town_after_a_street_is_still_masked():
    assert masked("Er wohnt Am alten Weg 3, Husum") == "Er wohnt Am alten Weg 3, <MIEJSCE_1>"
