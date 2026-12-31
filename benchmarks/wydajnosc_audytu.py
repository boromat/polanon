"""Pomiary wydajności z rundy R09 audytu: czas, pamięć, etapy, skalowanie i wyrażenia regularne.

Wszystkie dane są zmyślone i powstają ze stałego ziarna: PESEL-e mają daty z XXIII wieku, a konta
nieistniejący numer banku. Korpusy trafiają do katalogu tymczasowego systemu, /tmp/korpusy. Bez
sieci i bez zmian w bibliotece:
etapy mierzą nakładki zakładane na funkcje na czas pomiaru.

    python benchmarks/wydajnosc_audytu.py korpusy             # zapisz korpusy i ich rozmiary
    python benchmarks/wydajnosc_audytu.py pomiar [--ner]      # czas i dopasowania
    python benchmarks/wydajnosc_audytu.py pamiec [--ner]      # szczyt pamięci
    python benchmarks/wydajnosc_audytu.py etapy [--ner]       # podział czasu na etapy
    python benchmarks/wydajnosc_audytu.py profil [--ner]      # TOP 10 funkcji z cProfile
    python benchmarks/wydajnosc_audytu.py reguly              # koszt każdej reguły na umowie 50 KB
    python benchmarks/wydajnosc_audytu.py skala [--ner]       # 1x, 2x, 4x, 8x i 10 000 dopasowań
    python benchmarks/wydajnosc_audytu.py rozmowa [--ner]     # wiele krótkich tekstów i mapowanie
    python benchmarks/wydajnosc_audytu.py wzorce              # wejścia ułożone z budowy wzorców
    python benchmarks/wydajnosc_audytu.py ciagi               # te same wejścia, całe maskowanie
    python benchmarks/wydajnosc_audytu.py prototypy [--ner]  # zysk z proponowanych napraw
    python benchmarks/wydajnosc_audytu.py etykiety            # prototyp dla etykiety i wielu spacji
    python benchmarks/wydajnosc_audytu.py kawalek             # RSS spaCy a CHUNK_CHARS
    python benchmarks/wydajnosc_audytu.py reszta [--ner]      # odtwarzanie, sweep, ustępy, filtr ML
    python benchmarks/wydajnosc_audytu.py bramka              # czy długie dopasowanie blokuje pętlę
    python benchmarks/wydajnosc_audytu.py import              # czas i pamięć importu
"""

from __future__ import annotations

import argparse
import cProfile
import gc
import importlib
import json
import os
import pkgutil
import pstats
import random
import re
import signal
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc
from collections import defaultdict
from collections.abc import Callable, Iterator
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from pathlib import Path

try:  # Windows nie ma tego modułu; testy biorą stąd tylko korpusy i pomiar czasu
    import resource
except ImportError:  # pragma: no cover - tylko Windows
    resource = None  # type: ignore[assignment]
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "benchmarks")]

from niezmienniki_audytu import losowe_osoby  # noqa: E402

import polanon  # noqa: E402
from polanon import Anonymizer, _detection, _matching, default_guards, pipeline  # noqa: E402
from polanon.guards import international  # noqa: E402
from polanon.guards.recognizers_pl import PATTERNS  # noqa: E402

KATALOG = Path(tempfile.gettempdir()) / "korpusy"  # /tmp/korpusy poza Windows
WYBRANE: set[str] = set()
ZDANIA = """Dziękujemy za przesłanie dokumentów w tej sprawie.
Termin odpowiedzi upływa z końcem przyszłego tygodnia.
Prosimy o potwierdzenie odbioru tej wiadomości.
Strony ustalają, że wynagrodzenie będzie płatne przelewem po odbiorze prac.
Wykonawca oświadcza, że posiada niezbędne doświadczenie i odpowiedni sprzęt.
Zamawiający może odstąpić od umowy, jeżeli opóźnienie przekroczy trzydzieści dni.
W razie pytań pozostajemy do dyspozycji w godzinach pracy biura.
Odpowiadałem za wdrożenie systemu magazynowego oraz szkolenia zespołu.
Do obowiązków należało przygotowanie raportów i kontakt z klientami.
Wszelkie zmiany wymagają formy pisemnej pod rygorem nieważności.
Załączniki stanowią integralną część niniejszego dokumentu.
The report was sent on time and the customer confirmed the delivery.""".splitlines()
MIASTA = ["Warszawa", "Kraków", "Gdynia", "Rzeszów", "Lublin", "Opole", "Toruń", "Radom"]
ULICE = ["Lipowa", "Polna", "Ogrodowa", "Krótka", "Leśna", "Szkolna"]


def pesel(los: random.Random) -> str:
    """Poprawny co do sumy PESEL z datą z XXIII wieku: nikt go nie ma."""
    cyfry = f"{los.randint(0, 99):02}{los.randint(1, 12) + 60}{los.randint(1, 28):02}"
    cyfry += f"{los.randint(0, 9999):04}"
    suma = sum(int(c) * w for c, w in zip(cyfry, (1, 3, 7, 9) * 3, strict=False))
    return cyfry + str((10 - suma % 10) % 10)


def iban(los: random.Random) -> str:
    """Poprawny co do sumy IBAN z numerem banku 00000000."""
    konto = "0" * 8 + f"{los.randrange(10**16):016}"
    kontrolne = 98 - int(konto + "252100") % 97
    caly = f"PL{kontrolne:02}{konto}"
    return " ".join(caly[i : i + 4] for i in range(0, len(caly), 4))


def dane_osoby(osoba: str, los: random.Random) -> str:
    """Wiersz z kilkoma danymi osoby, jak w nagłówku umowy albo w stopce."""
    adres = f"ul. {los.choice(ULICE)} {los.randint(1, 99)}, 00-{los.randint(100, 999)}"
    login = "".join(c for c in osoba.lower().replace(" ", ".") if c.isascii())
    czesci = [
        f"PESEL {pesel(los)}",
        f"tel. 500 000 {los.randint(100, 999)}",
        f"e-mail: {login}@example.com",
        f"zam. {adres} {los.choice(MIASTA)}",
        f"rachunek {iban(los)}",
    ]
    return f"{osoba}, " + ", ".join(los.sample(czesci, 3)) + "."


