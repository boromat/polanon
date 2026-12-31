"""Every place a DOCX or a workbook keeps a text in, one PESEL each: none is in the masked copy.

The list of places is what an audit found copied unread, and places nobody had listed: the masking
goes by a list of the markup that passes, so a place it has never heard of is masked as well.
"""

import datetime
import re
import zipfile

import pytest

from polanon import Anonymizer, default_guards
from polanon.docs import mask_file
from polanon.types import MaskingUnavailableError
from tests.docs_files import archive_text

pytest.importorskip("docx")
pytest.importorskip("openpyxl")

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006"
R = f"{OFFICE}/relationships"
DRAWING = "http://schemas.openxmlformats.org/drawingml/2006"
TYPE = "application/vnd.openxmlformats-officedocument"
NAMESPACES = {
    "w": W,
    "r": R,
    "v": "urn:schemas-microsoft-com:vml",
    "o": "urn:schemas-microsoft-com:office:office",
    "m": f"{OFFICE}/math",
}
PESEL = "50810112354"


def _pesel(number: int) -> str:
    """An invented PESEL with a valid checksum, another for every number."""
    digits = f"{50 + number % 49}{1 + number % 12:02d}{1 + number % 28:02d}{1000 + number * 37:04d}"
    total = sum(int(c) * w for c, w in zip(digits, (1, 3, 7, 9) * 3, strict=False))
    return digits + str(-total % 10)


@pytest.fixture(scope="module")
def anonymizer():
    return Anonymizer(default_guards(with_ner=False))


def _rewrite(path, changes=None, parts=None):
    """Change parts of an archive by name, and add new ones."""
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    for name, change in (changes or {}).items():
        members[name] = change(members[name].decode()).encode()
    for name, data in (parts or {}).items():
        members[name] = data.encode()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)


def _docx(path, body="", parts=None, links="", types="", settings="", app="", doctype=""):
    """A DOCX with this XML in its body, its settings and its properties."""
    from docx import Document

    Document().save(str(path))
    declared = " ".join(f'xmlns:{prefix}="{uri}"' for prefix, uri in NAMESPACES.items())
    document = f"{doctype}<w:document {declared}><w:body>{body}</w:body></w:document>"
    changes = {
        "word/document.xml": lambda _: document,
        "word/_rels/document.xml.rels": lambda x: x.replace("</Rel", links + "</Rel"),
        "word/settings.xml": lambda x: x.replace("</w:settings>", settings + "</w:settings>"),
        "docProps/app.xml": lambda x: re.sub(r"<Template>.*?</Template>", app, x),
        "[Content_Types].xml": lambda x: x.replace("</Types>", types + "</Types>"),
    }
    _rewrite(path, changes, parts)
    return path


def _run(text: str) -> str:
    return f"<w:r><w:t>{text}</w:t></w:r>"


def _link(identifier: str, kind: str, target: str, mode: str = "") -> str:
    return f'<Relationship Id="{identifier}" Type="{R}/{kind}" Target="{target}"{mode}/>'


def _type(part: str, kind: str) -> str:
    return f'<Override PartName="/{part}" ContentType="{kind}"/>'


