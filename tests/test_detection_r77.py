"""Round R77: lines of a form with no quotes, "klient: 77310-452" (A427, A485, A486)."""

from __future__ import annotations

import pytest

from polanon import Anonymizer, MaskedTurn, default_guards, leaked_tokens

RULES_ONLY = Anonymizer(default_guards(with_ner=False))


def masked(text: str) -> str:
    return RULES_ONLY.anonymize_sync(text).anonymized


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("klient: 77310-452", "77310-452"),
        ("Nr karty: 771034", "771034"),
        ("KLIENT : 77310-452", "77310-452"),
        ("**Klient:** 77310-452", "77310-452"),
        ("- pacjentka: PC-20933", "PC-20933"),
        ("abonent: 88140227", "88140227"),
        ("Osoba kontaktowa: 88140-519", "88140-519"),
        ("Zgłasza stały klient: 66120-318, prosi o fakturę.", "66120-318"),
        ("customer: CU-440918", "CU-440918"),
        ("Mitarbeiter: MA/77120", "MA/77120"),
        ("uczeń: U/2291/0774", "U/2291/0774"),
        ("Numer karty: 7710 3421", "7710 3421"),
        ("nr. karty: 44071", "44071"),
        ("Nr karty: 77103477103", "77103477103"),
        # The next line is another field, and "Osoba" there counts nobody.
        ("Pracownik: MA-60318\nOsoba kontaktowa: brak", "MA-60318"),
        ("Nr karty: 771034\r\nPunkt odbioru: 3", "771034"),
    ],
)
def test_a427_a_number_on_a_line_of_a_form_is_masked_whole(text, number):
    result = RULES_ONLY.anonymize_sync(text)
    assert result.anonymized == text.replace(number, "<NR_KLIENTA_1>")
    assert Anonymizer.restore(result.anonymized, result.mapping) == text
    turn = MaskedTurn(RULES_ONLY)
    out = turn.mask(text)
    assert number not in out
    assert leaked_tokens(out, turn.mapping) == []


@pytest.mark.parametrize(
    "text",
    [
        "klient: 88140",  # a count, a row
        "klient: 1200000 zł",
        "klient: 1200000",
        "klient: 88140-88160 osób",
        "klient: 2026-12-03",
        "klient: 2026-12-03T14:00",
        "klient: 20261203",
        "uczeń: 2026/2027",
        "klient: TLS-1.3",
        "klient: SQL-20191",
        "klient: ISO-27001",
        "klient: 8C1F0E2A-4B6D-4F0E-9A3C-5B7D9E1F2A3B",
        "klient: v14.2.1-rc3",
        "pacjent: 120/80 mmHg",
        "pracownik: 08:00-16:00",
        "employee: 7718204 people",
        "Liczba klientów: 7718204",
        "wersja: 77310-452",
        "Nr karty: 4417",
        "Nr karty: 12/2027",
        "Nr karty: 2026-12-03",
        "Nr karty: 12000 osób",
        "Nr karty graficznej: 440718",
        "Karta: RTX 40900",
    ],
)
def test_a427_what_else_stands_on_such_a_line_stays_readable(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Klient: 600100200", "Klient: <TELEFON_1>"),
        ("Klient: 600-100-200", "Klient: <TELEFON_1>"),
        ("Nr karty: 600 100 200", "Nr karty: <TELEFON_1>"),
        ("Klient: 00-950 Warszawa", "Klient: <KOD_POCZTOWY_1> <MIEJSCE_1>"),
        ("Nr karty: 4111 1111 1111 1111", "Nr karty: <KARTA_1>"),
        ("Nr karty: 440718440718", "Nr karty: <KARTA_1>"),  # as long as a bank's
    ],
)
def test_a427_a_value_with_a_type_of_its_own_keeps_it(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "data",
    [
        {"nr_karty_sieciowej": "440719"},
        {"karta_graficzna": "440719"},
        {"gift_card": "440719"},
    ],
)
def test_a427_a_card_of_a_machine_or_a_shop_stays_in_a_turn(data):
    """A turn reads a value after a label, which must not be the one of a patient's card."""
    assert MaskedTurn(RULES_ONLY).mask_data(data) == data


