"""The packages of the engine, built here: nothing of the apps in them, and no dependency.

`.github/contents.py` compares the packages CI built with what git tracks. This test builds them
wherever the suite runs, so a change of `pyproject.toml` or `MANIFEST.in` that lets `apps/` in is
seen before it is pushed.
"""

import shutil
import subprocess
import sys
import tarfile
import zipfile
from email.parser import Parser
from pathlib import Path

import pytest

import polanon

pytest.importorskip("setuptools", minversion="77")

ROOT = Path(__file__).parents[1]
BUILD = """
import setuptools.build_meta as backend
print(backend.build_wheel("dist"))
print(backend.build_sdist("dist"))
"""


@pytest.fixture(scope="module")
def packages(tmp_path_factory):
    """The wheel and the sdist of a copy of the repository, so that nothing is written into it."""
    copy = tmp_path_factory.mktemp("repository")
    skip = shutil.ignore_patterns("__pycache__", "*.egg-info", "build", "dist", ".*_cache")
    for name in ("pyproject.toml", "MANIFEST.in", "LICENSE", "README.md"):
        shutil.copy2(ROOT / name, copy)
    # CI tests an installed wheel with the source moved away: the package is then that one.
    shutil.copytree(Path(polanon.__file__).parent, copy / "polanon", ignore=skip)
    if (ROOT / "apps").is_dir():  # the sdist has none
        shutil.copytree(ROOT / "apps", copy / "apps", ignore=skip)
    # An app that is a package from the top down is the one a careless pattern would take.
    module = copy / "apps" / "polanon_probe" / "__init__.py"
    module.parent.mkdir(parents=True)
    for folder in (module.parent, module.parents[1]):
        (folder / "__init__.py").write_text("", encoding="utf-8")
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", BUILD],
        cwd=copy,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return next((copy / "dist").glob("*.whl")), next((copy / "dist").glob("*.tar.gz"))


def test_nothing_of_the_apps_is_in_the_wheel(packages):
    with zipfile.ZipFile(packages[0]) as wheel:
        names = wheel.namelist()
    assert "polanon/__init__.py" in names
    assert {name.split("/")[0].split("-")[0] for name in names} == {"polanon"}
    assert not [name for name in names if "desktop" in name or "probe" in name]


def test_nothing_of_the_apps_is_in_the_sdist(packages):
    with tarfile.open(packages[1]) as sdist:
        names = [name.partition("/")[2] for name in sdist.getnames()]
    assert "polanon/__init__.py" in names
    assert not [name for name in names if name.startswith("apps") or "desktop" in name]


def test_the_core_declares_no_dependency(packages):
    with zipfile.ZipFile(packages[0]) as wheel:
        metadata = next(name for name in wheel.namelist() if name.endswith(".dist-info/METADATA"))
        about = Parser().parsestr(wheel.read(metadata).decode("utf-8"))
    required = about.get_all("Requires-Dist", [])
    assert required, "the extras are listed there"
    assert [name for name in required if "extra ==" not in name] == []
    assert about["License-Expression"] == "MIT"
