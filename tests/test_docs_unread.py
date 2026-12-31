"""What a file holds and nobody read: parts of a document, pieces of a number, a row of boxes.

Each test makes its own file, with invented data only, and fails on the code of 0.5.2.
"""

import datetime
import json
import logging
import sys
import types
import zipfile

import pytest

from polanon import Anonymizer, default_guards
from polanon.docs import UnsupportedFileError, extract_text, mask_file, ocr
from polanon.docs.extract import UNPACKS_TOO_LARGE, UNREADABLE
from polanon.types import MaskingUnavailableError
from tests.docs_files import WORD, archive_text, docx_of, pdf_lines, pdf_of, workbook_of

PESEL = "50810112354"
#: Born in 2002, and the same number once a spreadsheet took its zero.
YOUNG, SHORT = "02270803624", "2270803624"
BIRTH = datetime.date(1985, 3, 12)


@pytest.fixture(scope="module")
def anonymizer():
    return Anonymizer(default_guards(with_ner=False))


@pytest.fixture
def masked(tmp_path, anonymizer):
    """Mask a file of this name and text; return what the copy says and the mapping."""

    def mask(name: str, text: str) -> tuple[str, dict[str, str]]:
        source, target = tmp_path / name, tmp_path / f"kopia-{name}"
        source.write_text(text, encoding="utf-8", newline="")
        return_value = mask_file(source, target, anonymizer).mapping
        return target.read_text(encoding="utf-8"), return_value

    return mask


def _book(path, rows, change=None):
    openpyxl = pytest.importorskip("openpyxl")
    book = openpyxl.Workbook()
    for row in rows:
        book.active.append(row)
    if change:
        change(book)
    book.save(path)
    return path


# --- A137: a PESEL without its zero ---


@pytest.mark.parametrize(
    "text",
    [
        f"PESEL,kwota\n{SHORT},1\n",
        f"numer;kwota\n{SHORT};1\n",
        f"PESEL,kwota\n{SHORT}.0,1\n",
        f'PESEL,kwota\n"{SHORT}",1\n',
    ],
    ids=["heading", "no-heading", "pandas-float", "quoted"],
)
def test_a137_a_pesel_without_its_zero_is_masked_in_a_csv(tmp_path, anonymizer, masked, text):
    copy, mapping = masked("klienci.csv", text)
    assert mapping == {"<PESEL_1>": YOUNG}
    assert copy == text.replace(f'"{SHORT}"', SHORT).replace(".0", "").replace(SHORT, "<PESEL_1>")
    assert SHORT not in anonymizer.anonymize_sync(extract_text(tmp_path / "klienci.csv")).anonymized


@pytest.mark.parametrize(
    "value",
    [
        {"pesel": int(SHORT)},
        {"pesel": SHORT},
        {"numery_pesel": [int(SHORT)]},
        {"pesel": {"numer": int(SHORT)}},
        {"id": int(SHORT)},
        [[{"a": 1}], {"pesel": int(SHORT)}],
    ],
)
def test_a137_a_pesel_without_its_zero_is_masked_in_json(tmp_path, anonymizer, masked, value):
    copy, mapping = masked("klient.json", json.dumps(value))
    assert mapping == {"<PESEL_1>": YOUNG}
    expected = json.dumps(value).replace(f'"{SHORT}"', SHORT).replace(SHORT, '"<PESEL_1>"')
    assert copy == expected
    json.loads(copy)
    assert SHORT not in anonymizer.anonymize_sync(extract_text(tmp_path / "klient.json")).anonymized


def test_a137_a_number_that_is_no_pesel_stays_as_the_file_has_it(masked):
    text = '{"utworzono": 1701234567, "zamowienie": 1234567890, "kwota": 2270803625}'
    assert masked("zamowienie.json", text) == (text, {})
    rows = "utworzono,kwota\n1701234567,10.0\n1712345678,2270803625\n"
    assert masked("zamowienie.csv", rows) == (rows, {})


@pytest.mark.parametrize("text", [SHORT, "'" + SHORT])
def test_a137_a_pesel_without_its_zero_is_masked_as_the_text_of_a_cell(tmp_path, anonymizer, text):
    source = _book(tmp_path / "a.xlsx", [["PESEL"], [text]])
    result = mask_file(source, tmp_path / "b.xlsx", anonymizer)
    assert result.mapping == {"<PESEL_1>": YOUNG}
    assert SHORT not in archive_text(tmp_path / "b.xlsx")


# --- A144: one digit in a cell ---


def _cells(text: str) -> str:
    return "".join(f"<w:tc><w:p><w:r><w:t>{c}</w:t></w:r></w:p></w:tc>" for c in text)


def _row(*cells: str) -> str:
    return f"<w:tr>{''.join(cells)}</w:tr>"


