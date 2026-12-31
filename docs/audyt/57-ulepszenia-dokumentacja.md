# R57 - ulepszenia IV: dokumentacja i DX

Gałąź `audyt/0.5.2`, Python 3.12.14. „Przed” to `03332c1` (koniec R73). Dane zmyślone, bez sieci i bez prawdziwych modeli.
Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej. Znaleziska A387-A390 i A333 w [ZNALEZISKA.md](ZNALEZISKA.md).

**Najkrócej:** dokumenty były w większości zgodne z kodem (R31, R37, R49). Rozjechała się jedna liczba w obu README, a pierwszy kontakt
psuły pomyłki, na które biblioteka odpowiadała ciszą: `polanon umowa.docx` „maskowało” nazwę pliku i kończyło się kodem 0.

## 1. Zakres i kryteria odbioru

| Punkt | Zastane | Zrobione | Kryterium odbioru |
|---|---|---|---|
| 1. README: opcje i bramka | zgodne z parserami | zdanie o pliku bez `--file` | dotychczasowe testy tabel, zielone |
| 1. README: szybki start | działa | bez zmian | wynik w czystym środowisku, część 2 |
| 1. README: liczby | **93%** przy samych regułach, benchmark drukuje 96% (A389) | 96% w obu README, po dwa miejsca | nowy test liczy benchmark i porównuje z README; na starych plikach pada |
| 1. README: Presidio | zgodne | bez zmian | przeliczenie z `benchmarks/README.md`, część 4 |
| 2. `docs/EXTENSION_API.md` | przykłady strażnika, sędziego i magazynu działają | `JudgeFallback`, dwa wiersze w tabeli pomyłek | testy uruchamiają przykłady i porównują wynik |
| 3. `examples/` | żaden przykład nie czytał DOCX ani XLSX | `office_offline.py` | test uruchamia go w osobnym procesie: model nie dostaje oryginału, osoba ma ten sam token w obu plikach |
| 4. `llms.txt` | zgodny | nowy przykład | testy nazw, typów i odnośników, zielone |
| 5. Komunikaty | część 3 | pięć pomyłek nowego użytkownika | testy każdej; `mypy` czysty |
| 6. `CONTRIBUTING.md` | zgodne z `importorskip` | wiersz `examples/` podaje też dodatek `docs` | test porównuje tabelę z `importorskip` |
| 7. `CHANGELOG.md` | brak części o tym, czego świadomie nie zmieniono | nowa część „Left as it was, on purpose” i wpisy tej rundy | wersja dalej `0.5.2`, tagów nie dodano |

**Czy nowe testy coś łapią:** na kodzie i dokumentach sprzed rundy pada 18 nowych przypadków, teraz żaden.

## 2. Co uruchomiłem jako nowy użytkownik

Paczka zbudowana z tej gałęzi, zainstalowana w pustym środowisku **bez żadnej zależności**:

| Próba | Wynik |
|---|---|
| `polanon "Jan Kowalski, PESEL 50810112354"` | dokładnie jak w README |
| trzy pierwsze bloki Pythona z każdego README | 6 z 6 wyników zgodnych co do znaku |
| `tools`, `streaming`, `refusal`, `documents` i `rag` z końcówką `_offline.py` | kod 0 |
| `--file umowa.docx`, `--ner`, `--save-key` i `polanon-gateway` bez dodatków | każde podaje polecenie `pip install`, którego brakuje |

`python examples/office_offline.py`, z dodatkiem `docs`:

```text
umowa.docx, as a model reads the masked copy:
  Umowę zawarto z: <OSOBA_1>, PESEL <PESEL_1>.
  Strona	E-mail
  <OSOBA_2>	<EMAIL_1>
raty.xlsx, as a model reads the masked copy:
  ## Arkusz: Raty
  Nazwisko	PESEL	Rata 1	Rata 2
  <OSOBA_1:nazwisko>	<PESEL_1>	600	600
What the reader gets:
  Jan Kowalski (PESEL 50810112354) ma do zapłaty 2 raty po 600 zł, pierwszą do 10.01.2027.
```

## 3. Komunikaty przed i po

Ok. 30 pomyłek w wierszu poleceń i bramce oraz ok. 40 w Pythonie. Większość miała już jasną odpowiedź. Te nie miały:

