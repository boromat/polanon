r"""Próby audytu R04: bramka ``polanon-gateway`` wobec wrogiego klienta i zawodnego dostawcy.

To pomiar, nie test: skrypt niczego nie wymusza i kończy się kodem 0 także wtedy, gdy zachowanie
jest złe. Numer znaleziska odsyła do ``docs/audyt/04-bramka.md``. Wszystkie dane i klucze są
zmyślone, dostawcę udaje ``httpx.MockTransport``, a jedyny ruch idzie przez 127.0.0.1.

Użycie:
    python benchmarks/bramka_audytu.py naglowki     # co z nagłówków idzie dalej i wraca, ciasteczka
    python benchmarks/bramka_audytu.py sciezki      # które adresy są obsłużone i dokąd trafiają
    python benchmarks/bramka_audytu.py pola         # które pola wychodzą bez maskowania
    python benchmarks/bramka_audytu.py ksztalty     # adres w każdym polu danych i każdym kształcie
    python benchmarks/bramka_audytu.py bledy        # awarie dostawcy i niepoprawne żądania
    python benchmarks/bramka_audytu.py klucze       # klucz operatora w błędach, rozłączony klient
    python benchmarks/bramka_audytu.py strumien     # SSE: cięcie, separatory wierszy, stare pola
    python benchmarks/bramka_audytu.py serwer       # uvicorn: 20 naraz, powolny klient, logi
    python benchmarks/bramka_audytu.py pamiec       # pamięć i czas na żądaniach bliskich limitu
    python benchmarks/bramka_audytu.py uruchom PORT # sama bramka z atrapą dostawcy, do curl
"""

from __future__ import annotations

import asyncio
import dataclasses
import itertools
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from polanon import Anonymizer, default_guards  # noqa: E402
from polanon.gateway.app import Gateway, GatewayConfig  # noqa: E402

DOSTAWCA = "https://dostawca.example/v1"
KLUCZ_DOSTAWCY = "atrapa-klucza-dostawcy"
KLUCZ_BRAMKI = "atrapa-klucza-bramki"
EMAIL = "jan.testowy@example.com"
OSOBA = "Jan Kowalski"
CZAT = "/v1/chat/completions"
Odpowiedz = Callable[[httpx.Request], Any]


def anonimizator() -> Anonymizer:
    """Same reguły; funkcja modułu, żeby procesy maskujące mogły ją zawołać po nazwie."""
    return Anonymizer(default_guards(with_ner=False))


def bramka(odpowiedz: Odpowiedz, **ustawienia: Any) -> Gateway:
    """Bramka na samych regułach, z atrapą dostawcy."""
    ustawienia.setdefault("upstream", DOSTAWCA)
    return Gateway(
        anonimizator(),
        GatewayConfig(**ustawienia),
        transport=httpx.MockTransport(odpowiedz),
        build=anonimizator,
    )


def klient(app: Gateway) -> httpx.AsyncClient:
    """Klient wołający bramkę wprost przez ASGI; nieobsłużony wyjątek przechodzi do wołającego."""
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://bramka", timeout=60
    )


def czat(tresc: Any = "Dzień dobry", **pola: Any) -> dict[str, Any]:
    """Najprostsze żądanie czatu."""
    return {"model": "atrapa", "messages": [{"role": "user", "content": tresc}], **pola}


def gotowe(tresc: str = "ok") -> dict[str, Any]:
    """Najprostsza odpowiedź czatu."""
    return {"choices": [{"index": 0, "message": {"role": "assistant", "content": tresc}}]}


async def wynik(app: Gateway, metoda: str, adres: str, **kw: Any) -> str:
    """Kod i treść odpowiedzi albo nazwa wyjątku, który bramka wypuściła do serwera."""
    async with klient(app) as c:
        try:
            r = await c.request(metoda, adres, **kw)
        except Exception as exc:
            return f"NIEOBSŁUŻONY WYJĄTEK {type(exc).__name__}: {str(exc)[:90]}"
    return f"{r.status_code} {r.text[:150]!r}"


def naglowek(tytul: str) -> None:
    """Tytuł części wyniku."""
    print(f"\n== {tytul}")


# --- nagłówki -------------------------------------------------------------------------------------


async def naglowki() -> None:
    """Nagłówki w obie strony i ciasteczka dostawcy."""
    widziane: list[httpx.Request] = []

    def dostawca(request: httpx.Request) -> httpx.Response:
        widziane.append(request)
        return httpx.Response(
            200,
            json=gotowe(),
            headers={
                "set-cookie": f"sesja=klient-{len(widziane)}; Path=/",
                "x-request-id": "req-1",
                "proxy-authenticate": "Basic",
                "upgrade": "h2c",
                "access-control-allow-origin": "*",
            },
        )

    wyslane = {
        "authorization": f"Bearer {KLUCZ_BRAMKI}",
        "x-api-key": "atrapa-klucza-klienta",
        "api-key": "atrapa-klucza-azure",
        "x-goog-api-key": "atrapa-klucza-google",
        "openai-api-key": "atrapa-klucza-klienta",
        "anthropic-api-key": "atrapa-klucza-klienta",
        "cookie": "a=b",
        "proxy-authorization": "Basic atrapa",
        "connection": "close, x-prywatny",
        "x-prywatny": "nazwany w Connection",
        "proxy-connection": "keep-alive",
        "trailer": "x-t",
        "expect": "100-continue",
        "content-encoding": "identity",
        "x-forwarded-for": "192.0.2.7",
        "x-forwarded-host": "wewnetrzny.example",
        "x-user-email": EMAIL,
        "origin-agent-cluster": "?1",
    }
    app = bramka(dostawca, upstream_key=KLUCZ_DOSTAWCY, gateway_key=KLUCZ_BRAMKI)
    async with klient(app) as c:
        r = await c.post(CZAT, json=czat(), headers=wyslane)
        naglowek("nagłówki klienta, które doszły do dostawcy")
        for nazwa, wartosc in widziane[0].headers.items():
            print(f"  {nazwa}: {wartosc}")
        naglowek("nagłówki odpowiedzi, które wróciły do klienta")
        for nazwa, wartosc in r.headers.items():
            print(f"  {nazwa}: {wartosc}")
        print("  klucz dostawcy w odpowiedzi:", KLUCZ_DOSTAWCY in f"{r.headers}{r.text}")
    naglowek("drugi klient, bez żadnego ciasteczka")
    async with klient(app) as c:
        await c.post(CZAT, json=czat(), headers={"authorization": f"Bearer {KLUCZ_BRAMKI}"})
    print("  bramka wysłała dostawcy Cookie:", widziane[1].headers.get("cookie"))

    naglowek("nagłówek z polskimi literami (X-Title wysyłają klienci OpenRouter)")
    app = bramka(dostawca)
    print(" ", await wynik(app, "POST", CZAT, json=czat(), headers={"x-title": "Żółw".encode()}))

    naglowek("błąd 401 dostawcy, który cytuje klucz operatora")
    tresc = {"error": {"message": f"Incorrect API key provided: {KLUCZ_DOSTAWCY}"}}
    app = bramka(lambda _: httpx.Response(401, json=tresc), upstream_key=KLUCZ_DOSTAWCY)
    print(" ", await wynik(app, "POST", CZAT, json=czat()))


