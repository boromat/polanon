"""Every text of a workbook outside its cells, found by walking what openpyxl holds of it.

A masked workbook is written by openpyxl from its own objects, so whatever they hold reaches the
copy and nothing else does. :func:`texts` walks all of them: the filters, the drop-down lists, the
names, the scenarios, the charts and what a later version may add. A string passes unread only when
openpyxl allows it a fixed set of values or :data:`_MARKUP` lists its place.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from typing import Any

from polanon.docs._formulas import names_in, titles_of
from polanon.docs._segments import MASKED_TOKEN_RE, Run, Segment, single
from polanon.types import MaskingUnavailableError

#: Attributes that hold the code of a formula, a reference to cells among them.
_FORMULAS = frozenset({
    ("DefinedName", "attr_text"), ("Rule", "formula"), ("FormatObject", "val"),
    ("DataValidation", "formula1"), ("DataValidation", "formula2"), ("TableFormula", "attr_text"),
    ("NumRef", "f"), ("StrRef", "f"), ("MultiLevelStrRef", "f"), ("Hyperlink", "location"),
    ("ExternalDefinedName", "refersTo"),
})  # fmt: skip
#: Attributes that hold a number format, whose text stands in quotes: ``0" zł"``.
_FORMATS = frozenset({
    ("Workbook", "_number_formats"), ("NamedStyle", "number_format"),
    ("NumberFormat", "formatCode"), ("NumFmt", "formatCode"), ("NumData", "formatCode"),
    ("NumVal", "formatCode"),
})  # fmt: skip
#: Names that formulas write without quotes, so a masked one needs a form they can write.
_IDENTIFIERS = frozenset({
    ("DefinedName", "name"), ("Table", "name"), ("Table", "displayName"),
    ("ExternalDefinedName", "name"),
})  # fmt: skip
#: Attributes that say nothing: where a thing is, how it looks, which part it is in.
_MARKUP = frozenset({
    ("Workbook", "encoding"), ("Workbook", "_colors"), ("Color", "rgb"), ("Color", "type"),
    ("ColorChoice", "srgbClr"), ("ColorChoice", "prstClr"), ("RGBPercent", "rgb"),
    ("ColumnDimension", "index"), ("DimensionHolder", "reference"), ("AutoFilter", "ref"),
    ("SortState", "ref"), ("SortCondition", "ref"), ("Table", "ref"),
    ("Font", "name"), ("Font", "typeface"),
    ("Font", "panose"), ("SupplementalFont", "script"), ("SupplementalFont", "typeface"),
    ("CharacterProperties", "lang"), ("CharacterProperties", "altLang"),
    ("Selection", "activeCell"), ("Selection", "sqref"), ("Pane", "topLeftCell"),
    ("SheetView", "topLeftCell"), ("InputCells", "r"), ("Scenario", "sqref"),
    ("ScenarioList", "sqref"), ("Hyperlink", "ref"), ("Hyperlink", "id"),
    ("ExternalBook", "id"), ("Drawing", "id"), ("Relationship", "Id"), ("Relationship", "Type"),
    ("Relationship", "TargetMode"), ("GeomGuide", "fmla"), ("GraphicData", "uri"),
    ("SheetProtection", "hashValue"), ("SheetProtection", "saltValue"),
    ("SheetProtection", "algorithmName"), ("SheetProtection", "_password"),
    ("ChartsheetProtection", "hashValue"), ("ChartsheetProtection", "saltValue"),
    ("ChartsheetProtection", "algorithmName"),
    ("DocumentSecurity", "workbookHashValue"), ("DocumentSecurity", "workbookSaltValue"),
    ("DocumentSecurity", "workbookAlgorithmName"), ("DocumentSecurity", "revisionsHashValue"),
    ("DocumentSecurity", "revisionsSaltValue"), ("DocumentSecurity", "revisionsAlgorithmName"),
    ("DocumentSecurity", "_workbook_password"), ("DocumentSecurity", "_revisions_password"),
    ("_HeaderFooterPart", "font"), ("_HeaderFooterPart", "color"),
    ("Worksheet", "sheet_state"), ("Chartsheet", "sheet_state"),
    ("AnchorMarker", "col"), ("AnchorMarker", "row"), ("PrintArea", "title"),
})  # fmt: skip
#: Attributes read elsewhere, rebuilt when the copy is written, or lists of what cells point to.
_ELSEWHERE = frozenset({
    ("Workbook", "shared_strings"), ("Workbook", "loaded_theme"), ("Workbook", "rels"),
    ("Workbook", "vba_archive"), ("Worksheet", "_cells"), ("Worksheet", "_rels"),
    ("Worksheet", "_hyperlinks"), ("Worksheet", "_comments"), ("Worksheet", "HeaderFooter"),
    ("Worksheet", "_images"), ("DocumentProperties", "creator"),
    ("DocumentProperties", "lastModifiedBy"), ("Workbook", "_WorkbookChild__title"),
    ("Worksheet", "_WorkbookChild__title"), ("Chartsheet", "_WorkbookChild__title"),
    ("Workbook", "custom_doc_props"), ("Relationship", "Target"),
})  # fmt: skip
#: The names of the styles every workbook has, and a number format it always has.
_BUILT_IN = re.compile(r"General|Normal|Normalny|(?:Table|Pivot)Style(?:Light|Medium|Dark)\d+")
_LETTER_OR_DIGIT = re.compile(r"[^\W_]")

Writer = Callable[[str], None]


class Places:
    """What the walk found: the texts to mask, and the formulas to write new names into.

    Attributes:
        segments: every text, to be masked with the cells.
        formulas: how to read and write the code of each formula outside the cells.
        identifiers: a name formulas write without quotes, in lowercase -> its masked form.
        sheets: the title of a sheet of a linked workbook, in lowercase -> its masked form.
        columns: the column of a table that only a formula names, in lowercase -> its masked form.
        constants: whether something was masked in what a name stands for.
    """

    def __init__(self, formula: Callable[[str, Writer], Iterator[Segment]]) -> None:
        """Walk with `formula`, which gives the texts in a formula's code."""
        self.segments: list[Segment] = []
        self.formulas: list[tuple[Callable[[], str | None], Writer]] = []
        self.identifiers: dict[str, str] = {}
        self.sheets: dict[str, str] = {}
        self.columns: dict[str, str] = {}
        self.constants = False
        self._formula = formula
        self._seen: dict[int, Any] = {}

    def walk(self, node: Any) -> None:
        """Collect every text of an object of openpyxl's and of all it holds."""
        if node is None or isinstance(node, str | bytes | int | float) or id(node) in self._seen:
            return
        self._seen[id(node)] = node
        owner = type(node).__name__
        if isinstance(node, dict):
            for key, value in dict(node).items():
                self.walk(key)
                self.walk(value)
        if isinstance(node, list | tuple | set | frozenset):
            for item in node:
                self.walk(item)
        if not type(node).__module__.startswith("openpyxl"):
            return
        if owner == "NamedStyle" and node.builtinId is not None:
            return
        for name, value in _attributes(node):
            if (owner, name) in _ELSEWHERE or (owner, name) in _MARKUP:
                continue
            if isinstance(value, str):
                self._text(node, owner, name, value, _setter(node, name), _getter(node, name))
            elif isinstance(value, list) and any(isinstance(item, str) for item in value):
                for index, item in enumerate(value):
                    if isinstance(item, str):
                        write, read = _item_setter(value, index), _item_getter(value, index)
                        self._text(node, owner, name, item, write, read)
                    else:
                        self.walk(item)
            elif isinstance(value, tuple) and any(isinstance(item, str) for item in value):
                raise MaskingUnavailableError(
                    "the workbook holds text in a place that cannot be written, so nothing of it "
                    "is written"
                )
            else:
                self.walk(value)

    def unresolved(self, codes: Iterable[str], known: set[str]) -> None:
        """Collect the names formulas use that nothing in the workbook has: a sheet deleted since.

        Args:
            codes: the code of every formula.
            known: every title, column and name of the workbook, in lowercase.
        """
        for code in codes:
            for kind, found in names_in(code):
                for name in titles_of(found) if kind == "sheet" else [found]:
                    if name.lower() in known or not name:
                        continue
                    known.add(name.lower())
                    if kind == "name":
                        self.segments.append(self._identifier(name))
                        continue
                    into = self.sheets if kind == "sheet" else self.columns

                    def write(text: str, name: str = name, into: dict[str, str] = into) -> None:
                        into[name.lower()] = as_title(text) if into is self.sheets else text

                    self.segments.append(single(name, write))

    def _text(
        self, node: Any, owner: str, name: str, value: str, write: Writer, read: Callable[[], Any]
    ) -> None:
        place = (owner, name)
        if _one_of_a_set(node, name) or not _LETTER_OR_DIGIT.search(value):
            return
        if place in _FORMULAS:
            self.formulas.append((read, write))
            if owner == "DefinedName":
                write = self._constant(write)
            self.segments.extend(self._formula(value, write))
        elif place in _FORMATS:
            self.segments.extend(quoted(value, write))
        elif place in _IDENTIFIERS:
            if not value.startswith("_xlnm."):
                self.segments.append(self._identifier(value))
        elif owner == "ExternalSheetNames":
            self.segments.append(single(value, self._outside(value, write)))
        elif place == ("NumVal", "v"):
            self.segments.append(single(value, lambda _: write("0")))  # a token is no number
        elif not _BUILT_IN.fullmatch(value):
            self.segments.append(single(value, write))

    def _constant(self, write: Writer) -> Writer:
        def noted(text: str) -> None:
            self.constants = True
            write(text)

        return noted

    def _outside(self, title: str, write: Writer) -> Writer:
        def noted(text: str) -> None:
            self.sheets[title.lower()] = as_title(text)
            write(as_title(text))

        return noted

    def _identifier(self, value: str) -> Segment:
        """A name with its underscores read as the spaces it could not have."""

        def write(text: str) -> None:
            plain = re.sub(r"[^\w.]", "_", without_case(text).replace("<", "").replace(">", ""))
            taken = set(self.identifiers.values())
            name, number = plain, 2
            while name in taken:
                name, number = f"{plain}_{number}", number + 1
            self.identifiers.setdefault(value.lower(), name)

        return Segment([Run(value.replace("_", " "), write)])


