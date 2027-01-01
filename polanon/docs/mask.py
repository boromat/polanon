"""Masked copies of files, each in its own format, and several files of one case with one mapping.

A DOCX file stays a DOCX file with its formatting, a workbook stays a workbook, and a text or CSV
file stays one too. A PDF or a picture is written out as text, ``.txt`` or ``.docx``: its layout is
not rebuilt. Every file is masked as one text, so a value recognised anywhere in it is masked
everywhere in it, and :func:`mask_files` masks the files of one case with one mapping, so a person
keeps one token in all of them.
"""

from __future__ import annotations

import contextlib
import csv
import errno
import io
import os
import re
import secrets
from collections import deque
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from polanon.docs import _docx, _json, _xlsx
from polanon.docs import names as _names
from polanon.docs._cells import NEARBY, Labels, boxes_in
from polanon.docs._segments import Run, Segment, mask_segments, mask_text, single
from polanon.docs.extract import (
    IMAGE_SUFFIXES,
    TEXT_SUFFIXES,
    UNSUPPORTED,
    UnsupportedFileError,
    csv_rows,
    decode,
    dialect_for,
    extract_text,
    naming,
    parsing,
    refuse_if_it_unpacks_too_far,
    refuse_strict_workbook,
    require_extra,
)
from polanon.turn import settled
from polanon.types import (
    MaskingUnavailableError,
    as_path,
    check_anonymizer,
    check_mapping,
    check_no_judge,
    noted,
)

if TYPE_CHECKING:
    from polanon import Anonymizer
    from polanon.types import AnonymizationResult

#: What :func:`mask_files` writes a PDF or a picture as.
TextFormat = Literal["txt", "docx"]

_TABLES = frozenset({".csv", ".tsv"})
_WORKBOOKS = frozenset({".xlsx", ".xlsm"})
#: Masked into a copy in their own format.
_SAME_FORMAT = frozenset({".docx", *_WORKBOOKS, *_TABLES, *TEXT_SUFFIXES, ".json"})
#: Masked into text, as ``.txt`` or ``.docx``.
_AS_TEXT = frozenset({".pdf", *IMAGE_SUFFIXES})

#: Every file name ending :func:`mask_file` takes, lowercased.
MASKABLE_SUFFIXES = _SAME_FORMAT | _AS_TEXT

#: Characters XML cannot hold, which a PDF's text can: a form feed between pages, a stray control.
_NOT_IN_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")

#: Half of a character outside the Basic Multilingual Plane, such as an emoji: a damaged font of a
#: PDF gives one alone, and no encoding of a file has it.
_HALF_A_PAIR = re.compile("[\ud800-\udfff]")


def mask_file(
    src: str | Path,
    dst: str | Path,
    anonymizer: Anonymizer,
    mapping: Mapping[str, str] | None = None,
) -> AnonymizationResult:
    """Write a masked copy of a file, in its own format, and return what masking it found.

    A DOCX file keeps its formatting run by run, and every text in it is masked, also what Word
    keeps without showing it. A workbook is masked cell by cell with one mapping, its formulas,
    names and sheet titles among them; an .xlsm loses its macros. What cannot be read, such as an
    embedded file, is left out, or has the file refused. Text and CSV files are masked as text, a
    CSV cell by cell, and written as UTF-8. A PDF, and a picture by OCR, is read as text and written
    as ``.txt`` or ``.docx``, as `dst` names it. Pictures inside a document stay as they are.

    The whole file is masked as one text, so a value recognised anywhere in it is masked in every
    place it appears, also before the place it was recognised.

    Args:
        src: the file to mask; its suffix, in any case, tells its format.
        dst: where to write the masked copy: the same format as `src`, or for a PDF or a picture
            ``.txt`` or ``.docx``. It is replaced when it exists; it is never `src` itself.
        anonymizer: masks the text; it must have no stage-2 judge, which needs an event loop.
        mapping: token -> original value from earlier files of the same case, as
            ``result.mapping`` gives it. It is read, never modified.

    Returns:
        The result of masking the file's text as one text: `original` and `anonymized` hold every
        text the file keeps, in reading order, and `mapping` the whole mapping, the one given
        included, to restore the copy or to pass to the next file of the case.

    Raises:
        UnsupportedFileError: for a kind of file not masked here (its reason
            :data:`~polanon.docs.extract.UNSUPPORTED`), or one that cannot be read; see
            :func:`~polanon.docs.extract_text`.
        ValueError: for a `dst` in another format, or the same file as `src`, and for an
            anonymizer with a stage-2 judge.
        ModuleNotFoundError: for a PDF, DOCX or XLSX file without ``pip install "polanon[docs]"``.
        MaskingUnavailableError: when masking fails, and for an Office file with a part that is
            neither read nor safe to leave out, or with a DTD. Nothing is written then.
        OSError: when `src` cannot be read or `dst` written.
    """
    check_mapping(mapping)
    source, target = as_path("src", src), as_path("dst", dst)
    with naming(source):
        masker = _plan(source, target, anonymizer)
        with source.open("rb"):  # a missing or locked file is an OSError, not a damaged one
            pass
        if not target.parent.is_dir():
            # The copy is written beside its place first: the error named that file, not this one.
            raise FileNotFoundError(
                errno.ENOENT, "the directory for the masked copy does not exist", str(target.parent)
            )
        return masker(source, target, anonymizer, dict(mapping or {}))


