"""The text of a DOCX as its reader sees it, in the order it stands in the document.

python-docx gives the paragraphs and the tables of the body apart, and only the ones that lie right
in it. The rest of what Word shows is read here from the XML: a table where it stands, a table in a
cell, a content control, a text box, an insertion somebody tracked, headers, footers and notes.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from polanon.docs._cells import NEARBY, TooMuchError, with_joined_boxes

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"

#: What Word does not show: text deleted or moved away, codes of fields, properties.
_HIDDEN = frozenset(
    _W + name for name in ("del", "moveFrom", "instrText", "delInstrText", "delText", "pPr", "rPr",
                           "sectPr", "tblPr", "tblGrid", "trPr", "tcPr", "sdtPr", "sdtEndPr")
)  # fmt: skip
_SHOWN = {
    _W + "tab": "\t", _W + "ptab": "\t", _W + "cr": "\n", _W + "noBreakHyphen": "-",
}  # fmt: skip
#: The parts that hold text outside the body, by the last word of their relationship.
_BESIDE = {
    "header": "--- nagłówek ---",
    "footer": "--- stopka ---",
    "footnotes": "--- przypisy dolne ---",
    "endnotes": "--- przypisy końcowe ---",
}
#: What is shown and not read, by the last word of the relationship: said in the log.
_UNREAD = {
    "aFChunk": "embedded files shown as text",
    "chart": "charts",
    "diagramData": "SmartArt diagrams",
}


def lines_of(document: Any, max_cells: int) -> Iterator[list[str]]:
    """Yield the text of a document of python-docx: a paragraph, or the cells of a table row.

    The body comes first; the headers, the footers and the notes after it, each under a heading.

    Raises:
        ValueError: for a part that declares a DTD, whose entities hold text nothing here shows.
        TooMuchError: for tables that come to more than `max_cells` cells.
    """
    reader = _Reader(max_cells)
    yield from reader.blocks(_checked(document.element).find(_W + "body"))
    seen = set()
    beside = [
        (list(_BESIDE).index(kind), relationship.target_part)
        for relationship in document.part.rels.values()
        if not relationship.is_external
        and (kind := relationship.reltype.rsplit("/", 1)[-1]) in _BESIDE
    ]
    for kind, part in sorted(beside, key=lambda item: item[0]):
        lines = list(reader.blocks(_root_of(part)))
        text = "\n".join("\t".join(line) for line in lines)
        if text.strip() and text not in seen:  # the first page often has the header of the others
            seen.add(text)
            yield [list(_BESIDE.values())[kind]]
            yield from lines


def unread(document: Any) -> list[str]:
    """Name the kinds of content Word shows that :func:`lines_of` does not read."""
    kinds = {relation.reltype.rsplit("/", 1)[-1] for relation in document.part.rels.values()}
    return [name for kind, name in _UNREAD.items() if kind in kinds]


def _root_of(part: Any) -> Any:
    from lxml import etree

    element = getattr(part, "element", None)
    if element is None:
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        element = etree.fromstring(part.blob, parser)
    return _checked(element)


def _checked(root: Any) -> Any:
    if root.getroottree().docinfo.internalDTD is not None:
        raise ValueError("a part of the document declares a DTD")
    return root


def _shown_children(element: Any) -> Iterator[Any]:
    """The children Word shows: of a drawing kept in two forms, the first."""
    for child in element:
        if not isinstance(child.tag, str) or child.tag in _HIDDEN:
            continue
        if child.tag == _MC + "AlternateContent":
            form = next(iter(child), None)
            if form is not None:
                yield from _shown_children(form)
        else:
            yield child


class _Reader:
    """Walks a story, counting the cells of its tables."""

    def __init__(self, max_cells: int) -> None:
        self._left = max_cells
        #: The last texts read, which may name what the boxes of the next row hold.
        self._last: list[str] = []

    def blocks(self, element: Any) -> Iterator[list[str]]:
        """The paragraphs and the rows of tables in an element, whatever wraps them."""
        if element is None:
            return
        for child in _shown_children(element):
            if child.tag == _W + "p":
                yield from self._paragraph(child)
            elif child.tag == _W + "tbl":
                yield from self._table(child)
            else:
                yield from self.blocks(child)

    def _paragraph(self, paragraph: Any) -> Iterator[list[str]]:
        inside: list[Any] = []
        text = "".join(_pieces(paragraph, inside))
        if text.strip():
            self._last = [*self._last, text][-NEARBY:]
            yield [text]
        for box in inside:
            yield from self.blocks(box)

    def _table(self, table: Any) -> Iterator[list[str]]:
        above: list[str] = []
        for row in _rows(table, _W + "tr"):
            cells: list[str] = []
            nested: list[list[str]] = []
            for cell in _rows(row, _W + "tc"):
                span, goes_on = _merged(cell)
                if goes_on and len(cells) < len(above):
                    text = above[len(cells)]
                else:
                    text = self._cell(cell, nested)
                self._left -= span
                if self._left < 0:
                    raise TooMuchError
                # A merged cell comes once for every column it spans, under whose heading it stands.
                cells.extend([text] * span)
            above = cells
            shown = with_joined_boxes(cells, self._last)
            if any(shown):
                self._last = [*self._last, *filter(None, shown[:NEARBY])][-NEARBY:]
                yield shown
            yield from nested

    def _cell(self, cell: Any, nested: list[list[str]]) -> str:
        """The paragraphs of a cell; its text boxes and tables go to `nested`, to follow the row."""
        lines: list[str] = []

        def read(element: Any) -> None:
            for child in _shown_children(element):
                if child.tag == _W + "p":
                    inside: list[Any] = []
                    lines.append("".join(_pieces(child, inside)))
                    for box in inside:
                        nested.extend(self.blocks(box))
                elif child.tag == _W + "tbl":
                    nested.extend(self._table(child))
                else:
                    read(child)

        read(cell)
        return "\n".join(lines).strip()


def _pieces(element: Any, inside: list[Any]) -> Iterator[str]:
    """The text of a paragraph in order; the text boxes in it go to `inside`."""
    for child in _shown_children(element):
        tag = child.tag
        if tag in (_W + "t", _M + "t"):
            yield child.text or ""
        elif tag in _SHOWN:
            yield _SHOWN[tag]
        elif tag == _W + "br":
            if child.get(_W + "type") in (None, "textWrapping"):
                yield "\n"
        elif tag == _W + "txbxContent":
            inside.append(child)
        else:
            yield from _pieces(child, inside)


def _rows(element: Any, tag: str) -> Iterator[Any]:
    """The rows of a table or the cells of a row, also in a control or an insertion."""
    for child in _shown_children(element):
        if child.tag == tag:
            yield child
        elif child.tag not in (_W + "tr", _W + "tc"):
            yield from _rows(child, tag)


def _merged(cell: Any) -> tuple[int, bool]:
    """How many columns a cell spans, and whether it goes on from the cell above."""
    properties = cell.find(_W + "tcPr")
    if properties is None:
        return 1, False
    span = properties.find(_W + "gridSpan")
    down = properties.find(_W + "vMerge")
    width = 1 if span is None else int(span.get(_W + "val", "1"))
    return max(width, 1), down is not None and down.get(_W + "val", "continue") == "continue"
