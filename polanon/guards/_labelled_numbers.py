"""Numbers only their label tells: contracts, customers, documents, cases and registers.

None of them has a checksum or a shape of its own, "NL/2025/0417" is a contract, an invoice or a
room, so each rule reads the words right before the number. What those words may be is listed, not
guessed: "umowa dotyczy pokoju nr 1204" names a room. A number needs four digits at least, since
"umowa nr 1" and "załącznik nr 2" are places in a document, and is never a year or a date. One of
digits alone needs five: once masked, a value is masked wherever it stands, and "1204" is also a
price.

Polish, English and German labels stand together, because the value after them is read alike.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from functools import cache

from polanon.guards._first_look import distinct_words, near

#: One finding: entity type, start and end.
Found = tuple[str, int, int]

_NR = r"(?:nr|numer(?:u|em|ze|y|ami|ach)?)\b\.?"
_NO = r"(?:no\b\.?|number|nr\b\.?|num\b\.?|id\b|#)"
#: The German word for a number, glued to what it counts: "Kundennummer", "Kunden-Nr.".
_NUMMER = r"(?:nummer|[ -]?nr\b\.?|[ -]?id\b)"
#: Between a label and its value: "to", "is" or "lautet", and one sign or a bracket.
#: "The case number is 12000 higher" compares two of them.
_IS = r"is(?!\s+\d+\s+(?:higher|lower|more|less|fewer|times|percent)\b)"
_SEP = rf"(?:\s+(?:to|{_IS}|ist|lautet)(?=\s))?\s{{0,3}}(?:[:#(\u2013\u2014-]\s{{0,3}})?"
#: Whose the number is, before a colon: "Nr sprawy w kancelarii: ".
#: Or in brackets, "nr zgłoszenia szkody (nasz: ", "Numer polisy (mój: ".
_OURS = r"\s?\((?:nasz|wasz|m[óo]j|tw[óo]j|pa[ńn]sk|pana|pani)[^\W\d_]{0,2}(?=\s?:)"
_WHOSE = rf"(?:(?:\s[^\W\d_]{{1,20}}){{1,3}}(?=\s{{0,3}}:)|{_OURS})?"

#: Units and counted things after digits: "Licznik nr 1: 48213 kWh", "karta miejska: 12000 osób".
#: Such a number counts "osób", never "osoba": that is the next field, "Osoba kontaktowa:".
_NOT_COUNTED = (
    r"(?!\s?(?i:kwh|mwh|m3|m³|km|kg|szt|sztuk|os[óo]b(?!a(?!\w))|stron|punkt|pkt|razy|dni|wnios|posiadacz"
    r"|people|users|items|points|pages|patients|st[üu]ck|personen|euro|z[łl]|pln|eur\b|usd|gbp|chf|wpis|znak|bajt"
    r"|minut|godzin|miesi|cyfr|linii|lines\b)|\s?%)"
)
#: What a group of digits after a number belongs to instead: "nr klienta 88120 15 maja", "nr umowy
#: 44712 12:30", "nr klienta 88120 100 faktur".
_NOT_A_GROUP = (
    r"(?![ ]?(?:\d|r\b|rok)|:\d|\s?(?i:stycz|lut(?:y|ego)|mar(?:ca|zec)|kwie|maj|czerw"
    r"|lip(?:ca|iec)|sierp|wrze[śs]|pa[źz]dz|listop|grud|jan(?:uar|\b)|feb|mar(?:ch|\b)|m[äa]rz|apr|may\b|jun|jul"
    r"|aug|sep|oct|okt|nov|dec|dez|lat\b|ton\b|litr|faktur|zam[óo]wie|pozycj|rat\b"
    r"|tys|mln|days|years|invoices|orders|(?:gr|cm|mm|gb|mb|ha|m2|m²|v|kv|kw)(?!\w)))"
    + _NOT_COUNTED
)
#: A number of letters, digits and signs. It goes on through its signs, so a part is never taken
#: for the whole, and ends before the dot of a sentence. Digits may stand in groups, "4471 2290",
#: and in uneven ones, "12345 678", "881 200 34", when nothing after them says they count something.
_VALUE = (
    r"(?P<value>\d{5,7}(?:[ ](?!(?:19|20)\d\d\b)\d{3,5}){1,2}"
    + _NOT_A_GROUP
    # Two digits alone are as often a count, so nothing may come after them.
    + r"|\d{5,7}(?:[ ]\d{3})?[ ]\d\d(?=\s*\Z|[ ]?[\n)\]]|[.,;](?:\s|\Z))"
    + r"|(?=(?:\d[ ]?){5})\d{2,4}(?:[ ]\d{2,4}){1,6}"
    + _NOT_A_GROUP
    # One digit opens a number as well, "7 041 883 26", when seven at least stand together.
    + r"|(?=(?:\d[ ]?){7})\d(?:[ ]\d{2,4}){2,5}"
    + _NOT_A_GROUP
    + r"|\d{2,4}(?:[ ]{1,3}\d{3,4}){1,6}(?![ ]?(?:\d|r\b|rok))"
    # A word is no number: in "o numerze kartoteki PC-20817" it is the rest of the label.
    r"|(?=[A-Za-z/._-]{0,60}\d)[A-Za-z0-9]{1,24}(?:[/._-][A-Za-z0-9]{1,24}){0,7})"
    r"(?![\w/]|[._-]\w|,\d|\s?(?:zł|pln|eur|usd|gbp|[€$£%])(?!\w))"
)
_FEWEST_DIGITS = 4
#: And an amount, "contract number 12.50".
_YEAR_OR_DATE = re.compile(
    r"(?:19|20)\d\d|\d+\.\d\d|\d{1,2}[./-]\d{1,2}[./-](?:\d\d){1,2}|(?:19|20)\d\d[./-]\d{1,2}[./-]\d{1,2}"
    r"|\d{1,2}[./-](?:19|20)\d\d(?=r\b)|\d{1,2} \d{1,2} (?:19|20)\d\d"
)


def _is_a_number(value: str) -> bool:
    """Whether a value after a label is a number somebody gave, not a year, a date or a count."""
    fewest = _FEWEST_DIGITS + value.isdigit()
    return sum(map(str.isdigit, value)) >= fewest and _YEAR_OR_DATE.fullmatch(value) is None


#: "2025", "2025/2026" and "03/2026" are when, not which.
_YEARS = re.compile(
    r"(?:(?:19|20)\d\d|0[1-9]|1[0-2])?(?:^|[/-])(?:19|20)\d\d|(?:19|20)\d\d[/-]\d\d"
)


def _is_somebodys(value: str) -> bool:
    """Whether a value is a number somebody was given, not a year, a date or a school year."""
    return _is_a_number(value) and _YEARS.fullmatch(value) is None


#: What a database numbers its rows by: "8c1f0e2a-4b6d-4f0e-9a3c-5b7d9e1f2a3b".
_UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)


def is_a_number_given(value: str) -> bool:
    """Whether the value of a key, ``customer_id``, is a number somebody gave, not a row's own."""
    return _is_a_number(value) and _UUID.fullmatch(value) is None


