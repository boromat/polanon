"""Personal numbers, permits, visas and registers of other countries, and papers of a car.

:mod:`polanon.guards._personal_numbers` reads the numbers of the countries most invoices come from.
Here are those of the others a Polish employer, landlord or carrier meets, "CNP", "asmens kodas",
"РНОКПП", what an office gives a foreigner, a visa or a permit, and the papers of a car. The rules
are of the same kind: a label, and the shape the country gives the number. A label of a few letters
counts in capitals alone, and only before as many digits as its number has.
"""

from __future__ import annotations

from collections.abc import Iterator

from polanon.guards._labelled_numbers import (
    _NO,
    _NOT_COUNTED,
    _NR,
    _NUMMER,
    _SEP,
    Found,
    _is_somebodys,
)
from polanon.guards._personal_numbers import (
    _NUMBER,
    _ON,
    Rule,
    _after,
    _digits,
    _rule,
    read,
)

#: Between a label and its number, with the words other languages have for "no.".
_N = (
    r"(?:\s+(?:n\.?[°ºo]\.?|n[°º.]|nr\.?|no\.?|num[ée]ro|n[úu]mero|[čc]\.|[čc][íi]slo))?"
    r"\s?[:=]?\s{0,3}"
)
_ENDS = r"(?![\w/]|[.,-]\d)"

_PERMIT = r"zezwoleni(?:e|a|u|em)\s+na\s+(?:pobyt|prac[ęe])(?:\s(?!nr|numer)[^\W\d_]{1,20}){0,5}"
_FOREIGN_PERMIT = (
    r"(?:residence\s+(?:permit|card)|work\s+permit|biometric\s+residence\s+permit|BRP"
    r"|aufenthaltstitel|aufenthaltserlaubnis|titre\s+de\s+s[ée]jour|carte\s+de\s+s[ée]jour"
    r"|permesso\s+di\s+soggiorno|povolen[íi]\s+k\s+pobytu|verblijfsvergunning)"
)
_VISA = r"wiz(?:a|y|ę|ą|ie)(?:\s(?!nr|numer)[^\W\d_]{1,20}){0,3}"
_BOOKLET = (
    r"(?:ksi[ąa][żz]eczk(?:a|i|ę|ą)\s+(?:wojskow|sanitarn|[żz]eglarsk|zdrowia|sanitarno)[^\W\d_]{0,3}"
    r"(?:-[^\W\d_]{3,20})?(?:\s+do\s+cel[óo]w\s+[^\W\d_]{3,12}-[^\W\d_]{3,20})?"
    r"|kart(?:a|y|ę|ą)\s+w[ęe]dkarsk\w{1,2}|patent(?:u|em)?\s+(?:[żz]eglarsk|sternik)\w{0,4}"
    r"|pozwoleni(?:e|a|u|em)\s+na\s+bro[ńn]|kart(?:a|y|ę|ą)\s+polaka)"
)
_CAR_PAPER = (
    r"(?:kart(?:a|y|ę|ą)\s+pojazdu|dow(?:[óo]d|odu|odem)\s+rejestracyjn\w{1,3}"
    r"|pozwoleni(?:e|a|u|em)\s+czasow\w{1,3})"
)
#: The register of a commercial court: "RCS Montfleur B 123 456 789".
_COURT_TOWN = r"(?:\s+(?:de\s+)?(?-i:[A-ZÀ-ÖØ-Þ])[\w'\u2019-]{1,30}){1,3}"


