# R75 - ulepszenia VI: jakość wykrywania, nowe typy danych i nowe zbiory

Gałąź `audyt/0.5.2`, Python 3.12.14, spaCy 3.8.21, `pl_core_news_md`, Ryzen 5 4500U. „Przed” to `aaa3874`, `main` to `v0.5.2`. Dane zmyślone, bez sieci.
Liczby `[odtworzone]`, o ile nie zaznaczono inaczej. Testy: `tests/test_detection_r75.py`, progi zbiorów w `tests/test_benchmark.py`.

**Najkrócej:** na nowym zbiorze obcego autora (278 wartości w listach, czatach i raportach) reguły zamrożone przed jego otwarciem ukryły w całości
193 wartości wobec 179 przed rundą i 119 w `main`; ze spaCy 213, 205 i 156. **To jest miara skuteczności tej rundy: +5 punktów procentowych bez modelu i +3 ze spaCy.**
Po przeczytaniu braków jest 237 i 250, ale to już tylko próg regresji.

**Do wiadomości właściciela:**

- Jest nowy typ `BUSINESS_DOCUMENT` (`<DOKUMENT_HANDLOWY_1>`) na numery faktur, zamówień, WZ i ofert, **domyślnie wyłączony**. Bez włączenia nic się nie zmienia.
- Miejscowość po „mieszka w ...” jest teraz ukrywana także bez spaCy.
- Pojedynczy nowy tekst jest maskowany na samych regułach wolniej o 3-10% (rozdział 4).

## 1. Zbiory: przed i po

Ukryte w całości / w części / nadmiarowe maski.

| Zbiór | Wartości | Reguły: przed | po | Ze spaCy: przed | po |
|---|---|---|---|---|---|
| `documents_blind` | 257 | 224 / 6 / 1 | **250 / 3 / 1** | 241 / 6 / 18 | **252 / 3 / 18** |
| `numbers_other` | 256 | 217 / 4 / 1 | **224 / 4 / 1** | 231 / 7 / 23 | **234 / 6 / 23** |
| `papers_blind` | 172 | 134 / 0 / 1 | **153 / 0 / 0** | 162 / 1 / 16 | **169 / 0 / 15** |
| `paperwork_blind` | 322 | 322 / 0 / 11 | 322 / 0 / **13** | 322 / 0 / 44 | 322 / 0 / **46** |
| `slepa_r60` (R60) | 207 | 155 / 2 / 3 | **161 / 2 / 3** | 174 / 4 / 8 | **175 / 4 / 8** |
| `slepa_r70` (R70) | 481 | 313 / 21 / 8 | **352 / 20 / 8** | 359 / 45 / 37 | **386 / 39 / 37** |
| 22 pozostałe zbiory | - | bez zmian | bez zmian | bez zmian | dwa mają po jednej nadmiarowej masce mniej |

Dwie nowe nadmiarowe maski w `paperwork_blind` to prawdziwe imiona z powitań („Hi Tom,”, „Beste Femke,”), których autor zbioru nie wypisał.
Braki wszystkich tych zbiorów przeczytałem przed pisaniem reguł, więc żaden z nich, także `slepa_r70`, nie jest już miarą skuteczności.

| `run_agent.py`, 317 wystąpień | Przed | Po |
|---|---|---|
| wycieki, same reguły | 28 | **18** („Gdyni” w „mieszka w Gdyni”) |
| wycieki, ze spaCy | 2 | 2 |
| zbędne użycia, reguły / spaCy | 0 / 7 | 0 / 7 |

## 2. Nowe przypadki w `benchmarks/gold/`

| Zbiór | Autor | Wartości | `main` | Przed | Reguły zamrożone | Dziś |
|---|---|---|---|---|---|---|
| `letters` | ja, razem z regułami | 114 | 34 | 56 | 114 | 114 |
| | ze spaCy | | 55 | 72 | 114 | 114 |
| **`letters_blind`** | osobny model, nie widział repozytorium | 278 | 119 | 179 | **193** | 237 |
| | ze spaCy | | 156 | 205 | **213** | 250 |
| `letters_plain`, nadmiar | po jednym tekście każdego autora | 0 | 5 | 6 | 4 | 4 |
| | ze spaCy | | 37 | 33 | 31 | 31 |
| `trade`, typ włączony | ja | 26 | 0 | 0 | 26 | 26 |
| **`trade_blind`**, typ włączony | osobny model | 35 | 0 | 0 | **30** | 34 |

Zamrożenie: suma SHA-256 reguł (`b0ba681e...`) policzona przed otwarciem zbioru. 100% w `letters` i `trade` nic nie mówi o innych tekstach.

## 3. Co doszło

