# R20 - naprawy partii H: bramka

Gałąź `audyt/0.5.2`, Python 3.12. „Przed” to `cb885ef` z nowym skryptem prób, „stary kod” to `main` (`014bdbc`) w osobnym
worktree. Dane i klucze zmyślone, dostawcę udaje `httpx.MockTransport`, jedyny ruch idzie przez 127.0.0.1. `bramka` oznacza
`.venv312/bin/python benchmarks/bramka_audytu.py`.

## 1. Co zrobiono `[odtworzone]`

| Znalezisko | Commit | Próba | Przed | Po |
|---|---|---|---|---|
| A42, A163 pola w innym kształcie lub miejscu | `43fef15` | `bramka ksztalty`, tryb domyślny | 916 z 2576 żądań jawnie | 0 |
| A43 tekst w trybie `pass` | `43fef15` | `bramka ksztalty`, tryb `pass` | 1804 z 2576 | 0 |
| A161 JSON w odpowiedzi | `43fef15` | `bramka strumien` | niepoprawny JSON | poprawny, też w strumieniu |
| A48 pamięć i liczba wywołań | `f50532d` | `bramka pamiec` | 200, szczyt 729 MB | 413, szczyt 70 MB |
| A50 log | `f50532d` | `bramka serwer` | e-mail 1, klucz z adresu 2, sfałszowany wiersz | 0, 0, brak |
| A51 wyjątki | `f50532d` | `bramka bledy`, `naglowki` | 3 nieobsłużone wyjątki | 502, 502, 200 |
| A54 niedokończone żądania | `f50532d` | `bramka serwer`, limit 5 s | po 8 s otwarte 200 z 200 | 0 z 200, także bez końca głowy |
| A55 strumień | `f50532d` | `bramka strumien` | tokeny w 3 próbach, zerwanie bez śladu | odtworzone, zdarzenie błędu |
| A56 parametry | `f50532d` | `bramka sciezki` | gubione | idą dalej albo 400 |
| A58 obraz | `e28a5da` | testy `a58` | port 8787 na sztywno | port z wiersza poleceń |
| A136 rozłączenie bez strumienia | `f50532d` | `bramka klucze` | dostawca kończy pracę, 1,0 s | przerwany po 0,1 s |
| A147, A148, A149 klucze | `f50532d` | `weryfikacja2 A49 A101 A52 A57` | 16 złych wyników | 0 |

A42 opisywało pięć kształtów. Próba `ksztalty` wstawia adres w każde pole z danymi, w ośmiu kształtach, i pokazała, że to
objaw szerszego błędu: bramka uznawała pole za „znane” po samej nazwie, choć maskował je tylko właściwy rodzaj bloku. Teraz
znane są tylko pola, które dany rodzaj naprawdę ma.

## 2. Testy dowodowe `[odtworzone]`

Nowy plik `tests/test_gateway_hardening.py` (121) i sześć przypadków w `tests/test_gateway_server.py`. Na `main`: **117 failed,
4 passed** i **6 errors** (na `main` nie ma modułów `_server` i `_health`). Na nowym kodzie **127 passed**. Cztery zielone na
`main` to kontrprzykłady: plik bez zmian, długi tekst z nawiasami, napis bez końca, zdarzenia bez pustego wiersza.

Zmieniony stary test: `test_a_provider_that_breaks_off_a_stream_still_gives_back_the_held_text` pomija nowe zdarzenie błędu.

`docs/audyt/poprzeczka.sh` na czystym worktree: ruff, format i mypy kod 0; testy 182 + 886 + 986 + 2797 + 17 + 2 zielone, 1 pominięty
(brak tesseracta); pokrycie 98%, moduły bramki 97-100%.

## 3. Kompromis: czas i pamięć (A48, A135) `[odtworzone]`

| Żądanie | | Kod | Całość | Szczyt RSS | Małe żądanie innego klienta |
|---|---|---|---|---|---|
| 9 MB pustych tablic | przed | 200 | 6,4 s | 729 MB | 5,3 s |
| | po | 413 | 1,1 s | 70 MB | 0,0 s |
| 100 tys. tablic, tuż pod limitem | przed | 200 | 1,0 s | 64 MB | 0,0 s |
| | po | 200 | 1,0 s | 57 MB | 0,0 s |
| 1,4 MB zwykłego tekstu | przed | 200 | 7,4 s | 77 MB | 6,4 s |
| | po | 200 | 7,5 s | 77 MB | 6,5 s |

„Całość” i czas małego żądania liczą też sekundę, po której próba wysyła drugie żądanie. Pamięć Pythona (`tracemalloc`),
gdy bramka czeka na dostawcę: po 1 MB tablic 44 MB przed, dziś odmowa; po 100 tys. tablic 13 -> 0 MB, bo wartości żądania są
zwalniane po zapisaniu go do wysłania. Przy 9 MB `tracemalloc` nie skończył w 3 minuty, stąd mniejszy rozmiar.

Limit liczy przecinki i nawiasy poza napisami, więc długi tekst ani CSV w wiadomości go nie zużywa. Zwykły tekst dalej
blokuje kolejkę: to koszt wykrywania, a odpowiedzią jest `--workers`.

## 4. Pomiary wykrywania `[odtworzone]`

Reguł nie zmieniano. `run.py --ner` (188 z 190, 6 nadmiarowych) i `run_agent.py --ner` mają wyjście identyczne z `cb885ef`;
tak samo `proby --czesc proby`, `niezmienniki proby`, `strumien tura`, `tokeny` i `przecieki` oraz `weryfikacja`.
`weryfikacja2`: 23 z 153 innych niż ok; przed zmianą 39 (liczba z R19, bo dzisiejszy przebieg na starym kodzie przekroczył 200 s).

## 5. Zachowanie, które zobaczy użytkownik

Nowe odmowy: 400 za nieznany parametr adresu, 408 po 60 s, 413 za zbyt wiele wartości, 503 `busy` ponad limitem, brak startu przy
niepoprawnym `--upstream`. Log dostępu uvicorn zniknął. Opisane w obu README, w `CHANGELOG.md` i w THREAT_MODEL.

## 6. Otwarte i niesprawdzone

- A58: baza i zależności obrazu bez przypięcia, zgodnie z polityką projektu. Obrazu nie zbudowano (wymaga sieci); Compose
  sprawdzono tylko przez `docker compose config`. Pierwsza budowa w CI powinna potwierdzić `pl_core_news_md-3.8.0 --direct`.
- A134: celowe. Blok `thinking` w Messages przechodzi bez maskowania, bo dostawca sprawdza podpis; opisane.
- Ścieżka, której bramka nie obsługuje, trafia do logu tak, jak ją wysłał klient, więc może zawierać dane.
- W trybie `pass` jedno słowo w polu z nazwą (`name`, `id`) i nazwa pliku idą bez zmian; znaną wartość łapie ostatnia kontrola.
- `[::1].zla.example` w `Host` nadal przechodzi (R17: przeglądarka takiego adresu nie otworzy).
- Nie sprawdzano: HTTP/2 w uvicornie, Python 3.11 i 3.13, uvicorn starszy niż 0.58.
