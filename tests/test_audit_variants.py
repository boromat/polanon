"""Inputs nobody had tried on the repairs of the audit: the same finding, written another way.

Each test fails on the code before it, with invented data only. The numbers are those of
``docs/audyt/ZNALEZISKA.md``.
"""

import hashlib
import json
import socket
import threading
import time

import httpx
import pytest

from polanon import Anonymizer, MaskedTurn, default_guards, tokens_in
from polanon.gateway.app import Gateway, GatewayConfig

ANONYMIZER = Anonymizer(default_guards(with_ner=False))


def masked(text):
    result = ANONYMIZER.anonymize_sync(text)
    assert Anonymizer.restore(result.anonymized, result.mapping) == text
    return result.anonymized


# --- A169: a surname's form at the end of a line ---


@pytest.mark.parametrize(
    ("name", "form"),
    [("Paweł Wróbel", "Wróblem"), ("Paweł Wróbel", "Wróbla"), ("Adam Duda", "Dudy")],
)
@pytest.mark.parametrize("end", ["\n", "\r\n", " \n", "\n\n", "\n  "])
@pytest.mark.parametrize("following", ["Umowa", "Załącznik nr 2", "Prezes"])
def test_a169_a_surname_that_ends_a_line_is_masked(name, form, end, following):
    out = masked(f"Klient: {name}. Pismo, potem {form}{end}{following} w teczce.")
    assert form not in out
    assert following in out


def test_a169_a_surname_that_ends_a_line_is_masked_far_into_a_text():
    text = "Klient: Paweł Wróbel.\n" + "Pismo  wysłano.\n" * 300 + "Potem z Wróblem\nUmowa"
    assert "Wróblem" not in masked(text)


@pytest.mark.parametrize("place", ["Sowie Góry", "Sowie  Góry"])
def test_a169_a_place_on_one_line_stays(place):
    assert "Sowie" in masked(f"Klient: Adam Sowa. Jedziemy w {place} jutro.")


# --- A170: a value on the line under its label ---


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("Nazwisko:\nŻółw\nImię:\nSzczepan", "Żółw"),
        ("Nazwisko: \r\n  Żółw\r\n", "Żółw"),
        ("Adres zamieszkania:\nLipowa 5\n26-600 Radom", "Lipowa 5"),
        ("Adres zamieszkania to Lipowa 5.", "Lipowa 5"),
        ("adres zameldowania \u2013 Lipowa 5", "Lipowa 5"),
    ],
)
def test_a170_a_value_under_its_label_is_masked(text, value):
    assert value not in masked(text)


@pytest.mark.parametrize(
    "text",
    [
        "Nazwisko:\nImię:\nTelefon:",
        "Nazwisko:\nOświadczam, że dane są prawdziwe.",
        "Nazwisko:\n\nZałącznik",
        "Adres:\nWindows",
    ],
)
def test_a170_an_empty_form_stays(text):
    assert masked(text) == text


# --- A171: labels of identifiers and dates of birth ---


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("dowód osobisty seria i nr: ABC 123456", "123456"),
        ("nr dow. osob. ABC 123456", "123456"),
        ("dowód osobisty ABC/123456", "123456"),
        ("dowód osobisty ABC 123 456", "123 456"),
        ("PESEL (klienta): 44051401350", "44051401350"),
        ("PESEL -> 44051401350", "44051401350"),
        ("data ur: 12.03.1985", "12.03.1985"),
        ("po dacie urodzenia 12.03.1985", "12.03.1985"),
        ("Dzień urodzenia: 12.03.1985", "12.03.1985"),
        ("data urodzenia: 12. 03. 1985", "1985"),
        ("data urodzenia: 1985-3-12", "1985"),
        ("ur. 12-go marca 1985", "marca 1985"),
        ("hasłem jest Zima2026!", "Zima2026"),
        ("BLIK: 123456", "123456"),
    ],
)
def test_a171_a_value_after_a_label_written_another_way_is_masked(text, value):
    assert value not in masked(text)


@pytest.mark.parametrize(
    "text",
    [
        "Zapłacono BLIK: 123456 zł",
        "Zapłacono BLIK: 123 456 PLN",
        "Razem XYZ 123 456",
        "Zamówienie ABC/123456",
        "Termin: 2025-3-12",
        "Hasłem jest podstawa bezpieczeństwa",
    ],
)
def test_a171_what_only_looks_like_one_stays(text):
    assert masked(text) == text


# --- A172: somebody's own XML, indented ---


def test_a172_a_value_on_its_own_line_in_xml_is_masked(tmp_path):
    pytest.importorskip("docx")
    import zipfile

    from polanon.docs import mask_file
    from tests.docs_files import docx_of

    source, target = tmp_path / "a.docx", tmp_path / "b.docx"
    data = "<k><nazwisko>\n  Wichrowska\n</nazwisko><krs> 0000123450 </krs></k>"
    body = "<w:p><w:r><w:t>x</w:t></w:r></w:p>"
    docx_of(source, body, {"customXml/item5.xml": ("", "application/xml", data.encode())})
    mapping = mask_file(source, target, ANONYMIZER).mapping
    with zipfile.ZipFile(target) as archive:
        copy = archive.read("customXml/item5.xml").decode()
    assert "Wichrowska" not in copy
    assert "0000123450" not in copy
    assert "<nazwisko>\n  <" in copy.replace("&lt;", "<")
    assert "Wichrowska" in mapping.values()


