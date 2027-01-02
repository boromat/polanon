"""The gateway over HTTP, with a provider that answers in the test and records what it got."""

import asyncio
import json
import logging
import threading

import pytest

httpx = pytest.importorskip("httpx")

from polanon import Anonymizer, Guard, Span, default_guards  # noqa: E402
from polanon.gateway.app import Gateway, GatewayConfig  # noqa: E402

ANONYMIZER = Anonymizer(default_guards(with_ner=False))
PESEL = "50810112354"
RAW = ("Jan Kowalski", PESEL)


class Provider:
    """An OpenAI-compatible API that records every request and echoes the last message back."""

    def __init__(self, *, status=200, tool_call=None, fail=False):
        self.requests = []
        self.status = status
        self.tool_call = tool_call
        self.fail = fail

    def __call__(self, request):
        if self.fail:
            raise httpx.ConnectError("refused", request=request)
        body = json.loads(request.content) if request.content else None
        self.requests.append((request, body))
        path = request.url.path
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "slow down"}})
        if "/models" in path:
            return httpx.Response(200, json={"data": [{"id": "gpt-test"}]})
        if path.endswith("/embeddings"):
            return httpx.Response(200, json={"data": [{"embedding": [0.1, 0.2]}]})
        last = body["messages"][-1]["content"]
        if body.get("stream"):
            return httpx.Response(
                200, headers={"content-type": "text/event-stream"}, content=_sse(f"Echo: {last}")
            )
        message = {"role": "assistant", "content": f"Echo: {last}"}
        if self.tool_call is not None:
            message["tool_calls"] = [self.tool_call(body)]
        return httpx.Response(200, json={"id": "r1", "choices": [{"index": 0, "message": message}]})

    def sent(self):
        """Everything the provider received, as one text."""
        return " ".join(request.content.decode() for request, _ in self.requests)


def _sse(text, size=3):
    lines = []
    for start in range(0, len(text), size):
        chunk = {
            "id": "s1",
            "choices": [{"index": 0, "delta": {"content": text[start : start + size]}}],
        }
        lines.append(f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n")
    lines.append(
        'data: {"id": "s1", "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}\n\n'
    )
    lines.append("data: [DONE]\n\n")
    return "".join(lines).encode()


def client(provider, **config):
    gateway = Gateway(
        ANONYMIZER,
        GatewayConfig(upstream="https://provider.test/v1", **config),
        transport=httpx.MockTransport(provider),
    )
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=gateway), base_url="http://gw")


def chat(content, **fields):
    return {"model": "gpt-test", "messages": [{"role": "user", "content": content}], **fields}


async def test_a_chat_reaches_the_provider_masked_and_comes_back_restored():
    provider = Provider()
    async with client(provider) as gw:
        response = await gw.post(
            "/v1/chat/completions",
            json=chat(f"Jan Kowalski, PESEL {PESEL}."),
            headers={"authorization": "Bearer sk-client"},
        )
    assert response.status_code == 200
    assert (
        response.json()["choices"][0]["message"]["content"] == f"Echo: Jan Kowalski, PESEL {PESEL}."
    )
    request, body = provider.requests[0]
    assert not any(value in provider.sent() for value in RAW)
    assert body["messages"][-1]["content"] == "<OSOBA_1>, PESEL <PESEL_1>."
    assert body["messages"][0]["role"] == "system"  # the note about tokens
    assert request.headers["authorization"] == "Bearer sk-client"
    assert str(request.url) == "https://provider.test/v1/chat/completions"


async def test_a_streamed_answer_comes_back_restored():
    provider = Provider()
    async with client(provider) as gw:
        response = await gw.post(
            "/v1/chat/completions", json=chat("Jan Kowalski dzwonił.", stream=True)
        )
    assert response.headers["content-type"].startswith("text/event-stream")
    text = ""
    for line in response.text.splitlines():
        if line.startswith("data: {"):
            text += json.loads(line[6:])["choices"][0]["delta"].get("content", "")
    assert text == "Echo: Jan Kowalski dzwonił."
    assert response.text.rstrip().endswith("data: [DONE]")
    assert "Kowalski" not in provider.sent()


async def test_a_tool_call_comes_back_with_the_original_values_in_valid_json():
    def tool_call(body):
        token = body["messages"][-1]["content"].split()[-1].rstrip(".")
        arguments = json.dumps({"who": token})
        return {
            "id": "c1",
            "type": "function",
            "function": {"name": "find", "arguments": arguments},
        }

    provider = Provider(tool_call=tool_call)
    async with client(provider) as gw:
        response = await gw.post("/v1/chat/completions", json=chat("Znajdź umowę: Jan Kowalski."))
    call = response.json()["choices"][0]["message"]["tool_calls"][0]
    assert json.loads(call["function"]["arguments"]) == {"who": "Jan Kowalski"}


async def test_an_image_is_refused_and_nothing_is_sent():
    provider = Provider()
    image = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
    async with client(provider) as gw:
        response = await gw.post(
            "/v1/chat/completions", json=chat([{"type": "text", "text": "Co to?"}, image])
        )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "unsupported_content"
    assert "--drop-unsupported" in response.json()["error"]["message"]
    assert "--pass-unsupported" in response.json()["error"]["message"]
    assert provider.requests == []


async def test_an_image_is_left_out_when_the_gateway_is_told_to_drop_it():
    provider = Provider()
    image = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
    async with client(provider, unsupported="drop") as gw:
        response = await gw.post(
            "/v1/chat/completions", json=chat([{"type": "text", "text": "Jan Kowalski?"}, image])
        )
    assert response.status_code == 200
    _, body = provider.requests[0]
    assert body["messages"][-1]["content"] == [{"type": "text", "text": "<OSOBA_1>?"}]


async def test_an_image_goes_to_the_provider_as_it_is_when_the_gateway_passes_it():
    provider = Provider()
    image = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
    async with client(provider, unsupported="pass") as gw:
        response = await gw.post(
            "/v1/chat/completions", json=chat([{"type": "text", "text": "Jan Kowalski?"}, image])
        )
    assert response.status_code == 200
    _, body = provider.requests[0]
    assert body["messages"][-1]["content"] == [{"type": "text", "text": "<OSOBA_1>?"}, image]


async def test_no_value_of_a_call_stays_in_the_search_prepared_for_it():
    from polanon import _matching

    many = ", ".join(f"Osobowa{n} Testowa" for n in range(1, 140))
    async with client(Provider()) as gw:
        await gw.post("/v1/chat/completions", json=chat(f"Lista: {many}. Jan Kowalski"))
    assert _matching._prepared_needles.cache_info().currsize == 0
    assert _matching._prepared_tables.cache_info().currsize == 0
    assert _matching._value_keys.cache_info().currsize == 0


async def test_embeddings_are_asked_for_masked_text():
    provider = Provider()
    async with client(provider) as gw:
        response = await gw.post("/v1/embeddings", json={"model": "e", "input": ["Jan Kowalski"]})
    assert response.json() == {"data": [{"embedding": [0.1, 0.2]}]}
    assert provider.requests[0][1]["input"] == ["<OSOBA_1>"]


async def test_the_list_of_models_passes_through():
    provider = Provider()
    async with client(provider) as gw:
        listed = await gw.get("/v1/models")
        one = await gw.get("/models/gpt-test")
    assert listed.json() == {"data": [{"id": "gpt-test"}]}
    assert one.status_code == 200
    assert str(provider.requests[1][0].url) == "https://provider.test/v1/models/gpt-test"


class CourtModel(Guard):
    """Stands in for the spaCy model, which reads a court and its department as organisations."""

    name = "spacy_ner"

    def detect(self, text, enabled):
        if "ORG" not in enabled:
            return []
        found = []
        for phrase in ("Sądu Rejonowego w Rzeszowie", "I Wydział Cywilny"):
            start = text.find(phrase)
            if start >= 0:
                found.append(Span(start, start + len(phrase), "ORG", 0.85, self.name))
        return found