def dokument(znaki: int, los: random.Random, osob: int, co_ile: int) -> str:
    """Proza z danymi co `co_ile` zdań o `osob` osobach; akapity po sześć zdań."""
    osoby = losowe_osoby(osob, los)
    czesci: list[str] = []
    dlugosc = numer = 0
    while dlugosc < znaki:
        numer += 1
        if numer % co_ile == 1:
            zdanie = dane_osoby(los.choice(osoby), los)
        elif numer % co_ile == co_ile // 2:
            zdanie = f"Pracę odebrał {los.choice(osoby)}."
        else:
            zdanie = los.choice(ZDANIA)
        czesci.append(zdanie + ("\n\n" if numer % 6 == 0 else " "))
        dlugosc += len(czesci[-1])
    return "".join(czesci)[:znaki]


def korpusy() -> dict[str, str]:
    """Osiem korpusów (albo wybrane przez --korpus); te same przy każdym uruchomieniu."""
    los = random.Random(9)  # noqa: S311
    gotowe = {
        "czat": dokument(1_000, los, 1, 6),
        "email": dokument(5_000, los, 3, 12),
        "umowa": dokument(50_000, los, 6, 20),
        "cv+zalacznik": dokument(200_000, los, 12, 25),
        "500 PESEL": "\n".join(f"{i}. PESEL {pesel(los)}" for i in range(1, 501)),
        "500 nazwisk": "\n".join(losowe_osoby(500, los)),
        "2000 nazwisk": "\n".join(losowe_osoby(2000, los)),
        "proza bez danych": " ".join(los.choice(ZDANIA) for _ in range(800))[:50_000],
    }
    KATALOG.mkdir(exist_ok=True)
    for nazwa, tekst in gotowe.items():
        (KATALOG / f"{nazwa.replace(' ', '_')}.txt").write_text(tekst, encoding="utf-8")
    return {n: t for n, t in gotowe.items() if not WYBRANE or n in WYBRANE}


def anonimizator(ner: bool) -> Anonymizer:
    """Domyślne strażniki, bez pamięci wyników modelu, żeby powtórka mierzyła to samo."""
    a = Anonymizer(default_guards(with_ner=ner))
    if ner:
        a.guards[-1].cache_texts = 0  # type: ignore[attr-defined]
    a.anonymize_sync("Jan Kowalski z Gdyni.")
    return a


def czas(
    a: Anonymizer, tekst: str, mapowanie: dict[str, str] | None = None, razy: int = 3
) -> float:
    """Mediana sekund z `razy` przebiegów, każdy z pustą pamięcią wartości, jak w bramce."""
    wyniki = []
    for _ in range(razy):
        _matching.forget()
        gc.collect()
        start = time.perf_counter()
        a.anonymize_sync(tekst, mapowanie)
        wyniki.append(time.perf_counter() - start)
    return statistics.median(wyniki)


def pomiar(ner: bool) -> None:
    """Czas, czas na KB i liczba dopasowań każdego korpusu."""
    a = anonimizator(ner)
    print("| Korpus | Znaki | Czas | ms/KB | Zakresy | Wartości |")
    print("|---|---|---|---|---|---|")
    for nazwa, tekst in korpusy().items():
        t = czas(a, tekst, razy=15 if len(tekst) < 10_000 else 3)
        r = a.anonymize_sync(tekst)
        kb = len(tekst.encode()) / 1000
        print(
            f"| {nazwa} | {len(tekst)} | {t * 1000:.0f} ms | {t * 1000 / kb:.1f} "
            f"| {len(r.spans)} | {len(r.mapping)} |",
            flush=True,
        )


def pamiec(ner: bool) -> None:
    """Szczyt tracemalloc i RSS; osobno od czasu, bo tracemalloc spowalnia maskowanie 10 razy."""
    a = anonimizator(ner)
    for nazwa, tekst in korpusy().items():
        _matching.forget()
        gc.collect()
        tracemalloc.start()
        a.anonymize_sync(tekst)
        zostaje, szczyt = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 if resource else 0.0
        print(
            f"{nazwa}: szczyt {szczyt / 1e6:.1f} MB, zostaje {zostaje / 1e6:.1f} MB, "
            f"RSS dotąd {rss:.0f} MB",
            flush=True,
        )


@contextmanager
def nakladki(a: Anonymizer, suma: dict[str, float]) -> Iterator[None]:
    """Mierz czas etapów. Etap wywołany w innym mierzonym etapie liczy się do zewnętrznego."""
    stare: list[tuple[Any, str, Any, bool]] = []
    glebokosc = [0]

    def zmierz(obiekt: Any, nazwa: str, etap: str) -> None:
        dawna = getattr(obiekt, nazwa)

        def nowa(*args: Any, **kwargs: Any) -> Any:
            if glebokosc[0]:
                return dawna(*args, **kwargs)
            glebokosc[0] += 1
            start = time.perf_counter()
            try:
                return dawna(*args, **kwargs)
            finally:
                suma[etap] += time.perf_counter() - start
                glebokosc[0] -= 1

        stare.append((obiekt, nazwa, dawna, nazwa in vars(obiekt)))
        setattr(obiekt, nazwa, nowa)

    for straznik in a.guards:
        zmierz(straznik, "detect", f"strażnik {straznik.name}")
        if hasattr(straznik, "_review"):
            zmierz(straznik, "_review", f"filtr ML ({straznik.name})")
    for nazwa in (
        "detection_view",
        "without_institutions",
        "_resolved",
        "_known_from",
        "logins_of",
    ):
        zmierz(pipeline, nazwa, nazwa)
    for nazwa in ("place_known_values", "form_matches", "towns_of_places", "merge_spans"):
        zmierz(pipeline, nazwa, nazwa)
    for nazwa in ("_stray_pieces", "_substitute"):
        zmierz(pipeline, nazwa, nazwa)
    zmierz(pipeline.Haystack, "of", "Haystack")
    zmierz(_detection, "without_quotes", "without_quotes")
    try:
        yield
    finally:
        for obiekt, nazwa, dawna, wlasna in reversed(stare):
            if wlasna and obiekt is not pipeline.Haystack:
                setattr(obiekt, nazwa, dawna)
            elif obiekt is pipeline.Haystack:
                setattr(obiekt, nazwa, classmethod(dawna.__func__))
            else:
                delattr(obiekt, nazwa)


