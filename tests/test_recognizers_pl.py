"""Checksum validators and the regex guard. These run without a language model."""

import re
import time

import pytest

from polanon import Anonymizer, default_guards
from polanon.guards.international import InternationalGuard
from polanon.guards.recognizers_pl import (
    RegexGuard,
    is_valid_iban,
    is_valid_ipv4,
    is_valid_ipv6,
    is_valid_ksef,
    is_valid_land_register,
    is_valid_luhn,
    is_valid_nip,
    is_valid_pesel,
    is_valid_pl_id,
    is_valid_plate,
    is_valid_regon,
    is_valid_vin,
    profile_handle,
)
from polanon.policy import ENTITY_TYPES
from polanon.types import merge_spans

ALL = set(ENTITY_TYPES)


@pytest.mark.parametrize(
    ("value", "ok"),
    [("50810112354", True), ("02412900121", True), ("50810112350", False), ("12345678901", False)],
)
def test_pesel(value, ok):
    assert is_valid_pesel(value) is ok


@pytest.mark.parametrize(
    ("value", "ok"),
    [
        ("5260000005", True),
        ("526-000-00-05", True),
        ("PL8992611767", True),
        ("PL 899-261-17-67", True),
        ("5260000006", False),
        ("1234567890", False),
        ("PL1234567890", False),
    ],
)
def test_nip(value, ok):
    assert is_valid_nip(value) is ok


@pytest.mark.parametrize(
    ("value", "ok"), [("123456785", True), ("123456786", False), ("000000000", True)]
)
def test_regon(value, ok):
    assert is_valid_regon(value) is ok


@pytest.mark.parametrize(
    ("value", "ok"), [("ABC412345", True), ("ABC512345", False), ("CAB500000", True)]
)
def test_pl_id(value, ok):
    assert is_valid_pl_id(value) is ok


def test_iban_and_luhn():
    assert is_valid_iban("PL61109010140000071219812874")
    assert not is_valid_iban("PL61109010140000071219812875")
    assert is_valid_luhn("4111 1111 1111 1111")
    assert not is_valid_luhn("4111 1111 1111 1112")


def test_regex_guard_finds_valid_and_skips_invalid():
    text = (
        "Jan, PESEL 50810112354, NIP 526-000-00-05, tel. 600 100 200, "
        "mail jan@example.com, numer sprawy 50810112350."
    )
    spans = RegexGuard().detect(text, ALL)
    found = {(s.entity_type, text[s.start : s.end]) for s in spans}
    assert ("PESEL", "50810112354") in found
    assert ("NIP", "526-000-00-05") in found
    assert ("EMAIL", "jan@example.com") in found
    assert ("PHONE", "600 100 200") in found
    assert ("PESEL", "50810112350") not in found  # no label, and the checksum fails


def test_regex_guard_respects_enabled_set():
    assert RegexGuard().detect("PESEL 50810112354", {"NIP"}) == []


# --- address, contact and device identifiers added after the first field test ---------------

ADDRESS_CASES = [
    ("mieszkam przy al. Jana Pawła II 43A m. 12.", "al. Jana Pawła II 43A m. 12"),
    ("ul. Krótka 5", "ul. Krótka 5"),
    ("ul. 3 Maja 12/4", "ul. 3 Maja 12/4"),
    ("Adres: os. Tysiąclecia 15", "os. Tysiąclecia 15"),
    ("pl. Zbawiciela 2", "pl. Zbawiciela 2"),
    ("ul. Jana III Sobieskiego 22", "ul. Jana III Sobieskiego 22"),
    # A patron's title, a flat after "lok." and no space after the prefix's dot.
    ("na adres ul. gen. Andersa 15, 00-159 Warszawa.", "ul. gen. Andersa 15"),
    ("na adres ul. ks. Skorupki 5, 00-546 Warszawa.", "ul. ks. Skorupki 5"),
    ("na adres ul. św. Filipa 17, 31-150 Kraków.", "ul. św. Filipa 17"),
    ("na adres ul. prof. Szafera 3, 31-543 Kraków.", "ul. prof. Szafera 3"),
    ("na adres al. Kard. Wyszyńskiego 10, 70-200 Szczecin.", "al. Kard. Wyszyńskiego 10"),
    ("na adres ul. Długa 5 lok. 12, 00-238 Warszawa.", "ul. Długa 5 lok. 12"),
    ("na adres ul.Długa 5, 00-238 Warszawa.", "ul.Długa 5"),
]


@pytest.mark.parametrize(("text", "expected"), ADDRESS_CASES)
def test_street_address_is_masked_as_one_unit(text, expected):
    spans = [s for s in RegexGuard().detect(text, {"ADDRESS"}) if s.entity_type == "ADDRESS"]
    assert [text[s.start : s.end] for s in spans] == [expected]


def test_address_match_fails_fast_when_a_street_prefix_precedes_a_run_of_capital_i():
    """OCR reads vertical table rules as "I"; the failed match used to try 2^n readings of them."""
    started = time.perf_counter()
    RegexGuard().detect("Adres: ul. " + "I " * 40 + "| podpis", {"ADDRESS"})
    assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize(
    "word",
    [
        "I",  # every capitalised word starts a street before a postcode
        "Ulica",  # a street word, and a capitalised word of the street's name
        "Al",
        "Adres",  # an address label, and a word of a street's name
        "Z",  # a preposition before a street, and a word of its name
        "Do",
    ],
)
def test_an_address_is_found_in_linear_time_in_a_long_run_of_capitalised_words(word):
    """Each word started a street that ran to the end of the run: 5,000 words took seconds."""
    started = time.perf_counter()
    RegexGuard().detect(f"{word} " * 5000, {"ADDRESS"})
    assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize(
    "text",
    ["1.1111, " * 20_000, "50°02'" * 20_000, "GK.6730." * 20_000, '"lat": 1.1111, "lng": ' * 5_000],
)
def test_coordinates_and_case_references_are_found_in_linear_time(text):
    started = time.perf_counter()
    RegexGuard().detect(text, {"COORDINATES", "CASE_REFERENCE"})
    assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize(
    "text", ["Km 1/" * 30_000, "1 Km 12/2" * 20_000, "w sprawie egzekucyjnej nr " * 8_000]
)
def test_a_bailiffs_case_number_is_found_in_linear_time(text):
    started = time.perf_counter()
    RegexGuard().detect(text, {"CASE_NUMBER"})
    assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize(
    "text",
    [
        "na działce ewidencyjnej " * 20_000,
        "działek " + "ewidencyjnych " * 20_000,
        "numer działek 1/" * 20_000,
        "działka " + "niezabudowana ew. " * 20_000,
        "działka oznaczona w ewidencji gruntów " * 10_000,
        "dz. ew. nr ew. " * 20_000,
        "numer ewidencyjny działki " * 20_000,
        "działka" + " " * 100_000 + "nr",
        "działki 12/3" + ", 12/4" * 30_000,
        "działki nr 101" + ", nr 102" * 30_000,
        "działka nr 123/4, 250" + " 000" * 40_000,
        "udział w działce 1/" + "9" * 100_000,  # no integer to Python, and no error
    ],
)
def test_a_parcel_number_is_found_in_linear_time(text):
    started = time.perf_counter()
    RegexGuard().detect(text, {"PARCEL"})
    assert time.perf_counter() - started < 1.0


def test_email_match_stays_linear_when_a_long_run_has_no_at_sign():
    """A pasted hex dump or base64 blob was rescanned from every one of its positions."""
    started = time.perf_counter()
    RegexGuard().detect("a" * 200_000, {"EMAIL"})
    assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("e-mail: zofia.żak@example.com", "zofia.żak@example.com"),
        ("kontakt@przykład.example", "kontakt@przykład.example"),
    ],
)
def test_email_with_polish_letters_is_masked_as_one_unit(text, expected):
    """ASCII-only EMAIL left diacritics outside the token or skipped the address (#7)."""
    spans = [s for s in RegexGuard().detect(text, {"EMAIL"}) if s.entity_type == "EMAIL"]
    assert [text[s.start : s.end] for s in spans] == [expected]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Napisz do françois.dupont@example.com jutro.", "françois.dupont@example.com"),
        ("Kontakt: jürgen.müller@firma.example", "jürgen.müller@firma.example"),
        ("adres annaantúnez@example.org, telefon", "annaantúnez@example.org"),
        ("pisz na Ö@example.com", "Ö@example.com"),
        ("mail: jiří.dvořák@příklad.example.cz", "jiří.dvořák@příklad.example.cz"),
        ("[at]: søren [at] example [dot] dk", "søren [at] example [dot] dk"),
    ],
)
def test_email_with_any_letters_is_masked_whole(text, expected):
    """Only Polish letters were accepted, so a French, German or Czech name in an address was
    masked from its first such letter on: "franç" went out in front of the token."""
    spans = [s for s in RegexGuard().detect(text, {"EMAIL"}) if s.entity_type == "EMAIL"]
    assert [text[s.start : s.end] for s in spans] == [expected]


def test_address_does_not_swallow_the_postcode_that_follows():
    text = "ul. Krótka 5, 00-950 Warszawa"
    found = {(s.entity_type, text[s.start : s.end]) for s in RegexGuard().detect(text, ALL)}
    assert ("ADDRESS", "ul. Krótka 5") in found
    assert ("POSTAL_CODE", "00-950") in found


@pytest.mark.parametrize(
    "text",
    ["fax (22) 123 45 68", "tel. 22 5551234", "+48 22 123 45 67", "785-112-334", "800 100 200"],
)
def test_phone_formats_used_in_poland_are_detected(text):
    assert any(s.entity_type == "PHONE" for s in RegexGuard().detect(text, {"PHONE"}))


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("SMS do 48123456789 nie doszedł", "48123456789"),
        ("msisdn=48123456789", "48123456789"),
        ("numer 48 123 456 789", "48 123 456 789"),
        ("numer 48-123-456-789", "48-123-456-789"),
        ("numer 48 12 345 67 89", "48 12 345 67 89"),
        ("+48123456789", "+48123456789"),
        ("0048123456789", "0048123456789"),
    ],
)
def test_bare_48_country_code_phone_is_masked_in_common_formats(text, number):
    spans = RegexGuard().detect(text, {"PHONE"})
    assert [text[s.start : s.end] for s in spans] == [number]


def test_valid_pesel_starting_with_48_keeps_its_type():
    text = "PESEL 48810112344"
    assert is_valid_pesel("48810112344")
    spans = merge_spans(RegexGuard().detect(text, ALL), text)
    assert [(s.entity_type, text[s.start : s.end]) for s in spans] == [("PESEL", "48810112344")]


def test_longer_digit_run_starting_with_48_is_not_a_phone():
    text = "msisdn=481234567890"
    assert RegexGuard().detect(text, ALL) == []


def test_time_prefix_is_not_included_in_a_polish_phone():
    text = "10:48 600 100 200"
    spans = RegexGuard().detect(text, {"PHONE"})
    assert [text[s.start : s.end] for s in spans] == ["600 100 200"]


def test_mac_address_is_detected():
    text = "MAC 00:1B:44:11:3A:B7"
    spans = RegexGuard().detect(text, {"MAC_ADDRESS"})
    assert [text[s.start : s.end] for s in spans] == ["00:1B:44:11:3A:B7"]


def test_vin_is_detected_but_a_plain_number_run_is_not():
    assert RegexGuard().detect("VIN WVWZZZ1JZ3W386752", {"VIN"})
    assert RegexGuard().detect("kod 12345678901234567", {"VIN"}) == []


@pytest.mark.parametrize(
    "text", ["Nr rejestracyjny WA 12345", "nr rej. KR 8842X", "tablice: GD 1234A"]
)
def test_plate_is_detected_when_labelled(text):
    assert any(s.entity_type == "PLATE" for s in RegexGuard().detect(text, {"PLATE"}))


@pytest.mark.parametrize(
    "text",
    [
        "Norma ISO 27001 i RODO 2016/679",
        "Kod produktu XYZ1234 oraz SKU AB123",
        "Zamówienie ORD 2024 w systemie SAP",
    ],
)
def test_unlabelled_codes_are_not_mistaken_for_plates(text):
    assert RegexGuard().detect(text, {"PLATE"}) == []


@pytest.mark.parametrize(
    ("text", "plate"),
    [
        ("tablica rejestracyjna: PO 5RX12", "PO 5RX12"),
        ("Tablice rejestracyjne: PO 5RX12", "PO 5RX12"),
        ("pojazd o numerze rejestracyjnym KR 8842X", "KR 8842X"),
        ("nr rejestracyjny pojazdu: KR 8842X", "KR 8842X"),
        ("numery rejestracyjne: KR 4567C", "KR 4567C"),
        ("z numerem rejestracyjnym SK 98765", "SK 98765"),
        ("numeru rejestracyjnego DW 5544P", "DW 5544P"),
        ("nr rej. kr 8842x", "kr 8842x"),
    ],
)
def test_plate_is_detected_when_the_label_is_inflected(text, plate):
    spans = RegexGuard().detect(text, {"PLATE"})
    assert [text[s.start : s.end] for s in spans] == [plate]


@pytest.mark.parametrize(
    "text",
    [
        "Tablica na 2024 rok jest gotowa.",
        "Rejestracja do 12345 osób jest otwarta.",
        "Tablice ze 1500 zł kosztują więcej.",
        "Rejestracja od 2025 roku obowiązkowa.",
    ],
)
def test_plate_is_not_detected_when_a_preposition_and_a_number_follow_the_label(text):
    assert RegexGuard().detect(text, {"PLATE"}) == []


def test_plate_keeps_its_type_when_it_also_reads_as_a_us_zip_code():
    """To the international rules "WA 12345" is a Washington ZIP code; the label says plate."""
    text = "Samochód o numerze rejestracyjnym WA 12345 wjechał na parking."
    detections = RegexGuard().detect(text, ALL) + InternationalGuard().detect(text, ALL)
    spans = merge_spans(detections, text)
    assert [(s.entity_type, text[s.start : s.end]) for s in spans] == [("PLATE", "WA 12345")]


def test_only_the_identifier_is_masked_not_its_label():
    text = "Spółka wpisana do KRS: 0000987654"
    spans = RegexGuard().detect(text, {"KRS"})
    assert [text[s.start : s.end] for s in spans] == ["0000987654"]


@pytest.mark.parametrize(
    ("text", "krs"),
    [
        ("Spółka wpisana do KRS nr 0000987654, kapitał 5000 zł.", "0000987654"),
        ("Sąd Rejonowy, KRS 987654, NIP 5260000005.", "987654"),
    ],
)
def test_krs_is_detected_when_written_with_nr_or_without_leading_zeros(text, krs):
    """An unpadded "KRS 987654" passes the ID card check digit and was masked, label and all."""
    spans = merge_spans(RegexGuard().detect(text, ALL), text)
    found = [(s.entity_type, text[s.start : s.end]) for s in spans]
    assert ("KRS", krs) in found
    assert all(entity_type != "PL_ID" for entity_type, _ in found)


def test_mac_address_is_detected_in_cisco_dotted_notation():
    text = "Switch: show mac address-table -> 001b.4411.3ab7 na porcie Gi0/1"
    spans = RegexGuard().detect(text, {"MAC_ADDRESS"})
    assert [text[s.start : s.end] for s in spans] == ["001b.4411.3ab7"]


