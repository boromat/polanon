"""The pages of a PDF or of a picture as they are shown, and where on them each character stands.

What :mod:`polanon.docs.blackout` covers is found here. A page is read by the engine that also draws
it, PDFium, so the place a character is said to have is the place it is drawn at. Whatever a page
shows that is no character of its text, a picture, letters drawn as lines, a character its font
gives no letter for, is read by OCR, and covered whole where there is no OCR to read it.

Places are in points from the top left corner of the page as it is shown, turned and cropped.
"""

from __future__ import annotations

import ctypes
import itertools
import math
import re
import unicodedata
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NamedTuple

from polanon.docs import _pdf, ocr
from polanon.docs._cells import TooMuchError

#: Why more was covered than a value: see :class:`polanon.docs.Widened`.
UNREADABLE_TEXT = "unreadable_text"
VALUE_NOT_LOCATED = "value_not_located"
PICTURE_NOT_READ = "picture_not_read"
OCR_UNSURE = "ocr_unsure"
OCR_READ_NOTHING = "ocr_read_nothing"

#: The most pages a file is blacked out with.
MAX_PAGES = 500
#: The most pixels a page is drawn with: A4 at 600 dpi is about 35 million.
MAX_PAGE_PIXELS = ocr.MAX_OCR_PIXELS
#: The most pixels a picture inside a PDF may have, since drawing the page unpacks it: A4 scanned at
#: 1200 dpi is about 140 million.
MAX_PICTURE_PIXELS = 200_000_000

#: OCR reads a page drawn with at least this many dots per inch: what tesseract asks for.
_OCR_DPI = 300
#: How sure of a word tesseract has to be, of 100, for the word to be trusted.
_SURE = 50


class Box(NamedTuple):
    """A rectangle on a page."""

    left: float
    top: float
    right: float
    bottom: float

    def padded(self, x: float, y: float) -> Box:
        """The box with this much more room on either side of it, and above and below it."""
        return Box(self.left - x, self.top - y, self.right + x, self.bottom + y)

    def holds_the_middle_of(self, other: Box) -> bool:
        """Whether the middle of another box lies in this one."""
        x, y = (other.left + other.right) / 2, (other.top + other.bottom) / 2
        return self.left <= x <= self.right and self.top <= y <= self.bottom


def union(boxes: Iterable[Box]) -> Box:
    """The smallest box around all the boxes, of which there is at least one."""
    lefts, tops, rights, bottoms = zip(*boxes, strict=True)
    return Box(min(lefts), min(tops), max(rights), max(bottoms))


class Char(NamedTuple):
    """A character as a page shows it: its place, None where that is not known, and its line."""

    text: str
    box: Box | None
    line: int


@dataclass
class View:
    """A text read off a page, and the character on the page behind each of its own."""

    chars: list[Char]
    text: str = field(init=False)
    at: list[int] = field(init=False)

    def __post_init__(self) -> None:
        """Put the words together that the layout of the page took apart."""
        raw = "".join(char.text for char in self.chars)
        self.text = _pdf.tidied(raw)
        self.at = _aligned(raw, self.text)

    def boxes(self, first: int, last: int) -> tuple[list[Box], bool] | None:
        """Return a box for each line of a stretch of the text, and whether each is the value's own.

        A value is covered line by line and not letter by letter, so the boxes do not tell the
        widths of its letters. Where a character has no place, its whole line is covered; where the
        line has none either, None is returned.
        """
        behind = [at for at in self.at[first:last] if at >= 0]
        lines: dict[int, list[Box | None]] = {}
        for char in self.chars[min(behind) : max(behind) + 1] if behind else []:
            if not char.text.isspace() and unicodedata.category(char.text) != "Cf":
                lines.setdefault(char.line, []).append(char.box)
        found, exact = [], True
        for line, boxes in lines.items():
            known = [box for box in boxes if box is not None]
            if len(known) < len(boxes):
                exact = False
                known = self.line(line)
            if not known:
                return None
            found.append(union(known))
        return found, exact

    def line(self, number: int) -> list[Box]:
        """The places of the characters of a line."""
        return [char.box for char in self.chars if char.line == number and char.box is not None]