#: Where a text goes in a document: "{}" stands for it. The key of a part is the file's own name.
BODY = {
    "a control's title": '<w:sdt><w:sdtPr><w:alias w:val="{}"/></w:sdtPr><w:sdtContent/></w:sdt>',
    "a control's tag": '<w:sdt><w:sdtPr><w:tag w:val="{}"/></w:sdtPr><w:sdtContent/></w:sdt>',
    "a list's item": "<w:sdt><w:sdtPr><w:dropDownList>"
    '<w:listItem w:displayText="{}" w:value="1"/></w:dropDownList></w:sdtPr></w:sdt>',
    "a form's hint": '<w:p><w:r><w:fldChar w:fldCharType="begin"><w:ffData>'
    '<w:helpText w:val="{}"/></w:ffData></w:fldChar></w:r></w:p>',
    "a form's default": '<w:p><w:r><w:fldChar w:fldCharType="begin"><w:ffData><w:textInput>'
    '<w:default w:val="{}"/></w:textInput></w:ffData></w:fldChar></w:r></w:p>',
    "a shape's description": '<w:p><w:r><w:pict><v:shape id="a" alt="{}"/></w:pict></w:r></w:p>',
    "a watermark": '<w:p><w:r><w:pict><v:shape id="b"><v:textpath string="{}"/></v:shape>'
    "</w:pict></w:r></w:p>",
    "an equation": "<w:p><m:oMath><m:r><m:t>{}</m:t></m:r></m:oMath></w:p>",
    "a bookmark": '<w:p><w:bookmarkStart w:id="1" w:name="{}"/><w:bookmarkEnd w:id="1"/></w:p>',
    "a table's description": '<w:tbl><w:tblPr><w:tblDescription w:val="{}"/></w:tblPr></w:tbl>',
    # Below, places nobody had listed.
    "an element nobody knows": '<w:p><x:p xmlns:x="urn:x">{}</x:p></w:p>',
    "an attribute nobody knows": '<w:p><x:p xmlns:x="urn:x" x:a="{}"/></w:p>',
    "an attribute of markup": '<w:p><w:pPr><w:jc w:val="{}"/></w:pPr></w:p>',
    "a text between elements": "<w:p>{}</w:p>",
    "a text after an element": "<w:p><w:r/>{}</w:p>",
    "a run outside a paragraph": "<w:r><w:t>{}</w:t></w:r>",
    "an XML comment": "<w:p><!-- {} --></w:p>",
    "a processing instruction": "<w:p><?x {}?></w:p>",
}
PARTS = {
    "word/diagrams/data1.xml": (
        f"{TYPE}.drawingml.diagramData+xml",
        "diagramData",
        f'<dgm:dataModel xmlns:dgm="{DRAWING}/diagram" xmlns:a="{DRAWING}/main"><dgm:t><a:p><a:r>'
        "<a:t>{}</a:t></a:r></a:p></dgm:t></dgm:dataModel>",
    ),
    "word/charts/chart1.xml": (
        f"{TYPE}.drawingml.chart+xml",
        "chart",
        f'<c:chartSpace xmlns:c="{DRAWING}/chart"><c:strCache><c:pt idx="0"><c:v>{{}}</c:v></c:pt>'
        "</c:strCache></c:chartSpace>",
    ),
    "word/embeddings/arkusz.xlsx": (f"{TYPE}.spreadsheetml.sheet", "package", "{}"),
    "word/activeX/activeX1.bin": ("application/vnd.ms-office.activeX", "control", "{}"),
    "word/media/obraz.svg": ("image/svg+xml", "image", "<svg><text>{}</text></svg>"),
    "word/nieznana.xml": ("application/xml", "nieznana", "<a>{}</a>"),
    "word/luzem.txt": ("text/plain", "", "{}"),
    "customXml/item7.xml": ("application/xml", "", '<k xmlns="urn:k" nr="{}"/>'),
    "docProps/custom.xml": (
        f"{TYPE}.custom-properties+xml",
        "",
        f'<Properties xmlns="{OFFICE}/custom-properties" xmlns:vt="{OFFICE}/docPropsVTypes">'
        '<property name="Nr"><vt:r8>{}</vt:r8></property></Properties>',
    ),
}
SETTINGS = {
    "a variable": '<w:docVars><w:docVar w:name="k" w:val="{}"/></w:docVars>',
    "a mail merge": '<w:mailMerge><w:query w:val="{}"/></w:mailMerge>',
}
DOCX_PLACES = [*BODY, *PARTS, *SETTINGS, "the template"]


