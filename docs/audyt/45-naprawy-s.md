# R45 - naprawy partii S: małe otwarte pozycje C w rdzeniu, dokumentach i CLI

Gałąź `audyt/0.5.2`, Python 3.12, `pl_core_news_md`. „Przed” to `06e8041`, „po” to `61344d4`, `main` to `014bdbc` (= v0.5.2); każdy w osobnym worktree.
Dane zmyślone, bez sieci w testach. Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## 1. Wynik

| Pozycja | Teraz | Commit |
|---|---|---|
| A215 nazwisko w SQL, w sąsiednich `<div>`, w ozdobionej komórce | naprawione (`COPY` już w R42) | `4da1719` |
| A217 PESEL złożony przez funkcje formuły | naprawione dla 8 funkcji na stałych; `MID`, `REPLACE`, `REPT` nie | `71b1cfd` |
| A201 dowód, IBAN i nazwisko sklejone na granicy litery | naprawione, reszta w A307 | `71b1cfd` |
| A199 PESEL bez zera jako liczba | naprawione dla urodzonych w latach 2000-2009, jak w tekście | `319833d` |
| A36 złe typy argumentów | naprawione | `319833d` |
| A214 KRS bez zer, login, telefon z ukośnikami | naprawione, KRS tylko po etykiecie | `f6bfef1` |
| A63 powtórzony klucz, `bytes`, zbiory, `name` | naprawione | `f6bfef1` |
| A05 logger `pypdf` | naprawione | `7e80220` |
| A07 `lxml` w extra `docs` | naprawione | `7e80220` |
| A06 zapis `--mapping` i `--report` | naprawione | `cd54fff` |
| A159 koszt czytania tabel | **świadomie zostawione**, patrz część 5 | - |

Nowe, wszystkie C i otwarte: A304-A307.

## 2. Kryteria odbioru

| Pozycja | Próba | Przed | Po |
|---|---|---|---|
| A05 | `logging.getLogger("pypdf").level` po `extract_text` pliku PDF | 40 | 0, jak przed czytaniem |
| A06 | zapis przerwany w połowie na istniejącym `m.json` | plik zniszczony | poprzednie mapowanie całe |
| A07 | `importlib.metadata.requires` w czystej instalacji `polanon[docs]` | brak `lxml` | `lxml>=5.0; extra == "docs"`, `import lxml` działa |
| A199 | `mask_data({"osoba": 2270803624})` | bez zmian | `<PESEL_1>` |
| A36 | `mapping` z liczbą lub `None`, `known=[None]` | `AttributeError` z głębi | `TypeError` z nazwą argumentu |
| A63, A214 | `strumien_audytu.py przecieki`, `tests/test_leaks_r45.py` | wartość niezgłoszona | token zgłoszony |

## 3. Pomiar wykrywania

| Pomiar | Przed | Po |
|---|---|---|
| `run.py` | wyjście wzorcowe | identycznie |
| `run.py --ner` | 189 ze 190, 6 nadmiarowych | identycznie |
| `run_agent.py`, `--ner` | wyjście wzorcowe | identycznie |
| `proby`, `--bez-ner`; `komorki`, `--ner`; `niezmienniki formy` | wyjście wzorcowe | identycznie |
| `weryfikacja2`, `3`, `5`, `6` | JAWNE 2 / 0 / 30 / 22 | identycznie poza ścieżką kodu |
| `weryfikacja4` | JAWNE 15, BŁĄD 5, ok 231 | **JAWNE 7, BŁĄD 2, ok 242** |
| `bramka ksztalty`, `pola`, `strumien`, `bledy`; `prywatnosc komunikaty`, `raport`, `polityka` | wyjście wzorcowe | identycznie |
| `niezmienniki proby` | A36: `AttributeError` | A36: `TypeError` |
| `strumien przecieki` | powtórzony klucz, `bytes`, zbiór i `name` niezgłoszone | zgłoszone |

Wszystko w tabeli powtórzyłem na końcowym kodzie (`61344d4`). `prywatnosc klucz` i `pseudonimy` mierzyłem wcześniej: różniły się tylko czasem.

W `weryfikacja4` zostają A184 („Lisów”), A158 (6 prób „Miasto Radom”), A186 i A191, spoza zakresu rundy.

**Nadmiar** na 16 440 zwykłych tekstach z dysku (1440 plików i 15 000 komunikatów `.mo`): 6653 zakresy przed i po; jedyna różnica to login `lapointe.xavier` maskowany teraz w całości. Zmierzone na końcowym kodzie.

**Fałszywe PESEL-e z A199:** 0,3% losowych liczb 10-cyfrowych, tyle samo co w regule dla tekstu. Pierwsza wersja dawała 0,64-0,68%. Czas uniksowy w sekundach z lat 2020-2033: 0 trafień na 200 tys.

## 4. Dowód testów

Czerwone / wszystkie testy w pliku:

| Plik | `main` | Przed | Po |
|---|---|---|---|
| `test_detection_r45.py` (A215) | 32 / 70 | 32 / 70 | 0 / 70 |
| `test_docs_formulas_r45.py` (A201, A217) | 48 / 59 | 46 / 59 | 0 / 59 |
| `test_leaks_r45.py` (A63, A214, A199) | 36 / 70 | 35 / 70 | 0 / 70 |
| `test_wrong_types_r45.py` (A36) | 105 / 111 | 94 / 111 | 0 / 111 |
| `test_docs_packages_r45.py` (A05, A07) | 8 / 9 | 8 / 9 | 0 / 9 |
| `test_private_file_r45.py` (A06) | 4 / 11 | 5 / 11 | 0 / 11 |

