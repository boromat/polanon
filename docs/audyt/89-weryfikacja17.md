# R89 - weryfikacja XVII (niezależna): naprawy z R88

Stan na 27 grudnia 2026, gałąź `audyt/0.5.2`, Python 3.12.14, `pl_core_news_md`, dane zmyślone, bez sieci. „Przed” to `6a50b00` (koniec R62), „teraz” `943921b` (koniec R88), `main` to `014bdbc` (= v0.5.2, worktree `/tmp/main-wt`).
Każdy stan mierzony tymi samymi, dzisiejszymi testami, zbiorami i skryptami. Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## Wynik

- **A417 i A418 działają w zakresie, który opisała R88,** a jej liczby się powtarzają.
- **Naprawa nie obejmuje zwykłej linii formularza.** „Pracownik: Bożydar Krzemionkowicz” i „klient: 77310-452” bez cudzysłowu nadal wychodzą jawnie na samych regułach. To A427 (B), otwarte; na `main` jest tak samo.
- **Nic, co było maskowane przed R88, nie przestało być maskowane** w 9832 tekstach. Zmienił się tylko typ niektórych telefonów i kart (A428, C).
- Otwartych A: żadnej znanej. Otwartych B: trzy (A287, A426, A427). Otwartych C: 70.

## 1. Naprawa, kryterium, wynik

| Naprawa | Kryterium | `main` | Przed | Teraz | Wynik niezależny |
|---|---|---|---|---|---|
| A417 `ad06de5`, `b3db0fe` | czerwone testy `a417` | 29 | 27 | **0** | działa |
| | `gold/bare`: ukryte w całości, z 28 | 2 | 3 | **28** | `main` gubi 26, gałąź żadnej |
| | nowe warianty zgodne z oczekiwaniem, z 64 | 21 | 22 | **60** | luki: A427, A429 |
| A418 `b3db0fe` | czerwone testy `a418` | 19 | 19 | **0** | działa |
| | `gold/people`: ukryte w całości, z 23 | 7 | 7 | **23** | `main` gubi 16, gałąź żadnej |
| | nowe warianty zgodne z oczekiwaniem, z 47 | 19 | 19 | **44** | luki: A427, A429 |
| Nadmiar | `bare_plain` / `people_plain`, reguły | 0 / 0 | 0 / 0 | 0 / **1** | w progu R88: jedna firma, „Zefirtech Montage” |
| | `run_agent.py --ner`, zbędne z wszystkich masek | 7 z 308 | 7 z 319 | 7 z 319 | bez zmian |

- **`tests/test_detection_r88.py`, 106 testów:** czerwonych 55 na `main`, 47 przed, 0 teraz. Zgadza się z R88 (54 i 47 ze 105, potem doszedł jeden test).
- Z 55 czerwonych na `main` 7 nie dowodzi przecieku: 6 testów czasu i test przesiewu nazw padają, bo `main` nie ma tych części kodu.
- `run.py` na `main` kończy się błędem na zbiorach z typem `CUSTOMER_NUMBER`. Gold policzyłem więc osobno: czy wartość zniknęła z tekstu, bez patrzenia na typ.
- **Nowe warianty** to `benchmarks/weryfikacja12_audytu.py`, 111 prób: zdania, JSON, CSV, HTML, SQL, tura, bramka, DOCX, XLSX i Haystack. Oczekiwania zapisałem przed uruchomieniem, ale po przeczytaniu kodu napraw. **To nie jest ślepa próba.**

## 2. Jawne i nadmiarowe

Zamaskowane w całości / zbędne maski:

| Pomiar | `main` | Przed | Teraz | R88 podała |
|---|---|---|---|---|
| Ślepa próba, reguły, z 207 | 44 / 3 | 138 / 3 | **154 / 3** | to samo |
| Ślepa próba, spaCy, z 207 | 72 / 9 | 160 / 8 | **174 / 8** | to samo |
| `run.py`, reguły, ze 190 | 177 / 0 | 182 / 0 | 182 / 0 | to samo |
| `run.py --ner`, ze 190 | 188 / 6 | 189 / 6 | 189 / 6 | to samo |
| `run.py --set identifiers --ner`, ze 112 | błąd typu | 112 / 9 | 112 / 9 | to samo |
| `run.py --set plain --ner` | - / 8 | - / 8 | - / 8 | to samo |
| `numbers_other`, reguły / spaCy, z 256 | błąd typu | 214 / 228 | **216 / 230** | to samo |
| `people_plain`, spaCy, zbędne | 1 | 1 | **2** | to samo |
| `run_agent.py`, jawne z 317: reguły / spaCy | 46 / 15 | 28 / 2 | 28 / 2 | to samo |

