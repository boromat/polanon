# R15 - naprawy partii D: arkusze, RAG i wrogie dokumenty

Gałąź `audyt/0.5.2`, Python 3.12, openpyxl 3.1.5, haystack-ai 3.6.0. „Stary kod” to `main` (`014bdbc`) w osobnym worktree
z nowymi testami skopiowanymi obok. „Przed” to `4abd2dc`, „po” to `3552834`. Dane i klucze zmyślone, bez sieci.
`dokumenty` oznacza `.venv312/bin/python benchmarks/dokumenty_audytu.py`, `prywatnosc` to `benchmarks/prywatnosc_audytu.py`.

## 1. Co zrobiono

Wszystkie dziewięć pozycji odtworzyło się przed zmianą i wszystkie są naprawione w opisanym zakresie. Fałszywych alarmów
nie było. Doszły trzy nowe znaleziska (rozdział 7).

| Pozycja | Commit | Zmiana |
|---|---|---|
| A75 daty i PESEL-e jako liczby | `f9e764c`, `346d896` | `docs/_cells.py:94`: liczba i data czytane tak, jak pokazuje je Excel; `guards/recognizers_pl.py:1661`: data pod nagłówkiem „Data urodzenia” |
| A78, A79 pliki, które zajmują pamięć | `c94b18b` | `docs/_cells.py:223`: komórki, scalenia, linki i elementy liczone strumieniem przed otwarciem pliku; `:157`: limit znaków |
| A87 PESEL w ostrzeżeniu openpyxl | `d7689c1` | `docs/_cells.py:177`: ostrzeżenia wyciszone tylko na czas odczytu |
| A80 uszkodzone kopie | `71d87d1`, `28ec429` | `docs/_formulas.py:139`: wynik formuły zostaje, jeśli nie zależy od zamaskowanej komórki; nazwa kolumny tabeli równa nagłówkowi; `docs/mask.py:293`: token liczby w JSON w cudzysłowie |
| A84 PDF z połówką emoji | `e8b4aec` | `docs/mask.py:380`: `MaskingUnavailableError` bez treści pliku |
| A83 wartość przecięta przez splitter | `15f5e82` | `index.py:357`: ustępy składane przed maskowaniem, każdy kawałek dostaje token całej wartości |
| A82 `meta` w Haystacku | `408635d` | `integrations/haystack.py:582`: wartość czytana pod nazwą pola; także `Path`, liczby i daty, o których pole mówi, że kogoś identyfikują |
| A85 wspólne `id` | `bd5b706` | drugi dokument tej samej partii dostaje `id` będące odciskiem z kluczem |

`408635d` naprawia też błąd znaleziony po drodze: ponowne indeksowanie tekstu z nazwiskiem małymi literami kończyło się
`PseudonymCollisionError`.

## 2. Testy dowodowe

`[odtworzone]` Te same 83 przypadki (26 testów): na `main` **83 failed** (48 s), na nowym kodzie **83 passed**.

| Pozycja | Przypadki | Testy |
|---|---|---|
| A75 | 18 | `test_a_birth_date_in_a_date_cell_...`, `test_a_pesel_that_lost_its_zero_as_a_number_is_masked`, `test_a_number_is_read_as_its_format_shows_it`, `test_a_pesel_a_formula_came_to_is_masked`, `test_dates_under_a_heading_of_birth_dates_are_found`, `test_only_the_dates_under_the_heading_are_birth_dates`, `test_a_long_table_is_read_in_linear_time` |
| A78, A79 | 6 | `test_a_workbook_that_merges_or_links_a_whole_sheet_is_refused`, `test_a_document_with_a_cell_wider_than_any_table_is_refused`, `test_one_long_string_in_many_cells_...`, `test_a_file_too_dense_to_hold_in_memory_is_refused` |
| A87 | 2 | `test_a_pesel_in_a_cell_formatted_as_a_date_is_in_no_warning` |
| A80 | 14 | `test_the_results_of_formulas_stay_in_the_copy`, `test_a_result_worked_out_from_a_masked_cell_...`, `test_a_table_names_its_columns_...`, `test_a_number_masked_in_a_json_file_becomes_a_string`, `test_what_a_formula_reads_is_told_from_its_code` |
| A84 | 2 | `test_a_pdf_with_half_an_emoji_is_refused_without_quoting_it` |
| A83 | 23 | `test_no_piece_of_a_value_a_splitter_cut_reaches_the_index` i trzy inne w `test_index.py` |
| A82, A85 | 18 | `test_a_value_only_its_field_tells_of_is_masked_in_meta`, `test_two_documents_that_come_out_alike_are_both_stored` i trzy inne w `test_haystack.py` |

