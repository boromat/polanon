"""What stands around the installers: the check of a built program, and of a release."""

import hashlib
import importlib.util
from pathlib import Path

import pytest

PACKAGING = Path(__file__).resolve().parents[1] / "packaging"


def _script(name):
    spec = importlib.util.spec_from_file_location(name, PACKAGING / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


release, smoke = _script("release"), _script("smoke")


@pytest.fixture
def program(tmp_path):
    for name in smoke.NEEDED:
        file = tmp_path / "PolAnon" / "_internal" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("nothing to see", encoding="utf-8")
    return tmp_path / "PolAnon"


def test_a_program_with_all_it_needs_passes(program):
    smoke.look_inside(program)


@pytest.mark.parametrize(
    ("name", "text", "says"),
    [
        ("spacy/tests/test_a.txt", "", "does not belong"),
        ("spacy/tokens.py", "", "does not belong"),
        ("spacy/__pycache__/a.json", "", "does not belong"),
        ("direct_url.json", f"file:///{Path.home().as_posix().lstrip('/')}/x", "names the machine"),
        ("config.cfg", str(Path.home() / "x").replace("\\", "\\\\"), "names the machine"),
    ],
)
def test_what_must_not_be_shipped_is_named(program, name, text, says):
    file = program / "_internal" / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    with pytest.raises(smoke.Failed, match=says):
        smoke.look_inside(program)


def test_a_program_without_the_model_is_not_passed_on(program):
    (program / "_internal/pl_core_news_md/meta.json").unlink()
    with pytest.raises(smoke.Failed, match=r"pl_core_news_md/meta\.json is missing"):
        smoke.look_inside(program)


@pytest.mark.parametrize(
    ("text", "found"),
    [
        (r"C:\Users\ala\x", True),
        ("file:///c%3A/users/ala/x", True),
        ("/home/ala", True),
        ("ala@laptop", True),
        ("C:/Users/alabaster", False),
        ("skala, ala", False),
    ],
)
def test_the_name_of_who_builds_is_found_in_a_path_and_not_in_a_word(text, found):
    assert bool(smoke._traces(r"C:\Users\ala", "ala").search(text)) is found


def test_only_the_tag_of_this_version_releases_it():
    assert release.check(f"desktop-v{release.version()}") == release.version()
    for tag in (f"v{release.version()}", "desktop-v99.0.0"):
        with pytest.raises(SystemExit, match="does not match"):
            release.check(tag)


def test_a_release_has_every_file_and_its_sum(tmp_path):
    names = [f"PolAnon-Desktop-{release.version()}-{ending}" for ending in release.FILES]
    for name in names[:-1]:
        (tmp_path / name).write_bytes(name.encode())
    with pytest.raises(SystemExit, match="AppImage"):
        release.prepare(tmp_path)
    (tmp_path / names[-1]).write_bytes(names[-1].encode())
    release.prepare(tmp_path)
    sums = (tmp_path / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    assert sums == [f"{hashlib.sha256(n.encode()).hexdigest()}  {n}" for n in sorted(names)]
    notes = (tmp_path / "notes.md").read_text(encoding="utf-8")
    assert "{version}" not in notes
    assert all(name in notes for name in names)
