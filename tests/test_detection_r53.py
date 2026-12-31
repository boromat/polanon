"""Round R53: customers under their keys, streets with no digits, "NINO", a number met twice."""

from __future__ import annotations

import json
import time

import pytest

from polanon import Anonymizer, MaskedTurn, default_guards, leaked_tokens

RULES_ONLY = Anonymizer(default_guards(with_ner=False))


def masked(text: str) -> str:
    return RULES_ONLY.anonymize_sync(text).anonymized


# ---------- A228: the number of a customer or a contract under its key ----------


@pytest.mark.parametrize(
    ("text", "value", "token"),
    [
        ('{"customer_id": 88120034}', "88120034", "<NR_KLIENTA_1>"),
        ('{"customerId": "88120034"}', "88120034", "<NR_KLIENTA_1>"),
        ('{"customer_number": "K-77412"}', "K-77412", "<NR_KLIENTA_1>"),
        ('{"client_no": "7741-B"}', "7741-B", "<NR_KLIENTA_1>"),
        ('{"patient_id": 40417723}', "40417723", "<NR_KLIENTA_1>"),
        ('{"id_klienta": 88120034}', "88120034", "<NR_KLIENTA_1>"),
        ('{"kundennummer": 33129904}', "33129904", "<NR_KLIENTA_1>"),
        ('{"contract_number": "NL/4417/26"}', "NL/4417/26", "<NR_UMOWY_1>"),
        ('{"contractId": 55173306}', "55173306", "<NR_UMOWY_1>"),
        ('{"policy_number": "PZ/7731/2025"}', "PZ/7731/2025", "<NR_UMOWY_1>"),
        ("customer_id = 88120034", "88120034", "<NR_KLIENTA_1>"),
        ("get_customer(customer_id=88120034, full=True)", "88120034", "<NR_KLIENTA_1>"),
        ("https://sklep.example/o?customer_id=88120034&p=2", "88120034", "<NR_KLIENTA_1>"),
        ("customer_id: 88120034", "88120034", "<NR_KLIENTA_1>"),
        ("nr_umowy: UM/4417/26", "UM/4417/26", "<NR_UMOWY_1>"),
        ("SELECT * FROM o WHERE customer_id = 88120034 AND x = 1", "88120034", "<NR_KLIENTA_1>"),
        ("id;customer_id;total\n1;88120034;15", "88120034", "<NR_KLIENTA_1>"),
        ("contract_no,grade,x\nUM/4417/26,5,1", "UM/4417/26", "<NR_UMOWY_1>"),
    ],
)
def test_a228_a_customer_and_a_contract_are_masked_under_their_key(text, value, token):
    assert masked(text) == text.replace(value, token)


@pytest.mark.parametrize(
    "text",
    [
        '{"request_id": 88120034, "session_id": "88120034", "id": 88120034}',
        '{"client_id": 118844177330021004, "member_id": 118844177330021005}',
        '{"user_id": 88120034, "policy_id": 88120035, "customer_group_id": 88120036}',
        '{"customer_id": 42, "customer_count": 88120034, "customer_number": 2025}',
        '{"customer_id": "8C1F0E2A-4B6D-4F0E-9A3C-5B7D9E1F2A3B"}',
        '{"customer_id": "cus_NffrFeUfNV2Hib", "contract_number": "2025-12-31"}',
        '{"customer_id": null, "contract_id": "string", "contract_number": ""}',
        "customer_id: 8c1f0e2a-4b6d-4f0e-9a3c-5b7d9e1f2a3b",
        "customer_id: int = 10000",
        "SELECT customer_id, count(*) FROM orders GROUP BY customer_id LIMIT 10000",
    ],
)
def test_a228_what_a_program_numbers_stays(text):
    assert masked(text) == text
    if text.startswith("{"):
        assert MaskedTurn(RULES_ONLY).mask_data(json.loads(text)) == json.loads(text)


def test_a228_a_tool_gets_its_customer_back():
    turn = MaskedTurn(RULES_ONLY)
    record = {"customer_id": "88120034", "contract_id": 55173306, "request_id": 66120034}
    sent = turn.mask_data(record)
    assert sent == {
        "customer_id": "<NR_KLIENTA_1>",
        "contract_id": "<NR_UMOWY_1>",
        "request_id": 66120034,
    }
    # A number comes back as a text, as one under "pesel" does.
    assert turn.restore_data(sent) == {**record, "contract_id": "55173306"}


def test_a228_a_password_is_not_cut_at_a_word_of_a_query():
    from polanon.guards import _tables

    text = "password = zielony AND niebieski"
    assert [text[one.start : one.end] for one in _tables.keyed(text)] == ["zielony AND niebieski"]


