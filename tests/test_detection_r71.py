"""R71: numbers after a label in more of the ways people write them, and rows of uneven length.

Every rule stands beside the text it must leave alone. All the data is invented.
"""

import json
import re
import sys
import time

import pytest

from polanon import Anonymizer, MaskedTurn, default_guards
from polanon.guards.recognizers_pl import RegexGuard

RULES_ONLY = Anonymizer(default_guards(with_ner=False))
CUSTOMER, CONTRACT = "<NR_KLIENTA_1>", "<NR_UMOWY_1>"


def masked(text: str) -> str:
    result = RULES_ONLY.anonymize_sync(text)
    assert RULES_ONLY.restore(result.anonymized, result.mapping) == text
    return result.anonymized


# ---------- A255: numbers after a label ----------


@pytest.mark.parametrize(
    "label",
    [
        "Moja umowa ma numer ",
        "Polisa nosi nr ",
        "Umowie nadano numer ",
        "Umowa została zarejestrowana pod numerem ",
        "umowa o świadczenie usług telekomunikacyjnych nr ",
        "umowa o świadczenie usług drogą elektroniczną nr ",
        "Umowa kompleksowa dostarczania paliwa gazowego nr ",
        "umowa o roboty budowlane nr ",
        "polisa mieszkaniowa seria AB numer ",
        "nr ubezpieczenia ",
        "The policy has number ",
    ],
)
def test_a255_a_contract_is_masked_in_the_words_of_a_sentence(label):
    assert masked(f"{label}4471229018, pilne") == f"{label}{CONTRACT}, pilne"


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("Klient (nr ", ") prosi"),
        ("Pacjentka (ID: ", ") prosi"),
        ("Abonent [numer ", "] prosi"),
        ("Klient ma numer ", " od maja"),
        ("Jestem klientem, numer ", " od maja"),
        ("kod klienta: ", " od maja"),
        ("Kod klienta ", " od maja"),
        ("symbol klienta: ", " od maja"),
        ("Customer (no. ", ") called"),
        ("customer code: ", " is new"),
        ("our customer ref. ", " is new"),
    ],
)
def test_a255_a_customer_is_masked_in_brackets_and_by_a_code(before, after):
    assert masked(f"{before}88120034{after}") == f"{before}{CUSTOMER}{after}"


def test_a255_the_number_of_a_named_customer_is_masked():
    assert masked("Klient Zyta Lis (nr 88120034)") == f"Klient <OSOBA_1> (nr {CUSTOMER})"


@pytest.mark.parametrize(
    "number", ["12345 678", "881 200 34", "88 12 00 34", "123 45 67", "700123 45", "44712 29018"]
)
def test_a255_a_number_in_uneven_groups_is_masked_whole(number):
    assert masked(f"Nr klienta {number}, pilne") == f"Nr klienta {CUSTOMER}, pilne"


@pytest.mark.parametrize(
    "rest",
    [
        " 678 zł",
        " 100 sztuk",
        " 14 faktur",
        " 15 maja",
        " 230 V",
        " 12:30",
        " 10.05.2026",
        " 12 A",
        " 50%",
    ],
)
def test_a255_what_is_counted_after_a_number_is_no_part_of_it(rest):
    assert masked(f"Nr klienta 88120{rest}") == f"Nr klienta {CUSTOMER}{rest}"


def test_a255_a_phone_after_a_number_keeps_its_type():
    assert masked("Nr klienta 12345 600 700 800") == f"Nr klienta {CUSTOMER} <TELEFON_1>"
    assert masked("Klient (nr 600 700 800)") == "Klient (nr <TELEFON_1>)"
    assert masked("Klient ma numer 600700800") == "Klient ma numer <TELEFON_1>"


