"""What the library says in errors, logs and ``repr``, and what it keeps: no value in any of them.

Every test sends an invented surname, `MARKER`, down a path that fails or is logged, and looks for
it wherever the library writes. Findings A89-A104 of the audit.
"""

import asyncio
import hashlib
import io
import json
import logging
import os
import stat
import traceback
import warnings
from types import SimpleNamespace

import pytest

from polanon import (
    Anonymizer,
    Guard,
    InMemoryMappingStore,
    JudgeFinding,
    MaskedTurn,
    MaskingUnavailableError,
    Pseudonyms,
    Span,
    StoredValue,
    default_guards,
)
from polanon.docs import UnsupportedFileError, extract_text, mask_file
from polanon.guards.ner import NerGuard
from polanon.report import replacement_report

MARKER = "Zymuntowna123"
PESEL = "50810112354"
TEXT = f"Klientka Anna {MARKER}, PESEL {PESEL}, mail {MARKER}@example.com"
KEY = bytes(range(32))
HALF = "\ud83d"  # half an emoji, as a text cut in the middle of one ends

posix_modes = pytest.mark.skipif(os.name != "posix", reason="POSIX file modes")


def rules(**options):
    return Anonymizer(default_guards(with_ner=False), **options)


def logged_with_its_chain(error):
    """What ``logger.exception`` writes of an error, the source lines aside: they are no data."""
    out = io.StringIO()
    logger = logging.Logger("test")
    logger.addHandler(logging.StreamHandler(out))
    logger.error("it failed", exc_info=error)
    written = out.getvalue()
    assert type(error).__name__ in written
    messages = []
    seen = traceback.TracebackException.from_exception(error)
    while seen is not None:
        messages += seen.format_exception_only()
        seen = seen.__cause__ or (None if seen.__suppress_context__ else seen.__context__)
    return "".join(messages)


def assert_silent(error):
    for said in (str(error), repr(error), logged_with_its_chain(error)):
        assert MARKER.lower() not in said.lower()
        assert PESEL not in said


# --- A89: the error behind a refusal -------------------------------------------------------------


class Quoting(Guard):
    """A guard that fails and quotes the text, as many parsers do."""

    name = "quoting"

    def detect(self, text, enabled):
        raise ValueError(f"cannot parse {text!r}")


class Failing(InMemoryMappingStore):
    """A store whose driver quotes the row, as PostgreSQL does in DETAIL."""

    def __init__(self, method):
        super().__init__()
        self.method = method

    def get(self, tokens):
        if self.method == "get":
            raise RuntimeError(f"cannot read the row of {MARKER}")
        return super().get(tokens)

    def add(self, entries):
        values = ", ".join(entry.value for entry in entries.values())
        raise RuntimeError(f"duplicate key; DETAIL: Failing row contains ({values}, {MARKER})")


def _masked_file(tmp_path):
    source = tmp_path / "pismo.txt"
    source.write_text(TEXT, encoding="utf-8")
    mask_file(source, tmp_path / "kopia.txt", Anonymizer([Quoting()]))


def _stable():
    return rules(pseudonyms=Pseudonyms(KEY))


REFUSALS = {
    "a turn": lambda tmp_path: MaskedTurn(Anonymizer([Quoting()])).mask(TEXT),
    "passages": lambda tmp_path: Anonymizer([Quoting()]).mask_chunks([TEXT]),
    "a file": _masked_file,
    "a store that is read": lambda tmp_path: _stable().index_chunks([TEXT], Failing("get")),
    "a store that is written": lambda tmp_path: _stable().index_chunks([TEXT], Failing("add")),
    "a question": lambda tmp_path: _stable().mask_query(TEXT, Failing("get")),
}


@pytest.mark.parametrize("path", REFUSALS)
def test_a89_a_refusal_carries_no_value_not_even_in_its_cause(path, tmp_path):
    with pytest.raises(MaskingUnavailableError) as raised:
        REFUSALS[path](tmp_path)
    assert_silent(raised.value)
    # What a log needs to find the fault is said: the type, and the line of code.
    assert "(test_privacy.py:" in str(raised.value)
    assert MARKER in str(raised.value.__context__)  # still there for a debugger


def test_a89_known_values_that_fail_are_not_quoted(monkeypatch):
    def refuse(terms):
        raise ValueError(f"cannot read {terms}")

    monkeypatch.setattr("polanon.turn.DenylistGuard", refuse)
    with pytest.raises(MaskingUnavailableError) as raised:
        MaskedTurn(rules(), known=[MARKER])
    assert_silent(raised.value)


