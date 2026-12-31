"""Pomiary rundy R29: tabele, słownik spaCy, wątki, ustępy nie po kolei, długie dokumenty.

Dane są zmyślone i powstają ze stałego ziarna. Bez sieci. Ten sam skrypt mierzy też inny stan kodu:

    python benchmarks/ulepszenia_audytu.py CZĘŚĆ [--kod KATALOG]

    tabele    czas samych strażników regułowych na tabelach i prozie, ze skrótem wyniku
    slownik   słowa tekstów w słowniku spaCy i RSS po 1500 tekstach
    watki     60 tekstów po 3 KB w 1 i 4 wątkach
    ustepy    kawałki PESEL-i i nadmiarowe maski, gdy ustępy przychodzą nie po kolei
    dlugie    wykrywanie w dokumentach 110 KB zależnie od CHUNK_CHARS

Stan sprzed zmian: `git archive e4f334f | tar x -C KATALOG`, potem `--kod KATALOG`.
"""

from __future__ import annotations

import argparse
import hashlib
import random
import re
import statistics
import sys
import time
import warnings
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

PARSER = argparse.ArgumentParser(description="Pomiary rundy R29.")
PARSER.add_argument("czesc", choices=["tabele", "slownik", "watki", "ustepy", "dlugie"])
PARSER.add_argument("--kod", default=str(Path(__file__).resolve().parent.parent))
ARGS = PARSER.parse_args()
sys.path[:0] = [ARGS.kod, f"{ARGS.kod}/benchmarks"]

import run  # noqa: E402
from niezmienniki_audytu import losowe_osoby  # noqa: E402
from weryfikacja2_audytu import NOTKA  # noqa: E402
from wydajnosc_audytu import MIASTA, dokument, korpusy, pesel  # noqa: E402

from polanon import (  # noqa: E402
    Anonymizer,
    InMemoryMappingStore,
    Pseudonyms,
    default_guards,
)
from polanon._matching import forget  # noqa: E402
from polanon.guards import ner  # noqa: E402
from polanon.guards._first_look import shared_reading  # noqa: E402
from polanon.policy import ENTITY_TYPES  # noqa: E402


def skrot(wynik: Any) -> str:
    """Skrót wyniku: ten sam przed zmianą i po niej znaczy to samo maskowanie."""
    return hashlib.sha256(repr(wynik).encode()).hexdigest()[:10]


def ze_spacy() -> Anonymizer:
    """Domyślne strażniki bez pamięci wyników modelu."""
    a = Anonymizer(default_guards())
    a.guards[-1].cache_texts = 0  # type: ignore[attr-defined]
    return a


def tabele() -> None:
    """Mediana z 7 przebiegów strażników regułowych."""
    los = random.Random(159)  # noqa: S311
    osoby = [o.split(" ", 1) for o in losowe_osoby(3000, los)]

    def wiersze(poczatek: str, znak: str, komorki: Iterable[list[str]]) -> str:
        return "\n".join([poczatek, *(znak.join(k) for k in komorki)])

    liczby = [[str(i), los.choice(MIASTA), str(los.randint(10, 9999))] for i in range(3000)]
    pelne = [[*o, pesel(los), los.choice(MIASTA)] for o in osoby]
    z_miastem = [[*o, los.choice(MIASTA)] for o in osoby]
    teksty = {
        "CSV ze średnikiem": wiersze("lp;miasto;kwota", ";", liczby),
        "CSV z przecinkiem": wiersze("lp,miasto,kwota", ",", liczby),
        "CSV z osobami": wiersze("imie;nazwisko;pesel;miasto", ";", pelne),
        "Markdown": wiersze("imie | nazwisko | miasto\n---|---|---", " | ", z_miastem),
        "tabulatory bez nagłówka": wiersze("", "\t", z_miastem),
        "umowa": korpusy()["umowa"],
        "proza bez danych": korpusy()["proza bez danych"],
    }
    straznicy = default_guards(with_ner=False)
    for nazwa, tekst in teksty.items():
        razy = []
        for _ in range(7):
            start = time.perf_counter()
            with shared_reading(tekst):  # jak w maskowaniu: tabele czytane raz dla wszystkich
                zakresy = [s for g in straznicy for s in g.detect(tekst, set(ENTITY_TYPES))]
            razy.append(time.perf_counter() - start)
        wynik = sorted((s.start, s.end, s.entity_type, s.source) for s in zakresy)
        print(
            f"{nazwa}, {len(tekst)} zn.: {statistics.median(razy) * 1000:.0f} ms, "
            f"zakresów {len(zakresy)}, skrót {skrot(wynik)}",
            flush=True,
        )


