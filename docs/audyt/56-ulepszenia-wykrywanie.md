# R56 - ulepszenia IV: jakość wykrywania, nowe zapisy danych i gold

Gałąź `audyt/0.5.2`, Python 3.12.14, spaCy 3.8, `pl_core_news_md`. „Przed” to `40e6a60`. Dane zmyślone, bez sieci.
Wszystkie liczby `[odtworzone]`, o ile nie zaznaczono inaczej. Testy: `tests/test_detection_r56.py`. Znaleziska A369-A376 w [ZNALEZISKA.md](ZNALEZISKA.md).

**Najkrócej:** na tekście obcego autora, którego reguły nie widziały, same reguły maskują 117 zamiast 92 ze 172 danych (68% wobec 53%), a ze spaCy 146 zamiast 121 (85% wobec 70%).
Nadmiar się nie zmienił. Żaden dotychczasowy zbiór nie spadł. Cena to 1-4% czasu reguł.

**Odstępstwo od zlecenia:** numery faktur i zamówień dalej zostają jawne. To wcześniejsza, opisana w README decyzja (R30), pilnowana przez gold, więc jej nie odwróciłem.
„Numer dokumentu firmowego” obejmuje tu umowy, aneksy, porozumienia i szkody. Resztę musi rozstrzygnąć właściciel: A369.

## 1. Wynik

Wartości zamaskowane w całości / częściowo / zakresy nadmiarowe. Powtórzenie: `.venv312/bin/python benchmarks/run.py --set ZBIÓR [--ner]`.

| Zbiór | Same reguły: przed | po | Ze spaCy: przed | po |
|---|---|---|---|---|
| `core`, `identifiers`, `blind`, `plain`, `documents`, `documents_plain`, `numbers`, `numbers_plain`, `keys`, `keys_plain` | wzór | identyczne pliki wyniku | wzór | identyczne |
| `documents_blind`, 257 wartości | 215 / 7 / 1 | **216** / 7 / 1 | 234 / 7 / 18 | **235** / 7 / 18 |
| `numbers_other`, 256 | 213 / 4 / 1 | **214** / 4 / 1 | 227 / 7 / 23 | **228** / 7 / 23 |
| `run_agent.py` | wzór | identyczny plik | wzór | identyczny |
| `proby_audytu.py` (nadmiar) | wzór | identyczny plik | wzór | identyczny |
| `klucze_audytu.py` | 16 z 16, 0 zbędnych | identyczny plik | - | - |
| **nowy** `papers`, 1 dokument, 98 wartości | 16 / 3 / 0 | **98 / 0 / 0** | 27 / 14 / 8 | **98 / 0 / 8** |
| **nowy** `papers_blind`, 1 dokument, 172 | 92 / 1 / 1 | **134 / 0 / 1** | 121 / 14 / 16 | **162 / 1 / 16** |
| **nowy** `papers_plain`, 2 dokumenty bez danych | 0 nadmiarowych | 0 | 23 | 23 |

**Jak czytać te liczby.**

- Miarą skuteczności jest wynik *ślepy*: **117 i 146 ze 172**. `slepy_pisma.txt` napisał osobny model bez wglądu w kod, a ja otworzyłem go dopiero po zamrożeniu reguł.
- 134 i 162 powstały po przeczytaniu braków, więc zbiór jest już testem regresji.
- `papers` pisałem razem z regułami: 100% nic nie mówi o skuteczności.
- W zbiorze obcego autora zmieniłem kilka zmyślonych numerów, bo jeden był częścią drugiego, a skrypt tego nie przyjmuje. 15 numerów faktur i zamówień wyjąłem z gold zgodnie z zasadą powyżej. Oba wyniki, przed i po, liczone są na tej samej wersji.

## 2. Co doszło

Nowych typów encji nie ma: każda z tych danych miała już swój token, brakowało zapisów.

| Dane | Przykład zapisu, który wychodził jawnie | Typ | Gdzie |
|---|---|---|---|
| Numer szkody i roszczenia, też po angielsku, niemiecku, francusku i czesku | „Schadensnummer: ...”, „szkoda o numerze AK 41 70 0088” | `CUSTOMER_NUMBER` | `_claims_and_papers.py` |
| Legitymacje: studencka, służbowa, prasowa, doktorancka | „leg. stud. nr ...” | `DOCUMENT_NUMBER` | tamże |
| PWZ lekarza, pielęgniarki, farmaceuty; GMC, NMC, LANR | „nr prawa wyk. zawodu 7120045” | `DOCUMENT_NUMBER` | tamże |
| Prawo jazdy w grupach, na liście, zagraniczne | drugi i dalsze numery w „Prawa jazdy pracowników: ...” | `DRIVING_LICENCE` | tamże |
| Księga wieczysta: spacje, myślniki, dawny numer, Grundbuch | „KA1K 00009081 6” | `LAND_REGISTER` | tamże |
| Tablice polskie bez etykiety przy samochodzie, na listach, zagraniczne | „pojazdu WGM 7K41” | `PLATE` | `_plates.py` |
| Ulica z numerem słownie, bez numeru, dom z nazwą | „Dorfstraße, 17291 Prenzlau”, „Via dei Tigli s.n.c.” | adres, kod, miejscowość | `_streets_without_a_number.py` |
| Umowa po dacie, `UM-2026-0417`, porozumienie, Vertrag, contrat | „umowa z dnia 3 maja 2026 r. nr ...” | `CONTRACT_NUMBER` | `_labelled_numbers.py`, `_personal_numbers.py` |
| Firma bez formy prawnej przy REGON-ie albo KRS, nie tylko przy NIP-ie | „Podatnik: ..., REGON ...” | `ORG` | `company_pl.py` |
| Te same dane pod kluczem, w tekście i w turze agenta | `nr_szkody`, `nr_pwz`, `kennzeichen` | jak wyżej | `_fields.py`, `turn.py` |