def test_a255_a_social_insurance_number_stays_a_pesel():
    assert masked("numer ubezpieczenia 50810112354") == "numer ubezpieczenia <PESEL_1>"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("umowy nr 44712 oraz 44713", "umowy nr <NR_UMOWY_1> oraz <NR_UMOWY_2>"),
        (
            "Klienci nr 88120, 88121 i 88122",
            "Klienci nr <NR_KLIENTA_1>, <NR_KLIENTA_2> i <NR_KLIENTA_3>",
        ),
        ("umowy nr 44712 i 12000 zł kaucji", "umowy nr <NR_UMOWY_1> i 12000 zł kaucji"),
        ("umowy nr 44712 i 12000 sztuk", "umowy nr <NR_UMOWY_1> i 12000 sztuk"),
        ("umowy nr 44712 i 120456 kopert", "umowy nr <NR_UMOWY_1> i 120456 kopert"),
        ("umowy nr 44712 i 2024", "umowy nr <NR_UMOWY_1> i 2024"),
        ("umowy nr 44712 oraz faktury 44713", "umowy nr <NR_UMOWY_1> oraz faktury 44713"),
    ],
)
def test_a255_every_number_of_a_list_is_masked_and_nothing_else(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Umowa ma 12000 znaków",
        "Umowa ma numer strony 12045",
        "Umowa ma numer 3",
        "Umowa dotyczy pokoju nr 12045",
        "umowa o świadczenie usług w lokalu nr 12045",
        "Umowa jest, a faktura ma numer 12045678",
        "Klient (nr zamówienia 12045678)",
        "Klient (nr 1) prosi",
        "Klient (nr 2024/2025)",
        "Klient kupił produkt nr 12045678",
        "Pacjent ma numer pokoju 12045",
        "Client (id 12045) disconnected",
        "kod produktu: 88120034",
        "kod błędu klienta: 50012",
        "kod klienta: 12045 linii",
        "customer code: 12045 lines",
        "nr sprawy 12 05 2026",
    ],
)
def test_a255_ordinary_numbers_stay_readable(text):
    assert masked(text) == text


def test_a255_a_code_is_read_under_its_key():
    turn = MaskedTurn(RULES_ONLY)
    assert turn.mask_data({"kod_klienta": 88120034}) == {"kod_klienta": CUSTOMER}
    assert turn.mask_data({"kod_produktu": 88120035}) == {"kod_produktu": 88120035}


@pytest.mark.parametrize(
    "text",
    [
        '{"nr_ubezpieczenia": "4471229018"}',
        '{"numerUbezpieczenia": 4471229018}',
        "numer_ubezpieczenia;kwota\n4471229018;15",
    ],
)
def test_a384_an_insurance_number_is_read_under_its_key_with_no_other_field(text):
    """The first look at the names of fields did not know it, so only a turn masked it."""
    assert masked(text) == text.replace("4471229018", CONTRACT)


@pytest.mark.parametrize("piece", ["umowa o usług ", "12 ", "12345 ", "Klient A", "44712, "])
def test_a255_the_rules_are_read_in_linear_time(piece):
    # The clock of a process ticks every 16 ms on Windows, so a short run read as no time at all.
    clock = time.perf_counter if sys.platform == "win32" else time.process_time

    def seconds(times):
        text = "umowa nr " + piece * times
        runs = []
        for _ in range(3):
            started = clock()
            RegexGuard().detect(text, {"CONTRACT_NUMBER", "CUSTOMER_NUMBER"})
            runs.append(clock() - started)
        return min(runs)

    assert seconds(8_000) < 16 * seconds(1_000) + 0.05


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("UPDATE t SET nazwisko = 'A", "b' WHERE id = 1;"),
        ("last_name = 'Kowalski", "'"),
        ("Z poważaniem", "Jan Kowalski"),
        ("", ""),
    ],
)
@pytest.mark.parametrize("blank", [" ", "\t", "\u00a0"])
def test_a_long_run_of_blanks_is_read_in_linear_time(before, after, blank):
    """Two rules tried the whole run from each of its characters: 20 000 spaces took 37 seconds."""
    clock = time.perf_counter if sys.platform == "win32" else time.process_time

    def seconds(times):
        text = before + blank * times + after
        runs = []
        for _ in range(3):
            started = clock()
            RULES_ONLY.anonymize_sync(text)
            runs.append(clock() - started)
        return min(runs)

    assert seconds(16_000) < 16 * seconds(2_000) + 0.05


def test_a_title_after_a_surname_in_its_field_is_still_left_out():
    assert masked("UPDATE t SET nazwisko = 'Żółw  jun.' WHERE id = 1;") == (
        "UPDATE t SET nazwisko = '<OSOBA_1>  jun.' WHERE id = 1;"
    )
    assert masked('{"nazwisko": "Żółw, dr"}') == '{"nazwisko": "<OSOBA_1>, dr"}'


# ---------- A260 and A377: rows that are not as long as their headings ----------

