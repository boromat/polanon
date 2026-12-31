# R74 - ulepszenia VI: wydajność i pamięć na dużych korpusach

Gałąź `audyt/0.5.2`, Python 3.12.14, spaCy 3.8.21, `pl_core_news_md`, Ryzen 5 4500U. „Przed” to `1720af2`. Dane zmyślone, bez sieci.
Liczby `[odtworzone]`, o ile nie zaznaczono inaczej. Testy: `tests/test_performance_r74.py` (liczą pracę i pamięć, nie sekundy).

**Najkrócej:** kolejne wywołanie w czacie z 60 wiadomościami jest maskowane 3 razy szybciej, a długi tekst z twardą spacją zajmuje trzecią część pamięci.
Pojedynczy nowy dokument zyskuje tylko 2-9%. Wynik maskowania jest identyczny.

**Do wiadomości właściciela:** zmienia się granica obrony. Reguły też pamiętają teraz, co znalazły (skrót z kluczem i pozycje), więc tekst już raz czytany
jest maskowany 16-20 razy szybciej niż nowy, a nie 4 razy. Czas zdradza to wyraźniej komuś, kto dzieli z innymi jeden `Anonymizer`. Bramka rozdziela klientów,
a `cache_texts=0` i `--forget-texts` wyłączają obie pamięci. Opisane w `THREAT_MODEL.md`.

## 1. Wynik

| Pozycja | Kryterium odbioru | Przed | Po | Stan |
|---|---|---|---|---|
| A469 następne wywołanie w czacie, 60 wiadomości: reguły / ze spaCy | stary i nowy kod na przemian | 1,80 / 1,99 s | **0,58 / 0,62 s** | naprawione |
| A470 szczyt pamięci, 200 KB z twardymi spacjami | `tracemalloc` | 20,1 MiB | **6,4 MiB** | naprawione |
| A471 100 zdań o znanej osobie przy 1600 osobach | na przemian | 974 ms | **496 ms** | naprawione |
| A472 tabela CSV, 3000 wierszy | na przemian | 434 ms | **395 ms** | naprawione |
| A473 opis modelu spaCy | `test_a473_...` | przy każdym tekście | raz | naprawione |
| A474 lista 2000 nazwisk | na przemian | 637 ms | **585 ms** | naprawione |
| progi czasu i pamięci | `progi_wydajnosci.py` | 13 pozycji | 16 pozycji, 7 zaostrzonych | dopisane |

### Czas

Dwa procesy, stary i nowy kod, dostają te same teksty na przemian i nigdy nie liczą jednocześnie. Mediana z 5 rund (13 dla umowy i cv, 3 dla ostatnich trzech ze spaCy).
Pamięć tekstów jest wyłączona wszędzie poza trzema pierwszymi wierszami.

| Tekst | Reguły: przed | po | zmiana | Ze spaCy: przed | po | zmiana |
|---|---|---|---|---|---|---|
| **następne wywołanie, 60 wiadomości, jedna nowa** | 1796 ms | 581 ms | **-68%** | 1993 ms | 618 ms | **-69%** |
| **5 wywołań rosnącego czatu, od pustej pamięci** | - | - | - | 9181 ms | 4312 ms | **-53%** |
| 60 wiadomości czytanych drugi raz | 608 ms | 152 ms | **-75%** | - | - | - |
| 100 zdań o znanej osobie przy 1600 osobach | 974 ms | 496 ms | **-49%** | - | - | - |
| 100 wiadomości, każda z nową osobą | 269 ms | 225 ms | -17% | - | - | - |
| 100 zdań bez danych przy 1600 osobach | 367 ms | 350 ms | -4% | - | - | - |
| `leaked_tokens` na nich | 308 ms | 290 ms | -6% | - | - | - |
| czat | 6,9 ms | 6,6 ms | -5% | 28,1 ms | 27,1 ms | -3% |
| e-mail | 25,1 ms | 23,9 ms | -5% | 95,1 ms | 93,0 ms | -2% |
| umowa | 242 ms | 219 ms | -10% (minimum -5%) | 919 ms | 900 ms | -2% |
| cv+zalacznik | 942 ms | 912 ms | -3% | - | - | - |
| 500 PESEL | 63,9 ms | 59,9 ms | -6% | - | - | - |
| 500 nazwisk | 151 ms | 140 ms | -7% | - | - | - |
| 2000 nazwisk | 637 ms | 585 ms | -8% | 1737 ms | 1675 ms | -4% |
| proza bez danych | 132 ms | 130 ms | -2% | 734 ms | 711 ms | -3% |
| tabela CSV, 3000 wierszy | 434 ms | 395 ms | -9% | - | - | - |

