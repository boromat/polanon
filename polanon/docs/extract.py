"""Text from documents: PDF, DOCX, XLSX, CSV, JSON, plain text and, with OCR, scans and photos.

Everything becomes plain text, because the guards read text. Formatting is not kept: the goal is a
text a model can reason about, not a rendering of the document. To get a masked copy of the file
itself, in its own format, use :func:`polanon.docs.mask_file`.

Only the first `max_chars` characters are kept, so every extractor reads rows, paragraphs and pages
lazily and stops once it has that much. An ordinary export of a few hundred thousand rows otherwise
kept a worker busy for many seconds to produce text that was then thrown away.

A DOCX or XLSX file is a ZIP archive of XML, and XML that repeats itself compresses a few hundred
times: a 3 MB file can hold a gigabyte. python-docx parses the whole document, and openpyxl the
whole table of shared strings, before the first paragraph or row can be read, at about eight and
three times the size of that XML in memory. So the sizes the archive declares are checked first,
and a file that would unpack past `MAX_PARSED_XML_BYTES` or `MAX_UNPACKED_BYTES` is refused unread.
So is one that asks for far more than it holds, such as a table cell a billion columns wide; see
:mod:`polanon.docs._cells`.

Reading PDF, DOCX and XLSX files needs the ``docs`` extra, ``pip install "polanon[docs]"``; scans
and photos need OCR as well, see :mod:`polanon.docs.ocr`. Plain text, CSV and JSON need nothing
beyond the standard library.
"""

from __future__ import annotations

import codecs
import contextlib
import csv
import importlib.util
import io
import itertools
import json
import logging
import threading
import zipfile
from collections import Counter, deque
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path
from typing import Any

from polanon.docs import _docx_text, _json, _pdf, ocr
from polanon.docs._cells import (
    MAX_TEXT_CHARS,
    NEARBY,
    Labels,
    TooMuchError,
    check_document,
    quiet,
    with_joined_boxes,
)
from polanon.types import MaskingUnavailableError, as_path

logger = logging.getLogger(__name__)

#: A PDF starts with this marker, somewhere in its first kilobyte.
PDF_MARKER = b"%PDF-"

#: How many characters :func:`extract_text` keeps unless told otherwise.
MAX_CHARS = 200_000
TRUNCATION_MARKER = "\n\n[... dokument skrócony / document truncated ...]"
#: What a page of a PDF that is a picture reads as when OCR is not installed and other pages have
#: text.
UNREAD_PAGE_MARKER = "[... strona jest obrazem, nie odczytano / page is a picture, not read ...]"

#: Why an :class:`UnsupportedFileError` was raised. Its message is one of these and nothing else,
#: so a program can tell the cases apart and say so in its user's language.
UNSUPPORTED = "unsupported"
OCR_UNAVAILABLE = "ocr_unavailable"
UNREADABLE = "unreadable"
UNPACKS_TOO_LARGE = "unpacks_too_large"
IMAGE_TOO_LARGE = "image_too_large"

#: The XML in an Office file that its parser holds in memory all at once: the whole document of a
#: DOCX, everything but the worksheets of an XLSX. Generous for any real document.
MAX_PARSED_XML_BYTES = 64 * 1024 * 1024
#: Everything an Office file unpacks to, worksheets included. openpyxl streams those, so this bounds
#: time rather than memory: a 10 MB export of 400,000 rows unpacks to about 105 MB.
MAX_UNPACKED_BYTES = 200 * 1024 * 1024
#: Cells of a workbook walked through, empty ones included, before the rest is left out. A row
#: that names one cell in column A and one in XFD is still padded in between; this bounds the time
#: such a file takes, since its size does not. A real export of 200,000 characters has far fewer.
#: A DOCX whose tables have more, which takes a hostile file, is refused.
MAX_XLSX_CELLS = 2_000_000