async def test_the_choice_of_what_to_mask_reaches_the_provider_and_the_extension_api(monkeypatch):
    """--institutions and --skip build the one anonymizer every endpoint masks with."""
    from polanon.gateway.__main__ import _anonymizer, _parser

    monkeypatch.setattr(
        "polanon.gateway._build.default_guards",
        lambda **options: [*default_guards(with_ner=False), CourtModel()],
    )
    argv = [
        "--rules-only",
        "--upstream",
        "https://provider.test/v1",
        "--institutions",
        "masked",
        "--skip",
        "GPS",
    ]
    anonymizer, _ = _anonymizer(_parser().parse_args(argv), {})
    provider = Provider()
    gateway = Gateway(
        anonymizer,
        GatewayConfig(upstream="https://provider.test/v1", instructions=None),
        transport=httpx.MockTransport(provider),
    )
    text = (
        "Pismo do Sądu Rejonowego w Rzeszowie, I Wydział Cywilny. "
        f"Działka: GPS 50.0413, 21.9990, PESEL właściciela {PESEL}."
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=gateway), base_url="http://gw"
    ) as gw:
        answer = await gw.post("/v1/chat/completions", json=chat(text))
        masked = await gw.post("/polanon/mask", json={"text": text})
    expected = (
        "Pismo do <FIRMA_1>, <FIRMA_2>. Działka: GPS 50.0413, 21.9990, PESEL właściciela <PESEL_1>."
    )
    assert provider.requests[0][1]["messages"][-1]["content"] == expected
    assert answer.json()["choices"][0]["message"]["content"] == f"Echo: {text}"
    assert masked.json()["text"] == expected


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/v1/files"),
        ("POST", "/v1/audio/speech"),
        ("GET", "/v1/responses/resp_1"),
        ("GET", "/v1/chat/completions"),
    ],
)
async def test_an_endpoint_the_gateway_cannot_mask_is_refused_and_nothing_is_sent(method, path):
    provider = Provider()
    async with client(provider) as gw:
        response = await gw.request(method, path, json=chat("Jan Kowalski"))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "unsupported_endpoint"
    assert f"{method} {path}:" in response.json()["error"]["message"]
    assert provider.requests == []


async def test_with_a_gateway_key_a_client_needs_it_and_its_own_key_never_reaches_the_provider():
    provider = Provider()
    async with client(provider, gateway_key="local-secret", upstream_key="sk-operator") as gw:
        refused = await gw.post("/v1/chat/completions", json=chat("Hej."))
        wrong = await gw.post(
            "/v1/chat/completions", json=chat("Hej."), headers={"authorization": "Bearer nope"}
        )
        allowed = await gw.post(
            "/v1/chat/completions",
            json=chat("Hej."),
            headers={"authorization": "Bearer local-secret"},
        )
    assert refused.status_code == wrong.status_code == 401
    assert allowed.status_code == 200
    assert len(provider.requests) == 1
    assert provider.requests[0][0].headers["authorization"] == "Bearer sk-operator"


async def test_with_a_gateway_key_and_no_operator_key_the_provider_gets_no_key():
    """A local model needs none, and the client's key there is the gateway's."""
    provider = Provider()
    async with client(provider, gateway_key="local-secret") as gw:
        await gw.post(
            "/v1/chat/completions",
            json=chat("Hej."),
            headers={"authorization": "Bearer local-secret"},
        )
    assert "authorization" not in provider.requests[0][0].headers


#: The origin of Obsidian's window, where its plugins call from.
OBSIDIAN = "app://obsidian.md"


def _preflight(origin=OBSIDIAN, asked="authorization,content-type,x-stainless-os"):
    """The headers of a browser's preflight, as Obsidian sends one before a call to the gateway."""
    return {
        "origin": origin,
        "access-control-request-method": "POST",
        "access-control-request-headers": asked,
    }


def _streamed_text(response):
    text = ""
    for line in response.text.splitlines():
        if line.startswith("data: {"):
            text += json.loads(line[6:])["choices"][0]["delta"].get("content", "")
    return text


async def test_a_preflight_from_a_named_origin_is_answered_without_the_gateway_key():
    """A browser asks before a call that sends a key or JSON, and cannot send the key itself."""
    provider = Provider()
    async with client(provider, gateway_key="local-secret", cors_origins=(OBSIDIAN,)) as gw:
        response = await gw.options("/v1/chat/completions", headers=_preflight())
    assert response.status_code == 204
    assert response.headers["access-control-allow-origin"] == OBSIDIAN
    assert response.headers["access-control-allow-methods"] == "GET, POST"
    assert response.headers["access-control-allow-headers"] == (
        "authorization,content-type,x-stainless-os"
    )
    assert int(response.headers["access-control-max-age"]) > 0
    assert "access-control-allow-credentials" not in response.headers
    assert response.content == b""
    assert provider.requests == []


async def test_a_call_from_a_named_origin_is_masked_and_every_answer_names_the_origin():
    """The answer, streamed or not, and the gateway's own error, which the page can then read."""
    provider = Provider()
    key = {"authorization": "Bearer local-secret"}
    async with client(provider, gateway_key="local-secret", cors_origins=(OBSIDIAN,)) as gw:
        url = "/v1/chat/completions"
        page = {"origin": OBSIDIAN}
        plain = await gw.post(url, json=chat("Jan Kowalski dzwonił."), headers={**page, **key})
        streamed = await gw.post(
            url, json=chat("Jan Kowalski dzwonił.", stream=True), headers={**page, **key}
        )
        refused = await gw.post(url, json=chat("Jan Kowalski dzwonił."), headers=page)
    for response in (plain, streamed, refused):
        assert response.headers.get_list("access-control-allow-origin") == [OBSIDIAN]
        assert "Origin" in response.headers.get_list("vary")
    assert plain.json()["choices"][0]["message"]["content"] == "Echo: Jan Kowalski dzwonił."
    assert _streamed_text(streamed) == "Echo: Jan Kowalski dzwonił."
    assert refused.status_code == 401
    assert "Kowalski" not in provider.sent()
    for request, _ in provider.requests:
        assert "origin" not in request.headers


async def test_without_named_origins_no_web_page_may_use_the_gateway_and_nothing_is_sent():
    """Not with a preflight, and not with a call a page sends without one, as text/plain, which
    would spend the operator's key even though the page could not read the answer."""
    provider = Provider()
    async with client(provider, upstream_key="sk-operator") as gw:
        preflight = await gw.options("/v1/chat/completions", headers=_preflight())
        simple = await gw.post(
            "/v1/chat/completions",
            content=json.dumps(chat("Jan Kowalski dzwonił.")),
            headers={"origin": "https://example.com", "content-type": "text/plain"},
        )
    for response in (preflight, simple):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "origin_not_allowed"
        assert "--cors-origin" in response.json()["error"]["message"]
        assert "access-control-allow-origin" not in response.headers
    assert provider.requests == []


@pytest.mark.parametrize("origin", ["https://example.com", "null", "app://obsidian.md.example.com"])
async def test_a_page_of_an_origin_not_named_is_refused_when_others_are(origin):
    provider = Provider()
    async with client(provider, cors_origins=(OBSIDIAN,)) as gw:
        preflight = await gw.options("/v1/chat/completions", headers=_preflight(origin))
        call = await gw.post(
            "/v1/chat/completions", json=chat("Jan Kowalski"), headers={"origin": origin}
        )
    assert preflight.status_code == call.status_code == 403
    assert "access-control-allow-origin" not in preflight.headers
    assert "access-control-allow-origin" not in call.headers
    assert provider.requests == []


async def test_a_preflight_that_asks_for_a_header_http_cannot_name_gets_no_headers_back():
    async with client(Provider(), cors_origins=(OBSIDIAN,)) as gw:
        response = await gw.options(
            "/v1/chat/completions", headers=_preflight(asked="content-type, (x)")
        )
    assert response.status_code == 204
    assert "access-control-allow-headers" not in response.headers


