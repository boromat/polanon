# R21 - naprawy partii I: dokumenty (DOCX, XLSX, PDF) i RAG

Gałąź `audyt/0.5.2`, Python 3.12, openpyxl 3.1.5, python-docx 1.2.0, pypdf 7.4.2. „Przed” to `e8a8e40`, „stary kod” to `main`
(`014bdbc`) w osobnym worktree z nowymi testami skopiowanymi obok. Dane zmyślone, pliki tworzy kod, bez sieci. `dokumenty` i
`weryfikacja2` oznaczają `.venv312/bin/python benchmarks/<nazwa>_audytu.py`.

## 1. Co zrobiono `[odtworzone]`

| Znalezisko | Commit | Zmiana |
|---|---|---|
| A137 PESEL bez zera | `6b8be76`, `d6967b0` | zero wraca w CSV, w JSON, w tekście komórki XLSX i w `meta` Haystacka |
| A144 cyfra w kratce | `6b8be76` | kratki wiersza (DOCX, XLSX, CSV) to jedna wartość: token w pierwszej, pozostałe puste |
| A145 limity | `6b8be76`, `1897270` | liczone są wszystkie części pliku, także `media/`, i znaki formuł wspólnych |
| A139 formuła tablicowa | `6b8be76` | komórki wypełnione z zamaskowanych są opróżniane; Excel liczy je po otwarciu |
| A76 `extract_text` z DOCX | `1897270` | nowy `docs/_docx_text.py`: wszystko, co pokazuje Word, w kolejności dokumentu |
| A77 PDF i skany | `1897270` | strona-skan przez OCR albo znacznik i ostrzeżenie; pola, notatki, strony TIFF |
| A81 układ PDF | `1897270` | nowy `docs/_pdf.py`: przeniesienia, dwie kolumny, rozstrzelone cyfry i litery |
| A140, A141, A142, A146, A152, A153 | `6b8be76` | ostrzeżenie o kształtach; długie liczby w atrybutach; daty w formułach; DTD w każdej części; formaty liczb i `_x0035_`; JSON z rekordem w wierszu |
| A150, A151 (waga B, spoza listy rundy) | `d6967b0`, `6b8be76` | `numpy`, `Decimal` i bajty w `meta`; nazwa elementu `customXml` jako etykieta |
| A164 (nowe) | `21b842f` | CI uruchamia wszystkie `tests/test_docs_*.py` z dodatkiem `docs` |

Dodatkowo obraz w DOCX nazwany czyimś nazwiskiem lub numerem dostaje w kopii inną nazwę (dotąd opisana reszta A72).

## 2. Testy dowodowe `[odtworzone]`

| Testy | Na `main` | Po naprawie |
|---|---|---|
| `tests/test_docs_unread.py` | **69 failed, 10 passed** | **79 passed** |
| `tests/test_haystack.py -k a150` | **4 failed** | **4 passed** |

Dziesięć zielonych na `main` to kontrprzykłady, które mają się nie zmienić: znacznik czasu i kwota nie są PESEL-em, dziewięć ocen
ucznia nie jest telefonem, tabelę w PDF czyta się w poprzek, komórki scalone, czysta formuła tablicowa, próg liczbowy w formule.

Zmieniony stary test: `test_a_document_is_read_only_as_far_as_the_limit` liczył odczyty akapitów przez python-docx, których nowy
czytnik nie używa; teraz liczy je w nowym czytniku. Granica 100 akapitów jest ta sama.

Poprzeczka (`docs/audyt/poprzeczka.sh`) na czystym drzewie z commitu `8a858de`: `ruff check`, `ruff format`, `mypy` i próg pokrycia
z kodem 0; 4953 testy zielone, 1 pominięty (brak tesseracta), pokrycie **98%**, 2 min 13 s. Po niej doszły tylko ta zmiana testu
i dokumenty audytu; `tests/test_docs_extract.py` i `tests/test_docs_unread.py` puszczono wtedy osobno, zielone.

## 3. Miejsca jawne przed i po `[odtworzone]`

| Pomiar | Przed | Po |
|---|---|---|
| `weryfikacja2`, wynik inny niż ok | 23 z 153 | 3 z 153 |
| `dokumenty docx`, czego nie ma w `extract_text` | 41 | 33: komentarze, właściwości, kody pól i inne miejsca, których Word nie pokazuje w treści, oraz wykres i SmartArt (ostrzeżenie w logu) |
| `dokumenty pdf`, czego nie ma w `extract_text` | 7 | 3: zakładka, autor, tytuł |
| `dokumenty pdf`, „układ strony”, próby z jawną wartością | 4 z 8 | 0 z 8 |
| `dokumenty ocr`, TIFF z 3 stronami | 1 wywołanie OCR | 3 |

