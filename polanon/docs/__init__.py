"""Documents: their text for a model, and masked copies of the files themselves.

    pip install "polanon[docs]"         # PDF, DOCX and XLSX; text, CSV and JSON need nothing
    pip install "polanon[docs,ocr]"     # scans and photos too, with tesseract and its Polish data
    pip install "polanon[blackout]"     # a PDF with its values blacked out for good

    from polanon import Anonymizer, default_guards
    from polanon.docs import extract_text, mask_file, mask_files

    text = extract_text("umowa.pdf")    # plain text, cut at 200,000 characters by default

    anonymizer = Anonymizer(default_guards(with_ner=False))
    result = mask_file("umowa.docx", "umowa-zamaskowana.docx", anonymizer)
    result.mapping                      # {"<OSOBA_1>": "Jan Kowalski", ...}, as for a text
    mapping = mask_files(["umowa.docx", "aneks.pdf"], "zamaskowane", anonymizer)

:func:`mask_file` writes a masked copy in the file's own format: a DOCX file keeps its formatting
run by run, a workbook is masked cell by cell, a text or CSV file stays one. A PDF and a picture
are written as text, ``.txt`` or ``.docx``. :func:`mask_files` masks the files of one case with one
mapping, so a person keeps one token in all of them.

:func:`blackout_file` writes a copy nobody can undo, for somebody who must never have the values: a
PDF made of pictures of the pages, the values painted black, with no text in it at all.

Nothing here is imported until it is used, so ``import polanon.docs`` needs nothing beyond the
standard library, and a file that needs a missing package says which one to install.
"""

from polanon.docs import ocr
from polanon.docs.blackout import (
    BLACKOUT_SUFFIXES,
    WIDENED_BECAUSE,
    BlackoutResult,
    Widened,
    blackout_file,
)
from polanon.docs.extract import (
    IMAGE_TOO_LARGE,
    MAX_CHARS,
    OCR_UNAVAILABLE,
    SUPPORTED_SUFFIXES,
    TRUNCATION_MARKER,
    UNPACKS_TOO_LARGE,
    UNREADABLE,
    UNSUPPORTED,
    UnsupportedFileError,
    extract_text,
)
from polanon.docs.mask import MASKABLE_SUFFIXES, TextFormat, mask_file, mask_files, masked_name
from polanon.docs.ocr import ocr_available

__all__ = [
    "BLACKOUT_SUFFIXES",
    "IMAGE_TOO_LARGE",
    "MASKABLE_SUFFIXES",
    "MAX_CHARS",
    "OCR_UNAVAILABLE",
    "SUPPORTED_SUFFIXES",
    "TRUNCATION_MARKER",
    "UNPACKS_TOO_LARGE",
    "UNREADABLE",
    "UNSUPPORTED",
    "WIDENED_BECAUSE",
    "BlackoutResult",
    "TextFormat",
    "UnsupportedFileError",
    "Widened",
    "blackout_file",
    "extract_text",
    "mask_file",
    "mask_files",
    "masked_name",
    "ocr",
    "ocr_available",
]