def _is_a_vin(value: str) -> bool:
    letters = re.sub(r"[ -]", "", value)
    return len(letters) == 17 and any(map(str.isalpha, letters)) and any(map(str.isdigit, letters))


# ---------- contracts and policies ----------

_CONTRACT = r"(?:um[oó]w(?:a|y|ę|e|ą|ie|o)?|aneks(?:u|em|ie|y)?|polis(?:a|y|ę|e|ą|ie)?)"
#: What a contract is about, between its name and its number. Any other word may have a number of
#: its own, "umowa dotyczy pokoju nr 1204", so only these are read over.
_CONTRACT_KIND = (
    r"(?:\s+(?:o|na|i|z|do|oc|ac|nnw|pod|dzie[łl]o|prac[ęe]|[żz]ycie"
    r"|(?:najm|dzier[żz]aw|zleceni|kredyt|po[żz]yczk|leasing|ubezpiecze|hipoteczn|got[óo]wkow"
    r"|konsumenck|sprzeda[żz]|kupn|abonenck|abonamentow|ramow|przedwst[ęe]pn|ugod|deweloperski|wsp[óo][łl]prac"
    r"|darowizn|rachunk|bankow|serwisow|dostaw|us[łl]ug|[śs]wiadczeni|licencyjn|inwestycyjn"
    r"|turystyczn|mieszkaniow|lokal|mieszkani|powierzeni|przetwarzani|zawart|komunikacyjn|um[oó]w"
    r"|telekomunikacyjn|internet|telewizyjn|telefoniczn|kom[óo]rkow|mobiln|elektroniczn|drog[ąa]"
    r"|medyczn|zdrowotn|opiek|energi|elektryczn|gaz|paliw|odprowadz|odbi[óo]r|ciep[łl]|wod[yęa]|[śs]ciek|odpad|wyw[óo]z"
    r"|dost[ęe]p|dostarcz|kompleksow|robot|budowlan|remont|prowadzeni|kart[ęy]\s+kredytow"
    r"|u[żz]ytkow|zachowani|poufno|wsp[óo][łl]dzia[łl]|ochron|monitoring|sprz[ąa]tani|szkoleni"
    r"|edukacyjn|ksi[ęe]gow|prawn|doradcz|transportow|przew[óo]z|magazynow)"
    r"[^\W\d_]{0,8}))"
)
#: "Moja umowa ma numer", "polisie nadano nr", "umowa została zarejestrowana pod numerem".
_HAS = (
    r"(?:\s+(?:(?:ma|mia[łl]a|posiada|nosi|otrzyma[łl]a|dosta[łl]a)|nadano"
    r"|(?:(?:zosta[łl]a|jest)\s+)?(?:zarejestrowan|wpisan|prowadzon|widniej)\w{1,2}\s+pod))?"
)
#: "polisa mieszkaniowa seria AB numer 1200456".
_OF_A_SERIES = r"(?:,?\s+seri[aięy]\s+[A-Z]{1,4}(?=[\s,]))?"
#: When it was signed, which may stand between: "Umowa najmu z dnia 3 maja 2026 r. nr".
_MONTH = r"[^\W\d_]{3,12}"
_OF_A_DAY = (
    rf"(?:z\s+dnia|z\s+dn\.|z|dated|of|vom)\s+\d{{1,2}}(?:[.\s]\s?(?:\d{{1,2}}\."
    rf"|{_MONTH}\s))\s?\d{{4}}"
    r"(?:\s?(?:r\.|roku))?"
)
_CONTRACTS = (
    rf"{_CONTRACT}{_CONTRACT_KIND}{{0,8}}(?:,?\s+{_OF_A_DAY},?)?{_OF_A_SERIES}{_HAS},?\s+(?:o\s+|\()?{_NR}{_SEP}",
    rf"{_NR}\s+(?:umowy|um[oó]w|aneksu|polisy){_CONTRACT_KIND}{{0,4}}{_WHOSE}{_SEP}",
    # A social insurance number is a PESEL.
    rf"{_NR}\s+ubezpieczenia{_SEP}(?!\d{{11}}(?!\d))",
    rf"(?:contract|agreement|policy|lease|loan)\s+{_NO}{_SEP}",
    r"(?:contract|agreement|policy|lease|loan)\s+(?:has|got|with|under)\s+(?:(?:the|a)\s+)?"
    rf"(?:no\b\.?|number|nr\b\.?){_SEP}",
    rf"(?:vertrags|policen|versicherungsschein|darlehens){_NUMMER}{_SEP}",
)

