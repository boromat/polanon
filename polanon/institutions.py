"""The names of Polish courts, prosecutors' offices and public authorities, kept readable.

A court, its department or a tax office identifies nobody, and a model drafting a letter to one
needs its name. The Polish language model tags such names as organisations, so "Sąd Rejonowy w
Rzeszowie, I Wydział Cywilny" went out as "<FIRMA_1>, <FIRMA_2>", and the model could no longer
tell which court a pleading goes to. The pipeline finds these names and removes what a guard or the
judge flagged inside one, within four limits:

* only organisations and places are removed, and what the judge reads as context, never a person:
  "sędzia Jan Nowak" and "komornik Anna Kowalska" stay masked;
* never an identifier: a case number, a land register or a PESEL next to a court stays masked;
* a detection is removed only when it lies wholly inside the name: a company whose name holds
  one, "Urząd Skarbowy Consulting Sp. z o.o.", stays masked whole, and so does whatever a guard
  read across the name's end;
* the denylist and what a search index already holds a token for stay masked.

A name is read word by word, and every word of it but the town comes from the closed list below,
in all its cases, with or without Polish letters and in any letter case, so nothing but those words
can hide in one. The town is the one word from outside: the word with a capital letter after "w",
"we" or "dla", or after "Miasta" or "Gminy", or a district joined with a hyphen, "Gdańsk-Północ".
A second and a third word of a town, "Nowym Targu" or "Gorzowie Wielkopolskim", come from a list
as well, so a person named after the town ends the name there. A word that runs on into a code,
"GK" of "GK.6730.123.2024", is no town, and a word in capitals is one only in a name written in
capitals, "SĄD REJONOWY W RZESZOWIE".

By default the town stays masked where a guard found one, as a place: "Sąd Rejonowy w
<MIEJSCE_1>". A court sits where the parties live, so its town tells where to look for them, and
annotated Polish corpora mark it as a town. ``"readable_with_town"`` leaves it readable as well.
In both, a town that is a place masked elsewhere in the text or the conversation stays masked, in
whichever grammatical case either writes it: "84-230 Rumia" in an address masks the "Rumi" of
"Urząd Miasta Rumi", also where no guard found it (see :func:`towns_of_places`).
"""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from polanon._matching import Ranges, reading
from polanon._places import same_town
from polanon._view import View
from polanon.allowlist import PROTECTED_SOURCES
from polanon.guards.names_pl import fold
from polanon.types import Span

#: What the names of courts, prosecutors' offices and public authorities become. "readable" leaves
#: them readable but for the town in them, which stays masked as a place where a guard found it;
#: "readable_with_town" leaves the town readable too; "masked" masks them as any organisation. A
#: town that is a place masked elsewhere stays masked in the first two, in any grammatical case.
Institutions = Literal["readable", "readable_with_town", "masked"]
INSTITUTION_MODES: tuple[Institutions, ...] = ("readable", "readable_with_town", "masked")

#: Entity types that may be removed inside an institution's name. A person and every identifier are
#: absent on purpose.
READABLE_TYPES = frozenset({"ORG", "LOCATION", "OTHER"})


def check_institutions(value: str) -> None:
    """Raise ValueError for a value that is none of :data:`INSTITUTION_MODES`."""
    if value not in INSTITUTION_MODES:
        choices = ", ".join(repr(mode) for mode in INSTITUTION_MODES)
        raise ValueError(f"institutions must be one of {choices}, not {value!r}")


# ---------- the words institutions are named with ----------


def _folded(block: str) -> frozenset[str]:
    """The words of `block`, folded: lowercase and without Polish letters."""
    return frozenset(fold(word) for word in block.split())


_HARD_ENDINGS = ("y", "ego", "emu", "ym", "a", "ej", "ą", "e", "ych", "ymi")
_SOFT_ENDINGS = ("i", "iego", "iemu", "im", "a", "iej", "ą", "ie", "ich", "imi")


