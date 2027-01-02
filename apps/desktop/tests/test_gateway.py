"""The gateway for other tools, inside the app, against an invented provider. All data is invented.

The client here is no tool of anybody's: it sends what Claude Code and OpenAI's clients send.
"""

import contextlib
import http.client
import json
import logging
import re
import socket
import sys
import threading
import time
from dataclasses import replace

import pytest
from fake_ai import KEY, MemoryStore

from polanon_desktop import _connections
from polanon_desktop import gateway as module
from polanon_desktop import provider as ai
from polanon_desktop.self_test import Client
from polanon_desktop.server import Server
from polanon_desktop.vault import Vault

TEXT = "Odpisz Janowi Kowalskiemu, PESEL 50810112354, tel. 600 100 200."
SECRETS = ("Kowalski", "50810112354", "600 100 200")
PATHS = {"openai": "/v1/chat/completions", "anthropic": "/v1/messages"}


@pytest.fixture(autouse=True)
def _own_port(monkeypatch):
    """A PolAnon that runs on this computer may have the usual port."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        monkeypatch.setattr(module, "USUAL_PORT", free.getsockname()[1])


@pytest.fixture
def store():
    return MemoryStore()


@pytest.fixture
def start(engine, fake, tmp_path, store):
    running = []

    def run(vault=None):
        vault = vault or Vault("test", store)
        running.append(Server(load=lambda: engine, data=tmp_path / "data", vault=vault))
        client = Client(running[-1])
        client.server = running[-1]
        running[-1].loaded.wait(60)
        return client

    yield run
    for one in running:
        one.close()


def connect(client, name="openai"):
    account = {"provider": name, "key": KEY, "base": ""}
    client.job("chat/check", **account)
    client.job("chat/save", model="model-a", **account)
    return client


def switch_on(client, name="openai"):
    return connect(client, name).job("chat/gatewayStart", provider=name)


def call(port, path, body, headers=None, method="POST"):
    """What a tool does."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        written = json.dumps(body).encode() if body is not None else None
        kind = {"Content-Type": "application/json"}
        connection.request(method, path, written, {**kind, **(headers or {})})
        answer = connection.getresponse()
        return answer.status, answer.read().decode()
    finally:
        connection.close()


def ask(view, kind="openai", *, stream=True, header="bearer", text=TEXT):
    key = view["key"]
    headers = {"Authorization": f"Bearer {key}"} if header == "bearer" else {"x-api-key": key}
    body = {"model": "model-a", "stream": stream, "messages": [{"role": "user", "content": text}]}
    if kind == "anthropic":
        headers["anthropic-version"] = "2023-06-01"
        body["max_tokens"] = 100
    return call(view["port"], PATHS[kind], body, headers)


def text_of(answer, kind, stream):
    """The text of an answer, in the shape of either API."""
    if not stream:
        whole = json.loads(answer)
        if kind == "anthropic":
            return "".join(block["text"] for block in whole["content"])
        return whole["choices"][0]["message"]["content"]
    found = ""
    for line in answer.splitlines():
        if not line.startswith("data: {"):
            continue
        event = json.loads(line.removeprefix("data: "))
        if kind == "anthropic":
            found += event.get("delta", {}).get("text", "")
        else:
            found += "".join(c["delta"].get("content") or "" for c in event["choices"])
    return found


def refuses(port):
    with socket.socket() as tried:
        tried.settimeout(2)
        return tried.connect_ex(("127.0.0.1", port)) != 0


def word(client, job, **fields):
    with pytest.raises(RuntimeError) as caught:
        client.job(job, **fields)
    return str(caught.value)


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize("kind", ["openai", "anthropic"])
def test_a_call_goes_masked_and_its_answer_comes_back_restored(start, fake, kind, stream):
    fake.streams = stream
    view = switch_on(start(), kind)
    status, answer = ask(view, kind, stream=stream)
    assert status == 200
    assert text_of(answer, kind, stream) == f"Rozumiem: {TEXT}"
    for secret in SECRETS:
        assert secret not in fake.everything()
    assert "<OSOBA_1" in json.dumps(fake.asked()[-1], ensure_ascii=False)


def test_a_tools_result_and_its_arguments(start, fake):
    """What a coding tool sends most of: the files it read."""
    fake.streams = False
    view = switch_on(start(), "anthropic")
    told = {"type": "tool_result", "tool_use_id": "t1", "content": TEXT}
    used = {"type": "tool_use", "id": "t1", "name": "Read", "input": {"path": "src/main.py"}}
    messages = [
        {"role": "user", "content": "Przeczytaj plik."},
        {"role": "assistant", "content": [used]},
        {"role": "user", "content": [told]},
    ]
    fake.reply = lambda said: "Gotowe."
    body = {"model": "model-a", "max_tokens": 9, "messages": messages}
    path = "/v1/messages?beta=true"
    status, _ = call(view["port"], path, body, {"x-api-key": view["key"]})
    assert status == 200
    for secret in SECRETS:
        assert secret not in fake.everything()
    assert "src/main.py" in fake.everything()


