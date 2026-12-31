# R49 - ulepszenia III: dokumentacja i DX

Gałąź `audyt/0.5.2`, Python 3.12.14. „Przed” to `60bac71`. Dane zmyślone, bez sieci i bez prawdziwych modeli.
Znaleziska A329-A333 w [ZNALEZISKA.md](ZNALEZISKA.md). Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

Maskowanie się nie zmieniło. Zmieniły się dokumenty, treść błędów i to, że dwie pomyłki, które po cichu wyłączały ochronę, są teraz błędem.

## 1. Co zastałem

Większość zakresu zamknęły R31, R32 i R37: tabele opcji i typów (A08), szybki start, `llms.txt`, rozdział o rozszerzaniu i `CONTRIBUTING.md` (A118). Sprawdziłem je
uruchomieniem i nie pisałem od nowa. Szukałem tego, co się od tamtej pory rozjechało, i tego, czego nikt nie sprawdził.

| Punkt zakresu | Stan przed | Zrobione | Kryterium odbioru |
|---|---|---|---|
| 1. README: opcje (A08) | zgodne z kodem | bez zmian | 8 testów porównuje tabele obu README z parserami, zmiennymi i `ENTITY_TYPES` |
| 1. README: Presidio (A116) | „pięć punktów” | „sześć”: (3765 - 3456) / 5255 = 5,9 `[policzone]` | test liczy to z tabeli w `benchmarks/README.md` |
| 2. Własny detektor | przykład w README dawał zły typ (A329) | własny strażnik pierwszy, zdanie dlaczego; 5 nowych wierszy w tabeli pomyłek | testy uruchamiają przykłady i porównują wynik |
| 3. `examples/` | 4 skrypty offline, żaden nie pokazywał odmowy | `refusal_offline.py` | test uruchamia go w osobnym procesie i sprawdza, że przy awarii nic nie wychodzi |
| 4. `llms.txt` | zgodny | kolejność strażników, nowe błędy, nowy przykład | testy porównują nazwy z `dir(polanon)`, typy i odnośniki |
| 5. Komunikaty | część 3 | 23 pomyłki z jasnym komunikatem, dwie nowe odmowy (A330, A331) | test każdej; `mypy` czysty |
| 6. `CONTRIBUTING.md` (A118) | extras opisane, brak dwóch programów | tesseract i Node.js | część 4 |
| 7. `CHANGELOG.md` (A117) | brak dwóch wpisów | dopisane, z numerami wydań | część 5 |

**Czy nowe testy coś łapią:** na dokumentach i kodzie sprzed rundy pada 28 przypadków. Po usunięciu z `CONTRIBUTING.md` wiersza o bramce test zgłasza `uvicorn`.

## 2. Uruchomione przykłady

`python examples/refusal_offline.py` (komunikat odmowy skrócony „...”):

```text
All goes well:
  sent:    <OSOBA_1>, klient <NUMER_ZK_1>, pyta o zwrot. Napisz do niego.
  shown:   Szanowny Panie Janie Kowalski, zwrot dla ZK-2041 jest w drodze.
The database behind the detector is down:
  sent:    nothing
  refused: masking the text failed with ConnectionError (refusal_offline.py:46) in guard 'client_number', so nothing may be sent to the model; ...
The model invents a person and an address:
  sent:    <OSOBA_1>, klient <NUMER_ZK_1>, pyta o zwrot. Napisz do niego.
  held:    Zwrot dla <OSOBA_7> potwierdzi biuro@example.com.
  why:     <OSOBA_7> stands for nothing
  why:     nobody gave the model this EMAIL: biuro@example.com
```

Przykład detektora z README, zdanie „Nr pracownika: EMP-11111”:

| Kolejność | Wynik |
|---|---|
| własny strażnik na końcu, jak w README przed rundą | `Nr pracownika: <NR_KLIENTA_1>` |
| własny strażnik pierwszy, jak teraz | `Nr pracownika: <EMPLOYEE_ID_1>` |

Uruchomione też: `tools_offline.py`, `streaming_offline.py`, `documents_offline.py`, `rag_offline.py`; wyniki zgodne z dokumentami. Przykład strażnika, typu i polityki z
`docs/EXTENSION_API.md` uruchamia test i porównuje pięć wierszy wyniku.

## 3. Komunikaty przed i po

89 prób, głównie pomyłek nowego użytkownika, na obu wersjach. Te mówiły źle albo wcale:

| Pomyłka | Przed | Po |
|---|---|---|
| `entity_types = "KOD"` | brak błędu, **nic nie jest maskowane** | `TypeError`: write `frozenset({'KOD'})` |
| `Anonymizer(judge=MockJudge)` | brak błędu, **etap 2 nigdy nie działa**, ślad tylko w logu | `TypeError`: pass `MockJudge(...)` |
| `detect` zwraca krotki | `'tuple' object has no attribute 'start'` | nazwa strażnika i `returns Span(...) objects` |
| `async def detect` | `'coroutine' object is not iterable` | `write it as a plain def` |
| sędzia zwraca `None` | `'NoneType' object is not iterable` | nazwa sędziego i `returns a list of JudgeFinding(...)` |
| `restorer.feed(None)` | `can only concatenate str (not "NoneType") to str` | `skip a chunk that brings no text` |
| `index_chunks(teksty, {})` | `MaskingUnavailableError`: the mapping store failed | `TypeError`: pass `InMemoryMappingStore()` |
| `mask_files("a.txt", ...)` | `files 1 and 6 of the list would both be written...` | `pass [path]` |
| kopia w katalogu, którego nie ma | ścieżka pliku tymczasowego | nazwa katalogu, którego nie ma |
| `Gateway(default_guards(), ...)` | `'list' object has no attribute 'guards'` | `pass Anonymizer(default_guards())` |

**Zgodność wstecz.** Sygnatury się nie zmieniły; pilnuje tego `tests/test_api_compatibility.py`. Zauważyć można trzy rzeczy, wszystkie są w `CHANGELOG.md`:

- dwie pierwsze pomyłki z tabeli zatrzymują teraz program przy budowie `Anonymizer`;
- słownik lub klasa w miejscu magazynu daje `TypeError`, a nie `MaskingUnavailableError`;
- strażnik, który oddaje zakresy przez `yield`, i magazyn, który jest własną podklasą `dict`, działają jak dotąd; sprawdza to test.

## 4. A118: czy bez dodatków testy naprawdę są tylko pomijane

`CONTRIBUTING.md` obiecuje, że po instalacji `[dev,ner,judge]` `pytest` przechodzi. Sprawdziłem to, ukrywając pakiety dodatków przed importem: **przechodzi**, w czterech torach
kod 0, a pomijane są testy `docx`, `openpyxl`, `pypdf`, `uvicorn`, `haystack`, Pillow, `onnxruntime`, `anthropic` i `openai`. To atrapa braku pakietów, nie świeża instalacja.

Pierwsza próba dała 25 błędów z mojej winy: ukryłem też `httpx2`, którego potrzebuje spaCy (przez `weasel`).

Nowy test zbiera wszystkie `importorskip` z `tests/` i sprawdza, że każdy pakiet daje pierwsza instalacja albo wiersz tabeli.

## 5. A117

| Zmiana | Wydanie `[policzone]` | Dziś |
|---|---|---|
| JSON zagnieżdżony zbyt głęboko (`9884d15`) | 0.5.0 | `400 invalid_json` dla 200 000 nawiasów |
| `--workers` przy różnych kluczach (`48cf1dc`) | 0.4.2 | kod 2 i komunikat, bez klucza |

Obie zmiany są dawno wydane. Wpis stoi w `[Unreleased]`, ale podaje te wydania, żeby nikt nie wziął ich za nowe.

## 6. Liczby

| Pomiar | Przed | Po |
|---|---|---|
| `run.py`, 10 zbiorów, i `run_agent.py`, same reguły | 11 plików wyniku | identyczne |
| To samo ze spaCy | 11 plików; `core` 189 ze 190 | identyczne |
| Czat, najlepszy z 5 procesów na przemian | 1,390 ms | 1,397 ms (+0,5%, w szumie) |
| 13 dokumentów naraz | 98,1 ms | 97,7 ms (-0,4%) |
| Strumień, 4 znaki na kawałek | 6,84 ms | 6,83 ms (-0,1%) |
| Szczyt `tracemalloc`, dokumenty | 0,58 MB | 0,58 MB |

Pierwsza wersja sprawdzała typ każdego kawałka strumienia i była wolniejsza o 1,7% w każdym z 5 procesów. Teraz błąd jest opisywany dopiero wtedy, gdy wystąpi.

`bash docs/audyt/poprzeczka.sh .venv312` na końcowym kodzie: **wyjście 0** `[policzone]`.

| Krok | Przed (R48) | Po |
|---|---|---|
| `ruff check`, `ruff format --check`, `mypy polanon`, pre-commit | kod 0 | kod 0 |
| `pytest` (6 torów) | 7794 zaliczone, 1 pominięty | **7824** zaliczone, 1 pominięty (brak `tesseract`) |
| Pokrycie | 99%, 117 instrukcji niepokrytych | 99%, 117 |

## 7. Otwarte i niesprawdzone

- **A333:** mapowanie na odwrót, `{"Jan": "<OSOBA_1>"}`, i sędzia ze zwykłym `def review` nadal przechodzą po cichu. Odmowa mogłaby zepsuć działający kod, więc proponuję ostrzeżenie.
- A236 i A274 (`enabled_entities` pomija literówkę i cytuje całe pole) oraz A237 (wiersz poleceń nie wczytuje własnych strażników) dalej czekają na decyzję.
- `docs/EXTENSION_API.md` i `llms.txt` są tylko po angielsku.
- Nie uruchomiono: świeżej instalacji z PyPI, obrazu Dockera, arbitra (brak FastPDN), Pythona 3.11 i 3.13, Windows. Nie powtórzono mutantów z R08 ani pomiaru czasu ze spaCy.