def etapy(ner: bool) -> None:
    """Udział etapów w czasie każdego korpusu, bez cProfile, który zawyża drobne funkcje."""
    a = anonimizator(ner)
    for nazwa, tekst in korpusy().items():
        suma: dict[str, float] = defaultdict(float)
        _matching.forget()
        with nakladki(a, suma):
            start = time.perf_counter()
            a.anonymize_sync(tekst)
            calosc = time.perf_counter() - start
        suma["reszta"] = calosc - sum(suma.values())
        najwieksze = sorted(suma.items(), key=lambda para: -para[1])
        opis = ", ".join(f"{e} {100 * s / calosc:.0f}%" for e, s in najwieksze if s > 0.01 * calosc)
        print(f"{nazwa} ({calosc * 1000:.0f} ms): {opis}", flush=True)


def profil(ner: bool) -> None:
    """TOP 10 po czasie własnym i po liczbie wywołań, na czterech korpusach."""
    a = anonimizator(ner)
    wszystkie = korpusy()
    for nazwa in ("umowa", "cv+zalacznik", "500 PESEL", "2000 nazwisk"):
        _matching.forget()
        p = cProfile.Profile()
        p.enable()
        a.anonymize_sync(wszystkie[nazwa])
        p.disable()
        dane = pstats.Stats(p)
        razem = dane.total_tt  # type: ignore[attr-defined]
        for tytul, klucz in (("czas własny", 2), ("wywołania", 1)):
            print(f"{nazwa}: TOP 10, {tytul} (razem {razem:.2f} s pod profilerem)")
            wiersze = sorted(dane.stats.items(), key=lambda w: -w[1][klucz])  # type: ignore[attr-defined]
            for (plik, linia, funkcja), (_, wywolan, wlasny, laczny, _c) in wiersze[:10]:
                gdzie = f"{plik.split('polanon/')[-1]}:{linia} " if linia else ""
                print(f"    {wlasny:7.3f} s {laczny:7.3f} s {wywolan:9d}  {gdzie}{funkcja}")


def reguly(ner: bool) -> None:
    """Koszt każdej reguły `intl` i `regex_pl` na umowie 50 KB; bez zmian w bibliotece."""
    del ner
    tekst = korpusy()["umowa"]
    wszystkie = {f"intl.RULES[{i}] {r[0]}": r[1] for i, r in enumerate(international.RULES)}
    wszystkie |= {f"recognizers_pl.PATTERNS[{i}] {r[0]}": r[1] for i, r in enumerate(PATTERNS)}
    koszty = []
    for nazwa, wzorzec in wszystkie.items():
        razy = []
        for _ in range(5):
            start = time.perf_counter()
            trafien = sum(1 for _ in wzorzec.finditer(tekst))
            razy.append(time.perf_counter() - start)
        koszty.append((statistics.median(razy), trafien, nazwa))
    suma = sum(k for k, _, _ in koszty)
    print(f"reguł {len(koszty)}, razem {suma * 1000:.0f} ms na {len(tekst)} znaków")
    print(f"bez żadnego trafienia: {sum(k for k, t, _ in koszty if not t) * 1000:.0f} ms")
    for koszt, trafien, nazwa in sorted(koszty, reverse=True)[:15]:
        print(
            f"    {koszt * 1000:6.1f} ms {100 * koszt / suma:4.0f}%  trafień {trafien:4}  {nazwa}"
        )


def tabela(a: Anonymizer) -> None:
    """Zwykła tabela wyrównana spacjami, jak z PDF albo wydruku: 200 wierszy „Adres”, „Contact”."""
    for odstep in (1, 40, 80, 160):
        wiersze = [f"Adres{' ' * odstep}brak\nContact{' ' * odstep}brak" for _ in range(100)]
        t = czas(a, "\n".join(wiersze))
        print(f"tabela, 200 wierszy, odstęp {odstep} spacji: {t:.2f} s", flush=True)


def skala(ner: bool) -> None:
    """Czas przy podwajaniu tekstu; wykładnik to log2 ilorazu ostatnich dwóch czasów."""
    a = anonimizator(ner)
    los = random.Random(4)  # noqa: S311
    osoby = losowe_osoby(4000, los)
    krok = 12_500 if ner else 25_000
    rodzaje: dict[str, Callable[[int], str]] = {
        "proza, 6 osób": lambda n: dokument(krok * n, random.Random(5), 6, 20),  # noqa: S311
        "proza, osób tyle co KB": lambda n: dokument(
            krok * n,
            random.Random(5),  # noqa: S311
            krok * n // 1000,
            6,
        ),
        "jeden wiersz": lambda n: dokument(krok * n, random.Random(5), 6, 20).replace("\n", " "),  # noqa: S311
        "PESEL-e": lambda n: "\n".join(f"PESEL {pesel(los)}" for _ in range(500 * n)),
        "nazwiska": lambda n: "\n".join(osoby[: 500 * n]),
    }
    for nazwa, tekst in rodzaje.items():
        czasy = [czas(a, tekst(n), razy=3 if n < 4 and not ner else 1) for n in (1, 2, 4, 8)]
        wsp = " / ".join(f"{t / czasy[0]:.1f}x" for t in czasy)
        print(f"{nazwa}: " + " / ".join(f"{t:.2f}" for t in czasy) + f" s = {wsp}", flush=True)
    tabela(a)
    for nazwa, tekst in (
        ("10 000 różnych PESEL-i", "\n".join(f"PESEL {pesel(los)}" for _ in range(10_000))),
        ("10 000 razy ten sam PESEL", "\n".join([f"PESEL {pesel(los)}"] * 10_000)),
        ("10 000 razy 10 osób", "\n".join(los.choice(osoby[:10]) for _ in range(10_000))),
    ):
        _matching.forget()
        start = time.perf_counter()
        r = a.anonymize_sync(tekst)
        t = time.perf_counter() - start
        zgodne = a.restore(r.anonymized, r.mapping) == tekst
        print(
            f"{nazwa}: {t:.2f} s, {len(tekst)} znaków, "
            f"zakresów {len(r.spans)}, odtworzone {zgodne}",
            flush=True,
        )


