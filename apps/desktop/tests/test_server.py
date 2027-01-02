"""The local server: who it answers, what it refuses, and what it never says."""

import contextlib
import http.client
import json
import logging
import os
import signal
import socket
import subprocess
import sys
import threading
import time

import pytest
from conftest import SECRETS

from polanon_desktop import _connections, _language, _workspace, window
from polanon_desktop import server as module
from polanon_desktop.__main__ import main
from polanon_desktop.self_test import Client
from polanon_desktop.server import (
    CASE_HEADER,
    FILE_ID_HEADER,
    FILE_NAME_HEADER,
    TOKEN_HEADER,
    Server,
)

JOBS = (
    "mask",
    "restore",
    "terms",
    "keep",
    "settle",
    "clear",
    "addFile",
    "removeFile",
    "getFile",
    "open",
)
TEXT = json.dumps({"text": "Jan Kowalski"}).encode()


def raw(server, data):
    """Send bytes as they are and return everything that comes back."""
    with socket.create_connection(("127.0.0.1", server.port), timeout=10) as connection:
        connection.sendall(data)
        connection.shutdown(socket.SHUT_WR)
        got = b""
        while piece := connection.recv(65536):
            got += piece
    return got


def with_headers(server, headers, method="POST", path="/api/mask", body=TEXT):
    """One request with exactly these headers and no others."""
    connection = http.client.HTTPConnection("127.0.0.1", server.port, timeout=10)
    connection.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    for name, value in {"Content-Length": str(len(body)), **headers}.items():
        connection.putheader(name, value)
    connection.endheaders(body)
    answer = connection.getresponse()
    got = answer.status, json.loads(answer.read() or b"{}")
    connection.close()
    return got


# ---------- The secrets of the run ----------


@pytest.mark.parametrize("job", JOBS)
def test_nothing_is_done_without_the_token(server, client, job):
    for token in ({}, {TOKEN_HEADER: ""}, {TOKEN_HEADER: "wrong"}, {TOKEN_HEADER: "ż"}):
        host = {"Host": f"127.0.0.1:{server.port}", CASE_HEADER: client.headers[CASE_HEADER]}
        sent = {name: value.encode("utf-8") for name, value in {**host, **token}.items()}
        assert with_headers(server, sent, path=f"/api/{job}") == (401, {"error": "token"})
    assert client.job("mask", text="x")["masked"] == "x", "the case is still there"


def test_the_status_needs_the_token_too(server, client):
    client.headers.pop(TOKEN_HEADER)
    assert client.request("GET", "/api/status")[0] == 401


def test_the_page_is_only_under_the_secret_path(server, client):
    client.headers.clear()
    status, headers, body = client.request("GET", f"/{server.key}/")
    assert status == 200
    assert headers["Content-Type"].startswith("text/html")
    assert b'<html lang="pl">' in body
    for path in ("/", "/index.html", "/tool.js", f"/{server.key}", f"/{server.key[:-1]}/", "//"):
        assert client.request("GET", path)[0] == 404, path


def test_two_runs_share_no_secret(server, engine):
    with Server(load=lambda: engine) as other:
        assert len({server.key, server.token, other.key, other.token}) == 4
        assert min(len(server.key), len(server.token)) >= 32


@pytest.mark.parametrize(
    "path",
    [
        "../polanon_desktop/server.py",
        "..%2fserver.py",
        "%2e%2e/server.py",
        "..\\server.py",
        "static/index.html",
        "index.html",
        "tool.js/",
        "tool.js?x=1",
        "/etc/passwd",
        "C:/Windows/win.ini",
        "icon.svg%00.html",
    ],
)
def test_no_path_leads_out_of_the_page(server, client, path):
    assert client.request("GET", f"/{server.key}/{path}")[0] == 404


# ---------- Other pages and other names ----------


@pytest.mark.parametrize(
    "host",
    [
        "example.com",
        "example.com:{port}",
        "127.0.0.1",
        "localhost",
        "127.0.0.1:1",
        "[::1]:{port}",
        "",
    ],
)
def test_a_foreign_host_is_refused(server, host):
    sent = {"Host": host.format(port=server.port), TOKEN_HEADER: server.token}
    assert with_headers(server, sent) == (403, {"error": "host"})
    assert with_headers(server, sent, "GET", f"/{server.key}/", b"")[0] == 403