@pytest.fixture(scope="module")
def docx_copy(tmp_path_factory, anonymizer):
    """The PESEL of every place, and the text of the file before and after."""
    folder = tmp_path_factory.mktemp("docx")
    numbers = {place: _pesel(at) for at, place in enumerate(DOCX_PLACES, 1)}

    def fill(places):
        return "".join(
            template.replace("{}", f"PESEL {numbers[place]}") for place, template in places.items()
        )

    source = _docx(
        folder / "miejsca.docx",
        body=fill(BODY),
        parts={
            name: text.replace("{{", "{").replace("}}", "}").replace("{}", numbers[name])
            for name, (_, _, text) in PARTS.items()
        },
        links="".join(
            _link(f"rId9{at}", link, name.removeprefix("word/"))
            for at, (name, (_, link, _)) in enumerate(PARTS.items())
            if link
        ),
        types="".join(_type(name, kind) for name, (kind, _, _) in PARTS.items()),
        settings=fill(SETTINGS),
        app=f"<Template>PESEL {numbers['the template']}</Template>",
    )
    target = folder / "kopia.docx"
    mask_file(source, target, anonymizer)
    return numbers, archive_text(source), archive_text(target), target


@pytest.mark.parametrize("place", DOCX_PLACES)
def test_no_place_of_a_document_reaches_the_copy_unmasked(docx_copy, place):
    numbers, before, after, _ = docx_copy
    assert numbers[place] in before
    assert numbers[place] not in after


def test_a_document_masked_everywhere_still_opens(docx_copy):
    from docx import Document

    *_, target = docx_copy
    assert Document(str(target)).paragraphs
    with zipfile.ZipFile(target) as archive:
        names = archive.namelist()
        types = archive.read("[Content_Types].xml").decode()
        links = archive.read("word/_rels/document.xml.rels").decode()
    for gone in ("arkusz.xlsx", "activeX1.bin", "obraz.svg", "luzem.txt", "thumbnail.jpeg"):
        assert not [name for name in names if name.endswith(gone)], gone
        assert gone not in types + links


def test_an_embedded_text_file_word_shows_is_refused(tmp_path, anonymizer):
    """altChunk: Word shows it as paragraphs, so leaving it out would lose a part of the text."""
    source = _docx(
        tmp_path / "a.docx",
        body='<w:altChunk r:id="rIdA"/>',
        parts={"word/a.html": f"<p>PESEL {PESEL}</p>"},
        links=_link("rIdA", "aFChunk", "a.html"),
        types=_type("word/a.html", "text/html"),
    )
    target = tmp_path / "kopia.docx"
    with pytest.raises(MaskingUnavailableError, match="altChunk") as caught:
        mask_file(source, target, anonymizer)
    assert PESEL not in str(caught.value)
    assert not target.exists()


def test_a_part_of_an_unknown_kind_is_refused_when_the_document_uses_it(tmp_path, anonymizer):
    source = _docx(
        tmp_path / "a.docx",
        parts={"word/a.dat": PESEL},
        links=_link("rIdA", "cos", "a.dat"),
        types=_type("word/a.dat", "application/octet-stream"),
    )
    with pytest.raises(MaskingUnavailableError, match="not read here"):
        mask_file(source, tmp_path / "kopia.docx", anonymizer)


def test_a_number_in_an_entity_of_a_dtd_is_refused(tmp_path, anonymizer):
    """The number stood in the DTD, which was copied with an empty mapping."""
    source = _docx(
        tmp_path / "a.docx",
        body="<w:p><w:r><w:t>&x;</w:t></w:r></w:p>",
        doctype=f"<!DOCTYPE w [<!ENTITY x '{PESEL}'>]>",
    )
    target = tmp_path / "kopia.docx"
    with pytest.raises(MaskingUnavailableError, match="DTD"):
        mask_file(source, target, anonymizer)
    assert not target.exists()


def test_two_parts_of_one_name_are_refused(tmp_path, anonymizer):
    """Only one of them is read; both would be written."""
    from polanon.docs import UnsupportedFileError

    source = _docx(tmp_path / "a.docx")
    with zipfile.ZipFile(source, "a") as archive:
        archive.writestr("word/Document.xml", f"<a>{PESEL}</a>")
    with pytest.raises(UnsupportedFileError, match="unreadable"):
        mask_file(source, tmp_path / "kopia.docx", anonymizer)