def slownik() -> None:
    """Co zostaje w słowniku spaCy i w RSS po tekstach pełnych nowych słów."""
    los = random.Random(3)  # noqa: S311
    sylaby = "ba bo da do ga go ka ko ku la lo lu ma mi mo na no pa po ra ro ru sa so ta wa za zo"

    def slowo() -> str:
        return "".join(los.choice(sylaby.split()) for _ in range(5)).capitalize()

    def rss() -> float:
        wiersze = Path("/proc/self/status").read_text().splitlines()
        return int(next(w for w in wiersze if w.startswith("VmRSS")).split()[1]) / 1024

    a = ze_spacy()
    for _ in range(300):
        a.anonymize_sync(f"Jan {slowo()} z Gdyni pisze o {slowo()}.")
    slowa = a.guards[-1]._nlp.vocab.strings  # type: ignore[attr-defined]
    ile, pamiec, widziane, wyniki = len(slowa), rss(), [], []
    start = time.perf_counter()
    for _ in range(1500):
        nowe = [slowo() for _ in range(40)]
        widziane += nowe
        tekst = f"Umowę podpisała Anna {nowe[0]} z miasta {nowe[1]}. {' '.join(nowe[2:])}."
        wyniki.append(a.anonymize_sync(tekst).anonymized)
    trwalo = time.perf_counter() - start
    forget()
    print(
        f"słownik {ile} -> {len(slowa)}; słów tekstów w słowniku "
        f"{sum(s in slowa for s in set(widziane))} z {len(set(widziane))}; "
        f"RSS {pamiec:.0f} -> {rss():.0f} MB; {trwalo / 1.5:.1f} ms na tekst; skrót {skrot(wyniki)}"
    )


def watki() -> None:
    """Czy pamięć spaCy dzielona przez wątki nie każe im na siebie czekać."""
    a = ze_spacy()
    teksty = [dokument(3000, random.Random(i), 4, 6) for i in range(60)]  # noqa: S311
    a.anonymize_sync(teksty[0])
    for ile in (1, 4, 1, 4):
        start = time.perf_counter()
        with ThreadPoolExecutor(ile) as pula:
            wynik = [r.anonymized for r in pula.map(a.anonymize_sync, teksty)]
        print(f"wątków {ile}: {time.perf_counter() - start:.2f} s, skrót {skrot(wynik)}")


def _liczby(slow: int, los: random.Random) -> str:
    """Tekst z samych kwot, dat i indeksów: żaden numer nie jest niczyim numerem."""
    return " ".join(
        los.choice(
            [
                f"kwota {los.randint(10, 10 ** los.randint(2, 9))} zł",
                f"indeks {los.randint(10**5, 10**8)}",
                f"{los.randint(1, 28)}.0{los.randint(1, 9)}.2024",
                f"sztuk {los.randint(1, 5000)}",
                "dostawa",
            ]
        )
        for _ in range(slow)
    )


