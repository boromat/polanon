"""A blacked-out copy gives nothing back: no text, no bytes of a value, no pixel of one.

Every PDF is made here, with invented data. Tesseract is stood in for but in the last test, which
runs where the program and its Polish data are installed.
"""

import io
import itertools
import json
import re
import sys
import types
import zlib

import pytest

from polanon import Anonymizer, MaskingUnavailableError, __main__, default_guards
from polanon.docs import (
    WIDENED_BECAUSE,
    BlackoutResult,
    UnsupportedFileError,
    Widened,
    blackout_file,
    mask_file,
    ocr,
)
from polanon.judge.mock import MockJudge
from tests.docs_files import pdf_lines, pdf_of

pypdf = pytest.importorskip("pypdf")
pdfium = pytest.importorskip("pypdfium2")
pytest.importorskip("PIL")

from PIL import Image, ImageChops, ImageDraw  # noqa: E402

from polanon.docs import _pages, blackout  # noqa: E402
from polanon.docs._paint import PictureFile, paint  # noqa: E402

PESEL = "50810112354"
DPI = 200
CONTRACT = (
    pdf_lines(
        (50, 760, "Umowa najmu"),
        (50, 700, "Najemca: Jan Kowalski, PESEL 50810112354, zwany dalej Najemca."),
        (50, 660, "Czynsz wynosi 1200 zl."),
    ),
    pdf_lines((50, 700, "Lokal jest wolny od wad.")),
    pdf_lines((50, 700, "Dnia 3 maja Kowalski oddal klucze.")),
)


@pytest.fixture(scope="module")
def anonymizer():
    return Anonymizer(default_guards(with_ner=False))


@pytest.fixture(autouse=True)
def without_ocr(monkeypatch):
    """Whether tesseract is on the machine changes what is covered, so a test says it is."""
    monkeypatch.setattr(ocr, "ocr_available", lambda: False)


def ocr_that_reads(monkeypatch, *words):
    """Stand in for tesseract: (text, confidence, line, box), the box in parts of the picture.

    Returns the sizes of the pictures it was given.
    """
    given = []

    def image_to_data(image, lang, output_type):
        assert (lang, output_type) == ("pol+eng", "dict")
        given.append(image.size)
        wide, high = image.size
        # A page, a block and a line have rows of their own, without a word.
        rows = [("", -1, 0, (0, 0, 1, 1)), *words]
        return {
            "text": [text for text, *_ in rows],
            "conf": [str(confidence) for _, confidence, *_ in rows],
            "block_num": [1] * len(rows),
            "par_num": [1] * len(rows),
            "line_num": [line for _, _, line, _ in rows],
            "left": [round(box[0] * wide) for *_, box in rows],
            "top": [round(box[1] * high) for *_, box in rows],
            "width": [round((box[2] - box[0]) * wide) for *_, box in rows],
            "height": [round((box[3] - box[1]) * high) for *_, box in rows],
        }

    fake = types.ModuleType("pytesseract")
    fake.image_to_data = image_to_data
    monkeypatch.setitem(sys.modules, "pytesseract", fake)
    monkeypatch.setattr(ocr, "ocr_available", lambda: True)
    return given


def drawn(path, page=0):
    """A page as a PDF viewer shows it, in grey."""
    with pdfium.PdfDocument(str(path)) as pdf:
        return pdf[page].render(scale=DPI / 72).to_pil().convert("L")


def uncovered(copy, ink):
    """The box around the pixels where `ink` has something drawn and the copy is not black."""
    marks = ink.point(lambda value: 255 if value < 250 else 0)
    return ImageChops.multiply(marks, copy).getbbox()


def box_of(copy, left, top, right, bottom):
    """A part of a page, given in parts of its size."""
    wide, high = copy.size
    return copy.crop(
        (round(left * wide), round(top * high), round(right * wide), round(bottom * high))
    )


def photo(size=(400, 300)):
    """A picture with something on it everywhere."""
    image = Image.new("L", size)
    image.putdata([(x * 7 + y * 13) % 251 for y in range(size[1]) for x in range(size[0])])
    return image


def with_picture(path, content, place, image=None):
    """A page of text with a picture on it at a place: x, y, width and height in points."""
    pdf_of(path, content)
    scan = io.BytesIO()
    file = PictureFile(scan)
    image = image or photo()
    file.add(image, image.width, image.height)
    file.finish()
    writer = pypdf.PdfWriter(clone_from=str(path))
    x, y, wide, high = place
    writer.pages[0].merge_transformed_page(
        pypdf.PdfReader(scan).pages[0], (wide / image.width, 0, 0, high / image.height, x, y)
    )
    writer.write(str(path))


# --- what the copy holds ---


def test_nothing_of_a_value_is_left_in_the_copy(tmp_path, anonymizer):
    source, copy = tmp_path / "umowa.pdf", tmp_path / "zaczerniona.pdf"
    note = "/Subtype /FreeText /Contents (Jan Kowalski) /T (Anna Nowak)"
    pdf_of(source, *CONTRACT, annotations=(note,))
    writer = pypdf.PdfWriter(clone_from=str(source))
    writer.add_metadata({"/Author": "Jan Kowalski", "/Title": "Umowa"})
    writer.add_attachment("dane.txt", b"PESEL 50810112354")
    writer.write(str(source))

    result = blackout_file(source, copy, anonymizer)

    reader = pypdf.PdfReader(str(copy))
    assert len(reader.pages) == result.pages == 3
    assert [page.extract_text() for page in reader.pages] == ["", "", ""]
    with pdfium.PdfDocument(str(copy)) as pdf:
        assert [page.get_textpage().count_chars() for page in pdf] == [0, 0, 0]
    assert reader.metadata is None
    assert reader.xmp_metadata is None
    assert reader.attachments == {}
    assert set(reader.trailer) == {"/Size", "/Root"}
    assert set(reader.trailer["/Root"]) == {"/Type", "/Pages"}
    for page in reader.pages:
        assert set(page) == {"/Type", "/Parent", "/MediaBox", "/Contents", "/Resources"}
        assert set(page["/Resources"]) == {"/XObject"}
    raw = copy.read_bytes()
    # Every stream unpacked as well: what a program that looks inside them would find.
    for packed in re.findall(rb"stream\n(.*?)\nendstream", raw, re.DOTALL):
        try:
            raw += zlib.decompress(packed)
        except zlib.error:
            raw += packed
    for value in ("Jan Kowalski", "Kowalski", "Jan", "Nowak", PESEL, "Umowa"):
        for encoding in ("utf-8", "utf-16-le", "utf-16-be"):
            assert value.encode(encoding) not in raw
            assert value.encode(encoding).hex().encode() not in raw.lower()


