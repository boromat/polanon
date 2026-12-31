# R22 - naprawy partii J: plik klucza, prywatność mechanizmów, CLI i Haystack

Gałąź `audyt/0.5.2`, Python 3.12. „Przed” to `fb9a61d`, „stary kod” to `main` (`014bdbc`); oba w osobnych worktree z nowymi
testami skopiowanymi obok. Dane zmyślone, bez sieci. `prywatnosc` oznacza `.venv312/bin/python benchmarks/prywatnosc_audytu.py`.

## 1. Co zrobiono

| Znalezisko | Commit | Zmiana |
|---|---|---|
| A89 przyczyna z wartością | `cebfc00` | błąd nazwany typem i miejscem (`KeyError (sterownik.py:12)`), `from None`; oryginał tylko w `__context__` |
| A90 `repr` | `cebfc00`, `4be9fea` | bez oryginałów i mapowań: pięć klas wyniku oraz `JudgeFinding`, którego audyt nie wymienił |
| A91 nazwa pliku w logu | `cebfc00` | log mówi „a .pdf file” w pięciu miejscach; nazwę ma `UnsupportedFileError.filename` |
| A92 czas zdradza tekst | `12b8965` | pamięć tekstów osobna dla klienta (klucz, adres, strona), także w `--workers` i w API rozszerzenia; `--forget-texts` |
| A93 raport 644 | `4be9fea` | `report.save()` z prawami 600; przykład w obu README i w docstringu |
| A94 bramka bez modelu | `12b8965` | odmowa startu bez `--rules-only`; `/health` ma `language_model` |
| A95 raport bez oryginałów | `4be9fea` | `originals=False`, w CLI `--report-without-originals` |
| A96 połówka emoji | `3c395ea`, `4be9fea`, `0ff9c8e` | zapis działa i wraca bez zmian; dotyczy też hasła z bajtem spoza UTF-8 |
| A97 klucz bez losowości | `0ff9c8e` | ostrzeżenie przy mniej niż 10 różnych bajtach albo powtórzeniu |
| A98 słabe hasło | `3c395ea`, `4be9fea` | ostrzeżenie w bibliotece i jedno w CLI |
| A99 `digits` | `0ff9c8e` | ryzyko opisane w docstringu, README i THREAT_MODEL |
| A100 skrót bez klucza | `12b8965` | HMAC z kluczem losowanym przy starcie procesu; reszta celowo, rozdział 5 |
| A102 tekst w `/proc` | `4be9fea` | opis w `--help` i w README przy pierwszym przykładzie |
| A103 sędzia pada | `cebfc00` | wpis WARNING z nazwą sędziego i typem błędu |
| A104 zapis przez dowiązanie | `3c395ea` | zastępowany jest plik docelowy, dowiązanie zostaje |
| A150, A151 | `d6967b0`, `6b8be76` | naprawione już w R21; tu tylko sprawdzone: `weryfikacja2 A72` i `A82` ok |

Porównanie w stałym czasie było już w `keyfile.py`; doszedł test, który tego pilnuje.

## 2. Testy dowodowe `[odtworzone]`

`tests/test_privacy.py`, `tests/test_keyfile.py` i `tests/test_gateway_cli.py`, wybór `-k` po numerach A89-A104:

| Drzewo | Wynik |
|---|---|
| `main` | **51 failed, 4 passed** |
| przed (`fb9a61d`) | **51 failed, 4 passed** |
| po | **55 passed** |

- Cztery zielone wszędzie to kontrprzykłady: `repr` dalej rozróżnia wyniki, uszkodzony JSON nie był logowany z nazwą, losowe klucze
  i długie hasło nie dają ostrzeżenia.
- Trzy testy A91 (skan z OCR i bez, DOCX) na `main` padają na imporcie pomocnika z R21, nie na przecieku. Przeciek pokazują w `fb9a61d`.
- Testy A93, A95 i `--forget-texts` padają, bo tej funkcji nie było. Prawa 644 przykładu z README pokazuje `prywatnosc raport`.

Zmienione stare testy: `__cause__` w `test_turn.py` i `test_index.py` (teraz `None`, błąd w `__context__`), trzy porównania `/health` i test
banera bramki bez modelu, który sprawdza teraz odmowę.

Poprzeczka w czystym worktree z `3c31cb8`, z dokumentacją tej rundy: `ruff check`, `ruff format`, `mypy` i próg pokrycia z kodem 0;
**5008 passed, 1 skipped** (brak tesseracta), pokrycie **98%**, 2 min 9 s.

## 3. Znacznik przed i po `[odtworzone]`

