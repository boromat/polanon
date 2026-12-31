"""R62: what a workbook's tables need to open, left without a test by R61 (A108)."""

from pathlib import Path

import pytest

openpyxl = pytest.importorskip("openpyxl")

from openpyxl.worksheet.table import Table  # noqa: E402

from polanon import Anonymizer, default_guards  # noqa: E402
from polanon.docs._xlsx import _unlike  # noqa: E402


def _masked_table(tmp_path: Path, rows: list[list[str]], names: list[str], headed: bool):
    """The sheet of the masked copy of a workbook with one table over `rows`."""
    book = openpyxl.Workbook()
    sheet = book.active
    for row in rows:
        sheet.append(row)
    table = Table(displayName="Tabela1", ref=f"A1:B{len(rows)}")
    if not headed:
        table.headerRowCount = 0
    table._initialise_columns()
    for column, name in zip(table.tableColumns, names, strict=True):
        column.name = name
    if not headed:
        table.autoFilter = None
    sheet.add_table(table)
    source, copy = tmp_path / "a.xlsx", tmp_path / "b.xlsx"
    book.save(source)
    Anonymizer(default_guards(with_ner=False)).mask_file(source, copy)
    return openpyxl.load_workbook(copy).active


def test_a_heading_a_token_made_too_long_is_the_same_in_the_table_and_in_its_cell(
    tmp_path: Path,
) -> None:
    """Excel repairs a file whose table names a column otherwise than its heading reads."""
    names = ["Data urodzenia 14.05.1985 " + "a" * 225, "zapas"]
    sheet = _masked_table(tmp_path, [names, ["1", "2"]], names, headed=True)
    columns = [column.name for column in sheet.tables["Tabela1"].tableColumns]
    assert [sheet["A1"].value, sheet["B1"].value] == columns
    assert "1985" not in columns[0]
    assert len(columns[0]) == 255  # the most Excel reads in a heading
    assert columns[0].startswith("Data urodzenia <DATA_URODZENIA_1> aaa")


def test_a_table_without_headings_keeps_its_first_row_as_data(tmp_path: Path) -> None:
    """Its first cell may read as the column is named, and is no heading for that."""
    sheet = _masked_table(
        tmp_path, [["zapas", "zapas"], ["1", "2"]], ["zapas", "ZAPAS"], headed=False
    )
    assert [sheet["A1"].value, sheet["B1"].value] == ["zapas", "zapas"]


def test_a_title_a_token_made_too_long_keeps_what_fits_and_whole_tokens(tmp_path: Path) -> None:
    """A425: the whole title gave way to "Arkusz", and the copy could not be restored."""
    book = openpyxl.Workbook()
    book.active.title = "Wiz. ur. 14.05.1985 i 3.02.1991"
    book.create_sheet("Wiz. ur. 14.05.1985 i 4.02.1991")
    source, copy = tmp_path / "a.xlsx", tmp_path / "b.xlsx"
    book.save(source)
    Anonymizer(default_guards(with_ner=False)).mask_file(source, copy)
    titles = openpyxl.load_workbook(copy).sheetnames
    assert titles == ["Wiz. ur. <DATA_URODZENIA_1> i", "Wiz. ur. <DATA_URODZENIA_1> i2"]


@pytest.mark.parametrize(
    ("name", "longest", "taken", "expected"),
    [
        ("Umowa <OSOBA_1>", 15, set(), "Umowa <OSOBA_1>"),
        ("Umowa <OSOBA_1>", 14, set(), "Umowa"),
        ("<OSOBA_1> i <OSOBA_2>", 20, set(), "<OSOBA_1> i"),
        ("<DATA_URODZENIA_1>", 10, set(), "Arkusz"),
        ("Umowa Lisa", 10, {"umowa lisa"}, "Umowa Lis2"),
        ("Umowa <OSOBA_1>", 15, {"umowa <osoba_1>"}, "Umowa2"),
    ],
)
def test_a_name_is_cut_between_its_tokens(
    name: str, longest: int, taken: set[str], expected: str
) -> None:
    assert _unlike(name, set(taken), longest) == expected
