# R34 - weryfikacja V (niezależna): ulepszenia z R29-R33

Stan na 26 grudnia 2026, gałąź `audyt/0.5.2`, badany kod `c76d9e3`. „Przed” to `e4f334f`, czyli kod sprzed R29. Python 3.12.14, spaCy 3.8.21.
Dane zmyślone, bez sieci. Oba stany czytały te same skrypty z dzisiejszego `benchmarks/`. Runda nie zmienia kodu biblioteki: dodaje próby i raport.

## Wynik

- Kryteria odbioru z R29-R31 i R33 odtworzyłem i się zgadzają. Z R32 sprawdziłem lokalnie testy i treść workflowów; samych workflowów nikt jeszcze nie uruchomił.
- **Żadna wartość ukryta przed R29 nie wyszła na jaw** w 19 322 tekstach, skryptach audytu ani nowych próbach. `[odtworzone]`
- **Jest jedno pogorszenie, z R30: więcej zbędnych masek.** „Witam, NIP 0000123458” daje teraz `<FIRMA_1>, NIP <NIP_1>` (A253, A254).
  Zestawy benchmarku tego nie widziały. Odtworzenie działa, ale model nie widzi zwykłego słowa.
- Nowe znaleziska: 9 (A253-A261), z tego 3 wagi B, reszta C. Wszystkie otwarte. Dwa z R30 i jedno z R29, sześć dawnych.

## Ulepszenie po ulepszeniu `[odtworzone]`

### R29 - wydajność i pamięć

Pomiary pojedynczo, przed i po na przemian. Na maszynie działała w tle inna usługa, więc różnice rzędu 2-3% pomijam.

| Pozycja | Kryterium | Przed | Po | Wynik |
|---|---|---|---|---|
| A168 | słowa 1500 tekstów w słowniku spaCy | 59 892 z 59 892 | **0** | potwierdzone; także po wyjątku i przy 8 wątkach |
| A122 | szczyt RSS, `wydajnosc pomiar --ner` | 669 MB | **448 MB** | potwierdzone; tekst 200 KB: 651 -> 411 MB |
| A123 | 50 KB, 200 osób, wyciek | 3,50 s | **0,14 s** | potwierdzone |
| A159 | strażnicy regułowi na 5 tabelach | 548-1061 ms | **357-775 ms** | potwierdzone, skróty wyników te same |
| A124 | umowa 50 KB, strażnicy regułowi | 338 ms | 276-294 ms | potwierdzone razem z A159 |
| A154 | kawałki numerów: odwrotnie / potasowane | 88 / 71 | **0 / 1** | potwierdzone dla tych podziałów; inne zostają: A258 |
| A122 | zakresy przy kawałku 100 000 i 25 000 znaków, 12 066 wartości | - | 0 różnic | potwierdzone |

| Korpus | Reguły: przed | po | Ze spaCy: przed | po |
|---|---|---|---|---|
| e-mail 5 KB | 40-41 ms | 36-38 ms | 105-106 ms | 106-107 ms |
| umowa 50 KB | 403-404 ms | **347-361 ms** | 1031-1038 ms | 1029-1030 ms |
| CV z załącznikiem 200 KB | 1565 ms | **1400-1436 ms** | 4279-4291 ms | 4091-4116 ms |
| 500 PESEL-i | 92-93 ms | 85 ms | 290 ms | 296 ms (+2%) |
| 2000 nazwisk | 984-997 ms | 940-951 ms | 2214-2218 ms | 2012-2021 ms |
| proza bez danych 50 KB | 331-334 ms | 282-283 ms | 870-871 ms | 855-856 ms |

Zakresy i wartości w każdym korpusie są te same. Szczyt `tracemalloc` na regułach bez zmian (umowa 1,8 MB, CV 6,5 MB). 60 tekstów w 4 wątkach: 4,97-5,10 s -> 5,09-5,13 s, w granicach szumu.

### R30 - wykrywanie

Zamaskowane w całości / częściowo / nadmiarowe:

| Zbiór | Reguły: przed | po | Ze spaCy: przed | po |
|---|---|---|---|---|
| `core`, 190 wartości | 177 / 0 / 0 | **182 / 0 / 0** | 188 / 0 / 6 | **189 / 0 / 6** |
| `identifiers`, 112 | 33 / 6 / 0 | **112 / 0 / 0** | 48 / 11 / 9 | **112 / 0 / 9** |
| `blind`, 56 | 18 / 3 / 1 | **55 / 0 / 1** | 24 / 4 / 3 | **56 / 0 / 3** |
| `plain`, same kontrprzykłady | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 8 | 0 / 0 / 8 |
| agent, wycieki z 284 | 28 | **26** | 2 | 2 |
| próbki sklejone w 110 KB, ze spaCy: jawne z 12 066 | | | 80 | **28** |