HEADINGS = "imie;nazwisko;miasto"
FILLED = "<OSOBA_1>;<OSOBA_2>;<MIEJSCE_1>"


@pytest.mark.parametrize("separator", [";", ",", "|", "\t"])
@pytest.mark.parametrize(
    ("heading_end", "row_end"), [("", ";"), ("", ";;;"), (";", ""), (";", ";;")]
)
def test_a260_empty_cells_at_the_end_do_not_stop_the_columns(separator, heading_end, row_end):
    text = f"{HEADINGS}{heading_end}\nZyta;Żółw;Karlino{row_end}\nZyta;Pstrąg;Karlino{row_end}"
    out = masked(text.replace(";", separator))
    assert re.search("Zyta|Żółw|Pstrąg|Karlino", out) is None
    assert out.splitlines()[0] == (HEADINGS + heading_end).replace(";", separator)


def test_a260_the_row_of_the_finding_is_masked():
    text = "imie;nazwisko;pesel;miasto\nSzczepan;Żółw;50810112354;Karlino;"
    assert masked(text) == (
        "imie;nazwisko;pesel;miasto\n<OSOBA_1>;<OSOBA_2>;<PESEL_1>;<MIEJSCE_1>;"
    )


@pytest.mark.parametrize("row_end", ["", ";uwaga", ";a;b"])
def test_a377_a_short_or_a_long_row_is_read_from_its_left(row_end):
    headings = HEADINGS if row_end else f"{HEADINGS};uwagi"
    assert masked(f"{headings}\nZyta;Żółw;Karlino{row_end}") == f"{headings}\n{FILLED}{row_end}"


def test_a377_one_uneven_row_with_commas_does_not_leave_the_rest_unread():
    text = "imie,nazwisko,miasto\nZyta,Lis,Radom\nEwald,Żółw,Karlino,x\nJan,Pstrąg,Lipiany"
    assert re.search("Żółw|Karlino|Pstrąg|Lipiany", masked(text)) is None


def test_a377_a_sentence_under_a_table_with_commas_is_no_row_of_it():
    end = "Dalej, Razem, Osobno, Potem\nDalej, Razem, Osobno"
    out = masked(f"imie,nazwisko,miasto\nZyta,Lis,Radom\n{end}")
    assert out.endswith(end)


def test_a377_a_row_of_html_under_a_cell_spanning_rows_is_not_read_from_its_left():
    head = "<tr><th>dzial</th><th>nazwisko</th><th>stanowisko</th></tr>"
    first = "<tr><td rowspan=2>Kadry</td><td>Lis</td><td>Kierownik</td></tr>"
    out = masked(f"<table>{head}{first}<tr><td>Pstrąg</td><td>Kierownik</td></tr></table>")
    assert out.count("Kierownik") == 2


def test_a260_a_list_of_fields_with_a_separator_at_the_end_is_no_table_of_columns():
    assert masked("Nazwisko;Żółw;\nMiasto;Karlino;") == ("Nazwisko;<OSOBA_1>;\nMiasto;<MIEJSCE_1>;")


@pytest.mark.parametrize(
    "after", [", jun.", " sen.", " (jun.)", ", dr", ", dr hab.", ", lek. med.", " mł.", ","]
)
def test_a260_what_follows_a_surname_in_its_cell_does_not_hide_it(after):
    assert masked(f"nazwisko;miasto\nŻółw{after};Ryn") == (
        f"nazwisko;miasto\n<OSOBA_1>{after};<MIEJSCE_1>"
    )
    assert json.loads(masked(json.dumps({"nazwisko": f"Żółw{after}"}, ensure_ascii=False))) == {
        "nazwisko": f"<OSOBA_1>{after}"
    }


@pytest.mark.parametrize("value", ["Pole, max 50 znaków", "wymagane, jun.", "Podaj, dr"])
def test_a260_a_remark_in_a_field_for_a_surname_stays(value):
    assert masked(f"nazwisko;uwagi\n{value};brak") == f"nazwisko;uwagi\n{value};brak"


def test_a108_headings_with_a_space_after_a_comma_are_three_names_at_least():
    assert re.search("Żółw|Karlino", masked("nazwisko, imie, miasto\nŻółw, Zyta, Karlino")) is None
    assert masked("Miasto, telefon\nKarlino, jutro") == "Miasto, telefon\nKarlino, jutro"
