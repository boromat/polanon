# R40 - weryfikacja VI (niezależna): ulepszenia z R36-R39

Stan na 26 grudnia 2026, gałąź `audyt/0.5.2`, badany kod `f4c617e`. „Przed” to `571a63f`, czyli kod sprzed R36, a `main` to `014bdbc` (`v0.5.2`). Python 3.12.14, spaCy 3.8.
Dane zmyślone, bez sieci. Wszystkie wersje mierzyły te same, dzisiejsze skrypty z `benchmarks/`. Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej. Runda nie zmienia kodu biblioteki.

## Wynik

- **Ulepszenia R36-R39 są w repo i działają.** Liczby wykrywania z R36 odtworzyłem co do sztuki, nic nie spadło, poprzeczka przechodzi.
- **Czas i pamięć nie wzrosły wobec stanu sprzed R36**, z jednym wyjątkiem: lista 500 PESEL-i na samych regułach trwa o ok. 2,5% dłużej (ok. 2 ms).
- **Wobec `main` maskowanie jest jednak wolniejsze: reguły na tekstach z danymi o 4-13%, ze spaCy o 6-10%** (A285). Wcześniejsze rundy porównywały się tylko z poprzednią i tego nie napisały.
- A106 było już naprawione (`2cda0c0`, R28), a raport miał je za otwarte. Poprawione. A105 i A107 są nadal otwarte.
- **Mutanty: w plikach dokumentów lepiej niż w R08 (24% ocalałych zamiast 31%), w pozostałych tak samo (14% i 13%), ale w plikach ważnych dla prywatności gorzej: 20 ze 158 wobec 0 z 42** (A287).
  Luki pochodzą z napraw z R10-R22, nie z R36-R39.
- Nowe znaleziska: A285 (C), A286 (C) i A287 (B).

## 1. Commity

Przed rundą drzewo było czyste. Między `571a63f` a `f4c617e` jest 22 commitów:

| Runda | Commity | Główne pliki |
|---|---|---|
| R36 | `edffdb0`, `b79fa50`, `7283383`, `afbfa8d`, `98aaef0` | `guards/_labelled_numbers.py`, `_foreign_addresses.py`, `company_pl.py`, `recognizers_pl.py`; `benchmarks/gold/documents/`, `agent_corpus.py`; `tests/test_identifiers_r36.py` |
| R37 | `585cc93`, `32c5814`, `c1a392c`, `f1eb5d9`, `2b10898`, `2163188`, `03bced8`, `0752789`, `22a6691`, `231030f` | `types.py`, `_detection.py`, `turn.py`, `docs/mask.py`; oba README, `llms.txt`, `docs/EXTENSION_API.md`, `examples/`; `tests/test_docs_examples.py`, `test_error_context.py` |
| R38 | `5225b4e`, `3100ef8`, `607ec50`, `afd6430` | `.github/workflows/ci.yml`, `.github/smoke.py`, `.pre-commit-config.yaml`, `pyproject.toml`, `poprzeczka.sh`; `tests/test_workflows.py` |
| R39 | `4d05709`, `2afe90f`, `f4c617e` | `docs/ocr.py`, `turn.py`, `types.py`, `__init__.py`; `tests/test_api_stability.py` |

Wszystkie 124 sha cytowane w ZNALEZISKA.md przy „naprawione w” są na gałęzi. `main` = `origin/main` = `v0.5.2`, bez nowych tagów, wersja nadal `0.5.2`.

## 2. Poprzeczka

`bash docs/audyt/poprzeczka.sh .venv312`, kod wyjścia 0, 2 min 50 s:

| Krok | Wynik |
|---|---|
| haki `pre-commit`, `ruff check .`, `ruff format --check .`, `mypy polanon` | kod 0 w każdym |
| `pytest`, 6 torów | **6475 przeszło**, 1 pominięty (brak `tesseract`) |
| pokrycie, próg 90% | **98%** (10 463 instrukcje, 118 niepokrytych) |

## 3. Wykrywanie

Wartości zamaskowane w całości / częściowo / zakresy nadmiarowe:

| Zbiór | Reguły: `main` | przed | teraz | Ze spaCy: `main` | przed | teraz |
|---|---|---|---|---|---|---|
| `core`, 190 wartości | 177 / 0 / 0 | 182 / 0 / 0 | 182 / 0 / 0 | 188 / 0 / 6 | 189 / 0 / 6 | 189 / 0 / 6 |
| `identifiers`, 112 | 33 / 6 / 0 | 112 / 0 / 0 | 112 / 0 / 0 | 48 / 11 / 9 | 112 / 0 / 9 | 112 / 0 / 9 |
| `blind`, 56 | 18 / 3 / 1 | 55 / 0 / 1 | 55 / 0 / 1 | 24 / 4 / 3 | 56 / 0 / 3 | 56 / 0 / 3 |
| `plain`, bez danych | 0 nadmiarowych | 0 | 0 | 8 | 8 | 8 |
| **`documents` (R36)**, 189 | **94 / 1 / 0** | 121 / 1 / 1 | **189 / 0 / 0** | **122 / 7 / 16** | 136 / 6 / 18 | **189 / 0 / 18** |
| **`documents_blind` (R36)**, 257 | **149 / 12 / 1** | 181 / 10 / 1 | **215 / 7 / 1** | **193 / 16 / 29** | 210 / 13 / 29 | **234 / 7 / 29** |
| **`documents_plain` (R36)**, bez danych | 2 nadmiarowe | 2 | 1 | 17 | 17 | 16 |
| agent, same reguły: wycieki z 317 | 46 | 43 | **28** | | | |
| w tym nowe wywołanie `papiery`, 33 | 18 | 17 | **2** | | | |

