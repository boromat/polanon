"""Restore an answer while it streams, with nothing to install or pay for.

    pip install polanon
    python examples/streaming_offline.py

A provider cuts its stream wherever it likes, also in the middle of a token. The script prints each
piece as it came and what the reader is shown for it: the restorer holds back whatever could still
grow into a token. To use a real model, take the pieces from your provider's stream, as
``examples/openai_chat.py`` and ``examples/anthropic_chat.py`` do. All the data is invented.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from polanon import Anonymizer, default_guards

QUESTION = "Potwierdź Janowi Kowalskiemu, PESEL 50810112354, że umowa jest gotowa."

#: What a model might answer, cut the way a provider cuts it.
ANSWER = ["Szanowny Panie <OSO", "BA_1:woł", "acz>, umowa dla PESEL ", "<PESEL_1", "> jest gotowa."]


def restored(pieces: Iterable[str], mapping: dict[str, str]) -> Iterator[tuple[str, str]]:
    """Yield each piece with what may be shown for it; the last one is what was still held back."""
    restorer = Anonymizer.stream_restorer(mapping)
    for piece in pieces:
        yield piece, restorer.feed(piece)
    yield "", restorer.flush()


def main() -> None:
    """Mask the question, then show the answer as it comes and as the reader sees it."""
    masked = Anonymizer(default_guards(with_ner=False)).anonymize_sync(QUESTION)
    print(f"Sent to the model: {masked.anonymized}")
    shown = []
    for piece, text in restored(ANSWER, masked.mapping):
        print(f"  {piece!r} -> {text!r}")
        shown.append(text)
    print(f"What the reader gets: {''.join(shown)}")


if __name__ == "__main__":
    main()