def rozmowa(ner: bool) -> None:
    """Koszt wielu krótkich tekstów zależnie od rozmiaru mapowania; potem leaked_tokens."""
    a = anonimizator(ner)
    los = random.Random(6)  # noqa: S311
    print("200 krótkich tekstów (ok. 70 znaków) bez danych, rośnie mapowanie")
    teksty = [f"{los.choice(ZDANIA)} ({i})" for i in range(200)]
    for liczba in (0, 100, 400, 1600):
        znane = {f"<OSOBA_{i}>": o for i, o in enumerate(losowe_osoby(liczba, los), 1)}
        _matching.forget()
        for tekst in teksty[:3]:
            a.anonymize_sync(tekst, znane)
        start = time.perf_counter()
        for tekst in teksty:
            a.anonymize_sync(tekst, znane)
        t = (time.perf_counter() - start) / len(teksty)
        start = time.perf_counter()
        polanon.leaked_tokens(teksty, znane)
        kontrola = (time.perf_counter() - start) / len(teksty)
        print(
            f"    {liczba} osób: {t * 1000:.2f} ms na tekst, "
            f"leaked_tokens {kontrola * 1000:.2f} ms",
            flush=True,
        )
    print("mask_messages: rozmowa, w której każda wiadomość dodaje osobę")
    for liczba in (25, 50, 100, 200):
        wiadomosci = [
            {"role": "user", "content": f"{los.choice(ZDANIA)} Dzwonił {o}. {los.choice(ZDANIA)}"}
            for o in losowe_osoby(liczba, los)
        ]
        _matching.forget()
        start = time.perf_counter()
        a.turn().mask_messages(wiadomosci)
        t = time.perf_counter() - start
        print(
            f"    {liczba} wiadomości: {t:.2f} s, {t / liczba * 1000:.1f} ms na wiadomość",
            flush=True,
        )
    print("leaked_tokens, gdy coś wyciekło (każdy token sprawdzany osobno), tekst 50 KB")
    tekst = korpusy()["proza bez danych"]
    for liczba in (50, 100, 200):
        osoby = losowe_osoby(liczba, los)
        znane = {f"<OSOBA_{i}>": o for i, o in enumerate(osoby, 1)}
        for opis, wejscie in (("czysty", tekst), ("z wyciekiem", f"{tekst} {osoby[0]}")):
            start = time.perf_counter()
            ile = len(polanon.leaked_tokens(wejscie, znane))
            print(
                f"    {liczba} osób, {opis}: {time.perf_counter() - start:.2f} s, tokenów {ile}",
                flush=True,
            )


def wszystkie_wzorce() -> dict[str, re.Pattern[str]]:
    """Każdy skompilowany wzorzec na poziomie modułów pakietu, także w krotkach i słownikach."""
    znalezione: dict[str, re.Pattern[str]] = {}

    def zbierz(nazwa: str, wartosc: Any, poziom: int = 0) -> None:
        if isinstance(wartosc, re.Pattern) and isinstance(wartosc.pattern, str):
            znalezione.setdefault(wartosc.pattern, wartosc)
            nazwy.setdefault(wartosc.pattern, nazwa)
        elif getattr(wartosc, "cache_info", None) and (
            wartosc.__annotations__.get("return") == "re.Pattern[str]"
        ):
            zbierz(nazwa, wartosc(), poziom)  # kompilowany dopiero przy pierwszym użyciu
        elif poziom < 4 and isinstance(wartosc, dict):
            for klucz, element in wartosc.items():
                zbierz(f"{nazwa}[{klucz!r}]"[:80], element, poziom + 1)
        elif poziom < 4 and isinstance(wartosc, tuple | list | frozenset):
            for i, element in enumerate(wartosc):
                zbierz(f"{nazwa}[{i}]", element, poziom + 1)

    nazwy: dict[str, str] = {}
    for modul in pkgutil.walk_packages(polanon.__path__, "polanon."):
        if modul.name.endswith("__main__") or "integrations" in modul.name:
            continue
        try:
            wczytany = importlib.import_module(modul.name)
        except ImportError:
            continue
        for nazwa, wartosc in vars(wczytany).items():
            zbierz(f"{modul.name.removeprefix('polanon.')}.{nazwa}", wartosc)
        if modul.name.endswith("._personal_numbers"):  # kompilowane przy pierwszym użyciu
            zbierz("_personal_numbers.RULES", tuple(w[0] for w in wczytany.patterns()))
        if modul.name.endswith("._labelled_numbers"):
            wzory = (*(regula[2] for regula in wczytany.RULES), wczytany._AND_ANOTHER)
            zbierz("_labelled_numbers.RULES", tuple(map(re.compile, wzory)))
    return {nazwy[wzor]: wzorzec for wzor, wzorzec in znalezione.items()}


ALFABET = "aAbkŻ1059 .,-/:\n\"'<>[](){}_=@\\+#%&;|„”"


