"""R61: shapes of calls, answers and server messages the gateway's coverage left out."""

import asyncio
import json

import pytest

httpx = pytest.importorskip("httpx")

from polanon.gateway.payloads import ChatStream  # noqa: E402
from tests.test_gateway_hardening import (  # noqa: E402
    CHAT,
    EMAIL,
    SSE,
    answer,
    call,
    chat,
    data_of,
    delta,
    events,
    gateway,
)

MESSAGES = "/v1/messages"


@pytest.mark.parametrize("messages", [None, [], {}, "Hej."])
async def test_a_message_request_without_messages_is_refused(messages):
    response, sent = await call(answer(), {"messages": messages}, MESSAGES)
    assert (response.status_code, sent) == (400, [])


@pytest.mark.parametrize("field", ["output_format", "output_config"])
async def test_the_answer_format_of_a_message_request_is_masked(field):
    schema = {"type": "object", "properties": {"a": {"type": "string", "description": EMAIL}}}
    held = {"type": "json_schema", "schema": schema}
    given = held if field == "output_format" else {"format": held}
    _, [sent] = await call(answer(), chat(**{field: given}), MESSAGES)
    assert EMAIL not in sent.content.decode()
    assert "<EMAIL_1>" in json.dumps(json.loads(sent.content)[field])


@pytest.mark.parametrize("path", [CHAT, MESSAGES])
async def test_a_request_nested_past_reading_is_refused_and_not_sent(path):
    deep = json.dumps(chat())[:-1] + ', "metadata": ' + '{"a":' * 5000 + "1" + "}" * 5000 + "}"
    response, sent = await call(answer(), path=path, content=deep.encode())
    # A421: 503 today, though the client is the one to change something.
    assert response.status_code in (400, 503)
    assert sent == []


async def test_a_reasoning_detail_of_another_shape_passes_through_a_stream():
    chunks = [
        delta(reasoning_details=["znak", {"index": 0, "text": "o <EMA"}]),
        delta(reasoning_details=[{"index": 0, "text": "IL_1>"}], tool_calls=["x"]),
    ]
    response, _ = await call(events(*chunks), chat(EMAIL, stream=True))
    details = [
        piece
        for chunk in data_of(response)
        for piece in chunk["choices"][0]["delta"].get("reasoning_details", [])
    ]
    assert details[0] == "znak"
    told = "".join(piece["text"] for piece in details if isinstance(piece, dict))
    assert told == f"o {EMAIL}"


def test_a_token_cut_off_in_a_reasoning_detail_comes_out_when_the_choice_ends():
    stream = ChatStream({"<EMAIL_1>": EMAIL})
    cut = {"type": "reasoning.text", "index": 3, "text": "o <EMA"}
    first = stream.chunk(delta(reasoning_details=[cut]))
    last = stream.chunk({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
    pieces = [
        piece
        for chunk in (first, last)
        for piece in chunk["choices"][0]["delta"].get("reasoning_details", [])
    ]
    assert "".join(piece["text"] for piece in pieces) == "o <EMA"
    assert pieces[-1] == {"type": "reasoning.text", "index": 3, "text": "<EMA"}


async def test_the_lifespan_passes_over_a_message_it_does_not_know():
    told = iter(["lifespan.startup", "lifespan.inne", "lifespan.shutdown"])
    said = []

    async def receive():
        return {"type": next(told)}

    async def send(message):
        said.append(message["type"])

    await gateway(answer())({"type": "lifespan"}, receive, send)
    assert said == ["lifespan.startup.complete", "lifespan.shutdown.complete"]


async def test_a_failure_after_the_answer_began_ends_the_connection_with_no_second_answer(caplog):
    """The status is out already, and neither the log nor the error quotes the call."""
    provider = httpx.Response(200, headers=SSE, content=b"data: {}\n\n")
    app = gateway(lambda _: provider)
    given = [{"type": "http.request", "body": json.dumps(chat(stream=True)).encode()}]
    said = []

    async def receive():
        if given:
            return given.pop()
        await asyncio.sleep(30)
        return {"type": "http.disconnect"}

    async def send(message):
        said.append(message["type"])
        if message["type"] == "http.response.body":
            raise RuntimeError(f"about {EMAIL}")

    scope = {"type": "http", "method": "POST", "path": CHAT, "headers": [], "query_string": b""}
    with pytest.raises(Exception, match="RuntimeError") as caught:
        await asyncio.wait_for(app(scope, receive, send), 10)
    assert EMAIL not in str(caught.value) + caplog.text
    assert said.count("http.response.start") == 1