def _adjectives(block: str) -> frozenset[str]:
    """Every form of the adjectives of `block`, given in the masculine nominative, folded."""
    forms: set[str] = set()
    for word in block.split():
        endings = _SOFT_ENDINGS if word.endswith("i") else _HARD_ENDINGS
        forms.update(fold(word[:-1] + ending) for ending in endings)
    return frozenset(forms)


#: The nouns an institution's name starts with, in their cases.
_HEAD_FORMS: dict[str, tuple[str, ...]] = {
    "sąd": (
        "sąd", "sądu", "sądowi", "sądem", "sądzie", "sądy", "sądów", "sądom", "sądami", "sądach",
    ),
    "trybunał": ("trybunał", "trybunału", "trybunałowi", "trybunałem", "trybunale"),
    "prokuratura": (
        "prokuratura", "prokuratury", "prokuraturze", "prokuraturę", "prokuraturą", "prokuraturo",
    ),
    "urząd": ("urząd", "urzędu", "urzędowi", "urzędem", "urzędzie", "urzędy", "urzędów"),
    "starostwo": ("starostwo", "starostwa", "starostwu", "starostwem", "starostwie"),
    "wydział": ("wydział", "wydziału", "wydziałowi", "wydziałem", "wydziale", "wydziały"),
    "komornik": ("komornik", "komornika", "komornikowi", "komornikiem", "komorniku"),
    "izba": ("izba", "izby", "izbie", "izbę", "izbą"),
    "kolegium": ("kolegium",),
    "komenda": ("komenda", "komendy", "komendzie", "komendę", "komendą"),
    "ministerstwo": (
        "ministerstwo", "ministerstwa", "ministerstwu", "ministerstwem", "ministerstwie",
    ),
    "inspektorat": (
        "inspektorat", "inspektoratu", "inspektoratowi", "inspektoratem", "inspektoracie",
    ),
    "inspekcja": ("inspekcja", "inspekcji", "inspekcję", "inspekcją"),
    "rejestr": ("rejestr", "rejestru", "rejestrowi", "rejestrem", "rejestrze"),
    "zakład": ("zakład", "zakładu", "zakładowi", "zakładem", "zakładzie"),
    "kasa": ("kasa", "kasy", "kasie", "kasę", "kasą"),
}  # fmt: skip
_HEADS: dict[str, str] = {fold(form): head for head, forms in _HEAD_FORMS.items() for form in forms}

#: Heads that name an institution with no other word: "Sąd oddalił powództwo". The rest need one,
#: and "Komornik" is a surname too, so it needs "Sądowy" or "przy" and a court. Alone, a head is
#: written with its Polish letters: "w sadzie rosną jabłonie" is an orchard.
_BARE_HEADS = frozenset({"sąd", "trybunał", "prokuratura", "urząd", "starostwo"})
_SPELLED_HEADS = frozenset(form for head in _BARE_HEADS for form in _HEAD_FORMS[head])

#: Heads that are ordinary nouns but for the word after them: "Zakład Ubezpieczeń Społecznych",
#: "Kasa Rolniczego Ubezpieczenia Społecznego".
_HEAD_NEEDS = {"zakład": "ubezpieczen", "kasa": "rolniczego"}

#: Abbreviations written for a court or an authority, in these letters exactly.
_ABBREVIATIONS = frozenset(
    {"SN", "NSA", "WSA", "TK", "TSUE", "ETPC", "ETPCz", "SKO", "RIO", "KIO", "UOKiK", "UODO"}
)
#: Abbreviations that are a court only before its town, and not after a name: "SA w Krakowie" in
#: "wyrokiem SA w Krakowie" is the court of appeal, in "Orlen SA w Płocku" a company's legal form.
_ABBREVIATIONS_BEFORE_A_TOWN = frozenset({"SR", "SO", "SA"})