def test_it_is_off_until_it_is_switched_on_and_after(start):
    client = start()
    view = client.job("chat/gateway")
    assert (view["on"], view["key"]) == (False, "")
    assert refuses(view["port"])
    view = switch_on(client)
    assert view["on"]
    assert not refuses(view["port"])
    assert call(view["port"], "/health", None, method="GET")[0] == 200
    assert client.job("chat/gatewayStop")["on"] is False
    assert refuses(view["port"])
    assert client.job("chat/gatewayStop")["on"] is False


def test_it_listens_on_this_computer_alone(start):
    client = start()
    switch_on(client)
    assert client.server.chat.gateway._running._socket.getsockname()[0] == "127.0.0.1"


@pytest.mark.parametrize("given", ["", "Bearer wrong", f"Bearer {KEY}", "key"])
def test_without_its_key_nothing_goes_on(start, fake, given):
    view = switch_on(start())
    before = len(fake.requests)
    headers = {"Authorization": given} if given else {}
    if given == "key":
        headers = {"Authorization": view["key"]}  # not a bearer token
    body = {"model": "model-a", "messages": [{"role": "user", "content": TEXT}]}
    assert call(view["port"], PATHS["openai"], body, headers)[0] == 401
    assert len(fake.requests) == before


def test_either_header_opens_it_and_neither_goes_on(start, fake):
    view = switch_on(start(), "anthropic")
    for header in ("bearer", "x-api-key"):
        assert ask(view, "anthropic", header=header)[0] == 200
    assert view["key"] not in fake.everything()


def test_a_web_page_gets_nothing(start, fake):
    """Not even the app's own: the gateway names no origin."""
    client = start()
    view = switch_on(client)
    before = len(fake.requests)
    for origin in (client.server.address, "https://example.com", "null"):
        headers = {"Authorization": f"Bearer {view['key']}", "Origin": origin}
        body = {"model": "model-a", "messages": []}
        assert call(view["port"], PATHS["openai"], body, headers)[0] == 403
        assert call(view["port"], PATHS["openai"], None, headers, "OPTIONS")[0] == 403
    assert len(fake.requests) == before