@pytest.mark.parametrize("origins", [(), (OBSIDIAN,)], ids=["none named", "one named"])
async def test_the_provider_s_cors_headers_never_reach_the_client(origins):
    """A provider that lets any page read its answers does not decide for the gateway."""
    cors = {"access-control-allow-origin": "*", "access-control-expose-headers": "x-request-id"}

    def provider(request):
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "gpt-test"}]}, headers=cors)
        message = {"role": "assistant", "content": "Dobrze."}
        answer = {"id": "r1", "choices": [{"index": 0, "message": message}]}
        return httpx.Response(200, json=answer, headers=cors)

    page = {"origin": OBSIDIAN} if origins else {}
    async with client(provider, cors_origins=origins) as gw:
        models = await gw.get("/v1/models", headers=page)
        answer = await gw.post("/v1/chat/completions", json=chat("Hej."), headers=page)
    for response in (models, answer):
        assert response.status_code == 200
        assert response.headers.get_list("access-control-allow-origin") == list(origins)
        assert "access-control-expose-headers" not in response.headers


@pytest.mark.parametrize(
    "origin",
    ["*", "null", "obsidian.md", "app://obsidian.md/vault", "http://*.example.com", "http://u@h"],
)
def test_an_origin_any_page_can_send_or_that_is_not_one_is_refused(origin):
    with pytest.raises(ValueError, match="origin"):
        GatewayConfig(upstream="https://provider.test/v1", cors_origins=(origin,))


def test_an_origin_is_kept_as_a_browser_sends_it():
    config = GatewayConfig(
        upstream="https://provider.test/v1",
        cors_origins=("APP://Obsidian.md/", "http://localhost:3000", "http://[::1]:8080"),
    )
    assert config.cors_origins == (
        "app://obsidian.md",
        "http://localhost:3000",
        "http://[::1]:8080",
    )
    with pytest.raises(ValueError, match="tuple"):
        GatewayConfig(upstream="https://provider.test/v1", cors_origins="app://obsidian.md")


@pytest.mark.parametrize(
    ("content", "status", "code"),
    [
        (b"{not json", 400, "invalid_json"),
        (b"[1, 2]", 400, "invalid_json"),
        (b"x" * 2048, 413, "too_large"),
    ],
)
async def test_a_request_that_is_not_a_json_object_or_too_large_is_refused(content, status, code):
    provider = Provider()
    async with client(provider, max_body=1024) as gw:
        response = await gw.post("/v1/chat/completions", content=content)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert provider.requests == []


async def test_a_field_of_the_wrong_type_is_refused():
    async with client(Provider()) as gw:
        response = await gw.post(
            "/v1/chat/completions", json={"messages": [{"role": "user", "content": 5}]}
        )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"


async def test_the_provider_s_error_passes_through():
    async with client(Provider(status=429)) as gw:
        plain = await gw.post("/v1/chat/completions", json=chat("Hej."))
        streamed = await gw.post("/v1/chat/completions", json=chat("Hej.", stream=True))
    assert plain.status_code == streamed.status_code == 429
    assert plain.json() == {"error": {"message": "slow down"}}


async def test_a_provider_out_of_reach_gives_a_bad_gateway():
    async with client(Provider(fail=True)) as gw:
        plain = await gw.post("/v1/chat/completions", json=chat("Hej."))
        streamed = await gw.post("/v1/chat/completions", json=chat("Hej.", stream=True))
        models = await gw.get("/v1/models")
    assert plain.status_code == streamed.status_code == models.status_code == 502


async def test_a_payload_that_would_still_carry_a_value_is_not_sent(monkeypatch):
    """The last check stands apart from the masking: a field the masking missed is caught."""
    from polanon.gateway import workers

    real = workers.mask_chat_request

    def careless(turn, body, **kwargs):
        masked = real(turn, body, **kwargs)
        return {**masked, "notes": body["messages"][-1]["content"]}

    monkeypatch.setattr(workers, "mask_chat_request", careless)
    provider = Provider()
    async with client(provider) as gw:
        response = await gw.post("/v1/chat/completions", json=chat("Jan Kowalski."))
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "leak_prevented"
    assert "<OSOBA_1>" in response.json()["error"]["message"]
    assert "Kowalski" not in response.text
    assert provider.requests == []


async def test_the_log_names_counts_and_never_a_value(caplog):
    caplog.set_level(logging.INFO, logger="polanon.gateway")
    async with client(Provider()) as gw:
        await gw.post("/v1/chat/completions", json=chat(f"Jan Kowalski, PESEL {PESEL}."))
    logged = caplog.text
    assert "/chat/completions -> 200" in logged
    assert "PERSON" in logged
    assert not any(value in logged for value in RAW)


async def test_the_health_check_needs_no_key():
    async with client(Provider(), gateway_key="local-secret") as gw:
        response = await gw.get("/health")
    # The rules alone read the calls here, and whoever watches the gateway can tell.
    assert response.json() == {"status": "ok", "language_model": False}


async def test_the_gateway_closes_its_client_when_the_server_stops():
    gateway = Gateway(ANONYMIZER, GatewayConfig(upstream="https://provider.test/v1"))
    messages = iter([{"type": "lifespan.startup"}, {"type": "lifespan.shutdown"}])
    sent = []

    async def receive():
        return next(messages)

    async def send(message):
        sent.append(message["type"])

    await gateway({"type": "lifespan"}, receive, send)
    assert sent == ["lifespan.startup.complete", "lifespan.shutdown.complete"]
    assert gateway._client.is_closed


def _stream_provider(lines, *, break_off=False):
    """A provider that streams the given event lines, and may break off after them."""

    async def body():
        for line in lines:
            yield line.encode()
        if break_off:
            raise httpx.ReadError("connection reset")

    def answer(request):
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body())

    return answer


async def test_a_stream_that_ends_without_finishing_still_gives_back_the_held_text():
    lines = [
        'data: {"id": "s1", "choices": [{"index": 0, "delta": {"content": "Tak, <OSOBA"}}]}\n\n',
        "data: {not json\n\n",
        ": keep-alive\n\n",
    ]
    async with client(_stream_provider(lines)) as gw:
        response = await gw.post("/v1/chat/completions", json=chat("Jan Kowalski?", stream=True))
    assert "data: {not json" in response.text
    assert ": keep-alive" in response.text
    contents = [
        json.loads(line[6:])["choices"][0]["delta"]["content"]
        for line in response.text.splitlines()
        if line.startswith('data: {"')
    ]
    assert (
        "".join(contents) == "Tak, <OSOBA"
    )  # a fragment that never became a token stays as it came


async def test_a_provider_that_breaks_off_a_stream_ends_it():
    lines = ['data: {"id": "s1", "choices": [{"index": 0, "delta": {"content": "Tak"}}]}\n\n']
    async with client(_stream_provider(lines, break_off=True)) as gw:
        response = await gw.post("/v1/chat/completions", json=chat("Hej?", stream=True))
    assert response.status_code == 200
    assert '"Tak"' in response.text


async def test_a_provider_that_breaks_off_a_stream_still_gives_back_the_held_text():
    lines = [
        'data: {"id": "s1", "choices": [{"index": 0, "delta": {"content": "Tak, <OSOBA"}}]}\n\n',
    ]
    async with client(_stream_provider(lines, break_off=True)) as gw:
        response = await gw.post("/v1/chat/completions", json=chat("Jan Kowalski?", stream=True))
    contents = [
        json.loads(line[6:])["choices"][0]["delta"]["content"]
        for line in response.text.splitlines()
        if line.startswith('data: {"id"')
    ]
    assert "".join(contents) == "Tak, <OSOBA"


async def test_an_answer_that_is_not_json_gives_a_bad_gateway():
    async with client(lambda request: httpx.Response(200, text="oops")) as gw:
        response = await gw.post("/v1/chat/completions", json=chat("Hej."))
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "bad_upstream"


