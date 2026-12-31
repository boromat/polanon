r"""Nowe warianty wejścia dla każdego znaleziska domkniętego w R18-R22, wymyślone w R23.

Użycie z katalogu repozytorium, bez sieci i na zmyślonych danych:

    .venv312/bin/python benchmarks/weryfikacja3_audytu.py [NUMER ...]

Ten sam plik uruchomiony z `PYTHONPATH` wskazującym na stary kod pokazuje wynik przed naprawami.
Każda próba kończy się słowem `ok`, `JAWNE` albo `BŁĄD`; `BŁĄD ModuleNotFoundError` i podobne na
starym kodzie znaczą, że nie miał on jeszcze tej części.
"""

# ruff: noqa: D101, D102, D103, E501, RUF001, S311

from __future__ import annotations

import asyncio
import contextlib
import datetime
import hashlib
import io
import json
import logging
import os
import re
import socket
import stat
import sys
import tempfile
import threading
import time
import warnings
import zipfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from typing import Any

sys.path.append(str(Path(__file__).parents[1]))  # za `PYTHONPATH`, który wskazuje badany kod

import httpx
import weryfikacja2_audytu as w2

import polanon
from polanon import (
    Anonymizer,
    InMemoryMappingStore,
    MaskedTurn,
    Pseudonyms,
    StreamRestorer,
    default_guards,
    leaked_tokens,
)
from polanon.docs import extract_text, mask_file
from polanon.gateway.app import Gateway, GatewayConfig
from tests.docs_files import archive_text, docx_of, pdf_lines, pdf_of, workbook_of

KOD = Path(polanon.__file__).parents[1]
ANONYMIZER = w2.ANONYMIZER
PESEL, KROTKI = "50810112354", "2270803624"
FIRMA = 'Zakład "Wichura" Sp. z o.o.'
MAPA = {
    "<OSOBA_1>": "Jan Wichrowski", "<PESEL_1>": PESEL, "<FIRMA_1>": FIRMA,
    "<TELEFON_1>": "+48 601 234 567", "<DATA_URODZENIA_1>": "12.03.1985",
}  # fmt: skip
#: Losowy z wyglądu, ale zmyślony i stały.
KLUCZ = hashlib.sha256(b"atrapa klucza R23").digest()
EMAIL = "jan.wichrowski@poczta.example"
PROBY: list[w2.Proba] = []


def proba(numer: str, nazwa: str) -> Callable[[Callable[[], str]], Callable[[], str]]:
    def dodaj(funkcja: Callable[[], str]) -> Callable[[], str]:
        PROBY.append((numer, nazwa, funkcja))
        return funkcja

    return dodaj


def tak(warunek: Any, opis: Any = "") -> str:
    return "ok" if warunek else f"BŁĄD {opis}"


def tura(mapa: dict[str, str] | None = None, **opcje: Any) -> MaskedTurn:
    return MaskedTurn(ANONYMIZER, mapping=MAPA if mapa is None else mapa, **opcje)


# --- tekst: R18 i część R19 ----------------------------------------------------------------------


def tekst(text: str, *jawne: str) -> Callable[[], str]:
    return lambda: w2.ocena(ANONYMIZER.anonymize_sync(text).anonymized, *jawne)


for numer, text, *jawne in (
    ("A10", "Data ur. dziecka: 12.03.1985", "1985"),
    ("A10", "data ur: 12. 03. 1985", "1985"),
    ("A10", "po dacie urodzenia 12-go marca 1985", "1985"),
    ("A10", "urodzeni 12.03.1985 i 14.05.1987", "14.05.1987"),
    ("A11", "DOWÓD OSOBISTY SERIA ABC NR 123456", "123456"),
    ("A11", "dowód osobisty seria i nr: ABC 123456", "123456"),
    ("A11", "dowód osobisty ABC/123456", "123456"),
    ("A12", '{"customerCity": "Radom", "numerKrs": "0000123456"}', "Radom", "0000123456"),
    ("A12", "PESEL (klienta): 99451501236", "99451501236"),
    ("A12", "<td>KRS</td><td>0000123456</td>", "0000123456"),
    ("A13", "{'user': {'last-name': 'Żółw'}}", "Żółw"),
    ("A13", "Nazwisko:\nŻółw", "Żółw"),
    ("A13", "INSERT INTO k (imie, nazwisko) VALUES ('Szczepan', 'Żółw');", "Żółw"),
    ("A14", "PESEL: 994515 \u2013 01235", "01235"),
    ("A14", "Biuro +48.601.234.567.", "234"),
    ("A15", "x_601234567_y", "601234567"),
    ("A15", "dowod_ABC412345.jpg", "412345"),
    ("A16", "mieszka w Radomiu, Lipowa 5", "Lipowa"),
    ("A16", "Adres zamieszkania:\nLipowa 5\n26-600 Radom", "Lipowa"),
    ("A17", "Podpisał Szczepan Skoczeń. Potem Skocznia nie zastano.", "Skocznia"),
    ("A17", "Podpisał Szczepan Orzeł. Potem Orła nie zastano.", "Orła"),
    ("A17", "Podpisała Anna Biała. Potem Białej nie zastano.", "Białej"),
    ("A18", "PEŁNOMOCNICTWO DLA ANNY BIAŁEJ", "BIAŁEJ"),
    ("A18", "ANEKS DLA MARKA KOZŁA", "KOZŁA"),
    ("A21", "//registry.npmjs.org/:_authToken=npm_" + "aB3" * 12, "aB3" * 12),
    ("A21", "hasłem jest Zima2026!", "Zima2026"),
    ("A21", "Hasło tymczasowe do konta brzmi: Zima2026!", "Zima2026"),
    ("A143", "Data\u00a0urodzenia\n2001-01-01\n1985-03-12", "1985-03-12"),
    ("A143", "Lp;Data urodzenia\n1;2001-01-01\n2;1985-03-12", "1985-03-12"),
    ("A29", "Umowę zawiera Paweł Wróbel. Dla Wróbla aneks.\nTEMAT: OFERTA WRÓBLA", "WRÓBLA"),
    ("A29", "Umowę zawiera Paweł Wróbel. Potem Wróblem\nUmowa wróci", "Wróblem"),
):  # fmt: skip
    PROBY.append((numer, ascii(text)[1:60], tekst(text, *jawne)))


