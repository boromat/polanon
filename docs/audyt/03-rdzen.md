# R03 - rdzeń: niezmienniki, stan i współbieżność (polanon 0.5.2)

Stan: gałąź `audyt/0.5.2`, kod biblioteki identyczny z `v0.5.2`. Python 3.12, `pl_core_news_md` 3.8.0.
Etykiety jak w [01-mapa.md](01-mapa.md); znaleziska A29-A39 w [ZNALEZISKA.md](ZNALEZISKA.md).

Pomiary: `.venv312/bin/python benchmarks/niezmienniki_audytu.py CZĘŚĆ` (dalej: `niezmienniki CZĘŚĆ`),
bez sieci, każda część do ok. minuty. Wszystkie dane są zmyślone.

## 1. Najważniejsze

1. **Znana wartość potrafi wyjść jawnie (A29).** „Aneks dla Wróbla” dostaje maskę, a „Temat: Oferta
   Wróbla” w tym samym tekście nie, choć „Wróbla” jest już w zwróconym mapowaniu.
2. **Czas rośnie kwadratowo z liczbą osób (A30) i na dwóch rodzajach ciągów (A39).** 2000 osób w 74 KB
   tekstu to 7 s; 16 KB odwrotnych ukośników to 1,8 s.
3. **`enabled_entities("person,pesel")` po cichu wyłącza całe maskowanie (A31).**

Numeracja, determinizm i praca w wątkach na wspólnym `Anonymizer` są w porządku.

## 2. Niezmienniki

„Losowe” to `niezmienniki losowe 11` i `12`: 14 753 losowe teksty w rozmowach do 4 tur, same reguły.

| Niezmiennik | Wynik | Dowód |
|---|---|---|
| Te same wejścia, dwa niezależne procesy: te same tokeny, mapowanie i zakresy | spełniony | `[odtworzone]` skrót wyniku na próbkach repozytorium: 5 ziaren `PYTHONHASHSEED` z regułami, 2 ze spaCy, tokeny numerowane i stałe |
| To samo wejście drugi raz w tym samym procesie | spełniony dla reguł; ze spaCy zależy od pamięci podręcznej (A37) | `[odtworzone]` losowe: 0 różnic; `niezmienniki pamiec`: 4 z 272 akapitów |
| Ten sam tekst w następnej turze: te same tokeny | złamany rzadko (A29) | `[odtworzone]` losowe: 4 przypadki |
| Token nigdy nie zmienia wartości, wpis nie ginie, wejściowe mapowanie nietknięte | spełniony | `[odtworzone]` losowe: 0 naruszeń |
| Każde wystąpienie znanej wartości jest zamaskowane | **złamany** (A29) | `[odtworzone]` `niezmienniki formy`: 47 z 396 (reguły), 5 z 396 (spaCy) |
| Odtworzenie daje tę samą treść | spełniony | `[odtworzone]` losowe: 0 innych treści; 1023 razy inna pisownia (wersaliki, odstępy, +48), co README opisuje |
| Strumień pocięty dowolnie = odtworzenie całości | spełniony; wyjątek: strumień wzięty przed maskowaniem i token ponad 32 znaki (A34) | `[odtworzone]` losowe: 0 różnic |
| Kolejność kluczy mapowania nie ma znaczenia | złamany rzadko (A38) | `[odtworzone]` 7 z 22 988 tekstów; bez wycieku, odtworzenie poprawne |
| Ustęp wraca dokładnie z własnym mapowaniem | **złamany** (A32) | `[odtworzone]` `niezmienniki proby` |
| Brak przecieków między rozmowami na wspólnym `Anonymizer` | spełniony | część 3 |
| Numeracja w kolejności czytania, bez dziur; token wpisany przez użytkownika nie jest wydawany | spełniony | `[z kodu]` `pipeline.py:178`, `pipeline.py:530`; pokryte testami |
| Pusty tekst, tekst bez danych, `\0`, znaki sterujące, RTL | spełniony | `[odtworzone]` wraca bez zmian |
| Limit rozmiaru | brak limitu w bibliotece | `[odtworzone]` 1 MB przechodzi; koszt w części 5 |