def test_a_request_without_a_host_or_with_two_is_refused(server):
    assert with_headers(server, {TOKEN_HEADER: server.token}) == (403, {"error": "host"})
    here = f"Host: 127.0.0.1:{server.port}\r\n".encode()
    answer = raw(server, b"GET /api/status HTTP/1.1\r\n" + here + b"Host: example.com\r\n\r\n")
    assert answer.startswith(b"HTTP/1.1 403")


@pytest.mark.parametrize(
    "origin",
    [
        "https://example.com",
        "null",
        "http://127.0.0.1",
        "http://localhost:{port}",
        "https://127.0.0.1:{port}",
    ],
)
def test_a_foreign_origin_is_refused(server, client, origin):
    headers = {"Origin": origin.format(port=server.port)}
    status, _, body = client.request("POST", "/api/mask", TEXT, headers)
    assert (status, json.loads(body)) == (403, {"error": "origin"})


def test_the_page_itself_is_let_in_under_both_names(server, client):
    for name in ("127.0.0.1", "localhost"):
        here = f"{name}:{server.port}"
        headers = {"Host": here, "Origin": f"http://{here}"}
        assert client.request("POST", "/api/mask", TEXT, headers)[0] == 200


def test_it_listens_on_this_computer_alone(server):
    assert server._http.server_address[0] == "127.0.0.1"
    name = socket.gethostname()
    with _connections.expected(name, 0):
        own = {entry[4][0] for entry in socket.getaddrinfo(name, None, socket.AF_INET)}
    for address in own - {"127.0.0.1"}:
        refused = pytest.raises((ConnectionError, TimeoutError))  # by the system, not by our hook
        with _connections.expected(address, server.port), refused:
            socket.create_connection((address, server.port), timeout=1).close()


# ---------- What every answer carries ----------


def test_no_answer_lets_another_origin_read_it(server, client):
    added = {FILE_ID_HEADER: "f1", FILE_NAME_HEADER: "a.txt"}
    answers = [
        client.request("GET", f"/{server.key}/"),
        client.request("GET", f"/{server.key}/tool.js"),
        client.request("GET", "/nothing"),
        client.request("GET", "/api/status"),
        client.request("POST", "/api/mask", TEXT),
        client.request("POST", "/api/addFile", b"Jan Kowalski", added),
        client.request("POST", "/api/getFile", b'{"fid": "f1"}'),
        client.request("POST", "/api/mask", TEXT, {"Origin": "https://example.com"}),
        client.request("OPTIONS", "/api/mask", headers={"Origin": "https://example.com"}),
    ]
    assert [status for status, _, _ in answers] == [200, 200, 404, 200, 200, 200, 200, 403, 403]
    for _, headers, _ in answers:
        assert not [name for name in headers if name.lower().startswith("access-control")]
        assert headers["Cache-Control"] == "no-store"
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["Cross-Origin-Resource-Policy"] == "same-origin"
        assert headers["Referrer-Policy"] == "no-referrer"
        assert headers["Server"] == "PolAnon"
        policy = headers["Content-Security-Policy"]
        assert "default-src 'self'" in policy
        assert "connect-src 'self'" in policy
        assert "unsafe" not in policy


@pytest.mark.parametrize("method", ["HEAD", "OPTIONS", "PUT", "DELETE", "PATCH", "TRACE"])
def test_other_methods_are_refused(server, client, method):
    for path in ("/api/mask", f"/{server.key}/"):
        status, headers, body = client.request(method, path)
        assert (status, headers["Allow"]) == (405, "GET, POST")
        assert body == (b"" if method == "HEAD" else b'{"error": "method"}')


# ---------- Bodies ----------


def test_a_refusal_arrives_though_its_body_was_not_read(server):
    """The connection was reset with the body unread, and on Windows that lost the answer."""
    host = f"127.0.0.1:{server.port}"
    for _ in range(50):
        with socket.create_connection(("127.0.0.1", server.port), timeout=10) as connection:
            head = f"POST /api/mask HTTP/1.1\r\nHost: {host}\r\nContent-Length: 4\r\n\r\n"
            connection.sendall(head.encode())
            time.sleep(0.01)
            # It comes after the refusal, and a closed connection answers it with a reset.
            connection.sendall(b"{}{}")
            time.sleep(0.01)
            answer = b""
            while piece := connection.recv(4096):
                answer += piece
        assert answer.startswith(b"HTTP/1.1 401")