#: What to do about each reason, in English, for a log or a terminal.
_WHAT_TO_DO = {
    UNREADABLE: "the file is damaged, protected with a password, or not what its name says: open "
    "it in its own program and save it again, without a password",
    OCR_UNAVAILABLE: 'it is a scan, and OCR is not installed: pip install "polanon[ocr]", and '
    "tesseract with its Polish language data",
    UNPACKS_TOO_LARGE: "it unpacks to more than polanon reads: split it into smaller files",
    IMAGE_TOO_LARGE: "a picture or a page of it has more pixels than polanon reads: scan it at a "
    "lower resolution",
}


class UnsupportedFileError(ValueError):
    """A file that cannot be turned into text, or masked.

    The message is the reason alone, one of :data:`UNSUPPORTED`, :data:`UNREADABLE`,
    :data:`OCR_UNAVAILABLE`, :data:`UNPACKS_TOO_LARGE` or :data:`IMAGE_TOO_LARGE`, and never quotes
    the file: a parser's own message can hold a piece of the document.

    Attributes:
        reason: the same reason, for a program to compare.
        filename: the file, named as it was given, where the function that raised it knows it,
            as :class:`OSError` names one.
        hint: what to do about it, in English. A traceback shows it under the reason, as a note.
    """

    def __init__(self, reason: str, filename: str | None = None) -> None:
        """Record the reason, which is the whole message, and the file where it is known."""
        super().__init__(reason)
        self.reason = reason
        self.filename = filename
        self.hint = _hint(reason)
        if self.hint:
            self.add_note(self.hint)


def _hint(reason: str) -> str:
    if reason == UNSUPPORTED:
        return f"polanon reads {', '.join(sorted(SUPPORTED_SUFFIXES))} files: save it as one"
    return _WHAT_TO_DO.get(reason, "")


@contextlib.contextmanager
def naming(path: Path) -> Iterator[None]:
    """Name the file in the error raised while it is read or masked, in its ``filename``."""
    try:
        yield
    except (UnsupportedFileError, MaskingUnavailableError) as exc:
        if exc.filename is None:
            exc.filename = str(path)
        raise


def extract_text(path: str | Path, *, max_chars: int | None = MAX_CHARS) -> str:
    """Return the text of a document, the kind of which its file name's suffix tells.

    Args:
        path: the file. Its suffix, in any case, picks the reader; see :data:`SUPPORTED_SUFFIXES`.
        max_chars: how many characters to keep; a longer text is cut and ends with
            :data:`TRUNCATION_MARKER`. None keeps the whole text.

    Returns:
        The document as text: the pages of a PDF headed with their numbers, the sheets of a
        workbook with their names, the cells of a row and of a CSV line apart by tabs. A DOCX comes
        in its own order, with its headers, footers and notes at the end; text that was deleted
        while changes were tracked, comments and properties are not in it. A PDF comes with the
        fields of its form and the notes on its pages.

    What a file shows and this does not read, such as a chart in a DOCX, or a page that is a picture
    where OCR is not installed, is said in a warning in the log, and such a page in the text too.

    Raises:
        UnsupportedFileError: for a suffix no reader takes (:data:`UNSUPPORTED`), a file its
            reader cannot parse (:data:`UNREADABLE`), an Office file that unpacks too far
            (:data:`UNPACKS_TOO_LARGE`), and a scan when OCR is not installed
            (:data:`OCR_UNAVAILABLE`) or its picture is too large (:data:`IMAGE_TOO_LARGE`).
        ModuleNotFoundError: for a PDF, DOCX or XLSX file without the ``docs`` extra.
        OSError: when the file cannot be opened at all.
        TypeError: for a `path` that is no path, and a `max_chars` that is no whole number.
        ValueError: for a `max_chars` below zero, which cut the end of the text off.
    """
    path = as_path("path", path)
    if max_chars is not None:
        if not isinstance(max_chars, int):
            raise TypeError(
                "max_chars is a number of characters, or None for all of them, not "
                f"{type(max_chars).__name__}"
            )
        if max_chars < 0:
            raise ValueError(f"max_chars is zero or more, or None for no limit, not {max_chars}")
    suffix = path.suffix.lower()
    with naming(path):
        extractor = _EXTRACTORS.get(suffix)
        if extractor is None:
            raise UnsupportedFileError(UNSUPPORTED)
        require_extra(suffix)
        with path.open("rb"):  # a missing or locked file is an OSError, not a damaged one
            pass
        with parsing(path):
            text = extractor(path, max_chars)
    return _truncate(text, max_chars)