@dataclass
class Page:
    """What was read off a page, and what of it is covered whatever its text says.

    Attributes:
        width: in points, as the page is shown.
        height: likewise.
        views: its texts, each with the places of its characters: its text layer, and what OCR read.
        other: the text as :func:`polanon.docs.extract_text` reads it, where it reads otherwise.
        covered: what could not be read, each with the reason.
        ocr: whether OCR read the page.
    """

    width: float
    height: float
    views: list[View] = field(default_factory=list)
    other: str = ""
    covered: list[tuple[Box, str]] = field(default_factory=list)
    ocr: bool = False

    @property
    def whole(self) -> Box:
        """The page from edge to edge."""
        return Box(0, 0, self.width, self.height)


class OcrNeededError(Exception):
    """A page says what it says in a picture, and OCR is not installed."""


def _aligned(raw: str, tidied: str) -> list[int]:
    """Return the place in `raw` of every character of `tidied`, -1 for a blank.

    :func:`polanon.docs._pdf.tidied` takes out blanks and the hyphens of broken words, and changes
    nothing else, so the rest stands in the same order in both.
    """
    places = []
    at = 0
    for char in tidied:
        if char.isspace():
            places.append(-1)
            continue
        while raw[at] != char:
            at += 1
        places.append(at)
        at += 1
    return places


# --- what OCR reads ---


def read_by_ocr(
    page: Page, image: Any, known: Callable[[Box], bool] = lambda box: False
) -> list[Box]:
    """Add what OCR reads on the picture of a page to it, and return the place of every word.

    Args:
        page: the page.
        image: the page as it is shown, which is what the words are found on.
        known: whether the text of the page has the characters at a place, so a word OCR is unsure
            of there is no loss.
    """
    across, down = page.width / image.width, page.height / image.height
    chars: list[Char] = []
    boxes = []
    line, before = 0, None
    for word in ocr.ocr_words(image):
        if before is not None:
            line += word.line != before
            chars.append(Char(" " if word.line == before else "\n", None, line))
        before = word.line
        left, top, right, bottom = word.box
        room = 0.15 * (bottom - top) * down
        box = Box(left * across, top * down, right * across, bottom * down).padded(room, room)
        boxes.append(box)
        chars += [Char(letter, box, line) for letter in word.text]
        unsure = word.confidence < _SURE and any(letter.isalnum() for letter in word.text)
        if unsure and not known(box):
            page.covered.append((box, OCR_UNSURE))
    page.ocr = True
    if chars:
        page.views.append(View(chars))
    return boxes


def _is_plain(image: Any) -> bool:
    """Whether a picture is of one colour from edge to edge, so it shows nothing."""
    extrema = image.getextrema()
    bands = extrema if isinstance(extrema[0], tuple) else (extrema,)
    return all(low == high for low, high in bands)


def _on_white(image: Any) -> Any:
    """A picture of the same pixels and nothing else, in grey where it has no colour.

    What is transparent is white, as a page shows it, so a colour hidden under it is gone; and the
    notes a file keeps beside its pixels, which Pillow would write again, are left behind.
    """
    from PIL import Image, ImageChops

    if image.mode == "L":
        clean = Image.new("L", image.size)
        clean.paste(image)
        return clean
    clean = Image.new("RGB", image.size, "white")
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        image = image.convert("RGBA")
        clean.paste(image, mask=image.getchannel("A"))
    else:
        clean.paste(image.convert("RGB"))
    red, green, blue = clean.split()
    if ImageChops.difference(red, green).getbbox() or ImageChops.difference(red, blue).getbbox():
        return clean
    return red


# --- a picture ---