async def test_token_ids_to_embed_are_refused():
    provider = Provider()
    async with client(provider) as gw:
        response = await gw.post("/v1/embeddings", json={"input": [[101, 2045]]})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert provider.requests == []


async def test_a_masking_failure_sends_nothing(monkeypatch):
    from polanon import MaskingUnavailableError
    from polanon.turn import MaskedTurn

    def broken(self, text):
        raise MaskingUnavailableError("the detector failed with RuntimeError")

    monkeypatch.setattr(MaskedTurn, "mask", broken)
    provider = Provider()
    async with client(provider) as gw:
        response = await gw.post("/v1/chat/completions", json=chat("Jan Kowalski."))
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "masking_failed"
    assert provider.requests == []


async def test_a_client_that_goes_away_before_its_request_is_read_is_answered_and_forgotten():
    gateway = Gateway(ANONYMIZER, GatewayConfig(upstream="https://provider.test/v1"))
    sent = []

    async def receive():
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": "POST", "path": "/v1/chat/completions", "headers": []}
    await gateway(scope, receive, send)
    assert sent[0]["status"] == 400


async def test_a_connection_that_is_not_http_is_ignored():
    gateway = Gateway(ANONYMIZER, GatewayConfig(upstream="https://provider.test/v1"))

    async def never():
        raise AssertionError("nothing should be read")

    await gateway({"type": "websocket"}, never, never)


# --- the Responses API -------------------------------------------------------------------------


def _responses_provider(received):
    """A /responses provider: echoes the input's last text, streamed as named events when asked."""

    def answer(request):
        body = json.loads(request.content)
        received.append(body)
        last = body["input"] if isinstance(body["input"], str) else body["input"][-1]["content"]
        text = f"Echo: {last}"
        message = {"type": "output_text", "text": text}
        output = [{"type": "message", "id": "m1", "role": "assistant", "content": [message]}]
        response = {"id": "resp_1", "object": "response", "output": output}
        if not body.get("stream"):
            return httpx.Response(200, json=response)
        where = {"item_id": "m1", "output_index": 0, "content_index": 0}
        events = [{"type": "response.created", "response": {**response, "output": []}}]
        events += [
            {"type": "response.output_text.delta", "delta": text[start : start + 3], **where}
            for start in range(0, len(text), 3)
        ]
        events.append({"type": "response.output_text.done", "text": text, **where})
        events.append({"type": "response.completed", "response": response})
        lines = "".join(
            f"event: {event['type']}\ndata: {json.dumps({**event, 'sequence_number': n})}\n\n"
            for n, event in enumerate(events)
        )
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=lines)

    return answer


def responses_body(text, **fields):
    return {
        "model": "gpt-test",
        "store": False,
        "input": [{"role": "user", "content": text}],
        **fields,
    }


async def test_a_responses_call_reaches_the_provider_masked_and_comes_back_restored():
    received = []
    async with client(_responses_provider(received)) as gw:
        response = await gw.post(
            "/v1/responses", json=responses_body(f"Jan Kowalski, PESEL {PESEL}.")
        )
    assert response.status_code == 200
    text = response.json()["output"][0]["content"][0]["text"]
    assert text == f"Echo: Jan Kowalski, PESEL {PESEL}."
    sent = json.dumps(received[0], ensure_ascii=False)
    assert "Kowalski" not in sent
    assert PESEL not in sent
    assert received[0]["instructions"]  # the note about tokens


async def test_a_streamed_responses_answer_comes_back_restored_as_named_events():
    received = []
    async with client(_responses_provider(received)) as gw:
        response = await gw.post(
            "/v1/responses", json=responses_body("Jan Kowalski dzwonił.", stream=True)
        )
    lines = response.text.splitlines()
    events = [json.loads(line[6:]) for line in lines if line.startswith("data: ")]
    names = [line[7:] for line in lines if line.startswith("event: ")]
    assert names == [event["type"] for event in events]
    deltas = "".join(e["delta"] for e in events if e["type"] == "response.output_text.delta")
    assert deltas == "Echo: Jan Kowalski dzwonił."
    done = next(e for e in events if e["type"] == "response.output_text.done")
    assert done["text"] == "Echo: Jan Kowalski dzwonił."
    completed = events[-1]["response"]["output"][0]["content"][0]["text"]
    assert completed == "Echo: Jan Kowalski dzwonił."
    assert [e["sequence_number"] for e in events] == list(range(len(events)))
    assert "Kowalski" not in json.dumps(received[0], ensure_ascii=False)


async def test_a_responses_stream_cut_short_still_gives_back_the_held_text():
    lines = [
        "event: response.output_text.delta\n",
        'data: {"type": "response.output_text.delta", "item_id": "m1", "delta": "Tak, <OSOBA"}\n',
        "\n",
        "event: ping\n",
        "\n",
        "data: {broken\n\n",
    ]
    async with client(_stream_provider(lines)) as gw:
        response = await gw.post("/v1/responses", json=responses_body("Hej?", stream=True))
    assert "event: ping" in response.text
    assert "data: {broken" in response.text
    deltas = [
        json.loads(line[6:])["delta"]
        for line in response.text.splitlines()
        if line.startswith('data: {"type"')
    ]
    assert "".join(deltas) == "Tak, <OSOBA"


async def test_a_responses_call_that_keeps_state_at_the_provider_is_refused():
    received = []
    async with client(_responses_provider(received)) as gw:
        response = await gw.post(
            "/v1/responses", json=responses_body("Hej.", previous_response_id="resp_0")
        )
    assert response.status_code == 400
    assert "previous_response_id" in response.json()["error"]["message"]
    assert received == []


async def test_an_image_in_a_responses_call_is_refused_or_left_out():
    image = {"type": "input_image", "image_url": "data:image/png;base64,AAAA"}
    body = {"input": [{"role": "user", "content": [image]}, {"role": "user", "content": "Hej."}]}
    received = []
    async with client(_responses_provider(received)) as gw:
        refused = await gw.post("/v1/responses", json=body)
    assert refused.status_code == 400
    assert refused.json()["error"]["code"] == "unsupported_content"
    assert received == []
    async with client(_responses_provider(received), unsupported="drop") as gw:
        dropped = await gw.post("/v1/responses", json=body)
    assert dropped.status_code == 200
    assert received[0]["input"][0]["content"] == []
    async with client(_responses_provider(received), unsupported="pass") as gw:
        passed = await gw.post("/v1/responses", json=body)
    assert passed.status_code == 200
    assert received[1]["input"][0]["content"] == [image]


async def test_the_provider_s_error_on_a_responses_call_passes_through():
    async with client(Provider(status=429)) as gw:
        response = await gw.post("/v1/responses", json=responses_body("Hej."))
    assert response.status_code == 429


THINKING = {"type": "thinking", "thinking": "The user names <OSOBA_1>.", "signature": "c2lnbmVk"}


