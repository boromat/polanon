"""The last check before a call leaves: does any value the mapping hides still go out?

It is independent of how the payload was masked, so an application that builds its own payloads,
replays history or adds attachments can run it on exactly what it is about to send. The gateway
runs it on every request.
"""

from __future__ import annotations

import json
import re
from collections import deque
from collections.abc import Callable, Iterator, Mapping, Set
from typing import Any

from polanon._json import RepeatedKeys, json_container
from polanon._matching import SHORT_NUMBER, type_of
from polanon._note import NOTES
from polanon.guards._fields import kind_of
from polanon.guards.names_pl import reads_as_a_name
from polanon.pipeline import known_values_in, tokens_of_whole_values_in
from polanon.types import MaskingUnavailableError, check_function, check_mapping

#: Fields whose value names something in the API or in code rather than saying anything: an id, a
#: type, a role, a model, a tool's name, the parameters a tool requires. The masking leaves them
#: as they are, and so does the check.
_NAMING_FIELDS = frozenset(
    {
        "id",
        "tool_call_id",
        "call_id",
        "item_id",
        "type",
        "role",
        "model",
        "object",
        "name",
        "required",
    }
)
#: A name from code: one word of letters, digits and ``_ . : / -``, with no space.
_CODE_NAME = re.compile(r"[\w.:/-]+")


#: A name of a person written as one: "Kowalski", "Nowak-Lis". What a tool is called, "get_weather"
#: or "Search", is none by its letters or by the lists of names.
_A_PERSONS_NAME = re.compile(r"[^\W\d_]{2,}(?:-[^\W\d_]+)?")


#: A value that is one number and nothing else, in any grouping: "+48 601 234 567", "PL61 1090 ...".
_ONE_NUMBER = re.compile(r"\(?(?:PL|\+)?\s?\d[\d\s().\-/\u2013]*")


def known_numbers(mapping: Mapping[str, str]) -> dict[str, tuple[str, str]]:
    """The values of a mapping that JSON may keep as a number: its digits -> the token and value.

    A Polish phone number is known with and without its 48, and any number without the zeros in
    front, which a number loses. One shorter than :data:`~polanon._matching.SHORT_NUMBER` digits
    is left out: a PIN of 4321 says nothing about a count of 4321.
    """
    found: dict[str, tuple[str, str]] = {}
    for token, value in mapping.items():
        if value == token or not _ONE_NUMBER.fullmatch(value):
            continue
        digits = "".join(char for char in value if char.isdigit())
        forms = [digits, digits.lstrip("0")]
        if type_of(token) == "PHONE":
            national = digits.removeprefix("00")
            if len(national) == 11:
                national = national.removeprefix("48")
            forms += [national, f"48{national}"]
        for form in forms:
            if len(form) >= SHORT_NUMBER:
                found.setdefault(form, (token, value))
    return found


def digits_of(number: float) -> str | None:
    """The digits of a whole number, or None for a fraction, a negative one and a boolean.

    A column of numbers with a gap in it comes from pandas as floats, 601234567.0.

    Raises:
        MaskingUnavailableError: for a number longer than Python writes out, 4300 digits unless
            :func:`sys.set_int_max_str_digits` says otherwise: nothing can read what it holds.
    """
    if isinstance(number, bool) or number < 0:
        return None
    if isinstance(number, float) and not (number.is_integer() and number < 2**53):
        return None
    try:
        return str(int(number))
    except ValueError:
        raise MaskingUnavailableError(
            "a number with too many digits to be read was not checked, so it may not be sent: "
            "make it a string"
        ) from None


def leaked_tokens(
    payload: Any, mapping: Mapping[str, str], *, default: Callable[[Any], Any] | None = None
) -> list[str]:
    """Return the tokens whose original value would still go out in `payload`.

    The last check before a call leaves the machine, independent of how the payload was masked:
    every text of the payload, whatever field it sits in, is searched for every value of the
    mapping by the rules the masking itself follows, so a short number inside a date or a short
    surname inside a longer word does not count, as it would not be masked either. Only tokens
    are returned, never values, so the result may be logged.

    It reads the payload as the masking does. A text that is a JSON object or array, such as a
    tool's arguments or result, is searched value by value. Names from code are left alone, as
    the masking leaves them: a key written as a field name, ``tool_call_id`` or ``attributes``,
    and an id, a type, a role, a model or a tool's name written without spaces, such as
    ``call_00_Ab3`` or ``reasoning.text``. A key with a space in it, ``"Jan Kowalski"``, is a text
    and is searched. A number is compared whole with the values that are numbers. A `name` that
    reads as a first name or a surname, ``{"name": "Kowalski"}``, is searched all the same.

    The note of :func:`~polanon.token_instructions` is the library's own text, so it is searched
    nowhere it stands, word for word, in the payload: a person called Token or Dane does not make
    a request with the note a leak. What the caller wrote before and after it is searched.

    Bytes are read as text, and sets as lists. An object of a JSON text with a key written twice
    has both values searched. An object of any other type, a date, a `Decimal` or a client's own
    message class, goes through `default` first, as in :meth:`MaskedTurn.mask_data`, and is refused
    without one: an empty list would say that nothing leaks from what nobody read.

    Args:
        payload: what is about to be sent: a text, or a JSON-like value such as a request body.
        mapping: token -> original value, the whole mapping the payload was masked with. With
            none in it there is nothing to look for, and the payload is not read.
        default: turns an object that is not JSON-like into one, such as ``str`` for dates: the
            function the payload is written as JSON with.

    Returns:
        The leaked tokens, sorted; an empty list when nothing leaks. A part of a value left on its
        own, "Kowalski" of "Jan Kowalski", is reported as the token of the value, and so is a number
        written without its +48, its PL or the zeros in front of a PESEL, and, after its label, of
        a KRS number.

    Raises:
        MaskingUnavailableError: for a payload nested too deeply to be read, or with a number too
            long to be, which nothing checked.
        TypeError: for a `mapping` that is not one of texts, such as a whole result in its place,
            and for an object that is not JSON-like when no `default` is given.
    """
    check_mapping(mapping, required=True)
    check_function("default", default, "str")
    try:
        return _leaked(payload, mapping, default)
    except RecursionError:
        raise MaskingUnavailableError(
            "the payload is nested too deeply to be checked, so it may not be sent: flatten it"
        ) from None


