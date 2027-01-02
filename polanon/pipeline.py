"""Anonymization pipeline: stage 1 guards -> stage 2 judge -> stable tokens + mapping.

Stage 1 runs deterministic, local detectors and replaces every detected span with a stable token.
Stage 2 asks an LLM judge to review the *already masked* text and flag anything that still
identifies a person or an organisation (context, job titles, rare surnames the guards missed).

Token stability is the contract that makes multi-turn conversations work: within one conversation
the same original value always maps to the same token, a token is never reused for another value,
and every occurrence of a known value is masked — not only the one a guard happened to recognise.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import re
from bisect import bisect_right
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from types import MappingProxyType
from typing import Any, TypeVar

from polanon._canonical import canonical
from polanon._company_names import CompanyNames, company_name
from polanon._detection import detect
from polanon._inflection import (
    CASE_NAMES,
    case_of,
    inflected,
    surname_cases,
    surname_forms,
)
from polanon._known_parts import (
    form_keys,
    known_parts,
    login_surname,
    logins_of,
    person_parts,
    surnames_of,
)
from polanon._matching import (
    CASED_TOKEN_RE,
    TOKEN_RE,
    Haystack,
    Needle,
    NeedleIndex,
    Ranges,
    _needle,
    base_token,
    folds,
    form_matches,
    held_type,
    longest_first,
    needles,
    payloads_placed,
    place_known_values,
    place_needles,
    reading,
    skeleton,
    surname_holder,
    token_keys,
    type_of,
    value_keys,
)
from polanon._quotes import unquoted
from polanon._view import View, detection_view
from polanon.allowlist import Allowlist
from polanon.guards.base import Guard
from polanon.guards.names_pl import (
    capital_opens_a_sentence,
    capital_tells_a_name,
    reads_as_a_name,
)
from polanon.guards.recognizers_pl import LABELLED_KRS
from polanon.institutions import Institutions, towns_of_places, without_institutions
from polanon.judge.base import Judge, JudgeError, JudgeFinding
from polanon.judge.parsing import MIN_FINDING_CHARS
from polanon.policy import COMPANY_NAME, ENTITY_TYPES, LABEL_TO_ENTITY, SURNAME, token_for
from polanon.pseudonyms import Pseudonyms, owner_lookup
from polanon.types import (
    ADDED_SOURCE,
    AnonymizationResult,
    JudgeFallback,
    Span,
    _trim,
    check_mapping,
    check_text,
    merge_spans,
)

logger = logging.getLogger(__name__)

#: A token's number longer than this is not counted from: it may be an identifier somebody typed,
#: and a stable token's number is longer.
_COUNTED_DIGITS = 6


class _TokenAllocator:
    """Assigns stable tokens, reusing the ones already known for a conversation.

    A value keeps one token whatever type a guard gives it next time: "WA 12345" read as a
    postcode in one sentence and as a registration in the next would otherwise reach the model as
    two different things. It also keeps one token however it is spelled: "Jan Kowalski", "JAN
    KOWALSKI" and the same name with a no-break space are one person, and the mapping keeps the
    spelling seen first.

    Token-shaped text the caller wrote is never handed out again, so a template's literal
    "<PESEL_1>" cannot collide with a real PESEL and turn into it on restore. Such a token joins the
    mapping as standing for itself, which carries the reservation into the next turn with the
    mapping the caller already passes along. With numbered tokens, numbers longer than six digits
    do not advance the counter, but allocation still skips every token already in the mapping.

    With `pseudonyms`, a new value's token is computed rather than counted, so it is the same in
    every document and process. One that another value of the mapping already holds is lengthened
    past it. Token-shaped text equal to it is the value's own token written back, and takes the
    value: a placeholder numbered by hand never has twelve digits that match an HMAC.

    Without them, a person named in another case than the form the mapping keeps takes that
    form's token with the case after a colon: "Janowi Kowalskiemu" after "Jan Kowalski" is
    ``<OSOBA_1:celownik>``. The model sees one person, not two, and restoring declines the name
    back. A case is written only where declining the kept form gives exactly the text's spelling,
    so restoring the masked text gives the text back; any other form keeps a token of its own. A
    stable token carries no case, since it is what an index searches for.

    A person first named in another case is kept in the nominative, and that first form takes the
    case as the later ones do: "wniosek Jana Kowalskiego" is ``<OSOBA_1:dopełniacz>`` and the
    mapping keeps "Jan Kowalski". Before, the mapping kept the form seen first, and a model that
    wrote ``<OSOBA_1>`` in a field or under a letter got the genitive there. See
    :meth:`_base_form` for the names that are still kept as the text wrote them.

    A person's surname written alone, "Kowalskiemu" after "Jan Kowalski", takes the person's token
    with "nazwisko" and the surname's case: ``<OSOBA_1:nazwisko:celownik>``, or
    ``<OSOBA_1:nazwisko>`` for the surname as the kept form writes it. Before, it went out as a
    second person. It is told whose surname it is by the one person of the conversation whose
    surname, declined as the first name beside it tells, gives the word: "Nowakowi" is Jan Nowak's,
    never Anna Nowak's, and a surname that two people's names give keeps a token of its own, as
    does one the rules cannot decline. That is worked out again wherever the surname is masked, so
    once a second person with the surname joins the conversation, the surname is nobody's in
    particular from then on and takes a token of its own. The surname joins the mapping under its
    person's token, as the text wrote it, so it is masked wherever it appears later, as any value
    is, and restoring gives it back exactly. A person the text names further on, after the
    surname, is given the next number at the surname, so the numbers still follow the reading
    order.

    A company's name without its legal form, "Zielony Dom" beside "Zielony Dom sp. z o.o.", takes
    the company's token with "nazwa" in the same way, ``<FIRMA_1:nazwa>``; see :meth:`_company`.
    """

    def __init__(
        self,
        existing_mapping: dict[str, str],
        reserved: Iterable[str] = (),
        pseudonyms: Pseudonyms | None = None,
    ) -> None:
        self._mapping: dict[str, str] = dict(existing_mapping)
        self._held = _Held()
        #: The people the text being masked names, before all of them have tokens.
        self._expected: list[str] = []
        #: A key of a surname's form -> the people of `_held.persons`, by place, and of `_expected`
        #: whose surname gives it. Filled in at the first surname written alone, see `_surname`.
        self._by_surname: dict[tuple[str, str], list[int]] = {}
        self._indexed = 0
        self._expected_by_surname: dict[tuple[str, str], list[int]] | None = None
        #: The companies the text names, by their bare name as `_Held.companies` has them.
        self._expected_companies: dict[str, list[str]] = {}
        self._pseudonyms = pseudonyms
        self._taken = (
            None if pseudonyms is None else owner_lookup(pseudonyms, self._mapping, type_of)
        )
        for token in reserved:
            self._mapping.setdefault(token, token)
        self._has_read_the_mapping = False

    def _read_the_mapping(self) -> None:
        """Learn the values and the numbers the conversation holds, before the first allocation.

        Most messages of a long conversation hold nothing to mask, and read it for nothing.
        """
        if self._has_read_the_mapping:
            return
        self._has_read_the_mapping = True
        self._held = _held_by(self._mapping)

    def allocate(self, value: str, entity_type: str) -> str:
        """Return the token for `value`, creating one if this value has not been seen yet.

        Any key the value shares with a value seen before means the same value: an identifier
        written once with its groups apart and once together keeps one token.
        """
        self._read_the_mapping()
        keys = token_keys(value, entity_type)
        company = self._company(value, entity_type, keys)
        if company is not None:
            self._mapping.setdefault(company, value)
            return company
        for key in keys:
            known = self._held.by_value.get(key)
            if known is not None:
                return self._older(known, value, entity_type)
        surname = self._surname(value, entity_type, keys)
        if surname is not None:
            # Another spelling of the surname may hold the token already: the first one stays.
            self._mapping.setdefault(surname, value)
            return surname
        declined = self._declined(value, entity_type)
        if declined is not None:
            return declined
        if self._pseudonyms is not None and self._taken is not None:
            token = self._pseudonyms.allocate(value, entity_type, self._taken)
        else:
            label = ENTITY_TYPES.get(entity_type, entity_type)
            number = self._held.counters.get(label, 0) + 1
            token = token_for(entity_type, number)
            while token in self._mapping:
                number += 1
                token = token_for(entity_type, number)
            self._held.counters[label] = number
        base = self._base_form(value, entity_type)
        if base is not None:
            # The token stands for the person, so for the name's base form, and the text's own
            # form is that token with its case: the model then writes "<OSOBA_1>" where its
            # sentence needs the nominative, and gets it.
            kept, case_name = base
            for key in token_keys(kept, entity_type):
                self._held.by_value.setdefault(key, token)
            self._mapping[token] = kept
            self._held.know_person(token, kept)
            return f"{token[:-1]}:{case_name}>"
        for key in keys:
            self._held.by_value.setdefault(key, token)
        if self._mapping.get(token) == token:
            # The value's own stable token, written in the text before: it now stands for it.
            self._mapping[token] = value
        # Another spelling of the value may hold the token already: the first one written stays.
        self._mapping.setdefault(token, value)
        if self._pseudonyms is None and entity_type == "PERSON":
            self._held.know_person(token, self._mapping[token])
        if self._pseudonyms is None and entity_type == "ORG":
            self._held.know_company(token, self._mapping[token])
        return token

    def _base_form(self, value: str, entity_type: str) -> tuple[str, str] | None:
        """Return the nominative of a person first named in another case, and that case, or None.

        Only for a first name with a surname that the rules decline for sure, and only where
        declining the nominative gives exactly the text's spelling, so that restoring the masked
        text gives the text back. Any other name is kept as the text wrote it, as is one with a
        stable token. So is a name of one word: "Nino" reads as "Nina" called by name, and a
        token that gave "Nina" back would rename the person. So is a name in capitals or in
        lowercase: "Anna Nowak" further on would take the token of "ANNA NOWAK", the nominative
        of "ANNĄ NOWAK", and come back in capitals. So is one that only the vocative gives:
        "Dario Nowak" reads as "Daria Nowak" called by name, and may be a man called Dario.
        """
        if self._pseudonyms is not None or entity_type != "PERSON" or not surname_forms(value):
            return None
        if any(word.isupper() or word.islower() for word in value.split()):
            return None
        nominative = inflected(value, entity_type, "mianownik")
        if nominative is None or nominative == value:
            return None
        for case_name in CASE_NAMES:
            if case_name != "wołacz" and inflected(nominative, entity_type, case_name) == value:
                return nominative, case_name
        return None

    def expect(self, values: Iterable[str], companies: Iterable[str] = ()) -> None:
        """Note the people a text names, in reading order, before their tokens are handed out.

        A surname written before the person's whole name then finds the person; see
        :meth:`_surname`. So does a company's bare name the company, one of `companies`.
        """
        self._expected = list(dict.fromkeys(values))
        self._expected_by_surname = None
        self._expected_companies = {}
        for value in dict.fromkeys(companies):
            name = company_name(value)
            if name is not None:
                self._expected_companies.setdefault(skeleton(name), []).append(value)

    def _company(self, value: str, entity_type: str, keys: list[tuple[str, str]]) -> str | None:
        """Return the token of the one company whose name without the legal form `value` is.

        None where two companies go by the name, "Zielony Dom sp. z o.o." and "Zielony Dom S.A.",
        and where the mapping holds the name in another letter case already: the name then takes a
        token of its own, so that each spelling restores as it was written. One the mapping held
        as a value before the whole name came keeps its token.
        """
        if self._pseudonyms is not None or entity_type != "ORG":
            return None
        read = reading(value)
        known = next((self._held.by_value[key] for key in keys if key in self._held.by_value), None)
        if known is not None and reading(self._mapping[known]) == read:
            return None
        name = skeleton(read)
        held = self._held.companies.get(name, ())
        expected = self._expected_companies.get(name, [])
        firms = {canonical(self._mapping[token], entity_type) for token in held}
        if len(firms.union(canonical(firm, entity_type) for firm in expected)) != 1:
            return None
        token = held[0] if held else self.allocate(expected[0], entity_type)
        company = f"{token[:-1]}:{COMPANY_NAME}>"
        return company if reading(self._mapping.get(company, value)) == read else None

    def _surname(self, value: str, entity_type: str, keys: list[tuple[str, str]]) -> str | None:
        """Return the token of the one person whose surname `value` is, with its case, or None.

        The people are those of the conversation and those the text names further on. A person
        the text names only after the surname has no token yet, and is given it here, at the
        surname, so the person's number follows the reading order.
        """
        if self._pseudonyms is not None or entity_type != "PERSON" or " " in reading(value):
            return None  # a surname is one word, "Nowak-Kowalska" too
        holders = self._holders(keys)
        # One person may have several tokens, "ANNĄ NOWAK" and "Anna Nowak": a name is counted by
        # its canonical form, or the second masking of a text would find two people in it.
        people = {canonical(self._mapping[token], entity_type) for token in holders}
        named_later: dict[str, str] = {}  # the canonical form of a person not known yet -> name
        for name in self._expected_with(keys):
            token = self._known_token(name)
            if token is None:
                named_later.setdefault(canonical(name, entity_type), name)
            else:
                people.add(canonical(self._mapping[token], entity_type))
        if len(people | named_later.keys()) != 1:
            return None
        if not holders and named_later:
            self.allocate(next(iter(named_later.values())), entity_type)
            holders = self._holders(keys)
        if not holders:
            return None  # a person whose kept form, unlike the name in the text, gives no such form
        return _surname_token(*next(iter(holders.items())))

    def _holders(self, keys: list[tuple[str, str]]) -> dict[str, list[str | None]]:
        """Return the people known so far whose surname gives a form with one of `keys`.

        Looked up by the forms: trying every person on every surname made a list of 2000 people
        and their surnames take seconds.
        """
        persons = self._held.persons
        for place in range(self._indexed, len(persons)):
            for key in surname_cases(persons[place][1]):
                self._by_surname.setdefault(key, []).append(place)
        self._indexed = len(persons)
        holders: dict[str, list[str | None]] = {}
        for place in sorted({place for key in keys for place in self._by_surname.get(key, ())}):
            token, value = persons[place]
            forms = surname_cases(value)
            holders[token] = list(
                dict.fromkeys(case for key in keys for case in forms.get(key, ()))
            )
        return holders

    def _expected_with(self, keys: list[tuple[str, str]]) -> list[str]:
        """Return the people the text names whose surname gives a form with one of `keys`."""
        if self._expected_by_surname is None:
            self._expected_by_surname = {}
            for place, name in enumerate(self._expected):
                for key in surname_cases(name):
                    self._expected_by_surname.setdefault(key, []).append(place)
        places = {place for key in keys for place in self._expected_by_surname.get(key, ())}
        return [self._expected[place] for place in sorted(places)]

    def _known_token(self, name: str) -> str | None:
        """Return the token of the person `name` if the conversation knows them, or None."""
        for key in token_keys(name, "PERSON"):
            known = self._held.by_value.get(key)
            if known is not None:
                return _base(known)
        declined = self._declined(name, "PERSON")
        return None if declined is None else _base(declined)

    def _older(self, known: str, value: str, entity_type: str) -> str:
        """Return `known`, the token of a spelling of `value`, or an older one of the same person.

        "KRZYSZTOF ZIELIŃSKI" after "Krzysztofie Zielińskim" and "Krzysztof Zieliński" has a token
        of its own, which reads as the second name too. The second name was masked first, as a
        case of the first one, and is masked so again when the text comes back.
        """
        if self._pseudonyms is not None or entity_type != "PERSON":
            return known
        tokens = self._held.people.get(canonical(value, entity_type), ())
        if known not in tokens:
            return known
        return self._declined(value, entity_type, tokens[: tokens.index(known)]) or known

    def _declined(
        self, value: str, entity_type: str, tokens: Iterable[str] | None = None
    ) -> str | None:
        """Return the token of a person `value` names in another case, with that case, or None.

        Only a case that declines the kept form into exactly `value` is written, so restoring
        gives `value` back: "JANA KOWALSKIEGO" is no case of "Jan Kowalski", whose genitive is
        written "Jana Kowalskiego". The person's tokens are tried in the order they were given,
        or `tokens` alone.
        """
        if self._pseudonyms is not None or entity_type != "PERSON":
            return None
        if tokens is None:
            tokens = self._held.people.get(canonical(value, entity_type), ())
        for token in tokens:
            kept = self._mapping[token]
            for case_name in CASE_NAMES:
                if inflected(kept, entity_type, case_name) == value:
                    return f"{token[:-1]}:{case_name}>"
        return None

    @property
    def mapping(self) -> dict[str, str]:
        """Full token -> original mapping, including entries inherited from the conversation."""
        return self._mapping


@dataclass
class _Held:
    """What the tokens of a conversation tell a new one: see :class:`_TokenAllocator`."""

    #: A key of a value -> its token. A surname's token is never one of them: the person a
    #: surname belongs to is worked out anew each time, see :meth:`_TokenAllocator._surname`.
    by_value: dict[tuple[str, str], str] = field(default_factory=dict)
    #: A label -> the highest number given with it.
    counters: dict[str, int] = field(default_factory=dict)
    #: The canonical form of a person -> the tokens of the forms masked so far.
    people: dict[str, tuple[str, ...]] = field(default_factory=dict)
    #: Every person's token and kept form, in the order they became known.
    persons: list[tuple[str, str]] = field(default_factory=list)
    #: A company's name without its legal form, as the search reads it -> the companies' tokens.
    companies: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def copy(self) -> _Held:
        """Return the same, to add the tokens of one text to."""
        return _Held(
            self.by_value.copy(),
            self.counters.copy(),
            self.people.copy(),
            self.persons.copy(),
            self.companies.copy(),
        )

    def read(self, entries: Iterable[tuple[str, str]]) -> None:
        """Add the entries of a mapping, which stand after those read before.

        The outcome is the one of reading them all at once in the order of their numbers. A store
        may give the mapping back in another order, and the oldest token of a person, or of a
        value two tokens hold, is the one with the lowest number in any.
        """
        met: set[str] = set()
        for token, value in sorted(entries, key=lambda entry: _number(entry[0])):
            match = TOKEN_RE.fullmatch(token)
            if match is None:
                holder = surname_holder(token)
                if holder is not None:
                    # The number stays the person's, whatever the mapping lost.
                    self._reserve(TOKEN_RE.fullmatch(holder))
                continue
            self._reserve(match)
            if value == token:
                continue
            entity_type = LABEL_TO_ENTITY.get(match["label"], match["label"])
            for key in token_keys(value, entity_type):
                older = self.by_value.setdefault(key, token)
                if older is not token and _number(token) < _number(older):
                    self.by_value[key] = token
            if entity_type == "PERSON":
                self.know_person(token, value)
                met.add(canonical(value, entity_type))
            elif entity_type == "ORG":
                self.know_company(token, value)
        # Sorting keeps the order of equals, so of two equal numbers the one read first is first.
        self.persons.sort(key=lambda person: _number(person[0]))
        for name in met:
            self.people[name] = tuple(sorted(self.people[name], key=_number))

    def _reserve(self, match: re.Match[str] | None) -> None:
        """Advance the counter for token numbers of at most six digits.

        Longer numbers are not reserved in the counter; numbered allocation still never reuses
        a token already present in the mapping.
        """
        # Long input numbers may be identifiers, and int() rejects very long digit strings.
        if match is not None and len(match.group("n")) <= _COUNTED_DIGITS:
            label, number = match.group("label"), int(match.group("n"))
            self.counters[label] = max(self.counters.get(label, 0), number)

    def know_company(self, token: str, value: str) -> None:
        """Remember a company's token by its name without the legal form, if it is looked for."""
        name = company_name(value)
        if name is not None:
            tokens = self.companies.get(skeleton(name), ())
            if token not in tokens:
                self.companies[skeleton(name)] = (*tokens, token)

    def know_person(self, token: str, value: str) -> None:
        """Remember a person's token by the canonical form of its value, for the other cases.

        The person is remembered with the form the mapping keeps, too, for its surname written
        alone; :func:`~polanon._inflection.surname_cases` declines it once per process.
        """
        name = canonical(value, "PERSON")
        tokens = self.people.get(name, ())
        if token not in tokens:
            self.people[name] = (*tokens, token)
            self.persons.append((token, value))


