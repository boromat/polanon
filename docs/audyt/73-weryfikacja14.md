# R73 - weryfikacja XIV (niezależna): naprawy z R71 i R72

Stan na 27 grudnia 2026, gałąź `audyt/0.5.2`. „Przed” to `bce9183` (koniec R56), „po R72” `b7fe63b`, „teraz” `288127c`, `main` to `014bdbc` (= v0.5.2, osobny worktree).
Każdy stan w osobnym katalogu, wszystkie na dzisiejszych testach i skryptach. Python 3.12, `pl_core_news_md`, dane zmyślone, bez sieci. Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## Wynik

- **Wszystkie cztery naprawy (A255, A260 z A377, A360, A236) działają,** a liczby z raportów R71 i R72 się powtarzają.
- **Jedna była niepełna, wbrew CHANGELOG:** klucz `nr_ubezpieczenia` był czytany w turze, a w zwykłym tekście i w CSV numer wychodził jawnie. To A384 (B), naprawione w `288127c`.
- **Dwie nowe drobne pozycje C, otwarte:** A385 (drugi numer po nawiasie, umowa kredytu konsolidacyjnego) i A386 (numer z rokiem jako telefon, dawne).
- **Otwartych A: żadnej znanej. Otwarte B: jedna, A287** (brakujące testy, nie przeciek).
- Stare zbiory wykrywania i agent: bez zmian co do bajtu. Poprzeczka: kod 0.

## 1. Naprawa, kryterium, wynik

Testy: `test_detection_r71.py`, `test_detection_r72.py`, `test_types.py`, `test_haystack.py`, wybrane po numerze znaleziska. Warianty: `benchmarks/weryfikacja10_audytu.py`, 130 nowych prób.

| Naprawa | Czerwone testy: `main` / przed / teraz | Nowe warianty ok: `main` / przed / po R72 / teraz | Gold: jawne w całości na `main` / przed / teraz | Wynik niezależny |
|---|---|---|---|---|
| A255 numery po etykiecie | 47 / 32 / **0** | 12 / 24 / 58 / **60** z 64 | `labels/etykiety`: 32 / 26 / **0** z 33 | działa; luka A384 naprawiona, reszta A385, A386, A378 |
| A260 puste komórki | 26 / 24 / **0** | 3 / 3 / 17 / **17** z 17 | `labels/tabele`: 14 / 14 / **0** z 19 | działa |
| A377 nierówne wiersze | 4 / 4 / **0** | 2 / 3 / 9 / **9** z 9 | jak A260 | działa |
| A360 `id` klienta | 47 / 46 / **0** | 12 / 12 / 33 / **33** z 33 | `objects`: 20 / 20 / **0** z 20 | działa |
| A236 literówka w liście typów | 4 / 4 / **0** | 0 / 1 / 7 / **7** z 7 | nie dotyczy | działa; wynik funkcji bez zmian, ostrzeżenie nie cytuje wpisu |
| A384 `nr_ubezpieczenia` (ta runda) | nie liczono / 3 / **0** | w A255 | brak w gold | naprawione |

- R71 podaje 78 czerwonych na `main` i 60 przed. Wyszło tyle samo: 47 + 26 + 4 i jeden test A108, oraz 32 + 24 + 4.
- 12 z 47 testów A360 na `main` to test czasu nowej funkcji: pada, bo starszy kod jej nie ma, a nie przez przeciek.
- `run.py` na `main` nie przyjmuje `labels` i `objects`, bo nie zna typów `CONTRACT_NUMBER` i `CUSTOMER_NUMBER`. Liczone jest to, czy wartość została w tekście.
- **To nie jest ślepa próba.** Oczekiwania zapisałem przed uruchomieniem, ale po przeczytaniu kodu napraw. Jedno było błędne: „działka nr 12045” ma być ukryta, bo to osobny typ, `DZIALKA`. Próbę wymieniłem, więc „teraz” ma w jednej próbie A255 inny tekst niż wcześniejsze kolumny.
- Warianty szły też przez turę, bramkę, DOCX, XLSX i Haystacka.

## 2. Nowe znaleziska

| ID | Waga | Co | Stan |
|---|---|---|---|
| **A384** | B | `{"nr_ubezpieczenia": "4471229018"}`, `numerUbezpieczenia` i kolumna CSV jawne; pierwszy przesiew nazw pól nie znał słowa „ubezpiecz” | naprawione w `288127c` |
| A385 | C | „Klienci (nr 88120034 i 88120035)” i „kod klienta: ... i ...” ukrywają tylko pierwszy numer; „umowa kredytu konsolidacyjnego nr ...” jawna | otwarte |
| A386 | C | „Nr klienta 88120 2026 r.” daje `<TELEFON_1> r.`; na `main` tak samo | otwarte |