def test_mac_address_is_not_detected_when_a_dotted_number_has_only_digits():
    assert RegexGuard().detect("Wersja 1.2.3, build 2024.1015.0001.", {"MAC_ADDRESS"}) == []


def test_regon_is_masked_whole_when_the_branch_code_is_written_apart():
    text = "REGON 123456785 10003 (oddział)"
    spans = merge_spans(RegexGuard().detect(text, {"REGON"}), text)
    assert [text[s.start : s.end] for s in spans] == ["123456785 10003"]


def test_regon_is_still_found_when_some_other_number_follows_it():
    text = "REGON 123456785 12345 (numer sprawy)"
    spans = merge_spans(RegexGuard().detect(text, {"REGON"}), text)
    assert [text[s.start : s.end] for s in spans] == ["123456785"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Data urodzenia: 12.05.1985", "12.05.1985"),
        ("urodzony 5 marca 1990 roku", "5 marca 1990"),
        ("data 2024-03-15", "2024-03-15"),
    ],
)
def test_dates_are_detected_when_the_admin_enables_them(text, expected):
    spans = RegexGuard().detect(text, {"DATE"})
    assert [text[s.start : s.end] for s in spans] == [expected]


@pytest.mark.parametrize(
    ("validator", "value"),
    [
        (is_valid_pesel, "5081011235"),  # ten digits
        (is_valid_pesel, "50810112355"),  # checksum off by one
        (is_valid_pesel, "90993112341"),  # month 99 exists in no calendar
        (is_valid_pesel, "90013212349"),  # day 32
        (is_valid_nip, "526000000"),  # nine digits
        (is_valid_nip, "5260000006"),  # checksum off by one
        (is_valid_regon, "14170791"),  # eight digits
        (is_valid_regon, "141707918"),  # checksum off by one
        (is_valid_regon, "1417079190000"),  # thirteen digits
        (is_valid_regon, "14170791900001"),  # fourteen digits, bad second checksum
        (is_valid_pl_id, "AB412345"),  # two letters
        (is_valid_pl_id, "ABC412346"),  # check digit off by one
        (is_valid_iban, "PL6110901014000007121981287"),  # one digit short
        (is_valid_iban, "PL61109010140000071219812875"),  # mod-97 fails
        (is_valid_luhn, "12345"),  # too short to be a card
        (is_valid_luhn, "4111111111111112"),  # checksum off by one
        (is_valid_vin, "WVWZZZ1KZAW12345"),  # sixteen characters
        (is_valid_vin, "WVWIZZ1KZAW123456"),  # I is never used in a VIN
        (is_valid_vin, "12345678901234567"),  # seventeen digits are some other number
        (is_valid_plate, "K8492J"),  # one-letter area code
        (is_valid_plate, "KRAKOWS"),  # no digit in the tail
    ],
)
def test_a_malformed_identifier_is_rejected(validator, value):
    assert validator(value) is False


@pytest.mark.parametrize(
    ("validator", "value"),
    [
        (is_valid_regon, "14170791900001"[:9]),
        (is_valid_vin, "WVWZZZ1KZAW123456"),
        (is_valid_plate, "KR 8492J"),
        (is_valid_luhn, "4111111111111111"),
        (is_valid_pesel, "508101 12354"),  # birth date and serial number apart
    ],
)
def test_a_well_formed_identifier_is_accepted(validator, value):
    assert validator(value) is True


def test_a_fourteen_digit_regon_with_both_checksums_is_accepted():
    """The long REGON carries a second checksum over the first nine digits plus the branch code."""
    base = "141707919"
    weights = (2, 4, 8, 5, 0, 9, 7, 3, 6, 1, 2, 4, 8)
    for branch in range(10000, 10100):
        candidate = f"{base}{branch}"
        total = sum(int(c) * w for c, w in zip(candidate[:13], weights, strict=True)) % 11
        if (0 if total == 10 else total) == int(candidate[13]):
            assert is_valid_regon(candidate)
            return
    pytest.fail("no valid 14-digit REGON found in the search range")


def test_a_polish_account_number_without_the_pl_prefix_is_still_an_iban():
    text = "Przelew na konto 61 1090 1014 0000 0712 1981 2874 do piątku."
    spans = RegexGuard().detect(text, {"IBAN"})
    assert [text[s.start : s.end] for s in spans] == ["61 1090 1014 0000 0712 1981 2874"]


PL_IBAN = "PL61 1090 1014 0000 0712 1981 2874"


@pytest.mark.parametrize(
    ("text", "iban"),
    [
        (f"Konto: {PL_IBAN} PLN", PL_IBAN),
        (f"Konto {PL_IBAN} BIC WBKPPLPP", PL_IBAN),
        (f"Nr konta: {PL_IBAN} PKO BP, termin 14 dni.", PL_IBAN),
        (f"IBAN {PL_IBAN} SWIFT WBKPPLPP", PL_IBAN),
        (f"Konto {PL_IBAN} 2024 r.", PL_IBAN),
        (f"Przelew na {PL_IBAN} PLN 1200", PL_IBAN),
        (f"Przelew na {PL_IBAN} 100 zł", PL_IBAN),
        ("Rachunek PL61109010140000071219812874 EUR", "PL61109010140000071219812874"),
        ("Konto PL61109010140000071219812874 PKO BP do piątku.", "PL61109010140000071219812874"),
        ("IBAN: SE45 5000 0000 0583 9825 7466 BIC: ESSESESS", "SE45 5000 0000 0583 9825 7466"),
        ("IBAN: AT61 1904 3002 3457 3201 EUR", "AT61 1904 3002 3457 3201"),
        ("IBAN: BE68 5390 0754 7034 BIC GEBABEBB", "BE68 5390 0754 7034"),
    ],
)
def test_iban_is_cut_at_its_registered_length_when_a_short_word_follows(text, iban):
    """The pattern took "PLN" or "BIC" for one more group, so the checksum failed on the lot."""
    spans = RegexGuard().detect(text, {"IBAN"})
    assert [text[s.start : s.end] for s in spans] == [iban]


@pytest.mark.parametrize(
    ("text", "entity_type", "value"),
    [
        ("moje konto: pl61 1090 1014 0000 0712 1981 2874", "IBAN", PL_IBAN.lower()),
        (
            "przelej na pl61109010140000071219812874 do piątku",
            "IBAN",
            "pl61109010140000071219812874",
        ),
        ("IBAN gb82 west 1234 5698 7654 32", "IBAN", "gb82 west 1234 5698 7654 32"),
        ("IBAN de89 3704 0044 0532 0130 00", "IBAN", "de89 3704 0044 0532 0130 00"),
        ("IBAN ch93 0076 2011 6238 5295 7", "IBAN", "ch93 0076 2011 6238 5295 7"),
        ("mój dowód to abc412345, dzięki", "PL_ID", "abc412345"),
        ("vin auta: wvwzzz1jz3w386752", "VIN", "wvwzzz1jz3w386752"),
    ],
)
def test_identifier_is_detected_when_typed_in_lowercase(text, entity_type, value):
    spans = merge_spans(RegexGuard().detect(text, ALL), text)
    assert [(s.entity_type, text[s.start : s.end]) for s in spans] == [(entity_type, value)]


@pytest.mark.parametrize(
    "text",
    [
        "kod ab12 abcd efgh ijkl w systemie",  # no such country, so not an IBAN in lowercase
        "dla 120000 osób, ich 250000 głosów",  # a short word and a number, not an ID card
    ],
)
def test_lowercase_text_is_not_mistaken_for_an_iban_or_an_id_card(text):
    assert RegexGuard().detect(text, {"IBAN", "PL_ID"}) == []


@pytest.mark.parametrize(
    ("text", "card"),
    [
        ("Karta 4111 1111 1111 1111 wygasa 12/27.", "4111 1111 1111 1111"),
        ("Dane karty: 4111 1111 1111 1111 12/27, CVV na odwrocie.", "4111 1111 1111 1111"),
        ("Pozycja 3 4111 1111 1111 1111 obciążona dwukrotnie.", "4111 1111 1111 1111"),
        ("tel. 600 700 800 4111 1111 1111 1111", "4111 1111 1111 1111"),
        ("Karta 4111-1111-1111-1111.", "4111-1111-1111-1111"),
        ("Amex 3782 822463 10005 do zwrotu.", "3782 822463 10005"),
        ("Numer 4111111111111111, ważna do 12/27.", "4111111111111111"),
    ],
)
def test_card_number_is_masked_exactly_when_other_numbers_stand_next_to_it(text, card):
    """The whole run of numbers used to be tested, failed the checksum and left the card in clear;
    and the span ended on the separator after the card, gluing the token to the next word."""
    spans = RegexGuard().detect(text, {"CREDIT_CARD"})
    assert [text[s.start : s.end] for s in spans] == [card]


@pytest.mark.parametrize("value", ["0048 600 700 800", "0048 512 345 678", "0048512345678"])
def test_phone_is_not_typed_as_a_card_when_dialled_with_0048(value):
    """These pass the Luhn check, but no card number starts with 0, so the phone keeps its type."""
    assert is_valid_luhn(value)
    text = f"Proszę dzwonić: {value}"
    spans = merge_spans(RegexGuard().detect(text, ALL), text)
    assert [(s.entity_type, text[s.start : s.end]) for s in spans] == [("PHONE", value)]


@pytest.mark.parametrize(
    "text",
    [
        "Proszę o korektę faktury FV 2024123 z dnia 5 marca, kwota się nie zgadza.",
        "Zamówienie ZK 1000457 nie dotarło, a WZ 2024001 wystawiono wczoraj.",
        "Numer faktury: FV2024001",
        "Rozchód RW 7654321 zaksięgowany.",
        "Nowy numer zamówienia: zk1234567.",
    ],
)
def test_document_number_is_not_mistaken_for_a_passport(text):
    assert RegexGuard().detect(text, {"PL_PASSPORT"}) == []


@pytest.mark.parametrize(
    ("text", "passport"),
    [
        ("Paszport nr AB1234567", "AB1234567"),
        ("nr paszportu: EA 1234567", "EA 1234567"),
        ("passport no. EA1234567", "EA1234567"),
        ("mój paszport to ea1234567", "ea1234567"),
        ("nr paszportu: FV 1234567", "FV 1234567"),  # the label outweighs the document symbol
        ("Dane: Jan Kowalski, EA 1234567, ważny do 2030 r.", "EA 1234567"),
    ],
)
def test_passport_is_detected_when_labelled_or_not_a_document_symbol(text, passport):
    spans = RegexGuard().detect(text, {"PL_PASSPORT"})
    assert [text[s.start : s.end] for s in spans] == [passport]


@pytest.mark.parametrize(
    ("text", "amount"),
    [
        ("Wartość umowy: PLN 100000 netto, płatne w dwóch ratach.", "PLN 100000"),
        ("Kwota kredytu EUR 124000, oprocentowanie 5%.", "EUR 124000"),
        ("Budżet projektu: USD 120000, z czego połowa w Q1.", "USD 120000"),
        ("Wynagrodzenie roczne PLN 155000 brutto.", "PLN 155000"),
    ],
)
def test_amount_is_not_an_id_card_when_it_opens_with_a_currency_code(text, amount):
    """Each of these amounts passes the ID card's mod-10 check, as one in ten of them does."""
    assert is_valid_pl_id(amount)
    assert RegexGuard().detect(text, {"PL_ID"}) == []


def test_id_card_with_a_currency_series_is_detected_after_an_id_card_label():
    text = "Seria i numer dowodu: CHF912345"
    spans = RegexGuard().detect(text, {"PL_ID"})
    assert [text[s.start : s.end] for s in spans] == ["CHF912345"]


@pytest.mark.parametrize(
    ("text", "entity_type", "value"),
    [
        ("Numer PESEL: 5 0 8 1 0 1 1 2 3 5 4", "PESEL", "5 0 8 1 0 1 1 2 3 5 4"),
        ("PESEL 508101 12354 (data urodzenia i numer)", "PESEL", "508101 12354"),
        ("Identyfikator podatkowy NIP: 5 2 6 0 0 0 0 0 0 5", "NIP", "5 2 6 0 0 0 0 0 0 5"),
        (
            "Numer rachunku: 6 1 1 0 9 0 1 0 1 4 0 0 0 0 0 7 1 2 1 9 8 1 2 8 7 4",
            "IBAN",
            "6 1 1 0 9 0 1 0 1 4 0 0 0 0 0 7 1 2 1 9 8 1 2 8 7 4",
        ),
    ],
)
def test_identifier_is_detected_when_its_digits_are_spaced(text, entity_type, value):
    """Forms print one box per digit, and text extraction keeps the gaps between them."""
    spans = merge_spans(RegexGuard().detect(text, ALL), text)
    assert [(s.entity_type, text[s.start : s.end]) for s in spans] == [(entity_type, value)]


@pytest.mark.parametrize(
    "text", ["Zamówienie 123456 12345 w drodze.", "Pozycje: 1 2 3 4 5 6 7 8 9 0 1 2"]
)
def test_spaced_digits_are_not_a_pesel_when_the_checksum_fails(text):
    assert RegexGuard().detect(text, {"PESEL", "NIP"}) == []


@pytest.mark.parametrize(
    "value",
    [
        "2001:0db8:85a3:0000:0000:8a2e:0370:7334",
        "2001:db8::ff00:42:8329",
        "::1",
        "fe80::1ff:fe23:4567:890a",
        "::ffff:192.168.0.1",
    ],
)
def test_an_ipv6_address_is_detected_in_any_of_its_written_forms(value):
    """Merged, because the IPv4-mapped form matches both rules and merge_spans is what decides."""
    text = f"Nowy adres to {value}, port 8443."
    spans = merge_spans(RegexGuard().detect(text, {"IP_ADDRESS"}))
    assert [text[s.start : s.end] for s in spans] == [value]


@pytest.mark.parametrize(
    "text",
    [
        "MAC 3C:22:FB:1A:0B:9E nie jest adresem IP.",
        "Godzina 12:30, cena 10:1, stosunek 3:4.",
        "Zobacz https://example.test:8443/panel",
    ],
)
def test_something_that_only_looks_like_ipv6_is_left_alone(text):
    assert RegexGuard().detect(text, {"IP_ADDRESS"}) == []


def test_a_mac_address_is_still_a_mac_address():
    text = "Interfejs ma MAC 3C:22:FB:1A:0B:9E."
    spans = RegexGuard().detect(text, {"MAC_ADDRESS"})
    assert [text[s.start : s.end] for s in spans] == ["3C:22:FB:1A:0B:9E"]


@pytest.mark.parametrize(
    "value", ["0048601234567", "0048 601 234 567", "+48601234567", "601 234 567"]
)
def test_a_polish_number_is_found_however_it_was_dialled(value):
    text = f"Zadzwoń {value} po siedemnastej."
    spans = RegexGuard().detect(text, {"PHONE"})
    assert [text[s.start : s.end] for s in spans] == [value]


@pytest.mark.parametrize(
    ("validator", "value"),
    [
        (is_valid_ipv4, "999.1.1.1"),
        (is_valid_ipv4, "10.0.0"),
        (is_valid_ipv6, "2001:db8::ff00::1"),  # two "::" abbreviations
        (is_valid_ipv6, "3C:22:FB:1A:0B:9E"),  # a MAC address, not an address
        (is_valid_ipv6, "12:30"),
    ],
)
def test_something_shaped_like_an_address_but_invalid_is_rejected(validator, value):
    assert validator(value) is False


