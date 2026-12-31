"""The local server the window talks to: this computer only, one page, one case at a time.

It listens on 127.0.0.1 alone, on a free port the system picks. Other programs and web pages on the
same computer can reach that address too, so nothing is answered without a secret made for the run:

* the page and its files lie under a random path, and every call needs a random token in a header.
  The token travels in the fragment of the address, which a browser never sends;
* a request has to name this very address in ``Host``, so a foreign name pointed at 127.0.0.1 (DNS
  rebinding) gets nowhere, and one that carries another page's ``Origin`` is refused;
* no answer allows another origin to read it, and the page itself may load and call nothing else;
* nothing about a request is logged, and an error is one of a few fixed words.
"""

from __future__ import annotations

import hmac
import json
import logging
import secrets
import shutil
import socket
import socketserver
import sys
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import TracebackType
from typing import Any
from urllib.parse import unquote

from polanon_desktop import _connections
from polanon_desktop.session import Engine, Session, TooManyFilesError

logger = logging.getLogger(__name__)

TOKEN_HEADER = "X-PolAnon-Token"  # noqa: S105 - the header's name, not a token
CASE_HEADER = "X-PolAnon-Case"
FILE_ID_HEADER = "X-PolAnon-File"
FILE_NAME_HEADER = "X-PolAnon-Name"
#: How many times the program has connected to another computer; the page shows it.
CONNECTIONS_HEADER = "X-PolAnon-Connections"

MAX_FILE_BYTES = 100 * 1024 * 1024
#: Text and lists of words come as JSON.
MAX_JSON_BYTES = 20 * 1024 * 1024
#: How long one call to /api/status waits for the model before it says "loading".
STATUS_WAIT = 20.0
#: How long a silent connection is kept.
IDLE_SECONDS = 120

#: The page may use its own files and call its own server, and nothing else. No script or style
#: stands in the page itself.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; "
    "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'"
)

_STATIC = Path(__file__).parent / "static"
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
        "tool.css": ui / "tool.css",
        "tool.js": ui / "tool.js",
        "engine-http.js": ui / "engine-http.js",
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
        self, *, language: str = "pl", load: Callable[[], Engine] = Engine, port: int = 0
    ) -> None:
        """Listen on 127.0.0.1 and start loading the engine in the background.

        Args:
            language: "pl" or "en", the language of the page.
            load: makes the engine; a test gives one of its own.
            port: 0 for a free port the system picks.
        """
        self.pages = _pages(language)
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
        self._http.app = self
        self.port: int = self._http.server_port
        self._threads = [
            threading.Thread(target=self._http.serve_forever, args=(0.1,), daemon=True),
            threading.Thread(target=self._load_engine, daemon=True),
        ]
        for thread in self._threads:
            thread.start()

    @property
    def address(self) -> str:
        """The server's own address, without its secrets."""
        return f"http://127.0.0.1:{self.port}"

    @property
    def url(self) -> str:
        """The address that opens the page. It holds the secrets of this run: never log it."""
        return f"{self.address}/{self.key}/#{self.token}"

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
        """Stop listening and delete the case with its files. A second call does nothing."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
        self._http.shutdown()
        self._http.server_close()
        with self._lock:
            session, self._session = self._session, None
        if session is not None:
            session.close()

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
        features = {"keep": True, "ner": engine.ner, "ocr": engine.ocr}
        return {"state": "ready", "version": engine.version, "features": features}

    def open_case(self) -> dict[str, Any]:
        """Start an empty case in place of the one before, whose files are deleted.

        One case at a time: two pages that shared one would take each other's labels, and an answer
        would come back with another person's name in it. The page opened last goes on.
        """
        if self.engine is None:
            raise _Refused(503, "loading")
        with self._lock:
            if self._closed:
                raise _Refused(503, "closed")
            before, self._session = self._session, Session(self.engine)
            self._case = secrets.token_urlsafe(16)
            case = self._case
        if before is not None:
            before.close()
        return {"case": case}

    def session(self, case: str) -> Session:
        """The open case, for the page that opened it."""
        with self._lock:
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
        self, status: int, kind: str, length: int, more: dict[str, str] | None = None
    ) -> None:
        self.send_response(status)
        headers = {
            "Content-Type": kind,
            "Content-Length": str(length),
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
        self._check_token()
        app = self.server.app
        job = self.path.removeprefix("/api/")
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
        except Exception as exc:
            # The message could quote the text or the document.
            logger.warning("a %s job failed (%s)", job, type(exc).__name__)
            raise _Refused(500, "failed") from None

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

    def _read_json(self) -> dict[str, Any]:
        length = self._length(MAX_JSON_BYTES)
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

    def _add_file(self, session: Session) -> None:
        length = self._length(MAX_FILE_BYTES)
        file_id = self.headers.get(FILE_ID_HEADER, "")
        name = unquote(self.headers.get(FILE_NAME_HEADER, ""), errors="replace")
        upload = session.upload_path()
        try:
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
            self._json(session.add_file(file_id, name, upload))
        finally:
            upload.unlink(missing_ok=True)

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
    "addFile": _Handler._add_file,
    "removeFile": _Handler._remove_file,
    "getFile": _Handler._get_file,
}
