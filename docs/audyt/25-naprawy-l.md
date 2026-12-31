# R25 - naprawy partii L: tabele, etykiety i sekrety

Gałąź `audyt/0.5.2`, Python 3.12, `pl_core_news_md`. „Przed” to `13ebb52`, „po” to `797344c`, „stary kod” to `main` (`014bdbc`);
każdy w osobnym worktree. Dane zmyślone, bez sieci.

## 1. Co zrobiono

| Znalezisko | Commit | Przyczyna i zmiana |
|---|---|---|
| A157 znacznik w tekście | `514c7e2` | nikt nie czytał znaczników. Nowy moduł `_markup.py` czyta je po kolei, bez parsera, bo w rozmowie bywa tylko kawałek strony |
| A183 HTML i atrybut | `514c7e2` | komórki HTML idą tą samą drogą co tabele Markdown. Nazwą jest też `nazwa`/`name`/`key`, `<dt>`, `<label>` i `<b>Nazwisko:</b>` |
| A183 SQL | `514c7e2` | `INSERT` łączy wartości z kolumnami, także w wielu wierszach; dochodzą `LIKE`, `IN` i `<>` |
| A183 `customXml` | `db3f578` | etykietę dawała tylko nazwa elementu; teraz także jego atrybut |
| A185 dłuższe zdanie | `da3573d` | reguła dopuszczała tylko „hasło do X brzmi”. Teraz do sześciu słów i dopisek w nawiasie |
| A196 (nowe) | `514c7e2` | w `<b>Hasło:</b> Zima2026!` maskowany był `</b>`, a hasło wychodziło jawnie |

`797344c` usuwa koszt tych reguł w zwykłym tekście: pierwsza wersja spowalniała go o 4-7%.

## 2. Testy dowodowe `[odtworzone]`

| Testy | Stary kod | Po |
|---|---|---|
| `test_markup_and_sql.py`, `test_passwords_said_at_length.py` | **79 failed, 58 passed** | **137 passed** |
| `test_docs_unread.py -k a183` | **5 failed** | **5 passed** |

Czerwone na starym kodzie: A157 17, A183 29, A185 29, A196 4. Zielone to kontrprzykłady i testy czasu; dwa
kontrprzykłady były czerwone, bo stary kod maskował `</b>` i „(tymczasowe)”.

## 3. Wykrywanie `[odtworzone]`

| Pomiar | Przed | Po |
|---|---|---|
| `run.py --ner` | 188 ze 190, 6 nadmiarowych | wyjście identyczne |
| `run.py`, `run_agent.py --ner` | - | wyjście identyczne |
| `proby`, części `proby`, `nadmiar`, `macierze` | - | wyjście identyczne |
| `weryfikacja3`: inny wynik niż ok | 13 ze 139 | **9** ze 139 |
| `weryfikacja2 lekkie`: inny wynik niż ok | 3 ze 146 | 3 ze 146 |
| `weryfikacja`, `niezmienniki proby`, `bramka ksztalty` | - | wyjście identyczne |

Te zbiory prawie nie mają znaczników, więc nie mówią nic o nadmiarze w HTML-u. Dlatego osobno: 146 plików HTML, XML i TSX z `/usr`
i katalogu domowego tej maszyny, do 20 tys. znaków z każdego, razem 1,32 mln, same reguły. Zamaskowanych wartości było 253, jest **222**: jedna zmieniła tylko
granicę, żadna inna nie doszła, a znikły kawałki stron typu `Files</a></li>` brane za hasło. To głównie dokumentacja po angielsku;
polskich formularzy w tej próbce nie ma.

## 4. Czas, pamięć, mutanty `[odtworzone]`

Same reguły, najlepszy z 9 pomiarów, wersje na przemian. R09 to liczby z [09-wydajnosc.md](09-wydajnosc.md).

| Tekst | R09 | Przed | Po | Pamięć przed | po |
|---|---|---|---|---|---|
| e-mail, 5 KB | 38 ms | 37 ms | 37 ms | 0,25 MB | 0,21 MB |
| umowa, 50 KB | 363 ms | 373 ms | 371 ms | 1,6 MB | 1,6 MB |
| 500 nazwisk | - | 101 ms | 101 ms | 4,0 MB | 4,0 MB |
| 2000 nazwisk | - | 430 ms | 429 ms | 14,1 MB | 14,1 MB |
| proza bez danych | 322 ms | 307 ms | 307 ms | 1,5 MB | 1,5 MB |
| tabela HTML, 50 KB | - | 430 ms | 502 ms | 2,3 MB | 3,0 MB |
| `INSERT` z 1900 wierszami | - | 325 ms | 480 ms | 2,3 MB | 3,1 MB |

- Zwykły tekst kosztuje tyle co przed rundą. Umowa jest o 2% powyżej liczby z R09, tak samo na kodzie sprzed rundy.
- **HTML jest wolniejszy o 17%, a duży `INSERT` o 47%**: to cena czytania każdej wartości.
- Czasów list nazwisk nie zestawiam z R09: wyszły dużo niższe także przed zmianą, więc pomiar nie jest porównywalny.
- Czasu ze spaCy w tej rundzie nie mierzono.

Mutanty w `_tables`, `secrets`, `_fields` i `_markup`, testy ośmiu plików, po 150 s: przed ocalało 54 ze 167 (32%), po **54 z 216 (25%)**,
w tym `_markup.py` 10 z 61. Próbki są losowe i różne. Ocalałe w `_markup.py` to głównie granice długości; na element pusty i niezamykany
dopisano potem testy, bez powtórki mutantów.

## 5. Poprzeczka `[odtworzone]`

`docs/audyt/poprzeczka.sh` w czystym worktree na ostatnim commicie z testami: `ruff check .`, `ruff format --check .`, `mypy polanon` i wszystkie sześć torów
pytest z kodem 0; **5478 passed, 1 skipped** (brak `tesseract`), pokrycie **98%** (9592 instrukcje, 140 pominiętych).

## 6. Otwarte i niesprawdzone

- **A197 (B):** element bez zamknięcia, nazwa tylko w `id`, litery jako encje, znacznik wewnątrz wartości JSON, `INSERT` bez listy kolumn,
  `SELECT 'Żółw' AS nazwisko` i komórki HTML „imię, nazwisko” bez nagłówka.
- **A198 (C):** „Hasło tymczasowe do konta brzmi: zimowysen” zostaje: bez cyfry i symbolu wygląda jak hasło kampanii.
- Świadomy nadmiar: `<password>Wpisz hasło</password>` w pliku tłumaczeń jest maskowane, tak samo jak w JSON-ie.
- Nie uruchomiono: `weryfikacja2 ciezkie`, `niezmienniki losowe`, pozostałych części `bramka` i `wydajnosc`, zbiorów zewnętrznych, FastPDN,
  Pythona 3.11 i 3.13.
