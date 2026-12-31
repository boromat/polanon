"""Output sweep: look for surprises in the model's answer after tokens were restored.

Two things are worth flagging. The model may invent a token that was never allocated, which means it
hallucinated a reference. It may also emit brand new personal data that nobody sent it. Neither
blocks the answer; both are logged and shown as a hint.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Set
from dataclasses import dataclass, field
from functools import lru_cache

from polanon._canonical import _is_title, base_form, canonical
from polanon._detection import detect, entity_types, guard_list
from polanon._diminutives import short_forms
from polanon._inflection import CASE_NAMES, _first_names, inflected, surname_forms
from polanon._matching import Haystack, fold, held_type, known_value_ranges, type_of
from polanon._view import as_read, detection_view
from polanon.allowlist import _ATTACHED_ENDINGS, Allowlist, allowlist_of
from polanon.guards.base import Guard
from polanon.guards.names_pl import decline_feminine, decline_masculine
from polanon.institutions import Institutions, check_institutions, without_institutions
from polanon.leaks import known_numbers
from polanon.stream_restore import RESTORED_TOKEN_PATTERN, within_room
from polanon.types import Span, check_mapping, check_text, merge_spans

_TOKEN_RE = re.compile(RESTORED_TOKEN_PATTERN)

#: Endings a restored token may take on without the answer inventing new data: the endings written
#: straight after a name, plus the suffixed forms a longer name declines through ("Kowalskiego").
#: Anything glued on that does not spell one of these leaves the detection reported, so a surname
#: that merely shares a stem with a known one is still flagged.
_SWEEP_ENDINGS = (*_ATTACHED_ENDINGS, "ego", "emu")

#: The kinds of value Polish declines by gluing a case ending onto its right: names only. A letter
#: glued onto any other kind of known value changes the value — "ul. Długa 5a" is another building,
#: "WPI 1234E" another plate — so only these get the extension.
_DECLINED_TYPES = frozenset({"PERSON", "ORG", "LOCATION"})


def _glued_end(text: str, end: int) -> int:
    """Return `end` moved through one case ending glued right onto a known name, else `end`.

    Only the endings in :data:`_SWEEP_ENDINGS` count, matched without case: "Jan Kowalskia" extends
    through "a", "Jan Kowalskiego" through "ego". A longer tail only takes the ending it starts
    with, so "Kowalczyk" keeps its "czyk" and digits never match an ending at all.
    """
    for ending in sorted(_SWEEP_ENDINGS, key=len, reverse=True):
        candidate = text[end : end + len(ending)]
        if candidate and fold(candidate) == ending:
            return end + len(ending)
    return end


#: Polish letters to plain ones, so a form is looked for in the answer however it was spelled.
_PLAIN = str.maketrans("ąćęłńóśźż", "acelnoszz")
#: Letters of a declined form that must be in the answer before the form is matched at all.
_PREFIX = 3


def _plain(text: str) -> str:
    return fold(text).translate(_PLAIN)


def _declined_people(known: list[tuple[str, str]], text: str) -> list[tuple[str, str]]:
    """The cases a known person's name declines into, as ``(form, token)``, that `text` may hold.

    A mapping of hundreds of people gives thousands of forms, so only a form whose first letters
    are somewhere in the answer is matched, and each name is declined once per process.
    """
    plain = _plain(text)
    return [
        (form, token)
        for value, token in known
        if type_of(token) == "PERSON"
        for form in _forms(value)
        if _plain(form)[:_PREFIX] in plain
    ]


@lru_cache(maxsize=4096)
def _forms(value: str) -> tuple[str, ...]:
    """Every case `value` declines into, other than as it was written, and its surname's cases.

    A surname's token gives the surname alone, ``<OSOBA_1:nazwisko:celownik>`` "Kowalskiemu".
    """
    forms: list[str] = []
    for case in CASE_NAMES:
        form = inflected(value, "PERSON", case)
        if form is not None and form != value and form not in forms:
            forms.append(form)
    for _, form in surname_forms(value):
        if form not in forms:
            forms.append(form)
    return tuple(forms)


#: How a model bends a token: another bracket or none, HTML's or a URL's escapes, small letters, a
#: space, a hyphen, a colon, an escaped "_", "nr" or nothing inside, a "/" of a tag, a label
#: in another case, ``<OSOBĄ_1>``. Read only for tokens of the mapping.
_BRACKETED = re.compile(
    r"(?:<\s?/?\s?|&lt;|%3[Cc]|\[)(?P<label>[^\W\d_]{1,40}(?:(?:\\?_|[ -])[^\W\d_]{1,40}){0,6})"
    r"(?:\\?_|[ .:=#\u2116-]){0,3}(?P<n>\d{1,40})(?!\w)(?:\s?/?(?:>|&gt;|%3[Ee]|\]))?"
)
_BARE = re.compile(
    r"(?<![\w\\])(?P<label>[A-ZĄĆĘŁŃÓŚŹŻ]{1,40}(?:\\?_[A-ZĄĆĘŁŃÓŚŹŻ]{1,40}){0,6})"
    r"\\?_(?P<n>\d{1,40})(?!\w)"
)
#: A word for "number" that a model puts between the label and the number: ``<Osoba nr 1>``.
_SAYS_NUMBER = frozenset({"NR", "NUMER", "NO"})
#: The most letters a case adds to a word of a label: "TELEFONEM", "TELEFONOWI", "OSOBAMI".
_CASE_LETTERS = 3
_VOWELS = "AEIOUY"


def _label_words(label: str) -> list[str]:
    return [word for word in re.split(r"[\\_ -]+", _plain(label).upper()) if word]


def _is_label(written: list[str], label: list[str]) -> bool:
    """Whether the words a model wrote are those of a label, each as it is or in another case."""
    if len(written) == len(label) + 1 and written[-1] in _SAYS_NUMBER:
        written = written[:-1]
    return len(written) == len(label) and all(map(_is_case_of, written, label))


def _is_case_of(written: str, word: str) -> bool:
    """Whether a word is a label's in some case: "OSOBY" or, without its tail, "OSOBE" of "OSOBA".

    Only the end may differ, and a word of three letters or fewer, "IP" or "NIP", has no cases.
    """
    if written == word:
        return True
    stem = word[:-1] if word[-1] in _VOWELS else word
    return len(stem) > 3 and written.startswith(stem) and len(written) <= len(stem) + _CASE_LETTERS


#: A number longer than this in a token nobody handed out may be an identifier, not a count.
_COUNTED_DIGITS = 6


def unknown_tokens(text: str, mapping: Mapping[str, str]) -> list[str]:
    """Return the tokens in `text` that restoring with `mapping` leaves in it, sorted.

    Those the mapping does not hold, and those it does that are written in a way that is no token,
    ``<osoba_1>``, ``&lt;OSOBA_1&gt;``, ``<OSOBĄ_1>``, ``<Osoba nr 1>`` or ``OSOBA_1``, as written
    there. The list may be logged, so a long number the mapping's own tokens have no match for is
    left out: a model that wrote ``<PESEL_…>`` with eleven digits wrote a PESEL.
    """
    lengths = {len(match["n"]) for token in mapping if (match := _TOKEN_RE.fullmatch(token))}
    unknown: set[str] = set()

    def blank(match: re.Match[str]) -> str:
        if not within_room(match):
            return match[0]
        if f"<{match['label']}_{match['n']}>" not in mapping:
            number = match["n"]
            told = len(number) <= _COUNTED_DIGITS or len(number) in lengths
            unknown.add(f"<{match['label']}_{number if told else '…'}>")
        return " " * len(match[0])

    rest = as_read(_TOKEN_RE.sub(blank, text))
    labels: dict[str, list[list[str]]] = {}  # a number -> the words of the labels it stands with
    for token, value in mapping.items():
        if value != token and (match := _TOKEN_RE.fullmatch(token)) is not None:
            labels.setdefault(match["n"], []).append(match["label"].split("_"))
    for pattern in (_BRACKETED, _BARE):
        for match in pattern.finditer(rest):
            known = labels.get(match["n"], ())
            written = _label_words(match["label"]) if known else []
            if any(_is_label(written, label) for label in known):
                unknown.add(match[0])
        rest = pattern.sub(lambda match: " " * len(match[0]), rest)
    return sorted(unknown)


_WORD = re.compile(r"[^\W\d_]+")
#: Types whose value is a number, the same however its groups are written, with a prefix or not.
_NUMBER_TYPES = frozenset(
    {"PHONE", "IBAN", "BANK_ACCOUNT", "PESEL", "NIP", "REGON", "KRS", "CREDIT_CARD"}
)
_DATE_TYPES = frozenset({"DATE", "BIRTH_DATE"})
_ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii"]
#: The first three letters of the months, without Polish letters, in Polish and in English.
_MONTHS = {
    **{name: number for number, name in enumerate(_ROMAN, 1)},
    **{
        name: number
        for names in (
            "sty lut mar kwi maj cze lip sie wrz paz lis gru",
            "jan feb mar apr may jun jul aug sep oct nov dec",
        )
        for number, name in enumerate(names.split(), 1)
    },
}


class _Conversation:
    """The conversation's values as an answer may write them otherwise than the mapping does.

    Worked out once for an answer, and only when a detector read something in it that is no known
    value letter for letter.
    """

    def __init__(self, mapping: Mapping[str, str]) -> None:
        held = [
            (value, held_type(token) or token) for token, value in mapping.items() if value != token
        ]
        self._numbers = known_numbers(mapping)
        self._canonical = {(kind, canonical(value, kind)) for value, kind in held}
        self._dates = {_date(value) for value, kind in held if kind in _DATE_TYPES} - {None}
        self._people = [_words_of(value) for value, kind in held if kind == "PERSON"]

    def holds(self, value: str, entity_type: str) -> bool:
        """Return whether `value` says nothing the conversation does not hold already."""
        value = as_read(value)
        if entity_type == "PERSON" and self._names_somebody(value):
            return True
        if entity_type in _DATE_TYPES and _date(value) is not None:
            return any(_same_date(_date(value), known) for known in self._dates)
        if entity_type in _NUMBER_TYPES:
            digits = "".join(char for char in value if char.isdigit())
            others = {word.upper() for word in _WORD.findall(value)} - {"PL"}
            if not others and (digits in self._numbers or digits.lstrip("0") in self._numbers):
                return True
        return (entity_type, canonical(value, entity_type)) in self._canonical

    def _names_somebody(self, value: str) -> bool:
        """Whether every word of a name is one person's: "Janie", "J. Kowalski", "Kowalski Jan".

        One person's, since "Jan Nowak" is news where the conversation holds Jan Kowalski and Anna
        Nowak. An initial counts beside a whole word.
        """
        words = [_plain(word) for word in _WORD.findall(value) if not _is_title(word)]
        whole = [word for word in words if len(word) > 1]
        initials = [word for word in words if len(word) == 1]
        return bool(whole) and any(
            person.issuperset(whole)
            and all(any(word.startswith(letter) for word in person) for letter in initials)
            for person in self._people
        )


@lru_cache(maxsize=4096)
def _words_of(value: str) -> frozenset[str]:
    """Return the words a person's name may be written with: those of its cases, plain letters."""
    forms = [value, *_forms(value)]
    if len(forms) == 1:  # a name the rules cannot decline whole: its first name on its own
        for word in _WORD.findall(value):
            readings = _first_names(word)
            nominative = {reading for reading in readings if reading[0][1] == "nom"}
            for (gender, _), lemma in nominative or readings:
                decline = decline_masculine if gender == "m" else decline_feminine
                forms += [lemma, *decline(lemma.lower())]
    for word in _WORD.findall(base_form(value, "PERSON")):  # "Panie Janku" is Jan Kowalski
        readings = _first_names(word)
        nominative = {reading for reading in readings if reading[0][1] == "nom"}
        for (gender, _), lemma in nominative or readings:
            forms += short_forms(lemma, gender)
    return frozenset(_plain(word) for form in forms for word in _WORD.findall(form))


