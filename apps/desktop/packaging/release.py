"""The parts of a release that are not building: is the tag right, and what goes with the files.

    python apps/desktop/packaging/release.py version desktop-v1.0.0   # does the tag match the app
    python apps/desktop/packaging/release.py prepare FOLDER           # sums and notes, into FOLDER

``.github/workflows/desktop-release.yml`` calls it. Standard library only.
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

DESKTOP = Path(__file__).resolve().parents[1]
NOTES = Path(__file__).with_name("notes.md")
#: What a release consists of. One that is missing stops it.
FILES = (
    "windows-x64-setup.exe",
    "windows-x64-portable.zip",
    "macos-arm64.dmg",
    "macos-x86_64.dmg",
    "linux-x86_64.AppImage",
)


def version() -> str:
    """The version of the app, which ``pyproject.toml`` takes from the same line."""
    source = (DESKTOP / "polanon_desktop" / "__init__.py").read_text(encoding="utf-8")
    found = re.search(r'^__version__ = "([^"]+)"', source, re.MULTILINE)
    if found is None:
        sys.exit("polanon_desktop/__init__.py has no __version__")
    return found[1]


def check(tag: str) -> str:
    """Return the version when `tag` is the one that releases it, and stop when it is another."""
    if tag != f"desktop-v{version()}":
        sys.exit(f"the tag {tag} does not match polanon-desktop {version()}")
    return version()


def prepare(folder: Path) -> None:
    """Write SHA256SUMS.txt beside the files, and notes.md, which is not one of them."""
    expected = {f"PolAnon-Desktop-{version()}-{ending}" for ending in FILES}
    found = {file.name for file in folder.iterdir() if file.name.startswith("PolAnon-Desktop-")}
    if found != expected:
        sys.exit(
            f"missing: {sorted(expected - found) or 'nothing'}, "
            f"not expected: {sorted(found - expected) or 'nothing'}"
        )
    sums = [
        f"{hashlib.sha256((folder / name).read_bytes()).hexdigest()}  {name}\n"
        for name in sorted(expected)
    ]
    # Two spaces and a plain line end are what `sha256sum --check` reads.
    (folder / "SHA256SUMS.txt").write_text("".join(sums), encoding="utf-8", newline="\n")
    notes = NOTES.read_text(encoding="utf-8").replace("{version}", version())
    (folder / "notes.md").write_text(notes, encoding="utf-8", newline="\n")
    print("".join(sums), end="")


def main() -> int:
    """Do what the command line says."""
    match sys.argv[1:]:
        case ["version"]:
            print(version())
        case ["version", tag]:
            print(check(tag))
        case ["prepare", folder]:
            prepare(Path(folder))
        case _:
            print((__doc__ or "").strip())
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
