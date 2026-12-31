# R28 - weryfikacja IV (niezależna), pomiar, paczka

Stan na 25 grudnia 2026. Sprawdzono naprawy z R24-R27 oraz z R35, bez opierania się na raportach tych rund. Dane są zmyślone,
sieci w próbach nie ma. Kod końcowy: `d57d6e8`.

## Wynik

- Każdy test napraw pada na `main` w części opisującej błąd, a na gałęzi przechodzi w całości. `[odtworzone]`
- 251 nowych prób (`benchmarks/weryfikacja4_audytu.py`): wynik inny niż ok miało 208 na `main`, 197 przed R24,
  68 na początku tej rundy, **25 teraz**. Te 25 to otwarte pozycje albo świadome granice opisane niżej. `[odtworzone]`
- Nowe znaleziska: 15 (A203-A217). Naprawione: A203-A212, w tym jedno wagi A. Otwarte: A213 (B) i A214-A217 (C).
- Wykrywanie w `run.py` i `run_agent.py` bez zmian, także ze spaCy. Czas wzrósł o 0-5%, szczegóły w części „Wydajność”.

## Znalezisko po znalezisku `[odtworzone]`

Testy z gałęzi uruchomiono na `main` (`014bdbc`), na kodzie sprzed R24 (`eb83aa5`) i na gałęzi. Testy, które na `main`
przechodzą, pilnują, że naprawa niczego nie psuje. Trzy kolumny nowych prób podają liczbę dobrych: na `main`, na początku R28 (`31033bf`) i teraz.

| ID | Runda | Test na main | Test przed R24 | Test na gałęzi | Nowe: main | Nowe: początek R28 | Nowe: teraz | Wynik i uwagi |
|---|---|---|---|---|---|---|---|---|
| A155 | R24 | 20 z 115 pada | 20 z 115 | 115 z 115 ok | 2/12 | 9/12 | 9/12 | zostaje: pogrubienie, „dr”, punktor (A215) |
| A156 | R24 | 9 z 15 pada | 9 z 15 | 15 z 15 ok | 2/16 | 11/16 | 13/16 | A205; zostaje A216 |
| A182 | R24 | 26 z 33 pada | 26 z 33 | 33 z 33 ok | 1/15 | 9/15 | 15/15 | A205 |
| A184 | R24 | 20 z 32 pada | 20 z 32 | 32 z 32 ok | 2/13 | 12/13 | 12/13 | „Zadzwoń do Lisów”: świadoma granica, Lisów to też miejscowość |
| A157 | R25 | 17 z 35 pada | 17 z 35 | 35 z 35 ok | 1/15 | 14/15 | 15/15 | A206 |
| A183 | R25 | 34 z 52 pada | 32 z 52 | 52 z 52 ok | 3/38 | 28/38 | 33/38 | A206; zostaje A215 |
| A185 | R25 | 29 z 38 pada | 29 z 38 | 38 z 38 ok | 6/21 | 16/21 | 21/21 | A207 |
| A196 | R25 | 4 z 5 pada | 4 z 5 | 5 z 5 ok | 4/9 | 8/9 | 9/9 | `**Hasło:**` to A203 |
| A165 | R26 | 30 z 58 pada | 30 z 58 | 58 z 58 ok | 9/16 | 16/16 | 16/16 | bez nowych uwag |
| A186 | R26 | 12 z 21 pada | 12 z 21 | 21 z 21 ok | 3/12 | 6/12 | 11/12 | A209; `<DATY URODZENIA 1>` zostaje |
| A187 | R26 | 13 z 18 pada | 13 z 18 | 18 z 18 ok | 2/10 | 6/10 | 7/10 | A210; zostaje A214 |
| A188 | R26 | 9 z 12 pada | 9 z 12 | 12 z 12 ok | 0/1 | 1/1 | 1/1 | 24 zdrobnienia |
| A192 | R26 | 6 z 6 pada | 6 z 6 | 6 z 6 ok | 0/2 | 2/2 | 2/2 | bez nowych uwag; obok wyszło A212 |
| A158 | R27 | 7 z 19 pada | 7 z 19 | 19 z 19 ok | 1/14 | 7/14 | 8/14 | A208; reszta to „- Miasto Radom” bez innego pola i zapisy spoza A158 (A200) |
| A162 | R27 | 4 z 6 pada | 4 z 6 | 6 z 6 ok | 0/1 | 1/1 | 1/1 | 1500 losowych tekstów, mapa w losowej kolejności |
| A189 | R27 | 20 z 21 pada | 19 z 21 | 21 z 21 ok | 0/9 | 7/9 | 9/9 | A211 |
| A190 | R27 | 20 z 32 pada | 20 z 32 | 32 z 32 ok | 1/9 | 8/9 | 8/9 | zostaje A217 |
| A191 | R27 | 22 z 22 pada | 14 z 22 | 22 z 22 ok | 1/11 | 10/11 | 10/11 | „Warszawa2026” bez ostrzeżenia: lista celowo krótka |
| A193 | R35 | 21 z 34 pada | 21 z 34 | 34 z 34 ok | 1/7 | 5/7 | 7/7 | A205 |
| A194 | R35 | 45 z 55 pada | 45 z 55 | 55 z 55 ok | - | - | - | mierzone osobno: `komorki_audytu.py` |
| A195 | R35 | 15 z 33 pada | 15 z 33 | 33 z 33 ok | 1/4 | 4/4 | 4/4 | bez nowych uwag |

