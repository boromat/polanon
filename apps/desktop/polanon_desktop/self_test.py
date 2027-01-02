"""``--self-test``: the whole app without a window, over its own HTTP API, with invented data."""

from __future__ import annotations

import http.client
import io
import json
import sys
import tempfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import quote, urlsplit

from polanon_desktop import _connections
from polanon_desktop.server import (
    CASE_HEADER,
    FILE_ID_HEADER,
    FILE_NAME_HEADER,
    TOKEN_HEADER,
    Server,
)
from polanon_desktop.storage import History
from polanon_desktop.vault import Vault, system_store

#: The town proves that the model reads: after "spotkanie w" no rule takes it for a place.
_TEXT = "Jan Kowalski, PESEL 50810112354. Spotkanie w Gdańsku."
_SECRETS = ("Kowalski", "50810112354", "Gdańsk")


class Client:
    """What the page's script does, for the self-test and the tests: it calls the server's API."""

    def __init__(self, server: Server) -> None:
        """Talk to `server` with its token; :meth:`open` starts a case."""
        self.host = urlsplit(server.address).netloc
        self.headers = {TOKEN_HEADER: server.token}

    def request(
        self, method: str, path: str, body: bytes = b"", headers: dict[str, str] | None = None
    ) -> tuple[int, dict[str, str], bytes]:
        """Send one request and return the status, the headers and the body of the answer."""
        connection = http.client.HTTPConnection(self.host, timeout=120)
        try:
            connection.request(method, path, body or None, {**self.headers, **(headers or {})})
            answer = connection.getresponse()
            return answer.status, dict(answer.getheaders()), answer.read()
        finally:
            connection.close()

    def job(self, name: str, **fields: object) -> Any:
        """Run one job and return its result.

        Raises:
            RuntimeError: with the server's word for what went wrong.
        """
        status, _, body = self.request("POST", f"/api/{name}", json.dumps(fields).encode())
        return self._result(status, body)

    def add_file(self, file_id: str, name: str, body: bytes) -> Any:
        """Add a file to the case."""
        headers = {FILE_ID_HEADER: file_id, FILE_NAME_HEADER: quote(name)}
        # A request with no body at all has no length, and an empty file is a file.
        headers["Content-Length"] = str(len(body))
        status, _, answer = self.request("POST", "/api/addFile", body, headers)
        return self._result(status, answer)

    def get_file(self, file_id: str) -> bytes:
        """Return the masked copy of a file."""
        status, _, body = self.request(
            "POST", "/api/getFile", json.dumps({"fid": file_id}).encode()
        )
        if status != 200:
            self._result(status, body)
        return body

    def open(self) -> dict[str, Any]:
        """Wait until PolAnon has loaded, start a case, and return the server's status."""
        while True:
            status: dict[str, Any] = self._result(*self.request("GET", "/api/status")[::2])
            if status["state"] != "loading":
                break
        if status["state"] == "ready":
            self.headers[CASE_HEADER] = self.job("open")["case"]
        return status

    @staticmethod
    def _result(status: int, body: bytes) -> Any:
        value = json.loads(body)
        if status != 200:
            raise RuntimeError(value["error"])
        return value


def _docx() -> bytes:
    from docx import Document

    document = Document()
    paragraph = document.add_paragraph("Zleceniobiorca: ")
    paragraph.add_run("Jan Kowalski").bold = True
    paragraph.add_run(", PESEL 50810112354. Spotkanie w Gdańsku.")
    held = io.BytesIO()
    document.save(held)
    return held.getvalue()


