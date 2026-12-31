"""Values that only the name of their field or an inflected label tells apart: R18 of the audit.

Every group is one finding of docs/audyt/ZNALEZISKA.md, with the texts that must stay readable next
to those that must not. All data is made up; the PESEL belongs to nobody, being born in 2199.
"""

import csv
import io
import json
import time

import pytest

from polanon import Anonymizer, MaskedTurn, default_guards
from polanon.guards.names_pl import PersonNameGuard, surname_forms

RULES = Anonymizer(default_guards(with_ner=False))

PESEL = "99451501236"  # the last digit is wrong on purpose
VALID_PESEL = "99451501235"


def masked(text: str) -> str:
    result = RULES.anonymize_sync(text)
    assert Anonymizer.restore(result.anonymized, result.mapping) == text
    return result.anonymized


# ---------- A12: the label in JSON, key=value, CSV, a table, or with a word after it ----------

LABELLED = {
    "PESEL": ("PESEL", "pesel", PESEL),
    "NIP": ("NIP", "nip", "0000123450"),
    "KRS": ("KRS", "krs", "0000123456"),
    "account": ("Nr konta", "iban", "11999999990000000012345678"),
    "card": ("Nr karty", "nr_karty", "4111111111111112"),
    "ID card": ("Dowód osobisty", "dowod", "ABC123456"),
    "plate": ("Nr rej.", "nr_rej", "WX12345"),
    "street": ("Ulica", "ulica", "Lipowa 5"),
    "password": ("Hasło", "haslo", "Zima2026!"),
    "surname": ("Nazwisko", "nazwisko", "Bździągwa"),
    "birth date": ("Data urodzenia", "data_urodzenia", "12.03.1985"),
}
WRITTEN = {
    "whose": "{label} klienta: {value}",
    "json": '{{"{key}": "{value}"}}',
    "assigned": "{key}={value}",
    "quoted": "{key}='{value}'",
    "csv pair": "{label};{value}",
    "table row": "| {label} | {value} |",
    "tab": "{label}\t{value}",
}


@pytest.mark.parametrize("written", WRITTEN)
@pytest.mark.parametrize("kind", LABELLED)
def test_a12_a_value_is_read_under_its_label_however_data_writes_it(kind, written):
    label, key, value = LABELLED[kind]
    assert value not in masked(WRITTEN[written].format(label=label, key=key, value=value))


@pytest.mark.parametrize(
    "text",
    [
        "PESEL składa się z 11 cyfr, a NIP z 10.",
        "NIP i numer zamówienia: 1234567890",
        '{"properties": {"city": {"type": "string"}, "lastName": {"type": "string"}}}',
        '"city": null, "street": "string"',
        "city = City.objects.get(id=3)",
        "last_name = Column(String(50))",
        "city_id=12345, street_type=Avenue",
        "| Nazwisko | Stanowisko |",
        "| Hasło | Opis |",
        "Hasło;Znaczenie\nkot;zwierzę\npies;zwierzę",
        "KRS to rejestr; 12345 wpisów",
        "Podaj miasto, ulicę\nRazem, osobno",
        "Ulica handlowa nr 1 w rankingu.",
    ],
)
def test_a12_a_name_of_a_field_without_a_value_hides_nothing(text):
    assert masked(text) == text


def test_a12_a_turn_reads_each_value_of_a_record_under_its_key():
    record = {
        "lastName": "Żółw", "city": "Radom", "street": "Lipowa 5", "krs": "0000123456",
        "nr_rej": "WX12345", "dowod": "ABC123456", "pesel": PESEL, "nip": "0000123450",
    }  # fmt: skip
    turn = MaskedTurn(RULES)
    sent = turn.mask_data(record)
    assert [key for key, value in record.items() if value in json.dumps(sent)] == []
    assert turn.restore_data(sent) == record
    tool = {"role": "tool", "tool_call_id": "1", "content": json.dumps(record)}
    content = json.loads(MaskedTurn(RULES).mask_messages([tool])[0]["content"])
    assert [key for key, value in record.items() if content[key] == value] == []


def test_a12_a_column_of_a_csv_file_is_read_under_its_heading_until_the_next_one():
    rows = [["Lp.", "nazwisko", "miasto"], ["1", "Żółw", "Radom"], ["2", "Bździągwa", "Łódź"]]
    for delimiter in ";,\t":
        file = io.StringIO()
        csv.writer(file, delimiter=delimiter, lineterminator="\n").writerows(rows)
        found = masked(file.getvalue())
        assert [cell for row in rows[1:] for cell in row[1:] if cell in found] == []
        assert found.startswith(delimiter.join(rows[0]))
    two = "nazwisko;kwota\nŻółw;100\nmiasto;kwota\nBiałe;200"
    assert "Żółw" not in masked(two)


