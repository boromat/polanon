r"""Nowe warianty wejścia dla ulepszeń z R55-R59, wymyślone w R60.

Użycie z katalogu repozytorium, bez sieci i na zmyślonych danych:

    .venv312/bin/python benchmarks/weryfikacja11_audytu.py [NUMER ...]

Ten sam plik uruchomiony z `PYTHONPATH` wskazującym na stary kod pokazuje wynik przed zmianami.
Każda próba kończy się słowem `ok`, `JAWNE`, `NADMIAR` albo `BŁĄD`. Oczekiwania zapisano przed
pierwszym uruchomieniem, ale po przeczytaniu zmian, więc to nie jest ślepa próba; zapisów znanych
jako otwarte (A369-A375) tu nie ma. Po pierwszym uruchomieniu zmieniono pięć prób A364 i A365:
oczekiwały maskowania samego nazwiska małą literą, które z zasady zostaje. Same reguły, bez modelu.
"""

# ruff: noqa: E501

from __future__ import annotations

import contextlib
import io
import os
import random
import subprocess
import sys
import tempfile
import threading
import warnings
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).parents[1]))  # za `PYTHONPATH`, który wskazuje badany kod

import weryfikacja2_audytu as w2
from weryfikacja6_audytu import tekst, zostaje
from weryfikacja10_audytu import _arkusz, _bramka, _haystack, _tura, _word

import polanon
from polanon import Anonymizer, MaskedTurn, leaked_tokens

ANONYMIZER = w2.ANONYMIZER
PROBY: list[w2.Proba] = []
SZ, SZ2 = "55120093", "55120094"
PWZ = "5512009"
KW = "KA1K/00055120/7"

# --- A376: zapisy z R56 --------------------------------------------------------------------------

UKRYJ: Iterable[tuple[str, ...]] = (
    # szkody i roszczenia
    (f"Szkoda została zarejestrowana pod nr {SZ}", SZ),
    ("Piszę w sprawie szkody o nr PZ/551200/26.", "551200"),
    (f"NR SZKODY: {SZ}", SZ),
    (f"numer roszczenia {SZ}", SZ),
    (f"Nr szkody:\n{SZ}", SZ),
    (f"szkody nr {SZ} i {SZ2}", SZ, SZ2),
    ("Claim number: CLM-2026-55120", "55120"),
    ("Schaden-Nr.: 26-551200-09", "551200"),
    ("N° de sinistre : 2026551200", "2026551200"),
    # legitymacje i prawo wykonywania zawodu
    ("legitymacja służbowa nr 551200", "551200"),
    ("legitymacja prasowa nr 5512/26", "5512"),
    ("nr legitymacji doktoranckiej: 551200", "551200"),
    (f"Lekarz prowadzący, PWZ: {PWZ}", PWZ),
    (f"PWZ nr {PWZ}", PWZ),
    (f"numer PWZ {PWZ}", PWZ),
    (f"GMC number {PWZ}", PWZ),
    ("NMC PIN 26A5512E", "26A5512E"),
    # prawa jazdy
    ("prawo jazdy kat. B nr 05512/26/1465", "05512"),
    ("prawa jazdy nr 05512/26/1465 i 05513/26/1465", "05512", "05513"),
    ("Driving licence no. LISXX551209J99XX", "LISXX551209J99XX"),
    # księgi wieczyste
    (f"księga wieczysta nr {KW}", "00055120"),
    (f"w księdze wieczystej numer {KW}", "00055120"),
    ("KW KA1K / 00055120 / 7", "00055120"),
    ("Grundbuch von Lindenau Blatt 5512", "5512"),
    # tablice
    ("auto o nr rej. KR 5512C", "5512C"),
    ("tablice rejestracyjne: KR5512C", "5512C"),
    ("NR REJ.: KR 5512C", "5512C"),
    ("Przyjechał samochodem KR 5512C.", "5512C"),
    ("nr rej. KR 5512C, KR 5513C, KR 5514C", "5512C", "5513C", "5514C"),
    ("Kennzeichen HH-XY 512", "XY 512"),
    ("license plate 7ABC123", "7ABC123"),
    ("targa AB 123 CD", "123 CD"),
    ("matrícula 5512 BCD", "5512 BCD"),
    # adresy bez numeru
    ("ul. Dębowa dwadzieścia trzy, 25-002 Karlino", "Dębowa", "25-002", "Karlino"),
    ("Willa Zacisze, ul. Górna, 25-002 Karlino", "Górna", "25-002", "Karlino"),
    ("Chemin des Vignes, 69003 Lyon", "Vignes", "69003", "Lyon"),
    ("Via Roma snc, 50121 Firenze", "Via Roma", "50121", "Firenze"),
    ("Nádražní, 602 00 Brno", "Nádražní", "602 00", "Brno"),
    # umowy
    ("umowa z dnia 3 maja 2026 roku, nr 5512/26", "5512"),
    ("aneksem nr 2 do umowy nr 5512/26", "5512"),
    ("porozumienia nr 5512/2026", "5512"),
    ("Contrat n° 551200", "551200"),
    ("Vertragsnummer: V-551200", "551200"),
    # firmy przy numerze rejestru
    ("Zielony Dzięcioł, NIP: 0000123458", "Dzięcioł", "0000123458"),
    ("Wykonawca: Zielony Dzięcioł (REGON: 999990010)", "Dzięcioł", "999990010"),
    ("Sprzedawca: Zielony Dzięcioł, KRS 0009912345", "Dzięcioł", "0009912345"),
    # klucze
    ('{"numer_szkody": "PZ/551200/26"}', "551200"),
    ('{"claim_number": "CLM-55120"}', "55120"),
    (f'{{"numerPwz": "{PWZ}"}}', PWZ),
    ('{"license_plate": "KR 5512C"}', "5512C"),
    (f'{{"nr_ksiegi_wieczystej": "{KW}"}}', "00055120"),
)
PROBY += [("A376", text[:62].replace("\n", "↵"), tekst(text, *jawne)) for text, *jawne in UKRYJ]

