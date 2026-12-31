# R41 - naprawy partii P: znaczniki, SQL, komórki HTML i hasła

Gałąź `audyt/0.5.2`, Python 3.12, `pl_core_news_md`. „Przed” to `a844193`, „po” to `e8f8fbf`, `main` to `014bdbc` (= v0.5.2); każdy w osobnym worktree.
Dane zmyślone, bez sieci. Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## 1. Stan przed poprawką

`anonymize_sync`, same reguły:

| Przypadek | Tekst | Przed | Po |
|---|---|---|---|
| (a) | `<nazwisko>Żółw` | jawne | `<nazwisko><OSOBA_1>` |
| (b) | `<span id="nazwisko">Żółw</span>` | jawne | `<span id="nazwisko"><OSOBA_1></span>` |
| (c) | `<nazwisko>&#379;ółw</nazwisko>`, `&Zacute;repak` | jawne | `<nazwisko><OSOBA_1></nazwisko>` |
| (c) | `Klient: Anna Wi&#347;niewska` | `<OSOBA_1>&#347;niewska` | `Klient: <OSOBA_1>` |
| (d) | `{"text":"<b>Hasło:</b> Zima2026!"}` | `{"text":"<b>Hasło:</b> <SEKRET_1>`: maska połykała też `"}` | `{"text":"<b>Hasło:</b> <SEKRET_1>"}` |
| (d) | `{"text":"<b>Nazwisko:</b> Żółw"}` | jawne | ukryte |
| (e) | `CREATE TABLE k (id INT, nazwisko TEXT); INSERT INTO k VALUES (1, 'Żółw')` | jawne | ukryte |
| (e) | `INSERT INTO k VALUES (1, 'Szczepan', 'Żółw')` | ukryte tylko imię | ukryte oba |
| (f) | `SELECT 'Żółw' AS nazwisko` | jawne | ukryte |
| (g) | `<tr><td>Szczepan</td><td>Żółw</td></tr>` | ukryte tylko imię | ukryte oba |
| A198 | `Hasło tymczasowe do konta brzmi: zimowysen` | jawne | `... brzmi: <SEKRET_1>` |

Skrypty przed poprawką, inne wyniki niż ok: `weryfikacja3` 0 ze 139, `weryfikacja2 lekkie` 2 ze 146, `proby` (same reguły) 17 nadmiarów, 5 przecieków, 2 w części. Żaden z tych zbiorów nie miał przypadków A197.

## 2. Co zrobiono

| Znalezisko | Commit | Zmiana | Czego nie rusza |
|---|---|---|---|
| A197 (a) | `24163a8`, `1afeb82` | otwarty znacznik nazywa tekst tuż za sobą, do końca wiersza | `Panie <nazwisko> Dziękujemy`, `List<Nazwisko>Lista`, `<user>:<password>@host`, `<div>Żółw` |
| A197 (b) | `4ea4ae5` | `id` nazywa jedyny tekst elementu | `id="section1"`, `<section id="miasto">`, `id` nagłówka, element z kilkoma tekstami |
| A197 (c) | `bb3773b` | litera zapisana jako encja jest czytana jako litera | `AT&amp;T`, `&copy;`, `&lt;`, zwykłe zdanie z `&#261;` |
| A197 (d) | `970bbe1` | wartość kończy się tam, gdzie tekst JSON-a; klucz nazywa też tekst w znaczniku | `{"text":"<b>Uwaga:</b> Regulamin"}`, pusta etykieta przed następnym kluczem |
| A197 (e) | `7bf80c7` | kolumny z `CREATE TABLE`; bez niego tylko para „imię, nazwisko” | `(1, 'Krzesło', 'Nowe')`, `INSERT` z listą kolumn, miasto obok imienia |
| A197 (f) | `cdcebb6` | alias po `AS` w `SELECT` jest etykietą | `AS status`, `AS zwierze`, `CAST('Żółw' AS VARCHAR(20))` |
| A197 (g) | `5a2afb1`, `c3201af` | komórki HTML idą tą samą regułą co tabele Markdown | miasto i dział obok imienia, kolumna z innym nagłówkiem |
| A198 | `842c464`, `8b07b7e` | jedno słowo na końcu zdania, gdy zdanie mówi, co hasło otwiera albo jakie jest | „hasło do herbaty brzmi: zielona herbata”, „To nasze hasło przewodnie”, „Hasło do konta: wymagane” |
| A288 (nowe, B) | `581c0c0` | `601&nbsp;234&nbsp;567`, `jan.testowy&#64;example.com` i cyfra jako encja wychodziły jawnie | `Cena:&nbsp;5&nbsp;zł` |
| A289 (nowe, C) | `330e161` | w „brzmi następująco: Zima2026!” maskowane było też „następująco:”; regres z tej gałęzi | - |

