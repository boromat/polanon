# R46 - weryfikacja VIII (niezależna): naprawy z R41-R45

Stan na 26 grudnia 2026, gałąź `audyt/0.5.2`. „Przed R41” to `a844193`, „po R45” `e8720d5`, „teraz” `58d00ad`, `main` to `014bdbc` (= v0.5.2); każdy w osobnym worktree, wszystkie na dzisiejszych testach i skryptach.
Python 3.12, `pl_core_news_md`, dane zmyślone, bez sieci. Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## Wynik

- **Naprawy z R41-R45 działają.** Każda poprawka kodu ma testy czerwone na `main` (A298: na stanie sprzed R41) i zielone na gałęzi. Luki w testach (A105-A110) potwierdziły mutacje.
- **Nie były kompletne.** Z 273 nowych wariantów 39 dało po R45 inny wynik, niż zapisałem przed uruchomieniem (w tym jedna źle napisana próba, A07); teraz 19.
- **A308 (B), najważniejsze:** JSON w atrybucie HTML, `{&quot;nazwisko&quot;:&quot;Żółw&quot;,&quot;haslo&quot;:&quot;Zima2026!&quot;}`, wychodził jawnie razem z hasłem, także na `main`. Naprawione.
- **Gałąź miała trzy regresy, których nie zgłosiła żadna runda:** czas kwadratowy przy powtórzonych nagłówkach `COPY` (A315, z R42), odmowa zapisu pliku o długiej nazwie (A313, z R45) i zbędna maska „Wybierz” obok etykiety „Miasto” (A314, z R45). Naprawione.
- **Skrypt `wydajnosc wzorce` nie działał od R45** (A316), więc nowe wzorce były bez kontroli. Naprawiony i uruchomiony.
- Żadna pozycja wagi A nie jest otwarta. **Otwartych B jest nadal 5**: A228, A236, A255, A260 i A287.

Polecenie mówiło o numerach `A222+`; były już zajęte do A307, więc nowe zaczynają się od A308.

## 1. Każda naprawa

- **Testy:** czerwone na `main` z wszystkich testów z tym numerem; na gałęzi wszystkie są zielone. Pięć plików nie wczytuje się na `main`, bo sięga po nowe funkcje; tam brakujące nazwy zastąpiły atrapy, które kończą test porażką.
- **Warianty:** `benchmarks/weryfikacja7_audytu.py`, liczba „ok” na `main` / przed R41 / po R45 / teraz, z ilu.

