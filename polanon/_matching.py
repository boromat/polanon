"""Finding every occurrence of a value a conversation already masks.

A guard reports what it recognised, and a statistical one does not recognise the same string every
time. Once any occurrence of a value has a token, the pipeline masks every other occurrence too:
written exactly as before, and also in capitals, across a line break, with a no-break space or an
invisible character in it, and, for an identifier, with its groups written apart or together. The
exact search keeps every match a letter-for-letter search makes; the other searches only add to it.

Shared by the pipeline, which masks known values and the judge's findings, and by the output sweep,
which needs to know which parts of an answer are known values.
"""

from __future__ import annotations

import re
import unicodedata
from array import array
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from functools import cached_property, lru_cache

from polanon._view import DASHES, INVISIBLE, View, as_read, is_respelled, spells_out
from polanon.policy import CASED_TOKEN_PATTERN, ENTITY_TYPES, LABEL_TO_ENTITY, TOKEN_PATTERN

TOKEN_RE = re.compile(TOKEN_PATTERN)
#: A token in a text, with its case if it has one: ``<OSOBA_1>`` or ``<OSOBA_1:celownik>``.
CASED_TOKEN_RE = re.compile(CASED_TOKEN_PATTERN)

#: Translates a range of a searched text to the same characters of the original.
_ToOriginal = Callable[[int, int], tuple[int, int]]

#: A known value shorter than this is not masked inside a longer word. Widening "Jan" to "Janusz",
#: or a stray two-letter detection to every word that contains it, would mask half a document.
MIN_EMBEDDED_LENGTH = 4

#: The case endings Polish glues straight onto a short surname for one person, longest first:
#: "Lisa", "Lisowi", "Lisem", "Lisie", "Bąku", "Bąkiem". A surname of three letters takes one of
#: them and nothing else: "Lista" is no "Lis". The family's plural is left out, since "Kurów" and
#: "Kurowie" are a town's name as often as the Kurs.
_SHORT_NAME_ENDINGS = ("owi", "iem", "em", "ie", "a", "u")
#: A name shorter than this takes no ending here: "Li" or "Wu" with an "a" make other words.
_SHORTEST_DECLINED = 3

#: A number shorter than this is left alone inside a longer number, a date, a time or an amount.
SHORT_NUMBER = 6

#: Characters that join the parts of one number: "12.2025", "2025-04-15", "FV/2025/03", "12:30",
#: and the dashes typesetting puts in place of a hyphen.
NUMBER_JOINERS = ".,-/:" + DASHES

#: The shapes of a date, a time, an amount and a span of years. A short number that is part of one
#: is left alone: when the PIN is 2025, "15.04.2025" is a date, and masking its year as the PIN told
#: the model what the PIN was. Any other number joined to it, as in "PIN/PUK 4821/36912874", is no
#: reason to leave the PIN in the clear.
_DATE_TIME_OR_AMOUNT = re.compile(
    r"\d{1,2}[./-]\d{1,2}[./-](?:\d{2}|(?:19|20)\d{2})"
    r"|(?:19|20)\d{2}[./-]\d{1,2}(?:[./-]\d{1,2})?"
    r"|\d{1,2}[./-](?:19|20)\d{2}"
    r"|(?:19|20)\d{2}[-/](?:19|20)?\d{2}"
    r"|\d{1,2}:\d{2}(?::\d{2})?"
    r"|\d+[.,]\d{1,2}"
    r"|\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?"
)

#: Types whose values differ when only their letter case does: two passwords are two secrets. A
#: custom type counts as one too, since nothing says its identifiers ignore case.
_CASE_SENSITIVE = frozenset({"SECRET"})

#: Identifiers that stay the same number whether their groups are written apart or together:
#: "PL61 1090 1014 ..." and "PL61109010140000071219812874" are one account.
_GROUPED_TYPES = frozenset(
    {
        "IBAN",
        "BANK_ACCOUNT",
        "CREDIT_CARD",
        "PESEL",
        "NIP",
        "REGON",
        "KRS",
        "TAX_ID",
        "COMPANY_ID",
        "PL_ID",
        "PL_PASSPORT",
        "DRIVING_LICENCE",
        "VIN",
        "PHONE",
    }
)

#: Up to this many values are searched for one by one; beyond it, every value is found in one pass
#: over the text. The pass looks at each character in Python, which takes as long as 330 searches in
#: C, in a text of 5,000 characters as of 200,000.
_FEW_VALUES = 320
#: In a text this short they are searched for one by one however many they are. The tables the one
#: pass needs take longer to build, and each message that names somebody new needs others.
_SHORT_TEXT = 1_500
#: Up to this many values are all looked for in a text longer than :data:`_FEW_CHARACTERS`, without
#: asking first which of them it may hold.
_FEW_KNOWN = 128
_FEW_CHARACTERS = 300

#: The one-pass search looks up the first characters of a value at every position, then a longer
#: prefix where those match. Values that share a first name are told apart by the longer prefix,
#: which grows for a group that still shares it across many lengths.
_KEY_CHARS = 4
_PREFIX_CHARS = (8, 16, 32, 64)
#: Up to this many values with the same first characters are kept as a plain list and compared one
#: by one. Nearly every value is one of so few, and the prefixes took four dictionaries for each.
_FEW_ALIKE = 8

#: Values sharing a prefix are looked up by each of their lengths where it occurs. Past this many
#: lengths the group is keyed by a longer prefix, and past the longest one it is searched for one
#: value at a time: a text of repeated characters made the one-pass search ten times slower.
_MAX_LENGTHS = 8

#: Whitespace a known value may be written with in place of its single spaces: a line break, a
#: tab, a run of spaces.
_WHITESPACE_RUN = re.compile(r"\s{2,}|[^\S ]")

_LINE_END = re.compile(r"[\n\r]")

#: Spaces and hyphens between the groups of an identifier.
_GROUP_SEPARATOR = re.compile(r"(?<=[^\W_])[ -]+(?=[^\W_])")

#: Folding that str.lower() does not do on its own: the Greek final sigma depends on the letters
#: around it, and the Turkish dotless i has no capital of its own in other languages.
_FOLD_FIX = str.maketrans({chr(0x03C2): chr(0x03C3), chr(0x0131): "i"})

_PLAIN_DASHES = str.maketrans(dict.fromkeys(DASHES, "-"))

