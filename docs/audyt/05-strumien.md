# R05 - strumień, odtwarzanie, kontrola odpowiedzi i tura z narzędziami (polanon 0.5.2)

Stan: gałąź `audyt/0.5.2`, kod biblioteki identyczny z `v0.5.2`. Python 3.12. Etykiety jak w
[01-mapa.md](01-mapa.md); znaleziska A59-A70 w [ZNALEZISKA.md](ZNALEZISKA.md).

Pomiary: `.venv312/bin/python benchmarks/strumien_audytu.py CZĘŚĆ` (dalej: `strumien CZĘŚĆ`), każda część
poniżej minuty, bez sieci, na zmyślonych danych i samych regułach (spaCy tylko w `kontrola --ner`).

## 1. Najważniejsze

1. **Sam strumień jest solidny.** Na 13 839 podziałów 17 odpowiedzi różnice (853) dały tylko dwie, z
   dopiskiem dłuższym niż jakikolwiek polski przypadek (A69). Bufor nie rośnie.
2. **Data urodzenia jako obiekt `date` wychodzi jawnie (A59)**, dokładnie na drodze z README:
   `mask_data(result, default=str)`. Ta sama data jako tekst jest maskowana.
3. **PESEL, NIP i telefon jako liczby w JSON-ie narzędzia wychodzą jawnie (A61)**, także przez bramkę i także
   wtedy, gdy ta sama wartość ma już token. Ostatnia kontrola milczy.
4. **Ostatnia kontrola nie widzi samego nazwiska (A62)**, choć THREAT_MODEL to obiecuje.

## 2. Podziały strumienia `[odtworzone]`

`strumien podzialy`: wynik strumienia porównany bajt w bajt z `Anonymizer.restore` całości.

| Podział | Prób | Różnych | Wynik |
|---|---|---|---|
| co 1, 2, 3, 5, 7 znaków | 85 | 8 | OK poza A69 |
| każdy na 2 części (w tokenie, między nazwą a numerem itd.) | 540 | 10 | OK poza A69 |
| każdy na 3 części | 8046 | 354 | OK poza A69 |
| przed i po każdym `<`, `>`, `/`, `_`, `:` | 17 | 2 | OK poza A69 |
| losowe, po 300 na odpowiedź | 5100 | 473 | OK poza A69 |
| po 1, 2, 3 bajty z dekoderem przyrostowym (środek `ł`, emoji) | 51 | 6 | OK poza A69 |
| **razem** | **13 839** | **853** | wszystkie 853 w dwóch odpowiedziach z A69 |
| wszystkie 2^(n-1) podziały trzech krótkich tekstów | 11 264 | 0 | OK |
| argumenty JSON z `escape=`, wartość z cudzysłowem | 1301 | 0 | OK |

Bez różnic: tokeny sklejone, `<<OSOBA_1>>`, `</b>`, emoji ZWJ, znaki złożone, blok kodu, JSON, `a < b`,
token ucięty na końcu, koniec wiersza w tokenie oraz wartość, która sama wygląda jak token.

`StreamRestorer` przyjmuje `str`. Kto dekoduje bajty kawałkami bez dekodera przyrostowego, traci emoji
i polskie litery przed odtworzeniem; to błąd wołającego, README mogłoby o nim wspomnieć.

## 3. Tokeny przekręcone przez model `[odtworzone]`

`strumien tokeny`. „Zgłoszone” znaczy: przez `unknown_tokens` albo `sweep`.

