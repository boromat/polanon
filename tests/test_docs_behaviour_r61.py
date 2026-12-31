"""R61: what the readers of documents do with the odd files their coverage left out."""

import json
import logging

import pytest

from polanon import Anonymizer, default_guards
from polanon.docs import extract_text, mask_file
from polanon.guards.base import Guard
from polanon.types import MaskingUnavailableError
from tests.docs_files import archive_text, docx_of, pdf_lines, pdf_of

PESEL = "50810112354"


@pytest.fixture(scope="module")
def anonymizer():
    return Anonymizer(default_guards(with_ner=False))


# --- a page of two columns ---


def _page(path, *lines):
    pytest.importorskip("pypdf")
    pdf_of(path, pdf_lines(*lines))
    return extract_text(path).split("\n")[1:]


LEFT = ("Umowe w imieniu spolki podpisal Jan", "Kowalski jako prezes jej zarzadu")
RIGHT = ("Lokal oddano najemcy w stanie", "dobrym i bez zadnych uwag")


def test_a_blank_line_does_not_end_two_columns(tmp_path):
    lines = [(50, 700, LEFT[0]), (320, 700, RIGHT[0]), (50, 660, LEFT[1]), (320, 660, RIGHT[1])]
    assert _page(tmp_path / "a.pdf", *lines) == [*LEFT, *RIGHT]


def test_a_line_of_three_cells_ends_two_columns_and_is_read_across(tmp_path):
    lines = [
        *[(50, 700, LEFT[0]), (320, 700, RIGHT[0]), (50, 688, LEFT[1]), (320, 688, RIGHT[1])],
        *[(50, 676, "raz"), (200, 676, "dwa"), (320, 676, "trzy")],
    ]
    read = _page(tmp_path / "a.pdf", *lines)
    assert read[:4] == [*LEFT, *RIGHT]
    assert " ".join(read[4:]).split() == ["raz", "dwa", "trzy"]


def test_a_right_column_that_starts_elsewhere_is_another_block(tmp_path):
    lines = [
        *[(50, 700, LEFT[0]), (320, 700, RIGHT[0]), (50, 688, LEFT[1]), (320, 688, RIGHT[1])],
        *[(50, 676, "Zalacznik"), (420, 676, "strona druga")],
    ]
    read = _page(tmp_path / "a.pdf", *lines)
    assert read[:4] == [*LEFT, *RIGHT]
    assert " ".join(read[4:]).split() == ["Zalacznik", "strona", "druga"]


@pytest.mark.parametrize(
    "rows",
    [
        # The names of a form with their values, a table with numbers, and single words.
        [("Imie i nazwisko:", "Jan Kowalski syn"), ("Adres do korespondencji:", "ul. Lipowa w")],
        [("Czynsz za najem lokalu", "1200 zl za"), ("oplaty za media i", "300 zl za")],
        [("raz", "dwa trzy"), ("cztery", "piec szesc")],
        [("Nazwisko", "Kowalski Jan i"), ("oraz imie ojca", "syn Adama i")],
    ],
)
def test_the_lines_of_a_form_or_a_table_are_read_across(tmp_path, rows):
    lines = [
        (x, 700 - 12 * number, cell)
        for number, row in enumerate(rows)
        for x, cell in zip((50, 320), row, strict=True)
    ]
    read = _page(tmp_path / "a.pdf", *lines)
    assert " ".join(read).split() == " ".join(cell for row in rows for cell in row).split()


# --- the fields of a PDF form ---


def _fields(tmp_path, *notes):
    pytest.importorskip("pypdf")
    pdf_of(tmp_path / "a.pdf", pdf_lines((50, 700, "Umowa")), annotations=notes)
    return extract_text(tmp_path / "a.pdf").split("\n")[2:]


def test_a_field_takes_its_name_and_its_value_from_the_field_above_it(tmp_path):
    parent = "/Parent << /T (pesel) /FT /Tx /V (50810112354) >>"
    assert _fields(tmp_path, f"/Subtype /Widget {parent}") == [f"pesel: {PESEL}"]


def test_a_field_with_no_name_is_read_by_its_value_alone(tmp_path):
    assert _fields(tmp_path, "/Subtype /Widget /FT /Tx /V (Radom)") == ["Radom"]


