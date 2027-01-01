"""The calls to an AI provider, against an invented one. All data is invented."""

import json
import logging
import random
import threading
import time
from dataclasses import replace
from http.server import ThreadingHTTPServer

import pytest
from fake_ai import KEY, _Handler

from polanon_desktop import _connections
from polanon_desktop import provider as ai


def connected(name="openai", key=KEY):
    provider = ai.PROVIDERS[name]
    return ai.Connection(provider, ai.address(provider.base), key)


def answer(connection, text="Cześć", call=None, model="model-a", most=0):
    asked = [{"role": "user", "content": text}]
    body = ai.payload(connection.provider, model, "", asked, most)
    return list(ai.written(connection, body, call or ai.Call()))


def said(pieces):
    return "".join(piece.text for piece in pieces)


@pytest.mark.parametrize("name", ["openai", "anthropic", "openrouter"])
@pytest.mark.parametrize("streams", [True, False])
def test_an_answer_comes_whole(fake, name, streams):
    fake.streams = streams
    fake.reply = lambda text: f"Zażółć gęślą jaźń 🙂 {text}"
    pieces = answer(connected(name))
    assert said(pieces) == "Zażółć gęślą jaźń 🙂 Cześć"
    assert pieces[-1].end == "stop"


def test_the_request_is_what_each_provider_asks_for(fake):
    for name in ("openai", "anthropic", "openrouter"):
        answer(connected(name), most=9000)
    first, second, third = fake.asked()
    message = [{"role": "user", "content": "Cześć"}]
    assert first == {"model": "model-a", "stream": True, "store": False, "messages": message}
    assert second == {
        "model": "model-a",
        "stream": True,
        "max_tokens": 9000,
        "messages": message,
    }
    assert third == {"model": "model-a", "stream": True, "messages": message}
    headers = {name.lower(): value for name, value in fake.requests[1][2].items()}
    assert headers["anthropic-version"] == ai.ANTHROPIC_VERSION
    assert headers["authorization"] == f"Bearer {KEY}"
    assert headers["user-agent"].startswith("PolAnon-Desktop/")


def test_instructions_go_where_each_provider_wants_them(fake):
    asked = [{"role": "user", "content": "x"}]
    assert ai.payload(ai.PROVIDERS["anthropic"], "m", "zasady", asked)["system"] == "zasady"
    given = ai.payload(ai.PROVIDERS["openai"], "m", "zasady", asked)["messages"]
    assert given[0] == {"role": "system", "content": "zasady"}


def test_the_models_come_from_the_provider(fake):
    assert [m["id"] for m in ai.models(connected("openai"))] == ["model-a", "model-b"]
    listed = ai.models(connected("anthropic"))
    assert [m["id"] for m in listed] == ["model-a", "model-b", "text-embedding-x"]
    assert listed[0]["max"] == 9000


def test_a_wrong_key_for_openrouter_is_noticed_though_its_models_are_public(fake):
    with pytest.raises(ai.ProviderError, match="key"):
        ai.models(connected("openrouter", "another-key"))
    assert [path for _, path, _, _ in fake.requests] == ["/v1/key"]


@pytest.mark.parametrize(
    ("status", "word"),
    [
        (400, "request"),
        (402, "credit"),
        (403, "forbidden"),
        (404, "not_found"),
        (413, "too_long"),
        (429, "limit"),
        (500, "provider"),
        (529, "provider"),
    ],
)
def test_every_refusal_has_a_word(fake, status, word):
    fake.status = status
    fake.error = {"error": {"message": f"no: {KEY}\n{'x' * 900}"}}
    with pytest.raises(ai.ProviderError) as caught:
        answer(connected())
    assert caught.value.word == word
    assert KEY not in caught.value.said
    assert len(caught.value.said) <= 300


def test_what_is_said_about_a_wrong_key_is_not_repeated(fake):
    with pytest.raises(ai.ProviderError) as caught:
        answer(connected(key="another-key"))
    assert (caught.value.word, caught.value.said) == ("key", "")


@pytest.mark.parametrize("body", [b"", b"<html>", b"[" * 100_000, b"[1]", b'{"error": 5}'])
def test_an_error_that_is_no_json_is_an_error(fake, body):
    fake.status, fake.error = 500, body
    with pytest.raises(ai.ProviderError, match="provider"):
        answer(connected())


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_a_redirect_is_refused_and_nothing_goes_there(fake, status):
    fake.status = status
    fake.headers = {"Location": "http://192.0.2.1/v1/chat/completions"}
    with pytest.raises(ai.ProviderError, match="redirect"):
        answer(connected())
    assert len(fake.requests) == 1
    assert _connections.count() == 0


