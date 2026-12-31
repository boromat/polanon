"""R65: papers and personal numbers of more countries, shortened addresses, firms in paperwork.

Every rule stands beside the text it must leave alone. All the data is invented.
"""

import random
import re
import sys
import time
from pathlib import Path

import pytest

from polanon import Anonymizer, default_guards
from polanon.guards import (
    _letters_abroad,
    _papers_abroad,
    _personal_numbers,
    _plates,
    _shortened_addresses,
)
from polanon.guards._first_look import lowered
from polanon.policy import ENTITY_TYPES

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_performance_r47 import _proved, wydajnosc

ALL = set(ENTITY_TYPES)
RULES = _papers_abroad.RULES + _letters_abroad.RULES
RULES_ONLY = Anonymizer(default_guards(with_ner=False))


def masked(text: str) -> str:
    result = RULES_ONLY.anonymize_sync(text)
    assert RULES_ONLY.restore(result.anonymized, result.mapping) == text
    return result.anonymized


@pytest.mark.parametrize(
    ("label", "number", "token"),
    [
        ("CNP ", "1850412223344", "NR_PODATKOWY"),
        ("asmens kodas ", "38504121230", "NR_PODATKOWY"),
        ("РНОКПП ", "3112233445", "NR_PODATKOWY"),
        ("henkilötunnus ", "120485-123N", "NR_PODATKOWY"),
        ("adószám ", "22334455-2-42", "NR_PODATKOWY"),
        ("Número de la Seguridad Social: ", "28 12345678 40", "NR_PODATKOWY"),
        ("numerem rejestru narodowego ", "85.04.12-213.15", "NR_PODATKOWY"),
        ("Nr ubezpieczenia w kraju pochodzenia: ", "2884519374", "NR_PODATKOWY"),
        ("SERIALNUMBER=PNOPL-", "85041212345", "PESEL"),
        ("płatnik VAT UE: ", "PL 5250007738", "NIP"),
        ("numéro d'adhérent : ", "44175512", "NR_KLIENTA"),
        ("Krankenversichertennummer: ", "K441755120", "NR_KLIENTA"),
        ("wiza krajowa nr ", "PL 1234987", "NR_DOKUMENTU"),
        ("Zezwolenie na pracę typu A nr ", "WP.8671.1.417.2026", "NR_DOKUMENTU"),
        ("Aufenthaltstitel Nr. ", "YZ1234567", "NR_DOKUMENTU"),
        ("carte nationale d'identité n° ", "880692310285", "NR_DOKUMENTU"),
        ("Carte nationale d'identité n° ", "X4RTBPFW4", "NR_DOKUMENTU"),
        ("Passport:        ", "A04417559", "NR_DOKUMENTU"),
        ("паспорт ", "КВ 445566", "NR_DOKUMENTU"),  # noqa: RUF001
        ("w aktach ", "DR/BLZ 7719002", "NR_DOKUMENTU"),
        ("karta pojazdu nr ", "ABD4417222", "NR_DOKUMENTU"),
        ("Permiso de conducir ", "44175512-K7", "PRAWO_JAZDY"),
        ("RCS Valombre ", "B 417 556 789", "NR_REJESTROWY"),
        ("Registered in Scotland no. ", "SC417556", "NR_REJESTROWY"),
        ("Legitymuje się dowodem ", "CDK5482173", "DOWOD"),
        ("née le ", "16/03/1986", "DATA_URODZENIA"),
        ("nato il ", "14 marzo 1982", "DATA_URODZENIA"),
        ("Fecha de nacimiento: ", "7 de mayo de 1990", "DATA_URODZENIA"),
        ("Datum narození: ", "12. 7. 1983", "DATA_URODZENIA"),
        ("geboortedatum ", "02-11-1995", "DATA_URODZENIA"),
        ("Portable : ", "06 39 98 47 12", "TELEFON"),
        ("Targa ", "FK 482 RT", "REJESTRACJA"),
        ("Matrícula del camión: ", "4827 KLM", "REJESTRACJA"),
    ],
)
def test_a_number_or_a_date_of_another_country_is_masked_whole(label, number, token):
    assert masked(f"{label}{number}; pilne") == f"{label}<{token}_1>; pilne"


