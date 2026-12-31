"""Send nothing when the masking fails, and check an answer before anybody reads it.

    pip install polanon
    python examples/refusal_offline.py

Three calls to a stand-in for a model, with a detector of the application's own: it knows the
company's client numbers. In the first all goes well. In the second the detector's database is down,
so the call is refused. In the third the model invents a person and an address, and the answer is
held back. All the data is invented.
"""

from __future__ import annotations

import json
import re

from polanon import (
    Anonymizer,
    Guard,
    MaskedTurn,
    MaskingUnavailableError,
    Span,
    default_guards,
    leaked_tokens,
    token_instructions,
)

QUESTION = "Jan Kowalski, klient ZK-2041, pyta o zwrot. Napisz do niego."


class ClientNumberGuard(Guard):
    """Finds the numbers of clients, "ZK-2041", that the company's database holds."""

    name = "client_number"
    entity_types = frozenset({"NUMER_ZK"})  # the type, and the label of its tokens

    def __init__(self) -> None:
        """Start with a database that answers."""
        self.clients: set[str] | None = {"ZK-2041", "ZK-2042"}

    def detect(self, text: str, enabled: set[str]) -> list[Span]:
        """Return a span for every client's number in the text."""
        if "NUMER_ZK" not in enabled:
            return []
        if self.clients is None:
            raise ConnectionError("the database of clients does not answer")
        return [
            Span(match.start(), match.end(), "NUMER_ZK", 1.0, self.name)
            for match in re.finditer(r"\bZK-\d{4}\b", text)
            if match[0] in self.clients
        ]


def ask(turn: MaskedTurn, question: str, answer: str) -> str:
    """Mask the question, "send" it and return the model's answer, which is given here."""
    messages = [
        {"role": "system", "content": token_instructions("pl")},
        *turn.mask_messages([{"role": "user", "content": question}]),
    ]
    body = json.dumps(messages, ensure_ascii=False)
    # The last look at what leaves: the names of tokens only, so it may be logged.
    leaked = leaked_tokens(body, turn.mapping)
    if leaked:
        raise MaskingUnavailableError(f"the request still holds the values of {leaked}")
    print(f"  sent:    {messages[-1]['content']}")
    return answer


def serve(anonymizer: Anonymizer, answer: str) -> None:
    """One call, as an application makes it: its answer is shown, held back or never asked for."""
    try:
        turn = anonymizer.turn()
        reply = ask(turn, QUESTION, answer)
    except MaskingUnavailableError as error:
        print("  sent:    nothing")
        print(f"  refused: {error}")
        return
    restored = turn.restore(reply)
    doubts = [f"{token} stands for nothing" for token in sorted(turn.unknown_tokens(reply))]
    for span in turn.sweep(restored).new_spans:
        doubts.append(
            f"nobody gave the model this {span.entity_type}: {restored[span.start : span.end]}"
        )
    print(f"  {'held:   ' if doubts else 'shown:  '} {restored}")
    for doubt in doubts:
        print(f"  why:     {doubt}")


def main() -> None:
    """Make the three calls."""
    guard = ClientNumberGuard()
    anonymizer = Anonymizer([guard, *default_guards(with_ner=False)])  # your own guard first

    print("All goes well:")
    serve(anonymizer, "Szanowny Panie <OSOBA_1:wołacz>, zwrot dla <NUMER_ZK_1> jest w drodze.")

    print("The database behind the detector is down:")
    guard.clients = None
    serve(anonymizer, "This answer is never asked for.")
    guard.clients = {"ZK-2041"}

    print("The model invents a person and an address:")
    serve(anonymizer, "Zwrot dla <OSOBA_7> potwierdzi biuro@example.com.")


if __name__ == "__main__":
    main()
