"""The results of formulas a workbook keeps, and which of them a masked copy may keep.

Excel writes the last result of a formula beside its code, and a program that reads the file, such
as :func:`~polanon.docs.extract_text`, has nothing else to go by. openpyxl keeps either the code or
the result, so the results are read here from the worksheet itself and put back into the copy.

A result worked out from a masked cell is another matter: ``=LEFT(A1,3)`` holds a piece of the name
that A1 no longer does, and ``=YEAR(B1)`` a birth year, neither of which any rule recognises. Such
a result is left out, and Excel works it out anew when it opens the copy.
"""

from __future__ import annotations

import re
import zipfile
from bisect import bisect_left, insort
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NamedTuple
from xml.parsers import expat
from xml.sax.saxutils import escape

from polanon.docs._cells import column_number
from polanon.docs._segments import MASKED_TOKEN_RE


@dataclass
class Result:
    """What a formula last came to.

    Attributes:
        kind: how the file writes it: ``n`` a number, ``str`` text, ``b`` true or false, ``e``.
        raw: the value as the file writes it.
        masked: the text to write in its place, once something in it was masked.
    """

    kind: str
    raw: str
    masked: str | None = None

    def only_tokens(self) -> bool:
        """Whether nothing of the result but tokens is left."""
        rest = MASKED_TOKEN_RE.sub("", self.masked or self.raw)
        return self.masked is not None and not any(char.isalnum() for char in rest)


def results_of(path: Path, part: str) -> dict[str, Result]:
    """Read the results of the formulas of one worksheet: the cell's name -> its result."""
    found: dict[str, Result] = {}
    cell: dict[str, str] = {}
    text: list[str] = []
    state = {"formula": False, "value": False}

    def start(tag: str, attributes: dict[str, str]) -> None:
        name = tag.rsplit(":", 1)[-1]
        if name == "c":
            cell.clear()
            cell.update(attributes)
            text.clear()
            state["formula"] = False
        elif name == "f":
            state["formula"] = True
        state["value"] = name == "v"

    def end(tag: str) -> None:
        state["value"] = False
        if tag.rsplit(":", 1)[-1] == "c" and state["formula"] and text and "r" in cell:
            found[cell["r"]] = Result(cell.get("t", "n"), "".join(text))

    def characters(data: str) -> None:
        if state["value"]:
            text.append(data)

    parser = expat.ParserCreate()
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = characters
    with zipfile.ZipFile(path) as archive, archive.open(part) as sheet:
        parser.ParseFile(sheet)
    return found


class Area(NamedTuple):
    """The cells a formula reads: a sheet's title in lowercase, and the corners."""

    sheet: str
    left: int
    top: int
    right: int
    bottom: int


_LAST_ROW, _LAST_COLUMN = 1_048_576, 16_384
_TEXT_IN_FORMULA = re.compile(r'"(?:[^"]|"")*"')
_REFERENCE = re.compile(
    r"(?<![\w.\]])(?:(?:'(?P<quoted>(?:[^']|'')+)'|(?P<plain>[^\W\d][\w.]*))!)?"
    r"(?:\$?(?P<left>[A-Za-z]{1,3})\$?(?P<top>\d{1,7})"
    r"(?::\$?(?P<right>[A-Za-z]{1,3})\$?(?P<bottom>\d{1,7}))?"
    r"|\$?(?P<first>[A-Za-z]{1,3}):\$?(?P<last>[A-Za-z]{1,3})"
    r"|\$?(?P<from>\d{1,7}):\$?(?P<to>\d{1,7}))(?![\w(!.\[])"
)
_FUNCTION = re.compile(r"[^\W\d][\w.]*\(")
#: Functions that read a cell their formula does not name.
_READS_ELSEWHERE = re.compile(r"(?i)\b(?:INDIRECT|OFFSET|CELL|GETPIVOTDATA|EVALUATE|CALL)\(")
_CONSTANT = re.compile(r"(?i)\b(?:TRUE|FALSE)\b|\d+(?:\.\d*)?(?:E[+-]?\d+)?")
_NOT_AN_OPERATOR = re.compile(r"[^\s,;:+\-*/^&=<>%(){}.@|\\]")


