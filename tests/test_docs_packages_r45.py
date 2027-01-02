"""What reading documents asks of the packages around it: A05 and A07."""

import ast
import logging
import threading
import tomllib
from pathlib import Path

import pytest

import polanon
from polanon.docs import UnsupportedFileError, extract_text

from .docs_files import pdf_with_text

ROOT = Path(__file__).parents[1]
#: The name a package is imported by, where it is not the one it is installed by.
INSTALLED_AS = {"docx": "python-docx", "PIL": "pillow"}


@pytest.fixture
def pypdf_logger():
    logger = logging.getLogger("pypdf")
    before = logger.level
    yield logger
    logger.setLevel(before)


@pytest.mark.parametrize("level", [logging.NOTSET, logging.DEBUG, logging.ERROR, logging.CRITICAL])
def test_a05_reading_a_pdf_leaves_the_level_of_its_logger(tmp_path, pypdf_logger, level):
    pytest.importorskip("pypdf")
    pdf_with_text(tmp_path / "a.pdf", "Umowa")
    (tmp_path / "b.pdf").write_text("to nie jest PDF", encoding="utf-8")
    pypdf_logger.setLevel(level)
    assert "Umowa" in extract_text(tmp_path / "a.pdf")
    assert pypdf_logger.level == level
    with pytest.raises(UnsupportedFileError):
        extract_text(tmp_path / "b.pdf")
    assert pypdf_logger.level == level


def test_a05_its_warnings_stay_out_of_the_log_while_a_file_is_read(
    tmp_path, pypdf_logger, monkeypatch, caplog
):
    pytest.importorskip("pypdf")
    from polanon.docs import _pdf

    def noisy(page):
        logging.getLogger("pypdf._reader").warning("invalid pdf header: b'Jan Kowalski'")
        logging.getLogger("pypdf._reader").error("stopped")
        return "Umowa"

    monkeypatch.setattr(_pdf, "page_text", noisy)
    pypdf_logger.setLevel(logging.NOTSET)
    pdf_with_text(tmp_path / "a.pdf", "Umowa")
    with caplog.at_level(logging.DEBUG):
        extract_text(tmp_path / "a.pdf")
        logging.getLogger("pypdf._reader").warning("of the application's own reading")
    assert [record.getMessage() for record in caplog.records if record.name[:5] == "pypdf"] == [
        "stopped",
        "of the application's own reading",
    ]


def test_a05_the_last_of_the_threads_puts_the_level_back(pypdf_logger):
    from polanon.docs.extract import _quiet_pypdf

    pypdf_logger.setLevel(logging.INFO)
    inside, leave = threading.Event(), threading.Event()

    def reads():
        with _quiet_pypdf:
            inside.set()
            leave.wait(10)

    thread = threading.Thread(target=reads)
    thread.start()
    assert inside.wait(10)
    with _quiet_pypdf:
        pass
    assert pypdf_logger.level == logging.ERROR  # the other one still reads
    leave.set()
    thread.join()
    assert pypdf_logger.level == logging.INFO


def test_a05_a_log_that_is_quieter_already_stays_so(pypdf_logger):
    from polanon.docs.extract import _quiet_pypdf

    pypdf_logger.setLevel(logging.NOTSET)
    root = logging.getLogger()
    before = root.level
    root.setLevel(logging.CRITICAL)
    try:
        with _quiet_pypdf:
            assert pypdf_logger.level == logging.NOTSET
    finally:
        root.setLevel(before)


def test_a05_a_level_the_application_sets_meanwhile_is_kept(pypdf_logger):
    from polanon.docs.extract import _quiet_pypdf

    pypdf_logger.setLevel(logging.NOTSET)
    with _quiet_pypdf:
        pypdf_logger.setLevel(logging.CRITICAL)
    assert pypdf_logger.level == logging.CRITICAL


def _imported_by_the_readers():
    # Where Python finds the package: the job that tests the wheel moves the source tree aside.
    for path in (Path(polanon.__file__).parent / "docs").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                yield from (alias.name.partition(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                yield str(node.module).partition(".")[0]


def test_a07_the_extras_declare_every_package_the_readers_import():
    import sys

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extras = project["optional-dependencies"]
    declared = {
        requirement.partition(">")[0].partition("=")[0]
        for requirement in extras["docs"] + extras["ocr"] + extras["blackout"]
    }
    imported = {
        INSTALLED_AS.get(name, name)
        for name in _imported_by_the_readers()
        if name not in sys.stdlib_module_names and name != "polanon"
    }
    assert "lxml" in imported
    assert imported <= declared