- Wszystkie 23 zbiory z `run.py`, oba tryby: różnią się tylko `bare`, `people`, `people_plain` i `numbers_other`. Pozostałe pliki wyników i oba pliki agenta są identyczne co do bajtu.
- **Suma po wszystkich zbiorach, własna metryka, same reguły, 1550 wartości:** jawnych 808 na `main`, 148 przed, **105 teraz**.
- W ślepej próbie, na regułach i ze spaCy, żadna dana nie wróciła do jawnych. Po R88 jest to test regresji, a nie miara skuteczności.

| Skrypt | `main`: jawne / nadmiar / błąd | Przed | Teraz |
|---|---|---|---|
| `proby --bez-ner` | 55 / 25 / 0, w części 8 | 0 / 3 / 0, w części 1 | bez zmian |
| `proby` ze spaCy | 48 / 29 / 0, w części 10 | 0 / 6 / 0, w części 1 | bez zmian |
| `klucze`: jawne w `keys` / `objects` / zbędne | 16 / 15 / 1 | 0 / 0 / 0 | bez zmian |
| `weryfikacja` | 111 / 7 / 19 | 2 / 0 / 2 | 2 / 0 / **0** (czas) |
| `weryfikacja2 lekkie`, ze 146 | 107 / 0 / 10 | 2 / 0 / 0 | bez zmian |
| `weryfikacja3`, ze 139 | 68 / 0 / 48 | 0 / 0 / 0 | bez zmian |
| `weryfikacja4`, z 251 | 176 / 0 / 32 | 7 / 0 / 2 | bez zmian |
| `weryfikacja5`, ze 195 | 88 / 3 / 15 | 13 / 14 / 0 | bez zmian |
| `weryfikacja6`, ze 170 | 118 / 3 / 0 | 22 / 3 / 0 | bez zmian |
| `weryfikacja7`, z 273 | 150 / 17 / 9 | 14 / 2 / 4 | bez zmian |
| `weryfikacja8`, ze 142 | 60 / 0 / 21 | 4 / 0 / 1 | bez zmian |
| `weryfikacja9`, ze 114 | 92 / 2 / 0 | 1 / 0 / 0 | bez zmian |
| `weryfikacja10`, ze 130 | 93 / 0 / 7 | 3 / 1 / 0 | bez zmian |
| `weryfikacja11`, ze 124 | 48 / 1 / 25 | 1 / 1 / 0 | bez zmian |
| `weryfikacja12` (nowy), ze 111 | 71 / 0 / 0 | 70 / 0 / 0 | **6 / 1 / 0** |

„Błąd” na `main` to często brak części API dodanej na gałęzi. Dwa błędy `weryfikacja` „przed” to progi czasu przekroczone, gdy obok działały inne pomiary.

## 3. Czy R88 coś odsłoniła

Te same teksty na kodzie „przed” i „teraz”, same reguły: 28 nazw pól i 22 zdania razy 36 wartości, do tego 4000 losowych połączeń.

| | Liczba |
|---|---|
| Teksty | 9832 |
| **Znak maskowany przed, jawny teraz** | **0** |
| Teksty, w których ukryto więcej | 1101 |
| Teksty z innym typem albo granicą maski | 95 |

W turze, na 3360 obiektach, wynik zmienił się w 322; wszystkie te obiekty wychodziły wcześniej całkiem jawnie. Z 95 zmian typu 94 to telefon albo karta, które stały się numerem klienta (A428), a jedna to numer dokumentu.

## 4. Nowe znaleziska

| ID | Waga | Co | Stan |
|---|---|---|---|
| **A427** | B | „Pracownik: Bożydar Krzemionkowicz”, „Osoba kontaktowa: ...”, „klient: 77310-452”, „Nr karty: 771034” bez cudzysłowu jawne; pod „Nazwisko:” i „nr_klienta:” maskowane | otwarte, opisane w `docs/THREAT_MODEL.md` |
| A428 | C | „klient 600100200” dostaje `<NR_KLIENTA_1>` zamiast `<TELEFON_1>`; nic nie wychodzi, także przy samym `PHONE` na liście typów | otwarte, regres typu z R88 |
| A429 | C | „polisa na życie i zdrowie ZZ/0091822/B”, „polisa majątkowa MJ/0091822” i „Krzemionkowicz, Bożydar” jawne; „umowa (RODO/2016/679)” maskowana | otwarte |

- **A427 ze spaCy:** z sześciu sprawdzonych tekstów cztery nazwiska ukryte w całości, jedno w części („Ludomiła <FIRMA_1>”), a numer „klient: 77310-452” jawny.
- `docs/THREAT_MODEL.md` pozwalał sądzić, że słowo `osoba` wystarcza wszędzie. Dopisałem, gdzie reguły je czytają, a gdzie nie. Kodu biblioteki w tej rundzie nie zmieniałem.

## 5. Mutanty