def _kind(path: Path) -> str:
    """What the log calls a file: its kind, as people name files after whom they are about.

    The program that asked for the file knows its name, and an :class:`UnsupportedFileError` has it.
    """
    suffix = path.suffix.lower()
    return f"a {suffix} file" if suffix in _EXTRACTORS else "a file"


@contextlib.contextmanager
def parsing(path: Path) -> Iterator[None]:
    """Turn whatever a parser raises into :data:`UNREADABLE`, without quoting the file.

    A damaged or password-protected file fails deep inside a parser, with whatever exception that
    parser uses, and its message can quote the document. So only the type is logged.
    """
    try:
        yield
    except (UnsupportedFileError, ModuleNotFoundError, MaskingUnavailableError):
        raise
    except ocr.ImageTooLargeError:
        raise UnsupportedFileError(IMAGE_TOO_LARGE) from None
    except TooMuchError:
        raise UnsupportedFileError(UNPACKS_TOO_LARGE) from None
    except Exception as exc:
        logger.info("could not read %s: %s", _kind(path), type(exc).__name__)
        raise UnsupportedFileError(UNREADABLE) from None


#: The package each kind of document is read with, imported by this name, and its name on PyPI.
_PACKAGES = {
    ".pdf": ("pypdf", "pypdf"),
    ".docx": ("docx", "python-docx"),
    ".xlsx": ("openpyxl", "openpyxl"),
    ".xlsm": ("openpyxl", "openpyxl"),
}


def require_extra(suffix: str) -> None:
    """Fail now, with the command that fixes it, when the reader for `suffix` is not installed.

    Raises:
        ModuleNotFoundError: naming ``pip install "polanon[docs]"``.
    """
    needed = _PACKAGES.get(suffix.lower())
    if needed is None:
        return
    module, package = needed
    if importlib.util.find_spec(module) is None:
        raise ModuleNotFoundError(
            f'reading {suffix.lower()} files needs {package}: pip install "polanon[docs]"',
            name=module,
        )


def _truncate(text: str, max_chars: int | None) -> str:
    if max_chars is None or len(text) <= max_chars:
        return text
    return text[:max_chars] + TRUNCATION_MARKER


def _join_capped(parts: Iterable[str], max_chars: int | None, separator: str = "\n") -> str:
    """Join `parts`, stopping as soon as the result is longer than `max_chars`.

    The text past that point is cut by `_truncate` anyway; what matters is that the parts beyond it
    are never produced. Stopping only once the limit is exceeded, not reached, keeps the result long
    enough for `_truncate` to add its marker whenever something was left out.
    """
    kept: list[str] = []
    size = 0
    for part in parts:
        size += len(part) + (len(separator) if kept else 0)
        kept.append(part)
        if max_chars is not None and size > max_chars:
            break
    return separator.join(kept)


def _row_text(cells: list[str], max_chars: int | None) -> str:
    """Join the cells of a row by tabs, stopping past `max_chars` as :func:`_join_capped` does.

    Many cells of an Office file can hold one long text that the file keeps once, so a single row
    can come to gigabytes.

    Raises:
        TooMuchError: for a row longer than any text that is read whole.
    """
    limit = MAX_TEXT_CHARS if max_chars is None else max_chars
    if sum(map(len, cells)) + len(cells) <= limit:
        return "\t".join(cells)
    if max_chars is None:
        raise TooMuchError
    return _join_capped((cell[: max_chars + 1] for cell in cells), max_chars, "\t")


