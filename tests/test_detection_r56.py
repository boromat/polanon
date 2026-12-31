"""R56: claims, plates, licences, student cards, land registers and streets without a number.

Every rule stands beside the text it must leave alone. All the data is invented.
"""

import json
import random
import re
import sys
import time
from pathlib import Path

import pytest

from polanon import Anonymizer, MaskedTurn, default_guards
from polanon.guards import _claims_and_papers, _personal_numbers, _plates
from polanon.guards import _streets_without_a_number as _streets
from polanon.guards._first_look import distinct_words, lowered, may_hold
from polanon.policy import ENTITY_TYPES

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_performance_r47 import _proved, wydajnosc

ALL = set(ENTITY_TYPES)
PLATES = ("TKI 44175", "B-AB 1234", "AB12 CDE", "AA-123-BB", "1AB 2345")
RULES_ONLY = Anonymizer(default_guards(with_ner=False))


def masked(text: str) -> str:
    result = RULES_ONLY.anonymize_sync(text)
    assert RULES_ONLY.restore(result.anonymized, result.mapping) == text
    return result.anonymized


@pytest.mark.parametrize(
    ("label", "number"),
    [
        ("szkoda nr ", "44175512"),
        ("szkodę zarejestrowano pod numerem ", "44175512"),
        ("roszczenie zarejestrowano pod numerem ", "R/0004417/2026"),
        ("Dotyczy szkody ", "44175512"),
        ("Szkoda ", "PL2026041755"),
        ("Szkoda: ", "2026-04417-01"),
        ("nr zgłoszenia szkody: ", "44175512"),
        ("sprawa szkodowa nr ", "44175512"),
        ("szkoda o numerze ", "AK 41 70 0088"),
        ("Claim ref ", "CLM/44175/26"),
        ("Schadensnummer: ", "KH 25-004417-88"),
        ("sinistre n° ", "44175512"),
        ("číslo škody ", "44175512"),
        ("Klientka o numerze ", "KL-004417"),
    ],
)
def test_a_claim_is_masked_in_the_words_of_a_letter(label, number):
    assert masked(f"{label}{number}, pilne") == f"{label}<NR_KLIENTA_1>, pilne"


@pytest.mark.parametrize(
    ("label", "number"),
    [
        ("Legitymacja studencka: ", "441755"),
        ("Okazał legitymację ", "88120"),
        ("legitymacji emeryta-rencisty nr ", "ERN 4417559"),
        ("Leg. stud. ", "441755"),
        ("Studentenausweis Nr. ", "441755"),
        ("student card no. ", "441755"),
        ("Číslo studentského průkazu: ", "700 41 709"),
        ("PWZ ", "12 34 567"),
        ("prawo wykonywania zawodu pielęgniarki nr ", "1234567P"),
        ("nr prawa wyk. zawodu: ", "1234567"),
        ("LANR ", "123456789"),
    ],
)
def test_the_papers_of_a_student_and_a_doctor_are_masked(label, number):
    assert masked(f"{label}{number}, pilne") == f"{label}<NR_DOKUMENTU_1>, pilne"


@pytest.mark.parametrize(
    ("label", "number"),
    [
        ("prawo jazdy nr ", "05518 / 15 / 2602"),
        ("prawo jazdy ", "05518/15/ 2602"),
        ("pr. jazdy ", "05518/15/2602"),
        ("PJ ", "05518/15/2602"),
        ("numer prawa jazdy: ", "05518.15.2602"),
        ("nr prawa jazdy ", "0551815 2602"),
        ("řidičský průkaz č. ", "EK 123456"),
        ("rijbewijs nr. ", "5551234567"),
        ("patente di guida n. ", "U1A234567B"),
        ("Führerscheinnummer: ", "B072 RRE2 I55"),
    ],
)
def test_a_licence_is_masked_whole_however_it_is_grouped(label, number):
    assert masked(f"{label}{number}, pilne") == f"{label}<PRAWO_JAZDY_1>, pilne"


