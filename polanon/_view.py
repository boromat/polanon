"""How the guards read a text, and which characters of the original each one comes from.

The detectors are written for text as a person reads it. Copied text often differs only in what a
person cannot see: a letter spelled as a base letter plus a combining mark, a no-break space between
the groups of a number, an en dash inside it, a zero-width character inside a word. The pipeline,
the allowlist and the output sweep all read through the same view, so a value hidden that way is
recognised, matched and restored like the plain one.
"""

from __future__ import annotations

import re
import unicodedata
from array import array
from collections.abc import Iterable
from dataclasses import dataclass
from html import unescape

from polanon.policy import COMPANY_NAME, SURNAME
from polanon.types import Span

#: Spaces that Word, PDFs and web pages put between the groups of a number or between words. Polish
#: typography keeps "601 234 567" and "PL61 1090 …" together with them; the guards read a space.
_SPACES = (
    "\u00a0\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000"
)
#: Dashes that AutoCorrect and typesetting put inside numbers; the guards read a hyphen.
DASHES = "\u2010\u2011\u2012\u2013\u2212"
#: An em dash is punctuation between words, and is read as a hyphen only between two digits.
_EM_DASH = "\u2014"
#: Invisible characters that PDF extraction, web copy and right-to-left text leave inside words
#: and numbers: soft hyphens, zero-width spaces and joiners, direction marks and controls.
INVISIBLE = frozenset(
    "\u00ad\u034f\u180e\u200b\u200c\u200d\u200e\u200f\u202a\u202b\u202c"
    "\u202d\u202e\u2060\u2061\u2062\u2063\u2064\u2066\u2067\u2068\u2069\ufeff"
)
_PLAIN = {**dict.fromkeys(_SPACES, " "), **dict.fromkeys(DASHES, "-")}
#: Dropped inside a word, but read as a space where a word ending in a lowercase letter meets one
#: beginning with a capital: "Jan" and "Kowalski" with nothing else between them are two words.
_ZERO_WIDTH_SPACE = "\N{ZERO WIDTH SPACE}"
#: Fullwidth ASCII (U+FF01 to U+FF5E) sits this far above the characters it stands for.
_FULLWIDTH_OFFSET = 0xFEE0
#: An escape written out, as a tool's JSON printed once more, a log or a program's string holds
#: it: a line break as the two characters "\n", "ś" as "\u015b". The guards read the character
#: it stands for. A run of backslashes counts as one: JSON encoded twice writes a break "\\n".
_ESCAPE = re.compile(r'\\+(?:([nrt"/])|u([0-9a-fA-F]{4}))')
_ESCAPED = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "/": "/"}
#: A character as HTML and XML may write it: "&#379;" or "&#x17B;" for "Ż", "&oacute;" for "ó",
#: "&#64;" for "@" to hide an address from robots, "&nbsp;" between the groups of a number. What
#: else is written so, "&amp;" or "&#38;", is read as it stands: decoded, "&lt;" would open a tag.
_ENTITY = re.compile(
    r"&(?:nbsp|ensp|emsp|emsp1[34]|thinsp|numsp|puncsp|hairsp|NonBreakingSpace|ZeroWidthSpace|NoBreak"
    r"|zwn?j|shy|ndash|hyphen|dash|commat|period|plus|lowbar|quot|apos|colon|sol|lpar|rpar"
    r"|#\d{2,6}|#[xX][0-9a-fA-F]{2,5}|(?:AE|ae|OE|oe|sz)lig"
    r"|[A-Za-z](?:acute|breve|caron|cedil|circ|dblac|dot|grave|macr|ogon|ring|slash|strok|tilde|uml))"
    r";"
)
#: What such an entity may stand for besides a letter or a digit: signs of an address or a number.
_SIGNS = frozenset("@.-+_ " + _SPACES + DASHES) | INVISIBLE
#: An entity may also stand for the signs around a value. JSON in an attribute of a page is written
#: ``{&quot;nazwisko&quot;:&quot;Żółw&quot;}``, SQL in one ``(&#39;Żółw&#39;)``, and some programs
#: write every slash as "&#x2F;": no rule read a label, a quote or a date there.
_SIGNS_OF_AN_ENTITY = _SIGNS | frozenset("\"':/()")
#: A byte as an address in a link writes it, "jan.kowalski%40firma.example", "Pawe%C5%82", and as
#: a program prints a string of bytes, "Pawe\\xb3".
_BYTE = re.compile(r"%([0-9a-fA-F]{2})|(?<!\\)\\+x([0-9a-fA-F]{2})")
#: What a byte of a link may stand for besides a letter: signs of an address, what parts the fields
#: of a link, and the marks of JSON sent in one. A letter or a digit of ASCII is never written so.
_SIGNS_OF_A_LINK = frozenset("@.-+_ :/=&?,;\"'{}[]")
#: The encodings a lone byte of a Polish text is in: ISO 8859-2 first, then Windows-1250, which
#: writes "ą", "ś" and "ź" with other bytes.
_POLISH_LETTERS = frozenset("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ")
_ONE_BYTE_ENCODINGS = ("iso8859_2", "cp1250")
#: Cyrillic and Greek letters drawn as Latin ones, in the case they are drawn in: "\u0420L57 ..."
#: opens an account with a Cyrillic letter for its "P". They are read as Latin next to a Latin
#: letter, where no word of another alphabet has them, and as two or three capitals glued to a
#: number.
_LOOKALIKES = {
    chr(code): latin
    for latin, codes in {
        "A": (0x0410, 0x0391), "B": (0x0412, 0x0392), "C": (0x0421,), "E": (0x0415, 0x0395),
        "H": (0x041D, 0x0397), "I": (0x0406, 0x0399), "J": (0x0408,), "K": (0x041A, 0x039A),
        "M": (0x041C, 0x039C), "N": (0x039D,), "O": (0x041E, 0x039F), "P": (0x0420, 0x03A1),
        "S": (0x0405,), "T": (0x0422, 0x03A4), "X": (0x0425, 0x03A7), "Y": (0x0423, 0x03A5),
        "Z": (0x0396,), "a": (0x0430,), "c": (0x0441,), "e": (0x0435,), "i": (0x0456,),
        "j": (0x0458,), "o": (0x043E, 0x03BF), "p": (0x0440,), "s": (0x0455,), "x": (0x0445,),
        "y": (0x0443,),
    }.items()
    for code in codes
}  # fmt: skip
_LOOKALIKE = "[" + "".join(sorted(_LOOKALIKES)) + "]"
_CAPITAL_LOOKALIKE = "[" + "".join(sorted(filter(str.isupper, _LOOKALIKES))) + "]"
_LATIN = "[A-Za-z\u00c0-\u024f]"
_LOOKS_LATIN = (
    rf"(?<!{_LOOKALIKE})(?:{_LOOKALIKE}{{1,40}}(?={_LATIN})|(?<={_LATIN}){_LOOKALIKE}{{1,40}}"
    rf"|(?<![^\W_]){_CAPITAL_LOOKALIKE}{{2,3}}(?=\d{{2}}))"
)
#: Any of the three. An escape is tried only where a run of backslashes starts.
_CODE = re.compile(rf"(?<!\\)(?:{_ESCAPE.pattern})|{_ENTITY.pattern}|{_BYTE.pattern}")
#: Halves of a character above U+FFFF, which JSON writes as two escapes, "\ud83d\ude00".
_HIGH_SURROGATES = range(0xD800, 0xDC00)
_LOW_SURROGATES = range(0xDC00, 0xE000)
#: A token with a word after its colon, as :data:`polanon.policy.CASED_TOKEN_PATTERN` reads one.
#: A word that names no case is text, "<OSOBA_1:Kowalski>", and the guards read the colon before
#: it as a space: glued to "OSOBA_1:" the Polish model found no surname, and what it found it
#: read as an identifier, so the surname went out in the clear. The same in square brackets,
#: "[OSOBA_1:Kowalski]": that is how ``MaskedTurn(plain_input=True)`` writes token-shaped text
#: before the guards read it, and there the surname went out on every request. A surname's token
#: has the word after a second colon: "<OSOBA_1:nazwisko:celownik>", "<OSOBA_1:nazwisko:Nowak>".
_WORD_AFTER_THE_COLON = (
    rf"(?:<|(?P<bracket>\[))[A-Z_]+_\d+(?::(?i:{SURNAME}|{COMPANY_NAME}))?"
    r"(?P<colon>:)(?P<word>[^\W\d_]+)(?(bracket)\]|>)"
)
#: A text containing none of these is read by the guards exactly as written, which is nearly always.
_NEEDS_VIEW = re.compile(
    "[\u0300-\u036f\uff01-\uff5e"
    + _SPACES
    + DASHES
    + "".join(sorted(INVISIBLE))
    + "]|"
    + rf"(?<=\d){_EM_DASH}(?=\d)|"
    # Only where a run of backslashes starts: tried at each of them, a long run took quadratic time.
    + r"(?<!\\)"
    + _ESCAPE.pattern
    + "|"
    + _ENTITY.pattern
    + "|"
    + _BYTE.pattern
    + "|"
    + _WORD_AFTER_THE_COLON
)
#: The same for a text that holds a letter drawn as a Latin one. Looked for in every text, those
#: letters made this search take more than twice as long.
_NEEDS_VIEW_OF_LETTERS = re.compile(rf"(?P<lookalikes>{_LOOKS_LATIN})|{_NEEDS_VIEW.pattern}")
_ANY_LOOKALIKE = re.compile(_LOOKALIKE)

