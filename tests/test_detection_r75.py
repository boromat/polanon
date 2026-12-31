"""R75: letters, chats and reports, addresses as people say them, and the numbers of trade.

Every rule stands beside the text it must leave alone. All the data is invented.
"""

import random
import re
import sys
import time
from pathlib import Path

import pytest

from polanon import DEFAULT_ENABLED, Anonymizer, default_guards
from polanon.guards import (
    _claims_and_papers,
    _everyday_numbers,
    _labelled_numbers,
    _letters_abroad,
    _papers_abroad,
    _personal_numbers,
    _plates,
    _signatures,
    _spoken_addresses,
    _trade_papers,
    international,
)
from polanon.guards._first_look import LONGEST, lowered, near
from polanon.policy import ENTITY_TYPES

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_performance_r47 import _proved, wydajnosc

RULES = _everyday_numbers.RULES + _trade_papers.RULES
RULES_ONLY = Anonymizer(default_guards(with_ner=False))
WITH_TRADE = Anonymizer(
    default_guards(with_ner=False), enabled=DEFAULT_ENABLED | {"BUSINESS_DOCUMENT"}
)


def masked(text: str, anonymizer: Anonymizer = RULES_ONLY) -> str:
    result = anonymizer.anonymize_sync(text)
    assert anonymizer.restore(result.anonymized, result.mapping) == text
    return result.anonymized


# ---------- numbers ----------


@pytest.mark.parametrize(
    ("label", "number", "token"),
    [
        ("Inhaber des Reisepasses ", "C7VHT3K29", "NR_DOKUMENTU"),
        ("legitka studencka: ", "s 90417", "NR_DOKUMENTU"),
        ("naklejka wizy ", "POL017284639", "NR_DOKUMENTU"),
        ("sygnatura ", "RDF/618204/26/357", "ZNAK_SPRAWY"),
        ("Koncesja nr ", "0417/2026", "NR_DOKUMENTU"),
        ("a donné sa carte d'identité, n° ", "X4RTBPFW7", "NR_DOKUMENTU"),
        ("Italian ID card ", "CA48210XF", "NR_DOKUMENTU"),
        ("Numer wpisu CEIDG: ", "000417/2026", "NR_REJESTROWY"),
        ("spółka wpisana pod numerem ", "0009281947", "KRS"),
        ("nr KW: ", "00012345", "KW"),
        ("jeszcze pod starym numerem KW ", "17 604", "KW"),
        ("księga wieczysta ", "wa1m/00012345/6", "KW"),
        ("NIP: ", "PL 7412086395", "NIP"),
        ("National Insurance ", "QN 48 27 16 C", "NR_PODATKOWY"),
        ("My NI number is ", "QN482716C", "NR_PODATKOWY"),
        ("Vergi No ", "4817203659", "NR_PODATKOWY"),
        ("número de afiliación ", "28 40718293 51", "NR_PODATKOWY"),
        ("Rodné číslo jednatele pro smlouvu: ", "785312/4406", "NR_PODATKOWY"),
        ("My PPS number for the form is ", "4182739TW", "NR_PODATKOWY"),
        ("Rentenversicherung ", "52 140379 U 018", "NR_KLIENTA"),
        ("prawo jazdy wydane w Holandii, numer ", "5184027396", "PRAWO_JAZDY"),
        ("UK licence ", "LLEWA 807214 G99KT", "PRAWO_JAZDY"),
        ("Geburtsdatum: ", "17. Oktober 1977", "DATA_URODZENIA"),
        ("nar. ", "14. 6. 1982", "DATA_URODZENIA"),
        ("Syntynyt ", "3.4.1980", "DATA_URODZENIA"),
    ],
)
def test_a_number_named_in_a_sentence_is_masked_whole(label, number, token):
    assert masked(f"{label}{number}; pilne") == f"{label}<{token}_1>; pilne"


