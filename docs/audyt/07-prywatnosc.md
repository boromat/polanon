# R07 - prywatność samych mechanizmów: klucz, pseudonimy, raport, logi, komunikaty (polanon 0.5.2)

Stan: gałąź `audyt/0.5.2`, kod biblioteki identyczny z `v0.5.2`. Python 3.12.14, cryptography 51.0.1,
openpyxl 3.1.5, pypdf 7.4.2, spaCy 3.8.21. Etykiety jak w [01-mapa.md](01-mapa.md); znaleziska A87-A104 w
[ZNALEZISKA.md](ZNALEZISKA.md).

Pomiary: `.venv312/bin/python benchmarks/prywatnosc_audytu.py CZĘŚĆ` (dalej: `prywatnosc CZĘŚĆ`), bez sieci, na
zmyślonych danych. Każda część trwa kilka sekund. Znacznikiem jest nazwisko `Zymuntowna123` i zmyślony PESEL.

## 1. Najważniejsze

1. **Własne komunikaty biblioteki trzymają obietnicę, z jednym wyjątkiem: nazwy plików w logu (A91).** Wartość
   wychodzi tam, gdzie mówi ktoś inny: openpyxl w ostrzeżeniu (A87), dołączona przyczyna wyjątku (A89), `repr`
   wyniku (A90).
2. **PESEL w komórce arkusza sformatowanej jako data trafia na stderr albo do logu (A87).**
3. **`Anonymizer` z generatorem albo pustą listą detektorów niczego nie maskuje i nie zgłasza błędu (A88).**
4. **Czas odpowiedzi bramki zdradza, czy ktoś już wysłał dany tekst (A92)**: 5,4 ms zamiast 10,8 ms.
5. Plik klucza i pseudonimy są zrobione poprawnie: nie znalazłem błędu w kryptografii, tylko brak
   ostrzeżeń przed słabym hasłem i słabym kluczem (A97, A98).

## 2. Obietnica, sprawdzenie, wynik

| Obietnica | Gdzie | Sprawdzenie | Wynik |
|---|---|---|---|
| Błędy i logi nie zawierają wartości | SECURITY.md:16, THREAT_MODEL.md:57 | 36 ścieżek ze znacznikiem, przegląd wszystkich `raise`, `logger`, `print` | **częściowo**: A87, A89, A91, A96 `[odtworzone]` |
| Sędzia, który pada, nie cytuje treści ani klucza | THREAT_MODEL.md:58 | `prywatnosc komunikaty`, kod | dotrzymana; `from None` odcina przyczynę `[odtworzone]` |
| Log bramki: ścieżka, status, czas, liczby | README.md:705 | cztery wywołania, log na DEBUG | dotrzymana w tych próbach; wyjątki w A49, A50 `[odtworzone]` |
| Komunikat o pliku klucza nie zawiera wartości ani hasła | README.md:970 | złe hasło, ucięty plik, plik jawny, zły typ | dotrzymana `[odtworzone]` |
| AES-256-GCM, Argon2id 64 MiB, 3 przebiegi, 4 tory | README.md:965 | kod | zgodne `[z kodu]` |
| Sól i nonce nowe przy każdym zapisie | README.md:966 | 20 zapisów, 20 różnych par; źródłem jest `secrets` | dotrzymana `[odtworzone]` |
| Plik klucza czyta tylko właściciel | keyfile.py:108 | `umask 000`, także nad plikiem 644 | 600 w obu przypadkach `[odtworzone]` |
| `--mapping` i `--report` tylko dla właściciela | `__main__.py`:730 | nad istniejącym plikiem 644 | 600 `[odtworzone]` |
| Klucza `Pseudonyms` nie widać i nie da się go zapisać | THREAT_MODEL.md:162 | `repr`, `pickle`, `copy`, `deepcopy` | dotrzymana `[odtworzone]` |
| PESEL-e z kluczem: kwadrans na rdzeń | THREAT_MODEL.md:159 | 660 tys. HMAC/s, 4,6e8 numerów | 12 minut, zgodne `[policzone]` |
| Kolizje są wykrywane i drugi token jest dłuższy | pseudonyms.py:16 | wymuszona kolizja przy 6 cyfrach | 6 i 10 cyfr, zgodne `[odtworzone]` |
| Lista dozwolonych nie zwalnia identyfikatora | THREAT_MODEL.md:125 | PESEL na liście | nadal maskowany `[odtworzone]` |
| Literówka w typie nie wyłącza maskowania | `__init__.py`:368 | cztery warianty | odmowa; pusty zbiór przechodzi (A31), a lista detektorów nie jest sprawdzana (A88) `[odtworzone]` |
| Klucze porównywane w stałym czasie | THREAT_MODEL.md:249, :311 | wszystkie miejsca z `compare_digest` | dotrzymana: app.py:567, :690, :691, keyfile.py:239 `[z kodu]` |
| Po wywołaniu proces zapomina wartości | THREAT_MODEL.md:258 | pamięć podręczna modelu po `forget()` | **częściowo**: zostaje skrót SHA-256 bez klucza (A100) `[odtworzone]` |
| Raport jest wrażliwy jak mapowanie | README.md:992 | przykład z README | **przykład zapisuje go z prawami 644** (A93) `[odtworzone]` |

