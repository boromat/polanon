# R06 - dokumenty (PDF, DOCX, XLSX, OCR) i integracje (RAG, Haystack) (polanon 0.5.2)

Stan: gałąź `audyt/0.5.2`, kod biblioteki identyczny z `v0.5.2`. Python 3.12, python-docx 1.2.0,
openpyxl 3.1.5, pypdf 7.4.2, lxml 6.2.1, Pillow 13.0.0, haystack-ai 3.6.0. Etykiety jak w
[01-mapa.md](01-mapa.md); znaleziska A71-A86 w [ZNALEZISKA.md](ZNALEZISKA.md).

Pomiary: `.venv312/bin/python benchmarks/dokumenty_audytu.py CZĘŚĆ` (dalej: `dokumenty CZĘŚĆ`), bez sieci,
na zmyślonych danych i samych regułach. Każda część trwa kilka sekund, `bomby` ok. 50 s.

**Metoda.** W każde miejsce pliku trafia inny PESEL z poprawną cyfrą kontrolną, po słowie „PESEL”. Reguły
wykrywają go zawsze, więc numer jawny w kopii znaczy, że biblioteka nie przeczytała miejsca.

## 1. Najważniejsze

1. **DOCX zapisany jako „Strict Open XML” wychodzi z `mask_file` w całości jawnie (A71)**: bez błędu, z pustym
   mapowaniem. `extract_text` ten sam plik odrzuca.
2. **18 z 47 miejsc w DOCX i 19 z 38 w XLSX zostaje w kopii jawnych (A72, A73)**, choć THREAT_MODEL pisze
   „masks every text a DOCX or XLSX file keeps”. Dwa z tych w XLSX dokumentacja zapowiada.
3. **W XLSX jawne są daty urodzenia w komórkach typu data i PESEL-e z zerem na początku zapisane jako liczba
   (A75).** To zwykłe dane w zwykłym arkuszu.
4. **Plik 5 KB zajmuje całą dostępną pamięć (A78)**: jedno scalenie `A1:XFD1048576`.
5. Metadane osób (autor, ostatnio zapisujący, kierownik) są czyszczone, a tytuł, temat, firma, słowa kluczowe
   maskowane. Zwykły tekst, tabele, nagłówki, przypisy i komentarze DOCX: bez zastrzeżeń.

## 2. Format, miejsce, wynik `[odtworzone]`

„token”: zamaskowane; „usunięte”: nie ma go w kopii (wyczyszczone albo objęte innym tokenem); „tekst”: czy
`extract_text` w ogóle zwraca to miejsce.

### DOCX (`dokumenty docx`)

| Miejsce | tekst | kopia |
|---|---|---|
| akapit, komórka, komórka scalona, tekst ukryty, tekst łącza | jest | token |
| tabela w tabeli, nagłówek, stopka, przypis, pole tekstowe, komentarz | **brak** | token |
| treść kontrolki, tekst wstawiony w trybie śledzenia zmian | **brak** | token |
| tekst usunięty w śledzeniu, kod pola, podpowiedź łącza, element customXml | brak | token |
| adres łącza | brak | usunięte (token e-maila) |
| metadane: tytuł, temat, słowa kluczowe, opis, firma, własność tekstowa | brak | token |
| metadane: autor, ostatnio zapisał, kierownik; autor komentarza i zmiany | brak | usunięte |
| kontrolka: tytuł, znacznik, pozycja listy | brak | **JAWNE** |
| pole formularza: wartość domyślna, tekst pomocy | brak | **JAWNE** |
| SmartArt, wykres (kopia danych), równanie, WordArt i znak wodny | brak | **JAWNE** |
| tekst alternatywny tabeli i kształtu VML | brak | **JAWNE** |
| wklejony HTML (`altChunk`) | brak | **JAWNE** |
| ustawienia: zmienna dokumentu, zapytanie korespondencji seryjnej | brak | **JAWNE** |
| customXml: atrybut; własność liczbowa; szablon; nazwa zakładki | brak | **JAWNE** |
| **cały plik w odmianie Strict** | odmowa | **JAWNE** |

