"""Streets whose house number is a word, or that have none.

"ul. Lipowa dwanaście", "Dorfstraße zwölf", "Via dei Tigli s.n.c.". A street with no number in
digits looks like any capitalised words, so what stands beside it tells: the number in words, the
sign for none, "b/n" or "s/n", or a postcode and its town right after it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from functools import cache

from polanon.guards._first_look import distinct_words, lowered

#: One finding: entity type, start and end.
Found = tuple[str, int, int]

_UPPER = "A-ZÀ-ÖØ-ÞĀĂĄĆČĎĐĘĚŁŃŇŐŒŘŚŠŤŮŰŹŻŽ"
#: Any letter, as a capital is one in lowercase.
_LETTER = r"[^\W\d_]"
_CAP = rf"[{_UPPER}][\w'\u2019-]{{0,40}}"

# ---------- Polish ----------

_STREET = (
    r"(?<![^\W_])(?i:ul|al|(?<!\w\.)pl|pl(?=\.)|os|ulic[aąęy]|ale(?:ja|je|i|ją|ję|jach)|plac(?:u|em)?|osiedl(?:e|a"
    r"|u))"
    rf"(?:\.\s?|\s)(?:(?:[Gg]en|[Kk]s|[Śś]w|[Pp]rof|[Dd]r|im|[{_UPPER}])\.\s)?"
    rf"(?:\d{{1,2}}\s)?{_CAP}(?:\s{_CAP}){{0,3}}"
)
_UNITS = r"(?:jeden|dwa|trzy|cztery|pięć|piec|sześć|szesc|siedem|osiem|dziewięć|dziewiec)"
_POLISH_NUMBER = (
    rf"(?i:(?:sto\s)?(?:(?:dwadzieścia|dwadziescia|trzydzieści|trzydziesci|czterdzieści"
    rf"|czterdziesci"
    rf"|(?:pięć|piec|sześć|szesc|siedem|osiem|dziewięć|dziewiec)dziesi[ąa]t)(?:\s{_UNITS})?"
    r"|(?:jede|dwa|trzy|czter|pięt|piet|szes|siedem|osiem|dziewięt|dziewiet)na[śs]cie"
    r"|dziesi[ęe][ćc]"
    rf"|{_UNITS})|sto)"
)
#: After a number in words: the end of the address or its flat. "Na ulicy Lipowej dwa auta" counts.
_ENDS = r"(?=\s*(?:\Z|[,.;:)\n]|w\s|we\s|m\.|lok|mieszk|/))"
_FLAT = (
    r"(?:\s?(?:/|m\.|m|lok\.|lokalu?|mieszkani[ea])\s?"
    rf"(?:\d{{1,4}}[A-Za-z]?|{_POLISH_NUMBER})(?!\w))?"
)
_POLISH_CODE = r"(?=\s*,?\s*\d{2}-\d{3}(?!\w))"
_NO_NUMBER = r"(?i:b\.?/?n\.?|bez\snumeru|bez\snr)(?!\w)"
#: A house in the country, known by its name: "Leśniczówka Dębina, 14-200 Iława".
_POLISH_HOUSE = (
    r"(?:Le[śs]nicz[óo]wka|Gaj[óo]wka|Dw[óo]r(?:ek)?|Pa[łl]ac|Zamek|Folwark|Siedlisko|Osada|Kolonia"
    r"|Schronisko|Pensjonat|Willa|M[łl]yn|Klasztor|Plebania|Przysi[óo][łl]ek|Zagroda|Stanica)"
)


@cache
def _polish() -> tuple[re.Pattern[str], ...]:
    return (
        re.compile(
            rf"{_STREET},?\s(?:(?i:nr|numer"
            rf"|pod\snumerem)\.?\s)?{_POLISH_NUMBER}(?!\w)(?:{_ENDS}{_FLAT}|{_POLISH_CODE})"
        ),
        re.compile(rf"{_STREET}\s(?i:nr|numer)\.?\s{_POLISH_NUMBER}(?!\w){_FLAT}"),
        re.compile(rf"{_STREET}(?:,?\s{_NO_NUMBER}|{_POLISH_CODE})"),
        re.compile(
            rf"(?<![\w-]){_CAP}(?:\s{_CAP}){{0,2}}\s(?:(?:nr"
            rf"|numer)\s)?{_POLISH_NUMBER}(?!\w){_FLAT}{_POLISH_CODE}"
        ),
        re.compile(rf"(?<![\w-]){_POLISH_HOUSE}(?:\s{_CAP}){{1,3}}{_POLISH_CODE}"),
    )


# ---------- the continent ----------

_ARTICLES = (
    r"(?:(?i:de|du|des|la|le|les|los|las|el|del|della|delle|dei|degli|di|da|dos|das|do)[ ]|(?i:l|d"
    r"|dell)['\u2019]){0,3}"
)
_BEFORE_A_NAME = (
    r"(?:(?i:rue|avenue|boulevard|chemin|impasse|all[ée]e|quai|route|cours|ruelle|viale|piazza"
    r"|corso"
    r"|vicolo|calle|avenida|paseo|plaza|camino|carretera|rua|travessa|place)|Via|VIA|Largo|Strada"
    r"|C/)"
)
_ROMANCE = rf"{_BEFORE_A_NAME}[ ]?{_ARTICLES}{_CAP}(?:[ ]{_ARTICLES}{_CAP}){{0,3}}"
_GLUED = (
    rf"(?:{_CAP}[ -]){{0,2}}[{_UPPER}][\w-]{{0,40}}(?:stra(?:ß|ss)e|str\.|gasse|weg|platz|allee"
    rf"|damm|ring"
    r"|ufer|chaussee|straat|laan|gracht|plein|kade|dijk|gatan|vägen|vej|gade)"
)
_GERMANIC = (
    rf"(?:{_GLUED}|(?:{_CAP}[ ]){{1,2}}(?:Stra(?:ß|ss)e|Allee|Gasse|Weg|Platz|Ring|Damm|Ufer)"
    rf"|(?:Am|Im|Zum|Zur|Beim|(?:An|Auf|In|Unter|Hinter|Vor)[ ]de[rnm])(?:[ ]{_CAP}){{1,2}})"
)
_CZECH = (
    rf"{_CAP}(?:[ ]{_CAP})?[ ](?:ulice|třída|náměstí|nábřeží)"
    rf"|(?:ulice|náměstí|ulica|námestie)[ ]{_CAP}"
)
#: A house that has a name: "Résidence Les Lilas", "Gutshof Lindenau", "Finca La Encina".
_HOUSE = (
    r"(?:R[ée]sidence|Villa|Ch[âa]teau|Domaine|Manoir|Gutshof|Schloss|Schlo(?:ß)|Haus|Hof"
    r"|Forsthaus|Finca"
    rf"|Casa|Cascina|Masseria|Huize|Landgoed|Mas|Quinta|Lieu-dit)(?:[ ]{_ARTICLES}{_CAP}){{1,3}}"
)
_GERMAN_NUMBER = (
    r"(?:(?:(?:ein|zwei|drei|vier|fünf|sechs|sieben|acht|neun)und)?(?:zwanzig|dreißig|vierzig"
    r"|fünfzig"
    r"|sechzig|siebzig|achtzig|neunzig)|(?:drei|vier|fünf|sech|sieb|acht|neun)zehn|eins|zwei|drei"
    r"|vier|fünf"
    r"|sechs|sieben|acht|neun|zehn|elf|zwölf|hundert)"
)
_FRENCH_NUMBER = (
    r"(?i:(?:vingt|trente|quarante|cinquante|soixante)(?:-(?:et-)?(?:une?|deux|trois|quatre|cinq"
    r"|six"
    r"|sept|huit|neuf))?|une?|deux|trois|quatre|cinq|six|sept|huit|neuf|dix(?:-(?:sept|huit"
    r"|neuf))?|onze"
    r"|douze|treize|quatorze|quinze|seize)"
)
_NONE = (
    r"(?:,?[ ](?i:s/n|s\.?n\.?c\.?|sin[ ]n[úu]mero|sans[ ]num[ée]ro"
    r"|ohne[ ](?:nummer|nr\.?|hausnummer)|o\.[ ]?nr\.?))"
)
_CODE = (
    r"(?P<code>(?:[A-Z]{1,2}-)?(?!(?:19|20)\d\d[ ][A-ZÀ-Þ][\w-]*[a-z])(?:\d{3}[ ]\d{2}"
    r"|\d{4}[ ][A-Z]{2}|\d{4}-\d{3}|\d{4,5}))[ ]{1,2}"
    rf"(?P<town>(?:(?:Bad|Sankt|St\.|Den|La|Le|Les|San|Santa|Nov[áéý])[ ])?{_CAP}"
    rf"(?:[ ](?:am|an[ ]der|im|bei|sur|sous|aan[ ]den|nad|upon)[ ]{_CAP}"
    rf"|[ ]\d{{1,2}}(?!\d))?)(?!\w)"
)
_STREETS = rf"(?:{_ROMANCE}|{_GERMANIC}|{_CZECH})"


@cache
def _foreign() -> tuple[re.Pattern[str], ...]:
    return (
        re.compile(
            rf"(?<![\w'\u2019-])(?P<street>(?:{_HOUSE},[ ])?{_STREETS}"
            rf"(?:{_NONE}|[ ](?:Nummer[ ]|Nr\.?[ ])?{_GERMAN_NUMBER})?"
            rf"|(?:{_HOUSE},[ ])?{_FRENCH_NUMBER},?[ ]{_ROMANCE}"
            rf"|{_HOUSE}),?[ ]*(?:\r?\n[ ]*)?{_CODE}"
        ),
        # A Czech postcode has a shape of its own, so any name before its comma is a street.
        re.compile(
            rf"(?<![\w'\u2019,-])(?P<street>{_CAP}(?:[ ]{_CAP})?),[ ]"
            rf"(?P<code>\d{{3}}[ ]\d{{2}})[ ]{{1,2}}(?P<town>{_CAP}(?:[ ]\d{{1,2}}(?!\d))?)(?!\w)"
        ),
        re.compile(
            rf"(?<![\w'\u2019-])(?P<street>{_GERMANIC}[ ](?:Nummer[ ]"
            rf"|Nr\.?[ ])?{_GERMAN_NUMBER})(?!\w)"
            r"(?=[ ]*(?:\Z|[,.;)\n]|in[ ]))"
        ),
        re.compile(rf"(?<![\w'\u2019-])(?P<street>{_ROMANCE}{_NONE})(?!\w)"),
        re.compile(rf"(?<![\w'\u2019-])(?P<street>{_FRENCH_NUMBER},?[ ](?=[a-z]){_ROMANCE})(?!\w)"),
    )


#: Capitalised words after a street or five digits that are neither a town nor a street.
_NO_TOWN = frozenset(
    [
        "besucher",
        "euro",
        "eur",
        "usd",
        "pln",
        "stück",
        "menschen",
        "personen",
        "einwohner",
        "seiten",
        "kunden",
        "kilometer",
        "januar",
        "februar",
        "märz",
        "april",
        "mai",
        "juni",
        "juli",
        "august",
        "september",
        "oktober",
        "november",
        "dezember",
        "uhr",
        "teilnehmer",
        "mark",
        "besuchern",
        "jahre",
        "jahren",
        "meter",
        "exemplare",
        "people",
        "users",
        "zł",
        "euros",
        "osób",
        "osoby",
        "sztuk",
        "requests",
        "records",
        "rows",
        "items",
        "points",
        "pages",
        "views",
        "kalorii",
        "kunde",
        "teilnehmern",
        "stron",
        "wierszy",
        "postgres",
        "edition",
        "remix",
        "season",
        "kč",
        "leute",
        "klienten",
        "nutzer",
        "schritte",
        "steps",
        "bytes",
        "tokens",
        "downloads",
        "visitors",
        "visiteurs",
        "personnes",
        "habitants",
        "utenti",
        "persone",
        "usuarios",
        "personas",
    ]
)
_NO_STREET = re.compile(
    r"(?i:(?:am|im|zum|zur|beim)[ ](?:jahre?|kapitel|januar|februar|märz|april|mai|juni|juli|august"
    r"|september|oktober|november|dezember|montag|dienstag|mittwoch|donnerstag|freitag|samstag"
    r"|sonntag"
    r"|abend|morgen|ende|anfang|beispiel|durchschnitt|vergleich|ergebnis|schnitt)"
    r"|tel|telefon|numer|faktura|kod|konto|zamówienie|kwota|razem|order|total|port|error|build"
    r"|wersja"
    r"|tabela|lista|projekt|wersja|kod|villa park|kontakt|fax|mobil|mobile|phone|kom|suma)\b"
)


#: What every match of a pattern holds, by the names below, in lowercase. A pattern is tried only
#: around it: tried at every capital of a text, these took a fifth of the time all the rules do.
_ANCHORS = {
    # Not after a house number in digits: the patterns end with a name right before the code.
    "polish code": (
        r"\d{2}-\d{3}(?!\w)(?<!\s\d, \d\d-\d\d\d)(?<!\s\d\d, \d\d-\d\d\d)"
        r"(?<!\s\d\d\d, \d\d-\d\d\d)"
    ),
    "polish number": (
        r"\s(?:sto|jeden|dwa|trzy|cztery|pi[ęe]|sze[śs]|siedem|osiem|dziewi|dwad|dziesi|jedena|czter"
        r"|czterna)[^\W\d_]*(?!\w|\s(?:dni|lat|miesi|proc|os[óo]b|z[łl]|tys|razy|godz))"
    ),
    "no polish number": r"\s(?:b\.?/?n|bez\s(?:nr|numeru))",
    "foreign code": rf"\d{{3}}(?: \d\d|\d [a-z]{{2}}|\d\d?)(?:-\d{{3}})? {{1,2}}{_LETTER}",
    "german number": (
        r" (?:ein|zwei|drei|vier|fünf|sech|sieb|acht|neun|zwan|zehn|elf|zwölf|hundert)[^\W\d_]*"
    ),
    "no number": r" (?:s/n|s\.?n\.?c|sin n|sans num|ohne [nh]|o\. ?nr)",
    "french number": (
        r"(?:vingt|trente|quarante|cinquante|soixante|une?|deux|trois|quatre|cinq|six|sept|huit|neuf"
        r"|dix|onze|douze|treize|quatorze|quinze|seize)[a-z-]*,? "
        r"(?=ru[ea]|ave|bou|che|imp|all|qua|rou|cou|via|pia|cor|vic|cal|pas|pla|cam|car|tra|lar|str|c/)"
    ),
}
#: A word of every anchor, looked for among the :func:`distinct_words`, which are a tenth as long.
_IN_AN_ANCHOR = {
    "polish code": r"\d{2}-\d{3}(?!\w)",
    "polish number": (
        r"(?<!\S)(?:sto(?!\w)|jeden|dwa|trzy|cztery|pi[ęe]|sze[śs]|siedem|osiem|dziewi|dwad|dziesi|jedena"
        r"|czter|czterna)"
    ),
    "no polish number": r"(?<!\S)b(?:\.?/?n|ez(?!\w))",
    "foreign code": r"(?<!\d)\d{3,5}(?!\d)",
    "german number": _ANCHORS["german number"].replace(" ", r"(?<!\S)", 1),
    "no number": r"(?<!\S)(?:s/n|s\.?n\.?c|sin(?!\w)|sans(?!\w)|ohne(?!\w)|o\.)",
    "french number": (
        r"(?<!\w)(?:ru[ea]|avenue|boulevard|chemin|impasse|all[ée]e|quai|route|cours|ruelle|viale|piazza"
        r"|corso|vicolo|calle|avenida|paseo|plaza|camino|carretera|travessa|place|via|largo|strada|c/)"
    ),
}
#: How far around its anchor a match may reach.
_BEFORE, _AFTER = 240, 90
#: Which patterns are tried around which anchors, in the order of :func:`_polish`, :func:`_foreign`.
_POLISH_ANCHORS = (
    ("polish number",),
    ("polish number",),
    ("polish code", "no polish number"),
    ("polish number",),
    ("polish code",),
)
_FOREIGN_ANCHORS = (
    ("foreign code",),
    ("foreign code",),
    ("german number",),
    ("no number",),
    ("french number",),
)
_anchor = cache(re.compile)


def _windows(lowercase: str, names: list[str]) -> Iterator[tuple[int, int]]:
    """Yield the parts of a text around the anchors, those that overlap as one."""
    found = sorted(
        match.span() for name in names for match in _anchor(_ANCHORS[name]).finditer(lowercase)
    )
    start = end = -1
    for first, last in found:
        if start < 0:
            start, end = max(0, first - _BEFORE), last + _AFTER
        elif first - _BEFORE <= end:
            end = last + _AFTER
        else:
            yield start, end
            start, end = first - _BEFORE, last + _AFTER
    if start >= 0:
        yield start, end


def _around(
    text: str, patterns: tuple[re.Pattern[str], ...], anchors: tuple[tuple[str, ...], ...]
) -> Iterator[re.Match[str]]:
    lowercase = lowered(text)
    words = distinct_words(text)
    windows = {
        names: tuple(
            _windows(lowercase, [n for n in names if _anchor(_IN_AN_ANCHOR[n]).search(words)])
        )
        for names in dict.fromkeys(anchors)
    }
    for pattern, names in zip(patterns, anchors, strict=True):
        for start, end in windows[names]:
            yield from pattern.finditer(text, start, end)


def streets_without_a_number(text: str) -> Iterator[Found]:
    """Yield the streets, and with a foreign postcode its towns, no rule with digits reads."""
    for match in _around(text, _polish(), _POLISH_ANCHORS):
        yield "ADDRESS", *match.span()
    for match in _around(text, _foreign(), _FOREIGN_ANCHORS):
        if _NO_STREET.match(match["street"]):
            continue
        if "town" in match.re.groupindex:
            if match["town"].split()[0].lower() in _NO_TOWN:
                continue
            yield "POSTAL_CODE", *match.span("code")
            yield "LOCATION", *match.span("town")
        yield "ADDRESS", *match.span("street")
