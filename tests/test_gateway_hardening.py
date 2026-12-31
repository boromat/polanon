"""The gateway against hostile clients and failing providers; each test names its audit finding."""

import asyncio
import json
import logging
import time

import pytest

httpx = pytest.importorskip("httpx")

from polanon import Anonymizer, MaskedTurn, default_guards  # noqa: E402
from polanon.gateway.__main__ import main  # noqa: E402
from polanon.gateway.app import Gateway, GatewayConfig  # noqa: E402

ANONYMIZER = Anonymizer(default_guards(with_ner=False))
EMAIL = "jan.testowy@example.com"
FIRM = 'Zakład "Iskra" Sp. z o.o.'
KEY = "sk-operator/atrapa-0123456789"
CHAT = "/v1/chat/completions"
SSE = {"content-type": "text/event-stream"}


def gateway(provider, **config):
    config.setdefault("upstream", "https://provider.test/v1")
    transport = httpx.MockTransport(provider)
    return Gateway(ANONYMIZER, GatewayConfig(**config), transport=transport)


async def call(
    provider, body=None, path=CHAT, *, method="POST", headers=None, content=None, **conf
):
    """One call through a gateway: what the client gets, and every request the provider got."""
    sent = []

    def recording(request):
        sent.append(request)
        return provider(request) if callable(provider) else provider

    transport = httpx.ASGITransport(app=gateway(recording, **conf))
    async with httpx.AsyncClient(transport=transport, base_url="http://gw") as client:
        given = {"content": content} if content is not None else {"json": body}
        return await client.request(method, path, headers=headers, **given), sent


def chat(content="Hej.", **fields):
    return {"model": "m", "messages": [{"role": "user", "content": content}], **fields}


def answer(content="ok"):
    return httpx.Response(200, json={"choices": [{"index": 0, "message": {"content": content}}]})


def events(*chunks, end="data: [DONE]\n\n"):
    body = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks) + end
    return httpx.Response(200, headers=SSE, content=body.encode())


def delta(**fields):
    return {"id": "s", "choices": [{"index": 0, "delta": fields}]}


def data_of(response):
    lines = [line[6:] for line in response.text.splitlines() if line.startswith("data: {")]
    return [json.loads(line) for line in lines]


# --- A42, A43: what leaves in clear ---------------------------------------------------------------


@pytest.mark.parametrize("unsupported", ["refuse", "pass"])
@pytest.mark.parametrize(
    "body",
    [
        {"input": [{"type": "function_call", "name": "f", "arguments": {"a": EMAIL}}]},
        {"input": [{"type": "function_call_output", "call_id": "1", "output": {"a": EMAIL}}]},
        {"input": [{"role": "user", "content": {"type": "input_text", "text": EMAIL}}]},
        {"input": [{"type": "reasoning", "content": EMAIL}]},
        {"input": [{"type": "reasoning", "summary": {"text": EMAIL}}]},
        {"input": [{"type": "function_call", "arguments": "{}", "output": EMAIL}]},
        {"input": "ok", "instructions": [{"role": "developer", "content": EMAIL}]},
        {"input": "ok", "prompt": EMAIL},
        {"input": "ok", "tools": [EMAIL]},
    ],
)
async def test_a42_a_responses_field_is_masked_in_any_shape(body, unsupported):
    response, [sent] = await call(answer(), body, "/v1/responses", unsupported=unsupported)
    assert response.status_code == 200
    assert EMAIL not in sent.content.decode()
    assert "<EMAIL_1>" in sent.content.decode()


async def test_a42_the_note_joins_instructions_given_as_a_list():
    told = [{"role": "developer", "content": "Bądź zwięzły."}]
    _, [sent] = await call(answer(), {"input": "ok", "instructions": told}, "/v1/responses")
    first, note = json.loads(sent.content)["instructions"]
    assert first == told[0]
    assert note["role"] == "developer"
    refused, sent = await call(answer(), {"input": "ok", "instructions": 5}, "/v1/responses")
    assert (refused.status_code, sent) == (400, [])


async def test_a42_a_single_image_as_content_is_refused_or_left_out():
    body = {"input": [{"role": "user", "content": {"type": "input_image", "image_url": "u"}}]}
    refused, sent = await call(answer(), body, "/v1/responses")
    assert (refused.status_code, sent) == (400, [])
    _, [sent] = await call(answer(), body, "/v1/responses", unsupported="drop")
    assert json.loads(sent.content)["input"] == [{"role": "user", "content": ""}]