# ---------- A13: a surname in a field of its own ----------


@pytest.mark.parametrize("surname", ["Żółw", "Kowalski", "Nowak", "Marzec", "Noga", "Nowak-Lis"])
@pytest.mark.parametrize(
    "text",
    [
        '{{"imie": "Szczepan", "nazwisko": "{}"}}',
        '{{"firstName":"Szczepan","lastName":"{}"}}',
        "imie;nazwisko;kwota\nSzczepan;{};100",
        "| Imię | Nazwisko |\n|---|---|\n| Szczepan | {} |",
        "Imię: Szczepan\nNazwisko: {}",
        'Klient(imie="Szczepan", nazwisko="{}")',
        "Nazwisko: {} PESEL: brak",
    ],
)
def test_a13_a_surname_in_its_own_field_is_masked(text, surname):
    assert surname not in masked(text.format(surname))


@pytest.mark.parametrize(
    "text",
    ["Nazwisko: pole wymagane", "Nazwisko: Brak", "Nazwisko: Proszę podać", "surname = None"],
)
def test_a13_a_remark_in_the_field_is_no_surname(text):
    assert masked(text) == text


# ---------- A10: a birth date after an inflected or a distant label ----------


@pytest.mark.parametrize(
    ("text", "date"),
    [
        ("urodzonego 12.03.1985 r.", "12.03.1985"),
        ("urodzoną 12.03.1985", "12.03.1985"),
        ("urodzonym 12 marca 1985 r.", "12 marca 1985"),
        ("Urodziła się 12 marca 1985 roku.", "12 marca 1985"),
        ("Data i miejsce urodzenia: 12.03.1985, Radom", "12.03.1985"),
        ("Miejsce i data urodzenia: Radom, 12.03.1985", "12.03.1985"),
        ("urodzony w Radomiu 12.03.1985", "12.03.1985"),
        ("DATA URODZENIA: 12 MARCA 1985", "12 MARCA 1985"),
        ("data urodzenia: 12.03.85", "12.03.85"),
        ("data urodzenia: 12 III 1985", "12 III 1985"),
        ("data urodzenia: 1985/03/12", "1985/03/12"),
        ("data urodzenia pacjenta (dd.mm.rrrr): 12.03.1985", "12.03.1985"),
        ("ur. dn. 12.03.1985", "12.03.1985"),
        ("| Data urodzenia | 12.03.1985 |", "12.03.1985"),
        ("imie;data_ur\nSzczepan;12.03.1985", "12.03.1985"),
    ],
)
def test_a10_a_birth_date_is_masked_after_every_form_of_its_label(text, date):
    assert date not in masked(text)


@pytest.mark.parametrize(
    "text",
    [
        "Data urodzenia nie jest wymagana, umowa z 12.03.2020.",
        "Urodził się pomysł, spotkanie 12.03.2026 o 10.",
        "Termin wydania dowodu to 12.03.2026.",
        "Imię i data urodzenia\nRadom 12.03.2026",
        "Wersja 10.12.24 i sekcja 1985/03/12",
    ],
)
def test_a10_another_date_stays_readable(text):
    assert masked(text) == text


# ---------- A16: an address after a wider label or its town, in lowercase, in a block ----------


@pytest.mark.parametrize(
    ("text", "hidden"),
    [
        ("Adres zamieszkania: Lipowa 5, Radom", "Lipowa 5"),
        ("Adres korespondencyjny: Lipowa 5", "Lipowa 5"),
        ("Adres do korespondencji: Lipowa 5", "Lipowa 5"),
        ("Adres: 26-600 Radom, Lipowa 5", "Lipowa 5"),
        ("zamieszkały w Radomiu przy Lipowej 5", "Lipowej 5"),
        ("mieszkam na Lipowej 5 m. 3", "Lipowej 5 m. 3"),
        ("mieszkam przy ul. lipowej 5 m 3", "lipowej 5 m 3"),
        ("os. Kolorowe bl. 3 m. 5", "Kolorowe bl. 3 m. 5"),
        ("ul. Lipowa 5 mieszkania 7", "5 mieszkania 7"),
    ],
)
def test_a16_an_address_is_masked_with_its_number(text, hidden):
    spans = RULES.anonymize_sync(text).spans
    start = text.index(hidden)
    covered = {i for span in spans for i in range(span.start, span.end)}
    assert set(range(start, start + len(hidden))) <= covered


@pytest.mark.parametrize(
    "text",
    [
        "ulica ma 5 domów",
        "na ulicy stoi 5 osób",
        "na ul. mieszka 5 osób",
        "mieszkam w bloku 5 lat",
        "Adres strony: Windows 11",
        "os. niepełnosprawne 5",
    ],
)
def test_a16_a_sentence_about_a_street_is_no_address(text):
    assert masked(text) == text


