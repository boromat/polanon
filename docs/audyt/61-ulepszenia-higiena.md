# R61 - ulepszenia IV: higiena testów i dług techniczny

Stan na 27 grudnia 2026, gałąź `audyt/0.5.2`, Python 3.12.14, dane zmyślone, bez sieci. „Przed” to `5cf003c` (koniec R60). Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## Wynik

| Pomiar | Przed | Po |
|---|---|---|
| Mutanty, ziarno 61, cały kod: przeżyły | 23 ze 140 (16%) | **9 ze 140 (6%)** |
| Mutanty, ziarno 62, cały kod | 19 ze 125 (15%) | **10 ze 125 (8%)** |
| Mutanty, ziarno 61, `--only docs` | 10 z 75 (13%) | **6 z 75 (8%)** |
| Instrukcje bez testu, z `docs` i Haystackiem | 214 z 15 518 | **142 z 15 516** |
| Rozgałęzienia częściowe | 209 z 5980 | **173** |
| Główny zakres pokrycia | 119 z 12 004 | **68 z 12 002** (99%) |
| Testy | 8653 | **8766** |
| `run.py`, `run_agent.py` (same reguły) | 182 ze 190, 0 nadmiarowych | identyczne wyjście (`diff`) |
| `progi_wydajnosci.py`, czas i pamięć, same reguły | progi z R55 | 11 z 11 w progu, kod 0 |

**„Po” to ci sami mutanci z nowymi testami, a testy pisałem pod nich.** Spadek pokazuje zamknięte luki, a nie skuteczność na świeżej próbie: po R61 żadnej nie zmierzono (część 5).

## 1. Mutanty

- **Jak liczone.** „Po” to ponowienie wszystkiego, co „przed” nie zostało zabite, na nowych danych pokrycia. Zabitych nie powtarzano, bo testów tylko przybyło. Limit czasu i błąd uruchomienia nie liczą się jako przeżycie.
- **Ziarno 62 ma 125 mutantów, nie 140:** sesję przerwał limit czasu. Liczbę odtworzyłem z kolejności losowania i zapisanych ocalałych `[policzone]`.
- **Narzędzie** (`benchmarks/mutanty_audytu.py`): `--count` daje powtarzalną próbę, `--again` ponawia tylko niezabite, `--models` ogranicza pamięć (szczyt całego zlecenia 1,5 GB), a wyniki zapisują się po każdym mutancie.

Co psuły najważniejsze mutanty, których nikt wcześniej nie łapał. Dzisiejszy kod działa dobrze:

| Zepsuty warunek | Skutek |
|---|---|
| `gateway/payloads.py:1079` | opis w `items` schematu narzędzia szedłby do dostawcy niezamaskowany |
| `gateway/_server.py:56` | bezczynne połączenie zostawałoby otwarte ponad limit bramki |
| `gateway/app.py:1588` | wstrzymany fragment strumienia wychodziłby pod nazwą innego zdarzenia |
| `docs/_docx.py:208` | w kopii zostawałby obraz, do którego prowadzi tylko usunięty osadzony plik |
| `docs/_docx.py:545` | etykieta i wartość w tabeli z jednym wierszem byłyby czytane osobno |
| `docs/_ooxml.py:215` | dwadzieścia cyfr w dowolnym miejscu uchodziłoby za numer czcionki |
| `leaks.py:62` | liczba w payloadzie byłaby zgłaszana jako wyciek adresu |

**Ocalałe, które zostają** `[z kodu]`: głównie granice (`>` i `>=`) i warunki, które zmieniają tylko szybkość, np. `_matching.py:1027`, `_segments.py:104` i `:187`, `_fastpdn.py:272`, `international.py:430`. Znaczyć mogą `index.py:500` (A424) oraz `docs/_xlsx.py:434` i `:583` (nagłówki tabel), których nie rozstrzygnąłem.

## 2. Martwy kod

Przegląd AST: nazwy, których nic w `polanon/` nie używa, nieużywane parametry i kod po `return`; do tego lista niepokrytych linii.

| Znalezione | Co zrobione |
|---|---|
| `_known_parts.opening_forms`: 0 użyć w kodzie, testach i dokumentacji | usunięte, opis przeniesiony do `form_keys` |
| parametr `text` w `institutions._stop_after` | usunięty |
| `docs.ocr.ocr_pdf`: woła ją tylko jeden test | zostaje: moduł jest publiczny (A423) |
| `policy.entity_type_for_token`, `_canonical.scheme_digest` | zostają: publiczne API i strażnik schematu tokenów |
| `except RecursionError` w bramce, `app.py:1087` | zostaje, bo zmienia kod odpowiedzi (A421) |
| pozostałe niepokryte linie, które przejrzałem | to nietypowe pliki, wyścigi i odmowy; nie usuwałem zabezpieczeń |

`git diff 5cf003c -- polanon`: 2 pliki, +11 / -17 linii. `mypy` i `pytest` czyste, `test_api_compatibility.py` zielony.

## 3. Pokrycie

`coverage report --show-missing`, z `docs` i Haystackiem, moduły z największą zmianą:

| Moduł | Przed | Bez testu | Po | Bez testu | Co sprawdzają nowe testy |
|---|---|---|---|---|---|
| `fastpdn.py` | 43% | 68-146 | **100%** | - | eksport czyta prawdziwy `onnxruntime`; model czytający inaczej niż oryginał jest odrzucany |
| `docs/_pdf.py` | 89% | 12 | **94%** | 7 | dwie kolumny z przerwą, formularz i tabela czytane w poprzek, pola dziedziczone |
| `docs/_docx_text.py` | 91% | 7 | **96%** | 3 | puste wiersze, ramki w komórkach, komentarze XML |
| `guards/arbiter.py` | 91% | 15 | **96%** | 5 | leniwe wczytanie modelu, obcy zakres zostaje zamaskowany |
| `docs/_segments.py` | 94% | 3 | 94% | 3 | bez zmian: trzy odmowy bez testu |
| `docs/_places.py` | 94% | 7 | 94% | 7 | bez zmian |
| `docs/_xlsx.py` | 94% | 23 | 95% | 21 | daty z formuł, komentarze, właściwości, arkusz z wykresem |
| `judge/parsing.py` | 96% | 3 | **100%** | - | rady po błędzie sędziego nie cytują klucza |
| `integrations/haystack.py` | 97% | 9 | **99%** | 3 | bajty w cp1250, NaN, daty z godziną |
| `gateway/payloads.py` | 99% | 4 | 99% | 1 | żądanie bez wiadomości, szczegóły rozumowania w strumieniu |

## 4. Poprzeczka

`PO_KOLEI=1 bash docs/audyt/poprzeczka.sh .venv312 KATALOG`: **kod 0**. Haki, `ruff check`, `ruff format`, `mypy` czyste; 8766 testów, 1 pominięty (`tesseract`). Potem zmieniły się tylko dwa testy i pliki w `docs/audyt`; te testy uruchomiłem osobno i przechodzą.

## 5. Czego nie sprawdziłem

- **Świeżej próby po zmianach** (ziarno 63 było przygotowane) i próby plików prywatności z R40: zabrakło czasu. A287 ma nowe testy `leaks.py`, ale zostaje otwarte.
- Czasu ze spaCy (`progi_wydajnosci.py --ner`).
- `run.py --ner` i `run_agent.py --ner` osobno; z modelem mierzą je testy benchmarków w poprzeczce, zielone.
- Czy ocalałe uznane za nieszkodliwe są równoważne w każdym przypadku.
- Windows, Pythona 3.11 i 3.13, prawdziwego FastPDN i tesseracta.
