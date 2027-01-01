"""Claims, student cards, licences and land registers in the other words people name them by.

:mod:`polanon.guards._labelled_numbers` and :mod:`polanon.guards._personal_numbers` read these
numbers after the label a form prints. A letter says "szkodę zarejestrowano pod numerem", a chat
"leg. stud.", a driver writes the slashes of a licence apart. The rules are of the same kind.

An invoice's or an order's number is not here on purpose: it names nobody and a model needs it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

from polanon.guards._labelled_numbers import (
    _CONTRACT_KIND,
    _NO,
    _NOT_COUNTED,
    _NR,
    _NUMMER,
    _OF_A_DAY,
    _SEP,
    Found,
    _is_somebodys,
)
from polanon.guards._personal_numbers import (
    _COLON,
    _NO_PHONE,
    _NUMBER,
    _ON,
    Rule,
    _after,
    _digits,
    _rule,
    read,
)

#: Letters that open a standard or an amount, "ISO 27001" and "PLN 12000", not a number.
_NO_PREFIX = r"(?!(?:PLN|EUR|USD|GBP|CHF|CZK|UAH|ISO|IEC|DIN|PN|EN|RFC|NR|VAT|PKT|ART)[ /-])"
#: The same number with its letters apart: "ERN 4417559".
_SPACED = _NO_PREFIX + _NUMBER.replace(
    "(?P<value>",
    r"(?P<value>[A-Z]{1,5}\d{0,3} \d{1,12}(?:[ /-]\d{2,8}){0,4}(?:[/-]\d)?(?![ /-]?\d)|",
    1,
)
#: A number that says enough without "nr": letters with digits, "PL2026041755", its parts apart
#: by signs, "26/04417", or seven digits.
_TELLING = re.compile(r"[A-Z]{1,5}[ /-]?\d.*|\d+[/-].*|\d{7,}")


def tells_enough(value: str) -> bool:
    """Whether a number is one somebody gave by its shape alone, with no "nr" before it."""
    return (
        _is_somebodys(value)
        and sum(map(str.isdigit, value)) >= 5
        and _TELLING.fullmatch(value) is not None
    )


# ---------- papers of a student, a pensioner, an officer ----------

_CARD_KIND = (
    r"(?:\s(?:(?:studenck|szkoln|uczniowsk|s[łl]u[żz]bow|prasow|nauczyciel|doktoranck|cz[łl]onkowsk"
    r"|zwi[ąa]zkow|poselsk|senatorsk|kombatan|wojskow|policyj|ubezpieczeniow|elektroniczn|partyjn"
    r"|emeryt|renci)[^\W\d_]{0,7}(?:-[^\W\d_]{3,12})?|ZUS|KRUS|seniora|inwalidy|dawcy|krwi"
    r"|honorowego"
    r"|osoby|niepe[łl]nosprawnej|studenta|ucznia|radcy|adwokata|prawnego)){0,4}"
)
_CARD = (
    rf"(?:(?:m?legitymacj[aięeą]|legitk[aięeą]){_CARD_KIND}"
    r"|leg\.(?:\s?(?:stud|szk|s[łl]u[żz]b|s[łl]|pras|emer|naucz)\.?)?)"
)
_FOREIGN_CARD = (
    rf"(?:student|press|school|staff|service|veteran)(?:\s+id)?\s+card(?:\s+{_NO})?{_SEP}"
    rf"|(?:studenten|sch[üu]ler|dienst|presse|rentner)ausweis(?:{_NUMMER}|\s+{_NUMMER})?{_SEP}"
    r"|carte\s+d['\u2019]?\s?[ée]tudiant(?:\s+n[°ºo.]{1,2})?\s?:?\s{0,2}"
    r"|(?:[čc][íi]slo\s+)?studentsk\w{1,4}\s+pr[ůu]kaz\w{0,2}(?:\s+[čc]\.)?\s?:?\s{0,2}"
    rf"|ISIC(?:\s+(?:{_NR}|{_NO}))?{_SEP}"
)

# ---------- claims ----------

_CLAIM = (
    r"(?:szkod(?:a|y|ę|e|ą|zie)|roszczeni(?:e|a|u|em))"
    r"(?:\s(?:(?:komunikacyjn|maj[ąa]tkow|osobow|ca[łl]kowit|cz[ęe][śs]ciow|mieszkaniow|rzeczow"
    r"|parkingow|transgraniczn|zagraniczn|[łl][ąa]cznikow)[^\W\d_]{1,4}|OC|AC|NNW|z|polisy)){0,3}"
)
_CLAIM_FILE = (
    r"(?:(?:spraw|akt|teczk)[aięeyąo]?w?\s+szkodow\w{1,3}"
    rf"|{_NR}\s+(?:zg[łl]oszenia\s+(?:szkody|roszczenia)|akt\s+szkod\w{{1,5}}|szkodow\w{{1,3}}))"
)
_FOREIGN_CLAIM = (
    rf"claims?\s+ref(?:erence)?\b\.?(?:\s+{_NO})?{_SEP}"
    rf"|schadens?(?:fall|meldung|akte)?{_NUMMER}{_SEP}|schaden(?:sfall|fall"
    rf"|smeldung)?\s+{_NUMMER}{_SEP}"
    r"|sinistre\s+(?:n[°ºo]\.?|num[ée]ro)\s{0,2}:?\s{0,2}"
    r"|(?:num[ée]ro\s+de|n[°º]\s?(?:de\s+)?)\s{0,2}sinistre\s?:?\s{0,2}"
    r"|[čc][íi]slo\s+(?:[šs]kody|[šs]kodn[íi]\s+ud[áa]losti|pojistn[ée]\s+ud[áa]losti)\s?:?\s{0,2}"
    r"|(?:[šs]kod[auy]|[šs]kodn[íi]\s+ud[áa]lost|pojistn[áaé]\s+ud[áa]losti?)\s+[čc]\.\s?:?\s{0,2}"
)

# ---------- customers without "nr" ----------

#: "klient 88140-227", "pacjent PC-20933", "Klient 88140227". A date, a version and an amount stand
#: after the word as well, "klient 2026-12-03", "klient TLS-1.3", "klient 1200000 zł".
_ONE_ALONE = r"(?:klient|abonent|pacjent)(?:k[aię]|a|em|owi)?"
_OF_A_CUSTOMER = (
    r"(?!(?:SQL|CVE|RFC|ISO|IEC|DIN|PN|EN|TLS|SSL|SSH|VPN)[/-])(?!(?:19|20)\d{6}(?!\d))"
    r"(?P<value>\d{4,8}-\d{3,5}|[A-Z]{1,3}[/-]\d{5,8}|\d{7,9})(?![\w/-]|[.,:]\d"
    r"|\s?(?:zł|pln|eur|usd|gbp|[€$£%])(?!\w))"
)


def _is_no_range(value: str) -> bool:
    """Whether two numbers with a dash are one, "88140-227", and not from one to the other."""
    first, dash, last = value.partition("-")
    is_a_range = dash and first.isdigit() and len(first) == len(last) and first < last
    return _is_somebodys(value) and not is_a_range and not value.endswith("0000")


#: A line of a form: "klient: 77310-452", "**Pacjent:** PC-20933", "Osoba kontaktowa: 77310-452".
#: The colon says a value follows, so the words are those a field of data is read under and the
#: number may have more parts than in a sentence. A postcode, "Klient: 00-950 Warszawa", and a phone
#: are for their own rules, and a blood pressure, "pacjent: 120/80", is no number of anybody.
_LINE = r"\s?\*{0,2}:\*{0,2}\s{0,3}"
_SOMEBODYS_LINE = (
    r"(?:(?:klient|pacjent|abonent|student)(?:ka)?|pracowni(?:k|ca)|ucze[ńn]|uczennica"
    r"|osoba(?:\s(?:kontaktowa|odpowiedzialna|upowa[żz]niona|zg[łl]aszaj[ąa]ca))?"
    r"|person|customer|patient|subscriber|employee|kund(?:e|in)|patientin|mitarbeiter(?:in)?)"
)
_ON_A_LINE = (
    r"(?!(?:PLN|EUR|USD|SQL|CVE|RFC|ISO|IEC|DIN|PN|EN|TLS|SSL|SSH|VPN)[/-])"
    r"(?!(?:19|20)\d{6}(?!\d))(?!\d\d-\d{3}(?![\d-]))(?!\d{2,3}/\d{2,3}(?!\d))"
    + _NO_PHONE
    + r"(?P<value>[A-Z0-9]{1,16}(?:[/-][A-Z0-9]{1,16}){1,5}|\d{7,9})(?![\w/-]|[.,:]\d"
    r"|\s?(?:zł|pln|eur|usd|gbp|[€$£%])(?!\w))"
)
#: What a number on a line may not be followed by. The next line of a form is another field: in
#: "klient: 77310-452" over "Osoba kontaktowa:" nobody counts people.
_NOT_COUNTED_HERE = rf"(?:(?=[ \t]*[\r\n])|{_NOT_COUNTED})"
#: "Nr karty: 771034": the card of a patient, a member or a reader. One of a bank has more digits.
_CARDS_LINE = r"(?:nr|numer)\.?\s+karty"
_ON_A_CARD = (
    _NO_PHONE + r"(?P<value>(?:[A-Z]{1,5}[/-]?)?\d{5,11}|\d{2,4}(?:[ -]\d{2,4}){1,3})"
    r"(?![\w/]|[ -]?\d|[.,:]\d)"
)


def _is_a_card(value: str) -> bool:
    return 5 <= sum(map(str.isdigit, value)) < 12 and _is_somebodys(value)


# ---------- professions ----------

_MEDICAL = (
    r"(?:npwz|pwz[fl]?|praw(?:o|a|em)\s+(?:wykonywania|wyk\.)\s+zawodu"
    r"(?:\s+(?:lekarz|lekarsk|dentyst|piel[ęe]gniar|po[łl]o[żz]n|farmaceut|fizjoterapeut|diagnost"
    r"|ratownik|weterynar|psycholog)[^\W\d_]{0,6}){0,2})"
)

# ---------- driving licences ----------

_LICENCE = (
    r"(?:praw(?:o|a|em|ie)\s+jazdy|pr\.\s?(?:jazdy|j\.)|prawk\w{1,3}"
    r"|uprawnie(?:nia|ń)\s+do\s+kierowania)"
)
_FOREIGN_LICENCE = (
    r"(?:[řr]idi[čc]sk\w{1,3}\s+pr[ůu]kaz\w{0,2}|vodi[čc]sk\w{1,3}\s+preukaz\w{0,2}"
    r"|rijbewijs(?:nummer)?"
    r"|patente(?:\s+di\s+guida)?|(?:licencia|permiso|carn[ée])\s+de\s+conducir"
    r"|k[öo]rkort(?:snummer)?"
    r"|carta\s+de\s+condu[çc][ãa]o|permis(?:ul)?\s+de\s+conducere)"
    r"(?:\s+(?:[čc]|nr|n|no|num[ée]ro|numero|n[úu]mero)\b[.°º]?|\s+n[°º])?\s?:?\s{0,2}"
)

# ---------- land registers ----------

_BOOK = r"ksi[ęe](?:g\w{0,3}|dze)(?:\s+wieczyst\w{1,3})?"
_ELECTRONIC = (
    r"(?P<value>[A-Za-z]{2}\d[A-Za-z](?:\s?[/.\u2013-]\s?|\s)\d{8}(?:\s?[/.\u2013-]\s?|\s)?\d"
    r"|[A-Z]{2}\d[A-Z]\s?/\s?\d{3,8}(?:\s?/\s?\d)?)(?![\w/])"
)
_OLD = r"(?P<value>\d{4,8}(?:/\d{1,2})?)(?![\w/]|[.,-]\d)" + _NOT_COUNTED

_YEAR = re.compile(r"(?:19|20)\d\d")


def _has_its_check_digit(value: str) -> bool:
    from polanon.guards.recognizers_pl import is_valid_land_register  # it reads this module

    return is_valid_land_register(value.replace("-", "/"))


# ---------- contracts ----------

#: The parts of a contract's number after its name alone: "CONTRACT C-2026-0417".
_IN_PARTS = (
    r"(?!(?:EN|PN|ISO|DIN|IEC|UE|WE|EU|NR|RFC)[/-])"
    r"(?P<value>[A-Z]{1,6}[/-](?:[A-Z0-9]{1,8}[/-]){0,3}\d{2,8})(?![\w/-]|[.,]\d)" + _NOT_COUNTED
)


RULES: tuple[Rule, ...] = (
    _rule(
        "DOCUMENT_NUMBER",
        "legitymacj legitk leg.",
        _after(
            rf"{_CARD}\s+(?:o\s+)?{_NR}{_SEP}|{_NR}\s+{_CARD}{_ON}{_SEP}|{_CARD}{_COLON}"
            rf"|{_CARD}\s+",
            _SPACED,
        ),
        _is_somebodys,
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "card ausweis tudiant isic kaz",
        _after(
            _FOREIGN_CARD,
            _SPACED.replace("(?P<value>", r"(?P<value>\d{2,3}(?: \d{2,3}){2,3}(?![ ]?\d)|", 1),
        ),
        _digits(5),
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "szkod roszczeni",
        _after(
            rf"{_CLAIM}\s+(?:o\s+)?{_NR}{_SEP}|{_CLAIM_FILE}{_ON}(?:\s+{_NR})?{_SEP}"
            rf"|(?:szkod[ęeya]|roszczeni[ea])(?:\s[^\W\d_]{{2,20}}){{1,4}}\s+(?:pod\s+)?{_NR}{_SEP}",
            _SPACED,
        ),
        _is_somebodys,
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "szkod roszczeni",
        _after(rf"{_CLAIM}(?:{_COLON}|\s{{1,2}}\(?)", _SPACED),
        tells_enough,
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "claim schaden sinistre kody kodn koda kodu udál udal",
        _after(_FOREIGN_CLAIM, _SPACED),
        _is_somebodys,
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "claim",
        _after(
            r"claims?\s", r"(?P<value>[A-Z]{1,5}[/-](?:[A-Z0-9]{1,8}[/-]){0,3}\d{4,10})(?![\w/-])"
        ),
        _is_somebodys,
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "pwz wykonywania wyk.",
        _after(
            rf"{_MEDICAL}(?:\s+(?:o\s+)?{_NR})?{_SEP}",
            r"(?P<value>\d{2} \d{2} \d{3}|\d{3} \d{2} \d{2}|\d{1,2}[ -]?\d{3}[ -]?\d{3}[A-Z]?"
            r"|\d{5,8}[A-Z]?)"
            r"(?![\w/]|[ -]?\d|[.,]\d)(?!\s(?:wydan|lekarz|piel|zaświad))" + _NOT_COUNTED,
        ),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "gmc nmc lanr bsnr arztnummer betriebsst",
        _after(
            rf"(?:GMC|NMC)(?:\s+(?:pin|ref(?:erence)?|registration))?(?:\s+{_NO})?{_SEP}"
            rf"|(?:LANR|BSNR|(?:lebenslange\s+)?arztnummer|betriebsst[äa]ttennummer){_SEP}",
            r"(?P<value>\d{2}[A-Z]\d{4}[A-Z]|\d{7}|\d{9})(?!\w)",
        ),
    ),
    _rule(
        "DRIVING_LICENCE",
        "jazdy pr. prawk kierowania",
        rf"(?<![^\W_])(?i:{_LICENCE})[^\n;]{{0,60}}?(?<![\d/.-])"
        r"(?P<value>\d{5}\s?(?:[/.-]\s?)?\d{2}\s?(?:[/.-]\s?)?\d{4})(?![\w/-]|[.,]\d)",
    ),
    _rule(
        "DRIVING_LICENCE",
        "pj",
        r"(?<![^\W_])PJ(?i:\s+(?:nr|numer))?\s?:?\s{0,2}(?P<value>\d{5}/\d{2}/\d{4})(?![\w/])",
    ),
    _rule(
        "DRIVING_LICENCE",
        "kaz rijbewijs patente conducir kort condu",
        _after(
            _FOREIGN_LICENCE,
            r"(?P<value>[A-Z]{1,3}[ -]?\d{6,9}[A-Z]{0,2}|[A-Z]\d[A-Z0-9]{6,8}|\d{8,12}[A-Z]?"
            r"|\d{6}-\d{4})"
            r"(?!\w|[-/]\d)" + _NOT_COUNTED,
        ),
    ),
    _rule(
        "DRIVING_LICENCE",
        "hrerschein",
        _after(
            rf"f(?:ü|ue)hrerschein(?:{_NUMMER}|\s+{_NUMMER})?{_SEP}",
            r"(?P<value>[A-Z]\d{2}[A-Z0-9] [A-Z0-9]{4} [A-Z0-9]{2,3})(?!\w)",
        ),
        _digits(4),
    ),
    _rule(
        "LAND_REGISTER",
        "ksi kw land hipote",
        _after(
            rf"(?:{_BOOK}|KW|land\s+(?:and\s+mortgage\s+)?regist(?:er|ry)"
            rf"|hipotek\w{{0,2}}(?:\s+na)?)"
            rf"(?:\s+(?:KW|o|{_NR}|{_NO})){{0,3}}{_SEP}",
            _ELECTRONIC,
        ),
    ),
    _rule(
        "LAND_REGISTER",
        "kw",
        _after(
            rf"(?:dziale?\s+[IV]{{1,3}}|ksi[ęe](?:g\w{{0,3}}|dze)|oznaczeni\w{{1,2}}"
            rf"|hipotek\w{{0,2}})"
            rf"[^\n.;\d]{{0,60}}?\bKW\.?(?:\s+{_NR})?{_SEP}",
            r"(?P<value>\d{4,8}(?:/\d{1,2})?|\d{1,3} \d{3})(?![\w/]|[ -]?\d|[.,]\d)",
        ),
        lambda value: _YEAR.fullmatch(value) is None,
    ),
    # "KW nr 1234" alone is also a cash voucher, "kasa wypłaci".
    _rule(
        "LAND_REGISTER",
        "wieczyst",
        _after(
            rf"ksi[ęe](?:g[aięeą]|dze)\s+wieczyst(?:a|ej|ą)(?:\s+(?:KW|o|{_NR})){{0,3}}{_SEP}", _OLD
        ),
        _is_somebodys,
    ),
    _rule(
        "LAND_REGISTER",
        "kw",
        _after(rf"(?:dawn|star|poprzedni)\w{{1,4}}\s+KW(?:\s+{_NR})?{_SEP}", _OLD),
        _is_somebodys,
    ),
    _rule(
        "LAND_REGISTER",
        "kw",
        rf"\bKW(?i:\s+{_NR})?\s?:?\s{{0,2}}"
        r"(?P<value>\d{4,8}(?:/\d{1,2})?)(?=,?\s(?:prowadzon|(?:w|przez)\sS[ąa]d|dla\s(?:nieruch"
        r"|lokal|dzia[łl])))",
    ),
    _rule(
        "LAND_REGISTER",
        "grundbuch lastnictv",
        _after(
            r"grundbuch[^\n;.]{0,60}?\bblatt\s+(?:nr\.?\s?)?|grundbuchblatt\s+(?:nr\.?\s?)?"
            r"|list\w{0,2}\s+vlastnictv[íi]\s+(?:[čc]\.|[čc][íi]slo)\s?:?\s{0,2}",
            r"(?P<value>\d{4,6})(?!\w|[.,/-]\d)",
        ),
        lambda value: _YEAR.fullmatch(value) is None,
    ),
    _rule(
        "CONTRACT_NUMBER",
        "porozumieni smlouv zmluv contrat contrato contratto overeenkomst vertrag vereinbarung",
        _after(
            rf"porozumieni(?:e|a|u|em)(?:\s[^\W\d_]{{1,20}}){{0,2}}(?:,?\s+{_OF_A_DAY},?)?\s+{_NR}{_SEP}"
            r"|(?:smlouv|zmluv)[ayuoě]\w{0,2}(?:\s[^\W\d_]{1,20}){0,3}\s+[čc]\.\s{0,2}"
            r"|contrat(?:o|to)?(?:\s+de\s+[^\W\d_]{3,20})?\s+n(?:[°ºr.]{1,2}|[úu]mero"
            r"|um[ée]ro)\s?:?\s{0,2}"
            rf"|(?:[^\W\d_]{{1,20}})?(?:vertrag|vereinbarung|overeenkomst)(?:es"
            rf"|s)?\s+{_NUMMER}{_SEP}",
            _NUMBER,
        ),
        _is_somebodys,
    ),
    # "z polisy OCK 0041 7700 12".
    _rule(
        "CONTRACT_NUMBER",
        "polis",
        _after(
            rf"polis(?:a|y|ę|e|ą|ie){_CONTRACT_KIND}{{0,3}}\s+",
            r"(?P<value>[A-Z]{2,4} \d{3,6}(?: \d{2,6}){1,4})(?![\w/-]|[ ]?\d|[.,]\d)"
            + _NOT_COUNTED,
        ),
        _is_somebodys,
    ),
    # "polisy na życie TZ/0044918/B".
    _rule(
        "CONTRACT_NUMBER",
        "polis",
        _after(
            rf"polis(?:a|y|ę|e|ą|ie){_CONTRACT_KIND}{{0,3}}\s+\(?",
            r"(?!(?:EN|PN|ISO|DIN|IEC|UE|WE|EU|NR|RFC)[/-])"
            r"(?P<value>[A-Z]{1,6}[/-](?:[A-Z0-9]{1,8}[/-]){0,3}[A-Z0-9]{1,8})(?![\w/-]|[.,]\d)",
        ),
        tells_enough,
        r"[a-z][/-][a-z0-9]",
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "klient abonent pacjent",
        _after(rf"{_ONE_ALONE}\s{{1,2}}", _OF_A_CUSTOMER + _NOT_COUNTED),
        _is_no_range,
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "klient pacjent abonent student pracowni uczeń uczen uczennica osoba person customer"
        " patient subscriber employee kunde kundin mitarbeiter",
        _after(_SOMEBODYS_LINE + _LINE, _ON_A_LINE + _NOT_COUNTED_HERE),
        lambda value: tells_enough(value) and _is_no_range(value),
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "karty",
        _after(_CARDS_LINE + _LINE, _ON_A_CARD + _NOT_COUNTED_HERE),
        _is_a_card,
    ),
    # Without "nr": "Contract C-2026-0417".
    _rule(
        "CONTRACT_NUMBER",
        "contract agreement vertrag",
        _after(
            r"(?:contract|agreement|vertrag)\s+",
            _IN_PARTS,
        ),
        _is_somebodys,
        r"[/-]\d\d",
    ),
)

#: Shapes that say enough beside a word standing anywhere in the text.
BESIDE_A_WORD: tuple[Rule, ...] = (
    # The list of a firm's drivers: "Prawa jazdy: Jan Lis - 00518/11/2004; Ewa Lis - 00519/12/2004".
    _rule(
        "DRIVING_LICENCE",
        "jazdy",
        r"(?<![\w/-])(?P<value>\d{5}/\d{2}/\d{4})(?![\w/-])",
        shape=r"/\d\d/",
    ),
    # A land register's number with dashes has no label at times, but has its check digit.
    _rule(
        "LAND_REGISTER",
        "ksi odpis wieczyst hipote nieruchom notari dzia",
        r"(?<![\w-])(?P<value>[A-Z]{2}\d[A-Z]-\d{8}-\d)(?![\w-])",
        lambda value: _has_its_check_digit(value),
    ),
    # A record of birth, marriage or death as the civil registry numbers it: the office's seven
    # digits, "00", the kind of record, the year and the record. No order or case is written so,
    # and a copy of the record prints it with no label: the shape says enough, the words are in it.
    _rule(
        "DOCUMENT_NUMBER",
        "au am az",
        r"(?<![\w/.-])(?P<value>\d{7} ?/ ?00 ?/ ?(?i:AU|AM|AZ) ?/ ?(?:1[89]|20)\d{2} ?/ ?\d{1,6})"
        r"(?![\w/-]|[.,]\d)",
        shape=r"\d{7} ?/ ?00 ?/",
    ),
)


def claims_and_papers(text: str, enabled: set[str]) -> Iterator[Found]:
    """Yield every number of an enabled type that a label of this module names."""
    yield from read(text, enabled, RULES, near_its_words=True)
    yield from read(text, enabled, BESIDE_A_WORD)
