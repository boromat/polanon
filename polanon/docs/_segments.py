"""Masking text that a file keeps in pieces: the runs of a paragraph, the cells of a sheet.

A file is masked as one text, so a value recognised in one place is masked in every other, also
before it: a surname that stands alone on the first page and in full on the third. Every place the
text came from then gets its own share of the masked text back.

A :class:`Segment` is a place a token never crosses out of: a paragraph, a cell, a property. A value
that runs across two segments is masked in both, each piece under the value's token. Inside a
segment the text lies in :class:`Run` objects, such as the runs of a paragraph, each with its own
formatting: a value that runs across several of them is written into the first, in its formatting,
and the others lose the part of it they held.
"""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from polanon.policy import CASED_TOKEN_PATTERN
from polanon.types import AnonymizationResult, MaskingUnavailableError, failure_of

if TYPE_CHECKING:
    from polanon import Anonymizer


#: A token as masked text holds it, a person's case and a surname's included: ``<OSOBA_1>``,
#: ``<OSOBA_1:dopełniacz>``, ``<OSOBA_1:nazwisko:celownik>``. The pattern restoring reads tokens
#: with, so a copy is cut and its links escaped by the shape restoring knows, whatever it becomes.
MASKED_TOKEN_RE = re.compile(CASED_TOKEN_PATTERN)


@dataclass
class Run:
    """A stretch of a segment's text, and how to write it back.

    Attributes:
        text: the text as the file holds it.
        write: puts new text in its place; None for text that stays as it is, such as the tab
            or the line break between two runs, which still separates their words for the guards.
    """

    text: str
    write: Callable[[str], None] | None = None


@dataclass
class Segment:
    """A paragraph, a cell or a property: text that no token crosses out of.

    Attributes:
        runs: its text, in order.
        end: what follows it in the text that is masked: a line break, or a tab between the cells
            of a row.
        address: whether it is the address of a link, where a token stands percent-encoded.
    """

    runs: list[Run] = field(default_factory=list)
    end: str = "\n"
    address: bool = False

    @property
    def text(self) -> str:
        """The segment's text, as the file holds it."""
        return "".join(run.text for run in self.runs)


def single(text: str, write: Callable[[str], None], end: str = "\n") -> Segment:
    """A segment of one run, such as a cell or a property."""
    return Segment([Run(text, write)], end)


def mask_segments(
    anonymizer: Anonymizer, segments: Sequence[Segment], mapping: dict[str, str] | None
) -> AnonymizationResult:
    """Mask the segments as one text, and write each one's share of the masked text back.

    Args:
        anonymizer: masks the text; it must have no stage-2 judge.
        segments: the file's text, in reading order. Their runs are written to in place.
        mapping: token -> original value from earlier files of the same case.

    Returns:
        The result for the text of all the segments, each followed by its `end`: what the file
        holds, as it was masked, with the whole mapping.

    Raises:
        MaskingUnavailableError: when masking fails. Nothing has been written back then.
    """
    texts = [segment.text for segment in segments]
    joined = "".join(text + segment.end for text, segment in zip(texts, segments, strict=True))
    if segments:
        joined = joined[: len(joined) - len(segments[-1].end)]
    result = mask_text(anonymizer, joined, dict(mapping or {}))
    replaced = _replaced(result)
    starts = [start for start, _, _ in replaced]
    ends = [end for _, end, _ in replaced]
    base = 0
    for text, segment in zip(texts, segments, strict=True):
        limit = base + len(text)
        pieces = []
        for start, end, token in replaced[bisect_right(ends, base) : bisect_left(starts, limit)]:
            first, last = max(start, base) - base, min(end, limit) - base
            if first < last and text[first:last].strip():  # not just the blank between two
                pieces.append((first, last, token))
        _write(segment, pieces)
        base = limit + len(segment.end)
    return result


def mask_text(anonymizer: Anonymizer, text: str, mapping: dict[str, str]) -> AnonymizationResult:
    """Mask one text, refusing with MaskingUnavailableError instead of returning it half masked."""
    try:
        return anonymizer.anonymize_sync(text, mapping)
    except MaskingUnavailableError:
        raise
    except Exception as exc:
        # The error's own message may quote the text, so it is named and not chained.
        raise MaskingUnavailableError(
            f"masking the file failed with {failure_of(exc)}, so nothing of it is written"
        ) from None


def _replaced(result: AnonymizationResult) -> list[tuple[int, int, str]]:
    """Return every masked range of the original text with the token that replaced it.

    A token may carry a person's case, ``<OSOBA_1:dopełniacz>``, where the text names the person
    in another case than the mapping holds, or stand for the surname alone,
    ``<OSOBA_1:nazwisko:celownik>``; it is written back as it is, and restores as the text was.
    """
    ranges: list[tuple[int, int, str]] = []
    shift = 0
    for span in sorted(result.spans):
        match = MASKED_TOKEN_RE.match(result.anonymized, span.start + shift)
        if match is None:
            raise MaskingUnavailableError(
                "the masked text does not hold a token where a value was masked, so nothing of "
                "the file is written"
            )
        ranges.append((span.start, span.end, match[0]))
        shift += len(match[0]) - (span.end - span.start)
    return ranges


def _write(segment: Segment, pieces: list[tuple[int, int, str]]) -> None:
    """Write each masked piece of a segment into its runs.

    A piece's token goes into the first run that can be written and holds some of the piece, at the
    place the piece starts in it; every other run that holds some of the piece loses that part.

    Raises:
        MaskingUnavailableError: for a piece with a letter or a digit in no run that can be written.
    """
    if not pieces:
        return
    runs = segment.runs
    starts = []
    offset = 0
    for run in runs:
        starts.append(offset)
        offset += len(run.text)
    owners = []
    for first, last, _ in pieces:
        owner = next(
            (
                index
                for index, run in enumerate(runs)
                if run.write is not None
                and run.text
                and starts[index] < last
                and first < starts[index] + len(run.text)
            ),
            None,
        )
        if owner is None and any(char.isalnum() for char in segment.text[first:last]):
            raise MaskingUnavailableError(
                "a value lies where the file cannot be written, so nothing of it is written"
            )
        owners.append(owner)
    for index, run in enumerate(runs):
        if run.write is None or not run.text:
            continue
        begin, finish = starts[index], starts[index] + len(run.text)
        out: list[str] = []
        cursor = begin
        for (first, last, token), owner in zip(pieces, owners, strict=True):
            if last <= begin or first >= finish:
                continue
            out.append(run.text[cursor - begin : max(first, begin) - begin])
            if owner == index:
                out.append(token)
            cursor = min(last, finish)
        out.append(run.text[cursor - begin :])
        new = "".join(out)
        if new != run.text:
            run.write(new)
