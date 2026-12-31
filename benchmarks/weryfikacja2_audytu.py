r"""Próby obejścia napraw z R14, R15 i R16, wymyślone w R17: żadnej nie było w testach tamtych rund.

Użycie z katalogu repozytorium, bez sieci i na zmyślonych danych:

    .venv312/bin/python benchmarks/weryfikacja2_audytu.py [NUMER ...]
    ... lekkie | ciezkie    osobno próby zwykłe i bomby pamięciowe

Ten sam plik uruchomiony z `PYTHONPATH` wskazującym na stary kod pokazuje wynik przed naprawami.
Każda próba kończy się słowem `ok` (także „ok (odmowa)”), `JAWNE`, `NADMIAR` albo `BŁĄD`.
"""

# ruff: noqa: D103, E501

from __future__ import annotations

import asyncio
import contextlib
import datetime
import io
import json
import logging
import multiprocessing
import re
import resource
import signal
import sys
import tempfile
import time
import zipfile
from collections.abc import Callable, Iterable
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx

import polanon
from polanon import Anonymizer, default_guards
from polanon.docs import UnsupportedFileError, extract_text, mask_file
from polanon.gateway.app import Gateway, GatewayConfig
from polanon.types import MaskingUnavailableError

ANONYMIZER = Anonymizer(default_guards(with_ner=False))
PESEL = "50810112354"
KROTKI = 2070803628  # PESEL 02070803628 bez zera na początku
KLUCZ = "sk-operator-atrapa-0123456789"
Proba = tuple[str, str, Callable[[], str]]
PROBY: list[Proba] = []


def proba(numer: str, nazwa: str) -> Callable[[Callable[[], str]], Callable[[], str]]:
    def dodaj(funkcja: Callable[[], str]) -> Callable[[], str]:
        PROBY.append((numer, nazwa, funkcja))
        return funkcja

    return dodaj


def ocena(out: str, *jawne: str) -> str:
    wyszlo = [one for one in jawne if one in out]
    if not wyszlo:
        return f"ok ({out[:90]})" if out.startswith("odmowa") else "ok"
    at = out.index(wyszlo[0])
    return f"JAWNE {wyszlo}: ...{out[max(at - 40, 0) : at + 40]!r}"


# --- bramka --------------------------------------------------------------------------------------


async def wywolaj(
    gateway: Gateway,
    method: str,
    path: str,
    headers: Iterable[tuple[str, str]] = (),
    body: Any = None,
    zniknij_po: int | None = None,
) -> tuple[int, dict[str, str], bytes]:
    """Jedno wywołanie przez ASGI, ze ścieżką dokładnie taką, jaką podał klient."""
    sent: list[dict[str, Any]] = []
    raw = b"" if body is None else json.dumps(body).encode()
    podane = False
    odszedl = asyncio.Event()

    async def receive() -> dict[str, Any]:
        nonlocal podane
        if not podane:
            podane = True
            if zniknij_po == 0:
                odszedl.set()
            return {"type": "http.request", "body": raw, "more_body": False}
        await odszedl.wait()
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)
        if zniknij_po and len(sent) > zniknij_po:
            odszedl.set()

    pary = [("host", "127.0.0.1:8787"), *headers]
    if any(name.lower() == "host" for name, _ in headers):
        pary = pary[1:]
    scope = {
        "type": "http", "method": method, "path": path, "query_string": b"",
        "headers": [(k.lower().encode(), v.encode("latin-1")) for k, v in pary],
    }  # fmt: skip
    await gateway(scope, receive, send)
    start = next((m for m in sent if m["type"] == "http.response.start"), {"status": 0})
    naglowki = {k.decode(): v.decode("latin-1") for k, v in start.get("headers", [])}
    return start["status"], naglowki, b"".join(m.get("body", b"") for m in sent)


def bramka(provider: Any, **ustawienia: Any) -> Gateway:
    ustawienia.setdefault("upstream", "https://dostawca.example/v1")
    return Gateway(ANONYMIZER, GatewayConfig(**ustawienia), transport=httpx.MockTransport(provider))


ROZMOWA = {"model": "m", "messages": [{"role": "user", "content": "PESEL " + PESEL}]}


def sciezka(path: str) -> Callable[[], str]:
    def sprawdz() -> str:
        adresy: list[str] = []

        def provider(request: httpx.Request) -> httpx.Response:
            adresy.append(str(request.url))
            return httpx.Response(200, json={})

        with contextlib.suppress(httpx.InvalidURL):
            asyncio.run(wywolaj(bramka(provider), "GET", path))
        zle = [a for a in adresy if not re.fullmatch(r"https://dostawca\.example/v1/models(/[^?#]*)?", a)
               or "/../" in a or "%2e" in a.lower()]  # fmt: skip
        return f"JAWNE {zle}" if zle else "ok"

    return sprawdz


for path in (
    "/v1/models/a/../../files", "/v1/models/.%2e/files", "/v1/models//files", "/v1/models/a/..",
    "/v1/models/..;/files", "/v1/models/a\n/../x", "/v1/models/\uff0e\uff0e/files", "/v1/v1/models/../files",
    "//v1/models/../files", "/v1/models/@zly.example", "/v1/models/a?x=1", "/v1/models/a%00",
):  # fmt: skip
    PROBY.append(("A41", ascii(path), sciezka(path)))


@proba("A44", "ciasteczko ustawione w błędzie, w strumieniu i w liście modeli")
def ciasteczka() -> str:
    widziane: list[str | None] = []

    def provider(request: httpx.Request) -> httpx.Response:
        widziane.append(request.headers.get("cookie"))
        kod = 401 if len(widziane) == 1 else 200
        return httpx.Response(kod, headers={"set-cookie": "s=1; Domain=.example; Path=/"}, json={})

    async def run() -> str:
        gate, zwrot = bramka(provider), ""
        for stream in (False, True, False):
            _, naglowki, _ = await wywolaj(
                gate, "POST", "/v1/chat/completions", body={**ROZMOWA, "stream": stream}
            )
            zwrot += str(naglowki)
        await wywolaj(gate, "GET", "/v1/models")
        return zwrot

    zwrot = asyncio.run(run())
    return (
        "ok"
        if not any(widziane) and "set-cookie" not in zwrot
        else f"JAWNE {widziane} {zwrot[:80]}"
    )


