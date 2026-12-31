# R47 - ulepszenia III: wydajność i pamięć

Gałąź `audyt/0.5.2`, Python 3.12.14, spaCy 3.8.21, `pl_core_news_md`, Ryzen 5 4500U. „Przed” to `7500dc5`. Dane zmyślone, bez sieci.
Czasy mierzone pojedynczo, przed i po tego samego dnia. Wszystkie liczby `[odtworzone]`, o ile nie zaznaczono inaczej.

Testy: `tests/test_performance_r47.py` (liczą pracę i pamięć, nie sekundy). Próg czasu: `benchmarks/progi_wydajnosci.py [--ner]`.

## 1. Wynik

| Pozycja | Kryterium odbioru | Przed | Po | Stan |
|---|---|---|---|---|
| A124 reguły bez trafienia | umowa 50 KB, same reguły (`wydajnosc pomiar`) | 359-373 ms | **253-259 ms** | naprawione |
| A220 tabele | wiersze tabeli czytane przez strażników, 21 wierszy (test) | 84 | **21** | naprawione |
| A285 strata wobec `main` | umowa / e-mail / czat, same reguły; `main` mierzony dziś | 339 / 33 / 9 ms na `main` | **259 / 27 / 7 ms** | naprawione |
| A221 tokenizer FastPDN | drugi odczyt tego samego tekstu; szybszy znaczy, że słowa zostały | 20,8 -> 15,0 ms | **20,3 -> 20,3 ms** | naprawione na modelu zastępczym |
| A218 telefon po etykiecie | kawałki numerów w 32 podziałach, odwrotnie / potasowane | 93 / 76 | **15 / 6** | częściowo |
| A125 próg | `progi_wydajnosci.py` na starym i nowym kodzie | brak | kod **1** / **0** | naprawione |
| A219 tokenizer spaCy | większa rozgrzewka, 2000 -> 20 000 słów | 38 ms startu | 418 ms startu, zysk 1-2 ms na 12 KB | odrzucone |

### Czas maskowania korpusów z R09

| Korpus | Reguły: przed | po | zmiana | Ze spaCy: przed | po | zmiana |
|---|---|---|---|---|---|---|
| czat | 10 ms | 7 ms | -30% | 31 ms | 29 ms | -6% |
| email | 38 ms | 28 ms | -26% | 109 ms | 98 ms | -10% |
| umowa | 359 ms | 259 ms | -28% | 1041 ms | 927 ms | -11% |
| cv+zalacznik | 1423 ms | 1021 ms | -28% | 4171 ms | 3725 ms | -11% |
| 500 PESEL | 90 ms | 71 ms | -21% | 312 ms | 295 ms | -5% |
| 500 nazwisk | 223 ms | 201 ms | -10% | 467 ms | 445 ms | -5% |
| 2000 nazwisk | 955 ms | 860 ms | -10% | 2063 ms | 1961 ms | -5% |
| proza bez danych | 282 ms | 173 ms | -39% | 867 ms | 760 ms | -12% |

Sami strażnicy regułowi na tabelach (`ulepszenia tabele`), skróty wyników identyczne na wszystkich 7 tekstach:

| Tekst | Przed | Po | Zmiana |
|---|---|---|---|
| CSV ze średnikiem / z przecinkiem | 387 / 397 ms | 282 / 285 ms | -27 / -28% |
| CSV z osobami | 786 ms | 597 ms | -24% |
| Markdown | 648 ms | 443 ms | -32% |
| tabulatory bez nagłówka | 723 ms | 517 ms | -28% |

### Czego nie pogorszono

| Pomiar | Przed | Po |
|---|---|---|
| `run.py`, `run.py --ner`, `run_agent.py`, `run_agent.py --ner` | wzór | identyczne pliki wyniku |
| strażnicy regułowi na 30 461 tekstach (napisy z testów repo, mieszane i psute) | wzór | 0 zgubionych zakresów, 14 nowych, wszystkie w zapisach z „ſ”, „ı” lub „İ” |
| szczyt `tracemalloc`, same reguły | umowa 1,8 MB, 2000 nazwisk 14,3 MB | identycznie |
| szczyt `tracemalloc`, ze spaCy | umowa 71,9 MB, cv 72,8 MB | 72,0 i 73,1 MB |
| szczyt RSS, ze spaCy | 427 MB | 432 MB (+1%) |
| pamięć na tabelach: CSV z osobami / bez danych / SQL | 11,8 / 3,3 / 4,8 MB | identycznie |
| `import polanon` | 347 ms | 338 ms |
| maski w ustępach z samych liczb | 313 na 3814 | 313 na 3814 |

**Pamięć ze spaCy** jest o 0,1-0,3 MB `tracemalloc` i 1-5 MB RSS wyższa. Różnica jest mała, ale widoczna, a jej przyczyny nie ustaliłem.
Pamięć się więc nie zmniejszyła: ta runda daje czas.

## 2. A124 - pierwsze spojrzenie przed regułą