def test_several_choices_of_a_list_are_read_as_the_list_shows_them(tmp_path):
    options = "/Opt [[(pl) (Polska)] [(cz) (Czechy)] (inne)]"
    field = f"/Subtype /Widget /FT /Ch /T (kraje) /V [(pl) (cz) (inne)] {options}"
    assert _fields(tmp_path, field) == ["kraje: Polska, Czechy, inne"]


def test_a_note_that_says_nothing_and_a_signature_give_no_line(tmp_path):
    notes = ("/Subtype /Text", "/Subtype /Widget /FT /Sig /T (podpis) /V (x)", "/Contents (x)")
    assert _fields(tmp_path, *notes) == []


def test_a_field_drawn_in_several_states_is_read_by_its_value(tmp_path):
    look = "/AP << /N << /Tak << /Length 0 >> >> >>"
    assert _fields(tmp_path, f"/Subtype /Widget /FT /Tx /T (zgoda) /V (tak) {look}") == [
        "zgoda: tak"
    ]


# --- the text of a DOCX ---

MARKUP = "http://schemas.openxmlformats.org/markup-compatibility/2006"


def _p(*texts):
    return "<w:p>" + "".join(f"<w:r><w:t>{text}</w:t></w:r>" for text in texts) + "</w:p>"


def _lines(tmp_path, body, parts=None):
    pytest.importorskip("docx")
    docx_of(tmp_path / "a.docx", body, parts)
    return extract_text(tmp_path / "a.docx").split("\n")


def test_a_comment_in_the_xml_and_an_empty_choice_of_drawings_say_nothing(tmp_path):
    empty = f'<mc:AlternateContent xmlns:mc="{MARKUP}"/>'
    assert _lines(tmp_path, f"<!-- uwaga -->{empty}{_p('Umowa')}") == ["Umowa"]


def test_a_page_break_is_no_line_break_and_an_empty_text_says_nothing(tmp_path):
    runs = '<w:r><w:t>Jan</w:t><w:br w:type="page"/><w:t/><w:br/><w:t>Lis</w:t></w:r>'
    assert _lines(tmp_path, f"<w:p>{runs}</w:p>") == ["Jan", "Lis"]


def test_a_row_of_empty_cells_gives_no_line(tmp_path):
    cell = "<w:tc>{}</w:tc>"
    rows = [f"<w:tr>{cell.format(_p(a))}{cell.format(_p(b))}</w:tr>" for a, b in ("ab", ("", ""))]
    assert _lines(tmp_path, f"<w:tbl>{''.join(rows)}</w:tbl>{_p('koniec')}") == ["a\tb", "koniec"]


def test_a_text_box_in_a_cell_follows_the_row(tmp_path):
    box = f"<w:p><w:r><w:t>w</w:t><w:txbxContent>{_p('ramka')}</w:txbxContent></w:r></w:p>"
    table = f"<w:tbl><w:tr><w:tc>{box}</w:tc><w:tc>{_p('obok')}</w:tc></w:tr></w:tbl>"
    assert _lines(tmp_path, table) == ["w\tobok", "ramka"]


# --- masked copies ---


def test_a_failed_write_leaves_neither_a_copy_nor_a_temporary_file(
    tmp_path, anonymizer, monkeypatch
):
    source, target = tmp_path / "a.txt", tmp_path / "b.txt"
    source.write_text(f"PESEL {PESEL}", encoding="utf-8")

    def full(*_):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("polanon.docs.mask.os.replace", full)
    with pytest.raises(OSError, match="No space left"):
        mask_file(source, target, anonymizer)
    assert [path.name for path in tmp_path.iterdir()] == ["a.txt"]


def test_a_guard_that_fails_stops_the_copy_without_quoting_the_text(tmp_path):
    pytest.importorskip("docx")

    class Broken(Guard):
        name = "zepsuty"

        def detect(self, text, enabled):
            raise RuntimeError(f"nie umiem: {text}")

    docx_of(tmp_path / "a.docx", _p(f"PESEL {PESEL}"))
    with pytest.raises(MaskingUnavailableError) as caught:
        mask_file(tmp_path / "a.docx", tmp_path / "b.docx", Anonymizer([Broken()]))
    assert PESEL not in str(caught.value)
    assert caught.value.__cause__ is None
    assert not (tmp_path / "b.docx").exists()


