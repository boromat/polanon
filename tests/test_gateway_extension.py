"""The extension API: what a browser extension calls to mask what its user types into a web chat
and to restore the chat's answer on the user's screen, keeping the mapping of each thread itself.

docs/EXTENSION_API.md is the contract these tests hold the gateway to.
"""

import json
import logging

import pytest

httpx = pytest.importorskip("httpx")

from polanon import Anonymizer, MaskingUnavailableError, default_guards, token_instructions  # noqa: E402
from polanon.gateway import app as gateway_app  # noqa: E402
from polanon.gateway.app import Gateway, GatewayConfig  # noqa: E402

ANONYMIZER = Anonymizer(default_guards(with_ner=False))
PESEL = "50810112354"
RAW = ("Jan Kowalski", "Kowalski", PESEL, "Anna Nowak")
#: The origin of an extension in Chrome, and of one installed in Firefox, which gives every
#: installation a UUID of its own.
CHROME = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
FIREFOX = "moz-extension://0f1e2d3c-4b5a-4978-8a9b-0c1d2e3f4a5b"
TOKEN = "t0ken-for-the-tests_only"
AUTH = {"authorization": f"Bearer {TOKEN}"}
MASK, RESTORE = "/polanon/mask", "/polanon/restore"


class Provider:
    """A provider that records what reaches it; the extension API must never call it."""

    def __init__(self):
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        message = {"role": "assistant", "content": "Dobrze."}
        return httpx.Response(200, json={"id": "r1", "choices": [{"index": 0, "message": message}]})


def client(provider=None, **config):
    """The gateway over ASGI; with a provider it has an upstream, without one it has none."""
    if provider is not None:
        config = {"upstream": "https://provider.test/v1", **config}
    transport = None if provider is None else httpx.MockTransport(provider)
    gateway = Gateway(ANONYMIZER, GatewayConfig(**config), transport=transport)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=gateway), base_url="http://gw")


def chat(content):
    return {"model": "gpt-test", "messages": [{"role": "user", "content": content}]}


