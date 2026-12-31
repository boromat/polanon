# R17 - weryfikacja napraw z R14, R15 i R16

Gałąź `audyt/0.5.2`, Python 3.12. `main` to `014bdbc` (`v0.5.2`) w osobnym worktree. `weryfikacja2` oznacza
`.venv312/bin/python benchmarks/weryfikacja2_audytu.py [NUMER ...]`. Dane i klucze zmyślone, bez sieci. To runda kontrolna:
w `polanon/` nic się nie zmieniło.

## 1. Najważniejsze

1. **Wszystkie 25 napraw działa dla zapisów, które miały testy.** 200 przypadków dowodowych: na `main` 200 pada, na gałęzi
   200 przechodzi.
2. **13 napraw jest potwierdzonych, 12 da się obejść** innym zapisem tego samego problemu.
3. **Żadna naprawa nie pogorszyła niczego, co mierzono.** Nie ma próby, która na `main` kończy się dobrze, a na gałęzi źle, a
   benchmarki wykrywania dają wynik identyczny z `main`. W R12 było inaczej: tam naprawa sama wprowadziła wyciek (A132).
4. **Najpoważniejsza luka to A143 (waga A).** Data urodzenia w arkuszu i CSV wychodzi jawnie, gdy nagłówek jest zawinięty
   w komórce („Data⏎urodzenia”), gdy tabela ma jedną kolumnę albo dwupoziomowy nagłówek.
5. Doszło 12 pozycji: A143-A154 (1 A, 4 B, 7 C). Wszystkie są otwarte i wszystkie występują też na `main`.

## 2. Naprawa po naprawie

`[odtworzone]` 153 próby, których nie było w testach R14-R16. Wynik inny niż `ok` ma 50 z nich na gałęzi, a na `main` 120.
Sześć z tych 50 to trzy próby A49
powtórzone dla A101, cztery to nazwy części, stylów i czcionek opisane w THREAT_MODEL, a jedna to znane A137.