Domknięte przy okazji: pięć z sześciu pozycji A361 („ONE MARKET PLAZA, SUITE 300”, „The Old Rectory”, „Gutshof Lindenau”, „Résidence Les Lilas”, „Leśniczówka Dębina”); zostaje „NINO KOWALSKI”.

## 3. Kryteria odbioru

| Zmiana | Kryterium | Wynik |
|---|---|---|
| Każdy nowy zapis | testy `test_a_claim_...`, `test_a_licence_...`, `test_a_plate_...` i dalsze; ten sam zapis na starym kodzie wychodzi jawnie (tabela 1, `papers`) | zielone |
| Progi w CI | `test_benchmark.py`: `papers` 98 z 98 i 0 zbędnych, `papers_blind` co najmniej 134, `papers_plain` 0 zbędnych | zielone |
| Kontrprzykłady | wersje, `request_id`, kody błędów, faktury i zamówienia w `pisma_niczyje.txt` i `slepy_pisma_nic.txt` | 0 zbędnych |
| Reguły uruchamiane tylko tam, gdzie mogą coś znaleźć, niczego nie gubią | test przechodzi drzewo wzorca albo losuje pasujące teksty | zielone; po drodze wykrył pięć błędnych bramek, czyli pięć przecieków przed commitem |
| Czas liniowy | `test_the_rules_are_read_in_linear_time` | zielone |

**Szeroka próba:** 30 475 napisów z testów, kodu i dokumentacji, stary kod wobec nowego, same reguły. Zmieniło się 11, wszystkie zgodnie z zamiarem.

## 4. Nowy nadmiar

Z zapisów szukanych na siłę zostały dwa: „auto TAK 12345” i „Water Mill, Oak Road”. Nie ma ich w gold, żeby zbiór kontrprzykładów nie udawał czystszego, niż jest; opisuje je A373.
„Tablica AB 1234 elementów” i „Rejestracja konta: kod 4417” były maskowane już przed rundą.

## 5. Czas i pamięć

Same reguły, najlepszy z 5 procesów na przemian, ms:

| Korpus | Przed | Po | Zmiana |
|---|---|---|---|
| czat | 6,70 | 6,94 | +3,6% |
| email | 25,14 | 25,84 | +2,8% |
| umowa | 239,0 | 244,8 | +2,4% |
| 500 PESEL | 70,6 | 73,0 | +3,4% |
| 500 nazwisk | 169,8 | 172,1 | +1,4% |
| proza bez danych | 152,7 | 156,1 | +2,2% |

- **To jest pogorszenie, nie szum.** Czat kosztuje 0,24 ms więcej, 50 KB umowy ok. 6 ms. Uzasadnienie: na ślepej próbie 25 danych na 172 mniej wychodzi do modelu.
- Pierwsza wersja kosztowała 10-22%. Pomogło szukanie najpierw kotwicy (kod pocztowy, liczebnik, słowo „tablica”), a wzorca tylko wokół niej.
- Ze spaCy: czat 27,6 -> 27,9 ms (+1%), e-mail 94,7 -> 95,4 ms (+1%), umowa 900 -> 918 ms (+2%), najlepszy z 4 procesów na przemian.
- `progi_wydajnosci.py`: kod 0, wszystkie 11 pozycji w progu.
- Szczyt `tracemalloc` identyczny z dokładnością do 0,1 MB na wszystkich 8 korpusach (umowa 1,4 MB, 2000 nazwisk 12,8 MB). `import polanon`: ok. 332 ms przed i po.

## 6. Otwarte

Z 38 wartości, które reguły gubią w `papers_blind`, 21 to osoby, a 10 miejscowości w zdaniach: to praca modelu językowego. Ze spaCy zostaje 9 i jedna częściowa.

- **A369:** faktury, zamówienia i inne numery dokumentów firmy jawne z zasady. Decyzja właściciela; proponuję osobny typ, domyślnie wyłączony.
- **A370:** tablica małymi literami („passat dw0417z”), numery w nawiasach po nazwiskach („Legitymacje wydano: ... (0318/UJ/24)”), „legitka: s 90417”.
- **A371:** numery za krótkie albo bez kontekstu: „KW 45678” (tak samo wygląda dowód „kasa wyda”), „legitymacja nr 4417”, koncesja i wpis do CEIDG.
- **A372:** adresy słowne bez „ul.” i bez kodu: „na lipowej dwanaście”, „twenty-two Hollowbrook Road”, „Am Alten Leuchtturm, Husum”, „pod numerem dwunastym”, miasto w „ul. Lipowa dwanaście, w Sejnach”, „2000 Antwerpen”.
- **A373:** nowy nadmiar z części 4.
- **A374:** firma po „Kontrahent:” bez żadnego numeru obok.
- **A375:** czeski numer faktury „250100417” maskowany jako REGON, bo suma kontrolna przypadkiem się zgadza.

Nie sprawdziłem: Pythona 3.11 i 3.13, zbiorów zewnętrznych, mutantów z R08.

## 7. Poprzeczka

`bash docs/audyt/poprzeczka.sh .venv312` na końcowym kodzie: **kod 0** `[policzone]`. Haki, `ruff check .`, `ruff format --check .`, `mypy polanon`;
8339 testów zielonych, 1 pominięty (brak `tesseract`), pokrycie 99% (11 778 instrukcji, 118 niepokrytych).