def mask_files(
    paths: Iterable[str | Path],
    out_dir: str | Path,
    anonymizer: Anonymizer,
    mapping: Mapping[str, str] | None = None,
    *,
    text_format: TextFormat = "txt",
    neutral_names: dict[str, str] | None = None,
) -> dict[str, str]:
    """Mask the files of one case into `out_dir`, with one mapping for all of them.

    Each file is masked by :func:`mask_file`, with the mapping of the files before it, so a person
    keeps one token in all of them. A value first recognised in a later file is masked in the
    earlier ones too: a file is masked once more, from its original, when the mapping grew after
    it was masked, as :class:`~polanon.MaskedTurn` does with the messages of a call.

    Args:
        paths: the files of the case.
        out_dir: the directory to write the masked copies to, under their own names; it is made
            when it does not exist. A PDF and a picture are written as text, their suffix
            replaced by ``.txt`` or ``.docx``.
        anonymizer: masks the text; see :func:`mask_file`.
        mapping: token -> original value from earlier, to go on with.
        text_format: what a PDF and a picture are written as, "txt" or "docx".
        neutral_names: a dict to write the copies under names that say nothing,
            ``dokument-1.docx``, ``dokument-2.txt``, in the order of `paths`, and to fill with the
            name each original had: ``{"dokument-1.docx": "umowa Anna Nowak.docx"}``. Pass ``{}``,
            or the dict of the case's earlier files: the numbers go on from it. It is filled once
            every copy is written; when one fails, it stays as it was and none of the copies is
            left. **It holds the originals' names: keep it as you keep the mapping.**
            :func:`~polanon.docs.original_name` reads it back. None, the default, keeps the names.

    Returns:
        The case's whole mapping, token -> original value, the one given included. Keep it the way
        you would keep the originals: it is what restores them.

    Raises:
        ValueError: for two files that would be written under one name, a file that would be
            written over one of the originals, and an unknown `text_format`.
        FileExistsError: when `out_dir` holds a file of a neutral name already: it may be another
            case's, and its table would then name the wrong original.
        UnsupportedFileError, ModuleNotFoundError, MaskingUnavailableError, OSError: as
            :func:`mask_file` raises them. Every file is checked before the first one is written.
    """
    return _mask_case(
        paths, out_dir, anonymizer, mapping, text_format=text_format, neutral_names=neutral_names
    )[0]


