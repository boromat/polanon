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
import time
import urllib.request
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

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
            [command, "--no-window", "--lang", "en"],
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


def _cases(temporary: str) -> list[Path]:
    """The folders of the cases that are open, inside the folder of the run."""
    return list(Path(temporary).glob("polanon-desktop-run-*/polanon-desktop-case-*"))


def _show(command: str) -> None:
    """Open the window, and wait until the page in it has started its case."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as own:
        said = Path(own) / "said.txt"
        began = time.monotonic()
        with said.open("wb") as output:
            process = subprocess.Popen(  # noqa: S603
                [command, "--lang", "en"],
                env=_environment(TMPDIR=own, TEMP=own, TMP=own),
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        try:
            while not _cases(own):  # the page asks for one when its script has run
                if process.poll() is not None or time.monotonic() - began > 120:
                    raise Failed(
                        f"no page opened in a window: {said.read_text('utf-8', 'replace')}"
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
