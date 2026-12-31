"""Polish identifier validators + regex guard (checksums implemented, no ML needed).

Each `is_valid_*` returns True only when the checksum passes -> very low false-positive rate.
RegexGuard finds candidates with regex and keeps only checksum-valid ones (where a checksum exists).
"""

import ipaddress
import re
from collections.abc import Callable, Iterator
from itertools import takewhile

from polanon.guards import (
    _beside_names,
    _claims_and_papers,
    _everyday_numbers,
    _fields,
    _hashes,
    _labelled_numbers,
    _letters_abroad,
    _papers_abroad,
    _personal_numbers,
    _plates,
    _tables,
    _trade_papers,
)
from polanon.guards._first_look import Needed, distinct_words, lowered, may_hold
from polanon.guards.base import Guard, check_detect, not_found_yet
from polanon.types import Span


def _words(block: str) -> list[str]:
    """Split a whitespace-separated block, which keeps long word lists readable."""
    return block.split()


# ---------- validators ----------


def is_valid_pesel(s: str) -> bool:
    """Return True for an 11-digit PESEL with a valid checksum and a plausible birth date.

    Spaces and dashes are ignored: a PESEL is also written as the birth date and the serial number
    apart ("508101 12354"), and a form with one box per digit comes out of text extraction spaced.
    """
    s = re.sub(r"[\s-]", "", s)
    if not re.fullmatch(r"\d{11}", s):
        return False
    weights = (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)
    total = sum(int(c) * w for c, w in zip(s[:10], weights, strict=True))
    if (10 - total % 10) % 10 != int(s[10]):
        return False
    month = int(s[2:4]) % 20  # century encoded by adding 20/40/60/80 to month
    day = int(s[4:6])
    return 1 <= month <= 12 and 1 <= day <= 31


def pesel_with_its_zeros(digits: str, *, labelled: bool) -> str:
    """Give a PESEL back the zeros a spreadsheet took from it, or return the digits as they are.

    Everybody born in the years 2000-2009 has a PESEL that starts with a zero, and a program that
    reads it as a number keeps ten digits. Ten are such a PESEL when they pass its checksum, are no
    NIP and give a birth date before 2100: a moment counted in seconds, 1701234567, has a month of
    the years 2200. Eight or nine digits, and any that could be something else, need the word
    "PESEL" beside them.

    Args:
        digits: the number as it was found, without its zeros.
        labelled: whether the word "PESEL" names it.
    """
    whole = digits.zfill(11)
    if not 8 <= len(digits) <= 10 or not is_valid_pesel(whole):
        return digits
    if labelled or (len(digits) == 10 and int(whole[2:4]) <= 32 and not is_valid_nip(digits)):
        return whole
    return digits


def is_valid_nip(s: str) -> bool:
    """Return True for a 10-digit Polish tax identifier with a valid checksum.

    The "PL" of an EU VAT number is accepted in front: the pattern matches it, and a validator that
    saw the letters rejected every "PL8992611767" on an invoice, which then left unmasked.
    """
    s = re.sub(r"[\s-]", "", s).removeprefix("PL")
    if not re.fullmatch(r"\d{10}", s):
        return False
    weights = (6, 5, 7, 2, 3, 4, 5, 6, 7)
    total = sum(int(c) * w for c, w in zip(s[:9], weights, strict=True)) % 11
    return total != 10 and total == int(s[9])


def is_valid_regon(s: str) -> bool:
    """Return True for a 9- or 14-digit REGON business number with a valid checksum."""
    s = re.sub(r"[\s-]", "", s)
    if re.fullmatch(r"\d{9}", s):
        short_weights = (8, 9, 2, 3, 4, 5, 6, 7)
        total = sum(int(c) * w for c, w in zip(s[:8], short_weights, strict=True)) % 11
        return (0 if total == 10 else total) == int(s[8])
    if re.fullmatch(r"\d{14}", s):
        if not is_valid_regon(s[:9]):
            return False
        long_weights = (2, 4, 8, 5, 0, 9, 7, 3, 6, 1, 2, 4, 8)
        total = sum(int(c) * w for c, w in zip(s[:13], long_weights, strict=True)) % 11
        return (0 if total == 10 else total) == int(s[13])
    return False


def is_valid_pl_id(s: str) -> bool:
    """Return True for a Polish ID card number: three letters, a check digit and five digits."""
    s = re.sub(r"[\s-]", "", s).upper()
    if not re.fullmatch(r"[A-Z]{3}\d{6}", s):
        return False
    values = [ord(c) - 55 for c in s[:3]] + [int(c) for c in s[3:]]
    weights = (7, 3, 1, 0, 7, 3, 1, 7, 3)
    return sum(v * w for v, w in zip(values, weights, strict=True)) % 10 == values[3]


#: The letters of an IBAN as its checksum counts them: "A" is 10 and "Z" is 35.
_IBAN_LETTERS = str.maketrans({chr(55 + number): str(number) for number in range(10, 36)})


def is_valid_iban(s: str) -> bool:
    """Return True for an IBAN whose mod-97 checksum holds; spaces and hyphens are ignored."""
    s = re.sub(r"[\s-]", "", s).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", s):
        return False
    return int((s[4:] + s[:4]).translate(_IBAN_LETTERS)) % 97 == 1


def is_valid_luhn(s: str) -> bool:
    """Return True for a payment card number that satisfies the Luhn checksum."""
    digits = [int(c) for c in re.sub(r"[\s-]", "", s)]
    if not 13 <= len(digits) <= 19:
        return False
    checksum = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d = d * 2 - 9 if d * 2 > 9 else d * 2
        checksum += d
    return checksum % 10 == 0


def is_valid_ipv4(s: str) -> bool:
    """Return True for a dotted-quad the standard library recognises."""
    try:
        ipaddress.IPv4Address(s)
    except ValueError:
        return False
    return True


def is_valid_ipv6(s: str) -> bool:
    """Return True for an IPv6 address.

    Written IPv6 has too many shapes to check with a regex — "::1", the "::" abbreviation anywhere,
    an IPv4 tail — so the pattern finds candidates and `ipaddress` decides. A MAC address looks
    similar and is rejected here, which is why it keeps its own rule.
    """
    try:
        ipaddress.IPv6Address(s)
    except ValueError:
        return False
    return True


def is_valid_vin(s: str) -> bool:
    """Return True for a 17-character VIN that mixes letters and digits.

    VINs never use I, O or Q, and a run of 17 digits is far more likely to be some other number,
    so both are rejected.
    """
    s = s.upper()
    if not re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", s):
        return False
    return any(c.isalpha() for c in s) and any(c.isdigit() for c in s)


def is_valid_plate(s: str) -> bool:
    """Return True for a Polish vehicle registration: a 2-3 letter area code then 4-5 characters."""
    compact = s.replace(" ", "").upper()
    if not re.fullmatch(r"[A-Z]{2,3}[A-Z0-9]{4,5}", compact):
        return False
    tail = compact[2:] if len(compact) == 7 else compact[3:]
    return any(c.isdigit() for c in tail)


#: The value of each character of a land register number for its check digit: the digits their
#: own, then X, then the letters of the court codes in order, Q and V left out.
_LAND_REGISTER_VALUES = {char: n for n, char in enumerate("0123456789XABCDEFGHIJKLMNOPRSTUWYZ")}


def is_valid_land_register(s: str) -> bool:
    """Return True for a land register (księga wieczysta) number whose check digit is right.

    The number is the four-character code of the court's land register division (two letters, a
    digit, a letter), eight digits and a check digit: "WA1M/00012345/6" in shape. Each of the
    first twelve characters is weighted 1, 3, 7 in turn, and the sum modulo 10 is the check digit.
    Spaces around the slashes and letter case are ignored.
    """
    compact = re.sub(r"\s", "", s).upper()
    match = re.fullmatch(r"([A-Z]{2}\d[A-Z])/(\d{8})/(\d)", compact)
    if match is None:
        return False
    characters = match.group(1) + match.group(2)
    if any(char not in _LAND_REGISTER_VALUES for char in characters):
        return False
    total = sum(_LAND_REGISTER_VALUES[char] * (1, 3, 7)[n % 3] for n, char in enumerate(characters))
    return total % 10 == int(match.group(3))


