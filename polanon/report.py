"""A report of what the masking replaced, for the records data protection asks you to keep.

Each row is one token of the mapping: the token, the entity type it stands for, the original value
and how many times the masked text holds it. A person's token with a case after a colon,
``<OSOBA_1:celownik>``, counts toward ``<OSOBA_1>``, the token it declines. A surname written
alone has a row of its own, a ``PERSON``, under the token the mapping holds it with,
``<OSOBA_1:nazwisko:celownik>`` for "Kowalskiemu"::

    from polanon.report import replacement_report

    report = replacement_report(result)  # or replacement_report(mapping, masked_text)
    report.save("zamiany.csv")  # or "zamiany.json"; readable by its owner only
    report.save("ewidencja.csv", originals=False)  # tokens, types and counts alone

**The report holds the originals.** It is as sensitive as the mapping it is made from: keep it,
send it and delete it as you would the mapping or the original document. ``originals=False`` leaves
them out where the record needs only what kinds of data were replaced and how often.

Standard library only.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import asdict, dataclass, field

from polanon._matching import held_type
from polanon._private_file import write_private
from polanon.index import MaskedChunks
from polanon.stream_restore import RESTORED_TOKEN_PATTERN, restoring_key
from polanon.types import AnonymizationResult, as_path, check_flag, check_text, mapping_hint

#: A token as restoring reads one in a text, with a case or a surname's word after it.
_TOKEN_RE = re.compile(RESTORED_TOKEN_PATTERN)

#: The columns of a report, in the order :meth:`ReplacementReport.to_csv` writes them.
FIELDS = ("token", "entity_type", "original", "occurrences")

#: What a spreadsheet reads as the start of a formula when a cell begins with it.
_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r", "\n")


@dataclass(frozen=True)
class Replacement:
    """One token of the mapping and what it replaced.

    Attributes:
        token: the token as the mapping holds it, such as ``<OSOBA_1>``, or a surname's,
            ``<OSOBA_1:nazwisko:celownik>``.
        entity_type: the type it stands for, such as ``PERSON``, a surname's token's too; a
            custom guard's own type for its tokens, and ``UNKNOWN`` for a key that is no token.
        original: the value the token replaced, as the mapping holds it; ``repr`` leaves it out.
        occurrences: how many tokens of the masked text restoring puts this value back for, the
            token's cases included; None when there was no masked text to count in.
    """

    token: str
    entity_type: str
    original: str = field(repr=False)
    occurrences: int | None


@dataclass(frozen=True)
class ReplacementReport:
    """The rows of a replacement report, one per token, in the order of the mapping.

    It holds the originals: keep it as safely as the mapping. Its ``repr`` leaves them out.
    """

    rows: tuple[Replacement, ...]

    def __iter__(self) -> Iterator[Replacement]:
        """Iterate over the rows."""
        return iter(self.rows)

    def __len__(self) -> int:
        """The number of rows."""
        return len(self.rows)

    def to_csv(self, *, originals: bool = True) -> str:
        r"""The report as CSV for a spreadsheet: a header row, then one row per token.

        A count that was not taken is an empty cell. A value a spreadsheet would read as a formula,
        such as a phone number written "+48 …" or a password starting with "=", is written after an
        apostrophe, so the spreadsheet shows it as text and runs nothing; :meth:`to_json` holds
        every value exactly. Lines end in "\n". Saved with ``encoding="utf-8-sig"``, the file opens
        in Excel with its Polish letters; :meth:`save` does so.

        Args:
            originals: False leaves the column of the originals out.
        """
        check_flag("originals", originals)
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(_fields(originals))
        for row in self._written(originals):
            count = row.pop("occurrences")
            cells = [_as_text(str(value)) for value in row.values()]
            writer.writerow([*cells, "" if count is None else str(count)])
        return buffer.getvalue()

    def to_json(self, *, originals: bool = True) -> str:
        """The report as a JSON array of objects with the keys in :data:`FIELDS`.

        A count that was not taken is null. Polish letters are written as they are.

        Args:
            originals: False leaves the key ``original`` out.
        """
        check_flag("originals", originals)
        return json.dumps(list(self._written(originals)), ensure_ascii=False, indent=2)

    def save(self, path: str | os.PathLike[str], *, originals: bool = True) -> None:
        """Write the report to a file its owner alone can read, where the operating system allows.

        JSON for a name ending in ``.json``, CSV for any other, with the byte order mark Excel needs
        to read its Polish letters. A file that exists is written over, and narrowed to its owner.

        Args:
            path: where to write it.
            originals: False leaves the originals out: tokens, types and counts remain.

        Raises:
            OSError: when the file cannot be written.
        """
        if as_path("path", path).suffix.lower() == ".json":
            write_private(path, self.to_json(originals=originals) + "\n")
        else:
            write_private(path, self.to_csv(originals=originals), encoding="utf-8-sig")

    def _written(self, originals: bool) -> Iterator[dict[str, str | int | None]]:
        """Each row as the fields to write, in the order of :data:`FIELDS`."""
        for row in self.rows:
            values = asdict(row)
            yield {name: values[name] for name in _fields(originals)}


def replacement_report(
    result_or_mapping: AnonymizationResult | MaskedChunks | Mapping[str, str],
    masked_text: str | None = None,
) -> ReplacementReport:
    """List what the masking replaced: each token, its type, the original and its occurrences.

    The occurrences are counted in the masked text, each token toward the token of the mapping
    whose value restoring puts back in its place, so the counts are what :meth:`Anonymizer.restore`
    replaces. Every case of a person's token counts with it: ``<OSOBA_1>`` and
    ``<OSOBA_1:celownik>`` are two occurrences of ``<OSOBA_1>``. A surname written alone, which
    the mapping holds under its person's token with ``nazwisko`` and its case, such as
    ``<OSOBA_1:nazwisko:celownik>`` for "Kowalskiemu", is a ``PERSON`` with a row of its own and
    counts there, not toward ``<OSOBA_1>``. A surname's token the mapping does not hold, such as one
    a model wrote in another case, is put back from the person's value and counts toward the
    person's token. A token of the mapping the text does not hold has a count of 0. A placeholder
    the caller wrote, which stands for itself in the mapping, replaced nothing and has no row.

    The report holds the originals: keep it as safely as the mapping.

    Args:
        result_or_mapping: what :meth:`Anonymizer.anonymize_sync` or
            :meth:`Anonymizer.mask_chunks` returned, or a mapping of token -> original value,
            such as ``turn.mapping`` or one :func:`load_mapping` read.
        masked_text: the text to count the tokens in. A result's own masked text, or all
            the passages of masked chunks, by default; without it, for a mapping, nothing is counted
            and every count is None. A model's answer counts the tokens the model wrote.

    Raises:
        TypeError: for anything but a result or a mapping of text tokens and text values.
    """
    if isinstance(result_or_mapping, AnonymizationResult):
        mapping: Mapping[str, str] = result_or_mapping.mapping
        if masked_text is None:
            masked_text = result_or_mapping.anonymized
    elif isinstance(result_or_mapping, MaskedChunks):
        mapping = result_or_mapping.mapping
        if masked_text is None:
            masked_text = "\n".join(result_or_mapping.texts)  # no token holds a line break
    elif isinstance(result_or_mapping, Mapping):
        mapping = result_or_mapping
    else:
        raise TypeError(
            "replacement_report takes an AnonymizationResult or a mapping, "
            f"not {type(result_or_mapping).__name__}{mapping_hint(result_or_mapping)}"
        )
    if masked_text is not None:
        check_text(masked_text)
    counts = None if masked_text is None else _token_counts(masked_text, mapping)
    rows = []
    for token, original in mapping.items():
        if not isinstance(token, str) or not isinstance(original, str):
            # The pair itself stays out of the message: it may be an original value.
            raise TypeError("a mapping holds text tokens and text values only")
        if original == token:
            continue
        count = None if counts is None else counts[token]
        rows.append(Replacement(token, _entity_type(token), original, count))
    return ReplacementReport(tuple(rows))


def _token_counts(text: str, mapping: Mapping[str, str]) -> Counter[str]:
    """How many tokens of `text` restoring puts back the value of each key of `mapping` for.

    The pattern and the choice of key are restoring's own, so a token counts here exactly when
    restoring replaces it, and toward the key whose value it gets.
    """
    keys = (restoring_key(match, mapping) for match in _TOKEN_RE.finditer(text))
    return Counter(key for key in keys if key is not None)


def _entity_type(token: str) -> str:
    """The entity type a token of the mapping stands for, ``UNKNOWN`` for a key that is no token.

    A custom guard's type labels its tokens itself, and a surname's token stands for its person:
    ``<OSOBA_1:nazwisko:celownik>`` is a ``PERSON``.
    """
    return held_type(token) or "UNKNOWN"


def _fields(originals: bool) -> tuple[str, ...]:
    """The columns to write: :data:`FIELDS`, or all but the originals."""
    return FIELDS if originals else tuple(name for name in FIELDS if name != "original")


def _as_text(value: str) -> str:
    """A cell a spreadsheet shows as text, never runs as a formula."""
    return f"'{value}" if value.startswith(_FORMULA_STARTS) else value
