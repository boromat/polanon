r"""Ślepe próby: teksty, których autor nie widział kodu, testów ani dokumentacji.

Użycie z katalogu repozytorium, bez sieci i na zmyślonych danych:

    .venv312/bin/python benchmarks/slepa_audytu.py [--zbior slepa_r60|slepa_r70] [--ner] [--pokaz]

Ten sam plik uruchomiony z `PYTHONPATH` wskazującym na stary kod mierzy stary kod. Teksty leżą w
`ZBIÓR/proby.jsonl`: `hide` ma zniknąć w całości, `keep` ma zostać nietknięte; liczone są litery i
cyfry. Kto poprawi reguły po przeczytaniu braków, dostanie test regresji, a nie miarę skuteczności.

- `slepa_r60`, domyślny: 131 tekstów osobnego modelu z listą rodzajów danych, bez żadnego przykładu.
  Reguł pod nie nie zmieniano. Po pomiarze zamieniono trzy numery KRS i trzy telefony na takie,
  których nikt nie ma; wynik się nie zmienił.
- `slepa_r70`: 109 tekstów o papierach firmowych i zagranicznych, napisanych tak samo.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parents[1]))  # za `PYTHONPATH`, który wskazuje badany kod

from polanon import Anonymizer, default_guards

ZBIOR = sys.argv[sys.argv.index("--zbior") + 1] if "--zbior" in sys.argv else "slepa_r60"
PROBY = Path(__file__).parent / ZBIOR / "proby.jsonl"


def pokrycie(text: str, value: str, maska: bytearray) -> list[bool]:
    """Czy zamaskowano każdą literę i cyfrę każdego wystąpienia wartości."""
    wynik: list[bool] = []
    start = text.find(value)
    while start >= 0:
        wynik += [bool(maska[i]) for i in range(start, start + len(value)) if text[i].isalnum()]
        start = text.find(value, start + 1)
    return wynik


def main() -> int:
    """Wypisz wynik każdego rodzaju danych i całości."""
    anonymizer = Anonymizer(default_guards(with_ner="--ner" in sys.argv))
    wyniki: dict[str, list[int]] = {}
    opisy: list[str] = []
    for line in PROBY.read_text(encoding="utf-8").splitlines():
        proba = json.loads(line)
        text = proba["text"]
        maska = bytearray(len(text))
        for span in anonymizer.anonymize_sync(text).spans:
            maska[span.start : span.end] = b"\1" * (span.end - span.start)
        licz = wyniki.setdefault(proba["kat"], [0] * 6)
        for value in proba["hide"]:
            znaki = pokrycie(text, value, maska)
            ile = 1 if all(znaki) else 2 if any(znaki) else 3
            licz[0] += 1
            licz[ile] += 1
            if ile > 1:
                opisy.append(f"{('CZĘŚĆ', 'JAWNE')[ile - 2]} {proba['id']} {value!r}")
        for value in proba["keep"]:
            licz[4] += 1
            if any(pokrycie(text, value, maska)):
                licz[5] += 1
                opisy.append(f"NADMIAR {proba['id']} {value!r}")
    wyniki["razem"] = [sum(kolumna) for kolumna in zip(*wyniki.values(), strict=True)]
    print(f"{'rodzaj':<13} dane całość część jawne | do zostawienia naruszone")
    for nazwa, (dane, calosc, czesc, jawne, zostaw, naruszone) in wyniki.items():
        print(f"{nazwa:<13}{dane:>5}{calosc:>7}{czesc:>6}{jawne:>6} |{zostaw:>15}{naruszone:>10}")
    if "--pokaz" in sys.argv:
        print("\n".join(["", *opisy]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
