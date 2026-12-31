# R24 - naprawy partii K: nazwiska i daty urodzenia

Gałąź `audyt/0.5.2`, Python 3.12, `pl_core_news_md`. „Przed” to `eb83aa5`, „po” to `4a06fc8`, „stary kod” to `main` (`014bdbc`);
każdy w osobnym worktree. Dane zmyślone, bez sieci.

## 1. Co zrobiono

| Znalezisko | Commit | Przyczyna i zmiana |
|---|---|---|
| A156 data przed słowem | `44bcdb2` | reguła szukała daty tylko za etykietą. Teraz także przed „urodził się”, „przyszła na świat”, „(data urodzenia)” i „to data urodzenia” |
| A182 druga data, lista | `44bcdb2` | „urodzeni” nie było żadną etykietą, więc jawna była też **pierwsza** data. Dopisane słowo, kolejne daty po „i”, „oraz” i przecinku oraz lista z punktorami |
| A184 „Białej” | `3d49611` | nazwisko na -a odmieniało się tylko jak „Duda”. Doszła odmiana przymiotnikowa, w obie strony, i „Nowakowej” |
| A184 „DLA MARKA KOZŁA” | `3d49611` | „marka” to też rzeczownik. Po słowie z dopełniaczem („dla”, „wniosek”) byłoby „marki”, więc to Marek; tylko z nazwiskiem obok |
| A184 „Wężów” | `3d49611` | liczba mnoga była pominięta celowo, bo „Sokołów” to miasto. Teraz rozstrzyga słowo przed nią: „u Sokołów” to rodzina, „przez Sokołów” i „w Kurowie” zostaje |
| A155 komórka | `39530e0`, `4e035aa` | jedno słowo z wielkiej litery obok imienia jest nazwiskiem, chyba że nagłówek, lista miast, działów i zawodów albo reszta kolumny mówi co innego |

`f74d8f9` i `15bb0ee` zmniejszają koszt A184. Zmieniony jest jeden stary test: oczekiwał, że „Nowakowa” nie ma żadnych innych form.

## 2. Testy dowodowe `[odtworzone]`

`tests/test_detection_names_and_dates.py`, 199 przypadków, ten sam plik na obu drzewach:

| Drzewo | Wynik | A155 | A156 | A182 | A184 |
|---|---|---|---|---|---|
| `main` | **75 failed, 124 passed** | 20 czerwonych | 9 | 26 | 20 |
| gałąź | **199 passed** | 0 | 0 | 0 | 0 |

Zielone na `main` to kontrprzykłady (miasta, działy, inne daty, marka, zwierzę) i cztery testy czasu.

## 3. Wykrywanie `[odtworzone]`

| Pomiar | Przed | Po |
|---|---|---|
| `run.py --ner` | 188 ze 190, 6 nadmiarowych | wyjście identyczne |
| `run.py`, `run_agent.py --ner` | - | wyjście identyczne |
| `proby`: dobrze / nadmiar / przeciek / część | 89 / 21 / 3 / 3 | **90** / 21 / 3 / **2** |
| `proby --czesc macierze` | - | wyjście identyczne |
| `weryfikacja3`: inny wynik niż ok | 16 ze 139 | **13** ze 139 |
| `weryfikacja2 lekkie`: inny wynik niż ok | 3 ze 146 | 3 ze 146 |
| `weryfikacja`, `niezmienniki proby`, `formy --ner`, `bramka ksztalty` | - | bez zmian |

`niezmienniki losowe` daje te same klasy wyników; liczba tekstów zależy od obciążenia maszyny. Z A187 zniknęło „Wichrowscy”.

## 4. Koszt A155: co ginie niepotrzebnie `[odtworzone]`

„| Szczepan | Żółw |” i „| Szczepan | Karlino |” różni tylko wiedza o świecie. `benchmarks/komorki_audytu.py` sprawdza po 40 słów, które
nie są nazwiskami, i po 30 nazwisk; tu pojedynczy wiersz:

| Zamaskowane | Reguły, przed | Reguły, po | spaCy, przed | spaCy, po |
|---|---|---|---|---|
| nazwiska, próbka 1 i 2 | 4 i 10 z 30 | **28 i 29** | 23 i 26 | 28 i 30 |
| inne słowa, próbka 1 i 2 | 0 i 2 z 40 | **6 i 12** | 31 i 33 | 32 i 35 |

