"""Round R72: the ``id`` of a customer's own object, and the ids that number something else."""

from __future__ import annotations

import json
import time

import pytest

from polanon import Anonymizer, MaskedTurn, default_guards, leaked_tokens

RULES_ONLY = Anonymizer(default_guards(with_ner=False))


def masked(text: str) -> str:
    return RULES_ONLY.anonymize_sync(text).anonymized


CUSTOMERS = [
    '{"customer": {"id": 88120034}}',
    '{"customer": {"id": "88120034"}}',
    '{"customer": {"tier": "gold", "id": 88120034}}',
    '{"customer": {"_id": 88120034}}',
    '{"Customer": {"ID": 88120034}}',
    '{"billing_customer": {"id": 88120034}}',
    '{"klient": {"id": 88120034}}',
    '{"pacjentka": {"id": 88120034}}',
    '{"employee": {"id": 88120034}}',
    '{"klienci": [{"tier": "gold"}, {"id": 88120034}]}',
    '{"pracownicy": [{"id": 88120034}]}',
    '{"pacjenci": [{"id": 88120034}]}',
    '{"abonenci": [{"id": 88120034}]}',
    '{"order": {"customer": {"address": {"city": null}, "tags": ["a"], "id": 88120034}}}',
    '{"customer": {"note": "a } b", "id": 88120034}}',
    '{"customer": {"note": "monitor 15\\"", "id": 88120034}}',
    '{"customer": {"note": "a \\" b } c", "id": 88120034}}',
]


@pytest.mark.parametrize("text", CUSTOMERS)
def test_a360_the_id_of_a_customers_object_is_masked_in_a_text_and_in_a_turn(text):
    assert "88120034" not in masked(text)
    assert "<NR_KLIENTA_1>" in masked(text)
    turn = MaskedTurn(RULES_ONLY)
    data = json.loads(text)
    out = turn.mask_data(data)
    assert "88120034" not in json.dumps(out)
    assert leaked_tokens(out, turn.mapping) == []
    assert str(turn.restore_data(out)).replace("'", "") == str(data).replace("'", "")


@pytest.mark.parametrize(
    "text",
    [
        "{'customer': {'id': 88120034}}",
        "{'customer': {'note': 'a } b', 'id': '88120034'}}",
        "const order = {customer: {id: 88120034}};",
        "order.customer = {id: 88120034}",
        "$customer = ['id' => 88120034];",
        '{"body": "{\\"customer\\": {\\"tier\\": \\"a } b\\", \\"id\\": 88120034}}"}',
        'it\'s {"customer": {"id": 88120034}}',
        '{\n  "customer": {\n    "id": 88120034\n  }\n}',
        '{"customer": {"tier": "x"}} {"customer": {"id": 88120034}}',
        '{"customer": {"tier": "cut off\n{"customer": {"id": 88120034}}',
    ],
)
def test_a360_and_in_code_logs_and_json_inside_json(text):
    assert "88120034" not in masked(text)


NOT_CUSTOMERS = [
    '{"order_id": 88120034}',
    '{"id": 88120034}',
    '{"order": {"id": 88120034}}',
    '{"customer": {"id": 1}}',
    '{"customer": {"id": 4217}}',
    '{"customer": {"id": "8c1f0e2a-4b6d-4f0e-9a3c-5b7d9e1f2a3b"}}',
    '{"customer": {"id": "8C1F0E2A-4B6D-4F0E-9A3C-5B7D9E1F2A3B"}}',
    '{"customer": {"id": "cus_NffrFeUfNV2Hib"}}',
    '{"customer": {"id": "507f1f77bcf86cd799439011"}}',
    '{"customer": {"tier": "gold"}, "id": 88120034}',
    '{"customer": {"address": {"id": 88120034}}}',
    '{"customer": {"orders": [{"id": 88120034}]}}',
    '{"customers": [{"orders": [{"id": 88120034}]}], "page": {"id": 88120035}}',
    '{"customers": [{"tier": "gold"}], "id": 88120034}',
    '{"customer": {"request_id": 88120034, "version": 88120035}}',
    '{"customer": {"id": {"type": "integer", "example": 88120034}}}',
    '{"customer_group": {"id": 88120034}}',
    '{"zamowienie_klienta": {"id": 88120034}}',
    '{"client": {"id": 88120034}, "user": {"id": 88120035}, "account": {"id": 88120036}}',
    '{"task": {"id": 88120034, "customer": "B2B"}}',
]


@pytest.mark.parametrize("text", NOT_CUSTOMERS)
def test_a360_the_id_of_a_program_stays_readable_in_a_text_and_in_a_turn(text):
    assert masked(text) == text
    data = json.loads(text)
    assert MaskedTurn(RULES_ONLY).mask_data(data) == data


def test_a360_a_tools_arguments_are_read_so_too():
    turn = MaskedTurn(RULES_ONLY)
    call = {"id": "call_1", "type": "function"}
    arguments = '{"customer": {"id": 88120034}, "order": {"id": 71120034}}'
    message = {
        "role": "assistant",
        "content": None,
        "tool_calls": [{**call, "function": {"name": "get", "arguments": arguments}}],
    }
    out = json.dumps(turn.mask_messages([message]))
    assert "88120034" not in out
    assert "71120034" in out


def test_a360_every_owner_passes_the_first_look():
    """A word the first look does not know would leave the object unread."""
    from polanon.guards import _fields

    for owner in _fields._CUSTOMERS:
        assert _fields.names_a_customer(owner)
        assert _fields._A_CUSTOMER.search(owner) is not None, owner
        assert _fields._ANY_NAME.search(owner) is not None, owner
    assert not _fields.names_a_customer("")
    assert not _fields.names_a_customer("very_" * 20 + "customer")


def test_a360_a_tuple_and_an_object_a_function_makes_are_read_as_the_customers_too():
    class Row:
        """A row of a database, which `default` turns into a dictionary."""

    turn = MaskedTurn(RULES_ONLY)
    assert turn.mask_data({"customers": ({"id": 88120034},)}) == {
        "customers": ({"id": "<NR_KLIENTA_1>"},)
    }
    out = turn.mask_data({"customer": Row()}, default=lambda _: {"id": 88120035})
    assert out == {"customer": {"id": "<NR_KLIENTA_2>"}}


@pytest.mark.parametrize(
    ("text", "found"),
    [
        (r"{\"customer\": {\"id\": \"88120034\"}}", ["88120034"]),
        ('{"customer": {{"id": 88120034}}}', []),
        ('{"customer": {"tags": [], {"id": 88120034}}}', []),
    ],
)
def test_a360_an_object_without_a_key_inside_the_customers_is_nobodys(text, found):
    from polanon.guards import _fields, _tables

    places = _tables.in_objects(text, _fields.names_a_customer)
    assert [text[start:end] for _, start, end in places] == found


@pytest.mark.parametrize(
    "unit",
    [
        '"customer":{',
        "\\'",
        '\\"',
        "'",
        " ",
        '"id":',
        "a.",
        "[",
        "'\\\"",
        "{customer:[",
        '" x ',
        "' x ",
    ],
)
def test_a360_objects_are_read_in_linear_time(unit):
    from polanon.guards import _fields, _tables

    def seconds(length: int) -> float:
        text = '{"customer": {' + unit * (length // len(unit))
        best = float("inf")
        for _ in range(3):
            start = time.perf_counter()
            list(_tables.in_objects(text, _fields.names_a_customer))
            best = min(best, time.perf_counter() - start)
        return best

    assert seconds(80_000) < 12 * seconds(10_000) + 0.05  # eight times the text; a square takes 64