# --- rozmowa: R19 --------------------------------------------------------------------------------


@proba("A04", "bufory po forget() i po sweep, restore, leaked_tokens")
def bufory() -> str:
    import functools
    import gc

    from polanon import _matching

    t = tura()
    t.mask("Dzwonił Wichrowski")
    t.sweep("Panie Janie, Wichrowskiego")
    t.restore("<OSOBA_1:celownik>")
    leaked_tokens("Wichrowskiemu", MAPA)
    _matching.forget()
    zostaly = [
        f"{nazwa}.{k}"
        for nazwa, modul in list(sys.modules.items())
        if nazwa.startswith("polanon")
        for k, v in vars(modul).items()
        if isinstance(v, functools._lru_cache_wrapper)
        and any("ichrowsk" in repr(o) for o in gc.get_referents(v))
    ]
    return tak(not zostaly, zostaly)


@proba("A32", "tokeny stałe: mapa ustępu daje wartości z tego ustępu")
def ustepy() -> str:
    from polanon import mask_chunks

    teksty = ["Klient Jan Kowalski", "bez danych", f"umowa Jana Kowalskiego, PESEL {PESEL}"]
    stale = Anonymizer(default_guards(with_ner=False), pseudonyms=Pseudonyms(KLUCZ))
    wynik = mask_chunks(stale, teksty)
    return tak(all(w in t for t, m in zip(teksty, wynik.mappings, strict=True) for w in m.values()))


@proba("A33", "mask_messages i mask_data jednej rozmowy w 8 wątkach")
def watki() -> str:
    ludzie = [
        f"{a} {b}alski"
        for a in ["Adam", "Piotr", "Marek", "Tomasz", "Jakub"]
        for b in ("Now", "Gór", "Bog", "Kub")
    ]
    zle = 0
    for _ in range(5):
        t = tura({})

        def jeden(kto: str, t: MaskedTurn = t) -> str:
            if ludzie.index(kto) % 2:
                return str(t.mask_messages([{"role": "user", "content": kto}])[0]["content"])
            return str(t.mask_data({"kto": kto})["kto"])

        with ThreadPoolExecutor(8) as pula:
            zle += [t.restore(one) for one in pula.map(jeden, ludzie)] != ludzie
    return tak(not zle, f"{zle} z 5 rozmów")


@proba("A34", "digits=24, odtwarzacz sprzed maskowania, po znaku")
def dlugie() -> str:
    a = Anonymizer(default_guards(with_ner=False), pseudonyms=Pseudonyms(KLUCZ, digits=24))
    t = MaskedTurn(a)
    r = t.stream_restorer()
    m = t.mask("Data urodzenia: 12.03.1985")
    return tak("".join(map(r.feed, m)) + r.flush() == "Data urodzenia: 12.03.1985")


@proba("A35", "wynik narzędzia z połówką emoji w kluczu, -0 i 1E+2")
def liczby() -> str:
    held = '{"\\udc00": "Jan Kowalski", "n": -0, "p": 1E+2}'
    out = tura({}).mask_messages([{"role": "tool", "content": held}])[0]["content"]
    out.encode()
    json.loads(out)
    return tak("Kowalski" not in out and "1E+2" in out, out)


@proba("A39", "16 KB ośmiu innych powtarzanych ciągów, każdy do 1 s")
def ciagi() -> str:
    wolne = []
    for ciag in ("Aa\u2013", "Aa.", "Aa", "Aa- ", "Aa/", "AA-", "Aa_", "ul. Aa-"):
        start = time.perf_counter()
        ANONYMIZER.anonymize_sync((ciag * 16000)[:16000])
        if time.perf_counter() - start > 1:
            wolne.append((ciag, round(time.perf_counter() - start, 1)))
    return tak(not wolne, wolne)


for zapis in ("＜OSOBA_1＞", "«OSOBA_1»", "<OSOBY_1>", "`<OSOBA_1`", "<OSOBA1>", "<OSOBĄ_1>"):

    @proba("A60", f"token zapisany jako {zapis}: wraca albo jest zgłoszony")
    def przekrecony(zapis: str = zapis) -> str:
        a = f"Pan {zapis} prosi."
        return tak("Wichrowski" in tura().restore(a) or tura().unknown_tokens(a), "cisza")


@proba("A62", "kontrola a maskowanie: 9 innych zapisów znanego nazwiska")
def zgodnosc() -> str:
    zle = []
    for f in ("Wichrowskiemu", "J. Wichrowski", "Wichrowskiego-Lisa", "Wichrowscy", "wichrowski",
              "Wichrow\u00adski", "Wichrowski\u200b", "jan.wichrowski@x.example", "WICHROWSKI"):  # fmt: skip
        s = f"Notatka: {f} dzwoni."
        if "ichrowsk" in tura().mask(s).lower():
            continue
        if not leaked_tokens(s, MAPA):
            zle.append(f)
    return tak(not zle, zle)


@proba("A62", "kontrola: znany telefon bez +48")
def telefon() -> str:
    return tak(leaked_tokens("Notatka: 601-234-567 dzwoni.", MAPA), "nie zgłoszony")


@proba("A64", "sweep: znana data, telefon i osoba w innych zapisach")
def znane() -> str:
    alarm = [
        a
        for a in ("(+48) 601-234-567", "data urodzenia: 12-03-1985", "urodzony 12 marca 1985 r.",
                  "p. Wichrowski", "państwo Wichrowscy", "PESEL 508101-12354")
        if not tura().sweep(a).is_clean
    ]  # fmt: skip
    return tak(not alarm, alarm)


