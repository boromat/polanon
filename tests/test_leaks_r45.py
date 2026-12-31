"""What the last check did not read (A63, A214), and a PESEL that lost its zero (A199)."""

import json
from collections import deque
from types import MappingProxyType

import pytest

from polanon import Anonymizer, default_guards, leaked_tokens, mask_known_values

ANONYMIZER = Anonymizer(default_guards(with_ner=False))
JAN = {"<OSOBA_1>": "Jan Wichrowski"}
KRS = {"<KRS_1>": "0000123456"}
PHONE = {"<TELEFON_1>": "+48 601 234 567"}
#: Born in 2002: with its zero "02270803624".
SHORT = 2270803624


@pytest.mark.parametrize(
    "payload",
    [
        '{"osoba": "Jan Wichrowski", "osoba": "brak"}',
        '{"dane": [{"a": 1, "osoba": "Wichrowski", "osoba": "brak"}]}',
        {"arguments": '{"osoba": "Jan Wichrowski", "osoba": "brak"}'},
        b"Umowa: Jan Wichrowski",
        bytearray(b"Umowa: Jan Wichrowski"),
        memoryview(b"Umowa: Jan Wichrowski"),
        json.dumps({"content": "Jan Wichrowski"}).encode("utf-8"),
        json.dumps({"content": "Jan Wichrowski"}).encode("utf-16"),
        {"osoby": {"Jan Wichrowski", "brak"}},
        frozenset({"Jan Wichrowski"}),
        deque(["Jan Wichrowski"]),
        MappingProxyType({"content": "Jan Wichrowski"}),
        {"name": "Wichrowski"},
        '{"name": "Wichrowski"}',
    ],
)
def test_a63_the_check_reads_what_is_sent(payload):
    assert leaked_tokens(payload, JAN) == ["<OSOBA_1>"]


def test_a63_a_surname_without_a_telling_ending_is_one_by_the_list():
    assert leaked_tokens({"name": "Żółw"}, {"<OSOBA_1>": "Żółw"}) == ["<OSOBA_1>"]


def test_a63_bytes_of_older_software_are_read():
    assert leaked_tokens("Żółw".encode("cp1250"), {"<OSOBA_1>": "Żółw"}) == ["<OSOBA_1>"]


def test_a63_a_number_under_a_repeated_key_is_compared():
    payload = '{"tel": 601234567, "tel": 1}'
    assert leaked_tokens(payload, PHONE) == ["<TELEFON_1>"]
    assert leaked_tokens(payload.encode(), PHONE) == ["<TELEFON_1>"]


@pytest.mark.parametrize(
    ("payload", "mapping"),
    [
        ({"name": "get_weather"}, {"<OSOBA_1>": "get_weather"}),
        ({"name": "Search"}, {"<OSOBA_1>": "Search"}),  # a word the model took for a person
        ({"name": "Notatnik"}, {"<OSOBA_1>": "Notatnik"}),  # it only ends as a surname may
        ({"name": "marek"}, {"<OSOBA_1>": "marek"}),
        ({"name": "wichrowski"}, JAN),
        ({"name": "wichrowski-raport"}, JAN),
        ({"id": "Wichrowski", "role": "Wichrowski"}, JAN),
        ({"name": "Kowalska"}, JAN),
        ('{"a": "brak", "a": "brak"}', JAN),
        (b"\x89PNG\r\n\x1a\n\xff\xfe\x00", JAN),
        ({"kiedy", 5, None}, JAN),
    ],
)
def test_a63_names_from_code_still_pass(payload, mapping):
    assert leaked_tokens(payload, mapping) == []


@pytest.mark.parametrize(
    "payload",
    [
        "KRS 123456",
        "KRS: 123456",
        "krs nr 0123456",
        "wpisana do KRS pod numerem 123456.",
        {"krs": "123456"},
        '{"nr_krs": "123456"}',
        {"krs": 123456},
    ],
)
def test_a214_a_known_krs_without_its_zeros_is_told_by_its_label(payload):
    assert leaked_tokens(payload, KRS) == ["<KRS_1>"]