def test_a_refused_sender_that_never_ends_is_hung_up_on(server):
    with socket.create_connection(("127.0.0.1", server.port), timeout=10) as connection:
        head = f"POST /api/mask HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n"
        connection.sendall(f"{head}Content-Length: 99999999\r\n\r\n".encode())
        began = time.monotonic()
        # A reset or an abort, as the system has it.
        with contextlib.suppress(OSError):
            while time.monotonic() - began < 8:
                connection.sendall(b"x" * 1024)
                time.sleep(0.01)
        assert time.monotonic() - began < 5


@pytest.mark.parametrize(
    ("job", "size"),
    [
        ("addFile", module.MAX_FILE_BYTES + 1),
        ("mask", module.MAX_JSON_BYTES + 1),
        ("mask", "9" * 5000),
    ],
)
def test_a_body_too_large_is_refused_before_it_is_read(server, client, job, size):
    head = (
        f"POST /api/{job} HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n"
        f"{TOKEN_HEADER}: {server.token}\r\n{CASE_HEADER}: {client.headers[CASE_HEADER]}\r\n"
        f"{FILE_ID_HEADER}: f1\r\nContent-Length: {size}\r\n\r\n"
    )
    answer = raw(server, head.encode())
    assert answer.startswith(b"HTTP/1.1 413")
    assert b"Connection: close" in answer


@pytest.mark.parametrize(
    "line", ["", "Content-Length: -1", "Content-Length: ten", "Transfer-Encoding: chunked"]
)
def test_a_body_without_a_length_is_refused(server, client, line):
    head = (
        f"POST /api/mask HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n"
        f"{TOKEN_HEADER}: {server.token}\r\n"
        f"{CASE_HEADER}: {client.headers[CASE_HEADER]}\r\nConnection: close\r\n"
    )
    answer = raw(server, (head + (line + "\r\n" if line else "") + "\r\n").encode())
    assert answer.startswith(b"HTTP/1.1 411")


def test_a_file_cut_short_is_not_taken(server, client):
    head = (
        f"POST /api/addFile HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n"
        f"{TOKEN_HEADER}: {server.token}\r\n{CASE_HEADER}: {client.headers[CASE_HEADER]}\r\n"
        f"{FILE_ID_HEADER}: f1\r\n{FILE_NAME_HEADER}: a.txt\r\nContent-Length: 100\r\n\r\nJan"
    )
    assert raw(server, head.encode()).startswith(b"HTTP/1.1 400")
    assert client.job("terms", terms=[])["files"] == []
    assert not list(server._session.folder.iterdir())


@pytest.mark.parametrize(
    "body", [b"", b"{", b"[]", b"1", b'{"text": 1}', b"{}", b"\xff", b"[" * 100_000]
)
def test_a_body_that_is_not_what_the_job_takes(client, body):
    headers = {"Content-Length": str(len(body))}
    status, _, answer = client.request("POST", "/api/mask", body, headers)
    assert (status, json.loads(answer)) == (400, {"error": "json"})


def test_an_unknown_job(client):
    for job in ("nothing", "Mask", "mask/", "", "__class__"):
        status, _, body = client.request("POST", f"/api/{job}", b"{}")
        assert (status, json.loads(body)) == (404, {"error": "unknown_job"}), job


# ---------- Jobs ----------


def test_a_file_goes_there_and_back(client, samples):
    entry = client.add_file("f1", "żółta umowa.docx", (samples / "umowa.docx").read_bytes())[
        "files"
    ][0]
    assert (entry["name"], entry["error"]) == ("żółta umowa.docx", "")
    assert client.get_file("f1")[:2] == b"PK"
    masked = client.job("mask", text="Odpisz Janowi Kowalskiemu.")
    assert masked["masked"] == "Odpisz <OSOBA_1:celownik>."
    assert client.job("restore", text="<OSOBA_1>") == [
        ["", None],
        ["Jan Kowalski", "<OSOBA_1>"],
        ["", None],
    ]
    assert client.job("keep", words=["Kowalski"])["refused"][0]["reason"] == "person"
    assert client.job("removeFile", fid="f1")["files"] == []
    with pytest.raises(RuntimeError, match="no_file"):
        client.get_file("f1")


