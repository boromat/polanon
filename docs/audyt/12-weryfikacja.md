# R12 - weryfikacja napraw z R10 i R11

Gałąź `audyt/0.5.2`, Python 3.12.14, `pl_core_news_md` 3.8.0. `main` to `014bdbc` (`v0.5.2`) w osobnym worktree z nowymi
testami skopiowanymi obok i limitem 12 s na test. „Po R11” to `76bf827`, „HEAD” to stan po tej rundzie. Dane zmyślone,
bez sieci.

## 1. Najważniejsze

1. **Naprawy z R10 i R11 działają dla zapisów, które miały testy.** 155 ze 171 przypadków pada na `main`; pozostałe 16
   nie dowodzi naprawy, tylko pilnuje nadmiaru albo starych zapisów (część 3).
2. **Siedem z czternastu dało się obejść zapisem prawie takim samym**: A71, A40, A09, A61, A59, A22, A23.
3. **Jedna naprawa sama wprowadziła wyciek.** Po `c922744` telefon w kolumnie przed walutą
   (`Jan<TAB>601234567<TAB>PLN`) wychodził jawnie, a na `main` był maskowany (A132).
4. Obejścia zamknięto w dziewięciu commitach. Otwarte zostają A134 i jedno miejsce dopisane do A72.
5. Benchmarki wykrywania są identyczne co do znaku z `main`, czas i pokrycie bez pogorszenia.

## 2. Naprawa po naprawie

Kolumny „próby” to liczba prób zakończonych źle w `benchmarks/weryfikacja_audytu.py`, na `main` / po R11 / na HEAD.
Próby liczą też nadmiar, a na `main` część z nich pada z powodu pierwotnego błędu.

| Naprawa | Test dowodowy | `main` | HEAD | Nowych prób | `main` / po R11 / HEAD | Wynik |
|---|---|---|---|---|---|---|
| A71 DOCX Strict | `test_a_docx_whose_text_cannot_be_read_...` | pada 3/3 | przechodzi | 9 | 7 / 5 / 1 | obejście: A126, A127; reszta to A72 |
| A40 nieznane pola | `test_a_field_of_a_{chat,responses,messages}_request_...`, `..._embeddings_...`, `test_a_value_first_named_...`, `test_a_role_that_ends_...` | pada 30/30 | przechodzi | 27 | 24 / 19 / 2 | obejście: A128; otwarte A134 |
| A09 klucz w cudzysłowie | `test_a_credential_under_a_quoted_key_is_masked`, `test_a_credential_in_a_tool_s_result_...` | pada 13/13 i 6/6 | przechodzi | 44 | 39 / 28 / 0 | obejście: A129 |
| A61 liczby | `test_an_identifier_kept_as_a_number_...`, `test_a_number_the_conversation_already_hides_...` | pada 10/10 i 1/1 | przechodzi | 24 | 19 / 8 / 0 | obejście: A130 |
| A59 data jako obiekt | `test_a_birth_date_a_database_returned_...` | pada 10/10 | przechodzi | 12 | 9 / 5 / 0 | obejście: A131 |
| A119 etykieta GPS | `test_the_label_of_coordinates_...` | pada 5/5 (4 przerwane po 12 s) | przechodzi | 10 wypełnień x 45 etykiet, wspólnie z A120 | - / - / 0 | potwierdzona |
| A120 długie odstępy | `test_a_label_before_a_long_run_of_spaces_...` | pada 45/45 (12 przerwanych) | przechodzi | jak wyżej | - / - / 0 | potwierdzona |
| A121 formy nazwisk | `test_a_person_s_canonical_form_...` | pada 1/1 | przechodzi | 2 | 0 / 0 / 0 | potwierdzona testem i pomiarem R11; próby pilnują tylko, że pamięć niczego nie myli |
| A45 U+2028 | `test_a_line_separator_inside_...` | pada 3/3 | przechodzi | 11 (trzy API, CR, CRLF, po 1, 3 i 7 bajtów) | 11 / 0 / 0 | potwierdzona |
| A02 kontrola w wątku | `test_the_last_check_runs_off_the_event_loop` | pada 1/1 | przechodzi | 4 | 3 / 0 / 0 | potwierdzona, także że dalej zatrzymuje wywołanie |
| A22 kwota i telefon | `test_an_amount_or_a_count_...` | pada 6/6 | przechodzi | 13 | 2 / 6 / 0 | **wprowadziła wyciek**: A132 |
| A23 słowo zamiast hasła | `test_code_and_rules_about_passwords_...`, `test_a_type_after_a_password_label_...` | pada 9/9 i 1/1 | przechodzi | 14 | 8 / 6 / 0 | obejście: A133 |
| A31 lista typów | `test_a_stored_list_of_types_...`, `test_a_stored_list_that_names_no_type_...` | pada 5/5 i 3/3 | przechodzi | 7 | 5 / 0 / 0 | potwierdzona |
| A88 generator | `test_guards_given_as_a_generator_...` | pada 1/1 | przechodzi | 6 | 5 / 0 / 0 | potwierdzona |