def _crc8(data: bytes) -> int:
    """Return the CRC-8 of `data` with the polynomial 0x07 and the initial value 0x00."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def is_valid_ksef(s: str) -> bool:
    """Return True for a KSeF invoice number whose checksum is right.

    The National e-Invoice System (KSeF) numbers every invoice it takes in with the seller's NIP,
    the day it took the invoice in, twelve hexadecimal characters and a checksum of two more:
    "5260000005-20250626-0A1B2C3D4E5F-F9", always 35 characters. The checksum is the CRC-8 of the
    first 32 characters, dashes included, with the polynomial 0x07 and the initial value 0x00,
    written as two hexadecimal digits, as the Ministry of Finance's documentation of the number
    describes it. Letter case is ignored.
    """
    compact = s.strip().upper()
    if not re.fullmatch(r"\d{10}-\d{8}-[0-9A-F]{12}-[0-9A-F]{2}", compact):
        return False
    return f"{_crc8(compact[:32].encode('ascii')):02X}" == compact[33:]


#: Short Polish words that stand between a registration label and a year or an amount:
#: "Rejestracja od 2025 roku", "Tablica na 2024 rok". "po" is left out, because PO is Poznań.
_NOT_A_PLATE_AREA = frozenset({"na", "do", "od", "za", "we", "ze", "ku"})


def _is_plate_value(value: str) -> bool:
    """Return whether the word after a registration label is a plate rather than the sentence.

    The label is case-insensitive and so is the value, because a plate typed in a chat is often
    lowercase ("nr rej. kr 12345"). Two shapes are not plates: a preposition followed by a plain
    number, which is a year or an amount, and a document symbol, since "data rejestracji FV 12345"
    is the day an invoice was booked.
    """
    if not is_valid_plate(value):
        return False
    letters = "".join(takewhile(str.isalpha, value))
    if letters.upper() in _DOCUMENT_SERIES:
        return False
    return not (letters in _NOT_A_PLATE_AREA and value[len(letters) :].strip().isdigit())


#: Polish month names in the genitive, as they appear in written dates.
_MONTHS = (
    "stycznia|lutego|marca|kwietnia|maja|czerwca|lipca|sierpnia|września|"
    "wrzesnia|października|pazdziernika|listopada|grudnia"
)

#: Street prefixes that introduce a Polish address. In prose the word is mostly in an oblique case,
#: "przy ulicy Długiej 5", "na placu Wolności 2", which the nominative alone let through whole.
#: "pl" after a dot and with none of its own is the end of a domain: "biuro@firma.pl", over "NIP".
_STREET = (
    r"(?:ul|al|(?<!\w\.)pl|pl(?=\.)|os|ulic[aąęy]|ale(?:ja|je|i|ją|ję|jach)|plac(?:u|em)?|osiedl(?:e|a|u|em)"
    r"|rond(?:o|a|em|zie)|skwer(?:u|em|ze)?"
    # Streets the TERYT register files under other kinds: "Wybrzeże Kościuszkowskie 20",
    # "Nabrzeże Wieleckie 5", "Trakt Lubelski 120", "Pasaż Grunwaldzki 3", "bulw. Filadelfijski".
    r"|bulw|bulwar\w*|wybrze[żz]\w*|nabrze[żz]\w*|trak(?:t\w*|cie)|pasa[żz]\w*|zau[łl]\w*)"
)
#: What a number with a dot counts in a street's name: a military unit, with its adjective if
#: any, or a month: "83. Pułku Strzelców", "Żołnierzy 8. Dywizji", "Rondo 58. Lotniczego Pułku
#: Szkolnego", "Ofiar 13. Grudnia". These are the words GUS's TERYT register has there.
_COUNTED_BY_A_NAME = (
    r"(?:[A-ZŁŚŻŹĆÓĄĘŃ]\w*(?i:ego|ej)\s+)?"
    r"(?i:pułk\w*|dywizj\w+|batalion\w*|brygad\w+|armii|korpus\w*|eskadr\w+|kompanii"
    rf"|szwadron\w*|{_MONTHS})\b"
)
#: A name component: a capitalised word (Roman numerals such as "II" included), in quotes as in
#: skwer im. "Solidarności", a leading day number as in "3 Maja", or a number the name counts
#: by: "1000-lecia", "10-go Pułku", "83. Pułku". A separate Roman-numeral branch matched "I" a
#: second way, and on OCR output with a run of "I" tokens the failed match backtracked through
#: 2^n combinations.
#:
#: A number with a dot is part of the name only before a word such a number counts. Before any
#: capitalised word it was far more often the house number that ends a sentence: "mieszkam przy
#: ul. Lipowej 5. Od 5 lat pracuję" was read as a street named "Lipowej 5. Od" with the house
#: number 5, and the start of the next sentence was masked with the address.
#:
#: A day number that ends its line is held to the same words. "ul. Lipowa 5" with "Od 2019 roku"
#: or "PESEL 44051401359" on the next line was a street named "Lipowa 5 Od" or "Lipowa 5 PESEL",
#: and the number after it its house number. A name broken after its number still reads on:
#: "ul. Konstytucji 3" and "Maja 5" on the next line.
#:
#: A word is no longer than any name's: "Aa-Aa-Aa-..." is one word and begins a name at every
#: hyphen, so without a limit 16 KB of it took two seconds.
_NAME_PART = (
    r"(?:[\"„“]?[A-ZŁŚŻŹĆÓĄĘŃ][\w'\u2019-]{0,80}[\"”]?"
    rf"|\d{{1,2}}(?=[ \t]+[A-ZŁŚŻŹĆÓĄĘŃ]|\s+{_COUNTED_BY_A_NAME})"
    rf"|\d{{1,4}}-(?:lecia|lecie|go|ej|ego|tej|ty|ci|ym)\b|\d{{1,3}}\.(?=\s+{_COUNTED_BY_A_NAME}))"
)
#: An abbreviated title in front of the patron's name, or an initial: "ul. gen. Andersa", "al.
#: Kard. Wyszyńskiego", "ul. inż. Bohdana Łozińskiego", "ul. A. Słonimskiego".
_TITLE = (
    r"(?:(?i:gen|ks|św|sw|prof|kard|marsz|płk|plk|ppłk|pplk|abp|bp|bł|dr|mjr|kpt|ppor|por|hetm"
    r"|inż|inz|mgr|adw|asp|kmdr|hm|phm|kpr|plut|sierż|sierz|adm)|[A-ZŁŚŻŹĆÓĄĘŃ])\."
)
#: A house number, optionally with a flat number: "43A", "12/4", "15 m. 3", "5 lok. 12", "5
#: mieszkania 7".
_FLAT = r"(?:mieszkani[ea]|mieszk|m|lokalu|lokal|lok)\.?"
_HOUSE = rf"\d+[A-Za-z]?(?:\s*/\s*\d+[A-Za-z]?)?(?:\s*{_FLAT}\s*\d+[A-Za-z]?)?"
#: The most words a street's name takes, and the most titles in front of it: "Jana Pawła II",
#: "Jana III Sobieskiego" and "gen. Józefa Bema" have three. The bound keeps every address rule
#: linear: without it, each capitalised word of a long run started a street that ran to the end of
#: the run, so "Ulica Ulica ..." or "Z Z ..." of 5,000 words took seconds.
_STREET_WORDS = 8
_TITLES = 3
#: The small words and years a street's name holds after its first word: "Pawła II", "im. Jana",
#: "pod Lipami nad Wisłą", "Bohaterów Wojny 1920 r.", "Andrzeja Szwajkerta ps. Jędruś".
_STREET_LINKS = (
    r"i|w|we|z|ze|na|nad|pod|przy|za|od|do|o|u|im\.|imienia|ps\.|vel|von|van|der|de|la|di|del"
    r"|(?:1[0-9]|20)\d\d(?:\s+r\.)?"
)
#: The words of a street's name after its first one.
_MORE_STREET_WORDS = rf"(?:\s+(?:{_NAME_PART}|{_TITLE}|{_STREET_LINKS})){{0,{_STREET_WORDS - 1}}}"
#: Whose a labelled value is, between the label and its colon: "PESEL klienta:", "KRS spółki
#: matki:". Words in lowercase of three letters or more, so "NIP i numer zamówienia:" is no NIP.
_WHOSE = r"(?:(?:[ \t]+[a-ząćęłńóśźż]{3,20}){1,2}(?=[ \t]*:))?"
#: "nr" or "numer" written between a street and its house number: "przy ulicy Długiej nr 36".
#: It ended the street, and the street with its number went out in clear.
_HOUSE_NR = r"(?i:nr|numer)\.?"
#: The same, or the word for a block of flats, "os. Kolorowe bl. 3 m. 5".
_HOUSE_OR_BLOCK_NR = rf"(?:{_HOUSE_NR}|(?i:blok|bl)\.?)"

ADDRESS_PATTERN = re.compile(
    # The word boundary matters: without it the "al" at the end of "TOTAL" reads as "al." (aleja),
    # and an invoice line such as "TOTAL M0061 Catalyst 1" became an address cut mid-word.
    # PDF output and quick typing drop the space after the prefix's dot: "ul.Długa 5".
    # A file's name glues it to a word with "_": "skan_ul. Lipowa 5_v2.pdf".
    # "Mac OS X 10" is a system and no housing estate, "Aleja Gwiazd 5 gwiazdek" a rating.
    rf"(?<![^\W_])(?<!(?i:mac) )(?i:{_STREET})(?:\.\s*|\s+)"
    rf"(?:(?:{_TITLE}|im\.|imienia)\s+){{0,{_TITLES}}}{_NAME_PART}"
    rf"{_MORE_STREET_WORDS}\s+(?:{_HOUSE_OR_BLOCK_NR}\s*)?{_HOUSE}(?!\d|[ ]gwiazd(?:ek|k[ai])\b)"
)
#: Right after a number, what it counts: "na ul. mieszka 5 osób", "mieszkam na Mokotowie 5 lat".
_COUNTED_THING = (
    r"(?![ \t]*(?:lat|lata|rok\w*|miesi[ąęe]\w*|tygod\w*|dni|dnia|godz\w*|os[óo]b\w*|dom[óo]w|domy"
    r"|sklep\w*|mieszka[ńn]\w*|metr\w*|km|kilometr\w*|z[łl]|proc\w*|%)(?!\w))"
)
#: A street typed in lowercase, as a chat has it: "przy ul. lipowej 5 m 3". Only after "ul.", or
#: after the whole word when the name has an adjective's ending, "ulica lipowa 5": "na ulicy stoi
#: 5 osób" is a sentence.
ADDRESS_IN_LOWERCASE_PATTERN = re.compile(
    r"(?<![^\W_])(?:(?i:ul)\.\s*(?=[a-ząćęłńóśźż])(?:[^\W\d_]{3,20}\s+){0,2}[^\W\d_]{3,20}"
    r"|(?i:ul|ulic[aąęy])\s+(?=[a-ząćęłńóśźż])(?:[^\W\d_]{3,20}\s+)?[^\W\d_]{2,18}"
    r"(?:owa|owej|ska|skiej|cka|ckiej|na|nej))"
    rf"\s+{_HOUSE}(?!\d){_COUNTED_THING}"
)

#: A short house number of a street written without its prefix, with a flat number if any.
_SHORT_HOUSE = (
    r"\d{1,4}[A-Za-z]?(?:[ \t]*/[ \t]*\d{1,4}[A-Za-z]?)?"
    rf"(?:[ \t]*{_FLAT}[ \t]*\d{{1,4}}[A-Za-z]?)?(?!\d)"
)

#: Right after "10-200", what makes it a range of numbers and no postcode: "10-200 sztuk", "50-100
#: osób". "m." and "os." are left out, as "30-001 m. Kraków" and "30-001 os. Kolorowe" are written.
_NOT_A_RANGE = (
    r"(?![ \t]*(?:(?:sztuk[ai]?|szt|os[óo]b\w*|uczestnik\w*|go[śs]ci|pracownik\w*|z[łl]|z[łl]ot\w+"
    r"|PLN|EUR|USD|GBP|CHF|euro|tys|mln|km|cm|mm|nm|kg|ml|MB|GB|TB|kB|KB|ms|[khM]Pa|bar|kW|[kMG]?Hz|mA|lat|dni|godzin\w*|minut\w*"
    r"|stron\w*|s[łl][óo]w|znak[óo]w|wierszy|punkt[óo]w|pkt|razy)(?!\w)|%))"
)

#: A street written without its prefix, as forms and CVs often do: "Długa 5 m. 4, 00-238
#: Warszawa". The postcode right after it is what makes it an address; without one, a capitalised
#: word and a number are a product and its version ("Windows 11") far more often than a street. The
#: numbers are short, so "NIP 1234567890, 00-950" is not read as a street.
ADDRESS_BEFORE_POSTCODE_PATTERN = re.compile(
    rf"(?<![\w.]){_NAME_PART}"
    rf"(?:[ \t]+(?:{_NAME_PART}|{_TITLE}|{_STREET_LINKS})){{0,{_STREET_WORDS - 1}}}[ \t]+"
    rf"(?:{_HOUSE_NR}[ \t]*)?{_SHORT_HOUSE}(?=[ \t]*(?:,[ \t]*)?\d{{2}}-\d{{3}}\b{_NOT_A_RANGE})"
)

#: A street without its prefix that a sentence names: "Adres: Japczaka 17", "zam. Długa 5",
#: "mieszka przy Długiej 5", or after a preposition with the town right after the number, "z
#: Długiej 17 w Białymstoku". Either the label or the town is what makes it an address, as the
#: postcode does above; "Windows 11 w Polsce" has neither. The number must not run on into a
#: dotted number, so "Adres IP 10.0.0.1" is no street. See :func:`_locate_address`.
_STREET_WITHOUT_PREFIX = (
    rf"(?:{_TITLE}[ \t]+){{0,{_TITLES}}}{_NAME_PART}"
    rf"(?:[ \t]+(?:{_NAME_PART}|{_TITLE})){{0,{_STREET_WORDS - 1}}}?"
    rf"[ \t]+(?:(?P<nr>{_HOUSE_NR})[ \t]*)?(?P<house>{_SHORT_HOUSE})(?![\w]|[.,:/-]\d)"
)
#: One word of a town's name, capitalised or in capitals, with its hyphenated parts:
#: "Kraków", "RADOM", "Bielsko-Biała", "Kędzierzyn-Koźle", "Lądek-Zdrój".
_TOWN_WORD = r"[A-ZŁŚŻŹĆÓĄĘŃ][^\W\d_]*(?:-[^\W\d_]+)*"
#: A town's name, up to four words with the small words between them: "Zielona Góra", "Nowe
#: Miasto nad Pilicą", "Stare Babice k. Warszawy". A trailing dot is left out: "30-001 Kraków."
#: ends a sentence, and in "Mińsk Maz." it hides nothing.
_TOWN = rf"{_TOWN_WORD}(?:[ \t]+(?:(?i:nad|pod|n\.|k\.)[ \t]+)?{_TOWN_WORD}){{0,3}}"
#: Whose address it is or what it is for: "Adres zamieszkania:", "adres do korespondencji".
_ADDRESS_KIND = (
    r"(?:[ \t]+(?i:do|dla|zamieszkania|zameldowania|pobytu|korespondencj[ai]|korespondencyjny"
    r"|dor[ęe]cze[ńn]|dostawy|wysy[łl]ki|rozliczeniowy|siedziby|sta[łl]y|tymczasowy|domowy"
    r"|prywatny|klient(?:a|ki)|pacjent(?:a|ki)|pracownika|odbiorcy|nadawcy|wnioskodawcy)){0,3}"
)
#: The town between the label and the street: "26-600 Radom, Lipowa 5", "w Radomiu przy Lipowej 5".
_TOWN_FIRST = (
    rf"(?:(?:\d{{2}}-\d{{3}}[ \t]+)?{_TOWN}[ \t]*,[ \t]*"
    rf"|(?i:we?)[ \t]+{_TOWN}[ \t]*(?:,[ \t]*|(?=[ \t](?i:przy|na)[ \t])[ \t]+))?"
)
ADDRESS_AFTER_LABEL_PATTERN = re.compile(
    r"(?<![\w.])(?:(?i:adres(?:u|em)?|siedziba(?=[ \t]*:))"
    + _ADDRESS_KIND
    + r"|(?i:zam\.|zamieszka[łl]\w{1,3}"
    r"|zameldowan\w{1,3}|mieszka(?:m|my|j[ąa]|[łl]\w{0,3})?))(?!\w)[ \t]*"
    # a form on paper has the address on the line under its label
    + r"(?::[ \t]*(?:\r?\n[ \t]*)?|[-\u2013\u2014][ \t]+|to[ \t]+)?"
    + _TOWN_FIRST
    + rf"(?:(?i:przy|na)[ \t]+)?(?P<value>{_STREET_WITHOUT_PREFIX}){_COUNTED_THING}"
)
ADDRESS_BEFORE_TOWN_PATTERN = re.compile(
    rf"(?<![\w.])(?i:z|ze|na|przy|do)[ \t]+(?P<value>{_STREET_WITHOUT_PREFIX})"
    r"(?=[ \t]+w[ \t]+(?P<town>[A-ZŁŚŻŹĆÓĄĘŃ][\w-]*))"
)
#: A street and its house number in fields of their own, as a form or a CRM export writes them:
#: "Ulica: Kwiatowa", "Numer domu: 8A", "house number: 5". The colon makes it a field; without
#: one, "ulica handlowa nr 1" or "numer domu 5 osób" is a sentence. A form with no field for the
#: number has it after the street, "Ulica: Kwiatowa 8A", and it is read with the street.
_STREET_VALUE = (
    rf"{_NAME_PART}(?:[ \t]+(?:{_NAME_PART}|{_TITLE}|{_STREET_LINKS})){{0,{_STREET_WORDS - 1}}}"
    rf"(?:[ \t]+(?:{_HOUSE_NR}[ \t]*)?{_SHORT_HOUSE}(?![\w]|[.,:/-]\d))?"
)
ADDRESS_STREET_FIELD_PATTERN = re.compile(
    rf"(?<![\w.])(?i:ulica|street){_WHOSE}(?:[ \t]*:|[ \t]+to(?=[ \t]))[ \t]*"
    rf"(?P<value>{_STREET_VALUE})"
)
#: The value of a field for a street or an address, read under its name. An address has its number.
_STREET_FIELD_VALUE = re.compile(_STREET_VALUE)
_ADDRESS_FIELD_VALUE = re.compile(rf"{_TOWN_FIRST}(?P<value>{_STREET_WITHOUT_PREFIX})")
ADDRESS_NUMBER_FIELD_PATTERN = re.compile(
    r"(?<![\w.])(?i:(?:nr|numer)\.?[ \t]+(?:domu|budynku|lokalu|mieszkania)"
    r"|(?:house|building|flat|apartment)[ \t]+(?:no|number)\.?)[ \t]*:[ \t]*"
    rf"(?P<value>{_SHORT_HOUSE})(?![\w]|[.,:/-]\d)"
)
#: The town after a Polish postcode on the same line: "26-600 Radom", "UL. LIPOWA 5, 26-600 RADOM".
#: Places came from the language model alone, which does not read a town written in capitals
#: unless it knows it, so the town of an address printed in capitals went out in clear.
TOWN_AFTER_POSTCODE_PATTERN = re.compile(rf"\b\d{{2}}-\d{{3}}[ \t]+(?P<value>{_TOWN})")
#: A town in a field of its own, as a form writes it: "Miasto: Kraków", "MIEJSCE URODZENIA:
#: RADOM", "City: Bristol". The colon makes it a field, as with a street; a value in lowercase,
#: "Miasto: do ustalenia", is none.
TOWN_FIELD_PATTERN = re.compile(
    r"(?<![\w.])(?i:miejscowo[śs][ćc]|miasto|miejsce[ \t]+ur(?:odzenia\b|\.)|city|town"
    r"|place[ \t]+of[ \t]+birth|birthplace)"
    rf"{_WHOSE}[ \t]*:[ \t]*(?P<value>{_TOWN})"
)
_LIST_ITEM = r"(?:[-*+\u2022]|\d{1,2}[.)])[ \t]+"
#: The same field without its colon, "Miasto Radom", from the start of a line or after a comma to
#: the end of the line or the next comma: "Miasto Radom ogłosiło przetarg" is an office. What the
#: line holds may still be one, so :func:`_town_of_a_form` looks at the town and the lines beside.
#: "City Hall" over a phone number is no town, so the English "city" needs its colon.
TOWN_WITHOUT_COLON_PATTERN = re.compile(
    rf"(?m)(?:^|(?<=[,;|]))[ \t]*(?P<item>{_LIST_ITEM})?"
    r"(?i:miejscowo[śs][ćc]|miasto|miejsce[ \t]+ur(?:odzenia\b|\.)"
    rf"|place[ \t]+of[ \t]+birth|birthplace)[ \t]+(?P<value>{_TOWN})(?=[ \t]*(?:[,;|\r]|$))"
)
#: The seat of a company, "z siedzibą w Kielcach" or "Siedziba: Kielce", and where a contract was
#: made, "zawarta 3 marca 2025 r. w Radomiu pomiędzy". See _locate_town.
TOWN_OF_A_SEAT_PATTERN = re.compile(
    rf"(?:(?i:\bz\s+siedzib[ąa]\s+we?)\s+|(?i:\bzawart(?:a|y|e|ej|ego)\b)[^\n;]{{0,40}}?\s(?i:we?)\s+"
    rf"(?={_TOWN}\s*+(?:,\s*+)?+(?i:po)?(?i:między)\b))(?P<seat>{_TOWN})"
    rf"|(?i:\bsiedziba){_WHOSE}[ \t]*:[ \t]*(?P<value>{_TOWN})"
    rf"(?![\w-]|[ \t]+(?:{_TOWN_WORD}[ \t]+){{0,3}}\d)"
)
#: The date line of a letter, "Kielce, dnia 4 marca 2026 r.", which holds nothing else. Without
#: "dnia" the town has a comma after it and is one of the list. See :func:`_locate_town`.
_WRITTEN_DAY = (
    rf"\d{{1,2}}(?:[ \t]+(?i:{_MONTHS})[ \t]+|\.\d{{2}}\.)(?:19|20)\d\d(?:[ \t]*(?:r\.|roku))?"
)
TOWN_OF_A_LETTER_PATTERN = re.compile(
    rf"(?m)^[ \t]*(?P<value>{_TOWN})(?:[ \t]{{0,3}},[ \t]{{1,3}}(?P<day>(?i:dnia|dn\.)[ \t]+)?"
    rf"|[ \t]{{1,3}}(?P<bare>(?i:dnia|dn\.)[ \t]+)){_WRITTEN_DAY}[ \t]*\r?$"
)
#: The seat and the address in an extract of the court register: "kraj POLSKA, woj. ŚWIĘTOKRZYSKIE,
#: gmina KARLINO, miejsc. KARLINO", "ul. OGRODOWA, nr 7, lok. 2, miejsc. KARLINO, kod 78-230, poczta
#: KARLINO". Its other fields on the line are what makes the words labels.
ADDRESS_OF_AN_EXTRACT_PATTERN = re.compile(
    rf"(?<![^\W_])(?P<value>(?i:{_STREET})(?:\.\s*|\s+){_NAME_PART}{_MORE_STREET_WORDS}"
    r"\s?,\s?(?i:nr)\s+\d{1,4}[A-Za-z]?(?:\s?,\s?(?i:lok)\.?\s+\d{1,4}[A-Za-z]?)?)(?=\s?,)"
)
TOWN_OF_AN_EXTRACT_PATTERN = re.compile(
    rf"(?<=,)[ \t]*(?i:miejsc\.|miejscowo[śs][ćc]|gmina|powiat|poczta)[ \t]+"
    rf"(?P<value>{_TOWN})(?=[ \t]*(?:,|\r?$))",
    re.MULTILINE,
)
_FIELD_OF_AN_EXTRACT = re.compile(r"(?i)\b(?:woj\.|kod[ \t]+\d{2}-\d{3})")
_SEAT_WORD = re.compile(r"[Ss]iedzib|SIEDZIB|[Zz]awart|ZAWART")
_ENDS_IN_A_DAY = re.compile(r"(?:19|20)\d\d(?:[ \t]*(?:r\.|roku))?[ \t]*\r?(?:\n|\Z)")
#: What a text must hold for a rule to find anything in it, for rules most texts have no use for.
_LOOKED_FOR_FIRST: dict[re.Pattern[str], Needed] = {
    TOWN_OF_A_SEAT_PATTERN: _SEAT_WORD,
    TOWN_OF_AN_EXTRACT_PATTERN: _FIELD_OF_AN_EXTRACT,
    ADDRESS_OF_AN_EXTRACT_PATTERN: _FIELD_OF_AN_EXTRACT,
    TOWN_OF_A_LETTER_PATTERN: _ENDS_IN_A_DAY,
}
#: The towns of the list beside first names, by their first word and folded.
_LISTED_TOWNS = frozenset(_words(_beside_names.TOWNS))
_WITHOUT_POLISH_LETTERS = str.maketrans("ąćęłńóśźż", "acelnoszz")
#: The whole names of the other towns, for a line that says no more than "Miasto Karlino". Of the
#: words that are adjectives too, "Miasto Nowe", none is a town there.
_OTHER_TOWNS = (
    frozenset(_words(_beside_names.SMALLER_TOWNS))
    | frozenset(" ".join(name.split()) for name in _beside_names.TOWNS_AFTER_THEIR_LABEL.split(","))
) - {"czarne", "dobra", "dobre", "nowe", "wysoka"}
#: Words before a date that name no town: "Uwaga, dnia 5 maja 2026".
_OPENS_A_NOTE = frozenset(
    _words("uwaga termin data spotkanie zebranie protokół umowa pismo decyzja uchwała witam proszę")
)
#: What a person's form has beside the town, and what the letterhead or the contract of a town
#: council has: "Miasto Radom, reprezentowane przez Prezydenta", "Miasto Radom" over its NIP.
_FIELD_OF_A_PERSON = re.compile(
    r"(?i)(?:ulica|adres|kod(?:[ \t]+pocztowy)?|(?:nr|numer)[ \t]+(?:domu|lokalu|mieszkania)|kraj"
    r"|wojew[óo]dztwo|imi[ęe]|imiona|nazwisko|pesel|data[ \t]+urodzenia|tel(?:efon)?|e-?mail"
    r"|obywatelstwo|street|address|postcode|zip|country|name|surname|phone|\d{2}-\d{3})(?!\w)"
)
_BESIDE_AN_OFFICE = re.compile(
    r"(?i)(?:nip|regon|krs|urz[ąa]d|prezydent|burmistrz|rada|reprezentowan\w*|zwan\w*"
    r"|z[ \t]+siedzib|zamawiaj|wykonawc|sprzeda|nabywc|kupuj|wynajmuj|umow|zarz[ąa]dzeni|uchwa[łl])"
)
#: How much of the text on either side of such a field is looked at.
_BESIDE_A_TOWN = 120
#: Words that start no town: units after a number range, "10-200 PLN", "50-100 MB", and the
#: pronouns a form capitalises to address its reader, "kod pocztowy 50-223 Twojego miejsca".
_NEVER_A_TOWN = frozenset(
    {"kraj"}  # "Siedziba: kraj POLSKA, woj. ..." in an extract of the court register
    | {"pln", "zł", "eur", "usd", "gbp", "chf", "sek", "nok", "dkk", "czk", "huf", "uah"}
    | {"kb", "mb", "gb", "tb", "kbps", "mbps", "gbps", "hz", "khz", "mhz", "ghz", "kw", "kwh"}
    | {"km", "kg", "szt", "sztuk", "osób", "lat", "dni", "min", "zl", "ms"}
    | {"ty", "ciebie", "tobie", "tobą", "twój", "twoja", "twoje", "twojego", "twojej", "twojemu"}
    | {"twoim", "twoją", "twoich", "twoimi", "wasz", "wasza", "wasze", "waszego", "waszej"}
    | {"waszemu", "waszym", "waszą", "waszych", "waszymi"}
)
#: Words that follow a town on an invoice or a form line and are no part of it: "26-600 RADOM
#: NIP 123…", "30-001 Kraków Polska", "Kraków tel. 12 …".
_NOT_PART_OF_A_TOWN = frozenset(
    {"nip", "regon", "krs", "pesel", "bdo", "tel", "telefon", "fax", "mail", "email"}
    | {"e-mail", "www", "konto", "nr", "polska", "poland", "pl", "rp"}
)

#: The endings of a street after "z", "na", "przy" or "do": "Długiej", "Mickiewicza",
#: "Piłsudskiego", "Kościuszki", "Rynku", "Kwiatów". A product's name has none: "Windows".
_STREET_IN_AN_OBLIQUE_CASE = re.compile(r"(?:ej|a|ego|i|y|u|ów)$")
#: The endings of a town after "w": "Krakowie", "Gdańsku", "Łodzi", "Katowicach", "Zielonej Górze",
#: "Nowym Sączu". "Polsce" and "Teams" have none; countries in -ii or -ji are left out as well.
_TOWN_IN_THE_LOCATIVE = re.compile(r"(?:ie|u|i|y|ach|ej|ym|im|zakopanem)$")
_NOT_A_TOWN = frozenset(
    {"europie", "litwie", "łotwie", "ukrainie", "kanadzie", "chinach", "indiach", "czechach"}
    | {"stanach", "emiratach", "niemczech", "włoszech", "węgrzech"}
)

#: What an address may hold, in a character class: letters of any alphabet, as an address with a
#: French, German or Czech name in it has them, digits, "_" and ".%+-". Only Polish letters were
#: allowed once, and "françois.dupont@…" was masked from its "ç" on, with "franç" left in front.
_EMAIL_LOCAL = r"\w.%+\-"
_EMAIL_LABEL = r"[\w\-]+"
#: A top-level domain: letters only, of any alphabet.
_EMAIL_TLD = r"[^\W\d_]{2,}"
_EMAIL_AT = r"\s*[\[({]\s*(?i:at|małpa|malpa)\s*[\])}]\s*"
_EMAIL_DOT = r"(?:\.|\s*[\[({]\s*(?i:dot|kropka)\s*[\])}]\s*)"

#: An e-mail address with its "@" written out in brackets, and optionally its dots too.
OBFUSCATED_EMAIL_PATTERN = re.compile(
    rf"(?<![{_EMAIL_LOCAL}])[{_EMAIL_LOCAL}]+{_EMAIL_AT}"
    rf"{_EMAIL_LABEL}(?:{_EMAIL_DOT}{_EMAIL_LABEL})*{_EMAIL_DOT}{_EMAIL_TLD}"
)

#: Sites whose path starts with the handle of the person or the organisation the page belongs to.
_HANDLE_SITES = (
    r"github\.com|gitlab\.com|bitbucket\.org|codeberg\.org|behance\.net|dribbble\.com|kaggle\.com"
    r"|codepen\.io|dev\.to|huggingface\.co|instagram\.com|facebook\.com|fb\.com|twitter\.com"
    r"|x\.com|threads\.net|medium\.com|tiktok\.com|youtube\.com(?:/(?:c|user|channel))?"
)
#: A handle as it stands in a path. A full stop ends it unless more of the handle follows, so the
#: one that closes a sentence is left out.
_HANDLE = r"[\w%-]+(?:\.[\w%-]+)*"

#: A link to a person's page: a LinkedIn profile, a GitHub or GitLab account and anything under it,
#: a portfolio on GitHub Pages, a social media profile. The match ends with the handle.
PROFILE_LINK_PATTERN = re.compile(
    r"(?<![\w@./-])(?i:(?:https?://)?(?:"
    r"(?:(?:www|m|mobile|gist|[a-z]{2})\.)?"
    rf"(?:linkedin\.com/(?:in|pub)/|stackoverflow\.com/users/\d+/|leetcode\.com/u/"
    rf"|(?:{_HANDLE_SITES})/@?)(?P<handle>{_HANDLE})"
    r"|(?P<page>[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)\.(?:github|gitlab)\.io(?![\w-])))"
)

#: Paths on those sites that are the site's own pages rather than somebody's: github.com/features,
#: facebook.com/groups, youtube.com/watch, x.com/search.
_SITE_PAGES = frozenset(
    _words(
        """
        about accounts apps blog business challenges code codespaces collections competitions
        compose contact copilot customer-stories dashboard datasets designers discussions docs
        embed enterprise events explore features feed gaming groups hashtag help home i in intent
        issues jobs join learn login marketplace messages models new notifications organizations
        orgs p pages papers pen permalink.php photo photo.php playlist policies pricing profile.php
        projects pulls readme reel reels results search security settings share sharer sharer.php
        shorts shots signup site spaces sponsors stories story.php tag tags team topic topics
        trending tv users watch
        """
    )
)

#: An IPv6 address in any of its written forms, including the "::" abbreviation and the
#: IPv4-mapped tail. Validation is left to :func:`is_valid_ipv6`, which simply asks the standard
#: library, so the pattern only has to be generous enough to find candidates.
IPV6_PATTERN = re.compile(
    r"(?<![0-9A-Za-z:.])(?:[0-9A-Fa-f]{0,4}:){2,7}"
    r"(?:\d{1,3}(?:\.\d{1,3}){3}|[0-9A-Fa-f]{0,4})(?![0-9A-Za-z:.])"
)

#: English month names and their abbreviations, for dates in a CV or a form written in English.
_EN_MONTHS = (
    "january|february|march|april|may|june|july|august|september|october|november|december"
    "|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec"
)

#: A written date: 15.03.1985, 15-03-1985, 15/03/1985, 15 marca 1985, 1985-03-15, and in English
#: 15 March 1985 or March 15, 1985. Without the English forms, "date of birth: 15 March 1985" went
#: out whole.
_DATE_VALUE = (
    r"\d{1,2}[.\-/]\d{1,2}[.\-/]\d{4}"
    rf"|\d{{1,2}}\s+(?:{_MONTHS})\s+\d{{4}}"
    r"|\d{4}-\d{2}-\d{2}"
    rf"|\d{{1,2}}(?:st|nd|rd|th)?\s+(?i:{_EN_MONTHS})\.?,?\s+\d{{4}}"
    rf"|(?i:{_EN_MONTHS})\.?\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}"
)
#: A year of two digits after a month's name, "12 maja 85", from 1930 on: "urodziny 12 maja 18:00"
#: is an hour, and "urodziny 12 maja 40 osób" a count.
_SHORT_YEAR = (
    r"['\u2019]?[3-9]\d(?![\d:]|[.,]\d|[ ]?%"
    r"|[ ]+(?:os[óo]b|lat|z[łl]|go[śs]ci|dzieci|sztuk|minut|km|PLN)(?!\w))"
)
_ROMAN_MONTH = r"(?:XI{0,2}|IX|IV|VI{0,3}|I{1,3})"
#: A birth date is also written in capitals, "12 MARCA 1985", with the month in Roman numerals,
#: "12 III 1985", with a year of two digits, "12.03.85", or from the year, "1985/03/12". Such text
#: is a date only after its label: "10.12.24" is a version or a section as often.
_BIRTH_DATE_VALUE = (
    rf"{_DATE_VALUE}|\d{{1,2}}\s+(?i:{_MONTHS})\s+\d{{4}}"
    r"|\d{1,2}\.\s?\d{1,2}\.\s?(?:19|20)\d\d"
    rf"|\d{{1,2}}(?:-?go|\.)\s+(?i:{_MONTHS})\s+\d{{4}}"
    rf"|\d{{1,2}}[. ]\s?{_ROMAN_MONTH}[. ]\s?(?:\d{{4}}|{_SHORT_YEAR})"
    r"|(?:19|20)\d\d[./-]\d{1,2}[./-]\d{1,2}"
    r"|(?:0?[1-9]|[12]\d|3[01])(?P<between>[.\-/])(?:0?[1-9]|1[0-2])(?P=between)\d{2}"
    rf"|\d{{1,2}}\s+(?i:{_MONTHS})\s+{_SHORT_YEAR}"
)
#: Days in front of a date that lend them its year and mostly its month too: "12 i 14 maja 1985",
#: "12, 13 oraz 14.05.1985", "12 maja i 14 czerwca 1985", "12/13 maja 1985". They are one value
#: with that date: "12" as a value of its own would be masked as every 12 of the conversation.
_DAY = r"(?:[12]\d|3[01]|0?[1-9])(?!\d)"
_LENT_DAY = (
    rf"{_DAY}(?:-?go\b|(?:st|nd|rd|th)\b|\.(?=[ ]))?"
    rf"(?:[ ]+(?i:{_MONTHS}|{_EN_MONTHS})\b|\.(?:1[0-2]|0?[1-9])\b\.?)?"
)
_LENDING_DATE = (
    rf"{_DAY}(?:(?:-?go|\.)?\s+(?i:{_MONTHS})\s+"
    rf"|(?:st|nd|rd|th)?\s+(?i:{_EN_MONTHS})\.?,?\s+|\.\s?(?:0?[1-9]|1[0-2])\.\s?)(?:19|20)\d\d"
)
_DAYS_JOINED = r"(?:\s+(?i:i|oraz|lub|albo|and|or|und)\s+|[ ]?[/\u2013-][ ]?)"
_DAYS_OF_ONE_DATE = (
    rf"(?:{_LENT_DAY}(?:{_DAYS_JOINED}|,\s*)){{0,9}}{_LENT_DAY}{_DAYS_JOINED}{_LENDING_DATE}"
)
#: The same with a comma alone before the last day, "urodzeni 12, 14 maja 1985". Only after the
#: words for a birth: in "Sala 5, 14 maja 1985 urodził się Jan" the 5 is no day.
#: There too a month may be in Roman numerals, "12 V i 14 V 1985", the year of two digits, "12 i 14
#: maja 85", and the days the ends of a span, "między 12 a 14 maja 1985".
_BORN_DAY = rf"(?:{_DAY}[. ][ ]?{_ROMAN_MONTH}\b|{_LENT_DAY})"
_BORN_DATE = (
    rf"(?:{_LENDING_DATE}|{_DAY}[. ][ ]?{_ROMAN_MONTH}[. ][ ]?(?:19|20)\d\d"
    rf"|{_DAY}\s+(?i:{_MONTHS})\s+{_SHORT_YEAR})"
)
_LISTED_DAYS = (
    rf"(?:(?:{_BORN_DAY}(?:{_DAYS_JOINED}|,\s*)){{1,10}}|{_BORN_DAY}\s+(?i:a|do)\s+){_BORN_DATE}"
)
#: Words that introduce a birth date: "ur.", "urodzona", "data urodzenia:", "DOB", "geb.", and
#: the names code gives them, "birthday", "birth_date" or "dateOfBirth".
_BIRTH_LABEL = (
    r"(?i:\b(?:data[\s_]+urodzenia|urodzon[aey]?|urodz\.|ur\.|urodziny|date[\s_]+of[\s_]+birth"
    r"|dateofbirth|birth[\s_-]?(?:date|day)|born|dob|geburtsdatum|geboren|geb\.))"
)
#: The same as a sentence declines and a form widens them: "urodzonego", "urodziła się", "Data i
#: miejsce urodzenia", "data urodzenia pacjenta (dd.mm.rrrr):".
_BIRTH_WORDS = (
    rf"(?:{_BIRTH_LABEL}(?!\w)|(?i:\burodz(?:on(?:ego|emu|ym|ych|ymi|ej|ą)|eni)\b"
    r"|\b(?:si[ęe][ \t]+)?urodzi[łl](?:am|em|a|y|o)?\b(?:[ \t]+si[ęe]\b)?"
    r"|\b(?:dat[aęąy][ \t]+i[ \t]+miejsc[ea]m?|miejsc[ea][ \t]+i[ \t]+dat[aęąy]"
    r"|dat[ęąy]|dacie|dzie[ńn])"
    r"[ \t]+urodzenia|\bdata[ \t]+ur(?:\.|(?=[ \t]*[:=]))))"
)
#: Whose date it is and how to write it, before the colon.
_BIRTH_WHOSE = (
    r"(?:[ \t]+to(?=[ \t])|(?:[ \t]+(?!i\b|w\b|na\b)[a-ząćęłńóśźż]{3,20}){1,2}(?=[ \t]*[:(]))?"
    r"(?:[ \t]*\([^()\n]{1,30}\))?"
)
#: The place that may stand between the words and the date, "urodzony w Radomiu 12.03.1985", or
#: whose date it is, "urodzeni: Anna - 12.03.1985", on their line: in a table the line under "Data
#: urodzenia" starts with another column.
_BIRTH_PLACE = rf"(?:(?<![\n\t])(?:(?i:we?)[ ]+)?{_TOWN}[ ]*+(?:[,:-][ ]*+)?+)?"

#: The words above where they speak of more than one person, so of more than one date: "urodzeni
#: 12.03.1985 i 14.05.1987", "Daty urodzenia: ...".
_BIRTHS = re.compile(
    r"(?i:urodz(?:eni|one|onych|onymi?)\b|urodzi[łl][yi]\b|dat(?:y|ach|ami|om)?[ \t]+urodzenia)"
)
#: The year's abbreviation after a date, and a remark in brackets, "12.03.1985 r. (córka)".
_AFTER_DATE = r"(?:[ \t\u00a0]*(?i:r\.|(?:roku|r)\b))?(?:[ \t\u00a0]*\([^()\n]{1,30}\))?"
#: One more date in the list a birth date opens.
_NEXT_BIRTH_DATE = re.compile(
    rf"{_AFTER_DATE}(?:[ \t\u00a0]*(?P<comma>[,;&/])(?:[ \t\u00a0]*(?P<and>(?i:i|oraz|and|und)\b))?"
    r"|[ \t\u00a0]*(?:[ \t\u00a0]|\r?\n[ \t\u00a0]*)(?P<or>(?i:i|oraz|a[ ]+tak[żz]e|and|und)\b))"
    r"\s{1,4}(?i:(?:w[ ]+)?dni(?:u|ach)[ ]+|dnia[ ]+)?"
    rf"(?P<name>{_NAME_PART}(?:[ ]+{_NAME_PART})?[ ]*[:\u2013-]?[ ]+)?"
    rf"(?P<value>{_DAYS_OF_ONE_DATE}|{_BIRTH_DATE_VALUE})(?!\d)"
)
#: What may follow the last date of a list: its end, or where the people live. "ur. 12.03.1985
#: i 14.05.2024 zatrudniony" goes on with a date of something else.
_LIST_ENDS = re.compile(
    rf"{_AFTER_DATE}[ \t\u00a0]*(?:$|[\r\n,;.:)|\]\"']|(?i:i|oraz|and|und|zam)\b)"
)

#: A date in front of the words that say what day it was: "W dniu 12.03.1985 r. urodził się Jan",
#: "12 marca 1985 roku w Radomiu urodziła się Anna", "12.03.1985 (data urodzenia)". The verb is in
#: lowercase or all in capitals, since "Umowa z 12.03.2024 r. Urodziła się w Radomiu" is two
#: sentences, and no date of its own follows it: "umowa z 12.03.2024 urodził się 5.04.1985". A
#: count of births, "12.03.2024 urodziło się 15 dzieci", and an idea that was born are nobody's.
_SPACED = r"(?:[ \t\u00a0]+(?:\r?\n[ \t\u00a0]*)?|[ \t\u00a0]*\r?\n[ \t\u00a0]*)"
_BORN_AFTER = (
    r"(?:(?:si[ęe][ ]+)?urodzi[łl](?:[ao]|[ay]m|em|y|i)?(?:[ ]+si[ęe])?\b"
    r"|(?:SI[ĘE][ ]+)?URODZI[ŁL](?:[AO]|[AY]M|EM|Y|I)?(?:[ ]+SI[ĘE])?\b"
    r"|przy(?:szed[łl]|sz[łl][aoy])[ ]+na[ ]+[śs]wiat\b"
    r"|na[ ]+[śs]wiat[ ]+przy(?:szed[łl]|sz[łl][aoy])\b"
    r"|PRZY(?:SZED[ŁL]|SZ[ŁL][AOY])[ ]+NA[ ]+[ŚS]WIAT\b"
    r"|urodz(?:on[yae]|eni)[ ]+zosta(?:[łl][ao]?|li)\b"
    r"|zosta(?:[łl][ao]?|li)[ ]+urodz(?:on[yae]|eni)\b)"
)
_NOBODYS_BIRTH = (
    rf"(?!(?i:[ ]+si[ęe]\b)?{_SPACED}"
    rf"(?:(?i:pomys[łl]|projekt|ide[ai]|plan)\b"
    rf"|(?:(?i:we?)[ ]+{_NAME_PART},?[ ]+)?(?i:(?:w[ ]+)?dniu[ ]+|dnia[ ]+)?\d))"
)
_BIRTH_DATE_BEFORE = re.compile(
    r"(?P<day>(?i:\bw[ \u00a0]+dniu[ \u00a0]+))?(?<![\w./-])"
    rf"(?P<value>{_DAYS_OF_ONE_DATE}|{_BIRTH_DATE_VALUE})(?!\d)"
    r"(?:[ \t\u00a0]*(?i:r\.|(?:roku|rok|r)\b))?"
    r"(?:"
    rf"(?:,?{_SPACED}(?i:we?)[ ]+{_TOWN},?)?"
    # "W dniu 12.03.1985 r. Jan Nowak urodził się": the name stands between
    rf"(?:(?(day){_SPACED}{_NAME_PART}(?:[ ]+{_NAME_PART}){{0,2}}|(?!)))?"
    rf"{_SPACED}(?:[-\u2014][ ]+)?{_BORN_AFTER}{_NOBODYS_BIRTH}"
    r"|[ \t\u00a0]*(?:\(|[ ](?:to|jest|[-\u2013\u2014])[ ]+(?:jest[ ]+)?)"
    r"(?i:(?:jego|jej|ich)[ ]+)?(?i:dat[aą]|dzie[ńn]|dniem)[ ]+(?i:urodzenia|urodzin)\b"
    r"(?![ \t]*[:=]|[ \t]+\d)"
    r"|[ \t\u00a0]*\((?i:ur\.|urodz\.|born)\)"
    r")"
)
#: The same in English, "On 12 March 1985 Jan Nowak was born": who was born is a pronoun or has two
#: names at least, since "On 12 March 2024 Polanon was born" is a product's day.
_BORN_IN_ENGLISH = re.compile(
    rf"(?<![\w./-])(?P<value>{_DATE_VALUE})(?!\d),?[ ]+"
    rf"(?:(?i:he|she|I|they)"
    rf"|(?!(?:The|Our|Project|Team|Company)\b){_NAME_PART}(?:[ ]+{_NAME_PART}){{1,3}})"
    r"[ ]+(?:was|were)[ ]+born\b(?![ ]+(?:on|in)[ ]+\d)"
)

#: Registered IBAN length per country (ISO 13616 / the SWIFT IBAN registry). An IBAN is often
#: followed on the same line by a currency, a BIC or an amount ("PL61 ... 2874 PLN"), which the
#: pattern cannot tell from one more group, so the candidate is cut to its country's length
#: before the checksum is asked.
IBAN_LENGTHS: dict[str, int] = {
    "AD": 24, "AE": 23, "AL": 28, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22, "BH": 22,
    "BI": 27, "BR": 29, "BY": 28, "CH": 21, "CR": 22, "CY": 28, "CZ": 24, "DE": 22, "DJ": 27,
    "DK": 18, "DO": 28, "EE": 20, "EG": 29, "ES": 24, "FI": 18, "FK": 18, "FO": 18, "FR": 27,
    "GB": 22, "GE": 22, "GI": 23, "GL": 18, "GR": 27, "GT": 28, "HN": 28, "HR": 21, "HU": 28,
    "IE": 22, "IL": 23, "IQ": 23, "IS": 26, "IT": 27, "JO": 30, "KW": 30, "KZ": 20, "LB": 28,
    "LC": 32, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "LY": 25, "MC": 27, "MD": 24, "ME": 22,
    "MK": 19, "MN": 20, "MR": 27, "MT": 31, "MU": 30, "NI": 28, "NL": 18, "NO": 15, "OM": 23,
    "PK": 24, "PL": 28, "PS": 29, "PT": 25, "QA": 29, "RO": 24, "RS": 22, "RU": 33, "SA": 24,
    "SC": 31, "SD": 18, "SE": 24, "SI": 19, "SK": 24, "SM": 27, "SO": 23, "ST": 25, "SV": 28,
    "TL": 23, "TN": 24, "TR": 26, "UA": 29, "VA": 22, "VG": 24, "XK": 20, "YE": 30,
}  # fmt: skip

#: Three capitals that open an amount or a register number far more often than an ID card:
#: "PLN 100000" passes the ID card's mod-10 check one time in ten.
_NOT_AN_ID_SERIES = frozenset(
    {"PLN", "EUR", "USD", "GBP", "CHF", "CZK", "SEK", "NOK", "DKK", "HUF", "JPY", "CAD", "AUD"}
    | {"CNY", "UAH", "RUB", "RON", "BGN", "KRS", "NIP", "VAT"}
)

#: Symbols of Polish accounting and warehouse documents (faktura VAT, wydanie zewnętrzne,
#: zamówienie od klienta, ...). "FV 2024123" has a passport's shape and is not one.
_DOCUMENT_SERIES = frozenset(
    {"FV", "FA", "FS", "FZ", "FK", "FP", "PF", "PA", "KP", "KW", "WZ", "PZ", "RW", "PW", "MM"}
    | {"ZK", "ZD", "ZW", "ZO", "RK", "WB", "NK"}
)

#: What may stand between a label and its value: a word for a number, "to", or whose it is and a
#: colon, "PESEL klienta:". See _WHOSE.
_LABEL_END = (
    r"(?:[ \t]+to|(?:[ \t]+[a-ząćęłńóśźż]{3,20}){1,2}(?=[ \t]*:))?\.?"
    r"(?:[ \t]*\([^()\n]{1,30}\)(?=[ \t]*:))?\s*(?:(?:[-=]>|[:(-])\s*)?$"
)
#: Words that end right before an ID card number: "dowód osobisty nr", "seria i numer:", "dowodem
#: osobistym o numerze", "dow. os.".
_ID_CARD_LABEL = re.compile(
    r"(?i)(?:dow[oó]d\w*|dow\.(?:\s*os(?:ob)?\.)?|seri[aięy]\w*|identity\s+card|id\s+card)"
    r"(?:[\s:,]+(?:osobist\w*|seri[aięy]|(?:i|o)\s+(?:numer\w*|nr)|nr|no|number|numer\w*|to)\.?){0,4}"
    rf"{_LABEL_END}"
)
#: Words that end right before a passport number: "nr paszportu:", "passport no.".
_PASSPORT_LABEL = re.compile(
    r"(?i)(?:paszport\w*|passport)"
    r"(?:[\s:,]+(?:seri[aięy]|(?:i|o)\s+numer\w*|nr|no|numer\w*|number|to)\.?){0,3}"
    rf"{_LABEL_END}"
)
#: Words that end right before a product's code: "SKU AB1234567", "nr kat. AB1234567", "kod
#: produktu: AB1234567", "EAN 5901234123457". A passport or a card is never called so.
_PRODUCT_LABEL = re.compile(
    r"(?i)(?<!\w)(?:sku|ean(?:-?(?:8|13))?|gtin|upc|isbn|p/n|part\s+(?:no|number)\.?"
    r"|(?:nr|numer|kod)\.?\s+(?:kat\.|katalogow\w+|produktu|towaru|cz[ęe][śs]ci|artyku[łl]u)"
    r"|kod\s+kreskowy|symbol\s+(?:produktu|towaru))"
    r"(?:\s+(?:nr|numer|to))?\s*[:=#]?\s*\Z"
)
#: Words that end right before a PESEL: "PESEL:", "nr PESEL", "numer PESEL to", and the social
#: insurance number a translated form asks for, which in Poland is the PESEL.
_PESEL_LABEL = re.compile(
    r"(?i)(?:pesel\w*|(?:nr|numer\w*)\.?\s+ubezpieczenia(?:\s+społeczn\w*)?)"
    rf"(?:\s+(?:nr|numer))?{_LABEL_END}"
)
#: A KRS number after its label, with its leading zeros or without: "KRS nr 123456".
LABELLED_KRS = re.compile(
    r"(?i)\bKRS(?:\s*(?:pod\s+)?(?:nr|numer\w*|no|number)\.?|\s+to"
    r"|(?:\s+[a-ząćęłńóśźż]{3,20}){1,2}(?=\s*:))?[\s:=#-]*"
    r"(?P<value>\d{5,10})\b"
)
#: Words that end right before a KRS number: "KRS", "KRS nr", "wpisana do KRS pod numerem".
_KRS_LABEL = re.compile(r"(?i)\bKRS(?:\s*(?:pod\s+)?(?:nr|numer\w*|no|number)\.?|\s+to)?[\s:#-]*$")
#: Words that end right before a NIP: "NIP:", "nr NIP", "NIP UE". A label starts a word.
_NIP_LABEL = re.compile(rf"(?i)(?<![^\W\d_])nip(?:\s+(?:ue|nr|numer))?{_LABEL_END}")
#: Words that end right before a payment card's number: "numer karty kredytowej", "nr karty:",
#: "karta płatnicza nr", "card number".
_CARD_LABEL = re.compile(
    r"(?i)(?:(?:nr|numer\w*)\.?\s+kart\w*(?:\s+(?:kredytow|płatnicz|debetow)\w*)?"
    r"|kart[aą]\s+(?:kredytow|płatnicz|debetow)\w*(?:\s+(?:nr|numer))?"
    rf"|(?:credit\s+|debit\s+)?card\s+(?:no|number)){_LABEL_END}"
)
#: Phone labels: a nine-digit REGON-looking number after these is a phone (#8). A label starts a
#: word, so the "tel" that ends "hotel" is none.
_PHONE_LABEL = re.compile(
    r"(?i)(?<![^\W\d_])(?:tel(?:\.\s*kom\.?|\.)?|kom\.?|telefon\w*|komórk\w*|fax|phone)"
    r"\s*(?:[:-]\s*)?$"
)
#: How far back a label is looked for: one short phrase, never the previous sentence.
_LABEL_REACH = 40

#: Words that introduce a vehicle registration, in the inflected forms Polish actually uses:
#: "nr rej.", "o numerze rejestracyjnym", "tablica rejestracyjna:", optionally "... pojazdu".
_PLATE_LABEL = (
    r"(?:(?:nr|numer\w*)\.?\s*rej(?:\.|estracyjn\w*)?"
    r"|tablic\w*(?:\s+rejestracyjn\w*)?"
    r"|rejestracj\w*)"
    r"(?:\s+(?:pojazdu|samochodu|auta|motocykla|przyczepy))?"
    r"(?:\s+to(?=\s)|(?:\s+[a-ząćęłńóśźż]{3,20}){1,2}(?=\s*:))?"
)

#: A land register number in its electronic form, the slashes perhaps spaced: "WA1M/00012345/6".
_LAND_REGISTER_VALUE = r"[A-Za-z]{2}\d[A-Za-z]\s?/\s?\d{8}\s?/\s?\d"
#: Words that end right before a land register number: "KW", "nr KW:", "księga wieczysta nr",
#: "w księdze wieczystej KW o numerze".
_LAND_REGISTER_LABEL = (
    r"(?i:(?:\b(?:nr|numer)\.?\s+)?(?:\bKW\b|\bksi[ęe]g\w*\s+wieczyst\w*)"
    r"(?:\s+(?:KW|nr|numer\w*|o\s+numerze)\.?){0,4})\s*(?:[:-]\s*)?"
)

#: One parcel number: the parcel and its divisions, "123", "123/4" or "123/4/2". Not the start of
#: a date or an amount: "15.03.2024" after a list of parcels is no parcel.
_PARCEL_NUMBER = r"\d+(?:/\d+)*(?![\d/]|[.,]\d)"
#: What joins the numbers of a list, in capitals too: "12/3, 12/4 i 15/1", "12/3 ORAZ 12/4",
#: "między działkami 12/3 a 12/4".
_PARCEL_JOINT = r"\s*(?:[,;]|\b(?i:i|oraz|a)\b)\s*"
#: A list of parcel numbers, the word for a number perhaps said again: "12/3, 12/4 i 15/1",
#: "12/3, nr 12/4 i nr 15/1".
_PARCEL_LIST = rf"{_PARCEL_NUMBER}(?:{_PARCEL_JOINT}(?:(?i:nr)\.?\s*)?{_PARCEL_NUMBER})*"
#: A parcel number with a slash and a list of them, for where no word for a number stands.
_SLASHED_PARCEL = r"\d+/\d+(?:/\d+)*(?![\d/]|[.,]\d)"
_SLASHED_PARCEL_LIST = rf"{_SLASHED_PARCEL}(?:{_PARCEL_JOINT}{_SLASHED_PARCEL})*"
#: The word "działka" in every case and number, with or without its Polish letter: "działka",
#: "działki", "działkę", "działkami", and the two forms where no "k" follows the "ł", "działce"
#: (dative and locative, "na działce") and "działek" (genitive plural, "sprzedaż działek").
_PARCEL_NAME = r"dzia[łl](?:k\w*|ce|ek)"
#: The register a parcel's number is kept in, cut short as it is next to "dz.": "ew.", "ewid.",
#: "geod.".
_PARCEL_REGISTER_SHORT = r"(?:(?:ew(?:id)?|geod)\.\s*+)?"
#: The same written out too, next to "działka" or to the word for a number: "ewidencyjna",
#: "o numerze ewidencyjnym", "numer geodezyjny", "nr ew.".
_PARCEL_REGISTER = r"(?:ewidencyjn\w*|geodezyjn\w*|(?:ew(?:id)?|geod)\.)"
#: Words describing a parcel between its name and its number: "działka gruntu", "ewidencyjna",
#: "niezabudowana", "sąsiednia", "ew.".
_PARCEL_KIND = (
    r"(?:\s+(?:gruntu|gruntow\w*|budowlan\w*|roln\w*|le[śs]n\w*|(?:nie)?zabudowan\w*"
    r"|(?:nie)?uzbrojon\w*|drogow\w*|inwestycyjn\w*|us[łl]ugow\w*|przemys[łl]ow\w*"
    r"|rekreacyjn\w*|letniskow\w*|siedliskow\w*|ogrodow\w*|gminn\w*|wydzielon\w*"
    rf"|s[ąa]siedni\w*|przyleg[łl]\w*|{_PARCEL_REGISTER}))*"
)
#: Words that end right before a parcel's number, after a colon or a bracket too: "nr", "numer",
#: "o numerze", "oznaczona numerem", "oznaczona w ewidencji gruntów numerem", "ozn. nr", "(nr",
#: and the register after them: "o numerze ewidencyjnym", "nr ew.", "nr geod.".
_PARCEL_NUMBER_WORD = (
    r"(?:\s*:)?\s+\(?(?:o\s+)?(?:"
    r"(?:oznaczon\w*(?:\s+w\s+ewidencji\s+grunt[óo]w(?:\s+i\s+budynk[óo]w)?)?\s+|ozn\.\s*)?"
    rf"(?:nr|numer\w*)\.?(?:\s+{_PARCEL_REGISTER})?"
    r"|ozn\.)"
)
#: A parcel's number after the word "działka" and the word for a number, or right after
#: "działka" or its colon when the number has a slash: "działka nr 123", "działki ewidencyjne nr
#: 12/3, 12/4", "na działce 123/4", "na działkach 12/3 i 12/4", "Działka: 123/4". The word alone
#: is also a share or a field of work, so a bare number after it, often its area ("działka 1200
#: m2") or a count ("z działek 12 sprzedano"), is no parcel's. See _locate_parcels for the numbers
#: with a slash that are none either.
_PARCEL_AFTER_NAME = (
    rf"(?i:\b{_PARCEL_NAME}{_PARCEL_KIND})"
    rf"(?:(?i:{_PARCEL_NUMBER_WORD})\s*(?::\s*)?(?P<value>{_PARCEL_LIST})"
    rf"|(?:\s*:\s*|\s+)(?P<slashed>{_SLASHED_PARCEL_LIST}))"
)
#: The abbreviation and the reversed order: "dz. nr 123/4", "dz. ew. 12/3", "dz. nr ewid. 123/4",
#: "dz nr 123/4", where the missing dot needs the "nr", "nr działki 45/6", "numery działek 45/6 i
#: 45/7", "numer ewidencyjny działki: 245".
_PARCEL_AFTER_ABBREVIATION = (
    r"(?i:"
    rf"\bdz\.\s*+{_PARCEL_REGISTER_SHORT}(?:(?:o\s+)?nr\.?\s*+)?{_PARCEL_REGISTER_SHORT}"
    rf"|\bdz\s+{_PARCEL_REGISTER_SHORT}nr\.?\s*+{_PARCEL_REGISTER_SHORT}"
    rf"|\b(?:nr|numer\w*)\.?(?:\s+{_PARCEL_REGISTER})?\s+{_PARCEL_NAME}{_PARCEL_KIND}\s*+"
    r")"
    rf":?\s*(?P<value>{_PARCEL_LIST})"
)
#: A parcel's full identifier from the land and building register: the TERYT code of the
#: municipality, the precinct's number, an optional map sheet and the parcel's number:
#: "146501_8.0101.123/4", "146501_8.0101.AR_12.123/4".
_PARCEL_IDENTIFIER = r"(?<![\w.])\d{6}_\d\.\d{4}(?:\.AR_\d+)?\.\d+(?:/\d+)*(?![\w/])"

#: A case's number and year: "1234/25", "12/2024". Not the start of a date or of a longer number.
_CASE_TAIL = r"\d{1,6}/\d{2}(?:\d{2})?(?![\d/]|[.,]\d)"
#: A repertory's symbol: "C", "Ca", "AKa", "GNc", "Nc-e", "Km", and an administrative court's
#: seat after a slash: "SA/Wa".
_CASE_REPERTORY = r"[A-Z][A-Za-z]{0,4}(?:-[a-z]{1,3})?(?:/[A-Z][a-z]{1,2})?\.?"
#: A court case number: the department's Roman numeral, the repertory and the number with its
#: year: "I C 1234/25", "II AKa 12/24", "XII GC 456/2024", "I Nc-e 1234/25", "II SA/Wa 123/23".
#: The numeral is what tells it from an abbreviation followed by a fraction.
_COURT_CASE = rf"\b[IVX]{{1,5}}\s+{_CASE_REPERTORY}\s*{_CASE_TAIL}"
#: A prosecutor's case number, with the office, its department, the repertory and number.year:
#: "PR 1 Ds. 1234.2024", "PO V Ds 12.2023".
_PROSECUTOR_CASE = (
    r"\bP[ORK]\s+(?:\d{1,2}|[IVX]{1,5})\s+[A-Z][A-Za-z]{0,3}\.?\s*\d{1,6}\.\d{4}(?!\d|[.,]\d)"
)
#: Words that end right before a case number: "sygn. akt", "sygnatura akt:", "syg.", "pod
#: sygnaturą", "nr akt".
_CASE_LABEL = (
    r"(?i:\bsyg(?:n|natur\w*)?\.?(?:\s+akt)?(?:\s+(?:sprawy|post[ęe]powania))?"
    r"(?:\s+(?:nr|numer))?|\bnr\s+akt)\.?\s*(?:[:-]\s*)?"
)
#: After its label a case number needs no Roman numeral: a bailiff's "Km 123/24", a
#: Constitutional Tribunal's "K 12/23", an electronic writ's "Nc-e 1234/25".
_LABELLED_CASE = rf"(?:[IVX]{{1,5}}\s+)?{_CASE_REPERTORY}\s*{_CASE_TAIL}"
#: A bailiff's registers, as the Minister of Justice's regulation on bailiffs' offices names
#: them: "Km" for most cases, "Kmp" for recurring payments such as maintenance, "Kms" for court
#: fees, "GKm" for titles from commercial courts, "Kmn" for acts other than enforcement, and
#: "Kmo", the journal of the other letters. The letters after the first are written in either
#: case: "KM", "KmP", "GKM".
_BAILIFF_REPERTORY = r"(?:K[Mm][PpSsNnOo]?|G[Kk][Mm])"
#: A bailiff's case number needs no label: its register tells it, "egzekucję w sprawie Km
#: 1532/23", "sprawa egzekucyjna KM 1532/23", "Kmp 12/20". The register starts with a capital,
#: since "km" is a kilometre, and stands on the number's line. A number right before it makes it
#: a unit: "150 KM" is a car's power and "15 Km" a distance, so "150 KM 03/2021" is a power and
#: the month a car was registered. The end of a line is no number's end: a letter's date may
#: stand on the line above its case number.
_BAILIFF_CASE = rf"\b(?<!\d[ \t\u00a0]){_BAILIFF_REPERTORY}\.?[ \t\u00a0]*{_CASE_TAIL}"
#: Words that end right before a bailiff's case number written in lowercase, as a chat writes
#: it: "sygn. km 1532/23", "w sprawie km 1532/23", "sprawa egzekucyjna nr kmp 12/20", "egzekucja
#: km 1532/23", "komornik km 1532/23". Without them "km 12/24" is a kilometre.
_BAILIFF_LABEL = (
    rf"(?:{_CASE_LABEL}|(?i:\b(?:spraw(?:ie|ach|om|[ayęeą])?|egzekuc\w*|komorni(?:k|cz)\w*)\b"
    r"(?:\s+(?:egzekucyjn\w*|komornicz\w*))?(?:\s+(?:nr|numer)\b\.?)?)\s*(?:[:-]\s*)?)"
)
_LABELLED_BAILIFF_CASE = (
    rf"{_BAILIFF_LABEL}(?P<value>(?i:{_BAILIFF_REPERTORY})\.?[ \t\u00a0]*{_CASE_TAIL})"
)
#: A notarial deed's number in the notary's repertory A: "Repertorium A nr 1234/2024", "Rep. A
#: 1234/2024".
_NOTARIAL_DEED = (
    r"(?i:\brep(?:ertorium)?\.?\s*A)\s*(?:(?:(?i:nr|numer)\.?|\.)\s*)?(?P<value>\d{1,6}/\d{4})"
)

#: A degree to the third decimal or finer, a point to a hundred metres or closer: a house. A
#: sign, the typographic minus too, may stand before it, and a degree sign after it.
_DECIMAL_DEGREE = r"[-+\u2212]?\d{1,3}\.\d{3,15}(?:\s?[°º˚])?"
#: The same with a Polish decimal comma, taken after a label only: "50,0413 21,9990" is also two
#: amounts.
_DECIMAL_DEGREE_ANY = r"[-+\u2212]?\d{1,3}[.,]\d{3,15}(?:\s?[°º˚])?"
#: Degrees, minutes and seconds, "50°02'28.7\"", or degrees and decimal minutes, "50°02.478'", as
#: a GPS receiver shows them, each a point to a few dozen metres. Degrees and minutes alone,
#: "50°02'", are a point to two kilometres, no closer than its town.
_ARC = (
    r"\d{1,3}\s?[°º˚]\s?\d{1,2}"
    r"(?:\s?['\u2032\u2019]\s?\d{1,2}(?:[.,]\d{1,6})?\s?(?:[\"\u2033\u201d]|''|\u2032\u2032)"
    r"|[.,]\d{1,6}\s?['\u2032\u2019])"
)


def _with_hemisphere(name: str, angle: str) -> str:
    """Return a pattern for one coordinate, with its hemisphere's letter before or after it."""
    return (
        rf"(?:(?<![^\W\d_])(?P<{name}_before>[NSEW])\s?)?(?P<{name}>{angle})"
        rf"(?:\s?(?P<{name}_after>[NSEW])(?![^\W\d_]))?"
    )


