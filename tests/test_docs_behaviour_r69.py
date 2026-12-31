"""R69: what a file with an unusual part gives, where no test read the text or saw it refused."""

import sys
import types
import zipfile

import pytest

from polanon import Anonymizer, default_guards
from polanon.docs import extract as extract_module
from polanon.docs import extract_text, mask_file, ocr
from polanon.docs._cells import Labels, boxes_in
from polanon.docs._formulas import Renamed, names_in
from polanon.docs._ooxml import _label_of, _under
from polanon.docs._pdf import _in_columns
from polanon.docs._places import Places
from polanon.docs._segments import Run, Segment, mask_segments, single
from polanon.docs.extract import TooMuchError
from polanon.guards.base import Guard
from polanon.types import MaskingUnavailableError, Span
from tests.docs_files import archive_text, docx_of, pdf_lines, pdf_of, workbook_of

PESEL = "50810112354"


@pytest.fixture(scope="module")
def anonymizer():
    return Anonymizer(default_guards(with_ner=False))


# --- a scan and a PDF ---


def test_each_page_of_a_scanned_pdf_is_recognised_when_it_is_asked_for(tmp_path, monkeypatch):
    pytest.importorskip("pypdf")
    pytest.importorskip("PIL")
    read = []
    fake = types.ModuleType("pytesseract")
    fake.image_to_string = lambda image, lang: read.append(image.size) or f"strona {len(read)}"
    monkeypatch.setitem(sys.modules, "pytesseract", fake)
    monkeypatch.setattr(ocr, "ocr_available", lambda: True)
    pdf_of(tmp_path / "skan.pdf", scans=3)
    pages = ocr.ocr_pdf(tmp_path / "skan.pdf")
    assert next(pages) == "strona 1"
    assert len(read) == 1
    assert list(pages) == ["strona 2", "strona 3"]


def test_a_long_answer_a_form_keeps_in_a_stream_is_read(tmp_path):
    """A field's long text is an object of its own, which `pdf_of` can only name by its number."""
    pytest.importorskip("pypdf")
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import DecodedStreamObject, NameObject

    path = tmp_path / "a.pdf"
    field = "/Subtype /Widget /FT /Tx /T (pesel) /V (x)"
    pdf_of(path, pdf_lines((50, 700, "Umowa")), annotations=(field,))
    writer = PdfWriter(clone_from=PdfReader(str(path)))
    answer = DecodedStreamObject()
    answer.set_data(PESEL.encode())
    note = writer.pages[0]["/Annots"][0].get_object()
    note[NameObject("/V")] = writer._add_object(answer)
    writer.write(str(path))
    assert extract_text(path).split("\n")[2:] == [f"pesel: {PESEL}"]


def test_a_page_pypdf_cannot_lay_out_is_read_in_the_order_of_its_file():
    class Page:
        def extract_text(self, extraction_mode):
            raise KeyError(extraction_mode)

    assert _in_columns(Page(), "Jan\nKowalski") == "Jan\nKowalski"


# --- segments: what refuses rather than writes half a file ---


class _Finds(Guard):
    """Reports the one word it is given as a person."""

    name = "finds"

    def __init__(self, word):
        self.word = word

    def detect(self, text, enabled):
        at = text.find(self.word)
        return [] if at < 0 else [Span(at, at + len(self.word), "PERSON", 0.99, self.name)]


def test_a_value_in_a_run_that_cannot_be_written_stops_the_file():
    written = []
    segments = [single("Umowa", written.append), Segment([Run("Żółwikowski")])]
    with pytest.raises(MaskingUnavailableError, match="cannot be written") as refused:
        mask_segments(Anonymizer([_Finds("Żółwikowski")]), segments, None)
    assert "Żółwikowski" not in str(refused.value)


def test_a_value_partly_in_a_run_that_cannot_be_written_is_masked_in_the_one_that_can():
    """The line break Word draws between two runs is no text of the file, and nothing is lost."""
    written = []
    segment = Segment([Run("Jan", written.append), Run("\n"), Run("Żółwik", written.append)])
    result = mask_segments(Anonymizer([_Finds("Jan\nŻółwik")]), [segment], None)
    assert result.anonymized == "<OSOBA_1>"
    assert written == ["<OSOBA_1>", ""]