Zmiany do ok. 5% mieszczą się w szumie. Wobec wydania 0.5.2 następne wywołanie w czacie ze spaCy trwa 0,65 zamiast 3,3 s.

### Pamięć

| Szczyt `tracemalloc`, reguły (MiB) | Przed | Po |
|---|---|---|
| **umowa / cv+zalacznik z twardymi spacjami** | 5,05 / 20,14 | **1,56 / 6,39** |
| umowa / cv+zalacznik | 1,24 / 4,47 | 1,14 / 4,39 |
| 500 / 2000 nazwisk | 3,37 / 11,92 | 3,13 / 11,33 |
| 500 PESEL / tabela CSV | 1,40 / 3,61 | 1,30 / 3,55 |
| proza bez danych, czat, e-mail | 0,90 / 0,17 / 0,73 | bez zmian |
| rozmowa z nowymi osobami | 0,77 | 0,63 |
| krótkie teksty przy 400 / 1600 osobach, `leaked_tokens` | 2,63 / 10,40 / 4,93 | 2,64 / 10,46 / 4,96 |

Ostatni wiersz rośnie o mniej niż 1%. **Osobnym kosztem jest pamięć tekstów:** 8 MB przy 20 000 tekstów bez trafień, najwyżej ok. 25 MB przy limicie 100 000 zakresów,
na każdy proces maskujący. RSS ze spaCy po dokumencie 200 KB i 600 krótkich tekstach: 411 -> 413 MB.

### Czego nie pogorszono

| Pomiar | Wynik |
|---|---|
| `run.py`, `run.py --ner`, `run_agent.py`, `run_agent.py --ner` | pliki wyniku identyczne co do bajtu: 182 i 189 ze 190 danych, u agenta ze spaCy nadal 2 wycieki |
| 23 480 porównań na regułach, w nowym kodzie z włączoną pamięcią reguł: 21 409 napisów z testów, benchmarków i dokumentacji oraz 400 losowych rozmów | identyczne: tekst, mapowanie z kolejnością, zakresy, liczniki, `leaked_tokens`, `mask_known_values`, tury |
| 100 losowych rozmów ze spaCy, 568 porównań | identyczne |

Rozmowy obejmują mapowania do 400 osób w pomieszanej kolejności, tokeny wpisane ręcznie, stałe tokeny, twarde spacje, wypisane `\n`, wersaliki i cyrylicę, a pierwsze teksty wracają w nich drugi raz.

## 2. A469 - historia czatu była czytana przez reguły przy każdym wywołaniu

- **Hipoteza:** model spaCy pamięta, co znalazł, a reguły nie. Próbnik stosu: reguły to 70-95% czasu zwykłego tekstu, a czat wysyła całą historię za każdym razem.
- **Zmiana:** `RulesMemory` trzyma zakresy pięciu wbudowanych strażników reguł. Działa przy `default_guards()` z modelem i w bramce, także z `--rules-only`.
  Biblioteka na samych regułach nadal nic nie pamięta, bo tak obiecywała dokumentacja.
- **Klucz odporny na zmianę polityki:** skrót tekstu, klient i zbiór włączonych typów. Lista wyjątków, mapowanie, `institutions` i filtr ML działają później i są liczone od nowa.
  Strażnik użytkownika, podklasa wbudowanego i lista zakazana nie są pamiętane.
- **Cały tekst, nie akapit:** pamięć akapitów odrzuciła R55, bo gubi 2 z 1259 wykryć. Cały tekst daje dokładnie to samo.
- **Limit:** tyle tekstów, ile pamięta model, sprawdzane przy każdym tekście. `guards[-1].cache_texts = 0`, jedyny wyłącznik w 0.5.2, wyłącza więc też reguły.
- **Błędy złapane po drodze:** pierwsza wersja trzymała zbiór typów przy każdym tekście (51 zamiast 8 MB). Po wspólnym zbiorze inny wątek mógł podmienić go w kluczu, a wtedy
  tekst dostałby wykrycia dla cudzych typów, czyli wyciek. Oba testy tego wyścigu padają na wersji z błędem.

## 3. A470 - 72 bajty na znak za jedną twardą spację

Tekst czytany inaczej, niż go zapisano, ma dwie listy pozycji, po wpisie na znak. Wystarczy jedna twarda spacja, `\n` wypisane w JSON-ie albo pogrubiona etykieta.
Teraz to `array` po 4 bajty. Czas bez straty (244 -> 233 ms).

## 4. A471 - każde nowe zdanie czytało tokeny całej rozmowy