- **Hipoteza:** `regex_pl` to 45% umowy, głównie reguły, które niczego nie mogą znaleźć. Wzorzec zaczynający się od etykiety albo `(?<!...)`
  jest próbowany na każdym znaku.
- **Zmiana:** przy regule stoi to, co każde jej trafienie zawiera: kawałek słowa („znak”, „.com/”) albo kształt z cyfr zaczynający się od
  cyfry, którego `re` szuka 5-10 razy szybciej (`_first_look.py`, `_where`). Na prozie z 92 reguł uruchamia się najwyżej 35, a było 88.
  To samo dostały `secrets`, `company_pl` (12,5 ms na umowie bez żadnej firmy) i numery w luźnych grupach.
- **Błędna bramka to wyciek**, więc: bramki słowne *dowodzi* test, przechodząc drzewo wzorca (każda droga musi zawierać słowo), a
  bramki z cyfr sprawdzają przykłady ułożone z budowy reguły.
- **Zysk uboczny:** dotychczasowa bramka w `secrets` przepuszczała `Haſło: Zima2026!` (z „ſ”), które `(?i)` czyta jak „s”. Teraz jest maskowane.
  **Sprostowanie (R52):** ten zapis był maskowany także wcześniej, inną regułą; jawny był dopiero w znacznikach, `<b>Paſsword:</b> Zima2026!`.
- Wejścia wrogie: żadna z nowych bramek nie rośnie ponadliniowo (`podejrzany` z `wydajnosc wzorce`).

## 3. A220 - jedno czytanie tabel

Interfejs strażników **nie wymagał zmiany**. `detect` otwiera blok, w którym czytniki oznaczone `read_once` (`tables`, `in_sql`, `fields`)
oddają wynik wszystkim strażnikom tego samego tekstu. Po bloku nic nie zostaje; strażnik wołany osobno czyta sam. HTML (`_markup.named`)
każdy strażnik czyta nadal osobno, bo pyta o inne nazwy pól (A321).

## 4. A221 - tokenizer FastPDN trzymał słowa

- **Ustalenie:** model BPE z `tokenizers` pamięta do 10 000 pociętych słów do końca procesu, czyli także nazwiska.
- **Dowód:** drugi odczyt tych samych słów trwa 15,0 zamiast 20,8 ms, a po wyczyszczeniu pamięci znowu 21,1 ms.
- **Zmiana:** `_resize_cache(0)` po wczytaniu. Koszt to ok. 5 ms na 60 KB, przy czytaniu modelem niezauważalny `[policzone]`.
- **Granice:** metoda jest prywatna; tam, gdzie jej nie ma, słowa zostają. FastPDN nie jest wyeksportowany, więc sprawdziłem to na
  tokenizerze tego samego rodzaju, nauczonym na losowych słowach. Że FastPDN używa BPE, wnioskuję z kodu `_fastpdn.py` `[z kodu]`.

## 5. A218 - telefon w ustępach nie po kolei

Dziewięć cyfr jest sklejanych tylko wtedy, gdy pierwszy kawałek stoi po etykiecie telefonu. Zostają: telefon bez etykiety (30 kawałków, bez zmian),
nazwisko oraz miejsca, gdzie przed urwaną końcówką akurat stanie inny cały numer. Zalecenie „ustępy po kolei” nadal obowiązuje.

## 6. A125 - próg

`progi_wydajnosci.py` dzieli czas przez czas stałej pracy wzorcowej, więc mało zależy od maszyny; dwa przebiegi różniły się o ok. 1%
(proza 9%), a zapas to 20%. Stary kod daje kod 1 na czacie, e-mailu, umowie i prozie. **Na listach PESEL-i i nazwisk stary kod mieści się w zapasie**,
więc regres do ok. 20% tam nie wyjdzie. W CI go nie ma: wspólne maszyny są za głośne. Pamięć i liczbę uruchomionych reguł pilnują zwykłe testy.

## 7. Odrzucone i co zostaje

- **A219:** pomiar w tabeli; tokenizer to ok. 15 z 205 ms na 12 KB, koszt po stronie spaCy.
- **A320 (nowe):** import urósł na gałęzi z 230 do 338 ms, głównie przez liczbę wzorców (230 -> 499).
- **A321 (nowe):** HTML czytany osobno przez strażników.
- Nie sprawdziłem: prawdziwego FastPDN, Pythona 3.11 i 3.13, zbiorów zewnętrznych, mutantów z R08, `skala`, `rozmowa` i `bramka`.

## 8. Poprzeczka

`bash docs/audyt/poprzeczka.sh .venv312`, **kod 0**: haki, `ruff check .`, `ruff format --check .`, `mypy polanon`; 7615 testów zielonych, 1 pominięty
(brak `tesseract`), pokrycie 99% (11 104 instrukcje, 117 niepokrytych; przed rundą 11 027 i 117). Potem zmieniła się tylko treść tego pliku.
