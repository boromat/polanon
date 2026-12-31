r"""Próby audytu R06: dokumenty (DOCX, XLSX, PDF, OCR) oraz RAG i Haystack.

To pomiar, nie test: skrypt niczego nie wymusza i kończy się kodem 0 także wtedy, gdy zachowanie
jest złe. Opis wyników: ``docs/audyt/06-dokumenty.md``. Wszystkie dane są zmyślone, a pliki buduje
sam skrypt; nie używa sieci ani modeli.

W każde badane miejsce pliku trafia INNY numer PESEL z poprawną cyfrą kontrolną. Reguły wykrywają
go zawsze, więc numer jawny w kopii znaczy, że biblioteka nie przeczytała miejsca, a nie że nie
rozpoznała wartości.

Użycie:
    python benchmarks/dokumenty_audytu.py pliki KATALOG   # tylko zapisz pliki testowe
    python benchmarks/dokumenty_audytu.py docx | xlsx | pdf
    python benchmarks/dokumenty_audytu.py struktura       # co kopia gubi albo psuje
    python benchmarks/dokumenty_audytu.py wrogie          # pliki uszkodzone i złośliwe
    python benchmarks/dokumenty_audytu.py bomby           # małe pliki, duży czas albo pamięć
    python benchmarks/dokumenty_audytu.py ocr             # z atrapą tesseracta
    python benchmarks/dokumenty_audytu.py rag             # index.py i Haystack
"""

from __future__ import annotations

import argparse
import datetime
import io
import json
import logging
import multiprocessing
import os
import re
import resource
import sys
import tempfile
import time
import warnings
import zipfile
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

os.environ.setdefault("HAYSTACK_TELEMETRY_ENABLED", "False")
sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]

from polanon import Anonymizer, InMemoryMappingStore, Pseudonyms, default_guards  # noqa: E402
from polanon.docs import extract_text, mask_file, ocr  # noqa: E402

warnings.filterwarnings("ignore")
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = (
    f'xmlns:w="{W}" xmlns:r="{R}" xmlns:v="urn:schemas-microsoft-com:vml" '
    'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'
)


def maskujacy() -> Anonymizer:
    """Maskowanie samymi regułami, jak w przykładach README."""
    return Anonymizer(default_guards(with_ner=False))


class Miejsca:
    """Nadaje każdemu miejscu własny PESEL i pamięta, które jest które."""

    def __init__(self) -> None:
        """Zacznij bez miejsc."""
        self.numery: dict[str, str] = {}

    def __call__(self, miejsce: str) -> str:
        """Tekst do wstawienia w `miejsce`."""
        return f"PESEL {self.numer(miejsce)}"

    def numer(self, miejsce: str) -> str:
        """Nowy PESEL dla `miejsce`."""
        nr = len(self.numery) + 1
        pierwsze = f"{50 + nr % 49}{1 + nr % 12:02d}{1 + nr % 28:02d}{1000 + nr * 37:04d}"
        suma = sum(int(c) * w for c, w in zip(pierwsze, (1, 3, 7, 9) * 3, strict=False))
        self.numery[miejsce] = pierwsze + str(-suma % 10)
        return self.numery[miejsce]


def tresc(path: Path) -> str:
    """Wszystkie części pliku jako tekst; zagnieżdżone archiwa też."""
    raw = path.read_bytes()
    return _tresc(raw)


def _tresc(raw: bytes) -> str:
    if not raw.startswith(b"PK"):
        return raw.decode("utf-8", errors="replace")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        return "\n".join(info.filename + _tresc(archive.read(info)) for info in archive.infolist())


def tabela(nazwa: str, path: Path, miejsca: Miejsca, dst: Path) -> None:
    """Dla każdego miejsca: czy jest w extract_text i co z nim w kopii z mask_file."""
    przed = tresc(path)
    tekst = extract_text(path, max_chars=None)
    wynik = mask_file(path, dst, maskujacy())
    po = tresc(dst)
    tokeny = {v: k for k, v in wynik.mapping.items()}
    print(f"\n## {nazwa}\n{'miejsce':<48}{'extract_text':<14}kopia mask_file")
    for miejsce, numer in miejsca.numery.items():
        if numer not in przed and path.suffix != ".pdf":
            print(f"{miejsce:<48}BŁĄD PRÓBY: numeru nie ma w pliku źródłowym")
            continue
        token = tokeny.get(numer)
        if numer in po:
            stan = "JAWNE"
        elif token and (token in po or token.strip("<>") in po):
            stan = "token"
        else:
            stan = "usunięte"
        print(f"{miejsce:<48}{'jest' if numer in tekst else 'POMINIĘTE':<14}{stan}")


# --- DOCX ---------------------------------------------------------------------------------------


def dopisz(path: Path, zmiany: dict[str, Callable[[str], str]], nowe: dict[str, bytes]) -> None:
    """Zmień części archiwum i dodaj nowe."""
    with zipfile.ZipFile(path) as archive:
        czesci = {name: archive.read(name) for name in archive.namelist()}
    for name, zmiana in zmiany.items():
        czesci[name] = zmiana(czesci[name].decode("utf-8")).encode("utf-8")
    czesci.update(nowe)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in czesci.items():
            archive.writestr(name, data)