Agenta ze spaCy (2 wycieki) pilnuje test w poprzeczce; osobno go nie mierzyłem.

**Nowe przypadki na `main` (worktree) padają:**

| Test na kodzie | `main` | przed | teraz |
|---|---|---|---|
| `tests/test_identifiers_r36.py` | **70 failed, 32 passed** | 57 failed, 45 passed | 102 passed |
| zbiór `documents` | **95 ze 189 wartości jawnych lub ukrytych częściowo** | 68 | 0 |

- Z 70 porażek na `main` 14 to testy czasu, które importują moduły dodane w R30. Nie mówią o wykrywaniu.
- `main` nie zna trzech typów numerów, więc `test_benchmark.py` kończy się tam błędem wczytania zbioru, nie wynikiem. Dlatego tabelę wyżej policzyłem skryptem, który liczy samo zakrycie, bez nazwy typu.
- `documents` pisał autor reguł, więc to test regresji. Miarą jest `documents_blind`: 42 z 257 wartości nadal nie są w całości ukryte bez modelu, 23 ze spaCy.

## 4. Czas

Same reguły. Pierwsze cztery wiersze: najlepszy przebieg z 12-360, na przemian w trzech seriach; reszta: mediana z trzech uruchomień `wydajnosc pomiar`. Nic innego obok nie szło.

| Korpus | `main` | Przed | Teraz | Wobec przed | Wobec `main` |
|---|---|---|---|---|---|
| czat | 8,1 ms | 9,1 ms | 9,1 ms | +0,8% | **+13%** |
| email | 32,5 ms | 35,6 ms | 35,7 ms | +0,2% | **+10%** |
| 500 PESEL | 77,2 ms | 83,6 ms | 85,8 ms | **+2,6%** | **+11%** |
| umowa | 321 ms | 342 ms | 341 ms | -0,4% | **+6%** |
| cv+zalacznik | 1348 ms | 1396 ms | 1399 ms | +0,2% | +4% |
| 500 nazwisk | 232 ms | 222 ms | 221 ms | -0,5% | -5% |
| 2000 nazwisk | 981 ms | 951 ms | 941 ms | -1,1% | -4% |
| proza bez danych | 265 ms | 282 ms | 267 ms | -5% (rozrzut) | +1% |

Ze spaCy, średnia z dwóch uruchomień:

| Korpus | `main` | Przed | Teraz | Wobec przed | Wobec `main` |
|---|---|---|---|---|---|
| czat | 29 ms | 31 ms | 31 ms | -2% | +7% |
| email | 98 ms | 107 ms | 107 ms | 0% | +10% |
| umowa | 974 ms | 1030 ms | 1030 ms | 0% | +6% |
| 500 PESEL | 279 ms | 306 ms | 301 ms | -2% | +8% |
| 2000 nazwisk | 2219 ms | 2017 ms | 2011 ms | 0% | -9% |
| proza bez danych | 819 ms | 860 ms | 870 ms | +1% | +6% |

Liczby zapisane w [09-wydajnosc.md](09-wydajnosc.md) (umowa 363 ms na `v0.5.2`, 369 ms po R29) nie są przekroczone, ale mierzono je na bardziej obciążonej maszynie. Uczciwe jest tylko porównanie z `main` zmierzonym dziś (A285).
Reguła prawa jazdy (A261), 32 KB: 4,91 s na `main`, 0,14 s teraz.

## 5. Pamięć

| Pomiar | `main` | Przed | Teraz |
|---|---|---|---|
| szczyt RSS, 200 KB ze spaCy | 664 MB | 421 MB | **421 MB** |
| szczyt `tracemalloc`, reguły: umowa / CV / 2000 nazwisk | 1,6 / 6,1 / 13,5 MB | 1,8 / 6,5 / 14,3 MB | 1,8 / 6,5 / 14,3 MB |

W pozostałych pięciu korpusach „teraz” jest równe „przed”. Liczba zakresów i wartości jest w każdym korpusie ta sama na trzech wersjach.

## 6. Pokrycie i mutanty

| Pomiar | R08 (`v0.5.2`) | Teraz |
|---|---|---|
| Testy | 3903 | **6475** |
| Pokrycie z `docs` i Haystackiem | 98%, 133 z 8757 instrukcji bez testu | 98%, 221 z 13 769 |
| Mutanty, które przeżyły: `polanon/docs` | 10 z 32 (31%) | **85 z 354 (24%)** |
| Mutanty, które przeżyły: reszta | 16 ze 127 (13%) | 35 z 248 (14%) |
| w tym próba z `_detection`, `leaks`, `turn`, `keyfile`, `pseudonyms`, `stream_restore`, `gateway/app` | 0 z 42 | **20 ze 158 (13%)** |
| Mutanty w liniach zmienionych w R36-R39 | - | **0 z 10** |