#: The entries of the latest mappings, and what their tokens tell; the newest is first.
_latest_held: list[tuple[tuple[tuple[str, str], ...], _Held]] = []


def _held_by(mapping: Mapping[str, str]) -> _Held:
    """Return what the tokens of a mapping tell, for the caller to add to.

    Read once for a mapping, and for one that grew only what is new, as :func:`_known_from` does
    with the values. Every text of a call reads one of the two.
    """
    global _latest_held
    entries = tuple(mapping.items())
    if not entries:
        return _Held()
    before = _latest_held
    grown = _grown_from(entries, before)
    if grown is not None and len(grown[0]) == len(entries):
        return grown[1].copy()
    held = _Held() if grown is None else grown[1].copy()
    held.read(entries[0 if grown is None else len(grown[0]) :])
    _latest_held = [(entries, held), *[one for one in before if one is not grown][: _PREPARED - 1]]
    return held.copy()


#: The order a surname's cases are written in when one form is several: the surname as the kept
#: form writes it first, then the cases as Polish grammars list them.
_CASE_ORDER: list[str | None] = [None, *CASE_NAMES]


def _number(token: str) -> int:
    """The number of a token, which tells the order numbered tokens were given in.

    Read without the pattern of a token, since every text reads the whole mapping.
    """
    digits = token[token.rfind("_") + 1 : -1]
    if digits.isdecimal() and len(digits) <= _COUNTED_DIGITS:
        return int(digits)
    return int(10**_COUNTED_DIGITS)