def zbuduj_docx(path: Path, *, alt_chunk: bool = False) -> Miejsca:
    """DOCX z osobnym numerem w każdym miejscu, w którym Word trzyma tekst.

    Wklejony HTML (`alt_chunk`) jest osobno: od R16 cały plik z nim jest odrzucany.
    """
    from docx import Document

    p = Miejsca()
    doc = Document()
    akapit = doc.add_paragraph(p("akapit"))
    doc.add_comment(akapit.runs, text=p("komentarz"), author=p("komentarz: autor"))
    table = doc.add_table(2, 2)
    table.cell(0, 0).text = p("komórka tabeli")
    table.cell(1, 0).merge(table.cell(1, 1)).text = p("komórka scalona")
    table.cell(0, 1).add_table(1, 1).cell(0, 0).text = p("tabela w tabeli")
    doc.sections[0].header.paragraphs[0].text = p("nagłówek strony")
    doc.sections[0].footer.paragraphs[0].text = p("stopka strony")
    core = doc.core_properties
    core.author, core.last_modified_by = p("metadane: autor"), p("metadane: ostatnio zapisał")
    core.title, core.subject = p("metadane: tytuł"), p("metadane: temat")
    core.keywords, core.comments = p("metadane: słowa kluczowe"), p("metadane: opis")
    doc.save(str(path))

    def run(text: str, tag: str = "t", props: str = "") -> str:
        return f'<w:r>{props}<w:{tag} xml:space="preserve">{text}</w:{tag}></w:r>'

    kto = f'w:id="90" w:author="{p("śledzenie zmian: autor")}" w:date="2026-01-01T00:00:00Z"'
    ukryty = run(p("tekst ukryty (vanish)"), props="<w:rPr><w:vanish/></w:rPr>")
    pole_sdt = (
        f'<w:sdt><w:sdtPr><w:alias w:val="{p("kontrolka: tytuł (alias)")}"/>'
        f'<w:tag w:val="{p("kontrolka: znacznik (tag)")}"/><w:dropDownList>'
        f'<w:listItem w:displayText="{p("kontrolka: pozycja listy")}" w:value="1"/>'
        f"</w:dropDownList></w:sdtPr><w:sdtContent><w:p>{run(p('kontrolka: treść'))}</w:p>"
        "</w:sdtContent></w:sdt>"
    )
    formularz = (
        '<w:p><w:r><w:fldChar w:fldCharType="begin"><w:ffData><w:name w:val="Tekst1"/>'
        f'<w:helpText w:type="text" w:val="{p("pole formularza: pomoc")}"/>'
        f'<w:textInput><w:default w:val="{p("pole formularza: wartość domyślna")}"/></w:textInput>'
        "</w:ffData></w:fldChar></w:r>"
        f"{run(p('kod pola (instrText)'), 'instrText')}"
        '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>'
    )
    vml = (
        f'<w:p><w:r><w:pict><v:shape id="a" alt="{p("kształt VML: tekst alternatywny")}">'
        f'<v:textpath string="{p("WordArt, znak wodny")}"/></v:shape>'
        f'<v:shape id="b"><v:textbox><w:txbxContent><w:p>{run(p("pole tekstowe"))}</w:p>'
        "</w:txbxContent></v:textbox></v:shape></w:pict></w:r></w:p>"
    )
    reszta = (
        f"<w:p>{ukryty}</w:p>"
        f"<w:p><w:ins {kto}>{run(p('tekst wstawiony (śledzenie)'))}</w:ins></w:p>"
        f"<w:p><w:del {kto}>{run(p('tekst usunięty (śledzenie)'), 'delText')}</w:del></w:p>"
        f'<w:p><w:hyperlink r:id="rIdL" w:tooltip="{p("łącze: podpowiedź")}">'
        f"{run(p('łącze: tekst'))}</w:hyperlink></w:p>"
        f"<w:p><m:oMath><m:r><m:t>{p('równanie')}</m:t></m:r></m:oMath></w:p>"
        f'<w:p><w:bookmarkStart w:id="7" w:name="{p("nazwa zakładki")}"/>'
        '<w:bookmarkEnd w:id="7"/><w:r><w:footnoteReference w:id="2"/></w:r></w:p>'
        f'<w:tbl><w:tblPr><w:tblDescription w:val="{p("tabela: tekst alternatywny")}"/></w:tblPr>'
        "<w:tblGrid><w:gridCol/></w:tblGrid><w:tr><w:tc><w:p/></w:tc></w:tr></w:tbl>"
    )
    wstawka = pole_sdt + formularz + vml + reszta
    if alt_chunk:
        wstawka += '<w:altChunk r:id="rIdA"/>'
    a_t = "http://schemas.openxmlformats.org/drawingml/2006"
    nowe = {
        "word/footnotes.xml": f'<w:footnotes {NS}><w:footnote w:id="2"><w:p>'
        f"{run(p('przypis dolny'))}</w:p></w:footnote></w:footnotes>",
        "word/diagrams/data1.xml": f'<dgm:dataModel xmlns:dgm="{a_t}/diagram" xmlns:a="{a_t}/main">'
        f"<dgm:ptLst><dgm:pt><dgm:t><a:p><a:r><a:t>{p('SmartArt')}</a:t></a:r></a:p></dgm:t></dgm:pt>"
        "</dgm:ptLst></dgm:dataModel>",
        "word/charts/chart1.xml": f'<c:chartSpace xmlns:c="{a_t}/chart"><c:strCache><c:pt idx="0">'
        f"<c:v>{p('wykres: etykieta danych')}</c:v></c:pt></c:strCache></c:chartSpace>",
        "customXml/item1.xml": f'<k:klient xmlns:k="urn:klient" nr="{p("customXml: atrybut")}">'
        f"<k:pesel>{p('customXml: element')}</k:pesel></k:klient>",
        "docProps/custom.xml": '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/'
        '2006/custom-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/'
        f'docPropsVTypes"><property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="2" '
        f'name="Klient"><vt:lpwstr>{p("własność własna: tekst")}</vt:lpwstr></property>'
        '<property fmtid="{D5CDD505-2E9C-101B-9397-08002B2CF9AE}" pid="3" name="Nr">'
        f"<vt:r8>{p.numer('własność własna: liczba')}</vt:r8></property></Properties>",
    }
    if alt_chunk:
        nowe["word/afchunk.html"] = f"<html><body>{p('altChunk (wklejony HTML)')}</body></html>"
    typy = {
        "word/footnotes.xml": "application/vnd.openxmlformats-officedocument.wordprocessingml."
        "footnotes+xml",
        "word/diagrams/data1.xml": "application/vnd.openxmlformats-officedocument.drawingml."
        "diagramData+xml",
        "word/charts/chart1.xml": "application/vnd.openxmlformats-officedocument.drawingml."
        "chart+xml",
        "docProps/custom.xml": "application/vnd.openxmlformats-officedocument."
        "custom-properties+xml",
    }
    if alt_chunk:
        typy["word/afchunk.html"] = "text/html"
    rels = (
        f'<Relationship Id="rIdL" Type="{R}/hyperlink" Target="mailto:{p.numer("łącze: adres")}'
        f'@example.pl" TargetMode="External"/>'
        f'<Relationship Id="rIdF" Type="{R}/footnotes" Target="footnotes.xml"/>'
        f'<Relationship Id="rIdS" Type="{R}/diagramData" Target="diagrams/data1.xml"/>'
        f'<Relationship Id="rIdC" Type="{R}/chart" Target="charts/chart1.xml"/>'
    )
    if alt_chunk:
        rels += f'<Relationship Id="rIdA" Type="{R}/aFChunk" Target="afchunk.html"/>'
    ustawienia = (
        f'<w:docVars><w:docVar w:name="k" w:val="{p("ustawienia: zmienna dokumentu")}"/>'
        "</w:docVars>"
        f'<w:mailMerge><w:query w:val="{p("ustawienia: korespondencja seryjna")}"/></w:mailMerge>'
    )
    firma = (
        f"<Company>{p('metadane: firma')}</Company><Manager>{p('metadane: kierownik')}</Manager>"
        f"<Template>{p('metadane: szablon')}</Template>"
    )
    dopisz(
        path,
        {
            "word/document.xml": lambda x: re.sub(
                r"(<w:sectPr)", lambda m: wstawka.replace("\\", "") + m[1], x, count=1
            ).replace("<w:document ", f"<w:document {_brakujace(x)} ", 1),
            "word/_rels/document.xml.rels": lambda x: x.replace(
                "</Relationships>", rels + "</Relationships>"
            ),
            "word/settings.xml": lambda x: x.replace("</w:settings>", ustawienia + "</w:settings>"),
            "docProps/app.xml": lambda x: re.sub(
                r"<(Company|Manager|Template)>.*?</\1>|<(Company|Manager|Template)/>", "", x
            ).replace("</Properties>", firma + "</Properties>"),
            "[Content_Types].xml": lambda x: x.replace(
                "</Types>",
                "".join(f'<Override PartName="/{n}" ContentType="{t}"/>' for n, t in typy.items())
                + "</Types>",
            ),
        },
        {name: data.encode("utf-8") for name, data in nowe.items()},
    )
    return p


def _brakujace(xml: str) -> str:
    """Deklaracje przestrzeni nazw, których korzeń dokumentu jeszcze nie ma."""
    korzen = xml[xml.index("<w:document") :].split(">", 1)[0]
    return " ".join(d for d in NS.split(" ") if d.split("=")[0] + "=" not in korzen)


