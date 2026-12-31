# R77 - domknięcie audytu i przygotowanie 0.6.0

Gałąź `audyt/0.5.2`, Python 3.12, spaCy z `pl_core_news_md`, 27 grudnia 2026. „Przed” to `a1464a9` (koniec R76), „po” to `6ebb6d7`. Dane zmyślone, testy bez sieci.
Liczby `[odtworzone]`, o ile nie zaznaczono inaczej.

**Najkrócej:** A427 i A287 są zamknięte, wersja 0.6.0 jest przygotowana lokalnie, bez tagu i bez wypchnięcia.
A426, A453, A457 i A480 czekają na decyzję właściciela. Runda znalazła dwie nowe pozycje, A485 (C) i A486 (B). **Dogrywka z 28 grudnia (rozdział 11) zamknęła A485, a A486 w części: nazwisko, po którym nie widać, że nim jest, zostaje jawne na samych regułach. To nowa pozycja A487 i decyzja właściciela.**
Rozdziały 2-10 opisują stan sprzed dogrywki.

## 1. Stan pozycji

| Pozycja | Stan | Dowód |
|---|---|---|
| A427, numery w linii formularza | **naprawione**, `8558bea` | 16 testów pada na kodzie sprzed zmiany, wszystkie przechodzą teraz |
| A287, warunki bez testów | **naprawione**, `df0d06a`; kod bez zmian | te same 26 testów przechodzi na starym i nowym kodzie, mutanty niżej |
| A426, samo `name` | decyzja właściciela | rozdział 4 |
| A457, `institutions="masked"` bez modelu | decyzja właściciela | rozdział 4 |
| A480, sekwencje ucieczki z pliku JSON | decyzja właściciela | rozdział 4 |
| A453, kto wypycha tagi `v*` | zadanie właściciela na GitHubie | rozdział 5 |
| A485 (C) | **naprawione**, `6d586ab` | rozdział 11 |
| A486 (B) | **naprawione w części**, `6d586ab` | rozdział 11; reszta to A487 |
| A487 (B), A488 (C) | nowe, otwarte; A487 to decyzja właściciela | rozdział 11 |

## 2. A427

**Co jest maskowane:** numer po dwukropku za „klient”, „pacjent”, „abonent”, „pracownik”, „uczeń”, „student”, „osoba (kontaktowa)”, `customer`, `patient`, `employee`, `Kunde` i podobnych, jeśli zdradza go kształt (znak albo litery i pięć cyfr, albo 7-9 cyfr), oraz 5-11 cyfr po „Nr karty:”.
To te same słowa i te same progi, które R88 przyjęła w JSON-ie i kolumnie.

**Co zostaje jawne:** „klient: 88140”, kwoty, daty, zakresy, wersje, UUID, ciśnienie „120/80”, „Nr karty graficznej:”. Telefon, kod pocztowy i karta bankowa zachowują swój typ.

| Pomiar | Przed | Po |
|---|---|---|
| `forms`, 20 numerów w liniach formularza (nowy zbiór) | 0 | **20** |
| `forms_plain`, 47 linii, które mają zostać (nowy zbiór), nadmiar | 0 | 0 |
| 31 pozostałych zbiorów `run.py`, same reguły: ukryte / w części / nadmiar | - | wszystkie liczby bez zmian |
| `run_agent.py`, `proby_audytu.py --bez-ner`, same reguły | - | wynik identyczny co do bajtu |
| `slepa_r60`, `slepa_r70`, same reguły | 161 z 207 i 352 z 481, nadmiar 3 i 8 | identyczny co do bajtu |
| obce teksty z dysku: 14 162 pliki, 115 MB dokumentacji, konfiguracji i tłumaczeń | - | 0 trafień |
| ze spaCy, wszystkie 33 zbiory `run.py` | `forms` 0 z 20, nadmiar 1 | `forms` **20 z 20**, nadmiar 1; reszta bez zmian (`core` 189 ze 190, nadmiar 6) |

