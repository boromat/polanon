"""Mask the files of one case with one mapping, and restore what a model wrote about them.

    pip install polanon
    python examples/documents_offline.py

A letter and a CSV file are written to a temporary directory and masked into copies in their own
formats. A person keeps one token in both, so a model can tell that the letter and the table are
about the same client. DOCX, XLSX and PDF files go the same way with ``pip install
"polanon[docs]"``. All the data is invented.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from polanon import Anonymizer, default_guards
from polanon.docs import mask_files

FILES = {
    "pismo.txt": "Jan Kowalski, PESEL 50810112354, prosi o rozłożenie zaległości na raty.\n",
    "wplaty.csv": "klient;email;kwota\nJan Kowalski;jan.kowalski@example.com;1230,50\n",
}

#: What a model might write once it has read the masked copies.
ANSWER = "Zaległość, którą ma <OSOBA_1>, to 1230,50 zł. Odpowiedź proszę wysłać na <EMAIL_1>."


def main() -> None:
    """Write the files, mask them, and print the copies and the restored answer."""
    anonymizer = Anonymizer(default_guards(with_ner=False))
    with tempfile.TemporaryDirectory() as folder:
        case, copies = Path(folder, "sprawa"), Path(folder, "zamaskowane")
        case.mkdir()
        for name, text in FILES.items():
            (case / name).write_text(text, encoding="utf-8")
        # Keep the mapping as you keep the originals: polanon.keyfile encrypts it under a password.
        mapping = mask_files([case / name for name in FILES], copies, anonymizer)
        for name in FILES:
            print(f"{name}, the masked copy:")
            for line in (copies / name).read_text(encoding="utf-8").splitlines():
                print(f"  {line}")
    print("What the reader gets:")
    print(f"  {Anonymizer.restore(ANSWER, mapping)}")


if __name__ == "__main__":
    main()
