"""A person's name in the grammatical case a model asks for, as in ``<OSOBA_1:wołacz>``.

A token stands for a value as the text wrote it: ``<OSOBA_1>`` is "Jana Kowalskiego" when the text
said "wniosek Jana Kowalskiego". The model puts the token in a sentence of its own, where another
case may be needed, so it may write the case after a colon, and the name is declined: "Szanowny
Panie <OSOBA_1:wołacz>" comes back as "Szanowny Panie Janie Kowalski".

Only a name the rules read for sure is declined: one or two words, a first name from the lists
and a surname of a shape they know (Kowalski, Nowak, Bednarek, Mickiewicz, Duda), agreeing in
gender. Anything else, a surname alone that could be a man's or a woman's, a foreign name, a
company or a place, gives None, and the value comes back as written.

A person's surname written alone takes the person's token with "nazwisko" after it, and its case
if it needs one: "Kowalskiemu" after "Jan Kowalski" is ``<OSOBA_1:nazwisko:celownik>``. The
surname is declined with the first name beside it, which tells the gender: see :func:`surname`.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache
from types import MappingProxyType
from typing import NamedTuple

from polanon import _canonical as canonical
from polanon._matching import reading, token_keys
from polanon.guards import names_pl as names
from polanon.guards.names_pl import Tag

#: The Polish name of a case, as a model writes it after the colon, -> the case.
CASE_NAMES: dict[str, str] = {
    "mianownik": "nom",
    "dopełniacz": "gen",
    "celownik": "dat",
    "biernik": "acc",
    "narzędnik": "ins",
    "miejscownik": "loc",
    "wołacz": "voc",
}
_CASES = {names.fold(name): case for name, case in CASE_NAMES.items()}

#: The endings of a surname declined as an adjective, after the stem "Kowalsk".
_ADJECTIVE_ENDINGS = {
    "m": {"nom": "i", "gen": "iego", "dat": "iemu", "acc": "iego", "ins": "im", "loc": "im"},
    "f": {"nom": "a", "gen": "iej", "dat": "iej", "acc": "ą", "ins": "ą", "loc": "iej"},
}
_ADJECTIVE_ENDINGS["m"]["voc"] = "i"
_ADJECTIVE_ENDINGS["f"]["voc"] = "a"
_ADJECTIVE_NOMINATIVE = {"m": ("ski", "cki", "dzki"), "f": ("ska", "cka", "dzka")}
_A_SURNAMES = frozenset(names.fold(name) for name in names._A_SURNAMES)
_POLISH_LETTERS = frozenset("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ")


def case_of(name: str) -> str | None:
    """Return the case a model named after a token's colon, or None for no case Polish has."""
    return _CASES.get(names.fold(name.strip()))


def inflected(value: str, entity_type: str, case_name: str) -> str | None:
    """Return a person's `value` declined into the case `case_name` names, or None.

    Args:
        value: the value a token stands for, as the text wrote it.
        entity_type: its type; only ``PERSON`` is declined.
        case_name: the case in Polish, such as "wołacz", in any letter case and with or without
            Polish letters.

    Returns:
        The name in that case, written as the value was: in capitals, in lowercase or without
        Polish letters. None when the case is no case or the name cannot be declined for sure.
    """
    case = case_of(case_name)
    if entity_type != "PERSON" or case is None:
        return None
    name = _name(value)
    if name is None:
        return None
    words = _declined_words(name, case)
    return None if words is None else " ".join([*name.titles, *words])


def surname(value: str, case_name: str | None = None) -> str | None:
    """Return the surname of a person's `value`, as the value writes it or declined, or None.

    It is what a token with "nazwisko" stands for: "Kowalski" of "Jan Kowalski" for
    ``<OSOBA_1:nazwisko>``, "Kowalskiemu" for ``<OSOBA_1:nazwisko:celownik>``. The name is read as
    :func:`inflected` reads it, so its first name tells the gender: a woman's "Nowak" stays
    "Nowak" in every case, a man's is "Nowakowi" in the dative.

    Args:
        value: the value a person's token stands for, as the text wrote it.
        case_name: the case in Polish, as :func:`inflected` takes it, or None for the surname as
            the value writes it: "Wróblewską" of "Zofią Wróblewską".

    Returns:
        The surname, written as the value writes it. None when the name cannot be read for sure,
        holds no surname, or the case is no case.
    """
    case = None if case_name is None else case_of(case_name)
    if case_name is not None and case is None:
        return None
    name = _name(value)
    if name is None or "surname" not in name.kinds:
        return None
    words = name.words if case is None else _declined_words(name, case)
    return None if words is None else _surname_in(words, name.kinds)