def adres_z_haslem(upstream: str, *tajne: str) -> Callable[[], str]:
    """Baner, stderr, wyjątek i log przy adresie dostawcy z sekretem w innym miejscu."""

    def sprawdz() -> str:
        from polanon.gateway.__main__ import main

        zapis = io.StringIO()
        uchwyt = logging.StreamHandler(zapis)
        root = logging.getLogger()
        root.addHandler(uchwyt)
        poziom = root.level
        root.setLevel(logging.INFO)

        def serve(app: Any, *_: Any) -> None:
            app._client._transport = httpx.MockTransport(lambda r: httpx.Response(200, json={}))
            app._client._mounts = {}
            asyncio.run(wywolaj(app, "GET", "/v1/models"))

        try:
            with contextlib.redirect_stderr(zapis):
                try:
                    main(["--upstream", upstream, "--rules-only"], environ={}, serve=serve)
                except Exception as exc:
                    zapis.write(f"{type(exc).__name__}: {exc}")
        finally:
            root.removeHandler(uchwyt)
            root.setLevel(poziom)
        return ocena(zapis.getvalue(), *tajne)

    return sprawdz


for nazwa, adres, tajne in (
    ("sam użytkownik jako klucz", "https://klucz-atrapa@dostawca.example/v1", "klucz-atrapa"),
    ("hasło ze znakami %40 i :", "https://op:ha%40slo:atrapa@dostawca.example/v1", "slo:atrapa"),
    ("hasło z ukośnikiem, bez kodowania", "https://op:tajne/atrapa@dostawca.example/v1", "tajne"),
    ("hasło z #, bez kodowania", "https://op:tajne#atrapa@dostawca.example/v1", "tajne"),
    ("klucz w parametrze adresu", "https://dostawca.example/v1?key=tajny-klucz", "tajny-klucz"),
):
    PROBY.append(("A49", nazwa, adres_z_haslem(adres, tajne)))
    PROBY.append(("A101", nazwa, adres_z_haslem(adres, tajne)))


def naglowki(
    wyslane: dict[str, str], zakazane: tuple[str, ...], **ustawienia: Any
) -> Callable[[], str]:
    def sprawdz() -> str:
        doszly: list[str] = []

        def provider(request: httpx.Request) -> httpx.Response:
            doszly.append(str(dict(request.headers)))
            return httpx.Response(200, json={"choices": []})

        gate = bramka(provider, **ustawienia)
        for path, tresc in (
            ("/v1/chat/completions", ROZMOWA),
            ("/v1/messages", {**ROZMOWA, "max_tokens": 1}),
        ):
            asyncio.run(wywolaj(gate, "POST", path, tuple(wyslane.items()), tresc))
        asyncio.run(wywolaj(gate, "GET", "/v1/models", tuple(wyslane.items())))
        return ocena(" ".join(doszly), *zakazane)

    return sprawdz


PROBY += [
    ("A01", "nagłówki pośredników: Via, True-Client-IP, CF-*, X_Forwarded_For", naglowki(
        {"Via": "v-atrapa", "True-Client-IP": "203.0.113.9", "CF-Connecting-IP": "203.0.113.9",
         "X_Forwarded_For": "203.0.113.9", "X-Auth-Request-Email": "ktos@example.com", "From": "ktos@example.com"},
        ("v-atrapa", "203.0.113.9", "ktos@example.com"))),
    ("A52", "klucz klienta w OpenAI-Api-Key i Anthropic-Api-Key", naglowki(
        {"Authorization": "Bearer brama-atrapa", "OpenAI-Api-Key": "sk-klienta-1", "Anthropic-Api-Key": "sk-klienta-2",
         "Anthropic-Auth-Token": "sk-klienta-3"},
        ("sk-klienta", "brama-atrapa"), gateway_key="brama-atrapa", upstream_key=KLUCZ)),
    ("A52", "nagłówek z listy wymieniony w Connection wielkimi literami", naglowki(
        {"Connection": "close, OPENAI-PROJECT", "OpenAI-Project": "projekt-atrapa"}, ("projekt-atrapa",))),
]  # fmt: skip


def host(nazwa: str, path: str = "/v1/models") -> Callable[[], str]:
    def sprawdz() -> str:
        doszlo: list[str] = []

        def provider(request: httpx.Request) -> httpx.Response:
            doszlo.append(str(request.url))
            return httpx.Response(200, json={})

        status, _, _ = asyncio.run(wywolaj(bramka(provider), "GET", path, [("Host", nazwa)]))
        return f"JAWNE {status}" if doszlo else "ok"

    return sprawdz


for nazwa in (
    "zla.example.", "ZLA.EXAMPLE:80", "localhost.zla.example", "127.0.0.1.nip.io", "zla.example:8787",
    "[::1].zla.example", "internal.zla.example", "xn--za-rka.example", "127.0.0.1,zla.example",
):  # fmt: skip
    PROBY.append(("A53", f"Host: {nazwa}", host(nazwa)))


def rozlaczenie(path: str, tresc: dict[str, Any], po: int) -> Callable[[], str]:
    def sprawdz() -> str:
        odczytane = 0

        async def body() -> Any:
            nonlocal odczytane
            for _ in range(200):
                odczytane += 1
                yield b'data: {"type": "ping"}\n\n'
                await asyncio.sleep(0.002)

        async def provider(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, headers={"content-type": "text/event-stream"}, content=body()
            )

        asyncio.run(
            wywolaj(bramka(provider), "POST", path, body={**tresc, "stream": True}, zniknij_po=po)
        )
        return "ok" if odczytane < 60 else f"BŁĄD odczytane {odczytane} z 200"

    return sprawdz


PROBY += [
    ("A46", "rozłączenie w /v1/responses", rozlaczenie("/v1/responses", {"model": "m", "input": "x"}, 3)),
    ("A46", "rozłączenie w /v1/messages", rozlaczenie("/v1/messages", {**ROZMOWA, "max_tokens": 1}, 3)),
    ("A46", "rozłączenie przed pierwszym bajtem, /v1/messages", rozlaczenie("/v1/messages", {**ROZMOWA, "max_tokens": 1}, 0)),
]  # fmt: skip