## 3. Współbieżność `[odtworzone]`

`niezmienniki watki`: 8 wątków, 200 rozmów po dwie tury, po każdej `_matching.forget()` jak w bramce;
wzorcem jest przebieg szeregowy.

| Układ | Reguły (`python -X dev`) | Ze spaCy, bez pamięci podręcznej |
|---|---|---|
| Wspólny `Anonymizer`, 3 przebiegi | 0, 0, 0 różnic z 200 | 0, 0, 0 |
| Osobne `Anonymizer` (8) | 0 | nie mierzono (pamięć) |
| `asyncio.gather` na wspólnym | 0 | 0 |
| Jedna `MaskedTurn` w 8 wątkach | 15 z 48 osób źle odtworzonych (A33) | - |

- **`Anonymizer` nie trzyma stanu rozmowy** `[z kodu]`; pamięci modułów to `lru_cache` i słowniki pod
  blokadą. Próba nie dowodzi bezpieczeństwa spaCy, ale obala najprostszą obawę z A03.
- **Stan rozmowy trzyma wołający.** Dwa równoległe wywołania z tym samym mapowaniem wydają ten sam
  `<OSOBA_2>` dwóm osobom, a po złączeniu mapowań wraca cudze nazwisko (A33).
- **Indeks jest odporny** `[odtworzone]`: 700 dokumentów, `digits=6` dla wymuszenia kolizji, 8 wątków:
  55 kolizji, 0 błędów, 0 źle odtworzonych ustępów, 0 tokenów z cudzą wartością, 700 z 700 pytań trafia. (Jednorazowy skrypt, nie ma go w `niezmienniki`; tak samo
  próby bramki, wersji mapowania i ziaren hasha.)

## 4. Znaleziska

### A29 (A) - forma nazwiska zamaskowana raz zostaje jawna gdzie indziej

`Umowę podpisał Paweł Wróbel. Aneks dla Wróbla.\nTemat: Oferta Wróbla` daje
`... Aneks dla <OSOBA_1:nazwisko:dopełniacz>.\nTemat: Oferta Wróbla`; `leaked_tokens` zgłasza wyciek.
To wynik samych reguł. Domyślna konfiguracja ze spaCy ten przykład łapie, ale tak samo przepuszcza
„Kwiatka” (Marek Kwiatek).

- **Przyczyna** `[z kodu]`: `form_matches` (`pipeline.py:674`) maskuje formę tylko tam, gdzie wielka litera
  wskazuje nazwisko, a po innym słowie z wielkiej litery nie wskazuje. Zamaskowana forma trafia do
  mapowania jako znana wartość, ale tekst nie jest już przeszukiwany drugi raz.
- **Gdzie:** `anonymize`, `anonymize_sync`, `turn.mask`, `mask_chunks`. Nie dotyczy `mask_messages` (0 z 396,
  bo maskuje ponownie, gdy mapowanie urosło) ani `index_chunks` w próbie.
- **Skala:** szablony „Temat: Oferta X”, „Załącznik nr 2 - Oświadczenie X” i samo „X” w wierszu. Udział
  zależy od doboru szablonów, więc nie jest to odsetek dla zwykłych tekstów.
- **Kierunek naprawy:** po przydzieleniu tokenów szukać nowych form jak każdej znanej wartości.

### A30 (B) - czas kwadratowy względem liczby osób

`[odtworzone]` `niezmienniki wzrost`, same reguły:

| Osób | Ta sama proza 82 KB, osoby w mapowaniu | Lista osób i każde nazwisko osobno |
|---|---|---|
| 0 | 0,43 s | - |
| 500 | 1,07 s | 0,62 s (19 KB) |
| 1000 | 1,63 s | 1,90 s (37 KB) |
| 2000 | 2,84 s | 7,01 s (74 KB) |