# ---------- A11: an ID card and a passport ----------


@pytest.mark.parametrize(
    ("text", "digits"),
    [
        ("legitymujący się dowodem osobistym serii ABC nr 123456", "123456"),
        ("dowód osobisty: seria ABC, numer 123456", "123456"),
        ("dowodem osobistym o numerze ABC 123456", "123456"),
        ("dowód osobisty nr ABC-123456", "123456"),
        ("dow. os. ABC123456", "123456"),
        ("paszport EH-1234567", "1234567"),
        ("paszportem serii EH nr 1234567", "1234567"),
    ],
)
def test_a11_a_document_number_is_masked_with_its_series(text, digits):
    found = masked(text)
    assert digits not in found
    assert "ABC" not in found
    assert "EH" not in found


@pytest.mark.parametrize(
    "text",
    [
        "Kod ABC-123456 to numer produktu.",
        "Produkt EH-1234567 w magazynie.",
        "obligacje ABC nr 123456",
        "Dowód: faktura nr 123456",
    ],
)
def test_a11_a_product_code_is_no_document(text):
    assert masked(text) == text


# ---------- A143: a heading that is wrapped, merged or alone in its table ----------


@pytest.mark.parametrize(
    "text",
    [
        "Lp.\tData\nurodzenia\n1\t2001-01-01\n2\t1985-03-12",
        "Lp.\tNr\numowy\tData\r\nurodzenia\n1\t7/24\t2001-01-01\n2\t8/24\t1985-03-12",
        "Data urodzenia\ndziecka\tmatki\n2001-01-01\t1985-03-12\n2002-02-02\t1985-03-12",
        "Lp.\tData urodzenia\t\n\tdziecka\tmatki\n1\t2001-01-01\t1985-03-12",
        "Data urodzenia\n2001-01-01\n2002-02-02\n1985-03-12",
    ],
)
def test_a143_every_date_under_the_heading_is_masked(text):
    found = masked(text)
    assert "1985-03-12" not in found
    assert "2001-01-01" not in found


def test_a143_dates_of_another_column_stay():
    text = "Data urodzenia\t\tData umowy\ndziecka\tmatki\t\n2001-01-01\t1985-03-12\t2024-05-06"
    assert "2024-05-06" in masked(text)
    alone = "Data umowy\n2001-01-01\n1985-03-12"
    assert masked(alone) == alone


# ---------- A17, A18: the cases of a surname, and capitals ----------


@pytest.mark.parametrize(
    ("surname", "forms"),
    [
        ("Dąb", {"Dęba", "Dębowi", "Dębem"}),
        ("Gołąb", {"Gołębia", "Gołębiowi", "Gołębiem", "Gołębiu"}),
        ("Marzec", {"Marca", "Marcowi", "Marcem", "Marcu"}),
        ("Kwiecień", {"Kwietnia", "Kwietniowi", "Kwietniem", "Kwietniu"}),
        ("Biały", {"Białego", "Białemu"}),
        ("Linde", {"Lindego", "Lindemu", "Lindem"}),
        ("Gwóźdź", {"Gwoździa", "Gwoździowi"}),
    ],
)
def test_a17_a_surname_is_masked_in_the_cases_its_stem_changes_in(surname, forms):
    assert forms <= set(surname_forms(surname))
    for form in forms:
        assert form not in masked(f"Podpisał Szczepan {surname}. Potem {form} nie zastano.")


@pytest.mark.parametrize(
    ("text", "person"),
    [
        ("UMOWA DLA SZCZEPANA ŻÓŁWIA Z RADOMIA", "SZCZEPANA ŻÓŁWIA"),
        ("ROZMAWIANO Z SZCZEPANEM GOŁĘBIEM O UMOWIE", "SZCZEPANEM GOŁĘBIEM"),
        ("KOPIĘ WYSŁANO SZCZEPANOWI SROCE POCZTĄ", "SZCZEPANOWI SROCE"),
        ("POPROSZONO SZCZEPANA BIAŁEGO O PODPIS", "SZCZEPANA BIAŁEGO"),
        ("WCZORAJ SZCZEPAN ŻÓŁW ODEBRAŁ KLUCZE", "SZCZEPAN ŻÓŁW"),
    ],
)
def test_a18_a_surname_in_capitals_is_masked_in_every_case(text, person):
    spans = PersonNameGuard().detect(text, {"PERSON"})
    assert [text[span.start : span.end] for span in spans] == [person]