@pytest.mark.parametrize(
    ("before", "row", "value"),
    [
        ("", _cells(PESEL), PESEL),
        ("<w:p><w:r><w:t>NIP:</w:t></w:r></w:p>", _cells("5260250274"), "5260250274"),
        ("<w:p><w:r><w:t>PESEL</w:t></w:r></w:p>", _cells("50810112353"), "50810112353"),
        ("<w:p><w:r><w:t>Data urodzenia</w:t></w:r></w:p>", _cells("12031985"), "12.03.1985"),
        ("<w:p><w:r><w:t>Data urodzenia</w:t></w:r></w:p>", _cells("19850312"), "1985.03.12"),
    ],
    ids=["pesel", "nip-under-label", "pesel-with-a-typo", "birth-date", "birth-date-year-first"],
)
def test_a144_a_number_in_the_boxes_of_a_word_form_is_one_value(
    tmp_path, anonymizer, before, row, value
):
    docx = pytest.importorskip("docx")
    source, target = tmp_path / "a.docx", tmp_path / "b.docx"
    # python-docx before 1.1.1 reads no table without its grid, which Word always writes.
    grid = f"<w:tblGrid>{'<w:gridCol/>' * row.count('<w:tc>')}</w:tblGrid>"
    docx_of(source, f"{before}<w:tbl>{grid}{_row(row)}</w:tbl>")
    assert list(mask_file(source, target, anonymizer).mapping.values()) == [value]
    old, new = (docx.Document(str(path)).tables[0].rows[0].cells for path in (source, target))
    assert len(old) == len(new)  # every box stays, the first with the token
    assert [bool(cell.text) for cell in new] == [True] + [False] * (len(new) - 1)
    assert value in extract_text(source)


@pytest.mark.parametrize("as_number", [True, False])
@pytest.mark.parametrize("heading", [[], [["Numer PESEL ubezpieczonego"]], [["Lp.", "Dane"]]])
def test_a144_a_number_in_the_boxes_of_a_sheet_is_one_value(
    tmp_path, anonymizer, as_number, heading
):
    digits = [int(c) if as_number else c for c in PESEL]
    source = _book(tmp_path / "a.xlsx", [*heading, [*digits, None, "uwagi"]])
    result = mask_file(source, tmp_path / "b.xlsx", anonymizer)
    assert result.mapping == {"<PESEL_1>": PESEL}
    from openpyxl import load_workbook

    row = [cell.value for cell in list(load_workbook(tmp_path / "b.xlsx").active.rows)[-1]]
    assert row == ["<PESEL_1>", *[None] * 11, "uwagi"]
    assert PESEL in extract_text(source)


def test_a144_a_number_in_the_boxes_of_a_csv_is_one_value(masked):
    copy, mapping = masked("formularz.csv", "x,,,,,,,,,,\n" + ",".join(PESEL) + "\n")
    assert mapping == {"<PESEL_1>": PESEL}
    assert copy.splitlines()[1] == "<PESEL_1>" + "," * 10


def test_a144_a_birth_date_in_the_boxes_of_a_csv_is_one_value(masked):
    copy, mapping = masked("a.csv", "Data urodzenia,,,,,,,\n1,2,0,3,1,9,8,5\n")
    assert mapping == {"<DATA_URODZENIA_1>": "12.03.1985"}
    assert copy.splitlines()[1] == "<DATA_URODZENIA_1>,,,,,,,"


def test_a144_the_marks_of_a_pupil_are_no_phone(tmp_path, anonymizer):
    source = _book(tmp_path / "a.xlsx", [["Oceny"], [5, 0, 1, 2, 3, 4, 5, 6, 7]])
    assert mask_file(source, tmp_path / "b.xlsx", anonymizer).mapping == {}
    assert "5\t0\t1\t2\t3\t4\t5\t6\t7" in extract_text(tmp_path / "b.xlsx")


# --- A145: small files that ask for much ---


def test_a145_a_sheet_kept_among_the_pictures_is_counted(tmp_path, anonymizer):
    pytest.importorskip("openpyxl")
    source, moved = tmp_path / "a.xlsx", tmp_path / "b.xlsx"
    merged = '<mergeCells><mergeCell ref="A1:J26000"/></mergeCells>'
    workbook_of(source, '<row r="1"><c r="A1"><v>1</v></c></row>', after=merged)
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(moved, "w") as new:
        for name in old.namelist():
            data = old.read(name).replace(b"worksheets/sheet1.xml", b"media/arkusz.xml")
            new.writestr(name.replace("worksheets/sheet1.xml", "media/arkusz.xml"), data)
    with pytest.raises(UnsupportedFileError, match=UNPACKS_TOO_LARGE):
        mask_file(moved, tmp_path / "c.xlsx", anonymizer)


