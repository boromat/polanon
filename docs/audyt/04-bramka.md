# R04 - bramka `polanon-gateway`: bezpieczeństwo i odporność (polanon 0.5.2)

Stan: gałąź `audyt/0.5.2`, kod biblioteki identyczny z `v0.5.2`. Python 3.12, httpx 0.29.0,
uvicorn 0.58.0 z h11. Etykiety jak w [01-mapa.md](01-mapa.md); znaleziska A40-A58 w
[ZNALEZISKA.md](ZNALEZISKA.md).

Pomiary: `.venv312/bin/python benchmarks/bramka_audytu.py CZĘŚĆ` (dalej: `bramka CZĘŚĆ`), każda część
do minuty. Dostawcę udaje `httpx.MockTransport`, ruch idzie tylko przez 127.0.0.1, klucze i dane są
zmyślone, maskują same reguły (bez spaCy).

## 1. Najważniejsze

1. **Pola, których bramka nie zna, wychodzą jawnie i bez ostrzeżenia (A40).** Dotyczy m.in. `documents`
   (RAG w vLLM i Cohere) i `tools[].input_examples` (Anthropic). README obiecuje, że „nothing it cannot
   mask leaves as it came”.
2. **`GET /v1/models/../files` omija listę dozwolonych adresów (A41)** i idzie do dostawcy z kluczem
   operatora. Odpowiedź wraca do klienta.
3. **Ciasteczka dostawcy z odpowiedzi jednego klienta idą z żądaniami następnych (A44).**

W porządku: 20 równoległych żądań bez pomieszania odpowiedzi, brak wzrostu pamięci, cięcie strumienia w
dowolnym miejscu, limit treści, odmowa dla obcych stron, brak treści żądań w logu.

## 2. Co bramka bierze na siebie

Według `docs/THREAT_MODEL.md` (wiersz 25 i rozdział „The gateway”) operator odpowiada za maszynę, TLS i
klucze, a bramka obiecuje: maskowanie wszystkich wiadomości, wyników i opisów narzędzi; odmowę dla innych
adresów, obrazów i plików; `Origin` tylko z listy; log bez wartości. Obietnice o adresach (A41) i o logu
(A49, A50) są złamane. Dokument uprzedza, że nazwy pól, identyfikatory i role nie są sprawdzane; o
**wartościach** nieznanych pól nie mówi.

## 3. Zachowanie i kody odpowiedzi

Wszystko `[odtworzone]`: `bramka bledy`, `bramka sciezki`, `bramka serwer`.

| Sytuacja | Odpowiedź | Wysłano | Ocena |
|---|---|---|---|
| Zły JSON, puste ciało, nie UTF-8, tablica | 400 `invalid_json` | nie | dobrze |
| `messages: []` albo brak | 400 `invalid_request` | nie | dobrze |
| Zły typ znanego pola czatu | 400 `invalid_request` | nie | dobrze; w Responses nie zawsze (A42) |
| `NaN`, `1e999`, urwane emoji, 900 poziomów zagnieżdżenia | 500 zwykłym tekstem, ślad stosu w logu | nie | źle (A51) |
| Nagłówek z polskimi literami | 500 zwykłym tekstem | nie | źle (A51) |
| Treść ponad limit (11 MB) | 413 `too_large` | nie | dobrze; czyta kawałkami i przerywa po przekroczeniu |
| Zły klucz bramki, zapowiedziane 9 MB | 401, zanim przyjdzie treść | nie | dobrze |
| Obca strona w `Origin` | 403 `origin_not_allowed` | nie | dobrze |
| Obraz, plik, nieznany blok | 400 `unsupported_content` | nie | dobrze |
| Wartość wykryta w wiadomości stoi też w nieznanym polu | 500 `leak_prevented` | nie | dobrze |
| Nieznany model (404 dostawcy), 429, 500, 302 | przekazane; 302 nie jest wykonywane | tak | dobrze |
| Timeout, zerwane połączenie, zepsuty gzip | 502 `bad_upstream` | tak | dobrze |
| 200 z HTML albo pustą treścią | 502 `bad_upstream` | tak | dobrze |
| 200 z JSON-em bardzo zagnieżdżonym lub z połówką emoji | 500 ze śladem stosu | tak | źle (A51) |
| Strumień zerwany w połowie | 200 i zwykły koniec, bez `[DONE]` | tak | słabo (A55) |

