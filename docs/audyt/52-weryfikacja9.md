# R52 - weryfikacja IX (niezależna): ulepszenia z R47-R51

Stan na 26 grudnia 2026, gałąź `audyt/0.5.2`. „Przed” to `7500dc5` (koniec R46), „po R51” `e6a1586`, „teraz” `fb08077`, `main` to `014bdbc` (= v0.5.2).
Każdy stan w osobnym katalogu, wszystkie na dzisiejszych skryptach i zbiorach. Python 3.12, `pl_core_news_md`, dane zmyślone, bez sieci. Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## Wynik

- **Ulepszenia z R47-R51 działają.** Maskowanie samymi regułami jest o 9-43% szybsze niż przed R47, nowe numery są maskowane, a benchmarki podstawowe i benchmark agenta dają te same wyniki co przedtem.
- **R48 nie była kompletna. A348 (B):** `"nr_klienta": "7741-B"` i `"nr_umowy": "KR/77/26"` wychodziły jawnie w JSON-ie, w tabeli i w turze, choć raport podawał te klucze jako domknięte. Naprawione.
- **R48 dołożyła zbędną maskę, A349 (C):** „Weg 3, Kapitel” dawało `<MIEJSCE_1>`. Naprawione.
- **R47 źle opisała A322:** `Haſło: Zima2026!` było maskowane już wcześniej; jawne było tylko w znacznikach. Opis sprostowany.
- Żadna pozycja wagi A nie jest otwarta. **Otwartych B jest nadal 5:** A228, A236, A255, A260 i A287.

Polecenie mówiło o numerach `A222+`; były zajęte do A347, więc nowe zaczynają się od A348.

## 1. Każde ulepszenie

Warianty to `benchmarks/weryfikacja8_audytu.py`: 142 nowe próby, liczba „ok” na `main` / przed / teraz, z ilu. Oczekiwania zapisałem przed uruchomieniem; dziesięć prób było źle napisanych (zła nazwa, kolejność argumentów, za ostre oczekiwanie) i te poprawiłem.

| Pozycja | Jak sprawdzone | Wynik | Warianty |
|---|---|---|---|
| **R47** A124, A285 czas | 3 serie na przemian na czterech stanach kodu | potwierdzone, część 3 | |
| A125 próg | `progi_wydajnosci.py` | przed: kod 1 (5 z 7 korpusów), teraz: kod 0 | |
| A124 bramki reguł | zakresy na 7632 tekstach, własne psucie | 0 zgubionych, 1 nowy | |
| A124 bramki, mutacja | „recept” zmienione na „recepta” w bramce | test pada | |
| A220 tabele | usunięte `read_once` | test pada; czas w części 3 | |
| A218 ustępy | własna próba: 31 podziałów czterech numerów, ustępy po 400 znaków; `ulepszenia ustepy` telefonów nie zawiera | telefon po etykiecie, odwrotnie / potasowane: zostawał w 31 / 22, teraz w **0 / 0**; bez etykiety 31 / 26, bez zmian | 2 / 2 / **2** z 2 |
| A221 tokenizer FastPDN | tylko test repo na modelu zastępczym | zielony; FastPDN nadal niesprawdzony | |
| A322 litera „ſ” | 14 zapisów na trzech stanach | opis błędny, zmiana prawdziwa | 3 / 3 / **3** z 3 |
| **R48** A323 numery osób | warianty, zbiory `numbers*`, mutacja reguły IMEI | działa; reszta: A350 | 19 / 25 / **46** z 49 |
| A324 inne kraje | warianty | działa; reszta: A350 | 15 / 16 / **27** z 28 |
| A325 adresy i klucze | warianty, także w turze | niepełne: A348, A349 | 9 / 9 / **26** z 26, po R51 21 |
| **R49** A330, A331 | strażnik z napisem, klasa sędziego | `TypeError` | 0 / 0 / **2** z 2 |
| A329, A332, A116-A118 | testy z dziś na dokumentach i kodzie sprzed R47 | 28 czerwonych, jak podała R49; teraz zielone | |
| **R50** A115 warstwy | 9 zmian w kopii, stary i nowy test | 4 z 9, teraz 9 z 9 | |
| A334 linter | literówki `permisions`, `matrix.pyhton`, `steps.niema` | 3 z 3 zatrzymane, kontrola czysta | |
| A335, A242 | zadanie bez limitu; `Dockerfile` bez skrótów | testy padają | |
| A337 koło | koło i sdist zbudowane na nowo, `polanon/` odsunięte | na 3.11 i 3.13 po **7861 zaliczonych**, 2 pominięte (`tesseract`, `mypy`); samo koło bez dodatków też działa | |
| **R51** A338-A345 | warianty i 7 mutacji | 7 z 7 mutacji złapanych; reszta: A351 | 13 / 13 / **29** z 32 |

- **Mutacje razem:** 22 usterki w kopiach, wszystkie złapane; dwie próby kontrolne bez usterki zielone.
- **Czerwone na starym kodzie:** z testów R51 pada 181, z `test_workflows.py` 3. Pliki `test_identifiers_r48.py` i `test_performance_r47.py` nie wczytują się tam, bo sięgają po nowe moduły; ich zachowanie sprawdzają warianty i zbiory.

