"""What an Office file may carry into its masked copy: a list of what passes, and nothing else.

A list of the places that hold text is never complete: a drop-down list, a watermark or the name of
a diagram was copied unmasked because nobody had listed it. So the lists here are of the markup that
is known to say nothing, and :func:`sweep` reads every other attribute and text of a part. For the
parts themselves, :func:`fate_of` tells which are read, which are copied as they are, which are left
out of the copy and which have the whole file refused.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from enum import Enum
from functools import lru_cache
from typing import Any

from polanon.docs._cells import with_lost_zeros
from polanon.docs._segments import Run, Segment, single
from polanon.guards._markup import NAMING_ATTRIBUTES
from polanon.turn import _Label, _label_of, _only_holds

#: The attributes that refer to a relationship of the part, such as ``r:id`` and ``r:embed``.
RELATIONSHIP_ATTRIBUTES = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

# --- parts ---


class Fate(Enum):
    """What becomes of a part of the package in the masked copy."""

    READ = "read"
    COPY = "copy"
    DROP = "drop"
    REFUSE = "refuse"


#: Parts left out, by the last word of the relationship that leads to them, and why nobody misses
#: them: nothing here can read them, and the document shows the same without them.
DROPPED_LINKS = frozenset({
    "package", "oleobject",  # an embedded file, whose picture stays; the workbook of a chart
    "control", "activexcontrolbinary",
    "vbaproject", "wordvbadata", "attachedtoolbars", "extensibility",
    "printersettings",
    "thumbnail",  # a picture of the first page, as it was
    "origin", "signature", "certificate",  # a signature names who signed, and no longer holds
    "attachedtemplate",  # a path, often with the login of its owner in it
    "mailmergesource", "mailmergeheadersource", "recipientdata",
    "documenttasks",  # who was asked to do what
})  # fmt: skip
#: Parts a reader sees as text of the document, in a format that is not read here.
REFUSED_LINKS = {
    "afchunk": "an embedded file that Word shows as text (altChunk): open the document in Word and "
    "save it, which turns that file into ordinary paragraphs",
}
_FONTS = ("obfuscatedfont", "application/x-font", "application/font", "font/")


def is_xml(name: str, kind: str) -> bool:
    """Whether a part is XML, by its content type, both in lowercase."""
    return (
        name.endswith((".rels", "[content_types].xml"))
        or kind.endswith(("+xml", "/xml", ".vmldrawing"))
        or (not kind and name.endswith(".xml"))
    )


def fate_of(name: str, kind: str, links: set[str]) -> Fate:
    """Tell what becomes of a part.

    Args:
        name: its name, in lowercase.
        kind: its content type, in lowercase.
        links: the last word of every relationship that leads to it, in lowercase; none for a
            part that nothing in the file refers to.
    """
    if links & DROPPED_LINKS or kind.startswith("image/svg"):
        # An SVG picture holds text, and Word keeps a PNG of it beside it, which is shown instead.
        return Fate.DROP
    if links & REFUSED_LINKS.keys():
        return Fate.REFUSE
    if is_xml(name, kind):
        return Fate.READ
    if kind.startswith("image/") or any(font in kind for font in _FONTS):
        return Fate.COPY
    return Fate.REFUSE if links else Fate.DROP


# --- the markup inside a part ---

#: Whose elements and attributes are known here. In any other namespace all but a flag is read.
_KNOWN = (
    "http://schemas.openxmlformats.org/",
    "http://schemas.microsoft.com/office/",
    "urn:schemas-microsoft-com:",
    "http://purl.org/dc/",
    "http://www.w3.org/",
)

#: Attributes that hold text whatever it looks like, by element and attribute. The others are read
#: too unless they look like markup; a phone number or a login in one of these would.
_TEXT_ATTRIBUTES = frozenset({
    ("alias", "val"), ("tag", "val"), ("listItem", "displayText"), ("listItem", "value"),
    ("dropDownList", "lastValue"), ("comboBox", "lastValue"), ("default", "val"),
    ("statusText", "val"), ("helpText", "val"), ("listEntry", "val"), ("name", "val"),
    ("docVar", "name"), ("docVar", "val"), ("attr", "name"), ("attr", "val"),
    ("bookmarkStart", "name"), ("hyperlink", "anchor"), ("hyperlink", "docLocation"),
    ("tblCaption", "val"), ("tblDescription", "val"), ("title", "val"), ("desc", "val"),
    ("category", "val"), ("description", "val"), ("aliases", "val"),
})  # fmt: skip
_TEXT_NAMES = frozenset({
    "descr", "title", "alt", "string", "tooltip", "caption", "href", "phldrT",
})  # fmt: skip
#: Elements whose text is text whatever it looks like: a run's, a chart's value.
_TEXT_ELEMENTS = frozenset({"t", "v", "delText", "instrText", "delInstrText"})

#: Elements whose ``val`` names a style, a font or a character of an equation.
_NAMES_OF_MARKUP = frozenset({
    "pStyle", "rStyle", "tblStyle", "basedOn", "next", "link", "numStyleLink", "styleLink",
    "clickAndTypeStyle", "altName", "mathFont", "chr", "begChr", "endChr", "sepChr",
    "decimalSymbol", "listSeparator",
    "panose1",
})  # fmt: skip
#: Attributes that name a style or a font, draw a shape or tell a program how to read the file.
_MARKUP_ATTRIBUTES = frozenset({
    "styleId", "ascii", "hAnsi", "cs", "eastAsia", "typeface", "panose", "script", "Ignorable",
    "Requires", "ProcessContent", "PreserveElements", "PreserveAttributes", "MustUnderstand",
    "schemaLocation", "noNamespaceSchemaLocation", "uri", "ns", "prefixMappings", "xpath",
    "style", "coordsize", "coordorigin", "path", "adj", "eqn", "fillcolor", "strokecolor",
    "id", "spid", "spidmax", "edited", "position", "PartName", "ContentType", "Extension",
    "Type", "TargetMode", "Id", "SelectedStyle", "StyleName", "targetNamespace",
})  # fmt: skip
#: A digest of a password, which nothing can be read from.
_DIGESTS = frozenset({"hash", "salt", "hashValue", "saltValue"})
_PANOSE = re.compile(r"[0-9A-Fa-f]{20}")
#: Names every Office file has, or that stand for Word's own.
_BUILT_IN = frozenset({
    "General", "Office", "Office Theme", "Motyw pakietu Office", "Motyw Office",
})  # fmt: skip

_FLAG = re.compile(
    r"true|false|[+-]?\d{1,4}"
    r"|\{?[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}\}?"
)
#: A number with its unit, a colour or an id in hexadecimal, bits, a word of the markup's own such
#: as ``lowerRoman``, a language, a moment, the numbers of a list, a bookmark Word makes.
_MARKUP = re.compile(
    r"[+-]?\d{1,8}(?:\.\d+)?(?:%|pt|in|cm|mm|pc|px|em|f|fd)?|#?[0-9A-Fa-f]{2,8}|[01]{12}"
    r"|[a-z][A-Za-z0-9]*|[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})+"
    r"|\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)?"
    r"|(?:%\d[.)]?)+|dcterms:W3CDTF"
    r"|_(?:Toc|Ref|Hlk|Hlt|MON_)\d+|_GoBack|[-+]?\d*\.\d+(?:[eE][-+]?\d+)?"
)
_LETTER_OR_DIGIT = re.compile(r"[^\W_]")
#: What no name of a style, a font or a shape has: the digits of an identifier, an address.
_IDENTIFIER = re.compile(r"\d(?:[ .-]?\d){8}|\w@\w")

#: Where Office itself writes numbers of nine and ten digits: ids it draws at random, and the order
#: of shapes. No size it writes is that long, so anywhere else such a number is read.
_LONG_NUMBER = re.compile(r"[+-]?\d{9,10}")
_ID_ATTRIBUTES = frozenset({
    "id", "spid", "relativeHeight", "durableId", "paraId", "textId", "modelId", "idx", "lid",
    "srcId", "destId", "parTransId", "sibTransId", "presId", "anchorId", "editId",
})  # fmt: skip
_ID_ELEMENTS = frozenset({"id", "axId", "crossAx", "colId", "rowId", "creationId", "docId"})


def _split(tag: str) -> tuple[str, str]:
    """Return the namespace and the local name of a tag as lxml writes it."""
    if tag.startswith("{"):
        namespace, _, local = tag[1:].partition("}")
        return namespace, local
    return "", tag


@lru_cache(maxsize=4096)
def _place(tag: str, name: str) -> str:
    """Return what is known of an attribute: text, names, digest, known or foreign."""
    namespace, element = _split(tag)
    own, local = _split(name)
    if not (own or namespace).startswith(_KNOWN):
        return "foreign"
    if (element, local) in _TEXT_ATTRIBUTES or local in _TEXT_NAMES:
        return "text"
    if local in _DIGESTS:
        return "digest"
    if (
        local in _MARKUP_ATTRIBUTES
        or (local == "val" and element in _NAMES_OF_MARKUP)
        or (local == "name" and element in ("font", "lsdException", "compatSetting"))
    ):
        return "names"
    return "known"


@lru_cache(maxsize=4096)
def _holds_an_id(tag: str, name: str) -> bool:
    """Whether an attribute is one Office writes a random number of nine or ten digits in."""
    local = _split(name)[1]
    return local in _ID_ATTRIBUTES or (local == "val" and _split(tag)[1] in _ID_ELEMENTS)


def _says_nothing(place: str, value: str) -> bool:
    """Whether a value is markup and not text, for the kind of place it stands in."""
    if not _LETTER_OR_DIGIT.search(value) or place == "digest":
        return True
    if place == "text":
        return False
    if _FLAG.fullmatch(value):
        return True
    if place == "foreign":
        return False
    if _MARKUP.fullmatch(value) or value in _BUILT_IN:
        return True
    if place == "names" and _PANOSE.fullmatch(value):
        return True
    return place == "names" and not _IDENTIFIER.search(value)


def _place_of_text(tag: str) -> str:
    namespace, local = _split(tag)
    if not namespace.startswith(_KNOWN):
        return "foreign"
    return "text" if local in _TEXT_ELEMENTS else "known"


#: What gathers the pieces of one text: a paragraph of a drawing or a diagram, an equation.
_PARAGRAPHS = {
    "{http://schemas.openxmlformats.org/drawingml/2006/main}p": (
        "{http://schemas.openxmlformats.org/drawingml/2006/main}t"
    ),
    "{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath": (
        "{http://schemas.openxmlformats.org/officeDocument/2006/math}t"
    ),
}
#: The longest attribute read as the name of a value.
_LONGEST_NAME = 60
_CHART = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"


def _named(element: Any, name: str | None = None) -> _Label | None:
    """What the name of an attribute, or of an element, of somebody's own XML says of its value.

    ``<nazwisko>Wichrowska</nazwisko>`` names its value as a field of JSON does, and so does
    ``<pole nazwa="nazwisko">``. An element or an attribute that only holds one,
    ``<urodzona><data>``, ``<pole nazwa="nazwisko" wartosc="Wichrowska"/>``, leaves it to the
    element it is in.
    """
    if name is None:
        label, key = _label_of_element(element), _split(element.tag)[1]
    else:
        key = _split(name)[1]
        label = _label_of(key)
    if label is not None or not _only_holds(key):
        return label
    above = element if name is not None else element.getparent()
    return None if above is None else _label_of_element(above)


def _label_of_element(element: Any) -> _Label | None:
    """What an element says of its value: an attribute that names it first, then its own name."""
    for name, value in element.items():
        if _split(name)[1].lower() in NAMING_ATTRIBUTES and len(value) <= _LONGEST_NAME:
            label = _label_of(value)
            if label is not None:
                return label
    return _label_of(_split(element.tag)[1])


def _under(label: _Label | None, value: str, write: Callable[[str], None]) -> Segment:
    """A value read after the label its name gives it; the label is written nowhere."""
    held = value.strip()
    if held != value and held:
        # Indented XML has the value on a line of its own, where its label did not reach it.
        before, after = value[: value.index(held)], value[value.index(held) + len(held) :]
        return _under(label, held, lambda new: write(before + new + after))
    text = with_lost_zeros(value, labelled=label is not None and label.before == "PESEL: ")
    if label is None or not (label.texts or text.strip().isdigit()):
        return single(text, write)
    if text.isdigit() and len(text) in label.digits:
        text = text.zfill(next((width for width in label.widths if len(text) <= width), 0))
    quote = ("'" if '"' in text else '"') if label.quoted and not text.isdigit() else ""
    return Segment([Run(label.before + quote), Run(text, write), Run(quote)])


def drop_notes(root: Any, touch: Callable[[], None]) -> None:
    """Take the comments and the processing instructions out of a part: no program shows them."""
    from lxml import etree

    if root.getprevious() is not None or root.getnext() is not None:
        touch()  # they stand outside the root, which alone is written back
    if next(root.iter(etree.Comment, etree.ProcessingInstruction), None) is not None:
        etree.strip_elements(root, etree.Comment, etree.ProcessingInstruction, with_tail=False)
        touch()


def sweep(
    root: Any, touch: Callable[[], None], done: set[Any], *, foreign: bool = False
) -> Iterator[Segment]:
    """Every text and attribute of a part that is not known to be markup.

    Args:
        root: the part.
        touch: called when something in it is written.
        done: the elements and the (element, attribute) pairs read already, or known to say nothing.
        foreign: read the part as data of the document's own, whatever its namespace: there a
            number is not a size, and an element's name tells what its text is.
    """
    for element in root.iter():
        tag = element.tag
        if not isinstance(tag, str):
            continue
        for name, value in element.items():
            if (element, name) in done:
                continue
            write = attribute(element, name, touch)
            if foreign:
                if not _says_nothing("foreign", value):
                    yield _under(_named(element, name), value, write)
            elif _LONG_NUMBER.fullmatch(value) and _place(tag, name) in ("known", "names"):
                if not _holds_an_id(tag, name):
                    # A token is no size, and Word opens no file that has one for it.
                    yield single(value, lambda _, write=write: write("0"))  # type: ignore[misc]
            elif not _says_nothing(_place(tag, name), value):
                yield single(value, write)
        if tag in _PARAGRAPHS:
            runs = []
            for piece in element.iter(_PARAGRAPHS[tag]):
                if piece not in done and piece.text:
                    done.add(piece)
                    runs.append(Run(piece.text, _text(piece, touch)))
            if any(run.text.strip() for run in runs):
                yield Segment(runs)
        if element.text and element not in done and element.text.strip():
            place = "foreign" if foreign else _place_of_text(tag)
            if not _says_nothing(place, element.text.strip()):
                write = _text(element, touch)
                if foreign:
                    yield _under(_named(element), element.text, write)
                else:
                    yield single(element.text, write)
        if element.tail and element is not root and element.tail.strip():
            yield single(element.tail, _tail(element, touch))


def attribute(element: Any, name: str, touch: Callable[[], None]) -> Callable[[str], None]:
    """Write masked text to an attribute."""

    def write(text: str) -> None:
        element.set(name, text)
        touch()

    return write


def _text(element: Any, touch: Callable[[], None]) -> Callable[[str], None]:
    def write(text: str) -> None:
        touch()
        point = element.getparent()
        if element.tag == _CHART + "v" and point is not None:
            numbers = point.getparent()
            if numbers is not None and numbers.tag in (_CHART + "numCache", _CHART + "numLit"):
                # A token is no number: the chart loses the point rather than its shape.
                numbers.remove(point)
                return
        element.text = text

    return write


def _tail(element: Any, touch: Callable[[], None]) -> Callable[[str], None]:
    def write(text: str) -> None:
        element.tail = text
        touch()

    return write