#: What a text holds that :mod:`polanon._respelled` may read otherwise: three letters in a row with
#: a space between each, or a digit drawn like a letter beside a capital.
_LETTER_BY_LETTER = re.compile(r" [^\W\d_] [^\W\d_](?![^\W_])")
_DIGIT_FOR_A_LETTER = re.compile(
    r"[0158](?=[A-ZĄĆĘŁŃÓŚŹŻ]{2})|(?<=[A-ZĄĆĘŁŃÓŚŹŻ]{2})[0158]|(?<=[A-ZĄĆĘŁŃÓŚŹŻ])[0158](?=[A-ZĄĆĘŁŃÓŚŹŻ])"
)

#: Markdown around a label and around the value after it: "**Hasło:** Zima2026!", "**PIN**: 4321",
#: "Data urodzenia: `12.03.1985`", "hasło to **Zima2026!**". Every rule that reads a label looks for
#: the value right after its colon, so the marks between the two hid the one from the other. Only
#: marks at a colon, or at a word that gives a value, are read over: "2 ** 3" and "*args" are code.
_MARKED_LABEL = re.compile(
    r"(?<![\w*\\])(?P<mark>\*{1,3}|_{1,3})(?=[^\W_])[^*\n:]{1,60}?"
    r"(?::(?P<after>(?P=mark))|(?P<before>(?P=mark))(?=[ \t]?:))(?![*_])"
)
#: What reads as a value: one word, a few with a digit among them or a few with capitals. Of a
#: sentence, "odrzuca: **host key mismatch**", the marks stay: the language model reads it by them.
_MARKED = (
    r"(?=[^\s*_`])(?:[^\s*`]{1,100}|(?=[^\d*`\n]{0,60}\d)[^*`\n]{1,60}?"
    r"|(?:[A-ZĄĆĘŁŃÓŚŹŻ][\w-]{0,30}[ ]){1,3}[A-ZĄĆĘŁŃÓŚŹŻ][\w-]{0,30})"
)
#: After a key in quotes or in backticks, {`password`: `...`}, the marks are the quotes of code.
_MARKED_VALUE = re.compile(
    r"(?:(?<![\"'`])[:=]|(?<!\w)(?i:to|jest|brzmi|is))[ \t]{0,9}"
    rf"(?P<open>(?P<mark>\*{{1,3}}|_{{1,3}}|`)){_MARKED}(?<!\s)(?P<close>(?P=mark))(?![\w*`])"
)
#: The same marks around the two together, "**Hasło: Zima2026!**": the last ones are no part of it.
_MARKED_WHOLE = re.compile(
    r"(?<![\w*\\])(?P<mark>\*{2,3}|__)(?=[^\W_])[^*\n:]{1,60}:[ \t]{1,9}"
    rf"{_MARKED}(?<!\s)(?P<close>(?P=mark))(?![\w*])"
)