#: Adjectives written before the head: "Naczelny Sąd Administracyjny", "Pierwszy Mazowiecki Urząd
#: Skarbowy", "Samorządowe Kolegium Odwoławcze".
_BEFORE_HEAD = _adjectives(
    """
        naczelny wojewódzki wojskowy europejski główny krajowy regionalny samorządowy powiatowy
        miejski gminny okręgowy państwowy centralny stołeczny
        pierwszy drugi czwarty piąty szósty siódmy ósmy dziewiąty dziesiąty jedenasty dwunasty
        mazowiecki śląski lubelski wielkopolski dolnośląski małopolski pomorski opolski
        podkarpacki podlaski świętokrzyski łódzki kujawsko-pomorski warmińsko-mazurski
        zachodniopomorski lubuski
        """
) | _folded("trzeci trzeciego trzeciemu trzecim trzecia trzeciej trzecią")

#: Words written after the head, the adjectives in every case and the nouns as such names hold
#: them: "Rejonowy", "Ksiąg Wieczystych", "Pracy i Ubezpieczeń Społecznych", "Ochrony Danych
#: Osobowych", "Sprawiedliwości Unii Europejskiej".
_AFTER_HEAD = _adjectives(
    """
        rejonowy okręgowy apelacyjny najwyższy administracyjny konstytucyjny wojskowy garnizonowy
        polubowny arbitrażowy gospodarczy rodzinny karny cywilny grodzki upadłościowy
        restrukturyzacyjny penitencjarny odwoławczy wizytacyjny rejestrowy wykonawczy egzekucyjny
        dyscyplinarny ogólnoadministracyjny finansowy sądowy wieczysty społeczny krajowy
        regionalny generalny europejski skarbowy celno-skarbowy wojewódzki marszałkowski miejski
        gminny statystyczny patentowy morski celny stołeczny osobowy elektroniczny kolejowy
        publiczny techniczny leczniczy medyczny biobójczy powiatowy obrachunkowy nadzwyczajny
        zawodowy narodowy wewnętrzny zagraniczny państwowy budowlany pożarny graniczny sanitarny
        główny weterynaryjny handlowy rolniczy obywatelski
        """
) | _folded(
    """
        pracy ubezpieczeń ubezpieczenia ksiąg rejestru zastawów stanu miasta gminy dzielnicy
        ochrony danych konkurencji konsumentów komunikacji regulacji energetyki transportu
        lotnictwa zamówień dozoru spraw cudzoziemców nieletnich wykonywania wykonywaniem orzeczeń
        nadzoru administracji kontroli odpowiedzialności sprawiedliwości unii praw człowieka
        środowiska architektury budownictwa geodezji kartografii katastru gospodarki
        nieruchomościami podatków opłat finansów policji zdrowia cyfryzacji edukacji nauki
        rolnictwa rozwoju technologii infrastruktury klimatu kultury dziedzictwa obrony rodziny
        polityki funduszy aktywów sportu turystyki energii przemysłu ewidencji ludności dowodów
        oświaty straży wyrobów produktów rejestracji
        oddział oddziału oddziałowi oddziałem oddziale ds
        """
)

#: Words after which the town follows with no preposition: "Urząd Miasta Torunia", "Urząd Gminy
#: Kłodawa", "Urząd Miasta Stołecznego Warszawy".
_TOWN_AFTER = _folded("miasta gminy dzielnicy stołecznego m.st.")

#: Words that join the words after the head: "Pracy i Ubezpieczeń Społecznych", "Nadzoru nad
#: Wykonywaniem Orzeczeń", "do Spraw Cudzoziemców".
_JOINING = frozenset({"i", "oraz", "nad", "do"})

#: Abbreviations among those words, written with a full stop after them: "ds. Cudzoziemców".
_WITH_A_STOP = frozenset({"ds"})

#: The words that may continue a town's name after its first word, in every case: the regions and
#: sizes of "Gorzowie Wielkopolskim", "Białej Podlaskiej", "Brzegu Dolnym", "Kazimierzy Wielkiej",
#: and the nouns of "Nowym Targu", "Zielonej Górze", "Stalowej Woli", "Nowej Soli".
_TOWN_CONTINUATION = _adjectives(
    """
    wielkopolski mazowiecki lubelski gdański trybunalski śląski podlaski górniczy kujawski
    pomorski odrzański krajeński lubuski kłodzki sądecki opolski kaszubski warmiński chełmiński
    lubawski świętokrzyski małopolski rawski dolnośląski wielki dolny górny królewski kościelny
    """
) | _folded(
    """
    góra góry górze górę górą gór górach targ targu targiem sącz sącza sączu sączem dwór dworu
    dworze dworem miasto miasta mieście miastem wola woli wolę wolą sól soli zdrój zdroju
    zdrojem wieś wsi wsią huta huty hucie hutę hutą
    """
)
#: Abbreviated regions after a town, written with a full stop: "Gorzowie Wlkp.".
_TOWN_ABBREVIATIONS = _folded("wlkp maz śl lub pom kuj")