def test_a214_a_krs_first_seen_without_zeros_is_told_with_them():
    assert leaked_tokens("KRS 0000123456", {"<KRS_1>": "123456"}) == ["<KRS_1>"]


@pytest.mark.parametrize(
    "payload",
    [
        "Zamówienie 123456",
        "faktura nr 123456 na 123456 zł",
        {"zamowienie": "123456"},
        "KRS 123457",
        "KRS 1234567",
        "KRS <KRS_1>, zamówienie 123456",
        {"krs": "brak"},
    ],
)
def test_a214_six_digits_alone_are_an_order(payload):
    assert leaked_tokens(payload, KRS) == []


def test_a214_replayed_text_is_masked_by_the_same_rule():
    masked = mask_known_values("KRS 123456, zamówienie 123456", KRS)
    assert masked == "KRS <KRS_1>, zamówienie 123456"
    assert leaked_tokens(masked, KRS) == []


def test_a214_a_krs_written_as_it_is_known_is_masked_once():
    assert mask_known_values("KRS 123456", {"<KRS_1>": "123456"}) == "KRS <KRS_1>"


def test_a214_another_number_with_these_digits_is_no_krs():
    assert leaked_tokens("KRS 123456", {"<NIP_1>": "0000123456"}) == []


@pytest.mark.parametrize(
    "text",
    [
        "wichrowski.jan@firma.example",
        "wichrowski.jan",
        "/home/wichrowski_jan/raport",
        "wichrowski-jan85",
    ],
)
def test_a214_a_login_with_the_surname_first_is_the_persons(text):
    assert leaked_tokens(text, JAN) == ["<OSOBA_1>"]
    assert "wichrowski" not in ANONYMIZER.anonymize_sync(text, JAN).anonymized


@pytest.mark.parametrize("text", ["wichrowski.raport", "wichrowski.pdf", "wichrowski.jan.raport"])
def test_a214_a_surname_before_another_word_is_no_login(text):
    assert leaked_tokens(text, JAN) == []


@pytest.mark.parametrize("text", ["601/234/567", "tel. 601/234/567", "+48 601/234/567"])
def test_a214_a_phone_with_slashes_is_the_phone(text):
    assert leaked_tokens(text, PHONE) == ["<TELEFON_1>"]
    assert "234" not in ANONYMIZER.anonymize_sync(text, PHONE).anonymized


@pytest.mark.parametrize("payload", [{"osoba": SHORT}, [SHORT], {"osoba": float(SHORT)}])
def test_a199_a_pesel_that_lost_its_zero_is_masked_whatever_its_key(payload):
    turn = ANONYMIZER.turn()
    masked = turn.mask_data(payload)
    assert str(SHORT) not in str(masked)
    assert turn.mapping == {"<PESEL_1>": "02270803624"}
    assert "02270803624" in str(turn.restore_data(masked))
    assert leaked_tokens(payload, turn.mapping) == ["<PESEL_1>"]


def test_a199_the_result_of_a_tool_is_read_so_too():
    turn = ANONYMIZER.turn()
    message = {"role": "tool", "tool_call_id": "c1", "content": json.dumps({"osoba": SHORT})}
    assert turn.mask_messages([message])[0]["content"] == '{"osoba": "<PESEL_1>"}'


@pytest.mark.parametrize(
    "number",
    [
        2270803625,  # another checksum
        1701234567,  # seconds since 1970
        1710139622,  # and seconds with the checksum of a PESEL
        2120100006,  # a birth in 1902, as rare as such a number is common
        2210101665,  # a NIP that would be a PESEL with a zero
        227080362,  # nine digits
        5260000005,  # a NIP
        2270803624.5,
        -SHORT,
    ],
)
def test_a199_other_numbers_stay_numbers(number):
    assert ANONYMIZER.turn().mask_data({"osoba": number}) == {"osoba": number}


def test_a199_no_second_of_these_years_is_a_pesel():
    turn = ANONYMIZER.turn()
    seconds = list(range(1_577_836_800, 2_000_000_000, 9_999_991))
    assert turn.mask_data(seconds) == seconds