def test_the_number_of_a_nested_json_stays_under_the_name_above_it(tmp_path, anonymizer):
    data = {"pesel": [{"nr": PESEL}, "x"], "liczba": 7}
    (tmp_path / "a.json").write_text(json.dumps(data), encoding="utf-8")
    result = mask_file(tmp_path / "a.json", tmp_path / "b.json", anonymizer)
    copy = json.loads((tmp_path / "b.json").read_text(encoding="utf-8"))
    assert copy == {"pesel": [{"nr": "<PESEL_1>"}, "x"], "liczba": 7}
    assert result.mapping == {"<PESEL_1>": PESEL}


# --- workbooks ---


def _workbook(tmp_path, fill):
    openpyxl = pytest.importorskip("openpyxl")
    book = openpyxl.Workbook()
    fill(book)
    book.save(str(tmp_path / "a.xlsx"))
    return tmp_path / "a.xlsx"


def _masked_book(tmp_path, anonymizer, fill):
    from openpyxl import load_workbook

    mask_file(_workbook(tmp_path, fill), tmp_path / "b.xlsx", anonymizer)
    return load_workbook(str(tmp_path / "b.xlsx"))


def test_a_date_a_formula_writes_is_masked_beside_a_birth_date_and_a_wrong_one_is_kept(
    tmp_path, anonymizer
):
    pytest.importorskip("openpyxl")

    def fill(book):
        for row in (
            ["Data urodzenia", "Uwagi"],
            ["=DATE(1950,1,12)", "a"],
            ["=DATE(1950,13,12)", "b"],
        ):
            book.active.append(row)

    sheet = _masked_book(tmp_path, anonymizer, fill).active
    assert "1950" not in str(sheet["A2"].value)
    assert sheet["A3"].value == "=DATE(1950,13,12)"


def test_a_comment_loses_its_author_and_a_link_to_a_person_is_masked(tmp_path, anonymizer):
    pytest.importorskip("openpyxl")

    def fill(book):
        from openpyxl.comments import Comment

        cell = book.active["A1"]
        cell.value = "umowa"
        cell.comment = Comment(f"PESEL {PESEL}", "Jan Kowalski")
        cell.hyperlink = f"https://example.org/?pesel={PESEL}"

    cell = _masked_book(tmp_path, anonymizer, fill).active["A1"]
    assert (cell.comment.text, cell.comment.author) == ("PESEL <PESEL_1>", "None")
    assert PESEL not in cell.hyperlink.target
    assert "<" not in cell.hyperlink.target


def test_a_property_that_says_yes_or_no_is_kept_and_a_number_under_its_name_is_masked(
    tmp_path, anonymizer
):
    pytest.importorskip("openpyxl")

    def fill(book):
        from openpyxl.packaging.custom import BoolProperty, IntProperty, StringProperty

        for made in (
            BoolProperty(name="zgoda", value=True),
            IntProperty(name="sztuk", value=7),
            StringProperty(name="pesel", value=PESEL),
        ):
            book.custom_doc_props.append(made)

    book = _masked_book(tmp_path, anonymizer, fill)
    assert {item.name: item.value for item in book.custom_doc_props.props} == {
        "zgoda": True,
        "sztuk": 7,
        "pesel": "<PESEL_1>",
    }


def test_a_sheet_that_is_a_chart_alone_does_not_stop_the_copy(tmp_path, anonymizer, caplog):
    pytest.importorskip("openpyxl")

    def fill(book):
        from openpyxl.chart import BarChart, Reference

        book.active.append([f"PESEL {PESEL}"])
        book.active.append([3])
        chart = BarChart()
        chart.add_data(Reference(book.active, min_col=1, min_row=1, max_row=2))
        book.create_chartsheet("Wykres").add_chart(chart)

    with caplog.at_level(logging.WARNING):
        book = _masked_book(tmp_path, anonymizer, fill)
    assert book.sheetnames == ["Sheet", "Wykres"]
    assert book.worksheets[0]["A1"].value == "PESEL <PESEL_1>"
    assert PESEL not in archive_text(tmp_path / "b.xlsx")
    assert PESEL not in caplog.text
