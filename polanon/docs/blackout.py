"""A copy of a PDF or a picture with the values in it blacked out for good.

A masked copy is made to be undone: its tokens stand for the originals, and a mapping brings them
back. This copy is made for somebody who must never have them. Each page is drawn as a picture, the
places of the values are painted black in its pixels, and a new PDF is written from those pictures
alone. A black box over a text that is still in the file hides nothing from a program that reads
the file; here no text is left to read.
"""

from __future__ import annotations

import contextlib
import errno
import importlib.util
import threading
import unicodedata
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from polanon.docs._cells import MAX_TEXT_CHARS
from polanon.docs._pages import (
    OCR_READ_NOTHING,
    OCR_UNSURE,
    PICTURE_NOT_READ,
    UNREADABLE_TEXT,
    VALUE_NOT_LOCATED,
    Box,
    OcrNeededError,
    Page,
    PdfPages,
    PicturePages,
    View,
    union,
)
from polanon.docs._paint import PictureFile, paint
from polanon.docs._segments import mask_text
from polanon.docs.extract import (
    IMAGE_SUFFIXES,
    OCR_UNAVAILABLE,
    PDF_MARKER,
    UNPACKS_TOO_LARGE,
    UNREADABLE,
    UNSUPPORTED,
    UnsupportedFileError,
    _quiet_pypdf,
    naming,
    parsing,
)
from polanon.docs.mask import _write_atomically
from polanon.types import as_path, check_anonymizer, check_mapping, check_no_judge

if TYPE_CHECKING:
    from polanon import Anonymizer

#: Every file name ending :func:`blackout_file` takes, lowercased.
BLACKOUT_SUFFIXES = frozenset({".pdf", *IMAGE_SUFFIXES})

#: What is said about each thing that was covered without being a value, in English.
WIDENED_BECAUSE = {
    UNREADABLE_TEXT: "the file does not say which letters it shows there",
    VALUE_NOT_LOCATED: "a value was found whose place could not be told",
    PICTURE_NOT_READ: "a picture or a drawing, which nothing reads without OCR",
    OCR_UNSURE: "a word OCR was not sure of",
    OCR_READ_NOTHING: "a picture OCR found no word in",
}

#: How many dots per inch a page may be drawn with.
_LOWEST, _HIGHEST = 72, 600

#: PDFium serves one thread at a time.
_ONE_AT_A_TIME = threading.Lock()


@dataclass(frozen=True)
class Widened:
    """Something covered that is no value, because what it says could not be told.

    Attributes:
        page: the number of the page, from 1.
        reason: ``"unreadable_text"``, ``"value_not_located"``, ``"picture_not_read"``,
            ``"ocr_unsure"`` or ``"ocr_read_nothing"``; :data:`WIDENED_BECAUSE` explains each.
        whole_page: whether the page is black from edge to edge.
    """

    page: int
    reason: str
    whole_page: bool


@dataclass(frozen=True)
class BlackoutResult:
    """What :func:`blackout_file` covered, without a word of what the file said.

    Attributes:
        pages: how many pages the copy has, as many as the file.
        entity_counts: entity type -> how many values of it were covered.
        page_counts: number of the page, from 1 -> entity type -> how many, for the pages with any.
        widened: what was covered without being a value, in the order of the pages.
        ocr_pages: the numbers of the pages OCR read. What OCR misreads may not be found, so these
            need the closest look.
        mapping: token -> original value, as masking the same file gives it, where it was asked
            for, and otherwise None. It holds the originals, and nothing in the copy needs it.
    """

    pages: int
    entity_counts: dict[str, int]
    page_counts: dict[int, dict[str, int]]
    widened: tuple[Widened, ...] = ()
    ocr_pages: tuple[int, ...] = ()
    mapping: dict[str, str] | None = field(default=None, repr=False)