@pytest.mark.parametrize("path", [CHAT, "/v1/messages"])
@pytest.mark.parametrize(
    "message",
    [
        {"content": [{"type": "text", "text": "x", "output": EMAIL}]},
        {"content": [{"type": "tool_use", "input": {}, "content": EMAIL}]},
        {"content": "ok", "reasoning": {"text": EMAIL}},
        {"content": "ok", "reasoning_details": [EMAIL]},
        {"content": "ok", "reasoning_details": {"text": EMAIL}},
        {"content": "ok", "refusal": [EMAIL]},
        {"content": "ok", "function_call": EMAIL},
        {"content": "ok", "audio": {"id": "audio_1", "transcript": EMAIL}},
    ],
)
async def test_a42_a_known_name_in_a_place_that_lacks_it_is_masked(path, message):
    body = {"messages": [{"role": "assistant", **message}]}
    response, [sent] = await call(answer(), body, path)
    assert response.status_code == 200
    assert EMAIL not in sent.content.decode()


@pytest.mark.parametrize(
    ("path", "body"),
    [
        (
            "/v1/messages",
            chat([{"type": "document", "source": {"type": "text", "data": f"Pisze {EMAIL}"}}]),
        ),
        ("/v1/messages", chat([{"type": "document", "source": {"type": "text", "data": EMAIL}}])),
        (
            "/v1/messages",
            chat([{"type": "search_result", "content": [{"type": "text", "text": EMAIL}]}]),
        ),
        ("/v1/responses", {"input": [{"type": "mcp_call", "name": "f", "output": EMAIL}]}),
        (
            "/v1/responses",
            {"input": [{"type": "mcp_call", "name": "f", "arguments": json.dumps({"a": EMAIL})}]},
        ),
        (
            CHAT,
            {
                "messages": [
                    {
                        "role": "assistant",
                        "tool_calls": [{"type": "custom", "custom": {"name": "f", "input": EMAIL}}],
                    }
                ]
            },
        ),
        (CHAT, chat([{"type": "file", "file": {"file_data": f"data:text/plain,{EMAIL}"}}])),
    ],
)
async def test_a43_text_is_masked_in_what_the_gateway_passes(path, body):
    _, [sent] = await call(answer(), body, path, unsupported="pass")
    assert EMAIL not in sent.content.decode()
    assert "<EMAIL_1>" in sent.content.decode()


def test_a43_a_file_passes_as_it_is_with_its_address_and_name():
    pdf = {"type": "base64", "media_type": "application/pdf", "data": "JVBERi0xLjQK"}
    blocks = [
        {"type": "document", "source": pdf},
        {"type": "input_image", "image_url": "https://example.com/a.png", "detail": "high"},
        {
            "type": "file",
            "file": {"filename": "umowa nr 5.pdf", "file_data": "data:a/b;base64,AA="},
        },
        {"type": "input_audio", "input_audio": {"data": "UklGRg==", "format": "wav"}},
    ]
    turn = MaskedTurn(ANONYMIZER, unknown_blocks="keep")
    [masked] = turn.mask_messages([{"role": "user", "content": blocks}])
    assert masked["content"] == blocks
    assert turn.mapping == {}


# --- A48, A54: limits -----------------------------------------------------------------------------


async def test_a48_a_small_request_of_very_many_values_is_refused():
    head = b'{"messages":[{"role":"user","content":"ok"}],"x":['
    response, sent = await call(answer(), content=head + b"[]," * 300_000 + b"[]]}")
    assert (response.status_code, response.json()["error"]["code"]) == (413, "too_large")
    assert sent == []


async def test_a48_a_long_text_full_of_brackets_is_not_taken_for_many_values():
    response, [_] = await call(answer(), chat('[a], \\" {b} ' * 60_000), max_body=2_000_000)
    assert response.status_code == 200


async def test_a48_a_string_that_never_ends_is_refused_in_linear_time():
    started = time.perf_counter()
    response, _ = await call(answer(), content=b'{"a":"' + b'\\"[,' * 500_000)
    assert response.json()["error"]["code"] == "invalid_json"
    assert time.perf_counter() - started < 5