def test_every_pixel_of_a_value_is_black_and_the_rest_is_as_it_was(tmp_path, anonymizer):
    source, copy = tmp_path / "umowa.pdf", tmp_path / "zaczerniona.pdf"
    pdf_of(source, *CONTRACT)
    blackout_file(source, copy, anonymizer, dpi=DPI)
    # The same page with the values alone, each where it stands, tells where their ink is.
    with pdfium.PdfDocument(str(source)) as pdf:
        text = pdf[0].get_textpage()
        places = [text.get_charbox(text.search(value).get_next()[0])[0] for value in ("Jan", PESEL)]
    values = tmp_path / "wartosci.pdf"
    lines = zip(places, ("Jan Kowalski", PESEL), strict=True)
    pdf_of(values, pdf_lines(*((round(x), 700, value) for x, value in lines)))

    before, after, ink = drawn(source), drawn(copy), drawn(values)

    assert ink.getextrema()[0] < 60
    assert uncovered(before, ink) is not None
    assert uncovered(after, ink) is None
    changed = ImageChops.difference(before, after).point(lambda value: 255 if value > 2 else 0)
    assert ImageChops.multiply(changed, after).getbbox() is None  # what changed is black now
    left, top, _, bottom = changed.getbbox()
    line = 842 - 700
    assert (line - 14) * DPI / 72 < top < bottom < (line + 6) * DPI / 72
    assert left > 85 * DPI / 72
    assert drawn(source, 1).tobytes() == drawn(copy, 1).tobytes()


def test_a_surname_alone_on_a_later_page_is_covered(tmp_path, anonymizer):
    source, copy = tmp_path / "umowa.pdf", tmp_path / "zaczerniona.pdf"
    pdf_of(source, *CONTRACT)

    result = blackout_file(source, copy, anonymizer)

    assert result == BlackoutResult(
        pages=3,
        entity_counts={"PERSON": 2, "PESEL": 1},
        page_counts={1: {"PERSON": 1, "PESEL": 1}, 3: {"PERSON": 1}},
    )
    surname = tmp_path / "nazwisko.pdf"
    with pdfium.PdfDocument(str(source)) as pdf:
        text = pdf[2].get_textpage()
        x = text.get_charbox(text.search("Kowalski").get_next()[0])[0]
    pdf_of(surname, pdf_lines((round(x), 700, "Kowalski")))
    assert uncovered(drawn(copy, 2), drawn(surname)) is None


def test_the_result_holds_no_original_unless_it_is_asked_for(tmp_path, anonymizer):
    source, copy = tmp_path / "umowa.pdf", tmp_path / "zaczerniona.pdf"
    pdf_of(source, *CONTRACT)
    assert blackout_file(source, copy, anonymizer).mapping is None
    plain = copy.read_bytes()

    result = anonymizer.blackout_file(source, copy, with_mapping=True)

    assert result.mapping["<PESEL_1>"] == PESEL
    assert "Jan Kowalski" in result.mapping.values()
    assert "Kowalski" not in repr(result)
    assert PESEL not in repr(result)
    assert copy.read_bytes() == plain


def test_a_value_known_from_another_file_is_covered(tmp_path, anonymizer):
    source, copy = tmp_path / "aneks.pdf", tmp_path / "zaczerniona.pdf"
    pdf_of(source, pdf_lines((50, 700, "Oddal: Modrzew, lokal 7")))
    assert blackout_file(source, copy, anonymizer).entity_counts == {}
    known = {"<OSOBA_1>": "Piotr Modrzew"}
    assert blackout_file(source, copy, anonymizer, known).entity_counts == {"PERSON": 1}
    assert known == {"<OSOBA_1>": "Piotr Modrzew"}


# --- where a value is ---


def test_a_value_broken_over_two_lines_has_a_box_on_each(tmp_path, anonymizer):
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    lines = ((400, 700, "podpisal Jan Kowal-"), (50, 686, "ski w dniu odbioru"))
    pdf_of(source, pdf_lines(*lines))

    result = blackout_file(source, copy, anonymizer)

    assert result.entity_counts == {"PERSON": 1}
    after = drawn(copy)
    assert box_of(after, 445 / 595, 135 / 842, 480 / 595, 141 / 842).getextrema() == (0, 0)
    assert box_of(after, 51 / 595, 149 / 842, 60 / 595, 155 / 842).getextrema() == (0, 0)
    assert box_of(after, 100 / 595, 135 / 842, 390 / 595, 141 / 842).getextrema() == (255, 255)


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_a_turned_and_cropped_page_is_covered_as_it_is_shown(tmp_path, anonymizer, turn):
    source, copy, values = (tmp_path / name for name in ("a.pdf", "b.pdf", "c.pdf"))
    pdf_of(source, pdf_lines((150, 700, "PESEL"), (200, 700, PESEL)))
    pdf_of(values, pdf_lines((200, 700, PESEL)))
    for path in (source, values):
        writer = pypdf.PdfWriter(clone_from=str(path))
        writer.pages[0].cropbox = pypdf.generic.RectangleObject((100, 300, 500, 800))
        writer.pages[0].rotate(turn)
        writer.write(str(path))

    blackout_file(source, copy, anonymizer)

    after = drawn(copy)
    assert after.size == drawn(source).size
    assert uncovered(after, drawn(values)) is None
    assert after.histogram()[0] < after.width * after.height * 0.05


def test_slanted_and_upright_text_is_covered(tmp_path, anonymizer):
    source, copy, values = (tmp_path / name for name in ("a.pdf", "b.pdf", "c.pdf"))
    slanted = "BT /F1 12 Tf 0.8 0.6 -0.6 0.8 100 300 Tm ({}) Tj ET\n"
    upright = "BT /F1 12 Tf 0 1 -1 0 500 300 Tm ({}) Tj ET\n"
    pdf_of(
        source, slanted.format("Jan Kowalski") + upright.format(PESEL) + pdf_lines((50, 800, "x"))
    )
    pdf_of(values, slanted.format("Jan Kowalski") + upright.format(PESEL))

    assert blackout_file(source, copy, anonymizer).entity_counts == {"PERSON": 1, "PESEL": 1}

    assert uncovered(drawn(copy), drawn(values)) is None


