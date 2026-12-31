# R76 - ulepszenia VI: dokumentacja i DX

Gałąź `audyt/0.5.2`, Python 3.12.14. „Przed” to `85937ea` (koniec R75). Dane zmyślone, bez sieci i bez prawdziwych modeli.
Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej. Znaleziska A480-A484 i A447 w [ZNALEZISKA.md](ZNALEZISKA.md). Testy: `tests/test_documentation_r76.py`.

**Najkrócej:** dokumenty w większości zgadzały się z kodem. Doszły dwa przykłady (własny strażnik, rekordy w JSON-ie), podpowiedzi przy literówkach
i testy, które pilnują zgodności. **Pisanie przykładu z JSON-em ujawniło wadę A480 (waga B), którą opisałem, ale nie naprawiłem.**

## 1. Rozbieżności, poprawki, dowody

| Co się nie zgadzało albo czego brakowało | Poprawka | Dowód |
|---|---|---|
| Mapowanie z `mask_file` na JSON-ie trzyma `\u017baneta` zamiast „Żaneta”; README mówiło tylko, że JSON zostaje poprawny (A480) | opis i obejście w obu README i `llms.txt` | `test_a480_...`: kopia w całości dokładna, zdanie z sekwencją, `mask_data` poprawne |
| README i `llms.txt` w trzech miejscach nie mówiły, że numery faktur można maskować (A482) | wiersz w tabeli pierwszej pomocy, zdanie o wykrywaniu, fakt w `llms.txt` | `test_the_first_aid_turns_on_...` uruchamia oba ustawienia |
| Przykład tury z README ma u użytkownika 3 błędy `mypy --strict` (A447) | adnotacje w przykładzie, w obu językach | 3 błędy -> 0; `test_a_strict_type_checker_accepts_...` |
| Własny strażnik i typ tylko jako blok w dokumencie (A483) | `examples/own_guard_offline.py`, jego wynik w `EXTENSION_API.md` | wynik skryptu równy dokumentowi co do znaku |
| Żaden przykład nie brał JSON-a (A483) | `examples/json_offline.py`, `MaskedTurn` na danych | brak wartości na wyjściu, odpowiedź czytana przez `json.loads` |
| `--skip EMIAL`, `enabled_entities("emial")`, `--maping` bez podpowiedzi (A481) | „Did you mean EMAIL?”, „did you mean --mapping?” | każda opcja obu poleceń z dwiema literówkami |

Sprawdzone i zgodne: opcje, wartości domyślne i zmienne środowiska obu poleceń, tabela typów, liczby benchmarku agenta w README (2 z 284, 6 z 361;
to dziewięć pierwszych wywołań, a skrypt drukuje sumę dziesięciu: 2 z 317, 7 z 398), sekcje, bloki i wiersze tabel obu README (35 nagłówków).
Zgodności nazw argumentów z sygnaturami, wartości opcji i układu obu README pilnują teraz testy (A484).

Na kodzie i dokumentach sprzed rundy pada 14 z nowych testów. Pozostałe pilnują stanu, który już był zgodny.

## 2. Komunikaty przed i po

| Pomyłka | Przed | Po |
|---|---|---|
| `polanon --skip EMIAL x` | „'EMIAL' is no entity type; the types, ... are” i cała lista | „'EMIAL' is no entity type. Did you mean EMAIL? The types, ...” |
| `polanon --maping=m.json x` | „unrecognized arguments: --maping=m.json” | to samo i „; did you mean --mapping?” |
| `polanon-gateway --upsteam URL` | „unrecognized arguments: --upsteam URL” | to samo i „; did you mean --upstream?” |
| `polanon --zzz` | „unrecognized arguments: --zzz” | bez zmian: nic podobnego nie ma |

Odrzucane jest to samo co wcześniej, z tym samym kodem wyjścia 2. `enabled=` i import złej nazwy z `polanon` podpowiadały już przed rundą.

## 3. Co uruchomiłem

`python examples/own_guard_offline.py`:

```text
A text:
  <OSOBA_1> zgłasza awarię drukarki <NR_INWENTARZOWY_1>. Wzór numeru: INW-000000-7.
A CSV file, with the same tokens:
  osoba;sprzet
  <OSOBA_1>;<NR_INWENTARZOWY_1>
  <OSOBA_2>;<NR_INWENTARZOWY_2>
A tool's result:
  {'sprzet': '<NR_INWENTARZOWY_1>', 'opiekun': '<OSOBA_2>', 'naprawy': 2}
What the reader gets:
  Sprzęt INW-204417-8 był naprawiany 2 razy. Proszę pytać Annę Nowak.
With the type switched off:
  <OSOBA_1> zgłasza awarię drukarki INW-204417-8. Wzór numeru: INW-000000-7.
```

