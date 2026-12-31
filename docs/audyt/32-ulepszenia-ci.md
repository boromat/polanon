# R32 - ulepszenia: CI i wydanie

Gałąź `audyt/0.5.2`, „przed” to `5428fb3`. Commity: `7b95ba1` (naprawy, które odsłoniło odtworzenie zadań) i `508edf3` (CI). Bez zmiany wersji, tagów i `push`.
Kod w `polanon/` się nie zmienił, więc liczby z `08-jakosc.md` i `09-wydajnosc.md` też nie; progi w `test_benchmark.py` i `test_agent_benchmark.py` przechodzą.

**Samych workflowów nie uruchomiono:** GitHub Actions działa dopiero po `push`. Polecenia zadań wykonano lokalnie, w osobnych środowiskach.

## 1. Co zmienione

| ID | Zmiana | Kryterium odbioru |
|---|---|---|
| A109 | zadanie `arbiter` i `tests/test_arbiter_runtime.py`: mały tokenizer i sieć ONNX, zrobione w teście, przechodzą przez prawdziwe `onnxruntime` i `tokenizers` | test pada z `tokenizers` 1.0.1 (`no attribute 'enable_truncation'`), przechodzi z 0.23.3 i z najstarszymi dozwolonymi (1.18.0 i 0.19.0) |
| A110 | `release.yml` woła cały `ci.yml` na tagu; `pypi` czeka na `check` i `tests`; tag spoza `main` jest odrzucany | `test_nothing_is_published_before_the_tests_pass`; warunek `merge-base` puszcza `main`, zatrzymuje tę gałąź |
| A111 | budowanie w osobnym zadaniu bez `id-token`, narzędzia (z `setuptools`) przypięte skrótem w `.github/build-requirements.txt`; `pypi` tylko pobiera i wysyła pliki | `test_the_job_that_may_publish_runs_nothing_but_the_upload`; budowanie tymi poleceniami przeszło |
| A112 | przebieg w każdy poniedziałek i na żądanie | `test_ci_runs_the_hooks_the_arbiter_and_every_week` |
| A113 | zadanie `wheel`: koło ze wszystkimi dodatkami, Linux i Windows, Python 3.11-3.13, cały zestaw; pominięcie z powodu braku pakietu to błąd | część 2; `test_the_wheel_is_tested_with_every_extra_python_and_system` porównuje macierz z `pyproject.toml` |
| A114 | `README.pl.md` w sdist było już od `3f49e1b` (R31, A235); CI uruchamia teraz testy z rozpakowanego sdist | część 3 |
| A118 | zadanie `hooks`; `CONTRIBUTING.md` mówi, co instalacja pomija, co doinstalować i jak wydać wersję | `pre-commit run --all-files`: 8 z 8 haków |

Paczki powstają raz na przebieg. Te same pliki są testowane i trafiają do PyPI. `wheel` zastępuje zadania `versions` i `windows`.

### Znalezione przy odtwarzaniu zadań

- **A239 (B):** `mypy polanon` padał bez `uvicorn`, czyli w głównym zadaniu CI i w haku `pre-commit`. Lokalna poprzeczka ma wszystkie dodatki, więc tego nie widziała.
- **A240 (B):** jeden test w `test_gateway_app.py` wymagał modelu spaCy, którego zadanie bramki celowo nie ma. To zadanie pomijało też `test_gateway_extension.py` i `test_gateway_hardening.py`; teraz bierze `tests/test_gateway*.py`.
- **A241 (C):** test A164 czytał `.github/workflows`, którego nie ma w sdist. Zastąpił go `tests/test_workflows.py`, w sdist pomijany.

Bez A239 i A240 CI na tej gałęzi byłoby czerwone. Na `main` ich nie ma: plik `_server.py` powstał na gałęzi.

## 2. Testy z zainstalowanego koła

