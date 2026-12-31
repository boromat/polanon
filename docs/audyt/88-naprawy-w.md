# R88 - naprawy W: numery bez „nr” i nazwisko pod słowem-osobą

Gałąź `audyt/0.5.2`, Python 3.12, spaCy z `pl_core_news_md`. „Przed” to `6a50b00` (koniec R62). Dane zmyślone, bez sieci.
Liczby `[odtworzone]`, o ile nie zaznaczono inaczej. Testy: `tests/test_detection_r88.py`, `tests/test_benchmark.py`.

**Najkrócej:** A417 i A418 są zamknięte. W ślepej próbie R60 jawnych ubyło z 67 do 51 (same reguły) i z 43 do 29 (ze spaCy), a nadmiar się nie zmienił: 3 i 8.
Koszt: firma albo uwaga pod `klient` lub `osoba` bywa maskowana jako osoba. Samo `name` zostaje jawne, bo pomiar pokazał nadmiar nie do przyjęcia (**A426**, decyzja właściciela).

## 1. Odtworzenie

| Kryterium | `main` | Przed | Po |
|---|---|---|---|
| Nowe testy, pierwszych 105 | **54 czerwone** | **47 czerwonych** | 105 zielonych |
| Przykłady z A417 i A418 | jawne | jawne | maskowane |

Pozostałe z tych 105 to kontrprzykłady, które mają przechodzić zawsze.
„o numerze kartoteki PC-20817” to była usterka, nie brak reguły: za numer brano słowo „kartoteki”, odrzucano je, a etykieta była już zużyta. Wartość musi teraz mieć cyfrę.

## 2. Pomiar wzorców

