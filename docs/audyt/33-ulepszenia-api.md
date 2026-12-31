# R33 - ulepszenia: powierzchnia publicznego API

Gałąź `audyt/0.5.2`, „przed” to `f13fd0c`. Commity: `1b76d10` (kolejność pól) i `8500229` (API). Python 3.12, dane zmyślone, bez sieci. Bez zmiany wersji, tagów i `push`.
Znaleziska A243-A252 w [ZNALEZISKA.md](ZNALEZISKA.md). Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## 1. Co niespójne, co zmienione, jaki test

Testy bez podanego pliku są w `tests/test_api_compatibility.py`.

| ID | Co niespójne (przed) | Co zmienione | Test zgodności |
|---|---|---|---|
| A243 | `GatewayConfig`: `max_calls` i `request_timeout` wstawione w środek pól; wywołanie pozycyjne z 0.5.2 ustawiało je zamiast `pii_map` i `workers`. **Regresja tej gałęzi** (`f50532d`), na `main` jej nie ma | nowe pola na końcu | `test_every_call_the_release_took_is_taken_still` |
| A244 | `Anonymizer(institutions=...)` z README i changelogu: `TypeError`, brak `guards` | bez `guards` działa `default_guards()`; `[]` nadal znaczy „żadnych” | `test_an_anonymizer_without_guards_has_the_default_ones` |
| A245 | `mapping` raz jako `Mapping`, raz jako `dict`, choć nikt go nie zmienia: 10 z 14 błędów `mypy --strict` w kodzie użytkownika | `Mapping` w każdym publicznym wywołaniu poza Haystackiem | `test_every_masking_call_takes_any_mapping`, `test_every_restoring_call_takes_any_mapping`, `test_a_strict_type_checker_accepts_...` |
| A246 | wynik zamiast `result.mapping`: w `turn`, `mask_chunks`, `mask_query`, `StreamRestorer`, `sweep` i `mask_file(s)` błąd „object is not iterable” | ta sama wskazówka co w `anonymize` | `test_a_result_in_place_of_its_mapping_is_named` |
| A247 | `denylist` bierze listę, `allowlist` żądała `Allowlist` | `allowlist=["Zorza"]` obok `Allowlist([...])`, także w `sweep` | `test_an_allowlist_is_taken_as_a_list_of_names_and_as_before`, `test_an_allowlist_of_the_callers_own_is_kept` |
| A248 | `Mode`, `Institutions`, `UnknownBlocks` poza `__all__` (3 błędy `mypy`), a `DEFAULT_ENABLED` nie pasował typem do `sweep` (1 błąd) | eksport trzech typów; `sweep` przyjmuje też `frozenset` | `test_the_names_of_the_release_are_exported_still` i test z `mypy` |
| A249 | brak wywołania na jeden tekst; `mask_file` bierze `anonymizer` trzeci, `mask_chunks` pierwszy | `mask`, `restore`, `result.restore`, `Anonymizer.mask_file` i `mask_files`; stare funkcje bez zmian | `test_mask_gives_what_the_anonymizer_gives`, `test_the_three_ways_to_restore_agree`, `test_a_file_is_masked_the_same_by_the_function_and_the_method` |

**Niczego nie oznaczono jako `deprecated`.** Każda zmiana tylko rozszerza to, co wywołanie przyjmuje, więc nie ma starej formy do wycofania. Nazw `map` ani `tekst` i zapisu innego niż `snake_case` w publicznych sygnaturach nie ma.

`mask(text)` bez modelu spaCy zgłasza `NerModelUnavailableError`, zamiast po cichu maskować mniej; same reguły to `with_ner=False`. Detektory powstają raz na proces, pod blokadą.

## 2. Zgodność wstecz

- **Migawka 0.5.2.** `tests/public_api.py` zapisuje nazwy, rodzaje, kolejność i wartości domyślne argumentów; `tests/public_api_0_5_2.json` powstał z taga `v0.5.2`: 9 modułów, 106 nazw. Test porównuje z nią kod. To on znalazł A243. Komponentów Haystacka migawka nie obejmuje.
- **Testy z v0.5.2 na dzisiejszym kodzie** (bez `test_agent_benchmark.py`): 3873 przeszły, 19 padło, przed rundą i po niej te same. Te 19 to skutki wcześniejszych rund: zmiany z changelogu (`language_model` w `/health`, `__cause__`, siedziba firmy, miniatura DOCX) i testy funkcji wewnętrznych.
- **Wyniki maskowania** przed i po: ten sam skrót dla 28 tekstów w 4 ustawieniach (tekst, fragmenty, mapowanie, `sweep`, strumień, tura, `mask_chunks`), na regułach i ze spaCy.
- **Czy testy coś łapią:** 11 celowych usterek w kopii, złapane wszystkie. Usunięcie blokady w `mask` za pierwszym razem przeszło, więc test wymusza teraz wyścig.

Co może zauważyć użytkownik: `StreamRestorer.mapping` ma typ `Mapping`, więc `mypy` zgłosi `restorer.mapping[...] = ...` (w działaniu bez zmian); napis podany jako mapowanie to teraz `TypeError`, w części wywołań był `ValueError`; `from polanon import *` wnosi też `mask` i `restore`.

## 3. Jakość i czas

Wykrywanie bez zmian (część 2), progi w `test_benchmark.py` i `test_agent_benchmark.py` przechodzą, więc liczby z `08-jakosc.md` i `09-wydajnosc.md` zostają. Tekst 50 KB na regułach, najlepszy z 7, dwa przebiegi: przed 410 i 424 ms, po 404 i 404 ms.

Poprzeczka: 6232 testy przeszły, 1 pominięty (`tesseract`), pokrycie 98%, `ruff` i `mypy polanon` czyste.

## 4. Zostawione świadomie

- **A250:** ta sama pomyłka daje różne wyjątki: sędzia w `anonymize_sync` to `RuntimeError`, w turze i indeksie `ValueError`; `enabled="PESEL"` to `ValueError`, a `denylist="..."` `TypeError`. Ktoś może je łapać.
- **A251:** dwa słowniki tego samego wyboru: `unknown_blocks` (`raise`, `drop`, `keep`) i `unsupported` bramki (`refuse`, `drop`, `pass`). Drugi jest częścią wiersza poleceń.
- **A252:** komponenty Haystacka mają `mapping: dict`, bo Haystack łączy gniazda według typów `[z kodu]`; większość podmodułów nie ma `__all__`, a dodanie go zawęziłoby `import *`.
- `sweep(restored_text)` i `leaked_tokens(payload)` zostają: te nazwy mówią, który tekst podać.

Nie sprawdzono: Pythona 3.11 i 3.13 oraz podpowiedzi w samych edytorach.