def test_a145_a_long_formula_many_cells_share_is_refused(tmp_path, anonymizer, monkeypatch):
    pytest.importorskip("openpyxl")
    from polanon.docs import _cells

    monkeypatch.setattr(_cells, "MAX_SHARED_FORMULA_CHARS", 10_000, raising=False)
    source, target = tmp_path / "a.xlsx", tmp_path / "b.xlsx"

    def share(formula: str) -> None:
        first = f'<c r="B1"><f t="shared" si="0" ref="B1:B99">{formula}</f><v>1</v></c>'
        rows = "".join(
            f'<row r="{n}"><c r="B{n}"><f t="shared" si="0"/><v>1</v></c></row>'
            for n in range(2, 100)
        )
        workbook_of(source, f'<row r="1">{first}</row>{rows}')

    share("A1*2")
    mask_file(source, target, anonymizer)
    share("+".join(["A1"] * 100))
    with pytest.raises(UnsupportedFileError, match=UNPACKS_TOO_LARGE):
        mask_file(source, target, anonymizer)


def test_a145_xml_among_the_pictures_counts_as_xml(tmp_path, monkeypatch):
    pytest.importorskip("docx")
    from polanon.docs import extract as extract_module

    source = tmp_path / "a.docx"
    docx_of(source, "", {"word/media/a.xml": ("", "application/xml", b"<a>" + b" " * 2_000_000)})
    monkeypatch.setattr(extract_module, "MAX_PARSED_XML_BYTES", 1_500_000)
    with pytest.raises(UnsupportedFileError, match=UNPACKS_TOO_LARGE):
        extract_text(source)


# --- A139: what an array formula fills ---


def _array_book(path, first: str, formula: str):
    pytest.importorskip("openpyxl")

    def text(name: str, value: str, inside: str = "") -> str:
        return f'<c r="{name}" t="str">{inside}<v>{value}</v></c>'

    array = f'<f t="array" ref="B1:B2">{formula}</f>'
    workbook_of(
        path,
        f'<row r="1">{text("A1", first)}{text("B1", first[-4:], array)}</row>'
        f'<row r="2">{text("A2", "Jan Nowak")}{text("B2", "owak")}{text("C2", "x", "<f>B2</f>")}'
        "</row>",
    )


def test_a139_the_cells_an_array_formula_fills_from_masked_ones_are_emptied(tmp_path, anonymizer):
    source, target = tmp_path / "a.xlsx", tmp_path / "b.xlsx"
    _array_book(source, "Anna Kowalska", "RIGHT(A1:A2,4)")
    mask_file(source, target, anonymizer)
    from openpyxl import load_workbook

    text = archive_text(target)
    assert "owak" not in text
    assert "lska" not in text
    sheet = load_workbook(target).active
    assert sheet["A2"].value == "<OSOBA_2>"
    assert (sheet["B1"].value.ref, sheet["B1"].value.text) == ("B1:B2", "=RIGHT(A1:A2,4)")
    assert load_workbook(target).calculation.fullCalcOnLoad  # so Excel fills them again


def test_a139_the_cells_an_array_formula_fills_from_clean_ones_stay(tmp_path, anonymizer):
    source, target = tmp_path / "a.xlsx", tmp_path / "b.xlsx"
    _array_book(source, "umowa", "RIGHT(D1:D2,4)")
    mask_file(source, target, anonymizer)
    from openpyxl import load_workbook

    assert load_workbook(target).active["B2"].value == "owak"


# --- A76: the parts of a DOCX that its text left out ---


def _p(text: str) -> str:
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def _part(kind: str, tag: str, text: str) -> tuple[str, str, bytes]:
    content = f"application/vnd.openxmlformats-officedocument.wordprocessingml.{kind}+xml"
    return kind, content, f'<w:{tag} xmlns:w="{WORD}">{text}</w:{tag}>'.encode()


BOX = f"<w:pict><w:txbxContent>{_p('w ramce')}</w:txbxContent></w:pict>"