| Znalezisko | Testy na `main` | Na gałęzi | Warianty | Przykład nowego wariantu | Wynik |
|---|---|---|---|---|---|
| A197 znaczniki, SQL, JSON | 45 z 93 | zielone | 2 / 2 / 11 / **11** z 11 | `<dane:Nazwisko xml:lang='pl'>Żółw`, `AS [miasto]` | trzyma |
| A198 hasło z jednego słowa | 50 z 78 | zielone | 2 / 2 / 6 / **6** z 6 | „Hasło startowe do systemu brzmi: …” | trzyma |
| A288 encje | 6 z 9 | zielone | 2 / 2 / 5 / **5** z 5 | PESEL z cyfrą `&#49;` | trzyma; znaki wokół wartości: A308 |
| A289 „następująco” | 2 z 3 | zielone | 1 / 2 / 2 / **2** z 2 | „Hasło brzmi tak: …” | trzyma |
| A293 `COPY` | 4 z 9 | zielone | 1 / 1 / 4 / **6** z 6 | `WITH (FORMAT csv)`, `\copy` | oba jawne: A309 |
| A294 odmiany A197 | 12 z 17 | zielone | 0 / 0 / 4 / **6** z 7 | `«<nazwisko>Żółw»`, `<cite id=…>` | jawne: A310; `CONVERT(...)`: A317 |
| A295 więcej encji | 14 z 17 | zielone | 1 / 1 / 6 / **11** z 11 | `&numsp;`, `&NonBreakingSpace;`, `&zwnj;` | jawne: A308 |
| A296 hasło przed myślnikiem | 3 z 7 | zielone | 1 / 1 / 3 / **4** z 4 | „Hasło do skanera brzmi: …” | jawne: A311 |
| A297 hasło w cudzysłowie | 82 z 102 | zielone | 0 / 1 / 5 / **6** z 6 | `”zimowy sen”` | w części jawne: A311 |
| A298 ciągi spacji | nie zachodzi | zielone | 27 / 21 / 27 / **27** z 27 | tabulatory, twarde spacje i puste wiersze po 9 etykietach | trzyma; przed R41 ponad 12 s, teraz 0,08 s |
| A213 imię będące słowem | 44 z 66 | zielone | 4 / 4 / 9 / **9** z 11 | „Maja Żółw-Lis”, `**Maja Żółw**` | „Maja M. Żółw” i „Kos, Róża”: A317 |
| A30 czas kwadratowy | 5 z 6 | zielone | 2 / 2 / 4 / **4** z 4 | nazwiska dwuczłonowe, odmiana, e-maile, firmy | trzyma |
| A19 cyrylica i greka | 4 z 9 | zielone | 6 / 6 / 10 / **10** z 10 | `РЕSEL:`, dowód z cyrylickimi literami | trzyma |
| A20 znaki jako bajty | 11 z 23 | zielone | 3 / 3 / 11 / **11** z 14 | `%2e`, `?tel=%2B48%20601…` | `%2540`, `=40`, `601+234+567`: A317 |
| A24 hasze | 2 z 10 | zielone | 5 / 5 / 6 / **6** z 6 | `ETag`, `index a..b`, UUID przed telefonem | trzyma |
| A25 zakresy, wersje | 15 z 27 | zielone | 6 / 6 / 8 / **9** z 10 | „20-300 kPa” | A314; „wersja oprogramowania 1.2.3.4”: A319 |
| A26 SKU, EAN | 4 z 10 | zielone | 3 / 3 / 6 / **6** z 7 | „GTIN: …”, „kod kreskowy …” | „SKU: ABC412345”: A319 |
| A27 eponimy, kraje | 13 z 27 | zielone | 4 / 4 / 11 / **12** z 12 | „Prawo Ohma”, „Tomasz Czech”, 8 zdań ze spaCy | „Pana Zamówienie”: A314 |
| A200 miasto w wierszu | 6 z 15 | zielone | 2 / 6 / 9 / **9** z 10 | „Miasto Bielsko-Biała”, tabulator, CRLF | trzyma; „- Miasto Karlino” zostaje celowo |
| A202 wspólny rok | 7 z 15 | zielone | 1 / 4 / 6 / **7** z 7 | „31 XII 1984 i 1 I 1985”, „ur. 12 III '85” | ostatni jawny: A312 |
| A216 data przed „urodzony” | 5 z 11 | zielone | 2 / 5 / 8 / **8** z 8 | „1985-03-12 urodzona została Anna” | trzyma |
| A302 pisownia hasła | 1 z 4 zachowania | zielone | 1 / 1 / 5 / **5** z 5 | druga tura, ostatnia kontrola | trzyma |
| A215 SQL, HTML, komórki | 32 z 70 | zielone | 2 / 9 / 15 / **18** z 20 | `(SELECT 7, 'Żółw')`, `~~Żółw~~` | jawne: A310; reszta: A317 |
| A201 sklejone w formule | 24 z 34 | zielone | 1 / 3 / 8 / **8** z 8 | `"ABC"&412345`, `TEXTJOIN` | trzyma |
| A217 funkcje w formule | 24 z 25 | zielone | 4 / 4 / 9 / **9** z 9 | `CHAR(64)` w e-mailu, `LOWER` | trzyma |
| A199 PESEL bez zera | 4 z 14 | zielone | 0 / 1 / 3 / **3** z 6 | lista w słowniku, krotka | `.0` w tekście JSON i klucz: A318 |
| A36 złe typy | 105 z 111 | zielone | 3 / 3 / 7 / **7** z 7 | tekst `None`, `Decimal`, krotka | trzyma |
| A63 ostatnia kontrola | 17 z 28 | zielone | 3 / 3 / 9 / **9** z 11 | powtórzony klucz w JSON-ie w JSON-ie, BOM | trzyma |
| A214 KRS, login, telefon | 15 z 28 | zielone | 2 / 7 / 12 / **13** z 16 | `KRS=123456`, `WICHROWSKI_JAN` | `KRS=`: A312; mieszane znaki w telefonie: A318 |
| A05 logger `pypdf` | 7 z 8 | zielone | 0 / 0 / 1 / **1** z 1 | zepsuty PDF przez `mask_file` | trzyma |
| A06 zapis mapowania | 4 z 11 | zielone | 4 / 3 / 3 / **4** z 4 | nazwa z 255 znaków | regres: A313 |
| A07 `lxml` | 1 z 1 | zielone | 0 / 0 / 1 / **1** z 1 | importy w całej bibliotece, nie tylko w `docs` | trzyma |