#: Words before a town: "w Rzeszowie", "we Wrocławiu", "dla Krakowa-Śródmieścia".
_IN = frozenset({"w", "we"})
_FOR = "dla"

#: What may stand between two parts of one institution's name: "Sąd Rejonowy w Rzeszowie, I
#: Wydział Cywilny", "Komornik Sądowy przy Sądzie Rejonowym", "II Wydział Karny Sądu Okręgowego".
_JOINED_PARTS = re.compile(r"[ \t]+|,[ \t]*|[ \t]+(?i:przy)[ \t]+")
_BY_PRZY = re.compile(r"[ \t]+(?i:przy)[ \t]+")

#: A word, with hyphens inside it, "Kędzierzynie-Koźlu"; "m.st." of the capital; a number; or any
#: other character.
_TOKEN = re.compile(r"m\.[ ]?st\.|[^\W\d_]+(?:-[^\W\d_]+)*|\d+|\S")
_ROMAN = re.compile(r"[IVXL]{1,7}")
_SPACES = re.compile(r"[ \t]+")

#: Texts without a word that starts like a head hold no institution, and are not read further.
_HINT = re.compile(
    r"(?i:\b(?:s[aą]d|trybuna|prokurat|urz[aąeę]d|starostw|wydzia|komornik|izb[aąeęy]|kolegium"
    r"|komend|ministerstw|inspek|rejestr|zak[lł]ad|kas[aąeęy]\b))"
    r"|\b(?:SN|NSA|WSA|TK|TSUE|ETPCz?|SKO|RIO|KIO|UOKiK|UODO|SR|SO|SA)\b"
)


# ---------- reading the names ----------


@dataclass(frozen=True)
class Institution:
    """An institution's name in a text, and where its town stands in it."""

    start: int
    end: int
    towns: tuple[tuple[int, int], ...] = ()


@dataclass(frozen=True)
class _Token:
    start: int
    end: int
    text: str
    folded: str


@dataclass
class _Part:
    """One part of a name, such as "Komornik Sądowy" or "Sądzie Rejonowym w Kielcach"."""

    start: int
    end: int
    towns: list[tuple[int, int]]
    #: The index of the first token after the part.
    after: int = 0
    #: Only a name when "przy" and a court follow it: "Komornik przy Sądzie Rejonowym".
    needs_przy: bool = False


def find_institutions(text: str) -> list[Institution]:
    """Return the names of courts, prosecutors' offices and public authorities in `text`.

    The parts of one name that follow each other, "Sąd Rejonowy w Rzeszowie, I Wydział Cywilny",
    come back as one institution, in order and apart from each other.
    """
    if _HINT.search(text) is None:
        return []
    tokens = [
        _Token(match.start(), match.end(), match[0], fold(match[0].replace(" ", "")))
        for match in _TOKEN.finditer(text)
    ]
    parts: list[_Part] = []
    index = 0
    while index < len(tokens):
        floor = parts[-1].after if parts else 0
        found = _part_at(text, tokens, index, floor)
        if found is None:
            index += 1
            continue
        parts.append(found)
        index = found.after
    return _joined(text, parts)