async def test_mask_then_restore_across_two_turns_of_one_thread_with_one_mapping():
    """What an extension does in a web chat: it masks what the user typed, keeps the mapping the
    gateway answers with, restores the chat's answer on the user's screen, and masks the next
    message of the thread with that mapping, so a person keeps one token throughout."""
    async with client(extension_token=TOKEN) as gw:
        first = await gw.post(
            MASK, json={"text": f"Jan Kowalski, PESEL {PESEL}, prosi o fakturę."}, headers=AUTH
        )
        thread = first.json()["mapping"]
        answer = "Dzień dobry <OSOBA_1:wołacz>, faktura dla PESEL <PESEL_1> jest gotowa."
        shown = await gw.post(RESTORE, json={"text": answer, "mapping": thread}, headers=AUTH)
        typed = "Anna Nowak pyta, czy Jan Kowalski dostał fakturę. Kowalskiemu wyślij też kopię."
        second = await gw.post(MASK, json={"text": typed, "mapping": thread}, headers=AUTH)
        thread = second.json()["mapping"]
        answer = (
            "<OSOBA_2:mianownik> dostanie kopię faktury <OSOBA_1:dopełniacz>, "
            "a <OSOBA_1:nazwisko:celownik> wyślę oryginał (<PESEL_1>)."
        )
        shown_again = await gw.post(RESTORE, json={"text": answer, "mapping": thread}, headers=AUTH)
    assert first.status_code == second.status_code == 200
    assert first.json()["text"] == "<OSOBA_1>, PESEL <PESEL_1>, prosi o fakturę."
    assert first.json()["mapping"] == {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": PESEL}
    assert shown.json() == {
        "text": f"Dzień dobry Janie Kowalski, faktura dla PESEL {PESEL} jest gotowa."
    }
    # The surname alone takes its person's token, and the mapping keeps it under that token.
    assert second.json()["text"] == (
        "<OSOBA_2> pyta, czy <OSOBA_1> dostał fakturę. "
        "<OSOBA_1:nazwisko:celownik> wyślij też kopię."
    )
    assert thread == {
        "<OSOBA_1>": "Jan Kowalski",
        "<PESEL_1>": PESEL,
        "<OSOBA_2>": "Anna Nowak",
        "<OSOBA_1:nazwisko:celownik>": "Kowalskiemu",
    }
    assert shown_again.status_code == 200
    assert shown_again.json() == {
        "text": f"Anna Nowak dostanie kopię faktury Jana Kowalskiego, a Kowalskiemu wyślę "
        f"oryginał ({PESEL})."
    }


async def test_a_token_typed_back_stays_the_thread_s_and_a_placeholder_stands_for_itself():
    """A user who copies a token from the chat writes the thread's own token: it stays as it is.
    A placeholder the user made up stands for itself in the mapping, so no value of a later
    message is given it, and it comes back as it was written."""
    thread = {"<OSOBA_1>": "Jan Kowalski"}
    async with client() as gw:
        masked = await gw.post(
            MASK, json={"text": f"Co z <OSOBA_1>? Wpisz <PESEL_1>, nie {PESEL}.", "mapping": thread}
        )
        shown = await gw.post(
            RESTORE,
            json={"text": "Wpisałem <PESEL_1> i <PESEL_2>.", "mapping": masked.json()["mapping"]},
        )
    assert masked.json()["text"] == "Co z <OSOBA_1>? Wpisz <PESEL_1>, nie <PESEL_2>."
    assert masked.json()["mapping"] == {
        "<OSOBA_1>": "Jan Kowalski",
        "<PESEL_1>": "<PESEL_1>",
        "<PESEL_2>": PESEL,
    }
    assert shown.json() == {"text": f"Wpisałem <PESEL_1> i {PESEL}."}


async def test_a_mapping_that_holds_a_surname_s_key_is_taken_as_the_masking_wrote_it():
    """A surname written alone is kept under its person's token, ``<OSOBA_1:nazwisko>``: such a
    key comes back with the next message of the thread and is taken like any other."""
    thread = {"<OSOBA_1>": "Jan Kowalski", "<OSOBA_1:nazwisko>": "Kowalski"}
    async with client() as gw:
        masked = await gw.post(MASK, json={"text": "Kowalski dzwonił.", "mapping": thread})
        shown = await gw.post(
            RESTORE,
            json={"text": "<OSOBA_1:nazwisko> oddzwoni.", "mapping": masked.json()["mapping"]},
        )
    assert masked.status_code == 200
    assert masked.json()["text"] == "<OSOBA_1:nazwisko> dzwonił."
    assert masked.json()["mapping"] == thread
    assert shown.json() == {"text": "Kowalski oddzwoni."}


async def test_a_thread_keeps_the_tokens_of_land_registers_points_invoices_and_case_references():
    """Every type the masking gives a token goes into the thread's mapping like a person: the
    mapping comes back with the next message, keeps the land register's token, and restores the
    answers of both turns."""
    land_register = "WA1M/00012345/1"
    point = "50.0413, 21.9990"
    invoice = "1111111111-20260215-00A3F19C0B7E-26"
    case = "GK.6730.123.2024.AB"
    async with client() as gw:
        first = await gw.post(
            MASK,
            json={"text": f"Działka z księgą wieczystą {land_register}, pozycja GPS {point}."},
        )
        thread = first.json()["mapping"]
        shown = await gw.post(
            RESTORE, json={"text": "Księga <KW_1> leży w punkcie <GPS_1>.", "mapping": thread}
        )
        typed = f"Faktura KSeF {invoice} dotyczy KW {land_register}. Znak sprawy {case}"
        second = await gw.post(MASK, json={"text": typed, "mapping": thread})
        thread = second.json()["mapping"]
        answer = "Faktura <KSEF_1> do <KW_1>, sprawa <ZNAK_SPRAWY_1>, punkt <GPS_1>."
        shown_again = await gw.post(RESTORE, json={"text": answer, "mapping": thread})
    assert first.json()["text"] == "Działka z księgą wieczystą <KW_1>, pozycja GPS <GPS_1>."
    assert shown.json() == {"text": f"Księga {land_register} leży w punkcie {point}."}
    assert second.status_code == 200
    assert second.json()["text"] == (
        "Faktura KSeF <KSEF_1> dotyczy KW <KW_1>. Znak sprawy <ZNAK_SPRAWY_1>"
    )
    assert thread == {
        "<KW_1>": land_register,
        "<GPS_1>": point,
        "<KSEF_1>": invoice,
        "<ZNAK_SPRAWY_1>": case,
    }
    assert shown_again.json() == {
        "text": f"Faktura {invoice} do {land_register}, sprawa {case}, punkt {point}."
    }


async def test_a_token_the_mapping_does_not_hold_stays_as_the_model_wrote_it():
    async with client() as gw:
        shown = await gw.post(
            RESTORE,
            json={
                "text": "<OSOBA_1> i <OSOBA_7:celownik>",
                "mapping": {"<OSOBA_1>": "Jan Kowalski"},
            },
        )
        empty = await gw.post(RESTORE, json={"text": "", "mapping": None})
    assert shown.json() == {"text": "Jan Kowalski i <OSOBA_7:celownik>"}
    assert empty.json() == {"text": ""}


async def test_the_answers_hold_the_fields_of_the_contract_and_nothing_else():
    async with client() as gw:
        masked = await gw.post(MASK, json={"text": "Jan Kowalski"})
        shown = await gw.post(
            RESTORE, json={"text": "<OSOBA_1>", "mapping": masked.json()["mapping"]}
        )
    assert masked.headers["content-type"] == "application/json"
    assert set(masked.json()) == {"text", "mapping", "instructions"}
    assert set(shown.json()) == {"text"}


@pytest.mark.parametrize("language", ["pl", "en", None])
async def test_the_mask_answers_the_note_about_tokens_the_operator_chose(language):
    """The extension puts it before the first message of a thread: told what the tokens are, the
    model copies them, and the Polish note has it write a person's case, which restoring
    declines."""
    async with client(instructions=language) as gw:
        masked = await gw.post(MASK, json={"text": "Jan Kowalski"})
    expected = token_instructions(language) if language else None
    assert masked.json()["instructions"] == expected


async def test_the_extension_api_never_calls_the_provider():
    provider = Provider()
    async with client(provider) as gw:
        masked = await gw.post(MASK, json={"text": "Jan Kowalski"})
        await gw.post(RESTORE, json={"text": "<OSOBA_1>", "mapping": masked.json()["mapping"]})
    assert provider.requests == []


# --- who may call it: origins, the token, the gateway key ----------------------------------------


def _preflight(origin, asked="authorization,content-type"):
    return {
        "origin": origin,
        "access-control-request-method": "POST",
        "access-control-request-headers": asked,
    }


@pytest.mark.parametrize("origin", [CHROME, FIREFOX])
async def test_the_extension_s_origin_gets_its_preflight_answered_and_every_answer_names_it(origin):
    """An extension calling without the host's permission is preflighted, as a page would be; one
    with it still names its origin, which the gateway answers only when it was told to."""
    async with client(cors_origins=(CHROME, FIREFOX), extension_token=TOKEN) as gw:
        preflight = await gw.options(MASK, headers=_preflight(origin))
        masked = await gw.post(
            MASK, json={"text": "Jan Kowalski"}, headers={"origin": origin, **AUTH}
        )
        refused = await gw.post(RESTORE, json={"text": "<OSOBA_1>"}, headers={"origin": origin})
    assert preflight.status_code == 204
    assert preflight.headers["access-control-allow-origin"] == origin
    assert preflight.headers["access-control-allow-headers"] == "authorization,content-type"
    assert "POST" in preflight.headers["access-control-allow-methods"]
    assert masked.status_code == 200
    assert refused.status_code == 401
    for response in (masked, refused):
        assert response.headers.get_list("access-control-allow-origin") == [origin]
        assert "Origin" in response.headers.get_list("vary")


@pytest.mark.parametrize(
    "origin",
    [
        "https://chat.example.com",
        "chrome-extension://ponmlkjihgfedcbaponmlkjihgfedcba",
        "moz-extension://ffffffff-4b5a-4978-8a9b-0c1d2e3f4a5b",
        "null",
    ],
)
async def test_a_page_or_another_extension_is_refused_before_anything_is_read(origin):
    """The web chat's own page is refused too: its scripts could use the gateway as an oracle."""
    async with client(cors_origins=(CHROME,), extension_token=TOKEN) as gw:
        preflight = await gw.options(MASK, headers=_preflight(origin))
        call = await gw.post(
            MASK, json={"text": "Jan Kowalski"}, headers={"origin": origin, **AUTH}
        )
    for response in (preflight, call):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "origin_not_allowed"
        assert "access-control-allow-origin" not in response.headers
        assert "Kowalski" not in response.text


async def test_the_extension_api_takes_its_token_as_a_bearer_token_and_nothing_else():
    """Other programs on the machine send no origin, so CORS does not stop them: the token does.
    It opens the extension API only, and the gateway key does not open that API in its place."""
    provider = Provider()
    async with client(provider, extension_token=TOKEN, gateway_key="local-secret") as gw:
        text = {"text": "Jan Kowalski"}
        missing = await gw.post(MASK, json=text)
        wrong = await gw.post(MASK, json=text, headers={"authorization": "Bearer nope"})
        bare = await gw.post(MASK, json=text, headers={"authorization": TOKEN})
        as_api_key = await gw.post(MASK, json=text, headers={"x-api-key": TOKEN})
        gateway_key = await gw.post(
            RESTORE, json=text, headers={"authorization": "Bearer local-secret"}
        )
        allowed = await gw.post(MASK, json=text, headers=AUTH)
        chat_call = await gw.post("/v1/chat/completions", json=chat("Hej."), headers=AUTH)
    for refused in (missing, wrong, bare, as_api_key, gateway_key):
        assert refused.status_code == 401
        assert refused.json()["error"]["code"] == "invalid_token"
        assert "Kowalski" not in refused.text
        assert TOKEN not in refused.text
    assert allowed.status_code == 200
    assert chat_call.status_code == 401
    assert chat_call.json()["error"]["code"] == "invalid_api_key"
    assert provider.requests == []


async def test_without_a_token_of_its_own_the_extension_api_takes_the_gateway_key():
    async with client(Provider(), gateway_key="local-secret") as gw:
        refused = await gw.post(MASK, json={"text": "Jan Kowalski"})
        bearer = await gw.post(
            MASK, json={"text": "Jan Kowalski"}, headers={"authorization": "Bearer local-secret"}
        )
        api_key = await gw.post(
            RESTORE, json={"text": "<OSOBA_1>"}, headers={"x-api-key": "local-secret"}
        )
    assert refused.status_code == 401
    assert refused.json()["error"]["code"] == "invalid_token"
    assert "gateway key" in refused.json()["error"]["message"]
    assert bearer.status_code == api_key.status_code == 200


@pytest.mark.parametrize("token", ["", "with space", "zażółć", "a,b"])
def test_a_token_no_client_could_send_as_a_bearer_token_is_refused_without_quoting_it(token):
    with pytest.raises(ValueError, match="bearer token") as refused:
        GatewayConfig(extension_token=token)
    if token:
        assert token not in str(refused.value)


def test_the_token_is_kept_out_of_the_config_s_representation():
    assert TOKEN not in repr(GatewayConfig(extension_token=TOKEN))


# --- without an upstream -------------------------------------------------------------------------


async def test_without_an_upstream_the_gateway_serves_the_extension_api_and_its_health_only():
    """A masking service on this machine for an extension: nothing can be sent through it, and
    every endpoint of a provider says why rather than pretend to be one."""
    gateway = Gateway(ANONYMIZER, GatewayConfig(cors_origins=(CHROME,)))
    assert gateway._client is None
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=gateway), base_url="http://gw"
    ) as gw:
        health = await gw.get("/health")
        masked = await gw.post(MASK, json={"text": "Jan Kowalski"}, headers={"origin": CHROME})
        providers = [
            await gw.request(method, path, json=chat("Jan Kowalski"))
            for method, path in [
                ("POST", "/v1/chat/completions"),
                ("POST", "/v1/responses"),
                ("POST", "/v1/messages"),
                ("POST", "/v1/embeddings"),
                ("GET", "/v1/models"),
                ("POST", "/v1/files"),
            ]
        ]
    await gateway.aclose()
    assert health.json() == {"status": "ok", "language_model": False}
    assert masked.json()["text"] == "<OSOBA_1>"
    for response in providers:
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "no_upstream"
        assert "--upstream" in response.json()["error"]["message"]
        assert "/polanon/mask" in response.json()["error"]["message"]


