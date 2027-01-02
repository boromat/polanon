"""Build PolAnon Desktop for the system this runs on, from its folder to what people download.

    python apps/desktop/packaging/build.py             # the program's folder, and the check of it
    python apps/desktop/packaging/build.py --package   # the installers as well

The app, its ``window`` extra (not on Linux) and ``requirements.txt`` beside this file have to be
installed in the Python that runs it. Everything lands in ``apps/desktop/dist``: a zip and a setup
program on Windows, a disk image on macOS, an AppImage on Linux. ``apps/README.md`` has the steps.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from importlib import metadata
from pathlib import Path

import smoke

HERE = Path(__file__).resolve().parent
DESKTOP = HERE.parent
DIST = DESKTOP / "dist"
WORK = DESKTOP / "build" / "installers"
NAME = "PolAnon-Desktop"

#: What turns a folder into an AppImage: the tool, and the small program put before the image. Both
#: have a hash here, so a release that is changed later is not used.
APPIMAGE_TOOLS = {
    "appimagetool": (
        "https://github.com/AppImage/appimagetool/releases/download/1.9.1/"
        "appimagetool-x86_64.AppImage",
        "ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0",
    ),
    "runtime": (
        "https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64",
        "2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d",
    ),
}


def run(*command: str | Path, **environment: str) -> None:
    """Run a command and stop the build when it fails."""
    print("+", *command, flush=True)
    subprocess.run([str(part) for part in command], check=True, env={**os.environ, **environment})  # noqa: S603


def machine() -> str:
    """The processor, as the names of the files have it."""
    name = platform.machine().lower()
    return {"amd64": "x64" if sys.platform == "win32" else "x86_64", "aarch64": "arm64"}.get(
        name, name
    )


def not_running(program: Path) -> None:
    """Stop before the folder of a program that runs is emptied under it: Windows deletes half."""
    if sys.platform == "win32" and program.is_file():
        try:
            with program.open("r+b"):
                pass
        except PermissionError:
            sys.exit(f"{program} is running: close it, then build again")


def folder() -> Path:
    """Build the program and return its folder, or the .app on macOS."""
    not_running(DIST / "PolAnon" / "PolAnon.exe")
    shutil.rmtree(DIST / "PolAnon", ignore_errors=True)
    shutil.rmtree(DIST / "PolAnon.app", ignore_errors=True)
    run(
        *(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN"),
        *("--distpath", DIST, "--workpath", DESKTOP / "build", HERE / "polanon.spec"),
    )
    return DIST / ("PolAnon.app" if sys.platform == "darwin" else "PolAnon")


def windows(program: Path, version: str) -> list[Path]:
    """The portable zip and the setup program."""
    stem = f"{NAME}-{version}-windows-{machine()}"
    numbers = ".".join(re.findall(r"\d+", version)[:3])
    portable = DIST / f"{stem}-portable.zip"
    with zipfile.ZipFile(portable, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for file in sorted(program.rglob("*")):
            if file.is_file():
                archive.write(file, Path("PolAnon") / file.relative_to(program))
    run(
        *(inno_setup(), "/Q", f"/DVersion={version}", f"/DNumbers={numbers}"),
        *(f"/DProgram={program}", f"/O{DIST}", f"/F{stem}-setup", HERE / "installer.iss"),
    )
    return [portable, DIST / f"{stem}-setup.exe"]


def inno_setup() -> Path:
    """The compiler of Inno Setup 6, wherever it was installed."""
    on_path = shutil.which("iscc")
    if on_path:
        return Path(on_path)
    places = [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs"]
    places += [
        Path(os.environ[n]) for n in ("ProgramFiles(x86)", "ProgramFiles") if n in os.environ
    ]
    for place in places:
        compiler = place / "Inno Setup 6" / "ISCC.exe"
        if compiler.is_file():
            return compiler
    sys.exit("Inno Setup 6 is not installed: winget install JRSoftware.InnoSetup")


def macos(program: Path, version: str) -> list[Path]:
    """The disk image, with a link to Applications to drag the program to."""
    image = DIST / f"{NAME}-{version}-macos-{machine()}.dmg"
    staged = WORK / "dmg"
    shutil.rmtree(staged, ignore_errors=True)
    staged.mkdir(parents=True)
    # ditto keeps the links and the signature inside the bundle.
    run("ditto", program, staged / program.name)
    (staged / "Applications").symlink_to("/Applications")
    command = ("hdiutil", "create", "-ov", "-volname", "PolAnon", "-fs", "HFS+", "-format", "UDZO")
    for attempt in range(1, 6):
        try:
            run(*command, "-srcfolder", staged, image)
            break
        except subprocess.CalledProcessError:
            # Spotlight may hold the new volume for a moment: "Resource busy".
            if attempt == 5:
                raise
            time.sleep(5 * attempt)
    return [image]


def linux(program: Path, version: str) -> list[Path]:
    """The AppImage."""
    image = DIST / f"{NAME}-{version}-linux-{machine()}.AppImage"
    staged = WORK / "PolAnon.AppDir"
    shutil.rmtree(staged, ignore_errors=True)
    shutil.copytree(program, staged / "usr" / "lib" / "polanon", symlinks=True)
    shutil.copy2(HERE / "appimage" / "AppRun", staged / "AppRun")
    (staged / "AppRun").chmod(0o755)
    shutil.copy2(HERE / "appimage" / "polanon.desktop", staged / "polanon.desktop")
    shutil.copy2(HERE / "icon.png", staged / "polanon.png")
    tools = {name: fetch(name, *where) for name, where in APPIMAGE_TOOLS.items()}
    run(
        *(tools["appimagetool"], "--no-appstream", "--runtime-file", tools["runtime"]),
        *(staged, image),
        ARCH="x86_64",
        VERSION=version,
        # The tool is an AppImage itself, and this way it needs no FUSE.
        APPIMAGE_EXTRACT_AND_RUN="1",
    )
    return [image]


def fetch(name: str, address: str, expected: str) -> Path:
    """Download a tool once, and refuse it unless it is the file it should be."""
    target = WORK / name
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(address, timeout=120) as answer:  # noqa: S310 - https, above
            target.write_bytes(answer.read())
    found = hashlib.sha256(target.read_bytes()).hexdigest()
    if found != expected:
        target.unlink()
        sys.exit(f"{name} is not the file it should be: SHA-256 {found}, not {expected}")
    target.chmod(0o755)
    return target


def size(path: Path) -> str:
    """How large a file, or everything in a folder, is."""
    files = [path] if path.is_file() else [f for f in path.rglob("*") if f.is_file()]
    total = sum(f.stat().st_size for f in files if not f.is_symlink())
    return f"{total / 1_000_000:.0f} MB"


def main() -> None:
    """Build, check, and with --package make the installers."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--package", action="store_true", help="make the installers as well")
    options = parser.parse_args()
    version = metadata.version("polanon-desktop")
    program = folder()
    print(f"{program}: {size(program)}")
    smoke.check(program)
    if options.package:
        pack = {"win32": windows, "darwin": macos}.get(sys.platform, linux)
        for file in pack(program, version):
            print(f"{file}: {size(file)}")


if __name__ == "__main__":
    main()
