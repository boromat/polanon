# R10 - naprawy partii A (pozycje krytyczne)

Gałąź `audyt/0.5.2`, Python 3.12.14, `pl_core_news_md` 3.8.0. „Stary kod” to `main` (`v0.5.2`) w `/tmp/stare`, z
nowymi testami skopiowanymi obok. Dane zmyślone, bez sieci.

## 1. Co naprawiono

Z 16 pozycji `A` sześć, od najgroźniejszej.

| Pozycja | Commit | Zmiana u źródła |
|---|---|---|
| A71: DOCX Strict wychodził cały jawnie | `4d17335` | `polanon/docs/_docx.py`: część z tekstem w innej przestrzeni nazw albo plik bez treści głównej daje `unreadable`; kopia nie powstaje |
| A40: bramka wysyłała nieznane pola jawnie | `2d9151c`, `a802b03` | `polanon/gateway/payloads.py`: lista ustawień dozwolonych zamiast listy pól maskowanych; każde inne pole żądania, wiadomości i narzędzia maskowane jak dane. `polanon/turn.py`: każdy tekst z `reasoning_details` |
| A09: hasło i klucz API pod kluczem w cudzysłowie | `464cf4e` | `polanon/guards/secrets.py`: reguła klucza w cudzysłowie i `credential_kind`; `polanon/turn.py`: wartość czytana razem z kluczem |
| A61: PESEL, NIP, telefon jako liczba w JSON | `e834d68` | `polanon/turn.py`: liczba maskowana, gdy jest PESEL-em, gdy nazywa ją klucz albo gdy tura już ją ukrywa; `polanon/leaks.py`: ostatnia kontrola czyta liczby |
| A59: data urodzenia jako obiekt `date` | `dc940eb` | `polanon/turn.py`: `default` działa przed odczytaniem etykiety, a etykieta schodzi do list |
| A119: 352 znaki zatrzymywały proces na 5 s | `95dad9f` | `polanon/guards/recognizers_pl.py`: powtórzenia zaborcze i najwyżej sześć |

## 2. Testy dowodowe

| Pozycja | Test | Stary kod |
|---|---|---|
| A71 | `test_a_docx_whose_text_cannot_be_read_is_refused_and_no_copy_is_written` | pada 3 z 3 |
| A40 | `test_a_field_of_a_{chat,responses,messages}_request_...`, `test_a_field_of_an_embeddings_request_...`, `test_a_value_first_named_in_a_document_beside_the_messages_is_masked_in_both` | pada 26 z 26 |
| A40, regresja | `test_a_role_that_ends_an_answer_stays_in_the_stop_sequences` | pada 4 z 4 na kodzie sprzed `a802b03` |
| A09 | `test_a_credential_under_a_quoted_key_is_masked`, `test_a_credential_in_a_tool_s_result_is_masked_by_the_key_it_stands_under` | pada 13 z 13 i 6 z 6 |
| A61 | `test_an_identifier_kept_as_a_number_is_masked`, `test_a_number_the_conversation_already_hides_is_masked_under_any_key` | pada 10 z 10 i 1 z 1 |
| A59 | `test_a_birth_date_a_database_returned_as_an_object_is_masked` | pada 10 z 10 |
| A119 | `test_the_label_of_coordinates_is_read_in_linear_time` | pada 5 z 5: jeden po 6,1 s, cztery przerwane po 12 s |
| A119 | `test_coordinates_are_found_after_every_form_of_their_label` | pada 1 z 6 (liczba sklejona z etykietą); pozostałe pilnują, że nic nie ubyło |

Cztery testy pilnują **nadmiaru** i na starym kodzie przechodzą, bo nie miał on tych reguł. Ich dowodem jest mutacja
nowego kodu:

| Test | Mutacja | Wynik |
|---|---|---|
| `test_the_settings_of_a_request_pass_as_they_came` | puste listy ustawień | pada |
| `test_what_only_looks_like_a_credential_under_a_quoted_key_stays` | każda wartość pod kluczem to sekret; osobno: bez każdej z trzech list wyjątków | pada 6 z 8; 2, 1 i 1 z 8 |
| `test_a_value_that_is_no_credential_stays_under_a_credential_s_key` | każda wartość pod kluczem to sekret | pada |
| `test_other_numbers_stay_numbers` | bez listy „słów o wartości”; każda liczba czytana jak tekst | pada; pada |

## 3. Pomiary

Benchmarki repozytorium uruchamiane po każdej naprawie. Wyjście czterech poleceń było za każdym razem **identyczne co
do znaku** z punktem odniesienia:

| Pomiar | Przed | Po |
|---|---|---|
| `run.py --ner` | 188 ze 190, 6 nadmiarowych | 188 ze 190, 6 nadmiarowych |
| `run.py` | 177 ze 190, 0 nadmiarowych | 177 ze 190, 0 nadmiarowych |
| `run_agent.py --ner` | 2 z 284 jawne, 6 tokenów na darmo | 2 z 284 jawne, 6 tokenów na darmo |
| `run_agent.py` | 28 z 284 jawne, 0 na darmo | 28 z 284 jawne, 0 na darmo |

Te benchmarki nie zawierają naprawianych zapisów, więc mówią tylko, że nic się nie pogorszyło. Poprawę pokazują harnessy
audytu:

| Harness | Przed | Po |
|---|---|---|
| `proby_audytu.py --czesc proby`, A09 | 5 z 5 jawne | 0 z 5 |
| to samo, wszystkie próby | 48 przecieków, 29 nadmiarowych | 43 przecieki, 29 nadmiarowych |
| `proby_audytu.py --czesc tura`, rekord 10 pól | 7 jawnych w turze, 8 wprost | 6 i 7 (ubyło hasło) |
| `bramka_audytu.py pola`, pola z A40 | 16 jawnych | 0 |
| `strumien_audytu.py tura`, A59 i A61 | `date`, `datetime`, lista i trzy liczby jawne | wszystkie zamaskowane |
| `gps(geograficzn1` x 22, sam detektor | 6,1 s | poniżej 0,01 s |

Zbiorów zewnętrznych (`run_external.py`: OpenPII, KPWr, TERYT) **nie** zmierzono, bo wymagają pobrania danych.

**Regresja znaleziona w tej rundzie.** Po `2d9151c` spaCy brało `"\n\nHuman:"` w `stop_sequences` za firmę, więc model by
się na nim nie zatrzymał, a słowo „Human” byłoby maskowane w całej rozmowie. Nie widział tego żaden test ani benchmark,
tylko ręczna próba bramki ze spaCy na typowych polach technicznych. `a802b03` przepuszcza nazwy ról bez zmian.

## 4. Poprzeczka

`docs/audyt/poprzeczka.sh` na `a802b03`:

| Sprawdzenie | Przed (R08) | Po |
|---|---|---|
| `ruff check .`, `ruff format --check .` | czysto | czysto |
| `mypy polanon` | 62 pliki, 0 błędów | 62 pliki, 0 błędów |
| `pytest` | 3903 przeszły, 1 pominięty | 3998 przeszło, 1 pominięty (brak `tesseract`) |
| Pokrycie | 98% | 98% (7764 instrukcje, 123 pominięte) |

## 5. Zmiany widoczne dla użytkownika

Publiczne nazwy i sygnatury bez zmian. Zachowanie zmienia się tak:

- `mask_data` i `mask_messages` zamieniają liczbę-identyfikator na token, czyli **tekst**, i jako tekst ona wraca. Kto
  waliduje schemat wyniku narzędzia, zobaczy `str` zamiast `int`.
- Bramka maskuje pola spoza listy ustawień. Ustawienie nowego dostawcy, którego nie ma na liście, dostanie token tylko
  wtedy, gdy detektory wezmą jego tekst za dane; wtedy trzeba je dopisać do `_SETTINGS`.
- Bramka pomija `annotations` w wiadomościach czatu, jak wcześniej w Responses API.
- DOCX w odmianie Strict jest odrzucany, dopóki ktoś nie dopisze jego obsługi.

## 6. Co zostało

- **Pozostałe `A`:** A10, A11, A12, A13, A16 (wykrywanie), A29 (forma nazwiska w tym samym tekście), A72, A73, A75
  (miejsca w DOCX i XLSX, liczby i daty w XLSX), A82 (Haystack: `meta` bez nazwy pola). `_label_of` w `turn.py` jest
  gotowym miejscem na A12 i A13: wystarczy dopisać etykiety tekstów.
- **A42** (Responses API: znane pole w innym kształcie) i **A43** (`--pass-unsupported`) nietknięte; to osobne pozycje `B`.
- **Granice A09:** hasło z oboma rodzajami cudzysłowów może zostać zamaskowane w części, a układ
  `{"name": "DB_PASSWORD", "value": "..."}` nie jest czytany. Login pod kluczem `login` w JSON zostaje jawny.
- **Granice A61:** liczba bez etykiety w kluczu, która nie jest PESEL-em ani znaną wartością (NIP pod `id`), zostaje.
  Tak samo liczby w schematach narzędzi (`enum`), bo token zmieniłby ich typ.
