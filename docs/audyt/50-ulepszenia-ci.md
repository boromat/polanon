# R50 - ulepszenia III: CI i wydanie

Gałąź `audyt/0.5.2`, „przed” to `2ec194e`. Znaleziska A334-A337 w [ZNALEZISKA.md](ZNALEZISKA.md). Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej. Dane zmyślone.
`polanon/` i `benchmarks/` bez zmian (`git diff 2ec194e -- polanon benchmarks` jest pusty).

**Workflowów nie uruchomiono na GitHubie, a niczego na Windows:** to wymaga `push`. Polecenia zadań wykonano lokalnie na Linuksie.

## 1. Zakres

A111-A114 naprawiły już R31, R32 i R38, więc sprawdziłem je uruchomieniem. Otwarte było A115. Przy okazji wyszło, że **CI na tej gałęzi byłoby dziś czerwone w dwóch miejscach** (A305, A337).

| Punkt | Stan przed | Zrobione | Kryterium odbioru i wynik |
|---|---|---|---|
| 1. Koło, macierz, Windows (A113) | zadania `wheel` i `alone`: Linux i Windows, 3.11-3.13 | naprawione dwa testy, które psuły zadanie `wheel` albo nic w nim nie sprawdzały (A337); test pilnuje `pipefail` | pełny zestaw z koła na 3.11 i 3.13, część 3 |
| 2. Przebieg cykliczny (A112) | co poniedziałek | bez zmian w harmonogramie; naprawiony czerwony krok z najstarszymi pakietami (A305) | z `tokenizers` 1.0 `test_arbiter_runtime.py` pada (2 z 2), z 0.19.0 przechodzi |
| 3. Sdist (A114) | `README.pl.md` jest w `MANIFEST.in` od R31 | `MANIFEST.in` nie wymagał zmiany | zestaw z rozpakowanego sdist: 0 porażek |
| 4. `test_layering.py` (A115) | 4 z 9 zmian zatrzymane | napisany od nowa | 9 z 9, część 2 |
| 5. Wydanie (A111) | osobne `build` bez `id-token`, narzędzia przypięte skrótem, `pypi` po całym CI | to samo dla obrazu Dockera (A242); limity czasu (A335); skrypty wydania mają testy (A334) | części 2 i 4 |
| 6. `pre-commit` (A118) | 8 haków, zadanie `hooks` | hak `actionlint`; opis haków w `CONTRIBUTING.md` | `pre-commit run --all-files`: 9 z 9, część 5 |

Zmiany w workflowach: `timeout-minutes` w każdym zadaniu (A335) i `${wheel}` w klamrach, bez wpływu na działanie.

## 2. Czy nowe testy coś łapią

**A115**, dziewięć zmian z R08 dopisanych do `polanon/pipeline.py` w kopii:

| Zmiana | Przed | Po |
|---|---|---|
| `import httpx`; `from polanon.gateway import app`; `import httpx` w `try`; `import fastapi` w funkcji | łapie | łapie |
| `from polanon.judge.remote import RemoteJudge` | **nie** | łapie |
| `from .gateway import app` | **nie** | łapie |
| `importlib.import_module("httpx")` | **nie** | łapie |
| `__import__("httpx")` w wartości domyślnej | **nie** | łapie |
| `from polanon import gateway` | **nie** | łapie |

Test czyta źródła, śledząc importy przez kolejne moduły, i osobno uruchamia `import polanon` w procesie, w którym da się zaimportować tylko bibliotekę standardową. Obie listy modułów muszą się zgadzać.
Te zmiany i sześć pokrewnych są teraz w samym teście, razem z pięcioma dozwolonymi importami, których nie wolno zgłosić.

**A334**, usterki wprowadzone po kolei w kopii:

| Usterka | Haki i `test_workflows.py` przed | Po |
|---|---|---|
| brak usterki (kontrola) | czysto | czysto |
| literówka `permisions` w `release.yml` | nic | hak |
| `matrix.pyhton` w zadaniu `wheel` | nic | hak |
| `steps.metadata`, którego nie ma | nic | hak |
| `if` bez `fi` w kroku wydania | nic | test (`bash -n`) |
| błąd w skrypcie notatek, który rusza już po publikacji w PyPI | nic | test |
| `wheel` bez `shell: bash`: `pytest \| tee` przechodzi mimo porażki | nic | test |

