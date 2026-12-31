"""Documents the polanon.docs tests build for themselves, with invented data only."""

import io
import zipfile
from pathlib import Path


def pdf_with_text(path: Path, text: str) -> None:
    """Write a minimal one-page PDF whose content stream draws `text`.

    Built by hand rather than with a library, because pypdf reads PDFs and the writers that create
    them are not dependencies of this project.
    """
    body = io.BytesIO()
    offsets: dict[int, int] = {}
    content = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode("latin-1")

    def obj(number: int, payload: bytes) -> None:
        offsets[number] = body.tell()
        body.write(f"{number} 0 obj\n".encode())
        body.write(payload)
        body.write(b"\nendobj\n")

    body.write(b"%PDF-1.4\n")
    obj(1, b"<< /Type /Catalog /Pages 2 0 R >>")
    obj(2, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    obj(
        3,
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 200] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
    )
    obj(4, b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream")
    obj(5, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    start_xref = body.tell()
    body.write(b"xref\n0 6\n0000000000 65535 f \n")
    for number in range(1, 6):
        body.write(f"{offsets[number]:010d} 00000 n \n".encode())
    body.write(b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n")
    body.write(f"{start_xref}\n%%EOF\n".encode())
    path.write_bytes(body.getvalue())


def with_member(path: Path, name: str, size: int) -> None:
    """Add `size` zero bytes as a member of an archive; zeros compress to almost nothing."""
    with zipfile.ZipFile(path, "a", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, b"\0" * size)


def archive_text(path: Path) -> str:
    """Every member of an Office file, decoded as far as it is text: what unzipping it shows."""
    with zipfile.ZipFile(path) as archive:
        return "\n".join(
            archive.read(name).decode("utf-8", errors="replace") for name in archive.namelist()
        )


def workbook_of(path: Path, rows: str, *, strings: str = "", after: str = "") -> None:
    """Write a workbook whose one sheet holds this XML: its rows, and what follows them."""
    from openpyxl import Workbook

    workbook = Workbook()
    workbook.active["A1"] = "x"
    workbook.save(str(path))
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    parts = {
        "xl/worksheets/sheet1.xml": (
            f'<worksheet xmlns="{main}"><sheetData>{rows}</sheetData>{after}</worksheet>'
        ),
        "xl/sharedStrings.xml": f'<sst xmlns="{main}">{strings or "<si><t>x</t></si>"}</sst>',
    }
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            if name == "[Content_Types].xml" and b"sharedStrings" not in data:
                kind = (
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"
                )
                part = f'<Override PartName="/xl/sharedStrings.xml" ContentType="{kind}"/></Types>'
                data = data.replace(b"</Types>", part.encode())
            archive.writestr(name, parts.pop(name, data))
        for name, text in parts.items():
            archive.writestr(name, text)


def pdf_of(path: Path, *pages: str, annotations: tuple[str, ...] = (), scans: int = 0) -> None:
    """Write a PDF with a page for each content stream, then `scans` pages that are pictures.

    The annotations, each the inside of a dictionary, stand on the first page.
    """
    objects: list[bytes] = [b"", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []

    def add(data: bytes) -> int:
        objects.append(data)
        return len(objects)

    def stream(data: bytes, keys: str = "") -> int:
        return add(b"<< /Length %d %b >>\nstream\n%b\nendstream" % (len(data), keys.encode(), data))

    notes = [add(f"<< /Type /Annot /Rect [0 0 9 9] {note} >>".encode()) for note in annotations]
    picture = "/Type /XObject /Subtype /Image /Width 20 /Height 10 /ColorSpace /DeviceGray"
    image = stream(b"\xff" * 200, picture + " /BitsPerComponent 8") if scans else 3
    for number, content in enumerate([*pages, *["q 200 0 0 100 0 0 cm /Im1 Do Q"] * scans]):
        listed = " ".join(f"{note} 0 R" for note in notes) if number == 0 else ""
        drawn = f"/XObject << /Im1 {image} 0 R >>" if number >= len(pages) else ""
        body = stream(content.encode("cp1252"))
        kids.append(
            add(
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {body} 0 R "
                f"/Annots [{listed}] /Resources << /Font << /F1 3 0 R >> {drawn} >> >>".encode()
            )
        )
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = b"<< /Type /Pages /Kids [%b] /Count %d >>" % (
        b" ".join(b"%d 0 R" % kid for kid in kids),
        len(kids),
    )
    out = io.BytesIO(b"%PDF-1.7\n")
    out.seek(0, io.SEEK_END)
    offsets = []
    for number, data in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n%b\nendobj\n" % (number, data))
    start = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    out.writelines(b"%010d 00000 n \n" % offset for offset in offsets)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objects) + 1))
    out.write(b"startxref\n%d\n%%%%EOF\n" % start)
    path.write_bytes(out.getvalue())


def pdf_lines(*lines: tuple[int, int, str]) -> str:
    """Draw each text at its place on a page: x, y and the text."""
    return "".join(f"BT /F1 10 Tf 1 0 0 1 {x} {y} Tm ({text}) Tj ET\n" for x, y, text in lines)


WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def docx_of(path: Path, body: str, parts: dict[str, tuple[str, str, bytes]] | None = None) -> None:
    """Write a DOCX with this XML for its body, and more parts: name -> (kind, type, data).

    `kind` is the last word of the relationship that leads to the part, or empty for none.
    """
    from docx import Document

    empty = io.BytesIO()
    Document().save(empty)
    links = types = ""
    for number, (name, (kind, content_type, _)) in enumerate((parts or {}).items(), 90):
        if kind:
            target = f'Target="/{name}"'
            links += f'<Relationship Id="rId{number}" Type="{OFFICE}/{kind}" {target}/>'
        types += f'<Override PartName="/{name}" ContentType="{content_type}"/>'
    document = (
        f'<w:document xmlns:w="{WORD}" xmlns:r="{OFFICE}"><w:body>{body}</w:body></w:document>'
    )
    with zipfile.ZipFile(empty) as old, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as new:
        for name in old.namelist():
            data = old.read(name)
            if name == "word/document.xml":
                data = document.encode()
            elif name == "word/_rels/document.xml.rels":
                data = data.replace(b"</Relationships>", links.encode() + b"</Relationships>")
            elif name == "[Content_Types].xml":
                data = data.replace(b"</Types>", types.encode() + b"</Types>")
            new.writestr(name, data)
        for name, (_, _, data) in (parts or {}).items():
            new.writestr(name, data)