# ---------- customers, patients, members ----------

_CUSTOMER = (
    r"(?:klient(?:a|ki|em|[óo]w|ek)?|abonent(?:a|ki|[óo]w)?|pacjent(?:a|ki|[óo]w|ek)?"
    r"|ubezpieczon(?:ego|ej|ych)"
    r"|cz[łl]onk(?:a|owski)|albumu|indeksu|pracownika|studenta|ucznia|najemcy|p[łl]atnika"
    r"|[śs]wiadczeniobiorcy|kartoteki(?:\s+pacjent(?:a|ki))?|historii\s+choroby|szkody|roszczenia"
    r"|ppe|punktu\s+poboru)"
)
#: One of them in a sentence: "Klientka", "pacjentowi", "klienci".
_ONE = (
    r"(?:(?:klient|abonent|pacjent)(?:k[aięeą]|a|em|owi|ce|[óo]w|om|ami)?|klienci|abonenci"
    r"|pacjenci)"
)
_CUSTOMERS = (
    rf"(?:{_NR}|id|identyfikator(?:a|em)?)\s+(?:ewidencyjny\s+)?{_CUSTOMER}\b{_WHOSE}{_SEP}",
    rf"{_ONE}\s+(?:(?:o\s+)?{_NR}|id\b){_SEP}",
    r"(?:customer|client|member(?:ship)?|patient|subscriber|student|employee|claim|insured)\s+"
    rf"{_NO}{_SEP}",
    rf"(?:kunden|mitglieds|patienten|versicherten|versicherungs|personal|schaden|matrikel){_NUMMER}{_SEP}",
)
#: The same as a program names them, where no quotes and no "=" tell a field:
#: "customer_id: 88120034", "X-Customer-Id: 88120034".
_KEY_OF_A_CUSTOMER = (
    r"(?:customer[_-]?(?:id|no|nr|number)|(?:client|member|insured|claim)[_-](?:no|nr|number)"
    r"|(?:patient|subscriber|student|employee)[_-](?:id|no|nr|number)"
    r"|(?:nr|numer|id)_(?:klienta|pacjenta|abonenta|pracownika))\b" + _SEP
)
_KEY_OF_A_CONTRACT = (
    r"(?:contract[_-]?(?:id|no|nr|number)|(?:policy|agreement|lease|loan)[_-](?:no|nr|number)"
    r"|(?:nr|numer|id)_umowy|(?:nr|numer)_polisy)\b" + _SEP
)
#: The German pension insurance number, which holds a birth date: "65 170839 J 003".
_GERMAN_INSURANCE = r"(?P<value>\d{2} ?\d{6} ?[A-Za-z] ?\d{3})(?!\w)"

# ---------- documents ----------

