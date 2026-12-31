# R37 - ulepszenia II: dokumentacja i DX

Gałąź `audyt/0.5.2`, Python 3.12.14. „Przed” to `98aaef0`, „po” to `22a6691`. Dane zmyślone, bez sieci i bez prawdziwych modeli.
Znaleziska A267-A274 w [ZNALEZISKA.md](ZNALEZISKA.md). Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

Maskowanie się nie zmieniło. Zmieniły się dokumentacja, treść błędów i wynik `dir(polanon)`.

## 1. Kryteria odbioru

| Kryterium | Wynik |
|---|---|
| Każdy przykład się uruchamia | `tests/test_docs_examples.py`: na `main` go nie ma; wgrany tam pada 10 z 79, na kodzie sprzed rundy **8 z 89**, na gałęzi **94 przechodzą**; wyjątki w części 2 |
| `llms.txt` wymienia wszystkie publiczne nazwy | różnica z `dir(polanon)` pusta w obie strony; przed: brakowało 30 z 48 |
| Komunikat przed i po | część 3 |

**Różnica jest pusta także dlatego, że zmienił się `dir(polanon)`.** Pokazywał 82 nazwy, w tym 34 spoza `__all__`: `threading`, `difflib`, `Path`, funkcje pomocnicze.
Zamiast wpisywać je do `llms.txt`, dodałem `__dir__`: zostaje 48 nazw z `__all__` i wczytane moduły publiczne (`judge`, `policy`). Import pozostałych działa jak dotąd.

## 2. Co zrobione

| Zakres | Zmiana |
|---|---|
| README, oba języki | strumieniowanie, Claude i Haystack działają po skopiowaniu; tabela „Przykłady do uruchomienia” |
| `examples/` | nowe `streaming_offline.py`, `documents_offline.py`, `rag_offline.py`: bez klucza, sieci i dodatków |
| `docs/EXTENSION_API.md` | własny sędzia i własny magazyn mapowań (SQLite), z uruchamianym kodem; co mówią notatki przy błędach |
| `llms.txt` | rozdział „Public names”: każda nazwa z jednym zdaniem, moduły, nowe przykłady |
| Typy | `py.typed` jest w zbudowanym kole; ze 117 publicznych wywołań bez pełnych adnotacji są 2, oba z biblioteki standardowej (`Enum`, `Protocol`). Nowe: `MaskingUnavailableError.filename: str \| None` |

**Jak działa test.** Każdy blok kodu z obu README, `llms.txt`, `EXTENSION_API.md` i `haystack-integration.md` jest osobnym testem, więc nowy przykład testuje się sam. Pokazany wynik
jest porównywany z prawdziwym. Prawdziwe SDK rozmawiają z atrapą dostawcy, a klient JavaScript z prawdziwą bramką przez potoki.

**Czego test nie uruchamia, tylko sprawdza:**

- `pip install`: czy podane dodatki istnieją; `spacy download`: nazwę modelu; eksport FastPDN: czy moduł istnieje;
- `docker run`: tag obrazu i opcje bramki, bez kontenera; bramka jest budowana, ale nie nasłuchuje;
- `llama-server`: nic; `arbiter=True`: powstają detektory na pustych plikach modelu, bo FastPDN nie ma na tej maszynie.

**Czy testy coś łapią:** 23 celowe usterki w kopii, za pierwszym razem przeżyła jedna (magazyn w SQLite nadpisujący token). Po dopisaniu testu łapane są wszystkie.

## 3. Komunikaty przed i po

`dokumentacja_audytu.py bledy` na obu wersjach, porównanie plików wyjściowych (skrócone „...”):

```diff
 ## detektor z błędem, pliki
-MaskingUnavailableError: masking the file failed with KeyError (dokumentacja_audytu.py:300), so nothing of it is written
-  filename: brak atrybutu
+MaskingUnavailableError: masking the file failed with KeyError (dokumentacja_audytu.py:300) in guard 'umowy', so nothing of it is written
+  notatka: in file 2 of the 2 to mask
+  filename: Wichrowski-2.txt
 ## obraz w trzeciej wiadomości
 MaskingUnavailableError: a 'image' block cannot be masked; pass unknown_blocks='drop' ...
+  notatka: in message 3 of the 3 given
 ## dwa pliki o jednej nazwie
-ValueError: Wichrowski-1.txt and Wichrowski-1.txt would both be written to Wichrowski-1.txt
+ValueError: files 1 and 2 of the list would both be written under one name: rename one, or ...
 ## polanon --file ... --file ... --out
-polanon: masking the file failed with KeyError (...), so nothing of it is written
+polanon: cannot mask Wichrowski-2.txt: masking the file failed with KeyError (...) in guard 'umowy', so ...
```

Notatkę pokazuje ślad błędu, a `str(error)` nie. Nazwa dokumentu jest tylko w `filename`, bo pliki nazywa się od ludzi; wiersz poleceń ją wypisuje, tak jak przy innych błędach plików.
Testy sprawdzają, że nazwisko z tekstu i z nazwy pliku nie trafia ani do komunikatu, ani do śladu błędu.

**Zgodność:** typy wyjątków bez zmian. Zmieniła się treść: kto porównuje cały komunikat, zauważy dopisane „in guard ...”.

## 4. Liczby

| Pomiar | Przed | Po |
|---|---|---|
| Testy | 6339, 1 pominięty (`tesseract`) | **6446**, 1 pominięty (`tesseract`) |
| Pokrycie | 98%, 120 instrukcji niepokrytych | 98%, 118 |
| `run.py`, 7 zbiorów, i `run_agent.py`, same reguły | 8 plików wyniku | identyczne |
| `run.py` i `run_agent.py` ze spaCy | 189 ze 190; 2 wycieki | identyczne |
| Szczyt pamięci, 8 korpusów, same reguły | 0,1-14,3 MB | identyczny |

| Czas, same reguły, najlepszy z 3 przebiegów na przemian | Przed | Po | Zmiana |
|---|---|---|---|
| czat | 8,34 ms | 8,30 ms | -0,5% |
| email | 34,5 ms | 34,6 ms | +0,2% |
| umowa | 337,2 ms | 337,8 ms | +0,2% |
| cv+zalacznik | 1334 ms | 1341 ms | +0,5% |
| 500 PESEL | 77,3 ms | 77,3 ms | 0,0% |
| 500 nazwisk | 90,2 ms | 89,4 ms | -0,9% |
| 2000 nazwisk | 376,8 ms | 376,4 ms | -0,1% |
| proza bez danych | 265,4 ms | 265,9 ms | +0,2% |

`bash docs/audyt/poprzeczka.sh .venv312`: kod 0 w każdym kroku (`ruff check`, `ruff format --check`, `mypy polanon`, 6 torów `pytest`, pokrycie).

## 5. Otwarte i niesprawdzone

- **A274:** `enabled_entities` cytuje całe pole ustawień; do decyzji razem z A236.
- A236, A237, A250 i A251 bez zmian: wymagają decyzji o zachowaniu albo zgodności.
- Zadanie CI, które testuje rozpakowany sdist, wymienia pliki testów po nazwie, więc nowego testu nie uruchomi; uruchomią go zadania `test`, `docs` i `wheel` `[z kodu]`. `.github/workflows` nie ruszałem.
- `docs/EXTENSION_API.md` i `llms.txt` są tylko po angielsku.
- Nie sprawdzono: czasu i pamięci ze spaCy, ogólnej próbki mutantów z R08, Pythona 3.11 i 3.13, Windows.
