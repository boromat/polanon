# R59 - ulepszenia IV: powierzchnia publicznego API

Gałąź `audyt/0.5.2`, „przed” to `22d6937` (koniec R58). Znaleziska A405-A415 w [ZNALEZISKA.md](ZNALEZISKA.md). Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej. Dane zmyślone, bez sieci, bez zmiany wersji, tagów i `push`.

**Najkrócej:** nazwy były już spójne po R33, R39 i R51, więc żadnej nie zmieniłem. Zostały ustawienia, które po cichu osłabiały maskowanie: `with_ner=None` w Haystacku
i sędzia, który z pustym kluczem zawodził za każdym razem, a tekst szedł dalej. Teraz są odrzucane przy budowie.

## 1. Zakres

| Punkt | Zastane | Zrobione | Kryterium odbioru |
|---|---|---|---|
| 1. Nazwy | spójne, pilnuje ich test z R51 | bez zmian; sygnatury Haystacka pierwszy raz porównane z 0.5.2 | `test_two_ways_to_one_thing_...`, `test_the_components_take_every_call_of_the_release` |
| 2. Domyślne | bezpieczne poza dwiema (część 3) | żadna nie zmieniona | migawka `test_api_compatibility.py` |
| 3. Błędy | 521 z 4230 prób z błędem z głębi | 1 | sonda (część 2) i nowe testy |
| 4. Typy i docstringi | konstruktory Haystacka bez opisu | opisane argumenty i wyjątki; `spacy_model` przyjmuje tam `Path` | `mypy polanon` czysty |
| 5. Zgodność | | zerwania w `CHANGELOG.md`, `[Unreleased]` | testy wydania 0.5.2 (część 4) |

## 2. Co zmienione

Testy są w `tests/test_public_arguments_r59.py`.

| ID | Przed | Po |
|---|---|---|
| A405 | Haystack z `with_ner=None` maskuje samymi regułami; zły magazyn, klucz, `scope`, `digits` wychodzą przy pierwszym dokumencie | odmowa przy budowie |
| A406 | sędzia z pustym `model` lub `api_key`, adresem bez `http://`, złym `timeout` lub `client` zawodzi zawsze, a tekst idzie po samym etapie 1 | odmowa przy budowie |
| A407 | `GatewayConfig(max_body=nan)` przyjęte i niczego nie ogranicza | `ValueError`; także `timeout=0` i zły `instructions` |
| A408 | `mask_files(pliki, "")` pisze do bieżącego katalogu | `ValueError`; bieżący to `"."` |
| A409 | `token_for("PERSON", -1)` daje token, którego nic nie odczyta | `ValueError` |
| A410 | `ml_filter=None` pada dopiero tam, gdzie jest model | `TypeError` zawsze |
| A250 | sędzia w wywołaniu bez pętli: raz `RuntimeError`, raz `ValueError`; napis zamiast listy: raz `ValueError`, raz `TypeError` | jeden błąd, który jest jednym i drugim |
| A411 | `AttributeError` z głębi w Haystacku, bramkach wywołanych wprost, `Span`, magazynie | `TypeError` z nazwą argumentu |

Sonda: wszystkie publiczne wywołania, razem z polami wiadomości, każdy argument z 17 złymi wartościami, te same próby na obu stanach kodu `[policzone]`:

| Wynik próby | Przed | Po |
|---|---:|---:|
| błąd z głębi | 521 | **1** |
| odmowa z nazwą argumentu | 2703 | 3662 |
| przyjęte | 1006 | 567 |
| razem | 4230 | 4230 |

- Pozostały błąd z głębi to klasa podana jako funkcja `taken` w `Pseudonyms.allocate`.
- „Przyjęte” to w większości wartości poprawne: `None` dla argumentu opcjonalnego, pusty tekst, `True`. Nie przejrzałem każdej z 567 osobno.
- `spacy_model` i `fastpdn_dir` nadal nie są sprawdzane przy `with_ner=False`, bo nikt ich wtedy nie czyta.

## 3. Wartości domyślne: do decyzji właściciela

- **`with_ner`** to True w `default_guards`, a False w Haystacku (A413). True byłoby bezpieczniejsze, ale łamie instalacje bez modelu i zmienia tokeny istniejących indeksów.
- **`enabled_entities("")`** daje pusty zbiór, czyli wyłącza maskowanie typów, bez śladu (A412). Ostrzeżenie w logu wdrożyłem i wycofałem: istniejący test pilnuje tam ciszy.
- **`judge_fallback="send_stage1"`** przepuszcza tekst, gdy sędzia zawiedzie. Stan jak w R51; A406 usuwa przypadki, w których zawodził zawsze.