#: "seria i numer", "o numerze", "nr", "serii", in the order a sentence has them.
_SERIES = r"(?:[\s:,]{1,3}(?:seri[aięy]|i|o|nr\.?|numer(?:u|em|ze)?)(?!\w)){0,4}"
_SERIES_VALUE = (
    r"(?P<value>[A-Z]{2,3}(?:/[A-Z]{3})?(?:\s{0,2},?\s{0,2}(?i:nr|numer)\.?:?)?[ -]?\d{6,8})(?!\w)"
)
_FOREIGN_ID_VALUE = r"(?P<value>(?=[A-Z0-9]{0,8}\d)[A-Z0-9]{8,10})(?!\w)"

#: Words between the name of a document and its number: "Dowód osobisty wydany przez wójta, nr".
#: None of them names another document, whose number it would be. The shape of the number has to be
#: a Polish one, and "nr", "seria", "to" or a colon has to stand right before it.
_OTHER_PAPER = (
    r"faktur|zam[óo]wi|paragon|rachun|um[oó]w|polis|wp[łl]at|zakup|dostaw|nadani|rejestr|ksi[ęe]g"
)
_WORDS_TO_NUMBER = (
    rf"(?:(?!{_OTHER_PAPER})[^\n;.]){{0,60}}?"
    r"(?:(?<!\w)(?:nr|no|numer\w{0,2}|number|seri[aięy]|to)\b\.?:?|:)\s{0,3}"
)
_ID_CARD = (
    rf"(?:m?dow[oó]d(?:u|em|zie)?(?!\s+(?:{_OTHER_PAPER}))|dokument\w{{0,3}}\s+to[żz]samo[śs]ci"
    r"|(?:identity|id)\s+card)"
)
#: A foreign passport or ID card has no shape but its label's: "paszportem zagranicznym nr
#: GB552018", "Paszport obywatela Niemiec: C4XK71P0R", "The passport of the applicant, no. ...".
#: A machine, a plant and a vaccination have passports too.
_FEW_WORDS = (
    r"(?:\s+(?!techniczn|ro[śs]lin|szczepi|energetyczn|produkt|control|photo"
    r"|office)[^\W\d_]{2,20}){0,4}"
)
_FOREIGN_DOCUMENTS = (
    rf"(?:paszport(?:u|em)?|dow[oó]d(?:u|em)?\s+(?:osobist\w{{1,3}}|to[żz]samo[śs]ci)|passport"
    rf"|(?:identity|id)\s+card){_FEW_WORDS},?(?:\s+(?:o\s+)?(?:{_NR}|{_NO}){_SEP}|\s?:\s{{0,3}})",
    rf"{_NR}\s+(?:dokumentu\s+(?:to[żz]samo[śs]ci|podr[óo][żz]y)|paszportu){_FEW_WORDS}{_SEP}",
    rf"(?:identity|travel)\s+document(?:\s+{_NO})?{_SEP}",
    r"(?:passeport|passaporto|pasaporte|carte\s+(?:nationale\s+)?d['\u2019]identit[ée]"
    r"|carta\s+d['\u2019]identit[àa])(?:\s+(?:n[°ºo.]{1,2}|num[ée]ro|numero|n[úu]mero))?\s{0,3}:?\s{0,3}",
)
#: Seven signs at least, of which four are digits, so "nr 12045" is no passport. The two Polish
#: shapes are left to their own types.
#: What digits count when they are no number: "Paszport: 1200000 wniosków w 2025 roku".
_NO_COUNT = (
    r"(?!\s(?i:wnios|os[óo]b|z[łl]\b|sztuk|szt\b|people|holders|applic|visitors|pages|stron"
    r"|obywatel|kierowc))"
)
_FOREIGN_DOCUMENT_VALUE = (
    r"(?![A-Z]{3}[ -]?\d{6}(?!\w))(?![A-Z]{2} ?\d{7}(?!\w))"
    r"(?P<value>(?=[A-Z0-9 -]{7})[A-Z0-9]{1,10}"
    r"(?:-[A-Z0-9]{1,8}| (?=[A-Z]{0,3}\d\d)[A-Z0-9]{2,8}){0,3})(?![\w/]|[-.,]\d)" + _NO_COUNT
)


def _is_a_document(value: str) -> bool:
    if re.fullmatch(r"(?:19|20)\d\d-(?:19|20)\d\d", value):
        return False
    return len(re.sub("[ -]", "", value)) >= 7 and sum(map(str.isdigit, value)) >= _FEWEST_DIGITS


# ---------- cases ----------