def scisly_docx(path: Path) -> Miejsca:
    """DOCX w odmianie Strict (ISO 29500), jak „Dokument programu Word Strict Open XML”."""
    from docx import Document

    p = Miejsca()
    doc = Document()
    doc.add_paragraph(p("Strict: akapit"))
    doc.sections[0].header.paragraphs[0].text = p("Strict: nagłówek")
    doc.save(str(path))
    zamiany = {
        W: "http://purl.oclc.org/ooxml/wordprocessingml/main",
        R: "http://purl.oclc.org/ooxml/officeDocument/relationships",
    }

    def zmien(xml: str) -> str:
        for stare, nowe in zamiany.items():
            xml = xml.replace(stare, nowe)
        return xml

    with zipfile.ZipFile(path) as archive:
        nazwy = [n for n in archive.namelist() if n.startswith("word/") and n.endswith(".xml")]
        nazwy += [n for n in archive.namelist() if n.endswith(".rels")]
    dopisz(path, dict.fromkeys(nazwy, zmien), {})
    return p


def czesc_docx(katalog: Path) -> None:
    """Tabela miejsc DOCX i odmiana Strict."""
    src = katalog / "miejsca.docx"
    tabela("DOCX", src, zbuduj_docx(src), katalog / "miejsca-kopia.docx")
    src, dst = katalog / "wklejka.docx", katalog / "wklejka-kopia.docx"
    zbuduj_docx(src, alt_chunk=True)
    print("\n## DOCX z wklejonym HTML (altChunk)")
    print("mask_file:", proba(lambda: mask_file(src, dst, maskujacy()).mapping))
    print("kopia zapisana:", dst.exists())
    src = katalog / "strict.docx"
    miejsca = scisly_docx(src)
    print("\n## DOCX Strict (ISO 29500)")
    print("extract_text:", proba(lambda: repr(extract_text(src))))
    wynik = proba(lambda: mask_file(src, katalog / "strict-kopia.docx", maskujacy()).mapping)
    print("mask_file, mapowanie:", wynik)
    kopia = katalog / "strict-kopia.docx"
    if kopia.exists():
        jawne = [m for m, n in miejsca.numery.items() if n in tresc(kopia)]
        print("jawne w kopii:", jawne)


def proba(co: Callable[[], Any]) -> str:
    """Wynik albo sam typ i powód wyjątku."""
    try:
        return str(co())[:300]
    except Exception as exc:
        return f"{type(exc).__name__}: {str(exc)[:160]}"


# --- XLSX ---------------------------------------------------------------------------------------


def zbuduj_xlsx(path: Path) -> Miejsca:
    """Skoroszyt z osobnym numerem w każdym miejscu, w którym Excel trzyma tekst."""
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.chart.data_source import StrData, StrVal
    from openpyxl.comments import Comment
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.packaging.custom import IntProperty, StringProperty
    from openpyxl.packaging.relationship import Relationship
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

    p = Miejsca()
    wb = Workbook()
    ws = wb.active
    ws.title = "Klienci"
    ws["A1"] = p("komórka: tekst")
    ws["A2"] = int(p.numer("komórka: liczba"))
    ws["A3"] = f'=CONCATENATE("{p("formuła: tekst w cudzysłowie")}","")'
    ws["A4"] = f"=IF(B4={p.numer('formuła: liczba w kodzie')},1,0)"
    ws["A5"] = "x"
    ws["A5"].comment = Comment(p("komentarz"), p("komentarz: autor"))
    ws["A6"] = "y"
    ws["A6"].hyperlink = f"mailto:{p.numer('łącze: adres')}@example.pl"
    ws["A6"].hyperlink.tooltip = p("łącze: podpowiedź")
    ws["A7"] = p("komórka scalona")
    ws.merge_cells("A7:C7")
    ws["Z8"] = p("ukryta kolumna")
    ws.column_dimensions["Z"].hidden = True
    ws.oddHeader.center.text = p("nagłówek wydruku")
    ws.oddFooter.left.text = p("stopka wydruku")
    lista = DataValidation(type="list", formula1=f'"{p("lista rozwijana: pozycje")},inne"')
    lista.promptTitle, lista.prompt = "Uwaga", p("lista rozwijana: podpowiedź")
    lista.errorTitle, lista.error = "Błąd", p("lista rozwijana: komunikat błędu")
    lista.add("B1")
    ws.add_data_validation(lista)
    regula = FormulaRule(formula=[f'$A1="{p("formatowanie warunkowe: wartość")}"'])
    ws.conditional_formatting.add("A1:A9", regula)
    ws["E1"], ws["E2"] = "Klient", "z"
    ws.auto_filter.ref = "E1:E2"
    ws.auto_filter.add_filter_column(0, [p("autofiltr: wybrana wartość")])
    ws["G1"], ws["G2"] = p("tabela: nagłówek kolumny"), "w"
    ws.add_table(Table(displayName="Tabela1", ref="G1:G2"))
    ws.scenarios = ScenarioList(
        scenario=[
            Scenario(
                name="S1",
                user=p("scenariusz: użytkownik"),
                comment=p("scenariusz: opis"),
                inputCells=[InputCells(r="A1", val=p("scenariusz: wartość"))],
            )
        ]
    )
    wb.defined_names["Klient"] = DefinedName(
        "Klient", attr_text=f'"{p("nazwa zdefiniowana: stała")}"', comment=p("nazwa: komentarz")
    )

    def wykres(nazwa: str) -> BarChart:
        chart = BarChart()
        chart.title = p(f"{nazwa}: tytuł")
        chart.add_data(Reference(ws, min_col=5, min_row=1, max_row=2), titles_from_data=True)
        pamiec = StrData(ptCount=1, pt=[StrVal(idx=0, v=p(f"{nazwa}: kopia danych"))])
        chart.series[0].tx.strRef.strCache = pamiec
        return chart

    ws.add_chart(wykres("wykres"), "J1")
    wb.create_chartsheet("Wykres").add_chart(wykres("arkusz wykresu"))
    ukryty = wb.create_sheet("Ukryty")
    ukryty["A1"] = p("ukryty arkusz")
    ukryty.sheet_state = "veryHidden"
    wb.create_sheet(p("nazwa arkusza"))["A1"] = "v"
    komorki = [ExternalRow(r=1, cell=[ExternalCell(r="A1", t="str", v=p("łącze zewn.: kopia"))])]
    zewn = ExternalLink(
        externalBook=ExternalBook(
            sheetNames=ExternalSheetNames(sheetName=["Arkusz1"]),
            sheetDataSet=ExternalSheetDataSet(
                sheetData=[ExternalSheetData(sheetId=0, row=komorki)]
            ),
            id="rId1",
        )
    )
    zewn.file_link = Relationship(
        type="externalLinkPath",
        Target=f"file:///C:/klienci/{p('łącze zewn.: ścieżka')}.xlsx",
        TargetMode="External",
        Id="rId1",
    )
    wb._external_links.append(zewn)
    wb.custom_doc_props.append(StringProperty(name="Klient", value=p("własność własna: tekst")))
    wb.custom_doc_props.append(IntProperty(name="N", value=int(p.numer("własność własna: liczba"))))
    prop = wb.properties
    prop.creator, prop.lastModifiedBy = p("metadane: autor"), p("metadane: ostatnio zapisał")
    prop.title, prop.keywords = p("metadane: tytuł"), p("metadane: słowa kluczowe")
    prop.identifier = p("metadane: identyfikator")
    wb.save(str(path))
    return p