async def test_a_gateway_without_an_upstream_starts_and_stops_with_its_server():
    gateway = Gateway(ANONYMIZER, GatewayConfig())
    messages = iter([{"type": "lifespan.startup"}, {"type": "lifespan.shutdown"}])
    sent = []

    async def receive():
        return next(messages)

    async def send(message):
        sent.append(message["type"])

    await gateway({"type": "lifespan"}, receive, send)
    assert sent == ["lifespan.startup.complete", "lifespan.shutdown.complete"]


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", MASK), ("PUT", RESTORE), ("POST", "/polanon"), ("POST", "/polanon/unmask")],
)
async def test_an_endpoint_the_extension_api_does_not_have_is_refused(method, path):
    async with client() as gw:
        response = await gw.request(method, path, json={"text": "Jan Kowalski"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "unsupported_endpoint"


# --- requests it cannot read ---------------------------------------------------------------------


@pytest.mark.parametrize("path", [MASK, RESTORE])
@pytest.mark.parametrize(
    ("content", "status", "code"),
    [
        (b"{not json", 400, "invalid_json"),
        (b'"Jan Kowalski"', 400, "invalid_json"),
        (b"[]", 400, "invalid_json"),
        (b"x" * 2048, 413, "too_large"),
        (json.dumps({"text": "Jan Kowalski " * 200}).encode(), 413, "too_large"),
    ],
)
async def test_a_body_that_is_not_a_json_object_or_is_too_large_is_refused(
    path, content, status, code
):
    async with client(max_body=1024) as gw:
        response = await gw.post(path, content=content)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert "Kowalski" not in response.text


async def test_json_nested_deeper_than_the_parser_goes_is_refused_as_invalid():
    """The parser gives up on such arrays with a RecursionError, which reached the server as an
    error of the application rather than an answer."""
    async with client() as gw:
        response = await gw.post(MASK, content=b"[" * 200_000)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_json"


@pytest.mark.parametrize("path", [MASK, RESTORE])
@pytest.mark.parametrize(
    "body",
    [
        {},
        {"text": 5},
        {"text": None},
        {"text": ["Jan Kowalski"]},
        {"text": "Jan Kowalski", "mapping": [["<OSOBA_1>", "Jan Kowalski"]]},
        {"text": "Jan Kowalski", "mapping": "Jan Kowalski"},
        {"text": "Jan Kowalski", "mapping": {"OSOBA_1": "Jan Kowalski"}},
        {"text": "Jan Kowalski", "mapping": {"<OSOBA_1:celownik>": "Jan Kowalski"}},
        {"text": "Jan Kowalski", "mapping": {"Jan Kowalski": "<OSOBA_1>"}},
        {"text": "Jan Kowalski", "mapping": {"<OSOBA_1>": ""}},
        {"text": "Jan Kowalski", "mapping": {"<OSOBA_1>": "  "}},
        {"text": "Jan Kowalski", "mapping": {"<OSOBA_1>": ["Jan Kowalski"]}},
        {"text": "Jan Kowalski", "Jan Kowalski": "<OSOBA_1>"},
    ],
)
async def test_a_request_it_cannot_read_is_refused_without_quoting_it(path, body):
    async with client() as gw:
        response = await gw.post(path, json=body)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert "Kowalski" not in response.text


async def test_a_field_the_api_does_not_take_is_refused_and_named_so_nothing_is_ignored():
    """A field a later version may add, such as values to mask always, must never be taken for
    one that took effect by a server that does not know it."""
    async with client() as gw:
        response = await gw.post(MASK, json={"text": "Jan Kowalski", "known": ["Kwadrat"]})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert "known" in response.json()["error"]["message"]


# --- failures that send nothing back -------------------------------------------------------------


async def test_a_text_that_would_still_carry_a_value_is_not_answered(monkeypatch):
    """The last check stands apart from the masking, as for a provider's call."""
    real = gateway_app.masked_request

    def careless(turn, kind, body, **kwargs):
        masked = real(turn, kind, body, **kwargs)
        return {"text": f"{masked['text']} ({body['text']})"}

    monkeypatch.setattr(gateway_app, "masked_request", careless)
    async with client() as gw:
        response = await gw.post(MASK, json={"text": "Jan Kowalski."})
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "leak_prevented"
    assert "<OSOBA_1>" in response.json()["error"]["message"]
    assert "Kowalski" not in response.text


async def test_a_masking_failure_answers_no_text(monkeypatch):
    from polanon.turn import MaskedTurn

    def broken(self, text):
        raise MaskingUnavailableError("the detector failed with RuntimeError")

    monkeypatch.setattr(MaskedTurn, "mask", broken)
    async with client() as gw:
        response = await gw.post(MASK, json={"text": "Jan Kowalski."})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "masking_failed"
    assert "Kowalski" not in response.text


async def test_a_restoring_failure_answers_no_text_and_logs_no_value(monkeypatch, caplog):
    def broken(text, mapping):
        raise ValueError(f"cannot decline {mapping['<OSOBA_1>']}")

    monkeypatch.setattr(gateway_app, "restored", broken)
    caplog.set_level(logging.DEBUG)
    async with client() as gw:
        response = await gw.post(
            RESTORE, json={"text": "<OSOBA_1:wołacz>", "mapping": {"<OSOBA_1>": "Jan Kowalski"}}
        )
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "restore_failed"
    assert "Kowalski" not in response.text
    assert "ValueError" in caplog.text
    assert "Kowalski" not in caplog.text


async def test_no_original_value_reaches_the_log(caplog):
    """The log names the path, the status, the time and how many values of each type were
    masked: never a text, a mapping, a value or the token."""
    caplog.set_level(logging.DEBUG)
    text = f"Jan Kowalski, PESEL {PESEL}, i Anna Nowak."
    async with client(Provider(), extension_token=TOKEN, cors_origins=(CHROME,)) as gw:
        masked = await gw.post(MASK, json={"text": text}, headers={"origin": CHROME, **AUTH})
        thread = masked.json()["mapping"]
        await gw.post(
            RESTORE,
            json={"text": "Dzień dobry <OSOBA_1:wołacz> i <OSOBA_2>.", "mapping": thread},
            headers=AUTH,
        )
        await gw.post(MASK, json={"text": text, "mapping": {"<OSOBA_1>": ""}}, headers=AUTH)
        await gw.post(MASK, json={"text": text, "Anna Nowak": 1}, headers=AUTH)
        await gw.post(MASK, json={"text": text})
        await gw.post(MASK, content=text.encode(), headers=AUTH)
        await gw.post(MASK, json={"text": text}, headers={"origin": "https://chat.example.com"})
    logged = caplog.text
    assert "POST /polanon/mask -> 200" in logged
    assert "'PERSON': 2" in logged
    assert "POST /polanon/restore -> 200" in logged
    for status in (400, 401, 403):
        assert f"POST /polanon/mask -> {status}" in logged
    for value in (*RAW, "Janie", TOKEN):
        assert value not in logged
