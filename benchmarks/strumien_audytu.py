r"""Próby audytu R05: strumień, odtwarzanie, kontrola odpowiedzi i tura z narzędziami.

To pomiar, nie test: skrypt niczego nie wymusza i kończy się kodem 0 także wtedy, gdy zachowanie
jest złe. Numer znaleziska odsyła do ``docs/audyt/05-strumien.md``. Wszystkie dane są zmyślone,
skrypt nie używa sieci ani modeli językowych (spaCy tylko z ``--ner``).

Użycie:
    python benchmarks/strumien_audytu.py podzialy          # każdy podział wobec odtworzenia całości
    python benchmarks/strumien_audytu.py tokeny            # tokeny przekręcone przez model
    python benchmarks/strumien_audytu.py kontrola [--ner]  # sweep: wykrycia i fałszywe alarmy
    python benchmarks/strumien_audytu.py przecieki         # czego nie widzi leaked_tokens
    python benchmarks/strumien_audytu.py tura              # narzędzia, wznowienie, obce tokeny
    python benchmarks/strumien_audytu.py pamiec            # 0,5 i 2 MB, tracemalloc, czas
"""

from __future__ import annotations

import argparse
import codecs
import datetime
import json
import random
import sys
import time
import tracemalloc
from collections.abc import Callable, Iterable, Iterator
from itertools import combinations, pairwise
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "benchmarks")]

from run import SAMPLES  # noqa: E402

from polanon import (  # noqa: E402
    WELL_KNOWN_NAMES,
    Allowlist,
    Anonymizer,
    MaskingUnavailableError,
    StreamRestorer,
    default_guards,
    leaked_tokens,
    mask_known_values,
)

PESEL = "44051401359"
INNY_PESEL = "02070803628"
MAPOWANIE = {
    "<OSOBA_1>": "Jan Kowalski",
    "<OSOBA_1:nazwisko:celownik>": "Kowalskiemu",
    "<OSOBA_2>": "Anna Nowak",
    "<PESEL_1>": PESEL,
    "<FIRMA_1>": 'Zakład "Wichura" Sp. z o.o.',
    "<TELEFON_1>": "+48 601 234 567",
    "<IBAN_1>": "PL61109010140000071219812874",
    "<DATA_URODZENIA_1>": "12.03.1985",
    "<SEKRET_1>": "a<OSOBA_2>b<",  # wartość, która sama wygląda jak token i kończy się na "<"
}

ODPOWIEDZI = {
    "zwykły": "Pan <OSOBA_1>, PESEL <PESEL_1>.",
    "z przypadkiem": "Panie <OSOBA_1:wołacz>, o <OSOBA_1:miejscownik>.",
    "nazwisko": "Daj <OSOBA_1:nazwisko:celownik> i <OSOBA_1:nazwisko>",
    "sklejone": "<OSOBA_1><PESEL_1><OSOBA_1>",
    "nieznany": "a <OSOBA_99> b <OSOBA_>",
    "podwójny nawias": "<<OSOBA_1>> <<<PESEL_1>",
    "znacznik HTML": "<b><OSOBA_1></b></OSOBA_1>",
    "emoji i ł": "\U0001f600<OSOBA_1>ł\U0001f469\u200d\U0001f4bb<PESEL_1>",
    "znaki złożone": "e\u0301<OSOBA_1>a\u0328 <OSOBA_1:narze\u0328dnik>",
    "kod blokowy": "```\nx = '<OSOBA_1>'\n```",
    "JSON": '{"kto": "<OSOBA_1>", "nr": "<PESEL_1>"}',
    "nierówności": "a < b <= c <OSOBA_1 <PESEL_1>",
    "wiersz w tokenie": "<OSOBA_1\n> <OSOBA_1>\n<\n",
    "wartość jak token": "<SEKRET_1>OSOBA_1> <OSOBA_1>",
    "ucięty": "Pan <OSOBA_1:cel",
    "długi przypadek": "x <OSOBA_1:dopełniaczliczbypojedynczej> y",
    "nazwisko i długie słowo": "x <OSOBA_1:nazwisko:genitivusdługi> y",
}


def anonimizator(ner: bool = False) -> Anonymizer:
    """Anonimizator jak w README: dozwolone nazwy znane, bez spaCy, chyba że `ner`."""
    return Anonymizer(default_guards(with_ner=ner), allowlist=Allowlist(WELL_KNOWN_NAMES))