def ustepy() -> None:
    """Kawałki PESEL-i w ustępach nie po kolei, nadmiarowe maski po kolei i czas."""
    warnings.simplefilter("ignore")  # klucz testowy celowo nie jest losowy
    a = Anonymizer(default_guards(with_ner=False), pseudonyms=Pseudonyms(bytes(range(32))))
    los = random.Random(4)  # noqa: S311

    def tnij(tekst: str, co: int) -> list[str]:
        return [tekst[i : i + co] for i in range(0, len(tekst), co)]

    def zamaskuj(czesci: list[str]) -> list[str]:
        return a.index_chunks(czesci, InMemoryMappingStore()).texts

    def zostaje(czesci: list[str]) -> int:
        bez_tokenow = re.sub(r"<[^>]*>", " ", " ".join(zamaskuj(czesci)))
        return len(re.findall(r"\d{4,}", bez_tokenow))

    zdanie = "Klient {} podał numer PESEL {} i prosi o kontakt w sprawie faktury jeszcze dziś."
    dokumenty = [" ".join(zdanie.format(i, pesel(los)) for i in range(12)) for _ in range(12)]
    podzialy = [tnij(NOTKA, co) for co in range(45, 75)]
    podzialy += [tnij(d, co) for d in dokumenty for co in (97, 150, 211)]
    kolejnosci: dict[str, Callable[[list[str]], list[str]]] = {
        "po kolei": list,
        "odwrotnie": lambda c: c[::-1],
        "potasowane": lambda c: los.sample(c, len(c)),
    }
    for nazwa, uloz in kolejnosci.items():
        ile = sum(zostaje(uloz(p)) for p in podzialy)
        print(f"ustępy {nazwa}: {ile} kawałków w {len(podzialy)} podziałach", flush=True)
    masek = razem = 0
    for slow, ile in ((12, 150), (40, 60), (300, 12)):
        for _ in range(ile):
            tekst = _liczby(slow, los)
            for co in (40, 120, 333):
                czesci = tnij(tekst, co)
                razem += len(czesci)
                masek += sum(t.count("<") for t in zamaskuj(czesci))
    print(f"same liczby, po kolei: {masek} masek na {razem} ustępów", flush=True)
    tekst = dokument(100_000, random.Random(8), 6, 6)  # noqa: S311
    for nazwa, czesci in (
        ("cięte co 1000 znaków", tnij(tekst, 1000)),
        ("to samo potasowane", los.sample(tnij(tekst, 1000), 100)),
        ("akapity różnej długości", tekst.split("\n\n")),
    ):
        razy = []
        for _ in range(3):
            forget()
            start = time.perf_counter()
            zamaskuj(czesci)
            razy.append(time.perf_counter() - start)
        print(f"100 KB, {nazwa}: {statistics.median(razy) * 1000:.0f} ms", flush=True)


def dlugie() -> None:
    """Próbki benchmarku sklejone w 110 KB: zakresy i wartości wzorca przy różnym CHUNK_CHARS."""
    a = ze_spacy()
    nazwy = sorted(p.name for p in run.SAMPLES.glob("*.txt"))
    for ziarno in range(1, 9):
        los = random.Random(ziarno)  # noqa: S311
        czesci: list[str] = []
        wzorzec: list[tuple[int, int]] = []
        dlugosc = 0
        while dlugosc < 110_000:
            if los.random() < 0.75:
                tekst, wartosci = run.load_gold(los.choice(nazwy))
                wzorzec += [(dlugosc + w.start, dlugosc + w.end) for w in wartosci]
            else:
                tekst = dokument(1500, los, 3, 6)
            czesci.append(tekst.replace("\n", " ") if ziarno % 2 else tekst)
            dlugosc += len(tekst) + 2
        calosc = (" ." if ziarno % 2 else "\n\n").join(czesci)
        opis = []
        dawne: set[tuple[int, int, str]] = set()
        for kawalek in (100_000, 25_000):
            ner.CHUNK_CHARS = kawalek
            forget()
            zakresy = {(s.start, s.end, s.entity_type) for s in a.anonymize_sync(calosc).spans}
            dawne = dawne or zakresy
            ukryte = bytearray(len(calosc))
            for poczatek, koniec, _ in zakresy:
                ukryte[poczatek:koniec] = b"\1" * (koniec - poczatek)
            jawne = sum(not all(ukryte[p:k]) for p, k in wzorzec)
            opis.append(f"{kawalek}: zakresów {len(zakresy)}, jawnych {jawne}")
        rozne = len(dawne ^ zakresy)
        print(f"{len(wzorzec)} wartości; {'; '.join(opis)}; różnych {rozne}", flush=True)


if __name__ == "__main__":
    globals()[ARGS.czesc]()