#: A latitude and a longitude in decimal degrees: "50.0413, 21.9990", "50.0413N 21.9990E",
#: "-33.8688, 151.2093". See _locate_coordinates.
COORDINATE_PAIR_PATTERN = re.compile(
    r"(?<![\w.+\u2212-])"
    + _with_hemisphere("lat", _DECIMAL_DEGREE)
    + r"(?P<sep>\s?[,;]\s?|[ \t]{1,3})"
    + _with_hemisphere("lon", _DECIMAL_DEGREE)
    + r"(?![\w°º˚]|[.,]\d)"
)
#: The same in degrees, minutes and seconds: "50°02'28.7\"N 21°59'56.4\"E", "N 50°02.478'
#: E 021°59.940'".
ARC_COORDINATE_PAIR_PATTERN = re.compile(
    r"(?<![\w.,])"
    + _with_hemisphere("lat", _ARC)
    + r"\s?[,;]?\s{0,3}"
    + _with_hemisphere("lon", _ARC)
    + r"(?![\w]|[.,]\d)"
)
#: Words that end right before a point's coordinates: "GPS:", "współrzędne geograficzne",
#: "lokalizacja (WGS84):", "lat/lng". "lat" alone is the Polish for "years": "67 lat".
#: The repeats are possessive and few: read in two ways each, "gps(geograficzn1" written 22 times
#: took 5 s, twice as long with every further one. Letters only follow "geograficzn", so a number
#: glued to the label is still read.
_COORDINATES_LABEL = (
    r"(?i:\b(?:gps|wsp[óo][łl]rz[ęe]dn\w*|koordynat\w*|lokalizacj\w*"
    r"|lat\s*[/,]\s*(?:lng|lon|long)|coordinates|coords)\b"
    r"(?:\s*\(?(?:gps|wgs\s?-?84|geograficzn[^\W\d]*+|geogr\.)\)?){0,6}+)"
    r"\s*+(?:(?:[:=]|-(?!\d))\s*+)?(?:[(\[]\s*+)?"
)
#: After its label a pair may take a Polish decimal comma, and only a space between its numbers:
#: "współrzędne: 50,0413 21,9990".
LABELLED_COORDINATES_PATTERN = re.compile(
    _COORDINATES_LABEL
    + r"(?P<value>"
    + _with_hemisphere("lat", _DECIMAL_DEGREE_ANY)
    + r"(?P<sep>\s?[,;/]\s?|\s{1,3})"
    + _with_hemisphere("lon", _DECIMAL_DEGREE_ANY)
    + r")(?![\w°º˚]|[.,]\d)"
)
#: The key of a latitude or a longitude, as JSON, a query string or a sentence names it: "lat",
#: "latitude", "szerokość geograficzna"; "lng", "lon", "longitude", "długość geograficzna". Alone,
#: "szerokość" and "długość" are a width and a length.
_COORDINATE_KEY = (
    r"(?<![^\W\d_])(?:latitude|lat|longitude|long|lng|lon)(?![^\W\d_])"
    r"|\bszeroko\w*\s+geogr(?:aficzn\w*|\.)|\bd[łl]ugo\w*\s+geogr(?:aficzn\w*|\.)"
)
#: A latitude and a longitude under keys of their own, in either order: "lat": 50.0413, "lng":
#: 21.9990, as a smart home's or a weather service's JSON gives a place.
KEYED_COORDINATES_PATTERN = re.compile(
    rf"(?i:(?P<first_key>{_COORDINATE_KEY}))[\"']?\s*(?:[:=]\s*)?[\"']?"
    r"(?P<first>[-+\u2212]?\d{1,3}[.,]\d{3,15})(?!\d)[\"']?\s*(?:[,;&]\s*)?[\"']?"
    rf"(?i:(?P<second_key>{_COORDINATE_KEY}))[\"']?\s*(?:[:=]\s*)?[\"']?"
    r"(?P<second>[-+\u2212]?\d{1,3}[.,]\d{3,15})(?![\w]|[.,]\d)"
)
#: Coordinates in a map's link: "maps?q=50.0413,21.9990", "@50.0413,21.9990,17z",
#: "!3d50.0413!4d21.9990", "?mlat=50.0413&mlon=21.9990", "#map=17/50.0413/21.9990".
MAP_LINK_COORDINATES_PATTERN = re.compile(
    r"(?:@|[?&;][\w.-]{1,20}=(?:loc:)?|!3d|#map=\d{1,2}/)"
    r"(?P<value>(?P<lat>[-+]?\d{1,3}\.\d{3,15})"
    r"(?:,|%2C|!4d|/|~|&(?:amp;)?mlon=)(?:\+|%20)?"
    r"(?P<lon>[-+]?\d{1,3}\.\d{3,15}))(?![\d.])"
)