def _mask_case(
    paths: Iterable[str | Path],
    out_dir: str | Path,
    anonymizer: Anonymizer,
    mapping: Mapping[str, str] | None = None,
    *,
    text_format: TextFormat = "txt",
    neutral_names: dict[str, str] | None = None,
) -> tuple[dict[str, str], list[AnonymizationResult]]:
    """Do what :func:`mask_files` does, and return each file's last result with the mapping.

    The command line counts the tokens of every copy in its report, as the copies hold them.
    """
    check_mapping(mapping)
    _check_text_format(text_format)
    if isinstance(paths, str | os.PathLike):
        raise TypeError("mask_files takes a list of files, not one: pass [path], or use mask_file")
    given: object = paths
    if isinstance(given, bytes) or not isinstance(given, Iterable):
        raise TypeError(f"mask_files takes a list of files, not {type(given).__name__}")
    sources = [as_path("each of the files", path) for path in paths]
    directory = as_path("out_dir", out_dir)
    if out_dir == "":  # a setting that was not there put the copies where the program ran
        raise ValueError("out_dir is empty: name a directory, '.' for the current one")
    copies = [masked_name(source, text_format) for source in sources]
    named: dict[str, str] = {}
    if neutral_names is not None:
        _names.check_names(neutral_names)
        copies = _names.neutral(copies, neutral_names)
        named = {copy: source.name for copy, source in zip(copies, sources, strict=True)}
    targets = [directory / copy for copy in copies]
    # Files are named after people, so these messages count them instead.
    seen: dict[str, int] = {}
    for number, target in enumerate(targets, 1):
        key = os.path.normcase(str(target.resolve()))
        if key in seen:
            raise ValueError(
                f"files {seen[key]} and {number} of the list would both be written under one "
                "name: rename one, or mask them into two directories"
            )
        seen[key] = number
    originals = {os.path.normcase(str(source.resolve())) for source in sources}
    for number, target in enumerate(targets, 1):
        if os.path.normcase(str(target.resolve())) in originals:
            raise ValueError(
                f"the copy of file {number} of the list would be written over one of the files to "
                "mask: choose another directory"
            )
    if neutral_names is not None:
        for target in targets:
            if os.path.lexists(target):
                raise FileExistsError(
                    errno.EEXIST,
                    "a file of that name is there already, maybe a copy of another case: choose "
                    "another directory, or go on with that case's table of names",
                    str(target),
                )
    maskers = []
    for index, (source, target) in enumerate(zip(sources, targets, strict=True)):
        with _counting(index, sources):
            maskers.append(_plan(source, target, anonymizer))
            with source.open("rb"):
                pass
    directory.mkdir(parents=True, exist_ok=True)
    whole = dict(mapping or {})
    results: dict[int, AnonymizationResult] = {}

    def mask(index: int) -> None:
        with _counting(index, sources):
            result = maskers[index](sources[index], targets[index], anonymizer, dict(whole))
        whole.update(result.mapping)
        results[index] = result  # the last masking of a file is the copy written

    try:
        settled(list(range(len(sources))), mask, lambda: len(whole))
    except BaseException:
        if neutral_names is not None:  # nobody could tell whose copies these are
            for target in targets:
                with contextlib.suppress(OSError):
                    target.unlink()
        raise
    if neutral_names is not None:
        neutral_names.update(named)
    return whole, [results[index] for index in range(len(sources))]


@contextlib.contextmanager
def _counting(index: int, sources: list[Path]) -> Iterator[None]:
    """Say which file of the list an error is about: its place in a note, its name in `filename`."""
    try:
        with naming(sources[index]):
            yield
    except Exception as exc:
        if len(sources) > 1:
            noted(exc, f"in file {index + 1} of the {len(sources)} to mask")
        raise


def _check_text_format(text_format: object) -> None:
    if text_format not in ("txt", "docx"):
        raise ValueError(f"text_format is 'txt' or 'docx', not {text_format!r}")


def masked_name(path: str | Path, text_format: TextFormat = "txt") -> str:
    """The name :func:`mask_files` gives the masked copy of `path`."""
    path = as_path("path", path)
    _check_text_format(text_format)
    if path.suffix.lower() in _AS_TEXT:
        return path.with_suffix(f".{text_format}").name
    return path.name


_Masker = Callable[[Path, Path, "Anonymizer", dict[str, str]], "AnonymizationResult"]


