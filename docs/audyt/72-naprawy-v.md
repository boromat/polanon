# R72 - naprawy V: numer klienta pod `id` i literówka w liście typów

Gałąź `audyt/0.5.2`, Python 3.12, spaCy z `pl_core_news_md`. „Przed” to `a00ff6b` (koniec R71). Dane zmyślone, bez sieci.
Wszystkie liczby `[odtworzone]`, o ile nie zaznaczono inaczej. Testy: `tests/test_detection_r72.py`, `test_types.py`, `test_haystack.py`, `test_benchmark.py`.

**Najkrócej:** A360 i A236 są zamknięte. Próg ustalony przed zmianą reguł, zero nowych nadmiarowych masek, jest dotrzymany.
Zostaje koszt, którego żadna reguła nie usunie: numer, który baza nadała wierszowi klienta, wygląda tak samo jak numer klienta i od pięciu cyfr też jest maskowany.

## 1. Odtworzenie

| Dane | `main` | Przed | Po |
|---|---|---|---|
| `{"customer": {"id": 88120034}}`, tekst i tura | jawne | jawne | `<NR_KLIENTA_1>` |
| `{"order_id": 88120034}`, `{"customer": {"id": 1}}`, UUID | jawne | jawne | jawne |
| `enabled_entities("pesel, emial, IBAN")` | `{IBAN}`, cisza | `{PESEL, IBAN}`, cisza | `{PESEL, IBAN}` i ostrzeżenie „name 2 of 3 ... Did you mean EMAIL?” |

| Kryterium odbioru | `main` | Przed | Po |
|---|---|---|---|
| Nowe testy, `-k "a360 or a236"` (pierwszych 70) | **47 czerwonych** | **46 czerwonych** | 70 zielonych |
| `weryfikacja9`, inne niż ok ze 114 | - | 3 | **1** (A361, „NINO KOWALSKI”) |

12 z tych czerwonych to test czasu nowej funkcji, której starszy kod nie ma: pada z braku funkcji, a nie z powodu przecieku. Po tym przebiegu doszło jeszcze 5 testów, z mutacji.

## 2. A360 - pomiar

`run_agent.py` niczego nie rozstrzyga, jak przy A228: w jego korpusie nie ma obiektu klienta, a identyfikatory są szesnastkowe. Nawet reguła „każde `id`” nic w nim nie zmienia.
Dlatego przed regułą powstał zbiór `objects` (20 numerów: JSON, kod, JSON w JSON-ie) i `objects_plain` (32 wiersze: zamówienia, użytkownicy, UUID, `cus_...`, schemat, obiekty wewnątrz obiektu klienta).

| Wariant | `objects`, z 20 | `objects_plain`, nadmiar | `keys_plain`, nadmiar | Tura: zbędne maski w `objects_plain` | Agent `--ner`, nadmiar |
|---|---|---|---|---|---|
| przed | 0 | 0 | 2 | 0 | 7 |
| każde `id` | 20 | **34** | 3 | **34** | 7 |
| także `client`, `user`, `member`, `account` | 20 | **4** | 2 | **4** | 7 |
| **wybrany: `id` w obiekcie klienta** | **20** | **0** | 2 | **0** | 7 |

- **Kto jest klientem:** `customer`, `patient`, `subscriber`, `student`, `employee`, `klient`, `pacjent`, `abonent`, `pracownik`, z liczbą mnogą i żeńską, jako ostatnie słowo klucza (`billingCustomer`). To te same osoby, których `*_id` maskuje A228.
- **Zostaje jawne:** `id` obiektu wewnątrz klienta (adres, zamówienia), `zamowienie_klienta`, liczby do czterech cyfr, UUID, `cus_...`, ObjectId.
- **Koszt dla agenta:** narzędzie dostaje numer z powrotem jako tekst (w turze 11 z 15). `{"customer": {"id": 1048213}}` z bazy też jest maskowane, dokładnie jak `customer_id` od R53. Nie liczę tego jako nadmiaru, bo w danych nic tych dwóch przypadków nie różni.
  Kto tego nie chce, wyłącza `CUSTOMER_NUMBER` w `enabled`.

Próbki pisał autor reguły, więc to test regresji, a nie miara na obcych danych.

## 3. A236

Samo ostrzeżenie w logu `polanon.policy`; zwracany zbiór i `ValueError` dla listy bez żadnego typu są bez zmian. Nie uznaję tego za zmianę kontraktu.
Ostrzeżenie podaje miejsce na liście i najbliższy typ, **bez cytowania wpisu**: w pole ustawień ktoś mógł wkleić nazwisko. A274 (cytat w wyjątku) zostaje otwarte.