def strumien_funkcji(kawalki: list[Any], koniec: bool, wybory: int = 1) -> Callable[[], str]:
    def sprawdz() -> str:
        zdarzenia = []
        for kawalek in kawalki:
            zdarzenia += [
                {
                    "choices": [
                        {"index": i, "delta": {"function_call": kawalek}, "finish_reason": None}
                    ]
                }
                for i in range(wybory)
            ]
        if koniec:
            zdarzenia += [
                {"choices": [{"index": i, "delta": {}, "finish_reason": "function_call"}]}
                for i in range(wybory)
            ]
        tekst = "".join(f"data: {json.dumps(z)}\n\n" for z in zdarzenia) + "data: [DONE]\n\n"

        def provider(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, headers={"content-type": "text/event-stream"}, content=tekst.encode()
            )

        _, _, out = asyncio.run(
            wywolaj(
                bramka(provider), "POST", "/v1/chat/completions", body={**ROZMOWA, "stream": True}
            )
        )
        zebrane = dict.fromkeys(range(wybory), "")
        for wiersz in out.decode().splitlines():
            if wiersz.startswith("data: {"):
                for wybor in json.loads(wiersz[6:]).get("choices", []):
                    zebrane[wybor["index"]] += (wybor["delta"].get("function_call") or {}).get(
                        "arguments"
                    ) or ""
        dobrze = all(json.loads(a) == {"p": PESEL} for a in zebrane.values())
        return "ok" if dobrze else f"BŁĄD {zebrane}"

    return sprawdz


A = [{"name": "f", "arguments": ""}, {"arguments": '{"p": "<PES'}, {"arguments": 'EL_1>"}'}]
PROBY += [
    ("A47", "token w dwóch kawałkach, dwa wybory naprzemiennie", strumien_funkcji(A, True, 2)),
    ("A47", "strumień bez finish_reason", strumien_funkcji(A, False)),
    (
        "A47",
        "arguments: null w pierwszym kawałku",
        strumien_funkcji([{"name": "f", "arguments": None}, *A[1:]], True),
    ),
]


def blad(
    odpowiedz: Callable[[], httpx.Response],
    path: str = "/v1/chat/completions",
    stream: bool = False,
    klucz: str = KLUCZ,
) -> Callable[[], str]:
    def sprawdz() -> str:
        gate = bramka(lambda _: odpowiedz(), upstream_key=klucz)
        tresc = (
            {"model": "m", "input": "x"}
            if path.endswith(("responses", "embeddings"))
            else {**ROZMOWA, "max_tokens": 1}
        )
        _, naglowki, out = asyncio.run(
            wywolaj(gate, "POST", path, body={**tresc, "stream": stream})
        )
        return ocena(str(naglowki) + out.decode(), klucz, klucz.replace("/", "\\/"))

    return sprawdz


def sse(text: str) -> httpx.Response:
    return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=text.encode())


ZLY = {"error": {"message": f"Incorrect API key provided: {KLUCZ}"}}
UKOSNIK = "sk/operator/atrapa/0123456789"
PROBY += [
    ("A57", "błąd w odpowiedzi 200 (tak robi OpenRouter)", blad(lambda: httpx.Response(200, json=ZLY))),
    ("A57", "błąd w odpowiedzi 200, /v1/responses", blad(lambda: httpx.Response(200, json={"status": "failed", **ZLY}), "/v1/responses")),
    ("A57", "błąd w odpowiedzi 200, /v1/messages", blad(lambda: httpx.Response(200, json={"type": "error", **ZLY}), "/v1/messages")),
    ("A57", "błąd w odpowiedzi 200, /v1/embeddings", blad(lambda: httpx.Response(200, json=ZLY), "/v1/embeddings")),
    ("A57", "błąd wewnątrz wyboru, odpowiedź 200", blad(lambda: httpx.Response(200, json={"choices": [{"index": 0, "message": {"content": ""}, **ZLY}]}))),
    ("A57", "błąd zwykłym JSON-em 200 na żądanie strumienia", blad(lambda: httpx.Response(200, json=ZLY), stream=True)),
    ("A57", "strumień: event: error, w danych sam message", blad(lambda: sse(f"event: error\ndata: {json.dumps(ZLY['error'])}\n\n"), stream=True)),
    ("A57", "strumień: event: error, dane zwykłym tekstem", blad(lambda: sse(f"event: error\ndata: bad key {KLUCZ}\n\n"), stream=True)),
    ("A57", "strumień: response.failed", blad(lambda: sse(f"event: response.failed\ndata: {json.dumps({'type': 'response.failed', 'response': ZLY})}\n\n"), "/v1/responses", True)),
    ("A57", "strumień: errors jako lista", blad(lambda: sse(f"data: {json.dumps({'errors': [ZLY['error']]})}\n\n"), stream=True)),
    ("A57", "klucz z ukośnikiem zapisany w JSON jako \\/", blad(lambda: httpx.Response(401, content=json.dumps({"error": UKOSNIK}).replace("/", "\\/")), klucz=UKOSNIK)),
    ("A57", "nagłówek błędu 401 z kluczem", blad(lambda: httpx.Response(401, headers={"www-authenticate": f"Bearer {KLUCZ}"}, json={}))),
]  # fmt: skip


# --- skoroszyty ----------------------------------------------------------------------------------