def without_case(text: str) -> str:
    """Write each token without the case of its name: a colon has a meaning of its own in Excel."""
    return MASKED_TOKEN_RE.sub(lambda match: match[0].split(":", 1)[0].rstrip(">") + ">", text)


def as_title(text: str) -> str:
    """Write masked text as the title of a sheet, which cannot hold every character."""
    return re.sub(r"[\\*?:/\[\]]", "_", without_case(text))


#: What a number format shows as it is written: a text in quotes, a character after a backslash, a
#: digit that is no placeholder and the marks between digits. A colour or a condition stands in
#: brackets, and "_" and "*" take the character after them.
_LITERAL = re.compile(
    r'"(?P<text>[^"]*)"|\\(?P<escaped>.)|(?P<plain>[1-9 ()+/:-])|\[[^\]]*\]|[_*].|.', re.S
)


def quoted(value: str, write: Writer) -> Iterator[Segment]:
    """The texts a number format shows, in quotes or written character by character."""
    #: The format in pieces: the code of each, and what it shows if it is a text.
    codes: list[str] = []
    texts: list[str | None] = []
    for match in _LITERAL.finditer(value):
        shown = None if match.lastgroup is None else match[match.lastgroup]
        if shown is not None and texts and texts[-1] is not None:
            codes[-1] += match[0]
            texts[-1] += shown
        else:
            codes.append(match[0])
            texts.append(shown)
    for index, text in enumerate(texts):
        if text is not None and _LETTER_OR_DIGIT.search(text):

            def put(new: str, index: int = index) -> None:
                codes[index] = '"' + new.replace('"', "") + '"'
                write("".join(codes))

            yield single(text, put)