### XLSX i XLSM (`dokumenty xlsx`)

| Miejsce | tekst | kopia |
|---|---|---|
| komórka z tekstem, liczbą, scalona; ukryta kolumna, ukryty arkusz | jest | token |
| tekst w cudzysłowie formuły, komentarz, nagłówek i stopka wydruku, tytuł wykresu | brak | token |
| łącze: adres i podpowiedź; kopia danych wykresu | brak | usunięte |
| metadane: tytuł, słowa kluczowe, własność tekstowa / autor, ostatnio zapisał | brak | token / usunięte |
| nazwa arkusza (zapowiedziane w README) | jest | JAWNE |
| liczba w kodzie formuły („a formula keeps its code”) | brak | JAWNE |
| lista rozwijana: pozycje, podpowiedź, komunikat błędu | brak | **JAWNE** |
| formatowanie warunkowe, wybrana wartość autofiltru | brak | **JAWNE** |
| nazwa kolumny tabeli (w definicji tabeli; komórka ma token) | jest | **JAWNE** |
| nazwa zdefiniowana: stała i komentarz | brak | **JAWNE** |
| scenariusz: użytkownik, opis, wartość | brak | **JAWNE** |
| arkusz wykresu: tytuł i kopia danych | brak | **JAWNE** |
| łącze do innego skoroszytu: ścieżka i kopia jego komórek | brak | **JAWNE** |
| metadane: identyfikator; własność liczbowa | brak | **JAWNE** |
| komórka typu data z datą urodzenia; PESEL-liczba z zerem na początku | jest | **JAWNE** (A75) |
| XLSM: moduł VBA, właściwości i napis formantu, etykieta wstążki | brak | **JAWNE** (A74) |

### PDF (`dokumenty pdf`)

| Miejsce | tekst i kopia `.txt` |
|---|---|
| tekst zwykły, obrócony o 90 i 180 stopni, poza kadrem, niewidoczny, biały | jest, token |
| pole formularza (także z wyglądem), notatka, FreeText, zakładka | **pominięte po cichu** (A77) |
| strona-skan w pliku, w którym inna strona ma tekst | **pominięta po cichu** (A77) |
| metadane | pominięte: nie wyciekają |

Kopia PDF to nowy plik tekstowy, więc to, czego biblioteka nie przeczytała, znika, a nie wycieka.

## 3. Znaleziska

### A71 (A) - DOCX Strict przechodzi jawnie

`_W` (`polanon/docs/_docx.py:28`) to przestrzeń nazw odmiany Transitional. Strict używa
`http://purl.oclc.org/ooxml/wordprocessingml/main`, a typy części ma te same. Każda część jest więc uznana za
przeczytaną, nie daje żadnego segmentu i trafia do kopii bez zmian. **Naprawa:** odmówić (`UNREADABLE`), gdy
korzeń części z tekstem ma nieznaną przestrzeń nazw; pełna obsługa Strict może przyjść później.

### A72, A73, A74 - miejsca, których nikt nie czyta

DOCX (A72, A): `_story` czyta `w:t`, `w:delText`, `w:instrText` i kilka atrybutów, a `_holds_text`
(`polanon/docs/_docx.py:173`) pomija `settings.xml`, `diagrams/`, `charts/` i `altChunk`. Najgroźniejsze w praktyce
wydają się listy i wartości domyślne formularzy, SmartArt, wykresy, znak wodny i korespondencja seryjna.

XLSX (A73, A): `segments` (`polanon/docs/_xlsx.py:42`) chodzi po komórkach arkuszy. Pomija arkusze wykresów
(`workbook.worksheets` ich nie zawiera) i obiekty arkusza, a openpyxl zapisuje je z powrotem. Najgroźniejsze: autofiltr
z wybranym nazwiskiem, lista rozwijana z nazwiskami i kopia komórek obcego skoroszytu.