_NAMES = """
    dataUrodzenia data_ur birthday dateOfBirth dob geburtsdatum urodzony born nazwisko surname
    last_name familyName nachname pesel nr_krs nip dowod_osobisty dowód idCard identity_card
    paszport passport_no iban nrb nr_konta numer_rachunku account nr_karty cardNumber nr_rej
    tablice licence_plate kod_pocztowy postal_code postleitzahl zip plz ssn tax_no steuernummer
    ustid nhs_no nr_ewidencyjny nr_klienta numer_pacjenta nr_abonenta nr_licznika nr_umowy
    nr_polisy place_of_birth miejsce_urodzenia miasto miejscowość city town ort wohnort ulica
    street straße strasse adres address customer_id customer_no client_number member_nr
    patient_id subscriber_id student_id employee_id insured_no claim_number klient_id id_klienta
    id_pacjenta id_abonenta id_pracownika id_customer contract_id id_contract id_umowy
    contract_number policy_no agreement_no lease_no loan_number kundennummer mitgliedsnr
    patientennr versichertennr personalnummer vertragsnr policennummer nr_ubezpieczenia
    numerUbezpieczenia kod_klienta symbol_abonenta customer_code
"""


def test_every_name_of_a_field_passes_the_first_look():
    """A name the first look stops is a value that goes out in clear."""
    from polanon.guards import _fields
    from polanon.guards._first_look import distinct_words

    names = _NAMES.split()
    names += ["last name", "Data urodzenia", "Miejsce urodzenia", "id card", "customer id"]
    for name in names:
        assert _fields.kind_of(name) is not None, name
        assert _fields._ANY_NAME.search(distinct_words(f"x {name.upper()} y")) is not None, name


@pytest.mark.parametrize("key", ["address", "home_address", "deliveryAddress"])
def test_a353_an_address_under_its_english_key_is_masked_with_no_other_field(key):
    assert masked(f'{{"{key}": "Lipowa 5"}}') == f'{{"{key}": "<ADRES_1>"}}'


# ---------- A229: a street with no number in digits ----------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Rose Cottage, Mill Lane, Ashford, TN23 1AB", "<ADRES_1>, <MIEJSCE_1>, <KOD_POCZTOWY_1>"),
        ("Rose Cottage\nMill Lane\nAshford\nTN23 1AB", "<ADRES_1>\n<MIEJSCE_1>\n<KOD_POCZTOWY_1>"),
        ("Rose Cottage, Mill Lane, Ashford", "<ADRES_1>, <MIEJSCE_1>"),
        ("Mill Cottages, Mill Lane.", "<ADRES_1>."),
        ("I live at The Old Barn, Church Road.", "I live at <ADRES_1>."),
        ("One Market Plaza, Suite 300", "<ADRES_1>"),
        ("Our office: One Market Plaza, Boston", "Our office: <ADRES_1>, <MIEJSCE_1>"),
        ("One Market Plaza\nBoston, MA 02108", "<ADRES_1>\n<MIEJSCE_1>, <KOD_POCZTOWY_1>"),
        ("Twenty-One Oak Street, Boston, MA 02108", "<ADRES_1>, <MIEJSCE_1>, <KOD_POCZTOWY_1>"),
    ],
)
def test_a229_a_street_without_digits_is_masked(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "One Way, Suite 300",
        "One Drive, Room 5",
        "One Night in Boston",
        "Opera House, Second Floor",
        "White House, Congress",
        "Our House, Our Rules",
        "Three Blind Mice, Room 7",
        "Five Steps Way, Step 300",
    ],
)
def test_a229_other_words_with_capitals_stay(text):
    assert masked(text) == text


def test_a229_a_long_run_of_such_words_takes_no_longer_than_its_length():
    from polanon.guards._foreign_addresses import foreign_addresses

    for piece in (
        "One Market ",
        "Rose House ",
        "One Market Lane, ",
        "House, Mill ",
        "Rose House\n",
    ):
        text = piece * 4_000
        start = time.process_time()
        list(foreign_addresses(text))
        assert time.process_time() - start < 5, piece


# ---------- A230: the British number and the name "Nino" ----------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("NINO QQ 65 43 21 B.", "NINO <NR_PODATKOWY_1>."),
        ("nino: QQ654321B", "nino: <NR_PODATKOWY_1>"),
        ("Her NINO is QQ654321B", "Her NINO is <NR_PODATKOWY_1>"),
        ("Podaj NINO pracownika.", "Podaj NINO pracownika."),
        ("NINO number: QQ 65 43 21 B", "NINO number: <NR_PODATKOWY_1>"),  # A352: went out in clear
    ],
)
def test_a230_the_british_number_is_no_person(text, expected):
    assert masked(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Imię: NINO", "Imię: <OSOBA_1>"),
        ("NINO, zadzwoń do mnie", "<OSOBA_1>, zadzwoń do mnie"),
        ("NINO: 601 234 567", "<OSOBA_1>: <TELEFON_1>"),
        ("Podaj NINO KOWALSKIEJ kawę", "Podaj <OSOBA_1> kawę"),
        ("Pan Nino Kowalski", "Pan <OSOBA_1>"),
    ],
)
def test_a230_a_person_called_nino_is_still_masked(text, expected):
    assert masked(text) == expected


# ---------- A231: a value is masked wherever it stands ----------


def test_a231_a_number_left_beside_its_token_would_tell_what_the_token_hides():
    result = RULES_ONLY.anonymize_sync("Umowa nr 12/2024. Raport 12/2024.")
    assert result.anonymized == "Umowa nr <NR_UMOWY_1>. Raport <NR_UMOWY_1>."
    assert leaked_tokens("Umowa nr <NR_UMOWY_1>. Raport 12/2024.", result.mapping) == [
        "<NR_UMOWY_1>"
    ]
    assert masked("Raport 12/2024.") == "Raport 12/2024."