#: Cyrillic and Greek letters a reader takes for Latin ones, lowercase, as :func:`fold` leaves
#: them: "Jan Kowalski" written with a Cyrillic a and o reads as the Latin name, to a model too.
#: A value with a token is searched for with these read as the Latin letters, so such a spelling
#: does not leave it in clear. Only the search reads them so: what makes two values one, and the
#: stable tokens, stay as they were.
_LOOKALIKES = str.maketrans(
    {
        # Cyrillic: a, ve, ie, ka, em, en, o, er, es, te, u, ha, i, je, dze, komi de, qa, we
        "\u0430": "a",
        "\u0432": "b",
        "\u0435": "e",
        "\u043a": "k",
        "\u043c": "m",
        "\u043d": "h",
        "\u043e": "o",
        "\u0440": "p",
        "\u0441": "c",
        "\u0442": "t",
        "\u0443": "y",
        "\u0445": "x",
        "\u0456": "i",
        "\u0458": "j",
        "\u0455": "s",
        "\u0501": "d",
        "\u051b": "q",
        "\u051d": "w",
        # Greek: alpha, beta, epsilon, zeta, eta, iota, kappa, mu, nu, omicron, rho, tau,
        # upsilon, chi
        "\u03b1": "a",
        "\u03b2": "b",
        "\u03b5": "e",
        "\u03b6": "z",
        "\u03b7": "h",
        "\u03b9": "i",
        "\u03ba": "k",
        "\u03bc": "m",
        "\u03bd": "n",
        "\u03bf": "o",
        "\u03c1": "p",
        "\u03c4": "t",
        "\u03c5": "y",
        "\u03c7": "x",
    }
)

#: Longer than any date, time or amount the check around a short number reads, as written with
#: its joiners: "1.234.567.890,12" is 16 characters.
_LONGEST_SHAPE = 20

#: Joiners that may stand between two dates, two years or two amounts as well as inside one.
_BETWEEN_TWO = "-/"

#: A year with the abbreviation of "rok" glued on: "15.04.2025r.", "w 2025r".
_YEAR_WITH_R = re.compile(r"(?:19|20)\d{2}r(?!\w)")

#: Digits and the joiners between them, after a short number and before it.
_JOINED = re.compile(rf"[\d{re.escape(NUMBER_JOINERS)}]*")
_JOINED_BEFORE = re.compile(rf"[\d{re.escape(NUMBER_JOINERS)}]*\Z")


def type_of(token: str) -> str | None:
    """Return the entity type a token stands for, or None when the string is not a token.

    A mapping holds tokens without a case, so a token with one, ``<OSOBA_1:celownik>``, is no
    token here; :func:`base_token` gives the token it declines. Neither is a surname's token,
    ``<OSOBA_1:nazwisko>``, which :func:`held_type` reads.
    """
    match = TOKEN_RE.fullmatch(token)
    if match is None:
        return None
    label = match.group("label")
    return LABEL_TO_ENTITY.get(label, label)


def base_token(match: re.Match[str]) -> str:
    """Return the token a match of :data:`CASED_TOKEN_RE` declines: ``<OSOBA_1>`` for either."""
    return f"<{match['label']}_{match['n']}>"


def surname_holder(token: str) -> str | None:
    """Return the token of the person whose surname `token` stands for, or None for any other.

    ``<OSOBA_1>`` for ``<OSOBA_1:nazwisko>`` and for ``<OSOBA_1:nazwisko:celownik>``, and the
    company's for a company's bare name, ``<FIRMA_1>`` for ``<FIRMA_1:nazwa>``.
    """
    match = CASED_TOKEN_RE.fullmatch(token)
    if match is None or match["part"] is None:
        return None
    return base_token(match)


def held_type(token: str) -> str | None:
    """Return the entity type a key of a mapping stands for, or None when the key is no token.

    A mapping holds tokens without a case, and a person's surname written alone under the
    person's token with "nazwisko" after it, and the surname's case if it has one:
    ``<OSOBA_1:nazwisko:celownik>`` holds "Kowalskiemu", a ``PERSON``. A company's bare name is
    held so too: ``<FIRMA_1:nazwa>`` holds "Zielony Dom", an ``ORG``.
    """
    holder = surname_holder(token)
    return type_of(token if holder is None else holder)


def fold(text: str) -> str:
    """Lowercase `text` character for character, so positions in the result are positions in it.

    The result does not depend on the letters around a character, so a value and the text it is
    searched in fold alike. A character that lowercases to two, such as the Turkish dotted
    capital I, keeps the first of them.
    """
    folded = text.lower()
    if len(folded) != len(text):
        folded = "".join(char.lower()[0] for char in text)
    return folded if folded.isascii() else folded.translate(_FOLD_FIX)


def skeleton(text: str) -> str:
    """Return :func:`fold` of `text` with the letters that look Latin made Latin.

    Character for character, so positions in the result are positions in `text`.
    """
    folded = fold(text)
    return folded if folded.isascii() else folded.translate(_LOOKALIKES)


def squeeze(text: str) -> str:
    """Return `text` with every line break, tab and run of whitespace read as one space."""
    return _WHITESPACE_RUN.sub(" ", text)


def reading(value: str) -> str:
    """Return a value as the search reads it: as the guards read it, whitespace squeezed."""
    return squeeze(as_read(value)).strip()


def folds(entity_type: str) -> bool:
    """Return whether values of this type are the same value whatever their letter case."""
    return entity_type in ENTITY_TYPES and entity_type not in _CASE_SENSITIVE


def value_keys(value: str, entity_type: str) -> list[tuple[str, str]]:
    """Return what makes two spellings of a value the same value, most specific first.

    Where letter case does not tell values apart, the folded reading is one value: "Jan
    Kowalski", "JAN KOWALSKI" and the name with a no-break space in it are one person, and an
    identifier is one whether its groups are written apart or together. A one-word name written
    all in lowercase is kept apart, because the search leaves lowercase occurrences of a
    capitalised name alone; recorded under its own spelling, it is still found in the next turn.

    A password, or a custom identifier, is one value only as written, and never the same value as
    a name that reads alike: the name keeps a token whose spellings are searched for in any case.

    A name written letter by letter, "J A N   K O W A L S K I", or with digits for letters, "J0AN
    K0WALSKI", is one value only as written too: under the token of "Jan Kowalski" either of the
    two would come back as the other.
    """
    return list(_value_keys(value, entity_type))


#: How many values the keys stay computed for: every text of a call is masked against the whole
#: mapping, a few hundred values, so each value's keys were computed thousands of times a call.
_KEYED_VALUES = 65_536


#: The kind of key a name written letter by letter or with digits for letters has.
RESPELLED = "respelled"


