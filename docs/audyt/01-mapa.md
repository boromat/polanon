# R01 - mapa kodu i inwentaryzacja (polanon 0.5.2)

Stan: `main` = tag `v0.5.2` (commit 014bdbc), gałąź `audyt/0.5.2`. Kod biblioteki nietknięty.
Etykiety: `[odtworzone]` - komenda i jej wynik, `[policzone]` - policzone z plików, `[z kodu]` -
wniosek z czytania. Znaleziska: [ZNALEZISKA.md](ZNALEZISKA.md).

## 1. Środowisko

| Rzecz | Stan |
|---|---|
| Python 3.12.14, `.venv312` | Zainstalowany przez `uv`, z extras `dev, ner, judge, haystack, gateway, keyfile, docs, ocr, arbiter`, SDK `anthropic` i `openai` oraz `pl_core_news_md` 3.8.0. **Tego środowiska używać w dalszych rundach.** |
| Python 3.14.4, `.venv` | Dołożone extras `haystack` (3.6.0) i `arbiter` (onnxruntime 1.32.0, tokenizers 0.23.3). Nadal brak extra `ocr` (Pillow), stąd 3 dodatkowe pominięcia. |
| Arbiter | Pakiety są, modelu nie ma: eksport FastPDN wymaga torch, transformers i onnx oraz pobrania modelu. Nie wykonano. Testy arbitra używają atrapy. |
| OCR | Pakiety Pythona są w `.venv312`, programu `tesseract` nie ma (wymaga sudo). |
| Izolacja od sieci | Testy powinny działać bez sieci, ale nie udało się jej odciąć (`unshare` bez uprawnień), więc nie jest to potwierdzone. Telemetrię Haystacka wyłącza `tests/conftest.py:7`. |

## 2. Punkt odniesienia `[odtworzone]`

Obie wersje Pythona mają ten sam wynik; różnią się tylko pominięcia z braku pakietów.

| Sprawdzenie | 3.12.14 | 3.14.4 |
|---|---|---|
| `ruff check .` | czysto | czysto |
| `ruff format --check .` | 150 plików, czysto | 150 plików, czysto |
| `mypy polanon` | 62 pliki, 0 błędów | 62 pliki, 0 błędów |
| `pytest` | 3903 przeszły, 1 pominięty | 3900 przeszło, 4 pominięte |
| Pokrycie (próg 90%) | 98% (7584 instrukcje, 119 pominiętych) | 98% (7575 instrukcji, 119 pominiętych) |

Główny wynik pokrycia pomija `polanon/docs/*` i `integrations/haystack.py` (`pyproject.toml`,
`[tool.coverage.run]`). Zmierzone osobno, jak w CI, na 3.12: `docs` 97%, `haystack` 100%.

Najsłabiej pokryte: `fastpdn.py` 43% (sam eksport), `judge/__init__.py` 87%, `guards/_fastpdn.py` 90%,
`guards/arbiter.py` 91%, `__main__.py` 95%.

Wykrywanie na 3.12, do porównań przed i po zmianach:

| Pomiar | Wynik |
|---|---|
| `benchmarks/run.py --ner` | 13 dokumentów, 190 wystąpień: 188 zamaskowanych (99%), 0 częściowo, 2 pominięte (oba `LOCATION`), 6 nadmiarowych |
| `benchmarks/run_agent.py --ner` | 2 z 284 wartości wyciekły (`sopotu`; nazwisko zapisane cyrylicą), 6 z 284 tokenów na darmo |
| Odtwarzanie w `run_agent.py` | 46 z 47 dokładnie, 1 „jak zapisano”, 0 błędnie; strumień 42 z 42 |

Cała poprzeczka jedną komendą, w równoległych torach: `docs/audyt/poprzeczka.sh [VENV] [KATALOG]`.

## 3. Moduły `[policzone]`

„Zależy od”: moduły `polanon`, `*` oznacza import wewnątrz funkcji. „Leniwie” to import zewnętrzny
wewnątrz funkcji, „na starcie” - na poziomie modułu.

