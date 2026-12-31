# R09 - wydajność i zasoby (polanon 0.5.2)

Stan: gałąź `audyt/0.5.2`, kod biblioteki identyczny z `v0.5.2`. Ryzen 5 4500U (6 rdzeni), 6,8 GB RAM, Python 3.12.14,
spaCy 3.8.21. Etykiety jak w [01-mapa.md](01-mapa.md); znaleziska A119-A125 w [ZNALEZISKA.md](ZNALEZISKA.md).

Narzędzie: `.venv312/bin/python benchmarks/wydajnosc_audytu.py CZĘŚĆ [--ner]`, dalej `wydajnosc CZĘŚĆ`. Dane są
zmyślone, ze stałego ziarna (PESEL-e z datami z XXIII wieku), korpusy trafiają do `/tmp/korpusy/`. Biblioteka zostaje
bez zmian: etapy i prototypy to nakładki w pamięci procesu.

## 0. Stan po R29

Rozdziały 1-11 opisują kod `v0.5.2` i zostają bez zmian. Część pozycji zamknęła runda R29
([29-ulepszenia-wydajnosc.md](29-ulepszenia-wydajnosc.md)); „przed” to `e4f334f`, „po” to `1c05903`.

| Korpus | Reguły: przed | po | zmiana | Ze spaCy: przed | po | zmiana |
|---|---|---|---|---|---|---|
| czat | 11 ms | 10 ms | -9% | 30 ms | 31 ms | +3% |
| email | 41 ms | 38 ms | -7% | 105 ms | 106 ms | +1% |
| umowa | 403 ms | 369 ms | -8% | 1025 ms | 1028 ms | +0% |
| cv+zalacznik | 1602 ms | 1455 ms | -9% | 4182 ms | 4171 ms | -0% |
| 500 PESEL | 92 ms | 88 ms | -4% | 290 ms | 311 ms | +7% |
| 500 nazwisk | 236 ms | 226 ms | -4% | 501 ms | 464 ms | -7% |
| 2000 nazwisk | 978 ms | 967 ms | -1% | 2207 ms | 2037 ms | -8% |
| proza bez danych | 330 ms | 299 ms | -9% | 878 ms | 854 ms | -3% |

| Inne | Przed | Po |
|---|---|---|
| szczyt RSS, 200 KB ze spaCy (A122) | 653 MB | 411 MB |
| `leaked_tokens`, 50 KB, 200 osób, wyciek (A123) | 3,39 s | 0,09 s |
| dwie reguły ORG, umowa 50 KB (A124) | 34 ms | 1,4 ms |
| słowa 1500 tekstów w słowniku spaCy (A168) | 59 892 | 0 |

Kolejność z rozdziału 9: pozycje 4, 5 i 6 są wdrożone, a filtr ML liczy wektory przez numpy, wbrew radzie z rozdziału 10: ten zysk
pokrywa koszt A168.

**Po R39** ([40-weryfikacja6.md](40-weryfikacja6.md)): czas i pamięć jak przed R36. Zmierzone tego samego dnia na `main` teksty z danymi są jednak szybsze niż na gałęzi: reguły o 4-13%, ze spaCy o 6-10% (A285).

**Po R41** ([41-naprawy-p.md](41-naprawy-p.md)): zwykłe teksty i pamięć bez zmian; tabela HTML +8%, zrzut bazy z `INSERT` bez kolumn +39%, bo jego wartości są teraz czytane.

**Po R43** ([43-naprawy-q.md](43-naprawy-q.md)): A30 naprawione, 2000 osób i ich nazwiska 1,48 s zamiast 6,95 s, wzrost liniowy; zwykłe teksty bez zmian (umowa 346 ms). Pozycje o `logins_of` i `_surname` niżej opisują stan sprzed naprawy.

**Po R44** ([44-naprawy-r.md](44-naprawy-r.md)): zwykłe teksty w granicach szumu, 500 PESEL i cv+zalacznik wolniejsze o 1-4%; szczyt pamięci bez zmian.

**Po R45** ([45-naprawy-s.md](45-naprawy-s.md)): czas w granicach szumu, szczyt pamięci identyczny; A159 zostaje.

**Po R47** ([47-ulepszenia-wydajnosc.md](47-ulepszenia-wydajnosc.md)): same reguły szybsze o 10-39%, ze spaCy o 5-12%, i szybsze niż `main` (A285 zamknięte):

