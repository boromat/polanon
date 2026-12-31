"""Foreign addresses as people shorten them, read back from the postcode and its town.

"14 bis, av. des Tilleuls, 75999 Montfleur", "V.le dei Tigli 12/A - 20199 Montefiore", "Avda. de la
Paz s/n, 28999 Villaflor", "Lindevej 12, 2. tv., 2199 Lindby". "V." and "pl." are any abbreviation
until a postcode with its town stands behind the number, so every reading here starts from one and
looks at the line before it. The house number may be cut into a stair, a floor and a flat, each
country in its own way, and all of it is the address.

Of "nr 12, 04177 Krautfeld", with no street at all, the postcode and the town are masked and the
number is left: once masked, "12" would be masked in every price and date of the conversation.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from functools import cache

from polanon.guards._foreign_addresses import _COUNTED, _NOT_STREETS
from polanon.guards._streets_without_a_number import _NO_STREET, _NO_TOWN, Found

_UPPER = "A-ZÀ-ÖØ-ÞĀĂĄĆČĎĐĒĘĚĢĪĶĻŁŃŅŇŐŒŖŘŚȘŞŠŤȚŢŪŮŰŲŹŻŽĖĮА-ЯІЇЄҐ"
_CAP = rf"[{_UPPER}][\w'\u2019-]{{0,40}}"
_LINK = (
    r"(?:(?i:de|du|des|la|le|les|los|las|el|del|della|delle|dei|degli|di|da|dos|das|do|van|der|den"
    r"|of|the)[ ]|(?i:l|d|dell)['\u2019]){0,3}"
)
_NAME = rf"(?:\d{{1,2}}[ ])?{_LINK}{_CAP}(?:[ ]{_LINK}{_CAP}){{0,3}}"

#: What a street starts with, in full or shortened.
_KIND = (
    r"(?:(?i:rue|r\.|avenue|av\.?|avda\.?|avd\.|boulevard|blvd\.?|bld\.?|bd\.?|b-dul|bulevardul"
    r"|place|pl\.|impasse|imp\.|all[ée]e|all\.|chemin|ch\.|chem\.|route|rte\.?|quai|cours|square|sq\."
    r"|calle|cl\.|c/|avenida|plaza|pza\.?|plza\.?|paseo|p[º°]\.?|carretera|ctra\.?|camino|cno\.?"
    r"|traves[íi]a|glorieta|via|v\.|viale|v\.le|piazza|p\.?zza|p\.za|corso|c\.so|largo|l\.go|vicolo"
    r"|vic\.|strada|str\.|localit[àa]|loc\.|frazione|fraz\.|rua|travessa|tv\.|pra[çc]a|p[çc]\.?"
    r"|estrada|est\.|alameda|al\.|calea|aleea|[șş]os\.|[șş]oseaua|n[áa]m\.|n[áa]m[ěe]st[íi]"
    r"|n[áa]mestie|t[řr]\.|t[řr][íi]da|n[áa]b[řr]\.|ulice|ulica|ul\.|trg|вул\.|вулиця|просп\.|пр-т"
    r"|бул\.|пл\.|пров\.|улица|ул\.)[ ]?)"
)
#: What it ends in, as a word of its own: "Hársfa utca", "Liepų g.", "Liepu iela".
_KIND_AFTER = (
    r"(?:utca|u\.|[úu]t|[úu]tja|t[ée]r|k[öo]r[úu]t|krt\.|k[öo]z|s[ée]t[áa]ny|gatv[ėe]|g\.|pr\.|al\."
    r"|iela|bulv[āa]ris|prospekts|t[äa]nav|tn\.?|mnt\.?|maantee|puiestee|pst\.?|tee|gate|gata"
    r"|Stra(?:ß|ss)e|Str\.|Allee|Gasse|Weg|Platz|Ring|Damm|Ufer)"
)
#: And glued to its name: "Lindenkatu", "Lindevej", "Tulpstraat", "Hauptstr.".
_GLUED = (
    rf"(?:{_CAP}[ -]){{0,2}}[{_UPPER}][\w'\u2019-]{{0,40}}(?:stra(?:ß|ss)e|str\.|gasse|weg|platz"
    rf"|allee"
    r"|damm|ring|ufer|straat|laan|gracht|plein|kade|singel|dijk|gatan|vägen|gränd|vej|gade|allé|veien"
    r"|vegen|gata|katu|tie|kuja|polku)"
)

_NUMBER = (
    r"(?:(?i:n[º°ro.]{1,2}|nr\.?|no\.|č\.|č\.p\.|[№#])[ ]?)?"
    r"\d{1,4}(?:[ ]?(?:bis|ter|quater)(?!\w)|[ ]?(?!w[ ])[A-Za-z](?!\w))?"
    r"(?:[ ]?[-\u2013/][ ]?(?:\d{1,4}[A-Za-z]?|[IVX]{1,4}|[A-Za-z])(?!\w)){0,3}\.?"
)
#: A stair, a floor, a door: "3º B", "2. tv.", "II/3", "bl. A3", "kv. 3", "app 4", "scala B".
_PART = (
    r"(?:\d{1,2}[.ºª°]{1,2}(?:[ ]?(?:[A-Za-z]{1,4}|\d{1,3})(?!\w)\.?)?|[IVX]{1,4}[./][ ]?\d{1,3}\.?"
    r"|(?i:piso|planta|puerta|pta|esc|escalera|portal|bloque|bl|sc|et|etaj|ap|apt|appt|app|appartement"
    r"|apartament|bte|bus|bo[îi]te|int|interno|scala|piano|b[âa]t|b[âa]timent|[ée]tage|top|t[üu]r"
    r"|stiege|stock|og|kv|кв|корп|под|lok|dto|esq|izq|dcha|th|tv|fl|floor|flat|dz|lgh|m)\.?"
    r"[ ]?(?:[A-Z]?\d{0,4}[A-Z]?(?!\w))\.?|[A-Z](?:[ ]\d{1,3})?(?!\w)|\d{1,3}(?!\w))"
)
_PARTS = rf"(?:(?:,[ ]?|[ ]){_PART}){{0,4}}"
_NONE = r",?[ ](?i:s/n[º°]?|s\.?n\.?c?\.?|sin[ ]n[úu]mero|b\.?[ ]?[čc]\.|ohne[ ]nr\.?)"
_BOX = (
    r"(?:(?i:apartado(?:[ ]de[ ]correos)?|apdo\.?(?:[ ]de[ ]correos)?|casella[ ]postale|c\.[ ]?p\."
    r"|bo[îi]te[ ]postale|b\.p\.|case[ ]postale|postfach|postbus|postboks|po[šs]tov[ýy][ ]"
    r"|p\.?[ ]?o\.?[ ]?box|skr\.[ ]po[čc]zt\.|а/я)|BP|CP|CS)[ ]"  # noqa: RUF001
    r"\d{1,6}(?:[ ]\d{2,3}){0,2}"
)
#: Up to the postcode: a comma, a dash or a sign of a footer, or the next line.
_GAP = r"[ ]*(?:[,|\u00b7\u2022]|[ ]?[-\u2013])?[ ]*(?:\r?\n[ ]*)?\Z"

_COUNTRY_CODE = (
    r"(?:(?:[ABDEFHILNPS]|AT|BE|BG|CH|CZ|DE|DK|EE|ES"
    r"|FI|FR|GR|HR|HU|IT|LT|LU|LV|NL|NO|PT|RO|SE|SI|SK|UA)-)?"
)
_TOWN = (
    r"(?P<town>(?:(?:Bad|Sankt|St\.|Sint|Den|La|Le|Les|Las|Los|San|Santa|S[ãa]o"
    r"|Novi|Nov[áéý]|Star[áéý]|Horn[íi]|Doln[íi]|Velk[áéý]|Mal[áéý]|[ČC]esk[áéý]|Vila|Villa"
    r"|м\.)[ ])?"
    rf"{_CAP}"
    rf"(?:[ ](?:am|an[ ]der|im|bei|sur|sous|aan[ ]den|nad|upon|de|del)[ ]{_CAP}"
    # Its province tells that a second word is the town's: "Roccaverde Vesuviana (NA)".
    rf"|[ ]{_CAP}(?=[ ]\([A-Z]{{2}}\)))?)"
)
#: A postcode and its town: "28999 Villaflor", "110 99 Květnov", "1099 AB Bloemdorp", "012399 Cluj".
_CODE_AND_TOWN = re.compile(
    rf"(?<![\w.,/+-])(?P<code>{_COUNTRY_CODE}(?:\d{{3}}[ ]\d{{2}}|\d{{4}}[ ]?(?!SA|SD|SS)[A-Z]{{2}}"
    rf"|\d{{4}}-\d{{3}}|\d{{4,6}}))[ ]{{1,2}}{_TOWN}(?!\w)"
)
_A_CODE = re.compile(r"\d{3}(?:\d| \d\d)")
_COUNTRIES = (
    r"(?:Austria|[ÖO]sterreich|Belgi(?:a|um|ë|que)|Chorwacja|Hrvatska|Croatia|Czechy"
    r"|Czech[ ]Republic"
    r"|[ČC]esk[áa][ ]republika|Dania|Danmark|Denmark|Estonia|Eesti|Finlandia|Finland|Suomi|Francja"
    r"|France|Grecja|Greece|Hiszpania|Spain|Espa[ñn]a|Holandia|Niderlandy|Nederland|Netherlands"
    r"|Litwa|Lithuania|Lietuva|[ŁL]otwa|Latvia|Latvija|Luksemburg|Luxembourg|Niemcy|Germany|Deutschland"
    r"|Norwegia|Norway|Norge|Portugalia|Portugal|Rumunia|Romania|Rom[âa]nia|S[łl]owacja|Slovakia"
    r"|Slovensko|S[łl]owenia|Slovenia|Slovenija|Szwajcaria|Schweiz|Switzerland|Suisse|Szwecja|Sweden"
    r"|Sverige|Ukraina|Ukraine|Україна|W[ęe]gry|Hungary|Magyarorsz[áa]g|W[łl]ochy|Italy|Italia)"
)
_ITS_COUNTRY = re.compile(rf"[ ]*(?:,[ ]*|\(|\r?\n[ ]*){_COUNTRIES}(?!\w)")
_START = r"(?<![\w'\u2019./-])"
#: How far before its postcode an address may start.
_REACH = 110


# Compiled for the first text with a postcode and a town.
@cache
def _before_a_code() -> re.Pattern[str]:
    street = rf"(?:{_KIND}{_NAME}|{_CAP}(?:[ ]{_CAP}){{0,2}}[ ]{_KIND_AFTER}|{_GLUED})"
    numbered = r"\d{1,4}(?:[ ]?(?:bis|ter|quater)|[A-Za-z])?(?:[-/]\d{1,4})?,?[ ]"
    return re.compile(
        rf"{_START}(?:{_BOX}|{street},?[ ]{_NUMBER}{_PARTS}|{_KIND}{_NAME}{_NONE}"
        rf"|{numbered}(?:{_KIND}{_NAME}|{_GLUED}){_PARTS}|č\.[ ]?p\.[ ]?\d{{1,4}}){_GAP}"
    )


@cache
def _any_street() -> re.Pattern[str]:
    return re.compile(rf"{_START}(?P<first>{_CAP})(?:[ ]{_CAP}){{0,3}},?[ ]{_NUMBER}{_PARTS}{_GAP}")


# "вул. Липова, 12, кв. 3, м. Липівка, 79999": the town first, and the postcode after it.
@cache
def _ukrainian() -> re.Pattern[str]:
    return re.compile(
        rf"{_START}(?P<street>(?:вул\.|вулиця|просп\.|пр-т|бул\.|пл\.|пров\.)[ ]?{_NAME},?[ ]"
        rf"{_NUMBER}{_PARTS})(?:,[ ]?(?:м\.|с\.|смт\.?)[ ]?(?P<town>{_CAP}))?"  # noqa: RUF001
        r"(?:,[ ]?(?P<code>\d{5})(?!\d))?"
    )


#: A house number alone on the line of the postcode, or after the word for an address: "nr 12, ".
_NUMBER_ALONE = re.compile(
    r"(?:^|\n)[ ]*(?P<says>(?i:[^\n]{0,30}(?:adres|address|anschrift|direcci[óo]n"
    r"|indirizzo)[^\n:]{0,20}:"
    r"[ ]*(?:nr\.?|n[°º])?|nr\.?|n[°º.]|no\.|house)[ ]?)?\d{1,4}[A-Za-z]?,[ ]\Z"
)
#: A street that says it has no number needs no postcode: "Avda. de la Estación s/n".
_WITHOUT_A_NUMBER = re.compile(rf"{_START}{_KIND}{_NAME}{_NONE}(?!\w)")
_ENDS_IN_A_GAP = re.compile(r"[\s,|\u00b7\u2022-]*\Z")


def _street_before(text: str, code: re.Match[str]) -> tuple[int, int] | None:
    """Where the street right before a postcode and its town stands, if one does."""
    start = max(0, code.start() - _REACH)
    # The line of the postcode and the one above it, no more.
    above = text.rfind("\n", start, code.start())
    if above >= 0:
        start = max(start, text.rfind("\n", start, above) + 1)
    if text.find(" ", start, code.start()) < 0:  # nearly every number of a table and a log
        return None
    match = _before_a_code().search(text, start, code.start())
    if match is not None and _NO_STREET.match(match[0]):
        match = None
    if match is None:
        own_shape = not code["code"].isdigit()
        # A village without streets numbers its houses: "Krautfeld 12, 04177 Krautfeld".
        before = text[start : code.start()].split()
        same_town = code["town"].split()[-1] in before
        if own_shape or same_town or _ITS_COUNTRY.match(text, code.end()):
            match = _any_street().search(text, start, code.start())
            if match is not None and (
                match["first"].lower() in _NOT_STREETS or _NO_STREET.match(match[0])
            ):
                match = None
    if match is None:
        return None
    gap = _ENDS_IN_A_GAP.search(match[0])
    return match.start(), match.end() if gap is None else match.start() + gap.start()


def shortened_addresses(text: str) -> Iterator[Found]:
    """Yield the street, the postcode and the town of an address that shortens its street."""
    # Prose has no postcode, and its shape alone is found in a fraction of the time.
    codes = _CODE_AND_TOWN.finditer(text) if _A_CODE.search(text) is not None else ()
    for code in codes:
        first = code["town"].split()[0].lower()
        if len(code["town"]) < 3 or first in _COUNTED or first in _NO_TOWN:
            continue
        street = _street_before(text, code)
        if street is not None:
            yield "ADDRESS", *street
            yield "POSTAL_CODE", *code.span("code")
            yield "LOCATION", *code.span("town")
            continue
        alone = _NUMBER_ALONE.search(text, max(0, code.start() - 70), code.start())
        if alone is not None and (
            alone["says"] or not code["code"].isdigit() or _ITS_COUNTRY.match(text, code.end())
        ):
            yield "POSTAL_CODE", *code.span("code")
            yield "LOCATION", *code.span("town")
    if "s/n" in text or "S/N" in text:
        for match in _WITHOUT_A_NUMBER.finditer(text):
            yield "ADDRESS", *match.span()
    if "вул" in text or "просп" in text or "пр-т" in text or "бул" in text or "пл." in text:
        for match in _ukrainian().finditer(text):
            yield "ADDRESS", *match.span("street")
            for kind, group in (("LOCATION", "town"), ("POSTAL_CODE", "code")):
                if match[group]:
                    yield kind, *match.span(group)
