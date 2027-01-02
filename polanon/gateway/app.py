"""The gateway served over HTTP: a plain ASGI application in front of an OpenAI-compatible API.

It serves ``/v1/chat/completions``, ``/v1/responses``, ``/v1/embeddings`` and ``/v1/models``,
and refuses every other endpoint: a request the gateway cannot mask is never forwarded as it came.
Each call is masked by its own :class:`~polanon.MaskedTurn`, checked once more for any original
value, sent to the provider and restored on the way back, streamed or not.

It also serves the extension API, ``POST /polanon/mask`` and ``POST /polanon/restore``, which
``docs/EXTENSION_API.md`` describes: a browser extension masks what its user types into a web chat
and restores the chat's answers on the user's screen. The extension keeps the mapping of each
thread and sends it with every call, so the gateway keeps nothing here either. Started without an
upstream, the gateway serves that API and its health check only.

A browser calls it only from the origins the operator names, such as Obsidian's
``app://obsidian.md`` or an extension's ``chrome-extension://<id>``: their preflights are
answered, their answers name them, and a call from any other web page is refused before it is
read. Other programs on the machine send no origin, so the extension API takes a token of its own.

The application keeps nothing between calls and writes nothing to disk. It logs the path, the
status, the time taken and how many values of each type were masked, never a value. It masks one
call at a time in its own process, or, with ``workers`` above one, N calls at once in the
processes of :mod:`polanon.gateway.workers`.
"""

from __future__ import annotations

import asyncio
import codecs
import hmac
import ipaddress
import json
import logging
import re
import secrets
import time
from collections import Counter
from collections.abc import (
    AsyncIterable,
    AsyncIterator,
    Awaitable,
    Callable,
    Iterable,
    Iterator,
    Mapping,
)
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from http.cookiejar import CookieJar, DefaultCookiePolicy
from typing import Any, Literal
from urllib.parse import parse_qsl, quote

import httpx

from polanon import Anonymizer, MaskedTurn, MaskingUnavailableError, token_instructions
from polanon._json import sendable
from polanon._matching import forget as forget_prepared_searches
from polanon._matching import held_type, type_of
from polanon.gateway.payloads import (
    ChatStream,
    GatewayRequestError,
    MessagesStream,
    ResponsesStream,
    asks_for_json,
    leaked_tokens,
    restore_chat_response,
    restore_messages_response,
    restore_responses_response,
)
from polanon.gateway.workers import Build, Kind, MaskingPool, masked_request, new_turn
from polanon.stream_restore import restored, tokens_written
from polanon.types import check_anonymizer, check_flag, check_function

logger = logging.getLogger("polanon.gateway")

#: Whether the code that runs now serves a call of a gateway.
_serving: ContextVar[bool] = ContextVar("polanon_gateway_serving", default=False)


def _without_parameters(record: logging.LogRecord) -> bool:
    """Take the parameters off the address of a gateway's call in httpx's log: one may be a key."""
    if _serving.get() and isinstance(record.args, tuple):
        record.args = tuple(
            arg.copy_with(query=None) if isinstance(arg, httpx.URL) else arg for arg in record.args
        )
    return True


logging.getLogger("httpx").addFilter(_without_parameters)

Scope = dict[str, Any]
Receive = Callable[[], Awaitable[dict[str, Any]]]
Send = Callable[[dict[str, Any]], Awaitable[None]]

#: Headers of the client's request that go on to the provider: those its API reads. A header is
#: not masked, and any other may name the user, as X-Forwarded-For and a chat's X-User-Email do.
_FORWARDED = frozenset(
    {"accept", "user-agent", "idempotency-key", "x-client-request-id"}
    | {"http-referer", "x-title", "x-app"}
)
_FORWARDED_PREFIXES = ("openai-", "anthropic-", "x-openrouter-", "x-stainless-")
#: Where the clients of the providers' APIs send their key.
_CLIENT_KEYS = (
    "authorization",
    "x-api-key",
    "api-key",
    "x-goog-api-key",
    "openai-api-key",
    "anthropic-api-key",
)
#: What tells one client from another, besides its address: the key it sends and the page it is.
_WHO_CALLS = (*_CLIENT_KEYS, "origin")
#: The guards that read with a language model, by name: ``/health`` says whether there is one.
_LANGUAGE_MODELS = frozenset({"spacy_ner", "arbiter_ner"})
#: A header that starts as the providers' do and holds a secret by its name: it is a client's key
#: under a name no API reads, so it stays at the gateway.
_SECRET_HEADER = re.compile(
    r".*(?:api-?key|token|secret|passw|credential|bearer|cookie|auth(?!or(?!iz)))"
    r".*|.*-(?:key|pass|pwd)(?:-.*)?"
)
#: Headers of one connection, the client's or the provider's, which end at the gateway.
_CONNECTION = frozenset(
    {"connection", "keep-alive", "proxy-connection", "te", "trailer", "transfer-encoding"}
    | {"upgrade", "proxy-authenticate", "proxy-authorization"}
)
#: Headers the operator cannot pass on either: the connection's, the body's, which the gateway
#: writes anew, cookies, the client's keys, which the gateway handles itself, and the page a
#: browser calls from, which is the gateway's to answer, not the provider's.
_NEVER_FORWARDED = _CONNECTION.union(
    {"host", "content-length", "content-type", "content-encoding", "accept-encoding", "expect"},
    {"cookie", "origin", "referer"},
    _CLIENT_KEYS,
)
#: Headers of the provider's response that never go back: the connection's, those that describe a
#: body the gateway rewrites, and its cookies: a client's cookies never go on, so one it got back
#: would be of no use.
_NOT_RETURNED = _CONNECTION | {"content-length", "content-encoding", "set-cookie"}
#: The list of models, or one model by its id, which may hold slashes: ``meta-llama/Llama-3.1-8B``.
#: The path is part of an address at the provider, asked with the operator's key, so a segment
#: ``..``, an escape or a ``?`` in it, which would lead to another address, makes it no model's.
_MODELS = re.compile(r"/models(?:/(?!\.{1,2}(?:/|\Z))[A-Za-z0-9._:@~+-]+)*")
#: The status the log gives a stream whose client went away, as nginx does; nobody receives it.
_CLIENT_GONE = 499
#: Seconds between two looks for a client's leaving when something other than that is answered.
_REPLAYED_BODY_PAUSE = 0.05
#: The most lines an event may have for the next "data:" line to be read as a new event's,
#: when a server left out the blank line between the two.
_LINES_OF_AN_UNSEPARATED_EVENT = 16
#: A key shorter than this is no secret but a word a local model's client has to send.
_SHORTEST_KEY = 8
#: A key this long with a digit in it was drawn at random, unlike the "sk-no-key-required" of a
#: local server: no answer holds it by chance, so it is looked for in answers that are no error too.
_SHORTEST_RANDOM_KEY = 16
#: An error in an answer with status 200 or in an event of a stream, by its field, its type or the
#: event's name; an answer without one may hold ``"error": null``, and a quote in a text of the
#: model is escaped.
_QUIET_ERROR = re.compile(rb'"errors?":\s*[\[{"]|"type":\s*"error"|^event:\s*error\b', re.MULTILINE)
#: Parameters of an address the providers' APIs read, which go on; any other is refused. Like a
#: header, a parameter is not masked, so its value is a version, a number, a flag or an id.
_PARAMETERS = frozenset(
    {"api-version", "beta", "limit", "order", "after", "before", "after_id", "before_id"}
)
_PARAMETER_VALUE = re.compile(r"[A-Za-z0-9._:/+-]{0,200}")
#: How many bytes of ``max_body`` allow for one value of a request's JSON. Python takes about 64
#: bytes for an empty array that JSON writes in 3, and masking copies it: 9 MB of them took 700 MB.
_BYTES_PER_VALUE = 50
#: A string of a JSON text. Its end is optional, so one that never ends is read once, not from
#: every quotation mark in it.
_JSON_STRING = re.compile(rb'"(?:[^"\\]++|\\.)*+"?', re.DOTALL)
#: How many requests of the largest size the gateway holds at once, from the first byte of each to
#: the end of its answer.
_LARGEST_HELD = 10
#: What a browser's preflight learns of the gateway: the methods its endpoints take, and how many
#: seconds it may keep the answer before it asks again.
_CORS_METHODS = b"GET, POST"
_CORS_MAX_AGE = b"600"
#: The headers a preflight asks to send: HTTP's names, separated by commas.
_HEADER_NAME = r"[-!#$%&'*+.^_`|~0-9A-Za-z]+"
_HEADER_NAMES = re.compile(rf"{_HEADER_NAME}(?:[ \t]*,[ \t]*{_HEADER_NAME})*")
#: An origin as a browser sends it: a scheme, a host, and a port if there is one.
_ORIGIN = re.compile(r"[a-z][a-z0-9+.-]*://(?:[a-z0-9.-]+|\[[0-9a-f:.]+\])(?::[0-9]{1,5})?")