@pytest.mark.parametrize(
    ("body", "text"),
    [
        (_p("a") + f"<w:tbl>{_row(_cells('xy'))}</w:tbl>" + _p("b"), "a\nx\ty\nb"),
        (
            "<w:tbl><w:tr><w:tc>"
            + _p("PESEL")
            + f"<w:tbl>{_row(_cells('xy'))}</w:tbl><w:p/></w:tc></w:tr></w:tbl>",
            "PESEL\nx\ty",
        ),
        (f"<w:sdt><w:sdtContent>{_p('kontrolka')}</w:sdtContent></w:sdt>", "kontrolka"),
        (
            "<w:p><w:r><w:t>a </w:t></w:r><w:sdt><w:sdtContent><w:r><w:t>b</w:t></w:r>"
            "</w:sdtContent></w:sdt></w:p>",
            "a b",
        ),
        (
            f"<w:tbl><w:sdt><w:sdtContent>{_row(_cells('xy'))}</w:sdtContent></w:sdt></w:tbl>",
            "x\ty",
        ),
        (
            "<w:p><w:ins><w:r><w:t>wstawiony</w:t></w:r></w:ins><w:del><w:r><w:delText>usunięty"
            "</w:delText></w:r></w:del></w:p>",
            "wstawiony",
        ),
        (f"<w:p><w:r><w:t>przed</w:t>{BOX}</w:r></w:p>", "przed\nw ramce"),
        (
            '<w:p><w:r><mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/'
            f'markup-compatibility/2006"><mc:Choice>{BOX}</mc:Choice><mc:Fallback>{BOX}'
            "</mc:Fallback></mc:AlternateContent></w:r></w:p>",
            "w ramce",
        ),
    ],
    ids=["order", "nested", "control", "inline-control", "row-control", "changes", "box", "once"],
)
def test_a76_the_text_of_a_document_has_what_word_shows_in_its_order(tmp_path, body, text):
    pytest.importorskip("docx")
    docx_of(tmp_path / "a.docx", body)
    assert extract_text(tmp_path / "a.docx") == text


def test_a76_headers_footers_and_notes_follow_the_body(tmp_path):
    pytest.importorskip("docx")
    parts = {
        "word/header1.xml": _part("header", "hdr", _p("nagłówek")),
        "word/header2.xml": _part("header", "hdr", _p("nagłówek")),
        "word/footer1.xml": _part("footer", "ftr", _p("stopka")),
        "word/footnotes.xml": _part(
            "footnotes", "footnotes", f'<w:footnote w:id="1">{_p("przypis")}</w:footnote>'
        ),
        "word/endnotes.xml": _part(
            "endnotes", "endnotes", f"<w:endnote>{_p('koniec')}</w:endnote>"
        ),
    }
    docx_of(tmp_path / "a.docx", _p("treść"), parts)
    assert extract_text(tmp_path / "a.docx").split("\n") == [
        "treść",
        "--- nagłówek ---",
        "nagłówek",
        "--- stopka ---",
        "stopka",
        "--- przypisy dolne ---",
        "przypis",
        "--- przypisy końcowe ---",
        "koniec",
    ]


def test_a76_merged_cells_stand_under_every_column_they_span(tmp_path):
    pytest.importorskip("docx")

    def cell(text: str, properties: str) -> str:
        return f"<w:tc><w:tcPr>{properties}</w:tcPr>{_p(text)}</w:tc>"

    down = '<w:vMerge w:val="restart"/>'
    rows = _row(cell("Dane", '<w:gridSpan w:val="2"/>'), cell("Uwagi", down)) + _row(
        _cells("ab"), cell("", "<w:vMerge/>")
    )
    docx_of(tmp_path / "a.docx", f"<w:tbl>{rows}</w:tbl>")
    assert extract_text(tmp_path / "a.docx") == "Dane\tDane\tUwagi\na\tb\tUwagi"


def test_a76_what_a_document_shows_and_is_not_read_is_said_in_the_log(tmp_path, caplog):
    pytest.importorskip("docx")
    kind = "application/vnd.openxmlformats-officedocument.drawingml.chart+xml"
    docx_of(tmp_path / "a.docx", _p("x"), {"word/charts/chart1.xml": ("chart", kind, b"<c/>")})
    with caplog.at_level(logging.WARNING):
        extract_text(tmp_path / "a.docx")
    assert "charts" in caplog.text


def test_a76_a_header_with_a_dtd_is_no_text(tmp_path):
    pytest.importorskip("docx")
    kind, content, data = _part("header", "hdr", _p("&x;"))
    data = f'<!DOCTYPE w [<!ENTITY x "{PESEL}">]>'.encode() + data
    docx_of(tmp_path / "a.docx", _p("x"), {"word/header1.xml": (kind, content, data)})
    with pytest.raises(UnsupportedFileError, match=UNREADABLE):
        extract_text(tmp_path / "a.docx")


# --- A77: the parts of a PDF and of a scan that were left out ---


@pytest.fixture
def tesseract(monkeypatch):
    """Stand in for tesseract; return the list of the sizes of the pictures it was given."""
    pytest.importorskip("PIL.Image")
    seen: list[tuple[int, int]] = []
    fake = types.ModuleType("pytesseract")
    fake.image_to_string = lambda image, lang: seen.append(image.size) or f"skan {len(seen)}"
    monkeypatch.setitem(sys.modules, "pytesseract", fake)
    monkeypatch.setattr(ocr, "ocr_available", lambda: True)
    return seen


