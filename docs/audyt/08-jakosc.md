# R08 - testy, CI, pakowanie, dokumentacja wobec kodu (polanon 0.5.2)

Stan: gałąź `audyt/0.5.2`, kod biblioteki identyczny z `v0.5.2`. Python 3.12.14, pytest 9.2.0, ruff 0.17.8, mypy
2.5.0, spaCy 3.8.21. Etykiety jak w [01-mapa.md](01-mapa.md); znaleziska A105-A118 w [ZNALEZISKA.md](ZNALEZISKA.md).

Narzędzia tej rundy, bez sieci i na zmyślonych danych:

- `benchmarks/mutanty_audytu.py`: psuje w kopii repozytorium jeden warunek naraz i uruchamia wszystkie testy, które
  wykonują zepsutą linię. Mutant „przeżył”, gdy żaden test nie zareagował.
- `benchmarks/dokumentacja_audytu.py python|cli|api|nazwy`: uruchamia przykłady z dokumentacji.

**Stan po R30** ([30-ulepszenia-jakosc.md](30-ulepszenia-jakosc.md)): `run.py` 182 ze 190, 0 nadmiarowych; `run.py --ner` 189 ze 190, 6 nadmiarowych;
`run_agent.py` 26 wycieków; `run_agent.py --ner` bez zmian. Po R36 ([36-ulepszenia-jakosc.md](36-ulepszenia-jakosc.md)) i R37 ([37-ulepszenia-dx.md](37-ulepszenia-dx.md)) te liczby są takie same.
R40 ([40-weryfikacja6.md](40-weryfikacja6.md)) powtórzyła je i mutanty: w `polanon/docs` przeżywa 24% (tu 31%), w reszcie 14% (tu 13%), ale w plikach prywatności 20 ze 158 (tu 0 z 42, A287). Reszta dokumentu opisuje `v0.5.2`.

**Stan po R43** ([43-naprawy-q.md](43-naprawy-q.md)): A105 ma test; w `polanon/docs` na świeżej próbie (ziarno 43) przeżywa 18% mutantów zamiast 21%, na próbkach, pod które pisano testy, 13%; poza dokumentami 6% zamiast 17% (ziarno 8). Pokrycie 98%, benchmarki bez zmian.

**Stan po R44** ([44-naprawy-r.md](44-naprawy-r.md)): `run.py` i `run_agent.py` bez zmian, z modelem i bez; `proby` ze spaCy: nadmiar 21 → 6, jawne 2 → 0; pokrycie 98%. Ogólnej próby mutantów nie powtarzano.

**Stan po R53** ([53-naprawy-t.md](53-naprawy-t.md)): `run.py` i `run_agent.py` bez zmian, z modelem i bez; `--set blind`: nadmiar 1 → 0, ze spaCy 3 → 2; nowy zbiór `keys` 29 z 29; 8136 testów, pokrycie 99%.

**Stan po R56** ([56-ulepszenia-wykrywanie.md](56-ulepszenia-wykrywanie.md)): stare zbiory bez spadku, `documents_blind` 215 → 216, `numbers_other` 213 → 214; nowy zbiór `papers_blind`: ślepo 92 → 117 ze 172; 8339 testów, pokrycie 99%. Mutantów nie powtarzano.

**Stan po R71** ([71-naprawy-u.md](71-naprawy-u.md)): wszystkie stare zbiory `run.py` i `run_agent.py` bez zmian, z modelem i bez; nowy zbiór `labels` 10 → 52 z 52; `weryfikacja5`: inne niż ok 37 → 27; 8452 testy, pokrycie 99%. Mutanty tylko w czterech zmienionych plikach: 20 ze 108 przeżyło, żaden w nowych warunkach.

**Stan po R72** ([72-naprawy-v.md](72-naprawy-v.md)): wszystkie stare zbiory `run.py`, `run_agent.py` i `proby_audytu.py` bez zmian, z modelem i bez; nowy zbiór `objects` 0 → 20 z 20, `objects_plain` 0 nadmiarowych; 8528 testów, pokrycie 99%. Mutanty tylko w czterech zmienionych plikach: 42 ze 144 przeżyły, w nowych liniach 2 z 11, oba bez wpływu na wynik poza kluczem o długości dokładnie 60 znaków.

**Stan po R73** ([73-weryfikacja14.md](73-weryfikacja14.md)): liczby z R71 i R72 potwierdzone niezależnie; A384 naprawione, 40 plików wyników bez zmian; 8531 testów, pokrycie 99%. Mutantów nie powtarzano.

