# R23 - weryfikacja III (niezależna)

Stan wyjściowy: `3772de2`. Sprawdzono 76 pozycji domkniętych w R18-R22, bez opierania się na raportach tych rund.
Wszystkie dane są zmyślone, bez sieci.

## Wynik

- `[odtworzone]` Testy z numerem pozycji padają na `main` i przechodzą na gałęzi dla wszystkich pozycji z tabeli poza A32 i A67,
  gdzie zmieniła się tylko dokumentacja. A99 nie ma testu, bo to opis ryzyka. A32, A102 i A164 nie miały testu i dostały go teraz.
- `[odtworzone]` 139 nowych prób (`benchmarks/weryfikacja3_audytu.py`) dało inny wynik niż ok: na `main` 116, na `3772de2` 40, teraz 16.
  Jedna z 40 to przekroczony czas próby A39 na obciążonej maszynie, a nie błąd kodu.
- Nowe pozycje: A169-A192. Trzynaście (A169-A181) naprawiono, każdą z testem; A182-A192 są otwarte.
- **Jedna naprawa sama coś zepsuła:** A54 z R20 zamykała używane połączenia keep-alive (A176). Naprawione.

Część testów (A54, A58, A93, A95 i pojedyncze z A48, A50, A91, A92, A145) pada na `main`, bo brakuje tam modułu lub funkcji.
Zachowanie na `main` pokazuje dla nich kolumna z nowymi próbami.

## Znaleziska R18-R22

Kolumny „nowe próby” podają, ile z nich dało ok na danym kodzie. Ta sama próba bywa liczona przy dwóch pozycjach (A48 i A135).

