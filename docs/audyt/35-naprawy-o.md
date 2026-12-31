# R35 - naprawy partii O: strażnicy - wspólny miesiąc, słowa obok imienia, rodzina

Gałąź `audyt/0.5.2`, Python 3.12, `pl_core_news_md`. „Przed” to `3d6935e`, „po” to `bf75db5`, „stary kod” to `main` (`014bdbc`);
„przed” i „stary kod” w osobnych worktree. Dane zmyślone, testy bez sieci.

## 1. Stan przed poprawką `[odtworzone]`

`anonymize_sync`, same reguły:

| Tekst | `main` | Przed | Po |
|---|---|---|---|
| `urodzeni 12 i 14 maja 1985` | jawne | jawne | `urodzeni <DATA_URODZENIA_1>` |
| `Dnia 12 i 14 maja 1985 urodzili się Jan i Anna` | jawne | jawne „12” | cała data ukryta |
| `\| Szczepan \| Karlino \|` | Karlino jawne | Karlino ukryte | Karlino jawne |
| `\| Szczepan \| Żółw \|` | Żółw jawny | ukryty | ukryty |
| `Klient: Adam Sokół. Zaprosiliśmy Sokołów na spotkanie.` | jawne | jawne | ukryte |
| `Klient: Adam Wąż. Wężów nie było w domu.` | jawne | jawne | ukryte |
| `Klient: Adam Sokół. Jedziemy do Sokołowa.` | jawne | jawne | jawne |

## 2. Co zrobiono

| Znalezisko | Commit | Zmiana |
|---|---|---|
| A193 | `8b0fbc8` | dni przed datą biorą jej miesiąc i rok: „12 i 14 maja”, „12, 13 i 14 maja”, „12.03 i 14.05.1985”, „31 maja i 1 czerwca 1985”, także przed „urodzili się”, na liście i w kolumnie |
| A194 | `6732003`, `86cd95a` | pełny wykaz miast, listy rzeczy, miejsc, dokumentów i uwag oraz końcówki, których nazwiska prawie nie mają |
| A195 | `bf75db5` | „Sokołów” to rodzina po czasowniku, którego dopełnieniem są ludzie („zaprosiliśmy”, „wezwał”), i przy przeczeniu („nie znam Sokołów”, „Sokołów nie było”), bo miasto miałoby tam „Sokołowa” |

Decyzje, które warto znać:

- **„12 i 14 maja 1985” to jeden token, nie dwa.** Samo „12” jako zapamiętana wartość byłoby maskowane przy każdym „12” w rozmowie.
  Dalsze „12 maja 1985” i „14 maja 1985” w tym samym tekście też znikają.
- **Słowo, które nosi wiele osób, zostaje nazwiskiem**: „Góra”, „Kowal”, „Kawa”, „Sala”. Próg to 200 osób dla miast i 100 dla innych słów,
  liczony z publicznej statystyki nazwisk z rejestru PESEL (dane.gov.pl, stan na 2026-01-20). Do repozytorium nie trafiło z niej żadne nazwisko.
  Wykaz miast pochodzi z polskiej Wikipedii.
- **„Odwiedziliśmy Sokołów” i „znamy Sokołów” zostają jawne**, bo znaczą równie dobrze miasto.

## 3. Testy dowodowe `[odtworzone]`

`tests/test_detection_names_and_dates.py`, ten sam plik na trzech drzewach:

| Testy | `main` | Przed | Po |
|---|---|---|---|
| A193 | **21 failed, 13 passed** | 20 failed, 14 passed | **34 passed** |
| A194 | **45 failed, 10 passed** | 24 failed, 31 passed | **55 passed** |
| A195 | **15 failed, 18 passed** | 15 failed, 18 passed | **33 passed** |

**A194 na `main` pada z innego powodu.** Nadmiar powstał dopiero w R24, więc na `main` miasto było jawne, ale jawne było też nazwisko.
Każdy test sprawdza oba naraz. Samą poprawkę A194 pokazuje więc kolumna „przed”. Zielone na starym kodzie to głównie kontrprzykłady i testy czasu.

## 4. Nadmiar w tabelach `[odtworzone]`

`benchmarks/komorki_audytu.py`, pojedynczy wiersz, ile słów niebędących nazwiskami jest maskowanych:

| Próbka | Reguły, przed | po | spaCy, przed | po |
|---|---|---|---|---|
| pierwsza | 6 z 40 | **4** | bez zmian | bez zmian |
| druga (12 z 40 z A194) | 12 z 40 | **5** | 35 | 34 |
| trzecia, ślepa | 44 z 80 | **22** | 60 | 49 |
| nazwiska, próbka 1 i 2 | 28 i 29 z 30 | 28 i 29 | bez zmian | bez zmian |

- Zostało z drugiej próbki: „Chojna” i „Ozimek” (częste nazwiska) oraz „Wysyłka”, „Szatnia”, „Stołówka”.
  Zgodnie z uwagą w skrypcie nie dopisałem do listy słów, które znałem tylko z próbek, więc „Laptop” i „Rower” też zostają.
