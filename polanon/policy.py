"""Entity taxonomy and token naming.

Tokens are Polish-labelled on purpose: people read them in previews of what a model was sent, so
``<OSOBA_1>`` tells the Polish readers this library is built for more than ``<PERSON_1>`` would.
"""

from __future__ import annotations

import difflib
import logging
import re
from collections.abc import Iterable
from typing import Literal

logger = logging.getLogger(__name__)

#: Canonical entity type -> token label used in ``<LABEL_n>``.
ENTITY_TYPES: dict[str, str] = {
    "PERSON": "OSOBA",
    "ORG": "FIRMA",
    "LOCATION": "MIEJSCE",
    "PESEL": "PESEL",
    "NIP": "NIP",
    "REGON": "REGON",
    "KRS": "KRS",
    "PL_ID": "DOWOD",
    "PL_PASSPORT": "PASZPORT",
    "DRIVING_LICENCE": "PRAWO_JAZDY",  # a driving licence number after its label, any country
    "IBAN": "IBAN",
    "CREDIT_CARD": "KARTA",
    "EMAIL": "EMAIL",
    "LINK": "LINK",  # a link to a person's profile (LinkedIn, GitHub, ...) or the handle in it
    "PHONE": "TELEFON",
    "POSTAL_CODE": "KOD_POCZTOWY",
    "SECRET": "SEKRET",
    "IP_ADDRESS": "IP",
    "MAC_ADDRESS": "MAC",
    "ADDRESS": "ADRES",
    "PLATE": "REJESTRACJA",
    "VIN": "VIN",
    "DATE": "DATA",
    "BIRTH_DATE": "DATA_URODZENIA",  # a date after a birth label; on even where dates are off
    "TAX_ID": "NR_PODATKOWY",  # a foreign VAT, tax or social security number; Polish ones are NIP
    "COMPANY_ID": "NR_REJESTROWY",  # a foreign company register number, or a Polish BDO number
    "BANK_ACCOUNT": "KONTO",  # an account number that is not an IBAN: Bankgiro, sort code, ...
    "LAND_REGISTER": "KW",  # a land register (księga wieczysta) number
    "PARCEL": "DZIALKA",  # a land parcel's number after its label, or its full TERYT identifier
    "CASE_NUMBER": "SYGNATURA",  # a court, bailiff's, prosecutor's or notarial case number
    "COORDINATES": "GPS",  # a point's latitude and longitude, to a hundred metres or closer
    "KSEF": "KSEF",  # an invoice's number in the National e-Invoice System (KSeF)
    "CASE_REFERENCE": "ZNAK_SPRAWY",  # an office's case reference, or a letter's
    "CONTRACT_NUMBER": "NR_UMOWY",  # a contract's or an insurance policy's number after its label
    "CUSTOMER_NUMBER": "NR_KLIENTA",  # what a firm calls a person by: customer, patient, claim, ...
    "DOCUMENT_NUMBER": "NR_DOKUMENTU",  # a residence card, a vehicle's papers, a foreign ID, ...
    "BUSINESS_DOCUMENT": "DOKUMENT_HANDLOWY",  # an invoice's or an order's number; off by default
    "OTHER": "INNE",  # only produced by the stage-2 judge, for context that identifies someone
}

#: How much of what the language model reads as a name is masked. "normal" leaves out what it
#: reads as a name in English prose, in code and in identifiers, where nearly all of it is
#: ordinary words; "paranoid" masks all of it, for text where a leak costs more than a word the
#: model can no longer read.
Mode = Literal["normal", "paranoid"]
MODES: tuple[Mode, ...] = ("normal", "paranoid")


def check_mode(mode: str) -> None:
    """Raise ValueError for a mode that is neither "normal" nor "paranoid"."""
    if mode not in MODES:
        raise ValueError(f"mode must be 'normal' or 'paranoid', not {mode!r}")


#: Matches a complete token and captures its label and number.
TOKEN_PATTERN = r"<(?P<label>[A-Z_]+)_(?P<n>\d+)>"  # noqa: S105 - a regex, not a secret

#: The word after a person's token that makes it the surname alone: ``<OSOBA_1:nazwisko>``.
SURNAME = "nazwisko"
#: The word after a company's token that makes it the name without the legal form:
#: ``<FIRMA_1:nazwa>`` is "Zielony Dom" where ``<FIRMA_1>`` is "Zielony Dom sp. z o.o.".
COMPANY_NAME = "nazwa"

#: Matches a token with or without a grammatical case after a colon, ``<OSOBA_1:celownik>``, and
#: captures the case too. Masked text holds such a token where a person is named in another case
#: than the form the mapping keeps, and a model may write one in its answer. A person's surname
#: written alone takes the person's token with :data:`SURNAME` in `part`, and its case after it if
#: it needs one: ``<OSOBA_1:nazwisko>``, ``<OSOBA_1:nazwisko:celownik>``. A company's bare name
#: takes the company's token with :data:`COMPANY_NAME` there.
CASED_TOKEN_PATTERN = (
    r"<(?P<label>[A-Z_]+)_(?P<n>\d+)"
    rf"(?::(?P<part>(?i:{SURNAME}|{COMPANY_NAME})))?"
    r"(?::(?P<case>[^\W\d_]+))?>"
)

#: Token label -> canonical entity type, the inverse of :data:`ENTITY_TYPES`.
LABEL_TO_ENTITY: dict[str, str] = {label: entity for entity, label in ENTITY_TYPES.items()}


