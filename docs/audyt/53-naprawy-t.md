# R53 - naprawy T: klucze klienta i umowy, adresy bez cyfr, „NINO”, numer powtórzony, koszt tabel

Stan na 26 grudnia 2026, gałąź `audyt/0.5.2`, Python 3.12.14, `pl_core_news_md`. „Przed” to `01fb2e4` (koniec R52), `main` to `014bdbc` (= v0.5.2).
Każdy stan mierzony w osobnym katalogu. Dane zmyślone, bez sieci. Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## 1. Wynik

| Pozycja | Kryterium odbioru | Przed | Po | Stan |
|---|---|---|---|---|
| **A228** (B) numer pod kluczem | `run.py --set keys`, 29 wartości | 1 | **29** | naprawione, `d7f53c6` |
| A228 nadmiar | `run.py --set keys_plain` | 2 | 2 | bez zmian |
| A229 (C) adres bez cyfr | testy `test_a229_*` | jawne | **maskowane** | naprawione, `420316f` |
| A230 (C) „NINO” | `run.py --set blind`, reguły / spaCy: nadmiar | 1 / 3 | **0 / 2** | naprawione, `30b8fb2` |
| A231 (C) numer powtórzony | zgodność z README i `leaked_tokens` | - | - | świadomie zostawione, `ad31612` |
| A159 (C) koszt tabel | CSV, 3000 wierszy, `anonymize_sync` | 461 ms (`main` 483) | 470 ms | zamknięte, próg w `3572bb0` |
| **A352** (B, nowe) | „NINO number: QQ 12 34 56 C” | jawne | **maskowane** | naprawione, `30b8fb2` |
| **A353** (B, nowe) | `{"address": "Lipowa 5"}` | jawne | **maskowane** | naprawione, `d7f53c6` |

**Cel „żadnej otwartej pozycji A/B” nie jest spełniony.** Otwartych A nie ma, ale poza zakresem tej rundy zostają cztery B: A236, A255, A260 i A287.

## 2. Odtworzenie na `main` i na gałęzi

| Tekst | `main` | Przed | Po |
|---|---|---|---|
| `{"customer_id": 88120034}` | jawne | jawne | `<NR_KLIENTA_1>` |
| `"contract_number": "NL/4417/26"` | jawne | jawne | `<NR_UMOWY_1>` |
| „Rose Cottage, Mill Lane, Ashford, TN23 1AB” | tylko kod | całość (R48) | całość |
| „One Market Plaza, Suite 300” | jawne | jawne | `<ADRES_1>` |
| „NINO QQ 65 43 21 B” | `<OSOBA_1>`, numer jawny | `<OSOBA_1> <NR_PODATKOWY_1>` | `NINO <NR_PODATKOWY_1>` |
| „Umowa nr 12/2024. Raport 12/2024.” | nic nie maskuje | dwa razy `<NR_UMOWY_1>` | bez zmian |
| `{"address": "Lipowa 5"}` | jawne | jawne | `<ADRES_1>` |

`tests/test_detection_r53.py` na `main`: **41 z 63 czerwonych**, z tego 3 dlatego, że `main` nie ma badanych modułów; na gałęzi wszystkie zielone. Reszta to kontrprzykłady, zielone po obu stronach.

## 3. A228 - najpierw pomiar

`run_agent.py` niczego tu nie rozstrzyga: w jego korpusie nie ma ani jednego takiego klucza `[policzone]`. Dlatego powstały dwa pliki, spisane przed zmianą reguł:
`keys/klucze.txt` (29 numerów w JSON-ie, kodzie, SQL, CSV) i `keys/klucze_techniczne.txt` (37 wierszy, m.in. `"request_id": 88120034`, `client_id` z OAuth, UUID, `CREATE TABLE`).

| Wariant | `keys` | `keys_plain`, nadmiar | Tura (`klucze_audytu.py`): jawne z 16 | Tura: zbędne maski |
|---|---|---|---|---|
| przed | 1 z 29 | 2 | 16 | 0 |
| każdy klucz `*_id` osoby lub umowy | 29 | **8** | 0 | **5** |
| **wybrany** | **29** | 2 | 0 | 0 |