### Adresy

| Adres | Co się dzieje |
|---|---|
| `POST /v1/chat/completions`, `/v1/responses`, `/v1/messages` (i `/count_tokens`), `/v1/embeddings` | maskowane pola znane; reszta pól idzie jak jest (A40) |
| `POST /v1/completions`, `/v1/moderations`, `/v1/files`, `/v1/audio/...`, `GET /v1/responses/ID` | 404, nic nie wychodzi |
| `GET /v1/models`, `/v1/models/ID` | przekazane bez maskowania; wychodzą też nagłówki klienta (A01) |
| `GET /v1/models/../COKOLWIEK` | przekazane pod dowolny adres hosta dostawcy (A41) |

### Co trafia do dostawcy bez maskowania

`[odtworzone]` `bramka pola`: adres e-mail stoi tylko w badanym polu.

| API | Wychodzi jawnie |
|---|---|
| Czat | `documents`, `chat_template_kwargs`, `stop`, `prompt_cache_key`, `web_search_options.user_location`, `guided_choice`, `tools[].custom.description`, `messages[].annotations`, nieznane klucze `reasoning_details` |
| Responses | `tools[].user_location`, `tools[].server_description`; obiekt zamiast tekstu w `arguments` i `output`, obiekt w `content`, tekst w `reasoning.content`, lista w `instructions` (A42) |
| Messages | `tools[].input_examples`, `tools[].user_location`, `stop_sequences`, `metadata` jako tekst, blok `thinking` (celowo i opisane w README) |
| Embeddings | każde pole poza `input` i `user` |
| Wszystkie | wartości nagłówków klienta (A01) |

Zamaskowane poprawnie: `messages`, `system`, `input`, `user`, `metadata`, `prediction`,
`reasoning_content`, opisy funkcji. Ostatnia kontrola (`leaked_tokens`) zatrzyma nieznane pole tylko
wtedy, gdy tę samą wartość wykryto gdzie indziej w żądaniu.

### Nagłówki

`[odtworzone]` `bramka naglowki`, z kluczem bramki i kluczem dostawcy:

- `Authorization` klienta jest zastąpione kluczem dostawcy; `x-api-key`, `Cookie`, `Proxy-Authorization`,
  `Origin` nie idą dalej. Klucz dostawcy nie wraca w odpowiedzi, chyba że cytuje go sam dostawca (A57).
- Idą dalej: `X-Forwarded-*` i własne (A01), `api-key`, `x-goog-api-key`, `Proxy-Connection`, `Trailer`,
  `Expect` i nagłówek wymieniony w `Connection` (A52).
- `Content-Length` dla dostawcy liczy httpx od nowa, więc rozbieżność u klienta się nie przenosi. Dwa różne
  `Content-Length`: 400 od uvicorn. `Content-Length` razem z `chunked`: liczy się `chunked`. Za krótkie
  ciało: bramka czeka bez limitu czasu (A54).

## 4. Równoległość, powolny klient, strumień

`[odtworzone]` `bramka serwer`, `bramka strumien`, `bramka pamiec`:

| Próba | Wynik |
|---|---|
| 50 rund po 20 żądań naraz, co drugie strumieniem, każde z innym adresem | 0 z 1000 błędnych; tak samo z `--workers 2` |
| Pamięć (RSS) po 100 i po 1000 żądań | 42-43 MB i 43-44 MB: brak wycieku |
| Pierwsze zdarzenie strumienia, dostawca wysyła co 20 ms | po 20 ms: przekazywanie jest przyrostowe |
| Klient nie czyta 60 MB strumienia | dostawca oddał 138 z 3000 zdarzeń, RSS bez zmian: presja zwrotna działa |
| Klient się rozłącza | bramka czyta strumień do końca, 200 z 200 zdarzeń (A46) |
| Treść cięta co 1-30 znaków, bajty co 1, 7 i całość, LF i CRLF | 0 z 180 źle odtworzonych |
| 200 połączeń, które nie kończą żądania | po 8 s otwarte wszystkie; `/health` odpowiada (A54) |
| 9 MB pustych tablic JSON w jednym żądaniu | szczyt 510 MB zamiast 41 MB (A48) |
| 1,4 MB zwykłego tekstu, same reguły | 5,8 s; małe żądanie innego klienta czekało 4,8 s |

Ostatni wiersz to znana cecha jednego procesu (README, `--workers`), ale złośliwy klient może ją
wzmocnić przez A39. Pętla zdarzeń stała do 0,3 s (A02).

## 5. Logi

`_uvicorn` (`__main__.py:348`) włącza poziom INFO dla wszystkich bibliotek, więc dziennik ma trzy źródła.
Cytat `[odtworzone]`:

```text
INFO:     127.0.0.1:53110 - "POST /v1/chat/completions HTTP/1.1" 200 OK
2026-12-25 05:19:29,227 polanon.gateway POST /chat/completions -> 200 in 0.02s, masked {'PERSON': 1, 'EMAIL': 1}
2026-12-25 05:19:29,240 httpx HTTP Request: GET https://operator:atrapa-hasla@dostawca.example/v1/models "HTTP/1.1 200 OK"
INFO:     127.0.0.1:53112 - "GET /v1/models?api_key=atrapa-w-adresie&u=jan.testowy@example.com HTTP/1.1" 200 OK
2026-12-25 05:19:29,249 polanon.gateway GET /x
2026-01-01 00:00:00 polanon.gateway POST /sfalszowany -> 200 -> 404 in 0.00s, masked nothing
```

Po 1000 żądań z osobami i adresami e-mail w logu nie ma żadnej osoby ani klucza z nagłówka. Wchodzą
do niego: hasło z adresu `--upstream` (A49), parametry adresu i wiersz sfałszowany przez `%0A` (A50).

## 6. Obraz i `deploy/`

`[z kodu]`; obrazu nie zbudowałem (brak dostępu do Dockera, budowanie wymaga sieci).

| Sprawa | Stan |
|---|---|
| Użytkownik | uid 10001, bez katalogu domowego; pliki pakietu należą do roota |
| Sekrety w obrazie i warstwach | brak: `.dockerignore` wpuszcza tylko pakiet i jego metadane, brak `ARG` i `ENV` z kluczem |
| Sekrety w uruchomieniu | tylko zmienne środowiska, widoczne w `docker inspect`; `deploy/open-webui/.env` jest w `.gitignore` |
| `--upstream` | argument po nazwie obrazu, w Compose `POLANON_UPSTREAM` |
| `--port` | da się zmienić, ale `HEALTHCHECK` pyta zawsze 8787, więc kontener będzie „unhealthy” (A58) |
| Port w Compose | bramki nie publikuje, Open WebUI tylko na 127.0.0.1 |
| Powtarzalność | baza po ruchomej etykiecie, zależności i model bez wersji i skrótów (A58); akcje CI są przypięte |

## 7. Znaleziska

### A40 (A) - nieznane pola wychodzą jawnie

- **Przyczyna** `[z kodu]`: każda funkcja maskująca zaczyna od `{**body, ...}` (`payloads.py:97`, `125`,
  `207`, `287`) i podmienia tylko pola, które zna. To lista zakazów, a nie zezwoleń.
- **Skutek**: `documents` z PESEL-em klienta trafia do dostawcy, a log pokazuje „masked nothing”.
- **Kierunek**: maskować każdy tekst w nieznanych polach (`mask_data`), a listę pól technicznych
  (`model`, `temperature`...) przepuszczać; albo odmawiać jak przy obrazach.