Wszystkie siedem przypadków A197 dało się naprawić, więc żaden nie został w całości tolerowany. Najrzadsze odmiany zapisano jako A290 i A291, z uzasadnieniem w ZNALEZISKA.md i w `docs/THREAT_MODEL.md`.

**Skutek (c) i A288:** wartość zapisana raz jako `&#379;ółw`, a raz jako `Żółw` ma jeden token, a odtworzenie wpisuje zapis widziany pierwszy. Tak samo było już z `\u017b`.
Na 20 000 losowych sklejek z obu zapisów nie było wyjątku, a 843 wróciły w innym zapisie: 836 różni się tylko zapisem znaku, 7 odstępami lub zerami (przed rundą 9 takich).

## 3. Testy dowodowe

`tests/test_rare_markup_and_sql.py` i `tests/test_passwords_said_at_length.py`, te same pliki na trzech drzewach:

| | `main` | Przed | Po |
|---|---|---|---|
| **razem** | **132 failed, 111 passed** | 98 failed, 145 passed | **243 passed** |
| A197 a / b / c / d / e / f / g, czerwone | 11 / 6 / 6 / 9 / 5 / 4 / 4 | 10 / 6 / 6 / 6 / 5 / 4 / 4 | 0 |
| A198, czerwone | 50 | 49 | 0 |
| A288 / A289, czerwone | 6 / 2 | 5 / 3 | 0 |

Pozostałe 29 czerwonych na `main` to A185 z R25. Zielone na starym kodzie to głównie kontrprzykłady i testy czasu.

## 4. Wykrywanie

| Pomiar | Przed | Po |
|---|---|---|
| `run.py --ner` | 189 ze 190, 6 nadmiarowych | wyjście identyczne |
| `run.py`, `run_agent.py --ner` | - | wyjście identyczne |
| `komorki`, reguły i `--ner` | - | wyjście identyczne |
| `proby --bez-ner` | ok 92, nadmiar 17, przeciek 5 | ok **93**, nadmiar 17, przeciek **4** (A20) |
| `proby` ze spaCy | ok 90, nadmiar 21, przeciek 3 | ok **91**, nadmiar 21, przeciek **2** |
| `weryfikacja`, inne niż ok | 2 ze 183 | 2 ze 183 |
| `weryfikacja2 lekkie` / `3` / `4` / `5`, inne niż ok | 2 / 0 / 25 / 45 | identyczne |
| `niezmienniki proby`, `bramka ksztalty` | - | identyczne |

Nadmiar:

- **594 pliki z `/usr`** (HTML, XML, JS, JSON, SVG, Markdown, 4,1 mln znaków), same reguły: doszły 2 adresy e-mail zapisane przez `&#64;`, znikło jedno fałszywe hasło (`</td><td></td></tr>`). Polskich formularzy tam prawie nie ma.
- **Słowa obok imienia w HTML-u i `INSERT`** maskowane są jak w Markdownie: 4 z 40, 5 z 40 i 22 z 80 (`[policzone]` na próbkach `komorki_audytu.py`); nazwiska 28 i 29 z 30. Przed rundą w HTML-u nie było tu nadmiaru, ale było 0 z 30 nazwisk. To koszt przypadku (g).
- **83 warianty spoza testów**, które sam wymyśliłem: ok 40 przed, 72 po; jawnych 44 -> 12, nadmiarów 3 -> 3. Po pierwszym przebiegu (65) poprawiłem reguły, więc 72 nie jest wynikiem ślepym. Jawna reszta to A290 i A291.

## 5. Czas i pamięć

