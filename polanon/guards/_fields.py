"""What the name of a field says about its value: "nr_rej" holds a registration, "lastName" a name.

One reading of the names for every place a value stands under one: JSON, code, tables and markup,
which :mod:`polanon.guards._tables` and :mod:`polanon.guards._markup` find in a text, and the values
a :class:`~polanon.MaskedTurn` walks one by one. A name only says what to look for: whether the
value has the shape of it is for the rules of the type to tell, so ``"city": null`` and
``pesel=user.pesel`` hold nothing.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from functools import lru_cache

from polanon.guards import _markup, _tables
from polanon.guards._first_look import distinct_words, read_once
from polanon.guards.secrets import key_words, says_about_a_value


def _words(block: str) -> list[str]:
    """Split a whitespace-separated block, which keeps long word lists readable."""
    return block.split()


#: Names in "id" that number a customer or a contract, as "Customer ID:" does in a sentence. Others
#: in "id" number what a program made, "request_id". Among them are "client_id", an application of
#: OAuth, "member_id" and "user_id", an account of a chat, and "policy_id", a rule of access.
_OF_A_CUSTOMER = (
    r"(?:customer|patient|subscriber|student|employee|klient|klienta|pacjenta?|abonenta?"
    r"|pracownika?)ids?$|^id(?:customer|klienta?|pacjenta?|abonenta?|pracownika?)$"
)
_OF_A_CONTRACT = r"(?:contract|umowy|umowa)ids?$|^id(?:contract|umowy)$"
_IN_AN_ID = re.compile(f"{_OF_A_CUSTOMER}|{_OF_A_CONTRACT}")
#: Who has such a number, as the last word of the key of an object or a list of them: in
#: ``"billing_customer": {"id": 88120034}`` it stands under "id" alone. "client", "user", "member"
#: and "account" are left out for the reason above, and so is "zamowienie_klienta", an order.
_CUSTOMERS = frozenset(
    _words("""
    customer customers patient patients subscriber subscribers student students employee employees
    klient klientka klienci pacjent pacjentka pacjenci abonent abonentka abonenci pracownik
    pracownica pracownicy kunde kundin kunden patientin patienten mitarbeiter mitarbeiterin
    """)
)
#: A piece of each of them, and the bracket an object opens with.
_A_CUSTOMER = re.compile(
    "customer|patient|subscriber|student|employee|klien|pacjen|abonen|pracowni|kund|mitarbeit"
)
_OBJECT = re.compile(r"[\[{]")
#: The name of the field such an "id" is read as.
_ID_OF_A_CUSTOMER = "customer_id"
#: The field a ``"name"`` inside such an object is read as, and the names of fields that say their
#: value is somebody. "klient" holds a firm, a program and a number as often, and "name" by itself
#: anything at all, so what stands there has to look like a first name with a surname.
_NAME_OF_A_CUSTOMER = "customer"
_SOMEBODY = re.compile(
    r"^(?:osoba(?:kontaktowa|odpowiedzialna|upowazniona|zglaszajaca)?|person|uczen|uczennica"
    r"|klient(?:ka)?|pacjent(?:ka)?|abonent(?:ka)?|pracowni(?:k|ca)|student(?:ka)?"
    r"|customer|patient|subscriber|employee|kunde|kundin|patientin|mitarbeiter(?:in)?)$"
)
#: The same names of a contract, whose value is its number when the shape of it says so.
_A_CONTRACT = re.compile(r"^(?:umowa|polisa)$")
#: A card with fewer digits than one of a bank is a patient's, a member's or a reader's.
_A_CARD = re.compile(
    r"^(?:nr|numer)karty(?:pacjent(?:a|ki)|klient(?:a|ki)|czlonka|uczestnika|stalegoklienta"
    r"|bibliotecznej|lojalnosciowej)?$"
)
#: Polish names of such a number, after which one of four digits counts as well.
_SAYS_NUMBER_IN_POLISH = re.compile(r"(?:nr|numer)[a-z]")

#: What the words of a name, written together without Polish letters, say it holds. The first that
#: fits wins: "data i miejsce urodzenia" holds a date first.
_KINDS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "BIRTH_DATE",
        re.compile(
            r"dataurodz|dataur$|dataimiejsceur|birthda(?:te|y)|dateofbirth|^dob$|geburtsdatum"
            r"|^urodzon[aey]$|^born$"
        ),
    ),
    ("PERSON", re.compile(r"nazwisk|surname|lastname|familyname|nachname")),
    ("PESEL", re.compile(r"pesel")),
    ("KRS", re.compile(r"^(?:nr|numer)?krs|krs$")),
    ("NIP", re.compile(r"^(?:nr|numer)?nip(?!on)|nip$")),
    ("PL_ID", re.compile(r"dow(?:od|odu)(?:osob|tozsam|$)|idcard|identitycard|^dowos")),
    ("PL_PASSPORT", re.compile(r"paszport|passport")),
    ("IBAN", re.compile(r"iban|^nrb$|(?:nr|numer)(?:rachunku|konta)|^rachunek|^konto|account")),
    ("CREDIT_CARD", re.compile(r"(?:nr|numer)karty|^karta|cardn(?:o|umber|r)|creditcard")),
    (
        "PLATE",
        re.compile(
            r"nrrej|rejestrac|tablic|licen[cs]eplate|platen(?:o|umber)|^plate$|kennzeichen"
            r"|^(?:ciagnik|naczepa|przyczepa|pojazd)$|immatriculation|kenteken|(?:number|registration)plate|vehiclereg"
        ),
    ),
    ("LAND_REGISTER", re.compile(r"ksieg[aieęą]?wieczyst|^(?:nr|numer)?kw$|landregist")),
    ("DRIVING_LICENCE", re.compile(r"prawajazdy|prawojazdy|driv(?:ing|ers?)licen[cs]e")),
    ("DOCUMENT_NUMBER", re.compile(r"legitymacj|^(?:nr|numer)?pwz$|wykonywaniazawodu")),
    (
        "POSTAL_CODE",
        re.compile(r"kodpoczt|postalcode|postcode|postleitzahl|^(?:state)?zip(?:code)?$|^plz$"),
    ),
    (
        "TAX_ID",
        re.compile(
            r"^ssn$|^taxn(?:o|r|umber)$|steuernummer|steuerid|^ustid|^nhsn"
            r"|^nino(?:no|nr|number)?$|^p(?:artita)?iva$|^[nc]if$|^codicefiscale$|^dic$|^btw(?:nr|nummer)?$"
            r"|^(?:nr|numer)?vat(?:no|nr|id|number|ue|eu)$|nationalinsurance(?:no|nr|number)?$|^ninumber$"
        ),
    ),
    (
        "CUSTOMER_NUMBER",
        re.compile(
            r"(?:nr|numer)(?:ewidencyjn|klient|pracownik|pacjent|abonent|licznik|szkody|roszczenia)"
            r"|^(?:kod|symbol)(?:klienta|abonenta|pacjenta|pracownika)$|^customercode$"
        ),
    ),
    ("CONTRACT_NUMBER", re.compile(r"(?:nr|numer)(?:umowy|polisy|ubezpieczenia$)")),
    (
        "CUSTOMER_NUMBER",
        re.compile(
            r"(?:customer|client|member|patient|subscriber|student|employee|insured|claim)"
            r"(?:no|nr|number)$|(?:kunden|mitglieds?|patienten|versicherten|personal)n(?:umme)?r$"
            rf"|{_OF_A_CUSTOMER}"
        ),
    ),
    (
        "CONTRACT_NUMBER",
        re.compile(
            r"(?:contract|policy|agreement|lease|loan)(?:no|nr|number)$"
            rf"|(?:vertrags|policen)n(?:umme)?r$|{_OF_A_CONTRACT}"
        ),
    ),
    ("LOCATION", re.compile(r"miejsceurodzenia|placeofbirth|birthplace")),
    ("PERSON", _SOMEBODY),
    ("CONTRACT_NUMBER", _A_CONTRACT),
)
#: All of them at once: a cell of a table is a value far more often than the name of a field.
_ANY_KIND = re.compile("|".join(pattern.pattern for _, pattern in _KINDS))
#: Words any of which makes a name one of a town or of a street.
_TOWN_WORDS = frozenset(
    _words("""
    miasto miejscowosc city town ort wohnort comune città citta ciudad población poblacion localidad
    ville commune stadt plaats woonplaats mesto město obec
    """)
)
_STREET_WORDS = frozenset({"ulica", "street", "strasse", "straße"})
#: The same for a whole address, whose value must have a house number.
_ADDRESS_WORDS = frozenset({"adres", "address"})

#: First words of other names a table or a form has. A cell that holds one names a field, too.
_OTHER_NAMES = frozenset(
    _words("""
    age amount company country cena count currency data date department dzial email firma first
    gender haslo id imie imiona kod kraj kwota login lp mail mobile name nr number numer opis pass
    password phone plec position postcode price rola role sex stan stanowisko status suma tel
    telefon cap cp psc npa pagamento title total typ type tytul uwagi waluta wartosc wiek
    wojewodztwo zawod zip
    """)
)
#: Words that make a cell a sentence, "KRS to rejestr; 12345 wpisów", and no name of a field.
_VERBS = frozenset({"to", "jest", "sa", "nie", "ma", "podaj", "wpisz", "is", "are"})
_LONGEST_NAME = 60
_MOST_WORDS = 6


def kind_of(name: str) -> str | None:
    """Return the entity type a field called `name` holds, or None when the name says none.

    "last_name" holds a surname though it ends in "name"; "city_id" and "street_type" say something
    about a town and a street and hold neither. "address" is an ``ADDRESS``, as "street" is.
    """
    if len(name) > _LONGEST_NAME:
        return None
    words = key_words(name)
    if not words or len(words) > _MOST_WORDS or not _VERBS.isdisjoint(words):
        return None
    joined = "".join(words)
    if (
        says_about_a_value(words)
        and words[-2:] not in (["last", "name"], ["family", "name"])
        and _IN_AN_ID.search(joined) is None
    ):
        return None
    if _ANY_KIND.search(joined) is not None:
        return next(kind for kind, pattern in _KINDS if pattern.search(joined))
    if not _TOWN_WORDS.isdisjoint(words):
        return "LOCATION"
    if not _STREET_WORDS.isdisjoint(words) or not _ADDRESS_WORDS.isdisjoint(words):
        return "ADDRESS"
    return None


def names_somebody(name: str) -> bool:
    """Whether a field is somebody, "osoba" or "klient", rather than their surname."""
    return _SOMEBODY.search("".join(key_words(name))) is not None


def needs_a_telling_number(name: str) -> bool:
    """Whether a field says whose or what its value is, "klient" or "umowa", but not a number."""
    return names_somebody(name) or _A_CONTRACT.search("".join(key_words(name))) is not None


def names_a_card(name: str) -> bool:
    """Whether a field holds the number of a card that may be no bank's: "Nr karty"."""
    return _A_CARD.search("".join(key_words(name))) is not None


