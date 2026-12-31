"""What the cells of a workbook say, and how much of a file is worth reading.

Excel keeps a number apart from the way it shows it. A PESEL that starts with a zero, as every one
of somebody born in the years 2000-2009 does, is kept as a number of ten digits whose format puts
the zero back, and a birth date as a count of days. Read as it is kept, neither is recognised as
what it is, so a cell is read here as its reader sees it.

A small file can ask for far more than it holds: one merged range of 17 billion cells, one long
string that a thousand cells point to. What it asks for is counted before it is built.
"""

from __future__ import annotations

import contextlib
import datetime
import re
import threading
import warnings
import zipfile
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any
from xml.parsers import expat

from polanon.guards.recognizers_pl import (
    is_valid_pesel,
    names_birth_dates,
    pesel_with_its_zeros,
)
from polanon.types import MaskingUnavailableError

#: Characters an Office file may come to once every cell has its text. Masking that many takes
#: minutes, and no contract or register comes near it: it is some ten thousand pages.
MAX_TEXT_CHARS = 20_000_000
#: Cells a masked workbook may hold: each takes close to a kilobyte of memory.
MAX_HELD_CELLS = 1_000_000
#: Cells the merged ranges and the links of a workbook may cover: openpyxl builds an object for
#: each, however small the file is.
MAX_COVERED_CELLS = 250_000
#: Columns one cell of a DOCX table may span. Word itself makes no more than 63.
MAX_SPANNED_COLUMNS = 16_384
#: Characters the formulas that cells share may come to: openpyxl writes the whole formula anew for
#: every cell that shares it, at about a second for two million.
MAX_SHARED_FORMULA_CHARS = 10_000_000
#: Elements of XML a DOCX may hold: each takes about half a kilobyte of memory.
MAX_XML_ELEMENTS = 2_000_000


class TooMuchError(Exception):
    """The file asks for more than is read: see :data:`~polanon.docs.extract.UNPACKS_TOO_LARGE`."""


# --- a cell as Excel shows it ---


#: What a number format shows as it is written: ``\\-``, ``"PESEL "``; and what it leaves out.
_FORMAT_PART = re.compile(r'\\(.)|"([^"]*)"|\[[^\]]*\]|[_*].|(.)', re.DOTALL)


@lru_cache(maxsize=256)
def _pattern(number_format: str) -> tuple[str, ...] | None:
    """Return the digits and separators of a format such as ``00-000``, or None for another kind.

    Each part is ``"0"``, ``"#"`` or text to show between them. A format of amounts, with a decimal
    point, thousands or a percent sign, says nothing about an identifier.
    """
    parts: list[str] = []
    for escaped, quoted, plain in _FORMAT_PART.findall(number_format.split(";", 1)[0]):
        if plain:
            if plain not in "0#?-/ ()+":
                return None
            parts.append("#" if plain == "?" else plain)
        elif escaped or quoted:
            parts.append(f"'{escaped or quoted}")
    if sum(part in ("0", "#") for part in parts) < 2:
        return None
    return tuple(parts)


def _formatted(digits: str, number_format: str) -> str:
    """Write a whole number the way its format does: 950 under ``00-000`` is "00-950"."""
    parts = _pattern(number_format)
    if parts is None:
        return digits
    first = next(index for index, part in enumerate(parts) if part in ("0", "#"))
    left = digits
    shown: list[str] = []
    for index in range(len(parts) - 1, -1, -1):
        part = parts[index]
        if part not in ("0", "#"):
            shown.append(part.removeprefix("'"))
        elif index == first:
            shown.append(left or ("0" if part == "0" else ""))
        else:
            shown.append(left[-1:] or ("0" if part == "0" else ""))
            left = left[:-1]
    return "".join(reversed(shown)).strip()


def shown(value: Any, number_format: str | None, *, pesel: bool = False) -> str:
    """Return a cell's value as text, as its reader sees it.

    Args:
        value: what the cell holds: text, a number, a date.
        number_format: the cell's format, which gives a number its zeros and separators back.
        pesel: whether the cell stands under or after the word "PESEL".
    """
    if isinstance(value, str):
        return value
    if isinstance(value, datetime.datetime):
        # A date is kept with the time 00:00, which no one wrote.
        return value.date().isoformat() if value.time() == datetime.time() else str(value)
    if isinstance(value, bool) or not isinstance(value, int | float):
        return str(value)
    if isinstance(value, float):
        if not value.is_integer() or abs(value) >= 1e30:  # no identifier is that long
            return str(value)
        value = int(value)
    if value < 0:
        return str(value)
    digits = str(value)
    formatted = _formatted(digits, number_format or "")
    if formatted != digits:
        return formatted
    return pesel_with_its_zeros(digits, labelled=pesel)