ZOSTAW = (
    "Moduł KR 5512C w wersji 2",
    "Szkoda całkowita: 55120 zł",
    "Suma szkód w 2026 r.: 5512009 zł",
    "Szkoda, że 5512 osób nie przyszło",
    "legitymacja ważna w 2026 r.",
    "Certyfikat ISO 27001 i norma PN-EN 1090",
    "part no. 26-551200-09",
    "Faktura FV/5512/2026 do zamówienia nr 55120093",
    "błąd 5512-bb21, trace 7ABC123",
    "księga przychodów i rozchodów za 2026",
    "steel plate 12 mm, 5512 pieces",
    "Umowa na 12 miesięcy, 5512 zł brutto",
    "ulica Lipowa dwa razy remontowana",
    "Via Appia, 2000 lat historii",
    "PWZ to numer prawa wykonywania zawodu",
    "prawo jazdy kat. B, 2 lata stażu",
    "claims: 5512 per year",
    "Samochód z 2026 r., silnik 1998 cm3",
    "Vertrag über 24 Monate, 5512 EUR",
    "Naczepa 13,6 m, ładowność 24000 kg",
)
PROBY += [("A376", f"zostaje: {text[:52]}", zostaje(text)) for text in ZOSTAW]
PROBY += [
    ("A376", "tura: szkoda w opisie", _tura({"opis": f"Szkoda nr {SZ}"}, SZ)),
    ("A376", "tura: tablica pod kluczem", _tura({"nr_rejestracyjny": "KR 5512C"}, "5512C")),
    ("A376", "bramka: prawo jazdy", _bramka("prawo jazdy nr 05512/26/1465", "05512")),
    ("A376", "XLSX: kolumna „Nr szkody”", _arkusz([["Nr szkody", "Kwota"], ["PZ/551200/26", 15]], "551200")),
    ("A376", "DOCX: kolumna „Nr rej.”", _word("Flota", [["Nr rej.", "Przebieg"], ["KR 5512C", "15"]], "5512C")),
    ("A376", "Haystack: meta", _haystack({"nr_szkody": "PZ/551200/26"}, "551200")),
]  # fmt: skip