def blackout_file(
    src: str | Path,
    dst: str | Path,
    anonymizer: Anonymizer,
    mapping: Mapping[str, str] | None = None,
    *,
    dpi: int = 200,
    with_mapping: bool = False,
) -> BlackoutResult:
    """Write a copy of a PDF or a picture with every value found in it blacked out for good.

    The copy is a PDF whose pages are pictures of the file's pages, with black in place of the
    values: it has no text, fonts, fields, notes, links, attachments or properties, so nothing in
    it gives a value back. The file is read as one text, so a value recognised on one page is
    covered on every page. What is drawn and cannot be read is covered as well, and the result
    says so.

    A value that was not found stays visible: read the copy before you show it. A box is as wide as
    what it covers, so its width, and the words around it, can still hint at the value.

    Args:
        src: the PDF or the picture; its suffix, in any case, tells which.
        dst: where to write the copy, a ``.pdf``. It is replaced when it exists; it is never `src`.
        anonymizer: finds the values; it must have no stage-2 judge, which needs an event loop.
        mapping: token -> original value from other files of the same case, whose values are
            covered here too. It is read, never modified.
        dpi: how many dots per inch the pages are drawn with, 72 to 600. More is sharper and makes
            a larger file.
        with_mapping: also return the originals, in ``result.mapping``, for your own record. Keep
            them as safe as the file itself.

    Returns:
        What was covered, as counts by type and by page, and what was covered without being a value.

    Raises:
        UnsupportedFileError: for another kind of file (its reason
            :data:`~polanon.docs.extract.UNSUPPORTED`); one that is damaged or protected with a
            password (:data:`~polanon.docs.extract.UNREADABLE`); a picture, or a page that is
            mostly one, without OCR (:data:`~polanon.docs.extract.OCR_UNAVAILABLE`); more than 500
            pages (:data:`~polanon.docs.extract.UNPACKS_TOO_LARGE`); and a page of more than
            50 million pixels (:data:`~polanon.docs.extract.IMAGE_TOO_LARGE`).
        ValueError: for a `dst` that is no ``.pdf`` or is `src`, a `dpi` out of its bounds, and an
            anonymizer with a stage-2 judge.
        ModuleNotFoundError: without ``pip install "polanon[blackout]"``.
        MaskingUnavailableError: when finding the values fails.
        OSError: when `src` cannot be read or `dst` written.

    Nothing is written when an error is raised.
    """
    check_mapping(mapping)
    source, target = as_path("src", src), as_path("dst", dst)
    with naming(source):
        _check(source, target, anonymizer, dpi)
        with source.open("rb") as handle:  # a missing or locked file is an OSError
            if source.suffix.lower() == ".pdf" and PDF_MARKER not in handle.read(1024):
                raise UnsupportedFileError(UNREADABLE)
        if not target.parent.is_dir():
            raise FileNotFoundError(
                errno.ENOENT, "the directory for the copy does not exist", str(target.parent)
            )
        with _ONE_AT_A_TIME, _quiet_pypdf, _opened(source, dpi) as file:
            with _reading(source):
                pages = [file.read(number) for number in range(file.count)]
            result, covered = _found(pages, anonymizer, dict(mapping or {}), with_mapping)

            def write(path: Path) -> None:
                with path.open("wb") as out:
                    copy = PictureFile(out)
                    for number, (page, boxes) in enumerate(zip(pages, covered, strict=True)):
                        with _reading(source):
                            image = file.image(number)
                        paint(image, page.width, page.height, boxes)
                        copy.add(image, page.width, page.height)
                    copy.finish()

            _write_atomically(target, write)
        return result


def _check(source: Path, target: Path, anonymizer: Anonymizer, dpi: object) -> None:
    check_anonymizer(anonymizer, "blacking out a file")
    kind = source.suffix.lower()
    if kind not in BLACKOUT_SUFFIXES:
        raise UnsupportedFileError(UNSUPPORTED)
    check_no_judge(anonymizer.judge, "blackout_file")
    if not isinstance(dpi, int) or isinstance(dpi, bool):
        raise TypeError(f"dpi is a whole number of dots per inch, not {type(dpi).__name__}")
    if not _LOWEST <= dpi <= _HIGHEST:
        raise ValueError(f"dpi is {_LOWEST} to {_HIGHEST}, not {dpi}")
    if target.is_dir():
        raise ValueError("the copy is a file, and this is a directory: name the file in it")
    if target.suffix.lower() != ".pdf":
        raise ValueError("a file is blacked out into a PDF: end the copy's name in .pdf")
    with contextlib.suppress(OSError):
        if target.exists() and target.samefile(source):
            raise ValueError("the copy cannot be written over the file it is made from")
    for module, package in (("pypdfium2", "pypdfium2"), ("pypdf", "pypdf"), ("PIL", "Pillow")):
        if (module == "PIL" or kind == ".pdf") and importlib.util.find_spec(module) is None:
            raise ModuleNotFoundError(
                f'blacking out {kind} files needs {package}: pip install "polanon[blackout]"',
                name=module,
            )


@contextlib.contextmanager
def _reading(source: Path) -> Iterator[None]:
    """Turn what goes wrong in reading or drawing a page into the reason to refuse the file."""
    with parsing(source):
        try:
            yield
        except OcrNeededError:
            raise UnsupportedFileError(OCR_UNAVAILABLE) from None


@contextlib.contextmanager
def _opened(source: Path, dpi: int) -> Iterator[PdfPages | PicturePages]:
    kind = PdfPages if source.suffix.lower() == ".pdf" else PicturePages
    with _reading(source):
        file = kind(source, dpi)
    with contextlib.closing(file):
        yield file


# --- what to cover ---


