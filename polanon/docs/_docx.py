"""A DOCX file masked in place: every text it keeps, each run in its own formatting.

The file is a ZIP archive of XML parts, and every one of them is read: the body with its tables and
text boxes, the headers and footers, the notes and comments, and what Word keeps without showing it.
The parts and the attributes that pass into the copy unread are listed in
:mod:`polanon.docs._ooxml`; what is not on that list is masked, left out, or has the file refused.
All of it is masked as one text with one mapping, and each paragraph gets its share back run by
run, so the formatting of every run stays: a value that runs across several runs is written into the
first, in its formatting, and the others lose the part of it they held. Pictures and fonts are
copied as they are.

Who wrote, changed or commented on the document is cleared rather than masked: the author of the
file, of every tracked change and of every comment. A login or a nickname is not recognised as a
name, and the document reads no worse without them.
"""

from __future__ import annotations

import posixpath
import re
import shutil
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

from polanon.docs._cells import (
    NEARBY,
    boxes_in,
    check_document,
    may_hold_boxes,
    refuse_doctype,
    refuse_long_text,
)
from polanon.docs._ooxml import (
    DROPPED_LINKS,
    REFUSED_LINKS,
    RELATIONSHIP_ATTRIBUTES,
    Fate,
    attribute,
    drop_notes,
    fate_of,
    sweep,
)
from polanon.docs._segments import MASKED_TOKEN_RE, Run, Segment, single
from polanon.types import MaskingUnavailableError

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
#: The same elements in a file saved as a "Strict Open XML Document" (ISO 29500 Strict).
_STRICT = "{http://purl.oclc.org/ooxml/wordprocessingml/main}"
_W15 = "{http://schemas.microsoft.com/office/word/2012/wordml}"
_MICROSOFT = "http://schemas.microsoft.com/office/"
_XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
_CONTENT_TYPES = "{http://schemas.openxmlformats.org/package/2006/content-types}"
_RELATIONSHIPS = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_CORE = "{http://schemas.openxmlformats.org/package/2006/metadata/core-properties}"
_DC = "{http://purl.org/dc/elements/1.1/}"
_EXTENDED = "{http://schemas.openxmlformats.org/officeDocument/2006/extended-properties}"
_VT = "{http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes}"
_CUSTOM = "{http://schemas.openxmlformats.org/officeDocument/2006/custom-properties}"

#: The endings of the content types of the parts that hold a story: the body, a header, a footer,
#: the footnotes, the endnotes, the comments, and the building blocks of the glossary.
_STORIES = (
    ".main+xml",
    ".header+xml",
    ".footer+xml",
    ".footnotes+xml",
    ".endnotes+xml",
    ".comments+xml",
    ".glossary+xml",
)
#: The last word of the relationships that lead to them.
_STORY_LINKS = frozenset({
    "officeDocument", "header", "footer", "footnotes", "endnotes", "comments", "glossaryDocument",
})  # fmt: skip
_CORE_PROPERTIES = "application/vnd.openxmlformats-package.core-properties+xml"
_EXTENDED_PROPERTIES = "application/vnd.openxmlformats-officedocument.extended-properties+xml"
_CUSTOM_PROPERTIES = "application/vnd.openxmlformats-officedocument.custom-properties+xml"

#: Properties that name who wrote or last saved the file: cleared.
_PEOPLE = frozenset({_DC + "creator", _CORE + "lastModifiedBy", _EXTENDED + "Manager"})
#: Properties Word counts or sets itself, which say nothing about anybody. Every other is masked.
_COUNTED = frozenset(
    _EXTENDED + name
    for name in (
        "TotalTime", "Pages", "Words", "Characters", "Application", "DocSecurity", "Lines",
        "Paragraphs", "ScaleCrop", "LinksUpToDate", "CharactersWithSpaces", "SharedDoc",
        "HyperlinksChanged", "AppVersion",
    )
) | {_CORE + "revision"}  # fmt: skip
#: The template of a document made from none.
_NO_TEMPLATE = frozenset({"Normal", "Normal.dotm", "Normal.dot"})
#: Values of a custom property that are binary: the property is left out.
_BINARY = frozenset(
    _VT + name
    for name in ("blob", "oblob", "stream", "ostream", "storage", "ostorage", "vstream", "cf")
)
#: What Word keeps for itself and shows nowhere: where a mail merge takes its data from, with the
#: query and the path, and the data a field was made from, in a binary form.
_UNSHOWN = (_W + "mailMerge", _W + "fldData")
#: The elements that name a style by its id.
_STYLE_REFERENCES = frozenset(
    _W + name
    for name in (
        "pStyle", "rStyle", "tblStyle", "basedOn", "next", "link", "numStyleLink", "styleLink",
        "clickAndTypeStyle",
    )
)  # fmt: skip