class PicturePages:
    """A picture, a page for each page of a TIFF."""

    def __init__(self, path: Path, dpi: int) -> None:
        """Open the picture.

        Raises:
            OcrNeededError: without OCR, which is all that can read it.
        """
        from PIL import Image

        if not ocr.ocr_available():
            raise OcrNeededError
        self._image = Image.open(path)
        self._dpi = dpi
        frames = getattr(self._image, "n_frames", 1) if self._image.format == "TIFF" else 1
        self.count: int = _within_pages(frames)

    def close(self) -> None:
        """Close the file."""
        self._image.close()

    def read(self, number: int) -> Page:
        """Return what OCR reads on the picture."""
        image = self._shown(number)
        width, height = self._size(image)
        page = Page(width, height)
        if not _is_plain(image) and not read_by_ocr(page, image):
            page.covered.append((page.whole, OCR_READ_NOTHING))
        return page

    def image(self, number: int) -> Any:
        """Return the picture, with no more dots per inch than were asked for."""
        image = self._shown(number)
        width, height = (math.ceil(side * self._dpi / 72) for side in self._size(image))
        return image.resize((width, height)) if width < image.width else image

    def _shown(self, number: int) -> Any:
        from PIL import ImageOps

        self._image.seek(number)
        _refuse_past(MAX_PAGE_PIXELS, *self._image.size)
        return _on_white(ImageOps.exif_transpose(self._image))

    def _size(self, image: Any) -> tuple[float, float]:
        """The size in points: what the file says of its dots, or else as long as a sheet of A4.

        72 dots per inch is what a program writes that knows nothing of them, such as a phone.
        """
        dots = self._image.info.get("dpi", (0, 0))[0]
        scale = 72 / float(dots) if 72 < dots <= 1200 else 842 / max(image.size)
        return image.width * scale, image.height * scale


def _within_pages(count: int) -> int:
    if count > MAX_PAGES:
        raise TooMuchError
    return count


def _refuse_past(limit: int, width: float, height: float) -> None:
    if width * height > limit:
        raise ocr.ImageTooLargeError(f"{width:.0f}x{height:.0f} pixels")


# --- a PDF ---

#: PDFium gives a place on the page in whole pixels, so it is asked for on a page this many wide.
_FINE = 10_000_000
#: The characters PDFium gives for one it has no letter for.
_NO_LETTER = frozenset({0, 0xFFFD, 0xFFFE, 0xFFFF})
_HYPHEN = 2