def odtworz(kawalki: Iterable[str], escape: Callable[[str], str] | None = None) -> str:
    """Odtworzenie strumieniem, z opróżnieniem bufora na końcu."""
    strumien = StreamRestorer(MAPOWANIE, escape=escape)
    return "".join([strumien.feed(kawalek) for kawalek in kawalki]) + strumien.flush()


def pociety(tekst: str, miejsca: Iterable[int]) -> list[str]:
    """Tekst pocięty w podanych miejscach."""
    granice = [0, *miejsca, len(tekst)]
    return [tekst[a:b] for a, b in pairwise(granice)]


def podzialy_tekstu(tekst: str) -> Iterator[tuple[str, list[str]]]:
    """Podziały: stałe, wszystkie na 2 i 3 części, na granicach znaków, losowe, bajtowe."""
    n = len(tekst)
    for krok in (1, 2, 3, 5, 7):
        yield f"co {krok}", pociety(tekst, range(krok, n, krok))
    for miejsce in range(n + 1):
        yield "na 2 części", pociety(tekst, [miejsce])
    for para in combinations(range(1, n), 2):
        yield "na 3 części", pociety(tekst, para)
    wazne = [i + d for i, znak in enumerate(tekst) if znak in "<>/_:" for d in (0, 1)]
    yield "wokół < > / _ :", pociety(tekst, sorted(set(wazne)))
    los = random.Random(5)  # noqa: S311 - powtarzalny pomiar, nie kryptografia
    for _ in range(300):
        ile = los.randint(0, n - 1)
        yield "losowe", pociety(tekst, sorted(los.sample(range(1, n), ile)))
    bajty = tekst.encode()
    for krok in (1, 2, 3):
        dekoder = codecs.getincrementaldecoder("utf-8")()
        kawalki = [dekoder.decode(bajty[i : i + krok]) for i in range(0, len(bajty), krok)]
        yield "bajty, dekoder przyrostowy", kawalki


def podzialy() -> None:
    """A69: każda odpowiedź przy każdym podziale wobec odtworzenia całości, bajt w bajt."""

    def jako_json(wartosc: str) -> str:
        return json.dumps(wartosc, ensure_ascii=False)[1:-1]

    wynik: dict[str, list[int]] = {}
    for nazwa, tekst in ODPOWIEDZI.items():
        calosc = Anonymizer.restore(tekst, MAPOWANIE).encode()
        zle, razem, przyklad = 0, 0, ""
        for rodzaj, kawalki in podzialy_tekstu(tekst):
            dobrze = odtworz(kawalki).encode() == calosc
            licznik = wynik.setdefault(rodzaj, [0, 0])
            licznik[0] += 1
            licznik[1] += not dobrze
            razem += 1
            if not dobrze:
                zle += 1
                przyklad = przyklad or f"  np. {kawalki} -> {odtworz(kawalki)!r}"
        print(f"{nazwa:24} podziałów {razem:5}, różnych od całości {zle:5}{przyklad[:170]}")
    print("\nWedług rodzaju podziału (razem / różne):")
    for rodzaj, (razem, zle) in wynik.items():
        print(f"  {rodzaj:28} {razem:6} / {zle}")
    razem = zle = 0
    for tekst in ("a<OSOBA_1>b", "<OSOBA_1><NIP_", "<<PESEL_1></"):
        calosc = Anonymizer.restore(tekst, MAPOWANIE)
        for maska in range(2 ** (len(tekst) - 1)):
            miejsca = [i + 1 for i in range(len(tekst) - 1) if maska >> i & 1]
            razem += 1
            zle += odtworz(pociety(tekst, miejsca)) != calosc
    print(f"  {'wszystkie 2^(n-1) podziały':28} {razem:6} / {zle}")
    argumenty = '{"f": "<FIRMA_1>", "o": "<OSOBA_1:celownik>"}'
    razem = zle = 0
    for _, kawalki in podzialy_tekstu(argumenty):
        razem += 1
        zle += json.loads(odtworz(kawalki, jako_json))["f"] != MAPOWANIE["<FIRMA_1>"]
    print(f"  {'argumenty JSON, escape=':28} {razem:6} / {zle}")
    bajty = ODPOWIEDZI["emoji i ł"].encode()
    psute = "".join(bajty[i : i + 1].decode(errors="replace") for i in range(len(bajty)))
    print("  dekodowanie bajtów osobno, bez dekodera przyrostowego:", repr(odtworz([psute])))


