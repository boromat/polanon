# R31 - ulepszenia: dokumentacja i DX

Gałąź `audyt/0.5.2`, Python 3.12.14, spaCy 3.8.21. „Przed” to `95deeb2`. Dane zmyślone, bez sieci i bez prawdziwych modeli.
Znaleziska A232-A238 w [ZNALEZISKA.md](ZNALEZISKA.md). Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

Powtórzenie: `.venv312/bin/python -m pytest tests/test_documentation.py` oraz `benchmarks/dokumentacja_audytu.py python|cli|api|nazwy`.

## 1. Co zrobione i czym sprawdzone

| Zakres | Zmiana | Kryterium odbioru |
|---|---|---|
| README, oba języki | „Szybki start”, tabele wszystkich opcji `polanon` i `polanon-gateway` z wartościami domyślnymi, zmiennych środowiskowych i 37 typów (A08) | testy porównują tabele z parserami i `ENTITY_TYPES`, a kod szybkiego startu uruchamiają i porównują z pokazanym wynikiem |
| `docs/EXTENSION_API.md` | rozdział „Extending polanon in Python”: strażnik, typ, polityka, tabela pomyłek | test uruchamia przykład i porównuje wydruk |
| `examples/tools_offline.py` | tura z narzędziem, bez klucza i sieci, sam `polanon` | test uruchamia skrypt w osobnym procesie; do „modelu” nie trafia żadna wartość |
| `llms.txt` | typy, granice, błędy, własny strażnik, przykłady | test sprawdza typy, nazwy wyjątków i pliki, do których prowadzą odnośniki |
| Komunikaty i typy | niżej, część 3 | 27 pomyłek w teście: komunikat mówi, co zrobić, i nie cytuje wartości |
| `CHANGELOG.md` | R31 dopisane do `[Unreleased]` | tematy commitów `feat`, `fix` i `perf` od `main` przejrzane obok sekcji; wcześniejsze rundy miały już swoje wpisy `[z kodu]` |

`docs/EXTENSION_API.md` był dotąd wyłącznie kontraktem dla rozszerzenia przeglądarki. Rozdział o Pythonie stoi po nim, a wstęp prowadzi do obu części;
kontrakt się nie zmienił (`dokumentacja_audytu.py api`: bez różnic).

**Czy testy coś łapią:** w kopii usunąłem z README wiersze `--port`, `--key` i `KSEF` oraz zmieniłem wartość domyślną `--max-calls`; padły 3 testy, po jednym
na tabelę.

## 2. Uruchomione przykłady

`python examples/tools_offline.py`:

```text
What the model received:
  user: Czy <OSOBA_1>, PESEL <PESEL_1>, zapłacił fakturę? Odpisz mu krótko.
  assistant: {'name': 'find_invoice', 'arguments': '{"pesel": "<PESEL_1>"}'}
  tool: {"klient": "<OSOBA_1>", "email": "<EMAIL_1>", "opiekun": "<OSOBA_2>", "kwota": 1230.5, "zaplacona": true}
What the reader gets:
  Szanowny Panie Janie Kowalski, faktura na 1230.5 zł jest zapłacona. W razie pytań proszę pisać do Anny Nowak.
```

Przykład własnego strażnika z `docs/EXTENSION_API.md`:

```text
<OSOBA_1>, tel. <TELEFON_1>, prowadzi <KOD_PROJEKTU_1>, klient <FIRMA_1>, od 12.03.2024.
Zamykam PRJ-0417.
<OSOBA_1>, tel. 600 100 200, prowadzi <KOD_PROJEKTU_1>, klient <FIRMA_1>, od 12.03.2024.
<OSOBA_1>, tel. <TELEFON_1>, prowadzi <KOD_PROJEKTU_1>, klient <FIRMA_1>, od <DATA_1>.
Jan Kowalski, tel. 600 100 200, prowadzi <KOD_PROJEKTU_1>, klient Zakład Wichura, od 12.03.2024.
```

