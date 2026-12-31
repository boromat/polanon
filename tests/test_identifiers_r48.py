"""R48: numbers of patients, professions, cards, meters and other countries, and more addresses.

Every rule stands beside the text it must leave alone. All the data is invented.
"""

import json
import random
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from polanon import Anonymizer, MaskedTurn, default_guards
from polanon.guards import _personal_numbers, recognizers_pl, secrets
from polanon.guards._first_look import distinct_words, lowered
from polanon.guards._foreign_addresses import foreign_addresses
from polanon.guards.recognizers_pl import RegexGuard
from polanon.policy import ENTITY_TYPES

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_performance_r47 import _proved, wydajnosc

ALL = set(ENTITY_TYPES)
SAMPLES = Path(__file__).resolve().parent.parent / "benchmarks" / "samples" / "numbers"
RULES_ONLY = Anonymizer(default_guards(with_ner=False))


def masked(text: str) -> str:
    result = RULES_ONLY.anonymize_sync(text)
    assert RULES_ONLY.restore(result.anonymized, result.mapping) == text
    return result.anonymized


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Numer recepty: 0217000000004417559012", "Numer recepty: <NR_DOKUMENTU_1>"),
        ("Nr skierowania 021700000000441755", "Nr skierowania <NR_DOKUMENTU_1>"),
        ("Numer EKUZ: 80616000000012345678", "Numer EKUZ: <NR_DOKUMENTU_1>"),
        ("Karta Dużej Rodziny nr 14650100441702", "Karta Dużej Rodziny nr <NR_DOKUMENTU_1>"),
        (
            "Orzeczenie o niepełnosprawności nr 4417/2026",
            "Orzeczenie o niepełnosprawności nr <NR_DOKUMENTU_1>",
        ),
        ("numer świadczenia ENP/15/4417", "numer świadczenia <NR_KLIENTA_1>"),
        ("NKP: 4417559012", "NKP: <NR_KLIENTA_1>"),
        ("Nr dyplomu 4417/2019/Z", "Nr dyplomu <NR_DOKUMENTU_1>"),
        (
            "uprawnienia budowlane nr SWK/0044/PWOK/17",
            "uprawnienia budowlane nr <NR_DOKUMENTU_1>",
        ),
        (
            "wpisana na listę adwokatów pod nr KIE/Adw/441",
            "wpisana na listę adwokatów pod nr <NR_DOKUMENTU_1>",
        ),
        ("Numer karty bibliotecznej: 441755", "Numer karty bibliotecznej: <NR_KLIENTA_1>"),
        ("Karta lojalnościowa nr 2901 4417 5590", "Karta lojalnościowa nr <NR_KLIENTA_1>"),
        ("nr licznika energii 90441755", "nr licznika energii <NR_KLIENTA_1>"),
        ("Nr odznaki 441755", "Nr odznaki <NR_KLIENTA_1>"),
        ("IMEI: 35 000000 441755 1", "IMEI: <NR_DOKUMENTU_1>"),
    ],
)
def test_the_numbers_a_person_has_are_masked_after_their_labels(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Umowa: UP/4417/2026", "Umowa: <NR_UMOWY_1>"),
        ("umowa o dzieło 4417/2026", "umowa o dzieło <NR_UMOWY_1>"),
        (
            "Umowę oznaczoną numerem 4417/2026 podpisano",
            "Umowę oznaczoną numerem <NR_UMOWY_1> podpisano",
        ),
        ("Nr um. 4417/2026", "Nr um. <NR_UMOWY_1>"),
        ("REGON: 999 990 010", "REGON: <REGON_1>"),
        ("REGON 999990010-00027", "REGON <REGON_1>"),
        ("nr KW KI1L 00012345 6", "nr KW <KW_1>"),
        ("Numer rejestrowy: 0009912345", "Numer rejestrowy: <KRS_1>"),
        ("Dawny rejestr: RHB 44175", "Dawny rejestr: RHB <NR_REJESTROWY_1>"),
        ("nr prawa jazdy 00417 21 0265", "nr prawa jazdy <PRAWO_JAZDY_1>"),
        ("EORI: PL000012345800000", "EORI: <NR_REJESTROWY_1>"),
        ("LEI: 259400ABCDEF12345678", "LEI: <NR_REJESTROWY_1>"),
    ],
)
def test_the_papers_of_a_company_are_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    ("label", "number", "token"),
    [
        ("NHS number: ", "999 441 7559", "NR_PODATKOWY"),
        ("EIN: ", "98-7654321", "NR_PODATKOWY"),
        ("Steuernummer ", "21 815 08150", "NR_PODATKOWY"),
        ("SV-Nummer ", "4417 010199", "NR_PODATKOWY"),
        ("DNI: ", "44175590X", "NR_PODATKOWY"),
        ("NIE ", "X4417559L", "NR_PODATKOWY"),
        ("Codice fiscale: ", "XXXYYY99A01H501U", "NR_PODATKOWY"),
        ("P.IVA ", "44175590123", "NR_PODATKOWY"),
        ("Numéro de sécurité sociale : ", "2 99 05 75 116 004 41", "NR_PODATKOWY"),
        ("SIREN ", "999 441 755", "NR_REJESTROWY"),
        ("BSN: ", "999441755", "NR_PODATKOWY"),
        ("Personnummer: ", "990501-4417", "NR_PODATKOWY"),
        ("CPR-nr.: ", "310199-4419", "NR_PODATKOWY"),
        ("rodné číslo: ", "995501/4417", "NR_PODATKOWY"),
        ("", "756.4417.5590.12", "NR_PODATKOWY"),
        ("SIN: ", "999 441 755", "NR_PODATKOWY"),
        ("PPS number: ", "4417559TA", "NR_PODATKOWY"),
        ("Rijksregisternummer: ", "99.05.01-441.75", "NR_PODATKOWY"),
    ],
)
def test_the_numbers_of_other_countries_are_masked(label, number, token):
    assert masked(f"{label}{number}, ok") == f"{label}<{token}_1>, ok"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Skierowanie do poradni kardiologicznej, nr SK/44175/2025",
            "Skierowanie do poradni kardiologicznej, nr <NR_DOKUMENTU_1>",
        ),
        ("KDR 14650100441702", "KDR <NR_DOKUMENTU_1>"),
        ("znak świadczenia ENP/25/044175590", "znak świadczenia <NR_KLIENTA_1>"),
        ("nr wpisu WAW/Adw/4417", "nr wpisu <NR_DOKUMENTU_1>"),
        ("wpis na listę KT-4417", "wpis na listę <NR_DOKUMENTU_1>"),
        ("(upr. bud. 217/88/Kr)", "(upr. bud. <NR_DOKUMENTU_1>)"),
        ("na karcie czytelnika B-0044175", "na karcie czytelnika <NR_KLIENTA_1>"),
        ("karta stałego klienta to 2901 4417 5590 6", "karta stałego klienta to <NR_KLIENTA_1>"),
        ("licznik energii ND 90441755", "licznik energii <NR_KLIENTA_1>"),
        ("Pracownik nr 004417", "Pracownik nr <NR_KLIENTA_1>"),
        ("Kod PPE: 590300000000441755", "Kod PPE: <NR_KLIENTA_1>"),
        ("numer umowy, tj. U-44175-B", "numer umowy, tj. <NR_UMOWY_1>"),
        ("Polisa turystyczna serii TRV-441755/25", "Polisa turystyczna serii <NR_UMOWY_1>"),
        ("REGON: 99 9990 010", "REGON: <REGON_1>"),
        ("wpis hipoteki w KI1L/00012345/7", "wpis hipoteki w <KW_1>"),
        ("SSN (last filed 2023): 987 65 4417", "SSN (last filed 2023): <NR_PODATKOWY_1>"),
        ("Address line 1: Flat 9, 61 Oak Road", "Address line 1: <ADRES_1>"),
        (
            "Straße, Hausnr.: Am Deich 3 | PLZ: 25813 | Ort: Husum",
            "Straße, Hausnr.: <ADRES_1> | PLZ: <KOD_POCZTOWY_1> | Ort: <MIEJSCE_1>",
        ),
        (
            '{"strasse": "Amselgrund 12a", "ort": "Husum", "ssn": "987654417"}',
            '{"strasse": "<ADRES_1>", "ort": "<MIEJSCE_1>", "ssn": "<NR_PODATKOWY_1>"}',
        ),
        (
            '{"nr_licznika": "90441755", "nr_umowy": "NL/4417/26"}',
            '{"nr_licznika": "<NR_KLIENTA_1>", "nr_umowy": "<NR_UMOWY_1>"}',
        ),
    ],
)
def test_what_the_documents_of_another_author_showed_is_masked(text, expected):
    assert masked(text) == expected