**Stan po R61** ([61-ulepszenia-higiena.md](61-ulepszenia-higiena.md)): 8766 testów (było 8653), bez testu 142 instrukcje z 15 516 zamiast 214, w głównym zakresie 68 zamiast 119 (99%). Mutanty przed → po: ziarno 61 23 → 9 ze 140, ziarno 62 19 → 10 ze 125, `--only docs` (61) 10 → 6 z 75; testy pisano pod te próby, świeżej nie zmierzono. `run.py` i `run_agent.py` bez zmian.

**Stan po R62** ([62-weryfikacja12.md](62-weryfikacja12.md)): 8775 testów, bez testu 139 instrukcji z 15 521 (99%). Mutanty: ziarno 61 od nowa 9 ze 140, świeża próba (ziarno 63) 6 z 55. `run.py` i `run_agent.py` na regułach bez zmian.

**Stan po R88** ([88-naprawy-w.md](88-naprawy-w.md)): stare zbiory `run.py`, `run_agent.py` i `proby_audytu.py` bez zmian poza `numbers_other` (214 → 216, nadmiar bez zmian); nowe `bare` 3 → 28 z 28 i `people` 7 → 23 z 23; 8887 testów, bez testu 68 instrukcji z 12 053 w głównym zakresie (99%), jak po R61. Mutanty celowane 30 z 30, losowe w nowych liniach 3 z 23, z czego jeden dostał test.

**Stan po R65** ([65-ulepszenia-jakosc.md](65-ulepszenia-jakosc.md)): stare zbiory bez spadku, `documents_blind` 216 → 224, `numbers_other` 216 → 217; nowy zbiór `paperwork_blind`: ślepo 259 → 270 z 322; pokrycie co najmniej 93% (z części testów). Mutantów nie powtarzano.

**Stan po R69** ([69-ulepszenia-higiena.md](69-ulepszenia-higiena.md)): 9313 testów (było 9199), bez testu 88 instrukcji z 15 912 zamiast 140, bez `docs` i Haystacka 48 zamiast 70 (99%). Mutanty przed → po: ziarno 69 17 → 4 ze 140, ziarno 70 16 → 9 ze 126, `--only docs` (69) 8 → 6 z 75; świeża próba (ziarno 71) 6 z 54, czyli nowe miejsca dalej mają luki. `run.py` i `run_agent.py` na regułach bez zmian.

**Stan po R70** ([70-weryfikacja13.md](70-weryfikacja13.md)): liczby z R65 i R69 potwierdzone, nic nie spadło; 9322 testy, pokrycie 99%. Nowa ślepa próba, 481 danych: reguły 269 → 313, ze spaCy 324 → 359 (`main`: 207 i 271). Mutanty celowane w R64-R69: 60 z 69 złapanych, sześć z dziewięciu ocalałych dostało testy; losowej próby nie dokończono.

**Stan po R77** ([77-domkniecie-0.6.md](77-domkniecie-0.6.md)): stare zbiory `run.py` bez zmian, z modelem i bez, `run_agent.py` i `proby_audytu.py` na regułach identyczne; nowy zbiór `forms` 0 → 20 z 20, `forms_plain` 0 nadmiarowych; 9631 testów, pokrycie 99%. Mutanty na wszystkich 171 miejscach w `leaks.py`, `turn.py` i `keyfile.py`: przeżyło 0, przed rundą co najmniej 17. Ogólnej próby nie powtarzano.

**Po dogrywce R77** ([77-domkniecie-0.6.md](77-domkniecie-0.6.md), rozdział 11): 33 stare zbiory `run.py` bez zmian, z modelem i bez, `run_agent.py` i `proby_audytu.py` na regułach identyczne; nowy zbiór `form_names` 19 → 37 z 52, `form_names_plain` 0 nadmiarowych; 9704 testów, pokrycie 99%.

## 1. Najważniejsze

1. **Pokrycie 98% zawyża obraz: ok. 16% zepsutych warunków nie zauważa żaden test, w `polanon/docs` ok. 31% (A108).**
2. **Nikt nie pilnuje, że `mask_file` i `mask_files` przenoszą mapowanie między plikami DOCX (A105).** Po zepsuciu
   jednego warunku pierwsza umowa odtwarza się z nazwiskiem innej osoby, a wszystkie testy przechodzą.
