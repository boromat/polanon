# R67 - ulepszenia V: CI i wydanie

Gałąź `audyt/0.5.2`, „przed” to `1d40206` (koniec R66). Znaleziska A449-A453 w [ZNALEZISKA.md](ZNALEZISKA.md). Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej. Dane zmyślone.
`polanon/`, `benchmarks/` i `pyproject.toml` bez zmian.

**Najkrócej:** macierz, budowanie raz, haki i czekanie `pypi` na całe CI wdrożyły już R32, R38, R50 i R58. Ta runda sprawdziła, co mimo to przechodzi.
Najważniejsze: pominięty test jest zielony, a CI nie widziało części pominięć (A449). Teraz każdy powód pominięcia musi być na jawnej liście.

**Workflowów nie uruchomiono na GitHubie, niczego na Windows ani na ARM.** `act` nie ma, a do gniazda Dockera brak dostępu.

## 1. Zakres

| Punkt | Zastane | Zrobione | Kryterium odbioru |
|---|---|---|---|
| 1. Macierz | koło z pełnym zestawem na Linuksie i Windows, 3.11-3.13; sam rdzeń z koła i sdist na tych samych 6; pełny zestaw z sdist na Linuksie, 3.12 | bez zmian w macierzy; pominięcia z sdist są teraz czytane | część 2 i 3 |
| 2. `tesseract`, `arbiter` | tesseract tylko w `docs` i `oldest`; brak pakietu arbitra niewidoczny | tesseract także w `wheel` (Linux) i `package`; na Windows jawne pominięcie; `arbiter` sprawdza pominięcia | część 2 |
| 3. `pre-commit` | zadanie `hooks`, wersje ruff i mypy porównywane z `pyproject.toml` | bez zmian; obie usterki próbne łapane | część 2 |
| 4. Publikacja | `pypi` czeka na całe CI, tag na `main`, `twine check`, próba instalacji | stop przy wpisach pod `[Unreleased]` (A451); testy bramki szczelniejsze (A452) | część 2 |
| 5. `CHANGELOG.md` | wpisy z R64-R66 są | dwa wpisy z tej rundy, bez zmiany wersji | `git diff CHANGELOG.md` |

**`.github/skipped.py`** czyta raport JUnit z pytest i kończy się kodem 1 przy każdym powodzie spoza listy. Zadanie nazywa to, czego nie ma: `model`, `mypy` albo `workflows`.
Powody typowe dla Windows i tesseract są dozwolone tylko tam. Test porównuje tę listę ze znacznikami `skipif` w testach, więc nowy znacznik bez wpisu zatrzyma już zadanie na Linuksie.

## 2. Czy nowe kontrole coś łapią

Usterki po jednej w kopii repozytorium, sam `tests/test_workflows.py`:

| Usterka | Przed | Po |
|---|---|---|
| bez usterki | czysto | czysto |
| sdist: nikt nie czyta pominięć (stan zastany) | nic | test |
| `pytest \|\| echo`; `set +e`; `\| tee` bez `pipefail` | nic (3) | test (3) |
| drugie zadanie wysyła paczki pod tą samą nazwą | nic | test |
| sprawdzenie „tag jest na `main`” odwrócone albo zepsute | nic (2) | test (2) |
| zadanie z koła bez tesseracta na Linuksie | stan zastany | test |
| koło bez sprawdzania pominięć; `pypi` bez czekania na testy; bez `twine check`; macierz bez Windows; haki bez `--all-files`; inny ruff w hakach | test (6) | test (6) |

Z 14 usterek przed: 6 złapanych, 7 niezauważonych, 1 była stanem zastanym. Po: 14.

Kroki zadań uruchomione w powłoce:

| Krok | Przed | Po |
|---|---|---|
| `arbiter` w świeżym środowisku `[dev,arbiter]` | kod 0 | kod 0, jedno dozwolone pominięcie (model) |
| to samo bez `tokenizers` | **kod 0**, cały plik testów pominięty | kod 1, nazwa pliku i powód |
| koło, wiersz „could not import 'pytesseract'” | **przepuszczony** przez `grep -v tesseract` | kod 1 |

Skrypt „The tag is on main” testy uruchamiają w prawdziwym repozytorium gita: tag na końcu `main` i na starszym commicie przechodzi, na niescalonej gałęzi nie.

## 3. Paczki

`python -m build --no-isolation` z przypiętymi narzędziami; `twine check --strict` i `contents.py` bez uwag.

Kroki z `ci.yml` na Linuksie, z prawdziwym tesseractem, pełny zestaw i potem `skipped.py`:

| Skąd | Python | Zaliczone | Porażki | Pominięte, wszystkie dozwolone |
|---|---|---:|---:|---|
| koło, `polanon/` odsunięte | 3.11 | 9143 | 0 | 1 (`mypy`) |
| koło, `polanon/` odsunięte | 3.13 | 9143 | 0 | 1 (`mypy`) |
| rozpakowany sdist | 3.12 | 9090 | 0 | 1 plik (`workflows`) |

Środowiska są z R58 z wymienionym polanonem, więc zależności nie są z dzisiaj. Po tych przebiegach zmieniły się tylko dokumenty.

- Goła instalacja i `.github/smoke.py`, koło i sdist, na 3.11, 3.12 i 3.13: 6 z 6.
- Krok „Install the wheel alone and mask a document” wyjęty z `ci.yml`, ze zmienionym tylko katalogiem i nazwą Pythona: kod 0.

## 4. Liczby

| Pomiar | Przed (R66) | Po |
|---|---|---|
| Poprzeczka, `PO_KOLEI=1` | kod 0 | kod 0, 9 min 50 s |
| `pytest`, 6 torów | 9125 zaliczonych, 1 pominięty (brak tesseracta) | 9144 zaliczone, 0 porażek, 0 pominiętych (tesseract z R58) |
| Pokrycie | 99%, 70 instrukcji niepokrytych | 99%, 70 |

Wykrywania, czasu, pamięci i mutantów nie mierzono ponownie, bo kod biblioteki się nie zmienił; progi z `test_benchmark.py` i `test_agent_benchmark.py` są w poprzeczce.

## 5. Czego nie dało się sprawdzić

- Przebiegu na GitHubie, Windows i ARM oraz obrazu Dockera. Składnię sprawdziły `actionlint` i `bash -n`.
- Instalacji tesseracta przez `apt` na maszynach GitHuba; lokalnie użyto rozpakowanych pakietów z R58.
- Zadania `oldest` po zmianie: jego powody pominięć porównano z zapisem przebiegu z R58, a całości nie powtórzono.

## 6. Otwarte

- **A453, decyzja właściciela, przed wydaniem:** workflow wydania bierze się z otagowanego commita. Kto może wypchnąć tag `v*`, może wypchnąć go razem ze zmienionym `release.yml`, bez żadnego z tych sprawdzeń. Broni przed tym tylko GitHub: ochrona tagów `v*` i wymagana zgoda w środowisku `pypi`. Tych ustawień stąd nie widać.
- **Pierwszy przebieg na GitHubie.** Nowa lista może zatrzymać zadanie na Windows, jeśli któryś test pomija się tam z powodu, którego nie widać w znacznikach. Komunikat poda ten powód.
- **Zmiana nawyku:** nowy test, który gdzieś się pomija, wymaga wpisu w `.github/skipped.py` (opisane w `CONTRIBUTING.md`).
- A336 (cykl zatrzymywany po 60 dniach bez zmian) i A401 (Python 3.14 w macierzy) bez zmian.