def _base(token: str) -> str:
    """Return the token a token in a text stands for: ``<OSOBA_1>`` for ``<OSOBA_1:celownik>``."""
    match = CASED_TOKEN_RE.fullmatch(token)
    return token if match is None else base_token(match)


def mask_known_values(text: str, mapping: Mapping[str, str]) -> str:
    """Replace every occurrence of a value `mapping` already holds with that value's token.

    Meant for text that was masked earlier and is sent again, such as the history of a
    conversation. A value that became sensitive after that text went out — a word somebody asked to
    mask, a denylist entry added since, masking switched back on — is still in it verbatim, and
    sending it again would repeat the leak. The matching rules are the ones :func:`anonymize`
    applies to known values, but no token is allocated: an occurrence inside a longer word takes the
    whole word under the value's own token, because replayed text is never restored. Tokens
    already in the text are left alone, except where token-shaped text is no token: a placeholder
    somebody typed, which the mapping records as standing for itself, or one that is itself a value
    the mapping hides, such as a password written as "<ADMIN_2024>". A word after a token's colon
    that names no case, "<OSOBA_1:Kowalski>", is text as well. A surname the mapping holds under
    its person's token, ``<OSOBA_1:nazwisko:celownik>``, is replaced with that token.

    The parts of a value :func:`anonymize` masks on their own are masked here too: "Kowalski" after
    "Jan Kowalski" becomes ``<OSOBA_1:nazwisko>``, and so do its cases, "Zielony Dom" after
    "Zielony Dom sp. z o.o." ``<FIRMA_1:nazwa>``, a login made of the surname
    and the handle of a profile's link, under the token of the value they are of. A surname two
    people of the mapping share takes the token of the first of them, since none is allocated.

    Args:
        text: previously masked text.
        mapping: token -> original value, normally the conversation's whole mapping.

    Returns:
        The text with every known value replaced by its token.

    Raises:
        TypeError: for a `text` that is not a str, or a whole result in place of its mapping.
    """
    check_text(text)
    check_mapping(mapping, required=True)
    parts: list[str] = []
    cursor = 0
    for start, end, token in known_values_in(text, mapping):
        parts.append(text[cursor:start])
        parts.append(_token_of_a_part(token, text[start:end], mapping))
        cursor = end
    parts.append(text[cursor:])
    return "".join(parts)