@pytest.mark.parametrize(
    ("text", "person"),
    [
        ("ANNA PROSI O FAKTURĘ", "ANNA"),
        ("DLA JANA FAKTURA NR 5", "JANA"),
        ("WYŚLIJ JANOWI UMOWĘ I ANEKS", "JANOWI"),
        ("OD JANA PRZYSZŁA PACZKA", "JANA"),
        ("PAWEŁ TERAZ PRACUJE ZDALNIE", "PAWEŁ"),
        ("SPRAWDŹ Z ANNĄ STAN KASY", "ANNĄ"),
        ("wyślij Kasi PDF z umową", "Kasi"),
    ],
)
def test_a18_a_word_after_a_first_name_in_capitals_stays(text, person):
    spans = PersonNameGuard().detect(text, {"PERSON"})
    assert [text[span.start : span.end] for span in spans] == [person]


# ---------- A14: groups apart by a dot, a slash, a dash, a tab or a line break ----------

GROUPED = {
    "PESEL": ("PESEL: ", [VALID_PESEL[:6], VALID_PESEL[6:]]),
    "NIP": ("NIP: ", ["000", "012", "34", "58"]),
    "account": ("Konto: ", ["57", "9999", "9999", "0000", "0000", "1234", "5678"]),
    "card": ("Nr karty: ", ["4111", "1111", "1111", "1111"]),
    "phone": ("Tel.: ", ["601", "234", "567"]),
}


@pytest.mark.parametrize("gap", ["\u2014", ".", "/", "  ", "\t", "\n", " \n", "\n  "])
@pytest.mark.parametrize("kind", GROUPED)
def test_a14_a_labelled_number_is_masked_whatever_parts_its_groups(kind, gap):
    label, groups = GROUPED[kind]
    result = RULES.anonymize_sync(label + gap.join(groups))
    assert (result.spans[0].start, result.spans[0].end) == (len(label), len(result.original))
    assert len(result.spans) == 1


@pytest.mark.parametrize("number", ["601.234.567", "22/123-45-67", "022 123 45 67"])
def test_a14_a_phone_grouped_as_only_phones_are_needs_no_label(number):
    assert number not in masked(f"Biuro {number}.")


@pytest.mark.parametrize(
    "text",
    [
        "Budżet 601.234.567 zł",
        "Kwota 512.345.678 EUR",
        "Wskaźnik 22/123 w tabeli",
        "PESEL: 12.03.2024/11/05",
        "strony 5\u20147",
    ],
)
def test_a14_an_amount_a_date_or_a_range_stays(text):
    assert masked(text) == text


# ---------- A15: a value glued to a word with "_" or a letter ----------


@pytest.mark.parametrize(
    "value",
    ["PL57999999990000000012345678", "57999999990000000012345678", "10.1.2.3", "ABC412345"],
)
def test_a15_a_value_glued_to_a_word_is_masked(value):
    assert value not in masked(f"plik_{value}_v2")
    assert value not in masked(f"Oto {value}zł")


def test_a15_an_address_in_a_file_name_is_masked_and_a_version_is_not():
    assert "Lipowa 5" not in masked("plik_ul. Lipowa 5_v2")
    assert masked("wersja 1.2.3.4rc1") == "wersja 1.2.3.4rc1"


# ---------- A21: keys and passwords ----------


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("pass: Zima2026!", "Zima2026!"),
        ("Hasło do poczty to Zima2026!", "Zima2026!"),
        ("hasło brzmi Zima2026!", "Zima2026!"),
        ("curl -u admin:Zima2026! http://x.example", "Zima2026!"),
        ("npm_" + "aB3" * 12, "aB3" * 12),
        ("hf_" + "aB3" * 11, "aB3" * 11),
        ("ASIA" + "ABCD" * 4, "ABCD" * 4),
        ("AccountKey=" + "abcd1234" * 4 + "==;", "abcd1234" * 4),
        ("kod BLIK: 123456", "123456"),
    ],
)
def test_a21_a_key_or_a_password_is_masked(text, secret):
    assert secret not in masked(text)


@pytest.mark.parametrize(
    "text",
    [
        "Hasło do poczty to podstawa bezpieczeństwa.",
        "hasło jest wymagane od 2026-05-31",
        "Pass: 12 tests, fail: 0",
        "BLIK 123456 zł",
        'curl -u "$USER:$PASS" https://x.example',
        "npm_config_registry i hf_hub_download",
    ],
)
def test_a21_a_sentence_about_a_password_stays(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    "text",
    [
        '"miasto" ' * 1_000,
        "nazwisko;" * 1_500,
        "Data urodzenia\t" * 500 + "\n" + "x\t" * 500,
        "| PESEL " + " " * 8_000,
        "ABC" + " " * 8_000,
        "city=" + "a b " * 1_500,
    ],
)
def test_names_of_fields_are_read_in_linear_time(text):
    started = time.perf_counter()
    masked(text)
    assert time.perf_counter() - started < 1.0