def test_a_date_picker_and_an_editor_s_login_do_not_stay(tmp_path, anonymizer):
    source = _docx(
        tmp_path / "a.docx",
        body='<w:sdt><w:sdtPr><w:date w:fullDate="1985-03-12T00:00:00Z"/></w:sdtPr><w:sdtContent>'
        f"<w:p>{_run('Data urodzenia: 12.03.1985')}</w:p></w:sdtContent></w:sdt>"
        '<w:p><w:permStart w:id="1" w:ed="FIRMA\\jkowalski"/><w:permEnd w:id="1"/></w:p>',
    )
    target = tmp_path / "kopia.docx"
    mask_file(source, target, anonymizer)
    text = archive_text(target)
    assert "<w:date/>" in text
    assert "1985" not in text
    assert "jkowalski" not in text


def test_a_style_named_after_a_person_loses_the_id_made_of_the_name(tmp_path, anonymizer):
    """The name is read, and of the rest of the markup, fonts, ids and colours, nothing is."""
    from docx import Document
    from docx.enum.style import WD_STYLE_TYPE

    document = Document()
    style = document.styles.add_style("Pismo Jan Kowalski", WD_STYLE_TYPE.PARAGRAPH)
    document.add_paragraph("Pan Jan Kowalski", style=style)
    document.core_properties.comments = ""
    source, target = tmp_path / "a.docx", tmp_path / "kopia.docx"
    document.save(str(source))
    result = mask_file(source, target, anonymizer)
    read = set(result.original.split("\n"))
    assert read == {"Pan Jan Kowalski", "/APA.XSL", "APA", "Pismo Jan Kowalski"}
    assert "Kowalski" not in archive_text(target)
    assert Document(str(target)).paragraphs[0].style.name == "Pismo <OSOBA_1>"


def test_a_masked_number_leaves_the_numbers_of_a_chart_and_a_binary_property_goes(
    tmp_path, anonymizer
):
    """A token is no number, and no rule reads the bytes of a property."""
    chart = (
        f'<c:chartSpace xmlns:c="{DRAWING}/chart"><c:numCache>'
        f'<c:pt idx="0"><c:v>{PESEL}</c:v></c:pt>'
        '<c:pt idx="1"><c:v>12.5</c:v></c:pt></c:numCache></c:chartSpace>'
    )
    properties = (
        f'<Properties xmlns="{OFFICE}/custom-properties" xmlns:vt="{OFFICE}/docPropsVTypes">'
        '<property name="_PID_HLINKS"><vt:blob>UEVTRUw=</vt:blob></property></Properties>'
    )
    source = _docx(
        tmp_path / "a.docx",
        parts={"word/charts/chart1.xml": chart, "docProps/custom.xml": properties},
        links=_link("rIdC", "chart", "charts/chart1.xml"),
        types=_type("word/charts/chart1.xml", f"{TYPE}.drawingml.chart+xml")
        + _type("docProps/custom.xml", f"{TYPE}.custom-properties+xml"),
    )
    target = tmp_path / "kopia.docx"
    mask_file(source, target, anonymizer)
    with zipfile.ZipFile(target) as archive:
        drawn = archive.read("word/charts/chart1.xml").decode()
        kept = archive.read("docProps/custom.xml").decode()
    assert '<c:numCache><c:pt idx="1"><c:v>12.5</c:v></c:pt></c:numCache>' in drawn
    assert "UEVTRUw" not in kept


# --- workbooks ---


XLSX_PLACES = [
    "drop-down: items", "drop-down: hint", "drop-down: error", "drop-down: number",
    "conditional format", "filter", "scenario: user", "scenario: comment", "scenario: value",
    "name: constant", "name: comment", "chart sheet: title", "chart sheet: copy", "linked: copy",
    "linked: path", "property: number", "identifier", "sheet title", "formula: number",
    "number format", "cell style", "table: total", "theme", "macro", "control", "ribbon",
]  # fmt: skip