| Pozycja | Runda | Test na `main` | Test na gałęzi | Nowe próby: `main` | `3772de2` | teraz | Uwagi |
|---|---|---|---|---|---|---|---|
| A10 | R18 | 15 z 20 pada | 20 z 20 ok | 0/4 | 1/4 | 3/4 | A171, druga data A182 |
| A11 | R18 | 7 z 11 pada | 11 z 11 ok | 0/3 | 1/3 | 3/3 | A171 |
| A12 | R18 | 63 z 92 pada | 92 z 92 ok | 0/3 | 1/3 | 2/3 | A170, A171, HTML A183 |
| A13 | R18 | 36 z 46 pada | 46 z 46 ok | 0/3 | 1/3 | 2/3 | A170, SQL A183 |
| A14 | R18 | 40 z 48 pada | 48 z 48 ok | 1/2 | 2/2 | 2/2 | bez nowych uwag |
| A15 | R18 | 5 z 5 pada | 5 z 5 ok | 1/2 | 2/2 | 2/2 | bez nowych uwag |
| A16 | R18 | 9 z 15 pada | 15 z 15 ok | 0/2 | 1/2 | 2/2 | A170 |
| A17 | R18 | 7 z 7 pada | 7 z 7 ok | 0/3 | 1/3 | 2/3 | A177, reszta A184 |
| A18 | R18 | 5 z 12 pada | 12 z 12 ok | 0/2 | 1/2 | 1/2 | A184 |
| A21 | R18 | 9 z 15 pada | 15 z 15 ok | 0/3 | 1/3 | 2/3 | A171, reszta A185 |
| A143 | R18 | 5 z 6 pada | 6 z 6 ok | 0/2 | 2/2 | 2/2 | bez nowych uwag |
| A04 | R19 | 1 z 1 pada | 1 z 1 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A29 | R19 | 5 z 6 pada | 6 z 6 ok | 0/2 | 1/2 | 2/2 | A169 |
| A32 | R19 | nowy `test_a32`: zielony też na `main`; naprawą była obietnica w README | - | 1/1 | 1/1 | 1/1 | bez nowych uwag |
| A33 | R19 | 1 z 1 pada | 1 z 1 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A34 | R19 | 1 z 1 pada | 1 z 1 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A35 | R19 | 12 z 13 pada | 13 z 13 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A39 | R19 | 2 z 3 pada | 3 z 3 ok | 0/1 | 0/1 | 1/1 | bez nowych uwag |
| A60 | R19 | 20 z 22 pada | 22 z 22 ok | 1/6 | 4/6 | 4/6 | A186 |
| A62 | R19 | 6 z 7 pada | 7 z 7 ok | 0/2 | 0/2 | 0/2 | A187 |
| A64 | R19 | 12 z 22 pada | 22 z 22 ok | 0/2 | 1/2 | 1/2 | A188 |
| A65 | R19 | 2 z 3 pada | 3 z 3 ok | 1/1 | 1/1 | 1/1 | bez nowych uwag |
| A66 | R19 | 3 z 4 pada | 4 z 4 ok | 0/2 | 1/2 | 2/2 | A173 |
| A67 | R19 | 0 z 1 pada; zmieniona tylko dokumentacja; test zielony na obu | 1 z 1 ok | 1/1 | 1/1 | 1/1 | bez nowych uwag |
| A68 | R19 | 4 z 4 pada | 4 z 4 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A69 | R19 | 3 z 5 pada | 5 z 5 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A70 | R19 | 1 z 1 pada | 1 z 1 ok | 1/1 | 1/1 | 1/1 | bez nowych uwag |
| A154 | R19 | 2 z 8 pada | 8 z 8 ok | 0/1 | 0/1 | 0/1 | część znana w A154 |
| A160 | R19 | 1 z 1 pada | 1 z 1 ok | 2/2 | 2/2 | 2/2 | bez nowych uwag |
| A42 | R20 | 36 z 36 pada | 36 z 36 ok | 2/2 | 2/2 | 2/2 | bez nowych uwag |
| A43 | R20 | 7 z 8 pada | 8 z 8 ok | 0/2 | 2/2 | 2/2 | bez nowych uwag |
| A48 | R20 | 6 z 8 pada | 8 z 8 ok | 0/2 | 2/2 | 2/2 | bez nowych uwag |
| A50 | R20 | 2 z 2 pada | 2 z 2 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A51 | R20 | 9 z 9 pada | 9 z 9 ok | 4/4 | 4/4 | 4/4 | bez nowych uwag |
| A54 | R20 | 6 z 6 pada | 6 z 6 ok | 0/2 | 1/2 | 2/2 | A176 |
| A55 | R20 | 10 z 11 pada | 11 z 11 ok | 3/4 | 3/4 | 4/4 | A180 |
| A56 | R20 | 5 z 5 pada | 5 z 5 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A58 | R20 | 5 z 5 pada | 5 z 5 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A135 | R20 | testy `a48` | - | 0/2 | 2/2 | 2/2 | bez nowych uwag |
| A136 | R20 | 3 z 3 pada | 3 z 3 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A147 | R20 | 21 z 21 pada | 21 z 21 ok | 0/3 | 2/3 | 2/3 | A189 |
| A148 | R20 | 6 z 6 pada | 6 z 6 ok | 1/2 | 2/2 | 2/2 | bez nowych uwag |
| A149 | R20 | 3 z 3 pada | 3 z 3 ok | 0/4 | 1/4 | 4/4 | A175 |
| A161 | R20 | 4 z 4 pada | 4 z 4 ok | 0/2 | 1/2 | 2/2 | A173 |
| A163 | R20 | testy `a42` | - | 0/2 | 2/2 | 2/2 | bez nowych uwag |
| A76 | R21 | 11 z 12 pada | 12 z 12 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A77 | R21 | 9 z 9 pada | 9 z 9 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A81 | R21 | 6 z 11 pada | 11 z 11 ok | 0/2 | 2/2 | 2/2 | bez nowych uwag |
| A137 | R21 | 12 z 13 pada | 13 z 13 ok | 1/3 | 3/3 | 3/3 | bez nowych uwag |
| A139 | R21 | 1 z 2 pada | 2 z 2 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A140 | R21 | 1 z 1 pada | 1 z 1 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A141 | R21 | 1 z 1 pada | 1 z 1 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A142 | R21 | 3 z 4 pada | 4 z 4 ok | 0/3 | 2/3 | 3/3 | A179 |
| A144 | R21 | 13 z 14 pada | 14 z 14 ok | 0/3 | 2/3 | 3/3 | A178 |
| A145 | R21 | 3 z 3 pada | 3 z 3 ok | 1/1 | 1/1 | 1/1 | bez nowych uwag |
| A146 | R21 | 2 z 2 pada | 2 z 2 ok | 0/2 | 2/2 | 2/2 | bez nowych uwag |
| A150 | R21 | 4 z 4 pada | 4 z 4 ok | 0/3 | 1/3 | 3/3 | A174 |
| A151 | R21 | 1 z 1 pada | 1 z 1 ok | 0/3 | 1/3 | 2/3 | A172, atrybut A183 |
| A152 | R21 | 4 z 4 pada | 4 z 4 ok | 1/2 | 1/2 | 1/2 | A190 |
| A153 | R21 | 1 z 1 pada | 1 z 1 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A164 | R21 | nowy `test_a164`: czerwony na `main` | - | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A89 | R22 | 7 z 7 pada | 7 z 7 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A90 | R22 | 6 z 7 pada | 7 z 7 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A91 | R22 | 6 z 7 pada | 7 z 7 ok | 1/1 | 1/1 | 1/1 | bez nowych uwag |
| A92 | R22 | 4 z 4 pada | 4 z 4 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A93 | R22 | 4 z 4 pada | 4 z 4 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A94 | R22 | 1 z 1 pada | 1 z 1 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A95 | R22 | 2 z 2 pada | 2 z 2 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A96 | R22 | 5 z 5 pada | 5 z 5 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A97 | R22 | 4 z 5 pada | 5 z 5 ok | 0/3 | 2/3 | 3/3 | A181 |
| A98 | R22 | 7 z 8 pada | 8 z 8 ok | 0/4 | 3/4 | 3/4 | A191 |
| A99 | R22 | opis ryzyka; zmierzone 35% na 300 kluczach przy opisanych 39% | - | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A100 | R22 | 2 z 2 pada | 2 z 2 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A102 | R22 | nowy `test_a102`: czerwony na `main` | - | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A103 | R22 | 1 z 1 pada | 1 z 1 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |
| A104 | R22 | 2 z 2 pada | 2 z 2 ok | 0/1 | 1/1 | 1/1 | bez nowych uwag |

