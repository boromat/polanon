"""A detector and an entity type of your own, in a text, in a CSV file and in a tool's result.

    pip install polanon
    python examples/own_guard_offline.py

The company numbers its equipment "INW-204417-8": six digits and a check digit, the last digit of
their sum. ``InventoryGuard`` finds such numbers and gives them a type, ``NR_INWENTARZOWY``, which
is the label of their tokens too. Everything else in the library takes the type as it takes a
built-in one: files, turns, restoring, reports and ``enabled=``. All the data is invented.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path

from polanon import Anonymizer, Guard, Span, default_guards

TYPE = "NR_INWENTARZOWY"

TEXT = "Jan Kowalski zgłasza awarię drukarki INW-204417-8. Wzór numeru: INW-000000-7."
TABLE = "osoba;sprzet\nJan Kowalski;INW-204417-8\nAnna Nowak;inw-310052-1\n"
#: What a tool of yours might return, and what a model might write once it has read the tokens.
TOOL_RESULT = {"sprzet": "INW-204417-8", "opiekun": "Anna Nowak", "naprawy": 2}
ANSWER = "Sprzęt <NR_INWENTARZOWY_1> był naprawiany 2 razy. Proszę pytać <OSOBA_2:biernik>."


class InventoryGuard(Guard):
    """Inventory numbers whose check digit is right, in any letter case."""

    name = "inventory"  # what an error message calls the guard
    entity_types = frozenset({TYPE})  # on by default from now on

    _number = re.compile(r"\bINW-(\d{6})-(\d)\b", re.IGNORECASE)

    def detect(self, text: str, enabled: set[str]) -> list[Span]:
        """Return where the numbers stand in `text`; nothing when the type is switched off."""
        if TYPE not in enabled:
            return []
        return [
            # A check digit vouches for the number, so the score is the highest one, 1.0.
            Span(match.start(), match.end(), TYPE, 1.0, self.name)
            for match in self._number.finditer(text)
            if sum(map(int, match[1])) % 10 == int(match[2])
        ]


def main() -> None:
    """Mask the text, the file and the tool's result, and print what a model would get."""
    # Yours first: where two guards read the same characters with one score, the earlier one wins.
    guards = [InventoryGuard(), *default_guards(with_ner=False)]
    anonymizer = Anonymizer(guards)

    masked = anonymizer.anonymize_sync(TEXT)
    print("A text:")
    print(f"  {masked.anonymized}")

    with tempfile.TemporaryDirectory() as folder:
        source, copy = Path(folder, "sprzet.csv"), Path(folder, "sprzet-masked.csv")
        source.write_text(TABLE, encoding="utf-8")
        table = anonymizer.mask_file(source, copy, masked.mapping)
        print("A CSV file, with the same tokens:")
        for line in copy.read_text(encoding="utf-8").splitlines():
            print(f"  {line}")

    turn = anonymizer.turn(mapping=table.mapping)
    print("A tool's result:")
    print(f"  {turn.mask_data(TOOL_RESULT)}")
    print("What the reader gets:")
    print(f"  {turn.restore(ANSWER)}")

    without = Anonymizer(guards, enabled=anonymizer.enabled - {TYPE})
    print("With the type switched off:")
    print(f"  {without.anonymize_sync(TEXT).anonymized}")


if __name__ == "__main__":
    main()