def test_every_licence_of_a_list_is_masked():
    text = "Prawa jazdy: Jan Lis - 00518/11/2004; Ewa Lis - 00519/12/2004."
    assert masked(text) == (
        "Prawa jazdy: <OSOBA_1> - <PRAWO_JAZDY_1>; <OSOBA_2> - <PRAWO_JAZDY_2>."
    )


@pytest.mark.parametrize(
    ("label", "number"),
    [
        ("numer księgi: ", "KI1L/00012345/6"),
        ("KW nr ", "KI1L/12345/6"),
        ("Księga ", "KI1L-00012345-6"),
        ("hipoteka na ", "KI1L 00012345/6"),
        ("dawna KW ", "45678"),
        ("księga wieczysta ", "45678"),
        ("księgę wieczystą nr ", "45678/2"),
        ("dawną księgą KW nr ", "18 204"),
        ("W dziale IV KW nr ", "40693"),
        ("Grundbuch von Lindenau, Blatt ", "4471"),
    ],
)
def test_a_land_register_is_masked_in_its_old_and_new_forms(label, number):
    assert masked(f"{label}{number}, pilne") == f"{label}<KW_1>, pilne"


@pytest.mark.parametrize(
    ("label", "number"),
    [
        ("Umowa najmu z dnia 3 maja 2026 r. nr ", "4417/26"),
        ("aneks nr 1 do umowy ", "4417/26"),
        ("Contract ", "C-2026-0417"),
        ("Vertrag Nr. ", "V-2026-0417"),
        ("smlouva č. ", "4417/2026"),
        ("porozumienie nr ", "4417/2026"),
        ("z polisy OCK ", "OCK 0041 7700 12"),
    ],
)
def test_a_contract_is_masked_after_its_date_and_without_nr(label, number):
    label = label.replace("OCK ", "")
    assert masked(f"{label}{number}, pilne") == f"{label}<NR_UMOWY_1>, pilne"


@pytest.mark.parametrize(
    ("label", "plate"),
    [
        ("Kennzeichen: ", "B-AB 1234"),
        ("nr rej. ", "HH XY 441E"),
        ("registration number ", "AB12 CDE"),
        ("plaque d'immatriculation : ", "AA-123-BB"),
        ("SPZ ", "1AB 2345"),
        ("ŠPZ: ", "BA-123CD"),
        ("kenteken ", "12-AB-34"),
        ("tablice ", "ABC 123"),
        ("nr rej. ", "AA 1234 BB"),
        ("nr rej. ", "K1 KISEL"),
        ("samochód Skoda Octavia ", "TKI 4417A"),
        ("auto na blachach ", "TKI 44175"),
        ("pojazd marki Skoda, ", "TKI 44175"),
        ("vozidlo ", "5Z7 0417"),
    ],
)
def test_a_plate_of_any_country_is_masked(label, plate):
    assert masked(f"{label}{plate}, pilne") == f"{label}<REJESTRACJA_1>, pilne"


def test_the_plates_of_a_list_are_masked():
    text = "Nr rej. ciągnika/naczepy: TKI 44175 / TKI 1204P oraz KR 4417C"
    assert masked(text) == (
        "Nr rej. ciągnika/naczepy: <REJESTRACJA_1> / <REJESTRACJA_2> oraz <REJESTRACJA_3>"
    )