Same reguły: najlepszy przebieg z dwóch serii, wersje na przemian, nic innego obok. Ze spaCy jedna seria.

| Korpus | `main` | Przed | Po | Wobec przed | Wobec `main` |
|---|---|---|---|---|---|
| czat | 8,1 ms | 9,2 ms | 9,2 ms | +0,2% | +13% |
| e-mail | 32,6 ms | 35,8 ms | 36,0 ms | +0,7% | +11% |
| umowa | 323 ms | 351 ms | 344 ms | -2% | +6% |
| cv+zalacznik | 1351 ms | 1433 ms | 1355 ms | -5% (rozrzut) | 0% |
| 500 PESEL | 77 ms | 86 ms | 85 ms | -0,4% | +11% |
| 500 / 2000 nazwisk | 230 / 975 ms | 218 / 935 ms | 219 / 928 ms | +0,6% / -0,7% | -5% |
| proza bez danych | 273 ms | 262 ms | 267 ms | +1,6% (rozrzut) | -2% |
| **tabela HTML, 50 KB** | 484 ms | 546 ms | 592 ms | **+8%** | +22% |
| `INSERT` z kolumnami | 265 ms | 373 ms | 373 ms | 0% | +41% |
| **`CREATE` i `INSERT` bez kolumn** | 265 ms | 277 ms | 386 ms | **+39%** | +46% |
| ze spaCy: czat / e-mail / umowa | 28 / 96 / 956 ms | 30 / 105 / 1002 ms | 30 / 106 / 1026 ms | 0 / +1 / +2% | +8 / +10 / +7% |

- Zwykły tekst kosztuje tyle co przed rundą, a liczby z [09-wydajnosc.md](09-wydajnosc.md) nie są przekroczone (umowa 363 ms na v0.5.2). Strata wobec `main` to nadal A285.
- **Zrzut bazy bez listy kolumn trwa teraz tyle co z listą**: wcześniej jego wartości nikt nie czytał.
- Pierwsza wersja (g) spowalniała tabelę HTML o 32%; `c3201af` czyta ją lżej.
- Pamięć (szczyt `tracemalloc`) w ośmiu korpusach z R09 równa: umowa 1,8 MB, CV 6,5 MB, 2000 nazwisk 14,3 MB. Zrzut bez kolumn 2,4 -> 3,2 MB, tyle co z kolumnami. RSS ze spaCy nie mierzono.
- 22 złośliwe wejścia (powtórzone otwarcia, cudzysłowy, encje) rosną liniowo między 10 a 40 tys. znaków.

## 6. Mutanty

`mutanty_audytu.py`, ziarno 41, 75 s, `_markup`, `_tables`, `secrets`, `_view`, tylko pięć plików testów:

- W liniach z R41 przeżyło 6 z 21. Cztery są równoważne `[z kodu]`, na dwa dopisano testy w `e8f8fbf`; oba mutanty teraz padają.
- W liniach starszych przeżyły 43 ze 108. **Tej liczby nie wolno porównywać z R08 (13%)**: tam działały wszystkie testy, tu tylko pięć plików. Pełnej próby mutantów nie powtórzono.

## 7. Poprzeczka

`bash docs/audyt/poprzeczka.sh .venv312`, kod wyjścia 0: haki, `ruff check .`, `ruff format --check .`, `mypy polanon` z kodem 0; **6679 passed, 1 skipped** (brak `tesseract`), pokrycie **98%** (10 638 instrukcji, 121 niepokrytych).
Przebieg był na `bc28a08`; `e8f8fbf` dodaje tylko testy, uruchomione osobno.

## 8. Otwarte

- **Cel „żadnej otwartej pozycji A/B” nie jest spełniony.** Otwartych A nie ma, ale poza zakresem tej rundy zostaje dziewięć B: A30, A105, A108, A213, A228, A236, A255, A260 i A287.
- Tolerowane: A290, A291. Otwarte C z tej rundy: A292 (wypełniacz `<password>` w adresie maskowany jak hasło).
- Nie uruchomiono: Pythona 3.11 i 3.13, `weryfikacja2 ciezkie`, pozostałych części `bramka`, `niezmienniki` i `wydajnosc`, zbiorów zewnętrznych, FastPDN.