def _found(
    pages: list[Page], anonymizer: Anonymizer, mapping: dict[str, str], with_mapping: bool
) -> tuple[BlackoutResult, list[list[Box]]]:
    """Find the values of all the pages as one text, and the places of each on its page."""
    parts: list[str] = []
    texts: list[tuple[int, int, int, View | None]] = []  # where each starts and ends, its page
    at = 0
    for index, page in enumerate(pages):
        header = f"--- strona {index + 1} ---\n"
        for view, text in [*((view, view.text) for view in page.views), (None, page.other)]:
            if text:
                texts.append((at + len(header), at + len(header) + len(text), index, view))
                parts.append(f"{header}{text}\n\n")
                at += len(parts[-1])
    if at > MAX_TEXT_CHARS:
        raise UnsupportedFileError(UNPACKS_TOO_LARGE)
    masked = mask_text(anonymizer, "".join(parts), mapping)

    covered = [[box for box, _ in page.covered] for page in pages]
    widened = [
        Widened(index + 1, reason, _is_whole(page, box))
        for index, page in enumerate(pages)
        for box, reason in page.covered
    ]
    counts: list[Counter[str]] = [Counter() for _ in pages]
    values: list[list[Box]] = [[] for _ in pages]
    spans = sorted(masked.spans)
    starts, ends = [span.start for span in spans], [span.end for span in spans]
    for start, end, index, view in texts:
        page = pages[index]
        for span in spans[bisect_right(ends, start) : bisect_left(starts, end)]:
            first, last = max(span.start, start), min(span.end, end)
            if view is not None:
                place = view.boxes(first - start, last - start)
            else:
                place = _located(page, masked.original[first:last])
            if place is None:
                place = [page.whole], False
            boxes, exact = place
            boxes = [box for box in boxes if _on(page, box)]
            if not boxes:
                continue  # it is not shown: the page is cropped, or its words have no letters
            if not exact:
                widened.append(Widened(index + 1, VALUE_NOT_LOCATED, _is_whole(page, boxes[0])))
            seen = values[index]
            if not all(any(old.holds_the_middle_of(box) for old in seen) for box in boxes):
                counts[index][span.entity_type] += 1
                seen += boxes
            covered[index] += boxes
    result = BlackoutResult(
        pages=len(pages),
        entity_counts=dict(sum(counts, Counter())),
        page_counts={index + 1: dict(count) for index, count in enumerate(counts) if count},
        widened=tuple(sorted(dict.fromkeys(widened), key=lambda one: one.page)),
        ocr_pages=tuple(index + 1 for index, page in enumerate(pages) if page.ocr),
        mapping=dict(masked.mapping) if with_mapping else None,
    )
    return result, covered


def _on(page: Page, box: Box) -> bool:
    """Whether any of a box is on the page as it is shown."""
    return box.left < page.width and box.top < page.height and box.right > 0 and box.bottom > 0


def _is_whole(page: Page, box: Box) -> bool:
    """Whether a box covers the page from edge to edge."""
    return (
        box.left < 1 and box.top < 1 and box.right > page.width - 1 and box.bottom > page.height - 1
    )


def _located(page: Page, value: str) -> tuple[list[Box], bool] | None:
    """Find a value read off the page in another order among the characters of the page.

    Each place the whole value stands at is returned, or else each place of each of its words or
    pieces; None when a part of it is nowhere.
    """
    view = page.views[0] if page.views else None
    if view is None:
        return None
    letters = [(letter, at) for at, char in enumerate(view.chars) for letter in _letters(char.text)]
    text = "".join(letter for letter, _ in letters)

    def places(words: str) -> list[Box]:
        wanted = _letters(words)
        found: list[tuple[int, int]] = []
        at = text.find(wanted)
        while at >= 0:
            found.append((letters[at][1], letters[at + len(wanted) - 1][1]))
            at = text.find(wanted, at + 1)
        # "Lis" stands in "Listopad" too; where it stands as a word, that is the one.
        alone = [(a, b) for a, b in found if not _joined(view, a - 1) and not _joined(view, b + 1)]
        lines: dict[tuple[int, int], list[Box]] = {}
        for first, last in alone or found:
            for char in view.chars[first : last + 1]:
                if not char.text.isspace():
                    # A letter without a place has its line covered.
                    own = [char.box] if char.box is not None else view.line(char.line)
                    lines.setdefault((first, char.line), []).extend(own or [page.whole])
        return [union(boxes) for boxes in lines.values()]

    whole = places(value)
    if whole:
        return whole, True
    words = [word for word in value.split() if _letters(word)]
    pieces = [places(word) for word in words]
    if not all(pieces):
        pieces = [places(piece) for piece in _pieces_in(text, _letters(value))]
    return ([box for piece in pieces for box in piece], True) if pieces else None


#: A piece of a value with fewer letters than this stands anywhere, and tells no place.
_A_PIECE = 3


def _pieces_in(text: str, value: str) -> list[str]:
    """Cut a value into pieces that all stand in a text, or return none where it cannot be done.

    A title drawn twice, a hair apart, to look bold is read as "Jan KowalskiJan Kowalski" in one
    order and once in the other.
    """
    pieces = []
    while value:
        length = len(value)
        while length >= _A_PIECE and value[:length] not in text:
            length -= 1
        if length < _A_PIECE:
            return []
        pieces.append(value[:length])
        value = value[length:]
    return pieces


def _joined(view: View, at: int) -> bool:
    """Whether the character there is a letter or a digit."""
    return 0 <= at < len(view.chars) and view.chars[at].text.isalnum()


def _letters(text: str) -> str:
    """A text as it is compared: its letters and digits alone, each in its plain form."""
    return "".join(
        char for char in unicodedata.normalize("NFKC", text).casefold() if char.isalnum()
    )
