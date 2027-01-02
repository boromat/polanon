"""Optional OCR, for scans and photographs of documents.

OCR needs the ``tesseract`` program with its Polish and English language data, which pip cannot
install, and the ``ocr`` extra (``pip install "polanon[ocr]"``), which brings pytesseract and
Pillow. Where a piece is missing, :func:`ocr_available` says so instead of a file failing with a
stack trace.
"""

from __future__ import annotations

import logging
import shutil
import warnings
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

logger = logging.getLogger(__name__)

#: Tesseract language packs to use, Polish first.
LANGUAGES = "pol+eng"

#: The largest picture OCR reads, in pixels: an A4 page scanned at 600 dpi is about 35 million.
#: Pillow only refuses past 179 million, and a flat-colour PNG of that size fits in 10 MB; tesseract
#: then worked on it for minutes and gigabytes on a machine with eight.
MAX_OCR_PIXELS = 50_000_000

_INSTALL = (
    'OCR is not available: pip install "polanon[ocr]", and install tesseract with its Polish '
    "language data (tesseract-ocr and tesseract-ocr-pol on Debian and Ubuntu)"
)


class ImageTooLargeError(ValueError):
    """Raised for a picture with more pixels than OCR reads."""


@lru_cache
def ocr_available() -> bool:
    """Return whether pytesseract, tesseract and its Polish and English data are all installed.

    Without the language data every call fails, and a scan read as a damaged file rather than as
    one that needs a piece of OCR installed. The answer is kept for the life of the process; call
    ``ocr_available.cache_clear()`` after installing a missing piece.
    """
    try:
        import pytesseract
    except ImportError:
        return False
    if shutil.which("tesseract") is None:
        return False
    try:
        installed = set(pytesseract.get_languages(config=""))
    except Exception as exc:  # any failure to ask means OCR cannot be used
        logger.warning("tesseract did not list its languages (%s)", type(exc).__name__)
        return False
    missing = set(LANGUAGES.split("+")) - installed
    if missing:
        logger.warning("tesseract lacks language data: %s", ", ".join(sorted(missing)))
        return False
    return True


if TYPE_CHECKING:
    is_available = ocr_available
else:

    def __getattr__(name: str) -> Any:
        """Give :func:`ocr_available`, its cache too, under its name up to 0.5.2. Deprecated."""
        if name != "is_available":
            raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
        warnings.warn(
            "polanon.docs.ocr.is_available is deprecated: use polanon.docs.ocr_available",
            DeprecationWarning,
            stacklevel=2,
        )
        return ocr_available


def ocr_image(path: Path) -> str:
    """Return the text recognised in an image file, on every page of a TIFF.

    Raises:
        RuntimeError: when OCR is not installed.
        ImageTooLargeError: for a picture with more than :data:`MAX_OCR_PIXELS` pixels.
    """
    _require_available()

    import pytesseract
    from PIL import Image

    with Image.open(path) as image:
        pages = []
        # A fax or a scanner keeps its pages in one TIFF; other files with several pictures hold
        # one in several sizes, or an animation.
        count = getattr(image, "n_frames", 1) if getattr(image, "format", "") == "TIFF" else 1
        for number in range(count):
            if number:
                image.seek(number)
            _refuse_if_too_large(image)
            pages.append(str(pytesseract.image_to_string(image, lang=LANGUAGES)))
        return "\n".join(pages)


def ocr_pdf(path: Path) -> Iterator[str]:
    """Yield the text recognised on each page of a PDF that has no text layer.

    A scanner stores each page as a picture inside the PDF, and pypdf hands those pictures out
    as images tesseract can read; Pillow cannot open the PDF itself. Pages come one at a time, so
    a caller that already has enough text stops before the rest are recognised.

    Raises:
        RuntimeError: when OCR is not installed.
        ImageTooLargeError: for a picture with more than :data:`MAX_OCR_PIXELS` pixels.
    """
    _require_available()

    from pypdf import PdfReader

    for page in PdfReader(str(path)).pages:
        yield ocr_page(page)


def ocr_page(page: Any) -> str:
    """Return the text recognised in the pictures of one page of a PDF, as pypdf gives it.

    Raises:
        RuntimeError: when OCR is not installed.
        ImageTooLargeError: for a picture with more than :data:`MAX_OCR_PIXELS` pixels.
    """
    _require_available()

    import pytesseract

    texts = []
    for picture in page.images:
        _refuse_if_too_large(picture.image)
        texts.append(str(pytesseract.image_to_string(picture.image, lang=LANGUAGES)))
    return "\n".join(texts)


def _refuse_if_too_large(image: Any) -> None:
    """Refuse a picture with more pixels than :data:`MAX_OCR_PIXELS`, before tesseract sees it."""
    width, height = image.size
    if width * height > MAX_OCR_PIXELS:
        raise ImageTooLargeError(f"{width}x{height} pixels")


def _require_available() -> None:
    if not ocr_available():
        raise RuntimeError(_INSTALL)


class Word(NamedTuple):
    """A word OCR read: its text, how sure of it tesseract is of 100, its line and its place."""

    text: str
    confidence: float
    line: tuple[int, int, int]
    box: tuple[int, int, int, int]


def ocr_words(image: Any) -> list[Word]:
    """Return the words recognised in a picture with the place of each, in reading order.

    A place is the left, top, right and bottom of the word, in pixels.

    Raises:
        RuntimeError: when OCR is not installed.
        ImageTooLargeError: for a picture with more than :data:`MAX_OCR_PIXELS` pixels.
    """
    _require_available()

    import pytesseract

    _refuse_if_too_large(image)
    data = pytesseract.image_to_data(image, lang=LANGUAGES, output_type="dict")
    words = []
    for index, given in enumerate(data["text"]):
        text = str(given).strip()
        if text:
            left, top = int(data["left"][index]), int(data["top"][index])
            right, bottom = left + int(data["width"][index]), top + int(data["height"][index])
            line = tuple(int(data[key][index]) for key in ("block_num", "par_num", "line_num"))
            confidence = float(data["conf"][index])
            words.append(Word(text, confidence, line, (left, top, right, bottom)))  # type: ignore[arg-type]
    return words