@pytest.mark.parametrize(
    "text",
    [
        "ITEM # DESCRIPTION QTY UNIT PRICE LINE TOTAL M0061 Catalyst 1 liter",
        "Total VAT     214.57",
        "Portal Klienta 3 dostępny",
    ],
)
def test_a_word_that_merely_ends_in_a_street_prefix_is_not_an_address(text):
    """A total line read as "al. M0061 Catalyst 1" and put a token inside the word TOTAL."""
    assert RegexGuard().detect(text, {"ADDRESS"}) == []


@pytest.mark.parametrize("text", ["al. Jerozolimskie 44", "Al. Niepodległości 18", "ul. Długa 5"])
def test_a_real_street_prefix_still_starts_an_address(text):
    spans = RegexGuard().detect(text, {"ADDRESS"})
    assert [text[s.start : s.end] for s in spans] == [text]


def masked(text: str, enabled=ALL) -> str:
    return Anonymizer([RegexGuard()], enabled=set(enabled)).anonymize_sync(text).anonymized


def test_pesel_with_check_digit_zero_is_masked():
    """One PESEL in ten ends in 0: its weighted sum is a multiple of ten."""
    assert is_valid_pesel("50810110048")
    assert masked("PESEL 50810110048") == "PESEL <PESEL_1>"


def test_pesel_of_someone_born_on_the_31st_is_masked():
    assert is_valid_pesel("50813110007")
    assert masked("PESEL 50813110007") == "PESEL <PESEL_1>"


@pytest.mark.parametrize("pesel", ["50920110004", "45921510007"])
def test_pesel_of_someone_born_in_december_is_masked(pesel):
    assert is_valid_pesel(pesel)
    assert masked(f"PESEL {pesel}") == "PESEL <PESEL_1>"


def test_nine_digit_regon_with_check_digit_zero_is_masked():
    assert is_valid_regon("123456160")
    assert masked("REGON 123456160", {"REGON"}) == "REGON <REGON_1>"


@pytest.mark.parametrize(
    "label",
    ["tel.", "tel. kom.", "kom.", "nr tel.", "telefon", "komórka", "fax", "phone"],
)
def test_nine_digit_number_after_phone_label_is_a_phone_not_regon(label):
    """A checksum-valid nine-digit phone after a phone label was labelled REGON (#8)."""
    text = f"{label} 123456785"
    spans = merge_spans(RegexGuard().detect(text, {"REGON", "PHONE"}), text)
    assert [(s.entity_type, text[s.start : s.end]) for s in spans] == [("PHONE", "123456785")]


def test_nine_digit_number_after_regon_label_stays_regon():
    text = "REGON 123456785"
    spans = merge_spans(RegexGuard().detect(text, {"REGON", "PHONE"}), text)
    assert [(s.entity_type, text[s.start : s.end]) for s in spans] == [("REGON", "123456785")]


@pytest.mark.parametrize("text", ["numer 123456785", "hotel 123456785", "Pastel 123456785"])
def test_unlabelled_checksum_valid_nine_digits_stay_regon(text):
    """A phone label starts a word: the "tel" at the end of "hotel" is none."""
    spans = merge_spans(RegexGuard().detect(text, {"REGON", "PHONE"}), text)
    assert [(s.entity_type, text[s.start : s.end]) for s in spans] == [("REGON", "123456785")]


def test_fourteen_digit_number_with_an_invalid_company_part_is_not_a_regon():
    assert not is_valid_regon("12345678000005")
    assert masked("Zamówienie 12345678000005", {"REGON"}) == "Zamówienie 12345678000005"


def test_fourteen_digit_regon_with_check_digit_zero_is_masked():
    assert is_valid_regon("12345678500010")
    assert masked("REGON 12345678500010", {"REGON"}) == "REGON <REGON_1>"


def test_shortest_registered_iban_is_masked():
    assert is_valid_iban("NO9386011117947")
    assert masked("Konto NO93 8601 1117 947 w banku.", {"IBAN"}) == "Konto <IBAN_1> w banku."


def test_iban_with_wrong_check_digits_is_not_masked_without_an_account_label():
    """PL61... is valid; PL60... leaves remainder 0, which no real IBAN has."""
    assert not is_valid_iban("PL60109010140000071219812874")
    text = "Numer PL60 1090 1014 0000 0712 1981 2874 jest w umowie."
    assert masked(text, {"IBAN"}) == text


@pytest.mark.parametrize(
    ("text", "account"),
    [
        (
            "Proszę o korektę, konto PL61 1090 1014 0000 0712 1921 2974. Dziękuję.",
            "PL61 1090 1014 0000 0712 1921 2974",
        ),
        ("Nr konta: 61 1090 1014 0000 0712 1921 2974.", "61 1090 1014 0000 0712 1921 2974"),
        ("IBAN PL60 1090 1014 0000 0712 1981 2874 w banku.", "PL60 1090 1014 0000 0712 1981 2874"),
    ],
)
def test_an_account_number_with_a_typo_after_its_label_is_still_an_account(text, account):
    """A request typed "konto PL61 1090 1014 0000 0712 1921 2974", a digit or two off a real
    account: the IBAN failed its checksum, and a card number read out of its middle was masked
    instead, with the country, the check digits and the last eight digits in the clear. After an
    account label the number is masked whole as an IBAN, as eleven digits after "PESEL" are."""
    spans = merge_spans(RegexGuard().detect(text, ALL), text)
    assert [(s.entity_type, text[s.start : s.end]) for s in spans] == [("IBAN", account)]


@pytest.mark.parametrize(
    "text",
    [
        "Numer PL61 1090 1014 0000 0712 1921 2974 jest w umowie.",
        "Numer 61 1090 1014 0000 0712 1921 2974 jest w umowie.",
    ],
)
def test_no_card_is_read_out_of_an_account_number(text):
    """Without a label a number shaped as an account but failing its checksum is no IBAN, and it
    is no card either: a card is never a slice of an account number."""
    assert RegexGuard().detect(text, {"CREDIT_CARD", "IBAN"}) == []


@pytest.mark.parametrize("card", ["4000123412341235005", "4000 1234 1234 1235 005"])
def test_nineteen_digit_card_is_masked(card):
    assert masked(f"Karta {card} ważna.", {"CREDIT_CARD"}) == "Karta <KARTA_1> ważna."


def test_hyphenated_iban_followed_by_a_currency_is_cut_at_its_length():
    text = "Konto: PL61-1090-1014-0000-0712-1981-2874-PLN"
    assert masked(text, {"IBAN"}) == "Konto: <IBAN_1>-PLN"


def test_lowercase_identifier_passing_mod_97_is_not_an_iban():
    """A session id or hash passes mod 97 one time in 97; only capitals get the fallback."""
    text = "Sesja zz64deadbeefcafe1234 wygasła."
    assert is_valid_iban("zz64deadbeefcafe1234")
    assert masked(text, {"IBAN"}) == text


def test_bare_26_digit_number_with_a_wrong_checksum_is_not_an_iban():
    text = "Nr zamówienia 12 3456 7890 1234 5678 9012 3456 w systemie."
    assert masked(text, {"IBAN"}) == text


def test_card_is_not_read_out_of_the_middle_of_a_longer_number():
    """4000 1234 1234 0004 passes Luhn, but here it is a slice of a 24-digit reference."""
    text = "Numer referencyjny 1111 4000 1234 1234 0004 9999 w systemie."
    assert masked(text, {"CREDIT_CARD"}) == text


@pytest.mark.parametrize("card", ["4000 1234 1234 4", "4000123412344"])
def test_thirteen_digit_card_is_masked(card):
    assert masked(f"Karta {card} ważna.", {"CREDIT_CARD"}) == "Karta <KARTA_1> ważna."


def test_three_digit_group_ends_a_card_candidate():
    """ "4000 1234 123 4004" passes Luhn as a whole, but a card never has a short inner group."""
    text = "Kod 4000 1234 123 4004 na fakturze."
    assert masked(text, {"CREDIT_CARD"}) == text


def test_longest_valid_card_is_taken_when_a_prefix_also_passes_luhn():
    """Taking the 16-digit prefix sends the last three digits of the card in the clear."""
    text = "Karta 4000 1234 1234 1234 008 ważna."
    assert masked(text, {"CREDIT_CARD"}) == "Karta <KARTA_1> ważna."


@pytest.mark.parametrize(
    "text",
    [
        "PESEL: 15501416181",  # the check digit is wrong
        "pesel 78059938421",  # day 99
        "Numer PESEL: 508101 12355",  # in parts, the check digit is wrong
    ],
)
def test_a_pesel_with_a_typo_right_after_its_label_is_masked(text):
    """Eleven digits right after "PESEL" are someone's number even when one of them is wrong."""
    assert masked(text, {"PESEL"}).endswith("<PESEL_1>")


@pytest.mark.parametrize(
    ("text", "enabled", "expected"),
    [
        # Social insurance in Poland is the PESEL, and a translated form calls it so.
        ("numer ubezpieczenia społecznego: 15501416181", {"PESEL"}, "<PESEL_1>"),
        ("numeru ubezpieczenia (78059938421)", {"PESEL"}, "<PESEL_1>)"),
        # The check digit is wrong in each: one keystroke off a real number.
        ("NIP: 123-456-32-19", {"NIP"}, "<NIP_1>"),
        ("nr NIP 1234563219", {"NIP"}, "<NIP_1>"),
        ("numer dowodu osobistego: ABA300001", {"PL_ID"}, "<DOWOD_1>"),
        ("Dowód osobisty nr XYZ123456", {"PL_ID"}, "<DOWOD_1>"),
        ("numer karty kredytowej 4111 1111 1111 1112", {"CREDIT_CARD"}, "<KARTA_1>"),
        ("card number: 5500-0000-0000-0005", {"CREDIT_CARD"}, "<KARTA_1>"),
    ],
)
def test_an_identifier_with_a_typo_right_after_its_label_is_masked(text, enabled, expected):
    """A number its label names is someone's even when a digit is wrong: without the label the
    checksum decides, and a mistyped NIP, ID card or card number after its label went out."""
    assert masked(text, enabled).endswith(expected)


@pytest.mark.parametrize(
    ("text", "enabled"),
    [
        ("Faktura 123-456-32-19 opłacona.", {"NIP"}),
        ("Kod produktu XYZ123456 w magazynie.", {"PL_ID"}),
        ("Zamówienie 4111 1111 1111 1112 wysłane.", {"CREDIT_CARD"}),
        ("numer ubezpieczenia pojazdu 15501416181", {"PESEL"}),
    ],
)
def test_the_same_numbers_without_their_label_are_left_alone(text, enabled):
    assert masked(text, enabled) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("nr zamówienia 15501416181", "nr zamówienia 15501416181"),
        ("Zamówienie 78059938421 wysłane.", "Zamówienie 78059938421 wysłane."),
        ("Klient 50810112354 dzwonił.", "Klient <PESEL_1> dzwonił."),
    ],
)
def test_eleven_digits_without_a_pesel_label_are_a_pesel_only_with_its_checksum(text, expected):
    assert masked(text, {"PESEL"}) == expected


@pytest.mark.parametrize(
    "text",
    [
        "PESEL 508 101 123 54",
        "PESEL 508-101-123-54",
        "PESEL 50 810 112 354",
        "PESEL: 50810 112354",
        "PESEL: 50810\u00a0112354",
        "nr PESEL 5081 0112 354",
    ],
)
def test_a_pesel_right_after_its_label_is_masked_whole_in_any_grouping(text):
    """Grouped 3-3-3-2 a PESEL went out as a phone with its last two digits in clear, and split
    after its fifth digit it was not masked at all."""
    label = re.match(r"\D*", text).group()
    assert masked(text) == f"{label}<PESEL_1>"


@pytest.mark.parametrize("text", ["Zamówienie 508 101 123 54", "Zamówienie 50810 112354"])
def test_grouped_digits_without_a_pesel_label_are_not_a_pesel(text):
    assert masked(text, {"PESEL"}) == text


@pytest.mark.parametrize(
    "text",
    ["KRS 0000012345", "KRS nr 0000012345", "wpisana do KRS pod numerem 0000012345"],
)
def test_a_krs_number_after_its_label_is_a_krs_even_where_it_passes_the_nip_checksum(text):
    """One ten-digit number in eleven passes the NIP checksum, and such a KRS number went out as
    `<NIP_1>`: masked, under the wrong name."""
    assert masked(text).endswith("<KRS_1>")


def test_a_nip_after_its_own_label_next_to_a_krs_number_stays_a_nip():
    assert masked("KRS 0000123456, NIP 1234563218") == "KRS <KRS_1>, NIP <NIP_1>"


def test_split_number_with_a_pesel_checksum_but_no_label_is_not_a_pesel():
    """A date-prefixed order number has the same shape and passes the checksum one time in ten."""
    text = "Zamówienie 508101-12354 wysłane."
    assert masked(text, {"PESEL"}) == text


def test_lowercase_passport_after_a_longer_label_is_masked():
    assert masked("Numer paszportu numer: ab1234567", {"PL_PASSPORT"}) == (
        "Numer paszportu numer: <PASZPORT_1>"
    )


def test_lowercase_invoice_symbol_after_a_registration_label_is_not_a_plate():
    """ "data rejestracji fv 12345" is the day an invoice was booked, whatever the letter case."""
    text = "Data rejestracji fv 12345 w systemie."
    assert masked(text, {"PLATE"}) == text


@pytest.mark.parametrize(
    "text",
    [
        "konto PL61 1090 1014\n0000 0712 1981 2874 koniec",
        "konto PL61 1090 1014 0000\r\n0712 1981 2874 koniec",
    ],
)
def test_iban_wrapped_onto_the_next_line_is_masked(text):
    """A narrow column in a PDF or an e-mail breaks an IBAN between its groups."""
    assert masked(text, {"IBAN"}) == "konto <IBAN_1> koniec"


def test_iban_at_the_end_of_a_line_does_not_take_the_next_line_with_it():
    text = "PL61 1090 1014 0000 0712 1981 2874\n2024 Faktura"
    assert masked(text, {"IBAN"}) == "<IBAN_1>\n2024 Faktura"


SECOND_IBAN = "PL07 1090 1014 0000 0000 0000 0001"  # made-up digits with valid check digits


@pytest.mark.parametrize(
    "joint",
    [
        pytest.param("\n", id="one per line"),
        pytest.param(" oraz ", id="joined by a word"),
        pytest.param(", ", id="comma"),
    ],
)
def test_the_second_of_two_grouped_ibans_is_masked_too(joint):
    """The first candidate ran on into the second IBAN, and the scan resumed after it."""
    text = f"Konta: {PL_IBAN}{joint}{SECOND_IBAN}"
    ibans = [
        text[span.start : span.end]
        for span in RegexGuard().detect(text, ALL)
        if span.entity_type == "IBAN"
    ]
    assert ibans == [PL_IBAN, SECOND_IBAN]


def _found(text, entity_type):
    return [
        text[span.start : span.end]
        for span in RegexGuard().detect(text, ALL)
        if span.entity_type == entity_type
    ]


@pytest.mark.parametrize(
    "text",
    ["ur. 15.03.1985r. w Krakowie", "urodzony 15 marca 1985r.", "data urodzenia: 1985-03-15r"],
)
def test_a_birth_date_with_the_year_abbreviation_glued_on_is_masked(text):
    """A word boundary after the year let "1985r." go out whole."""
    assert len(_found(text, "BIRTH_DATE")) == 1
    assert not _found(text, "BIRTH_DATE")[0].endswith("r")