#: The file of a company at the court of its register: "KI.X Ns-Rej.KRS 4417/26/118".
_REGISTER_CASE = (
    r"(?<![\w.])(?P<value>[A-Z]{2}\.\s?[IVX]{1,5}\.?\s?"
    r"(?i:ns[ -.]{0,2}rej)\.?\s?KRS[/ ]{1,2}\d{1,7}/\d{1,4}/\d{1,4})"
    r"(?![\w/])"
)
_CASES = (
    rf"{_NR}\s+(?:sprawy|post[ęe]powania|dochodzenia|[śs]ledztwa){_WHOSE}{_SEP}",
    rf"(?:case|docket)\s+(?:no\b\.?|number|nr\b\.?|#){_SEP}",
)
_GERMAN_CASE = (
    r"(?P<value>(?:[IVX]{1,5}|\d{1,4})\s[A-Z][A-Za-z]{0,3}\s\d{1,6}/\d{2}(?:\d{2})?)(?![\w/])"
)
# ---------- vehicles, tax numbers, registers ----------

_VIN_LABEL = (
    r"(?:\bVIN|\b(?:nr\.?|numer(?:u|em)?)\s+nadwozia|chassis\s+(?:no\.?|number)"
    r"|fahrgestellnummer)"
)
_VIN_WORDS = r"(?:\s+(?:auta|samochodu|pojazdu|nr|no|numer|number)){0,2}\.?"
_VIN_VALUE = r"(?P<value>[A-HJ-NPR-Z0-9](?:[ -]?[A-HJ-NPR-Z0-9]){16}|[a-hj-npr-z0-9]{17})(?![\w-])"
_LICENCE_VALUE = r"(?P<value>\d{5}/\d{2}/\d{4})(?![\w/])"
_DRIVING = r"driv(?:ing|er(?:['\u2019]?s)?)"
_FOREIGN_LICENCE = (
    rf"{_DRIVING}\s+licen[cs]e(?:\s+{_NO})?{_SEP}",
    rf"licen[cs]e\s+{_NO}\s{{0,2}}\({_DRIVING}\){_SEP}",
    r"permis\s+de\s+conduire(?:\s+n[°ºo.]{1,2})?\s{0,3}:?\s{0,3}",
)
#: A British number, five letters of the surname, six digits and five more signs, in groups or not,
#: and any other in one or more groups: "D4471-90218-33815".
_FOREIGN_LICENCE_VALUE = (
    r"(?P<value>[A-Z]{1,5}9{0,4} ?\d{6} ?[A-Z0-9]{2} ?[A-Z0-9]{3}"
    r"|(?=[A-Z-]{0,8}\d)[A-Z0-9]{1,16}(?:-[A-Z0-9]{2,8}){0,4})(?![\w/]|[-.,]\d)"
)


def _after(labels: tuple[str, ...], value: str) -> str:
    """Return a pattern for `value` right after any of `labels`, read in any letter case."""
    return rf"(?<![^\W_])(?i:{'|'.join(labels)}){value}"


#: One rule: the entity type, the pieces of words one of which a text must hold, in lowercase, the
#: pattern, and a check. Most texts hold no label of most rules, and looking for a piece of a word
#: takes a hundredth of the time a pattern does. It is compiled when a text first holds one, as most
#: programs meet few of them and compiling is a good part of ``import polanon``.
_Rule = tuple[str, tuple[str, ...], str, Callable[[str], bool] | None]
_compiled = cache(re.compile)


def _rule(
    kind: str, needed: str, pattern: str, check: Callable[[str], bool] | None = None
) -> _Rule:
    return kind, tuple(needed.split()), pattern, check