# --- ścieżki --------------------------------------------------------------------------------------


async def sciezki() -> None:
    """Które adresy są obsłużone i pod jaki adres dostawcy idą."""
    widziane: list[str] = []

    def dostawca(request: httpx.Request) -> httpx.Response:
        klucz = request.headers.get("authorization", "brak")
        widziane.append(f"{request.method} {request.url} [{klucz}]")
        return httpx.Response(200, json={"dane": "z serwera dostawcy"})

    app = bramka(dostawca, upstream_key=KLUCZ_DOSTAWCY)
    naglowek("adresy; po strzałce to, co dostał dostawca")
    proby = [
        ("POST", "/v1/completions"),
        ("POST", "/v1/moderations"),
        ("POST", "/v1/files"),
        ("POST", "/v1/audio/transcriptions"),
        ("GET", "/v1/files"),
        ("GET", "/v1/responses/resp_1"),
        ("PUT", CZAT),
        ("POST", CZAT + "?api-version=1"),
        ("POST", CZAT + "?u=" + EMAIL),
        ("GET", "/v1/models?limit=5"),
        ("GET", "/v1/models/..%2Ffiles"),
        ("GET", "/v1/models/..%2Ffiles%2Ffile-1%2Fcontent"),
        ("GET", "/v1/models/..%2F..%2Finny-najemca%2Fv1%2Ffiles"),
        ("GET", "/v1/models/x%3Flimit=100"),
    ]
    for metoda, adres in proby:
        widziane.clear()
        ciało = {"json": czat()} if metoda != "GET" else {}
        kod = (await wynik(app, metoda, adres, **ciało)).split(" ")[0]
        print(f"  {metoda} {adres}: {kod} -> {widziane or 'nic'}")
    naglowek("obca nazwa w Host i brak Origin (strona WWW po DNS rebinding, żądanie GET)")
    obcy = {"host": "zla-strona.example"}
    print(" ", await wynik(app, "GET", "/v1/models/..%2Ffiles", headers=obcy))
    obcy["origin"] = "http://zla-strona.example"
    print("  z Origin:", (await wynik(app, "POST", CZAT, json=czat(), headers=obcy))[:60])


# --- pola -----------------------------------------------------------------------------------------


def _pola_czatu(w: str) -> dict[str, dict[str, Any]]:
    def z_wiadomoscia(**pola: Any) -> dict[str, Any]:
        cialo = czat()
        cialo["messages"].insert(0, {"role": "assistant", "content": "ok", **pola})
        return cialo

    funkcja = {"name": "f", "parameters": {"type": "object", "properties": {}}}
    return {
        "[wzorzec] messages[].content": czat(w),
        "[wzorzec] user": czat(user=w),
        "[wzorzec] metadata": czat(metadata={"k": w}),
        "[wzorzec] prediction": czat(prediction={"type": "content", "content": w}),
        "[wzorzec] tools[].description": czat(
            tools=[{"type": "function", "function": {**funkcja, "description": w}}]
        ),
        "[wzorzec] reasoning_content": z_wiadomoscia(reasoning_content=w),
        "documents[].text (Cohere, vLLM)": czat(documents=[{"text": w}]),
        "chat_template_kwargs": czat(chat_template_kwargs={"documents": [w]}),
        "stop": czat(stop=[w]),
        "prompt_cache_key": czat(prompt_cache_key=w),
        "web_search_options.user_location": czat(web_search_options={"user_location": {"city": w}}),
        "guided_choice / structured_outputs": czat(guided_choice=[w]),
        "tools[].custom.description": czat(
            tools=[{"type": "custom", "custom": {"name": "c", "description": w}}]
        ),
        "messages[].annotations": z_wiadomoscia(
            annotations=[{"type": "url_citation", "url_citation": {"title": w, "url": "u"}}]
        ),
        "messages[].reasoning_details[].inne": z_wiadomoscia(
            reasoning_details=[{"type": "x", "content": w}]
        ),
    }


def _pola_odpowiedzi(w: str) -> dict[str, dict[str, Any]]:
    def z(pozycja: Any) -> dict[str, Any]:
        return {"model": "atrapa", "input": [pozycja]}

    return {
        "[wzorzec] input": {"model": "atrapa", "input": w},
        "[wzorzec] function_call.arguments (tekst)": z(
            {
                "type": "function_call",
                "name": "f",
                "call_id": "1",
                "arguments": json.dumps({"a": w}),
            }
        ),
        "function_call.arguments (obiekt)": z(
            {"type": "function_call", "name": "f", "call_id": "1", "arguments": {"a": w}}
        ),
        "function_call_output.output (obiekt)": z(
            {"type": "function_call_output", "call_id": "1", "output": {"a": w}}
        ),
        "message.content (obiekt)": z(
            {"role": "user", "content": {"type": "input_text", "text": w}}
        ),
        "reasoning.content (tekst)": z({"type": "reasoning", "content": w}),
        "instructions (lista)": {
            "model": "atrapa",
            "input": "ok",
            "instructions": [{"role": "developer", "content": w}],
        },
        "tools[].user_location": {
            "model": "atrapa",
            "input": "ok",
            "tools": [{"type": "web_search", "user_location": {"type": "approximate", "city": w}}],
        },
        "tools[].server_description (mcp)": {
            "model": "atrapa",
            "input": "ok",
            "tools": [{"type": "mcp", "server_label": "s", "server_description": w}],
        },
    }