async def test_a48_one_call_more_than_allowed_is_told_to_come_back():
    arrived, release = asyncio.Event(), asyncio.Event()

    async def slow(request):
        arrived.set()
        await release.wait()
        return answer()

    app = gateway(slow, max_calls=1)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://gw") as client:
        first = asyncio.create_task(client.post(CHAT, json=chat()))
        await arrived.wait()
        second = await client.post(CHAT, json=chat())
        health = await client.get("/health")
        release.set()
        assert (await first).status_code == 200
        assert (await client.post(CHAT, json=chat())).status_code == 200
    assert (second.status_code, second.json()["error"]["code"]) == (503, "busy")
    assert second.headers["retry-after"] == "1"
    assert health.status_code == 200


async def test_a48_the_requests_held_at_once_have_a_limit_of_bytes():
    release, waiting = asyncio.Event(), []

    async def slow(request):
        waiting.append(1)
        await release.wait()
        return answer()

    app = gateway(slow, max_body=1000)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://gw") as client:
        body = chat("a" * 800)
        calls = [asyncio.create_task(client.post(CHAT, json=body)) for _ in range(20)]
        while len(waiting) + sum(task.done() for task in calls) < 20:
            await asyncio.sleep(0.01)
        release.set()
        codes = [task.result().status_code for task in await _all(calls)]
        assert (await client.post(CHAT, json=body)).status_code == 200
    assert 8 <= codes.count(200) <= 12
    assert codes.count(503) == 20 - codes.count(200)


async def _all(tasks):
    await asyncio.gather(*tasks)
    return tasks


@pytest.mark.parametrize("field", ["max_calls", "max_body", "request_timeout"])
def test_a48_a_limit_of_nothing_is_refused(field):
    with pytest.raises(ValueError, match="more than zero"):
        GatewayConfig(**{field: 0})


async def asgi(app, receive, path=CHAT):
    """A call made straight to the application, for a client that misbehaves."""
    sent = []

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": "POST", "path": path, "headers": []}
    await asyncio.wait_for(app(scope, receive, send), 10)
    return sent


async def test_a54_a_request_that_does_not_come_is_answered_and_its_connection_closed():
    messages = [{"type": "http.request", "body": b"{", "more_body": True}]

    async def receive():
        if messages:
            return messages.pop()
        return await asyncio.Event().wait()

    start, _ = await asgi(gateway(answer(), request_timeout=0.05), receive)
    assert start["status"] == 408
    assert (b"connection", b"close") in start["headers"]


# --- A50, A56, A148, A149: addresses, headers and the log -----------------------------------------


async def test_a50_a_path_cannot_write_a_line_of_the_log(caplog):
    caplog.set_level(logging.INFO, logger="polanon.gateway")
    await call(answer(), path="/v1/x%0A2026-01-01 POST /forged -> 200", method="GET")
    [record] = [record for record in caplog.records if "404" in record.getMessage()]
    assert "\n" not in record.getMessage()


def test_a50_the_server_writes_no_access_log():
    pytest.importorskip("uvicorn")
    from polanon.gateway._server import server_config

    app = Gateway(ANONYMIZER, GatewayConfig())
    assert server_config(app, "127.0.0.1", 0).access_log is False


def test_the_server_reads_its_limits_through_a_middleware():
    """A wrapper that records calls has no configuration: 0.6.0 would not start behind one."""
    pytest.importorskip("uvicorn")
    from polanon.gateway._server import server_config

    class Middleware:
        def __init__(self, app):
            self.app = app

        async def __call__(self, scope, receive, send):
            await self.app(scope, receive, send)

    app = Gateway(ANONYMIZER, GatewayConfig(request_timeout=7.0, max_calls=3))
    protocol = server_config(Middleware(Middleware(app)), "127.0.0.1", 0).http
    assert (protocol.seconds, protocol.most) == (7.0, 12)
    bare = server_config(lambda scope, receive, send: None, "127.0.0.1", 0).http
    assert (bare.seconds, bare.most) == (60.0, 400)


async def test_a_body_handed_out_again_does_not_take_the_event_loop():
    """A middleware that replays the body answers receive() at once, forever."""
    from polanon.gateway.app import _disconnected

    asked = 0

    async def receive():
        nonlocal asked
        asked += 1
        return {"type": "http.request", "body": b"", "more_body": False}

    watching = asyncio.create_task(_disconnected(receive))
    await asyncio.sleep(0.3)  # reached only when the watcher lets other tasks run
    watching.cancel()
    await asyncio.gather(watching, return_exceptions=True)
    assert 1 <= asked < 50