def czesc_xlsx(katalog: Path) -> None:
    """Tabela miejsc XLSX, liczby i daty, części XLSM."""
    from openpyxl import Workbook, load_workbook

    src = katalog / "miejsca.xlsx"
    tabela("XLSX", src, zbuduj_xlsx(src), katalog / "miejsca-kopia.xlsx")

    print("\n## XLSX: wartości, które Excel trzyma jako liczbę lub datę")
    wb = Workbook()
    ws = wb.active
    ws.append(["Imię i nazwisko", "Data urodzenia", "PESEL", "Telefon", "Kod pocztowy"])
    ws.append(["Jan Kowalski", datetime.date(1985, 3, 12), 2070803628, 601234567, 950])
    ws.append(["Anna Nowak", "12.03.1985", "02070803628", "601 234 567", "00-950"])
    ws["C2"].number_format, ws["E2"].number_format = "00000000000", "00-000"
    ws["B5"], ws["C5"] = "Data urodzenia:", datetime.datetime(1979, 11, 5)
    src, dst = katalog / "liczby.xlsx", katalog / "liczby-kopia.xlsx"
    wb.save(str(src))
    mask_file(src, dst, maskujacy())
    for row in load_workbook(dst).active.iter_rows(values_only=True):
        print("  mask_file:   ", row)
    for line in maskujacy().anonymize_sync(extract_text(src)).anonymized.splitlines():
        print("  extract_text + anonymize:", line)

    print("\n## XLSM: części, które kopia przenosi bez czytania")
    p = Miejsca()
    src, dst = katalog / "makra.xlsm", katalog / "makra-kopia.xlsm"
    wb = Workbook()
    wb.active["A1"] = "x"
    wb.save(str(src))
    nowe = {
        "xl/vbaProject.bin": p("moduł VBA"),
        "xl/ctrlProps/ctrlProp1.xml": f'<formControlPr altText="{p("formant: właściwości")}"/>',
        "xl/drawings/vmlDrawing1.vml": f"<xml><div>{p('formant: napis (VML)')}</div></xml>",
        "customUI/customUI.xml": f'<customUI label="{p("wstążka: etykieta")}"/>',
    }
    zwykly = "openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
    dopisz(
        src,
        {
            "[Content_Types].xml": lambda x: x.replace(
                f"application/vnd.{zwykly}",
                "application/vnd.ms-excel.sheet.macroEnabled.main+xml",
            )
        },
        {name: text.encode("utf-8") for name, text in nowe.items()},
    )
    mask_file(src, dst, maskujacy())
    po = tresc(dst)
    for miejsce, numer in p.numery.items():
        print(f"  {miejsce:<30}{'JAWNE' if numer in po else 'usunięte'}")


# --- PDF ----------------------------------------------------------------------------------------