- **Szeroka próba:** 19 322 teksty (napisy z testów i kodu, dokumentacja, 3000 losowych tabel), same reguły. Wynik zmienił się w 100, a w żadnym nie odsłoniło się
  ani jedno słowo (porównanie słów poza tokenami). Większość tych 100 to przykłady z testów R30, więc o nadmiarze w zwykłym tekście mówi to mało.
- **Moje próby pokazują, że wynik `blind` jest za dobry, by go uogólniać.** Z 74 nowych zapisów tych samych danych 45 jest w pełni zamaskowanych (przed: 8), a 29 nie (A255-A257).
- **Nadmiar:** z 52 zdań kontrolnych 12 dostaje nową zbędną maskę, w tym 7 z 12 ze słowem tuż przed NIP-em. Ze spaCy jest tak samo.
- Czas 20 złośliwych wejść dla nowych wzorców rośnie liniowo. `wydajnosc wzorce` i `ciagi` wskazały za to starą regułę prawa jazdy (A261).

### R31 - dokumentacja

- `dokumentacja_audytu.py`: `cli` 30 z 30 poleceń, `api` i `nazwy` bez różnic. `python`: nie przechodzą 3 przykłady, w obu językach te same, które opisał R31: arbiter (brak FastPDN),
  Haystack (czytelnik dokłada własny embedder) i strumień (narzędzie nadpisuje `result` z wcześniejszego przykładu `[z kodu]`).
- `examples/tools_offline.py` działa, do „modelu” trafiają same tokeny.
- `CHANGELOG.md`: 425 wierszy w `[Unreleased]`, wpisy wydanych wersji identyczne jak na `main`, wersja nadal `0.5.2`.
- Pomyłki w wywołaniach: komunikaty nie cytują danych. A36 jest naprawione tylko w części: `mapping` z liczbą lub `None` i `known=[None]` nadal dają `AttributeError` bez wskazówki.
- Nie uruchomiłem przykładów wymagających klucza, FastPDN ani prawdziwego modelu.

### R32 - CI i wydanie

- `tests/test_workflows.py` i `tests/test_arbiter_runtime.py` przechodzą w poprzeczce, drugi na prawdziwych `tokenizers` 0.23.3 i `onnxruntime` 1.32.0.
- Przeczytane `[z kodu]`: `pypi` czeka na `check` i cały `ci.yml`, nie buduje niczego, a tag spoza `main` jest odrzucany.
- Nie powtórzyłem testów koła na 3.11 i 3.13 ani budowania w czystym środowisku: opieram się na R32. `actionlint` nie ma na tej maszynie.

### R33 - publiczne API

- Migawka 0.5.2 (`tests/test_api_compatibility.py`) przechodzi w poprzeczce.
- **Testy z taga v0.5.2 na dzisiejszym kodzie:** z większości plików pada 18. Na kodzie sprzed R29 pada 15 z nich, więc R29-R33 dołożyły 3: `test_institutions.py`, gdzie
  siedziba firmy jest teraz maskowana (celowa zmiana z R30). R31 i R33 nie zepsuły żadnego. Pominąłem `test_agent_benchmark.py` i kilka mniejszych plików.
- 14 nowych prób `mask`, `restore`, `allowlist` i pomyłek: wszystkie ok, także podklasa z podpisem metody z 0.5.2.

## Skrypty audytu: przed R29 i teraz `[odtworzone]`

