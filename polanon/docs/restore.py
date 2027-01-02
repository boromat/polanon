"""The originals put back into a masked copy of a file, also one a model has edited since.

What :func:`~polanon.docs.mask_file` writes in a file's own format comes back in that format: a
DOCX file, a workbook, a text, CSV or JSON file. Each token is read and given its value by the
code that restores a text, :func:`~polanon.stream_restore.restored`, so a case after the colon
declines a name here as it does there. What differs is where a token lies: split across the runs of
a paragraph, percent-encoded in the address of a link, escaped in a JSON string.
"""

from __future__ import annotations

import contextlib
import csv
import errno
import json
import logging
import os
import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

from polanon._private_file import write_whole_with
from polanon.docs import _docx, _json, _xlsx
from polanon.docs._cells import refuse_long_text
from polanon.docs._ooxml import _PARAGRAPHS, _tail, _text, attribute
from polanon.docs._segments import Run, Segment, _write, single
from polanon.docs.extract import (
    TEXT_SUFFIXES,
    UNSUPPORTED,
    UnsupportedFileError,
    csv_rows,
    decode,
    dialect_for,
    naming,
    parsing,
    refuse_if_it_unpacks_too_far,
    refuse_strict_workbook,
    require_extra,
)
from polanon.docs.mask import _NOT_IN_XML, _SAME_FORMAT, _TABLES, _WORKBOOKS, _table_text
from polanon.output_sweep import unknown_tokens
from polanon.stream_restore import RESTORED_TOKEN_PATTERN, restored
from polanon.types import as_path, check_mapping

logger = logging.getLogger(__name__)

#: Every file name ending :func:`restore_file` takes, lowercased: those
#: :func:`~polanon.docs.mask_file` writes in their own format.
RESTORABLE_SUFFIXES = _SAME_FORMAT

_TOKEN_RE = re.compile(RESTORED_TOKEN_PATTERN)
#: A token in the address of a link, where its brackets, its colon and its Polish letters are
#: escaped.
_IN_ADDRESS = re.compile(r"%3[Cc](?:[A-Za-z0-9_:]|%[0-9A-Fa-f]{2}){1,400}?%3[Ee]")
#: What a value may hold and an address may not; an escape and a letter of any language stay.
_NOT_IN_ADDRESS = re.compile(r'[\s<>"{}|\\^`]')
#: What an attribute of a DOCX holds when a token may be in it, whole or bent by a model.
_MAY_HOLD_A_TOKEN = re.compile(r"[<\[]|%3[Cc]|&lt;|[A-Z]_\d")
_HALF_A_PAIR = re.compile("[\ud800-\udfff]")
#: A character of a JSON string as it is written.
_JSON_CHARACTER = re.compile(r"\\u[0-9A-Fa-f]{4}|\\.|.", re.DOTALL)
#: What a spreadsheet reads as the start of a formula, and a value that is a number all the same.
_FORMULA_STARTS = ("=", "+", "-", "@")
_A_NUMBER = re.compile(r"[+-]?[\d\s().,/-]+")

#: Writes a value the way the place it goes to holds one.
_Escape = Callable[[str], str]


@dataclass(frozen=True)
class RestoredFile:
    """What restoring a file came to. It holds no value.

    Attributes:
        restored: how many tokens got their value back, each place counted, also one the file
            keeps without showing it.
        unknown_tokens: the tokens left in the file, as :func:`~polanon.sweep` lists those of an
            answer: ones the mapping does not hold, which a model made up, and ones it wrote so
            that they are no token, ``<osoba_1>`` or ``OSOBA_1``.
    """

    restored: int
    unknown_tokens: list[str]