| Moduł | Linie | Rola | Publiczne nazwy | Zależności zewnętrzne | Zależy od (wewnątrz) |
|---|---:|---|---|---|---|
| `__init__.py` | 581 | fasada `Anonymizer`, `default_guards`, sprawdzanie dostępności NER i arbitra | `__all__`: 43 (niżej) | - | `_detection`, `allowlist`, `guards/_fastpdn`*, `guards/arbiter`*, `guards/base`, `guards/company_pl`, `guards/denylist`, `guards/international`, `guards/names_pl`, `guards/ner`*, `guards/recognizers_pl`, `guards/secrets`, `index`, `institutions`, `judge/base`, `judge/mock`, `leaks`, `output_sweep`, `pipeline`, `policy`, `pseudonyms`, `stream_restore`, `turn`, `types` |
| `__main__.py` | 761 | CLI `polanon`: maskowanie, `--restore`, pliki, klucz, raport | `DESCRIPTION`, `MISSING_MODEL`, `PASSWORD_VARIABLE`, `UndecodableInputError`, `main` | - | `docs/`, `docs/extract`, `docs/mask`, `institutions`, `keyfile`, `polanon`, `policy`, `report`, `types` |
| `_canonical.py` | 315 | postać kanoniczna wartości (podstawa stabilnych tokenów) | `canonical`, `base_form`, `scheme_digest` | - | `_matching`, `guards/names_pl` |
| `_detection.py` | 93 | uruchamia strażników i sprawdza ich wynik | `detect`, `custom_type_problem` | - | `_quotes`, `_view`, `guards/base`, `policy`, `types` |
| `_inflection.py` | 281 | odmiana nazwisk dla `<OSOBA_1:wołacz>` | `CASE_NAMES`, `case_of`, `inflected`, `surname`, `surname_forms`, `surname_cases`, `forget` | - | `_canonical`, `_matching`, `guards/names_pl` |
| `_known_parts.py` | 251 | części wartości, które same ją zdradzają (nazwisko, login) | `MIN_HANDLE_LENGTH`, `known_parts`, `known_forms`, `opening_forms`, `form_keys`, `forget`, `person_parts`, `MIN_LOGIN_SURNAME`, `MIN_SEPARATED_LOGIN_SURNAME`, `logins_of` | - | `_canonical`, `_inflection`, `_matching`, `allowlist`, `guards/names_pl`, `guards/recognizers_pl` |
| `_matching.py` | 1023 | szukanie każdego wystąpienia znanej wartości; bufory i `forget()` | `TOKEN_RE`, `CASED_TOKEN_RE`, `MIN_EMBEDDED_LENGTH`, `SHORT_NUMBER`, `NUMBER_JOINERS`, `type_of`, `base_token`, `surname_holder`, `held_type`, `fold`, `skeleton`, `squeeze`, `reading`, `folds`, `value_keys`, `token_keys`, `Ranges`, `Haystack`, `Needle`, `forget`, `needles`, `occurrences`, `known_value_ranges`, `form_matches`, `Placement`, `known_value_matches`, `place_known_values` | - | `_canonical`*, `_inflection`*, `_known_parts`*, `_places`*, `_view`, `policy` |
| `_places.py` | 273 | nazwy miast w przypadkach | `same_town`, `forget` | - | `guards/names_pl` |
| `_quotes.py` | 136 | cudzysłowy na brzegach nazw | `QUOTATION_MARKS`, `bare_name`, `unquoted`, `without_quotes` | - | `allowlist`, `types` |
| `_view.py` | 217 | widok tekstu dla strażników i powrót do pozycji oryginału | `DASHES`, `INVISIBLE`, `View`, `detection_view`, `read_cluster`, `as_read` | - | `_inflection`*, `policy`, `types` |
| `allowlist.py` | 398 | nazwy zostawiane czytelne, `WELL_KNOWN_NAMES` | `NAME_TYPES`, `PROTECTED_SOURCES`, `WELL_KNOWN_NAMES`, `Allowlist` | - | `_view`, `guards/names_pl`, `types` |
| `docs/__init__.py` | 57 | publiczne wejście dokumentów | `IMAGE_TOO_LARGE`, `MASKABLE_SUFFIXES`, `MAX_CHARS`, `OCR_UNAVAILABLE`, `SUPPORTED_SUFFIXES`, `TRUNCATION_MARKER`, `UNPACKS_TOO_LARGE`, `UNREADABLE`, `UNSUPPORTED`, `TextFormat`, `UnsupportedFileError`, `extract_text`, `mask_file`, `mask_files`, `masked_name`, `ocr` | - | `docs/extract`, `docs/mask`, `docs/ocr` |
| `docs/_docx.py` | 356 | maskowanie DOCX w miejscu (ZIP + XML) | `Package` | lxml (leniwie) | `docs/_segments` |
| `docs/_segments.py` | 197 | tekst pocięty na przebiegi i komórki | `MASKED_TOKEN_RE`, `Run`, `Segment`, `single`, `mask_segments`, `mask_text` | - | `polanon`, `policy`, `types` |
| `docs/_xlsx.py` | 286 | maskowanie XLSX komórka po komórce | `load`, `segments`, `save` | openpyxl (leniwie) | `docs/_segments` |
| `docs/extract.py` | 479 | tekst z PDF, DOCX, XLSX, CSV, JSON; limity rozpakowania | `logger`, `PDF_MARKER`, `MAX_CHARS`, `TRUNCATION_MARKER`, `UNSUPPORTED`, `OCR_UNAVAILABLE`, `UNREADABLE`, `UNPACKS_TOO_LARGE`, `IMAGE_TOO_LARGE`, `MAX_PARSED_XML_BYTES`, `MAX_UNPACKED_BYTES`, `MAX_XLSX_CELLS`, `UnsupportedFileError`, `naming`, `extract_text`, `parsing`, `require_extra`, `decode`, `refuse_if_it_unpacks_too_far`, `dialect_for`, `csv_rows`, `TEXT_SUFFIXES`, `IMAGE_SUFFIXES`, `SUPPORTED_SUFFIXES` | docx (leniwie), openpyxl (leniwie), pypdf (leniwie) | `docs/ocr` |
| `docs/mask.py` | 346 | zamaskowane kopie plików, zapis atomowy | `TextFormat`, `MASKABLE_SUFFIXES`, `mask_file`, `mask_files`, `masked_name` | docx (leniwie) | `docs/_docx`, `docs/_segments`, `docs/_xlsx`, `docs/extract`, `polanon`, `turn`, `types` |
| `docs/ocr.py` | 114 | OCR przez tesseract | `logger`, `LANGUAGES`, `MAX_OCR_PIXELS`, `ImageTooLargeError`, `is_available`, `ocr_image`, `ocr_pdf` | PIL (leniwie), pypdf (leniwie), pytesseract (leniwie) | - |
| `fastpdn.py` | 167 | jednorazowy eksport FastPDN do ONNX (sieć: Hugging Face) | `SOURCE`, `REVISION`, `STRIDE`, `NOTICE`, `CHECKS`, `export`, `main` | torch (leniwie), transformers (leniwie) | `guards/_fastpdn` |
| `gateway/__init__.py` | 22 | opis pakietu | - | - | - |
| `gateway/__main__.py` | 353 | CLI `polanon-gateway`, odmowa startu bez klucza poza loopback | `BAD_SETTING`, `Serve`, `main` | uvicorn (leniwie) | `gateway/_build`, `gateway/app`*, `institutions`, `policy` |
| `gateway/_build.py` | 148 | buduje anonimizator z opcji | `anonymizer`, `worker_anonymizer`, `names_in`, `OperatorNames` | - | `allowlist`, `guards/base`, `polanon`, `policy` |
| `gateway/app.py` | 1036 | aplikacja ASGI: trasy, klucze, CORS, nagłówki, strumienie | `logger`, `Scope`, `Receive`, `Send`, `GatewayConfig`, `cors_origin`, `Gateway` | httpx (na starcie) | `_matching`, `gateway/payloads`, `gateway/workers`, `polanon`, `stream_restore` |
| `gateway/payloads.py` | 796 | maskowanie i odtwarzanie ciał Chat/Responses/Messages/Embeddings | `GatewayRequestError`, `mask_chat_request`, `mask_embeddings_request`, `mask_responses_request`, `restore_chat_response`, `restore_responses_response`, `mask_messages_request`, `restore_messages_response`, `MessagesStream`, `ChatStream`, `ResponsesStream` | - | `leaks`, `pipeline`, `stream_restore`, `turn`, `types` |
| `gateway/workers.py` | 341 | pula procesów maskujących | `logger`, `Build`, `Kind`, `Unsupported`, `Masked`, `new_turn`, `masked_request`, `MaskingPool` | - | `_matching`, `gateway/payloads`, `polanon` |
| `guards/__init__.py` | 0 | pusty | - | - | - |
| `guards/_arbiter_weights.py` | 1571 | wagi arbitra (generowane) | `BIAS`, `WEIGHTS`, `VECTOR`, `THRESHOLDS` | - | - |
| `guards/_fastpdn.py` | 267 | FastPDN z pliku ONNX | `DEFAULT_DIRECTORY`, `MODEL_FILE`, `TOKENIZER_FILE`, `CONFIG_FILE`, `FORMAT`, `Entity`, `missing_files`, `pieces`, `entities_of`, `overlapping`, `FastPDN` | numpy (leniwie), onnxruntime (leniwie), tokenizers (leniwie) | - |
| `guards/_ml_filter_weights.py` | 1331 | wagi filtra ML (generowane) | `BIAS`, `WEIGHTS`, `VECTOR`, `THRESHOLDS` | - | - |
| `guards/_pesel_names.py` | 87 | imiona z rejestru PESEL | `MALE`, `FEMALE`, `AMBIGUOUS` | - | - |
| `guards/_software_english.py` | 75 | słownictwo oprogramowania | `SOFTWARE_WORDS` | - | - |
| `guards/_span_features.py` | 348 | cechy spanu dla filtra ML | `Vocab`, `Word`, `FEATURES`, `span_features`, `line_bounds`, `span_vector`, `span_context`, `ml_filter_score`, `ml_filter_keeps` | - | `_canonical`, `guards/_ml_filter_weights`, `guards/_software_english`, `guards/names_pl`, `guards/ner`, `types` |
| `guards/arbiter.py` | 517 | regresja rozstrzygająca między spaCy a FastPDN | `SPACY_MODEL`, `fastpdn_type`, `polish_runs`, `describe`, `probability`, `ArbiterGuard` | spacy (leniwie) | `_canonical`, `guards/_arbiter_weights`, `guards/_fastpdn`, `guards/_span_features`, `guards/base`, `guards/ner`, `types` |
| `guards/base.py` | 22 | interfejs `Guard` | `Guard` | - | `types` |
| `guards/company_pl.py` | 214 | firmy po formie prawnej | `COMPANY_SCORE`, `CompanyGuard` | - | `guards/base`, `types` |
| `guards/denylist.py` | 144 | wartości zawsze maskowane | `DenylistGuard` | - | `_view`, `guards/base`, `guards/company_pl`, `guards/names_pl`*, `types` |
| `guards/international.py` | 787 | formaty zagraniczne | `Check`, `is_valid_aba_routing`, `is_valid_uk_postcode_inward`, `Rule`, `RULES`, `InternationalGuard` | - | `guards/base`, `types` |
| `guards/names_pl.py` | 1530 | polskie imiona i nazwiska bez modelu | `Tag`, `CASES`, `ANY_TAG`, `NAME_SCORE`, `LONE_NAME_SCORE`, `fold`, `decline_masculine`, `decline_feminine`, `NAME_FORMS`, `AMBIGUOUS_FORMS`, `FOREIGN_TITLES`, `HONORIFICS`, `is_common_adjective`, `OPENING_CASES`, `surname_forms`, `capital_tells_a_name`, `capital_opens_a_sentence`, `noun_surname_nominatives`, `a_surname_nominatives`, `declined_surname_nominatives`, `forget_forms`, `person_name_parts`, `person_name_forms`, `login_name_parts`, `SurnameReading`, `surname_reading`, `PersonNameGuard` | - | `guards/_pesel_names`, `guards/base`, `types` |
| `guards/ner.py` | 1323 | spaCy: osoby, miejsca, organizacje; bufory wyników | `logger`, `LABEL_MAP`, `SUPPORTED`, `NER_SCORE`, `CHUNK_CHARS`, `CACHE_TEXTS`, `LABEL_STOPWORDS`, `NerGuard` | spacy (leniwie) | `_quotes`, `guards/_software_english`, `guards/_span_features`*, `guards/base`, `guards/names_pl`, `policy`, `types` |
| `guards/recognizers_pl.py` | 1620 | polskie identyfikatory z sumami kontrolnymi, adresy, telefony | `is_valid_pesel`, `is_valid_nip`, `is_valid_regon`, `is_valid_pl_id`, `is_valid_iban`, `is_valid_luhn`, `is_valid_ipv4`, `is_valid_ipv6`, `is_valid_vin`, `is_valid_plate`, `is_valid_land_register`, `is_valid_ksef`, `ADDRESS_PATTERN`, `ADDRESS_BEFORE_POSTCODE_PATTERN`, `ADDRESS_AFTER_LABEL_PATTERN`, `ADDRESS_BEFORE_TOWN_PATTERN`, `ADDRESS_STREET_FIELD_PATTERN`, `ADDRESS_NUMBER_FIELD_PATTERN`, `TOWN_AFTER_POSTCODE_PATTERN`, `TOWN_FIELD_PATTERN`, `OBFUSCATED_EMAIL_PATTERN`, `PROFILE_LINK_PATTERN`, `IPV6_PATTERN`, `IBAN_LENGTHS`, `COORDINATE_PAIR_PATTERN`, `ARC_COORDINATE_PAIR_PATTERN`, `LABELLED_COORDINATES_PATTERN`, `KEYED_COORDINATES_PATTERN`, `MAP_LINK_COORDINATES_PATTERN`, `Rule`, `Locator`, `PATTERNS`, `profile_handle`, `RegexGuard` | - | `guards/base`, `types` |
| `guards/secrets.py` | 189 | klucze API, hasła, klucze prywatne | `SecretsGuard` | - | `guards/base`, `types` |
| `index.py` | 768 | maskowanie dla RAG: dokumenty, pytania, magazyn tokenów | `StoredValue`, `MappingStore`, `InMemoryMappingStore`, `MaskedChunks`, `tokens_in`, `stored_mapping`, `mask_chunks`, `index_chunks`, `mask_query` | - | `_canonical`, `_known_parts`, `_matching`, `_view`, `guards/base`, `guards/names_pl`, `polanon`, `policy`, `pseudonyms`, `stream_restore`, `turn`*, `types` |
| `institutions.py` | 616 | nazwy sądów i urzędów zostawiane czytelne | `Institutions`, `INSTITUTION_MODES`, `READABLE_TYPES`, `check_institutions`, `Institution`, `find_institutions`, `institutions_in`, `without_institutions`, `towns_of_places` | - | `_matching`, `_places`, `_view`, `allowlist`, `guards/names_pl`, `types` |
| `integrations/__init__.py` | 4 | opis pakietu | - | - | - |
| `integrations/haystack.py` | 639 | komponenty Haystack 3 | `KEY_VARIABLE`, `PolanonDocumentMasker`, `PolanonQueryMasker`, `PolanonRestorer`, `PolanonStreamRestorer` | haystack (na starcie) | `polanon`, `policy`, `turn` |
| `judge/__init__.py` | 30 | leniwy eksport sędziów | `OllamaJudge`, `RemoteJudge` | httpx (leniwie) | `judge/ollama`, `judge/remote` |
| `judge/base.py` | 39 | protokół `Judge`, `JudgeError` | `JudgeError`, `JudgeFinding`, `Judge` | - | - |
| `judge/mock.py` | 27 | sędzia do testów | `MockJudge` | - | `judge/base` |
| `judge/ollama.py` | 69 | sędzia: lokalna Ollama | `logger`, `OllamaJudge` | httpx (na starcie) | `judge/base`, `judge/parsing`, `judge/prompt` |
| `judge/parsing.py` | 164 | parsowanie odpowiedzi sędziego | `MIN_FINDING_CHARS`, `parse_findings`, `reply_content` | - | `_matching`, `judge/base`, `judge/prompt`, `policy` |
| `judge/prompt.py` | 48 | prompt sędziego | `JUDGE_SYSTEM_PROMPT`, `ALLOWED_TYPES`, `build_user_prompt` | - | - |
| `judge/remote.py` | 77 | sędzia: zdalne API zgodne z OpenAI | `logger`, `RemoteJudge` | httpx (na starcie) | `judge/base`, `judge/parsing`, `judge/prompt` |
| `keyfile.py` | 278 | mapowanie w pliku: Argon2id + AES-256-GCM | `MAGIC`, `VERSION`, `KeyFileError`, `WrongPasswordError`, `CorruptKeyFileError`, `UnsupportedKeyFileError`, `save_mapping`, `load_mapping` | cryptography (leniwie) | - |
| `leaks.py` | 114 | ostatnia kontrola przed wysłaniem | `leaked_tokens` | - | `pipeline` |
| `output_sweep.py` | 177 | kontrola odpowiedzi po odtworzeniu | `SweepReport`, `sweep` | - | `_detection`, `_inflection`, `_matching`, `_view`, `allowlist`, `guards/base`, `institutions`, `stream_restore`, `types` |
| `pipeline.py` | 904 | etap 1 i 2, scalanie spanów, przydział tokenów | `mask_known_values`, `anonymize` | - | `_canonical`, `_detection`, `_inflection`, `_known_parts`, `_matching`, `_quotes`, `_view`, `allowlist`, `guards/base`, `guards/names_pl`, `institutions`, `judge/base`, `judge/parsing`, `policy`, `pseudonyms`, `types` |
| `policy.py` | 140 | typy danych, etykiety i wzorce tokenów | `ENTITY_TYPES`, `Mode`, `MODES`, `check_mode`, `TOKEN_PATTERN`, `SURNAME`, `CASED_TOKEN_PATTERN`, `LABEL_TO_ENTITY`, `token_for`, `entity_type_for_token`, `enabled_entities`, `entity_type_named` | - | `_inflection`* |
| `pseudonyms.py` | 243 | stabilne tokeny z HMAC-SHA256 | `SCHEME`, `MIN_KEY_BYTES`, `DEFAULT_DIGITS`, `COLLISION_STEP`, `PseudonymCollisionError`, `Pseudonyms`, `owner_lookup` | - | `_canonical`, `policy` |
| `report.py` | 182 | raport zamian (CSV/JSON) | `FIELDS`, `Replacement`, `ReplacementReport`, `replacement_report` | - | `_matching`, `stream_restore`, `types` |
| `stream_restore.py` | 191 | odtwarzanie w tekście i w strumieniu | `RESTORED_TOKEN_PATTERN`, `restored`, `restoring_key`, `tokens_written`, `StreamRestorer` | - | `_inflection`, `policy` |
| `turn.py` | 531 | `MaskedTurn`: jedno wywołanie modelu | `UnknownBlocks`, `MASKING_PASSES`, `settled`, `token_instructions`, `MaskedTurn` | - | `_matching`, `guards/denylist`, `output_sweep`, `polanon`, `stream_restore`, `types` |
| `types.py` | 270 | wspólne typy, wyjątki, `merge_spans` | `JudgeFallback`, `MaskingUnavailableError`, `NerModelUnavailableError`, `Span`, `ADDED_SOURCE`, `ADDED_SCORE`, `AnonymizationResult`, `merge_spans` | - | `_view`* |