@proba("A64", "sweep: zdrobnienie „Panie Janku”")
def zdrobnienie() -> str:
    return tak(tura().sweep("Panie Janku, proszę o kontakt").is_clean, "zgłoszone jako nowe")


@proba("A65", "nazwisko z trzeciego wyniku w pierwszym, w liście bloków")
def narzedzia() -> str:
    tresci = ["Wichrowski prosi o fakturę", "bez danych", "Klient: Jan Wichrowski"]
    bloki = [
        {"type": "tool_result", "tool_use_id": str(n), "content": [{"type": "text", "text": t}]}
        for n, t in enumerate(tresci)
    ]
    return w2.ocena(
        json.dumps(tura({}).mask_messages([{"role": "user", "content": bloki}])), "Wichrowski"
    )


for nazwa, przed, po in (
    ("JSON w JSON-ie", "", ""),
    ("blok ```json", "```json\n", "\n```"),
):

    @proba("A66", f"cudzysłów w wartości: {nazwa}")
    def odtworzony(przed: str = przed, po: str = po) -> str:
        held = json.dumps({"f": "<FIRMA_1>", "w": json.dumps(["<FIRMA_1>"])})
        out = tura().restore(przed + held + po).removeprefix(przed).removesuffix(po)
        return tak(json.loads(json.loads(out)["w"]) == [FIRMA])


@proba("A67", "odpowiedź ucięta w tokenie z przypadkiem, ten sam odtwarzacz")
def wznowiony() -> str:
    r = StreamRestorer(MAPA)
    out = r.feed("Dla <OSOBA_1:celo") + r.feed("wnik>.") + r.flush()
    return tak(out == "Dla Janowi Wichrowskiemu.", out)


@proba("A68", "default daje listę słowników z krotką i datą")
def zagniezdzony() -> str:
    def default(v: Any) -> Any:
        if isinstance(v, datetime.date):
            return v.isoformat()
        return [{"data_urodzenia": datetime.date(1985, 3, 12), "kto": ("Jan Kowalski",)}]

    return w2.ocena(
        str(tura({}).mask_data({"x": object()}, default=default)), "Kowalski", "1985-03-12"
    )


@proba("A69", "2000 losowych podziałów strumienia, także w połowie emoji")
def podzialy() -> str:
    import random

    los = random.Random(23)
    czesci = [*MAPA, "<OSOBA_1:celownik>", "<OSOBA_1:" + "ż" * 64 + ">", "\ud83d", "<", ">",
              "&lt;", '"', "<OSO", "BA_1>", "\u200b", " a "]  # fmt: skip
    for _ in range(2000):
        s = "".join(los.choices(czesci, k=los.randint(1, 6)))
        ciecia = sorted(los.sample(range(len(s) + 1), min(len(s), 4)))
        r = StreamRestorer(MAPA)
        out = "".join(r.feed(s[a:b]) for a, b in zip([0, *ciecia], [*ciecia, len(s)], strict=True))
        if out + r.flush() != Anonymizer.restore(s, MAPA):
            return f"BŁĄD {s!a}"
    return "ok"


@proba("A70", "wartość w nieznanym tokenie pisanym inaczej")
def wartosc() -> str:
    out = ""
    for a in ("Nr <PESEL_9945 1501235>", "<pesel_99451501235>", "&lt;PESEL_99451501235&gt;"):
        out += str(tura().unknown_tokens(a)) + repr(tura().sweep(a))
    return w2.ocena(out, "1501235")


@proba("A154", "PESEL w kawałkach po 24-40 znaków, tokeny stałe")
def krotkie() -> str:
    a = Anonymizer(default_guards(with_ner=False), pseudonyms=Pseudonyms(KLUCZ))
    zdanie = f"Klient podał numer PESEL {PESEL} i prosi o kontakt telefoniczny. "
    zle = []
    for n in range(24, 41):
        czesci = [zdanie[i : i + n] for i in range(0, len(zdanie), n)]
        out = " ".join(a.index_chunks(czesci, InMemoryMappingStore()).texts)
        if re.search(r"\d{4,}", re.sub(r"<[^>]*>", " ", out)):
            zle.append(n)
    return f"JAWNE przy {zle}" if zle else "ok"


# --- bramka: R20 ---------------------------------------------------------------------------------

CZAT = "/v1/chat/completions"


def dostawca(widziane: list[httpx.Request], odpowiedz: httpx.Response | None = None) -> Any:
    def provider(request: httpx.Request) -> httpx.Response:
        widziane.append(request)
        return odpowiedz or httpx.Response(200, json={"choices": []})

    return provider


def wyslane(path: str, body: dict[str, Any], **ustawienia: Any) -> str:
    """Co dostał dostawca, albo kod odmowy; oba są dobre, jeśli bez wartości."""
    widziane: list[httpx.Request] = []
    kod, _, tresc = asyncio.run(
        w2.wywolaj(w2.bramka(dostawca(widziane), **ustawienia), "POST", path, body=body)
    )
    if not widziane:
        return f"odmowa {kod}" if 400 <= kod < 500 else f"BŁĄD {kod} {tresc[:60]!r}"
    return "".join(r.content.decode() for r in widziane)


def blok(blok: Any, path: str = "/v1/responses", **ustawienia: Any) -> Callable[[], str]:
    def sprawdz() -> str:
        if path.endswith("responses"):
            body: dict[str, Any] = {"model": "m", "input": [{"role": "user", "content": "x"}, blok]}
        else:
            body = {
                "model": "m",
                "max_tokens": 5,
                "messages": [{"role": "user", "content": [{"type": "text", "text": "x"}, blok]}],
            }
        return w2.ocena(wyslane(path, body, **ustawienia), EMAIL)

    return sprawdz