#: A number written as text: with the apostrophe that keeps it text in Excel, or with the fraction
#: pandas gives a column of numbers that has a gap.
_NUMBER_AS_TEXT = re.compile(r"\s*'?(\d{8,10})(?:\.0+)?\s*")


def with_lost_zeros(text: str, *, labelled: bool) -> str:
    """Return a text that is a PESEL without its zeros with them, and any other as it is."""
    match = _NUMBER_AS_TEXT.fullmatch(text)
    if match is None:
        return text
    whole = pesel_with_its_zeros(match[1], labelled=labelled)
    return text if whole == match[1] else whole


#: A character of a cell that XML cannot hold, or that somebody wrote this way: ``_x000D_``.
_ESCAPED = re.compile(r"_x([0-9A-Fa-f]{4})_")
_TO_ESCAPE = re.compile(r"_(?=x[0-9A-Fa-f]{4}_)|[\x00-\x08\x0b-\x1f]")


def unescaped(text: str) -> str:
    """Read the characters a cell keeps escaped, as Excel shows them: ``_x0035_`` is "5"."""

    def character(match: re.Match[str]) -> str:
        code = int(match[1], 16)
        # Half of a character, and what is none, stay as they are written: no text can hold them.
        return match[0] if code == 0 or 0xD800 <= code <= 0xDFFF or code > 0xFFFD else chr(code)

    return _ESCAPED.sub(character, text) if "_x" in text else text


def escaped(text: str) -> str:
    """Write a text the way a cell keeps it, so that :func:`unescaped` reads the same."""
    return _TO_ESCAPE.sub(lambda match: f"_x{ord(match[0]):04X}_", text)


#: The longest cell read as a label of the cells under and after it.
_LONGEST_LABEL = 60


@dataclass
class Labels:
    """Which cells of a sheet stand under or right after the word "PESEL", read in order."""

    columns: set[int] = field(default_factory=set)
    after: tuple[int, int] = (0, 0)
    #: Whether the cells are a workbook's, which keeps some characters escaped.
    escapes: bool = False

    def text(self, row: int, column: int, value: Any, number_format: str | None) -> str:
        """Return a cell as :func:`shown` does, with what the cells before it said."""
        near = column in self.columns or self.after == (row, column)
        if isinstance(value, str):
            value = unescaped(value) if self.escapes else value
            if len(value) <= _LONGEST_LABEL and "pesel" in value.lower():
                self.columns.add(column)
                self.after = (row, column + 1)
            return with_lost_zeros(value, labelled=near)
        return shown(value, number_format, pesel=near)


# --- a value written one character in a box ---


#: Words beside a row of boxes that say an identifier is written in them.
_NAMES_A_NUMBER = re.compile(
    r"(?i)pesel|\bnip\b|regon|\bkrs\b|kont[aou]\b|rachun|iban|\bnrb\b|\btel|\bkom\b|kart[ayęą]\b"
    r"|dow[oó]d|paszport|urodz|\bur\b"
)
_YEAR = re.compile(r"(?:19|20)[0-9]{2}")
_FEWEST_DIGITS = 8
_FEWEST_LETTERS = 3
#: How many texts before a row of boxes, and characters of each, are looked through for a label.
NEARBY = 6


@dataclass
class Boxes:
    """A value written one character in a cell: which cells hold it, and how it reads.

    Attributes:
        cells: the places of the cells in their row, in order, each with one character.
        breaks: before which of those cells a dot belongs, in a date written as eight digits.
    """

    cells: list[int]
    breaks: frozenset[int] = frozenset()


def boxes_in(texts: Sequence[str], near: Iterable[str] = ()) -> list[Boxes]:
    """Find the values a row of cells holds one character in each, as the boxes of a form do.

    Each such cell says nothing alone. Digits are one value when they are a PESEL, or when a text
    near them names a number: the marks of a pupil, nine of them, would read as a phone.

    Args:
        texts: the cells of a row; an empty one between two boxes is passed over.
        near: the texts before and after the row, such as the cell of a heading above it.
    """
    found: list[Boxes] = []
    current: list[int] = []
    stripped = [text.strip() for text in texts]
    if not may_hold_boxes(stripped):
        return found
    near = list(near)
    around = [text[: _LONGEST_LABEL * 2] for text in (*near, *stripped) if len(text) > 1]
    found += _dates_in_three(stripped, [text for text in near if text.strip()])
    for place, text in enumerate([*stripped, "end"]):
        if len(text) == 1 and (text.isalnum() or text in "-/."):
            current.append(place)
        elif text:
            box = _boxes([stripped[index] for index in current], current, around)
            if box is not None:
                found.append(box)
            current = []
    return found