Razem 62 plików, 24563 linii.

Zależności na poziomie modułu mają tylko `judge/ollama.py`, `judge/remote.py`, `gateway/app.py`
(httpx) i `integrations/haystack.py` (haystack), czego pilnuje `tests/test_layering.py`. Rdzeń nie ma
innych.

## 4. Publiczne API

### 4.1 `polanon` (`__all__`, 43 nazwy)

- Fasada: `Anonymizer`, `default_guards`, `ner_available`, `arbiter_available`, `DEFAULT_ENABLED`.
- Strażnicy: `Guard`, `RegexGuard`, `SecretsGuard`, `CompanyGuard`, `PersonNameGuard`,
  `InternationalGuard`, `DenylistGuard`. `NerGuard` i `ArbiterGuard` są tylko w `polanon.guards.*`.
- Tura i odtwarzanie: `MaskedTurn`, `StreamRestorer`, `token_instructions`, `leaked_tokens`,
  `sweep`, `SweepReport`, `mask_known_values`.
- Indeks: `MappingStore`, `InMemoryMappingStore`, `StoredValue`, `MaskedChunks`, `stored_mapping`,
  `tokens_in`, `Pseudonyms`, `PseudonymCollisionError`.
- Typy i polityka: `AnonymizationResult`, `Span`, `merge_spans`, `ENTITY_TYPES` (34 typy),
  `TOKEN_PATTERN`, `CASED_TOKEN_PATTERN`, `token_for`, `Allowlist`, `WELL_KNOWN_NAMES`.