RULES: tuple[Rule, ...] = (
    # --- people ---
    _rule(
        "TAX_ID",
        "seguridad NUSS",
        r"(?<!\w)(?:NUSS|(?i:(?:n[úu]mero|n[°º.]{1,2}|afiliaci[óo]n)\s(?:de\s|a\s)?(?:la\s)?"
        rf"seguridad\ssocial)){_N}(?P<value>\d{{2}}[ /-]?\d{{7,8}}[ /-]?\d{{2}}){_ENDS}",
    ),
    _rule(
        "TAX_ID",
        "CNP personal EMŠO EMSO JMBG",
        r"(?<!\w)(?:CNP|EM[ŠS]O|JMBG|(?i:cod(?:ul)?\snumeric\spersonal))"
        rf"{_N}(?P<value>\d{{13}}){_ENDS}",
    ),
    _rule(
        "TAX_ID",
        "EGN ЕГН OIB AMKA ΑΜΚΑ isikukood asmens kimlik",  # noqa: RUF001
        r"(?<!\w)(?:EGN|ЕГН|OIB|AMKA|ΑΜΚΑ|(?i:isikukood|asmens\skodas|kimlik\sno))"  # noqa: RUF001
        rf"{_N}(?P<value>\d{{10,11}}){_ENDS}",
    ),
    _rule(
        "TAX_ID",
        "personas",
        _after(rf"personas\skods{_N}", rf"(?P<value>\d{{6}}-?\d{{5}}){_ENDS}"),
    ),
    _rule(
        "TAX_ID",
        "РНОКПП ІПН ИНН ΑΦΜ AFM",
        rf"(?<!\w)(?:РНОКПП|ІПН|ИНН|ΑΦΜ|AFM){_N}(?P<value>\d{{9,12}}){_ENDS}",
    ),
    _rule(
        "TAX_ID",
        "tunnus HETU",
        rf"(?<!\w)(?:HETU|(?i:henkil[öo]tunnus)){_N}(?P<value>\d{{6}}[-+A-FU-Y]\d{{3}}[0-9A-Y]){_ENDS}",
    ),
    _rule(
        "TAX_ID",
        "TAJ kennitala adóazonos adoazonos",
        r"(?<!\w)(?:TAJ(?:[ -]?sz[áa]m)?|(?i:kennitala|ad[óo]azonos[íi]t[óo](?:\s+jel)?))"
        rf"{_N}(?P<value>\d{{3}}[ -]?\d{{3}}[ -]?\d{{3,4}}|\d{{6}}-\d{{4}}){_ENDS}",
    ),
    _rule(
        "TAX_ID",
        "adósz adosz",
        _after(
            rf"(?:k[öo]z[öo]ss[ée]gi\s+)?ad[óo]sz[áa]m{_N}",
            rf"(?P<value>\d{{8}}-\d-\d{{2}}){_ENDS}",
        ),
    ),
    _rule(
        "TAX_ID",
        "fiscal SPI contribuinte NIF CIF",
        r"(?<!\w)(?:SPI|NIF(?:\sPT)?|(?i:num[ée]ro\sfiscal(?:\sde\sr[ée]f[ée]rence)?"
        rf"|(?:n[úu]mero\sde\s)?contribuinte)){_N}"
        rf"(?P<value>[0-3]\d ?\d{{2}} ?\d{{3}} ?\d{{3}} ?\d{{3}}|\d{{3}} ?\d{{3}} ?\d{{3}}){_ENDS}",
    ),
    _rule(
        "TAX_ID",
        "CIF NIF",
        rf"(?<!\w)(?:CIF|NIF){_N}(?P<value>ES[ -]?(?:[A-Z]-?\d{{7}}[0-9A-Z]|\d{{8}}[A-Z])){_ENDS}",
    ),
    _rule(
        "TAX_ID",
        "medicare MBI",
        rf"(?<!\w)(?:MBI|(?i:medicare)(?:\s+(?i:{_NO}))?){_SEP}"
        rf"(?P<value>\d[A-Z][A-Z0-9]\d[ -]?[A-Z][A-Z0-9]\d[ -]?[A-Z]{{2}}\d{{2}}){_ENDS}",
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "adhérent adherent assur abonn allocataire",
        _after(
            r"(?:num[ée]ro|n[°º])\s?d['\u2019]\s?(?:adh[ée]rent|assur[ée]e?|abonn[ée]e?|allocataire)"
            r"\s?:?\s{0,3}",
            _NUMBER,
        ),
        _is_somebodys,
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "kranken versicherten kvnr",
        _after(
            r"(?:krankenversicherten|versicherten|krankenversicherungs)(?:nummer|-?nr\.?)\s?:?\s{0,3}"
            r"|kvnr\s?:?\s{0,3}",
            r"(?P<value>[A-Z]\d{9})(?!\w)",
        ),
    ),
    # The Belgian number has a shape no date and no version has: "79.08.14-213.15".
    _rule(
        "TAX_ID",
        "-",
        r"(?<![\w.-])(?P<value>\d{2}\.(?:0\d|1[0-2])\.[0-3]\d-\d{3}\.\d{2})(?![\w-]|\.\d)",
        shape=r"\.\d\d-\d{3}\.\d",
    ),
    _rule(
        "TAX_ID",
        "ubezpieczenia",
        # Eleven digits are a PESEL: "numer ubezpieczenia społecznego".
        _after(
            rf"{_NR}\s+ubezpieczenia(?:\s[^\W\d_]{{1,20}}){{1,5}}\s?:\s{{0,3}}(?!\d{{11}}(?!\d))",
            _NUMBER,
        ),
        _is_somebodys,
    ),
    _rule(
        "NIP",
        "vat",
        _after(
            r"VAT(?:[ -]?(?:UE|EU))?(?:\s+(?:nr|no|id))?\.?\s?:?\s{1,3}",
            r"(?P<value>PL ?\d{10})(?!\w)",
        ),
    ),
    # --- the subject of an electronic signature, "SERIALNUMBER=PNOPL-" and a PESEL ---
    _rule(
        "PESEL",
        "pnopl",
        r"(?<!\w)PNOPL-(?P<value>\d{11})(?!\w)",
    ),
    _rule("NIP", "vatpl", r"(?<!\w)VATPL-(?P<value>\d{10})(?!\w)"),
    _rule("KRS", "ntrpl", r"(?<!\w)NTRPL-(?P<value>\d{10})(?!\w)"),
    _rule(
        "TAX_ID",
        "PNO TIN VAT",
        r"(?<!\w)(?:PNO(?!PL)|TIN|VAT(?!PL))[A-Z]{2}-(?P<value>(?=[A-Z-]{0,8}\d)[A-Z0-9-]{7,16})(?!\w)",
        _digits(6),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "PAS IDC",
        r"(?<!\w)(?:PAS|IDC)[A-Z]{2}-(?P<value>(?=[A-Z]{0,8}\d)[A-Z0-9]{7,12})(?!\w)",
        _digits(4),
    ),
    # --- papers of a person ---
    _rule(
        "DOCUMENT_NUMBER",
        "паспорт",
        rf"(?i:паспорт\w{{0,3}})(?:\s+(?i:серія|серии|№|номер)\s?){{0,2}}{_N}"
        rf"(?P<value>[А-ЯІЇЄA-Z]{{2}} ?№? ?\d{{6}}|\d{{9}}){_ENDS}",  # noqa: RUF001
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "identit sanitaria versicherungskarte cidad citoyen",
        _after(
            r"(?:carte\s+(?:nationale\s+)?d['\u2019]\s?identit[ée]|tessera\s+sanitaria"
            r"|(?:europäische\s+)?krankenversicherungskarte(?:nnummer)?"
            rf"|cart[ãa]o\s+de\s+cidad[ãa]o){_N}",
            r"(?P<value>\d{20}|\d{12}|\d{8} ?\d ?[A-Z0-9]{2}\d|\d{4}(?: \d{4}){2,4})" + _ENDS,
        ),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "wiz",
        _after(
            rf"(?:{_VISA}\s+(?:o\s+)?{_NR}|{_NR}\s+wizy{_ON}|{_VISA}(?=\s?:)){_SEP}",
            rf"(?P<value>[A-Z]{{0,4}} ?\d{{6,9}})(?! ?\d){_ENDS}" + _NOT_COUNTED,
        ),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "visa visum",
        _after(
            rf"(?:visa\s+(?:no\b\.?|number|n[°º])|visum(?:{_NUMMER}|\s+{_NUMMER})){_SEP}",
            rf"(?P<value>[A-Z]{{0,4}} ?\d{{6,9}})(?! ?\d){_ENDS}",
        ),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "zezwoleni",
        _after(rf"{_PERMIT},?\s+(?:o\s+)?{_NR}{_SEP}|{_NR}\s+zezwolenia{_ON}{_SEP}", _NUMBER),
        _is_somebodys,
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "permit residence BRP aufenthalt jour soggiorno pobytu verblijf",
        r"(?<!\w)(?:(?-i:BRP)|(?i:" + _FOREIGN_PERMIT.replace("|BRP", "") + "))"
        rf"(?i:(?:\s+(?:{_NO}|n[°º.]{{1,2}}|[čc]\.))?{_SEP}|{_NUMMER}{_SEP})"
        rf"(?P<value>[A-Z]{{0,3}} ?\d{{6,10}}[A-Z0-9]{{0,2}}){_ENDS}",
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "książ ksiaz ksiąz ksiaż wędkarsk wedkarsk patent broń bron polaka",
        _after(
            rf"{_BOOKLET}(?:,?\s+(?:seri[aięy]|i|o|{_NR})){{0,4}}{_SEP}",
            r"(?P<value>[A-Z]{1,3}[ /-]?(?:nr\s)?\d{4,8}|\d{5,8}|(?=[A-Z/-]{0,8}\d)[A-Z0-9]{1,6}"
            rf"(?:[/-][A-Z0-9]{{1,6}}){{1,4}}){_ENDS}",
        ),
        _is_somebodys,
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "kwalifikac",
        _after(
            r"[śs]wiadectw(?:o|a|em|ie)\s+kwalifikac\w{1,5}(?:\s+SEP)?\s?:?\s{1,3}",
            rf"(?P<value>[DE]\d?/(?:\d{{1,6}}/){{1,4}}\d{{1,6}}){_ENDS}",
        ),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "identit",
        _after(
            rf"carte\s+(?:nationale\s+)?d['\u2019]\s?identit[ée]{_N}",
            r"(?P<value>(?=[A-Z0-9]{0,7}\d)(?=\d{0,8}[A-Z])[A-Z0-9]{9})(?!\w)",
        ),
        _digits(2),
    ),
    # In a form the values stand in a column of their own: "Passport:        A04829173".
    _rule(
        "DOCUMENT_NUMBER",
        "passport",
        _after(
            rf"passport(?:\s+{_NO})?\s?:\s{{1,20}}", rf"(?P<value>[A-Z]{{0,2}}\d{{7,9}}){_ENDS}"
        ),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "paszport",
        _after(
            rf"paszport\w{{0,3}}\s+seri[aięy](?:\s+(?:i\s+)?{_NR})?\s?:?\s{{0,3}}",
            rf"(?P<value>[A-ZА-ЯІЇЄ]{{2}} ?\d{{6}}){_ENDS}",  # noqa: RUF001
        ),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "green",
        _after(
            rf"green\s+card(?:\s+{_NO})?\s?:?\s{{1,20}}",
            rf"(?P<value>[A-Z]{{3}}[ -]?\d[\d-]{{7,13}}\d|\d{{3}}-\d{{3}}-\d{{3}}){_ENDS}",
        ),
    ),
    _rule(
        "DRIVING_LICENCE",
        "jazdy",
        _after(
            rf"praw(?:o|a|em)\s+jazdy(?:\s+(?:seri[aięy]|{_NR})){{0,2}}\s?:?\s{{1,3}}",
            rf"(?P<value>[A-ZА-ЯІЇЄ]{{3}} ?\d{{6}}){_ENDS}",  # noqa: RUF001
        ),
    ),
    _rule(
        "DRIVING_LICENCE",
        "conducir",
        _after(
            rf"(?:permiso|carn[ée]|licencia)\s+de\s+conducir{_N}",
            r"(?P<value>\d{8}-[A-Z0-9]{1,2})(?!\w)",
        ),
    ),
    # --- papers of a car ---
    # The series says enough: "DR/BAT 7654321", "KP/AAB nr 0123456".
    _rule(
        "DOCUMENT_NUMBER",
        "dr/ kp/ pc/",
        r"(?<![\w/])(?P<value>(?:DR|KP|PC)/[A-Z]{3}(?:\s?(?:nr\s?)?)\d{7})(?!\w)",
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "pojazdu rejestracyjn czasow",
        _after(
            rf"{_CAR_PAPER}(?:,?\s+(?:seri[aięy]|i|o|{_NR})){{0,4}}{_SEP}",
            rf"(?P<value>[A-Z]{{2,3}}(?:/[A-Z]{{3}})?[ ]?(?:nr\s)?\d{{6,8}}){_ENDS}",
        ),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "zulassungsbescheinigung fahrzeugbrief fahrzeugschein V5C",
        r"(?<!\w)(?:V5C|(?i:zulassungsbescheinigung(?:\s+teil\s+(?:ii?|[12]))?|fahrzeug(?:brief|schein)))"
        rf"(?i:(?:\s+(?:{_NO}|ref(?:erence)?\b\.?|doc(?:ument)?\b\.?)){{0,3}}|{_NUMMER}){_SEP}"
        rf"(?P<value>[A-Z]{{2}} ?\d{{6}}|\d{{11}}){_ENDS}",
    ),
    # --- companies ---
    _rule(
        "COMPANY_ID",
        "rcs r.c.s",
        rf"(?<!\w)(?:RCS|R\.C\.S\.)(?i:{_COURT_TOWN})\s?:?\s{{0,2}}"
        rf"(?P<value>(?:[AB] ?)?\d{{3}} ?\d{{3}} ?\d{{3}}|B ?\d{{4,6}}){_ENDS}",
    ),
    _rule(
        "COMPANY_ID",
        "REA R.E.A",
        r"(?<!\w)(?:REA"
        r"|R\.E\.A\.)(?:\s+n[.°r]{1,2})?\s?:?\s{0,2}(?P<value>[A-Z]{2} ?[-\u2013]? ?\d{5,7})"
        + _ENDS,
    ),
    _rule(
        "COMPANY_ID",
        "companies registered company",
        _after(
            r"(?:companies\s+house|registered\s+in\s+(?:scotland|northern\s+ireland)"
            rf"|company)(?:\s+{_NO})?{_SEP}",
            rf"(?P<value>(?-i:SC|NI|OC|SO)\d{{6}}){_ENDS}",
        ),
    ),
    _rule(
        "COMPANY_ID",
        "fn firmenbuch",
        r"(?<!\w)(?:FN|(?i:firmenbuch(?:nummer|nr\.?|-nr\.?)?))\s?:?\s{0,2}(?:FN\s)?"
        r"(?P<value>\d{5,6} ?[a-z])(?!\w)",
    ),
    _rule(
        "COMPANY_ID",
        "registrikood monės mones cégjegyz cegjegyz vložka vlozka",
        _after(
            rf"(?:registrikood|[įi]mon[ėe]s\s+kodas|c[ée]gjegyz[ée]ksz[áa]m|vlo[žz]ka){_N}",
            rf"(?P<value>\d{{2}}-\d{{2}}-\d{{6}}|\d{{3,9}}(?:/[A-Z]{{1,2}})?){_ENDS}",
        ),
    ),
    # The trade register of Romania, whose shape is like no other: "J40/1234/2020".
    _rule(
        "COMPANY_ID",
        "registrul reg. cui cif srl s.r.l",
        r"(?i:registrul|reg\.|cui|cif|srl|s\.r\.l)[^\n]{0,60}?(?<![\w/])"
        r"(?P<value>J\d{1,2}/\d{1,6}/(?:19|20)\d\d)(?![\w/])",
    ),
    _rule(
        "TAX_ID",
        "CUI",
        rf"(?<!\w)CUI{_N}(?P<value>(?:RO ?)?\d{{6,10}}){_ENDS}",
    ),
)


def papers_abroad(text: str, enabled: set[str]) -> Iterator[Found]:
    """Yield every number of an enabled type that a label of this module names."""
    return read(text, enabled, RULES, near_its_words=True)