- Dwie stałe zbędne maski to `"order_id": 600700800`: dziewięć cyfr jak telefon (A22).
- **Jawne zostają** `client_id` (najczęściej aplikacja OAuth), `member_id`, `user_id`, `account_id`, `policy_id`, `lease_id`, liczby do czterech cyfr, UUID i `cus_Nffr...`. Kto trzyma klientów pod `client_id`, potrzebuje denylisty albo własnego strażnika. Granicę opisuje `THREAT_MODEL.md`.
- **Koszt dla agenta:** liczba wraca z tury jako tekst, `"88120034"`, w 7 z 16 wartości. Tak samo działają już `pesel` i `nr_klienta`; narzędzie ze ścisłym schematem `integer` może ją odrzucić. Wartość jest zawsze ta sama.
- W SQL liczba kończy się teraz przed `AND`, `OR`, `ORDER`, `GROUP`, `LIMIT`. Dotyczy to tylko cyfr, żeby nie uciąć hasła ze słowem „AND”; pilnuje tego test.

## 4. Pozostałe pozycje

- **A229.** Numer słownie wymaga lokalu, miasta albo kodu za ulicą, a dom z nazwą słowa „Cottage”, „House”, „Farm” i podobnych. „One Drive, Room 5” i „Opera House, Second Floor” zostają. Znany nadmiar: „The Farm, Animal Lane” `[odtworzone]`.
- **A230.** „NINO” jest nazwą numeru przed numerem o jego kształcie, przed „number” i po „her”, „podaj”. „Imię: NINO”, „NINO KOWALSKA” i „NINO: 601 234 567” to nadal osoba. Samotne „NINO” też zostaje maską, bo wątpliwość rozstrzygam na korzyść prywatności.
- **A231 zostaje.** Jawne „Raport 12/2024” obok `<NR_UMOWY_1>` zdradzałoby, co token ukrywa; `leaked_tokens` zgłasza taki tekst jako wyciek. Oba README i `CHANGELOG.md` mówią to teraz wprost. Samo „Raport 12/2024.”, bez umowy w tekście, jest czytelne.
- **A353 znalazł test, a nie zgłoszenie.** Sprawdza, czy każda z 99 nazw pól przechodzi pierwszy przesiew. Przesiew znał „adres”, a „address” nie; pole działało tylko obok innego, np. `city`.

## 5. Wykrywanie przed i po

| Pomiar | Przed | Po |
|---|---|---|
| `run.py` / `--ner`, 190 wartości | 182, 0 nadmiarowych / 189, 6 | identyczne pliki |
| `run_agent.py`, `--ner` | wzór | identyczne pliki |
| `--set identifiers`, `plain`, `documents*`, `numbers*`, reguły i spaCy | wzór | identyczne pliki |
| `--set blind`, reguły / spaCy | 55 z 56, nadmiar 1 / 56 z 56, nadmiar 3 | 55, **0** / 56, **2** |
| `proby`, `komorki`, reguły i spaCy | wzór | identyczne pliki |
| `niezmienniki proby`, `formy`; `bramka pola`, `ksztalty`; `prywatnosc komunikaty`, `raport`, `polityka` | wzór | identyczne pliki |
| `niezmienniki losowe 53` | bez wyjątku | bez wyjątku |
| `weryfikacja2`-`weryfikacja8`, inne niż ok | 2, 0, 9, 39, 25, 20, 7 | te same liczby |

**Szeroka próba:** 23 809 napisów z testów, kodu i dokumentacji, same reguły. Doszło 5 zakresów, zniknął 1 („NINO”); wszystkie zgodnie z zamiarem.

## 6. A159, czas i pamięć

R45 zostawiła A159, bo wspólny odczyt tabel wymagał zmiany interfejsu strażników. `read_once` z R47 zrobiło to bez niej. Ten sam CSV (75 520 znaków, 3000 wierszy):