def test_an_event_of_many_lines_is_read_in_linear_time():
    """Every "data:" line joined and parsed all the lines before it: 20,000 took a minute."""
    from polanon.gateway.app import _ChatEvents

    events = _ChatEvents({})
    started = time.perf_counter()
    for _ in range(20_000):
        assert events.line('data: {"a":') == []
    assert time.perf_counter() - started < 5


def test_an_event_without_its_blank_line_still_ends_at_the_next_one():
    from polanon.gateway.app import _ChatEvents

    events = _ChatEvents({})
    first = 'data: {"id": "s1", "choices": [{"index": 0, "delta": {"content": "a"}}]}'
    assert events.line(first) == []
    out = b"".join(events.line(first.replace('"a"', '"b"')))
    assert out.startswith(b"data: ")
    assert b'"a"' in out
    assert b'"b"' not in out


async def test_a56_the_parameters_an_api_reads_go_on_and_are_not_logged(caplog):
    caplog.set_level(logging.INFO)
    upstream = "https://provider.test/v1?key=operator-key&api-version=1"
    _, [sent] = await call(answer(), chat(), f"{CHAT}?beta=true&api-version=9", upstream=upstream)
    assert sent.url.path == CHAT
    assert dict(sent.url.params) == {"key": "operator-key", "api-version": "1", "beta": "true"}
    _, [sent] = await call(answer(), path="/v1/models?limit=5&after=m-1", method="GET")
    assert str(sent.url) == "https://provider.test/v1/models?limit=5&after=m-1"
    logged = [record.getMessage() for record in caplog.records if record.name == "httpx"]
    assert any("provider.test" in line for line in logged)
    assert not any("operator-key" in line for line in logged)


@pytest.mark.parametrize("query", [f"user={EMAIL}", f"after={EMAIL}", "key=sk-1", "limit=5&x"])
async def test_a56_any_other_parameter_is_refused_and_not_repeated(query):
    response, sent = await call(answer(), path=f"/v1/models?{query}", method="GET")
    assert (response.status_code, sent) == (400, [])
    assert response.json()["error"]["code"] == "unsupported_parameter"
    assert EMAIL not in response.text


@pytest.mark.parametrize(
    "login", ["op:tajne/atrapa", "op:tajne#atrapa", "op:12/tajne", "op:12#tajne", "op:12?tajne"]
)
def test_a148_a_password_not_encoded_stops_the_start_and_is_not_shown(login, capsys):
    argv = ["--rules-only", "--upstream", f"https://{login}@provider.test/v1"]
    assert main(argv, environ={}, serve=lambda *_: None) == 2
    shown = capsys.readouterr().err
    assert "%2F" in shown
    assert "tajne" not in shown


def test_a148_a_key_in_the_upstream_s_parameters_is_not_in_the_banner(capsys):
    argv = ["--rules-only", "--upstream", "https://provider.test/v1?key=tajny-klucz"]
    assert main(argv, environ={}, serve=lambda *_: None) == 0
    shown = capsys.readouterr().err
    assert "-> https://provider.test/v1;" in shown
    assert "tajny-klucz" not in shown


@pytest.mark.parametrize("name", ["OpenAI-Api-Key", "Anthropic-Api-Key", "Anthropic-Auth-Token"])
async def test_a149_a_client_s_key_under_a_provider_s_prefix_stays_at_the_gateway(name):
    headers = {"authorization": "Bearer gate-key", name: "sk-client", "OpenAI-Project": "p1"}
    _, [sent] = await call(answer(), chat(), headers=headers, gateway_key="gate-key")
    assert "sk-client" not in str(sent.headers.raw)
    assert sent.headers["openai-project"] == "p1"


# --- A51: what is no valid JSON or header ---------------------------------------------------------


async def test_a51_headers_in_polish_go_both_ways():
    title = "Żółw".encode()
    provider = httpx.Response(200, json={}, headers=[(b"x-reason", title)])
    response, [sent] = await call(provider, chat(), headers=[(b"x-title", title)])
    assert (b"x-title", title) in [(name.lower(), value) for name, value in sent.headers.raw]
    assert (b"x-reason", title) in response.headers.raw


@pytest.mark.parametrize("deep", ["[" * 100_000, "[" * 5000 + "]" * 5000])
@pytest.mark.parametrize("path", [CHAT, "/v1/messages"])
async def test_a51_a_deeply_nested_answer_is_a_bad_gateway(deep, path):
    response, _ = await call(httpx.Response(200, text=deep), chat(), path)
    assert (response.status_code, response.json()["error"]["code"]) == (502, "bad_upstream")