class _InventedAI(BaseHTTPRequestHandler):
    """Answers with the text it was sent, and remembers that."""

    received: ClassVar[list[str]] = []

    def log_message(self, format: str, *args: Any) -> None:
        """Log nothing."""

    def _answer(self, kind: str, body: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        """List one model."""
        self._answer("application/json", b'{"data": [{"id": "invented"}]}')

    def do_POST(self) -> None:
        """Stream the last message back, a few characters at a time."""
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        self.received.append(body)
        text = json.loads(body)["messages"][-1]["content"]
        events: list[dict[str, Any]] = [
            {"delta": {"content": text[i : i + 3]}} for i in range(0, len(text), 3)
        ]
        events.append({"delta": {}, "finish_reason": "stop"})
        lines = "".join(f"data: {json.dumps({'choices': [event]})}\n\n" for event in events)
        self._answer("text/event-stream", lines.encode())


def _gateway_problems(client: Client) -> list[str]:
    """Send what another tool would through the gateway, to the same invented AI."""
    gateway = client.job("chat/gatewayStart", provider="custom")
    body = {"model": "invented", "stream": True, "messages": [{"role": "user", "content": _TEXT}]}
    headers = {"Authorization": f"Bearer {gateway['key']}", "Content-Type": "application/json"}
    connection = http.client.HTTPConnection("127.0.0.1", gateway["port"], timeout=120)
    try:
        connection.request("POST", "/v1/chat/completions", json.dumps(body).encode(), headers)
        lines = connection.getresponse().read().decode().splitlines()
    finally:
        connection.close()
        client.job("chat/gatewayStop")
    events = [json.loads(line[6:]) for line in lines if line.startswith("data: {")]
    said = "".join(
        choice["delta"].get("content") or "" for e in events for choice in e.get("choices", [])
    )
    found = []
    if not _InventedAI.received or any(s in _InventedAI.received[-1] for s in _SECRETS):
        found.append("the AI did not get a masked message through the gateway")
    if said != _TEXT:
        found.append("the answer did not come back through the gateway with the real data")
    return found


def _chat_problems(client: Client) -> list[str]:
    """Connect an invented AI on this computer, and talk to it."""
    found = []
    with ThreadingHTTPServer(("127.0.0.1", 0), _InventedAI) as provider:
        threading.Thread(target=provider.serve_forever, args=(0.05,), daemon=True).start()
        base = f"http://127.0.0.1:{provider.server_port}/v1"
        account = {"provider": "custom", "key": "", "base": base}
        client.job("chat/check", **account)
        client.job("chat/save", model="invented", **account)
        to = {"provider": "custom", "model": "invented", "id": client.job("chat/new")["id"]}
        ready = client.job("chat/prepare", text=_TEXT, **to)
        fields = json.dumps({**to, "prepared": ready["prepared"]}).encode()
        answer = client.request("POST", "/api/chat/send", fields)[2]
        found += _gateway_problems(client)
        provider.shutdown()
    events = [json.loads(line) for line in answer.splitlines()]
    if not _InventedAI.received or any(s in _InventedAI.received[-1] for s in _SECRETS):
        found.append("the AI did not get a masked message")
    if "".join(p[0] for e in events for p in e.get("segments", [])) != _TEXT:
        found.append("the answer of the AI did not come back with the real data")
    return found


class _Kept:
    """A credential store for the test, in memory."""

    def __init__(self) -> None:
        self.secrets: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.secrets.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.secrets[service, username] = password

    def delete_password(self, service: str, username: str) -> None:
        del self.secrets[service, username]


def _history_problems() -> list[str]:
    """Write a conversation, encrypted, and read it back."""
    vault = Vault("self-test", _Kept())
    with tempfile.TemporaryDirectory() as made:
        history = History(Path(made) / "data", vault)
        history.save("a", {"title": _TEXT}, {"text": _TEXT})
        history.close()
        written = (Path(made) / "data" / "history.sqlite3").read_bytes()
        again = History(Path(made) / "data", vault)
        back = again.body("a")
        again.close()
    found = [] if back == {"text": _TEXT} else ["a saved conversation did not come back"]
    if any(secret.encode() in written for secret in _SECRETS):
        found.append("a saved conversation is not encrypted")
    # Linux may have none; a program for Windows or macOS without it was built wrong.
    if sys.platform in ("win32", "darwin") and system_store() is None:
        found.append("the credential store of the system was not found")
    return found


def _problems(server: Server) -> list[str]:
    client = Client(server)
    status = client.open()
    if status["state"] != "ready":
        return ["PolAnon did not load"]
    found = []
    if not status["features"]["ner"]:
        found.append("the language model is not active")
    listed = client.add_file("f1", "umowa.docx", _docx())["files"][0]
    if listed["error"]:
        found.append(f"the DOCX file was refused: {listed['error']}")
    else:
        with zipfile.ZipFile(io.BytesIO(client.get_file("f1"))) as archive:
            inside = "".join(archive.read(n).decode("utf-8", "replace") for n in archive.namelist())
        if any(secret in inside for secret in _SECRETS) or "OSOBA_1" not in inside:
            found.append("the DOCX file was not masked")
    masked = client.job("mask", text=_TEXT)["masked"]
    if any(secret in masked for secret in _SECRETS):
        found.append("the text was not masked")
    back = "".join(piece for piece, _ in client.job("restore", text=masked))
    if back != _TEXT:
        found.append("the text did not come back")
    found += _chat_problems(client)
    found += _history_problems()
    if _connections.count():
        found.append("the program connected to another computer")
    return found


def run() -> int:
    """Run the test, print one line and return the exit code."""
    with Server() as server:
        try:
            found = _problems(server)
        except Exception as exc:
            found = [type(exc).__name__]
        version = server.engine.version if server.engine else "?"
    line = "PolAnon Desktop self-test: "
    line += f"FAILED: {'; '.join(found)}" if found else f"ok (polanon {version}, language model on)"
    if sys.stdout is not None:
        print(line, flush=True)
    return 1 if found else 0
