"""R61: what the coverage left out of the gateway, the judge, the report and the last check."""

import json

import pytest

from polanon import Anonymizer, MaskedTurn, default_guards, leaked_tokens
from polanon.judge.base import JudgeError
from polanon.judge.parsing import failed, parse_findings, reply_content
from polanon.leaks import digits_of, known_numbers

PESEL = "50810112354"
PHONE = "601 234 567"


# --- the judge's reply ---


class ReadTimeoutError(Exception):
    pass


class ConnectError(Exception):
    pass


@pytest.mark.parametrize(
    ("error", "advice"),
    [
        (ReadTimeoutError("klucz sk-123"), "raise its timeout"),
        (ConnectError("klucz sk-123"), "check that its server runs"),
        (ValueError("klucz sk-123"), "check that base_url is the API's root"),
    ],
)
def test_a_judge_that_failed_says_what_to_check_and_quotes_nothing(error, advice):
    said = failed("ollama", error)
    assert advice in said
    assert type(error).__name__ in said
    assert "sk-123" not in said


def test_what_is_no_finding_is_passed_over_and_the_rest_is_kept():
    text = "Prezes najwiekszej huty w kraju przyjechal."
    kept = {"text": "Prezes najwiekszej huty", "type": 7, "reason": ["x"]}
    raw = json.dumps({"findings": ["Prezes", None, {"type": "PERSON"}, kept]})
    (finding,) = parse_findings(raw, text)
    assert (finding.text, finding.entity_type, finding.reason) == (kept["text"], "OTHER", "")


def test_a_reply_of_braces_without_findings_is_refused_within_a_bound():
    with pytest.raises(JudgeError, match="no readable JSON"):
        parse_findings("{ " * 50_000, "tekst")


def test_a_reply_is_followed_only_through_what_it_holds():
    body = {"choices": [{"text": "ok"}]}
    assert reply_content(body, "choices", 0, "text") == "ok"
    for path in (("choices", 1, "text"), ("choices", "text"), (0,), ("inne",)):
        with pytest.raises(JudgeError, match="unexpected shape"):
            reply_content(body, *path)


# --- A287: the last check ---


@pytest.mark.parametrize(
    ("value", "written"),
    [
        ("601 234 567", [601234567, 48601234567, 601234567.0]),
        ("+48 601 234 567", [601234567, 48601234567]),
        ("0048 601 234 567", [601234567, 48601234567]),
    ],
)
def test_a_phone_is_found_as_a_number_with_and_without_its_48(value, written):
    for number in written:
        assert leaked_tokens({"a": number}, {"<TELEFON_1>": value}) == ["<TELEFON_1>"]
        # The arguments of a tool are a text that holds JSON: read value by value.
        assert leaked_tokens({"a": f'{{"n": {number}}}'}, {"<TELEFON_1>": value}) == ["<TELEFON_1>"]
    assert leaked_tokens({"a": 601234568}, {"<TELEFON_1>": value}) == []


def test_only_a_phone_is_known_without_its_first_digits():
    assert set(known_numbers({"<TELEFON_1>": "48601234567"})) == {"48601234567", "601234567"}
    assert set(known_numbers({"<UMOWA_1>": "48601234567"})) == {"48601234567"}
    assert set(known_numbers({"<PESEL_1>": "02210112351"})) == {"02210112351", "2210112351"}


def test_a_short_number_and_a_token_that_stands_for_itself_are_no_leak():
    assert known_numbers({"<PIN_1>": "4321", "<TELEFON_2>": "<TELEFON_2>"}) == {}
    assert leaked_tokens({"a": 4321}, {"<PIN_1>": "4321"}) == []


@pytest.mark.parametrize(
    ("number", "digits"),
    [(0, "0"), (7.0, "7"), (True, None), (-7, None), (7.5, None), (2.0**53, None)],
)
def test_only_a_whole_number_a_float_holds_exactly_has_digits(number, digits):
    assert digits_of(number) == digits


def test_the_largest_whole_number_a_float_holds_exactly_is_read():
    assert digits_of(2.0**53 - 1) == str(2**53 - 1)


@pytest.mark.parametrize("empty", ["", b"", "{}", [], None])
def test_an_empty_payload_leaks_nothing(empty):
    assert leaked_tokens(empty, {"<PESEL_1>": PESEL}) == []


@pytest.mark.parametrize(
    "raw",
    [f"PESEL {PESEL}".encode(), f"Żółw {PESEL}".encode("cp1250"), f"ż {PESEL}".encode("utf-16")],
)
def test_bytes_are_read_as_the_body_of_a_request(raw):
    for held in (raw, bytearray(raw), memoryview(raw)):
        assert leaked_tokens(held, {"<PESEL_1>": PESEL}) == ["<PESEL_1>"]


@pytest.mark.parametrize(
    ("payload", "leaks"),
    [
        ({"name": "Kowalski"}, True),
        ({"name": "kowalski"}, False),
        ({"role": "Kowalski"}, False),
        ({"role": "to Kowalski"}, True),
        ({"tekst": "Kowalski"}, True),
        ({"Kowalski jan": 1}, True),
        ({"Kowalski": 1}, False),
    ],
)
def test_a_name_from_code_is_left_alone_and_a_person_s_is_not(payload, leaks):
    found = leaked_tokens(payload, {"<OSOBA_1>": "Jan Kowalski"})
    assert found == (["<OSOBA_1>"] if leaks else [])


def test_a_krs_without_its_zeros_is_found_only_under_a_name_that_says_so():
    mapping = {"<KRS_1>": "0000123456"}
    assert leaked_tokens({"krs": "123456"}, mapping) == ["<KRS_1>"]
    assert leaked_tokens({"krs": " 123456 "}, mapping) == ["<KRS_1>"]
    assert leaked_tokens({"sztuk": "123456"}, mapping) == []


def test_an_object_that_is_no_json_needs_a_default_that_changes_it():
    held = {"a": complex(1, 2)}
    mapping = {"<PESEL_1>": PESEL}
    with pytest.raises(TypeError, match="cannot read a complex"):
        leaked_tokens(held, mapping)
    with pytest.raises(TypeError, match="returned the complex it was given"):
        leaked_tokens(held, mapping, default=lambda one: one)
    assert leaked_tokens(held, mapping, default=lambda _: f"PESEL {PESEL}") == ["<PESEL_1>"]


# --- the turn ---


def test_a_turn_masks_a_value_in_a_tuple_and_keeps_the_tuple():
    turn = MaskedTurn(Anonymizer(default_guards(with_ner=False)))
    masked = turn.mask_data({"pesel": (PESEL, None, True), 7: PESEL})
    assert masked == {"pesel": ("<PESEL_1>", None, True), 7: "<PESEL_1>"}
