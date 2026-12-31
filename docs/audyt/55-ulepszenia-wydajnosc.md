# R55 - ulepszenia IV: wydajność i pamięć

Gałąź `audyt/0.5.2`, Python 3.12.14, spaCy 3.8.21, `pl_core_news_md`, Ryzen 5 4500U. „Przed” to `267a803`. Dane zmyślone, bez sieci.
Wszystkie liczby `[odtworzone]`, o ile nie zaznaczono inaczej. Testy: `tests/test_performance_r55.py` (liczą pracę i pamięć, nie sekundy).

**Najkrócej:** zysk jest w długich rozmowach i na listach osób. Zwykły pojedynczy dokument jest szybszy najwyżej o kilka procent.

## 1. Wynik

| Pozycja | Kryterium odbioru | Przed | Po | Stan |
|---|---|---|---|---|
| A364 krótki tekst przy 400 / 1600 osobach | `wydajnosc rozmowa` | 10,3 / 43,3 ms | **1,8 / 6,2 ms** | naprawione |
| A364 `leaked_tokens` przy 400 / 1600 osobach | to samo, na tekst | 5,0 / 24,5 ms | **1,2 / 5,7 ms** | naprawione |
| A364 rozmowa, 200 wiadomości, każda z nową osobą | stary i nowy kod na przemian | 2,25 s | **0,80 s** | naprawione |
| A365 szczyt pamięci, 200 KB / 2000 nazwisk | `wydajnosc pamiec` | 6,6 / 14,3 MB | **4,9 / 12,8 MB** | naprawione |
| A366 lista 2000 nazwisk | stary i nowy kod na przemian | 860 ms | **734 ms** | naprawione |
| A363 „czytanie tabel” | krotność pracy przy 4 ziarnach skrótów | 1,12-1,61 | **1,04-1,09** | naprawione |
| A125 progi dla rozmów | `progi_wydajnosci.py` na starym i nowym kodzie | kod **1** | kod **0** | dopisane |

### Czas

Dwa procesy, stary i nowy kod, dostają te same teksty na przemian i nigdy nie liczą jednocześnie. Mediana z 9 rund (ze spaCy z 4). Zwykły pomiar
„najpierw jeden, potem drugi” tu nie wystarcza: ten sam kod dawał na umowie raz 240, raz 251 ms.

| Tekst | Reguły: przed | po | zmiana | Ze spaCy: przed | po | zmiana |
|---|---|---|---|---|---|---|
| czat | 7,5 ms | 7,4 ms | -2% | 28,6 ms | 28,8 ms | 0% |
| e-mail | 27,9 ms | 26,6 ms | -5% | 98,0 ms | 96,8 ms | -1% |
| umowa | 252 ms | 251 ms | 0% | 926 ms | 916 ms | -1% |
| cv+zalacznik | 1018 ms | 985 ms | -3% | - | - | - |
| 500 PESEL | 73,8 ms | 72,3 ms | -2% | 296 ms | 293 ms | -1% |
| 500 nazwisk | 200 ms | 171 ms | -15% | 442 ms | 414 ms | -6% |
| 2000 nazwisk | 860 ms | 734 ms | -15% | 1971 ms | 1849 ms | -6% |
| proza bez danych | 171 ms | 152 ms | -11% | 769 ms | 744 ms | -3% |
| tabela CSV, 3000 wierszy | 479 ms | 468 ms | -2% | 1245 ms | 1215 ms | -2% |
| **rozmowa, 200 wiadomości** | 2253 ms | 796 ms | **-65%** | 4846 ms | 3312 ms | **-32%** |

Zmiany do ok. 5% mieszczą się w szumie. Na prozie minimum dało -6%, więc -11% to górna granica.

### Pamięć

| Szczyt `tracemalloc`, reguły | Przed | Po | Zmiana |
|---|---|---|---|
| umowa | 1,8 MB | 1,4 MB | -22% |
| cv+zalacznik | 6,6 MB | 4,9 MB | -26% |
| 500 PESEL | 2,1 MB | 1,7 MB | -19% |
| 500 nazwisk | 4,0 MB | 3,5 MB | -13% |
| 2000 nazwisk | 14,3 MB | 12,8 MB | -10% |
| proza bez danych | 1,5 MB | 0,9 MB | -40% |

RSS procesu prawie się nie zmienia: 200 KB 43 -> 41 MB, ze spaCy 411 -> 411 MB. Ze spaCy szczyt tworzą tablice sieci neuronowej (umowa 68,6 MiB, bez zmian).

### Czego nie pogorszono

| Pomiar | Wynik |
|---|---|
| `run.py`, `run.py --ner`, `run_agent.py`, `run_agent.py --ner` | pliki wyniku identyczne (ze spaCy nadal 2 wycieki z 317 u agenta) |
| 9000 losowych rozmów po 1-6 wiadomości | identyczne: tekst, mapowanie z kolejnością, zakresy, `leaked_tokens`, `mask_known_values`, tury, indeks |
| 2160 tekstów (50-4000 znaków) przy mapowaniach z 80-400 osób | identyczne |

## 2. A364 - w rozmowie płaciło się za wszystkich jej uczestników

- **Hipoteza:** krótka wiadomość przegląda całe mapowanie od nowa. Pod profilerem przy 400 osobach zdanie bez danych woła `fold` 1600 razy.
- **Zmiana:**
  - `_known_from` przygotowuje wartości, ich części i formy raz na mapowanie, a gdy mapowanie urosło, dokłada tylko nowe osoby;
  - `leaked_tokens` robi to samo raz na mapowanie;
  - tokeny rozmowy są czytane dopiero, gdy jest co zamaskować;
  - w tekście do 300 znaków wartości są szukane po jednej. Budowa tablic dla 800 wartości trwała 1 ms, a samo szukanie trwa 0,05-0,12 ms.