- **Zbiory `forms` pisał autor reguły,** więc to testy regresji, nie miara skuteczności. Ślepe próby nie mają ani jednej takiej linii z jawnym numerem, więc ich brak zmian mówi tylko o nadmiarze.
- **Obce teksty to słaby dowód:** etykieta z dwukropkiem stała w nich tylko 13 razy.
- **Znany nadmiar:** „klient: FV/2026/12/0044” staje się numerem klienta, choć to faktura; w JSON-ie jest tak od R88. Opisane w `docs/THREAT_MODEL.md`.
- **Pierwsza wersja reguły miała trzy błędy, wszystkie znalezione przed commitem:** gubiła numer nad wierszem „Osoba kontaktowa:” (2 z 20), maskowała „120/80 mmHg” i zmieniała turę: `{"nr_karty_sieciowej": "440719"}` stawało się numerem klienta. Ten trzeci złapał test z R88. Tura czyta takie klucze po etykiecie „nr karty”, więc etykieta to teraz „nr karty kredytowej” (`polanon/turn.py`).

## 3. A287

`mutanty_audytu.py` na wszystkich 171 miejscach w trzech plikach, a nie na próbie. Testy sprzed rundy: lekkie, bez modelu.

| Plik | Miejsc | Przeżyło przed | Po |
|---|---|---|---|
| `polanon/leaks.py` | 34 | 0 | 0 |
| `polanon/keyfile.py` | 31 | 3 | 0 |
| `polanon/turn.py` | 106 | co najmniej 14 | 0 |

- **„Co najmniej”:** 25 miejsc w `turn.py` sprawdzono dopiero razem z nowymi testami. Dwa mutanty w `keyfile.py` kończą się limitem czasu, bo zapętlają program; liczę je jako złapane.
- Najwięcej luk miało odróżnianie pliku od tekstu obok niego (`_is_file`): po odwróceniu warunku tekst obok obrazu mógł wyjść jawnie, a testy przechodziły.
- **Reguły z R88:** cztery warunki wskazane w R89 mają testy progów (5, 11 i 12 cyfr karty, dwa równe numery z kreską, numer pod `nazwisko`). Mutantów w `recognizers_pl.py` nie puszczałem osobno. Nowe warunki z A427 w `_claims_and_papers.py`: przeżyło 0 z 13 w tym pliku.
- Testy nie wykazały błędu w kodzie. Wzorców wyrażeń regularnych narzędzie nie mutuje.

## 4. Decyzje właściciela

Kodu w tych trzech sprawach nie zmieniłem, bo każda zmienia zachowanie domyślne albo istniejące dane.

### A426: nazwisko spoza list pod samym `name`

| Wariant | Trafienia | Nadmiar |
|---|---|---|
| **A. jak dziś:** `name` tylko w obiekcie klienta | `slepa_r60` 163 | `people_plain` 1 |
| B. każde `name` | `slepa_r60` 168 (+5), `slepa_r70` bez zmian | `people_plain` **7** (+6), reszta bez zmian |

Trafienia liczone tu prościej niż w `slepa_audytu.py` (czy wartość zniknęła z tekstu), stąd 163, a nie 161. Wariant B to nakładka w pamięci, nie ma jej w repozytorium.
**Zalecenie: A.** Pod `name` stoją też narzędzia, pliki i produkty, a model, który nie widzi ich nazw, gorzej pracuje. Kto trzyma osoby pod `name`, ma spaCy, `denylist` i obiekt `"customer": {...}`.

### A457: `institutions="masked"` bez modelu

„Piszę do Sądu Rejonowego w Rzeszowie, ul. Długa 5, 35-001 Rzeszów.”

| Ustawienie | Same reguły | Ze spaCy |
|---|---|---|
| `"readable"`, domyślne | „Sądu Rejonowego w `<MIEJSCE_1>`” | tak samo |
| `"masked"` | „Sądu Rejonowego w **Rzeszowie**”, choć „Rzeszów” w adresie jest ukryty | `<FIRMA_1>` |

Zbiory tego nie rozstrzygają: `core`, `letters_blind` i `documents_blind` dają przy obu ustawieniach te same sumy.