@pytest.mark.parametrize("label", ["Nasz znak: ", "Our ref: ", "Unser Zeichen: ", "L.dz. "])
def test_the_reference_of_a_letter_is_masked_and_a_standard_is_not(label):
    assert masked(f"{label}DKA/417/2026") == f"{label}<ZNAK_SPRAWY_1>"
    assert masked(f"{label}FV/417/2026") == f"{label}FV/417/2026"


def test_a_polish_licence_in_an_english_letter_is_masked():
    text = "my driving licence (no. 15092/17/1261)"
    assert masked(text) == "my driving licence (no. <PRAWO_JAZDY_1>)"


def test_an_account_whose_sum_is_wrong_is_masked_beside_what_names_it():
    account = "61 1090 1014 0000 0712 1981 2875"
    assert masked(f"Konto do przelewu:\n{account}") == "Konto do przelewu:\n<IBAN_1>"


@pytest.mark.parametrize(
    "text",
    [
        "sekcja QA 12 34 56 C",  # the shape of a NINO, and nothing says it is one
        "Uni number QA 12 34 56 C",
        "KRS wpisana pod pozycją 417",
        "koncesja nr 3",
        "KW 45",
        "Zamówienie 100200300 wysłano.",  # a REGON's check digit
        "Zamówienie 601234567 wysłano.",  # the shape of a phone
        "Faktura č. 250100417",
        "zamówienie licence AB 123456 X",
        "wydano 3 legitymacje (2024/25)",
    ],
)
def test_a_number_that_names_nobody_stays(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    "text",
    [
        "Kontakt w sprawie zamówienia: 600100200",
        "Proszę dzwonić w sprawie faktury 600100200.",
        "Order: 600100200 (call me)",
        "Zamówienie: 600100200 - tel.",
    ],
)
def test_a_phone_after_the_word_for_an_order_is_still_a_phone(text):
    """Nine digits after "zamówienie" number the order, unless the line says they are called."""
    assert masked(text) == text.replace("600100200", "<TELEFON_1>")


def test_a_nip_beside_a_foreign_licence_is_still_a_nip():
    """ "NIP 8172039461" has the letters and the digits of a British licence, not its end."""
    text = "Driving licence below. NIP 8172039461."
    assert masked(text) == "Driving licence below. NIP <NIP_1>."


# ---------- plates ----------


@pytest.mark.parametrize(
    ("before", "plate", "after"),
    [
        ("mój passat ", "dw0417z", " stoi"),
        ("Ford Transit, rej. ", "ZKO 47HE", ""),
        ("Targa del furgone ", "FK 207 ZN", ""),
        ("They come by car, plates ", "EK 48217", "."),
    ],
)
def test_a_plate_beside_a_make_or_a_short_word_is_masked(before, plate, after):
    assert masked(before + plate + after) == f"{before}<REJESTRACJA_1>{after}"


def test_the_second_plate_of_a_pair_is_masked():
    text = "auto CBZ 18FL / CBZ 402P"
    assert masked(text) == "auto <REJESTRACJA_1> / <REJESTRACJA_2>"


@pytest.mark.parametrize(
    "text",
    ["auto TAK 12345", "auto za 12345 zł", "tablice po 120 zł", "audi a4 z 2019", "rej. 4 w Łodzi"],
)
def test_what_only_stands_beside_a_car_is_no_plate(text):
    assert "REJESTRACJA" not in masked(text)


