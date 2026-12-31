"""A108: conditions of polanon.docs that could be turned round without a test noticing.

Each was found by breaking one condition at a time (benchmarks/mutanty_audytu.py), and each broken
one lost text, left a value in the clear or renamed what it should not. The people are invented.
"""

import zipfile

import pytest

from polanon import Anonymizer, default_guards
from polanon.docs import _cells, _formulas, _json, extract_text, mask_file
from polanon.docs.extract import _utf16_without_mark
from tests.docs_files import docx_of, workbook_of

PESEL = "50810112354"


@pytest.fixture(scope="module")
def anonymizer():
    return Anonymizer(default_guards(with_ner=False))


def _run(text, kind="t"):
    return f'<w:r><w:{kind} xml:space="preserve">{text}</w:{kind}></w:r>'


def _copy(tmp_path, anonymizer, body):
    pytest.importorskip("docx")
    docx_of(tmp_path / "a.docx", body)
    result = mask_file(tmp_path / "a.docx", tmp_path / "b.docx", anonymizer)
    return extract_text(tmp_path / "b.docx"), result


def test_text_deleted_in_the_middle_of_a_value_does_not_split_it(tmp_path, anonymizer):
    deleted = f'<w:del w:id="1" w:author="x">{_run("999", "delText")}{_run("9")}</w:del>'
    body = f"<w:p>{_run('PESEL 508101')}{deleted}{_run('12354 w aktach')}</w:p>"
    text, result = _copy(tmp_path, anonymizer, body)
    assert text == "PESEL <PESEL_1> w aktach"
    assert result.mapping["<PESEL_1>"] == PESEL


def test_text_between_values_in_other_runs_is_kept(tmp_path, anonymizer):
    """The value of an earlier run, taken for one of this run, ate the text before the next."""
    body = f"<w:p>{_run('Jan Kowalski był tam, ')}{_run('też Anna Nowak, i koniec')}</w:p>"
    text, _ = _copy(tmp_path, anonymizer, body)
    assert text == "<OSOBA_1> był tam, też <OSOBA_2>, i koniec"


def test_a_comment_in_the_xml_of_a_document_is_passed_over(tmp_path, anonymizer):
    deleted = f'<w:del w:id="1" w:author="x">{_run("skreślone")}</w:del>'
    body = f"<w:p><!-- uwaga -->{_run('Umowa')}{deleted}</w:p>"
    pytest.importorskip("docx")
    docx_of(tmp_path / "a.docx", body)
    assert extract_text(tmp_path / "a.docx") == "Umowa"


def test_a_merged_cell_under_a_shorter_row_is_read(tmp_path):
    pytest.importorskip("docx")

    def cell(text, properties=""):
        return f"<w:tc><w:tcPr>{properties}</w:tcPr><w:p>{_run(text)}</w:p></w:tc>"

    goes_on = "<w:vMerge/>"
    rows = (
        cell("Najemca") + cell("Miasto"),
        cell("", goes_on) + cell("Karlino") + cell("aneks", goes_on),
    )
    table = "".join(f"<w:tr>{row}</w:tr>" for row in rows)
    docx_of(tmp_path / "a.docx", f"<w:tbl>{table}</w:tbl><w:p/>")
    lines = extract_text(tmp_path / "a.docx").splitlines()
    assert [part for line in lines for part in line.split() if part.isalpha()] == [
        *("Najemca", "Miasto"),
        *("Najemca", "Karlino", "aneks"),
    ]


def test_a_number_a_formula_came_to_is_read_as_a_number(tmp_path, anonymizer):
    """Excel writes a large result with an exponent, and as text it is no PESEL."""
    pytest.importorskip("openpyxl")
    result = '<c r="B1"><f>C1*1</f><v>5.0810112354E10</v></c>'
    label = '<c r="A1" t="inlineStr"><is><t>PESEL</t></is></c>'
    workbook_of(tmp_path / "a.xlsx", f'<row r="1">{label}{result}</row>')
    masked = mask_file(tmp_path / "a.xlsx", tmp_path / "b.xlsx", anonymizer)
    assert masked.mapping == {"<PESEL_1>": PESEL}


def test_formulas_that_read_a_masked_cell_are_the_only_ones_returned():
    formulas = {
        ("Dane", 1, 2): "A1",
        ("Dane", 2, 2): "A2",
        ("Dane", 3, 2): "B1",
        ("Dane", 4, 2): "1",
    }
    masked = [("Dane", 1, 1), ("Dane", 4, 2)]
    assert _formulas.reading_masked_cells(formulas, masked, ["Dane"]) == {
        ("Dane", 1, 2),
        ("Dane", 3, 2),
        ("Dane", 4, 2),
    }


def test_a_function_is_no_name_a_formula_uses():
    assert list(_formulas.names_in("SUM(Klienci!A1,Rabat)")) == [
        ("sheet", "Klienci"),
        ("name", "Rabat"),
    ]


def test_a_key_that_names_a_pesel_gives_its_zero_back_and_no_other_key_does():
    unlabelled = "210801004"  # two zeros short: a PESEL only where one is named
    assert _cells.with_lost_zeros(unlabelled, labelled=True) != unlabelled
    assert _cells.with_lost_zeros(unlabelled, labelled=False) == unlabelled
    whole = f'"00{unlabelled}"'
    for raw, expected in (
        (f'{{"pesel": {unlabelled}}}', f'{{"pesel": {whole}}}'),
        (f'{{"nr": {unlabelled}}}', f'{{"nr": {unlabelled}}}'),
        (f'{{"PESEL": [{unlabelled}]}}', f'{{"PESEL": [{whole}]}}'),
        (f'{{"pesel": {{"stary": {unlabelled}}}}}', f'{{"pesel": {{"stary": {whole}}}}}'),
        (f'{{"dane": {{"stary": {unlabelled}}}}}', f'{{"dane": {{"stary": {unlabelled}}}}}'),
        (f'{{"pesel": [1], "nr": {unlabelled}}}', f'{{"pesel": [1], "nr": {unlabelled}}}'),
    ):
        assert _json.with_zeros(raw) == expected