def test_an_ort_without_a_street_is_a_room():
    assert masked("Ort: Besprechungsraum") == "Ort: Besprechungsraum"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Postfach 10 44 17, 28195 Bremen", "<ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>"),
        ("Straße des 17. Juni 435, 10623 Berlin", "<ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>"),
        ("Kaiserstr. 212, Hamburg", "<ADRES_1>, <MIEJSCE_1>"),
        ("Rose Cottage, Mill Lane, Ashton TN24 8QQ", "<ADRES_1>, <MIEJSCE_1> <KOD_POCZTOWY_1>"),
        ("27 Bellenden Road, SE15 4QN London", "<ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>"),
        ("I live at 27 Bellenden Road in Bristol.", "I live at <ADRES_1> in <MIEJSCE_1>."),
        ("wohnhaft in Hamburg, Lindenallee 6", "wohnhaft in <MIEJSCE_1>, <ADRES_1>"),
        ("PLZ/Ort: 22769 Hamburg", "PLZ/Ort: <KOD_POCZTOWY_1> <MIEJSCE_1>"),
        ('{"zip": "22769"}', '{"zip": "<KOD_POCZTOWY_1>"}'),
    ],
)
def test_more_addresses_abroad_are_masked(text, expected):
    assert masked(text) == expected


def test_a_postcode_under_its_key_is_masked_in_a_turn():
    turn = MaskedTurn(RULES_ONLY)
    record = {"zip": "62704", "postal_code": 62704, "zip_file": "12045", "count": 12046}
    out = turn.mask_data(record)
    assert "62704" not in f"{out['zip']}{out['postal_code']}"
    assert (out["zip_file"], out["count"]) == ("12045", 12046)


