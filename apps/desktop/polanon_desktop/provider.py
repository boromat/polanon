"""The AI a person connects: its address, its models, and one answer as it is written.

Everything the program sends to another computer goes through :func:`_open`, and that connects to
one host alone, the one of the provider the person set up. It follows no redirect, uses no proxy,
and speaks plain HTTP only with this computer. Nothing here masks: what comes in is sent, so
:mod:`polanon_desktop.chat` gives it masked text and checks it once more before.

No model is named in this file. Which there are, the provider says itself.
"""

from __future__ import annotations

import contextlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
import sys
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import quote, urlsplit

from polanon_desktop import __version__, _connections

#: Seconds to reach a server, and seconds it may say nothing: a model that thinks is silent long.
CONNECT_SECONDS = 15
SILENT_SECONDS = 300
#: What one answer and a list of models may hold, so that a broken server fills no memory.
MAX_ANSWER_BYTES = 32 * 1024 * 1024
MAX_ERROR_BYTES = 64 * 1024
MAX_MODELS = 2000
#: The longest answer asked of a model whose limit is known, and of one whose is not.
MAX_ANSWER_TOKENS = 32_000
UNKNOWN_ANSWER_TOKENS = 4096

Kind = Literal["openai", "anthropic"]


@dataclass(frozen=True)
class Provider:
    """One kind of AI that can be connected."""

    id: str
    kind: Kind
    #: The address of its API, or "" when the person gives it.
    base: str
    #: Whether it takes no call without a key.
    needs_key: bool = True
    #: Whether it is a program on this computer.
    local: bool = False
    #: A path that says whether a key is good, where the list of models is open to everybody.
    key_path: str = ""
    #: What a request holds beside the messages.
    extra: dict[str, Any] = field(default_factory=dict)


PROVIDERS = {
    provider.id: provider
    for provider in (
        # Without `store` OpenAI may keep the conversation, as the settings of the account say.
        Provider("openai", "openai", "https://api.openai.com/v1", extra={"store": False}),
        Provider("anthropic", "anthropic", "https://api.anthropic.com/v1"),
        Provider("openrouter", "openai", "https://openrouter.ai/api/v1", key_path="/key"),
        Provider("custom", "openai", "", needs_key=False),
        Provider("ollama", "openai", "http://127.0.0.1:11434/v1", needs_key=False, local=True),
        Provider("lmstudio", "openai", "http://127.0.0.1:1234/v1", needs_key=False, local=True),
    )
}
#: The version of the Anthropic API these requests are written for.
ANTHROPIC_VERSION = "2026-10-21"

#: Models in OpenAI's list that do not chat, by what their kind is called.
_NO_CHAT = re.compile(
    r"embed|tts|whisper|dall-e|moderation|transcri|realtime|audio|image|sora|translat", re.I
)


class ProviderError(Exception):
    """A call that did not work, as one word the page has a sentence for.

    `said` is what the provider wrote, cut short, without the key.
    """

    def __init__(self, word: str, said: str = "") -> None:
        """Say what went wrong, and what the provider said about it."""
        super().__init__(word)
        self.word = word
        self.said = said


@dataclass(frozen=True)
class Address:
    """Where a provider's API is. The one host a connection may be made to."""

    secure: bool
    host: str
    port: int
    path: str

    @property
    def origin(self) -> str:
        """The address as a person reads it, without the path."""
        name = f"[{self.host}]" if ":" in self.host else self.host
        usual = 443 if self.secure else 80
        port = "" if self.port == usual else f":{self.port}"
        return f"{'https' if self.secure else 'http'}://{name}{port}"

    @property
    def text(self) -> str:
        """The whole address."""
        return self.origin + self.path

    @property
    def here(self) -> bool:
        """Whether it is this computer."""
        return _is_loopback(self.host)


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def address(text: str) -> Address:
    """Read the address of an API a person typed.

    Raises:
        ProviderError: "address" for what is none, "plain_http" for one that is not encrypted and
            leads to another computer.
    """
    text = text.strip().rstrip("/")
    try:
        parts = urlsplit(text)
        host, port = (parts.hostname or "").encode("idna").decode(), parts.port
    except ValueError:
        raise ProviderError("address") from None
    plain = text.isascii() and text.isprintable() and " " not in text and "\\" not in text
    if (
        parts.scheme not in ("http", "https")
        or not host
        or port == 0
        or not plain
        or len(text) > 500
        or "@" in parts.netloc
        or parts.query
        or parts.fragment
    ):
        raise ProviderError("address")
    secure = parts.scheme == "https"
    found = Address(secure, host, port or (443 if secure else 80), parts.path)
    if not secure and not found.here:
        raise ProviderError("plain_http")
    return found


