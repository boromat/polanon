"""R61: conditions a mutant broke with no test the wiser; each test fails on the broken one.

The mutants come from benchmarks/mutanty_audytu.py, with the seeds docs/audyt/61 names.
"""

import json
import zipfile

import pytest

from polanon import Anonymizer, default_guards, leaked_tokens
from polanon._places import same_town
from polanon._quotes import _pairs
from polanon.gateway.__main__ import main as gateway_main
from polanon.gateway.payloads import ResponsesStream
from polanon.gateway.workers import masked_request, new_turn
from polanon.guards._fastpdn import Entity, overlapping
from polanon.guards.base import Guard
from polanon.judge.base import JudgeError
from polanon.judge.parsing import parse_findings
from polanon.leaks import known_numbers
from polanon.output_sweep import _words_of
from polanon.types import Span
from tests.docs_files import OFFICE, docx_of

ANONYMIZER = Anonymizer(default_guards(with_ner=False))
EMAIL = "jan.testowy@example.com"
WORDS = ("umowa", "aneks", "pismo")


def _masked(text):
    return ANONYMIZER.anonymize_sync(text, {}).anonymized


# --- the gateway ---


def test_a_text_inside_the_items_of_a_tool_s_schema_is_masked_and_the_names_of_fields_stay():
    """Under a key that is no list of fields, "description" is prose; in one, it is a field."""
    parameters = {
        "type": "array",
        "items": {"type": "string", "description": f"adres, np. {EMAIL}"},
        "properties": {"description": {"type": "string", "title": EMAIL}, EMAIL: True},
        "$defs": ["type", {"title": EMAIL}],
    }
    tool = {"type": "function", "function": {"name": "f", "parameters": parameters}}
    body = {"messages": [{"role": "user", "content": "Hej."}], "tools": [tool]}
    turn = new_turn(ANONYMIZER, "refuse")
    sent = masked_request(turn, "chat", body, instructions=None, unsupported="refuse", client=None)
    schema = sent["tools"][0]["function"]["parameters"]
    assert schema["items"] == {"type": "string", "description": "adres, np. <EMAIL_1>"}
    assert schema["properties"]["description"] == {"type": "string", "title": "<EMAIL_1>"}
    assert schema["$defs"] == ["type", {"title": "<EMAIL_1>"}]


def test_a_text_held_back_in_a_responses_stream_comes_out_before_its_end():
    stream = ResponsesStream({"<EMAIL_1>": EMAIL})
    where = {"item_id": "a", "output_index": 0, "content_index": 0}
    first = stream.events({"type": "response.output_text.delta", "delta": "o <EMA", **where})
    last = stream.events({"type": "response.output_text.done", "text": "o <EMA", **where})
    kinds = [event["type"] for event in last]
    assert kinds == ["response.output_text.delta", "response.output_text.done"]
    assert first[0]["delta"] + last[0]["delta"] == "o <EMA"


@pytest.mark.parametrize(("port", "status"), [("65535", 0), ("65536", 2)])
def test_the_last_port_there_is_is_taken_and_the_next_is_refused(port, status):
    argv = ["--rules-only", "--upstream", "https://provider.test/v1", "--port", port]
    try:
        given = gateway_main(argv, environ={}, serve=lambda *_: None)
    except SystemExit as stopped:
        given = stopped.code
    assert given == status


# --- the guards ---


def test_a_claim_named_without_nr_needs_five_digits_in_the_shape_of_a_number():
    assert _masked("szkoda 26/044") == "szkoda <NR_KLIENTA_1>"
    for text in ("szkoda 12/2024", "szkoda 26/04", "szkoda 26041", "szkoda A1", "szkoda całkowita"):
        assert _masked(text) == text


def test_one_letter_after_a_postcode_is_no_town():
    assert _masked("27 Bellenden Road, SE15 4QN X").endswith("<KOD_POCZTOWY_1> X")
    assert _masked("27 Bellenden Road, SE15 4QN London").endswith("<MIEJSCE_1>")


def test_towns_of_like_names_are_two_towns():
    assert same_town("Tychach", "Tychy")
    assert not same_town("Tychowie", "Tychy")  # Tychowo