# --- A173: JSON in a fenced block ---

QUOTED = 'Zakład "Wichura"'


@pytest.mark.parametrize(
    ("before", "after"),
    [("```json\n", "\n```"), ("Oto wynik:\n\n```\n", "\n```\nGotowe."), ("  ```json\n", "\n  ```")],
)
def test_a173_json_in_a_fenced_block_stays_json(before, after):
    turn = MaskedTurn(ANONYMIZER, mapping={"<ORG_1>": QUOTED})
    answer = f'{before}{{"nazwa": "<ORG_1>"}}{after}'
    for restored in (turn.restore(answer), turn.restore_data([answer])[0]):
        assert restored.startswith(before)
        assert restored.endswith(after)
        inside = restored.removeprefix(before).removesuffix(after)
        assert json.loads(inside) == {"nazwa": QUOTED}


def test_a173_two_blocks_and_the_text_around_them_are_restored():
    turn = MaskedTurn(ANONYMIZER, mapping={"<ORG_1>": QUOTED})
    block = '```json\n["<ORG_1>"]\n```\n'
    restored = turn.restore(f"<ORG_1>\n{block}<ORG_1>\n{block}```\n<ORG_1>\n```\n{'[' * 20_000}")
    escaped = json.dumps([QUOTED], ensure_ascii=False)
    assert restored.count(escaped) == 2
    assert restored.count(QUOTED) == 3


def test_a173_the_gateway_restores_a_fenced_block_as_json():
    from polanon.gateway.payloads import _restored

    answer = '```json\n{"nazwa": "<ORG_1>"}\n```'
    content = _restored({"content": answer}, {"<ORG_1>": QUOTED})["content"]
    assert json.loads(content.removeprefix("```json\n").removesuffix("\n```"))["nazwa"] == QUOTED


# --- A175: a client's key under a name no API reads ---


@pytest.mark.parametrize(
    "name",
    [
        *("openai-apikey", "openai-key-id", "x-stainless-auth", "anthropic-secret-value"),
        *("openai-credential", "openai-bearer", "anthropic-cookie", "openai-pass"),
    ],
)
async def test_a175_a_header_that_names_a_secret_stays_at_the_gateway(name):
    seen = await _headers_sent({name: "tajne-1", "openai-organization": "org-1"})
    assert name not in seen
    assert seen["openai-organization"] == "org-1"


@pytest.mark.parametrize(
    "name", ["anthropic-version", "anthropic-beta", "openai-project", "x-stainless-lang"]
)
async def test_a175_the_headers_an_api_reads_go_on(name):
    assert (await _headers_sent({name: "1"}))[name] == "1"


async def _headers_sent(headers):
    seen = {}

    def provider(request):
        seen.update(request.headers)
        return httpx.Response(200, json={"data": []})

    config = GatewayConfig(upstream="https://api.example.com/v1")
    app = Gateway(ANONYMIZER, config, transport=httpx.MockTransport(provider))
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        assert (await client.get("/v1/models", headers=headers)).status_code == 200
    return seen


# --- A176: a connection in use is not one left open ---


def test_a176_a_connection_that_keeps_calling_is_not_closed():
    uvicorn = pytest.importorskip("uvicorn")
    from polanon.gateway._server import server_config

    app = Gateway(ANONYMIZER, GatewayConfig(request_timeout=0.4))
    server = uvicorn.Server(server_config(app, "127.0.0.1", 0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        while not server.started:
            time.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        call = b"GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n"
        with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
            for _ in range(16):  # twice the time a client has to begin a request
                connection.sendall(call)
                answered = b""
                while b'"language_model"' not in answered:  # the head and the body come apart
                    received = connection.recv(4096)
                    assert received
                    answered += received
                time.sleep(0.05)
            connection.sendall(call[:20])  # begun and never finished: closed as before
            assert connection.recv(4096) == b""
    finally:
        server.should_exit = True
        thread.join(5)


# --- A177: more surnames that change their stem ---


@pytest.mark.parametrize(
    ("surname", "form"),
    [("Orzeł", "Orła"), ("Kocioł", "Kotłem"), ("Łokieć", "Łokcia"), ("Paznokieć", "Paznokciowi")],
)
def test_a177_the_forms_of_a_surname_that_loses_its_vowel_are_masked(surname, form):
    assert form not in masked(f"Klient: Paweł {surname}. Pismo do {form} wysłano.")


# --- A178: a birth date in three cells ---


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("a.csv", "Data urodzenia,12,03,1985\n"),
        ("a.csv", "Data urodzenia,1985,3,12\n"),
        ("a.csv", "Data urodzenia:\n12,03,1985\n"),
    ],
)
def test_a178_a_birth_date_in_three_cells_of_a_csv_is_masked(tmp_path, name, text):
    from polanon.docs import mask_file

    source, target = tmp_path / name, tmp_path / "b.csv"
    source.write_text(text, encoding="utf-8")
    mask_file(source, target, ANONYMIZER)
    assert "1985" not in target.read_text(encoding="utf-8")
    assert "<DATA_URODZENIA_1>" in target.read_text(encoding="utf-8")