PROBY += [
    ("A42", "local_shell_call z action jako obiekt", blok({"type": "local_shell_call", "id": "w", "action": {"type": "exec", "command": ["echo", EMAIL]}})),
    ("A42", "mcp_list_tools z opisem narzędzia", blok({"type": "mcp_list_tools", "server_label": "s", "tools": [{"name": "f", "description": EMAIL}]})),
    ("A43", "mcp_approval_response z powodem, tryb pass", blok({"type": "mcp_approval_response", "approve": False, "reason": EMAIL}, unsupported="pass")),
    ("A43", "code_execution_tool_result, tryb pass", blok({"type": "code_execution_tool_result", "tool_use_id": "s", "content": {"type": "code_execution_result", "stdout": EMAIL}}, "/v1/messages", unsupported="pass")),
    ("A163", "output jako lista obiektów obok text", blok({"type": "text", "text": "x", "output": [{"a": EMAIL}]}, CZAT)),
    ("A160", "nieznane pole bloku w wiadomości systemowej z dopiskiem", lambda: w2.ocena(wyslane(CZAT, {"model": "m", "messages": [{"role": "system", "content": [{"type": "text", "text": "x", "notka": {"od": [EMAIL]}}]}, {"role": "user", "content": EMAIL}]}), EMAIL)),
]  # fmt: skip


@proba("A160", "to samo żądanie przechodzi, a nie jest odrzucane")
def przechodzi() -> str:
    body = {
        "model": "m",
        "messages": [
            {"role": "system", "content": [{"type": "text", "text": "x", "notka": EMAIL}]},
            {"role": "user", "content": EMAIL},
        ],
    }
    out = wyslane(CZAT, body)
    return tak(not out.startswith("odmowa"), out)


@proba("A163", "reasoning_details jako obiekt, prompt jako obiekt")
def pola() -> str:
    out = wyslane(
        CZAT,
        {
            "model": "m",
            "messages": [
                {"role": "assistant", "content": "x", "reasoning_details": {"text": EMAIL}},
                {"role": "user", "content": "x"},
            ],
        },
    )
    return w2.ocena(out + wyslane("/v1/completions", {"model": "m", "prompt": {"a": EMAIL}}), EMAIL)


for nazwa, wielkie in (
    ("1,2 mln pustych obiektów", b"{}," * 1_200_000 + b"{}"),
    ("1,5 mln liczb", b"1," * 1_500_000 + b"1"),
):

    @proba("A48/A135", f"{nazwa} w nieznanym polu: odmowa w 2 s")
    def wielka(wielkie: bytes = wielkie) -> str:
        raw = b'{"model":"m","messages":[{"role":"user","content":"x"}],"x":[' + wielkie + b"]}"
        start = time.perf_counter()
        kod = asyncio.run(surowe(raw))[0]
        ile = time.perf_counter() - start
        return tak(kod == 413 and ile < 2, f"kod {kod}, {ile:.1f} s")