def _messages_provider(received, *, tool_input=None):
    """An Anthropic Messages API: echoes the last user text, as named events when streaming."""

    def answer(request):
        body = json.loads(request.content)
        received.append((request, body))
        content = body["messages"][-1]["content"]
        if not isinstance(content, str):
            content = next(block["text"] for block in content if block.get("type") == "text")
        text = f"Echo: {content}"
        blocks = [dict(THINKING), {"type": "text", "text": text}]
        if tool_input is not None:
            blocks.append(
                {"type": "tool_use", "id": "toolu_1", "name": "notify", "input": tool_input(body)}
            )
        message = {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": "claude-test",
            "content": blocks,
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 12, "output_tokens": 7},
        }
        if not body.get("stream"):
            return httpx.Response(200, json=message)
        events = [{"type": "message_start", "message": {**message, "content": []}}]
        for index, block in enumerate(blocks):
            if block["type"] == "thinking":
                start = {"type": "thinking", "thinking": ""}
                deltas = [
                    {"type": "thinking_delta", "thinking": block["thinking"]},
                    {"type": "signature_delta", "signature": block["signature"]},
                ]
            elif block["type"] == "text":
                start = {"type": "text", "text": ""}
                deltas = [
                    {"type": "text_delta", "text": text[at : at + 3]}
                    for at in range(0, len(text), 3)
                ]
            else:
                start = {**block, "input": {}}
                arguments = json.dumps(block["input"], ensure_ascii=False)
                deltas = [
                    {"type": "input_json_delta", "partial_json": arguments[at : at + 4]}
                    for at in range(0, len(arguments), 4)
                ]
            events.append({"type": "content_block_start", "index": index, "content_block": start})
            events += [
                {"type": "content_block_delta", "index": index, "delta": delta} for delta in deltas
            ]
            events.append({"type": "content_block_stop", "index": index})
        events.append(
            {
                "type": "message_delta",
                "delta": {"stop_reason": "end_turn"},
                "usage": {"output_tokens": 7},
            }
        )
        events.append({"type": "message_stop"})
        lines = "".join(
            f"event: {event['type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
            for event in events
        )
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=lines)

    return answer


def messages_body(text, **fields):
    return {
        "model": "claude-test",
        "max_tokens": 256,
        "system": "Jesteś asystentem biura. Klient: Jan Kowalski.",
        "messages": [{"role": "user", "content": [{"type": "text", "text": text}]}],
        **fields,
    }


TOOLS = [
    {
        "name": "notify",
        "description": f"Powiadamia klienta o PESEL {PESEL}.",
        "input_schema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "Np. Jan Kowalski."}},
        },
    }
]


async def test_a_messages_call_reaches_the_provider_masked_and_comes_back_restored():
    """Anthropic's API: the system prompt, the messages, the tools and the metadata go out
    masked, the note about tokens joins the system prompt, and the answer comes back restored.
    A thinking block is the model's own and signed, so it passes as the provider wrote it."""
    received = []
    async with client(_messages_provider(received)) as gw:
        response = await gw.post(
            "/v1/messages",
            json=messages_body(
                f"Jan Kowalski, PESEL {PESEL}.",
                tools=TOOLS,
                metadata={"user_id": "jan.kowalski@example.com"},
            ),
        )
    assert response.status_code == 200
    content = response.json()["content"]
    assert content[0] == THINKING
    assert content[1]["text"] == f"Echo: Jan Kowalski, PESEL {PESEL}."
    sent = json.dumps(received[0][1], ensure_ascii=False)
    for value in (*RAW, "jan.kowalski@example.com"):
        assert value not in sent
    system = json.dumps(received[0][1]["system"], ensure_ascii=False)
    assert "<OSOBA_1>" in system
    assert "token" in system.lower()
    assert received[0][1]["tools"][0]["name"] == "notify"


async def test_a_tool_use_comes_back_with_the_original_values():
    received = []

    def tool_input(body):
        return {"name": "<OSOBA_1>", "pesel": "<PESEL_1>"}

    async with client(_messages_provider(received, tool_input=tool_input)) as gw:
        response = await gw.post(
            "/v1/messages", json=messages_body(f"Powiadom go, Jan Kowalski, PESEL {PESEL}.")
        )
    tool_use = response.json()["content"][2]
    assert tool_use["input"] == {"name": "Jan Kowalski", "pesel": PESEL}


async def test_a_streamed_messages_answer_comes_back_restored_as_named_events():
    received = []

    def tool_input(body):
        return {"name": "<OSOBA_1>"}

    async with client(_messages_provider(received, tool_input=tool_input)) as gw:
        response = await gw.post(
            "/v1/messages", json=messages_body("Jan Kowalski dzwonił.", stream=True)
        )
    lines = response.text.splitlines()
    events = [json.loads(line[6:]) for line in lines if line.startswith("data: ")]
    names = [line[7:] for line in lines if line.startswith("event: ")]
    assert names == [event["type"] for event in events]
    deltas = [e["delta"] for e in events if e["type"] == "content_block_delta"]
    text = "".join(d["text"] for d in deltas if d["type"] == "text_delta")
    assert text == "Echo: Jan Kowalski dzwonił."
    arguments = "".join(d["partial_json"] for d in deltas if d["type"] == "input_json_delta")
    assert json.loads(arguments) == {"name": "Jan Kowalski"}
    thinking = "".join(d["thinking"] for d in deltas if d["type"] == "thinking_delta")
    assert thinking == THINKING["thinking"]
    assert events[-1]["type"] == "message_stop"
    assert "Kowalski" not in json.dumps(received[0][1], ensure_ascii=False)


async def test_a_thinking_block_in_the_history_goes_back_as_it_came():
    """The provider checks a thinking block's signature, so it must come back unchanged."""
    received = []
    body = messages_body("Jan Kowalski pyta o fakturę.")
    body["messages"] = [
        {"role": "user", "content": "Kto dzwonił?"},
        {"role": "assistant", "content": [dict(THINKING), {"type": "text", "text": "Klient."}]},
        *body["messages"],
    ]
    async with client(_messages_provider(received)) as gw:
        response = await gw.post("/v1/messages", json=body)
    assert response.status_code == 200
    assert received[0][1]["messages"][1]["content"][0] == THINKING


async def test_counting_tokens_is_asked_for_masked_text():
    received = []

    def answer(request):
        received.append(json.loads(request.content))
        return httpx.Response(200, json={"input_tokens": 12})

    async with client(answer) as gw:
        response = await gw.post(
            "/v1/messages/count_tokens", json=messages_body(f"Jan Kowalski, PESEL {PESEL}.")
        )
    assert response.json() == {"input_tokens": 12}
    sent = json.dumps(received[0], ensure_ascii=False)
    assert "Kowalski" not in sent
    assert PESEL not in sent


async def test_an_anthropic_client_s_key_is_its_x_api_key_and_the_gateway_s_never_goes_on():
    """Anthropic's clients send their key as x-api-key. With a gateway key the client sends that
    one there, and the provider gets the operator's key as x-api-key, or none."""
    received = []
    headers = {"x-api-key": "local-secret", "anthropic-version": "2023-06-01"}
    async with client(
        _messages_provider(received), gateway_key="local-secret", upstream_key="sk-ant-operator"
    ) as gw:
        refused = await gw.post("/v1/messages", json=messages_body("Hej."))
        allowed = await gw.post("/v1/messages", json=messages_body("Hej."), headers=headers)
    assert refused.status_code == 401
    assert allowed.status_code == 200
    request = received[0][0]
    assert request.headers["x-api-key"] == "sk-ant-operator"
    assert request.headers["anthropic-version"] == "2023-06-01"
    assert "authorization" not in request.headers

    received.clear()
    async with client(_messages_provider(received), gateway_key="local-secret") as gw:
        await gw.post("/v1/messages", json=messages_body("Hej."), headers=headers)
    assert "x-api-key" not in received[0][0].headers

    received.clear()
    own = {"x-api-key": "sk-ant-own"}
    async with client(_messages_provider(received)) as gw:
        await gw.post("/v1/messages", json=messages_body("Hej."), headers=own)
    assert received[0][0].headers["x-api-key"] == "sk-ant-own"


async def test_a_base_url_that_ends_in_v1_works_for_an_anthropic_client_too():
    """Anthropic's SDKs add /v1/messages to their base URL, so one given the base URL of an OpenAI
    client, ending in /v1, asks for /v1/v1/messages."""
    received = []
    async with client(_messages_provider(received)) as gw:
        response = await gw.post("/v1/v1/messages", json=messages_body(f"PESEL {PESEL}."))
    assert response.status_code == 200
    assert str(received[0][0].url) == "https://provider.test/v1/messages"
    assert PESEL in response.json()["content"][1]["text"]
    assert PESEL not in received[0][0].content.decode()


