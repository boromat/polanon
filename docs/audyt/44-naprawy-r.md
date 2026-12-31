# R44 - naprawy partii R: otwarte pozycje C w wykrywaniu

Gałąź `audyt/0.5.2`, Python 3.12, `pl_core_news_md`. „Przed” to `29d1cdb`, „po” to `261584d`, `main` to `014bdbc` (= v0.5.2); każdy w osobnym worktree.
Dane zmyślone, bez sieci. Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## 1. Wynik

| Pozycja | Teraz | Commit |
|---|---|---|
| A27 eponimy, kraje, „Pan Młody”, „Zakład Pracy” | 6 z 8 prób; „Warszawa” i „ZUS” zostają świadomie | `de14dd3` |
| A25 zakresy, rozdziały, maski podsieci, wymiary | 7 z 7 na regułach, 6 z 7 ze spaCy | `a864d6e` |
| A26 SKU i EAN | naprawione, reszta w A303 | `a864d6e` |
| A24 cyfry w haszach | naprawione | `a864d6e` |
| A20 `%40`, `\xNN` | naprawione; encje domknęło już A288 | `7fc6461`, `b1000df`, `261584d` |
| A19 cyrylicka litera w IBAN-ie | naprawione, także nazwiska na samych regułach | `7fc6461` |
| A200 „Miasto Karlino” | naprawione dla miast z listy | `cf60075` |
| A202, A216 daty urodzenia | naprawione | `cf60075` |
| A03 obietnice o wątkach | jeden opis i test | `7789ba7` |

Nowe: **A302 (B, naprawione)** i A303 (C, otwarte), patrz część 4.

## 2. Pomiar wykrywania

| `proby_audytu.py` | Przed | Po |
|---|---|---|
| ze spaCy: jawne / w części / nadmiar | 2 / 2 / 21 | **0 / 1 / 6** |
| same reguły: jawne / w części / nadmiar | 4 / 2 / 17 | **0 / 1 / 3** |

| Pomiar | Przed | Po |
|---|---|---|
| `run.py` | 182 ze 190, 0 nadmiarowych | identycznie |
| `run.py --ner` | 189 ze 190, 6 nadmiarowych | identycznie |
| `run_agent.py`, `--ner` | wyjście wzorcowe | identycznie |
| losowe MD5 / SHA-1 / SHA-256 z maską (po 2000) | 6,8% / 8,6% / 13,7% | **0% / 0% / 0%** |
| losowe EAN-13 z maską: bez etykiety / z etykietą | 9,8% / 9,8% | **1,2% / 0,1%** |
| `weryfikacja4`, inne niż ok | 23 z 251 | **20** (A216) |
| `weryfikacja5`, inne niż ok | 45 ze 195 | **44** (EAN) |
| `weryfikacja2`, `3`, `6`, `komorki` | 2 / 0 / 25 / wyjście wzorcowe | bez zmian |
| `niezmienniki formy`, `proby`; `bramka ksztalty`, `pola`, `strumien`, `bledy`; `prywatnosc komunikaty`, `raport`, `polityka`, `pseudonimy`, `klucz` | wyjście wzorcowe | identycznie poza czasem i ścieżkami |
| `niezmienniki losowe`, 40 s | 6023 teksty, bez złamanych niezmienników | 5805 tekstów, bez złamanych |

`proby`, `run.py` i `run_agent.py` powtórzyłem na końcowym kodzie. Dwa ostatnie wiersze tabeli (`niezmienniki`, `bramka`, `prywatnosc`, `losowe`) są sprzed poprawek wydajności w `_view.py` (`b1000df`, `f9d9aae`, `261584d`); po nich te miejsca sprawdza tylko poprzeczka.

## 3. Dowód testów

- `tests/test_detection_r44.py`: na `main` **61 czerwonych** ze 136, które da się tam uruchomić; na gałęzi 141 zielonych. Pięć pozostałych woła nową funkcję `spells_out` albo mierzy czas nowego kodu. Zielone od początku to kontrprzykłady: dane, które nadal muszą być ukryte, i teksty, które mają zostać.
- `tests/test_ner_guard.py`: cztery teksty A27 ze spaCy i test trybu `paranoid`: 5 czerwonych na `main`, zielone na gałęzi. Pozostałe 5 to kontrprzykłady.
- **Mutacje nowych warunków: 19 z 19 zabitych.** Za pierwszym razem 16; trzy ocalałe (granica cyfry w numerze domu, rok dwucyfrowy przed „%”, cyfra zapisana jako `%30`) dostały testy w `31f42fc`.
- `mutanty_audytu.py --seed 44 --only _view _hashes`: przeżyło 20 z 90 (22%), licząc wobec 15 plików testów, a nie całości, więc to górna granica. Większość to przesunięte granice. Dwa znaczące (pierwszy hasz w tekście, `spells_out`) dostały testy w `f9bc786`.
- Zmieniony istniejący test: przykład miejsca „Polski” to teraz „Radomia”, bo kraj zostaje. Test pilnuje przymiotnika małą literą, a to się nie zmieniło.

Kontrprzykłady: IBAN niemiecki poprawny i z literówką po „konto”, telefon i NIP sklejone ze słowem, hasło będące haszem, hasło z `%40`, `\x40`, encją i `\u0040`, „30-001 os. Kolorowe 5”, `255.255.255.7`, 13-cyfrowa karta od 4, „dr Młody”, „Tomasz Niemiec”.