def tokeny() -> None:
    """A60: tokeny przekręcone; czy wracają i czy ktoś o nich mówi."""
    silnik = anonimizator()
    tura = silnik.turn(mapping=MAPOWANIE)
    print(f"{'napisane przez model':44} {'odtworzone':12} zgłoszone")
    for tekst in (
        "<OSOBA_1>", "```\n<OSOBA_1>\n```", "<OSOBA_1><PESEL_1>", "<OSOBA_1:Celownik>",
        "<OSOBA_1:Wichrowski>", "<OSOBA_99>", "<PERSON_1>", "<OSOBA_01>",
        "<OSOBA_>", "<osoba_1>", "<Osoba_1>", "<OSOBA 1>", "<OSOBA-1>", "<OSOBA_1 >", "< OSOBA_1>",
        "<OSOBA\\_1>", "&lt;OSOBA_1&gt;", "%3COSOBA_1%3E", "\\u003cOSOBA_1\\u003e", "OSOBA_1",
        "[OSOBA_1]", "<OSO\u200bBA_1>", "</OSOBA_1>", "<OSOBA_1/>", "<OSOBA_1: celownik>",
        "<OSOBA_1:dopełniacz lp>", "<OSOBA_1:narze\u0328dnik>", "<OSOBA_1",
    ):  # fmt: skip
        wrocilo = tura.restore(tekst)
        kontrola = tura.sweep(wrocilo)
        glosno = sorted({*tura.unknown_tokens(tekst), *kontrola.unknown_tokens})
        print(f"{tekst!a:44} {'tak' if wrocilo != tekst else 'NIE':12} {glosno or '-'}")


def _nowe(silnik: Anonymizer, tekst: str, mapowanie: dict[str, str]) -> list[str]:
    raport = silnik.sweep(tekst, mapowanie)
    return [f"{s.entity_type}:{tekst[s.start : s.end]}" for s in raport.new_spans]


def kontrola(ner: bool) -> None:
    """A64, A70: co sweep zgłasza, a czego nie."""
    silnik = anonimizator(ner)
    print("Zmyślone przez model (ma być zgłoszone):")
    for tekst in (
        "Zadzwoń pod 512 345 678.", f"PESEL {INNY_PESEL}.", "Pisz na ewa@zmyslone.example",
        "NIP 5260250274", "Rozmawiałem z Ewą Wichrowską.", "IBAN PL27114020040000300201355387",
        f"PESEL{INNY_PESEL}", "data urodzenia: 1.02.1990", "Joanna Nowak",
    ):  # fmt: skip
        print(f"  {tekst:48} {_nowe(silnik, tekst, MAPOWANIE) or 'NIC'}")
    print("Znane wartości zapisane inaczej (alarm jest fałszywy):")
    znane = (
        "Panie Janie,", "Pani Anno,", "Pan Jan prosi", "Szanowny Panie Kowalski", "J. Kowalski",
        "Kowalski Jan", "tel. 601 234 567", "tel. +48601234567", "tel. 601-234-567",
        "tel. 0048 601 234 567", "IBAN PL61 1090 1014 0000 0712 1981 2874",
        "konto 61 1090 1014 0000 0712 1981 2874", "data urodzenia: 12 marca 1985",
        "data urodzenia: 1985-03-12", f"PESEL {PESEL}",
    )  # fmt: skip
    alarmy = 0
    for tekst in znane:
        nowe = _nowe(silnik, tekst, MAPOWANIE)
        alarmy += bool(nowe)
        print(f"  {tekst:48} {nowe or 'cisza'}")
    print(f"  razem alarmów: {alarmy} z {len(znane)}")
    print("Dokument z benchmarks/samples zamaskowany i odtworzony (ma być czysto):")
    for plik in sorted(SAMPLES.glob("*.txt")):
        tekst = plik.read_text(encoding="utf-8")
        wynik = silnik.anonymize_sync(tekst)
        nowe = _nowe(silnik, silnik.restore(wynik.anonymized, wynik.mapping), wynik.mapping)
        print(f"  {plik.name:28} {len(wynik.mapping):3} wartości, alarmów {len(nowe)} {nowe[:3]}")
    print("Zwykły tekst bez danych, puste mapowanie:")
    zwykle = (
        "Zapłać 200 zł do 12 maja 2026 r.", "Umowa nr 12/2024 z dnia 3 marca 2024 r.",
        "Wersja 3.12.4 działa od godziny 14:30.", "Kwota 123 456 789 zł netto.",
        "Oto lista: 1. mąka, 2. cukier, 3. drożdże.", "def main(): return 0",
        "Art. 6 ust. 1 lit. b RODO.", "Dzień dobry, w czym mogę pomóc?",
        "Zamówienie 100200300 wysłano.", "Średnia to 0.123456789.",
    )  # fmt: skip
    alarmy = [(t, n) for t in zwykle if (n := _nowe(silnik, t, {}))]
    print(f"  alarmów: {len(alarmy)} z {len(zwykle)}: {alarmy}")
    print("Czy raport trzyma wartości:")
    print("  ", silnik.sweep(f"Ewa Wichrowska <PESEL_{INNY_PESEL}>", {}))
    print("Model podał prawdziwy PESEL wprost, bez tokenu:")
    print("  sweep:", silnik.sweep(f"PESEL {PESEL}", MAPOWANIE).is_clean, end="; ")
    print("leaked_tokens:", leaked_tokens(f"PESEL {PESEL}", MAPOWANIE))


