"""Known numbers and logins written another way, in the check before a call: A187 of the audit.

Invented data only.
"""

import pytest

from polanon import Anonymizer, default_guards, leaked_tokens, mask_known_values

ANONYMIZER = Anonymizer(default_guards(with_ner=False))
#: A PESEL as a spreadsheet leaves it, without its zero.
SHORT = "2270803624"

NUMBERS = {
    "<TELEFON_1>": "+48 601 234 567",
    "<IBAN_1>": "PL61 1090 1014 0000 0712 1981 2874",
    "<NIP_1>": "PL5260000005",
    "<OSOBA_1>": "Jan Wichrowski",
}


@pytest.mark.parametrize(
    ("text", "token"),
    [
        ("Notatka: 601-234-567 dzwoni.", "<TELEFON_1>"),
        ("Notatka: 601234567 dzwoni.", "<TELEFON_1>"),
        ("tel. 48601234567", "<TELEFON_1>"),
        ("na 61 1090 1014 0000 0712 1981 2874", "<IBAN_1>"),
        ("na 61109010140000071219812874", "<IBAN_1>"),
        ("NIP 526-000-00-05", "<NIP_1>"),
        ("Pisze jan.wichrowski@poczta.example", "<OSOBA_1>"),
        ("/home/jan.wichrowski/raport", "<OSOBA_1>"),
    ],
)
def test_a187_the_check_finds_a_number_without_its_country(text, token):
    assert leaked_tokens(text, NUMBERS) == [token]
    assert leaked_tokens({"messages": [{"role": "user", "content": text}]}, NUMBERS) == [token]


@pytest.mark.parametrize(
    "text",
    [
        "Notatka: 601-234-567 dzwoni.",
        "zamówienie 601234567, konto 61 1090 1014 0000 0712 1981 2874",
        "kod 48601234567 i 0048601234567",
        "faktura 5260000005",
        "login jan.wichrowski",
    ],
)
def test_a187_what_the_check_finds_the_masking_masks(text):
    """The gateway refuses a call the check finds something in, so it may not see more."""
    assert leaked_tokens(text, NUMBERS)
    result = ANONYMIZER.anonymize_sync(text, NUMBERS)
    assert leaked_tokens(result.anonymized, result.mapping) == []
    assert leaked_tokens(mask_known_values(text, NUMBERS), NUMBERS) == []


@pytest.mark.parametrize(
    "text",
    [
        "Notatka: 601-234-568",
        "tel. 601 234",
        "piotr.lis pisze",
        "raport.wichrowski",
        "wichrowski.example",
    ],
)
def test_a187_other_numbers_and_logins_are_no_leak(text):
    assert leaked_tokens(text, NUMBERS) == []


def test_a165_a_known_pesel_is_masked_and_found_without_its_zero():
    mapping = {"<PESEL_1>": f"0{SHORT}"}
    text = f"zamówienie nr {SHORT}"
    assert SHORT not in ANONYMIZER.anonymize_sync(text, mapping).anonymized
    assert leaked_tokens(text, mapping) == ["<PESEL_1>"]


def test_a165_a_known_pesel_is_found_without_three_zeros():
    assert leaked_tokens("kod 10112003", {"<PESEL_1>": "00010112003"}) == ["<PESEL_1>"]