# --- A363-A366: wartości rozmowy przygotowane raz ------------------------------------------------


def _dziala(sprawdz: Callable[[], Any]) -> Callable[[], str]:
    def proba() -> str:
        wynik = sprawdz()
        return "ok" if wynik is True else f"BŁĄD {wynik!r}"

    return proba


def _maska(text: str, mapping: dict[str, str]) -> str:
    return ANONYMIZER.anonymize_sync(text, mapping).anonymized


def _zmiana_w_miejscu() -> bool | str:
    mapping = {"<OSOBA_1>": "Jan Wichrowski"}
    _maska("Dzień dobry", mapping)
    mapping["<OSOBA_1>"] = "Zofia Bździągwa"
    out = _maska("Rozmowa z: Bździągwą oraz ZOFIA BŹDZIĄGWA", mapping)
    return "ździąg" not in out.casefold() or out


def _usuniecie() -> bool | str:
    mapping = {"<OSOBA_1>": "Jan Wichrowski", "<MIEJSCE_1>": "Karlino"}
    _maska("Dzień dobry", mapping)
    del mapping["<MIEJSCE_1>"]
    out = _maska("Dla: Wichrowski, Karlino", mapping)
    return out == "Dla: <OSOBA_1:nazwisko>, Karlino" or out


def _inna_kolejnosc() -> bool | str:
    osoby = {
        f"<OSOBA_{i}>": n for i, n in enumerate(("Jan Wichrowski", "Ewa Żółw", "Zyta Kret"), 1)
    }
    text = "Dla: Wichrowski, Żółw, KRET"
    jeden = _maska(text, osoby)
    drugi = _maska(text, dict(reversed(osoby.items())))
    return (jeden == drugi and "ichrowsk" not in jeden) or f"{jeden} | {drugi}"


def _wiele_mapowan() -> bool | str:
    """Dwadzieścia rozmów na przemian: więcej, niż pamięć trzyma; żadna nie widzi cudzych osób."""
    nazwiska = [f"Wichr{a}{b}ski" for a in "aeiou" for b in "bdgm"]
    for obrot in range(3):
        for i, nazwisko in enumerate(nazwiska):
            obcy = nazwiska[(i + 1) % len(nazwiska)]
            out = _maska(f"x {nazwisko} y {obcy}", {"<OSOBA_1>": f"Jan {nazwisko}"})
            if nazwisko in out or obcy not in out:
                return f"{obrot}: {out}"
    return True


def _watki() -> bool | str:
    """Osiem wątków, każdy ze swoją rosnącą rozmową, wobec tych samych rozmów po kolei."""

    def rozmowa(ziarno: int) -> list[str]:
        los, mapping, wyniki = random.Random(ziarno), {}, []  # noqa: S311
        for _ in range(40):
            nazwisko = "".join(los.choice("bdgklmnrw") + los.choice("aeiou") for _ in range(3))
            wynik = ANONYMIZER.anonymize_sync(
                f"Dzwonił Jan {nazwisko.title()}ski, {los.random()}", mapping
            )
            mapping = wynik.mapping
            wyniki.append(wynik.anonymized)
        return wyniki

    wzor = [rozmowa(z) for z in range(8)]
    razem: dict[int, list[str]] = {}
    watki = [
        threading.Thread(target=lambda z=z: razem.__setitem__(z, rozmowa(z))) for z in range(8)
    ]
    for watek in watki:
        watek.start()
    for watek in watki:
        watek.join()
    return [razem.get(z) for z in range(8)] == wzor or "inny wynik w wątkach"


def _granica_dlugosci() -> bool | str:
    """Po jednej stronie 300 znaków szuka inny kod niż po drugiej: mają znaleźć to samo."""
    pary = [(a, b) for a in "aeiouy" for b in "bcdfghklmnprstwz"]
    osoby = {f"<OSOBA_{i}>": f"Jan Wichr{a}{b}ski" for i, (a, b) in enumerate(pary, 1)}
    for dlugosc in (250, 298, 299, 300, 301, 302, 400):
        for nazwisko in ("WICHREBSKI", "jan wichrabski", "Wichryzskiego", "Wichrupskim"):
            text = f"{'a ' * ((dlugosc - len(nazwisko)) // 2)}{nazwisko}".rjust(dlugosc, "-")
            if "ichr" in _maska(text, osoby).casefold():
                return f"{dlugosc} {nazwisko}"
    return True