- **Bez modelu to realny wzrost nadmiaru** (A194). Model maskował większość tych słów już wcześniej.
- Pierwsza wersja (`39530e0`) maskowała 23 z 40 słów próbki 1. Po tym wyniku lista objęła miasta powiatowe, a wzorzec więcej końcówek,
  więc próbka 1 nie jest już niezależna. Próbkę 2 ułożono przed tą zmianą, ale ten sam autor znał obie; jej 12 z 40 jest bliższe prawdy.
- Jedno znane miasto w kolumnie wyłącza regułę dla całej kolumny, chyba że rozpoznanych nazwisk jest w niej co najmniej tyle samo.
  Obok jednego „Radom” niewykryty „Żółw” zostaje więc jawny.

## 5. Czas, pamięć, mutanty `[odtworzone]`

Same reguły, najlepszy z 5 przebiegów, wersje na przemian; pamięć z `wydajnosc pamiec`. R09 to liczby z [09-wydajnosc.md](09-wydajnosc.md).

| Korpus | R09 | Przed | Po | Pamięć: R09 | przed | po |
|---|---|---|---|---|---|---|
| e-mail, 5 KB | 38 ms | 37 ms | 39 ms | 0,2 MB | 0,2 MB | 0,2 MB |
| umowa, 50 KB | 363 ms | 368 ms | 378 ms | 1,6 MB | 1,6 MB | 1,7 MB |
| 500 nazwisk | 265 ms | 226 ms | 230 ms | 3,8 MB | 3,9 MB | 4,0 MB |
| 2000 nazwisk | 1,12 s | 0,95 s | 0,98 s | 13,5 MB | 13,9 MB | 14,3 MB |
| proza bez danych | 322 ms | 299-306 ms | 318-329 ms | 1,5 MB | 1,5 MB | 1,5 MB |

Jest wolniej o 2-8% i do 3% więcej pamięci: nowe reguły czytają każdy tekst, a nazwisko ma więcej form. Umowa jest o 4% powyżej liczby z R09,
z czego ok. 3% to ta runda. Ze spaCy (na `39530e0`, przed przyspieszeniem): umowa 1026 -> 1042 ms, 2000 nazwisk 2,16 -> 2,25 s.

Mutanty tylko w czterech zmienionych plikach (`names_pl`, `recognizers_pl`, `_tables`, `_known_parts`), z testami tych plików, więc wynik nie
porównuje się wprost z 16% z R08: przed 40 ze 165 (24%), po 38 ze 142 (27%), na `f74d8f9`. Próbki są losowe i różne, a połowa ocalałych leży
w `_tables.py`, w kodzie sprzed tej rundy. Jeden ocalały w nowym kodzie był zbędnym warunkiem: usunięty, a zamianę pilnuje teraz test.

## 6. Poprzeczka `[odtworzone]`

`docs/audyt/poprzeczka.sh` w czystym worktree na `4a06fc8`: `ruff check .`, `ruff format --check .`, `mypy polanon` i wszystkie sześć torów
pytest z kodem 0; **5336 passed, 1 skipped** (brak `tesseract`), pokrycie **98%** (9341 instrukcji, 139 pominiętych).

## 7. Otwarte i niesprawdzone

- **A193 (B):** „urodzeni 12 i 14 maja 1985” wychodzi jawnie, także na `main`.
- **A194 (C):** nadmiar w tabelach bez nagłówka, rozdział 4.
- **A195 (C):** „Zaprosiliśmy Sokołów” i „Wężów nie było” zostają: bez słowa przed nimi to równie dobrze miasto i zwierzęta.
- Świadome granice: nazwisko z dwóch słów w komórce bez nagłówka („Żółw Wichura”), wiersz ze spacją po przecinku („Szczepan, Żółw, 600”)
  i samo „od Marka” zostają jawne przy samych regułach.
- Nie uruchomiono: `weryfikacja2 ciezkie`, pozostałych części `bramka` i `wydajnosc`, zbiorów zewnętrznych, FastPDN, Pythona 3.11 i 3.13.
- Do złotego zbioru (`benchmarks/gold`) nic nie dopisano, żeby liczby przed i po dały się porównać.