def test_a_guard_s_span_of_the_wrong_kind_is_told_what_each_number_is():
    class Wrong(Guard):
        name = "wlasna"

        def __init__(self, span):
            self.span = span

        def detect(self, text, enabled):
            return [self.span]

    for span, told in (
        (Span(0, 3, "PERSON", "pewne", "wlasna"), "score is of type str: it is a number up to 1.0"),
        (Span("0", 3, "PERSON", 1.0, "wlasna"), "start is of type str: it is an int, a place"),
        (Span(0, None, "PERSON", 1.0, "wlasna"), "end is of type NoneType: it is an int, a place"),
    ):
        with pytest.raises(TypeError, match=told):
            Anonymizer([Wrong(span)]).anonymize_sync("Jan mieszka.", {})


def test_of_two_readings_of_one_length_the_surer_stays_in_either_order():
    surer, other = Entity(0, 5, "nam_liv_person", 0.9), Entity(2, 7, "nam_org_company", 0.6)
    assert overlapping([surer, other]) == [surer]
    surer, other = Entity(2, 7, "nam_liv_person", 0.9), Entity(0, 5, "nam_org_company", 0.6)
    assert overlapping([other, surer]) == [surer]


# --- the judge and the sweep ---


def test_a_fenced_reply_is_read_after_more_braces_than_are_tried():
    held = json.dumps({"findings": [{"text": "prezes huty", "type": "OTHER", "reason": ""}]})
    for closing in ("```\nTyle.", ""):
        reply = f"{'{ ' * 200}\n```json\n{held}\n{closing}"
        assert [f.text for f in parse_findings(reply, "To prezes huty.")] == ["prezes huty"]


def test_a_name_the_mapping_holds_in_another_case_has_its_short_forms_too():
    assert {"stas", "stasiek"} <= _words_of("Stanisławie")
    assert {"stanislaw", "stanislawa", "stanislawem"} <= _words_of("Stanisławie")
    assert {"andrzej", "andrzeja"} <= _words_of("Andrzejowi W.")


# --- documents ---


def test_a_table_may_have_as_many_cells_as_are_allowed_and_no_more(tmp_path):
    docx = pytest.importorskip("docx")
    from polanon.docs._cells import TooMuchError
    from polanon.docs._docx_text import lines_of

    cells = "".join(f"<w:tc><w:p><w:r><w:t>{one}</w:t></w:r></w:p></w:tc>" for one in WORDS)
    docx_of(tmp_path / "a.docx", f"<w:tbl><w:tr>{cells}</w:tr></w:tbl>")
    document = docx.Document(str(tmp_path / "a.docx"))
    assert list(lines_of(document, 3)) == [list(WORDS)]
    with pytest.raises(TooMuchError):
        list(lines_of(document, 2))


def test_a_workbook_of_as_many_cells_as_are_read_is_read_whole(tmp_path, monkeypatch):
    openpyxl = pytest.importorskip("openpyxl")
    from polanon.docs import extract

    book = openpyxl.Workbook()
    for row in ("ab", "cd"):
        book.active.append(list(row))
    book.save(str(tmp_path / "a.xlsx"))
    monkeypatch.setattr(extract, "MAX_XLSX_CELLS", 4)
    whole = extract.extract_text(tmp_path / "a.xlsx")
    assert whole.endswith("c\td")
    monkeypatch.setattr(extract, "MAX_XLSX_CELLS", 3)
    cut = extract.extract_text(tmp_path / "a.xlsx")
    assert "c\td" not in cut
    assert cut.endswith(extract.TRUNCATION_MARKER.strip())


def test_a_copy_named_docx_needs_python_docx_whatever_the_source_is(tmp_path, monkeypatch):
    from polanon.docs import mask

    asked = []
    monkeypatch.setattr(mask, "require_extra", asked.append)
    (tmp_path / "a.txt").write_text("Umowa.", encoding="utf-8")
    mask.mask_file(tmp_path / "a.txt", tmp_path / "b.txt", ANONYMIZER)
    assert ".docx" not in asked