# --- A90: repr -----------------------------------------------------------------------------------


def _shown():
    result = rules().anonymize_sync(TEXT)
    store = InMemoryMappingStore()
    masked = _stable().index_chunks([TEXT], store)
    report = replacement_report(result)
    return {
        "AnonymizationResult": result,
        "MaskedChunks": masked,
        "ReplacementReport": report,
        "Replacement": next(row for row in report if row.original == PESEL),
        "StoredValue": StoredValue(MARKER, "ab12"),
        "JudgeFinding": JudgeFinding(MARKER, "PERSON", f"{MARKER} is a surname"),
    }


@pytest.mark.parametrize(
    "name",
    [
        "AnonymizationResult",
        "MaskedChunks",
        "ReplacementReport",
        "Replacement",
        "StoredValue",
        "JudgeFinding",
    ],
)
def test_a90_the_repr_of_a_result_holds_no_original(name, caplog):
    shown = _shown()[name]
    with caplog.at_level(logging.INFO):
        logging.getLogger("app").info("%r and %s", shown, shown)
    assert name in caplog.text
    assert MARKER.lower() not in caplog.text.lower()
    assert PESEL not in caplog.text


def test_a90_the_repr_still_tells_results_apart():
    result = rules().anonymize_sync(TEXT)
    assert "<PESEL_1>" in repr(result)
    assert result.original == TEXT
    assert PESEL in result.mapping.values()
    assert result != rules().anonymize_sync(TEXT + " inny")


# --- A91: file names in the log ------------------------------------------------------------------


def test_a91_a_damaged_file_is_logged_by_its_kind(tmp_path, caplog):
    path = tmp_path / f"umowa_{MARKER}.json"
    path.write_bytes(b"\x00\x01")
    with caplog.at_level(logging.DEBUG), pytest.raises(UnsupportedFileError) as raised:
        mask_file(path, tmp_path / "kopia.json", rules())
    assert_silent(raised.value)
    assert MARKER not in caplog.text
    assert raised.value.filename == str(path)  # the program that asked is told which


@pytest.mark.parametrize("suffix", [".pdf", ".docx", ".xlsx"])
def test_a91_a_file_no_parser_reads_is_logged_by_its_kind(suffix, tmp_path, caplog):
    pytest.importorskip({".pdf": "pypdf", ".docx": "docx", ".xlsx": "openpyxl"}[suffix])
    path = tmp_path / f"umowa_{MARKER}{suffix}"
    path.write_bytes(b"%PDF-1.4 x")
    with caplog.at_level(logging.DEBUG), pytest.raises(UnsupportedFileError):
        extract_text(path)
    assert MARKER not in caplog.text
    assert f"could not read a {suffix} file" in caplog.text


@pytest.mark.parametrize("ocr", [True, False])
def test_a91_a_scan_is_logged_by_its_kind(ocr, tmp_path, caplog, monkeypatch):
    pytest.importorskip("pypdf")
    from polanon.docs import ocr as reader
    from tests.docs_files import pdf_lines, pdf_of

    monkeypatch.setattr(reader, "ocr_available", lambda: ocr)
    monkeypatch.setattr(reader, "ocr_page", lambda page: "")
    path = tmp_path / f"skan_{MARKER}.pdf"
    # A scan OCR reads nothing on; or, without OCR, a scan beside a page of text.
    pages = () if ocr else (pdf_lines((72, 700, "Tekst pisma, dosyc dlugi, zeby byl trescia.")),)
    pdf_of(path, *pages, scans=1)
    with caplog.at_level(logging.DEBUG):
        extract_text(path)
    assert "a .pdf file" in caplog.text
    assert MARKER not in caplog.text


def test_a91_what_a_docx_holds_unread_is_logged_by_its_kind(tmp_path, caplog, monkeypatch):
    docx = pytest.importorskip("docx")
    from polanon.docs import _docx_text

    monkeypatch.setattr(_docx_text, "unread", lambda document: ["charts"])
    path = tmp_path / f"umowa_{MARKER}.docx"
    docx.Document().save(str(path))
    extract_text(path)
    assert "a .docx file holds charts" in caplog.text
    assert MARKER not in caplog.text


# --- A92, A100: what the memory of the spaCy guard tells -----------------------------------------


class _Nothing:
    """A document the model finds nothing in."""

    ents = ()

    def __iter__(self):
        return iter(())


def counting():
    """A spaCy guard with a model that counts the texts it reads and finds nothing."""
    guard = NerGuard(ml_filter=False)
    guard.read = []

    def nlp(piece):
        guard.read.append(piece)
        return _Nothing()

    guard._nlp = nlp
    return guard