- A191: na `main` wszystkie testy padają na braku funkcji, więc dowodem jest kolumna „przed R24” (14 z 22).
- A190: 10 z 20 błędów na `main` to brak modułu; po jednym takim jest w A193 i A194.
- A166 i A167 odrzucono w R27 z uzasadnieniem; tu nie były sprawdzane ponownie.

## Nowe znaleziska

Pełne opisy i sha: [ZNALEZISKA.md](ZNALEZISKA.md), część R28. Testy: `tests/test_audit_variants_r28.py` (119; na `main` pada 72,
na początku R28 padało 71, teraz 0).

Najważniejsze jest A203 (waga A): `**Hasło:** Zima2026!` wychodziło jawnie, także ze spaCy, a tak piszą modele i wiki.
Pierwsza wersja tej naprawy (`7e02ca2`) sama wprowadziła dwa błędy: `` {`password`: `Zima2026!`} `` wychodziło jawnie, a w `run_agent.py --ner`
przybyła jedna zbędna maska. Wykrył je pomiar, a `d57d6e8` usuwa oba, z testami.

## Skrypty audytu: przed R24 i teraz `[odtworzone]`

„Przed” to `eb83aa5` uruchomione z własnych skryptów tamtej wersji.

| Skrypt | Przed R24 | Teraz |
|---|---|---|
| `proby`, spaCy: jawne (PRZECIEK / CZĘŚĆ) | 3 / 3 | 3 / **2** |
| `proby`, spaCy: nadmiarowe; zbędne maski w dokumentach | 21; 7 z 195 | 21; 7 z 195 |
| `proby`, spaCy: nieukryte w macierzy | 1 z 120 | **0 z 120** |
| `proby`, same reguły: jawne (PRZECIEK / CZĘŚĆ) | 5 / 3 | 5 / **2** |
| `proby`, same reguły: nadmiarowe | 17 | 17 |
| `proby`, same reguły: nieukryte w macierzy | 3 z 120 | **2 z 120** |
| `weryfikacja`, inne niż ok | 2 | 2 |
| `weryfikacja2`, inne niż ok (lekkie / ciężkie) | 3 z 146 / 0 z 7 | 3 z 146 / 0 z 7 |
| `weryfikacja3`, inne niż ok | 16 z 139 | **0 z 139** |
| `weryfikacja4`, inne niż ok | 197 z 251 | **25 z 251** |
| `niezmienniki losowe 1`: różnice A29 i A38 | 2 i 2 (6942 teksty) | **0 i 0** (5885 tekstów) |
| `niezmienniki` formy, formy `--ner`, watki | | bez zmian |
| `bramka` (8 części) | | bez zmian poza datami i czasem w `serwer` |
| `dokumenty` (8 części) | | bez zmian po pominięciu czasów i rozmiarów |
| `strumien` podzialy, tokeny, przecieki, tura | | bez zmian |
| `prywatnosc` (5 części) | | różnice tylko w czasach i ścieżkach ostrzeżeń, w obejrzanych wierszach |
| `run.py`, `run.py --ner` | | bez zmian |
| `run_agent.py`, `run_agent.py --ner` | 2 jawne z 284, 6 zbędnych | 2 z 284, 6 zbędnych |