def test_a77_a_page_that_is_a_picture_is_read_beside_pages_with_text(tmp_path, tesseract):
    pytest.importorskip("pypdf")
    pdf_of(tmp_path / "a.pdf", pdf_lines((50, 700, "Umowa")), scans=1)
    text = extract_text(tmp_path / "a.pdf")
    assert text.split("\n\n") == ["--- strona 1 ---\nUmowa", "--- strona 2 ---\nskan 1"]


def test_a77_a_page_that_is_a_picture_is_marked_where_there_is_no_ocr(
    tmp_path, anonymizer, monkeypatch, caplog
):
    pytest.importorskip("pypdf")
    monkeypatch.setattr(ocr, "ocr_available", lambda: False)
    pdf_of(tmp_path / "a.pdf", pdf_lines((50, 700, "Umowa")), scans=2)
    with caplog.at_level(logging.WARNING):
        mask_file(tmp_path / "a.pdf", tmp_path / "a.txt", anonymizer)
    assert (tmp_path / "a.txt").read_text(encoding="utf-8").count("nie odczytano") == 2
    assert "2 of its pages are pictures" in caplog.text


FIELDS = (
    f"/Subtype /Widget /FT /Tx /T (pesel[0]) /V ({PESEL})",
    "/Subtype /Widget /FT /Tx /TU (Miasto:) /T (x) /V (Radom)",
    "/Subtype /Widget /FT /Ch /T (kraj) /V (pl) /Opt [[(pl) (Polska)]]",
    "/Subtype /Widget /FT /Btn /T (zgoda) /V /Yes",
    "/Subtype /Text /Contents (notatka)",
    "/Subtype /FreeText /Contents (dopisek)",
    "/Subtype /Popup /Contents (okno)",
)


def test_a77_the_fields_and_the_notes_of_a_page_are_read(tmp_path, anonymizer):
    pytest.importorskip("pypdf")
    pdf_of(tmp_path / "a.pdf", pdf_lines((50, 700, "Umowa")), annotations=FIELDS)
    assert extract_text(tmp_path / "a.pdf").split("\n")[1:] == [
        "Umowa",
        f"pesel: {PESEL}",
        "Miasto: Radom",
        "kraj: Polska",
        "notatka",
        "dopisek",
    ]
    mask_file(tmp_path / "a.pdf", tmp_path / "a.txt", anonymizer)
    assert "pesel: <PESEL_1>" in (tmp_path / "a.txt").read_text(encoding="utf-8")


def test_a77_a_scan_with_a_note_on_it_is_still_a_scan(tmp_path, tesseract):
    pytest.importorskip("pypdf")
    pdf_of(tmp_path / "a.pdf", scans=1, annotations=("/Subtype /Text /Contents (notatka)",))
    assert extract_text(tmp_path / "a.pdf") == "--- strona 1 ---\nskan 1\nnotatka"


def test_a77_a_large_picture_under_a_stamp_is_read_and_a_logo_is_not(tmp_path, tesseract):
    pypdf = pytest.importorskip("pypdf")
    from PIL import Image

    for name, size in (("skan", (1000, 700)), ("logo", (60, 40))):
        Image.new("L", size, 255).save(tmp_path / f"{name}.pdf")
        pdf_of(tmp_path / "stempel.pdf", pdf_lines((50, 700, "str. 1")))
        writer = pypdf.PdfWriter(clone_from=str(tmp_path / f"{name}.pdf"))
        writer.pages[0].merge_page(pypdf.PdfReader(str(tmp_path / "stempel.pdf")).pages[0])
        writer.write(str(tmp_path / f"{name}.pdf"))
    assert extract_text(tmp_path / "logo.pdf") == "--- strona 1 ---\nstr. 1"
    assert extract_text(tmp_path / "skan.pdf") == "--- strona 1 ---\nstr. 1\nskan 1"


def test_a77_what_a_field_shows_is_read_where_its_value_is_another(tmp_path):
    pypdf = pytest.importorskip("pypdf")
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    field = "/Subtype /Widget /FT /Tx /T (pesel) /V (x)"
    pdf_of(tmp_path / "a.pdf", pdf_lines((50, 700, "Umowa")), annotations=(field,))
    writer = pypdf.PdfWriter(clone_from=str(tmp_path / "a.pdf"))
    page = writer.pages[0]
    look = DecodedStreamObject()
    look.set_data(pdf_lines((2, 5, PESEL)).encode())
    look[NameObject("/Subtype")] = NameObject("/Form")
    look[NameObject("/Resources")] = page["/Resources"]
    drawn = DictionaryObject({NameObject("/N"): writer._add_object(look)})
    page["/Annots"][0].get_object()[NameObject("/AP")] = drawn
    writer.write(str(tmp_path / "b.pdf"))
    assert extract_text(tmp_path / "b.pdf").split("\n")[1:] == ["Umowa", "pesel: x", PESEL]