**A286:** test bramki porównywał sekundy. Teraz dwa procesy muszą maskować w tej samej chwili. Pada, gdy wywołania idą po kolei albo gdy proces jest jeden. Samej usterki nie odtworzyłem: przy 12 procesach na 6 rdzeniach stary test przeszedł 3 z 3, nowy też.

## 3. Pełny zestaw z paczek

`python -m build --no-isolation` z przypiętymi narzędziami, `twine check --strict` bez uwag. Koło ze wszystkimi dodatkami, katalog `polanon/` odsunięty:

| Skąd | Python | Pierwszy przebieg | Po poprawkach | Pominięte |
|---|---|---|---|---:|
| koło | 3.11.16 | 2 porażki | **7852 zaliczone** | 2 |
| koło | 3.13.15 | 1 porażka | **7852 zaliczone** | 2 |
| rozpakowany sdist | 3.12.14 | 7833 zaliczone | bez zmian | 2 |

- Wspólna porażka to A337. Druga na 3.11 była w moim nowym teście: `copy` ze starszego Pythona szuka tam Jythona.
- Pominięte: `tesseract` oraz `mypy` (koło) albo workflowy (sdist).
- Po poprawkach powtórzyłem z koła części, w których są zmienione testy, a z sdist trzy zmienione pliki (62 zaliczone). Reszta liczb pochodzi z pierwszego przebiegu.
- Bez dodatków, `.github/smoke.py`: koło na 3.11 i 3.13 oraz sdist na 3.12 działają.
- Najstarsze pakiety, `tests/test_docs_*.py`: przed 5 porażek i 506 zaliczonych, po **511 zaliczonych**. Arbiter 2 z 2, Haystack 3.0.0 73 z 73.

## 4. Obraz bramki (A242)

`release.yml` budował obraz z najnowszym `build` w zadaniu, które ma `packages: write`. Teraz `Dockerfile` bierze narzędzia z `.github/build-requirements.txt`, z kontrolą skrótów.

Bez Dockera powtórzyłem sam etap budowania, na plikach, które przepuszcza `.dockerignore`: koło ma te same 92 pliki o tej samej treści co koło z zadania `build`. Obrazu nie zbudowano.

## 5. Haki

`pre-commit run --all-files`:

```
trim trailing whitespace.................................................Passed
fix end of files.........................................................Passed
check yaml...............................................................Passed
check for added large files..............................................Passed
detect private key.......................................................Passed
Lint GitHub Actions workflow files.......................................Passed
ruff check...............................................................Passed
ruff format..............................................................Passed
mypy.....................................................................Passed
```

`actionlint` uruchamia `shellcheck` tylko tam, gdzie go znajdzie, więc na różnych maszynach dawałby różne wyniki. Dlatego jest wyłączony, a składnię skryptów sprawdza test.

## 6. Liczby

| Pomiar | Przed (R49) | Po |
|---|---|---|
| `ruff check`, `ruff format --check`, `mypy polanon`, pre-commit | kod 0 | kod 0 |
| `pytest` (6 torów) | 7824 zaliczone, 1 pominięty | **7853** zaliczone, 1 pominięty (`tesseract`) |
| Pokrycie | 99%, 117 instrukcji niepokrytych | 99%, 117 |
| Wykrywanie, czas, pamięć | | ten sam kod; progi w `test_benchmark.py` i `test_agent_benchmark.py` przechodzą |

Czasu, pamięci i mutantów nie mierzono ponownie, bo `polanon/` się nie zmienił.

## 7. Windows: co da się powiedzieć bez Windows

- `mypy --platform win32 polanon`: czysto, czyli kod nie sięga po funkcje systemu, których tam nie ma.
- Wszystkie dodatki mają gotowe pakiety dla Windows na 3.11 i 3.13 (`uv pip compile --python-platform windows --only-binary :all:`).
- W testach przejrzałem miejsca z `chmod`, dowiązaniami, `mkfifo`, `resource` i sygnałami: te, które wymagają POSIX, są tam pomijane `[z kodu]`.

To nie zastępuje przebiegu. Pierwszy prawdziwy będzie w pull requeście.

## 8. Otwarte

- **Pierwszy przebieg na GitHubie**, zwłaszcza `wheel` na Windows i `docker`. Limity czasu są oszacowane i mogą wymagać poprawki.
- **A336:** harmonogram działa dopiero z `main`, a GitHub wyłącza go po 60 dniach bez zmian w repozytorium.
- **Poprzeczka działa na źródłach i Pythonie 3.12**, więc A337 pokazał dopiero zestaw z koła. Przed tagiem trzeba poczekać na zadanie `wheel`.