### A03: opis i test

| Miejsce | Było | Jest |
|---|---|---|
| docstring `Anonymizer` | „threads and coroutines can share it” | to samo, „the language model included”, oszczędza pamięć, nie czas |
| `README.md`, `README.pl.md` | model „is not shared safely between threads” | wątki mogą go dzielić, ale Python wykonuje naraz jeden |
| `gateway/app.py`, `gateway/workers.py` | jak README | jak README |

Test: `test_a03_eight_threads_share_one_anonymizer`, 8 wątków, `cache_texts=0`, 168 maskowań. `niezmienniki watki --ner`: 0 różnic z 200 w każdym z trzech przebiegów i w `asyncio`. **To nie jest dowód bezpieczeństwa spaCy**, tylko brak różnic w próbach.

## 4. Decyzje i ryzyka

- **Kraje zostają czytelne** (Polska, sąsiedzi i ok. 20 innych), gdy model bierze je za miejsce lub firmę. To zmiana granicy, więc jest w `THREAT_MODEL.md`. Formy będące nazwiskami (Niemiec, Czech, Włoch, Węgier) nadal są maskowane, `mode="paranoid"` maskuje wszystko.
- **„Warszawa jest stolicą Polski”** zostaje nadmiarem: miasto to dana, którą biblioteka chroni. **ZUS** zwalnia lista `WELL_KNOWN_NAMES`, której `proby` nie włączają.
- „Pan Młody” bez imienia i tytułu nie jest już maskowany, także gdy to nazwisko.
- Po „wersji”, „pkt” i „rozdziale” cztery liczby nie są adresem IP.
- **A302, znalezione przy A20:** hasło `Zima&#64;2026` obok `Zima@2026` dostawało wspólny token i drugie wracało w cudzej pisowni. A20 rozszerzyłoby to na `%40`. Teraz każda pisownia hasła ma własny token. Adresy e-mail zostają przy zasadzie z README: jeden token, wraca pierwsza pisownia.
- **A303, otwarte:** EAN od 4 bez etykiety, `::1`, „Pani Paczka” i lista miast. Uzupełnienie listy (ok. 150 nazw) pisałem **z pamięci**, trzeba je porównać z rejestrem.

## 5. Czas i pamięć

Same reguły, wersje na przemian, dwa ostatnie przebiegi na `261584d`:

| Korpus | Przed | Po |
|---|---|---|
| czat | 9 / 10 ms | 10 / 10 ms |
| e-mail | 36 / 38 ms | 39 / 39 ms |
| umowa | 366 / 369 ms | 363 / 360 ms |
| cv+zalacznik | 1410 / 1454 ms | 1465 / 1470 ms |
| 500 PESEL | 87 / 87 ms | 89 / 90 ms |
| 500 nazwisk | 222 / 224 ms | 224 / 225 ms |
| 2000 nazwisk | 947 / 949 ms | 955 / 940 ms |
| proza bez danych | 271 / 289 ms | 289 / 287 ms |

- **Zostaje mały koszt:** 500 PESEL i cv+zalacznik są o 1-4% wolniejsze w obu przebiegach. To cena nowych warunków; reszta mieści się w szumie.

- Pierwsza wersja kosztowała 3-5% na listach numerów i nazwisk, bo szukanie liter podobnych do łacińskich dwukrotnie wydłużało przegląd każdego tekstu. `b1000df` robi to tylko tam, gdzie taka litera jest.
- Ciąg ukośników rósł kwadratowo (64 KB: 27 s w teście). Poprawka w `f9d9aae` była niepełna i ten jeden commit ma czerwony test; domyka ją `261584d`.
- Szczyt pamięci (`wydajnosc pamiec`, same reguły) jest identyczny we wszystkich korpusach; RSS o 1 MB większy.
- `wydajnosc ciagi`: najwolniejszy wzorzec 0,57 s na 8 KB, przed 0,52 s; skład listy przy progu 0,3 s się waha, bo obie wersje szły naraz. `wydajnosc wzorce`: nowe wzorce do 0,22 s na 4 KB, a ten najwolniejszy (`_PRODUCT_LABEL`) czyta w użyciu 40 znaków.

## 6. Poprzeczka

`bash docs/audyt/poprzeczka.sh` na `f9bc786`, **kod 0**:

- pre-commit, `ruff check`, `ruff format --check` i `mypy polanon`: czyste;
- **7123 testy zielone**, 1 pominięty (brak tesseracta z polskimi danymi);
- pokrycie **98%**: 10 858 instrukcji, 117 niepokrytych (po R43: 10 720 i 116).

## 7. Czego nie sprawdziłem

- `mutanty_audytu.py` na całym kodzie: próba objęła tylko dwa zmienione moduły, więc procent z `08-jakosc.md` nie ma nowego odczytu.
- Czasu i pamięci ze spaCy; `bramka` w częściach `naglowki`, `sciezki`, `klucze`, `serwer`, `pamiec`; `prywatnosc czas`; `niezmienniki pamiec`, `wzrost` i `koszt`.
- CI na GitHubie, Pythona 3.11 i 3.13, Windows, `tesseract`, FastPDN, zbiorów zewnętrznych, prawdziwych dostawców.
- Nadmiaru na dużym zbiorze zwykłych tekstów (komunikaty `.mo` z R43).
