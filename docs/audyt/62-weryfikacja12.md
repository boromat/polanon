# R62 - weryfikacja XII (niezależna): R61 i podsumowanie całej pracy

Stan na 27 grudnia 2026, gałąź `audyt/0.5.2`, Python 3.12.14, `pl_core_news_md`, dane zmyślone, bez sieci. „Przed” to `5cf003c` (koniec R60), „R61” `621431b`, „teraz” `60352dc`, `main` to `014bdbc` (= v0.5.2).
Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej. Obraz całości dla właściciela: [RAPORT.md](RAPORT.md#podsumowanie-dla-właściciela).

## Wynik

- **Liczby R61 się powtarzają:** mutanty z ziarna 61 9 ze 140, pokrycie i liczba testów co do sztuki.
- **Na świeżej próbie testy przepuszczają 6 z 55 zepsutych warunków (11%).** Przed R61 było 16% na próbie z ziarna 61, a R61 podała 6% na próbie, pod którą pisano testy.
- **Znalazłem i naprawiłem jeden regres gałęzi, A425:** długi tytuł arkusza znikał z kopii i zostawało słowo „Arkusz”. Nic nie wyciekało.
- Dwa mutanty, które R61 zostawiła bez rozstrzygnięcia, miały znaczenie i mają teraz testy.
- Otwartych A: żadnej znanej. Otwartych B: trzy (A287, A417, A418). Otwartych C: 68.
- Poprzeczka: **kod 0**, 8775 testów, pokrycie 99%.

## 1. Ulepszenie, kryterium, wynik

| Ulepszenie z R61 | Kryterium | R61 podała | Wynik niezależny |
|---|---|---|---|
| Mutanty, ziarno 61 | ocalałe ze 140 | 23 -> 9 | **9 ze 140**, cała próba od nowa; żaden mutant zabity „przed” nie przeżył; działa |
| Mutanty, ziarno 62 | ocalałe | 19 -> 10 ze 125 | dobór próby się zgadza; wyniku nie powtórzyłem, zabrakło czasu |
| Mutanty, `--only docs` | ocalałe z 75 | 10 -> 6 | dobór próby się zgadza; z 6 ocalałych 2 łapią testy z `60352dc`, resztę przyjmuję za raportem |
| Świeża próba | ocalałe, ziarno 63 | nie zmierzono | **6 z 55** (11%), próba urwana czasem, planowanych było 140 |
| Dobór próby | te same mutanty przy tym samym ziarnie | - | 140 ze 140, 125 ze 125 i 75 z 75; działa |
| Pokrycie całości | instrukcje bez testu, z `docs` i Haystackiem | 214 -> 142 z 15 516 | teraz **139 z 15 521**, o 3 mniej dzięki nowym testom `_xlsx.py`; działa |
| Główny zakres | instrukcje bez testu | 119 -> 68 z 12 002 | 68 z 12 002; działa |
| Rozgałęzienia częściowe | liczba | 209 -> 173 | teraz **169**; działa |
| Testy | zaliczone | 8766 | 8766 i 9 nowych: **8775**, 0 porażek; działa |
| Martwy kod | `opening_forms` i parametr `text` nieużywane | usunięte | 0 użyć w kodzie, testach i dokumentacji; działa |
| | `run.py` i `run_agent.py`, same reguły | identyczne | pliki wyniku identyczne z `5cf003c`; działa |
| A421 | zagnieżdżenie 900 / 2000 / 100 000 | - / 503 / 400 | 200 / 503 / 400, nic nie wychodzi; potwierdzone |
| A422 | token „Koziołowi” w indeksie | token Kozieła | potwierdzone; to token nazwiska „Kozieł”, nie „Adam Kozieł” |

Pokrycie per moduł, przed / R61 / teraz:

| Moduł | Przed | R61 | Teraz | Bez testu teraz |
|---|---|---|---|---|
| `fastpdn.py` | 43% | 100% | 100% | 0 |
| `docs/_pdf.py` | 89% | 94% | 94% | 7 |
| `docs/_docx_text.py` | 91% | 96% | 96% | 3 |
| `guards/arbiter.py` | 91% | 96% | 96% | 5 |
| `docs/_segments.py` | 94% | 94% | 94% | 3 |
| `docs/_places.py` | 94% | 94% | 94% | 7 |
| `docs/_xlsx.py` | 94% | 95% | 95% | 18 (R61: 21) |
| `judge/parsing.py` | 96% | 100% | 100% | 0 |
| `integrations/haystack.py` | 97% | 99% | 99% | 3 |
| `gateway/payloads.py` | 99% | 99% | 99% | 1 |

## 2. Jak mierzyłem mutanty

- R61 ponowiła tylko mutanty, które wcześniej przeżyły, i to pod nie pisała testy. Tu ziarno 61 poszło **w całości**, także mutanty zabite „przed”, na własnych danych pokrycia.
- Kolejność losowania zależy od pokrycia, więc samo `--seed 61` na dzisiejszym kodzie daje inną próbę. Listę odtworzyłem z danych „przed” i źródeł z `5cf003c`, a numery linii przeniosłem na dzisiejszy kod.
- Wartości „przed” (23 ocalałe, 214 instrukcji) pochodzą z zapisanych danych R61; starego stanu nie mierzyłem ponownie.
- Limit czasu (120 s) i błąd uruchomienia nie liczą się jako przeżycie, jak w R61.
- Ocalałe z ziarna 61 to te same miejsca, które podała R61: `_matching.py:611` i `:1027`, `_places.py:245`, `_segments.py:187`, `_streets_without_a_number.py:312` i `:314`, `secrets.py:586`, `index.py:934` i `_xlsx.py:878` (w R61 linia 870).
- **Świeża próba (ziarno 63, dzisiejsze pokrycie), pod którą nikt nie pisał testów: 6 z 55, 1 z limitem czasu.** To jest właściwa miara. Próba jest mała, więc pokazuje rząd wielkości.

| Ocalałe z ziarna 63 | Zmiana |
|---|---|
| `docs/_ooxml.py:282` | `label.quoted and (not text.isdigit())  ->  label.quoted or not text.isdigit()` |
| `docs/_xlsx.py:193` | `left < 0  ->  left <= 0` |
| `docs/ocr.py:146` | `width * height > MAX_OCR_PIXELS  ->  width * height >= MAX_OCR_PIXELS` |
| `allowlist.py:396` | `not words or not self._phrases  ->  not words and (not self._phrases)` |
| `fastpdn.py:130` | `prefix or None  ->  prefix and None` |
| `guards/_tables.py:336` | `not in_quotes or '"' not in line  ->  not in_quotes and '"' not in line` |

## 3. Nowe znaleziska i naprawy

| ID | Waga | Co | Stan |
|---|---|---|---|
| **A425** | C | tytuł arkusza ponad 31 znaków albo nagłówek tabeli ponad 255, bo token jest dłuższy od wartości, stawał się w kopii słowem „Arkusz”; reszta tytułu ginęła | naprawione w `60352dc`: „Wiz. ur. 14.05.1985 i 3.02.1991” daje „Wiz. ur. <DATA_URODZENIA_1> i” |
| A108 | B, zamknięte | `_xlsx.py:434` i `:583`: R61 zostawiła te mutanty bez rozstrzygnięcia | **mają znaczenie**: nagłówek tabeli rozjeżdżał się z nazwą kolumny albo kopia padała; test w `60352dc` |
| A351 | C | rejestr miał ją za otwartą | zamknięta: pusty model i `nan` odrzuca już R59 |

- **A425 to regres tej gałęzi** (R16, `5689f13`), niewykryty przez żadną wcześniejszą rundę. Na `main` ten sam tytuł wychodzi jawnie, z datą urodzenia.
- Tytuł jest teraz skracany między tokenami, więc nadmiarowy tekst nadal ginie. Pozwala na to limit Excela, nie biblioteka.
- Testy: `tests/test_docs_tables_r62.py`, 9 przypadków. Siedem usterek w kopii `_xlsx.py`: złapane 6, a siódma (`<` zamiast `<=`) nie zmienia wyniku.
- A417 i A418 sprawdziłem na dzisiejszym kodzie: 6 z 6 zapisów A417 i 2 z 2 nagłówków A418 nadal jawne.

## 4. Higiena repozytorium

| Sprawdzenie | Wynik |
|---|---|
| `main`, `origin/main`, `v0.5.2` | ten sam commit `014bdbc`; `main` nie zmieniał się od utworzenia klonu |
| Tagi | żadnego na gałęzi, najnowszy to `v0.5.2` |
| `polanon-audyt.{bundle,diff,patch}` | brak w drzewie i w całej historii |
| `CHANGELOG.md` | zmiany tylko w `[Unreleased]`, żadna linia z wydań nie zniknęła |
| Wersja | `0.5.2` |
| Tematy commitów | wszystkie w Conventional Commits, bez commitów scalających |
| Rejestr | 425 pozycji, bez powtórzonych numerów |

## 5. Cała praca od R01

Tabele partii, sha i liczby przed/po są w [RAPORT.md](RAPORT.md#co-domknięto-partia-po-partii). Skrót `[policzone]`:

| | Znaleziska | Zamknięte | Otwarte |
|---|---|---|---|
| A | 29 | 29 | 0 |
| B | 141 | 138 | 3 (A287, A417, A418) |
| C | 255 | 187 | 68 |

Rund z raportem jest 65: R01-R62 i R71-R73. R63 tylko dokończyła R40.

## 6. Poprzeczka

`PO_KOLEI=1 bash docs/audyt/poprzeczka.sh .venv312 KATALOG` na `60352dc`: **kod 0**, 10,6 minuty, szczyt pamięci całego zlecenia 1,8 GB.

| Krok | Wynik |
|---|---|
| 12 haków pre-commit, `ruff check .`, `ruff format --check .`, `mypy polanon` | kod 0 |
| `pytest`, 6 torów po kolei | **8775 zaliczonych**, 0 porażek, 1 pominięty (brak `tesseract`) |
| Pokrycie | **99%**, próg 90% |

Tory zapisywały też, który test wykonał którą linię. **Osobnego przebiegu `pytest -q --cov=polanon --cov-report=term-missing` nie było:** skrypt uruchamia te same testy z pokryciem, a zlecenie ma limit 45 minut. Po poprzeczce zmieniły się tylko pliki w `docs/audyt`.

## 7. Czego nie sprawdziłem

- CI na GitHubie, Windows, ARM, obrazu Dockera, Worda i Excela, `tesseract`, FastPDN, dostawców i zbiorów zewnętrznych.
- Pythona 3.11 i 3.13, czasu i pamięci (`progi_wydajnosci.py`) oraz wykrywania ze spaCy osobnym pomiarem. Benchmarki z modelem są w poprzeczce i przechodzą.
- Próby plików prywatności z R40 (A287).
- Ziarna 62 i próby `--only docs` od nowa: sprawdziłem tylko dobór mutantów.
- Czy ocalałe z ziarna 63 są nieszkodliwe: przeczytałem same zmiany, bez dowodu. Należą do A108.