@pytest.mark.parametrize(
    "address",
    [
        "ul. Lipowa dwanaście, 25-001 Karlino",
        "al. Dębowa trzydzieści pięć, 25-001 Karlino",
        "ul. Lipowa b/n, 25-001 Karlino",
        "ul. Lipowa, 25-001 Karlino",
        "Leśniczówka Dębina, 25-001 Karlino",
        "Gutshof Lindenau, Dorfstraße, 17291 Prenzlau",
        "Dorfstraße zwölf, 17291 Prenzlau",
        "Résidence Les Lilas, rue des Acacias, 69003 Lyon",
        "douze rue des Acacias, 69003 Lyon",
        "Via dei Tigli s.n.c., 50121 Firenze",
        "Calle de las Flores s/n, 28001 Madrid",
        "Lipová, 110 00 Praha",
    ],
)
def test_a_street_without_a_number_in_digits_is_masked(address):
    assert masked(address) == "<ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Mieszkam przy ulicy Lipowej dwanaście.", "Mieszkam przy <ADRES_1>."),
        ("ul. Lipowa nr dwa m. 3", "<ADRES_1>"),
        ("Hauptstraße zwölf in Bremen", "<ADRES_1> in Bremen"),
        ("ONE MARKET PLAZA, SUITE 300", "<ADRES_1>"),
        ("Zielony Kasztan NIP: 0000123458", "<FIRMA_1> NIP: <NIP_1>"),
        ("Hurtownia Kasztan, REGON 999990010", "<FIRMA_1>, REGON <REGON_1>"),
        ("Zielony Kasztan (KRS: 0009912345)", "<FIRMA_1> (KRS: <KRS_1>)"),
        ("Podatnik: Kasztan-Bud, NIP 0000123458", "Podatnik: <FIRMA_1>, NIP <NIP_1>"),
    ],
)
def test_an_address_in_words_and_a_firm_beside_its_register_are_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    ("key", "value", "token"),
    [
        ("nr_szkody", "AK/4417/26", "NR_KLIENTA"),
        ("nr_legitymacji", "441755", "NR_DOKUMENTU"),
        ("nr_pwz", "1234567", "NR_DOKUMENTU"),
        ("nr_prawa_jazdy", "05518/15/2602", "PRAWO_JAZDY"),
        ("nr_kw", "KI1L/00012345/6", "KW"),
        ("kennzeichen", "B-AB 1234", "REJESTRACJA"),
        ("nr_rej", "AA-123-BB", "REJESTRACJA"),
    ],
)
def test_the_numbers_are_masked_under_their_keys_in_a_text_and_in_a_turn(key, value, token):
    data = json.dumps({key: value, "request_id": "4417-bb21"})
    expected = json.dumps({key: f"<{token}_1>", "request_id": "4417-bb21"})
    assert masked(data) == expected
    assert MaskedTurn(RULES_ONLY).mask_data({key: value}) == {key: f"<{token}_1>"}


@pytest.mark.parametrize(
    "text",
    [
        "Faktura nr FV/2026/04/0117, zamówienie nr ZAM/2026/04417, WZ/4417/2026",
        "Invoice INV-2026-0417, order no. 4417559, Rechnungsnummer: 20260417",
        "Szkoda: 12000 zł, szkoda 120000 PLN, średnia szkoda 15000 euro",
        "Szkoda Octavia III 2018, przebieg 145000 km",
        "Legitymacje studenckie: 12000 sztuk, legitymacja szkolna 2026/2027",
        "Prawo jazdy kosztuje 200 zł, w 2025 r. wydano 412 345 praw jazdy",
        "KW nr 1234 - kasa wypłaci, KW 45678 kasa wypłaci",
        "Samochód BMW 320d, ciągnik DAF 95XF, naczepa o DMC 24000 kg",
        "Pojazd testowy ISO 26262, poziom ASIL-D",
        "part no. B-AB 1234, SKU AB12 CDE, moduł TKI 44175",
        "na ulicy Lipowej dwa samochody",
        "Im Jahr, 10117 Besucher",
        "Via Slack, 44000 osób",
        "Port 8080, 5432 Postgres",
        "claim 1 of 12, JWT claim exp 1735689600",
        "Umowa 24/36 miesięcy, umowa ISO/IEC-27001",
        "PWZ: 12000 wydanych",
    ],
)
def test_what_only_reads_like_such_a_number_stays(text):
    assert masked(text) == text


RULES = _claims_and_papers.RULES + _claims_and_papers.BESIDE_A_WORD