| Wariant | Zysk | Koszt |
|---|---|---|
| A. zostawić, opis już jest | nic się nie psuje | najostrzejsze ustawienie chroni miasto słabiej niż domyślne |
| **B. bez modelu maskować samo miasto, jak w `"readable"`** | znika ta różnica | pytania mogą się rozejść z indeksem zrobionym wcześniej w tym trybie bez modelu; zmienia się test w `test_institutions.py` |
| C. bez modelu maskować całą nazwę | pełna obietnica nazwy trybu | jak B, a do tego nowa reguła na nazwy urzędów i jej nadmiar do zmierzenia |

**Zalecenie: B,** najlepiej razem z 0.6.0, bo to wydanie i tak ogłasza zerwania zgodności. Jeśli nie teraz, to A do następnego wydania z podniesionym drugim numerem.

### A480: sekwencje ucieczki w mapowaniu z pliku JSON

Rekord z „Żaneta Ogórkowicz” i `Spółdzielnia "Zorza"`:

| Wariant | Odpowiedź zdaniem | Przywrócona kopia pliku |
|---|---|---|
| **A. jak dziś** | `\u017baneta`, `\"Zorza\"` | dokładna co do bajtu |
| B. mapowanie z odkodowaną wartością, `restore` bez zmian | poprawna | **niepoprawny JSON**, bo cudzysłów kończy napis |
| C. jak B, a `restore` escapuje w JSON-ie | poprawna | poprawny JSON, ale `\u017b` wraca jako „Ż”, więc nie co do bajtu `[z kodu]` |

**Zalecenie: A w 0.6.0.** Nic nie wycieka, a obejście działa: `turn.mask_data` na wczytanych rekordach daje w mapowaniu „Żaneta Ogórkowicz”. C ma sens później, jako osobna funkcja do przywracania plików JSON, żeby `restore` nie zgadywał, czym jest tekst.

## 5. Zadanie właściciela na GitHubie: A453

Kto może wypchnąć tag `v*`, może go wypchnąć razem ze zmienionym `release.yml` i ominąć sprawdzenia. Przed tagiem `v0.6.0` trzeba ustawić:

1. regułę ochrony tagów `v*` (Settings, Rules), z listą osób, które mogą je tworzyć;
2. w środowisku `pypi` (Settings, Environments) wymaganą zgodę i ograniczenie do tagów `v*`.

Tych ustawień z repozytorium nie widać i niczego w nich nie ruszałem.

## 6. Nowe znaleziska

- **A486 (B):** „Osoba kontaktowa: Sędzimir Ogórkowicz” wychodzi jawnie na samych regułach, tak samo po „Osoba:”, `customer:`, `person:` i `employee:`. Po „Pracownik:”, „Klient:”, „Pacjent:” i „Uczeń:” nazwisko jest maskowane od R75. To niezamknięta część A427, której opis mówił o nazwiskach; zlecenie tej rundy obejmowało numery. `docs/THREAT_MODEL.md` podaje teraz, po których słowach nazwisko jest ukrywane.
  **Naprawione w części w dogrywce,** rozdział 11.
- **A485 (C):** „Klient 88140-227” bez dwukropka jest jawne, gdy następny wiersz zaczyna się od „Osoba”. Starsza reguła bierze to za „osób”. Lista jest wspólna dla wielu reguł, więc jej wtedy nie zmieniałem. **Naprawione w dogrywce,** rozdział 11.

## 7. Wydanie 0.6.0

- `__version__ = "0.6.0"`; w `CHANGELOG.md` sekcja `[Unreleased]` to teraz `[0.6.0] - 2026-12-27`, ze wstępem i ostrzeżeniem o kopiach DOCX z tabelami (A356).
- Sprawdzenie z `release.yml` uruchomione lokalnie dla `0.6.0` przechodzi.
- Tagi obrazu w obu README i w `deploy/open-webui/docker-compose.yml` to teraz `0.6.0` i `0.6`. **Do publikacji obrazu `:0.6` te polecenia nie zadziałają,** więc na `main` powinny trafić tuż przed tagiem. Animacje `docs/demo*.svg` i ich skrypt pokazują od dawna `:0.4`; nie ruszałem ich. Pozostałe „0.5.2” w README opisują, na której wersji zrobiono pomiar, więc zostały. `llms.txt` nie podaje wersji.
- Stałe tokeny są takie same jak w `v0.5.2` w trzech próbach (osoba, telefon i e-mail, PESEL). Inny token dostaje wartość, która zmieniła typ: „Klient 600100200”.
- Paczek nie budowałem. Tagów, wypchnięć i zmian na `main` nie było.

