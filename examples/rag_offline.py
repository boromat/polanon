"""A search index that holds tokens only, without a framework, a key to pay for or a network.

    pip install polanon
    python examples/rag_offline.py

Tokens computed from a secret key are the same in every document and every question, so a masked
question finds the masked passages about the same person, in any grammatical case. The index below
counts shared tokens, as a stand-in for an embedder and a vector store; what the tokens stand for
lies in a mapping store, apart from the index. ``examples/haystack_rag.py`` does the same in a
Haystack pipeline. A stable token carries no case, so a passage that was found shows a name in the
form it was first written in. All the data is invented.
"""

from __future__ import annotations

import secrets

from polanon import (
    Anonymizer,
    InMemoryMappingStore,
    Pseudonyms,
    default_guards,
    stored_mapping,
    tokens_in,
)

PASSAGES = [
    "Umowę z Firmą Kot Sp. z o.o. podpisał Jan Kowalski.",
    "Pełnomocnikiem Jana Kowalskiego jest Anna Nowak, tel. 600 100 200.",
    "Piotr Zieliński zgłosił awarię drukarki.",
]
QUESTION = "Kto jest pełnomocnikiem Jana Kowalskiego?"


class StandInIndex:
    """Keeps the masked passages and finds those that share a token with the question."""

    def __init__(self) -> None:
        """Start empty."""
        self.passages: list[str] = []

    def add(self, passage: str) -> None:
        """Keep one passage; a real index would keep its embedding too."""
        self.passages.append(passage)

    def search(self, question: str) -> list[str]:
        """The passages that name somebody or something the question names."""
        return [text for text in self.passages if tokens_in(text) & tokens_in(question)]


def main() -> None:
    """Index the passages, ask the question, and print what the index and the reader see."""
    # A key made up for this run. In production: 32 random bytes per company from a secret
    # manager, the same in every process that indexes or asks.
    key = secrets.token_bytes(32)
    store = InMemoryMappingStore()  # in production, an encrypted table of yours
    pseudonyms = Pseudonyms(key, collisions=store.collisions)
    anonymizer = Anonymizer(default_guards(with_ner=False), pseudonyms=pseudonyms)

    index = StandInIndex()
    for passage in anonymizer.index_chunks(PASSAGES, store).texts:
        index.add(passage)
    print("In the index:")
    for passage in index.passages:
        print(f"  {passage}")

    question = anonymizer.mask_query(QUESTION, store)
    found = index.search(question.anonymized)
    print(f"The question, masked:\n  {question.anonymized}")
    mapping = question.mapping | stored_mapping(store, question.anonymized, *found)
    print("Found, restored for the reader:")
    for passage in found:
        print(f"  {Anonymizer.restore(passage, mapping)}")


if __name__ == "__main__":
    main()