@pytest.mark.parametrize(
    "text",
    [
        "wpisana do KRS pod numerem 0000123456",
        "KRS pod nr 0000123456",
        "KRS No. 0000123456",
        "KRS: 0000123456",
    ],
)
def test_krs_is_found_in_the_usual_phrasings(text):
    assert _found(text, "KRS") == ["0000123456"]


@pytest.mark.parametrize(
    ("text", "address"),
    [
        ("Mieszka przy ulicy Długiej 5 od lat.", "ulicy Długiej 5"),
        ("Przeprowadził się na ulicę Polną 12/4.", "ulicę Polną 12/4"),
        ("Biuro na placu Wolności 2.", "placu Wolności 2"),
        ("Dom w alei Róż 3.", "alei Róż 3"),
        ("Mieszkanie na osiedlu Słonecznym 14.", "osiedlu Słonecznym 14"),
    ],
)
def test_an_address_after_an_inflected_street_word_is_masked(text, address):
    """Only the nominative "ulica" was a street word, and prose uses the other cases."""
    assert _found(text, "ADDRESS") == [address]


@pytest.mark.parametrize(
    "text",
    [
        "15.03.2024 4111 1111 1111 1111 Zakup 100,00 PLN",
        "15.03.2024 4111111111111111 Zakup 100,00 PLN",
        "Karta ważna do 2027 4111 1111 1111 1111",
        "2024-03-15 4111 1111 1111 1111 zakup",
    ],
)
def test_a_card_right_after_a_four_digit_number_is_masked(text):
    """After the year of a date, every following group was skipped and the card went out."""
    assert [found.replace(" ", "") for found in _found(text, "CREDIT_CARD")] == ["4111111111111111"]


def test_a_long_chain_of_four_digit_groups_is_still_not_sliced_into_a_card():
    """Five groups or more are an account or reference number, not a year and a card."""
    assert _found("Ref. 1234 4111 1111 1111 1111 9999", "CREDIT_CARD") == []


# --- profile links, written-out e-mails, streets without a prefix and English dates ------------


@pytest.mark.parametrize(
    ("text", "link"),
    [
        (
            "LinkedIn: https://www.linkedin.com/in/jan-kowalski-1a2b3c",
            "https://www.linkedin.com/in/jan-kowalski-1a2b3c",
        ),
        ("linkedin.com/in/jan-kowalski-1a2b3c/", "linkedin.com/in/jan-kowalski-1a2b3c"),
        ("pl.linkedin.com/in/jan-kowalski", "pl.linkedin.com/in/jan-kowalski"),
        ("GitHub: github.com/jkowalski.", "github.com/jkowalski"),
        ("Kod: https://github.com/jkowalski/weather-app", "https://github.com/jkowalski"),
        ("Portfolio: https://jkowalski.github.io/projekty", "https://jkowalski.github.io"),
        ("repozytorium jkowalski.github.io", "jkowalski.github.io"),
        ("gist.github.com/jkowalski/abc", "gist.github.com/jkowalski"),
        ("https://gitlab.com/jkowalski", "https://gitlab.com/jkowalski"),
        ("Instagram: instagram.com/jan.kowalski", "instagram.com/jan.kowalski"),
        ("https://x.com/jkowalski", "https://x.com/jkowalski"),
        ("https://www.youtube.com/@jankowalski", "https://www.youtube.com/@jankowalski"),
        ("https://medium.com/@jkowalski/moj-artykul-123", "https://medium.com/@jkowalski"),
        (
            "stackoverflow.com/users/123456/jan-kowalski",
            "stackoverflow.com/users/123456/jan-kowalski",
        ),
    ],
)
def test_a_link_to_a_profile_is_masked_up_to_its_handle(text, link):
    """A LinkedIn link carries the name, and a GitHub login reappears in every repository."""
    assert _found(text, "LINK") == [link]


@pytest.mark.parametrize(
    "text",
    [
        "Zobacz github.com/features oraz https://github.com/topics/python",
        "Grupa: https://www.facebook.com/groups/12345",
        "Film: https://www.youtube.com/watch?v=abc123",
        "Szukaj na https://x.com/search?q=praca",
        "Aplikuj przez https://kariera.example.pl/oferty/123",
        "LinkedIn firmy: linkedin.com/company/kodex",
        "Dokumentacja: https://docs.github.com/en/get-started",
        "Pisz na jan@github.com",
    ],
)
def test_a_link_that_names_nobody_stays_readable(text):
    assert _found(text, "LINK") == []


@pytest.mark.parametrize(
    ("link", "handle"),
    [
        ("https://github.com/jkowalski/weather-app", "jkowalski"),
        ("jkowalski.github.io", "jkowalski"),
        ("https://www.linkedin.com/in/jan-kowalski-1a2b3c/", "jan-kowalski-1a2b3c"),
        ("https://jankowalski.example", None),
        ("https://github.com/features", None),
    ],
)
def test_profile_handle_names_the_account_a_link_belongs_to(link, handle):
    assert profile_handle(link) == handle


@pytest.mark.parametrize(
    "address",
    [
        "jan.kowalski [at] example.com",
        "jan.kowalski(at)example.com",
        "jan.kowalski (małpa) poczta.example.pl",
        "jan.kowalski [at] example [dot] com",
        "JAN.KOWALSKI [AT] EXAMPLE.COM",
    ],
)
def test_an_address_with_its_at_written_out_is_masked_whole(address):
    """ "jan.kowalski [at] example.com" went out with only "jan" masked, as a first name."""
    assert _found(f"Pisz: {address}, odpowiem.", "EMAIL") == [address]


def test_at_as_an_english_word_is_no_address():
    assert _found("Meet me at example.com tomorrow", "EMAIL") == []


@pytest.mark.parametrize(
    ("text", "address"),
    [
        ("Adres: Długa 5 m. 4, 00-238 Warszawa", "Długa 5 m. 4"),
        ("Długa 5/12, 00-238 Warszawa", "Długa 5/12"),
        ("Aleja Róż 3 31-150 Kraków", "Aleja Róż 3"),
        ("3 Maja 12, 00-001 Warszawa", "3 Maja 12"),
        ("Jan Kowalski, Kwiatowa 12, 30-001 Kraków", "Kwiatowa 12"),
    ],
)
def test_a_street_without_its_prefix_is_masked_before_a_postcode(text, address):
    """Only the postcode was masked, and the street in front of it went out."""
    assert _found(text, "ADDRESS") == [address]


@pytest.mark.parametrize(
    "text", ["Windows 11, Office 365", "NIP 1234567890, 00-950 Warszawa", "Kwiatowa 12 w Krakowie"]
)
def test_a_word_and_a_number_with_no_postcode_after_them_are_no_address(text):
    assert _found(text, "ADDRESS") == []


@pytest.mark.parametrize(
    ("text", "address"),
    [
        ("Adres: Japczaka 17.", "Japczaka 17"),
        ("adres Długa 5 m. 4, piętro drugie", "Długa 5 m. 4"),
        ("Klient zam. Kwiatowa 12/4.", "Kwiatowa 12/4"),
        ("Zamieszkała: Jana Pawła II 17", "Jana Pawła II 17"),
        ("Pan Nowak mieszka przy Długiej 5.", "Długiej 5"),
        ("Kurier odbierze paczkę z Długiej 17 w Białymstoku.", "Długiej 17"),
        ("Paczka trafi do Mickiewicza 3 w Nowym Sączu.", "Mickiewicza 3"),
        ("Spotkanie przy Rynku 5 w Gdańsku.", "Rynku 5"),
        ("Odbiór ze Słonecznej 14A w Łodzi.", "Słonecznej 14A"),
    ],
)
def test_a_street_without_its_prefix_or_postcode_is_masked_after_a_label_or_before_a_town(
    text, address
):
    """With neither "ul." nor a postcode the street and its number went out in clear."""
    assert _found(text, "ADDRESS") == [address]


@pytest.mark.parametrize(
    ("text", "address"),
    [
        ("Biuro mieści się przy ulicy Długiej nr 36, 00-950 Warszawa.", "ulicy Długiej nr 36"),
        ("Adres: ul. Kwiatowa nr 12/4", "ul. Kwiatowa nr 12/4"),
        ("Spotkanie na placu Wolności nr 2.", "placu Wolności nr 2"),
        ("Dom przy al. Adama Mickiewicza numer 228.", "al. Adama Mickiewicza numer 228"),
        ("Klient zam. Polna nr 5.", "Polna nr 5"),
        ("Kurier odbierze paczkę z Długiej nr 17 w Białymstoku.", "Długiej nr 17"),
    ],
)
def test_an_address_with_nr_before_its_house_number_is_masked_whole(text, address):
    """ "przy ulicy Długiej nr 36": the "nr" in front of the number ended the street, and the
    street with its number went out in clear."""
    assert _found(text, "ADDRESS") == [address]


@pytest.mark.parametrize(
    ("text", "values"),
    [
        ("Ulica: Kwiatowa\nNumer domu: 8A\nMiasto: Kraków", ["Kwiatowa", "8A"]),
        ("Ulica: Jana Pawła II, nr budynku: 17/3", ["Jana Pawła II", "17/3"]),
        ("street: Długa; house number: 5", ["Długa", "5"]),
        ("Numer lokalu: 12", ["12"]),
    ],
)
def test_a_street_and_its_number_in_form_fields_are_masked(text, values):
    """A form or a CRM export puts the street and the house number in fields of their own,
    with no "ul." and no postcode next to them."""
    assert _found(text, "ADDRESS") == values


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("Ulica: Lipowa 5", "Lipowa 5"),
        ("Ulica: Lipowa 5\nMiasto: Kraków", "Lipowa 5"),
        ("Ulica: Lipowa 120\nkod pocztowy: 00-950", "Lipowa 120"),
        ("Ulica: Lipowa 5A/3; Miasto: Kraków", "Lipowa 5A/3"),
        ("Ulica: Lipowa nr 5, Miasto: Kraków", "Lipowa nr 5"),
        ("Ulica: Lipowa 5 m. 3", "Lipowa 5 m. 3"),
        ("Ulica: Jana Pawła II 12.", "Jana Pawła II 12"),
        ("Ulica: 3 Maja 7", "3 Maja 7"),
        ("street: Lipowa 5", "Lipowa 5"),
    ],
)
def test_a_house_number_after_the_street_in_its_field_is_masked_with_it(text, value):
    """A form with no field for the house number has it after the street. "Ulica: Lipowa 5"
    went out as "Ulica: <ADRES_1> 5", unless the number had one or two digits and the next line
    began with a capital letter, which read it as the day number of a name such as "3 Maja"."""
    assert _found(text, "ADDRESS") == [value]


def test_a_dotted_number_after_the_street_in_its_field_is_no_house_number():
    assert _found("Ulica: Lipowa 5.2.1", "ADDRESS") == ["Lipowa"]


@pytest.mark.parametrize(
    ("text", "town"),
    [
        ("UL. LIPOWA 5, 26-600 RADOM", "RADOM"),
        ("ul. Lipowa 5, 26-600 Radom", "Radom"),
        ("Biuro: ul. Długa 5, 30-001 Kraków.", "Kraków"),
        ("65-001 Zielona Góra", "Zielona Góra"),
        ("26-420 Nowe Miasto nad Pilicą", "Nowe Miasto nad Pilicą"),
        ("47-200 KĘDZIERZYN-KOŹLE", "KĘDZIERZYN-KOŹLE"),
        ("05-300 Mińsk Maz., ul. Okrzei 1", "Mińsk Maz"),
        ("26-600 RADOM NIP 7961234567", "RADOM"),
        ("30-001 Kraków Polska", "Kraków"),
    ],
)
def test_a_town_after_a_postcode_is_masked_in_any_case(text, town):
    """Places came from the language model alone, which reads a town in capitals only when it
    knows it, and the town of an address printed in capitals went out in clear."""
    assert _found(text, "LOCATION") == [town]


@pytest.mark.parametrize(
    ("text", "town"),
    [
        ("MIEJSCE URODZENIA: RADOM", "RADOM"),
        ("Miejsce urodzenia: Radom, woj. mazowieckie", "Radom"),
        ("Miasto: Kraków", "Kraków"),
        ("Miejscowość: Stare Babice k. Warszawy", "Stare Babice k. Warszawy"),
        ("City: Bristol", "Bristol"),
    ],
)
def test_a_town_in_a_form_field_is_masked_in_any_case(text, town):
    assert _found(text, "LOCATION") == [town]


@pytest.mark.parametrize(
    "text",
    [
        "Cena: 10-200 PLN",
        "Pakiet 50-100 MB",
        "Miasto: do ustalenia",
        "Tel. 12-345-67-89 Kraków",
        "Podaj kod pocztowy 50-223 Twojego miejsca zamieszkania.",
    ],
)
def test_a_number_range_an_empty_field_or_a_pronoun_is_no_town(text):
    assert _found(text, "LOCATION") == []


def test_the_label_of_the_next_field_after_a_postcode_is_no_town():
    """After a postcode, the label of the next field was masked as a town."""
    assert _found("Kod pocztowy: 20-204 Miasto: Łódź", "LOCATION") == ["Łódź"]


@pytest.mark.parametrize(
    "text",
    [
        "Ulica handlowa nr 1 w rankingu.",
        "Numer domu: brak",
        "Plac budowy nr 3 zamknięty.",
        "Ulica: do ustalenia",
    ],
)
def test_words_like_a_street_field_without_a_street_are_no_address(text):
    assert _found(text, "ADDRESS") == []


@pytest.mark.parametrize(
    "text",
    [
        "Działa na Windows 11 w Polsce.",
        "Zainstaluj na Windows 11 w firmie.",
        "Mamy Excel 365 w biurze.",
        "Sprzedaje iPhone 15 w Polsce.",
        "Działa na Windows 11 w Polsce i w Niemczech.",
        "Przejdź na Office 365 w Teams.",
        "Kupiłem do Excela 365 w Polsce dodatek.",
        "Adres IP 10.0.0.1 jest zajęty.",
        "Kwiatowa 12 w Krakowie",
    ],
)
def test_a_product_and_its_version_before_a_place_are_no_address(text):
    assert _found(text, "ADDRESS") == []


@pytest.mark.parametrize(
    ("text", "date"),
    [
        ("Date of birth: 15 March 1985", "15 March 1985"),
        ("date of birth: 15 Mar 1985", "15 Mar 1985"),
        ("DOB: March 15, 1985", "March 15, 1985"),
        ("Born 3rd May 1985 in Kraków", "3rd May 1985"),
    ],
)
def test_a_birth_date_written_in_english_is_masked(text, date):
    """A date written in English went out in the clear after "date of birth" or "born"."""
    assert _found(text, "BIRTH_DATE") == [date]


@pytest.mark.parametrize(
    ("text", "date"),
    [
        ("birthday: 1961-11-21", "1961-11-21"),
        ("Birthday 21 November 1961", "21 November 1961"),
        ("birth date: 1957-11-03", "1957-11-03"),
        ("birth_date=1957-11-03", "1957-11-03"),
        ("date_of_birth: 1957-11-03", "1957-11-03"),
        ("Geburtsdatum: 03.11.1957", "03.11.1957"),
        ("urodziny: 21.11.1961", "21.11.1961"),
    ],
)
def test_a_birth_date_after_birthday_or_a_label_of_code_is_masked(text, date):
    """A contact book an agent read gave "birthday" and "date_of_birth", and the dates after them
    went out in the clear."""
    assert _found(text, "BIRTH_DATE") == [date]


