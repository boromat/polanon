r"""Reading and writing JSON a masked value goes back into, without breaking it.

A tool's result is masked value by value and written as JSON again. The standard module reads the
half of an emoji a tool cut, ``"\ud83d"``, as a character no request can carry, a number past a
float's range, ``1e999``, as infinity, which is no JSON, and rounds a long fraction. Here a number
is written back as it was read, and half a character as the escape it came as.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

#: Halves of a character above U+FFFF on their own: Python holds one, UTF-8 does not.
_LONE_SURROGATE = re.compile("[\ud800-\udfff]")
#: What may stand before a JSON text: its own white space and a byte order mark.
_BLANK = " \t\r\n\ufeff"
#: A string of a JSON text, its quotes with it.
_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')


class _Number(float):
    """A number of a JSON text a float does not write back the same, with how it was written."""

    written: str


def _number(written: str) -> float:
    value = float(written)
    if repr(value) == written:
        return value
    number = _Number(value)
    number.written = written
    return number


class RepeatedKeys(dict[str, Any]):
    """An object of a JSON text that has a key twice: the last value of each, and all the pairs."""

    pairs: list[tuple[str, Any]]


def _with_every_pair(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    held = dict(pairs)
    if len(held) == len(pairs):
        return held
    repeated = RepeatedKeys(held)
    repeated.pairs = pairs
    return repeated


def json_container(text: str, *, every_pair: bool = False) -> Any:
    """Return the object or array `text` holds as JSON, or None for any other text.

    A byte order mark before it is left out, as a tool that read a file saved by Windows keeps it.

    Args:
        text: the text to read.
        every_pair: give an object with a key written twice as :class:`RepeatedKeys`, for a reader
            that must not miss the value only the text still has.

    Raises:
        RecursionError: for one nested deeper than the parser goes.
    """
    text = text.lstrip(_BLANK)
    if text[:1] not in ("{", "["):
        return None
    try:
        parsed = json.loads(
            text, parse_float=_number, object_pairs_hook=_with_every_pair if every_pair else None
        )
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict | list) else None


def json_written(value: Any) -> str:
    """Write a value :func:`json_container` read, as :func:`json.dumps` does but for its numbers."""
    return sendable(_written(value))


def _written(value: Any) -> str:
    if isinstance(value, _Number):
        return value.written
    if isinstance(value, dict):
        return "{" + ", ".join(f"{_written(k)}: {_written(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(map(_written, value)) + "]"
    return json.dumps(value, ensure_ascii=False)


def sendable(written: str) -> str:
    r"""Return a JSON text with each half of a character as its escape, ``\ud83d``."""
    return _LONE_SURROGATE.sub(lambda half: f"\\u{ord(half[0]):04x}", written)


def encodable(text: str) -> str:
    """Return `text` with each half of a character read as U+FFFD, character for character."""
    return _LONE_SURROGATE.sub("\ufffd", text)


def json_strings(text: str, change: Callable[[str], str]) -> str:
    """Return a JSON text with `change` applied to what each of its strings holds.

    A string `change` leaves alone, and all between the strings, stays as written.
    """

    def changed(match: re.Match[str]) -> str:
        held = json.loads(match[0])
        new = change(held)
        return match[0] if new == held else sendable(json.dumps(new, ensure_ascii=False))

    return _STRING.sub(changed, text)


#: A block of code in Markdown, as a model wraps the JSON it was asked for.
_FENCED = re.compile(r"(?ms)^([ \t]*```[^\n`]*\n)(.*?)(?=^[ \t]*```)")


def as_read(value: str) -> str:
    r"""Return a value a JSON text wrote, ``Zak\u0142ad \"Wichura\"``, as the string it stands for.

    A value masked out of a text that is JSON is held as that text wrote it, escapes and all, so
    that the text comes back as it was. Put into a string that is then written as JSON, it would be
    escaped a second time, and the answer held ``\\u0141ukasz`` with its backslash. A value with no
    backslash, or one that is no content of a JSON string, such as ``C:\Users``, is returned as it
    is.
    """
    if "\\" not in value:
        return value
    try:
        read = json.loads(f'"{value}"')
    except ValueError:
        return value
    return read if isinstance(read, str) else value


def restored_in(
    text: str, plain: Callable[[str], str], read: Callable[[str], str] | None = None
) -> str:
    """Return a text with its values put back by `plain`, and the JSON in it still JSON.

    A text that is a JSON object or array has them put back into its strings, escaped, and so does
    a fenced block of a longer text that holds one.

    Args:
        text: an answer, or any text with tokens.
        plain: puts the values back into a text as it stands.
        read: puts them back into what a string of the JSON holds, which is escaped afterwards:
            each value through :func:`as_read`, or one a JSON text wrote is escaped twice.
            Without it `plain` is used there too.
    """
    inside = plain if read is None else read

    def held(value: str) -> str:
        return restored_in(value, inside)

    def container(value: str) -> bool:
        try:
            return json_container(value) is not None
        except RecursionError:
            return False  # nested past what the parser reads: restored as any other text

    if container(text):
        return json_strings(text, held)
    pieces: list[str] = []
    cursor = 0
    for block in _FENCED.finditer(text):
        if container(block[2]):
            pieces += [plain(text[cursor : block.start(2)]), json_strings(block[2], held)]
            cursor = block.end(2)
    pieces.append(plain(text[cursor:]))
    return "".join(pieces)