- `komorki_audytu.py` (z R35) daje to samo co na początku R28.
- Zbędne maski na 226 plikach pakietów (1,44 mln znaków, same reguły): naprawy R28 nie zmieniły żadnej z 1786.
- `losowe` działa na czas, więc liczby tekstów są różne; zero różnic w mniejszej próbie to słabszy dowód. Ziarno 2 teraz: 6544 teksty, 0 różnic.

## Wydajność `[odtworzone]`

`wydajnosc_audytu.py pomiar`, same reguły, wersje na przemian, po dwa przebiegi na tej samej maszynie.

| Korpus | R09 | Przed R24 | Teraz |
|---|---|---|---|
| e-mail 5 KB | 38 ms | 40 / 40 ms | 42 / 42 ms |
| umowa 50 KB | 363 ms | 387 / 391 ms | 404 / 406 ms |
| CV z załącznikiem 200 KB | | 1502 / 1550 ms | 1574 / 1603 ms |
| 500 PESEL-i | 88 ms | 92 / 91 ms | 92 / 93 ms |
| 500 nazwisk | 265 ms | 230 / 229 ms | 237 / 237 ms |
| 2000 nazwisk | 1120 ms | 961 / 967 ms | 997 / 1001 ms |
| proza bez danych 50 KB | 322 ms | 307 / 327 ms | 330 / 333 ms |
| umowa 50 KB, spaCy (po jednym przebiegu) | 982 ms | 1023 ms | 1037 ms |

- **Czas zwykłych tekstów jest gorszy niż w R09:** umowa o ok. 11%, e-mail o ok. 10%, PESEL-e i proza o 3-5%. Listy nazwisk są o ok. 11% szybsze.
  Od R24 przybyło ok. 4% na umowie. To koszt nowych reguł; nie był optymalizowany.
- Pamięć (szczyt): umowa 1,7 → 1,8 MB (R09: 1,6), CV 6,3 → 6,5 MB, 2000 nazwisk 13,9 → 14,3 MB, proza 1,5 → 1,5 MB.
- Nowe wzorce sprawdzono na 18 złośliwych wejściach po 20 i 40 KB: czas rośnie liniowo. Zmierzono to przed zawężeniem w `d57d6e8`; po nim przechodzą testy czasu liniowego.

## Poprzeczka `[odtworzone]`

`bash docs/audyt/poprzeczka.sh` w czystym worktree na `d57d6e8`, kod wyjścia 0:

| Krok | Wynik |
|---|---|
| `ruff check .`, `ruff format --check .`, `mypy polanon` | 0, 0, 0 |
| `pytest`, 6 torów | 5934 przeszło, 1 pominięty (brak `tesseract`) |
| pokrycie | 98% (9849 instrukcji, 133 bez testu) |

## Czego nie sprawdziłem

- Prawdziwego Worda i Excela, prawdziwych dostawców i modeli, prawdziwego `tesseract`.
- Zbiorów zewnętrznych, FastPDN, mutantów, Pythona 3.11 i 3.13.
- `strumien pamiec` i `kontrola`, `bramka pamiec`, `niezmienniki pamiec`, `koszt` i `wzrost`, `dokumentacja_audytu.py`.
- `niezmienniki losowe 2` na starym kodzie, więc dla ziarna 2 nie ma porównania.
- Czasu ze spaCy poza umową.

## Jak powtórzyć

```
.venv312/bin/python -m pytest -q tests/test_audit_variants_r28.py
.venv312/bin/python benchmarks/weryfikacja4_audytu.py
bash docs/audyt/poprzeczka.sh
```
