"""Round R88: numbers without "nr" (A417) and names under a field that says "somebody" (A418)."""

from __future__ import annotations

import json
import time

import pytest

from polanon import Anonymizer, MaskedTurn, default_guards, leaked_tokens

RULES_ONLY = Anonymizer(default_guards(with_ner=False))
NAME = "Sędzimir Ogórkowicz"


def masked(text: str) -> str:
    return RULES_ONLY.anonymize_sync(text).anonymized


@pytest.mark.parametrize(
    ("text", "number", "token"),
    [
        ("Klient 88140-227 pyta o raty.", "88140-227", "<NR_KLIENTA_1>"),
        ("klientka 4471-0093 prosi o fakturę", "4471-0093", "<NR_KLIENTA_1>"),
        ("Pacjent PC-20933 nie odebrał wyników.", "PC-20933", "<NR_KLIENTA_1>"),
        ("klient 12345-678 prosi o fakturę", "12345-678", "<NR_KLIENTA_1>"),
        ("abonent 88140227 zgłasza awarię", "88140227", "<NR_KLIENTA_1>"),
        ("Mój numer klienta: 7 041 883 26, proszę", "7 041 883 26", "<NR_KLIENTA_1>"),
        ("Numer klienta to 7 041 883 26.", "7 041 883 26", "<NR_KLIENTA_1>"),
        ("nr zgłoszenia szkody (nasz: 0071-AC-662190)", "0071-AC-662190", "<NR_KLIENTA_1>"),
        ("Numer polisy (mój: 1003-77-4182)", "1003-77-4182", "<NR_UMOWY_1>"),
        ("Pacjentka o numerze kartoteki PC-20817 czeka", "PC-20817", "<NR_KLIENTA_1>"),
        ("Klient o numerze umowy 77/118391/K czeka", "77/118391/K", "<NR_UMOWY_1>"),
        ("Do polisy na życie TZ/0044918/B dopisano", "TZ/0044918/B", "<NR_UMOWY_1>"),
        ("umowę najmu (NAJ/2022/0319)", "NAJ/2022/0319", "<NR_UMOWY_1>"),
        ("umowę najmu (nr NAJ/2022/0319)", "NAJ/2022/0319", "<NR_UMOWY_1>"),
        ("Badanie;Nr karty\nTSH;440718", "440718", "<NR_KLIENTA_1>"),
        ("nr karty pacjenta;badanie\n551208;TSH", "551208", "<NR_KLIENTA_1>"),
        ("polisa;kwota\n7712-4418;15", "7712-4418", "<NR_UMOWY_1>"),
    ],
)
def test_a417_a_number_without_nr_is_masked_whole(text, number, token):
    assert masked(text) == text.replace(number, token)


@pytest.mark.parametrize(
    "text",
    [
        '{"kunde": {"id": "KD-118834"}}',
        '{"kunden": [{"id": 20933718}]}',
        '{"mitarbeiter": {"id": "MA-60318"}}',
        '{"klient": 88120034}',
        '{"klient": "88140-519"}',
        '{"pacjent": "PAC-60477"}',
        '{"polisa": "TZ/0055123/C"}',
        '{"umowa": 88120034}',
        '{"nr_karty": "440718"}',
        '{"nr_karty": 440718}',
        '{"nrKartyPacjenta": 440718}',
    ],
)
def test_a417_and_under_its_field_in_a_text_and_in_a_turn(text):
    data = json.loads(text)
    turn = MaskedTurn(RULES_ONLY)
    out = turn.mask_data(data)
    for written in (masked(text), json.dumps(out)):
        assert "<NR_" in written
        assert not any(map(str.isdigit, written.replace("_1>", "")))
    assert leaked_tokens(out, turn.mapping) == []


def test_a417_a_field_for_the_number_itself_still_takes_five_digits_in_a_turn():
    data = {"nr_umowy": 55173, "contract_id": 55174, "umowa": 55175}
    assert MaskedTurn(RULES_ONLY).mask_data(data) == {
        "nr_umowy": "<NR_UMOWY_1>",
        "contract_id": "<NR_UMOWY_2>",
        "umowa": 55175,
    }


NO_NUMBERS = [
    "Klient 2026 roku i klient 2019.",
    "Klient SQL-2019, klient HTTP/2, klient TLS-1.3 i klient SQL-20191",
    "klient 2026-12-03 dzwonił, klient 20261203 pisał",
    "klient 1200000 zł zapłacił, klient 1200000 wpłacił, klient 10482 zł",
    "pacjent 1800-2000 kcal, klient 88140-88160 osób",
    "Klient PLAT-22171 to zgłoszenie, a klient WX-7704 to model.",
    "Polisa OC/AC 2026, polisa ISO-27001 i polisa PN-EN 60364",
    "Umowa najmu (2026/2027), umowa (PN-EN 60364-4) i umowa zlecenia (Dz.U. 2024)",
    "Zgłoszenie szkody (nasz termin: 14 dni)",
    "Liczba klientów: 7 041 883",
    "numer klienta to nazwa pola",
    '{"id": 88120034}',
    '{"order_id": 88120034}',
    '{"artikel": {"id": "A-204417"}}',
    '{"kunde": {"id": 7}}',
    '{"kunde": {"adresse": {"id": 204417}}}',
    '{"kundengruppe": {"id": 204417}}',
    '{"klient": 1}',
    '{"klient": 88140}',
    '{"klient": "8c1f0e2a-4b6d-4f0e-9a3c-5b7d9e1f2a3b"}',
    '{"klient": "2026-12-03"}',
    '{"klienci": 8814022}',
    '{"polisa": 12000}',
    '{"umowa": "2026/2027"}',
    '{"umowa": "umowa_2026_12.pdf"}',
    '{"plik": "klient_88140.pdf", "funkcja": "get_klient_88140"}',
    '{"nr_karty_sieciowej": "440719"}',
    '{"nr_karty": "4417"}',
    '{"karta": "RTX 40900"}',
]