def known_values_in(text: str, mapping: Mapping[str, str]) -> list[tuple[int, int, str]]:
    """Return where `text` holds a value of `mapping`, as ``(start, end, token)`` in order.

    A part of a value and a form of a surname come with the token of the value.
    """
    known, forms, opening, surnames, companies = _values_with_parts(tuple(mapping.items()))
    haystack = Haystack.of(text, detection_view(text))
    logins = [_needle(login, token) for login, token in logins_of(text, surnames)]
    values = longest_first(
        [*known.may_stand_in(text, haystack), *(login for login in logins if login is not None)]
    )
    written = list(CASED_TOKEN_RE.finditer(text))
    hidden = _hidden(mapping) if written else set()
    occupied = [
        part
        for match in written
        if mapping.get(base_token(match)) != base_token(match) and match[0] not in hidden
        for part in _sheltered(match)
    ]
    matches = place_needles(text, haystack, values, occupied).matches
    for found, told in (
        (forms, capital_tells_a_name),
        (opening, capital_opens_a_sentence),
    ):
        taken = occupied + [(start, end) for start, end, _ in matches]
        matches += form_matches(haystack, found, taken, told)
    matches = _with_companies(haystack, companies, occupied, matches)
    matches += _krs_with_other_zeros(text, mapping, occupied, matches)
    return sorted(matches)


def _with_companies(
    haystack: Haystack,
    companies: CompanyNames,
    tokens: list[tuple[int, int]],
    matches: list[tuple[int, int, str]],
) -> list[tuple[int, int, str]]:
    """Return `matches` with the bare names of the companies, in place of what one of them holds."""
    found = companies.found_in(haystack, tokens, [(start, end) for start, end, _ in matches])
    if not found:
        return matches
    covered = Ranges((start, end) for start, end, _ in found)
    return [match for match in matches if not covered.overlaps(match[0], match[1])] + found


def _krs_with_other_zeros(
    text: str,
    mapping: Mapping[str, str],
    occupied: list[tuple[int, int]],
    matches: list[tuple[int, int, str]],
) -> list[tuple[int, int, str]]:
    """Find a known KRS number written with fewer zeros than the mapping has: "KRS 123456".

    Only after its label, where the rules read it too: known everywhere, its six digits would hide
    every order and every amount that has them.
    """
    known = {
        value.strip().lstrip("0"): token
        for token, value in mapping.items()
        if value != token and type_of(token) == "KRS"
    }
    if not known or "krs" not in text.lower():
        return []
    taken = occupied + [(start, end) for start, end, _ in matches]
    return [
        (*match.span("value"), known[digits])
        for match in LABELLED_KRS.finditer(text)
        if (digits := match["value"].lstrip("0")) in known
        and not any(
            start < match.end("value") and match.start("value") < end for start, end in taken
        )
    ]


def tokens_of_whole_values_in(text: str, mapping: Mapping[str, str]) -> set[str]:
    """Return the tokens whose whole values masking would find in `text`, each value on its own.

    A value inside a longer one, or one that two tokens hold, is found for every token it is of,
    where :func:`known_values_in` names the token that would be written.
    """
    tokens = [
        match
        for match in CASED_TOKEN_RE.finditer(text)
        if mapping.get(base_token(match)) != base_token(match)
    ]
    written = {match[0] for match in tokens}

    def around(hidden: str | None) -> Ranges:
        return Ranges(part for match in tokens if match[0] != hidden for part in _sheltered(match))

    sheltered = around(None)
    return payloads_placed(
        text,
        Haystack.of(text, detection_view(text)),
        [
            (value, token)
            for value, token in _held(mapping)
            if held_type(token) != "ORG" or surname_holder(token) is None
        ],
        # A password typed as "<ADMIN_2024>" is read as text where it is the value looked for.
        lambda value: around(value.strip()) if value.strip() in written else sheltered,
    )


def _held(mapping: Mapping[str, str]) -> list[tuple[str, str]]:
    """The values of a mapping with their tokens, without the placeholders the caller typed."""
    return [
        (value, token)
        for token, value in mapping.items()
        if value != token and held_type(token) is not None
    ]


def _hidden(mapping: Mapping[str, str]) -> set[str]:
    """The values of a mapping, one of which may itself look like a token."""
    return {value.strip() for token, value in mapping.items() if value != token}


#: How many mappings the values stay prepared for. Every text of a call is masked and checked
#: against one mapping, or one that grows.
_PREPARED = 8


@lru_cache(maxsize=_PREPARED)
def _values_with_parts(
    entries: tuple[tuple[str, str], ...],
) -> tuple[
    NeedleIndex,
    Mapping[str, str],
    Mapping[str, str],
    Mapping[str, tuple[int, str]],
    CompanyNames,
]:
    """Return what hides the values of a mapping's `entries` in a text, for any text.

    They are the known values :func:`_mask_stage1` masks, each with the token to write in its
    place: the values with their tokens, then the parts that identify on their own, "Kowalski" of
    "Jan Kowalski", and the handle of a profile's link, with the token of the value they are of.
    The forms, "Wróbla" of "Paweł Wróbel", come as :func:`~polanon._known_parts.form_keys` gives
    them, those that open a sentence after the others. Then come the surnames that
    :func:`~polanon._known_parts.logins_of` finds the logins of a text with, and last the names of
    the companies without their legal forms.

    Kept until :func:`forget`: the last check reads every text of a call against one mapping.
    """
    held = _held(dict(entries))
    # A surname that became two people's keeps a token of its own too, which is the one to write.
    held.sort(key=lambda pair: surname_holder(pair[1]) is not None)
    companies = CompanyNames()
    for value, token in held:
        name = company_name(value) if held_type(token) == "ORG" else None
        if name is not None:
            companies.add(name, token)
    values = []
    for value, token in held:
        if held_type(token) == "ORG" and _is_a_bare_name(value, token, companies):
            companies.add(value, token, instead=surname_holder(token) is None)
        else:
            values.append((value, token))
    forms: dict[str, str] = {}
    opening: dict[str, str] = {}
    people: dict[str, str] = {}  # a person's name or a part of one -> the token
    for value, token in held:
        entity_type = held_type(token) or token
        whose = surname_holder(token) or token
        own = known_parts(value, entity_type, trusted=False) + person_parts(value, entity_type)
        values += [(part, whose) for part in own]
        if entity_type == "PERSON":
            values += [(form, whose) for form in _whole_name_in_cases(value.strip())]
        if entity_type == "PERSON":
            people.setdefault(value.strip(), whose)
        if entity_type in ("PERSON", "EMAIL"):
            for part in own:
                people.setdefault(part, whose)
        inside, opening_keys = form_keys(value, entity_type, trusted=False)
        for key in inside:
            forms.setdefault(key, whose)
        for key in opening_keys:
            opening.setdefault(key, whose)
    return NeedleIndex(needles(values)), forms, opening, surnames_of(people), companies


def _is_a_bare_name(value: str, token: str, companies: CompanyNames) -> bool:
    """Whether a company the mapping holds is another one's name without the legal form.

    It is looked for as such a name is, where it reads as one: as a value "Zielony Dom" would mask
    every "zielony dom" of the next message. It has the company's token with "nazwa", or one of its
    own where two companies go by the name.
    """
    return surname_holder(token) is not None or companies.holds(value)


@lru_cache(maxsize=1024)
def _whole_name_in_cases(value: str) -> Mapping[str, str]:
    """Return a person's whole name in the other cases, each form with the name of its case.

    The mapping holds "Piotr Wiśniewski" for a person a text first named as "Piotrem Wiśniewskim",
    so a text sent again has the name in a case the mapping does not hold. Only a name of two
    words or more that the rules decline for sure has forms here: a first name alone, "Marka" of
    "Marek", is a word of the language too. Of two cases written alike the first is kept.
    """
    forms: dict[str, str] = {}
    if " " in value:
        for case_name in CASE_NAMES:
            form = inflected(value, "PERSON", case_name)
            if form is not None and form != value:
                forms.setdefault(form, case_name)
    return MappingProxyType(forms)


def _token_of_a_part(token: str, written: str, mapping: Mapping[str, str]) -> str:
    """Return the token to write for `written`, a value of `token` or a part of that value.

    A person's whole name in another case is ``<OSOBA_1:narzędnik>``, and the surname alone is
    ``<OSOBA_1:nazwisko:celownik>``, as :class:`_TokenAllocator` writes them, where the name kept
    for the person tells the case, and the person's own token elsewhere. A stable token, told by a
    number longer than the counter gives, carries no case.
    """
    match = TOKEN_RE.fullmatch(token)
    if match is None or len(match["n"]) > _COUNTED_DIGITS:
        return token
    if type_of(token) == "ORG":
        name = company_name(mapping.get(token, token))
        # With an ending glued to it at most, "Budexu"; the whole name is longer by its form.
        bare = name is not None and len(reading(written)) <= len(name) + _LONGEST_ENDING
        return (
            f"{token[:-1]}:{COMPANY_NAME}>"
            if bare and not _whole(token, written, mapping)
            else token
        )
    if type_of(token) != "PERSON":
        return token
    value = mapping.get(token, token)
    spelled = " ".join(written.split()).casefold()
    for form, case_name in _whole_name_in_cases(value.strip()).items():
        if form.casefold() == spelled:
            return f"{token[:-1]}:{case_name}>"
    keys = token_keys(written, "PERSON")
    if not set(keys).isdisjoint(token_keys(value, "PERSON")):
        return token
    forms = surname_cases(value)
    cases = [case for key in keys for case in forms.get(key, ())]
    return _surname_token(token, cases) if cases else token