`mutanty_audytu.py` z ziarnem 89, ograniczony do linii zmienionych w R88, wszystkie 44 miejsca, na testach `test_detection_*`: przeżyło 6 z 44. Trzy z „or” sprawdziłem też na pięciu szerszych plikach testów i jeden z nich ginie, zostaje więc **5 z 44**.

| Miejsce | Zmiana | Ocena |
|---|---|---|
| `_claims_and_papers.py:116` | `first < last` -> `first <= last` | dwa równe numery z kreską; brak testu |
| `recognizers_pl.py:2311` | `kind == 'PERSON' and names_a_customer(name)` -> `or` | **zmienia wynik:** `{"nazwisko": "88140-519"}` staje się numerem klienta; brak testu |
| `recognizers_pl.py:2340` | `5 <= cyfry` -> `5 < cyfry` | próg karty; brak testu |
| `recognizers_pl.py:2340` | `cyfry < 12` -> `cyfry < 13` | próg karty; brak testu |
| `turn.py:795` | `field == 'PERSON' and names_somebody(key)` -> `or` | odsłania jedno słowo pod `nazwisko` w turze; łapie to `test_fields_and_labels.py` |
| `_fields.py:314` | `kind == 'PERSON' and names_somebody(...)` -> `or` | w trzech próbach ten sam wynik; możliwe, że równoważny |

Kod działa dobrze, brakuje testów; dopisuję to do zakresu A287. `test_turn.py`, `test_names_guard.py` i benchmark nie brały udziału, więc 5 to górna granica. Wzorców nie mutowano, bo narzędzie ich nie obejmuje.

## 6. Dokumentacja i repozytorium

| Sprawdzenie | Wynik |
|---|---|
| `dokumentacja_audytu.py python`, `cli`, `api`, `nazwy`, `bledy` | 0 różnic w pięciu częściach |
| Przykłady z `examples/` i RAG z README | w poprzeczce, zielone |
| `CHANGELOG.md` | A417 i A418 w `[Unreleased]`; od `[0.5.2]` w dół bez zmian wobec `main` |
| Wersja | `0.5.2`, jak na `main` |
| `main`, `origin/main`, `v0.5.2` | ten sam commit `014bdbc`; nowych tagów nie ma |
| Commity | wszystkie w Conventional Commits, żadnego scalającego |
| `polanon-audyt.{bundle,diff,patch}` w drzewie i historii | brak |

W katalogu repozytorium leży nieśledzony `polanon-audyt.patches.tgz` (1,9 MB, z 07:21, łatki do R62). Git go pomija przez `.git/info/exclude`, więc do paczki nie trafia. Nie tworzyłem go i nie usunąłem.

## 7. Czas

`progi_wydajnosci.py`, same reguły: kod 0, 11 z 11 w progu. Porównania czasu przed i po z R88 nie powtarzałem.

## 8. Poprzeczka

`PO_KOLEI=1 bash docs/audyt/poprzeczka.sh .venv312 KATALOG` na `943921b` z próbami i zmianą w `THREAT_MODEL.md` z tej rundy, 9 min 35 s: **kod 0** `[policzone]`.

| Krok | Wynik |
|---|---|
| haki pre-commit, `ruff check .`, `ruff format --check .`, `mypy polanon` | kod 0 |
| `pytest`, 6 torów po kolei | **8888 zaliczonych**, 0 porażek, 1 pominięty (brak `tesseract`) |
| Pokrycie | **99%** (12 053 instrukcje, 68 niepokrytych; po R88 tyle samo) |

Osobnego przebiegu `pytest -q --cov=polanon --cov-report=term-missing` nie było: skrypt uruchamia te same testy z pokryciem, w torach. Tryb kolejny, bo trzy modele naraz nie mieszczą się bezpiecznie w 2500 MB. Później zmieniły się tylko pliki w `docs/audyt`; haki, `ruff` i sprawdzenie odnośników przeszły na nich jeszcze raz.

## 9. Czego nie sprawdziłem

- CI na GitHubie, Windows, ARM, obrazu Dockera, Worda i Excela, `tesseract`, FastPDN, dostawców i zbiorów zewnętrznych.
- Pythona 3.11 i 3.13, czasu ze spaCy, tabeli czasu i pamięci z R88 oraz jej 30 ręcznych mutacji.
- Listy 62 wartości z R88 (17 zbędnie zamaskowanych): nie ma jej w repozytorium, więc liczby nie da się powtórzyć.
- Skryptów `bramka`, `dokumenty`, `strumien`, `prywatnosc`, `niezmienniki` i `weryfikacja2 ciezkie`. Bramkę, DOCX, XLSX i Haystacka objęły próby z `weryfikacja12` i poprzeczka.
- Skuteczności na tekście, którego autor nie widział kodu. Potrzebna jest nowa ślepa próba.