Zielone od początku to kontrprzykłady: teksty, które mają zostać, i zachowania, których poprawka nie może zepsuć.

**Mutacje nowych warunków: 56 z 57 zabitych.** W pierwszym przebiegu przeżyło 14; doszły testy, a jeden zbędny parametr zniknął. Ocalała jest równoważna: `names_a_field(self.label)` w `_markup.py`, bo tę samą etykietę odsiewa potem `kind_of`.

## 5. Decyzje i ryzyka

- **A159 zostaje.** `fields()` czytają osobno dwa strażniki. Wspólny wynik wymaga zmiany interfejsu strażnika albo trzymania w pamięci tekstów z danymi osobowymi, jak w A04. Koszt spadł już w R29 o 16-31%.
- **A215, sąsiednie elementy HTML** czyta tylko strażnik pól, nie strażnik sekretów. W pierwszej wersji czytały oba i podświetlony kod (`<span>password</span> <span>&gt;&gt;&gt;</span>`) dał 326 fałszywych trafień; są na to testy.
- **A199 to nowy nadmiar:** ok. 1 na 350 liczb 10-cyfrowych w wynikach narzędzi. Dlatego zmienił się `THREAT_MODEL.md`.
- **A36, zmiana zachowania:** lista par podana jako `mapping`, którą część wywołań przyjmowała przypadkiem, jest teraz odrzucana. `allowlist` jako lista nadal działa.
- **A06:** podmiana pliku nie działa dla urządzeń, plików innego właściciela lub tylko do odczytu ani tam, gdzie katalog nie pozwala na nowy plik. Wtedy zapis idzie w miejscu, jak dawniej, i przerwany nadal niszczy plik.
- **`.github/workflows/ci.yml`:** krok z najstarszymi pakietami dostał `lxml==5.0.0`, bo A07 deklaruje tę dolną granicę i bez tego nikt by jej nie sprawdzał.
- **A304:** znany KRS `0000123456` maskuje każdą liczbę 123456 w JSON. Zastane.
- **A305:** z python-docx 1.1.0 pada 5 testów A144, także przed rundą. Krok CI z najstarszymi pakietami powinien być przez to czerwony; samego CI nie widziałem `[z kodu]`.
- **A306, A307:** `"Jan\tIna Kowalska"` zostawia nazwisko, a `"Jan Wich"&"ura"` kawałek „ura”.

## 6. Czas i pamięć

Same reguły, wersje na przemian, dwa przebiegi:

| Korpus | Przed | Po |
|---|---|---|
| czat | 10 / 10 ms | 10 / 10 ms |
| e-mail | 37 / 37 ms | 39 / 39 ms |
| umowa | 371 / 352 ms | 368 / 363 ms |
| cv+zalacznik | 1468 / 1468 ms | 1470 / 1469 ms |
| 500 PESEL | 89 / 88 ms | 91 / 88 ms |
| 500 nazwisk | 225 / 224 ms | 227 / 225 ms |
| 2000 nazwisk | 950 / 950 ms | 957 / 955 ms |
| proza bez danych | 274 / 271 ms | 290 / 285 ms |

- E-mail i proza wyszły tu o ok. 5% wolniej, więc powtórzyłem je na końcowym kodzie, po trzy razy na przemian. E-mail: 38 / 40 / 39 ms przed, 39 / 38 / 39 po. Proza: 282 / 287 / 289 przed, 273 / 287 / 286 po. **To był szum.** Reszta tabeli jest sprzed ostatnich drobnych poprawek w tej rundzie.
- Tabele CSV, Markdown i z tabulatorami: 388-796 ms przed, 387-798 ms po, różnice do 2,5% w obie strony.
- `wydajnosc pamiec`, końcowy kod: szczyt, pozostałość i RSS identyczne we wszystkich korpusach (największy: 2000 nazwisk, 14,3 MB).

## 7. Poprzeczka

`bash docs/audyt/poprzeczka.sh` na `61344d4`, **kod 0**:

- pre-commit, `ruff check`, `ruff format --check` i `mypy polanon`: czyste;
- **7453 testy zielone**, 1 pominięty (brak tesseracta z polskimi danymi);
- pokrycie **99%** według skryptu: 11 005 instrukcji, 117 niepokrytych (po R44: 98%, 10 858 i 117).

## 8. Czego nie sprawdziłem

- `mutanty_audytu.py`: mutowałem tylko nowe warunki, więc procent z `08-jakosc.md` nie ma nowego odczytu.
- Czasu i pamięci ze spaCy, `niezmienniki losowe`, `wydajnosc ciagi` i `wzorce` na nowych wzorcach.
- CI na GitHubie, Pythona 3.11 i 3.13, Windows (podmiana pliku z A06 zachowuje się tam inaczej), `tesseract`, zbiorów zewnętrznych, prawdziwych dostawców.
- Formuł w prawdziwym Excelu: skoroszyty w testach pisze openpyxl.