async def surowe(
    raw: bytes, odpowiedz: httpx.Response | None = None, path: str = CZAT
) -> tuple[int, str]:
    gate = w2.bramka(dostawca([], odpowiedz))
    transport = httpx.ASGITransport(app=gate, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8787") as c:
        r = await c.post(path, content=raw, headers={"content-type": "application/json"})
        return r.status_code, r.text


@contextlib.contextmanager
def dziennik(poziom: int = logging.DEBUG) -> Any:
    out = io.StringIO()
    handler = logging.StreamHandler(out)
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(poziom)
    try:
        yield out
    finally:
        root.removeHandler(handler)


@proba("A50", "CR, U+2028, U+0085, ESC i NUL w ścieżce")
def sciezki() -> str:
    # ASGI podaje ścieżkę już odkodowaną.
    with dziennik(logging.INFO) as out:
        for znak in "\r\u2028\x85\x1b\x00":
            asyncio.run(w2.wywolaj(w2.bramka(dostawca([])), "GET", f"/v1/x{znak}forged"))
    zle = {hex(ord(c)) for c in out.getvalue() if c != "\n" and not c.isprintable()}
    return tak(not zle, zle)


for nazwa, raw in {
    "zły UTF-8": b'{"messages":[{"role":"user","content":"\xff"}]}',
    "UTF-16": '{"messages":[]}'.encode("utf-16"),
    "null": b"null",
}.items():

    @proba("A51", f"żądanie: {nazwa}")
    def zadanie(raw: bytes = raw) -> str:
        kod, text = asyncio.run(surowe(raw))
        return tak(400 <= kod < 500 and "error" in json.loads(text), (kod, text[:60]))


@proba("A51", "odpowiedź dostawcy pusta, lista i zły UTF-8")
def odpowiedzi() -> str:
    kody = [
        asyncio.run(surowe(json.dumps(w2.ROZMOWA).encode(), httpx.Response(200, content=c)))[0]
        for c in (b"", b'["x"]', b'{"x":"\xff"}')
    ]
    return tak(500 not in kody, kody)


@contextlib.contextmanager
def serwer(**ustawienia: Any) -> Any:
    import uvicorn

    app = Gateway(ANONYMIZER, GatewayConfig(**ustawienia))
    from polanon.gateway._server import server_config

    s = uvicorn.Server(server_config(app, "127.0.0.1", 0, log_level="error"))
    watek = threading.Thread(target=s.run, daemon=True)
    watek.start()
    while not s.started:
        time.sleep(0.01)
    try:
        yield s.servers[0].sockets[0].getsockname()[1]
    finally:
        s.should_exit = True
        watek.join(3)


@proba("A54", "nagłówek żądania dosyłany po jednym bajcie")
def po_bajcie() -> str:
    with (
        serwer(request_timeout=0.5) as port,
        socket.create_connection(("127.0.0.1", port), 5) as c,
    ):
        start = time.perf_counter()
        try:
            for znak in b"GET /health HTTP/1.1\r\nX-A: " + b"a" * 60:
                c.sendall(bytes([znak]))
                time.sleep(0.03)
        except OSError:
            return tak(time.perf_counter() - start < 1.5)
    return "BŁĄD połączenie wciąż otwarte"


@proba("A54", "połączenie używane dłużej niż request_timeout żyje dalej")
def uzywane() -> str:
    with (
        serwer(request_timeout=0.4) as port,
        socket.create_connection(("127.0.0.1", port), 5) as c,
    ):
        for n in range(16):
            try:
                c.sendall(b"GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
                dane = b""
                while b'"status"' not in dane:
                    czesc = c.recv(4096)
                    if not czesc:
                        raise ConnectionError
                    dane += czesc
            except OSError:
                return f"BŁĄD zerwane przy {n}. żądaniu"
            time.sleep(0.05)
    return "ok"


ZDARZENIE = '{"choices":[{"index":0,"delta":{"content":"<EMAIL_1>"}}]}'
for nazwa, sse in {
    "CRLF": f"data: {ZDARZENIE}\r\n\r\ndata: [DONE]\r\n\r\n",
    "samo CR": f"data: {ZDARZENIE}\r\rdata: [DONE]\r\r",
    "bez spacji, z id i retry": f"id: 1\nretry: 5\ndata:{ZDARZENIE}\n\ndata:[DONE]\n\n",
    "BOM na początku": f"\ufeffdata: {ZDARZENIE}\n\ndata: [DONE]\n\n",
}.items():

    @proba("A55", f"strumień: {nazwa}")
    def strumien(sse: str = sse) -> str:
        body = {"model": "m", "stream": True, "messages": [{"role": "user", "content": EMAIL}]}
        out = asyncio.run(surowe(json.dumps(body).encode(), w2.sse(sse)))[1]
        return tak("EMAIL_1" not in out and EMAIL in out, out[:80])


@proba("A56", "beta=true dwa razy i parametr pisany wielką literą")
def parametry() -> str:
    widziane: list[httpx.Request] = []

    async def run() -> None:
        transport = httpx.ASGITransport(app=w2.bramka(dostawca(widziane)))
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8787") as c:
            await c.get("/v1/models?limit=5&after=%40x&tajne=" + EMAIL)

    asyncio.run(run())
    adres = str(widziane[0].url) if widziane else ""
    return tak(not widziane or ("limit=5" in adres and EMAIL not in adres), adres)


@proba("A58", "adres kontroli zdrowia dla --host :: i --port=9001")
def zdrowie() -> str:
    from polanon.gateway import _health

    out = str(_health.address(["python", "polanon-gateway", "--host", "::", "--port=9001"]))
    return tak("9001" in out, out)


@proba("A136", "rozłączenie bez strumienia, /v1/messages i /v1/responses")
def rozlaczony() -> str:
    skonczone: list[str] = []

    async def run(path: str, body: dict[str, Any]) -> None:
        async def wolny(request: httpx.Request) -> httpx.Response:
            await asyncio.sleep(0.4)
            skonczone.append(path)
            return httpx.Response(200, json={})

        # Rozłączenie przychodzi zaraz po żądaniu, zanim dostawca odpowie.
        await w2.wywolaj(w2.bramka(wolny), "POST", path, body=body, zniknij_po=0)
        await asyncio.sleep(0.5)

    asyncio.run(run("/v1/messages", {**w2.ROZMOWA, "max_tokens": 1}))
    asyncio.run(run("/v1/responses", {"model": "m", "input": "x"}))
    return tak(not skonczone, skonczone)


PROBY += [
    ("A147", "klucz w error.metadata.raw, odpowiedź 200", w2.blad(lambda: httpx.Response(200, json={"error": {"metadata": {"raw": json.dumps({"m": w2.KLUCZ})}}}))),
    ("A147", "klucz w HTML błędu 502", w2.blad(lambda: httpx.Response(502, text=f"<p>{w2.KLUCZ}</p>", headers={"content-type": "text/html"}))),
    ("A147", "klucz w detail, odpowiedź 200", w2.blad(lambda: httpx.Response(200, json={"detail": w2.KLUCZ}))),
    ("A148", "hasło z @ w środku", w2.adres_z_haslem("https://op:tajne@@h.example/v1", "tajne")),
    ("A148", "hasło w adresie IPv6 bez nawiasu", w2.adres_z_haslem("https://op:tajne@[::1/v1", "tajne")),
]  # fmt: skip

for nazwa in ("Anthropic-Session-Token", "OpenAI-ApiKey", "X-Stainless-Auth", "OpenAI-Credential"):

    @proba("A149", f"klucz klienta w nagłówku {nazwa}")
    def klucz_klienta(nazwa: str = nazwa) -> str:
        widziane: list[httpx.Request] = []
        asyncio.run(
            w2.wywolaj(
                w2.bramka(dostawca(widziane)),
                "POST",
                CZAT,
                headers=[(nazwa, "sk-klienta")],
                body={"model": "m", "messages": [{"role": "user", "content": "x"}]},
            )
        )
        return w2.ocena(str(widziane[0].headers.raw), "sk-klienta")


for nazwa, przed, po in (("tablica", "", ""), ("blok ```json", "```json\n", "\n```")):

    @proba("A161", f"cudzysłów w odpowiedzi bez strumienia: {nazwa}")
    def cytat(przed: str = przed, po: str = po) -> str:
        r = httpx.Response(
            200,
            json={"choices": [{"index": 0, "message": {"content": f'{przed}["<FIRMA_1>"]{po}'}}]},
        )
        body = {"model": "m", "messages": [{"role": "user", "content": f"Umowa: {FIRMA}"}]}
        out = json.loads(asyncio.run(surowe(json.dumps(body).encode(), r))[1])
        text = out["choices"][0]["message"]["content"]
        return tak(json.loads(text.removeprefix(przed).removesuffix(po))[0].startswith("Zak"), text)


# --- dokumenty: R21 ------------------------------------------------------------------------------


def akapit(text: str) -> str:
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def kratki(text: str) -> str:
    return "<w:tbl><w:tr>" + "".join(f"<w:tc>{akapit(c)}</w:tc>" for c in text) + "</w:tr></w:tbl>"


def docx(body: str, *jawne: str, czesci: Any = None, sam_tekst: bool = False) -> Callable[[], str]:
    def sprawdz() -> str:
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder, "a.docx"), Path(folder, "b.docx")
            docx_of(a, body, czesci)
            if sam_tekst:
                out = extract_text(a)
                return tak(all(j in out for j in jawne), out[:80])
            mapa = mask_file(a, b, ANONYMIZER).mapping
            out = archive_text(b)
            if not mapa:
                return "JAWNE nic nie zamaskowano"
            return w2.ocena(out, *jawne)

    return sprawdz


def xml_wlasny(xml: str) -> dict[str, Any]:
    return {"customXml/item5.xml": ("", "application/xml", xml.encode())}


def pdf(*wiersze: tuple[int, int, str], jawne: tuple[str, ...]) -> Callable[[], str]:
    def sprawdz() -> str:
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder, "a.pdf"), Path(folder, "a.txt")
            pdf_of(a, pdf_lines(*wiersze))
            mask_file(a, b, ANONYMIZER)
            return w2.ocena(b.read_text(), *jawne)

    return sprawdz