def areas_read(formula: str, sheet: str) -> list[Area] | None:
    """Return what a formula reads, or None where its code does not tell.

    A name, a column of a table, another workbook and ``INDIRECT`` do not tell.
    """
    code = _TEXT_IN_FORMULA.sub(" ", formula.removeprefix("="))
    if _READS_ELSEWHERE.search(code):
        return None
    areas = []
    for match in _REFERENCE.finditer(code):
        title = (match["quoted"] or "").replace("''", "'") or match["plain"] or sheet
        if match["left"]:
            columns = [column_number(match["left"]), column_number(match["right"] or match["left"])]
            rows = [int(match["top"]), int(match["bottom"] or match["top"])]
        elif match["first"]:
            columns = [column_number(match["first"]), column_number(match["last"])]
            rows = [1, _LAST_ROW]
        else:
            columns = [1, _LAST_COLUMN]
            rows = [int(match["from"]), int(match["to"])]
        areas.append(Area(title.lower(), min(columns), min(rows), max(columns), max(rows)))
    rest = _CONSTANT.sub(" ", _FUNCTION.sub("(", _REFERENCE.sub(" ", code)))
    return None if _NOT_AN_OPERATOR.search(rest) else areas


#: Passes over the formulas after which the ones still undecided count as reading a masked cell.
_PASSES = 50


def reading_masked_cells(
    formulas: Mapping[tuple[str, int, int], str],
    masked: Iterable[tuple[str, int, int]],
    sheets: Iterable[str],
) -> set[tuple[str, int, int]]:
    """Return the formulas that read a masked cell, themselves or through another formula.

    Args:
        formulas: (sheet, row, column) -> the code of the formula there.
        masked: the cells something was masked in.
        sheets: the titles of the sheets; a formula that names another one is taken for one that
            reads a masked cell.
    """
    rows_of: dict[str, dict[int, list[int]]] = {title.lower(): {} for title in sheets}

    def add(sheet: str, row: int, column: int) -> None:
        insort(rows_of[sheet.lower()].setdefault(column, []), row)

    def reads_one(area: Area) -> bool:
        columns = rows_of.get(area.sheet)
        if columns is None:
            return True
        for column, rows in columns.items():
            if area.left <= column <= area.right:
                at = bisect_left(rows, area.top)
                if at < len(rows) and rows[at] <= area.bottom:
                    return True
        return False

    found = {place for place in masked if place in formulas}
    any_masked = False
    for place in masked:
        add(*place)
        any_masked = True
    if not any_masked:
        return set()
    pending = {
        place: areas_read(code, place[0]) for place, code in formulas.items() if place not in found
    }
    for _ in range(_PASSES):
        settled = []
        for place, areas in pending.items():
            if areas is None or any(reads_one(area) for area in areas):
                add(*place)
                settled.append(place)
        found.update(settled)
        for place in settled:
            del pending[place]
        if not settled:
            return found
    return found | set(pending)


#: A formula's cell as openpyxl writes it, without a result.
_WRITTEN = re.compile(
    rb'<c r="([A-Z]+[0-9]+)"((?: s="[0-9]+")?)>'
    rb"(<f(?: [^<>]*)?(?:/>|>[^<]*</f>))<v ?(?:/>|></v>)</c>"
)


def with_results(sheet: bytes, results: Mapping[str, Result]) -> bytes:
    """Put results beside the formulas of a worksheet openpyxl wrote."""

    def put(match: re.Match[bytes]) -> bytes:
        result = results.get(match[1].decode("ascii"))
        if result is None:
            return match[0]
        kind = "str" if result.masked is not None else result.kind
        value = escape(result.raw if result.masked is None else result.masked)
        written = b"" if kind == "n" else f' t="{kind}"'.encode()
        return b'<c r="%b"%b%b>%b<v>%b</v></c>' % (
            match[1], match[2], written, match[3], value.encode("utf-8"),
        )  # fmt: skip

    return _WRITTEN.sub(put, sheet)