def test_no_segments_give_no_text(anonymizer):
    result = mask_segments(anonymizer, [], {"<OSOBA_1>": "Jan Kowalski"})
    assert (result.anonymized, result.mapping) == ("", {"<OSOBA_1>": "Jan Kowalski"})


# --- a workbook's objects ---


def _openpyxl_s(name, **members):
    """An object of a class that says it is openpyxl's, as the walk asks."""
    return type(name, (), {"__module__": "openpyxl.invented", **members})()


def test_a_text_kept_in_a_slot_is_found_and_written_back():
    pytest.importorskip("openpyxl")
    node = _openpyxl_s("Invented", __slots__=("empty", "note"))
    node.note = "Jan Kowalski"
    places = Places(lambda code, write: iter(()))
    places.walk(node)
    [segment] = places.segments
    assert segment.text == "Jan Kowalski"
    segment.runs[0].write("<OSOBA_1>")
    assert node.note == "<OSOBA_1>"


def test_a_text_in_a_tuple_stops_the_copy_since_it_cannot_be_written():
    node = _openpyxl_s("Invented")
    node.names = ("Jan Kowalski", 3)
    with pytest.raises(MaskingUnavailableError, match="cannot be written") as refused:
        Places(lambda code, write: iter(())).walk(node)
    assert "Kowalski" not in str(refused.value)


def test_a_place_that_takes_no_token_stops_the_copy():
    pytest.importorskip("openpyxl")

    def only_short(self, value):
        raise ValueError(value)

    node = _openpyxl_s("Invented", __setattr__=only_short)
    node.__dict__["note"] = "Jan Kowalski"
    places = Places(lambda code, write: iter(()))
    places.walk(node)
    with pytest.raises(MaskingUnavailableError, match="cannot hold a token") as refused:
        places.segments[0].runs[0].write("<OSOBA_1>")
    assert "OSOBA" not in str(refused.value)


# --- a workbook, from file to copy ---


def _copy(tmp_path, anonymizer, fill):
    openpyxl = pytest.importorskip("openpyxl")
    book = openpyxl.Workbook()
    fill(book)
    book.save(str(tmp_path / "a.xlsx"))
    mask_file(tmp_path / "a.xlsx", tmp_path / "b.xlsx", anonymizer)
    return openpyxl.load_workbook(str(tmp_path / "b.xlsx"))


@pytest.mark.parametrize(("extra", "kept"), [(0, True), (1, False)])
def test_a_hint_the_tokens_made_too_long_for_excel_is_left_out(tmp_path, anonymizer, extra, kept):
    """Excel reads 255 characters; one more, and it calls the whole file damaged."""
    pytest.importorskip("openpyxl")
    from openpyxl.worksheet.datavalidation import DataValidation

    hint = "Zna to Jan Kot. "
    masked = "Zna to <OSOBA_1>. "
    filling = "a" * (255 - len(masked) + extra)

    def fill(book):
        rule = DataValidation(type="list", formula1='"tak,nie"', prompt=hint + filling)
        rule.add("A1")
        book.active["A1"] = "tak"
        book.active.add_data_validation(rule)

    [rule] = _copy(tmp_path, anonymizer, fill).active.data_validations.dataValidation
    assert rule.prompt == (masked + filling if kept else None)
    assert rule.formula1 == '"tak,nie"'


@pytest.mark.parametrize(
    ("result", "shown"),
    [
        ("18610", "1950-12-13"),
        ("18610.5", "1950-12-13 12:00:00"),
        # No date has this number, so it is read as it is; and what is no number at all is too.
        (PESEL, PESEL),
        ("brak", "brak"),
    ],
)
def test_the_result_of_a_formula_in_a_cell_of_dates_is_read_as_the_cell_shows_it(
    tmp_path, result, shown
):
    pytest.importorskip("openpyxl")
    from openpyxl import load_workbook

    from polanon.docs._formulas import Result
    from polanon.docs._xlsx import _result_text

    workbook_of(tmp_path / "a.xlsx", '<row r="1"><c r="A1"><f>B1</f></c></row>')
    cell = load_workbook(str(tmp_path / "a.xlsx")).active["A1"]
    cell.number_format = "yyyy-mm-dd"
    assert _result_text(cell, Result("n", result), Labels(escapes=True)) == shown