## 3. Ścieżki błędów `[odtworzone]`

36 prób w `prywatnosc komunikaty`. „Łańcuch” to przyczyna, którą wypisuje `logger.exception`. Poniżej tylko próby,
w których znacznik gdzieś się pojawił; w pozostałych nie było go nigdzie.

| Próba | treść | `repr` | łańcuch | log | stderr |
|---|---|---|---|---|---|
| plik z nazwiskiem w nazwie | - | - | - | **tak** | - |
| XLSX, PESEL w komórce typu data (`extract_text`, `mask_file`) | - | - | - | - | **tak** |
| połówka emoji w wartości (`save_mapping`, tokeny stałe) | - | **tak** | - | - | - |
| własny detektor pada, `Anonymizer` | **tak** | **tak** | **tak** | - | - |
| własny detektor pada, `MaskedTurn` i `mask_file` | - | - | **tak** | - | - |
| magazyn indeksu pada | - | - | **tak** | - | - |
| tekst w polu typu (`Span`, `enabled`) | **tak** | **tak** | **tak** | - | - |
| CLI bez `--mapping` | - | - | - | - | **tak** |

Wyjątek własnego detektora w `Anonymizer` przechodzi bez zmian, więc jego treść jest sprawą autora. Tekst w polu
typu wymaga błędu w kodzie aplikacji. CLI bez `--mapping` wypisuje mapowanie na stderr zgodnie z README. Tych
trzech nie liczę jako znalezisk.

Wartość widać też w `repr` klas `AnonymizationResult`, `MaskedChunks`, `ReplacementReport` i `StoredValue`. Nie widać
jej w `MaskedTurn`, `SweepReport`, `StreamRestorer`, `InMemoryMappingStore` ani `Pseudonyms`.

## 4. Plik klucza

- **Parametry.** Zgodne z drugim zaleceniem RFC 9106. W pliku jest tylko numer formatu, a z niego wynikają
  parametry. To dobre rozwiązanie: podmieniony plik nie wymusi ani słabszych, ani rujnująco drogich. `[z kodu]`
- **„Złe hasło” i „uszkodzony plik” są rozróżniane, celowo.** Atakującemu nic to nie daje: kto ma plik, i tak
  sprawdza hasło offline znacznikiem GCM. Czas jest ten sam, 120-123 ms. Nie jest to znalezisko. `[odtworzone]`
- **Słabe hasła.** Puste jest odrzucane, `x`, spacja i `1234` przechodzą bez słowa. Cztery cyfry to 10 000 prób po
  ok. 0,12 s, czyli ok. 20 minut jednym procesem (A98). `[policzone]`
- **Klucz w pamięci.** Biblioteka nie zapisuje hasła ani klucza na dysk. Nie zeruje ich też po użyciu, czego w
  Pythonie nie da się zrobić pewnie. `[z kodu]`
- **Dowiązanie.** Zapis przez dowiązanie symboliczne zastępuje dowiązanie, a plik docelowy zostaje ze starym
  mapowaniem i starym hasłem (A104). `[odtworzone]`

## 5. Pseudonimy

- **Klucz podaje aplikacja, biblioteka go nie losuje.** Sprawdza długość, nie losowość: 32 bajty zerowe i
  `haslo123` powtórzone cztery razy przechodzą (A97). `[odtworzone]`
- **Bez klucza** token zdradza typ, powtórzenia i to, że doszło do kolizji (dłuższy numer). Ślepy strzał trafia w
  dany token raz na 10^12. Rozkład pierwszej cyfry jest równomierny: 5 ze 100 kluczy ponad progiem 5%. `[policzone]`
- **Z kluczem** wszystkie PESEL-e to 12 minut na rdzeń, co THREAT_MODEL uczciwie opisuje. `[policzone]`
- **Odcisk** zawiera w sobie token, więc niczego nowego nie zdradza. `[odtworzone]`
- **`digits=6`** jest dozwolone bez ostrzeżenia: przy 1000 wartości jednego typu szansa na kolizję to ok. 39%, a w
  osobno maskowanych dokumentach bez wspólnego zapisu nikt jej nie wykryje (A99). `[policzone]`

## 6. Raport

`report.py` nie używa logowania i nic w bibliotece raportu nie loguje `[z kodu]`. CLI zapisuje go z prawami 600, ale
przykład z README i z docstringa daje 644 (A93). Nie da się wyłączyć pola z oryginałem ani wygenerować raportu bez
wartości (A95), choć do ewidencji często wystarczą typ i liczba wystąpień. Formuły w CSV są unieszkodliwiane dla
`=`, `+`, `-`, `@`. Wartość ze spacją lub pełnej szerokości `＝` na początku przechodzi bez apostrofu; czy jakiś
arkusz ją wykona, nie sprawdziłem.