def test_the_number_of_social_insurance_is_still_a_pesel():
    text = "numer ubezpieczenia społecznego: 85041212345"
    assert masked(text) == "numer ubezpieczenia społecznego: <PESEL_1>"


@pytest.mark.parametrize(
    "address",
    [
        "14 bis, av. des Tilleuls, 75999 Montfleur",
        "7 pl. du Marché, F-33997 Clairval",
        "BP 417, 69998 Saint-Aubin",
        "Avda. de la Paz s/n, 28999 Villaflor",
        "Calle de los Tilos nº 12, piso 3, 28999 Villaflor",
        "V.le dei Tigli 14/A, 20199 Montefiore",
        "P.zza Aurora 3, int. 4, 50198 Pontelungo",
        "Tulpstraat 12-III, 1099AB Bloemdorp",
        "nám. Svobody 3, 110 99 Květnov",
        "Lindevej 12, 2. tv., 2199 Lindby",
        "Koivukatu 12 A 4, 00198 Koivula",
        "R. do Moinho, nº 8, 4198-321 Ribeiral",
        "Str. Teiului nr. 12, bl. A3, sc. 2, ap. 14, 012399 Floreni",
        "Liepų g. 12-3, LT-01199 Liepkalnis",
        "вул. Липова 12, 79999 Липівка",
        "Krautfeld 27, 04177 Krautfeld",
        "skr. poczt. 58, 22-100 Karlino",
        "Rynek 16, 22-100 Karlino",
    ],
)
def test_a_shortened_address_is_masked_whole(address):
    assert masked(address) == "<ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>"


def test_of_a_house_number_alone_the_postcode_and_the_town_are_masked():
    """The number stays: masked, "12" would be masked in every price of the conversation."""
    assert masked("nr 12, 28995 Olmeda") == "nr 12, <KOD_POCZTOWY_1> <MIEJSCE_1>"
    assert masked("Adres: 12, 28995 Olmeda") == "Adres: 12, <KOD_POCZTOWY_1> <MIEJSCE_1>"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "DREWOLUX\nul. Wiązowa 14, 05-999 Zalesie\nNIP 5250007738",
            "<FIRMA_1>\n<ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>\nNIP <NIP_1>",
        ),
        (
            "Szkutnia | ul. Rybacka 9 | 11-999 Jeziorany | NIP 5250007738",
            "<FIRMA_1> | <ADRES_1> | <KOD_POCZTOWY_1> <MIEJSCE_1> | NIP <NIP_1>",
        ),
        (
            "Sprzedawca: Tartak Sosenka, ul. Leśna 4, 11-998 Borki, NIP 5250007738",
            "Sprzedawca: <FIRMA_1>, <ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>, NIP <NIP_1>",
        ),
        ("Biuro Rachunkowe Liczydełko", "<FIRMA_1>"),
        (
            "Lp;Kontrahent;NIP\n1;Hurtownia Kasztan;5250007738",
            "Lp;Kontrahent;NIP\n1;<FIRMA_1>;<NIP_1>",
        ),
        (
            "Sprzedawca | Nabywca\nKuźnia Podkowa | Browar Chmielik\n"
            "NIP 5250007738 | NIP 5250007738",
            "Sprzedawca | Nabywca\n<FIRMA_1> | <FIRMA_2>\nNIP <NIP_1> | NIP <NIP_1>",
        ),
        (
            "nazwa;ulica;kod;miasto;vat\nRava Oy;Via dei Mille 7/B;41037;Lindby;FI27418394",
            "nazwa;ulica;kod;miasto;vat\n<FIRMA_1>;<ADRES_1>;<KOD_POCZTOWY_1>;<MIEJSCE_1>;<NR_PODATKOWY_1>",
        ),
        (
            "Bedrijf: Wetering Schilderwerken, KvK 68294175",
            "Bedrijf: <FIRMA_1>, KvK <NR_REJESTROWY_1>",
        ),
        ("Directors: P. Oakley, R. Lindman", "Directors: <OSOBA_1>, <OSOBA_2>"),
        (
            "Geschäftsführer: Dieter Krautwurst, Sitz Krautfeld",
            "Geschäftsführer: <OSOBA_1>, Sitz Krautfeld",
        ),
        ("Jméno: Vojtěch Hrdlička", "Jméno: <OSOBA_1>"),
        ("Élodie Marchandeau, née à Lyon", "Élodie Marchandeau, née à Lyon"),
        (
            "Joris van Wetering, geboortedatum 02-11-1995",
            "<OSOBA_1>, geboortedatum <DATA_URODZENIA_1>",
        ),
        ("zam. Dąbrówka Stara 96-321", "zam. <MIEJSCE_1> <KOD_POCZTOWY_1>"),
        ("Adres: Krautweg 7b/12", "Adres: <ADRES_1>"),
    ],
)
def test_firms_and_people_of_paperwork_are_masked(text, expected):
    assert masked(text) == expected


