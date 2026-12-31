"""R36: papers of identity in sentences, addresses abroad and the paperwork of companies.

Every rule stands beside the text it must leave alone. All the data is invented: a KRS starting with
0009 and a NIP starting with 000 belong to nobody.
"""

import time

import pytest

from polanon import Anonymizer, default_guards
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
        ("nowy paszport ma już numer ZW 7100362", "nowy paszport ma już numer <PASZPORT_1>"),
        ("paszportem zagranicznym nr GB552018", "paszportem zagranicznym nr <NR_DOKUMENTU_1>"),
        ("Paszport obywatela Niemiec: C4XK71P0R", "Paszport obywatela Niemiec: <NR_DOKUMENTU_1>"),
        ("Numer dokumentu podróży: K0417725", "Numer dokumentu podróży: <NR_DOKUMENTU_1>"),
        (
            "The passport of the applicant, no. 918273645.",
            "The passport of the applicant, no. <NR_DOKUMENTU_1>.",
        ),
        ("Paszport zagraniczny nr A123456", "Paszport zagraniczny nr <NR_DOKUMENTU_1>"),
        ("Reisepass: C1TK8203Z", "Reisepass: <NR_DOKUMENTU_1>"),
        ("Passeport n° 12AB34567", "Passeport n° <NR_DOKUMENTU_1>"),
    ],
)
def test_a_passport_is_masked_wherever_its_number_stands_in_the_sentence(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Mój dowód to dbf 620418", "Mój dowód to <DOWOD_1>"),
        (
            "Dowód osobisty wydany przez wójta, nr CEF 330918",
            "Dowód osobisty wydany przez wójta, nr <DOWOD_1>",
        ),
        (
            "Dowód osobisty cudzoziemca nr L7X2M40T9",
            "Dowód osobisty cudzoziemca nr <NR_DOKUMENTU_1>",
        ),
        ("Karta stałego pobytu nr PA 5519023", "Karta stałego pobytu nr <NR_DOKUMENTU_1>"),
        ("National ID card number: 7712-X-4410", "National ID card number: <NR_DOKUMENTU_1>"),
        ("Identity document no. 55190-KT-3", "Identity document no. <NR_DOKUMENTU_1>"),
    ],
)
def test_the_number_of_an_identity_document_is_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("prawko mam nr 03318/20/1465", "prawko mam nr <PRAWO_JAZDY_1>"),
        ("Blankiet prawa jazdy: AB1204417", "Blankiet prawa jazdy: <PRAWO_JAZDY_1>"),
        ("Driving license number: TANSL 604187 OL9AB", "Driving license number: <PRAWO_JAZDY_1>"),
        ("Driver licence no. D4471-90218-33815", "Driver licence no. <PRAWO_JAZDY_1>"),
        ("Licence number (driving): MORGA657054SM9IJ", "Licence number (driving): <PRAWO_JAZDY_1>"),
        ("Führerscheinnummer lautet J010X22AB71", "Führerscheinnummer lautet <PRAWO_JAZDY_1>"),
    ],
)
def test_the_number_of_a_driving_licence_is_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Paszport odebrany, wystawiono fakturę nr FV 2024123",
        "Dowód wpłaty nr ABC 123456 do segregatora",
        "mój dowód to dla 120000 osób zagadka",
        "Paszport: 1200000 wniosków w 2025 roku",
        "Paszport zagraniczny nr A12045",  # six signs
        "Paszport zagraniczny nr ABCDEF12",
        "Paszport techniczny maszyny nr 1204417 wisi na hali",
        "passport holders: 1200000 people",
        "Identity document: 2026-2027 guidelines",
        "Driver license 2024.10.1 released",
        "Drivers license: 1200 dollars",
        "Blankiet prawa jazdy kosztuje 100 zł",
    ],
)
def test_papers_without_a_number_stay(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    ("text", "address", "code", "town"),
    [
        ("C/ Mayor, 15, 2º B, 41004 Sevilla", "C/ Mayor, 15, 2º B", "41004", "Sevilla"),
        ("Lange Voorhout 8a, 2514 ED Den Haag", "Lange Voorhout 8a", "2514 ED", "Den Haag"),
        ("Mariahilfer Straße 45/12, 1060 Wien", "Mariahilfer Straße 45/12", "1060", "Wien"),
        ("Lange Voorhout 8, 6711 AB Ede", "Lange Voorhout 8", "6711 AB", "Ede"),
        ("Dlouhá 14, 110 00 Praha", "Dlouhá 14", "110 00", "Praha"),
        ("Karl Johans gate 22, 0159 Oslo", "Karl Johans gate 22", "0159", "Oslo"),
        ("Mannerheimintie 12\n00100 Helsinki", "Mannerheimintie 12", "00100", "Helsinki"),
        ("HAUPTSTRASSE 12, 80336 MÜNCHEN", "HAUPTSTRASSE 12", "80336", "MÜNCHEN"),
        ("80331 München, Schillerstraße 9", "Schillerstraße 9", "80331", "München"),
        ("Hauptstr.14, 50667 Köln", "Hauptstr.14", "50667", "Köln"),
        ("przy Lindenallee 6 w 22769 Hamburg", "Lindenallee 6", "22769", "Hamburg"),
        ("17 Patrick Street, Cork, T12 W8KP", "17 Patrick Street", "T12 W8KP", "Cork"),
        ("5 The Grove, Dublin 4, D04 X2N7", "5 The Grove", "D04 X2N7", "Dublin"),
        ("350 Bay Street, Toronto, ON M5H 2S6", "350 Bay Street", "M5H 2S6", "Toronto"),
        ("18 Mill Lane, Ashton, Kent TN24 8QQ", "18 Mill Lane", "TN24 8QQ", "Ashton"),
        ("901 Cedar Road, Springfield IL, 62704", "901 Cedar Road", "62704", "Springfield"),
    ],
)
def test_an_address_abroad_is_masked_whole(text, address, code, town):
    result = RULES_ONLY.anonymize_sync(text)
    assert result.mapping["<ADRES_1>"] == address
    assert code in result.mapping["<KOD_POCZTOWY_1>"]
    assert result.mapping["<MIEJSCE_1>"] == town


