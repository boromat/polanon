# R70 - weryfikacja XIII (niezależna): ulepszenia z R64-R69

Stan na 27 grudnia 2026, gałąź `audyt/0.5.2`, Python 3.12.14, `pl_core_news_md`, dane zmyślone, bez sieci. „Przed” to `ad6e305` (koniec R89, przed R64), „teraz” `601d1e2` (koniec R69), `main` to `014bdbc` (= v0.5.2).
Każdy stan mierzony tymi samymi, dzisiejszymi zbiorami i skryptami, z osobnego drzewa roboczego. Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## Wynik

- **Ulepszenia z R64-R69 działają, a ich główne liczby się powtarzają.** Żaden pomiar jakości nie spadł.
- **Nowa ślepa próba, której autor nie widział reguł: 313 z 481 danych ukrytych w całości na regułach (65%) i 359 ze spaCy (75%).** Przed R64 było 269 i 324, na `main` 207 i 271. Nadmiar wobec stanu przed R64 bez zmian.
- **Test do A434 był pusty:** przechodził także na kodzie sprzed naprawy. Sama naprawa działa. Cztery inne warunki z R64-R65 też nie miały testu. Wszystkie mają go teraz.
- **Ślepa próba pokazała trzy zwykłe zapisy, które wychodzą jawnie** (A464-A466, waga B). Nie naprawiałem ich: są też na `main`, a reguła wymaga pomiaru nadmiaru.
- Otwartych A: żadnej znanej. Otwartych B: osiem. Otwartych C: 76.

## 1. Ulepszenie, kryterium, wynik

| Pozycja | Kryterium | Runda podała | Wynik niezależny |
|---|---|---|---|
| A430 indeks znanych wartości | ten sam wynik na 1500 losowych rozmowach z 1-700 wartościami, zapisanymi na 22 zepsute sposoby | identyczne | **identyczne**: tekst, mapowanie, zakresy i `leaked_tokens` |
| | wartości, które pełne szukanie znajduje, a indeks pomija | 0 | **0 z 269 822** |
| | 60 zdań przy 400 / 1600 osobach | 1,48 -> 0,74 / 4,30 -> 1,30 ms na zdanie | 1,62 -> 0,75 / 6,19 -> **1,24 ms** |
| | `leaked_tokens` przy 400 / 1600 osobach | 0,96 -> 0,41 / 4,19 -> 1,40 ms | 1,18 -> 0,38 / 5,91 -> **1,30 ms** |
| A431-A433 | czas, część 4 | -10% do -23% | potwierdzone razem z R65 |
| | 1033 akapity z próbek i dokumentacji: znak maskowany przed, jawny teraz | 0 | **0**; w 44 ukryto więcej (R65) |
| A434 | „biuro@firma.pl” nad „NIP 5250007738” | naprawione | działa; **test tego nie sprawdzał** (A462) |
| A435 | zbiory z `run.py`, część 2 | 63 -> 196, 259 -> 322 | te same liczby |
| | nowe warianty z tej rundy, 105 prób | - | inne niż ok: `main` 62, przed 54, **teraz 1** (A467) |
| A443, A444 | kod 2 i nazwa opcji, 5 nowych wywołań | naprawione | 5 z 5 |
| Przykład z R66 | uruchomiony | wynik w raporcie | ten sam wynik |
| A449-A452 | usterka w `skipped.py`, `ci.yml`, `release.yml` | testy łapią | 5 z 5 złapanych |
| A414, A454-A456 | `enabled` i `allowlist` po zapisie potoku, `cache_texts=0` i `None`, `restore` i raport ustępów | działa | działa |
| A459 | apostrof przed numerem pliku, zakres i pojedynczy arkusz | naprawione | działa; w Excelu nie sprawdzono |
| R69 | testy / pokrycie | 9313 / 99% | **9313** / 99%, 45 instrukcji bez testu z 12 370 |

## 2. Wykrywanie

