"""Progi czasu i pamięci (A125): kod 1, gdy maskowanie zwolniło albo urosło wobec wzorca.

    python benchmarks/progi_wydajnosci.py [--ner]

Czas każdego korpusu z `wydajnosc_audytu.py` jest dzielony przez czas stałej pracy wzorcowej
(wyrażenia regularne i pętla Pythona), mierzonej tuż przed nim i po nim, więc próg mało zależy od
szybkości maszyny. Nic innego nie powinno wtedy liczyć. Pamięć to szczyt `tracemalloc`, prawie stały
między przebiegami.
Dwie pozycje bez spaCy pilnują A159: „tabela CSV” to maskowanie 3000 wierszy, a „czytanie tabel”
samo szukanie nazw kolumn, bo jego podwojenie ginęłoby w zapasie całego maskowania.
Dwie kolejne pilnują A364: „krótkie teksty” to 100 zdań bez danych przy mapowaniu z 400 osób, a
„rozmowa” to 100 wiadomości, z których każda dodaje osobę.
Ostatnie dwie pilnują A430: „1600 osób” to te same 100 zdań przy mapowaniu z 1600 osób, a „kontrola
wysyłki” to `leaked_tokens` na nich. Płacą za tekst, a nie za każdą osobę mapowania.
Trzy dalsze są z R74: „historia czatu” to drugie maskowanie 60 wiadomości, które reguły już czytały
(A469), „umowa, twarde spacje” pilnuje pamięci pozycji w tekście czytanym inaczej, niż go zapisano
(A470), a „tokeny rozmowy” to 100 krótkich zdań z osobą przy 1600 osobach (A471).
Próg to wynik z R64 albo R74 z zapasem: 20% dla czasu, 15% dla pamięci.
Bez sieci, dane zmyślone.
"""

from __future__ import annotations

import argparse
import random
import re
import sys
import time
import tracemalloc
from collections.abc import Callable

from niezmienniki_audytu import losowe_osoby
from wydajnosc_audytu import ZDANIA, anonimizator, dokument, korpusy

from polanon import Anonymizer, _matching, _remember_rules, default_guards, leaked_tokens
from polanon._remembered import TextsKept
from polanon.guards._fields import fields

#: Zmierzony wynik: czas w krotnościach pracy wzorcowej i szczyt pamięci w MB.
WZORZEC: dict[bool, dict[str, tuple[float, float]]] = {
    False: {
        "czat": (0.33, 0.1),
        "email": (1.11, 0.1),
        "umowa": (10.6, 1.1),
        "500 PESEL": (2.98, 1.3),
        "500 nazwisk": (6.90, 2.9),
        "2000 nazwisk": (28.8, 11.1),
        "proza bez danych": (5.34, 0.8),
        "tabela CSV": (19.1, 3.6),
        "czytanie tabel": (1.08, 2.8),
        "historia czatu": (7.20, 1.9),
        "umowa, twarde spacje": (10.6, 1.6),
        "tokeny rozmowy": (20.7, 12.5),
        "krótkie teksty": (5.90, 2.6),
        "rozmowa": (9.40, 0.7),
        "1600 osób": (14.8, 10.3),
        "kontrola wysyłki": (12.9, 4.9),
    },
    True: {
        "czat": (1.36, 3.3),
        "email": (4.57, 13.8),
        "umowa": (44.0, 68.6),
        "500 PESEL": (14.1, 42.9),
        "500 nazwisk": (21.3, 26.1),
        "2000 nazwisk": (94.5, 78.3),
        "proza bez danych": (36.7, 65.5),
    },
}
ZAPAS_CZASU, ZAPAS_PAMIECI = 1.20, 1.15
_PRACA = re.compile(r"(?<![\w.])(?i:adres|umow[ay])[ \t]+(?P<value>[A-Z]\w+)|\d{3}[- ]?\d{3}(?!\d)")


def praca(tekst: str) -> float:
    """Czas stałej pracy: tyle wzorców i pętli, co w maskowaniu, ale bez kodu biblioteki."""
    start = time.perf_counter()
    for _ in range(4):
        slownik: dict[str, int] = {}
        for slowo in re.findall(r"\w+", tekst):
            slownik[slowo.lower()] = slownik.get(slowo.lower(), 0) + 1
        for _ in _PRACA.finditer(tekst):
            pass
    return time.perf_counter() - start


def tabela() -> str:
    """CSV z 3000 wierszy, 65 KB, z kolumną miast."""
    los = random.Random(159)  # noqa: S311
    miasta = ("Radom", "Gdynia", "Zamość", "Kielce", "Opole", "Łomża", "Przemyśl")
    dzialy = ("Sprzedaż", "Zakupy", "Księgowość", "Magazyn")
    wiersze = (
        f"{i};{los.choice(miasta)};{los.choice(dzialy)};{los.randint(10, 9999)}"
        for i in range(3000)
    )
    return "\n".join(["lp;miasto;dzial;kwota", *wiersze])