RULES: tuple[_Rule, ...] = (
    _rule(
        "CONTRACT_NUMBER",
        "contract_ contract- contractid contractn policy_ policy- agreement_ agreement- lease_"
        " lease- loan_ loan- _umowy _polisy",
        _after((_KEY_OF_A_CONTRACT,), _VALUE),
        is_a_number_given,
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "customer_ customer- customerid customern client_ client- member_ member- insured_ insured-"
        " claim_ claim- patient_ patient- subscriber_ subscriber- student_ student- employee_"
        " employee- _klienta _pacjenta _abonenta _pracownika",
        _after((_KEY_OF_A_CUSTOMER,), _VALUE),
        is_a_number_given,
    ),
    _rule(
        "CONTRACT_NUMBER",
        "umow umów umó aneks polis contract agreement policy lease loan vertrag policen schein"
        " darleh ubezpiecz",
        _after(_CONTRACTS, _VALUE),
        _is_a_number,
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "klien abonen pacjen ubezpieczon członk czlonk albumu indeksu pracownika studenta ucznia"
        " najemcy płatnika platnika świadczeniobiorcy swiadczeniobiorcy kartoteki choroby szkody"
        " roszczenia ppe poboru customer client member patient subscriber student employee claim"
        " insured kunden mitglied versicher personal schaden matrikel",
        _after(_CUSTOMERS, _VALUE),
        _is_a_number,
    ),
    _rule(
        "CUSTOMER_NUMBER",
        "versicherung",
        _after((rf"(?:renten|sozial)?versicherungs{_NUMMER}{_SEP}",), _GERMAN_INSURANCE),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "rejestracyjn rej.",
        _after(
            (rf"dow(?:[oó]d(?:u|em|zie)?|\.)\s?(?:rejestracyjn\w{{1,3}}|rej\.){_SERIES}{_SEP}",),
            _SERIES_VALUE,
        ),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "pobytu",
        _after(
            (rf"kart(?:a|y|ę|e|ą|cie)\s+(?:(?:sta[łl]|czasow)ego\s+)?pobytu{_SERIES}{_SEP}",),
            _SERIES_VALUE,
        ),
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "legitymacj",
        _after(
            (
                rf"legitymacj(?:a|i|ę|e|ą)(?:\s+[^\W\d_]{{3,20}}){{0,2}}\s+(?:o\s+)?{_NR}{_SEP}",
                rf"{_NR}\s+legitymacji(?:\s+[^\W\d_]{{3,20}}){{0,2}}{_SEP}",
            ),
            _VALUE,
        ),
        _is_a_number,
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "pwz wykonywania",
        _after(
            (rf"(?:pwz|praw(?:o|a|em)\s+wykonywania\s+zawodu)(?:\s+(?:o\s+)?{_NR})?{_SEP}",),
            r"(?P<value>\d{7}[A-Z]?)(?!\w)",
        ),
    ),
    # A Polish passport, two letters and seven digits, is PL_PASSPORT.
    _rule(
        "DOCUMENT_NUMBER",
        "pass paszport ausweis",
        _after(
            (
                rf"passport(?:\s+{_NO})?{_SEP}",
                rf"paszport(?:u|em)?(?:\s+(?:o\s+)?{_NR})?{_SEP}",
                rf"(?:reise)?pass{_NUMMER}{_SEP}",
                rf"reisepass{_SEP}",
                rf"(?:personal)?ausweis(?:{_NUMMER}|\s+{_NUMMER})?{_SEP}",
            ),
            rf"(?![A-Z]{{2}}\d{{7}}\b){_FOREIGN_ID_VALUE}",
        ),
        lambda value: sum(map(str.isdigit, value)) >= _FEWEST_DIGITS,
    ),
    _rule(
        "PL_ID",
        "dowod dowód dowodu tożsamo tozsamo card",
        rf"(?<![^\W_])(?i:{_ID_CARD}{_WORDS_TO_NUMBER})"
        rf"(?P<value>[A-Z]{{3}}[ -]?\d{{3}} ?\d{{3}})(?!\w)",
    ),
    # In lowercase with a space it is any short word and a number, so nothing stands between.
    _rule(
        "PL_ID",
        "dowod dowód",
        rf"(?<![^\W_])(?i:m?dow[oó]d(?:\s+osobisty)?\s+(?:to|{_NR})\s?:?)\s?"
        r"(?P<value>[a-z]{3} \d{6})(?!\w)" + _NO_COUNT,
    ),
    _rule(
        "PL_PASSPORT",
        "paszport passport",
        rf"(?<![^\W_])(?i:(?:paszport(?:u|em)?|passport){_WORDS_TO_NUMBER})"
        r"(?P<value>[A-Z]{2}[ -]?\d{7})(?!\w)",
    ),
    _rule(
        "DOCUMENT_NUMBER",
        "paszport passport dowod dowód tożsamo tozsamo podróży podrozy card identity travel"
        " passeport passaporto pasaporte identit",
        _after(_FOREIGN_DOCUMENTS, _FOREIGN_DOCUMENT_VALUE),
        _is_a_document,
    ),
    _rule("CASE_NUMBER", "krs", _REGISTER_CASE),
    _rule(
        "CASE_NUMBER",
        "sprawy postępowa postepowa dochodze śledztw sledztw case docket",
        _after(_CASES, r"(?:(?P<us>\d:\d{2}-[A-Za-z]{2,4}-\d{3,6})(?![\w-])|" + _VALUE + ")"),
        _is_a_number,
    ),
    _rule(
        "CASE_NUMBER",
        "zeichen az. gz.",
        _after((rf"(?:aktenzeichen|gesch[äa]ftszeichen|az\.|gz\.){_SEP}",), _GERMAN_CASE),
    ),
    # In groups, or in lowercase together. In lowercase and in groups it would be any sentence.
    _rule(
        "VIN",
        "vin nadwozia chassis fahrgestell",
        rf"(?i:{_VIN_LABEL}{_VIN_WORDS}\s{{0,3}}(?:[:#-]\s{{0,3}})?){_VIN_VALUE}",
        _is_a_vin,
    ),
    # The number of a Polish licence has a shape, so words may stand before it: "wydane 12.03.2015
    # r., nr 05518/15/2602".
    _rule(
        "DRIVING_LICENCE",
        "jazdy prawk",
        rf"(?i:\bpraw(?:(?:o|a|em)\s+jazdy|k(?:o|a|iem)\b))[^\n;]{{1,60}}?(?<![\d/]){_LICENCE_VALUE}",
    ),
    # The number of the card itself has a passport's shape, "AB1204417".
    _rule(
        "DRIVING_LICENCE",
        "blankiet druk",
        rf"(?i:\b(?:blankiet\w{{0,2}}|druk\w{{0,2}})\s+prawa\s+jazdy(?:\s+{_NR})?{_SEP})"
        r"(?P<value>[A-Z]{2} ?\d{7})(?!\w)",
    ),
    _rule(
        "DRIVING_LICENCE",
        "driv conduire",
        _after(_FOREIGN_LICENCE, _FOREIGN_LICENCE_VALUE),
        lambda value: len(value) >= 6 and sum(map(str.isdigit, value)) >= _FEWEST_DIGITS,
    ),
    _rule(
        "DRIVING_LICENCE",
        "hrerschein",
        _after(
            (rf"f(?:ü|ue)hrerschein(?:{_NUMMER}|\s+{_NUMMER})?{_SEP}",),
            r"(?P<value>(?=[A-Z0-9]{0,10}\d)[A-Z0-9]{10,11})(?!\w)",
        ),
    ),
    _rule(
        "TAX_ID",
        "ssn social",
        _after(
            (rf"(?:ssn|social\s+security\s+{_NO}){_SEP}",),
            r"(?P<value>\d{3}[- ]?\d{2}[- ]?\d{4})(?![\w-])",
        ),
    ),
    _rule(
        "TAX_ID",
        "nino national number",
        _after(
            # No other number has this shape, so a quote, "=" or a comma may part it from its name.
            (
                rf"(?:nino|national\s+insurance|ni(?=\s+number))(?:[\s_]+{_NO})?"
                rf"(?:{_SEP}|[\"']?\s{{0,3}}[:=,]\s{{0,3}}[\"'(]?)",
            ),
            r"(?P<value>(?i:[A-Z]{2}(?:[ -]?\d{2}){3}[ -]?[A-D]))(?!\w)",
        ),
    ),
    _rule(
        "TAX_ID",
        "steuer",
        _after(
            (rf"steuer(?:-?id(?:nr)?|(?:-|liche\s+)?identifikationsnummer)\b\.?{_SEP}",),
            r"(?P<value>\d(?: ?\d){10})(?! ?\d)",
        ),
    ),
    # Its label names a REGON, typo or not, as with a PESEL. Without it the checksum does.
    _rule(
        "REGON",
        "regon",
        _after((rf"regon(?:\s+{_NR})?{_SEP}",), r"(?P<value>\d{14}|\d{9})(?!\d)"),
    ),
    _rule(
        "COMPANY_ID",
        "bdo",
        _after((rf"bdo(?:\s+{_NR})?{_SEP}",), r"(?P<value>\d{9})(?!\w)"),
    ),
    _rule(
        "POSTAL_CODE",
        "zip plz",
        _after((rf"(?:zip(?:\s*code)?|plz){_SEP}",), r"(?P<value>\d{5}(?:-\d{4})?)(?![\w-])"),
    ),
    _rule(
        "POSTAL_CODE",
        "postcode postal post",
        _after(
            (rf"(?:post\s?code|postal\s+code){_SEP}",),
            r"(?P<value>(?i:[A-Z]{1,2}\d[A-Z\d]? ?\d[ABD-HJLNP-UW-Z]{2}))(?!\w)",
        ),
    ),
)