def _pola_messages(w: str) -> dict[str, dict[str, Any]]:
    wiad = [{"role": "user", "content": "ok"}]
    return {
        "[wzorzec] system": {"messages": wiad, "system": w},
        "tools[].input_examples": {
            "messages": wiad,
            "tools": [{"name": "f", "input_schema": {}, "input_examples": [{"klient": w}]}],
        },
        "tools[].user_location": {
            "messages": wiad,
            "tools": [{"type": "web_search_x", "name": "w", "user_location": {"city": w}}],
        },
        "stop_sequences": {"messages": wiad, "stop_sequences": [w]},
        "thinking wpisane przez klienta": {
            "messages": [
                *wiad,
                {"role": "assistant", "content": [{"type": "thinking", "thinking": w}]},
            ]
        },
        "metadata (tekst)": {"messages": wiad, "metadata": w},
    }


async def pola() -> None:
    """Które pola wychodzą jawnie, gdy wartości nie ma nigdzie indziej w żądaniu."""
    widziane: list[str] = []

    def dostawca(request: httpx.Request) -> httpx.Response:
        widziane.append(json.dumps(json.loads(request.content), ensure_ascii=False))
        return httpx.Response(200, json=gotowe())

    async def sprawdz(adres: str, proby: dict[str, dict[str, Any]], **ustawienia: Any) -> None:
        for nazwa, cialo in proby.items():
            widziane.clear()
            odp = await wynik(bramka(dostawca, **ustawienia), "POST", adres, json=cialo)
            if not widziane:
                stan = f"nie wysłano ({odp[:70]})"
            else:
                stan = "WYSZŁO JAWNIE" if EMAIL in widziane[0] else "zamaskowane"
            print(f"  {nazwa}: {stan}")

    naglowek("chat/completions, domyślne ustawienia")
    await sprawdz(CZAT, _pola_czatu(EMAIL))
    naglowek("responses")
    await sprawdz("/v1/responses", _pola_odpowiedzi(EMAIL))
    naglowek("messages")
    await sprawdz("/v1/messages", _pola_messages(EMAIL))
    naglowek("embeddings")
    await sprawdz(
        "/v1/embeddings",
        {
            "[wzorzec] input": {"input": [EMAIL]},
            "pole spoza API (text)": {"input": "ok", "text": EMAIL},
        },
    )
    naglowek("ta sama wartość także w wiadomości: czy ostatnia kontrola zatrzyma pole nieznane")
    await sprawdz(CZAT, {"documents + content": czat(EMAIL, documents=[{"text": EMAIL}])})

    naglowek("--pass-unsupported: czysty tekst w blokach, których bramka nie zna")
    blok_txt = {"type": "document", "source": {"type": "text", "data": EMAIL}}
    wynik_szukania = {"type": "search_result", "content": [{"type": "text", "text": EMAIL}]}
    w_narzedziu = {"type": "tool_result", "tool_use_id": "1", "content": [blok_txt]}
    for tryb in ("refuse", "pass"):
        print(f"  tryb {tryb}:")
        await sprawdz(
            "/v1/messages",
            {
                "  document, source.type=text": {
                    "messages": [{"role": "user", "content": [blok_txt]}]
                },
                "  search_result": {"messages": [{"role": "user", "content": [wynik_szukania]}]},
                "  document w tool_result": {
                    "messages": [{"role": "user", "content": [w_narzedziu]}]
                },
            },
            unsupported=tryb,
        )
        await sprawdz(
            "/v1/responses",
            {
                "  mcp_call.output": {"input": [{"type": "mcp_call", "output": EMAIL}]},
                "  shell_call_output": {"input": [{"type": "shell_call_output", "output": EMAIL}]},
            },
            unsupported=tryb,
        )
        await sprawdz(
            CZAT,
            {
                "  input_text (typ z innego API)": czat([{"type": "input_text", "text": EMAIL}]),
                "  tool_calls typu custom": {
                    "messages": [
                        {
                            "role": "assistant",
                            "tool_calls": [{"type": "custom", "custom": {"input": EMAIL}}],
                        }
                    ]
                },
            },
            unsupported=tryb,
        )


# --- kształty -------------------------------------------------------------------------------------

DANE = "arguments citations content input output refusal summary text annotations results custom"
POZYCJE = (
    "message function_call custom_tool_call function_call_output custom_tool_call_output reasoning "
    "mcp_call web_search_call"
)


def _ksztalty() -> dict[str, Any]:
    czesc = {"type": "input_text", "text": EMAIL}
    return {
        "tekst": EMAIL,
        "obiekt": {"a": EMAIL},
        "lista": [EMAIL],
        "lista obiektów": [{"a": EMAIL}],
        "część": czesc,
        "lista części": [czesc],
        "JSON w tekście": json.dumps({"a": EMAIL}),
        "w głębi": {"a": [{"b": {"c": EMAIL}}]},
    }


