r"""Polish company names, found by their legal form rather than by a model.

Statistical NER treats a Polish company name as what it looks like word by word, so "Malinowski
Handel S.A." comes back as a surname, a common noun and an abbreviation, and the mask ends up
covering only part of the name. A legal form is unambiguous, though: nothing but a company is called
``Sp. z o.o.``, ``S.A.`` or ``Sp. j.``, and the name is the run of capitalised words in front of it,
or the quoted name the way contracts and court registers write it: „ABC” Sp. z o.o.

How far that run reaches is the judgement call, and it is kept inside one sentence and one line.
A signature block puts the person, the job title and the company on separate lines, and a heading
or the previous sentence ends right before the name; letting the run cross either would hide a
person inside a company token and give one company two tokens. So name words are joined by spaces,
an ordinary word never ends in a full stop, a document heading ("Faktura", "Umowa") or a
preposition is never part of a name, and another company's legal form ("Muster GmbH i ...") ends
it. Walking back from a legal form, a line break is crossed only where a long line was wrapped, as
in a PDF or a hard-wrapped e-mail, since a signature's lines are short; the legal form alone may
always stand on the next line. Walking forward from "Fundacja" or "Kancelaria" never leaves the
line, because what follows a line break there is as often the signatory as the rest of the name.

Scoring sits at 0.95: above the NER guard, so this span replaces the fragments it produced, and
below the checksum-validated identifiers, so a NIP sitting inside a company block still wins.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from functools import lru_cache

from polanon.guards import _tables
from polanon.guards.base import Guard, check_detect
from polanon.types import Span

_UPPER = "A-ZĄĆĘŁŃÓŚŹŻ"
_LETTERS = r"[\w&'\u2019-]"

#: Spaces between the words of one name, including the no-break space Polish typesetting puts
#: after short words.
_GAP = r"[ \t\u00a0]+"

#: Before a legal form, also a line break that wraps a long line: the line it ends holds at least
#: fifty characters, which a signature's "Jan Kowalski" or "Kierownik Sprzedaży" never does.
_JOIN = rf"(?:{_GAP}|[ \t\u00a0]*(?<=[^\n]{{50}})\r?\n[ \t\u00a0]*)"

#: Where a name may start: not inside a word, an abbreviation or a web address. Anchoring the start
#: also keeps a long token such as a base64 blob from being tried at each of its capitals.
_START = r"(?<![\w&'\u2019.-])"

#: Legal forms written after the name. Spelled out with explicit case classes rather than with
#: IGNORECASE, because the flag would also drop the capitalisation requirement on the name.
_SUFFIX_FORMS = "|".join(
    (
        # Sp. z o.o. in every spelling people use: sp. z o.o, Sp.z.o.o., sp z oo, SP. Z O.O.,
        # Spółka z o.o., and the limited partnership built on it, sp. z o.o. sp. k.
        r"[Ss][Pp](?:[ÓóOo][ŁłLl](?:[Kk]\w{1,2}|[Cc][Ee]))?\.?[ \t\u00a0]*[Zz]\.?[ \t\u00a0]*"
        r"[Oo]\.?[ \t\u00a0]*[Oo]\.?(?:[ \t\u00a0]*[Ss][Pp]\.?[ \t\u00a0]*[Kk]\.?)?",
        r"[Ss]p[óo][łl](?:k[aiąęe]|ce)[ \t\u00a0]+z[ \t\u00a0]+ograniczon\w+[ \t\u00a0]+"
        r"odpowiedzialno\w+",
        r"[Ss]p[óo][łl](?:k[aiąęe]|ce)[ \t\u00a0]+(?:[Jj]awn|[Kk]omandytow(?:o-[Aa]kcyjn)?"
        r"|[Pp]artnersk|[Cc]ywiln|[Aa]kcyjn)\w*",
        # As an extract of the court register prints it. Other cases head texts about companies.
        r"(?:PROSTA[ \t\u00a0]+)?SP[ÓO][ŁL]KA[ \t\u00a0]+"
        r"(?:Z[ \t\u00a0]+OGRANICZON\w+[ \t\u00a0]+ODPOWIEDZIALNO\w+"
        r"(?:[ \t\u00a0]+SP[ÓO][ŁL]KA[ \t\u00a0]+KOMANDYTOWA)?|(?:JAWN|KOMANDYTOW"
        r"(?:O-AKCYJN)?|PARTNERSK|CYWILN|AKCYJN)\w*)",
        r"S\.?[ \t\u00a0]?K\.?[ \t\u00a0]?A\.?",
        r"S\.[ \t\u00a0]?A\.?",
        r"[Ss][Pp]\.[ \t\u00a0]*[JjKkPp]\.?|[Ss][Pp][ \t\u00a0]+[JjKkPp]\.",
        r"[Ss]\.[ \t\u00a0]*[Cc]\.",
        r"P\.[ \t\u00a0]*P\.[ \t\u00a0]*H\.[ \t\u00a0]*U\.?",
    )
)

#: Foreign legal forms. They are masked by the international guard; here they only end the name of
#: a Polish company that follows them, so "Muster GmbH i Kowalski Handel Sp. z o.o." is two names.
_FOREIGN_FORMS = r"GmbH|AG|KGaA|OHG|Ltd|Inc|Corp|LLC|LLP|PLC|B\.V|N\.V|S\.p\.A|S\.r\.l|SARL|Oyj"

#: Trade abbreviations written before a sole trader's name: PPHU Kowalczyk, P.H.U. Kowalczyk.
_TRADE_ABBREVIATIONS = (
    r"(?:P\.?P\.?H\.?U|P\.?P\.?U\.?H|[FZ]\.?P\.?H\.?U|[PF]\.?H\.?U|[PZF]\.?U\.?H)\.?"
)

#: Legal forms written before the name.
_PREFIX_FORMS = "|".join(
    (
        # In any case, "Pełnomocnik Fundacji Zielony Kasztan", but not one the law speaks of.
        rf"Fundacj[aięąo](?!{_GAP}(?:Rodzinn|Zarząd|Rad[ay]\b))",
        rf"Stowarzyszeni(?:e|a|u|em)(?!{_GAP}(?:Zwykł|Rejestrow|Zarząd|Rad[ay]\b))",
        r"Spółdzielni(?:a|ę|ą)?",
        rf"Wspólno(?:t[aąęy]|cie){_GAP}Mieszkaniow(?:a|ej|ą)",
        rf"Kancelaria(?:{_GAP}(?:Adwokacka|Radcy{_GAP}Prawnego|Notarialna|Prawna))?",
        rf"Przedsiębiorstwo(?:{_GAP}\w+)?",
        _TRADE_ABBREVIATIONS,
        rf"Zakłady?(?:{_GAP}\w+)?",
        # What a sole trader's sign says before the name: 'Firma Handlowo-Usługowa "KASZTAN"'.
        rf"Firma{_GAP}(?:Handlow|Usługow|Produkcyjn|Budowlan|Transportow|Remontow|Wielobranżow"
        r"|Rodzinn)[a-z]{1,2}(?:-[A-Z][^\W\d_]{3,14}){0,2}",
        rf"Biuro{_GAP}(?:Rachunkowe|Projektowe|Nieruchomości|Podróży|Tłumaczeń)",
        rf"Salon{_GAP}(?:Fryzjerski|Kosmetyczny|Optyczny|Urody)",
        rf"Gabinet{_GAP}(?:Stomatologiczny|Lekarski|Kosmetyczny|Weterynaryjny|Fizjoterapii)",
        rf"Warsztat{_GAP}(?:Samochodowy|Stolarski|Ślusarski)",
    )
)

#: Where a legal form ends: not inside a longer word or abbreviation ("SAMSUNG", "S.A.R.L.").
_END = r"(?!\.?[\w'\u2019-])"

#: "Zakład Pracy" is any employer, unless a name goes on: "Zakład Pracy Chronionej Kowalczyk".
_ANY_EMPLOYER = re.compile(rf"Zakłady?{_GAP}(?:Pracy|PRACY)(?:{_GAP}Chronionej)?")

#: What a text about companies says before the form in an oblique case: "Umowa Spółki z o.o.
#: wymaga formy aktu", "Zarząd Spółki Akcyjnej". A firm called so has its form in the nominative,
#: "Umowa Spółka z o.o.", or as an abbreviation.
_ABOUT_A_COMPANY = re.compile(
    rf"(?:Umow[aęyą]|Statut\w*|Akt|Zarząd\w*|Wspólni[ck]\w*|Udziałow\w+|Prezes\w*|Członk\w+|Kapitał\w*"
    rf"|Rejestracj\w+|Założeni\w+|Likwidacj\w+|Siedzib\w+|Uchwał\w+|Zgromadzeni\w+)"
    rf"{_GAP}Spół(?:ki|ce|kę|ką)(?![^\W\d_])[^\n]*"
)

#: Words that are never part of a company's name, whatever their case: "Faktura VAT Budex Sp. z
#: o.o." names Budex, and "Szanowni Państwo" opens a letter.
_NEVER_NAME_WORDS = r"VAT|PILNE|Re|Fwd?|Dotyczy|Temat|Pan|Pani|Państwo|Szanown[iya]"

#: Document headings and prepositions. Written like the words around them they belong to a name
#: ("Restauracja Przy Moście", "Fundacja Dla Polski", "Raport Consulting"), so they are refused
#: only in a shouted line, where they are capitals followed by capitals: "PROSZĘ O FAKTURĘ DLA BUDEX
#: SP. Z O.O." names Budex alone.
_HEADINGS_AND_PREPOSITIONS = "|".join(
    (
        r"Faktur[aęy]|Umow[aęy]|Ofert[aęy]|Zamówienie|Zlecenie|Rachunek|Nota|Korekta|Paragon",
        r"Aneks|Protokół|Raport|Pismo|Wezwanie|Reklamacja|Załącznik|Przelew|Wyrok|Postanowienie",
        r"Uchwała|Dostawca|Odbiorca|Nabywca|Sprzedawca|Kupujący|Klient|Kontrahent|Zleceniodawca",
        r"Zleceniobiorca|Wykonawca|Zamawiający|Wystawca|Płatnik|Pracodawca|Najemca|Wynajmujący",
        r"W|We|Z|Ze|Do|Od|Dla|Na|Po|Przez|Przy|U|O|Za",
    )
)
_SHOUTED = rf"(?=[{_UPPER}]+{_END})(?i:{_HEADINGS_AND_PREPOSITIONS}){_END}{_GAP}[{_UPPER}]{{2}}"

#: A word of a name. It starts with a capital, or with one lowercase letter before it as in
#: "eBudex"; dots may join its parts ("Kowalczyk.pl") but never end it, since a full stop after an
#: ordinary word ends a sentence. Initials and dotted abbreviations ("A.", "P.H.U.") keep theirs.
#: The capital is checked first, so the refusals behind it run only where a word can start; asked
#: at every position of a long line, they made this guard thirty times slower.
_WORD = (
    rf"(?=[a-z]?[{_UPPER}])"
    rf"(?!(?:{_SUFFIX_FORMS}|(?i:{_NEVER_NAME_WORDS})){_END})"
    # Another company's legal form ends a name only where a second name is joined to it.
    rf"(?!(?:{_FOREIGN_FORMS}){_END}{_GAP}[i&]{_GAP})"
    rf"(?!{_SHOUTED})"
    rf"(?:[a-z]?[{_UPPER}]{_LETTERS}*(?:\.{_LETTERS}+)*|(?:[{_UPPER}]\.)+)"
)

#: Inside a name, after its first word, a bracketed qualifier: "Kowalczyk (Polska)".
_INNER_WORD = rf"(?:{_WORD}|\([{_UPPER}][^()\n]{{0,40}}\))"

#: A number ends a name ("Budownictwo 2000 Sp. z o.o."); anywhere else it is more likely an amount
#: or a date standing between a sentence's first word and the company.
_NUMBER = rf"\d{_LETTERS}*"

#: The first word of a name, never inside another word.
_FIRST_WORD = rf"{_START}{_WORD}"

#: Words that join two halves of one name ("Nowak i Wspólnicy", "Kowalski & Synowie").
_CONNECTOR = r"(?:i|&)"

#: At most eight words: enough for "Kowalczyk Biuro Rachunkowe Doradztwo Podatkowe Kadry", and a
#: bound that keeps a long line of capitalised words linear to scan.
_RUN = rf"{_FIRST_WORD}(?:{_JOIN}(?:{_CONNECTOR}{_GAP})?{_INNER_WORD}){{0,7}}(?:{_GAP}{_NUMBER})?"

#: A quoted name, the way contracts and registers write it. The quotes hold any words, lowercase
#: ones included ("„Dom i ogród”"), up to a line's worth.
_QUOTE_CHARS = '"„“”«»'
_QUOTED = (
    rf"{_START}[{_QUOTE_CHARS}][^\s{_QUOTE_CHARS}]"
    rf"(?:[^\n{_QUOTE_CHARS}]{{0,58}}[^\s{_QUOTE_CHARS}])?[{_QUOTE_CHARS}]"
)

#: A name in front of a legal form: a run of words, or a quoted name with up to three words before
#: it ("Przedsiębiorstwo Handlowe „ABC”").
_NAME = rf"(?:(?:{_FIRST_WORD}(?:{_GAP}{_INNER_WORD}){{0,2}}{_GAP})?{_QUOTED}|{_RUN})"

#: Before the legal form, the name may wrap onto the next line once.
_BEFORE_FORM = r"(?:[ \t\u00a0]+|[ \t\u00a0]*\r?\n[ \t\u00a0]*)"

_SUFFIX_RE = re.compile(rf"(?P<value>{_NAME}{_BEFORE_FORM}(?:{_SUFFIX_FORMS})){_END}")
#: What the rule above needs, and most texts do not hold: it tries a name at every capital.
_SUFFIX_FORM = re.compile(rf"[ \t\u00a0\n](?:{_SUFFIX_FORMS}){_END}")
_PREFIX_RE = re.compile(
    rf"{_START}(?P<value>(?:{_PREFIX_FORMS}){_END}{_GAP}"
    rf"(?:{_QUOTED}|{_INNER_WORD}(?:{_GAP}(?:{_CONNECTOR}{_GAP})?{_INNER_WORD}){{0,6}}))"
)

#: Words a court's or an office's name follows in a citation: "zgodnie z wyrokiem SA w Krakowie".
_CITING_WORDS = r"(?i:wyrok\w*|postanowieni\w*|uzasadnieni\w*|orzeczeni\w*|apelacj\w*|opłat\w*)"

#: "SA" without dots is a word as well as a legal form: "Wyrokiem SA w Krakowie" cites a court of
#: appeal and "Opłata SA" is a charge. Without dots it is taken after two words of a name ("Bank
#: Pekao SA"), or after one that does not open a sentence ("zamówienie od Orlen SA").
_SA_AFTER_NAME_RE = re.compile(
    rf"{_START}(?P<value>{_WORD}(?:{_JOIN}(?:{_CONNECTOR}{_GAP})?{_INNER_WORD}){{1,7}}{_GAP}SA)"
    rf"{_END}"
)
_SA_MID_SENTENCE_RE = re.compile(
    rf"(?<=[a-ząćęłńóśźż0-9,:;][ \t])(?!{_CITING_WORDS}){_START}(?P<value>{_WORD}{_GAP}SA){_END}"
)

#: What both rules need, and most texts do not hold: they try a name at every capital. One
#: character of the gap is enough to tell: the whole of it, tried from each of 200 000 spaces, took
#: half a minute.
_SA_WORD = re.compile(rf"(?<=[ \t\u00a0])SA{_END}")

#: The parties of an invoice or a contract, whose name follows. "Firma" is one of them.
_PARTY = (
    r"(?:Nabywca|Sprzedawca|Dostawca|Odbiorca|Wystawca|Płatnik|Wykonawca|Zamawiający|Zleceniodawca"
    r"|Zleceniobiorca|Kontrahent|Klient|Kupujący|Najemca|Wynajmujący|Podatnik|Usługodawca"
    r"|Usługobiorca|Inwestor|Beneficjent|Leasingobiorca|Przewoźnik|Spedytor|Nadawca"
    r"|(?:Nazwa[ \t]+)?[Ff]irm[ayęą]"
    r"|(?:NABYWCA|SPRZEDAWCA|DOSTAWCA|ODBIORCA|WYSTAWCA|FIRMA))"
)
#: Words before a NIP that name no firm: "Uwaga, NIP", "Dane do faktury, NIP", "KRS, NIP".
_NO_FIRM = (
    r"(?i:uwaga|dane|zaliczk\w*|zapłat\w*|przelew\w*|płatnoś\w*|opłat\w*|adres|faktur\w*|rachunek"
    r"|regon|krs|pesel|bdo|nip|numer|nr|proszę|poda[jć]\w*"
    r"|polska|konto|tel\w*|e-?mail|kraj|miejscowość|siedziba|suma|razem|podpis|data|imię|nazwisko"
    r"|firm[ayęą]?|spółk\w*|wersja|raport\w*|strona|załącznik\w*|sąd\w*|oraz|lub|albo|nasz\w*|mój"
    r"|moja|ich|jego|jej|ten|ta|to|ulica|ul|kod)\b"
)
#: A NIP right after the name. Its ten digits are what makes the words before it a firm.
#: A KRS or a REGON number does as well.
_THEN_NIP = (
    r"(?:NIP(?:[ \t]+(?:nr|numer))?[ \t]*(?::[ \t]*)?(?:PL[ ]?)?\d(?:[ -]?\d){9}(?!\d)"
    r"|KRS(?:[ \t]+(?:nr|numer))?[ \t]*(?::[ \t]*)?000\d{7}(?!\d)"
    r"|REGON(?:[ \t]+(?:nr|numer))?[ \t]*(?::[ \t]*)?(?:\d{14}|\d{9})(?!\d))"
)
#: A firm without a legal form, a shop or a sole trader's, is told by its NIP: "Nabywca: Zielona
#: Spiżarnia, NIP: ...", "od firmy Kwiaty Jaśmin (NIP ...)". Without a party's word before it the
#: name has to open its line, since in "ul. Lipowa 5, Radom, NIP ..." the town stands there. The
#: NIP may be on the line below after a party's word alone.
_BESIDE_NIP = (
    rf"(?:(?<![\w-]){_PARTY}(?:[ \t]*:[ \t]*(?:\r?\n[ \t]*)?|[ \t]+)"
    rf"(?!{_NO_FIRM})(?P<party>{_RUN}|{_QUOTED})"
    rf"[ \t]*[,;(]?[ \t]*(?:\r?\n[ \t]*)?\(?"
    rf"|(?m:^)[ \t]*(?!{_PARTY}\b)(?!{_NO_FIRM})(?P<value>{_RUN}|{_QUOTED})[ \t]*(?:[,;][ \t]*|\("
    rf"|(?=NIP[ \t]*:)(?<=\w[ \t])))"
    rf"{_THEN_NIP}"
)
#: The same with the firm's address between them: "Salon Loczek, ul. Lipowa 3, 25-001 Karlino, NIP",
#: "DREWMAX | ul. Lipowa 3 | 25-001 Karlino | NIP". The street or the postcode has to come next, so
#: that "Radom, tel. ..., NIP" names no firm.
_BEFORE_ITS_ADDRESS = (
    rf"(?:(?<![\w-]){_PARTY}(?:[ \t]*:[ \t]*|[ \t]+)|(?m:^)[ \t]*(?!{_PARTY}\b))"
    rf"(?!{_NO_FIRM})(?P<value>{_RUN}|{_QUOTED})[ \t]*[,;|/\u00b7\u2022\u2013-][ \t]*"
    r"(?=(?i:ul|al|pl|os|plac|aleja)\b\.?[ \t]?[^\n]{0,80}?\d{2}-\d{3}[ \t]|\d{2}-\d{3}[ \t])"
    rf"[^\n]{{0,160}}?(?<!\w){_THEN_NIP}"
)
#: In the middle of a sentence, where two capitalised words stand right before the number: "Fakturę
#: wystawić na: Brzoskwinex Meble, NIP ...". After "w" it is a town.
_IN_A_SENTENCE = (
    rf"(?:(?m:^)[ \t]*|(?<=[a-ząćęłńóśźż:][ ])(?<![ (][Ww][ ])(?<![ (][Ww]e[ ]))"
    rf"(?!{_PARTY}\b)(?!{_NO_FIRM})(?P<value>{_FIRST_WORD}(?:{_GAP}(?:{_CONNECTOR}{_GAP})?{_INNER_WORD})"
    rf"{{1,6}}|(?:{_FIRST_WORD}{_GAP})?{_QUOTED})[ \t]*(?:,[ \t]*|\([ \t]*|[ \t]){_THEN_NIP}"
)
#: Alone on its line after the word for a party: "Kontrahent: Zielona Podkowa". A heading stands
#: there too, "Dostawca: Dane Adresowe", so every word has to be one a sign may have.
_NO_SIGN = (
    r"(?i:dane|adres\w*|now\w{1,3}|sta[łl]\w|zagraniczn\w|krajow\w|brak|wed[łl]ug|zgodnie|indywidualn\w"
    r"|detaliczn\w|biznesow\w|kluczow\w|g[łl][óo]wn\w|potencjaln\w|nazwa|numer|typ|status|lista|patrz|osoba|osoby"
    r"|fizyczn\w|prawn\w|kontaktow\w|zewn[ęe]trzn\w|wewn[ęe]trzn\w|jednorazow\w|tak|nie|wszyscy|wszystkie"
    r"|dowoln\w|inn\w|ten|sam|jak|wy[żz]ej|n/d|test\w*|przyk[łl]ad\w*|premium|standard|vip|umow\w|faktur\w"
    r"|zam[óo]wieni\w|wynajmuj\w+|sprzeda\w+|kupuj\w+)(?!\w)"
)
_ALONE_AFTER_A_PARTY = (
    rf"(?m)(?<![\w-]){_PARTY}[ \t]*:[ \t]*(?!{_NO_FIRM})(?P<value>(?!{_NO_SIGN}){_FIRST_WORD}"
    rf"(?:{_GAP}(?:{_CONNECTOR}{_GAP})?(?!{_NO_SIGN}){_WORD}){{1,4}})(?=[ \t]*(?:\r?$|\Z))"
)
_NIP_RE = re.compile(_THEN_NIP)
#: How far before its NIP a name may start.
_NAME_REACH = 300
#: Below a name a rule finds, so "Jan Kowalski, NIP ..." is he, and above the language model, which
#: reads "Zielona Spiżarnia" as a place.
BESIDE_NIP_SCORE = 0.87

#: One word on that line names the firm where it is shouted or in quotes, "DREWMAX", unless it is a
#: heading of the paper.
_ONE_SHOUTED = (
    rf"(?!(?:{_PARTY}|(?i:{_HEADINGS_AND_PREPOSITIONS}|orygina[łl]|kopia|duplikat|proforma|dane|adres"
    rf"|kontakt|siedziba|dostawa|adresat|p[łl]atno[śs][ćc]|wz|pz|korekta|specyfikacja|uwagi?))\b)"
    rf"(?:[{_UPPER}][{_UPPER}\d&-]{{3,30}}|{_QUOTED})"
)

#: A stamp or a letterhead: the firm's name on a line of its own, its owner and its address on the
#: next ones, a Polish postcode among them, and the NIP that starts a line below. Two words at
#: least, since one alone is as often a heading.
_LETTERHEAD = (
    rf"(?m)^[ \t]*(?!{_PARTY}\b)(?!{_NO_FIRM})(?P<value>{_FIRST_WORD}(?:{_GAP}"
    rf"(?:{_CONNECTOR}{_GAP})?{_INNER_WORD}){{1,7}}|{_ONE_SHOUTED})"
    # Its owner may stand beside the sign: '"KASZTAN" Ewa Lis'.
    rf"(?:(?<=[{_QUOTE_CHARS}])(?:{_GAP}{_WORD}){{1,3}})?"
    r"[ \t]*\r?\n(?=(?:[^\n]{0,80}\n){0,3}[^\n]{0,80}\d{2}-\d{3}[ \t])"
    r"(?:[^\n]{0,80}\n){1,4}?[ \t]*\Z"
)


# Compiled for the first text with a NIP: the two took 23 ms of every import.
@lru_cache(maxsize=1)
def _beside_nip_re() -> re.Pattern[str]:
    return re.compile(_BESIDE_NIP)


@lru_cache(maxsize=1)
def _before_its_address_re() -> re.Pattern[str]:
    return re.compile(_BEFORE_ITS_ADDRESS)


@lru_cache(maxsize=1)
def _in_a_sentence_re() -> re.Pattern[str]:
    return re.compile(_IN_A_SENTENCE)


@lru_cache(maxsize=1)
def _alone_after_a_party_re() -> re.Pattern[str]:
    return re.compile(_ALONE_AFTER_A_PARTY)


@lru_cache(maxsize=1)
def _letterhead_re() -> re.Pattern[str]:
    return re.compile(_LETTERHEAD)


#: How many lines above its NIP a letterhead has at most, with the start of the NIP's own line.
_LETTERHEAD_LINES = 5
_COLUMN = re.compile(r"\S+(?:[ \t\u00a0]{1,2}\S+)*")
_BLANK_LINE = re.compile(r"\n[ \t\r]*\n")

#: The heading of a column of firms.
_FIRMS_COLUMN = re.compile(
    rf"(?:(?i:nazwa|dane)[ ])?(?:{_PARTY}|(?i:firm[ayę]?|kontrahent(?:a|ci)?|nabywc[ay]"
    rf"|sprzedawc[ay]"
    r"|dostawc[ay]|odbiorc[ay]|klienta?|podwykonawc[ay]|supplier|vendor|buyer|seller|company"
    r"|customer|lieferant|kunde|fournisseur|ragione[ ]sociale|raison[ ]sociale"
    r"|raz[óo]n[ ]social|bedrijf|cliente|proveedor|fornitore|dodavatel|odb[ěe]ratel)(?:[ ]"
    r"(?:name|nazwa))?)"
)
_PARTY_FIELD = re.compile(r"(?i:nabywca|sprzedawca|odbiorca|dostawca|kontrahent|p[łl]atnik):?")
#: Two capitalised words at least, that name no part of the reader's own firm.
_FIRM_OF_A_FIELD = re.compile(
    r"(?!(?:Dział|Magazyn|Biuro|Sekretariat|Kadry|Recepcja|Oddział|Zespół|Urząd|Sąd|Gmina)\b)"
    rf"(?!{_NO_FIRM})(?!{_PARTY}\b){_FIRST_WORD}(?:{_GAP}(?:{_CONNECTOR}{_GAP})?{_INNER_WORD}){{1,7}}"
)
#: A number that makes a cell of the same row, or below in the same column, a firm.
_OF_A_FIRM = re.compile(
    r"(?<!\w)(?:(?:PL)?\d{3}-?\d{3}-?\d{2}-?\d{2}|(?:PL)?\d{3}-\d{2}-\d{2}-\d{3}|\d{9}|\d{11}|\d{14}|[A-HJ-NP-SUVW]\d{8}|\d{8}[A-Z]"
    r"|(?!PL)[A-Z]{2}[A-Z\d]?\d{7,11}[A-Z\d]{0,3})(?!\w)"
)
_NIP_WORDS = re.compile(
    r"(?i:\b(?:nip|regon|krs|vat|tax|ust-?id\w*|tva|p\.?[ ]?iva|[nc]if|siret|di[čc]|i[čc]o|btw)\b)"
)
_CELL_OF_A_FIRM = re.compile(rf"(?=.{{3,80}}\Z)[{_UPPER}\d{_QUOTE_CHARS}].*[^\W\d_]{{2}}.*")

#: Confidence: a legal form is certain, the extent of the name in front of it is a judgement call.
COMPANY_SCORE = 0.95


class CompanyGuard(Guard):
    """Masks company names anchored on a Polish legal form as ``ORG``."""

    name = "company_pl"

    def detect(self, text: str, enabled: set[str]) -> list[Span]:
        """Return one span per company name, covering the name and its legal form."""
        check_detect(text, enabled)
        if "ORG" not in enabled:
            return []
        patterns = [_PREFIX_RE]
        if _SUFFIX_FORM.search(text) is not None:
            patterns.insert(0, _SUFFIX_RE)
        if _SA_WORD.search(text) is not None:
            patterns += [_SA_AFTER_NAME_RE, _SA_MID_SENTENCE_RE]
        spans = [
            Span(m.start("value"), m.end("value"), "ORG", COMPANY_SCORE, self.name)
            for pattern in patterns
            for m in pattern.finditer(text)
            if not _names_no_firm(m["value"])
        ]
        spans = _coalesce(spans)
        beside = {*_beside_a_nip(text), *_in_columns(text)}
        if ":" in text:
            beside |= {
                Span(*match.span("value"), "ORG", BESIDE_NIP_SCORE, self.name)
                for match in _alone_after_a_party_re().finditer(text)
            }
        return spans + [span for span in sorted(beside) if not _overlaps(span, spans)]


def _names_no_firm(value: str) -> bool:
    """Whether the words before or after a legal form are no name: any employer, any contract."""
    return bool(_ANY_EMPLOYER.fullmatch(value) or _ABOUT_A_COMPANY.fullmatch(value))


def _beside_a_nip(text: str) -> Iterator[Span]:
    """Yield the names right before a NIP, which are read from its line and two lines above.

    A party's word, its firm and the NIP may each stand on a line: "Nabywca:", "Gmina Radom", "NIP".
    """
    read = 0
    for nip in _NIP_RE.finditer(text):
        start = nip.start()
        for _ in range(3):
            start = max(text.rfind("\n", read, start), read)
        start = max(start, nip.start() - _NAME_REACH)
        for match in _beside_nip_re().finditer(text, start, nip.end()):
            found = match.span("party" if match["party"] else "value")
            yield Span(*found, "ORG", BESIDE_NIP_SCORE, CompanyGuard.name)
        line = max(text.rfind("\n", read, nip.start()) + 1, start)
        for match in _before_its_address_re().finditer(text, line, nip.end()):
            yield Span(*match.span("value"), "ORG", BESIDE_NIP_SCORE, CompanyGuard.name)
        for match in _in_a_sentence_re().finditer(text, max(line, nip.start() - 160), nip.end()):
            yield Span(*match.span("value"), "ORG", BESIDE_NIP_SCORE, CompanyGuard.name)
        yield from _above_its_address(text, read, nip.start())
        read = nip.end()


def _above_its_address(text: str, read: int, nip: int) -> Iterator[Span]:
    """Yield the name a letterhead or a stamp has above the address and the NIP.

    A blank line ends the letterhead, so only what stands below the last of them is read.
    """
    block = _BLANK_LINE.split(text[max(read, nip - _NAME_REACH) : nip])[-1]
    lines = block.splitlines(keepends=True)[-_LETTERHEAD_LINES:]
    start = nip - sum(map(len, lines))
    for line in lines:
        match = _letterhead_re().match(text, start, nip)
        if match is not None:
            # The seller and the buyer in two columns: each is a firm of its own.
            for column in _COLUMN.finditer(text, *match.span("value")):
                yield Span(*column.span(), "ORG", BESIDE_NIP_SCORE, CompanyGuard.name)
            return
        start += len(line)


def _in_columns(text: str) -> Iterator[Span]:
    """Yield the firms of a table: under "Nabywca" with a NIP in the row or below in the column."""
    if "\n" not in text or _OF_A_FIRM.search(text) is None or _NIP_WORDS.search(text) is None:
        return
    for rows, _, _ in _tables.tables(text):
        for row in rows:  # "odbiorca" and its firm, a field in a row
            if len(row) == 2 and _PARTY_FIELD.fullmatch(text, *row[0]) is not None:
                firm = _FIRM_OF_A_FIELD.fullmatch(text, *row[1])
                if firm is not None:
                    yield Span(*row[1], "ORG", BESIDE_NIP_SCORE, CompanyGuard.name)
        heading = [text[start:end].rstrip(": ") for start, end in rows[0]]
        parties = [n for n, name in enumerate(heading) if _FIRMS_COLUMN.fullmatch(name)]
        numbered = [n for n, name in enumerate(heading) if _NIP_WORDS.search(name)]
        if not parties and numbered:  # "nazwa" is a firm's beside the number of one
            parties = [n for n, name in enumerate(heading) if name.lower() in ("nazwa", "name")]
        if len(rows) < 2 or not parties:
            continue
        found: list[tuple[int, int]] = []
        if numbered:
            for row in rows[1:]:
                if any(n < len(row) and _OF_A_FIRM.search(text, *row[n]) for n in numbered):
                    found += [row[n] for n in parties if n < len(row)]
        else:  # the seller and the buyer side by side, each with its address below
            for column in parties:
                cells = [row[column] for row in rows[1:] if column < len(row)]
                if any(
                    _NIP_WORDS.search(text, *cell) and _OF_A_FIRM.search(text, *cell)
                    for cell in cells[1:]
                ):
                    found.append(cells[0])
        for start, end in found:
            if _CELL_OF_A_FIRM.fullmatch(text, start, end) is not None:
                yield Span(start, end, "ORG", BESIDE_NIP_SCORE, CompanyGuard.name)


def _overlaps(span: Span, others: list[Span]) -> bool:
    return any(other.start < span.end and span.start < other.end for other in others)


def _coalesce(spans: list[Span]) -> list[Span]:
    """Join overlapping spans into their union.

    The patterns often describe the same organisation from opposite ends, as in "Kancelaria
    Adwokacka Nowak i Wspólnicy s.c.". The pipeline's merge would join them as well, but callers
    look at a guard's spans before that merge — the allowlist decides on each detection — so the
    guard promises one span per organisation itself.
    """
    merged: list[Span] = []
    for span in sorted(spans):
        if merged and span.start <= merged[-1].end:
            previous = merged[-1]
            merged[-1] = Span(
                previous.start, max(previous.end, span.end), "ORG", COMPANY_SCORE, previous.source
            )
            continue
        merged.append(span)
    return merged