#: A KRS number as every one of them starts, in the words a contract puts it: "wpisana do rejestru
#: przedsiębiorców ... pod numerem 0000712345".
_KRS_VALUE = re.compile(
    r"(?i:(?P<label>\bkrs(?:\s+[^\W\d_]{2,20}){0,3}(?:,?\s+(?:pod\s+)?(?:nr|numer\w{0,2})\.?)?"
    r"|\b(?:nr|numer(?:em|ze)?|poz(?:ycj[ąa]|\.))\.?(?:\s+(?:wpisu|krs|w|do|krajow\w{1,4}|s[ąa]dow\w{1,3}|rejestr\w{0,2}"
    r"|przedsi[ęe]biorc\w{0,2}|stowarzysze\w{1,2}|to|sp[óo][łl]ki|fundacji)){0,5}))\s{0,3}(?:[:,-]\s{0,3})?"
    r"(?P<value>000\d(?:[ -]?\d{3}){2})(?!\d)"
)
_REGISTER = re.compile(
    r"(?i)\bkrs\b|krajow\w{1,4}\s+rejestr\w{0,3}\s+s[ąa]dow|rejestr\w{0,3}\s+(?:przedsi[ęe]biorc"
    r"|stowarzysze)"
)
#: How far before the number its register may be named: the court and its department between them.
_REGISTER_REACH = 250


