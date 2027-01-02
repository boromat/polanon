"""Check a built PolAnon Desktop as a person gets it: start the program, and look into its files.

    python apps/desktop/packaging/smoke.py apps/desktop/dist/PolAnon
    python apps/desktop/packaging/smoke.py apps/desktop/dist/PolAnon-Desktop-*

It takes the folder PyInstaller made, a .app, or one of the files people download, which it unpacks,
mounts or installs first and then removes again. Standard library only. Exits with 1 and says why.
"""

from __future__ import annotations

import getpass
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

#: Files that hold text, which a path of the build machine can be read in.
TEXT = {
    *("", ".cfg", ".conf", ".css", ".desktop", ".html", ".ini", ".jinja", ".js", ".json", ".md"),
    *(".plist", ".py", ".svg", ".toml", ".txt", ".xml", ".yaml", ".yml"),
}
#: What the program cannot do without. The names are inside its folder, wherever that is.
NEEDED = (
    "polanon_desktop/static/index.html",
    "polanon_desktop/static/en.html",
    "polanon_desktop/static/start.html",
    "polanon_desktop/ui/tool.js",
    "polanon_desktop/ui/tool.css",
    "polanon_desktop/ui/engine-http.js",
    "polanon_desktop/ui/chat.js",
    "polanon_desktop/ui/chat-text.js",
    "polanon_desktop/ui/chat.css",
    "polanon_desktop/ui/markdown.js",
    "certifi/cacert.pem",
    "pl_core_news_md/meta.json",
    "licenses/PolAnon-Desktop.txt",
    "licenses/PACKAGES.txt",
)
APP_ID = "{E1B6C7F4-3D0A-4C52-9B7E-5A2F80D6A914}_is1"


class Failed(Exception):  # noqa: N818 - a verdict on the program
    """Something a built program must not have, or must have and has not."""


def executable(program: Path) -> Path:
    """The file to start in a folder, in a .app, or the AppImage itself."""
    if program.is_file():
        return program
    if program.suffix == ".app":
        return program / "Contents" / "MacOS" / "PolAnon"
    return program / ("PolAnon.exe" if sys.platform == "win32" else "PolAnon")


def look_inside(program: Path) -> None:
    """See that all it needs is there, and no tests, no caches and no trace of the build machine."""
    names = [file for file in program.rglob("*") if file.is_file()]
    inside = [file.relative_to(program).as_posix() for file in names]
    found = [f"{needed} is missing" for needed in NEEDED if not _holds(inside, needed)]
    for name in inside:
        parts = name.lower().split("/")
        stray = {"__pycache__", "tests", ".git", ".env"} & set(parts)
        if stray or name.endswith((".py", ".pyc")) or any(p.endswith("_cache") for p in parts):
            found.append(f"{name} does not belong in the program")
    traces = _traces()
    for file, name in zip(names, inside, strict=True):
        if file.suffix.lower() in TEXT and not file.is_symlink():
            text = file.read_bytes().decode("utf-8", "replace")
            trace = traces.search(text)
            if trace:
                found.append(f"{name} names the machine it was built on: {trace[0]!r}")
    if found:
        raise Failed("\n".join(found))
    print(f"ok: {len(names)} files, nothing missing and nothing that should not be there")


def _holds(names: list[str], wanted: str) -> bool:
    return any(name == wanted or name.endswith(f"/{wanted}") for name in names)


def _traces(home: str | None = None, user: str | None = None) -> re.Pattern[str]:
    """The home folder of whoever builds, written in any way, or their name as part of a path."""
    parts = [re.escape(part) for part in re.split(r"[\\/]+", home or str(Path.home())) if part]
    separator = r"(?:[\\/]+|%5C|%2F)"
    name = re.escape(user or getpass.getuser())
    return re.compile(
        rf"{separator.join(parts)}(?![\w.-])|{separator}(?:Users|home){separator}{name}(?![\w.-])"
        rf"|\b{name}@",
        re.IGNORECASE,
    )