### A41 (B) - wyjście poza `/v1/models/`

- **Przyczyna** `[z kodu]`: `app.py:328` sprawdza tylko początek ścieżki, `app.py:423` oddaje ją httpx,
  a ten zwija `..`. Działa z `..` wprost i z `..%2F`; `%3F` pozwala dopisać parametry.
- **Skutek**: kto może wołać bramkę, wykona dowolny GET na hoście dostawcy z kluczem operatora, np. pobierze
  plik wgrany przez kogoś innego. Tylko GET.
- **Wzmocnienie** (A53): GET bez `Origin` przechodzi z dowolnym `Host`, więc bramkę bez klucza może tak
  wywołać strona WWW przez DNS rebinding. Przyjęcie obcego `Host` jest `[odtworzone]`, samej próby w
  przeglądarce nie robiłem.
- **Kierunek**: jeden segment bez `/`, `?`, `#` i `..` po `/models/`.

### A42 (B) - Responses przepuszcza znane pola w innym kształcie

`_item` (`payloads.py:595-621`) maskuje tekst albo listę, a obiekt zostawia bez błędu. Czat w tej samej
sytuacji maskuje albo odmawia. API OpenAI takie żądanie zapewne odrzuci, ale dane już do niego dotarły.

### A43 (B) - `--pass-unsupported` przepuszcza zwykły tekst

Opis opcji i baner mówią o „images and files”. Jawnie wychodzą też `document` z `source.type: text`,
`search_result`, `mcp_call.output`, `shell_call_output`, `tool_calls` typu `custom` i blok `input_text` w
czacie. Tekst da się zamaskować, więc powinien być maskowany także w tym trybie.

### A44 (B) - wspólne ciasteczka

Jeden `httpx.AsyncClient` (`app.py:256`) zapamiętuje `Set-Cookie` i dosyła je przy żądaniach wszystkich.
Dostawca łączy użytkowników w jedną sesję, a dostawca trzymający sesję w ciasteczku pomiesza ich stan.
`Set-Cookie` wraca też do klienta.

### A45 (B) - U+2028, U+2029 i U+0085 psują strumień

`aiter_lines` (`app.py:465`) dzieli wiersze jak `str.splitlines`, a SSE tylko na CR i LF. Gdy dostawca
pisze te znaki surowo w JSON-ie (np. `json.dumps(..., ensure_ascii=False)` w Pythonie), zdarzenie
rozpada się na dwa wiersze: klient dostaje zepsuty JSON, a token zostaje nieodtworzony.

### A46 (B) - rozłączony klient nie przerywa generowania

`_stream` nie czeka na `http.disconnect`, a uvicorn po rozłączeniu połyka `send`. Kto przerwie długą
odpowiedź, płaci za całą.

### A47 (B) - `function_call` w strumieniu nieodtworzone

`ChatStream._delta` (`payloads.py:479`) zna `tool_calls`, a starego `function_call` nie, choć bramka
maskuje `functions` w żądaniu. Narzędzie dostaje `<OSOBA_1>` zamiast nazwiska.

### A48 (B) - pamięć ok. 50 razy większa od treści

Limit liczy bajty, a nie obiekty: 9 MB `[],[],...` to 470 MB ponad stan spoczynku. Nie ma limitu
równoległych żądań, więc kilka takich naraz może wyczerpać pamięć `[policzone]`; równoległej próby
nie robiłem, żeby nie zapchać maszyny.

### A49 (B) i A50 (C) - log

`httpx` na poziomie INFO pisze pełny adres dostawcy, więc `https://uzytkownik:haslo@host` trafia do logu
przy każdym żądaniu (A49; baner startowy też wypisuje `--upstream`, `[z kodu]` `__main__.py:337`). Log dostępu
uvicorn pisze parametry adresu, a `polanon.gateway` ścieżkę po dekodowaniu, z nowym wierszem (A50).
Kierunek: logger `httpx` na WARNING, `access_log=False`, ścieżka przez `%r`.