#: The name Word gives a picture or a font: ``image12``, ``font1``.
_NUMBERED = re.compile(r"[A-Za-z]{1,20}\d{0,5}")

#: The elements that hold the text of a run.
_RUN_TEXTS = frozenset({_W + "t", _W + "delText", _W + "instrText", _W + "delInstrText"})
#: What a run's elements read as, for the ones that are not text of their own.
_SEPARATORS = {_W + "tab": "\t", _W + "ptab": "\t", _W + "cr": "\n", _W + "noBreakHyphen": "-"}


class Package:
    """A DOCX file, with its XML parts parsed and its pictures and fonts left in the archive."""

    def __init__(self, path: Path, *, restoring: bool = False) -> None:
        """Read the archive's directory and parse every part that is not a picture or a font.

        Args:
            path: the file.
            restoring: the file is a masked copy that gets its originals back, so nothing is left
                out of it: what a masked copy would lose is copied unread. A file that Word shows
                as text, ``altChunk``, is refused all the same, as its tokens would stay unseen.

        Raises:
            zipfile.BadZipFile, lxml.etree.XMLSyntaxError and the like: for a damaged file. The
                caller turns them into :data:`~polanon.docs.extract.UNREADABLE`.
            ValueError: for a file whose text this module would not see; turned into the same.
            TooMuchError: for one that would fill the memory; it is not parsed then.
            MaskingUnavailableError: for a part that is neither read nor safe to leave out, and for
                one that declares a DTD.
        """
        from lxml import etree

        check_document(path)
        self.path = path
        self._parser = etree.XMLParser(resolve_entities=False, no_network=True)
        self.trees: dict[str, Any] = {}
        self.changed: set[str] = set()
        self.dropped: set[str] = set()
        self._styles: dict[str, str] = {}
        #: The new name of each picture whose own name was masked, by its old one.
        self._pictures: dict[str, str] = {}
        with zipfile.ZipFile(path) as archive:
            self.members = [member for member in archive.infolist() if not member.is_dir()]
            names = {member.filename for member in self.members}
            if len({name.lower() for name in names}) != len(self.members):
                raise ValueError("two parts of the file have one name")
            types = self._content_types(archive)
            self.types = types
            links = self._links(archive, names)
            fates = {
                name: fate_of(name.lower(), types[name.lower()], links[name]) for name in names
            }
            if restoring:
                fates = {
                    name: fate
                    if fate is Fate.READ or links[name] & REFUSED_LINKS.keys()
                    # An embedded file, a signature: whoever worked on the copy put it there.
                    else Fate.COPY
                    for name, fate in fates.items()
                }
            for name, fate in fates.items():
                if fate is Fate.REFUSE:
                    known = [REFUSED_LINKS[link] for link in links[name] if link in REFUSED_LINKS]
                    raise MaskingUnavailableError(
                        "the document holds "
                        + (known[0] if known else "a part of a kind that is not read here")
                        + "; nothing of it is written"
                    )
            self._drop({name for name, fate in fates.items() if fate is Fate.DROP})
            for name in sorted(names - self.dropped, key=_reading_order(types)):
                if fates[name] is Fate.READ and name not in self.trees:
                    self.trees[name] = self._parsed(archive.read(name))
        if not restoring:
            self._forget_dropped()
        self._refuse_unread_stories()

    def _parsed(self, data: bytes) -> Any:
        """Parse a part, refusing one with a DTD, whatever its name and its encoding."""
        from lxml import etree

        root = etree.fromstring(data, self._parser)
        if root.getroottree().docinfo.internalDTD is not None:
            refuse_doctype()
        return root

    def _links(self, archive: zipfile.ZipFile, names: set[str]) -> dict[str, set[str]]:
        """Parse every ``.rels`` part; return the kinds of the relationships to each part."""
        links: dict[str, set[str]] = {name: set() for name in names}
        by_lowercase = {name.lower(): name for name in names}
        #: The parts each part refers to.
        self._leads_to: dict[str, set[str]] = {}
        for name in names:
            if not name.lower().endswith(".rels"):
                continue
            root = self.trees[name] = self._parsed(archive.read(name))
            leads_to = self._leads_to.setdefault(_owner(name).lower(), set())
            for link in root.iter(_RELATIONSHIPS + "Relationship"):
                target = by_lowercase.get(_target(name, link))
                if link.get("TargetMode") != "External" and target is not None:
                    links[target].add(_link_kind(link))
                    leads_to.add(target)
        return links

    def _drop(self, parts: set[str]) -> None:
        """Leave parts out of the copy, with their relationships and what only they lead to."""
        while parts:
            self.dropped |= parts
            gone = {name.lower() for name in self.dropped}
            still = {
                target
                for owner, targets in self._leads_to.items()
                if owner not in gone
                for target in targets
            }
            parts = (
                {target for owner in gone for target in self._leads_to.get(owner, ())}
                - still
                - self.dropped
            )
        for name in list(self.trees):
            if _owner(name).lower() in {part.lower() for part in self.dropped}:
                self.dropped.add(name)
                del self.trees[name]

    def _forget_dropped(self) -> None:
        """Take every mention of the parts left out from the parts that stay."""
        gone = {name.lower() for name in self.dropped}
        by_lowercase = {name.lower(): name for name in self.trees}
        for name, root in list(self.trees.items()):
            if name.lower() == "[content_types].xml":
                for element in list(root.iter(_CONTENT_TYPES + "Override")):
                    if element.get("PartName", "").lstrip("/").lower() in gone:
                        root.remove(element)
                        self.changed.add(name)
            elif name.lower().endswith(".rels"):
                ids = set()
                for link in list(root.iter(_RELATIONSHIPS + "Relationship")):
                    outside = link.get("TargetMode") == "External"
                    if (outside and _link_kind(link) in DROPPED_LINKS) or (
                        not outside and _target(name, link) in gone
                    ):
                        ids.add(link.get("Id"))
                        link.getparent().remove(link)
                        self.changed.add(name)
                owner = by_lowercase.get(_owner(name).lower())
                if ids and owner is not None:
                    _remove_users(self.trees[owner], ids)
                    self.changed.add(owner)

    def _refuse_unread_stories(self) -> None:
        """Refuse a file whose text :func:`_story` would not see, rather than copy it unmasked.

        A "Strict Open XML Document" keeps the content types of an ordinary DOCX and names every
        element in another namespace, so each of its parts read as a story without any text.

        Raises:
            ValueError: for a story written in another namespace, for one whose content type is not
                a story's, and for a file with no body.
        """
        names = {member.filename.lower() for member in self.members}
        for part, root in self.trees.items():
            if part.lower().endswith(".rels"):
                for target in _stories_named(part, root):
                    if target in names and not self.types.get(target, "").endswith(_STORIES):
                        raise ValueError("a header, footer or note is not marked as one")
        bodies = 0
        for name, root in self.trees.items():
            kind = self.types.get(name.lower(), "")
            if kind.endswith(_STORIES):
                bodies += kind.endswith(".main+xml")
                strict = next(root.iter(_STRICT + "*"), None)
                if strict is not None or not str(root.tag).startswith(_W):
                    raise ValueError("a part of the document is not in the namespace this reads")
        if not bodies:
            raise ValueError("the file names no part as the document's body")

    def _content_types(self, archive: zipfile.ZipFile) -> dict[str, str]:
        """Return the content type of every part, by its name in lowercase."""
        root = self._parsed(archive.read("[Content_Types].xml"))
        defaults = {
            element.get("Extension", "").lower(): element.get("ContentType", "")
            for element in root.iter(_CONTENT_TYPES + "Default")
        }
        overrides = {
            element.get("PartName", "").lstrip("/").lower(): element.get("ContentType", "")
            for element in root.iter(_CONTENT_TYPES + "Override")
        }
        types = {}
        for member in archive.infolist():
            name = member.filename.lower()
            extension = name.rsplit(".", 1)[-1] if "." in name else ""
            # A content type means the same in any letter case.
            types[name] = overrides.get(name, defaults.get(extension, "")).lower()
        return types

    def segments(self) -> list[Segment]:
        """Every text the file keeps, in reading order: the body first, the properties last.

        Collecting them also clears every author in the parts it reads.
        """
        found: list[Segment] = []
        rest: list[Segment] = []
        for name, root in self.trees.items():
            kind = self.types.get(name.lower(), "")
            touch = self._toucher(name)
            #: What was read already, or is known to say nothing.
            done: set[Any] = set()
            drop_notes(root, touch)
            _clear_people(root, touch)
            _leave_out(root, touch)
            if kind.endswith(_STORIES):
                found.extend(_story(root, touch, done))
            elif name.lower().endswith(".rels"):
                rest.extend(_external_targets(root, touch, done))
            elif kind in (_CORE_PROPERTIES, _EXTENDED_PROPERTIES, _CUSTOM_PROPERTIES):
                rest.extend(_properties(root, touch, done))
            elif kind.endswith((".styles+xml", ".styleswitheffects+xml")):
                rest.extend(self._style_names(root, touch, done))
            rest.extend(sweep(root, touch, done, foreign=_is_data(name)))
        rest.extend(self._picture_names())
        found.extend(rest)
        refuse_long_text(len(segment.text) + len(segment.end) for segment in found)
        return found

    def _picture_names(self) -> Iterator[Segment]:
        """The names of the pictures somebody named, "skan Jan Kowalski.png"; Word numbers them."""
        for member in self.members:
            folder, base = posixpath.split(member.filename)
            stem, extension = posixpath.splitext(base)
            if (
                member.filename in self.dropped
                or member.filename in self.trees
                or _NUMBERED.fullmatch(stem)
            ):
                continue

            def write(
                _: str, old: str = member.filename, folder: str = folder, extension: str = extension
            ) -> None:
                taken = {name.filename.lower() for name in self.members} | {
                    name.lower() for name in self._pictures.values()
                }
                number = 1
                while (new := f"{folder}/obraz{number}{extension}".lstrip("/")).lower() in taken:
                    number += 1
                self._pictures[old] = new

            yield single(stem, write)

    def _rename_pictures(self) -> None:
        """Write the new names of pictures where the file refers to them."""
        if not self._pictures:
            return
        new = {old.lower(): name for old, name in self._pictures.items()}
        for part, root in self.trees.items():
            if part.lower().endswith(".rels"):
                for link in root.iter(_RELATIONSHIPS + "Relationship"):
                    name = new.get(_target(part, link))
                    if name is not None and link.get("TargetMode") != "External":
                        link.set("Target", "/" + quote(name))
                        self.changed.add(part)
            elif part.lower() == "[content_types].xml":
                for element in root.iter(_CONTENT_TYPES + "Override"):
                    name = new.get(unquote(element.get("PartName", "")).lstrip("/").lower())
                    if name is not None:
                        element.set("PartName", "/" + quote(name))
                        self.changed.add(part)

    def _style_names(
        self, root: Any, touch: Callable[[], None], done: set[Any]
    ) -> Iterator[Segment]:
        """The names of the styles somebody made; one that is masked loses its id as well.

        Word makes the id from the name. Its own styles are known by their names, which stay.
        """
        made = {
            style.get(_W + "styleId"): style.get(_W + "customStyle") in ("1", "true", "on")
            for style in root.iter(_W + "style")
        }
        for style in root.iter(_W + "style"):
            name = style.find(_W + "name")
            if name is None or not name.get(_W + "val"):
                continue
            done.add((name, _W + "val"))
            other = style.find(_W + "link")
            # "Heading 1 Char" is Word's own as well, though it is marked as a custom style.
            if not made[style.get(_W + "styleId")] or (
                other is not None and not made.get(other.get(_W + "val"), True)
            ):
                continue

            def write(text: str, name: Any = name, style: Any = style) -> None:
                name.set(_W + "val", text)
                identifier = style.get(_W + "styleId", "")
                self._styles.setdefault(identifier, f"Styl{len(self._styles) + 1}x")
                touch()

            yield single(name.get(_W + "val"), write)

    def _rename_styles(self) -> None:
        """Give the styles whose names were masked their new ids, wherever one is named."""
        if not self._styles:
            return
        for name, root in self.trees.items():
            for element in root.iter(_W + "style", *_STYLE_REFERENCES):
                key = _W + ("styleId" if element.tag == _W + "style" else "val")
                if element.get(key) in self._styles:
                    element.set(key, self._styles[element.get(key)])
                    self.changed.add(name)

    def _toucher(self, name: str) -> Callable[[], None]:
        def touch() -> None:
            self.changed.add(name)

        return touch

    def save(self, target: Path) -> None:
        """Write the archive to `target`: the parts that changed anew, the others as they were."""
        from lxml import etree

        self._rename_styles()
        self._rename_pictures()
        with (
            zipfile.ZipFile(self.path) as source,
            zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive,
        ):
            for member in self.members:
                if member.filename in self.dropped:
                    continue
                name = self._pictures.get(member.filename, member.filename)
                info = zipfile.ZipInfo(name, member.date_time)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = member.external_attr
                if member.filename in self.changed:
                    data = etree.tostring(
                        self.trees[member.filename], encoding="UTF-8", standalone=True
                    )
                    archive.writestr(info, data)
                    continue
                with source.open(member) as reader, archive.open(info, "w") as writer:
                    shutil.copyfileobj(reader, writer)


