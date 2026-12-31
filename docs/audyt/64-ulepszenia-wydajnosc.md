# R64 - ulepszenia V: wydajność i pamięć na dużych korpusach

Gałąź `audyt/0.5.2`, Python 3.12.14, spaCy 3.8.21, `pl_core_news_md`, Ryzen 5 4500U. „Przed” to `ad6e305`. Dane zmyślone, bez sieci.
Liczby `[odtworzone]`, o ile nie zaznaczono inaczej. Testy: `tests/test_performance_r64.py` i dowody w `tests/test_performance_r47.py` (liczą pracę, nie sekundy).

**Najkrócej:** krótka wiadomość przy 1600 znanych osobach jest maskowana 3,3 raza szybciej, a same reguły na zwykłych tekstach są szybsze o 10-23%.
Ze spaCy zwykły tekst zyskuje najwyżej 5%, bo rządzi nim model. Szczyt pamięci się nie zmienił.

## 1. Wynik

| Pozycja | Kryterium odbioru | Przed | Po | Stan |
|---|---|---|---|---|
| A430 kolejne zdanie przy 400 / 1600 osobach | mediana ze 180 zdań | 1,48 / 4,30 ms | **0,74 / 1,30 ms** | naprawione |
| A430 `leaked_tokens` przy 400 / 1600 osobach | to samo | 0,96 / 4,19 ms | **0,41 / 1,40 ms** | naprawione |
| A431 reguły ruszające na prozie bez danych | `test_a124_most_rules_are_not_tried_on_a_text_without_data` | 61 ze 126 | **32 ze 126** | naprawione |
| A432 komórki tabeli czytane jako karty | `test_a432_the_cells_of_a_table_are_not_read_as_cards` | 400 | **0** | naprawione |
| A433 lista 2000 nazwisk | stary i nowy kod na przemian | 750 ms | **624 ms** | naprawione |
| progi czasu i pamięci | `progi_wydajnosci.py` | - | kod 0, zaostrzone, 2 nowe pozycje | dopisane |

### Czas

Dwa procesy, stary i nowy kod, dostają te same teksty na przemian i nigdy nie liczą jednocześnie. Mediana z 5 rund, ze spaCy z 4.
Kolumna ze spaCy jest sprzed A433, więc lista nazwisk jest dziś trochę szybsza, niż pokazuje.

| Tekst | Reguły: przed | po | zmiana | Ze spaCy: przed | po | zmiana |
|---|---|---|---|---|---|---|
| czat | 6,7 ms | 5,9 ms | -12% | 27,9 ms | 27,7 ms | -1% |
| e-mail | 26,2 ms | 23,4 ms | -11% | 95,9 ms | 93,8 ms | -2% |
| umowa | 259 ms | 225 ms | -13% | 958 ms | 909 ms | -5% |
| cv+zalacznik | 997 ms | 902 ms | -10% | - | - | - |
| 500 PESEL | 73,6 ms | 63,3 ms | -14% | 287 ms | 290 ms | +1% |
| 500 nazwisk | 174 ms | 143 ms | -18% | - | - | - |
| 2000 nazwisk | 750 ms | 624 ms | -17% | 1862 ms | 1849 ms | -1% |
| proza bez danych | 168 ms | 129 ms | -23% | 769 ms | 729 ms | -5% |
| tabela CSV, 3000 wierszy | 514 ms | 406 ms | -21% | - | - | - |
| 100 zdań przy 1600 osobach | 612 ms | 117 ms | **-81%** | 1466 ms | 646 ms | **-56%** |
| rozmowa, 200 wiadomości, każda z nową osobą | 955 ms | 734 ms | -23% | 3820 ms | 3610 ms | -6% |

Zmiany do ok. 5% mieszczą się w szumie. „100 zdań” trwa w starym kodzie dłużej na zdanie (6,1 ms), niż mówi tabela wyżej (4,3 ms). To dwa
różne pomiary i przyczyny tej różnicy nie ustaliłem, więc w skrócie podaję ostrożniejszy zysk, 3,3 raza.