@pytest.mark.parametrize("name", ["openai", "anthropic"])
def test_an_answer_that_breaks_off_is_said_to(fake, name):
    fake.cut_after = 2
    got = []
    connection = connected(name)
    body = ai.payload(connection.provider, "m", "", [{"role": "user", "content": "x"}])
    with pytest.raises(ai.ProviderError, match="cut"):
        got.extend(iter_into(ai.written(connection, body, ai.Call()), got))
    assert said(got) == "Rozumi"


def iter_into(pieces, held):
    for piece in pieces:
        held.append(piece)
    return []


@pytest.mark.parametrize("name", ["openai", "anthropic"])
def test_an_error_in_the_middle_is_an_error(fake, name):
    fake.error_after = 1
    with pytest.raises(ai.ProviderError) as caught:
        answer(connected(name))
    assert (caught.value.word, caught.value.said) == ("provider", "overloaded")


@pytest.mark.parametrize(
    ("name", "reason", "end"),
    [
        ("openai", "length", "length"),
        ("openai", "content_filter", "refused"),
        ("anthropic", "max_tokens", "length"),
        ("anthropic", "refusal", "refused"),
    ],
)
def test_how_it_ended_is_told(fake, name, reason, end):
    fake.end = reason
    assert answer(connected(name))[-1].end == end


def test_an_answer_can_be_cancelled_while_it_says_nothing(fake):
    fake.hold.clear()
    call, started = ai.Call(), time.monotonic()
    threading.Timer(0.3, call.cancel).start()
    with pytest.raises(ai.ProviderError, match="cancelled"):
        answer(connected(), call=call)
    assert time.monotonic() - started < 5


def test_one_cancelled_before_it_began_sends_nothing_more(fake):
    call = ai.Call()
    call.cancel()
    with pytest.raises(ai.ProviderError, match="cancelled"):
        answer(connected(), call=call)


def test_nobody_there(fake):
    fake.close()
    with pytest.raises(ai.ProviderError, match="unreachable"):
        answer(connected())


def test_something_that_is_no_provider(fake, monkeypatch):
    monkeypatch.setattr("fake_ai.MODELS", "a page")
    with pytest.raises(ai.ProviderError, match="not_an_api"):
        ai.models(connected())


# ---------- Where a connection may go ----------


@pytest.mark.parametrize(
    "text",
    [
        "",
        "example.com",
        "ftp://example.com",
        "file:///etc/passwd",
        "https://",
        "https://user:pass@example.com/v1",
        "https://example.com/v1?key=1",
        "https://example.com/v1#x",
        "https://exa mple.com",
        "https://example.com:0",
        "https://example.com:99999",
        "https://example.com/\r\nX: y",
        "https://example.com\\@evil.example",
        "https://[::1",
        "https://" + "a" * 600,
    ],
)
def test_what_is_no_address(text):
    with pytest.raises(ai.ProviderError, match="address"):
        ai.address(text)


@pytest.mark.parametrize(
    "text",
    ["http://example.com/v1", "http://192.168.0.5:11434/v1", "http://localhost.example.com"],
)
def test_plain_http_is_for_this_computer_alone(text):
    with pytest.raises(ai.ProviderError, match="plain_http"):
        ai.address(text)


@pytest.mark.parametrize(
    "text", ["http://localhost:1234/v1", "http://127.0.0.1:1/v1", "http://[::1]:80", "https://a.pl"]
)
def test_good_addresses(text):
    assert ai.address(text).text == text.replace(":80", "")


def test_plain_http_is_refused_again_where_the_connection_is_made(fake):
    elsewhere = ai.Address(False, "192.0.2.1", 80, "/v1")
    with pytest.raises(ai.ProviderError, match="plain_http"):
        answer(replace(connected(), at=elsewhere))
    assert _connections.count() == 0


def test_a_connection_to_another_host_than_the_provider_is_refused(fake, monkeypatch):
    """Whatever made the client turn elsewhere, the audit hook stands behind it."""
    import http.client

    def astray(self):
        self.sock = self._create_connection(("192.0.2.7", 443), 1)

    monkeypatch.setattr(http.client.HTTPConnection, "connect", astray)
    with pytest.raises(ai.ProviderError, match="unreachable"):
        answer(connected())
    assert _connections.count() == 1


