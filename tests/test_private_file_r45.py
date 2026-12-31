"""A06: a mapping or a report that cannot be written leaves the one that was there."""

import errno
import os
import stat
import subprocess
import sys

import pytest

from polanon import Anonymizer, _private_file, default_guards
from polanon.__main__ import main
from polanon._private_file import write_private
from polanon.report import replacement_report

SIGNED = "PESEL 50810112354"
posix = pytest.mark.skipif(sys.platform == "win32", reason="POSIX files")


def _full(*_):
    raise OSError(errno.ENOSPC, "No space left on device")


@pytest.mark.parametrize("option", ["--mapping", "--report"])
def test_a06_a_failed_write_leaves_the_file_as_it_was(tmp_path, monkeypatch, capsys, option):
    kept = tmp_path / ("m.json" if option == "--mapping" else "r.csv")
    kept.write_text("poprzednie", encoding="utf-8")
    monkeypatch.setattr(os, "fsync", _full)
    assert main([option, str(kept), SIGNED]) == 2
    assert "No space left" in capsys.readouterr().err
    assert kept.read_text(encoding="utf-8") == "poprzednie"
    assert os.listdir(tmp_path) == [kept.name]  # nor half a copy beside it


@posix
def test_a06_a_disk_that_takes_no_byte_leaves_the_mapping(tmp_path):
    """The command of the audit: no file may grow past 0 bytes."""
    kept = tmp_path / "m.json"
    kept.write_text('{"<PESEL_1>": "50810112354"}', encoding="utf-8")
    script = (
        "import resource, sys; resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0));"
        "from polanon.__main__ import main; sys.exit(main(sys.argv[1:]))"
    )
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", script, "--mapping", str(kept), SIGNED],
        capture_output=True,
        check=False,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert done.returncode == 2
    assert kept.read_text(encoding="utf-8") == '{"<PESEL_1>": "50810112354"}'


@posix
def test_a06_a_link_stays_one(tmp_path):
    target = tmp_path / "prawdziwy.json"
    target.write_text("stare", encoding="utf-8")
    link = tmp_path / "m.json"
    link.symlink_to(target)
    write_private(link, "nowe")
    assert link.is_symlink()
    assert target.read_text(encoding="utf-8") == "nowe"


@posix
def test_a06_what_is_no_file_is_written_and_not_replaced(tmp_path):
    pipe = tmp_path / "potok"
    os.mkfifo(pipe)
    reader = os.open(pipe, os.O_RDONLY | os.O_NONBLOCK)
    try:
        write_private(pipe, "mapa")
        assert os.read(reader, 100) == b"mapa"
    finally:
        os.close(reader)
    assert stat.S_ISFIFO(pipe.stat().st_mode)


@posix
@pytest.mark.parametrize("step", ["mkstemp", "replace"])
def test_a06_a_file_alone_in_a_container_is_written_in_place(tmp_path, monkeypatch, step):
    """A single file mounted from outside takes writes, but no other file in its place."""
    kept = tmp_path / "m.json"
    kept.write_text("stare", encoding="utf-8")
    kept.chmod(0o644)

    def refuse(*_, **__):
        raise OSError(errno.EROFS if step == "mkstemp" else errno.EBUSY, "refused")

    monkeypatch.setattr(_private_file.tempfile if step == "mkstemp" else os, step, refuse)
    write_private(kept, "nowe")
    assert kept.read_text(encoding="utf-8") == "nowe"
    assert stat.S_IMODE(kept.stat().st_mode) == 0o600
    with pytest.raises(OSError, match="refused"):
        write_private(tmp_path / "nowy.json", "nowe")
    assert os.listdir(tmp_path) == ["m.json"]


@posix
@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root writes any file")
def test_a06_a_read_only_mapping_is_not_replaced(tmp_path):
    kept = tmp_path / "m.json"
    kept.write_text("stare", encoding="utf-8")
    kept.chmod(0o400)
    with pytest.raises(PermissionError):
        write_private(kept, "nowe")
    assert kept.read_text(encoding="utf-8") == "stare"


@posix
def test_a06_a_file_of_another_owner_stays_theirs(tmp_path, monkeypatch):
    kept = tmp_path / "m.json"
    kept.write_text("stare", encoding="utf-8")
    before = kept.stat().st_ino
    monkeypatch.setattr(os, "geteuid", lambda: kept.stat().st_uid + 1)
    write_private(kept, "nowe")
    assert (kept.stat().st_ino, kept.read_text(encoding="utf-8")) == (before, "nowe")


def test_a06_half_a_character_and_line_ends_are_written_as_before(tmp_path):
    write_private(tmp_path / "a", "a\nż\ud83d", encoding="utf-8-sig")
    assert (tmp_path / "a").read_bytes() == b"\xef\xbb\xbfa\n\xc5\xbc\\ud83d"


def test_a06_a_report_is_saved_over_the_last_one(tmp_path):
    result = Anonymizer(default_guards(with_ner=False)).anonymize_sync(SIGNED)
    for _ in range(2):
        replacement_report(result).save(tmp_path / "r.json")
    assert os.listdir(tmp_path) == ["r.json"]
