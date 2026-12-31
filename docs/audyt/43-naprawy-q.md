# R43 - naprawy partii Q: imiona, luki w testach, CI, koszt

Gałąź `audyt/0.5.2`, Python 3.12, `pl_core_news_md`. „Przed” to `4776f42`, „po” to `f5f72ac`, `main` to `014bdbc` (= v0.5.2); każdy w osobnym worktree.
Dane zmyślone, bez sieci. Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## 1. Wynik

| Pozycja | Stan zastany | Teraz | Commit |
|---|---|---|---|
| A213 imię będące słowem | otwarte, 31 z 33 imion jawnych | 0 z 33 | `0d61505`, `f5f72ac` |
| A105 mapowanie między DOCX | otwarte | test, mutant złapany | `95c52c0` |
| A106 lista w `/v1/responses` | naprawione w R28 | potwierdzone mutacją, bez zmian | - |
| A108 ocalałe mutanty | otwarte | na świeżej próbie 21% → 18%, po drugiej serii testów 13% | `4bb5361`, `8801b8b`, `5907402` |
| A109 extra `arbiter` w CI | naprawione w R32 | potwierdzone mutacją, bez zmian | - |
| A110 wydanie bez testów | naprawione w R32 | potwierdzone; `twine check` ma teraz strażnika | `0d64e64` |
| A30 czas kwadratowy | otwarte, 6,95 s | 1,48 s, wzrost liniowy | `ef48f29` |

**Cel „żadnej otwartej pozycji B” nie jest spełniony.** Lista z zakresu jest zamknięta, ale w `ZNALEZISKA.md` jest jeszcze pięć otwartych B, których na niej nie było:

| Pozycja | Co | Czego trzeba |
|---|---|---|
| A287 | testy nie pilnują części warunków w `leaks.py`, `turn.py`, `keyfile.py` | testów, jak w A108 |
| A260 | średnik na końcu wiersza CSV wyłącza czytanie kolumn, nazwisko wychodzi jawnie | poprawki i pomiaru |
| A255 | częste zapisy numerów po etykiecie jawne („Polisa: ...”) | poprawki i pomiaru |
| A228 | `"customer_id": 88120034` jawne | pomiaru na agencie, bo klucz nosi też identyfikatory techniczne |
| A236 | literówka w liście typów pomijana po cichu | decyzji właściciela |

## 2. A213: imię, które jest też słowem

Obok takiego imienia musi stać nazwisko z listy 332 nazwisk bez typowej końcówki (`polanon/guards/_noun_surnames.py`, ułożona ręcznie), zapisane wielką literą i w zgodnym przypadku. Sama wielka litera nie wystarcza.

| Tekst | Przed | Po |
|---|---|---|
| `Klient: Maja Żółw`, `Klient: Żółw Maja`, `MAJA ŻÓŁW` | jawne | `<OSOBA_1>` |
| `umowa Róży Żółw`, `dla Maksa Żółwia` | jawne | ukryte |
| `Anna Maja Żółw` | `<OSOBA_1> Żółw` | `<OSOBA_1>` |
| `\| Maja \| Żółw \|` | jawne | ukryte oba |
| „Maja to imię”, „maja rację”, „Klient: Maja”, „od 1 maja Kos”, „Pola Formularza”, „Malina Lipa”, „MARKA KOZŁA” | zostaje | zostaje |

- Test: `tests/test_names_that_are_words.py`. Bez testu samej listy: 43 porażki na `main`, 41 przed rundą, 0 teraz.
- **Pierwsza wersja miała regres:** „MARKA KOZŁA” była maskowana. Złapał to istniejący test A184 w poprzeczce; poprawka w `f5f72ac`.
- Zostaje jawne (A301, waga C): nazwisko spoza listy („Maja Brzechwa”), nazwisko w następnym wierszu, „Sylwestrowi Żółwiowi”.
- Nadmiar: „ul. 1 Maja Kos” maskuje „Maja Kos”, tak jak wcześniej „ul. 3 Maja Zając”.

| Pomiar | Przed | Po |
|---|---|---|
| `run.py` | 182 ze 190, 0 nadmiarowych | identycznie |
| `run.py --ner` | 189 ze 190, 6 nadmiarowych | identycznie |
| `run_agent.py`, `--ner` | wyjście wzorcowe | identycznie |
| `proby` z modelem i bez (jawne, nadmiar) | wyjście wzorcowe | identycznie |
| `weryfikacja4`, inne niż ok | 24 z 251 | **23** (A213) |
| `weryfikacja3`, `5`, `6`, `komorki`, `niezmienniki proby` i `formy` | wyjście wzorcowe | identycznie |
| `bramka ksztalty`, `pola`, `strumien`, `bledy`; `prywatnosc komunikaty`, `raport`, `polityka`, `pseudonimy`; `weryfikacja2` | wyjście wzorcowe | identycznie poza czasem i kolejnością ostrzeżeń |
| `niezmienniki losowe`, 5449 tekstów | bez złamanych niezmienników | bez złamanych; inna pisownia (dozwolona w README) 381 → 398, bo „MAREK ZIMA” jest teraz maskowane |
| 19 646 polskich komunikatów programów (`.mo`), strażnik imion | 207 trafień | 207, te same (pomiar przed `f5f72ac`, który tylko zwęża regułę) |

## 3. A30: czas kwadratowy

Dwa miejsca przeglądały wszystkie osoby: `_TokenAllocator._surname` dla każdego samotnego nazwiska i `logins_of` dla każdego słowa. Teraz oba szukają w słowniku.