## 8. Czas i pamięć

Same reguły, najlepszy z 4 procesów na przemian; pamięć to szczyt `tracemalloc`.

| Korpus | Przed, ms | Po, ms | Zmiana | MB przed -> po |
|---|---|---|---|---|
| czat | 6,4 | 6,4 | +0,1% | 0,04 -> 0,04 |
| e-mail | 23,1 | 23,4 | +1,5% | 0,13 -> 0,13 |
| umowa | 233,2 | 223,2 | -4,3% | 1,12 -> 1,12 |
| cv+zalacznik | 926,2 | 926,2 | 0,0% | 4,45 -> 4,45 |
| 500 PESEL | 55,5 | 55,6 | +0,3% | 0,58 -> 0,58 |
| 500 nazwisk | 56,5 | 55,7 | -1,4% | 0,86 -> 0,86 |
| 2000 nazwisk | 247,7 | 243,4 | -1,8% | 3,44 -> 3,44 |
| proza bez danych | 135,5 | 143,4 | +5,8% | 1,05 -> 1,05 |
| **500 formularzy po dwa numery** | 84,9 | 120,2 | **+41%** | 0,38 -> 1,06 |

Same nowe reguły kosztują 1,5% czasu prozy, 0,8% umowy i 0,9% e-maila, więc reszta różnic to szum maszyny. Ostatni wiersz maskuje 1000 numerów, które wychodziły jawnie.
`progi_wydajnosci.py`: 16 z 16, kod 0.

## 9. Bramka

`docs/audyt/poprzeczka.sh` na osobnych klonach obu commitów.

| Pomiar | Przed, `a1464a9` | Po, `6ebb6d7` |
|---|---|---|
| haki, `ruff check .`, `ruff format --check .`, `mypy polanon` | kod 0 | kod 0 |
| `pytest`, sześć torów | 9551 zaliczonych, 1 pominięty | **9631** zaliczonych, 1 pominięty (brak polskich danych tesseracta) |
| Pokrycie | 99%, 56 z 12 886 instrukcji bez testu | 99%, 56 z 12 894 |
| Kod całości | 0 | 0 |

- „Przed” szło z `PO_KOLEI=1`, „po” w trzech-czterech torach naraz (6 min).
- **Pierwszy przebieg „po”, na `131a8f4`, dał kod 1:** cztery testy przykładów z README wykryły obraz `:0.5` przy wersji 0.6.0. Poprawiłem to w commicie wydania i powtórzyłem całą bramkę.
- Po bramce doszły tylko pliki w `docs/audyt`; dla nich powtórzyłem haki i testy dokumentacji.

## 10. Niesprawdzone

- `run_agent.py --ner` przed i po (progi benchmarku agenta z modelem są w bramce i przechodzą), Python 3.11 i 3.13, Windows, Docker, CI na GitHubie, FastPDN, zbiory zewnętrzne.
- Ślepa próba na A427: potrzebny obcy autor.
- Niezależnej weryfikacji tej rundy nie było.

## 11. Dogrywka: A485 i A486

28 grudnia 2026. „Przed” to `c574bf6`, „po” to `6d586ab`. Wersja zostaje `0.6.0`.

**A485:** „osoba” nie jest już czytana jako liczone „osób”. „8814022 osób” i „osoby” nadal zostają jawne.

**A486:** nazwisko jest maskowane po „Osoba:”, „Osoba kontaktowa:” (też „odpowiedzialna”, „upoważniona”, „zgłaszająca”), `customer:`, `person:`, `employee:` i po pozostałych słowach, pod którymi R77 czyta numery (`patient:`, „abonent:”, „Mitarbeiter:”).
Potrzebny jest ślad, że to nazwisko: imię z listy, końcówka nazwiska („-ski”, „-wicz”) albo słowiańskie imię złożone („Ludomiła”, „Sędzimir”). Wartość musi stać w tym samym wierszu.