def in_a_font_not_in_the_file(path, angle):
    """Give the text of a page a font no computer has, so PDFium draws the same one everywhere."""
    writer = pypdf.PdfWriter(clone_from=str(path))
    name, number = pypdf.generic.NameObject, pypdf.generic.NumberObject
    descriptor = pypdf.generic.DictionaryObject(
        {
            name("/Type"): name("/FontDescriptor"),
            name("/FontName"): name("/Wymyslona"),
            name("/Flags"): number(32 | (64 if angle else 0)),
            name("/ItalicAngle"): number(-angle),
            name("/StemV"): number(80),
            name("/Ascent"): number(900),
            name("/Descent"): number(-200),
            name("/CapHeight"): number(700),
            name("/FontBBox"): pypdf.generic.ArrayObject(map(number, (-200, -250, 1200, 950))),
        }
    )
    writer.pages[0]["/Resources"]["/Font"][name("/F1")] = pypdf.generic.DictionaryObject(
        {
            name("/Type"): name("/Font"),
            name("/Subtype"): name("/TrueType"),
            name("/BaseFont"): name("/Wymyslona"),
            name("/Encoding"): name("/WinAnsiEncoding"),
            name("/FirstChar"): number(32),
            name("/LastChar"): number(255),
            name("/Widths"): pypdf.generic.ArrayObject([number(500)] * 224),
            name("/FontDescriptor"): writer._add_object(descriptor),
        }
    )
    writer.write(str(path))


#: "Jan Wolf" in many sizes, each at another part of a pixel, upright, lying, slanting and mirrored.
#: The "f" at its end leans out the furthest.
SCATTERED = "\n".join(
    f"BT /F1 {size} Tf {turn} {x + size * 0.37:.2f} {y + size * 0.23:.2f} Tm (Jan Wolf) Tj ET"
    for turn, x, y in (
        ("1 0 0 1", 50, 500),
        ("0 1 -1 0", 200, 480),
        ("0.8 0.6 -0.6 0.8", 260, 480),
        ("-1 0 0 1", 560, 500),
        ("1 0 0 -1", 50, 300),
    )
    for size, x, y in ((5, x, y), (9, x, y + 60), (14, x, y + 130), (23, x, y + 220))
)


@pytest.mark.parametrize("dpi", [72, 200, 300])
@pytest.mark.parametrize("angle", [0, 12, 30, 45])
def test_no_ink_of_a_value_reaches_past_its_box(tmp_path, anonymizer, angle, dpi):
    """PDFium slants a font it lacks, and moves letters to whole pixels, and tells of neither."""
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    pdf_of(source, SCATTERED)
    in_a_font_not_in_the_file(source, angle)
    result = blackout_file(source, copy, anonymizer, {"<OSOBA_1>": "Jan Wolf"}, dpi=dpi)
    assert result.entity_counts == {"PERSON": 20}
    assert result.widened == ()
    with pdfium.PdfDocument(str(source)) as before, pdfium.PdfDocument(str(copy)) as after:
        ink, left = (pdf[0].render(scale=dpi / 72).to_pil().convert("L") for pdf in (before, after))
    assert ink.getextrema()[0] < 50
    assert uncovered(left, ink) is None


@pytest.mark.parametrize("angle", [0, 12, 30])
def test_no_ink_of_a_text_taken_for_a_picture_reaches_past_its_box(tmp_path, angle):
    source = tmp_path / "a.pdf"
    pdf_of(source, SCATTERED)
    in_a_font_not_in_the_file(source, angle)
    with pdfium.PdfDocument(str(source)) as pdf:
        page = _pages.Page(*pdf[0].get_size())
        found = list(_pages._pictures(pdf[0], _pages._Places(pdf[0], page), []))
    assert len(found) == 20
    ink = drawn(source)
    left = ink.copy()
    paint(left, page.width, page.height, [room for _, room in found])
    assert uncovered(left, ink) is None


def test_a_filled_field_and_a_note_on_the_page_are_drawn_and_covered(tmp_path, anonymizer):
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    field = "/Subtype /Widget /FT /Tx /T (kto) /V (Jan Kowalski) /DA (/Helv 12 Tf 0 g) /F 4"
    pdf_of(source, pdf_lines((50, 700, "Formularz")), annotations=(field, "/Subtype /Stamp /F 4"))
    writer = pypdf.PdfWriter(clone_from=str(source))
    name, of = pypdf.generic.NameObject, pypdf.generic.DictionaryObject
    look = pypdf.generic.DecodedStreamObject()
    look.set_data(f"BT /F1 12 Tf 2 5 Td (PESEL {PESEL}) Tj ET".encode())
    look[name("/Type")], look[name("/Subtype")] = name("/XObject"), name("/Form")
    look[name("/BBox")] = pypdf.generic.RectangleObject((0, 0, 200, 20))
    look[name("/Resources")] = of({name("/Font"): writer.pages[0]["/Resources"]["/Font"]})
    filled, stamp = writer.pages[0]["/Annots"]
    stamp.get_object()[name("/AP")] = of({name("/N"): writer._add_object(look)})
    for note, low in ((filled, 600), (stamp, 500)):
        place = pypdf.generic.RectangleObject((50, low, 250, low + 20))
        note.get_object()[name("/Rect")] = place
    form = of({name("/Fields"): pypdf.generic.ArrayObject([filled])})
    writer._root_object[name("/AcroForm")] = form
    writer.write(str(source))

    result = blackout_file(source, copy, anonymizer)

    assert result.entity_counts == {"PERSON": 1, "PESEL": 1}
    after = drawn(copy)
    for low, left in ((600, 55), (500, 100)):
        value = (left / 595, (842 - low - 12) / 842, (left + 50) / 595, (842 - low - 7) / 842)
        assert box_of(after, *value).getextrema() == (0, 0)


def test_letters_drawn_twice_to_look_bold_are_covered_and_the_page_is_not(tmp_path, anonymizer):
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    twice = "BT /F1 12 Tf {} 700 Td (Jan Kowalski) Tj ET\n"
    pdf_of(source, twice.format(50) + twice.format(50.3) + pdf_lines((50, 600, "Umowa")))

    result = blackout_file(source, copy, anonymizer)

    assert result.entity_counts == {"PERSON": 1}
    assert result.widened == ()
    low = (0, 0.2, 1, 1)
    assert box_of(drawn(copy), *low).tobytes() == box_of(drawn(source), *low).tobytes()


def test_two_columns_are_read_as_the_masked_text_reads_them(tmp_path, anonymizer):
    """Whatever `mask_file` masks, the blackout covers, though PDFium reads line by line here."""
    left = [
        "Strony ustalaja, ze lokal",
        "przyjmuje w najem Jan",
        "Kowalski od dnia odbioru",
        "kluczy do lokalu",
    ]
    right = [
        "Czynsz jest platny z gory",
        "do dziesiatego dnia kazdego",
        "miesiaca na rachunek bankowy",
        "wlasciciela lokalu",
    ]
    lines = itertools.chain.from_iterable(
        ((50, 700 - 14 * at, a), (320, 700 - 14 * at, b))
        for at, (a, b) in enumerate(zip(left, right, strict=True))
    )
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    pdf_of(source, pdf_lines(*lines))
    masked = mask_file(source, tmp_path / "a.txt", anonymizer)
    assert "Kowalski" in " ".join(masked.mapping.values())

    blackout_file(source, copy, anonymizer)

    assert box_of(drawn(copy), 52 / 595, 163 / 842, 85 / 595, 169 / 842).getextrema() == (0, 0)


