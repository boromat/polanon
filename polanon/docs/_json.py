"""The strings and the numbers of a JSON text, each where it stands and under the key it has."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from typing import NamedTuple

from polanon.docs._cells import with_lost_zeros

#: What a JSON text is made of, but for its blanks and its commas.
_PIECE = re.compile(
    r'"(?P<text>(?:[^"\\]|\\.)*)"|(?P<number>-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|(?P<mark>[{}\[\]:])',
    re.DOTALL,
)


class Value(NamedTuple):
    """A string without its quotes, or a number.

    Attributes:
        start: where it starts in the text.
        end: where it ends.
        number: whether it is a number.
        text: how it reads: as it is written, but for a PESEL that lost its zeros.
    """

    start: int
    end: int
    number: bool
    text: str


def is_json(raw: str) -> bool:
    """Whether a text is JSON, or JSON values one after another, such as a record in each line."""
    decoder = json.JSONDecoder()
    position = len(raw) - len(raw.lstrip())
    if position == len(raw):
        return False
    try:
        while position < len(raw):
            _, position = decoder.raw_decode(raw, position)
            position = _BLANK.match(raw, position).end()  # type: ignore[union-attr]
    except (ValueError, RecursionError):
        return False
    return True


_BLANK = re.compile(r"\s*")


def values_in(raw: str) -> Iterator[Value]:
    """Every string and number of a JSON text, the keys among them, in order."""
    #: Whether the word "PESEL" names what each open object or list holds, and what comes next.
    under: list[bool] = []
    named = False
    last = ""
    for match in _PIECE.finditer(raw):
        mark = match["mark"]
        if mark is None:
            number = match["number"] is not None
            start, end = match.span("number" if number else "text")
            text = raw[start:end]
            yield Value(start, end, number, with_lost_zeros(text, labelled=named))
            last = "" if number else text
        elif mark == ":":
            named = "pesel" in last.lower() or (bool(under) and under[-1])
        elif mark in "{[":
            under.append(named)
        elif under:
            under.pop()
            named = bool(under) and under[-1]


def with_zeros(raw: str) -> str:
    """Return a JSON text with every PESEL that lost its zeros whole, a number as a string."""
    pieces: list[str] = []
    position = 0
    for value in values_in(raw):
        if value.text != raw[value.start : value.end]:
            pieces += [
                raw[position : value.start],
                f'"{value.text}"' if value.number else value.text,
            ]
            position = value.end
    return "".join([*pieces, raw[position:]]) if pieces else raw