def _within_reason(parts: Iterable[str]) -> Iterator[str]:
    """Pass the rows and paragraphs of an Office file on until they come to too much text."""
    size = 0
    for part in parts:
        size += len(part)
        if size > MAX_TEXT_CHARS:
            raise TooMuchError
        yield part


def decode(raw: bytes, *, strict: bool = False) -> str:
    """Decode bytes as Unicode by their byte-order mark, then UTF-8, then cp1250 line by line.

    UTF-16 is what PowerShell 5.1, Notepad's "Unicode" and Excel's "Unicode Text" write. Read as
    cp1250 it "succeeds" with a NUL between every letter, and the guards, which read words and
    digit runs, then miss the PESEL and the e-mail address in it while a model reads it fine.
    So a byte-order mark decides first, UTF-16 without one is told by its NUL bytes, and text that
    still holds a NUL after decoding is refused: it is binary, or an encoding not recognised here,
    and masking cannot be trusted on it.

    A file that is not UTF-8 as a whole is read line by line, each line UTF-8 or else cp1250, so one
    line from older Polish software does not turn the UTF-8 names of the others into mojibake that
    no guard recognises.

    Args:
        raw: the file's bytes.
        strict: refuse bytes that are none of those encodings. Otherwise they are decoded with
            replacement characters: a document with a few unreadable bytes is still worth reading,
            but a masked copy written from it would no longer hold the file's own text.

    Raises:
        UnsupportedFileError: with :data:`UNREADABLE` when the decoded text holds a NUL character,
            and in strict mode for bytes that are not text in any of those encodings.
    """
    try:
        text = _decode_unchecked(raw, "strict" if strict else "replace")
    except UnicodeDecodeError:
        raise UnsupportedFileError(UNREADABLE) from None
    if "\x00" in text:
        raise UnsupportedFileError(UNREADABLE)
    return text


def _decode_unchecked(raw: bytes, errors: str) -> str:
    """Decode by byte-order mark, then as UTF-16 when NUL bytes say so, then UTF-8 or cp1250."""
    for mark, encoding in _BYTE_ORDER_MARKS:
        if raw.startswith(mark):
            return raw[len(mark) :].decode(encoding, errors)
    utf16 = _utf16_without_mark(raw)
    if utf16:
        return raw.decode(utf16, errors)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    return "".join(_decode_line(line, errors) for line in raw.splitlines(keepends=True))


def _decode_line(line: bytes, errors: str) -> str:
    for encoding in ("utf-8", "cp1250"):
        try:
            return line.decode(encoding)
        except UnicodeDecodeError:
            continue
    return line.decode("utf-8", errors)


#: Longest first: the UTF-32 little-endian mark begins with the UTF-16 one.
_BYTE_ORDER_MARKS = (
    (codecs.BOM_UTF32_LE, "utf-32-le"),
    (codecs.BOM_UTF32_BE, "utf-32-be"),
    (codecs.BOM_UTF8, "utf-8"),
    (codecs.BOM_UTF16_LE, "utf-16-le"),
    (codecs.BOM_UTF16_BE, "utf-16-be"),
)


def _utf16_without_mark(raw: bytes) -> str | None:
    """Return the UTF-16 byte order of text saved without a mark, or None when it is not UTF-16.

    Text in a Latin script saved as UTF-16 has a NUL in every other byte: the odd ones for
    little-endian, the even ones for big-endian. Text in any 8-bit encoding has almost none.
    """
    sample = raw[:4096]
    pairs = len(sample) // 2
    if pairs < 2:
        return None
    if sample[1::2].count(0) > pairs * 0.3:
        return "utf-16-le"
    if sample[0::2].count(0) > pairs * 0.3:
        return "utf-16-be"
    return None


