"""What spares a guard work on a text: a first look before a costly rule, and reading once.

Most rules find nothing in most texts, and a pattern that starts with a label or a lookbehind is
tried at every character to learn that. A first look asks for something every match of the rule
holds, a piece of a word or a shape of digits, which takes a tenth of the time. It may pass a text
the rule finds nothing in; one that stops a text the rule would find something in is a leak, so
``tests/test_performance_r47.py`` proves the words from the patterns and tries the shapes.
"""

from __future__ import annotations

import contextlib
import functools
import re
from collections.abc import Callable, Iterable, Iterator
from contextvars import ContextVar
from typing import Any, TypeVar

#: What every match of a rule holds: a match of a pattern, or one of several words. The words are in
#: lowercase, and so is what a pattern among them is looked for in: ``(?i)`` takes ten times longer.
Needed = re.Pattern[str] | tuple[str | re.Pattern[str], ...]

#: Letters ``(?i)`` takes for "s" and "i" and :meth:`str.lower` does not turn into them.
_ALSO_S_OR_I = (("\u017f", "s"), ("\u0131", "i"), ("\u0130", "i"))


def lowered(text: str) -> str:
    """The text in lowercase, to look for words in as ``(?i)`` finds them."""
    return _lowered(text)[0]


def may_hold(needed: Needed | None, text: str, lowercase: str, words: str = "") -> bool:
    """Whether a rule that needs `needed` may find anything in a text, given in lowercase too.

    `words` are its :func:`distinct_words`, where a piece without a space is found sooner.
    """
    if needed is None:
        return True
    if isinstance(needed, tuple):
        for word in needed:  # a loop, as any() with a generator takes twice as long
            if isinstance(word, str):
                if word in (words if words and " " not in word else lowercase):
                    return True
            elif word.search(lowercase) is not None:
                return True
        return False
    return needed.search(text) is not None


#: Longer than any label up to the word it needs: "numer telefonu naszego stałego klienta" is 38.
LONGEST = 120


def spots(needed: Iterable[str | re.Pattern[str]], text: str) -> list[int] | None:
    """Return where each of the words ends, in order, or None where that cannot be told."""
    lowercase, words = lowered(text), distinct_words(text)
    if len(lowercase) != len(text):  # places in one are not places in the other
        return None
    found: list[int] = []
    for word in needed:
        if not isinstance(word, str):
            found.extend(match.end() for match in word.finditer(lowercase))
        elif word in (lowercase if " " in word else words):
            at = lowercase.find(word)
            while at >= 0:
                found.append(at + len(word))
                at = lowercase.find(word, at + 1)
    return sorted(found)


def near(
    needed: Iterable[str | re.Pattern[str]],
    pattern: re.Pattern[str],
    text: str,
    before: int = LONGEST,
) -> Iterator[re.Match[str]]:
    """Yield what ``finditer`` would, trying the pattern only around the words every match holds.

    For a costly rule whose words are ordinary ones, "klient" or "mail", so that a first look alone
    lets most texts through. A pattern that may open in the middle of a word is tried everywhere;
    a match of another starts where a word or a sign does, at most `before` characters before
    the end of the needed one.
    """
    opens_a_word = pattern.pattern.startswith(_OPENS_A_WORD)
    places = spots(needed, text) if opens_a_word else None
    if places is None:
        yield from pattern.finditer(text)
    else:
        yield from ending(places, pattern, text, before)


def ending(
    spots: Iterable[int], pattern: re.Pattern[str], text: str, before: int
) -> Iterator[re.Match[str]]:
    """Yield the matches that start at most `before` characters before the places, in order."""
    start = 0
    for spot in spots:
        start = max(start, spot - before)
        while (opens := _A_START.search(text, start, spot + 1)) is not None:
            match = pattern.match(text, opens.start())
            start = opens.end() if match is None else max(match.end(), opens.end())
            if match is not None:
                yield match


#: Where a word or a sign starts.
_A_START = re.compile(r"(?<![^\W_])\S|[^\w\s]")
#: How a pattern begins that finds nothing in the middle of one.
_OPENS_A_WORD = (r"\b", r"(?i:\b", r"(?<!\w)", r"(?<![\w", r"(?<![^\W_])", r"(?<![^\W\d_])")


#: The text the guards read now, and what was read in it for all of them.
_shared: ContextVar[tuple[str, dict[Any, tuple[Any, ...]]] | None] = ContextVar(
    "polanon_shared_reading", default=None
)

T = TypeVar("T")


@contextlib.contextmanager
def shared_reading(text: str) -> Iterator[None]:
    """Let the guards that read `text` inside share what :func:`read_once` marks.

    Nothing of the text is kept after the block.
    """
    before = _shared.set((text, {}))
    try:
        yield
    finally:
        _shared.reset(before)


def read_once(read: Callable[[str], Iterable[T]]) -> Callable[[str], tuple[T, ...]]:
    """Have a reader of a whole text read it once for all the guards of one pass.

    Three guards look for the tables of a text. Outside :func:`shared_reading`, as when a guard is
    called by itself, every call reads.
    """

    @functools.wraps(read)
    def once(text: str) -> tuple[T, ...]:
        shared = _shared.get()
        if shared is None or shared[0] is not text:
            return tuple(read(text))
        found = shared[1].get(read)
        if found is None:
            found = shared[1][read] = tuple(read(text))
        return found

    return once


@read_once
def _lowered(text: str) -> Iterable[str]:
    if not text.isascii():
        for letter, plain in _ALSO_S_OR_I:
            text = text.replace(letter, plain)
    yield text.lower()


@read_once
def _distinct_words(text: str) -> Iterable[str]:
    # In the order of the text, not of a set: the headings of a table come first, where a look for
    # one ends at once. A set put them anywhere, and reading one table took 22 or 32 ms by chance.
    yield " ".join(dict.fromkeys(lowered(text).split()))


def distinct_words(text: str) -> str:
    """Each word of a text once, in lowercase, to look for a piece of a word in.

    A piece without a space in it stands in the text if and only if it stands here, and this is a
    tenth as long, which counts when a hundred pieces are looked for.
    """
    return _distinct_words(text)[0]