### Zgodność wstecz (R49, R51)

- Testy z wydania 0.5.2 na kodzie przed R51 i teraz: **te same 25 porażek**, żadnej nowej. Pominąłem `agent_benchmark`, `ner_guard`, `ml_filter` i `arbiter`; R51 podała 26 na szerszym zestawie.
- `test_api_compatibility.py` porównuje sygnatury z 0.5.2 i przechodzi. Świadome zerwania z R51 są w `CHANGELOG.md`.
- Dwie dawne próby (`weryfikacja7 A63`: `Decimal`, `dict.values()`) kończą się teraz odmową zamiast fałszywego „nic nie wycieka”. To zamierzony skutek A339.

## 2. Wykrywanie

Zamaskowane w całości / w części / nadmiarowe.

| Zbiór | Reguły: przed | teraz | Ze spaCy: przed | teraz |
|---|---|---|---|---|
| `run.py`, zbiór podstawowy, 190 wartości | 182 / 0 / 0 | identyczny plik | 189 / 0 / 6 | identyczny plik |
| `run_agent.py` | wzór | identyczny plik | wzór | identyczny plik |
| `identifiers`, `blind`, `plain`, `documents*` | wzór | identyczne pliki | wzór | identyczne pliki |
| `numbers`, 106 | 33 / 3 / 0 | **106 / 0 / 0** | 40 / 6 / 10 | **106 / 0 / 10** |
| `numbers_other`, 256 | 150 / 12 / 1 | **213 / 4 / 1** | 168 / 17 / 22 | **227 / 7 / 23** |
| `numbers_plain`, bez danych | 3 nadmiarowe | 3 | 15 | 15 |

- R48 podała „przed” 34 i 41, bo mierzyła od R47; ja mierzę od końca R46.
- `numbers` powstał razem z regułami, a `numbers_other` był już czytany przy poprawkach. **To testy regresji, nie miara skuteczności.** Ślepy wynik to 68% i 74% z R48.
- **Zakresy przed i po R48-R51** na tych samych 7632 tekstach: 0 zgubionych, 89 nowych. Przejrzałem wszystkie; zbędny był jeden, A349.
- **Moje poprawki** na 15 275 innych tekstach: zniknęły tylko maski z A349, doszły tylko numery z A348.

## 3. Czas i pamięć

Same reguły: najlepsza z 3 serii, ze spaCy z 2. Milisekundy.

| Korpus | `main` | Przed | Teraz | Wobec przed | Ze spaCy: `main` | przed | teraz | Wobec `main` |
|---|---|---|---|---|---|---|---|---|
| czat | 8 | 10 | 8 | -20% | 28 | 31 | 29 | +4% |
| email | 33 | 37 | 27 | -27% | 97 | 108 | 98 | +1% |
| umowa | 334 | 353 | 260 | -26% | 1001 | 1044 | 934 | -7% |
| cv+zalacznik | 1281 | 1427 | 969 | -32% | 4111 | 4146 | 3708 | -10% |
| 500 PESEL | 79 | 89 | 73 | -18% | 278 | 311 | 295 | +6% |
| 500 nazwisk | 234 | 226 | 203 | -10% | 501 | 466 | 448 | -11% |
| 2000 nazwisk | 988 | 953 | 863 | -9% | 2229 | 2054 | 1981 | -11% |
| proza bez danych | 266 | 286 | 162 | -43% | 858 | 859 | 755 | -12% |

- **Strata wobec `main` (A285) zniknęła na samych regułach.** Ze spaCy lista PESEL-i jest nadal o 6% wolniejsza.
- Reguły dodane w R48 nie zabrały zysku: R47 miało umowę 258 ms, teraz 260.
- **Pamięć bez zmian** wobec stanu przed: reguły 1,8 MB na umowie, 14,3 MB na 2000 nazwisk; ze spaCy umowa 72,1 wobec 71,9 MB, `main` 140 MB.
- **Tabele (A220):** CSV 388 -> 280 ms, CSV z osobami 790 -> 638, Markdown 665 -> 466, z tabulatorami 728 -> 536; skróty wyników identyczne.
- `wydajnosc wzorce` i `ciagi`: najwolniejszy wzorzec to nadal `_PIN`, 0,38 s przy 8 KB; nowe reguły tam nie trafiły.
- **`import polanon`:** 324 ms, przed 347, `main` 176 (mediana z 9 świeżych procesów). A320 zostaje otwarte.
- Próba A30 przekraczała czasem próg 9 (także na `main`), bo dzieli dwa krótkie pomiary. Mój pomiar na 300-2400 wierszach rośnie liniowo: 0,08 / 0,17 / 0,37 / 0,72 s, przed 0,13 / 0,27 / 0,54 / 1,07 s.

## 4. Skrypty audytu

„Jawne” to przecieki, „nadmiar” zbędne maski. „Po R51” na `e6a1586`.