def test_a427_the_card_of_a_bank_is_still_one_in_a_turn():
    data = {"karta": "4111 1111 1111 1111", "card": 4111111111111111}
    assert MaskedTurn(RULES_ONLY).mask_data(data)["karta"] == "<KARTA_1>"
    assert "4111" not in str(MaskedTurn(RULES_ONLY).mask_data(data))


# ---------- A485: the next line is another field ----------


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("Klient 88140-227\nOsoba kontaktowa: brak", "88140-227"),
        ("Klient 88140-227\r\nOsoba: brak", "88140-227"),
        ("Pacjent PC-20933\nosoba do kontaktu nieznana", "PC-20933"),
        ("Abonent 88140227 OSOBA KONTAKTOWA: brak", "88140227"),
    ],
)
def test_a485_a_number_over_the_field_osoba_counts_nobody(text, number):
    assert masked(text) == text.replace(number, "<NR_KLIENTA_1>")


@pytest.mark.parametrize(
    "text",
    [
        "Klient 8814022 osób",
        "Klient 8814022\nosób na liście",
        "Klient 8814022 osoby",
        "Klient 8814022 OSÓB",
        "Klient 88140-88160\nOsoba kontaktowa: brak",
    ],
)
def test_a485_people_that_are_counted_stay_readable(text):
    assert masked(text) == text


# ---------- A486: a name no list knows on a line of a form ----------


@pytest.mark.parametrize(
    "label",
    [
        *("Osoba kontaktowa:", "Osoba:", "customer:", "person:", "employee:"),
        *("OSOBA KONTAKTOWA :", "**Osoba kontaktowa:**", "- osoba:", "Employee:\t"),
        *("Osoba odpowiedzialna:", "patient:", "abonent:", "Mitarbeiter:"),
    ],
)
@pytest.mark.parametrize("name", ["Sędzimir Ogórkowicz", "Ludomiła Pędziwiatr", "Zbylut Mazgajski"])
def test_a486_a_name_on_a_line_of_a_form_is_masked_whole(label, name):
    text = f"Zgłoszenie\n{label} {name}\nstatus: nowy"
    result = RULES_ONLY.anonymize_sync(text)
    assert result.anonymized == text.replace(name, "<OSOBA_1>")
    assert Anonymizer.restore(result.anonymized, result.mapping) == text
    assert name not in MaskedTurn(RULES_ONLY).mask(text)


@pytest.mark.parametrize(
    "after",
    [", magazyn", " (magazyn)", "; magazyn", " Dyrektor", " PESEL: brak", " Tel. brak", "."],
)
def test_a486_what_follows_the_name_stays(after):
    text = f"Osoba kontaktowa: Sędzimir Ogórkowicz{after}"
    assert masked(text) == f"Osoba kontaktowa: <OSOBA_1>{after}"


@pytest.mark.parametrize(
    "text",
    [
        "Osoba kontaktowa: brak",
        "Osoba kontaktowa: Do Ustalenia",
        "Osoba kontaktowa: Dział Obsługi",
        "Osoba kontaktowa: Inspektor Nadzoru",
        "Osoba kontaktowa: Wydział Komunikacji",
        "Osoba kontaktowa: Przemysł Spożywczy",
        "Osoba: Starsza Samotna",
        "Osoba: Osoba Fizyczna",
        "person: First Name",
        "person: Person | None",
        "customer: High Priority",
        "customer: United Kingdom",
        "employee: Permanent Contract",
        "osobaX: Sędzimir Ogórkowicz",
        "Osoba kontaktowa:\nSędzimir Ogórkowicz",  # the value of a line is on it
    ],
)
def test_a486_ordinary_words_on_such_a_line_stay_readable(text):
    assert masked(text) == text