def names_a_customer(key: str) -> bool:
    """Whether an object under this key is a customer, a patient, an employee, or a list of them."""
    words = key_words(key) if len(key) <= _LONGEST_NAME else []
    return bool(words) and words[-1] in _CUSTOMERS


def field_in(key: str, *, of_a_customer: bool) -> str:
    """The name to read a field of an object by: the "id" of a customer is a "customer_id"."""
    words = key_words(key) if of_a_customer else []
    if words == ["id"]:
        return _ID_OF_A_CUSTOMER
    return _NAME_OF_A_CUSTOMER if words == ["name"] else key


def may_count_rows(name: str) -> bool:
    """Whether a field of a customer or a contract may hold a row's number, "customer_id": 42.

    Its value is then read as one after "Customer ID:" is, by its digits and not by its name alone.
    """
    return _SAYS_NUMBER_IN_POLISH.search("".join(key_words(name))) is None


def names_a_street(name: str) -> bool:
    """Whether a field holds a street, whose value is one without a house number as well."""
    return not _STREET_WORDS.isdisjoint(key_words(name))


def names_a_field(cell: str) -> bool:
    """Whether a cell of a table is the name of a field rather than a value."""
    if not cell or len(cell) > _LONGEST_NAME or any(map(str.isdigit, cell)):
        return False
    words = key_words(cell)
    return bool(words) and (words[0] in _OTHER_NAMES or kind_of(cell) is not None)


