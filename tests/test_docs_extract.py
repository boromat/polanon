"""Text from the documents people actually keep: polanon.docs.extract_text and its OCR.

Plain text, CSV and JSON need nothing beyond the standard library and are tested everywhere; PDF,
DOCX and XLSX need the docs extra, so those tests are skipped where it is not installed. The
tesseract program is never needed: where a test reaches OCR, it stands in for it.
"""

import json
import sys
import types

import pytest

from polanon.docs import (
    MAX_CHARS,
    SUPPORTED_SUFFIXES,
    TRUNCATION_MARKER,
    UNSUPPORTED,
    UnsupportedFileError,
    extract_text,
    ocr,
)
from polanon.docs import extract as extract_module
from polanon.docs.extract import (
    IMAGE_TOO_LARGE,
    OCR_UNAVAILABLE,
    UNPACKS_TOO_LARGE,
    UNREADABLE,
    _join_capped,
)
from tests.docs_files import pdf_with_text, with_member


def _needs(module: str) -> None:
    pytest.importorskip(module)


def test_plain_text_is_read_as_utf8(tmp_path):
    path = tmp_path / "note.txt"
    path.write_text("Zażółć gęślą jaźń", encoding="utf-8")
    assert extract_text(path) == "Zażółć gęślą jaźń"


def test_a_path_may_be_given_as_text(tmp_path):
    path = tmp_path / "note.txt"
    path.write_text("Zażółć gęślą jaźń", encoding="utf-8")
    assert extract_text(str(path)) == "Zażółć gęślą jaźń"


def test_the_suffix_is_read_in_any_case(tmp_path):
    path = tmp_path / "NOTATKA.TXT"
    path.write_text("PESEL 50810112354", encoding="utf-8")
    assert extract_text(path) == "PESEL 50810112354"


def test_legacy_polish_encoding_is_decoded(tmp_path):
    path = tmp_path / "old.txt"
    path.write_bytes("Łódź".encode("cp1250"))
    assert extract_text(path) == "Łódź"


def test_one_cp1250_line_does_not_garble_the_utf8_names_of_the_others(tmp_path):
    """Read as cp1250 as a whole, the UTF-8 names became mojibake no guard recognises."""
    path = tmp_path / "eksport.txt"
    path.write_bytes("Łukasz Wiśniewski\n".encode() + "Kwota: 100 zł\n".encode("cp1250"))
    assert extract_text(path) == "Łukasz Wiśniewski\nKwota: 100 zł\n"


def test_csv_becomes_tab_separated_rows(tmp_path):
    path = tmp_path / "clients.csv"
    path.write_text("imie,pesel\nJan,50810112354\n", encoding="utf-8")
    assert extract_text(path) == "imie\tpesel\nJan\t50810112354"


def test_json_is_pretty_printed(tmp_path):
    path = tmp_path / "data.json"
    path.write_text(json.dumps({"nip": "5260000005"}), encoding="utf-8")
    assert '"nip": "5260000005"' in extract_text(path)


def test_broken_json_is_returned_as_it_was_written(tmp_path):
    path = tmp_path / "zepsute.json"
    path.write_text('{"nip": ', encoding="utf-8")
    assert extract_text(path) == '{"nip": '


def test_docx_paragraphs_and_tables_are_extracted(tmp_path):
    _needs("docx")
    from docx import Document

    document = Document()
    document.add_paragraph("Umowa z klientem")
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "PESEL"
    table.rows[0].cells[1].text = "50810112354"
    path = tmp_path / "umowa.docx"
    document.save(str(path))

    text = extract_text(path)
    assert "Umowa z klientem" in text
    assert "PESEL\t50810112354" in text


def test_xlsx_sheets_are_extracted(tmp_path):
    _needs("openpyxl")
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Faktury"
    sheet.append(["NIP", "kwota"])
    sheet.append(["5260000005", 1230])
    path = tmp_path / "faktury.xlsx"
    workbook.save(str(path))

    text = extract_text(path)
    assert "## Arkusz: Faktury" in text
    assert "5260000005\t1230" in text


def test_an_unsupported_kind_of_file_is_refused_with_its_reason_and_name(tmp_path):
    path = tmp_path / "archive.zip"
    path.write_bytes(b"PK\x03\x04")
    with pytest.raises(UnsupportedFileError) as caught:
        extract_text(path)
    assert caught.value.reason == UNSUPPORTED == str(caught.value)
    assert caught.value.filename == str(path)
    assert ".zip" not in SUPPORTED_SUFFIXES


