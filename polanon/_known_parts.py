"""The parts of a masked value that give the same thing away on their own.

A surname is the person: once "Jan Kowalski" is masked, "Kowalski" further down the text is the
same man, and it went out in the clear, because no rule reads a lone surname as a name. So is the
surname in the nominative after the name was masked in another case: "Lis" and "Lisowi" after
"Grzegorzem Lisem". A handle is the account: once "github.com/jkowalski" is masked, "jkowalski" in
a JSON field, after "@" or in "jkowalski.github.io" is the same account. The pipeline treats such
a part as a known value of the same type, so it is masked wherever it stands, by the rules every
known value follows. "12 i 14 maja 1985", masked as one birth date, is two: "12 maja 1985" as well.

The cases of a surname that do not begin with it and that its stem gives, "Wróbla" after "Paweł
Wróbel", "Koziołowi" after "Adam Kozieł", "Dudzie" after "Anna Duda", and "Kozieł" after "Adama
Kozieła", are its forms, and so is the plural that names the family, "Wróblów". They are declined,
not read, and many are ordinary words too ("Wody", "Zimą", "Górze"), so they are masked as whole
words and only where a capital tells a name; see
:func:`polanon.guards.names_pl.capital_tells_a_name`. At the start of a sentence, where every word
has a capital, a form is masked in a case a sentence may open with: "Wróbla nie było", "Dudzie
wysłałem ofertę". The goat "Kozła" opening a sentence goes as Kozieł's genitive, as the season
"Zima" went as the surname: a word the model does not read costs less than a surname it does.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from functools import lru_cache

from polanon import _inflection
from polanon._canonical import base_form
from polanon._matching import skeleton
from polanon._view import as_read
from polanon.allowlist import WELL_KNOWN_NAMES
from polanon.guards.names_pl import (
    NAME_FORMS,
    OPENING_CASES,
    declined_surname_nominatives,
    family_forms,
    fold,
    forget_forms,
    login_name_parts,
    person_family_forms,
    person_name_forms,
    person_name_parts,
    surname_forms,
)
from polanon.guards.recognizers_pl import dates_of_one_value, profile_handle

#: A handle shorter than this is not masked on its own: "jk" or "ab" stand for nobody in prose.
MIN_HANDLE_LENGTH = 4

#: The platforms and brands of the allowlist as handles. "github.com/microsoft/vscode" links to a
#: project, and masking "Microsoft" in every sentence after it hides nobody.
_WELL_KNOWN_HANDLES = frozenset(fold(name).replace(" ", "") for name in WELL_KNOWN_NAMES)


def known_parts(value: str, entity_type: str, *, trusted: bool) -> list[str]:
    """Return the parts of a masked value to mask wherever they appear, under the value's type.

    Args:
        value: the masked value, as written.
        entity_type: its type.
        trusted: whether the detection stands on its own, such as a rule's, a list's or the
            caller's, rather than a language model's guess. A model that reads "Google Ads" as a
            person would otherwise mask "Ads" in every sentence after it, so a name it found gives
            its surname only next to a first name the name guard knows.
    """
    return list(_parts_and_forms(value, entity_type, trusted)[0])


def known_forms(value: str, entity_type: str, *, trusted: bool) -> list[str]:
    """Return the forms of a person's surname, to mask where they read as a name.

    See :func:`known_parts` for the arguments, and the module for what a form is. A store of
    tokens keeps none of them: it finds a surname's cases by declining what it holds.
    """
    return list(_parts_and_forms(value, entity_type, trusted)[1])


def form_keys(
    value: str, entity_type: str, *, trusted: bool
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return a person's surname in the forms the search reads: anywhere, and opening a sentence.

    The first are those of :func:`known_forms`. The second are the ones of them in the cases a
    sentence may open with, :data:`~polanon.guards.names_pl.OPENING_CASES`, and the surname
    declined with the first name where the rules read the name for sure: "Stępnia" of
    "Jan Stępień", which no stem gives.

    Each is read as :func:`~polanon._matching.skeleton` reads it, once per value: every text of a
    call reads the forms of every value of the mapping, and reading them again for each text made a
    turn of 120 notes 9% slower once the forms that open a sentence came with them.
    """
    return _form_keys(value, entity_type, trusted)


#: How many values the parts stay worked out for: every text of a call reads the parts of every
#: value of the mapping, and working out a name's nominative for each of them took longer than
#: the rest of the masking of a short text.
_PARTED_VALUES = 65_536