#: A piece of every name :func:`kind_of` reads, looked for in the :func:`distinct_words` of a text,
#: so of a name in two words one is enough. Most texts hold none, and are read no further.
_ANY_NAME = re.compile(
    r"nazwisk|surname|last|family|nachname|pesel|krs|nip|dow[oó]d|dow\.|card|identity|paszport"
    r"|passport|iban|nrb|kont|rachun|account|kart|rej|tablic|plate|miasto|miejsc|city|town|ulic"
    r"|street|adres|address|birth|urodz|data|dob|geburt|born|pocz|post|zip|plz|\bort\b|wohnort"
    r"|stra(?:ß|ss)e|ssn|tax|steuer|ustid|nhs|umow|polis|ubezpiecz|ewidenc|klient"
    r"|pracowni|pacjent|abonent|liczni|customer|client|member|patient|subscriber|student|employee"
    r"|insured|claim|contract|policy|agreement|lease|loan|kunden|mitglied|versicherten"
    r"|personal|vertrag|policen|nino|insurance|\bni[ _]?number|kennzeichen|immatric|kenteken"
    r"|regist|wieczyst|kw|jazdy|driv|legitymac|pwz|wykonywania|szkody|roszczenia|klienci|abonenci|pacjenci|pracownic"
    r"|comune|citt[aà]|ciudad|poblaci|localidad|ville|commune|stadt|plaats|m[eě]sto|obec"
    r"|iva\b|\b[nc]if\b|codice|\bdi[cč]\b|btw|vat"
    r"|ci[aą]gnik|naczep|przyczep|pojazd|osob|person|ucze[nń]|uczennic|kunde|kundin|mitarbeit"
)


