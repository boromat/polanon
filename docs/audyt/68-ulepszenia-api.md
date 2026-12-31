# R68 - ulepszenia V: powierzchnia publicznego API

Gałąź `audyt/0.5.2`, „przed” to `8a4b037` (koniec R67). Znaleziska A414 i A454-A458 w [ZNALEZISKA.md](ZNALEZISKA.md). Dane zmyślone, bez sieci, bez zmiany wersji, tagów i `push`.

**Najkrócej:** maskowniki Haystacka przyjmują teraz ustawienia `Anonymizer` i `default_guards` pod tymi samymi nazwami. Wszystkie zmiany sygnatur to dokładki: żadna nazwa, kolejność ani wartość domyślna się nie zmieniła. Do decyzji zostaje A457: `institutions="masked"` bez modelu chroni mniej niż ustawienie domyślne.

## 1. Sygnatury przed i po

Zrzut `inspect.signature` dla `polanon.__all__` i modułów publicznych, porównany przez `diff` `[policzone]`. Poza tą tabelą nie zmieniło się nic.

| Wywołanie | Przed | Po |
|---|---|---|
| `default_guards` | 7 parametrów | dochodzi `cache_texts: int = 20000` |
| `PolanonDocumentMasker`, `PolanonQueryMasker` | `store`, `key`, `scope`, `digits`, `with_ner`, `spacy_model`, `mode`, `ml_filter` | dochodzą `enabled=None`, `allowlist=None`, `institutions="readable"`, `arbiter=False`, `fastpdn_dir=None`, `cache_texts=20000`, tylko po nazwie |
| `MaskedChunks` | bez metod | dochodzi `restore(text)` |
| `replacement_report` | `AnonymizationResult` albo mapowanie | także `MaskedChunks` |

`polanon.__all__` bez zmian.

## 2. Co zmienione

Testy są w `tests/test_public_settings_r68.py`.

| ID | Przed | Po | Kryterium odbioru |
|---|---|---|---|
| A414 | Haystack bez `enabled`, `allowlist`, `institutions`, `arbiter` | są, także w zapisanym potoku; złe wartości odrzucane przy budowie | maskuje znak w znak jak `Anonymizer` z tym ustawieniem, przed zapisem i po wczytaniu |
| A454 | pamięć tekstów wyłącza się tylko ręcznie złożoną listą detektorów | `default_guards(cache_texts=0)`; bramka używa tego samego | wartość dociera do obu detektorów z modelem |
| A455 | `NerGuard(cache_texts=None)` pada przy pierwszym tekście | `TypeError` przy budowie | test złych i dotąd przyjmowanych wartości |
| A456 | `MaskedChunks` bez `restore` i bez raportu | jest jedno i drugie; tura w raporcie i wynik w `save_mapping` dostają radę „pass the .mapping” | wynik równy `restore` i raportowi z mapowania |
| A457 | dokumentacja obiecuje, że `"masked"` maskuje nazwy sądów | mówi, że potrzeba do tego modelu | opis; zachowanie bez zmian |

- **`denylist` w Haystacku nie ma.** Nazwy do ukrycia podaje się w `known` metody `run`, bo zapisany potok trzymałby je jawnie.
- **Nazwy z `allowlist` są zapisywane:** i tak idą do modelu czytelne. Gotowego obiektu `Allowlist` zapisać się nie da i zapis kończy się błędem, a nie cichym pominięciem.
- **Nowe ustawienie nie zostanie zapomniane:** test porównuje parametry maskowników z `Anonymizer` i `default_guards`.

## 3. Zgodność wstecz

- **Migawka 0.5.2** (`test_api_compatibility.py`) przechodzi bez zmian.
- **Potok zapisany przez 0.5.2** wczytuje się i maskuje tak samo (nowy test). W drugą stronę nie: potoku zapisanego teraz 0.5.2 nie wczyta. Jest to w `CHANGELOG.md`.
- **Test z R59 poluzowany:** wymagał sygnatur Haystacka identycznych z 0.5.2. Teraz wymaga, żeby stare parametry zostały na swoich miejscach, a nowe miały wartość domyślną i były tylko po nazwie.
- **Testy z wydania 0.5.2**, bez pięciu plików, które potrzebują modelu: te same 27 porażek na kodzie przed i po.

## 4. Wartości domyślne

Żadnej nie zmieniłem.

- **A457, do decyzji:** „Piszę do Sądu Rejonowego w Rzeszowie, ul. Długa 5, 35-001 Rzeszów.” przy samych regułach: `"readable"` daje „w <MIEJSCE_1>”, a `"masked"` zostawia „w Rzeszowie”. Z modelem `"masked"` daje `<FIRMA_1>`. Naprawa zmieniłaby tokeny pytań wobec indeksu zrobionego w tym trybie, więc proponuję ją przy 0.6.
- **A412, A413** bez zmian, dalej do decyzji.

## 5. Czy testy coś łapią

38 usterek, po jednej w kopii: **złapane 38 z 38**. Pierwszy przebieg dał 37: test `MaskedChunks.restore` nie odróżniał mapowania dokumentu od mapowania pierwszego ustępu i został poprawiony.

## 6. Liczby

| Pomiar | Przed | Po |
|---|---|---|
| `run.py`, 26 zbiorów, `run.py --ner`, `run_agent.py` | 28 plików wyniku | identyczne; `core` 182 i 189 ze 190 |
| Testy | 9143 (bez nowego pliku) | **9199** zaliczonych, 0 porażek, 1 pominięty (brak `tesseract`); 56 nowych |
| Pokrycie | 99%, 70 instrukcji niepokrytych (R67) | 99%, 70 |

Czas na regułach, najlepszy wynik z 3 procesów na przemian; pamięć to szczyt `tracemalloc`:

| Praca | Przed | Po | Zmiana | MB przed / po |
|---|---:|---:|---:|---|
| 400 krótkich tekstów | 405,5 ms | 400,7 ms | -1,2% | 0,59 / 0,59 |
| umowa 30 KB | 132,4 ms | 133,0 ms | +0,4% | 0,85 / 0,85 |
| 60 wiadomości czatu | 158,7 ms | 156,7 ms | -1,2% | 0,16 / 0,16 |
| 40 ustępów | 112,6 ms | 112,7 ms | 0,0% | 0,45 / 0,45 |
| raport, 200 razy | 139,7 ms | 143,6 ms | +2,8% | 0,10 / 0,10 |
| `default_guards`, 200 razy | 0,56 ms | 0,63 ms | +13,5% | 0,13 / 0,13 |

Ostatni wiersz to 0,35 µs na zbudowanie detektorów, raz na proces.

`PO_KOLEI=1 bash docs/audyt/poprzeczka.sh`: **kod wyjścia 0**, wszystkie kroki kod 0. W trakcie przebiegu dopisałem do `README.pl.md` jedno zdanie i złamałem wiersze w obu README, więc haki i testy czytające dokumentację powtórzyłem na stanie końcowym.

## 7. Otwarte i niesprawdzone

- **A457:** zachowanie `"masked"` bez modelu. **A458:** `default_guards(fastpdn_dir=...)` bez arbitra nic nie robi i nic o tym nie mówi; odmowa złamałaby wywołanie z 0.5.2.
- **A251, A284, A346, A347, A412, A413, A447** bez zmian.
- Arbiter w Haystacku sprawdzony tylko do przekazania ustawień: FastPDN nie jest tu wyeksportowany.
- Nie uruchomiono Pythona 3.11 i 3.13, Windows, `mutanty_audytu.py`, `run_agent.py --ner` ani pomiaru czasu ze spaCy.