def test_only_a_workbook_s_own_part_says_it_is_strict(tmp_path):
    path = tmp_path / "a.zip"
    strict = b'<a xmlns="http://purl.oclc.org/ooxml/spreadsheetml/main"/>'
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("customXml/item1.xml", strict)
        archive.writestr("xl/media/obraz.png", strict)
    extract_module.refuse_strict_workbook(path)
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr("xl/workbook.xml", strict)
    with pytest.raises(ValueError, match="namespace"):
        extract_module.refuse_strict_workbook(path)


@pytest.mark.parametrize(("letters", "kept"), [(255, True), (256, False)])
def test_a_list_of_choices_too_long_for_excel_is_left_out_with_its_rule(
    tmp_path, anonymizer, letters, kept
):
    pytest.importorskip("openpyxl")
    from openpyxl.worksheet.datavalidation import DataValidation

    def fill(book):
        choices = "Jan Kot," + "a" * (letters - len("<OSOBA_1>,"))
        rule = DataValidation(type="list", formula1=f'"{choices}"')
        rule.add("A1")
        book.active["A1"] = "tak"
        book.active.add_data_validation(rule)

    rules = _copy(tmp_path, anonymizer, fill).active.data_validations.dataValidation
    assert [len(rule.formula1) for rule in rules] == ([letters + 2] if kept else [])
    assert all("Kot" not in rule.formula1 for rule in rules)


@pytest.mark.parametrize(
    ("digits", "near", "breaks"),
    [
        ("12031985", "Data urodzenia:", [{2, 4}]),
        ("19850312", "Data urodzenia:", [{4, 6}]),
        # A number in boxes beside a birth date's is no date, and gets no dots inside it.
        (PESEL, "Data urodzenia:", [set()]),
        ("12031985", "Sztuk:", []),
    ],
)
def test_eight_digits_in_boxes_are_a_date_only_under_the_name_of_one(digits, near, breaks):
    assert [set(box.breaks) for box in boxes_in(list(digits), [near])] == breaks


# --- the names in a formula ---


@pytest.mark.parametrize(
    ("code", "named", "renamed"),
    [
        ("[1]Kot!A1", "[1]Kot", "'[1]<OSOBA_1>'!A1"),
        ("'[1]Kot'!A1", "[1]Kot", "'[1]<OSOBA_1>'!A1"),
        ("[1]Kot:Lis!B2", "[1]Kot:Lis", "'[1]<OSOBA_1>:Lis'!B2"),
        ("Kot!A1", "Kot", "'<OSOBA_1>'!A1"),
        ("Kot:Lis!A1", "Kot:Lis", "'<OSOBA_1>:Lis'!A1"),
        ("Lis!A1", "Lis", "Lis!A1"),
        ("[1]Lis!A1", "[1]Lis", "[1]Lis!A1"),
    ],
)
def test_a_renamed_sheet_is_quoted_whole_with_the_workbook_and_the_range_it_is_in(
    code, named, renamed
):
    assert list(names_in(code)) == [("sheet", named)]
    assert Renamed({"kot": "<OSOBA_1>"}, {}, {}).in_code(code) == renamed


# --- a value under a name in the XML of a part ---


@pytest.mark.parametrize(
    ("name", "value", "read"),
    [
        ("regon", "12345678", "REGON: 012345678"),
        ("regon", "123456", "REGON: 123456"),
        ("krs", "12345", "KRS: 0000012345"),
        ("krs", "1234", "KRS: 1234"),
    ],
)
def test_a_number_gets_its_lost_zeros_back_only_when_enough_of_it_is_left(name, value, read):
    written = []
    segment = _under(_label_of(name), f" {value}\n", written.append)
    assert segment.text == read
    segment.runs[1].write("<TOKEN>")
    assert written == [" <TOKEN>\n"]


