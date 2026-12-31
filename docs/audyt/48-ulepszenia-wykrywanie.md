# R48 - ulepszenia III: jakość wykrywania na benchmarks/

Gałąź `audyt/0.5.2`, Python 3.12.14, spaCy 3.8, `pl_core_news_md`. „Przed” to `0455be2`. Dane zmyślone, bez sieci.
Wszystkie liczby `[odtworzone]`, o ile nie zaznaczono inaczej. Znaleziska A323-A328 w [ZNALEZISKA.md](ZNALEZISKA.md).

**Nowych typów encji nie ma**: REGON, prawo jazdy, księga wieczysta, umowa i KRS miały już typy i większość zapisów (R30, R36).
Brakowało numerów pacjentów, zawodów, kart i liczników, numerów osobowych z innych krajów i adresów bez kodu pocztowego. Trafiają pod istniejące typy.

## 1. Wynik

Wartości zamaskowane w całości / częściowo / zakresy nadmiarowe. Powtórzenie: `.venv312/bin/python benchmarks/run.py --set ZBIÓR [--ner]`.

| Zbiór | Same reguły: przed | po | Ze spaCy: przed | po |
|---|---|---|---|---|
| `core`, `identifiers`, `blind`, `plain`, `documents`, `documents_blind`, `documents_plain` | wzór | identyczne pliki wyniku | wzór | identyczne |
| `run_agent.py` | wzór | identyczny plik | wzór | identyczny |
| `proby_audytu.py` (nadmiar) | wzór | identyczny plik | wzór | identyczny |
| **nowy** `numbers`: 2 dokumenty, 106 wartości | 34 / 3 / 0 | **106 / 0 / 0** | 41 / 6 / 10 | **106 / 0 / 10** |
| **nowy** `numbers_other`: 2 dokumenty, 256 | 150 / 12 / 1 | **213 / 4 / 1** | 168 / 17 / 22 | **227 / 7 / 23** |
| **nowy** `numbers_plain`: 2 dokumenty, bez danych | 3 nadmiarowe | 3 | 15 | 15 |

**Jak czytać te liczby.** Miarą skuteczności jest wynik *ślepy*: `numbers_other` napisał osobny model bez wglądu w kod, a ja otworzyłem go dopiero po zamrożeniu reguł
(commit `d28afd4`). Dał wtedy **175 z 256 bez modelu (68%, było 59%) i 189 ze spaCy (74%, było 66%)**. Wynik 213 powstał po przeczytaniu braków, więc zbiór jest już testem
regresji, a nie ślepą próbą. `numbers` pisałem razem z regułami: 100% nic nie mówi o skuteczności.

Jeden zakres nadmiarowy więcej ze spaCy (22 -> 23) nie ukrywa niczego nowego: model brał „P. IVA 07720460215” w całości za osobę, a teraz numer ma swój typ i z tego zakresu zostało samo „P. IVA”.

## 2. Co doszło

| Zmiana | Typ | Gdzie |
|---|---|---|
| E-recepta, skierowanie, EKUZ, Karta Dużej Rodziny, orzeczenie o niepełnosprawności, dyplom, uprawnienia, wpis na listę adwokatów i radców, IMEI | `DOCUMENT_NUMBER` | `_personal_numbers.py` |
| Świadczenie, emerytura, NKP, karta biblioteczna, lojalnościowa i miejska, odznaka, pracownik, licznik, PPE | `CUSTOMER_NUMBER` | tamże |
| „Umowa: ...”, „umowa o dzieło 4417/2026”, „oznaczona numerem”, „serii TRV-...” | `CONTRACT_NUMBER` | tamże |
| NHS, EIN, DNI/NIE/CIF, codice fiscale, P.IVA, NIR, BSN, personnummer, CPR, rodné číslo, AHV, SIN, PPS, rijksregister | `TAX_ID` | tamże |
| EORI, LEI, SIREN w grupach, RHB, RPWDL | `COMPANY_ID` | tamże |
| REGON w grupach i z oddziałem, KW bez ukośników, KRS po „numer rejestrowy”, prawo jazdy ze spacjami | bez zmian | tamże |
| Miejscowość bez kodu („27 Bellenden Road, Bristol”), dom z nazwą, „Straße des ...”, Postfach w grupach, „PLZ/Ort:” | adresy | `_foreign_addresses.py` |
| Klucze i kolumny `zip`, `plz`, `strasse`, `ort`, `ssn`, `nr_klienta`, `nr_umowy`, `nr_licznika`, także w turze agenta | jak wyżej | `_fields.py`, `turn.py` |

Własny strażnik użytkownika nie wymaga zmian. `customer_id` nadal zostaje jawne, bo narzędzia agenta często go potrzebują.

