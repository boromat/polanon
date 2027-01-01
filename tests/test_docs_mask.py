"""Masked copies of files in their own format: polanon.docs.mask_file and mask_files.

Every document is built here, with invented people and numbers. A copy is checked the way someone
who receives it would read it, and also byte by byte: no original value may be left anywhere in
the archive a DOCX or XLSX file is, formatting, properties and hidden parts included.
"""

import csv
import io
import json
import zipfile

import pytest

from polanon import Anonymizer, MockJudge, default_guards
from polanon.docs import (
    MASKABLE_SUFFIXES,
    UNREADABLE,
    UNSUPPORTED,
    UnsupportedFileError,
    extract_text,
    mask_file,
    mask_files,
    masked_name,
    ocr,
)
from polanon.docs import extract as extract_module
from polanon.types import MaskingUnavailableError
from tests.docs_files import archive_text, docx_of, pdf_with_text, workbook_of

PESEL = "50810112354"
OTHER_PESEL = "55831212340"
NIP = "5260000005"
EMAIL = "jan.kowalski@example.com"


@pytest.fixture(scope="module")
def anonymizer():
    return Anonymizer(default_guards(with_ner=False))


def _restored(text: str, mapping: dict[str, str]) -> str:
    return Anonymizer.restore(text, mapping)


# --- plain text and CSV, which need no extra ---


def test_a165_a_pesel_without_its_zero_is_masked_in_a_text_file(tmp_path, anonymizer):
    source = tmp_path / "lista.txt"
    # Bytes, so that Windows writes no CR: the file is read as it is, and compared as it is.
    source.write_bytes(
        "Lp\tPESEL\n1\t2270803624\n\nDopisz: 2270803624, zamówienie nr 2210500004\n".encode()
    )
    result = mask_file(source, tmp_path / "kopia.txt", anonymizer)
    assert "2270803624" not in (tmp_path / "kopia.txt").read_bytes().decode()
    assert _restored(result.anonymized, result.mapping) == source.read_bytes().decode()


def test_a165_a_pesel_without_its_zero_is_masked_in_a_docx(tmp_path, anonymizer):
    pytest.importorskip("docx")

    def cell(text):
        return f"<w:tc><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:tc>"

    rows = "".join(
        f"<w:tr>{cell(name)}{cell(number)}</w:tr>"
        for name, number in (("Lp", "PESEL"), ("1", "2270803624"))
    )
    paragraph = "<w:p><w:r><w:t>PESEL: 2270803624</w:t></w:r></w:p>"
    source = tmp_path / "lista.docx"
    docx_of(source, f"{paragraph}<w:tbl>{rows}</w:tbl>{paragraph}")
    mask_file(source, tmp_path / "kopia.docx", anonymizer)
    assert "2270803624" not in archive_text(tmp_path / "kopia.docx")