def test_a_date_written_in_english_is_a_date_and_no_birth_date_without_its_label():
    assert _found("Deadline: 15 June 2025", "DATE") == ["15 June 2025"]
    assert _found("Deadline: 15 June 2025", "BIRTH_DATE") == []


@pytest.mark.parametrize(
    "text",
    [
        "Numer prawa jazdy: 01234/15/1234",
        "nr prawa jazdy 00012/18/1465",
        "prawo jazdy nr ABX123456Z",
        "Driver's license number: D1234-5678-9012",
        "driving licence no. KOWAL703123J99XY",
    ],
)
def test_a_driving_licence_number_after_its_label_is_masked(text):
    """A driving licence number in an HR record or a rental agreement went out in clear: no rule
    knew it. Its shape differs by country, so the label is what makes it one."""
    assert masked(text, {"DRIVING_LICENCE"}).endswith("<PRAWO_JAZDY_1>")


@pytest.mark.parametrize(
    "text",
    [
        "Prawo jazdy kategorii B od 2015 roku.",
        "prawo jazdy: tak",
        "Ma prawo jazdy B1 i samochód.",
        "Kod produktu 01234/15/1234 w magazynie.",
    ],
)
def test_no_driving_licence_without_its_label_and_a_number(text):
    assert masked(text, {"DRIVING_LICENCE"}) == text


@pytest.mark.parametrize(
    ("text", "address"),
    [
        ("Adres: ul. 1000-lecia 5, 00-950 Warszawa", "ul. 1000-lecia 5"),
        ("Mieszka przy ul. 10-go Pułku Piechoty 55.", "ul. 10-go Pułku Piechoty 55"),
        ("Biuro: ul. 83. Pułku Strzelców 7", "ul. 83. Pułku Strzelców 7"),
        ("Dom przy ul. A. Słonimskiego 108.", "ul. A. Słonimskiego 108"),
        ("Adres: ul. Cypriana K. Norwida 21", "ul. Cypriana K. Norwida 21"),
        ("Siedziba: ul. inż. Bohdana Łozińskiego 11A", "ul. inż. Bohdana Łozińskiego 11A"),
        ("Adres: ul. ks. J. Popiełuszki 4", "ul. ks. J. Popiełuszki 4"),
        ("Adres: ul. Bohaterów Wojny 1920 r. 31", "ul. Bohaterów Wojny 1920 r. 31"),
        ("Mieszka przy ul. Nad Stawem 3 od lat.", "ul. Nad Stawem 3"),
        ("Adres: ul. Pod Lipami nad Wisłą 12", "ul. Pod Lipami nad Wisłą 12"),
        ('Adres: skwer im. "Solidarności" 31', 'skwer im. "Solidarności" 31'),
        ("Biuro na Wybrzeżu Kościuszkowskim 20.", "Wybrzeżu Kościuszkowskim 20"),
        ("Magazyn: Nabrzeże Wieleckie 5", "Nabrzeże Wieleckie 5"),
        ("Sklep przy Trakcie Lubelskim 120.", "Trakcie Lubelskim 120"),
        ("Lokal: Pasaż Grunwaldzki 3", "Pasaż Grunwaldzki 3"),
        ("Adres: bulw. Filadelfijski 8", "bulw. Filadelfijski 8"),
    ],
)
def test_streets_as_the_teryt_register_names_them_are_masked_whole(text, address):
    """Run through every street in GUS's TERYT register, the rules missed numbers in a street's
    name, initials, titles beyond the usual few, small words, quotes, years and prefixes such as
    "Wybrzeże" or "Trakt", and the street with its house number went out in clear."""
    assert _found(text, "ADDRESS") == [address]


@pytest.mark.parametrize(
    "text",
    [
        "Spotkanie 10-go maja o 12.",
        "Rocznica 1000-lecia 5 razy hucznie.",
        "Trakt handlowy przez 3 kraje.",
        "Dr A. Kowalski przyjmuje w pokoju 12.",
    ],
)
def test_numbers_and_initials_outside_a_street_are_no_address(text):
    assert _found(text, "ADDRESS") == []


@pytest.mark.parametrize(
    ("text", "address"),
    [
        ("Mieszkam przy ul. Lipowej 5. Od 5 lat pracuję jako księgowy.", "ul. Lipowej 5"),
        ("Mieszkam przy ul. Lipowej 5. Od 2019 roku pracuję zdalnie.", "ul. Lipowej 5"),
        ("Mieszkam przy ul. Lipowej 5. Mam 2 dzieci.", "ul. Lipowej 5"),
        ("Mieszkam przy ul. Lipowej 5. W 2019 roku zmieniłem pracę.", "ul. Lipowej 5"),
        ("Mieszkam przy ul. Lipowej 5. Wcześniej 3 lata w Radomiu.", "ul. Lipowej 5"),
        ("Biuro: al. Jana Pawła II 12. Na 3 piętrze jest recepcja.", "al. Jana Pawła II 12"),
        ("Adres: os. Słoneczne 4. Blok 2 stoi obok.", "os. Słoneczne 4"),
        ("Mieszkam przy ulicy Lipowej nr 5. Od 5 lat pracuję.", "ulicy Lipowej nr 5"),
        ("Mieszkam przy ul. Lipowej 5 m. 3. Od 5 lat pracuję.", "ul. Lipowej 5 m. 3"),
        ("Mieszkam przy ul. Lipowej 5 lok. 2. Od 5 lat pracuję.", "ul. Lipowej 5 lok. 2"),
        ("ADRES: UL. LIPOWA 5. OD 5 LAT BEZ ZMIAN.", "UL. LIPOWA 5"),
        ("Adres: Zielony Zaułek 26. Od 5 lat bez zmian.", "Zielony Zaułek 26"),
        ("Adres: ul. Mieszka 74. Od 5 lat bez zmian.", "ul. Mieszka 74"),
    ],
)
def test_a_dot_after_the_house_number_ends_the_address(text, address):
    """ "mieszkam przy ul. Lipowej 5. Od 5 lat pracuję" went out as "mieszkam przy <ADRES_1> lat
    pracuję": the "5." was read as a number the street's name counts by, as in "83. Pułku", "Od"
    as the next word of the name and the second 5 as the house number, so the start of the next
    sentence was masked with the address. The same reading started an address at the number
    itself where the street's kind or an address label stood right before it: "Zaułek 26. Od 5",
    and "74. Od 5" after "Mieszka"."""
    assert _found(text, "ADDRESS") == [address]


@pytest.mark.parametrize(
    "text",
    [
        "Zapłacił za 5. Od 5 lat nie płaci.",
        "Rozdział 5. Od 5 lat bez zmian.",
        "Osiedle ma bloków 12. Na 3 z nich są panele.",
    ],
)
def test_a_number_that_ends_a_sentence_starts_no_address(text):
    assert _found(text, "ADDRESS") == []


def test_the_sentence_after_an_address_is_left_as_written():
    text = (
        "Popraw moje CV. Nazywam się Jan Kowalski, tel. 600 100 200, e-mail "
        "jan.kowalski@example.com, mieszkam przy ul. Lipowej 5. Od 5 lat pracuję jako księgowy."
    )
    result = Anonymizer([RegexGuard()]).anonymize_sync(text)
    assert result.anonymized.endswith("mieszkam przy <ADRES_1>. Od 5 lat pracuję jako księgowy.")
    assert result.mapping["<ADRES_1>"] == "ul. Lipowej 5"


@pytest.mark.parametrize(
    "address",
    [
        "ul. Lipowa 5 m. 3",
        "ul. Lipowa 5 lok. 2",
        "ul. Lipowa 5/3",
        "al. Jana Pawła II 12",
        "os. Słoneczne 4",
        "ul. 3 Maja 7",
        "ul. Konstytucji 3 Maja 7",
        "ul. 83. Pułku Strzelców 7",
        "ul. Żołnierzy 8. Dywizji 5",
        "ul. Marynarzy 1. Batalionu Pułku Morskiego 12",
        "rondo 58. Lotniczego Pułku Szkolnego 3",
        "ul. Ofiar 13. Grudnia 5",
        "UL. ŻOŁNIERZY 8. DYWIZJI 5",
    ],
)
def test_an_address_with_a_dot_inside_it_is_still_masked_whole(address):
    """The dot of "m." and "lok." belongs to the flat number, and a number with a dot inside a
    street's name counts a unit or names a day, as the TERYT register has them."""
    assert _found(f"Adres: {address}", "ADDRESS") == [address]
    assert _found(f"Mieszka przy {address}. Od 5 lat pracuje.", "ADDRESS") == [address]


@pytest.mark.parametrize(
    ("text", "address"),
    [
        ("Jan Kowalski\nul. Lipowa 5\nOd 2019 roku pracuję jako księgowy.", "ul. Lipowa 5"),
        ("ul. Lipowa 5\nOd 5 lat pracuję jako księgowy.", "ul. Lipowa 5"),
        ("ul. Lipowa 5\r\nMam 2 dzieci.", "ul. Lipowa 5"),
        ("ul. Lipowa 5\nDoświadczenie 5 lat", "ul. Lipowa 5"),
        ("Adres: ul. Lipowa 5\nPESEL 44051401359", "ul. Lipowa 5"),
        ("Adres: ul. Lipowa 5\nNIP 5260000005", "ul. Lipowa 5"),
        ("ul. Lipowa 5\nTel 600 100 200", "ul. Lipowa 5"),
        ("ul. Lipowa 5\nKraków 30-001", "ul. Lipowa 5"),
        ("al. Jana Pawła II 12\nPiętro 3", "al. Jana Pawła II 12"),
        ("os. Słoneczne 4\nBlok 2 stoi obok.", "os. Słoneczne 4"),
        ("ul. 3 Maja 5\nOd 2019 roku bez zmian.", "ul. 3 Maja 5"),
        ("UL. LIPOWA 5\nOD 2019 ROKU BEZ ZMIAN", "UL. LIPOWA 5"),
        ("Mieszka przy Lipowej 5\nOd 5 lat pracuje.", "Lipowej 5"),
    ],
)
def test_the_end_of_a_line_after_the_house_number_ends_the_address(text, address):
    """A CV has the address on a line of its own. "ul. Lipowa 5" with "Od 2019 roku" on the next
    line went out as one address that ran on to the "2019": the 5 was read as the day number of
    a name such as "3 Maja", the first word of the next line as the name's next word and the
    number after it as the house number. With "PESEL 44051401359" on the next line, the PESEL
    was masked as part of the address."""
    assert _found(text, "ADDRESS") == [address]


def test_a_number_on_the_line_after_an_address_keeps_its_own_type():
    text = "Adres: ul. Lipowa 5\nPESEL 44051401359\nTel 600 100 200"
    result = Anonymizer([RegexGuard()]).anonymize_sync(text)
    assert result.anonymized == "Adres: <ADRES_1>\nPESEL <PESEL_1>\nTel <TELEFON_1>"
    assert result.mapping["<ADRES_1>"] == "ul. Lipowa 5"


@pytest.mark.parametrize(
    "address",
    [
        "ul. Konstytucji 3\nMaja 5",
        "ul. Żołnierzy 27\nWołyńskiej Dywizji Piechoty 5",
        "ul. Bohaterów 14\nBrygady 7",
        "ul. Jana\nPawła II 12",
        "ul. Konstytucji 3 Maja 5",
    ],
)
def test_a_street_name_broken_over_two_lines_is_still_masked_whole(address):
    """A PDF breaks a long name where the line ends, also right after its number."""
    assert _found(address, "ADDRESS") == [address]


@pytest.mark.parametrize(
    "text",
    [
        "Prosimy o podanie numeru prawa jazdy (AB12345C78).",
        "Przesyłam kopię prawa jazdy – 01234/15/1234 – w załączniku.",  # noqa: RUF001 - a dash, meant
        "Numer prawa jazdy (jeśli dotyczy): XY98765Z43",
        "Driver's License Number (if applicable): D1234-5678",
        "prawo jazdy kat. B nr 00012/18/1465",
        "Proszę o kartę kierowcy (PL0000012345678).",
        "numer karty kierowcy: PL0000012345678",
    ],
)
def test_a_driving_licence_number_after_its_label_in_other_forms_is_masked(text):
    """The number came in brackets or after a dash, with "(jeśli dotyczy)" between the label and
    the colon, after "kat. B", or as the number of a tachograph driver card, and went out."""
    assert "<PRAWO_JAZDY_1>" in masked(text, {"DRIVING_LICENCE"})


@pytest.mark.parametrize(
    "text",
    [
        "Prawo jazdy (kat. B) od 2015 roku.",
        "Ma prawo jazdy (2015) i samochód.",
        "Karta kierowcy jest ważna do końca roku.",
    ],
)
def test_a_driving_licence_label_without_a_number_after_it_masks_nothing(text):
    assert masked(text, {"DRIVING_LICENCE"}) == text


# ---------- land registers, parcels and case numbers ----------