## 3. Nadmiar

- **Szeroka próba:** 30 543 napisy z testów, kodu i dokumentacji, stary kod wobec nowego, same reguły. Zmieniło się 14, wszystkie zgodnie z zamiarem; żaden zakres nie zniknął.
- Kontrprzykłady w gold: `niczyje.txt` (17 wierszy) i `obcy_nic.txt` (46). Np. „Karta miejska: 12000 osób”, „Umowa: 2024-2026”, „Świadectwo jakości nr 4417”, „Sin 30 = 0.5”. W `niczyje.txt` nie jest maskowane nic.
- Trzy zakresy w `obcy_nic.txt` („UK-50-116-3”, dwa razy „alle”) były też przed rundą.
- **Znany nowy nadmiar** z zapisów szukanych na siłę: „Szkolenie CPR 120100-1200” i „Prawo jazdy kosztuje 12345 67 8901” (A327).

## 4. Testy dowodowe

`tests/test_identifiers_r48.py` i trzy testy w `tests/test_benchmark.py`. Test bramek przechodzi drzewo wzorca i dowodzi, że każde trafienie zawiera słowo, od którego zależy uruchomienie reguły.
Znalazł w moich regułach cztery błędne bramki („EHIC”, „D.N.I.”, „c. f.”, „samordningsnr”), czyli cztery przecieki przed commitem.

## 5. Czas i pamięć

Same reguły, najlepszy z 3 procesów na przemian, ms:

| Korpus | Przed | Po | Zmiana |
|---|---|---|---|
| czat | 6,24 | 6,38 | +2,2% |
| email | 24,63 | 24,88 | +1,0% |
| umowa | 240,5 | 240,3 | -0,1% |
| cv+zalacznik | 956,5 | 947,3 | -1,0% |
| 500 PESEL | 61,0 | 61,6 | +1,1% |
| 500 / 2000 nazwisk | 67,8 / 296,8 | 68,9 / 300,4 | +1,5 / +1,2% |
| proza bez danych | 174,6 | 163,6 | -6,3% |

- Ze spaCy: czat +0,4%, e-mail -0,1%, umowa +2,2%, 500 nazwisk +0,5%.
- **Krótkie teksty są trochę wolniejsze.** Mediana z 8 procesów: czat +2,6%, e-mail +4,7% (+1,2 ms; pojedyncze procesy dają 24,9 albo 26,2 ms). To w części koszt 54 nowych reguł, a nie sam szum.
- Pierwsza wersja była wolniejsza o 1-12%. Pomogły: słowa bramek szukane w zbiorze różnych słów tekstu (`distinct_words`; test pokazuje, że to równoważne), dodatkowy kształt przy częstych słowach i `is_valid_iban` bez pętli (zgodne na 200 000 losowych numerów).
- Szczyt `tracemalloc`: do +0,01 MB. `import polanon`: 317 -> 319 ms (mediana), bo nowe wzorce kompilują się przy pierwszym użyciu.

## 6. Poprzeczka

`bash docs/audyt/poprzeczka.sh .venv312` na końcowym kodzie: **wyjście 0** `[policzone]`.

| Krok | Wynik |
|---|---|
| `ruff check`, `ruff format --check`, `mypy polanon`, pre-commit | kod 0 |
| `pytest` (6 torów) | 7794 zaliczone, 1 pominięty (brak `tesseract`) |
| Pokrycie | 99% (11 260 instrukcji, 117 niepokrytych) |

Pierwsze uruchomienie dało kod 1: trzem plikom gold brakowało końca linii (hook to poprawił). Drugie przerwał pełny `/tmp`; trzecie, z `TMPDIR` na innym dysku, przeszło. Po ostatniej zmianie w `turn.py` `run_agent.py` bez `--ner` i z nim daje pliki identyczne z tymi sprzed rundy.

## 7. Otwarte i niesprawdzone

- **A326:** co zostało w `numbers_other`: 39 wartości bez modelu, głównie nazwiska w obcych zdaniach, numer, którego etykieta stoi w innym zdaniu, daty urodzenia po włosku i IBAN z błędną sumą.
- **A327:** znany nadmiar z części 3. **A328:** kod wydania recepty (4 cyfry) zostaje jawny.
- Dwie z czterech wartości „częściowych” to oznaczenia razem z etykietą („HRB 904177”); gold obcego autora nie poprawiałem.
- Po przeczytaniu `numbers_other` nie zrobiłem drugiej ślepej próby, więc skuteczność obecnych reguł na nowych tekstach jest nieznana; pewne jest 68% i 74% sprzed poprawek.
- Nie uruchomiono: arbitra (FastPDN), Presidio, zbiorów zewnętrznych, mutantów, Pythona 3.11 i 3.13.
