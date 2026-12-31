# R36 - ulepszenia II: dokumenty tożsamości, adresy zagraniczne, pisma spółek

Gałąź `audyt/0.5.2`, Python 3.12.14, spaCy 3.8, `pl_core_news_md`. „Przed” to `571a63f`, „po” to `afbfa8d` (reguły: `edffdb0` i `7283383`), `main` to `014bdbc`.
Dane zmyślone, bez sieci. Wszystkie liczby `[odtworzone]`, o ile nie zaznaczono inaczej. Znaleziska A262-A266 w [ZNALEZISKA.md](ZNALEZISKA.md).

**Nowych typów encji nie ma.** Paszport, prawo jazdy, dowód, KRS, REGON i NIP miały już typy, a dokumenty obce dostały `NR_DOKUMENTU` w R30.
Brakowało zapisów: numeru dalej w zdaniu, adresów spoza Niemiec, Wielkiej Brytanii i USA, odpisu KRS i pieczęci. Runda dodaje reguły i przypadki, nie typy.

## 1. Wynik

Wartości zamaskowane w całości / częściowo / zakresy nadmiarowe. Powtórzenie: `.venv312/bin/python benchmarks/run.py --set ZBIÓR [--ner]`.

| Zbiór | Same reguły: przed | po | Ze spaCy: przed | po |
|---|---|---|---|---|
| `core`, 190 wartości | 182 / 0 / 0 | 182 / 0 / 0 | 189 / 0 / 6 | 189 / 0 / 6 |
| `identifiers`, 112 | 112 / 0 / 0 | 112 / 0 / 0 | 112 / 0 / 9 | 112 / 0 / 9 |
| `blind`, 56 | 55 / 0 / 1 | 55 / 0 / 1 | 56 / 0 / 3 | 56 / 0 / 3 |
| `plain`, bez danych | 0 nadmiarowych | 0 | 8 | 8 |
| **nowy** `documents`: 3 dokumenty, 189 | 121 / 1 / 1 | **189 / 0 / 0** | 136 / 6 / 18 | **189 / 0 / 18** |
| **nowy** `documents_blind`: 3 dokumenty, 257 | 181 / 10 / 1 | **215 / 7 / 1** | 210 / 13 / 29 | **234 / 7 / 29** |
| **nowy** `documents_plain`: 2 dokumenty, bez danych | 2 nadmiarowe | **1** | 17 | **16** |
| agent, 9 dotychczasowych wywołań, 284 wystąpienia: wycieki / zbędne użycia | 26 / 0 | 26 / 0 | 2 / 6 | 2 / 6 |
| **nowe** wywołanie agenta `papiery`, 33 wystąpienia | 17 / 0 | **2 / 0** | 13 / 1 | **0 / 1** |
| agent razem, 317 | 43 / 0 | **28 / 0** | 15 / 7 | **2 / 7** |

- Przypadków jest więcej: 8 dokumentów i 446 oznaczonych wystąpień obok dotychczasowych 25 i 358 `[policzone]`.
- Dziewięć dotychczasowych wywołań agenta daje ten sam wynik co do znaku. Dziesiąte pisałem, znając reguły, więc jak `documents` jest testem regresji, nie miarą skuteczności.
- Próg zbędnych użyć w teście agenta podniosłem z 6 do 7, a w trybie `paranoid` z 423 do 462: tyle dokłada nowe wywołanie. Ze spaCy przed zmianą było tyle samo.
- `proby`, `komorki`, `bramka ksztalty`: wyjście identyczne. `weryfikacja5`: wyników innych niż `ok` było 53 ze 195, jest 45.
- Nadmiar ze spaCy w nowych zbiorach (18, 29, 16) pochodzi z modelu i nie wzrósł.

**Jak czytać te liczby.** 100% w `documents` nic nie mówi o skuteczności: na tych dokumentach pisałem reguły. Miarą jest `documents_blind`: napisał go osobny
model bez wglądu w kod, a ja przeczytałem go dopiero po zamrożeniu reguł. Wynik w chwili zamrożenia to 212 z 257; 215 daje poprawka błędu, który wykrył mój własny test
(litera „w” po numerze domu), a nie ten zbiór. Autorem też jest model językowy, więc to nadal nie jest wynik na prawdziwych pismach.
Data urodzenia, której autor nie oznaczył, liczy się tam jako jeden zakres nadmiarowy; zbioru nie poprawiałem.

## 2. Co doszło

