"""A chat turn with a tool, masked, from start to end, with nothing to install or pay for.

    pip install polanon
    python examples/tools_offline.py

A stand-in plays the model, so the script needs no key and no network, and prints every message as
the model got it: tokens only. The tool runs on this machine and gets the real values, and the
answer is restored for the reader. To use a real model, replace ``StandInModel`` with a call to
your provider: ``examples/openai_chat.py`` and ``examples/anthropic_chat.py`` show the calls. All
the data is invented.
"""

from __future__ import annotations

import json
import re
from typing import Any

from polanon import (
    TOKEN_PATTERN,
    Anonymizer,
    MaskedTurn,
    MaskingUnavailableError,
    default_guards,
    leaked_tokens,
    token_instructions,
)

Message = dict[str, Any]

QUESTION = "Czy Jan Kowalski, PESEL 50810112354, zapłacił fakturę? Odpisz mu krótko."

#: What the application's own database holds, under the real values.
INVOICES = {
    "50810112354": {
        "klient": "Jan Kowalski",
        "email": "jan.kowalski@example.com",
        "opiekun": "Anna Nowak",
        "kwota": 1230.5,
        "zaplacona": True,
    }
}


def find_invoice(pesel: str) -> dict[str, Any]:
    """The tool: it runs here, on real values, and never sees a token."""
    return INVOICES[pesel]


class StandInModel:
    """Plays the model: calls the tool with the PESEL's token, then answers from its result."""

    def __init__(self) -> None:
        """Start with nothing received."""
        self.received: list[list[Message]] = []

    def chat(self, messages: list[Message]) -> Message:
        """Answer as an API compatible with OpenAI's does, copying the tokens it was sent."""
        self.received.append(messages)
        last = messages[-1]
        if last["role"] == "tool":
            invoice = json.loads(last["content"])
            # A model may add the case its sentence needs to a person's token.
            client = invoice["klient"].replace(">", ":wołacz>")
            keeper = invoice["opiekun"].replace(">", ":dopełniacz>")
            text = (
                f"Szanowny Panie {client}, faktura na {invoice['kwota']} zł jest zapłacona. "
                f"W razie pytań proszę pisać do {keeper}."
            )
            return {"role": "assistant", "content": text}
        found = re.search(TOKEN_PATTERN.replace("[A-Z_]+", "PESEL"), last["content"])
        arguments = json.dumps({"pesel": found[0] if found else ""})
        function = {"name": "find_invoice", "arguments": arguments}
        call = {"id": "call_1", "type": "function", "function": function}
        return {"role": "assistant", "content": None, "tool_calls": [call]}


def ask(model: StandInModel, turn: MaskedTurn, question: str) -> str:
    """Answer one question, running the tool as often as the model asks for it."""
    system = {"role": "system", "content": token_instructions("pl")}
    messages = turn.mask_messages([{"role": "user", "content": question}])
    while True:
        # The last look before anything leaves: no value of the conversation may still be there.
        if leaked_tokens(messages, turn.mapping):
            raise MaskingUnavailableError("a value was left in the messages, so nothing was sent")
        reply = model.chat([system, *messages])
        messages.append(reply)
        if not reply.get("tool_calls"):
            return turn.restore(reply["content"])
        results = []
        for call in reply["tool_calls"]:
            arguments = turn.restore_data(json.loads(call["function"]["arguments"]))
            result = json.dumps(find_invoice(**arguments), ensure_ascii=False)
            results.append({"role": "tool", "tool_call_id": call["id"], "content": result})
        messages += turn.mask_messages(results)


def main() -> None:
    """Run the turn and print what the model got and what the reader gets."""
    anonymizer = Anonymizer(default_guards(with_ner=False))
    model = StandInModel()
    answer = ask(model, anonymizer.turn(), QUESTION)
    print("What the model received:")
    for message in model.received[-1][1:]:  # without the note about the tokens
        print(f"  {message['role']}: {message['content'] or message['tool_calls'][0]['function']}")
    print("What the reader gets:")
    print(f"  {answer}")


if __name__ == "__main__":
    main()