def _is_data(name: str) -> bool:
    """Whether a part is the data content controls are bound to; its itemProps name schemas."""
    lowered = name.lower()
    return lowered.startswith("customxml/item") and not lowered.startswith("customxml/itemprops")


def _owner(rels: str) -> str:
    """Return the part a ``.rels`` part belongs to; for that of the package, an empty name."""
    folder, name = posixpath.split(rels)
    return posixpath.join(posixpath.dirname(folder), name[: -len(".rels")])


def _target(rels: str, link: Any) -> str:
    """Return the part a relationship leads to, in lowercase."""
    folder = posixpath.dirname(posixpath.dirname(rels))
    target = posixpath.join("/", folder, unquote(link.get("Target", "")))
    return posixpath.normpath(target).lstrip("/").lower()


def _link_kind(link: Any) -> str:
    return str(link.get("Type", "")).rsplit("/", 1)[-1].lower()


def _remove_users(root: Any, ids: set[Any]) -> None:
    """Remove the elements that show or run a part left out; the picture beside one stays."""
    for element in list(root.iter()):
        if element is not root and any(
            name.startswith(RELATIONSHIP_ATTRIBUTES) and value in ids
            for name, value in element.items()
        ):
            element.getparent().remove(element)


def _stories_named(name: str, relationships: Any) -> Iterator[str]:
    """The parts a ``.rels`` part calls the document, a header, a note and so on, in lowercase.

    Word finds a header by its relationship, so one whose content type says something else is
    shown, or offered for repair, though nothing here would read it.
    """
    for link in relationships.iter(_RELATIONSHIPS + "Relationship"):
        kind = link.get("Type", "").rsplit("/", 1)[-1]
        if kind in _STORY_LINKS and link.get("TargetMode") != "External":
            yield _target(name, link)