- **Trzecią próbkę** napisał osobny model bez wglądu w kod, po zamknięciu list. Wcześniej widziałem podobną, z której część słów
  się powtarza, więc 22 z 80 może być trochę zbyt dobrym wynikiem.
- **Ze spaCy poprawa jest mała**, bo te słowa maskuje sam model.

Policzone na pełnych danych `[policzone]`, reguła dla komórki obok imienia:

| | Przed | Po |
|---|---|---|
| nazwy miast z jednego słowa brane za nazwisko | 410 z 870 | **37** |
| pospolite słowa ze słownika spaCy brane za nazwisko | 43 366 z 57 268 | **32 168** |
| osoby, których nazwisko reguła uzna za zwykłe słowo | 1,104% | 1,123% |

Ostatni wiersz to cena: ok. 7 tysięcy osób na 38 milionów.

## 5. Wykrywanie `[odtworzone]`

| Pomiar | Przed | Po |
|---|---|---|
| `run.py --ner` | 188 ze 190, 6 nadmiarowych | wyjście identyczne |
| `run.py`, `run_agent.py`, `run_agent.py --ner` | - | wyjście identyczne |
| `proby` (ze spaCy i na regułach) | 7 nadmiarowych ze 195 masek ze spaCy | wyjście identyczne |
| `weryfikacja2 lekkie`, `weryfikacja3`, `bramka ksztalty`, `niezmienniki proby`, `formy --ner` | - | wyjście identyczne |
| `weryfikacja` | - | te same oceny |
| `niezmienniki losowe`, ziarna 1 i 2 | 13 618 tekstów, tylko inna pisownia opisana w README | 13 465 tekstów, to samo |

Złoty zbiór nie zawiera takich przypadków, dlatego poprawę widać tylko w testach i w rozdziale 4.

## 6. Czas, pamięć, mutanty `[odtworzone]`

Wersje na przemian; reguły: najlepszy z 10, spaCy: mediana z 3. Korpusy z `/tmp/korpusy`; „2000 nazwisk” z tego pliku nie jest tym samym
tekstem co w R27, więc porównuj tylko przed i po. Pamięć: `wydajnosc pamiec`, jak w R09.

| Tekst | Reguły, przed | po | spaCy, przed | po | Pamięć, przed | po |
|---|---|---|---|---|---|---|
| e-mail, 5 KB | 40 ms | 38 ms | 113 ms | 113 ms | 0,2 MB | 0,2 MB |
| umowa, 50 KB | 375 ms | 377 ms | 1029 ms | 1024 ms | 1,7 MB | 1,7 MB |
| 500 PESEL-i | 82 ms | 83 ms | 309 ms | 308 ms | 2,1 MB | 2,1 MB |
| 2000 nazwisk | 432 ms | 434 ms | 2290 ms | 2301 ms | 14,3 MB | 14,3 MB |
| proza bez danych | 308 ms | 308 ms | 852 ms | 853 ms | - | - |
| tabela, 2000 wierszy | 613 ms | 531 ms | 2626 ms | 2554 ms | - | - |

R09 podaje dla umowy 363 ms. Obecne 377 ms to wzrost z wcześniejszych rund (w R27 było 381 ms); ta runda go nie zmienia.

Mutanty tylko w liniach zmienionych w tej rundzie: przeżyło **0 z 23**; ta sama kopia bez mutacji przechodzi. Narzędzie zmienia tylko kod
w funkcjach, a większość tej rundy to wzorce i listy, więc o nich ten wynik nic nie mówi. Nie porównuje się z 16% z [08-jakosc.md](08-jakosc.md).

## 7. Poprzeczka `[odtworzone]`

`docs/audyt/poprzeczka.sh` na `bf75db5`: `ruff check .`, `ruff format --check .`, `mypy polanon` i sześć torów pytest z kodem 0;
**5815 passed, 1 skipped** (brak `tesseract`), pokrycie **98%** (9803 instrukcje, 134 pominięte; po R27 było 9760 i 133).

## 8. Otwarte i niesprawdzone

- **A202 (C, nowe):** rzadsze zapisy dwóch dat: „12 V i 14 V 1985”, „między 12 a 14 maja 1985”, „12 i 14 maja 85”.
- **Granice A195:** rodzina bez wcześniejszej osoby o tym nazwisku („Zaprosiliśmy Sokołów” jako jedyne zdanie), „znamy Sokołów”,
  „Sokołom nie podano” i „Białych nie było” zostają jawne. Po „Adam Wąż” zdanie „Wężów nie było w terrarium” traci węże.
- Dwa spotkania „12 i 14 maja 1985” zostają, bo to nie daty urodzenia.
- „Miasto Karlino” bez dwukropka (A200) nadal jest jawne: nowy wykaz miast zasila tylko regułę tabel.
- Nie uruchomiono: `weryfikacja2 ciezkie`, pozostałych części `bramka` i `wydajnosc`, zbiorów zewnętrznych, FastPDN,
  Pythona 3.11 i 3.13.