Przyczyny z profilu: `logins_of` (`_known_parts.py:212`) sprawdza każde słowo małymi literami z każdym
nazwiskiem, a `_surname` (`pipeline.py:213`) dla każdego samotnego nazwiska przechodzi po wszystkich
osobach. Naprawa: słownik form nazwisk zamiast pętli.

### A39 (B) - czas kwadratowy na ciągach `\\\\\\...` i `Aa-Aa-...`

16 000 znaków: 1,79 s i 2,30 s; podwojenie długości to czterokrotność czasu. Przez bramkę 16 KB
ukośników też zajmuje 1,8 s, a jej limit treści to 10 MB. Winne `[odtworzone]`: wzorzec `\\+` w `_view.py:41`,
próbowany od każdej pozycji ciągu, i `ADDRESS_BEFORE_POSTCODE_PATTERN` w `recognizers_pl.py:307`.
Pozostałe 37 sprawdzonych wzorów powtórzeń rośnie liniowo.

### A31 (B) - `enabled_entities` po cichu wyłącza maskowanie

`"person,pesel"` i `"PERSON;PESEL"` dają pusty zbiór, a `Anonymizer(enabled=set())` przyjmuje go bez słowa
i przepuszcza wszystko. Docstring mówi, że nieznane nazwy są pomijane, ale konstruktor `Anonymizer`
odrzuca literówki właśnie po to, by nie wyłączały maskowania.

### A32 (B) - `mappings[i]` nie odtwarza ustępu dokładnie

README (sekcja o indeksie) i docstring `MaskedChunks` obiecują ustęp „dokładnie jak zapisany”. Mapowanie
ma jedną wartość na token, więc druga pisownia w tym samym ustępie ginie (`index.py:386`). Z tokenami
stałymi dotyczy to przypadków: „podpisał Jan Kowalski. Pełnomocnik Jana Kowalskiego” wraca jako
„Pełnomocnik Jan Kowalski”. Z numerowanymi tylko wersalików i zapisu numerów.

### A33 (B) - równoległe wywołania jednej rozmowy zamieniają osoby

Docstring `Anonymizer` pozwala dzielić instancję i zaraz obok każe podawać mapowanie rozmowy, ale nie mówi,
że wywołania jednej rozmowy muszą iść po kolei. Ostrzega tylko `MaskedTurn` i opis rozszerzenia. Skutek jest
cichy: „Dzwoniła Anna Nowak.” wraca jako „Dzwoniła Piotr Zieliński.”. Minimum to zdanie w dokumentacji.

### A35 (B) - wynik narzędzia w JSON: urwane emoji, `1e999`, głębokie zagnieżdżenie

`_json_text` (`turn.py:493`) czyta JSON i zapisuje go od nowa:

- `{"t": "ok \ud83d"}` (emoji ucięte w połowie) to poprawny tekst ASCII, a po maskowaniu ma samotny
  surogat, którego `httpx` nie zakoduje. Bez polanon to samo zapytanie się buduje. **Bramka kończy się wtedy
  nieobsłużonym `UnicodeEncodeError`**, także gdy surogat jest w zwykłej treści wiadomości.
- `1e999` zmienia się w `Infinity`, czyli niepoprawny JSON, wbrew docstringowi `mask_messages`.
- 3000 poziomów zagnieżdżenia daje surowy `RecursionError` zamiast `MaskingUnavailableError`, w bramce też.

W żadnym z tych przypadków nic nie wychodzi do dostawcy.

### Pozostałe (C)

- **A34** - `StreamRestorer` liczy najdłuższy token przy utworzeniu. Wzięty przed maskowaniem zostawia w
  odpowiedzi token dłuższy niż 32 znaki: `Pseudonyms(digits=24)` albo własny typ o długiej nazwie.
- **A36** - zły typ daje `AttributeError`/`TypeError` z głębi (`mapping` z liczbą lub `None`, `allowlist`
  jako lista, `pseudonyms` jako bajty, `known=[None]`, tekst `None`). `turn.mask` i `mask_query` sprawdzają typ.