`test_the_lines_of_a_stream_...` (A45) pada na `main` tylko dlatego, że nie ma tam funkcji `_event_lines`. Nie jest
dowodem błędu; dowodem są trzy przypadki przez bramkę.

## 3. Testy, które przechodzą także na `main`

16 przypadków w pięciu testach. Nie są testami naprawy, tylko strażnikami. Sprawdziłem je mutacjami kodu z HEAD:

| Test | Przypadki | Mutacja | Wynik |
|---|---|---|---|
| `test_coordinates_are_found_after_every_form_of_their_label` | 5 z 6 | bez dopisków etykiety; bez nawiasu | pada 3; 2 |
| `test_the_settings_of_a_request_pass_as_they_came` | 1 | pusta lista ustawień | pada |
| `test_what_only_looks_like_a_credential_under_a_quoted_key_stays` | 8 | bez `_NO_CREDENTIAL` | pada 2 |
| `test_other_numbers_stay_numbers` | 1 | każda liczba czytana jak tekst | pada |
| `test_a_value_that_is_no_credential_stays_under_a_credential_s_key` | 1 | każda wartość pod kluczem to sekret | pada |

Zapis `GPS: ` przechodzi przy obu mutacjach etykiety: pilnuje zwykłego zapisu, a nie zmienionego kawałka wzorca.

## 4. Nowe pozycje i naprawy

| Pozycja | Commit | Test | `main` | Po R11 | HEAD |
|---|---|---|---|---|---|
| A126 nagłówek DOCX z innym typem treści | `9b06c8e` | `test_a_docx_whose_header_is_not_marked_...`, `..._content_types_in_capitals_...` | pada 3/3 | pada 3/3 | przechodzi |
| A127 XLSX Strict | `c6f3620` | `test_a_strict_workbook_is_refused_...` | pada | pada | przechodzi |
| A128 nieznane pola głębiej | `33da437` | `test_an_unknown_field_inside_a_known_one_...` (trzy API), `test_a_field_beside_a_text_...` | pada 22/22 | pada 22/22 | przechodzi |
| A129 inny zapis klucza | `f7250d1`, `458415c` | `..._however_the_key_is_written`, `test_a_date_or_a_quote_in_a_password_...`, `test_a_password_over_several_lines_...` | pada 17/17 | pada 16/17 | przechodzi |
| A130 telefon w innym zapisie | `fb65a21` | `test_a_phone_hidden_in_any_spelling_...`, `test_a_landline_...` | pada 4/4 | pada 3/4 | przechodzi |
| A131 dłuższy klucz, poziom niżej, `19850312` | `712e252` | `test_a_value_is_read_under_a_longer_key_...`, `test_eight_digits_...` | pada 13/13 | pada 13/13 | przechodzi |
| A132 telefon przed walutą | `f8863cb` | `test_a_phone_in_the_column_before_a_currency_...` | przechodzi 6/6 | pada 5/6 | przechodzi |
| A133 hasło domyślne przy odczycie środowiska | `c986c10` | `..._falls_back_on_is_masked` | pada 4/4 | pada 4/4 | przechodzi |

- Test A132 przechodzi na `main`, bo to regres z R11. Właściwym porównaniem jest dla niego kolumna „Po R11”.
- Nadmiaru pilnują `test_ids_names_and_the_provider_s_signatures_...` i `test_what_only_mentions_a_password_stays`. Na
  starym kodzie przechodzą. Mutacje (`extra_content` i `exclude_tools` poza listą, bez wyjątku dla „hasla”) je psują.
- `test_a_quoted_key_before_a_long_run_is_read_in_linear_time` pilnuje czasu nowych wzorców; też przechodzi wszędzie.
- Pierwsza wersja poprawki A132 przepuszczała kwotę z groszami, „123 456 789,50 zł”. Cofnąłem to przed commitem: w CSV
  `Jan,601234567,50 zł` tak samo wygląda telefon i cena.

## 5. Pomiary

| Pomiar | R08/R09 | R11 | HEAD |
|---|---|---|---|
| `ruff check .`, `ruff format --check .`, `mypy polanon` | czysto | czysto | czysto, 62 pliki |
| `pytest` | 3903, 1 pominięty | 4074, 1 pominięty | 4156, 1 pominięty (brak `tesseract`) |
| Pokrycie | 98% | 98% (7814 instrukcji, 122 pominięte) | 98% (7905 instrukcji, 121 pominiętych) |
| `run.py --ner` | 188 ze 190, 6 nadmiarowych | tyle samo | tyle samo |
| `run.py` | 177 ze 190, 0 nadmiarowych | tyle samo | tyle samo |
| `run_agent.py --ner` | 2 z 284 jawne, 6 na darmo | tyle samo | tyle samo |
| `run_agent.py` | 28 z 284 jawne, 0 na darmo | tyle samo | tyle samo |
| `wydajnosc ciagi`, wejścia ponad 0,3 s przy 8 KB | 34 | 3 (nowy skan) | 2 znane (`Ż A'A'...` 1,4 s, `driving licence kat. AAA` 0,31 s) |

