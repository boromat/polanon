"""A PESEL that lost the zeros in front, in running text: A165 of the audit. Invented data."""

import os

import pytest

from polanon import Anonymizer, Pseudonyms, default_guards
from polanon.guards.recognizers_pl import is_valid_pesel

ANONYMIZER = Anonymizer(default_guards(with_ner=False))
#: PESELs as a spreadsheet leaves them, one, two and three zeros short.
SHORT, NINE, EIGHT = "2270803624", "210112016", "10112003"


def masked(text, mapping=None):
    result = ANONYMIZER.anonymize_sync(text, mapping)
    assert Anonymizer.restore(result.anonymized, result.mapping) == text
    return result.anonymized


@pytest.mark.parametrize(
    "text",
    [
        "PESEL {}",
        "PESEL: {}.",
        "nr PESEL klienta: {}",
        "PESEL\n{}",
        "Imię\tPESEL\tKwota\nJan\t{}\t100",
        "| Lp | PESEL |\n|---|---|\n| 1 | {} |",
        "lp;pesel\n1;{}",
        '{{"pesel": {}}}',
        "pesel={}&x=1",
    ],
)
@pytest.mark.parametrize("number", [SHORT, NINE, EIGHT])
def test_a165_a_pesel_without_its_zeros_is_masked_after_its_label(text, number):
    assert number not in masked(text.format(number))


@pytest.mark.parametrize(
    "text",
    ["{}", "Jan Kowalski, {}, Radom", "Dopisz ({}) do listy.", "A12\n{}\n", "- {}"],
)
def test_a165_ten_digits_that_can_only_be_a_pesel_are_masked_without_a_label(text):
    assert SHORT not in masked(text.format(SHORT))


@pytest.mark.parametrize(
    "text",
    [
        f"zamówienie nr {SHORT}",
        f"nr zamówienia: {SHORT}",
        f"Faktura {SHORT} z maja",
        f"order_id={SHORT}",
        f'{{"order_id": {SHORT}}}',
        f"id: {SHORT}",
        f"#{SHORT}",
        f"https://sklep.example/oferta/{SHORT}",
        f"Suma {SHORT} zł",
        f"Suma {SHORT},50",
        f"sygn. {SHORT}/2024",
        "Sprawdź 2270803625 jutro.",  # the checksum fails
        "PESEL 2270803625",
        '{"pesel": 2270803625}',
        "Sprawdź 2023011106 jutro.",  # a date and a number, read as a birth in 1902
        "Sprawdź 2120500004 jutro.",  # born in December 1902
        "Sprawdź 1701234567 jutro.",  # a moment in seconds
    ],
)
def test_a165_other_numbers_of_ten_digits_stay(text):
    assert masked(text) == text


def test_a165_the_example_read_as_a_birth_in_1902_does_pass_the_checksum():
    assert is_valid_pesel("02023011106")


def test_a165_each_spelling_comes_back_as_written():
    """Under one token the full PESEL of a contract came back a digit short."""
    assert masked(f"PESEL {SHORT}, w umowie PESEL 0{SHORT}") == (
        "PESEL <PESEL_1>, w umowie PESEL <PESEL_2>"
    )


def test_a165_a_stable_token_is_one_with_the_zero_and_without():
    anonymizer = Anonymizer(default_guards(with_ner=False), pseudonyms=Pseudonyms(os.urandom(32)))
    short, whole = (
        anonymizer.anonymize_sync(f"PESEL {number}").anonymized for number in (SHORT, f"0{SHORT}")
    )
    assert short == whole != f"PESEL {SHORT}"


def test_a165_the_first_month_of_the_years_2000_to_2009_is_masked():
    assert is_valid_pesel("02120500004")  # which stays, see above
    assert masked("Sprawdź 2210500006 jutro.") == "Sprawdź <PESEL_1> jutro."
