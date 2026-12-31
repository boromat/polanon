"""The registration of a car, Polish or not, after its label or beside the car it stands on.

A plate has no checksum and looks like a product's code, so its shape counts only after a word that
names a plate, "nr rej.", "Kennzeichen:", "SPZ", or, where the shape is a strict one, close after
a word for a car: "samochód Skoda TKI 4417A". Several stand in a list, a tractor's and a trailer's.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from functools import cache

from polanon.guards._first_look import distinct_words, may_hold
from polanon.guards._labelled_numbers import Found

#: What opens a number that is no plate: documents, amounts, standards, makes and measures.
_NO_AREA = (
    r"(?!(?:FV|FA|FS|FZ|FK|FP|PF|PA|KP|KW|WZ|PZ|RW|PW|ZK|ZD|ZW|ZO|RK|WB|NK|PLN|EUR|USD|GBP|CHF|CZK"
    r"|SEK|NOK|DKK|HUF|UAH|RON|KRS|NIP|VAT|ISO|IEC|DIN|PN|EN|RFC|SN|GPS|EAN|DMC|BDO|BMW|DAF|KIA"
    r"|OC|AC"
    r"|TAK|NIE|NR|OWU|SKU|UE|EU|WE|PKD|TDI|LPG|CNG|KM|DO|OD|ZA|NA|PO(?= 20[0-3]\d\b))(?![A-Z])"
    # Letters on both sides are a plate of France, Italy or Slovakia: "FK 482 RT".
    r"(?![ -]?\d{3}[ -]?[A-Z]{2}(?!\w)))"
)
#: The groups a Polish plate has after its district, two letters or three.
_POLISH = (
    r"(?:[BCDEFGHKLNOPRSTUWZ][A-Z][ -]?(?:\d{5}|\d{4}[A-Z]|\d{3}[A-Z]{2}|\d[A-Z]\d{3}"
    r"|\d[A-Z]{2}\d{2})"
    r"|[BCDEFGHKLNOPRSTUWZ][A-Z]{2}[ -]?(?:[A-Z]\d{3}|\d{2}[A-Z]{2}|\d[A-Z]\d{2}|\d{2}[A-Z]\d"
    r"|\d[A-Z]{2}\d|[A-Z]{2}\d{2}|\d{5}|\d{4}[A-Z]|\d{3}[A-Z]{2}))"
)
_CYRILLIC = "АВЕІКМНОРСТХ"  # noqa: RUF001
#: Shapes that are hardly anything else: German with its hyphen, British, French, Ukrainian.
_STRICT = (
    rf"{_POLISH}|(?!4X4)\d[A-Z][A-Z\d] \d{{4}}|[A-ZÄÖÜ]{{1,3}}-[A-Z]{{1,2}} ?\d{{1,4}}[EH]?"
    rf"|[A-Z]{{2}}\d{{2}} [A-Z]{{3}}"
    rf"|[A-Z]{{2}}-\d{{3}}-[A-Z]{{2}}|[A-Z{_CYRILLIC}]{{2}} ?\d{{4}} ?[A-Z{_CYRILLIC}]{{2}}"
)
_ANY = (
    rf"{_STRICT}|[A-ZÄÖÜ]{{1,3}}[ :-][A-Z]{{1,2}}[ -]?\d{{1,4}}[EH]?"  # B AB 1234
    r"|[A-Z]{2}\d{2} ?[A-Z]{3}|[A-Z]\d{1,3} ?[A-Z]{3}"  # AB12 CDE
    r"|[A-Z]{2}[ -]?\d{3}[ -]?[A-Z]{2}"  # AA-123-BB, BA123CD
    r"|\d[A-Z][A-Z0-9][ -]?\d{4}"  # 1AB 2345
    r"|[A-Z]{3}[ -]?\d{2}[A-Z0-9]|[A-Z]{3}[ -]\d{4}|\d[A-Z]{3}\d{3}"  # ABC 123, 7ABC123
    r"|(?:[A-Z]{1,3}|\d{1,3})-(?:[A-Z]{2,3}|\d{2,3})-(?:[A-Z]{1,2}|\d{1,2})"  # 12-AB-34
    r"|\d{4}[ -]?[A-Z]{3}|[A-Z]{2} ?\d{2} ?\d{3}|[A-Z]{1,2}[ -]\d{1,5} ?[A-Z]{1,3}"  # 1234 ABC
    r"|[A-Z]{1,2}[ -]?\d{2,3}[ -]?[A-Z]{3}|\d{4} ?[A-Z]{2}-\d"
    r"|R[ -]?\d{4}[ -]?[BCDFGHJ-NPR-TV-Z]{3}"  # a Spanish trailer
    r"|[A-Z]\d [A-Z][A-Z0-9]{2,4}"  # a Polish one of its owner's choice: K1 KISEL
)
_END = r"(?![\w/-]|[.,]\d)"

_NR = r"(?:nr|numer\w{0,3})\b\.?"
#: Whose the plate is, in lowercase, between its label and the value.
_WHOSE = r"(?:\s(?!do\b|od\b|na\b|za\b)[a-ząćęłńóśźż]{1,20}(?:/[a-ząćęłńóśźż]{2,20})?){0,3}"
_SEP = r"(?:\s?[:(=\u2013-])?\s{0,3}[\"„(]?"
#: Words that name a plate and nothing else.
_LABEL = (
    rf"(?:(?i:{_NR}\s*rej(?:\.|estracyjn\w{{1,3}}|\b)|tablic\w{{0,3}}(?:\s+rejestracyjn\w{{1,3}})?"
    rf"(?:\s+(?:o\s+)?{_NR})?|blach(?:y|ach|ami)){_WHOSE}"
    r"|(?i:(?:kfz-?|amtl(?:iches|\.)\s+)?kennzeichen(?:\s+(?:lautet|ist))?"
    r"|(?:licen[cs]e|number|registration)[ -]plates?(?:\s+(?:no\b\.?|number|is))?"
    r"|(?:plaque\s+(?:d['\u2019])?|num[ée]ro\s+d['\u2019])?immatricul(?:ation|[ée]e?)"
    r"|kenteken(?:nummer)?"
    r"|\btarga(?:\s+del(?:la|l['\u2019])?\s?[^\W\d_]{3,15})?|\bplates(?=\s[A-Z])|matr[íi]cula(?:\s+de(?:l|\s+la)\s+[^\W\d_]{3,15})?|nummerpl(?:ade|åt|ate)|registreringsnummer"
    r"|номер\w{0,3}(?:\s+(?:авто|знак)\w{0,6})?|(?:держ|гос)\w{0,8}\s?номер))"  # noqa: RUF001
)
#: Words that name other registers too, "registration no.", "RZ". Only a strict shape counts.
_LOOSE_LABEL = (
    r"(?:(?i:(?<!daty )(?<!data )(?<!datę )\brejestracj(?:a|i|ę|ą)(?:\s+(?:pojazdu|auta"
    r"|samochodu))?"
    r"|(?:vehicle\s+)?reg(?:istration|\.)(?:\s+(?:mark|no\b\.?|number))?)|RZ|SPZ|ŠPZ|E[ČC]V?)"
)
_LOOSE = (
    rf"{_STRICT}|[A-Z]{{2}}\d{{2}} ?[A-Z]{{3}}|\d[A-Z][A-Z0-9][ -]?\d{{4}}"
    rf"|[A-Z]{{2}}[ -]?\d{{3}}[ -]?[A-Z]{{2}}"
)
_CAR = (
    r"(?i:samoch[óo]d\w{0,3}|aut(?:o|a|em|u|cie)|pojazd\w{0,3}|ci[ąa]gnik\w{0,3}|naczep\w{1,2}"
    r"|przyczep\w{1,2}|motocykl\w{0,3}|furgon\w{0,4}|vozid\w{1,3}|ci[ęe][żz]ar[óo]wk\w{1,2}"
    r"|bus(?:em|a|ie)"
    r"|taks[óo]wk\w{1,2}|numerach|car|vehicle|van|truck|lorry|[PL]KW|fahrzeugs?|wagen|voiture"
    r"|v[ée]hicule)"
)

#: Between a car and a plate, a word whose number it is instead: "numer seryjny pojazdu SN12345".
_OF_ANOTHER = (
    r"(?i:seryjn|testow|faktur|polis|um[oó]w|szkod|zam[óo]wi|zlece|\btype?\b|model|wersj|norm"
    r"|serial|cz[ęe][śs]c"
    r"|part\b|\bkod|kateg|silnik|order|invoice)"
)

#: Makes that are no other word. After one a plate is read as after "samochód", in lowercase and
#: together too: "mój passat dw0417z". After "blachy" one in lowercase may stand in two parts.
_MAKE = (
    r"(?i:passat|octavi[aęi]|[šs]kod[aęy]|audi|opl(?:a|em)|opel|ford\w{0,2}|fiat\w{0,2}|toyot[aęy]"
    r"|bmw|mercedes\w{0,2}|sprinter\w{0,2}|renault\w{0,2}|peugeot\w{0,2}|citro[eë]n\w{0,2}|hyundai"
    r"|mazd[aęy]|volvo|daci[aęi]|iveco|scani[aęi]|volkswagen\w{0,2}|nissan\w{0,2}|suzuki|aut(?:o|a|em)"
    r"|samoch[óo]d(?:u|em)?)"
)
_LOWERCASE_PLATE = (
    r"(?:[bcdefghklnoprstuwz][a-z]{1,2}(?=[a-z\d]{0,3}\d[a-z\d]{0,3}[a-z]|\d{5})\d[a-z\d]{3,4}"
    r"|[bcdefghklnoprstuwz][a-z]{2}[a-z]\d{3})"
)
#: In two parts the second has a letter, as "tablice za 12345 zł" is an amount.
_LOWERCASE_IN_PARTS = (
    r"[bcdefghklnoprstuwz][a-z]{1,2} (?=\d{0,4}[a-z])(?=(?:[a-z]?\d){2})[a-z\d]{4,5}"
)
_LOWERCASE_END = r"(?![\w/-]|[.,]\d|\.[a-z])"
MAKE_WORDS: tuple[str | re.Pattern[str], ...] = (
    "passat", "octavi", "skod", "škod", "audi", "opla", "oplem", "opel", "ford", "fiat", "toyot",
    "bmw", "mercedes", "sprinter", "renault", "peugeot", "citroen", "citroën", "hyundai", "mazd",
    "volvo", "daci", "iveco", "scani", "volkswagen", "nissan", "suzuki", "auto", "auta", "autem",
    "samoch",
)  # fmt: skip
_beside_a_make = cache(
    lambda: re.compile(
        rf"(?<!\w){_MAKE}(?!\w)(?:(?!\.\s|{_OF_ANOTHER})[^\n;\d]){{0,25}}?(?<![\w./-])"
        rf"(?P<value>{_NO_AREA}{_POLISH}{_END}|{_LOWERCASE_PLATE}{_LOWERCASE_END})"
    )
)
_in_lowercase = cache(
    lambda: re.compile(
        r"(?<!\w)(?i:blach(?:y|ach|ami)|tablic\w{0,3}|(?:nr|numer)\.?\s?rej(?:\.|estracyjn\w{1,3}|\b)"
        rf"|rejestracj[aięą]){_WHOSE}{_SEP}(?<![^\W_])"
        rf"(?P<value>{_LOWERCASE_PLATE}|{_LOWERCASE_IN_PARTS}){_LOWERCASE_END}"
    )
)
#: "Ford Transit, rej. ZKO 47HE". "rej." is a register and a district as well.
_shortly = cache(
    lambda: re.compile(rf"(?<!\w)(?i:rej\.)\s?:?\s?(?P<value>{_NO_AREA}{_POLISH}{_END})")
)

#: What joins the plates of a list: "TKI 4417A / TKI 1204P", "KR 4417A oraz KR 1204P".
_JOINT = (
    r"\s?(?:,|;|/|\+|\b(?:i|oraz|and|und|et|a)\b)\s?"
    r"(?:(?i:nr\.?\s*rej\.?|naczep\w|przyczep\w|(?:semir)?remolque|remorque|rimorchio|anhänger"
    r"|trailer)\s*:?\s?)?"
)

#: What every match of the three patterns below holds, looked for in the words of a text.
# fmt: off
LABEL_WORDS: tuple[str | re.Pattern[str], ...] = (
    re.compile(r"rej(?:\.|estracyj|(?!\w))"),
    "tablic", "blach", "kennzeichen", "plate", "immatricul", "kenteken",
    "targa", "matrícula", "matricula", "nummerpl", "registreringsnummer",
    "номер",
)
LOOSE_WORDS: tuple[str | re.Pattern[str], ...] = (
    "rejestracj",
    re.compile(r"(?<!\w)(?:reg\.|(?:registration|rz|[sš]pz|e[čc]v?)(?!\w))"),
)
CAR_WORDS: tuple[str | re.Pattern[str], ...] = (
    "samoch", "pojazd", "ciągnik", "ciagnik", "naczep", "przyczep",
    "motocykl", "furgon", "żarówk", "żarowk", "zarówk", "zarowk",
    "taksów", "taksow", "vozid", "numerach", "vehicle", "truck", "lorry",
    "fahrzeug", "voiture", "véhicule",
    re.compile(r"(?<!\w)(?:aut(?:o|a|em|u|cie)|bus(?:em|a|ie)|car|van|[pl]kw|wagen)(?!\w)"),
)

# fmt: on
IN_LOWERCASE_WORDS: tuple[str, ...] = ("blach", "tablic", "rej")
#: How far before a plate its label may start.
_REACH = 130
#: More than any plate has signs, with what may not follow one.
_LONGEST = 24
_shaped = cache(lambda: re.compile(rf"(?<![^\W_])(?={_NO_AREA}(?:{_ANY}){_END})"))
_foreign = cache(lambda: re.compile(rf"{_NO_AREA}(?:{_ANY}){_END}"))
_labelled = cache(
    lambda: re.compile(rf"(?<!\w){_LABEL}{_SEP}(?<![^\W_])(?={_NO_AREA}(?:{_ANY}){_END})")
)
_loosely = cache(
    lambda: re.compile(rf"(?<!\w){_LOOSE_LABEL}{_SEP}(?<![^\W_])(?={_NO_AREA}(?:{_LOOSE}){_END})")
)
_beside_a_car = cache(
    lambda: re.compile(
        rf"(?<!\w){_CAR}\b(?:(?!\.\s|{_OF_ANOTHER})[^\n;]){{0,60}}?(?<![\w./-])(?={_NO_AREA}(?:{_STRICT}){_END})"
    )
)
_next = cache(lambda: re.compile(rf"{_JOINT}(?={_NO_AREA}(?:{_ANY}){_END})"))


#: An answer in a chat that opens with a plate: "[14:03] Ola: TKI 4K82J, TKI 72918". Asked for by
#: name, a Polish one may be typed in any order of its letters and digits.
_TYPED = rf"(?:{_STRICT}|[BCDEFGHKLNOPRSTUWZ][A-Z]{{1,2}} (?=[A-Z]*\d[A-Z]*\d)[A-Z\d]{{4,5}})"
_ANSWER = cache(
    lambda: re.compile(
        r"(?m)^[ \t]*(?:\[[^\]\n]{1,20}\][ ]?)?(?:[^\W\d_]{1,20}(?:[ ][^\W\d_]{1,20})?:[ ])?"
        rf"(?={_NO_AREA}{_TYPED}{_END})[^\n]*"
    )
)
_IN_AN_ANSWER = cache(lambda: re.compile(rf"(?<![\w./-]){_NO_AREA}{_TYPED}{_END}"))
_ASKED = cache(lambda: re.compile(rf"(?i:blach|tablic|rejestrac|nr\s*rej)|(?<!\w){_CAR}\b"))
#: How many characters before the answer its question may start.
_QUESTION = 200


def is_a_plate(value: str) -> bool:
    """Whether the value of a field for a plate is one of any country."""
    return _foreign().fullmatch(value) is not None


#: The plates of a lorry and its trailer, of one area: "CBZ 18FL / CBZ 402P".
_PAIR = re.compile(
    rf"(?<![\w-]){_NO_AREA}(?P<area>[BCDEFGHKLNOPRSTUWZ][A-Z]{{1,2}}) "
    rf"(?=[A-Z]*\d[A-Z]*\d)[A-Z\d]{{4,5}} ?/ ?"
    r"(?P<value>(?P=area) (?=[A-Z]*\d[A-Z]*\d)[A-Z\d]{4,5})(?![\w/-])"
)


def plates(text: str, enabled: set[str]) -> Iterator[Found]:
    """Yield every registration after its label or beside its car, and those listed after it."""
    if "PLATE" not in enabled:
        return
    words = distinct_words(text)
    if "\n" in text and (may_hold(LABEL_WORDS, text, words) or may_hold(CAR_WORDS, text, words)):
        for answer in _ANSWER().finditer(text):
            # Two lines above at most: what was asked, and an answer before this one.
            before = text[max(0, answer.start() - _QUESTION) : answer.start()].split("\n")[-3:]
            if _ASKED().search("\n".join(before)) is not None:
                for given in _IN_AN_ANSWER().finditer(text, *answer.span()):
                    yield "PLATE", *given.span()
    if "/" in text and may_hold(CAR_WORDS, text, words):
        for pair in _PAIR.finditer(text):
            yield "PLATE", *pair.span("value")
    for alone, needed in (
        (_beside_a_make, MAKE_WORDS),
        (_in_lowercase, IN_LOWERCASE_WORDS),
        (_shortly, ("rej.",)),
    ):
        if may_hold(needed, text, words):
            for match in alone().finditer(text):
                yield "PLATE", *match.span("value")
                joint = _next().match(text, match.end("value"))
                while joint is not None and (value := _foreign().match(text, joint.end())):
                    yield "PLATE", *value.span()
                    joint = _next().match(text, value.end())
    for labels, needed in (
        (_labelled, LABEL_WORDS),
        (_loosely, LOOSE_WORDS),
        (_beside_a_car, CAR_WORDS),
    ):
        if not may_hold(needed, text, words):
            continue
        # Read from the plates back to their labels: a text has few of the first.
        for near in _shaped().finditer(text):
            for label in labels().finditer(
                text, max(0, near.start() - _REACH), near.end() + _LONGEST
            ):
                at: int | None = label.end()
                while at is not None:
                    value = _foreign().match(text, at)
                    if value is None:
                        break
                    yield "PLATE", *value.span()
                    joint = _next().match(text, value.end())
                    at = None if joint is None else joint.end()