def _reading_order(types: dict[str, str]) -> Callable[[str], tuple[int, str]]:
    """Sort the body first, then the other stories, the relationships and the properties."""

    def order(name: str) -> tuple[int, str]:
        kind = types.get(name.lower(), "")
        if kind.endswith(".main+xml"):
            return 0, name
        if kind.endswith(_STORIES):
            return 1, name
        return 2, name

    return order


def _story(root: Any, touch: Callable[[], None], done: set[Any]) -> Iterator[Segment]:
    """The segments of a story part: every paragraph, its deleted text, codes and link tips.

    A paragraph is its own runs only: a text box anchored in one of them holds paragraphs of its
    own, which come after it. A value written one character in a cell, as in the boxes of a form, is
    one segment, in the paragraph of its first box. The cells of a row have tabs between them, so
    that a surname or a town is read under the heading of its column.
    """
    segments: list[Segment] = []
    #: The place of each paragraph's own text among them.
    places: dict[Any, int] = {}
    for paragraph, segment in _paragraphs(root, touch, done):
        if paragraph is not None:
            places[paragraph] = len(segments)
        segments.append(segment)
    paragraphs = set(places.values())
    for row in root.iter(_W + "tr"):
        _join_boxes(row, segments, places)
        _in_columns(row, segments, places, paragraphs)
    yield from segments