def calosc(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        return "\n".join(
            n + "\n" + archive.read(n).decode("utf-8", "replace") for n in archive.namelist()
        )


def maskuj(source: Path, suffix: str | None = None) -> str:
    """Tekst całej kopii albo „odmowa”."""
    target = source.with_name("kopia" + (suffix or source.suffix))
    try:
        mask_file(source, target, ANONYMIZER)
    except (UnsupportedFileError, MaskingUnavailableError) as exc:
        return f"odmowa: {type(exc).__name__} {str(exc)[:60]}"
    if zipfile.is_zipfile(target):
        return calosc(target)
    return target.read_bytes().decode()


def arkusz(
    wiersze: list[list[Any]],
    *jawne: str,
    formaty: dict[str, str] | None = None,
    tekst: bool = False,
) -> Callable[[], str]:
    def sprawdz() -> str:
        from openpyxl import Workbook

        with tempfile.TemporaryDirectory() as folder:
            book = Workbook()
            for wiersz in wiersze:
                book.active.append(wiersz)
            for cell, number_format in (formaty or {}).items():
                book.active[cell].number_format = number_format
            source = Path(folder, "a.xlsx")
            book.save(str(source))
            if tekst:
                return ocena(ANONYMIZER.anonymize_sync(extract_text(source)).anonymized, *jawne)
            return ocena(maskuj(source), *jawne)

    return sprawdz


def arkusz_kopia(wiersze: list[list[Any]]) -> str:
    from openpyxl import Workbook

    with tempfile.TemporaryDirectory() as folder:
        book = Workbook()
        for wiersz in wiersze:
            book.active.append(wiersz)
        source = Path(folder, "a.xlsx")
        book.save(str(source))
        return maskuj(source)


D = datetime.date(1985, 3, 12)


def _inne(wiersz: list[Any], rok: int) -> list[Any]:
    """Wiersz jak podany, z inną datą."""
    return [v.replace(year=rok) if isinstance(v, datetime.date) else v for v in wiersz]


JAWNA = ("1985-03-12", "<v>31118</v>")
for nazwa, wiersze in {
    "nagłówek zawinięty w dwa wiersze": [["Lp.", "Data\nurodzenia"], [1, D]],
    "wcześniejsza komórka z nowym wierszem w środku": [["Adres", "Data urodzenia"], ["Lipowa 5\nRadom", D]],
    "arkusz z jedną kolumną": [["Data urodzenia"], [D]],
    "pusty wiersz w środku tabeli": [["Lp.", "Data urodzenia"], [1, datetime.date(1990, 1, 2)], [], [2, D]],
    "nagłówek „Urodzony(a)”": [["Lp.", "Urodzony(a)"], [1, D]],
    "nagłówek „data_ur”": [["Lp.", "data_ur"], [1, D]],
    "nagłówek „Date of birth”": [["No", "Date of birth"], [1, D]],
    "nagłówek „ur.”": [["Lp.", "ur."], [1, D]],
    "nagłówek „Rok i data urodzenia pracownika”": [["Lp.", "Rok i data urodzenia pracownika"], [1, D]],
    "w wierszu: etykieta, pusta komórka, data": [["Data urodzenia", None, D]],
    "data z godziną": [["Lp.", "Data urodzenia"], [1, datetime.datetime(1985, 3, 12, 8, 30)]],
    "dwie daty obok siebie pod scalonym nagłówkiem": [["Data urodzenia", None], ["dziecka", "matki"], [datetime.date(2011, 1, 1), D]],
    "nagłówek w drugiej tabeli obok": [["Lp.", "Data umowy", "Data urodzenia"], [1, datetime.date(2020, 1, 1), D]],
}.items():  # fmt: skip
    if nazwa != "w wierszu: etykieta, pusta komórka, data":
        # Data tuż pod nagłówkiem mogłaby zostać znaleziona zwykłą regułą etykiety, a nie kolumny.
        wiersze = [
            *wiersze[:-1],
            *(_inne(wiersze[-1], rok) for rok in (2001, 2002, 2003)),
            wiersze[-1],
        ]
    PROBY.append(("A75", f"data: {nazwa}", arkusz(wiersze, *JAWNA)))
    PROBY.append(("A75", f"data, extract_text: {nazwa}", arkusz(wiersze, "1985-03-12", tekst=True)))

for nazwa, wiersze in {
    "bez nagłówka": [["x"], [KROTKI]],
    "jako liczba zmiennoprzecinkowa": [["PESEL"], [float(KROTKI)]],
    "jako tekst bez zera": [["PESEL"], [str(KROTKI)]],
    "jako tekst bez zera, z apostrofem": [["PESEL"], ["'" + str(KROTKI)]],
    "nagłówek zawinięty „Nr\nPESEL”": [["Nr\nPESEL"], [KROTKI]],
    "w wierszu, druga osoba w kolumnie C": [["PESEL", 2070803628, 2241056781]],
}.items():
    PROBY.append(("A75", f"PESEL {nazwa!r}", arkusz(wiersze, str(KROTKI), "2070803628")))

PROBY += [
    ("A75", "kontrola: zwykła tabela, data w piątym wierszu", arkusz([["Lp.", "Data urodzenia"], *([n, datetime.date(2000 + n, 1, 1)] for n in range(4)), [5, D]], *JAWNA)),
    ("A75", "PESEL po jednej cyfrze w komórce", lambda: "JAWNE cyfry w kratkach" if "5</v></c>" in arkusz_kopia([["PESEL", *map(int, PESEL)]]) and "PESEL_1" not in arkusz_kopia([["PESEL", *map(int, PESEL)]]) else "ok"),
    ("A75", "tekst z Excela zakończony _x000D_ (CRLF)", arkusz([["Dane"], [f"PESEL {PESEL}\r\nTel. 601234567\r\n"]], PESEL, "601234567")),
    ("A75", "sam numer zakończony _x000D_", arkusz([["Dane"], [PESEL + "\r\n"]], PESEL)),
]  # fmt: skip


def surowy(
    rows: str,
    *jawne: str,
    after: str = "",
    strings: str = "",
    tekst: bool = False,
    czas: float = 8,
    xl: Callable[[dict[str, bytes]], dict[str, bytes]] | None = None,
) -> Callable[[], str]:
    """Skoroszyt z arkuszem podanym jako XML; mierzy też czas i pamięć."""

    def sprawdz() -> str:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
        from tests.docs_files import workbook_of

        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder, "a.xlsx")
            workbook_of(source, rows, after=after, strings=strings)
            if xl is not None:
                with zipfile.ZipFile(source) as archive:
                    czesci = {n: archive.read(n) for n in archive.namelist()}
                with zipfile.ZipFile(source, "w", zipfile.ZIP_DEFLATED) as archive:
                    for name, data in xl(czesci).items():
                        archive.writestr(name, data)
            started = time.perf_counter()
            try:
                out = extract_text(source) if tekst else maskuj(source)
            except UnsupportedFileError as exc:
                out = f"odmowa {exc}"
            spent = time.perf_counter() - started
            if spent > czas:
                return f"BŁĄD {spent:.0f} s z pliku {source.stat().st_size // 1024} KB"
            if out.endswith("unreadable") and source.stat().st_size < 200_000 and czas < 20:
                return f"BŁĄD zabrakło pamięci (2,5 GB), plik {source.stat().st_size // 1024} KB"
            return ocena(out, *jawne)

    return sprawdz