def _po_bramce() -> bool | str:
    """Po wywołaniu bramka nie trzyma wartości rozmowy, także tych przygotowanych."""
    import gc

    wynik = _bramka("Dzwonił Szczepan Bździągwa-Wichrowski.", "ździąg")()
    from polanon import pipeline

    gc.collect()
    zostalo = repr(getattr(pipeline, "_latest", []))
    return (wynik == "ok" and "ździąg" not in zostalo) or f"{wynik} {zostalo[:80]}"


def _ziarno_skrotow() -> bool | str:
    """Ten sam wynik i ta sama kolejność mapowania przy różnych PYTHONHASHSEED."""
    program = (
        "from polanon import Anonymizer, default_guards as d;"
        "r = Anonymizer(d(with_ner=False)).anonymize_sync("
        "'imie;nazwisko;miasto;nr klienta\\nZyta;Żółw;Karlino;88120034\\nEwa;Kret;Radom;88120035');"
        "print(r.anonymized, r.mapping)"
    )
    wyniki = {
        subprocess.run(  # noqa: S603
            [sys.executable, "-c", program],
            env={
                **os.environ,
                "PYTHONHASHSEED": str(ziarno),
                "PYTHONIOENCODING": "utf-8",
                "PYTHONPATH": str(Path(polanon.__file__).parents[1]),
            },
            cwd=tempfile.gettempdir(),
            capture_output=True,
            check=True,
        ).stdout
        for ziarno in range(6)
    }
    return len(wyniki) == 1 or f"{len(wyniki)} różne wyniki"


def _przeciek() -> bool | str:
    mapping = {"<OSOBA_1>": "Jan Wichrowski"}
    leaked_tokens("x", mapping)
    mapping["<OSOBA_2>"] = "Zofia Bździągwa"
    return leaked_tokens("dla zofia bździągwa", mapping) == ["<OSOBA_2>"] or leaked_tokens(
        "dla zofia bździągwa", mapping
    )


PROBY += [
    ("A364", "wartość tokenu zmieniona w miejscu", _dziala(_zmiana_w_miejscu)),
    ("A364", "wartość usunięta z mapowania", _dziala(_usuniecie)),
    ("A364", "to samo mapowanie w innej kolejności", _dziala(_inna_kolejnosc)),
    ("A364", "20 rozmów na przemian", _dziala(_wiele_mapowan)),
    ("A364", "8 wątków z rosnącymi rozmowami", _dziala(_watki)),
    ("A364", "leaked_tokens po dopisaniu osoby", _dziala(_przeciek)),
    ("A364", "bramka nie trzyma wartości", _dziala(_po_bramce)),
    ("A365", "teksty od 250 do 400 znaków, 96 osób", _dziala(_granica_dlugosci)),
    ("A363", "wynik nie zależy od PYTHONHASHSEED", _dziala(_ziarno_skrotow)),
]


# --- A333, A387, A388: pomyłki nowego użytkownika ------------------------------------------------