#: The longest case ending glued to a company's name, "owi".
_LONGEST_ENDING = 3


def _whole(token: str, written: str, mapping: Mapping[str, str]) -> bool:
    """Whether `written` is the whole value of a company's token."""
    entity_type = "ORG"
    keys = token_keys(mapping.get(token, token), entity_type)
    return not set(keys).isdisjoint(token_keys(written, entity_type))


def _surname_token(token: str, cases: Iterable[str | None]) -> str:
    """Return the token of the surname of the person `token` stands for, in the first of `cases`."""
    case_name = min(cases, key=_CASE_ORDER.index)
    part = SURNAME if case_name is None else f"{SURNAME}:{case_name}"
    return f"{token[:-1]}:{part}>"


def _token_ranges(text: str) -> list[tuple[int, int]]:
    return [part for match in CASED_TOKEN_RE.finditer(text) for part in _sheltered(match)]


def _sheltered(match: re.Match[str]) -> list[tuple[int, int]]:
    """Return the parts of a token in a text that are token, not text: all of it, or its frame.

    After a token's colon a model writes a case, "<OSOBA_1:celownik>", and the whole token is
    masked text. Text typed or replayed may hold any word there, though, and "<OSOBA_1:Kowalski>"
    sheltered whole sent the surname in the clear past the masking and the last check alike. A
    word that names no case is read as text: only "<OSOBA_1:" and ">" are left alone.
    """
    case = match["case"]
    if case is None or case_of(case) is not None:
        return [match.span()]
    return [(match.start(), match.start("case")), (match.end("case"), match.end())]


def _masked_already(text: str, mapping: dict[str, str]) -> list[tuple[int, int]]:
    """Return where `text` holds a token the mapping keeps for a value: text masked before.

    History sent again or a passage from a search index carries such tokens, and what a detector
    reads inside one is the token, not data. "<OSOBA_50810112354>" holds no PESEL, and a language
    model that took "OSOBA_8" for a place sent "<<MIEJSCE_1>>", which restores to nobody. A
    placeholder the caller typed stands for itself and shelters nothing, and neither does
    token-shaped text the mapping hides as a value, such as a password written "<ADMIN_2024>".
    A token with a case, "<OSOBA_8:dopełniacz>", is masked text as its token is; a word after the
    colon that names no case is text (see :func:`_sheltered`). So is a surname's token the mapping
    holds, ``<OSOBA_8:nazwisko:celownik>``, even where it no longer holds the person's own.
    """
    written = list(CASED_TOKEN_RE.finditer(text))
    hidden = _hidden(mapping) if written else set()
    return [
        part
        for match in written
        if match[0] not in hidden
        and (_holds(mapping, base_token(match)) or _holds(mapping, match[0]))
        for part in _sheltered(match)
    ]


def _holds(mapping: dict[str, str], token: str) -> bool:
    """Return whether the mapping keeps a value for `token`, not the token standing for itself."""
    return mapping.get(token, token) != token


def _outside(spans: list[Span], ranges: list[tuple[int, int]], text: str) -> list[Span]:
    """Cut `ranges` out of every span, keeping the pieces that still hold a letter or a digit."""
    holes = Ranges(ranges)
    kept: list[Span] = []
    for span in spans:
        touching = holes.touching(span.start, span.end)
        if not touching:
            kept.append(span)
            continue
        cursor = span.start
        for first, last in [*touching, (span.end, span.end)]:
            start, end = _trim(text, cursor, first)
            if start < end:
                kept.append(Span(start, end, span.entity_type, span.score, span.source))
            cursor = max(cursor, last)
    return kept


#: Types whose every value carries a digit: an identifier, a phone number, a date, an address with
#: its house number.
_DIGIT_TYPES = frozenset(
    {"PESEL", "NIP", "REGON", "KRS", "PL_ID", "PL_PASSPORT", "DRIVING_LICENCE", "IBAN"}
    | {"CREDIT_CARD", "PHONE"}
    | {"POSTAL_CODE", "ADDRESS", "PLATE", "VIN", "DATE", "BIRTH_DATE", "TAX_ID", "COMPANY_ID"}
    | {"BANK_ACCOUNT", "LAND_REGISTER", "PARCEL", "CASE_NUMBER", "COORDINATES", "KSEF"}
    | {"CASE_REFERENCE", "CONTRACT_NUMBER", "CUSTOMER_NUMBER", "DOCUMENT_NUMBER"}
    | {"BUSINESS_DOCUMENT"}
)
#: A piece with fewer letters and digits than this names nothing on its own.
_SHORTEST_PIECE = 3


def _stray_pieces(merged: list[Span], detected: list[Span], text: str) -> set[tuple[int, int]]:
    """Return the ranges of pieces cut out of a losing detection that name nothing on their own.

    merge_spans keeps what a losing detection covered outside the winner, so nothing a guard flagged
    goes out: the name of a loose span around an e-mail address stays masked. Such a piece is a
    value like any other, masked wherever it stands, in this turn and, through the mapping, in every
    later one. A piece can be a stray word, though: an address rule that ran from an e-mail domain
    into the next line left the bare word "NIP" behind, and every "NIP" of the conversation went to
    the model as an address. A piece with no digit of a type whose values always carry one, or with
    fewer than three letters and digits, is such a word, and stays as written.

    The same goes for the pieces of known values' occurrences that cross each other or a guard's
    detection. A value of one letter is also found in every word that letter stands alone in, so
    the gateway's last check found it hundreds of times and refused to send the call.
    """
    starts = {(span.entity_type, span.start) for span in detected}
    ends = {(span.entity_type, span.end) for span in detected}
    stray: set[tuple[int, int]] = set()
    for span in merged:
        if (span.entity_type, span.start) in starts and (span.entity_type, span.end) in ends:
            continue  # a whole detection, or two of one type joined
        characters = [char for char in text[span.start : span.end] if char.isalnum()]
        digitless = not any(char.isdigit() for char in characters)
        if len(characters) < _SHORTEST_PIECE or (span.entity_type in _DIGIT_TYPES and digitless):
            stray.add((span.start, span.end))
    return stray


def _one_type_per_value(spans: list[Span], text: str) -> list[Span]:
    """Give every occurrence of a value the type of its most confident detection.

    Context decides some types: "WA 12345" after "nr rej." is a registration, and alone it reads as
    a postcode. One value is one entity, so all its occurrences take the label the guards were
    surest of; the first occurrence in reading order wins a tie. Spellings of the value that
    :func:`~polanon._matching.value_keys` reads as one count as one value.
    """
    best: dict[tuple[str, str], Span] = {}
    keys = [value_keys(text[span.start : span.end], span.entity_type)[-1] for span in spans]
    for span, key in zip(spans, keys, strict=True):
        if key not in best or span.score > best[key].score:
            best[key] = span
    unified: list[Span] = []
    for span, key in zip(spans, keys, strict=True):
        entity_type = best[key].entity_type
        if entity_type != span.entity_type:
            span = Span(span.start, span.end, entity_type, span.score, span.source)
        unified.append(span)
    return unified


@dataclass
class _Masking:
    """One anonymization in progress: the outcome of stage 1, open for the judge's findings.

    `plain_masked` and `plain_original` hold where each run of untouched text starts in the masked
    and in the original text, so a range of the masked text can be traced back to the original.
    """

    original: str
    masked: str
    spans: list[Span]
    allocator: _TokenAllocator
    entity_counts: dict[str, int]
    plain_masked: list[int]
    plain_original: list[int]
    judge_hits: int = 0
    judge_failed: bool = False

    def to_original(self, start: int, end: int) -> tuple[int, int]:
        """Translate a range of untouched text in `masked` to the same text in `original`."""
        index = bisect_right(self.plain_masked, start) - 1
        offset = self.plain_original[index] - self.plain_masked[index]
        return start + offset, end + offset

    def result(self) -> AnonymizationResult:
        """Freeze the outcome into the public result type."""
        return AnonymizationResult(
            original=self.original,
            anonymized=self.masked,
            spans=merge_spans(self.spans, self.original),
            mapping=self.allocator.mapping,
            judge_hits=self.judge_hits,
            judge_failed=self.judge_failed,
            entity_counts=self.entity_counts,
        )


