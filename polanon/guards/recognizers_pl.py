"""Polish identifier validators + regex guard (checksums implemented, no ML needed).

Each `is_valid_*` returns True only when the checksum passes -> very low false-positive rate.
RegexGuard finds candidates with regex and keeps only checksum-valid ones (where a checksum exists).
"""

import ipaddress
import re
from collections.abc import Callable, Iterator
from itertools import takewhile

from polanon.guards.base import Guard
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
    s = s.replace(" ", "").upper()
    if not re.fullmatch(r"[A-Z]{3}\d{6}", s):
        return False
    values = [ord(c) - 55 for c in s[:3]] + [int(c) for c in s[3:]]
    weights = (7, 3, 1, 0, 7, 3, 1, 7, 3)
    return sum(v * w for v, w in zip(values, weights, strict=True)) % 10 == values[3]


def is_valid_iban(s: str) -> bool:
    """Return True for an IBAN whose mod-97 checksum holds; spaces and hyphens are ignored."""
    s = re.sub(r"[\s-]", "", s).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", s):
        return False
    rearranged = s[4:] + s[:4]
    numeric = "".join(str(ord(c) - 55) if c.isalpha() else c for c in rearranged)
    return int(numeric) % 97 == 1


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
_STREET = (
    r"(?:ul|al|pl|os|ulic[aąęy]|ale(?:ja|je|i|ją|ję|jach)|plac(?:u|em)?|osiedl(?:e|a|u|em)"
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
_NAME_PART = (
    r"(?:[\"„“]?[A-ZŁŚŻŹĆÓĄĘŃ][\w'\u2019-]*[\"”]?"
    rf"|\d{{1,2}}(?=[ \t]+[A-ZŁŚŻŹĆÓĄĘŃ]|\s+{_COUNTED_BY_A_NAME})"
    rf"|\d{{1,4}}-(?:lecia|lecie|go|ej|ego|tej|ty|ci|ym)\b|\d{{1,3}}\.(?=\s+{_COUNTED_BY_A_NAME}))"
)
#: An abbreviated title in front of the patron's name, or an initial: "ul. gen. Andersa", "al.
#: Kard. Wyszyńskiego", "ul. inż. Bohdana Łozińskiego", "ul. A. Słonimskiego".
_TITLE = (
    r"(?:(?i:gen|ks|św|sw|prof|kard|marsz|płk|plk|ppłk|pplk|abp|bp|bł|dr|mjr|kpt|ppor|por|hetm"
    r"|inż|inz|mgr|adw|asp|kmdr|hm|phm|kpr|plut|sierż|sierz|adm)|[A-ZŁŚŻŹĆÓĄĘŃ])\."
)
#: A house number, optionally with a flat number: "43A", "12/4", "15 m. 3", "5 lok. 12".
_HOUSE = r"\d+[A-Za-z]?(?:\s*/\s*\d+[A-Za-z]?)?(?:\s*(?:m|lok(?:al)?)\.?\s*\d+[A-Za-z]?)?"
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
#: "nr" or "numer" written between a street and its house number: "przy ulicy Długiej nr 36".
#: It ended the street, and the street with its number went out in clear.
_HOUSE_NR = r"(?i:nr|numer)\.?"

ADDRESS_PATTERN = re.compile(
    # The word boundary matters: without it the "al" at the end of "TOTAL" reads as "al." (aleja),
    # and an invoice line such as "TOTAL M0061 Catalyst 1" became an address cut mid-word.
    # PDF output and quick typing drop the space after the prefix's dot: "ul.Długa 5".
    rf"\b(?i:{_STREET})(?:\.\s*|\s+)(?:(?:{_TITLE}|im\.|imienia)\s+){{0,{_TITLES}}}{_NAME_PART}"
    rf"{_MORE_STREET_WORDS}\s+(?:{_HOUSE_NR}\s*)?{_HOUSE}"
)

#: A short house number of a street written without its prefix, with a flat number if any.
_SHORT_HOUSE = (
    r"\d{1,4}[A-Za-z]?(?:[ \t]*/[ \t]*\d{1,4}[A-Za-z]?)?"
    r"(?:[ \t]*(?:m|lok(?:al)?)\.?[ \t]*\d{1,4}[A-Za-z]?)?(?!\d)"
)

#: A street written without its prefix, as forms and CVs often do: "Długa 5 m. 4, 00-238
#: Warszawa". The postcode right after it is what makes it an address; without one, a capitalised
#: word and a number are a product and its version ("Windows 11") far more often than a street. The
#: numbers are short, so "NIP 1234567890, 00-950" is not read as a street.
ADDRESS_BEFORE_POSTCODE_PATTERN = re.compile(
    rf"(?<![\w.]){_NAME_PART}"
    rf"(?:[ \t]+(?:{_NAME_PART}|{_TITLE}|{_STREET_LINKS})){{0,{_STREET_WORDS - 1}}}[ \t]+"
    rf"(?:{_HOUSE_NR}[ \t]*)?{_SHORT_HOUSE}(?=[ \t]*,?[ \t]*\d{{2}}-\d{{3}}\b)"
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
ADDRESS_AFTER_LABEL_PATTERN = re.compile(
    r"(?<![\w.])(?i:adres|zam\.|zamieszka[łl][aey]|mieszka(?:[ \t]+(?:przy|na))?)(?!\w)"
    rf"[ \t]*:?[ \t]*(?P<value>{_STREET_WITHOUT_PREFIX})"
)
ADDRESS_BEFORE_TOWN_PATTERN = re.compile(
    rf"(?<![\w.])(?i:z|ze|na|przy|do)[ \t]+(?P<value>{_STREET_WITHOUT_PREFIX})"
    r"(?=[ \t]+w[ \t]+(?P<town>[A-ZŁŚŻŹĆÓĄĘŃ][\w-]*))"
)
#: A street and its house number in fields of their own, as a form or a CRM export writes them:
#: "Ulica: Kwiatowa", "Numer domu: 8A", "house number: 5". The colon makes it a field; without
#: one, "ulica handlowa nr 1" or "numer domu 5 osób" is a sentence. A form with no field for the
#: number has it after the street, "Ulica: Kwiatowa 8A", and it is read with the street.
ADDRESS_STREET_FIELD_PATTERN = re.compile(
    r"(?<![\w.])(?i:ulica|street)[ \t]*:[ \t]*"
    rf"(?P<value>{_NAME_PART}"
    rf"(?:[ \t]+(?:{_NAME_PART}|{_TITLE}|{_STREET_LINKS})){{0,{_STREET_WORDS - 1}}}"
    rf"(?:[ \t]+(?:{_HOUSE_NR}[ \t]*)?{_SHORT_HOUSE}(?![\w]|[.,:/-]\d))?)"
)
ADDRESS_NUMBER_FIELD_PATTERN = re.compile(
    r"(?<![\w.])(?i:(?:nr|numer)\.?[ \t]+(?:domu|budynku|lokalu|mieszkania)"
    r"|(?:house|building|flat|apartment)[ \t]+(?:no|number)\.?)[ \t]*:[ \t]*"
    rf"(?P<value>{_SHORT_HOUSE})(?![\w]|[.,:/-]\d)"
)
#: One word of a town's name, capitalised or in capitals, with its hyphenated parts:
#: "Kraków", "RADOM", "Bielsko-Biała", "Kędzierzyn-Koźle", "Lądek-Zdrój".
_TOWN_WORD = r"[A-ZŁŚŻŹĆÓĄĘŃ][^\W\d_]*(?:-[^\W\d_]+)*"
#: A town's name, up to four words with the small words between them: "Zielona Góra", "Nowe
#: Miasto nad Pilicą", "Stare Babice k. Warszawy". A trailing dot is left out: "30-001 Kraków."
#: ends a sentence, and in "Mińsk Maz." it hides nothing.
_TOWN = rf"{_TOWN_WORD}(?:[ \t]+(?:(?i:nad|pod|n\.|k\.)[ \t]+)?{_TOWN_WORD}){{0,3}}"
#: The town after a Polish postcode on the same line: "26-600 Radom", "UL. LIPOWA 5, 26-600 RADOM".
#: Places came from the language model alone, which does not read a town written in capitals
#: unless it knows it, so the town of an address printed in capitals went out in clear.
TOWN_AFTER_POSTCODE_PATTERN = re.compile(rf"\b\d{{2}}-\d{{3}}[ \t]+(?P<value>{_TOWN})")
#: A town in a field of its own, as a form writes it: "Miasto: Kraków", "MIEJSCE URODZENIA:
#: RADOM", "City: Bristol". The colon makes it a field, as with a street; a value in lowercase,
#: "Miasto: do ustalenia", is none.
TOWN_FIELD_PATTERN = re.compile(
    r"(?<![\w.])(?i:miejscowo[śs][ćc]|miasto|miejsce[ \t]+urodzenia|city|town"
    r"|place[ \t]+of[ \t]+birth|birthplace)"
    rf"[ \t]*:[ \t]*(?P<value>{_TOWN})"
)
#: Words that start no town: units after a number range, "10-200 PLN", "50-100 MB", and the
#: pronouns a form capitalises to address its reader, "kod pocztowy 50-223 Twojego miejsca".
_NEVER_A_TOWN = frozenset(
    {"pln", "zł", "eur", "usd", "gbp", "chf", "sek", "nok", "dkk", "czk", "huf", "uah"}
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
_TOWN_IN_THE_LOCATIVE = re.compile(r"(?:ie|u|i|y|ach|ej|ym|im)$")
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
#: Words that introduce a birth date: "ur.", "urodzona", "data urodzenia:", "DOB", "geb.", and
#: the names code gives them, "birthday", "birth_date" or "dateOfBirth".
_BIRTH_LABEL = (
    r"(?i:\b(?:data[\s_]+urodzenia|urodzon[aey]?|urodz\.|ur\.|urodziny|date[\s_]+of[\s_]+birth"
    r"|dateofbirth|birth[\s_-]?(?:date|day)|born|dob|geburtsdatum|geboren|geb\.))"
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

#: Words that end right before an ID card number: "dowód osobisty nr", "seria i numer:".
_ID_CARD_LABEL = re.compile(
    r"(?i)(?:dow[oó]d\w*|seri[aięy]\w*|identity\s+card|id\s+card)"
    r"(?:\s+(?:osobist\w*|i\s+numer\w*|nr|no|number|numer\w*|to))*\.?\s*[:-]?\s*$"
)
#: Words that end right before a passport number: "nr paszportu:", "passport no.".
_PASSPORT_LABEL = re.compile(
    r"(?i)(?:paszport\w*|passport)(?:\s+(?:nr|no|numer|number|to))?\.?\s*[:-]?\s*$"
)
#: Words that end right before a PESEL: "PESEL:", "nr PESEL", "numer PESEL to", and the social
#: insurance number a translated form asks for, which in Poland is the PESEL.
_PESEL_LABEL = re.compile(
    r"(?i)(?:pesel\w*|(?:nr|numer\w*)\.?\s+ubezpieczenia(?:\s+społeczn\w*)?)"
    r"(?:\s+(?:nr|numer|to))?\.?\s*[:(-]?\s*$"
)
#: Words that end right before a KRS number: "KRS", "KRS nr", "wpisana do KRS pod numerem".
_KRS_LABEL = re.compile(r"(?i)\bKRS(?:\s*(?:pod\s+)?(?:nr|numer\w*|no|number)\.?)?[\s:#-]*$")
#: Words that end right before a NIP: "NIP:", "nr NIP", "NIP UE". A label starts a word.
_NIP_LABEL = re.compile(r"(?i)(?<![^\W\d_])nip(?:\s+(?:ue|nr|numer|to))?\.?\s*[:(-]?\s*$")
#: Words that end right before a payment card's number: "numer karty kredytowej", "nr karty:",
#: "karta płatnicza nr", "card number".
_CARD_LABEL = re.compile(
    r"(?i)(?:(?:nr|numer\w*)\.?\s+kart\w*(?:\s+(?:kredytow|płatnicz|debetow)\w*)?"
    r"|kart[aą]\s+(?:kredytow|płatnicz|debetow)\w*(?:\s+(?:nr|numer))?"
    r"|(?:credit\s+|debit\s+)?card\s+(?:no|number))\.?\s*[:(-]?\s*$"
)
#: Phone labels: a nine-digit REGON-looking number after these is a phone (#8). A label starts a
#: word, so the "tel" that ends "hotel" is none.
_PHONE_LABEL = re.compile(
    r"(?i)(?<![^\W\d_])(?:tel(?:\.\s*kom\.?|\.)?|kom\.?|telefon\w*|komórk\w*|fax|phone)"
    r"\s*[:-]?\s*$"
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
)

#: A land register number in its electronic form, the slashes perhaps spaced: "WA1M/00012345/6".
_LAND_REGISTER_VALUE = r"[A-Za-z]{2}\d[A-Za-z]\s?/\s?\d{8}\s?/\s?\d"
#: Words that end right before a land register number: "KW", "nr KW:", "księga wieczysta nr",
#: "w księdze wieczystej KW o numerze".
_LAND_REGISTER_LABEL = (
    r"(?i:(?:\b(?:nr|numer)\.?\s+)?(?:\bKW\b|\bksi[ęe]g\w*\s+wieczyst\w*)"
    r"(?:\s+(?:KW|nr|numer\w*|o\s+numerze)\.?)*)\s*[:-]?\s*"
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
_PARCEL_REGISTER_SHORT = r"(?:(?:ew(?:id)?|geod)\.\s*)?"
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
    rf"(?:(?i:{_PARCEL_NUMBER_WORD})\s*:?\s*(?P<value>{_PARCEL_LIST})"
    rf"|(?:\s*:\s*|\s+)(?P<slashed>{_SLASHED_PARCEL_LIST}))"
)
#: The abbreviation and the reversed order: "dz. nr 123/4", "dz. ew. 12/3", "dz. nr ewid. 123/4",
#: "dz nr 123/4", where the missing dot needs the "nr", "nr działki 45/6", "numery działek 45/6 i
#: 45/7", "numer ewidencyjny działki: 245".
_PARCEL_AFTER_ABBREVIATION = (
    r"(?i:"
    rf"\bdz\.\s*{_PARCEL_REGISTER_SHORT}(?:(?:o\s+)?nr\.?\s*)?{_PARCEL_REGISTER_SHORT}"
    rf"|\bdz\s+{_PARCEL_REGISTER_SHORT}nr\.?\s*{_PARCEL_REGISTER_SHORT}"
    rf"|\b(?:nr|numer\w*)\.?(?:\s+{_PARCEL_REGISTER})?\s+{_PARCEL_NAME}{_PARCEL_KIND}\s*"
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
    r"(?:\s+(?:nr|numer))?|\bnr\s+akt)\.?\s*[:-]?\s*"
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
    r"(?:\s+(?:egzekucyjn\w*|komornicz\w*))?(?:\s+(?:nr|numer)\b\.?)?)\s*[:-]?\s*)"
)
_LABELLED_BAILIFF_CASE = (
    rf"{_BAILIFF_LABEL}(?P<value>(?i:{_BAILIFF_REPERTORY})\.?[ \t\u00a0]*{_CASE_TAIL})"
)
#: A notarial deed's number in the notary's repertory A: "Repertorium A nr 1234/2024", "Rep. A
#: 1234/2024".
_NOTARIAL_DEED = r"(?i:\brep(?:ertorium)?\.?\s*A)\s*(?i:nr|numer)?\.?\s*(?P<value>\d{1,6}/\d{4})"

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
_COORDINATES_LABEL = (
    r"(?i:\b(?:gps|wsp[óo][łl]rz[ęe]dn\w*|koordynat\w*|lokalizacj\w*"
    r"|lat\s*[/,]\s*(?:lng|lon|long)|coordinates|coords)\b"
    r"(?:\s*\(?(?:gps|wgs\s?-?84|geograficzn\w*|geogr\.)\)?)*)"
    r"\s*(?:[:=]|-(?!\d))?\s*[(\[]?\s*"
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
    rf"(?i:(?P<first_key>{_COORDINATE_KEY}))[\"']?\s*[:=]?\s*[\"']?"
    r"(?P<first>[-+\u2212]?\d{1,3}[.,]\d{3,15})(?!\d)[\"']?\s*[,;&]?\s*[\"']?"
    rf"(?i:(?P<second_key>{_COORDINATE_KEY}))[\"']?\s*[:=]?\s*[\"']?"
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
_KSEF_LABEL = r"(?i:\bKSeF\b(?:\s+(?:nr|numer\w*|no|number|id|faktury))*\.?)\s*[:#-]?\s*"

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
    r"(?:\s+(?:sprawy|pisma|akt))?)\s*[:-]?\s*"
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


# ---------- regex guard ----------

#: One detection rule: entity type, pattern, and an optional checksum validator.
Rule = tuple[str, re.Pattern[str], Callable[[str], bool] | None]

#: Finds where in a match the identifier really is, if anywhere: given the text and a candidate,
#: returns the extents to mask. For rules whose answer is more than yes or no on the matched text.
Locator = Callable[[str, re.Match[str]], list[tuple[int, int]]]

PATTERNS: list[Rule] = [
    ("PESEL", re.compile(r"(?<!\d)\d{11}(?!\d)"), is_valid_pesel),
    # In groups, as the birth date and the serial number, one digit per box, 3-3-3-2 or split
    # anywhere else by a space or a dash: only after a PESEL label, because a date-prefixed order
    # number ("202410-00106") has that shape and passes the checksum one time in ten. See
    # _LOCATORS. Neither neighbour may be another grouped digit, so a longer number is no PESEL.
    ("PESEL", re.compile(r"(?<!\d)(?<!\d[ -])(?=\d{1,10}[ -])\d(?:[ -]?\d){10}(?![ -]?\d)"), None),
    (
        "NIP",
        re.compile(
            r"(?<!\d)(?:PL)?\d{3}[- ]?\d{3}[- ]?\d{2}[- ]?\d{2}(?!\d)"
            r"|(?<!\d)\d{3}[- ]?\d{2}[- ]?\d{2}[- ]?\d{3}(?!\d)"
        ),
        is_valid_nip,
    ),
    ("NIP", re.compile(_boxed(10)), is_valid_nip),
    ("REGON", re.compile(r"(?<!\d)\d{9}(?:\d{5})?(?!\d)"), is_valid_regon),
    # A branch REGON written as the company's nine digits and the five-digit branch code apart.
    # A separate rule, so a nine-digit REGON followed by some other number is still found.
    ("REGON", re.compile(r"(?<!\d)\d{9}[ -]\d{5}(?!\d)"), is_valid_regon),
    # No public checksum, so the label is what makes the match trustworthy. A KRS number is also
    # written without its leading zeros.
    # "KRS 0000123456", "KRS nr 123456", "wpisana do KRS pod numerem 0000123456", "KRS No. 123456".
    (
        "KRS",
        re.compile(
            r"(?i)\bKRS(?:\s*(?:pod\s+)?(?:nr|numer\w*|no|number)\.?)?[\s:#-]*"
            r"(?P<value>\d{5,10})\b"
        ),
        None,
    ),
    # A lowercase ID card is only taken written together, "abc412345": with a space, a short
    # Polish word and a six-figure number ("dla 120000 osób") would pass the check one time in ten.
    ("PL_ID", re.compile(r"\b(?:[A-Z]{3} ?|[a-z]{3})\d{6}\b"), None),  # see _LOCATORS
    ("PL_PASSPORT", re.compile(r"\b(?:[A-Z]{2} ?|[a-z]{2})\d{7}\b"), None),  # see _LOCATORS
    # A driving licence number has a different shape in every country, "01234/15/1234" in Poland,
    # so only its label makes a run of letters and digits one, and so does the label of a
    # tachograph's driver card. It must hold a digit: "prawo jazdy kategorii B" or "prawo jazdy:
    # tak" names no number. Between the label and the number may stand the categories ("kat.
    # B"), a remark in brackets ("(jeśli dotyczy)"), a colon, a dash or an opening bracket.
    (
        "DRIVING_LICENCE",
        re.compile(
            r"(?i:\b(?:praw(?:o|a|em)\s+jazdy|driv(?:ing|er'?s|er\u2019s)\s+licen[cs]e"
            r"|kart(?:a|y|ę|ą|cie)\s+kierowcy)"
            r"(?:\s+kat(?:\.|egorii)\s*[A-Z][A-Z0-9+]*(?:\s*,\s*[A-Z][A-Z0-9+]*)*)?"
            r"(?:\s+(?:nr|numer|no|number))?\.?)"
            r"(?:\s*\([^()\n]{1,30}\))?\s*[:#(\u2013\u2014-]?\s*"
            r"(?P<value>(?=[A-Za-z0-9/-]*\d)[A-Za-z0-9][A-Za-z0-9/-]{3,18}[A-Za-z0-9])(?![\w/-])"
        ),
        None,
    ),
    (
        "IBAN",
        re.compile(
            # Groups apart by a space, or by a hyphen as some banks and Word's dashes write them,
            # or wrapped onto the next line, as a narrow column in a PDF or an e-mail does.
            r"\b(?i:[A-Z]{2}\d{2}(?:(?:[ -]|\r?\n)?[A-Z0-9]{4}){2,7}"
            r"(?:(?:[ -]|\r?\n)?[A-Z0-9]{1,4})?)\b"
            r"|\b\d{2}(?:[ -]?\d{4}){6}\b"
        ),
        None,
    ),  # see _LOCATORS
    ("IBAN", re.compile(_boxed(26)), None),
    # Every run of digit groups; the locator picks out what is shaped like a card inside it.
    ("CREDIT_CARD", re.compile(r"(?<!\d)\d+(?:[ -]\d+)*"), None),
    # The lookbehind starts a match only where a run of address characters starts. Without it a
    # long run with no "@" — a hex dump, a base64 blob — was rescanned from every position.
    # Letters of any alphabet are allowed in the local part and in every domain label (#7).
    (
        "EMAIL",
        re.compile(rf"(?<![{_EMAIL_LOCAL}])[{_EMAIL_LOCAL}]+@[\w.\-]+\.{_EMAIL_TLD}"),
        None,
    ),
    # An address written to slip past harvesters: "jan.kowalski [at] example.com", "(małpa)",
    # "[dot]". Only the bracketed forms: a bare "at" between two words is ordinary English.
    ("EMAIL", OBFUSCATED_EMAIL_PATTERN, None),
    # A link to a person's own page: LinkedIn puts the name in it, and a GitHub login reappears in
    # every repository and in the user's pages. Only the part up to the handle is masked, so
    # "<LINK_1>/weather-app" still tells the model which project it is. See _LOCATORS.
    ("LINK", PROFILE_LINK_PATTERN, None),
    (
        "PHONE",
        re.compile(
            r"\(\d{2,3}\)[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}(?!\d)"
            # "0048" is how a Polish number is dialled from abroad; bare "48" is also used in
            # SMS gateway output and CRM exports (#6). The lookbehind avoids taking a time's ":48".
            r"|(?<!\d)(?:\+48[ -]?|0048[ -]?|(?<!\d:)48[ -]?(?=[1-9]))?"
            r"(?:\d{3}[ -]?\d{3}[ -]?\d{3}|\d{2}[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}"
            r"|\d{2}[ -]?\d{7})(?!\d)"
        ),
        None,
    ),
    ("POSTAL_CODE", re.compile(r"\b\d{2}-\d{3}\b"), None),
    ("IP_ADDRESS", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), is_valid_ipv4),
    ("IP_ADDRESS", IPV6_PATTERN, is_valid_ipv6),
    ("MAC_ADDRESS", re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b"), None),
    # Cisco's dotted notation, the default in "show mac address-table" output. Digits alone in
    # that shape are a build or version number ("2024.1015.0001") far more often than a MAC.
    (
        "MAC_ADDRESS",
        re.compile(r"(?<![\w.])[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}(?!\.?\w)"),
        lambda value: any(c.isalpha() for c in value),
    ),
    ("ADDRESS", ADDRESS_PATTERN, None),
    ("ADDRESS", ADDRESS_BEFORE_POSTCODE_PATTERN, None),
    ("ADDRESS", ADDRESS_AFTER_LABEL_PATTERN, None),
    ("ADDRESS", ADDRESS_BEFORE_TOWN_PATTERN, None),
    ("ADDRESS", ADDRESS_STREET_FIELD_PATTERN, None),
    ("ADDRESS", ADDRESS_NUMBER_FIELD_PATTERN, None),
    ("LOCATION", TOWN_AFTER_POSTCODE_PATTERN, None),
    ("LOCATION", TOWN_FIELD_PATTERN, None),
    ("VIN", re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b"), is_valid_vin),
    # A lowercase VIN only after its label: seventeen lowercase letters and digits are a request
    # id, a session key or a hash far more often, and a European VIN carries no check digit.
    (
        "VIN",
        re.compile(
            r"(?i:\bVIN\b(?:\s+(?:auta|samochodu|pojazdu|nr|no|numer|number))*)\.?\s*[:#-]?\s*"
            r"(?P<value>(?i:[A-HJ-NPR-Z0-9]{17}))\b"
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
        re.compile(rf"(?<![\w/])(?:{_LAND_REGISTER_VALUE})(?![\w/])"),
        is_valid_land_register,
    ),
    (
        "LAND_REGISTER",
        re.compile(rf"{_LAND_REGISTER_LABEL}(?P<value>{_LAND_REGISTER_VALUE})(?![\w/])"),
        None,
    ),
    # A register kept before the electronic one has a plain number. Only the words "księga
    # wieczysta" and a number word make it one: "KW nr 1234" is also a cash voucher.
    (
        "LAND_REGISTER",
        re.compile(
            r"(?i:\bksi[ęe]g\w*\s+wieczyst\w*(?:\s+KW)?\s+(?:nr|numer\w*|o\s+numerze)\.?)"
            r"\s*:?\s*(?P<value>\d{3,8})(?![\w/]|[.,]\d)"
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
    ("CASE_NUMBER", re.compile(_LABELLED_BAILIFF_CASE), None),
    ("CASE_NUMBER", re.compile(_NOTARIAL_DEED), None),
    # A point to a hundred metres or closer is a house. See _locate_coordinates.
    ("COORDINATES", COORDINATE_PAIR_PATTERN, None),
    ("COORDINATES", ARC_COORDINATE_PAIR_PATTERN, None),
    ("COORDINATES", LABELLED_COORDINATES_PATTERN, None),
    ("COORDINATES", KEYED_COORDINATES_PATTERN, None),
    ("COORDINATES", MAP_LINK_COORDINATES_PATTERN, None),
    # A KSeF number carries a checksum, so it is found anywhere, a file's name included,
    # "UPO_5260000005-…-F9.xml"; after its name the shape is enough. The seller's NIP it starts
    # with is masked with the rest of it, as one value.
    ("KSEF", re.compile(rf"(?<!\d){_KSEF_VALUE}(?![^\W_])"), is_valid_ksef),
    ("KSEF", re.compile(rf"{_KSEF_LABEL}(?P<value>{_KSEF_VALUE})(?![^\W_])"), None),
    # A case reference's full shape is found anywhere; after "znak sprawy" a part of it too.
    ("CASE_REFERENCE", re.compile(_CASE_REFERENCE), None),
    (
        "CASE_REFERENCE",
        re.compile(rf"{_CASE_REFERENCE_LABEL}(?P<value>{_LABELLED_CASE_REFERENCE})"),
        None,
    ),
    # Before the DATE rule, so a birth date read by both keeps this type. A deadline identifies
    # nobody, but a birth date next to a name does, so this type stays on where dates are off.
    # A date ends where its digits do: Polish glues the year's abbreviation on, "1985r.", and a
    # word boundary there let a labelled birth date go out whole.
    (
        "BIRTH_DATE",
        re.compile(
            rf"{_BIRTH_LABEL}[\"']?\s*[:=-]?\s*[\"']?(?:(?:w\s+)?dniu\s+|dnia\s+|on\s+|am\s+)?"
            rf"(?P<value>{_DATE_VALUE})(?!\d)"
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
    what keeps a phone number dialled as "0048 ..." from passing for a card.
    """
    if run[groups[first][0]] == "0":
        return None
    width = _width(groups[first])
    if width != 4:
        compact = 13 <= width <= 19 and is_valid_luhn(run[slice(*groups[first])])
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
    series = match.group()[:2]
    if series.islower() or series in _DOCUMENT_SERIES:
        return []
    return [match.span()]


def _locate_pesel(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """Return a PESEL: right after a PESEL label always, elsewhere only whole and checksum-valid.

    Eleven digits right after "PESEL" are someone's number even with a typo in them, a wrong check
    digit or day 99, and such a number went out in clear. Without the label the checksum decides,
    and a PESEL in parts needs the label, since a date-prefixed order number has that shape.
    """
    if _follows(_PESEL_LABEL, text, match):
        return [match.span()]
    return [match.span()] if match.group().isdigit() and is_valid_pesel(match.group()) else []


#: Words that introduce a bank account: "konto", "nr konta", "rachunek bankowy", "IBAN".
_ACCOUNT_LABEL = re.compile(
    r"(?i)\b(?:kont[aou]?|koncie|kontem|rachun\w*|iban|account|acct)"
    r"(?:\s+(?:bankow\w*|bank|number|no\.?|nr\.?|numer))*\s*[:-]?\s*$"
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
    return [match.span()]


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
        if (
            _STREET_IN_AN_OBLIQUE_CASE.search(street) is None
            or _TOWN_IN_THE_LOCATIVE.search(town) is None
            or town.endswith(("ii", "ji"))
            or town in _NOT_A_TOWN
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
    start, end = match.span("value")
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
    "IBAN": _locate_iban,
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
        spans: list[Span] = []
        for entity_type, pattern, validator in PATTERNS:
            if entity_type not in enabled:
                continue
            spans.extend(
                Span(start, end, entity_type, 1.0, self.name)
                for start, end in _extents(text, entity_type, pattern, validator)
            )
        return spans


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
