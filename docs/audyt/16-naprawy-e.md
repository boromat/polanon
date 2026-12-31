# R16 - naprawy partii E: DOCX, XLSX i XLSM według listy dozwolonych

Gałąź `audyt/0.5.2`, Python 3.12, openpyxl 3.1.5, python-docx 1.2.0. „Stary kod” to `main` (`014bdbc`) w osobnym
worktree z nowymi testami skopiowanymi obok. „Przed” to `15f4c5a`, „po” to `9fe0c94`. Dane zmyślone, bez sieci.
`dokumenty` oznacza `.venv312/bin/python benchmarks/dokumenty_audytu.py`.

## 1. Co zrobiono

Wszystkie pozycje odtworzyły się przed zmianą. Logika jest odwrócona: lista mówi, co **może przejść bez czytania**, a
wszystko inne jest maskowane, pomijane albo powoduje odmowę.

| Pozycja | Commit | Zmiana |
|---|---|---|
| A86 numer w encji DTD | `374ca91` | `docs/_cells.py:267`: DOCX, XLSX i XLSM z DTD są odrzucane z `MaskingUnavailableError` |
| A72 DOCX | `b86add5` | `docs/_ooxml.py:65` `fate_of`: los każdej części; `:231` `sweep`: każdy tekst i atrybut poza listą znaczników; `docs/_docx.py` |
| A74 XLSM | `2f65a39` | `docs/_xlsx.py:109`, `:124`: makra, formanty i wstążka nie trafiają do kopii, a log ostrzega |
| A73 XLSX, A138 | `5689f13` | `docs/_places.py:103` `walk`: przejście po wszystkich obiektach openpyxl; `docs/_xlsx.py:329` `_rename`: formuły idą za nowymi nazwami |
| A28 | `9fe0c94` | `docs/THREAT_MODEL.md`: tabela części i lista tego, co zostaje; osobno poprawiony opis błędnej cyfry kontrolnej |

Uwaga do A28: w rejestrze ta pozycja dotyczy numerów z **błędną cyfrą kontrolną** (linia 62), a w zleceniu R16 obietnicy
maskowania każdego tekstu (linia 118, część A72). Poprawione jest jedno i drugie.

## 2. Inwentarz: część pakietu i co z nią robimy

### DOCX

| Część | Przed | Po |
|---|---|---|
| treść, nagłówki, stopki, przypisy, komentarze, glosariusz | czytane wyliczone elementy | maskowany każdy tekst i atrybut |
| `.rels` | czytane | maskowane adresy zewnętrzne |
| `docProps/core`, `app`, `custom` | wyliczone pola tekstowe | maskowane wszystkie poza licznikami; liczba i data zamienione na tekst; wartości binarne usunięte |
| `customXml/item*` | teksty | teksty i atrybuty |
| `settings`, `styles`, `numbering`, `theme`, `charts/`, `diagrams/`, inny XML | **kopiowane bez czytania** | maskowane |
| `mailMerge`, `fldData`, ścieżka szablonu, `w:date/@fullDate`, `permStart/@ed` | **kopiowane** | usunięte |
| `embeddings/`, `activeX/`, makra, ustawienia drukarki, podpisy, miniatura strony, zadania, SVG | **kopiowane** | pominięte razem z relacją |
| `altChunk`; nieznana część, do której coś się odwołuje | **kopiowane** | odmowa |
| część spoza XML, do której nic się nie odwołuje | **kopiowana** | pominięta |
| komentarze XML i instrukcje przetwarzania | **kopiowane** | usunięte |
| dwie części o tej samej nazwie | czytana jedna, **kopiowane obie** | odmowa (`unreadable`) |
| obrazy PNG, JPEG, EMF i czcionki | kopiowane | kopiowane, świadomie |

### XLSX i XLSM

Kopię zapisuje openpyxl z własnych obiektów, więc trafia do niej tylko to, co openpyxl przechowuje. Dlatego lista
dozwolonych obejmuje jego obiekty, a nie części archiwum.