def przecieki() -> None:
    """A61-A63: znana wartość w treści, której ostatnia kontrola nie zgłasza."""
    for opis, tresc in (
        ("tekst", {"a": PESEL}), ("liczba", {"a": int(PESEL)}),
        ("liczba w tekście JSON", json.dumps({"a": int(PESEL)})),
        ("zdublowany klucz JSON", f'{{"a": "{PESEL}", "a": "x"}}'),
        ("bajty", {"a": PESEL.encode()}), ("zbiór", {"a": {PESEL}}),
        ("klucz bez spacji", {PESEL: 1}), ("pole id", {"id": PESEL}),
        ("pole name, nazwisko", {"name": "Kowalski"}),
        ("pole name, całość", {"name": "Jan Kowalski"}),
        ("tekst JSON w JSON", json.dumps({"a": json.dumps({"b": PESEL})})),
    ):  # fmt: skip
        print(f"  {opis:24} {leaked_tokens(tresc, MAPOWANIE) or 'NIC'}")
    print("Samo nazwisko znanej osoby (A62): maskowanie wobec kontroli")
    silnik = anonimizator()
    for nazwisko in ("Wichrowski", "Kowalski", "Zieliński", "Wróbel"):
        znane = {"<OSOBA_1>": f"Jan {nazwisko}"}
        tekst = f"Dzwonił pan {nazwisko}."
        print(
            f"  {tekst:26} mask: {silnik.turn(mapping=znane).mask(tekst)} | mask_known_values: "
            f"{mask_known_values(tekst, znane)} | leaked_tokens: {leaked_tokens(tekst, znane)}"
        )


def _proba(opis: str, zrob: Callable[[], Any]) -> None:
    try:
        print(f"  {opis}: {zrob()}")
    except Exception as blad:
        print(f"  {opis}: WYJĄTEK {type(blad).__name__}: {str(blad)[:110]}")