| Zapis | Odtworzony | Zgłoszony |
|---|---|---|
| `<OSOBA_1>` w bloku kodu, `<OSOBA_1><PESEL_1>`, `<OSOBA_1:Celownik>` | tak | - |
| `<OSOBA_1:Wichrowski>` | tak, dopisek znika | nie |
| `<OSOBA_99>`, `<PERSON_1>`, `<OSOBA_01>` | nie | tak |
| `<OSOBA_>`, `<osoba_1>`, `<Osoba_1>`, `<OSOBA 1>`, `<OSOBA-1>`, `<OSOBA_1 >`, `< OSOBA_1>` | nie | **nie** (A60) |
| `<OSOBA\_1>`, `&lt;OSOBA_1&gt;`, `%3COSOBA_1%3E`, `\u003cOSOBA_1\u003e` | nie | **nie** (A60) |
| `OSOBA_1`, `[OSOBA_1]`, `</OSOBA_1>`, `<OSOBA_1/>`, znak zerowej szerokości w środku | nie | **nie** (A60) |
| `<OSOBA_1: celownik>`, `<OSOBA_1:dopełniacz lp>`, przypadek w zapisie NFD | nie | **nie** (A60) |

To nie są wycieki: czytelnik widzi token zamiast nazwiska. Nieznany token nigdy nie dostał cudzej wartości.

## 4. Kontrola odpowiedzi: `sweep` `[odtworzone]`

`strumien kontrola`, z `--ner` ten sam wynik.

| Próba | Wynik |
|---|---|
| Dane zmyślone przez model (telefon, PESEL, e-mail, NIP, IBAN, osoba, data urodzenia) | 9 z 9 zgłoszone |
| 13 dokumentów z `benchmarks/samples`, zamaskowane i odtworzone | 0 alarmów |
| Znane wartości zapisane inaczej | **11 z 15 fałszywych alarmów** (A64) |
| Zwykłe zdania bez danych | 3 z 10: kwota i ułamek jako telefon (A22), numer zamówienia jako REGON |
| Model podaje prawdziwy PESEL z mapowania bez tokenu | `is_clean` (A70); `leaked_tokens` go wskazuje |

Czy raport trzyma wartości: `new_spans` ma tylko pozycje, typ i nazwę reguły, więc jest bezpieczny.
Wyjątkiem jest `unknown_tokens`, gdy model wpisze wartość jako numer tokenu (A70). `ReplacementReport` trzyma
oryginały celowo i dokumentacja o tym uprzedza.

## 5. Tura z narzędziami `[odtworzone]`

`strumien tura`:

| Sytuacja | Wynik |
|---|---|
| Tekst i dwa wywołania narzędzi w jednej wiadomości | maskowane i odtworzone jak oryginał |
| Nieznany token od narzędzia (`<OSOBA_2>`) | zostaje; nowa osoba dostaje `<OSOBA_3>`; dobrze |
| Token o zajętym numerze od narzędzia | czytany jako osoba z tej tury; udokumentowane, `plain_input=True` to wyłącza |
| Nowa tura z `mapping=` poprzedniej | ten sam token; dobrze |
| Strumień ucięty w tokenie, dalszy ciąg w nowym odtwarzaczu | token nieodtworzony (A67) |
| Dwa wyniki narzędzi, nazwisko rozpoznane dopiero w drugim | pierwszy wychodzi z nazwiskiem (A65) |
| Data jako obiekt, liczby w JSON-ie | jawne (A59, A61) |
| Blok, którego nie da się zamaskować | domyślnie odmowa; dobrze |

## 6. Pamięć i czas `[odtworzone]`

`strumien pamiec`: po 0,5 MB i po 2 MB strumienia `tracemalloc` pokazuje to samo: zostaje 536 B, szczyt
5,6 KB. Odtwarzacz nie trzyma historii. Na złośliwych ciągach (`<AAAA...`, `<A_1:aaa...`) bufor nie
przekracza 32 znaków, a 2 MB w jednym kawałku trwa do 0,15 s. `sweep` na 5, 9 i 18 tys. znaków zajmuje
0,04, 0,07 i 0,14 s, czyli rośnie liniowo.

## 7. Znaleziska

### A59 (A) - data urodzenia jako obiekt `date` wychodzi jawnie

