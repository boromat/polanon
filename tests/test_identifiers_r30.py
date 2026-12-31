"""R30: numbers their label tells, firms beside a NIP, seats and foreign addresses.

Every rule stands beside the text it must leave alone. All the data is invented: the NIPs have a
prefix no tax office has, the American number is one of those kept for advertisements.
"""

import time

import pytest

from polanon import Anonymizer, default_guards
from polanon.guards import international
from polanon.guards._first_look import distinct_words, lowered, may_hold
from polanon.guards._foreign_addresses import foreign_addresses
from polanon.guards._labelled_numbers import labelled_numbers
from polanon.guards.company_pl import CompanyGuard
from polanon.guards.recognizers_pl import RegexGuard
from polanon.policy import ENTITY_TYPES

ALL = set(ENTITY_TYPES)
RULES_ONLY = Anonymizer(default_guards(with_ner=False))


def masked(text: str) -> str:
    result = RULES_ONLY.anonymize_sync(text)
    assert RULES_ONLY.restore(result.anonymized, result.mapping) == text
    return result.anonymized


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Umowa nr 45/2024/KR z dnia 3 maja", "Umowa nr <NR_UMOWY_1> z dnia 3 maja"),
        ("UMOWA NAJMU LOKALU NR NL/2025/0417", "UMOWA NAJMU LOKALU NR <NR_UMOWY_1>"),
        ("umowę o numerze 5520-1187-23.", "umowę o numerze <NR_UMOWY_1>."),
        ("umowy kredytu hipotecznego nr KH/88/2023", "umowy kredytu hipotecznego nr <NR_UMOWY_1>"),
        ("Numer umowy: 1234567890", "Numer umowy: <NR_UMOWY_1>"),
        ("Nr umowy w systemie: AB-12345", "Nr umowy w systemie: <NR_UMOWY_1>"),
        ("aneks do umowy nr 4471 2290 1183", "aneks do umowy nr <NR_UMOWY_1>"),
        ("Polisa OC nr 884201736", "Polisa OC nr <NR_UMOWY_1>"),  # not a phone
        ("Policy number: HX-4471-9920", "Policy number: <NR_UMOWY_1>"),
        ("Vertragsnummer: 77-4412-9", "Vertragsnummer: <NR_UMOWY_1>"),
    ],
)
def test_a_contracts_number_is_masked_after_its_label(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Wzór umowy nr 3 i załącznik nr 2 do umowy",
        "Umowa dotyczy pokoju nr 1204 i pokoju nr 12045",
        "Numer umowy: 12.03.2025",
        "Umowa nr 2024 r. wygasła",
        "Numer umowy składa się z 10 cyfr",
        "Nr polisy znajdziesz na stronie 2025 archiwum, 12345 osób",
        "umowa na 12000 sztuk, polisa na 100000 zł",
        "Faktura nr FV/2025/01/123, zamówienie nr 2025/778",
        "contract number 12.50 and the policy number of 2024",
        "Contract no later than 2025-12-31",
    ],
)
def test_other_numbers_near_a_contract_stay(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Numer klienta: 90045512", "Numer klienta: <NR_KLIENTA_1>"),
        ("Klient nr 90045512", "Klient nr <NR_KLIENTA_1>"),
        (
            "nr klienta 2270803624",
            "nr klienta <NR_KLIENTA_1>",
        ),  # a PESEL's shape
        ("nr albumu 441720", "nr albumu <NR_KLIENTA_1>"),
        ("Numer szkody: PL2025031744", "Numer szkody: <NR_KLIENTA_1>"),
        ("numer PPE: 590322499900001234", "numer PPE: <NR_KLIENTA_1>"),
        ("Nr kartoteki pacjenta 66310", "Nr kartoteki pacjenta <NR_KLIENTA_1>"),
        ("Customer ID: 88120034", "Customer ID: <NR_KLIENTA_1>"),
        ("Versicherungsnummer 65 170839 J 003", "Versicherungsnummer <NR_KLIENTA_1>"),
    ],
)
def test_the_number_a_firm_gives_a_person_is_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Klient nr 7 czeka, klientów było 12345",
        "nr klienta 1204",  # four digits alone are too many other things
        "Numer klienta: 8 cyfr z faktury",
        "Customer ID: required field",
        "patient number rose to 12000",
        "member no longer 12345",
    ],
)
def test_counts_of_customers_stay(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Dowód rejestracyjny seria DR/BAX nr 7120045",
            "Dowód rejestracyjny seria <NR_DOKUMENTU_1>",
        ),
        ("nr dowodu rejestracyjnego: BAK1234567", "nr dowodu rejestracyjnego: <NR_DOKUMENTU_1>"),
        ("kartą pobytu nr RT7654321", "kartą pobytu nr <NR_DOKUMENTU_1>"),
        ("legitymacja studencka nr 551734", "legitymacja studencka nr <NR_DOKUMENTU_1>"),
        ("PWZ 7120045", "PWZ <NR_DOKUMENTU_1>"),
        ("Passport No. 912345678", "Passport No. <NR_DOKUMENTU_1>"),
        ("Personalausweis Nr. L01X00T47", "Personalausweis Nr. <NR_DOKUMENTU_1>"),
        ("Prawo jazdy seria i numer 04417/19/2602", "Prawo jazdy seria i numer <PRAWO_JAZDY_1>"),
        ("Führerschein-Nr. B072RRE2I55", "Führerschein-Nr. <PRAWO_JAZDY_1>"),
        ("VIN: WVW ZZZ 1KZ BW 104 217", "VIN: <VIN_1>"),
        ("nr nadwozia wvwzzz1kzbw104217", "nr nadwozia <VIN_1>"),
        ("SSN: 987-65-4321", "SSN: <NR_PODATKOWY_1>"),
        ("National Insurance number QQ123456C", "National Insurance number <NR_PODATKOWY_1>"),
        ("Steuer-ID: 12 345 678 901", "Steuer-ID: <NR_PODATKOWY_1>"),
        ("paszport EH1234567", "paszport <PASZPORT_1>"),  # a Polish one keeps its type
    ],
)
def test_the_number_of_a_document_is_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Legitymacja studencka daje 51% zniżki, legitymacja ZUS nr 12",
        "Prawo wykonywania zawodu od 2019 roku",
        "Karta pobytu ważna 3 lata",
        "VIN: sprawdz dane auta przed 12",
        "Paszport wyrobisz w 30 dni, passport control 12345",
        "SSN format: nine digits",
        "The ZIP file has 62704 bytes",
    ],
)
def test_a_document_without_its_number_stays(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("sygn. 4417-2.Ds.318.2025", "sygn. <SYGNATURA_1>"),
        ("wcześniej 2 Ds 145/24.", "wcześniej <SYGNATURA_1>."),
        ("numer RSD 218/25", "numer <SYGNATURA_1>"),
        ("Nr sprawy w kancelarii: 2025/03/0417", "Nr sprawy w kancelarii: <SYGNATURA_1>"),
        ("Case no. 1:25-cv-01234", "Case no. <SYGNATURA_1>"),
        ("Aktenzeichen: 12 O 345/24", "Aktenzeichen: <SYGNATURA_1>"),
    ],
)
def test_the_number_of_a_case_is_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Wyrok TSUE C-311/18 omawia przekazywanie danych",
        "RSD 1200 to dinary serbskie, a RSD 1200/50 to cena",
        "dział ds. 2024 projektów",
        "In that case 12345 users left",
    ],
)
def test_public_cases_and_money_stay(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "do rejestru przedsiębiorców Krajowego Rejestru Sądowego pod numerem 0000712345",
            "do rejestru przedsiębiorców Krajowego Rejestru Sądowego pod numerem <KRS_1>",
        ),
        ("KRS spółki: 0000 712 345", "KRS spółki: <KRS_1>"),
        ("REGON: 999990011", "REGON: <REGON_1>"),  # a wrong check digit after its label
        ("REGON 99999001199999", "REGON <REGON_1>"),
        ("BDO: 000417220", "BDO: <NR_REJESTROWY_1>"),
        ("spółka z siedzibą w Kielcach", "spółka z siedzibą w <MIEJSCE_1>"),
        ("Siedziba: Kielce", "Siedziba: <MIEJSCE_1>"),
        ("Siedziba: Lipowa 5", "Siedziba: <ADRES_1>"),
        (
            "zawarta 3 marca 2025 r. w Radomiu pomiędzy:",
            "zawarta 3 marca 2025 r. w <MIEJSCE_1> pomiędzy:",
        ),
        ("Nabywca: Zielona Spiżarnia, NIP: 0000234560", "Nabywca: <FIRMA_1>, NIP: <NIP_1>"),
        ("Nabywca:\nGmina Karlino\nNIP 0000123458", "Nabywca:\n<FIRMA_1>\nNIP <NIP_1>"),
        ("od firmy Kwiaty Jaśmin (NIP 0000456786)", "od firmy <FIRMA_1> (NIP <NIP_1>)"),
        ("Hurtownia Pod Lasem, NIP 0000567899", "<FIRMA_1>, NIP <NIP_1>"),
        ("Jan Kowalski, NIP 0000123458", "<OSOBA_1>, NIP <NIP_1>"),
    ],
)
def test_a_companys_registers_seat_and_name_are_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Uwaga, NIP 0000123458", "Uwaga, NIP <NIP_1>"),
        ("FAKTURA VAT\nNIP 0000123458", "FAKTURA VAT\nNIP <NIP_1>"),
        ("Nabywca: jak wyżej, NIP 0000123458", "Nabywca: jak wyżej, NIP <NIP_1>"),
        ("Sprzedawca: imię i nazwisko, NIP: 10 cyfr", "Sprzedawca: imię i nazwisko, NIP: 10 cyfr"),
        ("z siedzibą w Unii Europejskiej", "z siedzibą w Unii Europejskiej"),
        ("z siedzibą w Niemczech", "z siedzibą w Niemczech"),
        ("Siedziba: do uzupełnienia", "Siedziba: do uzupełnienia"),
        ("zadzwoń pod numer 0001234567", "zadzwoń pod numer 0001234567"),
    ],
)
def test_words_beside_a_companys_numbers_stay(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Am Alten Markt 5\n28195 Bremen", "<ADRES_1>\n<KOD_POCZTOWY_1> <MIEJSCE_1>"),
        ("Unter den Linden 77, 10117 Berlin", "<ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>"),
        (
            "Kölner Str. 14-16, 60311 Frankfurt am Main",
            "<ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>",
        ),
        ("Bergstraße 7 b, 01069 Dresden", "<ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>"),
        (
            "Flat 4B, 12 Kingfisher Road\nLeeds\nLS1 4AP",
            "<ADRES_1>\n<MIEJSCE_1>\n<KOD_POCZTOWY_1>",
        ),
        ("12 The Green, Richmond TW9 1PX", "<ADRES_1>, <MIEJSCE_1> <KOD_POCZTOWY_1>"),
        ("Postcode: ls14ap", "Postcode: <KOD_POCZTOWY_1>"),
        (
            "1234 N Maple St Apt 5B, Springfield, IL 62704",
            "<ADRES_1>, <MIEJSCE_1>, <KOD_POCZTOWY_1>",
        ),
        ("500 Oak Plaza, San Marcos, Texas 78666", "<ADRES_1>, <MIEJSCE_1>, <KOD_POCZTOWY_1>"),
        ("ZIP code: 62704-1234", "ZIP code: <KOD_POCZTOWY_1>"),
    ],
)
def test_a_foreign_address_is_masked_from_its_postcode(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Windows 11, 12345 users and Chapter 7, 28195 words",
        "Rozdział 3, 28195 znaków",
        "Im Jahr 2025, 10117 Euro",
        "Springring 5, 12345 Stück",
        "Kod WA 12345 prom",
        "Route Washington 98101",
        "Zamówienie 5, 12345 Sztuk",
    ],
)
def test_numbers_shaped_like_an_address_stay(text):
    assert not list(foreign_addresses(text))