@pytest.fixture(scope="module")
def workbook_copy(tmp_path_factory, anonymizer):
    """An .xlsm with a PESEL in every place, before and after."""
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.chart.data_source import StrData, StrVal
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.packaging.custom import IntProperty
    from openpyxl.packaging.relationship import Relationship
    from openpyxl.styles import NamedStyle
    from openpyxl.workbook.defined_name import DefinedName
    from openpyxl.workbook.external_link.external import (
        ExternalBook,
        ExternalCell,
        ExternalLink,
        ExternalRow,
        ExternalSheetData,
        ExternalSheetDataSet,
        ExternalSheetNames,
    )
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.worksheet.scenario import InputCells, Scenario, ScenarioList
    from openpyxl.worksheet.table import Table

    numbers = {place: _pesel(at) for at, place in enumerate(XLSX_PLACES, 1)}
    p = {place: f"PESEL {number}" for place, number in numbers.items()}
    book = Workbook()
    sheet = book.active
    for row in (["Klient", "Kwota"], ["a", 1], ["b", 2]):
        sheet.append(row)
    items = DataValidation(type="list", formula1=f'"{p["drop-down: items"]},inne"')
    items.prompt, items.error = p["drop-down: hint"], p["drop-down: error"]
    whole = DataValidation(type="whole", operator="equal", formula1=numbers["drop-down: number"])
    for rule, cell in ((items, "D1"), (whole, "D2")):
        rule.add(cell)
        sheet.add_data_validation(rule)
    condition = FormulaRule(formula=[f'$A1="{p["conditional format"]}"'])
    sheet.conditional_formatting.add("A1:A9", condition)
    sheet.auto_filter.ref = "A1:B3"
    sheet.auto_filter.add_filter_column(0, [p["filter"]])
    scenario = Scenario(
        name="S",
        user=p["scenario: user"],
        comment=p["scenario: comment"],
        inputCells=[InputCells(r="A1", val=p["scenario: value"])],
    )
    sheet.scenarios = ScenarioList(scenario=[scenario])
    constant = f'"{p["name: constant"]}"'
    book.defined_names["Staly"] = DefinedName(
        "Staly", attr_text=constant, comment=p["name: comment"]
    )
    chart = BarChart()
    chart.title = p["chart sheet: title"]
    chart.add_data(Reference(sheet, min_col=2, min_row=1, max_row=3), titles_from_data=True)
    copied = StrData(ptCount=1, pt=[StrVal(idx=0, v=p["chart sheet: copy"])])
    chart.series[0].tx.strRef.strCache = copied
    book.create_chartsheet("Wykres").add_chart(chart)
    cells = [ExternalRow(r=1, cell=[ExternalCell(r="A1", t="str", v=p["linked: copy"])])]
    link = ExternalLink(
        externalBook=ExternalBook(
            sheetNames=ExternalSheetNames(sheetName=["Arkusz1"]),
            sheetDataSet=ExternalSheetDataSet(sheetData=[ExternalSheetData(sheetId=0, row=cells)]),
            id="rId1",
        )
    )
    path = f"file:///C:/{numbers['linked: path']}.xlsx"
    link.file_link = Relationship(
        type="externalLinkPath", Target=path, TargetMode="External", Id="rId1"
    )
    book._external_links.append(link)
    number = int(numbers["property: number"])
    book.custom_doc_props.append(IntProperty(name="Nr", value=number))
    book.properties.identifier = p["identifier"]
    other = book.create_sheet(p["sheet title"])
    other["A1"] = f"=IF(B4={numbers['formula: number']},1,0)"
    other["A2"] = 5
    other["A2"].number_format = f'0" {p["number format"]}"'
    other["A3"] = "x"
    other["A3"].style = NamedStyle(name=p["cell style"])
    other["C1"], other["C2"] = "Kolumna", 1
    table = Table(displayName="Tabela", ref="C1:C2")
    table._initialise_columns()
    table.tableColumns[0].name = "Kolumna"
    table.tableColumns[0].totalsRowLabel = p["table: total"]
    other.add_table(table)

    folder = tmp_path_factory.mktemp("xlsm")
    source, target = folder / "miejsca.xlsm", folder / "kopia.xlsm"
    book.save(str(source))
    _rewrite(
        source,
        {
            "[Content_Types].xml": lambda x: x.replace(
                f"{TYPE}.spreadsheetml.sheet.main+xml",
                "application/vnd.ms-excel.sheet.macroEnabled.main+xml",
            ),
            "xl/theme/theme1.xml": lambda x: re.sub(
                r'(<a:theme [^>]*)name="[^"]*"', rf'\1name="{p["theme"]}"', x
            ),
        },
        {
            "xl/vbaProject.bin": p["macro"],
            "xl/ctrlProps/ctrlProp1.xml": f'<formControlPr altText="{p["control"]}"/>',
            "customUI/customUI.xml": f'<customUI label="{p["ribbon"]}"/>',
        },
    )
    mask_file(source, target, anonymizer)
    return numbers, archive_text(source), archive_text(target), target