def test_a_name_with_two_letters_in_one_character_is_found(tmp_path, anonymizer):
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    pdf_of(source, pdf_lines((50, 700, r"Najemca: Zo\200a Kowalska")))
    writer = pypdf.PdfWriter(clone_from=str(source))
    name, of = pypdf.generic.NameObject, pypdf.generic.DictionaryObject
    other = pypdf.generic.ArrayObject([pypdf.generic.NumberObject(128), name("/fi")])
    font = writer.pages[0]["/Resources"]["/Font"]["/F1"]
    font[name("/Encoding")] = of({name("/Type"): name("/Encoding"), name("/Differences"): other})
    writer.write(str(source))

    result = blackout_file(source, copy, anonymizer, with_mapping=True)

    assert list(result.mapping.values()) == ["Zofia Kowalska"]
    assert box_of(drawn(copy), 96 / 595, 135 / 842, 150 / 595, 142 / 842).getextrema() == (0, 0)


# --- what cannot be read ---


def glyphs_without_letters(path):
    """A page whose second line is in a font that does not say which letters its glyphs are."""
    pdf_of(
        path, pdf_lines((50, 700, "Umowa najmu")) + "BT /F2 12 Tf 50 600 Td <004100420043> Tj ET"
    )
    writer = pypdf.PdfWriter(clone_from=str(path))
    name, of = pypdf.generic.NameObject, pypdf.generic.DictionaryObject
    system = of(
        {
            name("/Registry"): pypdf.generic.TextStringObject("Adobe"),
            name("/Ordering"): pypdf.generic.TextStringObject("Identity"),
            name("/Supplement"): pypdf.generic.NumberObject(0),
        }
    )
    inner = of(
        {
            name("/Type"): name("/Font"),
            name("/Subtype"): name("/CIDFontType2"),
            name("/BaseFont"): name("/Wymyslona"),
            name("/CIDSystemInfo"): system,
        }
    )
    writer.pages[0]["/Resources"]["/Font"][name("/F2")] = of(
        {
            name("/Type"): name("/Font"),
            name("/Subtype"): name("/Type0"),
            name("/BaseFont"): name("/Wymyslona"),
            name("/Encoding"): name("/Identity-H"),
            name("/DescendantFonts"): pypdf.generic.ArrayObject([writer._add_object(inner)]),
        }
    )
    writer.write(str(path))


def test_glyphs_the_font_gives_no_letters_for_have_their_line_covered(tmp_path, anonymizer):
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    glyphs_without_letters(source)

    result = blackout_file(source, copy, anonymizer)

    assert result.widened == (Widened(1, "unreadable_text", False),)
    before, after = drawn(source), drawn(copy)
    line = (0, 232 / 842, 1, 245 / 842)
    assert box_of(before, *line).getextrema()[0] < 100
    assert uncovered(box_of(after, *line), box_of(before, *line)) is None
    assert box_of(after, 0, 0, 1, 0.25).tobytes() == box_of(before, 0, 0, 1, 0.25).tobytes()


def test_ocr_reads_the_glyphs_without_letters_where_it_can(tmp_path, anonymizer, monkeypatch):
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    glyphs_without_letters(source)
    ocr_that_reads(monkeypatch, ("Regulamin", 95, 1, (0.08, 0.27, 0.16, 0.30)))
    result = blackout_file(source, copy, anonymizer)
    assert (result.widened, result.ocr_pages) == ((), (1,))
    assert drawn(source).tobytes() == drawn(copy).tobytes()

    ocr_that_reads(monkeypatch, ("Umowa", 95, 1, (0.08, 0.15, 0.16, 0.17)))
    result = blackout_file(source, copy, anonymizer)
    assert result.widened == (Widened(1, "unreadable_text", False),)


def test_a_value_without_a_place_has_its_line_covered_or_else_the_page(
    tmp_path, anonymizer, monkeypatch
):
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    pdf_of(source, pdf_lines((50, 700, f"Numer PESEL {PESEL} najemcy")))
    place_of = _pages._place_of
    monkeypatch.setattr(
        _pages, "_place_of", lambda text, at, place: place_of(text, at, place) if at < 12 else None
    )
    result = blackout_file(source, copy, anonymizer)
    assert result.widened == (Widened(1, "value_not_located", False),)

    monkeypatch.setattr(_pages, "_place_of", lambda text, at, place: None)
    result = blackout_file(source, copy, anonymizer)
    assert Widened(1, "value_not_located", True) in result.widened
    assert result.entity_counts == {"PESEL": 1}
    assert drawn(copy).getextrema() == (0, 0)


def test_a_value_only_the_other_reader_sees_blacks_out_the_page(tmp_path, anonymizer, monkeypatch):
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    pdf_of(source, pdf_lines((50, 700, "Umowa najmu")))
    monkeypatch.setattr(_pages._pdf, "page_text", lambda page: f"PESEL {PESEL}")
    result = blackout_file(source, copy, anonymizer)
    assert result.widened == (Widened(1, "value_not_located", True),)
    assert drawn(copy).getextrema() == (0, 0)


def test_text_that_is_drawn_and_not_given_is_taken_for_a_picture(tmp_path, anonymizer, monkeypatch):
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    pdf_of(source, pdf_lines((50, 700, "Umowa"), (50, 600, "Jan Kowalski"), (50, 500, "Lokal")))
    characters = _pages._characters

    def without_the_name(drawn, place):
        chars, lost, seen = characters(drawn, place)
        return (
            [char for char in chars if char.line != 1],
            lost,
            [box for box in seen if not 235 < (box.top + box.bottom) / 2 < 245],
        )

    monkeypatch.setattr(_pages, "_characters", without_the_name)
    monkeypatch.setattr(_pages._pdf, "page_text", lambda page: "")

    result = blackout_file(source, copy, anonymizer)

    assert result.widened == (Widened(1, "picture_not_read", False),)
    before, after = drawn(source), drawn(copy)
    line = (0, 0.25, 1, 0.35)
    assert uncovered(box_of(after, *line), box_of(before, *line)) is None
    for rest in ((0, 0, 1, 0.2), (0, 0.38, 1, 1)):
        assert box_of(after, *rest).tobytes() == box_of(before, *rest).tobytes()