### Pozostałe (C)

- **A51** wyjątki bez obsługi dają 500 zwykłym tekstem, którego SDK nie odczyta jako błędu bramki;
  treści w śladzie stosu nie było. Uzupełnia A35.
- **A52** klucz klienta w `api-key` lub `x-goog-api-key` idzie do dostawcy mimo klucza bramki; idą też
  nagłówki połączenia, a w odpowiedzi wracają `upgrade` i `proxy-authenticate`.
- **A53** `Host` nie jest sprawdzany.
- **A54** brak limitu czasu na przysłanie żądania i limitu połączeń.
- **A55** strumień: zerwany kończy się bez błędu; zwykły JSON zamiast SSE, `reasoning_details` i zdarzenie w
  dwóch wierszach `data:` wracają z tokenami.
- **A56** parametry adresu (`?api-version=`, `?limit=`) są po cichu gubione.
- **A57** błąd dostawcy cytujący klucz operatora wraca do klienta dosłownie.
- **A58** obraz: `HEALTHCHECK` ze stałym portem, brak przypięcia bazy, zależności i modelu; Compose bez
  `read_only`, `cap_drop` i limitu pamięci.

## 8. Jak to powtórzyć

```bash
.venv312/bin/python benchmarks/bramka_audytu.py uruchom 8799 &   # bramka z atrapą dostawcy
U=http://127.0.0.1:8799

curl -s --path-as-is $U/v1/models/../files        # A41: "url" pokazuje adres u dostawcy
curl -s "$U/v1/models/..%2Ffiles" -H 'Host: zla-strona.example'                        # A41, A53
curl -s -w ' %{http_code}\n' $U/v1/chat/completions -H 'X-Title: Żółw' \
    -d '{"messages":[{"role":"user","content":"ok"}]}'                                 # A51: 500
curl -s -w ' %{http_code}\n' $U/v1/completions -d '{"prompt":"ok"}'                    # 404
curl -s -w ' %{http_code}\n' $U/v1/chat/completions -H 'Origin: http://zla.example' -d '{}'  # 403
curl -sN $U/v1/chat/completions \
    -d '{"stream":true,"messages":[{"role":"user","content":"Pisze Jan Kowalski"}]}'   # strumień
kill %1

for c in naglowki sciezki pola bledy strumien serwer pamiec; do
    .venv312/bin/python benchmarks/bramka_audytu.py $c
done
```

Najkrótsze odtworzenie A40 w `httpx`:

```python
import asyncio, httpx
from polanon import Anonymizer, default_guards
from polanon.gateway.app import Gateway, GatewayConfig


def dostawca(request):
    print(request.content.decode())  # e-mail jest tu jawnie
    return httpx.Response(200, json={"choices": []})


app = Gateway(
    Anonymizer(default_guards(with_ner=False)),
    GatewayConfig(upstream="https://dostawca.example/v1"),
    transport=httpx.MockTransport(dostawca),
)


async def main():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://b") as c:
        await c.post(
            "/v1/chat/completions",
            json={
                "messages": [{"role": "user", "content": "Streść dokument"}],
                "documents": [{"text": "Kontakt: jan.testowy@example.com"}],
            },
        )


asyncio.run(main())
```

## 9. Czego nie sprawdziłem

- Zbudowanego obrazu, `docker compose` i skanu podatności zależności.
- Prawdziwych dostawców: czy wysyłają surowe U+2028, ustawiają ciasteczka, przyjmują `..` w ścieżce.
- DNS rebinding w przeglądarce.
- Zachowania z `httptools` i `uvloop` (`uvicorn[standard]`): tu działał h11.
- Równoległości ze spaCy; w tej rundzie maskowały same reguły.
- Długiej pracy: najdłuższa próba to 1000 żądań. Adresy `/polanon/*` przejrzałem tylko w kodzie.