| Pomyłka | Przed | Po |
|---|---|---|
| `polanon umowa.txt > wynik.txt` | w pliku napis `umowa.txt`, kod 0 | kod 2: „name it with --file umowa.txt” |
| `polanon --file pusty.txt` | rada: podaj tekst przez `--file` | „pusty.txt holds no text” |
| `polanon-gateway --port 99999` | baner „działam”, potem traceback z `asyncio` | kod 2: „give a number from 1 to 65535” |
| mapowanie na odwrót albo tokeny bez nawiasów (A333) | cisza, nic nie zostaje przywrócone | `UserWarning` przy wierszu użytkownika, bez cytowania wartości |
| sędzia ze zwykłym `def review` (A333) | „failed with TypeError” | „its review() is a plain def: write it as async def review” |

**Zgodność wstecz.** Sygnatury się nie zmieniły. Zachowanie zmienia się w jednym miejscu: `polanon X`, gdy `X` to istniejący plik, kończy się teraz kodem 2.
Same słowa można podać standardowym wejściem. Mapowanie na odwrót i sędzia bez `async` nadal nie zatrzymują programu, jak proponowała R49.

## 4. Tabela Presidio `[policzone]`

Z liczb w `benchmarks/README.md`, 5255 wartości OpenPII:

| | W całości | Udział | W README |
|---|---|---|---|
| polanon ze spaCy | 3765 | 71,6% | 72% |
| z arbitrem | 4032 | 76,7% | 77% |
| z arbitrem i sędzią | 4969 | 94,6% | 95% |
| Presidio | 3456 | 65,8% | 66% |

Różnica to 5,9 punktu („sześć”), a fałszywych alarmów jest 8,8 raza mniej (README mówi ostrożnie „osiem”). Na 13 własnych dokumentach: 182 i 189 ze 190 (uruchomione dziś) wobec 127 Presidio.
**To sprawdzenie rachunku, a nie nowy pomiar:** Presidio, OpenPII i KPWr nie są tu zainstalowane, więc ich liczby pochodzą z 20 grudnia.

## 5. Liczby przed i po

| Pomiar | Przed | Po |
|---|---|---|
| `run.py`, 10 zbiorów, i `run_agent.py`, same reguły | wzór | identyczny wynik |
| `run.py` i `run_agent.py` ze spaCy | wzór | identyczny wynik |
| Czat, najlepszy z 5 procesów na przemian | 1,585 ms | 1,589 ms (+0,2%, w szumie) |
| Dokument, 60 akapitów | 35,80 ms | 35,85 ms (+0,1%, w szumie) |
| `restore` krótkiej odpowiedzi | 2,40 µs | 2,52 µs (**+5%**) |
| Szczyt `tracemalloc`, dokument | 0,190 MB | 0,190 MB |

`restore` jest wolniejsze o ok. 0,12 µs na wywołanie, niezależnie od długości mapowania: to cena sprawdzenia, czy pierwszy klucz jest tokenem.
Bez niego mapowanie na odwrót dalej przechodziłoby po cichu. Pierwsza wersja kosztowała 0,19 µs.

`bash docs/audyt/poprzeczka.sh .venv312 KATALOG`, z `TMPDIR` na dysku: **wyjście 0** `[policzone]`. Później zmieniły się tylko pliki w `docs/audyt`.

| Krok | Przed (R73) | Po |
|---|---|---|
| haki pre-commit, `ruff check .`, `ruff format --check .`, `mypy polanon` | kod 0 | kod 0 |
| `pytest`, 6 torów | 8531 zaliczonych, 1 pominięty | **8552** zaliczone, 1 pominięty (brak `tesseract`) |
| Pokrycie | 99%, 117 instrukcji niepokrytych | 99%, 117 |

## 6. Otwarte i niesprawdzone

- **A390** (C): `--upstream https://api.openai.com` bez `/v1` jest przyjmowane, a każda rozmowa kończy się błędem 404 od dostawcy. Część dostawców naprawdę nie ma `/v1`,
  więc nie odrzucam. Propozycja: gdy adres nie ma ścieżki, a dostawca odpowiada 404, dopisać podpowiedź w logu.
- A274 (cytat w wyjątku) i A369 (numery faktur) dalej czekają na decyzję właściciela, a A237 (własne strażniki w wierszu poleceń) jest otwarte.
- `docs/EXTENSION_API.md` i `llms.txt` są tylko po angielsku.
- Nie uruchomiono: instalacji z PyPI, obrazu Dockera, Pythona 3.11 i 3.13, Windows, arbitra, samego Presidio. Nie powtórzono mutantów z R08.
- `/tmp` jest pełny (A368): leżą tam pliki dawnych rund, m.in. `/tmp/r46` i `/tmp/r47`. Nie usuwałem ich.