@pytest.mark.parametrize("number", ["NaN", "1e999", "-Infinity"])
async def test_a51_a_number_json_does_not_have_is_refused(number):
    content = json.dumps(chat())[:-1] + f', "temperature": {number}}}'
    response, sent = await call(answer(), content=content.encode())
    assert (response.status_code, sent) == (400, [])


async def test_a51_an_error_nobody_foresaw_is_answered_in_json_and_logged_without_its_text(caplog):
    def failing(request):
        raise RuntimeError(f"about {EMAIL}")

    response, _ = await call(failing, chat())
    assert (response.status_code, response.json()["error"]["code"]) == (500, "gateway_error")
    assert "RuntimeError" in caplog.text
    assert EMAIL not in response.text + caplog.text


# --- A55, A161: streams ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "body"),
    [
        (CHAT, chat(stream=True)),
        ("/v1/messages", chat(stream=True)),
        ("/v1/responses", {"input": "Hej.", "stream": True}),
    ],
)
@pytest.mark.parametrize("error", [httpx.ReadError("cut"), RuntimeError(EMAIL)])
async def test_a55_a_stream_that_breaks_off_ends_with_an_error(path, body, error):
    async def cut():
        yield b": hello\n\n"
        raise error

    response, _ = await call(httpx.Response(200, headers=SSE, content=cut()), body, path)
    last = data_of(response)[-1]
    assert "broke off" in json.dumps(last)
    assert last.get("type") == "error" or last["error"]["code"] == "bad_upstream"
    assert ("event: error" in response.text) == (path != CHAT)
    assert "[DONE]" not in response.text
    assert EMAIL not in response.text


async def test_a55_plain_json_for_a_stream_is_restored():
    response, _ = await call(answer("Pisz do <EMAIL_1>."), chat(EMAIL, stream=True))
    assert response.headers["content-type"] == "application/json"
    assert response.json()["choices"][0]["message"]["content"] == f"Pisz do {EMAIL}."


