r"""Próby audytu R02: co polanon przepuszcza, a co maskuje niepotrzebnie.

To pomiar, nie test: skrypt niczego nie wymusza i kończy się kodem 0 także wtedy, gdy coś
przecieka. Każda próba mówi, które fragmenty mają zniknąć (``ukryj``), a które mają zostać
(``zostaw``). Wynik liczony jest z zakresów w oryginale, po literach i cyfrach:

``PRZECIEK``
    ani jeden znak fragmentu nie został zamaskowany,
``CZĘŚĆ``
    zamaskowana została tylko część, reszta wyszła jawnie,
``NADMIAR``
    maska objęła choć jeden znak fragmentu, który miał zostać.

Próba z ``granica=True`` pokazuje rzecz opisaną w ``docs/THREAT_MODEL.md`` jako świadomie
przepuszczana; jest liczona osobno. Numer znaleziska odsyła do ``docs/audyt/02-wykrywanie.md``.

Wszystkie dane są zmyślone. PESEL-e należą do osób urodzonych w 2199 r., NIP-y i REGON-y mają
nieprzydzielane prefiksy, a rachunek numer banku 99999999. Skrypt nie używa sieci.

Użycie:
    python benchmarks/proby_audytu.py                  # reguły i spaCy, tylko błędy
    python benchmarks/proby_audytu.py --bez-ner        # same reguły
    python benchmarks/proby_audytu.py --wszystko       # także próby udane
    python benchmarks/proby_audytu.py --czesc macierze # jedna część: proby, macierze, tura, nadmiar
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "benchmarks")]

from run import SAMPLES, load_gold  # noqa: E402

from polanon import Anonymizer, MaskedTurn, default_guards  # noqa: E402
from polanon.types import AnonymizationResult  # noqa: E402

# ---------- zmyślone identyfikatory z policzoną cyfrą kontrolną ----------


def _suma(cyfry: str, wagi: tuple[int, ...]) -> int:
    return sum(int(cyfra) * waga for cyfra, waga in zip(cyfry, wagi, strict=True))


def pesel(poczatek: str) -> str:
    """Dopisz cyfrę kontrolną do dziesięciu cyfr PESEL-u."""
    return poczatek + str(-_suma(poczatek, (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)) % 10)


def nip(poczatek: str) -> str:
    """Dopisz cyfrę kontrolną do dziewięciu cyfr NIP-u."""
    kontrolna = _suma(poczatek, (6, 5, 7, 2, 3, 4, 5, 6, 7)) % 11
    if kontrolna == 10:
        raise ValueError(f"{poczatek} nie ma cyfry kontrolnej")
    return poczatek + str(kontrolna)


def regon(poczatek: str) -> str:
    """Dopisz cyfrę kontrolną do ośmiu cyfr REGON-u."""
    return poczatek + str(_suma(poczatek, (8, 9, 2, 3, 4, 5, 6, 7)) % 11 % 10)


def nrb(bban: str) -> str:
    """Dopisz cyfry kontrolne przed 24 cyframi polskiego rachunku."""
    return f"{98 - int(bban + '252100') % 97:02d}{bban}"


def z_bledem(numer: str) -> str:
    """Zmień ostatnią cyfrę: ten sam numer z literówką, suma kontrolna się nie zgadza."""
    return numer[:-1] + str((int(numer[-1]) + 1) % 10)


def grupy(numer: str, *dlugosci: int) -> list[str]:
    """Potnij numer na grupy o podanych długościach."""
    wynik, od = [], 0
    for dlugosc in dlugosci:
        wynik.append(numer[od : od + dlugosc])
        od += dlugosc
    return wynik


P = pesel("9945150123")
N = nip("000012345")
R = regon("99999001")
K = nrb("999999990000000012345678")
K_GRUPY = grupy(K, 2, 4, 4, 4, 4, 4, 4)
K_SPACJE = " ".join(K_GRUPY)
KARTA = "4111111111111111"  # numer testowy z dokumentacji operatorów płatności
TEL = "601234567"

# ---------- pojedyncze próby ----------


@dataclass(frozen=True)
class Proba:
    """Jeden tekst i to, co ma z niego zniknąć albo w nim zostać."""

    znalezisko: str
    tekst: str
    ukryj: tuple[str, ...] = ()
    zostaw: tuple[str, ...] = ()
    granica: bool = False


def _p(znalezisko: str, tekst: str, *ukryj: str, granica: bool = False) -> Proba:
    return Proba(znalezisko, tekst, ukryj=ukryj, granica=granica)


def _n(znalezisko: str, tekst: str, *zostaw: str) -> Proba:
    """Próba nadmiaru: bez podanych fragmentów ma zostać cały tekst."""
    return Proba(znalezisko, tekst, zostaw=zostaw or (tekst,))


HASLO = "Zima2026!"
D = "12.03.1985"

PROBY: dict[str, list[Proba]] = {
    "hasła i klucze": [
        _p("-", f"hasło: {HASLO}", HASLO),
        _p("A09", f'"password": "{HASLO}"', HASLO),
        _p("A09", f"{{'haslo': '{HASLO}'}}", HASLO),
        _p("A09", '"api_key": "abcd1234efgh"', "abcd1234efgh"),
        _p("A09", '{"client_secret":"abcd1234efgh"}', "abcd1234efgh"),
        _p("A09", f'\\"password\\": \\"{HASLO}\\"', HASLO),
        _p("A21", f"pass: {HASLO}", HASLO),
        _p("A21", f"Hasło do poczty to {HASLO}", HASLO),
        _p("A21", f"hasło brzmi {HASLO}", HASLO),
        _p("A21", f"curl -u admin:{HASLO} http://x.example", HASLO),
        _p("A21", "npm_abcdefghijklmnopqrstuvwxyz1234567890", "abcdefghijklmnopqrstuvwxyz"),
        _p("A21", "hf_" + "abcdefghijklmnopqrstuvwxyzabcdefgh", "abcdefghijklmnopqrstuvwxyz"),
        _p("A21", "ASIAABCDEFGHIJKLMNOP", "ASIAABCDEFGHIJKLMNOP"),
        _p("A21", "AccountKey=abcd1234abcd1234abcd1234abcd==;", "abcd1234abcd1234abcd1234abcd"),
        _p("A21", "kod BLIK: 123456", "123456"),
    ],
    "data urodzenia": [
        _p("-", f"ur. {D} r. w Radomiu", D),
        _p("-", f"data urodzenia: {D}", D),
        _p("A10", f"Pan Jan Kowalski, urodzonego {D} r.", D),
        _p("A10", f"Anną Nowak, urodzoną {D}", D),
        _p("A10", "urodzonym 12 marca 1985 r. w Kielcach", "12 marca 1985"),
        _p("A10", "Urodziła się 12 marca 1985 roku.", "12 marca 1985"),
        _p("A10", f"Data i miejsce urodzenia: {D}, Radom", D),
        _p("A10", f"urodzony w Radomiu {D}", D),
        _p("A10", "DATA URODZENIA: 12 MARCA 1985", "12 MARCA 1985"),
        _p("A10", "data urodzenia: 12.03.85", "12.03.85"),
        _p("A10", "data urodzenia: 12 III 1985", "12 III 1985"),
        _p("A10", "data urodzenia: 1985/03/12", "1985/03/12"),
        _p("A10", f"data urodzenia pacjenta: {D}", D),
        _p("A10", f"ur. dn. {D}", D),
        _p("A10", f"| Data urodzenia | {D} |", D),
        _p("A10", f"imie;data_ur\nSzczepan;{D}", D),
    ],
    "dowód i paszport": [
        _p("-", "dowód osobisty nr ABC 123456", "ABC 123456"),
        _p("A11", "legitymujący się dowodem osobistym serii ABC nr 123456", "ABC", "123456"),
        _p("A11", "dowód osobisty: seria ABC, numer 123456", "ABC", "123456"),
        _p("A11", "dowodem osobistym o numerze ABC 123456", "ABC 123456"),
        _p("A11", "dowód osobisty nr ABC-123456", "ABC-123456"),
        _p("A11", "dow. os. ABC123456", "ABC123456"),
        _p("A11", "paszport EH-1234567", "EH-1234567"),
    ],
    "adresy": [
        _p("-", "ul. Lipowa 5 m. 7, 26-600 Radom", "Lipowa 5 m. 7", "26-600", "Radom"),
        _p("-", "Adres: Lipowa 5", "Lipowa 5"),
        _p("A16", "Adres zamieszkania: Lipowa 5, Radom", "Lipowa 5"),
        _p("A16", "Adres korespondencyjny: Lipowa 5", "Lipowa 5"),
        _p("A16", "Adres dostawy: Lipowa 5, 26-600 Radom", "Lipowa 5"),
        _p("A16", "Adres: 26-600 Radom, Lipowa 5", "Lipowa 5"),
        _p("A16", "zamieszkały w Radomiu przy Lipowej 5", "Lipowej 5"),
        _p("A16", "mieszkam na Lipowej 5 m. 3", "Lipowej 5 m. 3"),
        _p("A16", "mieszkam przy ul. lipowej 5 m 3", "lipowej 5 m 3"),
        _p("A16", "os. Kolorowe bl. 3 m. 5", "Kolorowe bl. 3 m. 5"),
        _p("A16", "ul. Lipowa 5 mieszkania 7", "Lipowa 5", "7"),
        _p("A12", '"street": "Lipowa 5"', "Lipowa 5"),
        _p("A12", '"ulica": "Lipowa", "nr_domu": "5"', "Lipowa"),
        _p("A12", '"city": "Radom"', "Radom"),
    ],
    "zapis znaków": [
        _p("-", f"PESEL {P[:5]}\u200b{P[5:]}", f"{P[:5]}\u200b{P[5:]}"),
        _p("-", "Pawe\\u0142 Wi\\u015bniewski", "Pawe\\u0142 Wi\\u015bniewski"),
        _p("-", "Micha\u0142 Z\u0307o\u0301\u0142w", "Micha\u0142 Z\u0307o\u0301\u0142w"),
        _p("-", f"\\nPESEL {P}", P),
        _p("A19", "Prosz\u0119 o kontakt, J\u0430n Kowalski", "J\u0430n Kowalski"),
        _p("A19", "Umow\u0119 podpisa\u0142 J\u0430n Kowalski.", "J\u0430n Kowalski"),
        _p("A19", f"przelew na \u0420L{K}", K),
        _p("A20", "Pawe&#322; Wi&#347;niewski", "Pawe&#322;", "niewski"),
        _p("A20", "jan.kowalski%40firma.example", "jan.kowalski%40firma.example"),
        _p("A20", "Pawe\\xb3 Wi\\xb6niewski", "Pawe", "niewski"),
    ],
    "nazwiska": [
        _p("-", "Umowę podpisał Szczepan Żółw.", "Szczepan Żółw"),
        _p("-", "Rozmawialem ze Szczepanem Zolwiem.", "Szczepanem Zolwiem"),
        _p("-", "Panie Żółwiu, dziękuję.", "Żółwiu"),
        _p("A13", '{"imie": "Szczepan", "nazwisko": "Żółw"}', "Szczepan", "Żółw"),
        _p("A13", "imie;nazwisko;kwota\nSzczepan;Żółw;100", "Szczepan", "Żółw"),
        _p("A13", "| Szczepan | Żółw |", "Szczepan", "Żółw"),
        _p("A13", "Nazwisko: Bździągwa", "Bździągwa"),
        _p("A18", "UMOWA DLA SZCZEPANA ŻÓŁWIA Z RADOMIA", "SZCZEPANA ŻÓŁWIA"),
        _p("A18", "Dotyczy: SZCZEPANA ŻÓŁWIA", "SZCZEPANA ŻÓŁWIA"),
        _p("A18", "PAN ŻÓŁW DZWONIŁ", "ŻÓŁW"),
        _p("A18", "szczepan zolw dzwonil", "szczepan zolw"),
        _p("A17", "Paweł Gołąb podpisał, a Gołębiowi wysłano kopię.", "Gołębiowi"),
        _p("-", "Jan Kowalski był, a kowalskiego nie", "kowalskiego", granica=True),
    ],
    "telefony": [
        _p("-", "tel. 601.234.567", "601.234.567"),
        _p("-", "+48 601-234-567", "601-234-567"),
        _p("A14", "Proszę dzwonić: 601.234.567.", "601.234.567"),
        _p("A14", "biuro 22/123-45-67", "22/123-45-67"),
        _p("A14", "biuro 022 123 45 67", "022 123 45 67"),
    ],
    "nadmiar: liczby": [
        _n("A22", "Budżet wynosi 123 456 789 zł."),
        _n("A22", "Populacja: 123 456 789 osób."),
        _n("A22", "order_id: 600700800"),
        _n("A22", "x = 123456789"),
        _n("A22", "liczba pi to 3.141592653"),
        _n("A24", "commit abcdef0123456789abcdef"),
        _n("A24", "Set-Cookie: sid=ab0123456789cd", "ab"),
        _n("A25", "Zakres 10-200 sztuk."),
        _n("A25", "Zapraszamy 50-100 osób."),
        _n("A25", "zgodnie z rozdziałem 1.2.3.4 umowy"),
        _n("A25", "maska 255.255.255.0, localhost 127.0.0.1"),
        _n("A25", "Aleja Gwiazd 5 gwiazdek"),
        _n("A25", "Mac Os X 10 działa."),
        _n("A25", "wymiary 12.345, 23.456"),
        _n("A26", "część SKU AB1234567"),
        _n("A26", "EAN 5901234123457"),
        _n("-", "PESEL składa się z 11 cyfr, a NIP z 10."),
        _n("-", "Faktura nr FV/2024/01/123 z 15.01.2024"),
    ],
    "nadmiar: kod i pola": [
        _n("A23", "password: None"),
        _n("A23", "token: string"),
        _n("A23", "interface A { token: string; name: string; city: string }"),
        _n("A23", "password = os.environ['DB_PASSWORD']"),
        _n("A23", "Hasło: minimum 8 znaków, a login: minimum 3"),
        _n("A23", "Klucz: wartość"),
        _n("-", "hasło jest za krótkie"),
    ],
    "nadmiar: zwykła treść": [
        _n("A27", "Twierdzenie Bayesa i test Turinga omówimy jutro."),
        _n("A27", "W Niemczech obowiązuje inna stawka."),
        _n("A27", "Warszawa jest stolicą Polski."),
        _n("A27", "Składki do ZUS płaci pracodawca."),
        _n("A27", "Pan Młody i Pani Młoda wchodzą pierwsi."),
        _n("A27", "Pana Paczka czeka w punkcie."),
        _n("A27", "Zakład Pracy wydaje świadectwo."),
        _n("A27", "Umowa Spółki z o.o. wymaga formy aktu."),
        _n("-", "Kot śpi, a wilk wyje zimą."),
        _n("-", "Od 1 maja do 30 czerwca sklep jest zamknięty."),
        _n("-", "Kodeks pracy, art. 415, ustawa z dnia 23 kwietnia 1964 r."),
        _n("-", "Kotlety z ziemniakami i surówką to klasyka."),
    ],
}

# ---------- macierze ----------

#: Czym w tekście bywają rozdzielone grupy numeru. Złamanie wiersza wypada między grupami.
SEPARATORY: dict[str, str] = {
    "brak": "",
    "spacja": " ",
    "myślnik": "-",
    "twarda": "\u00a0",
    "półpauza": "\u2013",
    "pauza": "\u2014",
    "kropka": ".",
    "ukośnik": "/",
    "2 spacje": "  ",
    "tab": "\t",
    "\\n": "\n",
    "sp+\\n": " \n",
    "\\n+wcięcie": "\n  ",
}

#: Etykieta, grupy numeru z poprawną cyfrą kontrolną.
NUMERY: dict[str, tuple[str, list[str]]] = {
    "PESEL": ("PESEL: ", grupy(P, 6, 5)),
    "NIP": ("NIP: ", grupy(N, 3, 3, 2, 2)),
    "REGON": ("REGON: ", grupy(R, 3, 3, 3)),
    "IBAN z PL": ("Konto: PL", K_GRUPY),
    "rachunek": ("Konto: ", K_GRUPY),
    "karta": ("Nr karty: ", grupy(KARTA, 4, 4, 4, 4)),
    "telefon": ("Tel.: ", grupy(TEL, 3, 3, 3)),
}

#: Jak etykieta stoi przy wartości: {e} etykieta, {k} klucz w kodzie, {w} wartość.
POJEMNIKI: dict[str, str] = {
    "e: w": "{e}: {w}",
    "e w": "{e} {w}",
    "e to w": "{e} to {w}",
    "e klienta: w": "{e} klienta: {w}",
    "JSON": '{{"{k}": "{w}"}}',
    "k=w": "{k}={w}",
    "k='w'": "{k}='{w}'",
    "e;w": "{e};{w}",
    "| e | w |": "| {e} | {w} |",
    "e TAB w": "{e}\t{w}",
}

#: Etykieta, klucz i wartość, którą rozpoznaje dopiero etykieta: numer z literówką albo wartość
#: bez sumy kontrolnej. Numer z literówką bez etykiety to świadoma granica biblioteki.
ETYKIETY: dict[str, tuple[str, str, str]] = {
    "PESEL*": ("PESEL", "pesel", z_bledem(P)),
    "NIP*": ("NIP", "nip", z_bledem(N)),
    "rachunek*": ("Nr konta", "iban", z_bledem(K)),
    "karta*": ("Nr karty", "nr_karty", z_bledem(KARTA)),
    "dowód*": ("Dowód osobisty", "dowod", "ABC123456"),
    "KRS": ("KRS", "krs", "0000123456"),
    "data ur.": ("Data urodzenia", "data_urodzenia", D),
    "nr rej.": ("Nr rej.", "nr_rej", "WX12345"),
    "miasto": ("Miasto", "miasto", "Radom"),
    "ulica": ("Ulica", "ulica", "Lipowa 5"),
    "hasło": ("Hasło", "haslo", HASLO),
    "nazwisko": ("Nazwisko", "nazwisko", "Bździągwa"),
}

#: Co stoi tuż przed wartością i tuż po niej.
GRANICE: dict[str, tuple[str, str]] = {
    "koniec zdania": ("Oto ", "."),
    "koniec wiersza": ("Oto ", "\nDalej"),
    "nawias": ("Oto dane (", ")"),
    "dwukropek": ("Oto:", ""),
    "przecinek": ("Oto,", ",dalej"),
    "myślnik": ("- ", " - dalej"),
    "cudzysłów": ("\u201e", "\u201d"),
    "CSV": ("a;", ";b"),
    "tabela": ("|", "|"),
    "podkreślnik": ("plik_", "_v2"),
    "litera po": ("Oto ", "zł"),
    "\\n napisane": ("Oto\\n", "\\n"),
    "znacznik": ("<b>", "</b>"),
}

WARTOSCI: dict[str, str] = {
    "PESEL": P,
    "NIP": N,
    "IBAN": "PL" + K,
    "rachunek": K,
    "karta": KARTA,
    "telefon": TEL,
    "e-mail": "s.zolw@firma.example",
    "osoba": "Szczepan Żółw",
    "adres": "ul. Lipowa 5",
    "IP": "10.1.2.3",
    "dowód": "ABC412345",
}

#: Nazwiska w siedmiu przypadkach (bez wołacza, równego mianownikowi albo miejscownikowi),
#: odmienione ręcznie, a nie regułami biblioteki: M, D, C, B, N, Ms.
ODMIANA: list[tuple[str, str]] = [
    ("zwykłe", "Kowalski Kowalskiego Kowalskiemu Kowalskiego Kowalskim Kowalskim"),
    ("zwykłe", "Zalewski Zalewskiego Zalewskiemu Zalewskiego Zalewskim Zalewskim"),
    ("zwykłe", "Nowak Nowaka Nowakowi Nowaka Nowakiem Nowaku"),
    ("zwykłe", "Wójcik Wójcika Wójcikowi Wójcika Wójcikiem Wójciku"),
    ("zwykłe", "Markiewicz Markiewicza Markiewiczowi Markiewicza Markiewiczem Markiewiczu"),
    ("e ruchome", "Kurek Kurka Kurkowi Kurka Kurkiem Kurku"),
    ("e ruchome", "Marzec Marca Marcowi Marca Marcem Marcu"),
    ("e ruchome", "Stępień Stępnia Stępniowi Stępnia Stępniem Stępniu"),
    ("e ruchome", "Kwiecień Kwietnia Kwietniowi Kwietnia Kwietniem Kwietniu"),
    ("e ruchome", "Kozioł Kozła Kozłowi Kozła Kozłem Koźle"),
    ("ą:ę", "Gołąb Gołębia Gołębiowi Gołębia Gołębiem Gołębiu"),
    ("ą:ę", "Jastrząb Jastrzębia Jastrzębiowi Jastrzębia Jastrzębiem Jastrzębiu"),
    ("ą:ę", "Dąb Dęba Dębowi Dęba Dębem Dębie"),
    ("na -y/-e", "Cichy Cichego Cichemu Cichego Cichym Cichym"),
    ("na -y/-e", "Biały Białego Białemu Białego Białym Białym"),
    ("na -y/-e", "Linde Lindego Lindemu Lindego Lindem Lindem"),
    ("na -o", "Domejko Domejki Domejce Domejkę Domejką Domejce"),
    ("na -o", "Bańko Bańki Bańce Bańkę Bańką Bańce"),
    ("na -a", "Sroka Sroki Sroce Srokę Sroką Sroce"),
    ("na -a", "Zaręba Zaręby Zarębie Zarębę Zarębą Zarębie"),
    ("na -a", "Noga Nogi Nodze Nogę Nogą Nodze"),
    ("inne", "Gwóźdź Gwoździa Gwoździowi Gwoździa Gwoździem Gwoździu"),
    ("inne", "Dzięcioł Dzięcioła Dzięciołowi Dzięcioła Dzięciołem Dzięciole"),
    ("inne", "Żółw Żółwia Żółwiowi Żółwia Żółwiem Żółwiu"),
]
IMIE = ("Szczepan", "Szczepana", "Szczepanowi", "Szczepana", "Szczepanem", "Szczepanie")
PRZYPADKI = ("M", "D", "C", "B", "N", "Ms")
ZDANIA = (
    "Wczoraj {} odebrał klucze.",
    "Na podpis {} czekamy od rana.",
    "Kopię wysłano {} pocztą.",
    "Poproszono {} o podpis.",
    "Rozmawiano z {} o umowie.",
    "W notatce o {} nie ma nic.",
)

#: Gdzie stoi nazwisko obok imienia. Imię zna lista reguł, nazwiska z ODMIANY przeważnie nie.
ZAPISY: dict[str, str] = {
    "zdanie": "Umowę podpisał {i} {n}.",
    "nazwisko pierwsze": "Umowę podpisał {n} {i}.",
    "przecinek": "Lista: {n}, {i}",
    "JSON": '{{"imie": "{i}", "nazwisko": "{n}"}}',
    "JSON en": '{{"firstName":"{i}","lastName":"{n}"}}',
    "CSV ;": "imie;nazwisko;kwota\n{i};{n};100",
    "tabela": "| Imię | Nazwisko |\n|---|---|\n| {i} | {n} |",
    "formularz": "Imię: {i}\nNazwisko: {n}",
    "kod": 'Klient(imie="{i}", nazwisko="{n}")',
    "samo pole": "Nazwisko: {n}",
}

# ---------- ocena ----------


def wystapienia(tekst: str, fragment: str) -> Iterator[tuple[int, int]]:
    """Podaj zakresy wszystkich wystąpień fragmentu w tekście."""
    od = tekst.find(fragment)
    while od >= 0:
        yield od, od + len(fragment)
        od = tekst.find(fragment, od + len(fragment))


class Pomiar:
    """Maskuje teksty jedną konfiguracją i ocenia, co zniknęło."""

    def __init__(self, z_ner: bool) -> None:
        """Zbuduj anonimizator z domyślnymi ustawieniami biblioteki."""
        self.anonimizator = Anonymizer(default_guards(with_ner=z_ner))
        self.zle_odtworzone: list[str] = []

    def maskuj(self, tekst: str) -> AnonymizationResult:
        """Zamaskuj tekst w nowej rozmowie i sprawdź przy okazji, czy da się go odtworzyć."""
        wynik = self.anonimizator.anonymize_sync(tekst)
        if Anonymizer.restore(wynik.anonymized, wynik.mapping) != tekst:
            self.zle_odtworzone.append(tekst)
        return wynik

    def ukryte(self, tekst: str, fragment: str) -> str:
        """Powiedz, czy każde wystąpienie fragmentu zniknęło: "ok", "CZĘŚĆ" albo "PRZECIEK"."""
        return _ukryte(tekst, self.maskuj(tekst), fragment)


def _zakryte_znaki(wynik: AnonymizationResult) -> set[int]:
    return {i for span in wynik.spans for i in range(span.start, span.end)}


def _ukryte(tekst: str, wynik: AnonymizationResult, fragment: str) -> str:
    zakryte = _zakryte_znaki(wynik)
    zakresy = list(wystapienia(tekst, fragment))
    if not zakresy:
        raise ValueError(f"fragmentu {fragment!r} nie ma w próbie {tekst!r}")
    znaki = [i for od, do in zakresy for i in range(od, do) if tekst[i].isalnum()]
    trafione = sum(i in zakryte for i in znaki)
    return "ok" if trafione == len(znaki) else "CZĘŚĆ" if trafione else "PRZECIEK"


def ocen(proba: Proba, wynik: AnonymizationResult) -> str:
    """Oceń próbę: najgorszy wynik jej fragmentów."""
    oceny = [_ukryte(proba.tekst, wynik, fragment) for fragment in proba.ukryj]
    if "PRZECIEK" in oceny:
        return "PRZECIEK" if all(o == "PRZECIEK" for o in oceny) else "CZĘŚĆ"
    if "CZĘŚĆ" in oceny:
        return "CZĘŚĆ"
    zakryte = _zakryte_znaki(wynik)
    for fragment in proba.zostaw:
        if any(
            i in zakryte for od, do in wystapienia(proba.tekst, fragment) for i in range(od, do)
        ):
            return "NADMIAR"
    return "ok"


def _w_wierszu(tekst: str) -> str:
    return tekst.replace("\n", "\u23ce").replace("\t", "\u21e5")


def czesc_proby(pomiar: Pomiar, wszystko: bool) -> None:
    """Wypisz pojedyncze próby: wejście, wyjście, liczbę tokenów i ocenę."""
    suma: Counter[str] = Counter()
    znaleziska: dict[str, Counter[str]] = {}
    for kategoria, proby in PROBY.items():
        print(f"\n## {kategoria}")
        for proba in proby:
            wynik = pomiar.maskuj(proba.tekst)
            ocena = ocen(proba, wynik)
            if proba.granica and ocena != "ok":
                ocena = "granica"
            suma[ocena] += 1
            znaleziska.setdefault(proba.znalezisko, Counter())[ocena] += 1
            if ocena != "ok" or wszystko:
                tokeny = sum(wynik.entity_counts.values())
                print(f"{ocena:<9}{proba.znalezisko:<4} {_w_wierszu(proba.tekst)}")
                print(f"{'':<13} -> {_w_wierszu(wynik.anonymized)}  [tokenów: {tokeny}]")
    print("\nRazem:", ", ".join(f"{ocena} {ile}" for ocena, ile in suma.most_common()))
    for znalezisko, oceny in sorted(znaleziska.items()):
        if znalezisko != "-":
            print(f"  {znalezisko}: " + ", ".join(f"{o} {ile}" for o, ile in oceny.most_common()))
    if znaleziska["-"].keys() - {"ok", "granica"}:
        print("  próby kontrolne, które zawiodły:", dict(znaleziska["-"]))


ZNAK = {"ok": ".", "CZĘŚĆ": "część", "PRZECIEK": "PRZEC"}


def _tabela(
    tytul: str, wiersze: Iterable[str], kolumny: Iterable[str], ocena: Callable[[str, str], str]
) -> None:
    """Wypisz macierz ocen; kropka to wartość ukryta w całości."""
    wiersze, kolumny = list(wiersze), list(kolumny)
    print(f"\n## {tytul}")
    print("| |" + "|".join(kolumna.replace("|", "\\|") for kolumna in kolumny) + "|")
    print("|---" * (len(kolumny) + 1) + "|")
    zle = 0
    for wiersz in wiersze:
        oceny = [ocena(wiersz, kolumna) for kolumna in kolumny]
        zle += sum(o != "ok" for o in oceny)
        print(f"|{wiersz}|" + "|".join(ZNAK[o] for o in oceny) + "|")
    print(f"Nieukryte w całości: {zle} z {len(wiersze) * len(kolumny)}.")


def czesc_macierze(pomiar: Pomiar) -> None:
    """Wypisz macierze: separatory, pojemniki etykiet, granice, zapisy i odmiana nazwisk."""

    def separator(numer: str, nazwa: str) -> str:
        etykieta, czesci = NUMERY[numer]
        wartosc = SEPARATORY[nazwa].join(czesci)
        return pomiar.ukryte(etykieta + wartosc, wartosc)

    def pojemnik(rodzaj: str, nazwa: str) -> str:
        etykieta, klucz, wartosc = ETYKIETY[rodzaj]
        return pomiar.ukryte(POJEMNIKI[nazwa].format(e=etykieta, k=klucz, w=wartosc), wartosc)

    def granica(rodzaj: str, nazwa: str) -> str:
        przed, po = GRANICE[nazwa]
        return pomiar.ukryte(przed + WARTOSCI[rodzaj] + po, WARTOSCI[rodzaj])

    _tabela("Numer z poprawną sumą, separator grup", NUMERY, SEPARATORY, separator)
    _tabela("Etykieta i jej zapis (* z błędną sumą)", ETYKIETY, POJEMNIKI, pojemnik)
    _tabela("Otoczenie wartości", WARTOSCI, GRANICE, granica)

    print("\n## Nazwisko obok imienia: ile z", len(ODMIANA), "wyszło jawnie")
    for nazwa, wzor in ZAPISY.items():
        jawne = []
        for _, formy in ODMIANA:
            nazwisko = formy.split()[0]
            if pomiar.ukryte(wzor.format(i=IMIE[0], n=nazwisko), nazwisko) != "ok":
                jawne.append(nazwisko)
        print(f"|{nazwa}|{len(jawne)}|{', '.join(jawne)}|")

    print("\n## Odmiana: nazwisko samo w dalszym zdaniu i imię z nazwiskiem wersalikami")
    print("|typ|nazwisko|samo, jawne w przypadkach|WERSALIKI z imieniem, jawne w|")
    print("|---|---|---|---|")
    razem = [0, 0]
    for typ, wiersz in ODMIANA:
        formy = wiersz.split()
        samo, wersaliki = [], []
        for przypadek, forma, imie, zdanie in zip(PRZYPADKI, formy, IMIE, ZDANIA, strict=True):
            poczatek = f"Umowę podpisał {IMIE[0]} {formy[0]}. "
            wynik = pomiar.maskuj(poczatek + zdanie.format(forma))
            zakryte = _zakryte_znaki(wynik)
            od = len(poczatek) + zdanie.index("{")
            if not all(i in zakryte for i in range(od, od + len(forma))):
                samo.append(przypadek)
            osoba = f"{imie} {forma}".upper()
            if pomiar.ukryte(zdanie.format(osoba).upper(), forma.upper()) != "ok":
                wersaliki.append(przypadek)
        razem[0] += len(samo)
        razem[1] += len(wersaliki)
        if samo or wersaliki:
            print(f"|{typ}|{formy[0]}|{' '.join(samo)}|{' '.join(wersaliki)}|")
    prob = len(ODMIANA) * len(PRZYPADKI)
    print(f"Jawnie: samo nazwisko {razem[0]} z {prob}, wersaliki {razem[1]} z {prob}.")


# ---------- nadmiar na zbiorach z repozytorium ----------


#: Rekord, jaki agent czyta z narzędzia: klucz jest jedyną etykietą każdej wartości.
REKORD = {
    "firstName": "Szczepan",
    "lastName": "Żółw",
    "password": "Zima2026!",
    "city": "Radom",
    "street": "Lipowa 5",
    "krs": "0000123456",
    "birthDate": "1985-03-12",
    "nr_rej": "WX12345",
    "dowod": "ABC123456",
    "pesel": z_bledem(pesel("9945150123")),
}


def czesc_tura(pomiar: Pomiar) -> None:
    """Ten sam rekord wprost, jako wynik narzędzia w turze i przez ``mask_data``."""
    zapis = json.dumps(REKORD, ensure_ascii=False)
    narzedzie = {"role": "tool", "tool_call_id": "1", "content": zapis}
    drogi = {
        "anonymize": pomiar.anonimizator.anonymize_sync(zapis).anonymized,
        "wynik narzędzia": MaskedTurn(pomiar.anonimizator).mask_messages([narzedzie])[0]["content"],
        "mask_data": json.dumps(
            MaskedTurn(pomiar.anonimizator).mask_data(REKORD), ensure_ascii=False
        ),
    }
    print("\n## Rekord JSON: które pola wychodzą jawnie")
    for droga, wyszlo in drogi.items():
        jawne = [klucz for klucz, wartosc in REKORD.items() if wartosc in wyszlo]
        print(f"{droga}: {len(jawne)} z {len(REKORD)}: {', '.join(jawne)}")


def _zrodla(pomiar: Pomiar, tekst: str, od: int, do: int) -> str:
    """Podaj, którzy strażnicy sami z siebie wskazali coś w tym zakresie."""
    typy = pomiar.anonimizator.enabled
    trafienia = {
        f"{guard.name}/{span.entity_type}"
        for guard in pomiar.anonimizator.guards
        for span in guard.detect(tekst, typy)
        if span.start < do and od < span.end
    }
    return ", ".join(sorted(trafienia)) or "znana wartość"


def _puste_wyniki(sciezka: Path) -> Iterator[tuple[int, str]]:
    """Podaj teksty, o których test w pliku mówi, że sprawdzany strażnik nic w nich nie widzi.

    Czytane są funkcje, których jedyne ``assert`` porównuje coś z pustą listą albo z samym
    tekstem, a teksty stoją w ``pytest.mark.parametrize`` jako lista napisów. To strażnik po
    strażniku; tu te same teksty czyta cała domyślna konfiguracja, więc maska na nich nie zawsze
    jest błędem: tekst bez PESEL-u może mieć adres IP. Szablony z "{" są pomijane.
    """
    for funkcja in ast.walk(ast.parse(sciezka.read_text(encoding="utf-8"))):
        if not isinstance(funkcja, ast.FunctionDef):
            continue
        asercje = [w.test for w in ast.walk(funkcja) if isinstance(w, ast.Assert)]
        if len(asercje) != 1 or not _nic_nie_widzi(asercje[0]):
            continue
        for dekorator in funkcja.decorator_list:
            if not isinstance(dekorator, ast.Call) or len(dekorator.args) != 2:
                continue
            lista = dekorator.args[1]
            for element in lista.elts if isinstance(lista, ast.List | ast.Tuple) else ():
                if not isinstance(element, ast.Constant) or not isinstance(element.value, str):
                    continue
                if "{" not in element.value:
                    yield element.lineno, element.value


def _nic_nie_widzi(warunek: ast.expr) -> bool:
    """Czy asercja mówi "strażnik niczego nie znalazł", a nie sprawdza funkcji pomocniczej."""
    if not isinstance(warunek, ast.Compare) or not isinstance(warunek.ops[0], ast.Eq):
        return False
    wywolanie = ast.unparse(warunek.left)
    if not any(nazwa in wywolanie for nazwa in ("_found(", "masked(", ".detect(", "_secrets(")):
        return False
    prawa = warunek.comparators[0]
    pusta = isinstance(prawa, ast.List) and not prawa.elts
    return pusta or (isinstance(prawa, ast.Name) and prawa.id == "text")


def czesc_nadmiar(pomiar: Pomiar) -> None:
    """Policz maski poza złotym zbiorem i maski na negatywach z testów, z ich źródłem."""
    print("\n## Złoty zbiór: maski, które nie dotykają żadnej adnotacji")
    zrodla: Counter[str] = Counter()
    wszystkich = 0
    for plik in sorted(SAMPLES.glob("*.txt")):
        tekst, zloto = load_gold(plik.name)
        w_zlocie = {i for encja in zloto for i in range(encja.start, encja.end)}
        wynik = pomiar.maskuj(tekst)
        zakryte = _zakryte_znaki(wynik)
        wszystkich += len(wynik.spans)
        for span in wynik.spans:
            if not any(i in w_zlocie for i in range(span.start, span.end)):
                zrodlo = _zrodla(pomiar, tekst, span.start, span.end)
                zrodla[zrodlo] += 1
                print(f"|{plik.name}|{_w_wierszu(tekst[span.start : span.end])}|{zrodlo}|")
        for encja in zloto:
            if not all(i in zakryte for i in range(encja.start, encja.end)):
                print(f"|{plik.name}|PRZECIEK: {encja.value}|{encja.entity_type}|")
    print(f"Nadmiarowe: {sum(zrodla.values())} z {wszystkich} masek; {dict(zrodla)}")

    print("\n## Negatywy z tests/ czytane całą konfiguracją")
    teksty = 0
    zamaskowane: Counter[str] = Counter()
    testy = ROOT / "tests"
    for plik in (*sorted(testy.glob("test_*guard*.py")), testy / "test_recognizers_pl.py"):
        for wiersz, tekst in _puste_wyniki(plik):
            teksty += 1
            for span in pomiar.maskuj(tekst).spans:
                zrodlo = _zrodla(pomiar, tekst, span.start, span.end)
                zamaskowane[zrodlo] += 1
                kawalek = _w_wierszu(tekst[span.start : span.end])
                print(f"|{plik.name}:{wiersz}|{_w_wierszu(tekst)}|{kawalek}|{zrodlo}|")
    print(f"Tekstów: {teksty}, masek: {sum(zamaskowane.values())}")
    for zrodlo, ile in zamaskowane.most_common():
        print(f"  {ile:>3}  {zrodlo}")


def main() -> int:
    """Uruchom wybrane części pomiaru."""
    parser = argparse.ArgumentParser(description="Próby audytu R02: przecieki i nadmiar")
    parser.add_argument("--bez-ner", action="store_true", help="same reguły, bez modelu spaCy")
    parser.add_argument("--wszystko", action="store_true", help="wypisz także próby udane")
    parser.add_argument(
        "--czesc", choices=("proby", "macierze", "tura", "nadmiar"), help="jedna część"
    )
    opcje = parser.parse_args()
    pomiar = Pomiar(z_ner=not opcje.bez_ner)
    print("Konfiguracja:", "same reguły" if opcje.bez_ner else "reguły i spaCy (domyślna)")
    if opcje.czesc in (None, "proby"):
        czesc_proby(pomiar, opcje.wszystko)
    if opcje.czesc in (None, "macierze"):
        czesc_macierze(pomiar)
    if opcje.czesc in (None, "tura"):
        czesc_tura(pomiar)
    if opcje.czesc in (None, "nadmiar"):
        czesc_nadmiar(pomiar)
    print(f"\nTeksty, których nie udało się odtworzyć: {len(pomiar.zle_odtworzone)}")
    for tekst in pomiar.zle_odtworzone:
        print("  ", _w_wierszu(tekst))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
