# R69 - ulepszenia V: higiena testów i dług techniczny

Stan na 27 grudnia 2026, gałąź `audyt/0.5.2`, Python 3.12.14, dane zmyślone, bez sieci. „Przed” to `02e82da` (koniec R68). Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## Wynik

| Pomiar | Przed | Po |
|---|---|---|
| Mutanty, ziarno 69, cały kod: przeżyły | 17 ze 140 (12%) | **4 ze 140 (3%)** |
| Mutanty, ziarno 70, cały kod | 16 ze 126 (13%) | **9 ze 126 (7%)** |
| Mutanty, ziarno 69, `--only docs` | 8 z 75 (11%) | **6 z 75 (8%)** |
| Mutanty, świeża próba, ziarno 71 | nie mierzono | **6 z 54 (11%)** |
| Instrukcje bez testu, z `docs` i Haystackiem | 140 z 15 914 | **88 z 15 912** |
| Rozgałęzienia częściowe | 170 z 6152 | **128** |
| Bez `docs` i Haystacka | 70 z 12 376 | **48 z 12 374** (99%) |
| Testy | 9199 | **9313** |
| `run.py`, 26 zbiorów, i `run_agent.py` (reguły) | 27 wyników | identyczne |
| `progi_wydajnosci.py`, czas i pamięć (reguły) | progi z R64 | 13 z 13 w progu |

**„Po” w trzech pierwszych wierszach to ci sami mutanci, pod których pisałem testy.** Miarą na przyszłość jest ziarno 71: jego wyników nie znałem, gdy pisałem testy, i nic pod nie nie dopisałem. Pokazuje, że **na nowych miejscach nadal przeżywa około co dziesiąty mutant**, podobnie jak przed tą rundą (12-13%); próba jest za mała, żeby mówić o poprawie.

## 1. Mutanty

- **Jak liczone.** Ponowione zostały mutanty, które przeżyły, na nowych danych pokrycia. Zabitych nie powtarzano, bo testów tylko przybyło.
- **Dwa ostatnie zabite potwierdziłem ręcznie**, na kopii z tą jedną zmianą: `company_pl.py:420` i `docs/extract.py:512`.
- **Nierozstrzygnięte, tak samo przed i po:** 9 z limitem czasu i 2 z błędem uruchomienia w próbach 69 i 70. Nie liczą się jako przeżycie (A461).
- **Ziarno 70 ma 126 mutantów, nie 140:** sesję przerwał limit czasu.

Co psuły mutanty, których nikt nie łapał. Dzisiejszy kod działa dobrze:

| Zepsuty warunek | Skutek |
|---|---|
| `gateway/workers.py:258` | zamknięta bramka uruchamiałaby nowy proces z modelem, a drugi błąd wyrzucałby sprawny |
| `gateway/payloads.py:490` | połowa tokenu wychodziłaby do użytkownika przy dowolnym zdarzeniu strumienia Anthropic |
| `_streets_without_a_number.py:312` | z dwóch oddalonych ulic pierwsza, na początku tekstu, zostawałaby jawna |
| `output_sweep.py:223` | znany NIP przeczytany jako telefon byłby zgłaszany jako nowa dana |
| `docs/_ooxml.py:280` | numer z utraconymi zerami w XML-u nie odzyskiwałby zer |
| `docs/_cells.py:289` | PESEL w kratkach przy dacie urodzenia byłby czytany jak data |
| `guards/arbiter.py:224`, `:228` | arbiter dostawałby fałszywe znaki o granicach i pewności FastPDN |

**Ocalałe, które zostają** `[z kodu]`: głównie granice (`>` i `>=`) w limitach i warunki, które zmieniają tylko szybkość. Z ziarna 71 znaczyć mogą `_inflection.py:73` i `guards/international.py:515`. Nie rozstrzygnąłem `index.py:675`, `docs/_xlsx.py:161` i `:321` oraz `_places.py:169`.

## 2. Pusty test (A460)

`test_an_organisation_only_fastpdn_finds_is_never_a_candidate` przechodził także bez reguły, której miał pilnować: nazwę małą literą odrzucał wcześniejszy filtr. Pokazało to pokrycie: linia reguły nie była wykonywana. Nowy przykład do niej dochodzi, a test sprawdza, że FastPDN tę nazwę zgłosił.

## 3. Martwy kod

Przegląd AST: definicje bez odwołań w `polanon/`, parametry, których nikt nie podaje, i kod po `return`.