def _substitute(text: str, spans: list[Span], allocator: _TokenAllocator) -> _Masking:
    """Rebuild the text once, in reading order, substituting each span for its token.

    The spans no longer overlap by this point, so one forward pass is enough: it numbers tokens in
    reading order — the first person in the text is ``<OSOBA_1>`` — and it copies the document once
    instead of once per span, which matters when a long upload carries thousands.
    """
    parts: list[str] = []
    counts: dict[str, int] = {}
    plain_masked: list[int] = []
    plain_original: list[int] = []
    cursor = 0
    written = 0
    allocator.expect(
        (text[span.start : span.end] for span in sorted(spans) if span.entity_type == "PERSON"),
        (text[span.start : span.end] for span in sorted(spans) if span.entity_type == "ORG"),
    )
    for span in sorted(spans):
        plain_masked.append(written)
        plain_original.append(cursor)
        token = allocator.allocate(text[span.start : span.end], span.entity_type)
        parts.append(text[cursor : span.start])
        parts.append(token)
        written += span.start - cursor + len(token)
        cursor = span.end
        _count(counts, token)
    plain_masked.append(written)
    plain_original.append(cursor)
    parts.append(text[cursor:])
    return _Masking(
        text, "".join(parts), sorted(spans), allocator, counts, plain_masked, plain_original
    )


def _count(counts: dict[str, int], token: str) -> None:
    """Count one replacement under the type of the token it received.

    A value keeps its token when a guard reads it as another type, so the count follows the token:
    "WA 12345" that went out as a registration is not counted as a postcode. A token with a case
    counts as the person it declines.
    """
    match = CASED_TOKEN_RE.fullmatch(token)
    entity_type = (type_of(base_token(match)) if match else None) or token
    counts[entity_type] = counts.get(entity_type, 0) + 1


#: Detections at or above this confidence come from a rule, a list or the caller, never from a
#: language model (0.85) or the judge (0.5), so the parts of their values are trusted as well.
_TRUSTED_SCORE = 0.9


@dataclass
class _Known:
    """The values to mask wherever a text holds them, with the parts and the forms of each.

    What the search needs of a value is worked out once, when it is added: a message of a long
    conversation is short, and going through 400 people again for each took nearly all its time.
    """

    #: A value and whether its letter case matters -> the value as written, and its type.
    values: dict[tuple[str, bool], tuple[str, str]] = field(default_factory=dict)
    #: The forms of the surnames, and those that may open a sentence, as :func:`form_matches` looks
    #: them up. One that is a known value is masked as one, and is in neither.
    forms: dict[str, str] = field(default_factory=dict)
    opening: dict[str, str] = field(default_factory=dict)
    #: The surnames that logins are made of, for :func:`logins_of`; whose they are is not asked.
    surnames: dict[str, tuple[int, str]] = field(default_factory=dict)
    #: Every value as the search reads it, whatever its letter case.
    readings: set[str] = field(default_factory=set)
    #: The values of type ``LOCATION``, for :func:`~polanon.institutions.towns_of_places`.
    places: list[str] = field(default_factory=list)
    #: The names of the companies without their legal forms, found where they read as names.
    companies: CompanyNames = field(default_factory=CompanyNames)
    #: The values as they are searched for: those of the mapping, which every text of a call
    #: shares, and those added since, of which a text holds nearly all.
    index: NeedleIndex = field(default_factory=NeedleIndex)
    added: list[Needle] = field(default_factory=list)

    def copy(self) -> _Known:
        """Return the same values, to add those of one text to."""
        return _Known(
            self.values.copy(),
            self.forms.copy(),
            self.opening.copy(),
            self.surnames.copy(),
            self.readings.copy(),
            self.places.copy(),
            self.companies.copy(),
            self.index,
            self.added.copy(),
        )

    def settle(self) -> None:
        """Move the values added to the index, once no more come from the mapping."""
        self.index = NeedleIndex(self.added, self.index)
        self.added = []

    def sought_in(self, text: str, haystack: Haystack) -> list[Needle]:
        """Return the values `text` may hold, in the order they are placed in."""
        return longest_first([*self.index.may_stand_in(text, haystack), *self.added])

    def holds(self, value: str, entity_type: str) -> bool:
        """Whether the value is known already, in this letter case where it matters."""
        if entity_type == "ORG" and self.companies.holds(value):
            return True
        return (value.strip(), folds(entity_type)) in self.values

    def add(self, value: str, entity_type: str) -> None:
        """Add one value by itself, unless it is known."""
        key = (value.strip(), folds(entity_type))
        if key in self.values:
            return
        self.values[key] = (value, entity_type)
        needle = _needle(value, entity_type)
        if entity_type == "LOCATION":
            self.places.append(value)
        if needle is not None:
            self.added.append(needle)
            self.readings.add(needle.folded)
            self.forms.pop(needle.folded, None)
            self.opening.pop(needle.folded, None)
        surname = login_surname(value) if entity_type == "PERSON" else None
        if surname is not None:
            self.surnames.setdefault(surname, (0, ""))

    def remember(self, value: str, entity_type: str, *, trusted: bool) -> None:
        """Add a value with the parts of it that identify on their own, and with its forms."""
        self.add(value, entity_type)
        if entity_type == "ORG":
            name = company_name(value)
            if name is not None:
                self.companies.add(name, entity_type)
        for part in known_parts(value, entity_type, trusted=trusted):
            self.add(part, entity_type)
        for part in person_parts(value, entity_type):
            self.add(part, "PERSON")
        inside, opening = form_keys(value, entity_type, trusted=trusted)
        for forms, keys in ((self.forms, inside), (self.opening, opening)):
            for key in keys:
                if key not in self.readings:
                    forms.setdefault(key, entity_type)


#: The entries of the latest mappings, and the values known from each; the newest is first.
_latest: list[tuple[tuple[tuple[str, str], ...], _Known]] = []


_Prepared = TypeVar("_Prepared")


def _grown_from(
    entries: tuple[tuple[str, str], ...],
    prepared: list[tuple[tuple[tuple[str, str], ...], _Prepared]],
) -> tuple[tuple[tuple[str, str], ...], _Prepared] | None:
    """Return the longest of the mappings prepared before that `entries` begin with, or None."""
    return max(
        (one for one in prepared if entries[: len(one[0])] == one[0]),
        key=lambda one: len(one[0]),
        default=None,
    )


def _known_from(mapping: Mapping[str, str]) -> _Known:
    """Return the known values of a mapping, for the caller to add to.

    Prepared once for a mapping, and for one that grew, as with every message that names somebody
    new, from what it was. The values come in the order of the mapping either way.
    """
    global _latest
    entries = tuple(mapping.items())
    if not entries:
        return _Known()
    before = _latest
    grown = _grown_from(entries, before)
    if grown is not None and len(grown[0]) == len(entries):
        return grown[1].copy()
    known = _Known() if grown is None else grown[1].copy()
    for token, value in entries[0 if grown is None else len(grown[0]) :]:
        entity_type = held_type(token)
        if entity_type is None or value == token:
            continue
        if entity_type == "ORG" and _is_a_bare_name(value, token, known.companies):
            known.companies.add(value, entity_type)
        else:
            known.remember(value, entity_type, trusted=False)
    known.settle()
    others = [held for held in before if held is not grown]
    _latest = [(entries, known), *others[: _PREPARED - 1]]
    return known.copy()


def forget() -> None:
    """Drop the values prepared for the latest mappings."""
    global _latest, _latest_held
    _latest = []
    _latest_held = []
    _values_with_parts.cache_clear()
    _whole_name_in_cases.cache_clear()