`mask_data({"data_urodzenia": date(1985, 3, 12)}, default=str)` daje `'1985-03-12'`, a z tekstem
`<DATA_URODZENIA_1>`. `_under_key` (`polanon/turn.py:484`) dodaje etykietę tylko wartości, która już jest
tekstem, a `default` działa dopiero później. Sterowniki baz zwracają właśnie `date`. Tak samo `datetime` i lista
dat pod tym kluczem. **Naprawa:** zastosować `default` przed sprawdzeniem klucza i zejść do list. Próba poza
repozytorium: `date` pod kluczem jest maskowane, a zwykła data pod innym kluczem zostaje.

### A61 (A) - identyfikatory jako liczby w JSON-ie narzędzia

`{"pesel": 44051401359, "nip": 5260250274, "telefon": 601234567}` w wiadomości `tool` wychodzi bez zmian, choć
ten sam PESEL w pytaniu dostał token. Ten sam tekst w wiadomości `user` jest maskowany. `_walk`
(`polanon/turn.py:454`) przepuszcza liczby, a `_texts` (`polanon/leaks.py:75`) ich nie czyta, więc bramka
wysyła je bez odmowy (sprawdzone przez `mask_chat_request`). README mówi o liczbach tylko przy `mask_data`.
**Naprawa:** maskować zapis dziesiętny liczby i podmieniać ją na token, gdy coś wykryto; to samo w kontroli.
Próba poza repozytorium zadziałała, ale `"kwota": 123456789` stała się telefonem (A22). Bezpieczniej zacząć od
wartości już znanych i liczb z sumą kontrolną, a telefon brać tylko po nazwie klucza.

### A62 (B) - `leaked_tokens` i `mask_known_values` nie widzą samego nazwiska

Przy mapowaniu `<OSOBA_1>` = „Jan Wichrowski” tekst „Dzwonił pan Wichrowski.” maskowanie zamienia na
`<OSOBA_1:nazwisko>`, a obie kontrole przepuszczają (4 z 4 nazwisk). `docs/THREAT_MODEL.md:50` mówi, że
`mask_known_values` robi to samo co maskowanie, a docstring `leaked_tokens`, że szuka „by the rules the masking
itself follows”. Szukane są tylko całe wartości (`polanon/pipeline.py:326`), bez części z `_known_parts`.
Dotyczy też ostatniej kontroli bramki. **Naprawa:** dołączyć części znanych osób; do tego czasu poprawić opis.

### A65 (B) - wyniki narzędzi maskowane po kolei

Pętla z README maskuje każdy wynik osobnym `mask_data`. Notatka „Wichrowski prosi o fakturę” wychodzi jawnie, gdy
„Jan Wichrowski” jest dopiero w następnym wyniku **tego samego żądania**; oba razem w jednym `mask_data` są
maskowane. `leaked_tokens` tego nie zgłosi (A62). **Naprawa:** w README zebrać wyniki i zamaskować je razem.

### A66 (B) - odtworzenie w tekście JSON psuje JSON

Firma `Zakład "Wichura" Sp. z o.o.` odtworzona przez `turn.restore` w `{"firma": "<FIRMA_1>"}` daje JSON, którego
nie da się wczytać. To samo dzieje się w `restore_data`, gdy argument narzędzia sam jest tekstem JSON (`body`
żądania HTTP). `MaskedTurn.stream_restorer()` nie ma parametru `escape`, choć `StreamRestorer` go ma. Po
`json.loads` wszystko działa, a bramka używa `escape`. **Naprawa:** `escape` w metodach tury i odtwarzanie
zagnieżdżonego JSON-a wartość po wartości, tak jak robi to maskowanie.

### A60 (B) - przekręcony token ginie po cichu