def test_an_empty_file_and_one_too_many(client, monkeypatch):
    assert client.add_file("f1", "pusty.txt", b"")["files"][0]["error"] == ""
    monkeypatch.setattr("polanon_desktop.session.MAX_FILES", 1)
    with pytest.raises(RuntimeError, match="too_many"):
        client.add_file("f2", "drugi.txt", b"x")


def test_a_new_page_takes_over_and_the_old_one_is_told(server, client):
    client.add_file("f1", "a.txt", b"Jan Kowalski")
    folder = server._session.folder
    second = Client(server)
    second.open()
    assert not folder.exists()
    assert second.job("terms", terms=[])["files"] == []
    with pytest.raises(RuntimeError, match="replaced"):
        client.job("mask", text="x")


def test_nothing_a_person_wrote_is_logged_or_said_back(server, client, caplog, capfd, monkeypatch):
    caplog.set_level(logging.DEBUG)

    def broken(self, text):
        raise ValueError(f"could not read {text}")

    monkeypatch.setattr(module.Session, "mask", broken)
    said = client.request("POST", "/api/mask", json.dumps({"text": SECRETS[0]}).encode())
    assert (said[0], said[2]) == (500, b'{"error": "failed"}')
    client.add_file("f1", f"{SECRETS[0]}.docx", b"PK broken")
    client.request("GET", f"/{SECRETS[0]}")
    client.request("POST", f"/api/{SECRETS[0]}", b"{}")
    answers = raw(server, f"{SECRETS[0]} nonsense\r\n\r\n".encode())
    answers += raw(server, f"{SECRETS[0]} / HTTP/1.1\r\nHost: x\r\n\r\n".encode())
    assert SECRETS[0].encode() not in answers
    out, err = capfd.readouterr()
    for secret in (SECRETS[0], server.token, server.key):
        assert secret not in out + err + caplog.text


# ---------- Loading, stopping, and the outside world ----------


def test_the_page_opens_while_the_model_loads(engine, monkeypatch):
    monkeypatch.setattr(module, "STATUS_WAIT", 0.05)
    go = threading.Event()

    def slowly():
        go.wait(20)
        return engine

    with Server(load=slowly) as running:
        calls = Client(running)
        assert calls.request("GET", f"/{running.key}/")[0] == 200
        assert json.loads(calls.request("GET", "/api/status")[2]) == {"state": "loading"}
        with pytest.raises(RuntimeError, match="loading"):
            calls.job("open")
        go.set()
        status = calls.open()
    assert status["features"] == {"keep": True, "clear": True, "ner": True, "ocr": False}


def test_an_engine_that_does_not_load_is_said_to_have_failed():
    def broken():
        raise RuntimeError("Jan Kowalski")

    with Server(load=broken) as running:
        assert Client(running).open() == {"state": "failed"}


def test_closing_deletes_the_files_and_frees_the_port(engine):
    server = Server(load=lambda: engine)
    calls = Client(server)
    calls.open()
    calls.add_file("f1", "a.txt", b"Jan Kowalski")
    folder = server._session.folder
    server.close()
    server.close()
    assert not folder.exists()
    with pytest.raises(OSError):  # noqa: PT011 - refused or timed out, by the system
        socket.create_connection(("127.0.0.1", server.port), timeout=2).close()


def abandoned(folder):
    """What a run that was killed leaves: its directory, marked, and nobody's lock on it."""
    left = folder / f"{_workspace.PREFIX}abc"
    (left / "case").mkdir(parents=True)
    (left / "case" / "source.txt").write_text("Jan Kowalski", encoding="utf-8")
    (left / _workspace._LOCK).write_bytes(_workspace._MARKER)
    return left


def test_the_next_start_deletes_what_a_killed_one_left(engine, tmp_path):
    left = abandoned(tmp_path / "tmp")
    strange = tmp_path / "tmp" / f"{_workspace.PREFIX}notes"
    strange.mkdir()
    (strange / "moje.txt").write_text("x", encoding="utf-8")
    with Server(load=lambda: engine):
        assert not left.exists()
        assert (strange / "moje.txt").exists(), "no mark of this program: not its to delete"