def _calls(guard, *headers, **settings):
    """Send one text through a gateway once for each set of headers; how often it was read."""
    httpx = pytest.importorskip("httpx")
    from polanon.gateway.app import Gateway, GatewayConfig

    app = Gateway(
        Anonymizer([*default_guards(with_ner=False), guard]),
        GatewayConfig(upstream="https://provider.test/v1", **settings),
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"choices": []})),
    )
    body = {"model": "m", "messages": [{"role": "user", "content": TEXT}]}
    counts = []

    async def send():
        for address, sent in headers:
            transport = httpx.ASGITransport(app=app, client=(address, 50000))
            async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as gw:
                before = guard.read.count(TEXT)
                answer = await gw.post("/v1/chat/completions", json=body, headers=sent)
                assert answer.status_code == 200
                counts.append(guard.read.count(TEXT) - before)

    asyncio.run(send())
    return counts


def test_a92_a_client_learns_nothing_from_a_text_another_client_sent():
    anna, jan = {"authorization": "Bearer key-of-anna"}, {"authorization": "Bearer key-of-jan"}
    here, there = "10.0.0.1", "10.0.0.2"
    # Read for Anna, remembered for Anna; read again for Jan, as if nobody had sent it.
    assert _calls(counting(), (here, anna), (here, anna), (here, jan)) == [1, 0, 1]
    assert _calls(counting(), (here, {"x-api-key": "a"}), (here, {"x-api-key": "b"})) == [1, 1]
    # One key for all, and two machines.
    shared = {"authorization": "Bearer shared"}
    asked = [(here, shared), (there, shared), (there, shared)]
    assert _calls(counting(), *asked, gateway_key="shared") == [1, 1, 0]


def test_a92_the_masking_processes_keep_clients_apart_too():
    from polanon.gateway import workers

    guard = counting()
    before, workers._state = workers._state, (Anonymizer([guard]), SimpleNamespace())
    try:
        for client in ("a", "a", "b"):
            workers._mask(1, "text", {"text": TEXT}, None, "refuse", None, client)
    finally:
        workers._state = before
    assert len(guard.read) == 2


def test_a92_the_extension_api_keeps_clients_apart_too():
    httpx = pytest.importorskip("httpx")
    from polanon.gateway.app import Gateway, GatewayConfig

    guard = counting()
    app = Gateway(Anonymizer([guard]), GatewayConfig())

    async def send():
        for address in ("10.0.0.1", "10.0.0.2", "10.0.0.2"):
            transport = httpx.ASGITransport(app=app, client=(address, 50000))
            async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as gw:
                assert (await gw.post("/polanon/mask", json={"text": TEXT})).status_code == 200

    asyncio.run(send())
    assert len(guard.read) == 2


def test_a92_a_gateway_may_remember_no_text_at_all(monkeypatch):
    pytest.importorskip("httpx")
    from polanon.gateway.__main__ import _anonymizer, _parser

    installed = {"spacy", "pl_core_news_md"}
    monkeypatch.setattr(
        "importlib.util.find_spec", lambda name: object() if name in installed else None
    )
    for options, remembered in (([], True), (["--forget-texts"], False)):
        anonymizer, detection = _anonymizer(_parser().parse_args(options), {})
        assert (anonymizer.guards[-1].cache_texts > 0) is remembered
        assert ("every text read anew" in detection) is not remembered


def test_a100_a_text_is_remembered_by_no_plain_hash():
    guard = counting()
    guard.detect(PESEL, {"PERSON"})
    kept = repr([*guard._found, *guard._words, *guard._reviewed])
    assert guard._found
    assert hashlib.sha256(PESEL.encode()).hexdigest() not in kept


def test_a100_nor_by_the_arbiter():
    from polanon.guards.arbiter import ArbiterGuard, _Reading

    guard = ArbiterGuard()
    guard._read_text = lambda text: _Reading()
    guard.detect(PESEL, {"PERSON"})
    assert guard._read
    assert hashlib.sha256(PESEL.encode()).hexdigest() not in guard._read


# --- A93, A95: the report ------------------------------------------------------------------------


@pytest.fixture
def usual_umask():
    if os.name == "posix":
        before = os.umask(0o022)
        yield
        os.umask(before)
    else:
        yield