def _cells_of(row: Any) -> list[Any]:
    """The cells of a table row, without those of a table inside one of them."""
    return [tc for tc in row.iter(_W + "tc") if next(tc.iterancestors(_W + "tr")) is row]


def _in_columns(
    row: Any, segments: list[Segment], places: dict[Any, int], paragraphs: set[int]
) -> None:
    """Put the cells of a table row on one line, with a tab after each but the last.

    A row that is a table of its own, with several paragraphs in a cell, sets two parties to a
    contract side by side: it has no headings, and its lines are read as they stand.
    """
    cells = _cells_of(row)
    held = [[places[p] for p in cell.iter(_W + "p")] for cell in cells]
    if len(cells) < 2 or not all(held) or next(row.iter(_W + "tbl"), None) is not None:
        return
    # What a paragraph keeps beside its text, a field's code, stands after it and before the next.
    last = held[-1][-1] + 1
    while last < len(segments) and last not in paragraphs:
        last += 1
    starts = [cell[0] for cell in held]
    parts = [segments[start:end] for start, end in zip(starts, [*starts[1:], last], strict=True)]
    filled = [[part for part in cell if part.text.strip()] for cell in parts]
    if max(map(len, filled)) > 1 and not any(
        next(row.itersiblings(_W + "tr", preceding=above), None) is not None
        for above in (True, False)
    ):
        return
    for cell, inside, full in zip(cells, parts, filled, strict=True):
        for part in inside:
            part.end = " | " if any(part is one for one in full[:-1]) else ""
            for run in part.runs:
                if run.write is None and run.text == "\n":
                    run.text = " "
        inside[-1].end = "\t" * _columns(cell)
    parts[-1][-1].end = "\n"