Trzy próby `mutanty_audytu.py`: ogólna (ziarno 8), pliki prywatności (ziarno 80) i `polanon/docs` (ziarno 80). Odrzuciłem 10 przebiegów z limitem czasu lub błędem uruchomienia. Próby różnią się wielkością i składem od R08,
więc różnica jednego punktu nic nie znaczy.

**A287: naprawy z tego audytu mają słabsze testy niż kod, który poprawiały.** W plikach prywatności przeżyło 19 z 72 mutantów w liniach dopisanych w R10-R35 i 1 z 86 w liniach z `main`. Wszystkie 20 przepuściły też szersze 24 pliki testów,
więc to nie wada doboru testów. Część jest nieszkodliwa (granica o jeden), ale nie wszystkie: po odwróceniu `parsed is not None` w `leaks.py:172` ostatnia kontrola
`leaked_tokens` nie widzi telefonu `601234567` zapisanego jako liczba w tekście JSON (dziś zwraca `<TELEFON_1>`), a testy przechodzą. Dzisiejszy kod działa dobrze.

- **A106 zamknięte:** odwrócony warunek (dziś `gateway/payloads.py:815`) zatrzymuje 5 testów.
- **A105 otwarte:** `mapping and {}` w `docs/_segments.py:94` przechodzi 610 testów dokumentów, a „Umowę podpisał Jan Kowalski” odtwarza się jako „Anna Nowak”. Dzisiejszy kod działa dobrze, brakuje testu.
- **A107 otwarte:** odwrócone warunki w `judge/ollama.py:67` i `judge/remote.py:75` przechodzą wszystkie testy, które je wykonują.

## 7. Zgodność wstecz, przykłady, próby z poprzednich rund

| Sprawdzenie | `main` | Przed | Teraz |
|---|---|---|---|
| `tests/test_api_stability.py` | 9 z 26 pada, 15 dawnych wywołań przechodzi | - | **26 przechodzi** |
| `tests/test_api_compatibility.py` (migawka 0.5.2) | - | - | **77 przechodzi** |
| `tests/test_docs_examples.py` | 10 z 79 pada | - | **94 przechodzą** |
| `examples/*_offline.py`, 4 skrypty | - | - | kod 0 |
| `proby` | - | wzór | wyjście identyczne |
| `weryfikacja`, inne niż ok | - | 2 | 2 |
| `weryfikacja3`, inne niż ok | - | 0 z 139 | 0 z 139 |
| `weryfikacja4`, inne niż ok | - | 25 z 251 | 25 z 251, te same |
| `weryfikacja5`, inne niż ok | - | 53 ze 195 | **45 ze 195** |

`weryfikacja5` za pierwszym razem dała 46: próba czasowa trafiła na zajętą maszynę. Powtórzona daje 45, tak samo na kodzie z R36, więc R37-R39 niczego tu nie zmieniły.

## 8. Nowe znaleziska

| ID | Waga | Co |
|---|---|---|
| A285 | C | reguły wolniejsze niż na `main`, patrz część 4 |
| A286 | C | `test_calls_at_once_are_masked_side_by_side_in_the_workers` porównuje czasy i pada na zajętej maszynie: u mnie raz, gdy obok szło kilka innych testów; sam przechodzi 3 z 3 razy, w poprzeczce też |
| A287 | B | testy nie pilnują części warunków w `leaks.py`, `turn.py` i `keyfile.py`, patrz część 6 |

## 9. Porządek

Plików `polanon-audyt.{bundle,diff,patch}` w drzewie nie ma. Paczka z tej rundy jest w `/tmp`. Worktree użyte do pomiarów są usunięte.

## 10. Czego nie sprawdziłem

- CI na GitHubie, Windows, Dockera, Pythona 3.11 i 3.13 (R38 i R39 podają, że tam przechodzi; nie powtórzyłem).
- Prawdziwych dostawców, Worda, Excela, `tesseract`, FastPDN, zbiorów zewnętrznych i Presidio.
- `weryfikacja2`, `niezmienniki`, `bramka`, `dokumenty`, `strumien`, `prywatnosc` oraz części `wydajnosc` poza `pomiar`, `pamiec` i szczytem RSS.

## Jak powtórzyć

```
git worktree add --detach /tmp/main main      # i podmienić w nim benchmarks/ na dzisiejsze
cd /tmp/main && PYTHONPATH=/tmp/main KATALOG/.venv312/bin/python benchmarks/wydajnosc_audytu.py pomiar
PYTHONPATH=/tmp/main KATALOG/.venv312/bin/python -m pytest tests/test_identifiers_r36.py
```

`python -c` uruchomione w repozytorium wczytuje kod z bieżącego katalogu mimo `PYTHONPATH`, więc przy porównaniach trzeba wypisać `polanon.__file__`.
