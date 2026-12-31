"""Mask a file of your own on this machine, with the network shut, and check the copy.

    pip install polanon
    python examples/mask_file_offline.py                          # an invented letter
    python examples/mask_file_offline.py pismo.txt masked.txt     # your file and its copy

While it runs, opening a connection from Python is an error, so a library that tried to send
something would stop the script. The masked copy is read back and searched for the values it should
not hold: a copy that holds one is deleted. The mapping goes to a file beside the copy that only you
can read. For your own file the script prints how many values of each type were found, never the
values. DOCX, XLSX and PDF files need ``pip install "polanon[docs]"``. The letter is invented.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, NoReturn
from unittest import mock

from polanon import AnonymizationResult, Anonymizer, default_guards, leaked_tokens
from polanon.docs import extract_text, mask_file

LETTER = """Jan Kowalski, PESEL 50810112354
ul. Lipowa 5, 30-001 Kraków

Proszę o rozłożenie zaległości na raty. Kontakt: jan.kowalski@example.com.
Z poważaniem, Kowalski
"""

#: What a model might write once it has read the masked copy.
ANSWER = "Szanowny Panie <OSOBA_1:wołacz>, zgadzamy się na raty. Odpowiedź wysłano na <EMAIL_1>."


@contextmanager
def no_network() -> Iterator[None]:
    """Make every connection opened from Python an error, and put the network back after."""

    def refuse(*args: Any, **kwargs: Any) -> NoReturn:
        raise ConnectionRefusedError("this script works without the network")

    with (
        mock.patch.object(socket.socket, "connect", refuse),
        mock.patch.object(socket.socket, "connect_ex", refuse),
        mock.patch.object(socket.socket, "sendto", refuse),
        mock.patch.object(socket, "getaddrinfo", refuse),
    ):
        yield


def mask_and_check(source: Path, copy: Path) -> tuple[AnonymizationResult, Path]:
    """Mask the file into the copy, search the copy, and keep the mapping beside it."""
    kept = copy.with_name(f"{copy.name}.mapping.json")
    for path in (copy, kept):
        if path.exists():
            raise SystemExit(f"{path} is there already: give the copy another name")
    # default_guards() finds more names and places, with the ner extra and its spaCy model.
    result = mask_file(source, copy, Anonymizer(default_guards(with_ner=False)))
    leaked = leaked_tokens(extract_text(copy, max_chars=None), result.mapping)
    if leaked:
        copy.unlink()
        raise SystemExit(f"the copy still held the values of {', '.join(leaked)}: it is deleted")
    # The mapping undoes the masking: a new file, for its owner only. polanon.keyfile encrypts it.
    with open(
        os.open(kept, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8"
    ) as f:
        json.dump(result.mapping, f, ensure_ascii=False, indent=2)
    return result, kept


def show_letter() -> None:
    """Mask the invented letter, and print the copy and a restored answer."""
    with tempfile.TemporaryDirectory() as folder:
        source, copy = Path(folder, "pismo.txt"), Path(folder, "masked.txt")
        source.write_text(LETTER, encoding="utf-8")
        _, kept = mask_and_check(source, copy)
        print("The masked copy, all that a chat would get:")
        for line in copy.read_text(encoding="utf-8").splitlines():
            print(f"  {line}".rstrip())
        print("What the reader gets, restored with the mapping kept on this machine:")
        print(f"  {Anonymizer.restore(ANSWER, json.loads(kept.read_text(encoding='utf-8')))}")


def main() -> None:
    """Mask the file named on the command line, or the invented letter."""
    parser = argparse.ArgumentParser(description="Mask a file with the network shut.")
    parser.add_argument("source", nargs="?", type=Path, help="the file to mask")
    parser.add_argument("copy", nargs="?", type=Path, help="the masked copy to write")
    args = parser.parse_args(sys.argv[1:])
    if args.source is not None and args.copy is None:
        parser.error("name the masked copy too: mask_file_offline.py pismo.txt masked.txt")
    with no_network():
        if args.source is None:
            show_letter()
            return
        result, kept = mask_and_check(args.source, args.copy)
    for entity_type, count in sorted(result.entity_counts.items()):
        print(f"{entity_type}: {count}")
    print(f"The masked copy: {args.copy}. Read it before you send it: no detector finds all.")
    print(f"To restore: polanon --restore --mapping {kept} --file ANSWER.txt")


if __name__ == "__main__":
    main()