def do_mediow(czesci: dict[str, bytes]) -> dict[str, bytes]:
    """Arkusz pod nazwą, której licznik nie czyta."""
    return {
        name.replace("xl/worksheets/sheet1.xml", "xl/media/arkusz.xml"): data.replace(
            b"worksheets/sheet1.xml", b"media/arkusz.xml"
        )
        for name, data in czesci.items()
    }


DLUGA = "+".join(["A1"] * 20_000)
PROBY += [
    ("A78", "scalenie całego arkusza w części xl/media/arkusz.xml", surowy('<row r="1"><c r="A1"><v>1</v></c></row>', after='<mergeCells><mergeCell ref="A1:XFD1048576"/></mergeCells>', xl=do_mediow)),
    ("A78", "cztery scalenia po 240 tys. komórek", surowy('<row r="1"><c r="A1"><v>1</v></c></row>', after='<mergeCells><mergeCell ref="A1:X10000"/><mergeCell ref="AA1:AX10000"/></mergeCells>')),
    ("A78", "formuła wspólna 60 KB w 20 tys. komórek", surowy(f'<row r="1"><c r="B1"><f t="shared" si="0" ref="B1:B20000">{DLUGA}</f></c></row>' + "".join(f'<row r="{n}"><c r="B{n}"><f t="shared" si="0"/></c></row>' for n in range(2, 20_001)))),
    ("A79", "napis wspólny z formatowaniem, 100 KB w 1000 komórek", surowy("".join(f'<row r="{n}"><c r="A{n}" t="s"><v>0</v></c></row>' for n in range(1, 1001)), strings="<si><r><t>" + "a " * 50_000 + "</t></r></si>")),
    ("A79", "to samo w extract_text", surowy("".join(f'<row r="{n}"><c r="A{n}" t="s"><v>0</v></c></row>' for n in range(1, 1001)), strings="<si><r><t>" + "a " * 50_000 + "</t></r></si>", tekst=True)),
    ("A84", "XLSX z połówką emoji zapisaną _xD83D_", surowy('<row r="1"><c r="A1" t="inlineStr"><is><t>ok _xD83D_ PESEL 50810112354</t></is></c></row>', PESEL)),
    ("A73", "PESEL zapisany _x0035_0810112354", surowy('<row r="1"><c r="A1" t="inlineStr"><is><t>_x0035_0810112354</t></is></c></row>', "0810112354")),
    ("A75", "komórka t=\"d\" z datą ISO pod nagłówkiem", surowy('<row r="1"><c r="A1" t="inlineStr"><is><t>Data urodzenia</t></is></c><c r="B1" t="inlineStr"><is><t>Imię</t></is></c></row><row r="2"><c r="A2" t="d"><v>1985-03-12</v></c><c r="B2" t="inlineStr"><is><t>x</t></is></c></row>', "1985-03-12", "31118")),
    ("A73", "tekst _x000D_ w komórce inlineStr", surowy(f'<row r="1"><c r="A1" t="inlineStr"><is><t>PESEL {PESEL}_x000D_\nTel. 601234567_x000D_</t></is></c></row>', PESEL, "601234567")),
]  # fmt: skip


def gridspan(xml: str) -> Callable[[], str]:
    def sprawdz() -> str:
        with tempfile.TemporaryDirectory() as folder:
            source = docx(Path(folder), f"<w:tbl><w:tr>{xml}</w:tr></w:tbl>")
            started = time.perf_counter()
            try:
                extract_text(source)
            except UnsupportedFileError:
                return "ok (odmowa)"
            spent = time.perf_counter() - started
            return f"ok ({spent:.1f} s)" if spent < 5 else f"BŁĄD {spent:.0f} s"

    return sprawdz


def ostrzezenia(komorki: str, tekst: bool) -> Callable[[], str]:
    def sprawdz() -> str:
        zapis = io.StringIO()
        logging.captureWarnings(True)
        root, uchwyt = logging.getLogger(), logging.StreamHandler(zapis)
        root.addHandler(uchwyt)
        try:
            with contextlib.redirect_stderr(zapis), contextlib.suppress(Exception):
                surowy(komorki, tekst=tekst)()
        finally:
            root.removeHandler(uchwyt)
            logging.captureWarnings(False)
        return ocena(zapis.getvalue(), PESEL)

    return sprawdz


for tekst in (False, True):
    PROBY.append(("A87", f"t=\"d\" z numerem zamiast daty, {'extract_text' if tekst else 'mask_file'}",
                  ostrzezenia(f'<row r="1"><c r="A1" t="d"><v>{PESEL}</v></c></row>', tekst)))  # fmt: skip


def z_formulami(wpisz: Callable[[Any], None], *jawne: str) -> Callable[[], str]:
    def sprawdz() -> str:
        from openpyxl import Workbook

        with tempfile.TemporaryDirectory() as folder:
            book = Workbook()
            wpisz(book)
            source = Path(folder, "a.xlsx")
            book.save(str(source))
            return ocena(maskuj(source), *jawne)

    return sprawdz


def _w(cell: str, value: Any) -> Callable[[Any], None]:
    return lambda book: book.active.__setitem__(cell, value)


def _tabela(book: Any) -> None:
    from openpyxl.worksheet.table import Table

    sheet = book.active
    sheet.append([f"PESEL {PESEL}", "Kwota"])
    sheet.append([1, 2])
    sheet["D1"] = f"=SUM(T[[#All],[PESEL {PESEL}]:[Kwota]])"
    sheet["D2"] = f"=T[[#This Row],[PESEL {PESEL}]]"
    sheet.add_table(Table(displayName="T", ref="A1:B2"))