def test_the_key_of_the_ai_stays_in_the_store(start, fake, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    client = start()
    views = [switch_on(client), client.job("chat/state"), client.job("chat/gateway")]
    ask(views[0])
    fake.error = {"error": {"message": f"bad key {KEY}"}}
    fake.status = 401
    status, answer = ask(views[0])
    assert status == 401
    written = b"".join(f.read_bytes() for f in (tmp_path / "data").rglob("*") if f.is_file())
    for held in (json.dumps(views), answer, caplog.text, written.decode("utf-8", "replace")):
        assert KEY not in held
    assert views[0]["key"].encode() not in written
    assert views[0]["key"] not in caplog.text
    for secret in SECRETS:
        assert secret not in caplog.text
        assert secret.encode() not in written


def test_it_counts_calls(start, fake):
    client = start()
    view = switch_on(client)
    ask(view)
    ask(view)
    call(view["port"], PATHS["openai"], {"messages": []})
    call(view["port"], "/health", None, method="GET")
    view = client.job("chat/gateway")
    assert (view["answered"], view["failed"]) == (2, 1)


def test_the_key_and_the_port_are_the_same_after_a_restart(start):
    client = start()
    first = switch_on(client)
    client.server.close()
    assert refuses(first["port"])
    client = start()
    view = client.job("chat/gateway")
    assert (view["on"], view["provider"]) == (False, "openai")
    again = client.job("chat/gatewayStart", provider="openai")
    assert (again["key"], again["port"], again["moved"]) == (first["key"], first["port"], 0)


def test_closing_the_app_breaks_an_answer_off(start, fake):
    client = start()
    view = switch_on(client)
    fake.hold.clear()
    asked = len(fake.requests)

    def wait():
        with contextlib.suppress(OSError, http.client.HTTPException):
            ask(view)

    waiting = threading.Thread(target=wait, daemon=True)
    waiting.start()
    until = time.monotonic() + 20
    while len(fake.requests) == asked and time.monotonic() < until:
        time.sleep(0.02)
    began = time.monotonic()
    client.server.close()
    assert time.monotonic() - began < 8
    assert refuses(view["port"])
    assert not [t for t in threading.enumerate() if t.name == "polanon-gateway"]


def test_a_port_that_is_taken_is_not_shared(start):
    client = start()
    with socket.socket() as other:
        other.bind(("127.0.0.1", module.USUAL_PORT))
        other.listen()
        view = switch_on(client)
        assert view["port"] != module.USUAL_PORT
        assert view["moved"] == module.USUAL_PORT
        assert ask(view)[0] == 200


def test_a_new_key_shuts_the_old_one_out(start):
    client = start()
    old = switch_on(client)
    new = client.job("chat/gatewayKey")
    assert new["on"]
    assert new["port"] == old["port"]
    assert new["key"] != old["key"]
    assert ask(old)[0] == 401
    assert ask(new)[0] == 200


def test_it_goes_with_the_ai_it_uses(start, fake):
    client = start()
    view = switch_on(client)
    connect(client, "openrouter")
    client.job("chat/forget", provider="openrouter")
    assert client.job("chat/gateway")["on"]
    fake.key = "another-invented-key-0123456789"
    account = {"provider": "openai", "key": fake.key, "base": ""}
    client.job("chat/check", **account)
    client.job("chat/save", model="model-a", **account)
    assert ask(view)[0] == 200
    client.job("chat/forget", provider="openai")
    assert client.job("chat/gateway")["on"] is False
    assert refuses(view["port"])
    assert word(client, "chat/gatewayStart", provider="openai") == "not_connected"


def test_deleting_all_data_takes_it_along(start, store):
    client = start()
    view = switch_on(client)
    client.job("chat/forgetEverything")
    assert refuses(view["port"])
    assert store.secrets == {}
    assert client.job("chat/gateway")["key"] == ""


def test_it_says_why_it_does_not_start(start, store, monkeypatch):
    client = start()
    assert word(client, "chat/gatewayStart", provider="nobody") == "no_provider"
    assert word(client, "chat/gatewayStart", provider="openai") == "not_connected"
    connect(client)
    monkeypatch.setattr(module, "_START_SECONDS", 0)
    assert word(client, "chat/gatewayStart", provider="openai") == "gateway"
    assert client.job("chat/gateway")["on"] is False
    store.broken = True
    assert word(client, "chat/gatewayStart", provider="openai") == "store"


def test_a_local_model_needs_no_key(start, fake):
    fake.key = ""
    client = start()
    client.job("chat/check", provider="ollama", key="", base="")
    client.job("chat/save", model="model-a", provider="ollama", key="", base="")
    view = client.job("chat/gatewayStart", provider="ollama")
    assert ask(view)[0] == 200
    sent = fake.requests[-1][2]
    assert not {"authorization", "x-api-key"} & {name.lower() for name in sent}


def test_no_proxy_of_the_system_is_used(start, monkeypatch):
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "all_proxy"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    monkeypatch.setenv("NO_PROXY", "")
    assert ask(switch_on(start()))[0] == 200


def test_it_may_look_up_its_ai_and_nobody_else(start, fake, monkeypatch):
    """The audit hook of the app stays on. Here a name is looked up that is not this computer."""
    client = connect(start())
    at = ai.Address(False, "ai.example.com", fake.port, "/v1")
    to = ai.Connection(ai.PROVIDERS["openai"], at, KEY)
    monkeypatch.setattr(client.server.chat.accounts, "saved", lambda name: to)
    real, looked_up = socket.getaddrinfo, []

    def invented(host, *rest, **more):
        """What the system would be asked, which the hook hears of; the name leads to the fake."""
        name = host.decode() if isinstance(host, bytes) else host
        if name != "127.0.0.1":
            looked_up.append(name)
            sys.audit("socket.getaddrinfo", name, *rest)
        return real("127.0.0.1", *rest, **more)

    monkeypatch.setattr(socket, "getaddrinfo", invented)
    assert ask(client.job("chat/gatewayStart", provider="openai"))[0] == 200
    assert set(looked_up) == {"ai.example.com"}
    assert _connections.count() == 0
    with pytest.raises(PermissionError):
        socket.getaddrinfo("ai.example.com", fake.port)  # this thread was allowed nothing

    def elsewhere():
        _connections.allow("ai.example.com", fake.port)
        with pytest.raises(PermissionError):
            sys.audit("socket.getaddrinfo", "other.example.com", 443)
        with pytest.raises(PermissionError):
            sys.audit("socket.connect", None, ("192.0.2.1", fake.port + 1))
        done.append(True)

    done = []
    thread = threading.Thread(target=elsewhere)
    thread.start()
    thread.join()
    assert done


def test_the_shape_of_the_key(start):
    assert re.fullmatch(r"polanon-[\w-]{43}", switch_on(start())["key"])


def test_an_encrypted_connection_checks_the_certificate(start, fake, monkeypatch):
    """The fake speaks plain HTTP, so an https address of it must fail and send nothing."""
    client = connect(start())
    provider = ai.PROVIDERS["openai"]
    at = replace(ai.address(fake.base), secure=True)
    monkeypatch.setattr(
        client.server.chat.accounts, "saved", lambda name: ai.Connection(provider, at, KEY)
    )
    before = len(fake.requests)
    view = client.job("chat/gatewayStart", provider="openai")
    assert ask(view)[0] == 502
    assert len(fake.requests) == before