@pytest.mark.parametrize("text", NO_NUMBERS)
def test_a417_dates_versions_amounts_and_rows_stay_readable(text):
    assert masked(text) == text
    if text.startswith("{"):
        data = json.loads(text)
        assert MaskedTurn(RULES_ONLY).mask_data(data) == data


SOMEBODY = [
    "osoba", "Osoba kontaktowa", "Pracownik", "pracownica", "klient", "Klientka", "pacjent",
    "abonent", "uczeń", "student", "person", "customer", "employee", "patient", "kunde",
]  # fmt: skip


@pytest.mark.parametrize("field", SOMEBODY)
def test_a418_a_name_no_list_knows_is_masked_under_a_field_for_somebody(field):
    for separator in ";", "\t", "|", ",":
        table = f"{field}{separator}kwota\n{NAME}{separator}15"
        assert masked(table) == table.replace(NAME, "<OSOBA_1>")
    text = json.dumps({field: NAME}, ensure_ascii=False)
    assert masked(text) == text.replace(NAME, "<OSOBA_1>")
    assert MaskedTurn(RULES_ONLY).mask_data({field: NAME}) == {field: "<OSOBA_1>"}


@pytest.mark.parametrize(
    "text",
    [
        '{"customer": {"name": "Sędzimir Ogórkowicz", "id": 88120034}}',
        '{"klienci": [{"name": "Sędzimir Ogórkowicz"}]}',
        '{"kunde": {"tier": "gold", "name": "Sędzimir Ogórkowicz"}}',
    ],
)
def test_a418_and_as_the_name_of_a_customers_own_object(text):
    assert NAME not in masked(text)
    out = MaskedTurn(RULES_ONLY).mask_data(json.loads(text))
    assert NAME not in json.dumps(out, ensure_ascii=False)


def test_a418_a_title_and_an_apostrophe_are_read_over():
    assert masked('{"osoba": "dr Sędzimir Ogórkowicz"}') == '{"osoba": "dr <OSOBA_1>"}'
    assert masked("osoba;kwota\nCorwin O'Harrow;15") == "osoba;kwota\n<OSOBA_1>;15"
    assert masked('{"osoba": "Ogórkowicz Anna"}') == '{"osoba": "<OSOBA_1>"}'
    # A first name says more than the town after it.
    assert masked('{"osoba": "Kalina Radom"}') == '{"osoba": "<OSOBA_1>"}'


NOBODY = [
    ("osoba", "Osoba Fizyczna"),
    ("osoba", "Ogórkowicz"),  # one word is as often a role
    ("osoba", "Do Ustalenia"),
    ("osoba", "Razem"),
    ("osoba_typ", NAME),
    ("pracownik", "Dział Sprzedaży"),
    ("pracownik", "Kierownik Zmiany"),
    ("pracownik", "Dyrektor Marketing"),
    ("klient", "Klient Indywidualny"),
    ("klient", "Google Chrome"),
    ("klient", "Backup Desktop"),
    ("pracownik", "Pacjent Dorosły"),
    ("klient", "Aplikacja Mobilna"),
    ("klient", "Urząd Miasta"),
    ("klient", "Poczta Polska"),
    ("employee", "Not Assigned"),
    ("person", "Third Person"),
    ("name", "Migracja Bazy"),
    ("name", "Lampa Stojąca"),
    ("name", "get_weather"),
    ("name", "raport.pdf"),
]


@pytest.mark.parametrize(("field", "value"), NOBODY)
def test_a418_a_remark_a_program_and_a_file_stay_readable(field, value):
    text = json.dumps({field: value}, ensure_ascii=False)
    assert masked(text) == text
    assert MaskedTurn(RULES_ONLY).mask_data({field: value}) == {field: value}


def test_a418_the_name_of_what_a_customer_owns_or_of_a_tool_is_nobodys():
    for text in (
        '{"customer": {"plan": {"name": "Fiber Zimowy"}}}',
        '{"customer": {"orders": [{"name": "Lampa Stojąca"}]}}',
        '{"function": {"name": "Migracja Bazy"}}',
    ):
        assert masked(text) == text


def test_every_field_passes_the_first_look():
    """A word the first look does not know would leave the field unread."""
    from polanon.guards import _fields
    from polanon.guards._first_look import distinct_words

    for name in (*SOMEBODY, "uczennica", "kundin", "mitarbeiterin", "polisa", "umowa", "nr karty"):
        assert _fields.kind_of(name) is not None, name
        for written in (name, name.upper()):
            assert _fields._ANY_NAME.search(distinct_words(written)) is not None, written


@pytest.mark.parametrize(
    "unit",
    ["klient ", "polisa na życie A/", "numer klienta 7 ", "umowa najmu (A/", "a.", "7 041 "],
)
def test_the_new_rules_read_in_linear_time(unit):
    from polanon.guards._claims_and_papers import claims_and_papers
    from polanon.guards._labelled_numbers import labelled_numbers
    from polanon.guards._personal_numbers import personal_numbers

    def seconds(length: int) -> float:
        text = "numer klienta polisa umowa 1/2 " + unit * (length // len(unit))
        best = float("inf")
        for _ in range(3):
            start = time.perf_counter()
            for read in labelled_numbers, personal_numbers, claims_and_papers:
                list(read(text, {"CUSTOMER_NUMBER", "CONTRACT_NUMBER"}))
            best = min(best, time.perf_counter() - start)
        return best

    assert seconds(80_000) < 12 * seconds(10_000) + 0.05  # eight times the text; a square takes 64