@read_once
def fields(text: str) -> Iterator[tuple[str, _tables.Named]]:
    """Yield the entity type and the place of every value of a text that stands under its name."""
    words = distinct_words(text)
    if _ANY_NAME.search(words) is None:
        return
    owned: Iterable[_tables.Named] = ()
    if _A_CUSTOMER.search(words) is not None and _OBJECT.search(text) is not None:
        owned = _tables.in_objects(text, names_a_customer)
    # A table repeats its headings in every row, and a town or a department in many. What was asked
    # is remembered for this text alone, so no cell of it stays in memory.
    is_a_field = lru_cache(maxsize=None)(names_a_field)
    held_under = lru_cache(maxsize=None)(kind_of)
    for named in (
        *_tables.keyed(text),
        *(one._replace(name=field_in(one.name, of_a_customer=True)) for one in owned),
        *_tables.in_sql(text),
        *_tables.in_cells(text, is_a_field),
        *(one for one, _ in _markup.named(text, is_a_field, side_by_side=True)),
    ):
        kind = held_under(named.name)
        if kind is not None:
            yield kind, named


#: A surname as a field holds it, with a first name if any: "Żółw", "ŻÓŁW", "Nowak-Lis", "O'Hara",
#: "Szczepan Żółw", "von Linde".
_NAME = r"(?:[A-ZŁŚŻŹĆÓĄĘŃÀ-ÖØ-Þ][^\W\d_]*(?:['\u2019-][^\W\d_]+)*)"
_FULL_NAME = rf"(?:(?:von|van|de|di|la|der)[ \t]+){{0,2}}{_NAME}(?:[ \t]+{_NAME}){{0,2}}"
_WHOLE_NAME = re.compile(_FULL_NAME)
#: What stands in such a field where nobody's name does.
_NOT_A_SURNAME = frozenset(
    _words("""
    anuluj boolean brak char column dalej dodaj dotyczy dowolna dowolne dowolny edytuj empty example
    false field integer kontakt missing mr mrs n nie nieznane nieznany nil none null number object
    optional pan pani podaj pokaz pole prosze przyklad required rozwin string str szukaj tak test
    text true undefined unknown usun uzupelnij varchar wpisz wroc wstecz wybierz wyczysc wymagane
    zamknij zapisz zmien
    all alle any anonim anonymous default deleted demo guest hidden inna inne inny mandatory ogolem
    online other placeholder pozostale pozostali razem redacted remote sample ukryte usunieto
    wszystkie wszyscy zanonimizowano
    """)
)