def usable_key(key: str) -> bool:
    """Whether a key can stand in a header: printable ASCII in one piece, and not endless."""
    return 0 < len(key) <= 500 and key.isascii() and key.isprintable() and " " not in key


@dataclass(frozen=True)
class Connection:
    """A provider as the person set it up, with its key."""

    provider: Provider
    at: Address
    key: str = field(default="", repr=False)

    def headers(self) -> dict[str, str]:
        """The headers of a call."""
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": f"PolAnon-Desktop/{__version__}",
        }
        if self.provider.kind == "anthropic":
            headers["anthropic-version"] = ANTHROPIC_VERSION
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        return headers


class Call:
    """One call, which another thread may cancel."""

    def __init__(self) -> None:
        """Start with nothing open."""
        self._lock = threading.Lock()
        self._socket: socket.socket | None = None
        self.cancelled = False

    def cancel(self) -> None:
        """Break the connection off. What came so far stays."""
        with self._lock:
            self.cancelled = True
            if self._socket is not None:
                _break(self._socket)

    def holds(self, opened: socket.socket) -> None:
        """Take the socket to break when it is cancelled."""
        with self._lock:
            self._socket = opened
            if self.cancelled:
                _break(opened)

    def ended(self) -> None:
        """Let go of the socket."""
        with self._lock:
            self._socket = None


def _break(opened: socket.socket) -> None:
    with contextlib.suppress(OSError):
        # Of the socket below the encryption: shutting that down would wait for the other side.
        socket.socket.shutdown(opened, socket.SHUT_RDWR)
        if sys.platform == "win32":
            # There a thread that waits for more goes on waiting until the socket is closed.
            socket.close(opened.detach())


def _trusted() -> ssl.SSLContext:
    """The certificates the system trusts, and Mozilla's list beside them.

    The Python inside a packaged program looks for the system's where the build machine had them.
    """
    context = ssl.create_default_context()
    with contextlib.suppress(ImportError, OSError, ssl.SSLError):
        import certifi

        context.load_verify_locations(certifi.where())
    return context


@contextlib.contextmanager
def _open(
    connection: Connection, method: str, path: str, body: bytes | None, call: Call
) -> Iterator[http.client.HTTPResponse]:
    """Send one request to the provider's host, and give its answer when the status is 200."""
    at = connection.at
    # Said again here, where the connection is made, whatever the caller checked.
    if not at.secure and not at.here:
        raise ProviderError("plain_http")
    client = (
        http.client.HTTPSConnection(at.host, at.port, timeout=CONNECT_SECONDS, context=_trusted())
        if at.secure
        else http.client.HTTPConnection(at.host, at.port, timeout=CONNECT_SECONDS)
    )
    try:
        with _connections.expected(at.host, at.port):
            client.connect()
        opened = client.sock
        if not at.secure and not _is_loopback(opened.getpeername()[0]):
            raise ProviderError("plain_http")  # a name that should be this computer and is not
        opened.settimeout(SILENT_SECONDS)
        call.holds(opened)
        client.request(method, at.path + path, body, connection.headers())
        answer = client.getresponse()
        if answer.status != 200:
            raise _refused(answer, connection.key)
        yield answer
    except ProviderError:
        raise
    except ssl.SSLCertVerificationError:
        raise ProviderError("certificate") from None
    except TimeoutError:
        raise ProviderError("cancelled" if call.cancelled else "silent") from None
    except (OSError, http.client.HTTPException, ValueError):
        # ValueError: a file that was closed under the reader, by a cancel.
        raise ProviderError("cancelled" if call.cancelled else "unreachable") from None
    finally:
        call.ended()
        client.close()


#: No longer piece of a key than this is shown with a provider's message.
_KEY_PIECE = 6


def _refused(answer: http.client.HTTPResponse, key: str) -> ProviderError:
    """The word for a status that is not 200, and what the provider wrote with it."""
    status = answer.status
    if 300 <= status < 400:
        return ProviderError("redirect")
    said = _said(_json(answer.read(MAX_ERROR_BYTES)), key)
    if status == 401:
        return ProviderError("key")  # what it writes here quotes a part of the key
    words = {402: "credit", 403: "forbidden", 404: "not_found", 413: "too_long", 429: "limit"}
    word = words.get(status) or ("request" if status < 500 else "provider")
    return ProviderError(word, said)


