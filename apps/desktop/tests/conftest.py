"""An engine and a server for the tests, and invented files to feed them."""

import json
import tempfile
from pathlib import Path

import pytest
from fake_ai import FakeAI, redirected

from polanon_desktop import _connections, storage
from polanon_desktop.self_test import Client
from polanon_desktop.server import Server
from polanon_desktop.session import Engine, Session

#: Invented values the sample files hold; none of them may survive masking.
SECRETS = ["Kowalski", "50810112354", "jan.kowalski@example.com", "600 100 200", "1090 1014"]


@pytest.fixture(scope="session", autouse=True)
def _watch_connections():
    _connections.watch()


@pytest.fixture(autouse=True)
def _own_count():
    """The count is one for the process: what one test connects to is not the next one's."""
    _connections._state["count"] = 0


@pytest.fixture(autouse=True)
def _own_temporary_files(tmp_path, monkeypatch):
    """A test must neither find nor sweep the files of an app that runs on this computer."""
    folder = tmp_path / "tmp"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))


@pytest.fixture(autouse=True)
def _own_data(tmp_path, monkeypatch):
    """Nor may it touch the conversations and the keys of whoever runs the tests."""
    monkeypatch.setattr(storage, "usual_folder", lambda: tmp_path / "usual")
    monkeypatch.setattr(storage, "system_store", lambda: None)


@pytest.fixture
def fake(monkeypatch):
    """An invented provider, in the place of every real one."""
    running = FakeAI()
    redirected(monkeypatch, running)
    yield running
    running.close()


@pytest.fixture(scope="session")
def engine():
    """PolAnon with the spaCy model, as the app loads it."""
    loaded = Engine()
    if not loaded.ner:
        pytest.fail("the spaCy model is not installed: python -m spacy download pl_core_news_md")
    # Whether a scan is read must not depend on the machine the tests run on.
    loaded.ocr = False
    return loaded


@pytest.fixture(scope="session")
def rules():
    """PolAnon with the rules alone, as on a computer without the model."""
    loaded = Engine(with_ner=False)
    loaded.ocr = False
    return loaded


@pytest.fixture(autouse=True)
def _no_ocr(monkeypatch):
    monkeypatch.setattr("polanon.docs.ocr.ocr_available", lambda: False)


@pytest.fixture
def session(engine):
    with Session(engine) as opened:
        yield opened


@pytest.fixture
def add(session):
    """Add bytes to the case as a file, and return its entry."""
    numbers = iter(range(1, 1000))

    def add_file(name, body, into=session):
        file_id = f"f{next(numbers)}"
        upload = into.upload_path()
        upload.write_bytes(body if isinstance(body, bytes) else body.encode("utf-8"))
        listed = into.add_file(file_id, name, upload)["files"]
        return next(entry for entry in listed if entry["id"] == file_id)

    return add_file


@pytest.fixture
def server(engine):
    with Server(load=lambda: engine) as running:
        yield running


@pytest.fixture
def client(server):
    """A client that has opened a case."""
    calls = Client(server)
    assert calls.open()["state"] == "ready"
    return calls


def pdf_with_text(text):
    """A minimal one-page PDF that draws `text`; no library that writes PDFs is needed."""
    content = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode("latin-1") if text else b""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 200] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    body, offsets = b"%PDF-1.4\n", []
    for number, payload in enumerate(objects, 1):
        offsets.append(len(body))
        body += b"%d 0 obj\n" % number + payload + b"\nendobj\n"
    start = len(body)
    body += b"xref\n0 6\n0000000000 65535 f \n"
    body += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return body + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % start


@pytest.fixture(scope="session")
def samples(tmp_path_factory) -> Path:
    """A folder of invented documents, one of each kind the app takes, and some it refuses."""
    from docx import Document
    from openpyxl import Workbook

    folder = tmp_path_factory.mktemp("pliki")
    document = Document()
    document.add_heading("Umowa zlecenia", 1)
    paragraph = document.add_paragraph("Zleceniobiorca: ")
    paragraph.add_run("Jan Kowalski").bold = True
    paragraph.add_run(", PESEL 50810112354, zam. ul. Lipowa 5, 00-950 Warszawa.")
    document.add_paragraph(
        "Przelew dla Jana Kowalskiego na konto PL61 1090 1014 0000 0712 1981 2874."
    )
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "E-mail"
    table.cell(0, 1).text = "jan.kowalski@example.com"
    document.save(str(folder / "umowa.docx"))

    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Klient", "E-mail", "Kwota"])
    sheet.append(["Jan Kowalski", "jan.kowalski@example.com", 1200.5])
    sheet["D2"] = "=C2*2"
    workbook.save(str(folder / "klienci.xlsx"))

    text = "Jan Kowalski, PESEL 50810112354, jan.kowalski@example.com"
    (folder / "pismo.pdf").write_bytes(pdf_with_text(text))
    (folder / "lista.csv").write_text(
        "klient,telefon\nJan Kowalski,600 100 200\n", encoding="utf-8"
    )
    people = {"klient": "Jan Kowalski", "email": "jan.kowalski@example.com"}
    (folder / "dane.json").write_text(json.dumps(people), encoding="utf-8")
    (folder / "notatka.txt").write_text(
        "Odpisz Janowi Kowalskiemu, tel. 600 100 200.", encoding="utf-8"
    )

    (folder / "skan.jpg").write_bytes(b"\xff\xd8\xff\xe0" + b"\0" * 64)
    (folder / "skan.pdf").write_bytes(pdf_with_text(""))
    (folder / "stary.doc").write_bytes(b"\xd0\xcf\x11\xe0" + b"\0" * 64)
    (folder / "zepsuty.docx").write_bytes(b"PK\x03\x04 this is no archive")
    return folder