def _plan(source: Path, target: Path, anonymizer: Anonymizer) -> _Masker:
    """Check what masking `source` into `target` needs, and return what masks it.

    Raises:
        UnsupportedFileError, ValueError, ModuleNotFoundError: as :func:`mask_file` describes.
    """
    check_anonymizer(anonymizer, "masking a file")
    kind = source.suffix.lower()
    if kind not in MASKABLE_SUFFIXES:
        raise UnsupportedFileError(UNSUPPORTED)
    check_no_judge(anonymizer.judge, "mask_file")
    written = target.suffix.lower()
    if target.is_dir():
        raise ValueError(
            "the masked copy is a file, and this is a directory: name the file in it, or use "
            "mask_files, which takes a directory"
        )
    if kind in _AS_TEXT:
        if written not in (".txt", ".docx"):
            raise ValueError(f"a {kind} file is masked into text: name the copy .txt or .docx")
    elif written != kind and not (kind in TEXT_SUFFIXES and written in TEXT_SUFFIXES):
        raise ValueError(
            f"a {kind} file is masked into a {kind} file: "
            + (
                f"name the copy {kind}, not {written}"
                if written
                else f"end the copy's name in {kind}"
            )
        )
    with contextlib.suppress(OSError):
        if target.exists() and target.samefile(source):
            raise ValueError("the masked copy cannot be written over the file it is made from")
    require_extra(kind)
    if written == ".docx":
        require_extra(".docx")
    if kind == ".docx":
        return _mask_docx
    if kind in _WORKBOOKS:
        return _mask_workbook
    if kind in _TABLES:
        return _mask_table
    if kind in _AS_TEXT:
        return _mask_as_text
    if kind == ".json":
        return _mask_json
    return _mask_text


def _mask_docx(
    source: Path, target: Path, anonymizer: Anonymizer, mapping: dict[str, str]
) -> AnonymizationResult:
    with parsing(source):
        refuse_if_it_unpacks_too_far(source, streamed=lambda name: name.startswith("word/media/"))
        package = _docx.Package(source)
        segments = package.segments()
    result = mask_segments(anonymizer, segments, mapping)
    _write_atomically(target, package.save)
    return result


def _mask_workbook(
    source: Path, target: Path, anonymizer: Anonymizer, mapping: dict[str, str]
) -> AnonymizationResult:
    with parsing(source):
        # Unlike reading for text, masking holds every worksheet in memory at once.
        refuse_if_it_unpacks_too_far(source, streamed=lambda name: name.startswith("xl/media/"))
        refuse_strict_workbook(source)
        book = _xlsx.load(source)
        segments = _xlsx.segments(book)
    result = mask_segments(anonymizer, segments, mapping)
    _write_atomically(target, lambda path: _xlsx.save(book, path))
    return result


def _mask_text(
    source: Path, target: Path, anonymizer: Anonymizer, mapping: dict[str, str]
) -> AnonymizationResult:
    """A text file, masked as it is and written as UTF-8, its line endings as they came."""
    result = mask_text(anonymizer, decode(source.read_bytes(), strict=True), mapping)
    _write_atomically(target, lambda path: path.write_bytes(result.anonymized.encode("utf-8")))
    return result


def _mask_json(
    source: Path, target: Path, anonymizer: Anonymizer, mapping: dict[str, str]
) -> AnonymizationResult:
    """A JSON file, masked as its own text and still JSON after it.

    Every string and number is masked where it stands and the marks between them stay, so the copy
    is laid out as the file was. A number that is masked becomes a string: a token is no number.
    A file with a record in every line is JSON too; one that is none is masked as text.
    """
    raw = decode(source.read_bytes(), strict=True)
    if not _json.is_json(raw):
        return _mask_text(source, target, anonymizer, mapping)
    pieces: list[str] = []
    segments: list[Segment] = []
    position = 0
    for value in _json.values_in(raw):
        before = raw[position : value.start]
        if segments:
            segments[-1].end = before
        else:
            segments.append(Segment(end=before))
        pieces += [before, raw[value.start : value.end]]
        segments.append(single(value.text, _put(pieces, len(pieces) - 1, value.number), ""))
        position = value.end
    pieces.append(raw[position:])
    segments.append(Segment([Run(raw[position:])], ""))  # so the result holds the whole text
    result = mask_segments(anonymizer, segments, mapping)
    _write_atomically(target, lambda path: path.write_bytes("".join(pieces).encode("utf-8")))
    return result


