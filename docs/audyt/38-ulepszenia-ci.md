# R38 - ulepszenia II: CI i wydanie

Gałąź `audyt/0.5.2`. „Przed” to `231030f`, „po” to `607ec50`. Commity: `5225b4e` (pliki wzorcowe), `3100ef8` (CI), `607ec50` (CHANGELOG). Bez zmiany wersji, tagów i `push`.
Znaleziska A275-A279 w [ZNALEZISKA.md](ZNALEZISKA.md). Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej. Dane zmyślone.

**Workflowów nie uruchomiono na GitHubie, a niczego nie uruchomiono na Windows:** jedno i drugie wymaga `push`. Polecenia zadań wykonano lokalnie na Linuksie; składnię sprawdził `actionlint`.

## 1. Co było, a co doszło

Macierz Linux i Windows z Pythonem 3.11-3.13 oraz test koła ze wszystkimi dodatkami istnieją od R32 (zadanie `wheel`). Ta runda domyka to, czego brakowało:

| ID | Luka | Zmiana |
|---|---|---|
| A278 | koło **bez dodatków** sprawdzał tylko Linux z 3.12; zadanie `wheel` ma wszystkie dodatki, więc zakryłoby zbędną zależność rdzenia | zadanie `alone`: Linux i Windows, 3.11-3.13; koło i sdist, każde w nowym venv, potem `.github/smoke.py` |
| A279 | testy z sdist były listą sześciu plików (214 testów), bez tych z R37 | cały zestaw ze wszystkimi dodatkami |
| A275 | hak `mypy` nie widział, co zmiana psuje w modułach, które importują zmieniony plik | hak uruchamia `mypy polanon` |
| A276 | haki miały starsze `ruff` i `mypy` niż CI | jedna wersja: 0.17.8 i 2.5.0, w hakach i w dodatku `dev` |
| A277 | **`pre-commit run --all-files` padał na gałęzi**, więc zadanie `hooks` byłoby czerwone | poprawione cztery pliki; `poprzeczka.sh` uruchamia teraz haki |

`.github/smoke.py` sprawdza, że `polanon` pochodzi z tego środowiska, że nie ma w nim innych pakietów i że wersja paczki zgadza się z kodem. Potem maskuje zdanie przez `anonymize_sync`,
odtwarza je i uruchamia polecenie `polanon`. Trzy nowe testy w `tests/test_workflows.py` pilnują macierzy, sdist i zgodności wersji haków z `pyproject.toml`.

## 2. Budowanie i instalacja

`python -m build --no-isolation` z narzędziami z `.github/build-requirements.txt`, `twine check --strict` bez uwag. Czyste venv, `pip install` pliku, `smoke.py`:

| Python | koło | sdist |
|---|---|---|
| 3.11.16 | działa | działa |
| 3.12.14 | działa | działa |
| 3.13.15 | działa | działa |

```
polanon 0.5.2 works alone on linux, Python 3.11.16
3.11 polanon-0.5.2-py3-none-any.whl: kod 0
```

**Czy test coś łapie:** z `import typing_extensions` w `policy.py` tylko dla Pythona starszego niż 3.12 pada na 3.11 (koło i sdist), a przechodzi na 3.12 i 3.13. Poprzednie CI sprawdzało gołe koło tylko na 3.12.

Cały zestaw:

| Skąd | Python | Zaliczone | Pominięte |
|---|---|---:|---:|
| zainstalowane koło, `polanon/` odsunięty | 3.11.16 | 6448 | 2 |
| zainstalowane koło, `polanon/` odsunięty | 3.13.15 | 6448 | 2 |
| rozpakowany sdist | 3.12.14 | 6436 | 2 |

Pominięte: `tesseract` oraz `mypy` (koło) albo workflowy (sdist). Sdist zbudowano przed zmianą testów i dokumentacji, stąd 6436.

## 3. Haki

