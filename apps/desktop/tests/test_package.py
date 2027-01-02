"""The wheel of the app: the interface is found in it as it is found in a checkout."""

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

import polanon_desktop
from polanon_desktop.server import ui_folder

APPS = Path(__file__).resolve().parents[2]
CHECKOUT = APPS / "desktop" / "polanon_desktop"


@pytest.mark.skipif(
    Path(polanon_desktop.__file__).resolve().parent != CHECKOUT, reason="not run from the checkout"
)
def test_a_checkout_uses_the_shared_interface():
    assert ui_folder() == APPS / "ui"


def test_an_installed_app_has_the_interface_and_the_licence_with_it(tmp_path):
    copy = tmp_path / "apps"
    skip = shutil.ignore_patterns("build", "*.egg-info", "__pycache__", "tests")
    shutil.copytree(APPS, copy, ignore=skip)
    subprocess.run(
        [sys.executable, "-c", "import setuptools.build_meta as b; b.build_wheel(r'..')"],
        cwd=copy / "desktop",
        check=True,
        capture_output=True,
    )
    installed = tmp_path / "installed"
    with zipfile.ZipFile(next(copy.glob("*.whl"))) as wheel:
        wheel.extractall(installed)
        assert not [name for name in wheel.namelist() if "test" in name.split("/")[-1][:5]]
    shutil.rmtree(copy)
    package = installed / "polanon_desktop"
    assert (package / "LICENSE").read_bytes() == (APPS / "LICENSE").read_bytes()
    script = (
        "import polanon_desktop.server as s; print(s.ui_folder());"
        "print(all(p.is_file() for l in ('pl', 'en') for p in s._pages(l).values()))"
    )
    said = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", script],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(installed)},
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout.split("\n")
    assert Path(said[0]).resolve() == (package / "ui").resolve()
    assert said[1] == "True"
