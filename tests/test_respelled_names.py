"""Names written letter by letter, or with digits a scan put in for letters."""

from __future__ import annotations

import pytest

from polanon import Anonymizer, default_guards
from polanon._respelled import respelled
from polanon.leaks import leaked_tokens
from polanon.pipeline import mask_known_values


@pytest.fixture(scope="module")
def anonymizer() -> Anonymizer:
    return Anonymizer(default_guards(with_ner=False))


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("J A N   K O W A L S K I", "<OSOBA_1>"),
        ("P O Z W A N Y:  J A N   K O W A L S K I", "P O Z W A N Y:  <OSOBA_1>"),
        ("J A N K O W A L S K I", "<OSOBA_1>"),
        ("K O W A L S K I J A N", "<OSOBA_1>"),
        ("zawarta z J a n e m  K o w a l s k i m dnia", "zawarta z <OSOBA_1> dnia"),
        ("J\u00a0A\u00a0N \u00a0 K\u00a0O\u00a0W\u00a0A\u00a0L\u00a0S\u00a0K\u00a0I", "<OSOBA_1>"),
        ("Pozwany J0AN K0WALSKI nie stawił się.", "Pozwany <OSOBA_1> nie stawił się."),
        ("JAN K0WALSKI i P1OTR W1ŚNIEWSKI", "<OSOBA_1> i <OSOBA_2>"),
        ("8ARBARA N0WAK, PAWE1 KOWAL5KI", "<OSOBA_1>, <OSOBA_2>"),
        ("K0WALSKI Jan, N0WAK Anna", "<OSOBA_1>, <OSOBA_2>"),
        ("Pan K0WALSKI przyszedł.", "Pan <OSOBA_1> przyszedł."),
    ],
)
def test_the_name_is_masked_whole_and_comes_back_as_written(anonymizer, text, masked):
    result = anonymizer.anonymize_sync(text)
    assert result.anonymized == masked
    assert anonymizer.restore(result.anonymized, result.mapping) == text
    assert anonymizer.anonymize_sync(masked, result.mapping).anonymized == masked


@pytest.mark.parametrize(
    "text",
    [
        "U M O W A   N A J M U",
        "P E Ł N O M O C N I C T W O",
        "Grupy A B C D E oraz X Y Z",
        "A B  C D  E F",
    ],
)
def test_spaced_headings_and_lists_of_letters_stay_readable(anonymizer, text):
    assert anonymizer.anonymize_sync(text).anonymized == text


@pytest.mark.parametrize(
    "text",
    [
        "Kod AB0C1, seria S0B0, nr 0LAF5, WA 00150, model K0DAK B0SCH",
        "00-150 WARSZAWA, rejestracja WA 1508S",
        "Część SK0DA i układ B0B5",
        "plik JAN_K0WALSKI.pdf w folderze K0WALSKI/2024",
        "hasło K0WALSKI",
        "JAN 50, ANNA 0158",
        "ADAM1 i ANNA5",
    ],
)
def test_a_digit_is_a_letter_only_in_a_name(text):
    assert respelled(text) is None


def test_the_plain_name_keeps_a_token_of_its_own_so_both_come_back(anonymizer):
    text = "J A N   K O W A L S K I\nJan Kowalski podpisał, J0AN K0WALSKI też."
    result = anonymizer.anonymize_sync(text)
    assert result.anonymized == "<OSOBA_1>\n<OSOBA_2> podpisał, <OSOBA_3> też."
    assert anonymizer.restore(result.anonymized, result.mapping) == text


def test_the_name_is_known_later_in_plain_letters(anonymizer):
    result = anonymizer.anonymize_sync("J A N   K O W A L S K I")
    later = "Umowę podpisał Jan Kowalski."
    assert "Kowalski" not in mask_known_values(later, result.mapping)
    assert leaked_tokens(later, result.mapping) == ["<OSOBA_1>"]