## 7. Polityka: co się dzieje przy błędzie `[odtworzone]`

| Ustawienie lub awaria | Wynik |
|---|---|
| `guards` jako generator; `guards=[]` | **jawne, bez błędu** (A88) |
| `enabled=set()`; `enabled` podmienione po zbudowaniu | **jawne, bez błędu** (A31, A88) |
| `enabled` jako tekst, małymi literami lub z literówką | odmowa |
| detektor pada | odmowa, nic nie wychodzi |
| `allowlist` jako zwykła lista | odmowa, ale `AttributeError` (A36) |
| sędzia pada, ustawienie domyślne | wynik samych reguł, `judge_failed=True`, bez wpisu w logu (A103) |
| bramka bez modelu spaCy | działa na samych regułach, mówi o tym tylko baner (A94) |
| `POLANON_KEY` lub `POLANON_GATEWAY_KEY` ustawione, ale puste | traktowane jak nieustawione, baner to pokazuje |

Żadna odmieniona forma marki z `WELL_KNOWN_NAMES` nie pokrywa się z imieniem ani nazwiskiem z list biblioteki.

## 8. Czas odpowiedzi

Detektor spaCy pamięta do 20 000 tekstów. Pamięć jest wspólna dla wszystkich klientów bramki.

| Przez bramkę, 120 tekstów | nowy | wysłany wcześniej przez innego klienta | odgadnięte jednym pomiarem |
|---|---|---|---|
| ustawienie domyślne | 10,8 ms | 5,4 ms | 43 z 60 |
| kontrola, `cache_texts=0` | 15,4 ms | 15,5 ms | 30 z 60 (przypadek) |

Próg dobrano na połowie prób, trafność policzono na drugiej `[odtworzone]`. Bramka i klient działały w jednym
procesie; sieć doda szumu. Trzeba odgadnąć całą wiadomość co do znaku, więc zagrożone są krótkie treści, takie jak
wynik narzędzia z samym nazwiskiem. Jedna próba na tekst: samo pytanie wpisuje go do pamięci.

## 9. Propozycje napraw

Żadnej nie wypróbowano; to wnioski z kodu.

| Znalezisko | Propozycja |
|---|---|
| A87 | `warnings.catch_warnings()` z `ignore` wokół openpyxl; uwaga na wątki, bo filtr jest wspólny dla procesu |
| A88 | `self.guards = list(guards)` przed pierwszą pętlą; pusta lista i pusty `enabled` (A31) dają `ValueError` |
| A89 | `from None`, a dla diagnostyki typ i miejsce błędu; co najmniej usunąć z docstringów „chained for the logs” |
| A90 | `field(repr=False)` dla oryginałów, mapowań i wierszy, jak dziś dla kluczy w `GatewayConfig` |
| A91 | w logu sam sufiks pliku; pełna nazwa jest w `exc.filename` |
| A92, A100 | pamięć osobna dla klienta albo wyłączona w bramce z wieloma klientami; skrót z losowym kluczem procesu |
| A93, A95 | metoda `save()` z prawami 600 i parametr `originals=False` |
| A94 | odmowa startu bez modelu, o ile nie podano `--rules-only` |
| A96 | zamiana `UnicodeEncodeError` na `ValueError` bez treści |
| A97, A98, A99 | odmowa dla klucza z kilkoma różnymi bajtami; ostrzeżenie CLI przy krótkim haśle; opis ryzyka `digits` |
| A101 | usunięcie `użytkownik:hasło@` z banera i z `repr` |
| A102 | zdanie w README obok pierwszego przykładu: prawdziwe dane przez `--file` lub stdin |
| A103 | `logger.warning` z nazwą sędziego i typem błędu |
| A104 | zapis pod `path.resolve()` |

Kolejność: A88 i A87 (małe zmiany, największy skutek), A90, A89, A91, A93, A94, potem A92 z A100 i reszta.

## 10. Testy do dopisania w R10-R12

1. Tabela z części 3 jako test parametryzowany: treść, `repr`, łańcuch, log na DEBUG, ostrzeżenia i stderr.
2. `Anonymizer` z generatorem maskuje, z pustą listą odmawia.
3. `repr` każdej publicznej klasy wyniku bez znacznika.
4. XLSX z PESEL-em w komórce typu data: puste stderr.
5. Skan o nazwie z nazwiskiem: log bez nazwiska.

## 11. Czego nie sprawdzono

- Windowsa: praw plików, `getpass` i blokady pliku przy zapisie.
- Zrzutów pamięci, pliku wymiany i tego, jak długo klucz zostaje w pamięci procesu.
- Kanału czasowego przez prawdziwą sieć, z `--workers` i z arbitrem.
- Komunikatów Haystacka i FastPDN w działaniu; sprawdziłem tylko kod. Własnych logów spaCy, uvicorn i pypdf nie
  przeglądałem w całości.
- Zewnętrznego audytu kryptografii: to przegląd użycia bibliotek, nie samych bibliotek.