| Korpus | Reguły, `main` | po R46 | po R47 | Ze spaCy, `main` | po R46 | po R47 |
|---|---|---|---|---|---|---|
| czat | 9 ms | 10 ms | 7 ms | 29 ms | 31 ms | 29 ms |
| e-mail | 33 ms | 38 ms | 28 ms | 98 ms | 109 ms | 98 ms |
| umowa | 339 ms | 359 ms | 259 ms | 963 ms | 1041 ms | 927 ms |
| 500 PESEL | 80 ms | 90 ms | 71 ms | - | 312 ms | 295 ms |
| proza bez danych | 262 ms | 282 ms | 173 ms | - | 867 ms | 760 ms |

Szczyt `tracemalloc` bez zmian (ze spaCy do +0,3 MB), RSS 427 -> 432 MB. A124, A125 i A220 zamknięte. Regresu pilnuje `benchmarks/progi_wydajnosci.py`.
Import kosztuje na gałęzi 338 ms wobec 230 ms na `main` (A320).

**Po R48** ([48-ulepszenia-wykrywanie.md](48-ulepszenia-wykrywanie.md)): 54 nowe reguły; długie teksty od -6 do +1,5%, czat i e-mail wolniejsze o 0,2-1,2 ms (do 5%), ze spaCy od -0,1 do +2,2%. Szczyt pamięci i import bez zmian.

**Po R53** ([53-naprawy-t.md](53-naprawy-t.md)): **A159 zamknięte.** CSV z 3000 wierszy trwa 470 ms wobec 483 ms na `main` i 909 ms po R18. Umowa ok. +1% (247 -> 249 ms), proza bez danych -16%, szczyt pamięci identyczny. Czytania tabel pilnują dwie nowe pozycje w `progi_wydajnosci.py`.

**Po R55** ([55-ulepszenia-wydajnosc.md](55-ulepszenia-wydajnosc.md)): mapowanie jest przygotowywane raz, a nie przy każdym tekście, więc rozdziały 4 i 7 opisują stan sprzed tej zmiany. Zwykły tekst szybszy o 0-5%, wynik maskowania identyczny.

| | Po R54 | Po R55 |
|---|---|---|
| krótki tekst bez danych, 0 / 100 / 400 / 1600 osób w mapowaniu | 0,7 / 2,9 / 10,3 / 43,3 ms | 0,6 / 0,8 / 1,8 / 6,2 ms |
| `leaked_tokens` na taki tekst, 100 / 400 / 1600 osób | 1,2 / 5,0 / 24,5 ms | 0,2 / 1,2 / 5,7 ms |
| rozmowa, 200 wiadomości, każda z nową osobą: reguły / ze spaCy | 2,25 / 4,85 s | 0,80 / 3,31 s |
| 2000 nazwisk: reguły / ze spaCy | 860 / 1971 ms | 734 / 1849 ms |
| szczyt `tracemalloc`, reguły: umowa / cv+zalacznik / 2000 nazwisk | 1,8 / 6,6 / 14,3 MB | 1,4 / 4,9 / 12,8 MB |

RSS ze spaCy bez zmian (411 MB). Rozmowy pilnują dwie nowe pozycje w `progi_wydajnosci.py`.

**Po R56** ([56-ulepszenia-wykrywanie.md](56-ulepszenia-wykrywanie.md)): nowe reguły kosztują 1-4% czasu reguł (umowa 239 -> 245 ms, czat 6,7 -> 6,9 ms), pamięć bez zmian, `progi_wydajnosci.py` kod 0.

**Po R71** ([71-naprawy-u.md](71-naprawy-u.md)): czas reguł w granicy szumu (umowa 244 -> 246 ms, czat 6,95 -> 7,01 ms), pamięć bez zmian, `import polanon` 332 -> 311 ms, `progi_wydajnosci.py` kod 0.

**Po R72** ([72-naprawy-v.md](72-naprawy-v.md)): czas reguł na starych korpusach w granicy szumu (umowa 239 -> 240 ms, czat 6,4 -> 6,5 ms), pamięć bez zmian; JSON z 500 obiektami klientów 111 -> 143 ms, bo maskuje 500 wartości więcej; `progi_wydajnosci.py` kod 0.

