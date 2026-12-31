# R11 - naprawy partii B (rzeczy odczuwalne)

Gałąź `audyt/0.5.2`, Python 3.12.14, `pl_core_news_md` 3.8.0. „Stary kod” to `main` (`v0.5.2`) w osobnym worktree, z
nowymi testami skopiowanymi obok i limitem 3 s na test. Dane zmyślone, bez sieci.

## 1. Co zrobiono

Osiem pozycji `B`: sześć zamkniętych w całości, A22 częściowo, A88 naprawione w połowie, a w połowie odrzucone.

| Pozycja | Commit | Zmiana | Status |
|---|---|---|---|
| A120: etykieta i długi ciąg spacji | `5c6cf57` | `guards/recognizers_pl.py`, `guards/international.py`, `guards/secrets.py`, `_view.py`: `\s*[:-]?\s*` na `\s*(?:[:-]\s*)?`; powtórzenia tytułów i słów „KW” z limitem | naprawione |
| A121: koszt mapowania w każdym tekście | `5f70abb` | `_canonical.py`: pamięć podręczna, czyszczona w `_matching.forget()` | naprawione |
| A45: U+2028 rozcina zdarzenie | `8e7b715` | `gateway/app.py`: własny podział na wiersze zamiast `aiter_lines`; na wyjściu te trzy znaki jako `\u2028` itd. | naprawione |
| A02: kontrola na pętli zdarzeń | `965a967` | `gateway/app.py`: `_check` w wątku | naprawione, z resztą (część 3) |
| A22: każde 9 cyfr to telefon | `c922744` | `guards/recognizers_pl.py`: `_locate_phone` pomija kwotę i liczbę rzeczy | częściowo, 2 z 5 |
| A23: `password: None` jako sekret | `0d9480f` | `guards/secrets.py`: typ, pusta wartość, odczyt środowiska i reguła długości to nie hasło | naprawione |
| A31: `enabled_entities` po cichu wyłącza maskowanie | `11f4403` | `policy.py`: dowolna wielkość liter, etykiety, średnik; lista bez żadnego typu to `ValueError` | naprawione |
| A88: detektory z generatora | `d7950c9` | `__init__.py`: `list(guards)` | generator naprawiony, `guards=[]` odrzucone |

**Odrzucone: `guards=[]` (połowa A88).** To nie jest „nic nie maskuje”. Pusta lista maskuje wartości z podanego
mapowania, a tak używają jej trzy testy w `tests/test_pipeline.py`; błąd zabrałby działające użycie:

```
Anonymizer([]).anonymize_sync("Jan Kowalski dzwonił.", {"<OSOBA_1>": "Jan Kowalski"}).anonymized
'<OSOBA_1> dzwonił.'
```

Docstring teraz to mówi.

## 2. Testy dowodowe

Na starym kodzie padają wszystkie: 45 z 45 dla A120 i 31 z 31 dla pozostałych.

| Pozycja | Test | Przypadki |
|---|---|---|
| A120 | `test_a_label_before_a_long_run_of_spaces_is_read_in_linear_time` | 45 |
| A121 | `test_a_person_s_canonical_form_is_worked_out_once_per_call` | 1 |
| A45 | `test_a_line_separator_inside_a_streamed_event_does_not_cut_it`, `test_the_lines_of_a_stream_are_the_same_however_its_bytes_are_cut` | 3 i 1 |
| A02 | `test_the_last_check_runs_off_the_event_loop` | 1 |
| A22 | `test_an_amount_or_a_count_is_no_phone_and_a_phone_beside_it_still_is` | 6 |
| A23 | `test_code_and_rules_about_passwords_...`, `test_a_type_after_a_password_label_...` | 9 i 1 |
| A31 | `test_a_stored_list_of_types_is_read_in_any_case_...`, `test_a_stored_list_that_names_no_type_...` | 5 i 3 |
| A88 | `test_guards_given_as_a_generator_mask_as_a_list_does` | 1 |

- Test podziału na wiersze pada na starym kodzie dlatego, że funkcji `_event_lines` tam nie ma. Dowodem na błąd A45 są
  trzy przypadki testu przez bramkę.
- Testy A22 i A23 mają w jednym tekście fałszywy alarm i prawdziwą daną, więc pilnują też, żeby niczego nie ubyło.
- W istniejącym `test_the_search_for_known_values_is_prepared_once_per_set_of_values` zmieniono jedną asercję. Liczyła
  trafienia pamięci kluczy, a po A121 pytań do niej jest mniej. Teraz liczy obliczenia: jedno na wartość.

## 3. Pomiary przed i po

Czas, same reguły:

| Pomiar | Przed | Po |
|---|---|---|
| A120: `Contact` i 4 KB spacji | 4,21 s | 0,03 s |
| A120: `MVA/ IVA` i 4 KB spacji | 4,40 s | 0,03 s |
| A120: tabela 200 wierszy, odstęp 160 spacji | 1,57 s | 0,26 s |
| A120: ta sama tabela, odstęp 1 spacji | 0,012 s | 0,012 s |
| A120: wejścia ponad 0,3 s przy 8 KB (`wydajnosc ciagi`, lista z R09) | 33 | 0 |
| A121: zdanie z 70 znaków przy 400 osobach | 22,0 ms | 5,7 ms |
| A121: to samo przy 1600 osobach | 89,4 ms | 27,2 ms |
| A121: rozmowa 200 wiadomości, każda z nową osobą | 4,21 s | 1,79 s |
| A02: najdłuższa przerwa pętli, 200 tys. znaków | 53 ms | 17 ms |
| A02: to samo, 600 tys. znaków | 165 ms | 45 ms |