@lru_cache(maxsize=_KEYED_VALUES)
def _value_keys(value: str, entity_type: str) -> tuple[tuple[str, str], ...]:
    read = reading(value)
    if not folds(entity_type):
        # "Zima%402026" in a link and "Zima@2026" beside it: under one token the second came back
        # as the first, and a password works only as it was written.
        as_written = spells_out(value) or is_respelled(value)
        return (("spelled out", value) if as_written else ("exact", read),)
    if is_respelled(value):
        return ((RESPELLED, value.strip()),)
    folded = fold(read)
    lowercase_word = read == folded and read.isalpha()
    keys = [("lowercase word" if lowercase_word else "folded", folded)]
    if entity_type in _GROUPED_TYPES:
        keys.append(("grouped", _GROUP_SEPARATOR.sub("", folded)))
    return tuple(keys)


def token_keys(value: str, entity_type: str) -> list[tuple[str, str]]:
    """Return the keys that give two spellings of a value one token.

    These are :func:`value_keys`; for a value whose letter case does not matter each of them
    once more with the Cyrillic and Greek letters that look Latin made Latin, so "Jan Kowalski"
    written with a Cyrillic a and o keeps the token of the name it looks like; and, but for a
    person, the canonical form the stable tokens are computed from, so the numbered tokens take
    two spellings for one value where the stable ones do: "jan.kowalski [at] example.com" is the
    plain address. A person's canonical form is its base form, and a person named in another
    case gets the token with that case instead. The stable tokens themselves do not change.

    Kept like :func:`value_keys` until :func:`forget`: every text of a call is masked against
    the whole mapping, and working them out again for each text made a large call 9% slower.
    """
    return list(_token_keys(value, entity_type))


@lru_cache(maxsize=_KEYED_VALUES)
def _token_keys(value: str, entity_type: str) -> tuple[tuple[str, str], ...]:
    keys = _value_keys(value, entity_type)
    if not folds(entity_type) or keys[0][0] == RESPELLED:
        return keys
    from polanon._canonical import canonical  # it reads values through this module

    lookalike = tuple((f"{kind}, lookalike", skeleton(key)) for kind, key in keys)
    if entity_type == "PERSON":
        return keys + lookalike
    if entity_type == "PESEL":
        # Two tokens with its zero and without: under one, a contract got its PESEL back a digit
        # short, as a table earlier in the text wrote it. A stable token is one for both.
        return (*keys, *lookalike, ("canonical", re.sub(r"\D", "", keys[0][1])))
    return (*keys, *lookalike, ("canonical", canonical(value, entity_type)))


class Ranges:
    """Non-overlapping ranges kept in order, so an overlap check is a bisection, not a scan.

    A long document carries thousands of masked values. Checking every further occurrence against
    all of them one by one made masking a 1 MB export take minutes.
    """

    def __init__(self, ranges: Iterable[tuple[int, int]] = ()) -> None:
        """Store `ranges`, which must not overlap each other."""
        ordered = sorted(ranges)
        self._starts = [start for start, _ in ordered]
        self._ends = [end for _, end in ordered]

    @classmethod
    def joined(cls, ranges: Iterable[tuple[int, int]]) -> Ranges:
        """Store `ranges`, which may overlap: those that overlap or touch are joined into one."""
        return cls(_union(ranges))

    def overlaps(self, start: int, end: int) -> bool:
        """Return whether the range from `start` to `end` touches any stored range."""
        index = bisect_right(self._ends, start)
        return index < len(self._starts) and self._starts[index] < end

    def only_inside(self, start: int, end: int) -> bool:
        """Return whether every stored range the range touches lies inside it and is shorter."""
        return all(
            start <= first and last <= end and (first, last) != (start, end)
            for first, last in self.touching(start, end)
        )

    def touching(self, start: int, end: int) -> list[tuple[int, int]]:
        """Return the stored ranges the range from `start` to `end` overlaps, in order."""
        first = bisect_right(self._ends, start)
        last = bisect_left(self._starts, end)
        return [(self._starts[i], self._ends[i]) for i in range(first, last)]

    def add(self, start: int, end: int) -> None:
        """Store a range that overlaps none of the stored ones."""
        index = bisect_right(self._starts, start)
        self._starts.insert(index, start)
        self._ends.insert(index, end)


@dataclass(frozen=True)
class _Removal:
    """A text with runs of characters replaced, and the way back to positions in the source."""

    text: str
    #: Positions in `text` right after a replaced run, and how many characters all the runs up to
    #: and including that one removed. Arrays: every space between two words is such a run when the
    #: groups are taken out, and as lists they were half of the memory a long text took.
    gaps: array[int]
    removed: array[int]

    @classmethod
    def of(cls, source: str, pattern: re.Pattern[str], replacement: str) -> _Removal:
        """Replace every match of `pattern` in `source` with `replacement`."""
        pieces: list[str] = []
        gaps = array("q")
        removed = array("q")
        cursor = 0
        total = 0
        for run in pattern.finditer(source):
            pieces.append(source[cursor : run.start()])
            pieces.append(replacement)
            gaps.append(run.start() - total + len(replacement))
            total += run.end() - run.start() - len(replacement)
            removed.append(total)
            cursor = run.end()
        pieces.append(source[cursor:])
        return cls("".join(pieces), gaps, removed)

    def back(self, position: int) -> int:
        """Return where a character of `text` that is not a replacement sits in the source."""
        index = bisect_right(self.gaps, position) - 1
        return position if index < 0 else position + self.removed[index]