| Skrypt | Przed | Po R51 |
|---|---|---|
| `proby --bez-ner`: jawne / w części / nadmiar | 0 / 1 / 3 | identyczny plik |
| `proby` ze spaCy | 0 / 1 / 6 | identyczny plik |
| `komorki`, reguły i `--ner` | wzór | identyczne |
| `niezmienniki proby`, `formy`, `watki` | wzór | identyczne; 8 wątków, 0 różnic |
| `niezmienniki losowe`, ziarno 52 | bez wyjątku | bez wyjątku, 7004 teksty |
| `bramka`: 7 części | wzór | identyczne |
| `bramka serwer` | 1000 żądań, 0 błędnych | to samo |
| `dokumenty docx`, `xlsx`, `pdf`, `struktura`, `ocr`, `rag` | wzór | identyczne |
| `dokumenty wrogie`, `prywatnosc klucz`, `pseudonimy` | wzór | identyczne poza czasem i pamięcią |
| `prywatnosc komunikaty`, `raport`, `polityka` | wzór | identyczne |
| `strumien`: 5 części | wzór | identyczne |
| `weryfikacja`, inne niż ok | 2 | 2 |
| `weryfikacja2 lekkie` | 2 ze 146 | 2 |
| `weryfikacja3` | 0 ze 139 | 0 |
| `weryfikacja4`: jawne / błąd, z 251 | 7 / 2 | 7 / 2 |
| `weryfikacja5`: jawne / nadmiar, ze 195 | 30 / 14 | **25** / 14 |
| `weryfikacja6`: jawne / nadmiar, ze 170 | 22 / 3 | 22 / 3 |
| `weryfikacja7`: jawne / nadmiar / błąd, z 273 | 16 / 2 / 1 | 14 / 2 / 4 |
| `weryfikacja8` (nowy): jawne / nadmiar / błąd, ze 142 | 53 / 0 / 21 | 8 / 1 / 3, **teraz 4 / 0 / 3** |

W `weryfikacja7` dwa „błędy” więcej to odmowy z A339, a trzeci to próg czasu A30.

## 5. Dokumentacja i stan repozytorium

- **Przykłady z obu README:** 59 bloków Pythona działa; dwa kończą się opisanym błędem, bo nie ma tu wyeksportowanego FastPDN. 30 poleceń `polanon` działa. Pięć skryptów `examples/*_offline.py`: kod 0.
- **`CHANGELOG.md`:** zmiany stoją w `[Unreleased]`, nowego nagłówka wydania nie ma. Wersja to nadal 0.5.2.
- **`main` = `v0.5.2` = `014bdbc`**, na gałęzi nie ma tagu, w drzewie nie ma plików `polanon-audyt.*`.

## 6. Nowe znaleziska

Testy: `tests/test_audit_variants_r52.py`.

| ID | Waga | Co | Stan |
|---|---|---|---|
| **A348** | **B** | numer z literą lub z cyframi po dwie pod kluczem `nr_klienta`, `nr_umowy` jawny | naprawione w `fb08077` |
| A349 | C | „Weg 3, Kapitel” maskowane jako miasto; regres z R48 | naprawione w `fb08077` dla słów z książek i pism |
| A350 | C | jawne „214/99/WŁ”, „licencja zawodowa pośrednika nr ...”, „punkt poboru energii: ...”, „personal number ...” | otwarte |
| A351 | C | przyjmowane `OllamaJudge(model="")` i `request_timeout=nan`; `leaked_tokens` pomija klucz, który nie jest tekstem | otwarte |

## 7. Poprzeczka

`bash docs/audyt/poprzeczka.sh .venv312` na kodzie `fb08077`, **kod 0**: haki, `ruff check .`, `ruff format --check .`, `mypy polanon`; **8071 testów zielonych**, 1 pominięty (brak `tesseract` z polskimi danymi), pokrycie **99%** (11 460 instrukcji, 116 niepokrytych).
Po tym przebiegu zmieniły się tylko dokumenty; haki i testy, które je czytają, uruchomiono ponownie.

Na tym samym kodzie powtórzyłem 26 części z tabeli wyżej: wyniki takie same jak na `e6a1586`.

## 8. Czego nie sprawdziłem

- CI na GitHubie, Windows, obrazu Dockera, prawdziwego FastPDN, dostawców, Worda, Excela i zbiorów zewnętrznych.
- Testów z rozpakowanego sdist, kroku z najstarszymi pakietami (A305) i starej usterki A286. W testach z koła pominąłem `agent_benchmark`, `benchmark`, `ner_guard`, `ml_filter` i `arbiter`.
- `weryfikacja2 ciezkie`, `bramka pamiec`, `dokumenty bomby`, `prywatnosc czas`, `niezmienniki pamiec` i `koszt`, `mutanty_audytu.py`, a z `wydajnosc` części poza `pomiar`, `pamiec`, `import`, `wzorce` i `ciagi`.
- Sondy 897 prób z R51: jej skryptu nie ma w repozytorium. Zastępują ją warianty i mutacje, znacznie węższe.