def test_a77_a_form_no_page_holds_is_said_in_the_log(tmp_path, caplog):
    pytest.importorskip("pypdf")
    pdf_of(tmp_path / "a.pdf", pdf_lines((50, 700, "Prosze czekac")))
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, NameObject, TextStringObject

    writer = PdfWriter(clone_from=str(tmp_path / "a.pdf"))
    form = DictionaryObject({NameObject("/XFA"): TextStringObject("x")})
    writer._root_object[NameObject("/AcroForm")] = form
    writer.write(str(tmp_path / "b.pdf"))
    with caplog.at_level(logging.WARNING):
        extract_text(tmp_path / "b.pdf")
    assert "XFA" in caplog.text


def test_a77_a_pdf_of_drawings_alone_gives_no_empty_copy(tmp_path, anonymizer, tesseract):
    pytest.importorskip("pypdf")
    pdf_of(tmp_path / "a.pdf", "0 0 10 10 re f")
    with pytest.raises(UnsupportedFileError, match=UNREADABLE):
        mask_file(tmp_path / "a.pdf", tmp_path / "a.txt", anonymizer)
    assert not (tmp_path / "a.txt").exists()


def test_a77_every_page_of_a_tiff_is_read(tmp_path, tesseract):
    from PIL import Image

    pages = [Image.new("L", (60 + n, 40), 255) for n in range(3)]
    pages[0].save(tmp_path / "a.tif", save_all=True, append_images=pages[1:])
    assert extract_text(tmp_path / "a.tif") == "skan 1\nskan 2\nskan 3"
    assert tesseract == [(60, 40), (61, 40), (62, 40)]


# --- A81: values the layout of a page took apart ---


@pytest.mark.parametrize(
    ("page", "values"),
    [
        (pdf_lines((50, 700, "Podpisal Jan Kowal-"), (50, 688, "ski w biurze.")), ["Jan Kowalski"]),
        (
            pdf_lines((50, 700, "Podpisala Anna Kowalska-"), (50, 688, "Nowak w biurze.")),
            ["Anna Kowalska-Nowak"],
        ),
        (
            pdf_lines((50, 700, "Adres: jan.kowal-"), (50, 688, "ski@example.pl")),
            ["jan.kowalski@example.pl"],
        ),
        (
            pdf_lines(
                (50, 700, "Sprzedawca Jan"),
                (300, 700, "Kupujacy Anna"),
                (50, 688, "Kowalski"),
                (300, 688, "Nowak"),
            ),
            ["Jan Kowalski", "Anna Nowak"],
        ),
        (pdf_lines(*((50 + 9 * n, 700, c) for n, c in enumerate(PESEL))), [PESEL]),
        (pdf_lines((50, 700, "Podpisal J a n  K o w a l s k i")), ["Jan Kowalski"]),
    ],
    ids=["hyphen", "double-surname", "e-mail", "columns", "digits", "letters"],
)
def test_a81_a_value_the_layout_took_apart_is_masked_whole(tmp_path, anonymizer, page, values):
    pytest.importorskip("pypdf")
    pdf_of(tmp_path / "a.pdf", page)
    result = mask_file(tmp_path / "a.pdf", tmp_path / "a.txt", anonymizer)
    assert [" ".join(value.split()) for value in result.mapping.values()] == values


@pytest.mark.parametrize(
    "rows",
    [
        (("PESEL", PESEL), ("NIP", "5260250274")),
        (("Imie", "Nazwisko"), ("Jan Maria", "Kowalski Nowak")),
        (("Kwota umowy", "sto zlotych"), ("Termin zaplaty", "siedem dni")),
        (("Strona umowy:", "Jan Kowalski"), ("adres strony:", "ulica Lipowa")),
        (("Jan Kowalski", "Dyrektor Handlowy"), ("Anna Nowak", "Kierownik Biura")),
    ],
)
def test_a81_a_table_is_still_read_across(tmp_path, rows):
    pytest.importorskip("pypdf")
    lines = [
        (x, 700 - 12 * n, t)
        for n, row in enumerate(rows)
        for x, t in zip((50, 300), row, strict=True)
    ]
    pdf_of(tmp_path / "a.pdf", pdf_lines(*lines))
    assert extract_text(tmp_path / "a.pdf").split("\n")[1:] == [" ".join(row) for row in rows]


# --- A140, A142, A152: the rest of a workbook ---


def test_a140_a_workbook_that_loses_its_shapes_says_so(tmp_path, anonymizer, caplog):
    source = _book(tmp_path / "a.xlsx", [["x"]])
    drawing = b'<xdr:wsDr xmlns:xdr="urn:x"><xdr:sp><a/></xdr:sp></xdr:wsDr>'
    with zipfile.ZipFile(source, "a") as archive:
        archive.writestr("xl/drawings/drawing1.xml", drawing)
    with caplog.at_level(logging.WARNING):
        mask_file(source, tmp_path / "b.xlsx", anonymizer)
    assert "without its shapes and text boxes" in caplog.text