class Haystack:
    """A text prepared for the searches beside the exact one, and the way back to the original.

    `text` is the guards' view of the text with every run of whitespace read as one space, and
    `folded` is the same text lowercased character for character, with the Cyrillic and Greek
    letters that look Latin made Latin.
    """

    def __init__(self, text: str, view: View | None) -> None:
        """Prepare `text`, whose detection view is `view`."""
        seen = text if view is None else view.text
        self._view = view
        self._seen = seen
        self._squeezed = _Removal.of(seen, _WHITESPACE_RUN, " ")
        self.text = self._squeezed.text
        self.folded = skeleton(self.text)
        #: Whether `text` is the original as written, so a search in it repeats the exact one.
        self.as_written = view is None and not self._squeezed.gaps

    @classmethod
    def of(cls, text: str, view: View | None) -> Haystack:
        """Prepare `text`, whose detection view is `view`."""
        return cls(text, view)

    @cached_property
    def ungrouped(self) -> _Removal:
        """The folded text with the spaces and hyphens between letters and digits taken out."""
        return _Removal.of(self.folded, _GROUP_SEPARATOR, "")

    def to_original(self, start: int, end: int) -> tuple[int, int]:
        """Translate a range that starts and ends with a non-space character to the original."""
        first = self._squeezed.back(start)
        last = self._squeezed.back(end - 1)
        if self._view is None:
            return first, last + 1
        return self._view.starts[first], self._view.ends[last]

    def without(self, ranges: Iterable[tuple[int, int]]) -> str:
        """Return `text` with ranges of the original written over, position for position.

        They are what is masked, and a token stands there in the masked text: the ">" it ends with
        is written over each of their characters, so a word beside one is read as it is there.
        """
        pieces: list[str] = []
        cursor = 0
        positions = range(len(self.text))
        for start, end in _union(ranges):
            if self._view is not None:
                start = bisect_right(self._view.ends, start)
                end = bisect_left(self._view.starts, end)
            first = bisect_left(positions, start, key=self._squeezed.back)
            last = bisect_left(positions, end, key=self._squeezed.back)
            pieces += [self.text[cursor:first], ">" * (last - first)]
            cursor = last
        pieces.append(self.text[cursor:])
        return "".join(pieces)

    def ends_a_line(self, end: int) -> bool:
        """Whether only blanks stand between the position `end` of `text` and the end of a line."""
        index = bisect_left(self._squeezed.gaps, end + 1)
        if index == len(self._squeezed.gaps) or self._squeezed.gaps[index] != end + 1:
            return False
        last = end + 1 + self._squeezed.removed[index]
        first = end + (self._squeezed.removed[index - 1] if index else 0)
        return _LINE_END.search(self._seen, first, last) is not None

    def regrouped(self, start: int, end: int) -> tuple[int, int]:
        """Translate a range of `ungrouped` text to the same characters of `text`."""
        return self.ungrouped.back(start), self.ungrouped.back(end - 1) + 1


@dataclass(frozen=True, slots=True)
class Needle:
    """A known value as it is searched for, and how its occurrences may be masked."""

    #: The value as written, for the exact search in the original text.
    written: str
    #: The value as the search reads it, for the search through the guards' reading.
    read: str
    payload: str
    folds: bool
    #: `read` as :func:`skeleton` reads it, for the search whatever the letter case.
    folded: str
    #: An identifier with its groups taken out, or None for any other value.
    ungrouped: str | None

    @property
    def is_short_number(self) -> bool:
        """A short run of digits, such as a PIN, is left alone inside a longer number or a date."""
        return self.read.isdigit() and len(self.read) < SHORT_NUMBER

    @property
    def lowercase_is_a_common_word(self) -> bool:
        """Whether an all-lowercase occurrence of this capitalised one-word name is left alone.

        Polish surnames such as Zima, Kot or Wilk are common nouns; "zima" in lowercase is winter.
        A value of more than one word, one with a digit or a sign in it, or one written in
        lowercase itself matches whatever the letter case.
        """
        return self.folds and self.read.isalpha() and not self.read.islower()

    @property
    def declines(self) -> bool:
        """Whether this is a short capitalised surname, masked with a case ending glued on.

        "Lis" is shorter than any value masked inside a longer word, yet "Lisowi" and "Lisa" are
        the same man. A person's one-word name of three letters is masked with one of the
        endings of :data:`_SHORT_NAME_ENDINGS` after it; in lowercase it is left alone, as the
        name itself is, since "lisa" is a fox's.
        """
        entity_type = held_type(self.payload) or self.payload
        return (
            entity_type == "PERSON"
            and self.lowercase_is_a_common_word
            and len(self.read) >= _SHORTEST_DECLINED
        )


#: How many sets of values the search stays prepared for. Masking one call reads every text of
#: it against the same values, so a set is used thousands of times before the mapping grows.
_PREPARED = 16


def forget() -> None:
    """Drop what was prepared for the latest values, and the values with it.

    That is the search for the latest sets of values, the keys and the canonical forms computed
    for the latest values,
    the parts of them and the cases of the surnames worked out for the latest names, and the
    words of the towns read in the names of courts and offices.

    A long-running process, such as the gateway, calls it after each call, so the values of a call
    stay in memory no longer than the call does.
    """
    from polanon._canonical import forget as forget_canonical  # they read values through this one
    from polanon._company_names import forget as forget_companies
    from polanon._inflection import forget as forget_surnames
    from polanon._known_parts import forget as forget_parts
    from polanon._places import forget as forget_towns
    from polanon._respelled import forget as forget_respelled
    from polanon.output_sweep import forget as forget_answers
    from polanon.pipeline import forget as forget_known

    _prepared_needles.cache_clear()
    _needle.cache_clear()
    _prepared_tables.cache_clear()
    _value_keys.cache_clear()
    _token_keys.cache_clear()
    forget_answers()
    forget_canonical()
    forget_companies()
    forget_known()
    forget_parts()
    forget_respelled()
    forget_surnames()
    forget_towns()


def needles(values: Iterable[tuple[str, str]]) -> list[Needle]:
    """Return the values worth searching for, one per spelling and letter-case rule, longest first.

    A payload is an entity type or a token; either tells whether letter case matters. A spelling
    held both as a password and as a name is searched for both ways. Of two values of one length,
    one whose case matters goes first, so a password is placed before a name that differs from it
    only in case.
    """
    return list(_prepared_needles(tuple(values)))


@lru_cache(maxsize=_PREPARED)
def _prepared_needles(values: tuple[tuple[str, str], ...]) -> tuple[Needle, ...]:
    prepared = (_needle(value, payload) for value, payload in values)
    return tuple(longest_first(needle for needle in prepared if needle is not None))


def longest_first(prepared: Iterable[Needle]) -> list[Needle]:
    """Return values in the order they are placed in, the first of each spelling: see `needles`."""
    found: dict[tuple[str, bool], Needle] = {}
    for needle in prepared:
        found.setdefault((needle.written, needle.folds), needle)
    return sorted(found.values(), key=lambda needle: (-len(needle.read), needle.folds))


@lru_cache(maxsize=_KEYED_VALUES)
def _needle(value: str, payload: str) -> Needle | None:
    """How a value is searched for, or None for one with no letter and no digit.

    Kept until :func:`forget`: a set of values grows with each message of a conversation, and the
    search for all of them was prepared anew for the one that came.
    """
    read = reading(value)
    if not any(char.isalnum() for char in read):
        return None
    entity_type = held_type(payload) or payload
    folded = skeleton(read)
    ungrouped = None
    if entity_type in _GROUPED_TYPES:
        ungrouped = _GROUP_SEPARATOR.sub("", folded)
    return Needle(value.strip(), read, payload, folds(entity_type), folded, ungrouped)


