"""Addresses as people say them, and what a line of an address has that its postcode's rule misses.

"mieszka na lipowej dwanaście", "Spotkajmy się na Jagodowej 14", "at twenty-two Hollowbrook Road":
no "ul.", no postcode, and in a chat no capital either, so what is read here needs a verb of living,
a preposition or a street's own word beside it. "Masarykova 27, 60299 Brnovice" and "Calle Olmo 8 -
28995 - Olmeda" have a postcode, but one of five digits after a comma, or apart from its town.

A town is read whole as well: "8000 Aarhus C", "186 00 Praha 8", "25813 Husumer Siel".
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from functools import cache

from polanon.guards._first_look import distinct_words, ending, lowered, near
from polanon.guards._foreign_addresses import (
    _COUNTED,
    _HOUSE_ANYWHERE,
    _IN_WORDS,
    _KNOWN_STREET,
    _NOT_STREETS,
    _STREET_WORD,
)
from polanon.guards._labelled_numbers import _NR
from polanon.guards._shortened_addresses import _COUNTRIES
from polanon.guards._streets_without_a_number import (
    _CAP,
    _FLAT,
    _GERMANIC,
    _NO_STREET,
    _NO_TOWN,
    _POLISH_NUMBER,
    _ROMANCE,
    _STREET,
    _UPPER,
    Found,
)

_HOUSE = (
    r"\d{1,3}[A-Za-z]?(?:[ ]?/[ ]?\d{1,4}[A-Za-z]?|[ ]?(?:m\.?|lok\.?|mieszkania?)[ ]?\d{1,4})?"
)
#: What makes "na lipowej dwanaście" a place to go to.
_LIVES = re.compile(
    r"mieszka|zam\.|zamelduj|zameldow|adres|kurier|paczk|przesy[łl]|dostaw|dowie[źz]|podjed[źz]"
    r"|przyjed[źz]|spotka|odbi[óo]r|odbier|wynajmuj|wynaj[ęe]|jedzie|jed[źz]|czeka"
)
_NOT_AN_ADJECTIVE = (
    r"(?!(?:kolejn|ostatni|[żz]adn|jedn|ka[żz]d|ca[łl]|now|dobr|star|drug|trzeci|pierwsz|pi[ąa]t"
    r"|sz[óo]st|si[óo]dm|[óo]sm|dziewi[ąa]t|dziesi[ąa]t|jak|tak|t|tamt|moj|m|swoj|swoje|nasz|wasz|inn"
    r"|p[óo][łl]ow|p[óo][źz]niejsz|wcze[śs]niejsz|wi[ęe]ksz|mniejsz|lepsz|gorsz|nast[ęe]pn"
    r"|poprzedni|dan|obecn|lew|praw|tej)(?:ej|iej|a|ie)(?!\w))"
)
#: "dwanaście" and more: "na nowej dwa" counts two of something.
_ELEVEN_AT_LEAST = rf"(?=(?:\S*(?:na[śs]cie|dzie[śs]ci|dziesi[ąa]t)|sto)(?!\w)){_POLISH_NUMBER}"


@cache
def _in_words() -> re.Pattern[str]:
    return re.compile(
        rf"(?<!\w)(?:(?:na|przy|z|do|pod)[ ])?(?P<value>{_NOT_AN_ADJECTIVE}[^\W\d_]{{3,20}}"
        rf"(?:(?:ow|sk|ck|n|w)(?:iej|ej|a)|iej)[ ]{_ELEVEN_AT_LEAST}{_FLAT})"
        r"(?=[ ]*(?:\Z|[,.;:)!?\n]|w[ ]|we[ ]|o[ ]|i[ ]|m[ ]))"
    )


@cache
def _after_a_preposition() -> re.Pattern[str]:
    """Match "na Jagodowej 14", at the end of what it says and not before what it counts."""
    return re.compile(
        rf"(?<!\w)(?:na|przy|z|od|do)[ ](?P<value>(?!(?:Kolejn|Now|Drug|Pierwsz|Ostatni|Wersj)"
        rf"(?:ej|iej)[ ])(?=[{_UPPER}])[^\W\d_]{{4,20}}(?:skiej|ckiej|owej|nej|wej|tej|mej|rej"
        rf"|łej|iej|szej)"
        rf"(?:[ ][{_UPPER}][^\W\d_]{{2,20}}ej)?[ ]{_HOUSE})(?![\w/]|[.,:-]\d)"
        r"(?=[ ]*(?:\Z|[,.;)!?\n]|(?:w|we|o|i|oraz|jest|są|czy|jutro|dzi[śs]|dzisiaj)[ ]))"
    )


@cache
def _town_after_words() -> re.Pattern[str]:
    return re.compile(
        rf"{_STREET},?\s(?:(?:nr|numer)\.?\s)?{_POLISH_NUMBER}(?!\w)(?:,?\s(?:mieszkanie|m\.|lok\.)\s"
        rf"(?:{_POLISH_NUMBER}|\d{{1,4}}))?,?\swe?\s(?P<town>{_CAP}(?:\s{_CAP})?)"
    )


@cache
def _english_in_words() -> re.Pattern[str]:
    # "one Abbey Road shop" counts, so a small number needs "at" before it.
    return re.compile(
        rf"(?<![\w-])(?P<value>(?:(?<=at )|(?=[A-Za-z]+(?:teen|ty|-[a-z]+)[ ]|eleven|twelve))"
        rf"(?i:{_IN_WORDS})(?:[ ]{_CAP}){{1,2}}[ ](?:Street|St|Road|Rd|Avenue|Ave|Lane|Drive|Close"
        r"|Crescent|Terrace|Gardens|Grove|Mews|Way|Square|Court|Place)(?!\w))"
    )


#: A Czech or a Slovak street is an adjective: "Masarykova", "Dlouhá", "Hlavní".
_CZECH_STREET = re.compile(
    rf"(?<![\w'\u2019-])(?P<street>(?:{_CAP}[ ])?[{_UPPER}][^\W\d_]{{2,24}}(?:ova|[áíé])[ ]"
    rf"\d{{1,4}}[a-z]?(?:/\d{{1,4}}[a-z]?)?),?[ ]*(?:\r?\n[ ]*)?"
    rf"(?P<code>\d{{3}} ?\d{{2}})[ ]{{1,2}}"
    rf"(?P<town>{_CAP})(?=[ ]*(?:\Z|[\n\r,.;)|]|\d{{1,2}}(?!\d)|-|[ ][{_UPPER}]))"
)
_SIGN = r"[ ]*[|\u00b7\u2022\u2013-][ ]*"
#: "Am Alten Hafen 6 | 28195 Bremhaven" and "Calle Olmo 8 - 28995 - Olmeda".
_BETWEEN_SIGNS = re.compile(
    rf"(?P<before>{_SIGN}|,?[ ]+)(?P<code>(?:[A-Z]{{1,2}}-)?\d{{4,5}})(?P<after>{_SIGN}|[ ])"
    rf"(?P<town>{_CAP}(?:[ ]{_CAP})?(?:-[^\W\d_]+)*)(?=[ ]*(?:\Z|[\n\r|;,\u00b7\u2022\u2013]|"
    rf"(?<=[ ])-|\([A-Z]{{2}}\)))"
)


#: The same with no house number, or with one a comma and a letter part from the street.
@cache
def _other_street() -> re.Pattern[str]:
    return re.compile(
        rf"(?<![\w'\u2019-])(?:{_ROMANCE}|{_GERMANIC})(?:,?[ ]\d{{1,4}}(?:/[A-Z\d]{{1,3}})?)?(?!\w)"
    )


#: A Polish address in the cells of a row, "Składowa 77 | 88-263 | Rzeczniów", and one with the
#: street after its town: "23-618 Podgajek, Przemysłowa 3C".
_POLISH_CELLS = re.compile(
    rf"(?<=[|;])[ ]*(?P<street>{_CAP}(?:[ ]{_CAP}){{0,2}}[ ]{_HOUSE}){_SIGN}"
    rf"(?P<code>\d{{2}}-\d{{3}})"
    rf"(?:{_SIGN}|[ ])(?P<town>{_CAP}(?:[ ]{_CAP})?)(?=[ ]*(?:\Z|[\n\r|;,]))"
)
_AFTER_ITS_TOWN = re.compile(
    rf"(?<!\d)\d{{2}}-\d{{3}}[ ]{_CAP}(?:[ ]{_CAP})?,[ ](?P<street>{_CAP}"
    rf"(?:[ ]{_CAP}){{0,2}}[ ]{_HOUSE})"
    r"(?=[ ]*(?:\Z|[\n\r,;.|)]))"
)
#: "adres likwidatora: Kopernikowska 118 lok. 4, Zagórzany Leśne."
_ADDRESS_OF = re.compile(
    rf"(?<!\w)(?i:adres)(?![ ](?i:stron|ip|mac|url|www|e-?mail|mail|serwer|sieci|pami|bramk"
    rf"|host))(?:[ ][^\W\d_]{{3,20}}){{1,3}}[ ]?:[ ](?P<street>{_CAP}"
    rf"(?:[ ]{_CAP}){{0,2}}[ ]{_HOUSE})"
    rf"(?:,[ ](?P<town>{_CAP}(?:[ ]{_CAP})?))?(?=[ ]*(?:\Z|[\n\r,;.)]))"
)
_LIVES_IN = re.compile(
    rf"(?<!\w)(?i:(?:za)?mieszka(?:m|my|j[ąa]|[łl]\w{{0,3}}|j[ąa]c\w{{1,3}})?)[ ]we?[ ]"
    r"(?!(?i:pols\w+|niemcz\w+|europ\w+|angli\w+|holandi\w+|czech\w*|ukrain\w+|francj\w+|hiszpani\w+"
    r"|w[łl]osz\w+|norwegi\w+|szwecj\w+|stanach|stany|usa|uk|ue|dom\w*|blok\w*|pokoj\w*|akademik\w*|hotel\w*|centrum)(?!\w))"
    rf"(?P<town>{_CAP}(?:[ ]{_CAP})?)"
)
#: The town that ends an address without a postcode: "ul. Wodna 1, Garbatówek".
_TOWN_AT_THE_END = re.compile(
    rf"(?<!\w)(?i:ul|al|pl|os)\.[ ]?{_CAP}(?:[ ]{_CAP}){{0,2}}[ ]{_HOUSE},[ ]"
    r"(?!(?i:recepcja|parter|biuro|lokal|pi[ęe]tro|klatka|hala|budynek|wej[śs]cie|brama|magazyn|sala"
    r"|pok[óo]j|poland|polska|tel|telefon|email|fax|nip|regon|krs|pesel|godz\w*|tak|nie|dzia[łl]|domofon)(?!\w))"
    rf"(?P<town>{_CAP})(?=[ ]*(?:\Z|[\n\r]|\.[ ]*(?:\Z|\n)))"
)


@cache
def _german_street() -> re.Pattern[str]:
    return re.compile(
        rf"(?<![\w-])(?:(?:Am|Im|Zum|Zur|Beim|(?:An|Auf|In|Unter|Hinter|Vor)[ ]de[rnm])"
        rf"(?:[ ]{_CAP}){{1,3}})[ ]{_HOUSE_ANYWHERE}"
    )


#: "Rue des Tilleuls, 2099 Anvers-Port": four digits after a street are its house or a postcode,
#: and the town after them, the end of its line, is one either way.
@cache
def _town_after_a_street() -> re.Pattern[str]:
    return re.compile(
        rf"(?<![\w'\u2019-])(?P<street>{_ROMANCE}|{_GERMANIC}),[ ](?P<code>\d{{4,5}})[ ]"
        rf"(?P<town>{_CAP})(?=[ ]*(?:\Z|[\n\r.;)|]))"
    )


#: "27, Hollow Lane, Ashbrook AB4 1TX".
@cache
def _number_and_comma() -> re.Pattern[str]:
    return re.compile(
        rf"(?<![\w.,/-])(?P<street>\d{{1,4}}[A-Za-z]?,[ ]"
        rf"(?:{_CAP}[ ]){{1,3}}{_STREET_WORD.pattern})"
        r"(?=,?\s[^\n\d]{0,60}\n?[^\n\d]{0,40}(?<!\w)[A-Z]{1,2}\d[A-Z\d]?[ ]\d[A-Z]{2}(?!\w))"
    )


#: "Ulica i numer: Zakopiańska Boczna 112c", "miejsc. PIŃCZEWO", "nr domu" apart.
_STREET_AND_NUMBER = re.compile(
    rf"(?<!\w)(?i:ulica|ul\.|street)[ ]?(?i:i|/|,|\+|oraz|and|z)[ ]?(?i:{_NR}|number|no\.?|numerem)"
    r"(?:[ ](?i:domu|budynku|lokalu|mieszkania)(?:[ ]?/[ ]?[^\W\d_]{3,12})?)?[ \t]*:[ \t]*"
    r"(?:\r?\n[ \t]*)?"
    rf"(?P<value>(?=[{_UPPER}\d])[^\n,;:|\d]{{0,3}}[^\n,;:|]{{2,50}}?[ ]{_HOUSE})(?=[ \t]*"
    rf"(?:\Z|[\n\r,;|]))"
)
_SHORT_TOWN = re.compile(
    rf"(?<!\w)(?i:miejsc\.)[ ]?:?[ ]?(?P<town>{_CAP}(?:[ ]{_CAP}){{0,2}})(?=[ ]*(?:\Z|[\n\r,;.|]))"
)

#: What a town's name goes on with: a district's number or letter, "CEDEX", or a second word that
#: ends the address.
_REST_OF_A_TOWN = re.compile(
    r"[ ](?:(?:CEDEX|Cedex)(?:[ ]\d{1,2})?(?!\w)|\d{1,2}(?=[ ]*(?:\Z|[\n\r,;.)|]))"
    rf"|[A-Z]{{1,2}}(?=[ ]*(?:\Z|[\n\r,;.)|]))|\([A-Z][\w. ]{{1,20}}\)"
    rf"|(?!{_COUNTRIES}(?!\w))(?!(?i:tel|fax|nip|vat|regon|krs|phone|mobil|mobile|kom|email|e-mail|www"
    r"|italy|poland|polska|pologne|polen|uk|usa|eu|attn|kontakt|contact|web|ico|dic|bank|iban|germany"
    rf"|dost|lok|os|ul|al)(?!\w)){_CAP}(?=[ ]*(?:\Z|[\n\r,;.)|])))"
)


def rest_of_a_town(text: str, end: int) -> int:
    """Return where the name of a town that starts before `end` ends: "8000 Aarhus C"."""
    match = _REST_OF_A_TOWN.match(text, end)
    if match is None or match[0].strip().lower() in _COUNTED:
        return end
    return match.end()


def _is_no_place(street: str, town: str) -> bool:
    first = town.split()[0].lower() if town else ""
    return (
        street.split()[0].lower() in _NOT_STREETS
        or _NO_STREET.match(street) is not None
        or first in _NO_TOWN
        or first in _COUNTED
    )


def spoken_addresses(text: str) -> Iterator[Found]:
    """Yield the streets, postcodes and towns the rules of this module find."""
    lowercase, words = lowered(text), distinct_words(text)
    if _LIVES.search(lowercase) is not None:
        for match in near(_OVER_TEN, _in_words(), text, 70):
            if _LIVES.search(lowercase, max(0, match.start() - 80), match.end() + 40):
                yield "ADDRESS", *match.span("value")
    if "ej " in lowercase:
        for match in _after_a_preposition().finditer(text):
            yield "ADDRESS", *match.span("value")
    if any(piece in words for piece in _NUMBERS_IN_WORDS):
        for match in _town_after_words().finditer(text):
            yield "LOCATION", *match.span("town")
    if any(road in text for road in _ROADS):
        for match in near(_ENGLISH_NUMBERS, _english_in_words(), text, 30):
            yield "ADDRESS", *match.span("value")
    if "numer" in words or "nr" in words or "number" in words or "no" in words:
        for match in near(("ulica", "ul.", "street"), _STREET_AND_NUMBER, text, 10):
            yield "ADDRESS", *match.span("value")
    if "miejsc." in words:
        for match in _SHORT_TOWN.finditer(text):
            yield "LOCATION", *match.span("town")
    if "adres" in words:
        for match in near(("adres",), _ADDRESS_OF, text, 5):
            if _is_no_place(match["street"], ""):
                continue
            yield "ADDRESS", *match.span("street")
            if match["town"]:
                yield "LOCATION", *match.span("town")
    if "mieszka" in words:
        for match in near(("mieszka",), _LIVES_IN, text, 10):
            yield "LOCATION", *match.span("town")
    for match in near(("ul.", "al.", "pl.", "os."), _TOWN_AT_THE_END, text, 3):
        yield "LOCATION", *match.span("town")
    if _POLISH_CODE.search(text) is not None:
        for match in _POLISH_CELLS.finditer(text):
            yield from _parts(match)
        for match in _AFTER_ITS_TOWN.finditer(text):
            if not _is_no_place(match["street"], ""):
                yield "ADDRESS", *match.span("street")
    british = [match.start() for match in _BRITISH_CODE.finditer(text)]
    for match in ending(british, _number_and_comma(), text, 180):
        yield "ADDRESS", *match.span("street")
    codes = [match.start() for match in _A_CODE.finditer(text)]
    for match in ending(codes, _CZECH_STREET, text, 80):
        yield from _parts(match)
    codes = [
        at
        if (country := _ITS_COUNTRY.search(text, max(0, at - 3), at)) is None
        else country.start()
        for at in codes
    ]
    after_commas = [at for at in codes if text[at - 2 : at] == ", "]
    for match in ending(after_commas, _town_after_a_street(), text, 120):
        if not _is_no_place(match["street"], match["town"]):
            yield from _parts(match)
    for at in codes:
        before = _SIGN_BEFORE.search(text, max(0, at - 6), at)
        code = before and _BETWEEN_SIGNS.match(text, before.start())
        if not code:
            continue
        if not (code["before"].strip(" ,") or code["after"].strip()):
            continue
        start = max(0, code.start() - 90)
        for street in (_KNOWN_STREET, _german_street(), _other_street()):
            for match in street.finditer(text, start, code.start()):
                if match.end() == code.start() and not _is_no_place(match[0], code["town"]):
                    yield "ADDRESS", *match.span()
                    yield "POSTAL_CODE", *code.span("code")
                    yield "LOCATION", *code.span("town")


def _parts(match: re.Match[str]) -> Iterator[Found]:
    if _is_no_place(match["street"], match["town"]):
        return
    yield "ADDRESS", *match.span("street")
    yield "POSTAL_CODE", *match.span("code")
    yield "LOCATION", *match.span("town")


#: What may stand between a street and its postcode.
_SIGN_BEFORE = re.compile(rf"(?:{_SIGN}|,?[ ]+)\Z")
#: What the names of the streets end with, and what the numbers above ten, or after "at", hold.
_ROADS = (
    *(" Street", " St", " Road", " Rd", " Avenue", " Ave", " Lane", " Drive", " Close", " Way"),
    *(" Crescent", " Terrace", " Gardens", " Grove", " Mews", " Square", " Court", " Place"),
)
_ENGLISH_NUMBERS = ("at ", "teen", "ty ", "ty-", "eleven", "twelve")
#: What every number written in words holds a piece of, "dwa", "jedenaście", "sto".
_NUMBERS_IN_WORDS = (
    *("jede", "dwa", "dwi", "trzy", "czter", "pię", "pie", "sze", "siedem", "osiem", "dziew"),
    *("dzies", "sto"),
)
_OVER_TEN = ("naście", "nascie", "dzieści", "dziesci", "dziesią", "dziesia", " sto")
_POLISH_CODE = re.compile(r"\d\d-\d{3}(?!\d)")
#: Where a postcode may stand, read for a digit first, as few places have one: before a town, with
#: a sign between them or not, or the second half of a British one.
_A_CODE = re.compile(
    rf"\d{{3}}[ ]?\d{{1,2}}(?=[ ]*(?:\r?\n|[|\u00b7\u2022\u2013-])?[ ]*[{_UPPER}])"
)
_ITS_COUNTRY = re.compile(r"(?<!\w)[A-Z]{1,2}-\Z")
_BRITISH_CODE = re.compile(r"[ ]\d[A-Z]{2}(?!\w)")