def test_a_text_file_is_masked_as_text_and_its_line_endings_kept(tmp_path, anonymizer):
    source = tmp_path / "notatka.txt"
    source.write_bytes(f"Dzwonił Jan Kowalski.\r\nPESEL {PESEL}\r\n".encode("cp1250"))
    target = tmp_path / "notatka-zamaskowana.txt"

    result = mask_file(source, target, anonymizer)

    written = target.read_bytes().decode("utf-8")
    assert written == "Dzwonił <OSOBA_1>.\r\nPESEL <PESEL_1>\r\n"
    assert written == result.anonymized
    assert result.mapping == {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": PESEL}


def test_bytes_that_are_no_text_are_refused_and_nothing_is_written(tmp_path, anonymizer):
    """A masked copy written from text decoded with replacements would not hold the file."""
    source = tmp_path / "smieci.txt"
    source.write_bytes(b"PESEL \x81\x90 " + PESEL.encode())
    target = tmp_path / "smieci-zamaskowane.txt"

    with pytest.raises(UnsupportedFileError, match=UNREADABLE) as caught:
        mask_file(source, target, anonymizer)

    assert caught.value.filename == str(source)
    assert not target.exists()


def test_a_csv_is_masked_cell_by_cell_with_its_delimiter_and_quotes(tmp_path, anonymizer):
    source = tmp_path / "lista.csv"
    source.write_bytes(
        "imię;pesel;uwagi\r\n"
        f'Jan Kowalski;{PESEL};"Dzwonić: {EMAIL}; pilne"\r\n'
        f"Anna Nowak;{OTHER_PESEL};\r\n".encode("cp1250")
    )
    target = tmp_path / "lista-zamaskowana.csv"

    result = mask_file(source, target, anonymizer)

    assert target.read_bytes().decode("utf-8") == (
        "imię;pesel;uwagi\r\n"
        '<OSOBA_1>;<PESEL_1>;"Dzwonić: <EMAIL_1>; pilne"\r\n'
        "<OSOBA_2>;<PESEL_2>;\r\n"
    )
    assert result.mapping["<EMAIL_1>"] == EMAIL


def test_a_value_across_two_cells_of_a_csv_is_masked_in_both(tmp_path, anonymizer):
    """The cells of a row are read as one line, as a model reads them, and cut apart again."""
    source = tmp_path / "osoby.csv"
    source.write_text(f"imie,nazwisko,pesel\nJan,Kowalski,{PESEL}\n", encoding="utf-8")
    target = tmp_path / "osoby-zamaskowane.csv"

    mask_file(source, target, anonymizer)

    masked = target.read_text(encoding="utf-8")
    assert "Kowalski" not in masked
    assert masked.splitlines()[1].split(",")[2] == "<PESEL_1>"
    assert len(masked.splitlines()[1].split(",")) == 3


def test_a_json_file_is_masked_as_text(tmp_path, anonymizer):
    source = tmp_path / "klient.json"
    source.write_text(json.dumps({"pesel": PESEL, "mail": EMAIL}), encoding="utf-8")
    target = tmp_path / "klient-zamaskowany.json"

    mask_file(source, target, anonymizer)

    assert json.loads(target.read_text(encoding="utf-8")) == {
        "pesel": "<PESEL_1>",
        "mail": "<EMAIL_1>",
    }


def test_the_mapping_given_is_carried_into_the_result(tmp_path, anonymizer):
    source = tmp_path / "notatka.txt"
    source.write_text(f"PESEL {PESEL}, potem {OTHER_PESEL}", encoding="utf-8")
    given = {"<PESEL_1>": OTHER_PESEL}

    result = mask_file(source, tmp_path / "out.txt", anonymizer, given)

    assert (tmp_path / "out.txt").read_text(encoding="utf-8") == "PESEL <PESEL_2>, potem <PESEL_1>"
    assert result.mapping == {"<PESEL_1>": OTHER_PESEL, "<PESEL_2>": PESEL}
    assert given == {"<PESEL_1>": OTHER_PESEL}


# --- what mask_file refuses ---


def test_an_unknown_kind_of_file_is_refused_with_its_name(tmp_path, anonymizer):
    source = tmp_path / "notatka.rtf"
    source.write_text("Jan Kowalski", encoding="utf-8")
    with pytest.raises(UnsupportedFileError) as caught:
        mask_file(source, tmp_path / "out.rtf", anonymizer)
    assert caught.value.reason == UNSUPPORTED
    assert caught.value.filename == str(source)
    assert ".rtf" not in MASKABLE_SUFFIXES


@pytest.mark.parametrize(
    ("name", "copy"),
    [("umowa.docx", "umowa.txt"), ("lista.csv", "lista.xlsx"), ("skan.pdf", "skan.pdf")],
)
def test_a_copy_in_another_format_is_refused(tmp_path, anonymizer, name, copy):
    source = tmp_path / name
    source.write_bytes(b"x")
    with pytest.raises(ValueError, match="masked into"):
        mask_file(source, tmp_path / "out" / copy, anonymizer)


def test_the_copy_is_never_written_over_the_original(tmp_path, anonymizer):
    source = tmp_path / "notatka.txt"
    source.write_text(f"PESEL {PESEL}", encoding="utf-8")
    with pytest.raises(ValueError, match="over the file"):
        mask_file(source, source, anonymizer)
    assert source.read_text(encoding="utf-8") == f"PESEL {PESEL}"


def test_an_anonymizer_with_a_judge_is_refused(tmp_path):
    source = tmp_path / "notatka.txt"
    source.write_text("Jan", encoding="utf-8")
    with pytest.raises(ValueError, match="judge"):
        mask_file(source, tmp_path / "out.txt", Anonymizer([], MockJudge()))


def test_a_document_without_the_extra_says_what_to_install(tmp_path, anonymizer, monkeypatch):
    monkeypatch.setattr(extract_module.importlib.util, "find_spec", lambda name: None)
    source = tmp_path / "umowa.docx"
    source.write_bytes(b"x")
    with pytest.raises(ModuleNotFoundError, match=r"polanon\[docs\]"):
        mask_file(source, tmp_path / "out.docx", anonymizer)


def test_a_failure_while_masking_leaves_no_copy_behind(tmp_path, monkeypatch):
    class Broken:
        name = "zepsuty"
        entity_types = frozenset()

        def detect(self, text, view, enabled):
            raise RuntimeError(f"cannot read {text}")

    source = tmp_path / "notatka.txt"
    source.write_text(f"PESEL {PESEL}", encoding="utf-8")
    target = tmp_path / "wynik" / "notatka.txt"
    target.parent.mkdir()

    with pytest.raises(MaskingUnavailableError) as caught:
        mask_file(source, target, Anonymizer([Broken()]))

    assert PESEL not in str(caught.value)
    assert list(target.parent.iterdir()) == []


# --- DOCX ---


def _docx(tmp_path, build):
    pytest.importorskip("docx")
    from docx import Document

    document = Document()
    build(document)
    path = tmp_path / "umowa.docx"
    document.save(str(path))
    return path


def _paragraph_xml(paragraph, xml: str) -> None:
    """Append raw WordprocessingML to a paragraph, for what python-docx cannot write."""
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls

    namespaces = nsdecls("w", "r") + ' xmlns:v="urn:schemas-microsoft-com:vml"'
    paragraph._p.append(parse_xml(xml.replace("<NS>", namespaces)))


def test_a_value_split_across_runs_goes_into_the_first_runs_formatting(tmp_path, anonymizer):
    def build(document):
        paragraph = document.add_paragraph("Umowę zawarto z ")
        paragraph.add_run("Janem ").bold = True
        paragraph.add_run("Kowalskim").italic = True
        paragraph.add_run(f", PESEL {PESEL}.").underline = True

    source = _docx(tmp_path, build)
    target = tmp_path / "zamaskowana.docx"

    result = mask_file(source, target, anonymizer)

    from docx import Document

    runs = [
        (run.text, run.bold, run.italic, run.underline)
        for run in Document(target).paragraphs[0].runs
    ]
    assert runs == [
        ("Umowę zawarto z ", None, None, None),
        ("<OSOBA_1:narzędnik>", True, None, None),
        ("", None, True, None),
        (", PESEL <PESEL_1>.", None, None, True),
    ]
    assert result.mapping == {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": PESEL}


def test_a_value_recognised_late_in_a_document_is_masked_before_it_too(tmp_path, anonymizer):
    """The document is masked as one text, not paragraph by paragraph."""

    def build(document):
        document.add_paragraph("Kowalski potwierdził termin.")
        document.add_paragraph("Umowę podpisał Jan Kowalski.")

    target = tmp_path / "zamaskowana.docx"
    mask_file(_docx(tmp_path, build), target, anonymizer)

    assert "Kowalski" not in extract_text(target)


def test_every_part_of_a_document_that_holds_text_is_masked(tmp_path, anonymizer):
    """Tables, headers, footers, comments, text boxes, deleted text, field codes, link targets,
    alternative text and properties: nothing of the originals is left in the archive."""

    def build(document):
        from docx.opc.constants import RELATIONSHIP_TYPE

        document.add_paragraph(f"Umowa z Janem Kowalskim, PESEL {PESEL}, NIP {NIP}.")
        table = document.add_table(rows=1, cols=2)
        table.rows[0].cells[0].text = "Klient"
        table.rows[0].cells[1].text = "Jan Kowalski"
        section = document.sections[0]
        section.header.paragraphs[0].text = f"Sprawa Jana Kowalskiego, PESEL {PESEL}"
        section.footer.paragraphs[0].text = f"Kontakt: {EMAIL}"
        commented = document.add_paragraph("Do sprawdzenia.")
        if hasattr(document, "add_comment"):  # python-docx 1.2 writes comments, 1.1 does not
            document.add_comment(
                commented.runs, text=f"Zadzwoń do {EMAIL}", author="Anna Nowak", initials="AN"
            )
        relationship = document.part.relate_to(
            f"mailto:{EMAIL}", RELATIONSHIP_TYPE.HYPERLINK, is_external=True
        )
        linked = document.add_paragraph("Pisz na ")
        _paragraph_xml(
            linked,
            f'<w:hyperlink <NS> r:id="{relationship}" w:tooltip="Napisz do Jana Kowalskiego">'
            f"<w:r><w:t>{EMAIL}</w:t></w:r></w:hyperlink>",
        )
        changed = document.add_paragraph("Strona: ")
        _paragraph_xml(
            changed,
            '<w:del <NS> w:id="1" w:author="Anna Nowak" w:date="2026-01-01T00:00:00Z">'
            f"<w:r><w:delText>Jan Kowalski, PESEL {PESEL}</w:delText></w:r></w:del>",
        )
        _paragraph_xml(
            changed,
            '<w:r <NS>><w:instrText xml:space="preserve">'
            f' HYPERLINK "mailto:{EMAIL}" </w:instrText></w:r>',
        )
        boxed = document.add_paragraph()
        _paragraph_xml(
            boxed,
            "<w:r <NS>><w:pict><v:shape><v:textbox><w:txbxContent><w:p><w:r>"
            f"<w:t>W ramce: Jan Kowalski, PESEL {PESEL}</w:t>"
            "</w:r></w:p></w:txbxContent></v:textbox></v:shape></w:pict></w:r>",
        )
        properties = document.core_properties
        properties.author = "Anna Nowak"
        properties.last_modified_by = "Anna Nowak"
        properties.title = "Umowa z Janem Kowalskim"
        properties.subject = f"PESEL {PESEL}"
        properties.comments = f"Kontakt {EMAIL}"

    target = tmp_path / "zamaskowana.docx"
    result = mask_file(_docx(tmp_path, build), target, anonymizer)

    archive = archive_text(target)
    for original in (PESEL, NIP, EMAIL, "Kowalsk", "Anna Nowak", 'AN"'):
        assert original not in archive, original
    from docx import Document

    masked = Document(target)
    assert masked.tables[0].rows[0].cells[1].text == "<OSOBA_1>"
    assert masked.sections[0].header.paragraphs[0].text.startswith("Sprawa <OSOBA_1:dopełniacz>")
    assert masked.sections[0].footer.paragraphs[0].text == "Kontakt: <EMAIL_1>"
    assert masked.core_properties.author == ""
    assert masked.core_properties.title == "Umowa z <OSOBA_1:narzędnik>"
    assert "mailto:%3CEMAIL_1%3E" in archive
    assert set(result.mapping) == {"<OSOBA_1>", "<PESEL_1>", "<NIP_1>", "<EMAIL_1>"}


def _with_parts(path, parts: dict[str, str], overrides: dict[str, str]) -> None:
    """Add parts to a DOCX archive, and their content types, as Word would have written them."""
    rewritten = path.with_name("przepisany.docx")
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(rewritten, "w") as target:
        for member in source.infolist():
            data = source.read(member)
            if member.filename in parts:
                continue
            if member.filename == "[Content_Types].xml":
                extra = "".join(
                    f'<Override PartName="/{name}" ContentType="{kind}"/>'
                    for name, kind in overrides.items()
                )
                data = data.replace(b"</Types>", extra.encode() + b"</Types>")
            target.writestr(member, data)
        for name, text in parts.items():
            target.writestr(name, text.encode())
    rewritten.replace(path)


W15 = "http://schemas.microsoft.com/office/word/2012/wordml"
WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"


def test_what_word_keeps_beside_the_text_is_masked_or_cleared(tmp_path, anonymizer):
    """A picture's alternative text, a simple field, a name broken across lines, the people who
    edited the document and the data its content controls are bound to."""

    def build(document):
        broken = document.add_paragraph()
        _paragraph_xml(
            broken,
            "<w:r <NS>><w:t>Jan</w:t><w:br/><w:t>Kowalski</w:t><w:tab/><w:t>PESEL</w:t></w:r>",
        )
        _paragraph_xml(broken, f'<w:r <NS>><w:t xml:space="preserve"> {PESEL}</w:t></w:r>')
        field = document.add_paragraph()
        _paragraph_xml(
            field,
            f'<w:fldSimple <NS> w:instr=" HYPERLINK &quot;mailto:{EMAIL}&quot; ">'
            "<w:r><w:t>napisz</w:t></w:r></w:fldSimple>",
        )
        picture = document.add_paragraph()
        _paragraph_xml(
            picture,
            f'<w:r <NS>><w:drawing><wp:inline xmlns:wp="{WP}">'
            f'<wp:docPr id="1" name="Jan Kowalski.jpg" descr="Dowód, PESEL {PESEL}"/>'
            "</wp:inline></w:drawing></w:r>",
        )

    source = _docx(tmp_path, build)
    people = (
        f'<w15:people xmlns:w15="{W15}"><w15:person w15:author="Anna Nowak">'
        '<w15:presenceInfo w15:providerId="AD" w15:userId="anna.nowak@example.com"/>'
        "</w15:person></w15:people>"
    )
    bound = f"<dane><klient>Jan Kowalski</klient><pesel>{PESEL}</pesel></dane>"
    people_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.people+xml"
    _with_parts(
        source,
        {"word/people.xml": people, "customXml/item1.xml": bound},
        {"word/people.xml": people_type},
    )
    target = tmp_path / "zamaskowana.docx"

    result = mask_file(source, target, anonymizer)

    archive = archive_text(target)
    for original in (PESEL, EMAIL, "Kowalski", "Anna Nowak", "anna.nowak"):
        assert original not in archive, original
    assert "<w:br/>" in archive
    assert set(result.mapping) == {"<OSOBA_1>", "<PESEL_1>", "<EMAIL_1>"}


def test_every_token_in_a_masked_document_restores_to_its_original(tmp_path, anonymizer):
    def build(document):
        document.add_paragraph(f"Jan Kowalski, PESEL {PESEL}")
        document.add_paragraph(f"Anna Nowak, PESEL {OTHER_PESEL}, {EMAIL}")

    source = _docx(tmp_path, build)
    target = tmp_path / "zamaskowana.docx"
    result = mask_file(source, target, anonymizer)

    assert _restored(extract_text(target), result.mapping) == extract_text(source)


def test_a_damaged_document_is_reported_without_quoting_it(tmp_path, anonymizer, caplog):
    pytest.importorskip("docx")
    source = tmp_path / "umowa.docx"
    source.write_bytes(f"Jan Kowalski {PESEL}, not an archive".encode())
    with caplog.at_level("DEBUG"), pytest.raises(UnsupportedFileError, match=UNREADABLE):
        mask_file(source, tmp_path / "out.docx", anonymizer)
    assert "Kowalski" not in caplog.text
    assert not (tmp_path / "out.docx").exists()


def test_pictures_and_the_other_parts_of_a_document_are_copied_as_they_were(tmp_path, anonymizer):
    def build(document):
        document.add_paragraph(f"PESEL {PESEL}")

    source = _docx(tmp_path, build)
    target = tmp_path / "zamaskowana.docx"
    mask_file(source, target, anonymizer)

    with zipfile.ZipFile(source) as before, zipfile.ZipFile(target) as after:
        # The thumbnail is a picture of the first page as it was, before the masking.
        kept = [name for name in before.namelist() if name != "docProps/thumbnail.jpeg"]
        assert after.namelist() == kept
        assert after.read("word/styles.xml") == before.read("word/styles.xml")


# --- XLSX ---


def _workbook(tmp_path, build, name="klienci.xlsx"):
    pytest.importorskip("openpyxl")
    from openpyxl import Workbook

    workbook = Workbook()
    build(workbook)
    path = tmp_path / name
    workbook.save(str(path))
    return path


def test_a_workbook_is_masked_cell_by_cell_with_one_mapping(tmp_path, anonymizer):
    def build(workbook):
        first = workbook.active
        first.title = "Klienci"
        first.append(["Klient", "PESEL", "NIP", "Kwota"])
        first.append(["Jan Kowalski", int(PESEL), NIP, 1250.5])
        second = workbook.create_sheet("Faktury")
        second.append(["Faktura 1/2026", f"dla PESEL {PESEL}"])

    target = tmp_path / "zamaskowane.xlsx"
    result = mask_file(_workbook(tmp_path, build), target, anonymizer)

    from openpyxl import load_workbook

    masked = load_workbook(target)
    assert [cell.value for cell in masked["Klienci"][2]] == [
        "<OSOBA_1>",
        "<PESEL_1>",
        "<NIP_1>",
        1250.5,
    ]
    assert masked["Faktury"]["B1"].value == "dla PESEL <PESEL_1>"
    assert masked["Klienci"]["A1"].value == "Klient"
    assert result.mapping == {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": PESEL, "<NIP_1>": NIP}


def test_comments_links_headers_formulas_and_properties_of_a_workbook_are_masked(
    tmp_path, anonymizer
):
    def build(workbook):
        from openpyxl.comments import Comment
        from openpyxl.packaging.custom import StringProperty
        from openpyxl.worksheet.formula import ArrayFormula

        sheet = workbook.active
        sheet["A1"] = "Jan Kowalski"
        sheet["A1"].comment = Comment(f"PESEL {PESEL}, dzwonić rano", "Anna Nowak")
        sheet["B1"] = EMAIL
        sheet["B1"].hyperlink = f"mailto:{EMAIL}"
        sheet["C1"] = f'=CONCATENATE("Jan Kowalski", " ", "{PESEL}")'
        sheet.oddHeader.center.text = f"Klient: Jan Kowalski, NIP {NIP}"
        sheet["D1"] = True
        sheet["E1"] = ArrayFormula("E1", f'=CONCATENATE("PESEL ", "{PESEL}")')
        workbook.custom_doc_props.append(StringProperty(name="Klient", value="Jan Kowalski"))
        workbook.properties.creator = "Anna Nowak"
        workbook.properties.title = f"Rozliczenie PESEL {PESEL}"

    target = tmp_path / "zamaskowane.xlsx"
    mask_file(_workbook(tmp_path, build), target, anonymizer)

    archive = archive_text(target)
    for original in (PESEL, NIP, EMAIL, "Kowalski", "Anna Nowak"):
        assert original not in archive, original
    from openpyxl import load_workbook

    sheet = load_workbook(target).active
    assert sheet["C1"].value == '=CONCATENATE("<OSOBA_1>", " ", "<PESEL_1>")'
    assert sheet["A1"].comment.text == "PESEL <PESEL_1>, dzwonić rano"
    assert sheet["B1"].hyperlink.target == "mailto:%3CEMAIL_1%3E"


def test_formatting_inside_a_cell_is_kept_run_by_run(tmp_path, anonymizer):
    def build(workbook):
        from openpyxl.cell.rich_text import CellRichText, TextBlock
        from openpyxl.cell.text import InlineFont

        workbook.active["A1"] = CellRichText(
            [
                "Klient: ",
                TextBlock(InlineFont(b=True), "Jan "),
                TextBlock(InlineFont(i=True), "Kowalski"),
            ]
        )

    target = tmp_path / "zamaskowane.xlsx"
    mask_file(_workbook(tmp_path, build), target, anonymizer)

    from openpyxl import load_workbook

    value = load_workbook(target, rich_text=True).active["A1"].value
    assert str(value) == "Klient: <OSOBA_1>"
    assert value[1].font.b is True
    assert value[1].text == "<OSOBA_1>"


def test_a_chart_keeps_no_copy_of_the_cells_it_draws(tmp_path, anonymizer):
    def build(workbook):
        from openpyxl.chart import BarChart, Reference, Series
        from openpyxl.chart.data_source import StrData, StrRef, StrVal

        sheet = workbook.active
        sheet.append(["Klient", "Kwota"])
        sheet.append(["Jan Kowalski", 100])
        chart = BarChart()
        chart.title = "Wydatki Jana Kowalskiego"
        chart.y_axis.title = f"PESEL {PESEL}"
        series = Series(Reference(sheet, min_col=2, min_row=2, max_row=2), title="Kwota")
        series.tx.strRef = StrRef("'Sheet'!$A$2", strCache=StrData(pt=[StrVal(v="Jan Kowalski")]))
        chart.series.append(series)
        chart.series.append(
            Series(Reference(sheet, min_col=2, min_row=2, max_row=2), title="Anna Nowak")
        )
        sheet.add_chart(chart, "D2")

    target = tmp_path / "zamaskowane.xlsx"
    mask_file(_workbook(tmp_path, build), target, anonymizer)

    archive = archive_text(target)
    for original in ("Kowalski", "Nowak", PESEL):
        assert original not in archive, original


def test_a_workbook_that_claims_the_whole_sheet_is_masked_in_moments(tmp_path, anonymizer):
    """Cells in A1 and XFD1048576: only the cells the sheet holds are walked through."""
    import time

    def build(workbook):
        workbook.active["A1"] = f"PESEL {PESEL}"
        workbook.active["XFD1048576"] = "koniec"

    started = time.monotonic()
    target = tmp_path / "zamaskowane.xlsx"
    mask_file(_workbook(tmp_path, build), target, anonymizer)

    assert time.monotonic() - started < 30
    from openpyxl import load_workbook

    sheet = load_workbook(target).active
    assert sheet["A1"].value == "PESEL <PESEL_1>"
    assert sheet["XFD1048576"].value == "koniec"


# --- PDF and pictures, written as text ---


def test_a_pdf_is_written_as_text(tmp_path, anonymizer):
    pytest.importorskip("pypdf")
    source = tmp_path / "aneks.pdf"
    pdf_with_text(source, f"Aneks: Jan Kowalski, PESEL {PESEL}")

    mask_file(source, tmp_path / "aneks.txt", anonymizer)

    assert (tmp_path / "aneks.txt").read_text(encoding="utf-8") == (
        "--- strona 1 ---\nAneks: <OSOBA_1>, PESEL <PESEL_1>"
    )


def test_a_pdf_is_written_as_a_docx_file_a_paragraph_a_line(tmp_path, anonymizer):
    pytest.importorskip("pypdf")
    pytest.importorskip("docx")
    from docx import Document

    source = tmp_path / "aneks.pdf"
    pdf_with_text(source, f"Aneks: Jan Kowalski, PESEL {PESEL}")

    mask_file(source, tmp_path / "aneks.docx", anonymizer)

    paragraphs = [paragraph.text for paragraph in Document(tmp_path / "aneks.docx").paragraphs]
    assert paragraphs == ["--- strona 1 ---", "Aneks: <OSOBA_1>, PESEL <PESEL_1>"]


def test_a_picture_is_read_by_ocr_and_written_as_text(tmp_path, anonymizer, monkeypatch):
    monkeypatch.setattr(ocr, "ocr_available", lambda: True)
    monkeypatch.setattr(ocr, "ocr_image", lambda path: f"Dowód: Jan Kowalski, PESEL {PESEL}")
    source = tmp_path / "skan.jpg"
    source.write_bytes(b"\xff\xd8")

    mask_file(source, tmp_path / "skan.txt", anonymizer)

    assert (tmp_path / "skan.txt").read_text(
        encoding="utf-8"
    ) == "Dowód: <OSOBA_1>, PESEL <PESEL_1>"


def test_a_picture_without_ocr_is_refused(tmp_path, anonymizer, monkeypatch):
    monkeypatch.setattr(ocr, "ocr_available", lambda: False)
    source = tmp_path / "skan.png"
    source.write_bytes(b"\x89PNG")
    with pytest.raises(UnsupportedFileError, match="ocr_unavailable"):
        mask_file(source, tmp_path / "skan.txt", anonymizer)


def test_a_copy_reads_tokens_by_the_pattern_restoring_reads_them_by():
    """A new shape of token, such as a surname's, reaches the copies when it reaches restoring."""
    from polanon.docs._segments import MASKED_TOKEN_RE
    from polanon.policy import CASED_TOKEN_PATTERN

    assert MASKED_TOKEN_RE.pattern == CASED_TOKEN_PATTERN
    assert MASKED_TOKEN_RE.fullmatch("<OSOBA_1:nazwisko:celownik>")


def test_a_surname_alone_keeps_its_persons_token_in_documents_and_workbooks(tmp_path, anonymizer):
    """ "Kowalskiemu" after "Jan Kowalski" is the same person, in a DOCX and an XLSX of one case.

    The surname is split across two runs of different formatting, so its token goes into the
    first of them, and the copies restore, with the case's one mapping, to what the files said.
    """
    pytest.importorskip("openpyxl")

    def build_contract(document):
        document.add_paragraph(f"Umowę podpisał Jan Kowalski, PESEL {PESEL}.")
        handed = document.add_paragraph("Przekazano dokumenty ")
        handed.add_run("Kowal").italic = True
        handed.add_run("skiemu w biurze.")

    def build_clients(workbook):
        workbook.active.append(["Jan Kowalski", "Wysłano Kowalskiemu fakturę."])

    contract = _docx(tmp_path, build_contract)
    clients = _workbook(tmp_path, build_clients)
    surname = "<OSOBA_1:nazwisko:celownik>"

    alone = mask_file(contract, tmp_path / "umowa-zamaskowana.docx", anonymizer)
    assert alone.mapping[surname] == "Kowalskiemu"
    out = tmp_path / "sprawa"
    mapping = mask_files([contract, clients], out, anonymizer)

    assert mapping == {
        "<OSOBA_1>": "Jan Kowalski",
        "<PESEL_1>": PESEL,
        surname: "Kowalskiemu",
    }
    from docx import Document
    from openpyxl import load_workbook

    runs = [(run.text, run.italic) for run in Document(out / "umowa.docx").paragraphs[1].runs]
    assert runs == [("Przekazano dokumenty ", None), (surname, True), (" w biurze.", None)]
    row = [cell.value for cell in load_workbook(out / "klienci.xlsx").active[1]]
    assert row == ["<OSOBA_1>", f"Wysłano {surname} fakturę."]
    for source in (contract, clients):
        copy = out / source.name
        assert "Kowal" not in archive_text(copy)
        assert _restored(extract_text(copy), mapping) == extract_text(source)


# --- several files of one case ---


def test_the_files_of_one_case_share_their_tokens(tmp_path, anonymizer):
    def build(document):
        document.add_paragraph(f"Umowę podpisał Jan Kowalski, PESEL {PESEL}.")

    contract = _docx(tmp_path, build)
    note = tmp_path / "notatka.txt"
    note.write_text(f"Jan Kowalski dzwonił. PESEL {PESEL}, mail {EMAIL}.", encoding="utf-8")
    out = tmp_path / "zamaskowane"

    mapping = mask_files([contract, note], out, anonymizer)

    assert sorted(path.name for path in out.iterdir()) == ["notatka.txt", "umowa.docx"]
    assert extract_text(out / "umowa.docx") == "Umowę podpisał <OSOBA_1>, PESEL <PESEL_1>."
    assert (out / "notatka.txt").read_text(encoding="utf-8") == (
        "<OSOBA_1> dzwonił. PESEL <PESEL_1>, mail <EMAIL_1>."
    )
    assert mapping == {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": PESEL, "<EMAIL_1>": EMAIL}


def test_a105_a_second_docx_goes_on_with_the_mapping_of_the_first(tmp_path, anonymizer):
    """Each file starting from an empty mapping, the first contract came back as another person's:
    <OSOBA_1> was Jan Kowalski in it and Anna Nowak in the second one, and no test told."""
    first = _docx(tmp_path, lambda d: d.add_paragraph("Umowę podpisał Jan Kowalski."))
    first = first.rename(tmp_path / "1.docx")
    second = _docx(tmp_path, lambda d: d.add_paragraph("Podpisali Anna Nowak i Jan Kowalski."))
    second = second.rename(tmp_path / "2.docx")

    out = tmp_path / "razem"
    mapping = mask_files([first, second], out, anonymizer)
    one = mask_file(first, tmp_path / "a.docx", anonymizer)
    two = mask_file(second, tmp_path / "b.docx", anonymizer, mapping=one.mapping)

    assert mapping["<OSOBA_1>"] == two.mapping["<OSOBA_1>"] == "Jan Kowalski"
    for copy, held in (
        (out / "1.docx", mapping),
        (tmp_path / "a.docx", two.mapping),
    ):
        assert _restored(extract_text(copy), held) == "Umowę podpisał Jan Kowalski."
    for copy, held in ((out / "2.docx", mapping), (tmp_path / "b.docx", two.mapping)):
        assert "<OSOBA_1>" in extract_text(copy)
        assert _restored(extract_text(copy), held) == "Podpisali Anna Nowak i Jan Kowalski."


def test_a_value_first_recognised_in_a_later_file_is_masked_in_the_earlier_ones(
    tmp_path, anonymizer
):
    first = tmp_path / "1-notatka.txt"
    first.write_text("Kowalski potwierdził termin.", encoding="utf-8")
    second = tmp_path / "2-umowa.txt"
    second.write_text("Umowę podpisał Jan Kowalski.", encoding="utf-8")
    out = tmp_path / "zamaskowane"

    mapping = mask_files([first, second], out, anonymizer)

    assert "Kowalski" not in (out / "1-notatka.txt").read_text(encoding="utf-8")
    assert "Jan Kowalski" in mapping.values()


def test_a_pdf_of_the_case_is_written_as_text_under_its_own_name(tmp_path, anonymizer):
    pytest.importorskip("pypdf")
    source = tmp_path / "aneks.pdf"
    pdf_with_text(source, f"PESEL {PESEL}")

    mask_files([source], tmp_path / "out", anonymizer, text_format="docx")

    assert (tmp_path / "out" / "aneks.docx").is_file()
    assert masked_name(source) == "aneks.txt"


def test_two_files_that_would_be_written_under_one_name_are_refused(tmp_path, anonymizer):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    for folder in ("a", "b"):
        (tmp_path / folder / "notatka.txt").write_text("Jan", encoding="utf-8")
    with pytest.raises(ValueError, match="both be written"):
        mask_files(
            [tmp_path / "a" / "notatka.txt", tmp_path / "b" / "notatka.txt"],
            tmp_path / "out",
            anonymizer,
        )
    assert not (tmp_path / "out").exists()


def test_the_copies_are_never_written_over_the_originals(tmp_path, anonymizer):
    source = tmp_path / "notatka.txt"
    source.write_text(f"PESEL {PESEL}", encoding="utf-8")
    with pytest.raises(ValueError, match="one of the files to mask"):
        mask_files([source], tmp_path, anonymizer)
    assert source.read_text(encoding="utf-8") == f"PESEL {PESEL}"


def test_every_file_is_checked_before_the_first_is_written(tmp_path, anonymizer):
    good = tmp_path / "notatka.txt"
    good.write_text(f"PESEL {PESEL}", encoding="utf-8")
    bad = tmp_path / "notatka.rtf"
    bad.write_text("x", encoding="utf-8")
    out = tmp_path / "out"

    with pytest.raises(UnsupportedFileError) as caught:
        mask_files([good, bad], out, anonymizer)

    assert caught.value.filename == str(bad)
    assert not out.exists()


def test_an_unknown_text_format_is_refused(tmp_path, anonymizer):
    with pytest.raises(ValueError, match="text_format"):
        mask_files([], tmp_path / "out", anonymizer, text_format="pdf")


# --- the command line ---


def _cli(*args):
    from polanon.__main__ import main

    return main([str(arg) for arg in args])


def test_a_document_is_printed_masked_without_out(tmp_path, capsys):
    def build(document):
        document.add_paragraph(f"Umowę podpisał Jan Kowalski, PESEL {PESEL}.")

    assert _cli("--file", _docx(tmp_path, build)) == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == "Umowę podpisał <OSOBA_1>, PESEL <PESEL_1>."
    assert json.loads(captured.err) == {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": PESEL}


def test_out_writes_a_masked_copy_and_its_mapping(tmp_path, capsys):
    def build(document):
        paragraph = document.add_paragraph("Umowę podpisał ")
        paragraph.add_run("Jan Kowalski").bold = True
        paragraph.add_run(f", PESEL {PESEL}.")

    source = _docx(tmp_path, build)
    target = tmp_path / "zamaskowana.docx"
    mapping_file = tmp_path / "mapping.json"

    assert _cli("--file", source, "--out", target, "--mapping", mapping_file) == 0

    assert capsys.readouterr().out.strip() == str(target)
    mapping = json.loads(mapping_file.read_text(encoding="utf-8"))
    masked = extract_text(target)
    assert masked == "Umowę podpisał <OSOBA_1>, PESEL <PESEL_1>."
    assert _restored(masked, mapping) == extract_text(source)
    assert PESEL not in archive_text(target)


def test_several_files_go_into_a_directory_with_one_mapping(tmp_path, capsys):
    pytest.importorskip("pypdf")

    def build(workbook):
        workbook.active.append(["Jan Kowalski", PESEL])

    workbook = _workbook(tmp_path, build)
    scan = tmp_path / "aneks.pdf"
    pdf_with_text(scan, f"Aneks dla Jan Kowalski, PESEL {PESEL}")
    out = tmp_path / "zamaskowane"

    assert _cli("--file", workbook, "--file", scan, "--out", out, "--json") == 0

    printed = json.loads(capsys.readouterr().out)
    assert printed["files"] == [str(out / "klienci.xlsx"), str(out / "aneks.txt")]
    assert printed["mapping"] == {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": PESEL}
    assert "<PESEL_1>" in (out / "aneks.txt").read_text(encoding="utf-8")


def test_one_file_goes_into_a_directory_that_exists(tmp_path, capsys):
    source = tmp_path / "notatka.txt"
    source.write_text(f"PESEL {PESEL}", encoding="utf-8")
    out = tmp_path / "zamaskowane"
    out.mkdir()

    assert _cli("--file", source, "--out", out) == 0

    assert (out / "notatka.txt").read_text(encoding="utf-8") == "PESEL <PESEL_1>"
    assert json.loads(capsys.readouterr().err) == {"<PESEL_1>": PESEL}


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--file", "a.docx", "--file", "b.docx"], "several --file need --out"),
        (["--out", "zamaskowane", "Jan Kowalski"], "--out writes masked copies"),
        (["--restore", "--mapping", "m.json", "<OSOBA_1>", "--out", "b.txt"], "name them with"),
    ],
)
def test_options_that_do_not_go_together_are_refused(capsys, args, message):
    with pytest.raises(SystemExit) as exit_info:
        _cli(*args)
    assert exit_info.value.code == 2
    assert message in capsys.readouterr().err


def test_a_case_keeps_its_one_mapping_in_a_key_file_and_its_report(tmp_path, capsys, monkeypatch):
    """--file several times with --out, --save-key and --report: one mapping for every copy."""
    pytest.importorskip("cryptography")
    from polanon.keyfile import load_mapping

    def build_contract(document):
        document.add_paragraph(f"Umowę podpisał Jan Kowalski, PESEL {PESEL}, mail {EMAIL}.")

    def build_clients(workbook):
        workbook.active.append(["Jan Kowalski", int(PESEL), NIP])

    contract = _docx(tmp_path, build_contract)
    clients = _workbook(tmp_path, build_clients)
    out, key, report = tmp_path / "out", tmp_path / "klucz.bin", tmp_path / "raport.csv"
    monkeypatch.setenv("POLANON_KEY_PASSWORD", "zmyślone hasło do testu")

    status = _cli(
        "--file", contract, "--file", clients, "--out", f"{out}/", "--save-key", key,
        "--report", report,
    )  # fmt: skip

    assert status == 0
    captured = capsys.readouterr()
    assert captured.out.splitlines() == [str(out / "umowa.docx"), str(out / "klienci.xlsx")]
    for value in ("Kowalski", PESEL, NIP, EMAIL):
        assert value not in captured.out + captured.err
    mapping = load_mapping(key, "zmyślone hasło do testu")
    assert mapping == {
        "<OSOBA_1>": "Jan Kowalski",
        "<PESEL_1>": PESEL,
        "<EMAIL_1>": EMAIL,
        "<NIP_1>": NIP,
    }
    copies = extract_text(out / "umowa.docx") + "\n" + extract_text(out / "klienci.xlsx")
    assert _restored(copies, mapping).count(PESEL) == 2
    rows = list(csv.reader(io.StringIO(report.read_text(encoding="utf-8-sig"))))
    assert {token: original for token, _, original, _ in rows[1:]} == mapping
    assert {token: int(count) for token, _, _, count in rows[1:]} == {
        "<OSOBA_1>": 2,
        "<PESEL_1>": 2,
        "<EMAIL_1>": 1,
        "<NIP_1>": 1,
    }


@pytest.mark.parametrize(
    ("args", "clash"),
    [
        (["--file", "umowa.txt", "--mapping", "umowa.txt"], "--mapping umowa.txt"),
        (["--file", "umowa.txt", "--report", "m.json", "--mapping", "m.json"], "--report m.json"),
        (["--file", "umowa.txt", "--save-key", "k.key", "--report", "k.key"], "--report k.key"),
        (["--file", "umowa.txt", "--out", "kopia.txt", "--mapping", "kopia.txt"], "--mapping"),
        (
            ["--file", "a.txt", "--file", "b.txt", "--out", "out", "--report", "out/a.txt"],
            "--report",
        ),
        (["--file", "umowa.txt", "--out", "umowa.txt"], "the masked copy umowa.txt"),
        (["--restore", "--mapping", "m.json", "--report", "m.json", "<OSOBA_1>"], "--report"),
    ],
)
def test_a_file_written_over_one_the_command_reads_or_writes_is_refused(
    tmp_path, capsys, monkeypatch, args, clash
):
    """A mapping written over its document, or a report over the mapping, undoes the masking."""
    monkeypatch.chdir(tmp_path)
    for name in ("umowa.txt", "a.txt", "b.txt", "m.json"):
        (tmp_path / name).write_text(f"PESEL {PESEL}", encoding="utf-8")
    with pytest.raises(SystemExit) as exit_info:
        _cli(*args)
    assert exit_info.value.code == 2
    err = capsys.readouterr().err
    assert clash in err
    assert "would be written over" in err
    assert (tmp_path / "umowa.txt").read_text(encoding="utf-8") == f"PESEL {PESEL}"
    assert not (tmp_path / "out").exists()


def test_a_file_that_cannot_be_masked_is_named_and_fails(tmp_path, capsys):
    source = tmp_path / "notatka.rtf"
    source.write_text("Jan Kowalski", encoding="utf-8")
    assert _cli("--file", source, "--out", tmp_path / "out.rtf") == 2
    err = capsys.readouterr().err
    assert f"cannot mask {source}" in err
    assert ".docx" in err


def test_a_missing_extra_exits_with_three_and_says_what_to_install(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(extract_module.importlib.util, "find_spec", lambda name: None)
    source = tmp_path / "umowa.docx"
    source.write_bytes(b"x")
    assert _cli("--file", source, "--out", tmp_path / "out.docx") == 3
    assert "polanon[docs]" in capsys.readouterr().err
    assert _cli("--file", source) == 3


def test_a_scan_without_ocr_exits_with_three(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(ocr, "ocr_available", lambda: False)
    source = tmp_path / "skan.png"
    source.write_bytes(b"\x89PNG")
    assert _cli("--file", source) == 3
    assert "polanon[ocr]" in capsys.readouterr().err


def test_a_missing_file_is_read_as_missing(tmp_path, capsys):
    assert _cli("--file", tmp_path / "brak.txt", "--out", tmp_path / "out.txt") == 2
    assert "cannot read" in capsys.readouterr().err


# --- the example in both READMEs ---

README_DOCUMENTS = {
    "README.md": "## Documents: PDF, DOCX, XLSX and scans",
    "README.pl.md": "## Dokumenty: PDF, DOCX, XLSX i skany",
}


@pytest.mark.parametrize("name", sorted(README_DOCUMENTS))
def test_the_readme_example_runs_as_written(tmp_path, monkeypatch, name):
    """The documents example of each README, run on files of an invented case."""
    pytest.importorskip("pypdf")
    from pathlib import Path

    from docx import Document

    readme = (Path(__file__).parent.parent / name).read_text(encoding="utf-8")
    section = readme[readme.index(README_DOCUMENTS[name]) :]
    code = section.split("```python\n", 1)[1].split("\n```", 1)[0]

    monkeypatch.chdir(tmp_path)
    document = Document()
    document.add_paragraph(f"Umowę podpisał Jan Kowalski, PESEL {PESEL}.")
    document.save("umowa.docx")
    pdf_with_text(tmp_path / "umowa.pdf", f"Umowa: Jan Kowalski, PESEL {PESEL}")
    pdf_with_text(tmp_path / "aneks.pdf", f"Aneks dla Jan Kowalski, PESEL {PESEL}")
    _workbook(tmp_path, lambda workbook: workbook.active.append(["Jan Kowalski", PESEL]))

    namespace: dict[str, object] = {}
    exec(compile(code, name, "exec"), namespace)  # noqa: S102 - the README's own code

    assert PESEL in namespace["text"]
    assert namespace["result"].mapping["<PESEL_1>"] == PESEL
    assert namespace["mapping"]["<PESEL_1>"] == PESEL
    for copy in ("umowa.docx", "aneks.txt", "klienci.xlsx"):
        assert PESEL not in archive_text_or_text(tmp_path / "zamaskowane" / copy), copy


def archive_text_or_text(path):
    return archive_text(path) if zipfile.is_zipfile(path) else path.read_text(encoding="utf-8")


# --- a DOCX file whose text the masking cannot see ---

_TRANSITIONAL = b"http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_STRICT = b"http://purl.oclc.org/ooxml/wordprocessingml/main"


def _docx_rewritten(path, rewrite):
    """A DOCX with a paragraph and a header, every member of it passed through `rewrite`."""
    docx = pytest.importorskip("docx")
    document = docx.Document()
    document.add_paragraph(f"Umowa. PESEL {PESEL}")
    document.sections[0].header.paragraphs[0].text = f"Nagłówek, PESEL {OTHER_PESEL}"
    plain = path.with_name("zwykly.docx")
    document.save(str(plain))
    with zipfile.ZipFile(plain) as source, zipfile.ZipFile(path, "w") as target:
        for name in source.namelist():
            target.writestr(name, rewrite(name, source.read(name)))
    return path


@pytest.mark.parametrize(
    "rewrite",
    [
        pytest.param(lambda name, data: data.replace(_TRANSITIONAL, _STRICT), id="strict"),
        pytest.param(
            lambda name, data: (
                data.replace(_TRANSITIONAL, _STRICT) if name.startswith("word/header") else data
            ),
            id="strict header only",
        ),
        pytest.param(
            lambda name, data: (
                data.replace(b"document.main+xml", b"document.other+xml")
                if name == "[Content_Types].xml"
                else data
            ),
            id="no body",
        ),
    ],
)
def test_a_docx_whose_text_cannot_be_read_is_refused_and_no_copy_is_written(
    tmp_path, anonymizer, rewrite
):
    """Word's "Strict Open XML Document" names its elements in a namespace of its own: read as an
    ordinary DOCX it held no text at all, and the copy went out whole, with an empty mapping."""
    source = _docx_rewritten(tmp_path / "umowa.docx", rewrite)
    target = tmp_path / "umowa-zamaskowana.docx"

    with pytest.raises(UnsupportedFileError, match=UNREADABLE):
        mask_file(source, target, anonymizer)

    assert not target.exists()


@pytest.mark.parametrize(
    "kind",
    [
        b"application/xml",
        b"application/vnd.openxmlformats-officedocument.wordprocessingml.naglowek+xml",
    ],
)
def test_a_docx_whose_header_is_not_marked_as_one_is_refused(tmp_path, anonymizer, kind):
    """The relationship makes it a header; with another content type it was copied unread."""
    header = b"application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"
    source = _docx_rewritten(
        tmp_path / "umowa.docx",
        lambda name, data: data.replace(header, kind) if name == "[Content_Types].xml" else data,
    )
    target = tmp_path / "umowa-zamaskowana.docx"
    with pytest.raises(UnsupportedFileError, match=UNREADABLE):
        mask_file(source, target, anonymizer)
    assert not target.exists()


def test_a_docx_with_content_types_in_capitals_is_masked(tmp_path, anonymizer):
    source = _docx_rewritten(
        tmp_path / "umowa.docx",
        lambda name, data: (
            data.replace(b".header+xml", b".HEADER+XML").replace(b".main+xml", b".Main+xml")
            if name == "[Content_Types].xml"
            else data
        ),
    )
    target = tmp_path / "umowa-zamaskowana.docx"
    mask_file(source, target, anonymizer)
    text = archive_text(target)
    assert PESEL not in text
    assert OTHER_PESEL not in text


def test_a_strict_workbook_is_refused_rather_than_copied_empty(tmp_path, anonymizer):
    """openpyxl finds no cell in one: the copy was an empty workbook, with no error."""
    openpyxl = pytest.importorskip("openpyxl")
    book = openpyxl.Workbook()
    book.active["A1"] = f"PESEL {PESEL}"
    plain, source, target = (tmp_path / name for name in ("a.xlsx", "strict.xlsx", "kopia.xlsx"))
    book.save(plain)
    with zipfile.ZipFile(plain) as old, zipfile.ZipFile(source, "w") as new:
        for name in old.namelist():
            data = old.read(name).replace(
                b"http://schemas.openxmlformats.org/spreadsheetml/2006/main",
                b"http://purl.oclc.org/ooxml/spreadsheetml/main",
            )
            new.writestr(name, data)
    with pytest.raises(UnsupportedFileError, match=UNREADABLE):
        mask_file(source, target, anonymizer)
    assert not target.exists()
    with pytest.raises(UnsupportedFileError, match=UNREADABLE):
        extract_text(source)


# --- what a workbook keeps as a number or a date ---


#: Born on 8 July 2002: Excel keeps it as 2070803628, without its zero.
YOUNG_PESEL = "02270803624"


def _both_texts(source, tmp_path, anonymizer):
    """What the masked copy says, and the text of the file masked, as a model would get it."""
    target = tmp_path / "kopia.xlsx"
    mask_file(source, target, anonymizer)
    return extract_text(target), anonymizer.anonymize_sync(extract_text(source)).anonymized


@pytest.mark.parametrize(
    ("heading", "number_format"),
    [("PESEL", "General"), ("Numer", "00000000000"), ("Numer", "General"), ("nr PESEL", "0")],
)
def test_a_pesel_that_lost_its_zero_as_a_number_is_masked(
    tmp_path, anonymizer, heading, number_format
):
    def build(workbook):
        sheet = workbook.active
        sheet.append(["Lp.", heading])
        sheet.append([1, int(YOUNG_PESEL)])
        sheet["B2"].number_format = number_format

    source = _workbook(tmp_path, build)
    for text in _both_texts(source, tmp_path, anonymizer):
        assert text.splitlines()[2] == "1\t<PESEL_1>"
    assert mask_file(source, tmp_path / "k.xlsx", anonymizer).mapping == {"<PESEL_1>": YOUNG_PESEL}


def test_a_birth_date_in_a_date_cell_is_masked_under_its_heading_and_beside_its_label(
    tmp_path, anonymizer
):
    """Row 3 has no cell in column B: its date stands under the heading all the same."""
    import datetime

    def build(workbook):
        sheet = workbook.active
        sheet.append(["Klient", "Uwagi", "Data urodzenia", "Data umowy"])
        sheet.append(["A", "x", datetime.date(1985, 3, 12), datetime.date(2024, 5, 6)])
        sheet["A3"], sheet["C3"], sheet["D3"] = "B", "12.03.1986", datetime.datetime(2024, 5, 7)
        sheet["B6"], sheet["C6"] = "Data urodzenia:", datetime.datetime(1979, 11, 5)

    source = _workbook(tmp_path, build)
    for text in _both_texts(source, tmp_path, anonymizer):
        for original in ("1985", "1986", "1979"):
            assert original not in text
        assert "2024-05-06" in text  # the day of a contract is nobody's birthday
        assert "2024-05-07" in text


def test_a_number_is_read_as_its_format_shows_it(tmp_path):
    cells = [
        (950, "00-000", "00-950"),
        (601234567, "### ### ###", "601 234 567"),
        (601234567, "###\\-###\\-###", "601-234-567"),
        (7, '"FV "0000', "FV 0007"),
        (1250, "#,##0.00", "1250"),
        (44051401359.0, "General", "44051401359"),
        (12.5, "0.0", "12.5"),
        (-5, "00", "-5"),
        (5260250274, "General", "5260250274"),
    ]

    def build(workbook):
        for row, (value, number_format, _) in enumerate(cells, 1):
            cell = workbook.active.cell(row, 1, value)
            cell.number_format = number_format

    shown = extract_text(_workbook(tmp_path, build)).splitlines()[1:]
    assert shown == [text for _, _, text in cells]


@pytest.mark.parametrize("read", ["extract_text", "mask_file"])
def test_a_pesel_in_a_cell_formatted_as_a_date_is_in_no_warning(
    tmp_path, anonymizer, recwarn, read
):
    def build(workbook):
        workbook.active["A1"] = int(PESEL)
        workbook.active["A1"].number_format = "yyyy-mm-dd"

    source = _workbook(tmp_path, build)
    recwarn.clear()
    if read == "extract_text":
        extract_text(source)
    else:
        mask_file(source, tmp_path / "kopia.xlsx", anonymizer)
    assert [str(warning.message) for warning in recwarn if PESEL in str(warning.message)] == []


# --- what a masked workbook keeps of its formulas and tables ---


def _cell(name: str, value: str, formula: str = "", kind: str = "") -> str:
    """The XML of a cell: a text without a formula, or a formula with its last result."""
    if not formula:
        return f'<c r="{name}" t="str"><v>{value}</v></c>'
    return f'<c r="{name}"{f" t={kind!r}" if kind else ""}><f>{formula}</f><v>{value}</v></c>'


def _results(path):
    from openpyxl import load_workbook

    sheet = load_workbook(path, data_only=True).active
    return {cell.coordinate: cell.value for row in sheet for cell in row if cell.value is not None}


def test_the_results_of_formulas_stay_in_the_copy(tmp_path, anonymizer):
    pytest.importorskip("openpyxl")
    source, target = tmp_path / "wyniki.xlsx", tmp_path / "kopia.xlsx"
    workbook_of(
        source,
        f'<row r="1"><c r="A1"><v>2</v></c><c r="B1"><v>3</v></c>{_cell("C1", "5", "A1+B1")}'
        f"{_cell('D1', '1', 'A1&lt;B1', 'b')}{_cell('E1', 'a &amp; b', 'F9', 'str')}</row>"
        f'<row r="2">{_cell("A2", "Jan Kowalski")}{_cell("B2", "7", "SUM(A1:C1)-3")}</row>',
    )
    mask_file(source, target, anonymizer)
    assert _results(target) == {
        "A1": 2, "B1": 3, "C1": 5, "D1": True, "E1": "a & b", "A2": "<OSOBA_1>", "B2": 7,
    }  # fmt: skip
    from openpyxl import load_workbook

    copy = load_workbook(target)
    assert copy.active["C1"].value == "=A1+B1"
    assert copy.calculation.fullCalcOnLoad is True


def test_a_result_worked_out_from_a_masked_cell_is_a_token_or_left_out(tmp_path, anonymizer):
    """``=LEFT(A1,3)`` holds a piece of the name that no rule reads."""
    pytest.importorskip("openpyxl")
    source, target = tmp_path / "wyniki.xlsx", tmp_path / "kopia.xlsx"
    formulas = {
        "A1": ("Jan Wichrowski", "A1"),
        "RIGHT(A1,4)": ("wski", ""),
        "C1&amp;&quot;x&quot;": ("wskix", ""),
        "SUM(A:A)": ("41", ""),
        "SUM(1:1)": ("42", ""),
        "Nazwa+1": ("43", ""),
        "INDIRECT(&quot;A&quot;&amp;1)": ("44", ""),
        "Inny!A1": ("45", ""),
        "LEN(A2)": ("46", "46"),
    }
    cells = "".join(
        _cell(f"{'BCDEFGHIJ'[index]}1", value, formula, "str")
        for index, (formula, (value, _)) in enumerate(formulas.items())
    )
    workbook_of(source, f'<row r="1">{_cell("A1", "Jan Wichrowski")}{cells}</row>')
    result = mask_file(source, target, anonymizer)
    assert _results(target) == {"A1": "<OSOBA_1>", "B1": "<OSOBA_1>", "J1": "46"}
    assert "Wichrowski" not in archive_text(target)
    assert result.mapping == {"<OSOBA_1>": "Jan Wichrowski"}


def test_a_pesel_a_formula_came_to_is_masked(tmp_path, anonymizer):
    pytest.importorskip("openpyxl")
    source, target = tmp_path / "wyniki.xlsx", tmp_path / "kopia.xlsx"
    workbook_of(source, f'<row r="1">{_cell("A1", PESEL, "50810112000+354")}</row>')
    mask_file(source, target, anonymizer)
    assert _results(target) == {"A1": "<PESEL_1>"}
    assert PESEL not in archive_text(target)


def test_a_table_names_its_columns_as_the_masked_headings_do(tmp_path, anonymizer):
    def build(workbook):
        from openpyxl.worksheet.table import Table

        workbook.active.append([f"PESEL {PESEL}", "Kwota"])
        workbook.active.append(["x", 5])
        workbook.active.add_table(Table(displayName="Tabela1", ref="A1:B2"))

    target = tmp_path / "kopia.xlsx"
    mask_file(_workbook(tmp_path, build), target, anonymizer)
    from openpyxl import load_workbook

    sheet = load_workbook(target).active
    names = [column.name for column in sheet.tables["Tabela1"].tableColumns]
    assert names == [sheet["A1"].value, sheet["B1"].value] == ["PESEL <PESEL_1>", "Kwota"]
    assert PESEL not in archive_text(target)


# --- JSON that stays JSON ---


def test_a_number_masked_in_a_json_file_becomes_a_string(tmp_path, anonymizer):
    source, target = tmp_path / "klient.json", tmp_path / "kopia.json"
    # Bytes, so that Windows writes no CR: the file is read as it is, and compared as it is.
    text = f'{{"pesel": {PESEL}, "tel" : [601234567],\n "kwota": -12.5e3, "ok": true}}\n'
    source.write_bytes(text.encode())
    result = mask_file(source, target, anonymizer)
    written = target.read_bytes().decode()
    assert json.loads(written)["pesel"] == "<PESEL_1>"
    assert json.loads(written)["kwota"] == -12500
    assert written == text.replace(PESEL, '"<PESEL_1>"').replace(
        "601234567", '"<TELEFON_1>"' if "<TELEFON_1>" in result.mapping else "601234567"
    )
    assert result.original == text
    # Without a value there is nothing to quote, and what is no valid JSON is masked as text.
    for text in ("{}", f'{{"pesel": {PESEL}', "[" * 100_000):
        source.write_text(text, encoding="utf-8")
        mask_file(source, target, anonymizer)
        assert target.read_text(encoding="utf-8") == text.replace(PESEL, "<PESEL_1>")


# --- hostile files ---


@pytest.mark.parametrize("copy", ["kopia.txt", "kopia.docx"])
def test_a_pdf_with_half_an_emoji_is_refused_without_quoting_it(
    tmp_path, anonymizer, monkeypatch, copy
):
    pytest.importorskip("pypdf")
    from polanon.docs import mask as mask_module

    source = tmp_path / "pismo.pdf"
    pdf_with_text(source, "x")
    monkeypatch.setattr(mask_module, "extract_text", lambda *_, **__: f"\ud83d PESEL {PESEL}")
    with pytest.raises(MaskingUnavailableError) as refused:
        mask_file(source, tmp_path / copy, anonymizer)
    assert PESEL not in str(refused.value)
    assert [path.name for path in tmp_path.iterdir()] == ["pismo.pdf"]


@pytest.mark.parametrize(
    "after",
    [
        '<mergeCells count="1"><mergeCell ref="A1:J50000"/></mergeCells>',
        '<hyperlinks><hyperlink ref="A1:J50000" location="A1"/></hyperlinks>',
    ],
)
def test_a_workbook_that_merges_or_links_a_whole_sheet_is_refused(tmp_path, anonymizer, after):
    pytest.importorskip("openpyxl")
    source = tmp_path / "bomba.xlsx"
    workbook_of(source, '<row r="1"><c r="A1"><v>1</v></c></row>', after=after)
    with pytest.raises(UnsupportedFileError) as refused:
        mask_file(source, tmp_path / "kopia.xlsx", anonymizer)
    assert refused.value.reason == "unpacks_too_large"
    assert not (tmp_path / "kopia.xlsx").exists()
    assert "1" in extract_text(source)  # reading for text builds no merged cells


def test_a_document_with_a_cell_wider_than_any_table_is_refused(tmp_path):
    pytest.importorskip("docx")
    from docx import Document
    from docx.oxml.ns import qn

    document = Document()
    cell = document.add_table(1, 1).cell(0, 0)
    cell.text = "a"
    cell._tc.get_or_add_tcPr().get_or_add_gridSpan().set(qn("w:val"), "50000")
    source = tmp_path / "bomba.docx"
    document.save(str(source))
    with pytest.raises(UnsupportedFileError) as refused:
        extract_text(source)
    assert refused.value.reason == "unpacks_too_large"


def test_one_long_string_in_many_cells_is_refused_before_it_is_masked(tmp_path):
    """A file of 10 KB came to 25 million characters; its beginning can still be read."""
    pytest.importorskip("openpyxl")
    source = tmp_path / "bomba.xlsx"
    rows = "".join(f'<row r="{n}"><c r="A{n}" t="s"><v>0</v></c></row>' for n in range(1, 252))
    workbook_of(source, rows, strings=f"<si><t>{'tak ' * 25_000}</t></si>")
    for read in (
        lambda: extract_text(source, max_chars=None),
        lambda: mask_file(source, tmp_path / "kopia.xlsx", Anonymizer([])),
    ):
        with pytest.raises(UnsupportedFileError) as refused:
            read()
        assert refused.value.reason == "unpacks_too_large"
    assert extract_text(source, max_chars=1000).endswith("document truncated ...]")


@pytest.mark.parametrize("name", ["MAX_HELD_CELLS", "MAX_XML_ELEMENTS"])
def test_a_file_too_dense_to_hold_in_memory_is_refused(tmp_path, anonymizer, monkeypatch, name):
    from polanon.docs import _cells

    monkeypatch.setattr(_cells, name, 3)
    if name == "MAX_HELD_CELLS":
        source = _workbook(tmp_path, lambda workbook: workbook.active.append([1, 2, 3, 4]))
    else:
        source = _docx(tmp_path, lambda document: document.add_paragraph("a"))
    with pytest.raises(UnsupportedFileError) as refused:
        mask_file(source, tmp_path / f"kopia{source.suffix}", anonymizer)
    assert refused.value.reason == "unpacks_too_large"


@pytest.mark.parametrize(
    ("formula", "areas"),
    [
        ("=A1+$B$2", ["a:1:1:1:1", "a:2:2:2:2"]),
        ("=SUM('Dane O''Hara'!B2:A1)", ["dane o'hara:1:1:2:2"]),
        ('=LOG10(100)&TEXT(5,"A1")', []),
        ("=IF(TRUE,1.5E3,Arkusz2!C:D)", ["arkusz2:3:1:4:1048576"]),
        ("=SUM(2:3)", ["a:1:2:16384:3"]),
        ("=Tabela1[Kwota]", None),
        ("=[1]Arkusz!A1", None),
        ("=Arkusz1:Arkusz3!A1", None),
        ("=Stawka*2", None),
        ("=OFFSET(A1,1,1)", None),
    ],
)
def test_what_a_formula_reads_is_told_from_its_code(formula, areas):
    from polanon.docs._formulas import areas_read

    found = areas_read(formula, "a")
    assert (found if found is None else [":".join(map(str, area)) for area in found]) == areas