| Naprawa | Czym próbowano obejść | Wynik |
|---|---|---|
| A41 ścieżka modeli | 12 zapisów: `..` w środku i na końcu, `.%2e`, `//`, `..;`, znaki pełnej szerokości, `%00`, `@host` | **domknięte** |
| A44 ciasteczka | ustawione w błędzie, w strumieniu i przed listą modeli | **domknięte** |
| A01 nagłówki klienta | `Via`, `True-Client-IP`, `CF-Connecting-IP`, `X_Forwarded_For`, `From` | **domknięte** |
| A53 obcy `Host` | kropka na końcu, port, wielkie litery, `127.0.0.1.nip.io`, dwie nazwy | **domknięte**; `[::1].zla.example` przechodzi, ale przeglądarka takiego adresu nie otworzy `[z kodu]` |
| A46 rozłączenie | Responses, Messages, przed pierwszym bajtem | **domknięte** dla strumieni; bez strumienia A136 |
| A47 `function_call` | dwa wybory naprzemiennie, brak `finish_reason`, `arguments: null` | **domknięte** |
| A49, A101 hasło z `--upstream` | hasło z `/` lub `#` bez kodowania, klucz w `?key=` | obejście: A148 |
| A52 klucz klienta | `OpenAI-Api-Key`, `Anthropic-Api-Key` | obejście: A149 |
| A57 klucz w błędzie | błąd w odpowiedzi 200, `event: error`, `errors`, zapis `\/` | obejście: A147 |
| A75 daty i PESEL-e w XLSX | 41 prób: 13 układów nagłówka daty, 6 zapisów PESEL-u, `_x000D_`, komórka `t="d"` | obejście: A143, A144; tekst bez zera dopisany do A137 |
| A78 pliki, które zajmują pamięć | arkusz pod nazwą `xl/media/`, formuła wspólna, `gridBefore` | obejście: A145 |
| A79 napis wspólny | napis z formatowaniem, `extract_text` | **domknięte** |
| A80 uszkodzone kopie | JSON z kilkoma rekordami, liczby `.0` i ujemne, numer jako klucz | obejście: A153 |
| A82 `meta` w Haystacku | `Decimal`, `numpy.int64`, bajty, klucze złożone, listy słowników | obejście: A150 |
| A83 cięte ustępy | obcięte spacje, odwrotna kolejność, ustępy poniżej 40 znaków | obejście: A154 |
| A84 połówka emoji | `_xD83D_` w XLSX | **domknięte** |
| A85 wspólne `id` | trzy dokumenty w dwóch kolejnościach | **domknięte** w jednej partii |
| A87 ostrzeżenia openpyxl | numer w komórce `t="d"`, oba wejścia | **domknięte** |
| A28 opis błędnej cyfry | PESEL, NIP, IBAN, dowód i REGON z błędną cyfrą po etykiecie | **domknięte**: kod robi to, co pisze THREAT_MODEL |
| A72 DOCX | nazwy plików, style, czcionki, `customXml`, cyfry w kratkach, ruby | obejście: A151, A144; nazwy części, stylów i czcionek THREAT_MODEL wymienia jako jawne |
| A73 XLSX | numer sklejany w formule, `.0`, znaki po `\` w formacie, `_x0035_` | obejście: A152 |
| A74 XLSM | podpis makr, `userCustomization`, arkusze makr, wielkie litery w nazwie | **domknięte** |
| A86 encja DTD | UTF-16, UTF-32, cp1250, gb18030, część w `word/media/` | obejście: A146 |
| A138 kolumna w formule | `T[[#All],[..]:[..]]`, `T[[#This Row],[..]]` | **domknięte** |

## 3. Nowe pozycje

| Pozycja | Waga | Co | Dowód | Propozycja naprawy |
|---|---|---|---|---|
| A143 | A | data urodzenia pod nagłówkiem zawiniętym, dwupoziomowym albo w tabeli z jedną kolumną | XLSX i CSV; przy jednej kolumnie token ma tylko pierwsza data | czytać kolumny z komórek, a nie z tekstu dzielonego na wiersze |
| A144 | B | PESEL wpisany po jednej cyfrze w komórkę, w DOCX i XLSX | wszystkie 11 cyfr w kopii | skleić jednocyfrowe komórki jednego wiersza |
| A145 | B | plik 4 KB ze scaleniem w części `xl/media/` i plik 105 KB z formułą wspólną | 9 s i 950 MB; ponad 30 s | liczyć każdą część; ograniczyć łączną długość formuł |
| A146 | C | encja DTD w części pod `word/media/` albo w kodowaniu gb18030 | numer w kopii | odmowa, gdy expat nie przeczyta części XML |
| A147 | C | klucz operatora w błędzie wysłanym z kodem 200 i w innych kształtach błędu | 9 z 12 prób | usuwać klucz także z odpowiedzi 200, która ma pole `error` |
| A148 | C | kawałek hasła z `--upstream` w wyjątku; `?key=` w banerze | `Invalid port: 'tajne'` | odmowa bez cytatu; parametry adresu poza banerem |
| A149 | C | klucz klienta w `OpenAI-Api-Key` lub `Anthropic-Api-Key` idzie do dostawcy | oba doszły | wyjąć `*-api-key` i `*-auth-token` z listy przedrostków |
| A150 | B | PESEL w `meta` jako `numpy.int64`, `Decimal` lub bajty | jawny w dokumencie | czytać `numbers.Integral` i `Decimal`, bajty odrzucać |
| A151 | B | `customXml`: znaczenie podaje tylko nazwa znacznika | `<dataUrodzenia>` i `<nazwisko>` jawne | nazwa znacznika jako etykieta, jak w `meta` |
| A152 | C | numer w formule jako dwa napisy lub `50810112354.0`, w formacie po `\`, w komórce jako `_x0035_` | jawny w kodzie | `.0` dodać do wzorca; dla reszty odmowa lub opis |
| A153 | C | plik `.json` z rekordem w każdym wierszu | po masce niepoprawny JSON, bez wycieku | czytać wiersz po wierszu |
| A154 | C | `index_chunks` z ustępami w odwrotnej kolejności albo krótszymi niż 40 znaków | 18 i 5 kawałków PESEL-u w 30 podziałach | opisać w README wymaganą kolejność i długość |

## 4. Testy dowodowe

`[odtworzone]` Dla każdego commitu z naprawą: testy z tego commitu na kodzie **tuż przed nim**, na kodzie po nim i na `main`.
Kolumny „przed” i `main` podają, ile przypadków pada; po poprawce wszystkie przechodzą.

| Commit | Pozycja | Przed | `main` | | Commit | Pozycja | Przed | `main` |
|---|---|---|---|---|---|---|---|---|
| `6af77b1` | A41 | 10/10 | 10/10 | | `71d87d1` | A80 | 14/14 | 14/14 |
| `314746e` | A44 | 1/1 | 1/1 | | `28ec429` | A80 | 1/1 | 1/1 |
| `80177a3` | A49, A101 | 2/2 | 2/2 | | `e8b4aec` | A84 | 2/2 | 2/2 |
| `473b1d1` | A01, A52 | 14/14 | 14/14 | | `15f5e82` | A83 | 23/23 | 23/23 |
| `1d07e3d` | A53 | 2/2 | 2/2 | | `408635d` | A82 | 16/16 | 16/16 |
| `3d3c865` | A46 | 2/2 | 2/2 | | `bd5b706` | A85 | 2/2 | 2/2 |
| `f96f9c7` | A47 | 8/8 | 8/8 | | `374ca91` | A86 | 1/1 | 1/1 |
| `67e498f` | A57 | 7/7 | 7/7 | | `b86add5` | A72 | 34/35 | 35/35 |
| `f9e764c` | A75 | 11/11 | 11/11 | | `2f65a39` | A74 | 1/1 | 1/1 |
| `c94b18b` | A78, A79 | 6/6 | 6/6 | | `5689f13` | A73, A138 | 27/30 | 30/30 |
| `d7689c1` | A87 | 2/2 | 2/2 | | `ed8a415` | (same testy) | 0/3 | 3/3 |
| `346d896` | A75 | 6/6 | 6/6 | | | | | |

- Końcowe wersje tych 60 testów razem: na `main` `200 failed in 56.23s`, na gałęzi `200 passed in 11.76s`.
- Cztery przypadki z `b86add5` i `5689f13` przechodzą już przed swoim commitem, bo zamknął je któryś z wcześniejszych
  commitów. W `5689f13` są to makro, formant i wstążka z `2f65a39`.
- `ed8a415` dodał testy po naprawie, więc na kodzie tuż przed nim przechodzą. Dowodem jest dla nich `main`.
- Pad na `main` nie zawsze znaczy błąd: R14 i R15 same podają 8 i 17 przypadków, które padają z braku ustawienia lub funkcji.

## 5. Poprzeczka i porównanie z R13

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

W głównym katalogu `ruff check .` nadal zgłasza błędy w nieśledzonym `narzedzia/test-naglowki.py`; dlatego poprzeczka idzie
w czystym worktree. Plik nie należy do audytu i nie był ruszany.

| Regresja | Wynik |
|---|---|
| `weryfikacja_audytu.py` (próby R12) | tylko dwa znane wyniki A134, jak w R12 |
| `run.py`, `run.py --ner`, `run_agent.py`, `run_agent.py --ner` | wyjście identyczne z `main` (`cmp`) |
| `weryfikacja2_audytu.py` | żadna próba nie jest gorsza niż na `main` |

## 6. Co okazało się nieprawdą

- **„Wszystkie naprawione”** (R14-R16): dla 12 z 25 tylko w sprawdzonych zapisach.
- **R15, A75: „data pod nagłówkiem”**: nie, gdy nagłówek ma w sobie nowy wiersz albo tabela ma jedną kolumnę.
- **R16: „Każde miejsce jest czytane”**: prawda, ale w `customXml` znaczenie niesie nazwa znacznika, której nikt nie czyta.
- **Komentarz w `_cells.py:225`**: „whatever a part is called” nie obejmuje części w katalogu `media/` (A145, A146).
- **Pierwsza wersja moich prób A75 była za łatwa.** Data stała tuż pod nagłówkiem i łapała ją zwykła reguła etykiety. Po
  przesunięciu jej do dalszych wierszy wyszedł wyciek z tabeli jednokolumnowej.

## 7. Czego nie sprawdzono

- Kopii w prawdziwym Wordzie i Excelu. Dotyczy to też twierdzenia, że nagłówki zawijane Alt+Enter są częste; to ocena.
- Prawdziwych dostawców. To, że OpenRouter wysyła błędy z kodem 200, znam z dokumentacji, nie z próby.
- Pomiarów czasu z R15 i R16 nie powtarzano. Nie sprawdzono też Windows, Pythona 3.11 i 3.13, OCR ani zbiorów zewnętrznych.
- Czy A145 zatrzyma też bramkę: bramka nie czyta plików Office, więc dotyczy to aplikacji, które wołają `mask_file`.