### Dlaczego nie każde dwa słowa z wielkiej litery

Pierwsza wersja używała filtra z pól JSON-a. Porównanie obu wariantów na tych samych listach, same reguły:

| Lista | Przed | **A. ze śladem nazwiska** (wdrożone) | B. każde dwa słowa, jak w JSON-ie |
|---|---|---|---|
| 150 zwykłych określeń, zbędne maski | 1 | **1** | 49 |
| 36 nazwisk ukrytych | 16 | **26** | 36 |

- Jedna zbędna maska była już przedtem („Zakład Krawiecki” jako firma). Wariant B dodaje 48, na przykład „Inspektor Nadzoru”, „Starsza Samotna”, „High Priority”.
- Listy pisał autor reguły, więc nie jest to ślepa próba. 78 określeń powstało przed wariantem A i to one go wymusiły; pozostałe 72 i wszystkie nazwiska sprawdzono dopiero po jego napisaniu. Końcówek słowiańskich imion po pomiarze nie zmieniałem.

### Pomiary

| Pomiar | Przed | Po |
|---|---|---|
| `form_names`, 50 osób i 2 telefony (nowy zbiór), same reguły | 19 | **37** |
| `form_names_plain`, 206 wierszy bez danych (nowy zbiór), same reguły, nadmiar | 0 | **0** |
| `form_names`, ze spaCy: ukryte / w części / jawne | 39 / 6 / 7 | **48 / 1 / 3** |
| `form_names_plain`, ze spaCy, nadmiar | 102 | 102 |
| 33 stare zbiory `run.py`, same reguły i ze spaCy | - | identyczne co do bajtu (`core` 182 i 189 ze 190, nadmiar 0 i 6) |
| `run_agent.py`, `proby_audytu.py --bez-ner`, `slepa_r60`, `slepa_r70`, same reguły | - | identyczne co do bajtu |
| obce teksty z dysku, 21 017 plików, 274 mln znaków | - | 0 trafień; słaby dowód, bo etykieta z dwoma słowami z wielkiej litery nie stała tam ani razu |
| czas ośmiu korpusów z R09, same reguły | - | od -0,6% do +0,5%, pamięć bez zmian |
| 500 formularzy z osobą | 131 ms | 156 ms (+19%), bo maskuje więcej osób |
| `progi_wydajnosci.py` | - | kod 0 |

- **102 zbędne maski ze spaCy to stan zastany:** model bierze określenia pisane wielką literą za nazwiska i firmy. Dogrywka go nie zmienia.
- 46 nowych testów pada na kodzie sprzed zmiany.

### Zostaje

- **A487 (B), decyzja właściciela:** „Osoba: Zbylut Strzępek” i „customer: Thorvald Quisenberry” są nadal jawne na samych regułach. Domknięcie to wariant B, czyli mniej więcej co trzecie zwykłe określenie w takiej linii zamaskowane jako osoba. **Zalecenie: zostawić A.** Kto ma w formularzach cudzoziemców, włącza spaCy albo podaje `denylist`.
- **A488 (C):** „Klient 88140-227” nad wierszem „Punkt odbioru: 3” jest jawne z tej samej przyczyny co A485: „Punkt” to też liczona rzecz. To samo dotyczy „Strona”, „Wpis”, „Users”. Zlecenie obejmowało „Osoba”; naprawa wymaga rozróżnienia, czy następny wiersz jest polem, i osobnego pomiaru.
- Nazwisko w wierszu pod etykietą zostaje jawne; opisane w `docs/THREAT_MODEL.md`.
- „Klient:”, „Pracownik:”, „Pacjent:” i „Uczeń:” działają jak od R75, bez wymogu śladu.

### Bramka

`docs/audyt/poprzeczka.sh` na osobnym klonie `6d586ab`, kod 0: 9704 testów zaliczonych (przed dogrywką 9631), 1 pominięty (brak polskich danych tesseracta), pokrycie 99%, 56 z 12 910 instrukcji bez testu. Haki, `ruff` i `mypy` kod 0.
Po bramce doszły tylko pliki w `docs/audyt`; dla nich powtórzyłem haki i testy dokumentacji. Niezależnej weryfikacji dogrywki nie było.