3. **Wydanie nie czeka na testy (A110).** Tag na czerwonym commicie trafi do PyPI, skąd wersji nie da się podmienić.
4. **CI nigdy nie instaluje extra `arbiter` (A109)**, a ten extra już raz się zepsuł bez wiedzy CI (`tokenizers` 1.0).
5. Pakiet i dokumentacja wypadają dobrze: koło jest kompletne, każdy extra się instaluje, a przykłady działają.

Kod biblioteki działa dziś poprawnie we wszystkich miejscach, o których piszą A105-A108. To luki w testach, nie błędy.

## 2. Liczby

| Pomiar | Wynik |
|---|---|
| `ruff check .`, `ruff format --check .`, `mypy polanon` | przechodzą `[odtworzone]` |
| Testy | 3903 przeszły, 1 pominięty (brak programu tesseract); 1540 funkcji testowych `[odtworzone]` |
| Czas | suma torów ok. 5 min 50 s, równolegle 1 min 52 s, z pokryciem per test `[odtworzone]` |
| Pokrycie z `docs` i `haystack` | 98%: 8757 instrukcji, 133 pominięte; 3148 rozgałęzień, 112 częściowych `[odtworzone]` |
| Losowa kolejność (jedno ziarno, bez benchmarku agenta) | 3892 przeszły, 1 pominięty `[odtworzone]` |
| `run.py` / `run.py --ner` | 177 ze 190, 0 nadmiarowych / 188 ze 190, 6 nadmiarowych `[odtworzone]` |
| `run_agent.py` / `run_agent.py --ner` | 28 wycieków, 0 zbędnych / 2 wycieki, 6 zbędnych użyć `[odtworzone]` |

### Pliki z logiką bez testów `[odtworzone]`

| Plik | Pokrycie | Czego brakuje |
|---|---|---|
| `fastpdn.py:68-146` | 43% | cały eksport modelu z kontrolą zgodności wyniku z oryginałem |
| `guards/_fastpdn.py:201-226` | 90% | wczytanie prawdziwego tokenizera i sesji ONNX |
| `guards/arbiter.py:307-311, 469-470` | 91% | leniwe wczytanie FastPDN; kandydat spoza listy detektora |
| `docs/_segments.py:116, 137, 177` | 94% | trzy odmowy, które chronią przed niepełną kopią |
| `docs/mask.py:343-346` | 97% | sprzątanie pliku tymczasowego po nieudanym zapisie |
| `__main__.py:432-434` | 95% | kod wyjścia, gdy maskowanie pada |
| `gateway/payloads.py:280, 383, 424, 664` | 97% | nietypowe kształty wiadomości |
| `index.py:211-212, 666` | 99% | druga próba, gdy wartość została jawna |

`pyproject.toml` pomija `docs` i `haystack` w głównym wyniku. Mierzą je osobne zadania CI z progami 90% i 95%, więc to
nie jest ukryta dziura.

## 3. Czy testy pilnują zachowania

### Testy mutacyjne

Dwie próbki: ogólna (ziarno 8) i pliki ważne dla prywatności (ziarno 80). Razem 167 prób, w tym 6 powtórzonych.

| | ocenione | przeżyły |
|---|---|---|
| `polanon/docs` | 32 | 10 (31%) |
| reszta | 127 | 16 (13%) |
| razem | 159 | 26 (16%) |

Osiem prób odrzuciłem: brak pamięci, limit czasu albo błąd uruchomienia. 25 z 26 potwierdziłem inaczej: wprowadziłem
18, a potem 7 zmian **naraz** i pełny zestaw za każdym razem przeszedł. `[odtworzone]`

Zastrzeżenia: próbka jest mała, wyrażeń regularnych i list budowanych przy imporcie narzędzie nie psuje, a część
ocalałych jest równoważna oryginałowi lub nieszkodliwa (np. `>` zamiast `>=` na granicy limitu). Nie rozstrzygnąłem
każdego przypadku. Realny skutek sprawdziłem w tych:

| Zepsuty warunek | Skutek, którego testy nie widzą |
|---|---|
| `docs/_segments.py:94`, `mapping or {}` | przekazane mapowanie znika: `<OSOBA_1>` z `a.docx` to Jan Kowalski, a wspólne mapowanie mówi Anna Nowak (A105) |
| `gateway/payloads.py:614`, `part is not None` | wynik narzędzia podany jako lista znika z wywołania `/v1/responses` (A106) |
| `judge/ollama.py:67`, `self._client is None` | sędzia zamyka klienta HTTP należącego do aplikacji; tak samo `remote.py:75` `[z kodu]` (A107) |
| `docs/mask.py:227`, `exists() and samefile()` | drugie maskowanie do istniejącej kopii jest odrzucane (A108) |