# ---------- addresses ----------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("mieszka na lipowej dwanaście", "mieszka na <ADRES_1>"),
        ("Spotkajmy się na Jagodowej 14.", "Spotkajmy się na <ADRES_1>."),
        ("we met at twenty-two Hollowbrook Road", "we met at <ADRES_1>"),
        ("Masarykova 27, 602 99 Brnovice", "<ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>"),
        ("Am Alten Hafen 6 | 28195 Bremhaven", "<ADRES_1> | <KOD_POCZTOWY_1> <MIEJSCE_1>"),
        ("Calle Olmo 8 - 28995 - Olmeda", "<ADRES_1> - <KOD_POCZTOWY_1> - <MIEJSCE_1>"),
        (
            "Via dei Fornaciai, 63/A - 31847 - Borgo Serenella (TV)",
            "<ADRES_1> - <KOD_POCZTOWY_1> - <MIEJSCE_1> (TV)",
        ),
        ("23-618 Podgajek, Przemysłowa 3C", "<KOD_POCZTOWY_1> <MIEJSCE_1>, <ADRES_1>"),
        ("Biuro; ul. Wodna 1, Garbatówek", "Biuro; <ADRES_1>, <MIEJSCE_1>"),
        ("Lindevej 12, 8000 Aarhus C", "<ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>"),
        ("Ulica i numer: Zakopiańska Boczna 112c", "Ulica i numer: <ADRES_1>"),
        ("miejsc. PIŃCZEWO", "miejsc. <MIEJSCE_1>"),
        ("Mieszka w Kalinówku Dolnym", "Mieszka w <MIEJSCE_1>"),
        ("przy Alei Lipowej dwanaście, w Sejnach", "przy <ADRES_1>, w <MIEJSCE_1>"),
        (
            "adres likwidatora: Kopernikowska 118 lok. 4, Zagórzany Leśne.",
            "adres likwidatora: <ADRES_1>, <MIEJSCE_1>.",
        ),
        ("x | Składowa 77 | 88-263 | Rzeczniów", "x | <ADRES_1> | <KOD_POCZTOWY_1> | <MIEJSCE_1>"),
    ],
)
def test_an_address_as_people_give_it_is_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "czekam na kolejnej dwanaście minut",
        "Mieszka w Polsce, mieszkał w Stanach.",
        "Mieszka w Domu Studenckim",
        "Adres strony: Windows 11",
        "Zostało na Nowej 14 sztuk",
        "ul. Kwiatowa, Recepcja",
        "Etap 8 - 28995 - Razem",
        "one hundred Green tiles",
    ],
)
def test_text_that_only_reads_like_an_address_stays(text):
    assert masked(text) == text


# ---------- people and firms ----------


@pytest.mark.parametrize(
    ("before", "name", "after"),
    [
        ("Z poważaniem\n", "Zdzirad Ogórkowicz", ""),
        ("Mit freundlichen Grüßen\ni. A. ", "Ottmar Wackelstein", ""),
        ("/-/ ", "Zdzirad Ogórkowicz", ""),
        ("Bonjour ", "Clothilde", ",\n"),
        ("Dear ", "Rosalind", ",\n"),
        ("", "Zdzirad Ogórkowicz", "\nKierownik magazynu\n"),
        ("Kierujący ", "Zdzirad Ogórkowicz", " odjechał"),
        ("Odebrał: ", "Zdzirad Ogórkowicz", ""),
        ("", "Hortensia Quilleros", "\nGerente\n"),
    ],
)
def test_who_signs_and_whom_a_letter_greets_is_masked(before, name, after):
    assert masked(before + name + after) == f"{before}<OSOBA_1>{after}"


@pytest.mark.parametrize(
    "text",
    [
        "Z poważaniem\nDział Obsługi Klienta",
        "Mit freundlichen Grüßen\nIhr Kundenservice",
        "Dear All,\n",
        "Hello World,\n",
        "Dear Sir or Madam,\n",
        "Bonjour Madame,\n",
        "Kierowca Autobusu Miejskiego Zakładu",
        "Attn: Mr Dr. X",
        "/-/ Human Resources",
    ],
)
def test_an_office_and_a_greeting_to_nobody_stay(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Fakturę wystawić na: Brzoskwinex Meble, NIP 5250007738",
            "Fakturę wystawić na: <FIRMA_1>, NIP <NIP_1>",
        ),
        ("Pełnomocnik Fundacji Zielony Kasztan", "Pełnomocnik <FIRMA_1>"),
        ("Kontrahent: Zielona Podkowa", "Kontrahent: <FIRMA_1>"),
        ("Dostawca: Dane Adresowe", "Dostawca: Dane Adresowe"),
        ("ustawa o Fundacji Rodzinnej", "ustawa o Fundacji Rodzinnej"),
        ("Zarząd Stowarzyszenia Zwykłego", "Zarząd Stowarzyszenia Zwykłego"),
    ],
)
def test_a_firm_in_a_sentence_is_masked_and_a_form_of_law_is_not(text, expected):
    assert masked(text) == expected