- **A37** - pamięć słów (`_words`) wypiera tekst wciąż używany, bo trafienie odświeża tylko `_found`. Filtr ML
  jest wtedy pomijany i ten sam tekst dostaje więcej tokenów. Kierunek bezpieczny; przy domyślnych 20 000
  tekstów dotyczy długo działającej bramki.
- **A38** - odmienione nazwisko z twardą spacją lub złamaniem wiersza dostaje drugi token tej samej osoby, a
  który z nich dostanie kolejna forma, zależy od kolejności kluczy. JSONB w PostgreSQL ją zmienia.

## 5. Koszt (wejście do R09) `[odtworzone]`

Ryzen 5 4500U, próbki repozytorium powielone do rozmiaru, pamięci podręczne czyszczone przed każdym
przebiegiem. `niezmienniki koszt [--ner]` i `koszt-1mb [--ner]`.

| Rozmiar | Reguły: czas | tracemalloc szczyt / zostaje | RSS szczyt | Ze spaCy: czas | tracemalloc szczyt / zostaje | RSS szczyt |
|---|---|---|---|---|---|---|
| 1 KB (21 zakresów) | 10,7 ms | 0,06 / 0,03 MB | 31 MB | 32,9 ms | 3,78 / 0,08 MB | 337 MB |
| 100 KB (ok. 1600) | 0,95 s | 7,2 / 1,0 MB | 55 MB | 3,04 s | 363,11 / 1,89 MB | 740 MB |
| 1 MB (ok. 16 000) | 9,9 s | nie mierzono | 103 MB | 46,3 s | nie mierzono | 798 MB |

Mediana z 20, 3 i 1 powtórzenia. RSS ze spaCy obejmuje model (ok. 337 MB).

- Czas jest liniowy względem długości przy stałej liczbie wartości; z liczbą osób już nie (A30).
- Ze spaCy szczyt pamięci wyznacza kawałek 100 000 znaków podawany modelowi (`CHUNK_CHARS`), nie dokument.
- Odtworzenie 1 MB tekstu trwało ok. 55 ms.

## 6. Serializacja mapowania `[odtworzone]`

| Próba | Wynik |
|---|---|
| `json.dumps` -> `loads` -> `dumps` | bajty i kolejność identyczne |
| `save_mapping` -> `load_mapping` | równe, w tej samej kolejności |
| Plik klucza ucięty, zmieniony, pusty, obcy | `CorruptKeyFileError`; nowszy format: `UnsupportedKeyFileError`; złe hasło: `WrongPasswordError` |
| Uszkodzony JSON w CLI (ucięty, lista, liczba jako wartość, pusty) | kod 2 i komunikat bez treści pliku |
| Samotny surogat w wartości | `UnicodeEncodeError` (podklasa `ValueError`), stary plik cały |
| Mapowanie z 0.4.0, 0.4.8 i 0.5.0 w 0.5.2 | odtworzenie dokładne, następna tura bez wycieku |
| Mapowanie z 0.5.2 w 0.4.0 i 0.4.8 | tekst **nie wraca w całości**: starsze wersje nie znają `<OSOBA_1:nazwisko>` |

Ostatni wiersz ma znaczenie przy cofaniu wersji i przy wdrożeniu, w którym dwie wersje działają obok siebie.
Mapowanie nie ma numeru wersji, więc starsza biblioteka nie zgłosi niezgodności.

## 7. Czego nie sprawdzono

- Arbitra (brak modelu FastPDN) i sędziego (etap 2) pod kątem współbieżności i niezmienników.
- Losowych rozmów ze spaCy: niezmienniki z części 2 badano na regułach, ze spaCy tylko osobne próby.
- Pythona bez GIL i zapisu do magazynu mapowań z wielu procesów.
- Poprawek: kierunki napraw są wnioskiem z kodu, żadnej nie wykonano próbnie.