@dataclass(init=False)
class NeedleIndex:
    """The values of a conversation by their first characters, to tell which a text may hold.

    A message is short and the people of a long conversation are many: looking for each of 1600 in
    every message took most of its masking. Here the characters of the message are looked up
    instead. A value it may hold is searched for as before, so one given in vain changes nothing.
    One left out would be a leak: a key is what every way :func:`_find` finds a value begins with.

    Never changed once made, so the texts of a call share it, in several threads too.
    """

    needles: tuple[Needle, ...]
    #: The first characters of a value, as :func:`skeleton` reads them -> its places above.
    _starts: dict[str, tuple[int, ...]]
    #: The same for the identifiers with their groups taken out.
    _ungrouped: dict[str, tuple[int, ...]]
    #: How long the keys are: shorter than the rest for a value of fewer characters.
    _sizes: set[int]

    def __init__(
        self, needles: Iterable[Needle] = (), grown_from: NeedleIndex | None = None
    ) -> None:
        """Hold `needles`, which are of different spellings, after those of `grown_from`."""
        before = () if grown_from is None else grown_from.needles
        self.needles = (*before, *needles)
        self._starts, self._ungrouped, self._sizes = {}, {}, set()
        if grown_from is not None:
            self._starts |= grown_from._starts
            self._ungrouped |= grown_from._ungrouped
            self._sizes |= grown_from._sizes
        starts: dict[str, list[int]] = {}
        ungrouped: dict[str, list[int]] = {}
        for place in range(len(before), len(self.needles)):
            needle = self.needles[place]
            for key in {skeleton(needle.written[:_KEY_CHARS]), needle.folded[:_KEY_CHARS]}:
                starts.setdefault(key, []).append(place)
            if needle.ungrouped:
                ungrouped.setdefault(needle.ungrouped[:_KEY_CHARS], []).append(place)
        for held, new in ((self._starts, starts), (self._ungrouped, ungrouped)):
            for key, places in new.items():
                held[key] = (*held.get(key, ()), *places)
            self._sizes.update(map(len, new))

    def may_stand_in(self, text: str, haystack: Haystack) -> list[Needle]:
        """Return the values `text` may hold, in the order they were given."""
        if len(self.needles) <= _FEW_KNOWN and len(text) > _FEW_CHARACTERS:
            return list(self.needles)  # searching for a few is cheaper than reading a long text
        # Folded character for character, a value and the text it stands in fold alike.
        places = self._standing_in(haystack.folded, self._starts)
        if not haystack.as_written:
            places |= self._standing_in(skeleton(text), self._starts)
        if self._ungrouped:
            places |= self._standing_in(haystack.ungrouped.text, self._ungrouped)
        return [self.needles[place] for place in sorted(places)]

    def _standing_in(self, text: str, keys: Mapping[str, tuple[int, ...]]) -> set[int]:
        """Return the places of those of `keys` that stand in `text`."""
        places: set[int] = set()
        for size in self._sizes:
            starts = range(len(text) - size + 1)
            for key in {key for i in starts if (key := text[i : i + size]) in keys}:
                places.update(keys[key])
        return places


def occurrences(haystack: str, wanted: list[str]) -> list[list[int]]:
    """Return where each string occurs in `haystack`, left to right, never overlapping itself.

    A few strings are searched for one by one. Many are found in a single pass that looks up their
    first characters at every position, because searching for each of tens of thousands of values
    in turn made masking a 1 MB export of customer records take most of a minute.
    """
    if len(wanted) <= _FEW_VALUES or len(haystack) <= _SHORT_TEXT:
        return [_each(haystack, needle) for needle in wanted]
    found: list[list[int]] = [[] for _ in wanted]
    tables, pending = _prepared_tables(tuple(wanted))
    for index, needle in pending:
        found[index] = _each(haystack, needle)
    _scan(haystack, tables, found)
    return found


@lru_cache(maxsize=_PREPARED)
def _prepared_tables(wanted: tuple[str, ...]) -> tuple[_Tables, tuple[tuple[int, str], ...]]:
    """The tables of many strings, and the strings searched for one by one instead."""
    few: dict[int, dict[str, list[tuple[int, str]]]] = {}
    for index, needle in enumerate(wanted):
        size = min(len(needle), _KEY_CHARS)
        few.setdefault(size, {}).setdefault(needle[:size], []).append((index, needle))
    pending: list[tuple[int, str]] = []
    for table in few.values():
        for key in [key for key, alike in table.items() if len(alike) > _FEW_ALIKE]:
            pending += table.pop(key)
    by_prefix: _ByPrefix = {}
    for prefix_chars in _PREFIX_CHARS:
        _index(by_prefix, pending, prefix_chars)
        pending = _crowded(by_prefix)
    return {size: {**table, **by_prefix.get(size, {})} for size, table in few.items()}, tuple(
        pending
    )


#: A longer prefix, by how many characters it has -> length -> the string itself -> its positions
#: in the list searched for.
_Prefixes = dict[int, dict[str, dict[int, dict[str, list[int]]]]]
_ByPrefix = dict[int, dict[str, _Prefixes]]
#: How many first characters -> the characters -> the few strings that start with them, each after
#: its position in the list searched for, or the prefixes of many.
_Tables = dict[int, dict[str, list[tuple[int, str]] | _Prefixes]]


def _index(tables: _ByPrefix, wanted: list[tuple[int, str]], prefix_chars: int) -> None:
    for index, needle in wanted:
        size = min(len(needle), _KEY_CHARS)
        prefix = needle[:prefix_chars]
        by_prefix = tables.setdefault(size, {}).setdefault(needle[:size], {})
        by_length = by_prefix.setdefault(len(prefix), {}).setdefault(prefix, {})
        by_length.setdefault(len(needle), {}).setdefault(needle, []).append(index)


def _crowded(tables: _ByPrefix) -> list[tuple[int, str]]:
    """Take out of `tables` the strings that share a prefix across many lengths."""
    crowded: list[tuple[int, str]] = []
    for table in tables.values():
        for by_prefix in table.values():
            for prefixes in by_prefix.values():
                full = [key for key, lengths in prefixes.items() if len(lengths) > _MAX_LENGTHS]
                for prefix in full:
                    for texts in prefixes.pop(prefix).values():
                        for needle, indices in texts.items():
                            crowded += [(index, needle) for index in indices]
    return crowded