class PdfPages:
    """A PDF, its fields and notes made a part of its pages as they are shown.

    PDFium is not made for threads: the caller lets one in at a time.
    """

    def __init__(self, path: Path, dpi: int) -> None:
        """Open the file with PDFium, which draws it, and pypdf, which reads what it is made of."""
        import pypdfium2
        from pypdf import PdfReader

        self._dpi = dpi
        self._reader = PdfReader(str(path))
        _within_pages(len(self._reader.pages))
        self._pdf = pypdfium2.PdfDocument(str(path))
        self._pdf.init_forms()
        self.count: int = _within_pages(len(self._pdf))

    def close(self) -> None:
        """Close the file."""
        self._pdf.close()
        self._reader.close()

    def read(self, number: int) -> Page:
        """Return the text of a page with its places, and what on it is not read.

        Raises:
            OcrNeededError: for a page that is mostly a picture, without OCR.
        """
        import pypdfium2.raw as pdfium

        source = self._reader.pages[number]
        other = _apart(_pdf.page_text(source))
        drawn = self._pdf[number]
        if pdfium.FPDFPage_Flatten(drawn, pdfium.FLAT_NORMALDISPLAY) == pdfium.FLATTEN_FAIL:
            raise ValueError("the fields and notes of a page cannot be drawn on it")
        drawn.close()
        drawn = self._pdf[number]
        try:
            page = Page(*drawn.get_size())
            _refuse_past(MAX_PAGE_PIXELS, *(side * self._dpi / 72 for side in drawn.get_size()))
            place = _Places(drawn, page)
            chars, lost, seen = _characters(drawn, place)
            if chars:
                page.views.append(View(chars))
                if other.split() != page.views[0].text.split():
                    page.other = other
            pictures = list(_pictures(drawn, place, seen))
            if _pdf.draws_by_pattern(source):
                pictures.append((page.whole, page.whole))
            if pictures or lost:
                self._read_pictures(drawn, page, pictures, lost)
            return page
        finally:
            drawn.close()

    def _read_pictures(
        self,
        drawn: Any,
        page: Page,
        found: list[tuple[Box, Box]],
        lost: list[tuple[Box | None, int]],
    ) -> None:
        """Read by OCR what the text of a page leaves out, or cover it where there is no OCR."""
        area = page.width * page.height
        dpi = max(self._dpi, min(_OCR_DPI, 72 * math.sqrt(ocr.MAX_OCR_PIXELS / area) - 1))
        image = self._draw(drawn, dpi)
        pictures = [room for box, room in found if not _is_plain_at(image, page, box)]
        if not pictures and not lost:
            return
        words: list[Box] = []
        if ocr.ocr_available():
            text = [char.box for view in page.views for char in view.chars if char.box]
            unread = pictures + [box for box, _ in lost if box]

            def known(word: Box) -> bool:
                return any(box.holds_the_middle_of(word) for box in text) and not any(
                    box.holds_the_middle_of(word) for box in unread
                )

            words = read_by_ocr(page, image, known)
            if not words:  # not even the page's own text: nothing says what the pictures hold
                unread = pictures if page.views else [page.whole]
                page.covered += [(box, OCR_READ_NOTHING) for box in unread]
        elif _share(page, pictures) > 0.5:
            raise OcrNeededError
        else:
            page.covered += [(box, PICTURE_NOT_READ) for box in pictures]
        for box, line in lost:
            if box is None or not any(word.holds_the_middle_of(box) for word in words):
                around = page.views[0].line(line)
                where = union(around) if around else page.whole
                page.covered.append((where, UNREADABLE_TEXT))

    def image(self, number: int) -> Any:
        """Return the page as it is shown, drawn with the dots per inch asked for."""
        drawn = self._pdf[number]
        try:
            return self._draw(drawn, self._dpi)
        finally:
            drawn.close()

    def _draw(self, drawn: Any, dpi: float) -> Any:
        bitmap = drawn.render(scale=dpi / 72, draw_annots=False, may_draw_forms=False)
        try:
            return _on_white(bitmap.to_pil())
        finally:
            bitmap.close()


def _is_plain_at(image: Any, page: Page, box: Box) -> bool:
    """Whether a page shows one colour alone at a place, or the place is off the page."""
    across, down = image.width / page.width, image.height / page.height
    left, top = max(0, math.floor(box.left * across)), max(0, math.floor(box.top * down))
    right = min(image.width, math.ceil(box.right * across))
    bottom = min(image.height, math.ceil(box.bottom * down))
    return left >= right or top >= bottom or _is_plain(image.crop((left, top, right, bottom)))


def _share(page: Page, boxes: list[Box]) -> float:
    """How much of a page the boxes take, all together."""
    from PIL import Image, ImageDraw

    small = Image.new("L", (100, 100))
    draw = ImageDraw.Draw(small)
    for box in boxes:
        left, right = (min(max(x / page.width, 0), 1) * 100 for x in (box.left, box.right))
        top, bottom = (min(max(y / page.height, 0), 1) * 100 for y in (box.top, box.bottom))
        draw.rectangle((left, top, right, bottom), fill=255)
    return float(small.histogram()[255]) / 10_000


