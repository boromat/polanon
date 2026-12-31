"""Hashes and UUIDs, whose digits are nobody's NIP or phone.

A SHA-1 has nine digits in a row between two letters often enough: one hash in eleven lost a piece
of itself to the rule for phones or for a NIP, and a commit could no longer be looked up.
"""

import re
from bisect import bisect_right

from polanon.types import Span

#: A run of sixteen hexadecimal characters or more in one letter case, with letters in two places at
#: least. An account, "DE89370400440532013000", has all of its letters in front, and a number glued
#: to a word is shorter or has other letters.
_HASH = re.compile(
    r"(?<![^\W_])(?=[0-9a-fA-F]{16})(?=[0-9]*[a-fA-F]+[0-9]+[a-fA-F])(?:[0-9a-f]+|[0-9A-F]+)(?![^\W_])"
)
_UUID = re.compile(r"(?<![\w-])[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}(?![\w-])")

#: What a text holds that has either.
_MAY_HOLD_ONE = re.compile(r"[0-9a-fA-F]{16}|-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")

#: What a hash may hold by chance: identifiers of digits alone, and "ada" between two digits.
_BY_CHANCE = frozenset({"PESEL", "NIP", "REGON", "PHONE", "CREDIT_CARD", "PERSON"})


def without_pieces_of_hashes(text: str, spans: list[Span]) -> list[Span]:
    """Drop what was found inside a hash or a UUID, which was never masked whole."""
    if not spans or _MAY_HOLD_ONE.search(text) is None:
        return spans
    hashes = sorted(match.span() for pattern in (_HASH, _UUID) for match in pattern.finditer(text))
    if not hashes:
        return spans
    starts = [start for start, _ in hashes]
    kept = []
    for span in spans:
        before = bisect_right(starts, span.start) - 1
        inside = before >= 0 and span.end <= hashes[before][1]
        if not (inside and span.entity_type in _BY_CHANCE):
            kept.append(span)
    return kept
