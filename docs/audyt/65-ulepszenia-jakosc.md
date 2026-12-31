# R65 - ulepszenia V: jakość wykrywania i dane, których audyt nie widział

Gałąź `audyt/0.5.2`, Python 3.12.14, spaCy 3.8, `pl_core_news_md`. „Przed” to `1e140d8`. Dane zmyślone, bez sieci.
Liczby `[odtworzone]`, o ile nie zaznaczono inaczej. Testy: `tests/test_detection_r65.py`. Znaleziska A434-A442 w [ZNALEZISKA.md](ZNALEZISKA.md).

**Najkrócej:** na papierach firmowych obcego autora, których reguły nie widziały, same reguły maskują 270 zamiast 259 z 322 danych (84% wobec 80%), a ze spaCy 279 zamiast 271 (87% wobec 84%).
Po przeczytaniu braków jest to 322 z 322, ale ta liczba jest już tylko progiem regresji. Żaden stary zbiór nie spadł, dwa wzrosły. Cena to 1-8% czasu reguł.

## 1. Wynik

Wartości zamaskowane w całości / częściowo / zakresy nadmiarowe. Powtórzenie: `.venv312/bin/python benchmarks/run.py --set ZBIÓR [--ner]`.

| Zbiór | Same reguły: przed | po | Ze spaCy: przed | po |
|---|---|---|---|---|
| **nowy** `paperwork`, 196 wartości, mój | 63 / 8 / 0 | **196 / 0 / 0** | 89 / 16 / 20 | **196 / 0 / 21** |
| **nowy** `paperwork_blind`, 322, obcy autor, **wynik ślepy** | 259 / 12 / 12 | **270 / 10 / 12** | 271 / 21 / 44 | **279 / 18 / 45** |
| ten sam zbiór po przeczytaniu braków | 259 / 12 / 12 | 322 / 0 / 11 | 271 / 21 / 44 | 322 / 0 / 44 |
| **nowy** `paperwork_plain`, bez danych | 4 nadmiarowe | 5 | 32 | 33 |
| `documents_blind`, 257 | 216 / 7 / 1 | **224** / 6 / 1 | 235 / 7 / 18 | **241** / 6 / 18 |
| `numbers_other`, 256 | 216 / 4 / 1 | **217** / 4 / 1 | 230 / 7 / 23 | **231** / 7 / 23 |
| pozostałe 21 zbiorów `run.py` | wzór | te same liczby | wzór | te same liczby |
| `run_agent.py` | wzór | identyczny plik | wzór | identyczny plik |

Pokrycie i precyzja nowych zbiorów, same reguły, `[policzone]` z tabeli (precyzja: zamaskowane / (zamaskowane + nadmiarowe)):

| Zbiór | Pokrycie przed | po | Precyzja przed | po |
|---|---|---|---|---|
| `paperwork` | 32% | 100% | 100% | 100% |
| `paperwork_blind`, ślepo | 80% | 84% | 96% | 96% |

**Na `main`** (osobne drzewo robocze, te same dokumenty): `paperwork` 52 z 196, `paperwork_blind` 204 z 322, w `paperwork_plain` 3 nadmiarowe. Nowe przypadki stara wersja więc gubi.

**Jak czytać te liczby.**

- Miarą skuteczności jest wynik *ślepy*. `slepy_firmowe.txt` napisał osobny model bez wglądu w repozytorium, a ja otworzyłem go po zamrożeniu reguł.
- Zysk ślepy jest mały: 11 danych z 322. Szeroki zestaw nowych reguł przyniósł więcej na moim tekście niż na obcym, bo zna moje zapisy.
- `paperwork` pisałem razem z regułami: 100% nic nie mówi o skuteczności.
- W gold obcego autora poprawiłem kilka oznaczeń: typ `PASSPORT`, którego biblioteka nie ma; „HRB” wyjęte z numeru, a sam numer zmieniony na 61358, bo był częścią innego; data bez „r.”. Wszystkie trzy wersje kodu liczone są na tym samym gold. Przed poprawką było ślepo 257 -> 268.
- 11 nadmiarowych zakresów w `paperwork_blind` to imiona i podpisy, których autor nie oznaczył („Marzena”, „K. Vogelsanger”).
- Nowy nadmiar jest jeden: `Nombre: Producto Nuevo` jako osoba (A437).

## 2. Co doszło

Nowych typów encji nie ma: brakowało zapisów.