- **Prywatność:** przygotowane wartości to te same dane, które pamięć podręczna trzymała już wcześniej, dla najwyżej 8 ostatnich mapowań. `forget()`,
  wołane przez bramkę po każdym wywołaniu, czyści je; pilnuje tego test. Granica z `THREAT_MODEL.md` się nie zmienia.
- **Co zostaje:** koszt nadal rośnie z liczbą osób, tylko ok. 7-8 razy wolniej.

## 3. A365 - pamięć szukania

- Pozycje usuniętych odstępów były dwiema listami liczb, po wpisie na każdą spację tekstu. Teraz to `array`.
- Tablice prefiksów miały po cztery słowniki na wartość. Do 8 wartości o wspólnym początku trzyma teraz zwykła lista; budowa trwa 0,6 zamiast 1,0 ms na 800 wartości.
- Strażnik imion trzyma każde słowo raz, a nie przy każdym wystąpieniu.
- **Po drodze:** pierwsza wersja A364 podniosła szczyt na 2000 nazwisk z 14,3 do 15,2 MB. Wyłapał to pomiar, a tablice z tego punktu odrobiły to z nawiązką.

## 4. A366 - lista nazwisk

Nazwisko było odmieniane osobno dla każdego z siedmiu przypadków, a teraz raz. Drugi szyk („nazwisko imię”) nie jest już czytany, gdy pierwsze słowo nie
jest imieniem. Słowo, od którego osoba nie może się zacząć, strażnik pomija od razu; test sprawdza na 3000 losowych tekstów, że nikogo tak nie gubi.

## 5. A125, A363 - progi

**A363 miało inną przyczynę, niż zapisała R54.** Najpierw podniosłem liczbę prób z 5 do 25 i próg i tak padł (1,62). Czas zależał od `PYTHONHASHSEED`:
w jednym procesie zawsze 22 ms, w innym zawsze 32 ms, tak samo przed tą rundą. `distinct_words` sklejał *zbiór* słów, więc nazwa kolumny
stała w losowym miejscu, a pierwszy przesiew czytał wszystko przed nią. Teraz słowa idą w kolejności tekstu, czyli nagłówek jest pierwszy. Całe
maskowanie tabeli zyskuje na tym najwyżej 2-3%.

`progi_wydajnosci.py` ma dwie nowe pozycje: „krótkie teksty” (100 zdań przy 400 osobach) i „rozmowa” (100 wiadomości). Stary kod oblewa obie: 54,0 przy
wzorcu 10,7 i 28,2 przy wzorcu 13,6. Oblewa też pamięć umowy. Wzorce reguł są zaostrzone do dzisiejszych wyników („czytanie tabel” z 1,34 do 1,08), zapas (20% i 15%) bez zmian.

## 6. Odrzucone po pomiarze

| Pomysł | Pomiar | Decyzja |
|---|---|---|
| pamięć wykryć dla powtarzanych akapitów | czytanie akapit po akapicie gubi 2 z 1259 wykryć (ze spaCy 3 z 1556, i 7 nowych); powtórzone akapity to 0,0% znaków w 185 tekstach repozytorium | nie: ryzyko wycieku bez zysku |
| `_scan` na iteratorach z C | 7,4 i 10,1 ms zamiast 6,7 ms na 50 KB | nie |
| mniejszy kawałek dla spaCy | zmienia odczyt modelu; R29 dobrała 25 000 znaków `[z kodu]` | nie |
| dalsze pierwsze spojrzenia na reguły | na prozie najdroższa reguła wzorcowa to 5 ze 118 ms, a każda bramka to możliwy wyciek | nie |

## 7. Co zostaje

- **A218:** telefon bez etykiety i nazwisko w ustępach nie po kolei. Nie ruszałem: sklejanie dziewięciu cyfr bez etykiety maskowałoby zwykłe kwoty (R29).
- **A220, A221:** zamknięte w R47, bez zmian. FastPDN nadal nie jest wyeksportowany, więc prawdziwego modelu nie sprawdziłem.
- **A321:** HTML czytany osobno przez strażników. Pod profilerem czytanie znaczników to ok. 12% maskowania tabeli HTML z 500 osobami.
- **A367 (nowe):** `check_mapping` przegląda całe mapowanie przy każdym tekście; przy 1600 osobach to ok. jedna czwarta reszty kosztu pod profilerem.
- **A368 (nowe):** `/tmp` na tej maszynie to dysk w pamięci (3,4 GB) i się zapełnił; pierwszy przebieg poprzeczki padł przez to, a nie przez kod.
- Nie sprawdziłem: Pythona 3.11 i 3.13, zbiorów zewnętrznych, mutantów z R08, bramki pod obciążeniem.

## 8. Poprzeczka

`bash docs/audyt/poprzeczka.sh .venv312`, **kod 0**: haki, `ruff check .`, `ruff format --check .`, `mypy polanon`; 8179 testów zielonych, 1 pominięty
(brak `tesseract`), pokrycie 99% (11 607 instrukcji, 115 niepokrytych). Potem zmieniła się tylko treść dokumentów.

Pięć starych testów wymagało zmiany, bo pilnowały wnętrza: trzy w `test_pipeline.py` dostały tekst, w którym jest co zamaskować albo jest dłuższy niż 300
znaków, `test_many_people.py` woła funkcje pod nowymi nazwami, a `test_inflection.py` czyści pamięć odmiany przed podmianą funkcji. Oczekiwane wyniki
maskowania są te same.
