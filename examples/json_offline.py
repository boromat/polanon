"""Mask records in JSON, and restore an answer in JSON so that a program can still read it.

    pip install polanon
    python examples/json_offline.py

The records are masked as data, not as text: a number that names somebody, such as a PESEL, becomes
a string with its token, and an amount stays a number. The model answers in JSON as well. A client
here has quotation marks in its name, which put back as they are would break that answer:
``turn.restore`` writes a value into JSON as JSON has it.

``mask_file`` masks a .json file too, for a copy that is restored as a whole. Its mapping keeps a
value as the file spells it, escapes included, so for an answer in words, or in JSON of another
shape, mask the records as here. All the data is invented.
"""

from __future__ import annotations

import json

from polanon import Anonymizer, default_guards, leaked_tokens

CLIENT = 'Spółdzielnia "Zorza"'
#: A file or an API gives them as text, some with every Polish letter written as an escape.
RECORDS = json.dumps(
    [
        {"klient": CLIENT, "osoba": "Jan Kowalski", "pesel": 50810112354, "kwota": 1230.5},
        {"klient": CLIENT, "osoba": "Anna Nowak", "email": "anna.nowak@example.com", "kwota": 80},
    ]
)

#: What a model might answer once it has read the masked records.
ANSWER = '{"dluznik": "<OSOBA_1>", "firma": "<FIRMA_1>", "kwota": 1230.5}'


def main() -> None:
    """Mask the records, check them, and read the restored answer as a program would."""
    # The client comes from your own database, so its name is given and not guessed.
    anonymizer = Anonymizer(default_guards(denylist=[CLIENT], with_ner=False))
    turn = anonymizer.turn()
    masked = turn.mask_data(json.loads(RECORDS))
    print("What the model gets:")
    for case in masked:
        print(f"  {json.dumps(case, ensure_ascii=False)}")
    print(f"Values left in it: {leaked_tokens(masked, turn.mapping) or 'none'}")

    restored = json.loads(turn.restore(ANSWER))
    print("The answer, restored and read as JSON:")
    for key, value in restored.items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    main()