def test_the_end_of_a_domain_is_no_square():
    """ "pl" of an e-mail over "NIP 113 ..." was read as "plac" and the word "NIP" was masked."""
    text = "biuro@kasztan.com.pl\nNIP 525 000 77 38, tel. 22 555 01 77"
    assert masked(text) == "<EMAIL_1>\nNIP <NIP_1>, tel. <TELEFON_1>"
    assert masked("Karlino.pl. Wolności 5") == "Karlino.<ADRES_1>"


def test_plates_given_in_an_answer_are_masked():
    text = "[14:02] A: podaj blachy\n[14:03] B: TKI 4K82J, TKI 72918 i ten PO 7HK31"
    assert masked(text) == (
        "[14:02] A: podaj blachy\n[14:03] B: <REJESTRACJA_1>, <REJESTRACJA_2> i ten <REJESTRACJA_3>"
    )
    assert masked("podaj kody\nTKI 4K82J, moduł") == "podaj kody\nTKI 4K82J, moduł"


@pytest.mark.parametrize("rule", RULES, ids=lambda rule: rule[2][:40])
def test_every_match_of_a_rule_holds_one_of_its_words(rule):
    """The first look never stops a text its rule finds something in."""
    assert _proved(re.compile(rule[2]), tuple(word.lower() for word in rule[1]))


@pytest.mark.parametrize("rule", [r for r in RULES if any(w != w.lower() for w in r[1])])
def test_a_word_in_capitals_stands_in_every_match_as_it_is(rule):
    """Such a word is looked for as written, so a match in other letters would be left out."""
    los = random.Random(65)  # noqa: S311
    tree = re._parser.parse(re.compile(rule[2]).pattern, re.compile(rule[2]).flags)
    matched = 0
    for _ in range(4000):
        text = f" {wydajnosc._przyklad(tree, los, [])} "
        if re.search(rule[2], text) is not None:
            matched += 1
            assert any(w.lower() in text.lower() if not w.isupper() else w in text for w in rule[1])
        if matched == 150:
            break
    assert matched >= 5, "the examples have to match for this to say anything"


@pytest.mark.parametrize("rule", [r for r in RULES if r[4]], ids=lambda rule: rule[2][:40])
def test_every_match_of_a_rule_holds_its_shape(rule):
    los = random.Random(65)  # noqa: S311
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
        "12345 Ab ",
        "av. des Ab ",
        "Ab 12, ",
        "C/ de la Ab 12, 3º B ",
        "zezwolenie na pobyt ",
        "nato il 14 ",
        "TKI 72918, ",
        "Directors: ",
        "Ola: TKI 72918\n",
        "KASZTAN\n05-999 Ab\nNIP 5250007738\n",
        "Ab;05-999 Ab;NIP 5250007738\n",
        "s/n Ab ",
        "zam. Ab ",
        "RCS Ab ",
    ],
)
def test_the_rules_are_read_in_linear_time(piece):
    guards = [g for g in default_guards(with_ner=False) if g.name in ("company_pl", "intl")]

    def seconds(size: int) -> float:
        text = piece * (size // len(piece))
        best = 9.0
        for _ in range(3):
            start = time.perf_counter()
            list(_personal_numbers.read(text, ALL, RULES))
            list(_plates.plates(text, ALL))
            list(_shortened_addresses.shortened_addresses(text))
            for guard in guards:
                guard.detect(text, ALL)
            best = min(best, time.perf_counter() - start)
        return best

    assert seconds(16_000) < 8 * seconds(4_000) + 0.02