- **Czy inne klucze mają tę samą lukę co A384?** Nie. Z 2610 złożonych nazw biblioteka rozpoznaje 627, a przesiewu nie przechodziły tylko cztery zapisy tej jednej. Teraz przechodzą wszystkie.
- Ten sam błąd był już raz, w A353. Test, który miał go pilnować, ma ręczną listę nazw, a R71 jej nie uzupełniła. Dopisałem brakujące.
- **Nadmiar z R71, znany jako A378:** „Nr klienta 88120 250 ml” obejmuje też „250”, bo „ml” i „mg” nie ma na liście jednostek. Przed R71 zostawało.

## 3. Wykrywanie

Zamaskowane / częściowe / nadmiarowe:

| Zbiór | Reguły: przed | teraz | Ze spaCy: przed | teraz |
|---|---|---|---|---|
| `core`, 190 wartości | 182 / 0 / 0 | bez zmian | 189 / 0 / 6 | bez zmian |
| pozostałe 14 dawnych zbiorów i oba nowe zbiory `*_plain` | wzór | identyczne pliki | wzór | identyczne pliki |
| `run_agent.py` | wzór | identyczny plik | wzór | identyczny plik |
| `labels`, 52 | 10 / 2 / 0 | **52 / 0 / 0** | 14 / 3 / 1 | **52 / 0 / 1** |
| `objects`, 20 | 0 / 0 / 0 | **20 / 0 / 0** | 0 / 0 / 0 | **20 / 0 / 0** |

Razem 40 plików wyników: 36 identycznych, 4 różne, wszystkie z `labels` i `objects`. Poprawka A384 nie zmieniła żadnego z 40.

## 4. Skrypty audytu: jawne i nadmiarowe

| Skrypt | `main` | Przed | Teraz |
|---|---|---|---|
| `proby --bez-ner`: jawne / w części / nadmiar | 55 / 8 / 25 | 0 / 1 / 3 | 0 / 1 / 3 |
| `proby` ze spaCy | 48 / 10 / 29 | 0 / 1 / 6 | 0 / 1 / 6 |
| `klucze` (tura): jawne w `keys` / `objects` / zbędne | 16 / 15 / 1 | 0 / 15 / 0 | 0 / **0** / 0 |
| `komorki`, reguły i `--ner` | inne | wzór | identyczne |
| `weryfikacja`: jawne | 111 | 2 | 2 |
| `weryfikacja2 lekkie`: jawne, ze 146 | 107 | 2 | 2 |
| `weryfikacja3`: jawne, ze 139 | 68 | 0 | 0 |
| `weryfikacja4`: jawne / błąd, z 251 | 176 / 32 | 7 / 2 | 7 / 2 |
| `weryfikacja5`: jawne / nadmiar, ze 195 | 88 / 3 | 23 / 14 | **13** / 14 |
| `weryfikacja6`: jawne / nadmiar, ze 170 | 118 / 3 | 22 / 3 | 22 / 3 |
| `weryfikacja7`: jawne / nadmiar / błąd, z 273 | 150 / 17 / 10 | 14 / 2 / 4 | 14 / 2 / 4 |
| `weryfikacja8`: jawne / nadmiar / błąd, ze 142 | 60 / 0 / 21 | 4 / 0 / 3 | 4 / 0 / 3 |
| `weryfikacja9`: jawne, ze 114 | 92 | 3 | **1** (A361, „NINO KOWALSKI”) |
| `weryfikacja10` (nowy), ze 130: inne niż ok | 101 | 87 | **4** |
| `niezmienniki proby`, `formy`, `watki` | - | wzór | identyczne |
| `niezmienniki losowe 73` | - | bez wyjątku | bez wyjątku (przed A384) |
| `bramka`: `naglowki`, `sciezki`, `pola`, `ksztalty`, `bledy`, `klucze`, `strumien` | - | wzór, 0 jawnych w `ksztalty` | identyczne |
| `bramka serwer` | - | 0 błędnych z 1000 żądań | to samo poza czasem i datami (przed A384) |
| `dokumenty docx`, `xlsx`, `pdf`, `struktura`, `ocr`, `rag` | - | wzór | identyczne |
| `prywatnosc komunikaty`, `raport`, `polityka` | - | wzór | identyczne |
| `dokumenty wrogie`, `prywatnosc klucz`, `pseudonimy`, `czas` | - | wzór | identyczne poza czasem i losowością (przed A384) |
| `strumien`: `podzialy`, `tokeny`, `kontrola`, `przecieki`, `tura` | - | wzór | identyczne |