**Po R88** ([88-naprawy-w.md](88-naprawy-w.md)): teksty bez nowych trafień w granicach -1% do +3%, pamięć bez zmian; tabela z 500 osobami pod `osoba` 94 → 167 ms i JSON z 500 klientami z `name` 224 → 272 ms, bo te osoby są teraz maskowane (pod `nazwisko` ta sama tabela: 156 ms). `progi_wydajnosci.py`: kod 0, ze spaCy i bez.

**Po R65** ([65-ulepszenia-jakosc.md](65-ulepszenia-jakosc.md)): reguły wolniejsze o 1-8% za nowe zapisy danych (czat 6,10 -> 6,56 ms, umowa 217 -> 226 ms), progi bez zmian i zielone.

**Po R64** ([64-ulepszenia-wydajnosc.md](64-ulepszenia-wydajnosc.md)): reguły szybsze o 10-23%, wynik maskowania identyczny, szczyt pamięci bez zmian (proza 0,9 -> 1,0 MB). Pozycja o `check_mapping` w R55 była złudzeniem profilera.

| | Przed R64 | Po R64 |
|---|---|---|
| umowa: reguły / ze spaCy | 259 / 958 ms | 225 / 909 ms |
| proza bez danych: reguły / ze spaCy | 168 / 769 ms | 129 / 729 ms |
| 2000 nazwisk / tabela CSV, reguły | 750 / 514 ms | 624 / 406 ms |
| kolejny krótki tekst bez danych, 0 / 100 / 400 / 1600 osób | 0,70 / 0,87 / 1,48 / 4,30 ms | 0,61 / 0,68 / 0,74 / 1,30 ms |
| `leaked_tokens` na taki tekst, 100 / 400 / 1600 osób | 0,27 / 0,96 / 4,19 ms | 0,16 / 0,41 / 1,40 ms |

Pilnują tego zaostrzone wzorce i dwie nowe pozycje w `progi_wydajnosci.py`: „1600 osób” i „kontrola wysyłki”.

**Po R70** ([70-weryfikacja13.md](70-weryfikacja13.md)): niezależny pomiar R64 i R65 razem, reguły: umowa 251 → 234 ms, 2000 nazwisk 743 → 630 ms, tabela CSV 403 → 279 ms, 60 zdań przy 1600 osobach 371 → 75 ms, czat bez zmian. Pamięć jak przed R64. `progi_wydajnosci.py`: 13 z 13, ze spaCy 7 z 7.

**Po R74** ([74-ulepszenia-wydajnosc.md](74-ulepszenia-wydajnosc.md)): reguły pamiętają, co znalazły w tekście, więc historia czatu nie jest czytana od nowa. Wynik maskowania identyczny.

| | Po R70 | Po R74 |
|---|---|---|
| następne wywołanie w czacie, 60 wiadomości: reguły / ze spaCy | 1,80 / 1,99 s | 0,58 / 0,62 s |
| 100 zdań o znanej osobie przy 1600 osobach | 974 ms | 496 ms |
| umowa: reguły / ze spaCy | 242 / 919 ms | 219 / 900 ms |
| 2000 nazwisk / tabela CSV, reguły | 637 / 434 ms | 585 / 395 ms |
| szczyt `tracemalloc`, 200 KB: zwykłe / z twardymi spacjami | 4,5 / 20,1 MiB | 4,4 / 6,4 MiB |

**Po R75** ([75-ulepszenia-jakosc.md](75-ulepszenia-jakosc.md)): ok. 40 nowych rodzajów zapisu kosztuje na samych regułach 3-10% czasu pojedynczego tekstu (umowa 225 -> 234 ms, proza 131 -> 141 ms, tabela CSV 419 -> 449 ms), a listy nazwisk są o 2-6% szybsze. Pamięć bez zmian.

**Po R77** ([77-domkniecie-0.6.md](77-domkniecie-0.6.md)): nowe reguły kosztują 0,8-1,5% czasu zwykłego tekstu, pamięć bez zmian; tekst z 500 formularzami 85 -> 120 ms, bo maskuje 1000 numerów więcej. `progi_wydajnosci.py`: 16 z 16.