`python examples/json_offline.py`:

```text
What the model gets:
  {"klient": "<FIRMA_1>", "osoba": "<OSOBA_1>", "pesel": "<PESEL_1>", "kwota": 1230.5}
  {"klient": "<FIRMA_1>", "osoba": "<OSOBA_2>", "email": "<EMAIL_1>", "kwota": 80}
Values left in it: none
The answer, restored and read as JSON:
  dluznik: Jan Kowalski
  firma: Spółdzielnia "Zorza"
  kwota: 1230.5
```

Pozostałe skrypty `*_offline.py` i `haystack_rag.py` uruchomiłem jako osobne procesy. Przykłady z płatnymi usługami oraz bloki z obu README uruchamiają testy, na atrapach.

## 4. Decyzje

- **A480 nie jest naprawione w kodzie.** Mapowanie z odkodowaną wartością wymagałoby escapowania przy przywracaniu kopii, a `restore` nie wie, że tekst był plikiem JSON. To zmiana zachowania dla plików, które dziś przywracają się dokładnie. W 0.5.2 jest tak samo.
- **A250 i A333** z zakresu zlecenia były już zamknięte (R59, R57). **A251** zostaje: oba słowniki są publiczne, a błąd podaje słowo drugiej strony.
- **Bez `TypedDict`.** W publicznych sygnaturach nie brakuje adnotacji `[policzone]`. Jedyny słownik o stałych kluczach, `Pseudonyms.settings`, ma typ `dict[str, str | int]`; `TypedDict` nie jest z nim zgodny, więc popsułby `mypy` tym, którzy ten typ zapisali.

## 5. Liczby przed i po

Reguły wykrywania i potok maskowania są nietknięte: w `polanon/` zmieniły się komunikaty (`policy.py`) i czytanie opcji (`_options.py`).

| Pomiar | Przed | Po |
|---|---|---|
| `benchmarks/run.py`, same reguły | 182 ze 190, 0 zbędnych | wynik identyczny co do bajtu |
| `run_agent.py --ner` | 2 z 317, 7 zbędnych (R75) | 2 z 317, 7 zbędnych |
| `pytest`, 6 torów po kolei | 9524 zaliczone, 1 pominięty (R75) | **9551** zaliczonych, 1 pominięty (brak polskich danych tesseracta) |
| Pokrycie | 99% (R75) | 99%, 56 instrukcji niepokrytych; `_options.py` i `policy.py` 100% |
| `ruff check`, `ruff format --check`, `mypy polanon`, haki | kod 0 | kod 0 |
| `progi_wydajnosci.py` | 16 z 16 (R75) | za pierwszym razem 15 z 16, za drugim 16 z 16 |

- **Próg „krótkie teksty”** pękł w pierwszym przebiegu (7,25 przy progu 7,08). Zmierzone na przemian, po 4 procesy: minima 6,13-6,60 na starym kodzie i 6,14-6,53 na nowym, mediany 6,5-6,8 i 6,6-7,1. Różnicy nie widać; w powtórzonym całym skrypcie jest 6,10. Zapas tego progu na zajętej maszynie jest mały.
- **Poprzeczkę** (`PO_KOLEI=1 bash docs/audyt/poprzeczka.sh`) uruchomiłem raz w całości, kod 0. W trakcie zmieniłem nazwę jednej funkcji pomocniczej na prywatną (`_closest`) i dokumenty audytu, więc potem powtórzyłem ruff, format, mypy oraz testy dokumentacji, przykładów, API i obu poleceń: kod 0. Całego skryptu nie powtarzałem.

## 6. Otwarte i niesprawdzone

- **A480 (B):** decyzja właściciela, przy 0.6. **A251, A390** bez zmian.
- Podpowiedzi obejmują opcje i typy encji. Wartości z krótkich list (`--institutions maskd`) dalej wypisują dozwolone, bez zgadywania.
- Czasów arbitra w README (3,6 s i 0,9 s) nie zmierzyłem po R74, bo FastPDN nie był uruchamiany; mogą być dziś krótsze.
- Nie uruchomiono: Dockera, Pythona 3.11 i 3.13, Windows, CI na GitHubie, mutantów z R08.