@pytest.mark.parametrize("rule", _claims_and_papers.RULES, ids=lambda rule: rule[2][:40])
def test_every_match_of_a_rule_holds_one_of_its_words(rule):
    """The first look never stops a text its rule finds something in."""
    assert _proved(re.compile(rule[2]), rule[1])


@pytest.mark.parametrize(
    ("pattern", "words"),
    [
        (_plates._labelled, _plates.LABEL_WORDS),
        (_plates._loosely, _plates.LOOSE_WORDS),
        (_plates._beside_a_car, _plates.CAR_WORDS),
    ],
)
def test_every_label_of_a_plate_holds_one_of_the_words(pattern, words):
    los = random.Random(56)  # noqa: S311
    tree = re._parser.parse(pattern().pattern, pattern().flags)
    matched = 0
    for _ in range(20_000):
        text = f"{wydajnosc._przyklad(tree, los, [])}{los.choice(PLATES)} "
        if pattern().search(text) is not None:
            matched += 1
            assert may_hold(words, text, distinct_words(text)), text
            assert list(_plates.plates(text, ALL)), text
        if matched == 500:
            break
    assert matched >= 100


@pytest.mark.parametrize("rule", [r for r in RULES if r[4]], ids=lambda rule: rule[2][:40])
def test_every_match_of_a_rule_holds_its_shape(rule):
    los = random.Random(56)  # noqa: S311
    pattern = re.compile(rule[2])
    tree = re._parser.parse(pattern.pattern, pattern.flags)
    matched = 0
    for _ in range(20_000):
        text = f" {wydajnosc._przyklad(tree, los, [])} "
        if pattern.search(text) is not None:
            matched += 1
            assert re.search(rule[4], lowered(text)) is not None, text
        if matched == 150:
            break
    assert matched >= 5, "the examples have to match for this to say anything"


def test_every_street_is_found_around_its_anchor():
    """What a pattern finds in a whole text, it finds in the parts around the anchors."""
    los = random.Random(56)  # noqa: S311
    for patterns, anchors in (
        (_streets._polish(), _streets._POLISH_ANCHORS),
        (_streets._foreign(), _streets._FOREIGN_ANCHORS),
    ):
        for pattern, names in zip(patterns, anchors, strict=True):
            tree = re._parser.parse(pattern.pattern, pattern.flags)
            matched = 0
            for _ in range(6000):
                street = wydajnosc._przyklad(tree, los, [])
                text = f"{'tekst ' * 60}{street}, 25-001 Radom. {'tekst ' * 60}"
                whole = {match.span() for match in pattern.finditer(text)}
                if whole and len(street) < 200:
                    matched += 1
                    found = _streets._around(text, (pattern,), (names,))
                    assert {match.span() for match in found} == whole, text
                if matched == 100:
                    break
            assert matched >= 5, pattern.pattern[:60]


@pytest.mark.parametrize(
    "piece",
    [
        "szkoda ",
        "szkodę zgłoszono ",
        "legitymacja studencka ",
        "prawo jazdy ",
        "księga wieczysta KW ",
        "umowa najmu z dnia ",
        "samochód ",
        "nr rej. TKI ",
        "TKI 44175, ",
        "ul. Lipowa ",
        "Lipowa ",
        "Résidence Les ",
        "rue de la ",
        "Am Alten ",
        "Dorfstraße ",
        "Zielony Kasztan NIP ",
        "KRS 0009912345 ",
    ],
)
def test_the_rules_are_read_in_linear_time(piece):
    guards = [g for g in default_guards(with_ner=False) if g.name in ("regex_pl", "company_pl")]

    def seconds(size: int) -> float:
        text = piece * (size // len(piece))
        best = 9.0
        for _ in range(3):
            start = time.perf_counter()
            list(_personal_numbers.read(text, ALL, RULES))
            list(_plates.plates(text, ALL))
            list(_streets.streets_without_a_number(text))
            guards[1].detect(text, ALL)
            best = min(best, time.perf_counter() - start)
        return best

    assert seconds(32_000) < 8 * seconds(8_000) + 0.02