def _json(body: bytes) -> Any:
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        return None


def _said(value: Any, key: str) -> str:
    """The message of an error, in any of the shapes providers write it in."""
    error = value.get("error", value) if isinstance(value, dict) else None
    said = error.get("message") if isinstance(error, dict) else error
    if not isinstance(said, str):
        return ""
    said = " ".join("".join(c if c.isprintable() else " " for c in said[:5000]).split())
    return _without_key(said, key)[:300]


def _without_key(said: str, key: str) -> str:
    """A text without the key and without any longer piece of it, which a provider may quote."""
    width = min(_KEY_PIECE, len(key))
    if not width:
        return said
    # Only letters of ASCII are folded, so that every place stays where it is.
    low = key.lower()
    text = "".join(c.lower() if c.isascii() else c for c in said)
    pieces = {low[i : i + width] for i in range(len(low) - width + 1)}
    hidden = {
        place
        for start in range(len(text) - width + 1)
        if text[start : start + width] in pieces
        for place in range(start, start + width)
    }
    return "".join(
        "" if i in hidden and i - 1 in hidden else "…" if i in hidden else c
        for i, c in enumerate(said)
    )


# ---------- Models ----------


def models(connection: Connection, call: Call | None = None) -> list[dict[str, Any]]:
    """Ask the provider for its models, as ``{"id", "name", "max"}``. This is also the check.

    Raises:
        ProviderError: when there is no answer, or one that is no list of models.
    """
    call = call or Call()
    provider = connection.provider
    if provider.key_path:
        # OpenRouter shows its models to everybody, also with a key that is wrong.
        with _open(connection, "GET", provider.key_path, None, call) as answer:
            answer.read(MAX_ERROR_BYTES)
    found: list[dict[str, Any]] = []
    path = "/models?limit=1000" if provider.kind == "anthropic" else "/models"
    for _ in range(10):
        with _open(connection, "GET", path, None, call) as answer:
            page = _json(answer.read(MAX_ANSWER_BYTES))
        listed = page.get("data") if isinstance(page, dict) else None
        if not isinstance(listed, list):
            raise ProviderError("not_an_api")
        found += [entry for entry in listed if _is_a_model(entry)]
        after = page.get("last_id") if provider.kind == "anthropic" else None
        if not page.get("has_more") or not isinstance(after, str):
            break
        path = f"/models?limit=1000&after_id={quote(after, safe='')}"
    if provider.id == "openai":
        chat = [entry for entry in found if not _NO_CHAT.search(entry["id"])]
        found = sorted(chat or found, key=lambda entry: -_whole(entry.get("created")))
    if provider.id == "openrouter":
        found = [entry for entry in found if _writes_text(entry)] or found
    return [
        {
            "id": entry["id"],
            "name": str(entry.get("display_name") or entry.get("name") or entry["id"])[:200],
            "max": _whole(entry.get("max_tokens")),
        }
        for entry in found[:MAX_MODELS]
    ]


def _is_a_model(entry: Any) -> bool:
    name = entry.get("id") if isinstance(entry, dict) else None
    return isinstance(name, str) and 0 < len(name) <= 200 and name.isprintable()


def _whole(value: Any) -> int:
    return value if isinstance(value, int) and value > 0 else 0


def _writes_text(entry: dict[str, Any]) -> bool:
    kinds = entry.get("architecture")
    given = kinds.get("output_modalities") if isinstance(kinds, dict) else None
    return not isinstance(given, list) or "text" in given


# ---------- One answer ----------


def payload(
    provider: Provider,
    model: str,
    instructions: str,
    messages: list[dict[str, str]],
    longest: int = 0,
) -> dict[str, Any]:
    """The body of a request for a streamed answer to `messages`, which are masked already."""
    if provider.kind == "anthropic":
        limit = min(longest, MAX_ANSWER_TOKENS) if longest else UNKNOWN_ANSWER_TOKENS
        system = {"system": instructions} if instructions else {}
        return {
            "model": model,
            "max_tokens": limit,
            "stream": True,
            **system,
            "messages": messages,
        }
    leading = [{"role": "system", "content": instructions}] if instructions else []
    return {"model": model, "stream": True, **provider.extra, "messages": [*leading, *messages]}


@dataclass(frozen=True)
class Piece:
    """A part of an answer: some of its text, or that the model is thinking, or how it ended."""

    text: str = ""
    thinking: bool = False
    #: "stop", "length", "refused", or "" while it goes on.
    end: str = ""