def test_a178_three_numbers_of_a_table_are_no_birth_date(tmp_path):
    from polanon.docs import mask_file

    source, target = tmp_path / "a.csv", tmp_path / "b.csv"
    text = "Lp.,Klasa,Rok,Data urodzenia\n1,5,2001,\n2,6,2002,\n"
    source.write_text(text, encoding="utf-8")
    mask_file(source, target, ANONYMIZER)
    assert target.read_text(encoding="utf-8") == text


def test_a178_a_birth_date_in_three_cells_of_a_word_form_is_masked(tmp_path):
    pytest.importorskip("docx")
    from polanon.docs import extract_text, mask_file
    from tests.docs_files import docx_of

    cells = "".join(
        f"<w:tc><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:tc>"
        for text in ("Data urodzenia", "12", "03", "1985")
    )
    source, target = tmp_path / "a.docx", tmp_path / "b.docx"
    docx_of(source, f"<w:tbl><w:tr>{cells}</w:tr></w:tbl>")
    mask_file(source, target, ANONYMIZER)
    assert "1985" not in extract_text(target)


def test_a178_a_birth_date_in_three_cells_of_a_sheet_is_masked(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    from polanon.docs import extract_text, mask_file

    book = openpyxl.Workbook()
    book.active.append(["Data urodzenia", 12, 3, 1985])
    book.save(tmp_path / "a.xlsx")
    mask_file(tmp_path / "a.xlsx", tmp_path / "b.xlsx", ANONYMIZER)
    assert "1985" not in extract_text(tmp_path / "b.xlsx")


# --- A179: a birth date a formula reads from a text ---


@pytest.mark.parametrize(("text", "stays"), [("12.03.1985", False), ("31.02.1985", True)])
def test_a179_a_birth_date_as_the_text_of_a_formula_is_masked(tmp_path, text, stays):
    import datetime

    openpyxl = pytest.importorskip("openpyxl")
    from polanon.docs import mask_file

    book = openpyxl.Workbook()
    book.active.append(["Lp.", "Data urodzenia", "Wiek"])
    book.active.append([1, datetime.date(1985, 3, 12), f'=DATEVALUE("{text}")'])
    book.save(tmp_path / "a.xlsx")
    mask_file(tmp_path / "a.xlsx", tmp_path / "b.xlsx", ANONYMIZER)
    formula = openpyxl.load_workbook(tmp_path / "b.xlsx").active["C2"].value
    assert (text in formula) is stays


# --- A180: an event stream that begins with a byte order mark ---


@pytest.mark.parametrize("size", [1, 2, 4, 1000])
async def test_a180_the_first_event_after_a_mark_is_read(size):
    from polanon.gateway.app import _event_lines

    async def chunks():
        raw = "\ufeffdata: 1\r\n\r\ndata: ł\n".encode()
        for at in range(0, len(raw), size):
            yield raw[at : at + size]

    assert [line async for line in _event_lines(chunks())] == ["data: 1", "", "data: ł"]


async def test_a180_a_stream_of_two_bytes_is_not_lost():
    from polanon.gateway.app import _event_lines

    async def chunks():
        yield b"\n:"

    assert "".join([line async for line in _event_lines(chunks())]).strip() == ":"


# --- A181: a key that counts ---


@pytest.mark.parametrize("key", [bytes(range(32)), bytes(range(200, 100, -2))])
def test_a181_a_key_of_successive_bytes_is_warned_about(key):
    from polanon import Pseudonyms

    with pytest.warns(UserWarning, match="not random"):
        Pseudonyms(key)


# --- findings of R19-R22 that had no test of their own ---


def test_a32_the_mapping_of_each_passage_holds_what_that_passage_masks():
    from polanon import Pseudonyms, mask_chunks

    texts = ["Klient Jan Kowalski", "bez danych", "umowa Jana Kowalskiego, PESEL 44051401359"]
    stable = Anonymizer(
        default_guards(with_ner=False), pseudonyms=Pseudonyms(hashlib.sha256(b"test").digest())
    )
    result = mask_chunks(stable, texts)
    for text, out, mapping in zip(texts, result.texts, result.mappings, strict=True):
        assert set(mapping) == set(tokens_in(out))
        assert all(value in text for value in mapping.values())


def test_a102_the_help_says_that_an_argument_is_seen_by_others(capsys):
    from polanon.__main__ import main

    with pytest.raises(SystemExit):
        main(["mask", "--help"])
    assert "process" in " ".join(capsys.readouterr().out.split())
