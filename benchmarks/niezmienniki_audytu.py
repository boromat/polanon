r"""Próby audytu R03: czy rdzeń polanon trzyma swoje obietnice i ile to kosztuje.

To pomiar, nie test: skrypt niczego nie wymusza i kończy się kodem 0 także wtedy, gdy niezmiennik
jest złamany. Numer znaleziska odsyła do ``docs/audyt/03-rdzen.md``. Wszystkie dane są zmyślone,
skrypt nie używa sieci. Każda część mieści się w ok. minucie; części są niezależne.

Użycie:
    python benchmarks/niezmienniki_audytu.py losowe [ZIARNO]  # losowe rozmowy, same reguły
    python benchmarks/niezmienniki_audytu.py watki [--ner]    # 8 wątków x 200 dokumentów, asyncio
    python benchmarks/niezmienniki_audytu.py proby            # odtworzenia znalezisk
    python benchmarks/niezmienniki_audytu.py formy [--ner]    # formy nazwiska wychodzące jawnie
    python benchmarks/niezmienniki_audytu.py pamiec           # model po wyparciu z pamięci
    python benchmarks/niezmienniki_audytu.py koszt [--ner]    # czas i pamięć: 1 KB, 100 KB
    python benchmarks/niezmienniki_audytu.py koszt-1mb [--ner]
    python benchmarks/niezmienniki_audytu.py wzrost           # czas wobec liczby osób i ukośników
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import re
import statistics
import sys
import time
import tracemalloc
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

try:  # Windows nie ma tego modułu; testy biorą stąd tylko losowe osoby
    import resource
except ImportError:  # pragma: no cover - tylko Windows
    resource = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "benchmarks")]

from run import SAMPLES  # noqa: E402

from polanon import (  # noqa: E402
    Anonymizer,
    Guard,
    InMemoryMappingStore,
    Pseudonyms,
    Span,
    _matching,
    default_guards,
    leaked_tokens,
    tokens_in,
)
from polanon._inflection import CASE_NAMES, inflected, surname_forms  # noqa: E402
from polanon.policy import enabled_entities  # noqa: E402

KLUCZ = b"k" * 32
OSOBY = [
    "Jan Kowalski", "Anna Kowalska", "Adam Kozieł", "Adam Kozioł", "Piotr Lis", "Marek Zima",
    "Paweł Wróbel", "Anna Duda", "Zofia Wróblewska", "Tomasz Nowak", "Anna Nowak", "Jan Nowak",
    "Maria Zielińska", "Krzysztof Zieliński", "Ewa Lis", "Łukasz Żuk", "Jan Nowak-Kowalski",
]  # fmt: skip
INNE = [
    "50810112354", "PL61109010140000071219812874", "PL61 1090 1014 0000 0712 1981 2874",
    "jan.kowalski@example.com", "601 234 567", "+48 601234567", "Zorzabud Sp. z o.o.",
    "hasło: Zima2024!", "github.com/jkowalski", "jkowalski", "ul. Lipowa 5", "00-950 Warszawa",
    "<OSOBA_1>", "<OSOBA_7>", "<OSOBA_1:celownik>", "nr rej. WA 12345", "WA 12345", "PIN: 4821",
    "15.04.2025", "Umowę podpisał", "oraz", "dnia", "dla", "Zadzwoń do", "z", "zima", "lis",
    "kozła", "\\n", "„", "”", "Pan", "Pani",
]  # fmt: skip
IMIONA = ["Jan", "Adam", "Piotr", "Marek", "Tomasz", "Paweł", "Jakub", "Łukasz"]
_SYLABY = "ba bo cze da do ga go ka ko la le li lu ma mi mo na ni pa po ra ro sa su ta to wa"
SYLABY = _SYLABY.split()
_PROZA = "umowa została podpisana wczoraj a faktura czeka na opłacenie do końca miesiąca"
PROZA = _PROZA.split()


def anonimizator(ner: bool = False, **opcje: Any) -> Anonymizer:
    """Domyślne strażniki; bez `ner` same reguły."""
    return Anonymizer(default_guards(with_ner=ner), **opcje)


def losowe_osoby(liczba: int, los: random.Random) -> list[str]:
    """Różne zmyślone osoby: imię z listy i nazwisko z sylab."""
    osoby: dict[str, None] = {}
    while len(osoby) < liczba:
        rdzen = "".join(los.choice(SYLABY) for _ in range(los.randint(2, 4)))
        nazwisko = rdzen + los.choice(["wski", "cki", "czyk", "ski"])
        osoby[f"{los.choice(IMIONA)} {nazwisko.capitalize()}"] = None
    return list(osoby)


def _osoba(los: random.Random) -> str:
    napis = los.choice(OSOBY)
    if los.random() < 0.45:
        napis = inflected(napis, "PERSON", los.choice(list(CASE_NAMES))) or napis
    if los.random() < 0.4:
        napis = napis.split()[-1]
    if los.random() < 0.12:
        napis = napis.upper()
    return napis.replace(" ", los.choice([" "] * 18 + ["\n", "\u00a0"]))


def _tekst(los: random.Random) -> str:
    czesci = []
    for _ in range(los.randint(1, 10)):
        czesci.append(_osoba(los) if los.random() < 0.55 else los.choice(INNE))
        czesci.append(los.choice([" ", " ", " ", ", ", ". ", "\n", "; ", "\t"]))
    return "".join(czesci)


def _bez_pisowni(tekst: str) -> str:
    """Tekst bez różnic, które README dopuszcza: wielkość liter, odstępy, +48 przed telefonem."""
    znaki = "".join(znak for znak in tekst.casefold() if znak.isalnum() or znak == "+")
    return znaki.replace("+48", "").replace("+", "")


def losowe(ziarno: int, sekundy: float = 40) -> None:
    """Sprawdź niezmienniki na losowych rozmowach do czterech tur, do końca czasu."""
    los = random.Random(ziarno)  # noqa: S311
    anonimizuj = anonimizator().anonymize_sync
    wynik: Counter[str] = Counter()
    przyklady: dict[str, tuple[str, str]] = {}

    def zlamany(nazwa: str, tekst: str, maska: str) -> None:
        wynik[nazwa] += 1
        if nazwa not in przyklady or len(tekst) < len(przyklady[nazwa][0]):
            przyklady[nazwa] = (tekst, maska)

    koniec = time.monotonic() + sekundy
    while time.monotonic() < koniec:
        mapowanie: dict[str, str] = {}
        for _ in range(los.randint(1, 4)):
            tekst, przed = _tekst(los), dict(mapowanie)
            r = anonimizuj(tekst, mapowanie)
            maska = r.anonymized
            wynik["tekstów"] += 1
            if mapowanie != przed:
                zlamany("wejściowe mapowanie zmienione", tekst, maska)
            if any(r.mapping.get(token) != wartosc for token, wartosc in przed.items()):
                zlamany("stary wpis zgubiony lub zmieniony", tekst, maska)
            powtorka = anonimizuj(tekst, mapowanie)
            if (powtorka.anonymized, powtorka.mapping) != (maska, r.mapping):
                zlamany("to samo wejście, inny wynik", tekst, maska)
            wpisy = list(mapowanie.items())
            los.shuffle(wpisy)
            if anonimizuj(tekst, dict(wpisy)).anonymized != maska:
                zlamany("wynik zależy od kolejności kluczy mapowania (A38)", tekst, maska)
            if leaked_tokens(maska, r.mapping):
                zlamany("znana wartość została jawnie (A29)", tekst, maska)
            if not tokens_in(tekst) and anonimizuj(tekst, r.mapping).anonymized != maska:
                zlamany("ten sam tekst drugi raz: inna maska (A29)", tekst, maska)
            calosc = Anonymizer.restore(maska, r.mapping)
            if not any(przed.get(token, token) != token for token in tokens_in(tekst)):
                if _bez_pisowni(calosc) != _bez_pisowni(tekst):
                    zlamany("odtworzona inna treść", tekst, maska)
                elif calosc != tekst:
                    wynik["odtworzona inna pisownia (README)"] += 1
            strumien = Anonymizer.stream_restorer(r.mapping)
            kawalki, miejsce = [], 0
            while miejsce < len(maska):
                dalej = miejsce + los.randint(1, 6)
                kawalki.append(strumien.feed(maska[miejsce:dalej]))
                miejsce = dalej
            if "".join(kawalki) + strumien.flush() != calosc:
                zlamany("strumień inny niż całość", tekst, maska)
            mapowanie = r.mapping
    print(f"ziarno {ziarno}:", json.dumps(wynik, ensure_ascii=False))
    for nazwa, (tekst, maska) in przyklady.items():
        print(f"  {nazwa}\n    {tekst!r}\n    {maska!r}")


def _linie() -> list[str]:
    pliki = sorted(p for p in SAMPLES.iterdir() if p.suffix in (".txt", ".md"))
    return [w for p in pliki for w in p.read_text(encoding="utf-8").splitlines() if len(w) > 25]


def watki(ner: bool) -> None:
    """Porównaj 8 wątków x 200 dokumentów i asyncio z przebiegiem szeregowym."""
    los = random.Random(5)  # noqa: S311
    linie = _linie()
    ludzie = losowe_osoby(200, los)
    dokumenty = ["\n".join([f"Pisał {o}.", *los.sample(linie, 2)]) for o in ludzie]

    def swiezy() -> Anonymizer:
        nowy = anonimizator(ner)
        if ner:
            nowy.guards[-1].cache_texts = 0  # type: ignore[attr-defined]
        return nowy

    def rozmowa(a: Anonymizer, numer: int) -> tuple[list[str], dict[str, str]]:
        """Dwie tury jednej rozmowy; po każdej sprzątanie pamięci, jak robi to bramka."""
        tura = a.turn()
        maski = [tura.mask(dokumenty[numer]), tura.mask(f"Znów {ludzie[numer]} i Ewa Lis.")]
        _matching.forget()
        return maski, tura.mapping

    wspolny = swiezy()
    wzor = [rozmowa(wspolny, i) for i in range(200)]
    for przebieg in range(1, 4):
        with ThreadPoolExecutor(8) as pula:
            wyniki = list(pula.map(lambda i: rozmowa(wspolny, i), range(200)))
        rozne = sum(a != b for a, b in zip(wyniki, wzor, strict=True))
        print(f"wspólny Anonymizer, przebieg {przebieg}: różnic {rozne} z 200", flush=True)
    osobne = [swiezy() for _ in range(1 if ner else 8)]
    if not ner:
        with ThreadPoolExecutor(8) as pula:
            wyniki = list(pula.map(lambda i: rozmowa(osobne[i % 8], i), range(200)))
        rozne = sum(a != b for a, b in zip(wyniki, wzor, strict=True))
        print(f"osobne Anonymizery: różnic {rozne} z 200")

    async def razem() -> list[str]:
        wyniki = await asyncio.gather(*(wspolny.anonymize(d) for d in dokumenty))
        return [r.anonymized for r in wyniki]

    rozne = sum(a != b[0][0] for a, b in zip(asyncio.run(razem()), wzor, strict=True))
    print(f"asyncio.gather, wspólny Anonymizer: różnic {rozne} z 200")


class _Umowa(Guard):
    """Strażnik z typem własnym o etykiecie dłuższej niż 32 znaki."""

    name = "umowa"
    entity_types = frozenset({"NUMER_UMOWY_KREDYTOWEJ_HIPOTECZNEJ"})

    def detect(self, text: str, enabled: set[str]) -> list[Span]:
        """Zwróć każde "ZX-77"."""
        return [
            Span(m.start(), m.end(), "NUMER_UMOWY_KREDYTOWEJ_HIPOTECZNEJ")
            for m in re.finditer("ZX-77", text)
        ]


def _blad(wywolanie: Callable[[], object]) -> str:
    try:
        return repr(wywolanie())[:110]
    except Exception as exc:
        return f"{type(exc).__name__}: {str(exc)[:80]}"


def proby() -> None:
    """Odtwórz znaleziska jedno po drugim."""
    a = anonimizator()
    stale = anonimizator(pseudonyms=Pseudonyms(KLUCZ))
    print("A29 znana forma nazwiska zostaje jawna")
    r = a.anonymize_sync("Umowę podpisał Paweł Wróbel. Aneks dla Wróbla.\nTemat: Oferta Wróbla")
    print("   ", repr(r.anonymized), leaked_tokens(r.anonymized, r.mapping))

    print("A31 enabled_entities po cichu wyłącza maskowanie")
    for napis in ("PERSON,PESEL", "person,pesel", "PERSON;PESEL"):
        opcje = enabled_entities(napis)
        maska = anonimizator(enabled=opcje).anonymize_sync("Jan Kowalski, PESEL 50810112354")
        print(f"    {napis!r}: {sorted(opcje)} -> {maska.anonymized!r}")

    print("A32 ustęp nie wraca dokładnie z własnym mapowaniem")
    for tekst in (
        "Umowę podpisał Jan Kowalski. Pełnomocnik Jana Kowalskiego wniósł aneks.",
        "Jan Kowalski, dalej: JAN KOWALSKI",
    ):
        for nazwa, o in (
            ("numerowane mask_chunks", a.mask_chunks([tekst])),
            ("stałe index_chunks", stale.index_chunks([tekst], InMemoryMappingStore())),
        ):
            wrocilo = Anonymizer.restore(o.texts[0], o.mappings[0])
            print(f"    {nazwa}: {'dokładnie' if wrocilo == tekst else 'INACZEJ'} {wrocilo!r}")

    print("A33 równoległe wywołania jednej rozmowy")
    znane = a.anonymize_sync("Jan Kowalski").mapping

    async def naraz() -> list[Any]:
        teksty = ("Dzwoniła Anna Nowak.", "Pisał Piotr Zieliński.")
        return list(await asyncio.gather(*(a.anonymize(t, znane) for t in teksty)))

    pierwszy, drugi = asyncio.run(naraz())
    razem = pierwszy.mapping | drugi.mapping
    print(f"    {pierwszy.anonymized!r} -> {Anonymizer.restore(pierwszy.anonymized, razem)!r}")
    ludzie = losowe_osoby(48, random.Random(2))  # noqa: S311
    tura = a.turn()
    with ThreadPoolExecutor(8) as pula:
        maski = list(pula.map(tura.mask, ludzie))
    zle = sum(tura.restore(m) != o for m, o in zip(maski, ludzie, strict=True))
    print(f"    wspólna MaskedTurn w 8 wątkach: źle odtworzone {zle} z 48 (zależy od przebiegu)")

    print("A34 strumień wzięty przed maskowaniem nie odtwarza długich tokenów")
    for nazwa, inny, tekst in (
        ("etykieta 34 znaki", Anonymizer([_Umowa()]), "umowa ZX-77"),
        (
            "digits=24",
            anonimizator(pseudonyms=Pseudonyms(KLUCZ, digits=24)),
            "data urodzenia: 12.03.1985",
        ),
    ):
        tura = inny.turn()
        wczesny = tura.stream_restorer()
        maska = tura.mask(tekst)
        for kiedy, strumien in (("wcześnie", wczesny), ("po masce", tura.stream_restorer())):
            wrocilo = "".join(map(strumien.feed, maska)) + strumien.flush()
            print(f"    {nazwa}, {kiedy}: {'dobrze' if wrocilo == tekst else 'TOKEN ZOSTAŁ'}")

    print("A35 JSON z narzędzia po maskowaniu")

    def narzedzie(tresc: str) -> str:
        wynik = a.turn().mask_messages([{"role": "tool", "content": tresc}])
        return str(wynik[0]["content"])

    print("    urwane emoji, kodowanie UTF-8:", _blad(narzedzie(r'{"t": "ok \ud83d"}').encode))
    print("    1e999:", narzedzie('{"limit": 1e999}'))
    print("    0.10000000000000000555:", narzedzie('{"n": 0.10000000000000000555}'))
    gleboki = "[" * 3000 + "]" * 3000
    print("    3000 poziomów:", _blad(lambda: narzedzie(gleboki)))

    print("A36 zły typ argumentu")
    zle_wywolania: dict[str, Callable[[], object]] = {
        "anonymize_sync(None)": lambda: a.anonymize_sync(None),  # type: ignore[arg-type]
        "mapping z liczbą": lambda: a.anonymize_sync("x", {"<PESEL_1>": 1}),  # type: ignore[dict-item]
        "mapping z None": lambda: a.anonymize_sync("x", {"<PESEL_1>": None}),  # type: ignore[dict-item]
        "restore(mapping=[])": lambda: Anonymizer.restore("<OSOBA_1>", []),  # type: ignore[arg-type]
        "allowlist=[...]": lambda: anonimizator(allowlist=["X"]).anonymize_sync("x"),  # type: ignore[arg-type]
        "pseudonyms=bytes": lambda: anonimizator(pseudonyms=KLUCZ).anonymize_sync("Jan Kowalski"),
        "turn(known=[None])": lambda: a.turn(known=[None]),  # type: ignore[list-item]
    }
    for nazwa, wywolanie in zle_wywolania.items():
        print(f"    {nazwa}: {_blad(wywolanie)}")


def formy(ner: bool) -> None:
    """Policz, jak często forma nazwiska zamaskowana raz zostaje jawna gdzie indziej (A29)."""
    a = anonimizator(ner)
    drugie = ("Temat: Oferta {f}", "Dyrektor {f} odmówił.", "Faktura {f} 500 zł", "{f}",
              "Kopia: {f}, Gdynia", "Załącznik nr 2 - Oświadczenie {f}")  # fmt: skip
    osoby = [*OSOBY, "Marek Kwiatek", "Adam Dudek", "Tomasz Stępień", "Adam Gawron", "Ewa Zaręba"]
    wynik: Counter[str] = Counter()
    for osoba in osoby:
        for forma in {f for przypadek, f in surname_forms(osoba) if przypadek}:
            for szablon in drugie:
                tekst = f"Umowę zawiera {osoba}. Proszę przekazać {forma} aneks.\n"
                tekst += szablon.format(f=forma)
                r = a.anonymize_sync(tekst)
                wynik["razem"] += 1
                if leaked_tokens(r.anonymized, r.mapping):
                    wynik["anonymize_sync"] += 1
                    wynik[szablon] += 1
                tura = a.turn()
                wynik["turn.mask"] += bool(leaked_tokens(tura.mask(tekst), tura.mapping))
                tura = a.turn()
                maska = tura.mask_messages([{"role": "user", "content": tekst}])
                wynik["mask_messages"] += bool(leaked_tokens(maska, tura.mapping))
    print("ner" if ner else "reguły", json.dumps(wynik, ensure_ascii=False))


def pamiec() -> None:
    """Zamaskuj te same akapity dokumentacji świeżym i "zużytym" modelem (A37).

    Domyślna pamięć podręczna ma 20 000 tekstów; 64 pokazuje to samo bez czytania 20 000.
    """
    straznik: Any = default_guards(with_ner=True)[-1]
    straznik.cache_texts = 64
    a = Anonymizer([*default_guards(with_ner=False), straznik])

    def zapomnij() -> None:
        for magazyn in (straznik._found, straznik._words, straznik._reviewed):
            magazyn.clear()

    pliki = ("README.md", "README.pl.md", "docs/THREAT_MODEL.md")
    akapity = [x for p in pliki for x in (ROOT / p).read_text(encoding="utf-8").split("\n\n")]
    akapity = [x for x in akapity if 80 < len(x) < 1500 and "```" not in x]
    filtr = rozne = 0
    for numer, tekst in enumerate(akapity):
        zapomnij()
        pelny = a.anonymize_sync(tekst).anonymized
        straznik._words.clear()
        straznik._reviewed.clear()
        if a.anonymize_sync(tekst).anonymized == pelny:
            continue  # filtr ML niczego tu nie zdejmuje, więc jego brak nic nie zmienia
        filtr += 1
        znane = [max(tekst.split(), key=len)]  # tura z listą `known` to inny zestaw strażników
        zapomnij()
        swiezy = a.turn(known=znane).mask(tekst)
        zapomnij()
        a.anonymize_sync(tekst)
        for i in range(66):  # tekst jest wciąż używany, a jego słowa wypadają z pamięci
            straznik.detect(f"Notatka {numer}-{i}: Ewa z Gdyni.", a.enabled)
            straznik.detect(tekst, a.enabled)
        rozne += a.turn(known=znane).mask(tekst) != swiezy
    print(
        f"akapitów {len(akapity)}, filtr ML zdejmuje coś w {filtr}, po wyparciu inna maska {rozne}"
    )


def koszt(ner: bool, rozmiary: tuple[int, ...]) -> None:
    """Zmierz czas i szczyt pamięci maskowania próbek z repozytorium powielonych do rozmiaru."""
    linie = _linie()
    random.Random(3).shuffle(linie)  # noqa: S311
    baza = "\n".join(linie)
    a = anonimizator(ner)
    if ner:
        a.guards[-1].cache_texts = 0  # type: ignore[attr-defined]
    a.anonymize_sync("Jan Kowalski z Gdyni.")
    for znaki in rozmiary:
        tekst = (baza * (znaki // len(baza) + 1))[:znaki]
        powtorzen = 20 if znaki <= 1000 else 3 if znaki <= 100_000 else 1
        czasy = []
        for _ in range(powtorzen):
            _matching.forget()
            start = time.perf_counter()
            r = a.anonymize_sync(tekst)
            czasy.append(time.perf_counter() - start)
        opis = f"{znaki} znaków: {statistics.median(czasy) * 1000:.1f} ms (mediana z {powtorzen})"
        opis += f", wartości {len(r.mapping)}, zakresów {len(r.spans)}"
        if znaki <= 100_000:
            _matching.forget()
            tracemalloc.start()
            r = a.anonymize_sync(tekst)
            zostaje, szczyt = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            opis += f", tracemalloc szczyt {szczyt / 1e6:.2f} MB, zostaje {zostaje / 1e6:.2f} MB"
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 if resource else 0.0
        print("ner" if ner else "reguły", opis + f", RSS szczyt {rss:.0f} MB", flush=True)


def _czas(a: Anonymizer, tekst: str, mapowanie: dict[str, str] | None = None) -> float:
    _matching.forget()
    start = time.perf_counter()
    a.anonymize_sync(tekst, mapowanie)
    return time.perf_counter() - start


def wzrost() -> None:
    """Pokaż, gdzie czas rośnie szybciej niż rozmiar wejścia (A30, A39)."""
    los = random.Random(1)  # noqa: S311
    a = anonimizator()
    proza = " ".join(los.choice(PROZA) for _ in range(12_500))
    print(f"ta sama proza ({len(proza)} znaków), rośnie mapowanie")
    for liczba in (0, 500, 1000, 2000):
        znane = {f"<OSOBA_{i}>": o for i, o in enumerate(losowe_osoby(liczba, los), 1)}
        print(f"    {liczba} osób: {_czas(a, proza, znane):.2f} s", flush=True)
    print("lista osób, potem każde nazwisko samo")
    for liczba in (500, 1000, 2000):
        osoby = losowe_osoby(liczba, los)
        zdania = [f"Zapłacił {osoba.split()[1]}." for osoba in osoby]
        tekst = "\n".join([*osoby, *zdania])
        print(f"    {liczba} osób, {len(tekst)} znaków: {_czas(a, tekst):.2f} s", flush=True)
    for nazwa, wzor in (("odwrotne ukośniki", "\\"), ("Aa-Aa-Aa-...", "Aa-")):
        print(f"ciąg: {nazwa}")
        for znaki in (4000, 8000, 16_000):
            tekst = (wzor * znaki)[:znaki]
            print(f"    {znaki} znaków: {_czas(a, tekst):.2f} s", flush=True)


def main() -> None:
    """Uruchom wybraną część."""
    parser = argparse.ArgumentParser(description="Próby audytu R03: niezmienniki rdzenia.")
    czesci = ["losowe", "watki", "proby", "formy", "pamiec", "koszt", "koszt-1mb", "wzrost"]
    parser.add_argument("czesc", choices=czesci)
    parser.add_argument("ziarno", nargs="?", type=int, default=1)
    parser.add_argument("--ner", action="store_true", help="także model spaCy")
    args = parser.parse_args()
    if args.czesc == "losowe":
        losowe(args.ziarno)
    elif args.czesc == "watki":
        watki(args.ner)
    elif args.czesc == "proby":
        proby()
    elif args.czesc == "formy":
        formy(args.ner)
    elif args.czesc == "pamiec":
        pamiec()
    elif args.czesc == "wzrost":
        wzrost()
    else:
        koszt(args.ner, (1_000_000,) if args.czesc == "koszt-1mb" else (1000, 100_000))


if __name__ == "__main__":
    main()