Wszystkie 20 zapisów oznaczonych w części 3 jako A60 nie wraca i nikt o tym nie mówi, a `sweep` daje `is_clean`.
Częste powody to ucieczka znaków w Markdownie, HTML i adresy URL. **Naprawa:** `unknown_tokens` i `sweep`
powinny zgłaszać zapisy podobne do tokenu, którego etykieta i numer są w mapowaniu. Odtwarzać można najwyżej
jednoznaczne: `\_`, `&lt;...&gt;` i spację przy nawiasie. Strumień musiałby wtedy wstrzymywać dłuższe fragmenty.

### A64 (B) - fałszywe alarmy o własnych danych rozmowy

`sweep` zgłasza jako nowe: „Panie Janie”, „Pani Anno”, „J. Kowalski”, „Kowalski Jan”, telefon bez `+48` lub z
myślnikami, rachunek bez `PL` i datę urodzenia w innym zapisie. Zwrot grzecznościowy jest w prawie każdym mailu,
więc alarm szybko przestaje cokolwiek znaczyć. **Naprawa:** porównywać numery po cyfrach, daty po wartości, a imię
i inicjał uznać za znane, gdy zgadzają się z osobą z mapowania.

### Pozostałe (C)

- **A63** - `leaked_tokens` nie widzi też wartości przy powtórzonym kluczu JSON (`{"a": PESEL, "a": "x"}`:
  `json.loads` gubi pierwszą), w `bytes` i w zbiorach. Klucze i pola `id`, `name`, `type` bez spacji są pomijane
  celowo i dokument to mówi, ale obejmuje to także `{"name": "Kowalski"}` z książki adresowej.
- **A67** - odpowiedź ucięta w środku tokenu i dokończona w następnym wywołaniu zostaje z rozciętym tokenem, bo
  dokumentacja każe brać nowy odtwarzacz na odpowiedź. Ten sam odtwarzacz bez `flush()` działa; dopisać to.
- **A68** - `unknown_blocks="drop"` może zostawić wiadomość z `content: []`. Czy dostawca ją odrzuci, nie
  sprawdzałem. Osobno: `default`, który zwraca słownik z datą, kończy się `TypeError`, bo `_walk` nie podaje go
  dalej (`polanon/turn.py:466`), choć opis porównuje go do `json.dumps`.
- **A69** - `<OSOBA_1:dopełniaczliczbypojedynczej>` w całości wraca jako „Jan Kowalski”, a w strumieniu zostaje
  tokenem, jeśli granica kawałka wypadnie za limitem 21 znaków (`polanon/stream_restore.py:186`). Ujednolicić
  limit we wzorcu i w strumieniu. Pokrewne A34: limit długości samego tokenu.
- **A70** - `<PESEL_02070803628>` trafia do `unknown_tokens` razem z numerem, więc takiej listy nie wolno
  bezwarunkowo logować. Prawdziwa wartość podana przez model bez tokenu znaczy, że musiał ją gdzieś dostać, a
  `sweep` uznaje ją za znaną. Wykrywa to `leaked_tokens(odpowiedź_przed_odtworzeniem, mapping)`; warto opisać.

## 8. Kolejność napraw (R10-R12)

A59 i A61 (wycieki), potem A62 z A65, dalej A66, A60 i A64. A69 to mała zmiana, a A67 i A70 głównie dokumentacja.
Poza A59 i A61 kierunki napraw są wnioskiem z kodu, nie wypróbowano ich. A61 wymaga pomiaru
`run_agent.py --ner`, bo może dodać fałszywe alarmy.

## 9. Czego nie sprawdzono

- Zachowania prawdziwych modeli: jak często przekręcają tokeny, nie wiadomo. Lista z części 3 jest ułożona ręcznie.
- `PolanonStreamRestorer` z integracji Haystack i strumieni bramki (te badała R04).
- Tury używanej z wielu wątków (A33) i strumienia przy tokenach stałych z klucza `Pseudonyms`.
- `sweep` na długich tekstach ze spaCy i odpowiedziach w innych językach; zbiór zdań do fałszywych alarmów jest mały
  i dobrany ręcznie, więc 11 z 15 nie jest częstością w praktyce.