def test_a_second_program_leaves_the_files_of_the_first(client, server, engine):
    client.add_file("f1", "a.txt", b"Jan Kowalski")
    with Server(load=lambda: engine):
        assert client.get_file("f1") == b"<OSOBA_1>"
    assert client.get_file("f1") == b"<OSOBA_1>"


def test_closing_during_an_upload_leaves_nothing(engine):
    server = Server(load=lambda: engine)
    calls = Client(server)
    calls.open()
    folder = server._workspace.folder
    head = (
        f"POST /api/addFile HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n"
        f"{TOKEN_HEADER}: {server.token}\r\n{CASE_HEADER}: {calls.headers[CASE_HEADER]}\r\n"
        f"{FILE_ID_HEADER}: f1\r\n{FILE_NAME_HEADER}: a.txt\r\nContent-Length: 999\r\n\r\nJan"
    )
    with socket.create_connection(("127.0.0.1", server.port), timeout=10) as connection:
        connection.sendall(head.encode())
        until = time.monotonic() + 10
        while not list(folder.rglob("upload-*")):
            assert time.monotonic() < until
            time.sleep(0.02)
        started = time.monotonic()
        server.close()
        assert time.monotonic() - started < 5
    assert not folder.exists()


def test_after_closing_a_page_still_connected_is_told_so(engine):
    server = Server(load=lambda: engine)
    calls = Client(server)
    calls.open()
    server._closed = True
    try:
        for job in ("mask", "open"):
            with pytest.raises(RuntimeError, match="closed"):
                calls.job(job, text="x")
    finally:
        server._closed = False
        server.close()


def test_clearing_starts_the_labels_again(client):
    client.add_file("f1", "a.txt", b"Anna Nowak")
    client.job("terms", terms=["tulipan"])
    state = client.job("clear")
    assert (state["files"], state["terms"], state["kept"]) == ([], [], [])
    assert client.job("restore", text="<OSOBA_1>") == [["<OSOBA_1>", None]]
    assert client.job("mask", text="Jan Kowalski")["mapping"] == {"<OSOBA_1>": "Jan Kowalski"}


def test_a_text_past_the_limit_gets_a_word_of_its_own(client):
    with pytest.raises(RuntimeError, match="text_too_long"):
        client.job("mask", text="x" * 200_001)


# ---------- The default browser gets a ticket, not the token ----------


def test_a_ticket_opens_the_page_once(server, client):
    client.headers.clear()
    url = server.browser_url()
    assert server.token not in url
    assert server.key not in url
    place, _, ticket = url.partition("#")
    status, _, page = client.request("GET", place.removeprefix(server.address))
    assert status == 200
    assert b"start.js" in page
    assert client.request("GET", "/start/start.js")[0] == 200
    given = client.job("enter", ticket=ticket)
    assert given == {"page": f"/{server.key}/", "token": server.token}
    with pytest.raises(RuntimeError, match="ticket"):
        client.job("enter", ticket=ticket)


def test_a_ticket_that_is_wrong_old_or_was_never_given(server, client, monkeypatch):
    client.headers.clear()
    for ticket in ("", "x", None, "ż"):
        with pytest.raises(RuntimeError, match="ticket"):
            client.job("enter", ticket=ticket)
    monkeypatch.setattr(module, "TICKET_SECONDS", 0.0)
    late = server.browser_url().partition("#")[2]
    with pytest.raises(RuntimeError, match="ticket"):
        client.job("enter", ticket=late)
    foreign = {"Origin": "https://example.com"}
    assert client.request("POST", "/api/enter", b"{}", foreign)[0] == 403
    assert client.request("POST", "/api/enter", b"{" * 2000)[0] == 413


def test_the_token_is_in_no_argument_of_the_browser(monkeypatch, rules):
    opened, servers = [], []

    def serve(**options):
        servers.append(Server(load=lambda: rules, **options))
        return servers[0]

    monkeypatch.setattr("polanon_desktop.__main__.Server", serve)
    monkeypatch.setattr("polanon_desktop.__main__._wait_for_a_signal", lambda stop: None)
    monkeypatch.setattr("polanon_desktop.__main__._when_the_console_ends", lambda *a, **o: None)
    monkeypatch.setattr("signal.signal", lambda *a: None)
    monkeypatch.setattr("webbrowser.open", lambda url: opened.append(url) or True)
    assert main(["--browser"]) == 0
    assert len(opened) == 1
    assert servers[0].token not in opened[0]
    assert servers[0].key not in opened[0]