XLSM (A74, B): `keep_vba=True` (`polanon/docs/_xlsx.py:39`) przenosi moduły VBA i formanty bez czytania.
W prawdziwym pliku kod VBA jest spakowany, więc przeszukanie kopii go nie pokaże, a dane w nim są.

**Naprawa:** zamiast listy miejsc czytanych lista miejsc dozwolonych. Każda część i każdy atrybut z tekstem spoza
listy są maskowane, usuwane albo kończą się odmową. Na koniec sprawdzić, czy wartości z mapowania nie ma w żadnej
części kopii. Ta kontrola nie złapie wartości, która stoi tylko w pominiętym miejscu.

### A75 (A) - daty i PESEL-e jako liczby w XLSX

`_cell` (`polanon/docs/_xlsx.py:95`) nie ma gałęzi dla `datetime`: komórka obok „Data urodzenia:” zostaje jawna,
choć ta sama wartość przez `extract_text` i `anonymize` dostaje token. PESEL z zerem na początku (każda osoba
urodzona w latach 1900-1909 i 2000-2009) Excel trzyma jako liczbę 10-cyfrową z formatem `00000000000`. Zero
znika, reguły widzą 10 cyfr i numer wychodzi jawnie, w `mask_file` i w `extract_text`. To samo z kodem `00-950`.
Data w kolumnie z nagłówkiem wychodzi też jako tekst: to A10. **Naprawa:** czytać liczbę tak, jak pokazuje ją format
komórki, i daty dodać do czytanych wartości.

### A76 (B) - `extract_text` z DOCX pomija duże części umowy

Brakuje nagłówków, stopek, przypisów, pól tekstowych, kontrolek treści, tabel w tabelach i tekstu wstawionego w trybie
śledzenia zmian, a wszystkie tabele lądują na końcu (`polanon/docs/extract.py:343`). To nie wyciek, ale model
dostaje niepełną umowę i nikt o tym nie mówi. **Naprawa:** czytać segmentami z `_docx.py`, bez tekstu usuniętego.

### A77 (B) - PDF i skany czytane w części, bez ostrzeżenia

OCR rusza tylko wtedy, gdy cały PDF nie ma tekstu (`polanon/docs/extract.py:300`), więc skan dołączony do umowy
znika. Znikają też pola formularza i adnotacje. PDF z samą grafiką daje pustą kopię bez błędu, a z
trzystronicowego TIFF-a czytana jest pierwsza strona (`polanon/docs/ocr.py:76`). **Naprawa:** OCR strona po
stronie, wszystkie klatki TIFF-a, wartości pól i adnotacji w tekście, sygnał o stronach bez tekstu.

### A78, A79 (B) - mały plik, duża pamięć (`dokumenty bomby`)

| Plik | Rozmiar | Wynik `[odtworzone]` |
|---|---|---|
| XLSX, scalenie `A1:J25000` / `A1:J50000`, `mask_file` | 5 KB | 2,4 s / 4,8 s, rośnie liniowo |
| XLSX, scalenie `A1:XFD1048576`, `mask_file` | 5 KB | `MemoryError` po 6,7 s przy limicie procesu 1,5 GB |
| DOCX, `gridSpan` 50 tys. / 100 tys., `extract_text` | 35 KB | 1,7 s / 3,4 s, rośnie liniowo |
| DOCX, `gridSpan` 1 mld, `extract_text` | 35 KB | `MemoryError` (zgłoszony jako `unreadable`) po 6,1 s |
| XLSX, napis wspólny 100 KB w 1000 komórek | 10 KB | 100 mln znaków do zamaskowania |
| gęsty XLSX, 2 / 8 MB XML | 0,7 MB | +72 / +301 MB |
| gęsty DOCX, 2 / 8 MB XML | 59 KB | +56 / +370 MB |