- Sędzia i błędy: `Judge`, `JudgeFinding`, `JudgeError`, `JudgeFallback`, `MockJudge`,
  `MaskingUnavailableError`, `NerModelUnavailableError`.

### 4.2 Klasy i funkcje

W bibliotece nie ma klas `Pipeline`, `Turn`, `Index` ani `Report`; ich role pełnią nazwy z tabeli.

| Szukana nazwa | W kodzie | Wejścia |
|---|---|---|
| `Pipeline` | `Anonymizer(guards, judge=None, *, enabled, judge_fallback, allowlist, pseudonyms, institutions)` | `anonymize` (async), `anonymize_sync`, `restore`, `stream_restorer`, `sweep`, `mask_chunks`, `index_chunks`, `mask_query`, `turn` |
| `Turn` | `MaskedTurn(anonymizer, *, known, mapping, unknown_blocks, plain_input)` | `mask`, `mask_data`, `mask_messages`, `restore`, `restore_data`, `stream_restorer`, `unknown_tokens`, `sweep`, `counts`, `mapping` |
| `StreamRestorer` | `StreamRestorer(mapping, *, escape=None)` | `feed`, `flush` |
| `Index` | `polanon.index`: `MappingStore` (protokół), `InMemoryMappingStore` | `get`, `add`; funkcje `mask_chunks`, `index_chunks`, `mask_query`, `stored_mapping` |
| `Pseudonyms` | `Pseudonyms(key, *, scope="", digits=12, collisions=None)` | `token`, `fingerprint`, `allocate`, `record_collision`, `key_id`, `settings`, `collisions` |
| `Report` | `polanon.report`: `replacement_report(result_or_mapping, masked_text=None)` | `ReplacementReport.to_csv`, `.to_json` |
| `keyfile` | `save_mapping(mapping, path, password)`, `load_mapping(path, password)` | błędy `KeyFileError` i trzy podklasy |
| Dokumenty | `polanon.docs` | `extract_text`, `mask_file`, `mask_files`, `masked_name` |
| Sędziowie | `polanon.judge`: `OllamaJudge`, `RemoteJudge` | `review` (async) |
| Haystack | `polanon.integrations.haystack` | `PolanonDocumentMasker`, `PolanonQueryMasker`, `PolanonRestorer`, `PolanonStreamRestorer` |