- „-” znaczy: nie uruchamiano na `main`. „BŁĄD” na `main` to często brak części API dodanej na gałęzi.
- „Przed A384” znaczy: uruchomione na `b7fe63b`, a nie na `288127c`. Między nimi zmieniło się jedno słowo w przesiewie nazw pól.
- `bramka` i `dokumenty` wkładają w każde miejsce PESEL albo adres e-mail, więc nie pokażą luki w czytaniu nazw pól.

## 5. Czas i pamięć

Same reguły, najlepszy z 4 procesów na przemian (dla `main` z 2), po 3 przebiegi. Pamięć to szczyt `tracemalloc` z jednego przebiegu.

| Korpus | `main`, ms | Przed | Teraz | Teraz wobec przed | Pamięć, MB: `main` / przed / teraz |
|---|---|---|---|---|---|
| czat | 7,9 | 6,4 | 6,5 | +2,1% | 0,04 / 0,04 / 0,04 |
| email | 32,2 | 24,6 | 24,5 | -0,4% | 0,15 / 0,11 / 0,11 |
| umowa | 325,9 | 237,6 | 239,5 | +0,8% | 1,47 / 0,97 / 0,97 |
| 500 PESEL | 69,4 | 63,0 | 63,2 | +0,2% | 0,64 / 0,62 / 0,62 |
| 500 nazwisk | 124,0 | 65,2 | 65,6 | +0,6% | 0,85 / 0,78 / 0,78 |
| 2000 nazwisk | 531,1 | 286,1 | 287,4 | +0,4% | 3,39 / 3,55 / 3,77 |
| proza bez danych | 263,8 | 165,2 | 165,1 | -0,1% | 1,46 / 0,85 / 0,85 |
| tabela CSV, 500 wierszy | 77,5 | 95,7 | 95,3 | -0,5% | 0,73 / 1,24 / 1,24 |
| **JSON, 500 klientów** | 149,8 | 110,8 | 142,5 | **+28,6%** | 0,61 / 0,40 / 0,64 |

- JSON z klientami kosztuje więcej, bo maskuje 500 numerów, które wcześniej wychodziły jawnie. Zgadza się z R72 (+28%).
- Tabela CSV jest wolniejsza niż na `main`, bo tam jej kolumny nie były czytane. To koszt wcześniejszych rund, nie R71-R72.
- `progi_wydajnosci.py`: kod 0, 11 z 11.

## 6. Dokumentacja i repozytorium

| Sprawdzenie | Wynik |
|---|---|
| `dokumentacja_audytu.py python`, `cli`, `api`, `nazwy`, `bledy`: przykłady z obu README i `docs/` | 0 różnic |
| `tests/test_examples.py`, `test_readme_rag.py`: przykłady z `examples/` | zielone |
| `CHANGELOG.md` | A255, A260, A360 i A236 są w `[Unreleased]`; od `[0.5.2]` w dół bez zmian względem `main` |
| Klucz `nr_ubezpieczenia` w CHANGELOG | był nieprawdą dla tekstu, od `288127c` jest prawdą |
| Wersja | `0.5.2`, jak na `main` |
| `main`, `origin/main`, `v0.5.2` | ten sam commit `014bdbc`; nowych tagów nie ma |
| `polanon-audyt.{bundle,diff,patch}` w drzewie | brak |

## 7. Poprzeczka

`bash docs/audyt/poprzeczka.sh .venv312 KATALOG` na `288127c`, z `TMPDIR` na dysku (`/tmp` ma 49 MB wolnego, A368): **kod 0** `[policzone]`.

| Krok | Wynik |
|---|---|
| haki pre-commit, `ruff check .`, `ruff format --check .`, `mypy polanon` | kod 0 |
| `pytest`, 6 torów | **8531 zaliczonych**, 1 pominięty (brak `tesseract` z polskimi danymi) |
| Pokrycie | **99%** (11 879 instrukcji, 117 niepokrytych; po R72 tyle samo) |

Skrypt uruchamia cały `pytest` z pokryciem w sześciu torach, więc osobnego, jednotorowego przebiegu nie było. Później zmieniły się tylko pliki w `docs/audyt`.

## 8. Czego nie sprawdziłem

- CI na GitHubie, Windows, obrazu Dockera, Pythona 3.11 i 3.13, FastPDN, prawdziwych dostawców, zbiorów zewnętrznych.
- Mutantów: wyniki z R71 i R72 przyjmuję za raportami.
- Ze skryptów `weryfikacja2 ciezkie`, `bramka pamiec`, `dokumenty bomby`, `strumien pamiec`, `niezmienniki pamiec`, `koszt` i `wzrost` oraz części `wydajnosc` poza korpusami.
- Czasu ze spaCy.