def start(program: Path) -> None:
    """Start the program for its self-test, for its page alone, and as a person does."""
    command = str(executable(program))
    began = time.monotonic()
    done = _run([command, "--self-test"])
    said = done.stdout.decode("utf-8", "replace").strip()
    if done.returncode != 0:
        raise Failed(f"--self-test ended with {done.returncode}: {said or 'it said nothing'}")
    print(f"ok: --self-test in {time.monotonic() - began:.1f} s. {said}")
    _serve(command)
    _chat(command)
    if sys.platform != "linux":  # there the page opens in the default browser
        _show(command)


def _run(command: list[str], **more: str) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(  # noqa: S603
            command,
            env=_environment(**more),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=300,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        said = (exc.stdout or b"").decode("utf-8", "replace")
        raise Failed(f"{command[0]} did not end in five minutes: {said}") from None


def _environment(**more: str) -> dict[str, str]:
    """Leave out what a Python nearby needs, and let an AppImage start without FUSE."""
    kept = {n: v for n, v in os.environ.items() if not n.startswith(("PYTHON", "VIRTUAL_ENV"))}
    return {**kept, "APPIMAGE_EXTRACT_AND_RUN": "1", **more}


def _serve(command: str) -> None:
    """Get the page of the running program, open a case, and see its folder go at the end."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as own:
        temporary = {"TMPDIR": own, "TEMP": own, "TMP": own}
        process = subprocess.Popen(  # noqa: S603
            [command, "--no-window", "--lang", "en", "--data-dir", f"{own}/data"],
            env=_environment(**temporary),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        try:
            assert process.stdout is not None
            url = process.stdout.readline().decode().strip()
            if not url.startswith("http://127.0.0.1:"):
                raise Failed("the program printed no address of its page")
            page, _, token = url.partition("#")
            if b"PolAnon" not in _ask(page):
                raise Failed("the page is not the one of PolAnon")
            api = page.split("/", 3)
            address = "/".join(api[:3])
            while json.loads(_ask(f"{address}/api/status", token))["state"] == "loading":
                pass
            json.loads(_ask(f"{address}/api/open", token, b"{}"))
            if not _cases(own):
                raise Failed("the case has no temporary folder where it is looked for")
            if sys.platform != "win32":
                # A terminal that is closed sends HUP to all in it; a .app has no terminal.
                ended = signal.SIGHUP if command.endswith(".AppImage") else signal.SIGTERM
                os.killpg(process.pid, ended)
                for _ in range(100):
                    if not list(Path(own).glob("polanon-desktop-*")):
                        break
                    time.sleep(0.1)
                else:
                    raise Failed("the files of the case were left behind")
        finally:
            _end(process)
    print("ok: it serves its page and opens a case")


#: Invented, and what none of may reach the AI or stand in a file.
_MESSAGE = "Jan Kowalski, PESEL 50810112354"
_SECRETS = ("Kowalski", "50810112354")


class _InventedAI(BaseHTTPRequestHandler):
    """An AI on this computer that answers with what it was sent."""

    received: ClassVar[list[str]] = []

    def log_message(self, format: str, *args: object) -> None:
        """Log nothing."""

    def do_GET(self) -> None:
        """List one model."""
        self._answer("application/json", b'{"data": [{"id": "invented"}]}')

    def do_POST(self) -> None:
        """Stream the last message back in pieces that cut its labels."""
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        self.received.append(body)
        text = json.loads(body)["messages"][-1]["content"]
        events = [
            {"choices": [{"delta": {"content": text[i : i + 3]}}]} for i in range(0, len(text), 3)
        ]
        lines = [f"data: {json.dumps(event)}\n\n" for event in events]
        self._answer("text/event-stream", "".join([*lines, "data: [DONE]\n\n"]).encode())

    def _answer(self, kind: str, body: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def _serving(command: str, own: str) -> Iterator[Callable[..., Any]]:
    """Run the program without a window, with its data in `own`, and give a way to call the chat."""
    process = subprocess.Popen(  # noqa: S603
        [command, "--no-window", "--data-dir", f"{own}/data"],
        env=_environment(TMPDIR=own, TEMP=own, TMP=own),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        assert process.stdout is not None
        page, _, token = process.stdout.readline().decode().strip().partition("#")
        address = "/".join(page.split("/")[:3])
        while json.loads(_ask(f"{address}/api/status", token))["state"] == "loading":
            pass

        def job(name: str, **fields: object) -> Any:
            answer = _ask(f"{address}/api/chat/{name}", token, json.dumps(fields).encode())
            lines = [json.loads(line) for line in answer.splitlines()]
            return lines if name == "send" else lines[0]

        yield job
    finally:
        _end(process)


def _chat(command: str) -> None:
    """Talk to an invented AI, find the conversation after a restart, and delete it all.

    The folder is a temporary one, and the keys kept for it have names of their own, so nothing of
    a person who uses PolAnon on this computer is touched.
    """
    with (
        tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as own,
        ThreadingHTTPServer(("127.0.0.1", 0), _InventedAI) as invented,
    ):
        threading.Thread(target=invented.serve_forever, daemon=True).start()
        try:
            kept = _round_trip(command, own, f"http://127.0.0.1:{invented.server_port}/v1")
        finally:
            done = _run([command, "--delete-data", "--data-dir", f"{own}/data"])
            invented.shutdown()
        if done.returncode != 0 or Path(own, "data").exists():
            raise Failed(f"the data was not deleted: {done.stdout.decode('utf-8', 'replace')}")
    print(f"ok: a masked chat with an invented AI, {kept}, and all of it deleted")


def _round_trip(command: str, own: str, base: str) -> str:
    with _serving(command, own) as job:
        account = {"provider": "custom", "key": "invented-key-0123456789", "base": base}
        job("check", **account)
        job("save", model="invented", **account)
        to = {"provider": "custom", "model": "invented", "id": job("new")["id"]}
        ready = job("prepare", text=_MESSAGE, **to)
        events = job("send", prepared=ready["prepared"], **to)
        answer = "".join(piece[0] for event in events for piece in event.get("segments", []))
        if answer != _MESSAGE:
            raise Failed(f"the answer came back as {answer!r}")
        if not _InventedAI.received or any(s in _InventedAI.received[-1] for s in _SECRETS):
            raise Failed("the AI did not get a masked message")
        state = job("state")["history_state"]
    if state != "ready":
        if sys.platform != "linux":
            raise Failed(f"the history cannot be kept here: {state}")
        return "not kept, for this system has no credential store"
    for file in Path(own, "data").iterdir():
        if file.suffix != ".lock" and any(s.encode() in file.read_bytes() for s in _SECRETS):
            raise Failed(f"{file.name} holds real data that is not encrypted")
    with _serving(command, own) as job:
        found = job("open", id=to["id"])["messages"]
        if found[0]["text"] != _MESSAGE:
            raise Failed("the conversation is not there after a restart")
    return "kept encrypted and found after a restart"


def _cases(temporary: str) -> list[Path]:
    """The folders of the cases that are open, inside the folder of the run."""
    return list(Path(temporary).glob("polanon-desktop-run-*/polanon-desktop-case-*"))


def _show(command: str) -> None:
    """Open the window, and wait until the page in it has called the program."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as own:
        said = Path(own) / "said.txt"
        began = time.monotonic()
        with said.open("wb") as output:
            process = subprocess.Popen(  # noqa: S603
                [command, "--lang", "en", "--data-dir", f"{own}/data"],
                env=_environment(TMPDIR=own, TEMP=own, TMP=own),
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        try:
            while not list(Path(own).glob("polanon-desktop-run-*/page-opened")):
                if process.poll() is not None or time.monotonic() - began > 120:
                    code = process.poll()
                    how = "still running" if code is None else f"ended with {code}"
                    left = [f.name for f in Path(own).glob("polanon-desktop-run-*/*")]
                    raise Failed(
                        f"no page opened in a window in {time.monotonic() - began:.0f} s, "
                        f"the program {how}, its folder holds {left}: "
                        f"{said.read_text('utf-8', 'replace')}"
                    )
                time.sleep(0.1)
            shown = time.monotonic() - began
            # Where no window can be shown the program goes to the browser instead, and says so.
            time.sleep(10)
            if process.poll() is not None:
                raise Failed("the program ended by itself with its window open")
            if "browser" in said.read_text("utf-8", "replace"):
                raise Failed("the page opened in the browser and not in a window")
        finally:
            _end(process)
    print(f"ok: its window opened, and was ready after {shown:.1f} s")


def _ask(address: str, token: str = "", body: bytes | None = None) -> bytes:
    headers = {"X-PolAnon-Token": token, "Content-Type": "application/json"}
    request = urllib.request.Request(address, body, headers)  # noqa: S310 - 127.0.0.1, checked
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with direct.open(request, timeout=60) as answer:
        found: bytes = answer.read()
        return found


def _end(process: subprocess.Popen[bytes]) -> None:
    if sys.platform == "win32":
        process.kill()
    else:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=30)


@contextmanager
def unpacked(path: Path) -> Iterator[tuple[Path, Path]]:
    """What to start and what to look into, taken out of a file people download."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as held:
        place = Path(held)
        if path.is_dir():
            yield path, path
        elif path.suffix == ".zip":
            with zipfile.ZipFile(path) as archive:
                archive.extractall(place)
            yield place / "PolAnon", place / "PolAnon"
        elif path.suffix == ".dmg":
            mounted = place / "volume"
            mount = ["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint"]
            subprocess.run([*mount, str(mounted), str(path)], check=True)  # noqa: S603
            try:
                if not (mounted / "Applications").is_symlink():
                    raise Failed("the image has no link to Applications")
                # As a person does: out of the image, then started.
                shutil.copytree(mounted / "PolAnon.app", place / "PolAnon.app", symlinks=True)
            finally:
                subprocess.run(["hdiutil", "detach", "-force", str(mounted)], check=True)  # noqa: S603, S607
            verify = ["codesign", "--verify", "--deep", "--strict", str(place / "PolAnon.app")]
            subprocess.run(verify, check=True)  # noqa: S603
            yield place / "PolAnon.app", place / "PolAnon.app"
        elif path.suffix == ".AppImage":
            extract = [str(path), "--appimage-extract"]
            subprocess.run(extract, cwd=place, check=True, stdout=subprocess.DEVNULL)  # noqa: S603
            yield path, place / "squashfs-root"
        elif path.name.endswith("-setup.exe"):
            with _installed(path, place / "PolAnon") as folder:
                yield folder, folder
        else:
            raise Failed(f"{path.name} is not something this script can open")


@contextmanager
def _installed(setup: Path, folder: Path) -> Iterator[Path]:
    """Install without a question, as winget does, and see that the uninstaller leaves nothing."""
    if _traces_of_an_installation():
        raise Failed("PolAnon is installed here already: uninstall it before this check")
    silent = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER"]
    done = _run([str(setup), *silent, f"/DIR={folder}"])
    if done.returncode != 0:
        raise Failed(f"the setup program ended with {done.returncode}")
    try:
        if len(_traces_of_an_installation()) != 2:
            raise Failed(f"the installation is not complete: {_traces_of_an_installation()}")
        yield folder
    finally:
        _run([str(folder / "unins000.exe"), *silent[:3]])
    # The uninstaller hands over to a copy of itself, which goes on for a moment.
    left: list[str] = []
    for _ in range(150):
        left = _traces_of_an_installation() + ([str(folder)] if folder.exists() else [])
        if not left:
            break
        time.sleep(0.2)
    if left:
        raise Failed(f"the uninstaller left behind: {', '.join(left)}")
    print("ok: installed without an administrator, and uninstalled without a trace")


def _traces_of_an_installation() -> list[str]:
    """The entry of the Start menu and the line in the list of installed apps, where they are."""
    if sys.platform != "win32":
        return []
    import winreg

    found = []
    shortcut = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/PolAnon.lnk"
    if shortcut.exists():
        found.append(str(shortcut))
    key = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}"
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, key))
        found.append(key)
    except FileNotFoundError:
        pass
    return found


def check(path: Path) -> None:
    """Run every check on one built program or downloaded file."""
    print(f"-- {path.name}", flush=True)
    with unpacked(path) as (program, inside):
        look_inside(inside)
        start(program)


def main() -> int:
    """Check what the command line names."""
    if len(sys.argv) < 2:
        print((__doc__ or "").strip())
        return 2
    try:
        for name in sys.argv[1:]:
            check(Path(name).resolve())
    except Failed as exc:
        print(f"FAILED: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