| Zmiana | Gdzie |
|---|---|
| Numer dowodu, paszportu i prawa jazdy po słowach pośrodku; dokumenty obce po „paszport obywatela ...”, „Reisepass”, „passeport”, „identity document”; „prawko”, blankiet, numery brytyjskie i amerykańskie | `_labelled_numbers.py` |
| KRS po „KRS, numer” i „numer w rejestrze przedsiębiorców”; „KRS/NIP: ... / ...”; „N I P”; sygnatura akt rejestrowych | `_labelled_numbers.py` |
| Adresy z większości Europy, Irlandii i Kanady; kod przed ulicą; ulica wersalikami; hrabstwo między miastem a kodem | `_foreign_addresses.py` |
| Formy prawne wersalikami („SPÓŁKA AKCYJNA”); firma na górze pieczęci lub nagłówka | `company_pl.py` |
| Siedziba i adres z odpisu KRS; miejscowość w wierszu „Kielce, dnia ...” | `recognizers_pl.py` |
| Czas liniowy reguły prawa jazdy (A261): 32 KB w 0,14 s zamiast 4,0 s | `recognizers_pl.py` |

## 3. Testy dowodowe

`tests/test_identifiers_r36.py`, ten sam plik na trzech drzewach:

| `main` | Przed | Po |
|---|---|---|
| **70 failed, 32 passed** | 57 failed, 45 passed | **102 passed** |

Na `main` 14 z tych porażek to testy czasu, które padają, bo importują moduły dodane w R30; nic nie mówią o wykrywaniu. Zielone na starym kodzie to głównie kontrprzykłady.

## 4. Nadmiar

- **Szeroka próba:** 26 403 napisy z testów, kodu i dokumentacji, stary kod wobec nowego, same reguły. Zmieniło się 14, wszystkie zgodnie z zamiarem.
- 66 trudnych zdań („Hala 14, 110 00 Kč”, „Paszport techniczny maszyny nr ...”): nadmiar w 4 na starym kodzie, w 3 teraz, wszystkie trzy stare. Nowe, które to znalazło, są poprawione; ostatni, „Case number is 12000 higher”, w `7283383`.
- Pierwsza wersja miała trzy regresje, które znalazły istniejące testy: czas kwadratowy przy długim ciągu spacji, „Radom 12.03.2026” i kod `P-1100-053` ukryty w części. Poprawione.

## 5. Czas, pamięć, mutanty

Reguły, najlepszy z 3 przebiegów na przemian, ms:

| Korpus | Przed | Po | Zmiana |
|---|---|---|---|
| czat | 8,4 | 8,4 | -0,5% |
| email | 34,2 | 34,3 | +0,3% |
| umowa | 336,6 | 336,0 | -0,2% |
| cv+zalacznik | 1350,0 | 1349,5 | 0,0% |
| 500 PESEL | 75,0 | 75,5 | +0,8% |
| 500 nazwisk | 91,3 | 88,7 | -2,8% |
| 2000 nazwisk | 392,8 | 380,6 | -3,1% |
| proza bez danych | 263,8 | 264,4 | +0,3% |

Pierwsza wersja była wolniejsza o 1-12%. Pomogły sita, które najpierw szukają kawałka etykiety; dostały je też dwie stare reguły firm („Bank SA”).
Ze spaCy różnice w pięciu korpusach wynoszą od -2,1% do +0,1%. Szczyt pamięci w `wydajnosc pamiec` był identyczny we wszystkich ośmiu korpusach. Czas ze spaCy, pamięć i mutanty mierzyłem przed `7283383` (jeden warunek w jednym wzorcu).

Mutanty w liniach zmienionych w tej rundzie: przeżyły **4 z 48** (8%; w R08 cała próbka 16%). Dwa z nich zmieniają tylko szybkość, dla dwóch dopisałem potem test.
Pierwszy przebieg dał 16 z 58; brakujące testy dopisane, zbędne warunki usunięte. Narzędzie nie psuje wyrażeń regularnych, a to z nich składa się większość tej rundy.

## 6. Poprzeczka

`bash docs/audyt/poprzeczka.sh .venv312` na kodzie z `afbfa8d`: kod 0 w każdym kroku.

| `ruff check` | `ruff format --check` | `mypy polanon` | `pytest` | Pokrycie |
|---|---|---|---|---|
| kod 0 | kod 0 | kod 0 | 6339 passed, 1 skipped (brak `tesseract`) | **98%** (120 z 10 417 instrukcji niepokrytych) |

W [08-jakosc.md](08-jakosc.md) pokrycie to 98%, a `run.py` i `run_agent.py` nie spadły.

## 7. Otwarte i niesprawdzone

- **A262-A265:** czego brakuje w `documents_blind`: nazwiska po obcych etykietach, rzadsze zapisy adresów, dokumentów i firm. Nie poprawiałem ich, żeby zbiór pozostał ślepy.
- **A266:** nadmiar „WKR 604218” (kształt dowodu), taki sam na `main`.
- A255 i A256 zamknięte w części, A257 bez zmian w `weryfikacja5`; co zostało, stoi przy pozycjach.
- Nie uruchomiono: `weryfikacja2 ciezkie`, pozostałych części `bramka` i `wydajnosc`, Presidio, arbitra (FastPDN), zbiorów zewnętrznych, Pythona 3.11 i 3.13.