def _scan(haystack: str, tables: _Tables, found: list[list[int]]) -> None:
    free_from = [0] * len(found)
    for size, table in tables.items():
        for start in range(len(haystack) - size + 1):
            by_prefix = table.get(haystack[start : start + size])
            if by_prefix is None:
                continue
            if isinstance(by_prefix, list):
                for index, needle in by_prefix:
                    if haystack.startswith(needle, start) and start >= free_from[index]:
                        found[index].append(start)
                        free_from[index] = start + len(needle)
                continue
            for prefix_size, prefixes in by_prefix.items():
                lengths = prefixes.get(haystack[start : start + prefix_size])
                if lengths is None:
                    continue
                for length, texts in lengths.items():
                    for index in texts.get(haystack[start : start + length], ()):
                        if start >= free_from[index]:
                            found[index].append(start)
                            free_from[index] = start + length


def _each(haystack: str, needle: str) -> list[int]:
    found: list[int] = []
    at = haystack.find(needle)
    while at >= 0:
        found.append(at)
        at = haystack.find(needle, at + len(needle))
    return found


@dataclass(frozen=True)
class _Found:
    """Where each needle occurs: as written, through the guards' reading, and ungrouped."""

    written: list[list[int]]
    read: list[list[int]]
    ungrouped: list[list[int]]

    def holds(self, index: int) -> bool:
        """Whether the needle at `index` occurs at all."""
        return bool(self.written[index] or self.read[index] or self.ungrouped[index])


def _find(text: str, haystack: Haystack, found: list[Needle]) -> _Found:
    written = occurrences(text, [needle.written for needle in found])
    read: list[list[int]] = [[] for _ in found]
    folding = [i for i, needle in enumerate(found) if needle.folds]
    exact_case = [
        i
        for i, needle in enumerate(found)
        if not needle.folds and not (haystack.as_written and needle.read == needle.written)
    ]
    for indices, searched, wanted in (
        (folding, haystack.folded, [found[i].folded for i in folding]),
        (exact_case, haystack.text, [found[i].read for i in exact_case]),
    ):
        for index, positions in zip(indices, occurrences(searched, wanted), strict=True):
            read[index] = positions
    ungrouped: list[list[int]] = [[] for _ in found]
    grouped = [i for i, needle in enumerate(found) if needle.ungrouped]
    if grouped:
        wanted = [found[i].ungrouped or "" for i in grouped]
        for index, positions in zip(
            grouped, occurrences(haystack.ungrouped.text, wanted), strict=True
        ):
            ungrouped[index] = positions
    return _Found(written, read, ungrouped)


def known_value_ranges(
    text: str, haystack: Haystack, values: Iterable[tuple[str, str]]
) -> list[tuple[int, int]]:
    """Return every occurrence of every value in original coordinates, inside words or not."""
    found = needles(values)
    where = _find(text, haystack, found)
    ranges: list[tuple[int, int]] = []
    for index, needle in enumerate(found):
        ranges += [(start, start + len(needle.written)) for start in where.written[index]]
        ranges += [haystack.to_original(s, s + len(needle.read)) for s in where.read[index]]
        length = len(needle.ungrouped or "")
        for start in where.ungrouped[index]:
            ranges.append(haystack.to_original(*haystack.regrouped(start, start + length)))
    return ranges


#: How much of a text before a form is looked at to tell whether it reads as a name.
_LOOKED_AT = 256
#: A word, as a surname's form is one.
_WORD = re.compile(r"[^\W\d_]+")


def form_matches(
    haystack: Haystack,
    forms: Mapping[str, str],
    taken: Iterable[tuple[int, int]],
    reads_as_a_name: Callable[[str, int, int], bool],
) -> list[tuple[int, int, str]]:
    """Find the capitalised words that are a known surname's forms, as ``(start, end, payload)``.

    A form, "Kozła" of "Kozieł", is a whole word, never part of a longer one, and found only
    where `reads_as_a_name` says it reads as a name there: inside a sentence where its capital
    tells a name, or, among the forms a sentence may open with, at the start of one. Looking each
    word of the text up costs the same however many forms the conversation knows; searching for
    every form the way a known value is searched for made a turn of 400 people twice as slow.

    Args:
        haystack: the text, prepared.
        forms: each form, as :func:`skeleton` reads it, with its payload.
        taken: ranges of the original text already masked or detected; a form there is left, and
            one beside them is read as beside a token.
        reads_as_a_name: whether the word at a range of the guards' reading reads as a name.
    """
    if not forms:
        return []
    taken = list(taken)
    blocked = Ranges.joined(taken)
    # A masked value beside a form is no name of another kind: "Wróbla" after a masked "Pawłowi
    # Wróblowi" went out, since two capitals in a row read as a place's name.
    beside: str | None = None
    found: list[tuple[int, int, str]] = []
    for word in _WORD.finditer(haystack.text):
        start, end = word.span()
        payload = forms.get(haystack.folded[start:end])
        if payload is None or not word[0][0].isupper():
            continue
        original = haystack.to_original(start, end)
        if blocked.overlaps(*original):
            continue
        if beside is None:
            beside = haystack.without(taken)
        # The word that opens the next line is no neighbour: "Wróblem" at the end of a line went
        # out before a line that starts with "Umowa", since the two read as a place's name.
        around, first = beside, 0
        if haystack.ends_a_line(end):
            first = max(0, start - _LOOKED_AT)
            around = beside[first:end]
        if reads_as_a_name(around, start - first, end - first):
            found.append((*original, payload))
    return found


def _union(ranges: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    """Join ranges that overlap or touch, so that :class:`Ranges` can hold them."""
    joined: list[tuple[int, int]] = []
    for start, end in sorted(ranges):
        if joined and start <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(joined[-1][1], end))
        else:
            joined.append((start, end))
    return joined


@dataclass(frozen=True)
class Placement:
    """What the occurrences of known values mask, as ``(start, end, payload)`` in the text.

    `matches` never overlap each other or the ranges the search had to step around. `crossing`
    holds the occurrences that run past such a range with a letter or digit of their own: masking
    only the matches would send that part in the clear, so the caller resolves each one with the
    range it crosses, as :func:`~polanon.types.merge_spans` does.
    """

    matches: list[tuple[int, int, str]]
    crossing: list[tuple[int, int, str]]