def test_a_missing_file_is_an_os_error_not_a_damaged_one(tmp_path):
    with pytest.raises(FileNotFoundError):
        extract_text(tmp_path / "brak.txt")


def test_long_documents_are_truncated(tmp_path):
    path = tmp_path / "big.txt"
    path.write_text("a" * (MAX_CHARS + 500), encoding="utf-8")
    text = extract_text(path)
    assert len(text) < MAX_CHARS + 200
    assert text.endswith("truncated ...]")


def test_the_limit_is_a_parameter_and_none_keeps_everything(tmp_path):
    path = tmp_path / "big.txt"
    path.write_text("a" * 500, encoding="utf-8")
    assert extract_text(path, max_chars=100) == "a" * 100 + TRUNCATION_MARKER
    assert extract_text(path, max_chars=None) == "a" * 500


def test_a_pdf_and_an_office_file_without_the_extra_say_what_to_install(tmp_path, monkeypatch):
    monkeypatch.setattr(extract_module.importlib.util, "find_spec", lambda name: None)
    for name in ("umowa.pdf", "umowa.docx", "tabela.xlsx"):
        path = tmp_path / name
        path.write_bytes(b"whatever")
        with pytest.raises(ModuleNotFoundError, match=r"polanon\[docs\]"):
            extract_text(path)


def test_image_without_ocr_reports_it_is_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(ocr, "ocr_available", lambda: False)
    path = tmp_path / "scan.png"
    path.write_bytes(b"\x89PNG")
    with pytest.raises(UnsupportedFileError, match=OCR_UNAVAILABLE):
        extract_text(path)


def test_a_pdf_with_a_text_layer_is_read_page_by_page(tmp_path):
    _needs("pypdf")
    path = tmp_path / "umowa.pdf"
    pdf_with_text(path, "PESEL 50810112354")
    text = extract_text(path)
    assert "--- strona 1 ---" in text
    assert "50810112354" in text


def test_a_pdf_without_a_text_layer_falls_through_to_ocr(tmp_path, monkeypatch):
    _needs("pypdf")
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    path = tmp_path / "skan.pdf"
    with path.open("wb") as handle:
        writer.write(handle)

    monkeypatch.setattr(ocr, "ocr_available", lambda: False)
    with pytest.raises(UnsupportedFileError, match=OCR_UNAVAILABLE):
        extract_text(path)


def test_a_scan_is_read_when_ocr_is_installed(tmp_path, monkeypatch):
    monkeypatch.setattr(ocr, "ocr_available", lambda: True)
    monkeypatch.setattr(ocr, "ocr_image", lambda path: "PESEL 50810112354")
    path = tmp_path / "skan.png"
    path.write_bytes(b"\x89PNG")
    assert extract_text(path) == "PESEL 50810112354"


def test_a_csv_the_sniffer_cannot_read_still_comes_back_as_rows(tmp_path):
    """A single column has no delimiter to sniff; the excel dialect has to take over."""
    path = tmp_path / "jedna.csv"
    path.write_bytes(b"jeden\ndwa\ntrzy\n")
    assert extract_text(path) == "jeden\ndwa\ntrzy"


def test_a_one_column_csv_saved_by_excel_comes_back_as_rows(tmp_path):
    """CRLF is the only repeating character here, and a dialect cannot be built from it."""
    path = tmp_path / "jedna-crlf.csv"
    path.write_bytes(b"jeden\r\ndwa\r\ntrzy\r\n")
    assert extract_text(path) == "jeden\ndwa\ntrzy"


def test_a_csv_with_a_real_delimiter_keeps_its_columns_on_crlf(tmp_path):
    """The fallback must not swallow a delimiter the sniffer did find."""
    path = tmp_path / "dwie.csv"
    path.write_bytes(b"imie;nip\r\nJan;1234567890\r\n")
    assert extract_text(path) == "imie\tnip\nJan\t1234567890"


def test_bytes_in_no_known_encoding_are_decoded_with_replacements(tmp_path):
    path = tmp_path / "smieci.txt"
    path.write_bytes(b"PESEL \x81\x90 50810112354")
    text = extract_text(path)
    assert "50810112354" in text
    assert "�" in text