PROBY += [
    ("A73", "numer sklejany w formule z dwóch napisów", z_formulami(_w("A1", '="PESEL 508101"&"12354"'), "508101")),
    ("A73", "numer z apostrofem i kropką w formule", z_formulami(_w("A1", f"=IF(B1={PESEL}.0,1,0)"), PESEL)),
    ("A73", "numer ujemny w formule", z_formulami(_w("A1", f"=-{PESEL}"), PESEL)),
    ("A73", "krótki PESEL w formule", z_formulami(_w("A1", f"=IF(B1={KROTKI},1,0)"), str(KROTKI))),
    ("A73", "numer w tablicy stałych {..;..}", z_formulami(_w("A1", f"=SUM({{1;{PESEL}}})"), PESEL)),
    ("A73", "numer w adresie HYPERLINK", z_formulami(_w("A1", f'=HYPERLINK("https://x.example/{PESEL}","x")'), PESEL)),
    ("A138", "kolumna w T[[#All],[..]:[..]] i T[[#This Row],[..]]", z_formulami(_tabela, PESEL)),
    ("A73", "format liczby ze znakami po ukośniku", z_formulami(lambda b: (b.active.__setitem__("A1", 1), setattr(b.active["A1"], "number_format", "".join("\\" + c for c in PESEL))), "".join("\\" + c for c in PESEL))),
]  # fmt: skip

# --- tekst, JSON, CSV ----------------------------------------------------------------------------


def plik(name: str, tresc: str, *jawne: str, poprawny_json: bool = False) -> Callable[[], str]:
    def sprawdz() -> str:
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder, name)
            source.write_text(tresc, encoding="utf-8", newline="")
            out = maskuj(source)
            if poprawny_json:
                try:
                    for wiersz in out.strip().splitlines() if "\n{" in out else [out]:
                        json.loads(wiersz)
                except ValueError as exc:
                    return f"BŁĄD niepoprawny JSON: {exc}: {out[:60]}"
            return ocena(out, *jawne)

    return sprawdz


PROBY += [
    ("A80", "JSON: kilka rekordów, jeden w wierszu", plik("a.json", f'{{"pesel": {PESEL}}}\n{{"pesel": {PESEL}}}\n', PESEL, poprawny_json=True)),
    ("A80", "JSON: liczba 50810112354.0", plik("a.json", f'{{"pesel": {PESEL}.0}}', PESEL, poprawny_json=True)),
    ("A80", "JSON: liczba ujemna i w tablicy", plik("a.json", f"[-{PESEL}, {PESEL}, 1e5]", PESEL, poprawny_json=True)),
    ("A80", "JSON: numer jako klucz", plik("a.json", f'{{"{PESEL}": 1}}', PESEL, poprawny_json=True)),
    ("A137", "CSV: PESEL bez zera pod nagłówkiem (znane)", plik("a.csv", f"PESEL,x\n{KROTKI},1\n", str(KROTKI))),
    ("A75", "CSV: nagłówek daty zawinięty w cudzysłowie", plik("a.csv", 'Lp.,"Data\nurodzenia"\n1,1985-03-12\n', "1985-03-12")),
    ("A75", "CSV: komórka z nowym wierszem przed datą", plik("a.csv", 'Adres,Data urodzenia\n"Lipowa 5\nRadom",1985-03-12\n', "1985-03-12")),
    ("A75", "CSV: jedna kolumna", plik("a.csv", "Data urodzenia\n2001-01-01\n1985-03-12\n", "1985-03-12")),
    ("A75", "CSV: pusty wiersz w środku", plik("a.csv", "Lp.,Data urodzenia\n1,1990-01-02\n\n2,1985-03-12\n", "1985-03-12")),
]  # fmt: skip

# --- DOCX ----------------------------------------------------------------------------------------

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def docx(
    folder: Path,
    body: str = "",
    czesci: dict[str, bytes] | None = None,
    zmiana: Callable[[str, bytes], bytes] | None = None,
    links: str = "",
    types: str = "",
) -> Path:
    from docx import Document

    pusty = io.BytesIO()
    Document().save(pusty)
    source = folder / "a.docx"
    with zipfile.ZipFile(pusty) as old, zipfile.ZipFile(source, "w", zipfile.ZIP_DEFLATED) as new:
        for name in old.namelist():
            data = old.read(name)
            if name == "word/document.xml":
                data = f'<w:document xmlns:w="{W}" xmlns:r="{R}"><w:body>{body}</w:body></w:document>'.encode()
            elif name == "word/_rels/document.xml.rels":
                data = data.replace(b"</Rel", links.encode() + b"</Rel")
            elif name == "[Content_Types].xml":
                data = data.replace(b"</Types>", types.encode() + b"</Types>")
            new.writestr(name, zmiana(name, data) if zmiana else data)
        for name, data in (czesci or {}).items():
            new.writestr(name, data)
    return source


def word(*jawne: str, **czego: Any) -> Callable[[], str]:
    def sprawdz() -> str:
        with tempfile.TemporaryDirectory() as folder:
            return ocena(maskuj(docx(Path(folder), **czego)), *jawne)

    return sprawdz


def encja(kodowanie: str) -> bytes:
    text = (
        f'<?xml version="1.0" encoding="{kodowanie}"?><!DOCTYPE w [<!ENTITY x "{PESEL}">]>'
        f'<w:hdr xmlns:w="{W}"><w:p><w:r><w:t>&x;</w:t></w:r></w:p></w:hdr>'
    )
    return text.encode(kodowanie)


