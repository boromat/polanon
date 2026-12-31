"""Values written next to the name of their field: a table, a CSV file, JSON, code, a query string.

The rules read a label right before a value, as a sentence or a form has it. In data the name of
the field stands elsewhere: in quotes before a colon, before "=", in the cell to the left or at the
top of the column. This module only finds which text names which value; what a name says about its
value is for :mod:`polanon.guards._fields` and the secrets guard to tell.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from itertools import pairwise
from typing import NamedTuple

from polanon.guards._first_look import read_once


class Named(NamedTuple):
    """A value and the name of its field, with where the value stands in the text."""

    name: str
    start: int
    end: int


#: The longest text read as the name of a field, and the longest line read as a row.
_LONGEST_NAME = 60
_LONGEST_ROW = 5_000
_QUOTES = "\"'"

#: A key in quotes and its value, as JSON, a Python dictionary or a PHP array writes them. Without
#: quotes a value is a number, so ``null`` and a variable's name are none. A bracket alone is no
#: value: in a JSON text that another holds, ``"body": "{"krs": 123456}"``, the next key opens after
#: it.
_QUOTED_KEY = re.compile(
    r"[\"'`](?P<key>[@$#]?[^\W\d][\w .:/-]{0,59})[\"'`]\s{0,20}(?::|=>?)\s{0,20}"
    r"(?:\"(?![\[{ ]{1,9}\")(?P<dq>[^\"\n]{1,200})\"|'(?P<sq>[^'\n]{1,200})'"
    r"|\[(?P<items>[^\[\]{}]{1,1000})\]|(?P<bare>\d(?:[ -]?\d){3,33})(?![\w.]))"
)
_ITEM = re.compile(
    r"\"(?P<dq>[^\"\n]{1,200})\"|'(?P<sq>[^'\n]{1,200})'|(?<![\w.-])(?P<number>\d{4,34})(?![\w.-])"
)
#: A name before "=", as code, a query string, a log or an XML attribute writes it, ``city=Radom``,
#: or before a colon when the value is in quotes, ``city: "Radom"``. A value without quotes runs to
#: the next separator or the next name; one that a bracket follows is a call, ``Column(String)``. A
#: number ends before the next condition of a query, ``WHERE krs = 123456 AND id = 7``, and may be
#: compared in other ways, ``if customer_id == 88120034:``, ``customer_id <> 88120034``.
_ASSIGNED = re.compile(
    r"(?<![\w\"'`.-])(?P<key>[^\W\d][\w.-]{1,59})[ \t]{0,20}"
    r"(?:=[ \t]{0,20}(?:\"(?P<dq>[^\"\n]{1,200})\"|'(?P<sq>[^'\n]{1,200})'"
    r"|(?P<number>\d{4,34})(?=[ \t]{1,9}(?i:AND|OR|ORDER|GROUP|LIMIT)\b)"
    r"|(?P<bare>[^\s\"'=,;&|<>(){}\[\]][^\"'=,;&|<>(){}\[\]\n\t]{0,80}?)"
    r"(?=[ \t]*(?:[,;&|<>)}\]\n\t\r]|$)|[ \t]+[^\W\d][\w.-]*=))"
    r"|(?:={2,3}|!==?|<>)[ \t]{0,20}(?P<compared>\d{4,34})(?![\w-]|[.,/]\d)"
    r"|:[ \t]{0,20}(?:\"(?P<cdq>[^\"\n]{1,200})\"|'(?P<csq>[^'\n]{1,200})'))"
)
#: A key whose value is an object or a list, ``"customer": {``, ``customer: {``, ``'klient' => [``.
_IS = r"\s{0,20}(?::|=>?)\s{0,20}"
_OPENED = re.compile(
    r"(?<![\w.-])(?P<quote>\\?[\"'`]|)(?P<key>[^\W\d][\w.-]{0,59}+)(?P=quote)" + _IS + r"(?=[\[{])"
)
#: What follows the quote that ends a text of an object. The guards read a text with its escapes
#: undone, so any other quote is a part of it, ``"monitor 15" LCD"``; a guard called by itself
#: gets them as they are, ``\"id\"``.
_NO_END = r"(?!\s{0,20}(?:[,:=}\]\n]|\Z))"
#: What an object is made of: such a key, its own ``"id"`` or ``"name"`` with a value, a text,
#: whose brackets are none, and a bracket. A text without an end goes on to the end of its line.
_OF_AN_OBJECT = re.compile(
    _OPENED.pattern
    + r"|(?<![\w.-])(?P<mark>\\?[\"'`]|)(?P<own>(?i:_?id|name))(?P=mark)"
    + _IS
    + r"(?:\\?\""
    r"(?P<dq>[^\"\\\n]{1,200})\\?\"|'(?P<sq>[^'\n]{1,200})'|(?P<number>\d{4,34})(?![\w.-]))"
    rf"|\"(?:[^\"\n]|\"{_NO_END})*+\"?|(?<!\w)'(?:[^'\n]|'{_NO_END})*+'?"
    r"|(?P<bracket>[\[\]{}])"
)
#: Spaces between the parts of a query, with the comments among them.
_GAP = r"(?:\s|--[^\n]{0,200}\n|/\*[^*]{0,200}\*/){0,200}+"
#: The columns of an INSERT, up to its first row: ``INSERT INTO k (imie, nazwisko) VALUES``. MySQL
#: also takes ``VALUE``, and it and SQL Server an ``INSERT k (...)`` without "INTO".
_INSERT = re.compile(
    r"(?i)\b(?:INTO|INSERT(?!\s{1,20}INTO\b))\s{1,20}[^();]{1,200}\((?P<columns>[^()]{1,4000})\)"
    rf"{_GAP}(?:OVERRIDING\s{{1,9}}\w{{1,9}}\s{{1,9}}VALUE\s{{1,20}})?VALUES?{_GAP}(?=\()"
)
#: The columns of an INSERT whose rows a SELECT gives: ``INSERT INTO k (nazwisko) SELECT 'Żółw'``.
_SELECTED = r"SELECT\s{1,20}(?:(?:DISTINCT|ALL)\s{1,20})?"
_INSERT_SELECT = re.compile(
    r"(?i)\b(?:INTO|INSERT(?!\s{1,20}INTO\b))\s{1,20}[^();]{1,200}\((?P<columns>[^()]{1,4000})\)"
    rf"{_GAP}(?:\({_GAP})?(?={_SELECTED})"
)
_NEXT_SELECT = re.compile(rf"(?i){_GAP}{_SELECTED}")
_UNION = re.compile(rf"(?i){_GAP}UNION(?:\s{{1,20}}ALL)?(?={_GAP}{_SELECTED})")
#: A type and a name a SELECT gives a value: ``'Żółw'::text AS nazwisko``.
_AS = re.compile(r"(?i)(?:::\w{1,30})?(?:\s{1,9}AS\s{1,9}[\"`\[]?\w{1,60}[\"`\]]?)?")
_TABLE = (
    r"(?P<table>[^\W\d\[`\"][\w.$]{0,120}|(?:[\[`\"][^\[\]`\"\n]{1,60}[\]`\"]\.?|\w{1,60}\.){1,3})"
)
#: An INSERT that names no columns, up to its first row, and the table it fills. The CREATE of that
#: table, when the text has it, as a dump of a database does, gives the columns in their order.
_INSERT_ALL = re.compile(
    rf"(?i)\b(?:INTO|INSERT(?!\s{{1,20}}INTO\b))\s{{1,20}}{_TABLE}{_GAP}VALUES?{_GAP}(?=\()"
)
_CREATE = re.compile(
    r"(?i)\bCREATE\s{1,9}(?:\w{1,20}\s{1,9}){0,2}TABLE\s{1,9}(?:IF\s{1,9}NOT\s{1,9}EXISTS\s{1,9})?"
    rf"{_TABLE}\s{{0,20}}\("
)
#: One column of a CREATE with its type and all else said about it, or a rule about the table.
_COLUMN = re.compile(
    rf"{_GAP}(?P<name>\"[^\"\n]{{1,60}}\"|`[^`\n]{{1,60}}`|\[[^\]\n]{{1,60}}\]|\w{{1,60}})"
    r"(?P<rest>(?:[^,()'\"`/-]|/(?!\*)|/\*(?:[^*]|\*(?!/))*+\*/|-(?!-)|--[^\n]*+"
    r"|'(?:[^']|'')*+'|\"[^\"\n]*+\"|`[^`\n]*+`"
    r"|\((?:[^()']|'[^']*+'|\([^()]*+\))*+\))*+)(?P<end>[,)])"
)
_NO_COLUMN = re.compile(
    r"(?i)(?:CONSTRAINT\s|(?:PRIMARY|FOREIGN)\s{1,9}KEY\b|CHECK\s{0,9}\(|EXCLUDE\s|LIKE\s"
    r"|(?:(?:UNIQUE|FULLTEXT|SPATIAL)\s{0,9})?(?:(?:KEY|INDEX)\b)?"
    r"(?:\s{0,9}(?!(?:\w*char|\w*text|\w*int|binary|varbinary|numeric|decimal)\b)[\w`\"]{1,60})?"
    r"\s{0,9}\()"
)
#: A column compared in a query, where ``=`` alone does not name it: ``nazwisko LIKE 'Żó%'``.
_COMPARED = re.compile(
    r"(?<![\w.])(?P<key>[^\W\d][\w.]{1,59})[\"`\]]?\)?\s{0,9}"
    r"(?:(?:<>|!=|=)\s{0,9}(?:(?i:upper|lower|trim)\s{0,9}\(|(?=N?'))|(?i:(?<=[\s)])(?:NOT\s{1,9})?(?:I?LIKE\s{0,9}|(?P<many>IN\s{0,9}\())))"
    r"(?=\s{0,9}[NE]?')"
)
#: A column compared with each value of a list of PostgreSQL: ``= ANY(ARRAY['Żółw', 'Lis'])``, or
#: ``= ANY('{Żółw,Lis}')``.
_ANY_OF = re.compile(
    r"(?<![\w.])(?P<key>[^\W\d][\w.]{1,59})[\"`\]]?\s{0,9}(?:<>|!=|=)\s{0,9}(?i:ANY|SOME|ALL)"
    r"\s{0,9}\(\s{0,9}(?:(?P<array>(?i:ARRAY)\s{0,9}\[)|'\{(?P<items>[^{}'\n]{1,1000})\}')"
)
_ANY_OF_ITEM = re.compile(r"\"(?P<dq>[^\"]+)\"|(?P<bare>[^\s,\"](?:[^,\"]*[^\s,\"])?)")
#: The value first, and then the column it is compared with: ``WHERE 'Żółw' = k.nazwisko``.
_COMPARED_BACKWARDS = re.compile(
    r"'(?P<sq>(?:[^'\n]|''){1,200}+)'(?:::\w{1,30})?\s{0,9}(?:<>|!=|={1,3})\s{0,9}"
    r"(?:[\"`\[]?\w{1,60}[\"`\]]?\.){0,3}[\"`\[]?(?P<key>[^\W\d]\w{1,59}+)(?!\s{0,9}\()"
)
_VALUE_FIRST = re.compile(r"'(?:::\w{1,30})?\s{0,9}(?:<>|!=|=)")
#: The columns of a table in a dump of PostgreSQL. Its rows follow, one in a line with tabs between
#: the values, up to a line of ``\.``.
_COPY = re.compile(
    r"(?im)^[ \t]{0,9}\\?COPY\s{1,9}[^();\n]{1,200}\((?P<columns>[^()\n]{1,4000})\)"
    r"\s{1,9}FROM\s{1,9}STDIN\b(?P<options>[^\n]{0,200})\n"
)
#: What is between the values of a COPY that names it, and that its rows are CSV, with commas.
_DELIMITER = re.compile(r"(?i)\bDELIMITERS?\s{1,9}(?:AS\s{1,9})?[eE]?'(?P<sign>[^'\n\\])'")
_AS_CSV = re.compile(r"(?i)\bCSV\b")
#: A value a query gives a name of its own: ``SELECT 'Żółw' AS nazwisko``, ``123456 AS krs``. It may
#: stand in brackets or in a CAST; what another function makes of its argument is not read.
_ALIASED = re.compile(
    r"(?P<opened>(?<!\w)(?:(?i:CAST)\s{0,9})?\(\s{0,9}[NnEe]?)?"
    r"(?:'(?P<sq>(?:[^'\n]|''){1,200}+)'|(?<![\w.'-])(?P<number>\d(?:[ -]?\d){3,33}))"
    r"(?(opened)(?:\s{1,9}(?i:AS)\s{1,9}\w{1,30}(?:\([\d, ]{1,9}\))?)?\s{0,9}\))"
    r"(?:::\w{1,30})?\s{1,9}(?i:AS)\s{1,9}[\"'`\[]?(?P<key>[^\W\d]\w{1,59})"
)
_SELECT = re.compile(r"(?i)\bSELECT\s")
#: What stands in every such comparison. Looking for the column first reads every word of a text.
_COMPARES = re.compile(r"(?i)(?:[=>]|like|in\s{0,9}\(|(?:upper|lower|trim)\s{0,9}\()\s{0,9}[ne]?'")
#: One value of SQL and what ends it. Without quotes only a number is a value; a call is read over.
_SQL_VALUE = re.compile(
    rf"{_GAP}"
    r"(?:[NnEe]?'(?P<sq>(?:[^'\\]|''|\\.)*+)'"
    r"|\"(?P<dq>[^\"\n]*+)\"|(?P<number>\d(?:[ -]?\d){3,33})"
    r"(?=\s{0,9}(?:[,);]|(?i:FROM|UNION|AS)\b|\Z))"
    r"|(?:[^,()'\"]|\((?:[^()']|'[^']*+')*+\))*+)"
)
_NEXT_VALUE = re.compile(rf"{_GAP}" r"(?:::\w{1,30}\s{0,9})?,")
_END_OF_ROW = re.compile(rf"{_GAP}" r"(?:::\w{1,30}\s{0,9})?\)")
_NEXT_ROW = re.compile(rf"{_GAP},{_GAP}(?=\()")
#: The line under the headings of a Markdown table.
_RULE = re.compile(r"[ \t|:]*--[ \t|:-]*")
_CELL = {
    separator: re.compile(
        rf"[ \t]*\"(?:[^\"\n]|\"\")*\"[ \t]*(?=[{separator}]|$)|[^{separator}\n]*"
        if separator != "\t"
        else r"[^\t\n]*"
    )
    for separator in ("\t", "|", ";", ",")
}


def keyed(text: str) -> Iterator[Named]:
    """Yield every value written after a key: ``"city": "Radom"``, ``city=Radom``."""
    for match in _QUOTED_KEY.finditer(text):
        if match["items"] is None:
            yield _named(match, match["key"], ("dq", "sq", "bare"))
            continue
        for item in _ITEM.finditer(text, *match.span("items")):
            yield _named(item, match["key"], ("dq", "sq", "number"))
    if "=" in text or ":" in text or "<>" in text:
        for match in _ASSIGNED.finditer(text):
            groups = ("dq", "sq", "number", "bare", "compared", "cdq", "csq")
            yield _named(match, match["key"], groups)


def in_objects(text: str, is_an_owner: Callable[[str], bool]) -> Iterator[Named]:
    """Yield the ``id`` and the ``name`` of each object, or list of them, under the key of an owner.

    ``{"customer": {"id": 88120034}}`` numbers the customer. The ``id`` of an object inside that
    one, of its address or its orders, numbers something else, and so its ``name`` names.

    Args:
        text: the text to read.
        is_an_owner: whether a key names somebody whose an ``id`` and a ``name`` are.
    """
    read_to = 0
    for opened in _OPENED.finditer(text):
        if opened.start() < read_to or not is_an_owner(opened["key"]):
            continue
        # Each open bracket, and whether what it holds is the owner's. A list hands it on.
        brackets: list[tuple[str, bool]] = []
        owned = True
        for part in _OF_AN_OBJECT.finditer(text, opened.end()):
            read_to = part.end()
            if part["key"]:
                owned = is_an_owner(part["key"])
            elif part["bracket"] is None:
                group = next((name for name in ("dq", "sq", "number") if part[name]), None)
                if group is not None and brackets[-1][1]:
                    yield Named(part["own"], *part.span(group))
            elif part["bracket"] in "[{":
                brackets.append((part["bracket"], owned))
                owned = part["bracket"] == "[" and owned
            else:
                brackets.pop()
                if not brackets:
                    break
                owned = brackets[-1] == ("[", True)


@read_once
def in_sql(text: str) -> Iterator[Named]:
    """Yield every value of a query with its column: ``INSERT INTO k (krs) VALUES (123456)``."""
    for match in _INSERT.finditer(text) if _may_insert(text) else ():
        columns = match["columns"].split(",")
        for values in _sql_rows(text, match.end()):
            yield from _under(columns, values)
    for known, rows in _inserted_whole(text):
        for values in rows:
            if known is not None and len(known) == len(values):
                yield from _under(known, values)
    yield from _copied(text)
    if _SELECT.search(text) is not None:
        for match in _ALIASED.finditer(text):
            yield _named(match, match["key"], ("sq", "number"))
    if "'" not in text:
        return
    yield from _selected(text)
    yield from _any_of(text)
    if _VALUE_FIRST.search(text) is not None:
        for match in _COMPARED_BACKWARDS.finditer(text):
            yield _named(match, match["key"], ("sq",))
    if _COMPARES.search(text) is None:
        return
    for match in _COMPARED.finditer(text):
        if match["many"]:
            values = _sql_values(text, match.end())[1]
        else:
            one = _SQL_VALUE.match(text, match.end())
            values = [] if one is None or one["sq"] is None else [one.span("sq")]
        for start, end in filter(None, values):
            while start < end and text[start] == "%":
                start += 1
            while start < end and text[end - 1] == "%":
                end -= 1
            yield Named(match["key"], start, end)


def _selected(text: str) -> Iterator[Named]:
    """Yield the values of ``INSERT INTO k (id, nazwisko) SELECT 7, 'Żółw'`` with their columns."""
    if _SELECT.search(text) is None:
        return
    for match in _INSERT_SELECT.finditer(text):
        columns = match["columns"].split(",")
        select = _NEXT_SELECT.match(text, match.end())
        while select is not None:
            position, values = _selected_values(text, select.end())
            yield from _under(columns, values)
            union = _UNION.match(text, position)
            select = None if union is None else _NEXT_SELECT.match(text, union.end())


def _selected_values(text: str, position: int) -> tuple[int, list[tuple[int, int] | None]]:
    """Read the values of a SELECT: where they end, and each value."""
    values: list[tuple[int, int] | None] = []
    while (match := _SQL_VALUE.match(text, position)) is not None:
        group = next((name for name in ("sq", "number") if match[name]), None)
        values.append(None if group is None else match.span(group))
        named = _AS.match(text, match.end())
        position = match.end() if named is None else named.end()
        after = _NEXT_VALUE.match(text, position)
        if after is None:
            break
        position = after.end()
    return position, values


def _any_of(text: str) -> Iterator[Named]:
    """Yield each value of ``nazwisko = ANY(ARRAY['Żółw'])`` with its column."""
    for match in _ANY_OF.finditer(text):
        if match["array"]:
            for value in filter(None, _sql_values(text, match.end())[1]):
                yield Named(match["key"], *value)
            continue
        for item in _ANY_OF_ITEM.finditer(text, *match.span("items")):
            yield _named(item, match["key"], ("dq", "bare"))


def _copied(text: str) -> Iterator[Named]:
    """Yield the values of ``COPY k (id, nazwisko) FROM stdin;`` with their columns."""
    position = 0
    for match in _COPY.finditer(text):
        if match.start() < position:
            continue  # a row of the one before: read again from each, the rest took a square
        names = [column.strip().strip('"') for column in match["columns"].split(",")]
        in_quotes = _AS_CSV.search(match["options"]) is not None
        named = _DELIMITER.search(match["options"])
        sign = named["sign"] if named is not None else "," if in_quotes else "\t"
        position = match.end()
        while position < len(text):
            end = text.find("\n", position)
            end = len(text) if end < 0 else end
            line = text[position:end].rstrip("\r")
            cells = _cells_of_a_copy(line, sign, in_quotes=in_quotes)
            if line == "\\." or len(cells) != len(names):
                break
            for column, cell in zip(names, cells, strict=True):
                quoted = in_quotes and len(cell) > 1 and cell[0] == cell[-1] == '"'
                if cell and cell != "\\N":
                    yield Named(column, position + quoted, position + len(cell) - quoted)
                position += len(cell) + 1
            position = end + 1


def _cells_of_a_copy(line: str, sign: str, *, in_quotes: bool) -> list[str]:
    """Cut a row at each `sign`; in CSV one inside quotes is a part of the value."""
    pieces = line.split(sign)
    if not in_quotes or '"' not in line:
        return pieces
    cells: list[list[str]] = []
    is_open = False
    for piece in pieces:
        if is_open:
            cells[-1].append(piece)
        else:
            cells.append([piece])
        is_open ^= piece.count('"') % 2 == 1
    return [sign.join(cell) for cell in cells]


def rows_without_names(text: str) -> Iterator[Table]:
    """Yield the rows of every INSERT whose columns neither it nor a CREATE in the text names."""
    for known, found in _inserted_whole(text):
        rows = [
            [value or (0, 0) for value in values]
            for values in found
            if known is None or len(known) != len(values)
        ]
        if rows:
            yield Table(rows, "(", False)


def _may_insert(text: str) -> bool:
    return "VALUE" in text or "alue" in text


def _under(columns: list[str], values: list[tuple[int, int] | None]) -> Iterator[Named]:
    for column, value in zip(columns, values, strict=False):
        if value is not None:
            yield Named(column.strip(), *value)


def _inserted_whole(
    text: str,
) -> Iterator[tuple[list[str] | None, list[list[tuple[int, int] | None]]]]:
    """Yield the rows of each INSERT that names no columns, with those its table is created with."""
    inserts = list(_INSERT_ALL.finditer(text)) if _may_insert(text) else []
    if not inserts:
        return
    created = {_table_name(match): _columns(text, match.end()) for match in _CREATE.finditer(text)}
    for match in inserts:
        yield created.get(_table_name(match)), list(_sql_rows(text, match.end()))


def _table_name(match: re.Match[str]) -> str:
    """The name of a table without its schema and its quotes: "k" for ``dbo.[K]``."""
    return re.split(r"[.\[\]`\"]+", match["table"].strip('[]`"'))[-1].lower()


def _columns(text: str, position: int) -> list[str]:
    """The names of the columns of a CREATE, whose brackets open right before `position`."""
    names = []
    while (match := _COLUMN.match(text, position)) is not None:
        position = match.end()
        if _NO_COLUMN.match(text, match.start("name")) is None:
            names.append(match["name"].strip('[]`"'))
        if match["end"] == ")":
            break
    return names


def _sql_rows(text: str, position: int | None) -> Iterator[list[tuple[int, int] | None]]:
    """Yield the values of each row, the first of which opens at `position`."""
    while position is not None:
        position, values = _sql_values(text, position + 1)
        yield values
        following = None if position is None else _NEXT_ROW.match(text, position)
        position = None if following is None else following.end()


def _sql_values(text: str, position: int) -> tuple[int | None, list[tuple[int, int] | None]]:
    """Read values up to the closing bracket: where the row ends, if it does, and each value."""
    values: list[tuple[int, int] | None] = []
    while (match := _SQL_VALUE.match(text, position)) is not None:
        group = next((name for name in ("sq", "dq", "number") if match[name]), None)
        values.append(None if group is None else match.span(group))
        after = _NEXT_VALUE.match(text, match.end())
        if after is None:
            end = _END_OF_ROW.match(text, match.end())
            return (None if end is None else end.end()), values
        position = after.end()
    return None, values


def _named(match: re.Match[str], key: str, groups: tuple[str, ...]) -> Named:
    group = next(group for group in groups if match[group] is not None)
    return Named(key, *match.span(group))


def in_cells(text: str, names_a_field: Callable[[str], bool]) -> Iterator[Named]:
    """Yield every cell of a table with the name of its field, from its left or from the top.

    Rows are lines with their cells apart by tabs, "|" or ";". A comma stands in every sentence, so
    lines with commas are a table only under a row of headings, and once one has not as many cells
    as it, only those with no space after a comma. A first row of names alone heads its columns,
    "imie;nazwisko;kwota"; elsewhere a cell is named by the one before it, "PESEL;50810112354".

    Args:
        text: the text to read.
        names_a_field: whether a cell is the name of a field, any field a table may have.
    """
    for table in tables(text):
        yield from named_in(text, table, names_a_field)


class Table(NamedTuple):
    """The rows of a table, where each cell stands, what parts them, and a rule under the first."""

    rows: list[list[tuple[int, int]]]
    separator: str
    ruled: bool


@read_once
def tables(text: str) -> Iterator[Table]:
    """Yield the lines of a text that stand together as rows with one separator between cells."""
    rows: list[list[tuple[int, int]]] = []
    current = ""
    ruled = False
    position = 0
    for line in text.split("\n"):
        start, position = position, position + len(line) + 1
        line = line.rstrip("\r")
        if current == "|" and _RULE.fullmatch(line):
            ruled = ruled or len(rows) == 1
            continue
        separator = _separator(line, current)
        if separator != current:
            if rows:
                yield Table(rows, current, ruled)
            rows, current, ruled = [], separator, False
        if separator:
            rows.append(_cells(line, start, separator))
    if rows:
        yield Table(rows, current, ruled)


#: What dresses a cell and is no part of its value: a bullet or a number before the first one of a
#: row, the marks of bold, italics and code around it, and titles before a name.
_DRESSED = re.compile(
    r"(?:(?:[-*+\u2022\u2013]|\d{1,3}[.)])[ \t]+)?(?P<marks>[*_`~]{0,3})"
    r"(?:(?i:dr|hab|in\u017c|inz|lek|mgr|prof|pani?)\b\.?[ \t]+){0,4}"
    r"(?P<value>[^\W\d_][^|;\t\n]*?)(?P=marks)"
)


def undressed(text: str, start: int, end: int) -> tuple[int, int]:
    """Where the value of a cell stands without its marks: "Żółw" in ``**dr Żółw**``."""
    if text[start:end].isalpha():  # nearly every cell that may hold a name
        return start, end
    match = _DRESSED.fullmatch(text, start, end)
    return (start, end) if match is None else match.span("value")


def _separator(line: str, current: str) -> str:
    """What keeps the cells of a line apart, the one of the rows above it first."""
    if len(line) > _LONGEST_ROW:
        return ""
    if current and current in line:
        return current
    return next((separator for separator in _CELL if separator in line), "")


def _cells(line: str, start: int, separator: str) -> list[tuple[int, int]]:
    """Where each cell of a row stands in the text, its quotes and the spaces around it left out."""
    cells = []
    for first, last in _parted(line, separator):
        while first < last and line[first] in " \t":
            first += 1
        while first < last and line[last - 1] in " \t":
            last -= 1
        if last - first >= 2 and line[first] in _QUOTES and line[first] == line[last - 1]:
            first, last = first + 1, last - 1
        cells.append((start + first, start + last))
    if separator == "|" and len(cells) > 2:  # "| a | b |" has no cell outside its bars
        cells = cells[line.lstrip().startswith("|") : len(cells) - line.rstrip().endswith("|")]
    return cells


def _parted(line: str, separator: str) -> Iterator[tuple[int, int]]:
    """Where a line is cut into cells. Only a cell in double quotes may hold the separator."""
    position = 0
    if separator == "\t" or '"' not in line:  # nearly every line, and no pattern is needed
        for piece in line.split(separator):
            yield position, position + len(piece)
            position += len(piece) + 1
        return
    while position <= len(line):
        match = _CELL[separator].match(line, position)
        first, last = (position, position) if match is None else match.span()
        yield first, last
        position = last + 1


def named_in(text: str, table: Table, names_a_field: Callable[[str], bool]) -> Iterator[Named]:
    """Yield every cell of one table with the name of its field, as :func:`in_cells` does."""
    rows, separator, ruled = table
    heading = [text[start:end] for start, end in rows[0]]
    if len(rows) > 1 and _heads_columns(
        text, heading, rows[0], rows[1], separator, ruled, names_a_field
    ):
        named = [column for column, name in enumerate(heading) if names_a_field(name)]
        uneven = False
        for row in rows[1:]:
            fits = _fits(row, heading)
            uneven = uneven or not fits
            # Once a line with commas has too many or too few of them, the next may be a sentence.
            if uneven and separator == "," and _is_spaced(text, row):
                continue
            # The cells of HTML may span rows. An uneven row of a file is read from its left.
            if not fits and (separator == "<" or len(row) < 2):
                continue
            for column in tuple(named):
                if column >= len(row):
                    break
                start, end = row[column]
                if names_a_field(text[start:end]):
                    named.remove(column)  # another table under this one, with headings of its own
                elif start < end:
                    yield Named(heading[column], start, end)
        return
    if separator == ",":
        return
    for row in rows:
        for (name_start, name_end), (start, end) in pairwise(row):
            name = text[name_start : min(name_end, name_start + _LONGEST_NAME + 1)]
            if start < end and names_a_field(name) and not names_a_field(text[start:end]):
                yield Named(name, start, end)


def _heads_columns(
    text: str,
    heading: list[str],
    first_row: list[tuple[int, int]],
    second: list[tuple[int, int]],
    separator: str,
    ruled: bool,
    names_a_field: Callable[[str], bool],
) -> bool:
    """Whether the first row of a table names its columns, not the first of its values."""
    if not any(names_a_field(name) for name in heading):
        return False
    if ruled:
        return True
    if any(len(name) > _LONGEST_NAME or any(map(str.isdigit, name)) for name in heading):
        return False
    width = _width(heading)
    if separator == ",":
        if width < 2 or not _fits(second, heading) or not all(heading[:width]):
            return False
        # "Podaj miasto, ulicę" is a sentence: a file has no space after its commas, or only names.
        if _is_spaced(text, first_row) and not (
            len(heading) > 2 and all(map(names_a_field, heading))
        ):
            return False
    first = text[slice(*second[0])]
    # "Nazwisko;Lis" over "Stanowisko;Kierownik" is a list of fields, one in a row.
    return not (width == 2 and names_a_field(first))


def _is_spaced(text: str, row: list[tuple[int, int]]) -> bool:
    """Whether a space stands before a cell of a row but its first, as after a comma in prose."""
    return any(text[start - 1].isspace() for start, _ in row[1:])


def _width(heading: list[str]) -> int:
    """How many columns a row of headings has, those without a name at its end left out."""
    width = len(heading)
    while width and not heading[width - 1]:
        width -= 1
    return width


def _fits(row: list[tuple[int, int]], heading: list[str]) -> bool:
    """Whether the cells of a row stand under the headings, each under its own.

    Some programs end every row with a separator and the headings without one, or the other way
    round: "imie;nazwisko" over "Szczepan;Żółw;". An empty cell at the end moves no other.
    """
    if len(row) == len(heading):
        return True
    width = _width(heading)
    return len(row) >= width and all(start == end for start, end in row[width:])