### 4.3 Wiersz poleceń

`polanon` (`polanon/__main__.py`) nie ma podkomend, tylko flagi: `[text ...]`, `--version`, `--file`
(wielokrotnie), `--out`, `--mapping`, `--restore`, `--save-key`, `--key`, `--report`, `--json`, `--ner`,
`--spacy-model`, `--paranoid`, `--institutions {readable,readable_with_town,masked}`, `--skip`
(wielokrotnie). Kody wyjścia: 0, 2 (błąd wejścia lub zapisu), 3 (brak pakietu lub modelu). Hasło:
`POLANON_KEY_PASSWORD` albo terminal.

`polanon-gateway` (`polanon/gateway/__main__.py`): `--upstream`, `--host` (127.0.0.1), `--port` (8787),
`--rules-only`, `--spacy-model`, `--paranoid`, `--arbiter`, `--fastpdn-dir`, `--no-well-known-names`,
`--allow`, `--allow-file`, `--institutions`, `--skip`, `--instructions {pl,en,none}`, `--cors-origin`,
`--token`, `--pii-map`, `--drop-unsupported` lub `--pass-unsupported`, `--max-body-mb` (10),
`--timeout`, `--workers`. Zmienne: `POLANON_KEY`, `POLANON_GATEWAY_KEY`, `POLANON_UPSTREAM_KEY`,
`POLANON_EXTENSION_TOKEN`.

