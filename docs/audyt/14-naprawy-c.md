# R14 - naprawy partii C: bramka, nagłówki i logi

Gałąź `audyt/0.5.2`, Python 3.12, httpx 0.29.0, uvicorn 0.58.0. „Stary kod” to `main` (`v0.5.2`) w osobnym worktree
z nowymi testami skopiowanymi obok. „Przed” to `c65907f`, „po” to `67e498f`. Dane i klucze zmyślone, ruch tylko przez
127.0.0.1. `bramka` oznacza `.venv312/bin/python benchmarks/bramka_audytu.py`.

## 1. Co zrobiono

Wszystkie dziewięć pozycji odtworzyło się przed zmianą i wszystkie są naprawione; fałszywych alarmów nie było. Razem z A49
zamknięto A101, bo baner pisze to samo hasło na stderr, czyli do tego samego dziennika.

| Pozycja | Commit | Zmiana | Status |
|---|---|---|---|
| A41 wyjście poza `/v1/models/` | `6af77b1` | `gateway/app.py:93`: identyfikator modelu musi pasować do wzorca; `.`, `..`, pusty człon, `%`, `?`, `#`, `\` to 404 | naprawione |
| A44 wspólne ciasteczka | `314746e` | `gateway/app.py:326`: klient HTTP nie przyjmuje ciasteczek; `Set-Cookie` nie wraca (`:89`) | naprawione |
| A49, A101 hasło z `--upstream` | `80177a3` | `gateway/app.py:252`: hasło wyjęte z adresu i wysyłane jako basic auth; baner (`__main__.py:345`) i `repr` bez niego | naprawione |
| A01 nagłówki klienta | `473b1d1` | `gateway/app.py:66`, `:842`: lista dozwolonych zamiast zakazanych; `--pass-header NAZWA` dodaje następny | naprawione |
| A52 klucze i nagłówki połączenia | `473b1d1` | `gateway/app.py:81`, `:89`, `:990`: `api-key` i `x-goog-api-key` tylko wtedy, gdy bramka nie ma żadnego klucza | naprawione |
| A53 obcy `Host` | `1d07e3d` | `gateway/app.py:824`, `:931`: bez klucza 403 `host_not_allowed` pod nazwą, którą może mieć czyjaś domena | naprawione |
| A46 rozłączony klient | `3d3c865` | `gateway/app.py:508`: rozłączenie anuluje odczyt i zamyka połączenie z dostawcą; w logu 499 | naprawione dla strumieni, zob. A136 |
| A47 `function_call` w strumieniu | `f96f9c7` | `gateway/payloads.py:582`, `:595` | naprawione |
| A57 błąd z kluczem operatora | `67e498f` | `gateway/app.py:603`, `:617`: `***` w treści i nagłówkach błędu oraz w błędzie wewnątrz strumienia | naprawione |

## 2. Testy dowodowe

`[odtworzone]` Te same 46 przypadków (16 testów): na `main` **46 failed**, na `67e498f` **46 passed**.

| Pozycja | Test | Przypadki | Wynik na starym kodzie |
|---|---|---|---|
| A41 | `test_a_path_that_leads_out_of_the_models_...` | 10 | 6 razy `200 == 404`; w 4 żądanie doszło pod adres spoza `/models`, na którym atrapa się wywraca |
| A44 | `test_a_cookie_the_provider_sets_for_one_client_...` | 1 | `[None, 'session=first', 'session=first']` |
| A49 | `test_a_password_in_the_upstream_reaches_the_provider_and_never_the_log` | 1 | w logu `https://operator:atrapa%2Dhasla@...` |
| A101 | `test_a_password_in_the_upstream_is_not_in_the_banner` | 1 | hasło w banerze |
| A01, A52 | `test_only_the_headers_a_provider_reads_go_on` | 2 | doszły `x-forwarded-for`, `x-real-ip`, `x-user-email` i inne |
| A52 | `test_a_client_s_key_goes_on_only_when_the_gateway_has_no_key` | 2 | `'sk-client' == None` |
| A52 | `test_the_headers_of_the_provider_s_connection_do_not_come_back` | 2 | wróciły `upgrade`, `x-hop`, `trailer` |
| A01 | `test_a_header_the_operator_names_goes_on_...`, `test_a_header_that_ends_at_the_gateway_...`, `test_the_headers_to_pass_on_reach_the_gateway` | 1, 6, 1 | brak ustawienia |
| A53 | `test_without_a_key_the_gateway_does_not_answer_under_a_public_name`, `test_with_a_key_the_gateway_answers_under_any_name` | 1, 1 | `200 == 403` |
| A46 | `test_a_client_that_goes_away_stops_the_provider_s_stream` | 2 | odczytane 100 ze 100 zdarzeń |
| A47 | `test_the_arguments_of_an_old_function_call_are_restored_in_a_stream` | 8 | `'<OSOBA_1>'` w argumentach |
| A57 | `test_an_error_that_quotes_the_operator_s_key_...`, `test_only_an_error_loses_the_key_...` | 6, 1 | klucz w odpowiedzi |

Osiem przypadków `--pass-header` pada na starym kodzie tylko dlatego, że nie ma tam tego ustawienia. Nie dowodzą błędu A01;
dowodzi go `test_only_the_headers_a_provider_reads_go_on`.