### Pamięć

| Szczyt `tracemalloc`, reguły | Przed | Po |
|---|---|---|
| umowa / cv+zalacznik / 2000 nazwisk | 1,4 / 4,9 / 12,8 MB | 1,4 / 4,9 / 12,8 MB |
| proza bez danych | 0,9 MB | 1,0 MB |
| zdanie przy 400 / 1600 osobach | 1,6 / 6,1 MB | **1,3 / 5,6 MB** |
| ze spaCy: umowa / 2000 nazwisk (MiB) | 68,6 / 78,4 | 68,7 / 78,5 |

Proza rośnie o 0,1 MB, bo tekst małymi literami żyje teraz przez cały czas pracy strażników, zamiast powstawać dziesięć razy.
RSS bez zmian (reguły 70 MB po wszystkich korpusach). `import polanon`: 306 -> 307 ms.

### Czego nie pogorszono

| Pomiar | Wynik |
|---|---|
| `run.py`, `run.py --ner`, `run_agent.py`, `run_agent.py --ner` | pliki wyniku identyczne (ze spaCy nadal 2 wycieki z 317 u agenta) |
| 2400 losowych rozmów przy mapowaniach do 700 osób z telefonami, kontami, hasłami i adresami | identyczne: tekst, mapowanie z kolejnością, zakresy, `leaked_tokens`, `mask_known_values`, tury |
| 22 374 napisy z testów, benchmarków i dokumentacji, każdy sam i w otoczeniu | identyczne: tekst, mapowanie, zakresy |

## 2. A430 - krótka wiadomość płaciła za każdą znaną osobę

- **Hipoteza:** R55 przygotowuje wartości raz, ale nadal szuka każdej z osobna. Profil: 100 zdań przy 1600 osobach to 631 tys. wywołań `_each`.
- **Zmiana:** `NeedleIndex` trzyma wartości według pierwszych czterech znaków. Tekst jest czytany raz, a szukane są tylko wartości, których początek w nim stoi.
  Indeks powstaje raz na mapowanie, a gdy ono rośnie, dochodzą tylko nowe osoby.
- **Ryzyko i dowód:** wartość pominięta przez indeks byłaby wyciekiem. Klucz jest początkiem każdej z trzech dróg szukania: dosłownej, bez wielkości liter i bez odstępów.
  Test na 1500 tekstach (wersaliki, cyrylica, twarde i niewidoczne spacje, rozsunięte cyfry, `%40`) sprawdza, że indeks wymienia wszystko, co znajduje pełne szukanie.
- **Prywatność:** indeks to te same wartości, które pamięć podręczna trzymała wcześniej, i znika w `forget()`. Granica z `THREAT_MODEL.md` bez zmian.
- **Co zostaje:** pierwszy tekst z nowym mapowaniem 1600 osób nadal trwa ok. 290 ms (0,18 ms na osobę, reszta A420). Długa umowa przy 1600 osobach bez zysku i bez straty.

## 3. A431 - reguły z etykietą, której w tekście nie ma

- **Hipoteza:** cProfile nie pokazuje wzorców, bo liczy tylko funkcje. Próbnik stosu pokazał, że same wzorce to 38% umowy i połowa prozy, głównie reguły bez trafień.
- **Zmiana:** 30 reguł (18 zagranicznych i 12 polskich, m.in. IBAN, e-mail, KRS, VIN, KSeF) pyta najpierw o kawałek słowa albo układ cyfr.
  Tekst małymi literami powstaje raz dla wszystkich strażników.
- **Ryzyko i dowód:** R55 odrzuciła dalsze pierwsze spojrzenia, bo każde to możliwy wyciek. Biorę więc tylko takie, które da się udowodnić. Dla słów `_Proof` wyprowadza
  z samego wzorca, że każde dopasowanie zawiera jedno z nich; dla układów cyfr sprawdza to do 150 losowych dopasowań na regułę. Dowód objął też starsze słowa reguł zagranicznych, dotąd bez niego.