def is_a_surname(value: str) -> bool:
    """Whether the value of a field for a surname is one, not a type, a remark or another name."""
    return _WHOLE_NAME.fullmatch(value) is not None and is_a_name(value)


def is_a_name(value: str) -> bool:
    """Whether a capitalised value of a field may be a name, of a person, a town or a street."""
    if len(value) < 2:
        return False
    words = key_words(value)
    return bool(words) and words[0] not in _NOT_A_SURNAME and not names_a_field(value)


def full_names(text: str) -> Iterator[tuple[int, int]]:
    """Yield what may be a first name with a surname in a field for somebody: ``osoba``, ``klient``.

    One word there is as often a role or a program, so it takes two or three. Whether they are words
    of a name is for the name guard to tell.
    """
    for kind, named in fields(text):
        if kind == "PERSON" and names_somebody(named.name):
            start, end = _tables.undressed(text, named.start, named.end)
            value = text[start:end].replace("''", "'")
            if " " in value and is_a_surname(value):
                yield start, end


#: "Nazwisko: Żółw", "nazwisko klienta to Żółw", "Imię i nazwisko: Szczepan Żółw", "Surname: Lis".
_SURNAME_FIELD = re.compile(
    r"(?<![\w.])(?i:nazwisko|surname|last[ \t]+name|family[ \t]+name|nachname)"
    r"(?:[ \t]+(?:i[ \t]+imi(?:ę|e|ona)|[^\W\d_A-Z]{3,20})){0,2}"
    rf"(?:[ \t]*:|[ \t]+to(?=[ \t]))[ \t]*(?P<under>\r?\n[ \t]*)?(?P<value>{_FULL_NAME})"
)
#: What may stand after a surname in its field and is no part of it: "Żółw, jun.", "Żółw, dr".
#: White space is read from where it begins: tried from each of 20 000 spaces of a value, the rule
#: took half a minute.
_AFTER_A_SURNAME = re.compile(
    r"(?i)(?:\s?,\s?|(?<!\s)\s+|\s?\()"
    r"(?:(?:jun|jr|junior|sen|sr|senior|m[łl]|st|dr|hab|prof|mgr|in[żz]|lek"
    r"|med|phd|md|mba|esq|ii|iii|iv)\b\.?[ ]?){1,4}\)?$|\s?,$"
)
_WORD = re.compile(r"\S+")
_REST_OF_LINE = re.compile(r"[ \t]*(?=[\r\n]|\Z)")


def surnames(text: str) -> Iterator[tuple[int, int]]:
    """Yield every surname that stands in a field for one, in data or in a form."""
    for kind, named in fields(text):
        if kind != "PERSON" or names_somebody(named.name):
            continue
        value = text[named.start : named.end]
        if is_a_surname(value.replace("''", "'")):  # an apostrophe in SQL
            yield named.start, named.end
            continue
        after = _AFTER_A_SURNAME.search(value)
        if after is not None and is_a_surname(value[: after.start()].replace("''", "'")):
            yield named.start, named.start + after.start()
    for match in _SURNAME_FIELD.finditer(text):
        start, end = match.span("value")
        kept = end
        for number, word in enumerate(_WORD.finditer(text, start, end)):
            # "Nazwisko: Żółw Imię: Szczepan", "Nazwisko: Żółw PESEL 994..." end at the next label
            if number and (names_a_field(word[0]) or text[word.end() : word.end() + 1] == ":"):
                kept = start + len(text[start : word.start()].rstrip())
                break
        if match["under"] and _REST_OF_LINE.match(text, kept) is None:
            continue  # the next line is a sentence or another label, not the value of this one
        if is_a_surname(text[start:kept]):
            yield start, kept