def test_ocr_reports_itself_unavailable_without_the_program(monkeypatch):
    import shutil

    ocr.ocr_available.cache_clear()
    monkeypatch.setattr(shutil, "which", lambda name: None)
    try:
        assert ocr.ocr_available() is False
    finally:
        ocr.ocr_available.cache_clear()


def test_ocr_refuses_to_run_when_it_is_not_installed(tmp_path, monkeypatch):
    monkeypatch.setattr(ocr, "ocr_available", lambda: False)
    with pytest.raises(RuntimeError, match=r"polanon\[ocr\]"):
        ocr.ocr_image(tmp_path / "scan.png")


def test_ocr_runs_tesseract_when_both_pieces_are_installed(tmp_path, monkeypatch):
    """The tesseract program is not installed here, so the boundary is mocked, not the logic."""
    fake_pytesseract = types.ModuleType("pytesseract")
    fake_pytesseract.image_to_string = lambda image, lang: f"tekst [{lang}]"
    fake_pil = types.ModuleType("PIL")
    fake_image_module = types.ModuleType("PIL.Image")

    class _Image:
        size = (2480, 3508)  # A4 at 300 dpi

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    fake_image_module.open = lambda path: _Image()
    fake_pil.Image = fake_image_module

    monkeypatch.setitem(sys.modules, "pytesseract", fake_pytesseract)
    monkeypatch.setitem(sys.modules, "PIL", fake_pil)
    monkeypatch.setitem(sys.modules, "PIL.Image", fake_image_module)
    monkeypatch.setattr(ocr, "ocr_available", lambda: True)

    assert ocr.ocr_image(tmp_path / "skan.png") == f"tekst [{ocr.LANGUAGES}]"