@dataclass(frozen=True)
class View:
    """The text as the guards read it, and the original range behind each of its characters."""

    text: str
    #: Arrays of machine numbers: as lists of Python's own, the two took 70 bytes a character.
    starts: array[int]
    ends: array[int]

    def to_original(self, span: Span) -> Span:
        """Translate a span over the view into the same characters of the original text."""
        return Span(
            self.starts[span.start],
            self.ends[span.end - 1],
            span.entity_type,
            span.score,
            span.source,
        )


def _positions(numbers: Iterable[int] = ()) -> array[int]:
    return array("I", numbers)


def detection_view(text: str) -> View | None:
    r"""Return the text as the guards should read it, or None when it is fine as written.

    Text copied from a PDF, from macOS or from a web page often spells a Polish letter as a base
    letter plus a combining mark ("s" + U+0301 for "ś"), keeps the groups of a NIP or an IBAN apart
    with a no-break space, puts an en dash inside a phone number, or leaves a zero-width space in
    the middle of a PESEL. Each of those stopped every guard: a whole IBAN, or the second half of a
    surname, went out in the clear. The guards read a view with letters composed, such spaces and
    dashes made plain and invisible characters dropped. Spans come back in original coordinates, so
    the mapping holds each value as it was first written.

    An agent's tools print JSON and logs with their escapes written out. A name right after "\n"
    read as one word with the "n", "\tMarek Wiśniewski" and "\r\nKatarzyna Zielińska" went out
    whole, and "Wi\u015bniewski" was no name to the rules. The guards read such an escape as the
    character it stands for.

    In "<OSOBA_1:Kowalski>" the word after the colon names no case, so it is text, and the guards
    read the colon as a space; in "<OSOBA_1:celownik>" the whole token is masked text, read as
    written, and so are a surname's tokens, "<OSOBA_1:nazwisko>" and
    "<OSOBA_1:nazwisko:celownik>". Token-shaped text that a turn with ``plain_input`` wrote in
    square brackets, "[OSOBA_1:Kowalski]", is read the same way.

    A letter, a digit, a space or a sign of an address written as an entity, "&#379;", "&oacute;",
    "&nbsp;" or "&#64;", is read as the character.

    So is a byte of a link or of a printed string, "%40" or "\xb3", and a Cyrillic or a Greek
    letter inside a Latin word is read as the Latin one it is drawn as.

    The marks of Markdown between a label and its value, "**Hasło:** Zima2026!", are read as spaces.

    A name written letter by letter, "J A N   K O W A L S K I", or with digits for letters, "J0AN
    K0WALSKI", is read as the name; see :mod:`polanon._respelled`.
    """
    view = _view_of_characters(text)
    read = _as_names(text if view is None else view.text)
    if read is None:
        return view
    seen, places = read
    if view is None:
        return View(seen, _positions(places), _positions(at + 1 for at in places))
    return View(
        seen,
        _positions(view.starts[at] for at in places),
        _positions(view.ends[at] for at in places),
    )