def number(raw: str) -> Any:
    """Return a number as the file writes it, or None for one that is none."""
    try:
        return int(raw) if raw.lstrip("-").isdigit() else float(raw)
    except ValueError:
        return None


# --- texts a formula puts together ---


class Literal(NamedTuple):
    """A text or a number in a formula's code: where it stands, and what it says.

    `computed` is for a call whose arguments are all in the code, ``SUBSTITUTE("5-0","-","")``: it
    stands for the whole call and says what the call gives.
    """

    start: int
    end: int
    text: str
    computed: bool = False


_JOINERS = frozenset({"concatenate", "concat", "_xlfn.concat"})
_JOINERS_WITH_A_DELIMITER = frozenset({"textjoin", "_xlfn.textjoin"})
_CODE = re.compile(
    r"""(?P<sheet>'(?:[^']|'')+'(?=!))|"(?P<text>(?:[^"]|"")*)"|(?P<open>(?:[^\W\d][\w.]*)?\()"""
    r"""|(?P<number>(?<![\w.$!:\]])\d{1,30}(?!\s*[-+*/^%.\w(!:\[]))|(?P<close>\))|(?P<sign>[&,])"""
    r"""|(?P<space>\s+)|(?P<other>[\w.$!:\[\]]+|.)""",
    re.DOTALL,
)


#: The longest text worked out from a formula: a few nested calls can ask for gigabytes.
_LONGEST_COMPUTED = 10_000
#: As deep as Excel lets calls stand in each other.
_DEEPEST_CALL = 64


def _whole_number(text: str) -> int:
    """The number an argument is, or 0 for none and for one longer than any that means something."""
    return int(text) if text.isdecimal() and len(text) < 10 else 0


def _character(arguments: list[str]) -> str | None:
    """``CHAR(32)`` or ``UNICHAR(32)``; past ASCII, CHAR reads the code page Windows has here."""
    code = _whole_number(arguments[0]) if len(arguments) == 1 else 0
    if not 0 < code < 0xD800:
        return None
    return bytes([code]).decode("cp1250", "replace") if 127 < code < 256 else chr(code)


def _substituted(arguments: list[str]) -> str | None:
    """``SUBSTITUTE(text, old, new)``; with a fourth argument only that one is put in."""
    if len(arguments) not in (3, 4):
        return None
    text, old, new = arguments[:3]
    if len(text) * max(1, len(new)) > _LONGEST_COMPUTED:
        return None
    if not old:
        return text
    if len(arguments) == 3:
        return text.replace(old, new)
    which = _whole_number(arguments[3])
    if not which:
        return None
    parts = text.split(old)
    if which >= len(parts):
        return text
    return old.join(parts[:which]) + new + old.join(parts[which:])


def _of_one(change: Callable[[str], str]) -> Callable[[list[str]], str | None]:
    return lambda arguments: change(arguments[0]) if len(arguments) == 1 else None


#: The functions whose result is worked out where all their arguments are in the code.
_COMPUTED: dict[str, Callable[[list[str]], str | None]] = {
    "char": _character,
    "unichar": _character,
    "_xlfn.unichar": _character,
    "substitute": _substituted,
    "t": _of_one(str),
    "trim": _of_one(lambda text: " ".join(filter(None, text.split(" ")))),
    "upper": _of_one(str.upper),
    "lower": _of_one(str.lower),
    "proper": _of_one(str.title),
}


@dataclass
class _Call:
    """An open bracket of a formula: the function before it, and its arguments as far as known."""

    name: str
    start: int
    #: None once something in it is not in the code, such as a cell.
    arguments: list[str] | None = field(default_factory=lambda: [""])
    #: Whether a text or a "&" has to come next.
    wants_text: bool = True

    def says(self, text: str) -> None:
        if self.arguments is None or not self.wants_text:
            self.arguments = None
            return
        self.arguments[-1] += text
        self.wants_text = False
        if len(self.arguments[-1]) > _LONGEST_COMPUTED:
            self.arguments = None

    def result(self) -> str | None:
        if self.arguments is None or self.wants_text:
            return None
        if self.name in _JOINERS:
            return "".join(self.arguments)
        if not self.name:  # a bracket around a text
            return self.arguments[0] if len(self.arguments) == 1 else None
        compute = _COMPUTED.get(self.name)
        return None if compute is None else compute(self.arguments)