@pytest.mark.parametrize(
    "text",
    [
        "Hala 14, 110 00 Kč",
        "Tabela 8, 411 24 Kronen",
        "Rozdział 7, 1060 Seiten",
        "Via GitHub 2.0, 10123 pobrań",
        "Model D04 X2N7 board",
        "Part T12 W8KP and Board A12 B3C4",
        "Route 66, 12000 Miles",
        "Platz 3, 2024 Bundesliga",
        "Smart Home Hub 3, 120 00 Lumen",
    ],
)
def test_numbers_that_make_no_address_stay(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Rejestr przedsiębiorców KRS, numer 0009918820",
            "Rejestr przedsiębiorców KRS, numer <KRS_1>",
        ),
        (
            "Numer w rejestrze przedsiębiorców: 0009915553",
            "Numer w rejestrze przedsiębiorców: <KRS_1>",
        ),
        ("Numer KRS spółki to 0009914464", "Numer KRS spółki to <KRS_1>"),
        ("nr KRS 0009-912-345", "nr KRS <KRS_1>"),
        ("KRS/NIP: 0009912297 / 0000789029", "KRS/NIP: <KRS_1> / <NIP_1>"),
        ("NIP, REGON: 0000678914, 999990056", "NIP, REGON: <NIP_1>, <REGON_1>"),
        ("N I P: 000 090 12 45", "N I P: <NIP_1>"),
        ("Sygn. akt KI.X Ns-Rej.KRS 4417/26/118", "Sygn. akt <SYGNATURA_1>"),
        ("Firma: ZIELONY WIATR SPÓŁKA AKCYJNA", "Firma: <FIRMA_1>"),
        (
            "ZIELONY WIATR SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ",
            "<FIRMA_1>",
        ),
        (
            "Siedziba: kraj POLSKA, woj. ŚWIĘTOKRZYSKIE, miejsc. PIŃCZÓW",
            "Siedziba: kraj POLSKA, woj. ŚWIĘTOKRZYSKIE, miejsc. <MIEJSCE_1>",
        ),
        (
            "UL. OGRODOWA, NR 7, MIEJSC. PIŃCZÓW, KOD 28-400, POCZTA PIŃCZÓW",
            "<ADRES_1>, MIEJSC. <MIEJSCE_1>, KOD <KOD_POCZTOWY_1>, POCZTA <MIEJSCE_1>",
        ),
        ("Kielce, dnia 4 marca 2026 r.", "<MIEJSCE_1>, dnia 4 marca 2026 r."),
        ("Zadębie dnia 4 marca 2026 r.", "<MIEJSCE_1> dnia 4 marca 2026 r."),
        ("Kielce, 04.03.2026", "<MIEJSCE_1>, 04.03.2026"),
        (
            "(pieczęć)\nPIEKARNIA ROGALIK\nul. Młynarska 3, 28-300 Jędrzejów\nNIP 0000123406",
            "(pieczęć)\n<FIRMA_1>\n<ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>\nNIP <NIP_1>",
        ),
        (
            "PIEKARNIA ROGALIK\nul. Młynarska 3\n28-300 Jędrzejów\nNIP 0000123406",
            "<FIRMA_1>\n<ADRES_1>\n<KOD_POCZTOWY_1> <MIEJSCE_1>\nNIP <NIP_1>",
        ),
        (
            "Anna Żuraw\nul. Młynarska 3, 28-300 Jędrzejów\nNIP 0000123406",
            "<OSOBA_1>\n<ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>\nNIP <NIP_1>",
        ),
    ],
)
def test_a_companys_paperwork_is_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "W KRS jest 512000 spółek, numer 7 czeka",
        "KRS/NIP: brak, NIP/REGON: do uzupełnienia",
        "NIP, REGON i KRS podaj w polu 1234567890123",
        "SPÓŁKA Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ",
        "JAK ZAŁOŻYĆ SPÓŁKĘ Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ",
        "UMOWA SPÓŁKI Z OGRANICZONĄ ODPOWIEDZIALNOŚCIĄ",
        "Uwaga, dnia 5 maja 2026",
        "Wtorek, 4 marca 2026 r.",
        "gmina Zielona, powiat Nowy, kod 5",
    ],
)
def test_words_about_companies_and_registers_stay(text):
    assert masked(text) == text