def tura() -> None:
    """A59, A61, A65-A68: wyniki narzędzi, kolejność, wznowienie, obce tokeny."""
    silnik = anonimizator()
    print("Data urodzenia z bazy (A59):")
    data = datetime.date(1985, 3, 12)
    for opis, rekord in (
        ("tekst", {"data_urodzenia": "1985-03-12"}), ("date", {"data_urodzenia": data}),
        ("datetime", {"birthday": datetime.datetime(1985, 3, 12)}),
        ("lista", {"birthday": ["1985-03-12"]}),
    ):  # fmt: skip
        _proba(opis, lambda r=rekord: silnik.turn().mask_data(r, default=str))
    _proba(
        "default zwraca słownik z datą",
        lambda: silnik.turn().mask_data(
            {"a": Path("x")}, default=lambda o: {"d": data} if isinstance(o, Path) else str(o)
        ),
    )
    print("Liczby w wyniku narzędzia zapisanym jako JSON (A61):")
    for rola in ("tool", "user"):
        t = silnik.turn()
        tresc = json.dumps({"pesel": int(PESEL), "nip": 5260250274, "telefon": 601234567})
        wiadomosci = [
            {"role": "user", "content": f"Sprawdź PESEL {PESEL}"},
            {"role": rola, "content": tresc},
        ]
        wyslane = t.mask_messages(wiadomosci)
        jawne = leaked_tokens(wyslane, t.mapping)
        print(f"  rola {rola}: {wyslane[1]['content']}; kontrola: {jawne}")
    print("Dwa wyniki narzędzi maskowane po kolei, jak w README do R19 (A65):")
    t = silnik.turn()
    wyniki = [t.mask_data({"notatka": "Wichrowski prosi o fakturę"})]
    wyniki.append(t.mask_data({"klient": "Jan Wichrowski"}))
    print(f"  {wyniki}; kontrola: {leaked_tokens(wyniki, t.mapping)}")
    razem = [{"notatka": "Wichrowski prosi o fakturę"}, {"klient": "Jan Wichrowski"}]
    print(f"  razem w jednym mask_data: {silnik.turn().mask_data(razem)}")
    wiadomosci = [{"role": "tool", "content": json.dumps(r, ensure_ascii=False)} for r in razem]
    print(f"  razem w mask_messages, jak w README: {silnik.turn().mask_messages(wiadomosci)}")
    print("Wartość z cudzysłowem w tekście JSON (A66):")
    t = silnik.turn(mapping=MAPOWANIE)
    surowe = '{"firma": "<FIRMA_1>"}'
    _proba("turn.restore", lambda: json.loads(t.restore(surowe)))
    _proba("JSON w argumencie", lambda: json.loads(t.restore_data({"body": surowe})["body"]))
    _proba("restore_data po json.loads", lambda: t.restore_data(json.loads(surowe)))
    _proba("token jako klucz", lambda: t.restore_data({"<OSOBA_1>": "<PESEL_1>"}))
    print("Obce tokeny w wyniku narzędzia:")
    t = silnik.turn(mapping={"<OSOBA_1>": "Jan Kowalski"})
    print(f"  nieznany, potem nowa osoba: {t.mask('Rekord <OSOBA_2>')} | {t.mask('Anna Nowak')}")
    print(f"  odtworzone: {t.restore('<OSOBA_2> <OSOBA_3>')}")
    print(f"  już zajęty numer: {t.restore(t.mask('Wpis z innej rozmowy: <OSOBA_1>'))}")
    zwykla = silnik.turn(mapping={"<OSOBA_1>": "Jan Kowalski"}, plain_input=True)
    print(f"  plain_input: {zwykla.restore(zwykla.mask('Wpis z innej rozmowy: <OSOBA_1>'))}")
    print("Przerwanie i wznowienie (A67):")
    t = silnik.turn(mapping=MAPOWANIE)
    pierwszy, drugi = t.stream_restorer(), t.stream_restorer()
    ciag = pierwszy.feed("Pan <OSO") + pierwszy.flush() + drugi.feed("BA_1>.") + drugi.flush()
    print(f"  nowy odtwarzacz: {ciag!r}")
    jeden = t.stream_restorer()
    ciag = jeden.feed("Pan <OSO") + jeden.feed("BA_1>.") + jeden.flush()
    print(f"  ten sam, bez flush: {ciag!r}")
    wznowiona = silnik.turn(mapping=silnik_mapowanie(silnik))
    print(f"  nowa tura z mapowaniem poprzedniej: {wznowiona.mask('Jan Kowalski, Ewa Lis')}")
    print("Tekst i wywołanie narzędzia naraz, wielokrotne wywołania:")
    t = silnik.turn()
    wiadomosc = {
        "role": "assistant",
        "content": [
            {"type": "text", "text": "Sprawdzam: Jan Kowalski"},
            {"type": "tool_use", "id": "1", "name": "f", "input": {"q": "Jan Kowalski"}},
            {"type": "tool_use", "id": "2", "name": "f", "input": {"q": "Anna Nowak"}},
        ],
    }
    zamaskowana = t.mask_messages([wiadomosc])
    print(f"  {zamaskowana[0]['content']}")
    print(f"  odtworzone jak oryginał: {t.restore_data(zamaskowana[0]) == wiadomosc}")
    blok = {"role": "assistant", "content": [{"type": "thinking", "thinking": "x"}]}
    bez_blokow = silnik.turn(unknown_blocks="drop").mask_messages([blok])
    print(f"  same bloki pominięte (A68): {bez_blokow}")
    try:
        silnik.turn().mask_messages([blok])
    except MaskingUnavailableError:
        print("  domyślnie: odmowa MaskingUnavailableError")