# ---------- the numbers of trade ----------


@pytest.mark.parametrize(
    ("label", "number"),
    [
        ("Faktura VAT nr ", "FV/2026/03/0417"),
        ("zamówienie ", "ZAM-2026-0417"),
        ("Invoice No. ", "INV-20417"),
        ("Rechnungsnummer: ", "RE-2026-0417"),
        ("purchase order was ", "PO 88-10427"),
        ("Faktura VAT|", "0217/10/2025/HUR"),
        ("list przewozowy nr ", "CMR 0417/26"),
    ],
)
def test_a_number_of_trade_stays_until_it_is_asked_for(label, number):
    assert masked(f"{label}{number}") == f"{label}{number}"
    assert masked(f"{label}{number}", WITH_TRADE) == f"{label}<DOKUMENT_HANDLOWY_1>"


@pytest.mark.parametrize(
    "text",
    [
        "Faktura z 12.03.2026",
        "Zamówienie 24 sztuk",
        "faktura na 1200,50 zł",
        "oferta 2026",
        "order 12 items",
    ],
)
def test_an_amount_or_a_date_is_no_number_of_trade_even_then(text):
    assert masked(text, WITH_TRADE) == text


def test_the_numbers_of_trade_are_off_by_default():
    assert "BUSINESS_DOCUMENT" in ENTITY_TYPES
    assert "BUSINESS_DOCUMENT" not in DEFAULT_ENABLED


# ---------- the first look ----------


@pytest.mark.parametrize("rule", RULES, ids=lambda rule: rule[2][:40])
def test_every_match_of_a_rule_holds_one_of_its_words(rule):
    """The first look never stops a text its rule finds something in."""
    assert _proved(re.compile(rule[2]), tuple(word.lower() for word in rule[1]))


@pytest.mark.parametrize(
    ("pattern", "words"),
    [
        (_plates._beside_a_make(), _plates.MAKE_WORDS),
        (_plates._in_lowercase(), _plates.IN_LOWERCASE_WORDS),
        (_plates._shortly(), ("rej.",)),
        (_signatures._under_a_letter(), _signatures._FORMULA_WORDS),
        (_signatures._for_whom(), _signatures._FOR_WHOM_WORDS),
        (_signatures._somebody(), _signatures._SOMEBODY_WORDS),
        (_signatures._above_a_job(), _signatures._JOB_WORDS),
        (_signatures._SIGNED, _signatures._SIGNED_WORDS),
        (_signatures._on_a_line(), _signatures._ON_A_LINE_WORDS),
        (_spoken_addresses._after_a_preposition(), ("ej ",)),
        (_spoken_addresses._town_after_words(), ("ul", "al", "pl", "os")),
        (_spoken_addresses._STREET_AND_NUMBER, ("ulica", "ul.", "street")),
        (_spoken_addresses._SHORT_TOWN, ("miejsc.",)),
        (_spoken_addresses._ADDRESS_OF, ("adres",)),
        (_spoken_addresses._LIVES_IN, ("mieszka",)),
        (_spoken_addresses._TOWN_AT_THE_END, ("ul.", "al.", "pl.", "os.")),
    ],
    ids=lambda value: str(value)[:40],
)
def test_every_match_of_a_plate_a_name_or_an_address_holds_one_too(pattern, words):
    assert _proved(pattern, words)