def _ciala() -> list[tuple[str, str, dict[str, Any]]]:
    """Żądania z adresem w jednym polu: adres API, opis i treść."""
    razem: list[tuple[str, str, dict[str, Any]]] = []
    ksztalty, dane = _ksztalty().items(), DANE.split()
    pola = "instructions prompt input text tools metadata user context_management documents"
    for pole, (k, w) in itertools.product(pola.split(), ksztalty):
        razem.append(("/v1/responses", f"{pole}: {k}", {"input": "ok", pole: w}))
    for typ, pole, (k, w) in itertools.product([None, *POZYCJE.split()], dane, ksztalty):
        pozycja = {"role": "user", pole: w, **({"type": typ} if typ else {})}
        razem.append(("/v1/responses", f"{typ}.{pole}: {k}", {"input": [pozycja]}))
    for pole, (k, w) in itertools.product(
        ["system", "tools", "metadata", "stop_sequences"], ksztalty
    ):
        cialo = {"messages": [{"role": "user", "content": "ok"}], pole: w}
        razem.append(("/v1/messages", f"{pole}: {k}", cialo))
    typy = ["text", "tool_use", "tool_result", "document", "search_result", "image"]
    w_bloku = [*dane, "source", "title", "context"]
    w_wiadomosci = [*dane, *["reasoning_details", "reasoning_content", "reasoning", "audio"]]
    w_wiadomosci += ["function_call", "tool_calls"]
    for adres in ("/v1/messages", CZAT):
        for typ, pole, (k, w) in itertools.product(typy, w_bloku, ksztalty):
            blok = {"type": typ, **({"text": "x"} if typ == "text" else {}), pole: w}
            cialo = {"messages": [{"role": "user", "content": [blok]}]}
            razem.append((adres, f"blok {typ}.{pole}: {k}", cialo))
        for pole, (k, w) in itertools.product(w_wiadomosci, ksztalty):
            cialo = {"messages": [{"role": "assistant", "content": "ok", pole: w}]}
            razem.append((adres, f"wiadomość.{pole}: {k}", cialo))
        rodzaje = itertools.product(("function", "custom"), ("arguments", "input"), ksztalty)
        for typ, pole, (k, w) in rodzaje:
            wywolanie = {"type": typ, typ: {"name": "f", pole: w}}
            cialo = {"messages": [{"role": "assistant", "tool_calls": [wywolanie]}]}
            razem.append((adres, f"tool_calls {typ}.{pole}: {k}", cialo))
    return razem


async def ksztalty() -> None:
    """Adres e-mail w każdym polu z danymi, w każdym kształcie JSON: co wychodzi jawnie."""
    naglowek("adres w każdym polu z danymi i w każdym kształcie, w dwóch trybach")
    for tryb in ("refuse", "pass"):
        widziane: list[str] = []

        def dostawca(request: httpx.Request, widziane: list[str] = widziane) -> httpx.Response:
            widziane.append(request.content.decode())
            return httpx.Response(200, json=gotowe())

        jawne, wyslane, proby = [], 0, _ciala()
        async with klient(bramka(dostawca, unsupported=tryb)) as c:
            for adres, nazwa, cialo in proby:
                widziane.clear()
                await c.post(adres, json=cialo)
                wyslane += len(widziane)
                if EMAIL in "".join(widziane):
                    jawne.append(f"{adres} {nazwa}")
        print(f"  tryb {tryb}: prób {len(proby)}, wysłanych {wyslane}, jawnie {len(jawne)}")
        for nazwa in jawne[:5]:
            print(f"    {nazwa}")


# --- klucze ---------------------------------------------------------------------------------------


