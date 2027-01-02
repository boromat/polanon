"""The last check and the note about tokens: the note is the library's own text, not a value."""

from __future__ import annotations

import pytest

from polanon import Anonymizer, MaskedTurn, default_guards, token_instructions
from polanon.gateway.payloads import (
    mask_chat_request,
    mask_messages_request,
    mask_responses_request,
)
from polanon.leaks import leaked_tokens

ANONYMIZER = Anonymizer(default_guards(with_ner=False))

#: A value the mapping may hold and a word of the note it reads as a form of.
COLLIDING = [
    ("pl", "Jan Token"),
    ("pl", "Anna Dane"),
    ("pl", "odmien"),
    ("pl", "list"),
    ("en", "Jan Treat"),
    ("en", "Anna Person"),
    ("en", "field"),
]


def turn() -> MaskedTurn:
    return MaskedTurn(ANONYMIZER)


@pytest.mark.parametrize(("language", "value"), COLLIDING)
def test_the_note_alone_leaks_nothing(language, value):
    note = token_instructions(language)
    mapping = {"<OSOBA_1>": value}
    assert leaked_tokens(note, mapping) == []
    assert leaked_tokens({"messages": [{"role": "system", "content": note}]}, mapping) == []


@pytest.mark.parametrize(("language", "value"), COLLIDING)
def test_the_note_after_the_clients_own_system_prompt_leaks_nothing(language, value):
    note = token_instructions(language)
    system = f"Odpowiadaj krótko.\n\n{note}"
    payload = {
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": "A"}]
    }
    assert leaked_tokens(payload, {"<OSOBA_1>": value}) == []


@pytest.mark.parametrize("language", ["pl", "en"])
def test_a_value_beside_the_note_is_still_found(language):
    note = token_instructions(language)
    mapping = {"<OSOBA_1>": "Jan Token", "<PESEL_1>": "50810112354"}
    before = {"messages": [{"role": "system", "content": f"Pisze Jan Token.\n\n{note}"}]}
    after = {"system": f"{note}\n\nPESEL 50810112354"}
    both = f"Jan Token\n\n{note}\n\n50810112354"
    assert leaked_tokens(before, mapping) == ["<OSOBA_1>"]
    assert leaked_tokens(after, mapping) == ["<PESEL_1>"]
    assert leaked_tokens(both, mapping) == ["<OSOBA_1>", "<PESEL_1>"]


def test_a_text_that_only_resembles_the_note_is_searched_like_any_other():
    note = token_instructions("pl")
    changed = note.replace("Traktuj token", "Traktuj Token")
    assert changed != note
    assert leaked_tokens(changed, {"<OSOBA_1>": "Jan Token"}) == ["<OSOBA_1>"]


def test_a_name_split_by_the_note_is_not_put_together():
    note = token_instructions("pl")
    assert leaked_tokens(f"Jan{note}Kowalski", {"<FIRMA_1>": "JanKowalski"}) == []


@pytest.mark.parametrize("language", ["pl", "en"])
def test_a_chat_request_with_the_note_passes_the_last_check(language):
    note = token_instructions(language)
    name = "Jan Token" if language == "pl" else "Jan Treat"
    body = {
        "model": "m",
        "messages": [
            {"role": "system", "content": "Odpowiadaj krótko."},
            {"role": "user", "content": f"Dzwonił pan {name}, PESEL 50810112354."},
        ],
    }
    one = turn()
    masked = mask_chat_request(one, body, instructions=note)
    assert name in one.mapping.values()
    assert masked["messages"][0]["content"].endswith(note)
    assert leaked_tokens(masked, one.mapping) == []


def test_a_messages_request_with_the_note_passes_the_last_check():
    note = token_instructions("pl")
    body = {
        "model": "m",
        "max_tokens": 10,
        "system": [{"type": "text", "text": "Odpowiadaj krótko."}],
        "messages": [{"role": "user", "content": "Dzwonił pan Jan Token."}],
    }
    one = turn()
    masked = mask_messages_request(one, body, instructions=note)
    assert "Jan Token" in one.mapping.values()
    assert masked["system"][-1] == {"type": "text", "text": note}
    assert leaked_tokens(masked, one.mapping) == []


def test_a_responses_request_with_the_note_passes_the_last_check():
    note = token_instructions("pl")
    body = {"model": "m", "instructions": "Odpowiadaj krótko.", "input": "Dzwonił pan Jan Token."}
    one = turn()
    masked = mask_responses_request(one, body, instructions=note)
    assert "Jan Token" in one.mapping.values()
    assert masked["instructions"].endswith(note)
    assert leaked_tokens(masked, one.mapping) == []