@pytest.mark.parametrize(
    ("address", "here"),
    [
        (("127.0.0.1", 80), True),
        (("::1", 80, 0, 0), True),
        ("localhost", True),
        (None, True),
        ("/tmp/socket", True),  # noqa: S108 - nothing is written there
        (("192.0.2.1", 443), False),
        (("example.com", 443), False),
        ("example.com", False),
        (("0.0.0.0", 1), False),  # noqa: S104 - no socket is opened
    ],
)
def test_what_counts_as_another_computer(address, here):
    assert _connections._is_here(address) is here


@pytest.mark.parametrize(
    "look_up",
    [
        lambda: socket.gethostbyname("192.0.2.1"),
        lambda: socket.gethostbyname_ex("192.0.2.1"),
        lambda: socket.getaddrinfo("192.0.2.1", 80),
    ],
)
def test_every_way_to_look_a_name_up_is_refused_and_counted(look_up):
    with pytest.raises(PermissionError):
        look_up()
    assert _connections.count() == 1


@pytest.mark.parametrize(
    ("event", "arguments"),
    [
        ("socket.gethostbyaddr", ("192.0.2.1",)),
        ("socket.getnameinfo", (("192.0.2.1", 80),)),
        ("socket.sendmsg", (None, ("192.0.2.1", 80))),
    ],
)
def test_the_ways_that_would_ask_a_server_are_refused(event, arguments):
    with pytest.raises(PermissionError):
        _connections._hook(event, arguments)
    assert _connections.count() == 1


def test_a_connection_that_leaves_is_refused_and_counted(client):
    before = _connections.count()
    assert client.request("GET", "/api/status")[1]["X-PolAnon-Connections"] == str(before)
    one = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    with one, pytest.raises(PermissionError):
        one.connect(("192.0.2.1", 9))  # an address for documentation; nothing is sent
    assert _connections.count() == before + 1


# ---------- The program ----------


def run(*arguments, **options):
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "polanon_desktop", *arguments],
        capture_output=True,
        encoding="utf-8",
        timeout=180,
        check=False,
        **options,
    )


def test_the_self_test_passes_and_says_so_in_one_line():
    done = run("--self-test")
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.startswith("PolAnon Desktop self-test: ok")
    assert done.stdout.count("\n") == 1


def test_the_self_test_fails_without_the_model(rules, monkeypatch, capsys):
    monkeypatch.setattr("polanon_desktop.self_test.Server", lambda: Server(load=lambda: rules))
    assert main(["--self-test"]) == 1
    assert "FAILED: the language model is not active" in capsys.readouterr().out


def test_without_a_window_it_prints_its_address_and_serves(tmp_path):
    with subprocess.Popen(
        [
            sys.executable,
            "-m",
            "polanon_desktop",
            "--no-window",
            "--lang",
            "en",
            "--data-dir",
            str(tmp_path),
        ],
        stdout=subprocess.PIPE,
        encoding="utf-8",
    ) as program:
        try:
            address = program.stdout.readline().strip()
            place, _, token = address.partition("#")
            port, key = int(place.split(":")[2].split("/")[0]), place.split("/")[3]
            assert min(len(key), len(token)) >= 32
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
            connection.request("GET", f"/{key}/")
            assert b'<html lang="en">' in connection.getresponse().read()
            connection.close()
        finally:
            program.terminate()


def started(folder):
    """The app as a program of its own, with a file in its case and its temporary files in `folder`.

    On Windows it gets a group of its own, or Ctrl+Break would reach the tests as well.
    """
    names = ("TMPDIR", "TEMP", "TMP")
    program = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "polanon_desktop",
            "--no-window",
            "--data-dir",
            str(folder / "data"),
        ],
        stdout=subprocess.PIPE,
        encoding="utf-8",
        env={**os.environ, **dict.fromkeys(names, str(folder))},
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
    )
    place, _, token = program.stdout.readline().strip().partition("#")
    calls = Client.__new__(Client)
    calls.host, calls.headers = place.split("/")[2], {TOKEN_HEADER: token}
    calls.open()
    calls.add_file("f1", "a.txt", b"Jan Kowalski")
    assert [path.name for path in folder.rglob("source.txt")] == ["source.txt"]
    return program