Zamaskowane w całości / zbędne maski. `run.py` na `main` kończy się błędem na zbiorach z typami, których 0.5.2 nie ma.

| Zbiór | Reguły: `main` | przed | teraz | spaCy: `main` | przed | teraz |
|---|---|---|---|---|---|---|
| **`slepa_r70`, z 481, nowa ślepa** | 207 / 11 | 269 / 8 | **313 / 8** | 271 / 42 | 324 / 37 | **359 / 37** |
| `slepa_r60`, z 207 | 44 / 3 | 154 / 3 | 155 / 3 | 72 / 9 | 174 / 8 | 174 / 8 |
| `run.py`, ze 190 | 177 / 0 | 182 / 0 | 182 / 0 | 188 / 6 | 189 / 6 | 189 / 6 |
| `documents_blind`, z 257 | błąd typu | 216 / 1 | **224 / 1** | błąd typu | 235 / 18 | **241 / 18** |
| `numbers_other`, z 256 | błąd typu | 216 / 1 | 217 / 1 | błąd typu | 230 / 23 | 231 / 23 |
| `paperwork`, ze 196 | błąd typu | 63 / 0 | 196 / 0 | błąd typu | 89 / 20 | 196 / 21 |
| `paperwork_blind`, z 322 | błąd typu | 259 / 12 | 322 / 11 | błąd typu | 271 / 44 | 322 / 44 |
| `paperwork_plain`, bez danych | - / 3 (wg R65) | - / 4 | - / 5 | - | - / 32 | - / 33 |
| `run_agent.py`, jawne z 317 | 46 | 28 | 28 | 15 | 2 | 2 |

- Pozostałe 21 zbiorów `run.py` i `run_agent.py`: pliki wyniku identyczne przed i teraz, w obu trybach.
- Własna suma po wszystkich zbiorach, same reguły, czy wartość zostaje w tekście: 1050 z 2065 na `main`, 280 przed, **98 teraz**.
- Skrypty `weryfikacja3`-`12` na regułach: liczba odchyłek jak w R89, poza `weryfikacja5`, gdzie jest ich 26 zamiast 27.

### Nowa ślepa próba

`benchmarks/slepa_audytu.py --zbior slepa_r70 [--ner]`: 109 tekstów, 481 danych i 384 miejsca do zostawienia. Napisała je osobna sesja modelu, która dostała listę rodzajów danych i zakaz czytania plików. Zmierzyłem je przed przeczytaniem, a reguł potem nie zmieniałem.

| Rodzaj | Danych | Reguły: przed | teraz | spaCy: przed | teraz |
|---|---|---|---|---|---|
| firmy polskie | 69 | 53 | 53 | 61 | 61 |
| stopki | 102 | 61 | **76** | 72 | **83** |
| adresy obce | 52 | 15 | 20 | 23 | 27 |
| dokumenty obce | 37 | 19 | 21 | 25 | 27 |
| rejestry obce | 35 | 21 | 24 | 23 | 25 |
| pojazdy | 41 | 22 | 25 | 28 | 31 |
| urodzenie | 48 | 18 | **30** | 28 | **37** |
| tabele | 97 | 60 | 64 | 64 | 68 |

- Zysk z R65 na obcym tekście jest więc większy, niż pokazała jej własna ślepa próba: 9 punktów zamiast 4.
- **Adresy obce zostają najsłabsze: ze spaCy ukryte w całości 27 z 52.**
- Reszta braków to w części oznaczenia dyskusyjne, np. tytuł „Dr.” przy nazwisku albo „CEDEX” po mieście. Oznaczeń nie poprawiałem.
- Po pomiarze zamieniłem 30 numerów, które mogłyby do kogoś należeć (NIP, PESEL, KRS, konta, polskie komórki), na niemożliwe albo zwyczajowo przykładowe. Wynik się nie zmienił.
- **Od tej chwili to też tylko test regresji dla każdego, kto przeczyta braki.**

## 3. Mutanty