`[policzone]` 17 z tych przypadków pada na starym kodzie tylko dlatego, że nie ma tam funkcji albo stałej, którą sprawdzają
(10 o czytaniu formuł, 5 o zakładce ustępów, 2 o gęstości pliku). Same nie dowodzą błędu; dowodzą go pozostałe.

## 3. Pomiary przed i po

`[odtworzone]`

| Pomiar | Przed | Po |
|---|---|---|
| `dokumenty xlsx`: data urodzenia w komórce typu data i jako tekst pod nagłówkiem | jawna | token |
| `dokumenty xlsx`: PESEL `2070803628` jako liczba, w kopii i w `extract_text` | jawny | token |
| `dokumenty rag`: jawne kawałki PESEL przy cięciu co 200, 500, 1000 znaków | 3, 2, 1 | 0, 0, 0 |
| `dokumenty rag`: jawne kawałki nazwisk przy tych samych cięciach | 1, 1, 0 | 0, 0, 0 |
| 120 losowych cięć, jawne kawałki: zakładka od 16 / 1-15 / brak | 82 / 30 / 17 | 0 / 0 / 0 |
| `dokumenty rag`: `pesel`, `telefon`, `data_urodzenia`, `nazwisko`, `Path` w `meta` | jawne | tokeny |
| `dokumenty rag`: dwa różne dokumenty o jednym `id` po masce | tak | nie |
| `dokumenty struktura`: zapisany wynik formuły | brak | 5 |
| `dokumenty struktura`: nazwa kolumny tabeli | PESEL jawny | równa nagłówkowi |
| `dokumenty struktura`: JSON z zamaskowaną liczbą | `JSONDecodeError` | poprawny |
| `dokumenty wrogie`: PDF z połówką emoji | `UnicodeEncodeError` | `MaskingUnavailableError` |
| `dokumenty bomby`: scalenie `A1:XFD1048576`, 5 KB | `MemoryError`, 6,7 s, +837 MB | odmowa, 0,1 s |
| `dokumenty bomby`: `gridSpan` 10^9 jako tekst | 6,1 s, +1058 MB | odmowa, 0,1 s |
| `dokumenty bomby`: napis wspólny x 1000, 10 KB | 100 mln znaków | odmowa, 0,1-0,2 s |
| `prywatnosc komunikaty`: PESEL w ostrzeżeniu, dwa wiersze XLSX | 2 | 0 |

W częściach „segmenty” skrypt woła wnętrze biblioteki, więc widać tam surowe `TooMuchError`. Publiczne funkcje zgłaszają
`UnsupportedFileError` z powodem `unpacks_too_large`.

Bez zmian: `dokumenty docx` i `pdf`, wykrywanie w `benchmarks/run.py --ner` i `run_agent.py --ner` (wyniki identyczne),
scalenie `A1:J25000` dalej przyjmowane. Gęsty arkusz 8 MB XML zajmuje 322 MB zamiast 300 MB i trwa 6,0 s zamiast 4,5 s.
Koszt czasu:

| Operacja | Przed | Po |
|---|---|---|
| 150 KB w ustępach po 500 znaków, zakładka 50 | 1,38 s | 1,08 s |
| to samo bez zakładki | 1,25 s | 2,33 s |
| `extract_text`, 20 tys. wierszy | 0,78 s | 1,01 s |
| `mask_file`, 20 tys. wierszy | 3,14 s | 3,56 s |

## 4. Poprzeczka

`[odtworzone]` `docs/audyt/poprzeczka.sh` na końcu gałęzi, w czystym worktree, kod wyjścia 0:

| Sprawdzenie | R14 | R15 |
|---|---|---|
| `mypy polanon` | czysto | czysto, 64 pliki |
| `ruff check .`, `ruff format --check .` | czysto | czysto |
| `pytest` | 4202, 1 pominięty | 4285, 1 pominięty (brak `tesseract`) |
| Pokrycie | 98% | 98% (8123 instrukcje, 121 pominiętych) |

W głównym katalogu `ruff` zgłasza 15 błędów i jeden plik do sformatowania, wszystkie w nieśledzonym
`narzedzia/test-naglowki.py`. Plik nie należy do tej rundy i został nietknięty.

## 5. Zmiany widoczne dla użytkownika

Opisane w `CHANGELOG.md`, obu README i `docs/THREAT_MODEL.md`.

- **Nowe odmowy** z powodem `unpacks_too_large`: maskowany skoroszyt z ponad 1 000 000 komórek albo ze scaleniami i linkami na
  ponad 250 000 komórek; DOCX z ponad 2 000 000 elementów XML; DOCX czytany jako tekst z komórką szerszą niż 16 384 kolumny;
  plik z tekstem ponad 20 mln znaków. Prawdziwy, bardzo duży arkusz też się na tym zatrzyma.
- **Typ wartości.** Liczba `pesel` w `meta` Haystacka i w JSON staje się tekstem i jako tekst wraca.
- **`extract_text`** pisze datę jako `1985-03-12`, bez ` 00:00:00`, a liczbę z zerami i separatorami jej formatu.

## 6. Decyzje

- **A80:** wynik formuły policzony z zamaskowanej komórki znika, chyba że sam jest tokenem. `=LEWY(A1;3)` zdradziłby kawałek
  nazwiska. Excel liczy go od nowa przy otwarciu.
- **A83:** ustępy bez wspólnych 16 znaków są łączone tylko wtedy, gdy mają jedną długość i wartość jest rozpoznawana
  w poprzek cięcia. Luźniejsza zasada sklejała niepowiązane teksty i psuła wartości.
- **A82:** samotne nazwisko jest maskowane pod polem na nazwisko, a nie pod każdym: `author` bywa nazwą firmy.
- **A84:** `MaskingUnavailableError`, a nie `UnsupportedFileError` z propozycji R06: plik dał się przeczytać, nie da się zapisać
  kopii.

## 7. Co zostaje

- **A137 (nowe, waga A):** PESEL bez zgubionego zera wychodzi jawnie z CSV i JSON. Najpilniejsze: CSV zapisany z Excela
  często tak wygląda.
- **A138 (nowe):** nazwa kolumny tabeli w kodzie formuły zostaje jawna i nie pasuje już do nazwy w tabeli.
- **A139 (nowe):** komórki obok formuły tablicowej zachowują kawałki wartości.
- **A83:** dwa ustępy różnej długości, przecięte w środku wartości i z mniej niż 16 wspólnymi znakami.
- **A85:** dwa dokumenty jednakowe po masce, indeksowane w osobnych partiach, dalej mają jedno `id`.
- **A10:** zamknięta tylko tabela; pozostałe zapisy daty z tej pozycji są otwarte. **A73:** zamknięte tylko nazwy kolumn.
- Nietknięte: A72, A74, A76, A77, A81, A86. Miejsca z A72-A74 wymienia teraz THREAT_MODEL.
- Nie sprawdzono: kopii w prawdziwym Excelu i Wordzie, a więc także przeliczenia formuł po otwarciu.