def silnik_mapowanie(silnik: Anonymizer) -> dict[str, str]:
    """Mapowanie tury, którą przerwano po pierwszej wiadomości."""
    tura_przerwana = silnik.turn()
    tura_przerwana.mask("Pisze Jan Kowalski")
    return tura_przerwana.mapping


def pamiec() -> None:
    """Bufor, pamięć i czas długiego strumienia."""
    wzor = "Pan <OSOBA_1:celownik> i <PESEL_1> \U0001f600 a < b, <xyz>, <OSOBA_99>. "
    poczatek = time.perf_counter()
    odtworz(pociety(wzor * 5000, range(4, len(wzor) * 5000, 4)))
    czas = time.perf_counter() - poczatek
    print(f"  gęste tokeny, {len(wzor) * 5000 / 1e6:.2f} mln znaków po 4: {czas:.2f} s")
    # Pod tracemalloc odmiana nazwisk jest wielokrotnie wolniejsza, więc tokeny są tu rzadsze.
    wzor += "Zwykłe zdanie o pogodzie i zakupach na jutro. " * 20
    kawalki = pociety(wzor, range(4, len(wzor), 4))
    for mb in (0.5, 2):
        strumien = StreamRestorer(MAPOWANIE)
        odtworz(kawalki)  # rozgrzanie pamięci podręcznych odmiany
        for kawalek in kawalki:
            strumien.feed(kawalek)
        tracemalloc.start()
        start, najwiekszy = tracemalloc.get_traced_memory()[0], 0
        for _ in range(int(mb * 1e6 / len(wzor))):
            for kawalek in kawalki:
                strumien.feed(kawalek)
                najwiekszy = max(najwiekszy, len(strumien.buffer))
        zostalo, szczyt = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(
            f"  {mb} MB po 4 znaki: zostało {zostalo - start} B, szczyt {szczyt - start} B, "
            f"największy bufor {najwiekszy} znaków"
        )
    n = 2_000_000
    for nazwa, zlosliwy in {
        "<<<<": "<" * n, "<AAAA": "<" + "A" * n, "<A_A_": "<" + "A_" * (n // 2),
        "<A_1111": "<A_" + "1" * n, "<A_1:aaa": "<A_1:" + "a" * n, "<A<A": "<A" * (n // 2),
    }.items():  # fmt: skip
        poczatek = time.perf_counter()
        odtworz([zlosliwy])
        jeden = time.perf_counter() - poczatek
        strumien, najwiekszy = StreamRestorer(MAPOWANIE), 0
        poczatek = time.perf_counter()
        for znak in zlosliwy[:200_000]:
            strumien.feed(znak)
            najwiekszy = max(najwiekszy, len(strumien.buffer))
        print(
            f"  {nazwa:9} 2 MB naraz {jeden:.2f} s; 200 tys. po 1 znaku "
            f"{time.perf_counter() - poczatek:.2f} s, bufor do {najwiekszy}"
        )
    silnik = anonimizator()
    for razy in (100, 200, 400):
        tekst = "Zwykłe zdanie o pogodzie i zakupach na jutro. " * razy
        poczatek = time.perf_counter()
        silnik.sweep(tekst, MAPOWANIE)
        czas = time.perf_counter() - poczatek
        print(f"  sweep {len(tekst) / 1000:.0f} tys. znaków: {czas:.2f} s")


def main() -> None:
    """Uruchom wybraną część."""
    czesci = {
        "podzialy": podzialy, "tokeny": tokeny, "przecieki": przecieki, "tura": tura,
        "pamiec": pamiec,
    }  # fmt: skip
    parser = argparse.ArgumentParser(description="Próby audytu R05")
    parser.add_argument("czesc", choices=[*czesci, "kontrola"])
    parser.add_argument("--ner", action="store_true", help="także spaCy (część kontrola)")
    wybor = parser.parse_args()
    if wybor.czesc == "kontrola":
        kontrola(wybor.ner)
    else:
        czesci[wybor.czesc]()


if __name__ == "__main__":
    main()