def _krs_numbers(text: str) -> Iterator[Found]:
    """Yield KRS numbers a sentence names by the register rather than by "KRS" right before them."""
    if _REGISTER.search(text) is None:
        return
    for match in _KRS_VALUE.finditer(text):
        start = max(0, match.start() - _REGISTER_REACH)
        if _REGISTER.search(text, start, match.start("value")) is not None:
            yield "KRS", *match.span("value")


#: What one register's number looks like, for the labels that stand together below.
_OF_A_REGISTER = {
    "KRS": r"\d{10}",
    "NIP": r"(?:PL ?)?\d{3}-?\d{2,3}-?\d{2}-?\d{2,3}",
    "REGON": r"(?:\d{14}|\d{9})",
}
_REGISTER_NAMES = "KRS|NIP|REGON"
#: "NIP/REGON: 0000678914 / 999990056": the names first, then as many numbers in their order.
_REGISTERS_TOGETHER = re.compile(
    rf"(?i)(?<![^\W_])(?P<names>(?:{_REGISTER_NAMES})(?:\s?(?:/|,|\||\bi\b|\boraz\b)\s?(?:{_REGISTER_NAMES}))"
    rf"{{1,2}})\s?:?\s{{0,3}}(?=(?:PL ?)?\d)"
)
_BETWEEN_NUMBERS = r"\s?(?:[/,;|]|\bi\b|\boraz\b)\s?"
#: A name with its letters apart, as a letterhead prints it: "N I P: 000 012 34 58".
_SPACED_NAME = re.compile(
    r"(?<![\w ])\s?(?P<name>K R S|N I P|R E G O N)\s?:?\s{0,2}(?P<value>\d"
    r"(?:[ -]?\d){8,13})(?![ -]?\d)"
)
_SPACED_DIGITS = {"KRS": (10,), "NIP": (10,), "REGON": (9, 14)}


def _registers_together(text: str) -> Iterator[Found]:
    """Yield the numbers of registers whose names stand together before them, or spelled out."""
    lowercase = text.lower()
    several = sum(name in lowercase for name in ("krs", "nip", "regon")) > 1
    for match in _REGISTERS_TOGETHER.finditer(text) if several else ():
        names = [name.upper() for name in re.findall(rf"(?i){_REGISTER_NAMES}", match["names"])]
        numbers = _BETWEEN_NUMBERS.join(f"({_OF_A_REGISTER[name]})" for name in names)
        found = re.compile(rf"{numbers}(?!\d)").match(text, match.end())
        if found is not None:
            yield from ((name, *found.span(at)) for at, name in enumerate(names, start=1))
    spaced = any(name in text for name in ("K R S", "N I P", "R E G O N"))
    for match in _SPACED_NAME.finditer(text) if spaced else ():
        name = match["name"].replace(" ", "")
        if sum(map(str.isdigit, match["value"])) in _SPACED_DIGITS[name]:
            yield name, *match.span("value")


#: Kinds of which a sentence names several after one label.
_LISTED = frozenset({"CONTRACT_NUMBER", "CUSTOMER_NUMBER"})
_AND_ANOTHER = rf"(?i:,\s?|\s(?:i|oraz|and|und|&)\s(?:{_NR}\s)?)" + _VALUE + _NOT_COUNTED


def _shape(value: str) -> str:
    return re.sub(r"[^\W\d_]", "A", re.sub(r"\d", "9", value))


def _others(text: str, start: int, end: int) -> Iterator[tuple[int, int]]:
    """Yield the numbers written after one as it is: "umowy nr 4471229018 i 4471229019"."""
    shape = _shape(text[start:end])
    another = _compiled(_AND_ANOTHER)
    match = another.match(text, end)
    while match is not None and _shape(match["value"]) == shape and _is_somebodys(match["value"]):
        yield match.span("value")
        match = another.match(text, match.end("value"))


def labelled_numbers(text: str, enabled: set[str]) -> Iterator[Found]:
    """Yield every number of an enabled type that the words before it name."""
    words = distinct_words(text)
    for kind, needed, pattern, check in RULES:
        if kind not in enabled:
            continue
        for piece in needed:  # a loop, as any() with a generator takes twice as long
            if piece in words:
                break
        else:
            continue
        for match in near(needed, _compiled(pattern), text):
            group = "us" if match.re.groupindex.get("us") and match["us"] else "value"
            if check is None or check(match[group]):
                yield kind, *match.span(group)
                if kind in _LISTED:
                    for other in _others(text, *match.span(group)):
                        yield kind, *other
    if "KRS" in enabled and "000" in text:
        yield from _krs_numbers(text)
    yield from (found for found in _registers_together(text) if found[0] in enabled)