def written(connection: Connection, body: dict[str, Any], call: Call) -> Iterator[Piece]:
    """Send a request and yield the answer piece by piece. The last piece says how it ended.

    Raises:
        ProviderError: also in the middle, "cut" when the answer breaks off.
    """
    # Half of an emoji, which a page can send, has no place in UTF-8.
    data = json.dumps(body, ensure_ascii=False).encode("utf-8", "replace")
    read = _anthropic if connection.provider.kind == "anthropic" else _openai
    path = "/messages" if connection.provider.kind == "anthropic" else "/chat/completions"
    begun = ended = False
    try:
        with _open(connection, "POST", path, data, call) as answer:
            kind = (answer.getheader("Content-Type") or "").lower()
            begun = True
            if "text/event-stream" in kind:
                events = _events(answer)
            else:  # a server that does not stream gives the answer whole
                events = iter([_json(answer.read(MAX_ANSWER_BYTES))])
            for event in events:
                if event is None or (isinstance(event, dict) and event.get("error")):
                    said = _said(event, connection.key)
                    raise ProviderError("provider" if event else "not_an_api", said)
                if event is not _DONE and not isinstance(event, dict):
                    continue
                for piece in read(event):
                    if piece.end:
                        ended = True
                    yield piece
                if ended:
                    return
    except ProviderError as exc:
        if begun and exc.word == "unreachable":
            raise ProviderError("cut") from None
        raise
    raise ProviderError("cancelled" if call.cancelled else "cut")


#: The line "data: [DONE]" that ends a stream of the OpenAI kind.
_DONE: dict[str, Any] = {}


def _events(answer: http.client.HTTPResponse) -> Iterator[Any]:
    """The data of each server-sent event. Comments and names of events are passed over."""
    lines: list[bytes] = []
    size = 0
    while True:
        line = answer.readline(MAX_ANSWER_BYTES)
        size += len(line)
        if size > MAX_ANSWER_BYTES:
            raise ProviderError("too_much")
        stripped = line.rstrip(b"\r\n")
        if stripped.startswith(b"data:"):
            lines.append(stripped[5:].removeprefix(b" "))
        elif not stripped and lines:
            data = b"\n".join(lines)
            lines = []
            yield _DONE if data == b"[DONE]" else _json(data)
        if not line:
            return


_OPENAI_ENDS = {"length": "length", "content_filter": "refused"}


def _openai(event: dict[str, Any]) -> Iterator[Piece]:
    if event is _DONE:
        yield Piece(end="stop")
        return
    choices = event.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return  # the count of tokens comes with no choice
    choice = choices[0]
    given = choice.get("delta") or choice.get("message") or {}
    if isinstance(given, dict):
        if given.get("reasoning") or given.get("reasoning_content"):
            yield Piece(thinking=True)
        for name in ("content", "refusal"):
            if isinstance(given.get(name), str) and given[name]:
                yield Piece(given[name])
    reason = choice.get("finish_reason")
    if reason == "error":
        raise ProviderError("provider")
    if reason:
        yield Piece(end=_OPENAI_ENDS.get(str(reason), "stop"))


_ANTHROPIC_ENDS = {
    "max_tokens": "length",
    "model_context_window_exceeded": "length",
    "refusal": "refused",
}


def _anthropic(event: dict[str, Any]) -> Iterator[Piece]:
    kind = event.get("type")
    delta = event.get("delta")
    if kind == "content_block_delta" and isinstance(delta, dict):
        if delta.get("type") == "text_delta" and isinstance(delta.get("text"), str):
            yield Piece(delta["text"])
        elif delta.get("type") == "thinking_delta":
            yield Piece(thinking=True)
    elif kind == "message_delta" and isinstance(delta, dict) and delta.get("stop_reason"):
        yield Piece(end=_ANTHROPIC_ENDS.get(str(delta["stop_reason"]), "stop"))
    elif kind == "message_stop":
        yield Piece(end="stop")
    elif kind == "message":  # the whole answer at once
        for block in event.get("content") or []:
            if isinstance(block, dict) and isinstance(block.get("text"), str):
                yield Piece(block["text"])
        yield Piece(end=_ANTHROPIC_ENDS.get(str(event.get("stop_reason")), "stop"))


def found_here(provider: Provider) -> bool:
    """Whether the local program of a provider answers on its usual port."""
    at = address(provider.base)
    try:
        with socket.create_connection((at.host, at.port), timeout=1):
            return True
    except OSError:
        return False