def place_known_values(
    text: str,
    haystack: Haystack,
    values: Iterable[tuple[str, str]],
    occupied: Iterable[tuple[int, int]],
) -> Placement:
    """Find every occurrence of a known value, and the ones that cross one placed before them.

    The entity filter is deliberately not applied here. A value the conversation already treats as
    sensitive keeps being masked after the enabled types are narrowed; otherwise a later turn that
    mentions it would send it in the clear.

    An occurrence inside a longer word takes the whole word with it, so "Kowalskiego" is masked
    whole instead of becoming "<OSOBA_1>ego". Leaving it in the clear was worse: once a model took
    "Television" for a company, "TelevisionM12037" still held the value, and a check before sending
    would find it there. Values shorter than :data:`MIN_EMBEDDED_LENGTH` are left as they are.

    Longer values are placed first, each as written, then through the guards' reading, then with
    its groups taken out, so "Anna Wiśniewska" across a line break is not split by a shorter "Anna"
    written exactly. Ranges in `occupied` are tokens that must stay whole: an occurrence crossing
    one is left out. One that only partly overlaps an occurrence placed before it is returned in
    `crossing`.
    """
    return place_needles(text, haystack, needles(values), occupied)


def place_needles(
    text: str,
    haystack: Haystack,
    found: list[Needle],
    occupied: Iterable[tuple[int, int]],
    *,
    absorb: bool = False,
    cross_occupied: bool = False,
) -> Placement:
    """Do what :func:`place_known_values` does, for values in the order of :func:`longest_first`.

    With `absorb`, an occurrence of the value itself may cover ranges of `occupied` whole, as
    "Jan" + line break + "Kowalski" covers a guard's "Jan": the caller drops what it covers and
    masks the occurrence instead. With `cross_occupied`, an occurrence that partly overlaps a range
    of `occupied` is returned in `crossing` too, for a range that is no token yet, such as a guard's
    detection the caller can still merge with it.
    """
    where = _find(text, haystack, found)
    placer = _Placer(Ranges(occupied), text, absorb=absorb, cross_occupied=cross_occupied)
    for index, needle in enumerate(found):
        if where.holds(index):
            _place_each(placer, text, haystack, needle, where, index)
    return Placement(placer.matches, placer.crossing)


def payloads_placed(
    text: str,
    haystack: Haystack,
    values: Iterable[tuple[str, str]],
    occupied: Callable[[str], Ranges],
) -> set[str]:
    """Return the payloads of the values that would be masked in `text`, each value on its own.

    What :func:`place_known_values` matches when it is given one value at a time, so a value inside
    a longer one counts too. The text is searched once for all of them: once for each, a check of
    50 KB against 200 people took 2.6 s.

    Args:
        text: the text to search.
        haystack: the text, prepared.
        values: each value with its payload.
        occupied: the ranges to step around when looking for a given value.
    """
    pairs = [(value, _needle(value, payload)) for value, payload in values]
    wanted = [(value, needle) for value, needle in pairs if needle is not None]
    found = [needle for _, needle in wanted]
    where = _find(text, haystack, found)
    placed: set[str] = set()
    for index, (value, needle) in enumerate(wanted):
        if where.holds(index):
            placer = _Placer(occupied(value), text, absorb=False, cross_occupied=False)
            _place_each(placer, text, haystack, needle, where, index)
            if placer.matches:
                placed.add(needle.payload)
    return placed


def _place_each(
    placer: _Placer, text: str, haystack: Haystack, needle: Needle, where: _Found, index: int
) -> None:
    """Place the occurrences of one needle, the one at `index` of the search."""

    def as_written(start: int, end: int) -> tuple[int, int]:
        return start, end

    length = len(needle.written)
    for start in where.written[index]:
        placer.place(text, start, start + length, needle, as_written, through_view=False)
    length = len(needle.read)
    for start in where.read[index]:
        placer.place(haystack.text, start, start + length, needle, haystack.to_original)
    length = len(needle.ungrouped or "")
    for start in where.ungrouped[index]:
        # An identifier read with its groups taken out is masked only where it stands alone in
        # the text as written; widening it would run into the words around it.
        first, end = haystack.regrouped(start, start + length)
        if _stands_alone(haystack.text, first, end):
            placer.place(haystack.text, first, end, needle, haystack.to_original)


class _Placer:
    """Decides what each occurrence masks, keeping the ranges placed so far."""

    def __init__(
        self, guarded: Ranges, original: str, *, absorb: bool, cross_occupied: bool
    ) -> None:
        self.placed = Ranges()
        self.guarded = guarded
        self.original = original
        self.absorb = absorb
        self.cross_occupied = cross_occupied
        self.matches: list[tuple[int, int, str]] = []
        self.crossing: list[tuple[int, int, str]] = []
        #: The last word that could not be masked whole, and the text it is a word of. Later
        #: occurrences inside it go straight to the value alone: widening each of them again
        #: rescanned the whole word every time.
        self._blocked_word: tuple[str, int, int] | None = None

    def blocked(self, start: int, end: int, *, whole_word: bool = False) -> bool:
        """Return whether a range in original coordinates may not be masked."""
        if self.placed.overlaps(start, end):
            return True
        # Only the value itself takes in a guard's detection: a word widened around it is a guess,
        # and a secret inside "TelevisionM12037" stays a secret.
        may_absorb = self.absorb and not whole_word
        return self.guarded.overlaps(start, end) and not (
            may_absorb and self.guarded.only_inside(start, end)
        )

    def place(
        self,
        text: str,
        start: int,
        end: int,
        needle: Needle,
        to_original: _ToOriginal,
        *,
        through_view: bool = True,
    ) -> None:
        """Mask an occurrence of `needle` at `start`..`end` of `text`, if it is to be masked."""
        # An occurrence already covered is skipped before it is widened: inside a long run of
        # letters and digits each occurrence would otherwise rescan the whole run.
        bare = to_original(start, end)
        if self.blocked(*bare):
            if self._runs_past(*bare) and _occurrence(text, start, end, needle, through_view):
                self.crossing.append((*bare, needle.payload))
            return
        kind = _occurrence(text, start, end, needle, through_view)
        if kind is None:
            return
        if kind == "inside a word" and not self._inside_blocked_word(text, start, end):
            word = _whole_words(text, start, end)
            widened = to_original(*word)
            if not self.blocked(*widened, whole_word=True):
                self._accept(widened, needle.payload)
                return
            self._blocked_word = (text, *word)
        self._accept(bare, needle.payload)

    def _runs_past(self, start: int, end: int) -> bool:
        """Return whether a blocked occurrence has a letter or digit outside what blocks it.

        "Nowak z Kowalskich" known from an earlier turn meets a guard's "Anna Nowak": skipping the
        occurrence sent "z Kowalskich" in the clear. An occurrence that crosses a range of
        `guarded` counts only with `cross_occupied`, since otherwise that range is a token.
        """
        guarded = self.guarded.touching(start, end)
        if guarded and not self.cross_occupied:
            return False
        cursor = start
        for first, last in sorted(self.placed.touching(start, end) + guarded):
            if first > cursor and _has_word_character(self.original[cursor:first]):
                return True
            cursor = max(cursor, last)
        return cursor < end and _has_word_character(self.original[cursor:end])

    def _inside_blocked_word(self, text: str, start: int, end: int) -> bool:
        word = self._blocked_word
        return word is not None and word[0] is text and word[1] <= start and end <= word[2]

    def _accept(self, span: tuple[int, int], payload: str) -> None:
        self.placed.add(*span)
        self.matches.append((*span, payload))