def _przyklad(drzewo: Any, los: random.Random, pompy: list[str], przed: str = "") -> str:
    """Tekst pasujący do drzewa wzorca. Do `pompy` trafia (początek, powtarzany kawałek)."""
    wynik = ""
    for op, arg in drzewo:
        nazwa = str(op)
        if nazwa == "LITERAL":
            wynik += chr(arg)
        elif nazwa == "NOT_LITERAL":
            wynik += next(c for c in ALFABET if ord(c) != arg)
        elif nazwa == "ANY":
            wynik += los.choice("aA1 ")
        elif nazwa == "IN":
            wynik += _znak(arg, los)
        elif nazwa in ("MAX_REPEAT", "MIN_REPEAT", "POSSESSIVE_REPEAT"):
            ile, do, wnetrze = arg
            kawalek = _przyklad(wnetrze, los, pompy, przed + wynik)
            if int(do) > 20 and kawalek:
                drugi = _przyklad(wnetrze, los, [], przed + wynik)
                pompy.append((przed + wynik, kawalek))  # type: ignore[arg-type]
                pompy.append((przed + wynik, kawalek + drugi))  # type: ignore[arg-type]
            wynik += kawalek * max(int(ile), los.choice([0, 1]) if int(do) else 0)
        elif nazwa == "SUBPATTERN":
            wynik += _przyklad(arg[3], los, pompy, przed + wynik)
        elif nazwa == "ATOMIC_GROUP":
            wynik += _przyklad(arg, los, pompy, przed + wynik)
        elif nazwa == "BRANCH":
            wynik += _przyklad(los.choice(arg[1]), los, pompy, przed + wynik)
        elif nazwa == "ASSERT" and arg[0] == 1:
            _przyklad(arg[1], los, pompy, przed + wynik)
    return wynik


def _znak(zbior: Any, los: random.Random) -> str:
    neg = bool(zbior) and str(zbior[0][0]) == "NEGATE"
    czesci = zbior[1:] if neg else zbior

    def pasuje(znak: str) -> bool:
        kod = ord(znak)
        for op, arg in czesci:
            nazwa = str(op)
            if nazwa == "LITERAL" and kod == arg:
                return True
            if nazwa == "RANGE" and arg[0] <= kod <= arg[1]:
                return True
            if nazwa == "CATEGORY":
                kategoria = str(arg)
                cecha = (
                    znak.isdigit() if "DIGIT" in kategoria
                    else znak.isspace() if "SPACE" in kategoria
                    else znak.isalnum() or znak == "_"
                )  # fmt: skip
                if cecha != ("NOT" in kategoria):
                    return True
        return False

    dobre = [znak for znak in ALFABET if pasuje(znak) != neg]
    if dobre:
        return los.choice(dobre)
    for op, arg in czesci:
        if str(op) == "LITERAL":
            return chr(arg)
        if str(op) == "RANGE":
            return chr(arg[0])
    return "a"


class _ZaDlugoError(Exception):
    pass


def _przerwij(_sygnal: int, _ramka: Any) -> None:
    raise _ZaDlugoError


def _czas_wzorca(wzorzec: re.Pattern[str], tekst: str, limit: float) -> float:
    signal.signal(signal.SIGALRM, _przerwij)
    signal.setitimer(signal.ITIMER_REAL, limit)
    start = time.perf_counter()
    try:
        for _ in wzorzec.finditer(tekst):
            pass
    except _ZaDlugoError:
        return limit
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    return time.perf_counter() - start