def test_a_picture_beside_text_is_covered_whole_without_ocr(tmp_path, anonymizer):
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    with_picture(source, pdf_lines((50, 700, "Umowa najmu")), (100, 300, 200, 150))

    result = blackout_file(source, copy, anonymizer)

    assert result.widened == (Widened(1, "picture_not_read", False),)
    after = drawn(copy)
    assert box_of(after, 100 / 595, 392 / 842, 300 / 595, 542 / 842).getextrema() == (0, 0)
    assert box_of(after, 0, 0, 1, 0.4).tobytes() == box_of(drawn(source), 0, 0, 1, 0.4).tobytes()


def test_a_picture_beside_text_is_read_where_there_is_ocr(tmp_path, anonymizer, monkeypatch):
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    with_picture(source, pdf_lines((50, 700, "Umowa najmu")), (100, 300, 200, 150))
    given = ocr_that_reads(
        monkeypatch,
        ("Umowa", 20, 1, (0.085, 0.158, 0.13, 0.170)),  # unsure, and the text layer has the word
        ("PESEL", 96, 2, (0.20, 0.50, 0.25, 0.52)),
        (PESEL, 91, 2, (0.26, 0.50, 0.40, 0.52)),
        ("Kcwa1", 31, 3, (0.20, 0.55, 0.30, 0.57)),
    )

    result = blackout_file(source, copy, anonymizer)

    assert given == [(2480, 3509)]  # 300 dots per inch, whatever the copy has
    assert result.entity_counts == {"PESEL": 1}
    assert result.widened == (Widened(1, "ocr_unsure", False),)
    assert result.ocr_pages == (1,)
    before, after = drawn(source), drawn(copy)
    assert box_of(after, 0.26, 0.50, 0.40, 0.52).getextrema() == (0, 0)
    assert box_of(after, 0.20, 0.55, 0.30, 0.57).getextrema() == (0, 0)
    assert box_of(after, 0, 0, 1, 0.48).tobytes() == box_of(before, 0, 0, 1, 0.48).tobytes()


def test_a_picture_beside_text_is_covered_where_ocr_reads_nothing(
    tmp_path, anonymizer, monkeypatch
):
    """OCR that misses the page's own text says nothing of what the picture holds."""
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    with_picture(source, pdf_lines((50, 700, "Umowa najmu")), (100, 300, 200, 150))
    ocr_that_reads(monkeypatch)
    result = blackout_file(source, copy, anonymizer)
    assert result.widened == (Widened(1, "ocr_read_nothing", False),)
    picture = box_of(drawn(copy), 100 / 595, 392 / 842, 300 / 595, 542 / 842)
    assert picture.getextrema() == (0, 0)


def test_letters_drawn_as_lines_are_no_text_and_are_covered(tmp_path, anonymizer):
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    # A slanted stroke, a curve and a shape with six corners; then a table's rules, a filled box
    # and a frame with round corners, which are left.
    letters = "100 300 m 108 320 l S 112 300 m 112 320 130 320 130 300 c S 134 300 6 20 re f "
    letters += "144 300 m 156 300 l 156 304 l 148 304 l 148 320 l 144 320 l h f\n"
    rest = "50 500 m 500 500 l S 50 520 200 30 re S 0.9 g 300 520 100 30 re f 0 g\n"
    rest += "60 400 m 240 400 l 245 400 250 405 250 410 c 250 425 l 250 430 245 435 240 435 c "
    rest += "60 435 l 55 435 50 430 50 425 c 50 410 l 50 405 55 400 60 400 c S\n"
    pdf_of(source, letters + rest + pdf_lines((60, 412, "Umowa najmu")))

    result = blackout_file(source, copy, anonymizer)

    assert result.widened == (Widened(1, "picture_not_read", False),)
    before, after = drawn(source), drawn(copy)
    band = (0, 520 / 842, 1, 544 / 842)
    assert uncovered(box_of(after, *band), box_of(before, *band)) is None
    assert box_of(after, 0, 0, 1, 0.58).tobytes() == box_of(before, 0, 0, 1, 0.58).tobytes()


@pytest.mark.parametrize("how", ["pattern", "mask"])
def test_a_surface_that_shows_letters_is_a_picture(tmp_path, anonymizer, how):
    """Its box looks like any other, and no text of the page has what it says."""
    source = tmp_path / "a.pdf"
    # A mask shows the surface where it is white.
    use, ink = ("/Pattern cs /P1 scn", 0) if how == "pattern" else ("/G1 gs", 1)
    pdf_of(source, f"q {use} 50 50 500 700 re f Q\n" + pdf_lines((50, 800, "Umowa")))
    writer = pypdf.PdfWriter(clone_from=str(source))
    name, of = pypdf.generic.NameObject, pypdf.generic.DictionaryObject
    number, array = pypdf.generic.NumberObject, pypdf.generic.ArrayObject
    resources = writer.pages[0]["/Resources"]
    shape = pypdf.generic.DecodedStreamObject()
    shape.set_data(f"{ink} g BT /F1 12 Tf 60 60 Td (PESEL {PESEL}) Tj ET".encode())
    shape[name("/Resources")] = of({name("/Font"): resources["/Font"]})
    shape[name("/BBox")] = array(map(number, (0, 0, 200, 100)))
    if how == "pattern":
        for key, value in (("PatternType", 1), ("PaintType", 1), ("TilingType", 1)):
            shape[name(f"/{key}")] = number(value)
        shape[name("/XStep")], shape[name("/YStep")] = number(200), number(100)
        group = {name("/Pattern"): of({name("/P1"): writer._add_object(shape)})}
    else:
        shape[name("/Type")], shape[name("/Subtype")] = name("/XObject"), name("/Form")
        shape[name("/Group")] = of({name("/S"): name("/Transparency")})
        mask = of({name("/S"): name("/Luminosity"), name("/G"): writer._add_object(shape)})
        group = {name("/ExtGState"): of({name("/G1"): of({name("/SMask"): mask})})}
    resources.update(group)
    writer.write(str(source))
    assert box_of(drawn(source), 0, 0.1, 1, 1).getextrema()[0] < 100

    with pytest.raises(UnsupportedFileError, match="ocr_unavailable"):
        blackout_file(source, tmp_path / "b.pdf", anonymizer)