def test_numbers_under_their_keys_are_masked_in_a_turn_as_in_a_text():
    turn = MaskedTurn(RULES_ONLY)
    record = {
        "nr_klienta": "88120034",
        "nr_licznika": 90441755,
        "nr_umowy": "NL/4417/26",
        "ssn": "987-65-4417",
        "request_id": "55120034",
        "nr_faktury": "FV/4417/26",
    }
    assert turn.mask_data(record) == {
        "nr_klienta": "<NR_KLIENTA_1>",
        "nr_licznika": "<NR_KLIENTA_2>",
        "nr_umowy": "<NR_UMOWY_1>",
        "ssn": "<NR_PODATKOWY_1>",
        "request_id": "55120034",
        "nr_faktury": "FV/4417/26",
    }


@pytest.mark.parametrize(
    "line", (SAMPLES / "niczyje.txt").read_text(encoding="utf-8").splitlines(), ids=lambda s: s[:30]
)
def test_text_that_only_reads_like_a_number_stays(line):
    assert masked(line) == line


@pytest.mark.parametrize(
    "text",
    [
        "Feldweg 3 in Arbeit",
        "12 Oak Road in May",
        "Kaiserstraße 12, Hinterhaus",
    ],
)
def test_a_word_beside_a_street_is_no_town(text):
    assert [found for found in foreign_addresses(text) if found[0] == "LOCATION"] == []