| `niezmienniki wzrost` | Przed | Po |
|---|---|---|
| 500 osób i ich nazwiska | 0,64 s | 0,36 s |
| 1000 | 1,84 s | 0,69 s |
| 2000 (74 KB) | **6,95 s** | **1,48 s** |
| ta sama proza, 2000 osób w mapowaniu | 1,71 s | 1,14 s |

- **Wynik ten sam:** 5920 tekstów losowych rozmów z loginami, porównane maski, mapowania, zakresy, `known_values_in`, `mask_known_values` i `logins_of`: jednakowe odciski przed A30 i po.
- Test: `tests/test_many_people.py` liczy wywołania, nie czas. Trzy przypadki czerwone na starym kodzie.

Zwykłe korpusy, same reguły, najlepszy przebieg, wersje na przemian, dwie serie:

| Korpus | Przed | Po |
|---|---|---|
| czat | 9,1 ms | 9,1 ms |
| e-mail | 36,0 ms | 36,3 ms |
| umowa | 345 ms | 346 ms |
| cv+zalacznik | 1365 ms | 1372 ms |
| 500 PESEL | 85,4 ms | 85,4 ms |
| 500 / 2000 nazwisk | 220 / 935 ms | 218 / 925 ms |
| proza bez danych | 266 ms | 268 ms |

Szczyt pamięci (`wydajnosc pamiec`, same reguły) jest identyczny we wszystkich korpusach. `wydajnosc ciagi` pokazuje te same wzorce co przed rundą; przy progu 0,3 s wahają się o setne sekundy, bo obie wersje szły naraz.

## 4. Mutacje

| Pozycja | Co zepsute w kopii | Kto to łapie |
|---|---|---|
| A105 | `_segments.py:94`: `mapping or {}` na `mapping and {}` | tylko nowy `test_a105_a_second_docx_goes_on_with_the_mapping_of_the_first` |
| A106 | `payloads.py`, lista w `output`: `is not None` na `is None` | m.in. `test_every_item_of_a_responses_request_is_masked_and_sealed_ones_pass` |
| A109 | zadanie `arbiter` bez extra `arbiter` | `test_ci_runs_the_hooks_the_arbiter_and_every_week` |
| A110 | `pypi` bez `tests` w `needs` | `test_nothing_is_published_before_the_tests_pass` |
| A110 | zadanie `alone` bez instalacji i próby pakietu | `test_the_packages_are_tried_alone_on_every_python_and_system` |
| A110 | `ci.yml` bez `twine check` | **nikt**; teraz `test_a110_what_pypi_reads_is_checked_before_it_is_published` |

Workflow nie zmieniłem: `release.yml` woła cały `ci.yml`, a `pypi` czeka na niego i na `check`. Wczytywanie tokenizera i ONNX sprawdza `tests/test_arbiter_runtime.py` na prawdziwych pakietach (2 testy przechodzą).

### A108 `mutanty_audytu.py`

| Próba | Przed | Po |
|---|---|---|
| `--seed 80 --only docs` | 41 ze 144 przeżyło (28%) | 19 ze 144 (13%) |
| `--seed 8`, bez dokumentów | 12 z 70 (17%) | 4 z 70 (6%) |
| `--seed 43 --only docs`, **zanim pisałem testy pod nią** | 19 z 89 (21%) | **16 z 89 (18%)** |
| ta sama próbka 43 po drugiej serii testów | 19 z 89 (21%) | 12 z 89 (13%) |

- W dwóch pierwszych wierszach „po” to ci sami mutanci: ocalałych przyłożono do nowych testów, zabitych nie powtarzano, bo testów tylko przybyło. Testy pisałem pod tę próbkę, więc **miarą ogólną jest trzeci wiersz: poprawa jest realna, ale mała.** Nowe testy zamykają konkretne luki, a nie całe zjawisko.
- Próby są krótsze niż w R40 (354 i 248 mutantów), procentów nie należy porównywać wprost.
- Co psuły złapane mutanty: zgubiony tekst między wartościami w dwóch fragmentach DOCX, PESEL rozcięty usuniętym tekstem, komentarz zostający w kopii, wynik formuły zapisany jako `5.08E10`, nazwisko z dwóch liter, klient HTTP sędziego zamykany nie temu, kto go otworzył.
- **Z dwóch pierwszych próbek zostają 23.** Większość to przesunięte granice (`>` i `>=`). Znaczyć może pięć: `_formulas.py:68` i `:284`, `_ooxml.py:360`, `extract.py:389`, `allowlist.py:333` `[z kodu]`.

## 5. Poprzeczka

`bash docs/audyt/poprzeczka.sh .venv312` na `f5f72ac`: kod 0. Haki, `ruff check`, `ruff format`, `mypy` czyste; **6967 testów przeszło, 1 pominięty** (`tesseract`), pokrycie **98%** (10 720 instrukcji, 116 niepokrytych; po R42 było 121).
Po tym przebiegu doszły cztery testy (`5907402`) i dokumenty; uruchomiono ponownie testy, które je czytają, `ruff`, `mypy` i haki.

## 6. Czego nie sprawdziłem

- CI na GitHubie: workflow czytałem i psułem w kopii, żaden nie był uruchomiony.
- Pythona 3.11 i 3.13, Windows, `tesseract`, FastPDN, zbiorów zewnętrznych, prawdziwych dostawców.
- Czasu i pamięci ze spaCy oraz `wydajnosc wzorce`: runda dodaje jeden wzorzec, `[^a-z]`, bez powtórzeń.
- `bramka` w częściach `naglowki`, `sciezki`, `klucze`, `serwer`, `pamiec`; `prywatnosc` w częściach `klucz` i `czas`; `niezmienniki pamiec`, `watki` i `koszt`.
- Listy nazwisk wobec rejestru PESEL: ułożona z pamięci, bez liczby osób przy nazwisku.