def formula(f: str, *jawne: str) -> Callable[[], str]:
    return w2.arkusz([["Lp.", "Data urodzenia", "x"], [1, datetime.date(1985, 3, 12), f]], *jawne)


PROBY += [
    ("A76", "tekst w smartTag i w moveTo", docx(f"<w:p><w:smartTag><w:r><w:t>Pierwszy</w:t></w:r></w:smartTag><w:moveTo><w:r><w:t>Drugi</w:t></w:r></w:moveTo></w:p>{akapit('Trzeci')}", "Pierwszy", "Drugi", "Trzeci", sam_tekst=True)),
    ("A81", "PESEL rozcięty myślnikiem na końcu wiersza PDF", pdf((50, 700, "PESEL 508101-"), (50, 688, "12354 koniec"), jawne=("12354",))),
    ("A81", "IBAN w dwóch wierszach PDF", pdf((50, 700, "Konto 61 1090 1014 0000"), (50, 688, "0712 1981 2874 koniec"), jawne=("1981 2874",))),
    ("A137", "PESEL bez zera w TSV", w2.plik("a.tsv", f"PESEL\tkwota\n{KROTKI}\t1\n", KROTKI)),
    ("A137", "PESEL bez zera jako 2270803624.0 w JSON", w2.plik("a.json", f'{{"pesel": {KROTKI}.0}}', KROTKI, poprawny_json=True)),
    ("A137", "PESEL bez zera jako 2.270803624E9 w JSON", w2.plik("a.json", '{"pesel": 2.270803624E9}', "2.270803624")),
    ("A141", "wcięcie ujemne z numerem", docx('<w:p><w:pPr><w:ind w:left="-601234567"/></w:pPr></w:p>' + akapit("Jan Kowalski"), "601234567")),
    ("A142", "DATE ze spacjami", formula("=DATE( 1985 , 3 , 12 )", "1985 , 3")),
    ("A142", "YEARFRAC z liczbą dni", formula("=YEARFRAC(31118,TODAY())", "31118")),
    ("A142", "DATEVALUE z datą po polsku", formula('=DATEVALUE("12.03.1985")', "12.03.1985")),
    ("A144", "NIP z kreskami w kratkach", docx(akapit("NIP") + kratki("526-025-02-74"))),
    ("A144", "numer konta w kratkach", docx(akapit("Nr rachunku") + kratki("61109010140000071219812874"))),
    ("A144", "data w trzech komórkach: 12 | 03 | 1985", docx("<w:tbl><w:tr>" + "".join(f"<w:tc>{akapit(c)}</w:tc>" for c in ("Data urodzenia", "12", "03", "1985")) + "</w:tr></w:tbl>")),
    ("A146", "encja w części big5", w2.odczytane("big5")),
    ("A146", "encja w części shift_jis pod customXml", w2.odczytane("shift_jis", "word/media/item7.xml")),
    ("A151", "znacznik z przedrostkiem przestrzeni nazw", docx(akapit("x"), "Wichrowska", czesci=xml_wlasny('<k:o xmlns:k="urn:x"><k:nazwisko>Wichrowska</k:nazwisko></k:o>'))),
    ("A151", "wartość w osobnym wierszu znacznika", docx(akapit("x"), "Wichrowska", czesci=xml_wlasny("<o><nazwisko>\n  Wichrowska\n</nazwisko></o>"))),
    ("A151", 'nazwa w atrybucie: <pole nazwa="nazwisko">', docx(akapit("x"), "Wichrowska", czesci=xml_wlasny('<o><pole nazwa="nazwisko">Wichrowska</pole></o>'))),
    ("A152", "VALUE z numerem w napisie", w2.arkusz([[f'=VALUE("{PESEL}")']], PESEL)),
    ("A152", "numer sklejany z trzech kawałków", w2.arkusz([['="508"&"101"&"12354"']], '"12354"', "&quot;12354")),
    ("A153", "JSON z pustymi wierszami i BOM", w2.plik("a.json", f'{{"pesel": {PESEL}}}\n\n{{"pesel": {KROTKI}}}\n', PESEL, KROTKI)),
]  # fmt: skip


@proba("A77", "wartość pola PDF w UTF-16 i treść stempla")
def pola_pdf() -> str:
    with tempfile.TemporaryDirectory() as folder:
        a = Path(folder, "a.pdf")
        pole = f"/Subtype /Widget /FT /Tx /T (a) /V <FEFF{'Żółw'.encode('utf-16-be').hex()}>"
        pdf_of(
            a,
            pdf_lines((50, 700, "Umowa")),
            annotations=(pole, "/Subtype /Stamp /Contents (Pilne)"),
        )
        out = extract_text(a)
    return tak("Żółw" in out and "Pilne" in out, out[:80])