## Nowe testy

`[odtworzone]` `tests/test_audit_variants.py` i nowe testy A174 w `tests/test_haystack.py`: na `3772de2` pada 96 przypadków pierwszego pliku
i 10 drugiego; na gałęzi wszystkie przechodzą. Reszta to kontrprzykłady, które mają zostać bez zmian.

## Skrypty audytu

`[odtworzone]` Ten sam zestaw skryptów na `3772de2` i na końcowym kodzie, plus liczby z raportów pierwszych rund.

| Skrypt | R02-R17 | `3772de2` | Teraz | Uwagi |
|---|---|---|---|---|
| `proby` proby, 117 tekstów | A10: 14 jawnych, A11: 6, A16: 4 i 4 w części (R13) | 89 ok, 3 przecieki, 3 w części, 21 nadmiarowych | tak samo | spadek zrobiły R18-R22; nadmiarowe to znane pozycje z R02 |
| `proby` macierze, nieukryte | 72 z 120 (R13) | 0 z 91, 1 z 120, 1 z 143 | tak samo | reszta A12 i A13 |
| `weryfikacja2`, inny wynik niż ok | - | 3 z 153 | 3 z 153 | A53, A72 (A167) i A83 (A154), wszystkie znane |
| `dokumenty` (docx, xlsx, pdf, struktura, ocr, rag) | A72: 18 z 47 miejsc, A73: 19 z 38 | 0 jawnych miejsc | bez różnic | - |
| `strumien` (5 części) | - | - | bez różnic | - |
| `niezmienniki formy`, `watki`, `proby` | A29: 47 z 396 (R13) | - | bez różnic | - |
| `bramka serwer` | - | raz na cztery `ReadError` | kod 0 | A176 |
| `run.py --ner` | 188 ze 190, 6 nadmiarowych | 188 ze 190, 6 nadmiarowych | 188 ze 190, 6 nadmiarowych | zbiór i pokrycie bez zmian |
| `run_agent.py --ner` | - | 2 jawne | 2 jawne, wynik identyczny | „sopotu” i nazwisko cyrylicą |

Wszystkie uruchomione części kończą się kodem 0. `mask_file` na plikach wrogich różni się tylko czasem i pamięcią w wierszach wyniku.

## Wydajność i pamięć

`[odtworzone]` `wydajnosc_audytu.py pomiar`, same reguły, zakresy i wartości identyczne jak w R09. Na `3772de2` ten sam pomiar był
przerwany po 20 s i szedł na bardziej obciążonej maszynie, więc służy tylko do porównania zakresów.

| Korpus | R09 | Teraz |
|---|---|---|
| czat, 1 KB | 9 ms | 10 ms |
| e-mail, 5 KB | 38 ms | 40 ms |
| umowa, 50 KB | 363 ms | 381 ms |
| CV z załącznikiem, 200 KB | 1,49 s | 1,54 s |
| 500 PESEL-i | 88 ms | 91 ms |
| 500 nazwisk | 265 ms | 287 ms |
| 2000 nazwisk | 1,12 s | 1,22 s |
| proza bez danych, 50 KB | 322 ms | 383 ms |

Różnice wynoszą 3-19%. Maszyna miała wtedy inne procesy w tle, więc ile z tego to kod, nie rozstrzygnięto.

A48 i A135 `[odtworzone]`, `bramka pamiec`: 9 MB pustych tablic daje 413 w 1,1 s, szczyt 70 MB, a małe żądanie innego klienta nie
czeka. Po R14 było 6,7 s i 727 MB. 1 MB zwykłego tekstu przy jednym workerze nadal wstrzymuje małe żądanie na 7,3 s.

Nie uruchomiono części `pamiec`, `rozmowa`, `ciagi`, `etykiety`, `kawalek` i `reguly` ani pomiaru ze spaCy, więc A119-A125 nie mają
nowych liczb. Na końcowym kodzie nie powtórzono też `niezmienniki losowe`, `pamiec` i `formy --ner`.

## Poprzeczka

`[odtworzone]` `docs/audyt/poprzeczka.sh` w czystym worktree: `ruff check .`, `ruff format --check .` i `mypy polanon` czyste,
pokrycie 98% (9155 instrukcji, 137 pominiętych). Pierwszy przebieg szedł równolegle z innymi pomiarami i trzy testy z limitem 1 s trwały
1,01-1,12 s. Osobno te same testy trwają 0,36-0,44 s, tyle samo co na `3772de2`.

Powtórzony bez innych procesów w tle: wszystkie kroki z kodem 0, 5137 testów przeszło, 1 pominięty (brak `tesseract`).
