# Raport audytu polanon 0.5.2

Stan po R77 z dogrywką, 28 grudnia 2026 (R64-R70 i R74-R77 powstały po R89; R74-R77 nie mają jeszcze niezależnej weryfikacji). Wersja w kodzie: `0.6.0`, bez tagu i bez publikacji. Gałąź `audyt/0.5.2`; `main` = `v0.5.2` (`014bdbc`), nietknięty. Wszystkie dane w próbach są zmyślone.

**[Podsumowanie dla właściciela](#podsumowanie-dla-właściciela) wystarczy, żeby podjąć decyzje.** Części 1-24 to archiwum: każda opisuje stan po swojej partii, a jej listy otwartych pozycji są nieaktualne.

## Podsumowanie dla właściciela

- **Wydanie 0.6.0 jest przygotowane lokalnie w [R77](77-domkniecie-0.6.md), A427 i A485 naprawione, A486 w części.** Przed tagiem potrzebne są zielone CI na GitHubie, gdzie gałąź nie była ani razu, i ustawienia z A453.
- **Ulepszenia z R64-R69 są niezależnie potwierdzone w R70.** Długie rozmowy są maskowane 5 razy szybciej, papiery firmowe i zagraniczne wyraźnie lepiej, żaden pomiar jakości nie spadł.
- **Skuteczność na obcym tekście: 77% danych ukrytych w całości ze spaCy (213 z 278) i 69% na samych regułach (193).** W 0.5.2 było to 56% i 43%. To ślepa próba z [R75](75-ulepszenia-jakosc.md) na listach, czatach i raportach, reguły zamrożone przed jej otwarciem; na trudniejszych papierach z R70 było 75% i 65%. **Co czwarta dana wychodzi więc jawnie albo w części także ze spaCy.**
- **Znanych otwartych błędów wagi A nie ma.** Naprawiono 29. To nie znaczy, że żadnego nie ma: ostatni, A356, wyszedł dopiero w R54.
- **Wydanie powinno mieć numer 0.6.0,** bo część wywołań i plików, które 0.5.2 przyjmowała, jest teraz odrzucana.
- **Przed wydaniem sprawdź ustawienia GitHuba (A453):** ochronę tagów `v*` i wymaganą zgodę w środowisku `pypi`. Z repozytorium ich nie widać.

### Hierarchia na dziś `[policzone]`

Według statusów w [ZNALEZISKA.md](ZNALEZISKA.md). Naprawione w części, tolerowane i odrzucone liczą się jako zamknięte.

| | A | B | C | Razem |
|---|---|---|---|---|
| Wszystkie | 29 | 154 | 305 | 488 |
| Zamknięte | 29 | 149 | 238 | 416 |
| **Otwarte** | **0** | **5** | **67** | **72** |

### Otwarte, waga B

| ID | Co wychodzi źle | Co zrobić |
|---|---|---|
| A487 | nazwisko bez śladu, że nim jest („customer: Thorvald Quisenberry”), jawne na samych regułach w linii formularza; reszta A486 | decyzja właściciela; szersza reguła maskuje 48 ze 150 zwykłych określeń |
| A480 | wartości z pliku JSON wracają w odpowiedzi pisanej zdaniami z sekwencjami ucieczki (`\u017baneta`); opisane, z obejściem | decyzja właściciela, przy 0.6 |
| A453 | kto może wypchnąć tag `v*`, może ominąć sprawdzenia wydania | ustawienia GitHuba, właściciel |
| A457 | `institutions="masked"` bez modelu chroni mniej niż ustawienie domyślne; opisane w dokumentacji | decyzja właściciela, przy 0.6 |
| A426 | nazwisko spoza list jawne pod samym `name` | decyzja właściciela; pomiar R88 mówi przeciw |

Przecieki z tej tabeli (A426, A487) są też w wydanej 0.5.2.

### Co domknięto, partia po partii

Sha każdej pozycji jest w [ZNALEZISKA.md](ZNALEZISKA.md). Pozycja domykana w dwóch partiach liczy się w obu, stąd suma 387, a nie 384.

| Partia | Rundy | Commity | Zamknięte (A/B/C) | Najważniejszy skutek |
|---|---|---|---|---|
| Rozpoznanie | R01-R09 | `a60f4ad`..`9399350` | - | 125 znalezisk |
| Naprawy A, B | [R10](10-naprawy-a.md), [R11](11-naprawy-b.md); weryfikacja [R12](12-weryfikacja.md), raport R13 | `4d17335`..`c65907f` | 23 (10/13/0) | nieznane pola bramki, hasła w JSON-ie i DOCX Strict nie wychodzą jawnie; 352 znaki nie zatrzymują procesu |
| Naprawy C-E | [R14](14-naprawy-c.md), [R15](15-naprawy-d.md), [R16](16-naprawy-e.md); [R17](17-weryfikacja.md) | `6af77b1`..`fafc967` | 25 (4/13/8) | nagłówki i logi bramki; w plikach Office przechodzi tylko to, co na liście dozwolonych |
| Naprawy F-J | [R18](18-naprawy-f.md)-[R22](22-naprawy-j.md); [R23](23-weryfikacja3.md) | `036f89e`..`eb83aa5` | 90 (12/39/39) | dane nazwane tylko polem albo kolumną, odmiana nazwisk, tura, PDF, plik klucza |
| Naprawy K-O | [R24](24-naprawy-k.md)-[R27](27-naprawy-n.md), [R35](35-naprawy-o.md); [R28](28-weryfikacja4.md) | `44bcdb2`..`e4f334f` | 34 (1/15/18) | daty urodzenia, HTML i SQL, PESEL bez zera |
| Ulepszenia I | [R29](29-ulepszenia-wydajnosc.md)-[R33](33-ulepszenia-api.md); [R34](34-weryfikacja5.md) | `1c05903`..`571a63f` | 30 (0/10/20) | pamięć 653 -> 411 MB, `mask` i `restore`, wydanie czeka na testy |
| Ulepszenia II | [R36](36-ulepszenia-jakosc.md)-[R39](39-ulepszenia-api.md); [R40](40-weryfikacja6.md) | `edffdb0`..`a844193` | 19 (0/4/15) | dokumenty i adresy z Europy, przykłady do uruchomienia |
| Naprawy P-S | [R41](41-naprawy-p.md), [R43](43-naprawy-q.md)-[R45](45-naprawy-s.md); [R42](42-weryfikacja7.md), [R46](46-weryfikacja8.md) | `24163a8`..`7500dc5` | 50 (1/16/33) | rzadkie znaczniki, imiona będące słowami, czas kwadratowy |
| Ulepszenia III | [R47](47-ulepszenia-wydajnosc.md)-[R51](51-ulepszenia-api.md); [R52](52-weryfikacja9.md) | `0455be2`..`01fb2e4` | 35 (0/12/23) | reguły szybsze niż w 0.5.2, kontrola nie mówi „czysto”, gdy nie mogła sprawdzić |
| Naprawy T | [R53](53-naprawy-t.md); [R54](54-weryfikacja10.md) | `d7f53c6`..`267a803` | 11 (1/6/4) | tabele DOCX czytane pod nagłówkami (A356) |
| Ulepszenia IV i naprawy U, V | [R55](55-ulepszenia-wydajnosc.md), [R56](56-ulepszenia-wykrywanie.md), [R71](71-naprawy-u.md), [R72](72-naprawy-v.md); [R73](73-weryfikacja14.md) | `40e6a60`..`03332c1` | 12 (0/7/5) | długie rozmowy 2-3 razy szybsze, szkody, tablice, numer klienta pod `id` |
| Ulepszenia IV, cd. | [R57](57-ulepszenia-dokumentacja.md)-[R59](59-ulepszenia-api.md); [R60](60-weryfikacja11.md) | `eef260a`..`5cf003c` | 27 (0/5/22) | zawartość paczek i najstarsze wersje w CI, złe ustawienia odrzucane od razu |
| Higiena | [R61](61-ulepszenia-higiena.md); [R62](62-weryfikacja12.md) | `a11a2cb`..`60352dc` | 1 (0/0/1) | testy na warunki, których nic nie pilnowało |
| Naprawy W | [R88](88-naprawy-w.md); [R89](89-weryfikacja17.md) | `ad06de5`..`943921b` i commit R89 | 2 (0/2/0) | numery bez „nr” (`ad06de5`, `b3db0fe`), nazwisko pod `osoba`, `pracownik`, `klient` (`b3db0fe`) |
| Ulepszenia V | [R64](64-ulepszenia-wydajnosc.md)-[R69](69-ulepszenia-higiena.md); [R70](70-weryfikacja13.md) | `1e140d8`..`601d1e2` i commity R70 | 28 (0/3/25) | rozmowy z wieloma osobami 5 razy szybsze, papiery firmowe i zagraniczne, pominięte testy widoczne w CI, te same ustawienia w Haystacku |

Runda R63 tylko dokończyła przerwaną R40. Numerów R78-R87 nie ma. [R74](74-ulepszenia-wydajnosc.md) przyspieszyła czat i zmniejszyła pamięć długich tekstów: 7 pozycji wagi C, otwarta jedna (A475). [R75](75-ulepszenia-jakosc.md) dodała typ numerów handlowych, wyłączony domyślnie, i pięć zbiorów z listami i dokumentami handlu; zamknięte 3 pozycje wagi B i 14 wagi C, nowe otwarte A478 i A479. [R76](76-ulepszenia-dokumentacja.md) dodała dwa przykłady i podpowiedzi przy literówkach; zamknięte A447 i cztery nowe wagi C, nowe otwarte A480 (B). [R77](77-domkniecie-0.6.md) zamknęła A427 i A287, przygotowała 0.6.0 i dopisała otwarte A485 (C) i A486 (B).

### Jakość i wydajność, 0.5.2 i dziś

| Pomiar | 0.5.2 | Dziś | Źródło |
|---|---|---|---|
| **Ślepa próba z R70, 481 danych ukrytych w całości: reguły / ze spaCy** | 207 / 271 | **313 / 359** | [R70](70-weryfikacja13.md) |
| w tym zbędne maski, z 384 miejsc | 11 / 42 | 8 / 37 | jw. |
| Próba z R60, 207 danych; po R88 już tylko regresja | 44 / 72 | 155 / 174 | R70 |
| Wszystkie zbiory `gold`, jawne z 2065, same reguły | 1050 | **98** | R70 |
| `run.py`, 190 danych: reguły / ze spaCy | 177 / 188 | **182 / 189** | R70 |
| w tym zbędne maski | 0 / 6 | 0 / 6 | jw. |
| `run_agent.py`, jawne z 317: reguły / ze spaCy | 46 / 15 | **28 / 2** | R70 |
| Umowa 50 KB, same reguły | 319 ms | **234 ms** | R70 |
| Umowa 50 KB, ze spaCy | 1001 ms | **909 ms** | [R52](52-weryfikacja9.md), [R64](64-ulepszenia-wydajnosc.md); nie powtórzono |
| 60 zdań przy 1600 osobach w rozmowie | 371 ms przed R64 | **75 ms** | R70 |
| Następne wywołanie w czacie z 60 wiadomościami, ze spaCy | 3,3 s | **0,65 s** | [R74](74-ulepszenia-wydajnosc.md) |
| 2000 nazwisk | 967 ms | **630 ms** | R70 |
| Tabela CSV, 3000 wierszy | 496 ms | **279 ms** | R70 |
| `import polanon` | **176-230 ms** | 307-338 ms | [09](09-wydajnosc.md), R64, A320 |
| Szczyt pamięci, 200 KB ze spaCy | 636 MB | **411 MB** | [09](09-wydajnosc.md) |
| Testy | 3903 | **9322** | R70 |
| Zepsute warunki, których testy nie widzą | 16% (R08) | 6 z 54 (11%) | [R69](69-ulepszenia-higiena.md), inne próby; nie powtórzono |

Zbiory w repozytorium pisali autorzy reguł, więc 189 ze 190 mówi mniej niż ślepa próba.
R65 kosztowała 1-8% czasu reguł, co z nadwyżką pokryła R64. R88 zmierzyła koszt swoich reguł: JSON z 500 klientami i `name` +22%, CSV z 500 wierszami pod `osoba` +78%, reszta do 3,2%. R89 potwierdziła tylko, że progi czasu przechodzą.

### Świadome zerwania zgodności

Pełna lista jest w `CHANGELOG.md`, `[0.6.0]`. Publiczne nazwy i sygnatury z 0.5.2 zostają; pilnuje tego migawka w testach.

| Obszar | Co przestaje działać tak samo |
|---|---|
| Bramka | bez modelu spaCy nie wstaje, chyba że z `--rules-only`; obce nagłówki tylko przez `--pass-header`; bez klucza odmawia pod publiczną nazwą; limity czasu, rozmiaru i liczby wywołań |
| Pliki | odmowa dla DOCX Strict, DTD i zbyt wielkich arkuszy; kopia bez makr, osadzonych plików i podpisów; `extract_text` z DOCX oddaje więcej tekstu, w innej kolejności |
| Kontrole | `leaked_tokens` i `sweep` zgłaszają błąd tam, gdzie mówiły „czysto”, choć nie mogły sprawdzić (A339, A340); daty wymagają `default=str` |
| Ustawienia | `None` albo tekst zamiast przełącznika, pusty model lub klucz sędziego, `nan` w limitach, pusty `out_dir` to błąd od razu (A338, A343-A345, A405-A410) |
| Typy błędów | zły argument to `TypeError`, dawniej czasem `AttributeError` albo `ValueError` |
| Wiersz poleceń | kodem 2 kończą się: `polanon umowa.txt` bez `--file`, `--spacy-model` bez `--ner`, `--fastpdn-dir` bez `--arbiter` (A443) |
| Haystack | potoku zapisanego teraz 0.5.2 nie wczyta; w drugą stronę działa |
| Wynik | więcej typów danych jest maskowanych; liczba-identyfikator w danych narzędzia staje się tekstem |

**Numer `0.6.0`,** podniesiony w R77: `CONTRIBUTING.md` każe podnieść drugi numer, gdy coś działającego przestaje działać tak samo.

### Decyzje właściciela

1. **Zakres 0.6.0:** czy zostawić A487; zalecam tak. **A426:** czy maskować nazwisko pod samym `name`. Zalecam nie: R77 naliczyła 6 dodatkowych zbędnych masek na 5 trafień.
2. **A413:** czy Haystack ma domyślnie używać spaCy. Dziś nie, więc maskuje słabiej niż reszta biblioteki; zmiana łamie instalacje bez modelu.
3. **A404:** `tokenizers>=0.21`. Zalecam tak: starsze wersje trzymają słowa z tekstów w pamięci.
4. **A401:** dopisać Pythona 3.14 do CI. **A369:** osobny typ na faktury i zamówienia, domyślnie wyłączony.
5. **A421:** 400 zamiast 503 dla zbyt zagnieżdżonego żądania. **A423:** wycofać nieużywane `ocr_pdf`. **A412:** ostrzeżenie przy pustej liście typów.
6. **A457:** czy `institutions="masked"` bez modelu ma maskować nazwy sądów i ich miasta. Zalecam tak, w 0.6.0, z ostrzeżeniem o indeksach zrobionych wcześniej. **A458:** czy odrzucać `fastpdn_dir` bez arbitra; zalecam tak.
7. **A439:** czy maskować domenę firmy, której nazwa jest ukryta.

### Kolejność

1. Pull request i zielone CI. Pierwszy raz ruszą Windows, ARM, obraz Dockera i najstarsze pakiety.
2. Decyzje A426, A457, A480 i A487; warianty w [R77](77-domkniecie-0.6.md).
3. Ręczne otwarcie w Wordzie i Excelu kilku zamaskowanych plików z tabelami.
4. Kolejna ślepa próba po tych naprawach. Ta z R70 stanie się wtedy testem regresji.
5. Wydanie 0.6.0 z ostrzeżeniem: **kopie DOCX z tabelami zrobione wersją 0.5.2 lub starszą trzeba zamaskować ponownie** (A356).

### Co zostaje, waga C (76)

| Grupa | Pozycje | Dlaczego zostaje |
|---|---|---|
| Jawne, rzadkie zapisy (33) | A257, A262, A264, A265, A299, A301, A306, A307, A317, A318, A328, A350, A355, A362, A370-A372, A374, A378, A379, A381-A383, A385, A416, A419, A429, A439-A441, A467, A468, A488 | każda reguła może dodać zbędne maski, więc wymaga osobnego pomiaru |
| Zbędne maski i zły typ (16) | A253, A254, A266, A292, A300, A303, A304, A319, A327, A373, A375, A380, A386, A428, A437, A438 | nic nie wycieka; A253, A254, A373 i A428 to regresy tej gałęzi |
| Indeks, model, czas (7) | A37, A258, A259, A320, A321, A422, A424 | A422 zmieniłoby tokeny istniejących indeksów; reszta to koszt albo brak testu |
| API, CI, narzędzia (19) | A237, A251, A274, A284, A336, A346, A347, A354, A368, A390, A401, A402, A404, A412, A413, A421, A423, A458, A461 | część czeka na decyzje wyżej |
| Z zasady jawne (1) | A369 | model pytany o fakturę potrzebuje jej numeru |

**Odrzucone:** połowa A88 (`guards=[]` ma znaczenie), A166 (trzy kolumny w PDF wyglądają jak tabela), A167 (czcionki noszą nazwiska), A219 (zysk mniejszy niż koszt).
**Zostawione świadomie:** A134 i A231, opisane w dokumentacji, A252 z powodu typów Haystacka, A290 i A291 nie do odróżnienia od zwykłego tekstu, A436 (numer domu bez ulicy), A442 (koszt reguł z R65).

### Czego nie sprawdzono

**Nie da się w tym środowisku:**

- CI na GitHubie, bo wymaga `push`; Windows, macOS i ARM; obraz Dockera, bo nie ma do niego dostępu.
- Word i Excel: czy zamaskowane pliki otwierają się bez naprawy.
- Prawdziwi dostawcy modeli i sędziowie, bo próby są bez sieci. Zbiory zewnętrzne też wymagają pobrania.
- `tesseract` (jeden test pominięty) i wyeksportowany model FastPDN.

**Dało się, ale tego nie zrobiono:**

- Pełny zestaw na Pythonie 3.11 i 3.13 po R67, gdzie przeszedł z koła; potem kod się zmieniał.
- Porównanie czasu ze spaCy przed R65 i po niej; progi ze spaCy przechodzą (7 z 7).
- Losowa próba mutantów po R69: w R70 przerwana na 5 ze 127 miejsc.
- W R70: skrypty `proby`, `klucze`, `bramka`, `dokumenty`, `strumien`, `prywatnosc` i `niezmienniki`. Bramkę, pliki i Haystacka objęły testy oraz nowe próby.

### Poprzeczka

Kod `601d1e2` z testami i próbami R70 (`eabce88`): kod wyjścia 0, 9322 testy przeszły, 1 pominięty (`tesseract`), pokrycie 99%, haki, `ruff` i `mypy` czyste. Szczegóły: [70-weryfikacja13.md](70-weryfikacja13.md). Wersji nie podniesiono, niczego nie wypchnięto.

## Archiwum: kolejne partie

Części 1-11 opisują stan po R13. Dalej: R14-R17 [część 12](#12-druga-partia-r14-r16), R18-R23 [część 13](#13-trzecia-partia-r18-r23), R24-R28 i R35 [część 14](#14-czwarta-partia-r24-r28-i-r35), R29-R34 [część 15](#15-piąta-partia-r29-r34), R36-R40 [część 16](#16-szósta-partia-r36-r40), R41 i R42 [część 17](#17-siódma-partia-r41-i-r42), R43 [część 18](#18-ósma-partia-r43), R44 [część 19](#19-dziewiąta-partia-r44), R45 i R46 [część 20](#20-dziesiąta-partia-r45-i-r46), R47-R52 [część 21](#21-jedenasta-partia-r47-r52), R53 i R54 [część 22](#22-dwunasta-partia-r53-i-r54), R55, R56 i R71-R73 [część 23](#23-trzynasta-partia-r55-r56-i-r71-r73), R57-R60 [część 24](#24-czternasta-partia-r57-r60). „Dziś” znaczy w nich „w dniu tej partii”.

## 1. Streszczenie

Audyt dał 135 znalezisk: 20 wagi A, 57 wagi B i 58 wagi C. Na gałęzi zamknięto 10 A i 11 B, dwie pozycje B naprawiono w części,
a połowę jednej (A88) odrzucono. Jedną z tych dziesięciu A (A132) wprowadziła wcześniejsza naprawa z tej gałęzi. Zostaje 10 A, 44 B i 58 C. Najgroźniejsze błędy są już naprawione: bramka wysyłała jawnie pola,
których nie znała (np. `documents` z RAG), hasła w JSON-ie wychodziły jawnie, DOCX w odmianie Strict był kopiowany bez maskowania,
a 352 znaki potrafiły zatrzymać cały proces na 5 sekund. Nadal otwarte są trzy grupy wycieków: dane, których znaczenie podaje tylko
nazwa pola (JSON, CSV, `meta` w Haystacku), typowe polskie zapisy daty urodzenia, dowodu i adresu oraz miejsca w plikach DOCX i XLSX,
których biblioteka nie czyta. Gałąź przechodzi całą poprzeczkę jakości, a wyniki benchmarków wykrywania są takie same jak na `main`.

## 2. Jak czytać tabele

- **Waga.** A: psuje bezpieczeństwo albo dane. B: odczuwalne w określonych warunkach. C: drobne ryzyko, opis, dług.
- **Gdzie.** Ścieżki bez katalogu na początku są względem `polanon/`, a numery linii pochodzą z tej gałęzi. Numery z `v0.5.2` są
  w [ZNALEZISKA.md](ZNALEZISKA.md), razem z etykietą dowodu i pełnym opisem próby.
- **Jak sprawdzić.** `proby`, `niezmienniki`, `bramka`, `strumien`, `dokumenty`, `prywatnosc`, `wydajnosc` i `weryfikacja` to skrypty
  `.venv312/bin/python benchmarks/<nazwa>_audytu.py <część>`. W `proby` część podaje się po `--czesc`. „Dziś” to wynik na tej gałęzi;
  po naprawie liczba ma spaść do zera, o ile nie napisano inaczej. Nazwa `test_...` to test w `tests/`.
- **Ryzyko.** Szansa, że sama naprawa coś zepsuje: zmieni wykrywanie, odrzuci działające pliki albo wywołania.
- **Czas.** S: do 5 minut, M: 10-20 minut, L: 30-60 minut pracy agenta takiego jak ten, który prowadził audyt, z testem i pomiarem.
  Podstawa: rundy R10-R12 zamknęły 22 pozycje w ok. 100 minut (z godzin commitów). L to ekstrapolacja, bo tak dużych napraw nie było.
  Czasu człowieka na przegląd i decyzje tu nie ma.

W tej rundzie (R13) skrypty uruchomiono ponownie na końcowym kodzie i otwarte błędy nadal występują. Wyjątki wymienia część 7.

## 3. Waga A

### Naprawione w tej gałęzi (10)

| ID | Co | Gdzie | Skutek dla użytkownika | Jak sprawdzić | Naprawione w |
|---|---|---|---|---|---|
| A71 | DOCX zapisany jako „Strict Open XML” kopiowany bez czytania | `docs/_docx.py:135` | cała umowa jawna w „zamaskowanej” kopii | `dokumenty docx`: odmowa `unreadable` | `4d17335` |
| A40 | bramka wysyłała nieznane pola (`documents`, `input_examples`) | `gateway/payloads.py:760` | dokumenty z RAG jawne u dostawcy | `bramka pola`: 0 jawnych poza A42 | `2d9151c`, `a802b03` |
| A128 | to samo głębiej: `response_format`, pola w bloku i wywołaniu | `gateway/payloads.py:760` | jak A40 | `weryfikacja A40` | `33da437` |
| A09 | hasło i klucz API pod kluczem w cudzysłowie (JSON) | `guards/secrets.py:240`; `turn.py:542` | sekret z pliku lub narzędzia u dostawcy | `proby proby`: A09 5 z 5 ok | `464cf4e` |
| A129 | to samo w innym zapisie: `HASŁO`, `db_pass`, lista, `{"value": ...}` | `guards/secrets.py:240` | jak A09 | `weryfikacja A09` | `f7250d1`, `458415c` |
| A61 | PESEL, NIP i telefon zapisane jako liczba w wyniku narzędzia | `turn.py:479`; `leaks.py:118` | numer jawny, choć ma już token | `strumien tura`, „Liczby” | `e834d68` |
| A59 | data urodzenia jako obiekt `date` z bazy | `turn.py:542` | data jawna na drodze z README | `strumien tura`, „Data urodzenia” | `dc940eb` |
| A131 | data i NIP pod dłuższym kluczem lub poziom niżej | `turn.py:542` | jak A59 | `weryfikacja A59`, `A61` | `712e252` |
| A119 | 352 znaki po etykiecie GPS zatrzymywały proces na 5 s | `guards/recognizers_pl.py:729` | jedna złośliwa wiadomość blokuje bramkę | `test_the_label_of_coordinates_is_read_in_linear_time` | `95dad9f` |
| A132 | telefon w kolumnie przed walutą; błąd **wprowadzony w R11**, na `main` go nie ma | `guards/recognizers_pl.py:1273` | telefon jawny w tabeli | `weryfikacja A22` | `f8863cb` |

### Otwarte (10)

| ID | Co | Gdzie | Skutek dla użytkownika | Jak sprawdzić | W gałęzi | Ryzyko | Czas |
|---|---|---|---|---|---|---|---|
| A75 | data urodzenia w komórce typu data i PESEL z zerem na początku w XLSX | `docs/_xlsx.py:95`; `docs/extract.py:391` | zwykły arkusz z osobami z lat 2000-2009 wychodzi jawnie | `dokumenty xlsx`, „jako liczbę lub datę”: same tokeny | nie | średnie | M |
| A12 | etykieta w JSON, CSV, tabeli i „PESEL klienta:” nie działa | `turn.py:542`; `guards/recognizers_pl.py:509`; `:335` | jawne KRS, rejestracja, ulica i numery z błędną cyfrą | `proby macierze`: dziś 72 z 120 nieukryte | nie | średnie | L |
| A13 | nazwisko we własnym polu JSON, CSV lub formularza | `turn.py:542`; `guards/names_pl.py:444`; `:1433` | imię ukryte, nazwisko jawne (JSON 18-23 z 24) | `proby macierze`, „Nazwisko obok imienia” | nie | średnie | L |
| A82 | Haystack maskuje `meta` bez nazwy pola | `integrations/haystack.py:486`; `:539` | data urodzenia i nazwisko jawne w bazie dokumentów | `dokumenty rag`, „Haystack: meta” | nie | średnie | M |
| A10 | data urodzenia po „urodzonego”, „Data i miejsce urodzenia”, `12.03.85` | `guards/recognizers_pl.py:463`; `:472` | data jawna w zwykłej umowie | `proby proby`: A10, dziś 14 jawnych | nie | małe | M |
| A11 | dowód „serii ABC nr 123456”, numery z myślnikiem | `guards/recognizers_pl.py:509`; `:854` | dowód i paszport jawne w umowie | `proby proby`: A11, dziś 6 jawnych | nie | małe | M |
| A16 | „Adres zamieszkania: Lipowa 5”, „na Lipowej 5” | `guards/recognizers_pl.py:289`; `:323` | adres jawny lub z jawnym numerem domu | `proby proby`: A16, dziś 4 jawne i 4 w części | nie | średnie | M |
| A29 | forma nazwiska zamaskowana raz, jawna dalej w tym samym tekście | `pipeline.py:674`; `:689` | „Temat: Oferta Wróbla” jawne (ze spaCy rzadko: 5 z 396) | `niezmienniki formy`: dziś 47 z 396 na regułach | nie | średnie | M |
| A72 | DOCX: 18 z 47 miejsc nieczytanych (listy formularzy, SmartArt, wykres, znak wodny) | `docs/_docx.py:210`; `:253` | dane jawne w kopii, wbrew THREAT_MODEL | `dokumenty docx`: 0 „JAWNE” | nie | duże | L |
| A73 | XLSX: 19 z 38 miejsc nieczytanych (autofiltr, listy rozwijane, obce skoroszyty) | `docs/_xlsx.py:42`; `:273` | jak A72; 2 z 19 README zapowiada | `dokumenty xlsx` | nie | duże | L |

Uwaga do A119: to A, bo agent czyta cudze strony i pliki. Kto uważa, że zwykłe użycie wyklucza złośliwą treść, może czytać to jako B.

## 4. Waga B

### Naprawione w tej gałęzi (11)

| ID | Co | Gdzie | Skutek dla użytkownika | Jak sprawdzić | Naprawione w |
|---|---|---|---|---|---|
| A126 | nagłówek DOCX z innym typem treści | `docs/_docx.py:127` | nagłówek jawny w kopii | `weryfikacja A71` | `9b06c8e` |
| A127 | XLSX „Strict” dawał pustą kopię | `docs/extract.py:337` | ciche zgubienie danych | `weryfikacja A71` | `c6f3620` |
| A130 | telefon ukryty jako „(+48) 601...” wracał jako liczba | `leaks.py:40` | telefon jawny | `weryfikacja A61` | `fb65a21` |
| A133 | hasło domyślne w `os.getenv("X", "...")` | `guards/secrets.py:121` | hasło z kodu jawne | `weryfikacja A23` | `c986c10` |
| A23 | `password: None` brane za sekret | `guards/secrets.py:303` | podmieniane zwykłe słowa w rozmowie | `proby proby`: A23 6 ok | `0d9480f` |
| A31 | `enabled_entities("person,pesel")` wyłączało maskowanie | `policy.py:111` | wszystko jawne, bez błędu | `niezmienniki proby`, A31 | `11f4403` |
| A88 | detektory z generatora ginęły; połowa o `guards=[]` odrzucona (część 6) | `__init__.py:382` | wszystko jawne, bez błędu | `prywatnosc polityka` | `d7950c9` |
| A45 | U+2028 rozcinał zdarzenie strumienia | `gateway/app.py:907` | zepsuty JSON u klienta | `bramka strumien` | `8e7b715` |
| A02 | ostatnia kontrola na pętli zdarzeń | `gateway/app.py:668` | stały cudze strumienie; dziś ok. 3 razy krócej, nie zero | `test_the_last_check_runs_off_the_event_loop` | `965a967` |
| A120 | etykieta i długi ciąg spacji: czas kwadratowy | `guards/recognizers_pl.py:323`; `guards/international.py:762` | 4 KB spacji to 4 s | `wydajnosc ciagi` | `5c6cf57` |
| A121 | każdy tekst płacił za całe mapowanie | `_canonical.py:77` | długa rozmowa ok. 4 razy wolniejsza | `wydajnosc rozmowa` | `5f70abb` |

### Otwarte i naprawione częściowo (46)

| ID | Co | Gdzie | Skutek dla użytkownika | Jak sprawdzić | W gałęzi | Ryzyko | Czas |
|---|---|---|---|---|---|---|---|
| A22 | 9 cyfr to telefon: numer zamówienia, ułamek; kwota już nie | `guards/recognizers_pl.py:1273` | zbędny token; koszt naprawy: „601234567 zł” bez etykiety jest jawne, na `main` nie | `proby proby`: A22, dziś 3 nadmiarowe | częściowo, `c922744` | średnie | M |
| A39 | czas kwadratowy na `Aa-Aa-...`; ukośniki naprawione | `guards/recognizers_pl.py:307` | 16 KB to 2,9 s | `niezmienniki wzrost` | częściowo, `5c6cf57` | małe | S |
| A41 | `GET /v1/models/../files` omija listę adresów | `gateway/app.py:328`; `:423` | dowolny GET u dostawcy z kluczem operatora | `bramka sciezki`: 404 | nie | małe | S |
| A44 | ciasteczka dostawcy wspólne dla klientów | `gateway/app.py:256` | sesje klientów się mieszają | `bramka naglowki`, „drugi klient” | nie | małe | S |
| A49 | hasło z `--upstream` w logu przy każdym żądaniu | `gateway/__main__.py:348` | sekret operatora w logach | `bramka serwer`: 0 trafień | nie | małe | S |
| A01 | nieznane nagłówki klienta idą do dostawcy | `gateway/app.py:66`; `:698` | dostawca poznaje IP i e-mail użytkownika | `bramka naglowki` | nie | średnie | S |
| A42 | Responses API: znane pole w innym kształcie | `gateway/payloads.py:278`; `:688` | obiekt w `arguments` lub `output` jawny | `bramka pola`, „responses” | nie | małe | M |
| A43 | `--pass-unsupported` przepuszcza zwykły tekst | `gateway/payloads.py:738` | `document` typu text jawny, choć opis mówi o obrazach | `bramka pola`, „tryb pass” | nie | średnie | M |
| A46 | po rozłączeniu klienta strumień czytany do końca | `gateway/app.py:465` | operator płaci za całą odpowiedź | `bramka serwer` | nie | średnie | M |
| A47 | stare `function_call` w strumieniu bez odtworzenia | `gateway/payloads.py:572` | narzędzie dostaje `<OSOBA_1>` | `bramka strumien` | nie | małe | S |
| A48 | 9 MB pustych tablic to ok. 490-690 MB pamięci | `gateway/app.py:589` | kilka żądań wyczerpie pamięć | `bramka pamiec` | nie | średnie | M |
| A94 | bramka bez modelu startuje na regułach | `gateway/_build.py:36` | słabsze maskowanie, widoczne tylko w banerze | `prywatnosc polityka` | nie | średnie | S |
| A92 | pamięć detektora wspólna dla klientów | `guards/ner.py:1138` | czas zdradza, czy ktoś wysłał ten tekst (56 z 60 trafień) | `prywatnosc czas` | nie | średnie | M |
| A62 | `leaked_tokens` nie widzi samego nazwiska | `pipeline.py:326` | ostatnia kontrola przepuszcza je, wbrew THREAT_MODEL | `strumien przecieki`: dziś 4 z 4 przechodzą | nie | średnie | M |
| A65 | README maskuje wyniki narzędzi po kolei | `README.md:344` | nazwisko z pierwszego wyniku jawne | `strumien tura`, „Dwa wyniki” | nie | małe | S |
| A14 | numer dzielony kropką, `/`, pauzą lub złamaniem wiersza | `guards/recognizers_pl.py:822`; `_view.py:21` | PESEL z PDF jawny | `proby macierze`: dziś 52 z 91 nieukryte | nie | średnie | L |
| A15 | numer lub adres sklejony z `_` albo literą | `guards/recognizers_pl.py:854`; `:874`; `:915` | jawny w nazwach plików | `proby macierze`, „Otoczenie” | nie | średnie | M |
| A17 | nazwisko z ą:ę lub równe słowu, w innym przypadku | `guards/names_pl.py:518`; `:540` | „Dęba” po „Dąb” jawne | `proby macierze`, „Odmiana”: dziś 8 z 144 | nie | średnie | M |
| A18 | nazwisko WERSALIKAMI w przypadku zależnym | `guards/names_pl.py:1194`; `:1200` | nagłówek umowy z jawnym nazwiskiem | jak A17: dziś 81 z 144 | nie | średnie | M |
| A21 | brak wzorców `npm_`, `hf_`, `ASIA`, „hasło brzmi” | `guards/secrets.py:21`; `:62` | sekret jawny | `proby proby`: A21, dziś 9 z 9 | nie | małe | M |
| A81 | wartość rozcięta układem PDF | `docs/extract.py:299` | „Kowal-/ski” jawne w części | `dokumenty pdf`, „układ strony” | nie | średnie | L |
| A74 | XLSM przenosi makra i formanty bez czytania | `docs/_xlsx.py:39` | dane w VBA jawne | `dokumenty xlsx`, „XLSM” | nie | średnie | M |
| A76 | `extract_text` z DOCX pomija nagłówki, przypisy, pola | `docs/extract.py:357` | model dostaje niepełną umowę | `dokumenty docx`, kolumna 1 | nie | średnie | L |
| A77 | strona-skan, formularze i adnotacje PDF pomijane | `docs/extract.py:300`; `docs/ocr.py:76` | jak A76, bez ostrzeżenia | `dokumenty pdf`, `ocr` | nie | średnie | L |
| A78 | scalenie całego arkusza albo ogromny `gridSpan` | `docs/_xlsx.py:35`; `docs/extract.py:363` | plik 5 KB zajmuje całą pamięć | `dokumenty bomby`: odmowa | nie | małe | M |
| A79 | napis wspólny powielany w komórkach | `docs/extract.py:58`; `docs/_segments.py:91` | 10 KB daje 100 mln znaków | `dokumenty bomby` | nie | małe | M |
| A80 | kopia XLSX gubi wyniki formuł, JSON z liczbą jest niepoprawny | `docs/_xlsx.py:64`; `docs/mask.py:270` | kopii nie wczyta program | `dokumenty struktura` | nie | średnie | M |
| A83 | ustępy cięte co N znaków | `index.py:185` | końcówki PESEL-i w indeksie | `dokumenty rag`, „Podział” | nie | małe | S |
| A87 | PESEL w komórce typu data w ostrzeżeniu openpyxl | `docs/extract.py:377`; `docs/_xlsx.py:39` | numer na stderr lub w logu | `prywatnosc komunikaty` | nie | małe | S |
| A89 | wyjątek niesie przyczynę z wartością | `index.py:268`; `turn.py:219`; `docs/_segments.py:122` | `logger.exception` zapisze dane | jw., kolumna „łańcuch” | nie | średnie | S |
| A90 | `repr` wyników zawiera oryginały | `types.py:61`; `index.py:52`; `:117`; `report.py:45` | `logger.info(result)` zapisze dane | jw., lista „repr” | nie | małe | S |
| A91 | nazwa pliku w logu INFO | `docs/extract.py:147`; `:303` | nazwisko z nazwy pliku w logu | jw., „w nazwie pliku” | nie | małe | S |
| A93 | przykład z README zapisuje raport z prawami 644 | `README.md:996`; `report.py:12` | oryginały czytelne dla innych kont | `prywatnosc raport` | nie | małe | S |
| A30 | czas kwadratowy względem liczby osób | `_known_parts.py:212`; `pipeline.py:213`; `:246` | 2000 osób w 74 KB: 7-10 s | `niezmienniki wzrost` | nie | średnie | M |
| A122 | README zaniża pamięć ze spaCy | `README.md:694`; `guards/ner.py:53` | kontener 512 MB padnie na tekście 100 KB (636 MB) | `wydajnosc kawalek` | nie | średnie | S |
| A32 | `mappings[i]` nie odtwarza ustępu dokładnie | `index.py:386`; `README.md:438` | „Jana Kowalskiego” wraca w mianowniku | `niezmienniki proby`, A32 | nie | średnie | M |
| A33 | równoległe wywołania jednej rozmowy | `__init__.py:327` | wraca cudze nazwisko | `niezmienniki proby`, A33 | nie | małe | S |
| A35 | urwane emoji, `1e999`, głęboki JSON z narzędzia | `turn.py:641` | awaria albo niepoprawny JSON | `niezmienniki proby`, A35 | nie | małe | M |
| A60 | token przekręcony przez model ginie po cichu | `stream_restore.py:150`; `output_sweep.py:148` | użytkownik widzi token, `sweep` milczy | `strumien tokeny`: 20 zapisów | nie | średnie | M |
| A64 | `sweep` zgłasza dane samej rozmowy | `output_sweep.py:151` | „Panie Janie” jako fałszywy alarm | `strumien kontrola`: dziś 11 z 15 | nie | średnie | M |
| A66 | odtworzenie w tekście JSON psuje JSON | `turn.py:301`; `:319`; `:334` | narzędzie nie wczyta argumentów | `strumien tura`, „z cudzysłowem” | nie | małe | M |
| A105 | brak testu wspólnego mapowania plików DOCX | `docs/_segments.py:94` | błąd podmieniłby osoby niezauważony | mutacja z ZNALEZISKA: test ma paść | nie | małe | S |
| A106 | brak testu wyniku-listy w Responses API | `gateway/payloads.py:707` | wynik narzędzia mógłby zniknąć | mutacja, jw. | nie | małe | S |
| A108 | 16% zepsutych warunków bez reakcji testów (`docs` 31%) | `docs/mask.py:228` | pokrycie 98% zawyża obraz | `mutanty_audytu.py`; liczby z R08 | nie | małe | L |
| A109 | CI nie instaluje extra `arbiter` | `.github/workflows/ci.yml`; `guards/_fastpdn.py:201` | psuje się bez wiedzy CI | zadanie CI z `[dev,arbiter]` | nie | małe | M |
| A110 | publikacja w PyPI nie czeka na testy | `.github/workflows/release.yml:47` | zepsutej wersji nie da się podmienić | `needs:` obejmuje testy | nie | małe | S |

## 5. Waga C (58)

Żadnej z tych pozycji nie naprawiono.

| ID | Co | Gdzie | Skutek dla użytkownika | Jak sprawdzić | W gałęzi | Ryzyko | Czas |
|---|---|---|---|---|---|---|---|
| A03 | sprzeczny opis wątków i spaCy | `__init__.py:328`; `README.md:686` | niepewność przy wdrożeniu | przeczytać oba miejsca | nie | małe | S |
| A04 | `forget()` pomija bufor `_forms` | `output_sweep.py:79` | nazwiska zostają w pamięci | `_forms.cache_info()` = 0 | nie | małe | S |
| A05 | globalny logger `pypdf` na ERROR | `docs/extract.py:294` | cichną logi aplikacji | poziom przed i po | nie | małe | S |
| A06 | `--mapping` zapisywany w miejscu | `__main__.py:737` | pełny dysk niszczy mapowanie | `ulimit -f 0` | nie | małe | S |
| A07 | `lxml` niezadeklarowane | `docs/_docx.py:95` | ryzyko przy zmianie python-docx | metadane pakietu | nie | małe | S |
| A08 | README bez 6 opcji bramki i 19 typów | `README.md:574`; `:824` | opcji trzeba szukać w `-h` | porównać z `-h` | nie | małe | S |
| A19 | IBAN z cyrylicką literą | `_matching.py:232`; `_view.py:58` | jawny przy pierwszym użyciu | `proby proby`: A19 | nie | średnie | M |
| A20 | encje HTML, `%40`, `\xNN` | `_view.py:41` | e-mail i nazwisko jawne | `proby proby`: A20 | nie | średnie | M |
| A24 | NIP i telefon w środku haszy | `guards/recognizers_pl.py:829`; `:903` | zepsuty hash w kodzie | `proby proby`: A24 | nie | średnie | M |
| A25 | „10-200 sztuk” jako kod, „1.2.3.4” jako IP | `guards/recognizers_pl.py:914`; `:915`; `:987`; `:289` | zbędne tokeny | `proby proby`: A25 | nie | średnie | M |
| A26 | SKU jako paszport, EAN jako karta | `guards/recognizers_pl.py:855`; `:886` | zbędne tokeny | `proby proby`: A26 | nie | średnie | S |
| A27 | „Pan Młody”, ZUS, kraje maskowane | `guards/names_pl.py:1231`; `guards/company_pl.py:180` | zbędne tokeny | `proby proby`: A27 | nie | średnie | M |
| A28 | THREAT_MODEL inaczej niż kod o błędnej cyfrze | `docs/THREAT_MODEL.md:62` | mylny opis ochrony | „PESEL: ” z błędną cyfrą | nie | małe | S |
| A34 | strumień wzięty przed maskowaniem | `stream_restore.py:168` | długi token zostaje | `niezmienniki proby`, A34 | nie | małe | S |
| A36 | zły typ argumentu daje `AttributeError` | `pipeline.py:381`; `:639`; `turn.py:189` | niejasny błąd | `niezmienniki proby`, A36 | nie | małe | S |
| A37 | wynik zależy od pamięci podręcznej | `guards/ner.py:1215` | czasem więcej tokenów | `niezmienniki pamiec` | nie | małe | S |
| A38 | dwa tokeny tej samej osoby po twardej spacji | `pipeline.py:271` | mylące dla modelu, bez wycieku | `niezmienniki losowe 11` | nie | średnie | M |
| A50 | parametry adresu i `%0A` w logu | `gateway/app.py:341`; `gateway/__main__.py:349` | klucz w logu, fałszywy wiersz | `bramka serwer` | nie | małe | S |
| A51 | `NaN`, połówka emoji, polski nagłówek dają gołe 500 | `gateway/app.py:338`; `:485`; `:824` | SDK nie odczyta błędu | `bramka bledy` | nie | małe | S |
| A52 | `api-key` klienta i nagłówki połączenia idą dalej | `gateway/app.py:66`; `:72` | klucz klienta u dostawcy | `bramka naglowki` | nie | małe | S |
| A53 | `Host` niesprawdzany | `gateway/app.py:290` | z A41 groźne bez klucza bramki | `bramka sciezki` | nie | średnie | S |
| A54 | brak limitu czasu i połączeń | `gateway/app.py:574` | 200 wiszących żądań | `bramka serwer` | nie | średnie | M |
| A55 | zerwany strumień bez błędu, nietypowe zdarzenia | `gateway/app.py:472`; `:943` | ucięta odpowiedź wygląda na pełną | `bramka strumien` | nie | średnie | M |
| A56 | parametry adresu gubione | `gateway/app.py:423`; `:485` | `?api-version=` nie działa | `bramka sciezki` | nie | małe | S |
| A57 | błąd dostawcy z kluczem operatora wraca do klienta | `gateway/app.py:1059` | wyciek klucza, gdy dostawca go cytuje | `bramka naglowki` | nie | małe | S |
| A58 | obraz: stały port `HEALTHCHECK`, brak przypięć | `Dockerfile:18`; `:23`; `:29` | „unhealthy” po `--port` | przeczytać plik | nie | małe | S |
| A63 | `leaked_tokens` pomija powtórzony klucz, `bytes`, zbiory | `leaks.py:118`; `:156` | luka ostatniej kontroli | `strumien przecieki` | nie | małe | S |
| A67 | odpowiedź ucięta w tokenie i wznowiona | `turn.py:329` | rozcięty token | `strumien tura`, „wznowienie” | nie | małe | S |
| A68 | `drop` zostawia `content: []`, `default` nie działa w głąb | `turn.py:400` | możliwa odmowa dostawcy, `TypeError` | `strumien tura` | nie | małe | S |
| A69 | token z długim dopiskiem nie wraca w strumieniu | `stream_restore.py:186` | różnica między trybami | `strumien podzialy`: 0 różnic | nie | małe | S |
| A70 | `unknown_tokens` może nieść wartość | `output_sweep.py:150`; `:152` | numer w logu aplikacji | `strumien kontrola` | nie | małe | S |
| A84 | PDF z połówką emoji kończy się surowym wyjątkiem | `docs/mask.py:317` | niejasny błąd | `dokumenty wrogie` | nie | małe | S |
| A85 | dwa dokumenty Haystacka z jednym `id` | `integrations/haystack.py:573` | jeden nadpisuje drugi | `dokumenty rag` | nie | średnie | S |
| A86 | numer w encji DTD w DOCX | `docs/_docx.py:98`; `:200` | jawny w kopii; Word tak nie zapisuje | `dokumenty wrogie` | nie | małe | S |
| A95 | raport zawsze z oryginałami | `report.py:82`; `:101` | ewidencja niesie dane | parametr w sygnaturze | nie | małe | S |
| A96 | połówka emoji: wyjątek z wartością w `repr` | `keyfile.py:172`; `pseudonyms.py:190` | wartość w logu | `prywatnosc komunikaty` | nie | małe | S |
| A97 | klucz bez losowości przyjmowany | `pseudonyms.py:89` | słabe tokeny | `prywatnosc pseudonimy` | nie | małe | S |
| A98 | hasło jednoznakowe przyjmowane | `keyfile.py:183` | PIN do złamania w ok. 20 min | `prywatnosc klucz` | nie | małe | S |
| A99 | `digits=6` bez opisu ryzyka | `pseudonyms.py:43` | 39% szans kolizji przy 1000 wartości | `prywatnosc pseudonimy` | nie | małe | S |
| A100 | skrót SHA-256 tekstu po `forget()` | `guards/ner.py:1138`; `guards/arbiter.py:333` | krótki tekst do odgadnięcia | `prywatnosc czas` | nie | małe | S |
| A101 | hasło z `--upstream` w banerze i `repr` | `gateway/__main__.py:337`; `gateway/app.py:141` | sekret na stderr | `prywatnosc polityka` | nie | małe | S |
| A102 | tekst z argumentu CLI na liście procesów | `__main__.py:646`; `README.md:171` | widoczny dla innych kont | `prywatnosc klucz` | nie | małe | S |
| A103 | awaria sędziego bez wpisu w logu | `pipeline.py:881` | nikt nie wie o słabszym trybie | `prywatnosc polityka` | nie | małe | S |
| A104 | `save_mapping` zastępuje dowiązanie | `keyfile.py:274` | stary plik z mapowaniem zostaje | `prywatnosc klucz` | nie | małe | S |
| A107 | brak testu, kto zamyka klienta sędziego | `judge/ollama.py:67`; `judge/remote.py:75` | regres niezauważony | mutacja warunku | nie | małe | S |
| A111 | koło budowane z prawem publikacji | `.github/workflows/release.yml:56`; `:65` | przejęte `build` mogłoby publikować | osobne zadania | nie | małe | S |
| A112 | CI bez przebiegu cyklicznego | `.github/workflows/ci.yml:3` | psujące zależności wychodzą późno | `schedule` w `on:` | nie | małe | S |
| A113 | `docs`, bramka, Haystack w CI tylko na 3.12, Linux | `.github/workflows/ci.yml:56`; `:85`; `:108` | regres na 3.11, 3.13, Windows | macierz CI | nie | małe | M |
| A114 | sdist bez `README.pl.md` | `MANIFEST.in:1` | testy z sdist padają | `pytest` z sdist | nie | małe | S |
| A115 | test warstw nie widzi części importów | `tests/test_layering.py:41`; `:92` | łapie to dopiero zadanie `package` | import w podprocesie | nie | małe | S |
| A116 | README: „pięć punktów” zamiast sześciu | `README.md:104`; `README.pl.md:108` | zaniżony wynik | (3765-3456)/5255 | nie | małe | S |
| A117 | dwie zmiany bez wpisu w CHANGELOG | `CHANGELOG.md` | nieopisane 400 i odmowa startu | `git show 9884d15 48cf1dc` | nie | małe | S |
| A118 | CONTRIBUTING nie mówi o pominiętych testach | `CONTRIBUTING.md:9` | fałszywe „zielone” lokalnie | porównać extras | nie | małe | S |
| A123 | kontrola po trafieniu szuka osobno dla tokenu | `leaks.py:167` | odmowa wysyłki trwa ok. 2,9 s | `wydajnosc rozmowa` | nie | małe | M |
| A124 | reguły bez trafień to 87% czasu wzorców | `guards/international.py:786` | 6-15% czasu do zyskania | `wydajnosc prototypy` | nie | średnie | M |
| A125 | żaden benchmark nie mierzy czasu | `tests/test_recognizers_pl.py:157` | A119 przeszło niezauważone | benchmark czasu | nie | małe | M |
| A134 | wzorzec odpowiedzi (`guided_regex`, `pattern`) jawny | `gateway/payloads.py:57` | celowe, README ostrzega | `weryfikacja A40` | celowo | średnie | - |
| A135 | **nowe w R13:** koszt naprawy A40 przy tablicach w nieznanym polu | `gateway/payloads.py:760` | 9 MB: 6,7 s zamiast 1,1 s, tyle czekają inni | `bramka pamiec` | nie | średnie | M |

## 6. Odrzucone i sprostowane

**Odrzucone:**

- **A88, połowa o `guards=[]`**: odrzucone, bo pusta lista detektorów nie znaczy „nic nie maskuj”. Maskuje wartości z podanego
  mapowania i tak używają jej trzy testy. Docstring teraz to mówi.

**Twierdzenia z wcześniejszych rund, które okazały się nieprawdą:**

- **R03: „pozostałe 37 wzorców rośnie liniowo”**: nie, R09 znalazła wśród wzorców etykiet czas kwadratowy (A120) i wykładniczy (A119).
- **R10: „A71, A40, A09, A61 i A59 naprawione”**: tylko dla sprawdzonych zapisów. R12 obeszła wszystkie pięć i domknęła je jako
  A126, A128, A129, A130 i A131.
- **R11: „testy A22 pilnują, żeby niczego nie ubyło”**: nie, naprawa sama wprowadziła wyciek (A132).
- **R04, A51: „900 poziomów zagnieżdżenia daje 500”**: na tej gałęzi takie `metadata` przechodzi. Reszta A51 nadal występuje.
- **R12: „czas bez pogorszenia”**: prawda dla zwykłych tekstów, nie dla wielkich tablic w nieznanym polu (A135).

## 7. Czego nie sprawdziłem

**W całym audycie:**

- Prawdziwych dokumentów użytkowników i plików zapisanych przez Worda lub Excela. Wszystkie próbki powstały w kodzie, więc nie wiem,
  jak często te zapisy trafiają się w praktyce; wagi opierają się na ocenie.
- Prawdziwych modeli i dostawców (OpenAI, Anthropic, vLLM): kształt pól znam z dokumentacji, odpowiedzi udawała atrapa.
- Bramki pod prawdziwym obciążeniem. Najdłuższa próba to 1000 żądań na jednej maszynie, z samymi regułami.
- OCR z prawdziwym tesseractem, bo nie ma go na tej maszynie. Jeden test jest z tego powodu pominięty.
- Arbitra z modelem FastPDN i prawdziwych sędziów. Mogą domykać część luk w nazwiskach.
- Windowsa i macOS: wydajności, praw plików i blokad. Na Pythonie 3.11 i 3.13 sprawdzono tylko kod z `main`, nie naprawy.
- Zbiorów zewnętrznych (`run_external.py`: OpenPII, KPWr, TERYT), bo wymagają pobrania danych. **Wpływ napraw na nie jest nieznany.**
- Obrazu Dockera, `docker compose`, prawdziwych przebiegów GitHub Actions i podatności zależności.
- Kryptografii samych bibliotek. Sprawdzono tylko sposób ich użycia.

**W R13, czyli pozycje przepisane z wcześniejszych rund bez ponownego pomiaru:**

- A108: pełny przebieg mutacji. Powtórzono pięć zepsutych warunków (A105, A106, dwa w A107, A108) na odpowiednich plikach testów i
  nadal żaden test nie reaguje.
- A124 (udział reguł w czasie), A113 i A114 (instalacja z koła i sdist; `MANIFEST.in` nadal pomija plik), A117 (historia CHANGELOG).
- Pozycji z samego czytania kodu lub konfiguracji (A03, A58, A95, A109-A112, A118, A125) nie da się odtworzyć uruchomieniem.

## 8. Co jest już dobre i czego nie ruszać

- **Odtwarzanie w strumieniu.** 13 839 podziałów 17 odpowiedzi: różnice tylko w dwóch, z nienaturalnie długim dopiskiem (A69). Bufor nie
  rośnie, a 10 000 dopasowań w jednym tekście wraca co do znaku. Nie przepisywać.
- **Przydział tokenów.** Token nigdy nie zmienia wartości, numeracja jest powtarzalna między procesami, a wspólny `Anonymizer` w 8 wątkach
  nie pomieszał żadnej z 200 rozmów.
- **Izolacja klientów w bramce.** 1000 żądań po 20 naraz bez jednej cudzej odpowiedzi; pamięć nie rośnie; obce strony, obrazy i nieznane
  adresy POST są odrzucane.
- **Plik klucza i pseudonimy.** Argon2id i AES-256-GCM użyte poprawnie, sól i nonce nowe przy każdym zapisie, prawa 600, klucza nie da się
  przypadkiem wypisać ani skopiować. Rozróżnianie złego hasła od uszkodzonego pliku jest celowe i nieszkodliwe.
- **Ochrona przed wrogimi plikami.** Bomby ZIP, encje XML i odczyt cudzych plików przez XML są zatrzymywane. Wyjątkiem są A78, A79 i A86.
- **Rdzeń bez zależności** i import w 0,2 s. Wzorce kompilują się raz, przy imporcie; przeniesienie tego na pierwszy tekst nic nie da.
- **Reguły jako osobne, nazwane wzorce.** Łączenie ich w jeden przyspieszyłoby niewiele, a błąd w takim wzorcu to wyciek.
- **Model spaCy `pl_core_news_md`.** Zajmuje 61% czasu, ale filtr ML jest uczony na jego wektorach; zamiana to zmiana jakości.
- **Celowe kompromisy.** Goły numer 9 cyfr jest telefonem, a wzorzec odpowiedzi (A134) przechodzi bez maskowania. Nie „naprawiać” bez
  decyzji właściciela.

## 9. Pierwsze 5 rzeczy do zrobienia

1. **Wydać to, co jest na gałęzi**, a przedtem uzależnić publikację w PyPI od testów (A110). Naprawy zamykają
   najgroźniejsze wycieki i awarię z części 3.
2. **Domknąć bramkę: A41, A44, A49.** Trzy małe zmiany. Pierwsza daje dziś klientowi odczyt dowolnego adresu u dostawcy z kluczem
   operatora, trzecia pisze hasło do logu przy każdym żądaniu.
3. **Arkusze i RAG: A75, A82.** Daty urodzenia i PESEL-e roczników 2000-2009 wychodzą jawnie ze zwykłego arkusza, a nazwisko i data
   z `meta` trafiają do bazy dokumentów.
4. **Etykiety: A12 i A13, potem A10, A11, A16.** Miejsce na klucz jako etykietę już jest (`_label_of` w `turn.py`). Każdą zmianę mierzyć
   `run.py --ner`, `run_agent.py --ner` i zbiorami zewnętrznymi.
5. **DOCX i XLSX: A72, A73, A78.** Zamiast listy miejsc czytanych lista dozwolonych; reszta maskowana, usuwana albo odmowa. Do tego czasu
   poprawić `docs/THREAT_MODEL.md:118`, bo obiecuje maskowanie każdego tekstu.

## 10. Proponowana kolejność wydań

Zgodnie z `CONTRIBUTING.md` poprawki idą pod trzecim numerem, także gdy zmieniają to, co jest maskowane.

| Wydanie | Zawartość | Uwagi |
|---|---|---|
| `0.5.3` | sama ta gałąź, po A110 | opis zmian jest już w `CHANGELOG.md`, w `[Unreleased]`; numeru wersji nie podniesiono |
| `0.5.4` | bramka i logi: A41, A44, A49, A01, A53, A87, A89-A91, A93; dane: A75, A82; opis: A65, A33, A122 | głównie małe zmiany |
| `0.5.5` | wykrywanie: A12, A13, A10, A11, A16, A29, A14, A21 | dopiero po pomiarze na zbiorach zewnętrznych |
| `0.6.0` | A72, A73, A74, A78, A94 | zaczną odrzucać pliki lub ustawienia, które dziś przechodzą, stąd drugi numer |

**Co powiedzieć użytkownikom przy `0.5.3`:** liczba-identyfikator w wyniku narzędzia staje się tekstem (`"<PESEL_1>"`), pliki Strict są
odrzucane, `enabled_entities` zgłasza `ValueError` dla listy bez żadnego typu, a telefon bez etykiety tuż przed „zł” jest czytany jako kwota.

## 11. Stan gałęzi

| Sprawdzenie | `main` | Gałąź |
|---|---|---|
| `ruff check .`, `ruff format --check .`, `mypy polanon` | czysto | czysto |
| `pytest` | 3903 przeszły, 1 pominięty | 4156 przeszło, 1 pominięty |
| Pokrycie (próg 90%) | 98% | 98% |
| `run.py --ner` / `run.py` | 188 / 177 ze 190, nadmiarowych 6 / 0 | tyle samo |
| `run_agent.py --ner` / `run_agent.py` | 2 / 28 jawnych z 284 | tyle samo |

Szczegóły rund: [mapa](01-mapa.md), [wykrywanie](02-wykrywanie.md), [rdzeń](03-rdzen.md), [bramka](04-bramka.md),
[strumień](05-strumien.md), [dokumenty](06-dokumenty.md), [prywatność](07-prywatnosc.md), [jakość](08-jakosc.md),
[wydajność](09-wydajnosc.md), [naprawy A](10-naprawy-a.md), [naprawy B](11-naprawy-b.md), [weryfikacja](12-weryfikacja.md).

## 12. Druga partia (R14-R16)

Stan po R17, czyli po weryfikacji: [17-weryfikacja.md](17-weryfikacja.md).

### Liczby

| | A | B | C | Razem |
|---|---|---|---|---|
| Znaleziska po R13 | 20 | 57 | 58 | 135 |
| Znaleziska teraz | 22 | 63 | 69 | 154 |
| Zamknięte | 14 | 24 | 8 | 46 |
| Naprawione częściowo (A22, A39) | 0 | 2 | 0 | 2 |
| Otwarte | 8 | 37 | 61 | 106 |

Dziewiętnaście nowych pozycji to A136-A142 z R14-R16 i A143-A154 z R17. Każda występuje też na `main`. Jedna z nich, A138, jest
już zamknięta.

### Co zamknięte

| Runda | Pozycje | Co zmienia dla użytkownika |
|---|---|---|
| R14 bramka | A01, A41, A44, A46, A47, A49, A52, A53, A57, A101 | klient nie wyjdzie poza `/v1/models`, nie dostanie cudzych ciasteczek ani hasła z logu; rozłączony strumień przestaje kosztować |
| R15 arkusze i RAG | A75, A78, A79, A80, A82, A83, A84, A85, A87 | data urodzenia i PESEL bez zera w XLSX są maskowane; `meta` w Haystacku czytane pod nazwą pola |
| R16 pliki Office | A28, A72, A73, A74, A86, A138 | kopia DOCX i XLSX zawiera tylko to, co było czytane, albo jest odmowa |

R17 potwierdziła 13 z tych 25 bez zastrzeżeń. Dla 12 pozostałych znalazła inny zapis, który dalej przechodzi: A49, A52, A57,
A72, A73, A75, A78, A80, A82, A83, A86, A101. Zostają zamknięte, bo opisany w nich zapis jest naprawiony, a reszta ma własne numery.

### Co nowe i otwarte

| ID | Waga | Co | Ryzyko | Czas |
|---|---|---|---|---|
| A137 | A | PESEL bez zera na początku w CSV, JSON, tekście w XLSX i w `meta` | średnie | M |
| A143 | A | data urodzenia pod zawiniętym lub dwupoziomowym nagłówkiem i w tabeli z jedną kolumną | średnie | M |
| A139 | B | komórki wypełnione przez formułę tablicową zachowują kawałki wartości | małe | S |
| A144 | B | PESEL po jednej cyfrze w komórkach | średnie | M |
| A145 | B | limity pamięci i czasu do obejścia plikiem 4-105 KB | małe | S |
| A150 | B | `meta`: `numpy.int64`, `Decimal`, bajty | małe | S |
| A151 | B | `customXml`: znaczenie w nazwie znacznika | średnie | M |
| A136 | C | rozłączony klient bez strumienia nie przerywa pracy dostawcy | średnie | S |
| A140 | C | kształty i pola tekstowe znikają z kopii arkusza bez ostrzeżenia | małe | S |
| A141 | C | wartość udająca znacznik w DOCX; celowe, opisane | średnie | - |
| A142 | C | data w kodzie formuły lub jako liczba dni | średnie | M |
| A146 | C | encja DTD poza zasięgiem licznika | małe | S |
| A147 | C | klucz operatora w błędzie wysłanym z kodem 200 | małe | S |
| A148 | C | kawałek hasła w wyjątku, klucz z `?key=` w banerze | małe | S |
| A149 | C | `OpenAI-Api-Key` i `Anthropic-Api-Key` idą dalej | małe | S |
| A152 | C | numer sklejany lub zapisany nietypowo w formule i formacie | małe | M |
| A153 | C | JSON z rekordem w każdym wierszu niepoprawny po masce | małe | S |
| A154 | C | ustępy nie po kolei albo krótsze niż 40 znaków | małe | S |

### Co zostaje z pierwszej partii

- **Waga A:** A10, A11, A12, A13, A16, A29. Wszystkie dotyczą wykrywania i wymagają pomiaru na zbiorach zewnętrznych.
- **Waga B:** 32 pozycje z części 4, w tym A110 (publikacja nie czeka na testy), A42 i A43 (bramka), A89-A91 (dane w logach).
- **Do sprawdzenia ręcznie:** kopie w prawdziwym Wordzie i Excelu, zwłaszcza po R16. Bez tego nie wydawać zmian w plikach Office.

### Poprzeczka: R13 i teraz

`[odtworzone]` `docs/audyt/poprzeczka.sh` w czystym worktree na `253af1b`, kod wyjścia 0. Późniejsze commity zmieniają tylko
`docs/audyt/`.

| Sprawdzenie | R13 | R16 | R17 |
|---|---|---|---|
| `ruff check .`, `ruff format --check .` | czysto | czysto | czysto |
| `mypy polanon` | czysto, 62 pliki | czysto, 66 plików | czysto, 66 plików |
| `pytest` | 4156, 1 pominięty | 4356, 1 pominięty | 4356, 1 pominięty (brak `tesseract`) |
| Pokrycie bez `polanon/docs` (próg 90%) | 98% | 98% | 98% (8123 instrukcje, 121 pominiętych) |
| Pokrycie `polanon/docs` | nie podano | 96% | 96% (2050 instrukcji, 59 pominiętych) |
| `run.py --ner` | 188 ze 190, 6 nadmiarowych | nie podano | 188 ze 190, 6 nadmiarowych |

### Proponowana kolejność wydań

Zastępuje część 10. R14 i R16 odrzucają pliki i wywołania, które wcześniej przechodziły, więc według `CONTRIBUTING.md` cała gałąź
to drugi numer, a nie `0.5.3`. Numeru wersji nie podniesiono.

| Wydanie | Zawartość | Warunek |
|---|---|---|
| `0.6.0` | ta gałąź oraz A143, A137, A145, A110 | kopie otwarte ręcznie w Wordzie i Excelu |
| `0.6.1` | małe domknięcia: A147, A148, A149, A150, A146, A153, A139; logi: A89-A91, A93; opis: A154, A65, A33, A122 | - |
| `0.6.2` | bramka: A42, A43, A48, A94, A136; pliki: A144, A151, A152, A140, A76, A77 | - |
| `0.7.0` albo `0.6.3` | wykrywanie: A12, A13, A10, A11, A16, A29, A14, A21 | pomiar na zbiorach zewnętrznych; drugi numer tylko wtedy, gdy zmieni się publiczne API |

A143 i A137 powinny wejść przed wydaniem, bo `CHANGELOG.md` i README zapowiadają maskowanie daty pod nagłówkiem i PESEL-u bez zera.
Jeśli wydanie ma wyjść bez nich, trzeba w obu miejscach dopisać wyjątki.

**Co powiedzieć użytkownikom przy `0.6.0`, poza uwagami z części 10:** nagłówki spoza listy wymagają `--pass-header`; bramka bez klucza
pod publiczną nazwą odpowiada 403; DOCX z `altChunk` i pliki Office z DTD są odrzucane; kopia XLSM nie ma makr; nazwy arkuszy,
tabel i komórek mogą się zmienić.

Szczegóły rund: [naprawy C](14-naprawy-c.md), [naprawy D](15-naprawy-d.md), [naprawy E](16-naprawy-e.md),
[weryfikacja](17-weryfikacja.md).

## 13. Trzecia partia (R18-R23)

Stan po R23, czyli po niezależnej weryfikacji: [23-weryfikacja3.md](23-weryfikacja3.md). Sha każdej naprawy stoją w
[ZNALEZISKA.md](ZNALEZISKA.md).

### Co zamknięte

| Runda | Pozycje | Co zmienia dla użytkownika |
|---|---|---|
| R18 wykrywanie | A10-A18, A21, A143 | daty urodzenia, dowody, adresy i nazwiska w zwykłych zapisach oraz pod nazwą pola |
| R19 tura i rdzeń | A04, A29, A32-A35, A39, A60, A62, A64-A70, A154 (część), A160 | poprawny JSON po odtworzeniu, wątki, przekręcone tokeny |
| R20 bramka | A42, A43, A48, A50, A51, A54-A56, A58, A135, A136, A147-A149, A161, A163 | nieznane pola nie wychodzą, limity czasu i rozmiaru |
| R21 dokumenty | A76, A77, A81, A137, A139-A142, A144-A146, A150-A153, A164 | PDF i DOCX czytane w całości, PESEL bez zera w plikach |
| R22 prywatność | A89-A100, A102-A104 | brak wartości w logach, wyjątkach i `repr` |
| R23 poprawki | A169-A181 | inne zapisy tych samych danych; A176 cofa regres z R20 |

### Co zostaje

- **Waga A:** z pozycji sprawdzonych w R23 żadna nie jest otwarta w opisanym zapisie. Nowe zapisy, które dalej przechodzą, mają numery wagi B.
- **Waga B, nowe:** A197 (rzadsze zapisy w znacznikach i SQL). Z wcześniejszych: A110 (publikacja nie czeka na testy),
  A168 (słownik spaCy w pamięci).
- **Waga C, nowe:** A198-A202.
- Po R23 zamknięto A155, A156, A182 i A184: [24-naprawy-k.md](24-naprawy-k.md),
  A157, A183, A185 i A196: [25-naprawy-l.md](25-naprawy-l.md),
  A165, A186, A187, A188 i A192: [26-naprawy-m.md](26-naprawy-m.md),
  oraz A158, A162, A189, A190 i A191: [27-naprawy-n.md](27-naprawy-n.md), i A193, A194 i A195: [35-naprawy-o.md](35-naprawy-o.md). A166 i A167 odrzucono z uzasadnieniem.
- Pozycje pierwszej i drugiej partii bez dopisku „naprawione” w ZNALEZISKA.md pozostają otwarte.

### Czego nie sprawdziłem w tej partii

- Kopii w prawdziwym Wordzie i Excelu. Bez tego nie wydawać zmian w plikach Office.
- Prawdziwych dostawców i modeli: bramka była pytana tylko przez atrapę.
- Zbiorów zewnętrznych; wykrywanie zmierzono na `run.py` i `run_agent.py`.
- OCR z prawdziwym `tesseract`, którego na tej maszynie nie ma.
- Pełnego `wydajnosc_audytu.py` na końcowym kodzie; zmierzone części podaje [23-weryfikacja3.md](23-weryfikacja3.md).

## 14. Czwarta partia (R24-R28 i R35)

Stan po R28, czyli po niezależnej weryfikacji: [28-weryfikacja4.md](28-weryfikacja4.md).

### Co zamknięte

Sha napraw z R24-R27 i R35 stoją przy pozycjach w [ZNALEZISKA.md](ZNALEZISKA.md).

| Runda | Pozycje | Co zmienia dla użytkownika |
|---|---|---|
| [R24](24-naprawy-k.md) | A155, A156, A182, A184 | nazwiska w tabelach i odmianie, daty urodzenia w dalszych zapisach |
| [R25](25-naprawy-l.md) | A157, A183, A185, A196 | nazwiska w SQL i znacznikach, hasła w zwykłych zdaniach |
| [R26](26-naprawy-m.md) | A165, A186, A187, A188, A192 | PESEL bez zera na początku, przekręcone tokeny, ścisłe `leaked_tokens` i zdrobnienia w `sweep` |
| [R27](27-naprawy-n.md) | A158, A162, A189, A190, A191 | miasto bez dwukropka, stały token przy powtórce, klucz operatora, formuły w XLSX, ostrzeżenie o popularnym haśle |
| [R35](35-naprawy-o.md) | A193, A194, A195 | dwa dni ze wspólnym miesiącem, mniej zbędnych masek w tabelach bez nagłówka, rodziny w odmianie |
| R28, waga A | A203 `7e02ca2`, `d57d6e8` | `**Hasło:** Zima2026!` w Markdownie nie wychodzi jawnie |
| R28, waga B | A204 `bfe13ad`, A205 `7cadbb7`, A206 `dbf14b9`, A207 `3285702`, A212 `b30c9b7` i `2cda0c0` | „Marek Żółw”, daty, SQL, hasła; wynik narzędzia zostaje poprawnym JSON-em |
| R28, waga C | A208 `7cadbb7`, A209 i A210 `e9df9f4`, A211 `f4513b3` | miasto w liście pól, `<OSOBA:1>`, telefon z kropkami, klucz operatora |
| R30, waga B i C | A222-A227 `e85c5d2` | numery umów, klientów i dokumentów, adresy zagraniczne, SSN, KRS po nazwie rejestru; `run.py` 177 -> 182, ze spaCy 188 -> 189 ze 190 |

### Co zostaje

- **Waga A:** z pozycji sprawdzonych w R23 i R28 żadna nie jest otwarta w opisanym zapisie.
- **Waga B:** A213 (imię, które jest też słowem, przed nietypowym nazwiskiem, tylko bez modelu), A197 (rzadsze zapisy w znacznikach i SQL),
  A110 (publikacja nie czeka na testy), A228 (numer klienta pod kluczem w JSON-ie i w tabeli). A168 (słownik spaCy w pamięci) naprawiono w [R29](29-ulepszenia-wydajnosc.md).
- **Waga C:** A198-A202, A214-A217 A218-A221 z R29 oraz A229-A231 z R30.
- Pozycje pierwszej i drugiej partii bez dopisku „naprawione” w ZNALEZISKA.md pozostają otwarte. A166 i A167 odrzucono z uzasadnieniem.
- **Wydajność:** umowa 50 KB zajmuje ok. 405 ms wobec 363 ms w R09 (ok. 11% dłużej), z czego ok. 4 punkty przybyły od R24. Po R29: 403 -> 369 ms.

### Poprzeczka

Po R28: 5934 testy przeszły, 1 pominięty, pokrycie 98%, `ruff` i `mypy` czyste (kod `d57d6e8`).
Po R30: 6095 testów przeszło, 1 pominięty, pokrycie 98%, `ruff` i `mypy` czyste.

### Czego nie sprawdziłem w tej partii

- Kopii w prawdziwym Wordzie i Excelu. Bez tego nie wydawać zmian w plikach Office.
- Prawdziwych dostawców, modeli i `tesseract`.
- Zbiorów zewnętrznych, FastPDN, mutantów oraz Pythona 3.11 i 3.13.
- Części pamięciowych `strumien`, `bramka` i `niezmienniki`; pełna lista w [28-weryfikacja4.md](28-weryfikacja4.md).

## 15. Piąta partia (R29-R34)

Stan po R34, czyli po niezależnej weryfikacji: [34-weryfikacja5.md](34-weryfikacja5.md). Listy otwartych pozycji i kolejność wydań zastępuje [część 16](#16-szósta-partia-r36-r40).

### Hierarchia po R34 `[policzone]`

Według statusów w [ZNALEZISKA.md](ZNALEZISKA.md), 261 pozycji:

| | A | B | C | Razem |
|---|---|---|---|---|
| Wszystkie | 27 | 102 | 132 | 261 |
| Otwarte | **0** | **11** | **45** | 56 |

Zero otwartych A znaczy: żaden opisany zapis tej wagi już nie przecieka. Nie znaczy, że nie ma innych zapisów. Pozycje naprawione tylko w części, na przykład A18 i A22, są liczone jako zamknięte.

### Co zamknięte

| Runda | Pozycje i sha | Co zmienia dla użytkownika |
|---|---|---|
| [R29](29-ulepszenia-wydajnosc.md) | A168, A122, A123, A159, A124 i A154 (w części): `1c05903` | nazwiska nie zostają w pamięci spaCy; ok. 220 MB mniej RAM przy długim tekście; reguły szybsze o 8-15% na tekstach od 5 KB |
| [R30](30-ulepszenia-jakosc.md) | A222-A227: `e85c5d2` | numery umów, klientów i dokumentów, adresy zagraniczne; trzy nowe typy domyślnie włączone |
| [R31](31-ulepszenia-dokumentacja.md) | A232-A235 i A238 (opis): `3f49e1b`, `5428fb3` | pełne tabele opcji i typów, błędy mówią, co zrobić |
| [R32](32-ulepszenia-ci.md) | A109-A114, A118: `508edf3`; A239, A240: `7b95ba1` | nic nie wychodzi do PyPI przed testami |
| [R33](33-ulepszenia-api.md) | A243: `1b76d10`; A244-A249: `8500229` | `mask` i `restore` jednym wywołaniem, wywołania z 0.5.2 działają |

### Co zostaje, waga B

| ID | Co | Uwaga |
|---|---|---|
| A261 | kwadratowy czas reguły prawa jazdy, 32 KB to 4 s | **zrobić przed wydaniem**, mała zmiana |
| A260 | średnik na końcu wiersza CSV odsłania nazwisko i miasto | **zrobić przed wydaniem** |
| A255, A228 | częste zapisy numerów klienta i umowy, także pod kluczem w JSON-ie i w tabeli | zmierzyć nadmiar na agencie |
| A236 | literówka w `enabled_entities` po cichu wyłącza typ | decyzja właściciela: ostrzeżenie |
| A197, A213 | rzadsze zapisy w znacznikach i SQL; „Maja Żółw” bez modelu | |
| A30 | czas rośnie kwadratowo z liczbą osób | 2000 osób: 7 s w R03, 15-16 s w R34 na obciążonej maszynie |
| A105, A106, A108 | luki w testach, które wykazały mutanty | mutantów nie powtórzono |

### Co zostaje, waga C

- **Powstały w tej partii:** A253 i A254 (zbędne maski z R30, „Witam, NIP ...” to firma), A259 (kopia strażnika w trakcie czytania, R29).
- Wykrywanie: A19, A20, A24-A27, A198-A202, A214-A217, A229-A231, A256, A257.
- Rdzeń, indeks i czas: A03, A36, A37, A63, A125, A218-A221, A258.
- API, wiersz poleceń i paczka: A05-A07, A237, A242, A250-A252.
- Testy i opis: A107, A115-A117.

### Ryzyka przed wydaniem

1. **CI nie zostało uruchomione.** Zmiany w workflowach działają dopiero po `push`; Windows z pełnym zestawem dodatków pójdzie pierwszy raz.
2. **Nadmiar na zwykłych tekstach nie jest zmierzony.** Zestawy kontrolne są małe i mają tego samego autora co reguły; A253 przeszło przez nie niezauważone.
3. **Prawdziwe pliki i usługi:** kopie w Wordzie i Excelu, dostawcy, `tesseract`, FastPDN, zbiory zewnętrzne. Żadnego nie sprawdzono.
4. **Zgodność:** nowe typy maskują więcej, a własny strażnik z typem `NR_UMOWY`, `NR_KLIENTA` lub `NR_DOKUMENTU` zostanie odrzucony.

### Proponowana kolejność

| Krok | Zawartość |
|---|---|
| pull request | ta gałąź; poczekać na zielone CI, zwłaszcza Windows |
| przed `0.6.0` | A261, A260, A253, A254; ręcznie otwarte kopie DOCX i XLSX |
| `0.6.0` | cała gałąź; drugi numer, bo zmienia zachowanie i odrzuca część plików i ustawień |
| `0.6.x` | A255, A228, A236, A105, A106, potem reszta C |

### Poprzeczka

Po R34: 6232 testy przeszły, 1 pominięty, pokrycie 98%, `ruff` i `mypy` czyste. `main` = `v0.5.2`, bez nowych tagów, wersji nie podniesiono.

## 16. Szósta partia (R36-R40)

Stan na dziś, po niezależnej weryfikacji: [40-weryfikacja6.md](40-weryfikacja6.md). **Ta część zastępuje listy otwartych pozycji i kolejność wydań z części wcześniejszych.** Nowszą hierarchię ma [część 17](#17-siódma-partia-r41-i-r42).

### Hierarchia po R41 `[policzone]`

Według statusów w [ZNALEZISKA.md](ZNALEZISKA.md), 292 pozycje, po R41:

| | A | B | C | Razem |
|---|---|---|---|---|
| Wszystkie | 27 | 106 | 159 | 292 |
| Otwarte | **0** | **9** | **53** | 62 |

**Po R41 żadna pozycja wagi A nie jest otwarta. Wagi B jest otwartych 9:** A30, A105, A108, A213, A228, A236, A255, A260 i A287.

Liczone jak w części 15: pozycja naprawiona w części jest zamknięta, poza A36 i A255, których reszta jest na listach poniżej. Zero otwartych A dotyczy opisanych zapisów, nie wszystkich możliwych.

### Co zamknięte

| Runda | Pozycje i sha | Co zmienia dla użytkownika |
|---|---|---|
| [R36](36-ulepszenia-jakosc.md) | A256, A261 i część A255: `edffdb0`, `7283383` | dokumenty tożsamości w zdaniu, adresy z większości Europy, pisma spółek; reguła prawa jazdy nie zatrzymuje już procesu |
| [R37](37-ulepszenia-dx.md) | A267, A268: `f1eb5d9`; A269: `32c5814`, `2163188`; A270-A272: `585cc93`; A273: `2b10898` | każdy przykład z dokumentacji działa po skopiowaniu; błąd mówi, który detektor i który plik |
| [R38](38-ulepszenia-ci.md) | A277: `5225b4e`; A275, A276, A278, A279: `3100ef8` | koło bez dodatków sprawdzane na 3.11-3.13, haki równe poprzeczce |
| [R39](39-ulepszenia-api.md) | A280, A281: `4d05709`; A282, A283: `2afe90f` | jaśniejsze nazwy, stare działają z ostrzeżeniem |
| [R40](40-weryfikacja6.md) | A106: `2cda0c0` z R28 | status poprawiony: test już tego pilnuje |
| [R41](41-naprawy-p.md) | A197, A198, A288, A289: `24163a8` do `8b07b7e` | rzadsze zapisy w HTML-u, SQL-u i JSON-ie, encje, hasło z jednego słowa; A290 i A291 tolerowane |

Pozostałe commity tych rund, czyli testy, zbiory, przykłady i opisy:

- R36: `b79fa50`, `afbfa8d`, `98aaef0`.
- R37: `c1a392c`, `03bced8`, `0752789`, `22a6691`, `231030f`.
- R38: `607ec50`, `afd6430`.
- R39: `f4c617e`.

### Co zostaje, waga B

| ID | Co | Uwaga |
|---|---|---|
| A260 | średnik na końcu wiersza CSV odsłania nazwisko i miasto | **zrobić przed wydaniem** |
| A255, A228 | częste zapisy numerów klienta, umowy i polisy, także pod kluczem w JSON-ie i w tabeli | zmierzyć nadmiar na agencie |
| A105 | żaden test nie pilnuje wspólnego mapowania plików DOCX | mały test; zepsucie podstawia cudze nazwisko |
| A236 | literówka w `enabled_entities` po cichu wyłącza typ | decyzja właściciela, razem z A274 |
| A213 | „Maja Żółw” bez modelu | |
| A30 | czas rośnie kwadratowo z liczbą osób | |
| A108, A287 | część zepsutych warunków nie zatrzymuje testów, także w ostatniej kontroli `leaked_tokens` | mutanty w [40-weryfikacja6.md](40-weryfikacja6.md); luki dopisały naprawy z R10-R22 |

### Co zostaje, waga C

- **Nowe:** A262-A266 (rzadsze zapisy ze ślepego zbioru), A274, A284, A285 (maskowanie tekstów z danymi o 4-13% wolniejsze niż na `main`), A286 (test czasu pada na zajętej maszynie).
- Zbędne maski z R30: A253, A254. Kopia strażnika w trakcie czytania: A259.
- Wykrywanie: A19, A20, A24-A27, A199-A202, A214-A217, A229-A231, A257, A292.
- Rdzeń, indeks i czas: A03, A36, A37, A63, A125, A218-A221, A258.
- API, wiersz poleceń i paczka: A05-A07, A237, A242, A250-A252.
- Testy i opis: A107, A115-A117.

### Ryzyka przed wydaniem

1. **CI nie zostało uruchomione** na GitHubie, a na Windows nie uruchomiono niczego. A286 może tam dać fałszywy czerwony wynik.
2. **Nadmiar na zwykłych tekstach** mierzą tylko małe zbiory; „Witam, NIP ...” (A253) nadal daje `<FIRMA_1>`.
3. **Prawdziwe pliki i usługi:** Word, Excel, dostawcy, `tesseract`, FastPDN i zbiory zewnętrzne. Żadnego nie sprawdzono.
4. **Zgodność:** nowe typy maskują więcej, a `-W error::DeprecationWarning` zatrzyma kod ze starymi nazwami z R39.

### Czego nie sprawdziłem w tej partii

- CI na GitHubie, Windows, Dockera oraz Pythona 3.11 i 3.13. R38 i R39 podają, że na 3.11 i 3.13 testy przechodzą; R40 tego nie powtórzyła.
- Prawdziwych dostawców, Worda, Excela, `tesseract`, FastPDN, zbiorów zewnętrznych i Presidio.
- Skryptów `weryfikacja2`, `niezmienniki`, `bramka`, `dokumenty`, `strumien` i `prywatnosc` oraz części `wydajnosc` poza `pomiar`, `pamiec` i szczytem RSS.
- Które z ocalałych mutantów w `polanon/docs` są nieszkodliwe: szerszym zestawem testów potwierdzono tylko 20 z plików prywatności.

### Proponowana kolejność

| Krok | Zawartość |
|---|---|
| przed pull requestem | A286, żeby CI nie padało bez powodu |
| pull request | ta gałąź; poczekać na zielone CI, zwłaszcza Windows |
| przed `0.6.0` | A260, A253, A254, A105, A287; ręcznie otwarte kopie DOCX i XLSX |
| `0.6.0` | cała gałąź; drugi numer, bo zmienia zachowanie i odrzuca część plików i ustawień |
| `0.6.x` | A255, A228, A236, A285, potem reszta C |

### Poprzeczka

R40, kod `f4c617e`: 6475 testów przeszło, 1 pominięty (`tesseract`), pokrycie 98%, haki, `ruff` i `mypy` czyste. `main` = `v0.5.2`, bez nowych tagów, wersji nie podniesiono.
R40 przerwał limit czasu tuż przed commitem. R63 powtórzyła poprzeczkę na tym samym kodzie, z tym samym wynikiem, dopisała brakujące części raportu i zapisała całość `[odtworzone]`.

### Wszystkie rundy od R14

| Partia | Naprawy i ulepszenia | Weryfikacja |
|---|---|---|
| druga | [14](14-naprawy-c.md), [15](15-naprawy-d.md), [16](16-naprawy-e.md) | [17](17-weryfikacja.md) |
| trzecia | [18](18-naprawy-f.md), [19](19-naprawy-g.md), [20](20-naprawy-h.md), [21](21-naprawy-i.md), [22](22-naprawy-j.md) | [23](23-weryfikacja3.md) |
| czwarta | [24](24-naprawy-k.md), [25](25-naprawy-l.md), [26](26-naprawy-m.md), [27](27-naprawy-n.md), [35](35-naprawy-o.md) | [28](28-weryfikacja4.md) |
| piąta | [29](29-ulepszenia-wydajnosc.md), [30](30-ulepszenia-jakosc.md), [31](31-ulepszenia-dokumentacja.md), [32](32-ulepszenia-ci.md), [33](33-ulepszenia-api.md) | [34](34-weryfikacja5.md) |
| szósta | [36](36-ulepszenia-jakosc.md), [37](37-ulepszenia-dx.md), [38](38-ulepszenia-ci.md), [39](39-ulepszenia-api.md) | [40](40-weryfikacja6.md) |

## 17. Siódma partia (R41 i R42)

Stan na dziś, po niezależnej weryfikacji: [42-weryfikacja7.md](42-weryfikacja7.md). Naprawy: [41-naprawy-p.md](41-naprawy-p.md).

### Hierarchia po R42 `[policzone]`

Według statusów w [ZNALEZISKA.md](ZNALEZISKA.md), 300 pozycji, liczone jak w części 16:

| | A | B | C | Razem |
|---|---|---|---|---|
| Wszystkie | 28 | 109 | 163 | 300 |
| Otwarte | **0** | **9** | **55** | 64 |

**Żadna pozycja wagi A nie jest otwarta. Wagi B jest otwartych 9, więc nie zostają same pozycje tolerowane i ulepszenia:** A30, A105, A108, A213, A228, A236, A255, A260 i A287. To te same co po R41; żadnej z nich ta partia nie dotyczyła.

### Co zamknięte

| Runda | Pozycje i sha | Co zmienia dla użytkownika |
|---|---|---|
| R41 | A197: `24163a8`, `1afeb82`, `4ea4ae5`, `bb3773b`, `970bbe1`, `7bf80c7`, `cdcebb6`, `5a2afb1`, `c3201af`; A198: `842c464`, `8b07b7e`; A288: `581c0c0`; A289: `330e161` | rzadsze zapisy w HTML-u, SQL-u i JSON-ie, encje, hasło z jednego słowa |
| R42 | **A298 (A): `0f0febb`** | krótka wiadomość z długim ciągiem spacji nie zatrzymuje już procesu; na `main` tego błędu nie ma |
| R42 | A293, A294: `6cecbaa`; A295: `2d26ddc`; A296, A297: `11bb7e1` | zrzut `pg_dump`, więcej encji, hasło ze spacją w „…” |

### Co zostaje

- **Waga B:** tabela w [części 16](#co-zostaje-waga-b) obowiązuje bez zmian.
- **Waga C:** lista z części 16 oraz A299 (rzadsze jawne zapisy) i A300 (zbędne maski po „Hasło do ...:”).
- **Tolerowane w tej partii:** A290 i A291; dowody powtórzone, stan zgodny z opisem w `docs/THREAT_MODEL.md`.

### Ryzyka i kolejność

Ryzyka i kolejność z części 16 zostają. Dochodzi jedno: **po każdej zmianie reguł uruchamiać `wydajnosc wzorce`, a potem `wydajnosc ciagi`** (razem ok. 1,5 minuty). A298 rosło niezauważone przez kilkanaście rund, choć `ciagi` je pokazuje.

### Czego nie sprawdziłem w tej partii

- CI na GitHubie, Windows, Pythona 3.11 i 3.13, prawdziwych dostawców, Worda, Excela, `tesseract`, FastPDN i zbiorów zewnętrznych.
- Mutantów na liniach z R42 i nadmiaru na dużym zbiorze zwykłych plików.
- Prawdziwego zrzutu `pg_dump`; pełna lista w [42-weryfikacja7.md](42-weryfikacja7.md), część 7.

### Poprzeczka

Kod `0f0febb`: 6868 testów przeszło, 1 pominięty (`tesseract`), pokrycie 98%, haki, `ruff` i `mypy` czyste. `run.py --ner` bez zmian: 189 ze 190. `main` = `v0.5.2`, wersji nie podniesiono, niczego nie wypchnięto.

## 18. Ósma partia (R43)

Naprawy: [43-naprawy-q.md](43-naprawy-q.md). Niezależnej weryfikacji jeszcze nie było.

| | A | B | C | Razem |
|---|---|---|---|---|
| Wszystkie | 28 | 109 | 164 | 301 |
| Otwarte | **0** | **5** | **56** | 61 |

`[policzone]` z tabeli w części 17: zamknięte A30, A105, A108 i A213, doszło A301 (C).

- **Otwarte B:** A228, A236, A255, A260 i A287. Nie było ich w zakresie R43, więc cel „żadnej otwartej B” nie jest spełniony.
- A106, A109 i A110 były naprawione wcześniej; R43 potwierdziła to mutacjami i dopisała strażnika `twine check`.
- **A108 zamyka znalezione luki, nie zjawisko:** na świeżej próbie w `polanon/docs` przeżywa 18% mutantów (było 21%).
- Kod `f5f72ac`: 6967 testów przeszło, 1 pominięty (`tesseract`), pokrycie 98%. `run.py --ner` bez zmian: 189 ze 190. `main` = `v0.5.2`, niczego nie wypchnięto.

## 19. Dziewiąta partia (R44)

Naprawy: [44-naprawy-r.md](44-naprawy-r.md). Niezależnej weryfikacji jeszcze nie było.

| | A | B | C | Razem |
|---|---|---|---|---|
| Wszystkie | 28 | 110 | 165 | 303 |
| Otwarte | **0** | **5** | **47** | 52 |

`[policzone]` z tabeli w części 18: zamknięte A03, A19, A20, A24, A25, A26, A27, A200, A202 i A216, doszły A302 (B, naprawione) i A303 (C, otwarte).

- **Nadmiar w `proby` ze spaCy spadł z 21 do 6, jawne z 2 do 0**; `run.py --ner` bez zmian: 189 ze 190.
- **Granica się przesunęła:** częste kraje, maski podsieci i 127.0.0.1 wychodzą czytelnie, co opisuje `THREAT_MODEL.md`.
- Lista miast po „Miasto ...” była uzupełniona z pamięci i czeka na porównanie z rejestrem (A303).
- Poprzeczka na `f9bc786`: kod 0, 7123 testy, pokrycie 98%. `main` = `v0.5.2`, niczego nie wypchnięto.

## 20. Dziesiąta partia (R45 i R46)

Stan na dziś, po niezależnej weryfikacji R41-R45: [46-weryfikacja8.md](46-weryfikacja8.md). Naprawy: [45-naprawy-s.md](45-naprawy-s.md). **Ta część zastępuje listy otwartych pozycji i kolejność z części wcześniejszych.**

### Hierarchia na dziś `[policzone]`

Według statusów w [ZNALEZISKA.md](ZNALEZISKA.md), 319 pozycji. Naprawione w części liczą się jako zamknięte, poza A255.

| | A | B | C | Razem |
|---|---|---|---|---|
| Wszystkie | 28 | 113 | 178 | 319 |
| Otwarte | **0** | **5** | **43** | 48 |

**Żadna pozycja wagi A nie jest otwarta. Wagi B jest otwartych pięć, więc cel „żadnej otwartej A/B” nie jest spełniony.** Zero otwartych A dotyczy opisanych zapisów, nie wszystkich możliwych: R46 znalazła trzy nowe B w miejscach, które uchodziły za naprawione.

### Co domknięte od R41

| Runda | Pozycje i sha |
|---|---|
| [R41](41-naprawy-p.md) | A197: `24163a8`, `1afeb82`, `4ea4ae5`, `bb3773b`, `970bbe1`, `7bf80c7`, `cdcebb6`, `5a2afb1`, `c3201af`; A198: `842c464`, `8b07b7e`; A288: `581c0c0`; A289: `330e161` |
| [R42](42-weryfikacja7.md) | A298 (A): `0f0febb`; A293, A294: `6cecbaa`; A295: `2d26ddc`; A296, A297: `11bb7e1` |
| [R43](43-naprawy-q.md) | A213: `0d61505`, `f5f72ac`; A30: `ef48f29`; A105: `95c52c0`; A108: `4bb5361`, `8801b8b`, `5907402`; A107: `8801b8b`; A110, strażnik `twine check`: `0d64e64` |
| [R44](44-naprawy-r.md) | A24, A25, A26: `a864d6e`; A27: `de14dd3`; A19, A20, A302: `7fc6461`, `b1000df`, `f9d9aae`, `261584d`; A200, A202, A216: `cf60075`; A03: `7789ba7` |
| [R45](45-naprawy-s.md) | A215: `4da1719`; A201, A217: `71b1cfd`; A36, A199: `319833d`; A63, A214: `f6bfef1`; A05, A07: `7e80220`; A06: `cd54fff` |
| [R46](46-weryfikacja8.md) | A308-A314: `4ee9657`; A309, A315: `4ee9657`, `58d00ad`; A316: `58d00ad` |

### Co zostaje, waga B

| ID | Co | Czego trzeba |
|---|---|---|
| A260 | średnik na końcu wiersza CSV odsłania nazwisko i miasto | poprawki; **zrobić przed wydaniem** |
| A255, A228 | częste zapisy numerów klienta, umowy i polisy, także pod kluczem w JSON-ie | pomiaru nadmiaru na agencie |
| A236 | literówka w `enabled_entities` po cichu wyłącza typ | decyzji właściciela, razem z A274 |
| A287 | testy nie pilnują części warunków w `turn.py` i `keyfile.py`; opisany warunek w `leaks.py` jest już pilnowany | testów |

### Co zostaje, waga C i ulepszenia

- **Jawne, rzadkie zapisy:** A229, A257, A262-A265, A299, A301, A306, A307, A317, A318.
- **Zbędne maski:** A230, A231, A253, A254, A266, A292, A300, A303, A304, A319.
- **Indeks, model i czas:** A37, A218-A221, A258, A259, A285.
- **API, wiersz poleceń i paczka:** A237, A242, A250-A252, A274, A284.
- **Testy i opis:** A115-A117, A125, A286, A305.
- **Tolerowane z uzasadnieniem:** A290 i A291; dowody powtórzone, stan zgodny z `docs/THREAT_MODEL.md`.

### Ryzyka

1. **Każda runda napraw wnosiła regresy** (A298, A313, A314, A315). Po zmianie reguł uruchamiać `wydajnosc wzorce`, potem `wydajnosc ciagi`, ale to nie wystarcza: A315 leży w pętli, a nie we wzorcu, więc żaden z nich go nie pokazuje; znalazł je dopiero test liniowości.
2. **Koszt reguł rośnie** (A285): wobec `main` e-mail +18%, umowa +11%, ze spaCy 8-12%. Pamięć bez zmian.
3. **CI nie było uruchomione na GitHubie.** Krok z najstarszymi pakietami prawdopodobnie będzie czerwony (A305), a na zajętej maszynie może paść A286.
4. **Prawdziwe pliki i usługi:** Word, Excel, dostawcy, `tesseract`, FastPDN i zbiory zewnętrzne. Żadnego nie sprawdzono.

### Proponowana kolejność

| Krok | Zawartość |
|---|---|
| przed pull requestem | A305 i A286, żeby CI nie padało bez powodu |
| pull request | ta gałąź; poczekać na zielone CI, zwłaszcza Windows |
| przed `0.6.0` | A260, A253, A254, A287; ręcznie otwarte kopie DOCX i XLSX |
| `0.6.0` | cała gałąź; drugi numer, bo zmienia zachowanie i odrzuca część plików i ustawień |
| `0.6.x` | A255, A228, A236, A285, potem reszta C |

### Czego nie sprawdziłem w tej partii

- CI na GitHubie, Windows, Pythona 3.11 i 3.13.
- Prawdziwych dostawców, Worda, Excela, `tesseract`, FastPDN i zbiorów zewnętrznych.
- Pełnej próby mutantów i części skryptów wymienionych w [46-weryfikacja8.md](46-weryfikacja8.md), część 7.

### Poprzeczka

Kod `58d00ad`: kod wyjścia 0, 7530 testów przeszło, 1 pominięty (`tesseract`), pokrycie 99%. `run.py --ner` bez zmian: 189 ze 190. `main` = `v0.5.2`, wersji nie podniesiono, niczego nie wypchnięto.

## 21. Jedenasta partia (R47-R52)

Stan na dziś, po niezależnej weryfikacji ulepszeń R47-R51: [52-weryfikacja9.md](52-weryfikacja9.md). **Ta część zastępuje listy otwartych pozycji i kolejność z części wcześniejszych.**

### Hierarchia na dziś `[policzone]`

Według statusów w [ZNALEZISKA.md](ZNALEZISKA.md), 351 pozycji. Naprawione w części i odrzucone liczą się jako zamknięte, poza A255.

| | A | B | C | Razem |
|---|---|---|---|---|
| Wszystkie | 28 | 125 | 198 | 351 |
| Otwarte | **0** | **5** | **42** | 47 |

Zero otwartych A dotyczy opisanych zapisów, nie wszystkich możliwych: R52 znów znalazła B (A348) w miejscu, które uchodziło za domknięte.

### Co domknięte od R47

| Runda | Pozycje i sha |
|---|---|
| [R47](47-ulepszenia-wydajnosc.md) wydajność | A124, A125, A220, A221, A285, A322, A218 w części: `0455be2`; A219 odrzucone |
| [R48](48-ulepszenia-wykrywanie.md) wykrywanie | A323, A324, A325: `d28afd4`, `60bac71` |
| [R49](49-ulepszenia-dokumentacja.md) dokumentacja | A330, A331, A332: `08515c2`; A116, A117, A118, A329: `2ec194e` |
| [R50](50-ulepszenia-ci.md) CI i wydanie | A115: `4215544`; A286, A305, A337: `2b2cfb9`; A242: `b551187`; A334, A335: `cf29b79` |
| [R51](51-ulepszenia-api.md) API | A338-A345: `300a578` |
| [R52](52-weryfikacja9.md) weryfikacja | A348, A349: `fb08077` |

### Liczby, które się poprawiły

| Pomiar | `main` | Po R46 | Dziś |
|---|---|---|---|
| Umowa 50 KB, same reguły | 334 ms | 353 ms | **260 ms** |
| E-mail, same reguły | 33 ms | 37 ms | **27 ms** |
| Umowa, ze spaCy | 1001 ms | 1044 ms | **934 ms** |
| `run.py --ner`, 190 wartości | 188 | 189 | 189, 6 nadmiarowych |
| `numbers_other`, 256 wartości, reguły / spaCy | nie mierzono | 150 / 168 | **213 / 227**; ślepo 175 / 189 |
| Testy | nie mierzono | 7530 | **8071** |

### Co zostaje, waga B

| ID | Co | Czego trzeba |
|---|---|---|
| A260 | średnik na końcu wiersza CSV odsłania nazwisko i miasto; odtworzone dziś | poprawki; **zrobić przed wydaniem** |
| A255, A228 | część zapisów numerów klienta i umowy („kod klienta: ...”, „Klient (nr ...)”) oraz angielskie klucze `customer_id`, `contract_number` | pomiaru nadmiaru na agencie |
| A236 | literówka w `enabled_entities` po cichu wyłącza typ | decyzji właściciela, razem z A274 |
| A287 | testy nie pilnują części warunków w `turn.py` i `keyfile.py` | testów |

### Co zostaje, waga C

- **Jawne, rzadkie zapisy:** A229, A257, A262-A265, A299, A301, A306, A307, A317, A318, A326, A328, A350.
- **Zbędne maski:** A230, A231, A253, A254, A266, A292, A300, A303, A304, A319, A327.
- **Indeks, model i czas:** A37, A258, A259, A320, A321.
- **API, wiersz poleceń i CI:** A237, A250-A252, A274, A284, A333, A336, A346, A347, A351.
- **Tolerowane z uzasadnieniem:** A290 i A291.

### Ryzyka

1. **CI nie było uruchomione na GitHubie,** a Windows i obrazu Dockera nikt nie sprawdził. Limity czasu zadań są oszacowane.
2. **Zerwania zgodności z R49 i R51:** wywołania, które 0.5.2 przyjmowało, kończą się błędem. Najczęściej trafi się `leaked_tokens` z datą w treści; naprawa to `default=str`.
3. **Skuteczność na nowych tekstach jest niższa niż na zbiorach w repozytorium:** ślepo 68% bez modelu i 74% ze spaCy na trudnym `numbers_other`. Drugiej ślepej próby po poprawkach nie było.
4. **Każda runda, która dodaje reguły, wnosi drobne regresy** (A314, A315, A349).
5. **Prawdziwe pliki i usługi:** Word, Excel, dostawcy, `tesseract` i FastPDN. Żadnego nie sprawdzono.

### Proponowana kolejność

| Krok | Zawartość |
|---|---|
| pull request | ta gałąź; poczekać na zielone CI, zwłaszcza `wheel` na Windows i `docker` |
| przed `0.6.0` | A260, A253, A254, A287; decyzja o A236; ręcznie otwarte kopie DOCX i XLSX |
| `0.6.0` | cała gałąź; drugi numer, bo zmienia zachowanie i odrzuca część plików i ustawień |
| `0.6.x` | A255, A228, nowa ślepa próba, potem reszta C |

### Czego nie sprawdziłem w tej partii

- CI na GitHubie, Windows, obrazu Dockera, prawdziwych dostawców, Worda, Excela, `tesseract`, FastPDN i zbiorów zewnętrznych.
- Testów z sdist i z najstarszymi pakietami w R52 (zrobiła to R50) oraz pełnej próby mutantów.

### Poprzeczka

Kod `fb08077`: kod wyjścia 0, 8071 testów przeszło, 1 pominięty (`tesseract`), pokrycie 99%. Z koła na 3.11 i 3.13 po 7861 zaliczonych. `main` = `v0.5.2`, wersji nie podniesiono, niczego nie wypchnięto.

## 22. Dwunasta partia (R53 i R54)

Stan na dziś, po niezależnej weryfikacji napraw R53: [54-weryfikacja10.md](54-weryfikacja10.md). **Listy z części 21 obowiązują z poprawkami podanymi niżej.**

### Czy zostaje jakakolwiek otwarta pozycja A albo B?

- **A: nie, żadna znana.** R54 znalazła jednak nową, A356, i ją naprawiła: tabela w DOCX zostawiała nazwiska i adresy jawnie, także na `main`. Kilkadziesiąt rund jej nie zauważyło, więc „zero otwartych A” znaczy „żadnej znanej”, a nie „nie ma”.
- **B: tak, pięć.** A236, A255, A260, A287 i nowa A360.

| `[policzone]` | A | B | C | Razem |
|---|---|---|---|---|
| Wszystkie | 29 | 131 | 203 | 363 |
| Otwarte | **0** | **5** | **44** | 49 |

### Otwarte B

| ID | Co | Czego trzeba |
|---|---|---|
| A260 | średnik na końcu wiersza CSV odsłania nazwisko i miasto; odtworzone dziś | poprawki; **zrobić przed wydaniem** |
| A255 | „Klient (nr ...)”, „kod klienta: ...”, „Moja umowa ma numer ...” jawne; odtworzone dziś | pomiaru nadmiaru na agencie |
| A360 | numer klienta pod samym `id`: `{"customer": {"id": 88120034}}` | jak A255 |
| A236 | literówka w `enabled_entities` po cichu wyłącza typ; odtworzone dziś | decyzji właściciela, razem z A274 |
| A287 | testy nie pilnują części warunków w `turn.py` i `keyfile.py` | testów |

### Co domknięte

| Runda | Pozycje i sha |
|---|---|
| [R53](53-naprawy-t.md) naprawy T | A228, A353: `d7f53c6`; A229: `420316f`; A230, A352: `30b8fb2`; A159: `3572bb0`; A231 świadomie zostaje: `ad31612` |
| [R54](54-weryfikacja10.md) weryfikacja | A356: `fa36052`; A357, A358, A359: `7469e6d` |

Z list wagi C w części 21 wypadają A229, A230 i A231. Dochodzą:

- **jawne, rzadkie zapisy:** A355 (liczby w `IN (...)`), A361 (adresy bez numeru spoza krajów anglojęzycznych, wersaliki), A362 (tabela DOCX w tabeli),
- **narzędzia:** A354 (progi czasu nie mierzą kodu z `PYTHONPATH`) i A363 (próg „czytanie tabel” za ciasny na szum).

### Kierunki i kolejność

1. **Pull request z tej gałęzi** i zielone CI. Na GitHubie nie było uruchomione ani razu; Windows i obrazu Dockera nikt nie sprawdził.
2. **Przed `0.6.0`:** A260, A287, decyzja o A236 i ręcznie otwarte w Wordzie kopie DOCX z tabelami.
3. **`0.6.x`:** A255 i A360 na jednym pomiarze agenta, potem nowa ślepa próba na tekstach i plikach, których autor reguł nie widział. A356 wyszła właśnie z takiej próby, a nie z testów.
4. **Informacja dla użytkowników w opisie wydania:** kopie DOCX z tabelami zrobione wersją 0.5.2 lub starszą trzeba zamaskować ponownie.

### Poprzeczka

Kod `7469e6d`: kod wyjścia 0, 8163 testy przeszły, 1 pominięty (`tesseract`), pokrycie 99%. `main` = `v0.5.2`, wersji nie podniesiono, niczego nie wypchnięto.

## 23. Trzynasta partia (R55, R56 i R71-R73)

Stan na dziś, po niezależnej weryfikacji napraw R71 i R72: [73-weryfikacja14.md](73-weryfikacja14.md). **Ta część zastępuje listy otwartych pozycji i kolejność z części 21 i 22.**

### Hierarchia na dziś `[policzone]`

Według statusów w [ZNALEZISKA.md](ZNALEZISKA.md). Naprawione w części, tolerowane i odrzucone liczą się jako zamknięte.

| | A | B | C | Razem |
|---|---|---|---|---|
| Wszystkie | 29 | 134 | 223 | 386 |
| Otwarte | **0** | **1** | **59** | 60 |

- **A: żadnej znanej.** To nie znaczy „nie ma”: ostatnią, A356, znalazła dopiero R54.
- **B: jedna, A287.** Testy nie pilnują części warunków w `turn.py` i `keyfile.py`. To brak testów, a nie przeciek.
- W wykrywaniu nie ma otwartej znanej B. R73 znalazła jedną (A384) i ją naprawiła.

### Co domknięte

| Runda | Pozycje i sha |
|---|---|
| [R55](55-ulepszenia-wydajnosc.md) wydajność | A363, A364, A365, A366: `40e6a60` |
| [R56](56-ulepszenia-wykrywanie.md) wykrywanie | A376, A361 poza „NINO KOWALSKI”: `d20c1d6` |
| [R71](71-naprawy-u.md) naprawy U | A255: `1075bdc`, `e3ec7d3`; A260, A377: `4378832`; test do A108: `5cc11d7` |
| [R72](72-naprawy-v.md) naprawy V | A360: `02aaf00`, `4eb867b`; A236: `cff6bef` |
| [R73](73-weryfikacja14.md) weryfikacja | A384: `288127c` |

### Co zostaje, waga C

- **Jawne, rzadkie zapisy (24):** A257, A262-A265, A299, A301, A306, A307, A317, A318, A326, A328, A350, A355, A362, A370, A371, A372, A374, A379, A381, A382, A383, a także A378 i A385, które obejmują też nadmiar albo brak na liście.
- **Zbędne maski i zły typ:** A253, A254, A266, A292, A300, A303, A304, A319, A327, A373, A375, A380, A386.
- **Indeks, model i czas:** A37, A258, A259, A320, A321, A367.
- **API, CI i narzędzia:** A237, A250-A252, A274, A284, A333, A336, A346, A347, A351, A354, A368.
- **Z zasady jawne:** A369, numery faktur i zamówień.

### Decyzje właściciela

1. **A360, koszt:** numer, który baza nadała wierszowi klienta, wygląda jak numer klienta. Od pięciu cyfr jest maskowany, a narzędzie agenta dostaje go z powrotem jako tekst. Kto tego nie chce, wyłącza `CUSTOMER_NUMBER`.
2. **A369:** czy dodać osobny typ na numery faktur i zamówień, domyślnie wyłączony.
3. **A274:** `enabled_entities` cytuje wpis w wyjątku, gdy na liście nie ma żadnego typu. Ostrzeżenie z A236 już nie cytuje.

### Kolejność

1. **Pull request z tej gałęzi** i zielone CI. Na GitHubie nie było uruchomione ani razu; Windows i obrazu Dockera nikt nie sprawdził.
2. **Przed `0.6.0`:** testy do A287 i ręcznie otwarte w Wordzie i Excelu kopie plików z tabelami.
3. **`0.6.x`:** ślepa próba zapisów z R71 i R72. Zbiory `labels` i `objects` pisał autor reguł, a próby R73 powstały po przeczytaniu kodu, więc 100% nic nie mówi o obcym tekście. Ostatni ślepy wynik (R56): 117 ze 172 danych na regułach, 146 ze spaCy.
4. **W opisie wydania:** kopie DOCX z tabelami zrobione wersją 0.5.2 lub starszą trzeba zamaskować ponownie (A356).

### Czego nie sprawdzono w tej partii

CI na GitHubie, Windows, Docker, Python 3.11 i 3.13, Word i Excel, prawdziwi dostawcy, `tesseract`, FastPDN, zbiory zewnętrzne. Pełnej próby mutantów po R71 i R72 nie było, tylko zmienione pliki.

### Poprzeczka

Kod `288127c`: kod wyjścia 0, 8531 testów przeszło, 1 pominięty (`tesseract`), pokrycie 99%. `main` = `v0.5.2`, wersji nie podniesiono, niczego nie wypchnięto.

## 24. Czternasta partia (R57-R60)

Stan na dziś, po niezależnej weryfikacji ulepszeń R55-R59: [60-weryfikacja11.md](60-weryfikacja11.md). **Ta część zastępuje hierarchię, listy otwartych pozycji i kolejność z części 23.**

### Hierarchia na dziś `[policzone]`

Według statusów w [ZNALEZISKA.md](ZNALEZISKA.md). Naprawione w części, tolerowane i odrzucone liczą się jako zamknięte.

| | A | B | C | Razem |
|---|---|---|---|---|
| Wszystkie | 29 | 141 | 250 | 420 |
| Otwarte | **0** | **3** | **65** | 68 |

- **A: żadnej znanej.** To nie znaczy „nie ma”.
- **B: trzy.** A287 to brakujące testy. A417 i A418 to przecieki w zwykłych zapisach, obecne też w wydanej 0.5.2; znalazła je dopiero ślepa próba.

| Otwarte B | Co | Czego trzeba |
|---|---|---|
| **A417** | jawne „klient 88140-227”, „numer klienta: 7 041 883 26”, „polisy na życie TZ/0044918/B”, „umowę najmu (NAJ/2022/0319)”, kolumna „Nr karty” | reguł i pomiaru nadmiaru; **zrobić przed wydaniem** |
| **A418** | imię i nazwisko spoza list jawne pod `osoba`, `Pracownik`, `klient`, `name` | `osoba` i `pracownik` od razu, `name` i `klient` po pomiarze |
| A287 | testy nie pilnują części warunków w `turn.py` i `keyfile.py` | testów |

### Skuteczność na obcym tekście

Ślepa próba z R60, 207 danych, autor nie widział kodu: na `main` same reguły maskują w całości 44, przed R55 78, dziś **138 (67%)**. Ze spaCy 72, 104 i **160 (77%)**. Nadmiar bez zmian.
**Prawie co czwarta dana wychodzi więc jawnie albo w części także ze spaCy.** To trudne, celowo różnorodne zapisy, a nie zwykły dokument, gdzie wynik to 189 ze 190.

### Co domknięte

| Runda | Pozycje i sha |
|---|---|
| [R57](57-ulepszenia-dokumentacja.md) dokumentacja | A333, A387, A388: `eef260a`; A389: `c20ae27` |
| [R58](58-ulepszenia-ci.md) CI i wydanie | A397: `2495884`; A391, A399: `e0fbc67`; A392-A396, A398, A400: `838870b`; A403: `dbadba2` |
| [R59](59-ulepszenia-api.md) API | A250, A405-A411: `2ae6e04`; A415, obejście: `60cb24b` |
| [R60](60-weryfikacja11.md) weryfikacja | A420, opis w CHANGELOG: commit tej rundy |

R55 i R56 są w tabeli części 23; R60 potwierdziła je niezależnie.

### Co zostaje, waga C

Listy z części 23 obowiązują z tymi zmianami:

- **wypadają:** A250, A252 (zostaje świadomie) i A333,
- **jawne, rzadkie zapisy:** dochodzą A416 (drugi numer szkody, legitymacji, PWZ) i A419 (firma przy REGON-ie w środku zdania),
- **API, CI i narzędzia:** dochodzą A390, A401, A402, A404, A412, A413 i A414.

### Decyzje właściciela

1. **A369:** osobny typ na numery faktur i zamówień, domyślnie wyłączony.
2. **A413, A412:** domyślne `with_ner` w Haystacku (dziś False) i cisza przy pustej liście typów.
3. **A401, A404:** czy wspierać Pythona 3.14 i czy podnieść `tokenizers` do 0.21.
4. **A274, A360:** bez zmian od części 23.

### Kolejność

1. **Pull request z tej gałęzi** i zielone CI. Na GitHubie nie było uruchomione ani razu; pierwszy raz pójdą też Windows, `oldest` i obraz na ARM.
2. **Przed `0.6.0`:** A417, `osoba` i `pracownik` z A418, testy do A287, ręcznie otwarte w Wordzie i Excelu kopie plików z tabelami.
3. **Numer wydania to `0.6.0`, nie `0.5.3`:** R59 i wcześniejsze rundy świadomie odrzucają wywołania, które 0.5.2 przyjmowała.
4. **Po naprawie A417 i A418 nowa ślepa próba.** Obecna, `benchmarks/slepa_audytu.py`, będzie wtedy już tylko testem regresji.
5. **W opisie wydania:** kopie DOCX z tabelami zrobione wersją 0.5.2 lub starszą trzeba zamaskować ponownie (A356).

### Czego nie sprawdzono w tej partii

CI na GitHubie, Windows, Docker, ARM, prawdziwy `tesseract` w R60, pełny zestaw na 3.11 i 3.13 w R60 (R58 uruchomiła go z koła), Word i Excel, prawdziwi dostawcy, FastPDN, zbiory zewnętrzne, pełna próba mutantów.

### Poprzeczka

Kod `76b4cd8` z próbami R60: kod wyjścia 0, 8653 testy przeszły, 1 pominięty (`tesseract`), pokrycie 99%. `main` = `v0.5.2`, wersji nie podniesiono, niczego nie wypchnięto.