@pytest.mark.parametrize(
    ("value", "ok"),
    [
        ("WA1M/00012345/1", True),
        ("KR1P/00054321/4", True),
        ("PO1P/00098765/7", True),
        ("gd1g / 00011111 / 4", True),  # lowercase, the slashes spaced
        ("WA1M/00012345/2", False),  # a wrong check digit
        ("WA1Q/00012345/1", False),  # no court code has a Q
        ("WA1M/0012345/1", False),  # seven digits
        ("W11M/00012345/1", False),  # a digit where the code has a letter
    ],
)
def test_land_register_check_digit(value, ok):
    assert is_valid_land_register(value) is ok


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Nieruchomość ma księgę wieczystą WA1M/00012345/1.",
            "Nieruchomość ma księgę wieczystą <KW_1>.",
        ),
        ("Numer wa1m/00012345/1 z czatu.", "Numer <KW_1> z czatu."),
        # After its label the shape is enough: a typo in the check digit still names the property.
        ("KW nr WA1M/00012345/2 prowadzi sąd.", "KW nr <KW_1> prowadzi sąd."),
        ("nr KW: KR1P/00054321/4", "nr KW: <KW_1>"),
        (
            "w księdze wieczystej KW o numerze PO1P/00098765/7",
            "w księdze wieczystej KW o numerze <KW_1>",
        ),
        # A register from before the electronic one has a plain number.
        (
            "Księga wieczysta nr 12345 została zamknięta.",
            "Księga wieczysta nr <KW_1> została zamknięta.",
        ),
    ],
)
def test_land_register_number_is_masked(text, expected):
    assert masked(text, {"LAND_REGISTER"}) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Numer WA1M/00012345/2 bez etykiety i z błędną cyfrą kontrolną.",
        "Dowód KW nr 1234 z kasy.",  # a cash voucher
        "Opłata za wpis do księgi wieczystej 200 zł.",
    ],
)
def test_land_register_lookalikes_are_not_masked(text):
    assert masked(text, {"LAND_REGISTER"}) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("działka ewidencyjna nr 123/4", "działka ewidencyjna nr <DZIALKA_1>"),
        ("Działka 123/4 o powierzchni 0,1200 ha", "Działka <DZIALKA_1> o powierzchni 0,1200 ha"),
        ("działka gruntu oznaczona numerem 245", "działka gruntu oznaczona numerem <DZIALKA_1>"),
        (
            "działki nr 12/3, 12/4 i 15/1",
            "działki nr <DZIALKA_1>, <DZIALKA_2> i <DZIALKA_3>",
        ),
        ("dz. ew. 77/1 oraz dz. nr 78/2", "dz. ew. <DZIALKA_1> oraz dz. nr <DZIALKA_2>"),
        ("nr działki: 456/7", "nr działki: <DZIALKA_1>"),
        ("Identyfikator 146501_8.0101.123/4", "Identyfikator <DZIALKA_1>"),
        ("Identyfikator 146501_8.0101.AR_12.55/6", "Identyfikator <DZIALKA_1>"),
    ],
)
def test_parcel_number_is_masked(text, expected):
    assert masked(text, {"PARCEL"}) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # "Działce" and "działek" have no "k" after the "ł".
        ("Dom stoi na działce nr 123/4.", "Dom stoi na działce nr <DZIALKA_1>."),
        ("Dom stoi na działce 123/4.", "Dom stoi na działce <DZIALKA_1>."),
        (
            "Dom stoi na działce ewidencyjnej nr 123/4.",
            "Dom stoi na działce ewidencyjnej nr <DZIALKA_1>.",
        ),
        ("Sprzedaż działek nr 12/3 i 12/4.", "Sprzedaż działek nr <DZIALKA_1> i <DZIALKA_2>."),
        (
            "Podział działek nr 12/3, 12/4 i 15/1.",
            "Podział działek nr <DZIALKA_1>, <DZIALKA_2> i <DZIALKA_3>.",
        ),
        ("na działce gruntu o numerze 245", "na działce gruntu o numerze <DZIALKA_1>"),
        (
            "działek oznaczonych numerami 101 i 102",
            "działek oznaczonych numerami <DZIALKA_1> i <DZIALKA_2>",
        ),
        ("DOM NA DZIAŁCE NR 123/4", "DOM NA DZIAŁCE NR <DZIALKA_1>"),
        # The reversed order.
        ("numery działek 45/6 i 45/7", "numery działek <DZIALKA_1> i <DZIALKA_2>"),
        ("Nr działek: 45/6, 45/7", "Nr działek: <DZIALKA_1>, <DZIALKA_2>"),
        # Typed without Polish letters.
        ("dom stoi na dzialce nr 123/4", "dom stoi na dzialce nr <DZIALKA_1>"),
        ("dom stoi na dzialce 123/4", "dom stoi na dzialce <DZIALKA_1>"),
        ("sprzedaz dzialek nr 12/3 i 12/4", "sprzedaz dzialek nr <DZIALKA_1> i <DZIALKA_2>"),
        ("numery dzialek 45/6", "numery dzialek <DZIALKA_1>"),
    ],
)
def test_parcel_number_is_masked_after_dzialce_and_dzialek(text, expected):
    assert masked(text, {"PARCEL"}) == expected


@pytest.mark.parametrize(
    "word",
    [
        *("działka", "działki", "działce", "działkę", "działką", "działko"),  # one, in each case
        *("działek", "działkom", "działkami", "działkach"),  # several
        *("dzialka", "dzialki", "dzialce", "dzialke", "dzialek", "dzialkach"),  # no Polish letters
        *("Działce", "DZIAŁEK"),
    ],
)
def test_parcel_number_is_masked_after_every_form_of_the_word(word):
    assert masked(f"{word} nr 123/4", {"PARCEL"}) == f"{word} nr <DZIALKA_1>"
    assert masked(f"{word} 123/4", {"PARCEL"}) == f"{word} <DZIALKA_1>"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # The register after the word for a number.
        ("działka o numerze ewidencyjnym 123/4", "działka o numerze ewidencyjnym <DZIALKA_1>"),
        (
            "na działce oznaczonej numerem ewidencyjnym 123/4",
            "na działce oznaczonej numerem ewidencyjnym <DZIALKA_1>",
        ),
        (
            "działki o numerach ewidencyjnych 12/3 i 12/4",
            "działki o numerach ewidencyjnych <DZIALKA_1> i <DZIALKA_2>",
        ),
        ("działka nr ew. 123/4", "działka nr ew. <DZIALKA_1>"),
        ("działka nr ewid. 123/4", "działka nr ewid. <DZIALKA_1>"),
        ("działka o nr. ewid.: 123/4", "działka o nr. ewid.: <DZIALKA_1>"),
        ("działka o numerze geodezyjnym 123/4", "działka o numerze geodezyjnym <DZIALKA_1>"),
        ("działka nr geod. 123/4", "działka nr geod. <DZIALKA_1>"),
        # The register right after the word "działka".
        ("studnia na działce ew. nr 245", "studnia na działce ew. nr <DZIALKA_1>"),
        ("działka ewid. nr 123/4", "działka ewid. nr <DZIALKA_1>"),
        ("działka ew. 123/4", "działka ew. <DZIALKA_1>"),
        ("działka geodezyjna nr 123/4", "działka geodezyjna nr <DZIALKA_1>"),
        # "Oznaczona", cut short and with the register's full name.
        ("działka ozn. nr 123/4", "działka ozn. nr <DZIALKA_1>"),
        (
            "działka oznaczona w ewidencji gruntów numerem 123/4",
            "działka oznaczona w ewidencji gruntów numerem <DZIALKA_1>",
        ),
        (
            "działka gruntu oznaczona w ewidencji gruntów i budynków numerem 245",
            "działka gruntu oznaczona w ewidencji gruntów i budynków numerem <DZIALKA_1>",
        ),
    ],
)
def test_parcel_number_is_masked_next_to_the_name_of_its_register(text, expected):
    assert masked(text, {"PARCEL"}) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("działka niezabudowana nr 123/4", "działka niezabudowana nr <DZIALKA_1>"),
        ("działka gruntu niezabudowana nr 123/4", "działka gruntu niezabudowana nr <DZIALKA_1>"),
        ("działka sąsiednia nr 123/5", "działka sąsiednia nr <DZIALKA_1>"),
        ("do dzialki sasiedniej 123/5", "do dzialki sasiedniej <DZIALKA_1>"),
        ("działka rekreacyjna nr 123/4", "działka rekreacyjna nr <DZIALKA_1>"),
        ("działka inwestycyjna 123/4", "działka inwestycyjna <DZIALKA_1>"),
        ("działka drogowa nr 245", "działka drogowa nr <DZIALKA_1>"),
        ("działka ogrodowa nr 245", "działka ogrodowa nr <DZIALKA_1>"),
        ("działka gminna nr 245/1", "działka gminna nr <DZIALKA_1>"),
    ],
)
def test_parcel_number_is_masked_after_a_word_describing_the_parcel(text, expected):
    assert masked(text, {"PARCEL"}) == expected


@pytest.mark.parametrize(
    "kind",
    [
        *("gruntu", "gruntowa", "budowlana", "rolna", "leśna", "lesna"),
        *("zabudowana", "niezabudowana", "uzbrojona", "nieuzbrojona"),
        *("drogowa", "inwestycyjna", "usługowa", "uslugowa", "przemysłowa", "przemyslowa"),
        *("rekreacyjna", "letniskowa", "siedliskowa", "ogrodowa", "gminna", "wydzielona"),
        *("sąsiednia", "sasiednia", "przyległa", "przylegla"),
        *("ewidencyjna", "geodezyjna", "ew.", "ewid.", "geod."),
    ],
)
def test_parcel_number_is_masked_after_each_word_describing_a_parcel(kind):
    assert masked(f"działka {kind} nr 123/4", {"PARCEL"}) == f"działka {kind} nr <DZIALKA_1>"
    assert masked(f"działka {kind} 123/4", {"PARCEL"}) == f"działka {kind} <DZIALKA_1>"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # No word for a number: each one needs its slash.
        (
            "Inwestycja na działkach 12/3, 12/4 i 15/1.",
            "Inwestycja na działkach <DZIALKA_1>, <DZIALKA_2> i <DZIALKA_3>.",
        ),
        ("działki 12/3 oraz 12/4", "działki <DZIALKA_1> oraz <DZIALKA_2>"),
        ("udziały w działkach 12/3 i 12/4", "udziały w działkach <DZIALKA_1> i <DZIALKA_2>"),
        ("działki 12/3 i 150", "działki <DZIALKA_1> i 150"),
        # The word for a number said again.
        (
            "działki nr 12/3, nr 12/4 i nr 15/1",
            "działki nr <DZIALKA_1>, nr <DZIALKA_2> i nr <DZIALKA_3>",
        ),
        ("działek nr 12/3 i nr 12/4", "działek nr <DZIALKA_1> i nr <DZIALKA_2>"),
        # In capitals.
        ("SPRZEDAŻ DZIAŁEK NR 12/3 I 12/4", "SPRZEDAŻ DZIAŁEK NR <DZIALKA_1> I <DZIALKA_2>"),
        ("DZIAŁKI NR 12/3 ORAZ 12/4", "DZIAŁKI NR <DZIALKA_1> ORAZ <DZIALKA_2>"),
        # Without a slash, after the word for a number.
        (
            "Działki nr 101, 102 i 103 położone w obrębie 0005.",
            "Działki nr <DZIALKA_1>, <DZIALKA_2> i <DZIALKA_3> położone w obrębie 0005.",
        ),
        ("dz. nr 101, 102, 103", "dz. nr <DZIALKA_1>, <DZIALKA_2>, <DZIALKA_3>"),
        # Joined by "a".
        (
            "Granica między działkami 245/3 a 245/4 biegnie wzdłuż rowu.",
            "Granica między działkami <DZIALKA_1> a <DZIALKA_2> biegnie wzdłuż rowu.",
        ),
        ("między działkami nr 245 a 246", "między działkami nr <DZIALKA_1> a <DZIALKA_2>"),
    ],
)
def test_every_parcel_of_a_list_is_masked(text, expected):
    assert masked(text, {"PARCEL"}) == expected


def test_a_parcel_after_a_comma_and_a_new_clause_is_not_of_the_list():
    """Without the word for a number each one needs its slash, and ", a" opens a new clause."""
    text = "Działki 245/3 i 245/4 kupiono w 2019 r., a 246 w 2021 r."
    assert masked(text, {"PARCEL"}) == (
        "Działki <DZIALKA_1> i <DZIALKA_2> kupiono w 2019 r., a 246 w 2021 r."
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("dz nr 123/4", "dz nr <DZIALKA_1>"),  # the dot left out
        ("dz. ewid. nr 123/4", "dz. ewid. nr <DZIALKA_1>"),
        ("dz. nr ew. 123/4", "dz. nr ew. <DZIALKA_1>"),
        ("dz. nr ewid. 123/4", "dz. nr ewid. <DZIALKA_1>"),
        ("dz. o nr ew. 123/4", "dz. o nr ew. <DZIALKA_1>"),
        ("dz. ewid. 123/4", "dz. ewid. <DZIALKA_1>"),
        ("dz. geod. 123/4", "dz. geod. <DZIALKA_1>"),
        ("dz. nr: 123/4", "dz. nr: <DZIALKA_1>"),
        ("DZ. NR 123/4", "DZ. NR <DZIALKA_1>"),
        # The reversed order.
        ("Nr ewid. działki: 123/4", "Nr ewid. działki: <DZIALKA_1>"),
        ("nr ew. działki 245", "nr ew. działki <DZIALKA_1>"),
        ("numer ewidencyjny działki: 245", "numer ewidencyjny działki: <DZIALKA_1>"),
        ("numer geodezyjny działki 245", "numer geodezyjny działki <DZIALKA_1>"),
        (
            "Numery ewidencyjne działek: 12/3, 12/4",
            "Numery ewidencyjne działek: <DZIALKA_1>, <DZIALKA_2>",
        ),
        ("numer działki gruntu 245", "numer działki gruntu <DZIALKA_1>"),
    ],
)
def test_parcel_number_is_masked_after_the_abbreviation_and_in_the_reversed_order(text, expected):
    assert masked(text, {"PARCEL"}) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Działka: 123/4, obręb 0001", "Działka: <DZIALKA_1>, obręb 0001"),
        ("Działki: 12/3, 12/4", "Działki: <DZIALKA_1>, <DZIALKA_2>"),
        ("Działka: nr 123/4, obręb 0001", "Działka: nr <DZIALKA_1>, obręb 0001"),
        ("działka (nr 123/4) przy lesie", "działka (nr <DZIALKA_1>) przy lesie"),
    ],
)
def test_parcel_number_is_masked_after_a_colon_and_in_a_bracket(text, expected):
    assert masked(text, {"PARCEL"}) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # An area and a price.
        (
            "Działka nr 123/4, 1500 m2, cena 250 000 zł.",
            "Działka nr <DZIALKA_1>, 1500 m2, cena 250 000 zł.",
        ),
        ("działka nr 123/4 i 300 m2 ogrodu", "działka nr <DZIALKA_1> i 300 m2 ogrodu"),
        ("dz. nr 123/4, 120 m²", "dz. nr <DZIALKA_1>, 120 m²"),
        ("nr działki 245, 1200 mkw", "nr działki <DZIALKA_1>, 1200 mkw"),
        (
            "działka nr 123/4, 1500 metrów kwadratowych",
            "działka nr <DZIALKA_1>, 1500 metrów kwadratowych",
        ),
        (
            "Działka nr 123/4, 350 000 do negocjacji.",
            "Działka nr <DZIALKA_1>, 350 000 do negocjacji.",
        ),
        ("Działka nr 123/4, 250 tys. zł.", "Działka nr <DZIALKA_1>, 250 tys. zł."),
        ("działka nr 123/4, 100% udziałów", "działka nr <DZIALKA_1>, 100% udziałów"),
        ("działka nr 123/4, 600 700 800", "działka nr <DZIALKA_1>, 600 700 800"),
        # A year and a date.
        (
            "Działka nr 123/4, 2024 r., akt notarialny.",
            "Działka nr <DZIALKA_1>, 2024 r., akt notarialny.",
        ),
        (
            "działki nr 12/3, 15/03/2024 r. podpisano umowę",
            "działki nr <DZIALKA_1>, 15/03/2024 r. podpisano umowę",
        ),
        ("działki 12/3, 15/03/2024 r.", "działki <DZIALKA_1>, 15/03/2024 r."),
        # A share.
        ("działka nr 123/4, 1/2 udziału w drodze", "działka nr <DZIALKA_1>, 1/2 udziału w drodze"),
        ("działka 12/3, 1/2 udziału w drodze", "działka <DZIALKA_1>, 1/2 udziału w drodze"),
        (
            "działki 12/3, 12/4 i 1/2 części drogi",
            "działki <DZIALKA_1>, <DZIALKA_2> i 1/2 części drogi",
        ),
    ],
)
def test_an_area_an_amount_a_date_or_a_share_after_a_parcel_is_not_read_as_one_more(text, expected):
    assert masked(text, {"PARCEL"}) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("działka nr 24/7", "działka nr <DZIALKA_1>"),
        ("działki 12/3 i 24/7", "działki <DZIALKA_1> i <DZIALKA_2>"),
        ("działka nr 1/2", "działka nr <DZIALKA_1>"),
        ("obręb 5, działka 1/2", "obręb 5, działka <DZIALKA_1>"),
        ("udział w działce 123/4", "udział w działce <DZIALKA_1>"),
        ("udział w działce nr 1/2", "udział w działce nr <DZIALKA_1>"),
        ("działka nr 12/3/2024", "działka nr <DZIALKA_1>"),
        # After the word for a number, whatever follows: the next field of a form.
        ("Nr działki 245 Rok budowy 1985", "Nr działki <DZIALKA_1> Rok budowy 1985"),
        ("Działka nr 245 ha 0,5", "Działka nr <DZIALKA_1> ha 0,5"),
        (
            "Działki nr 101, 102 Rok budowy 1985",
            "Działki nr <DZIALKA_1>, <DZIALKA_2> Rok budowy 1985",
        ),
        # With a slash and no part of a whole, before an area too.
        ("Działka 123/4 567 m2", "Działka <DZIALKA_1> 567 m2"),
        ("dz. 123/4 567 m2", "dz. <DZIALKA_1> 567 m2"),
    ],
)
def test_a_parcel_number_that_could_be_read_otherwise_is_still_masked(text, expected):
    """A word for a number, or a slash in a number that is no part of a whole, settles it."""
    assert masked(text, {"PARCEL"}) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Działka 1200 m2 w spokojnej okolicy.",  # its area
        "Art. 123/4 kodeksu, udział 1/2 w nieruchomości.",
        "To nie moja działka, 12/3 zespołu się zgodziło.",  # a field of work, a comma between
        "Dom stoi na działce 1200 m2.",
        "Na działce stoi 5 domów.",
        "Z 20 działek 12 jest zabudowanych, na dzialce 1200 m2 nic.",  # a count
        "Na działce 5 domów, a 12/3 zespołu na urlopie.",
        "Odczyt na podziałce 1/10 mm, wśród podziałek 12/3.",  # a scale, not a parcel
        "Jestem na działce 24/7.",  # round the clock
        "Monitoring działki 24/7, 365 dni w roku.",
        "Dostęp do działki 24/7/365.",
        "Podział działki 50/50 między rodzeństwo.",  # in halves
        "Działka 1/2 ha pod lasem.",  # a part of a hectare
        "Dom na działce 3/4 hektara.",
        "Sprzedam udział w działce 1/2.",  # a share
        "Udział w działce: 1/2",
        "Kupię działkę ew. 1/2 działki.",  # "ewentualnie", and a half of one
        "Dom 150 m2, pow. dz. 800 m2, garaż.",  # the parcel's area after the abbreviation
        "Dom z garażem, pow. dz. 1200 mkw.",
        "Działka przy drodze wojewódzkiej nr 780.",  # the road's number
        "dz 123/4",  # neither the dot nor "nr"
        "Dz. U. 2024 poz. 1256",
        "Dz. U. Nr 16, poz. 93",
    ],
)
def test_parcel_lookalikes_are_not_masked(text):
    assert masked(text, {"PARCEL"}) == text