class _Places:
    """Turns a place in the file's own coordinates into one on the page as it is shown."""

    def __init__(self, drawn: Any, page: Page) -> None:
        self._drawn = drawn
        self._page = page

    def __call__(self, points: Iterable[tuple[float, float]]) -> Box:
        """The box around the points."""
        import pypdfium2.raw as pdfium

        x, y = ctypes.c_int(), ctypes.c_int()
        shown = []
        for across, up in points:
            if not pdfium.FPDF_PageToDevice(self._drawn, 0, 0, _FINE, _FINE, 0, across, up, x, y):
                raise ValueError("a place on the page cannot be worked out")
            shown.append((x.value * self._page.width / _FINE, y.value * self._page.height / _FINE))
        return union(Box(left, top, left, top) for left, top in shown)


def _apart(text: str) -> str:
    """A text with "fi" and its like, where the font has them as one character, in two."""
    return re.sub("[\ufb00-\ufb06]", lambda match: unicodedata.normalize("NFKC", match[0]), text)


_Lost = list[tuple[Box | None, int]]


def _characters(drawn: Any, place: _Places) -> tuple[list[Char], _Lost, list[Box]]:
    """Return the characters of a page, those with no letter known, and the places of them all.

    Those with no letter come as their place and line; the places are the blanks' as well.
    """
    import pypdfium2.raw as pdfium

    text = drawn.get_textpage()
    chars: list[Char] = []
    lost: _Lost = []
    seen: list[Box] = []
    line = 0
    try:
        for index in range(text.count_chars()):
            code = pdfium.FPDFText_GetUnicode(text, index)
            letter = chr(code)
            box = _place_of(text, index, place)
            if box is not None:
                seen.append(box)
            if pdfium.FPDFText_IsGenerated(text, index) == 1 or letter.isspace():
                if letter == "\n":
                    chars.append(Char("\n", None, line))
                    line += 1
                elif letter != "\r":
                    chars.append(Char(" ", None, line))
                continue
            if code == _HYPHEN:  # a word broken at the end of a line
                chars += [Char("-", box, line), Char("\n", None, line)]
                line += 1
                continue
            if code in _NO_LETTER or pdfium.FPDFText_HasUnicodeMapError(text, index) == 1:
                lost.append((box, line))
            if code in _NO_LETTER or unicodedata.category(letter) in ("Cc", "Cs"):
                letter = "\N{REPLACEMENT CHARACTER}"  # an emoji comes as two halves of a character
            chars += [Char(one, box, line) for one in _apart(letter)]
    finally:
        text.close()
    return chars, lost, seen


def _place_of(text: Any, index: int, place: _Places) -> Box | None:
    """The place of a character: as high as its font, and as wide as what is drawn of it.

    A font that is not in the file is drawn with another one, which PDFium slants itself for an
    italic. The places it gives are those of the upright letters, so the slant is added here.
    """
    import pypdfium2.raw as pdfium

    corners = []
    left, right, low, high = (ctypes.c_double() for _ in range(4))
    if pdfium.FPDFText_GetCharBox(text, index, left, right, low, high):
        corners += [(left.value, low.value), (right.value, high.value)]
    loose = pdfium.FS_RECTF()
    if pdfium.FPDFText_GetLooseCharBox(text, index, loose):
        corners += [(loose.left, loose.bottom), (loose.right, loose.top)]
    if not corners or not all(math.isfinite(side) for corner in corners for side in corner):
        return None
    if len({x for x, _ in corners}) == 1 or len({y for _, y in corners}) == 1:
        return None
    matrix = pdfium.FS_MATRIX()
    if not pdfium.FPDFText_GetMatrix(text, index, matrix):
        return None
    em = pdfium.FPDFText_GetFontSize(text, index)
    slant = _slant(pdfium.FPDFTextObj_GetFont(pdfium.FPDFText_GetTextObject(text, index)))
    above, below = 0.8 * slant * em, -0.25 * slant * em
    corners += [
        (x + reach * matrix.a, y + reach * matrix.b) for x, y in corners for reach in (above, below)
    ]
    if not all(math.isfinite(side) for corner in corners for side in corner):
        return None
    box = place(corners)
    size = max(box.right - box.left, box.bottom - box.top)
    return box.padded(0.1 * size, 0.05 * size)