@pytest.mark.parametrize(
    "name", ["CTRL_BREAK_EVENT"] if sys.platform == "win32" else ["SIGTERM", "SIGINT"]
)
def test_a_program_told_to_stop_deletes_its_files(tmp_path, name):
    folder = tmp_path / "own"
    folder.mkdir()
    with started(folder) as program:
        program.send_signal(getattr(signal, name))
        assert program.wait(30) == 0
    assert list(folder.glob("polanon-desktop-*")) == []


def test_what_a_killed_program_leaves_the_next_one_deletes(tmp_path):
    folder = tmp_path / "own"
    folder.mkdir()
    with started(folder) as program:
        _workspace.sweep(folder)
        assert list(folder.rglob("source.txt")), "it is alive: its files are not to be touched"
        program.kill()
        program.wait(30)
    assert list(folder.rglob("source.txt")), "nobody can clean up after a kill at once"
    # Windows lets go of the lock of a killed program in its own time.
    until = time.monotonic() + 10
    while list(folder.glob("polanon-desktop-*")) and time.monotonic() < until:
        _workspace.sweep(folder)
        time.sleep(0.05)
    assert list(folder.glob("polanon-desktop-*")) == []


@pytest.mark.parametrize(
    ("arguments", "installed", "opens", "expected"),
    [
        ([], True, True, ["window"]),
        ([], True, False, ["window", "browser"]),
        ([], False, True, ["browser"]),
        (["--browser"], True, True, ["browser"]),
    ],
)
def test_a_window_where_there_is_one_and_the_browser_elsewhere(
    monkeypatch, rules, arguments, installed, opens, expected
):
    shown = []
    monkeypatch.setattr(
        "polanon_desktop.__main__.Server", lambda **o: Server(load=lambda: rules, **o)
    )
    monkeypatch.setattr("polanon_desktop.__main__._wait_for_a_signal", lambda stop: None)
    monkeypatch.setattr("polanon_desktop.__main__._when_the_console_ends", lambda *a, **o: None)
    monkeypatch.setattr("signal.signal", lambda *a: None)
    monkeypatch.setattr(window, "available", lambda: installed)
    monkeypatch.setattr(window, "show", lambda url: shown.append("window") or opens)
    monkeypatch.setattr(window, "show_in_browser", lambda url: shown.append("browser"))
    assert main(arguments) == 0
    assert shown == expected


@pytest.mark.parametrize(
    ("values", "language"),
    [
        ({"LANG": "pl_PL.UTF-8"}, "pl"),
        ({"LANG": "en_GB.UTF-8"}, "en"),
        ({"LC_ALL": "de_DE.UTF-8", "LANG": "pl_PL.UTF-8"}, "en"),
        ({"LANG": "C.UTF-8"}, "pl"),
        ({}, "pl"),
    ],
)
def test_the_language_follows_the_system(monkeypatch, values, language):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(_language.platform, "system", lambda: "Linux")
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(name, raising=False)
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    assert _language.of_system() == language


@pytest.mark.parametrize(
    ("listed", "language"), [('(\n    "pl-PL",\n    "en-PL"\n)', "pl"), ('(\n    "en-GB"\n)', "en")]
)
def test_a_mac_says_its_language_itself(monkeypatch, listed, language):
    done = subprocess.CompletedProcess([], 0, stdout=listed)
    monkeypatch.setattr(_language.subprocess, "run", lambda *a, **o: done)
    monkeypatch.setattr(_language, "_environment", lambda: "")
    monkeypatch.setattr(_language.platform, "system", lambda: "Darwin")
    assert _language._elsewhere().startswith(language)


def test_an_idle_page_does_not_hold_the_program(engine):
    """A browser keeps its connection open; closing the window must not wait for it."""
    server = Server(load=lambda: engine)
    with socket.create_connection(("127.0.0.1", server.port)):
        started = time.monotonic()
        server.close()
        assert time.monotonic() - started < 5