def test_only_the_host_that_was_named_passes_and_only_then():
    with _connections.expected("api.example.com", 443):
        assert _connections._is_expected("socket.getaddrinfo", "api.example.com")
        assert not _connections._is_expected("socket.getaddrinfo", "evil.example.com")
        assert _connections._is_expected("socket.connect", ("192.0.2.1", 443))
        assert not _connections._is_expected("socket.connect", ("192.0.2.1", 80))
    assert not _connections._is_expected("socket.getaddrinfo", "api.example.com")


def test_a_proxy_of_the_system_is_not_used(fake, monkeypatch):
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy"):
        monkeypatch.setenv(name, "http://192.0.2.9:3128")
    assert said(answer(connected()))
    assert _connections.count() == 0


@pytest.fixture
def encrypted(fake, tmp_path):
    """The fake behind TLS, with a certificate it signed itself: its address and the file."""
    import datetime
    import ssl

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.datetime.now(datetime.UTC)
    made = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - datetime.timedelta(1))
        .not_valid_after(now + datetime.timedelta(1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
        .sign(key, hashes.SHA256())
    )
    plain = serialization.NoEncryption()
    pem = tmp_path / "own.pem"
    pem.write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, plain)
        + made.public_bytes(serialization.Encoding.PEM)
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(pem)
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads = True
    server.fake = fake
    server.handle_error = lambda *a: None
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    yield ai.address(f"https://localhost:{server.server_port}/v1"), pem
    server.shutdown()
    server.server_close()


def test_an_unknown_certificate_is_refused(fake, encrypted):
    with pytest.raises(ai.ProviderError, match="certificate"):
        answer(replace(connected(), at=encrypted[0]))
    assert fake.requests == []


def test_an_encrypted_answer_comes_and_can_be_cancelled(fake, encrypted, monkeypatch):
    import ssl

    at, pem = encrypted
    monkeypatch.setattr(ai, "_trusted", lambda: ssl.create_default_context(cafile=str(pem)))
    connection = replace(connected(), at=at)
    assert said(answer(connection)) == "Rozumiem: Cześć"
    fake.hold.clear()
    call, started = ai.Call(), time.monotonic()
    threading.Timer(0.3, call.cancel).start()
    with pytest.raises(ai.ProviderError, match="cancelled"):
        answer(connection, call=call)
    assert time.monotonic() - started < 5


# ---------- The key ----------


@pytest.mark.parametrize("key", ["", "a b", "a\nb", "klucz-ż", "x" * 501, "a\r\nX: y"])
def test_what_cannot_be_a_key(key):
    assert not ai.usable_key(key)


def test_the_key_is_in_no_text_of_the_connection(fake, caplog):
    connection = connected()
    with caplog.at_level(logging.DEBUG):
        answer(connection)
        fake.status = 500
        with pytest.raises(ai.ProviderError) as caught:
            answer(connection)
    assert KEY not in repr(connection) + caplog.text + repr(caught.value)


def test_random_bytes_from_a_server_are_no_crash(fake, monkeypatch):
    """Whatever comes in a stream, the client ends with an answer or with a word."""
    draw = random.Random(20270101)  # noqa: S311
    bits = [
        "{}",
        "null",
        "[1]",
        '"x"',
        "{",
        '{"choices": 5}',
        '{"choices": [5]}',
        '{"choices": [{"delta": 7}]}',
        '{"choices": [{"delta": {"content": 7}}]}',
        '{"type": "content_block_delta", "delta": []}',
        '{"type": "message_delta", "delta": {"stop_reason": 4}}',
        '{"type": "message", "content": [3, {"text": "ok"}]}',
        '{"error": "x"}',
        json.dumps({"choices": [{"delta": {"content": "ok"}}]}),
    ]

    def stream(self, text, anthropic):
        for _ in range(draw.randrange(6)):
            self._event(draw.choice(bits))

    monkeypatch.setattr("fake_ai._Handler._stream", stream)
    for turn in range(120):
        connection = connected(draw.choice(["openai", "anthropic"]))
        word = ""
        try:
            answer(connection)
        except ai.ProviderError as exc:
            word = exc.word
        assert word in ("", "cut", "provider", "not_an_api"), turn