def _from_plain(path: Path, max_chars: int | None) -> str:
    return decode(path.read_bytes())


class _QuietPypdf:
    """Keeps pypdf's warnings out of the log while files are read, and only then.

    pypdf warns about damaged files in its own words, and some of those quote the file: given a
    text file named .pdf it logged the first bytes it found in place of a header. Its errors still
    show. The level of its logger is the application's to set, so the last of the threads reading a
    file puts it back, unless somebody has set another one meanwhile.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._reading = 0
        self._level = logging.NOTSET

    def __enter__(self) -> None:
        pypdf = logging.getLogger("pypdf")
        with self._lock:
            if not self._reading:
                self._level = pypdf.level
                if pypdf.getEffectiveLevel() < logging.ERROR:
                    pypdf.setLevel(logging.ERROR)
            self._reading += 1

    def __exit__(self, *_: object) -> None:
        pypdf = logging.getLogger("pypdf")
        with self._lock:
            self._reading -= 1
            if not self._reading and pypdf.level == logging.ERROR:
                pypdf.setLevel(self._level)


_quiet_pypdf = _QuietPypdf()


def _from_pdf(path: Path, max_chars: int | None) -> str:
    with _quiet_pypdf:
        return _read_pdf(path, max_chars)


def _read_pdf(path: Path, max_chars: int | None) -> str:
    from pypdf import PdfReader

    with path.open("rb") as handle:
        if PDF_MARKER not in handle.read(1024):
            raise UnsupportedFileError(UNREADABLE)
    reader = PdfReader(str(path))
    unread: list[int] = []
    pictures = texts = False

    def pages() -> Iterator[str]:
        nonlocal pictures, texts
        for number, page in enumerate(reader.pages, 1):
            found = [_pdf.page_text(page)]
            scan = _pdf.is_a_scan(page, found[0])
            pictures = pictures or scan
            if scan and ocr.ocr_available():
                found.append(_pdf.tidied(ocr.ocr_page(page)))
            found = [text for text in (*found, *_pdf.notes_of(page)) if text.strip()]
            texts = texts or bool(found)
            if scan and not ocr.ocr_available():
                unread.append(number)
                found.append(UNREAD_PAGE_MARKER)
            yield "\n".join(found)

    whole = _join_capped(_numbered(pages()), max_chars, "\n\n")
    if _pdf.has_xfa(reader):
        logger.warning("%s holds a form of the XFA kind, which is not read", _kind(path))
    if not texts:
        if not pictures and ocr.ocr_available():
            # Letters drawn as lines, or nothing: an empty text would pass for the whole file.
            raise UnsupportedFileError(UNREADABLE)
        _require_ocr()
        logger.warning("OCR found no text in %s", _kind(path))
        return ""
    if unread:
        logger.warning(
            "%s: %d of its pages are pictures, not read without OCR", _kind(path), len(unread)
        )
    return whole


def _numbered(pages: Iterable[str]) -> Iterator[str]:
    """Head every page that has text with its number, so a model can cite it."""
    for number, page in enumerate(pages, 1):
        if page.strip():
            yield f"--- strona {number} ---\n{page}"


def refuse_if_it_unpacks_too_far(path: Path, *, streamed: Callable[[str], bool]) -> None:
    """Refuse an Office file whose archive declares more XML than will be expanded.

    The check reads only the archive's directory. A member cannot unpack past the size declared
    there, since Python's ZIP reader stops at that size and fails its checksum, so the declared
    sizes are a bound and not a claim.

    Args:
        path: the file.
        streamed: whether the parser reads a member piece by piece rather than whole. A part among
            the pictures that is XML is read whole whatever this says.

    Raises:
        UnsupportedFileError: with :data:`UNPACKS_TOO_LARGE`.
    """
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        total = sum(member.file_size for member in members)
        parsed_whole = sum(
            member.file_size
            for member in members
            if not streamed(member.filename)
            or ("/media/" in member.filename and _may_be_xml(archive, member))
        )
    if total > MAX_UNPACKED_BYTES or parsed_whole > MAX_PARSED_XML_BYTES:
        raise UnsupportedFileError(UNPACKS_TOO_LARGE)


def _may_be_xml(archive: zipfile.ZipFile, member: zipfile.ZipInfo) -> bool:
    """Whether a part starts as XML does, in any encoding with the letters of ASCII in it."""
    with archive.open(member) as part:
        start = part.read(64)
    return start.lstrip(b"\x00\xef\xbb\xbf\xff\xfe \t\r\n").startswith(b"<")


def refuse_strict_workbook(path: Path) -> None:
    """Refuse a workbook saved as a "Strict Open XML Spreadsheet", which openpyxl reads as empty.

    Raises:
        ValueError: for one; :func:`parsing` turns it into :data:`UNREADABLE`.
    """
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if name.startswith("xl/") and name.endswith(".xml"):
                with archive.open(name) as part:
                    if b"http://purl.oclc.org/ooxml/spreadsheetml/main" in part.read(4096):
                        raise ValueError("the workbook is not in the namespace openpyxl reads")


def _from_docx(path: Path, max_chars: int | None) -> str:
    from docx import Document

    refuse_if_it_unpacks_too_far(path, streamed=lambda name: name.startswith("word/media/"))
    check_document(path, tables=True)
    document = Document(str(path))
    for kind in _docx_text.unread(document):
        logger.warning("%s holds %s, which are not read", _kind(path), kind)
    lines = _docx_text.lines_of(document, MAX_XLSX_CELLS)
    return _join_capped(_within_reason(_row_text(line, max_chars) for line in lines), max_chars)


def _from_xlsx(path: Path, max_chars: int | None) -> str:
    from openpyxl import load_workbook

    refuse_if_it_unpacks_too_far(
        path, streamed=lambda name: name.startswith(("xl/worksheets/", "xl/media/"))
    )
    refuse_strict_workbook(path)
    with quiet():
        return _workbook_text(load_workbook(str(path), read_only=True, data_only=True), max_chars)


def _workbook_text(workbook: Any, max_chars: int | None) -> str:
    """The text of a workbook opened for reading, each cell as Excel shows it."""

    def parts() -> Iterator[str]:
        visited = 0
        for sheet in workbook.worksheets:
            yield f"## Arkusz: {sheet.title}"
            # The declared dimension pads every row to the widest column the sheet claims: a 5 KB
            # file with cells in A1 and XFD1048576 made 17 billion empty cells to walk through.
            sheet.reset_dimensions()
            labels = Labels(escapes=True)
            above: deque[str] = deque(maxlen=NEARBY)
            for number, row in enumerate(sheet.iter_rows(), 1):
                visited += len(row)
                if visited > MAX_XLSX_CELLS:
                    yield TRUNCATION_MARKER.strip()
                    return
                values = [
                    ""
                    if cell.value is None
                    else labels.text(number, column, cell.value, cell.number_format)
                    for column, cell in enumerate(row, 1)
                ]
                values = with_joined_boxes(values, above)
                above.extend([value for value in values if value.strip()][:NEARBY])
                while values and not values[-1].strip():
                    values.pop()
                if values:
                    yield _row_text(values, max_chars)

    try:
        return _join_capped(_within_reason(parts()), max_chars)
    finally:
        workbook.close()


#: The delimiters a CSV file is tried with: what spreadsheets and exports write.
_DELIMITERS = (",", ";", "\t", "|")
#: How much of a CSV file its delimiter is told from, and how many of its rows.
_SAMPLE_CHARS = 65_536
_SAMPLE_ROWS = 20


def dialect_for(raw: str) -> type[csv.Dialect]:
    """Return the dialect to read `raw` with: Excel's, with the delimiter its rows agree on.

    Each delimiter is tried on the first rows, quotes honoured, and the one that splits the most
    of them into the same number of columns, at least two, wins. The csv module's own sniffer
    read a quoted field with a semicolon inside as a line of its own, and with a carriage return
    for its delimiter; a masked copy written back with such a dialect would no longer have the
    columns the file had. A file with one column, where no delimiter splits anything, is read with
    Excel's dialect as it is: a list of values, not a document to refuse.
    """
    sample = raw[:_SAMPLE_CHARS]
    best: tuple[tuple[float, int], str] | None = None
    for delimiter in _DELIMITERS:
        reader = csv.reader(io.StringIO(sample, newline=""), delimiter=delimiter)
        try:
            rows = [row for row in itertools.islice(reader, _SAMPLE_ROWS) if row]
        except csv.Error:
            continue
        if not rows:
            continue
        width, agreeing = Counter(len(row) for row in rows).most_common(1)[0]
        score = (agreeing / len(rows), width)
        if width > 1 and (best is None or score > best[0]):
            best = (score, delimiter)
    if best is None:
        return csv.excel
    return type("Dialect", (csv.excel,), {"delimiter": best[1]})


def csv_rows(raw: str, dialect: type[csv.Dialect]) -> Iterator[list[str]]:
    """Read the rows of a CSV text, however long its fields.

    The reader's default limit, 131,072 characters a field, made one quote left open, as in
    ``1,"Pilne - zadzwonic``, swallow the rest of a longer file into a single field and refuse the
    whole file. The limit is raised to the length of the text, which bounds every field anyway.
    It is the csv module's own setting, shared by the process, so it is only ever raised.
    """
    if csv.field_size_limit() < len(raw):
        csv.field_size_limit(len(raw))
    return csv.reader(io.StringIO(raw, newline=""), dialect)


def _from_csv(path: Path, max_chars: int | None) -> str:
    raw = decode(path.read_bytes())
    labels = Labels()
    above: deque[str] = deque(maxlen=NEARBY)

    def lines() -> Iterator[str]:
        for number, row in enumerate(csv_rows(raw, dialect_for(raw)), 1):
            # A spreadsheet that saved the file took the first zero of a PESEL.
            values = [labels.text(number, at, value, None) for at, value in enumerate(row, 1)]
            values = with_joined_boxes(values, above)
            above.extend([value for value in values if value.strip()][:NEARBY])
            yield "\t".join(values)

    return _join_capped(lines(), max_chars)


def _from_json(path: Path, max_chars: int | None) -> str:
    raw = decode(path.read_bytes())
    if _json.is_json(raw):
        raw = _json.with_zeros(raw)
    try:
        return json.dumps(json.loads(raw), ensure_ascii=False, indent=2)
    except json.JSONDecodeError:
        return raw


def _from_image(path: Path, max_chars: int | None) -> str:
    _require_ocr()
    return _pdf.tidied(ocr.ocr_image(path))


def _require_ocr() -> None:
    """Refuse the file when reading it needs OCR and OCR is not installed."""
    if not ocr.ocr_available():
        raise UnsupportedFileError(OCR_UNAVAILABLE)


#: Plain text, read as it is.
TEXT_SUFFIXES = frozenset({".txt", ".md", ".log"})
#: Pictures, read by OCR.
IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"})

_EXTRACTORS: dict[str, Callable[[Path, int | None], str]] = {
    ".pdf": _from_pdf,
    ".docx": _from_docx,
    ".xlsx": _from_xlsx,
    ".xlsm": _from_xlsx,
    ".json": _from_json,
    ".csv": _from_csv,
    ".tsv": _from_csv,
    **dict.fromkeys(TEXT_SUFFIXES, _from_plain),
    **dict.fromkeys(IMAGE_SUFFIXES, _from_image),
}

#: Every file name ending :func:`extract_text` reads, lowercased.
SUPPORTED_SUFFIXES = frozenset(_EXTRACTORS)