def computed_calls(code: str) -> dict[int, Literal]:
    """The calls of a formula whose result its code tells, by where each starts: the outermost."""
    found: list[Literal] = []
    calls: list[_Call] = []
    for match in _CODE.finditer(code):
        kind, said = str(match.lastgroup), match[0]
        if kind == "open":
            calls.append(_Call(said[:-1].lower(), match.start()))
            if len(calls) > _DEEPEST_CALL:
                calls[-1].arguments = None
        elif kind == "close" and calls:
            call = calls.pop()
            result = call.result()
            if result is not None and call.name in _COMPUTED:
                while found and found[-1].start > call.start:
                    found.pop()  # a call inside this one
                found.append(Literal(call.start, match.end(), result, computed=True))
            if calls and result is None:
                calls[-1].arguments = None
            elif calls and result is not None:
                calls[-1].says(result)
        elif not calls or kind == "space":
            continue
        elif kind in ("text", "number"):
            calls[-1].says(match["text"].replace('""', '"') if kind == "text" else said)
        elif kind == "sign" and calls[-1].arguments is not None and not calls[-1].wants_text:
            calls[-1].wants_text = True
            if said == ",":
                calls[-1].arguments.append("")
        else:
            calls[-1].arguments = None
    return {call.start: call for call in found}


def joined_texts(code: str) -> list[list[Literal]]:
    """The texts and numbers a formula puts together, "508"&"101"&"12354", each run of them.

    ``CONCATENATE``, ``CONCAT`` and ``TEXTJOIN`` put theirs together as ``&`` does. What
    ``TEXTJOIN`` writes between two of them is a literal of no length, which stands nowhere. A cell
    or a function between two literals ends the run, as its value is not in the code, unless
    :func:`computed_calls` works it out; such a call is a run on its own, too.
    """
    computed = computed_calls(code)
    after = 0  # where the call just read as one text ends
    runs: list[list[Literal]] = []
    run: list[Literal] = []
    # Each open bracket: its function, how many arguments ended, and what TEXTJOIN writes between.
    brackets: list[tuple[str, int, str | None]] = []
    linked = False  # whether what comes next is joined to the run
    previous = ""  # what stands before, spaces aside

    def close() -> None:
        nonlocal linked
        if len(run) > 1 or (run and run[0].computed):
            runs.append(run.copy())
        run.clear()
        linked = False

    for match in _CODE.finditer(code):
        kind, said = str(match.lastgroup), match[0]
        if kind == "space" or match.start() < after:
            continue
        name, ended, between = brackets[-1] if brackets else ("", 0, None)
        call = computed.get(match.start())
        if call is not None:
            if not linked:
                close()
            run.append(call)
            linked, after, previous = False, call.end, '"'
            continue
        if kind == "text" or (kind == "number" and previous in ("", "=", "&", ",", "(")):
            if not linked:
                close()
            text = match["text"].replace('""', '"') if kind == "text" else said
            run.append(Literal(match.start(), match.end(), text))
            linked = False
        elif said == "&":
            linked = bool(run)
        elif said == ",":
            if name in _JOINERS:
                linked = bool(run)
            elif name in _JOINERS_WITH_A_DELIMITER and ended >= 2 and between is not None:
                linked = bool(run)
                if run and between:
                    run.append(Literal(match.start(), match.start(), between))
            else:
                if name in _JOINERS_WITH_A_DELIMITER and ended == 0 and len(run) == 1:
                    between = run[0].text
                close()
            if brackets:
                brackets[-1] = (name, ended + 1, between)
        elif kind == "open":
            brackets.append((said[:-1].lower(), 0, None))
            if said != "(" and brackets[-1][0] not in _JOINERS:
                close()
        elif kind == "close":
            if brackets:
                brackets.pop()
            if name and name not in _JOINERS | _JOINERS_WITH_A_DELIMITER:
                close()
        else:
            close()
        previous = said[-1] if kind != "text" else '"'
    close()
    return runs