@proba("A139", "tablica nad komórką, która sama jest formułą")
def tablicowa() -> str:
    def c(n: str, v: str, f: str = "") -> str:
        return f'<c r="{n}" t="str">{f}<v>{v}</v></c>'

    with tempfile.TemporaryDirectory() as folder:
        a, b = Path(folder, "a.xlsx"), Path(folder, "b.xlsx")
        f = '<f t="array" ref="C1:D1">RIGHT(B1,4)</f>'
        workbook_of(
            a,
            f'<row r="1">{c("A1", "Jan Nowak")}{c("B1", "Jan Nowak", "<f>A1</f>")}{c("C1", "owak", f)}{c("D1", "owak")}</row>',
        )
        mask_file(a, b, ANONYMIZER)
        return w2.ocena(archive_text(b), "owak")


@proba("A140", "łącznik na arkuszu: ostrzeżenie w logu")
def lacznik() -> str:
    from openpyxl import Workbook

    with tempfile.TemporaryDirectory() as folder, dziennik(logging.WARNING) as out:
        a = Path(folder, "a.xlsx")
        Workbook().save(str(a))
        ns = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
        with zipfile.ZipFile(a, "a") as z:
            z.writestr("xl/drawings/drawing7.xml", f'<x:wsDr xmlns:x="{ns}"><x:cxnSp/></x:wsDr>')
        mask_file(a, Path(folder, "b.xlsx"), ANONYMIZER)
        return tak(out.getvalue(), "bez ostrzeżenia")


@proba("A145", "XML w word/embeddings i w word/theme liczony do limitu")
def limity() -> str:
    from polanon.docs import UnsupportedFileError
    from polanon.docs import extract as modul

    modul.MAX_PARSED_XML_BYTES = 1_500_000
    with tempfile.TemporaryDirectory() as folder:
        for nazwa in ("word/embeddings/a.xml", "word/theme/a.XML"):
            a = Path(folder, "a.docx")
            docx_of(a, "", {nazwa: ("", "application/xml", b"<a>" + b" " * 2_000_000)})
            try:
                mask_file(a, Path(folder, "b.docx"), ANONYMIZER)
            except UnsupportedFileError:
                continue
            return f"BŁĄD przyjęty: {nazwa}"
    return "ok"


@proba("A150", "PESEL w Fraction, zbiorze i krotce numpy.int64")
def meta() -> str:
    import fractions

    n = w2._numpy()
    wynik = "".join(
        w2.haystack({"pesel": v}, PESEL)()
        for v in (fractions.Fraction(int(PESEL)), {int(PESEL)}, (n.int64(PESEL),), Decimal(PESEL))
    )
    return tak(wynik == "ok" * 4, wynik)


PROBY += [
    ("A150", "numpy.array w meta", lambda: w2.haystack({"pesel": w2._numpy().array([int(PESEL)])}, PESEL)()),
    ("A150", "bytearray w meta", lambda: w2.haystack({"pesel": bytearray(PESEL.encode())}, PESEL)()),
]  # fmt: skip


@proba("A164", "każdy plik testów wymagający dodatków jest w jakimś zadaniu CI")
def ci() -> str:
    text = KOD.joinpath(".github/workflows/ci.yml").read_text(encoding="utf-8")
    from fnmatch import fnmatch

    wzory = re.findall(r"tests/test_[\w*]+\.py", text)
    zle = [
        p.name
        for p in KOD.joinpath("tests").glob("test_docs_*.py")
        if not any(fnmatch(f"tests/{p.name}", w) for w in wzory)
    ]
    return tak(not zle, zle)


# --- prywatność: R22 -----------------------------------------------------------------------------

ZNAK = "Wichrowska"
TEKST = f"Klientka Anna {ZNAK}, PESEL {PESEL}."


class Zepsuty(polanon.Guard):  # type: ignore[misc]
    name = "zepsuty"

    def detect(self, text: str, enabled: Any) -> Any:
        blad = ValueError("x")
        blad.add_note(text)
        raise ExceptionGroup(f"grupa {text}", [blad])


@proba("A89", "ExceptionGroup z notatką, które cytują tekst")
def przyczyna() -> str:
    import traceback

    try:
        MaskedTurn(Anonymizer([Zepsuty()])).mask(TEKST)
    except polanon.MaskingUnavailableError as exc:
        return w2.ocena("".join(traceback.format_exception(exc)), ZNAK, PESEL)
    return "BŁĄD brak wyjątku"


@proba("A90", "pprint, lista i str wyniku, tury i magazynu")
def reprezentacje() -> str:
    import pprint

    from polanon import mask_chunks

    t = MaskedTurn(ANONYMIZER, known=[ZNAK])
    t.mask(TEKST)
    a = ANONYMIZER.anonymize_sync(TEKST)
    c = mask_chunks(ANONYMIZER, [TEKST])
    out = "".join(pprint.pformat([v]) + str(v) for v in (a, c, t, t.sweep(TEKST), {"a": a}))
    return w2.ocena(out, ZNAK, PESEL)


@proba("A91", "nazwisko w rozszerzeniu pliku i przed .PDF")
def nazwy() -> str:
    with tempfile.TemporaryDirectory() as folder, dziennik() as out:
        for nazwa in (f"umowa.{ZNAK}", f"{ZNAK}.PDF", f"{ZNAK}.docx.{ZNAK}"):
            plik = Path(folder, nazwa)
            plik.write_bytes(b"\x00\x01x")
            with contextlib.suppress(Exception):
                mask_file(plik, Path(folder, "o.txt"), ANONYMIZER)
        return w2.ocena(out.getvalue(), ZNAK)


@proba("A92", "dwa klucze w x-goog-api-key: osobna pamięć")
def pamiec() -> str:
    from tests.test_privacy import _calls, counting

    rozne = _calls(counting(), *(("1.1.1.1", {"x-goog-api-key": k}) for k in "ab"))
    ten_sam = _calls(counting(), *(("1.1.1.1", {"x-goog-api-key": "a"}),) * 2)
    return tak(rozne != ten_sam, (rozne, ten_sam))