## 3. Pomiary przed i po

`[odtworzone]`

| Pomiar | Przed | Po |
|---|---|---|
| `bramka sciezki`: adresy spoza `/v1/models`, które doszły do dostawcy (z 4 prób: `..%2F` i `%3F`) | 4 | 0 |
| `curl --path-as-is .../v1/models/../files` na serwerze uvicorn | 200 | 404 |
| `bramka sciezki`: GET z `Host: zla-strona.example` | 200 | 403 |
| `bramka naglowki`: niechciane nagłówki klienta u dostawcy (z 11) | 11 | 0 |
| `bramka naglowki`: `set-cookie`, `upgrade`, `proxy-authenticate` u klienta | 3 | 0 |
| `bramka naglowki`: `Cookie` w żądaniu drugiego klienta | `sesja=klient-1` | brak |
| `bramka naglowki`: klucz operatora w błędzie 401 | jest | `***` |
| `bramka serwer`: hasło z `--upstream` w logu | 1008 | 0 |
| `bramka serwer`: zdarzenia wysłane przez dostawcę 6 s po rozłączeniu | 200 z 200 | 1 z 200 |
| `bramka strumien`: `function_call` | `<OSOBA_1>` | `Jan Kowalski` |

Bez pogorszenia: 2000 równoległych żądań (1 i 2 procesy) bez błędnej odpowiedzi, RSS 43-45 MB, 0 ze 180 strumieni źle
odtworzonych, 138 z 3000 zdarzeń u klienta, który nie czyta. `bramka pola`, `bledy` i `pamiec` nie były powtarzane, bo
żadna zmiana nie dotyka maskowania ani odczytu żądania.

## 4. Poprzeczka

`docs/audyt/poprzeczka.sh` na `67e498f`:

| Sprawdzenie | R12 | R14 |
|---|---|---|
| `ruff check .`, `ruff format --check .`, `mypy polanon` | czysto | czysto, 62 pliki |
| `pytest` | 4156, 1 pominięty | 4202, 1 pominięty (brak `tesseract`) |
| Pokrycie | 98% | 98% (7994 instrukcje, 121 pominiętych) |

`python -m polanon.gateway --help` ma jedną nową flagę, `--pass-header`, opisaną w obu README. Flagi `--port`,
`--rules-only`, `--spacy-model`, `--no-well-known-names`, `--max-body-mb` i `--timeout` nie są w README wymienione; tak było
też wcześniej.

## 5. Zmiany widoczne dla użytkownika

Opisane w `CHANGELOG.md`, obu README, `docs/THREAT_MODEL.md`, a kod błędu A53 także w `docs/EXTENSION_API.md`. Dwie mogą
zatrzymać działające wdrożenie:

- **Nagłówek spoza listy już nie przechodzi.** Pośrednik w rodzaju Helicone wymaga teraz `--pass-header Helicone-Auth`.
  Przechodzą: `Accept`, `User-Agent`, `Idempotency-Key`, `X-Client-Request-Id`, `HTTP-Referer`, `X-Title`, `X-App` oraz
  `OpenAI-*`, `Anthropic-*`, `X-OpenRouter-*` i `X-Stainless-*`. Listę ułożono z wiedzy o klientach API, bez próby
  z prawdziwymi dostawcami.
- **Bramka bez klucza za reverse proxy, które zostawia domenę w `Host`, odpowiada 403.** Wystarczy ustawić
  `POLANON_GATEWAY_KEY` albo przepisać `Host` w proxy. `gateway`, `localhost`, adres IP i `host.docker.internal` działają.

## 6. Decyzje

- **A41:** raport R04 proponował jeden człon po `/models/`. To zepsułoby `meta-llama/Llama-3.1-8B`, więc ukośnik zostaje.
- **A53:** nazwa bez kropki przechodzi, bo tak woła się usługi w Compose, a takiej domeny nikt nie zarejestruje. `/health`
  odpowiada pod każdą nazwą.
- **A57:** klucz krótszy niż 8 znaków (`ollama`) nie jest sekretem i zostaje. W zwykłych odpowiedziach nic nie jest
  zamieniane, bo `lm-studio` bywa i kluczem, i słowem w tekście.

## 7. Co zostaje

- **A136 (nowe):** klient, który rozłączy się przy wywołaniu bez strumienia, dalej nie przerywa pracy dostawcy.
- **A57:** błąd, który cytuje klucz w części albo w innym zapisie (np. base64), wraca bez zmian. Tak samo hasło z
  `--upstream`, gdyby dostawca je zacytował.
- **A01:** wartości nagłówków z listy nie są maskowane. README mówi o tym wprost.
- **A46:** czy dostawca po zamknięciu połączenia przestaje liczyć tokeny, zależy od niego; bramka może tylko je zamknąć.
- Nietknięte, widoczne w tych samych pomiarach: A50 (parametry adresu i `%0A` w logu), A51 (nagłówek `X-Title` z polskimi
  literami daje 500), A54, A55, A56.
- Nie sprawdzono: DNS rebinding w prawdziwej przeglądarce, `httptools` i `uvloop`, zbudowanego obrazu Docker.