@pytest.mark.parametrize(
    ("code", "masked_code"),
    [
        ("=DATE(1985,3,12)", '="<DATA_URODZENIA_1>"'),
        ("=IF(B2=31118,1,0)", '=IF(B2="<DATA_URODZENIA_1>",1,0)'),
        ("=IF(B2>40000,1,0)", "=IF(B2>40000,1,0)"),
    ],
)
def test_a142_a_birth_date_in_the_code_of_a_formula_is_masked(
    tmp_path, anonymizer, code, masked_code
):
    source = _book(tmp_path / "a.xlsx", [["Lp.", "Data urodzenia", "x"], [1, BIRTH, code]])
    mask_file(source, tmp_path / "b.xlsx", anonymizer)
    from openpyxl import load_workbook

    assert load_workbook(tmp_path / "b.xlsx").active["C2"].value == masked_code


def test_a142_a_filter_of_birth_dates_is_left_out_and_another_stays(tmp_path, anonymizer):
    def filtered(book):
        from openpyxl.worksheet.filters import CustomFilter, CustomFilters, FilterColumn

        book.active.auto_filter.ref = "A1:B2"
        for column, value in ((0, "7"), (1, "31118")):
            only = CustomFilters(customFilter=[CustomFilter(operator="equal", val=value)])
            book.active.auto_filter.filterColumn.append(
                FilterColumn(colId=column, customFilters=only)
            )

    source = _book(tmp_path / "a.xlsx", [["Lp.", "Data urodzenia"], [7, BIRTH]], filtered)
    mask_file(source, tmp_path / "b.xlsx", anonymizer)
    from openpyxl import load_workbook

    left = load_workbook(tmp_path / "b.xlsx").active.auto_filter
    assert (left.ref, [column.colId for column in left.filterColumn]) == ("A1:B2", [0])


@pytest.mark.parametrize(
    "number_format", ["".join("\\" + c for c in PESEL), f'0" x"\\{PESEL[0]}"{PESEL[1:]}"']
)
def test_a152_a_number_format_that_spells_a_number_is_masked(tmp_path, anonymizer, number_format):
    def formatted(book):
        book.active["A1"].number_format = number_format

    source = _book(tmp_path / "a.xlsx", [[1]], formatted)
    assert PESEL in mask_file(source, tmp_path / "b.xlsx", anonymizer).mapping.values()
    from openpyxl import load_workbook

    copy = load_workbook(tmp_path / "b.xlsx").active["A1"].number_format
    assert copy.endswith('<PESEL_1>"')


def test_a152_a_number_with_a_fraction_of_zero_in_a_formula_is_masked(tmp_path, anonymizer):
    source = _book(tmp_path / "a.xlsx", [[f"=IF(B1={PESEL}.0,1,0)"]])
    mask_file(source, tmp_path / "b.xlsx", anonymizer)
    from openpyxl import load_workbook

    assert load_workbook(tmp_path / "b.xlsx").active["A1"].value == '=IF(B1="<PESEL_1>",1,0)'


def test_a152_a_cell_with_escaped_characters_is_read_as_excel_shows_it(tmp_path, anonymizer):
    pytest.importorskip("openpyxl")
    text = "_x0035_0810112354 oraz _x0007_"
    cell = f'<c r="A1" t="inlineStr"><is><t>{text}</t></is></c>'
    workbook_of(tmp_path / "a.xlsx", f'<row r="1">{cell}</row>')
    assert mask_file(tmp_path / "a.xlsx", tmp_path / "b.xlsx", anonymizer).mapping == {
        "<PESEL_1>": PESEL
    }
    assert "&lt;PESEL_1&gt; oraz _x0007_<" in archive_text(tmp_path / "b.xlsx")
    assert PESEL in extract_text(tmp_path / "a.xlsx")


# --- A141, A146, A151 and names inside the archive of a DOCX ---


def test_a141_a_long_number_where_word_keeps_a_size_is_read(tmp_path, anonymizer):
    docx = pytest.importorskip("docx")
    source, target = tmp_path / "a.docx", tmp_path / "b.docx"
    body = '<w:p><w:pPr><w:ind w:left="601234567"/></w:pPr></w:p><w:sdt><w:sdtPr>'
    docx_of(source, body + '<w:id w:val="601234568"/></w:sdtPr></w:sdt>')
    mask_file(source, target, anonymizer)
    text = archive_text(target)
    assert "601234567" not in text
    assert '<w:ind w:left="0"/>' in text  # Word opens no size that is a token
    assert "601234568" in text  # an id Word draws at random
    assert len(docx.Document(str(target)).paragraphs) == 1