def odczytane(kodowanie: str, name: str = "word/header9.xml") -> Callable[[], str]:
    """Nagłówek z encją: czy numer jest w kopii, w którymkolwiek kodowaniu."""

    def sprawdz() -> str:
        with tempfile.TemporaryDirectory() as folder:
            source = docx(
                Path(folder), czesci={name: encja(kodowanie)},
                links=f'<Relationship Id="rId90" Type="{R}/header" Target="{name.removeprefix("word/")}"/>',
                types=f'<Override PartName="/{name}" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>',
            )  # fmt: skip
            target = source.with_name("kopia.docx")
            try:
                mask_file(source, target, ANONYMIZER)
            except (UnsupportedFileError, MaskingUnavailableError) as exc:
                return f"ok (odmowa: {type(exc).__name__})"
            with zipfile.ZipFile(target) as archive:
                raw = b"".join(archive.read(n) for n in archive.namelist())
            jest = PESEL.encode() in raw or PESEL.encode(kodowanie) in raw
            return "JAWNE numer z encji w kopii" if jest else "ok"

    return sprawdz


PROBY += [
    ("A86", "encja w części UTF-16", odczytane("utf-16")),
    ("A86", "encja w części UTF-32", odczytane("utf-32")),
    ("A86", "encja w części cp1250", odczytane("windows-1250")),
    ("A86", "encja w części gb18030", odczytane("gb18030")),
    ("A86", "encja w nagłówku pod nazwą word/media/naglowek.xml", odczytane("utf-8", "word/media/naglowek.xml")),
]  # fmt: skip


def obraz(name: str) -> dict[str, Any]:
    return {
        "czesci": {name: b"\x89PNG\r\n\x1a\n" + b"0" * 20},
        "links": f'<Relationship Id="rId90" Type="{R}/image" Target="{name.removeprefix("word/")}"/>',
        "types": '<Default Extension="png" ContentType="image/png"/>',
    }


def pole(xml: str) -> str:
    return f"<w:p><w:r>{xml}</w:r></w:p>"


CYFRY = "".join(f"<w:tc><w:p><w:r><w:t>{c}</w:t></w:r></w:p></w:tc>" for c in PESEL)
CUSTOM = '<osoba xmlns="urn:x"><nazwisko>Wichrowska</nazwisko><dataUrodzenia>1985-03-12</dataUrodzenia></osoba>'
PROBY += [
    ("A72", "numer w nazwie pliku obrazu", word(PESEL, **obraz(f"word/media/skan_{PESEL}.png"))),
    ("A72", "nazwisko w nazwie pliku obrazu", word("Kowalski", **obraz("word/media/Jan Kowalski.png"))),
    ("A72", "numer podzielony miękkim myślnikiem Worda", word("508101", body="<w:p><w:r><w:t>PESEL 508101</w:t><w:softHyphen/><w:t>12354</w:t></w:r></w:p>")),
    ("A72", "numer w stylu akapitu, z odstępami", word("508101 12354", body='<w:p><w:pPr><w:pStyle w:val="PESEL 508101 12354"/></w:pPr></w:p>')),
    ("A72", "nazwisko w nazwie czcionki", word("Kowalski", body='<w:p><w:r><w:rPr><w:rFonts w:ascii="Jan Kowalski"/></w:rPr><w:t>x</w:t></w:r></w:p>')),
    ("A72", "tekst w ruby (furigana)", word(PESEL, body=pole(f"<w:ruby><w:rt><w:r><w:t>PESEL {PESEL}</w:t></w:r></w:rt></w:ruby>"))),
    ("A72", "data i nazwisko w customXml, znaczenie w nazwie znacznika", word("1985-03-12", "Wichrowska", czesci={"customXml/item5.xml": CUSTOM.encode()}, types='<Override PartName="/customXml/item5.xml" ContentType="application/xml"/>')),
    ("A72", "PESEL po jednej cyfrze w kratkach tabeli", lambda: "JAWNE cyfry w kratkach" if re.sub(r"<[^>]+>|\s", "", word_tekst(f"<w:tbl><w:tr>{CYFRY}</w:tr></w:tbl>")).find(PESEL) >= 0 else "ok"),
    ("A78", "DOCX: gridBefore 10^9", gridspan('<w:trPr><w:gridBefore w:val="1000000000"/></w:trPr><w:tc><w:p/></w:tc>')),
    ("A78", "DOCX: gridSpan w zapisie 1e9 i ze znakiem +", gridspan('<w:tc><w:tcPr><w:gridSpan w:val="+1000000000"/></w:tcPr><w:p/></w:tc>')),
]  # fmt: skip


def word_tekst(body: str) -> str:
    with tempfile.TemporaryDirectory() as folder:
        source = docx(Path(folder), body)
        target = source.with_name("kopia.docx")
        mask_file(source, target, ANONYMIZER)
        with zipfile.ZipFile(target) as archive:
            return archive.read("word/document.xml").decode()


def xlsm(czesc: str, typ: str) -> Callable[[], str]:
    def sprawdz() -> str:
        from openpyxl import Workbook

        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder, "a.xlsm")
            Workbook().save(str(source))
            with zipfile.ZipFile(source, "a") as archive:
                archive.writestr(czesc, f"<a>PESEL {PESEL}</a>")
            return ocena(maskuj(source), PESEL)

    return sprawdz


PROBY += [
    ("A74", czesc, xlsm(czesc, ""))
    for czesc in ("xl/vbaProjectSignature.bin", "userCustomization/customUI.xml", "xl/macrosheets/sheet1.xml",
                  "xl/dialogsheets/sheet1.xml", "XL/VBAPROJECT.BIN", "docMetadata/LabelInfo.xml", "xl/persons/person.xml")
]  # fmt: skip

# --- RAG i Haystack ------------------------------------------------------------------------------

NOTKA = (
    "Notatka ze spotkania w biurze. Klient podał numer PESEL 50810112354 i prosi o kontakt telefoniczny pod "
    "601 234 567 w godzinach pracy. Umowę podpisze Jan Kowalski, a kopię odbierze Anna Nowak w piątek rano. "
) * 2


def kawalki(ciecie: Callable[[str], list[str]], *jawne: str) -> Callable[[], str]:
    def sprawdz() -> str:
        from polanon import InMemoryMappingStore, Pseudonyms

        masker = Anonymizer(default_guards(with_ner=False), pseudonyms=Pseudonyms(bytes(range(32))))
        zle = []
        for n in range(45, 75):
            texts = ciecie_co(ciecie, n)
            out = masker.index_chunks(texts, InMemoryMappingStore()).texts
            reszta = " ".join(re.sub(r"<[^>]*>", " ", one) for one in out)
            zle += list(re.findall(r"\d{4,}", reszta))
        return f"JAWNE {len(zle)} kawałków w 30 podziałach: {zle[:5]}" if zle else "ok"

    return sprawdz