def pdf(obiekty: list[bytes], *, info: int | None = None) -> bytes:
    """Zapisz obiekty jako PDF; pierwszy jest katalogiem."""
    out = io.BytesIO()
    out.write(b"%PDF-1.7\n")
    offsets = []
    for nr, obiekt in enumerate(obiekty, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n%b\nendobj\n" % (nr, obiekt))
    start = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(obiekty) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    meta = b" /Info %d 0 R" % info if info else b""
    out.write(b"trailer\n<< /Size %d /Root 1 0 R%b >>\n" % (len(obiekty) + 1, meta))
    out.write(b"startxref\n%d\n%%%%EOF\n" % start)
    return out.getvalue()


def strumien(data: bytes, slownik: bytes = b"") -> bytes:
    """Strumień PDF spakowany metodą Flate."""
    spakowane = zlib.compress(data, 9)
    naglowek = b"<< /Length %d /Filter /FlateDecode %b >>" % (len(spakowane), slownik)
    return naglowek + b"\nstream\n" + spakowane + b"\nendstream"


CZCIONKA = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"


def zbuduj_pdf(path: Path) -> Miejsca:
    """PDF z osobnym numerem w tekście, formularzu, adnotacjach i metadanych."""
    p = Miejsca()

    def t(miejsce: str, macierz: str, przed: str = "") -> str:
        return f"BT {przed} /F1 10 Tf {macierz} Tm ({p(miejsce)}) Tj ET\n"

    strona = (
        t("zwykły tekst", "1 0 0 1 50 700")
        + t("tekst obrócony o 90 stopni", "0 1 -1 0 40 300")
        + t("tekst do góry nogami", "-1 0 0 -1 500 100")
        + t("tekst poza kadrem", "1 0 0 1 -900 -900")
        + t("tekst niewidoczny (tryb 3)", "1 0 0 1 50 500", "3 Tr")
        + t("biały tekst", "1 0 0 1 50 480", "1 1 1 rg")
    )
    prostokat = b"/Rect [50 50 200 70] /P 3 0 R /F 4"
    adnotacja = p("adnotacja (notatka)").encode()
    pole = p("pole formularza").encode()
    wyglad = t("pole formularza: wygląd", "1 0 0 1 2 5").encode()
    wolny = p("adnotacja FreeText").encode()
    obraz = b"q 200 0 0 100 0 0 cm /Im1 Do Q"
    zasoby = b"/Resources << /Font << /F1 5 0 R >> /XObject << /Im1 13 0 R >> >>"
    zaklad = b"<< /Title (%b) /Parent 11 0 R /Dest [3 0 R /Fit] >>" % p("zakładka PDF").encode()
    obiekty = [
        b"<< /Type /Catalog /Pages 2 0 R /Outlines 11 0 R /AcroForm << /Fields [6 0 R 7 0 R] "
        b"/DR << /Font << /F1 5 0 R >> >> >> >>",
        b"<< /Type /Pages /Kids [3 0 R 12 0 R] /Count 2 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Annots [6 0 R 7 0 R 8 0 R 14 0 R] " + zasoby + b" >>",
        strumien(strona.encode()),
        CZCIONKA,
        b"<< /Type /Annot /Subtype /Widget /FT /Tx /T (pesel) /V (%b) %b >>" % (pole, prostokat),
        b"<< /Type /Annot /Subtype /Widget /FT /Tx /T (b) /V (x) %b /AP << /N 9 0 R >> >>"
        % prostokat,
        b"<< /Type /Annot /Subtype /Text /Contents (%b) %b >>" % (adnotacja, prostokat),
        strumien(
            wyglad,
            b"/Type /XObject /Subtype /Form /BBox [0 0 150 20] "
            b"/Resources << /Font << /F1 5 0 R >> >>",
        ),
        b"<< /Author (%b) /Title (%b) >>"
        % (p("metadane: autor").encode(), p("metadane: tytuł").encode()),
        b"<< /Type /Outlines /First 15 0 R /Last 15 0 R /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 16 0 R " + zasoby + b" >>",
        strumien(
            bytes([255]) * 200,
            b"/Type /XObject /Subtype /Image /Width 20 /Height 10 "
            b"/ColorSpace /DeviceGray /BitsPerComponent 8",
        ),
        b"<< /Type /Annot /Subtype /FreeText /Contents (%b) /DA (/F1 10 Tf) %b >>"
        % (wolny, prostokat),
        zaklad,
        strumien(obraz),
    ]
    path.write_bytes(pdf(obiekty, info=10))
    return p


def pdf_z_tresci(path: Path, tresc_strony: str) -> None:
    """Jednostronicowy PDF o podanej treści strony."""
    path.write_bytes(
        pdf(
            [
                b"<< /Type /Catalog /Pages 2 0 R >>",
                b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
                b"/Resources << /Font << /F1 5 0 R >> >> >>",
                strumien(tresc_strony.encode("cp1252")),
                CZCIONKA,
            ]
        )
    )


def czesc_pdf(katalog: Path) -> None:
    """Tabela miejsc PDF i układ strony."""
    src = katalog / "miejsca.pdf"
    tabela("PDF", src, zbuduj_pdf(src), katalog / "miejsca-kopia.txt")
    print("(druga strona pliku to sam obraz bez warstwy tekstowej)")
    tekst = extract_text(src)
    print(
        tekst.count("--- strona"), "z 2 stron w tekście;", tekst.count("nie odczytano"), "oznaczona"
    )

    print("\n## PDF: układ strony")

    def linie(wiersze: list[tuple[int, int, str]]) -> str:
        return "".join(f"BT /F1 10 Tf 1 0 0 1 {x} {y} Tm ({s}) Tj ET\n" for x, y, s in wiersze)

    proby = {
        "dzielenie wyrazu na końcu wiersza": linie(
            [(50, 700, "Umowe podpisal Jan Kowal-"), (50, 688, "ski w biurze.")]
        ),
        "adres e-mail dzielony": linie(
            [(50, 700, "Kontakt: jan.kowal-"), (50, 688, "ski@example.pl w sprawie")]
        ),
        "PESEL dzielony": linie([(50, 700, "PESEL 440514"), (50, 688, "01359 zamieszkaly")]),
        "imię i nazwisko w dwóch wierszach": linie(
            [(50, 700, "Umowe podpisal Jan"), (50, 688, "Kowalski w biurze.")]
        ),
        "dwie kolumny wierszami": linie(
            [
                (50, 700, "Sprzedawca Jan"),
                (300, 700, "Kupujacy Anna"),
                (50, 688, "Kowalski"),
                (300, 688, "Nowak"),
            ]
        ),
        "etykieta i numer w kolumnach": linie(
            [
                (50, 700, "PESEL"),
                (300, 700, "44051401359"),
                (50, 688, "NIP"),
                (300, 688, "5260250274"),
            ]
        ),
        "rozstrzelone litery": "BT /F1 10 Tf 6 Tc 50 700 Td (PESEL 44051401359) Tj ET",
        "każda cyfra osobno": "".join(
            f"BT /F1 10 Tf 1 0 0 1 {50 + 9 * i} 700 Tm ({c}) Tj ET\n"
            for i, c in enumerate("44051401359")
        ),
    }
    for nazwa, zawartosc in proby.items():
        src = katalog / "uklad.pdf"
        pdf_z_tresci(src, zawartosc)
        tekst = extract_text(src)
        wynik = maskujacy().anonymize_sync(tekst).anonymized
        print(f"{nazwa:<36}{tekst[16:]!r}\n{'':<34}->{wynik[16:]!r}")


# --- struktura kopii ----------------------------------------------------------------------------


def czesc_struktura(katalog: Path) -> None:
    """Co kopia gubi albo psuje."""
    from docx import Document
    from openpyxl import Workbook, load_workbook

    print("## DOCX: struktura przed i po")
    src, dst = katalog / "miejsca.docx", katalog / "miejsca-kopia.docx"
    zbuduj_docx(src)
    mask_file(src, dst, maskujacy())
    for path in (src, dst):
        doc = Document(str(path))
        with zipfile.ZipFile(path) as archive:
            czesci = len(archive.namelist())
        runy = [len(par.runs) for par in doc.paragraphs]
        print(f"  akapity {len(doc.paragraphs)}, runy {sum(runy)}, tabele {len(doc.tables)}, "
              f"części {czesci}")  # fmt: skip

    print("\n## DOCX: kolejność i kompletność extract_text")
    doc = Document()
    doc.add_paragraph("Punkt 1.")
    doc.add_table(1, 1).cell(0, 0).text = "tabela po punkcie 1"
    doc.add_paragraph("Punkt 2.")
    doc.save(str(src))
    print(" ", repr(extract_text(src)))

    print("\n## XLSX: co gubi kopia")
    src, dst = katalog / "s.xlsx", katalog / "s-kopia.xlsx"
    wb = Workbook()
    ws = wb.active
    ws["A1"], ws["A2"], ws["A3"] = 2, 3, "=A1+A2"
    wb.save(str(src))
    dopisz(
        src,
        {
            "xl/worksheets/sheet1.xml": lambda x: re.sub(
                r"<f>A1\+A2</f><v ?/>|<f>A1\+A2</f><v></v>", "<f>A1+A2</f><v>5</v>", x
            )
        },
        {},
    )
    mask_file(src, dst, maskujacy())
    for path in (src, dst):
        print(
            "  wynik formuły zapisany w pliku:",
            load_workbook(path, data_only=True).active["A3"].value,
        )
    zbuduj_xlsx(src)
    mask_file(src, dst, maskujacy())
    for path in (src, dst):
        wb = load_workbook(path)
        ws = wb["Klienci"]
        kolumna = ws.tables["Tabela1"].tableColumns[0].name
        print(f"  arkusze {len(wb.sheetnames)}, scalenia {len(ws.merged_cells.ranges)}, "
              f"nagłówek G1 {ws['G1'].value!r}, nazwa kolumny tabeli {kolumna!r}")  # fmt: skip

    print("\n## JSON: kopia mask_file")
    src, dst = katalog / "a.json", katalog / "a-kopia.json"
    for obiekt, ascii_ in (
        ({"pesel": 44051401359, "tel": 601234567}, False),
        ({"opis": "Umowę podpisał Łukasz Żółkiewski."}, True),
        ({"opis": 'Firma Zakład "Wichura" Sp. z o.o. zapłaci.'}, False),
    ):
        src.write_text(json.dumps(obiekt, ensure_ascii=ascii_), encoding="utf-8")
        mask_file(src, dst, maskujacy())
        kopia = dst.read_text(encoding="utf-8")
        print(f"  {kopia}  ->  {proba(lambda k=kopia: 'poprawny JSON' if json.loads(k) else '')}")


# --- wrogie pliki -------------------------------------------------------------------------------


#: Przestrzeń adresowa jednej próby: tyle, by nie zabrać pamięci całej maszynie.
LIMIT_PAMIECI = 1_500_000_000


def _w_procesie(kolejka: Any, zadanie: str, src: str, dst: str) -> None:
    logging.disable(logging.CRITICAL)
    warnings.filterwarnings("ignore")
    resource.setrlimit(resource.RLIMIT_AS, (LIMIT_PAMIECI, LIMIT_PAMIECI))
    przed = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    start = time.perf_counter()
    if zadanie == "maskuj":
        wynik = proba(lambda: f"zapisano, tokenów {len(mask_file(src, dst, maskujacy()).mapping)}")
    elif zadanie == "calosc":
        wynik = proba(lambda: f"znaków {len(extract_text(src, max_chars=None))}")
    elif zadanie == "segmenty":  # sam odczyt i złączenie, bez maskowania
        from polanon.docs import _docx, _xlsx

        def zlacz() -> str:
            if src.endswith(".docx"):
                segmenty = _docx.Package(Path(src)).segments()
            else:
                segmenty = _xlsx.segments(_xlsx.load(Path(src)))
            return f"segmentów {len(segmenty)}, znaków {sum(len(s.text) for s in segmenty)}"

        wynik = proba(zlacz)
    else:
        wynik = proba(lambda: f"znaków {len(extract_text(src))}")
    czas = time.perf_counter() - start
    pamiec = (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - przed) // 1024
    kolejka.put((wynik, czas, pamiec))


def zmierz(nazwa: str, zadanie: str, src: Path, limit_s: float = 10) -> None:
    """Wykonaj próbę w osobnym procesie, z limitem czasu i pamięci."""
    kontekst = multiprocessing.get_context("spawn")
    kolejka = kontekst.Queue()
    dst = src.with_name("wrogi-kopia" + (".txt" if src.suffix == ".pdf" else src.suffix))
    proces = kontekst.Process(target=_w_procesie, args=(kolejka, zadanie, str(src), str(dst)))
    proces.start()
    try:
        wynik, czas, pamiec = kolejka.get(timeout=limit_s)
        opis = f"{czas:6.1f} s  +{pamiec:5d} MB  {wynik}"
    except Exception:
        opis = f"PRZERWANE po {limit_s:.0f} s"
        proces.kill()
    proces.join()
    print(f"{nazwa:<44}{zadanie:<9}{src.stat().st_size / 1024:8.0f} KB {opis}", flush=True)


def nowy_docx(docx: Path, cialo: str = "", doctype: str = "") -> Path:
    """DOCX o podanym ciele dokumentu."""
    from docx import Document

    Document().save(str(docx))
    xml = f"<?xml version='1.0' encoding='UTF-8'?>{doctype}<w:document {NS}><w:body>{cialo}"
    dopisz(docx, {"word/document.xml": lambda _: xml + "</w:body></w:document>"}, {})
    return docx


def nowy_xlsx(xlsx: Path, wiersze: str, napisy: str = "", po: str = "") -> Path:
    """Skoroszyt o podanych wierszach i napisach wspólnych."""
    from openpyxl import Workbook

    wb = Workbook()
    wb.active["A1"] = "x"
    wb.save(str(xlsx))
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    nowe = {
        "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{ns}"><sheetData>{wiersze}'
        f"</sheetData>{po}</worksheet>"
    }
    if napisy:
        nowe["xl/sharedStrings.xml"] = f'<sst xmlns="{ns}">{napisy}</sst>'
    napisy_typ = (
        '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.'
        'openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>'
    )
    typy = {"[Content_Types].xml": lambda x: x.replace("</Types>", napisy_typ)} if napisy else {}
    dopisz(xlsx, typy, {k: v.encode() for k, v in nowe.items()})
    return xlsx


def czesc_wrogie(katalog: Path) -> None:
    """Pliki uszkodzone i złośliwe."""
    docx, xlsx, plik_pdf = katalog / "w.docx", katalog / "w.xlsx", katalog / "w.pdf"

    for nazwa, path, zawartosc in (
        ("losowe bajty jako .docx", docx, b"\x07" * 5000),
        ("pusty plik .docx", docx, b""),
        ("losowe bajty jako .xlsx", xlsx, b"\x07" * 5000),
        ("PDF bez treści", plik_pdf, b"%PDF-1.7\n%%EOF"),
        ("plik bez rozszerzenia", katalog / "umowa", b"PESEL 44051401359"),
        ("dokument z makrami .docm", katalog / "w.docm", b"PK"),
    ):
        path.write_bytes(zawartosc)
        zmierz(nazwa, "tekst", path)
        zmierz(nazwa, "maskuj", path)

    nowy_docx(docx)
    with (
        zipfile.ZipFile(docx, "a", zipfile.ZIP_DEFLATED) as archive,
        archive.open("word/bomba.xml", "w", force_zip64=True) as czesc,
    ):
        for _ in range(201):
            czesc.write(b"\0" * 2**20)
    zmierz("bomba ZIP, 201 MB po rozpakowaniu", "maskuj", docx)

    smiech = "<!DOCTYPE w [<!ENTITY a0 'ha'>" + "".join(
        f"<!ENTITY a{i} '{f'&a{i - 1};' * 10}'>" for i in range(1, 10)
    )
    encja = "<w:p><w:r><w:t>{}</w:t></w:r></w:p>"
    zmierz(
        "encje XML: miliard uśmiechów",
        "maskuj",
        nowy_docx(docx, encja.format("&a9;"), smiech + "]>"),
    )
    sekret = katalog / "sekret.txt"
    sekret.write_text("TAJNE-Z-DYSKU", encoding="utf-8")
    nowy_docx(docx, encja.format("&x;"), f"<!DOCTYPE w [<!ENTITY x SYSTEM 'file://{sekret}'>]>")
    zmierz("encja zewnętrzna (XXE)", "maskuj", docx)
    print("   treść z dysku w extract_text:", "TAJNE" in proba(lambda: extract_text(docx)))
    kopia = katalog / "wrogi-kopia.docx"
    print("   treść z dysku w kopii:", kopia.exists() and "TAJNE" in tresc(kopia))
    nowy_docx(
        docx, encja.format("&x;") + encja.format("a"), "<!DOCTYPE w [<!ENTITY x '44051401359'>]>"
    )
    print(
        "encja wewnętrzna z numerem PESEL:",
        proba(lambda: mask_file(docx, kopia, maskujacy()).mapping),
    )
    print("   numer w kopii:", kopia.exists() and "44051401359" in tresc(kopia))

    _wrogie_pdf(plik_pdf, katalog)


def czesc_bomby(katalog: Path) -> None:
    """Małe pliki, które przy odczycie zajmują dużo czasu albo pamięci."""
    docx, xlsx = katalog / "b.docx", katalog / "b.xlsx"
    # Jeden długi napis wspólny, wiele komórek, które na niego wskazują.
    for komorek in (250, 500, 1000):
        wiersze = "".join(
            f'<row r="{i}"><c r="A{i}" t="s"><v>0</v></c></row>' for i in range(1, komorek + 1)
        )
        nowy_xlsx(xlsx, wiersze, f"<si><t>{'tak ' * 25_000}</t></si>")
        zmierz(f"napis wspólny 100 KB x {komorek} komórek", "segmenty", xlsx)
    zmierz("  ten sam plik", "tekst", xlsx)
    zmierz("  ten sam plik", "calosc", xlsx)

    # Gęsty arkusz i gęsty dokument: ile pamięci na megabajt XML (limit to 64 MB).
    for mb in (2, 8):
        wiersz = "".join(f'<c r="{k}{{0}}"><v>1</v></c>' for k in "ABCDEFGHIJ")
        ile = mb * 2**20 // len(wiersz)
        nowy_xlsx(
            xlsx,
            "".join(f'<row r="{i}">{wiersz.replace("{0}", str(i))}</row>' for i in range(1, ile)),
        )
        zmierz(f"gęsty arkusz, ok. {mb} MB XML", "segmenty", xlsx)
    for mb in (2, 8):
        akapit = "<w:p><w:r><w:t>a</w:t></w:r></w:p>"
        nowy_docx(docx, akapit * (mb * 2**20 // len(akapit)))
        zmierz(f"gęsty DOCX, ok. {mb} MB XML", "segmenty", docx)
    akapit = "<w:p><w:r><w:t>a</w:t></w:r></w:p>"
    nowy_docx(docx, akapit * (2 * 2**20 // len(akapit)))
    zmierz("gęsty DOCX, ok. 2 MB XML", "tekst", docx)
    zmierz("gęsty DOCX, ok. 2 MB XML", "maskuj", docx)

    wiersz = '<row r="1"><c r="A1"><v>1</v></c></row>'
    for zakres in ("A1:J25000", "A1:J50000", "A1:XFD1048576"):
        scal = f'<mergeCells count="1"><mergeCell ref="{zakres}"/></mergeCells>'
        nowy_xlsx(xlsx, wiersz, po=scal)
        zmierz(f"scalenie {zakres}", "segmenty", xlsx)
    zmierz("  ten sam plik", "tekst", xlsx)
    for szerokosc in (50_000, 100_000, 1_000_000_000):
        nowy_docx(
            docx,
            f'<w:tbl><w:tblGrid><w:gridCol/></w:tblGrid><w:tr><w:tc><w:tcPr><w:gridSpan w:val="'
            f'{szerokosc}"/></w:tcPr><w:p><w:r><w:t>a</w:t></w:r></w:p></w:tc></w:tr></w:tbl>',
        )
        zmierz(f"tabela, gridSpan {szerokosc}", "tekst", docx)
    zmierz("  ten sam plik", "maskuj", docx)


def _wrogie_pdf(plik_pdf: Path, katalog: Path) -> None:
    # Formularze PDF, z których każdy rysuje następny dziesięć razy.
    for poziomy in (3, 4, 5):
        formy = []
        for i in range(poziomy):
            nr = 5 + i
            cialo = b"/N Do " * 10 if i < poziomy - 1 else b"BT /F1 9 Tf (abc) Tj ET"
            nast = b"/XObject << /N %d 0 R >>" % (nr + 1) if i < poziomy - 1 else b""
            formy.append(
                strumien(
                    cialo,
                    b"/Type /XObject /Subtype /Form /BBox [0 0 9 9] /Resources << %b /Font << /F1 "
                    b"%d 0 R >> >>" % (nast, 5 + poziomy),
                )
            )
        obiekty = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 99 99] /Contents 4 0 R /Resources "
            b"<< /XObject << /N 5 0 R >> >> >>",
            strumien(b"/N Do " * 10),
            *formy,
            CZCIONKA,
        ]
        plik_pdf.write_bytes(pdf(obiekty))
        zmierz(f"PDF: formularze zagnieżdżone, {poziomy} poziomy", "tekst", plik_pdf)
    pdf_z_tresci(plik_pdf, "BT /F1 9 Tf (a) Tj ET " + " " * 80_000_000)
    zmierz("PDF: strumień 80 MB po rozpakowaniu", "tekst", plik_pdf)

    # Tekst PDF z połówką pary zastępczej w ToUnicode.
    cmap = (
        b"/CIDInit /ProcSet findresource begin begincmap 1 begincodespacerange <00> <ff> "
        b"endcodespacerange 1 beginbfchar <41> <d83d> endbfchar endcmap end"
    )
    obiekty = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 99 99] /Contents 4 0 R /Resources "
        b"<< /Font << /F1 5 0 R >> >> >>",
        strumien(b"BT /F1 9 Tf (Ab 44051401359) Tj ET"),
        CZCIONKA[:-2] + b"/ToUnicode 6 0 R >>",
        strumien(cmap),
    ]
    plik_pdf.write_bytes(pdf(obiekty))
    print("PDF z połówką emoji:", proba(lambda: repr(extract_text(plik_pdf))))
    for koncowka in ("txt", "docx"):
        cel = katalog / f"polowka.{koncowka}"
        print(
            f"   mask_file do .{koncowka}:",
            proba(lambda c=cel: mask_file(plik_pdf, c, maskujacy()).mapping),
        )


# --- OCR ----------------------------------------------------------------------------------------

ATRAPA = """#!{python}
# Atrapa tesseracta: zapisuje stały tekst i liczy wywołania.
import pathlib, sys
if "--list-langs" in sys.argv:
    print("List of available languages (2):\\npol\\neng"); sys.exit()
if "--version" in sys.argv:
    print("tesseract 5.3.0"); sys.exit()
with open("{dziennik}", "a") as log:
    log.write("wywołanie\\n")
pathlib.Path(sys.argv[2] + ".txt").write_text("Umowę podpisał Jan Kowalski, PESEL 44051401359")
"""


def czesc_ocr(katalog: Path) -> None:
    """Logika OCR z atrapą tesseracta i Ghostscripta."""
    from PIL import Image

    obraz = katalog / "skan.png"
    Image.new("L", (60, 40), 255).save(obraz)
    print("tesseract na tej maszynie:", ocr.ocr_available())
    if not ocr.ocr_available():
        print("  bez programu:", proba(lambda: extract_text(obraz)))
    bin_ = katalog / "bin"
    bin_.mkdir(exist_ok=True)
    dziennik = katalog / "wywolania.txt"
    atrapa = bin_ / "tesseract"
    atrapa.write_text(ATRAPA.format(python=sys.executable, dziennik=dziennik), encoding="utf-8")
    atrapa.chmod(0o755)
    slad = katalog / "gs-uruchomiony.txt"
    gs = bin_ / "gs"
    gs.write_text(
        f'#!/bin/sh\n[ "$1" = --version ] && exit 0\necho "$@" >> \'{slad}\'\nexit 1\n',
        encoding="utf-8",
    )
    gs.chmod(0o755)
    stare = os.environ["PATH"]
    os.environ["PATH"] = f"{bin_}{os.pathsep}{stare}"
    ocr.ocr_available.cache_clear()

    def wywolan() -> int:
        ile = len(dziennik.read_text(encoding="utf-8").splitlines()) if dziennik.exists() else 0
        dziennik.unlink(missing_ok=True)
        return ile

    try:
        print("atrapa dostępna:", ocr.ocr_available())
        dst = katalog / "skan-kopia.txt"
        mask_file(obraz, dst, maskujacy())
        print("  PNG ->", dst.read_text(encoding="utf-8"), "| wywołań", wywolan())
        strony = [Image.new("L", (60, 40), 255) for _ in range(3)]
        tif = katalog / "skan.tif"
        strony[0].save(tif, save_all=True, append_images=strony[1:])
        print("  TIFF, 3 strony -> znaków", len(extract_text(tif)), "| wywołań", wywolan())
        src = katalog / "mieszany.pdf"
        zbuduj_pdf(src)
        extract_text(src)
        print("  PDF: strona tekstowa i strona-skan -> wywołań", wywolan())
        pusty = katalog / "pusty.pdf"
        pdf_z_tresci(pusty, "0 0 10 10 re f")
        kopia = katalog / "pusty.txt"
        wynik = proba(lambda: mask_file(pusty, kopia, maskujacy()).mapping)
        zapisane = repr(kopia.read_text()) if kopia.exists() else "brak"
        print("  PDF z samą grafiką wektorową ->", wynik, "| kopia:", zapisane)
        eps = katalog / "udaje.png"
        eps.write_text(
            "%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 10 10\n%%EndComments\nshowpage\n%%EOF\n",
            encoding="utf-8",
        )
        print("  EPS nazwany .png ->", proba(lambda: extract_text(eps)))
        print("    Ghostscript uruchomiony na pliku:", slad.exists())
        if slad.exists():
            print("    argumenty:", slad.read_text(encoding="utf-8")[:160])
    finally:
        os.environ["PATH"] = stare
        ocr.ocr_available.cache_clear()


# --- RAG ----------------------------------------------------------------------------------------


def czesc_rag(_: Path) -> None:
    """Indeksowanie ustępów i maskowanie dokumentów Haystack."""

    def nowy(store: InMemoryMappingStore) -> Anonymizer:
        klucz = Pseudonyms(b"k" * 32, collisions=store.collisions)
        return Anonymizer(default_guards(with_ner=False), pseudonyms=klucz)

    store = InMemoryMappingStore()
    a = nowy(store)
    ustep = "Umowę podpisał Jan Kowalski, PESEL 44051401359."
    raz = a.index_chunks([ustep, ustep, "", ustep], store)
    ile = len(store)
    dwa = a.index_chunks([ustep], store)
    znow = a.index_chunks(raz.texts, store)
    print("duplikaty mają ten sam tekst:", len({raz.texts[0], raz.texts[1], raz.texts[3]}) == 1)
    print("ponowne indeksowanie bez zmian:", dwa.texts[0] == raz.texts[0], len(store) == ile)
    print("indeksowanie już zamaskowanych bez zmian:", znow.texts == raz.texts, len(store) == ile)
    print("mapowania odtwarzają ustępy:",
          all(Anonymizer.restore(t, m) == o for t, m, o in zip(
              raz.texts, raz.mappings, [ustep, ustep, "", ustep], strict=True)))  # fmt: skip
    print("pytanie trafia w token:", a.mask_query("Co podpisał Kowalski?", store).anonymized)

    print("\n## Podział co N znaków z zakładką 40, potem index_chunks")
    osoby = [
        ("Jan Kowalski", "jan.kowalski@example.pl"),
        ("Anna Wichrowska", "a.wichrowska@example.pl"),
    ]
    p = Miejsca()
    akapity = [
        f"Umowę nr {i} podpisał(a) {osoby[i % 2][0]}, {p(str(i))}, e-mail {osoby[i % 2][1]}, "
        "a strony ustaliły termin zapłaty na trzydzieści dni od doręczenia faktury."
        for i in range(60)
    ]
    dokument = "\n".join(akapity)
    for dlugosc in (200, 500, 1000):
        ustepy = [dokument[i : i + dlugosc] for i in range(0, len(dokument), dlugosc - 40)]
        wynik = nowy(InMemoryMappingStore()).index_chunks(ustepy, InMemoryMappingStore())
        reszta = "\n".join(wynik.texts)
        kawalki = {
            m[0]
            for numer in p.numery.values()
            for k in range(6, 12)
            for m in re.finditer(rf"(?<!\d)(?:{numer[:k]}|{numer[-k:]})(?!\d)", reszta)
        }
        slowa = re.findall(r"Kowal\w*|Wichr\w*|\w*owski\b|\w*owska\b|@example\.pl", reszta)
        print(f"  {dlugosc} znaków, {len(ustepy)} ustępów: jawne kawałki PESEL {len(kawalki)} "
              f"{sorted(kawalki)[:3]}, nazwisk i adresów {len(slowa)} {slowa[:4]}")  # fmt: skip
    caly = nowy(InMemoryMappingStore()).index_chunks([dokument], InMemoryMappingStore()).texts[0]
    print("  bez podziału: jawnych PESEL", sum(n in caly for n in p.numery.values()))

    print("\n## Haystack: meta")
    try:
        from haystack import Document
        from haystack.utils import Secret

        from polanon.integrations.haystack import PolanonDocumentMasker, PolanonRestorer
    except ModuleNotFoundError as exc:
        print("pominięte:", exc)
        return
    sklep = InMemoryMappingStore()
    masker = PolanonDocumentMasker(store=sklep, key=Secret.from_token("ab" * 32))
    meta = {
        "pesel_tekst": "44051401359",
        "pesel": 44051401359,
        "telefon": 601234567,
        "data_urodzenia": "1985-03-12",
        "data_urodzenia_obiekt": datetime.date(1985, 3, 12),
        "nazwisko": "Wichrowski",
        "author": "Jan Kowalski",
        "file_path": "/home/jan.kowalski/umowa_Jan_Kowalski.pdf",
        "sciezka": Path("/dane/Jan Kowalski.pdf"),
        "page_number": 3,
    }
    doc = Document(content="Umowę podpisał Jan Kowalski.", meta=meta)
    wynik = masker.run([doc])["documents"][0]
    print("  content:", wynik.content)
    for pole, wartosc in wynik.meta.items():
        print(f"  {pole:<24}{wartosc!r}")
    print("  blob i embedding odrzucone:",
          proba(lambda: masker.run([Document(content="a", embedding=[0.1])])))  # fmt: skip
    wrocil = PolanonRestorer(store=sklep).run(documents=[wynik])["documents"][0]
    print("  odtworzone content:", wrocil.content)
    pary = [
        Document(content="Dzwonił Jan Kowalski."),
        Document(content="Dzwonił Jana Kowalskiego."),
    ]
    ids = [d.id for d in masker.run(pary)["documents"]]
    print("  różne dokumenty, ten sam id po masce:", ids[0] == ids[1])
    wlasne = [
        Document(id="Jan Kowalski", content="a"),
        Document(id="Jana Kowalskiego", content="b"),
    ]
    print("  własne id po masce:", [d.id for d in masker.run(wlasne)["documents"]])


CZESCI: dict[str, Callable[[Path], None]] = {
    "docx": czesc_docx,
    "xlsx": czesc_xlsx,
    "pdf": czesc_pdf,
    "struktura": czesc_struktura,
    "wrogie": czesc_wrogie,
    "bomby": czesc_bomby,
    "ocr": czesc_ocr,
    "rag": czesc_rag,
}


def main() -> None:
    """Uruchom wybraną część."""
    parser = argparse.ArgumentParser(description="Próby audytu R06 (dokumenty i RAG)")
    parser.add_argument("czesc", choices=[*CZESCI, "pliki"])
    parser.add_argument("katalog", nargs="?", help="gdzie zapisać pliki; domyślnie tymczasowy")
    args = parser.parse_args()
    if args.czesc == "pliki":
        katalog = Path(args.katalog or Path(tempfile.gettempdir()) / "polanon-r06")
        katalog.mkdir(parents=True, exist_ok=True)
        zbuduj_docx(katalog / "miejsca.docx")
        scisly_docx(katalog / "strict.docx")
        zbuduj_xlsx(katalog / "miejsca.xlsx")
        zbuduj_pdf(katalog / "miejsca.pdf")
        print(*sorted(katalog.iterdir()), sep="\n")
        return
    if args.katalog:
        Path(args.katalog).mkdir(parents=True, exist_ok=True)
        CZESCI[args.czesc](Path(args.katalog))
        return
    with tempfile.TemporaryDirectory() as tymczasowy:
        CZESCI[args.czesc](Path(tymczasowy))


if __name__ == "__main__":
    main()
