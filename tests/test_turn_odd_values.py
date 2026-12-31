"""A number too long to read and JSON after a byte order mark: A192 of the audit. Invented data."""

import json

import pytest

from polanon import (
    Anonymizer,
    MaskedTurn,
    MaskingUnavailableError,
    default_guards,
    leaked_tokens,
)

ANONYMIZER = Anonymizer(default_guards(with_ner=False))
LONG = {"n": 10**5000}


def turn():
    return MaskedTurn(ANONYMIZER)


@pytest.mark.parametrize(
    "ask",
    [
        lambda: turn().mask_data(LONG),
        lambda: turn().mask_messages(
            [{"role": "assistant", "content": [{"type": "tool_use", "id": "1", "input": LONG}]}]
        ),
        lambda: leaked_tokens(LONG, {"<OSOBA_1>": "Jan Wichrowski"}),
    ],
)
def test_a192_a_number_too_long_to_read_is_refused(ask):
    with pytest.raises(MaskingUnavailableError, match="too many digits"):
        ask()


@pytest.mark.parametrize("before", ["\ufeff", "\ufeff\n", " \ufeff"])
def test_a192_a_tool_s_json_after_a_byte_order_mark_stays_json(before):
    held = before + '{"nip": 5260000005, "kto": "Zakład \\"Wichura\\" sp. z o.o."}'
    one = turn()
    content = one.mask_messages([{"role": "tool", "content": held}])[0]["content"]
    assert json.loads(content)["nip"] == "<NIP_1>"
    assert "Wichura" not in content
    assert json.loads(one.restore(content))["kto"] == 'Zakład "Wichura" sp. z o.o.'