async def test_a_name_found_late_in_a_tool_result_goes_out_masked_and_the_call_is_sent():
    """An agent's tool returned JSON with a person's name first in a list of tags, where nothing
    recognised it, and then in a sentence that did. The last check found the name in the tags and
    refused the call, and the agent got an error three times; a surname alone there went out."""
    provider = Provider()
    result = {"tags": ["Bożydar Wąsowicz", "Kowalski"], "note": "Dzwonił Pan Bożydar Wąsowicz."}
    result["note"] += " Jan Kowalski prosi o fakturę."
    call = {"id": "call_1", "type": "function", "function": {"name": "ticket", "arguments": "{}"}}
    body = chat("Sprawdź zgłoszenie.")
    body["messages"] += [
        {"role": "assistant", "content": None, "tool_calls": [call]},
        {
            "role": "tool",
            "tool_call_id": "call_1",
            "content": json.dumps(result, ensure_ascii=False),
        },
    ]
    async with client(provider) as gw:
        response = await gw.post("/v1/chat/completions", json=body)
    assert response.status_code == 200
    assert "Wąsowicz" not in provider.sent()
    assert "Kowalski" not in provider.sent()


# --- return_pii_map: the call's mapping, for a client that keeps its own records ---


def _sse_events(text):
    """The data of each event of a stream, as an SSE client reads them: split at blank lines."""
    events = []
    for block in text.split("\n\n"):
        data = [line[5:].strip() for line in block.splitlines() if line.startswith("data:")]
        if data:
            events.append("\n".join(data))
    return events