def test_a_birth_date_in_boxes_is_told_day_first_or_year_first():
    cells = list(range(8))
    for digits, breaks in (
        ("12011985", {2, 4}),
        ("31121985", {2, 4}),
        ("19850112", {4, 6}),
    ):
        assert _cells._boxes(list(digits), cells, ["Data urodzenia"]).breaks == breaks


def test_a_row_of_three_boxes_may_hold_a_value():
    assert _cells.may_hold_boxes(["A", "B", "C"])
    assert not _cells.may_hold_boxes(["A", "B", "Cd"])


def test_a_cell_of_zero_is_shown_as_its_format_writes_it():
    assert _cells.shown(0, "000") == "000"


def test_two_letters_saved_as_utf_16_are_told_from_bytes():
    assert _utf16_without_mark("ab".encode("utf-16-le")) == "utf-16-le"
    assert _utf16_without_mark("ab".encode("utf-16-be")) == "utf-16-be"
    assert _utf16_without_mark(b"abcd") is None


@pytest.mark.parametrize("raw", ["<!-- Żółw --><a/>", "<a/><!-- Żółw -->", "<a><!-- Żółw --></a>"])
def test_a_note_beside_the_root_of_a_part_is_written_out_of_the_copy(raw):
    """A part nobody touched is copied byte by byte, with the comment before its root."""
    etree = pytest.importorskip("lxml.etree")
    from polanon.docs import _ooxml

    touched = []
    _ooxml.drop_notes(etree.fromstring(raw), lambda: touched.append(1))
    assert touched
    _ooxml.drop_notes(etree.fromstring("<a/>"), touched.clear)
    assert touched


def test_the_date_of_a_custom_property_loses_the_time_nobody_wrote():
    etree = pytest.importorskip("lxml.etree")
    from polanon.docs import _docx

    for kind, expected in (("filetime", "1985-03-12"), ("lpwstr", "1985-03-12T00:00:00Z")):
        value = etree.Element(_docx._VT + kind)
        value.text = "1985-03-12T00:00:00Z"
        holder = etree.Element("property", name="Data urodzenia")
        holder.append(value)
        name, date = _docx._custom_property(holder, lambda: None, set())
        assert (name.text, date.text) == ("Data urodzenia", expected)


def test_only_the_value_of_a_style_is_a_name_of_the_markup():
    pytest.importorskip("lxml.etree")
    from polanon.docs import _ooxml

    word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    assert _ooxml._place(word + "pStyle", word + "val") == "names"
    assert _ooxml._place(word + "sz", word + "val") == "known"
    assert _ooxml._place(word + "pStyle", word + "nieznany") == "known"


def test_three_numbers_in_a_row_are_a_birth_date_only_under_its_label():
    date = ["12", "03", "1985"]
    assert [box.cells for box in _cells._dates_in_three(["Data urodzenia", *date], [])] == [
        [1, 2, 3]
    ]
    assert [box.cells for box in _cells._dates_in_three(date, ["Data urodzenia"])] == [[0, 1, 2]]
    assert _cells._dates_in_three(["Dostawa", *date], []) == []
    assert _cells._dates_in_three(date, ["Dostawa"]) == []


def test_only_the_declared_type_of_a_drawing_is_let_through(tmp_path):
    for root, expected in (("svg", False), ("dane", True)):
        path = tmp_path / f"{root}.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("xl/a.xml", f'<!DOCTYPE {root} SYSTEM "x.dtd"><{root}><c/></{root}>')
        assert _cells._count(path).doctype is expected


def test_a_copy_calls_itself_macro_enabled_only_as_an_xlsm(tmp_path, anonymizer):
    """Excel opens neither an .xlsx that says it holds macros nor an .xlsm that does not."""
    pytest.importorskip("openpyxl")
    row = f'<row r="1"><c r="A1"><v>{PESEL}</v></c><c r="B1"><f>1+1</f><v>2</v></c></row>'
    for suffix, expected in ((".xlsx", False), (".xlsm", True)):
        source, copy = tmp_path / f"a{suffix}", tmp_path / f"b{suffix}"
        workbook_of(source, row)
        mask_file(source, copy, anonymizer)
        with zipfile.ZipFile(copy) as archive:
            assert (b"macroEnabled" in archive.read("[Content_Types].xml")) is expected


def test_the_title_of_a_missing_sheet_is_written_as_a_title_and_a_column_as_it_is():
    pytest.importorskip("openpyxl")
    from polanon.docs._places import Places

    places = Places(lambda *_: iter(()))
    places.unresolved(["'Jan Żółw'!A1", "Tabela[Anna Żółw]", "'Znany'!A1"], {"znany", "tabela"})
    token = "<OSOBA_1:celownik>"
    for segment in places.segments:
        segment.runs[0].write(token)
    assert list(places.sheets) == ["jan żółw"]
    assert ":" not in places.sheets["jan żółw"], "no title of a sheet holds a colon"
    assert places.columns == {"anna żółw": token}