def test_ocr_is_unavailable_without_the_python_package(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def missing(name, *args, **kwargs):
        if name == "pytesseract":
            raise ImportError("no pytesseract")
        return real_import(name, *args, **kwargs)

    ocr.ocr_available.cache_clear()
    monkeypatch.setattr(builtins, "__import__", missing)
    try:
        assert ocr.ocr_available() is False
    finally:
        ocr.ocr_available.cache_clear()


def test_extraction_stops_reading_once_it_has_enough_text():
    """A large export used to be read to the end only to have most of it cut off afterwards."""

    def rows():
        yield "a" * 60
        yield "b" * 60
        raise AssertionError("read past the limit")

    assert _join_capped(rows(), 100) == "a" * 60 + "\n" + "b" * 60


def test_text_that_just_fits_is_kept_whole():
    assert _join_capped(iter(["abcd", "efgh"]), 9) == "abcd\nefgh"


def test_a_part_that_ends_exactly_at_the_limit_still_reads_one_more():
    """Stopping when the limit is reached would drop what follows without the marker."""
    assert _join_capped(iter(["abcd", "efgh", "ijkl"]), 9) == "abcd\nefgh\nijkl"


@pytest.mark.parametrize("suffix", [".xlsx", ".docx", ".csv", ".pdf"])
def test_every_long_document_format_is_cut_with_the_marker(tmp_path, suffix):
    path = tmp_path / f"duzy{suffix}"
    lines = [f"wiersz {n} PESEL 50810112354" for n in range(200)]
    if suffix == ".xlsx":
        _needs("openpyxl")
        from openpyxl import Workbook

        workbook = Workbook()
        for line in lines:
            workbook.active.append([line])
        workbook.save(str(path))
    elif suffix == ".docx":
        _needs("docx")
        from docx import Document

        document = Document()
        for line in lines:
            document.add_paragraph(line)
        document.save(str(path))
    elif suffix == ".csv":
        path.write_text("\n".join(lines), encoding="utf-8")
    else:
        _needs("pypdf")
        pdf_with_text(path, " ".join(lines))

    text = extract_text(path, max_chars=300)
    assert text.endswith(TRUNCATION_MARKER)
    assert len(text) == 300 + len(TRUNCATION_MARKER)


def _docx_with_broken_xml(path) -> None:
    """A document whose XML breaks on a tag named after a person: lxml quotes it in its error."""
    import zipfile

    from docx import Document

    template = path.with_name("szablon.docx")
    Document().save(str(template))
    with zipfile.ZipFile(template) as source, zipfile.ZipFile(path, "w") as target:
        for member in source.infolist():
            body = source.read(member)
            if member.filename == "word/document.xml":
                body = b"<w:document><Kowalski_PESEL_50810112354></w:document>"
            target.writestr(member, body)


@pytest.mark.parametrize(
    ("name", "payload"),
    [
        ("umowa.docx", b"Kowalski_PESEL_50810112354, not a zip archive"),
        ("tabela.xlsx", b"Kowalski_PESEL_50810112354 pretending to be a workbook"),
        ("skan.pdf", b"Kowalski_PESEL_50810112354, not a pdf at all"),
        ("skan.pdf", b"%PDF-1.4 Kowalski_PESEL_50810112354 and nothing a reader can use"),
        ("zepsuta.docx", None),
    ],
)
def test_a_damaged_document_is_reported_as_unreadable(tmp_path, caplog, name, payload):
    """A parser's message can quote the document, so neither it nor the parser's own log may."""
    _needs("docx")
    _needs("openpyxl")
    _needs("pypdf")
    path = tmp_path / name
    if payload is None:
        _docx_with_broken_xml(path)
    else:
        path.write_bytes(payload)
    with caplog.at_level("DEBUG"), pytest.raises(UnsupportedFileError, match=UNREADABLE) as caught:
        extract_text(path)
    assert caught.value.__cause__ is None
    assert "Kowalski" not in caplog.text
    assert "Kowal" not in caplog.text


def test_a_scanned_pdf_is_read_page_by_page_with_ocr(tmp_path, monkeypatch):
    """Pillow cannot open a PDF, so a scan has to be read from the pictures inside its pages."""
    _needs("pypdf")
    image_module = pytest.importorskip("PIL.Image")

    first = image_module.new("RGB", (120, 60), "white")
    second = image_module.new("L", (80, 40), 128)
    path = tmp_path / "skan.pdf"
    first.save(path, save_all=True, append_images=[second])

    fake_pytesseract = types.ModuleType("pytesseract")
    fake_pytesseract.image_to_string = lambda image, lang: f"obraz {image.size[0]}x{image.size[1]}"
    monkeypatch.setitem(sys.modules, "pytesseract", fake_pytesseract)
    monkeypatch.setattr(ocr, "ocr_available", lambda: True)

    text = extract_text(path)
    assert text == "--- strona 1 ---\nobraz 120x60\n\n--- strona 2 ---\nobraz 80x40"


def test_ocr_of_a_pdf_refuses_to_run_when_it_is_not_installed(tmp_path, monkeypatch):
    monkeypatch.setattr(ocr, "ocr_available", lambda: False)
    with pytest.raises(RuntimeError, match="OCR is not available"):
        next(ocr.ocr_pdf(tmp_path / "skan.pdf"))


def _docx_with_paragraphs(path, count: int) -> None:
    from docx import Document

    document = Document()
    for number in range(count):
        document.add_paragraph(f"akapit {number} PESEL 50810112354")
    document.save(str(path))


def test_a_document_that_unpacks_past_what_is_parsed_whole_is_refused_unread(tmp_path, monkeypatch):
    """python-docx holds the whole document in memory; a small file could unpack to gigabytes."""
    _needs("docx")
    from docx import Document

    path = tmp_path / "bomba.docx"
    _docx_with_paragraphs(path, 3)
    # python-docx's own template carries about 830 KB of styles, all of it parsed whole too.
    with_member(path, "word/footer9.xml", 2_000_000)
    monkeypatch.setattr(extract_module, "MAX_PARSED_XML_BYTES", 1_500_000)
    opened: list[str] = []
    monkeypatch.setattr("docx.Document", lambda *args: opened.append("parsed") or Document(*args))

    with pytest.raises(UnsupportedFileError, match=UNPACKS_TOO_LARGE):
        extract_text(path)
    assert opened == []


def test_pictures_in_a_document_do_not_count_as_xml_parsed_whole(tmp_path, monkeypatch):
    _needs("docx")
    path = tmp_path / "zdjecia.docx"
    _docx_with_paragraphs(path, 3)
    with_member(path, "word/media/image1.png", 2_000_000)
    monkeypatch.setattr(extract_module, "MAX_PARSED_XML_BYTES", 1_500_000)

    assert "akapit 2" in extract_text(path)


def test_a_workbook_with_an_oversized_table_of_shared_strings_is_refused(tmp_path, monkeypatch):
    """openpyxl loads every shared string before the first row, whatever read_only says."""
    _needs("openpyxl")
    from openpyxl import Workbook

    path = tmp_path / "bomba.xlsx"
    workbook = Workbook()
    workbook.active.append(["NIP", "5260000005"])
    workbook.save(str(path))
    with_member(path, "xl/sharedStrings2.xml", 50_000)
    monkeypatch.setattr(extract_module, "MAX_PARSED_XML_BYTES", 40_000)

    with pytest.raises(UnsupportedFileError, match=UNPACKS_TOO_LARGE):
        extract_text(path)


def test_a_long_worksheet_is_streamed_rather_than_refused(tmp_path, monkeypatch):
    """A real 10 MB export unpacks to about 105 MB of worksheet, which openpyxl reads row by row."""
    _needs("openpyxl")
    from openpyxl import Workbook

    path = tmp_path / "eksport.xlsx"
    workbook = Workbook()
    for number in range(2000):
        workbook.active.append([f"klient {number}", "5260000005"])
    workbook.save(str(path))
    monkeypatch.setattr(extract_module, "MAX_PARSED_XML_BYTES", 20_000)

    assert "klient 1999" in extract_text(path, max_chars=None)


def test_an_archive_that_unpacks_past_the_overall_limit_is_refused(tmp_path, monkeypatch):
    """Streamed parts cost time instead of memory, so they have a ceiling as well."""
    _needs("openpyxl")
    from openpyxl import Workbook

    path = tmp_path / "puste-wiersze.xlsx"
    Workbook().save(str(path))
    with_member(path, "xl/worksheets/sheet2.xml", 80_000)
    monkeypatch.setattr(extract_module, "MAX_UNPACKED_BYTES", 60_000)

    with pytest.raises(UnsupportedFileError, match=UNPACKS_TOO_LARGE):
        extract_text(path)


def test_rows_that_end_exactly_at_the_limit_are_marked_as_cut(tmp_path):
    path = tmp_path / "tabela.csv"
    path.write_text("abcd\nefgh\nPESEL 50810112354\n", encoding="utf-8")
    assert extract_text(path, max_chars=9) == "abcd\nefgh\nPESEL 50810112354"[:9] + (
        TRUNCATION_MARKER
    )


ROWS = 2000


def test_a_csv_is_read_only_as_far_as_the_limit(tmp_path, monkeypatch):
    path = tmp_path / "duzy.csv"
    path.write_text("\n".join(f"wiersz {n};PESEL 50810112354" for n in range(ROWS)), "utf-8")
    seen = []
    real_rows = extract_module.csv_rows

    def counting_rows(*args, **kwargs):
        for row in real_rows(*args, **kwargs):
            seen.append(row)
            yield row

    monkeypatch.setattr(extract_module, "csv_rows", counting_rows)
    extract_text(path, max_chars=300)
    assert 0 < len(seen) < 50, f"read {len(seen)} of {ROWS} rows"


def test_a_quoted_field_with_the_delimiter_inside_keeps_its_columns(tmp_path):
    """The csv module's sniffer took the carriage return after such a field for the delimiter."""
    path = tmp_path / "lista.csv"
    path.write_bytes(b'imie;uwagi\r\nJan;"Dzwoni\xe6: rano; pilne"\r\nAnna;\r\n')
    assert extract_text(path) == "imie\tuwagi\nJan\tDzwonić: rano; pilne\nAnna\t"


def test_a_comma_inside_numbers_does_not_take_the_place_of_the_semicolon(tmp_path):
    path = tmp_path / "kwoty.csv"
    path.write_text("imie;kwota\nJan;1,5\nAnna;2,25\n", encoding="utf-8")
    assert extract_text(path) == "imie\tkwota\nJan\t1,5\nAnna\t2,25"


def test_a_workbook_is_read_only_as_far_as_the_limit(tmp_path, monkeypatch):
    _needs("openpyxl")
    from openpyxl import Workbook
    from openpyxl.worksheet._read_only import ReadOnlyWorksheet

    path = tmp_path / "duzy.xlsx"
    workbook = Workbook()
    for n in range(ROWS):
        workbook.active.append([f"wiersz {n}", "PESEL 50810112354"])
    workbook.save(str(path))
    seen = []
    real_iter_rows = ReadOnlyWorksheet.iter_rows

    def counting_iter_rows(self, *args, **kwargs):
        for row in real_iter_rows(self, *args, **kwargs):
            seen.append(row)
            yield row

    monkeypatch.setattr(ReadOnlyWorksheet, "iter_rows", counting_iter_rows)
    extract_text(path, max_chars=300)
    assert len(seen) < 50, f"read {len(seen)} of {ROWS} rows"


def test_a_document_is_read_only_as_far_as_the_limit(tmp_path, monkeypatch):
    _needs("docx")
    from polanon.docs import _docx_text

    path = tmp_path / "duzy.docx"
    _docx_with_paragraphs(path, ROWS)
    seen = []
    real = _docx_text._pieces

    def counting(element, inside):
        if element.tag.endswith("}p"):
            seen.append(1)
        return real(element, inside)

    monkeypatch.setattr(_docx_text, "_pieces", counting)
    extract_text(path, max_chars=300)
    assert seen
    assert len(seen) < 100, f"read {len(seen)} paragraph texts for {ROWS} paragraphs"


def test_a_pdf_is_read_only_as_far_as_the_limit(tmp_path, monkeypatch):
    _needs("pypdf")
    from pypdf import PageObject, PdfWriter

    path = tmp_path / "duzy.pdf"
    writer = PdfWriter()
    for _ in range(60):
        writer.add_blank_page(width=200, height=200)
    with path.open("wb") as handle:
        writer.write(handle)
    seen = []

    def counting_extract(self, *args, **kwargs):
        seen.append(1)
        return "strona PESEL 50810112354 " * 4

    monkeypatch.setattr(PageObject, "extract_text", counting_extract)
    extract_text(path, max_chars=300)
    assert len(seen) < 10, f"extracted {len(seen)} of 60 pages"


def test_a_scan_is_recognised_only_as_far_as_the_limit(tmp_path, monkeypatch):
    """Tesseract takes a second or two a page, so the pages past the limit must not be read."""
    _needs("pypdf")
    from pypdf import PageObject

    image_module = pytest.importorskip("PIL.Image")
    pages = [image_module.new("RGB", (40, 20), "white") for _ in range(30)]
    path = tmp_path / "skan.pdf"
    pages[0].save(path, save_all=True, append_images=pages[1:])
    recognised = []
    fake_pytesseract = types.ModuleType("pytesseract")

    def image_to_string(image, lang):
        recognised.append(1)
        return "rozpoznany tekst PESEL 50810112354 " * 4

    fake_pytesseract.image_to_string = image_to_string
    monkeypatch.setitem(sys.modules, "pytesseract", fake_pytesseract)
    monkeypatch.setattr(ocr, "ocr_available", lambda: True)
    monkeypatch.setattr(PageObject, "extract_text", lambda self, *args, **kwargs: "")
    extract_text(path, max_chars=300)
    assert len(recognised) < 10, f"recognised {len(recognised)} of 30 pages"


UNICODE_TEXT = "Pracownica Zażółć Gęślą, PESEL 55831212340, mail z.gesla@example.com"


@pytest.mark.parametrize(
    "raw",
    [
        UNICODE_TEXT.encode("utf-16"),  # with a mark, as PowerShell 5.1 and Notepad write it
        UNICODE_TEXT.encode("utf-16-le"),
        UNICODE_TEXT.encode("utf-16-be"),
        UNICODE_TEXT.encode("utf-8-sig"),
        UNICODE_TEXT.encode("utf-32"),
    ],
    ids=["utf-16", "utf-16-le-no-mark", "utf-16-be-no-mark", "utf-8-mark", "utf-32"],
)
@pytest.mark.parametrize("suffix", [".txt", ".csv", ".json"])
def test_unicode_files_are_read_as_the_text_they_hold(tmp_path, raw, suffix):
    """Read as cp1250, UTF-16 had a NUL between every letter, and the PESEL went out unmasked."""
    path = tmp_path / f"eksport{suffix}"
    path.write_bytes(raw)
    text = extract_text(path)
    assert "\x00" not in text
    assert "55831212340" in text
    assert "Zażółć Gęślą" in text


def test_text_that_still_holds_a_nul_is_refused(tmp_path):
    path = tmp_path / "binarny.txt"
    path.write_bytes(b"PESEL 55831212340\x00\x01\x02 to nie jest tekst")
    with pytest.raises(UnsupportedFileError, match="unreadable"):
        extract_text(path)


def test_a_workbook_that_claims_the_whole_sheet_is_read_in_moments(tmp_path):
    """Cells in A1 and XFD1048576 made openpyxl pad 17 billion empty cells: 14 minutes of CPU."""
    _needs("openpyxl")
    import time

    from openpyxl import Workbook

    workbook = Workbook()
    workbook.active["A1"] = "PESEL 55831212340"
    workbook.active["XFD1048576"] = "koniec"
    path = tmp_path / "bomba.xlsx"
    workbook.save(path)

    started = time.monotonic()
    text = extract_text(path)

    assert time.monotonic() - started < 30
    assert "PESEL 55831212340" in text
    assert "koniec" in text


def test_a_workbook_past_the_cell_budget_is_cut_with_the_marker(tmp_path, monkeypatch):
    _needs("openpyxl")
    from openpyxl import Workbook

    monkeypatch.setattr(extract_module, "MAX_XLSX_CELLS", 50)
    workbook = Workbook()
    for row in range(1, 101):
        workbook.active.append([f"wiersz {row}", "x"])
    path = tmp_path / "duzy.xlsx"
    workbook.save(path)

    text = extract_text(path)

    assert "wiersz 1\tx" in text
    assert "wiersz 100" not in text
    assert text.endswith(TRUNCATION_MARKER.strip())


def test_ocr_without_its_polish_data_reports_itself_unavailable(monkeypatch):
    """Every call failed for want of the language pack, and a scan read as a damaged file."""
    import shutil

    fake = types.ModuleType("pytesseract")
    fake.get_languages = lambda config="": ["eng", "osd"]
    monkeypatch.setitem(sys.modules, "pytesseract", fake)
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/tesseract")
    ocr.ocr_available.cache_clear()
    try:
        assert ocr.ocr_available() is False
        fake.get_languages = lambda config="": ["eng", "pol", "osd"]
        ocr.ocr_available.cache_clear()
        assert ocr.ocr_available() is True

        def broken(config=""):
            raise RuntimeError("tesseract crashed")

        fake.get_languages = broken
        ocr.ocr_available.cache_clear()
        assert ocr.ocr_available() is False
    finally:
        ocr.ocr_available.cache_clear()


def test_a_picture_with_too_many_pixels_is_refused_before_ocr(tmp_path, monkeypatch):
    image_module = pytest.importorskip("PIL.Image")

    def must_not_read(image, lang):
        raise AssertionError("a picture past the limit reached tesseract")

    fake_pytesseract = types.ModuleType("pytesseract")
    fake_pytesseract.image_to_string = must_not_read
    monkeypatch.setitem(sys.modules, "pytesseract", fake_pytesseract)
    monkeypatch.setattr(ocr, "ocr_available", lambda: True)
    monkeypatch.setattr(ocr, "MAX_OCR_PIXELS", 100 * 100)
    path = tmp_path / "plakat.png"
    image_module.new("L", (200, 200), color=255).save(path)

    with pytest.raises(UnsupportedFileError, match=IMAGE_TOO_LARGE):
        extract_text(path)


def test_a_csv_with_a_quote_left_open_is_still_read(tmp_path):
    """The quote swallowed the rest of the file into one field, past the reader's default limit."""
    rows = "\n".join(f"{i},wiersz numer {i},zwykly tekst" for i in range(4000))
    path = tmp_path / "eksport.csv"
    path.write_text(f'0,"Pilne - zadzwonic do klienta,x\n{rows}\nPESEL 55831212340\n', "utf-8")
    assert path.stat().st_size > 131_072

    text = extract_text(path)

    assert "55831212340" in text


@pytest.mark.skipif(
    not ocr.ocr_available(), reason="tesseract with its Polish data is not installed"
)
def test_a_real_scan_is_read_by_tesseract(tmp_path):
    """Runs only where tesseract and its Polish data are installed; nothing stands in for it."""
    from PIL import Image, ImageDraw

    # Drawn small and enlarged: Pillow takes the size of its own font only from 10.1 on.
    image = Image.new("L", (160, 24), 255)
    ImageDraw.Draw(image).text((10, 6), "PESEL 50810112354", fill=0)
    path = tmp_path / "skan.png"
    image.resize((800, 120), Image.Resampling.BICUBIC).save(path)

    assert "50810112354" in extract_text(path).replace(" ", "")