openpyxl tworzy obiekt na każdą scaloną komórkę, zanim biblioteka cokolwiek sprawdzi. Bez limitu procesu pamięć
rośnie, aż system zabije proces. README obiecuje zabezpieczenia jak dla pliku wysłanego na serwer. Limit 64 MB XML
też jest za wysoki: z ostatnich dwóch wierszy wychodzi ok. 2,4 GB (XLSX) i 3 GB (DOCX) na sam odczyt `[policzone]`.
**Naprawa:** przed otwarciem sprawdzić strumieniowo zakresy scaleń i łączy oraz `gridSpan`, ograniczyć sumę
znaków po rozwinięciu napisów wspólnych i liczbę elementów.

### A80 (B) - kopia XLSX i JSON bywa uszkodzona (`dokumenty struktura`)

- Nagłówek tabeli dostaje token, a jej definicja trzyma starą nazwę. Excel wymaga zgodności; czy zgłosi naprawę
  pliku, nie sprawdzałem, bo nie ma tu Excela.
- Zapisane wyniki formuł znikają: `=A1+A2` z wynikiem 5 w kopii ma pusty wynik do otwarcia w Excelu. Kto czyta
  kopię programem, także przez `extract_text`, dostaje puste komórki. README o tym nie mówi.
- `{"pesel": 44051401359}` staje się `{"pesel": <PESEL_1>}`, czyli niepoprawnym JSON-em.

W DOCX liczba akapitów, runów, tabel i części jest taka sama przed i po.

### A81 (B) - wartości rozcięte przez układ PDF

„Jan Kowal-/ski” daje `<OSOBA_1>-` i jawne „ski”. Adres `jan.kowal-/ski@example.pl` zostawia jawne „kowal-”. PESEL
złamany na dwa wiersze i PESEL z cyframi osobno wychodzą w całości (złamanie: A14). Z dwóch kolumn „Jan | Anna” nad
„Kowalski | Nowak” zostają jawne oba nazwiska. **Naprawa:** sklejać wyraz podzielony na końcu wiersza przed
wykrywaniem, a kolumny czytać z położeniem tekstu.

### A82 (A), A83 (B) - RAG i Haystack (`dokumenty rag`)

- **A82**: napis w `meta` jest maskowany bez nazwy pola, więc `{"data_urodzenia": "1985-03-12"}` i
  `{"nazwisko": "Wichrowski"}` wychodzą jawnie do bazy dokumentów, a README obiecuje tokeny „in every string of meta”.
  Tura ma do tego `_under_key`, integracja nie. Jawny zostaje też obiekt `Path`. Liczby i daty zostają zgodnie z
  THREAT_MODEL.
- **A83**: przy podziale co N znaków z zakładką `index_chunks` zostawia w indeksie końcówki PESEL-i i nazwisk („owska”,
  „2529245”): 4 fragmenty przy 200 znakach, 3 przy 500, 1 przy 1000 na 60 rekordów. Bez podziału zero. README
  ostrzega przed tym tylko w części o Haystacku.

### Pozostałe (C)

- **A84** - PDF z połówką pary zastępczej w mapie znaków kończy `mask_file` surowym `UnicodeEncodeError` zamiast
  `UnsupportedFileError`. Kopii nie ma, a wyjątek niesie tekst już zamaskowany, więc to awaria, nie wyciek.
- **A85** - dwa dokumenty Haystacka różne tylko formą nazwiska dostają ten sam `id`, tak samo własne `id`
  „Jan Kowalski” i „Jana Kowalskiego”. Przy `OVERWRITE` drugi zastępuje pierwszy.
- **A86** - DTD wewnątrz DOCX trafia do kopii bez czytania: numer w encji zostaje jawny, a mapowanie puste. Word takich
  plików nie tworzy; najprościej je odrzucać.

## 4. Co się broni `[odtworzone]`