Próg: zero nowych nadmiarowych masek na dotychczasowych zbiorach i na agencie. Każdy wiersz to jeden wzorzec włączony osobno, same reguły.
„Trafienia” to nowe zamaskowane wartości: `bare` z 28, `people` z 23, ślepa próba z 207. „Nadmiar” to `bare_plain` i `people_plain`.
Punkt odniesienia ma już poprawki samych etykiet („(nasz:”, „7 041 883 26”, „kartoteki”): `bare` 3 -> 10, ślepa próba 138 -> 142, nadmiar 0.

| Wzorzec | Trafienia `bare` / `people` / ślepa | Nadmiar | Decyzja |
|---|---|---|---|
| „klient” i numer z kreską, z literami albo 7-9 cyfr | +5 / 0 / +3 | 0 | **przyjęty** |
| „klient” i każdy numer | +5 / 0 / +3 | **8** | odrzucony |
| „polisa” i numer z części | +1 / 0 / +1 | 0 | **przyjęty** |
| „polisa” i każdy numer | +1 / 0 / +1 | **3** | odrzucony |
| `Nr karty`, 5-11 cyfr | +3 / 0 / +2 | 0 | **przyjęty** |
| `id` w `kunde`, `mitarbeiter` | +3 / 0 / +1 | 0 | **przyjęty** |
| każde `id` (z R72, `objects_plain`) | - | **34** | odrzucony w R72 |
| pole `klient`: numer z kształtem albo 7 cyfr | +3 / 0 / 0 | 0 | **przyjęty** |
| pole `klient`: każdy numer od 5 cyfr | +3 / 0 / 0 | **1** | odrzucony |
| pole `umowa`, `polisa`: numer z kształtem | +3 / 0 / 0 | 0 | **przyjęty** |
| pole `umowa`, `polisa`: każdy numer | +3 / 0 / 0 | **3** | odrzucony |
| `osoba`, `uczeń` przy nazwisku | 0 / +5 / +1 | 0 (bez filtra słów 3) | **przyjęty** |
| `pracownik`, `employee` | 0 / +5 / +2 | 0 (bez filtra 3) | **przyjęty** |
| `klient`, `pacjent` | +3 / +3 / +1 | 0 (bez filtra 9) | **przyjęty** |
| `name` w obiekcie klienta | +3 / +3 / +2 | **1** (firma) | **przyjęty** |
| każde `name` | 0 / +3 / +6 | **7** (bez filtra **20**) | odrzucony, A426 |

- **Agent, `run_agent.py --ner`:** 7 nadmiarowych z 319 przy każdym wzorcu, także przy odrzuconych. Jego korpus nie ma takich pól, więc niczego nie rozstrzyga; stąd zbiory `*_plain`.
- **Filtr słów:** wartość ma dwa lub trzy wyrazy wielką literą i żadnego z list uwag, zawodów, działów, miast i programów.
- **Kto pisał przykłady:** autor reguł. To testy regresji, nie miara skuteczności. Ślepa próba też nią już nie jest, bo reguły powstały po jej przeczytaniu.
- **Ile kosztuje filtr na świeżej liście:** 62 wartości, które z nazwiskiem łączy tylko wielka litera, dobrane złośliwie i nieużyte do strojenia: **17 zamaskowanych** („Ekipa Montażowa”, „Wholesale Buyer”). Z 35 zmyślonych nazwisk jawne zostają 3 („Berenika Złota”). Nie dostrajałem pod te wyniki.

## 3. Jawne i nadmiarowe przed i po

| Zbiór | Zamaskowane przed -> po | Nadmiar przed -> po |
|---|---|---|
| Ślepa próba, reguły / spaCy (z 207) | 138 -> **154** / 160 -> **174** | 3 -> 3 / 8 -> 8 |
| `bare`, reguły / spaCy (z 28) | 3 -> **28** / 3 -> **28** | 0 -> 0 / 0 -> 0 |
| `bare_plain` | - | 0 -> 0 / 0 -> 0 |
| `people`, reguły / spaCy (z 23) | 7 -> **23** / 12 -> **23** | 0 -> 0 / 0 -> 0 |
| `people_plain` | - | 0 -> **1** / 1 -> **2** |
| `numbers_other`, reguły / spaCy (z 256) | 214 -> **216** / 228 -> **230** | 1 -> 1 / 23 -> 23 |
| `core`, `identifiers`, `plain` i 15 pozostałych zbiorów, `run_agent.py`, `proby_audytu.py`, `klucze_audytu.py` | identyczne co do bajtu | identyczne |

## 4. Co świadomie zostaje jawne

- „klient 88140”, „polisa 12000”, `{"klient": 88140}`: liczba, kwota i numer wiersza wyglądają tak samo.
- Jedno słowo pod `osoba` albo `klient`; nazwisko ze słowem z list, „Corwin Price”.
- Każde `name` poza obiektem klienta (A426).
- Ze ślepej próby nadal: numer polisy oddzielony od słowa „polisa” (S62), „nr klijenta” z literówką (S73), czeskie „číslo” (S77), „(MP/2022/0088)” po „miejsce postojowe” (S64), `client` w obiekcie (S99, decyzja z R72).

## 5. Mutacje

30 zepsutych warunków, po jednym w kopii: pierwsza wersja testów przepuściła 4, po uzupełnieniu złapane wszystkie 30.
Losowe: `mutanty_audytu.py DANE --seed 88 --only guards/_fields guards/_claims guards/_labelled guards/_tables polanon/turn`: przeżyło 72 z 270.
Dane pokrycia obejmują tylko lekkie testy wykrywania i tury, więc to górna granica, nieporównywalna z 08. W liniach tej rundy przeżyły 3 z 23: dwa nie zmieniają wyniku, trzeci (krótki numer pod `nr_umowy` w turze) ma już test i jest złapany.

## 6. Czas i pamięć

Same reguły, najlepszy z 3 procesów na przemian:

| Korpus | Przed, ms | Po, ms | Zmiana | Szczyt MB przed -> po |
|---|---|---|---|---|
| czat | 6,3 | 6,4 | +0,6% | 0,04 -> 0,04 |
| email | 24,4 | 24,8 | +1,6% | 0,11 -> 0,11 |
| umowa | 239,8 | 240,6 | +0,3% | 0,97 -> 0,97 |
| cv+zalacznik | 961 | 951 | -1,0% | 3,74 -> 3,74 |
| 500 PESEL | 63,0 | 63,2 | +0,3% | 0,62 -> 0,62 |
| 500 nazwisk | 65,6 | 67,8 | +3,2% | 0,78 -> 0,78 |
| 2000 nazwisk | 286 | 289 | +1,0% | 3,44 -> 3,55 |
| proza bez danych | 156,7 | 159,1 | +1,5% | 0,85 -> 0,85 |
| JSON, 500 zamówień | 148,6 | 149,4 | +0,5% | 0,56 -> 0,56 |
| **JSON, 500 klientów z `name`** | 223,9 | 272,5 | **+22%** | 0,84 -> 1,09 |
| **CSV, 500 wierszy z `osoba`** | 93,9 | 166,8 | **+78%** | 0,63 -> 0,81 |

Dwa ostatnie maskują po 500 osób, które wychodziły jawnie. Ta sama tabela pod `nazwisko` kosztuje 156 ms, więc płaci się za maskowanie. `progi_wydajnosci.py`: kod 0, 11 z 11; z `--ner` kod 0, 7 z 7.
Czas nowych reguł rośnie liniowo: `test_the_new_rules_read_in_linear_time`. Ze spaCy sprawdzono tylko te progi, bez porównania przed i po.

## 7. Commity

| Commit | Zmiana |
|---|---|
| `ad06de5` | A417 w zdaniu: `_labelled_numbers`, `_personal_numbers`, `_claims_and_papers` |
| `b3db0fe` | A417 i A418 w polach: `_fields`, `_tables`, `names_pl`, `recognizers_pl`, `turn` |
| `632c4d6` | zbiory `bare`, `bare_plain`, `people`, `people_plain` i ich progi |
| `57fbebf` | oba README, THREAT_MODEL, CHANGELOG |
| `6e5533a` | test z losowej mutacji |

## 8. Poprzeczka

`PO_KOLEI=1 bash docs/audyt/poprzeczka.sh .venv312 KATALOG` na `57fbebf`, tory po kolei, 9 min 37 s: **kod 0**.
Haki, `ruff check .`, `ruff format --check .`, `mypy polanon`; 8887 testów zielonych, 1 pominięty (brak `tesseract`), pokrycie 99% (12 053 instrukcje, 68 niepokrytych; po R61 też 68).
Skrypt uruchamia cały `pytest` z pokryciem w torach, więc osobnego przebiegu nie było. Później doszedł jeden test (`6e5533a`, uruchomiony osobno) i pliki w `docs/audyt`.

## 9. Otwarte

- **A426** (B): imię i nazwisko spoza list pod samym `name`. Decyzja właściciela, liczby w punkcie 2.
- A382 i A383 bez zmian. Nie sprawdzano: Pythona 3.11 i 3.13, prawdziwych danych.