R64 zdjęła koszt wartości, ale przydział tokenu nadal sortował i czytał całe mapowanie. Teraz robi to raz, a gdy mapowanie urosło, dokłada tylko nowe wpisy.
Najstarszy token wygrywa jak dotąd, także przy pomieszanej kolejności: test porównuje czytanie po kawałku z czytaniem naraz na 60 losowych mapowaniach.
Przygotowane dane to te same wartości, które pamięć trzymała wcześniej, i znikają w `forget()`.

## 5. A472, A473, A474 - drobniejsze

- **A472, szukanie:** tablice dla wielu wartości opłacają się dopiero od ok. 330 wartości, a w tekście do 1500 znaków prawie nigdy. Kod przechodził na nie od 128 wartości i 300 znaków,
  a po R64 każdy tekst ma inny zestaw, więc budował je od nowa. Progi: 320 i 1500.
- **A472, scalanie:** każde wykrycie było porównywane z zachowanymi dotąd. Teraz tylko w grupie, która na siebie nachodzi; test porównuje obie wersje na 4000 losowych zestawów.
- **A473:** spaCy składa `nlp.meta` od nowa przy każdym odczycie, a filtr ML pytał o nie przy każdym tekście (4% czasu powtórzonej historii).
- **A474:** nazwisko było rozkładane osobno dla postaci kanonicznej, podstawowej i przypadków. Pamięć jest mała (16 słów, 8 nazwisk): większa dawała podobny zysk i podnosiła szczyt pamięci.

## 6. Nie zrobione, z pomiarem

| Pomysł | Pomiar | Decyzja |
|---|---|---|
| wspólne czytanie tabel | od R47 tabele są czytane raz na tekst; `in_cells` to 3% tabeli CSV | nic do zrobienia |
| pierwsze spojrzenie na zagraniczny telefon i numery VAT | razem ok. 9 ze 130 ms prozy, ale tylko w tekście bez cyfr; z PESEL-em w tekście zysk znika | nie: każde spojrzenie to możliwy wyciek |
| pamięć akapitów | R55: gubi wykrycia | nie powtarzałem |

## 7. Progi

Trzy nowe pozycje: „historia czatu” (A469), „umowa, twarde spacje” (A470, pamięć) i „tokeny rozmowy” (A471). Stary kod potrzebuje na pierwszą ok. 4 razy, na trzecią ok. 2 razy więcej czasu,
a na drugą 3 razy więcej pamięci, więc oblałby każdą `[policzone]`. Siedem pozycji jest zaostrzonych, np. 2000 nazwisk z 34,7 do 28,8. Zapas (20% i 15%) bez zmian.
Wynik: 16 z 16 pozycji bez spaCy i 7 z 7 z `--ner`, oba przebiegi kod 0. Wzorce ze spaCy zostają.
Dwie uwagi: „historia czatu” wahała się między 6,5 a 7,6, stąd wzorzec 7,2. „Proza bez danych” ma 6,2 przy progu 6,4, ale tyle samo miała przed rundą (6,1), choć wzorzec z R64 to 5,3.

## 8. Co zostaje

- **A475 (nowe):** w powtórzonej historii rządzi teraz szukanie znanych wartości i przygotowanie tekstu, ok. 5 ms na wiadomość 1500 znaków przy 700 wartościach.
  Tekst jest maskowany średnio dwa razy na wywołanie, bo mapowanie rośnie.
- **A420:** odmiana nazwisk nowego mapowania, nieco tańsza (A474), nadal największy koszt list osób. **A321:** bez zmian.
- Nie sprawdziłem: Pythona 3.11 i 3.13, zbiorów zewnętrznych, prawdziwego FastPDN, pełnej próby mutantów z R08, bramki pod obciążeniem.

## 9. Poprzeczka

`PO_KOLEI=1 bash docs/audyt/poprzeczka.sh .venv312` `[odtworzone]`: haki, `ruff check`, `ruff format --check`, `mypy` i tory 1, 2, 3, 5 i 6 z kodem 0, tor 4 z jednym błędem.
Test `test_a203_every_character_keeps_its_place` porównywał pozycje z listą, a są teraz tablicą; wartości się zgadzały. Po poprawce testu powtórzony został cały tor 4
(6703 testy, kod 0), a nie wszystkie tory, bo kod biblioteki się nie zmienił. Razem 9345 testów przeszło, 1 pominięty (brak tesseracta z polskimi danymi), pokrycie 99%.

Zmieniony jest też `test_the_search_for_known_values_is_prepared_once_per_set_of_values`: dostał więcej wartości i dłuższe teksty, bo przy dawnych tablice już nie powstają (A472).