| Wejście | Wynik |
|---|---|
| bomba ZIP: 236 KB, deklaruje 201 MB | odmowa `unpacks_too_large`, 0,0 s |
| plik 200 MB w środku | limity 200 MB i 64 MB sprawdzane z katalogu archiwum, przed czytaniem |
| „miliard uśmiechów” w DOCX | `unreadable`, 0,0 s |
| encja zewnętrzna z plikiem z dysku (XXE) | treść pliku nie trafia ani do tekstu, ani do kopii |
| losowe bajty, pusty plik, PDF bez treści | `unreadable`, bez cytowania pliku |
| brak rozszerzenia, `.docm` | `unsupported` |
| PDF: strumień 80 MB po rozpakowaniu | `unreadable`, 0,3 s |
| PDF: zagnieżdżone formularze x10 | pypdf ucina: 4 i 5 poziomów po 1,4 s |
| EPS nazwany `.png` | odmowa; Ghostscript się nie uruchamia, bo pytesseract odrzuca format |
| brak tesseracta | `ocr_unavailable` |
| wynik OCR (atrapa) | maskowany tą samą drogą co tekst |

RAG: `index_chunks` zwraca do policzenia embeddingów tylko tekst zamaskowany; duplikaty, pusty ustęp, ponowne
indeksowanie i indeksowanie już zamaskowanego tekstu nic nie zmieniają, a mapowania odtwarzają ustępy. Haystack odrzuca
dokument z `blob` albo gotowym embeddingiem.

Dwa zastrzeżenia do limitu ZIP: plik jest liczony po rozpakowaniu, a rozmiar pliku tekstowego, CSV i JSON nie ma limitu
wcale (`path.read_bytes()`, `polanon/docs/extract.py:284`) `[z kodu]`. OCR nie ma limitu czasu ani liczby obrazów w
PDF-ie (`polanon/docs/ocr.py:97`) `[z kodu]`.

## 5. Pliki testowe

`dokumenty pliki KATALOG` zapisuje `miejsca.docx`, `strict.docx`, `miejsca.xlsx` i `miejsca.pdf` (domyślnie do
`/tmp/polanon-r06`). Pozostałe pliki powstają w trakcie prób: podaj katalog jako drugi argument, żeby je zachować.
W repozytorium jest tylko generator.

## 6. Testy do dopisania w R10-R12

1. DOCX Strict: odmowa albo pełne maskowanie, nigdy kopia z pustym mapowaniem.
2. Tabela miejsc DOCX i XLSX z części 2 jako test parametryzowany: żaden numer nie zostaje w żadnej części kopii.
3. XLSX: komórka z datą urodzenia obok etykiety, PESEL-liczba z formatem `00000000000`.
4. Scalenie całego arkusza, łącze na cały arkusz i ogromny `gridSpan`: odmowa w ułamku sekundy.
5. PDF: strona tekstowa ze stroną-skanem, wartość pola formularza, TIFF wielostronicowy.
6. `extract_text` z DOCX: kolejność tabel, nagłówek, przypis, tekst wstawiony w śledzeniu.
7. JSON z liczbą: kopia przechodzi `json.loads`. Tabela XLSX: nagłówek zgodny z definicją.
8. Haystack: `meta` z datą urodzenia i nazwiskiem jako napisami oraz z obiektem `Path`.

## 7. Kolejność napraw

A71 (mała zmiana, największy skutek), A75, A72 z A73, A78 z A79, A82, potem A77, A76, A80, A81. Żadnej naprawy nie
wypróbowano: to wnioski z kodu. A75 i A81 zmieniają to, co widzą reguły, więc wymagają obu benchmarków z `--ner`.

## 8. Czego nie sprawdzono

- Otwarcia kopii w Wordzie i Excelu oraz plików, które zapisały te programy: wszystkie próbki są z kodu.
- Prawdziwego OCR: tesseracta tu nie ma, więc jakość odczytu i czas są nieznane.
- XLSX w odmianie Strict, plików zaszyfrowanych, zdublowanych części w archiwum, łącza na cały arkusz (openpyxl
  obsługuje je podobnie do scaleń, `[z kodu]`).
- Dokumentów ze spaCy, bardzo długich dokumentów i `mask_files` na dużej sprawie.
- Strumienia `PolanonStreamRestorer`, równoległego indeksowania i kolizji tokenów w magazynie.