def test_a_drawing_inside_drawings_is_covered_where_it_is_shown(tmp_path, anonymizer):
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    pdf_of(source, "q 2 0 0 2 100 200 cm /X1 Do Q " + pdf_lines((50, 800, "Umowa")))
    writer = pypdf.PdfWriter(clone_from=str(source))
    name, of = pypdf.generic.NameObject, pypdf.generic.DictionaryObject
    inner, outer = (pypdf.generic.DecodedStreamObject() for _ in range(2))
    inner.set_data(b"0 0 m 20 30 l 40 0 l f")
    outer.set_data(b"q 1 0 0 1 50 10 cm /X2 Do Q")
    outer[name("/Resources")] = of({name("/XObject"): of({name("/X2"): writer._add_object(inner)})})
    for drawing in (inner, outer):
        drawing[name("/Type")], drawing[name("/Subtype")] = name("/XObject"), name("/Form")
        drawing[name("/BBox")] = pypdf.generic.RectangleObject((0, 0, 300, 300))
    outer = writer._add_object(outer)
    writer.pages[0]["/Resources"][name("/XObject")] = of({name("/X1"): outer})
    writer.write(str(source))

    blackout_file(source, copy, anonymizer)

    below = (0, 0.3, 1, 1)
    before, after = box_of(drawn(source), *below), box_of(drawn(copy), *below)
    assert before.getextrema()[0] == 0
    assert uncovered(after, before) is None


# --- scans and pictures ---


def test_a_scanned_page_is_refused_without_ocr_and_covered_with_it(
    tmp_path, anonymizer, monkeypatch
):
    source, copy = tmp_path / "skan.pdf", tmp_path / "b.pdf"
    with_picture(source, pdf_lines((50, 830, "1")), (0, 0, 595, 820))
    with pytest.raises(UnsupportedFileError) as refused:
        blackout_file(source, copy, anonymizer)
    assert refused.value.reason == "ocr_unavailable"
    assert refused.value.filename == str(source)
    assert list(tmp_path.iterdir()) == [source]

    ocr_that_reads(
        monkeypatch,
        ("Jan", 95, 1, (0.1, 0.3, 0.2, 0.32)),
        ("Kowalski", 95, 1, (0.21, 0.3, 0.4, 0.32)),
        ("zawarl", 95, 1, (0.5, 0.3, 0.6, 0.32)),
        ("umowe", 95, 2, (0.1, 0.4, 0.2, 0.42)),
        ("Kowalski", 95, 3, (0.1, 0.5, 0.3, 0.52)),
    )
    result = blackout_file(source, copy, anonymizer)
    assert result.entity_counts == {"PERSON": 2}
    after = drawn(copy)
    assert box_of(after, 0.1, 0.3, 0.4, 0.32).getextrema() == (0, 0)
    assert box_of(after, 0.1, 0.5, 0.3, 0.52).getextrema() == (0, 0)
    assert box_of(after, 0.5, 0.3, 0.6, 0.32).getextrema()[1] > 200


def test_a_text_layer_laid_under_a_scan_does_not_stand_for_reading_it(tmp_path, anonymizer):
    """Whoever made the layer may have misread the scan, which is what the copy shows."""
    source = tmp_path / "skan.pdf"
    hidden = "3 Tr " + pdf_lines(
        *((50, y, "Strony ustalaja co nastepuje " * 2) for y in range(100, 800, 20))
    )
    with_picture(source, hidden, (0, 0, 595, 842))
    with pytest.raises(UnsupportedFileError, match="ocr_unavailable"):
        blackout_file(source, tmp_path / "b.pdf", anonymizer)


def test_a_scan_ocr_reads_nothing_on_is_black(tmp_path, anonymizer, monkeypatch):
    source, copy = tmp_path / "skan.pdf", tmp_path / "b.pdf"
    with_picture(source, "", (0, 0, 595, 842))
    ocr_that_reads(monkeypatch)
    result = blackout_file(source, copy, anonymizer)
    assert result.widened == (Widened(1, "ocr_read_nothing", True),)
    assert drawn(copy).getextrema() == (0, 0)


def test_an_empty_page_needs_no_ocr_and_stays_empty(tmp_path, anonymizer):
    """A page, and a picture on it, of one colour says nothing."""
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    pdf_of(source, pdf_lines((50, 700, "Umowa")), "", scans=1)
    result = blackout_file(source, copy, anonymizer)
    assert (result.pages, result.widened) == (3, ())
    assert drawn(copy, 1).getextrema() == drawn(copy, 2).getextrema() == (255, 255)


@pytest.mark.parametrize("suffix", [".png", ".jpg", ".TIFF"])
def test_a_picture_becomes_a_pdf_of_its_pixels(tmp_path, anonymizer, monkeypatch, suffix):
    source, copy = tmp_path / f"skan{suffix}", tmp_path / "b.pdf"
    image = photo((800, 600)).convert("RGB")
    image.paste("red", (700, 500, 800, 600))
    image.info.clear()
    extra = {} if suffix != ".jpg" else {"comment": b"Jan Kowalski", "quality": 95}
    if suffix == ".TIFF":
        extra = {"save_all": True, "append_images": [image.copy()]}
    exif = Image.Exif()
    exif[0x013B] = "Jan Kowalski"
    image.save(source, dpi=(100, 100), exif=exif, **extra)
    assert b"Jan Kowalski" in source.read_bytes()
    with pytest.raises(UnsupportedFileError, match="ocr_unavailable"):
        blackout_file(source, copy, anonymizer)
    given = ocr_that_reads(
        monkeypatch, ("PESEL", 95, 1, (0.1, 0.1, 0.2, 0.15)), (PESEL, 95, 1, (0.25, 0.1, 0.5, 0.15))
    )

    result = blackout_file(source, copy, anonymizer)

    pages = 2 if suffix == ".TIFF" else 1
    assert given == [(800, 600)] * pages
    assert result.pages == pages
    assert result.entity_counts == {"PESEL": pages}
    assert result.ocr_pages == tuple(range(1, pages + 1))
    page = pypdf.PdfReader(str(copy)).pages[pages - 1]
    assert [float(side) for side in page.mediabox[2:]] == [576, 432]
    after = page.images[0].image.convert("RGB")
    assert after.size == (800, 600)
    assert box_of(after, 0.25, 0.1, 0.5, 0.15).convert("L").getextrema()[1] <= 8  # a JPEG's black
    red, green, blue = after.getpixel((750, 550))
    assert red > 230
    assert max(green, blue) < 30
    assert b"Kowalski" not in copy.read_bytes()