Trzy pozostałe wyniki `weryfikacja2`: `[::1].zla.example` w nagłówku `Host` (A53, bramka, opisane w R17), ustępy RAG w odwrotnej
kolejności (A154, `polanon/index.py`, waga C) i nazwisko w nazwie czcionki (A167, celowe).

**Kopia nie jest zniszczona.** `dokumenty struktura`: akapity 9 i 9, runy 8 i 8, tabele 2 i 2, arkusze 4 i 4, scalenia 1 i 1. Jedna
część DOCX mniej to miniatura, usuwana od R16. Testy A144 sprawdzają, że zostaje każda kratka, A139 kod i zakres formuły tablicowej,
A142 pozostałe filtry, a A72 to, że python-docx znajduje obraz pod nową nazwą. Kopii nie otwierano w Wordzie ani w Excelu.

## 4. Wykrywanie `[odtworzone]`

Reguł strażników nie zmieniano; doszła funkcja pomocnicza `pesel_with_its_zeros`. `run.py --ner` (188 z 190, 6 nadmiarowych),
`run_agent.py --ner`, `proby` i `niezmienniki proby` mają wyjście identyczne z `e8a8e40`. `weryfikacja` różni się tylko miejscem,
w którym komunikat na stderr wpadł między wiersze. Benchmarki nie czytają plików, więc zmian w dokumentach dowodzą rozdziały 2 i 3.

Jedna reguła dokumentów jest węższa: dziesięć cyfr bez etykiety „PESEL” nie jest już PESEL-em, gdy dawałoby datę urodzenia po 2099.
`[policzone]` Bez tego maskę dostałoby 913 z ok. 100 tys. znaczników czasu od 1700000000 do 1800000000, czyli 0,9%.

## 5. Koszt `[odtworzone]`

| Operacja, najlepszy z 3 przebiegów | Przed | Po |
|---|---|---|
| PDF, 30 stron, `extract_text` | 93 ms | 204 ms |
| DOCX, 3000 akapitów, `extract_text` | 249 ms | 69 ms |
| DOCX, 3000 akapitów, `mask_file` | 646 ms | 661 ms |
| XLSX, 3000 wierszy, `mask_file` | 690 ms | 711 ms |
| CSV, 5000 wierszy, `mask_file` | 663 ms | 724 ms |
| JSON, 5000 rekordów, `mask_file` | 1330 ms | 1371 ms |

PDF jest dwa razy wolniejszy, bo dwie kolumny widać dopiero w drugim odczycie strony, z układem. Formuła wspólna tuż pod limitem
10 mln znaków wczytuje się ok. 5 s; oba pliki z A145 są teraz odrzucane z `unpacks_too_large`.

## 6. Zachowanie, które zobaczy użytkownik

- Tekst DOCX jest dłuższy i w innej kolejności; nagłówki, stopki i przypisy stoją na końcu, pod swoimi tytułami.
- PDF bez tekstu i bez obrazów jest odrzucany jako `unreadable`, a nie zapisywany jako pusta kopia. Bez OCR nadal `ocr_unavailable`.
- Po odtworzeniu numer z kratek wraca w całości do pierwszej kratki, a nie po jednej cyfrze.
- Liczba w atrybucie rozmiaru DOCX, uznana za numer, staje się zerem i nie wraca przy odtwarzaniu.

Opisane w obu README, w `CHANGELOG.md` i, gdzie zmieniła się granica obrony, w `docs/THREAT_MODEL.md`.

## 7. Otwarte i niesprawdzone

- A165 (B): PESEL bez zera w zwykłym tekście i w DOCX. Wymaga zmiany reguły strażnika i osobnego pomiaru.
- A166 (C): trzy kolumny i wyraz rozcięty przełomem strony w PDF.
- A141 (C, częściowo): słowo małą literą i identyfikatory Worda w atrybutach DOCX. A167 (C): nazwa czcionki.
- Dwie kolumny rozpoznaje heurystyka: gdy nie ma pewności, że to dwa teksty, strona jest czytana w poprzek, jak dotąd.
- Nie sprawdzano: prawdziwego tesseracta (testy go udają), najstarszych dozwolonych wersji pakietów (pypdf 6.21.1, python-docx 1.1.0,
  openpyxl 3.1.0; nie ma ich w lokalnym cache, sprawdzi je CI), Pythona 3.11 i 3.13 oraz zmienionego zadania CI.