#: A KSeF invoice number: the seller's NIP, the day KSeF took the invoice in, twelve hexadecimal
#: characters and two of a checksum, "5260000005-20250626-0A1B2C3D4E5F-F9".
_KSEF_VALUE = r"\d{10}-20\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])-(?i:[0-9A-F]{12}-[0-9A-F]{2})"
#: Words that end right before a KSeF number: "KSeF", "numer KSeF:", "nr KSeF faktury".
_KSEF_LABEL = r"(?i:\bKSeF\b(?:\s+(?:nr|numer\w*|no|number|id|faktury))*\.?)\s*(?:[:#-]\s*)?"

#: Letters of a department's symbol, the Polish ones included.
_UPPER = "A-ZĄĆĘŁŃÓŚŹŻ"
_LETTER = "A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż"
#: One part of a department's symbol: "GK", "OR", "GKiN", "WK-II", "B-ZP", "KDIB1-3".
_DEPARTMENT_PART = rf"[{_UPPER}][{_LETTER}0-9]{{0,9}}(?:-[{_LETTER}0-9]{{1,10}}){{0,3}}"
#: The symbol of an office's department, with a tax office's code in front, "1471-SPV", or the
#: symbols of the units above it, "WSO.ZP".
_DEPARTMENT = rf"(?:\d{{4}}-)?{_DEPARTMENT_PART}(?:\.{_DEPARTMENT_PART}){{0,2}}"
#: What may follow the year: the number of the letter in the case and the initials of the clerk
#: who handles it, ".1.AB", ".MKo", which start with a capital, so a file's ".pdf" stays. A number
#: that goes on is no reference: "PL61.1090.1014.2024.0712" is an account.
_CASE_REFERENCE_END = rf"(?:\.\d{{1,3}})?(?:\.[{_UPPER}][{_LETTER}]{{0,3}})?(?![^\W_]|/|[.-]\d)"
#: An office's case reference (znak sprawy) in the shape the uniform filing plan (JRWA) gives
#: it: the department's symbol, the class of the matter, of three or four digits, the case's
#: number in that class and the year, "GK.6730.123.2024.AB", "OR.0012.3.2024", "ZP.271.1.2024".
#: A file's name may glue it to a word with "_": "Decyzja_GK.6730.123.2024.pdf".
_CASE_REFERENCE = (
    rf"(?<![^\W_])(?<![.-]){_DEPARTMENT}\.\d{{3,4}}\.\d{{1,6}}\.(?:19|20)\d\d{_CASE_REFERENCE_END}"
)
#: Words that end right before a case reference: "znak sprawy:", "nasz znak:", "wasz znak", "o
#: znaku", "znak pisma".
_CASE_REFERENCE_LABEL = (
    r"(?i:\b(?:(?:nasz|wasz|pana|pani|państwa)\s+)?znak(?:u|iem)?"
    r"(?:\s+(?:sprawy|pisma|akt))?)\s*(?:[:-]\s*)?"
)
#: After its label a case reference may be in lowercase, its initials too, lack its department's
#: symbol or end in a year of two digits: "znak: gk.6730.123.2024.ab", "znak sprawy: 6730.123.24".
_LABELLED_CASE_REFERENCE = (
    rf"(?i:(?:{_DEPARTMENT}\.\d{{2,4}}|\d{{3,4}})\.\d{{1,6}}\.(?:19|20)?\d\d{_CASE_REFERENCE_END})"
)


