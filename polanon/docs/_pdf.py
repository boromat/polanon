"""The text of a PDF page the way its reader takes it in, and what of the page is no text.

pypdf gives the text in the order the file draws it, line by line across the page. A name broken at
the end of a line, one that goes on in the next line of its column and a number with each digit in a
box of its own then come in pieces no guard recognises, so they are put together here. What a
form's fields and the notes on a page say is no part of its text, and is read too.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from itertools import pairwise
from typing import Any

from polanon.docs._cells import boxes_in
from polanon.guards._fields import names_a_field

# --- text ---


def page_text(page: Any) -> str:
    """Return the text of a page of pypdf's, without its fields and notes."""
    return tidied(_in_columns(page, page.extract_text() or ""))


#: A word broken at the end of a line, and the rest of it, up to the next blank.
_BROKEN = re.compile(r"(?<=[^\W_])([-\u2010\u00ad])[ \t]*\n[ \t]*([^\W_]\S*)[ \t]*(\n?)")
#: Letters set apart, "K o w a l s k i"; two blanks are between words.
_SPACED = re.compile(r"(?<!\S)[^\W\d_](?: [^\W\d_]){2,}(?!\S)")
#: Digits set apart, as a form with a box for each is drawn.
_APART = re.compile(r"(?<!\S)\d(?: {1,4}\d){7,25}(?!\S)")


def tidied(text: str) -> str:
    """Put together the words and numbers that the layout of a page took apart."""
    text = _BROKEN.sub(_whole_word, text)
    text = _SPACED.sub(lambda match: match[0].replace(" ", ""), text)

    def whole_number(match: re.Match[str]) -> str:
        digits = match[0].split()
        before = text[max(0, match.start() - 60) : match.start()]
        near = [before, text[match.end() : match.end() + 60]]
        return "".join(digits) if boxes_in(digits, near) else match[0]

    return _APART.sub(whole_number, text)


def _whole_word(match: re.Match[str]) -> str:
    hyphen, rest, _ = match.groups()
    before = match.string[match.start() - 1]
    # "Kowalska-" before "Nowak" and "601-" before "234" have a hyphen of their own.
    own = hyphen != "\u00ad" and (before.isdigit() or rest[0].isdigit() or rest[0].isupper())
    return (hyphen if own else "") + rest + "\n"


# --- two columns ---

#: A cell of a line laid out with blanks: words that no more than two blanks keep apart.
_CELL = re.compile(r"\S+(?: {1,2}\S+)*")
#: How far apart two lines of one column may start, in characters.
_SLACK = 2


def _in_columns(page: Any, text: str) -> str:
    """Return the text with two columns of prose read one after the other, not line by line."""
    if "\n" not in text:
        return text
    try:
        laid_out = str(page.extract_text(extraction_mode="layout"))
    except Exception:  # pypdf cannot lay out every font; the plain text is still there
        return text
    ordered = _read_by_columns(laid_out)
    # What lies askew is not laid out: a text that lost anything is not used.
    if ordered is None or _characters(ordered) != _characters(text):
        return text
    return ordered


def _characters(text: str) -> Counter[str]:
    return Counter("".join(text.split()))


_Line = list[tuple[int, str]]


def _read_by_columns(laid_out: str) -> str | None:
    """Return a page laid out with blanks column by column, or None where it has no two columns."""
    lines: list[_Line] = [
        [(match.start(), match[0]) for match in _CELL.finditer(line)]
        for line in laid_out.split("\n")
    ]
    out: list[str] = []
    changed = False
    index = 0
    while index < len(lines):
        end, right = _block(lines, index)
        left_side, right_side = _sides(lines[index:end], right)
        if end - index > 1 and _is_prose(lines[index:end], left_side, right_side):
            out += [*left_side, *right_side]
            changed = True
        else:
            end = index + 1 if end == index else end
            out += [" ".join(cell for _, cell in line) for line in lines[index:end]]
        index = end
    return "\n".join(out) if changed else None


def _block(lines: list[_Line], start: int) -> tuple[int, int]:
    """Return where the lines from `start` on stop being two columns, and where the right starts."""
    if len(lines[start]) != 2:
        return start, 0
    right = lines[start][1][0]
    end = start
    for index in range(start, len(lines)):
        line = lines[index]
        if len(line) > 2 or not all(
            abs(at - right) <= _SLACK or at + len(cell) < right - _SLACK for at, cell in line
        ):
            break
        if len(line) == 2 and abs(line[1][0] - right) > _SLACK:
            break
        if line:
            end = index + 1
    return end, right