def _mask_stage1(
    text: str,
    detected: list[Span],
    existing_mapping: dict[str, str],
    allowlist: Allowlist | None,
    haystack: Haystack,
    pseudonyms: Pseudonyms | None,
    *,
    view: View | None,
    enabled: set[str],
    institutions: Institutions,
) -> _Masking:
    """Resolve the guards' detections, hand out stable tokens and substitute them.

    Shared by :func:`anonymize` and the blocking :meth:`polanon.Anonymizer.anonymize_sync`, so
    both mask a text the same way. Tokens are allocated only once every occurrence of every known
    value has joined the spans, which is what keeps the numbering in reading order.

    An occurrence of a known value takes in what a guard found inside it: a signature that puts
    "Jan" and "Kowalski" on two lines is read as "Jan" by the name rule, and masking that alone
    sent the surname. Such detections give way to the occurrence, which is masked whole. One that
    only partly overlaps a detection, or another known value, is resolved with it as two
    detections are, so no letter of either reaches the model.

    The parts of a value that point to the same thing on their own are known values too: the
    surname of a person, the handle in a link to a profile. The forms of a surname, its cases the
    stem gives, are masked as whole words where a capital tells a name, and at the start of a
    sentence in a case one may open with. See :mod:`polanon._known_parts`. So is a company's name
    without its legal form, where it reads as a name: see :mod:`polanon._company_names`.

    A token the mapping already holds is left whole: neither a detection nor a known value cuts
    into it, and a detection that runs past it keeps what lies outside.

    A span that a guard only adds (:data:`~polanon.types.ADDED_SOURCE`) may join a name that would
    be masked without it into a longer value. The name is a known value all the same, here and in
    the mapping: "Wojnar razem" alone left the "Wojnar" of another line, or of the conversation's
    next message, in the clear.

    The names of courts, prosecutors' offices and public authorities are made readable before
    anything else is resolved, as `institutions` asks (see :mod:`polanon.institutions`). A value
    masked elsewhere in the text or the conversation is masked inside one all the same, as every
    known value is: "Rzeszowie" where somebody lives makes the court's "Rzeszowie" a token too.
    So is the town of such a name that is a place masked elsewhere in another case: "84-230
    Rumia" makes the "Rumi" of "Urząd Miasta Rumi" a place, with a token of its own, since the
    token restores the case the text wrote.
    """
    tokens = _masked_already(text, existing_mapping)
    detected = _outside(detected, tokens, text)
    if allowlist is not None:
        detected = allowlist.drop_allowed(detected, text)
    detected = without_institutions(detected, text, view, institutions, enabled)
    merged = _resolved(detected, text)

    known = _known_from(existing_mapping)
    merged = _told_as_companies(merged, text, known)
    absorbed = _absorbed(merged, detected, text, tokens, haystack)
    for span in merged + absorbed:
        value = text[span.start : span.end]
        trusted = span.score >= _TRUSTED_SCORE
        if span.entity_type != "ORG" or not known.companies.holds(value):
            known.remember(value, span.entity_type, trusted=trusted)
    # What the forms and the towns add is a value of its own, masked in the next message wherever it
    # stands, and so it is here: "Wróbla", told a name in "aneks dla Wróbla", went out in the
    # "Oferta Wróbla" of the line below.
    for _ in range(_PLACING_PASSES):
        spans = _placed(text, merged, tokens, known, haystack, view, institutions)
        found = [(text[span.start : span.end], span.entity_type) for span in spans]
        fresh = [
            (value, entity_type)
            for value, entity_type in found
            if not known.holds(value, entity_type)
        ]
        if not fresh:
            break
        for value, entity_type in fresh:
            known.remember(value, entity_type, trusted=False)

    reserved = (base_token(match) for match in CASED_TOKEN_RE.finditer(text))
    masking = _substitute(text, spans, _TokenAllocator(existing_mapping, reserved, pseudonyms))
    for span in absorbed:
        masking.allocator.allocate(text[span.start : span.end], span.entity_type)
    return masking


#: How many times, at most, the known values are placed in one text. A value first told by its form
#: is placed once more, and can bring one more in turn: a piece where two values cross.
_PLACING_PASSES = 4


def _placed(
    text: str,
    merged: list[Span],
    tokens: list[tuple[int, int]],
    known: _Known,
    haystack: Haystack,
    view: View | None,
    institutions: Institutions,
) -> list[Span]:
    """Return what to mask: the detections `merged` and every occurrence of the known values.

    The logins `text` makes of the known surnames join `known`.
    """
    for login, _ in logins_of(text, known.surnames):
        known.add(login, "PERSON")
    occupied = [(span.start, span.end) for span in merged] + tokens
    placement = place_needles(
        text,
        haystack,
        known.sought_in(text, haystack),
        occupied,
        absorb=True,
        cross_occupied=True,
    )
    held = Ranges(tokens)
    matches = [found for found in placement.matches if not held.overlaps(found[0], found[1])]
    standing = [(span.start, span.end) for span in merged]
    for start, end, kind in known.companies.found_in(
        haystack, tokens, standing + [(start, end) for start, end, _ in matches]
    ):
        matches = [one for one in matches if not (start <= one[0] and one[1] <= end)]
        matches.append((start, end, kind))
    covered = Ranges((start, end) for start, end, _ in matches)
    kept = [span for span in merged if not covered.overlaps(span.start, span.end)]
    occurrences = matches + [
        found for found in placement.crossing if not held.overlaps(found[0], found[1])
    ]
    taken = occupied + [(start, end) for start, end, _ in occurrences]
    occurrences += form_matches(haystack, known.forms, taken, capital_tells_a_name)
    occurrences += form_matches(haystack, known.opening, taken, capital_opens_a_sentence)
    taken = occupied + [(start, end) for start, end, _ in occurrences]
    towns = towns_of_places(text, view, institutions, known.places, taken)
    occurrences += [(start, end, "LOCATION") for start, end in towns]
    found = kept + [Span(start, end, kind, 0.9, "known_value") for start, end, kind in occurrences]
    spans = merge_spans(found, text)
    # An occurrence that crosses another keeps a piece of itself as well, and a piece of a letter
    # or two became a value: "nNowak", a surname glued to the "n" of a "\n" written out in a tool's
    # JSON, lost to a company and left "n", masked from then on in every "\n" of the call.
    stray = _stray_pieces(spans, found, text)
    return [span for span in spans if (span.start, span.end) not in stray]


def _told_as_companies(merged: list[Span], text: str, known: _Known) -> list[Span]:
    """Return `merged` with each bare name of a company a company's, and note those names.

    The model reads the "Budex" of "Budex nie zapłacił" as a person as often as not, and the firm
    of "Budex S.A." then had two tokens of two types. A word that is a name of people stays one:
    "Kowalski" beside "Kowalski S.A." may be either. The full stop of a sentence the model took
    with the name is left outside it, "Umowa z Zielony Dom.".
    """
    for span in merged:
        name = company_name(text[span.start : span.end]) if span.entity_type == "ORG" else None
        if name is not None:
            known.companies.add(name, "ORG")
    if not known.companies:
        return merged
    told: list[Span] = []
    for span in merged:
        value = text[span.start : span.end]
        end = span.end - value.endswith(".")
        value = text[span.start : end]
        if (
            span.entity_type in ("PERSON", "ORG")
            and span.score < _TRUSTED_SCORE
            and known.companies.holds(value, declined=True)
            and (len(value.split()) > 1 or not reads_as_a_name(value))
        ):
            span = Span(span.start, end, "ORG", span.score, span.source)
        told.append(span)
    return told


def _resolved(detected: list[Span], text: str) -> list[Span]:
    """Return the guards' detections merged, without stray pieces, each value of one type."""
    merged = merge_spans(detected, text)
    stray = _stray_pieces(merged, detected, text)
    return _one_type_per_value(
        [span for span in merged if (span.start, span.end) not in stray], text
    )