@pytest.mark.parametrize(
    ("name", "encoding"),
    [("word/header9.xml", "gb18030"), ("word/media/naglowek.xml", "utf-8")],
)
def test_a146_a_dtd_is_refused_in_any_encoding_and_place(tmp_path, anonymizer, name, encoding):
    pytest.importorskip("docx")
    kind, content, _ = _part("header", "hdr", "")
    head = f'<?xml version="1.0" encoding="{encoding}"?><!DOCTYPE w [<!ENTITY x "{PESEL}">]>'
    data = f'{head}<w:hdr xmlns:w="{WORD}">{_p("&x;")}</w:hdr>'.encode(encoding)
    docx_of(tmp_path / "a.docx", _p("x"), {name: (kind, content, data)})
    with pytest.raises(MaskingUnavailableError, match="DTD"):
        mask_file(tmp_path / "a.docx", tmp_path / "b.docx", anonymizer)
    assert not (tmp_path / "b.docx").exists()


def test_a151_the_name_of_an_element_says_what_its_text_is(tmp_path, anonymizer):
    pytest.importorskip("docx")
    data = (
        '<osoba xmlns="urn:x" dataUrodzenia="1985-03-12"><nazwisko>Wichrowska</nazwisko>'
        f"<urodzona><data>1990-05-06</data></urodzona><pesel>{SHORT}</pesel>"
        "<telefon>601234567</telefon><dataUmowy>2020-01-02</dataUmowy></osoba>"
    )
    source, target = tmp_path / "a.docx", tmp_path / "b.docx"
    docx_of(source, _p("x"), {"customXml/item5.xml": ("", "application/xml", data.encode())})
    mask_file(source, target, anonymizer)
    with zipfile.ZipFile(target) as archive:
        copy = archive.read("customXml/item5.xml").decode()
    for value in ("1985-03-12", "Wichrowska", "1990-05-06", SHORT, "601234567"):
        assert value not in copy
    assert "<dataUmowy>2020-01-02</dataUmowy>" in copy
    assert "<nazwisko>&lt;OSOBA_1&gt;</nazwisko>" in copy


@pytest.mark.parametrize(
    "written",
    [
        '<pole nazwa="nazwisko">{}</pole>',
        '<pole typ="tekst" nazwa="nazwisko">\n  {}\n</pole>',
        '<pole nazwa="nazwisko"><wartosc>{}</wartosc></pole>',
        '<pole nazwa="nazwisko" wartosc="{}"/>',
        '<nazwisko name="n1">{}</nazwisko>',
    ],
)
def test_a183_an_attribute_says_what_the_text_of_its_element_is(tmp_path, anonymizer, written):
    pytest.importorskip("docx")
    data = f'<o>{written.format("Wichrowska")}<pole nazwa="uwagi">Kadry</pole></o>'
    source, target = tmp_path / "a.docx", tmp_path / "b.docx"
    docx_of(source, _p("x"), {"customXml/item5.xml": ("", "application/xml", data.encode())})
    mask_file(source, target, anonymizer)
    with zipfile.ZipFile(target) as archive:
        copy = archive.read("customXml/item5.xml").decode()
    assert "Wichrowska" not in copy
    assert '<pole nazwa="uwagi">Kadry</pole>' in copy


def test_a72_a_picture_named_after_a_person_gets_another_name(tmp_path, anonymizer):
    docx = pytest.importorskip("docx")
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 20
    parts = {
        "word/media/skan Jan Kowalski.png": ("image", "image/png", png),
        "word/media/image1.png": ("image", "image/png", png),
    }
    source, target = tmp_path / "a.docx", tmp_path / "b.docx"
    docx_of(source, _p("x"), parts)
    mask_file(source, target, anonymizer)
    assert "Kowalski" not in archive_text(target)
    with zipfile.ZipFile(target) as archive:
        pictures = [name for name in archive.namelist() if "/media/" in name]
        assert "Kowalski" not in "".join(archive.namelist())
    assert sorted(pictures) == ["word/media/image1.png", "word/media/obraz1.png"]
    names = {str(part.partname) for part in docx.Document(str(target)).part.package.iter_parts()}
    assert "/word/media/obraz1.png" in names


# --- A153: a record in every line ---


def test_a153_a_json_file_with_a_record_in_every_line_stays_one(masked):
    text = f'{{"pesel": {PESEL}, "n": 1}}\n{{"pesel": {SHORT}, "n": 2}}\n'
    copy, _ = masked("klienci.json", text)
    assert [json.loads(line) for line in copy.splitlines()] == [
        {"pesel": "<PESEL_1>", "n": 1},
        {"pesel": "<PESEL_2>", "n": 2},
    ]
