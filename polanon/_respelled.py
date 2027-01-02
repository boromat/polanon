"""Names written letter by letter, or with digits for letters: how the guards read them.

A heading sets a name wide, "J A N   K O W A L S K I", and a scan gives "J0AN K0WALSKI" with zeros
for the letter O. No rule and no model reads either as a name: the first is eleven words of a
letter each, of which the Polish model masked the "P" of "P O Z W A N Y", and the second is two
codes. The detection view (see :mod:`polanon._view`) gives the guards the words these stand for,
each character still tied to the place it was written at, so what they find is masked as written
and restores letter for letter.

Letters are put together only where at least five of them stand a space apart in capitals, or with
a capital in front of each word. Digits are read as letters only in a word that a name is made of:
beside a first name of the lists with a surname that agrees with it, or alone with the ending of
one, "K0WALSKI". A serial number, a code and a postcode are no such word.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from functools import lru_cache
from itertools import product

from polanon.guards import names_pl as names

_UPPER = "A-ZĄĆĘŁŃÓŚŹŻ"
_LOWER = "a-ząćęłńóśźż"
_ONE = rf"[{_UPPER}](?![^\W_])"
#: A word with a space between its letters, in capitals or with one in front; a hyphen may join the
#: halves of a surname. One letter is a word too, between two others: "U M O W A   Z   D N I A".
_SPACED_WORD = rf"{_ONE}(?:(?:[ ][{_LOWER}](?![^\W_])){{2,}}|(?:[ ](?:-[ ])?{_ONE})*)"
#: Such words on one line, parted by more than one space.
_SPACED = re.compile(rf"(?<![^\W_]){_SPACED_WORD}(?:[ \t]{{2,12}}{_SPACED_WORD})*")
_GAP = re.compile(r"[ \t]{2,}")
#: Fewer letters than this are a list of them, "grupy A B C D", and no word of it is shorter than
#: three: "A B  C D  E F" are the columns of a table.
_FEWEST_LETTERS = 5
_SHORTEST_WORD = 3
#: A first name and a surname are no longer than this together, so a longer run is neither.
_LONGEST_PERSON = 48

#: The letters a digit is drawn like in capitals.
_DRAWN_LIKE = {"0": "O", "1": "IL", "5": "S", "8": "B"}
#: A word of capitals with such digits among them, on its own: no part of a code with a hyphen, a
#: slash, a dot or a sign of an address in it. A hyphen may join the halves of a surname.
_WITH_DIGITS = re.compile(
    rf"(?<![\w./@#&=+-])(?=[{_UPPER}-]*[0158])[{_UPPER}0158]{{3,}}(?:-[{_UPPER}0158]{{3,}})?"
    r"(?![\w/@#&=+-]|\.\w)"
)
#: The word on either side of one, a few spaces away.
_BEFORE = re.compile(r"(?<![\w./@#&=+-])([^\W_]+(?:-[^\W_]+)?)[ ]{1,3}\Z")
_AFTER = re.compile(r"[ ]{1,3}([^\W_]+(?:-[^\W_]+)?)(?![\w/@#&=+-]|\.\w)")
_REACH = 48
#: More digits than this in a word are no slips of a scan.
_MOST_DIGITS = 3
#: What a surname alone ends with, and how long it is at least. The digit stands inside the word.
_SURE_ENDING = re.compile(r"(?:SKI|SKA|CKI|CKA|SKIEGO|CKIEGO|SKIEJ|CKIEJ|SKIEMU|CKIEMU|WICZ)\Z")
_SHORTEST_ALONE = 6
#: Words before a password or a login, where a digit is the digit: "hasło K0WALSKI".
_A_SECRET_BEFORE = re.compile(
    r"(?i:has[łl]\w*|passw\w*|pass|pin|kod\w*|login\w*|token\w*|klucz\w*|user\w*)\b[^\n]{0,12}\Z"
)


def respelled(text: str) -> tuple[str, list[int]] | None:
    """Return `text` as the guards read such names, with the place of each character, or None.

    Args:
        text: a text whose spaces are plain, as the detection view leaves them.

    Returns:
        The text with the words put together and the digits read as letters, and for each of its
        characters the position in `text` it was written at. None when nothing is read otherwise.
    """
    dropped: set[int] = set()
    for spaces in _spaces_between_letters(text):
        dropped.update(spaces)
    letters = dict(_letters_for_digits(text))
    dropped.update(at for at, letter in letters.items() if not letter)
    if not dropped and not letters:
        return None
    places = [at for at in range(len(text)) if at not in dropped]
    return "".join(letters.get(at, text[at]) for at in places), places


def _spaces_between_letters(text: str) -> Iterator[list[int]]:
    """Yield the spaces to read over, for each run of words written letter by letter."""
    for run in _SPACED.finditer(text):
        words: list[tuple[int, int]] = []
        gaps: list[int] = []
        start = run.start()
        for gap in _GAP.finditer(text, *run.span()):
            words.append((start, gap.start()))
            gaps += range(gap.start() + 1, gap.end())  # one space is left between two words
            start = gap.end()
        words.append((start, run.end()))
        sizes = [sum(map(str.isalpha, text[first:last])) for first, last in words]
        if sum(sizes) < _FEWEST_LETTERS or max(sizes) < _SHORTEST_WORD:
            continue
        kept = _end_of_the_first_name(text, *run.span()) if len(words) == 1 else None
        yield gaps + [
            at
            for first, last in words
            for at in range(first, last)
            if text[at] == " " and at != kept
        ]


def _end_of_the_first_name(text: str, start: int, end: int) -> int | None:
    """Return the space between a first name and a surname spaced alike, "J A N K O W A L S K I".

    A web page and a PDF give the wide gap between the two as one space like the others. They are
    told apart where a first name of the lists stands at one end and what is left reads for sure
    as a surname that agrees with it; the longest such first name is taken.
    """
    places = [at for at in range(start, end) if text[at] != " "]
    if len(places) > _LONGEST_PERSON:
        return None
    word = "".join(text[at] for at in places)
    for size in range(len(word) - _SHORTEST_WORD - 1, _SHORTEST_WORD - 1, -1):
        for first, last, cut in (
            (word[:size], word[size:], size),
            (word[-size:], word[:-size], len(word) - size),
        ):
            if _is_a_person(first, last, surely=True):
                return places[cut] - 1
    return None


def _letters_for_digits(text: str) -> Iterator[tuple[int, str]]:
    """Yield the digits that stand for letters in the words of names, each with its letter.

    A zero that stands for none, put in by the scan, comes with "": "J0AN" is read as "JAN".
    """
    for match in _WITH_DIGITS.finditer(text):
        written = match[0]
        digits = sum(map(str.isdigit, written))
        if digits > _MOST_DIGITS or len(written) < 3 * digits:
            continue
        before = _BEFORE.search(text, max(0, match.start() - _REACH), match.start())
        after = _AFTER.match(text, match.end(), match.end() + _REACH)
        read = _name_read_from(written, before[1] if before else None, after[1] if after else None)
        if read is None and _may_stand_alone(text, match):
            read = tuple(written.replace("0", "O"))
        if read is not None:
            for at, (sign, letter) in enumerate(zip(written, read, strict=True)):
                if sign != letter:
                    yield match.start() + at, letter


@lru_cache(maxsize=256)
def _name_read_from(written: str, before: str | None, after: str | None) -> tuple[str, ...] | None:
    """Return what each character of a word is read as, where it makes a name with one beside it."""
    for neighbour in (before, after):
        for letters in _readings(written):
            for beside in _readings(neighbour or ""):
                read, other = "".join(letters), "".join(beside)
                if _is_a_person(read, other) or _is_a_person(other, read):
                    return letters
    return None


def _readings(word: str) -> Iterator[tuple[str, ...]]:
    """Yield a word with each of its digits as every letter it may stand for.

    Then once more with each zero inside the word left out, if it has any.
    """
    if sum(map(str.isdigit, word)) > _MOST_DIGITS or (not word.isupper() and not word.isalpha()):
        return
    if any(sign.isdigit() and sign not in _DRAWN_LIKE for sign in word):
        return
    yield from product(*(_DRAWN_LIKE.get(sign, sign) for sign in word))
    if "0" in word[1:-1]:
        last = len(word) - 1
        yield from product(
            *(
                ("",) if sign == "0" and 0 < at < last else _DRAWN_LIKE.get(sign, sign)
                for at, sign in enumerate(word)
            )
        )


def _is_a_person(first: str, last: str, *, surely: bool = False) -> bool:
    """Whether two words are a first name of the lists and a surname that agrees with it.

    With `surely`, a surname that only ends like many nouns do is not enough.
    """
    tags = names.NAME_FORMS.get(names.fold(first))
    if tags is None or len(first) < _SHORTEST_WORD or len(last) < _SHORTEST_WORD:
        return False
    key = names.fold(last)
    if key in names._LISTED_SURNAMES:
        return any(gender == "f" or case == "nom" for gender, case in tags)
    surname = names.surname_reading(last)
    if surname is None or not names._agrees(surname.tags, tags):
        return False
    return not surely or surname.strong or key in names._SURNAME_FORMS


def _may_stand_alone(text: str, match: re.Match[str]) -> bool:
    """Whether a word with zeros alone reads as a surname: "pan K0WALSKI", not a password."""
    written = match[0]
    return (
        len(written) >= _SHORTEST_ALONE
        and not any(digit in written for digit in "158")
        and written[0] != "0"
        and _SURE_ENDING.search(written) is not None
        and names.surname_reading(written.replace("0", "O")) is not None
        and _A_SECRET_BEFORE.search(text, max(0, match.start() - _REACH), match.start()) is None
    )


def forget() -> None:
    """Drop the words read for the latest texts."""
    _name_read_from.cache_clear()