def test_a_county_leads_to_the_town_above_it_if_there_is_one():
    assert masked("Ashton\nKent\nTN24 8QQ") == "<MIEJSCE_1>\n<MIEJSCE_2>\n<KOD_POCZTOWY_1>"
    assert masked("Kent, TN24 8QQ") == "<MIEJSCE_1>, <KOD_POCZTOWY_1>"


def test_a_letterhead_ends_at_a_blank_line():
    text = "Oferta Wiosenna\n\nul. Młynarska 3\n28-300 Jędrzejów\nNIP 0000123406"
    assert "FIRMA" not in masked(text)


def test_a_number_said_with_is_is_told_from_a_comparison():
    assert masked("Customer number is 88120034.") == "Customer number is <NR_KLIENTA_1>."
    assert masked("Case number is 12000 higher") == "Case number is 12000 higher"


def test_two_words_and_sa_are_a_company_after_a_quick_look():
    assert masked("Umowa z Lipowy Bank SA wygasła") == "Umowa z <FIRMA_1> wygasła"
    assert masked("zamówienie od Lipex\u00a0SA") == "zamówienie od <FIRMA_1>"


@pytest.mark.parametrize(
    "piece",
    [
        "dowód osobisty wydany ",
        "paszport aa ",
        "driving licence A-",
        "KRS, NIP, ",
        "numer krs ",
        "Aa 1, 110 00 Aa ",
        "Rue de la ",
        "1-1-1-",
        "Aa, Kent, TN23 1AB ",
        "Aa Bb\n25-001 Aa\n",
        "NIP 0000123458\n",
        "ul. AA, nr 1, ",
        "Aa, dnia ",
        "prawo jazdy kat. " + "A" * 40_000,  # A261
    ],
)
def test_the_rules_of_r36_are_read_in_linear_time(piece):
    from polanon.guards._foreign_addresses import foreign_addresses
    from polanon.guards._labelled_numbers import labelled_numbers

    end = " krs nip dowod passport licence woj. kod 25-001 Kielce\nNIP 0000123458"
    text = piece * max(1, 40_000 // len(piece)) + end
    started = time.perf_counter()
    list(labelled_numbers(text, ALL))
    list(foreign_addresses(text))
    CompanyGuard().detect(text, ALL)
    RegexGuard().detect(text, ALL)
    assert time.perf_counter() - started < 3