# --- names in a formula's code ---


#: What a formula's code is made of, as far as names go: a text, the title of a sheet in quotes, the
#: column of a table, and a name, which is a sheet's when a "!" follows and a function's before "(".
_NAMES = re.compile(
    r"""(?P<text>"(?:[^"]|"")*")"""
    r"""|'(?P<sheet>(?:[^']|'')+)'(?=!)"""
    r"""|(?P<outside>\[\d+\][^\W\d][\w.]*(?::[^\W\d][\w.]*)?)(?=!)"""
    r"""|(?P<open>\[?)\[(?P<column>(?:[^\[\]']|'.)+)\](?P<close>\]?)"""
    r"""|(?P<name>[^\W\d][\w.]*)(?P<after>:[^\W\d][\w.]*(?=!))?(?P<sign>[!(]?)"""
)


#: A name that is a cell, a column or a constant.
_NO_NAME = re.compile(r"(?i)\$?[a-z]{1,3}\$?\d*|true|false|_xlnm\..*|_xlfn\..*|_xlpm\..*")


def names_in(code: str) -> Iterator[tuple[str, str]]:
    """The names a formula's code uses, each with what it names: a sheet, a column or a name."""
    for match in _NAMES.finditer(code):
        if match["sheet"] is not None:
            yield "sheet", match["sheet"].replace("''", "'")
        elif match["outside"] is not None:
            yield "sheet", match["outside"]
        elif match["column"] is not None:
            column = re.sub(r"'(.)", r"\1", match["column"])
            if not column.startswith(("#", "@")) and not column.isdigit():
                yield "column", column
        elif match["name"] is not None and match["sign"] != "(":
            if match["sign"] == "!" or match["after"]:
                yield "sheet", match["name"] + (match["after"] or "")
            elif not _NO_NAME.fullmatch(match["name"]):
                yield "name", match["name"]


def titles_of(reference: str) -> list[str]:
    """The titles in a reference such as ``[1]first:last``, without the workbook they are in."""
    return re.sub(r"^\[\d+\]", "", reference).split(":")


@dataclass
class Renamed:
    """What became of the names formulas use: each old one in lowercase -> its new one."""

    sheets: dict[str, str]
    columns: dict[str, str]
    names: dict[str, str]

    def any(self) -> bool:
        """Whether anything was renamed."""
        return bool(self.sheets or self.columns or self.names)

    def in_code(self, code: str) -> str:
        """Write a formula's code with the new names."""
        return _NAMES.sub(self._replace, code)

    def _replace(self, match: re.Match[str]) -> str:
        if match["sheet"] is not None:
            return self._sheets(match["sheet"].replace("''", "'")) or match[0]
        if match["outside"] is not None:
            return self._sheets(match["outside"]) or match[0]
        if match["column"] is not None:
            new = self.columns.get(re.sub(r"'(.)", r"\1", match["column"]).lower())
            if new is None:
                return match[0]
            new = re.sub(r"(['\[\]#@])", r"'\1", new)
            # Alone, a name with a "<" in it stands in brackets of its own: T[[<OSOBA_1>]].
            alone = not match["open"] and match.string[match.start() - 1 : match.start()] not in (
                ",", ":", "@", "[",
            )  # fmt: skip
            return f"[[{new}]]" if alone else f"{match['open']}[{new}]{match['close']}"
        name = match["name"]
        if name is None or match["sign"] == "(":
            return match[0]
        if match["sign"] == "!" or match["after"]:
            title = self._sheets(name + (match["after"] or ""))
            return match[0] if title is None else title + match["sign"]
        return self.names.get(name.lower(), name)

    def _sheets(self, titles: str) -> str | None:
        """The titles of a sheet or of two, "first:last", in quotes, or None when none is new."""
        parts = titles_of(titles)
        prefix = titles[: len(titles) - len(":".join(parts))]
        new = [self.sheets.get(part.lower(), part) for part in parts]
        if new == parts:
            return None
        return "'" + (prefix + ":".join(new)).replace("'", "''") + "'"