Ani jeden z 42 ocenionych mutantów w `_detection`, `leaks`, `turn`, `keyfile`, `pseudonyms`, `stream_restore`
i `gateway/app` nie przeżył.

### Jakość testów

- Nie ma `assert True`, pustych `except: pass` ani stałych asercji. Jeden test nie ma asercji (`test_gateway_app.py:647`),
  ale pilnuje zachowania: jego atrapa rzuca wyjątek, gdy ktoś jej użyje. `[policzone]`
- W 29 testach wszystkie asercje stoją w pętli lub warunku. Nie sprawdziłem, czy któraś pętla może być pusta. `[policzone]`
- Nazwy są pełnymi zdaniami o gwarancji. 12 testów ma ponad 8 asercji, najwięcej 14. `[policzone]`
- Pliki tymczasowe idą przez `tmp_path`, a losowość ma ziarno. Wyjątkiem jest losowy klucz w `test_readme_rag.py:18`,
  od którego wynik nie zależy. `[policzone]`
- 16 testów ma limit czasu zegarowego, najczęściej 1 s. Przy czterech procesach naraz żaden nie zawiódł. `[odtworzone]`

### Testy granic

`tests/test_layering.py`, dziewięć zmian w kopii `[odtworzone]`:

| Zmiana w rdzeniu | test | `import polanon` w czystym venv |
|---|---|---|
| `import httpx`, także `from polanon.gateway import app` | łapie | pada |
| `import httpx` w `try`; `import fastapi` w funkcji | łapie | działa |
| `from polanon.judge.remote import ...` w `pipeline.py` | **nie** | pada |
| `from .gateway import app` | **nie** | pada |
| `importlib.import_module("httpx")`; `__import__` w wartości domyślnej | **nie** | pada |
| `from polanon import gateway` | **nie** | działa |

Cztery przypadki, które psują import, złapie dopiero zadanie `package` w CI (A115).

Progi benchmarków są ciasne. Bez modelu dozwolone są 171 ze 190 przy 177 dziś, ale typy z regułą i osoby mają próg
100%. Niezauważone może przejść do sześciu wartości, praktycznie tylko `ORG`. Z modelem `PERSON` i `ORG` mają próg 100%, a `LOCATION` 23 z 25, czyli tyle, ile dziś;
nadmiarowych wolno 8 przy 6. Benchmark agenta nie ma luzu w wyciekach (28) ani w zbędnych tokenach (6). `[policzone]`

## 4. CI i wydanie `[z kodu]`

Dobrze: akcje przypięte do SHA, token domyślnie tylko do odczytu, testy koła na 3.11, 3.12 i 3.13 z odsuniętym
źródłem, gołe koło w czystym venv, najstarsze dozwolone wersje dla `docs` i Haystacka, test obrazu Dockera.

| Czego brakuje | Znalezisko |
|---|---|
| Wydanie: `pypi` czeka tylko na zgodność tagu, wersji i CHANGELOG | A110 |
| Extra `arbiter` w jakimkolwiek zadaniu | A109 |
| Budowanie oddzielone od zadania z `id-token: write`; dziś działa tam nieprzypięty `build` | A111 |
| Uruchomienie cykliczne, choć zależności mają głównie dolne granice | A112 |
| `docs`, serwer bramki i Haystack na 3.11, 3.13, Windows i z koła | A113 |
| Haki `pre-commit`, np. wykrywanie kluczy prywatnych | A118 |

Lukę A113 sprawdziłem ręcznie: koło z `[docs,ocr,gateway,keyfile,judge,haystack]` na 3.11 i 3.13 daje po 603 testy
zaliczone i 2 pominięte. Koło bez `docs/_docx.py`, `docs/_xlsx.py` i `integrations/haystack.py` kończy testy błędem,
więc CI by je zatrzymało. `[odtworzone]`

## 5. Pakowanie `[odtworzone]`

- Koło zawiera wszystkie 63 pliki pakietu, z wagami modeli i `py.typed`. Plików `.pyi` projekt nie ma.
- Osobne venv na 3.12 dla rdzenia i `ner`, `docs`, `gateway`, `keyfile`, `judge`, `ocr`, `arbiter`, `haystack`: instalacja,
  import i maskowanie działają. Rdzeń, `docs`, `gateway` i `keyfile` także na 3.11, 3.13 i 3.14.