def restore_file(
    path: str | Path, out_path: str | Path, mapping: Mapping[str, str]
) -> RestoredFile:
    """Put the originals back into a masked copy of a file, and say which tokens are left.

    A token is restored as :meth:`~polanon.Anonymizer.restore` does it: ``<OSOBA_1:celownik>``
    gives the name in the dative, ``<OSOBA_1:nazwisko>`` the surname alone, and one the mapping
    does not hold stays as written.

    In a DOCX file a token is found also where it is split across runs, and its value goes into the
    first of them, in its formatting; every other run stays as it was. The body, tables, headers,
    footers, notes, comments, text boxes, properties and the addresses of links are all read. In a
    workbook a value comes back as text, never as a formula, whatever it starts with; formulas
    that read a restored cell are worked out again when the file is opened. In JSON a token that
    is a whole string comes back as a string, also where the original was a number, which the
    mapping does not tell.

    **The restored file holds the originals**, and is written readable by its owner only where the
    operating system allows.

    Args:
        path: the file with tokens; its suffix, in any case, tells its format, one of
            :data:`RESTORABLE_SUFFIXES`.
        out_path: where to write the restored file, in the same format. No file may be there yet:
            it could be the masked copy or an original, and nothing here can tell.
        mapping: token -> original value, as ``result.mapping`` or
            :func:`~polanon.docs.mask_files` gives it.

    Returns:
        How many tokens were restored, and the tokens that are left.

    Raises:
        UnsupportedFileError: for a file of another kind, a PDF among them, and for one that is
            damaged or unpacks too far, as :func:`~polanon.docs.mask_file` refuses it.
        ValueError: for an `out_path` in another format, or that is a directory or `path` itself.
        FileExistsError: when there is a file at `out_path`.
        ModuleNotFoundError: for a DOCX or XLSX file without ``pip install "polanon[docs]"``.
        MaskingUnavailableError: for an Office file with a DTD, or with an embedded file Word shows
            as text, whose tokens nothing here could restore or report. Nothing is written then.
        OSError: when `path` cannot be read or `out_path` written.
    """
    return _restore_file(path, out_path, mapping)[0]


def _restore_file(
    path: str | Path, out_path: str | Path, mapping: Mapping[str, str]
) -> tuple[RestoredFile, str]:
    """Do what :func:`restore_file` does, and return the file's text with its tokens as well.

    The command line counts the tokens of that text in its report.
    """
    check_mapping(mapping, required=True)
    source, target = as_path("path", path), as_path("out_path", out_path)
    with naming(source):
        kind = source.suffix.lower()
        if kind not in RESTORABLE_SUFFIXES:
            raise UnsupportedFileError(UNSUPPORTED)
        _check_target(source, target)
        require_extra(kind)
        with source.open("rb"):  # a missing or locked file is an OSError, not a damaged one
            pass
        if not target.parent.is_dir():
            raise FileNotFoundError(
                errno.ENOENT,
                "the directory for the restored file does not exist",
                str(target.parent),
            )
        work = _Restoring(mapping)
        write = _restorer(kind)(source, work)
        write_whole_with(target, write, suffix=target.suffix)
    text = "\n".join(work.texts)
    return RestoredFile(work.count, unknown_tokens(text, mapping)), text


def _check_target(source: Path, target: Path) -> None:
    """Refuse a place to write to that is of another format, or holds something."""
    kind, written = source.suffix.lower(), target.suffix.lower()
    if target.is_dir():
        raise ValueError("the restored file is a file, and this is a directory: name the file")
    if written != kind and not (kind in TEXT_SUFFIXES and written in TEXT_SUFFIXES):
        raise ValueError(f"a {kind} file is restored into a {kind} file: end its name in {kind}")
    with contextlib.suppress(OSError):
        if target.samefile(source):
            raise ValueError("the restored file cannot be written over the file it is made from")
    if os.path.lexists(target):
        raise FileExistsError(
            errno.EEXIST,
            "a file is there already, and it may be the original: choose another name",
            str(target),
        )


#: Reads a file, puts the values back, and returns what writes the file to a path.
_Restorer = Callable[[Path, "_Restoring"], Callable[[Path], object]]


def _restorer(kind: str) -> _Restorer:
    if kind == ".docx":
        return _restore_docx
    if kind in _WORKBOOKS:
        return _restore_workbook
    if kind in _TABLES:
        return _restore_table
    return _restore_json if kind == ".json" else _restore_text


