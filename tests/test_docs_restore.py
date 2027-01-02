"""The originals put back into masked copies of files: restore_file, and --restore with --out.

Each file is masked by mask_file first, then changed the way a model or a person changes one.
"""

import csv
import io
import json
import os
import re
import zipfile

import pytest

from polanon import Anonymizer, MaskingUnavailableError, default_guards
from polanon.__main__ import TOKENS_LEFT, main
from polanon.docs import (
    RESTORABLE_SUFFIXES,
    UNPACKS_TOO_LARGE,
    UNREADABLE,
    UNSUPPORTED,
    RestoredFile,
    UnsupportedFileError,
    extract_text,
    mask_file,
    restore_file,
)
from tests.docs_files import WORD, archive_text, docx_of, with_member

PESEL = "50810112354"
PHONE = "+48 601 234 567"
EMAIL = "jan.kowalski@example.com"
MAPPING = {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": PESEL}
PASSWORD = "zmyślone hasło do testu"


@pytest.fixture(scope="module")
def anonymizer():
    return Anonymizer(default_guards(with_ner=False))


def _run(text, properties=""):
    return f'<w:r>{properties}<w:t xml:space="preserve">{text}</w:t></w:r>'


def _paragraph(*runs):
    return f"<w:p>{''.join(runs)}</w:p>"


BOLD = "<w:rPr><w:b/></w:rPr>"
ITALIC = "<w:rPr><w:i/></w:rPr>"
TYPES = "application/vnd.openxmlformats-officedocument.wordprocessingml"


def _story(tag, body):
    return f'<w:{tag} xmlns:w="{WORD}">{body}</w:{tag}>'.encode()


def _contract(path):
    """A contract with a name in the body, a table, a header, a footnote, a comment and a box."""
    box = (
        "<w:r><w:pict><v:shape xmlns:v='urn:schemas-microsoft-com:vml'><v:textbox>"
        f"<w:txbxContent>{_paragraph(_run('Ramka: Jan Kowalski'))}</w:txbxContent>"
        "</v:textbox></v:shape></w:pict></w:r>"
    )
    cells = "".join(
        f"<w:tc>{_paragraph(_run(text))}</w:tc>" for text in ("Jan Kowalski", f"PESEL {PESEL}")
    )
    body = (
        _paragraph(_run("Umowę podpisał "), _run("Jan Kowalski", BOLD), _run(", dziś.", ITALIC))
        + f"<w:tbl><w:tr>{cells}</w:tr></w:tbl>"
        + _paragraph(_run("Zwrot dla Jana Kowalskiego."), box)
    )
    note = f'<w:footnote w:id="2">{_paragraph(_run("Przypis: Jan Kowalski"))}</w:footnote>'
    comment = (
        f'<w:comment w:id="1" w:author="A">{_paragraph(_run("Uwaga: Jan Kowalski"))}</w:comment>'
    )
    docx_of(
        path,
        body,
        {
            "word/header9.xml": (
                "header",
                f"{TYPES}.header+xml",
                _story("hdr", _paragraph(_run("Sprawa: Jan Kowalski"))),
            ),
            "word/footnotes.xml": (
                "footnotes",
                f"{TYPES}.footnotes+xml",
                _story("footnotes", note),
            ),
            "word/comments.xml": ("comments", f"{TYPES}.comments+xml", _story("comments", comment)),
        },
    )


def _rewrite(path, changes):
    """Replace text in the parts of an archive, as a program that edited the file would."""
    with zipfile.ZipFile(path) as archive:
        parts = {name: archive.read(name) for name in archive.namelist()}
    for name, old, new in changes:
        text = parts[name].decode("utf-8")
        assert old in text, old
        parts[name] = text.replace(old, new, 1).encode("utf-8")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in parts.items():
            archive.writestr(name, data)


def _part(path, name):
    with zipfile.ZipFile(path) as archive:
        return archive.read(name).decode("utf-8")


def _texts(xml):
    """The text of every paragraph of a part, a text box after the paragraph it is in."""
    from lxml import etree

    w = f"{{{WORD}}}"
    return [
        "".join(t.text or "" for t in p.iter(w + "t") if next(t.iterancestors(w + "p")) is p)
        for p in etree.fromstring(xml.encode()).iter(w + "p")
    ]


DOCUMENT = "word/document.xml"


# --- a DOCX file ---


def test_an_unedited_docx_comes_back_as_it_was(tmp_path, anonymizer):
    pytest.importorskip("docx")
    source, copy, back = (tmp_path / name for name in ("a.docx", "b.docx", "c.docx"))
    _contract(source)
    result = mask_file(source, copy, anonymizer)
    assert "Kowalsk" not in archive_text(copy)
    done = restore_file(copy, back, result.mapping)
    assert done == RestoredFile(restored=8, unknown_tokens=[])
    for part in (DOCUMENT, "word/header9.xml", "word/footnotes.xml", "word/comments.xml"):
        assert _texts(_part(back, part)) == _texts(_part(source, part))
    assert extract_text(back) == extract_text(source)


def test_a_docx_a_model_edited_is_restored_in_every_part(tmp_path, anonymizer):
    pytest.importorskip("docx")
    source, copy, back = (tmp_path / name for name in ("a.docx", "b.docx", "c.docx"))
    _contract(source)
    mapping = mask_file(source, copy, anonymizer).mapping
    split = _run("Z &lt;OSO", ITALIC) + _run("BA_1:narzę", BOLD) + _run("dnik&gt; ustalono.")
    _rewrite(
        copy,
        [
            (DOCUMENT, "Umowę podpisał ", "Niniejszą umowę podpisał wczoraj "),
            (DOCUMENT, "Zwrot dla &lt;OSOBA_1:dopełniacz&gt;.", "Zwrot."),
            # The token moved into a paragraph of its own, in another case and across three runs.
            (DOCUMENT, "<w:tbl>", _paragraph(split) + "<w:tbl>"),
            (
                DOCUMENT,
                "PESEL &lt;PESEL_1&gt;",
                "PESEL: &lt;PESEL_1&gt; (&lt;OSOBA_1:nazwisko&gt;)",
            ),
            ("word/header9.xml", "&lt;OSOBA_1&gt;", "&lt;OSOBA_1:celownik&gt;"),
            ("word/footnotes.xml", "&lt;OSOBA_1&gt;", "&lt;OSOBA_1:nazwisko:celownik&gt;"),
        ],
    )
    done = restore_file(copy, back, mapping)
    assert done.unknown_tokens == []
    body = _part(back, DOCUMENT)
    assert _texts(body) == [
        "Niniejszą umowę podpisał wczoraj Jan Kowalski, dziś.",
        "Z Janem Kowalskim ustalono.",
        "Jan Kowalski",
        f"PESEL: {PESEL} (Kowalski)",
        "Zwrot.",
        "Ramka: Jan Kowalski",
    ]
    assert _texts(_part(back, "word/header9.xml")) == ["Sprawa: Janowi Kowalskiemu"]
    assert _texts(_part(back, "word/footnotes.xml")) == ["Przypis: Kowalskiemu"]
    assert _texts(_part(back, "word/comments.xml")) == ["Uwaga: Jan Kowalski"]
    # The value stands in the first run, and no run lost its formatting.
    runs = re.findall(r"<w:r>(<w:rPr>.*?</w:rPr>)?<w:t[^>]*>([^<]*)</w:t></w:r>|<w:t[^>]*/>", body)
    assert (ITALIC, "Z Janem Kowalskim") in runs
    assert (BOLD, "Jan Kowalski") in runs
    assert (ITALIC, ", dziś.") in runs
    assert body.count("<w:b/>") == _part(copy, DOCUMENT).count("<w:b/>")
    assert body.count("<w:i/>") == _part(copy, DOCUMENT).count("<w:i/>")


def test_the_tokens_left_in_a_docx_are_named_and_stay(tmp_path):
    pytest.importorskip("docx")
    copy, back = tmp_path / "b.docx", tmp_path / "c.docx"
    docx_of(
        copy,
        _paragraph(_run("&lt;OSOBA_1&gt;, &lt;OSOBA_7&gt;, &lt;PERSON_1&gt; i [OSOBA_1]"))
        + _paragraph(_run("nr &lt;PESEL_50810112354&gt;")),
    )
    done = restore_file(copy, back, MAPPING)
    assert done.restored == 1
    assert done.unknown_tokens == ["<OSOBA_7>", "<PERSON_1>", "<PESEL_…>", "[OSOBA_1]"]
    assert "Kowalski" not in repr(done)
    assert _texts(_part(back, DOCUMENT))[0] == "Jan Kowalski, <OSOBA_7>, <PERSON_1> i [OSOBA_1]"


def test_a_stable_token_is_restored_in_a_docx(tmp_path):
    pytest.importorskip("docx")
    copy, back = tmp_path / "b.docx", tmp_path / "c.docx"
    docx_of(copy, _paragraph(_run("Dla &lt;OSOBA_4821930"), _run("47556:dopełniacz&gt;")))
    done = restore_file(copy, back, {"<OSOBA_482193047556>": "Anna Nowak"})
    assert done == RestoredFile(1, [])
    assert _texts(_part(back, DOCUMENT)) == ["Dla Anny Nowak"]


def test_the_address_of_a_link_and_the_properties_come_back(tmp_path, anonymizer):
    pytest.importorskip("docx")
    from docx import Document
    from docx.opc.constants import RELATIONSHIP_TYPE

    source, copy, back = (tmp_path / name for name in ("a.docx", "b.docx", "c.docx"))
    document = Document()
    document.add_paragraph(f"Pisz na {EMAIL}")
    document.core_properties.title = "Umowa: Jan Kowalski"
    address = f"mailto:{EMAIL}?subject=Pismo"
    document.part.relate_to(address, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    document.save(str(source))
    mapping = mask_file(source, copy, anonymizer).mapping
    assert "mailto:%3CEMAIL_1%3E" in archive_text(copy)
    assert restore_file(copy, back, mapping).unknown_tokens == []
    assert f'Target="{address}"' in archive_text(back)
    assert Document(str(back)).core_properties.title == "Umowa: Jan Kowalski"


def test_who_edited_a_docx_and_what_was_put_in_it_stay(tmp_path):
    """Masking clears authors and leaves embedded files out; restoring has no reason to."""
    pytest.importorskip("docx")
    copy, back = tmp_path / "b.docx", tmp_path / "c.docx"
    inserted = f'<w:ins w:id="5" w:author="Recenzent">{_run("&lt;OSOBA_1&gt;")}</w:ins>'
    docx_of(
        copy,
        f"<w:p>{inserted}</w:p>",
        {"word/embeddings/a.bin": ("package", "application/octet-stream", b"\x01\x02")},
    )
    restore_file(copy, back, MAPPING)
    assert 'w:author="Recenzent"' in _part(back, DOCUMENT)
    assert "word/embeddings/a.bin" in zipfile.ZipFile(back).namelist()


def test_a_value_xml_cannot_hold_is_written_without_what_it_cannot(tmp_path):
    pytest.importorskip("docx")
    copy, back = tmp_path / "b.docx", tmp_path / "c.docx"
    docx_of(copy, _paragraph(_run("&lt;ADRES_1&gt;")))
    restore_file(copy, back, {"<ADRES_1>": "ul. Długa 5\n00-950\x0c Warszawa & <Praga>"})
    assert _texts(_part(back, DOCUMENT)) == ["ul. Długa 5 00-950 Warszawa & <Praga>"]


# --- a workbook ---


def _clients(path):
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.worksheet.table import Table

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Jan Kowalski"
    sheet.append(["Klient", "PESEL", "Telefon"])
    sheet.append(["Jan Kowalski", int(PESEL), PHONE])
    sheet["A4"] = '=IF(B2=1,"Jan Kowalski ""x""","")'
    sheet["A5"] = "='Jan Kowalski'!A2"
    sheet["D2"] = "poczta"
    sheet["D2"].hyperlink = f"mailto:{EMAIL}"
    sheet["D2"].comment = Comment("Dla Jana Kowalskiego", "Ktoś")
    other = workbook.create_sheet("Tabela")
    other.append(["Jan Kowalski", "b"])
    other.append(["1", "2"])
    other.add_table(Table(displayName="Lista", ref="A1:B2"))
    other["D1"] = "=SUM(Lista[Jan Kowalski])"
    workbook.save(str(path))


def _cells(path):
    from openpyxl import load_workbook

    return {
        (sheet.title, cell.coordinate): cell.value
        for sheet in load_workbook(str(path))
        for row in sheet.iter_rows()
        for cell in row
        if cell.value is not None
    }


def test_a_workbook_comes_back_with_its_sheets_formulas_and_links(tmp_path, anonymizer):
    openpyxl = pytest.importorskip("openpyxl")
    source, copy, back = (tmp_path / name for name in ("a.xlsx", "b.xlsx", "c.xlsx"))
    _clients(source)
    result = mask_file(source, copy, anonymizer)
    assert "Kowalsk" not in archive_text(copy)
    assert restore_file(copy, back, result.mapping).unknown_tokens == []
    wanted = _cells(source)
    wanted["Jan Kowalski", "B2"] = PESEL  # a number that was masked stays a text
    wanted["Tabela", "D1"] = "=SUM(Lista[[Jan Kowalski]])"  # the same column, in brackets
    assert _cells(back) == wanted
    sheet = openpyxl.load_workbook(str(back))["Jan Kowalski"]
    assert sheet["D2"].hyperlink.target == f"mailto:{EMAIL}"
    assert sheet["D2"].comment.text == "Dla Jana Kowalskiego"


def test_a_restored_cell_is_never_a_formula(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    copy, back = tmp_path / "b.xlsx", tmp_path / "c.xlsx"
    values = {"<SEKRET_1>": '=HYPERLINK("http://example.com")', "<TELEFON_1>": PHONE}
    values |= {"<INNE_1>": "@nowak", "<INNE_2>": "-5+3"}
    workbook = openpyxl.Workbook()
    workbook.active.append([*values, 'x"'])
    workbook.active["A3"] = '="<SEKRET_1>"&A1'
    workbook.save(str(copy))
    assert restore_file(copy, back, values) == RestoredFile(5, [])
    sheet = openpyxl.load_workbook(str(back)).active
    for cell, value in zip(sheet[1], values.values(), strict=False):
        assert (cell.value, cell.data_type, cell.quotePrefix) == (value, "s", True)
    # In the quotes of a formula its own quotes are doubled, so it cannot end the text there.
    assert sheet["A3"].value == '="=HYPERLINK(""http://example.com"")"&A1'


def test_the_result_of_a_formula_over_a_restored_cell_is_not_kept(tmp_path):
    """=LEFT(A1,3) came to "<OS" in the copy."""
    openpyxl = pytest.importorskip("openpyxl")
    from tests.docs_files import workbook_of

    copy, back = tmp_path / "b.xlsx", tmp_path / "c.xlsx"
    workbook_of(
        copy,
        '<row r="1"><c r="A1" t="inlineStr"><is><t>&lt;OSOBA_1&gt;</t></is></c>'
        '<c r="B1" t="str"><f>LEFT(A1,3)</f><v>&lt;OS</v></c>'
        '<c r="C1"><f>1+1</f><v>2</v></c></row>',
    )
    restore_file(copy, back, MAPPING)
    sheet = openpyxl.load_workbook(str(back), data_only=True).active
    assert [cell.value for cell in sheet[1]] == ["Jan Kowalski", None, 2]


def test_a_pivot_table_somebody_added_is_restored_with_its_copies(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    from openpyxl.pivot import cache, record, table
    from openpyxl.pivot.fields import Text

    copy, back = tmp_path / "b.xlsx", tmp_path / "c.xlsx"
    workbook = openpyxl.Workbook()
    for value in ("Klient", "<OSOBA_1>"):
        workbook.active.append([value])
    shared = cache.SharedItems(_fields=[Text(v="<OSOBA_1>")])
    area = cache.WorksheetSource(ref="A1:A2", sheet="Sheet")
    source = cache.CacheDefinition(
        cacheSource=cache.CacheSource(type="worksheet", worksheetSource=area),
        cacheFields=[cache.CacheField(name="Klient", sharedItems=shared)],
        id="rId1",
    )
    source.records = record.RecordList(r=[record.Record(_fields=[Text(v="<OSOBA_1>")])])
    place = table.Location(ref="D1:E3", firstHeaderRow=1, firstDataRow=1, firstDataCol=1)
    pivot = table.TableDefinition(name="P", cacheId=1, dataCaption="V", location=place)
    pivot.cache = source
    workbook.active.add_pivot(pivot)
    workbook.save(str(copy))
    assert restore_file(copy, back, MAPPING) == RestoredFile(3, [])
    assert "OSOBA_1" not in archive_text(back)
    assert len(openpyxl.load_workbook(str(back)).active._pivots) == 1


def test_the_name_of_a_cell_stays_and_is_reported(tmp_path, anonymizer):
    openpyxl = pytest.importorskip("openpyxl")
    from openpyxl.workbook.defined_name import DefinedName

    source, copy, back = (tmp_path / name for name in ("a.xlsx", "b.xlsx", "c.xlsx"))
    workbook = openpyxl.Workbook()
    workbook.active["A1"] = "Jan Kowalski"
    name = DefinedName("Jan_Kowalski", attr_text="Sheet!$A$1")
    workbook.defined_names["Jan_Kowalski"] = name
    workbook.save(str(source))
    mapping = mask_file(source, copy, anonymizer).mapping
    assert restore_file(copy, back, mapping).unknown_tokens == ["OSOBA_1"]


# --- text, CSV and JSON ---


@pytest.mark.parametrize("suffix", [".txt", ".md", ".log"])
def test_a_text_file_comes_back_byte_for_byte(tmp_path, anonymizer, suffix):
    source, copy, back = (tmp_path / f"{name}{suffix}" for name in "abc")
    text = f"Dla Jana Kowalskiego.\r\nPESEL {PESEL}\n\nKowalskiemu też.\n"
    source.write_bytes(text.encode())
    mapping = mask_file(source, copy, anonymizer).mapping
    assert restore_file(copy, back, mapping).unknown_tokens == []
    assert back.read_bytes() == source.read_bytes()


@pytest.mark.parametrize(("suffix", "mark"), [(".csv", ";"), (".tsv", "\t")])
def test_a_table_comes_back_byte_for_byte(tmp_path, anonymizer, suffix, mark):
    source, copy, back = (tmp_path / f"{name}{suffix}" for name in "abc")
    rows = [["Klient", "PESEL", "tel."], ["Jan Kowalski", PESEL, PHONE]]
    source.write_bytes("".join(mark.join(row) + "\r\n" for row in rows).encode())
    mapping = mask_file(source, copy, anonymizer).mapping
    assert PHONE.encode() not in copy.read_bytes()
    restore_file(copy, back, mapping)
    assert back.read_bytes() == source.read_bytes()


def test_a_value_keeps_to_its_cell_of_a_csv_and_a_formula_is_warned_of(tmp_path, caplog):
    copy, back = tmp_path / "b.csv", tmp_path / "c.csv"
    copy.write_text("a;b;c\n<FIRMA_1>;<SEKRET_1>;<TELEFON_1>\n", encoding="utf-8")
    values = {"<FIRMA_1>": 'Zielony "Dom"; sp. z o.o.', "<SEKRET_1>": "=1+A1"}
    restore_file(copy, back, values | {"<TELEFON_1>": PHONE})
    rows = list(csv.reader(io.StringIO(back.read_text(encoding="utf-8")), delimiter=";"))
    assert rows[1] == [*values.values(), PHONE]
    assert "1 restored cells of the CSV file start as a formula" in caplog.text
    assert "=1+A1" not in caplog.text


def test_a_json_file_comes_back_as_it_was_but_for_its_numbers(tmp_path, anonymizer):
    source, copy, back = (tmp_path / f"{name}.json" for name in "abc")
    records = (
        '{"klient": "Jan Kowalski", "pesel": "50810112354", "kwota": 120}\n'
        '{"opis": "Zwrot dla Jana Kowalskiego \\"pilne\\"", "pesel": 50810112354}\n'
    )
    source.write_bytes(records.encode())
    mapping = mask_file(source, copy, anonymizer).mapping
    assert b"Kowalsk" not in copy.read_bytes()
    restore_file(copy, back, mapping)
    wanted = records.replace('"pesel": 50810112354', '"pesel": "50810112354"')
    assert back.read_bytes().decode() == wanted


def test_a_value_from_another_file_leaves_json_valid(tmp_path):
    copy, back = tmp_path / "b.json", tmp_path / "c.json"
    copy.write_text('{"<OSOBA_1>": ["<FIRMA_1>", "x\\n<ADRES_1>"]}', encoding="utf-8")
    values = {"<FIRMA_1>": 'Zielony "Dom" sp. z o.o.', "<ADRES_1>": "ul. Długa 5\n00-950 Warszawa"}
    restore_file(copy, back, MAPPING | values)
    assert json.loads(back.read_text(encoding="utf-8")) == {
        "Jan Kowalski": [values["<FIRMA_1>"], "x\n" + values["<ADRES_1>"]]
    }


@pytest.mark.parametrize("escape_brackets", [False, True])
def test_a_token_json_escaped_is_read_as_one(tmp_path, escape_brackets):
    copy, back = tmp_path / "b.json", tmp_path / "c.json"
    text = json.dumps({"opis": 'Z <OSOBA_1:narzędnik> "ok" i <OSOBA_9>'})
    assert "\\u0119" in text
    if escape_brackets:
        text = text.replace("<", "\\u003c").replace(">", "\\u003e")
    copy.write_text(text, encoding="utf-8")
    assert restore_file(copy, back, MAPPING) == RestoredFile(1, ["<OSOBA_9>"])
    assert json.loads(back.read_text(encoding="utf-8")) == {
        "opis": 'Z Janem Kowalskim "ok" i <OSOBA_9>'
    }


def test_a_json_file_a_model_broke_is_restored_as_text(tmp_path):
    copy, back = tmp_path / "b.json", tmp_path / "c.json"
    copy.write_text('{"klient": "<OSOBA_1>",', encoding="utf-8")
    assert restore_file(copy, back, MAPPING).restored == 1
    assert back.read_text(encoding="utf-8") == '{"klient": "Jan Kowalski",'


# --- what is refused, and how the file is written ---


def _masked_text(tmp_path, name="b.txt", text="Dla <OSOBA_1:dopełniacz>"):
    copy = tmp_path / name
    copy.write_text(text, encoding="utf-8")
    return copy


@pytest.mark.skipif(os.name != "posix", reason="POSIX file modes")
def test_a_restored_file_is_its_owners_alone(tmp_path):
    pytest.importorskip("docx")
    docx_of(tmp_path / "b.docx", _paragraph(_run("&lt;OSOBA_1&gt;")))
    for copy in (_masked_text(tmp_path), tmp_path / "b.docx"):
        back = tmp_path / f"c{copy.suffix}"
        restore_file(copy, back, MAPPING)
        assert back.stat().st_mode & 0o777 == 0o600


def test_nothing_is_written_over(tmp_path):
    copy = _masked_text(tmp_path)
    original = tmp_path / "umowa.txt"
    original.write_text("oryginał", encoding="utf-8")
    with pytest.raises(FileExistsError) as caught:
        restore_file(copy, original, MAPPING)
    assert caught.value.filename == str(original)
    with pytest.raises(ValueError, match="over the file it is made from"):
        restore_file(copy, copy, MAPPING)
    assert original.read_text(encoding="utf-8") == "oryginał"
    assert "<OSOBA_1" in copy.read_text(encoding="utf-8")


def test_another_format_a_directory_and_a_pdf_are_refused(tmp_path):
    copy = _masked_text(tmp_path)
    with pytest.raises(ValueError, match=r"restored into a \.txt file"):
        restore_file(copy, tmp_path / "c.docx", MAPPING)
    (tmp_path / "d.txt").mkdir()
    with pytest.raises(ValueError, match="a directory"):
        restore_file(copy, tmp_path / "d.txt", MAPPING)
    with pytest.raises(FileNotFoundError):
        restore_file(copy, tmp_path / "brak" / "c.txt", MAPPING)
    (tmp_path / "b.pdf").write_bytes(b"%PDF-1.4")
    with pytest.raises(UnsupportedFileError, match=UNSUPPORTED):
        restore_file(tmp_path / "b.pdf", tmp_path / "c.pdf", MAPPING)
    assert ".pdf" not in RESTORABLE_SUFFIXES


def test_a_damaged_and_an_oversized_file_are_refused_and_leave_nothing(tmp_path):
    pytest.importorskip("docx")
    pytest.importorskip("openpyxl")
    large = tmp_path / "duzy.docx"
    docx_of(large, _paragraph(_run("x")))
    with_member(large, "word/other.xml", 70 * 1024 * 1024)
    for suffix in (".docx", ".xlsx"):
        (tmp_path / f"zly{suffix}").write_bytes(b"PK, but no archive")
    before = sorted(os.listdir(tmp_path))
    for name, reason in (
        ("duzy.docx", UNPACKS_TOO_LARGE),
        ("zly.docx", UNREADABLE),
        ("zly.xlsx", UNREADABLE),
    ):
        source = tmp_path / name
        with pytest.raises(UnsupportedFileError, match=reason) as caught:
            restore_file(source, tmp_path / f"c{source.suffix}", MAPPING)
        assert caught.value.filename == str(source)
    assert sorted(os.listdir(tmp_path)) == before


def test_a_docx_with_a_file_shown_as_text_is_refused(tmp_path):
    """Its tokens would be neither restored nor reported."""
    pytest.importorskip("docx")
    copy = tmp_path / "b.docx"
    chunk = {"word/a.htm": ("aFChunk", "text/html", b"<p>&lt;OSOBA_1&gt;</p>")}
    docx_of(copy, '<w:altChunk r:id="rId90"/>', chunk)
    with pytest.raises(MaskingUnavailableError, match="altChunk"):
        restore_file(copy, tmp_path / "c.docx", MAPPING)
    assert os.listdir(tmp_path) == ["b.docx"]


def test_a_write_that_fails_leaves_nothing(tmp_path, monkeypatch):
    copy = _masked_text(tmp_path)

    def refuse(*_):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(OSError, match="No space"):
        restore_file(copy, tmp_path / "c.txt", MAPPING)
    assert os.listdir(tmp_path) == ["b.txt"]


def test_the_method_is_the_function(tmp_path):
    copy = _masked_text(tmp_path)
    assert Anonymizer.restore_file(copy, tmp_path / "c.txt", MAPPING) == RestoredFile(1, [])
    assert (tmp_path / "c.txt").read_text(encoding="utf-8") == "Dla Jana Kowalskiego"


# --- the command line ---


def _cli(*args):
    return main([str(arg) for arg in args])


def _mapping_file(tmp_path):
    path = tmp_path / "mapping.json"
    path.write_text(json.dumps(MAPPING), encoding="utf-8")
    return path


def test_restore_with_out_writes_the_file_and_says_what_is_left(tmp_path, capsys):
    mapping = _mapping_file(tmp_path)
    copy = _masked_text(tmp_path, text="<OSOBA_1> i <OSOBA_2>, <OSOBA_1>")
    back, report = tmp_path / "c.txt", tmp_path / "r.csv"
    args = ["--restore", "--file", copy, "--out", back, "--mapping", mapping, "--report", report]
    assert _cli(*args) == TOKENS_LEFT == 4
    shown = capsys.readouterr()
    assert shown.out.splitlines() == [str(back)]
    assert shown.err.splitlines()[0] == f"polanon: {copy}: tokens restored: 2"
    assert shown.err.splitlines()[1].endswith(": <OSOBA_2>")
    assert "Kowalski" not in shown.out + shown.err
    assert back.read_text(encoding="utf-8") == "Jan Kowalski i <OSOBA_2>, Jan Kowalski"
    assert "<OSOBA_1>,PERSON,Jan Kowalski,2" in report.read_text(encoding="utf-8-sig")


def test_restore_with_out_and_a_key_file(tmp_path, capsys, monkeypatch):
    pytest.importorskip("cryptography")
    from polanon.keyfile import save_mapping

    monkeypatch.setenv("POLANON_KEY_PASSWORD", PASSWORD)
    key = tmp_path / "sprawa.key"
    save_mapping(MAPPING, key, PASSWORD)
    copy, back = _masked_text(tmp_path), tmp_path / "c.txt"
    args = ["--restore", "--file", copy, "--out", back, "--key", key, "--json"]
    assert _cli(*args) == 0
    shown = capsys.readouterr()
    assert json.loads(shown.out) == {"files": [str(back)], "restored": 1, "unknown_tokens": []}
    assert back.read_text(encoding="utf-8") == "Dla Jana Kowalskiego"


def test_several_files_are_restored_into_a_directory_or_none_is(tmp_path, capsys):
    mapping = _mapping_file(tmp_path)
    one, two = _masked_text(tmp_path, "1.txt"), _masked_text(tmp_path, "2.md")
    args = ["--restore", "--file", one, "--file", two, "--mapping", mapping, "--out"]
    (tmp_path / "zajete").mkdir()
    (tmp_path / "zajete" / "2.md").write_text("oryginał", encoding="utf-8")
    assert _cli(*args, tmp_path / "zajete") == 2
    assert "cannot write" in capsys.readouterr().err
    assert os.listdir(tmp_path / "zajete") == ["2.md"]
    assert _cli(*args, tmp_path / "gotowe") == 0
    assert sorted(os.listdir(tmp_path / "gotowe")) == ["1.txt", "2.md"]


def test_the_command_restores_no_pdf_and_writes_over_no_file(tmp_path, capsys):
    mapping = _mapping_file(tmp_path)
    scan, copy = tmp_path / "b.pdf", _masked_text(tmp_path)
    scan.write_bytes(b"%PDF-1.4")
    args = ["--restore", "--mapping", mapping, "--file"]
    assert _cli(*args, scan, "--out", tmp_path / "c.pdf") == 2
    assert "polanon restores .csv, .docx" in capsys.readouterr().err
    assert _cli(*args, copy, "--out", scan.with_name("c.docx")) == 2
    assert "cannot restore" in capsys.readouterr().err
    (tmp_path / "c.txt").write_text("oryginał", encoding="utf-8")
    assert _cli(*args, copy, "--out", tmp_path / "c.txt") == 2
    assert "may be the original" in capsys.readouterr().err
    for taken in (copy, mapping):
        with pytest.raises(SystemExit):
            _cli(*args, copy, "--out", taken)
        assert "the restored file" in capsys.readouterr().err