- **Czy to nie zysk pod korpus:** na 55 plikach z `benchmarks/samples` większość tych reguł rusza w najwyżej 15. Wyjątki: telefon z „+” 32, IBAN 25, dwa adresy zagraniczne 20-21, numer firmy 18, e-mail 17.

## 4. A432 - każda liczba w tabeli była czytana jako karta

Wzorzec karty brał każdy ciąg cyfr, a funkcja sprawdzająca odrzucała go po trzech dalszych wzorcach. W CSV z 3000 wierszy to 6000 wywołań i 9% czasu. Karta ma po etykiecie co najmniej
12 cyfr, a bez niej 13, więc wzorzec wymaga teraz 12. Test porównuje stary i nowy wzorzec na 4000 losowych ciągów.

## 5. A433 - tablica liter dla słów bez polskich liter

`fold` przepuszczał przez tablicę każde słowo (0,73 µs), choć żadna z trzech tablic nie zmienia znaków ASCII. Takie słowa są teraz pomijane. Test pilnuje, że do tablic nie trafi znak ASCII.

## 6. Odrzucone po pomiarze

| Pomysł | Pomiar | Decyzja |
|---|---|---|
| jedno przejście po tekście zamiast dwóch (dosłownie i bez wielkości liter) | umowa -1%, cv+zalacznik +3%; działa tylko na tekście bez podwójnych odstępów i końców wierszy | cofnięte |
| A367, sprawdzanie mapowania raz na turę | 0,08 ms przy 1600 osobach; „jedna czwarta kosztu” była złudzeniem cProfile | nie warto, A367 zamknięte |
| wspólne czytanie tabel | od R47 (A220) tabele są czytane raz na tekst; całe `in_cells` to 3% tabeli CSV | nic do zrobienia |
| pamięć wykryć dla powtarzanych akapitów | R55: gubi 2 z 1259 wykryć, a powtórzeń w repozytorium jest 0,0% | nie powtarzałem |
| pierwsze spojrzenie na `DATE` | typ domyślnie wyłączony, próg przechodzi 49 z 55 próbek | nie |
| pierwsze spojrzenie na etykiety VAT | „ust”, „vat” i „tin” są w zwykłej polszczyźnie, więc reguła i tak by ruszała `[z kodu]` | nie |

## 7. Progi

`progi_wydajnosci.py` ma pozycje „1600 osób” i „kontrola wysyłki” (`leaked_tokens`). Stary kod potrzebuje na nie ok. 44 i 40 krotności pracy przy wzorcach 17,2 i 15,5, więc by je oblał `[policzone]`.
Wzorce reguł są zaostrzone do dzisiejszych wyników, np. proza z 7,61 do 5,34; zapas (20% i 15%) bez zmian. Wzorce ze spaCy zostają.

## 8. Co zostaje

- **A420:** odmiana nazwisk nowego mapowania, 0,18 ms na osobę; to dziś największy koszt list osób.
- **A321:** znaczniki HTML czytane osobno przez strażników, bez zmian.
- **A168:** bez zmian od R29; ze spaCy szczyt tworzą tablice sieci neuronowej.
- Nie sprawdziłem: Pythona 3.11 i 3.13, zbiorów zewnętrznych, pełnej próby mutantów z R08 (osiem celowych błędów w nowym kodzie testy wyłapały), bramki pod obciążeniem.

## 9. Poprzeczka

`PO_KOLEI=1 bash docs/audyt/poprzeczka.sh .venv312`: kod 0 `[odtworzone]`. 8930 testów przeszło, 1 pominięty (brak tesseracta z polskimi danymi), pokrycie 99%;
haki, `ruff check`, `ruff format --check` i `mypy` bez uwag.

Na ostatecznym kodzie powtórzone osobno: `progi_wydajnosci.py` (13 z 13 pozycji) i z `--ner` (7 z 7) w progach, a `run.py` i `run_agent.py`, z modelem i bez, dają wynik identyczny co do bajtu z tym sprzed zmian.
