"""More numbers only their label tells: health, professions, cards, meters and other countries.

:mod:`polanon.guards._labelled_numbers` reads contracts, customers, documents and cases. Here are
the numbers a person has beside them: a prescription, a disability certificate, a licence to
build, a library card, an electricity meter, and what other countries number people and companies
by. The rules are of the same kind, a label and the shape of a value right after it.

A pattern is compiled when a text first holds a word of its label: most programs meet few of them,
and compiling them all took a tenth of the time ``import polanon`` takes.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator

from polanon.guards._first_look import distinct_words, lowered, near
from polanon.guards._labelled_numbers import (
    _CONTRACT_KIND,
    _NO,
    _NOT_COUNTED,
    _NR,
    _ONE,
    _OURS,
    _SEP,
    _VALUE,
    _YEARS,
    Found,
    _compiled,
    _is_somebodys,
)

_NUMBER = _VALUE + _NOT_COUNTED
_COLON = r"\s?:\s{0,3}"
#: A few words between a number's name and its colon: "Nr licznika energii w lokalu: ".
_ON = rf"(?:(?:\s[^\W\d_]{{1,20}}){{1,3}}(?=\s?:)|{_OURS})?"


def _digits(least: int) -> Callable[[str], bool]:
    def check(value: str) -> bool:
        return sum(map(str.isdigit, value)) >= least and _YEARS.fullmatch(value) is None

    return check


def _numbered(names: str, *, colon: bool = False) -> str:
    """The labels a number of any of `names` stands after: "X nr", "nr X", and "X:" if asked."""
    labels = rf"(?:{names})\s{{1,3}}(?:o\s+)?{_NR}{_SEP}|{_NR}\s{{1,3}}(?:{names}){_ON}{_SEP}"
    return labels + (rf"|(?:{names}){_COLON}" if colon else "")


def _after(label: str, value: str) -> str:
    return rf"(?<![^\W_])(?i:{label}){value}"


#: Words between a paper and the "nr" of its number: "Skierowanie do poradni kardiologicznej, nr".
_WORDS = r"(?:\s[^\W\d_]{1,20}){0,6}"
#: A number with six digits at least needs no "nr" after a name that says enough.
_LONG = (
    r"(?P<value>\d{4}(?:[ ]\d{4}){1,4}(?:[ ]\d{1,4})?(?![ ]?\d)"
    r"|(?:[A-Z]{1,4}[ /-]?)?\d{6,18}(?!\w|[.,/-]\d))" + _NOT_COUNTED
)

# ---------- health and benefits ----------

_DISABILITY = r"orzeczeni(?:e|a|u|em)\s+o\s+(?:stopniu\s+)?niepe[łl]nosprawno[śs]ci"
_BENEFIT = r"(?:[śs]wiadcze(?:nia|ń)|emerytury|renty|zasi[łl]ku)"

# ---------- schools and professions ----------

_DIPLOMA = (
    r"dyplom(?:u|em|ie)?(?:\s+(?:uko[ńn]czenia|studi[óo]w|magistra|in[żz]yniera|licencjata|lekarza"
    r"|mistrz\w{0,6}|zawodow\w{1,3}|uczelni)){0,3}"
    r"|[śs]wiadectw(?:o|a|em|ie)\s+(?:(?:dojrza[łl]o[śs]ci|maturaln\w{1,3}|uko[ńn]czenia|szko[łl]y"
    r"|szkoln\w{1,3}|pracy|kwalifikac\w{1,5}|zawodow\w{1,3}|liceum|kursu|czeladnicz\w{1,3})\s?){1,3}"
    r"(?<!\s)"
)
_PROFESSION = (
    r"(?:adwokat|radc|doradc|rzeczoznawc|aplikan|komornik|bieg[łl]|notariusz|t[łl]umacz|architekt"
    r"|in[żz]ynier|psycholog|diagnost|farmaceut|piel[ęe]gniar|po[łl]o[żz]n|fizjoterapeut)\w{0,6}"
)
_QUALIFIED = (
    r"uprawnie(?:nia|ń|niami|niach)(?:\s+(?:budowlan|zawodow|geodezyjn|elektryczn|energetyczn"
    r"|projektow|wykonawcz|pedagogiczn|nurkow)\w{1,4}){0,2}"
    r"|licencj(?:a|i|ę|e|ą)\s+(?:zawodow\w{1,3}|detektywa|po[śs]rednika|zarz[ąa]dcy|pilota"
    r"|przewodnika|taks[óo]wkarza|taxi|maszynisty|pracownika\s+ochrony|kierowcy)"
    r"(?:\s+(?:w\s+obrocie\s+)?nieruchomo[śs]c\w{1,3})?"
)
#: "wpisany na listę radców prawnych pod nr KI-1234", "Nr wpisu na listę adwokatów: KIE/Adw/441".
_LISTED = (
    rf"(?:{_NR}\s+wpisu\s+(?:na|do)\s+)?(?:list(?:ę|e|y|ą|a)|rejestr(?:u|ze)?|ewidencj[iaęe])\s+"
    rf"{_PROFESSION}(?:\s+(?:prawn|podatkow|przysi[ęe]g|maj[ąa]tkow|s[ąa]dow|laboratoryjn)\w{{1,4}})?"
    rf"(?:,?\s+(?:pod\s+)?{_NR}{_SEP}|{_COLON})"
)

# ---------- cards, badges, meters, phones ----------

_CARD = (
    r"kar(?:t(?:a|y|ę|e|ą)|cie)\s+(?:biblioteczn\w{1,3}|czytelni\w{1,4}|lojalno[śs]ciow\w{1,3}|miejsk\w{1,3}"
    r"|sta[łl]ego\s+klienta|sta[łl]ej\s+klientki|klienta|pacjenta|pacjentki|rabatow\w{1,3}"
    r"|cz[łl]onkowsk\w{1,3}|pracownicz\w{1,3}|identyfikacyjn\w{1,3}|dost[ęe]pu|sportow\w{1,3})"
    r"|(?:library|loyalty|membership|staff|travel)\s+card|kundenkarte|bibliotheksausweis"
)
_LARGE_FAMILY = r"(?:kart(?:a|y|ę|e|ą)\s+du[żz]ej\s+rodziny|KDR)"
_BADGE = (
    r"odznak[iaęe]|identyfikator(?:a|em)?\s+(?:s[łl]u[żz]bow\w{1,3}|pracownik\w{0,2}"
    r"|pracownicz\w{1,3})|czytelnik(?:a|iem)?"
)
_METER = (
    r"(?:(?:fabryczny|seryjny)\s+)?(?:gazomierz|wodomierz|licznik)(?:a|em|u|owi)?(?:\s+(?:energii"
    r"(?:\s+elektrycznej)?|elektryczn\w{1,4}|pr[ąa]du|gazu|gazow\w{1,4}|wody|ciep[łl]a)){0,2}"
)
_FOREIGN_CUSTOMER = (
    r"(?:codice\s+cliente|num[ée]ro\s+(?:de\s+)?client|n[°º]\s?client|klantnummer|kundnummer"
    r"|kundenummer|n[úu]mero\s+de\s+cliente|z[áa]kaznick[ée]\s+[čc][íi]slo|meter\s+"
    rf"(?:no\b\.?|number)|z[äa]hlernummer|badge\s+{_NO}|library\s+card(?:\s+{_NO})?){_SEP}"
)

# ---------- customers and cases in a sentence ----------

#: "Klient (nr 88120034)", "Pacjentka Ewa Lis (ID: 88120034)", "Klient ma numer 88120034". A phone
#: may stand there as well, and is left to its own rule. "client (id 7)" is a program's.
_SOMEBODY = r"(?:\s(?-i:[A-ZŁŚŻŹĆÓĄĘŃ])[^\W\d_]{1,20}(?:-[^\W\d_]{1,20})?){0,3}"
_CUSTOMERS_ASIDE = (
    rf"{_ONE}{_SOMEBODY},?\s?[(\[]\s?(?:{_NR}|id\b){_SEP}",
    rf"(?:customer|member|patient|subscriber|student|employee){_SOMEBODY}\s?[(\[]\s?{_NO}{_SEP}",
    rf"client{_SOMEBODY}\s?[(\[]\s?(?:no\b\.?|number){_SEP}",
    rf"{_ONE}(?:,|\s+(?:ma|mia[łl]a?|posiada|otrzyma[łl]a?|dosta[łl]a?))\s+{_NR}{_SEP}",
)
_NO_PHONE = r"(?!(?:(?:\+|00)?48[ ]?)?[4-9]\d\d[ -]?\d{3}[ -]?\d{3}(?![ -]?\d))"
#: "kod klienta: 88120034". What else has a code, a claim or an error, has it of its kind.
_CODES = (
    r"(?:kod|symbol)(?:u|em)?\s+(?:klient(?:a|ki)|abonent(?:a|ki)|pacjent(?:a|ki)|pracownika"
    rf"|ubezpieczone(?:go|j)|cz[łl]onka)\b{_SEP}",
    rf"(?:customer|patient|member|subscriber)\s+code\b{_SEP}",
    rf"(?:customer|client|patient|member)\s+ref(?:erence)?\b\.?(?:\s+{_NO})?{_SEP}",
)
#: The number of a prosecutor's case: since 2016 with the unit's code, "4417-2.Ds.318.2025", and
#: before it with a department, "2 Ds 145/24". "Ds." with a number and its year is one as well.
_PROSECUTOR = (
    r"(?<![\w.-])(?P<value>\d{4}-\d{1,2}\.Ds\.\d{1,6}\.\d{4}"
    r"|(?:(?:\d{1,2}|[IVX]{1,5})\s)?Ds\.?\s?\d{1,6}[/.](?:20)?\d{2}"
    # The register of investigations at a police station. Without a slash RSD is Serbia's dinar.
    r"|RSD[ -]\d{1,6}/(?:20)?[0-3]\d)(?![\w/]|[.,]\d)"
)

# ---------- one country's shape each ----------

_SIN = r"(?:SIN|(?i:social\s+insurance\s+number))\s?:?\s{0,2}"

#: One rule: the entity type, the pieces of words one of which a text must hold, the pattern, a
#: check of what it found, and, for a rule whose words are common, a shape the text in lowercase
#: must hold as well. A piece in capitals is looked for as it is, the others in any letter case.
Rule = tuple[str, tuple[str, ...], str, Callable[[str], bool] | None, str | None]


def _rule(
    kind: str,
    needed: str,
    pattern: str,
    check: Callable[[str], bool] | None = None,
    shape: str | None = None,
) -> Rule:
    return kind, tuple(needed.split()), pattern, check, shape


RULES: tuple[Rule, ...] = (
    # --- customers and cases in a sentence ---
    _rule(
        "CUSTOMER_NUMBER",
        "klien abonen pacjen customer client member patient subscriber student employee",
        _after("|".join(_CUSTOMERS_ASIDE), _NO_PHONE + _NUMBER),
        _is_somebodys,
        r"[(\[]\s?(?:n|id|#)|,\s+n(?:r|umer)|[ałl]\s+n(?:r|umer)",
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "kod symbol code ref",
        _after("|".join(_CODES), _NUMBER),
        _is_somebodys,
    ),
    _rule("CASE_NUMBER", "ds rsd", _PROSECUTOR, shape=r"ds\.?\s?\d|rsd[ -]\d"),
    # --- health and benefits ---
    _rule(
        "DOCUMENT_NUMBER",
        "recept skierowa",
        # Forty-four digits or twenty-two, as the national system numbers them.
        _after(
            _numbered(r"e?-?(?:recept(?:a|y|ę|e|ą)|skierowani(?:e|a|u|em))", colon=True)
            + rf"|(?:kod|klucz)\s+(?:dost[ęe]pu\s+)?(?:do\s+)?e?-?recepty{_SEP}",
            r"(?P<value>\d(?:[ ]?\d){11,43})(?!\w)",
        ),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "skierowani",
        _after(rf"skierowani(?:e|a|u|em){_WORDS},?\s+{_NR}{_SEP}", _NUMBER),
        _is_somebodys,
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "ekuz europejsk health ehic",
        _after(
            _numbered(
                r"(?:karty\s+)?EKUZ|europejsk\w{1,4}\s+kart\w\s+ubezpieczenia\s+zdrowotnego",
                colon=True,
            )
            + rf"|(?:european\s+health\s+insurance\s+card|EHIC)(?:\s+{_NO})?{_SEP}",
            r"(?P<value>\d(?:[ ]?\d){9,19})(?!\w)",
        ),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "orzeczen",
        _after(_numbered(_DISABILITY, colon=True), _NUMBER),
        _is_somebodys,
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "emerytury renty zasił zasil świadcze swiadcze",
        _after(rf"{_NR}\s+{_BENEFIT}{_ON}{_SEP}", _NUMBER),
        _is_somebodys,
        r"n(?:r|umer\w{0,3})\.?\s+(?:[śs]wiadcze|emerytury|renty|zasi[łl])",
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "nkp składek skladek",
        _after(
            rf"(?:{_NR}\s+)?NKP{_SEP}|{_NR}\s+(?:konta\s+)?p[łl]atnika\s+sk[łl]adek{_SEP}",
            r"(?P<value>\d{10})(?!\w)",
        ),
    ),
    # --- schools and professions ---
    _rule(
        "DOCUMENT_NUMBER",
        "dyplom świadectw swiadectw",
        _after(_numbered(_DIPLOMA) + rf"|dyplom(?:u|em)?{_WORDS}\s+{_NR}{_SEP}", _NUMBER),
        _is_somebodys,
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "uprawnie licencj",
        _after(_numbered(_QUALIFIED), _NUMBER),
        _is_somebodys,
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "list rejestr ewidencj",
        _after(
            _LISTED,
            r"(?P<value>[A-Z0-9]{1,5}(?:[/.-][A-Za-z0-9]{1,6}){0,4})(?![\w/])" + _NOT_COUNTED,
        ),
        _digits(3),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "wpis izb upr",
        _after(
            rf"wpis(?:u|em)?\s+na\s+list[ęe](?:\s+{_NR})?{_SEP}"
            rf"|izb[yaęi]{_WORDS},?\s+(?:pod\s+)?{_NR}{_SEP}"
            rf"|upr\.(?:\s?(?:bud|zaw|geod)\.)?(?:\s+{_NR})?{_SEP}",
            r"(?P<value>[A-Z]{2,3}(?:[/-][A-Z0-9]{1,6}){1,4}|\d{1,5}/[A-Za-z0-9]{1,5}/[A-Za-z0-9]{1,5})"
            r"(?![\w/])",
        ),
        _digits(3),
    ),
    # --- cards, badges, meters, phones ---
    _rule(
        "DOCUMENT_NUMBER",
        "dużej duzej kdr",
        _after(
            _numbered(_LARGE_FAMILY, colon=True) + rf"|(?:{_LARGE_FAMILY})\s",
            r"(?P<value>\d(?:[ ]?\d){9,18})(?!\w)",
        ),
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "kart karc card ausweis",
        _after(_numbered(_CARD, colon=True), _NUMBER),
        _is_somebodys,
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "kart karc card ausweis licznik mierz",
        _after(
            rf"(?:{_CARD}|{_METER}|licznik\w{{0,2}}(?:\s[^\W\d_]{{1,20}}){{0,3}}\s+numer)"
            r"(?:\s+to)?\s?:?\s{1,2}",
            _LONG,
        ),
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "odznak identyfikator czytelnik pracownik",
        _after(_numbered(_BADGE) + rf"|pracownik(?:a|iem|owi)?\s+{_NR}{_SEP}", _NUMBER),
        _is_somebodys,
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "ppe",
        _after(r"PPE\s?:?\s{0,2}", r"(?P<value>\d{18})(?!\d)"),
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "licznik mierz",
        _after(_numbered(_METER), _NUMBER),
        _is_somebodys,
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "client klant kundn kunden kundé zákaz zakaz meter zähler zahler badge library",
        _after(_FOREIGN_CUSTOMER, _NUMBER),
        _is_somebodys,
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "imei",
        _after(
            r"IMEI(?:\s?[12](?=\s?:))?(?:\s+(?!nr|to)[^\W\d_]{2,15}){0,2}"
            rf"(?:\s+(?:{_NR}|{_NO}))?{_SEP}",
            r"(?P<value>\d{2}[ -]?\d{6}[ -]?\d{6}(?:[ -]?\d{1,2})?)(?![\w-])",
        ),
    ),
    # --- contracts said without "nr" ---
    _rule(
        "CONTRACT_NUMBER",
        "umow umów umó",
        _after(
            rf"um[oó]w(?:a|y|ę|e|ą|ie|o)?{_CONTRACT_KIND}{{0,5}}"
            rf"(?:{_COLON}|\s+oznaczon\w{{1,3}}\s+{_NR}{_SEP})",
            _NUMBER,
        ),
        _is_somebodys,
        r"um[oó]w[^\d:]{0,200}(?::|oznaczon)",
    ),
    _rule(
        "CONTRACT_NUMBER",
        "aneks polis referency ref. um. tj.",
        _after(
            rf"(?:aneks(?:u|em|ie|y)?|polis(?:a|y|ę|e|ą|ie)?){_CONTRACT_KIND}{{0,5}}{_COLON}"
            rf"|{_NR}\s+ref(?:erencyjny|\.)\s*(?:um\.|umowy|polisy){_SEP}|{_NR}\s*um\.{_SEP}"
            rf"|{_NR}\s+(?:umowy|polisy),?\s+tj\.\s",
            _NUMBER,
        ),
        _is_somebodys,
    ),
    _rule(
        "CONTRACT_NUMBER",
        "umow umów",
        _after(
            rf"um[oó]w(?:a|y|ę|e|ą|ie){_CONTRACT_KIND}{{0,5}}\s+\(?",
            r"(?!(?:EN|PN|ISO|DIN|IEC|UE|WE|EU|NR|RFC)[/-])"
            r"(?P<value>(?:[A-Z0-9]{1,8}[/-]){1,4}(?:19|20)\d\d(?:/[A-Z0-9]{1,6})?"
            # "aneks do umowy 4417/26", "Umowa ramowa UM-2026-0417"
            r"|\d{3,6}/\d\d|[A-Z]{1,6}[/-](?:[A-Z0-9]{1,8}[/-]){0,3}\d{2,8})(?![\w/-]|[.,]\d)"
            + _NOT_COUNTED,
        ),
        _is_somebodys,
        r"[/-]\d\d",
    ),
    # "polisę OC OCK 8840221973", "Polisa turystyczna serii TRV-660192/25".
    _rule(
        "CONTRACT_NUMBER",
        "polis",
        _after(
            rf"polis(?:a|y|ę|e|ą|ie){_CONTRACT_KIND}{{0,3}}(?:\s+seri[aięy])?\s+",
            r"(?P<value>[A-Z]{2,4}[ -]?\d{6,10}(?:/\d{2,4})?)(?![\w/])",
        ),
    ),
    # --- Polish registers ---
    _rule(
        "REGON",
        "regon",
        _after(
            rf"regon(?:\s+(?!to\b|nr\b|numer)[^\W\d_]{{2,20}}){{0,2}}(?:\s+{_NR})?{_SEP}",
            r"(?P<value>\d{14}|\d(?:[ -]?\d){8}(?:-\d{5})?)(?!\d)" + _NOT_COUNTED,
        ),
    ),
    _rule(
        "KRS",
        "rejestr",
        _after(
            rf"(?:{_NR}\s+(?:wpisu\s+(?:w|do)\s+rejestr\w{{1,2}}|rejestrow\w{{1,3}}|w\s+rejestrze))"
            rf"{_SEP}",
            r"(?P<value>000\d{7})(?!\d)",
        ),
    ),
    _rule(
        "COMPANY_ID",
        "rhb",
        rf"\bRHB(?:\s+{_NR})?\s?:?\s{{0,2}}(?P<value>\d{{3,7}})(?![\w/])" + _NOT_COUNTED,
        _digits(3),
    ),
    _rule(
        "COMPANY_ID",
        "rpwdl",
        _after(
            rf"RPWDL(?:\s+{_NR})?{_SEP}|{_NR}\s+(?:ksi[ęe]gi\s+)?RPWDL{_SEP}",
            r"(?P<value>\d{6,12})(?!\w)",
        ),
    ),
    _rule(
        "LAND_REGISTER",
        "kw wieczyst",
        # The electronic number with its slashes lost: "KW KI1L 00012345 6".
        _after(
            rf"(?:KW|ksi[ęe]g\w{{1,3}}\s+wieczyst\w{{1,3}})(?:\s+(?:KW|o|{_NR})){{0,3}}{_SEP}",
            r"(?P<value>[A-Za-z]{2}\d[A-Za-z][ .-]?\d{8}[ .-]?\d)(?!\w)",
        ),
    ),
    # A driving licence in other words, or with its slashes lost.
    _rule(
        "DRIVING_LICENCE",
        "jazdy prawk kierowania",
        r"(?i:\b(?:praw(?:[oa]|em)\s+jazdy|prawk\w{1,3}|uprawnie(?:nia|ń)\s+do\s+kierowania)\b)"
        r"[^\n;]{0,60}?(?<![\d/-])(?P<value>\d{5}(?P<sign>[ /-])\d{2}(?P=sign)\d{4})(?![\w/-])",
    ),
    # Under its key, where nine digits together would be a phone.
    _rule("TAX_ID", "ssn", r"(?i:ssn[\"']\s?:\s?[\"'])(?P<value>\d{3}-?\d{2}-?\d{4})(?![\w-])"),
    _rule(
        "TAX_ID",
        "nhs",
        _after(rf"NHS(?:\s+{_NO})?{_SEP}", r"(?P<value>\d{3}[ -]?\d{3}[ -]?\d{4})(?![\w-])"),
    ),
    _rule(
        "TAX_ID",
        "ein tax employer",
        _after(
            r"(?:EIN|(?:federal\s+)?tax\s+id(?:entification)?|employer\s+identification)"
            rf"(?:\s+{_NO})?{_SEP}",
            r"(?P<value>\d{2}-\d{7})(?![\w-])",
        ),
    ),
    _rule(
        "TAX_ID",
        "steuer",
        _after(
            r"steuer(?:nummer|-?nr\.?)(?:\s+lautet)?\s?:?\s{0,2}",
            r"(?P<value>\d{2,3} ?[ /] ?\d{3,4} ?[ /] ?\d{4,5})(?![\w/])",
        ),
    ),
    _rule(
        "TAX_ID",
        "nummer svnr sv-n",
        _after(
            rf"(?:sozialversicherungsnummer|SVNR|SV-(?:nr\.?|nummer)){_SEP}",
            r"(?P<value>\d{4} ?\d{6})(?!\w)",
        ),
    ),
    _rule(
        "TAX_ID",
        "DNI NIE NIF CIF identidad D.N.I N.I.F C.I.F",
        # In capitals: "nie" is the Polish "not". A letter ends the number, or starts it.
        r"\b(?:DNI|NIE|NIF|CIF|D\.N\.I\.|N\.I\.F\.|C\.I\.F\.|(?i:documento\s+nacional\s+de\s+identidad))"
        r"(?:\s+(?:n[°º.o]{1,2}|(?i:n[úu]mero)))?\s?[:/]?\s{0,2}"
        r"(?P<value>\d{2}\.?\d{3}\.?\d{3}[ -]?[A-Z]|[XYZ][ -]?\d{7}[ -]?[A-Z]"
        r"|[A-HJ-NP-SUVW][ -]?\d{7}[ -]?[0-9A-J])(?![\w-])",
    ),
    _rule(
        "TAX_ID",
        "fiscale c.f cf",
        _after(
            rf"(?:codice\s+fiscale|c\.f\.|cf){_SEP}",
            r"(?P<value>(?i:[A-Z]{3} ?[A-Z]{3} ?\d{2}[A-Z]\d{2} ?[A-Z]\d{3}[A-Z])|\d{11})(?!\w)",
        ),
    ),
    _rule(
        "TAX_ID",
        "iva",
        _after(
            r"(?:partita\s+iva|p\.?\s?iva)(?:\s+n[.°r]{1,2})?\s?[:.]?\s{0,2}",
            r"(?P<value>(?:IT\s?)?\d{11})(?!\w)",
        ),
    ),
    _rule(
        "TAX_ID",
        "nir sociale sécu secu",
        _after(
            r"(?:NIR|(?:num[ée]ro\s+(?:de\s+)?|n[°ºo]\.?\s?(?:de\s+)?)?s[ée]cu(?:rit[ée]\s+sociale)?)"
            r"(?:\s+est(?:\s+le)?)?\s?:?\s{0,2}",
            r"(?P<value>[12] ?\d{2} ?\d{2} ?(?:\d{2}|2[AB]) ?\d{3} ?\d{3}(?:[ /]{0,3}\d{2})?)"
            r"(?![ ]?\d)",
        ),
    ),
    _rule(
        "COMPANY_ID",
        "siren siret",
        _after(
            rf"SIRE[NT](?:\s+(?:du\s+si[èe]ge|n[°ºo]\.?))?{_SEP}",
            r"(?P<value>\d{3}[ .]?\d{3}[ .]?\d{3}(?:[ .]?\d{5}|[ .]\d{3}[ .]?\d{2})?)(?![ .]?\d)",
        ),
    ),
    _rule(
        "TAX_ID",
        "bsn burgerservice",
        _after(
            rf"(?:BSN|burgerservicenummer)(?:-?nummer)?{_SEP}",
            r"(?P<value>\d{4}[ .]?\d{2}[ .]?\d{3}|\d{3}[ .]\d{3}[ .]\d{3}|\d{9})(?![\w.]?\d)",
        ),
    ),
    _rule(
        "TAX_ID",
        "personn samordningsn dselsn cpr",
        _after(
            r"(?:(?:person|samordnings|f[øo]dsels|cpr[ -]?)n(?:umme)?r\.?|CPR)"
            rf"(?:\s+(?:er|är))?{_SEP}",
            r"(?P<value>(?:19|20)?\d{6}[ +-]?\d{4,5})(?!\w)",
        ),
    ),
    _rule(
        "TAX_ID",
        "rodné rodne rodného rodneho r.č r.c",
        _after(
            r"(?:rodn[ée](?:ho)?\s+[čc][íi]sl[oa]|r\.[čc]\.)\s?:?\s{0,2}",
            r"(?P<value>\d{6} ?/ ?\d{3,4}|\d{9,10})(?!\w)",
        ),
    ),
    # Every Swiss number starts with the country's 756, so its shape needs no label.
    _rule("TAX_ID", "756.", r"(?<![\w.])(?P<value>756\.\d{4}\.\d{4}\.\d{2})(?!\w|\.\d)"),
    _rule(
        "TAX_ID",
        "ahv avs",
        _after(
            r"(?:AHV|AVS)(?:-?(?:nummer|nr\.?)|\s+(?:nr|n[°ºo])\.?)?\s?:?\s{0,2}",
            r"(?P<value>756[ .]?\d{4}[ .]?\d{4}[ .]?\d{2})(?!\w)",
        ),
    ),
    _rule(
        "TAX_ID",
        "sin insurance",
        rf"\b{_SIN}(?P<value>\d{{3}}[ -]\d{{3}}[ -]\d{{3}}|\d{{9}})(?![\w-])",
    ),
    _rule(
        "TAX_ID",
        "pps",
        _after(rf"PPS(?:N|\s+{_NO})?{_SEP}", r"(?P<value>\d{7}[A-Z]{1,2})(?!\w)"),
    ),
    _rule(
        "TAX_ID",
        "rijksregister national insz niss",
        _after(
            r"(?:rijksregister(?:nummer|nr\.?)|(?:num[ée]ro\s+(?:de\s+)?)?registre\s+national"
            r"|num[ée]ro\s+national|INSZ|NISS)\s?:?\s{0,2}",
            r"(?P<value>\d{2}[.]?\d{2}[.]?\d{2}[ -]?\d{3}[ .]?\d{2})(?!\w)",
        ),
    ),
    _rule(
        "COMPANY_ID",
        "eori",
        _after(
            rf"EORI(?:\s+(?:{_NR}|{_NO})|-?nummer)?{_SEP}",
            r"(?P<value>[A-Z]{2} ?(?=[A-Z0-9]{0,8}\d)[A-Z0-9]{6,15})(?!\w)",
        ),
        _digits(5),
    ),
    _rule(
        "COMPANY_ID",
        "lei legal",
        rf"(?<!\w)(?:LEI|(?i:legal\s+entity\s+identifier))(?i:(?:\s+(?:{_NR}|{_NO}|code|kod))?){_SEP}"
        r"(?P<value>(?=[A-Z]{0,17}\d)[A-Z0-9]{18}\d{2})(?!\w)",
    ),
    _rule(
        "COMPANY_ID",
        "lei",
        r"\bLEI\b[^\n]{1,80}?(?<!\w)(?P<value>(?=[A-Z]{0,17}\d)(?=\d{0,17}[A-Z])[A-Z0-9]{18}\d{2})(?!\w)",
    ),
)

#: Shapes that say enough beside a word standing anywhere in the text: "a renta po mężu
#: RR/15/027719384". Here the word is a condition, not a first look for what the pattern holds.
BESIDE_A_WORD: tuple[Rule, ...] = (
    # As the insurer writes it, whatever stands before: "a renta po mężu RR/15/027719384".
    _rule(
        "CUSTOMER_NUMBER",
        "zus emerytur rent zasił zasil świadcze swiadcze",
        r"(?<![\w/])(?P<value>[A-Z]{1,4}[/-]\d{1,2}/\d{6,10}(?:/\d{1,2})?)(?![\w/])",
        shape=r"/\d{6}",
    ),
    # A chamber's own shape, "WAW/Adw/441", and its letters after "wpis na listę" or "izby".
    _rule(
        "DOCUMENT_NUMBER",
        "adw rad.",
        r"(?<![\w/])(?P<value>[A-Z]{2,4}/(?:Adw|ADW|Rad|RAD|Apl|APL)/\d{1,6})(?![\w/])",
    ),
    # The second telephone of a sentence, in the groups an IMEI is printed in.
    _rule("DOCUMENT_NUMBER", "imei", r"(?<![\w-])(?P<value>\d{2}-\d{6}-\d{6}-\d)(?![\w-])"),
    # Its shape is like no other, so beside the word a wrong check digit does not matter.
    _rule(
        "LAND_REGISTER",
        "kw wieczyst hipote",
        r"(?<![\w/])(?P<value>[A-Z]{2}\d[A-Z]/\d{8}/\d)(?![\w/])",
    ),
    # --- people and companies of other countries ---
    _rule(
        "TAX_ID",
        "ssn social",
        r"(?<![\w-])(?P<value>\d{3}(?P<gap>[ -])\d{2}(?P=gap)\d{4})(?![\w-])",
    ),
)

_ALL = RULES + BESIDE_A_WORD


def patterns(
    rules: tuple[Rule, ...] = _ALL,
) -> Iterator[tuple[re.Pattern[str], tuple[str, ...], str | None]]:
    """Yield every pattern, compiled, with the words and the shape a text needs for it."""
    return ((_compiled(pattern), needed, shape) for _, needed, pattern, _, shape in rules)


def personal_numbers(text: str, enabled: set[str]) -> Iterator[Found]:
    """Yield every number of an enabled type that a label of this module names."""
    return read(text, enabled, _ALL)


def read(
    text: str, enabled: set[str], rules: tuple[Rule, ...], *, near_its_words: bool = False
) -> Iterator[Found]:
    """Yield every number of an enabled type that one of the `rules` finds.

    `near_its_words` is for rules that open with the words they need.
    """
    words, lowercase = distinct_words(text), lowered(text)
    for kind, needed, pattern, check, shape in rules:
        if kind not in enabled:
            continue
        for piece in needed:  # a loop, as any() with a generator takes twice as long
            if piece in words or (piece.isupper() and piece in text):
                break
        else:
            continue
        if shape is not None and _compiled(shape).search(lowercase) is None:
            continue
        found = _compiled(pattern)
        for match in (
            near([piece.lower() for piece in needed], found, text)
            if near_its_words
            else found.finditer(text)
        ):
            if check is None or check(match["value"]):
                yield kind, *match.span("value")
