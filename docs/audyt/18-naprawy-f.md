# R18 - naprawy partii F: wykrywanie danych w polach, po etykietach i w odmianie

Gałąź `audyt/0.5.2`, Python 3.12, `pl_core_news_md`. „Przed” to `fafc967`, „po” to `6875cfa`, „stary kod” to `main`
(`014bdbc`) w osobnym worktree z nowym plikiem testów skopiowanym obok. Dane zmyślone, bez sieci.
`proby` oznacza `.venv312/bin/python benchmarks/proby_audytu.py` (reguły i spaCy).

## 1. Co zrobiono

Wspólna przyczyna A12 i A13: reguły szukały etykiety tuż przed wartością, a w danych nazwa pola stoi gdzie indziej.
Doszedł jeden czytnik pól: `guards/_tables.py` znajduje, która nazwa nazywa którą wartość (JSON, `k=w`, wiersz tabeli,
kolumna CSV), a `guards/_fields.py` mówi, co nazwa znaczy. Korzystają z niego strażnicy i `turn.py`.

| Znalezisko | Commit | Dowód: przed -> po | Test w `tests/test_fields_and_labels.py` |
|---|---|---|---|
| A12 etykieta w danych | `dcdf0b3`, `6875cfa` | `macierze`: 72 -> 1 z 120; `tura`: jawne pola 7/6/6 -> 0/0/0 z 10 | `test_a12_a_value_is_read_...`, `..._a_turn_reads_...`, `..._a_column_of_a_csv_...` |
| A13 nazwisko w polu | `813ce88`, `6875cfa` | JSON 18 i 23 -> 0, CSV 16 -> 0, kod 23 -> 0, formularz 9 -> 0, tabela 6 -> 0 z 24 | `test_a13_a_surname_in_its_own_field_is_masked` |
| A10 data urodzenia | `dcdf0b3` | `proby`: 14 jawnych -> 0 | `test_a10_a_birth_date_is_masked_...` |
| A16 adres | `dcdf0b3` | `proby`: 4 jawne i 4 w części -> 0 | `test_a16_an_address_is_masked_with_its_number` |
| A11 dowód, paszport | `dcdf0b3` | `proby`: 6 jawnych -> 0 | `test_a11_a_document_number_...` |
| A143 nagłówek daty | `dcdf0b3` | `weryfikacja2 A75`: 8 jawnych -> 0 | `test_a143_every_date_under_the_heading_is_masked` |
| A17 odmiana | `813ce88` | samo nazwisko: 8 -> 0 z 144 | `test_a17_a_surname_is_masked_in_the_cases_...` |
| A18 wersaliki | `813ce88` | 81 -> 5 z 144 | `test_a18_a_surname_in_capitals_...` |
| A14 separatory | `dcdf0b3` | 52 -> 0 z 91; telefony bez etykiety: 3 -> 0 | `test_a14_a_labelled_number_...`, `..._a_phone_grouped_...` |
| A15 sklejenia | `dcdf0b3` | 10 -> 1 z 143 | `test_a15_...` |
| A21 klucze i hasła | `036f89e` | `proby`: 9 jawnych -> 0 | `test_a21_a_key_or_a_password_is_masked` |

Liczby „przed” są z tej rundy; A12 miało w R02 73, a A15 9, bo kod zmienił się w R10-R16.

## 2. Testy dowodowe `[odtworzone]`

Ten sam plik, 283 przypadki: na `main` **201 failed, 82 passed**, na nowym kodzie **283 passed**. Każde z jedenastu
znalezisk ma przypadki czerwone na `main`. Zielone na `main` są głównie kontrprzykłady: teksty, które mają zostać.
Każdy z trzech pierwszych commitów sprawdzony osobno (testy strażników, ruff, mypy); czwarty przeszedł całą bramkę.

Zmienił się jeden stary test: `test_a_field_label_a_first_name_or_a_town_in_the_next_cell_stays_apart` oczekiwał, że w
„Imię: Jan⏎Nazwisko: Kowalski” strażnik nazwisk widzi tylko „Jan”. To było A13.

## 3. Pomiary `[odtworzone]`

| Pomiar | Przed | Po |
|---|---|---|
| `proby`: przeciek / część / nadmiar / dobrze | 43 / 10 / 21 / 42 | 3 / 3 / 21 / 89 |
| `run.py --ner` | 188 z 190, 6 nadmiarowych | bez zmian, wyjście identyczne |
| `run_agent.py --ner` | 2 z 284 jawne, 6 na darmo | bez zmian, wyjście identyczne |
| `weryfikacja_audytu.py`, `bramka_audytu.py` | - | te same wyniki (A22, A129, A132, A133 bez regresu) |
| `weryfikacja2_audytu.py`: wyniki inne niż ok | 50 z 153 | 40 z 153, żaden gorszy |
| `niezmienniki_audytu.py`: losowe, wątki, próby, formy, pamięć | - | te same klasy wyników |

Z sześciu pozostałych prób (przeciek i część) trzy przecieki i jedna część to A19 i A20, poza tą rundą; reszta to A155 i
nazwisko małą literą (`szczepan zolw`).

Osobna lista ok. 80 zdań, które mają zostać czytelne, przed i po: doszły dwie maski miast pod nagłówkiem „Miasto”
(zamierzone) i adres IP z przyklejoną literą (A15).

## 4. Koszt `[odtworzone]`

Sami strażnicy bez modelu, najlepszy z trzech przebiegów: próbki 32 KB 205 -> 251 ms, JSON 91 KB 625 -> 718 ms, CSV 65 KB
329 -> 690 ms (A159). Całe maskowanie 100 tys. znaków: 1192 -> 1343 ms. Nowe wzorce sprawdzono na długich ciągach spacji i
powtórzeń; dwa cofały się kwadratowo i zostały poprawione, pilnuje tego `test_names_of_fields_are_read_in_linear_time`.

## 5. Świadome granice

- Nazwa pola bez wartości o właściwym kształcie nic nie maskuje: `"city": "string"`, `last_name = Column(...)`.
- Hasło w komórce tabeli musi mieć cyfrę lub symbol, bo „Hasło” to też kolumna słownika.
- Numer w luźnych grupach wymaga etykiety i poprawnej sumy; telefon etykiety i grup 3-3-3.
- Numer domu pod osobnym kluczem (`"nr_domu": "5"`) zostaje: zamaskowany, zabrałby każdą „5” w rozmowie.
- W wersalikach mianownik na -a, -y, -ł (SROKA, CICHY, KOZIOŁ) zostaje jawny: „ANNA PROSI” wygląda tak samo.
- W zdaniu wersalikami rzeczownik spoza listy może zostać wzięty za nazwisko. To koszt A18, niezmierzony na dużym zbiorze.

## 6. Otwarte

Nowe: A155 (komórka bez nagłówka), A156 (data przed „urodził się”), A157 (znacznik XML), A158 („Miasto Radom”), A159 (koszt
CSV). Częściowo domknięte: A18, A144 (tylko XLSX), A152 (tylko formuła).
Nie sprawdzano: zbiorów zewnętrznych (`run_external.py`), modelu FastPDN, Pythona 3.11 i 3.13.
