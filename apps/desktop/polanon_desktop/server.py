"""The local server the window talks to: this computer only, one page, one case at a time.

It listens on 127.0.0.1 alone, on a free port the system picks. Other programs and web pages on the
same computer can reach that address too, so nothing is answered without a secret made for the run:

* the page and its files lie under a random path, and every call needs a random token in a header.
  The token travels in the fragment of the address, which a browser never sends. The default browser
  gets no token at all: its address stands among the arguments of a process, which others can read.
  It gets a ticket that works once and for a minute, and the page exchanges it for the token;
* a request has to name this very address in ``Host``, so a foreign name pointed at 127.0.0.1 (DNS
  rebinding) gets nowhere, and one that carries another page's ``Origin`` is refused;
* no answer allows another origin to read it, and the page itself may load and call nothing else;
* nothing about a request is logged, and an error is one of a few fixed words.
"""

from __future__ import annotations

import contextlib
import hmac
import json
import logging
import secrets
import shutil
import socket
import socketserver
import sys
import threading
import time
from collections.abc import Callable, Generator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import TracebackType
from typing import Any
from urllib.parse import unquote

from polanon_desktop import _connections
from polanon_desktop._workspace import Workspace
from polanon_desktop.chat import ChatError
from polanon_desktop.chat_api import ChatApi, Events
from polanon_desktop.session import (
    Engine,
    Session,
    SessionClosedError,
    TextTooLongError,
    TooManyFilesError,
)
from polanon_desktop.vault import Vault

logger = logging.getLogger(__name__)

TOKEN_HEADER = "X-PolAnon-Token"  # noqa: S105 - the header's name, not a token
CASE_HEADER = "X-PolAnon-Case"
FILE_ID_HEADER = "X-PolAnon-File"
FILE_NAME_HEADER = "X-PolAnon-Name"
CHAT_HEADER = "X-PolAnon-Chat"
#: How many times the program tried to reach another computer than the AI that is set up.
CONNECTIONS_HEADER = "X-PolAnon-Connections"

MAX_FILE_BYTES = 100 * 1024 * 1024
#: Text and lists of words come as JSON.
MAX_JSON_BYTES = 20 * 1024 * 1024
#: A ticket is sent without a token, so nothing longer is read.
MAX_TICKET_BYTES = 1024
#: How long one call to /api/status waits for the model before it says "loading".
STATUS_WAIT = 20.0
#: How long a silent connection is kept.
IDLE_SECONDS = 120
#: How long what is left of a refused request is thrown away, so that the answer arrives.
LINGER_SECONDS = 1.0
#: How long the address given to the default browser works. A browser that is not running yet can
#: take half a minute to open on a slow computer.
TICKET_SECONDS = 60.0

#: The page may use its own files and call its own server, and nothing else. No script or style
#: stands in the page itself.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; "
    "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'"
)

_STATIC = Path(__file__).parent / "static"
#: The files of the page that are in apps/ui.
_SHARED = (
    "tool.css",
    "tool.js",
    "engine-http.js",
    "chat.css",
    "chat.js",
    "chat-text.js",
    "markdown.js",
)
_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
}


def ui_folder() -> Path:
    """Where the shared interface is: in the package once installed, in apps/ui in a checkout.

    Raises:
        FileNotFoundError: when it is in neither place.
    """
    here = Path(__file__).resolve()
    for folder in (here.parent / "ui", here.parents[2] / "ui"):
        if (folder / "tool.js").is_file():
            return folder
    raise FileNotFoundError("the interface of PolAnon Desktop is missing from this installation")


def _pages(language: str) -> dict[str, Path]:
    """Every file the server gives out, by name. A path that is not a key here does not exist."""
    ui = ui_folder()
    return {
        "": _STATIC / ("en.html" if language == "en" else "index.html"),
        "app.css": _STATIC / "app.css",
        "icon.svg": _STATIC / "icon.svg",
        **{name: ui / name for name in _SHARED},
    }


#: The page that turns a ticket into a token. It holds no secret, so its address is no secret.
_ENTRANCE = {
    "/start/": _STATIC / "start.html",
    "/start/start.js": _STATIC / "start.js",
}


class _Refused(Exception):  # noqa: N818 - an answer, not a fault
    """A request that is not served, with the status and the one word it gets."""

    def __init__(self, status: int, word: str) -> None:
        super().__init__(word)
        self.status = status
        self.word = word