def _absorbed(
    merged: list[Span],
    detected: list[Span],
    text: str,
    tokens: list[tuple[int, int]],
    haystack: Haystack,
) -> list[Span]:
    """Return what the text would be masked with but for the spans only added, where they differ.

    `merged` is what `detected` came to with them. A detection that would have given way to a value
    of the same text, "Jan" to "Jan Kowalski", gives way here too: remembered, it would mask every
    "Jan" of the conversation. It never gives way to a value the mapping brought, which an earlier
    message may hold only because a span was added there: "Busk" gave way to a "Busk Zdrojowy" that
    without the arbiter nobody would know, and went out on its own in the message after. Most texts
    hold no such span.
    """
    without = [span for span in detected if span.source != ADDED_SOURCE]
    if len(without) == len(detected):
        return []
    standing = _resolved(without, text)
    places = {(span.start, span.end, span.entity_type) for span in merged}
    differing = [
        span for span in standing if (span.start, span.end, span.entity_type) not in places
    ]
    if not differing:
        return []
    known = _Known()
    for span in standing:
        trusted = span.score >= _TRUSTED_SCORE
        known.remember(text[span.start : span.end], span.entity_type, trusted=trusted)
    occupied = [(span.start, span.end) for span in standing] + tokens
    placement = place_needles(
        text,
        haystack,
        known.sought_in(text, haystack),
        occupied,
        absorb=True,
        cross_occupied=True,
    )
    covered = Ranges((start, end) for start, end, _ in placement.matches)
    return [span for span in differing if not covered.overlaps(span.start, span.end)]


def _run_stage1(
    text: str,
    enabled: set[str],
    guards: list[Guard],
    existing_mapping: dict[str, str],
    allowlist: Allowlist | None,
    pseudonyms: Pseudonyms | None,
    institutions: Institutions,
) -> _Masking:
    """Detect, merge, find every known value and substitute: all of stage 1, in one thread."""
    view = detection_view(text)
    detected = detect(text, view, enabled, guards)
    haystack = Haystack.of(text, view)
    return _mask_stage1(
        text,
        detected,
        existing_mapping,
        allowlist,
        haystack,
        pseudonyms,
        view=view,
        enabled=enabled,
        institutions=institutions,
    )


def _apply_findings(
    masking: _Masking,
    findings: list[JudgeFinding],
    enabled: set[str],
    allowlist: Allowlist | None,
    institutions: Institutions,
) -> None:
    """Mask what the judge flagged on top of stage 1, by the rules stage 1 uses for known values.

    A finding is located in the masked text the way a known value is: a short one is never matched
    inside a longer word ("Kos" leaves "Kosztorys" alone), a longer one takes the whole word, and
    nothing inside an existing token is touched. All findings are applied in one pass, a token is
    allocated only for what is actually replaced, and every replacement is recorded in original
    coordinates, so `spans` describes exactly what the anonymized text hides.

    Small models often quote overlapping pieces of one name. Findings that overlap are resolved as
    two detections are, by :func:`~polanon.types.merge_spans`: masking only the longer one sent the
    first name of "Ngozi Okonkwo-Brzęczyszczykiewicz z kancelarii ..." in the clear.

    The names of courts, prosecutors' offices and public authorities stay as stage 1 left them: a
    finding placed inside one is dropped as a guard's detection would be.

    A finding quoted with the quotation marks around it is the name between them, as a guard's
    detection is (see :mod:`polanon._quotes`): "„Zorzabud”" masks every "Zorzabud" of the text,
    and the marks stay outside the token.
    """
    named = [
        (unquoted(finding.text.strip()), finding.entity_type)
        for finding in findings
        if finding.entity_type in enabled and CASED_TOKEN_RE.search(finding.text) is None
    ]
    wanted = [
        (text, entity_type)
        for text, entity_type in named
        if len(text) >= MIN_FINDING_CHARS
        and (allowlist is None or not allowlist.exempts(entity_type, text))
    ]
    masked = masking.masked
    view = detection_view(masked)
    haystack = Haystack.of(masked, view)
    placement = place_known_values(masked, haystack, wanted, _token_ranges(masked))
    found = [
        Span(start, end, entity_type, 0.5, "judge")
        for start, end, entity_type in placement.matches + placement.crossing
    ]
    found = without_institutions(found, masked, view, institutions, enabled)
    replaced = merge_spans(found, masked)
    parts: list[str] = []
    cursor = 0
    for span in replaced:
        token = masking.allocator.allocate(masked[span.start : span.end], span.entity_type)
        parts.append(masked[cursor : span.start])
        parts.append(token)
        cursor = span.end
        _count(masking.entity_counts, token)
        original_start, original_end = masking.to_original(span.start, span.end)
        masking.spans.append(Span(original_start, original_end, span.entity_type, 0.5, "judge"))
    parts.append(masked[cursor:])
    masking.masked = "".join(parts)
    masking.judge_hits += len(replaced)


def _checked(findings: object, judge: Judge) -> list[JudgeFinding]:
    """Return what a review gave, or raise TypeError, naming the judge, for no list of findings."""
    listed: list[Any] = list(findings) if isinstance(findings, Iterable) else [findings]
    wrong = [item for item in listed if not hasattr(item, "entity_type")]
    if wrong:
        raise TypeError(
            f"judge {judge.name!r} returned {type(wrong[0]).__name__}: review() returns a list of "
            "JudgeFinding(text, entity_type, reason), [] for none"
        )
    return listed


async def anonymize(
    text: str,
    *,
    enabled: set[str],
    guards: list[Guard],
    judge: Judge | None,
    existing_mapping: dict[str, str],
    judge_fallback: JudgeFallback = JudgeFallback.SEND_STAGE1,
    allowlist: Allowlist | None = None,
    pseudonyms: Pseudonyms | None = None,
    institutions: Institutions = "readable",
) -> AnonymizationResult:
    """Mask sensitive data in `text` and return the masked text plus the token mapping.

    Args:
        text: the original text, as the caller received it.
        enabled: entity types to mask, see `polanon.policy.ENTITY_TYPES`.
        guards: stage-1 detectors, run in order; their spans are merged and de-overlapped.
        judge: optional stage-2 reviewer, or None to skip stage 2.
        existing_mapping: token -> value already allocated in this conversation.
        judge_fallback: what to do when the judge fails.
        allowlist: public names left unmasked when a guard or the judge flags them as a name.
        pseudonyms: computes stable tokens, the same in every call; tokens are numbered per
            conversation without it.
        institutions: what the names of courts, prosecutors' offices and public authorities
            become; see :data:`polanon.institutions.Institutions`.

    Returns:
        An `AnonymizationResult` whose `mapping` contains both inherited and newly allocated tokens.

    Raises:
        JudgeError: when the judge fails and `judge_fallback` is `BLOCK`.
        TypeError: for an `existing_mapping` that is not a mapping of texts, and a judge whose
            review gives something else than findings.
    """
    check_text(text)
    check_mapping(existing_mapping, required=True)
    # Stage 1 is synchronous CPU work: regex over the whole document, a language model when the
    # NER guard is on, and a search for every known value. Running it inline would stop the
    # caller's event loop for as long as it takes, which on a shared server means every other
    # request waits behind one long document.
    masking = await asyncio.to_thread(
        _run_stage1, text, enabled, guards, existing_mapping, allowlist, pseudonyms, institutions
    )
    if judge is None:
        return masking.result()
    advice = ""
    try:
        review: Any = judge.review(masking.masked)
        if not inspect.isawaitable(review):
            advice = ", since its review() is a plain def: write it as async def review"
        findings = await review
    except Exception as exc:
        # The fallback is a promise about what a failing judge does, so it has to hold for a judge
        # that breaks its contract and raises something other than JudgeError, too.
        if JudgeFallback(judge_fallback) is JudgeFallback.BLOCK:
            if isinstance(exc, JudgeError):
                raise
            what = type(exc).__name__ + advice
            raise JudgeError(f"judge {judge.name!r} failed: {what}") from None
        # The judge's own words may quote what it was sent, so its name and the type are logged.
        logger.warning(
            "judge %r failed with %s: the text goes on masked by stage 1 alone",
            judge.name,
            type(exc).__name__ + advice,
        )
        masking.judge_failed = True
    else:
        _apply_findings(masking, _checked(findings, judge), enabled, allowlist, institutions)
    return masking.result()


def _anonymize_stage1(
    text: str,
    *,
    enabled: set[str],
    guards: list[Guard],
    existing_mapping: dict[str, str],
    allowlist: Allowlist | None,
    pseudonyms: Pseudonyms | None,
    institutions: Institutions,
) -> AnonymizationResult:
    """Run stage 1 in the calling thread with no event loop, for ``Anonymizer.anonymize_sync``.

    It never touches asyncio, so it works whether or not a loop is running in this thread, which is
    the case in a notebook or an async web handler that calls synchronous code.
    """
    return _run_stage1(
        text, enabled, guards, existing_mapping, allowlist, pseudonyms, institutions
    ).result()