Ręcznie odwróciłem warunek albo zepsułem regułę dla 18 pozycji R64-R69, 69 mutantów, każdy na testach swojej pozycji: **60 złapanych, 9 ocalałych.**

| Ocalały | Ocena | Co zrobione |
|---|---|---|
| A434, `recognizers_pl.py` i `_streets_without_a_number.py` | przykład testu był maskowany dobrze także przed naprawą | test z czterema przykładami |
| A430, `_matching.py`, klucz „jak zapisano” | **ważny:** bez niego indeks gubiłby część haseł ze znakami `**` albo `%40`, w losowej próbie 147 z 269 822 trafień | test |
| A435, `_shortened_addresses.py`: lista `_NO_TOWN` | „28995 Downloads” stałoby się miastem | test |
| A435, tamże: `s/n` bez kodu pocztowego | ulica bez numeru jawna | test |
| A435, `company_pl.py`: „NIP” **i** numer w kolumnie | zbędne maski nazw | test |
| A454, `gateway/_build.py` | łapie `test_privacy.py`, którego nie było na mojej liście | nic |
| A430, próg krótkiego tekstu | zmienia tylko szybkość | nic |
| A445, „(default: 600)” w pomocy | test z R66 porównuje nazwy wartości, nie domyślne | nic, drobiazg |

- Nowe testy są w `tests/test_verification_r70.py`, 9 przypadków. Każdy pada na swoim mutancie.
- **Bez mutanta zostały:** A448 (haki przechodzą na wszystkich plikach), A457 (sam opis), A460 i przykład z R66.
- **Próby losowej nie dokończyłem.** W liniach zmienionych od R64 jest 127 miejsc. Limit czasu zlecenia pozwolił na 5: 4 złapane, ocalały zmienia tylko szybkość. Wyniku R69 dla ziarna 71 (6 z 54) nie sprawdziłem.

## 4. Czas i pamięć

Same reguły, czas procesora, trzy wersje na przemian w osobnych procesach, najlepszy z 2-5 rund:

| Tekst | `main` | Przed | Teraz | Zmiana od „przed” | Szczyt MB: `main` / przed / teraz |
|---|---|---|---|---|---|
| czat | 7,8 ms | 6,6 ms | 6,8 ms | +4%, w szumie | poniżej 0,1 |
| e-mail | 31,8 ms | 25,0 ms | 23,1 ms | -8% | 0,1 / 0,1 / 0,1 |
| umowa | 319 ms | 251 ms | 234 ms | -7% | 1,5 / 1,0 / 1,0 |
| 500 PESEL | 68,8 ms | 63,4 ms | 56,0 ms | -12% | 0,6 / 0,6 / 0,6 |
| 500 nazwisk | 231 ms | 173 ms | 146 ms | -16% | 0,8 / 0,8 / 0,8 |
| 2000 nazwisk | 967 ms | 743 ms | 630 ms | -15% | 3,4 / 3,4 / 3,6 |
| proza bez danych | 261 ms | 157 ms | 127 ms | -19% | 1,5 / 0,8 / 0,9 |
| tabela CSV, 3000 wierszy | 496 ms | 403 ms | 279 ms | -31% | 1,3 / 1,3 / 1,3 |
| 60 zdań przy 400 osobach | - | 97 ms | 45 ms | -54% | - / 1,1 / 0,9 |
| 60 zdań przy 1600 osobach | - | 371 ms | 75 ms | **-80%** | - / 4,4 / 3,5 |

- **To łączny skutek R64 i R65.** Kosztu samej R65 (A442, 1-8%) nie mierzyłem osobno.
- `progi_wydajnosci.py`: kod 0, same reguły 13 z 13 w progu, ze spaCy 7 z 7. Proza jest blisko obu progów (czas 6,17 z 6,41, pamięć 0,9 z 0,92 MB), więc następna reguła może je przekroczyć.
- `benchmarks/wydajnosciowe`, o którym mówi zlecenie, nie istnieje. Użyłem `progi_wydajnosci.py`, korpusów z `wydajnosc_audytu.py` i własnego sterownika.