| Skrypt | Przed | Teraz |
|---|---|---|
| `proby`, reguły: PRZECIEK / CZĘŚĆ / NADMIAR | 5 / 2 / 17 | 5 / 2 / 17 |
| `proby`, spaCy: PRZECIEK / CZĘŚĆ / NADMIAR | 3 / 2 / 21 | 3 / 2 / 21 |
| `proby`, próbki dokumentów: jawne, reguły / spaCy | 10 / 1 | **4 / 0** |
| `proby`, zbędne maski w dokumentach, reguły / spaCy | 0 z 180 / 7 z 195 | 0 / 7 z 196 |
| `weryfikacja`, inne niż ok | 3 (jedna na granicy czasu) | 2 |
| `weryfikacja2`, inne niż ok | 2 z 153 | 2 z 153 |
| `weryfikacja3`, inne niż ok | 0 z 139 | 0 z 139 |
| `weryfikacja4`, inne niż ok | 25 z 251 | 25 z 251, te same |
| **`weryfikacja5` (nowe), inne niż ok** | 100 ze 195 | **53 ze 195** |
| `niezmienniki losowe 1`: złamane | 0 (3124 teksty) | 0 (3478 tekstów) |
| `niezmienniki` watki, formy, formy `--ner` | | bez zmian |
| `bramka` (8 części) | | bez zmian poza czasem i RSS |
| `dokumenty` (8 części) | | bez zmian; w `bomby` raz limit czasu na starym kodzie |
| `strumien` podzialy, tokeny, przecieki, tura | | bez zmian |
| `prywatnosc` (6 części) | słowo tekstu zostaje w słowniku | **nie zostaje**; reszta bez zmian |

`wydajnosc`: pomiar (także ze spaCy), pamiec, kawalek i rozmowa są wyżej; wzorce i ciagi uruchomione na obu stanach.

## Nowe znaleziska

Pełne wiersze: [ZNALEZISKA.md](ZNALEZISKA.md), część R34.

| ID | Waga | Co | Od kiedy |
|---|---|---|---|
| A253 | C | „Witam”, „Dziękuję”, „Cześć”, „Tak”, „Paragon”, „Zamówienie” przed „, NIP ...” to `<FIRMA_1>` | **R30** |
| A254 | C | „zip 12345 plików”, „Im Schnitt 12, 10115 Aufrufe”, „z siedzibą w Internecie”, „Siedziba: Polska” maskowane | **R30** |
| A255 | B | częste zapisy numerów po etykiecie nadal jawne, a „Nr klienta 12345 678” zostawia „678” | dawne; częściowa maska od R30 |
| A256 | C | adresy: wersaliki, kod przed ulicą, hrabstwo między miastem a kodem | dawne |
| A257 | C | firma przy NIP-ie, gdy adres stoi pomiędzy, i „mająca siedzibę w” | dawne |
| A258 | C | ustępy nie po kolei z zakładką albo co drugi: kawałki PESEL-u | dawne; R29 nie objęła |
| A259 | C | kopia `NerGuard` zrobiona, gdy inny wątek czyta, zawiesza się po ok. 30 tekstach | **R29** |
| A260 | B | średnik na końcu wiersza CSV wyłącza czytanie kolumn: nazwisko i miasto jawne | dawne |
| A261 | B | „prawo jazdy kat. ” i długi ciąg wielkich liter: czas rośnie kwadratowo, 32 KB to 4 s | dawne, jest na `main` |

A259 nie dotyczy bramki: jej procesy powstają przez `spawn` i budują własne strażniki.

## Poprzeczka

`bash docs/audyt/poprzeczka.sh`, kod wyjścia 0 `[odtworzone]`:

| Krok | Wynik |
|---|---|
| `ruff check .`, `ruff format --check .`, `mypy polanon` | 0, 0, 0 |
| `pytest`, 6 torów | 6232 przeszły, 1 pominięty (brak `tesseract`) |
| pokrycie | 98% (10 301 instrukcji, 119 bez testu) |

`main` = `origin/main` = `v0.5.2` (`014bdbc`), 27 tagów, żaden na tej gałęzi. Niczego nie wysłano.

## Czego nie sprawdziłem

- Działania CI na GitHubie, Windows, obrazu Dockera, Pythona 3.11 i 3.13.
- Prawdziwego Worda, Excela, dostawców, `tesseract` i FastPDN; zbiorów zewnętrznych (OpenPII, KPWr) i Presidio.
- Mutantów oraz części `wydajnosc` poza wymienionymi, `strumien` pamiec i kontrola, `bramka pamiec`, `niezmienniki` pamiec i koszt.
- Nadmiaru na większym zbiorze zwykłych polskich tekstów. To on wykryłby A253, więc warto go zbudować przed wydaniem.

## Jak powtórzyć

```
git archive e4f334f | tar x -C KATALOG
PYTHONPATH=KATALOG .venv312/bin/python benchmarks/weryfikacja5_audytu.py   # przed; bez PYTHONPATH: teraz
bash docs/audyt/poprzeczka.sh
```

`run.py` i `run_agent.py` nie dopisują swojego katalogu do ścieżki: bez `PYTHONPATH` uruchomione w kopii starego kodu mierzą kod zainstalowany, czyli nowy.