def _polecenie(argv: list[str], kod: int, *slowa: str, wejscie: str = "") -> Callable[[], str]:
    """Kod wyjścia, słowa na stderr i nic na stdout, gdy polecenie odmawia."""

    def sprawdz() -> str:
        from polanon.__main__ import main

        with tempfile.TemporaryDirectory() as katalog:
            for nazwa, tresc in (
                ("umowa.txt", "Jan Lis"),
                ("plan b.txt", "Jan Lis"),
                ("pusty.txt", "\n"),
            ):
                (Path(katalog) / nazwa).write_text(tresc, encoding="utf-8")
            out, err, stdin = io.StringIO(), io.StringIO(), sys.stdin
            sys.stdin = io.StringIO(wejscie)
            try:
                with (
                    contextlib.chdir(katalog),
                    contextlib.redirect_stdout(out),
                    contextlib.redirect_stderr(err),
                ):
                    try:
                        wynik = main(argv)
                    except SystemExit as exc:
                        wynik = exc.code
            finally:
                sys.stdin = stdin
        if wynik != kod or (kod and out.getvalue()):
            return f"BŁĄD kod {wynik}, stdout {out.getvalue()!r}"
        razem = out.getvalue() + err.getvalue()
        return "ok" if all(s in razem for s in slowa) else f"BŁĄD {razem[-120:]!r}"

    return sprawdz


def _ostrzezenia(mapping: dict[str, str], ile: int) -> Callable[[], str]:
    def sprawdz() -> str:
        with warnings.catch_warnings(record=True) as zebrane:
            warnings.simplefilter("always")
            out = Anonymizer.restore("Dla <OSOBA_1>.", mapping)
        tresc = " ".join(str(w.message) for w in zebrane)
        if "ichrowsk" in tresc:
            return f"JAWNE {tresc}"
        return "ok" if len(zebrane) == ile else f"BŁĄD {len(zebrane)} ostrzeżeń, {out}"

    return sprawdz


PROBY += [
    ("A387", "./umowa.txt", _polecenie(["./umowa.txt"], 2, "--file ./umowa.txt")),
    ("A387", "dwa pliki naraz", _polecenie(["umowa.txt", "pusty.txt"], 2, "--file")),
    ("A387", "plik ze spacją w nazwie", _polecenie(["plan b.txt"], 2, "--file")),
    ("A387", "--file działa jak dotąd", _polecenie(["--file", "umowa.txt"], 0, "<OSOBA_1>")),
    ("A387", "zwykłe słowa działają jak dotąd", _polecenie(["Jan", "Lis"], 0, "<OSOBA_1>")),
    ("A387", "standardowe wejście działa jak dotąd", _polecenie([], 0, "<OSOBA_1>", wejscie="Jan Lis")),
    ("A387", "plik podany jako tekst przy --out", _polecenie(["umowa.txt", "--out", "wynik.txt"], 2, "--file")),
    ("A388", "pusty plik", _polecenie(["--file", "pusty.txt"], 2, "pusty.txt holds no text")),
    ("A333", "mapowanie na odwrót", _ostrzezenia({"Jan Wichrowski": "<OSOBA_1>"}, 1)),
    ("A333", "token bez nawiasów, z przypadkiem", _ostrzezenia({"OSOBA_1:nazwisko": "Wichrowski"}, 1)),
    ("A333", "dobre mapowanie", _ostrzezenia({"<OSOBA_1>": "Jan Wichrowski"}, 0)),
    ("A333", "token stały z pseudonimu", _ostrzezenia({"<OSOBA_123456789012>": "Jan Wichrowski"}, 0)),
]  # fmt: skip


# --- A250, A405-A411: ustawienia i argumenty -----------------------------------------------------


def _odmowa(wywolaj: Callable[[], Any], *klasy: type[BaseException]) -> Callable[[], str]:
    """Błąd jest każdą z klas i nie cytuje wartości ani klucza."""

    def sprawdz() -> str:
        try:
            wywolaj()
        except Exception as exc:
            if "TAJNE" in str(exc):
                return f"JAWNE {exc}"
            dobrze = all(isinstance(exc, k) for k in klasy)
            return "ok" if dobrze else f"BŁĄD {type(exc).__name__}: {exc}"
        return "BŁĄD przyjęte"

    return sprawdz


def _sedzia(**ustawienia: Any) -> Any:
    from polanon.judge import RemoteJudge

    return RemoteJudge(
        **{"base_url": "https://s.example/v1", "api_key": "TAJNE", "model": "m", **ustawienia}
    )


def _haystack_maska(**ustawienia: Any) -> Any:
    from polanon.integrations.haystack import PolanonDocumentMasker

    return PolanonDocumentMasker(**{"store": polanon.InMemoryMappingStore(), **ustawienia})