Cztery oczekiwania były błędne, a nie kod:

- **A07:** `torch` i `transformers` są opisane w `pyproject.toml` jako potrzebne tylko do jednorazowego eksportu. Próbę poprawiłem; tabela pokazuje wynik po zmianie.
- **A63** (`Decimal` i `dict.values()`): docstring `leaked_tokens` każe je najpierw zamienić.
- **A199** (`Decimal`): `mask_data` odmawia zamiast puścić wartość.
- **A200** (element listy): istniejący test pilnuje, żeby zostawał.

A302: cztery testy z tym numerem sprawdzają nową funkcję, więc niczego o `main` nie mówią. Zachowanie sprawdza `test_a20_a_password_comes_back_as_it_was_written`; na `main` czerwony jest jeden zapis z czterech.

### Pozycje bez wycieku: mutacje i opis

| Znalezisko | Co zepsute w kopii | Kto to łapie |
|---|---|---|
| A105 | `mapping or {}` na `mapping and {}` | `test_a105_a_second_docx_goes_on_with_the_mapping_of_the_first` |
| A106 | odwrócony warunek listy w `/v1/responses` | 3 testy bramki |
| A108 | `_formulas.py`: `len(run) > 1` na `> 2` | 12 testów |
| A109 | zadanie `arbiter` bez extra `arbiter` | `test_ci_runs_the_hooks_the_arbiter_and_every_week` |
| A110 | `pypi` nie czeka na `tests`; `ci.yml` bez `twine check` | po jednym teście |
| **A107** | odwrócony warunek w `ollama.py` i `remote.py` | `test_a108_a_judge_closes_its_own_client...`; pozycja była nadal oznaczona jako otwarta, a domknęła ją R43 |
| A03 | opis, nie kod | test 8 wątków; `niezmienniki watki --ner`: 0 różnic |

## 2. Pozycje tolerowane

| Pozycja | Próby | Stan | Uzasadnienie |
|---|---|---|---|
| A290 | 9 zapisów | nadal jawne, zgodnie z opisem | `ZNALEZISKA.md`, `THREAT_MODEL.md` |
| A291 | 4 zdania | nadal jawne, zgodnie z opisem | jw. |
| A159 | koszt tabel | czas wobec R45 bez zmian | `ZNALEZISKA.md`; to nie zagrożenie, więc nie ma go w modelu zagrożeń |

Do `THREAT_MODEL.md` dopisałem nowe zapisy z A317: `%2540`, `=40` i „+” zamiast spacji.

## 3. Nowe znaleziska

Testy: `tests/test_audit_variants_r46.py`. Na `main` czerwone 49, po R45 54, teraz żaden.