def test_a_second_number_after_a_regon_is_not_part_of_it():
    text = "REGON 123456785 12345 (numer sprawy)"
    spans = RegexGuard().detect(text, {"REGON"})
    assert {text[span.start : span.end] for span in spans} == {"123456785"}


PATTERNS = list(_personal_numbers.patterns(_personal_numbers.RULES))


@pytest.mark.parametrize(
    ("pattern", "words"), [found[:2] for found in PATTERNS], ids=lambda value: str(value)[:40]
)
def test_every_match_of_a_rule_holds_one_of_its_words(pattern, words):
    """The first look never stops a text its rule finds something in."""
    assert _proved(pattern, tuple(word.lower() for word in words))
    assert not any(word.isupper() and f"(?i:{word}" in pattern.pattern for word in words)


@pytest.mark.parametrize(
    ("pattern", "shape"),
    [(found[0], found[2]) for found in _personal_numbers.patterns() if found[2]],
    ids=lambda value: str(value)[:40],
)
def test_every_match_of_a_rule_holds_its_shape(pattern, shape):
    los = random.Random(48)  # noqa: S311
    tree = re._parser.parse(pattern.pattern, pattern.flags)
    matched = 0
    for _ in range(20_000):
        text = f" {wydajnosc._przyklad(tree, los, [])} "
        if pattern.search(text) is not None:
            matched += 1
            assert re.search(shape, lowered(text)) is not None, text
        if matched == 150:
            break
    assert matched >= 5, "the examples have to match for this to say anything"


@pytest.mark.parametrize("text", ["Ha\u017fło WEG\tŻÓŁW", "a\u00a0IMEI\u2003b", "İD: KDR\n", ""])
def test_a_piece_of_a_word_stands_in_the_distinct_words_as_in_the_text(text):
    whole = lowered(text)
    pieces = {whole[i:j] for i in range(len(whole)) for j in range(i + 1, len(whole) + 1)}
    assert all(
        piece in distinct_words(text)
        for piece in pieces
        if len(piece.split()) == 1 and piece == piece.strip()
    )


def test_no_word_a_rule_needs_has_a_space_but_a_plain_one():
    """One with a tab in it would be looked for among words, where it never stands."""
    looks = (*recognizers_pl._LOOKED_FOR_FIRST.values(), *secrets._LOOKED_FOR_FIRST.values())
    words = [w for look in looks if isinstance(look, tuple) for w in look if isinstance(w, str)]
    assert words
    assert not any(space in word for word in words for space in "\t\n\u00a0")


def test_no_pattern_is_compiled_by_the_import():
    """A320: importing compiled 499 patterns, and these would have added to it."""
    code = (
        "import json, polanon.guards.recognizers_pl, polanon.guards._personal_numbers as p;"
        "print(json.dumps(p._compiled.cache_info().currsize))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)  # noqa: S603
    assert json.loads(out.stdout) == 0


@pytest.mark.parametrize(
    "piece",
    [
        "umowa ",
        "Umowa o ",
        "nr licznika energii ",
        "IMEI telefonu ",
        "świadectwo ukończenia szkoły ",
        "uprawnienia budowlane ",
        "listę adwokatów ",
        "prawo jazdy ",
        "REGON 999 ",
        "Oak ",
        "Rose Cottage, Mill Lane, ",
        "12 Oak Road, ",
        "in Hamburg, ",
        "Straße des ",
        "Postfach 10 ",
        "Lindenallee 6, ",
        "AB1 2CD ",
        " ",
    ],
)
def test_the_rules_of_r48_are_read_in_linear_time(piece):
    def seconds(size: int) -> float:
        text = piece * (size // len(piece))
        best = 9.0
        for _ in range(3):
            start = time.perf_counter()
            list(_personal_numbers.personal_numbers(text, ALL))
            list(foreign_addresses(text))
            best = min(best, time.perf_counter() - start)
        return best

    assert seconds(32_000) < 8 * seconds(8_000) + 0.02
