"""Guard interface.

A guard is a deterministic, local detector that returns spans in original text coordinates.
"""

from abc import ABC, abstractmethod
from bisect import bisect_right
from collections.abc import Container
from itertools import accumulate

from polanon._remembered import RulesMemory
from polanon.types import Span, check_text


class Guard(ABC):
    """A deterministic, local detector returning spans in original text coordinates."""

    name: str = "guard"
    #: Entity types this guard produces beyond the built-in ones in `polanon.policy.ENTITY_TYPES`.
    #: An Anonymizer enables them by default and accepts them in `enabled`. A custom type becomes
    #: the label of its tokens, so it is spelled in uppercase letters and underscores.
    entity_types: frozenset[str] = frozenset()
    #: What this guard found in the latest texts. Set by ``default_guards`` for the guards of rules
    #: alone: they read nothing but the text, which cannot be told of a guard of your own.
    _memory: RulesMemory | None = None

    @abstractmethod
    def detect(self, text: str, enabled: set[str]) -> list[Span]:
        """Return spans for entity types in `enabled` only. Must be side-effect free and fast."""


def check_detect(text: object, enabled: object) -> None:
    """Raise TypeError for what a guard called on its own cannot read, naming the argument.

    A single string for `enabled` is refused too: "PESEL" in it is True, and so is "ORG" in "FORGE".
    """
    if not isinstance(text, str):
        check_text(text)
    if isinstance(enabled, str | bytes) or not isinstance(enabled, Container):
        given = "a single string" if isinstance(enabled, str) else type(enabled).__name__
        raise TypeError(f"enabled is a set of entity types, such as {{'PESEL'}}, not {given}")


def not_found_yet(spans: list[Span], known: list[Span]) -> list[Span]:
    """Return the `spans` that lie in none of the same type in `known`, nor in one before them.

    One value is found once: a rule that reads the name of a column and one that reads a label
    right before a value both find the first value of the column.
    """
    kept: list[Span] = []
    for entity_type in {span.entity_type for span in spans}:
        placed = sorted((s.start, s.end) for s in known if s.entity_type == entity_type)
        starts = [start for start, _ in placed]
        ends = list(accumulate((end for _, end in placed), max))
        reached = 0
        for span in sorted(span for span in spans if span.entity_type == entity_type):
            before = bisect_right(starts, span.start)
            if (before and ends[before - 1] >= span.end) or span.end <= reached:
                continue
            kept.append(span)
            reached = span.end
    return kept