**Po dogrywce R77** ([77-domkniecie-0.6.md](77-domkniecie-0.6.md), rozdział 11): osiem korpusów w granicach ±0,6%, pamięć bez zmian; 500 formularzy z osobą 131 -> 156 ms, bo maskuje więcej osób. `progi_wydajnosci.py`: kod 0.

Pamięć tekstów kosztuje do ok. 25 MB na proces maskujący. Pilnują tego trzy nowe pozycje w `progi_wydajnosci.py`.

## 1. Najważniejsze

1. **400 znaków zawiesza maskowanie (A119).** Wzorzec współrzędnych po etykiecie „GPS” cofa się wykładniczo: każde
   powtórzenie `gps(geograficzn1` podwaja czas. W bramce stoi wtedy cały proces, razem z cudzymi strumieniami.
2. **Etykieta i dużo spacji to czas kwadratowy (A120).** `Contact` i 4 KB spacji: 4-5 s. Dotyczy też zwykłej tabeli
   wyrównanej spacjami: 200 wierszy z odstępem 160 znaków zajmuje 1,7 s zamiast 0,01 s.
3. **W długiej rozmowie płaci się za mapowanie, nie za tekst (A121).** Zdanie z 70 znaków: 0,5 ms bez mapowania, 25 ms
   przy 400 osobach. Jedna pamięć podręczna zabiera z tego 75%, bez zmiany wyników.
4. **Pamięć ze spaCy jest ok. dwa razy większa, niż podaje README (A122)**: 636 MB przy tekście 100 KB, nie 330-340 MB.
5. Poza tym jest dobrze: na zwykłym tekście czas rośnie liniowo, 10 000 dopasowań odtwarza się co do znaku, a droga
   powrotna kosztuje milisekundy.

## 2. Pomiary korpusów `[odtworzone]`

`wydajnosc pomiar`, `wydajnosc pamiec`. Mediana z 3 przebiegów (15 dla dwóch najkrótszych), wartości w pamięci
podręcznej czyszczone przed każdym. Pamięć to szczyt `tracemalloc` jednego maskowania, bez modelu.

| Korpus | Znaki | Zakresy / wartości | Reguły: czas | ms/KB | pamięć | Ze spaCy: czas | ms/KB | pamięć |
|---|---|---|---|---|---|---|---|---|
| czat | 1 000 | 19 / 13 | 9 ms | 9,1 | 0,1 MB | 28 ms | 27,4 | 3,6 MB |
| e-mail | 5 000 | 34 / 22 | 38 ms | 7,3 | 0,2 MB | 97 ms | 18,6 | 14,5 MB |
| umowa | 50 000 | 232 / 128 | 363 ms | 6,9 | 1,6 MB | 982 ms | 18,7 | 140 MB |
| CV + załącznik | 200 000 | 755 / 382 | 1,49 s | 7,1 | 6,1 MB | 3,83 s | 18,2 | 288 MB |
| 500 PESEL-i | 11 391 | 500 / 500 | 88 ms | 7,7 | 2,0 MB | 281 ms | 24,7 | 45 MB |
| 500 nazwisk | 8 080 | 500 / 500 | 265 ms | 32,3 | 3,8 MB | 498 ms | 60,8 | 28 MB |
| 2000 nazwisk | 33 082 | 2000 / 2000 | 1,12 s | 33,2 | 13,5 MB | 2,19 s | 65,1 | 109 MB |
| proza bez danych | 50 000 | 0 / 0 | 322 ms | 6,1 | 1,5 MB | 817 ms | 15,5 | 133 MB |

Obok szły inne pomiary na osobnych rdzeniach; ten sam pomiar bez nich był o ok. 10-15% szybszy (umowa 328 ms).

### Udział etapów (`wydajnosc etapy`, bez profilera)

| Etap | Umowa, reguły | Umowa, spaCy | 2000 nazwisk, reguły | 2000 nazwisk, spaCy |
|---|---|---|---|---|
| model spaCy | - | 61% | - | 27% |
| filtr ML | - | 4% | - | 28% |
| strażnik `intl` | 33% | 11% | 8% | 4% |
| strażnik `regex_pl` | 28% | 10% | 6% | 3% |
| `names_pl`, `company_pl`, `secrets` | 18% | 6% | 9% | 3% |
| szukanie znanych wartości (`place_known_values`) | 8% | 3% | 8% | 6% |
| części i formy nazwisk (`_remember`) | <1% | <1% | 42% | 18% |
| przydział tokenów i podstawianie | <1% | <1% | 17% | 8% |