@lru_cache(maxsize=_PARTED_VALUES)
def _form_keys(
    value: str, entity_type: str, trusted: bool
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    _, forms, opening = _parts_and_forms(value, entity_type, trusted)
    return tuple(map(skeleton, forms)), tuple(map(skeleton, opening))


@lru_cache(maxsize=_PARTED_VALUES)
def _parts_and_forms(
    value: str, entity_type: str, trusted: bool
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    if entity_type == "PERSON":
        needs_first_name = not trusted
        parts = person_name_parts(value, needs_first_name=needs_first_name)
        forms = person_name_forms(value, needs_first_name=needs_first_name)
        opening = person_name_forms(value, needs_first_name=needs_first_name, cases=OPENING_CASES)
        # A name first masked in another case gives its surname in that case; the nominative,
        # where the rules read it for sure, gives the surname as it stands on its own.
        nominative = base_form(value, entity_type)
        if nominative != value.strip():
            parts += person_name_parts(nominative, needs_first_name=needs_first_name)
            forms += person_name_forms(nominative, needs_first_name=needs_first_name)
            opening += person_name_forms(
                nominative, needs_first_name=needs_first_name, cases=OPENING_CASES
            )
        elif parts:
            # Where they cannot, a first name in no nominative tells the surname's case, and the
            # nominatives it may have are forms with their cases: "Kozieł", "Kozioł" and
            # "Koziołowi" after "Adama Kozieła".
            for surname in declined_surname_nominatives(value):
                forms += [surname, *surname_forms(surname), *family_forms(surname)]
                opening += [surname, *surname_forms(surname, OPENING_CASES)]
                opening += family_forms(surname, opening=True)
        forms += person_family_forms(nominative, needs_first_name=needs_first_name)
        opening += person_family_forms(nominative, needs_first_name=needs_first_name, opening=True)
        opening += _declined_surname(value, parts)
        parts = list(dict.fromkeys(parts)) or login_name_parts(value)
        return (
            tuple(parts),
            tuple(form for form in dict.fromkeys(forms) if form not in parts),
            tuple(form for form in dict.fromkeys(opening) if form not in parts),
        )
    if entity_type == "LINK":
        handle = profile_handle(value)
        if (
            handle is not None
            and len(handle) >= MIN_HANDLE_LENGTH
            and any(char.isalpha() for char in handle)
            and fold(handle).replace("-", "") not in _WELL_KNOWN_HANDLES
        ):
            return (handle,), (), ()
    if entity_type == "BIRTH_DATE":
        return tuple(dates_of_one_value(value)), (), ()
    return _shorter_numbers(value, entity_type), (), ()


#: A Polish phone number with its country code, and a Polish IBAN or NIP with its "PL".
_WITH_COUNTRY_CODE = re.compile(r"\(?(?:\+|00)?48\)?(?=(?:\D{0,3}\d){9}\D*$)")
_WITH_COUNTRY = re.compile(r"(?i)PL(?=(?:(?:[\s-]?\d){26}|(?:[\s-]?\d){10})$)")


def _shorter_numbers(value: str, entity_type: str) -> tuple[str, ...]:
    """Return a number as it is also written: without its +48 or PL, a PESEL without its zeros.

    "601-234-567" and "601.234.567" are the phone masked as "+48 601 234 567". The guards read it
    on their own, and the last check before a call, which runs none, told nothing of it.
    """
    read = as_read(value).strip()
    if entity_type == "PHONE":
        code = _WITH_COUNTRY_CODE.match(read)
        digits = re.sub(r"\D", "", read if code is None else read[code.end() :])
        # With dots and slashes too, which the search takes out no more than any other mark, only
        # spaces and hyphens.
        groups = (digits[:3], digits[3:6], digits[6:])
        return (digits, ".".join(groups), "/".join(groups)) if len(digits) == 9 else ()
    elif entity_type in ("IBAN", "NIP"):
        without = _WITH_COUNTRY.match(read)
    elif entity_type == "PESEL":
        digits = re.sub(r"\D", "", read)
        shorter = digits.lstrip("0")
        return (shorter,) if len(digits) == 11 and 8 <= len(shorter) <= 10 else ()
    else:
        return ()
    if without is None:
        return ()
    # Its digits alone: the search takes the spaces and hyphens between digits out of the text.
    return (re.sub(r"\D", "", read[without.end() :]),)


def _declined_surname(value: str, parts: list[str]) -> list[str]:
    """Return a person's surname declined with the first name, in the cases a sentence opens with.

    Only where the rules read the name for sure and the surname is one of its parts: the
    declension reads "Jan Marek" as a first name and a surname, the guard as two first names,
    and "Marka" opening a sentence is a brand as often. A case that begins with the surname,
    "Kowalskiemu", is the surname's to mask, as a part.
    """
    forms = _inflection.surname_forms(value)
    if not forms or forms[0][1] not in parts:
        return []
    surname = forms[0][1].lower()
    return [
        form
        for case_name, form in forms[1:]
        if case_name is not None
        and _inflection.case_of(case_name) in OPENING_CASES
        and not form.lower().startswith(surname)
    ]


def forget() -> None:
    """Drop the parts worked out for the latest values, and the values with them."""
    _parts_and_forms.cache_clear()
    _form_keys.cache_clear()
    forget_forms()


def person_parts(value: str, entity_type: str) -> list[str]:
    """Return the parts of a value of another type that name a person, to mask as ``PERSON``.

    An e-mail address whose local part is a login written from a name, "anna.kowalczyk@...",
    names Anna Kowalczyk: the address was masked whole, and the login and the surname went out
    further down the text, next to her token. Its surname joins the known values, so the surname
    written as a name and the logins made of it are masked as well.
    """
    if entity_type != "EMAIL" or "@" not in value:
        return []
    return login_name_parts(value.split("@", 1)[0].lower())


#: A surname shorter than this gives no login glued to an initial or digits: "nowakowie" or
#: "kotek" are ordinary words.
MIN_LOGIN_SURNAME = 6
#: With a dot, "_" or "-" between them, a shorter surname gives a login too: "nowak_j", "j.nowak".
MIN_SEPARATED_LOGIN_SURNAME = 5
_SEPARATORS = (".", "_", "-")

#: A word written as a login or a handle is: small letters and digits, with dots, "_" or "-".
_LOGIN = re.compile(r"(?<![\w.-])[a-z0-9ąćęłńóśźż][a-z0-9ąćęłńóśźż._-]*[a-z0-9ąćęłńóśźż](?![\w-])")
#: What a login adds to a surname: an initial or two before it, then maybe a dot, "_" or "-", or a
#: whole first name and one of those; after it, maybe one of those and then an initial or two or a
#: whole first name, then maybe digits. Letters glued straight on are left out: "malinowskie" may be
#: an adjective as much as a login.
_LOGIN_BEFORE = re.compile(r"(?:[a-z]{1,2}[._-]?)?")
_LOGIN_AFTER = re.compile(r"(?:[._-][a-z]{1,2})?\d*")
_NO_LETTER = re.compile(r"[^a-z]")


def login_surname(value: str) -> str | None:
    """Return a surname as :func:`logins_of` looks it up, or None for what gives no login."""
    return fold(value.lower()) if _gives_logins(value) else None


def logins_of(text: str, surnames: Mapping[str, tuple[int, str]]) -> list[tuple[str, str]]:
    """Return the words of `text` that are logins made of a known person's surname, and whose.

    A backup's settings an agent read held "user.name=Tomasz Malinowski" and the directory
    "/home/tmalinowski": the surname was masked, the login made of it went out. A word in
    lowercase that is a known surname of six letters or more with an initial, a dot, "_", "-" or
    digits around it, "tmalinowski", "t.malinowski", "malinowski85", is the person too, and so is
    one of five letters with a dot, "_" or "-": "nowak_j". A whole first name may stand on either
    side of such a mark: "tomasz.malinowski", "malinowski.tomasz". The surname alone in
    lowercase is left as it is, since Zima, Kot or Wilk are ordinary words.

    Args:
        text: the text being masked.
        surnames: a surname as :func:`login_surname` gives it -> its place and its owner, such as
            the person's token. Of two people a login may be made of, the first is its owner.
    """
    if not surnames:
        return []
    found: list[tuple[str, str]] = []
    for match in _LOGIN.finditer(text):
        word = fold(match[0])
        # The surnames a word may be made of are looked up: trying every known surname on every
        # word took seconds in a list of 2000 people.
        owners = [
            surnames[surname]
            for surname in _surnames_in_login(word)
            if surname in surnames and _made_of(word, surname)
        ]
        if owners:
            found.append((match[0], min(owners)[1]))
    return found


def surnames_of(people: Mapping[str, str]) -> dict[str, tuple[int, str]]:
    """Return what :func:`logins_of` looks surnames up in: a person's name or part -> its owner."""
    surnames: dict[str, tuple[int, str]] = {}
    for place, (name, owner) in enumerate(people.items()):
        surname = login_surname(name)
        if surname is not None:
            surnames.setdefault(surname, (place, owner))
    return surnames


def _surnames_in_login(word: str) -> list[str]:
    """Return every part of a folded word that :func:`_made_of` may take for its surname.

    By :data:`_LOGIN_BEFORE` and :data:`_LOGIN_AFTER` it ends where a run of letters does, and
    begins with the first run, after one or two letters of it, or with the second one.
    """
    first, *others = _NO_LETTER.split(word, maxsplit=2)
    return [first, first[1:], first[2:], *others[:1]]


def _gives_logins(value: str) -> bool:
    return value.isalpha() and len(value) >= MIN_SEPARATED_LOGIN_SURNAME


def _made_of(word: str, surname: str) -> bool:
    """Whether a login is a surname with an initial, a separator or digits; both folded."""
    at = word.find(surname)
    if at < 0:
        return False
    before, after = word[:at], word[at + len(surname) :]
    separated = before.endswith(_SEPARATORS) or after.startswith(_SEPARATORS)
    if len(surname) < MIN_LOGIN_SURNAME and not separated:
        return False
    named = before[-1:] in _SEPARATORS and before[:-1] in NAME_FORMS  # "jan.wichrowski"
    # "wichrowski.jan", "wichrowski_jan85"
    then_named = after[:1] in _SEPARATORS and after[1:].rstrip("0123456789") in NAME_FORMS
    return (
        bool(before or after)
        and (named or _LOGIN_BEFORE.fullmatch(before) is not None)
        and (then_named or _LOGIN_AFTER.fullmatch(after) is not None)
    )