## 5. Liczby z 08 i 09

Nic nie spadło: `run.py`, `run_agent.py`, pokrycie i progi czasu są równe zapisanym albo lepsze. Oba dokumenty dostały wpis „Stan po R70”.

## 6. Rozbieżności

| Runda | Co się nie zgadza |
|---|---|
| R65 | test naprawy A434 nie dowodził naprawy (A462) |
| R65 | zysk na obcym tekście jest większy, niż podała: +44 z 481 zamiast +11 z 322 |
| R65 | „po tej rundzie reguły są nadal szybsze niż przed R64”: prawda dla siedmiu z ośmiu tekstów, czat jest bez zmiany |
| R64 | przy 1600 osobach zysk jest 5-krotny, a nie 3,3; runda sama podała liczbę ostrożną |
| R66 | „test porównuje `--help` z tabelami” dotyczy nazw wartości, nie wartości domyślnych |
| R69 | 48 niepokrytych instrukcji to dziś 45: trzy usunięto już po jej pomiarze |

## 7. Nowe znaleziska

| ID | Waga | Co | Stan |
|---|---|---|---|
| A462 | C | test A434 przechodził bez naprawy | naprawione |
| A463 | C | cztery inne warunki z R64-R65 bez testu | naprawione |
| **A464** | B | tabela z obcym nagłówkiem: „P. IVA”, „NIF”, „CAP”, „C.P.”, „Comune”, „Población”; numery, kody i miasta jawne, także ze spaCy | otwarte |
| **A465** | B | „Geburtsdatum: 17. Oktober 1977” i „geboren am 17. Oktober 1977” jawne, choć „Geburtsdatum: 17.10.1977” maskowane; tak samo „nar. 14. 6. 1982”, „Syntynyt 3.4.1980” | otwarte |
| **A466** | B | „Ford Transit, rej. ZKO 47HE” jawne przy samych regułach; „nr rej.” działa | otwarte |
| A467 | C | numery bez zwykłej etykiety: „wpisana pod numerem 0009281947”, „Vergi No”, „karta kierowcy PL ...”, „J40/4417/2019” przed „CUI” | otwarte |
| A468 | C | „Ulica i numer: Zakopiańska Boczna 112c” jawne: ulica bez „ul.” pod nazwą pola | otwarte, rodzina A427 |

## 8. Poprzeczka

`PO_KOLEI=1 bash docs/audyt/poprzeczka.sh .venv312 KATALOG` dwa razy: na `601d1e2` i na końcu, na `eabce88` z nowymi testami. Oba razy **kod 0**.

| Krok | `601d1e2` | `eabce88` |
|---|---|---|
| haki pre-commit, `ruff check .`, `ruff format --check .`, `mypy polanon` | kod 0 | kod 0 |
| `pytest`, 6 torów po kolei | 9313 zaliczonych, 1 pominięty (`tesseract`) | **9322 zaliczone**, 0 porażek, 1 pominięty |
| Pokrycie | 99%, 45 z 12 370 bez testu | **99%**, 45 z 12 370 |

`pytest -q` nie szedł osobno: skrypt uruchamia te same testy w torach, z pokryciem. Po drugim przebiegu zmieniły się tylko pliki w `docs/audyt`; na nich powtórzyłem haki.

## 9. Czego nie sprawdziłem

- CI na GitHubie, Windows, ARM, Dockera, Worda i Excela, `tesseract`, FastPDN, dostawców i zbiorów zewnętrznych.
- Pythona 3.11 i 3.13, paczek z R67, porównania czasu ze spaCy przed i teraz (same progi przechodzą).
- Mutantów losowych z R69 i pokrycia razem z `docs` i Haystackiem (88 instrukcji według R69).
- 38 usterek z R68 w całości: odtworzyłem 12 własnych.
- Skryptów `proby`, `klucze`, `bramka`, `dokumenty`, `strumien`, `prywatnosc`, `niezmienniki`, `weryfikacja` i `weryfikacja2`.
