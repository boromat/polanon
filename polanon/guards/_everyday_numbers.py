"""Numbers in the words of a letter, a chat and a stamp rather than those of a form.

:mod:`polanon.guards._papers_abroad` reads "Passport: A04829173". Here are the same papers as people
mention them, "na podstawie włoskiej karty identyfikacyjnej CA41755KL", "Kopie des Reisepasses
C7VHT3K29", "legitka: s 90417", and the numbers a firm puts on its own letters, "Nasz znak:
DHR/4417/2026". The rules are of the same kind: a label, and the shape the number has.

"Our ref: FV/2026/0417" is an invoice, which names nobody: :mod:`polanon.guards._trade_papers`.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

from polanon.guards._labelled_numbers import (
    _DRIVING,
    _FOREIGN_LICENCE_VALUE,
    _NO,
    _NO_COUNT,
    _NOT_COUNTED,
    _NR,
    _SEP,
    Found,
    _is_somebodys,
)
from polanon.guards._papers_abroad import _ENDS
from polanon.guards._personal_numbers import _NUMBER, Rule, _after, _digits, _rule, read

#: Whose paper it is, before its name or after it: "włoskiej", "ukraiński", "zagranicznym".
_NATION = (
    r"(?:w[łl]osk|niemieck|czesk|s[łl]owack|ukrai[ńn]sk|bia[łl]orusk|rumu[ńn]sk|bu[łl]garsk|litewsk"
    r"|[łl]otewsk|esto[ńn]sk|hiszpa[ńn]sk|portugalsk|francusk|holendersk|niderlandzk|belgijsk"
    r"|austriack|szwajcarsk|w[ęe]giersk|brytyjsk|irlandzk|szwedzk|du[ńn]sk|norwesk|fi[ńn]sk|greck"
    r"|chorwack|serbsk|s[łl]owe[ńn]sk|tureck|gruzi[ńn]sk|mo[łl]dawsk|ormia[ńn]sk|indyjsk|nepalsk"
    r"|wietnamsk|filipi[ńn]sk|kolumbijsk|ameryka[ńn]sk|kanadyjsk|chi[ńn]sk|zagraniczn|obc)[^\W\d_]{1,4}"
)
_ID = r"dow[oó]d(?:u|em|zie)?(?:\s+(?:osobist\w{1,3}|to[żz]samo[śs]ci))?"
_PASSPORT = r"paszport(?:u|em|cie)?"
_FOREIGN_PAPER = (
    rf"(?:kart(?:a|y|ę|e|ą|cie)\s+(?:identyfikacyjn\w{{1,3}}|to[żz]samo[śs]ci)"
    rf"|{_NATION}\s+(?:{_ID}|{_PASSPORT})|(?:{_ID}|{_PASSPORT})\s+{_NATION})"
    rf"(?:,?\s+(?:seri[aięy]|i|o|to|{_NR})){{0,4}}{_SEP}"
)
#: Letters with four digits at least among them, the two shapes of a Polish paper apart.
_PAPER_VALUE = (
    r"(?![A-Z]{3} ?\d{6}(?!\w))(?![A-Z]{2} ?\d{7}(?!\w))"
    r"(?P<value>[A-Z]{1,3} \d{5,8}|(?=[A-Z]{0,8}\d)[A-Z0-9]{7,12})" + _ENDS + _NO_COUNT
)

# ---------- letters ----------

#: What a firm or an office calls its letter by.
_REFERENCE = (
    r"(?:znak\s+(?:pisma|sprawy|akt)|(?:nasz|wasz|pa[ńn]stwa)\s+znak|znak(?=\s?:)"
    r"|l\.\s?dz\.|liczba\s+dziennika|(?:dotyczy|dot\.|odpowied[źz]\s+na|odpowiedzi\s+na)\s+pism(?:o|a)"
    rf"(?=\s+(?:{_NR}|znak))|pism(?:o|a|em|u)\s+(?:o\s+)?(?:znak(?:u|iem)?|{_NR})"
    r"|(?:your|our)\s+ref(?:erence)?\b\.?|(?:unser|ihr)\s+zeichen"
    r"|(?:nos|vos)\s+r[ée]f(?:[ée]rences?)?\b\.?|[nv]/\s?r[ée]f\b\.?|(?:nostro|vostro)\s+rif\b\.?"
    r"|(?:nuestra|vuestra|su)\s+ref(?:erencia)?\b\.?|(?:ons|uw)\s+kenmerk"
    r"|(?:naše|vaše)\s+zna[čc]ka|[čc]\.\s?j\.)"
    rf"(?:\s+{_NR})?{_SEP}"
)
#: Letters that open the number of an invoice or an order.
OF_TRADE = (
    r"(?:FVS?|FA|FS|FZ|FK|FKOR|KFV|KOR|PF|PRO|ZAM|ZLEC|ZO|ZS|WZ|PZ|OF|INV|PO|SO|CN|DN|RE|RG|AB|LS"
    r"|DDT|BL|BC)"
)
#: Parts joined by signs: "DHR/4417/2026/KW", "ZP-26-4417", "RDF/618204/26/357".
_REFERENCE_VALUE = (
    rf"(?!{OF_TRADE}[/ -]?\d)(?!(?:ISO|IEC|DIN|PN|EN|RFC)[/ -])"
    r"(?P<value>[A-Z0-9][A-Za-z0-9]{0,11}(?:[/._-][A-Za-z0-9]{1,12}){1,8})(?![\w/]|[._-]\w)"
    + _NOT_COUNTED
)

# ---------- land registers, cars ----------

_CAR_PAPER = (
    r"dow(?:[óo]d|odu|odem)\s+rejestracyjn\w{1,3}\s+(?:auta|samochodu|pojazdu|naczepy|przyczepy"
    rf"|ci[ąa]gnika|motocykla)(?:,?\s+(?:seri[aięy]|i|o|{_NR})){{0,4}}{_SEP}"
)
_DRIVER_CARD = (
    rf"(?:kart(?:a|y|ę|e|ą|cie)\s+kierowcy(?:\s+{_NR})?|fahrerkarte(?:nnummer|\s+nr\.?)?"
    rf"|(?:driver|tachograph)\s+card(?:\s+{_NO})?){_SEP}"
)
_CARD_OWNER = r"legitymacj|legitk"

RULES: tuple[Rule, ...] = (
    # --- papers of a person ---
    _rule(
        "DOCUMENT_NUMBER",
        "identyfikacyjn tożsamo tozsamo dowod dowód paszport",
        _after(_FOREIGN_PAPER, _PAPER_VALUE),
        _digits(4),
    ),
    # A Belarusian passport has the shape of a Polish one.
    _rule(
        "PL_PASSPORT",
        "paszport",
        _after(
            rf"(?:{_NATION}\s+{_PASSPORT}|{_PASSPORT}\s+{_NATION})(?:\s+{_NR})?{_SEP}",
            r"(?P<value>[A-Z]{2} ?\d{7})(?!\w)",
        ),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "reisepass personalausweis",
        _after(
            r"(?:reisepass|personalausweis)es(?:\s+(?:nr\.?|nummer|mit\s+der\s+nummer))?\s?:?\s{1,2}",
            r"(?P<value>(?=[A-Z]{0,8}\d)[A-Z0-9]{8,10})(?!\w)",
        ),
        _digits(3),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "legitymacj legitk",
        _after(
            rf"(?:{_CARD_OWNER})\w{{1,2}}(?:\s[^\W\d_]{{4,14}}){{0,2}}\s?:\s{{0,3}}",
            r"(?P<value>[A-Za-z] \d{4,7})(?!\w)" + _NOT_COUNTED,
        ),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "koncesj",
        _after(rf"koncesj(?:a|i|ę|e|ą)(?:\s[^\W\d_]{{1,20}}){{0,4}}\s+{_NR}{_SEP}", _NUMBER),
        _is_somebodys,
    ),
    _rule(
        "COMPANY_ID",
        "ceidg",
        _after(
            rf"CEIDG(?:\s+(?:pod\s+)?{_NR})?{_SEP}",
            r"(?P<value>\d{4,9}/(?:19|20)\d\d)(?![\w/])",
        ),
    ),
    _rule(
        "KRS",
        "wpisan",
        _after(
            r"wpisan(?:a|y|e|ej|ego|ą)(?:\s[^\W\d_]{1,20}){0,4}\s+pod\s+(?:numerem|nr\b\.?|poz\w{0,6}\.?)"
            r"\s{1,2}",
            r"(?P<value>000\d{7})(?!\d)",
        ),
    ),
    # The checksum does not matter after its label, nor does the space: "NIP: PL 7412086395".
    _rule("NIP", "nip", _after(rf"NIP(?:\s+{_NR})?{_SEP}", r"(?P<value>PL \d{10})(?!\w)")),
    _rule(
        "DOCUMENT_NUMBER",
        "card identit",
        _after(
            r"(?:ID|identity)\s+card\s{1,2}|carte\s+d['\u2019]\s?identit[ée],?\s+n[°º.]\s{0,2}",
            r"(?P<value>(?=[A-Z]{0,8}\d)(?=\d{0,8}[A-Z])[A-Z0-9]{8,10})(?!\w)",
        ),
        _digits(2),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "naklejk",
        _after(
            rf"naklejk(?:a|i|ę|ą|ce)\s+wiz(?:y|ow\w{{1,3}})(?:\s+{_NR})?{_SEP}",
            r"(?P<value>[A-Z]{1,4} ?\d{6,9})(?!\w)",
        ),
    ),
    # --- driving ---
    _rule(
        "DRIVING_LICENCE",
        "jazdy",
        _after(
            rf"praw(?:o|a|em)\s+jazdy\s+wydan\w{{1,3}}\s+(?:w|we|przez)\s[^\n,;.\d]{{3,30}},?\s+{_NR}{_SEP}",
            r"(?P<value>(?=[A-Z]{0,8}\d)[A-Z0-9]{8,16})(?![\w/-])",
        ),
        _digits(5),
    ),
    # A Polish one in an English letter: "my driving licence (no. 15092/17/1261)".
    _rule(
        "DRIVING_LICENCE",
        "driv",
        _after(
            rf"{_DRIVING}\s+licen[cs]e\s?\(\s?{_NO}{_SEP}",
            r"(?P<value>\d{4,6}/\d{2}/\d{4})(?![\w/])",
        ),
    ),
    _rule(
        "DRIVING_LICENCE",
        "driv",
        _after(
            rf"{_DRIVING}\s+licen[cs]e\s?\(\s?{_NO}{_SEP}|{_DRIVING}\s+{_NO}{_SEP}",
            _FOREIGN_LICENCE_VALUE,
        ),
        _digits(5),
    ),
    _rule(
        "DRIVING_LICENCE",
        "kierowcy fahrerkarte card",
        _after(
            _DRIVER_CARD, r"(?P<value>[A-Z]{1,3} ?\d{13,16}|(?=[A-Z]{0,3}\d)[A-Z0-9]{14,16})(?!\w)"
        ),
    ),
    # Of another country, by its shape, wherever the word stands: "prawo jazdy obcego kraju (no.".
    _rule(
        "DOCUMENT_NUMBER",
        "rejestracyjn",
        _after(_CAR_PAPER, r"(?P<value>[A-Z]{2,3}(?:/[A-Z]{3})?[ ]?(?:nr\s)?\d{6,8})(?!\w)"),
    ),
    # --- taxes and insurance ---
    _rule(
        "TAX_ID",
        "vergi vkn tckn t.c.",
        _after(
            r"(?:vergi\s+(?:kimlik\s+)?(?:no\b|numaras\w)\.?|VKN|TCKN|T\.C\.\s+kimlik\s+no\b)\s?:?\s{0,2}",
            r"(?P<value>\d{10,11})(?!\w)",
        ),
    ),
    # --- letters ---
    # Of a firm's paper, in three parts at least: "sygnatura RDF/618204/26/357".
    _rule(
        "CASE_REFERENCE",
        "sygn",
        _after(
            rf"sygn(?:atur(?:a|y|ą|ę|ze)|\.)(?:\s+(?:pisma|sprawy|dokumentu|akt))?(?:\s+{_NR})?{_SEP}",
            rf"(?!{OF_TRADE}[/ -]?\d)(?P<value>[A-Z]{{2,6}}(?:/[A-Z0-9]{{1,10}}){{2,6}})(?![\w/])",
        ),
        _digits(4),
    ),
    _rule(
        "CASE_REFERENCE",
        "znak dz. dziennika pism ref réf rif zeichen kenmerk značka znacka č. c.",
        _after(_REFERENCE, _REFERENCE_VALUE),
        _is_somebodys,
        r"[a-z0-9][/._-][a-z0-9]",
    ),
    # --- land registers ---
    _rule(
        "LAND_REGISTER",
        "kw",
        _after(
            rf"(?:star|dawn|poprzedni)\w{{1,3}}\s+{_NR}\s+KW{_SEP}",
            r"(?P<value>\d{1,3} \d{3}|\d{4,8})(?![\w/]|[ -]?\d|[.,]\d)",
        ),
    ),
    _rule(
        "LAND_REGISTER",
        "kw",
        _after(
            rf"{_NR}\s+KW(?:\s[^\W\d_]{{3,20}}){{0,2}}{_SEP}",
            r"(?P<value>\d{8})(?![\w/-]|[.,]\d)",
        ),
    ),
)

#: Shapes that say enough beside a word standing anywhere in the text.
BESIDE_A_WORD: tuple[Rule, ...] = (
    _rule(
        "TAX_ID",
        "nino insurance hmrc paye p45 p60 ubezpiecz",
        r"(?<![\w-])(?P<value>(?![DFIUV])[A-Z](?!O)[A-Z] ?\d{2} ?\d{2} ?\d{2} ?[A-D])(?![\w-])",
    ),
    _rule(
        "TAX_ID",
        "ni",
        r"(?<!\w)NI[ ](?i:number|no\.?)(?:[ ]is|[ ]was)?[ ]?:?[ ](?P<value>(?![DFIUV])[A-Z]"
        r"(?!O)[A-Z]"
        r" ?\d{2} ?\d{2} ?\d{2} ?[A-D])(?![\w-])",
        shape=r"ni n[ou]",
    ),
    # Shapes of one country each, a few words after what names them.
    _rule(
        "TAX_ID",
        "afiliaci seguridad nuss",
        r"(?<![\w-])(?P<value>\d{2}[ /-]\d{8}[ /-]\d{2})(?![\w-])",
    ),
    _rule(
        "TAX_ID",
        "rodné rodne rodného rodneho",
        r"(?<![\w/-])(?P<value>\d{2}[0-35-8]\d[0-3]\d ?/ ?\d{3,4})(?![\w/-])",
    ),
    _rule("TAX_ID", "pps", r"(?<![\w-])(?P<value>\d{7}[A-W][A-IW]?)(?![\w-])"),
    _rule(
        "DRIVING_LICENCE",
        "licence license",
        r"(?<![\w-])"
        r"(?P<value>(?=[A-Z9]{5})[A-Z]{2,5}9{0,3} ?\d[0156]\d[0-3]\d{2} ?[A-Z][A-Z9]\d[A-Z]{2})"
        r"(?![\w-])",
        _digits(6),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "ausweis reisepass identiteitskaart identity passport paspoort identit dowodu dowód",
        r"(?<=\()(?:(?i:nr|no|n°)\.? ?)?(?P<value>(?=[A-Z]{0,8}\d)(?=\d{0,8}[A-Z])[A-Z0-9]{9})"
        r"(?=\))",
        _digits(3),
    ),
    # Two digits and six fours are a Polish account, its sum right or not.
    _rule(
        "IBAN",
        "kont rachun przelew bank wpłat wplat",
        r"(?<![\w-])(?<!\d )(?P<value>\d{2}(?: \d{4}){6})(?![\w-]| \d)",
    ),
    # The German number holds a birth date: "65 120485 K 009".
    _rule(
        "CUSTOMER_NUMBER",
        "versicherung rvnr ubezpiecz",
        r"(?<![\w-])(?P<value>\d{2} ?(?:0[1-9]|[12]\d|3[01])(?:0[1-9]"
        r"|1[0-2])\d{2} ?[A-Z] ?\d{3})(?![\w-])",
    ),
    # A list of those who got one: "Legitymacje wydano: Anna Kret (0318/UJ/24), ...".
    _rule(
        "DOCUMENT_NUMBER",
        _CARD_OWNER.replace("|", " "),
        r"(?<=[^\W\d_]\s\()(?P<value>\d{3,6}/[A-Z]{1,6}/\d{2,4})(?=\))",
    ),
    _rule(
        "LAND_REGISTER",
        "kw wieczyst hipote ksi",
        r"(?<![\w/])(?P<value>[a-z]{2}\d[a-z]/\d{8}/\d)(?![\w/])",
    ),
)


def everyday_numbers(text: str, enabled: set[str]) -> Iterator[Found]:
    """Yield every number of an enabled type that the rules of this module find."""
    yield from read(text, enabled, BESIDE_A_WORD)
    yield from read(text, enabled, RULES, near_its_words=True)


#: What names an invoice right before digits that pass for another number.
_AN_INVOICE = re.compile(
    r"(?i)(?<![^\W\d_])(?:faktur\w{0,3}|fakt[úu]r\w{0,3}|invoice|rechnung(?:snummer)?|facture|fattura"
    r"|factura|factuur|objedn[áa]vk\w{1,2}|zam[óo]wieni\w{1,2}|order|bestellung)"
    r"\s*(?:(?:nr|numer|no|n[°ºo]|[čc])\b\.?|number|#)?[ \t:.#]*\Z"
)


def follows_an_invoice(text: str, start: int) -> bool:
    """Whether what starts here is the number of an invoice or an order: "Faktura č. 250100417"."""
    return _AN_INVOICE.search(text, max(0, start - 40), start) is not None