#: The extension API: a browser extension masks what its user types into a web chat with the
#: first, and restores the chat's answer on the user's screen with the second. docs/EXTENSION_API.md
#: is the contract, which a self-hosted server may serve too.
_EXTENSION = "/polanon"
_EXTENSION_MASK = "/polanon/mask"
_EXTENSION_RESTORE = "/polanon/restore"
#: The fields a request of the extension API has. Any other is refused, so a client never takes a
#: field it sent, one a later version may add, for one that took effect.
_EXTENSION_FIELDS = frozenset({"text", "mapping"})
#: A field's name as an API writes one, which a refusal may name; anything else it does not quote.
_FIELD_NAME = re.compile(r"[a-z_][a-z0-9_]{0,39}")
#: A bearer token as HTTP writes one (RFC 6750): letters, digits and ``-._~+/``, ``=`` at the end.
_BEARER_TOKEN = re.compile(r"[A-Za-z0-9\-._~+/]+=*")


@dataclass(frozen=True)
class GatewayConfig:
    """Where the gateway sends calls, and who may use it.

    Attributes:
        upstream: the provider's API root, such as ``https://api.openai.com/v1``. A user and a
            password in it are sent as basic authentication and never logged, and its parameters,
            such as ``?api-version=1``, go with every call and are not logged either. None makes
            the gateway a masking service for a browser extension on this machine: it serves the
            extension API and ``/health``, sends nothing anywhere, and answers every endpoint of
            a provider with an error.
        upstream_key: a key sent to the provider in place of the client's own; None passes the
            client's key on, unless `gateway_key` is set.
        gateway_key: a key every client must send; the client's key then never reaches the
            provider, which gets `upstream_key` or no key at all, as a local model needs.
        instructions: the language of the note that tells the model what the tokens are, "pl" or
            "en", or None to leave the messages without it.
        unsupported: what to do with content that cannot be masked, such as an image: "refuse" the
            call, "drop" the content and send the rest, or "pass" it to the provider, its files
            as they are, unmasked, and the text beside them masked.
        max_body: the largest request accepted, in bytes. It also sets how many values a request's
            JSON may hold, one for every 50 bytes of it, and how much all the requests at once may
            take, ten times as much.
        max_calls: how many calls are served at once, from reading a request to the end of its
            answer. One more is refused with a 503, which clients send again.
        request_timeout: seconds a client has to send its request.
        timeout: seconds to wait for the provider.
        pii_map: whether a client that sends ``"return_pii_map": true`` gets the call's mapping,
            token to original, with the answer. The mapping holds what the client sent, and with
            stable tokens it tells which token stands for which value, so it is off by default.
        workers: how many calls are masked at once. 1 masks one at a time in the gateway's own
            process; more mask in as many processes of their own, each with its own anonymizer
            and language model, which the gateway's `build` makes.
        cors_origins: the origins a browser may call the gateway from, such as
            ``app://obsidian.md``, the window of Obsidian's plugins. A preflight from one of them
            is answered without the gateway key, which the call that follows still needs, and
            every answer names it. A call from any other web page is refused, so by default, with
            none, no page can use the gateway or the key it holds. ``*`` and ``null`` are refused:
            any page can call from one. An extension calls from ``chrome-extension://<id>``, or
            in Firefox from ``moz-extension://<uuid>``.
        extension_token: a token every call of the extension API, ``/polanon/mask`` and
            ``/polanon/restore``, must send as ``Authorization: Bearer <token>``. It opens those
            two endpoints and nothing else. CORS keeps web pages out, not the other programs on
            the machine, which send no origin: the token does. None leaves the extension API to
            the gateway key when there is one, and open to every program that reaches the gateway
            when there is not.
        pass_headers: headers of the client's request to pass on to the provider, unmasked,
            besides those the providers' APIs read, such as ``Helicone-Auth``. Any other header
            stays at the gateway. The client's keys, cookies and the connection's own headers are
            refused.
    """

    upstream: str | None = field(default=None, repr=False)
    upstream_key: str | None = field(default=None, repr=False)
    gateway_key: str | None = field(default=None, repr=False)
    instructions: str | None = "pl"
    unsupported: Literal["refuse", "drop", "pass"] = "refuse"
    max_body: int = 10 * 1024 * 1024
    timeout: float = 600.0
    pii_map: bool = False
    workers: int = 1
    cors_origins: tuple[str, ...] = ()
    extension_token: str | None = field(default=None, repr=False)
    # What came after 0.5.2 goes last: the fields are the arguments of a positional call too.
    pass_headers: tuple[str, ...] = ()
    max_calls: int = 100
    request_timeout: float = 60.0

    def __post_init__(self) -> None:
        """Refuse workers fewer than one, an origin no browser sends, a token no client can send.

        So is a setting of a wrong type, such as a limit given as text, an `unsupported` that is
        none of the three, and a header that may not be passed on. The origins are kept as a
        browser sends them: in lower case, without a slash at the end; the headers in lower case.
        """
        if isinstance(self.workers, bool) or not isinstance(self.workers, int) or self.workers < 1:
            raise ValueError(f"workers is 1 or more, not {self.workers!r}")
        self._check_types()
        # Asked so, NaN is refused as well: nothing is larger than it, so it was no limit at all.
        for name in ("max_calls", "max_body"):
            if not getattr(self, name) >= 1:
                raise ValueError(f"{name} is more than zero, not {getattr(self, name)!r}")
        if not self.request_timeout > 0:
            raise ValueError(
                f"request_timeout is more than zero seconds, not {self.request_timeout!r}"
            )
        if self.timeout is not None and not self.timeout > 0:
            raise ValueError("timeout is more than zero seconds, or None for no limit")
        if self.instructions:
            token_instructions(self.instructions)
        if self.upstream is not None:
            provider_address(self.upstream)
        origins: object = self.cors_origins
        if isinstance(origins, str) or not isinstance(origins, Iterable):
            raise ValueError("cors_origins is a tuple of origins, such as ('app://obsidian.md',)")
        object.__setattr__(self, "cors_origins", tuple(map(cors_origin, self.cors_origins)))
        headers: object = self.pass_headers
        if isinstance(headers, str) or not isinstance(headers, Iterable):
            raise ValueError("pass_headers is a tuple of names, such as ('Helicone-Auth',)")
        object.__setattr__(self, "pass_headers", tuple(map(_passed_header, self.pass_headers)))
        token = self.extension_token
        if token is not None and not (isinstance(token, str) and _BEARER_TOKEN.fullmatch(token)):
            # The token itself stays out of the message, as every key does.
            raise ValueError(
                "the extension token is what a bearer token may hold: letters, digits and "
                "- . _ ~ + /, such as the output of "
                'python -c "import secrets; print(secrets.token_urlsafe(32))"'
            )

    def _check_types(self) -> None:
        """Refuse a value no field takes; a key or an address is named by its field only."""
        given: object = self.unsupported
        if given not in ("refuse", "drop", "pass"):
            here = _A_TURNS_WORDS.get(str(given))
            raise ValueError(
                f"unsupported is 'refuse', 'drop' or 'pass', not {given!r}"
                + (f": a turn's {given!r} is {here!r} here" if here else "")
            )
        check_flag("pii_map", self.pii_map)
        for name in ("max_body", "max_calls", "timeout", "request_timeout"):
            value = getattr(self, name)
            if name == "timeout" and value is None:  # httpx reads it as no limit
                continue
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise TypeError(f"{name} is a number, not {type(value).__name__}")
        for name in ("upstream", "upstream_key", "gateway_key"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, str):
                raise TypeError(f"{name} is a str or None, not {type(value).__name__}")


#: The words of ``MaskedTurn`` for the same choice, ``unknown_blocks``, and what they are here.
_A_TURNS_WORDS = {"raise": "refuse", "keep": "pass"}