- `[ner]` bez modelu daje zrozumiały błąd z komendą instalacji.
- W sdist brakuje `README.pl.md`, wbrew obietnicy z `MANIFEST.in`: 3 testy padają, 5 kończy się błędem (A114).

## 6. Dokumentacja wobec kodu

| Sprawdzenie | Wynik |
|---|---|
| Po 19 przykładów Pythona w obu README | 17 działa w każdym; Haystack wymaga komponentów czytelnika, arbiter modelu `[odtworzone]` |
| `llms.txt`, `docs/haystack-integration.md` | działają `[odtworzone]` |
| 15 poleceń `polanon` w każdym README | działają `[odtworzone]` |
| `EXTENSION_API.md`: przykłady JSON, 6 z 10 kodów błędów, klient JS | zgodne `[odtworzone]` |
| Odnośniki, pliki, nagłówki i opcje w 10 dokumentach | bez błędów `[odtworzone]` |
| Oba README: sekcje, liczby, bloki kodu | zgodne; różnią się tylko tłumaczeniem `[policzone]` |

Rozbieżności:

- `README.md:104` i `README.pl.md:108`: „five points” / „pięciu punktów” wobec Presidio. Z tabeli jest 3765 i 3456 z 5255,
  czyli 71,6% i 65,8%: 5,9 punktu, po zaokrągleniu sześć (A116). `[policzone]`
- README nie wymienia sześciu opcji bramki; to już A08. `[policzone]`
- `CONTRIBUTING.md:9` instaluje `[dev,ner,judge]`, więc testy DOCX, XLSX, PDF i serwera bramki są pomijane, a dokument o
  tym nie mówi (A118). `[z kodu]`

`CHANGELOG.md`: `[Unreleased]` jest puste, zgodnie z historią. Z commitów od 0.4.0 zmieniających `polanon/` 17 nie rusza
CHANGELOG; większość opisano przy wydaniu. Bez wpisu znalazłem dwa: `9884d15` i `48cf1dc` (A117). `[policzone]`

## 7. Propozycje na R10-R12

Testy:

1. `mask_files` na dwóch DOCX, gdzie druga umowa zaczyna się od nowej osoby; każda kopia odtwarza się wspólnym mapowaniem.
   To samo dla XLSX i dla `mask_file(mapping=...)`.
2. `function_call_output` z listą: część z PESEL-em wychodzi jako token i nie znika.
3. Sędzia z podanym klientem: po `review` klient jest otwarty; własny klient jest zamknięty.
4. Drugie maskowanie do istniejącej kopii ją zastępuje.
5. `import polanon` w podprocesie z zablokowanymi pakietami zewnętrznymi, zamiast samej analizy importów.
6. Mały tokenizer i sieć ONNX utworzone w teście, wczytane przez prawdziwe `tokenizers` i `onnxruntime`.
7. Ponowny przebieg `mutanty_audytu.py --only docs` po dopisaniu testów.

CI i pakiet (zmiany w `.github/workflows` uzasadniają A109-A113):

1. Wydanie uruchamia zestaw CI i publikuje dopiero po nim, z budowaniem w osobnym zadaniu bez `id-token`.
2. Zadanie z `[dev,arbiter]` i cotygodniowy przebieg CI.
3. `docs`, `gateway` i `haystack` w macierzy testującej koło; `docs` także na Windows.
4. `include README.pl.md` w `MANIFEST.in` i testy uruchomione z sdist.

Kolejność: testy 1 i 2, wydanie, zadanie z arbitrem, reszta.

## 8. Czego nie sprawdzono

- Dockera: brak dostępu do demona, więc obrazu nie zbudowałem.
- Windows, macOS i prawdziwych przebiegów GitHub Actions; ustawień repozytorium, które mogą chronić tagi lub środowisko
  `pypi`, z kodu nie widać.
- Eksportu FastPDN i arbitra z prawdziwym modelem.
- Czterech kodów błędów rozszerzenia: `leak_prevented`, `restore_failed`, `masking_failed`, `rate_limited`.
- Treści prozy w README zdanie po zdaniu; porównałem strukturę, liczby, kod i odnośniki.
- Haków `pre-commit` nie uruchomiłem: pobierają repozytoria z sieci.