def _leaked(
    payload: Any, mapping: Mapping[str, str], default: Callable[[Any], Any] | None
) -> list[str]:
    values = {token: value for token, value in mapping.items() if value != token}
    if not values:
        return []
    # A placeholder the caller typed stands for itself and shelters nothing, so a value written
    # inside it, a password typed as "<ADMIN_2024>", is found; the masking reads it so too.
    # Left out of the mapping, it read as a token of another conversation and hid the value.
    standing = {token: value for token, value in mapping.items() if value == token}
    searched = {**standing, **values}
    leaked: set[str] = set()
    numbers = known_numbers(values)
    for held in _read(payload, None, default):
        if not isinstance(held, str):
            digits = digits_of(held)
            if digits in numbers:
                leaked.add(numbers[digits][0])
            continue
        for text in _without_the_note(held):
            found = known_values_in(text, searched) if text else []
            if found:
                leaked.update(token for _, _, token in found)
                leaked.update(tokens_of_whole_values_in(text, searched))
    return sorted(leaked)


def _without_the_note(text: str) -> list[str]:
    """The text in the pieces around the note about tokens, which is searched in none of them.

    The note is the library's, word for word, and says nothing of anybody; a mapping may still
    hold a person called Token or Dane, and a request with the note was then refused for a word
    of it. What stands before the note and after it is searched apart, so nothing is put together
    across it.
    """
    pieces = [text]
    for note in NOTES.values():
        if note in text:
            pieces = [part for piece in pieces for part in piece.split(note)]
    return pieces


def _read(value: Any, field: Any, default: Callable[[Any], Any] | None) -> Iterator[str | float]:
    """Every text and number of a JSON-like value the last check reads; see `leaked_tokens`.

    A text and bytes that hold JSON are read value by value, those under a key written twice too:
    a parser keeps the last of them, and what is sent has both.
    """
    if isinstance(value, bytes | bytearray | memoryview):
        value = _decoded(bytes(value))
    if isinstance(value, str):
        if field in _NAMING_FIELDS and _CODE_NAME.fullmatch(value):
            if field != "name" or not value[0].isupper() or not _A_PERSONS_NAME.fullmatch(value):
                return
            if reads_as_a_name(value):
                yield value
            return
        parsed = json_container(value, every_pair=True)
        if parsed is None:
            yield value
            if _SHORT_KRS.fullmatch(value) and _names_a_krs(field):
                yield f"KRS {value.strip()}"
        else:
            yield from _read(parsed, None, default)
    elif isinstance(value, Mapping):
        pairs = value.pairs if isinstance(value, RepeatedKeys) else value.items()
        for key, item in pairs:
            if isinstance(key, str) and not _CODE_NAME.fullmatch(key):
                yield key
            yield from _read(item, key, default)
    elif isinstance(value, list | tuple | deque | Set):
        for item in value:
            yield from _read(item, field, default)
    elif isinstance(value, int | float):
        yield value
    elif value is not None:
        kind = type(value).__name__
        if default is None:
            raise TypeError(
                f"leaked_tokens cannot read a {kind}, so it cannot tell whether a value leaks in "
                "it: pass what will be sent, or default=str"
            )
        converted = default(value)
        if converted is value:
            raise TypeError(f"default returned the {kind} it was given")
        yield from _read(converted, field, default)


#: A KRS number of 5 to 9 digits, without the zeros it starts with.
_SHORT_KRS = re.compile(r"\s*\d{5,9}\s*")


def _names_a_krs(field: Any) -> bool:
    return isinstance(field, str) and kind_of(field) == "KRS"


def _decoded(raw: bytes) -> str:
    """Read bytes as the body of a request is: UTF-8 or UTF-16, or else cp1250."""
    try:
        return raw.decode(json.detect_encoding(raw))
    except UnicodeDecodeError:
        return raw.decode("cp1250", "replace")