def test_a_colour_hidden_under_a_transparent_part_is_gone(tmp_path, anonymizer, monkeypatch):
    image = photo((400, 300)).convert("RGBA")
    image.paste((10, 20, 30, 0), (0, 0, 200, 300))
    image.save(tmp_path / "a.png")
    ocr_that_reads(monkeypatch, ("Umowa", 95, 1, (0.6, 0.1, 0.9, 0.2)))
    blackout_file(tmp_path / "a.png", tmp_path / "b.pdf", anonymizer)
    after = drawn(tmp_path / "b.pdf")
    assert box_of(after, 0, 0, 0.49, 1).getextrema()[0] > 240


def test_a_picture_lying_on_its_side_is_read_and_shown_upright(tmp_path, anonymizer, monkeypatch):
    exif = Image.Exif()
    exif[0x0112] = 6
    photo((400, 300)).save(tmp_path / "a.jpg", exif=exif)
    given = ocr_that_reads(monkeypatch, ("Umowa", 95, 1, (0.6, 0.1, 0.9, 0.2)))
    blackout_file(tmp_path / "a.jpg", tmp_path / "b.pdf", anonymizer)
    assert given == [(300, 400)]
    box = pypdf.PdfReader(str(tmp_path / "b.pdf")).pages[0].mediabox
    assert (round(float(box.width)), round(float(box.height))) == (632, 842)


def test_a_picture_with_more_dots_than_asked_for_is_made_smaller(tmp_path, anonymizer, monkeypatch):
    photo((1200, 900)).save(tmp_path / "a.png", dpi=(300, 300))
    given = ocr_that_reads(monkeypatch, ("Umowa", 95, 1, (0.6, 0.1, 0.9, 0.2)))
    blackout_file(tmp_path / "a.png", tmp_path / "b.pdf", anonymizer, dpi=100)
    assert given == [(1200, 900)]
    width = pypdf.PdfReader(str(tmp_path / "b.pdf")).pages[0].images[0].image.width
    assert width in (400, 401)


# --- refusals and limits ---


def refusal(source, anonymizer, **settings):
    copy = source.with_name("kopia.pdf")
    with pytest.raises(UnsupportedFileError) as refused:
        blackout_file(source, copy, anonymizer, **settings)
    assert not list(source.parent.glob("*kopia*"))
    return refused.value.reason


def test_a_file_that_cannot_be_read_is_refused_and_nothing_is_written(tmp_path, anonymizer):
    source = tmp_path / "a.pdf"
    pdf_of(source, *CONTRACT)
    whole = source.read_bytes()
    writer = pypdf.PdfWriter(clone_from=str(source))
    writer.encrypt("tajne", algorithm="RC4-128")
    writer.write(str(source))
    assert refusal(source, anonymizer) == "unreadable"
    for damaged in (b"to nie jest PDF", b"%PDF-1.7\n", whole[:300]):
        source.write_bytes(damaged)
        assert refusal(source, anonymizer) == "unreadable"


def test_a_damaged_picture_is_refused(tmp_path, anonymizer, monkeypatch):
    ocr_that_reads(monkeypatch)
    source = tmp_path / "a.png"
    source.write_bytes(b"to nie jest obraz")
    assert refusal(source, anonymizer) == "unreadable"


def test_a_file_too_large_is_refused_before_it_is_drawn(tmp_path, anonymizer, monkeypatch):
    source = tmp_path / "a.pdf"
    pdf_of(source, *CONTRACT)
    with monkeypatch.context() as patch:
        patch.setattr(_pages, "MAX_PAGES", 2)
        assert refusal(source, anonymizer) == "unpacks_too_large"
    with monkeypatch.context() as patch:
        patch.setattr(blackout, "MAX_TEXT_CHARS", 20)
        assert refusal(source, anonymizer) == "unpacks_too_large"

    monkeypatch.setattr(_pages.PdfPages, "_draw", lambda *_: pytest.fail("it was drawn"))
    writer = pypdf.PdfWriter(clone_from=str(source))
    writer.pages[0].mediabox = pypdf.generic.RectangleObject((0, 0, 10_000, 10_000))
    writer.write(str(source))
    assert refusal(source, anonymizer) == "image_too_large"
    with_picture(source, "", (0, 0, 100, 100))
    monkeypatch.setattr(_pages, "MAX_PICTURE_PIXELS", 1000)
    assert refusal(source, anonymizer) == "image_too_large"


def test_a_picture_too_large_is_refused_before_ocr(tmp_path, anonymizer, monkeypatch):
    given = ocr_that_reads(monkeypatch)
    photo().save(tmp_path / "a.png")
    monkeypatch.setattr(_pages, "MAX_PAGE_PIXELS", 1000)
    assert refusal(tmp_path / "a.png", anonymizer) == "image_too_large"
    assert given == []


def test_a_copy_that_fails_half_way_leaves_the_old_one(tmp_path, anonymizer, monkeypatch):
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    pdf_of(source, *CONTRACT)
    copy.write_bytes(b"stara")

    def image(self, number):
        raise OSError("PESEL 50810112354")

    monkeypatch.setattr(_pages.PdfPages, "image", image)
    with pytest.raises(UnsupportedFileError) as failed:
        blackout_file(source, copy, anonymizer)
    assert str(failed.value) == "unreadable"
    assert copy.read_bytes() == b"stara"
    assert sorted(tmp_path.iterdir()) == [source, copy]


def test_masking_that_fails_writes_nothing(tmp_path, monkeypatch):
    source = tmp_path / "a.pdf"
    pdf_of(source, *CONTRACT)
    broken = Anonymizer(default_guards(with_ner=False))
    monkeypatch.setattr(broken, "anonymize_sync", lambda *_: 1 / 0)
    with pytest.raises(MaskingUnavailableError) as failed:
        blackout_file(source, tmp_path / "b.pdf", broken)
    assert failed.value.filename == str(source)
    assert list(tmp_path.iterdir()) == [source]


def test_a_wrong_argument_says_what_to_give_instead(tmp_path, anonymizer):
    source = tmp_path / "a.pdf"
    pdf_of(source, *CONTRACT)
    copy = tmp_path / "b.pdf"
    (tmp_path / "a.docx").write_bytes(b"x")
    with pytest.raises(UnsupportedFileError, match="unsupported"):
        blackout_file(tmp_path / "a.docx", copy, anonymizer)
    for target, told in (("b.txt", r"\.pdf"), ("", "directory"), ("a.pdf", "written over")):
        with pytest.raises(ValueError, match=told):
            blackout_file(source, tmp_path / target, anonymizer)
    for dpi, error in ((71, ValueError), (601, ValueError), (200.0, TypeError), (True, TypeError)):
        with pytest.raises(error, match="dpi"):
            blackout_file(source, copy, anonymizer, dpi=dpi)
    with pytest.raises(RuntimeError, match="judge"):
        blackout_file(source, copy, Anonymizer([], judge=MockJudge()))
    with pytest.raises(FileNotFoundError, match="does not exist"):
        blackout_file(source, tmp_path / "nie" / "b.pdf", anonymizer)
    with pytest.raises(FileNotFoundError):
        blackout_file(tmp_path / "nie.pdf", copy, anonymizer)
    assert not copy.exists()