def _boxed(digits: int) -> str:
    """Return a pattern for `digits` digits written one per box, as text extraction spaces them.

    Neither neighbour may be another spaced digit, so a longer boxed number is not read in parts.
    """
    return rf"(?<!\d)(?<!\d )\d(?: \d){{{digits - 1}}}(?! ?\d)"


#: The area codes of Polish landlines and the first two digits of Polish mobiles.
_AREA_CODE = r"(?:1[2-8]|2[2-59]|3[2-4]|4[1-46]|5[24-689]|6[1-35-8]|7[14-7]|8[1-79]|9[145])"
_MOBILE_PREFIX = r"(?:45|5[0137]|6[069]|7[2389]|88)"
#: "nr" between the letters and the digits of a document's number: "serii ABC nr 123456", "seria
#: ABC, numer: 123456".
_SERIES_NR = r"(?:\s?,)?\s{1,3}(?i:nr|numer|(?:i|o)\s{1,3}numer\w{0,3})\.?\s{0,3}:?\s{0,3}"

# ---------- regex guard ----------

#: One detection rule: entity type, pattern, and an optional checksum validator.
Rule = tuple[str, re.Pattern[str], Callable[[str], bool] | None]

#: Finds where in a match the identifier really is, if anywhere: given the text and a candidate,
#: returns the extents to mask. For rules whose answer is more than yes or no on the matched text.
Locator = Callable[[str, re.Match[str]], list[tuple[int, int]]]


def _where(needed: Needed | str, pattern: re.Pattern[str]) -> re.Pattern[str]:
    """Return the pattern of a rule, tried only on texts that hold what every match of it does.

    A shape starts with a digit, a dot or a slash, which :mod:`re` looks for without trying the
    rest: the rule itself, with its lookbehind or its label first, takes ten times as long.
    """
    _LOOKED_FOR_FIRST[pattern] = re.compile(needed) if isinstance(needed, str) else needed
    return pattern