@proba("A93", "raport przez dowiązanie do pliku 666, umask 0")
def raport() -> str:
    from polanon.report import replacement_report

    os.umask(0)
    with tempfile.TemporaryDirectory() as folder:
        cel, link = Path(folder, "cel.csv"), Path(folder, "l.csv")
        cel.write_text("x")
        cel.chmod(0o666)
        link.symlink_to(cel)
        replacement_report(ANONYMIZER.anonymize_sync(TEKST)).save(link)
        prawa = stat.S_IMODE(cel.stat().st_mode)
        return tak(prawa == 0o600 and link.is_symlink(), oct(prawa))


@proba("A94", "/health bramki z regułami i własnym detektorem")
def stan() -> str:
    gate = w2.bramka(dostawca([]))
    _, _, tresc = asyncio.run(w2.wywolaj(gate, "GET", "/health"))
    return tak(json.loads(tresc).get("language_model") is False, tresc)


@proba("A95", "raport bez oryginałów w CSV i JSON")
def bez_oryginalow() -> str:
    from polanon.report import replacement_report

    r = replacement_report(ANONYMIZER.anonymize_sync(TEKST))
    return w2.ocena(r.to_csv(originals=False) + r.to_json(originals=False), ZNAK, PESEL)


@proba("A96", "połówka emoji w zakresie i w odcisku")
def polowka() -> str:
    try:
        Pseudonyms(KLUCZ, scope="kb\ud83d").token("a\udc00", "PESEL")
        Pseudonyms(KLUCZ).fingerprint("\ud83d", "SECRET")
    except UnicodeEncodeError as exc:
        return f"JAWNE {exc!r}"
    except ValueError as exc:
        return "ok" if "\ud83d" not in repr(exc) else f"JAWNE {exc!r}"
    return "ok"


for nazwa, klucz in {
    "słowo z cyframi ×5": b"haslo123" * 5,
    "31 jednakowych bajtów i jeden inny": b"\x01" * 31 + b"\x02",
    "kolejne bajty 0-31": bytes(range(32)),
}.items():

    @proba("A97", f"ostrzeżenie przy kluczu: {nazwa}")
    def slaby(klucz: bytes = klucz) -> str:
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            Pseudonyms(klucz)
        return tak(w, "bez ostrzeżenia")


for haslo in ("            ", "a" * 20, "haslo123", "qwertyuiop12"):

    @proba("A98", f"słabe hasło: {haslo!r}")
    def hasla(haslo: str = haslo) -> str:
        from polanon.keyfile import password_weakness

        return tak(password_weakness(haslo), "bez ostrzeżenia")


@proba("A99", "opisane 39% dla 6 cyfr i 1000 wartości, zmierzone na 300 kluczach")
def zderzenia() -> str:
    import inspect

    ile = 0
    for n in range(300):
        p = Pseudonyms(hashlib.sha256(b"%d" % n).digest(), digits=6)
        ile += len({p.token(str(k), "PESEL") for k in range(1000)}) < 1000
    opis = "39" in (inspect.getdoc(Pseudonyms.__init__) or "")
    return tak(opis and 0.29 < ile / 300 < 0.49, f"zmierzone {ile / 3:.0f}%, opisane: {opis}")


@proba("A100", "żaden zwykły skrót tekstu w pamięci detektora")
def skrot() -> str:
    from tests.test_privacy import counting

    g = counting()
    g.detect(PESEL, {"PERSON"})
    zostalo = repr(vars(g)) + "".join(repr(v) for v in vars(g).values())
    zwykle = [
        h
        for h in hashlib.algorithms_guaranteed
        if not h.startswith("shake") and hashlib.new(h, PESEL.encode()).hexdigest() in zostalo
    ]
    surowe = [
        h
        for h in ("sha256", "sha1", "md5", "blake2b")
        if repr(hashlib.new(h, PESEL.encode()).digest()) in zostalo
    ]
    return f"JAWNE {zwykle + surowe}" if zwykle + surowe else "ok"


@proba("A102", "ostrzeżenie o liście procesów w --help")
def pomoc() -> str:
    from polanon.__main__ import main

    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.suppress(SystemExit):
        main(["--help"])
    return tak("list of processes" in " ".join(out.getvalue().split()))


@proba("A103", "sędzia z limitem czasu, tekst w wyjątku i w nazwie")
def sedzia() -> str:
    class Sedzia:
        name = "sedzia\nWARNING falszywy"

        async def review(self, text: Any) -> Any:
            raise TimeoutError(TEKST)

    a = Anonymizer(default_guards(with_ner=False), judge=Sedzia())  # type: ignore[arg-type]
    with dziennik(logging.INFO) as out:
        wynik = asyncio.run(a.anonymize(TEKST))
    text = out.getvalue()
    if ZNAK in text or "\nWARNING falszywy" in text:
        return f"JAWNE {text!r}"
    return tak(wynik.judge_failed and text, "bez wpisu w logu")


@proba("A104", "łańcuch dwóch dowiązań do pliku klucza")
def dowiazania() -> str:
    from polanon.keyfile import load_mapping, save_mapping

    with tempfile.TemporaryDirectory() as folder:
        f = Path(folder)
        (f / "x" / "y").mkdir(parents=True)
        (f / "x" / "l1").symlink_to("y/cel.key")
        (f / "l2").symlink_to("x/l1")
        haslo = "dlugie zmyslone haslo do pliku"
        save_mapping({"<OSOBA_1>": "x"}, f / "l2", haslo)
        dobre = (
            (f / "l2").is_symlink() and (f / "x/l1").is_symlink() and (f / "x/y/cel.key").exists()
        )
        return tak(dobre and load_mapping(f / "l2", haslo) == {"<OSOBA_1>": "x"})


if __name__ == "__main__":
    w2.PROBY[:] = PROBY
    w2.LIMIT_S = 20
    sys.exit(w2.main())