@pytest.mark.parametrize("place", XLSX_PLACES)
def test_no_place_of_a_workbook_reaches_the_copy_unmasked(workbook_copy, place):
    numbers, before, after, _ = workbook_copy
    assert numbers[place] in before
    assert numbers[place] not in after


def test_a_workbook_masked_everywhere_still_opens(workbook_copy):
    from openpyxl import load_workbook

    *_, target = workbook_copy
    book = load_workbook(target)
    assert len(book.sheetnames) == 3
    other = book.worksheets[1]
    assert re.fullmatch(r'=IF\(B4="<PESEL_\d+>",1,0\)', other["A1"].value)
    # Excel opens no .xlsm that calls itself an .xlsx.
    with zipfile.ZipFile(target) as archive:
        assert b"macroEnabled.main+xml" in archive.read("[Content_Types].xml")


def test_leaving_the_macros_out_is_said_in_the_log(tmp_path, anonymizer, caplog):
    from openpyxl import Workbook

    source = tmp_path / "makra.xlsm"
    Workbook().save(str(source))
    mask_file(source, tmp_path / "bez.xlsm", anonymizer)
    assert not caplog.records
    _rewrite(source, parts={"xl/vbaProject.bin": PESEL})
    mask_file(source, tmp_path / "kopia.xlsm", anonymizer)
    assert ["without its macros" in record.message for record in caplog.records] == [True]