#: Day, month and year; the year as written, "85" or "1985".
_Date = tuple[int, int, str]


def _date(value: str) -> _Date | None:
    """Read a written date: "12.03.1985", "1985-03-12", "12 marca 1985", "March 12, 1985"."""
    numbers = re.findall(r"\d+", value)
    if len(numbers) == 2:
        months = [
            _MONTHS.get(word) or _MONTHS.get(word[:3]) for word in _WORD.findall(_plain(value))
        ]
        month = next((number for number in months if number), None)
        return None if month is None else (int(numbers[0]), month, numbers[1])
    if len(numbers) != 3:
        return None
    if len(numbers[0]) == 4:
        numbers.reverse()
    return int(numbers[0]), int(numbers[1]), numbers[2]


def _same_date(one: _Date | None, other: _Date | None) -> bool:
    if one is None or other is None or one[:2] != other[:2]:
        return False
    short = min(len(one[2]), len(other[2]))
    return one[2][-short:] == other[2][-short:]


def forget() -> None:
    """Drop the cases worked out for the latest people, and the people with them."""
    _forms.cache_clear()
    _words_of.cache_clear()


@dataclass
class SweepReport:
    """Findings from one sweep of a restored answer.

    Attributes:
        unknown_tokens: the tokens left in the answer: invented ones, and known ones the model
            wrote so that nothing restored them, ``<osoba_1>``. They hold no value.
        new_spans: the personal data of the answer that the conversation did not hold.
    """

    unknown_tokens: list[str] = field(default_factory=list)
    new_spans: list[Span] = field(default_factory=list)

    @property
    def is_clean(self) -> bool:
        """True when the answer contained neither invented tokens nor new personal data."""
        return not self.unknown_tokens and not self.new_spans