async def test_a55_reasoning_details_and_custom_calls_are_restored_across_chunks():
    pieces = ["Do <EMA", "IL_1> i <EMAIL_1"]
    chunks = [
        delta(
            reasoning_details=[{"type": "reasoning.text", "index": 0, "text": piece}],
            tool_calls=[{"index": 0, "custom": {"input": piece}}],
        )
        for piece in [*pieces, ">", " <EM"]
    ]
    chunks.append({"id": "s", "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
    response, _ = await call(events(*chunks), chat(EMAIL, stream=True))
    deltas = [chunk["choices"][0]["delta"] for chunk in data_of(response)]
    details = [item for one in deltas for item in one.get("reasoning_details", [])]
    calls = [item for one in deltas for item in one.get("tool_calls", [])]
    expected = f"Do {EMAIL} i {EMAIL} <EM"
    assert "".join(item["text"] for item in details) == expected
    assert "".join(item["custom"]["input"] for item in calls) == expected


@pytest.mark.parametrize("path", [CHAT, "/v1/responses"])
async def test_a55_an_event_in_two_data_lines_is_restored(path):
    if path == CHAT:
        event = 'data: {"choices":[{"index":0,\ndata: "delta":{"content":"<EMAIL_1>"}}]}\n\n'
    else:
        event = 'data: {"type":"response.output_text.done",\ndata: "text":"<EMAIL_1>"}\n\n'
    provider = httpx.Response(200, headers=SSE, content=event.encode())
    body = {**chat(EMAIL), "input": EMAIL, "stream": True}
    if path != CHAT:
        del body["messages"]
    response, _ = await call(provider, body, path)
    assert EMAIL in response.text
    assert "<EMAIL_1>" not in response.text


async def test_a55_events_without_a_blank_line_between_them_are_still_read():
    lines = "".join(f"data: {json.dumps(delta(content=part))}\n" for part in ("<EMAIL", "_1>", "!"))
    provider = httpx.Response(200, headers=SSE, content=f"{lines}data: [DONE]\n".encode())
    response, _ = await call(provider, chat(EMAIL, stream=True))
    texts = [chunk["choices"][0]["delta"]["content"] for chunk in data_of(response)]
    assert "".join(texts) == f"{EMAIL}!"
    assert response.text.rstrip().endswith("data: [DONE]")


@pytest.mark.parametrize("stream", [False, True])
async def test_a161_a_quotation_mark_does_not_break_an_answer_in_json(stream):
    written = '{"f": "<FIRMA_1>"}'
    pieces = [delta(content=written[at : at + 5]) for at in range(0, len(written), 5)]
    body = chat(f"Umowa: {FIRM}", stream=stream, response_format={"type": "json_object"})
    response, _ = await call(events(*pieces) if stream else answer(written), body)
    if stream:
        text = "".join(one["choices"][0]["delta"]["content"] for one in data_of(response))
    else:
        text = response.json()["choices"][0]["message"]["content"]
    assert json.loads(text) == {"f": FIRM}


@pytest.mark.parametrize(
    ("path", "asked", "pieces"),
    [
        (
            "/v1/responses",
            {"input": f"Umowa: {FIRM}", "text": {"format": {"type": "json_schema", "schema": {}}}},
            lambda text: {"type": "response.output_text.delta", "item_id": "1", "delta": text},
        ),
        (
            "/v1/messages",
            chat(f"Umowa: {FIRM}", output_config={"format": {"type": "json_schema", "schema": {}}}),
            lambda text: {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": text},
            },
        ),
    ],
)
async def test_a161_the_other_apis_stream_json_whole_too(path, asked, pieces):
    provider = events(pieces('{"f": "<FIR'), pieces('MA_1>"}'), end="")
    response, _ = await call(provider, {**asked, "stream": True}, path)
    deltas = [event["delta"] for event in data_of(response)]
    text = "".join(one if isinstance(one, str) else one["text"] for one in deltas)
    assert json.loads(text) == {"f": FIRM}


# --- A136, A147: the provider's answer ------------------------------------------------------------


@pytest.mark.parametrize("path", [CHAT, "/v1/embeddings"])
async def test_a136_a_client_that_leaves_stops_a_call_without_a_stream(path, caplog):
    caplog.set_level(logging.INFO, logger="polanon.gateway")
    asked, finished = asyncio.Event(), []

    async def slow(request):
        asked.set()
        await asyncio.sleep(0.5)
        finished.append(1)
        return answer()

    messages = [{"type": "http.request", "body": json.dumps({**chat(), "input": "x"}).encode()}]

    async def receive():
        if messages:
            return messages.pop()
        await asked.wait()
        return {"type": "http.disconnect"}

    assert await asgi(gateway(slow), receive, path) == []
    await asyncio.sleep(0.6)
    assert finished == []
    assert "-> 499" in caplog.text


async def test_a136_a_call_whose_client_left_while_it_waited_is_not_masked():
    app, sent = gateway(lambda request: sent.append(request) or answer()), []
    messages = [{"type": "http.request", "body": json.dumps(chat()).encode()}]

    async def receive():
        return messages.pop() if messages else {"type": "http.disconnect"}

    async with app._masking:
        waiting = asyncio.create_task(asgi(app, receive))
        await asyncio.sleep(0.05)
    assert await waiting == []
    assert sent == []


ERROR = {"message": f"Incorrect API key provided: {KEY}"}


@pytest.mark.parametrize("path", [CHAT, "/v1/responses", "/v1/messages", "/v1/embeddings"])
@pytest.mark.parametrize(
    "body", [{"error": ERROR}, {"errors": [ERROR]}, {"type": "error", **ERROR}]
)
async def test_a147_an_error_with_status_200_loses_the_key(path, body):
    asked = {**chat(), "input": "Hej."}
    if path == "/v1/responses":
        del asked["messages"]
    response, _ = await call(httpx.Response(200, json=body), asked, path, upstream_key=KEY)
    assert KEY not in response.text
    assert "provided: ***" in response.text


@pytest.mark.parametrize("path", [CHAT, "/v1/messages"])
@pytest.mark.parametrize("data", [json.dumps(ERROR), f"bad key {KEY}", json.dumps([ERROR])])
async def test_a147_an_error_event_loses_the_key_by_its_name(path, data):
    provider = httpx.Response(200, headers=SSE, content=f"event: error\ndata: {data}\n\n".encode())
    response, _ = await call(provider, chat(stream=True), path, upstream_key=KEY)
    assert KEY not in response.text
    assert "***" in response.text


@pytest.mark.parametrize("written", [("/", "\\/"), ("-", "\\u002d"), ("/", "\\u002F")])
async def test_a147_a_key_written_with_escapes_is_found(written):
    text = json.dumps({"error": ERROR}).replace(*written)
    response, _ = await call(httpx.Response(401, text=text), chat(), upstream_key=KEY)
    assert response.json() == {"error": {"message": "Incorrect API key provided: ***"}}


# --- A58: the health check of the image -----------------------------------------------------------


@pytest.mark.parametrize(
    ("arguments", "address"),
    [
        ([], "http://127.0.0.1:8787/health"),
        (["--port", "9000"], "http://127.0.0.1:9000/health"),
        (["--upstream", "http://x/v1", "--port=9001"], "http://127.0.0.1:9001/health"),
        (["--host", "::1"], "http://[::1]:8787/health"),
    ],
)
def test_a58_the_health_check_asks_the_port_the_gateway_was_started_with(arguments, address):
    from polanon.gateway import _health

    start = ["/usr/local/bin/python", "/usr/local/bin/polanon-gateway", "--host", "0.0.0.0"]  # noqa: S104
    assert _health.address([*start, "--port", "8787", *arguments]) == address


# --- A189: the operator's key in an answer that calls itself no error -----------------------------

#: No address or JSON the tests build holds it by chance.
SECRET = "sk/operator+atrapa=0123456789"
PLACEHOLDER = "sk-no-key-required"


def _percent(key, safe=""):
    from urllib.parse import quote

    return quote(key, safe=safe)


@pytest.mark.parametrize("path", [CHAT, "/v1/responses", "/v1/messages", "/v1/embeddings"])
@pytest.mark.parametrize("written", [SECRET, _percent(SECRET), _percent(SECRET).lower()])
async def test_a189_a_key_in_a_field_that_is_no_error_does_not_come_back(path, written):
    asked = {**chat(), "input": "Hej."}
    if path == "/v1/responses":
        del asked["messages"]
    provider = httpx.Response(
        200, json={"detail": f"bad key {written}!"}, headers={"x-debug": f"key={written};"}
    )
    response, _ = await call(provider, asked, path, upstream_key=SECRET)
    assert response.json() == {"detail": "bad key ***!"}
    assert response.headers["x-debug"] == "key=***;"


@pytest.mark.parametrize("path", [CHAT, "/v1/messages"])
async def test_a189_a_key_in_an_event_that_is_no_error_does_not_come_back(path):
    content = f'data: {{"detail": "bad key {SECRET}"}}\n\n'.encode()
    provider = httpx.Response(200, headers=SSE, content=content)
    response, _ = await call(provider, chat(stream=True), path, upstream_key=SECRET)
    assert "bad key ***" in response.text


@pytest.mark.parametrize(
    "written",
    [_percent(SECRET), _percent(_percent(SECRET)), "".join(f"%{b:02X}" for b in SECRET.encode())],
)
async def test_a189_an_error_with_the_key_as_an_address_writes_it_loses_it(written):
    text = f"no answer from https://h.example/v1?key={written}&n=1"
    response, _ = await call(httpx.Response(502, text=text), chat(), upstream_key=SECRET)
    assert response.text == "no answer from https://h.example/v1?key=***&n=1"


async def test_a189_a_backslash_before_the_key_stays_whole():
    """Half of the escape went with the key, and what was left was no JSON."""
    answer = {"choices": [{"index": 0, "message": {"content": f"C:\\{KEY}"}}]}
    response, _ = await call(httpx.Response(200, json=answer), chat(), upstream_key=KEY)
    assert response.json()["choices"][0]["message"]["content"] == "C:\\***"


async def test_a189_a_placeholder_for_a_key_stays_in_an_answer():
    answer = {"choices": [{"index": 0, "message": {"content": f"Wpisz {PLACEHOLDER}."}}]}
    response, _ = await call(httpx.Response(200, json=answer), chat(), upstream_key=PLACEHOLDER)
    assert PLACEHOLDER in response.text


async def test_a189_sixteen_characters_with_a_digit_are_a_key():
    key = "sk-abcdefghijk-1"
    assert len(key) == 16
    response, _ = await call(httpx.Response(200, json={"detail": key}), chat(), upstream_key=key)
    assert response.json() == {"detail": "***"}


async def test_a189_an_error_in_plain_text_loses_a_key_without_digits_too():
    response, _ = await call(
        httpx.Response(502, text=f"bad {PLACEHOLDER}"), chat(), upstream_key=PLACEHOLDER
    )
    assert response.text == "bad ***"