def _columns(cell: Any) -> int:
    """How many columns a cell takes. Word makes no more than 63, and a file may claim any."""
    span = cell.find(f"{_W}tcPr/{_W}gridSpan")
    value = "" if span is None else span.get(_W + "val", "")
    return min(int(value), 63) if value.isascii() and value.isdigit() and int(value) else 1


def _join_boxes(row: Any, segments: list[Segment], places: dict[Any, int]) -> None:
    """Move the characters a table row holds one in a cell into the segment of the first."""
    cells = _cells_of(row)
    if len(cells) < 3:
        return
    held = [[places[p] for p in cell.iter(_W + "p") if segments[places[p]].text] for cell in cells]
    texts = ["\n".join(segments[place].text for place in cell) for cell in held]
    if not may_hold_boxes(texts):
        return
    first = next(place for cell in held for place in cell)
    last = max(place for cell in held for place in cell)
    before = [s.text for s in segments[max(0, first - 40) : first] if s.text.strip()][-NEARBY:]
    after = [s.text for s in segments[last + 1 : last + 10] if s.text.strip()][:2]
    for box in boxes_in(texts, [*before, *after]):
        whole = segments[held[box.cells[0]][0]]
        for index, cell in enumerate(box.cells):
            for place in held[cell]:
                part = segments[place]
                # The blanks beside a character in its box would keep the number in pieces.
                runs = [run for run in part.runs if run.text.strip()]
                part.runs = []
                whole.runs += [Run(".")] * (index in box.breaks) + runs


def _paragraphs(
    root: Any, touch: Callable[[], None], done: set[Any]
) -> Iterator[tuple[Any, Segment]]:
    """Every paragraph with its own text, then with None what else it keeps."""
    runs_of: dict[Any, list[tuple[Any, bool]]] = {}
    for run in root.iter(_W + "r"):
        paragraph, deleted = _place_of(run)
        if paragraph is not None:
            runs_of.setdefault(paragraph, []).append((run, deleted))
    for paragraph in root.iter(_W + "p"):
        shown = Segment()
        removed = Segment()
        codes = Segment()
        for run, deleted in runs_of.get(paragraph, ()):
            for child in run:
                tag = child.tag
                if tag in _RUN_TEXTS:
                    done.add(child)
                if tag == _W + "t":
                    (removed if deleted else shown).runs.append(_text_run(child, touch))
                elif tag == _W + "delText":
                    removed.runs.append(_text_run(child, touch))
                elif tag in (_W + "instrText", _W + "delInstrText"):
                    codes.runs.append(_text_run(child, touch))
                elif tag == _W + "br":
                    if child.get(_W + "type") in (None, "textWrapping"):
                        (removed if deleted else shown).runs.append(Run("\n"))
                elif tag in _SEPARATORS:
                    (removed if deleted else shown).runs.append(Run(_SEPARATORS[tag]))
        yield paragraph, shown
        if removed.text.strip():
            yield None, removed
        if codes.text.strip():
            yield None, codes
        for element in paragraph.iter(_W + "fldSimple", _W + "hyperlink"):
            if _place_of(element)[0] is not paragraph:
                continue
            name = _W + "instr" if element.tag == _W + "fldSimple" else _W + "tooltip"
            if element.get(name):
                done.add((element, name))
                yield None, single(element.get(name), attribute(element, name, touch))