def may_hold_boxes(texts: Iterable[str]) -> bool:
    """Whether a row may hold a value in pieces: several cells of one character, or a year."""
    held = [text.strip() for text in texts]
    return sum(len(text) == 1 for text in held) >= _FEWEST_LETTERS or any(
        map(_YEAR.fullmatch, held)
    )


def _dates_in_three(texts: Sequence[str], near: Iterable[str]) -> list[Boxes]:
    """The birth dates a row holds as a day, a month and a year in a cell each: "12", "03", "1985".

    Their label is the cell before them, or a text near a row of three cells: in a wider
    table with a column of birth dates three numbers side by side are other columns.
    """
    filled = [place for place, text in enumerate(texts) if text]
    found: list[Boxes] = []
    for places in zip(filled, filled[1:], filled[2:], strict=False):
        first, month, last = (texts[place] for place in places)
        before = filled.index(places[0]) - 1
        labels = [texts[filled[before]]] if before >= 0 else near if len(texts) == 3 else ()
        if not any(map(names_birth_dates, labels)):
            continue
        if _YEAR.fullmatch(first):
            first, last = last, first
        if (
            _YEAR.fullmatch(last)
            and all(len(one) <= 2 and one.isdecimal() for one in (first, month))
            and 1 <= int(first) <= 31
            and 1 <= int(month) <= 12
        ):
            found.append(Boxes(list(places), frozenset({1, 2})))
    return found


def _boxes(characters: list[str], cells: list[int], near: list[str]) -> Boxes | None:
    joined = "".join(characters)
    digits = re.sub(r"[-/.]", "", joined)
    if not digits.isdigit():
        letters = sum(map(str.isalpha, joined))
        return Boxes(cells) if letters >= 1 and len(digits) >= _FEWEST_LETTERS else None
    if len(digits) < _FEWEST_DIGITS:
        return None
    if len(digits) == _FEWEST_DIGITS == len(joined) and any(map(names_birth_dates, near)):
        day_first = int(digits[:2]) <= 31 and 1 <= int(digits[2:4]) <= 12
        return Boxes(cells, frozenset({2, 4} if day_first else {4, 6}))
    if is_valid_pesel(digits) or any(map(_NAMES_A_NUMBER.search, near)):
        return Boxes(cells)
    return None


def with_joined_boxes(texts: list[str], near: Iterable[str] = ()) -> list[str]:
    """Return a row's texts with each value written in boxes whole, in the first of its cells."""
    found = boxes_in(texts, near)
    if not found:
        return texts
    joined = list(texts)
    for box in found:
        whole = ""
        for index, place in enumerate(box.cells):
            whole += ("." if index in box.breaks else "") + texts[place].strip()
            joined[place] = ""
        joined[box.cells[0]] = whole
    return joined


def refuse_long_text(lengths: Iterable[int]) -> None:
    """Refuse a file whose texts come to more characters than are masked.

    Raises:
        TooMuchError: past :data:`MAX_TEXT_CHARS`.
    """
    total = 0
    for length in lengths:
        total += length
        if total > MAX_TEXT_CHARS:
            raise TooMuchError


# --- openpyxl's warnings ---


_WARNINGS_LOCK = threading.RLock()


@contextlib.contextmanager
def quiet() -> Iterator[None]:
    """Keep the warnings of openpyxl to itself: one quotes the number of a cell it cannot read.

    A PESEL in a cell formatted as a date went to stderr, and into the log of an application that
    captures warnings. The filters of warnings are the process's own, so two files read at once
    would put back each other's: they are read one after another.
    """
    with _WARNINGS_LOCK, warnings.catch_warnings():
        warnings.simplefilter("ignore")
        yield


# --- what a file asks for ---


@dataclass
class _Counts:
    """What the parts of an Office file hold, counted as their XML streams by."""

    elements: int = 0
    cells: int = 0
    covered: int = 0
    widest: int = 0
    formulas: bool = False
    doctype: bool = False
    shapes: bool = False
    shared: int = 0