def _as_names(text: str) -> tuple[str, list[int]] | None:
    """Return a text with the names of :mod:`polanon._respelled` read, or None without one."""
    if _LETTER_BY_LETTER.search(text) is None and _DIGIT_FOR_A_LETTER.search(text) is None:
        return None
    from polanon._respelled import respelled  # it reads names, and names read through this module

    return respelled(text)


def is_respelled(text: str) -> bool:
    """Return whether `text` has a name written letter by letter or with digits for letters."""
    view = _view_of_characters(text)
    return _as_names(text if view is None else view.text) is not None


def _view_of_characters(text: str) -> View | None:
    """Do what :func:`detection_view` does, character by character: all but reading names."""
    written = text
    text = _without_marks(text)
    letters = _ANY_LOOKALIKE.search(text) is not None
    needs_view = _NEEDS_VIEW_OF_LETTERS if letters else _NEEDS_VIEW
    special = needs_view.search(text)
    if special is None:
        if text == written:
            return None
        return View(text, _positions(range(len(text))), _positions(range(1, len(text) + 1)))
    chars: list[str] = []
    starts = _positions()
    ends = _positions()
    index = 0
    length = len(text)
    while index < length:
        colon = -1 if special is None else special.start("colon")
        if special is not None and colon >= 0:
            chars.append(text[index:colon])
            starts.extend(range(index, colon))
            ends.extend(range(index + 1, colon + 1))
            chars.append(":" if _is_the_tokens_own(special["word"]) else " ")
            starts.append(colon)
            ends.append(colon + 1)
            index = colon + 1
            special = needs_view.search(text, index)
            continue
        # The characters before the next one to read differently are read as written, in one go;
        # the last of them stays out when a combining mark follows it, which it is read with.
        stop = length if special is None else special.start()
        if special is not None and stop > index and unicodedata.combining(text[stop]):
            stop -= 1
        if stop > index:
            chars.append(text[index:stop])
            starts.extend(range(index, stop))
            ends.extend(range(index + 1, stop + 1))
            index = stop
        if index >= length:
            break
        if letters and special is not None and special["lookalikes"] and index == special.start():
            for char in special["lookalikes"]:
                chars.append(_LOOKALIKES[char])
                starts.append(index)
                index += 1
                ends.append(index)
            # A combining mark after the last of them belongs to it: a Latin letter takes it.
            special = needs_view.search(text, index)
            continue
        read, end = _read_at(text, index)
        for char in read:
            chars.append(char)
            starts.append(index)
            ends.append(end)
        index = end
        if special is not None and special.end() <= index:
            special = needs_view.search(text, index)
    return View("".join(chars), starts, ends)