| Znalezione | Co zrobione |
|---|---|
| `_matching.known_value_matches`: 0 użyć w kodzie i testach od R64 | usunięte |
| `absorb` i `cross_occupied` w `place_known_values`: jedyne wywołanie ich nie podaje | usunięte, opis przeniesiony do `place_needles` |
| gałąź „tekst zmienił długość po zamianie na małe litery” w `_streets_without_a_number._around`: warunek nigdy nie zachodzi, sprawdzone na wszystkich 1 114 112 znakach Unicode `[policzone]` | usunięta; niezmiennika pilnuje nowy test |
| domyślne `allowlist`, `pseudonyms`, `institutions` w czterech prywatnych funkcjach `pipeline.py`: każde wywołanie i tak je podaje | usunięte: zapomniany argument to teraz błąd `mypy`, a nie ciche maskowanie według innych zasad |
| `docs.ocr.ocr_pdf`, `policy.entity_type_for_token`, `_canonical.scheme_digest` | zostają: publiczne API i strażnik schematu tokenów (A423) |
| pozostałe niepokryte linie, które przejrzałem | nietypowe pliki, wyścigi, odmowy i Windows; zabezpieczeń nie usuwałem |

`git diff 02e82da -- polanon`: 4 pliki, +22 / -44 linie. `mypy polanon` czyste, `test_api_compatibility.py` zielony.

## 4. Błąd znaleziony po drodze (A459)

Formuła do zakresu arkuszy innego pliku po maskowaniu miała apostrof w złym miejscu:

| | Zapis w kopii |
|---|---|
| oryginał | `=SUM([1]Kowalski:Nowak!B2)` |
| przed | `=SUM([1]'<OSOBA_1>:Nowak'!B2)` |
| po | `=SUM('[1]<OSOBA_1>:Nowak'!B2)` |

Żadna dana nie wychodziła. Że Excel odrzuca pierwszy zapis, wnioskuję ze składni; w Excelu nie sprawdzałem `[z kodu]`.

## 5. Pokrycie

`coverage report --show-missing`, z `docs` i Haystackiem:

| Moduł | Przed | Bez testu | Po | Bez testu | Co sprawdzają nowe testy |
|---|---|---|---|---|---|
| `docs/_segments.py` | 94% | 3 | **97%** | 2 | wartość w miejscu nie do zapisu zatrzymuje plik i nie trafia do błędu |
| `docs/_places.py` | 94% | 7 | **98%** | 2 | teksty w polach `__slots__`, odmowa dla krotki i miejsca, które nie przyjmie tokenu |
| `docs/_pdf.py` | 94% | 7 | **96%** | 4 | długa odpowiedź formularza w strumieniu, strona nie do ułożenia |
| `docs/ocr.py` | 94% | 3 | **100%** | - | strony skanu rozpoznawane po jednej, na żądanie |
| `docs/_xlsx.py` | 95% | 18 | **96%** | 11 | wynik formuły w komórce z datą, zbyt długie podpowiedzi i listy |
| `docs/_formulas.py` | 97% | 8 | **99%** | 2 | nazwy arkuszy innego pliku |
| `guards/arbiter.py` | 96% | 5 | **97%** | 2 | firma tylko z FastPDN, limit pamięci odczytów |
| `guards/ner.py` | 98% | 5 | **99%** | - | limit pamięci słów i decyzji, linia śladu błędu |
| `guards/recognizers_pl.py` | 99% | 8 | 99% | 2 | dwie szerokości to nie punkt, 60 minut to nie współrzędna, ułamek hektara to nie działka |
| `__main__.py` | 96% | 14 | **97%** | 11 | bez kopii, gdy brak modelu lub hasła; zostaje kod dla Windows |
| `gateway/workers.py` | 97% | 1 | **99%** | 1 | proces po odwołanym wywołaniu wraca do puli |

`guards/_streets_without_a_number.py` miał 94%. Trzy linie bez testu okazały się nieosiągalne i zostały usunięte (część 3), już po pomiarze „po”: tabela wyżej jeszcze je liczy.

## 6. Poprzeczka

`PO_KOLEI=1 bash docs/audyt/poprzeczka.sh`: **kod 0**, wszystkie kroki kod 0; 9311 testów, 1 pominięty (`tesseract`). **Po tym przebiegu** doszły dwa testy, dwa dostały lepsze przykłady i zniknęła nieosiągalna gałąź. Na stanie końcowym powtórzyłem haki, `ruff`, `mypy` i testy w trzech częściach, wszystkie pliki poza benchmarkiem agenta (`test_agent_benchmark.py`). Całej poprzeczki z pokryciem na stanie końcowym nie powtarzałem.

## 7. Czego nie sprawdziłem

- Benchmarków z modelem (`run.py --ner`, `run_agent.py --ner`) osobno; mierzą je testy benchmarków w poprzeczce, zielone.
- Czasu ze spaCy, Windows, Pythona 3.11 i 3.13, prawdziwego FastPDN, tesseracta i Excela.
- Czy każdy ocalały uznany za nieszkodliwy jest równoważny. A287 zostaje otwarte.