def sweep(
    restored_text: str,
    mapping: Mapping[str, str],
    guards: Iterable[Guard],
    enabled: Set[str],
    allowlist: Allowlist | Iterable[str] | None = None,
    *,
    institutions: Institutions = "readable",
) -> SweepReport:
    """Scan a restored answer for invented tokens and personal data that was not in the mapping.

    Names on the `allowlist` are not reported: an answer about a campaign on Facebook is expected
    to say "Facebook". Neither are the names of courts and offices that `institutions` leaves
    readable: a letter to "Sąd Rejonowy" names the court it goes to. A town in one is reported as
    stage 1 would mask it, so with "readable" an answer that moves the case to another court's
    town is flagged.

    A detection counts as new only when some letter or digit of it lies outside every known value
    and every token in the answer. Comparing whole strings reported the conversation's own data as
    new whenever a guard read it with a trailing full stop, read part of it, or read two known
    values as one name.

    A known value counts as known exactly as written; only a name — a person, an organisation or a
    place — also counts with the letters Polish glues onto its right when they spell a case ending:
    a restored answer says "Jan Kowalskiego" where the mapping holds "Jan Kowalski", and the ending
    the token took on is not personal data the model invented. A letter glued onto any other kind of
    known value changes it ("ul. Długa 5a" is another building), so those stay reported. The
    extension never crosses digits and never reaches left, so a known number inside a longer one
    and a name that starts inside another ("Joanna" beside "Anna") are still new.

    A person also counts as known in every case the restore declines a name into: a token with a
    case gives "Janie Kowalski" or "Janem Kowalskim" where the mapping holds "Janowi Kowalskiemu",
    a stem that changes, which no glued ending spells. So does the person's surname alone, in
    every case, as a surname's token gives it: "Kowalskiego" for ``<OSOBA_1:nazwisko:dopełniacz>``.

    So is a value written otherwise than the mapping writes it: the first name alone, "Panie
    Janie", or its short form, "Panie Janku", an initial, "J. Kowalski", or the two in the other
    order, where every word is one person's; a phone number without its +48, an account without
    its PL; a birth date as "12 marca 1985" or "1985-03-12". A value of the conversation is never
    news here, also where the model wrote it without its token: :func:`~polanon.leaked_tokens`
    tells that, run on the answer before it is restored.

    The answer is read the way :func:`~polanon.anonymize` reads a text: a PESEL with a zero-width
    space in it is still a PESEL, and a known name spelled in capitals or with a no-break space is
    still known.

    Raises:
        TypeError: for a whole result in place of its text or its mapping, and for guards that are
            not a list of guards.
        ValueError: for an entity type none of the guards finds and an `institutions` that is none
            of the three: the answer would look clean because nothing was looked for.
    """
    check_text(restored_text)
    check_mapping(mapping, required=True)
    check_institutions(institutions)
    guards = guard_list(guards)
    if guards:  # with none, only the tokens are checked, whatever the types
        own: frozenset[str] = frozenset()
        for guard in guards:
            own |= getattr(guard, "entity_types", frozenset())
        wanted = entity_types(enabled, own)
    else:
        wanted = set()
    allowlist = allowlist_of(allowlist)
    tokens = list(_TOKEN_RE.finditer(restored_text))
    unknown = unknown_tokens(restored_text, mapping)
    view = detection_view(restored_text)
    known = [(value, token) for token, value in mapping.items() if value != token]
    known += _declined_people(known, restored_text)
    covered = bytearray(len(restored_text))
    haystack = Haystack.of(restored_text, view)
    ranges = [match.span() for match in tokens]
    ranges += known_value_ranges(restored_text, haystack, known)
    names = [(value, token) for value, token in known if held_type(token) in _DECLINED_TYPES]
    ranges += [
        (end, _glued_end(restored_text, end))
        for _, end in known_value_ranges(restored_text, haystack, names)
    ]
    for start, end in ranges:
        covered[start:end] = b"\x01" * (end - start)
    detected = detect(restored_text, view, wanted, guards)
    if allowlist is not None:
        detected = allowlist.drop_allowed(detected, restored_text)
    detected = without_institutions(detected, restored_text, view, institutions, wanted)
    new_spans = [
        span
        for span in merge_spans(detected, restored_text)
        if any(
            restored_text[index].isalnum() and not covered[index]
            for index in range(span.start, span.end)
        )
    ]
    if new_spans:
        conversation = _Conversation(mapping)
        new_spans = [
            span
            for span in new_spans
            if not conversation.holds(
                as_read(restored_text[span.start : span.end]), span.entity_type
            )
        ]
    return SweepReport(unknown_tokens=unknown, new_spans=new_spans)