def _without_marks(text: str) -> str:
    """Return `text` with a space for each mark of Markdown that parts a label from its value.

    Of the same length, so every character keeps its place.
    """
    if "*" not in text and "_" not in text and "`" not in text:
        return text
    # The label first: only then does "**PIN:** `4321`" have its value right after the colon.
    for pattern in (_MARKED_LABEL, _MARKED_VALUE, _MARKED_WHOLE):
        text = pattern.sub(_without_its_marks, text)
    return text


def _without_its_marks(match: re.Match[str]) -> str:
    start = match.start()
    chars = list(match[0])
    for name in match.re.groupindex:
        if name != "mark" and match[name]:
            chars[match.start(name) - start : match.end(name) - start] = " " * len(match[name])
    if match.re is _MARKED_LABEL and match["mark"][0] == "_":
        # "_" counts as a letter of the word beside it, so the label would start inside a word.
        chars[: len(match["mark"])] = "*" * len(match["mark"])
    return "".join(chars)


def _read_at(text: str, index: int) -> tuple[str, int]:
    """Return how the guards read the character at `index`, and where what they read ends."""
    escape = _ESCAPE.match(text, index)
    if escape is not None:
        decoded = _unescaped(text, escape)
        if decoded is not None:
            return decoded
    byte = _from_bytes(text, index)
    if byte is not None:
        return byte
    entity = _ENTITY.match(text, index)
    if entity is not None:
        written = unescape(entity[0])
        if written == _ZERO_WIDTH_SPACE and _between_words(text, index, entity.end()):
            return " ", entity.end()
        if written.isalnum() or written in _SIGNS_OF_AN_ENTITY:
            return read_cluster(written), entity.end()
    end = index + 1
    while end < len(text) and unicodedata.combining(text[end]):
        end += 1
    cluster = text[index:end]
    if cluster == _ZERO_WIDTH_SPACE and _between_words(text, index, end):
        cluster = " "
    if (
        cluster == _EM_DASH
        and index > 0
        and text[index - 1].isdigit()
        and text[end : end + 1].isdigit()
    ):
        cluster = "-"
    return read_cluster(cluster), end