def cors_origin(value: str) -> str:
    """An origin a browser may call the gateway from, written as a browser sends it.

    Args:
        value: a scheme and a host, with a port if it has one, such as ``app://obsidian.md`` or
            ``http://localhost:3000``; case and a slash at the end do not matter.

    Returns:
        The origin in lower case, without the slash.

    Raises:
        TypeError: for an origin that is not a str.
        ValueError: for ``*`` and ``null``, which would let any web page use the gateway, and for
            anything that is not an origin, such as an address with a path.
    """
    if not isinstance(value, str):
        raise TypeError(
            f"a CORS origin is a str, such as 'app://obsidian.md', not {type(value).__name__}"
        )
    origin = value.strip().rstrip("/").lower()
    if origin in ("*", "null"):
        raise ValueError(
            "a CORS origin names the pages that may call the gateway, such as app://obsidian.md, "
            f"never {origin}: any web page could then use it and the key it holds"
        )
    if not _ORIGIN.fullmatch(origin):
        raise ValueError(
            f"{value!r} is not an origin: a CORS origin is a scheme and a host, with a port if it "
            "has one, such as app://obsidian.md or http://localhost:3000"
        )
    return origin


def _passed_header(name: str) -> str:
    """The name of a header the operator passes on, in lower case, if it may be passed on."""
    if not isinstance(name, str):
        raise TypeError(
            f"a header to pass on is a str, such as 'Helicone-Auth', not {type(name).__name__}"
        )
    header = name.strip().lower()
    if not re.fullmatch(_HEADER_NAME, header):
        raise ValueError(f"{name!r} is not the name of a header, such as Helicone-Auth")
    if header in _NEVER_FORWARDED:
        raise ValueError(
            f"{name!r} cannot be passed on: the client's keys, cookies and the headers of its own "
            "connection end at the gateway"
        )
    return header


def provider_address(
    upstream: str,
) -> tuple[str, tuple[str, str] | None, httpx.QueryParams]:
    """The provider's address, the user and password it may hold, and its parameters.

    The address alone may be shown: a password or a key may stand in the other two.

    Raises:
        TypeError: for an address that is not a str.
        ValueError: for what is no address of an API. A password with ``/``, ``#``, ``?`` or ``@``
            in it as they are ends the host early, and the rest of it would be a port, a path or
            part of another host's name, so the message never quotes the address.
    """
    if not isinstance(upstream, str):
        raise TypeError(f"upstream is a str, not {type(upstream).__name__}")
    try:
        url = httpx.URL(upstream)
    except httpx.InvalidURL:
        url = None
    if url is None or url.scheme not in ("http", "https") or not url.host:
        misread = True
    else:
        misread = bool(url.fragment) or b"@" in url.raw_path
    if url is None or misread:
        raise ValueError(
            "the upstream is not an address such as https://api.openai.com/v1; in a user or a "
            "password write / as %2F, # as %23, ? as %3F and @ as %40"
        )
    login = (url.username, url.password) if url.userinfo else None
    address = str(url.copy_with(userinfo=b"", query=None))
    return address, login, url.params


class _RefusalError(Exception):
    """A call the gateway answers itself, with an error in the shape the OpenAI API uses."""

    def __init__(
        self,
        status: int,
        message: str,
        code: str,
        headers: tuple[tuple[bytes, bytes], ...] = (),
    ) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code
        self.headers = headers


class _BrokenAnswerError(Exception):
    """An answer that failed once it had started; the server closes its connection."""


class _ClientGoneError(Exception):
    """The client left before its answer started, so there is nobody to answer."""


@dataclass(frozen=True)
class _MaskedCall:
    """One call ready to be sent: its request as bytes, and what its answer needs.

    The request's values are let go of once they are written: they take many times its size.
    """

    turn: MaskedTurn
    content: bytes
    stream: bool
    wants_map: bool
    json_answer: bool


