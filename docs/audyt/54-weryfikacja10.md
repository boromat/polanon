# R54 - weryfikacja X (niezależna): naprawy z R53

Stan na 26 grudnia 2026, gałąź `audyt/0.5.2`. „Przed” to `01fb2e4` (koniec R52), „po R53” `eb0e7b2`, „teraz” `7469e6d`, `main` to `014bdbc` (= v0.5.2).
Każdy stan w osobnym katalogu, wszystkie na dzisiejszych skryptach. Python 3.12.14, `pl_core_news_md`, dane zmyślone, bez sieci. Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## Wynik

- **Wszystkie naprawy R53 działają** w zapisach, które podała. Dwie były niepełne: numer klienta (A228) i numer brytyjski (A230, A352).
- **Nowe A, naprawione: A356.** Tabela w kopii DOCX nie była czytana pod nagłówkami, więc nazwiska, ulice i miasta z komórek wychodziły jawnie, także ze spaCy. Tak jest też w wydanej 0.5.2.
- **Trzy nowe B, naprawione:** A357, A358, A359. **Jedno nowe B otwarte:** A360.
- **Otwartych A: żadnej znanej. Otwartych B: pięć** (A236, A255, A260, A287, A360).
- Wykrywanie w zbiorach i na agencie bez zmian, czas i pamięć w normie, poprzeczka: kod 0.

## 1. Każda naprawa R53

Testy to `tests/test_detection_r53.py`: na `main` **41 z 63 czerwonych**, na gałęzi 63 zielone. Warianty to `benchmarks/weryfikacja9_audytu.py`: 114 nowych prób z oczekiwaniami zapisanymi przed uruchomieniem.

| Znalezisko | Test na `main` | Test na gałęzi | Nowe warianty: ok na `main` / po R53 / teraz, z ilu | Przykład nowego wariantu | Wynik |
|---|---|---|---|---|---|
| A228 klucz klienta i umowy | 20 z 30 pada | 30 zielonych | 7 / 42 / **50** z 52 | kolumna CSV w cudzysłowach, XLSX, Haystack, `INSERT` | działa; luki A358, A359; otwarte A360 |
| A229 adres bez cyfr | 10 z 18 pada | 18 zielonych | 5 / 15 / 15 z 20 | „Fifteen Elm Avenue, Flat 3”, „Rose Cottage, Main Street, Dingle, Co. Kerry” | działa; inne kraje i wersaliki jawne: A361 |
| A230 „NINO” | 6 z 10 pada | 10 zielonych | 1 / 6 / **12** z 13 | „My NINO is QQ654321C and I was born in Leeds” | działa; numer pod kluczem jawny: A357 |
| A352 „NINO number” | w testach A230 | zielony | 0 / 6 / **8** z 8 | „National Insurance No QQ654321C” | działa; „NI number”: A357 |
| A353 `address` | 3 z 3 pada | 3 zielone | 4 / 15 / **16** z 16 | `shipping_address`, `address_line1`, `UPDATE ... SET address =` | działa; tabela DOCX jawna: A356 |
| A231 numer powtórzony | 1 z 1 pada | zielony | 0 / 2 / 2 z 2 | raport w następnej wiadomości tury; numer przed swoją etykietą | potwierdzone, świadomie zostaje |
| A159 czas tabel | próg, część 4 | kod 0 | - / - / 3 z 3 | CSV z cudzysłowami, Markdown, tabulatory: wzrost liniowy | potwierdzone |

- W A228 jest też test 99 nazw pól. Osiemnaście wariantów to kontrprzykłady, w których nic nie powinno zniknąć: na `main` nietkniętych zostaje 16, po R53 i teraz 18.
- Na `main` test A231 pada, bo „Umowa nr 12/2024” nie jest tam w ogóle maskowana.
- Próby czasu A159 za pierwszym razem były źle napisane (błąd wywołania); wynik jest po poprawce.

## 2. Nowe znaleziska

Żadnego nie wprowadziła R53. Testy: `tests/test_audit_variants_r54.py`.

| ID | Waga | Co wychodziło jawnie | Stan |
|---|---|---|---|
| **A356** | **A** | DOCX, tabela „Nazwisko, Ulica, Miasto, Dowód, KRS, Nr klienta”: wszystkie te komórki; w XLSX i CSV ukryte | naprawione w `fa36052` |
| A357 | B | `{"nino": "QQ654321C"}`, kolumna `nino`, `nino=`, „NINO, QQ...”, „NI number:” | naprawione w `7469e6d` |
| A358 | B | `where customer_id = 88120034 and x = 1`, `==`, `!=`, `<>`, `customer_ids: [...]`, `X-Customer-Id:` | naprawione w `7469e6d` |
| A359 | B | pole JSON-u wewnątrz tekstu JSON: `"body": "{\"nazwisko\": \"Żółw\"}"` | naprawione w `7469e6d` |
| A360 | B | `{"customer": {"id": 88120034}}` | otwarte: najpierw pomiar zbędnych masek |
| A361 | C | adresy bez numeru z Niemiec, Francji i Polski, „The Old Rectory”, wersaliki, „NINO KOWALSKI” | otwarte |
| A362 | C | wiersz DOCX, w którego komórce jest druga tabela | otwarte |
| A363 | C | nic; próg „czytanie tabel” bywa przekraczany bez zmiany kodu, a R53 podniosła ten koszt z 17 do ok. 27 ms, czego nie podała | otwarte |