async def test_a_client_that_asks_gets_the_call_s_mapping_and_the_provider_never_sees_the_flag():
    provider = Provider()
    async with client(provider, pii_map=True) as gw:
        response = await gw.post(
            "/v1/chat/completions",
            json=chat(f"Jan Kowalski, PESEL {PESEL}", return_pii_map=True),
        )
    assert response.status_code == 200
    answer = response.json()
    assert answer["return_pii_map"] == {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": PESEL}
    assert answer["choices"][0]["message"]["content"] == f"Echo: Jan Kowalski, PESEL {PESEL}"
    assert "return_pii_map" not in provider.requests[0][1]


async def test_without_the_operator_s_switch_a_client_cannot_have_the_mapping():
    """The mapping holds the originals, and with stable tokens it tells which token stands for
    which value: only an operator who started the gateway with --pii-map hands it out."""
    provider = Provider()
    async with client(provider) as gw:
        refused = await gw.post(
            "/v1/chat/completions", json=chat("Jan Kowalski", return_pii_map=True)
        )
        plain = await gw.post(
            "/v1/chat/completions", json=chat("Jan Kowalski", return_pii_map=False)
        )
    assert refused.status_code == 400
    assert refused.json()["error"]["code"] == "pii_map_off"
    assert plain.status_code == 200
    assert "return_pii_map" not in plain.json()
    assert len(provider.requests) == 1
    assert "return_pii_map" not in provider.requests[0][1]


@pytest.mark.parametrize("flag", ["yes", 1, None])
async def test_a_flag_that_is_not_true_or_false_is_refused_and_nothing_is_sent(flag):
    provider = Provider()
    async with client(provider, pii_map=True) as gw:
        response = await gw.post(
            "/v1/chat/completions", json=chat("Jan Kowalski", return_pii_map=flag)
        )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert provider.requests == []


async def test_a_token_the_client_wrote_itself_is_not_in_the_mapping_it_gets_back():
    async with client(Provider(), pii_map=True) as gw:
        response = await gw.post(
            "/v1/chat/completions", json=chat("Jan Kowalski i <PESEL_1>", return_pii_map=True)
        )
    assert response.json()["return_pii_map"] == {"<OSOBA_1>": "Jan Kowalski"}


async def test_a_streamed_chat_carries_the_mapping_in_an_event_of_its_own_before_done():
    """Every event stays one JSON object: a client reading the stream as SSE gets each chunk,
    the mapping, and [DONE] apart."""
    async with client(Provider(), pii_map=True) as gw:
        response = await gw.post(
            "/v1/chat/completions",
            json=chat("Jan Kowalski", stream=True, return_pii_map=True),
        )
    events = _sse_events(response.text)
    assert events[-1] == "[DONE]"
    *chunks, last = [json.loads(event) for event in events[:-1]]
    assert last["return_pii_map"] == {"<OSOBA_1>": "Jan Kowalski"}
    assert last["choices"] == []
    assert last["id"] == "s1"
    assert not any("return_pii_map" in chunk for chunk in chunks)
    text = "".join(c["choices"][0]["delta"].get("content", "") for c in chunks if c["choices"])
    assert text == "Echo: Jan Kowalski"


async def test_a_streamed_chat_without_done_still_ends_with_the_mapping():
    lines = ['data: {"id": "s1", "choices": [{"index": 0, "delta": {"content": "Tak"}}]}\n\n']
    async with client(_stream_provider(lines), pii_map=True) as gw:
        response = await gw.post(
            "/v1/chat/completions", json=chat("Jan Kowalski?", stream=True, return_pii_map=True)
        )
    events = [json.loads(event) for event in _sse_events(response.text)]
    assert events[-1]["return_pii_map"] == {"<OSOBA_1>": "Jan Kowalski"}


async def test_the_responses_api_carries_the_mapping_in_the_answer_and_its_completed_event():
    received = []
    async with client(_responses_provider(received), pii_map=True) as gw:
        plain = await gw.post(
            "/v1/responses", json=responses_body("Jan Kowalski dzwonił.", return_pii_map=True)
        )
        streamed = await gw.post(
            "/v1/responses",
            json=responses_body("Jan Kowalski dzwonił.", stream=True, return_pii_map=True),
        )
    expected = {"<OSOBA_1>": "Jan Kowalski"}
    assert plain.json()["return_pii_map"] == expected
    events = [json.loads(event) for event in _sse_events(streamed.text)]
    names = [line[7:] for line in streamed.text.splitlines() if line.startswith("event: ")]
    assert names == [event["type"] for event in events]
    assert [e["type"] for e in events if "return_pii_map" in e] == ["response.completed"]
    assert events[-1]["return_pii_map"] == expected
    assert not any("return_pii_map" in body for body in received)


async def test_the_messages_api_carries_the_mapping_in_the_answer_and_in_message_stop():
    received = []
    async with client(_messages_provider(received), pii_map=True) as gw:
        plain = await gw.post(
            "/v1/messages", json=messages_body("Jan Kowalski dzwonił.", return_pii_map=True)
        )
        streamed = await gw.post(
            "/v1/messages",
            json=messages_body("Jan Kowalski dzwonił.", stream=True, return_pii_map=True),
        )
    expected = {"<OSOBA_1>": "Jan Kowalski"}
    assert plain.json()["return_pii_map"] == expected
    events = [json.loads(event) for event in _sse_events(streamed.text)]
    assert [e["type"] for e in events if "return_pii_map" in e] == ["message_stop"]
    assert events[-1]["return_pii_map"] == expected
    assert not any("return_pii_map" in body for _, body in received)


async def test_embeddings_carry_the_mapping_of_their_input():
    provider = Provider()
    async with client(provider, pii_map=True) as gw:
        response = await gw.post(
            "/v1/embeddings",
            json={"model": "e", "input": "Jan Kowalski", "return_pii_map": True},
        )
    assert response.status_code == 200
    assert response.json()["return_pii_map"] == {"<OSOBA_1>": "Jan Kowalski"}
    assert response.json()["data"] == [{"embedding": [0.1, 0.2]}]
    assert "return_pii_map" not in provider.requests[0][1]


async def test_a_provider_s_error_comes_back_as_it_was_without_the_mapping():
    async with client(Provider(status=429), pii_map=True) as gw:
        response = await gw.post(
            "/v1/chat/completions", json=chat("Jan Kowalski", return_pii_map=True)
        )
    assert response.status_code == 429
    assert "return_pii_map" not in response.text
    assert "Kowalski" not in response.text


@pytest.mark.parametrize("separator", ["\u2028", "\u2029", "\x85"])
async def test_a_line_separator_inside_a_streamed_event_does_not_cut_it(separator):
    """httpx ends a line at these too: the event was cut in two, and its token never restored."""
    chunk = {"id": "s1", "choices": [{"index": 0, "delta": {"content": f"A{separator}<OSOBA_1>"}}]}
    event = f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
    async with client(_stream_provider([event, "data: [DONE]\n\n"])) as gw:
        response = await gw.post("/v1/chat/completions", json=chat("Jan Kowalski?", stream=True))
    assert separator not in response.text  # escaped, for a client that ends lines there as well
    events = [json.loads(line[6:]) for line in response.text.split("\n") if line[:7] == "data: {"]
    text = "".join(event["choices"][0]["delta"]["content"] for event in events)
    assert text == f"A{separator}Jan Kowalski"


async def test_the_lines_of_a_stream_are_the_same_however_its_bytes_are_cut():
    from polanon.gateway.app import _event_lines

    stream = "event: a\r\ndata: ż\u2028ó\r\n\r\ndata: b\rdata: c\n\ndata: łd".encode()
    lines = ["event: a", "data: ż\u2028ó", "", "data: b", "data: c", "", "data: łd"]
    for size in range(1, len(stream) + 1):

        async def cut(size=size):
            for start in range(0, len(stream), size):
                yield stream[start : start + size]
                yield b""

        assert [line async for line in _event_lines(cut())] == lines


async def test_the_last_check_runs_off_the_event_loop(monkeypatch):
    """It reads the whole payload: on the loop, a long request held up every other stream."""
    from polanon.gateway import app

    threads = []
    check = app.leaked_tokens

    def noted(*args):
        threads.append(threading.get_ident())
        return check(*args)

    monkeypatch.setattr(app, "leaked_tokens", noted)
    async with client(Provider()) as gw:
        response = await gw.post("/v1/chat/completions", json=chat("Jan Kowalski dzwonił."))
    assert response.status_code == 200
    assert len(threads) == 1
    assert threads[0] != threading.get_ident()


async def _asked(gateway, method, path, headers=()):
    """The answer's messages for a path as a server decodes it: httpx would tidy up its dots."""
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": method, "path": path, "headers": list(headers)}
    await gateway(scope, receive, send)
    return sent


@pytest.mark.parametrize(
    "path",
    [
        "/v1/models/../files",
        "/v1/models/..",
        "/v1/models/../../other-tenant/v1/files",
        "/v1/models/gpt-test/../../files",
        "/v1/models/./gpt-test",
        "/v1/models//files",
        "/v1/models/%2e%2e/files",
        "/v1/models/..\\files",
        "/v1/models/gpt-test?limit=100",
        "/v1/models/gpt-test#files",
    ],
)
async def test_a_path_that_leads_out_of_the_models_is_refused_and_nothing_is_sent(path):
    """It took any GET to the provider with the operator's key; a model's id may hold slashes."""
    provider = Provider()
    gateway = Gateway(
        ANONYMIZER,
        GatewayConfig(upstream="https://provider.test/v1", upstream_key="sk-operator"),
        transport=httpx.MockTransport(provider),
    )
    refused = await _asked(gateway, "GET", path)
    assert refused[0]["status"] == 404
    assert json.loads(refused[1]["body"])["error"]["code"] == "unsupported_endpoint"
    assert provider.requests == []
    for model in ("meta-llama/Llama-3.1-8B", "llama3:8b", "ft:gpt-test:firma::a1"):
        answered = await _asked(gateway, "GET", f"/v1/models/{model}")
        assert answered[0]["status"] == 200
        assert str(provider.requests[-1][0].url) == f"https://provider.test/v1/models/{model}"


async def test_a_cookie_the_provider_sets_for_one_client_never_goes_out_with_another_s_call():
    cookies = []

    def provider(request):
        cookies.append(request.headers.get("cookie"))
        message = {"role": "assistant", "content": "Dobrze."}
        answer = {"id": "r1", "choices": [{"index": 0, "message": message}]}
        headers = {"set-cookie": "session=first; Path=/", "x-request-id": "req-1"}
        return httpx.Response(200, json=answer, headers=headers)

    async with client(provider) as gw:
        answers = [await gw.post("/v1/chat/completions", json=chat("Hej.")) for _ in range(2)]
        answers.append(await gw.get("/v1/models"))
    assert cookies == [None, None, None]
    for answer in answers:
        assert "set-cookie" not in answer.headers
        assert answer.headers["x-request-id"] == "req-1"


async def test_a_password_in_the_upstream_reaches_the_provider_and_never_the_log(caplog):
    """httpx logs the address of each call, and the gateway's command turns its log on."""
    caplog.set_level(logging.INFO)
    provider = Provider()
    config = GatewayConfig(upstream="https://operator:atrapa%2Dhasla@provider.test/v1")
    gateway = Gateway(ANONYMIZER, config, transport=httpx.MockTransport(provider))
    transport = httpx.ASGITransport(app=gateway)
    async with httpx.AsyncClient(transport=transport, base_url="http://gw") as gw:
        await gw.post("/v1/chat/completions", json=chat("Hej."))
        await gw.get("/v1/models")
    assert "https://provider.test/v1/models" in caplog.text
    for shown in (caplog.text, repr(config)):
        assert "atrapa" not in shown
    login = httpx.BasicAuth("operator", "atrapa-hasla")._auth_header
    for request, _ in provider.requests:
        assert request.headers["authorization"] == login


#: What a proxy, a chat or an HTTP library adds to a call, and no provider's API reads.
NOT_THE_PROVIDER_S = {
    "x-forwarded-for": "192.0.2.7",
    "x-real-ip": "192.0.2.7",
    "forwarded": "for=192.0.2.7",
    "x-user-email": "jan.testowy@example.com",
    "accept-language": "pl",
    "connection": "close, x-title",
    "x-title": "named in Connection",
    "proxy-connection": "keep-alive",
    "trailer": "x-t",
    "expect": "100-continue",
    "content-encoding": "identity",
}
#: What the clients of the providers' APIs send, and the providers read.
THE_PROVIDER_S = {
    "openai-organization": "org-test",
    "anthropic-beta": "tools-test",
    "x-stainless-lang": "python",
    "http-referer": "https://app.example",
    "user-agent": "tool/1.0",
}


@pytest.mark.parametrize("path", ["/v1/chat/completions", "/v1/models"])
async def test_only_the_headers_a_provider_reads_go_on(path):
    """A header is not masked, so one that names the user went to the provider in clear."""
    provider = Provider()
    headers = {**NOT_THE_PROVIDER_S, **THE_PROVIDER_S}
    async with client(provider) as gw:
        if path.endswith("models"):
            await gw.get(path, headers=headers)
        else:
            await gw.post(path, json=chat("Hej."), headers=headers)
    got = provider.requests[0][0].headers
    assert {name: got.get(name) for name in THE_PROVIDER_S} == THE_PROVIDER_S
    assert got["connection"] == "keep-alive"  # the gateway's own connection
    assert [name for name in NOT_THE_PROVIDER_S if name != "connection" and name in got] == []


async def test_a_header_the_operator_names_goes_on_and_no_other():
    provider = Provider()
    sent = {"helicone-auth": "Bearer h", "x-user-email": "jan.testowy@example.com"}
    async with client(provider, pass_headers=("Helicone-Auth",)) as gw:
        await gw.post("/v1/chat/completions", json=chat("Hej."), headers=sent)
    got = provider.requests[0][0].headers
    assert got["helicone-auth"] == "Bearer h"
    assert "x-user-email" not in got


@pytest.mark.parametrize("name", ["Authorization", "api-key", "Cookie", "Connection", "a b", ""])
def test_a_header_that_ends_at_the_gateway_cannot_be_passed_on(name):
    with pytest.raises(ValueError, match=r"cannot be passed on|not the name of a header"):
        GatewayConfig(pass_headers=(name,))
    with pytest.raises(ValueError, match="tuple"):
        GatewayConfig(pass_headers="Helicone-Auth")


@pytest.mark.parametrize("name", ["api-key", "x-goog-api-key"])
async def test_a_client_s_key_goes_on_only_when_the_gateway_has_no_key(name):
    """Azure's and Google's clients send their key in a header of its own."""
    for keys, expected in [
        ({}, "sk-client"),
        ({"gateway_key": "local-secret"}, None),
        ({"upstream_key": "sk-operator"}, None),
    ]:
        provider = Provider()
        headers = {name: "sk-client"}
        if "gateway_key" in keys:
            headers["authorization"] = "Bearer local-secret"
        async with client(provider, **keys) as gw:
            await gw.post("/v1/chat/completions", json=chat("Hej."), headers=headers)
        assert provider.requests[0][0].headers.get(name) == expected


@pytest.mark.parametrize("status", [200, 429])
async def test_the_headers_of_the_provider_s_connection_do_not_come_back(status):
    own = {
        "connection": "upgrade, x-hop",
        "x-hop": "1",
        "upgrade": "h2c",
        "proxy-authenticate": "Basic",
        "trailer": "x-t",
    }

    def provider(request):
        answer = {"id": "r1", "choices": []}
        return httpx.Response(status, json=answer, headers={**own, "retry-after": "3"})

    async with client(provider) as gw:
        response = await gw.post("/v1/chat/completions", json=chat("Hej."))
    assert response.status_code == status
    assert [name for name in own if name in response.headers] == []
    assert response.headers["retry-after"] == "3"


async def test_without_a_key_the_gateway_does_not_answer_under_a_public_name():
    """A page whose domain was pointed at 127.0.0.1 (DNS rebinding) sends no Origin with a GET."""
    provider = Provider()
    async with client(provider) as gw:
        for path in ("/v1/models", "/polanon/x"):
            for host in (
                "evil.example",
                "evil.example:8787",
                "evil.example.",
                "127.0.0.1.evil.example",
            ):
                refused = await gw.get(path, headers={"host": host})
                assert refused.status_code == 403
                assert refused.json()["error"]["code"] == "host_not_allowed"
        assert provider.requests == []
        assert (await gw.get("/health", headers={"host": "evil.example"})).status_code == 200
        own = ["127.0.0.1:8787", "[::1]:8787", "localhost:8787", "gateway:8787", "192.0.2.7"]
        for host in [*own, "host.docker.internal:8787", "polanon.localhost"]:
            assert (await gw.get("/v1/models", headers={"host": host})).status_code == 200


async def test_with_a_key_the_gateway_answers_under_any_name():
    """The key keeps a page out, and a gateway behind a proxy is called by the proxy's name."""
    named = {"host": "gateway.example.com"}
    async with client(Provider(), gateway_key="local-secret") as gw:
        key = {"authorization": "Bearer local-secret"}
        assert (await gw.get("/v1/models", headers={**named, **key})).status_code == 200
    async with client(Provider(), extension_token="t0ken") as gw:
        key = {"authorization": "Bearer t0ken"}
        masked = await gw.post("/polanon/mask", json={"text": "Hej."}, headers={**named, **key})
        assert masked.status_code == 200
        # The extension's token opens nothing else, so the provider's endpoints have no key.
        assert (await gw.get("/v1/models", headers={**named, **key})).status_code == 403


@pytest.mark.parametrize("after", [0, 1], ids=["before the first byte", "after the first event"])
async def test_a_client_that_goes_away_stops_the_provider_s_stream(after, caplog):
    """The answer was read to its end, and the operator paid for all of it."""
    caplog.set_level(logging.INFO, logger="polanon.gateway")
    events = 100
    taken = []
    asked, first = asyncio.Event(), asyncio.Event()

    async def body():
        for number in range(events):
            taken.append(number)
            chunk = {"id": "s1", "choices": [{"index": 0, "delta": {"content": "a"}}]}
            yield f"data: {json.dumps(chunk)}\n\n".encode()
            await asyncio.sleep(0.005)

    async def provider(request):
        asked.set()
        if not after:
            await asyncio.sleep(0.2)
        return httpx.Response(200, content=body())

    gateway = Gateway(
        ANONYMIZER,
        GatewayConfig(upstream="https://provider.test/v1"),
        transport=httpx.MockTransport(provider),
    )
    request = json.dumps(chat("Hej.", stream=True)).encode()
    messages = [{"type": "http.request", "body": request, "more_body": False}]

    async def receive():
        if messages:
            return messages.pop()
        await (first if after else asked).wait()
        return {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == "http.response.body":
            first.set()

    scope = {"type": "http", "method": "POST", "path": "/v1/chat/completions", "headers": []}
    await gateway(scope, receive, send)
    assert len(taken) <= 2 * after
    assert "-> 499" in caplog.text
    async with client(Provider()) as gw:
        await gw.post("/v1/chat/completions", json=chat("Hej.", stream=True))
    assert "-> 200" in caplog.text


@pytest.mark.parametrize("streamed", [False, True])
@pytest.mark.parametrize("path", ["/v1/chat/completions", "/v1/responses", "/v1/messages"])
async def test_an_error_that_quotes_the_operator_s_key_comes_back_without_it(path, streamed):
    key = "sk-operator-secret"
    error = {"type": "error", "error": {"message": f"Incorrect API key provided: {key}."}}

    def refusing(request):
        return httpx.Response(401, json=error, headers={"x-reason": f"key {key}"})

    def breaking(request):
        return httpx.Response(200, content=f"data: {json.dumps(error)}\n\n".encode())

    fields = {"input": "Hej."} if path.endswith("responses") else chat("Hej.")
    async with client(refusing, upstream_key=key) as gw:
        answers = [await gw.post(path, json={**fields, "stream": streamed})]
        answers.append(await gw.get("/v1/models"))
    if streamed:
        async with client(breaking, upstream_key=key) as gw:
            answers.append(await gw.post(path, json={**fields, "stream": True}))
    for answer in answers:
        assert key not in f"{answer.headers}{answer.text}"
        assert "Incorrect API key provided: ***." in answer.text


async def test_only_an_error_loses_the_key_and_only_a_key_that_is_a_secret():
    """Local models take any key, often their own name, which their errors and answers hold too."""

    def failing(key):
        error = {"error": {"message": f"run {key} pull first"}}
        return client(lambda _: httpx.Response(404, json=error), upstream_key=key)

    for key, shown in [("sk-operator-secret", "***"), ("ollama", "ollama")]:
        async with failing(key) as gw:
            answer = await gw.post("/v1/chat/completions", json=chat("Hej."))
        assert answer.json()["error"]["message"] == f"run {shown} pull first"
    async with client(Provider(), upstream_key="lm-studio") as gw:
        for streamed in (False, True):
            asked = chat("Czym jest lm-studio?", stream=streamed)
            answer = await gw.post("/v1/chat/completions", json=asked)
            text = _streamed_text(answer) if streamed else answer.text
            assert "Czym jest lm-studio?" in text


@pytest.mark.parametrize(
    ("language", "name"), [("pl", "Jan Token"), ("pl", "Anna Dane"), ("en", "Jan Treat")]
)
async def test_a_name_that_is_a_word_of_the_gateways_own_note_does_not_stop_the_call(
    language, name
):
    """The note about tokens is the gateway's, so the last check finds no value of anybody in it."""
    provider = Provider()
    async with client(provider, instructions=language) as gw:
        response = await gw.post("/v1/chat/completions", json=chat(f"Dzwonił pan {name}."))
    assert response.status_code == 200
    assert name not in provider.sent()
    assert name in response.json()["choices"][0]["message"]["content"]