# --- text files ---


@pytest.mark.parametrize("end", ["", "\n", "\r\n"])
def test_the_copy_of_a_table_ends_as_its_file_does(tmp_path, anonymizer, end):
    line = "\r\n" if end == "\r\n" else "\n"
    (tmp_path / "a.csv").write_bytes(f"pesel;uwagi{line}{PESEL};a{end}".encode())
    mask_file(tmp_path / "a.csv", tmp_path / "b.csv", anonymizer)
    assert (tmp_path / "b.csv").read_bytes() == f"pesel;uwagi{line}<PESEL_1>;a{end}".encode()


def test_a_row_longer_than_a_text_may_be_is_refused_and_cut_only_when_asked(monkeypatch):
    monkeypatch.setattr(extract_module, "MAX_TEXT_CHARS", 10)
    assert extract_module._row_text(["abcd", "efgh"], None) == "abcd\tefgh"
    with pytest.raises(TooMuchError):
        extract_module._row_text(["abcd", "efghi"], None)
    assert extract_module._row_text(["abcd", "efghi"], 6).startswith("abcd\te")


# --- a DOCX ---


def _body(tmp_path, anonymizer, body):
    pytest.importorskip("docx")
    docx_of(tmp_path / "a.docx", body)
    mask_file(tmp_path / "a.docx", tmp_path / "b.docx", anonymizer)
    return archive_text(tmp_path / "b.docx").split("<w:body>")[1].split("</w:body>")[0]


def _p(inside):
    return f"<w:p>{inside}</w:p>"


def _r(inside):
    return f"<w:r>{inside}</w:r>"


def test_the_hyphen_word_does_not_break_a_line_at_is_a_hyphen(tmp_path):
    pytest.importorskip("docx")
    docx_of(tmp_path / "a.docx", _p(_r("<w:t>26</w:t><w:noBreakHyphen/><w:t>600</w:t>")))
    assert extract_text(tmp_path / "a.docx") == "26-600"


def test_the_login_of_who_may_change_a_passage_is_taken_out(tmp_path, anonymizer):
    allowed = (
        '<w:permStart w:id="1" w:ed="FIRMA\\jan.testowy"/><w:permStart w:id="2" w:edGrp="all"/>'
    )
    masked = _body(tmp_path, anonymizer, _p(allowed + _r("<w:t>Umowa</w:t>")))
    assert "testowy" not in masked
    assert '<w:permStart w:id="1"/>' in masked
    assert 'w:edGrp="all"' in masked


def test_a_link_s_hint_in_a_text_box_is_masked_once(tmp_path, anonymizer):
    link = f'<w:hyperlink w:tooltip="PESEL {PESEL}">{_r("<w:t>tu</w:t>")}</w:hyperlink>'
    masked = _body(tmp_path, anonymizer, _p(_r(f"<w:txbxContent>{_p(link)}</w:txbxContent>")))
    assert 'w:tooltip="PESEL &lt;PESEL_1&gt;"' in masked


def test_the_code_of_a_field_after_the_last_cell_is_masked_with_its_row(tmp_path, anonymizer):
    code = '<w:instrText>HYPERLINK "mailto:jan.testowy@example.com"</w:instrText>'
    cells = f"<w:tc>{_p(_r('<w:t>PESEL</w:t>'))}</w:tc>"
    cells += f"<w:tc>{_p(_r(f'<w:t>{PESEL}</w:t>') + _r(code))}</w:tc>"
    table = f"<w:tbl><w:tr>{cells}</w:tr></w:tbl>"
    masked = _body(tmp_path, anonymizer, table + _p(_r("<w:t>Koniec</w:t>")))
    assert "&lt;PESEL_1&gt;" in masked
    assert "mailto:&lt;EMAIL_1&gt;" in masked
    assert PESEL not in masked
    assert "testowy" not in masked