| Kod | `anonymize_sync` | Czytanie tabel, w krotnościach pracy wzorcowej |
|---|---|---|
| po R18 | 909 ms | 5,49 |
| przed R29 | nie mierzono | 5,64 |
| `main` (tabel nie czyta) | 483 ms | - |
| przed tą rundą | 461 ms | - |
| **teraz** | 470 ms | **1,10** |

- **Próg:** `progi_wydajnosci.py` ma dwie nowe pozycje, „tabela CSV” i „czytanie tabel” (próg 1,61). Kod z R18, sprzed R29 i z usuniętą pamięcią komórek (4,21) przekracza go; dzisiejszy nie. Całe `progi_wydajnosci.py`: kod 0.
- Sam CSV z `customer_id` trwa 404 zamiast 230 ms, bo 3000 numerów jest teraz maskowanych.

| Korpus, same reguły | Przed | Po |
|---|---|---|
| czat / e-mail | 8 / 27 ms | 8 / 27 ms |
| umowa (najlepszy z 12, trzy serie na przemian) | 246-248 ms | 249-250 ms |
| cv+zalacznik | 969 ms | 1000 ms |
| 500 PESEL | 73 ms | 75 ms |
| 500 / 2000 nazwisk | 203 / 867 ms | 203 / 859 ms |
| proza bez danych (inny tekst niż w R09) | 192 ms | **161 ms** |

Nowe reguły kosztują ok. 1% na umowie, reszta różnic mieści się w szumie. Proza przyspieszyła, bo przesiew nazw pól czyta różne słowa tekstu zamiast całości. Szczyt pamięci identyczny. Czasu ze spaCy nie mierzono.

## 7. Mutacje

Piętnaście ręcznych usterek w nowych warunkach, każda w osobnej kopii: 14 złapanych od razu. Przeżyła jedna, numer słownie w wierszu nad kodem pocztowym; po dopisaniu przypadku też jest łapana. Próba kontrolna bez usterki: zielona.

`mutanty_audytu.py` na pięciu zmienionych plikach (ziarno 53, 143 mutanty): przeżyło 35 (24%). **Tej liczby nie wolno porównywać z 13-17% z `08-jakosc.md`:** próba była celowana, a dla czasu pominąłem testy bramki, dokumentów, wydajności, modelu i wariantów audytu, które wykonują te same linie.
W liniach dopisanych w tej rundzie przeżył jeden (`_foreign_addresses.py:382`), sprawdzenie słowa przed wzorcem: zmienia czas, a nie wynik. Pozostałe 34 są starsze i dotyczą głównie odczytu plików w turze oraz komórek tabel; to ta sama luka co A287.

## 8. Poprzeczka

`bash docs/audyt/poprzeczka.sh .venv312` na kodzie `ad31612`: **kod 0** `[policzone]`.

| Krok | Wynik |
|---|---|
| pre-commit, `ruff check .`, `ruff format --check .`, `mypy polanon` | kod 0 |
| `pytest`, 6 torów | 8136 zaliczonych, 1 pominięty (brak `tesseract`) |
| Pokrycie | 99% (11 506 instrukcji, 116 niepokrytych; po R52 11 460 i 116) |

## 9. Otwarte i niesprawdzone

- **B spoza zakresu:** A236, A255, A260, A287.
- **A354 (C, nowe):** `progi_wydajnosci.py` i `wydajnosc_audytu.py` wstawiają własny katalog przed `PYTHONPATH`. Złapało mnie to w tej rundzie: trzy porównania mierzyły dwa razy ten sam kod i zostały odrzucone. Stary stan trzeba uruchamiać z jego katalogu.
- Zbiór `keys` napisał autor reguł, więc 29 z 29 to test regresji, a nie skuteczność na cudzych danych.
- **A355 (C, nowe):** `WHERE customer_id IN (88120034, 88120035)` bez cudzysłowów zostaje jawne; z cudzysłowami jest maskowane.
- Nie uruchomiono: CI na GitHubie, Pythona 3.11 i 3.13, FastPDN, Presidio, zbiorów zewnętrznych, `dokumenty_audytu.py` i `strumien_audytu.py`.
