"""Running the guards over a text, and the checks a guard's output has to pass first.

Shared by the pipeline, the output sweep and the facade, which refuses a guard whose declared types
cannot label a token before it is ever run.
"""

from __future__ import annotations

import difflib
import inspect
import re
from collections.abc import Iterable
from typing import SupportsFloat, SupportsIndex, cast

from polanon._json import encodable
from polanon._quotes import without_quotes
from polanon._remembered import RulesMemory
from polanon._view import View
from polanon.guards._first_look import shared_reading
from polanon.guards.base import Guard
from polanon.policy import ENTITY_TYPES, LABEL_TO_ENTITY
from polanon.types import SingleStringError, Span, raised_in

#: What a custom entity type may be called. It becomes the label inside its tokens, and
#: TOKEN_PATTERN only recognises uppercase letters and underscores there: a type spelled any other
#: way produced tokens that restore could not find, and the original stayed in the answer.
_CUSTOM_TYPE_RE = re.compile(r"[A-Z][A-Z_]*")


#: Token labels of the built-in types. A custom type spelled like one would share its tokens:
#: a guard's "OSOBA" made "<OSOBA_2>" a second person, and every count filed it as one.
_BUILT_IN_LABELS = frozenset(ENTITY_TYPES.values()) - frozenset(ENTITY_TYPES)


def detect(text: str, view: View | None, enabled: set[str], guards: list[Guard]) -> list[Span]:
    """Run every guard over the text and return their spans, unmerged, in original coordinates.

    `view` is the text's :func:`~polanon._view.detection_view`, computed once by the caller. A
    guard that reviews its spans once it knows what the others found, as the NER guard with its
    ML filter does, gets to do so before they are returned.

    The quotation marks around a name are left out of it once the guard is done (see
    :mod:`polanon._quotes`): the review reads the spans it was fitted on, and whatever comes
    next, the names of courts and offices, the merging and the tokens, reads the name alone.
    """
    # Half of an emoji a tool cut is no text spaCy takes: its error refused the whole call.
    seen = encodable(text if view is None else view.text)
    with shared_reading(seen):
        found = _found_by(guards, seen, enabled)
    detected: list[Span] = []
    for index, (guard, spans) in enumerate(zip(guards, found, strict=True)):
        review = getattr(guard, "_review", None)
        if review is not None:
            others = [span for at, other in enumerate(found) if at != index for span in other]
            try:
                spans = review(seen, spans, others)
            except Exception as exc:
                raised_in(exc, guard)
                raise
        spans = without_quotes(spans, seen)
        detected.extend(spans if view is None else [view.to_original(span) for span in spans])
    return detected


def _found_by(guards: list[Guard], text: str, enabled: set[str]) -> list[list[Span]]:
    """Return what each guard finds, from its memory where it has one and read the text before."""
    found: list[list[Span]] = []
    key = None
    asked: RulesMemory | None = None
    for guard in guards:
        memory: RulesMemory | None = getattr(guard, "_memory", None)  # any object with a detect()
        if memory is not asked:
            asked, key = memory, None if memory is None else memory.key(text, enabled)
        spans = None if memory is None or key is None else memory.found(key, guard.name)
        if spans is None:
            read = _spans_of(guard, text, enabled)
            spans = [span for span in read if _usable(span, guard, len(text))]
            if memory is not None and key is not None:
                memory.keep(key, guard.name, spans)
        found.append(spans)
    return found


def _spans_of(guard: Guard, text: str, enabled: set[str]) -> list[Span]:
    """Run one guard. A ``detect`` that ends without a ``return`` gives None: say so by name.

    An error of the guard's own goes on as it is, with a note of which guard raised it.
    """
    try:
        spans: object = guard.detect(text, enabled)
    except Exception as exc:
        raised_in(exc, guard)
        raise
    if spans is None:
        raise TypeError(
            f"guard {guard.name!r} returned None: detect() returns a list of Span, [] for none"
        )
    if inspect.iscoroutine(spans):
        spans.close()  # nothing will await it, which Python would warn about as well
        raise TypeError(
            f"guard {guard.name!r} has an async detect(): write it as a plain def, which runs in a "
            "worker thread when anonymize() is awaited"
        )
    if not isinstance(spans, Iterable):
        raise TypeError(
            f"guard {guard.name!r} returned {type(spans).__name__}: detect() returns a list of "
            "Span, [] for none"
        )
    return cast("list[Span]", spans)