### Skalowanie (`wydajnosc skala`)

| Tekst | Reguły: 1x / 2x / 4x / 8x | Ze spaCy: 1x / 2x / 4x / 8x |
|---|---|---|
| proza, stale 6 osób (25 KB; spaCy 12,5 KB) | 1 / 2,0 / 4,0 / 8,1 | 1 / 2,0 / 4,0 / 8,0 |
| proza, osób tyle co KB | 1 / 2,1 / 4,5 / **9,9** | 1 / 2,0 / 4,1 / 8,8 |
| to samo w jednym wierszu | 1 / 1,9 / 4,0 / 7,7 | 1 / 2,0 / 4,1 / 7,6 |
| 500-4000 PESEL-i | 1 / 2,0 / 4,2 / 8,7 | 1 / 2,0 / 4,0 / 8,2 |
| 500-4000 osób | 1 / 2,0 / 4,2 / 8,5 | 1 / 2,1 / 4,4 / 9,2 |

Odchylenie w drugim wierszu to znane A30 (`logins_of` i `_surname`).

| 10 000 dopasowań w jednym tekście | Reguły | Ze spaCy | Odtworzone co do znaku |
|---|---|---|---|
| różne PESEL-e (180 KB) | 1,77 s | 4,26 s | tak |
| ten sam PESEL | 1,24 s | 3,39 s | tak |
| 10 osób na zmianę (163 KB) | 1,96 s | 9,49 s | tak |

## 3. Wyrażenia regularne

`wydajnosc wzorce` bierze każdy z 234 wzorców na poziomie modułów, z jego budowy układa wejścia „początek + kawałek
powtórzony n razy” i porównuje 2 KB z 4 KB. 62 wzorce rosną ponad 2,8 raza `[odtworzone]`. Część jest nieszkodliwa,
bo kod uruchamia je tylko na krótkim wycinku. Dlatego `wydajnosc ciagi` przepuszcza te wejścia przez całe maskowanie:
**34 z nich zajmują ponad 0,3 s przy 8 KB.** Domaga się to korekty R03, która sprawdziła 39 wzorów powtórzeń i uznała
pozostałe 37 za liniowe: nie było wśród nich etykiety z ciągiem spacji.

### A119 (A) - wykładnicze cofanie po etykiecie GPS `[odtworzone]`

| Powtórzeń `gps(geograficzn1` | 10 | 15 | 18 | 20 | 22 | 25 |
|---|---|---|---|---|---|---|
| Znaków | 160 | 240 | 288 | 320 | 352 | 400 |
| Czas maskowania | 2 ms | 43 ms | 0,32 s | 1,3 s | 5,4 s | > 20 s (przerwane) |

- **Przyczyna** `[z kodu]`: `_COORDINATES_LABEL` (`recognizers_pl.py:724`) powtarza grupę, w której `geograficzn\w*` może
  połknąć następne „gps”, a następny obieg może je też przeczytać osobno. Każde powtórzenie to dwie drogi.
- **Skutek w bramce** (`wydajnosc bramka`): `re` nie oddaje GIL, więc pętla zdarzeń stoi dokładnie tyle, ile trwa
  dopasowanie (5,43 s dla 352 znaków). Maskowanie nie ma limitu czasu. Kilkadziesiąt powtórzeń to w praktyce stały zastój.
- **Dlaczego A:** taki tekst nie powstaje przypadkiem, ale agent czyta cudze strony, maile i pliki, a wystarczy jedno
  krótkie zdanie. Kto uzna, że „zwykłe użycie” wyklucza złośliwą treść, powinien czytać to jako B.
- **Naprawa:** kwantyfikator zaborczy, `)*)` na `)*+)` (Python 3.11+, czyli minimum biblioteki). Prototyp: 1281 ms na
  0,02 ms, te same wyniki dla 4 zwykłych zapisów. Przed wdrożeniem uruchomić oba benchmarki.

### A120 (B) - etykieta i długi ciąg spacji lub pustych wierszy `[odtworzone]`