def _slant(font: Any) -> float:
    """How far to the right a letter of a font may lean for each point of its height.

    PDFium leans by the angle the file states and by no more than 30 degrees, which is also what is
    taken where the angle is not known.
    """
    import pypdfium2.raw as pdfium

    angle = ctypes.c_int()
    known = font and pdfium.FPDFFont_GetItalicAngle(font, angle)
    return math.tan(math.radians(min(abs(angle.value), 30) if known else 30))


# --- what a page draws that is no text ---

_Matrix = tuple[float, float, float, float, float, float]

#: Drawings inside drawings, past which one is taken for a picture as a whole.
_DEEPEST = 12
#: A box or a rule is drawn with no more points than these.
_POINTS_OF_A_BOX = 5
#: A frame with round corners is longer than this, in points, and either four times as long as it is
#: high or this high, and so is no letter.
_FRAME = 40
_LARGE_FRAME = 150
#: A drawing with more points than this is not looked into.
_MANY_POINTS = 100_000


def _pictures(drawn: Any, place: _Places, seen: list[Box]) -> Iterator[tuple[Box, Box]]:
    """The places of the pictures of a page, and of the drawings that may be letters.

    Each comes with what to cover for it, which has room for what is drawn past the place PDFium
    gives: the width of a line, and the slant of a letter.

    Text is one of them where none of its characters is among those `seen`: it is drawn, and the
    text of the page leaves it out.
    """
    import pypdfium2.raw as pdfium

    at = 0

    def among(box: Box) -> bool:
        """Whether a character seen stands on this text; the next text mostly follows it."""
        nonlocal at
        middle = (box.top + box.bottom) / 2
        for index in itertools.chain(range(at, len(seen)), range(at)):
            one = seen[index]
            if one.left < box.right and box.left < one.right and one.top < middle < one.bottom:
                at = index
                return True
        return False

    def inside(
        count: int, item: Callable[[int], Any], outer: list[_Matrix]
    ) -> Iterator[tuple[Box, Box]]:
        for index in range(count):
            thing = item(index)
            kind = pdfium.FPDFPageObj_GetType(thing)
            if kind == pdfium.FPDF_PAGEOBJ_PATH:
                wide = ctypes.c_float()
                pdfium.FPDFPageObj_GetStrokeWidth(thing, wide)
                line = wide.value * _scale([_matrix(thing), *outer])
                for points in _letters_in(thing, outer):
                    box = place(points)
                    box = box.padded(min(box.bottom - box.top, 20), 2)
                    yield box, box.padded(line, line)
                continue
            if kind == pdfium.FPDF_PAGEOBJ_FORM and len(outer) < _DEEPEST:
                yield from inside(
                    pdfium.FPDFFormObj_CountObjects(thing),
                    lambda at, form=thing: pdfium.FPDFFormObj_GetObject(form, at),  # type: ignore[misc]
                    [_matrix(thing), *outer],
                )
                continue
            if kind == pdfium.FPDF_PAGEOBJ_IMAGE:
                width, height = ctypes.c_uint(), ctypes.c_uint()
                if pdfium.FPDFImageObj_GetImagePixelSize(thing, width, height):
                    _refuse_past(MAX_PICTURE_PIXELS, width.value, height.value)
            sides = [ctypes.c_float() for _ in range(4)]
            if not pdfium.FPDFPageObj_GetBounds(thing, *sides):
                raise ValueError("a picture on the page cannot be found")
            left, low, right, high = (side.value for side in sides)
            corners = [(left, low), (left, high), (right, low), (right, high)]
            box = place(_through(outer, corner) for corner in corners)
            if kind != pdfium.FPDF_PAGEOBJ_TEXT:
                yield box, box
            elif not among(box):
                em = ctypes.c_float()
                if not pdfium.FPDFTextObj_GetFontSize(thing, em):
                    raise ValueError("a text on the page cannot be measured")
                room = 0.6 * abs(em.value) * _scale([_matrix(thing), *outer])
                yield box, box.padded(room, room)

    yield from inside(
        pdfium.FPDFPage_CountObjects(drawn),
        lambda at: pdfium.FPDFPage_GetObject(drawn, at),
        [],
    )