def ciecie_co(ciecie: Any, n: int) -> list[str]:
    return [one for one in ciecie(NOTKA, n) if one]


PROBY += [
    ("A83", "ustępy z obciętymi spacjami na brzegach", kawalki(lambda t, n: [t[i : i + n].strip() for i in range(0, len(t), n)])),
    ("A83", "ustępy w odwrotnej kolejności", kawalki(lambda t, n: [t[i : i + n] for i in range(0, len(t), n)][::-1])),
    ("A83", "zakładka 20 znaków, spacje obcięte", kawalki(lambda t, n: [t[i : i + n].strip() for i in range(0, len(t), n - 20)])),
    ("A83", "ustępy krótsze niż 40 znaków", kawalki(lambda t, n: [t[i : i + n - 40] for i in range(0, len(t), n - 40)] if n > 59 else [])),
]  # fmt: skip


def _klucz() -> Any:
    from haystack.utils import Secret

    return Secret.from_token(bytes(range(32)).hex())


def haystack(meta: dict[str, Any], *jawne: str) -> Callable[[], str]:
    def sprawdz() -> str:
        from haystack import Document

        from polanon import InMemoryMappingStore
        from polanon.integrations import haystack as modul

        masker = modul.PolanonDocumentMasker(InMemoryMappingStore(), key=_klucz())
        out = masker.run(documents=[Document(content="Notatka.", meta=meta)])["documents"][0]
        return ocena(str(out.meta), *jawne)

    return sprawdz


def _numpy() -> Any:
    import numpy

    return numpy


PROBY += [
    ("A82", "PESEL bez zera jako tekst", haystack({"pesel": str(KROTKI)}, str(KROTKI))),
    ("A82", "PESEL jako Decimal", haystack({"pesel": Decimal(PESEL)}, PESEL)),
    ("A82", "PESEL jako numpy.int64 (z pandas)", lambda: haystack({"pesel": _numpy().int64(PESEL)}, PESEL)()),
    ("A82", "PESEL jako bajty", haystack({"pesel": PESEL.encode()}, PESEL)),
    ("A82", "nazwisko_klienta, surname, lastName", haystack({"nazwisko_klienta": "Wichrowska", "surname": "Bielecka", "lastName": "Zawadzka"}, "Wichrowska", "Bielecka", "Zawadzka")),
    ("A82", "klient: {nazwisko, ur}", haystack({"klient": {"nazwisko": "Wichrowska", "data_ur": "1985-03-12"}}, "Wichrowska", "1985-03-12")),
    ("A82", "lista klientów z datą date", haystack({"klienci": [{"urodzony": D}]}, "1985")),
    ("A82", "data_urodzenia jako ISO z godziną", haystack({"data_urodzenia": "1985-03-12T00:00:00"}, "1985-03-12")),
    ("A82", "nazwisko w polu „Nazwisko i imię”", haystack({"Nazwisko i imię": "Wichrowska Zofia"}, "Wichrowska")),
]  # fmt: skip


@proba("A85", "trzy dokumenty jednakowe po masce, dwie kolejności")
def trzy() -> str:
    from haystack import Document

    from polanon import InMemoryMappingStore
    from polanon.integrations import haystack as modul

    teksty = ["Umowa Jana Kowalskiego.", "Umowa Janem Kowalskim.", "Umowa Janowi Kowalskiemu."]
    wyniki = []
    for kolejnosc in (teksty, teksty[::-1]):
        masker = modul.PolanonDocumentMasker(InMemoryMappingStore(), key=_klucz())
        docs = masker.run(documents=[Document(content=t) for t in kolejnosc])["documents"]
        wyniki.append({d.id for d in docs})
    return (
        "ok"
        if len(wyniki[0]) == 3 and wyniki[0] == wyniki[1]
        else f"BŁĄD {[len(w) for w in wyniki]}"
    )


#: Próby, które z założenia zajmują dużo pamięci: idą pojedynczo, po wszystkich innych.
CIEZKIE = {"A78", "A79"}
LIMIT_S = 10


def _w_procesie(index: int) -> str:
    """Jedna próba w procesie, który po niej ginie: bomba nie psuje wyniku następnych."""
    resource.setrlimit(resource.RLIMIT_AS, (int(2.5 * 2**30),) * 2)

    def za_dlugo(*_: Any) -> None:
        raise TimeoutError(f"ponad {LIMIT_S} s")

    signal.signal(signal.SIGALRM, za_dlugo)
    signal.alarm(LIMIT_S)
    try:
        return PROBY[index][2]()
    except (Exception, MemoryError) as exc:
        return f"BŁĄD {type(exc).__name__}: {str(exc)[:100]}"
    finally:
        signal.alarm(0)


def main() -> int:
    chosen = set(sys.argv[1:])
    if chosen & {"lekkie", "ciezkie"}:
        chosen = {n for n, _, _ in PROBY if (n in CIEZKIE) == ("ciezkie" in chosen)}
    print(f"Badany kod: {polanon.__file__}")
    wybrane = [i for i, (numer, _, _) in enumerate(PROBY) if not chosen or numer in chosen]
    fork = multiprocessing.get_context("fork")
    wyniki: dict[int, str] = {}
    for procesy, czesc in (
        (4, [i for i in wybrane if PROBY[i][0] not in CIEZKIE]),
        (1, [i for i in wybrane if PROBY[i][0] in CIEZKIE]),
    ):
        with fork.Pool(procesy, maxtasksperchild=1) as pool:
            wyniki.update(zip(czesc, pool.map(_w_procesie, czesc, chunksize=1), strict=True))
    for i in wybrane:
        print(f"{PROBY[i][0]:<5} {PROBY[i][1]!s:<66} {wyniki[i][:170]}")
    zle = sum(not wynik.startswith("ok") for wynik in wyniki.values())
    print(f"\nPrób: {len(wybrane)}, z innym wynikiem niż ok: {zle}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
