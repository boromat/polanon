"""``--self-test``: the whole app without a window, over its own HTTP API, with invented data."""

from __future__ import annotations

import http.client
import io
import json
import sys
import zipfile
from typing import Any
from urllib.parse import quote, urlsplit

from polanon_desktop import _connections
from polanon_desktop.server import (
    CASE_HEADER,
    FILE_ID_HEADER,
    FILE_NAME_HEADER,
    TOKEN_HEADER,
    Server,
)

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