def test_what_only_an_embedded_file_leads_to_goes_with_it_and_a_shared_picture_stays(tmp_path):
    pytest.importorskip("docx")
    from polanon.docs import mask_file

    package = "application/vnd.openxmlformats-package.relationships+xml"
    links = "".join(
        f'<Relationship Id="r{number}" Type="{OFFICE}/image" Target="../media/{name}.png"/>'
        for number, name in enumerate(("tylko", "wspolny"))
    )
    schema = "http://schemas.openxmlformats.org/package/2006/relationships"
    parts = {
        "word/embeddings/a.bin": ("oleObject", "application/octet-stream", b"x"),
        "word/embeddings/_rels/a.bin.rels": (
            "",
            package,
            f'<Relationships xmlns="{schema}">{links}</Relationships>'.encode(),
        ),
        "word/media/tylko.png": ("", "image/png", b"png"),
        "word/media/wspolny.png": ("image", "image/png", b"png"),
    }
    docx_of(tmp_path / "a.docx", "<w:p><w:r><w:t>Umowa</w:t></w:r></w:p>", parts)
    mask_file(tmp_path / "a.docx", tmp_path / "b.docx", ANONYMIZER)
    with zipfile.ZipFile(tmp_path / "b.docx") as archive:
        names = archive.namelist()
    assert not [name for name in names if "embeddings" in name or "tylko" in name]
    assert len([name for name in names if name.endswith(".png")]) == 1


# --- seed 62 ---


async def test_a_held_back_event_of_a_responses_stream_goes_out_under_its_own_name():
    """The rest of a text comes out as a delta before the ".done" event, not under its name."""
    pytest.importorskip("httpx")
    from tests.test_gateway_hardening import SSE, call, httpx

    where = {"item_id": "a", "output_index": 0, "content_index": 0}
    given = [
        {"type": "response.output_text.delta", "delta": "o <EMA", **where},
        {"type": "response.output_text.done", "text": "o <EMA", **where},
    ]
    content = "".join(f"event: {one['type']}\ndata: {json.dumps(one)}\n\n" for one in given)
    provider = httpx.Response(200, headers=SSE, content=content.encode())
    response, _ = await call(provider, {"input": EMAIL, "stream": True}, "/v1/responses")
    lines = response.text.splitlines()
    names = [line[7:] for line in lines if line.startswith("event: ")]
    kinds = [json.loads(line[6:])["type"] for line in lines if line.startswith("data: ")]
    assert names[:3] == kinds[:3] == [given[0]["type"], given[0]["type"], given[1]["type"]]


def test_only_a_value_that_is_a_number_is_looked_for_among_the_numbers():
    assert known_numbers({"<ADRES_1>": "ul. Lipowa 12345678"}) == {}
    assert leaked_tokens({"sztuk": 12345678}, {"<ADRES_1>": "ul. Lipowa 12345678"}) == []


def test_a_quotation_mark_that_opens_a_text_is_no_apostrophe():
    """Read around the end of the text, the last letter stood before the first mark."""
    text = "'Jan Kowalski' podpisuje"
    assert _pairs(text, 0, len(text)) == {0: 13, 13: 0}


def test_a_reply_that_is_only_the_beginning_of_a_fence_is_a_judge_error():
    with pytest.raises(JudgeError, match="no readable JSON"):
        parse_findings("```json", "tekst")


# --- seed 61, documents alone ---


def test_a_number_in_boxes_keeps_together_over_the_hyphens_between_them():
    from polanon.docs._cells import boxes_in

    (found,) = boxes_in([*"508101-12354", "koniec"], [])
    assert list(found.cells) == list(range(12))
    assert boxes_in([*"508101,12354"], []) == []


@pytest.mark.parametrize(
    ("digits", "breaks"),
    [("31121985", {2, 4}), ("19851231", {4, 6}), ("32121985", {4, 6})],
)
def test_a_birth_date_in_boxes_is_cut_after_a_day_only_where_there_is_such_a_day(digits, breaks):
    from polanon.docs._cells import boxes_in

    (found,) = boxes_in([*digits], ["Data urodzenia"])
    assert set(found.breaks) == breaks


def test_the_only_row_of_a_table_is_read_across_as_a_label_and_its_value(tmp_path):
    pytest.importorskip("docx")
    from polanon.docs import mask_file

    cells = "".join(
        f"<w:tc><w:p><w:r><w:t>{one}</w:t></w:r></w:p></w:tc>" for one in ("Nazwisko", "Wichrowski")
    )
    docx_of(tmp_path / "a.docx", f"<w:tbl><w:tr>{cells}</w:tr></w:tbl>")
    result = mask_file(tmp_path / "a.docx", tmp_path / "b.docx", ANONYMIZER)
    assert result.anonymized.lstrip().startswith("Nazwisko\t<OSOBA_1>\n")


def test_only_where_a_font_is_named_do_twenty_digits_say_nothing():
    """A font's PANOSE number is markup; the same digits in another place may be somebody's."""
    from polanon.docs._ooxml import _says_nothing

    assert _says_nothing("names", "020B0604020202020204")
    assert not _says_nothing("known", "02100604020202020204")
