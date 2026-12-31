# R42 - weryfikacja VII (niezależna): naprawy z R41

Stan na 26 grudnia 2026, gałąź `audyt/0.5.2`. „Po R41” to `b0ffa86`, „przed R41” `a844193`, „teraz” `0f0febb`, `main` to `014bdbc` (= v0.5.2); każdy w osobnym worktree, wszystkie na dzisiejszych skryptach i testach.
Python 3.12, `pl_core_news_md`, dane zmyślone, bez sieci. Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## Wynik

- **Naprawy z R41 działają**, a liczby z jej raportu się powtarzają: te same dwa pliki testów dają 132 porażki na `main`, 98 przed R41 i 0 teraz.
- **Nie były jednak kompletne.** Na 170 nowych wariantach 30 danych wychodziło jawnie poza zapisami uznanymi za tolerowane, a 5 zwykłych słów było maskowanych. Teraz 9 i 3.
- **A298, waga A: gałąź miała czas kwadratowy, którego `main` nie ma.** 4 KB spacji po „birthdate(...” zatrzymywało proces na 9,8 s zamiast 0,02 s. Wniosły go naprawy z partii R14-R30, a nie R41; żadna runda tego nie zapisała. Naprawione.
- Sześć nowych pozycji naprawiono (A293-A298), dwie wagi C zostają otwarte (A299, A300). Żadna A nie jest otwarta; **otwartych B nadal jest 9**.

## 1. Każda naprawa z R41

Testy: `tests/test_rare_markup_and_sql.py` i `tests/test_passwords_said_at_length.py`. Warianty: `benchmarks/weryfikacja6_audytu.py`, oczekiwania zapisane przed pierwszym uruchomieniem; w kolumnach liczba wyników ok.

| Znalezisko | Testy czerwone na `main` | Testy teraz | Nowe warianty: `main` / po R41 / teraz | Przykład nowego wariantu | Wynik |
|---|---|---|---|---|---|
| A197 (a) bez zamknięcia | 11 | przechodzą | 6 / 18 / **21** z 21 | `<ns2:nazwisko>Żółw`, `<imie>Szczepan<nazwisko>Żółw` | drugi wychodził jawnie: A294 |
| A197 (b) `id` | 6 | przechodzą | 5 / 16 / **20** z 21 | `<var id="nazwisko">`, `<address id="miasto">` | oba jawne: A294; `<span id="nazwisko">Żółw` bez zamknięcia: A299 |
| A197 (c) encje | 6 | przechodzą | 2 / 10 / **10** z 12 | `&#0379;`, `&#X17B;`, `&#322` bez średnika | bez średnika tolerowane w A290; „Zoë”: A299 |
| A197 (d) JSON | 9 | przechodzą | 2 / 11 / **11** z 11 | `\u003cb\u003eNazwisko:` | trzyma |
| A197 (e) `INSERT` | 5 | przechodzą | 2 / 12 / **14** z 16 | kolumny w innej kolejności, `CREATE` po `INSERT`, komentarz w `CREATE`, `COPY` | dwa ostatnie jawne: A294, A293; reszta: A215, A299 |
| A197 (f) alias | 4 | przechodzą | 3 / 8 / **11** z 11 | `CAST('Żółw' AS TEXT) AS nazwisko`, `AS 'nazwisko'` | jawne: A294 |
| A197 (g) komórki HTML | 4 | przechodzą | 2 / 12 / **12** z 12 | `<tr><td>Szczepan<td>Żółw`, `&nbsp;` w komórce | trzyma |
| A198 hasło z jednego słowa | 50 | przechodzą | 19 / 23 / **27** z 33 | „...brzmi: zimowysen - zmień je”, hasło ze spacją w „…” | jawne: A296, A297; reszta: A291, A299, A300 |
| A288 encja w wartości | 6 | przechodzą | 5 / 8 / **15** z 16 | `601&#8239;234&#8239;567`, `&commat;` | jawne: A295; `&#64` bez średnika: A290 |
| A289 „następująco” | 2 | przechodzą | 3 / 4 / **4** z 4 | hasło w następnym wierszu | trzyma |

Pozostałe 29 czerwonych na `main` w tych plikach to A185 z R25. Każde znalezisko ma więc testy, które bez poprawki padają.

**Moja własna próba też miała lukę.** Dla hasła ze spacją szukała całego napisu, więc „ok” dostało `Hasło do konta brzmi: <SEKRET_1> sen”`. Wykrył to dopiero test. Dlatego liczby A198 są zawyżone o jeden po stronie `main` i R41.

## 2. Pozycje tolerowane

| Pozycja | Próby | Stan |
|---|---|---|
| A290 | 9 zapisów | wszystkie nadal jawne, zgodnie z opisem |
| A291 | 4 zdania | wszystkie nadal jawne, zgodnie z opisem |

Uzasadnienie jest w `ZNALEZISKA.md`, ale w `docs/THREAT_MODEL.md` brakowało trzech zapisów z A290: encji bez średnika, encji zapisanej podwójnie i aliasu bez `AS`. Dopisane.

## 3. Nowe znaleziska

Testy: `tests/test_audit_variants_r42.py`. Bez testów czasu 124 ze 174 pada na `main`, 110 po R41, teraz żaden.

| ID | Waga | Co | Commit |
|---|---|---|---|
| **A298** | **A** | ciąg spacji po etykiecie: czas kwadratowy, regres z tej gałęzi | `0f0febb` |
| A293 | B | wiersze `COPY ... FROM stdin`, czyli domyślny zapis `pg_dump`, jawne; R25 zapisała to jako część A215 z wagą C | `6cecbaa` |
| A295 | B | `&#8239;`, `&thinsp;`, `&#32;`, `&shy;`, `&ndash;`, `&commat;`, `&period;` ukrywały telefon i e-mail | `2d26ddc` |
| A297 | B | hasło ze spacją w „…” ukryte tylko do pierwszej spacji, także `Hasło: „zimowy sen”` i na `main` | `11bb7e1` |
| A294 | C | rzadsze odmiany A197: nawias i cudzysłów przed znacznikiem, sklejone znaczniki, `var`, `address`, komentarz w `CREATE`, `CAST`, alias w apostrofach | `6cecbaa` |
| A296 | C | hasło przed myślnikiem jawne; „brzmi: brak” i „klienta: formularz” maskowane (regres z R41) | `11bb7e1` |
| A299 | C | otwarte: `O'Hara` obok imienia, „Zoë”, „hasło do Netfliksa”, ‚…’, `<span id="nazwisko">` bez zamknięcia | - |
| A300 | C | otwarte, nadmiar też na `main`: „Hasło do poczty: kontakt”, „do systemu: jednorazowe”, „do konta: patrz ...” | - |

**A298 w liczbach**, same reguły:

| Wejście | `main` | Po R41 | Teraz |
|---|---|---|---|
| `birthdate(])'='A-b` i 4 KB spacji | 0,02 s | 9,8 s | poniżej progu 0,15 s przy 6 KB |
| `hasłem to` i 8 KB spacji | 0,06 s | 2,9 s | jw. |
| `zawartego we Ż` i 8 KB spacji | 0,08 s | 1,6 s | jw. |

- Pomiar co szósty commit pokazuje, że czas rósł stopniowo między `036f89e` (25 grudnia, 14:43) a `3f49e1b` (26 grudnia, 01:14).
- `wzorce` uruchomione na dzisiejszych wzorcach dały 73 podejrzane wejścia. Przez całe maskowanie 0,15 s przy 6 KB przekracza tylko `PIN do PIN do ...` (0,22 s; na `main` 0,17 s).
- **Koszt A297:** w długim zdaniu hasłem jest też kilka zwykłych słów w cudzysłowie: „Hasło do konta klienta to „klucz do danych”” daje `<SEKRET_1>`. „Hasło naszej kampanii brzmi: „Razem dla rzeki”” zostaje.

## 4. Skrypty audytu

„Jawne” to przecieki, „nadmiar” zbędne maski. Uruchomiono `bramka` bez `serwer` i `pamiec`, `dokumenty` w całości poza `pliki`, `prywatnosc` w całości.

| Skrypt | Przed R41 | Po R41 | Teraz |
|---|---|---|---|
| `proby --bez-ner`: jawne / w części / nadmiar | 5 / 2 / 17 | 4 / 2 / 17 | 4 / 2 / 17 |
| `proby` ze spaCy | 3 / 2 / 21 | 2 / 2 / 21 | 2 / 2 / 21 |
| `komorki`, reguły i `--ner` | - | identyczne | identyczne |
| `weryfikacja`, inne niż ok | 2 ze 183 | 2 | 2 (`guided_regex`, `guided_grammar`) |
| `weryfikacja2 lekkie` / `ciezkie` | 2 ze 146 / - | 2 / 0 z 7 | 2 / 0 z 7 |
| `weryfikacja3` | 0 ze 139 | 0 | 0 |
| `weryfikacja4` | 25 z 251 | 25 | **24** (`COPY`) |
| `weryfikacja5` | - | 45 ze 195 | 45 |
| `weryfikacja6` (nowy): jawne / nadmiar, bez A290 i A291 | - | 30 / 5 | **9 / 3** |
| `niezmienniki`: `proby`, `formy`, `watki` | - | identyczne | identyczne |
| `niezmienniki losowe` | bez wyjątku | bez wyjątku | bez wyjątku, 6416 tekstów |
| `bramka ksztalty`: jawne z 2576 prób, dwa tryby | - | 0 / 0 | 0 / 0 |
| `bramka`, `dokumenty`, `prywatnosc`, pozostałe części | - | wzór | identyczne poza czasem i pamięcią |

Na obciążonej maszynie `weryfikacja` pokazywała do 4 odchyleń: próby A119/A120 mają próg czasu. W ciszy są 2, na obu wersjach.

## 5. Wykrywanie, czas, pamięć

`run.py`, `run.py --ner` i `run_agent.py --ner` dają wyjście identyczne z R41: 182 ze 190 na regułach, **189 ze 190 ze spaCy i 6 nadmiarowych**, u agenta 2 wycieki z 317.

Najlepszy przebieg, wersje na przemian, dwie serie (spaCy: jedna), nic innego obok:

| Korpus | `main` | Po R41 | Teraz | Wobec R41 | Wobec `main` |
|---|---|---|---|---|---|
| czat | 7,8 ms | 8,8 ms | 9,0 ms | +1,2% | +14% |
| e-mail | 32,2 ms | 35,8 ms | 35,9 ms | +0,3% | +11% |
| umowa | 319 ms | 344 ms | 344 ms | -0,2% | +8% |
| cv+zalacznik | 1282 ms | 1368 ms | 1378 ms | +0,7% | +7% |
| 500 PESEL | 78 ms | 86 ms | 86 ms | +0,7% | +11% |
| 500 / 2000 nazwisk | 230 / 970 ms | 221 / 933 ms | 221 / 927 ms | +0,2 / -0,6% | -4 / -4% |
| proza bez danych | 263 ms | 266 ms | 268 ms | +0,7% | +2% |
| tabela HTML z imieniem i nazwiskiem | 331 ms | 407 ms | 405 ms | -0,5% | **+23%** |
| `CREATE` i `INSERT` | 216 ms | 268 ms | 267 ms | -0,5% | +23% |
| `COPY` | 293 ms | 358 ms | 379 ms | **+6%** | +29% |
| ze spaCy: czat / e-mail / umowa | 28 / 96 / 954 ms | 30 / 105 / 1014 ms | 30 / 107 / 1018 ms | +0,6 / +1,2 / +0,4% | +8 / +11 / +7% |

- Umowa 344 ms, czyli poniżej 363 ms z [09-wydajnosc.md](09-wydajnosc.md). Strata wobec `main` to nadal A285.
- **Sprostowanie do R41:** podała +8% na tabeli HTML. Na mojej tabeli, w której każdy wiersz ma imię i nazwisko, R41 kosztuje 23% (331 -> 408 ms).
- Szczyt `tracemalloc` w ośmiu korpusach jest ten sam co po R41. Ze spaCy: umowa 71,9 MB, szczyt RSS 412 MB (po R41 411 MB).

## 6. Poprzeczka

| Przebieg | Kod | Wynik |
|---|---|---|
| `bash docs/audyt/poprzeczka.sh .venv312` | przed A298 | kod 0, 98% |
| ten sam skrypt, najdłuższy tor testów podzielony na dwa | `0f0febb` | kod 0: haki, `ruff check`, `ruff format`, `mypy`; **6868 przeszło, 1 pominięty** (`tesseract`), pokrycie **98%** (10 672 instrukcje, 121 niepokrytych) |

Po tym przebiegu zmieniły się tylko dokumenty; testy, które je czytają, i haki uruchomiono jeszcze raz.

## 7. Czego nie sprawdziłem

- Pythona 3.11 i 3.13, Windows, CI na GitHubie, FastPDN, zbiorów zewnętrznych, `tesseract`, prawdziwych dostawców.
- `bramka pamiec`, `niezmienniki pamiec`, `koszt` i `koszt-1mb`; z `wydajnosc` części `etapy`, `profil`, `reguly`, `skala`, `prototypy`, `kawalek`, `reszta`, `bramka` i `import`. `bramka serwer`, `prywatnosc czas`, `niezmienniki wzrost` i `wydajnosc rozmowa` szły tylko przed poprawką A298.
- Mutantów: liczb z R41 (6 z 21) nie powtórzyłem, a moich nowych linii nimi nie badałem.
- Nadmiaru na 594 plikach z `/usr` z R41: ani tamtej liczby, ani skutku moich reguł na nich.
- Prawdziwego zrzutu `pg_dump`: próby `COPY` są ułożone ręcznie według jego formatu.