`python -m build` w środowisku z przypiętymi narzędziami, `twine check --strict` bez uwag. Czyste venv (`uv venv --seed`), koło z `[ner,arbiter,judge,haystack,gateway,keyfile,docs,ocr]`, katalog `polanon/` odsunięty:

| Python | Zaliczone | Pominięte | Czas |
|---|---:|---:|---:|
| 3.11.16 | 6152 | 1 | 283 s |
| 3.12.14 | 6152 | 1 | 287 s |
| 3.13.15 | 6152 | 1 | 280 s |

Trzy wersje i po dwa procesy na wersję szły naraz. Pominięty jest test programu `tesseract`. Po tym przebiegu zmieniły się tylko testy i pliki CI; koło z końcowego drzewa ma te same 88 plików o tej samej treści.

Pozostałe zadania, każde w swoim środowisku:

| Zadanie | Wynik |
|---|---|
| główne, `[dev,ner,judge]` | 5803 zaliczone, 166 pominiętych, pokrycie 98%, `mypy` czysty |
| `docs` | 429 zaliczonych, 2 pominięte, 95% |
| `haystack` | 79 zaliczonych, 97% |
| `gateway` | 552 z 553; ostatni to A240, po naprawie `test_gateway_app.py` 117 z 117 |
| `arbiter` | 11 zaliczonych; z najstarszymi pakietami 2 z 2 |
| poprzeczka (`poprzeczka.sh`) | wszystkie kody 0, pokrycie 98% |

166 pominiętych to właśnie luka z A118: `docx`, `openpyxl`, `pypdf`, `uvicorn`, Pillow, Haystack, `onnxruntime`, `tesseract`.

## 3. Zawartość sdist

308 plików: `polanon/` 82, `benchmarks/` 87, `tests/` 73, `docs/` 43, `polanon.egg-info/` 6, `examples/` 5, a w katalogu głównym `README.md`, `README.pl.md`, `CHANGELOG.md`, `CONTRIBUTING.md`,
`SECURITY.md`, `LICENSE`, `llms.txt`, `MANIFEST.in`, `pyproject.toml`, `PKG-INFO` i `setup.cfg`. Pełna lista: `tar tzf dist/polanon-0.5.2.tar.gz`.
To liczby z pierwszego budowania w tej rundzie; ten raport dochodzi po nim.

Z plików w repozytorium brakuje tylko `.github/`, `deploy/`, `Dockerfile` i plików z kropką. `MANIFEST.in` nie wymagał zmiany.

Cały zestaw z rozpakowanego sdist: 6144 zaliczone, 2 pominięte (`tesseract`, workflowy). Bez spaCy pada 15 testów, które go potrzebują, a nie mają pominięcia; żadne zadanie CI tak ich nie uruchamia.

## 4. Czego nie sprawdzono lokalnie

- **Windows.** Sprawdzono tylko, że wszystkie dodatki mają gotowe pakiety na 3.11-3.13 (`uv pip compile --python-platform windows`). Testy dokumentów, serwera bramki, Haystacka i arbitra pójdą tam pierwszy raz
  i mogą coś wykazać. Czerwony Windows zatrzyma wydanie.
- **Działanie na GitHubie:** wywołanie `ci.yml` z `release.yml`, przekazanie paczek między zadaniami, harmonogram, publikacja. Składnię sprawdził `actionlint`.
- **Obraz Dockera:** brak dostępu do demona. Zadania `docker` nie zmieniono.
- **Prawdziwy FastPDN:** test używa zastępczego modelu; sam eksport wymaga pobrania z Hugging Face.

## 5. Przed pierwszym wydaniem

1. Otworzyć pull request i poczekać na zielone CI, zwłaszcza na Windows.
2. Dopiero po scaleniu tagować commit na `main`; tag na gałęzi zostanie odrzucony.

Otwarte: `Dockerfile` buduje własne koło nieprzypiętym `build` (A242). Z listy A105-A118 zostają A105-A108 i A115-A117, spoza zakresu tej rundy.