def _matrix(thing: Any) -> _Matrix:
    import pypdfium2.raw as pdfium

    matrix = pdfium.FS_MATRIX()
    if not pdfium.FPDFPageObj_GetMatrix(thing, matrix):
        raise ValueError("a drawing on the page cannot be found")
    return (matrix.a, matrix.b, matrix.c, matrix.d, matrix.e, matrix.f)


def _scale(matrices: list[_Matrix]) -> float:
    """How many times larger the matrices make a drawing, in the direction they do so most."""
    scale = 1.0
    for a, b, c, d, _, _ in matrices:
        both, across = a * a + b * b + c * c + d * d, a * d - b * c
        scale *= math.sqrt((both + math.sqrt(max(both * both - 4 * across * across, 0))) / 2)
    return scale


def _through(matrices: list[_Matrix], point: tuple[float, float]) -> tuple[float, float]:
    """A point of a drawing inside others, as the page has it: the matrices, innermost first."""
    x, y = point
    for a, b, c, d, e, f in matrices:
        x, y = a * x + c * y + e, b * x + d * y + f
    return x, y


def _letters_in(path: Any, outer: list[_Matrix]) -> Iterator[list[tuple[float, float]]]:
    """The points of each shape of a drawing that is no box, rule or frame, so it may be a letter.

    A letter drawn as lines has a curve, a slant or more corners than a box has. The few that have
    none, such as a capital I, stand beside others, and what is covered reaches past each shape.
    """
    import pypdfium2.raw as pdfium

    fill, stroke = ctypes.c_int(), ctypes.c_int()
    if pdfium.FPDFPath_GetDrawMode(path, fill, stroke) and not fill.value and not stroke.value:
        return
    count = pdfium.FPDFPath_CountSegments(path)
    matrices = [_matrix(path), *outer]
    shape: list[tuple[float, float]] = []
    x, y = ctypes.c_float(), ctypes.c_float()
    for index in range(count):
        segment = pdfium.FPDFPath_GetPathSegment(path, index)
        if not pdfium.FPDFPathSegment_GetPoint(segment, x, y):
            raise ValueError("a drawing on the page cannot be read")
        kind = pdfium.FPDFPathSegment_GetType(segment)
        if kind == pdfium.FPDF_SEGMENT_MOVETO and count <= _MANY_POINTS:
            if _may_be_a_letter(shape):
                yield shape
            shape = []
        shape.append(_through(matrices, (x.value, y.value)))
    if _may_be_a_letter(shape):
        yield shape


def _may_be_a_letter(shape: list[tuple[float, float]]) -> bool:
    if len(shape) < 2:
        return False
    if len(shape) <= _POINTS_OF_A_BOX and all(
        abs(a[0] - b[0]) < 0.1 or abs(a[1] - b[1]) < 0.1 for a, b in itertools.pairwise(shape)
    ):
        return False
    lefts, ups = zip(*shape, strict=True)
    left, right, low, high = min(lefts), max(lefts), min(ups), max(ups)
    short, long = sorted((right - left, high - low))
    if long < _FRAME or (long < 4 * short and short < _LARGE_FRAME):
        return True
    # A frame keeps to its edges; a signature, as long as it may be, crosses the middle.
    return any(min(x - left, right - x, y - low, high - y) > 0.2 * short for x, y in shape)
