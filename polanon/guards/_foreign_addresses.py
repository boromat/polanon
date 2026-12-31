"""Foreign addresses, read outwards from their postcode.

A street without a street's word in it, "Am Alten Markt 5" or "12 The Green", is a capitalised
phrase and a number, the shape of "Windows 11" and "Chapter 7". A town is one capitalised word. The
postcode is what tells them: in Germany it stands between the street and the town, in Britain and
America after both. So each reader here starts from a postcode in its official shape and looks at
the words beside it, a line above too, where an address block has them.

What is read where no postcode stands is compiled at its first use, to keep the import short.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from functools import cache

from polanon.guards._first_look import distinct_words, lowered

#: One finding: entity type, start and end.
Found = tuple[str, int, int]


def _words(block: str) -> frozenset[str]:
    """Split a whitespace-separated block, which keeps long word lists readable."""
    return frozenset(block.split())


_UPPER = "A-ZÀ-ÖØ-ÞĀĂĄĆČĎĐĘĚŁŃŇŐŒŘŚŠŤŮŰŹŻŽ"
_CAP = rf"[{_UPPER}][\w'\u2019-]{{0,40}}"
#: How far from a postcode its street may start.
_REACH = 140

# ---------- Germany, and towns after a postcode anywhere ----------

#: Small words inside a town's name: "Frankfurt am Main", "Rothenburg ob der Tauber".
_TOWN_LINK = r"(?:am|an[ ]der|im|in[ ]der|bei|ob[ ]der|vor[ ]der|sur|sous|aan[ ]den|d['\u2019])"
#: The names towns share, told apart by a second word: "Bad Homburg", "Den Haag", "La Rochelle".
_TOWN_OPENS = (
    r"(?:Bad|Sankt|St\.|Den|Las?|Le|Les|Los|New|Neu|San|Santa|Stara|Nov[aáéý]|Gro(?:ß|ss)|Klein)"
)
_TOWN_AFTER = (
    rf"(?:{_TOWN_OPENS}[ ])?{_CAP}(?:[ ]{_TOWN_LINK}[ ]?{_CAP}|[ ]?\((?:{_CAP})\)|/{_CAP})?"
)
_TOWN_NEXT = re.compile(rf"[ \t]+(?P<town>{_TOWN_AFTER})")
#: Capitalised words after five digits that count them: German writes every noun with a capital.
_COUNTED = _words(
    """
    euro eur usd chf gbp pln sek dkk nok mark franken dollar cent stück stk personen menschen
    besucher teilnehmer einwohner mitarbeiter kunden exemplare tonnen liter meter kilometer km kg
    wörter zeichen seiten zeilen punkte stunden tage jahre mal schritte artikel datensätze nutzer
    users rows words items units people sztuk osób punktów goli graczy lumen uczestników wyrazów
    """
)

_HOUSE = r"\d{1,4}(?:[ ]?[a-z](?![\w]))?(?:[ ]?[-\u2013/+][ ]?\d{1,4}(?:[ ]?[a-z](?!\w))?)?"
#: What tells a German street: the preposition it starts with, or the word it ends in.
_GERMAN_STREET = re.compile(
    r"(?<![\w-])(?P<street>(?:"
    r"(?:Am|Im|Zum|Zur|Beim|Vorm|(?:An|Auf|In|Unter|Hinter|Vor|Bei|Neben|Zwischen)[ ]de[rnm])"
    rf"(?:[ ]{_CAP}){{1,3}}"
    rf"|(?:{_CAP}[ ]){{0,2}}(?:[{_UPPER}][\w-]{{0,40}}(?:stra(?:ß|ss)e|str\.|gasse|weg|platz|allee"
    r"|damm|ring|ufer|markt|hof|berg|graben|chaussee|steig|wall|zeile|stieg|garten|br(?:ü|ue)cke)"
    r"|Stra(?:ß|ss)e|Str\.|Gasse|Weg|Platz|Allee|Damm|Ring|Ufer|Markt|Hof|Chaussee|Steig|Pfad)"
    rf")[ ]{_HOUSE})[ \t]*(?:,[ \t]*|\r?\n[ \t]*)"
    rf"(?P<code>(?:DE?-)?\d{{5}})[ ]+(?P<town>{_TOWN_AFTER})"
)
#: A street of any country that its own word tells: glued to the name, "Bahnhofstrasse", after it,
#: "Karl Johans gate", or before it, "Rue du Rhône", "Via Garibaldi". In capitals too.
_ARTICLES = (
    r"(?:(?i:de|du|des|la|le|les|los|las|el|del|della|delle|dei|di|da|dos|das|do)[ ]|(?i:l|d"
    r"|dell)['\u2019]){0,3}"
)
_BEFORE_A_NAME = (
    r"(?:(?i:rue|avenue|boulevard|chemin|impasse|all[ée]e|quai|route|cours|viale|piazza|corso|vicolo"
    r"|calle|avenida|paseo|plaza|rua|travessa|place)|Av\.|Bd\.?|Via|VIA|Largo|Avda\.?|C/)[ ]?"
)
_HOUSE_ANYWHERE = (
    r"\d{1,4}(?:[ ]?(?!w[ ](?:\d|\Z))[a-zA-Z](?!\w))?"
    r"(?:[ ]?[-\u2013/][ ]?\d{1,4}[a-zA-Z]?(?!\w)){0,3}"
    r"(?:,?[ ](?:\d{1,2}[.ºª°]{1,2}(?:[ ]?(?:[A-Z]|izq|dcha)\b\.?)?|(?i:bte|bus|app|apt"
    r"|top|t[üu]r)\.?[ ]\d{1,4}))?"
)
_KNOWN_STREET = re.compile(
    rf"(?<![\w'\u2019-])(?:(?:{_CAP}[ ]){{0,2}}(?=[{_UPPER}])(?:[\w.'\u2019-]{{1,40}}"
    rf"(?i:stra(?:ß|ss)e|gasse|weg|platz"
    r"|allee|gatan|vägen|gränd|gata|laan|straat|gracht|plein|kade|singel|dijk|steenweg|vej|gade|allé|veien"
    r"|katu|tie)|[\w'\u2019-]{0,40}(?i:str\.))[ ]?"
    rf"|(?:{_CAP}[ ]){{1,3}}(?:Stra(?:ß|ss)e|STRASSE|Str\.|Allee|Gasse|Weg|Platz|Ring|RING"
    rf"|Damm|Ufer|Chaussee|gate|gata|utca|út|tér)[ ]"
    rf"|{_BEFORE_A_NAME}{_ARTICLES}{_CAP}(?:[ ]{_ARTICLES}{_CAP}){{0,3}},?[ ]){_HOUSE_ANYWHERE}"
    rf"|(?<![\w.,/-])\d{{1,4}}(?:[ ]?(?:bis|ter))?,?[ ]{_BEFORE_A_NAME}{_ARTICLES}{_CAP}"
    rf"(?:[ ]{_ARTICLES}{_CAP}){{0,3}}"
    # "Straße des 17. Juni 135", "Platz der Republik 1", and a box at the post office.
    r"|(?<![\w-])(?:Stra(?:ß|ss)e|Platz|Allee|Weg|Ufer|Promenade)[ ]"
    rf"(?:de[srm]|am|an[ ]der|zu[mr]|von)[ ](?:\d{{1,2}}\.[ ])?{_CAP}(?:[ ]{_CAP}){{0,2}}"
    rf"[ ]{_HOUSE_ANYWHERE}"
    r"|(?<![\w-])Postfach[ ]\d{1,6}(?:[ ]\d{2}){0,2}"
)
#: Any capitalised words and a number. Only a postcode in a shape of its own makes them a street:
#: "Dlouhá 14, 110 00 Praha", "Lange Voorhout 8a, 2514 ED Den Haag".
_ANY_STREET = re.compile(rf"(?<![\w'\u2019-]){_CAP}(?:[ ]{_CAP}){{0,3}}[ ]{_HOUSE_ANYWHERE}")
_EUROPEAN_CODE = re.compile(
    rf"(?=[A-Z\d])(?<![\w.,/-])(?P<code>(?:[A-Z]{{1,3}}-)?"
    rf"(?:(?P<own>\d{{3}}[ ]\d{{2}}|\d{{4}}[ ]?(?!SA"
    rf"|SD|SS)[A-Z]{{2}}|\d{{4}}-\d{{3}})"
    rf"|\d{{4,5}}))[ ]{{1,2}}(?P<town>{_TOWN_AFTER})"
)
#: Between the street and the postcode, and between a town and the street after it.
_TO_THE_CODE = re.compile(r"[ ]*(?:,|[ ]-|\u2013|(?<=[ ])(?:w|in|à|en|i))?[ ]*(?:\r?\n[ ]*)?")
_TO_THE_STREET = re.compile(r",?[ ]+")
_EUROPEAN_REACH = 90


def _european(text: str) -> Iterator[Found]:
    """Yield the street, postcode and town of an address on the continent, in either order."""
    for code in _EUROPEAN_CODE.finditer(text):
        if not _is_a_town(code["town"]) or len(code["town"]) < 3:
            continue
        start = max(0, code.start() - _EUROPEAN_REACH)
        window = text[start : code.start()]
        streets = [*_KNOWN_STREET.finditer(window)]
        if code["own"]:
            streets += _ANY_STREET.finditer(window)
        for street in streets:
            if _TO_THE_CODE.fullmatch(window, street.end()) and not _counts(street[0]):
                yield "ADDRESS", start + street.start(), start + street.end()
                break
        else:
            gap = _TO_THE_STREET.match(text, code.end())
            after = _KNOWN_STREET.match(text, gap.end()) if gap is not None else None
            if after is None:
                continue
            yield "ADDRESS", *after.span()
        yield "POSTAL_CODE", *code.span("code")
        yield "LOCATION", *code.span("town")


def _counts(street: str) -> bool:
    """Whether the words are no street but a number of something: "Hala 14", "Tabela 8"."""
    return street.split()[0].lower() in _NOT_STREETS or _NOT_A_STREET.match(street) is not None


_NOT_STREETS = _words(
    """
    hala tabela tab rozdział strona pozycja poz punkt pkt rok lata sala pokój zamówienie faktura
    wersja windows model typ chapter table figure page section version room level item order
    kapitel seite tabelle bild etap krok zadanie paragraf nr numer cena razem suma łącznie
    """
)

#: "Im Jahr 2025, 10117 Besucher" is a year.
_NOT_A_STREET = re.compile(
    r"(?:Am|Im|Zum|Zur)[ ](?:Jahre?|Kapitel|Januar|Februar|März|April|Mai|Juni|Juli|August"
    r"|September|Oktober|November|Dezember)\b"
)


def _is_a_town(name: str) -> bool:
    return len(name) > 1 and name.split()[0].lower() not in _COUNTED


def town_after(text: str, end: int) -> tuple[int, int] | None:
    """Return where the town right after a postcode stands, or None when no town does."""
    match = _TOWN_NEXT.match(text, end)
    if match is None or not _is_a_town(match["town"]):
        return None
    return match.span("town")


def _german(text: str) -> Iterator[Found]:
    """Yield "Am Alten Markt 5", "28195" and "Bremen"."""
    for match in _GERMAN_STREET.finditer(text):
        if _NOT_A_STREET.match(match["street"]) or not _is_a_town(match["town"]):
            continue
        yield "ADDRESS", *match.span("street")
        yield "POSTAL_CODE", *match.span("code")
        yield "LOCATION", *match.span("town")


# ---------- Britain and America ----------

_STATES = (
    "Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia"
    "|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts"
    "|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey"
    "|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania"
    "|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington"
    "|West Virginia|Wisconsin|Wyoming"
)
_STATE_CODES = (
    "AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV"
    "|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY"
)
#: A postcode that ends an address. Named "code" where no other rule finds it.
_ENDS_AN_ADDRESS = re.compile(
    r"(?=[A-Z])\b(?:[A-Z]{1,2}\d[A-Z\d]?[ ]\d[ABD-HJLNP-UW-Z]{2}"
    rf"|(?P<state>{_STATE_CODES})(?:[ ]{{1,2}}|(?P<comma>,[ ]))\d{{5}}(?:-\d{{4}})?"
    # An Irish Eircode and a Canadian postcode with its province, which a street or a comma after
    # the town makes one: "Cork, T12 W8KP", "Toronto, ON M5H 2S6".
    r"|(?P<eircode>(?:[AC-FHKNPRTV-Y]\d{2}|D6W)[ ][0-9AC-FHKNPRTV-Y]{4})"
    r"|(?P<province>(?:AB|BC|MB|NB|NL|NS|NT|NU|ON|PE|QC|SK|YT)[ ]{1,2}[A-Z]\d[A-Z][ ]\d[A-Z]\d)"
    rf"|(?P<code>(?:{_STATES})[ ]\d{{5}}(?:-\d{{4}})?))(?![\w-])"
)
#: The town that ends the text before a postcode: "Milton Keynes", "Stoke-on-Trent", "Santa Fe".
_TOWN_BEFORE = re.compile(
    rf"(?<![\w'\u2019&-])"
    rf"(?P<town>{_CAP}(?:[ ](?:(?:upon|on|under|by|in|le|the|of)[ ])?{_CAP}){{0,2}})"
    rf"(?:[ ]\d{{1,2}}W?(?=,))?"
    r"(?P<gap>[ ]*,?[ ]*(?:\r?\n[ ]*)?)\Z"
)
#: A county between the town and the postcode: "Ashford, Kent, TN23 1AB".
_COUNTIES = _words(
    """
    bedfordshire berkshire buckinghamshire cambridgeshire cheshire cornwall cumbria derbyshire
    devon dorset durham essex gloucestershire hampshire herefordshire hertfordshire kent lancashire
    leicestershire lincolnshire merseyside norfolk northamptonshire northumberland nottinghamshire
    oxfordshire rutland shropshire somerset staffordshire suffolk surrey sussex warwickshire
    wiltshire worcestershire yorkshire
    """
)
_STREET_WORD = re.compile(
    r"(?:Street|St|Road|Rd|Avenue|Ave|Lane|Ln|Drive|Dr|Boulevard|Blvd|Way|Place|Pl|Court|Ct"
    r"|Square|Sq|Terrace|Ter|Close|Crescent|Parkway|Pkwy|Highway|Hwy|Row|Mews|Gardens|Grove"
    r"|Circle|Cir|Trail|Loop|Plaza|Broadway|Quay|Parade)\.?"
)
_UNIT = (
    r"(?:(?:Flat|Unit|Apartment|Apt|Suite|Ste|Studio|Floor|Room|Rm)\.?[ ]#?\d{0,4}[A-Za-z]?"
    r"|#[ ]?\d{1,4}[A-Za-z]?)"
)
#: A house number in words: "One Market Plaza", "Twenty-One Oak Street".
_IN_WORDS = (
    r"(?:One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten|Eleven|Twelve|(?:Thir|Four|Fif|Six|Seven"
    r"|Eigh|Nine)teen|(?:Twenty|Thirty|Forty|Fifty|Sixty|Seventy|Eighty|Ninety)"
    r"(?:-(?:[Oo]ne|[Tt]wo|[Tt]hree|[Ff]our|[Ff]ive|[Ss]ix|[Ss]even|[Ee]ight|[Nn]ine))?"
    r"|One[ ]Hundred)"
)
#: A house with a name, and the last words of the names such houses have.
_HOUSE_WORDS = (
    "Cottage", "Lodge", "House", "Farm", "Barn", "Bungalow", "Villa", "Manor", "Grange",
    "Rectory", "Vicarage", "Mill"
)  # fmt: skip
_NAMED_HOUSE = rf"{_CAP}(?:[ ]{_CAP}){{0,2}}[ ](?:(?:{'|'.join(_HOUSE_WORDS)})s?|Farmhouse)"
#: The street before the town, with the flat or the suite on either side of it: "Flat 4B, 12
#: Kingfisher Road", "1234 N Maple St Apt 5B".
_STREET_BEFORE = re.compile(
    rf"(?<![\w.,/-])(?P<street>(?:{_UNIT},?[ ])?\d{{1,5}}[A-Za-z]?(?:[-\u2013]\d{{1,5}}[A-Za-z]?)?"
    rf"(?:[ ](?:{_CAP}|\d{{1,3}}(?:st|nd|rd|th)|of|the)\.?){{0,4}}[ ]{_CAP}\.?(?:,?[ ]{_UNIT})?)"
    r"[ ]*,?[ ]*(?:\r?\n[ ]*)?\Z"
)


# "One Market Plaza, Suite 300", before a town and its postcode.
@cache
def _street_in_words() -> re.Pattern[str]:
    return re.compile(
        rf"(?<![\w.,/-])(?P<street>(?:{_UNIT},?[ ])?{_IN_WORDS}(?:[ ]{_CAP}){{1,3}}"
        rf"[ ]{_STREET_WORD.pattern}(?:,?[ ]{_UNIT})?)[ ]*,?[ ]*(?:\r?\n[ ]*)?\Z"
    )


# A house with a name and no number, or an estate: "Rose Cottage, Mill Lane", "Unit 4, Riverside
# Industrial Estate". Only a British postcode after the town makes one a street. On a line of its
# own only a house's word makes it one: a person's name stands there too.
@cache
def _house_with_a_name() -> re.Pattern[str]:
    return re.compile(
        rf"(?<![\w'\u2019&-])(?P<street>(?:(?:{_UNIT}|{_CAP}(?:[ ]{_CAP}){{0,3}}),[ ]"
        rf"|{_NAMED_HOUSE},?[ ]*\r?\n[ ]*)?"
        rf"(?:{_CAP}[ ]){{1,3}}(?:{_STREET_WORD.pattern}|(?:(?:Industrial|Trading|Retail)[ ])?"
        r"(?:Estate|Park|Yard|Works)))[ ]*(?:,[ ]*(?:\r?\n[ ]*)?|\r?\n[ ]*)\Z"
    )


#: Words before a postcode that are no town: "Order OK 54321", "BILLING AB4 1TX".
_NOT_TOWNS = _words(
    """
    order ticket status ref reference code number id invoice version part item model case room
    chapter table figure page section level step windows postcode zip billing delivery shipping
    address home office from the regulation
    """
)


def _british_and_american(text: str) -> Iterator[Found]:
    """Yield the town before a postcode, Irish or Canadian too, and the street before it."""
    for code in _ENDS_AN_ADDRESS.finditer(text):
        window = text[max(0, code.start() - _REACH) : code.start()]
        offset = code.start() - len(window)
        needs_a_street = code["state"] or code["code"] or code["eircode"] or code["province"]
        town = _TOWN_BEFORE.search(window)
        if town is None:
            continue
        if town["town"].split()[-1].lower() in _COUNTIES:
            county, town_above = town, _TOWN_BEFORE.search(window[: town.start("town")])
            if town_above is not None and town_above["gap"].strip(" "):
                yield "LOCATION", offset + county.start("town"), offset + county.end("town")
                town = town_above
        start, end = town.span("town")
        # "12 Kingfisher Road Bristol": the town starts after the last word of the street.
        words = list(re.finditer(r"\S+", window[start:end]))
        of_the_street = [w for w in words[:-1] if _STREET_WORD.fullmatch(w[0])]
        if of_the_street:
            start += words[words.index(of_the_street[-1]) + 1].start()
        name = window[start:end]
        if _STREET_WORD.fullmatch(words[-1][0]):
            after = None if needs_a_street else town_after(text, code.end())
            if after is not None and _STREET_BEFORE.search(window) is not None:
                yield "LOCATION", *after  # "27 Bellenden Road, SE15 4QN London"
            continue
        if name.split()[0].lower() in _NOT_TOWNS:
            continue
        street = _STREET_BEFORE.search(window[:start])
        if street is None:
            street = _street_in_words().search(window[:start])
        if street is None and not needs_a_street:
            street = _house_with_a_name().search(window[:start])
        if needs_a_street and street is None and (code["comma"] or "," not in town["gap"]):
            continue  # "Samochód WA 12345" is a car from Warsaw, not a town in Washington
        yield "LOCATION", offset + start, offset + end
        if code["code"] or code["eircode"] or code["comma"]:
            yield "POSTAL_CODE", *code.span()
        if street is not None:
            yield "ADDRESS", offset + street.start("street"), offset + street.end("street")


# ---------- a town and no postcode ----------

_COUNTRIES = (
    r"(?:UK|U\.K\.|GB|USA|U\.S\.A\.|US|England|Scotland|Wales|United[ ](?:Kingdom|States)|Germany"
    r"|Deutschland|Niemcy|Austria|(?:Ö|Oe)sterreich|Schweiz|Wielka[ ]Brytania|Anglia"
    r"|Stany[ ]Zjednoczone)"
)
#: After a comma a town ends the line or the sentence, or its state or country follows. After "in"
#: anything may.
_ITS_TOWN = (
    rf"(?:,[ ](?P<town>{_TOWN_AFTER})(?=[ ]*(?:\Z|[\n\r.;)|\"]|,[ ]?(?:{_STATE_CODES}|{_STATES}"
    rf"|{_COUNTRIES})(?!\w)))|[ ](?:in|w)[ ](?P<inside>{_TOWN_AFTER}))"
)


# The last word of a street and the town: the number is before it in English, after it in German.
@cache
def _english_end() -> re.Pattern[str]:
    return re.compile(
        rf"[ ]{_STREET_WORD.pattern}(?:[ ](?:N|S|E|W|NW|NE|SW|SE)\b)?(?:,?[ ]{_UNIT})?{_ITS_TOWN}"
    )


@cache
def _english_start() -> re.Pattern[str]:
    return re.compile(
        rf"(?<![\w.,/-])(?:\d{{1,5}}[A-Za-z]?(?:[-\u2013]\d{{1,5}})?"
        rf"(?:[ ](?:{_CAP}|\d{{1,3}}(?:st|nd|rd|th))\.?){{1,4}}"
        rf"|{_IN_WORDS}(?:[ ]{_CAP}){{1,3}}|{_NAMED_HOUSE},(?:[ ]{_CAP}){{1,3}})\Z"
    )


# A street with no number in digits that says so itself: a suite after a number in words, "One
# Market Plaza, Suite 300", a town, "One Market Plaza, Boston", or a house's name before it, "Rose
# Cottage, Mill Lane".
@cache
def _suite_in_words() -> re.Pattern[str]:
    return re.compile(
        rf"(?<![\w.,/-]){_IN_WORDS}(?:[ ]{_CAP}){{1,3}}[ ]{_STREET_WORD.pattern}"
        rf"(?:,?[ ](?=\D{{0,12}}\d){_UNIT}(?!\w)|(?={_ITS_TOWN}))"
    )


@cache
def _house_and_street() -> re.Pattern[str]:
    return re.compile(
        rf"(?<![\w'\u2019&-]){_NAMED_HOUSE},[ ](?:{_CAP}[ ]){{1,2}}(?:Street|St|Road|Rd|Lane|Ln"
        r"|Avenue|Ave|Drive|Close|Crescent|Terrace|Gardens|Grove|Mews)(?!\w)\.?"
    )


# "ONE MARKET PLAZA, SUITE 300", as a letterhead prints it.
@cache
def _suite_in_capitals() -> re.Pattern[str]:
    return re.compile(
        rf"(?<![\w.,/-])(?=[A-Z])(?i:{_IN_WORDS})(?:[ ][A-Z]{{2,20}}){{1,3}}[ ]"
        r"(?:STREET|ROAD|AVENUE|LANE|DRIVE|BOULEVARD|WAY|PLACE|COURT|SQUARE|PLAZA|PARKWAY)"
        r",?[ ](?:SUITE|FLOOR|UNIT)[ ]#?\d{1,4}[A-Z]?(?!\w)"
    )


def _streets_without_digits(text: str) -> Iterator[Found]:
    """Yield "One Market Plaza, Suite 300", and "Rose Cottage, Mill Lane" with its house."""
    if _A_NUMBER_IN_WORDS.search(text) is not None:
        for match in _suite_in_words().finditer(text):
            yield "ADDRESS", *match.span()
    if "SUITE " in text or " UNIT " in text or " FLOOR " in text:
        for match in _suite_in_capitals().finditer(text):
            yield "ADDRESS", *match.span()
    if any(word in text for word in _HOUSE_WORDS):
        for match in _house_and_street().finditer(text):
            end = match.end() - (match[0].endswith(".") and not match[0].endswith(_SHORTENED))
            yield "ADDRESS", match.start(), end


#: What every number in words starts with, looked for before a street is.
_A_NUMBER_IN_WORDS = re.compile(r"\b(?:One|Tw|Th[ir]|F[iou]|Si|Se|Ei|Ni|Te|El)[a-z-]*[ ][A-Z]")
_SHORTENED = ("St.", "Rd.", "Ln.", "Ave.")


@cache
def _german_end() -> re.Pattern[str]:
    return re.compile(
        r"(?:(?i:stra(?:ß|ss)e)|[Ss]tr\.|(?i:gasse|allee|weg|chaussee))[ ]"
        rf"{_HOUSE}{_ITS_TOWN}"
    )


@cache
def _german_start() -> re.Pattern[str]:
    return re.compile(rf"(?<![\w-])(?:{_CAP}[ -])?(?:{_CAP}|{_CAP}[ -])?\Z")


# "in Hamburg, Lindenallee 6".
@cache
def _town_first() -> re.Pattern[str]:
    return re.compile(
        rf"(?<!\w)(?:in|aus|w)[ ](?P<town>{_TOWN_AFTER}),[ ](?=(?:{_CAP}[ -]){{0,2}}[\w.-]{{0,40}}"
        rf"(?i:stra(?:ß|ss)e|str\.|gasse|allee|weg)[ ]\d)"
    )


#: With the space before the number: "weg" alone stands in "magazynowego".
_GERMAN_PIECES = ("straße ", "strasse ", "str. ", "gasse ", "allee ", "weg ", "chaussee ")
#: Capitalised words after a street that are no town: what else a line of an address has.
_BESIDE_A_STREET = _words(
    """
    hinterhaus vorderhaus erdgeschoss etage stock wohnung aufgang seitenflügel haus tür attn floor
    flat unit suite apartment building room january february march april may june july august
    september october november december januar februar märz mai juni juli oktober dezember monday
    tuesday wednesday thursday friday saturday sunday minuten zimmer parzelle please bitte thanks
    arbeit planung betrieb bau summer winter spring autumn case order return
    kapitel absatz abschnitt hinweis tabelle abbildung anhang seite siehe chapter section volume
    episode figure table appendix page note see
    uk usa england germany deutschland
    """
)


def _german_ends(text: str) -> Iterator[re.Match[str]]:
    """Yield where a German street ends and its town follows.

    The pieces are looked for first: trying the pattern at every letter took ten times as long.
    """
    lowercase = lowered(text)
    for piece in _GERMAN_PIECES:
        at = lowercase.find(piece)
        while at != -1:
            match = _german_end().match(text, at)
            if match is not None:
                yield match
            at = lowercase.find(piece, at + 1)


def _towns_without_a_code(text: str) -> Iterator[Found]:
    """Yield the town beside a street where no postcode stands: "27 Bellenden Road, Bristol"."""
    for ends, start_of in (
        (_english_end().finditer(text), _english_start()),
        (_german_ends(text), _german_start()),
    ):
        for match in ends:
            group = "town" if match["town"] else "inside"
            first = match[group].split()[0].lower()
            if first in _BESIDE_A_STREET or first in _NOT_TOWNS or not _is_a_town(match[group]):
                continue
            if start_of.search(text[max(0, match.start() - _REACH) : match.start()]) is not None:
                yield "LOCATION", *match.span(group)
    lowercase = lowered(text)
    if any(piece in lowercase for piece in _GERMAN_PIECES):
        for match in _town_first().finditer(text):
            if _is_a_town(match["town"]) and match["town"].lower() not in _BESIDE_A_STREET:
                yield "LOCATION", *match.span("town")


# One field for the code and the town: "PLZ/Ort: 22769 Hamburg", "City, State, ZIP: Salem, IN
# 47167".
@cache
def _code_and_town() -> re.Pattern[str]:
    return re.compile(
        r"(?<!\w)(?:(?i:plz)[ ]?(?:[/,+-]|und)?[ ]?(?i:ort|stadt|wohnort)[ ]?:[ \t]{0,8}"
        rf"(?P<code>\d{{4,5}})[ ](?P<town>{_TOWN_AFTER})"
        r"|(?i:city,?[ ]?/?[ ]?state,?[ ]?(?:/|and|&)?[ ]?zip(?:[ ]code)?)[ ]?:[ \t]{0,8}"
        rf"(?P<american>{_CAP}(?:[ ]{_CAP}){{0,2}}),?[ ]"
        rf"(?P<zip>(?:{_STATE_CODES})[ ]\d{{5}}(?:-\d{{4}})?))"
    )


# "Ort: Husum" in a form that has a street or a postcode too; "Ort: Besprechungsraum" is a room.
@cache
def _german_town() -> re.Pattern[str]:
    return re.compile(
        rf"(?<!\w)(?:Wohnort|Ort)[ ]?:[ ]{{0,8}}(?P<town>{_TOWN_AFTER})(?=[ \t]*(?:\Z|[\r\n|,;]))"
    )


# A street of a German form that has street's word in it: "Straße, Hausnr.: Am Deich 3".
@cache
def _german_field() -> re.Pattern[str]:
    return re.compile(
        r"(?<!\w)(?:Stra(?:ß|ss)e|Anschrift)"
        r"(?:[ ]?(?:,|/|und|u\.)?[ ]?(?:Hausnummer|Hausnr\.?|Nr\.?))?[ ]?:"
        rf"[ ]{{0,8}}(?P<street>{_CAP}(?:[ ]{_CAP}){{0,3}}[ ]{_HOUSE})(?!\w)"
    )


# "Flat 9, 61 Copperbeck Road": the flat goes with its street where no postcode follows.
@cache
def _flat_and_street() -> re.Pattern[str]:
    return re.compile(
        rf"(?<!\w)(?:Flat|Unit|Apartment|Apt|Suite)\.?[ ]\d{{1,4}}[A-Za-z]?,[ ]\d{{1,5}}[A-Za-z]?"
        rf"(?:[ ]{_CAP}){{1,3}}[ ]{_STREET_WORD.pattern}(?!\w)"
    )


def _one_field(text: str) -> Iterator[Found]:
    """Yield what the fields of a form hold, and a flat with its street."""
    words = distinct_words(text)
    if "plz" in words or "zip" in words:
        for match in _code_and_town().finditer(text):
            german = match["code"] is not None
            yield "POSTAL_CODE", *match.span("code" if german else "zip")
            yield "LOCATION", *match.span("town" if german else "american")
    if any(piece in words for piece in ("straße", "strasse", "plz", "anschrift")):
        for match in _german_field().finditer(text):
            yield "ADDRESS", *match.span("street")
        for match in _german_town().finditer(text):
            yield "LOCATION", *match.span("town")
    if any(word in text for word in ("Flat", "Unit", "Apartment", "Apt", "Suite")):
        for match in _flat_and_street().finditer(text):
            yield "ADDRESS", *match.span()


#: What a text must hold for either reader to find an address. Most texts do not.
_ANY_CODE = re.compile(
    r"(?<!\d)\d{5}(?!\d)|\b[A-Z]{1,2}\d[A-Z\d]?[ ]\d[A-Z]{2}\b|\b[A-Z]\d[\dW][ ][A-Z\d]{4}\b"
    r"|\b[A-Z]\d[A-Z][ ]\d[A-Z]\d\b"
)


def foreign_addresses(text: str) -> Iterator[Found]:
    """Yield the streets, postcodes and towns of European and American addresses."""
    yield from _european(text)
    yield from _towns_without_a_code(text)
    yield from _one_field(text)
    yield from _streets_without_digits(text)
    if _ANY_CODE.search(text) is None:
        return
    yield from _german(text)
    yield from _british_and_american(text)