def _unescaped(text: str, escape: re.Match[str]) -> tuple[str, int] | None:
    """Return the character an escape stands for, read as a character of text is, and its end.

    Half of a character above U+FFFF is read with the other half after it; alone, the escape is
    read as written.
    """
    if escape[1] is not None:
        return _ESCAPED[escape[1]], escape.end()
    code = int(escape[2], 16)
    end = escape.end()
    if code in _HIGH_SURROGATES:
        low = _ESCAPE.match(text, end)
        if low is None or low[2] is None or int(low[2], 16) not in _LOW_SURROGATES:
            return None
        code = 0x10000 + ((code - 0xD800) << 10) + (int(low[2], 16) - 0xDC00)
        end = low.end()
    elif code in _LOW_SURROGATES:
        return None
    return read_cluster(chr(code)), end


def _from_bytes(text: str, index: int) -> tuple[str, int] | None:
    """Return the character the bytes written out at `index` stand for, and where they end.

    A letter of UTF-8 takes two bytes or more. A lone byte above ASCII is a Polish letter of the
    older encodings, and only a program's string has one: in a link it is read as written.
    """
    first = _BYTE.match(text, index)
    if first is None:
        return None
    in_a_link = first[1] is not None
    codes: list[int] = []
    match: re.Match[str] | None = first
    end = index
    while match is not None and len(codes) < 4 and (match[1] is not None) == in_a_link:
        codes.append(int(match[1] or match[2], 16))
        end = match.end()
        try:
            read = bytes(codes).decode("utf-8")
        except UnicodeDecodeError:
            match = _BYTE.match(text, end)
            continue
        signs = _SIGNS_OF_A_LINK if in_a_link else _SIGNS
        if read in signs or (read.isalnum() and not (in_a_link and read.isascii())):
            return read_cluster(read), end
        return None
    if in_a_link:
        return None
    for encoding in _ONE_BYTE_ENCODINGS:
        letter = bytes(codes[:1]).decode(encoding, "replace")
        if letter in _POLISH_LETTERS:
            return letter, first.end()
    letter = chr(codes[0])
    return (letter, first.end()) if letter.isalpha() else None


def _is_the_tokens_own(word: str) -> bool:
    """Return whether the word after a colon is the token's: a case, "nazwisko" or "nazwa"."""
    from polanon._inflection import case_of  # it reads names through this module

    return case_of(word) is not None or word.lower() in (SURNAME, COMPANY_NAME)


#: How far a key or a code is looked for on either side of a zero-width space.
_AS_FAR_AS = 64


def _between_words(text: str, index: int, end: int) -> bool:
    """Return whether `text[index:end]` stands where a lowercase letter meets a capital one.

    Two words, "Jan" and "Kowalski", and not the two halves of a key: in "ghp_Zx81k" and
    "Qm20vTr57" a digit or a "_" stands among the letters, and read as a space the character cut
    the key in two, of which the second went out in clear.
    """
    if not (index > 0 and end < len(text) and text[index - 1].islower() and text[end].isupper()):
        return False
    before = text[max(0, index - _AS_FAR_AS) : index].split()[-1:]
    after = text[end : end + _AS_FAR_AS].split()[:1]
    return not any(char.isdigit() or char == "_" for piece in before + after for char in piece)


def read_cluster(cluster: str) -> str:
    """Return how the guards read one character together with the combining marks after it."""
    if len(cluster) > 1:
        return unicodedata.normalize("NFC", cluster)
    if cluster in INVISIBLE:
        return ""
    if "\uff01" <= cluster <= "\uff5e":
        return chr(ord(cluster) - _FULLWIDTH_OFFSET)
    return _PLAIN.get(cluster, cluster)


def spells_out(text: str) -> bool:
    """Return whether `text` writes a character as a code: an escape, an entity or a byte."""
    return _CODE.search(text) is not None


def as_read(text: str) -> str:
    """Return `text` as the guards read it."""
    view = detection_view(text)
    return text if view is None else view.text