def _sides(block: list[_Line], right: int) -> tuple[list[str], list[str]]:
    sides: tuple[list[str], list[str]] = ([], [])
    for line in block:
        for at, cell in line:
            sides[abs(at - right) <= _SLACK].append(cell)
    return sides


def _is_prose(block: list[_Line], left: list[str], right: list[str]) -> bool:
    """Whether two columns are texts of their own, not the names of a form and their values.

    In a table and in a form a line is read across. Two texts side by side have lines of several
    words on both sides, none that names a field, and one that goes on in the line under it.
    """
    pairs = [(line[0][1], line[1][1]) for line in block if len(line) == 2]
    if len(pairs) < 2 or not any(" " in a and " " in b for a, b in pairs):
        return False
    if any(a.endswith(":") and not b.endswith(":") for a, b in pairs):
        return False
    if any(names_a_field(a) for a, _ in pairs) or names_a_field(pairs[0][1]):
        return False
    if sum(b[0].isdigit() and not a[0].isdigit() for a, b in pairs) * 2 > len(pairs):
        return False
    return any(_goes_on(above, below) for side in (left, right) for above, below in pairwise(side))


def _goes_on(above: str, below: str) -> bool:
    """Whether a line of a column goes on in the next: "podpisał Jan" over "Kowalski"."""
    last = above.split()[-1]
    return (
        below[0].islower()
        or last.endswith(("-", "\u2010", "\u00ad"))
        or (" " in above and last.isalpha() and last[0].isupper() and _ends_a_name(below))
    )


def _ends_a_name(line: str) -> bool:
    """Whether a line may start with a surname: "Kowalski" and not "Anna Nowak", a name whole."""
    words = line.split()
    return words[0][0].isupper() and not (len(words) > 1 and words[1][0].isupper())


# --- fields and notes ---


def notes_of(page: Any) -> Iterator[str]:
    """What the fields of a form and the notes on a page say, each a line of its own."""
    for reference in page.get("/Annots") or ():
        annotation = reference.get_object()
        kind = annotation.get("/Subtype") if hasattr(annotation, "get") else None
        if kind in (None, "/Popup", "/Link"):
            continue
        name = ""
        if kind == "/Widget":
            if _inherited(annotation, "/FT") in ("/Btn", "/Sig"):
                continue
            name = _name(annotation)
            says = _said(_inherited(annotation, "/V"), _inherited(annotation, "/Opt"))
        else:
            says = _said(annotation.get("/Contents"))
        drawn = " ".join(_drawn(page, annotation).split())
        if drawn and "".join(drawn.split()) not in "".join(says.split()):
            says = f"{says}\n{drawn}" if says else drawn
        if says:
            yield f"{name}: {says}" if name else says


#: Objects a field may lie under: a hostile file can make a circle of them.
_DEEPEST = 32


def _line_of(field: Any) -> Iterator[Any]:
    for _ in range(_DEEPEST):
        yield field
        parent = field.get("/Parent")
        if parent is None:
            return
        field = parent.get_object()


def _inherited(field: Any, key: str) -> Any:
    for owner in _line_of(field):
        value = owner.get(key)
        if value is not None:
            return value.get_object()
    return None


def _name(field: Any) -> str:
    """What the form calls a field: as it shows it, or else by the names of the field's parents."""
    shown = field.get("/TU")
    if shown:
        return str(shown).strip().rstrip(":")
    names = [str(owner["/T"]) for owner in _line_of(field) if owner.get("/T")]
    return re.sub(r"\[\d+\]", "", names[0]) if names else ""


def _said(value: Any, options: Any = None) -> str:
    """The value of a field as text; of one chosen from a list, as the list shows it."""
    if value is None:
        return ""
    if isinstance(value, list):
        return ", ".join(filter(None, (_said(item.get_object(), options) for item in value)))
    if hasattr(value, "get_data"):  # a long text is kept in a stream
        return bytes(value.get_data()).decode("utf-8", errors="replace")
    text = str(value)
    for option in options or ():
        pair = option.get_object()
        if isinstance(pair, list) and len(pair) == 2 and str(pair[0].get_object()) == text:
            return str(pair[1].get_object())
    return text