class _HTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this option lets a second program take a port that is already in use.
    allow_reuse_address = sys.platform != "win32"
    app: Server

    def __init__(self, *arguments: Any) -> None:
        self._open: set[socket.socket] = set()
        self._open_lock = threading.Lock()
        super().__init__(*arguments)

    def process_request(self, request: Any, client_address: Any) -> None:
        with self._open_lock:
            self._open.add(request)
        super().process_request(request, client_address)

    def shutdown_request(self, request: Any) -> None:
        with self._open_lock:
            self._open.discard(request)
        super().shutdown_request(request)

    def hang_up(self) -> None:
        """End every connection, so that none goes on writing an upload to the disk."""
        with self._open_lock:
            for request in self._open:
                # The other side may have gone already.
                with contextlib.suppress(OSError):
                    request.shutdown(socket.SHUT_RDWR)
                    if sys.platform == "win32":
                        # There a thread that waits for more goes on waiting until it is closed.
                        socket.close(request.detach())

    def server_bind(self) -> None:
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        # HTTPServer would look the computer's name up here, which may ask a DNS server.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Say nothing: a window closed in the middle of an answer is no news, nor is its data."""


class Server:
    """The server of one run of the app, with its engine and the case that is open."""

    def __init__(
        self,
        *,
        language: str = "pl",
        load: Callable[[], Engine] = Engine,
        port: int = 0,
        data: Path | None = None,
        vault: Vault | None = None,
    ) -> None:
        """Listen on 127.0.0.1 and start loading the engine in the background.

        Args:
            language: "pl" or "en", the language of the page.
            load: makes the engine; a test gives one of its own.
            port: 0 for a free port the system picks.
            data: the folder for the settings and the conversations; without one they are in the
                temporary folder of the run, and go with it.
            vault: where the keys are kept; in memory by default.
        """
        self.pages = _pages(language)
        self._language = language
        self._ticket, self._ticket_until = "", 0.0
        self.key = secrets.token_urlsafe(24)
        self.token = secrets.token_urlsafe(32)
        self.engine: Engine | None = None
        self.failed = False
        self.loaded = threading.Event()
        self._load = load
        self._lock = threading.Lock()
        self._session: Session | None = None
        self._case = ""
        self._closed = False
        self._http = _HTTPServer(("127.0.0.1", port), _Handler)
        self._workspace = Workspace()
        self.chat = ChatApi(
            data or self._workspace.folder / "data",
            vault or Vault(),
            language,
            self._loaded_engine,
            self._speak,
        )
        self._http.app = self
        self.port: int = self._http.server_port
        self._threads = [
            threading.Thread(target=self._http.serve_forever, args=(0.1,), daemon=True),
            threading.Thread(target=self._load_engine, daemon=True),
        ]
        for thread in self._threads:
            thread.start()

    def _loaded_engine(self) -> Engine:
        if self.engine is None:
            raise ChatError(503, "loading")
        return self.engine

    def _speak(self, language: str) -> None:
        self._language = language
        self.pages = _pages(language)

    def page_opened(self) -> None:
        """Leave a mark that the page's script has run: packaging/smoke.py waits for it."""
        (self._workspace.folder / "page-opened").touch()

    def upload_path(self) -> Path:
        """A new place in the run's directory to write a file of a conversation to."""
        return self._workspace.folder / f"chat-{secrets.token_hex(8)}"

    @property
    def address(self) -> str:
        """The server's own address, without its secrets."""
        return f"http://127.0.0.1:{self.port}"

    @property
    def url(self) -> str:
        """The address that opens the page. It holds the secrets of this run: never log it."""
        return f"{self.address}/{self.key}/#{self.token}"

    def browser_url(self) -> str:
        """An address for the default browser: it opens the page once, within a minute."""
        with self._lock:
            self._ticket = secrets.token_urlsafe(32)
            self._ticket_until = time.monotonic() + TICKET_SECONDS
            return f"{self.address}/start/#{self._ticket}"

    def enter(self, ticket: str) -> dict[str, str]:
        """Take a ticket, which is dead from then on, for the secrets of the run."""
        with self._lock:
            valid = bool(self._ticket) and time.monotonic() < self._ticket_until
            if not valid or not _same(ticket, self._ticket):
                raise _Refused(401, "ticket")
            self._ticket = ""
        return {"page": f"/{self.key}/", "token": self.token}

    def __enter__(self) -> Server:
        """Return the server itself."""
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Stop the server."""
        self.close()

    def close(self) -> None:
        """Stop listening and delete the case with its files. A second call does nothing.

        A job that is masking is not waited for. It cannot write any more, and its thread ends with
        the program.
        """
        with self._lock:
            if self._closed:
                return
            self._closed = True
        self.chat.close()
        self._http.shutdown()
        self._http.server_close()
        self._http.hang_up()
        with self._lock:
            session, self._session = self._session, None
        if session is not None:
            session.close()
        self._workspace.close()

    def _load_engine(self) -> None:
        try:
            self.engine = self._load()
        except Exception as exc:
            logger.error("PolAnon did not start (%s)", type(exc).__name__)
            self.failed = True
        self.loaded.set()

    def status(self) -> dict[str, Any]:
        """Whether PolAnon has loaded, and what it can do here."""
        self.loaded.wait(STATUS_WAIT)
        engine = self.engine
        if self.failed:
            return {"state": "failed"}
        if engine is None:
            return {"state": "loading"}
        features = {"keep": True, "clear": True, "ner": engine.ner, "ocr": engine.ocr}
        return {"state": "ready", "version": engine.version, "features": features}

    def open_case(self) -> dict[str, Any]:
        """Start an empty case in place of the one before, whose files are deleted.

        One case at a time: two pages that shared one would take each other's labels, and an answer
        would come back with another person's name in it. The page opened last goes on.
        """
        if self.engine is None:
            raise _Refused(503, "loading")
        with self._lock:
            before, self._session = self._session, self._new_session(self.engine)
            self._case = secrets.token_urlsafe(16)
            case = self._case
        if before is not None:
            before.close()
        return {"case": case}

    def _new_session(self, engine: Engine) -> Session:
        if self._closed:
            raise _Refused(503, "closed")
        return Session(engine, self._workspace.folder, self._language)

    def clear_case(self, session: Session) -> dict[str, Any]:
        """Start the case of a page again: no text, no files, no words, and labels from one."""
        if self.engine is None:
            raise _Refused(503, "loading")
        with self._lock:
            if self._session is not session:
                raise _Refused(409, "replaced")
            self._session = fresh = self._new_session(self.engine)
        session.close()
        return fresh.files()

    def session(self, case: str) -> Session:
        """The open case, for the page that opened it."""
        with self._lock:
            if self._closed:
                raise _Refused(503, "closed")
            if self._session is None or not _same(case, self._case):
                raise _Refused(409, "replaced")
            return self._session


def _same(given: str, expected: str) -> bool:
    return hmac.compare_digest(given.encode("utf-8", "replace"), expected.encode())


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = IDLE_SECONDS
    server: _HTTPServer

    # ---------- What is said, and what is not ----------

    def version_string(self) -> str:
        return "PolAnon"

    def log_message(self, format: str, *args: Any) -> None:
        """Log nothing: the address holds the run's secret."""

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        """Answer a request http.server itself cannot read, without quoting it back."""
        self.close_connection = True
        self._answer(code, "application/json", b'{"error": "bad_request"}')

    def _answer(
        self, status: int, kind: str, body: bytes = b"", more: dict[str, str] | None = None
    ) -> None:
        self._head(status, kind, len(body), more)
        if self.command != "HEAD":
            self.wfile.write(body)

    def _head(
        self, status: int, kind: str, length: int | None, more: dict[str, str] | None = None
    ) -> None:
        """Write the head of an answer. Without a length the body comes in chunks."""
        self.send_response(status)
        size = ("Transfer-Encoding", "chunked") if length is None else ("Content-Length", length)
        headers = {
            "Content-Type": kind,
            size[0]: str(size[1]),
            # Nothing of the page, least of all a masked file, stays in the browser's cache.
            "Cache-Control": "no-store",
            "Content-Security-Policy": CONTENT_SECURITY_POLICY,
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Cross-Origin-Opener-Policy": "same-origin",
            CONNECTIONS_HEADER: str(_connections.count()),
            **(more or {}),
        }
        if self.close_connection:
            headers["Connection"] = "close"
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()

    def _json(self, value: object, status: int = 200) -> None:
        body = json.dumps(value, ensure_ascii=False).encode("utf-8", "surrogatepass")
        self._answer(status, "application/json; charset=utf-8", body)

    # ---------- Requests ----------

    def do_GET(self) -> None:
        self._serve(self._get)

    def do_POST(self) -> None:
        self._serve(self._post)

    def _not_allowed(self) -> None:
        def refuse() -> None:
            raise _Refused(405, "method")

        self._serve(refuse)

    do_HEAD = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_TRACE = do_CONNECT = _not_allowed

    def _serve(self, answer: Callable[[], None]) -> None:
        self._body_read = False
        try:
            self._check_address()
            answer()
        except _Refused as refused:
            # A body nobody read would be taken for the next request.
            if not self._body_read and self._announces_a_body():
                self.close_connection = True
            more = {"Allow": "GET, POST"} if refused.status == 405 else None
            body = json.dumps({"error": refused.word}).encode()
            self._answer(refused.status, "application/json", body, more)
            if self.close_connection and not self._body_read and self._announces_a_body():
                self._linger()

    def _linger(self) -> None:
        """Let the other side read the answer before a connection with an unread body is closed.

        Closed at once it would be reset, and Windows then drops an answer nobody has read yet.
        """
        until = time.monotonic() + LINGER_SECONDS
        with contextlib.suppress(OSError):
            self.connection.shutdown(socket.SHUT_WR)
            while (left := until - time.monotonic()) > 0:
                self.connection.settimeout(left)
                if not self.connection.recv(64 * 1024):
                    return

    def _announces_a_body(self) -> bool:
        return "Transfer-Encoding" in self.headers or self.headers.get("Content-Length", "0") != "0"

    def _check_address(self) -> None:
        port = self.server.server_port
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        given = self.headers.get_all("Host") or []
        if len(given) != 1 or given[0].strip().lower() not in hosts:
            raise _Refused(403, "host")
        own = f"http://{given[0].strip().lower()}"
        if any(origin.strip().lower() != own for origin in self.headers.get_all("Origin") or []):
            raise _Refused(403, "origin")

    def _check_token(self) -> None:
        if not _same(self.headers.get(TOKEN_HEADER, ""), self.server.app.token):
            raise _Refused(401, "token")

    def _get(self) -> None:
        app = self.server.app
        if self.path == "/api/status":
            self._check_token()
            self._json(app.status())
            return
        entrance = _ENTRANCE.get(self.path)
        if entrance is not None:
            self._answer(200, _TYPES[entrance.suffix], entrance.read_bytes())
            return
        # The path is compared, never opened: it can name nothing outside the list of pages.
        _, _, rest = self.path.partition("/")
        key, slash, name = rest.partition("/")
        page = app.pages.get(name) if slash and _same(key, app.key) else None
        if page is None:
            raise _Refused(404, "not_found")
        kind = _TYPES[page.suffix]
        self._answer(200, kind, page.read_bytes())

    def _post(self) -> None:
        if not self.path.startswith("/api/"):
            raise _Refused(404, "not_found")
        app = self.server.app
        if self.path == "/api/enter":
            self._json(app.enter(str(self._read_json(MAX_TICKET_BYTES).get("ticket"))))
            return
        self._check_token()
        job = self.path.removeprefix("/api/")
        if job.startswith("chat/"):
            self._chat(job.removeprefix("chat/"))
            return
        if job == "open":
            self._read_json()
            self._json(app.open_case())
            return
        handler = _JOBS.get(job)
        if handler is None:
            raise _Refused(404, "unknown_job")
        session = app.session(self.headers.get(CASE_HEADER, ""))
        try:
            handler(self, session)
        except (_Refused, ConnectionError, TimeoutError):
            raise
        except TooManyFilesError:
            raise _Refused(409, "too_many") from None
        except TextTooLongError:
            raise _Refused(413, "text_too_long") from None
        except SessionClosedError:
            # Closed under the job: with the program, or by a page that took over.
            app.session(self.headers.get(CASE_HEADER, ""))
            raise _Refused(409, "replaced") from None
        except Exception as exc:
            # The message could quote the text or the document.
            logger.warning("a %s job failed (%s)", job, type(exc).__name__)
            raise _Refused(500, "failed") from None

    # ---------- The chat ----------

    def _chat(self, job: str) -> None:
        """Run a job of the chat. Its refusals are words as well, with what the provider said."""
        api = self.server.app.chat
        try:
            if job == "attach":
                self._json(self._attached(api))
                return
            result = api.run(job, self._read_json())
            if job == "state":
                self.server.app.page_opened()
            if isinstance(result, dict):
                self._json(result)
            else:
                self._stream(result)
        except (_Refused, ConnectionError, TimeoutError):
            raise
        except ChatError as exc:
            if self.server.app._closed:
                raise _Refused(503, "closed") from None
            self._json({"error": exc.word, "said": exc.said}, exc.status)
        except Exception as exc:
            # The message could quote the conversation.
            logger.warning("a %s job of the chat failed (%s)", job, type(exc).__name__)
            raise _Refused(500, "failed") from None

    def _attached(self, api: ChatApi) -> dict[str, Any]:
        length = self._length(MAX_FILE_BYTES)
        name = unquote(self.headers.get(FILE_NAME_HEADER, ""), errors="replace")
        upload = self.server.app.upload_path()
        try:
            self._receive(upload, length)
            return api.attach(self.headers.get(CHAT_HEADER, ""), name, upload)
        finally:
            upload.unlink(missing_ok=True)

    def _stream(self, events: Events) -> None:
        """Write events as they come, a line of JSON each."""
        try:
            # Started before anything is written: from here on closing them ends the conversation's
            # turn, also when the page is gone.
            event: dict[str, Any] | None = next(events, None)
            self._head(200, "application/x-ndjson; charset=utf-8", None)
            while event is not None:
                line = json.dumps(event, ensure_ascii=False).encode("utf-8", "replace") + b"\n"
                self.wfile.write(b"%x\r\n%s\r\n" % (len(line), line))
                event = next(events, None)
            self.wfile.write(b"0\r\n\r\n")
        except Exception:
            # Half an answer was written already: no other can follow it.
            self.close_connection = True
            if not isinstance(events, Generator):
                raise
            events.close()
            raise ConnectionAbortedError from None

    # ---------- Bodies ----------

    def _length(self, limit: int) -> int:
        if "Transfer-Encoding" in self.headers:
            raise _Refused(411, "length")
        given = self.headers.get("Content-Length", "")
        if not (given.isascii() and given.isdigit()):
            raise _Refused(411, "length")
        # Compared by length first: int() of a number of thousands of digits raises.
        if len(given) > 12 or int(given) > limit:
            raise _Refused(413, "too_large")
        return int(given)

    def _read_json(self, limit: int = MAX_JSON_BYTES) -> dict[str, Any]:
        length = self._length(limit)
        body = self.rfile.read(length)
        self._body_read = True
        try:
            value = json.loads(body)
        except (ValueError, RecursionError):
            raise _Refused(400, "json") from None
        if not isinstance(value, dict):
            raise _Refused(400, "json")
        return value

    def _text(self) -> str:
        text = self._read_json().get("text")
        if not isinstance(text, str):
            raise _Refused(400, "json")
        return text

    def _words(self, field: str) -> list[object]:
        words = self._read_json().get(field)
        if not isinstance(words, list):
            raise _Refused(400, "json")
        return words

    # ---------- Jobs: the names and the results the browser tool's worker has ----------

    def _mask(self, session: Session) -> None:
        self._json(session.mask(self._text()))

    def _restore(self, session: Session) -> None:
        self._json(session.restore(self._text()))

    def _terms(self, session: Session) -> None:
        self._json(session.set_terms(self._words("terms")))

    def _keep(self, session: Session) -> None:
        self._json(session.set_kept(self._words("words")))

    def _settle(self, session: Session) -> None:
        self._read_json()
        self._json(session.settle())

    def _clear(self, session: Session) -> None:
        self._read_json()
        self._json(self.server.app.clear_case(session))

    def _add_file(self, session: Session) -> None:
        length = self._length(MAX_FILE_BYTES)
        file_id = self.headers.get(FILE_ID_HEADER, "")
        name = unquote(self.headers.get(FILE_NAME_HEADER, ""), errors="replace")
        upload = session.upload_path()
        try:
            self._receive(upload, length)
            self._json(session.add_file(file_id, name, upload))
        finally:
            upload.unlink(missing_ok=True)

    def _receive(self, upload: Path, length: int) -> None:
        """Write the body of a request to a file."""
        with upload.open("wb") as target:
            left = length
            while left:
                piece = self.rfile.read(min(left, 1024 * 1024))
                if not piece:
                    self.close_connection = True
                    raise _Refused(400, "cut_short")
                target.write(piece)
                left -= len(piece)
        self._body_read = True

    def _remove_file(self, session: Session) -> None:
        self._json(session.remove_file(str(self._read_json().get("fid"))))

    def _get_file(self, session: Session) -> None:
        path = session.masked_file(str(self._read_json().get("fid")))
        if path is None:
            raise _Refused(404, "no_file")
        with path.open("rb") as source:
            size = path.stat().st_size
            self._head(200, "application/octet-stream", size)
            shutil.copyfileobj(source, self.wfile)


_JOBS: dict[str, Callable[[_Handler, Session], None]] = {
    "mask": _Handler._mask,
    "restore": _Handler._restore,
    "terms": _Handler._terms,
    "keep": _Handler._keep,
    "settle": _Handler._settle,
    "clear": _Handler._clear,
    "addFile": _Handler._add_file,
    "removeFile": _Handler._remove_file,
    "getFile": _Handler._get_file,
}