`python -m polanon.fastpdn`: `--dir`, `--revision`.

### 4.4 Trasy bramki (`polanon/gateway/app.py:303`)

Prefiks `/v1` jest zdejmowany dowolną liczbę razy.

| Trasa | Uwierzytelnienie | Działanie |
|---|---|---|
| `GET /health` | brak | stan |
| `POST /polanon/mask`, `/polanon/restore` | token rozszerzenia, a bez niego klucz bramki, jeśli jest | bez dostawcy |
| `POST /chat/completions`, `/responses`, `/messages` | klucz bramki, jeśli jest | maskowanie, kontrola, wysłanie, odtworzenie; także strumień |
| `POST /embeddings`, `/messages/count_tokens` | klucz bramki, jeśli jest | maskowanie, odpowiedź bez odtwarzania |
| `GET /models`, `/models/*` | klucz bramki, jeśli jest | przekazanie |

## 5. Miejsca podwyższonego ryzyka

To lista do ataku, nie lista błędów. Bez innej etykiety: `[z kodu]`.

### Parsowanie i walidacja
- Sumy kontrolne: `polanon/guards/recognizers_pl.py:24` (PESEL), `:42` (NIP), `:56` (REGON), `:72` (dowód),
  `:82` (IBAN), `:92` (Luhn), `:128` (VIN), `:154` (KW), `:183` (KSeF). `int()` przyjmuje też cyfry spoza
  ASCII, więc sprawdzić, co dociera do walidatorów.