def _part_at(text: str, tokens: list[_Token], index: int, floor: int) -> _Part | None:
    """Return the part of a name whose head is the token at `index`, or None when it heads none.

    `floor` is the index of the first token after the part before it, which this one may not
    reach back over.
    """
    token = tokens[index]
    head = _HEADS.get(token.folded)
    abbreviation = token.text in _ABBREVIATIONS or token.text in _ABBREVIATIONS_BEFORE_A_TOWN
    if head is None and not abbreviation:
        return None
    first = index if abbreviation else _first_word(text, tokens, index, floor)
    end, described, town_follows = _described(text, tokens, index + 1)
    if head in _HEAD_NEEDS and (not described or tokens[index + 1].folded != _HEAD_NEEDS[head]):
        return None
    shouted = token.text.isupper()
    towns, end = _towns(text, tokens, end, described or abbreviation, town_follows, shouted)
    if token.text in _ABBREVIATIONS_BEFORE_A_TOWN and (not towns or _after_a_name(tokens, index)):
        return None
    bare = head in _BARE_HEADS and token.text.lower() in _SPELLED_HEADS
    named = described or abbreviation or first < index or bare
    if not named and head != "komornik":
        return None
    return _Part(tokens[first].start, tokens[end - 1].end, towns, end, needs_przy=not named)


def _first_word(text: str, tokens: list[_Token], index: int, floor: int) -> int:
    """Return where the words before the head start: "Naczelny", "Pierwszy Mazowiecki", "II"."""
    first = index
    while first > floor and index - first < 3 and _adjacent(text, tokens[first - 1], tokens[first]):
        before = tokens[first - 1]
        if before.folded in _BEFORE_HEAD:
            first -= 1
        elif _ROMAN.fullmatch(before.text):
            return first - 1
        else:
            break
    return first


def _described(text: str, tokens: list[_Token], index: int) -> tuple[int, bool, bool]:
    """Read the words after the head, which starts right before `index`.

    Returns:
        The index after the last of them, whether there was one, and whether a town follows the
        last one without a preposition, as after "Miasta".
    """
    start = end = index
    town_follows = False
    while index < len(tokens) and _adjacent(text, tokens[index - 1], tokens[index]):
        token = tokens[index]
        if token.folded in _AFTER_HEAD or token.folded in _TOWN_AFTER:
            index += 1
            if token.folded in _WITH_A_STOP and _stop_after(tokens, index):
                index += 1
            end = index
            town_follows = token.folded in _TOWN_AFTER
        elif token.folded in _JOINING or _ROMAN.fullmatch(token.text):
            index += 1  # kept only when a word of the name follows
        else:
            break
    return end, end > start, town_follows


def _towns(
    text: str,
    tokens: list[_Token],
    index: int,
    described: bool,
    town_follows: bool,
    shouted: bool,
) -> tuple[list[tuple[int, int]], int]:
    """Read the town after the words of a name, where one stands, and return the index after it.

    "Urząd Miasta Torunia" names its town right after "Miasta"; "Sąd Rejonowy Gdańsk-Północ w
    Gdańsku" a district with a hyphen and then its town, "Sąd Rejonowy dla Krakowa-Śródmieścia w
    Krakowie" its district after "dla". A name with no word after its head takes no town:
    "w sądzie w Rzeszowie" names a place, not a court. A town is written in capitals only where
    the name is, as a letterhead writes "SĄD REJONOWY W RZESZOWIE", so "GK" of "Urzędu Miasta
    GK.6730.123.2024" is no town.
    """
    towns: list[tuple[int, int]] = []
    if town_follows:
        town = _town_at(text, tokens, index, shouted)
        if town is not None:
            towns.append((tokens[index].start, tokens[town - 1].end))
            index = town
    if not described:
        return towns, index
    if not towns and _adjacent_at(text, tokens, index) and _district(text, tokens[index], shouted):
        town = _continued(text, tokens, index + 1, shouted)
        towns.append((tokens[index].start, tokens[town - 1].end))
        index = town
    for preposition in ({_FOR}, _IN):
        if _adjacent_at(text, tokens, index) and tokens[index].folded in preposition:
            town = _town_at(text, tokens, index + 1, shouted)
            if town is not None:
                towns.append((tokens[index + 1].start, tokens[town - 1].end))
                index = town
    return towns, index