def test_formulas_follow_the_masked_names_of_sheets_columns_and_cells(tmp_path, anonymizer):
    """A sheet, a table and a cell are named in formulas, which must find them under new names."""
    from openpyxl import Workbook, load_workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.workbook.defined_name import DefinedName
    from openpyxl.worksheet.hyperlink import Hyperlink
    from openpyxl.worksheet.table import Table

    book = Workbook()
    people = book.active
    people.title = "Jan Kowalski"
    people.append(["Jan Kowalski", "Kwota"])
    people.append([1, 2])
    people.add_table(Table(displayName="T_Jan_Kowalski", ref="A1:B2"))
    people.print_area = "A1:B2"
    sums = book.create_sheet("Suma")
    formulas = {
        "=SUM('Jan Kowalski'!A2:B2)": "=SUM('<OSOBA_1>'!A2:B2)",
        "=SUM(T_Jan_Kowalski[Jan Kowalski])": "=SUM(T_OSOBA_1[[<OSOBA_1>]])",
        "=SUM(T_Jan_Kowalski[[#All],[Jan Kowalski]])": "=SUM(T_OSOBA_1[[#All],[<OSOBA_1>]])",
        "=Kwota_Jan_Kowalski*2": "=Kwota_OSOBA_1*2",
        "=SUM('Jan Kowalski:Suma'!A1)": "=SUM('<OSOBA_1>:Suma'!A1)",
        "=INDIRECT(\"'Jan Kowalski'!A2\")": "=INDIRECT(\"'<OSOBA_1>'!A2\")",
        # The sheet was deleted, and Excel had not written #REF! over its name yet.
        "='PESEL 50810112354'!A1": "='PESEL <PESEL_1>'!A1",
    }
    for row, formula in enumerate(formulas, 1):
        sums.cell(row, 1, formula)
    sums["B1"] = "idź"
    sums["B1"].hyperlink = Hyperlink(ref="B1", location="'Jan Kowalski'!A1")
    book.defined_names["Kwota_Jan_Kowalski"] = DefinedName(
        "Kwota_Jan_Kowalski", attr_text="'Jan Kowalski'!$B$2"
    )
    chart = BarChart()
    chart.add_data(Reference(people, min_col=1, min_row=1, max_row=2), titles_from_data=True)
    sums.add_chart(chart, "D1")
    source, target = tmp_path / "a.xlsx", tmp_path / "kopia.xlsx"
    book.save(str(source))

    mask_file(source, target, anonymizer)

    assert "Kowalski" not in archive_text(target)
    copy = load_workbook(target)
    assert copy.sheetnames == ["<OSOBA_1>", "Suma"]
    assert [copy["Suma"].cell(row, 1).value for row in range(1, len(formulas) + 1)] == list(
        formulas.values()
    )
    assert copy["Suma"]["B1"].hyperlink.location == "'<OSOBA_1>'!A1"
    assert copy.defined_names["Kwota_OSOBA_1"].attr_text == "'<OSOBA_1>'!$B$2"
    assert copy["<OSOBA_1>"].print_area == "'<OSOBA_1>'!$A$1:$B$2"
    assert copy["Suma"]._charts[0].series[0].val.numRef.f == "'<OSOBA_1>'!$A$2"
    assert copy["<OSOBA_1>"].tables["T_OSOBA_1"].tableColumns[0].name == "<OSOBA_1>"


def test_two_columns_and_two_sheets_masked_alike_keep_names_apart(tmp_path, anonymizer):
    """Excel opens neither a table with two columns of one name nor two sheets of one title."""
    from openpyxl import Workbook, load_workbook
    from openpyxl.worksheet.table import Table

    book = Workbook()
    book.active.title = "Jan Kowalski"
    book.active.append(["Jan Kowalski", "JAN KOWALSKI "])
    book.active.append([1, 2])
    book.active.add_table(Table(displayName="T", ref="A1:B2"))
    book.create_sheet("JAN  KOWALSKI")["A1"] = "x"
    source, target = tmp_path / "a.xlsx", tmp_path / "kopia.xlsx"
    book.save(str(source))
    mask_file(source, target, anonymizer)
    copy = load_workbook(target)
    assert "kowalski" not in archive_text(target).lower()
    assert len({title.lower() for title in copy.sheetnames}) == 2
    sheet = copy.worksheets[0]
    names = [column.name for column in sheet.tables["T"].tableColumns]
    assert len({name.lower() for name in names}) == 2
    assert names == [sheet["A1"].value, sheet["B1"].value]


def test_a_filter_by_date_and_hints_too_long_for_excel_are_left_out(tmp_path, anonymizer):
    from openpyxl import Workbook, load_workbook
    from openpyxl.packaging.custom import DateTimeProperty
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.worksheet.filters import DateGroupItem, FilterColumn, Filters

    book = Workbook()
    sheet = book.active
    sheet.append(["Data urodzenia"])
    sheet.append([datetime.date(1985, 3, 12)])
    sheet.auto_filter.ref = "A1:A2"
    day = DateGroupItem(year=1985, month=3, day=12, dateTimeGrouping="day")
    sheet.auto_filter.filterColumn = [FilterColumn(colId=0, filters=Filters(dateGroupItem=[day]))]
    hint = DataValidation(type="list", formula1='"tak,nie"', promptTitle="Adam Lis, Jan Lis i in.")
    hint.add("B1")
    sheet.add_data_validation(hint)
    born = DateTimeProperty(name="Data urodzenia", value=datetime.datetime(1985, 3, 12))
    book.custom_doc_props.append(born)
    source, target = tmp_path / "a.xlsx", tmp_path / "kopia.xlsx"
    book.save(str(source))
    mask_file(source, target, anonymizer)
    text = archive_text(target)
    assert "1985" not in text
    copy = load_workbook(target)
    assert not copy.active.auto_filter.filterColumn
    rule = copy.active.data_validations.dataValidation[0]
    assert rule.formula1 == '"tak,nie"'
    assert len(rule.promptTitle or "") <= 32