def _attributes(node: Any) -> Iterator[tuple[str, Any]]:
    """What an object holds, in its dictionary and in its slots."""
    held = dict(getattr(node, "__dict__", {}))
    for kind in type(node).__mro__:
        slots = kind.__dict__.get("__slots__", ())
        for name in (slots,) if isinstance(slots, str) else slots:
            if name not in ("__dict__", "__weakref__") and hasattr(node, name):
                held.setdefault(name, getattr(node, name))
    yield from held.items()


def _one_of_a_set(node: Any, name: str) -> bool:
    """Whether openpyxl allows an attribute nothing but the words of a list."""
    from openpyxl.descriptors import Set
    from openpyxl.descriptors.nested import NestedNoneSet, NestedSet

    kinds = (Set, NestedNoneSet, NestedSet)
    for kind in type(node).__mro__:
        if name in kind.__dict__:
            return isinstance(kind.__dict__[name], kinds)
    return False


def _setter(node: Any, name: str) -> Writer:
    def write(text: str) -> None:
        try:
            setattr(node, name, text)
        except (TypeError, ValueError, AttributeError):
            raise MaskingUnavailableError(
                "a value lies in a place of the workbook that cannot hold a token, so nothing of "
                "it is written"
            ) from None

    return write


def _getter(node: Any, name: str) -> Callable[[], Any]:
    return lambda: getattr(node, name)


def _item_setter(items: list[Any], index: int) -> Writer:
    def write(text: str) -> None:
        items[index] = text

    return write


def _item_getter(items: list[Any], index: int) -> Callable[[], Any]:
    return lambda: items[index]