def _place_of(element: Any) -> tuple[Any, bool]:
    """Return the paragraph an element is in, and whether it lies in text deleted or moved away."""
    deleted = False
    parent = element.getparent()
    while parent is not None and parent.tag != _W + "p":
        if parent.tag in (_W + "del", _W + "moveFrom"):
            deleted = True
        parent = parent.getparent()
    return parent, deleted


def _text_run(element: Any, touch: Callable[[], None]) -> Run:
    """A run of text kept in an element's text, with its spaces kept when it is written back."""

    def write(text: str) -> None:
        element.text = text
        element.set(_XML_SPACE, "preserve")
        touch()

    return Run(element.text or "", write)


#: Attributes that say who did something, whatever the namespace: ``w:author``, ``w15:userId``.
_WHO = frozenset({"author", "initials", "userId", "userName"})


def _clear_people(root: Any, touch: Callable[[], None]) -> None:
    """Clear who made each change and wrote each comment, their initials and their logins."""
    for element in root.iter():
        for name, value in element.items():
            if (
                value
                and name.rsplit("}", 1)[-1] in _WHO
                and name.startswith(("{" + _MICROSOFT, _W))
            ):
                element.set(name, "")
                touch()
    for presence in list(root.iter(_W15 + "presenceInfo")):
        presence.getparent().remove(presence)
        touch()


def _leave_out(root: Any, touch: Callable[[], None]) -> None:
    """Remove what Word shows nowhere and no rule could read."""
    for element in list(root.iter(*_UNSHOWN)):
        element.getparent().remove(element)
        touch()
    # A date picker keeps the date it shows, in a form no label stands beside; and who may change a
    # protected passage is named by a login.
    for tag, name in ((_W + "date", _W + "fullDate"), (_W + "permStart", _W + "ed")):
        for element in root.iter(tag):
            if element.attrib.pop(name, None) is not None:
                touch()


def _external_targets(root: Any, touch: Callable[[], None], done: set[Any]) -> Iterator[Segment]:
    """The targets of links that leave the file, such as ``mailto:`` addresses."""
    for relationship in root.iter(_RELATIONSHIPS + "Relationship"):
        target = relationship.get("Target")
        done.add((relationship, "Target"))  # inside the file it is the name of a part
        if relationship.get("TargetMode") == "External" and target:

            def write(text: str, element: Any = relationship) -> None:
                # A token is no part of an address: it is escaped so the link stays a valid one.
                element.set("Target", MASKED_TOKEN_RE.sub(lambda m: quote(m[0], safe=""), text))
                touch()

            yield single(target, write)


def _properties(root: Any, touch: Callable[[], None], done: set[Any]) -> Iterator[Segment]:
    """The document's properties: its title, subject, company and the like, and custom ones."""
    for element in list(root.iter()):
        if element.tag in _PEOPLE:
            if element.text:
                element.text = ""
                touch()
        elif element.tag in _COUNTED or element.tag == _EXTENDED + "HeadingPairs":
            done.update(element.iter())
        elif element.tag == _CUSTOM + "property":
            if any(value.tag in _BINARY for value in element.iter()):
                root.remove(element)
                touch()
            else:
                yield from _custom_property(element, touch, done)
        elif element not in done and element.text and element.text.strip():
            done.add(element)
            if element.get(_XSI_TYPE) != "dcterms:W3CDTF" and element.text not in _NO_TEMPLATE:
                yield single(element.text, _element_text(element, touch))


def _custom_property(element: Any, touch: Callable[[], None], done: set[Any]) -> Iterator[Segment]:
    """A property somebody added: its name, then its value, which the name may tell the kind of."""
    if element.get("name"):
        done.add((element, "name"))
        yield Segment([Run(element.get("name"), attribute(element, "name", touch))], ": ")
    for value in element.iter():
        if value is element or not value.text or not value.text.strip():
            continue
        done.add(value)
        if value.tag == _VT + "bool":
            continue
        text = value.text
        if value.tag in (_VT + "filetime", _VT + "date"):
            text = text.removesuffix("T00:00:00Z")

        def write(new: str, value: Any = value) -> None:
            value.tag = _VT + "lpwstr"  # a token is no number and no date
            value.text = new
            touch()

        yield single(text, write)


def _element_text(element: Any, touch: Callable[[], None]) -> Callable[[str], None]:
    def write(text: str) -> None:
        element.text = text
        touch()

    return write
