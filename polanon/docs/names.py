"""Neutral names for masked copies, and the way back to the names the originals had.

A file is often named after the person it is about, "umowa Anna Nowak.docx", and its name goes
wherever the copy goes. :func:`~polanon.docs.mask_files` writes the copies as ``dokument-1.docx``,
``dokument-2.txt`` when it is given a table to fill: neutral name -> the original's name. The table
is as sensitive as the mapping.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePath

from polanon.types import as_path

#: A neutral name, and its number.
NEUTRAL_NAME = re.compile(r"dokument-(?P<n>[1-9]\d{0,8})\.\w{1,8}", re.ASCII)


def neutral(copies: Sequence[str], names: Mapping[str, str]) -> list[str]:
    """Number the copies after the last one in `names`, each with the suffix of its own name."""
    used = [int(match["n"]) for name in names if (match := NEUTRAL_NAME.fullmatch(name))]
    first = max(used, default=0) + 1
    return [f"dokument-{n}{PurePath(copy).suffix}" for n, copy in enumerate(copies, first)]


def check_names(names: object) -> None:
    """Raise TypeError for a table of names that cannot be filled, without quoting it."""
    if not isinstance(names, dict):
        raise TypeError(
            "neutral_names is a dict to fill with the name each original had, {} for a new case, "
            f"not {type(names).__name__}"
        )


def original_name(path: str | Path, neutral_names: Mapping[str, str]) -> str:
    """The name to give a restored file: the one its original had, with the suffix it has now.

    ``original_name("dokument-1.docx", names)`` is "umowa Anna Nowak.docx". A PDF comes back as the
    text its copy is: "aneks.pdf" as "aneks.txt".

    Args:
        path: the masked copy, or the file a model gave back, under its neutral name.
        neutral_names: the table :func:`~polanon.docs.mask_files` filled.

    Returns:
        A name alone, whatever path the table holds.

    Raises:
        ValueError: for a file the table does not name.
    """
    file = as_path("path", path)
    if not isinstance(neutral_names, Mapping):
        raise TypeError(
            "neutral_names is the dict mask_files filled, not " + type(neutral_names).__name__
        )
    # A table is a file somebody may have changed: what it names is never a place on the disk.
    name = PurePath(neutral_names.get(file.name, "")).name
    if not name:
        raise ValueError("the table of neutral names has no such file: give it a name yourself")
    original = PurePath(name)
    if original.suffix.lower() == file.suffix.lower():
        return name
    return original.with_suffix(file.suffix).name