def test_a_parcel_in_a_listing_is_masked_among_every_type():
    text = "Działka nr 123/4, 1500 m2, cena 250 000 zł, tel. 600 700 800."
    assert masked(text) == "Działka nr <DZIALKA_1>, 1500 m2, cena 250 000 zł, tel. <TELEFON_1>."


def test_a_parcel_after_na_dzialce_is_masked_among_every_type():
    text = "Dom stoi na działce nr 123/4, obok działek nr 12/3 i 12/4, tel. 600 700 800."
    assert masked(text) == (
        "Dom stoi na działce nr <DZIALKA_1>, obok działek nr <DZIALKA_2> i <DZIALKA_3>, "
        "tel. <TELEFON_1>."
    )


def test_a_date_after_a_list_of_parcels_is_not_read_as_one_more():
    text = "działki nr 12/3, 15.03.2024 r. podpisano umowę"
    assert masked(text, {"PARCEL"}) == "działki nr <DZIALKA_1>, 15.03.2024 r. podpisano umowę"


def test_a_short_parcel_number_without_a_slash_stays_readable():
    """A value is masked wherever it appears again: "działka nr 12" would take "12 miesięcy"."""
    text = "działka nr 12, umowa na 12 miesięcy"
    assert masked(text, {"PARCEL"}) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Sygn. akt I C 1234/25", "Sygn. akt <SYGNATURA_1>"),
        ("w sprawie II AKa 12/24 sąd", "w sprawie <SYGNATURA_1> sąd"),
        ("XII GC 456/2024", "<SYGNATURA_1>"),
        ("nakaz I Nc-e 1234/25", "nakaz <SYGNATURA_1>"),
        ("wyrok II SA/Wa 123/23", "wyrok <SYGNATURA_1>"),
        ("komornik, sygn. akt KM 123/24", "komornik, sygn. akt <SYGNATURA_1>"),
        ("TK, sygn. K 12/23", "TK, sygn. <SYGNATURA_1>"),
        ("sygnatura akt: Km 55/24.", "sygnatura akt: <SYGNATURA_1>."),
        ("prokuratura PR 1 Ds. 1234.2024.", "prokuratura <SYGNATURA_1>."),
        ("Repertorium A nr 1234/2024", "Repertorium A nr <SYGNATURA_1>"),
        ("Rep. A 567/2023", "Rep. A <SYGNATURA_1>"),
    ],
)
def test_case_number_is_masked(text, expected):
    assert masked(text, {"CASE_NUMBER"}) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Art. 123/4 kc, udział 1/2, ISO 27001.",
        "Rata 1/12 rocznie, III kwartał 2024.",
        "Termin 12/03/2024 i 3 Ds 5.",
        "Rozporządzenie (UE) 2016/679.",
    ],
)
def test_case_number_lookalikes_are_not_masked(text):
    assert masked(text, {"CASE_NUMBER"}) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # A bailiff's register tells its case without "sygn.".
        ("egzekucję w sprawie Km 1532/23", "egzekucję w sprawie <SYGNATURA_1>"),
        ("sprawa egzekucyjna Km 1532/23", "sprawa egzekucyjna <SYGNATURA_1>"),
        ("w sprawie KM 1532/23 zajęto konto", "w sprawie <SYGNATURA_1> zajęto konto"),
        ("Dot.: Km 1532/2023", "Dot.: <SYGNATURA_1>"),
        ("pismo komornika (Km. 1532/23)", "pismo komornika (<SYGNATURA_1>)"),
        # A letter's date on the line above: a line's end is no number's.
        ("Kartuzy, 12.03.2024\nKm 1532/23", "Kartuzy, 12.03.2024\n<SYGNATURA_1>"),
        ("alimenty: Kmp 12/20 i KmP 7/21", "alimenty: <SYGNATURA_1> i <SYGNATURA_2>"),
        ("GKm 45/21, GKM 46/21", "<SYGNATURA_1>, <SYGNATURA_2>"),
        ("Kms 3/24, Kmn 8/24, Kmo 120/24", "<SYGNATURA_1>, <SYGNATURA_2>, <SYGNATURA_3>"),
        # In lowercase, as a chat writes it, after a word that names a case.
        ("w sprawie km 1532/23", "w sprawie <SYGNATURA_1>"),
        ("sygn. akt: km 1532/23", "sygn. akt: <SYGNATURA_1>"),
        ("egzekucja km 1532/23", "egzekucja <SYGNATURA_1>"),
        ("komornik km 1532/23 zajal konto", "komornik <SYGNATURA_1> zajal konto"),
        ("sprawa egzekucyjna nr kmp 12/20", "sprawa egzekucyjna nr <SYGNATURA_1>"),
        ("postepowanie egzekucyjne gkm 45/21", "postepowanie egzekucyjne <SYGNATURA_1>"),
    ],
)
def test_a_bailiffs_case_number_is_masked_without_its_label(text, expected):
    assert masked(text, {"CASE_NUMBER"}) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Jechał 15 km/h, potem 120 Km/h.",
        "Tabela: Km 5/2, Km 7/3.",  # a one-digit year is no year
        # A car's power and the month it was registered; a distance and an hour.
        "Silnik 150 KM 03/2021, przebieg 120 tys. km.",
        "moc 122\u00a0KM 2019/20",
        "Trasa 15 Km 12/24 h",
        "Moc w KM\n12/24",  # a line apart
        # A kilometre in lowercase with no word that names a case.
        "przebieg km 12/24",
        "sprawozdanie km 12/2024",
        "str. 12/24, poz. 3/24, k. 15/23",  # pages and items
        "Termin 12/2024, PKm 12/24, Kmicic 12/24.",
    ],
)
def test_bailiff_case_number_lookalikes_are_not_masked(text):
    assert masked(text, {"CASE_NUMBER"}) == text


def test_a_bailiffs_case_number_is_masked_among_every_type():
    text = "Komornik prowadzi egzekucję w sprawie Km 1532/23 od 12.03.2024 r., tel. 600 700 800."
    assert masked(text) == (
        "Komornik prowadzi egzekucję w sprawie <SYGNATURA_1> od <DATA_1> r., tel. <TELEFON_1>."
    )


def test_a_case_number_keeps_one_token_wherever_it_appears():
    text = "W sprawie I C 1234/25 wydano wyrok. Sygn. akt I C 1234/25."
    assert masked(text) == "W sprawie <SYGNATURA_1> wydano wyrok. Sygn. akt <SYGNATURA_1>."


def test_land_register_parcel_and_case_number_are_masked_by_default():
    from polanon import DEFAULT_ENABLED

    assert {"LAND_REGISTER", "PARCEL", "CASE_NUMBER"} <= DEFAULT_ENABLED
    text = "KW WA1M/00012345/1, działka nr 123/4, sygn. akt I C 1234/25."
    result = Anonymizer([RegexGuard()]).anonymize_sync(text)
    assert result.anonymized == "KW <KW_1>, działka nr <DZIALKA_1>, sygn. akt <SYGNATURA_1>."


# ---------- coordinates, KSeF numbers and case references ----------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Pozycja GPS 50.0413, 21.9990.", "Pozycja GPS <GPS_1>."),
        ("Jestem tutaj: 50.0413,21.9990", "Jestem tutaj: <GPS_1>"),
        ("Punkt 50.0413N 21.9990E przy drodze.", "Punkt <GPS_1> przy drodze."),
        ("50.0413° N, 21.9990° E", "<GPS_1>"),
        ("N 50.0413, E 21.9990", "<GPS_1>"),
        ("21.9990E 50.0413N", "<GPS_1>"),  # the letters say which is which
        ("Opera, -33.8568, 151.2153.", "Opera, <GPS_1>."),
        ("wpis z koordynatą (50.061, 19.938)", "wpis z koordynatą (<GPS_1>)"),
        ("geo:50.0413,21.9990", "geo:<GPS_1>"),
        ("50.0413, 21.9990, 220 m n.p.m.", "<GPS_1>, 220 m n.p.m."),
        # After a label a Polish decimal comma, and a space alone between the numbers.
        ("Współrzędne: 50,0413 21,9990", "Współrzędne: <GPS_1>"),
        (
            "współrzędne geograficzne (WGS84): 50,0413; 21,9990",
            "współrzędne geograficzne (WGS84): <GPS_1>",
        ),
        ("lat/lng: 50,0413, 21,9990", "lat/lng: <GPS_1>"),
        ("lokalizacja 50.0413 21.9990", "lokalizacja <GPS_1>"),
        ("GPS: N 50,0413 E 21,9990", "GPS: <GPS_1>"),
        ("GPS -33,8568 151,2153", "GPS <GPS_1>"),  # the minus is the hemisphere's
        # Degrees, minutes and seconds, or degrees and decimal minutes.
        ("Punkt 50°02'28.7\"N 21°59'56.4\"E na mapie.", "Punkt <GPS_1> na mapie."),
        ("N 50°02.478' E 021°59.940'", "<GPS_1>"),
        ("50° 02\u2032 28\u2033 N, 21° 59\u2032 56\u2033 E", "<GPS_1>"),  # primes
    ],
)
def test_coordinates_are_masked(text, expected):
    assert masked(text, {"COORDINATES"}) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "https://www.google.com/maps?q=50.0413,21.9990",
            "https://www.google.com/maps?q=<GPS_1>",
        ),
        (
            "https://www.google.com/maps/@50.0413,21.9990,17z",
            "https://www.google.com/maps/@<GPS_1>,17z",
        ),
        (
            "https://www.google.com/maps/search/?api=1&query=50.0413%2C21.9990",
            "https://www.google.com/maps/search/?api=1&query=<GPS_1>",
        ),
        # A key between the two numbers stays readable: each number is a value of its own.
        (
            "maps/place/Rynek/@50.0413,21.9990,17z/data=!3m1!4b1!8m2!3d50.0414!4d21.9991",
            "maps/place/Rynek/@<GPS_1>,17z/data=!3m1!4b1!8m2!3d<GPS_2>!4d<GPS_3>",
        ),
        (
            "openstreetmap.org/?mlat=50.0413&mlon=21.9990#map=17/50.0413/21.9990",
            "openstreetmap.org/?mlat=<GPS_1>&mlon=<GPS_2>#map=17/<GPS_3>",
        ),
    ],
)
def test_coordinates_in_a_map_link_are_masked(text, expected):
    assert masked(text, {"COORDINATES"}) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Trasa: 50.0413, 21.9990; 50.0500, 22.0100; 50.0600, 22.0200",
            "Trasa: <GPS_1>; <GPS_2>; <GPS_3>",
        ),
        ("Punkty 50.0413N 21.9990E, 50.0414N 21.9991E", "Punkty <GPS_1>, <GPS_2>"),
        ("id,lat,lon\n1,50.0413,21.9990\n2,50.0500,22.0100", "id,lat,lon\n1,<GPS_1>\n2,<GPS_2>"),
    ],
)
def test_each_point_of_a_list_of_points_is_masked(text, expected):
    """A list of numbers is no point, but points joined otherwise than their numbers are."""
    assert masked(text, {"COORDINATES"}) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            '{"latitude": 50.0413, "longitude": 21.9990, "radius": 100}',
            '{"latitude": <GPS_1>, "longitude": <GPS_2>, "radius": 100}',
        ),
        ('{"lng": 21.9990, "lat": 50.0413}', '{"lng": <GPS_1>, "lat": <GPS_2>}'),
        ("lat=50.0413&lon=21.9990", "lat=<GPS_1>&lon=<GPS_2>"),
        (
            "szerokość geograficzna 50,0413, długość geograficzna 21,9990",
            "szerokość geograficzna <GPS_1>, długość geograficzna <GPS_2>",
        ),
    ],
)
def test_a_latitude_and_a_longitude_under_keys_of_their_own_are_masked_apart(text, expected):
    assert masked(text, {"COORDINATES"}) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Raty 1.200, 3.400 zł.",  # thousands grouped by a dot
        "Ceny: 1.200, 3.400 i 5.600 zł",
        "PLN 1.200, 3.400",
        "Kwota 1.234,56 zł, kurs 4,2915 zł",
        "Wersje 1.2.3, 4.5.6 i 10.0.1, wydanie 2024.1015.0001.",
        "Wynik 2:1, 3:0, w sumie 1.5 pkt",
        "Adresy 10.0.0.1, 10.0.0.2 i 192.168.1.1.",
        "Terminy 15.03.2024, 16.03.2024.",
        "Pozycja 50.04, 21.99",  # two decimals: a kilometre, no closer than the town
        "50°02'N 21°59'E",  # degrees and minutes alone, two kilometres
        "Punkt 121.4737, 31.2304",  # no latitude is over 90 degrees
        "50.0413N 21.9990N",  # two latitudes
        "50,0413 21,9990",  # a decimal comma without a label: two amounts as well
        "50.0413 21.9990",  # a space alone, without a label, a letter or a degree sign
        "Pomiary 0.1234, 0.5678, 0.9012 i 0.3456.",  # a row of measurements
        "0.1234,0.5678,0.9012,0.3456",
        "precision 0.912, recall 0.874",
        "W pokoju jest 21,5°C, a na zewnątrz 17°C.",
        "szerokość 1,500 m, długość 2,500 m",  # a width and a length
        "Ma 67 lat: 50.0413 to jej numer.",  # "lat" is the Polish for "years"
        "telefon +48.414 204.7337 albo +19.99017.9064",
    ],
)
def test_coordinate_lookalikes_are_not_masked(text):
    assert masked(text, {"COORDINATES"}) == text