| Miejsce | Przed | Po |
|---|---|---|
| komórki, komentarze, nagłówki wydruku, łącza | czytane | bez zmian; doszło miejsce docelowe łącza |
| formuły | tylko teksty w cudzysłowie | także liczby od 8 cyfr: `=IF(B4="<PESEL_1>",1,0)` |
| nazwy arkuszy, tabel, kolumn i komórek | **jawne** (kolumny od R15 częściowo) | maskowane; formuły, wykresy, łącza i obszar wydruku idą za nimi |
| autofiltr, listy rozwijane, formatowanie warunkowe, scenariusze, arkusze wykresów, formaty liczb, style, motyw, właściwości | **jawne** | maskowane |
| filtr po dacie, użytkownik scenariusza, nazwy kodowe | **jawne** | usunięte |
| łącze do obcego skoroszytu | **ścieżka i kopie komórek jawne** | jedno i drugie usunięte |
| VBA, `ctrlProps`, `activeX`, `customUI` | **kopiowane** | pominięte; plik pozostaje typu `macroEnabled` |
| kształty i pola tekstowe na arkuszu | openpyxl ich nie zapisuje | bez zmian, zob. A140 |
| obrazy | kopiowane | kopiowane, świadomie |

## 3. Testy dowodowe

`[odtworzone]` `tests/test_docs_places.py`, te same 71 przypadków: na `main` **71 failed**, na nowym kodzie **71 passed**.

- 56 przypadków to osobne miejsca (30 w DOCX, 26 w XLSM), każde z innym PESEL-em. Na `main` każdy z nich jest w kopii.
  Część miejsc nie była na liście R06: nieznany element i atrybut, tekst między elementami, komentarz XML, SVG, osadzony
  skoroszyt, format liczby, nazwa stylu, motyw.
- 15 pozostałych sprawdza odmowy, otwieranie kopii, ostrzeżenie w logu i zgodność nazw w formułach. Same nie dowodzą wycieku;
  część pada na `main` dlatego, że nie ma tam tego zachowania.

W `test_docs_mask.py` zmienił się jeden istniejący test: kopia nie ma już `docProps/thumbnail.jpeg`, czyli obrazu pierwszej
strony sprzed maskowania.

## 4. Pomiary przed i po

`[odtworzone]`

| Pomiar | Przed | Po |
|---|---|---|
| `dokumenty docx`, miejsca jawne | 18 z 47 | 0 z 46; `altChunk`, 47. miejsce, to teraz odmowa |
| `dokumenty xlsx`, miejsca jawne | 18 z 38 | 0 z 38 |
| `dokumenty xlsx`, części XLSM jawne | 4 z 4 | 0 z 4 |
| `dokumenty wrogie`, numer w encji DTD | jawny, mapowanie puste | odmowa |
| `mask_file`, 20 tys. wierszy XLSX | 9,1 s | 9,1 s |
| `mask_file`, 8 tys. akapitów DOCX | 3,1 s | 3,2 s |
| `mask_file`, pusty DOCX | 0,03 s | 0,11 s |

`altChunk` ma w skrypcie osobną próbę, bo odrzucony plik nie pozwoliłby zmierzyć pozostałych miejsc.

**Otwieranie kopii** `[odtworzone]`: python-docx i openpyxl wczytują kopie plików z testów ze wszystkimi miejscami. Zapisane
wyniki formuł zostają (`dokumenty struktura`: 5 przed i po), więc A80 z R15 się trzyma.

## 5. Poprzeczka

`[odtworzone]` `docs/audyt/poprzeczka.sh` na końcu gałęzi, w czystym worktree, kod wyjścia 0:

| Sprawdzenie | R15 | R16 |
|---|---|---|
| `mypy polanon` | czysto, 64 pliki | czysto, 66 plików |
| `ruff check .`, `ruff format --check .` | czysto | czysto |
| `pytest` | 4285, 1 pominięty | 4356, 1 pominięty (brak `tesseract`) |
| Pokrycie bez `polanon/docs` | 98% | 98% (8123 instrukcje, 121 pominiętych) |
| Pokrycie `polanon/docs` (`tests/docs.coveragerc`) | nie podano | 96% (2050 instrukcji, 59 pominiętych) |

Główna konfiguracja pokrycia pomija `polanon/docs`, więc jej 98% nic o tej rundzie nie mówi. Mówi o niej ostatni wiersz.

W głównym katalogu `ruff check .` dalej zgłasza błędy w nieśledzonym `narzedzia/test-naglowki.py`. **W tej rundzie ten plik
został przez pomyłkę przeformatowany** przez `ruff format .`. Zmienił się układ wierszy, nie działanie; pierwotnego układu nie dało
się odtworzyć, bo git pliku nie śledzi.

## 6. Zmiany widoczne dla użytkownika

Opisane w `CHANGELOG.md`, obu README i THREAT_MODEL.

- **Nowe odmowy:** DOCX z `altChunk` (wystarczy zapisać go ponownie w Wordzie) albo z nieznaną używaną częścią; każdy plik
  Office z DTD; DOCX z dwiema częściami o jednej nazwie.
- **Kopia traci:** makra, formanty, wstążkę, osadzone pliki, podpisy, miniaturę, korespondencję seryjną, ścieżki do innych
  skoroszytów. Wykres w DOCX pokazuje dane, ale nie da się ich edytować.
- **Nazwy się zmieniają:** zamaskowana nazwa arkusza to `<OSOBA_1>`, a nazwa komórki lub tabeli to `OSOBA_1`, bo Excel nie
  pozwala w niej na `<`. Taka nazwa nie wraca przez `restore`.
- Według `CONTRIBUTING.md` to zmiana na drugi numer wersji (0.6.0). Numer nie został podniesiony.

## 7. Decyzje

- **Znaczniki poznawane są po kształcie, nie tylko po nazwie.** W atrybucie Worda, który nie jest znanym miejscem na tekst,
  przechodzą: jedno słowo małą literą (`center`), liczba do 10 cyfr, kolor, GUID i chwila. Pełna lista atrybutów Worda ma
  setki pozycji, a brak jednej psułby dokumenty. Koszt opisuje A141.
- **`altChunk` to odmowa, a osadzony arkusz jest pomijany.** Pierwszy jest treścią dokumentu, po drugim zostaje obraz.
- **Makra są pomijane, a nie odrzucane.** Skompilowanego VBA nie da się zamaskować, a dane w komórkach są potrzebne.
- **Nierozwiązane nazwy w formułach też są czytane**, na przykład nazwa usuniętego arkusza.

## 8. Co zostaje

- **A139** (z R15): komórki wypełnione przez formułę tablicową zachowują kawałki wartości.
- **A140 (nowe, C):** kształty i pola tekstowe na arkuszu znikają z kopii bez ostrzeżenia. To utrata treści, nie wyciek.
- **A141 (nowe, C):** wartość udająca znacznik w DOCX przechodzi jawnie. Word tak nie zapisuje.
- **A142 (nowe, C):** data w kodzie formuły (`=DATE(1985,3,12)`) i data jako liczba dni zostają jawne.
- Każde miejsce jest czytane, ale tymi samymi regułami co zwykły tekst: samotne nazwisko w liście rozwijanej albo login w tytule
  kontrolki może zostać.
- Nietknięte: A76, A77, A81, A137.
- **Nie sprawdzono:** otwarcia kopii w prawdziwym Wordzie i Excelu. Dotyczy to zwłaszcza formuł z nazwami w rodzaju
  `T[[<OSOBA_1>]]`, zakładek o nazwie z `<` oraz plików, z których usunięto części. Przed wydaniem 0.6.0 trzeba to zrobić ręcznie.