def _occurrence(text: str, start: int, end: int, needle: Needle, through_view: bool) -> str | None:
    r"""Return whether an occurrence stands alone or sits inside a word, or None to skip it.

    An occurrence that begins with the letter of an escape written out is none: a page whose tool
    lost its backslashes wrote "nAlfa", and its "nAlfa" took the "n" of every "\nAlfa" with it.
    """
    if through_view and needle.lowercase_is_a_common_word and text[start:end].islower():
        return None
    if _escape_letter(text, start):
        return None
    if _stands_alone(text, start, end):
        if needle.is_short_number and _in_a_date_time_or_amount(text, start, end):
            return None
        return "alone"
    if len(needle.read) < MIN_EMBEDDED_LENGTH:
        declined = needle.declines and _with_a_case_ending(text, start, end)
        return "inside a word" if declined else None
    if needle.is_short_number and (
        _next_to_a_digit(text, start, end) or _a_year_with_r(text, start, end)
    ):
        return None
    return "inside a word"


def _is_word_character(char: str) -> bool:
    """Letters and digits, the combining marks of decomposed text, and invisible characters."""
    return char.isalnum() or unicodedata.combining(char) > 0 or char in INVISIBLE


def _has_word_character(text: str) -> bool:
    return any(_is_word_character(char) for char in text)


def _word_goes_on_before(text: str, position: int) -> bool:
    r"""Return whether the character before `position` is part of the word that reaches it.

    The letter of an escape written out is not: "\nNowak" is a line break and "Nowak", and the
    "n" taken as part of the word made it "nNowak", a value of its own.
    """
    if position == 0 or not _is_word_character(text[position - 1]):
        return False
    return not _escape_letter(text, position - 1)


def _escape_letter(text: str, index: int) -> bool:
    r"""Return whether the character at `index` is the letter of "\n", "\r" or "\t" written out."""
    return index > 0 and text[index] in "nrt" and text[index - 1] == "\\"


def _stands_alone(text: str, start: int, end: int) -> bool:
    """Return whether a match is not part of a longer word.

    A value that begins or ends with punctuation already stops there: "DD." in "DD.MM.YYYY" is not
    inside a word, although a letter follows it. An accent written as a combining mark after the
    last letter belongs to the word: "Kowalska" plus a combining ogonek is "Kowalską".
    """
    left_clear = (
        start == 0 or not _is_word_character(text[start]) or not _word_goes_on_before(text, start)
    )
    right_clear = (
        end == len(text)
        or not _is_word_character(text[end - 1])
        or not _is_word_character(text[end])
    )
    return left_clear and right_clear


def _with_a_case_ending(text: str, start: int, end: int) -> bool:
    """Return whether a match begins a word that a case ending finishes: "Lis" in "Lisowi"."""
    if _word_goes_on_before(text, start):
        return False
    for ending in _SHORT_NAME_ENDINGS:
        last = end + len(ending)
        if fold(text[end:last]) == ending and not _stands_inside(text, last):
            return True
    return False


def _stands_inside(text: str, position: int) -> bool:
    """Return whether a word character follows `position`, so a word goes on past it."""
    return position < len(text) and _is_word_character(text[position])


def _whole_words(text: str, start: int, end: int) -> tuple[int, int]:
    """Widen a range over the letters, digits, combining marks and invisible characters."""
    while _word_goes_on_before(text, start):
        start -= 1
    while end < len(text) and _is_word_character(text[end]):
        end += 1
    return start, end


def _a_year_with_r(text: str, start: int, end: int) -> bool:
    """Return whether `start`..`end` is a year followed by a glued "r", as in "15.04.2025r."."""
    year = _YEAR_WITH_R.match(text, start)
    return year is not None and year.end() == end + 1


def _next_to_a_digit(text: str, start: int, end: int) -> bool:
    return (start > 0 and text[start - 1].isdigit()) or (end < len(text) and text[end].isdigit())


def _in_a_date_time_or_amount(text: str, start: int, end: int) -> bool:
    """Return whether digits at `start`..`end` are part of a date, a time or an amount.

    Only :data:`_LONGEST_SHAPE` characters on either side are looked at, which is more than any
    date, time or amount takes. Scanning the whole run of joined numbers for every occurrence made
    masking quadratic on one long line of numbers: 50 KB of a known PIN took most of a minute.
    """
    before = _JOINED_BEFORE.search(text, max(0, start - _LONGEST_SHAPE), start)
    after = _JOINED.match(text, end, min(len(text), end + _LONGEST_SHAPE))
    first = before.start() if before is not None else start
    last = after.end() if after is not None else end
    # A run cut off by the limit starts and ends at a joiner, so no number is read halfway.
    if first > 0 and _in_a_number(text[first - 1]):
        first = next((i + 1 for i in range(first, start) if text[i] in NUMBER_JOINERS), start)
    if last < len(text) and _in_a_number(text[last]):
        last = next((i for i in range(last - 1, end - 1, -1) if text[i] in NUMBER_JOINERS), end)
    # "-" and "/" also stand between two dates or amounts, as in "01.01.2025-31.12.2025", so
    # every stretch of the run between them that holds the number is read on its own.
    run = text[first:last].translate(_PLAIN_DASHES)
    number = text[start:end]
    lefts = [0, *(i + 1 for i in range(start - first) if run[i] in _BETWEEN_TWO)]
    rights = [len(run), *(i for i in range(end - first, len(run)) if run[i] in _BETWEEN_TWO)]
    for left in lefts:
        for right in rights:
            piece = run[left:right].strip(".,-/:")
            if piece != number and _DATE_TIME_OR_AMOUNT.fullmatch(piece) is not None:
                return True
    return False


def _in_a_number(char: str) -> bool:
    return char.isdigit() or char in NUMBER_JOINERS
