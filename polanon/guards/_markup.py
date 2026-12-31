"""Values that XML or HTML names: ``<nazwisko>Żółw</nazwisko>``, ``<td>KRS</td><td>...</td>``.

A tag, an attribute of it or the text before it says what the text inside is. This is no parser: a
prompt holds a piece of a page or of a log, with tags that never close, so every tag is read as it
comes and one that fits nothing is passed over. Like :mod:`polanon.guards._tables`, this only finds
which text names which value.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from polanon.guards import _tables
from polanon.guards._tables import Named

#: A tag with its attributes, one written with entities, ``&lt;nazwisko&gt;``, and what else stands
#: in angle brackets. No part of it runs over another "<", so many unclosed ones are read once.
_TAG = re.compile(
    r"<(?P<close>/?)(?P<name>[^\W\d][\w.:-]{0,99})(?![\w.:-])"
    r"(?P<attributes>(?:[^<>\"']++|\"[^\"<]*+\"|'[^'<]*+')*+)>"
    r"|&lt;(?P<escaped_close>/?)(?P<escaped>[^\W\d][\w.:-]{0,99})"
    r"(?P<escaped_attributes>(?:[ \t]{1,9}[^&<>]{0,300})?)/?&gt;"
    r"|<!--|-->|<!\[CDATA\[|\]\]>|<[!?][^<>]*+>"
)
_CELL_TAG = re.compile(r"(?i)(?:<|&lt;)t[dh]\b")
_ATTRIBUTE = re.compile(
    r"(?<![\w:.-])(?P<name>[^\W\d][\w:.-]{0,60})\s{0,9}=\s{0,9}"
    r"(?:\\?\"(?P<dq>[^\"\\]{1,200})\\?\"|\\?'(?P<sq>[^'\\]{1,200})\\?')"
)
_SPACE = re.compile(r"\s++|&nbsp;|&#160;")
_SPACE_ENTITIES = ("&nbsp;", "&#160;")  # of one length
#: What may stand right before a tag that never closes and still names the text after it. Glued to a
#: word it is code, ``List<Nazwisko>``, and in ``<user>:<password>@host`` a place to fill in.
_BEFORE_AN_UNCLOSED = re.compile(r"(?:^|[\s>\"';(\[„“”«»])\Z")
#: The text such a tag names: right after it and up to the end of its line. After a space it is as
#: often the sentence around a place to fill in, "Panie <nazwisko> Dziękujemy".
_AFTER_AN_UNCLOSED = re.compile(r"[^\s@:/.,;|)\]}<>=\"'\\-][^\r\n]*")
#: What stands before a string of JSON or of code that has tags in it, with its key if it has one,
#: ``{"text": "<b>Hasło:</b> Zima2026!"}``, and after it.
_BEFORE_A_STRING = re.compile(r"(?:[\"'](?P<key>[^\"'\n]{1,60})[\"']\s{0,20}:|[:=,(\[])\s{0,20}\Z")
_FARTHEST_KEY = 110
_AFTER_A_STRING = re.compile(r"\s{0,20}(?:[,}\])]|\Z)")
_LONGEST_NAME = 60
_LONGEST_VALUE = 200
_DEEPEST = 64

#: Attributes that name the value of their element, and those that hold it.
NAMING_ATTRIBUTES = (
    "name",
    "nazwa",
    "key",
    "klucz",
    "field",
    "pole",
    "itemprop",
    "data-label",
    "etykieta",
)
#: Elements of a page that say nothing about their text by their own name.
_OF_A_PAGE = frozenset({
    "article", "body", "dd", "dl", "dt", "footer", "form", "head", "header", "html", "li", "main",
    "nav", "ol", "section", "table", "tbody", "td", "tfoot", "thead", "tr", "ul",
})  # fmt: skip
#: Elements whose ``id`` may name their one text. On a section or a heading it names a part of the
#: page: ``<section id="miasto">Aktualności``.
_NAMED_BY_ID = frozenset({
    "address", "b", "bdi", "bdo", "big", "cite", "code", "data", "dd", "div", "em", "font",
    "i", "input", "kbd", "li", "mark", "output", "p", "pre", "samp", "small", "span", "strong",
    "td", "textarea", "u", "var",
})  # fmt: skip
_HOLDING = ("value", "wartosc", "wartość", "val")
#: Elements that dress a text and say nothing about it.
_DRESSING = frozenset({
    "b", "big", "br", "code", "div", "em", "font", "i", "mark", "p", "small", "span", "strong",
    "sub", "sup", "u",
})  # fmt: skip
#: Elements that only hold what the one around them names: ``<urodzona><data>1985-03-12``.
_ONLY_HOLDS = frozenset({
    "current", "data", "date", "new", "nr", "number", "numer", "old", "string", "text", "val",
    "value", "wartosc", "wartość",
})  # fmt: skip
#: Elements of HTML that never close.
_VOID = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr",
})  # fmt: skip
#: Elements whose text is a caption of the page itself and never the value of a field.
_CAPTIONS = frozenset({
    "a", "button", "caption", "h1", "h2", "h3", "h4", "h5", "h6", "label", "legend", "option",
    "script", "style", "th", "title",
})  # fmt: skip
#: Elements whose text names the value in the next one: ``<dt>Nazwisko</dt><dd>Żółw</dd>``.
_BEFORE_A_VALUE = frozenset({
    "dt", "etykieta", "field", "key", "klucz", "label", "name", "nazwa", "pole",
})  # fmt: skip
#: Elements that hold a label and its value one after the other: ``<div>Nazwisko</div><div>Żółw``.
_SIDE_BY_SIDE = frozenset({"div", "p", "span"})
#: Fields to fill in: what follows an empty one is not its value.
_CONTROLS = frozenset({"input", "select", "textarea"})
_BUTTONS = frozenset({"button", "image", "reset", "submit"})


#: A value with its name, and whether the text may as well be the page's own words: ``<haslo>``
#: holds a password whatever it looks like, but beside "Hasło" may stand a remark about one.
Found = tuple[Named, bool]


def _attributes_of(match: re.Match[str]) -> str:
    """The group that holds the attributes of a tag, ``<pole ...>`` or ``&lt;pole ...&gt;``."""
    return "attributes" if match["attributes"] is not None else "escaped_attributes"


def _trimmed(text: str, start: int, end: int) -> tuple[int, int]:
    """Leave out the spaces around a piece of a text, also those written as entities."""
    while start < end and (space := _SPACE.match(text, start, end)):
        start = space.end()
    while start < end:
        if text[end - 1].isspace():
            end -= 1
        elif text.endswith(_SPACE_ENTITIES, start, end):
            end -= len(_SPACE_ENTITIES[0])
        else:
            break
    return start, end


@dataclass
class _Element:
    """An open element: its name, the name an attribute gives its value, and the values in it.

    What it names if it never closes is kept apart.
    """

    name: str
    given: str | None
    by_id: str | None = None
    #: How many texts were read before it.
    before: int = 0
    values: list[Found] = field(default_factory=list)
    texts: list[tuple[int, int]] = field(default_factory=list)
    unclosed: list[Found] = field(default_factory=list)

    @property
    def tag(self) -> str:
        return self.name.lower()

    def named(self) -> Iterator[Found]:
        """What the element names once it is closed: by its ``id`` only the one text it holds."""
        yield from self.values
        if self.by_id is not None and len(self.texts) == 1:
            yield Named(self.by_id, *self.texts[0]), True


@dataclass
class _Rows:
    """The table being read. A cell counts as its first text, or as empty with a label inside."""

    rows: list[list[tuple[int, int]]] = field(default_factory=list)
    headings: list[list[bool]] = field(default_factory=list)
    in_a_cell: bool = False

    def add_row(self) -> None:
        self.in_a_cell = False
        self.rows.append([])
        self.headings.append([])

    def add_cell(self, position: int, *, heading: bool) -> None:
        if not self.rows:
            self.add_row()
        self.rows[-1].append((position, position))
        self.headings[-1].append(heading)
        self.in_a_cell = True

    def follow(self, tag: str, position: int, *, closes: bool) -> None:
        """Start or end a row or a cell with its tag."""
        if tag == "tr" and not closes:
            self.add_row()
        elif tag in ("td", "th", "tr"):
            self.in_a_cell = False
            if not closes:
                self.add_cell(position, heading=tag == "th")

    def add_text(self, start: int, end: int, *, labelled: bool) -> None:
        if not self.in_a_cell:
            return
        first, last = self.rows[-1][-1]
        if first == last:
            self.rows[-1][-1] = (start, end)
        elif labelled:  # "<td><b>Nazwisko:</b> Żółw</td>" names nothing in the next cell
            self.empty_cell()

    def empty_cell(self) -> None:
        if self.in_a_cell:
            first, _ = self.rows[-1][-1]
            self.rows[-1][-1] = (first, first)
            self.in_a_cell = False

    def take(self) -> Iterator[_tables.Table]:
        """The rows read so far, each on its own where a heading stands in front of its value."""
        rows = [row for row in self.rows if row]
        headings = [row for row in self.headings if row]
        self.rows, self.headings, self.in_a_cell = [], [], False
        if not rows:
            return
        if headings[0][0] and not all(headings[0]):
            yield from (_tables.Table([row], "<", False) for row in rows)
        else:
            yield _tables.Table(rows, "<", all(headings[0]))


class _Reader:
    """One pass over the tags of a text."""

    def __init__(
        self, text: str, names_a_field: Callable[[str], bool], *, side_by_side: bool
    ) -> None:
        self.text = text
        self.names_a_field = names_a_field
        self.side_by_side = side_by_side
        self.open: list[_Element] = []
        self.table = _Rows()
        #: The last text, when short enough for a label, and whether it names the next one: for
        #: certain after a colon, "<b>Hasło:</b>", or by the element it stands in, "<dt>Hasło</dt>".
        self.label = ""
        self.waits = False
        self.certain = False
        #: How many texts were read so far, and which element, now closed, held the last one alone.
        self.read_so_far = 0
        self.beside = ""
        #: Where the text has to start that the last tag names even if its element never closes.
        self.unclosed_at = -1
        #: Where the last text ends that is named so: a tag glued to it is no code but the next
        #: field, "<imie>Szczepan<nazwisko>Żółw".
        self.unclosed_to = -1
        #: The quote that ends the string of JSON or of code these tags are in, if they are in one.
        self.quote = ""

    def read(self) -> Iterator[Found]:
        position = 0
        for match in _TAG.finditer(self.text):
            yield from self._between(position, match.start())
            position = match.end()
            name = match["name"] or match["escaped"]
            if name is None:
                continue
            name = name.rpartition(":")[2]  # without the prefix of a namespace
            closes = bool(match["close"] or match["escaped_close"])
            yield from self._cell(name.lower(), match.end(), closes=closes)
            if closes:
                yield from self._close(name.lower())
            else:
                yield from self._open(name, match)
        yield from self._between(position, len(self.text))
        yield from self._rows()
        for element in self.open:
            yield from element.unclosed

    def _between(self, start: int, end: int) -> Iterator[Found]:
        """Read what stands between two tags, but not the code around a string they are in."""
        if start == end:
            return
        if self.quote:
            closing = self._end_of_the_string(start, end)
            if closing is None:
                yield from self._piece(start, end)
                return
            yield from self._piece(start, closing)
            self.quote = self.label = ""
            self.waits = self.certain = False
            start = closing + 1
        opening = max(self._start_of_a_string(quote, start, end) for quote in "\"'")
        if opening < 0:
            yield from self._piece(start, end)
            return
        self.quote = self.text[opening]
        yield from self._piece(opening + 1, end)
        before = _BEFORE_A_STRING.search(self.text, max(start, opening - _FARTHEST_KEY), opening)
        if before and before["key"] and not self.text[opening + 1 : end].strip():
            self.label = before["key"]  # {"nazwisko": "<b>Żółw</b>"}
            self.waits = self.certain = True

    def _end_of_the_string(self, start: int, end: int) -> int | None:
        """Where the string being read ends, if before `end`."""
        at = self.text.find(self.quote, start, end)
        while at >= 0 and _AFTER_A_STRING.match(self.text, at + 1) is None:
            at = self.text.find(self.quote, at + 1, end)
        return None if at < 0 else at

    def _start_of_a_string(self, quote: str, start: int, end: int) -> int:
        """Where the last such quote opens a string that runs on past `end`, or -1."""
        at = self.text.rfind(quote, start, end)
        if at < 0 or not _BEFORE_A_STRING.search(self.text, max(start, at - _FARTHEST_KEY), at):
            return -1
        return at

    def _piece(self, start: int, end: int) -> Iterator[Found]:
        """Read the text between two tags."""
        self._name_without_a_close(start, end)
        start, end = _trimmed(self.text, start, end)
        if start == end:
            return
        self.read_so_far += 1
        self.beside = ""
        value = start
        if self.text[start] == ":" and self.label:  # "<b>Nazwisko</b>: Żółw"
            self.waits = self.certain = True
            value, _ = _trimmed(self.text, start + 1, end)
            if value == end:
                return
        tag = next((one.tag for one in reversed(self.open) if one.tag not in _DRESSING), "")
        labelled = self.waits
        if labelled and tag not in _CAPTIONS and end - value <= _LONGEST_VALUE:
            spaced = any(map(str.isspace, self.text[value:end]))
            yield Named(self.label, value, end), spaced or not self.certain
        self.table.add_text(start, end, labelled=labelled and self.certain)
        inside, colon, _ = self.text[start : min(end, start + _LONGEST_NAME)].partition(":")
        if colon and start + len(inside) + 1 < end and self.names_a_field(inside):
            self.table.empty_cell()  # "<td>Nazwisko: Żółw</td>" is a label with its own value
        if end - start <= _LONGEST_VALUE:
            self._name_by_elements(start, end)
        self.label = self.text[start:end] if end - start <= _LONGEST_NAME else ""
        self.certain = self.label.endswith(":")
        self.waits = bool(self.label) and (self.certain or tag in _BEFORE_A_VALUE)

    def _name_by_elements(self, start: int, end: int) -> None:
        """Keep a text under the name of the element it is in until that element closes."""
        for element in self.open:
            if element.by_id is not None and len(element.texts) < 2:
                element.texts.append((start, end))
        for element in reversed(self.open):
            if element.given is not None and element.tag not in _CAPTIONS:
                element.values.append((Named(element.given, start, end), True))
            if element.tag in _DRESSING:
                continue
            if element.tag not in _ONLY_HOLDS:
                element.values.append((Named(element.name, start, end), False))
                return

    def _name_without_a_close(self, start: int, end: int) -> None:
        """Keep the line right after an open tag, for when that never closes: ``<nazwisko>Żółw``."""
        if self.unclosed_at != start:
            return
        element = next((one for one in reversed(self.open) if one.tag not in _DRESSING), None)
        line = _AFTER_AN_UNCLOSED.match(self.text, start, min(end, start + _LONGEST_VALUE + 1))
        if line is None or element is None:
            return
        first, last = _trimmed(
            self.text, line.start(), line.start() + len(line[0].rstrip(";, \t)]”“»«\"'"))
        )
        if last - first > _LONGEST_VALUE:
            return
        self.unclosed_to = end
        spaced = any(map(str.isspace, self.text[first:last]))
        element.unclosed.append((Named(element.name, first, last), spaced))
        if element.given is not None:
            element.unclosed.append((Named(element.given, first, last), True))

    def _open(self, name: str, match: re.Match[str]) -> Iterator[Found]:
        tag = name.lower()
        attributes = {
            one["name"].lower(): one["dq"] or one["sq"]
            for one in _ATTRIBUTE.finditer(match[_attributes_of(match)])
        }
        given = next((attributes[key] for key in NAMING_ATTRIBUTES if key in attributes), None)
        by_id = attributes.get("id") if tag in _NAMED_BY_ID else None
        held = self._held_by_an_attribute(match)
        if held is not None and attributes.get("type", "").lower() not in _BUTTONS:
            for key in (given, by_id, name, self.label if self.waits else None):
                if key is not None:
                    yield Named(key, *held), False
        if self.beside and tag == self.beside and self.names_a_field(self.label):
            self.waits = True  # and not certain: the two may be headings as well
        self.beside = ""
        if tag in _CONTROLS:
            self.waits = False
        closed = match[_attributes_of(match)].endswith("/") or match[0].endswith("/&gt;")
        if tag not in _VOID and not closed:
            self.open.append(_Element(name, given, by_id, self.read_so_far))
            if tag in _DRESSING:
                if self.unclosed_at == match.start():  # "<nazwisko><b>Żółw"
                    self.unclosed_at = match.end()
            elif (given is not None or tag not in _OF_A_PAGE) and tag not in _CAPTIONS:
                before = self.text[max(0, match.start() - 1) : match.start()]
                if match.start() == self.unclosed_to or _BEFORE_AN_UNCLOSED.search(before):
                    self.unclosed_at = match.end()
            for element in self.open[:-_DEEPEST]:  # a log of tags of which none closes
                yield from element.unclosed
            del self.open[:-_DEEPEST]

    @staticmethod
    def _held_by_an_attribute(match: re.Match[str]) -> tuple[int, int] | None:
        """Where the value of ``<pole nazwa="nazwisko" wartosc="Żółw"/>`` stands in the text."""
        group = _attributes_of(match)
        for one in _ATTRIBUTE.finditer(match[group]):
            if one["name"].lower() in _HOLDING:
                start, end = one.span("sq" if one["dq"] is None else "dq")
                return match.start(group) + start, match.start(group) + end
        return None

    def _close(self, tag: str) -> Iterator[Found]:
        """Close an element with all that is open in it; a tag that closes none is passed over.

        One that never closes names only the line right after it, see `_name_without_a_close`:
        ``List<Nazwisko> Lista`` is code.
        """
        for depth in range(len(self.open) - 1, -1, -1):
            if self.open[depth].tag == tag:
                alone = self.read_so_far == self.open[depth].before + 1
                self.beside = tag if alone and self.side_by_side and tag in _SIDE_BY_SIDE else ""
                for element in self.open[depth:]:
                    yield from element.named()
                del self.open[depth:]
                return

    def _cell(self, tag: str, position: int, *, closes: bool) -> Iterator[Found]:
        """Follow the rows and the cells of a table."""
        if tag == "table":
            yield from self._rows()
        else:
            self.table.follow(tag, position, closes=closes)

    def _rows(self) -> Iterator[Found]:
        for table in self.table.take():
            for one in _tables.named_in(self.text, table, self.names_a_field):
                yield one, True


def named(
    text: str, names_a_field: Callable[[str], bool], *, side_by_side: bool = False
) -> Iterator[Found]:
    """Yield every value of a text that a tag, an attribute, a label or a heading names.

    Args:
        text: the text to read.
        names_a_field: whether a cell of a table is the name of a field, any one it may have.
        side_by_side: whether a label alone in a ``div``, ``p`` or ``span`` names the text of the
            next one. For a value with a shape of its own: a page writes code so, too, word by word
            in its colours, and what stands after "password" there is no password.
    """
    if "<" in text or "&lt;" in text:
        yield from _Reader(text, names_a_field, side_by_side=side_by_side).read()


def tables(text: str) -> Iterator[_tables.Table]:
    """Yield the tables of a text written in HTML, for what the cells tell about each other."""
    if _CELL_TAG.search(text) is None:
        return
    table = _Rows()
    position = 0
    for match in _TAG.finditer(text):
        start, end = _trimmed(text, position, match.start())
        if start < end:
            table.add_text(start, end, labelled=False)
        position = match.end()
        tag = (match["name"] or match["escaped"] or "").rpartition(":")[2].lower()
        if tag == "table":
            yield from table.take()
        else:
            table.follow(tag, position, closes=bool(match["close"] or match["escaped_close"]))
    start, end = _trimmed(text, position, len(text))
    if start < end:
        table.add_text(start, end, labelled=False)
    yield from table.take()