#: How many people's surnames stay declined: every text of a call is masked against the whole
#: mapping, and each person of it is declined for every surname written alone.
_DECLINED_PEOPLE = 4096


@lru_cache(maxsize=_DECLINED_PEOPLE)
def surname_forms(value: str) -> tuple[tuple[str | None, str], ...]:
    """Return the surname of a person named with a first name, as written and in every case.

    Each form comes with the Polish name of its case, None first for the surname as the value
    writes it: ``(None, "Kowalski"), ("mianownik", "Kowalski"), ("dopełniacz", "Kowalskiego")``.
    A value the rules do not read for sure as a first name and a surname gives none.
    """
    name = _name(value)
    if name is None or set(name.kinds) != {"first", "surname"}:
        return ()
    forms: list[tuple[str | None, str]] = [(None, _surname_in(name.words, name.kinds))]
    for case_name, case in CASE_NAMES.items():
        words = _declined_words(name, case)
        if words is not None:
            forms.append((case_name, _surname_in(words, name.kinds)))
    return tuple(forms)


def _surname_in(words: list[str], kinds: list[str]) -> str:
    return " ".join(word for word, kind in zip(words, kinds, strict=True) if kind == "surname")


@lru_cache(maxsize=_DECLINED_PEOPLE)
def surname_cases(value: str) -> Mapping[tuple[str, str], tuple[str | None, ...]]:
    """Return the cases of the surname of a person named `value`, by the keys of its forms.

    The keys are :func:`~polanon._matching.token_keys`, which make two spellings of a value one,
    so "KOWALSKIEMU" is found where "Kowalskiemu" is. A form that is several cases, "Wróblewskiej",
    has them all, in the order of :func:`surname_forms`.
    """
    cases: dict[tuple[str, str], list[str | None]] = {}
    for case_name, form in surname_forms(value):
        for key in token_keys(form, "PERSON"):
            found = cases.setdefault(key, [])
            if case_name not in found:
                found.append(case_name)
    return MappingProxyType({key: tuple(found) for key, found in cases.items()})


def forget() -> None:
    """Drop the surnames declined for the latest people, and the people with them."""
    surname_forms.cache_clear()
    surname_cases.cache_clear()
    _declined.cache_clear()
    _name.cache_clear()


class _Name(NamedTuple):
    """A person's name as the rules read it: its titles, words, their kinds and nominatives."""

    titles: list[str]
    words: list[str]
    #: "first" or "surname", for each of `words`.
    kinds: list[str]
    gender: str
    lemmas: list[str]
    #: Whether the value is written without Polish letters, as its declined forms are then.
    plain: bool


#: How many names stay read: a person's is asked for one case after another.
_READ_NAMES = 8
#: How many words stay declined, for the same reason.
_LATEST = 64


@lru_cache(maxsize=_READ_NAMES)
def _name(value: str) -> _Name | None:
    """Read a person's `value` for declining, or None when the rules cannot read it for sure."""
    words = reading(value).split(" ")
    titles: list[str] = []
    while len(words) > 1 and canonical._is_title(words[0]):
        if names.fold(words[0].rstrip(".")) not in names._ABBREVIATIONS:
            return None  # "pana" would need declining along with the name
        titles.append(words.pop(0))
    reading_of = _reading(words)
    if reading_of is None:
        return None
    gender, lemmas, kinds = reading_of
    plain = not any(letter in _POLISH_LETTERS for letter in value)
    return _Name(titles, words, kinds, gender, lemmas, plain)