| Wejście | 1 KB | 2 KB | 4 KB | 8 KB | Miejsce |
|---|---|---|---|---|---|
| `MVA/ IVA` + spacje | 0,36 s | 1,41 s | 5,48 s | > 8 s | `international.py`, `RULES[0]`, `RULES[1]` |
| `Contact` + spacje | 0,33 s | 1,29 s | 5,08 s | > 8 s | `international.py:758` |
| `adres` + spacje | 0,29 s | 1,10 s | 4,37 s | > 8 s | `recognizers_pl.py:323` |
| `birth_date"` + spacje | 0,23 s | 0,86 s | 3,47 s | > 8 s | `PATTERNS[54]` |
| `nasz znak` + spacje | 0,09 s | 0,33 s | 1,31 s | 4,80 s | `recognizers_pl.py:996` |
| `Dr Dr Dr ...` | 0,06 s | 0,20 s | 0,73 s | 2,81 s | `RULES[31]` |

**Zwykły przypadek:** 200 wierszy „Adres … brak”, „Contact … brak”, jak w tekście wyjętym z PDF z układem kolumn:

| Odstęp | 1 | 40 | 80 | 160 spacji |
|---|---|---|---|---|
| dziś | 0,01 s | 0,16 s | 0,47 s | 1,56 s |
| po zmianie dwóch wzorców | 0,01 s | 0,07 s | 0,14 s | 0,27 s |

- **Przyczyna** `[z kodu]`: `[ \t]*[:-]?[ \t]*`. Gdy znaku pośrodku nie ma, obie gwiazdki dzielą te same spacje na
  wszystkie sposoby.
- **Naprawa:** `[ \t]*+(?:[:-][ \t]*+)?`. Prototyp dwóch wzorców (`wydajnosc etykiety`) nie zmienił wyniku na
  13 próbkach repozytorium ani na 8 korpusach. Pozostałe wzorce mają ten sam układ.
- A39 (`\\\\...`, `Aa-Aa-`) to osobne wzorce tego samego rodzaju; warto naprawić razem.

## 4. A121 (B) - koszt mapowania w każdym tekście `[odtworzone]`

Te same krótkie zdania bez danych, same reguły (`wydajnosc rozmowa`):

| Osób w mapowaniu | 0 | 100 | 400 | 1600 |
|---|---|---|---|---|
| Czas na zdanie | 0,5 ms | 6,1 ms | 24,9 ms | 102,9 ms |

Rozmowa, w której każda wiadomość dodaje osobę: 50 wiadomości 0,46 s, 100 - 1,43 s, 200 - 4,50 s.

- **Przyczyna:** `_TokenAllocator` powstaje dla każdego tekstu i dla każdej osoby z mapowania woła `canonical()`
  (`pipeline.py:200`), jedyną z tych funkcji bez pamięci podręcznej. Pod profilerem to 69% czasu.
- **Naprawa:** `lru_cache` na `canonical` (`_canonical.py:54`), czyszczony w `_matching.forget()`. Bez tego nazwiska
  zostałyby w pamięci, jak w A04.
- Różnica wobec A30: tamto rośnie z iloczynem słów i nazwisk, to jest stały koszt każdego tekstu, także pustego w dane.

## 5. TOP 10 wąskich gardeł

Czas własny z `wydajnosc profil`, udziały bez profilera z `etapy`, wzorce z `reguly`.

| # | Miejsce | Co kosztuje | Ile |
|---|---|---|---|
| 1 | `guards/ner.py:1169` | model spaCy | 61% umowy ze spaCy |
| 2 | `guards/international.py:782` | 34 reguły zagraniczne, każda przez cały tekst | 33% umowy, reguły |
| 3 | `guards/recognizers_pl.py:1586` | 56 polskich wzorców | 28% umowy, reguły |
| 4 | `pipeline.py:200` -> `_canonical.py:54` | formy osób liczone od nowa w każdym tekście | 75% zdania przy 400 osobach |
| 5 | `_known_parts.py:112` | części i odmiana nowych nazwisk | 42% listy nazwisk |
| 6 | `_matching.py:593` (`_scan`) | słownik pytany na każdej pozycji tekstu | najwyższy czas własny umowy i CV |
| 7 | `guards/_span_features.py:276` | wektory 300-elementowe w czystym Pythonie | połowa filtra ML |
| 8 | `guards/names_pl.py:1101` | szukanie imion | 7-8% umowy |
| 9 | `_known_parts.py:212` (`logins_of`) | słowa razy nazwiska (A30) | 3%, rośnie z liczbą osób |
| 10 | `_matching.py:371` | kopia tekstu ze zwiniętymi odstępami | 3% |