def test_a_plate_with_a_states_letters_makes_no_town():
    assert "MIEJSCE" not in masked("Samochód WA 12345 stoi")
    assert masked("BILLING AB4 1TX") == "BILLING <KOD_POCZTOWY_1>"


def test_a_new_type_can_be_left_out():
    enabled = ALL - {"CONTRACT_NUMBER"}
    assert (
        Anonymizer(default_guards(with_ner=False), enabled=enabled)
        .anonymize_sync("Umowa nr 45/2024/KR")
        .mapping
        == {}
    )


@pytest.mark.parametrize(
    "piece",
    [
        "umowa najmu ",
        "umowa nr A/",
        "nr klienta aa ",
        "VIN A-",
        "prawo jazdy ",
        "Am Markt ",
        "Aa-",
        "12 Aaa ",
        "1 Aa Bb, Dd AB1 2CD ",
        "Nabywca: ",
        "Aaa i ",
        "NIP Aa ",
        "zawarta w Aa ",
        "4471 ",
    ],
)
def test_the_new_rules_are_read_in_linear_time(piece):
    end = " umowa klient jazdy vin 10115 AB1 2CD NIP 0000123458"
    text = piece * (40_000 // len(piece)) + end
    started = time.perf_counter()
    list(labelled_numbers(text, ALL))
    list(foreign_addresses(text))
    CompanyGuard().detect(text, ALL)
    assert time.perf_counter() - started < 2


def test_one_value_two_rules_read_is_one_span():
    spans = RegexGuard().detect("wpisana do KRS pod numerem 0000123456", {"KRS"})
    assert len(spans) == 1


@pytest.mark.parametrize(
    "text",
    [
        "Kansas City, KS 66102",
        "NEW YORK NY 10118",
        "Hauptstraße 5, 10115 Berlin",
        "Kungsgatan 12, 111 22 Stockholm",
        "Rua Augusta 100, 1100-053 Lisboa",
        "z. Hd. Lukas Sommerfeld",
        "c/o Oliver Tansley",
        "Your ref: Oliver Tansley",
        "Vår referens Oliver Tansley",
        "GESCHÄFTSFÜHRERIN: Greta Hollenbeck",
        "Name: Oliver Tansley",
        "Beneficiary: Oliver Tansley",
        "Approved by Oliver Tansley",
        "Ship to: Oliver Tansley",
        "CFO Oliver Tansley",
        "Mit freundlichen Grüßen\nGreta Hollenbeck",
        "MIT BESTEN GRUESSEN\nGreta Hollenbeck",
        "Med vänliga hälsningar\nGreta Hollenbeck",
        "Cordialement,\nGreta Hollenbeck",
        "Many thanks,\nOliver Tansley",
        "Best,\nOliver Tansley",
        "Yours faithfully\nOliver Tansley",
        "Warm regards\nOliver Tansley",
    ],
)
def test_the_quick_look_before_a_rule_never_loses_a_match(text):
    """A rule is skipped where a piece every match of it holds is missing, so the piece must be."""
    found = 0
    for _, pattern, _, _ in international.RULES:
        if pattern.search(text) is None:
            continue
        needed = international._NEEDED.get(pattern)
        found += needed is not None
        with_words = may_hold(needed, text, lowered(text), distinct_words(text))
        assert with_words
        assert may_hold(needed, text, lowered(text)) == with_words
    assert found