def _usable(span: Span, guard: Guard, length: int) -> bool:
    """Check a span before the pipeline trusts it; an empty one is skipped.

    A guard with an off-by-one would otherwise corrupt the text without a sound: Python slices take
    a negative start from the end, and the document went out with half of it repeated.

    Raises:
        TypeError: for anything but a Span, such as a tuple.
        ValueError: when the span lies outside the text, or its type cannot be a token label.
    """
    if not hasattr(span, "entity_type"):
        raise TypeError(
            f"guard {guard.name!r} returned a list with {type(span).__name__} in it: detect() "
            "returns Span(start, end, entity_type, score, source) objects"
        )
    if type(span.start) is not int or type(span.end) is not int or type(span.score) is not float:
        _check_numbers(span, guard)
    if not isinstance(span.entity_type, str):
        raise TypeError(
            f"guard {guard.name!r} returned a span whose entity_type is of type "
            f"{type(span.entity_type).__name__}: a type is a str, such as 'PERSON'"
        )
    if not 0 <= span.start <= span.end <= length:
        raise ValueError(
            f"guard {guard.name!r} returned the span {span.start}..{span.end}, "
            f"outside a text of {length} characters: count start and end in the text detect() "
            "is given, end exclusive, as re.Match.span() does"
        )
    problem = custom_type_problem(span.entity_type)
    if problem is not None:
        raise ValueError(f"guard {guard.name!r} returned the entity type {problem}")
    return span.start < span.end


def _check_numbers(span: Span, guard: Guard) -> None:
    """Refuse places and a score that are no numbers; numpy's own are taken as Python's are."""
    for name, value, kind in (
        ("start", span.start, SupportsIndex),
        ("end", span.end, SupportsIndex),
        ("score", span.score, SupportsFloat),
    ):
        if not isinstance(value, kind):
            what = "a number up to 1.0" if name == "score" else "an int, a place in the text"
            raise TypeError(
                f"guard {guard.name!r} returned a span whose {name} is of type "
                f"{type(value).__name__}: it is {what}"
            )


def custom_type_problem(entity_type: str) -> str | None:
    """Return why `entity_type` cannot name a custom type, or None when it can.

    The message completes "returned the entity type" or "declares the entity type", so a guard's
    author reads what to rename and why.
    """
    if entity_type in ENTITY_TYPES:
        return None
    if not _CUSTOM_TYPE_RE.fullmatch(entity_type):
        return (
            f"{entity_type!r}. A custom type becomes the label of its tokens, so it must be "
            "uppercase letters and underscores, such as 'EMPLOYEE_ID'."
        )
    if entity_type in _BUILT_IN_LABELS:
        return (
            f"{entity_type!r}, which is the token label of a built-in type, so its tokens would "
            "read as that type. Name it differently, such as 'EMPLOYEE_ID'."
        )
    return None


def guard_list(guards: object) -> list[Guard]:
    """The guards as a list, or a TypeError that names the slip: a function, one guard, a class."""
    if not isinstance(guards, Iterable):
        name = getattr(guards, "__name__", None)
        if name is not None:
            raise TypeError(f"guards takes a list of guards, not {name}: call it, {name}()")
        raise TypeError(f"guards takes a list of guards: pass [{type(guards).__name__}(...)]")
    listed = list(guards)
    for guard in listed:
        if isinstance(guard, type):
            raise TypeError(f"guards takes instances: pass {guard.__name__}(), not the class")
        if not hasattr(guard, "detect"):
            raise TypeError(
                f"guards takes a list of guards, not of {type(guard).__name__}: start from "
                "default_guards(), and see polanon.Guard for one of your own"
            )
    return listed


def entity_types(enabled: object, declared: frozenset[str]) -> set[str]:
    """Return the entity types to look for as a set, once each of them is known to exist.

    Args:
        enabled: what the caller gave as `enabled`.
        declared: the custom types the guards declare.

    Raises:
        TypeError: for anything but a list or a set of names.
        ValueError: for a single string, and for a type nothing would find.
    """
    if isinstance(enabled, str):
        raise SingleStringError(
            "enabled takes a set of entity types, not a single string: pass {'PESEL'}, or read "
            "a comma-separated list with polanon.policy.enabled_entities"
        )
    if not isinstance(enabled, Iterable):
        raise TypeError(
            "enabled takes a set of entity types, such as {'PESEL'}, not "
            f"{type(enabled).__name__}"
        )
    listed = list(enabled)
    for entity_type in listed:
        if not isinstance(entity_type, str):
            raise TypeError(
                "enabled takes the names of entity types, such as 'PESEL', not "
                f"{type(entity_type).__name__}"
            )
    unknown = set(listed) - set(ENTITY_TYPES) - declared
    if unknown:
        raise ValueError(_unknown_types(unknown, declared))
    return set(listed)


def _unknown_types(unknown: set[str], declared: frozenset[str]) -> str:
    """Say which entity types are unknown, and which ones were probably meant."""
    known = [*ENTITY_TYPES, *sorted(declared)]
    meant = []
    for name in sorted(unknown):
        upper = name.upper()
        close = difflib.get_close_matches(upper, known, n=1, cutoff=0.75)
        found = upper if upper in known else LABEL_TO_ENTITY.get(upper, *close[:1])
        if found is not None:
            meant.append(f"{found!r} for {name!r}")
    hint = f" Did you mean {', '.join(meant)}?" if meant else ""
    return (
        f"unknown entity types {sorted(unknown)}: nothing would mask them.{hint} The built-in "
        f"types are {', '.join(ENTITY_TYPES)}; a custom guard lists its own in "
        "Guard.entity_types."
    )