def _town_at(text: str, tokens: list[_Token], index: int, shouted: bool) -> int | None:
    """Return the index after a town that starts at `index`, or None when no town starts there."""
    if not _adjacent_at(text, tokens, index):
        return None
    if tokens[index].folded == "m.st.":
        index += 1
        if not _adjacent_at(text, tokens, index):
            return None
    if not _town_word(text, tokens[index], shouted):
        return None
    return _continued(text, tokens, index + 1, shouted)


def _continued(text: str, tokens: list[_Token], index: int, shouted: bool) -> int:
    """Return the index after the second and third words of a town, where it has them."""
    for _ in range(2):
        if not _adjacent_at(text, tokens, index):
            break
        word = tokens[index].folded
        if not _capitalised(tokens[index].text, shouted):
            break
        if word in _TOWN_ABBREVIATIONS and _stop_after(tokens, index + 1):
            return index + 2
        if word not in _TOWN_CONTINUATION or _glued(text, tokens[index]):
            break
        index += 1
    return index


def _district(text: str, token: _Token, shouted: bool) -> bool:
    """Return whether a word is a district written with its town: "Gdańsk-Północ"."""
    return "-" in token.text and _town_word(text, token, shouted)


def _town_word(text: str, token: _Token, shouted: bool) -> bool:
    """Return whether a word may be a town's first word: a name, not a piece of a code."""
    return _capitalised(token.text, shouted) and not _glued(text, token)


def _capitalised(word: str, shouted: bool) -> bool:
    """Return whether every part of a word starts with a capital: "Rzeszowie", "Bielsku-Białej".

    A word in capitals, "RZESZOWIE", counts only in a name written in capitals, `shouted`.
    """
    parts = word.split("-")
    return all(
        len(part) >= 2
        and part.isalpha()
        and part[0].isupper()
        and (part[1:].islower() or (shouted and part.isupper()))
        for part in parts
    )


def _glued(text: str, token: _Token) -> bool:
    """Return whether a word goes on into a code: "GK" of "GK.6730.123.2024", "AB" of "AB-12"."""
    after = text[token.end : token.end + 2]
    return len(after) == 2 and after[0] in ".-/_:" and after[1].isalnum()


def _after_a_name(tokens: list[_Token], index: int) -> bool:
    """Return whether the word before `index` is written as a name is, "Orlen" of "Orlen SA"."""
    return index > 0 and tokens[index - 1].text[:1].isupper() and tokens[index - 1].text.isalpha()


def _adjacent(text: str, before: _Token, after: _Token) -> bool:
    """Return whether two words of a line follow each other with nothing but spaces between."""
    gap = text[before.end : after.start]
    return _SPACES.fullmatch(gap) is not None


def _adjacent_at(text: str, tokens: list[_Token], index: int) -> bool:
    """Return whether the token at `index` exists and follows the one before it on its line."""
    return 0 < index < len(tokens) and _adjacent(text, tokens[index - 1], tokens[index])


def _stop_after(tokens: list[_Token], index: int) -> bool:
    """Return whether the token at `index` is a full stop written right after the one before."""
    return (
        index < len(tokens)
        and tokens[index].text == "."
        and tokens[index].start == tokens[index - 1].end
    )


def _joined(text: str, parts: list[_Part]) -> list[Institution]:
    """Join the parts of one name that follow each other into one institution.

    A part that is a name only before "przy" and a court, "Komornik", is dropped where none
    follows, and never joins the part before it.
    """
    joined: list[_Part] = []
    for part in parts:
        previous = joined[-1] if joined else None
        if previous is not None:
            gap = text[previous.end : part.start]
            if previous.needs_przy:
                joined.pop()
                if _BY_PRZY.fullmatch(gap) and not part.needs_przy:
                    joined.append(_Part(previous.start, part.end, previous.towns + part.towns))
                    continue
            elif not part.needs_przy and _JOINED_PARTS.fullmatch(gap):
                joined[-1] = _Part(previous.start, part.end, previous.towns + part.towns)
                continue
        joined.append(part)
    if joined and joined[-1].needs_przy:
        joined.pop()
    return [Institution(part.start, part.end, tuple(part.towns)) for part in joined]


# ---------- what the pipeline does with them ----------