@posix_modes
@pytest.mark.usefixtures("usual_umask")
@pytest.mark.parametrize("name", ["zamiany.csv", "zamiany.json"])
@pytest.mark.parametrize("exists", [False, True])
def test_a93_a_saved_report_is_readable_by_its_owner_only(name, exists, tmp_path):
    path = tmp_path / name
    if exists:
        path.write_text("stary raport, dłuższy niż nowy" * 100, encoding="utf-8")
        path.chmod(0o644)
    report = replacement_report(rules().anonymize_sync(TEXT))
    report.save(path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    if name.endswith(".json"):
        assert json.loads(path.read_text(encoding="utf-8")) == json.loads(report.to_json())
    else:
        assert path.read_text(encoding="utf-8-sig") == report.to_csv()


def test_a95_a_report_may_leave_the_originals_out(tmp_path):
    report = replacement_report(rules().anonymize_sync(TEXT))
    report.save(tmp_path / "r.csv", originals=False)
    report.save(tmp_path / "r.json", originals=False)
    table = (tmp_path / "r.csv").read_text(encoding="utf-8-sig")
    rows = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert table.splitlines()[0] == "token,entity_type,occurrences"
    assert "<PESEL_1>,PESEL,1" in table.splitlines()
    assert {"token": "<PESEL_1>", "entity_type": "PESEL", "occurrences": 1} in rows
    for written in (table, json.dumps(rows, ensure_ascii=False)):
        assert MARKER not in written
        assert PESEL not in written


def test_a95_the_command_line_leaves_them_out_too(tmp_path, capsys):
    from polanon.__main__ import main

    source, target = tmp_path / "pismo.txt", tmp_path / "r.csv"
    source.write_text(TEXT, encoding="utf-8")
    keep = ["--mapping", str(tmp_path / "m.json")]
    options = ["--report", str(target), "--report-without-originals"]
    assert main(["--file", str(source), *keep, *options]) == 0
    assert PESEL not in target.read_text(encoding="utf-8-sig")
    with pytest.raises(SystemExit):
        main(["--report-without-originals", "tekst"])
    assert "needs --report" in capsys.readouterr().err


# --- A96: half a character -----------------------------------------------------------------------


class Whole(Guard):
    """Masks the whole text as a secret."""

    name = "whole"

    def detect(self, text, enabled):
        return [Span(0, len(text), "SECRET")]


def test_a96_a_value_with_half_a_character_gets_a_stable_token():
    masker = Anonymizer([Whole()], pseudonyms=Pseudonyms(KEY))
    result = masker.anonymize_sync(TEXT + HALF)
    assert MARKER not in result.anonymized
    assert Anonymizer.restore(result.anonymized, result.mapping) == TEXT + HALF
    assert result.anonymized == masker.anonymize_sync(TEXT + HALF).anonymized
    assert result.anonymized != masker.anonymize_sync(TEXT + "\ud83e").anonymized


@pytest.mark.parametrize("name", ["r.csv", "r.json"])
def test_a96_a_report_and_a_mapping_with_half_a_character_are_written(name, tmp_path):
    from polanon.__main__ import _read_mapping, _write_mapping

    mapping = {"<SEKRET_1>": MARKER + HALF}
    _write_mapping(str(tmp_path / "m.json"), mapping)
    assert _read_mapping(str(tmp_path / "m.json")) == mapping
    replacement_report(mapping).save(tmp_path / name)
    assert MARKER + "\\ud83d" in (tmp_path / name).read_text(encoding="utf-8-sig")


# --- A97: a key that is not random ---------------------------------------------------------------


@pytest.mark.parametrize(
    "key", [b"\x00" * 32, b"a" * 40, b"haslo123" * 4, bytes(range(16)) * 2], ids=repr
)
def test_a97_a_key_that_is_plainly_not_random_gets_a_warning(key):
    with pytest.warns(UserWarning, match="not random") as caught:
        Pseudonyms(key)
    assert key[:8].decode("latin-1") not in str(caught[0].message)
    assert caught[0].filename == __file__


def test_a97_random_keys_pass_without_one():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for _ in range(200):
            Pseudonyms(os.urandom(32))
            Pseudonyms(os.urandom(32).hex().encode())


# --- A103: a judge that fails ---------------------------------------------------------------------


class Down:
    """A judge that fails and quotes what it was sent."""

    name = "sedzia"

    async def review(self, masked_text):
        raise RuntimeError(f"cannot review {MARKER}")


async def test_a103_a_judge_that_fails_is_logged_and_not_quoted(caplog):
    result = await rules(judge=Down()).anonymize(TEXT)
    assert result.judge_failed
    assert [record.levelname for record in caplog.records] == ["WARNING"]
    assert "'sedzia' failed with RuntimeError" in caplog.text
    assert MARKER not in caplog.text