- Liczby w kratkach i z odstępami: `polanon/guards/recognizers_pl.py:799`.
- JSON w tekście maskowany po wartościach, a nazwy pól pomijane: `polanon/leaks.py:35`, `polanon/leaks.py:75`,
  `polanon/gateway/payloads.py:656`.
- Odpowiedź sędziego, najwyżej 50 prób znalezienia obiektu: `polanon/judge/parsing.py:25`, `:112`.
- Mapowanie od klienta rozszerzenia: `_text_and_mapping` w `polanon/gateway/app.py`.

### Unicode i pozycje
- Widok tekstu i powrót do pozycji oryginału: `polanon/_view.py:71`, `:89`, `:170` (sekwencje ucieczki).
- Dopasowanie w tekście złożonym i zwiniętym: `polanon/_matching.py:219`, `:232`, `:624`, `:890`.
- Zgadywanie kodowania w CLI: `polanon/__main__.py:684`; w dokumentach `decode` w `polanon/docs/extract.py`.
- Scalanie i przycinanie spanów: `polanon/types.py:74`, `:213`; `polanon/pipeline.py:427`, `:455`.

### Wyrażenia regularne
- Najwięcej w `recognizers_pl.py` (78 wywołań `re.compile`), `international.py` (33), `names_pl.py` (32),
  `secrets.py` (23), `ner.py` (17) `[policzone]`.
- Wzorzec z denylisty składany z danych użytkownika: `polanon/guards/denylist.py:100`.
- Próba wstępna `[odtworzone]`: 6 strażników regułowych, 18 zdegenerowanych tekstów, do 80 tys. znaków.
  Najdłuższy odczyt 0,31 s, wzrostu kwadratowego nie widać. Trzy przypadki, które przy obciążonej maszynie
  wyglądały gorzej (`regex_pl` na znakach nowej linii i jedynkach, `intl` na literach „a”), powtórzone
  osobno rosną liniowo do 320 tys. znaków (229-489 ms). Próba nie zastępuje przeglądu wzorców.

### Stan współdzielony, wątki, asyncio
- Bufory `lru_cache` z prawdziwymi wartościami i ich czyszczenie: `polanon/_matching.py:486`; pominięty
  bufor: `polanon/output_sweep.py:79` (A04). Poza bramką nikt `forget()` nie woła.
- Bufory modelu po 20 000 tekstów, klucz to skrót SHA-256: `polanon/guards/ner.py:67`, `:1138`.
- Blokady: `polanon/guards/ner.py:62`, `:68`; `polanon/guards/_fastpdn.py:226`; `polanon/index.py:93`.
- Model spaCy a wątki: `polanon/gateway/app.py:259`, `polanon/__init__.py:328`, `polanon/pipeline.py:867` (A03).
- Praca na pętli zdarzeń: `polanon/gateway/app.py:668` (A02), `restored` w `_extension_restore`, `:551`.
- Pula procesów, zastępowanie padłego, anulowanie: `polanon/gateway/workers.py:207`, `:236`, `:244`.

### Błędy i logi
- Sędzia, który zawiedzie, domyślnie nie blokuje wysyłki: `polanon/pipeline.py:874`,
  `JudgeFallback.SEND_STAGE1` w `polanon/__init__.py:337`; zostaje `judge_failed=True`.
- Zamiana wyjątków na `MaskingUnavailableError` z zachowaną przyczyną (`from exc`): `polanon/turn.py:211`,
  `polanon/index.py:260`, `:313`. Przyczyna może cytować dane, gdy aplikacja loguje cały ślad.
- Log bramki zawiera ścieżkę żądania: `polanon/gateway/app.py:341`.
- Brak modelu spaCy: bramka startuje z samymi regułami i mówi o tym tylko w banerze: `polanon/gateway/_build.py:39`.

### Pliki
- Zapis w miejscu: `polanon/__main__.py:737` (A06). Zapis atomowy: `polanon/keyfile.py:268`,
  `polanon/docs/mask.py:337`; ten drugi tworzy plik z domyślnymi prawami.
- Archiwa i XML: `polanon/docs/extract.py:315` (limit z katalogu ZIP), `polanon/docs/_docx.py:90` (parser).
- PDF: przed czytaniem nie ma limitu stron ani rozmiaru, jest tylko limit znaków: `polanon/docs/extract.py:288`.

