"""Initials alone name nobody in the text: the model's guess never masks a half of them."""

from __future__ import annotations

import pytest

from polanon.guards.ner import whole_initials
from polanon.types import Span


def _masked(text: str, *found: str, paranoid: bool = False) -> list[str]:
    spans = [
        Span(text.index(part), text.index(part) + len(part), "PERSON", 0.85, "spacy_ner")
        for part in found
    ]
    return [text[s.start : s.end] for s in whole_initials(text, spans, paranoid=paranoid)]


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Powód J.K. oraz pozwana A.N. zawarli ugodę.", ["K.", "A.N."]),
        ("Pan K. oraz świadek R. S. zeznali.", ["K.", "R. S."]),
        ("Oskarżony M.K. milczał.", ["K"]),
    ],
)
def test_initials_alone_stay_readable_whole(text, found):
    assert _masked(text, *found) == []


def test_paranoid_masks_the_whole_run_of_initials():
    text = "Powód J.K. oraz pozwana A.N. zawarli ugodę."
    assert _masked(text, "K.", "A.N.", paranoid=True) == ["J.K.", "A.N."]


def test_a_name_with_initials_is_masked_with_them():
    assert _masked("Umowa z J. Kowalski i innymi", "J. Kowalski") == ["J. Kowalski"]
    assert _masked("Umowa z Jan K. i innymi", "Jan K.") == ["Jan K."]


def test_initials_after_a_name_are_that_persons():
    assert _masked("Autor Kowalski J. K. podpisał", "K.") == ["J. K."]
    assert _masked("Autor Lindqvist J. K. podpisał", "Lindqvist", "J. K.") == ["Lindqvist", "J. K."]


def test_initials_before_a_name_are_that_persons():
    assert _masked("Umowa z J. Kowalski i innymi", "J.") == ["J."]
    assert _masked("Umowa z J. K. Kowalski i innymi", "J.") == ["J. K."]
    assert _masked("Umowa z J. Lindqvist i innymi", "J.", "Lindqvist") == ["J.", "Lindqvist"]
    assert _masked("Pozwana A.N. Powód milczał", "N.") == []


def test_other_types_are_left_as_they_were():
    span = Span(0, 2, "ORG", 0.85, "spacy_ner")
    assert whole_initials("K. zapłaci", [span]) == [span]