| Pozycja | Kryterium odbioru | Stan |
|---|---|---|
| A263 kod bez spacji po czeskiej ulicy, „ulica \| kod miasto”, „ulica - kod - miasto” | `test_an_address_as_people_give_it_is_masked` | naprawione |
| A264 „des Reisepasses ...”, włoska karta, „driving licence (no. ...)”, NINO, numery ubezpieczenia DE, ES, CZ i IE | `test_a_number_named_in_a_sentence_is_masked_whole` | w części |
| A265 „RDF/618204/26/357”, „miejsc.”, „Fundacji ...” | te same testy i `test_a_firm_in_a_sentence_...` | w części |
| A369 numery faktur i zamówień | `test_a_number_of_trade_stays_until_it_is_asked_for` | naprawione, typ do włączenia |
| A370 tablica małymi literami, „legitka”, numery w nawiasach | `test_a_plate_beside_a_make_...` | naprawione |
| A371 „nr KW”, koncesja, CEIDG | jak A264 | w części |
| A372 „na lipowej dwanaście”, „twenty-two Hollowbrook Road”, miasto po „w” | jak A263 | w części |
| A373 „auto TAK 12345” | `test_what_only_stands_beside_a_car_is_no_plate` | w części |
| A374, A419 firma sama po „Kontrahent:” i w środku zdania przed NIP-em | `test_a_firm_in_a_sentence_...` | naprawione |
| A375 „Faktura č. 250100417” | `test_a_number_that_names_nobody_stays` | naprawione |
| A464, A465, A466, A468 (trzy pierwsze wagi B) | zbiór `letters` i testy wyżej | naprawione |
| podpisy pod listem, „/-/”, nad stanowiskiem, powitania | `test_who_signs_and_whom_a_letter_greets_is_masked` | nowe |
| A476 „Pass Nr. C7VHT3K29” jawne przez zbyt wąskie pierwsze spojrzenie | `test_a_passport_is_found_after_the_german_word_alone` | naprawione |

Każda grupa testów ma obok teksty, które mają zostać: urzędy i „Dear All,” w podpisach, „Mieszka w Polsce”, „Adres strony: Windows 11”, kwoty, daty, sztuki, normy.
Na 41 173 napisach z testów, dokumentacji i zbiorów repozytorium zmieniło się ok. 90 wyników; przejrzałem je i usunąłem błędne `[policzone]`.

## 4. Czas i pamięć

Dwa procesy, stary i nowy kod, na przemian, mediana z 7 rund, same reguły.

| Tekst | Przed | Pierwsza wersja reguł | Po | Zmiana |
|---|---|---|---|---|
| czat | 6,3 ms | 8,2 ms | 6,9 ms | +10% |
| e-mail | 23,7 ms | 31,5 ms | 24,8 ms | +4% |
| umowa | 225 ms | 304 ms | 234 ms | +4% |
| 500 PESEL | 52,1 ms | 56,4 ms | 53,8 ms | +3% |
| 500 / 2000 nazwisk | 57,3 / 270 ms | 63,6 / 285 ms | 56,1 / 254 ms | -2% / -6% |
| proza bez danych | 131 ms | 193 ms | 141 ms | +8% |
| tabela CSV | 419 ms | 508 ms | 449 ms | +7% |

Szczyt pamięci bez zmian (różnice do 0,06 MiB). **Czas trochę się pogorszył i to jest świadoma cena** ok. 40 nowych rodzajów zapisu; pierwsza wersja kosztowała 30-47%.
Większość odzyskała `near` (A477): wzorzec, który zawiera znane słowo, jest próbowany tylko przy tym słowie, także w starych regułach.
Wynik jest ten sam co przy czytaniu całego tekstu: test porównuje oba sposoby dla każdej reguły, a próba na ok. 90 tys. tekstów nie dała żadnej różnicy.
`progi_wydajnosci.py`: 16 z 16 pozycji w progach, kod 0, wzorców nie podnosiłem. „Proza bez danych” ma 6,36 przy progu 6,41, więc zapas jest tam już zużyty (przed rundą 6,2).

## 5. Co zostaje

- **A427, waga B:** numery „klient: 77310-452” i „Nr karty: 771034” w linii bez cudzysłowu nadal jawne; nazwiska w takich liniach są już ukryte.
- **A478, A479 (nowe):** pseudonimy w czacie, nazwiska bez etykiety, numer pod nagłówkiem „Dokument”.
- **A264, A265, A371, A372, A467:** resztki opisane w [ZNALEZISKA.md](ZNALEZISKA.md).
- **Odrzucone:** „w likwidacji” po nazwie firmy (dwa tokeny dla jednej firmy) i „Water Mill, Oak Road” (zwykły adres brytyjski).
- **Potrzebna nowa ślepa próba.** Wszystkie dotychczasowe są już przeczytane.
- Nie sprawdziłem: Pythona 3.11 i 3.13, zbiorów zewnętrznych, `compare_presidio.py`, pełnej próby mutantów z R08.

## 6. Poprzeczka

`PO_KOLEI=1 bash docs/audyt/poprzeczka.sh .venv312` `[odtworzone]`: sześć torów testów, `ruff check`, `ruff format --check`, `mypy` i pokrycie z kodem 0. 9524 testy przeszły,
1 pominięty (brak tesseracta z polskimi danymi), pokrycie 99%. Haki za pierwszym razem dały kod 1, bo dopisały znak końca linii w trzech nowych plikach JSON; powtórzone dają 0.
Po torach zmieniły się tylko te pliki, `CHANGELOG.md` i raport, więc powtórzyłem testy dokumentacji i benchmarku (135 przeszło).

Trzy starsze testy dostały inne zdanie albo oczekiwanie, bo „mieszka w Kurowie” i „mieszka w Gdyni” są teraz ukrywane; warunek, że nazwisko nie maskuje miasta, jest w nich ten sam.
Próg nadmiaru w `paperwork_blind` wzrósł z 11 do 13 (dwa prawdziwe imiona z rozdziału 1), a progi trzech starych zbiorów są podniesione.