`pre-commit run --all-files`; przed zmianą `fix end of files` kończył się `Failed`:

```
trim trailing whitespace.................................................Passed
fix end of files.........................................................Passed
check yaml...............................................................Passed
check for added large files..............................................Passed
detect private key.......................................................Passed
ruff check...............................................................Passed
ruff format..............................................................Passed
mypy.....................................................................Passed
```

Dodatkowy argument w `write_private`: stary hak `mypy` przechodzi, nowy zgłasza 6 błędów, tak jak `mypy polanon`.

## 4. Windows: co dało się sprawdzić bez Windows

Zestaw na Linuksie z domyślnym kodowaniem plików cp1252, zwykłym na maszynach Windows GitHuba: 5 testów padło, a 97 skończyło się błędem przygotowania.

- 100 z nich to skutek uboczny symulacji: Linux zapisuje zmienne środowiskowe w tym samym kodowaniu, Windows w Unicode. Po obejściu tego przechodzą.
- 2 ostatnie padają w `_execute_child`, linuksowym kodzie uruchamiania procesu. Windows przekazuje argumenty w Unicode `[z kodu]`.

Kodowanie nie powinno więc zatrzymać tych testów na Windows. Ścieżek, blokad plików, sygnałów i procesów ta próba nie dotyczy.

## 5. Liczby

`polanon/` się nie zmienił: w kole różnią się tylko `METADATA` i `RECORD` (przypięte `ruff` i `mypy` w dodatku `dev`).

| Pomiar | Przed | Po |
|---|---|---|
| Testy | 6446, 1 pominięty | **6449**, 1 pominięty (`tesseract`) |
| Pokrycie | 98%, 118 instrukcji niepokrytych | 98%, 118 |
| `run.py` (`core`, `documents_blind`, `documents_plain`) i `run_agent.py`, same reguły | 4 pliki wyniku | identyczne |
| Szczyt pamięci, 8 korpusów, same reguły | 0,1-14,3 MB | identyczny |

| Czas, same reguły, mediana z 3 przebiegów na przemian | Przed | Po |
|---|---|---|
| czat | 10 ms | 9 ms |
| email | 37 ms | 36 ms |
| umowa | 361 ms | 363 ms |
| cv+zalacznik | 1422 ms | 1428 ms |
| 500 PESEL | 85 ms | 86 ms |
| 500 nazwisk | 221 ms | 221 ms |
| 2000 nazwisk | 930 ms | 939 ms |
| proza bez danych | 285 ms | 277 ms |

Różnice to szum: kod jest ten sam. Mutantów nie powtórzono, bo narzędzie psuje tylko `polanon/`, a żaden istniejący test nie został osłabiony. Czasu i pamięci ze spaCy nie mierzono.

`bash docs/audyt/poprzeczka.sh .venv312`:

```
mypy polanon: kod 0
pokrycie >= 90%: kod 0
pre-commit run: kod 0
pytest tor 1: kod 0
pytest tor 2: kod 0
pytest tor 3: kod 0
pytest tor 4: kod 0
pytest tor 5: kod 0
pytest tor 6: kod 0
ruff check: kod 0
ruff format: kod 0
TOTAL                                  10451    118   3786     98    98%
```

## 6. Otwarte

- **Pierwszy przebieg na GitHubie**, zwłaszcza Windows: zadania `wheel` i `alone`. Czerwony Windows zatrzyma wydanie, więc pull request trzeba otworzyć przed tagiem.
- **Dłuższe CI:** `alone` to 6 krótkich zadań, a zadanie `package` robi teraz cały zestaw, czyli tyle, co jedno zadanie `wheel`.
- **`ruff` i `mypy` podnosi się ręcznie w dwóch plikach;** test pilnuje, żeby w obu naraz.
- A242 bez zmian: `Dockerfile` buduje koło nieprzypiętym `build`. Nie ma tu dostępu do Dockera, więc zmiany nie dałoby się sprawdzić.