@pytest.mark.parametrize(
    ("value", "ok"),
    [
        ("5260000005-20250626-0A1B2C3D4E5F-F9", True),
        ("1111111111-20260215-00A3F19C0B7E-26", True),
        ("5260000005-20250626-0a1b2c3d4e5f-f9", True),  # lowercase
        ("5260000005-20250626-0A1B2C3D4E5F-F8", False),  # a wrong checksum
        ("5260000005-20250627-0A1B2C3D4E5F-F9", False),  # a digit changed
        ("5260000005-20250626-0A1B2C3D4E5G-F9", False),  # not hexadecimal
        ("5260000005-20250626-0A1B2C3D4E5F", False),  # no checksum
    ],
)
def test_ksef_checksum(value, ok):
    assert is_valid_ksef(value) is ok


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Faktura KSeF 5260000005-20250626-0A1B2C3D4E5F-F9 z dnia",
            "Faktura KSeF <KSEF_1> z dnia",
        ),
        ("Numer 1111111111-20260215-00A3F19C0B7E-26 w KSeF.", "Numer <KSEF_1> w KSeF."),
        # After its label the shape is enough: a number copied with a typo still names the invoice.
        (
            "numer KSeF: 5260000005-20250626-0A1B2C3D4E5F-00",
            "numer KSeF: <KSEF_1>",
        ),
        ("nr ksef 5260000005-20250626-0a1b2c3d4e5f-f9", "nr ksef <KSEF_1>"),
        ("UPO_5260000005-20250626-0A1B2C3D4E5F-F9.xml", "UPO_<KSEF_1>.xml"),  # a file's name
    ],
)
def test_ksef_number_is_masked(text, expected):
    assert masked(text, {"KSEF"}) == expected


def test_a_ksef_number_is_masked_whole_rather_than_its_seller_s_nip():
    text = "NIP 5260000005, faktura KSeF 5260000005-20250626-0A1B2C3D4E5F-F9."
    assert masked(text) == "NIP <NIP_1>, faktura KSeF <KSEF_1>."


@pytest.mark.parametrize(
    "text",
    [
        "Numer 5260000005-20250626-0A1B2C3D4E5F-00 bez etykiety i z błędną sumą.",
        "NIP 5260000005, data 20250626.",
        "Zamówienie 5260000005-20250626 w KSeF.",
        "Plik 5260000005-20251326-0A1B2C3D4E5F-F9 z miesiącem 13.",
        "Numer 15260000005-20250626-0A1B2C3D4E5F-F9 ma jedenaście cyfr na początku.",
    ],
)
def test_ksef_lookalikes_are_not_masked(text):
    assert masked(text, {"KSEF"}) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Znak sprawy GK.6730.123.2024.AB", "Znak sprawy <ZNAK_SPRAWY_1>"),
        ("Znak sprawy: OR.0012.3.2024", "Znak sprawy: <ZNAK_SPRAWY_1>"),
        ("W sprawie ZP.271.1.2024 wpłynęły oferty.", "W sprawie <ZNAK_SPRAWY_1> wpłynęły oferty."),
        ("Decyzja WK-II.5410.127.2024 z dnia", "Decyzja <ZNAK_SPRAWY_1> z dnia"),
        ("Sprawa GKiN.6840.1.2024.JK.", "Sprawa <ZNAK_SPRAWY_1>."),
        ("Pismo 1471-SPV.4011.1.2024 urzędu.", "Pismo <ZNAK_SPRAWY_1> urzędu."),
        ("Pismo 0111-KDIB1-3.4010.123.2024.1.AB.", "Pismo <ZNAK_SPRAWY_1>."),
        ("WSO.ZP.271.1.2024", "<ZNAK_SPRAWY_1>"),
        ("Decyzja_GK.6730.123.2024.pdf", "Decyzja_<ZNAK_SPRAWY_1>.pdf"),  # a file's name
        (
            "W odpowiedzi na pismo o znaku RG.6220.5.2024.MKo informuję",
            "W odpowiedzi na pismo o znaku <ZNAK_SPRAWY_1> informuję",
        ),
        # After its label in lowercase, without the department or with the year in two digits.
        ("nasz znak: gk.6730.123.2024.ab", "nasz znak: <ZNAK_SPRAWY_1>"),
        ("Wasz znak: 6730.123.24", "Wasz znak: <ZNAK_SPRAWY_1>"),
    ],
)
def test_case_reference_is_masked(text, expected):
    assert masked(text, {"CASE_REFERENCE"}) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Dz.U.2024.1234 oraz Dz.U.2023.1234.5",
        "IBAN PL61.1090.1014.0000.0712.1981.2874",
        "Terminy 15.03.2024, 1.2.2024 i znak: 1.2.2024.",
        "Adres 192.168.1.1, wersja v1.2345.12.2024, ISO 9001:2015.",
        "Prokuratura PR 1 Ds. 1234.2024.",
        "NIP 5260000005, kwota 1.234,56 zł.",
        "Sprawa gk.6730.123.2024 bez etykiety.",  # in lowercase only after its label
    ],
)
def test_case_reference_lookalikes_are_not_masked(text):
    assert masked(text, {"CASE_REFERENCE"}) == text


def test_a_case_reference_keeps_one_token_wherever_it_appears():
    text = "Znak sprawy: GK.6730.123.2024.AB. W sprawie GK.6730.123.2024.AB wydano decyzję."
    assert masked(text) == (
        "Znak sprawy: <ZNAK_SPRAWY_1>. W sprawie <ZNAK_SPRAWY_1> wydano decyzję."
    )


def test_coordinates_ksef_numbers_and_case_references_are_masked_by_default():
    from polanon import DEFAULT_ENABLED

    assert {"COORDINATES", "KSEF", "CASE_REFERENCE"} <= DEFAULT_ENABLED
    text = (
        "Pozycja GPS 50.0413, 21.9990, faktura KSeF 5260000005-20250626-0A1B2C3D4E5F-F9, "
        "znak sprawy GK.6730.123.2024.AB."
    )
    result = Anonymizer([RegexGuard()]).anonymize_sync(text)
    assert result.anonymized == (
        "Pozycja GPS <GPS_1>, faktura KSeF <KSEF_1>, znak sprawy <ZNAK_SPRAWY_1>."
    )


@pytest.mark.parametrize(
    "text",
    [
        "gps(geograficzn1" * 22,  # each repeat doubled the time: 5 s for these 352 characters
        "gps(geograficzn1" * 5_000,
        "gps geograficzngps" * 5_000,
        "gps " * 20_000,
        "gps" + " " * 5_000 + "x",
    ],
)
def test_the_label_of_coordinates_is_read_in_linear_time(text):
    started = time.perf_counter()
    RegexGuard().detect(text, {"COORDINATES"})
    assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize(
    "label",
    [
        "GPS: ",
        "współrzędne geograficzne GPS (WGS84): ",
        "współrzędne geograficzne",
        "lokalizacja (geogr.) - ",
        "GPS = [ ",
        "współrzędne\n(",
    ],
)
def test_coordinates_are_found_after_every_form_of_their_label(label):
    text = label + "50,0413 21,9990"
    spans = RegexGuard().detect(text, {"COORDINATES"})
    assert [text[span.start : span.end] for span in spans] == ["50,0413 21,9990"]


@pytest.mark.parametrize(
    "text",
    [
        *(
            label + " " * 16_000 + end
            for label in (
                "Contact",
                "adres",
                'birth_date"',
                "Moms",
                "MVA/ IVA",
                "nasz znak",
                "St Nr.",
            )
            for end in ("", "brak")
        ),
        *(
            label + " " * 16_000
            for label in ("Bankgiro nr.", "Plusgiro nr", "Cell", "Company No", "A/C.", "Sort Code")
        ),
        *(label + " " * 16_000 for label in ("ABA", "code postal", "Długa 5")),
        *(
            label + gap * 16_000
            for gap in " \n"
            for label in (
                "nr akt",
                "sprawa egzekucyjna nr",
                "driver's licence",
                "VIN",
                "dz. ewid. nr",
                "PIN",
                "rep. A",
                "KSeF",
                "księga wieczysta KW numer",
            )
        ),
        "Dr " * 5_000,
        "KW\n" * 5_000,
        "\\" * 16_000,
        "".join(f"Adres{' ' * 160}brak\nContact{' ' * 160}brak\n" for _ in range(200)),
    ],
)
def test_a_label_before_a_long_run_of_spaces_is_read_in_linear_time(text):
    """`\\s*[:-]?\\s*` shared a run of spaces out between its two halves in every way: "Contact" and
    4 KB of spaces took 4 s, and a table padded with spaces, as a PDF gives it, seconds."""
    started = time.perf_counter()
    Anonymizer(default_guards(with_ner=False)).anonymize_sync(text)
    assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize(
    ("text", "phones"),
    [
        ("Budżet wynosi 123 456 789 zł, tel. 601 234 567.", ["601 234 567"]),
        ("Kwota: 123456789 EUR; Jan 601234567 PLN 1500", ["601234567"]),
        ("Populacja: 123 456 789 osób, 601 234 567 osoba kontaktowa", ["601 234 567"]),
        ("Obrót 123 456 789 PLN, tel.: 601 234 567 zł 50", ["601 234 567"]),
        (
            "Dług 123 456 789 €, 601-234-567 zł, +48 602 234 567 zł",
            ["601-234-567", "+48 602 234 567"],
        ),
        ("Kapitał 123 456 789 złotych, 601 234 567 złożył wniosek", ["601 234 567"]),
    ],
)
def test_an_amount_or_a_count_is_no_phone_and_a_phone_beside_it_still_is(text, phones):
    """Any nine digits were a phone, so a report lost its amounts to <TELEFON_1>."""
    spans = RegexGuard().detect(text, {"PHONE"})
    assert [text[s.start : s.end] for s in spans] == phones


@pytest.mark.parametrize(
    "text",
    [
        "Imię\tTelefon\tWaluta\nJan\t601234567\tPLN\nEwa\t602234567\tEUR",
        "telefon kontaktowy 601 234 567 zł",
        "Tel. do Jana: 601 234 567 osób",
        "Kontakt: Jan Nowak, 601 234 567 zł",
        "Zadzwoń pod 601 234 567 euro",
        "Jan,601234567,50 zł",
    ],
)
def test_a_phone_in_the_column_before_a_currency_or_after_a_label_is_no_amount(text):
    """The rule for amounts let these out in clear, which the code before it had not."""
    found = {text[s.start : s.end] for s in RegexGuard().detect(text, {"PHONE"})}
    assert found == set(re.findall(r"60[12] ?234 ?567", text))


def test_eight_digits_are_a_date_only_after_a_birth_label():
    text = "Data urodzenia: 19850312, partia 19850312"
    spans = RegexGuard().detect(text, {"BIRTH_DATE", "DATE"})
    assert [(s.start, s.entity_type) for s in spans] == [(16, "BIRTH_DATE")]


# --- birth dates under a heading ---


def _birth_dates(text):
    spans = RegexGuard().detect(text, {"BIRTH_DATE"})
    return [text[span.start : span.end] for span in sorted(spans)]


@pytest.mark.parametrize(
    "heading",
    [
        "Data urodzenia",
        "DATA URODZENIA (rrrr-mm-dd)",
        "Data ur.",
        "Urodzony",
        "date_of_birth",
        "DOB",
    ],
)
def test_dates_under_a_heading_of_birth_dates_are_found(heading):
    text = (
        f"Klient\t{heading}\tData umowy\r\n"
        "A\t1985-03-12\t2024-01-02\r\n"
        "B\t12.03.86\t2024-01-03\r\n"
        "Razem\r\n"
        "C\tbrak\t2024-01-04\r\n"
        "\t1987-03-12 00:00:00\t2024-01-05\r\n"
        "D\t1988/03/12\r\n"
    )
    assert _birth_dates(text) == ["1985-03-12", "12.03.86", "1987-03-12", "1988/03/12"]


@pytest.mark.parametrize(
    "text",
    [
        "Data urodzenia\tMiasto\n\nKlient\tMiasto\n1985-03-12\tRadom",
        "Klient\tData urodzenia\nFaktura\tData wystawienia\n1/24\t2024-05-06",
        "Klient\tData umowy\nA\t2024-05-06",
        "Data urodzenia\n1985\n",
    ],
)
def test_only_the_dates_under_the_heading_are_birth_dates(text):
    assert _birth_dates(f"Data urodzenia\tKlient\n1979-11-05\tA\n\n{text}") == ["1979-11-05"]


def test_a_long_table_is_read_in_linear_time():
    import time

    def took(rows):
        text = "Klient\tData urodzenia\n" + "A\t1985-03-12\n" * rows
        began = time.perf_counter()
        assert len(_birth_dates(text)) == rows
        return time.perf_counter() - began

    assert min(took(8000) for _ in range(3)) < 10 * min(took(2000) for _ in range(3))


@pytest.mark.parametrize(
    ("text", "towns"),
    [
        ("Miasto Radom", ["Radom"]),
        ("MIASTO RADOM\n", ["RADOM"]),
        ("Miejscowość Kędzierzyn-Koźle\r\nKraj Polska", ["Kędzierzyn-Koźle"]),
        ("Miejsce urodzenia Łódź", ["Łódź"]),
        ("Imię Szczepan\nMiasto Karlino\nTelefon 601 234 567", ["Karlino"]),
        ("Ulica Lipowa 5, Miasto Nowy Sącz, Kod pocztowy 33-300", ["Nowy Sącz"]),
        ("Miasto Karlino; Nr domu 5", ["Karlino"]),
    ],
)
def test_a158_a_town_in_a_field_without_its_colon_is_masked(text, towns):
    assert _found(text, "LOCATION") == towns


@pytest.mark.parametrize(
    "text",
    [
        "Miasto Radom ogłosiło przetarg na remont ulic.",
        "Wczoraj miasto Radom, jak co roku, ogłosiło przetarg.",
        "Zamawiający: Miasto Radom",
        "Zamawiający\nMiasto Radom\nul. Lipowa 5",
        "Miasto Radom\nNIP 1234563218",
        "Miasto Radom, reprezentowane przez Prezydenta Miasta",
        "Partnerzy: Gmina Karlino, Miasto Radom, Powiat Lipski",
        "Miasto Kobiet",
        "Zobacz wystawę, Miasto Radom",
        "Miasto Radom, wczoraj wieczorem",
        "Miasto Kobiet\nFilm trwa dwie godziny.",
        "City Hall\nPhone 601 234 567",
    ],
)
def test_a158_an_office_a_title_and_a_sentence_are_no_field(text):
    assert _found(text, "LOCATION") == []
