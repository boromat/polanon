"""A company named again without its legal form: "Zielony Dom" after "Zielony Dom sp. z o.o.".

A contract writes the whole name once and the bare one from then on. The legal form is what the
rules know a company by, so "Zielony Dom zapłaci karę" went out in the clear beside the token of the
company it names. Once the whole name is masked, the bare one is looked for as well, and it takes
the company's token with "nazwa" after it, ``<FIRMA_1:nazwa>``: one company to the model, and
restoring gives back the name alone, as the text wrote it.

What is an ordinary word must stay one. Every firm called "Dom sp. z o.o." would otherwise make a
company of each "dom" in the text, so:

- a bare name of two words or more counts where each word has the capital the company's has, or the
  whole name is in capitals; "zielony dom" in lowercase is a green house;
- a bare name of one word counts only if it is no common word, "Dom", "Bank" or "Partner", and only
  where it reads as a name: inside a sentence where its capital tells one, written in capitals
  among words that are not, or anywhere with a capital if no Polish word is written so, "Budex".

A name the wrong side of these rules goes out as it did before. So does one in another case,
"Zielonego Domu", but for an ending glued to the name, "Budexu", which gets a token of its own.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import cache, lru_cache

from polanon._matching import Haystack, Ranges, reading, skeleton
from polanon._quotes import QUOTATION_MARKS, unquoted
from polanon.allowlist import WELL_KNOWN_NAMES
from polanon.guards.company_pl import _PARTY, _SUFFIX_FORMS
from polanon.guards.names_pl import (
    _NOT_NAMES,
    HONORIFICS,
    NAME_FORMS,
    capital_tells_a_name,
    decline_feminine,
    decline_masculine,
    fold,
)

#: The legal forms of other countries, as the international guard takes them after a name.
_FOREIGN_FORMS = (
    r"Inc|Incorporated|Corp|Corporation|Ltd|LTD|Limited|L\.?L\.?C|LLP|PLC|plc"
    r"|GmbH(?:[ ]?&[ ]?Co\.?[ ]?KG)?|AG|KGaA|KG|OHG|e\.K|SE|S\.?A\.?R\.?L|SAS|S\.p\.A|S\.r\.l|S\.L"
    r"|B\.?V|N\.?V|AB|Lda|Ltda|ASA|A/S|ApS|Oyj?|s\.r\.o|a\.s|Kft|Zrt|d\.o\.o"
)
_WHOLE_NAME = re.compile(rf"(?P<name>\S.*?)[ ,]+(?:{_SUFFIX_FORMS}|SA|{_FOREIGN_FORMS})\.?\Z")
#: A name quoted among other words: 'Przedsiębiorstwo Handlowe „Zielony Dom”'.
_MARKS = re.escape("".join(sorted(QUOTATION_MARKS - {"'", "\u2019"})))
_QUOTED_INSIDE = re.compile(rf"[{_MARKS}]([^{_MARKS}]{{2,60}})[{_MARKS}]")
#: What a sentence calls the company before its name, which the rule takes for a word of it:
#: "Pozwana Budex sp. z o.o.".
_CALLED = re.compile(
    rf"(?:{_PARTY}|Pozwan[yaeą]|Pow[oó]d(?:ka)?|Spółka|Wierzyciel(?:ka)?|Dłużni(?:k|czka)"
    r"|Wnioskodawc[ay]|Uczestni(?:k|czka)|Zarząd|Prezes|Pracodawca)[ ]+(?=\S)"
)
_WORD = re.compile(r"[^\W_]+")
_SHORTEST_NAME = 3

#: Ordinary words a firm of one word is called by, which a text says of other things as well.
_COMMON_MASCULINE = """
    akcent alfa atut azyl bank bazar biznes budynek bufet dach dom druk dwór dworek dystrybutor
    ekspert fach fundusz gość grunt hotel handel horyzont instytut kapitał klient klub kompas
    komfort komputer koncept kontrakt kredyt kurier las lider lokal magazyn market mebel młyn most
    motor najemca nadawca oddział odbiorca ogród park partner patron pensjonat plan płatnik port
    portal pracownik producent profil profit progres projekt prezes prym punkt raport remont
    rolnik rower rozwój rynek salon samochód sejf serwis sezon sklep skarb skład sponsor sport
    sprzęt standard start statut styl sukces system szpital świat tartak teatr telefon tor towar
    transport trend urząd warsztat właściciel wzór zakład zamek zarząd zawód zespół zysk