async def klucze() -> None:
    """Klucz operatora w odpowiedziach z błędem i klient, który rozłącza się bez strumienia."""
    naglowek("klucz operatora w błędzie dostawcy")
    zly = {"message": f"Incorrect API key provided: {KLUCZ_DOSTAWCY}"}
    sse = {"content-type": "text/event-stream"}

    def odpowiada(tresc: str, kod: int = 200, **naglowki: str) -> Odpowiedz:
        return lambda _: httpx.Response(kod, text=tresc, headers=naglowki or None)

    odpowiedzi = {
        "200 z polem error": (odpowiada(json.dumps({"error": zly})), False),
        "200 z listą errors": (odpowiada(json.dumps({"errors": [zly]})), False),
        "event: error bez pola error": (
            odpowiada(f"event: error\ndata: {json.dumps(zly)}\n\n", **sse),
            True,
        ),
        "event: error, zwykły tekst": (
            odpowiada(f"event: error\ndata: zły klucz {KLUCZ_DOSTAWCY}\n\n", **sse),
            True,
        ),
        "401 ze znakiem zapisanym jako \\u002d": (
            odpowiada(json.dumps(zly).replace("-", "\\u002d"), 401),
            False,
        ),
    }
    for nazwa, (dostawca, strumieniem) in odpowiedzi.items():
        app = bramka(dostawca, upstream_key=KLUCZ_DOSTAWCY)
        async with klient(app) as c:
            tekst = (await c.post(CZAT, json=czat(stream=strumieniem))).text
        jest = KLUCZ_DOSTAWCY in tekst.replace("\\u002d", "-")
        print(f"  {nazwa}: {'KLUCZ WRACA' if jest else 'bez klucza'}")

    naglowek("klient rozłącza się po 0,1 s wywołania bez strumienia; dostawca liczy 1 s")
    skonczone: list[bool] = []

    async def powolny(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(1)
        skonczone.append(True)
        return httpx.Response(200, json=gotowe())

    wiadomosci = [{"type": "http.request", "body": json.dumps(czat()).encode()}]

    async def receive() -> dict[str, Any]:
        if wiadomosci:
            return wiadomosci.pop()
        await asyncio.sleep(0.1)
        return {"type": "http.disconnect"}

    async def send(_: dict[str, Any]) -> None:
        pass

    scope = {"type": "http", "method": "POST", "path": CZAT, "headers": []}
    start = time.perf_counter()
    await bramka(powolny)(scope, receive, send)
    czas = time.perf_counter() - start
    print(f"  dostawca skończył pracę: {bool(skonczone)}, bramka zajęta {czas:.1f} s")


# --- błędy ----------------------------------------------------------------------------------------


class Urwany(httpx.AsyncByteStream):
    """Ciało, które urywa się po podanych kawałkach."""

    def __init__(self, *kawalki: bytes) -> None:
        """Zapamiętaj ustawienia."""
        self._kawalki = kawalki

    async def __aiter__(self) -> AsyncIterator[bytes]:
        """Kolejne kawałki."""
        for kawalek in self._kawalki:
            yield kawalek
        raise httpx.RemoteProtocolError("peer closed connection")


def _rzuca(blad: Exception) -> Odpowiedz:
    def dostawca(request: httpx.Request) -> httpx.Response:
        raise blad

    return dostawca


async def bledy() -> None:
    """Awarie dostawcy i niepoprawne żądania."""
    naglowek("dostawca")
    blad = {"error": {"message": "The model `x` does not exist", "code": "model_not_found"}}
    dostawcy: dict[str, Odpowiedz] = {
        "500 z JSON": lambda _: httpx.Response(500, json={"error": {"message": "awaria"}}),
        "404 nieznany model": lambda _: httpx.Response(404, json=blad),
        "429 z retry-after": lambda _: httpx.Response(429, json={}, headers={"retry-after": "3"}),
        "302": lambda _: httpx.Response(302, headers={"location": "http://169.254.0.1/"}),
        "timeout połączenia": _rzuca(httpx.ConnectTimeout("t")),
        "timeout odczytu": _rzuca(httpx.ReadTimeout("t")),
        "zerwane w połowie ciała": lambda _: httpx.Response(200, stream=Urwany(b'{"choi')),
        "200, ale HTML": lambda _: httpx.Response(200, text="<html>"),
        "200, puste ciało": lambda _: httpx.Response(200),
        "200, JSON zagnieżdżony 100 tys. razy": lambda _: httpx.Response(200, text="[" * 100_000),
        "200, JSON zagnieżdżony 5000 razy": lambda _: httpx.Response(
            200, text="[" * 5000 + "]" * 5000
        ),
        "200, połówka emoji w treści": lambda _: httpx.Response(
            200, text='{"choices":[{"message":{"content":"\\ud83d"}}]}'
        ),
        "zepsute gzip": lambda _: httpx.Response(
            200, stream=httpx.ByteStream(b"xx"), headers={"content-encoding": "gzip"}
        ),
    }
    for nazwa, dostawca in dostawcy.items():
        print(f"  {nazwa}: {await wynik(bramka(dostawca), 'POST', CZAT, json=czat())}")

    naglowek("żądanie")
    ile = 0

    def liczy(_: httpx.Request) -> httpx.Response:
        nonlocal ile
        ile += 1
        return httpx.Response(200, json=gotowe())

    gleboko = '{"messages":[{"role":"user","content":"ok"}],"metadata":' + '{"a":' * 900
    ciala: dict[str, bytes] = {
        "niepoprawny JSON": b'{"messages": [',
        "puste ciało": b"",
        "tablica zamiast obiektu": b"[]",
        "messages: []": b'{"messages": []}',
        "brak messages": b"{}",
        "content: null": b'{"messages":[{"role":"user","content":null}]}',
        "content: 5": b'{"messages":[{"role":"user","content":5}]}',
        "messages: [5]": b'{"messages":[5]}',
        "tool_calls: 5": b'{"messages":[{"role":"assistant","tool_calls":5}]}',
        "text: null w bloku": (
            b'{"messages":[{"role":"user","content":[{"type":"text","text":null}]}]}'
        ),
        "type bloku: lista": b'{"messages":[{"role":"user","content":[{"type":[],"text":"a"}]}]}',
        "role: lista": b'{"messages":[{"role":[],"name":"x","content":"a"}]}',
        "tools: [5]": b'{"messages":[{"role":"user","content":"ok"}],"tools":[5]}',
        "temperature: NaN": b'{"messages":[{"role":"user","content":"ok"}],"temperature":NaN}',
        "temperature: 1e999": b'{"messages":[{"role":"user","content":"ok"}],"temperature":1e999}',
        "połówka emoji": b'{"messages":[{"role":"user","content":"ok \\ud83d"}]}',
        "metadata zagnieżdżone 900 razy": (gleboko + "1" + "}" * 901).encode(),
        "nie UTF-8": b'{"messages":[{"role":"user","content":"\xff\xfe"}]}',
        "11 MB": b'{"a":"' + b"a" * 11 * 1024 * 1024 + b'"}',
    }
    for nazwa, tresc in ciala.items():
        ile = 0
        odp = await wynik(bramka(liczy), "POST", CZAT, content=tresc)
        print(f"  {nazwa}: {odp[:135]}; wysłano: {ile}")
    for adres, tresc in [
        ("/v1/responses", b'{"input":[{"type":[]}]}'),
        ("/v1/responses", b'{"input":[{"type":"message","content":[{"type":[]}]}]}'),
        ("/v1/messages", b'{"messages":[{"role":"user","content":[{"type":[]}]}]}'),
    ]:
        odp = await wynik(bramka(liczy), "POST", adres, content=tresc)
        print(f"  {adres} {tresc.decode()}: {odp}")


# --- strumień -------------------------------------------------------------------------------------


class Kawalki(httpx.AsyncByteStream):
    """Ciało w podanych kawałkach."""

    def __init__(self, dane: bytes, po: int) -> None:
        """Zapamiętaj ustawienia."""
        self._dane, self._po = dane, po

    async def __aiter__(self) -> AsyncIterator[bytes]:
        """Kolejne kawałki."""
        for start in range(0, len(self._dane), self._po):
            yield self._dane[start : start + self._po]


def zdarzenie(delta: dict[str, Any], koniec: str | None = None, sep: str = "\n") -> str:
    """Jedno zdarzenie strumienia czatu, z surowymi znakami spoza ASCII, jak pisze je vLLM."""
    kawalek = {"id": "1", "choices": [{"index": 0, "delta": delta, "finish_reason": koniec}]}
    return f"data: {json.dumps(kawalek, ensure_ascii=False)}{sep}{sep}"


def _sse(tekst: str, po: int, sep: str = "\n") -> str:
    czesci = [tekst[i : i + po] for i in range(0, len(tekst), po)]
    return (
        "".join(zdarzenie({"content": c}, sep=sep) for c in czesci)
        + zdarzenie({}, "stop", sep)
        + f"data: [DONE]{sep}{sep}"
    )


def _z_sse(tekst: str) -> tuple[str, int]:
    """Złożona treść i liczba wierszy, których klient SSE nie odczyta jako JSON."""
    calosc, zle = "", 0
    for wiersz in tekst.split("\n"):
        wiersz = wiersz.rstrip("\r")
        if not wiersz or wiersz == "data: [DONE]":
            continue
        try:
            for wybor in json.loads(wiersz.removeprefix("data:"))["choices"]:
                calosc += wybor["delta"].get("content") or ""
        except (ValueError, KeyError):
            zle += 1
    return calosc, zle


async def strumien() -> None:
    """Odtwarzanie strumienia czatu przy różnym cięciu i zapisie zdarzeń."""

    async def przez(sse: str | bytes, po: int = 10**9, typ: str = "text/event-stream") -> str:
        dane = sse.encode() if isinstance(sse, str) else sse
        app = bramka(
            lambda _: httpx.Response(200, stream=Kawalki(dane, po), headers={"content-type": typ})
        )
        async with klient(app) as c:
            return (await c.post(CZAT, json=czat(f"Pisze {OSOBA}, {EMAIL}", stream=True))).text

    wzor = f"Dla <OSOBA_1:dopełniacz> i <EMAIL_1>, żółć 🐢: a < b, {OSOBA}."
    cel = f"Dla Jana Kowalskiego i {EMAIL}, żółć 🐢: a < b, {OSOBA}."
    naglowek("każde cięcie treści (1-30 znaków) razy cięcie bajtów (1, 7, całość), LF i CRLF")
    proby = zle = 0
    for sep in ("\n", "\r\n"):
        for po in range(1, 31):
            for bajty in (1, 7, 10**9):
                proby += 1
                zle += _z_sse(await przez(_sse(wzor, po, sep), bajty)) != (cel, 0)
    print(f"  {proby} strumieni, źle odtworzonych: {zle}")

    naglowek("znak rozdzielający wiersze w treści, surowy w JSON (tak pisze json.dumps bez ASCII)")
    for nazwa, znak in [("U+2028", "\u2028"), ("U+2029", "\u2029"), ("U+0085", "\u0085")]:
        out = await przez(_sse(f"Szanowny <OSOBA_1>,{znak}piszę w sprawie.", 100))
        print(f"  {nazwa}: (treść, zepsute wiersze) = {_z_sse(out)}; surowo: {out[:110]!r}")

    naglowek("stare function_call w strumieniu")
    out = await przez(zdarzenie({"function_call": {"name": "f", "arguments": '{"a":"<OSOBA_1>"}'}}))
    print(f"  {out.strip()}")
    naglowek("tool_calls w strumieniu (wzorzec)")
    wywolanie = {"index": 0, "function": {"arguments": '{"a":"<OSOBA_1>"}'}}
    print(f"  {(await przez(zdarzenie({'tool_calls': [wywolanie]}))).strip()}")
    naglowek("reasoning_details w strumieniu (OpenRouter)")
    out = await przez(zdarzenie({"reasoning_details": [{"type": "t", "text": "To <OSOBA_1>"}]}))
    print(f"  {out.strip()}")
    naglowek("zdarzenie JSON zapisane w dwóch wierszach data:")
    dwa = 'data: {"choices":[{"index":0,\ndata: "delta":{"content":"<OSOBA_1>"}}]}\n\n'
    print(f"  {(await przez(dwa))!r}")
    naglowek("dostawca zignorował stream i odpowiedział zwykłym JSON-em")
    out = await przez(json.dumps(gotowe("Dla <OSOBA_1>")), typ="application/json")
    print(f"  {out!r}")
    naglowek("dostawca zrywa strumień w połowie: czy klient widzi, że odpowiedź nie jest cała")
    pol = zdarzenie({"content": "Dla <OSOBA_1>, kwota 1"}).encode()
    app = bramka(lambda _: httpx.Response(200, stream=Urwany(pol)))
    print(" ", (await wynik(app, "POST", CZAT, json=czat(OSOBA, stream=True))))
    async with klient(app) as c:
        zerwany = (await c.post(CZAT, json=czat(OSOBA, stream=True))).text
    print("  zdarzenie z błędem:", '"error"' in zerwany)
    naglowek("odpowiedź w JSON i wartość z cudzysłowem: całość i strumień")
    firma, wzor_json = 'Zakład "Iskra" Sp. z o.o.', '{"f":"<FIRMA_1>"}'
    zadanie = czat(f"Umowa z {firma}", response_format={"type": "json_object"})
    app = bramka(lambda _: httpx.Response(200, json=gotowe(wzor_json)))
    async with klient(app) as c:
        calosc = (await c.post(CZAT, json=zadanie)).json()["choices"][0]["message"]["content"]
    app = bramka(lambda _: httpx.Response(200, stream=Kawalki(_sse(wzor_json, 4).encode(), 50)))
    async with klient(app) as c:
        w_strumieniu = _z_sse((await c.post(CZAT, json={**zadanie, "stream": True})).text)[0]
    for nazwa, tekst in (("całość", calosc), ("strumień", w_strumieniu)):
        try:
            stan = "dobry JSON" if json.loads(tekst) == {"f": firma} else "inna treść"
        except ValueError:
            stan = "ZEPSUTY JSON"
        print(f"  {nazwa}: {stan}: {tekst}")


# --- serwer ---------------------------------------------------------------------------------------


class Dlugi(httpx.AsyncByteStream):
    """Długi strumień, który liczy, ile zdarzeń dostawca zdążył wysłać."""

    wyslane = 0

    def __init__(self, ile: int, wielkosc: int, co: float) -> None:
        """Zapamiętaj ustawienia."""
        self._ile, self._wielkosc, self._co = ile, wielkosc, co
        Dlugi.wyslane = 0

    async def __aiter__(self) -> AsyncIterator[bytes]:
        """Kolejne kawałki."""
        for _ in range(self._ile):
            await asyncio.sleep(self._co)
            Dlugi.wyslane += 1
            yield zdarzenie({"content": "a" * self._wielkosc}).encode()
        yield b"data: [DONE]\n\n"


async def _atrapa(request: httpx.Request) -> httpx.Response:
    """Dostawca bramki uruchomionej naprawdę: echo, licznik strumienia, długi strumień."""
    if request.method == "GET":
        return httpx.Response(200, json={"wyslane": Dlugi.wyslane, "url": str(request.url)})
    cialo = json.loads(request.content)
    model = cialo.get("model")
    if model == "dlugi":
        return httpx.Response(200, stream=Dlugi(200, 10, 0.02))
    if model == "szeroki":
        return httpx.Response(200, stream=Dlugi(3000, 20_000, 0))
    tresc = str(cialo["messages"][-1]["content"])
    if cialo.get("stream"):
        return httpx.Response(200, stream=Kawalki(_sse(tresc, 3).encode(), 50))
    await asyncio.sleep(0.01)
    return httpx.Response(200, json=gotowe(tresc))


def uruchom(port: int) -> None:
    """Bramka na 127.0.0.1 tak, jak podnosi ją ``polanon-gateway``, tylko z atrapą dostawcy."""
    from polanon.gateway.__main__ import _uvicorn

    adres = os.environ.get("AUDYT_UPSTREAM", DOSTAWCA)
    czas = os.environ.get("AUDYT_CZAS_ZADANIA")
    znane = {pole.name for pole in dataclasses.fields(GatewayConfig)}
    limity = {"request_timeout": float(czas)} if czas and "request_timeout" in znane else {}
    app = bramka(
        _atrapa,
        upstream=adres,
        upstream_key=KLUCZ_DOSTAWCY,
        gateway_key=os.environ.get("AUDYT_KLUCZ_BRAMKI"),
        workers=int(os.environ.get("AUDYT_WORKERS", "1")),
        **limity,
    )
    _uvicorn(app, "127.0.0.1", port)


class Serwer:
    """Bramka w osobnym procesie, z logiem w pliku."""

    def __init__(self, **srodowisko: str) -> None:
        """Zapamiętaj ustawienia."""
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = int(s.getsockname()[1])
        self.plik = Path(tempfile.mkdtemp(prefix="polanon-r04-")) / "bramka.log"
        with self.plik.open("wb") as log:
            self.proces = subprocess.Popen(  # noqa: S603 - ten sam skrypt
                [sys.executable, __file__, "uruchom", str(self.port)],
                stderr=log,
                stdout=log,
                env={**os.environ, **srodowisko},
            )
        self.url = f"http://127.0.0.1:{self.port}"
        for _ in range(200):
            try:
                httpx.get(self.url + "/health")
                return
            except httpx.HTTPError:
                time.sleep(0.1)
        raise RuntimeError("bramka nie wstała")

    def __enter__(self) -> Serwer:
        """Działający serwer."""
        return self

    def __exit__(self, *_: object) -> None:
        """Zatrzymaj serwer."""
        self.proces.terminate()
        self.proces.wait()

    def pamiec(self, pole: str = "VmRSS") -> float:
        """Pamięć procesu bramki w MB."""
        for wiersz in Path(f"/proc/{self.proces.pid}/status").read_text().splitlines():
            if wiersz.startswith(pole + ":"):
                return int(wiersz.split()[1]) / 1024
        return 0.0

    def surowo(self, dane: bytes, czekaj: float = 2.0) -> str:
        """Bajty wprost do gniazda i początek tego, co wróciło."""
        with socket.create_connection(("127.0.0.1", self.port)) as s:
            s.sendall(dane)
            s.settimeout(czekaj)
            odp = b""
            try:
                while kawalek := s.recv(65536):
                    odp += kawalek
            except TimeoutError:
                return f"{odp[:300]!r} (połączenie wciąż otwarte)"
            except ConnectionError:
                pass
            return repr(odp[:300])


def _wyslane(serwer: Serwer) -> int:
    return int(httpx.get(serwer.url + "/v1/models").json()["wyslane"])


async def _rownolegle(s: Serwer, procesy: int) -> None:
    """50 rund po 20 żądań naraz, każde z własnym adresem e-mail."""
    naglowek(f"20 równoległych, na zmianę ze strumieniem, --workers {procesy}")
    start_mb = s.pamiec()
    pomieszane = zapytan = 0
    async with httpx.AsyncClient(base_url=s.url, timeout=60) as c:

        async def jedno(nr: int) -> bool:
            tresc = f"Pisze {OSOBA}, osoba{nr}@example.com, sprawa nr {nr}"
            r = await c.post(CZAT, json=czat(tresc, stream=bool(nr % 2)))
            wrocilo = _z_sse(r.text)[0] if nr % 2 else r.json()["choices"][0]["message"]["content"]
            return bool(wrocilo == tresc)

        for runda in range(50):
            wyniki = await asyncio.gather(*(jedno(runda * 20 + i) for i in range(20)))
            zapytan += len(wyniki)
            pomieszane += wyniki.count(False)
            if runda == 4:
                start_mb = s.pamiec()
    print(f"  {zapytan} żądań, błędnych lub cudzych odpowiedzi: {pomieszane}")
    print(f"  RSS po 100 żądaniach {start_mb:.0f} MB, po {zapytan}: {s.pamiec():.0f} MB")


async def serwer() -> None:
    """Prawdziwy serwer HTTP: równoległość, powolny klient, surowe HTTP, logi."""
    haslo = {
        "AUDYT_UPSTREAM": "https://operator:atrapa-hasla@dostawca.example/v1",
        "AUDYT_CZAS_ZADANIA": "5",
    }
    with Serwer(**haslo) as s:
        await _rownolegle(s, 1)

        naglowek("klient rozłącza się po pierwszym zdarzeniu strumienia (200 zdarzeń co 20 ms)")
        async with httpx.AsyncClient(base_url=s.url, timeout=60) as c:  # noqa: SIM117
            async with c.stream("POST", CZAT, json=czat(model="dlugi", stream=True)) as r:
                start = time.perf_counter()
                async for _ in r.aiter_raw():
                    break
                print(f"  pierwsze zdarzenie po {time.perf_counter() - start:.3f} s")
        przed = _wyslane(s)
        await asyncio.sleep(6)
        print(f"  dostawca wysłał w chwili rozłączenia {przed}, po 6 s {_wyslane(s)} z 200")

        naglowek("klient nie czyta strumienia (3000 zdarzeń po 20 KB = 60 MB)")
        mb = s.pamiec()
        cialo = json.dumps(czat(model="szeroki", stream=True)).encode()
        glowa = (
            f"POST {CZAT} HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
            f"Content-Length: {len(cialo)}\r\n\r\n"
        )
        with socket.create_connection(("127.0.0.1", s.port)) as g:
            g.sendall(glowa.encode() + cialo)
            await asyncio.sleep(4)
            print(f"  dostawca oddał {_wyslane(s)} z 3000, RSS {mb:.0f} -> {s.pamiec():.0f} MB")

        naglowek("200 połączeń, które nigdy nie kończą żądania (limit czasu, jeśli jest: 5 s)")
        glowa = f"POST {CZAT} HTTP/1.1\r\nHost: x\r\nContent-Length: 1000\r\n"
        for nazwa, poczatek in (("bez reszty treści", glowa + "\r\n{"), ("bez końca głowy", glowa)):
            gniazda = []
            for _ in range(200):
                g = socket.create_connection(("127.0.0.1", s.port))
                g.sendall(poczatek.encode())
                gniazda.append(g)
            await asyncio.sleep(8)
            otwarte = 0
            for g in gniazda:
                g.setblocking(False)
                try:
                    while g.recv(4096):
                        pass
                except BlockingIOError:
                    otwarte += 1
                except ConnectionError:
                    pass
            zdrowie = httpx.get(s.url + "/health").status_code
            print(f"  {nazwa}: po 8 s otwartych {otwarte} z 200; /health: {zdrowie}")
            for g in gniazda:
                g.close()

        naglowek("surowe HTTP")
        dobre = json.dumps(czat()).encode()
        post = f"POST {CZAT} HTTP/1.1\r\nHost: x\r\n"
        proby = {
            "Content-Length większy od ciała": post + f"Content-Length: {len(dobre) + 50}\r\n\r\n",
            "Content-Length mniejszy": post + f"Content-Length: {len(dobre) - 5}\r\n\r\n",
            "dwa różne Content-Length": post + "Content-Length: 5\r\nContent-Length: 9\r\n\r\n",
            "Content-Length i chunked": (
                post
                + "Content-Length: 5\r\nTransfer-Encoding: chunked\r\n\r\n"
                + f"{len(dobre):x}\r\n"
            ),
        }
        for nazwa, poczatek in proby.items():
            odp = s.surowo(poczatek.encode() + dobre + b"\r\n0\r\n\r\n")
            print(f"  {nazwa}: {odp}")

        httpx.post(s.url + CZAT, json=czat(f"Pisze {OSOBA}, {EMAIL}"))
        httpx.get(s.url + f"/v1/models?api_key=atrapa-w-adresie&u={EMAIL}")
        httpx.get(s.url + "/v1/models?after=atrapa-w-adresie")
        httpx.get(s.url + "/v1/x%0A2026-01-01 00:00:00 polanon.gateway POST /sfalszowany -> 200")
        httpx.post(s.url + CZAT, content=b'{"messages":[{"role":"user","content":"\\ud83d"}]}')
        time.sleep(0.5)
        log = s.plik.read_text()
    with Serwer(AUDYT_WORKERS="2") as s:
        await _rownolegle(s, 2)
    with Serwer(AUDYT_KLUCZ_BRAMKI=KLUCZ_BRAMKI) as s:
        naglowek("bez klucza bramki, zapowiedziane 9 MB, wysłany 1 bajt")
        print(" ", s.surowo((post + "Content-Length: 9000000\r\n\r\n{").encode()))
    naglowek("log: wiersze")
    ogon = log.splitlines()
    pierwszy = max(i for i, w in enumerate(ogon) if "PERSON" in w)
    for wiersz in [*ogon[pierwszy - 1 : pierwszy + 12], "  [...]", *ogon[-3:]]:
        print("  |", wiersz[:170])
    for co in (OSOBA, EMAIL, KLUCZ_DOSTAWCY, "atrapa-hasla", "atrapa-w-adresie", "Traceback"):
        print(f"  w logu {co!r}: {log.count(co)}")


# --- pamięć ---------------------------------------------------------------------------------------


async def pamiec() -> None:
    """Szczyt pamięci i zajęcie bramki przez jedno żądanie poniżej limitu 10 MB."""
    mb = 1024 * 1024
    poczatek = b'{"messages":[{"role":"user","content":"ok"}],"x":['
    proby = {
        "9 MB pustych tablic": poczatek + b"[]," * (3 * mb) + b"[]]}",
        "100 tys. pustych tablic, tuż pod limitem": poczatek + b"[]," * 100_000 + b"[]]}",
        "1 MB zwykłego tekstu": json.dumps(
            czat("Umowa została podpisana w siedzibie spółki. " * 24_000)
        ).encode(),
    }
    for nazwa, tresc in proby.items():
        with Serwer() as s:
            httpx.post(s.url + CZAT, json=czat())
            przed = s.pamiec()

            async def drugi(url: str) -> tuple[float, float]:
                await asyncio.sleep(1)
                async with httpx.AsyncClient(timeout=120) as c:
                    start = time.perf_counter()
                    await c.get(url + "/health")
                    zdrowie = time.perf_counter() - start
                    await c.post(url + CZAT, json=czat())
                    return zdrowie, time.perf_counter() - start

            async with httpx.AsyncClient(timeout=120) as c:
                start = time.perf_counter()
                wielkie, (zdrowie, male) = await asyncio.gather(
                    c.post(s.url + CZAT, content=tresc), drugi(s.url)
                )
                calosc = time.perf_counter() - start
            print(
                f"  {nazwa} ({len(tresc) / mb:.1f} MB): kod {wielkie.status_code}, całość "
                f"{calosc:.1f} s; RSS {przed:.0f} MB, szczyt {s.pamiec('VmHWM'):.0f} MB; w trakcie "
                f"/health czekało {zdrowie:.1f} s, małe żądanie innego klienta {male:.1f} s"
            )


CZESCI = {
    "naglowki": naglowki,
    "sciezki": sciezki,
    "pola": pola,
    "ksztalty": ksztalty,
    "bledy": bledy,
    "klucze": klucze,
    "strumien": strumien,
    "serwer": serwer,
    "pamiec": pamiec,
}

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "uruchom":
        uruchom(int(sys.argv[2]))
    elif len(sys.argv) == 2 and sys.argv[1] in CZESCI:
        asyncio.run(CZESCI[sys.argv[1]]())
    else:
        sys.exit(__doc__)