#: Pieces of the words before a birth date, one of which all of :data:`_BIRTH_WORDS` hold. "DOB" is
#: also how "dobrze" starts, and "data ur:" holds none of the others.
_ANY_BIRTH: tuple[str | re.Pattern[str], ...] = (
    *("urodz", "ur.", "birth", "born", "gebur", "gebor", "geb."),
    re.compile(r"dob(?!\w)"),
    re.compile(r"data[\s_]+ur"),
)
#: "lat/lng:" before a pair of coordinates, in lowercase.
_LATITUDE_AND_LONGITUDE = re.compile(r"lat\s*[/,]")
PATTERNS: list[Rule] = [
    ("PESEL", _where(r"\d{11}", re.compile(r"(?<!\d)\d{11}(?!\d)")), is_valid_pesel),
    # In groups, as the birth date and the serial number, one digit per box, 3-3-3-2 or split
    # anywhere else by a space or a dash: only after a PESEL label, because a date-prefixed order
    # number ("202410-00106") has that shape and passes the checksum one time in ten. See
    # _LOCATORS. Neither neighbour may be another grouped digit, so a longer number is no PESEL.
    (
        "PESEL",
        _where(
            r"\d(?<!\d\d)(?=\d{0,9}[ -])(?:[ -]?\d){10}(?![ -]?\d)",
            re.compile(r"(?<!\d)(?<!\d[ -])(?=\d{1,10}[ -])\d(?:[ -]?\d){10}(?![ -]?\d)"),
        ),
        None,
    ),
    # Without the zeros in front, as a spreadsheet or a program that read it as a number leaves it.
    ("PESEL", _where(r"\d{8}", re.compile(r"(?<!\d)[1-9]\d{7,9}(?!\d)")), None),
    (
        "NIP",
        _where(
            r"\d(?<!\d\d)\d\d[- ]?(?:\d{3}[- ]?\d\d[- ]?\d\d|\d\d[- ]?\d\d[- ]?\d{3})(?!\d)",
            re.compile(
                r"(?<!\d)(?:PL)?\d{3}[- ]?\d{3}[- ]?\d{2}[- ]?\d{2}(?!\d)"
                r"|(?<!\d)\d{3}[- ]?\d{2}[- ]?\d{2}[- ]?\d{3}(?!\d)"
            ),
        ),
        is_valid_nip,
    ),
    ("NIP", _where(r"\d(?: \d){9}", re.compile(_boxed(10))), is_valid_nip),
    ("REGON", _where(r"\d{9}", re.compile(r"(?<!\d)\d{9}(?:\d{5})?(?!\d)")), is_valid_regon),
    # A branch REGON written as the company's nine digits and the five-digit branch code apart.
    # A separate rule, so a nine-digit REGON followed by some other number is still found.
    (
        "REGON",
        _where(r"\d{9}[ -]\d{5}", re.compile(r"(?<!\d)\d{9}[ -]\d{5}(?!\d)")),
        is_valid_regon,
    ),
    # No public checksum, so the label is what makes the match trustworthy. A KRS number is also
    # written without its leading zeros.
    # "KRS 0000123456", "KRS nr 123456", "wpisana do KRS pod numerem 0000123456", "KRS No. 123456".
    (
        "KRS",
        _where(("krs",), LABELLED_KRS),
        None,
    ),
    # A lowercase ID card is only taken written together, "abc412345": with a space, a short
    # Polish word and a six-figure number ("dla 120000 osób") would pass the check one time in ten.
    # A file's name glues one to a word with "_", "skan_ABC412345.pdf". A dash or "nr" between the
    # letters and the digits counts only after a label: "serii ABC nr 123456", "ABC-123456".
    (
        "PL_ID",
        _where(
            r"\d{3} ?\d{3}(?!\d)",
            re.compile(
                rf"(?<![^\W_])(?:[A-Z]{{3}}(?: ?|[-/]|{_SERIES_NR})\d{{3}} ?\d{{3}}(?![A-Z\d])"
                r"|[a-z]{3}\d{6}(?![^\W_]))"
            ),
        ),
        None,
    ),  # see _LOCATORS
    (
        "PL_PASSPORT",
        _where(
            r"\d{7}\b",
            re.compile(rf"\b(?:[A-Z]{{2}}(?: ?|-|{_SERIES_NR})|[a-z]{{2}})\d{{7}}\b"),
        ),
        None,
    ),  # see _LOCATORS
    # A driving licence number has a different shape in every country, "01234/15/1234" in Poland,
    # so only its label makes a run of letters and digits one, and so does the label of a
    # tachograph's driver card. It must hold a digit: "prawo jazdy kategorii B" or "prawo jazdy:
    # tak" names no number. Between the label and the number may stand the categories ("kat.
    # B"), a remark in brackets ("(jeśli dotyczy)"), a colon, a dash or an opening bracket.
    (
        "DRIVING_LICENCE",
        _where(
            ("jazdy", "driv", "kierowcy"),
            re.compile(
                r"(?i:\b(?:praw(?:o|a|em)\s+jazdy|driv(?:ing|er'?s|er\u2019s)\s+licen[cs]e"
                r"|kart(?:a|y|ę|ą|cie)\s+kierowcy)"
                r"(?:\s+kat(?:\.|egorii)\s*[A-Z][A-Z0-9+]{0,4}(?:\s{0,3},\s{0,3}[A-Z][A-Z0-9+]{0,4}){0,16})?"
                r"(?:\s+(?:nr|numer|no|number))?\.?)"
                r"(?:\s*\([^()\n]{1,30}\))?\s*(?:[:#(\u2013\u2014-]\s*)?"
                r"(?P<value>(?=[A-Za-z0-9/-]*\d)[A-Za-z0-9][A-Za-z0-9/-]{3,18}[A-Za-z0-9])(?![\w/-])"
            ),
        ),
        None,
    ),
    (
        "IBAN",
        _where(
            r"\d\d(?:(?<=[^\W\d_]{2}\d\d)(?:[ -]|\r?\n)?[^\W_]{4}|(?:[ -]?\d{4}){6})",
            re.compile(
                # Groups apart by a space, or by a hyphen as some banks and Word's dashes write
                # them, or wrapped onto the next line, as a narrow column in a PDF or an e-mail
                # does. A file's name glues an account to a word with "_". Polish ones hold digits
                # alone, so one ends where they do, whatever is glued on: "PL57...678zł".
                r"(?<![^\W_])(?i:PL)\d{2}(?:(?:[ -]|\r?\n)?\d{4}){6}(?!\d)"
                r"|(?<![^\W_])(?i:[A-Z]{2}\d{2}(?:(?:[ -]|\r?\n)?[A-Z0-9]{4}){2,7}"
                r"(?:(?:[ -]|\r?\n)?[A-Z0-9]{1,4})?)(?![^\W_])"
                r"|(?<![^\W_])\d{2}(?:[ -]?\d{4}){6}(?!\d)"
            ),
        ),
        None,
    ),  # see _LOCATORS
    ("IBAN", _where(r"\d(?: \d){25}", re.compile(_boxed(26))), None),
    # Every run of digit groups with the twelve digits the shortest card has after its label; the
    # locator picks out what is shaped like a card inside it. A table has a short number in every
    # cell, and the locator took a tenth of its time to turn each down.
    (
        "CREDIT_CARD",
        _where(
            r"\d(?:[ -]?\d){11}",
            re.compile(r"(?<!\d)(?=\d(?:[ -]?\d){11})\d+(?:[ -]\d+)*"),
        ),
        None,
    ),
    # The lookbehind starts a match only where a run of address characters starts. Without it a
    # long run with no "@" — a hex dump, a base64 blob — was rescanned from every position.
    # Letters of any alphabet are allowed in the local part and in every domain label (#7).
    (
        "EMAIL",
        _where(
            ("@",),
            re.compile(rf"(?<![{_EMAIL_LOCAL}])[{_EMAIL_LOCAL}]+@[\w.\-]+\.{_EMAIL_TLD}"),
        ),
        None,
    ),
    # An address written to slip past harvesters: "jan.kowalski [at] example.com", "(małpa)",
    # "[dot]". Only the bracketed forms: a bare "at" between two words is ordinary English.
    ("EMAIL", _where(r"[\[({]\s*(?i:at|małpa|malpa)\s*[\])}]", OBFUSCATED_EMAIL_PATTERN), None),
    # A link to a person's own page: LinkedIn puts the name in it, and a GitHub login reappears in
    # every repository and in the user's pages. Only the part up to the handle is masked, so
    # "<LINK_1>/weather-app" still tells the model which project it is. See _LOCATORS.
    (
        "LINK",
        _where((".com/", ".org/", ".net/", ".to/", ".co/", ".io"), PROFILE_LINK_PATTERN),
        None,
    ),
    (
        "PHONE",
        _where(
            r"\d\d[ -]?\d{2,3}[ -]?\d\d",
            re.compile(
                r"\(\d{2,3}\)[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}(?!\d)"
                # "0048" is how a Polish number is dialled from abroad; bare "48" is also used
                # in SMS gateway output and CRM exports (#6). The lookbehind avoids taking a
                # time's ":48".
                r"|(?<!\d)(?:\+48[ -]?|0048[ -]?|(?<!\d:)48[ -]?(?=[1-9]))?"
                r"(?:\d{3}[ -]?\d{3}[ -]?\d{3}|\d{2}[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}"
                r"|\d{2}[ -]?\d{7})(?!\d)"
            ),
        ),
        None,
    ),
    # Grouped as only a phone is, with no label: "22/123-45-67", "022 123 45 67", "601.234.567".
    # Dots group the thousands of an amount too, so with them the number must start as a mobile's.
    (
        "PHONE",
        _where(
            r"\d(?:(?:/ ?|[ -])\d{3}[ -]?\d\d[ -]?\d\d(?![\d/-])|\.\d{3}\.\d{3})",
            re.compile(
                rf"(?<![\w.,/-])(?:0?{_AREA_CODE}/ ?|0{_AREA_CODE}[ -])"
                r"\d{3}[ -]?\d{2}[ -]?\d{2}(?![\d/-])"
                rf"|(?<![\w.,/-]){_MOBILE_PREFIX}\d\.\d{{3}}\.\d{{3}}(?![\d/-]|[.,]\d)"
            ),
        ),
        None,
    ),
    ("POSTAL_CODE", re.compile(rf"\b\d{{2}}-\d{{3}}\b{_NOT_A_RANGE}"), None),
    # Glued to a word with "_" too, "log_10.1.2.3.txt", but not a version, "1.2.3.4rc1".
    (
        "IP_ADDRESS",
        _where(
            r"\d\.\d{1,3}\.\d{1,3}\.\d",
            re.compile(
                r"(?<![^\W_])(?:\d{1,3}\.){3}\d{1,3}(?!\d|(?i:a|b|c|rc|alpha|beta|dev|post)\d*(?![^\W_]))"
            ),
        ),
        None,
    ),  # see _LOCATORS
    ("IP_ADDRESS", IPV6_PATTERN, None),  # see _LOCATORS
    ("MAC_ADDRESS", re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b"), None),
    # Cisco's dotted notation, the default in "show mac address-table" output. Digits alone in
    # that shape are a build or version number ("2024.1015.0001") far more often than a MAC.
    (
        "MAC_ADDRESS",
        _where(
            r"\.[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}",
            re.compile(r"(?<![\w.])[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}(?!\.?\w)"),
        ),
        lambda value: any(c.isalpha() for c in value),
    ),
    ("ADDRESS", ADDRESS_PATTERN, None),
    ("ADDRESS", ADDRESS_IN_LOWERCASE_PATTERN, None),
    ("ADDRESS", ADDRESS_BEFORE_POSTCODE_PATTERN, None),
    (
        "ADDRESS",
        _where(
            ("adres", "siedziba", "zam.", "zamieszka", "zameldowan", "mieszka"),
            ADDRESS_AFTER_LABEL_PATTERN,
        ),
        None,
    ),
    ("ADDRESS", ADDRESS_BEFORE_TOWN_PATTERN, None),
    ("ADDRESS", _where(("ulica", "street"), ADDRESS_STREET_FIELD_PATTERN), None),
    (
        "ADDRESS",
        _where(
            (
                *("domu", "budynku", "lokalu", "mieszkania"),
                *("house", "building", "flat", "apartment"),
            ),
            ADDRESS_NUMBER_FIELD_PATTERN,
        ),
        None,
    ),
    ("LOCATION", TOWN_AFTER_POSTCODE_PATTERN, None),
    (
        "LOCATION",
        _where(("miejscowo", "miasto", "miejsce", "city", "town", "place"), TOWN_FIELD_PATTERN),
        None,
    ),
    (
        "LOCATION",
        _where(("miejscowo", "miasto", "miejsce", "place"), TOWN_WITHOUT_COLON_PATTERN),
        None,
    ),
    ("LOCATION", TOWN_OF_A_SEAT_PATTERN, None),
    ("LOCATION", TOWN_OF_A_LETTER_PATTERN, None),
    ("LOCATION", TOWN_OF_AN_EXTRACT_PATTERN, None),
    ("ADDRESS", ADDRESS_OF_AN_EXTRACT_PATTERN, None),
    ("VIN", re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b"), is_valid_vin),
    # A lowercase VIN only after its label: seventeen lowercase letters and digits are a request
    # id, a session key or a hash far more often, and a European VIN carries no check digit.
    (
        "VIN",
        _where(
            ("vin",),
            re.compile(
                r"(?i:\bVIN\b(?:\s+(?:auta|samochodu|pojazdu|nr|no|numer|number))*)\.?\s*(?:[:#-]\s*)?"
                r"(?P<value>(?i:[A-HJ-NPR-Z0-9]{17}))\b"
            ),
        ),
        is_valid_vin,
    ),
    # A bare plate is shaped like a product code or a standard number ("ISO 27001"), so the
    # surrounding label is what separates a real registration from noise.
    (
        "PLATE",
        re.compile(
            rf"(?i:\b{_PLATE_LABEL})[:\s]\s*(?P<value>[A-Za-z]{{2,3}} ?[A-Za-z0-9]{{4,5}})\b"
        ),
        _is_plate_value,
    ),
    # A land register number carries a check digit, so it is found anywhere. After its name the
    # shape is enough: a number copied with a wrong check digit still points at the property.
    (
        "LAND_REGISTER",
        _where(
            r"\d{8}\s?/\s?\d",
            re.compile(rf"(?<![\w/])(?:{_LAND_REGISTER_VALUE})(?![\w/])"),
        ),
        is_valid_land_register,
    ),
    (
        "LAND_REGISTER",
        _where(
            r"/\s?\d{8}\s?/",
            re.compile(rf"{_LAND_REGISTER_LABEL}(?P<value>{_LAND_REGISTER_VALUE})(?![\w/])"),
        ),
        None,
    ),
    # A register kept before the electronic one has a plain number. Only the words "księga
    # wieczysta" and a number word make it one: "KW nr 1234" is also a cash voucher.
    (
        "LAND_REGISTER",
        _where(
            ("wieczyst",),
            re.compile(
                r"(?i:\bksi[ęe]g\w*\s+wieczyst\w*(?:\s+KW)?\s+(?:nr|numer\w*|o\s+numerze)\.?)"
                r"\s*(?::\s*)?(?P<value>\d{3,8})(?![\w/]|[.,]\d)"
            ),
        ),
        None,
    ),
    ("PARCEL", re.compile(_PARCEL_AFTER_NAME), None),  # see _LOCATORS
    ("PARCEL", re.compile(_PARCEL_AFTER_ABBREVIATION), None),  # see _LOCATORS
    ("PARCEL", re.compile(_PARCEL_IDENTIFIER), None),
    ("CASE_NUMBER", re.compile(_COURT_CASE), None),
    ("CASE_NUMBER", re.compile(_PROSECUTOR_CASE), None),
    ("CASE_NUMBER", re.compile(rf"{_CASE_LABEL}(?P<value>{_LABELLED_CASE})"), None),
    # A bailiff's register tells its case without "sygn.", which courts and lawyers often leave
    # out: "w sprawie Km 1532/23". In lowercase only after a word that names a case.
    ("CASE_NUMBER", re.compile(_BAILIFF_CASE), None),
    ("CASE_NUMBER", _where(r"\d/\d\d", re.compile(_LABELLED_BAILIFF_CASE)), None),
    ("CASE_NUMBER", re.compile(_NOTARIAL_DEED), None),
    # A point to a hundred metres or closer is a house. See _locate_coordinates.
    ("COORDINATES", _where(r"\.\d{3}", COORDINATE_PAIR_PATTERN), None),
    ("COORDINATES", _where(r"[°º˚]", ARC_COORDINATE_PAIR_PATTERN), None),
    (
        "COORDINATES",
        _where(
            ("gps", "rzędn", "rzedn", "koordynat", "lokalizacj", "coord", _LATITUDE_AND_LONGITUDE),
            LABELLED_COORDINATES_PATTERN,
        ),
        None,
    ),
    ("COORDINATES", _where(r"\d[.,]\d{3}", KEYED_COORDINATES_PATTERN), None),
    ("COORDINATES", MAP_LINK_COORDINATES_PATTERN, None),
    # A KSeF number carries a checksum, so it is found anywhere, a file's name included,
    # "UPO_5260000005-…-F9.xml"; after its name the shape is enough. The seller's NIP it starts
    # with is masked with the rest of it, as one value.
    (
        "KSEF",
        _where(r"\d{10}-20", re.compile(rf"(?<!\d){_KSEF_VALUE}(?![^\W_])")),
        is_valid_ksef,
    ),
    (
        "KSEF",
        _where(("ksef",), re.compile(rf"{_KSEF_LABEL}(?P<value>{_KSEF_VALUE})(?![^\W_])")),
        None,
    ),
    # A case reference's full shape is found anywhere; after "znak sprawy" a part of it too.
    (
        "CASE_REFERENCE",
        _where(r"\.\d{3,4}\.\d{1,6}\.(?:19|20)\d\d", re.compile(_CASE_REFERENCE)),
        None,
    ),
    (
        "CASE_REFERENCE",
        _where(
            ("znak",), re.compile(rf"{_CASE_REFERENCE_LABEL}(?P<value>{_LABELLED_CASE_REFERENCE})")
        ),
        None,
    ),
    # Before the DATE rule, so a birth date read by both keeps this type. A deadline identifies
    # nobody, but a birth date next to a name does, so this type stays on where dates are off.
    # A date ends where its digits do: Polish glues the year's abbreviation on, "1985r.", and a
    # word boundary there let a labelled birth date go out whole.
    (
        "BIRTH_DATE",
        _where(
            _ANY_BIRTH,
            re.compile(
                rf"{_BIRTH_WORDS}{_BIRTH_WHOSE}[\"']?\s*+(?:[:=-]\s*+)?+[\"']?{_BIRTH_PLACE}(?:odpowiednio\s+)?"
                r"(?i:(?:w\s+)?dni(?:u|ach)\s+|dnia\s+|dn\.\s*|on\s+|am\s+)?(?i:(?:po)?mi[ęe]dzy\s+|od\s+)?"
                # and 19850312, as databases keep a date
                rf"(?P<value>{_LISTED_DAYS}|{_BIRTH_DATE_VALUE}|(?:19|20)\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01]))(?!\d)"
            ),
        ),
        None,
    ),
    ("DATE", re.compile(rf"\b(?:{_DATE_VALUE})(?!\d)"), None),
]


def _locate_iban(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return the IBAN at the start of the match, cut to its registered length.

    The checksum decides, but not after an account label: "konto PL61 1090 1014 0000 0712 1921
    2974", a digit or two off a real account, is still somebody's account, as eleven digits
    after "PESEL" are somebody's number. Such a number is masked whole when it has the length its
    country registers, or the 26 digits of a Polish account.
    """
    candidate = match.group()
    labelled = _follows(_ACCOUNT_LABEL, text, match)
    if candidate[0].isdigit():  # a Polish account number written without the PL prefix
        compact = re.sub(r"[\s-]", "", candidate)
        return [match.span()] if labelled or is_valid_iban("PL" + compact) else []
    end = _iban_end(candidate)
    if end is None and labelled:
        end = _registered_end(candidate)
    return [] if end is None else [(match.start(), match.start() + end)]


def _registered_end(candidate: str) -> int | None:
    """Return where an IBAN of its country's registered length ends in `candidate`, valid or not."""
    length = IBAN_LENGTHS.get(candidate[:2].upper())
    if length is None:
        return None
    end = _end_of_nth_character(candidate, length)
    if end is None or candidate[end : end + 1] not in ("", " ", "-", "\r", "\n"):
        return None
    return end


def _iban_end(candidate: str) -> int | None:
    """Return where the IBAN that opens `candidate` ends, or None when there is no valid one.

    The cut must fall between groups: an IBAN glued to the next word is not taken apart. Whatever
    the registry says, a candidate written in capitals that validates whole is still accepted,
    as it was before the registry, so a country added to it later is not lost.
    """
    length = IBAN_LENGTHS.get(candidate[:2].upper())
    if length is not None:
        end = _end_of_nth_character(candidate, length)
        boundary = end is not None and candidate[end : end + 1] in ("", " ", "-", "\r", "\n")
        if end is not None and boundary and is_valid_iban(candidate[:end]):
            return end
    return len(candidate) if candidate.isupper() and is_valid_iban(candidate) else None


def _end_of_nth_character(candidate: str, count: int) -> int | None:
    """Return the index just past the `count`-th character of `candidate` not a group separator."""
    seen = 0
    for index, character in enumerate(candidate):
        if character not in " -\r\n":
            seen += 1
            if seen == count:
                return index + 1
    return None


def _locate_cards(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return every card number inside a run of digit groups.

    The run takes in the numbers written next to the card — an item number before it, the expiry
    "12/27" after it — so testing the whole run, as a single pattern did, failed the checksum and
    sent the card in clear. Instead a card is looked for at the start of each chain of groups.
    """
    run = match.group()
    groups = [m.span() for m in re.finditer(r"\d+", run)]
    if _account_shaped(text, match.start(), groups):
        return []
    # Right after "numer karty" the run is the card, its checksum broken by a typo or not.
    if _follows(_CARD_LABEL, text, match) and 12 <= sum(_width(g) for g in groups) <= 19:
        return [match.span()]
    if _follows(_PRODUCT_LABEL, text, match):
        return []
    found: list[tuple[int, int]] = []
    first = 0
    while first < len(groups):
        last = _longest_card(run, groups, first)
        if last is not None:
            found.append((match.start() + groups[first][0], match.start() + groups[last][1]))
            first = last + 1
            continue
        first += 1
        # Inside a chain of four-digit groups a card would only be a slice of a longer number,
        # an account number for one, so the next try starts where such a chain starts. A group
        # that is not four digits wide ends the chain: skipping it as well lost a card written
        # whole after a year, "2024 4111111111111111".
        while (
            first < len(groups)
            and _width(groups[first - 1]) == _width(groups[first]) == 4
            and not _card_after_one_number(groups, first)
        ):
            first += 1
    return found


def _account_shaped(text: str, start: int, groups: list[tuple[int, int]]) -> bool:
    """Return whether a run of digit groups is an account number, which holds no card.

    "PL61 1090 1014 0000 0712 1921 2974" failed the IBAN checksum by a typo, and sixteen digits
    from its middle passed Luhn: masked as a card, they left the rest of the account in the
    clear. Two check digits right after a country's letters, or the 2 and six times 4 digits of
    a Polish account, make the run an account number, valid or not.
    """
    widths = [end - begin for begin, end in groups]
    if widths == [2, 4, 4, 4, 4, 4, 4]:
        return True
    after_letters = start >= 2 and text[start - 2 : start].isalpha()
    return after_letters and len(widths) >= 4 and widths[0] == 2 and set(widths[1:-1]) == {4}


def _card_after_one_number(groups: list[tuple[int, int]], index: int) -> bool:
    """Return whether four groups of four digits from `index` follow exactly one such group.

    A statement line puts the year of a date right before the card, "15.03.2024 4111 1111 1111
    1111", as does "ważna do 2027 ...". Only that shape is tried: four groups that end the chain
    after a single number. Any other slice of a chain is part of a longer number.
    """
    if index >= 2 and _width(groups[index - 2]) == 4:
        return False
    end = index + 4
    if end > len(groups) or any(_width(group) != 4 for group in groups[index:end]):
        return False
    return end == len(groups) or _width(groups[end]) != 4


def _longest_card(run: str, groups: list[tuple[int, int]], first: int) -> int | None:
    """Return the last group of the longest card that starts at group `first`, if there is one.

    A card is one compact group of 13-19 digits, or a four-digit group followed by groups of four
    to six digits, the last of which may be shorter. No issuer number starts with 0, which is
    what keeps a phone number dialled as "0048 ..." from passing for a card. Thirteen digits
    together are the bar code of a product, and one in ten passes the checksum; the only cards
    that short were Visa's, which start with 4.
    """
    if run[groups[first][0]] == "0":
        return None
    width = _width(groups[first])
    if width != 4:
        compact = 13 <= width <= 19 and is_valid_luhn(run[slice(*groups[first])])
        if width == 13 and run[groups[first][0]] != "4":
            return None
        return first if compact else None
    candidates: list[int] = []
    total = width
    for last in range(first + 1, len(groups)):
        total += _width(groups[last])
        if total > 19 or _width(groups[last]) > 6:
            break
        if total >= 13:
            candidates.append(last)
        if _width(groups[last]) < 4:  # a short group can only end a card
            break
    for last in reversed(candidates):
        if is_valid_luhn(run[groups[first][0] : groups[last][1]]):
            return last
    return None


def _width(group: tuple[int, int]) -> int:
    return group[1] - group[0]


def _locate_pl_id(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return the ID card number unless its letters are a currency or a register's name.

    "PLN 100000" is an amount however the checksum falls, unless an ID card label stands before it.
    """
    value = match.group()
    if _follows(_ID_CARD_LABEL, text, match):
        return [match.span()]  # its label names it, typo or not, as with a PESEL
    if re.fullmatch(r"[A-Za-z]{3} ?\d{6}", value) is None:
        return []  # "ABC-123456" is a product's code as often, and "ABC 123 456" an amount
    if not is_valid_pl_id(value) or value[:3].upper() in _NOT_AN_ID_SERIES:
        return []
    return [match.span()]


def _locate_nip(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return a NIP: right after a NIP label always, elsewhere only with its checksum.

    A NIP mistyped by one digit after "NIP:" is still the company's or the person's, and went out
    in clear; a number without the label is a NIP only when its checksum says so.
    """
    if _follows(_NIP_LABEL, text, match):
        return [match.span()]
    if _follows(_KRS_LABEL, text, match):
        return []  # one ten-digit KRS number in eleven passes the NIP checksum
    return [match.span()] if is_valid_nip(match.group()) else []


def _locate_passport(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return the passport number unless it is the number of an invoice or another document.

    A Polish passport number is two letters and seven digits, the shape of "FV 2024123" as well.
    A passport label settles it either way; without one, a known document symbol means a document,
    and lowercase letters are taken only after a label.
    """
    if _follows(_PASSPORT_LABEL, text, match):
        return [match.span()]
    value = match.group()
    series = value[:2]
    if series.islower() or series in _DOCUMENT_SERIES or not value[2:].strip(" ").isdigit():
        return []
    if _follows(_PRODUCT_LABEL, text, match):
        return []
    return [match.span()]


def _locate_pesel(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return a PESEL: right after a PESEL label always, elsewhere only whole and checksum-valid.

    Eleven digits right after "PESEL" are someone's number even with a typo in them, a wrong check
    digit or day 99, and such a number went out in clear. Without the label the checksum decides,
    and a PESEL in parts needs the label, since a date-prefixed order number has that shape.

    One without the zeros in front has to pass the checksum with them, after the label too.
    """
    if len(match.group()) < 11:
        return [match.span()] if _lost_its_zeros(text, match) else []
    if _follows(_PESEL_LABEL, text, match):
        return [match.span()]
    return [match.span()] if match.group().isdigit() and is_valid_pesel(match.group()) else []


#: What ends right before a number that is something else than a PESEL, or before a part of one:
#: "nr zamówienia: ", "order_id=", "faktura nr ", "#", "/offers/", "+". One ten-digit number in 250
#: passes for a PESEL that lost its zero, and shops, couriers and logs number things with ten.
_OTHER_NUMBER = re.compile(
    r"(?i)(?:[\w.,/#=+-]"
    r"|(?:zam[oó]wieni|faktur|ofert|aukcj|przesył|paczk|zgłosze|umow|polis|transakcj|reklamacj"
    r"|produkt|towar|licznik|identyfikator|order|invoice|ticket|tracking|offer"
    r"|timestamp|parcel|shipment|transaction|serial|(?:nr|numer)\s+[^\W\d_])\w*"
    r"[\"']?(?:\s+(?:nr|numer\w*|no|number|id)\.?)?\s*(?:[:(-]\s*)?[\"']?"
    r"|(?:\b|_)(?:id|ean|isbn|sku|krs|regon|nip|ref)\.?[\"']?\s*(?:[:(-]\s*)?[\"']?)\Z"
)
#: What follows a number that goes on, or that counts something: "/2024", ",50", " zł", " szt.".
_GOES_ON = re.compile(r"(?i)[\w/=-]|[.,]\d|\s?(?:zł|pln|eur|usd|gbp|[€$£%]|szt|kwh|km|kg|ms)\b")


def _lost_its_zeros(text: str, match: re.Match[str]) -> bool:
    """Whether eight to ten digits are a PESEL that lost the zeros in front.

    After "PESEL" they are when they pass its checksum and give a date. Without the label they
    also have to be ten, no NIP, stand on their own, and give a birth in the years 2000-2009:
    nobody born in 1900-1909 is left, and read so, "2023051201", a date and a number, would be one.
    """
    digits = match.group()
    if _follows(_PESEL_LABEL, text, match):
        return pesel_with_its_zeros(digits, labelled=True) != digits
    if pesel_with_its_zeros(digits, labelled=False) == digits or int(digits[1:3]) <= 12:
        return False
    if _follows(_OTHER_NUMBER, text, match):
        return False
    return _GOES_ON.match(text, match.end()) is None


#: Words that introduce a bank account: "konto", "nr konta", "rachunek bankowy", "IBAN".
_ACCOUNT_LABEL = re.compile(
    r"(?i)\b(?:kont[aou]?|koncie|kontem|rachun\w{0,30}|iban|account|acct)"
    rf"(?:\s+(?:bankow\w*|bank|number|no\.?|nr\.?|numer))*{_LABEL_END}"
)


def _follows(label: re.Pattern[str], text: str, match: re.Match[str]) -> bool:
    """Return whether `label` ends right before the match."""
    return label.search(text, max(0, match.start() - _LABEL_REACH), match.start()) is not None


def _locate_regon(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return a REGON unless a phone label stands right before it (#8).

    One nine-digit number in ten passes the REGON checksum, so an unspaced phone
    after "tel." would otherwise be labelled REGON. With "REGON" or no label the
    checksum still wins.
    """
    if not is_valid_regon(match.group()):
        return []
    if _follows(_PHONE_LABEL, text, match):
        return []
    if _everyday_numbers.follows_an_invoice(text, match.start()):
        return []  # "Faktura č. 250100417"
    return [match.span()]


#: An amount or a count in the shape of a phone number: nine digits together or in threes.
_AMOUNT_SHAPE = re.compile(r"[1-9]\d{2}([ .]?)\d{3}\1\d{3}")
#: A phone label with a few words after it, "telefon kontaktowy", "Tel. do Jana:", or a verb that
#: calls: a number there is a phone whatever stands after it.
_PHONE_WORDS_BEFORE = re.compile(
    r"(?i)(?<![^\W\d_])(?:tel|telefon\w*|kom|kom[óo]rk\w*|fax|phone|mobile|sms|whatsapp|kontakt\w*"
    r"|(?:za|od)?dzwo[nń]\w*)(?![^\W\d_])[^\d\n]*$"
)
#: The currency or the counted thing right after it: "123 456 789 zł", "123 456 789 osób". A number
#: after the currency makes it the start of the next field, "601234567 PLN 1500", not a unit, and
#: so does a tab before it: that is the next column of a table.
_COUNTED_AFTER = re.compile(
    r"[ ]?(?:(?:(?i:zł|zl|złotych|euro|dolarów)|PLN|EUR|USD|GBP|CHF|osób|mieszkańców|sztuk)(?!\w)"
    r"|[€$£])(?![ \t]*\d)"
)


#: A word that calls right after a number: "Order: 600100200 (call me)". Before it,
#: `_PHONE_WORDS_BEFORE` says the same: "Kontakt w sprawie zamówienia: 600100200".
_CALLED_AFTER = re.compile(
    r"(?i)[^\w\n]{0,3}(?:call|phone|tel|telefon\w*|sms|whatsapp|kom[óo]rk\w*|(?:za|od)?dzwo[nń]\w*)"
    r"(?![^\W\d_])"
)


def _locate_phone(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return a phone number unless its unit makes it an amount or a count.

    Any nine digits are taken for a phone, so "Budżet: 123 456 789 zł" lost its amount. A number
    after a phone label, with a country code, or grouped as only phones are stays a phone.
    """
    if (
        _AMOUNT_SHAPE.fullmatch(match.group())
        and _COUNTED_AFTER.match(text, match.end())
        and not _follows(_PHONE_WORDS_BEFORE, text, match)
    ):
        return []
    if (
        re.fullmatch(r"\d{9}", match.group())
        and _everyday_numbers.follows_an_invoice(text, match.start())
        and not _follows(_PHONE_WORDS_BEFORE, text, match)
        and not _CALLED_AFTER.match(text, match.end())
    ):
        return []  # "Zamówienie 100200300 wysłano."
    return [match.span()]


#: Words that end right before the number of a chapter or a version: "zgodnie z rozdziałem 1.2.3.4".
_SECTION_LABEL = re.compile(
    r"(?i)(?:(?<!\w)(?:rozdzia[łl]\w*|rozdz\.|podrozdzia[łl]\w*|sekcj\w+|section|chapter|punk(?:t|tu|cie|tem)"
    r"|pkt\.?|ust\.|paragraf\w*|wersj\w+|version|wer\.|ver\.)|§)(?:[ ](?:nr|numer))?[ ]?\Z"
)
#: The masks of a subnet, 255.0.0.0 to 255.255.255.255, are the same in every network.
_NETMASKS = frozenset(
    str(ipaddress.IPv4Address(0xFFFFFFFF << zeros & 0xFFFFFFFF)) for zeros in range(25)
)


def _locate_ip(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return an IP address unless it is the same on every machine or the number of a chapter.

    The mask of a subnet, 127.0.0.1 and 0.0.0.0 point to nobody, and without them a model cannot
    read a configuration. Any other four numbers are an address, but for "rozdział 1.2.3.4".
    """
    value = match.group()
    if match.re is IPV6_PATTERN:
        return [match.span()] if is_valid_ipv6(value) else []
    if not is_valid_ipv4(value) or value in _NETMASKS or value in ("127.0.0.1", "0.0.0.0"):  # noqa: S104
        return []
    return [] if _follows(_SECTION_LABEL, text, match) else [match.span()]


def _is_a_town_in_the_locative(town: str) -> bool:
    """Whether a lowercased word after "w" is a town rather than a country: "krakowie"."""
    return (
        _TOWN_IN_THE_LOCATIVE.search(town) is not None
        and not town.endswith(("ii", "ji"))
        and town not in _NOT_A_TOWN
    )


def _locate_address(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return an address once: a street the rule with "ul." reads is left to that rule.

    "ul. gen. Andersa 15, 00-159" is also "Andersa 15" before a postcode, and two spans for one
    address made it two values. A street without its prefix after an address label is the part
    after the label, and one before a town counts only when the street and the town are in the
    cases a sentence puts them in, "z Długiej 17 w Białymstoku", unlike "na Windows 11 w Polsce".
    """
    if match.re in (ADDRESS_STREET_FIELD_PATTERN, ADDRESS_NUMBER_FIELD_PATTERN):
        return [match.span("value")]
    if match.re in (ADDRESS_AFTER_LABEL_PATTERN, ADDRESS_BEFORE_TOWN_PATTERN):
        before_postcode = ADDRESS_BEFORE_POSTCODE_PATTERN.match(text, match.start("value"))
        if before_postcode is not None and before_postcode.end() == match.end("value"):
            return []  # the street before a postcode is that rule's
    if match.re is ADDRESS_AFTER_LABEL_PATTERN:
        return [match.span("value")]
    if match.re is ADDRESS_BEFORE_TOWN_PATTERN:
        street_end = match.start("nr") if match.group("nr") else match.start("house")
        street = text[match.start("value") : street_end].split()[-1].lower()
        town = match.group("town").lower()
        if _STREET_IN_AN_OBLIQUE_CASE.search(street) is None or not _is_a_town_in_the_locative(
            town
        ):
            return []
        return [match.span("value")]
    if match.re is not ADDRESS_BEFORE_POSTCODE_PATTERN:
        return [match.span()]
    window = max(0, match.start() - 2 * _LABEL_REACH)
    for prefixed in ADDRESS_PATTERN.finditer(text, window, match.end()):
        if prefixed.start() <= match.start() < prefixed.end():
            return []
    return [match.span()]


def _locate_town(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return a town after a postcode or a place label, up to the first word that is no part of it.

    "10-200 PLN" is a range of amounts, not a postcode and its town, "26-600 RADOM NIP" ends at
    "RADOM", so the label after it stays readable, and in "20-204 Miasto: Łódź" the word after
    the postcode is the label of the next field.
    """
    if match.re is TOWN_WITHOUT_COLON_PATTERN and not _town_of_a_form(text, match):
        return []
    if match.re is TOWN_OF_A_LETTER_PATTERN and not _town_of_a_letter(match):
        return []
    if match.re is TOWN_OF_AN_EXTRACT_PATTERN and not _in_an_extract(text, match):
        return []
    seat = match.re is TOWN_OF_A_SEAT_PATTERN and match["seat"] is not None
    if seat and not _is_a_town_in_the_locative(match["seat"].split()[0].lower()):
        return []  # "z siedzibą w Unii Europejskiej"
    start, end = match.span("seat" if seat else "value")
    words = list(re.finditer(r"\S+", text[start:end]))
    if text[end:].lstrip(" \t").startswith(":"):
        words.pop()
    if not words or words[0].group().lower() in _NEVER_A_TOWN or len(words[0].group()) < 2:
        return []
    kept = words[:1]
    for word in words[1:]:
        if word.group().lower() in _NOT_PART_OF_A_TOWN:
            break
        kept.append(word)
    return [(start, start + kept[-1].end())]


def _town_of_a_letter(match: re.Match[str]) -> bool:
    """Whether the words before a letter's date are a town: a listed one, or any before "dnia"."""
    first = match["value"].split()[0].lower()
    return first.translate(_WITHOUT_POLISH_LETTERS) in _LISTED_TOWNS or (
        (match["day"] or match["bare"]) is not None and first not in _OPENS_A_NOTE
    )


def _in_an_extract(text: str, match: re.Match[str]) -> bool:
    """Whether another field of a register's extract stands on the line of a match."""
    before = text[max(0, match.start() - 300) : match.start()].rpartition("\n")[2]
    after = text[match.end() : match.end() + 200].partition("\n")[0]
    line = before + match[0] + after
    return _FIELD_OF_AN_EXTRACT.search(line) is not None


def _town_of_a_form(text: str, match: re.Match[str]) -> bool:
    """Whether "Miasto Radom" with no colon is a field of a form, not an office or a title.

    It is one beside another field of a person's form, "Ulica Lipowa 5, Miasto Karlino", and on a
    line of its own where the town is a known one, so "Miasto Kobiet" stays. Neither counts beside
    what an office's name stands with.
    """
    start, end = match.start(), match.end()
    before = re.split(r"[\n,;|]", text[max(0, start - _BESIDE_A_TOWN) : start])
    after = re.split(r"[\n,;|]", text[end : end + _BESIDE_A_TOWN])
    above = next((piece.strip() for piece in reversed(before) if piece.strip()), "")
    below = next((piece.strip() for piece in after if piece.strip()), "")
    if match["item"]:
        above, below = (re.sub(rf"\A{_LIST_ITEM}", "", piece) for piece in (above, below))
    if _BESIDE_AN_OFFICE.match(above) or _BESIDE_AN_OFFICE.match(below):
        return False
    if _FIELD_OF_A_PERSON.match(above) or _FIELD_OF_A_PERSON.match(below):
        return True
    if match["item"]:
        return False  # "Partnerzy:", then "- Miasto Radom" is a list of offices
    town = " ".join(match["value"].lower().translate(_WITHOUT_POLISH_LETTERS).split())
    listed = town.split()[0] in _LISTED_TOWNS or town in _OTHER_TOWNS
    alone = text[start - 1 : start] in ("", "\n") and not after[0].strip()
    return alone and text[end:].lstrip(" \t")[:1] in ("", "\r", "\n") and listed


def _locate_profile_link(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return a profile link up to its handle, unless the path is one of the site's own pages."""
    return [match.span()] if _handle_of(match) is not None else []


def _handle_of(match: re.Match[str]) -> str | None:
    handle = match.group("handle") or match.group("page")
    if len(handle) < 2 or handle.lower() in _SITE_PAGES:
        return None
    return handle


def profile_handle(link: str) -> str | None:
    """Return the handle a profile link names, or None when it is not a link to a person's page.

    "https://github.com/jkowalski/weather-app" and "jkowalski.github.io" name "jkowalski", and
    "linkedin.com/in/jan-kowalski-1a2b" names "jan-kowalski-1a2b". The pipeline masks such a handle
    wherever it appears on its own: in a JSON field, after "@", in a repository's name.
    """
    match = PROFILE_LINK_PATTERN.match(link.strip())
    return None if match is None else _handle_of(match)


#: One parcel number inside a list of them.
_ONE_PARCEL = re.compile(r"\d+(?:/\d+)*")
#: A parcel number without a slash needs this many digits. A value is masked wherever it appears
#: again, and "działka nr 12" would take every later "12" with it: "12 miesięcy", "12 zł".
_SHORTEST_PARCEL = 3
#: A word for a number in a parcel's label: "nr", "numerze", "ozn.".
_NUMBER_WORD = re.compile(r"\b(?:nr|numer|ozn\.)", re.IGNORECASE)
#: A date written with slashes, which has the shape of a parcel divided twice: "15/03/2024".
_SLASH_DATE = re.compile(r"(?:0?[1-9]|[12]\d|3[01])/(?:0?[1-9]|1[0-2])/(?:19|20)\d{2}")
#: Right after a number, what makes it an area, an amount or a part: "1500 m2", "800 mkw", "250
#: tys. zł", "100%". "0,5 ha" has a comma and is no parcel's number already. Whole words only:
#: "102 zlokalizowane" starts with no currency.
_UNIT_AFTER = re.compile(
    r"\s?(?:(?:m\s?2|m²|m\^2|m\.?\s?kw|metr\w*|ha|hektar\w*|ar[óo]w"
    r"|z[łl](?:ot(?:y|e|ych))?|pln|euro?|tys|mln)(?!\w)|%)",
    re.IGNORECASE,
)
#: Right after a number, the next groups of a longer one: "250 000 zł", "600 700 800".
_GROUPS_AFTER = re.compile(r"(?:[ \xa0]\d{3})+(?!\d)")
#: A year with the word for it: "2024 r.", "2019 roku". Masked as a parcel, it would take every
#: mention of that year in the text with it.
_YEAR_AND_ITS_WORD = re.compile(r"(?:19|20)\d{2}[ \xa0]?(?:r\.|rok\w*)(?!\w)", re.IGNORECASE)
#: Right after a fraction, what makes it a share or a part of a parcel: "1/2 części", "1/2
#: udziału", "1/2 działki".
_SHARE_AFTER = re.compile(r"\s*(?:cz[ęe][śs]ci\b|cz\.|udzia[łl]|dzia[łl]\w)", re.IGNORECASE)
#: Right before the word "działka", what makes a fraction after it a share: "udział w działce".
_SHARE_BEFORE = re.compile(r"\budzia[łl]\w*\s+we?\s+$", re.IGNORECASE)
#: Sayings, when one stands alone after the word: round the clock, "jestem na działce 24/7", and
#: in halves, "podział działki 50/50".
_SAYINGS = frozenset({"24/7", "24/7/365", "50/50"})


def _locate_parcels(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return each parcel number of a list after its label, or a parcel's full identifier.

    "działki nr 12/3, 12/4 i 15" are two parcels and a 15, which, too short to be told from any
    other number, stays readable. The number a word for a number announces, "nr 123/4", is a
    parcel's whatever follows it. Every other one, the next ones of its list and a number right
    after "działka" or "dz.", is also read for what else it may be: "działka nr 123/4, 1500 m2,
    cena 250 000 zł" names one parcel and "pow. dz. 800 m2" none.
    """
    groups = match.re.groupindex
    if "value" in groups and match.group("value") is not None:
        first, *rest = _numbers_of(match, "value")
        numbers = [number for number in rest if _may_be_a_parcel(text, *number)]
        announced = _NUMBER_WORD.search(text, match.start(), match.start("value")) is not None
        if announced or _may_be_a_parcel(text, *first):
            numbers.insert(0, first)
    elif "slashed" in groups and match.group("slashed") is not None:
        numbers = _unannounced_parcels(text, match)
    else:
        return [match.span()]  # a TERYT identifier
    return [
        (start, end)
        for start, end in numbers
        if "/" in text[start:end] or end - start >= _SHORTEST_PARCEL
    ]


def _numbers_of(match: re.Match[str], group: str) -> list[tuple[int, int]]:
    """Return where each number of a matched list of parcels stands in the text."""
    start = match.start(group)
    return [
        (start + number.start(), start + number.end())
        for number in _ONE_PARCEL.finditer(match.group(group))
    ]


def _unannounced_parcels(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return the parcels among the numbers with a slash that stand right after "działka".

    No word says they are the numbers of parcels, and some are not: "jestem na działce 24/7" says
    for how long and "udział w działce 1/2" how much of it. "Działki 12/3 i 24/7" and "udział w
    działce 123/4" name parcels.
    """
    numbers = _numbers_of(match, "slashed")
    first = text[slice(*numbers[0])]
    if len(numbers) == 1 and first in _SAYINGS:
        return []
    before = text[max(0, match.start() - _LABEL_REACH) : match.start()]
    if _is_proper_fraction(first) and _SHARE_BEFORE.search(before) is not None:
        numbers = numbers[1:]
    return [number for number in numbers if _may_be_a_parcel(text, *number)]


def _may_be_a_parcel(text: str, start: int, end: int) -> bool:
    """Whether a number no word announces as a parcel's is no area, amount, date or share either.

    "działka nr 123/4, 1500 m2" and "dz. nr 123/4, 250 000 zł" are a parcel and its area or its
    price, "działki nr 12/3, 2024 r." and "działki nr 12/3, 15/03/2024 r." a parcel and a date,
    "działka 1/2 ha" a part of a hectare and "działka 12/3, 1/2 udziału w drodze" a parcel and a
    share. A number with a slash that is no part of a whole stays a parcel's before a unit:
    "działka 123/4 567 m2".
    """
    number = text[start:end]
    if "/" not in number:
        return not (
            _UNIT_AFTER.match(text, end) is not None
            or _GROUPS_AFTER.match(text, end) is not None
            or _YEAR_AND_ITS_WORD.match(text, start) is not None
        )
    if _SLASH_DATE.fullmatch(number) is not None:
        return False
    is_part = _UNIT_AFTER.match(text, end) is not None or _SHARE_AFTER.match(text, end) is not None
    return not (is_part and _is_proper_fraction(number))


def _is_proper_fraction(number: str) -> bool:
    """Whether a number is a part of a whole, as a share is written: "1/2", "3/4", not "12/3".

    Compared as digits, not as integers: a run of thousands of digits is no integer to Python.
    """
    top, _, bottom = number.partition("/")
    if not bottom.isdigit():
        return False  # no slash, or more than one
    top, bottom = top.lstrip("0"), bottom.lstrip("0")
    return (len(top), top) < (len(bottom), bottom)


#: A number of three decimals or more right before a pair, or right after it, and what joins it
#: to the pair: "0.1234, 0.5678, 0.9012" is a row of measurements, not a point.
_DECIMAL_BEFORE = re.compile(
    r"\d[.,]\d{3,}\s*(?P<joint>[,;]|\b(?:i|oraz|lub|albo|and|or)\b)\s*[-+\u2212]?$"
)
_DECIMAL_AFTER = re.compile(
    r"\s*(?P<joint>[,;]|\b(?:i|oraz|lub|albo|and|or)\b)\s*[-+\u2212]?\d{1,3}[.,]\d{3}"
)
#: A currency or a multiplier next to a pair: "1.200, 3.400 zł" are two amounts, a dot grouping
#: their thousands.
_AMOUNT_AFTER = re.compile(r"\s?(?:z[łl]\w*|pln|eur|usd|gbp|chf|tys\w*|mln|mld)\b|\s?[%€$]", re.I)
_AMOUNT_BEFORE = re.compile(r"(?:\b(?:z[łl]|pln|eur|usd|gbp|chf)|[€$])\s?:?\s?$", re.I)


#: Words of a measurement right before a pair, and its unit after it: "wymiary 12.345, 23.456",
#: "12.345, 23.456 mm". "szerokość" and "długość" are a latitude and a longitude too.
_MEASURED_BEFORE = re.compile(
    r"(?i)\b(?:wymiar\w*|rozmiar\w*|gabaryt\w*|pomiar\w*|dimensions?|size)"
    r"(?:[ ]\(?\w{1,12}\)?)?[ ]?[:=]?[ ]?[(\[]?\Z"
)
_MEASURED_AFTER = re.compile(r"[ ]?(?:mm|cm|µm|um|kg|mg|ms)\b")


def _locate_coordinates(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return a point's coordinates when they are a latitude and a longitude.

    A latitude is within 90 degrees and a longitude within 180, and a hemisphere's letter says
    which is which: "21.9990E 50.0413N" is the same point. Without a label, two decimals that
    stand apart by a space alone are a pair only with a letter or a degree sign, and a pair is no
    point when it is one of a list of numbers or an amount. Under keys of their own, "lat" and
    "lng", the two numbers are masked apart, so the keys stay readable.
    """
    if "first_key" in match.re.groupindex:
        first_is_latitude = _is_latitude_key(match.group("first_key"))
        if first_is_latitude == _is_latitude_key(match.group("second_key")):
            return []  # two latitudes, or two longitudes
        latitude, longitude = match.group("first"), match.group("second")
        if not first_is_latitude:
            latitude, longitude = longitude, latitude
        if not _is_a_point(latitude, longitude, ("", "")):
            return []
        return [match.span("first"), match.span("second")]
    letters = (_hemisphere(match, "lat"), _hemisphere(match, "lon"))
    if not _is_a_point(match.group("lat"), match.group("lon"), letters):
        return []
    if match.re is COORDINATE_PAIR_PATTERN and not _stands_as_a_point(text, match, letters):
        return []
    if match.re is MAP_LINK_COORDINATES_PATTERN and any(
        key in text[match.end("lat") : match.start("lon")] for key in "=!"
    ):
        return [match.span("lat"), match.span("lon")]  # "mlat=…&mlon=…", "!3d…!4d…"
    return [match.span("value" if "value" in match.re.groupindex else 0)]


def _is_latitude_key(key: str) -> bool:
    return key.lower().startswith(("lat", "szer"))


def _hemisphere(match: re.Match[str], name: str) -> str:
    """Return the hemisphere's letter written with a coordinate, or "" when none is."""
    groups = match.groupdict()
    return groups.get(f"{name}_before") or groups.get(f"{name}_after") or ""


def _is_a_point(first: str, second: str, letters: tuple[str, str]) -> bool:
    """Return whether two coordinates, in the order written, are a latitude and a longitude."""
    axes = ["" if not letter else "lat" if letter in "NS" else "lon" for letter in letters]
    if axes[0] and axes[0] == axes[1]:
        return False  # two latitudes, or two longitudes
    if axes[0] == "lon" or axes[1] == "lat":
        first, second = second, first
    latitude, longitude = _degrees(first), _degrees(second)
    return latitude is not None and longitude is not None and latitude <= 90 and longitude <= 180


def _degrees(written: str) -> float | None:
    """Return a coordinate's distance from the equator or the meridian in degrees, if it is one.

    Decimal degrees read, "50.0413" or "50,0413°", and so do degrees with minutes and seconds or
    with decimal minutes, "50°02.478'"; minutes or seconds of 60 or more do not.
    """
    numbers = [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", written)]
    degrees, minutes, seconds = (*numbers, 0.0, 0.0)[:3]
    if minutes >= 60 or seconds >= 60:
        return None
    return degrees + minutes / 60 + seconds / 3600


def _stands_as_a_point(text: str, match: re.Match[str], letters: tuple[str, str]) -> bool:
    """Return whether a pair of decimals found without a label is a point, not two numbers.

    A hemisphere's letter or a degree sign says it is one. Without either, two numbers apart by
    a space alone are not, nor is a pair joined to a third number as its two numbers are joined
    to each other, or by "i" or "oraz": that is a list of numbers. Points joined otherwise stay
    points: "50.0413, 21.9990; 50.0500, 22.0100" is a route.
    """
    if any(letters) or any(sign in match.group() for sign in "°º˚"):
        return True
    joint = match.group("sep").strip()
    if not joint:
        return False  # "50.0413 21.9990" with nothing to say it is a point
    between_points = ";" if joint == "," else ","
    before = text[max(0, match.start() - _LABEL_REACH) : match.start()]
    after = text[match.end() : match.end() + _LABEL_REACH]
    for neighbour in (_DECIMAL_BEFORE.search(before), _DECIMAL_AFTER.match(after)):
        if neighbour is not None and neighbour.group("joint") != between_points:
            return False
    if _MEASURED_AFTER.match(after) or _MEASURED_BEFORE.search(before):
        return False
    return _AMOUNT_AFTER.match(after) is None and _AMOUNT_BEFORE.search(before) is None


_LOCATORS: dict[str, Locator] = {
    "ADDRESS": _locate_address,
    "COORDINATES": _locate_coordinates,
    "PARCEL": _locate_parcels,
    "LINK": _locate_profile_link,
    "LOCATION": _locate_town,
    "PESEL": _locate_pesel,
    "NIP": _locate_nip,
    "REGON": _locate_regon,
    "PHONE": _locate_phone,
    "IBAN": _locate_iban,
    "IP_ADDRESS": _locate_ip,
    "CREDIT_CARD": _locate_cards,
    "PL_ID": _locate_pl_id,
    "PL_PASSPORT": _locate_passport,
}


def _validated(
    match: re.Match[str], validator: Callable[[str], bool] | None
) -> list[tuple[int, int]]:
    """Return the extent of a match its validator accepts.

    A pattern that needs surrounding context captures the value itself in a `value` group, so only
    the identifier is masked and the label stays readable.
    """
    group = "value" if "value" in match.re.groupindex else 0
    if validator is not None and not validator(match.group(group)):
        return []
    return [match.span(group)]


class RegexGuard(Guard):
    """Finds Polish identifiers and contact details, keeping only checksum-valid matches."""

    name = "regex_pl"

    def detect(self, text: str, enabled: set[str]) -> list[Span]:
        """Return spans for every enabled identifier pattern that also passes its validator."""
        check_detect(text, enabled)
        # First, so that a contract's nine digits are its number and not a phone, which is as long.
        spans = [
            Span(start, end, entity_type, 1.0, self.name)
            for read in (
                _labelled_numbers.labelled_numbers,
                _personal_numbers.personal_numbers,
                _claims_and_papers.claims_and_papers,
                _papers_abroad.papers_abroad,
                _letters_abroad.letters_abroad,
                _plates.plates,
                _everyday_numbers.everyday_numbers,
                _trade_papers.trade_papers,
            )
            for entity_type, start, end in read(text, enabled)
        ]
        lowercase, words = lowered(text), distinct_words(text)
        for entity_type, pattern, validator in PATTERNS:
            if entity_type not in enabled:
                continue
            if not may_hold(_LOOKED_FOR_FIRST.get(pattern), text, lowercase, words):
                continue
            spans.extend(
                Span(start, end, entity_type, 1.0, self.name)
                for start, end in _extents(text, entity_type, pattern, validator)
            )
        if "BIRTH_DATE" in enabled:
            spans.extend(
                Span(start, end, "BIRTH_DATE", 1.0, self.name)
                for found_in in (_birth_date_columns, _birth_dates_in_a_list, _birth_dates_before)
                for start, end in found_in(text)
            )
        found = [
            Span(start, end, entity_type, 1.0, self.name)
            for entity_type, start, end in (
                *_values_of_fields(text),
                *_codes_beside_towns(text),
                *_numbers_in_loose_groups(text),
            )
            if entity_type in enabled
        ]
        # A label may name what a pattern above finds too, "KRS: 0000123456": one value, one span.
        spans = list(dict.fromkeys(spans))
        return _hashes.without_pieces_of_hashes(text, spans + not_found_yet(found, spans))


#: Four digits, together or apart: what a number after a label in a sentence has at least.
_FOUR_DIGITS = r"(?=(?:[^ \d]{0,20}\d){4})"
#: What the value of a field must look like, when the name of the field says what it holds. The
#: check digit is not asked for, as it is not after the same label in a sentence.
_FIELD_VALUES: dict[str, re.Pattern[str]] = {
    "BIRTH_DATE": re.compile(rf"({_LISTED_DAYS}|{_BIRTH_DATE_VALUE}|(?:19|20)\d{{6}})(?!\d)"),
    "PESEL": re.compile(r"(\d(?:[ -]?\d){10}|[1-9]\d{7,9})(?![ -]?\d)"),
    "NIP": re.compile(r"((?:PL ?)?\d(?:[ -]?\d){9})(?![ -]?\d)"),
    "KRS": re.compile(r"(\d{5,10})(?!\d)"),
    "IBAN": re.compile(r"((?:[A-Z]{2} ?)?\d(?:[ -]?\d){25})(?![ -]?\d)", re.IGNORECASE),
    "CREDIT_CARD": re.compile(r"(\d(?:[ -]?\d){11,18})(?![ -]?\d)"),
    "PL_ID": re.compile(rf"([A-Z]{{3}}(?:[ -]?|{_SERIES_NR})\d{{6}})(?!\w)", re.IGNORECASE),
    "PL_PASSPORT": re.compile(rf"([A-Z]{{2}}(?:[ -]?|{_SERIES_NR})\d{{7}})(?!\w)", re.IGNORECASE),
    "PLATE": re.compile(
        r"([A-Za-z]{2,3} ?[A-Za-z0-9]{4,5}(?!\w)"
        r"|(?=[^\d\n]{0,9}\d)[A-ZÄÖÜ\d][A-ZÄÖÜ\d -]{4,9}[A-Z\d])"
        r"(?![\w/-])"
    ),
    "LAND_REGISTER": re.compile(r"([A-Za-z]{2}\d[A-Za-z][ /-]?\d{8}[ /-]?\d)(?!\w)"),
    "DRIVING_LICENCE": re.compile(
        r"(\d{5}[ /-]?\d{2}[ /-]?\d{4}|(?=[A-Z]{0,8}\d)[A-Z0-9]{7,16})(?![\w/-])"
    ),
    "DOCUMENT_NUMBER": re.compile(
        rf"({_FOUR_DIGITS}[A-Z0-9]{{1,16}}(?:[ /.-][A-Z0-9]{{1,16}}){{0,4}})(?![\w/.-])"
    ),
    "LOCATION": re.compile(
        rf"({_TOWN}|[À-ÖØ-ÞČĎĚŇŘŠŤŮŽ][\w'\u2019-]{{1,30}}(?: [\w'\u2019-]{{2,20}}){{0,3}})"
        r"[ \t]*(?=$|[,(/])"
    ),
    "TAX_ID": re.compile(
        r"((?:[A-Z]{2} ?)?\d(?:[ ./-]?\d){7,13}[A-Z]{0,2}|[A-HJ-NP-SUVWXYZ]\d{7}[0-9A-Z]"
        r"|(?i:[A-Z]{2}(?:[ -]?\d{2}){3}[ -]?[A-D]))(?![\w/-])"  # the British "QQ 12 34 56 C"
    ),
    "CUSTOMER_NUMBER": re.compile(
        r"((?:[A-Z]{1,5}[ /-]?)?\d{4,18}"
        rf"|{_FOUR_DIGITS}[A-Z0-9]{{1,16}}(?:[/.-][A-Z0-9]{{1,16}}){{1,5}})(?![\w/.-])"
    ),
    "CONTRACT_NUMBER": re.compile(
        rf"((?:(?=[^ ]{{0,20}}\d{{3}})|{_FOUR_DIGITS})"
        r"[A-Z0-9]{1,16}(?:[/.-][A-Z0-9]{1,16}){0,5})(?![\w/.-])"
    ),
    "POSTAL_CODE": re.compile(
        r"((?:[A-Z]{2} )?\d{5}(?:-\d{4})?|\d{2}-\d{3}|\d{4}-\d{3}|\d{4}(?:[ ]?[A-Z]{2})?"
        r"|\d{3} \d{2}"
        r"|[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}|[A-Z]\d[A-Z] ?\d[A-Z]\d)(?![\w-])"
    ),
}


def _values_of_fields(text: str) -> Iterator[tuple[str, int, int]]:
    """Yield what stands under the name of its field in JSON, code or a table: ``krs=0000123456``.

    A label before a colon or a space is for the rules above; see :mod:`polanon.guards._fields`.
    """
    for kind, (name, start, end) in _fields.fields(text):
        value = text[start:end]
        if kind == "PERSON" and _fields.names_a_customer(name):
            kind = "CUSTOMER_NUMBER"  # {"klient": "88140-519"}
        elif kind == "CREDIT_CARD" and _fields.names_a_card(name) and _is_no_banks_card(value):
            kind = "CUSTOMER_NUMBER"
        if kind == "ADDRESS":
            street = _fields.names_a_street(name)
            match = (
                _STREET_FIELD_VALUE.match(value) if street else _ADDRESS_FIELD_VALUE.match(value)
            )
            group: str | int = 0 if street else "value"
            if street and _WHOLE_STREET.fullmatch(value) is not None:
                yield kind, start, end  # "Via dei Mille 7/B", with all that follows the number
                continue
        else:
            pattern = _FIELD_VALUES.get(kind)
            match = None if pattern is None else pattern.match(value)
            group = 1
        if match is None or not _may_fill_a_field(kind, match[group], value):
            continue
        if _fields.needs_a_telling_number(name) and not _claims_and_papers.tells_enough(match[1]):
            continue
        if (
            kind in ("CUSTOMER_NUMBER", "CONTRACT_NUMBER")
            and _fields.may_count_rows(name)
            and not _labelled_numbers.is_a_number_given(match[group])
        ):
            continue
        yield kind, start + match.start(group), start + match.end(group)


#: The whole value of a field for a street, in any country's order, when it has a house number.
_WHOLE_STREET = re.compile(
    r"(?=[^\d\n]{0,50}\d)(?=.{0,20}[^\W\d_]{3})(?:[^\W\d_]|\d{1,4}[A-Za-z]?,? )"
    r"[\w .,/'\u2019\u00ba\u00aa-]{2,60}(?<=[\w.\u00ba])"
)
#: The heading of a column of postcodes that says "code" alone, which a town's column explains.
_CODE_COLUMN = frozenset({"kod", "code", "cap", "cp", "c.p.", "psc", "psč", "npa"})


def _codes_beside_towns(text: str) -> Iterator[tuple[str, int, int]]:
    """Yield the postcodes of a table under "kod", where another column of it is the town's."""
    if not any(word in distinct_words(text) for word in _CODE_COLUMN):
        return
    for rows, _, _ in _tables.tables(text):
        heading = [text[start:end] for start, end in rows[0]]
        columns = [n for n, name in enumerate(heading) if name.lower() in _CODE_COLUMN]
        if not columns or not any(_fields.kind_of(name) == "LOCATION" for name in heading):
            continue
        for row in rows[1:]:
            for column in columns:
                if column < len(row) and len(row) == len(heading):
                    start, end = row[column]
                    if _FIELD_VALUES["POSTAL_CODE"].fullmatch(text, start, end) is not None:
                        yield "POSTAL_CODE", start, end


def _is_no_banks_card(value: str) -> bool:
    """Whether the number of a card is too short for a bank's, and too long for its last digits."""
    return 5 <= sum(map(str.isdigit, value)) < 12


def _may_fill_a_field(kind: str, found: str, value: str) -> bool:
    """Whether what a field holds is a value of its kind, not a type's name or another heading."""
    if kind == "PESEL" and len(found) < 11:
        return pesel_with_its_zeros(found, labelled=True) != found
    if kind == "PLATE":
        return _is_plate_value(found) or _plates.is_a_plate(found)
    if kind == "LOCATION" or (kind == "ADDRESS" and not any(map(str.isdigit, found))):
        return (
            len(found) > 1
            and _fields.is_a_name(found)
            and found.lower() not in _NEVER_A_TOWN
            and len(value.split()) <= 6
        )
    return True


#: Between the groups of a number: spaces, one dot, slash or dash, a tab or the end of a line.
_LOOSE_GAP = r"(?:[ \t]{0,4}[./-][ \t]{0,4}|[ \t]{1,4}|[ \t]{0,4}\r?\n[ \t]{0,4})?"
#: Labels a number in loose groups is read after, what tells its digits, and how many there are.
_LOOSELY_GROUPED: tuple[tuple[str, re.Pattern[str], Callable[[str], bool]], ...] = tuple(
    (kind, re.compile(rf"{label}[ \t]*(?:[:(-][ \t]*)?(?P<value>{prefix}\d{digits})"), valid)
    for kind, label, prefix, digits, valid in (
        ("PESEL", r"(?i:pesel)", "", rf"(?:{_LOOSE_GAP}\d){{10}}(?!\d)", is_valid_pesel),
        (
            "NIP",
            r"(?<![^\W\d_])(?i:nip)",
            r"(?:PL ?)?",
            rf"(?:{_LOOSE_GAP}\d){{9}}(?!\d)",
            is_valid_nip,
        ),
        ("REGON", r"(?i:regon)", "", rf"(?:{_LOOSE_GAP}\d){{8}}(?!\d)", is_valid_regon),
        ("REGON", r"(?i:regon)", "", rf"(?:{_LOOSE_GAP}\d){{13}}(?!\d)", is_valid_regon),
        (
            "IBAN",
            r"(?i:kont[aou]?|rachun\w{0,30}|iban|account)(?:[ \t]+(?i:bankow\w*|nr|numer)\.?)?",
            r"(?:PL ?)?",
            rf"(?:{_LOOSE_GAP}\d){{25}}(?!\d)",
            lambda number: is_valid_iban("PL" + number.removeprefix("PL")),
        ),
        (
            "CREDIT_CARD",
            r"(?i:kart[ayęą]|card)(?:[ \t]+(?i:nr|numer|no|number)\.?)?",
            "",
            rf"(?:{_LOOSE_GAP}\d){{12,18}}(?!\d)",
            is_valid_luhn,
        ),
        (
            "PHONE",
            r"(?<![^\W\d_])(?i:tel(?:efon)?|kom|fax|phone)\.?",
            "",
            rf"\d{{2}}{_LOOSE_GAP}\d{{3}}{_LOOSE_GAP}\d{{3}}(?!\d)",
            lambda number: True,
        ),
    )
)

#: A piece of every label of each kind above.
_LOOSE_LABELS: dict[str, Needed] = {
    "PESEL": ("pesel",),
    "NIP": ("nip",),
    "REGON": ("regon",),
    "IBAN": ("kont", "rachun", "iban", "account"),
    "CREDIT_CARD": ("kart", "card"),
    "PHONE": ("tel", "kom", "fax", "phone"),
}


def _numbers_in_loose_groups(text: str) -> Iterator[tuple[str, int, int]]:
    """Yield a labelled number whose groups stand apart in a way no rule reads them without one.

    "PESEL: 994501/50123", "NIP: 000.012.34.58", a number wrapped onto the next line. Dots and
    slashes also make dates, versions and amounts, so the label has to name the number and its
    check digit has to hold; a phone has none, and keeps its groups of three.
    """
    lowercase = lowered(text)
    for kind, pattern, valid in _LOOSELY_GROUPED:
        if not may_hold(_LOOSE_LABELS[kind], text, lowercase):
            continue
        for match in pattern.finditer(text):
            digits = re.sub(r"[\s./-]", "", match["value"])
            if valid(digits):
                yield kind, *match.span("value")


#: A cell that heads a column of birth dates: "Data urodzenia", "Data ur.", "DOB (rrrr-mm-dd)".
_BIRTH_COLUMN = re.compile(
    rf"{_BIRTH_LABEL}|(?i:\bdata[\s_]+ur(?:odz)?\b|\bdaty[\s_]+urodzenia\b|\burodzeni\b)"
)
#: A cell that heads a column of some other dates, which ends a column of birth dates above it.
_DATE_COLUMN = re.compile(r"(?i:\b(?:dat[ay]|date|termin)\b)")
#: A cell that is one date, with the time a database or a spreadsheet adds to it.
_DATE_CELL = re.compile(
    rf"\s*({_DAYS_OF_ONE_DATE}|{_DATE_VALUE}|\d{{4}}[./]\d{{2}}[./]\d{{2}}|\d{{1,2}}[.\-/]\d{{1,2}}[.\-/]\d{{2}})"
    r"(?:[T ]\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?)?\s*"
)
#: An item of a list under "Data urodzenia:" that is one date, maybe with whose it is: "- 12.03.1985
#: r.,", "2) 12 marca 1985", "* Anna: 12.03.1985", "- 12.03.1985 (Anna)".
_DATE_ITEM = re.compile(
    r"[ \t]*(?:[-*+\u2022\u2013\u2014]|(?:\d{1,2}|[a-z])[.)])[ \t]+"
    rf"(?P<name>{_NAME_PART}(?:[ ]+{_NAME_PART})?[ ]*[:,\u2013-]?[ ]+)?"
    rf"(?P<value>{_DAYS_OF_ONE_DATE}|{_BIRTH_DATE_VALUE})(?!\d){_AFTER_DATE}[ \t]*[,;.]?[ \t]*"
)
#: The longest cell read as the heading of a column, and more columns than any sheet has.
_LONGEST_HEADING = 60
_WIDEST_TABLE = 20_000


def names_birth_dates(heading: str) -> bool:
    """Whether a cell of a table heads a column of birth dates."""
    return len(heading) <= _LONGEST_HEADING and _BIRTH_COLUMN.search(heading) is not None


#: A heading broken in its cell, "Data\nurodzenia", which cuts its line in two.
_WRAPPED_HEADING = re.compile(r"(?i:\b(?:data|date|date of)[ \t]*\r?\n[ \t]*(?:ur|of|birth))")


def _birth_date_columns(text: str) -> Iterator[tuple[int, int]]:
    """Yield every date under a "Data urodzenia" heading in a table whose cells are tabs apart.

    That is how the text of a workbook and of a CSV file reads. The label stands rows above its
    dates there, where no rule that looks right before a value finds it. A blank line ends the
    table, and another heading of dates in the same column ends the column. A line that is the
    heading alone heads the only column of its table. A heading merged over several columns,
    "Data urodzenia" over "dziecka" and "matki", heads each of them.
    """
    if not may_hold((*_ANY_BIRTH, "dob"), text, lowered(text)) or not _BIRTH_COLUMN.search(text):
        return
    # A heading broken in its cell is read on one line, every character in its place.
    lines = _WRAPPED_HEADING.sub(lambda m: re.sub(r"[\r\n]", " ", m[0]), text).split("\n")
    columns: set[int] = set()
    #: How many cells the line of the heading has, and the same columns counted from its end.
    width = 0
    from_end: set[int] = set()
    merged: tuple[int, int] | None = None
    position = 0
    #: Whether the line before is a label alone, "Data urodzenia:". Markdown leaves a blank line
    #: between it and its list.
    labelled = False
    for line in lines:
        start, position = position, position + len(line) + 1
        if labelled and not line.strip():
            continue
        labelled = line.rstrip().endswith(":") and "\t" not in line and names_birth_dates(line)
        if not line.strip("\r"):
            columns.clear()
            from_end.clear()
            merged = None
            continue
        if 0 in columns and (item := _DATE_ITEM.fullmatch(line.rstrip("\r"))) is not None:
            if item["name"] is None or _names_a_person(item["name"]):
                yield start + item.start("value"), start + item.end("value")
            continue
        cells = line.split("\t")
        if merged is not None:
            if not any(map(str.isdigit, line)):  # a second row of headings, under the merged one
                columns.update(range(merged[0], min(merged[1], len(cells))))
            merged = None
        for column, cell in enumerate(cells):
            # A cell broken before the heading in its row takes cells off the heading's line.
            under = column in columns or (len(cells) > width and column - len(cells) in from_end)
            if under and (date := _DATE_CELL.fullmatch(cell)) is not None:
                yield start + date.start(1), start + date.end(1)
            elif names_birth_dates(cell):
                if not any(char.isdigit() for char in cell):  # "ur. 12.03.1985" is no heading
                    columns.add(column)
                    from_end.add(column - len(cells))
                    width = len(cells)
                    after = next((n for n in range(column + 1, width) if cells[n].strip()), None)
                    if after != column + 1:
                        merged = (column, _WIDEST_TABLE if after is None else after)
            elif column in columns and _DATE_COLUMN.search(cell[:_LONGEST_HEADING]):
                columns.discard(column)
            start += len(cell) + 1


def _names_a_person(words: str) -> bool:
    """Whether the capitalised words before a date in a list hold a first name: "Anna Nowak: "."""
    # Read here, as names_pl is a guard of its own and this module does not need it to load.
    from polanon.guards.names_pl import NAME_FORMS, fold

    return any(fold(word) in NAME_FORMS for word in re.findall(r"[^\W\d_]+", words))


#: A birth date after its label, as the rule in PATTERNS finds it.
_BIRTH_DATE_AFTER_LABEL = next(
    pattern for entity_type, pattern, _ in PATTERNS if entity_type == "BIRTH_DATE"
)


#: The parts of a day and its date in "12 maja i 14 czerwca 1985": the day, its month if it has
#: one, and the year of the last.
_DATE_PARTS = re.compile(
    rf"(?P<day>{_DAY})(?:-?go\b|(?:st|nd|rd|th)\b|\.(?=[ ]))?"
    rf"(?P<month>\s+(?i:{_MONTHS}|{_EN_MONTHS})\b\.?,?|\.\s?(?:1[0-2]|0?[1-9])\b\.?"
    rf"|[. ][ ]?{_ROMAN_MONTH}\b\.?)?"
    r"(?P<year>\s*(?:\d{4}|['\u2019]?[3-9]\d)$)?"
)


def dates_of_one_value(value: str) -> list[str]:
    """Return the dates of days that share a year: "12 maja 1985" and "14 maja 1985".

    Of "12 i 14 maja 1985", masked as one value, so that each date is masked on its own as well
    where the text says it again. Nothing for a value that is a single date.
    """
    days = list(_DATE_PARTS.finditer(value))
    if len(days) < 2 or days[-1]["year"] is None or days[-1]["month"] is None:
        return []
    dates = []
    for day in days:
        month = (day["month"] or days[-1]["month"]).strip()
        if month.startswith(".") and not month.strip(". ").isdigit():
            month = month.strip(". ")  # "12.V" as "12 V"
        if month.startswith("."):
            dates.append(f"{day['day']}.{month.strip('. ')}.{days[-1]['year'].strip()}")
        else:
            dates.append(f"{day['day']} {month} {days[-1]['year'].strip()}")
    return dates


def _birth_dates_in_a_list(text: str) -> Iterator[tuple[int, int]]:
    """Yield the birth dates that follow the first: "urodzeni 12.03.1985 i 14.05.1987".

    Words for several people, "urodzeni" or "Daty urodzenia", take every date joined to the first
    with a comma, "i" or "oraz". Words for one, "ur.", take one joined with "i" or "oraz" where the
    list ends with it, "Anna i Jan, ur. 12.03.1985 i 14.05.1987, zam. w Radomiu". A date after a
    comma alone may open the next clause, "urodzeni 12.03.1985, 14.05.2024 podpisali umowę", so it
    counts only where the list goes on or ends after it.
    """
    if not may_hold(_ANY_BIRTH, text, lowered(text)):
        return
    for match in _BIRTH_DATE_AFTER_LABEL.finditer(text):
        several = _BIRTHS.match(text, match.start()) is not None
        end = match.end("value")
        while (following := _NEXT_BIRTH_DATE.match(text, end)) is not None:
            joined = following["and"] or following["or"]
            if not (several or joined):
                break
            if not (several and joined) and _LIST_ENDS.match(text, following.end()) is None:
                break
            if following["name"] is not None and not _names_a_person(following["name"]):
                break
            yield following.span("value")
            end = following.end("value")


def _birth_dates_before(text: str) -> Iterator[tuple[int, int]]:
    """Yield the birth dates that stand before the words that name them: "... urodził się Jan"."""
    if _SAYS_BORN.search(text) is None:
        return
    for pattern in (_BIRTH_DATE_BEFORE, _BORN_IN_ENGLISH):
        for match in pattern.finditer(text):
            yield match.span("value")


#: A piece of all that :data:`_BIRTH_DATE_BEFORE` looks for. Most texts hold none.
_SAYS_BORN = re.compile(r"(?i:urodz|na[ ]+[śs]wiat|\(ur\.\)|\bborn\b)")


def _extents(
    text: str,
    entity_type: str,
    pattern: re.Pattern[str],
    validator: Callable[[str], bool] | None,
) -> Iterator[tuple[int, int]]:
    """Yield the extent of every match of `pattern` that its locator or validator accepts.

    An IBAN candidate can run on into the next IBAN, in a list written one per line or in
    "X oraz Y", and is then cut back to its registered length. The scan resumes where that IBAN
    ended, not where the candidate did: resuming after the candidate skipped the start of the next
    IBAN, which then went out unmasked.
    """
    locate = _LOCATORS.get(entity_type)
    position = 0
    while (m := pattern.search(text, position)) is not None:
        extents = locate(text, m) if locate is not None else _validated(m, validator)
        yield from extents
        if entity_type == "IBAN":
            position = extents[-1][1] if extents else m.start() + 1
        else:
            position = max(m.end(), m.start() + 1)