### Kryptografia i klucze
- Plik klucza: `polanon/keyfile.py:188`, `:202`, `:214`. Pseudonimy: `polanon/pseudonyms.py:192`; zakaz
  kopiowania klucza: `:201`.
- Porównania kluczy w stałym czasie: `polanon/gateway/app.py:567`, `:690`.

### Bramka: nagłówki i dane
- Lista nagłówków zakazanych zamiast dozwolonych: `polanon/gateway/app.py:66`, `:694` (A01).
- Odpowiedzi przekazywane bez odtwarzania, w tym błędy dostawcy: `polanon/gateway/app.py:1021`.
- Treść niemaskowalna przy `--pass-unsupported`: `polanon/gateway/payloads.py:645`.
- Przerwany strumień i reszta z bufora: `polanon/gateway/app.py:472`, `polanon/stream_restore.py:176`.

### Limity

| Limit | Wartość | Miejsce |
|---|---|---|
| Żądanie bramki | 10 MB | `polanon/gateway/app.py:569` |
| Tekst z dokumentu | 200 000 znaków | `polanon/docs/extract.py:45` |
| XML czytany w całości | 64 MB | `polanon/docs/extract.py:58` |
| Archiwum po rozpakowaniu | 200 MB | `polanon/docs/extract.py:61` |
| Komórki XLSX | 2 000 000 | `polanon/docs/extract.py:65` |
| Obraz do OCR | 50 mln pikseli | `polanon/docs/ocr.py:26` |
| Odpowiedź dostawcy, liczba kolejkowanych wywołań, tekst podany bibliotece | brak | `polanon/gateway/app.py:481`, `polanon/gateway/workers.py:244` |

## 6. Spójność

| Sprawdzenie | Wynik |
|---|---|
| Wersja `[policzone]` | `__version__` = 0.5.2; `CHANGELOG.md` ma 0.5.2 z 2026-12-20 i pustą sekcję `Unreleased`; `pyproject.toml` bierze wersję z `polanon.__version__`. Zgodne. |
| README a README.pl `[policzone]` | Po 28 nagłówków, te same poziomy i kolejność, po 32 bloki kodu. Zgodne co do budowy; treści nie porównano. |
| Extras a importy `[policzone]` | Zgodne poza `lxml` (A07). `numpy` w `guards/_fastpdn.py` też jest pośrednie, przez onnxruntime. `torch`, `transformers` i `onnx` do eksportu celowo nie są w extras, podaje je komunikat. |
| Flagi i typy a README `[policzone]` | Braki w README: A08. |
| Wersje Pythona | Deklarowane 3.11-3.13. 3.14 przechodzi, ale nie ma jej w klasyfikatorach ani w CI. |

## 7. Propozycja podziału dla R02-R09

Zakres R02 (wykrywanie) wynika z treści zlecenia, reszta to propozycja; pierwszeństwo mają polecenia rund.

| Runda | Zakres | Od czego zacząć |
|---|---|---|
| R02 | Wykrywanie: fałszywe negatywy i pozytywy | `recognizers_pl`, `names_pl`, `ner`; małe litery, cyrylica, cyfry spoza ASCII |
| R03 | Potok i odtwarzanie | `pipeline`, `types`, `_matching`, `_view`, `stream_restore`, `_inflection` |
| R04 | Tura, indeks, pseudonimy | `turn`, `index`, `pseudonyms`, `_canonical`; kolizje i współbieżny magazyn |
| R05 | Dokumenty i CLI | `docs/*`, `__main__`; uszkodzone pliki, ukryty tekst, A05, A06 |
| R06 | Bramka | nagłówki (A01), błędy dostawcy, strumienie, `payloads`, rozszerzenie |
| R07 | Bezpieczeństwo i prywatność | `keyfile`, logi i łańcuchy wyjątków, bufory (A04), sędziowie, telemetria Haystacka |
| R08 | Wydajność i pamięć | A02, wyrażenia na dłuższych i złośliwych tekstach, bufory NER, duże mapowania, wątki (A03) |
| R09 | Testy i dokumentacja | słabo pokryte moduły, treść obu README, `THREAT_MODEL.md`, A07, A08 |

## 8. Czego nie sprawdziłem

- Arbitra z prawdziwym modelem FastPDN i OCR z prawdziwym tesseractem.
- Pythona 3.11 i 3.13, Windows, najstarszych dozwolonych wersji pakietów, zbudowanego wheela i obrazu Dockera.
- Braku sieci w testach: nie dało się jej odciąć.
- Zgodności treści obu README i poprawności przykładów poza tymi, które mają testy.
- `benchmarks/` (poza uruchomieniem dwóch pomiarów), `deploy/open-webui` i `examples/`: tylko obecność plików.
- Większych modułów nie przeczytałem w całości: `recognizers_pl`, `names_pl`, `international`,
  `institutions`, `_matching`, `payloads`, `haystack`. Role i zależności pochodzą z AST i docstringów.
- Bezpieczeństwa spaCy w wątkach: próba bez różnic niczego nie dowodzi.
