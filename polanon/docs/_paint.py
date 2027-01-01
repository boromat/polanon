"""Pages painted over and written as a PDF that holds their pixels and nothing else.

The file is written here byte by byte, and from a picture of each page alone, so it can hold no
text, font, field, note, attachment or property of the file it was made from: nothing but the
pixels ever reaches this module.
"""

from __future__ import annotations

import io
import math
import struct
from collections.abc import Iterable
from typing import Any, BinaryIO

from polanon.docs._pages import Box


def paint(image: Any, width: float, height: float, boxes: Iterable[Box]) -> None:
    """Make every pixel under the boxes black; they are in points of a page of this size.

    One more pixel is painted on every side: PDFium moves a letter to whole pixels when it draws it,
    so the letter can begin up to a pixel before its place.
    """
    from PIL import ImageDraw

    draw = ImageDraw.Draw(image)
    across, down = image.width / width, image.height / height
    black = 0 if image.mode == "L" else (0, 0, 0)
    for box in boxes:
        left, top = math.floor(box.left * across) - 1, math.floor(box.top * down) - 1
        right, bottom = math.ceil(box.right * across) + 1, math.ceil(box.bottom * down) + 1
        draw.rectangle((left, top, max(left, right), max(top, bottom)), fill=black)


class PictureFile:
    """A PDF written a page at a time, so no more than one page is in memory at once."""

    def __init__(self, out: BinaryIO) -> None:
        """Start the file. Its first two objects, which list the pages, are written last."""
        self._out = out
        self._places = [0, 0]
        self._pages: list[int] = []
        out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")

    def add(self, image: Any, width: float, height: float) -> None:
        """Add a page of this size, in points, that is this picture."""
        data, how = _packed(image)
        space = b"/DeviceGray" if image.mode == "L" else b"/DeviceRGB"
        picture = self._stream(
            b"/Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace %b "
            b"/BitsPerComponent 8 %b" % (image.width, image.height, space, how),
            data,
        )
        size = f"{width:.2f} {height:.2f}".encode()
        drawn = self._stream(b"", b"q %b 0 0 %b 0 0 cm /P Do Q" % tuple(size.split()))
        self._pages.append(
            self._object(
                b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %b] /Contents %d 0 R "
                b"/Resources << /XObject << /P %d 0 R >> >> >>" % (size, drawn, picture)
            )
        )

    def finish(self) -> None:
        """Write the list of the pages and where each object starts."""
        out = self._out
        self._places[0] = out.tell()
        out.write(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
        self._places[1] = out.tell()
        kids = b" ".join(b"%d 0 R" % page for page in self._pages)
        out.write(
            b"2 0 obj\n<< /Type /Pages /Kids [%b] /Count %d >>\nendobj\n" % (kids, len(self._pages))
        )
        start = out.tell()
        size = len(self._places) + 1
        out.write(b"xref\n0 %d\n0000000000 65535 f \n" % size)
        out.writelines(b"%010d 00000 n \n" % place for place in self._places)
        out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, start))

    def _object(self, data: bytes) -> int:
        self._places.append(self._out.tell())
        number = len(self._places)
        self._out.write(b"%d 0 obj\n%b\nendobj\n" % (number, data))
        return number

    def _stream(self, keys: bytes, data: bytes) -> int:
        return self._object(b"<< %b /Length %d >>\nstream\n%b\nendstream" % (keys, len(data), data))


def _packed(image: Any) -> tuple[bytes, bytes]:
    """The pixels packed, and how: without loss, or as a JPEG where that takes half the room.

    A page of text packs better without loss; a scan or a photo takes several times as much so.
    """
    bands = 1 if image.mode == "L" else 3
    png, jpeg = io.BytesIO(), io.BytesIO()
    image.save(png, "PNG")
    image.save(jpeg, "JPEG", quality=85)
    exact = _pixels_of(png.getvalue())
    if jpeg.tell() * 2 < len(exact):
        return jpeg.getvalue(), b"/Filter /DCTDecode"
    return exact, (
        b"/Filter /FlateDecode /DecodeParms "
        b"<< /Predictor 15 /Colors %d /BitsPerComponent 8 /Columns %d >>" % (bands, image.width)
    )


def _pixels_of(png: bytes) -> bytes:
    """The packed pixels of a PNG file, which a PDF holds as they are, without the rest of it."""
    found = []
    at = 8
    while at < len(png):
        (length,) = struct.unpack_from(">I", png, at)
        if png[at + 4 : at + 8] == b"IDAT":
            found.append(png[at + 8 : at + 8 + length])
        at += length + 12
    return b"".join(found)
