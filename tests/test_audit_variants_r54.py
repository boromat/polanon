"""What the independent check of round R53 found open: DOCX tables, "nino" as a key, queries."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from polanon import Anonymizer, MaskedTurn, default_guards

RULES_ONLY = Anonymizer(default_guards(with_ner=False))
NINO = "QQ654321C"
NUMBER = "88120034"


def masked(text: str) -> str:
    return RULES_ONLY.anonymize_sync(text).anonymized


# ---------- A356: a table of a DOCX is read by its headings ----------


def _copy(tmp_path: Path, rows: list[list[str | list[str]]], spans: dict[int, int] | None = None):
    """Mask a DOCX with one table and return the text of each cell, by its row."""
    docx = pytest.importorskip("docx")
    from polanon.docs import mask_file

    document = docx.Document()
    table = document.add_table(rows=len(rows), cols=len(rows[0]))
    for y, row in enumerate(rows):
        for x, held in enumerate(row):
            first, *more = [held] if isinstance(held, str) else held
            table.cell(y, x).text = first
            for paragraph in more:
                table.cell(y, x).add_paragraph(paragraph)
    for y, width in (spans or {}).items():
        table.cell(y, 0).merge(table.cell(y, width - 1))
    document.save(tmp_path / "a.docx")
    mask_file(tmp_path / "a.docx", tmp_path / "b.docx", RULES_ONLY)
    copy = docx.Document(tmp_path / "b.docx").tables[0]
    return [[cell.text for cell in row.cells] for row in copy.rows]


HEADINGS = ["Lp.", "Nazwisko", "Ulica", "Miasto", "KRS", "customer_id"]
ROW = ["1", "Żółw", "Lipowa 5", "Karlino", "0000123456", NUMBER]
MASKED = ["1", "<OSOBA_1>", "<ADRES_1>", "<MIEJSCE_1>", "<KRS_1>", "<NR_KLIENTA_1>"]


def test_a356_a_table_of_a_docx_is_read_under_its_headings(tmp_path):
    assert _copy(tmp_path, [HEADINGS, ROW]) == [HEADINGS, MASKED]


def test_a356_a_form_of_two_columns_is_read_across(tmp_path):
    rows = [["Nazwisko", "Żółw"], ["Miasto", "Karlino"]]
    assert _copy(tmp_path, rows) == [["Nazwisko", "<OSOBA_1>"], ["Miasto", "<MIEJSCE_1>"]]


def test_a356_empty_cells_and_several_paragraphs_keep_the_columns(tmp_path):
    second = ["2", "Lis", "", "", ["", "0000654321"], ""]
    third = ["3", ["Wilk", "uwagi: brak"], "", "Drawno", "", "88120035\nstały"]
    out = _copy(tmp_path, [HEADINGS, second, third, ROW])
    assert out[1] == ["2", "<OSOBA_1>", "", "", "\n<KRS_1>", ""]
    assert "Drawno" not in out[2]
    assert "88120035" not in out[2][5]
    assert not set(ROW[1:]) & set(out[3])


def test_a356_a_merged_cell_moves_no_column(tmp_path):
    # Two merged cells hold the text of both, and the row still has six columns.
    out = _copy(tmp_path, [HEADINGS, ["", "", "", "Karlino", "", NUMBER]], {1: 3})
    assert out[1][3:] == ["<MIEJSCE_1>", "", "<NR_KLIENTA_1>"]


def test_a356_two_parties_side_by_side_are_read_line_by_line(tmp_path):
    left = ["Zamawiający", "Szczepan Wichrowski", "ul. Lipowa 5", "78-230 Karlino"]
    right = ["Wykonawca", "Anna Kowalska", "ul. Polna 7", "78-300 Świdwin"]
    [[one, two]] = _copy(tmp_path, [[left, right]])
    assert one == "Zamawiający\n<OSOBA_1>\n<ADRES_1>\n<KOD_POCZTOWY_1> <MIEJSCE_1>"
    assert two == "Wykonawca\n<OSOBA_2>\n<ADRES_2>\n<KOD_POCZTOWY_2> <MIEJSCE_2>"


# ---------- A357: the British number under its name in data ----------


@pytest.mark.parametrize(
    "text",
    [
        f'{{"nino": "{NINO}"}}',
        f'{{"nino_number": "{NINO}"}}',
        f'{{"nationalInsuranceNumber": "{NINO}"}}',
        f"nino={NINO}",
        f"name;nino\nx;{NINO}",
        f"The employee's NINO, {NINO}, was checked",
        "NINO: QQ-65-43-21-C",
        f"NI number: {NINO}",
    ],
)
def test_a357_the_british_number_is_masked_under_its_name(text):
    out = masked(text)
    assert "<NR_PODATKOWY_1>" in out
    assert "43" not in out
    if ";" not in text:  # alone in a heading "nino" may be a person
        assert "OSOBA" not in out


def test_a357_the_key_stays_and_a_tool_gets_the_number_back():
    assert masked(f'{{"nino": "{NINO}"}}') == '{"nino": "<NR_PODATKOWY_1>"}'
    turn = MaskedTurn(RULES_ONLY)
    sent = turn.mask_data({"nino": NINO})
    assert sent == {"nino": "<NR_PODATKOWY_1>"}
    assert turn.restore_data(sent) == {"nino": NINO}


# ---------- A358: a number compared, listed or sent in a header ----------


@pytest.mark.parametrize(
    "text",
    [
        f"select * from o where customer_id = {NUMBER} and x = 1",  # noqa: S608
        f"SELECT * FROM o WHERE customer_id <> {NUMBER}",  # noqa: S608
        f"if customer_id == {NUMBER}:",
        f"if (customer_id !== {NUMBER}) return",
        f'{{"customer_ids": [{NUMBER}, 7]}}',
        f"X-Customer-Id: {NUMBER}",
        f"contract-number: {NUMBER}",
    ],
)
def test_a358_a_customer_is_masked_however_it_is_compared(text):
    assert NUMBER not in masked(text)
    assert masked(text).replace("<NR_KLIENTA_1>", NUMBER).replace("<NR_UMOWY_1>", NUMBER) == text


@pytest.mark.parametrize(
    "text",
    [
        "if total == 88120034:",
        '{"order_ids": [88120034, 88120035]}',
        "if customer_id == 88120034.5:",
        "X-Request-Id: 88120034",
        "customer_id == other_id and x",
    ],
)
def test_a358_other_numbers_stay(text):
    assert masked(text) == text


# ---------- A359: JSON in a text of JSON ----------


def test_a359_a_key_of_json_inside_json_is_read():
    inside = json.dumps({"nazwisko": "Żółw", "customer_id": 88120034}, ensure_ascii=False)
    for held in (inside, f"[{inside}]"):
        out = masked(json.dumps({"body": held}, ensure_ascii=False))
        assert json.loads(json.loads(out)["body"].replace(": <NR_KLIENTA_1>", ": 0"))
        assert "Żółw" not in out
        assert NUMBER not in out