def rozmowy(a: Anonymizer) -> dict[str, Callable[[str], object]]:
    """Zadania, w których można zapłacić za mapowanie, a nie za tekst."""
    los = random.Random(364)  # noqa: S311
    znane = {f"<OSOBA_{i}>": o for i, o in enumerate(losowe_osoby(400, los), 1)}
    zdania = [f"{los.choice(ZDANIA)} ({i})" for i in range(100)]
    wiadomosci = [
        {"role": "user", "content": f"{los.choice(ZDANIA)} Dzwonił {osoba}."}
        for osoba in losowe_osoby(100, los)
    ]
    twarde = korpusy()["umowa"].replace("tel. ", "tel.\u00a0")
    wielu = {f"<OSOBA_{i}>": o for i, o in enumerate(losowe_osoby(1600, los), 1)}
    pamietliwy = Anonymizer(default_guards(with_ner=False))
    _remember_rules(pamietliwy.guards, TextsKept(20_000))  # jak w bramce z --rules-only
    historia = [dokument(1_500, los, 2, 8) for _ in range(60)]
    for tekst in historia:
        pamietliwy.anonymize_sync(tekst)
    ostatni = list(wielu.items())[-1][1]
    o_osobie = [f"{los.choice(ZDANIA)} Dzwonił {ostatni} ({i})." for i in range(100)]
    return {
        "historia czatu": lambda _: [pamietliwy.anonymize_sync(tekst) for tekst in historia],
        "umowa, twarde spacje": lambda _: a.anonymize_sync(twarde),
        "tokeny rozmowy": lambda _: [a.anonymize_sync(zdanie, wielu) for zdanie in o_osobie],
        "krótkie teksty": lambda _: [a.anonymize_sync(zdanie, znane) for zdanie in zdania],
        "rozmowa": lambda _: a.turn().mask_messages(wiadomosci),
        "1600 osób": lambda _: [a.anonymize_sync(zdanie, wielu) for zdanie in zdania],
        "kontrola wysyłki": lambda _: leaked_tokens(zdania, wielu),
    }


def main() -> int:
    """Zmierz każdy korpus i zwróć 1, gdy któryś przekracza próg."""
    parser = argparse.ArgumentParser(description="Progi czasu i pamięci.")
    parser.add_argument("--ner", action="store_true", help="ze strażnikiem spaCy")
    ner = parser.parse_args().ner
    a = anonimizator(ner)
    teksty = korpusy()
    wzorcowy = teksty["umowa"]
    a.anonymize_sync(teksty["czat"])
    zle = 0
    zadania: dict[str, Callable[[str], object]] = {}
    if not ner:
        teksty["tabela CSV"] = teksty["czytanie tabel"] = tabela()
        zadania |= {"czytanie tabel": fields, **rozmowy(a)}
        teksty |= {nazwa: "" for nazwa in zadania if nazwa not in teksty}
    for nazwa, tekst in teksty.items():
        if nazwa == "cv+zalacznik":  # umowa cztery razy; nic nowego nie mówi
            continue
        krotnosci = []
        zadanie = zadania.get(nazwa, a.anonymize_sync)
        # Czytanie tabel trwa ok. 22 ms, więc prób jest więcej (A363).
        razy = 3 if ner else 25 if nazwa == "czytanie tabel" else 9 if len(tekst) < 20_000 else 5
        for _ in range(razy):
            przed = praca(wzorcowy)
            _matching.forget()
            start = time.perf_counter()
            zadanie(tekst)
            trwalo = time.perf_counter() - start
            krotnosci.append(trwalo / min(przed, praca(wzorcowy)))
        czas = min(krotnosci)
        _matching.forget()
        tracemalloc.start()
        zadanie(tekst)
        pamiec = tracemalloc.get_traced_memory()[1] / 2**20
        tracemalloc.stop()
        progi = WZORZEC[ner].get(nazwa)
        ok = progi is None or (
            czas <= progi[0] * ZAPAS_CZASU and pamiec <= progi[1] * ZAPAS_PAMIECI + 0.1
        )
        zle += not ok
        opis = "brak wzorca" if progi is None else f"wzorzec {progi[0]:.2f} i {progi[1]:.1f} MB"
        print(f"{'ok ' if ok else 'ZLE'} {nazwa}: {czas:.2f} x praca, {pamiec:.1f} MB ({opis})")
    return 1 if zle else 0


if __name__ == "__main__":
    sys.exit(main())