## 4. Commity

| Commit | Zmiana |
|---|---|
| `02aaf00` | A360: `_tables.ids_in_objects`, `_fields.names_a_customer`, tura |
| `4eb867b` | A360 w `meta` Haystacka |
| `cff6bef` | A236 |
| `2e55cff` | zbiory `objects`, `objects_plain`; `klucze_audytu.py` czyta także listy |
| `ceb1439` | oba README, THREAT_MODEL, EXTENSION_API, CHANGELOG |

## 5. Wykrywanie przed i po

- 17 dotychczasowych zbiorów `run.py` (w tym `core`, `identifiers`, `plain`), `run_agent.py` i `proby_audytu.py`, każde z modelem i bez: pliki wyników **identyczne co do bajtu**.
- `run_agent.py --ner`: 268 wartości, przecieków 2 z 317, nadmiar 7 z 319 tokenów, przed i po.
- `objects` / `objects_plain` ze spaCy: 20 z 20 / 0 nadmiarowych.

## 6. Mutacje

Celowane: 29 zepsutych warunków, po jednym w kopii. Pierwsza wersja testów przepuściła 5; po uzupełnieniu złapane wszystkie 29.

Losowe: `mutanty_audytu.py DANE --seed 72 --only guards/_tables guards/_fields polanon/turn polanon/policy`, przeżyło 42 ze 144. Dane pokrycia obejmowały tylko testy wykrywania, tury, typów i Haystacka, więc to górna granica, nieporównywalna z 08.
W nowych liniach przeżyły 2 z 11: warunek wstępny, który wpływa tylko na szybkość, i granica długości klucza (dokładnie 60 znaków).

## 7. Czas i pamięć

Same reguły, najlepszy z 3 procesów na przemian, ms:

| Korpus | Przed | Po | Zmiana |
|---|---|---|---|
| czat | 6,38 | 6,52 | +2,2% |
| email | 24,43 | 24,42 | 0,0% |
| umowa | 238,9 | 239,9 | +0,4% |
| cv+zalacznik | 942 | 994 | +5,5% |
| 500 PESEL | 63,5 | 63,7 | +0,4% |
| 500 nazwisk | 65,8 | 66,1 | +0,5% |
| 2000 nazwisk | 291,7 | 297,0 | +1,8% |
| proza bez danych | 155,5 | 157,2 | +1,1% |
| tabela CSV, 500 wierszy | 96,5 | 97,6 | +1,2% |
| **JSON, 500 klientów** | 111,4 | 142,7 | **+28%** |

- `cv+zalacznik`: w drugim pomiarze 951-996 ms przed i 956-975 po, a sam odczyt obiektów trwa 9-12 ms, czyli ok. 1%. Reszta różnicy to szum.
- JSON z klientami maskuje teraz 500 wartości więcej i kosztuje tyle co płaskie `customer_id` (140 i 144 ms). Sam odczyt to 5 ms.
- Szczyt `tracemalloc` bez zmian poza tym JSON-em (0,40 -> 0,64 MB, przez mapowanie). `progi_wydajnosci.py`: kod 0, 11 z 11.
- Czas odczytu rośnie liniowo także dla złośliwych ciągów nawiasów i cudzysłowów: `test_a360_objects_are_read_in_linear_time`.

## 8. Otwarte

- **A382** (C): numer klienta w YAML-u, XML-u, pod `"number"`, o poziom głębiej (`"data": {"id": ...}`), obok `"type": "customer"` i w nieznanym bloku przy `unknown_blocks="keep"`.
- **A383** (C): `{"contract": {"id": 55173306}}` jest jawne, choć `contract_id` nie.
- **Otwarte B:** w wykrywaniu żadnej znanej; w testach A287.
- Nie sprawdzano: Pythona 3.11 i 3.13, czasu ze spaCy, zbiorów zewnętrznych, zachowania na prawdziwych danych agenta.

## 9. Poprzeczka

`bash docs/audyt/poprzeczka.sh .venv312 KATALOG` z `TMPDIR` na dysku (w `/tmp` było 46 MB wolnego, A368), na `ceb1439`: **kod 0**.
Haki, `ruff check .`, `ruff format --check .`, `mypy polanon`; 8528 testów zielonych, 1 pominięty (brak `tesseract`), pokrycie 99% (11 879 instrukcji, 117 niepokrytych; po R71: 11 825 i 117). Później zmieniły się tylko pliki w `docs/audyt`.