def test_the_sheets_of_a_linked_workbook_and_array_formulas_follow_too(tmp_path, anonymizer):
    from openpyxl import Workbook, load_workbook
    from openpyxl.packaging.relationship import Relationship
    from openpyxl.workbook.external_link.external import (
        ExternalBook,
        ExternalDefinedName,
        ExternalLink,
        ExternalSheetNames,
    )
    from openpyxl.worksheet.formula import ArrayFormula
    from openpyxl.worksheet.hyperlink import Hyperlink

    book = Workbook()
    sheet = book.active
    sheet.title = "Jan Kowalski"
    sheet["A1"] = "='[1]Anna Nowak'!A1+[1]!Stawka_Jan_Kowalski"
    sheet["B1"] = ArrayFormula("B1:B2", "='Jan Kowalski'!C1:C2")
    sheet["D1"] = "idź"
    sheet["D1"].hyperlink = Hyperlink(ref="D1", location=f"PESEL {PESEL}")
    outside = ExternalBook(
        sheetNames=ExternalSheetNames(sheetName=["Anna Nowak"]),
        definedNames=[ExternalDefinedName("Stawka_Jan_Kowalski", "='Anna Nowak'!$A$1")],
        id="rId1",
    )
    link = ExternalLink(externalBook=outside)
    link.file_link = Relationship(
        type="externalLinkPath", Target="Kowalski.xlsx", TargetMode="External", Id="rId1"
    )
    book._external_links.append(link)
    source, target = tmp_path / "a.xlsx", tmp_path / "kopia.xlsx"
    book.save(str(source))
    mapping = mask_file(source, target, anonymizer).mapping
    text = archive_text(target)
    assert "Kowalski" not in text
    assert "Nowak" not in text
    assert PESEL not in text
    copy = load_workbook(target)
    anna = next(token for token, value in mapping.items() if value == "Anna Nowak")
    jan = copy.sheetnames[0]
    assert copy.active["A1"].value == f"='[1]{anna}'!A1+[1]!Stawka_{jan.strip('<>')}"
    assert copy.active["B1"].value.text == f"='{jan}'!C1:C2"
    linked = copy._external_links[0]
    assert linked.externalBook.sheetNames.sheetName == [anna]
    assert linked.file_link.Target == "external1.xlsx"


def test_a_result_that_reads_a_masked_name_is_left_out(tmp_path, anonymizer):
    """=RIGHT(Numer,4) holds the end of a PESEL that only the name stands for."""
    from openpyxl import Workbook
    from openpyxl.workbook.defined_name import DefinedName

    book = Workbook()
    book.active["A1"] = "=RIGHT(Numer,4)"
    book.active["A2"] = "=1+1"
    book.defined_names["Numer"] = DefinedName("Numer", attr_text=PESEL)
    source, target = tmp_path / "a.xlsx", tmp_path / "kopia.xlsx"
    book.save(str(source))
    _rewrite(
        source,
        {
            "xl/worksheets/sheet1.xml": lambda x: (
                re.sub(r"(\(Numer,4\)</f>)<v ?(?:/>|></v>)", r"\1<v>2354</v>", x)
                .replace("1+1</f><v></v>", "1+1</f><v>2</v>")
                .replace("1+1</f><v/>", "1+1</f><v>2</v>")
            )
        },
    )
    assert "<v>2354</v>" in archive_text(source)
    mask_file(source, target, anonymizer)
    assert "2354" not in archive_text(target)
    assert "<v>2</v>" in archive_text(target)