def _put(pieces: list[str], index: int, number: bool) -> Callable[[str], None]:
    """Write a masked JSON value into its place, a number as a string."""

    def write(text: str) -> None:
        pieces[index] = f'"{text}"' if number else text

    return write


def _mask_table(
    source: Path, target: Path, anonymizer: Anonymizer, mapping: dict[str, str]
) -> AnonymizationResult:
    """A CSV file masked as the text of its rows, and written back cell for cell.

    Written back by the csv module, with the delimiter and the quote the file uses, so a token
    never splits a cell or joins two, whatever the value it replaced held. A number is read as in a
    workbook: a spreadsheet that saved the file took the first zero of a PESEL.
    """
    raw = decode(source.read_bytes(), strict=True)
    dialect = dialect_for(raw)
    with parsing(source):
        rows = list(csv_rows(raw, dialect))
    segments: list[Segment] = []
    labels = Labels()
    above: deque[str] = deque(maxlen=NEARBY)
    for number, row in enumerate(rows, 1):

        def put(index: int, row: list[str] = row) -> Callable[[str], None]:
            def write(text: str) -> None:
                row[index] = text

            return write

        cells = [
            single(labels.text(number, index + 1, value, None), put(index), "\t")
            for index, value in enumerate(row)
        ]
        for box in boxes_in(row, above):
            runs = [run for place in box.cells for run in cells[place].runs]
            for place in box.cells:
                cells[place].runs = []
            for index in sorted(box.breaks, reverse=True):
                runs.insert(index, Run("."))
            cells[box.cells[0]].runs = runs
        above.extend([value for value in row if value.strip()][:NEARBY])
        if cells:
            cells[-1].end = "\n"
        segments.extend(cells)
    result = mask_segments(anonymizer, segments, mapping)
    out = _table_text(rows, dialect, raw)
    _write_atomically(target, lambda path: path.write_bytes(out.encode("utf-8")))
    return result


def _table_text(rows: list[list[str]], dialect: type[csv.Dialect], raw: str) -> str:
    """Write rows as the CSV text `raw` they were read from is written."""
    line_end = "\r\n" if "\r\n" in raw else "\n"
    buffer = io.StringIO(newline="")
    writer = csv.writer(
        buffer,
        delimiter=dialect.delimiter,
        quotechar=dialect.quotechar or '"',
        doublequote=True,
        lineterminator=line_end,
    )
    writer.writerows(rows)
    out = buffer.getvalue()
    if not raw.endswith(("\n", "\r")):
        out = out.removesuffix(line_end)
    return out


def _mask_as_text(
    source: Path, target: Path, anonymizer: Anonymizer, mapping: dict[str, str]
) -> AnonymizationResult:
    """A PDF or a picture: its text, by OCR where it has no text layer, masked into text."""
    text = extract_text(source, max_chars=None)
    if _HALF_A_PAIR.search(text):
        raise MaskingUnavailableError(
            "the text of the file holds half of a character, a surrogate without its pair, which "
            "no file can be written with, so nothing of it is written"
        )
    result = mask_text(anonymizer, text, mapping)
    if target.suffix.lower() == ".docx":
        _write_atomically(target, lambda path: _write_docx(result.anonymized, path))
    else:
        _write_atomically(target, lambda path: path.write_bytes(result.anonymized.encode("utf-8")))
    return result


def _write_docx(text: str, path: Path) -> None:
    """Write text as a DOCX file, a paragraph a line."""
    from docx import Document

    document = Document()
    for line in text.splitlines():
        document.add_paragraph(_NOT_IN_XML.sub("", line))
    document.save(str(path))


def _write_atomically(target: Path, write: Callable[[Path], Any]) -> None:
    """Write a file next to `target` and move it into place, so a failure leaves no half copy."""
    temporary = target.with_name(f".{target.stem}.{secrets.token_hex(4)}.polanon{target.suffix}")
    try:
        write(temporary)
        os.replace(temporary, target)
    except BaseException:
        with contextlib.suppress(OSError):
            temporary.unlink()
        raise