@dataclass
class _Restoring:
    """One file being restored: the mapping, what was put back and every text that was read."""

    mapping: Mapping[str, str]
    count: int = 0
    texts: list[str] = field(default_factory=list)

    def pieces(
        self, text: str, escape: _Escape | None = None, *, address: bool = False
    ) -> list[tuple[int, int, str]]:
        """Where each token the mapping knows stands in `text`, and the value to put there."""
        found: list[tuple[int, int, str]] = []
        for start, end, token in _tokens_in(text, address=address):
            value = restored(token, self.mapping, escape=escape)
            if value != token:
                found.append((start, end, value))
        self.count += len(found)
        self.texts.append(_IN_ADDRESS.sub(lambda m: unquote(m[0]), text) if address else text)
        return found

    def into(self, segments: Iterable[Segment], escape: _Escape | None = None) -> None:
        """Put the values back into segments, each into the first run its token lies in."""
        for segment in segments:
            way = _in_address if segment.address else escape
            _write(segment, self.pieces(segment.text, way, address=segment.address))


def _tokens_in(text: str, *, address: bool) -> Iterator[tuple[int, int, str]]:
    """Every token of a text; in the address of a link also those written percent-encoded."""
    found = [(*match.span(), match[0]) for match in _TOKEN_RE.finditer(text)]
    if address:
        for match in _IN_ADDRESS.finditer(text):
            token = unquote(match[0])
            if _TOKEN_RE.fullmatch(token):
                found.append((*match.span(), token))
    yield from sorted(found)


def _in_address(value: str) -> str:
    """A value in the address of a link, where a blank or a quote would make it no address."""
    return _NOT_IN_ADDRESS.sub(lambda match: quote(match[0], safe=""), _in_xml(value))


def _in_xml(value: str) -> str:
    """A value without the characters XML cannot hold, which a text or a PDF can."""
    return _HALF_A_PAIR.sub("", _NOT_IN_XML.sub("", value))


def _in_a_run(value: str) -> str:
    """A value in a DOCX, where a line break inside a run is shown as a blank."""
    return re.sub(r"[\t\r\n]+", " ", _in_xml(value))


# --- a DOCX file ---


def _restore_docx(source: Path, work: _Restoring) -> Callable[[Path], object]:
    with parsing(source):
        refuse_if_it_unpacks_too_far(source, streamed=lambda name: name.startswith("word/media/"))
        package = _docx.Package(source, restoring=True)
        segments = list(_texts_of(package))
        refuse_long_text(len(segment.text) + 1 for segment in segments)
    work.into(segments, _in_a_run)
    return package.save


def _texts_of(package: _docx.Package) -> Iterator[Segment]:
    """Every text and attribute of every part that may hold a token.

    The masking passes over what is markup; here nothing needs to be told apart, since only tokens
    are written over, and nobody is cleared: who edited the copy is named in it on purpose.
    """
    for name, root in package.trees.items():
        lowered = name.lower()
        touch = package._toucher(name)
        if lowered == "[content_types].xml":
            continue
        if lowered.endswith(".rels"):
            for link in root.iter(_docx._RELATIONSHIPS + "Relationship"):
                if link.get("TargetMode") == "External" and link.get("Target"):
                    yield Segment(
                        [Run(link.get("Target"), attribute(link, "Target", touch))], address=True
                    )
            continue
        done: set[Any] = set()
        if package.types.get(lowered, "").endswith(_docx._STORIES):
            for _, segment in _docx._paragraphs(root, touch, done):
                yield segment
        yield from _other_texts(root, touch, done)


def _other_texts(root: Any, touch: Callable[[], None], done: set[Any]) -> Iterator[Segment]:
    """The texts of a part outside its paragraphs: of drawings, equations, data and attributes."""
    for element in root.iter():
        if not isinstance(element.tag, str):  # a comment
            continue
        for name, value in element.items():
            if (element, name) not in done and _MAY_HOLD_A_TOKEN.search(value):
                yield single(value, attribute(element, name, touch))
        if element.tag in _PARAGRAPHS:
            pieces = [p for p in element.iter(_PARAGRAPHS[element.tag]) if p.text]
            pieces = [piece for piece in pieces if piece not in done]
            done.update(pieces)
            yield Segment([Run(piece.text, _text(piece, touch)) for piece in pieces])
        if element not in done and element.text and element.text.strip():
            yield single(element.text, _text(element, touch))
        if element is not root and element.tail and element.tail.strip():
            yield single(element.tail, _tail(element, touch))


# --- a workbook ---