| ID | Waga | Co | Commit |
|---|---|---|---|
| **A308** | **B** | cudzysłowy, dwukropki, ukośniki i nawiasy jako encje (`&quot;`, `&#39;`, `&#x2F;`) lub bajty (`%22`) ukrywały etykietę, wartość i datę; do tego rzadsze nazwy spacji | `4ee9657` |
| A309 | B | wiersze `COPY` w CSV, z własnym separatorem i po `\copy` jawne | `4ee9657`, `58d00ad` |
| A310 | C | `«<nazwisko>`, `<cite id>`, `INSERT ... (SELECT ...)`, `~~Żółw~~` jawne | `4ee9657` |
| A311 | C | hasło w `”…”` ukryte w części; „do skanera”, „do domofonu” jawne | `4ee9657` |
| A312 | C | „ur. 12 III '85” jawne; `KRS=123456` niezgłaszane przez `leaked_tokens` | `4ee9657` |
| A313 | C | plik o nazwie z 246-255 bajtów: `--mapping` odmawia; regres z R45 | `4ee9657` |
| A314 | C | zbędne maski: „Wybierz” i „Szukaj” obok „Miasto” (regres z R45), „Pana Zamówienie”, „20-300 kPa” | `4ee9657` |
| **A315** | **B** | powtórzony nagłówek `COPY k (nazwisko) FROM stdin;`: 20 KB 0,89 s zamiast 0,10 s na `main`, wzrost kwadratowy; regres z R42 | `4ee9657`, `58d00ad` |
| A316 | C | `wydajnosc wzorce` przerywa na pierwszym wzorcu z `re.ASCII` | `58d00ad` |
| A317 | C | otwarte: rzadkie jawne zapisy z tabeli wyżej | - |
| A318 | C | otwarte: PESEL bez zera jako `2270803624.0` w tekście JSON i jako klucz; telefon `601-234/567` w ostatniej kontroli | - |
| A319 | C | otwarte, nadmiar: „wersja oprogramowania 1.2.3.4”, „SKU: ABC412345” | - |

- **Nadmiar poprawek:** 900 losowych plików HTML, JS, XML, MD, JSON i SQL z `/usr`, po 15 KB: 2271 masek przed, 2270 po. Dwie różnice, obie na lepsze.
- **Mutacje nowych warunków:** 8, z tego 6 zabitych. Dwie ocalałe wskazały zbędne warunki; usunięte w `58d00ad`.

## 4. Skrypty audytu

„Jawne” to przecieki, „nadmiar” zbędne maski.

| Skrypt | Przed R41 | Po R45 | Teraz |
|---|---|---|---|
| `proby --bez-ner`: jawne / w części / nadmiar | 5 / 2 / 17 | 0 / 1 / 3 | 0 / 1 / 3 |
| `proby` ze spaCy | 3 / 2 / 21 | 0 / 1 / 6 | 0 / 1 / 6 |
| `weryfikacja`, inne niż ok | 2 ze 183 | 2 | 2 |
| `weryfikacja2 lekkie` / `ciezkie` | 2 ze 146 / 0 z 7 | 2 / nie mierzono | 2 / 0 |
| `weryfikacja3` | 0 ze 139 | 0 | 0 |
| `weryfikacja4`: jawne / błąd, z 251 | 20 / 5 | 7 / 2 | 7 / 2 |
| `weryfikacja5`: jawne / nadmiar, ze 195 | 30 / 15 | 30 / 14 | 30 / 14 |
| `weryfikacja6`: jawne / nadmiar, bez A290 i A291 | 100 / 4 | 9 / 3 | 9 / 3 |
| `weryfikacja7` (nowy): jawne / nadmiar / błąd, z 273 | 123 / 17 / 17 | 31 / 5 / 2 | **16 / 2 / 1** |
| `komorki`, reguły i `--ner` | wzór | identyczne | identyczne |
| `niezmienniki proby`, `formy`, `watki` | wzór | A36 daje `TypeError` | jak po R45 |
| `niezmienniki losowe`, ziarno 46 | bez wyjątku | bez wyjątku | bez wyjątku, 5355 tekstów |
| `bramka ksztalty`, `pola`, `naglowki`, `sciezki`, `bledy`, `klucze`, `strumien` | wzór | identyczne | identyczne |
| `dokumenty docx`, `xlsx`, `pdf`, `struktura`, `ocr`, `rag`, `wrogie` | wzór | identyczne | identyczne poza czasem |
| `prywatnosc komunikaty`, `raport`, `polityka`, `klucz`, `pseudonimy` | wzór | identyczne poza czasem | identyczne poza czasem |

- `weryfikacja` pokazała po R45 raz trzecie odchylenie: próba A119/A120 z progiem czasu, na obciążonej maszynie.
- `bramka serwer` (1000 żądań, 0 błędnych), `dokumenty bomby` i `prywatnosc czas` porównałem z R45 albo z opisem: bez zmian poza czasem.
- Na końcowym commicie powtórzyłem 15 części, wynik ten sam. Pozostałe szły na `4ee9657`; `58d00ad` zmienia tylko czytanie `COPY` i skrypt.