`dokumentacja_audytu.py` na końcowym kodzie: wszystkie 30 poleceń z obu README kończy się powodzeniem. Z przykładów Pythona nie przechodzą, tak samo jak przed rundą:

- **arbiter**: na tej maszynie nie ma wyeksportowanego FastPDN, więc tego przykładu **nie uruchomiono**; błąd podaje polecenia instalacji;
- **Haystack**: README pokazuje potok, do którego czytelnik dokłada własny embedder i model; całość działa w `examples/haystack_rag.py`;
- **strumieniowanie**: narzędzie wykonuje README w jednej przestrzeni nazw i przykład o dokumentach nadpisuje `result`. Uruchomiony po przykładzie, do którego się odnosi,
  daje dokładnie pokazany wynik w obu językach.

`openai_chat.py`, `anthropic_chat.py` i tura z narzędziami z README działają w testach na prawdziwych SDK z atrapą transportu. `haystack_openai.py` jest płatny: testy tylko go budują.

## 3. Komunikaty i typy

| Pomyłka | Przed | Po |
|---|---|---|
| `Anonymizer(default_guards)` | `'function' object is not iterable` | `guards takes a list of guards, not default_guards: call it, default_guards()` |
| `enabled={"PERSONS"}` | lista 37 typów | to samo i `Did you mean 'PERSON' for 'PERSONS'?` |
| `restore(answer, result)` | `AttributeError: ... no attribute 'get'` | `TypeError: ... pass result.mapping` |
| `anonymize_sync(bytes)` | `a bytes-like object is required, not 'str'` | `the text is a str, not bytes: decode it first` |
| strażnik zwraca `None` | `'NoneType' object is not iterable` | nazwa strażnika i `returns a list of Span, [] for none` |
| `Allowlist("ZUS")` | brak błędu, nic nie zwalnia | `TypeError: ... pass [name]` |
| uszkodzony DOCX | `unreadable` | kod ten sam, w `hint` i pod śladem błędu: co zrobić |
| sędzia: HTTP 401 | `remote judge failed: HTTP 401` | to samo i `check its api_key` |
| `polanon --ner` bez modelu | „call default_guards(with_ner=False)” | `leave out --ner` |

**Zgodność wstecz:** `anonymize`, `anonymize_sync` i `restore` przyjmują teraz `Mapping`, czyli więcej niż `dict`; żaden typ się nie zawęził, `mypy` jest czysty. Trzy rzeczy
może ktoś zauważyć:

- niektóre pomyłki dają teraz `TypeError` zamiast `AttributeError` lub `ValueError`;
- `Allowlist` i `DenylistGuard` odrzucają pojedynczy napis, który wcześniej po cichu działał źle;
- podklasa `Anonymizer`, która nadpisuje te metody z typem `dict`, dostanie uwagę od `mypy`; działa jak dotąd.

## 4. Liczby

| Pomiar | Przed | Po |
|---|---|---|
| `core`, `identifiers`, `blind`, `plain` i agent, same reguły i ze spaCy | 10 plików wyniku | te same wyniki (`diff` po usunięciu czasów) |
| Krótki tekst, mediana z 400, trzy przebiegi na przemian | 0,78-0,79 ms | 0,77-0,80 ms |
| Tekst ok. 15 KB, mediana z 15 | 101-108 ms | 101-108 ms |

Czas zmierzono na samych regułach; korpusów z R09 i pomiarów pamięci nie powtarzano, bo zmiana dodaje tylko sprawdzenie typu na wejściu.

Poprzeczka: 6143 testy zaliczone, 1 pominięty, `ruff` i `mypy` czyste, pokrycie 98%.

## 5. Co zostaje

- **A236, do decyzji właściciela:** `enabled_entities("pesel, emial, IBAN")` pomija literówkę bez słowa i e-maile wychodzą jawnie. Proponuję ostrzeżenie: nie zmienia wyniku, a mówi o błędzie.
- **A237:** wiersz poleceń i bramka nie wczytują własnych strażników.
- Rozdział o rozszerzaniu w Pythonie jest tylko po angielsku, jak cały katalog `docs/` poza audytem.