def test_a_missing_package_names_the_extra(tmp_path, anonymizer, monkeypatch, capsys):
    source = tmp_path / "a.pdf"
    pdf_of(source, *CONTRACT)
    monkeypatch.setattr(blackout.importlib.util, "find_spec", lambda name: None)
    with pytest.raises(ModuleNotFoundError, match=r"polanon\[blackout\]"):
        blackout_file(source, tmp_path / "b.pdf", anonymizer)
    options = ["--file", str(source), "--out", str(tmp_path / "b.pdf"), "--blackout"]
    assert __main__.main(options) == __main__.MISSING_MODEL
    assert "polanon[blackout]" in capsys.readouterr().err


# --- the command line ---


def test_the_command_writes_the_copy_and_tells_the_counts(tmp_path, capsys):
    source, copy = tmp_path / "a.pdf", tmp_path / "b.pdf"
    with_picture(source, CONTRACT[0], (100, 300, 200, 150))
    options = ["--file", str(source), "--out", str(copy), "--blackout"]

    assert __main__.main(options) == 0

    out, err = capsys.readouterr()
    assert out == f"{copy}\n"
    assert err.splitlines() == [
        "page 1: PERSON 1, PESEL 1",
        f"page 1: also covered: {WIDENED_BECAUSE['picture_not_read']}",
        "a value that was not found is still visible: read the copy before you show it",
    ]
    assert pypdf.PdfReader(str(copy)).pages[0].extract_text() == ""

    assert __main__.main([*options, "--json"]) == 0
    out, err = capsys.readouterr()
    assert err == ""
    assert json.loads(out) == {
        "files": [str(copy)],
        "pages": 1,
        "entity_counts": {"PERSON": 1, "PESEL": 1},
        "page_counts": {"1": {"PERSON": 1, "PESEL": 1}},
        "widened": [{"page": 1, "reason": "picture_not_read", "whole_page": False}],
        "ocr_pages": [],
    }


def test_the_command_tells_of_ocr_and_of_a_file_without_values(tmp_path, capsys, monkeypatch):
    photo().save(tmp_path / "a.png")
    options = ["--file", str(tmp_path / "a.png"), "--out", str(tmp_path / "b.pdf"), "--blackout"]
    assert __main__.main(options) == __main__.MISSING_MODEL
    assert "OCR is not installed" in capsys.readouterr().err
    ocr_that_reads(monkeypatch)
    assert __main__.main(options) == 0
    told = capsys.readouterr().err
    assert "no value was found" in told
    assert "page 1: covered whole" in told
    assert "read by OCR, which misreads: page 1" in told


@pytest.mark.parametrize(
    "options",
    [
        ["--file", "a.pdf"],
        ["--out", "b.pdf", "Jan Kowalski"],
        ["--file", "a.pdf", "--file", "c.pdf", "--out", "b"],
        *(
            ["--file", "a.pdf", "--out", "b.pdf", option, "x"]
            for option in ("--mapping", "--save-key", "--report")
        ),
        ["--file", "a.pdf", "--out", "b.pdf", "--key", "x", "--save-key", "y"],
    ],
)
def test_the_command_refuses_what_a_blackout_has_no_use_for(options, capsys):
    with pytest.raises(SystemExit) as stopped:
        __main__.main([*options, "--blackout"])
    assert stopped.value.code == 2
    assert capsys.readouterr().err.strip()


@pytest.mark.parametrize(
    ("options", "named"),
    [
        (["--neutral-names", "n.json"], "--neutral-names"),
        (["--restore"], "--restore"),
        (["--restore", "--mapping", "m.json", "--neutral-names", "n.json"], "--restore"),
        (["--key", "k.key"], "--key"),
    ],
)
def test_the_command_names_the_option_a_blackout_does_not_take(options, named, capsys):
    """Not what that option needs beside it, which would not help here."""
    with pytest.raises(SystemExit) as stopped:
        __main__.main(["--file", "a.pdf", "--out", "b.pdf", "--blackout", *options])
    assert stopped.value.code == 2
    message = f"--blackout cannot be undone and keeps no originals, so it takes no {named}"
    assert capsys.readouterr().err.endswith(f"error: {message}\n")


def test_the_command_refuses_a_file_it_cannot_black_out(tmp_path, capsys):
    (tmp_path / "a.docx").write_bytes(b"x")
    options = ["--out", str(tmp_path / "b.pdf"), "--blackout"]
    assert __main__.main(["--file", str(tmp_path / "a.docx"), *options]) == 2
    assert "blacks out .bmp, .jpeg" in capsys.readouterr().err
    assert __main__.main(["--file", str(tmp_path / "nie.pdf"), *options]) == 2
    assert "cannot read" in capsys.readouterr().err


# --- with tesseract itself ---

_REAL_OCR = ocr.ocr_available


@pytest.mark.skipif(not _REAL_OCR(), reason="tesseract with its Polish data is not installed")
def test_a_real_scan_is_blacked_out(tmp_path, anonymizer, monkeypatch):
    """Runs only where tesseract and its Polish data are installed; nothing stands in for it."""
    monkeypatch.setattr(ocr, "ocr_available", _REAL_OCR)
    # Drawn small and enlarged: Pillow takes the size of its own font only from 10.1 on.
    image = Image.new("L", (200, 60), 255)
    draw = ImageDraw.Draw(image)
    draw.text((10, 6), "PESEL 50810112354", fill=0)
    draw.text((10, 36), "Umowa najmu lokalu", fill=0)
    image = image.resize((1000, 300), Image.Resampling.BICUBIC)
    image.save(tmp_path / "skan.png", dpi=(150, 150))
    copy = tmp_path / "b.pdf"

    result = blackout_file(tmp_path / "skan.png", copy, anonymizer)

    assert result.entity_counts == {"PESEL": 1}
    assert result.ocr_pages == (1,)
    after = pypdf.PdfReader(str(copy)).pages[0].images[0].image.convert("L")
    label, whole = (draw.textlength(text) for text in ("PESEL ", f"PESEL {PESEL}"))
    digits = (round(5 * (10 + label)), 30, round(5 * (10 + whole)), 90)
    assert image.crop(digits).getextrema()[0] < 50
    assert uncovered(after.crop(digits), image.crop(digits)) is None
    lower = after.crop((0, 170, 1000, 300))
    assert lower.getextrema()[1] == 255
