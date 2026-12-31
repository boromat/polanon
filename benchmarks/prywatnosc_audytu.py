r"""Próby audytu R07: co biblioteka zdradza sama - komunikaty, logi, klucz, pseudonimy, raport.

To pomiar, nie test: skrypt niczego nie wymusza i kończy się kodem 0 także wtedy, gdy zachowanie
jest złe. Opis wyników: ``docs/audyt/07-prywatnosc.md``. Wszystkie dane są zmyślone, skrypt nie
używa sieci ani zdalnych modeli (spaCy tylko w części ``czas``).

Użycie:
    python benchmarks/prywatnosc_audytu.py komunikaty   # znacznik przez ścieżki błędów
    python benchmarks/prywatnosc_audytu.py klucz        # plik klucza: format, prawa, hasła
    python benchmarks/prywatnosc_audytu.py pseudonimy   # tokeny stałe: losowość, zgadywanie
    python benchmarks/prywatnosc_audytu.py raport       # raport: prawa pliku, pola, repr
    python benchmarks/prywatnosc_audytu.py polityka     # czy konfiguracja wyłącza maskowanie
    python benchmarks/prywatnosc_audytu.py czas         # pamięć podręczna modelu zdradza tekst
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import io
import json
import logging
import os
import pickle
import statistics
import subprocess
import sys
import tempfile
import time
import traceback
import warnings
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from polanon import (  # noqa: E402
    WELL_KNOWN_NAMES,
    Allowlist,
    Anonymizer,
    InMemoryMappingStore,
    MaskedTurn,
    Pseudonyms,
    default_guards,
)
from polanon.guards.base import Guard  # noqa: E402
from polanon.keyfile import MAGIC, load_mapping, save_mapping  # noqa: E402
from polanon.report import replacement_report  # noqa: E402
from polanon.types import Span  # noqa: E402

MARKER = "Zymuntowna123"
PESEL = "44051401359"
TEKST = f"Klientka Anna {MARKER}, PESEL {PESEL}, mail {MARKER}@example.com"
MAPA = {"<OSOBA_1>": f"Anna {MARKER}", "<PESEL_1>": PESEL}
KLUCZ = bytes(range(32))
KODY: list[str] = []  # odpowiedzi bramki w części "komunikaty"


def reguly() -> Anonymizer:
    """Zbuduj anonimizator z samych reguł."""
    return Anonymizer(default_guards(with_ner=False))


def ma(tekst: str) -> str:
    """Powiedz, czy w tekście jest znacznik albo zmyślony PESEL."""
    return "TAK" if MARKER.lower() in tekst.lower() or PESEL in tekst else "-"


def proba(nazwa: str, dzialanie: Callable[[], Any]) -> None:
    """Uruchom ścieżkę błędu i powiedz, w której warstwie widać znacznik."""
    bufor = io.StringIO()
    uchwyt = logging.StreamHandler(bufor)
    korzen = logging.getLogger()
    poziom = korzen.level
    korzen.addHandler(uchwyt)
    korzen.setLevel(logging.DEBUG)
    logging.getLogger("asyncio").setLevel(logging.WARNING)
    wyjscie = io.StringIO()
    blad: BaseException | None = None
    with warnings.catch_warnings(record=True) as ostrzezenia:
        warnings.simplefilter("always")
        with contextlib.redirect_stderr(wyjscie):
            try:
                dzialanie()
            except (Exception, SystemExit) as exc:
                blad = exc
    korzen.removeHandler(uchwyt)
    korzen.setLevel(poziom)
    # Wiersze kodu źródłowego nie są danymi: zostają same komunikaty wyjątków z łańcucha.
    lancuch = ""
    if blad is not None:
        opis = traceback.TracebackException.from_exception(blad)
        while opis is not None:
            lancuch += "".join(opis.format_exception_only())
            opis = opis.__cause__ or (None if opis.__suppress_context__ else opis.__context__)
    ostrz = " ".join(str(o.message) for o in ostrzezenia)
    print(
        f"{nazwa:<50} {type(blad).__name__ if blad else 'bez błędu':<26} "
        f"{ma(str(blad) if blad else ''):^6} {ma(repr(blad) if blad else ''):^5} "
        f"{ma(lancuch):^8} {ma(bufor.getvalue()):^5} {ma(ostrz + wyjscie.getvalue()):^7}"
    )


class Psuty(Guard):
    """Własny detektor, który pada i cytuje tekst, jak robi to wiele parserów."""

    name = "psuty"

    def detect(self, text: str, enabled: set[str]) -> list[Span]:
        """Padnij, cytując tekst."""
        raise ValueError(f"cannot parse {text!r}")


class ZlyTyp(Guard):
    """Własny detektor, który w polu typu zwraca dopasowany tekst."""

    name = "zly_typ"

    def detect(self, text: str, enabled: set[str]) -> list[Span]:
        """Zwróć tekst w miejscu typu."""
        return [Span(0, 5, MARKER)]


class PsutyMagazyn(InMemoryMappingStore):
    """Magazyn, którego sterownik cytuje wiersz, jak PostgreSQL w polu DETAIL."""

    def add(self, entries: Any) -> Any:
        """Padnij, cytując wiersz."""
        wartosci = ", ".join(e.value for e in entries.values())
        raise RuntimeError(f"duplicate key; DETAIL: Failing row contains ({wartosci})")


class PsutySedzia:
    """Sędzia, który pada z wyjątkiem spoza kontraktu."""

    name = "psuty"

    async def review(self, masked_text: str) -> Any:
        """Padnij, cytując znacznik."""
        raise RuntimeError(MARKER)


def cli(*argumenty: str) -> None:
    """Uruchom wiersz poleceń w tym procesie, bez jego standardowego wyjścia."""
    from polanon.__main__ import main

    with contextlib.redirect_stdout(io.StringIO()):
        main(list(argumenty))


def bramka(tresc: Any, anonymizer: Anonymizer | None = None, dostawca: Any = None) -> None:
    """Wyślij jedno żądanie do bramki, której dostawcą jest atrapa."""
    from polanon.gateway.app import Gateway, GatewayConfig

    def domyslny(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": []})

    async def ruch() -> None:
        app = Gateway(
            anonymizer or reguly(),
            GatewayConfig(upstream="https://dostawca.example/v1"),
            transport=httpx.MockTransport(dostawca or domyslny),
        )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://bramka"
        ) as k:
            odpowiedz = await k.post("/v1/chat/completions", json=tresc)
            KODY.append(f"{odpowiedz.status_code}, znacznik w odpowiedzi: {ma(odpowiedz.text)}")

    asyncio.run(ruch())


def komunikaty() -> None:
    """Przepuść znacznik przez ścieżki błędów i repr wyników."""
    naglowek = ("ścieżka", "wyjątek", "treść", "repr", "łańcuch", "log", "stderr/ostrz.")
    print("Znacznik (zmyślone nazwisko lub PESEL) w: treści wyjątku, repr, łańcuchu przyczyn")
    print("(to pokazuje logger.exception), logu DEBUG, ostrzeżeniach i stderr\n")
    print("{:<50} {:<26} {:^6} {:^5} {:^8} {:^5} {:^7}".format(*naglowek))
    with tempfile.TemporaryDirectory() as katalog:
        d = Path(katalog)
        zepsuty = d / "zepsuty.pdf"
        zepsuty.write_bytes(b"%PDF-1.4 " + TEKST.encode())
        nazwany = d / f"umowa_{MARKER}.pdf"
        nazwany.write_bytes(b"%PDF-1.4 x")
        udaje_docx = d / "a.docx"
        udaje_docx.write_text(TEKST, encoding="utf-8")
        jawne = d / "mapa.json"
        jawne.write_text(json.dumps({"<OSOBA_1>": [MARKER]}), encoding="utf-8")
        klucz = d / "k.key"
        save_mapping(MAPA, klucz, "dobre hasło")
        ucieta = d / "uciety.key"
        ucieta.write_bytes(klucz.read_bytes()[:-3])
        arkusz = d / "daty.xlsx"
        _arkusz_z_data(arkusz)

        from polanon.docs import extract_text, mask_file

        zly = Anonymizer([Psuty()])
        polowka = TEKST + " \ud83d"
        stale = Anonymizer(default_guards(with_ner=False), pseudonyms=Pseudonyms(KLUCZ))
        w_haslach = Anonymizer([*default_guards(with_ner=False), _haslo_z_polowka()])
        psuty_magazyn = PsutyMagazyn()

        proba("plik: uszkodzony PDF z danymi", lambda: extract_text(zepsuty))
        proba("plik: DOCX, który jest tekstem", lambda: extract_text(udaje_docx))
        proba("plik: dane tylko w nazwie pliku", lambda: extract_text(nazwany))
        proba("plik: XLSX, PESEL w komórce typu data", lambda: extract_text(arkusz))
        proba("mask_file: ten sam XLSX", lambda: mask_file(arkusz, d / "kopia.xlsx", reguly()))
        proba("mask_file: uszkodzony PDF", lambda: mask_file(zepsuty, d / "k.txt", reguly()))
        proba("klucz: złe hasło", lambda: load_mapping(klucz, MARKER))
        proba("klucz: ucięty plik", lambda: load_mapping(ucieta, "dobre hasło"))
        proba("klucz: plik jawny zamiast klucza", lambda: load_mapping(jawne, "x"))
        proba("klucz: wartość nie jest tekstem", lambda: save_mapping({MARKER: 5}, klucz, "x"))
        proba(
            "klucz: połówka emoji w wartości",
            lambda: save_mapping({"<OSOBA_1>": polowka}, klucz, "x"),
        )
        proba("raport: wartość nie jest tekstem", lambda: replacement_report({MARKER: 5}))
        proba("pseudonimy: klucz jako tekst", lambda: Pseudonyms(MARKER * 4))
        proba("pseudonimy: za krótki klucz", lambda: Pseudonyms(MARKER.encode()))
        proba(
            "pseudonimy: połówka emoji w wartości",
            lambda: w_haslach_stale(w_haslach).anonymize_sync(polowka),
        )
        proba("pseudonimy: połówka emoji obok wartości", lambda: stale.anonymize_sync(polowka))
        proba("detektor własny pada: Anonymizer", lambda: zly.anonymize_sync(TEKST))
        proba("detektor własny pada: MaskedTurn", lambda: MaskedTurn(zly).mask(TEKST))
        proba("detektor własny pada: mask_file", lambda: mask_file(jawne, d / "m.json", zly))
        proba(
            "detektor własny: tekst w polu typu",
            lambda: Anonymizer([ZlyTyp()]).anonymize_sync(TEKST),
        )
        proba("magazyn indeksu pada", lambda: stale.index_chunks([TEKST], psuty_magazyn))
        proba("typ: mask(bytes)", lambda: MaskedTurn(reguly()).mask(TEKST.encode()))
        proba("typ: known jako tekst", lambda: MaskedTurn(reguly(), known=MARKER))
        proba("typ: denylist jako tekst", lambda: default_guards(with_ner=False, denylist=MARKER))
        proba("typ: mask_data(set)", lambda: MaskedTurn(reguly()).mask_data({"a": {MARKER}}))
        proba("typ: enabled z nazwiskiem", lambda: Anonymizer([], enabled={MARKER}))
        proba("brak modelu spaCy", lambda: default_guards(spacy_model="nie_ma_takiego"))
        proba(
            "sędzia pada, judge_fallback=block",
            lambda: asyncio.run(
                Anonymizer(
                    default_guards(with_ner=False), judge=PsutySedzia(), judge_fallback="block"
                ).anonymize(TEKST)
            ),
        )
        tresc = {"model": "m", "messages": [{"role": "user", "content": TEKST}]}
        proba("bramka: zwykłe wywołanie", lambda: bramka(tresc))
        proba("bramka: detektor pada", lambda: bramka(tresc, zly))
        proba("bramka: zły typ wiadomości", lambda: bramka({"messages": [TEKST]}))
        proba("bramka: dostawca zrywa", lambda: bramka(tresc, None, _zrywa))
        proba(
            "CLI: zły plik klucza", lambda: _z_haslem(MARKER, "--restore", "--key", str(klucz), "x")
        )
        proba(
            "CLI: --mapping nie jest mapowaniem",
            lambda: cli("--restore", "--mapping", str(jawne), "x"),
        )
        proba("CLI: uszkodzony PDF", lambda: cli("--file", str(zepsuty)))
        proba("CLI: domyślnie, bez --mapping", lambda: cli(TEKST))

    print("\nodpowiedzi bramki, w kolejności prób:", "; ".join(KODY))
    print("\nrepr wyników i ustawień (print, %r w logu, narzędzia do zbierania błędów):")
    wynik = reguly().anonymize_sync(TEKST)
    turn = MaskedTurn(reguly())
    turn.mask(TEKST)
    kawalki = reguly().mask_chunks([TEKST])
    magazyn = InMemoryMappingStore()
    Anonymizer(default_guards(with_ner=False), pseudonyms=Pseudonyms(KLUCZ)).index_chunks(
        [TEKST], magazyn
    )
    from polanon.gateway.app import GatewayConfig

    haslo = GatewayConfig(upstream=f"https://uzytkownik:{MARKER}@dostawca.example/v1")
    for nazwa, obiekt in {
        "AnonymizationResult": wynik,
        "MaskedTurn": turn,
        "MaskedChunks": kawalki,
        "ReplacementReport": replacement_report(wynik),
        "SweepReport": reguly().sweep(f"PESEL {PESEL}", {}),
        "InMemoryMappingStore": magazyn,
        "StoredValue": list(magazyn.get(list(magazyn._entries)).values()),
        "StreamRestorer": Anonymizer.stream_restorer(wynik.mapping),
        "GatewayConfig z hasłem w upstream": haslo,
        "Pseudonyms": Pseudonyms((MARKER * 4).encode()),
    }.items():
        print(f"  {nazwa:<36} wartość w repr: {ma(repr(obiekt))}")


def _zrywa(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError(f"cannot send {request.content!r}")


def _haslo_z_polowka() -> Guard:
    class Haslo(Guard):
        name = "haslo"

        def detect(self, text: str, enabled: set[str]) -> list[Span]:
            return [Span(0, len(text), "SECRET")]

    return Haslo()


def w_haslach_stale(anonymizer: Anonymizer) -> Anonymizer:
    """Dodaj tym samym detektorom tokeny stałe."""
    return Anonymizer(anonymizer.guards, pseudonyms=Pseudonyms(KLUCZ))


def _z_haslem(haslo: str, *argumenty: str) -> None:
    os.environ["POLANON_KEY_PASSWORD"] = haslo
    try:
        cli(*argumenty)
    finally:
        del os.environ["POLANON_KEY_PASSWORD"]


def _arkusz_z_data(sciezka: Path) -> None:
    from openpyxl import Workbook

    skoroszyt = Workbook()
    komorka = skoroszyt.active["A1"]
    komorka.value = int(PESEL)
    komorka.number_format = "yyyy-mm-dd"
    skoroszyt.save(sciezka)


def klucz() -> None:
    """Zmierz plik klucza: prawa, losowość, hasła i czasy."""
    with tempfile.TemporaryDirectory() as katalog:
        d = Path(katalog)
        stary = os.umask(0)
        try:
            plik = d / "a.key"
            save_mapping(MAPA, plik, "x")
            print(f"umask 000, nowy plik: {plik.stat().st_mode & 0o777:o}")
            plik.chmod(0o644)
            save_mapping(MAPA, plik, "x")
            print(f"umask 000, nadpisany plik 644: {plik.stat().st_mode & 0o777:o}")
        finally:
            os.umask(stary)
        dane = plik.read_bytes()
        print(f"nagłówek: {dane[:12]!r}; parametry Argon2id w pliku: tylko numer wersji")
        naglowki = set()
        for _ in range(20):
            save_mapping(MAPA, plik, "x")
            naglowki.add(plik.read_bytes()[len(MAGIC) + 1 : len(MAGIC) + 29])
        print(f"20 zapisów: {len(naglowki)} różnych par sól+nonce")
        for haslo in ("x", " ", "1234", "\x00"):
            with warnings.catch_warnings(record=True) as uwagi:
                warnings.simplefilter("always")
                save_mapping(MAPA, plik, haslo)
            print(
                f"hasło {haslo!r}: przyjęte, ostrzeżenie: {'tak' if uwagi else 'BRAK'}, wczytane: "
                f"{load_mapping(plik, haslo) == MAPA}"
            )
        czasy = []
        for _ in range(5):
            start = time.perf_counter()
            load_mapping(plik, "\x00")
            czasy.append(time.perf_counter() - start)
        jeden = statistics.median(czasy)
        print(f"jedno otwarcie: {jeden * 1000:.0f} ms na tej maszynie, po kolei")
        for opis, ile in (("PIN 4 cyfry", 10**4), ("6 cyfr", 10**6), ("8 małych liter", 26**8)):
            print(f"  {opis}: {ile} prób = {ile * jeden / 3600:.1f} h jednym procesem")

        def czas(haslo: str, dane_pliku: bytes) -> tuple[str, float]:
            inny = d / "inny.key"
            inny.write_bytes(dane_pliku)
            pomiary, nazwa = [], ""
            for _ in range(5):
                start = time.perf_counter()
                try:
                    load_mapping(inny, haslo)
                except ValueError as exc:
                    nazwa = type(exc).__name__
                pomiary.append(time.perf_counter() - start)
            return nazwa, statistics.median(pomiary) * 1000

        dobry = plik.read_bytes()
        zepsuty = dobry[:-1] + bytes([dobry[-1] ^ 1])
        print("złe hasło, dobry plik:", "{} {:.0f} ms".format(*czas("zle", dobry)))
        print("dobre hasło, zmieniony plik:", "{} {:.0f} ms".format(*czas("\x00", zepsuty)))
        print("złe hasło, zmieniony plik:", "{} {:.0f} ms".format(*czas("zle", zepsuty)))

        cel, link = d / "cel.key", d / "link.key"
        save_mapping(MAPA, cel, "x")
        link.symlink_to(cel)
        save_mapping({"<OSOBA_1>": "Inna Osoba"}, link, "x")
        print(
            f"zapis przez dowiązanie: nadal dowiązanie {link.is_symlink()}, "
            f"plik docelowy zmieniony {load_mapping(cel, 'x') != MAPA}"
        )

        for nazwa, opcja in (("m.json", "--mapping"), ("r.csv", "--report")):
            p = d / nazwa
            p.write_text("stare")
            p.chmod(0o644)
            _z_haslem("x", opcja, str(p), "--save-key", str(d / f"{nazwa}.key"), TEKST)
            print(f"CLI {opcja} na istniejący plik 644: {p.stat().st_mode & 0o777:o}")
        proces = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", "polanon", TEKST],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        lista = Path(f"/proc/{proces.pid}/cmdline")
        time.sleep(0.2)
        widac = lista.read_bytes().decode() if lista.exists() else ""
        proces.wait()
        print(
            f"tekst podany jako argument widać w /proc/PID/cmdline "
            f"(czytelne dla innych kont, o ile nie ma hidepid): {ma(widac)}"
        )
        arkusz = d / "daty.xlsx"
        _arkusz_z_data(arkusz)
        wynik = subprocess.run(  # noqa: S603
            [
                sys.executable,
                "-m",
                "polanon",
                "--file",
                str(arkusz),
                "--mapping",
                str(d / "z.json"),
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        print("CLI, PESEL w komórce typu data, stderr:", wynik.stderr.strip()[:230])


def pseudonimy() -> None:
    """Zmierz tokeny stałe: losowość, kolizje i koszt zgadywania."""
    p = Pseudonyms(KLUCZ)
    print(
        "ten sam klucz, dwa obiekty:",
        p.token("Jan Kowalski", "PERSON") == Pseudonyms(KLUCZ).token("Jana Kowalskiego", "PERSON"),
    )
    print(
        "inny scope, ten sam token:",
        p.token("Jan Kowalski", "PERSON")
        == Pseudonyms(KLUCZ, scope="b").token("Jan Kowalski", "PERSON"),
    )
    for slaby in (b"\x00" * 32, b"a" * 32, b"haslo123" * 4):
        with warnings.catch_warnings(record=True) as uwagi:
            warnings.simplefilter("always")
            Pseudonyms(slaby)
        print(f"słaby klucz {slaby[:8]!r}...: przyjęty, ostrzeżenie: {'tak' if uwagi else 'BRAK'}")
    n = 200_000
    start = time.perf_counter()
    tokeny = [p.token(f"{i:011d}", "PESEL") for i in range(n)]
    tempo = n / (time.perf_counter() - start)
    print(f"{n} kolejnych numerów: {len(set(tokeny))} różnych tokenów")
    ponad = 0
    for k in range(100):
        q = Pseudonyms(k.to_bytes(32, "big"))
        cyfry = Counter(q.token(f"{i:011d}", "PESEL")[-13] for i in range(2000))
        ponad += sum((cyfry[str(c)] - 200) ** 2 / 200 for c in range(10)) > 16.92
    print(
        f"równomierność pierwszej cyfry, 100 kluczy po 2000 tokenów: {ponad} ponad progiem 5% "
        "(oczekiwane ok. 5)"
    )
    import hashlib
    import hmac

    wiadomosc = b"polanon-pseudonyms/1\x00\x00PESEL\x0044051401359"
    start = time.perf_counter()
    for _ in range(300_000):
        hmac.digest(KLUCZ, wiadomosc, hashlib.sha256().name)
    surowe = 300_000 / (time.perf_counter() - start)
    print(
        f"z kluczem: {tempo:,.0f} tokenów/s przez API, {surowe:,.0f} HMAC/s; "
        f"4,6e8 PESEL-i = {4.6e8 / surowe / 60:.0f} min jednym rdzeniem"
    )
    print("bez klucza: trafienie danego tokenu na ślepo 1e-12 na próbę")
    for cyfr in (6, 8, 12):
        q = Pseudonyms(KLUCZ, digits=cyfr)
        for ile in (1000, 10_000):
            zbior = Counter(q.token(f"{i:011d}", "PESEL") for i in range(ile))
            print(
                f"digits={cyfr}, {ile} wartości: {ile - len(zbior)} kolizji przez token(); "
                f"oczekiwane {ile * ile / 2 / 10**cyfr:.4f}"
            )
    q = Pseudonyms(KLUCZ, digits=6)
    widziane: dict[str, str] = {}
    for i in range(10_000):
        wartosc = f"{i:011d}"
        t = q.token(wartosc, "PESEL")
        if t in widziane:
            a = q.allocate(
                wartosc,
                "PESEL",
                lambda tok, t=t: q.fingerprint(widziane[t], "PESEL") if tok == t else None,
            )
            print(f"kolizja w allocate(): pierwszy {len(t) - 8} cyfr, drugi {len(a) - 8} cyfr")
            break
        widziane[t] = wartosc
    for nazwa, zapis in {
        "pickle": lambda: pickle.dumps(p),
        "copy": lambda: copy.copy(p),
        "deepcopy": lambda: copy.deepcopy(p),
    }.items():
        try:
            zapis()
            print(f"{nazwa}: przeszło")
        except TypeError:
            print(f"{nazwa}: odmowa")
    odcisk = p.fingerprint(PESEL, "PESEL")
    z_odcisku = int(odcisk, 16) % 10**12
    print(
        "token da się policzyć z odcisku bez klucza:",
        f"<PESEL_{z_odcisku:012d}>" == p.token(PESEL, "PESEL"),
    )


def raport() -> None:
    """Sprawdź raport: pola, prawa pliku i komórki czytane jak formuły."""
    wynik = reguly().anonymize_sync(TEKST)
    r = replacement_report(wynik)
    print("wartość w to_csv:", ma(r.to_csv()), " w to_json:", ma(r.to_json()))
    try:
        bez = r.to_csv(originals=False) + r.to_json(originals=False)
        print("wartość w obu z originals=False:", ma(bez))
    except TypeError:
        print("originals=False: BRAK takiej opcji")
    with tempfile.TemporaryDirectory() as katalog:
        stary = os.umask(0o022)
        try:
            p = Path(katalog) / "zamiany.csv"
            if hasattr(r, "save"):  # przykład z README od R22
                r.save(p)
            else:  # przykład z README do R21
                p.write_text(r.to_csv(), encoding="utf-8-sig")
        finally:
            os.umask(stary)
        print(f"przykład z README, umask 022: prawa pliku {p.stat().st_mode & 0o777:o}")
    for wartosc in ("=1+1", "+48 601", "@x", " =1+1", "\u00a0=1+1", "\uff1d1+1", ";=1+1"):
        wiersz = replacement_report({"<SEKRET_1>": wartosc}).to_csv().splitlines()[1]
        print(f"  {wartosc!r:<14} -> {wiersz!r}")
    print(
        "wywołania logowania w report.py:",
        sum(
            "log" in w and "(" in w and "logg" in w
            for w in (ROOT / "polanon/report.py").read_text().splitlines()
        ),
    )


def polityka() -> None:
    """Sprawdź, czy błędne ustawienie wyłącza maskowanie po cichu."""

    def maskuje(nazwa: str, buduj: Callable[[], Anonymizer]) -> None:
        try:
            wynik = buduj().anonymize_sync(TEKST)
            stan = "JAWNE, bez błędu" if PESEL in wynik.anonymized else "maskuje"
        except Exception as exc:
            stan = f"odmowa: {type(exc).__name__}"
        print(f"{nazwa:<52} {stan}")

    g = default_guards(with_ner=False)
    maskuje("domyślnie", lambda: Anonymizer(g))
    maskuje("guards jako generator", lambda: Anonymizer(x for x in g))  # type: ignore[arg-type]
    maskuje("guards jako krotka", lambda: Anonymizer(tuple(g)))  # type: ignore[arg-type]
    maskuje("guards=[]", lambda: Anonymizer([]))
    maskuje("enabled=set()", lambda: Anonymizer(g, enabled=set()))
    maskuje("enabled='PESEL' (tekst)", lambda: Anonymizer(g, enabled="PESEL"))  # type: ignore[arg-type]
    maskuje("enabled={'pesel'}", lambda: Anonymizer(g, enabled={"pesel"}))
    maskuje("enabled z literówką", lambda: Anonymizer(g, enabled={"PESELL", "PERSON"}))

    def po_fakcie() -> Anonymizer:
        a = Anonymizer(g)
        a.enabled = {"pesel"}
        return a

    maskuje("enabled podmienione po zbudowaniu", po_fakcie)
    maskuje("allowlist z PESEL-em", lambda: Anonymizer(g, allowlist=Allowlist([PESEL])))
    maskuje("detektor pada", lambda: Anonymizer([*g, Psuty()]))
    maskuje("allowlist nie jest Allowlist", lambda: Anonymizer(g, allowlist=["x"]))  # type: ignore[arg-type]

    async def sedzia() -> None:
        a = Anonymizer(g, judge=PsutySedzia())
        bufor = io.StringIO()
        uchwyt = logging.StreamHandler(bufor)
        logging.getLogger("polanon").addHandler(uchwyt)
        w = await a.anonymize(TEKST)
        logging.getLogger("polanon").removeHandler(uchwyt)
        print(
            f"sędzia pada, ustawienie domyślne: judge_failed={w.judge_failed}, wynik oddany bez "
            f"wyjątku; log: {bufor.getvalue().strip() or 'BRAK WPISU'}"
        )

    asyncio.run(sedzia())

    from polanon.allowlist import _case_forms, _words
    from polanon.guards.names_pl import _SURNAME_FORMS, NAME_FORMS, fold

    formy = {}
    for nazwa in WELL_KNOWN_NAMES:
        slowa = _words(nazwa)
        if len(slowa) == 1:
            for forma in _case_forms(slowa[0]):
                formy[forma] = nazwa
    imiona = {fold(f) for f in NAME_FORMS}
    nazwiska = {fold(f) for f in _SURNAME_FORMS}
    print(
        "formy marek równe formie imienia:", sorted((f, m) for f, m in formy.items() if f in imiona)
    )
    print(
        "formy marek równe formie nazwiska z listy:",
        sorted((f, m) for f, m in formy.items() if f in nazwiska),
    )

    from polanon.gateway.__main__ import main as bramka_main

    for nazwa, argumenty, srodowisko in (
        ("bramka z nieistniejącym modelem", ["--spacy-model", "nie_ma_modelu"], {}),
        (
            "bramka, pusty POLANON_GATEWAY_KEY",
            ["--upstream", "http://x.example/v1", "--rules-only"],
            {"POLANON_GATEWAY_KEY": ""},
        ),
        ("bramka, pusty POLANON_KEY", ["--rules-only"], {"POLANON_KEY": ""}),
        (
            "bramka, hasło w --upstream",
            ["--upstream", f"https://u:{MARKER}@x.example/v1", "--rules-only"],
            {},
        ),
    ):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            kod = bramka_main(argumenty, environ=srodowisko, serve=lambda app, host, port: None)
        print(f"{nazwa}: kod {kod}\n    {stderr.getvalue().strip()}")


def czas() -> None:
    """Zmierz, czy czas odpowiedzi bramki zdradza tekst innego klienta."""
    from polanon.gateway.app import Gateway, GatewayConfig

    a = Anonymizer(default_guards(with_ner=True))
    a.anonymize_sync("Rozgrzewka modelu.")
    guard = next(g for g in a.guards if hasattr(g, "_found"))

    async def pomiar(opis: str) -> None:
        app = Gateway(
            a,
            GatewayConfig(upstream="https://dostawca.example/v1"),
            transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"choices": []})),
        )

        async def wywolaj(tekst: str, klient: str = "badany") -> float:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://bramka"
            ) as k:
                start = time.perf_counter()
                await k.post(
                    "/v1/chat/completions",
                    json={"model": "m", "messages": [{"role": "user", "content": tekst}]},
                    headers={"authorization": f"Bearer klucz-{klient}"},
                )
                return (time.perf_counter() - start) * 1000

        nowe, widziane = [], []
        for i in range(120):
            tekst = f"{opis} {i}: reklamacja klienta w sprawie dostawy mebli do Radomia."
            if i % 2:
                await wywolaj(tekst, "inny")  # inny klient wysłał ten tekst wcześniej
            (widziane if i % 2 else nowe).append(await wywolaj(tekst))
        # Próg z pierwszej połowy pomiarów, trafność liczona na drugiej.
        prog = (statistics.median(nowe[:30]) + statistics.median(widziane[:30])) / 2
        trafne = sum(x > prog for x in nowe[30:]) + sum(x <= prog for x in widziane[30:])
        print(
            f"{opis}: tekst nowy {statistics.median(nowe):.1f} ms, już wysłany przez innego "
            f"klienta {statistics.median(widziane):.1f} ms; odgadnięte {trafne} z 60"
        )

    asyncio.run(pomiar("Przez bramkę"))
    pamiec, guard.cache_texts = guard.cache_texts, 0
    asyncio.run(pomiar("Kontrola, cache_texts=0"))
    guard.cache_texts = pamiec
    import hashlib

    from polanon._matching import forget

    a.anonymize_sync(PESEL)
    a.anonymize_sync("Anna Zymunt")
    forget()
    skrot = hashlib.sha256(b"Anna Zymunt").hexdigest()
    print(
        "po forget() w pamięci zostaje zwykły SHA-256 krótkiego tekstu:",
        any(k[0] == skrot for k in guard._found),
    )
    a.anonymize_sync(f"Umowę podpisała {MARKER} z Radomia.")
    forget()
    print("po forget() słowo tekstu zostaje w słowniku spaCy:", MARKER in guard._nlp.vocab.strings)


CZESCI = {f.__name__: f for f in (komunikaty, klucz, pseudonimy, raport, polityka, czas)}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in CZESCI:
        sys.exit(f"użycie: {sys.argv[0]} {{{'|'.join(CZESCI)}}}")
    CZESCI[sys.argv[1]]()