## 4. Zgodność wstecz

- **Nazwy, kolejność i wartości domyślne** bez zmian: migawka 0.5.2 przechodzi.
- **Testy z wydania 0.5.2**, bez plików wymagających modelu: 3675 testów, te same 27 porażek na kodzie przed i po. Pochodzą więc sprzed tej rundy.
- **A250 bez zerwania:** test łapie ten sam błąd obiema dawnymi klasami, w 7 wywołaniach z sędzią i 4 z napisem.
- **Świadome zerwania** to A405-A410: wywołanie, które 0.5.2 przyjmowało, kończy się błędem. Wszystkie są w `CHANGELOG.md`.
- **Najczęściej trafi się** `RemoteJudge(api_key="")` dla lokalnego serwera bez klucza. Nie działało i wcześniej, bo `httpx` odrzuca pusty nagłówek; trzeba podać dowolny tekst.

## 5. Czy testy coś łapią

58 usterek, po jednej w kopii, głównie usunięte sprawdzenia: **złapane 58 z 58**. Kopia bez usterki przechodzi.

## 6. Liczby

| Pomiar | Przed | Po |
|---|---|---|
| `run.py`, 19 zbiorów, `run.py --ner`, `run_agent.py` | 21 plików wyniku | identyczne; `core` 182 i 189 ze 190 |
| Testy | 8577 (R58) | **8653** zaliczone, 0 porażek, 1 pominięty (`tesseract`, w R58 rozpakowany obok) |
| Pokrycie | 99%, 117 instrukcji niepokrytych (R58) | 99%, 117 |

Czas na regułach, najlepszy wynik z 3 procesów na przemian; pamięć to szczyt `tracemalloc`:

| Praca | Przed | Po | Zmiana | MB przed / po |
|---|---:|---:|---:|---|
| 400 krótkich tekstów | 181,1 ms | 181,8 ms | +0,4% | 0,15 / 0,15 |
| 60 wiadomości czatu | 49,2 ms | 49,6 ms | +0,8% | 0,08 / 0,08 |
| 8 e-maili po 1 KB | 49,6 ms | 49,7 ms | +0,3% | 0,09 / 0,09 |
| umowa 30 KB | 156,3 ms | 155,9 ms | -0,3% | 0,82 / 0,82 |
| proza 30 KB | 81,9 ms | 82,2 ms | +0,4% | 0,52 / 0,52 |
| 500 nazwisk | 56,1 ms | 56,4 ms | +0,5% | 0,60 / 0,60 |
| 1000 stałych tokenów | 5,12 ms | 5,17 ms | +1,0% | 0,07 / 0,07 |
| `drop_allowed`, 2000 miejsc | 4,92 ms | 5,25 ms | +6,7% | 0,02 / 0,03 |
| `token_for`, 20 000 razy | 4,41 ms | 5,30 ms | +20,3% | 1,24 / 1,24 |

Dwa ostatnie wiersze to koszt nowych sprawdzeń: 0,05 µs na token i 0,17 µs na miejsce. W całym maskowaniu różnica jest poniżej 1%.

`PO_KOLEI=1 bash docs/audyt/poprzeczka.sh`: **kod wyjścia 0**, wszystkie kroki kod 0, szczyt pamięci 1,26 GB. `PO_KOLEI=1` jest nowe: uruchamia tory jeden po drugim, bo równoległe trzymają kilka modeli naraz.

## 7. Otwarte i niesprawdzone

- **A412:** ostrzeżenie dla pustej listy typów.
- **A413, A414:** domyślne `with_ner` w Haystacku i brak tam `denylist`, `allowlist`, `enabled`, `institutions`, `arbiter`.
- **A251, A284, A346, A347** bez zmian. **A252** zostaje świadomie: Haystack nie połączy wyjścia `dict` z wejściem `Mapping`.
- **A415:** `/tmp` jest pełny od plików poprzednich rund i przerwał jeden przebieg poprzeczki. Niczego cudzego nie usunąłem.
- Nie uruchomiono Pythona 3.11 i 3.13, Windows, `mutanty_audytu.py`, `run_agent.py --ner` ani pomiaru czasu ze spaCy.