| Dane | Przykład, który wychodził jawnie | Typ | Gdzie |
|---|---|---|---|
| Numery osobiste i podatkowe: Rumunia, Bułgaria, Chorwacja, Grecja, Ukraina, Finlandia, Węgry, Portugalia, Belgia, Francja, Niemcy | „CNP ...”, „OIB ...”, „AMKA ...”, „РНОКПП ...” | `TAX_ID` i inne | `_papers_abroad.py` |
| Oznaczenia z podpisu elektronicznego | „PNOPL-...”, „VATPL-...” | jak dana | tamże |
| Wizy, zezwolenia, karty pobytu, paszporty w formularzu, dowody rejestracyjne | „Zelená karta č. ...”, seria DR/KP/PC | `DOCUMENT_NUMBER`, przy polskim kształcie `PL_PASSPORT` | tamże |
| Rejestry firm: RCS, REA, SC, FN, cégjegyzékszám, vložka | w stopkach listów | `COMPANY_ID` | tamże |
| Obca data urodzenia i osoba przed nią | „née le ...”, „nato il ...”, „geboortedatum” | `BIRTH_DATE`, `PERSON` | `_letters_abroad.py`, `international.py` |
| Adresy czytane wstecz od kodu i miasta: skróty, piętro, klatka, skrytka, bez numeru, sam numer domu | „C/ Olmo 12, 3º B, 28999 ...”, „nr 12, 28995 Olmeda” | adres, kod, miejscowość | `_shortened_addresses.py` |
| Firma w nagłówku, stopce i tabeli | „DREWMAX \| ul. ... \| NIP”, kolumna „Nabywca” | `ORG` | `company_pl.py` |
| Zarząd w stopce | „Geschäftsführer: A, B” | `PERSON` | `international.py` |
| Tablice w odpowiedzi na pytanie o nie, tablica hiszpańskiej naczepy | „podaj blachy” i wiersz niżej sam numer | `PLATE` | `_plates.py` |

Naprawiony błąd sprzed rundy (A434): po adresie „...@firma.pl” i nowym wierszu „NIP ...” końcówka „pl” była czytana jako „plac”, a słowo „NIP” jako jego nazwa.

**Decyzja:** w „nr 12, 28995 Olmeda” ukryte są kod i miasto, a numer domu zostaje. Token dla „12” ukryłby każde „12” w tekście.

## 3. Kryteria odbioru

| Zmiana | Kryterium | Wynik |
|---|---|---|
| Każdy nowy zapis | testy w `test_detection_r65.py` i zbiór `paperwork`; stary kod gubi 133 z 196 | zielone |
| Progi w CI | `test_benchmark.py`: `paperwork` 196 z 196 i 0 zbędnych, `paperwork_blind` 322 i najwyżej 11, `paperwork_plain` najwyżej 5 | zielone |
| Kontrprzykłady | zwykłe liczby, normy, nazwy produktów w `firmowe_niczyje.txt` i `slepy_firmowe_nic.txt` | 5 zbędnych, 4 z nich sprzed rundy |
| Reguła uruchamiana tylko tam, gdzie może coś znaleźć, niczego nie gubi | dowód ze wzorca dla każdej reguły | zielone; po drodze wykrył pięć złych bramek, czyli pięć przecieków przed commitem |
| Czas liniowy | test w `test_detection_r65.py` | zielone |

**Szeroka próba:** 35 090 napisów z testów, kodu i dokumentacji, stary kod wobec nowego, same reguły. Zmieniło się 16, wszystkie zgodnie z zamiarem.
Pierwszy przebieg wykrył regres: 11 cyfr po „numer ubezpieczenia społecznego” stało się `TAX_ID` zamiast PESEL-em. Poprawione, ma test.

## 4. Czas i pamięć

Same reguły, czas procesora, stary i nowy kod na przemian w osobnych procesach, najlepszy z 2-3 rund, ms:

| Korpus | Przed | Po | Zmiana |
|---|---|---|---|
| czat | 6,10 | 6,56 | +7,5% |
| e-mail | 22,8 | 24,1 | +6,0% |
| umowa | 217 | 226 | +4,4% |
| 500 PESEL | 61,0 | 63,4 | +3,9% |
| 500 nazwisk | 144 | 146 | +1,4% |
| 2000 nazwisk | 615 | 628 | +2,1% |
| proza bez danych | 128 | 128 | w granicy szumu |

- **To jest pogorszenie, nie szum.** Czat kosztuje 0,5 ms więcej, 50 KB umowy ok. 10 ms. Uzasadnienie: w ślepej próbie 11 danych, a w starych zbiorach 9 mniej wychodzi do modelu. Po tej rundzie reguły są nadal szybsze niż przed R64 (umowa 259 -> 226 ms).
- Pierwsza wersja kosztowała 3-11%. Pomogło czytanie wstecz od daty urodzenia i od kodu pocztowego oraz sprawdzanie najpierw samych słów.
- `progi_wydajnosci.py`: kod 0, wszystkie 13 pozycji w progu, próg bez zmian. Szczyt pamięci: proza 0,8 -> 0,9 MB i czytanie tabel 2,8 -> 2,9 MB wobec wzorca z R64, umowa 1,1 MB jak dotąd.
- Czasu ze spaCy i czasu importu nie zmierzono.

## 5. Poprzeczka

- `ruff check .`, `ruff format --check .`, `mypy polanon`: czysto.
- Wszystkie pliki `tests/test_*.py` przeszły, ale w kilku porcjach po kolei, z powodu limitu czasu i pamięci sesji. Pokrycie samej ostatniej porcji to 93%, więc pełne nie jest niższe.
- **Nie uruchomiono** skryptu `poprzeczka.sh` jako całości (w nim haków `pre-commit`), mutantów ani `proby_audytu.py`.

## 6. Otwarte

- Obce nazwiska i miasta w zdaniach bez etykiety: tu rządzi model, nie reguły.
- `Masarykova 27, 60200 Brno` i `Am Alten Hafen 6 | 28195 Bremen` bez kraju obok (reszta A263).
- A435-A442: numery i firmy, których nie da się odróżnić od zwykłych bez decyzji właściciela.