#: What is tried only around its words: the pattern, the words and how far before one it may start.
AROUND = [
    *(
        (re.compile(rule[2]), tuple(word.lower() for word in rule[1]), LONGEST)
        for module in (
            _labelled_numbers,
            _claims_and_papers,
            _papers_abroad,
            _letters_abroad,
            _personal_numbers,
            _everyday_numbers,
            _trade_papers,
        )
        for rule in module.RULES
    ),
    *((pattern, words, LONGEST) for pattern, words in international._AROUND.items()),
    (_signatures._under_a_letter(), _signatures._FORMULA_WORDS, 40),
    (_signatures._for_whom(), _signatures._FOR_WHOM_WORDS, 25),
    (_signatures._somebody(), _signatures._SOMEBODY_WORDS, 18),
    (_signatures._SIGNED, _signatures._SIGNED_WORDS, 15),
    (_signatures._on_a_line(), _signatures._ON_A_LINE_WORDS, 12),
    (_spoken_addresses._in_words(), _spoken_addresses._OVER_TEN, 70),
    (_spoken_addresses._english_in_words(), _spoken_addresses._ENGLISH_NUMBERS, 30),
    (_spoken_addresses._STREET_AND_NUMBER, ("ulica", "ul.", "street"), 10),
    (_spoken_addresses._ADDRESS_OF, ("adres",), 5),
    (_spoken_addresses._LIVES_IN, ("mieszka",), 10),
    (_spoken_addresses._TOWN_AT_THE_END, ("ul.", "al.", "pl.", "os."), 3),
]


def test_a_rule_tried_around_its_words_finds_what_the_whole_text_holds():
    los = random.Random(476)  # noqa: S311
    corpora = list(wydajnosc.korpusy().values())[:3]
    found = 0
    for pattern, words, before in AROUND:
        tree = re._parser.parse(pattern.pattern, pattern.flags)
        texts = [
            los.choice(["", " ", "Pan ma ", "at ", "\n"])
            + wydajnosc._przyklad(tree, los, [])
            + los.choice([" ", ", ", ".\n"])
            + wydajnosc._przyklad(tree, los, [])
            + " "
            for _ in range(60)
        ]
        for text in texts + corpora:
            whole = [match.span() for match in pattern.finditer(text)]
            assert [m.span() for m in near(words, pattern, text, before)] == whole, text[:200]
            found += len(whole)
    assert found > 5000, "the examples have to match for this to say anything"


def test_a_passport_is_found_after_the_german_word_alone():
    assert masked("Pass Nr. C7VHT3K29") == "Pass Nr. <NR_DOKUMENTU_1>"


@pytest.mark.parametrize("rule", [r for r in RULES if r[4]], ids=lambda rule: rule[2][:40])
def test_every_match_of_a_rule_holds_its_shape(rule):
    los = random.Random(75)  # noqa: S311
    tree = re._parser.parse(re.compile(rule[2]).pattern, re.compile(rule[2]).flags)
    matched = 0
    for _ in range(6000):
        text = f" {wydajnosc._przyklad(tree, los, [])} "
        if re.search(rule[2], text) is not None:
            matched += 1
            assert re.search(rule[4], lowered(text)) is not None, text
        if matched == 150:
            break
    assert matched >= 5, "the examples have to match for this to say anything"


@pytest.mark.parametrize(
    "piece",
    [
        "na Lipowej ",
        "Am Alten Ab 12 - ",
        "Calle Ab Ab 8 - 28995 ",
        "Z poważaniem\n Ab ",
        "Kierujący Ab-Ab ",
        "Ab Ab\n",
        "adres ab ab: Ab ",
        "ul. Ab 1, ",
        "auto ab ",
        "Faktura vat nr FV/1/",
        "Kontrahent: Ab ab ",
        "Ab Ab, NIP ",
        "Dear Ab-",
        "Nasz znak: AB.1.",
        "12-345 Ab, Ab ",
    ],
)
def test_the_rules_are_read_in_linear_time(piece):
    def seconds(length: int) -> float:
        text = piece * (length // len(piece))
        best = float("inf")
        for _ in range(3):
            start = time.perf_counter()
            WITH_TRADE.anonymize_sync(text)
            best = min(best, time.perf_counter() - start)
        return best

    # Four times the text takes four times as long, sixteen if the time grew with its square.
    assert seconds(16_000) < 10 * max(seconds(4_000), 0.004)