def _bramka_ustawienia(**ustawienia: Any) -> Any:
    from polanon.gateway.app import GatewayConfig

    return GatewayConfig(upstream="https://dostawca.example/v1", **ustawienia)


def _z_sedzia() -> Anonymizer:
    return Anonymizer(w2.ANONYMIZER.guards, judge=polanon.MockJudge())


PROBY += [
    ("A405", "with_ner='' z pustej zmiennej", _odmowa(lambda: _haystack_maska(with_ner=""), TypeError)),
    ("A405", "store=None", _odmowa(lambda: _haystack_maska(store=None), TypeError)),
    ("A405", "klucz jako tekst", _odmowa(lambda: _haystack_maska(key="TAJNE"), TypeError)),
    ("A405", "digits=5", _odmowa(lambda: _haystack_maska(digits=5), ValueError)),
    ("A405", "domyślne ustawienia działają", _dziala(lambda: _haystack_maska() is not None)),
    ("A406", "api_key=''", _odmowa(lambda: _sedzia(api_key=""), ValueError)),
    ("A406", "adres bez protokołu, z hasłem", _odmowa(lambda: _sedzia(base_url="u:TAJNE@s.example"), ValueError)),
    ("A406", "timeout=-1", _odmowa(lambda: _sedzia(timeout=-1), ValueError)),
    ("A406", "timeout=True", _odmowa(lambda: _sedzia(timeout=True), TypeError)),
    ("A406", "timeout=None działa", _dziala(lambda: _sedzia(timeout=None).timeout is None)),
    ("A407", "max_calls=nan", _odmowa(lambda: _bramka_ustawienia(max_calls=float("nan")), ValueError)),
    ("A407", "request_timeout=nan", _odmowa(lambda: _bramka_ustawienia(request_timeout=float("nan")), ValueError)),
    ("A407", "timeout=-5", _odmowa(lambda: _bramka_ustawienia(timeout=-5), ValueError)),
    ("A407", "domyślne ustawienia działają", _dziala(lambda: _bramka_ustawienia() is not None)),
    ("A408", "mask_files(..., '')", _odmowa(lambda: polanon.docs.mask_files([], "", ANONYMIZER), ValueError)),
    ("A409", "token_for('osoba', 1)", _odmowa(lambda: polanon.token_for("osoba", 1), ValueError)),
    ("A409", "token_for('PERSON', True)", _odmowa(lambda: polanon.token_for("PERSON", True), TypeError)),
    ("A409", "token_for('PERSON', 0) działa", _dziala(lambda: polanon.token_for("PERSON", 0) == "<OSOBA_0>")),
    ("A409", "własny typ działa", _dziala(lambda: polanon.token_for("KOD_LOJ", 3) == "<KOD_LOJ_3>")),
    ("A410", "ml_filter=None", _odmowa(lambda: polanon.default_guards(with_ner=False, ml_filter=None), TypeError)),
    ("A411", "strażnik z None", _odmowa(lambda: polanon.RegexGuard().detect(None, {"PESEL"}), TypeError)),
    ("A411", "strażnik z napisem jako enabled", _odmowa(lambda: polanon.RegexGuard().detect("x", "PESEL"), TypeError)),
    ("A411", "strażnik z frozenset i dict działa", _dziala(lambda: all(polanon.RegexGuard().detect("PESEL 50810112354", e) for e in (frozenset({"PESEL"}), {"PESEL": 1})))),
    ("A250", "sędzia w anonymize_sync", _odmowa(lambda: _z_sedzia().anonymize_sync("x"), RuntimeError, ValueError)),
    ("A250", "sędzia w turze", _odmowa(lambda: MaskedTurn(_z_sedzia()), RuntimeError, ValueError)),
    ("A250", "napis jako denylist", _odmowa(lambda: polanon.default_guards(with_ner=False, denylist="TAJNE"), TypeError, ValueError)),
]  # fmt: skip


if __name__ == "__main__":
    import polanon.docs

    w2.PROBY[:] = PROBY
    raise SystemExit(w2.main())
