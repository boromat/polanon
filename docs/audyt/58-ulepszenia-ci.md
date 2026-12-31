# R58 - ulepszenia IV: CI i wydanie

Gałąź `audyt/0.5.2`, „przed” to `c20ae27` (koniec R57). Znaleziska A391-A404 w [ZNALEZISKA.md](ZNALEZISKA.md). Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej. Dane zmyślone.
`polanon/` i `benchmarks/` bez zmian (`git diff c20ae27 -- polanon benchmarks` jest pusty).

**Najkrócej:** wszystkie siedem punktów wdrożyły już R32, R38 i R50. Ta runda sprawdziła, co mimo to przechodzi. Znalazła dodatek `ocr`, który dopuszczał wersję
bez potrzebnej funkcji (A391), i bramkę wydania, którą jedna linia w workflowie mogła po cichu wyłączyć (A395).

**Workflowów nie uruchomiono na GitHubie, niczego na Windows ani na ARM, a obrazu Dockera nie zbudowano** (brak dostępu do gniazda). Polecenia zadań wykonano lokalnie na Linuksie.

## 1. Zakres

| Punkt | Zastane | Zrobione | Kryterium odbioru |
|---|---|---|---|
| 1. Koło i Windows | zadania `wheel` i `alone`, Linux i Windows | zawartość koła porównywana z gitem (A396) | pełny zestaw z koła, część 3; Windows, część 5 |
| 2. Macierz i `requires-python` | macierz równa klasyfikatorom | porównane też `requires-python`, mypy, ruff, `Dockerfile` i Pythony wszystkich zadań (A394) | 5 usterek, część 2 |
| 3. Przebieg cykliczny | co poniedziałek, najnowsze wersje | drugi koniec: zadanie `oldest` z najstarszymi (A391, A392); test wymaga cyklu co tydzień | zestaw na najstarszych, część 4 |
| 4. Sdist | komplet, zestaw przechodzi | `.github/contents.py` nazywa każdy brakujący i nadmiarowy plik (A396) | 5 usterek w `MANIFEST.in`; zestaw z sdist, część 3 |
| 5. `test_layering.py` | 9 z 9 zmian z R08 | pakiet, którego nie podaje żaden dodatek; `import_module` pod inną nazwą; `exec` (A397) | 5 nowych przypadków w teście |
| 6. Wydanie | `build` bez `id-token`, narzędzia przypięte, `pypi` po całym CI, `twine check`, próba instalacji | test bramki (A395); obraz ARM sprawdzany przed publikacją (A398); odnośnik README na PyPI (A399) | 7 usterek, część 2 |
| 7. `pre-commit` | 9 haków | 12: TOML, znaczniki konfliktu, nazwy różne tylko wielkością liter (A400); opis w `CONTRIBUTING.md` | `pre-commit run --all-files`, część 6 |

## 2. Czy nowe kontrole coś łapią

Usterki wprowadzone po jednej w kopii. „Przed” to testy i haki z `c20ae27`, „po” także `contents.py` na zbudowanych paczkach. Z 27 usterek użytych w obu próbach: **przed 4, po 26**.

| Usterka | Przed | Po |
|---|---|---|
| kontrola bez usterki | czysto | czysto |
| `requires-python` na `>=3.12` albo `>=3.10`; mypy na 3.12; `Dockerfile` na 3.10 | nic (4) | test (4) |
| ruff na `py312` | hak | hak i test |
| `if: always()` w `pypi`; `continue-on-error` w `wheel`; `if:` w `package`; `exclude` Windows; `\|\| true` po testach i po `smoke.py`; cykl raz w roku | nic (7) | test (7) |
| cykl usunięty | test | test |
| `import pandas` i `import numpy` w funkcji rdzenia; `exec("import fastapi")` | nic (3) | test (3) |
| `import_module as _im` | hak, przypadkiem (styl) | test |
| `MANIFEST.in` bez `README.pl.md`, `docs`, `benchmarks`, `examples` albo `SECURITY.md` | nic (5) | `contents.py` (5) |
| rdzeń z obowiązkową zależnością `httpx` | nic | `contents.py` |
| znaczniki konfliktu w README | nic | hak |
| zepsuty plik TOML | hak, przypadkiem (spacja) | hak |
| `httpx>=0.20` w jednym dodatku | nic | test (dwa dodatki podają różne granice) |
| `pypdf>=5.0` | nic | **nic**: testy odczytu przechodzą też z 5.0.0 |

- Tylko „po” sprawdziłem plik danych spoza `package-data` (`contents.py`) i `uvicorn` bez dolnej granicy (test): łapane.
- „Przed” dotyczy testów i haków. Zadania `package` i `alone` złapałyby część usterek z `MANIFEST.in` i zależność rdzenia, ale dopiero w CI `[z kodu]`.
- `py.typed` w `package-data` jest zbędne: setuptools dokłada ten plik sam. `contents.py` i tak go pilnuje.

## 3. Pełny zestaw z paczek

Paczki z `python -m build --no-isolation` z przypiętymi narzędziami, `twine check --strict` bez uwag, `contents.py`: „the wheel and the sdist hold what git tracks, and the core requires nothing”.
Koło ze wszystkimi dodatkami, katalog `polanon/` odsunięty, tesseract prawdziwy:

| Skąd | Python | Zaliczone | Porażki | Pominięte |
|---|---|---:|---:|---|
| koło | 3.11 | 8576 | 0 | 1 (`mypy`) |
| koło | 3.13 | 8576 | 0 | 1 (`mypy`) |
| rozpakowany sdist | 3.12 | 8541 | 0 | 1 plik (workflowów w sdist nie ma) |

Paczki zbudowano przed ostatnią poprawką dwóch plików testów (A403); do przebiegu wzięto ich nową wersję.

## 4. Najstarsze dozwolone pakiety (A391, A392)

`ocr_available()` z prawdziwym tesseractem 5.5 i polskimi danymi, kolejne wersje `pytesseract`:

| `pytesseract` | Python 3.11 | Python 3.12 |
|---|---|---|
| 0.3.6 | `False`, `AttributeError` w logu | nie sprawdzano |
| 0.3.7, 0.3.8 | `True` | `False`: importuje `distutils`, którego nie ma |
| 0.3.9 | `True` | `True` |

Granica jest teraz 0.3.9. Sam przebieg testów by tego nie pokazał: test skanu był wtedy **pomijany**, bo zepsuty pakiet wygląda jak brakujący.
Zadanie `oldest` jest więc czerwone, gdy pominięto coś innego niż testy modelu spaCy. Sprawdzone na środowisku z 0.3.0.

Zestaw na Pythonie 3.11 ze wszystkimi 13 najstarszymi pakietami i `numpy<2`:

| Krok | Wynik |
|---|---|
| bez modelu, pierwszy przebieg | 8374 zaliczone, 15 porażek, wszystkie w testach (A403, A404) |
| bez modelu, po poprawkach | dwa pliki z porażkami powtórzone: 0 porażek |
| z modelem 3.7.0, pliki współpracy ze spaCy | 193 zaliczone |

Zadanie zastępuje trzy ręczne kroki (Haystack, dokumenty, arbiter). Wersje czyta z `pyproject.toml`, więc nie ma drugiej listy.

## 5. Windows i ARM: co da się powiedzieć stąd

- `mypy --platform win32 polanon`: czysto.
- Wszystkie dodatki mają gotowe koła dla Windows, Linuksa x86 i Linuksa ARM na 3.11, 3.12 i 3.13 (`uv pip compile --only-binary :all:`), 9 z 9.
- `PYTHONWARNDEFAULTENCODING=1` na testach wiersza poleceń, pliku klucza, dokumentów i workflowów: `polanon/` nigdzie nie polega na domyślnym kodowaniu, czyli na stronie kodowej Windows. Zgłoszenia są z `openpyxl` i jednego testu, który czyta ASCII.

To nie zastępuje przebiegu. Pierwszy prawdziwy będzie w pull requeście.

## 6. Haki

`pre-commit run --all-files`:

```
trim trailing whitespace.................................................Passed
fix end of files.........................................................Passed
check yaml...............................................................Passed
check toml...............................................................Passed
check for case conflicts.................................................Passed
check for merge conflicts................................................Passed
check for added large files..............................................Passed
detect private key.......................................................Passed
Lint GitHub Actions workflow files.......................................Passed
ruff check...............................................................Passed
ruff format..............................................................Passed
mypy.....................................................................Passed
```

## 7. Liczby

| Pomiar | Przed (`c20ae27`) | Po |
|---|---|---|
| Poprzeczka | kod 0 (R57) | kod 0 |
| `pytest` (6 torów) | nie liczono ponownie | 8577 zaliczonych, 0 porażek, 0 pominiętych |
| Pokrycie | 99%, 117 instrukcji niepokrytych (R50) | 99%, 117 |
| Wykrywanie, czas, pamięć, mutanty | | ten sam kod; progi w `test_benchmark.py` i `test_agent_benchmark.py` przechodzą |

Czasu, pamięci i mutantów nie mierzono ponownie, bo `polanon/` się nie zmienił. Zero pominiętych, bo tesseract rozpakowano obok, bez instalacji w systemie.

## 8. Otwarte

- **Pierwszy przebieg na GitHubie**, zwłaszcza `wheel` na Windows, `oldest` i `docker` na `ubuntu-24.04-arm`.
- **A401, decyzja właściciela:** pip instaluje polanon także na 3.14, gdzie rdzeń działa, ale CI tego nie sprawdza. Proponuję dopisać 3.14 do klasyfikatorów i macierzy.
- **A404, decyzja właściciela:** `tokenizers` przed 0.20.4 trzyma w pamięci słowa z tekstów. Granica 0.21 zamyka sprawę, ale kłóci się ze starszym `transformers`.
- **A402:** model spaCy 3.7 daje trochę inne wyniki niż 3.8, z którego są liczby w README.
- **A336:** cykl działa dopiero z `main` i GitHub wyłącza go po 60 dniach bez zmian.
- Dolna granica może być niepotrzebnie wysoka albo za niska z powodu, którego testy nie widzą (`pypdf`): zadanie `oldest` sprawdza tylko, że zadeklarowana wersja działa.