## 5. Wykrywanie, czas, pamięć

| Pomiar | `main` | Po R45 | Teraz |
|---|---|---|---|
| `run.py` | 177 ze 190, 0 nadmiarowych | 182, 0 | identycznie |
| `run.py --ner` | 188, 6 | 189, 6 | identycznie |
| `run_agent.py --ner`, wycieki | 15 z 317 | 2 z 317 | identycznie |

Same reguły: dwie serie na przemian, nic innego obok, niższy wynik. Ze spaCy jedna seria.

| Korpus | `main` | Po R45 | Teraz | Wobec `main` |
|---|---|---|---|---|
| czat | 8 ms | 10 ms | 10 ms | ok. +20% |
| e-mail | 33 ms | 39 ms | 39 ms | **+18%** |
| umowa | 331 ms | 364 ms | 369 ms | +11% |
| cv+zalacznik | 1290 ms | 1424 ms | 1469 ms | +14% |
| 500 PESEL | 79 ms | 89 ms | 88 ms | +11% |
| 500 / 2000 nazwisk | 231 / 972 ms | 226 / 954 ms | 222 / 954 ms | -4 / -2% |
| proza bez danych | 270 ms | 271 ms | 291 ms | +8% (rozrzut) |
| JSON w atrybucie HTML, 47 KB | 295 ms | 326 ms | **211 ms** | -28% |
| `COPY`, 25 KB | 197 ms | 306 ms | 304 ms | +54% |
| ze spaCy: czat / e-mail / umowa | 28 / 97 / 965 ms | 31 / 109 / 1044 ms | 31 / 109 / 1044 ms | +11 / +12 / +8% |

- **Strata wobec `main` (A285) urosła:** po R42 e-mail kosztował +11%, umowa +8%. Umowa przekracza teraz 363 ms z [09-wydajnosc.md](09-wydajnosc.md) o ok. 2%.
- cv+zalacznik i proza wyszły wobec R45 o 1-3% i 1-7% wolniej, zależnie od serii. Nie rozstrzygnąłem, czy to szum; ze spaCy różnicy nie widać.
- Szczyt `tracemalloc` jest ten sam co po R45 we wszystkich korpusach (ze spaCy umowa 71,9 MB). Szczyt RSS ze spaCy 433 MB wobec 428 MB.
- `niezmienniki wzrost`: 2000 osób 1,58 s, wzrost liniowy. `wydajnosc ciagi` na świeżej liście wzorców: najwolniejszy `_PIN`, 0,40 s przy 8 KB.

## 6. Poprzeczka

`bash docs/audyt/poprzeczka.sh .venv312` na kodzie `58d00ad`, **kod 0**: haki, `ruff check .`, `ruff format --check .`, `mypy polanon`; **7530 testów zielonych**, 1 pominięty (brak `tesseract` z polskimi danymi), pokrycie **99%** (11 027 instrukcji, 117 niepokrytych).
Po tym przebiegu zmieniły się dokumenty i jedna próba w `weryfikacja7_audytu.py`; haki i testy, które czytają dokumenty, uruchomiono ponownie.

## 7. Czego nie sprawdziłem

- Pythona 3.11 i 3.13, Windows, CI na GitHubie, `tesseract`, FastPDN, zbiorów zewnętrznych, prawdziwych dostawców, Worda i Excela.
- `bramka pamiec`, `niezmienniki pamiec`, `koszt` i `koszt-1mb`; z `wydajnosc` części `etapy`, `profil`, `reguly`, `skala`, `rozmowa`, `prototypy`, `kawalek`, `reszta`, `bramka` i `import`.
- `mutanty_audytu.py`: mutowałem tylko wybrane warunki, więc A108 i A287 nie mają nowego odsetka.
- Prawdziwego zrzutu `pg_dump` i prawdziwej strony Inertia lub Livewire: próby są ułożone ręcznie.
- A305 (krok CI z najstarszymi pakietami) zostaje otwarte i nieuruchomione.