def podejrzany(nazwa: str, prob: int = 25) -> tuple[str, str, str, str, float, float] | None:
    """Najgorsze wejście „początek + kawałek razy n + koniec” dla wzorca i jego czasy, albo None."""
    signal.signal(signal.SIGALRM, _przerwij)
    los = random.Random(11)  # noqa: S311
    koniec_prob = time.monotonic() + 5
    if wzorzec := wszystkie_wzorce().get(nazwa):
        # Wzorzec z `re.ASCII` nie przyjmuje `re.UNICODE`; od R45 zatrzymywał cały pomiar.
        znaki = re.ASCII if wzorzec.flags & re.ASCII else re.UNICODE
        drzewo = re._parser.parse(wzorzec.pattern, wzorzec.flags & ~re.UNICODE | znaki)  # type: ignore[attr-defined]
        wejscia: set[tuple[str, str]] = set()
        for _ in range(prob):
            pompy: list[Any] = []
            _przyklad(drzewo, los, pompy)
            wejscia.update((p[-60:], k) for p, k in pompy if len(k) < 200)
            # Cały początek powtarzany w kółko: wiele miejsc, od których próba idzie daleko.
            wejscia.update(("", (p + k)[-60:]) for p, k in pompy)
        najgorszy = ("", "", "", 0.0, 0.0)
        for poczatek, kawalek in sorted(wejscia):
            if time.monotonic() > koniec_prob:
                break
            for koniec in ("", "\x00", "!"):

                def tekst(n: int, p: str = poczatek, k: str = kawalek, e: str = koniec) -> str:
                    return p + (k * (n // len(k) + 1))[:n] + e

                maly = _czas_wzorca(wzorzec, tekst(2000), 1)
                if maly > max(1.3 * najgorszy[3], 0.002):
                    duzy = _czas_wzorca(wzorzec, tekst(4000), 4)
                    if duzy > 2.8 * maly or maly >= 1:
                        najgorszy = (poczatek, kawalek, koniec, maly, duzy)
        if najgorszy[3]:
            return (nazwa, *najgorszy)
    return None


def wzorce() -> None:
    """Wypisz wzorce, których czas przy podwojeniu tekstu rośnie więcej niż 2,8 raza."""
    nazwy = list(wszystkie_wzorce())
    print(f"wzorców: {len(nazwy)}")
    zapis = []
    with ProcessPoolExecutor(4) as pula:
        wyniki = [w for w in pula.map(podejrzany, nazwy) if w is not None]
    for nazwa, poczatek, kawalek, koniec, maly, duzy in sorted(wyniki, key=lambda w: -w[5]):
        print(
            f"{nazwa}: 2 KB {maly * 1000:.0f} ms, 4 KB {duzy * 1000:.0f} ms ({duzy / maly:.1f}x) "
            f"{poczatek!r} + {kawalek!r} * n + {koniec!r}",
            flush=True,
        )
        zapis.append([nazwa, poczatek, kawalek, koniec])
    KATALOG.mkdir(exist_ok=True)
    (KATALOG / "ciagi.json").write_text(json.dumps(zapis), encoding="utf-8")


LIMIT = 8.0


def _ciag(zadanie: tuple[str, str, str, str]) -> tuple[str, list[float]]:
    """Czasy maskowania (same reguły) wejścia 1, 2, 4 i 8 KB; przerywane po LIMIT sekundach."""
    nazwa, poczatek, kawalek, koniec = zadanie
    signal.signal(signal.SIGALRM, _przerwij)
    a = anonimizator(False)
    czasy: list[float] = []
    for n in (1000, 2000, 4000, 8000):
        tekst = poczatek + (kawalek * (n // len(kawalek) + 1))[:n] + koniec
        start = time.perf_counter()
        signal.setitimer(signal.ITIMER_REAL, LIMIT)
        try:
            a.anonymize_sync(tekst)
        except _ZaDlugoError:
            czasy.append(LIMIT)
            break
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        czasy.append(time.perf_counter() - start)
    return f"{nazwa}: {poczatek!r} + {kawalek!r} * n + {koniec!r}", czasy


def ciagi(ner: bool) -> None:
    """Wejścia znalezione przez `wzorce` przez całe maskowanie samymi regułami."""
    del ner
    zadania = json.loads((KATALOG / "ciagi.json").read_text())
    with ProcessPoolExecutor(4) as pula:
        wyniki = list(pula.map(_ciag, zadania))
    print("czas dla 1 / 2 / 4 / 8 KB; >= oznacza przerwanie")
    for opis, czasy in sorted(wyniki, key=lambda w: (len(w[1]), -w[1][-1])):
        if czasy[-1] > 0.3:
            znak = ">=" if czasy[-1] >= LIMIT else ""
            print(
                "    "
                + " / ".join(f"{t:.2f}" for t in czasy[:-1])
                + f" / {znak}{czasy[-1]:.2f} s  {opis}"
            )


def _wynik(a: Anonymizer, tekst: str, znane: dict[str, str] | None) -> tuple[Any, ...]:
    r = a.anonymize_sync(tekst, znane)
    return r.anonymized, r.mapping, r.spans


def prototypy(ner: bool) -> None:
    """Zysk z napraw proponowanych w 09-wydajnosc.md, nałożonych tylko w pamięci tego procesu.

    Każdy prototyp daje też odpowiedź, czy wynik maskowania korpusów się nie zmienił.
    """
    from functools import lru_cache

    from polanon import _canonical
    from polanon.guards import recognizers_pl

    a = anonimizator(ner)
    los = random.Random(6)  # noqa: S311
    znane = {f"<OSOBA_{i}>": o for i, o in enumerate(losowe_osoby(400, los), 1)}
    wejscia: dict[str, tuple[str, dict[str, str] | None]] = {
        n: (t, None) for n, t in korpusy().items()
    }
    wejscia["zdanie, 400 osób w mapowaniu"] = (ZDANIA[3], znane)
    probki = [p.read_text(encoding="utf-8") for p in (ROOT / "benchmarks/samples").iterdir()]

    def pomiary() -> tuple[dict[str, float], list[Any]]:
        czasy = {}
        for nazwa, (tekst, mapa) in wejscia.items():
            if mapa is None:
                czasy[nazwa] = czas(a, tekst)
                continue
            a.anonymize_sync(tekst, mapa)  # reszta pamięci podręcznych już ciepła, jak w rozmowie
            razy = []
            for _ in range(10):
                start = time.perf_counter()
                a.anonymize_sync(tekst, mapa)
                razy.append(time.perf_counter() - start)
            czasy[nazwa] = statistics.median(razy)
        wyniki = [_wynik(a, t, m) for t, m in wejscia.values()]
        return czasy, wyniki + [_wynik(a, t, None) for t in probki]

    przed, wzor = pomiary()

    def porownaj(tytul: str) -> None:
        po, wyniki = pomiary()
        print(f"{tytul}; wyniki bez zmian: {wyniki == wzor}")
        for nazwa, t in po.items():
            print(
                f"    {nazwa}: {przed[nazwa] * 1000:.1f} -> {t * 1000:.1f} ms "
                f"({100 * (t / przed[nazwa] - 1):+.0f}%)"
            )

    dawne = pipeline.canonical
    pipeline.canonical = lru_cache(65_536)(_canonical.canonical)  # type: ignore[attr-defined]
    porownaj("lru_cache na canonical() (pipeline.py:200)")
    pipeline.canonical = dawne  # type: ignore[attr-defined]

    reguly_intl = list(international.RULES)
    form = re.compile(rf"(?:{international._LEGAL_FORMS}|{international._CAPS_LEGAL_FORMS})(?!\w)")

    class Tylko:
        """Wzorzec ORG uruchamiany tylko wtedy, gdy w tekście jest forma prawna."""

        def __init__(self, wzorzec: re.Pattern[str]) -> None:
            self.wzorzec = wzorzec

        def finditer(self, tekst: str) -> Any:
            return self.wzorzec.finditer(tekst) if form.search(tekst) else iter(())

    international.RULES[:] = [
        (r[0], Tylko(r[1]), *r[2:]) if r[0] == "ORG" else r  # type: ignore[misc]
        for r in reguly_intl
    ]
    porownaj("ORG w intl tylko przy formie prawnej w tekście (international.py:733)")
    international.RULES[:] = reguly_intl

    wzor_gps = recognizers_pl.LABELLED_COORDINATES_PATTERN.pattern
    grupa = r"(?:\s*\(?(?:gps|wgs\s?-?84|geograficzn\w*|geogr\.)\)?)*"
    assert grupa in wzor_gps
    nowy = re.compile(wzor_gps.replace(grupa, grupa + "+"))
    for ile in (18, 20):
        tekst = "gps(geograficzn1" * ile
        opis = [
            _czas_wzorca(w, tekst, 60) for w in (recognizers_pl.LABELLED_COORDINATES_PATTERN, nowy)
        ]
        print(
            f"GPS z grupą zaborczą, {ile} powtórzeń: "
            f"{opis[0] * 1000:.1f} -> {opis[1] * 1000:.2f} ms"
        )
    for tekst in (
        "GPS: 50,0413 21,9990",
        "współrzędne geograficzne (WGS84): 50.0413, 21.9990",
        "lokalizacja (GPS) 50,0413; 21,9990",
        "współrzędne: 50,0413 21,9990",
    ):
        pary = [
            [m["value"] for m in w.finditer(tekst)]
            for w in (recognizers_pl.LABELLED_COORDINATES_PATTERN, nowy)
        ]
        print(f"    {tekst!r}: zgodne {pary[0] == pary[1]}, trafień {len(pary[0])}")


def etykiety(ner: bool) -> None:
    """Prototyp naprawy „etykieta, potem dużo spacji”: gwiazdki obok siebie rozdzielone znakiem."""
    from polanon.guards import recognizers_pl

    a = anonimizator(ner)
    probki = [p.read_text(encoding="utf-8") for p in (ROOT / "benchmarks/samples").iterdir()]
    probki += list(korpusy().values())
    wzor = [_wynik(a, t, None) for t in probki]
    tabela(a)
    dawny_adres = recognizers_pl.ADDRESS_AFTER_LABEL_PATTERN
    if r"[ \t]*:?[ \t]*(?P<value>" not in dawny_adres.pattern:
        print("wzorce są już naprawione w bibliotece (R11), prototyp nie ma czego zmieniać")
        return
    dawne_intl, dawne_pl = list(international.RULES), list(PATTERNS)

    def zmien(wzorzec: re.Pattern[str], stary: str, nowy: str) -> re.Pattern[str]:
        assert wzorzec.pattern.count(stary) == 1
        return re.compile(wzorzec.pattern.replace(stary, nowy), wzorzec.flags & ~re.UNICODE)

    adres = zmien(dawny_adres, r"[ \t]*:?[ \t]*(?P<value>", r"[ \t]*+(?::[ \t]*+)?(?P<value>")
    kontakt = zmien(
        international.RULES[32][1],
        r"[ \t]*[:-]?[ \t]*(?:\r?\n[ \t]*)?",
        r"[ \t]*+(?:[:-][ \t]*+)?(?:\r?\n[ \t]*+)?",
    )
    international.RULES[32] = (dawne_intl[32][0], kontakt, *dawne_intl[32][2:])  # type: ignore[misc]
    PATTERNS[:] = [(r[0], adres if r[1] is dawny_adres else r[1], *r[2:]) for r in dawne_pl]  # type: ignore[misc]
    print(
        "po zmianie dwóch wzorców; wyniki bez zmian:", [_wynik(a, t, None) for t in probki] == wzor
    )
    tabela(a)
    international.RULES[:], PATTERNS[:] = dawne_intl, dawne_pl


def kawalek(ner: bool) -> None:
    """Szczyt RSS i czas maskowania 200 KB przy różnym CHUNK_CHARS; każdy w świeżym procesie."""
    del ner
    korpusy()
    kod = """
import sys, time
from polanon import Anonymizer, default_guards
from polanon.guards import ner
ner.CHUNK_CHARS = int(sys.argv[1])
tekst = open('/tmp/korpusy/cv+zalacznik.txt', encoding='utf-8').read()[:int(sys.argv[2])]
a = Anonymizer(default_guards())
a.anonymize_sync('Jan Kowalski z Gdyni.')
start = time.perf_counter()
r = a.anonymize_sync(tekst)
t = time.perf_counter() - start
rss = next(w for w in open('/proc/self/status') if w.startswith('VmHWM')).split()[1]
skrot = f'{hash(r.anonymized) & 0xFFFF:04x}'
print(f'{t:.2f} s, RSS szczyt {int(rss) // 1024} MB, zakresów {len(r.spans)}, skrót {skrot}')
"""
    for chunk, znaki in (
        (100_000, 1_000),
        (100_000, 100_000),
        (100_000, 200_000),
        (25_000, 200_000),
        (10_000, 200_000),
    ):
        wynik = subprocess.check_output(  # noqa: S603
            [sys.executable, "-c", kod, str(chunk), str(znaki)], text=True,
            env={**os.environ, "PYTHONHASHSEED": "0"},
        )  # fmt: skip
        print(f"tekst {znaki}, CHUNK_CHARS {chunk}: {wynik.strip()}", flush=True)


def reszta(ner: bool) -> None:
    """Droga powrotna, sweep, ustępy do indeksu i koszt filtra ML na krótkim tekście."""
    a = anonimizator(ner)
    los = random.Random(8)  # noqa: S311
    tekst = korpusy()["cv+zalacznik"]
    r = a.anonymize_sync(tekst)

    def mierz(opis: str, co: Callable[[], Any]) -> None:
        start = time.perf_counter()
        co()
        print(f"{opis}: {(time.perf_counter() - start) * 1000:.1f} ms", flush=True)

    mierz("restore 200 KB", lambda: a.restore(r.anonymized, r.mapping))
    strumien = a.stream_restorer(r.mapping)
    kawalki = [r.anonymized[i : i + 4] for i in range(0, len(r.anonymized), 4)]
    mierz(
        f"strumień w {len(kawalki)} kawałkach po 4 znaki",
        lambda: [strumien.feed(k) for k in kawalki],
    )
    odpowiedz = korpusy()["email"]
    for liczba in (0, 400, 1600):
        znane = {f"<OSOBA_{i}>": o for i, o in enumerate(losowe_osoby(liczba, los), 1)}
        a.sweep(odpowiedz, znane)
        mierz(f"sweep 5 KB, {liczba} osób", lambda z=znane: a.sweep(odpowiedz, z))  # type: ignore[misc]
    for liczba in (25, 50, 100):
        ustepy = [dokument(1000, los, 2, 6) for _ in range(liczba)]
        _matching.forget()
        mierz(f"mask_chunks, {liczba} ustępów po 1 KB", lambda u=ustepy: a.mask_chunks(u))  # type: ignore[misc]
    if ner:
        krotkie = [f"Pracę odebrał {o}. {los.choice(ZDANIA)}" for o in losowe_osoby(100, los)]
        suma: dict[str, float] = defaultdict(float)
        with nakladki(a, suma):
            for krotki in krotkie:
                a.anonymize_sync(krotki)
        for etap in ("strażnik spacy_ner", "filtr ML (spacy_ner)"):
            print(f"{etap}: {suma[etap] * 10:.2f} ms na krótki tekst (ok. 90 znaków)")


def bramka() -> None:
    """Czy długie dopasowanie zatrzymuje całą pętlę bramki: przerwa w zadaniu budzonym co 5 ms."""
    import asyncio

    import httpx
    from bramka_audytu import bramka as nowa_bramka
    from bramka_audytu import czat, klient

    def dostawca(_zapytanie: httpx.Request) -> httpx.Response:
        tresc = {"role": "assistant", "content": "ok"}
        return httpx.Response(200, json={"choices": [{"index": 0, "message": tresc}]})

    async def proba(tekst: str) -> tuple[float, float, int]:
        przerwy = [0.0]

        async def zegar() -> None:
            ostatni = time.perf_counter()
            while True:
                await asyncio.sleep(0.005)
                teraz = time.perf_counter()
                przerwy.append(teraz - ostatni)
                ostatni = teraz

        zadanie = asyncio.create_task(zegar())
        await asyncio.sleep(0.02)  # zegar musi już chodzić, zanim wątek zajmie GIL
        async with klient(nowa_bramka(dostawca)) as k:
            start = time.perf_counter()
            odpowiedz = await k.post("/v1/chat/completions", json=czat(tekst))
            razem = time.perf_counter() - start
            await asyncio.sleep(0.05)  # niech zegar zdąży zapisać ostatnią przerwę
        zadanie.cancel()
        return razem, max(przerwy), odpowiedz.status_code

    for opis, tekst in (
        ("zwykły tekst 50 KB", korpusy()["umowa"]),
        ("Contact + 4 KB spacji", "Contact" + " " * 4000),
        *(
            (f"gps(geograficzn1 x {n}, {16 * n} znaków", "gps(geograficzn1" * n)
            for n in (18, 20, 22)
        ),
    ):
        razem, przerwa, kod = asyncio.run(proba(tekst))
        print(
            f"{opis}: {razem:.2f} s, najdłuższy postój pętli {przerwa:.2f} s, HTTP {kod}",
            flush=True,
        )


def importy() -> None:
    """Czas i pamięć świeżego procesu: goły Python, rdzeń, spaCy, strażnik z wczytanym modelem."""
    # Nie getrusage: jego szczyt dziedziczy proces potomny po rodzicu.
    pomiar_rss = (
        "print(next(w for w in open('/proc/self/status') if w.startswith('VmHWM')).split()[1])"
    )
    srodowisko = {k: w for k, w in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
    srodowisko["PYTHONPYCACHEPREFIX"] = "/tmp/pyc-wydajnosc"  # noqa: S108
    lekkie = "import polanon as p; a = p.Anonymizer(p.default_guards(with_ner=False)); "
    ciezkie = "import polanon as p; a = p.Anonymizer(p.default_guards()); "
    for opis, kod in (
        ("goły Python", "pass"),
        ("import polanon", "import polanon"),
        ("rdzeń + pierwszy tekst", lekkie + "a.anonymize_sync('Jan Kowalski')"),
        ("import polanon.guards.ner", "import polanon.guards.ner"),
        ("import spacy", "import spacy"),
        ("default_guards() bez tekstu", ciezkie),
        ("default_guards() + pierwszy tekst", ciezkie + "a.anonymize_sync('Jan Kowalski')"),
    ):
        czasy, rss = [], 0.0
        for proba in range(6):
            start = time.perf_counter()
            wynik = subprocess.run(  # noqa: S603
                [sys.executable, "-c", f"{kod}\n{pomiar_rss}"],
                capture_output=True,
                text=True,
                check=True,
                env=srodowisko,
            )
            if proba:  # pierwszy przebieg zapisuje .pyc
                czasy.append(time.perf_counter() - start)
            rss = int(wynik.stdout.split()[-1]) / 1024
        print(f"{opis}: {statistics.median(czasy) * 1000:.0f} ms, RSS {rss:.0f} MB", flush=True)
    kod = "import sys; p = set(sys.modules); import polanon; print(*sorted({m.split('.')[0] for m in set(sys.modules) - p}))"  # noqa: E501
    print("moduły spoza startu:", subprocess.check_output([sys.executable, "-c", kod], text=True))  # noqa: S603


def main() -> None:
    """Uruchom wybraną część."""
    parser = argparse.ArgumentParser(description="Pomiary audytu R09: wydajność i zasoby.")
    czesci: dict[str, Callable[..., None]] = {
        "pomiar": pomiar, "pamiec": pamiec, "etapy": etapy, "profil": profil, "skala": skala,
        "rozmowa": rozmowa, "ciagi": ciagi, "reguly": reguly, "prototypy": prototypy,
        "etykiety": etykiety, "kawalek": kawalek, "reszta": reszta,
    }  # fmt: skip
    parser.add_argument("czesc", choices=["korpusy", *czesci, "wzorce", "bramka", "import"])
    parser.add_argument("--ner", action="store_true", help="także model spaCy")
    parser.add_argument(
        "--korpus", action="append", help="tylko ten korpus (pomiar, pamiec, etapy)"
    )
    args = parser.parse_args()
    WYBRANE.update(args.korpus or ())
    if args.czesc == "korpusy":
        for nazwa, tekst in korpusy().items():
            print(f"{nazwa}: {len(tekst)} znaków, {len(tekst.encode())} bajtów")
    elif args.czesc == "wzorce":
        wzorce()
    elif args.czesc == "bramka":
        bramka()
    elif args.czesc == "import":
        importy()
    else:
        czesci[args.czesc](args.ner)


if __name__ == "__main__":
    main()