def _drawn(page: Any, annotation: Any) -> str:
    """The text of the picture a file keeps of a field or a note."""
    looks = annotation.get("/AP")
    normal = looks.get_object().get("/N") if looks is not None else None
    drawing = normal.get_object() if normal is not None else None
    if drawing is None or not hasattr(drawing, "get_data"):
        return ""
    return str(page.extract_xform_text(drawing))


# --- pictures ---

#: A page with fewer characters than this over a picture larger than that is a scan with a stamp or
#: a page number on it, not a text with a logo.
_FEW_CHARACTERS = 200
_LARGE_PICTURE = 500_000


def is_a_scan(page: Any, text: str) -> bool:
    """Whether what a page says is in a picture on it."""
    if not text.strip():
        return len(page.images) > 0
    return len(text) < _FEW_CHARACTERS and any(
        pixels >= _LARGE_PICTURE for pixels in _pictures(page.get("/Resources"), set(), 0)
    )


def _pictures(resources: Any, seen: set[int], depth: int) -> Iterator[int]:
    """The size in pixels of each picture a page draws, also inside another drawing."""
    objects = resources.get_object().get("/XObject") if resources is not None else None
    if objects is None or depth > _DEEPEST:
        return
    for reference in objects.get_object().values():
        drawing = reference.get_object()
        if id(drawing) in seen:
            continue
        seen.add(id(drawing))
        if drawing.get("/Subtype") == "/Image":
            yield int(drawing.get("/Width", 0)) * int(drawing.get("/Height", 0))
        elif drawing.get("/Subtype") == "/Form":
            yield from _pictures(drawing.get("/Resources"), seen, depth + 1)


def has_xfa(reader: Any) -> bool:
    """Whether a file holds a form of the XFA kind, whose text no page of the PDF has."""
    form = reader.trailer["/Root"].get_object().get("/AcroForm")
    return form is not None and "/XFA" in form.get_object()


def draws_by_pattern(page: Any) -> bool:
    """Whether a page shows letters or a picture as the pattern of a surface, or through a mask.

    Nothing on the page then tells them from a plain surface, and no text of it holds them.
    """
    seen: set[int] = set()
    looks = [page.get("/Resources")]
    for reference in page.get("/Annots") or ():
        annotation = reference.get_object()
        drawn = annotation.get("/AP") if hasattr(annotation, "get") else None
        normal = drawn.get_object().get("/N") if drawn is not None else None
        for drawing in _streams(normal.get_object() if normal is not None else None):
            looks.append(drawing.get("/Resources"))
    return any(_by_pattern(resources, seen, 0) for resources in looks)


def _streams(drawing: Any) -> Iterator[Any]:
    """The drawing of a field or a note, or each of those it has for its states."""
    if hasattr(drawing, "get_data"):
        yield drawing
    elif hasattr(drawing, "values"):
        yield from (one.get_object() for one in drawing.values() if hasattr(one, "get_object"))


#: A picture written into the drawing itself.
_INLINE_PICTURE = re.compile(rb"(?<!\S)BI\s")


def _by_pattern(resources: Any, seen: set[int], depth: int) -> bool:
    if resources is None or depth > _DEEPEST:
        return False
    resources = resources.get_object()
    if id(resources) in seen:
        return False
    seen.add(id(resources))

    def named(key: str) -> Iterator[Any]:
        group = resources.get(key)
        if group is not None:
            yield from (one.get_object() for one in group.get_object().values())

    drawings = [one for one in named("/Pattern") if one.get("/PatternType") == 1]
    for state in named("/ExtGState"):
        mask: Any = state.get("/SMask")
        mask = mask.get_object() if mask is not None else None
        if hasattr(mask, "get") and mask.get("/G") is not None:
            drawings.append(mask["/G"].get_object())
    for drawing in drawings:
        own = drawing.get("/Resources")
        own = own.get_object() if own is not None else {}
        if own.get("/Font") or own.get("/XObject") or _INLINE_PICTURE.search(drawing.get_data()):
            return True
    return any(
        _by_pattern(one.get("/Resources"), seen, depth + 1)
        for one in named("/XObject")
        if one.get("/Subtype") == "/Form"
    )