def _restore_workbook(source: Path, work: _Restoring) -> Callable[[Path], object]:
    with parsing(source):
        refuse_if_it_unpacks_too_far(source, streamed=lambda name: name.startswith("xl/media/"))
        refuse_strict_workbook(source)
        book = _xlsx.load(source)
        book.copy = "restored copy"
        segments = _xlsx.segments(book, restoring=True)
    work.into(segments, _in_xml)
    work.texts.extend(_names_in_formulas(book.workbook))
    _keep_as_text(book)
    return lambda path: _xlsx.save(book, path)


def _names_in_formulas(workbook: Any) -> Iterator[str]:
    """The names of cells and tables: a masked one is ``OSOBA_1``, no token, and it stays."""
    for owner in (workbook, *workbook.worksheets):
        yield from owner.defined_names
    for sheet in workbook.worksheets:
        yield from (table.displayName for table in sheet.tables.values())


def _keep_as_text(book: _xlsx.Book) -> None:
    """Mark restored cells that start as a formula does as text, as typing an apostrophe does.

    They are written as text anyway; the mark keeps them so when somebody edits one in Excel.
    """
    for title, row, column in book.masked:
        cell = book.workbook[title]._cells[row, column]
        if cell.data_type != "f" and str(cell.value).startswith(_FORMULA_STARTS):
            cell.quotePrefix = True


# --- text, CSV and JSON ---


def _written(text: str) -> Callable[[Path], object]:
    """Write a text as UTF-8, half a character, which has no bytes there, as its escape."""
    data = text.encode("utf-8", "backslashreplace")
    return lambda path: path.write_bytes(data)


def _spliced(text: str, pieces: Iterable[tuple[int, int, str]]) -> str:
    """Write each value over its place in a text."""
    out: list[str] = []
    cursor = 0
    for start, end, value in pieces:
        out += [text[cursor:start], value]
        cursor = end
    return "".join([*out, text[cursor:]])


def _restore_text(source: Path, work: _Restoring) -> Callable[[Path], object]:
    text = decode(source.read_bytes(), strict=True)
    return _written(_spliced(text, work.pieces(text)))


def _restore_table(source: Path, work: _Restoring) -> Callable[[Path], object]:
    """A CSV file, cell by cell, so that a value with the delimiter in it stays in its cell.

    A cell holds the value as it was: a CSV file has no way to say that a cell is text, and an
    apostrophe would change what every other program reads.
    """
    raw = decode(source.read_bytes(), strict=True)
    dialect: type[csv.Dialect] = dialect_for(raw)
    with parsing(source):
        rows = list(csv_rows(raw, dialect))
    formulas = 0
    for row in rows:
        for index, cell in enumerate(row):
            pieces = work.pieces(cell)
            if pieces:
                row[index] = new = _spliced(cell, pieces)
                formulas += new.startswith(_FORMULA_STARTS) and not _A_NUMBER.fullmatch(new)
    if formulas:
        logger.warning(
            "%d restored cells of the CSV file start as a formula does: import its columns as text "
            "rather than open it in a spreadsheet",
            formulas,
        )
    return _written(_table_text(rows, dialect, raw))


def _restore_json(source: Path, work: _Restoring) -> Callable[[Path], object]:
    """A JSON file, string by string, laid out as it was; one that is no JSON is read as text."""
    raw = decode(source.read_bytes(), strict=True)
    if not _json.is_json(raw):
        return _restore_text(source, work)
    pieces: list[tuple[int, int, str]] = []
    for value in _json.values_in(raw):
        if value.number:
            continue
        written = raw[value.start : value.end]
        places = range(len(written) + 1)
        text = written
        if "\\" in written:
            # "\u003cOSOBA_1\u003e": many programs write a bracket or a Polish letter this way.
            found = list(_JSON_CHARACTER.finditer(written))
            text = "".join(json.loads(f'"{match[0]}"', strict=False) for match in found)
            places = [*(match.start() for match in found), len(written)]  # type: ignore[assignment]
        pieces += [
            (value.start + places[start], value.start + places[end], put)
            for start, end, put in work.pieces(text, _in_json)
        ]
    return _written(_spliced(raw, pieces))


def _in_json(value: str) -> str:
    """A value inside a JSON string.

    The mapping of a masked JSON file holds a value as that file spells it, escapes included, and
    one of a letter as it reads: what is a string's inside already goes back as it is, and
    anything else is escaped.
    """
    try:
        json.loads(f'"{value}"')
    except ValueError:
        return json.dumps(value, ensure_ascii=False)[1:-1]
    return value
