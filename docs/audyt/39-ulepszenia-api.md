# R39 - ulepszenia II: powierzchnia publicznego API

Gałąź `audyt/0.5.2`. „Przed” to `afd6430`, „po” to `2afe90f`. Commity: `4d05709` (nazwy i aliasy), `2afe90f` (komunikaty błędów). Dane zmyślone, bez sieci, bez zmiany wersji, tagów i `push`.
Znaleziska A280-A284 w [ZNALEZISKA.md](ZNALEZISKA.md). Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

R33 ([33-ulepszenia-api.md](33-ulepszenia-api.md)) już rozszerzyła API (`mask`, `restore`, metody dla plików, `Mapping` wszędzie) i niczego nie wycofała. Ta runda poprawia nazwy, które zostały.

## 1. Co się zmieniło

| ID | Przed | Po | Stara forma |
|---|---|---|---|
| A280 | `MaskedTurn.counts()` liczy różne wartości, a `AnonymizationResult.entity_counts` zamaskowane miejsca; nazwa tego nie mówiła. Dwa razy ten sam człowiek to 1 w turze i 2 w wyniku | właściwość `MaskedTurn.value_counts` | alias z `DeprecationWarning` |
| A281 | `ner_available`, `arbiter_available`, ale `polanon.docs.ocr.is_available` | `polanon.docs.ocr_available` | alias z `DeprecationWarning`, także przy `from ... import` i dla `.cache_clear()` |
| A282 | `default_guards(denylist=None)` i `turn(known=None)`: „'NoneType' object is not iterable” | nadal `TypeError`, ale mówi, żeby argument pominąć | bez zmian |
| A283 | tura lub `MaskedChunks` zamiast mapowania: „'MaskedTurn' object has no attribute 'get'” | `TypeError`: podaj `.mapping` | w `restore` był `AttributeError` |

**`None` jest odrzucane celowo:** lista nazw, która się nie wczytała, zostawiłaby je jawne bez słowa.

**Bez zmian:** wartości domyślne i kolejność argumentów. W publicznych funkcjach `polanon`, `polanon.docs`, `polanon.report` i `polanon.keyfile` nie ma domyślnej listy, słownika ani zbioru, ani nazwy spoza `snake_case`; pilnuje tego test.

Aliasy zostają co najmniej do podniesienia drugiego numeru wersji; tę zasadę dopisałem do `CONTRIBUTING.md`. README nie używało żadnej ze starych nazw, więc oba pliki są bez zmian. `llms.txt` i `CHANGELOG.md` uzupełnione.

**Co może zauważyć użytkownik:** `-W error::DeprecationWarning` zatrzyma kod ze starą nazwą, a test, który podmienia `ocr.is_available`, przestanie działać: biblioteka pyta teraz `ocr.ocr_available`.

## 2. Zgodność wstecz

`tests/test_api_stability.py`, 26 testów; na `main` pliku nie ma, na gałęzi przechodzą na 3.11.16, 3.12.14 i 3.13.15.

- **Stare nazwy:** działają, ostrzegają raz, podają następcę i wskazują wiersz użytkownika.
- **15 grup wywołań zapisanych jak dla 0.5.2** działa bez ostrzeżenia. Te same 15 przechodzi na kodzie z `v0.5.2`, więc to naprawdę stare wywołania.
- **Biblioteka nie używa własnych starych nazw**, a import i maskowanie z `-W error::DeprecationWarning` przechodzą.
- Migawka z R33 (`test_api_compatibility.py`) nadal porównuje każdą sygnaturę z 0.5.2.
- **Czy test coś łapie:** 13 celowych usterek w kopii (zły typ ostrzeżenia, zły `stacklevel`, zgubiony `cache_clear`, stara nazwa w bramce i inne), złapane wszystkie.

## 3. Smoke test

```
a = polanon.Anonymizer(polanon.default_guards(with_ner=False))
a.anonymize_sync("Jan Kowalski, PESEL 50810112354")
  <OSOBA_1>, PESEL <PESEL_1> {'<OSOBA_1>': 'Jan Kowalski', '<PESEL_1>': '50810112354'}
polanon.mask("Jan Kowalski, PESEL 50810112354", with_ner=False).anonymized
  <OSOBA_1>, PESEL <PESEL_1>
```

**`polanon.anonymize_sync` jako funkcja modułu nie istnieje i nie istniała w 0.5.2**, to metoda `Anonymizer`. Wywołaniem na jeden tekst jest `polanon.mask` (R33). Drugiej nazwy na to samo nie dodałem.

## 4. Liczby

| Pomiar | Przed | Po |
|---|---|---|
| Testy | 6449, 1 pominięty | **6475**, 1 pominięty (`tesseract`) |
| Pokrycie | 98%, 118 instrukcji niepokrytych | 98%, 118 |
| `run.py` / `run.py --ner` | 182 / 189 ze 190 | identyczny plik wyniku |
| `run.py`, `documents_blind` i `documents_plain`, same reguły | 2 pliki wyniku | identyczne |
| `run_agent.py` i `run_agent.py --ner` | 2 pliki wyniku | identyczne |
| Szczyt pamięci, 8 korpusów, same reguły | 0,1-14,3 MB | identyczny |

| Czas, same reguły, mediana z 3 przebiegów na przemian | Przed | Po |
|---|---|---|
| czat | 10 ms | 9 ms |
| email | 38 ms | 38 ms |
| umowa | 363 ms | 361 ms |
| cv+zalacznik | 1401 ms | 1435 ms |
| 500 PESEL | 86 ms | 85 ms |
| 500 nazwisk | 222 ms | 222 ms |
| 2000 nazwisk | 941 ms | 931 ms |
| proza bez danych | 284 ms | 284 ms |

Różnica w `cv+zalacznik` (+2,4%) to rozrzut `[z kodu]`: maskowaniu doszło jedno sprawdzenie typu mapowania na wywołanie, niezależne od długości tekstu.
Narzędzia `mutanty_audytu.py` nie uruchamiałem, zastępuje je 13 usterek z części 2. Czasu i pamięci ze spaCy nie mierzono.

`bash docs/audyt/poprzeczka.sh .venv312`, kod wyjścia 0:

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
TOTAL                                  10463    118   3792     98    98%
```

## 5. Otwarte

- **A284:** `sweep` nazywa tekst `restored_text`, a reszta wywołań `text`. Nazwa mówi, który tekst podać, więc została, jak w R33.
- **A251:** `unknown_blocks` (`raise`, `drop`, `keep`) i `GatewayConfig.unsupported` (`refuse`, `drop`, `pass`) to ten sam wybór w dwóch słownikach. Alias pola w `GatewayConfig` dałby dwa pola, które mogą sobie przeczyć, a decydują, czy plik wyjdzie bez maski. Lepiej zmienić to raz, w 0.6.
- **A250, A252** bez zmian: typy wyjątków oraz `mapping: dict` w Haystacku.