**A356 przed i po, ze spaCy:**

| Kopia DOCX | Wiersz |
|---|---|
| po R53 | `1 · <OSOBA_1> · Żółw · <DATA_URODZENIA_1> · Lipowa 5 · <MIEJSCE_2> · ABC 123456 · 0000123456 · 7741-B` |
| teraz | `1 · <OSOBA_1> · <OSOBA_1> · <DATA_URODZENIA_1> · <ADRES_1> · <MIEJSCE_1> · <DOWOD_1> · <KRS_1> · <NR_KLIENTA_1>` |

- **Przyczyna:** komórki trafiały do strażników jedna pod drugą, a nie w jednym wierszu. Teraz dzieli je tabulator, jak w XLSX.
- **Wyjątek:** jednowierszowa tabela z kilkoma akapitami w komórce, czyli dwie strony umowy obok siebie, jest czytana po staremu.
- **Kto używał 0.5.2 na plikach DOCX z tabelami, powinien zamaskować je ponownie.** Jest to w `CHANGELOG.md`.

**Skutki uboczne poprawek:** 52 918 napisów z testów, kodu i dokumentacji, same reguły: zmieniło się 20, wszystkie zgodnie z zamiarem, żadna dana nie przestała być maskowana. Dwadzieścia ręcznych usterek w poprawkach: 19 złapanych od razu, dwudziesta po zaostrzeniu testu; próba kontrolna zielona.

## 3. Skrypty audytu: jawne i nadmiarowe

| Skrypt | Przed | Po R53 | Teraz |
|---|---|---|---|
| `proby --bez-ner`: jawne / w części / nadmiar | 0 / 1 / 3 | 0 / 1 / 3 | 0 / 1 / 3 |
| `proby` ze spaCy | 0 / 1 / 6 | 0 / 1 / 6 | 0 / 1 / 6 |
| `komorki`, reguły i `--ner` | wzór | identyczne | identyczne |
| `niezmienniki proby`, `formy`, `watki`, także `--ner` | wzór | identyczne | identyczne |
| `niezmienniki losowe 54` | bez wyjątku | bez wyjątku | bez wyjątku |
| `bramka`: 7 części | wzór | identyczne | identyczne |
| `bramka serwer` | wzór | identyczne poza datą i pamięcią | nie uruchomiono |
| `dokumenty docx`, `xlsx`, `pdf`, `struktura`, `ocr`, `rag` | wzór | identyczne | identyczne |
| `dokumenty wrogie`, `prywatnosc klucz`, `pseudonimy`, `czas` | wzór | identyczne poza czasem, pamięcią i losowością | to samo |
| `prywatnosc komunikaty`, `raport`, `polityka` | wzór | identyczne | identyczne |
| `strumien`: 5 części | wzór | identyczne | identyczne |
| `weryfikacja`: jawne | 2 | 2 | 2 |
| `weryfikacja2 lekkie`: jawne, ze 146 | 2 | 2 | 2 |
| `weryfikacja3`: jawne, ze 139 | 0 | 0 | 0 |
| `weryfikacja4`: jawne / błąd, z 251 | 7 / 2 | 7 / 2 | 7 / 2 |
| `weryfikacja5`: jawne / nadmiar, ze 195 | 25 / 14 | 25 / 14 | **24** / 14 |
| `weryfikacja6`: jawne / nadmiar, ze 170 | 22 / 3 | 22 / 3 | 22 / 3 |
| `weryfikacja7`: jawne / nadmiar / błąd, z 273 | 14 / 2 / 4 | 14 / 2 / 4 | 14 / 2 / 4 |
| `weryfikacja8`: jawne / nadmiar / błąd, ze 142 | 4 / 0 / 3 | 4 / 0 / 3 | 4 / 0 / 3 |
| `weryfikacja9` (nowy), ze 111 bez prób czasu: inne niż ok | 81 | 25 | **8** |

- `dokumenty docx` nie zauważył A356, bo w każde miejsce wstawia PESEL, a ten jest rozpoznawany bez nagłówka.
- W pierwszym przebiegu `weryfikacja5` dwie próby czasu (`R30-czas`) przekroczyły limit, bo równolegle szły testy. W trzech powtórkach, w tym jednej na pustej maszynie: 0 z 20.