- **Pamięć A121:** 1600 osób to 3,98 MB zamiast 3,65 MB, szczyt 4,57 MB zamiast 4,33 MB. Po `forget()` zostaje tyle samo
  co przedtem (0,15 MB), więc nazwiska nie zostają w pamięci.
- **A02 nie schodzi do zera.** Wyrażenia regularne trzymają GIL, więc wątek skraca przerwę ok. trzykrotnie. Do zera
  zeszłaby dopiero kontrola w procesie roboczym.
- **A120:** po zmianie samych wzorców stary i nowy kod dały identyczne zakresy na 62 113 tekstach: próbkach, korpusach,
  tekstach z testów i 60 000 losowych zbitek etykiet, odstępów i wartości. Po wszystkich ośmiu zmianach treść wyników na
  tych tekstach też się nie zmieniła.

Wykrywanie, benchmarki repozytorium (wyjście czterech poleceń identyczne co do znaku):

| Pomiar | Przed | Po |
|---|---|---|
| `run.py --ner` | 188 ze 190, 6 nadmiarowych | 188 ze 190, 6 nadmiarowych |
| `run.py` | 177 ze 190, 0 nadmiarowych | 177 ze 190, 0 nadmiarowych |
| `run_agent.py --ner` | 2 z 284 jawne, 6 na darmo | 2 z 284 jawne, 6 na darmo |
| `run_agent.py` | 28 z 284 jawne, 0 na darmo | 28 z 284 jawne, 0 na darmo |
| `proby_audytu.py --czesc proby` | 43 przecieki, 29 nadmiarowych | 43 przecieki, **21** nadmiarowych |

Benchmarki nie zawierają naprawianych zapisów, więc mówią tylko, że nic się nie pogorszyło; poprawę A22 i A23 pokazuje
ostatni wiersz. Zbiorów zewnętrznych (`run_external.py`) nie zmierzono, bo wymagają pobrania danych.

## 4. Poprzeczka

`docs/audyt/poprzeczka.sh` na kodzie i testach z `d7950c9`, 1 min 39 s:

| Sprawdzenie | R10 | R11 |
|---|---|---|
| `ruff check .`, `ruff format --check .` | czysto | czysto |
| `mypy polanon` | 62 pliki, 0 błędów | 62 pliki, 0 błędów |
| `pytest` | 3998 przeszło, 1 pominięty | 4074 przeszły, 1 pominięty (brak `tesseract`) |
| Pokrycie | 98% | 98% (7814 instrukcji, 122 pominięte) |

## 5. Zmiany widoczne dla użytkownika

Opisane w `CHANGELOG.md`. README bez zmian: żadna nie przeczy temu, co w nim stoi. Uwagi wymagają trzy:

- `enabled_entities` zgłasza teraz `ValueError` tam, gdzie zwracało pusty zbiór. Pusta lista dalej daje pusty zbiór.
- „123 456 789 zł” wychodzi jawnie. Numer telefonu wpisany tuż przed „zł”, bez etykiety, bez kierunkowego i bez liczby po
  walucie, też wyjdzie.
- Hasło, które bez cudzysłowu brzmi dokładnie `string`, `None`, `true` albo `value`, wychodzi jawnie. W cudzysłowie dalej
  jest maskowane.

## 6. Co zostało

- **A22:** `order_id: 600700800`, `x = 123456789` i `3.141592653` dalej są telefonem. To celowe: taki sam zapis ma telefon
  w eksporcie i w liście numerowanej („1.601234567”), a wyciek jest gorszy niż zbędny token.
- **A31:** literówka w jednym z kilku typów („person,pesl”) dalej jest pomijana po cichu, bo tak mówi umowa funkcji i jej test.
- **A39:** ukośniki naprawione razem z A120, `Aa-Aa-...` nie (`ADDRESS_BEFORE_POSTCODE_PATTERN`, 8 KB: 1,2 s). Nowy skan
  wzorców znalazł jeszcze dwa słabsze ciągi, po ok. 0,35 s przy 8 KB: `PIN do PIN do ...` i `driving licence kat. AAA...`.
- **Najpilniejsze `B` na następną rundę to bramka:** A41 (`/v1/models/../files` otwiera dowolny GET z kluczem operatora),
  A44 (ciasteczka dostawcy przechodzą między klientami) i A49 (hasło z `--upstream` w logu). Pominięte tu, bo runda
  dotyczyła rzeczy odczuwalnych, ale ważniejsze od reszty listy.
- **Optymalizacje z R09 niewdrożone:** A122 (mniejszy `CHUNK_CHARS`) wymaga pomiaru wykrywania na większym zbiorze, A30
  nieruszone.