"""
_COMMON_FEMININE = """
    agencja akademia apteka biblioteka budowa cegielnia centrala droga drukarnia energia era farma
    fabryka firma fundacja galeria gmina grupa hala hurtownia idea informatyka inwestycja jakość
    kamienica kancelaria karczma klinika kopalnia korona księgarnia kuchnia logistyka marka meta
    nieruchomość nowa oferta oaza opieka ochrona piekarnia poczta podróż polisa polska pralnia
    praca promocja przychodnia przyszłość restauracja rodzina scena sieć spółka spółdzielnia
    stacja stocznia strefa strona szansa szkoła tradycja turystyka uczelnia umowa unia usługa
    wspólnota woda wizja ziemia
"""
#: Words of no such declension, and towns and months, which a capital tells as what they are.
_COMMON_OTHER = """
    auto biuro centrum consulting forum inne internet logo media miasto nasze nowe przedsiebiorstwo
    studio szkolenia towarzystwo ubezpieczenia uslugi wydawnictwo zdrowie inwestor wykonawca
    dostawca sprzedawca nabywca kupujacy zamawiajacy zleceniodawca zleceniobiorca kontrahent
    wynajmujacy kredytobiorca pozyczkodawca pozyczkobiorca leasingodawca leasingobiorca
    ubezpieczyciel pracodawca wierzyciel dluznik powod pozwany pozwana strony sad sady
    interpol monopol symbol metropol expo taxi
    warszawa krakow lodz wroclaw poznan gdansk gdynia sopot szczecin bydgoszcz lublin bialystok
    katowice rzeszow torun kielce olsztyn opole radom gliwice zabrze bytom slask mazowsze pomorze
    europa niemcy francja czechy ukraina
    styczen luty marzec kwiecien maj czerwiec lipiec sierpien wrzesien pazdziernik listopad grudzien