def institutions_in(text: str, view: View | None) -> list[Institution]:
    r"""Return the institutions of a text read through its detection view, in original coordinates.

    An agent's tools write "S\u0105d Rejonowy" in their JSON; the guards read "Sąd Rejonowy", and
    so does this.
    """
    if view is None:
        return find_institutions(text)
    found = []
    for institution in find_institutions(view.text):
        start, end = view.starts[institution.start], view.ends[institution.end - 1]
        towns = tuple((view.starts[a], view.ends[b - 1]) for a, b in institution.towns)
        found.append(Institution(start, end, towns))
    return found


def without_institutions(
    spans: list[Span],
    text: str,
    view: View | None,
    institutions: Institutions,
    enabled: Iterable[str] = ("LOCATION",),
) -> list[Span]:
    """Return the spans that remain once the names of institutions are made readable.

    A detection of an organisation or a place wholly inside an institution's name is removed. With
    "readable", the part of it that covers the institution's town stays, as a place when places
    are masked. Everything else stays as it is.

    Args:
        spans: the detections, in the coordinates of `text`.
        text: the text they were found in.
        view: its detection view, as :func:`polanon._view.detection_view` gives it.
        institutions: one of :data:`INSTITUTION_MODES`.
        enabled: the entity types masked; a town stays a place only where places are among them.
    """
    if institutions == "masked" or not any(_releasable(span) for span in spans):
        return spans
    found = institutions_in(text, view)
    if not found:
        return spans
    starts = [institution.start for institution in found]
    as_place = "LOCATION" in enabled
    kept: list[Span] = []
    for span in spans:
        if not _releasable(span):
            kept.append(span)
            continue
        at = bisect_right(starts, span.start) - 1
        if at < 0 or found[at].end < span.end:
            kept.append(span)
            continue
        if institutions == "readable_with_town":
            continue
        entity_type = "LOCATION" if as_place else span.entity_type
        for town_start, town_end in found[at].towns:
            start, end = max(span.start, town_start), min(span.end, town_end)
            if start < end:
                kept.append(Span(start, end, entity_type, span.score, span.source))
    return kept


def _releasable(span: Span) -> bool:
    """Return whether a detection may be removed inside a name: an organisation or a place.

    A person, an identifier, the denylist and what an index holds a token for never are.
    """
    return span.entity_type in READABLE_TYPES and span.source not in PROTECTED_SOURCES


def towns_of_places(
    text: str,
    view: View | None,
    institutions: Institutions,
    places: Iterable[str],
    taken: Iterable[tuple[int, int]],
) -> list[tuple[int, int]]:
    """Return the towns in the names of institutions that name a place masked elsewhere.

    The search for known values finds a place as written, and an address writes its town in the
    nominative where a court's or an office's name declines it: "84-230 Rumia" and "Urząd Miasta
    Rumi", "84-200 Wejherowo" and "Sąd Rejonowy w Wejherowie". A town that names such a place in
    another case, as :func:`polanon._places.same_town` reads it, is returned so that it is masked
    as the place is, with "readable_with_town" too and where no guard found it: the name would
    give away where somebody lives. With "masked" no name is read, and nothing is returned.

    Args:
        text: the text, as written.
        view: its detection view, as :func:`polanon._view.detection_view` gives it.
        institutions: one of :data:`INSTITUTION_MODES`.
        places: the places masked in the text or the conversation, as written.
        taken: ranges of `text` masked or detected already; a town that overlaps one is left out.

    Returns:
        The towns, in the coordinates of `text`.
    """
    if institutions == "masked":
        return []
    seen = text if view is None else view.text
    towns = [town for institution in find_institutions(seen) for town in institution.towns]
    wanted = list(dict.fromkeys(reading(place) for place in places)) if towns else []
    if not wanted:
        return []
    blocked = Ranges.joined(taken)
    found: list[tuple[int, int]] = []
    for start, end in towns:
        town = (start, end) if view is None else (view.starts[start], view.ends[end - 1])
        if not blocked.overlaps(*town) and any(
            same_town(seen[start:end], place) for place in wanted
        ):
            found.append(town)
    return found