Wyjście czterech benchmarków porównano poleceniem `cmp` z wyjściem uruchomionym na `main`: identyczne. Lista wejść
`ciagi` pochodzi z wzorców R09; nowe wzorce sprawdza osobno 450 par etykieta i wypełnienie, wszystkie poniżej 0,5 s.

Czas, same reguły, mediana, trzy wersje na zmianę, dwa przebiegi:

| Tekst | `main` | Po R11 | HEAD |
|---|---|---|---|
| czat, 1 KB | 8,1-8,5 ms | 8,2-8,4 ms | 8,0-8,5 ms |
| umowa, 50 KB | 331-338 ms | 329-338 ms | 330-331 ms |
| CV z załącznikiem, 200 KB | 1279-1281 ms | 1284-1289 ms | 1288-1291 ms |
| JSON, 400 rekordów z hasłem i telefonem | 199-200 ms | 215-221 ms | 214-217 ms |
| bramka, 60 wiadomości | 138 ms | 133 ms | 134-139 ms |

JSON z hasłami jest o ok. 8% wolniejszy niż na `main`, bo 400 haseł jest teraz znajdowanych.

## 6. Co okazało się nieprawdą

- **„A71, A40, A09, A61, A59 naprawione”** (R10): tylko dla sprawdzonych zapisów.
- **„Każde inne pole wywołania jest maskowane jak dane”** (README, CHANGELOG): po R10 dotyczyło tylko pierwszego
  poziomu żądania i wiadomości. Schemat w `response_format`, pole obok tekstu w bloku, w wywołaniu narzędzia,
  w elemencie Responses API i w `output_config` wychodziły jawnie. Teraz zdanie się zgadza, a README wymienia wyjątek.
- **„Testy A22 pilnują, żeby niczego nie ubyło”** (R11): nie było wśród nich tabeli z walutą w następnej kolumnie.
- **`credential_kind` czyta klucze niezależnie od wielkości liter** (R10): `HASŁO` dzielił na „hasł” i „o”, a „kod
  dostępu” nie działał wcale, bo z polskich znaków zdejmowano tylko kreskę z „ł”.
- **Granica A09 z R10** („hasło z oboma rodzajami cudzysłowów może zostać zamaskowane w części”) już nie obowiązuje.
- **Bramka mogła popsuć podpis dostawcy**: `extra_content` w wiadomości (podpis myśli w API zgodnym z OpenAI) było od R10
  maskowane jak dane. Teraz przechodzi bez zmian, a ostatnia kontrola nadal je czyta.
- Dwa moje przypuszczenia też się nie potwierdziły: `enabled_entities("PERSON\nPESEL")` nie wyłącza maskowania po cichu,
  tylko zgłasza błąd, a para `["password", "..."]` nie jest kluczem i nie należy do A09.

## 7. Co zostaje i czego nie sprawdzono

**Otwarte:**

- **A134:** `guided_regex`, `guided_grammar` i `pattern` w schemacie idą jawnie. Token mógłby zepsuć wzorzec. Wartość
  znaną z rozmowy zatrzymuje ostatnia kontrola (jest test), nieznanej nie widzi nikt. README teraz o tym ostrzega.
- **A72:** akapit DOCX w obcej przestrzeni nazw wewnątrz zwykłej części. Word go nie pokaże, ale zostaje w kopii.
- **A42 i A43** nietknięte: znane pole Responses API w innym kształcie i `--pass-unsupported`.
- Telefon tuż przed walutą, po jednej spacji i bez żadnej etykiety („Jan 601234567 PLN”), dalej jest kwotą.

**Nie sprawdzono:**

- Pliku Strict zapisanego przez prawdziwego Worda lub Excela; badane pliki to zwykłe pliki ze zmienioną przestrzenią nazw.
- Prawdziwych dostawców (Anthropic, OpenAI, Gemini, vLLM): kształt pól znam z dokumentacji, a testy idą przez
  `httpx.MockTransport`.
- Zbiorów zewnętrznych (`run_external.py`), bo wymagają pobrania danych.
- OCR (brak `tesseract`), Windows oraz Pythona 3.11 i 3.13.
- Bramki z modelem spaCy szerzej niż na trzech typowych żądaniach z ustawieniami; żadne ustawienie się nie zmieniło.
- Szczytu pamięci: nie mierzono go ponownie.