def _declined_words(name: _Name, case: str) -> list[str] | None:
    """Return the words of a name declined into `case`, each written as the value wrote it."""
    forms = [
        _declined(lemma, kind, name.gender).get(case)
        for lemma, kind in zip(name.lemmas, name.kinds, strict=True)
    ]
    declined = [form for form in forms if form is not None]
    if len(declined) < len(forms):
        return None
    if name.plain and any(letter in _POLISH_LETTERS for lemma in name.lemmas for letter in lemma):
        declined = [form.translate(canonical._PLAIN) for form in declined]
    return [_written_like(form, word) for form, word in zip(declined, name.words, strict=True)]


def _reading(words: list[str]) -> tuple[str, list[str], list[str]] | None:
    """Return the one gender, nominatives and kinds ("first", "surname") of a name, or None."""
    if len(words) == 1:
        found = {(tag[0], lemma, "first") for tag, lemma in _first_names(words[0])}
        found |= {(tag[0], lemma, "surname") for tag, lemma in _surnames(words[0])}
        if len(found) != 1:
            return None
        gender, lemma, kind = found.pop()
        return gender, [lemma], [kind]
    if len(words) != 2:
        return None
    readings = set()
    for first, last, kinds in ((0, 1, ("first", "surname")), (1, 0, ("surname", "first"))):
        first_names = _by_tag(_first_names(words[first]))
        if not first_names:
            continue
        surnames = _by_tag(_surnames(words[last]))
        for tag in first_names.keys() & surnames.keys():
            for first_name in first_names[tag]:
                for surname in surnames[tag]:
                    lemmas = (first_name, surname) if first == 0 else (surname, first_name)
                    readings.add((tag[0], lemmas, kinds))
    if len(readings) != 1:
        return None
    gender, lemmas, kinds = readings.pop()
    return gender, list(lemmas), list(kinds)


def _first_names(word: str) -> set[tuple[Tag, str]]:
    """Readings of a word as a listed first name, each with its nominative as the list spells it."""
    if "-" in word:
        return set()
    return set(canonical._FIRST_NAMES().get(names.fold(word), ()))


def _surnames(word: str) -> set[tuple[Tag, str]]:
    """Readings of a word as a surname, each with its nominative, parts of a double one joined."""
    return {(tag, lemma) for tag, lemmas in canonical._surname(word).items() for lemma in lemmas}


def _by_tag(readings: set[tuple[Tag, str]]) -> dict[Tag, set[str]]:
    table: dict[Tag, set[str]] = {}
    for tag, lemma in readings:
        table.setdefault(tag, set()).add(lemma)
    return table


@lru_cache(maxsize=_LATEST)
def _declined(lemma: str, kind: str, gender: str) -> Mapping[str, str]:
    """Return one name in the nominative, `lemma`, in each case that has a form."""
    if kind == "first":
        decline = names.decline_masculine if gender == "m" else names.decline_feminine
        return _by_case(decline(lemma.lower()))
    parts = [_surname_part(part, gender) for part in lemma.split("-")]
    if len(parts) == 1:
        return parts[0]
    return {
        case: "-".join(part[case] for part in parts)
        for case in names.CASES
        if all(case in part for part in parts)
    }


def _surname_part(lemma: str, gender: str) -> dict[str, str]:
    key = names.fold(lemma)
    if key.endswith(_ADJECTIVE_NOMINATIVE[gender]):
        stem = lemma[:-1].lower()
        return {case: stem + ending for case, ending in _ADJECTIVE_ENDINGS[gender].items()}
    if key in _A_SURNAMES:
        return _by_case(names.decline_feminine(lemma.lower()))
    if gender == "f":
        # "Anna Nowak": a woman's surname of this shape does not change.
        return dict.fromkeys(names.CASES, lemma.lower())
    return _by_case(names.decline_masculine(lemma.lower()))


def _by_case(forms: dict[str, set[str]]) -> dict[str, str]:
    """The form of a declension table in each case: the shortest, then the first, of several."""
    found: dict[str, str] = {}
    for form in sorted(forms, key=lambda form: (len(form), form)):
        for case in forms[form]:
            found.setdefault(case, form)
    return found


def _written_like(form: str, written: str) -> str:
    """Write a declined name the way the value wrote it: capitals, lowercase, or capitalised."""
    if written.isupper():
        return form.upper()
    if written.islower():
        return form.lower()
    return "-".join(part[:1].upper() + part[1:] for part in form.split("-"))
