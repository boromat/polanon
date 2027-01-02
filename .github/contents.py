"""Compare what the wheel and the sdist hold with what git tracks, before anything uses them.

    python -m build
    python .github/contents.py dist

The test suite cannot do this: it skips a test whose files are not there, and does not miss a file
it never reads, such as SECURITY.md in the sdist or `py.typed` in the wheel.
"""

import subprocess
import sys
import tarfile
import zipfile
from email.parser import Parser
from pathlib import Path

#: Tracked, and of no use to someone who has the sdist: the repository's own machinery,
#: and the apps, which have a licence and packages of their own.
NOT_IN_THE_SDIST = (
    ".dockerignore",
    ".editorconfig",
    ".gitattributes",
    ".github/",
    ".gitignore",
    ".pre-commit-config.yaml",
    "Dockerfile",
    "apps/",
    "deploy/",
)
#: Written by the build itself.
WRITTEN = ("PKG-INFO", "setup.cfg", "polanon.egg-info/")


def differences(held: set[str], expected: set[str], what: str) -> list[str]:
    """Say what is missing from a package, and what is in it that nobody put there."""
    return [f"{what} lacks {name}" for name in sorted(expected - held)] + [
        f"{what} holds {name}, which git does not track" for name in sorted(held - expected)
    ]


def problems(dist: Path, tracked: set[str]) -> list[str]:
    """Return everything wrong with the one wheel and the one sdist in a folder."""
    wheels, sdists = list(dist.glob("*.whl")), list(dist.glob("*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        return [f"{dist} holds {len(wheels)} wheels and {len(sdists)} sdists, not one of each"]

    with zipfile.ZipFile(wheels[0]) as wheel:
        names = {name for name in wheel.namelist() if ".dist-info/" not in name}
        metadata = next(n for n in wheel.namelist() if n.endswith(".dist-info/METADATA"))
        about = Parser().parsestr(wheel.read(metadata).decode("utf-8"))
    found = differences(names, {n for n in tracked if n.startswith("polanon/")}, "the wheel")
    # The core is the standard library alone: every requirement belongs to an extra.
    found += [
        f"the wheel requires {requirement} of everyone"
        for requirement in about.get_all("Requires-Dist", [])
        if "extra ==" not in requirement
    ]

    with tarfile.open(sdists[0]) as sdist:
        files = {m.name.partition("/")[2] for m in sdist.getmembers() if m.isfile()}
    files = {name for name in files if not name.startswith(WRITTEN)}
    expected = {name for name in tracked if not name.startswith(NOT_IN_THE_SDIST)}
    return found + differences(files, expected, "the sdist")


def main() -> None:
    """Stop with a list of the differences, or say that there are none."""
    root = Path(__file__).parents[1]
    listed = subprocess.run(
        ["git", "ls-files", "-z"],  # noqa: S607 - the git of the machine
        cwd=root,
        capture_output=True,
        check=True,
    ).stdout
    tracked = set(listed.decode("utf-8").strip("\0").split("\0"))
    found = problems(Path(sys.argv[1]), tracked)
    if found:
        sys.exit("\n".join(found))
    print("the wheel and the sdist hold what git tracks, and the core requires nothing")


if __name__ == "__main__":
    main()