class Gateway:
    """An ASGI application that masks calls to an OpenAI-compatible API and restores the answers.

    It serves the extension API as well, and with no upstream that API alone. Build it once per
    process, with the anonymizer that masks every call; serve it with any ASGI server, as
    ``polanon-gateway`` does with uvicorn. With ``config.workers`` above one, the server's
    lifespan events start the masking processes and stop them; without them the first call
    starts them, and :meth:`aclose` stops them.
    """

    def __init__(
        self,
        anonymizer: Anonymizer,
        config: GatewayConfig,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        build: Build | None = None,
    ) -> None:
        """Set the gateway up.

        Args:
            anonymizer: the guards and the policy every call is masked with. It must have no
                stage-2 judge, which a turn cannot run. With more than one worker it masks
                nothing: the workers' anonymizers do, and the language model of this one is never
                loaded.
            config: where calls go and who may make them.
            transport: what carries calls to the provider; tests pass one that answers itself.
            build: with more than one worker, makes the anonymizer of each masking process, in
                that process, as `anonymizer` was made. It is pickled, so it is a function
                importable by its name or a :func:`functools.partial` of one, and it reads
                ``POLANON_KEY`` from the environment, never from its arguments: a
                :class:`~polanon.Pseudonyms` cannot be pickled, so the key never travels.

        Raises:
            TypeError: for guards in place of an Anonymizer, an address in place of a config, a
                transport that carries nothing, and a `build` that is no function.
            ValueError: for more than one worker without `build`.
        """
        check_anonymizer(anonymizer, "Gateway")
        if not hasattr(config, "upstream"):
            raise TypeError(
                f"config is a GatewayConfig, not {type(config).__name__}: pass "
                "GatewayConfig(upstream=...)"
            )
        if transport is not None and not hasattr(transport, "handle_async_request"):
            raise TypeError(
                f"transport is an httpx.AsyncBaseTransport, not {type(transport).__name__}"
            )
        check_function("build", build, "one that returns an Anonymizer")
        self._anonymizer = anonymizer
        self._reads_names = any(guard.name in _LANGUAGE_MODELS for guard in anonymizer.guards)
        self._config = config
        self._cors = frozenset(config.cors_origins)
        self._instructions = (
            token_instructions(config.instructions) if config.instructions else None
        )
        key = config.upstream_key or ""
        self._key = _key_pattern(key) if len(key) >= _SHORTEST_KEY else None
        self._key_is_random = len(key) >= _SHORTEST_RANDOM_KEY and any(map(str.isdigit, key))
        self._client: httpx.AsyncClient | None = None
        self._parameters: frozenset[str] = frozenset()
        if config.upstream is not None:
            # One client serves every call, so it keeps no cookie: the provider's, set in the answer
            # to one client, went out with the calls of all the others.
            address, login, parameters = provider_address(config.upstream)
            self._parameters = frozenset(parameters)
            self._client = httpx.AsyncClient(
                base_url=address,
                auth=login,
                params=parameters,
                timeout=config.timeout,
                transport=transport,
                cookies=CookieJar(DefaultCookiePolicy(allowed_domains=())),
            )
        # With one worker, one call is masked at a time: a second thread would gain nothing, as
        # Python runs one of a process at a time. Masking runs in a thread so the event loop keeps
        # serving streams meanwhile. With more, each process masks one call at a time. A request is
        # read into values only here too, so the values of one call for each worker are in memory
        # at once.
        self._masking = asyncio.Semaphore(config.workers)
        self._clients_key = secrets.token_bytes(32)
        self._calls = 0
        self._held = 0
        self._pool: MaskingPool | None = None
        if config.workers > 1:
            if build is None:
                raise ValueError(
                    "a gateway with more than one worker needs build, which makes the "
                    "anonymizer of each masking process"
                )
            self._pool = MaskingPool(build, config.workers)

    @property
    def config(self) -> GatewayConfig:
        """What the gateway was set up with."""
        return self._config

    async def aclose(self) -> None:
        """Stop the masking processes and close the connections to the provider."""
        if self._pool is not None:
            await asyncio.to_thread(self._pool.close)
        if self._client is not None:
            await self._client.aclose()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Serve one ASGI connection."""
        if scope["type"] == "lifespan":
            await self._lifespan(receive, send)
            return
        if scope["type"] != "http":
            return
        _serving.set(True)
        started = time.perf_counter()
        method, path = scope["method"], _route(scope["path"])
        status = 200
        counts: dict[str, int] = {}
        # A browser names the page it calls from; other clients send no origin at all.
        origin = _header(scope, "origin")
        begun = False

        async def answering(message: dict[str, Any], send: Send = send) -> None:
            nonlocal begun
            begun = True
            await send(message)

        send = answering
        named = origin is not None and origin.lower() in self._cors
        if named:
            send = _naming_origin(send, str(origin))
        try:
            if origin is not None and not named:
                raise _RefusalError(
                    403,
                    "the gateway does not answer web pages of this origin: its operator can start "
                    "it with --cors-origin for them",
                    "origin_not_allowed",
                )
            if method == "OPTIONS" and named and _header(scope, "access-control-request-method"):
                status = await _preflight(scope, send)
            elif path == "/health" and method == "GET":
                await _send_json(send, 200, {"status": "ok", "language_model": self._reads_names})
            elif not self._keyed(path) and not _local_name(_header(scope, "host") or ""):
                raise _RefusalError(
                    403,
                    "the gateway has no key, so it does not answer under a name anyone could "
                    "register: call it by its IP address or as localhost, or have its operator "
                    "set POLANON_GATEWAY_KEY",
                    "host_not_allowed",
                )
            elif path == _EXTENSION or path.startswith(f"{_EXTENSION}/"):
                status, counts = await self._extension(scope, receive, send)
            elif not self._authorised(scope):
                raise _RefusalError(401, "the gateway key is missing or wrong", "invalid_api_key")
            elif self._client is None:
                raise _RefusalError(
                    404,
                    "the gateway was started without --upstream, so it sends nothing to a model: "
                    "it serves POST /polanon/mask, POST /polanon/restore and GET /health only",
                    "no_upstream",
                )
            elif path in _ENDPOINTS and method == "POST":
                status, counts = await self._call(scope, receive, send, _ENDPOINTS[path])
            elif method == "GET" and _MODELS.fullmatch(path):
                status = await self._models(scope, send, path)
            else:
                raise _RefusalError(
                    404,
                    f"the polanon gateway does not serve {method} {scope['path']}: it masks "
                    "/v1/chat/completions, /v1/responses, /v1/embeddings and /v1/messages, and "
                    "serves /polanon/mask and /polanon/restore to extensions",
                    "unsupported_endpoint",
                )
        except _RefusalError as refusal:
            status = refusal.status
            await _send_error(send, refusal)
        except _ClientGoneError:
            status = _CLIENT_GONE
        except Exception as exc:
            # The server would answer in plain text and log the error with its message, which may
            # quote the call.
            status = 500
            logger.error("a call failed with %s", type(exc).__name__)
            if begun:
                raise _BrokenAnswerError(type(exc).__name__) from None
            failed = _RefusalError(500, "the gateway failed; ask its operator", "gateway_error")
            await _send_error(send, failed)
        finally:
            logger.info(
                "%s %s -> %d in %.2fs, masked %s",
                _shown(method),
                _shown(path),
                status,
                time.perf_counter() - started,
                counts or "nothing",
            )
            # The search for known values is prepared once per call; it holds the call's values.
            forget_prepared_searches()

    async def _call(
        self, scope: Scope, receive: Receive, send: Send, endpoint: _Endpoint
    ) -> tuple[int, dict[str, int]]:
        """Mask one call, send it to the provider and restore its answer."""
        parameters = self._passed_parameters(scope)
        headers = self._upstream_headers(scope, anthropic=endpoint.kind == "messages")
        with self._admitted() as hold:
            raw = [await self._body(receive, hold)]
            gone = asyncio.create_task(_disconnected(receive))
            try:
                call = await self._mask(endpoint.kind, raw, gone, client=self._client_of(scope))
                asked = {"content": call.content, "headers": headers, "params": parameters}
                status = await self._until_gone(gone, send, endpoint, call, asked)
            finally:
                gone.cancel()
                await asyncio.gather(gone, return_exceptions=True)
        return status, call.turn.value_counts

    @contextmanager
    def _admitted(self) -> Iterator[Callable[[int], None]]:
        """Count one call among those served at once, and the bytes of its request it holds."""
        if self._calls >= self._config.max_calls:
            raise _busy()
        self._calls += 1
        held = 0

        def hold(size: int) -> None:
            nonlocal held
            if self._held + size > _LARGEST_HELD * self._config.max_body:
                raise _busy()
            self._held += size
            held += size

        try:
            yield hold
        finally:
            self._calls -= 1
            self._held -= held

    async def _until_gone(
        self,
        gone: asyncio.Task[None],
        send: Send,
        endpoint: _Endpoint,
        call: _MaskedCall,
        asked: dict[str, Any],
    ) -> int:
        """Ask the provider and send its answer back until it ends or the client goes away.

        The server drops what is sent to a client that left, and says nothing: read to its end, the
        answer would cost the operator all of it. Cancelled, it closes the provider's connection,
        before the first byte too, which is how a provider learns to stop.
        """
        whole = False

        async def sending(message: dict[str, Any]) -> None:
            nonlocal whole
            if message["type"] == "http.response.body" and not message.get("more_body"):
                whole = True  # the server reports a disconnect after a whole answer as well
            await send(message)

        if call.stream and endpoint.events is not None:
            events = endpoint.events(
                call.turn.mapping,
                _returned(call.turn) if call.wants_map else None,
                json_answer=call.json_answer,
            )
            answer = asyncio.create_task(self._streamed(sending, endpoint, call, asked, events))
        else:
            answer = asyncio.create_task(self._answered(sending, endpoint, call, asked))
        try:
            await asyncio.wait({answer, gone}, return_when=asyncio.FIRST_COMPLETED)
            if answer.done() or whole:
                return await answer
            return _CLIENT_GONE
        finally:
            answer.cancel()
            await asyncio.gather(answer, return_exceptions=True)

    async def _answered(
        self, send: Send, endpoint: _Endpoint, call: _MaskedCall, asked: dict[str, Any]
    ) -> int:
        """Send back an answer that comes whole."""
        try:
            response = await self._provider.post(endpoint.path, **asked)
        except httpx.HTTPError as exc:
            raise _unreachable(exc) from exc
        return await self._whole(send, endpoint, call, response)

    async def _whole(
        self, send: Send, endpoint: _Endpoint, call: _MaskedCall, response: httpx.Response
    ) -> int:
        """Restore an answer the provider sent whole, or pass on one with nothing to restore."""
        if not response.is_success or (endpoint.restore is None and not call.wants_map):
            await self._pass_on(send, response)
            return response.status_code
        try:
            # Before restoring: a value the client wrote itself comes back to it as it was.
            answer = json.loads(self._without_random_key(response.content))
            if endpoint.restore is not None:
                answer = endpoint.restore(call.turn, answer)
            if call.wants_map:
                answer = _with_mapping(answer, call.turn)
            body = _written(answer)
        except ValueError:
            raise _RefusalError(
                502, "the provider answered with something that is not JSON", "bad_upstream"
            ) from None
        except RecursionError:
            raise _RefusalError(
                502, "the provider answered with JSON nested too deeply", "bad_upstream"
            ) from None
        headers = [item for item in _passed_back(response.headers) if item[0] != b"content-type"]
        headers = [(name, self._without_random_key(value)) for name, value in headers]
        if _QUIET_ERROR.search(body):
            body = self._without_key(body)
            headers = [(name, self._without_key(value)) for name, value in headers]
        await _send_body(send, response.status_code, body, headers)
        return response.status_code

    async def _models(self, scope: Scope, send: Send, path: str) -> int:
        try:
            response = await self._provider.get(
                path.lstrip("/"),
                headers=self._upstream_headers(scope),
                params=self._passed_parameters(scope),
            )
        except httpx.HTTPError as exc:
            raise _unreachable(exc) from exc
        await self._pass_on(send, response)
        return response.status_code

    async def _streamed(
        self,
        send: Send,
        endpoint: _Endpoint,
        call: _MaskedCall,
        asked: dict[str, Any],
        events: _ChatEvents | _ResponsesEvents,
    ) -> int:
        """Stream the answer back, restored event by event.

        Once the answer has started, a provider that breaks off can no longer be reported with an
        error status: the text still held back goes out, and then an error event as the API has
        them, so a client does not take half an answer for the whole. A provider that answers
        a call for a stream with plain JSON has its answer restored whole.
        """
        started = False

        async def sent(chunks: list[bytes]) -> None:
            # Joined, so the name of an event and its data are searched for an error together.
            out = b"".join(chunks)
            if _QUIET_ERROR.search(out):
                out = self._without_key(out)
            if out:
                await send({"type": "http.response.body", "body": out, "more_body": True})

        try:
            async with self._provider.stream("POST", endpoint.path, **asked) as response:
                kind = response.headers.get("content-type", "").partition(";")[0].strip().lower()
                if not response.is_success or kind == "application/json":
                    await response.aread()
                    return await self._whole(send, endpoint, call, response)
                started = True
                await send(
                    {
                        "type": "http.response.start",
                        "status": response.status_code,
                        "headers": [
                            (b"content-type", b"text/event-stream; charset=utf-8"),
                            (b"cache-control", b"no-cache"),
                        ],
                    }
                )
                async for line in _event_lines(response.aiter_bytes()):
                    if self._key_is_random:
                        line = self._without_key(line.encode()).decode()
                    await sent(events.line(line))
                await sent(events.end())
                await send({"type": "http.response.body", "body": b""})
                return response.status_code
        except Exception as exc:
            if not started:
                if isinstance(exc, httpx.HTTPError):
                    raise _unreachable(exc) from exc
                raise
            logger.warning("a streamed answer broke off: %s", type(exc).__name__)
            await sent([*events.end(), events.broken_off()])
            await send({"type": "http.response.body", "body": b""})
            return 502

    async def _pass_on(self, send: Send, response: httpx.Response) -> None:
        """Pass the provider's answer on as it came: an error, a list of models or embeddings.

        It may quote the key it was asked with, which is the operator's: an error does, and so may
        an answer that calls itself none, ``{"detail": "bad key ..."}`` with status 200.
        """
        body, headers = response.content, _passed_back(response.headers)
        if self._key_is_random or not response.is_success or _QUIET_ERROR.search(body):
            body = self._without_key(body)
            headers = [(name, self._without_key(value)) for name, value in headers]
        headers.append((b"content-length", str(len(body)).encode()))
        start = {"type": "http.response.start", "status": response.status_code, "headers": headers}
        await send(start)
        await send({"type": "http.response.body", "body": body})

    def _without_key(self, data: bytes) -> bytes:
        """An answer of the provider's with the operator's key, where it quotes it, as asterisks.

        JSON may write any character of the key as an escape, and some writers do so with a slash;
        an address writes one as ``%2F``.
        A key of a few characters is a placeholder a local model takes, such as ``ollama``, and
        its error may well hold that word.
        """
        return data if self._key is None else self._key.sub(b"***", data)

    def _without_random_key(self, data: bytes) -> bytes:
        """The same for an answer that is no error, which may name a placeholder for a key."""
        return self._without_key(data) if self._key_is_random else data

    @property
    def _provider(self) -> httpx.AsyncClient:
        """What calls the provider; a gateway without one refuses those calls before this."""
        if self._client is None:  # pragma: no cover - refused with no_upstream before
            raise _RefusalError(404, "the gateway has no upstream", "no_upstream")
        return self._client

    async def _extension(
        self, scope: Scope, receive: Receive, send: Send
    ) -> tuple[int, dict[str, int]]:
        """The extension API: ``POST /polanon/mask`` and ``POST /polanon/restore``.

        Both read ``{"text": ..., "mapping": {...}}``: the mapping of the chat thread, which the
        extension keeps and sends back with every call, so the gateway keeps nothing between them.
        The token is checked before anything is read.
        """
        if not self._extension_authorised(scope):
            what = "extension token" if self._config.extension_token else "gateway key"
            raise _RefusalError(
                401,
                f"the {what} is missing or wrong: send it as Authorization: Bearer <token>",
                "invalid_token",
            )
        method, path = scope["method"], _route(scope["path"])
        if method == "POST" and path == _EXTENSION_MASK:
            return await self._extension_mask(scope, receive, send)
        if method == "POST" and path == _EXTENSION_RESTORE:
            return await self._extension_restore(receive, send)
        raise _RefusalError(
            404,
            f"the extension API has no {method} {scope['path']}: it serves POST /polanon/mask "
            "and POST /polanon/restore",
            "unsupported_endpoint",
        )

    async def _extension_mask(
        self, scope: Scope, receive: Receive, send: Send
    ) -> tuple[int, dict[str, int]]:
        """Mask one text with the thread's mapping; answer the text, the grown mapping and the note.

        The text is masked as the gateway masks every call, by a turn that starts from the
        thread's mapping, so a value keeps its token from one message of the thread to the next,
        and checked once more for every original value the mapping holds before it is answered.
        The note about tokens is the operator's, ``--instructions``: the extension puts it before
        the first message of a thread, so the model copies tokens and writes a person's case.
        """
        with self._admitted() as hold:
            call = await self._mask(
                "text", [await self._body(receive, hold)], client=self._client_of(scope)
            )
        text, mapping = json.loads(call.content)["text"], call.turn.mapping
        answer = {"text": text, "mapping": mapping, "instructions": self._instructions}
        await _send_json(send, 200, answer)
        return 200, _counted(text, mapping)

    async def _extension_restore(self, receive: Receive, send: Send) -> tuple[int, dict[str, int]]:
        """Put the thread's values back into a text, as the chat's answer is shown to the user.

        A person's name is declined into the case the model wrote after a colon,
        ``<OSOBA_1:wołacz>``; a token the mapping lacks stays as it is.
        """
        with self._admitted() as hold:
            text, mapping = _text_and_mapping(self._read(await self._body(receive, hold)))
        try:
            answer = {"text": restored(text, mapping)}
        except Exception as exc:
            # The server would log the error with its message, which may quote the text.
            logger.error("restoring failed with %s", type(exc).__name__)
            raise _RefusalError(
                500, "restoring the text failed; nothing was restored", "restore_failed"
            ) from None
        await _send_json(send, 200, answer)
        return 200, {}

    def _extension_authorised(self, scope: Scope) -> bool:
        """Whether a call of the extension API sent its token, or the gateway key without one."""
        token = self._config.extension_token
        if token is None:
            return self._authorised(scope)
        bearer = _header(scope, "authorization") or ""
        return hmac.compare_digest(bearer.encode(), f"Bearer {token}".encode())

    async def _body(self, receive: Receive, hold: Callable[[int], None]) -> bytes:
        """The request's body, refusing one that is too large or too slow to come."""
        chunks: list[bytes] = []
        size = 0
        try:
            async with asyncio.timeout(self._config.request_timeout):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        raise _RefusalError(
                            400, "the client went away before sending the request", "aborted"
                        )
                    chunk = message.get("body", b"")
                    size += len(chunk)
                    if size > self._config.max_body:
                        raise _RefusalError(
                            413,
                            f"the request is larger than {self._config.max_body} bytes",
                            "too_large",
                        )
                    hold(len(chunk))
                    chunks.append(chunk)
                    if not message.get("more_body"):
                        return b"".join(chunks)
        except TimeoutError:
            raise _RefusalError(
                408,
                f"the request did not come within {self._config.request_timeout:g} seconds",
                "request_timeout",
                ((b"connection", b"close"),),
            ) from None

    def _read(self, raw: bytes) -> dict[str, Any]:
        """The JSON object of a request, refusing one of more values than its size allows."""
        most = self._config.max_body // _BYTES_PER_VALUE
        if _values(raw) > most and _values(_JSON_STRING.sub(b"", raw)) > most:
            raise _RefusalError(
                413,
                f"the request holds more than {most} values, such as items of lists",
                "too_large",
            )
        try:
            body = json.loads(raw)
        except (ValueError, RecursionError):
            # Arrays nested deeper than the parser goes, "[[[[…", raise RecursionError.
            raise _RefusalError(400, "the request is not valid JSON", "invalid_json") from None
        if not isinstance(body, dict):
            raise _RefusalError(400, "the request is a JSON object", "invalid_json")
        return body

    def _map_asked(self, body: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Take ``return_pii_map`` off the request, and say whether the answer carries the mapping.

        The provider never sees the field. A value that is not true or false is refused before
        anything is sent, and so is true where the operator did not start the gateway with
        ``--pii-map``.
        """
        if "return_pii_map" not in body:
            return body, False
        wanted = body["return_pii_map"]
        if not isinstance(wanted, bool):
            raise _RefusalError(400, "return_pii_map is true or false", "invalid_request")
        if wanted and not self._config.pii_map:
            raise _RefusalError(
                400,
                "this gateway does not return mappings: its operator can start it with --pii-map",
                "pii_map_off",
            )
        return {key: value for key, value in body.items() if key != "return_pii_map"}, wanted

    async def _mask(
        self,
        kind: Kind,
        raw: list[bytes],
        gone: asyncio.Task[None] | None = None,
        *,
        client: str,
    ) -> _MaskedCall:
        """Read and mask one request, check it, and turn a refusal into an error for the client.

        With one worker the request is masked in a thread of this process, one call at a time;
        with more, in the next free masking process, which sends back the call's mapping, and the
        turn that restores the answer is made here from it. A request of the extension API brings
        the mapping of the thread it continues, which the call's mapping starts from.

        `raw` holds the request alone and is emptied, so its bytes are let go of once it is read.
        A call whose client left while it waited is not masked. `client` is whose call it is, as
        :meth:`_client_of` tells clients apart.
        """
        unsupported = self._config.unsupported
        mapping: dict[str, str] | None = None
        wants_map = False
        async with self._masking:
            if gone is not None and gone.done():
                raise _ClientGoneError
            body = await asyncio.to_thread(self._read, raw.pop())
            if kind == "text":
                text, mapping = _text_and_mapping(body)
                body = {"text": text}
            else:
                body, wants_map = self._map_asked(body)
            try:
                if self._pool is None:
                    turn = new_turn(self._anonymizer, unsupported, mapping)
                    masked = await asyncio.to_thread(
                        masked_request,
                        turn,
                        kind,
                        body,
                        instructions=self._instructions,
                        unsupported=unsupported,
                        client=client,
                    )
                else:
                    masked, called = await self._pool.mask(
                        kind,
                        body,
                        instructions=self._instructions,
                        unsupported=unsupported,
                        mapping=mapping,
                        client=client,
                    )
                    turn = new_turn(self._anonymizer, unsupported, called)
            except GatewayRequestError as exc:
                raise _RefusalError(400, str(exc), "invalid_request") from exc
            except MaskingUnavailableError as exc:
                if "cannot be masked" in str(exc):
                    what = str(exc).split(";", 1)[0]
                    raise _RefusalError(
                        400,
                        f"{what}, so the call was not sent; start the gateway with "
                        "--drop-unsupported to leave such content out, or with --pass-unsupported "
                        "to send its files unmasked",
                        "unsupported_content",
                    ) from exc
                raise _RefusalError(
                    503, "masking failed, so nothing was sent", "masking_failed"
                ) from exc
            except TypeError as exc:
                raise _RefusalError(
                    400, "the request has a field of the wrong type", "invalid_request"
                ) from exc
            except RecursionError:
                raise _too_deep() from None
        stream, json_answer = bool(body.get("stream")), asks_for_json(body)
        del body
        content = await asyncio.to_thread(self._checked, masked, turn)
        return _MaskedCall(turn, content, stream, wants_map, json_answer)

    def _checked(self, masked: dict[str, Any], turn: MaskedTurn) -> bytes:
        """The last check: refuse to send a payload that still holds an original value.

        It reads the whole payload, so it runs in a thread, as masking does: on the event loop a
        long request held up every stream meanwhile. What passed is written as it will be sent.
        """
        try:
            leaked = leaked_tokens(masked, turn.mapping)
            if not leaked:
                return _asked(masked)
        except (MaskingUnavailableError, RecursionError):
            raise _too_deep() from None
        logger.error("refused to send: original values of %s still in the payload", leaked)
        raise _RefusalError(
            500,
            "the gateway found original values it would have sent, for "
            f"{', '.join(leaked)}; nothing was sent",
            "leak_prevented",
        )

    def _passed_parameters(self, scope: Scope) -> httpx.QueryParams:
        """The parameters of the client's address that go on; the operator's own come first.

        One the providers' APIs do not read is refused, not dropped: the call would do something
        else than it asks for, and a key or a person's data may stand in it.
        """
        written = scope.get("query_string", b"").decode("latin-1")
        passed: list[tuple[str, str | int | float | bool | None]] = []
        for name, value in parse_qsl(written, keep_blank_values=True):
            if name not in _PARAMETERS or not _PARAMETER_VALUE.fullmatch(value):
                raise _RefusalError(
                    400,
                    "the gateway passes on only these parameters of an address, with a version, "
                    f"a number or an id: {', '.join(sorted(_PARAMETERS))}",
                    "unsupported_parameter",
                )
            if name not in self._parameters:
                passed.append((name, value))
        return httpx.QueryParams(passed)

    def _client_of(self, scope: Scope) -> str:
        """Tell one client from another by a digest of the key it sent, its address and its page.

        Those who send one key from one address, such as the users of one chat server, are one
        client: nothing in a call tells them apart that a client could not write there itself.
        """
        address = scope.get("client") or ("",)
        sent = [_header(scope, name) for name in _WHO_CALLS]
        said = json.dumps([address[0], *sent]).encode("ascii")
        return hmac.new(self._clients_key, said, "sha256").hexdigest()

    def _keyed(self, path: str) -> bool:
        """Whether a call of `path` needs a key, which no web page has."""
        if self._config.gateway_key is not None:
            return True
        extension = path == _EXTENSION or path.startswith(f"{_EXTENSION}/")
        return extension and self._config.extension_token is not None

    def _authorised(self, scope: Scope) -> bool:
        """Whether the client sent the gateway key, as a bearer token or as an x-api-key."""
        key = self._config.gateway_key
        if key is None:
            return True
        bearer = _header(scope, "authorization") or ""
        api_key = _header(scope, "x-api-key") or ""
        return hmac.compare_digest(bearer.encode(), f"Bearer {key}".encode()) or (
            bool(api_key) and hmac.compare_digest(api_key.encode(), key.encode())
        )

    def _upstream_headers(
        self, scope: Scope, *, anthropic: bool = False
    ) -> list[tuple[bytes, bytes]]:
        """The client's headers to pass on, with the key the provider should get.

        They go on as the bytes they came as: a title in Polish is no ASCII. Anthropic's API takes
        its key as ``x-api-key``, the OpenAI API as a bearer token. With a gateway key the client's
        own key is the gateway's, and never goes on. A header the client named in ``Connection`` is
        meant for the gateway alone.
        """
        ended = {
            name.strip().lower() for name in (_header(scope, "connection") or "").split(",")
        } | _NEVER_FORWARDED
        headers: dict[bytes, bytes] = {}
        keys: dict[bytes, bytes] = {}
        for raw_name, value in scope.get("headers", []):
            name = raw_name.decode("latin-1").lower()
            known = name in _FORWARDED or (
                name.startswith(_FORWARDED_PREFIXES) and not _SECRET_HEADER.fullmatch(name)
            )
            if (known or name in self._config.pass_headers) and name not in ended:
                headers[raw_name.lower()] = value
            elif name in _CLIENT_KEYS and value:
                keys.setdefault(raw_name.lower(), value)
        if self._config.upstream_key:
            key = self._config.upstream_key.encode()
            if anthropic:
                headers[b"x-api-key"] = key
            else:
                headers[b"authorization"] = b"Bearer " + key
        elif self._config.gateway_key is None:
            headers.update(keys)
        headers[b"content-type"] = b"application/json"
        return list(headers.items())

    async def _start_workers(self) -> str | None:
        """Start the masking processes and wait until each has loaded its model.

        The server opens its port only after this, so a call never waits for a model to load,
        and a gateway whose workers cannot start does not start either, rather than refuse every
        call while it reports itself healthy.

        Returns:
            None once the workers are ready, or why they could not start.
        """
        if self._pool is None:
            return None
        try:
            processes = await asyncio.to_thread(self._pool.wait_ready)
        except Exception as exc:
            logger.error("the masking processes could not start: %s", type(exc).__name__)
            await asyncio.to_thread(self._pool.close)
            return f"the masking processes could not start ({type(exc).__name__})"
        logger.info("%d masking processes ready", len(processes))
        return None

    async def _lifespan(self, receive: Receive, send: Send) -> None:
        while True:
            message = await receive()
            if message["type"] == "lifespan.startup":
                failed = await self._start_workers()
                if failed:
                    await send({"type": "lifespan.startup.failed", "message": failed})
                    return
                await send({"type": "lifespan.startup.complete"})
            elif message["type"] == "lifespan.shutdown":
                await self.aclose()
                await send({"type": "lifespan.shutdown.complete"})
                return


def _route(path: str) -> str:
    """The path with the API's version taken off: clients set the base URL with or without it.

    Anthropic's SDKs add /v1 themselves, so one given the base URL an OpenAI client takes, ending
    in /v1, asks for /v1/v1/messages: the version comes off as many times as it is there.
    """
    path = path.rstrip("/") or "/"
    while path.startswith("/v1/"):
        path = path[3:]
    return path


def _header(scope: Scope, name: str) -> str | None:
    for key, value in scope.get("headers", []):
        if key.decode("latin-1").lower() == name:
            return str(value.decode("latin-1"))
    return None


async def _disconnected(receive: Receive) -> None:
    """Return once the client is gone; the request's body has been read.

    A server waits here until the client leaves. A middleware that hands the body out again
    answers at once, every time: the pause keeps such a loop from taking the event loop from
    the call it watches.
    """
    while (await receive())["type"] != "http.disconnect":
        await asyncio.sleep(_REPLAYED_BODY_PAUSE)


def _local_name(host: str) -> bool:
    """Whether a call's ``Host`` is one that no web page can have been loaded from by a trick.

    A page can point its own domain at 127.0.0.1 once it is open (DNS rebinding): the browser then
    takes the gateway for the page's own server and sends no ``Origin`` with a GET. Its ``Host``
    still names the domain. An IP address, a name without a dot, such as ``localhost`` or a Compose
    service, and one in ``.localhost`` or ``.internal``, such as ``host.docker.internal``, belong
    to nobody's domain. Every browser sends a ``Host``, so a call without one is no page's.
    """
    host = host.strip().lower()
    name = host[1:].partition("]")[0] if host.startswith("[") else host.partition(":")[0]
    name = name.removesuffix(".")
    if "." not in name or name.endswith((".localhost", ".internal")):
        return True
    try:
        ipaddress.ip_address(name)
    except ValueError:
        return False
    return True


def _naming_origin(send: Send, origin: str) -> Send:
    """`send`, with every answer naming the origin a browser may read it from.

    The error the gateway answers with too, a 401 for a missing key say, so the page can tell
    what went wrong rather than that the browser blocked the answer.
    """
    names = [(b"access-control-allow-origin", origin.encode("latin-1")), (b"vary", b"Origin")]

    async def send_naming(message: dict[str, Any]) -> None:
        if message["type"] == "http.response.start":
            message = {**message, "headers": [*message.get("headers", []), *names]}
        await send(message)

    return send_naming


async def _preflight(scope: Scope, send: Send) -> int:
    """Answer a browser's preflight from an origin the operator named.

    A browser asks first, before a call that sends a key or JSON, and sends no key with the
    question. The answer lets through the methods the gateway serves and the headers the browser
    asked about; :func:`_naming_origin` names the origin. The call that follows needs the gateway
    key all the same.
    """
    headers = [
        (b"access-control-allow-methods", _CORS_METHODS),
        (b"access-control-max-age", _CORS_MAX_AGE),
        (b"vary", b"Access-Control-Request-Method, Access-Control-Request-Headers"),
        (b"content-length", b"0"),
    ]
    asked = (_header(scope, "access-control-request-headers") or "").strip()
    if _HEADER_NAMES.fullmatch(asked):
        headers.append((b"access-control-allow-headers", asked.encode("latin-1")))
    await send({"type": "http.response.start", "status": 204, "headers": headers})
    await send({"type": "http.response.body", "body": b""})
    return 204


def _passed_back(headers: httpx.Headers) -> list[tuple[bytes, bytes]]:
    """The headers of the provider's answer that go back to the client.

    The provider's CORS headers never do: which web pages may read the gateway's answers is the
    operator's to say, with ``--cors-origin``, and a provider's ``*`` would let any page read them.
    """
    ended = {name.strip().lower() for name in headers.get("connection", "").split(",")}
    return [
        (name.lower(), value)
        for name, value in headers.raw
        if name.decode("latin-1").lower() not in _NOT_RETURNED | ended
        and not name.lower().startswith(b"access-control-")
    ]


def _shown(path: str) -> str:
    """A path or a method as the log shows it: on one line, and not all of a long one."""
    return quote(path, safe="/:@+~,=")[:200]


def _values(raw: bytes) -> int:
    """At most how many values a JSON text without strings holds."""
    return raw.count(b",") + raw.count(b"[") + raw.count(b"{")


def _key_pattern(key: str) -> re.Pattern[bytes]:
    r"""What finds a key however an answer writes it.

    With ``\/``, ``\u002f``, ``%2F`` or ``&#47;`` in it; JSON inside JSON doubles the backslashes.
    """
    written = []
    for position, char in enumerate(key):
        # Before the key's first character a backslash may be the text's own.
        slashes = r"\\{1,7}" if position else r"\\"
        escaped = "".join(
            f"{slashes}u(?i:{unit:04x})"
            for unit in memoryview(char.encode("utf-16-le", "surrogatepass")).cast("H")
        )
        in_address = "".join(
            f"%(?:25)*(?i:{byte:02x})" for byte in char.encode("utf-8", "surrogatepass")
        )
        # JSON puts a backslash before these alone; taken before another, it left half an escape.
        plain = (f"(?:{slashes})?" if char in '/"\\' else "") + re.escape(char)
        ways = [plain, escaped, in_address]
        if not char.isalnum():  # a page of an error writes these as entities
            ways.append(f"&#(?:0{{0,5}}{ord(char)}|(?i:x0{{0,5}}{ord(char):x}));")
        written.append(f"(?:{'|'.join(ways)})")
    return re.compile("".join(written).encode())


def _busy() -> _RefusalError:
    return _RefusalError(
        503,
        "the gateway serves as many calls as it may at once; send this one again",
        "busy",
        ((b"retry-after", b"1"),),
    )


def _unreachable(exc: httpx.HTTPError) -> _RefusalError:
    logger.warning("the provider could not be reached: %s", type(exc).__name__)
    return _RefusalError(
        502, f"the provider could not be reached ({type(exc).__name__})", "bad_upstream"
    )


def _text_and_mapping(body: dict[str, Any]) -> tuple[str, dict[str, str]]:
    """The text and the thread's mapping of a request of the extension API.

    A missing or null mapping is an empty one, the start of a thread. A refusal names what is
    wrong and never quotes a value, which may be personal data.

    Raises:
        _RefusalError: for a field the API does not take, a text that is not a string, or a
            mapping that is not one of tokens to the non-empty values they stand for.
    """
    unknown = sorted(set(body) - _EXTENSION_FIELDS)
    if unknown:
        message = "the extension API takes text and mapping only"
        if all(_FIELD_NAME.fullmatch(name) for name in unknown):
            message += f", not {', '.join(unknown)}"
        raise _RefusalError(400, message, "invalid_request")
    text = body.get("text")
    if not isinstance(text, str):
        raise _RefusalError(400, "text is a string, the text to mask or restore", "invalid_request")
    mapping = body.get("mapping")
    if mapping is None:
        return text, {}
    if not isinstance(mapping, dict):
        raise _RefusalError(
            400,
            "mapping is an object of tokens and the values they stand for, as the last mask of "
            "the thread answered it",
            "invalid_request",
        )
    for token, value in mapping.items():
        # As a mapping holds them: <OSOBA_1>, with no case, and a surname written alone under its
        # person's token, <OSOBA_1:nazwisko> or <OSOBA_1:nazwisko:celownik>, and a company's name
        # without its legal form, <FIRMA_1:nazwa>.
        if held_type(token) is None:
            raise _RefusalError(
                400,
                "every key of mapping is a token such as <OSOBA_1> or <OSOBA_1:nazwisko>",
                "invalid_request",
            )
        if not isinstance(value, str) or not value.strip():
            raise _RefusalError(
                400,
                "every value of mapping is the text its token stands for, never empty",
                "invalid_request",
            )
    return text, mapping


def _counted(text: str, mapping: Mapping[str, str]) -> dict[str, int]:
    """How many values of each type a masked text holds tokens of, as the log names them."""
    held = {token for token in tokens_written(text) if mapping.get(token, token) != token}
    return dict(Counter(type_of(token) or token for token in held))


def _returned(turn: MaskedTurn) -> dict[str, str]:
    """The call's mapping as a client gets it back: a token the client wrote itself is left out."""
    return {token: value for token, value in turn.mapping.items() if value != token}


def _with_mapping(answer: Any, turn: MaskedTurn) -> Any:
    """The provider's answer with the call's mapping under ``return_pii_map``."""
    return {**answer, "return_pii_map": _returned(turn)} if isinstance(answer, dict) else answer


#: What ends a line of an event stream, and nothing else does.
_LINE_END = re.compile(rb"\r\n|\n|\r")


async def _event_lines(chunks: AsyncIterable[bytes]) -> AsyncIterator[str]:
    """The lines of an event stream, however its bytes were cut into chunks.

    httpx's ``aiter_lines`` also ends a line at U+2028, U+2029 and U+0085, which JSON may hold as
    they are: an event with one was cut in two, and neither half was JSON to restore.
    """
    held: list[bytes] = []
    after_return = False
    begun = False
    async for chunk in chunks:
        if not chunk:
            continue
        if after_return and chunk.startswith(b"\n"):
            chunk = chunk[1:]  # the second half of a "\r\n" cut between two chunks
        after_return = chunk.endswith(b"\r")
        if not begun and held:
            chunk = b"".join([*held, chunk])  # the mark below may come in pieces
            held.clear()
        if not begun and len(chunk) < len(codecs.BOM_UTF8):
            held.append(chunk)
            continue
        if not begun:
            begun = True  # a stream may begin with a mark, which hid its first event
            chunk = chunk.removeprefix(codecs.BOM_UTF8)
        *lines, rest = _LINE_END.split(chunk)
        for line in lines:
            yield b"".join([*held, line]).decode("utf-8", "replace")
            held.clear()
        if rest:
            held.append(rest)
    if held:
        yield b"".join(held).decode("utf-8", "replace")


class _ChatEvents:
    """The event stream of a chat completion, restored event by event.

    The lines of an event wait for the blank line that ends it: one JSON object may be written in
    several ``data:`` lines, and what was held back may have to go before it as an event of its
    own. A mapping asked for goes last, before ``[DONE]``, in a chunk of its own with no choices,
    as the usage of a stream does: every event stays one JSON object.
    """

    def __init__(
        self,
        mapping: Mapping[str, str],
        returned: dict[str, str] | None = None,
        *,
        json_answer: bool = False,
    ) -> None:
        self._chat = ChatStream(mapping, json_answer=json_answer)
        self._returned = returned
        self._last: dict[str, Any] = {}
        self._waiting: list[str] = []

    def line(self, line: str) -> list[bytes]:
        """One line of the provider's stream, as what to send for it."""
        if line.startswith(":"):  # a comment, which keeps the connection open
            return [f"{line}\n".encode()]
        if not line:
            return [*self._event(), b"\n"]
        # Some servers leave out the blank line between two events. An event of many lines is
        # not looked at for that: joining and parsing all of it at each line took a minute for
        # 20,000 lines, with every other stream waiting.
        short = len(self._waiting) <= _LINES_OF_AN_UNSEPARATED_EVENT
        data = "\n".join(self._data(self._waiting)) if short and line.startswith("data:") else ""
        ended = data == "[DONE]" or (data and _parsed(data) is not None)
        out = [*self._event(), b"\n"] if ended else []
        self._waiting.append(line)
        return out

    @staticmethod
    def _data(lines: list[str]) -> list[str]:
        return [line[5:].removeprefix(" ") for line in lines if line.startswith("data:")]

    def _event(self) -> list[bytes]:
        """The event that has come, restored, without the blank line after it."""
        lines, self._waiting = self._waiting, []
        data = "\n".join(self._data(lines)).strip()
        if data == "[DONE]":
            return [*self._last_events(), b"data: [DONE]\n"]
        event = _parsed(data)
        if event is None:
            return [f"{line}\n".encode() for line in lines]
        return self._restored([line for line in lines if not line.startswith("data:")], event)

    def _restored(self, head: list[str], event: Any) -> list[bytes]:
        """An event restored, after its lines that hold no data."""
        if isinstance(event, dict):
            self._last = {key: event[key] for key in _CHUNK_HEAD if key in event}
        lines = [*head, f"data: {_dumps(self._chat.chunk(event))}"]
        return [f"{line}\n".encode() for line in lines]

    def end(self) -> list[bytes]:
        """What came without its blank line, what the stream still holds back, and the mapping."""
        rest = [*self._event(), b"\n"] if self._waiting else []
        return [*rest, *self._last_events()]

    def _last_events(self) -> list[bytes]:
        rest = self._chat.rest()
        out = [] if rest is None else [f"data: {_dumps(rest)}\n\n".encode()]
        if self._returned is not None:
            chunk = {**self._last, "choices": [], "return_pii_map": self._returned}
            out.append(f"data: {_dumps(chunk)}\n\n".encode())
            self._returned = None
        return out

    def broken_off(self) -> bytes:
        """The error a client of the API reads in a stream, for one that did not end."""
        error = {"message": _BROKEN_OFF, "type": "polanon_gateway_error", "code": "bad_upstream"}
        return f"data: {_dumps({'error': error})}\n\n".encode()


#: What a chunk of the mapping repeats of the provider's chunks, so a client that reads each as a
#: chat completion chunk finds its fields.
_CHUNK_HEAD = ("id", "object", "created", "model")
_BROKEN_OFF = "the provider broke off the answer, which is not whole"


class _ResponsesEvents(_ChatEvents):
    """The event stream of a Responses API answer, restored event by event."""

    #: The event that ends an answer, where a mapping asked for goes.
    _END = frozenset({"response.completed", "response.incomplete"})

    def __init__(
        self,
        mapping: Mapping[str, str],
        returned: dict[str, str] | None = None,
        *,
        json_answer: bool = False,
    ) -> None:
        super().__init__(mapping, returned)
        self._stream: ResponsesStream | MessagesStream = ResponsesStream(
            mapping, json_answer=json_answer
        )
        self._named = False

    def _restored(self, head: list[str], event: Any) -> list[bytes]:
        name = next((line[6:].strip() for line in head if line.startswith("event:")), None)
        self._named = self._named or name is not None
        events = self._stream.events(event)
        last = events[-1]
        if self._returned is not None and isinstance(last, dict) and last.get("type") in self._END:
            events[-1] = {**last, "return_pii_map": self._returned}
            self._returned = None
        rest = [f"{line}\n".encode() for line in head if not line.startswith("event:")]
        return [*rest, b"\n".join(self._written(item, name) for item in events)]

    def _last_events(self) -> list[bytes]:
        return [self._written(item) + b"\n" for item in self._stream.rest()]

    def _written(self, event: Any, came_as: str | None = None) -> bytes:
        """An event under its own name, or under the one it came with when it does not say it."""
        name = event.get("type") if isinstance(event, dict) and self._named else None
        head = f"event: {name or came_as}\n" if name or came_as else ""
        return f"{head}data: {_dumps(event)}\n".encode()

    def broken_off(self) -> bytes:
        error = {"type": "error", "code": "bad_upstream", "message": _BROKEN_OFF, "param": None}
        return f"event: error\ndata: {_dumps(error)}\n\n".encode()


class _MessagesEvents(_ResponsesEvents):
    """The event stream of an Anthropic Messages answer, restored event by event."""

    _END = frozenset({"message_stop"})

    def __init__(
        self,
        mapping: Mapping[str, str],
        returned: dict[str, str] | None = None,
        *,
        json_answer: bool = False,
    ) -> None:
        super().__init__(mapping, returned)
        self._stream = MessagesStream(mapping, json_answer=json_answer)

    def broken_off(self) -> bytes:
        error = {"type": "error", "error": {"type": "api_error", "message": _BROKEN_OFF}}
        return f"event: error\ndata: {_dumps(error)}\n\n".encode()


@dataclass(frozen=True)
class _Endpoint:
    """One endpoint of a provider the gateway masks: how, and how its answers are restored."""

    kind: Kind
    path: str
    restore: Callable[[MaskedTurn, Any], Any] | None = None
    events: type[_ChatEvents] | None = None


_ENDPOINTS = {
    f"/{endpoint.path}": endpoint
    for endpoint in (
        _Endpoint("chat", "chat/completions", restore_chat_response, _ChatEvents),
        _Endpoint("responses", "responses", restore_responses_response, _ResponsesEvents),
        _Endpoint("messages", "messages", restore_messages_response, _MessagesEvents),
        # The count of a request's tokens is asked masked too.
        _Endpoint("messages", "messages/count_tokens"),
        _Endpoint("embeddings", "embeddings"),
    )
}


def _parsed(data: str) -> Any:
    """The JSON of an event, or None for anything else, such as ``[DONE]``."""
    try:
        return json.loads(data)
    except (ValueError, RecursionError):
        return None


#: Characters some clients end a line at, written as escapes in an event, where only JSON's
#: strings can hold them.
_LINE_SEPARATORS = str.maketrans({char: f"\\u{ord(char):04x}" for char in "\u0085\u2028\u2029"})


def _too_deep() -> _RefusalError:
    return _RefusalError(400, "the request is nested too deeply; nothing was sent", "invalid_json")


def _dumps(value: Any) -> str:
    """A value as the JSON of one event of a stream, on one line for every client."""
    return sendable(json.dumps(value, ensure_ascii=False)).translate(_LINE_SEPARATORS)


def _asked(payload: dict[str, Any]) -> bytes:
    """The body of a call to the provider.

    Written here, since the HTTP client's own writer fails on the half of an emoji a tool cut.
    """
    try:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except ValueError:
        raise _RefusalError(
            400, "the request holds a number JSON does not have, such as 1e999", "invalid_json"
        ) from None
    return sendable(body).encode()


def _written(payload: Any) -> bytes:
    return sendable(json.dumps(payload, ensure_ascii=False)).encode()


async def _send_body(
    send: Send, status: int, body: bytes, headers: list[tuple[bytes, bytes]]
) -> None:
    """Send an answer in JSON, with the headers given besides its own."""
    own = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    await send({"type": "http.response.start", "status": status, "headers": [*headers, *own]})
    await send({"type": "http.response.body", "body": body})


async def _send_json(send: Send, status: int, payload: Any) -> None:
    await _send_body(send, status, _written(payload), [])


async def _send_error(send: Send, refusal: _RefusalError) -> None:
    error = {"message": refusal.message, "type": "polanon_gateway_error", "code": refusal.code}
    await _send_body(send, refusal.status, _written({"error": error}), list(refusal.headers))