## 4. Wykrywanie, czas i pamięć

| Zbiór: zamaskowane / nadmiarowe | Reguły: przed | teraz | Ze spaCy: przed | teraz |
|---|---|---|---|---|
| `run.py`, 190 wartości | 182 / 0 | 182 / 0 | 189 / 6 | 189 / 6 |
| `run_agent.py`: jawne z 317 / zbędne z 353 i 398 | 28 / 0 | 28 / 0 | 2 / 7 | 2 / 7 |
| `keys`, 29 | 1 / 3 | **29** / 3 | 1 / 3 | **29** / 3 |
| `blind`, 56 | 55 / 1 | 55 / **0** | 56 / 3 | 56 / **2** |
| `identifiers`, `plain`, `documents*`, `numbers*`, `keys_plain` | wzór | identyczne pliki | wzór | identyczne pliki |

**Czas w ms.** Same reguły: lepsza z 2 serii na przemian na czterech stanach; ze spaCy jedna seria.

| Korpus | Reguły: `main` | przed | po R53 | teraz | Ze spaCy: po R53 | teraz |
|---|---|---|---|---|---|---|
| czat | 8 | 8 | 8 | 7 | 29 | 29 |
| email | 33 | 28 | 28 | 28 | 98 | 98 |
| umowa | 322 | 258 | 251 | 250 | 928 | 927 |
| cv+zalacznik | 1313 | 976 | 979 | 980 | 3761 | 3737 |
| 500 PESEL | 79 | 72 | 73 | 74 | 298 | 286 |
| 500 nazwisk | 233 | 203 | 204 | 202 | 446 | 444 |
| 2000 nazwisk | 975 | 864 | 861 | 859 | 1976 | 1970 |
| proza bez danych | 265 | 162 | 164 | 173 | 767 | 762 |

- **Pamięć** (`tracemalloc`): reguły na umowie 1,8 MB, na 500 nazwiskach 4,0 MB, po R53 i teraz tyle samo (`main` 1,6 i 3,8). Ze spaCy umowa 72,1 MB, bez zmian.
- **Tabele DOCX:** 2000 wierszy z dwuakapitową komórką 0,75 → 0,97 s. Dłużej, bo komórki są teraz czytane pod nagłówkami. Pierwsza wersja poprawki rosła kwadratowo (2,79 s) i została poprawiona przed commitem.
- **Bomby:** `weryfikacja2 ciezkie` 7 z 7 ok. `dokumenty bomby`: odmowy jak po R53; gęsty DOCX 8 MB XML czytany 5,6 s wobec 4,0 s, pamięć +391 wobec +387 MB. Przebiegi były przy różnym obciążeniu, więc różnica czasu jest orientacyjna.
- **A159:** `progi_wydajnosci.py` na kodzie sprzed R29 kończy się kodem 1 (tabela CSV 44,2 wobec wzorca 23,5), dziś tabela CSV daje 24,1. Trzy przebiegi: raz kod 1 (tylko „czytanie tabel”, 1,70 przy progu 1,61), dwa razy kod 0 (1,48 i 1,16). Kod po R53 i dzisiejszy dają na przemian ten sam rozrzut, 1,12-1,39, więc to za ciasny próg, a nie zwolnienie: A363.
- **Wzorce:** `ciagi` bez nowych problemów, najwolniejszy nadal `_PIN`, 0,48 s przy 8 KB.

## 5. Poprzeczka

`bash docs/audyt/poprzeczka.sh .venv312` na kodzie `7469e6d`: **kod 0** `[policzone]`.

| Krok | Wynik |
|---|---|
| haki pre-commit, `ruff check .`, `ruff format --check .`, `mypy polanon` | kod 0 |
| `pytest`, 6 torów | **8163 zaliczone**, 1 pominięty (brak `tesseract` z polskimi danymi) |
| Pokrycie | **99%** (11 507 instrukcji, 116 niepokrytych; po R53 11 506 i 116) |

Skrypt uruchamia cały `pytest` z pokryciem w sześciu torach, więc osobnego, jednotorowego przebiegu nie było.

## 6. Czego nie sprawdziłem

- CI na GitHubie, Windows, obrazu Dockera, Pythona 3.11 i 3.13, FastPDN, dostawców i zbiorów zewnętrznych.
- Kopii DOCX w prawdziwym Wordzie; czytałem je przez `python-docx`.
- `bramka serwer` i `pamiec`, `niezmienniki pamiec`, `koszt`, `wzrost` oraz pozostałych części `wydajnosc` na końcowym kodzie, a także pełnej próby mutantów.