Najczęściej wołane: `dict.get` (613 tys. razy dla 200 KB), `str.find` (249 tys.), `len` (145 tys.), `fold` z `names_pl.py:142`
(48 tys.; 162 tys. dla 2000 nazwisk).

Czego nie ma: wzorce są kompilowane raz, przy imporcie; podstawianie idzie jednym przejściem, bez `re.sub` w pętli.
`detection_view` nic nie kopiuje, gdy tekst nie ma nietypowych znaków.

**Reguły bez trafień (A124)** `[odtworzone]`: na umowie wszystkie 90 wzorców zajmuje 225 ms, z tego 196 ms te, które nic
nie znalazły. Najdroższe są dwie zagraniczne reguły ORG, razem 40 ms (18%).

## 6. Pamięć i import

### A122 (B) - pamięć procesu ze spaCy `[odtworzone]`

`wydajnosc kawalek`, każdy wiersz w świeżym procesie, RSS razem z modelem:

| Tekst | `CHUNK_CHARS` | Czas | RSS szczyt | Wynik |
|---|---|---|---|---|
| 1 KB | 100 000 | 0,03 s | 334 MB | |
| 100 KB | 100 000 | 1,93 s | **636 MB** | |
| 200 KB | 100 000 | 3,90 s | **649 MB** | wzorzec |
| 200 KB | 25 000 | 4,24 s | 410 MB | identyczny |
| 200 KB | 10 000 | 4,13 s | 361 MB | identyczny |

README (`README.md:686`) podaje 330 MB na proces roboczy i ok. 340 MB dla jednego procesu, i każe na tej podstawie dobrać
`docker run --memory`. To prawda tylko dla krótkich tekstów: limit 512 MB zabije kontener przy pierwszym dokumencie 100 KB
`[policzone]`. Mniejszy kawałek (`guards/ner.py:53`) oddaje ok. 240 MB za 6-9% czasu. Wynik był tu identyczny, ale granice
kawałków mogą zmienić odczyt modelu, więc trzeba to zmierzyć na większym zbiorze.

### Import `[odtworzone]`

| Świeży proces, mediana z 5, `.pyc` gotowe | Czas | RSS |
|---|---|---|
| goły Python | 33 ms | 13 MB |
| `import polanon` | 223 ms | 26 MB |
| rdzeń i pierwszy tekst | 223 ms | 28 MB |
| `import spacy` | 673 ms | 85 MB |
| `default_guards()`, bez tekstu | 221 ms | 27 MB |
| `default_guards()` i pierwszy tekst | 1752 ms | 335 MB |

Rdzeń wczytuje tylko bibliotekę standardową. spaCy ładuje się dopiero przy pierwszym tekście, więc to on czeka ok. 1,5 s.
Z ok. 175 ms importu 119 ms to cztery moduły strażników, głównie kompilacja wzorców `[policzone]` (`-X importtime`).

## 7. Droga powrotna, kontrola i indeks `[odtworzone]`

`wydajnosc reszta`, `wydajnosc rozmowa`, same reguły:

| Operacja | Czas |
|---|---|
| `restore` 200 KB | 1,5 ms |
| `StreamRestorer`, 49 tys. kawałków po 4 znaki | 29 ms |
| `sweep` 5 KB przy 0 / 400 / 1600 osób | 35 / 69 / 181 ms |
| `mask_chunks`, 25 / 50 / 100 ustępów po 1 KB | 0,25 / 0,54 / 1,37 s |
| `leaked_tokens`, 50 KB, 200 osób, bez wycieku | 0,03 s |
| `leaked_tokens`, to samo, jedno nazwisko jawne | **2,57 s** |

Ostatni wiersz to **A123 (C)**: gdy kontrola coś znajdzie, `_tokens_that_mask` (`leaks.py`) przeszukuje tekst osobno dla
każdego tokenu mapowania. W bramce dzieje się to na pętli zdarzeń (A02), więc odmowa wysyłki zatrzymuje cudze strumienie.
Naprawa: jedno przejście, które zapisuje, czyje wartości trafiło. Zysk do ok. 98% tego przypadku `[policzone]`.

## 8. Benchmarki repozytorium

