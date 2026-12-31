"""Mask a Word contract and an Excel schedule with one mapping, for a model to read together.

    pip install "polanon[docs]"
    python examples/office_offline.py

A DOCX and an XLSX file are written to a temporary directory and masked into copies in their own
formats. The surname alone under its heading in the workbook, and the PESEL that Excel keeps as a
number, get the tokens they have in the contract. Before anything would go to a model the copies are
searched for what they should not hold. All the data is invented.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from docx import Document
from openpyxl import Workbook

from polanon import Anonymizer, default_guards, leaked_tokens
from polanon.docs import extract_text, mask_files

#: What a model might write once it has read both copies.
ANSWER = "<OSOBA_1> (PESEL <PESEL_1>) ma do zapłaty 2 raty po 600 zł, pierwszą do 10.01.2027."


def write_contract(path: Path) -> None:
    """Write the contract: a paragraph with a part in bold, and a table of the parties."""
    document = Document()
    paragraph = document.add_paragraph("Umowę zawarto z: ")
    paragraph.add_run("Jan Kowalski").bold = True
    paragraph.add_run(", PESEL 50810112354.")
    table = document.add_table(rows=2, cols=2)
    for cell, text in zip(
        [cell for row in table.rows for cell in row.cells],
        ["Strona", "E-mail", "Anna Nowak", "anna.nowak@example.com"],
        strict=True,
    ):
        cell.text = text
    document.save(str(path))


def write_schedule(path: Path) -> None:
    """Write the schedule: a surname alone, and a PESEL kept as a number."""
    workbook = Workbook()
    sheet = workbook.worksheets[0]
    sheet.title = "Raty"
    sheet.append(["Nazwisko", "PESEL", "Rata 1", "Rata 2"])
    sheet.append(["Kowalski", 50810112354, 600, 600])
    workbook.save(path)


def main() -> None:
    """Write the two files, mask them, and print what a model would read and the reader's answer."""
    anonymizer = Anonymizer(default_guards(with_ner=False))
    with tempfile.TemporaryDirectory() as folder:
        contract, schedule = Path(folder, "umowa.docx"), Path(folder, "raty.xlsx")
        write_contract(contract)
        write_schedule(schedule)
        copies = Path(folder, "zamaskowane")
        # Keep the mapping as you keep the originals: polanon.keyfile encrypts it under a password.
        mapping = mask_files([contract, schedule], copies, anonymizer)
        for name in (contract.name, schedule.name):
            text = extract_text(copies / name)
            leaked = leaked_tokens(text, mapping)  # names of tokens only, so it may be logged
            if leaked:
                raise SystemExit(f"{name} still holds the values of {leaked}: send nothing")
            print(f"{name}, as a model reads the masked copy:")
            for line in text.splitlines():
                print(f"  {line}".rstrip())
    print("What the reader gets:")
    print(f"  {Anonymizer.restore(ANSWER, mapping)}")


if __name__ == "__main__":
    main()