"""

#: What makes a word one no Polish text has but as a name: a letter Polish does not write with,
#: "Budex", a capital or a digit inside, "DomoTech", or an ending firms give themselves.
_FOREIGN_LETTER = re.compile(r"[xvqXVQ]")
_INNER = re.compile(r"[a-ząćęłńóśźż][A-ZĄĆĘŁŃÓŚŹŻ]|\d")
_COINED_ENDING = re.compile(r"(?i:[^\W\d_]{3,}(?:bud|pol|plast|tech|trans))\Z")

#: The case endings glued to a name that ends in a consonant: "Budexu", "Budexem", "Kasztanowi".
_CASE_ENDING = re.compile(r"(?:owi|iem|em|ie|a|u)(?![^\W_])")
_CONSONANT = re.compile(r"[^\W\d_aąeęioóuy]\Z")
#: How much of a line around a name in capitals is read to tell whether the line shouts.
_LINE_REACH = 60


@cache
def _common_words() -> frozenset[str]:
    declined = [decline_masculine(word) for word in _COMMON_MASCULINE.split()]
    declined += [decline_feminine(word) for word in _COMMON_FEMININE.split()]
    words = {fold(form) for forms in declined for form in forms}
    words.update(fold(word) for word in (_COMMON_MASCULINE + _COMMON_FEMININE).split())
    return frozenset(words | set(_COMMON_OTHER.split()) | _NOT_NAMES | set(HONORIFICS))


_WELL_KNOWN = frozenset(fold(name) for name in WELL_KNOWN_NAMES)

#: How many companies the bare name stays worked out for, as many as the parts of the values.
_NAMED_VALUES = 65_536


@lru_cache(maxsize=_NAMED_VALUES)
def company_name(value: str) -> str | None:
    """Return the name of a company without its legal form, or None for one not to look for.

    "Zielony Dom" of "Zielony Dom sp. z o.o.", "Budex" of "Pozwana Budex S.A.". None for a value
    with no legal form after the name, for a common word, a first name and a name everybody knows.
    """
    whole = _WHOLE_NAME.match(reading(value))
    if whole is None:
        return None
    name = whole["name"].strip(" ,")
    quoted = _QUOTED_INSIDE.search(name)
    name = unquoted(quoted[1] if quoted is not None else name).strip(" ,")
    called = _CALLED.match(name)
    if called is not None:
        name = name[called.end() :]
    words = _WORD.findall(name)
    if not words or not name[0].isalnum() or fold(name) in _WELL_KNOWN:
        return None
    if len(words) == 1 and (
        len(name) < _SHORTEST_NAME
        or name.isdigit()
        or fold(name) in _common_words()
        or fold(name) in NAME_FORMS
    ):
        return None
    return name if any(char.isupper() for char in name) else None


@dataclass
class CompanyNames:
    """The bare names of the companies a conversation masks, each with what to mask it as."""

    #: The first word of a name, folded -> the names that start so, the longest first.
    names: dict[str, tuple[tuple[str, str], ...]] = field(default_factory=dict)

    def __bool__(self) -> bool:
        """Return whether there is any name to look for."""
        return bool(self.names)

    def copy(self) -> CompanyNames:
        """Return the same names, to add those of one text to."""
        return CompanyNames(self.names.copy())

    def add(self, name: str, payload: str, *, instead: bool = False) -> None:
        """Add a name, unless it is held as it is written; with `instead` it takes this payload."""
        first = _WORD.search(skeleton(name))
        if first is None:
            return
        held = self.names.get(first[0], ())
        same = [pair for pair in held if pair[0] == name]
        if same and not instead:
            return
        others = [pair for pair in held if pair not in same]
        # The longest first: "Zielony Dom Plus" before "Zielony Dom".
        self.names[first[0]] = tuple(
            sorted([*others, (name, payload)], key=lambda pair: -len(pair[0]))
        )

    def holds(self, value: str, *, declined: bool = False) -> bool:
        """Return whether `value` is one of the names, in whatever letter case.

        With `declined`, so is one with a case ending glued on, "Budexu".
        """
        folded = skeleton(reading(value))
        first = _WORD.match(folded)
        if first is None:
            return False
        held = [*self.names.get(first[0], ()), *(self._declined(first[0]) if declined else ())]
        return any(
            skeleton(name) == folded
            or (declined and _end_of(folded, 0, skeleton(name)) == len(folded))
            for name, _ in held
        )

    def found_in(
        self,
        haystack: Haystack,
        tokens: Iterable[tuple[int, int]],
        masked: Iterable[tuple[int, int]],
    ) -> list[tuple[int, int, str]]:
        """Return where a text has the names, as ``(start, end, payload)`` in the original.

        Args:
            haystack: the text, prepared.
            tokens: ranges of the original to step around.
            masked: ranges that are masked already. A name that holds one whole and is longer
                takes it in, "Nowak" of "Nowak Handel"; any other overlap is left as it is.
        """
        if not self.names:
            return []
        masked = list(masked)
        blocked, inside = Ranges.joined(tokens), Ranges.joined(masked)
        found: list[tuple[int, int, str]] = []
        around: str | None = None
        cursor = 0
        for word in _WORD.finditer(haystack.folded):
            start = word.start()
            if start < cursor:
                continue
            names = self.names.get(word[0]) or tuple(self._declined(word[0]))
            # A spelling held as it is written has a token of its own, "ZIELONY DOM".
            for name, payload in sorted(
                names,
                key=lambda pair: (
                    -len(pair[0]),
                    not haystack.text.startswith(pair[0], start),
                ),
            ):
                end = _end_of(haystack.folded, start, skeleton(name))
                if end is None:
                    continue
                place = haystack.to_original(start, end)
                if blocked.overlaps(*place) or not inside.only_inside(*place):
                    continue
                if around is None:
                    around = haystack.without(masked)
                if _reads_as(haystack.text, around, start, end, name):
                    found.append((*place, payload))
                    cursor = end
                    break
        return found

    def _declined(self, word: str) -> Iterator[tuple[str, str]]:
        """Yield the names of one word that `word` is with an ending glued on."""
        for size in range(len(word) - 1, max(len(word) - 4, _SHORTEST_NAME - 1), -1):
            for name, payload in self.names.get(word[:size], ()):
                if len(name) == size:
                    yield name, payload


def _end_of(folded: str, start: int, name: str) -> int | None:
    """Return where a name that starts at `start` ends, with a case ending glued on, or None."""
    if not folded.startswith(name, start):
        return None
    end = start + len(name)
    if end == len(folded) or not folded[end].isalnum():
        return end
    if _CONSONANT.search(name) is None:
        return None
    ending = _CASE_ENDING.match(folded, end)
    return None if ending is None else ending.end()


def _reads_as(text: str, around: str, start: int, end: int, name: str) -> bool:
    """Return whether the words at `start`..`end` of `text` are the company, not the words it is of.

    `around` is the text with what is masked written over, to read the words beside it in.
    """
    written = text[start : start + len(name)]
    initials = [match.start() for match in _WORD.finditer(name) if len(match[0]) > 1]
    if any(name[at].isupper() and not written[at].isupper() for at in initials):
        return False
    if len(_WORD.findall(name)) > 1:
        return True
    if name[0].islower() and written != name:
        return False  # "eBudex"
    if _is_coined(name):
        return True
    if written.isupper():
        line = around[max(0, start - _LINE_REACH) : start] + around[end : end + _LINE_REACH]
        return any(char.islower() for char in line)
    return capital_tells_a_name(around, start, end)


def _is_coined(name: str) -> bool:
    return any(
        pattern.search(name) is not None for pattern in (_FOREIGN_LETTER, _INNER, _COINED_ENDING)
    )


def forget() -> None:
    """Drop the names worked out for the latest companies, and the companies with them."""
    company_name.cache_clear()