_RANGE = re.compile(r"\$?([A-Za-z]{1,3})\$?(\d+):\$?([A-Za-z]{1,3})\$?(\d+)")


def _area(reference: str) -> int:
    """Return how many cells a range such as ``A1:XFD1048576`` covers."""
    match = _RANGE.fullmatch(reference.strip())
    if match is None:
        return 1
    first, top, last, bottom = match.groups()
    return (abs(column_number(last) - column_number(first)) + 1) * (abs(int(bottom) - int(top)) + 1)


def column_number(letters: str) -> int:
    """Return the number of a column from its letters: 1 for A, 27 for AA."""
    number = 0
    for letter in letters.upper():
        number = number * 26 + ord(letter) - 64
    return number


def _count(path: Path) -> _Counts:
    """Count what every part of an Office file asks a reader to build.

    The parts are read by expat, the parser openpyxl reads a worksheet with, whatever a part is
    called: a workbook names its worksheets as it likes, "xl/media/sheet.xml" too. A part expat
    cannot read is left to the reader of the file, which fails on it or never looks at it; a picture
    is one from its first bytes.

    Raises:
        TooMuchError: as soon as one of the limits is passed.
    """
    counts = _Counts()
    #: The length of each formula cells of a part share, and the one being read.
    shared: dict[str, int] = {}
    reading = ""
    declared = False

    def length(data: str) -> None:
        shared[reading] += len(data)

    def start(tag: str, attributes: dict[str, str]) -> None:
        nonlocal reading, declared
        counts.elements += 1
        name = tag.rsplit(":", 1)[-1]
        if declared:
            # A drawing program declares the document type of SVG, and no copy holds an SVG picture.
            counts.doctype, declared = counts.doctype or name != "svg", False
        if reading:
            reading, parser.CharacterDataHandler = "", None
        if name == "c":
            counts.cells += 1
        elif name == "f":
            counts.formulas = True
            if attributes.get("t") == "shared":
                index = attributes.get("si", "")
                if index in shared:
                    counts.shared += shared[index]
                elif index:
                    shared[index] = 0
                    reading, parser.CharacterDataHandler = index, length
        elif name in ("sp", "cxnSp"):
            counts.shapes = True
        elif name in ("mergeCell", "hyperlink"):
            counts.covered += _area(attributes.get("ref", ""))
        elif name == "gridSpan":
            width = next((v for k, v in attributes.items() if k.rsplit(":", 1)[-1] == "val"), "")
            counts.widest = max(counts.widest, int(width) if width.strip().isdigit() else 0)
        if (
            counts.covered > MAX_COVERED_CELLS
            or counts.cells > MAX_HELD_CELLS
            or counts.shared > MAX_SHARED_FORMULA_CHARS
        ):
            raise TooMuchError

    def doctype(*_: Any) -> None:
        nonlocal declared
        declared = True

    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            shared.clear()
            reading, declared = "", False
            parser = expat.ParserCreate()
            parser.StartElementHandler = start
            parser.StartDoctypeDeclHandler = doctype
            with archive.open(member) as part, contextlib.suppress(expat.ExpatError, ValueError):
                parser.ParseFile(part)
    return counts


def refuse_doctype() -> None:
    """Refuse a file that declares a DTD, whose entities can hold text that no part shows.

    Neither Word nor Excel writes one, and the standard forbids it.
    """
    raise MaskingUnavailableError(
        "a part of the file declares a document type (DTD), which no Office program writes and "
        "which can hide text from the masking; nothing of it is written"
    )


def check_workbook(path: Path) -> tuple[bool, bool]:
    """Refuse a workbook that would fill the memory.

    Returns:
        Whether it holds a formula, and whether it holds a shape or a text box.

    Raises:
        TooMuchError: for one with too many cells, merged ranges or links over too many, or a long
            formula that many cells share.
        MaskingUnavailableError: for one that declares a DTD.
    """
    counts = _count(path)
    if counts.doctype:
        refuse_doctype()
    return counts.formulas, counts.shapes


def check_document(path: Path, *, tables: bool = False) -> None:
    """Refuse a DOCX that would fill the memory.

    Args:
        path: the file.
        tables: whether the file is read as text, which gives a merged cell once for every column
            it spans. Otherwise it is masked.

    Raises:
        TooMuchError: for one with too many elements, or a table cell that spans too many columns.
    """
    counts = _count(path)
    if counts.elements > MAX_XML_ELEMENTS or (tables and counts.widest > MAX_SPANNED_COLUMNS):
        raise TooMuchError