| Polecenie | Czas | Wynik | Zgodny z README |
|---|---|---|---|
| `run.py` | 0,3 s | 177 ze 190 | tak |
| `run.py --ner` | 2,2 s | 188 ze 190, 6 nadmiarowych | tak |
| `run_agent.py` | 1,6 s | - | zakres jak w R08 |
| `run_agent.py --ner` | 4,7 s | 2 wycieki z 284 | tak |

Oba skrypty ze spaCy przeszły z hakiem `sys.addaudithook`, który przerywa przy każdej próbie połączenia: nie było żadnej
`[odtworzone]`. Danych z internetu potrzebują `run_external.py` i skrypty uczące, co `benchmarks/README.md` mówi. Skrypty
mierzą wykrywanie i odtwarzanie, tak jak obiecują; **czasu ani pamięci nie mierzy żaden (A125)**. Testy pilnują liniowości
wybranych wzorców (np. `tests/test_recognizers_pl.py:157`), ale nie A119 ani A120.

## 9. Co optymalizować

Zysk zmierzony prototypem (`wydajnosc prototypy`, `wydajnosc etykiety`), wyniki maskowania korpusów i próbek bez zmian. Szum
między przebiegami to ok. 4%, w jednym przypadku 14%.

| Kolejność | Zmiana | Zysk | Ryzyko |
|---|---|---|---|
| 1 | grupa zaborcza w etykiecie GPS (A119) | wykładniczo -> 0,02 ms | małe |
| 2 | rozdzielone gwiazdki w etykietach (A120, A39) | tabela 1,56 -> 0,27 s po dwóch wzorcach | małe, wzorców jest wiele |
| 3 | `lru_cache` na `canonical` (A121) | zdanie przy 400 osobach 24,2 -> 6,0 ms; rozmowa 200 wiadomości 4,48 -> 1,77 s; lista nazwisk -12% | małe, pamiętać o `forget()` |
| 4 | mniejszy `CHUNK_CHARS` (A122) | -240 MB za 6-9% czasu | zmierzyć wykrywanie |
| 5 | reguły ORG tylko, gdy w tekście jest forma prawna (A124) | reguły: umowa -8%, CV -12%, proza -15% | małe |
| 6 | jedno przejście w `leaked_tokens` (A123) | 2,57 s -> ok. 0,05 s `[policzone]` | małe |
| 7 | słownik zamiast pętli w `logins_of` (A30) | 3% umowy, więcej przy setkach osób | małe |

## 10. Czego optymalizować nie warto

- **`restore` i `StreamRestorer`**: 1,5 ms na 200 KB i 0,6 mikrosekundy na kawałek to ułamek czasu odpowiedzi modelu.
- **Import rdzenia**: 0,2 s raz na proces. Leniwa kompilacja wzorców przeniosłaby ten koszt na pierwszy tekst.
- **`_scan`**: ma najwyższy czas własny, ale rośnie liniowo i zajmuje z resztą szukania 8% umowy. Zastąpił wolniejsze rozwiązanie.
- **Filtr ML przez numpy**: 4% zwykłego tekstu. Zysk do 25% dotyczy tylko długich list nazwisk.
- **Pamięć rdzenia**: 6 MB szczytu na 200 KB tekstu.
- **Drobne reguły `regex_pl`**: poza kilkoma pierwszymi każda kosztuje 1-2% czasu reguł. Łączenie ich w jeden wzorzec utrudniłoby
  przegląd, a błąd oznacza wyciek.
- **Zamiana spaCy na mniejszy model**: 61% czasu, ale filtr ML czyta wektory `pl_core_news_md`, więc to zmiana jakości.

## 11. Czego nie sprawdzono

- Arbitra (FastPDN nie jest wyeksportowany, eksport wymaga sieci), sędziów i Haystacka.
- A119 z `--workers`; dokumentów PDF, DOCX i XLSX od strony czasu (pamięć: A78, A79).
- Pythona 3.11, 3.13 i 3.14, Windows, `py-spy` (nie ma go w środowisku).
- Wzorców budowanych w funkcjach i z denylisty. Wejścia do wzorców są losowane, więc brak trafienia nie dowodzi, że wzorzec
  jest bezpieczny.
- Prototypów na `run_external.py`; na `run.py` i `run_agent.py` trzeba je zmierzyć przy naprawie.