def token_for(entity_type: str, n: int) -> str:
    """Return the nth token for an entity type, e.g. ``token_for("PERSON", 1) == "<OSOBA_1>"``.

    Raises:
        TypeError: for a type that is not a str, or a number that is not an int.
        ValueError: for a number below zero, or a type that cannot label a token, such as "person":
            nothing would read ``<OSOBA_-1>`` or ``<person_1>`` back as a token.
    """
    if not isinstance(entity_type, str) or not isinstance(n, int) or isinstance(n, bool):
        raise TypeError(
            "token_for takes an entity type and a number, such as token_for('PERSON', 1), not "
            f"{type(entity_type).__name__} and {type(n).__name__}"
        )
    if n < 0:
        raise ValueError(f"a token's number is zero or more, not {n}")
    label = ENTITY_TYPES.get(entity_type)
    if label is None:
        check_label(entity_type)
        label = entity_type
    return f"<{label}_{n}>"


def check_label(entity_type: str) -> None:
    """Raise ValueError for a type that cannot label a token, so that no one would read it back."""
    if entity_type not in ENTITY_TYPES and re.fullmatch("[A-Z_]+", entity_type) is None:
        raise ValueError(
            "the entity type is written in capital letters and underscores, such as 'PERSON' or "
            "'KOD_PROJEKTU'; what was given is not, and may be the value itself"
        )


def entity_type_for_token(token: str) -> str:
    """Return the canonical entity type encoded in a token, or ``UNKNOWN``.

    A token with a case, ``<OSOBA_1:celownik>``, and a surname's token, ``<OSOBA_1:nazwisko>`` or
    ``<OSOBA_1:nazwisko:celownik>``, which a mapping holds as a key, have their person's type, as
    restoring reads them. A word after the colon that names no case makes the string no token:
    ``<OSOBA_1:Kowalski>`` is text.
    """
    if not isinstance(token, str):
        raise TypeError(f"a token is a str, such as '<OSOBA_1>', not {type(token).__name__}")
    match = re.fullmatch(CASED_TOKEN_PATTERN, token)
    if match is None:
        return "UNKNOWN"
    if match.group("case") is not None:
        # Imported here: the inflection module imports what imports this one.
        from polanon._inflection import case_of

        if case_of(match.group("case")) is None:
            return "UNKNOWN"
    return LABEL_TO_ENTITY.get(match.group("label"), "UNKNOWN")


def enabled_entities(policy_csv: str) -> set[str]:
    """Parse a list of entity types split by commas or semicolons, as a settings field stores it.

    A type is read as :func:`entity_type_named` reads it: in any letter case, or by the label of
    its tokens. Names that are not entity types are dropped, so the result can go straight to
    ``Anonymizer(enabled=...)``. Each dropped name is a warning in the log of ``polanon.policy``, by
    its place in the list and with the type that was probably meant: after "emial" e-mails go out in
    clear. The name itself is not logged, as nobody knows what was typed into the field.

    Raises:
        TypeError: for anything but a text, such as a list or a setting that is not there.
        ValueError: when the list names something but no entity type: the empty set it would give
            switches masking off without a word. An empty list gives the empty set.
    """
    if not isinstance(policy_csv, str):
        raise TypeError(
            f"enabled_entities reads a text such as 'PESEL, NIP', not {type(policy_csv).__name__}: "
            "a list of types goes to Anonymizer(enabled=...) as it is"
        )
    names = [name.strip() for name in re.split("[,;]", policy_csv) if name.strip()]
    found: set[str] = set()
    dropped: list[tuple[int, str]] = []
    for place, name in enumerate(names, start=1):
        try:
            found.add(entity_type_named(name))
        except ValueError:
            dropped.append((place, name))
    if names and not found:
        raise ValueError(
            f"no entity type in {policy_csv!r}, so nothing would be masked"
            f"{_the_types(*names)}, with their tokens' labels, are {_TYPE_NAMES}"
        )
    for place, name in dropped:
        logger.warning(
            "enabled_entities: name %d of %d is no entity type and was dropped, so nothing is "
            "masked for it.%s",
            place,
            len(names),
            _meant(name),
        )
    return found


def _meant(*names: str) -> str:
    """Ask whether the types close to misspelt names were meant; empty when none is close."""
    known = [*ENTITY_TYPES, *LABEL_TO_ENTITY]
    close = [_closest(name.upper(), known) for name in names]
    meant = ", ".join(dict.fromkeys(name for name in close if name is not None))
    return f" Did you mean {meant}?" if meant else ""


def _the_types(*names: str) -> str:
    """Start the list of the types, after the question which of them was meant, if any is close."""
    meant = _meant(*names)
    return f".{meant} The types" if meant else "; the types"


def _closest(name: str, known: Iterable[str]) -> str | None:
    """Return the known name a misspelt one was probably meant to be, or None."""
    close = difflib.get_close_matches(name, list(known), n=1, cutoff=0.75)
    return close[0] if close else None


#: Every entity type with the label of its tokens where the two differ, as a message lists them.
_TYPE_NAMES = ", ".join(
    entity if label == entity else f"{entity} ({label})" for entity, label in ENTITY_TYPES.items()
)


def entity_type_named(name: str) -> str:
    """Return the entity type `name` stands for: the type itself or the label of its tokens.

    Letter case does not matter, so ``"COORDINATES"``, ``"coordinates"`` and ``"GPS"`` all give
    ``"COORDINATES"``, as the command line's ``--skip`` takes them.

    Raises:
        TypeError: for a name that is not a str.
        ValueError: for a name that is neither, with every name that is.
    """
    if not isinstance(name, str):
        raise TypeError(f"an entity type is named by a str, not {type(name).__name__}")
    wanted = name.strip().upper()
    entity = wanted if wanted in ENTITY_TYPES else LABEL_TO_ENTITY.get(wanted)
    if entity is None:
        raise ValueError(
            f"{name!r} is no entity type{_the_types(name)}, with their tokens' labels, "
            f"are {_TYPE_NAMES}"
        )
    return entity