| `prywatnosc` | Przed | Po |
|---|---|---|
| `komunikaty`: ścieżki ze znacznikiem, z 36 | 10 | 4 |
| `komunikaty`: `repr` z wartością | 4 z 10 | 0 z 10 |
| `czas`: tekst nowy / wysłany przez innego klienta | 11,1 / 5,5 ms, odgadnięte 49 z 60 | 12,6 / 12,1 ms, odgadnięte 30 z 60 (przypadek) |
| `czas`: zwykły SHA-256 w pamięci po `forget()` | tak | nie |
| `raport`: prawa pliku z przykładu README | 644 | 600 |
| `klucz`: zapis przez dowiązanie | dowiązanie znika, cel stary | dowiązanie zostaje, cel nowy |
| `polityka`: bramka bez modelu | kod 0 | kod 2 |

Cztery pozostałe ścieżki R07 uznała za poza zakresem: wyjątek własnego detektora w samym `Anonymizer`, tekst wpisany w pole typu (dwie)
i CLI bez `--mapping`, które wypisuje mapowanie zgodnie z opisem. Pierwsza jest teraz opisana w THREAT_MODEL.

W części `czas` obaj klienci dostali w skrypcie różne klucze, w obu pomiarach: bez tego są dla bramki jednym klientem.

## 4. Wykrywanie `[odtworzone]`

Reguł nie zmieniano. `run.py --ner` (188 z 190, 6 nadmiarowych), `run_agent.py --ner`, `proby` i `bramka ksztalty` mają wyjście identyczne z
`fb9a61d`. `weryfikacja` i `weryfikacja2` (3 z 153 inne niż ok) różnią się tylko ścieżką badanego kodu w pierwszym wierszu, `niezmienniki
proby` ostrzeżeniem o kluczu, którym jest tam powtórzone słowo. Tempo `Pseudonyms.token` bez zmian: 196 i 195 tys. tokenów/s.

## 5. Zostaje celowo

Opisane też w `docs/THREAT_MODEL.md`, żeby nie wracało jako nowe znalezisko.

- **A134.** `guided_regex`, `guided_grammar` i `pattern` idą jawnie: token we wzorcu zmieniłby, jakie odpowiedzi do niego pasują.
- **A100, reszta.** Skróty zostają po `forget()`, bo czat wysyła całą historię przy każdym wywołaniu. Klucz HMAC leży w tej samej pamięci,
  więc chroni skrót, który wydostał się sam, a nie przed kimś, kto czyta całą pamięć. Wyłącza to `cache_texts=0` albo `--forget-texts`.
- **A92, reszta.** Klienci ze wspólnym kluczem, adresem i stroną (użytkownicy jednego Open WebUI) są jednym klientem. W bibliotece bez
  bramki pamięć jest wspólna dla całego `Anonymizer`, bo nie wie on, kto pyta.
- **A97, A98: ostrzeżenie, nie odmowa.** Odmowa zamknęłaby indeks zbudowany słabym kluczem. Długie zdanie jako klucz i `haslo1234567`
  jako hasło przechodzą bez ostrzeżenia.
- **Nazwa pliku w `KeyFileError`.** Komunikat ją podaje, zgodnie z README. To błąd dla wywołującego; biblioteka go nie loguje.

## 6. Zachowanie, które zobaczy użytkownik

- Bramka zainstalowana jako samo `polanon[gateway]` nie wystartuje bez `--rules-only` albo modelu. Obraz Dockera ma model.
- Kod, który czytał `error.__cause__` po `MaskingUnavailableError`, dostanie `None`.
- Z `-W error` słabe hasło albo klucz zatrzyma program, zanim powstanie plik.

Wszystko jest w `CHANGELOG.md`; o numerze wersji decyduje opiekun (CONTRIBUTING.md, „Version numbers”).

## 7. Otwarte i niesprawdzone

- **A168 (B, nowe).** spaCy trzyma w słowniku każde przeczytane słowo, więc nazwiska zostają w pamięci procesu jawnie, także po `forget()`.
  Kandydat to `nlp.memory_zone()` ze spaCy 3.8, ale projekt dopuszcza 3.7, a zagnieżdżenia między wątkami nie sprawdzono.
- Kanału czasowego nie mierzono przez prawdziwą sieć ani z prawdziwym modelem w `--workers`; rozdzielenie klientów sprawdzają tam testy.
- Nie sprawdzano Windowsa (prawa plików, dowiązania), Pythona 3.11 i 3.13, zbudowanego obrazu Dockera ani arbitra z prawdziwym FastPDN.
