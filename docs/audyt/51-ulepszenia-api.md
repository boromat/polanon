# R51 - ulepszenia III: powierzchnia publicznego API

Gałąź `audyt/0.5.2`, „przed” to `4904f98`, kod w `300a578`. Znaleziska A338-A347 w [ZNALEZISKA.md](ZNALEZISKA.md). Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej. Dane zmyślone, bez sieci, bez zmiany wersji, tagów i `push`.

R33 i R39 ujednoliciły nazwy, a R45 i R49 część błędów. Ta runda sprawdziła **każdy** argument: 101 argumentów, każdy z maksymalnie 10 złymi wartościami.
Najgorsze nie były niejasne błędy, tylko wywołania, które złą wartość **przyjmowały** i odpowiadały, że wszystko w porządku.

## 1. Co zmienione i jakie kryterium

Testy są w `tests/test_public_arguments.py`.

| ID | Przed | Po | Test |
|---|---|---|---|
| A338 | `with_ner=None`, z niewczytanego ustawienia, maskuje samymi regułami; `"false"` znaczy „tak” | `TypeError` dla 7 przełączników i `pii_map` | `test_a_switch_is_on_or_off` |
| A339 | `leaked_tokens(obiekt)` daje `[]`, czyli „nic nie wycieka”, choć niczego nie przeczytało | `TypeError` albo `default=str`, jak w `mask_data` | `test_a_leak_check_...` (3) |
| A340 | `sweep` z `{"PESLE"}` albo `institutions="maskd"` daje czysty raport | `ValueError` z właściwym typem | `test_a_sweep_refuses_types_and_modes_nothing_would_find` |
| A341 | `Pseudonyms.token(x, "OSOBA")` daje token, którego nie ma w indeksie, więc nie da się znaleźć ustępów do usunięcia | `ValueError`: typ to `PERSON` | `test_a_stable_token_is_not_made_under_a_label` |
| A342 | reszta A36: „'NoneType' object has no attribute 'replace'” | `TypeError` z nazwą argumentu | `test_a_text_is_a_str`, `test_a_path_is_a_str_or_a_path`, `test_a_slip_is_told_by_name` |
| A343 | `GatewayConfig(unsupported="keep")` przyjęte, potem każdy obraz odrzucony | błąd przy budowie; mówi, że tu to `'pass'` | `test_the_gateway_refuses_a_setting_no_field_takes` |
| A344 | sędzia z `model=None` zawodzi zawsze, tekst idzie po samym etapie 1 | `TypeError` przy budowie | `test_a_judge_is_not_built_from_...` |
| A345 | `mask_chunks(słownik)` maskuje klucze; `max_chars=-1` ucina znak; `spacy_model=Path(...)` pada | dwa pierwsze odrzucone, `Path` działa | `test_a_slip_...`, `test_a_limit_...`, `test_a_model_directory_...` |

Sonda, te same próby na obu stanach kodu `[policzone]`:

| Wynik próby | Przed | Po |
|---|---:|---:|
| błąd z głębi, bez nazwy argumentu | 314 | **0** |
| przyjęte po cichu | 168 | 15 |
| razem prób | 897 | 897 |

Z 15 przyjętych 9 to liczba jako przełącznik (działała, więc działa), jedno to `masked_name("...")`, teraz poprawne, a 5 to `restore_data` z obiektem (A346).

## 2. Nazwy

Nazwy były już spójne, więc żadnej nie zmieniłem. Doszły testy, które tego pilnują:

- mapowanie wszędzie nazywa się `mapping`, tekst `text`; wyjątki to `restored_text` w `sweep` i `masked_text` w raporcie;
- 10 par, w których metoda i funkcja robią to samo (`mask_file`, `turn` i `MaskedTurn`, `anonymize` i `anonymize_sync`...), ma te same argumenty, kolejność i wartości domyślne.

`unknown_blocks` i `unsupported` nadal mają różne słowa (A251), ale błąd podaje teraz słowo drugiej strony.

## 3. Wartości domyślne

**Żadnej nie zmieniłem.** `unknown_blocks="raise"`, `unsupported="refuse"` i brak `default` w `mask_data` już odmawiają. Zaskakiwało to, co działo się z wartością niewczytaną, i to naprawia A338.

`judge_fallback="send_stage1"` nadal przepuszcza tekst, gdy sędzia zawiedzie. `"block"` byłoby bezpieczniejsze, ale obecne zachowanie jest opisane i pilnują go testy, więc to decyzja właściciela przy 0.6.

## 4. Zgodność wstecz

- **Nic nie zmieniło nazwy ani wartości domyślnej.** Migawka sygnatur 0.5.2 (`test_api_compatibility.py`) przechodzi; `leaked_tokens` dostał tylko nowy, opcjonalny `default`.
- **Testy z wydania 0.5.2** (bez `test_agent_benchmark.py`) na kodzie przed i po: 3866 zaliczonych i te same 26 porażek w obu. Pochodzą więc sprzed tej rundy; ona nie dodała żadnej.
- **Świadome zerwania** to A338-A341, A343, A344 i dwa z A345: wywołanie, które 0.5.2 przyjmowało, kończy się błędem. Każde jest w `CHANGELOG.md`, `[Unreleased]`.
- **Najczęściej trafi się `leaked_tokens` z datą w treści.** Naprawa to `default=str`. Przy pustym mapowaniu treść nie jest czytana, więc błąd pojawi się dopiero, gdy coś zostanie zamaskowane.
- Kilka błędów zmieniło typ z `AttributeError` na `TypeError`.

## 5. Czy testy coś łapią

20 usterek wprowadzonych po kolei w kopii, po jednej w nowych sprawdzeniach i jedna zmieniona nazwa argumentu: **złapane 20 z 20**. Kopia bez usterki przechodzi.

## 6. A03

Opis wątków w docstringach, obu README i `EXTENSION_API.md` jest zgodny od R44: wątki dzielą `Anonymizer` i turę, a wywołania jednej rozmowy idą po kolei. Przeczytałem wszystkie miejsca, zmian nie było trzeba `[z kodu]`.

## 7. Liczby

| Pomiar | Przed | Po |
|---|---|---|
| `run.py`, 10 zbiorów, i `run_agent.py`, same reguły | 11 plików wyniku | identyczne; `core` 182 ze 190 |
| `run.py --ner` i `run_agent.py --ner` | 2 pliki wyniku | identyczne; `core` 189 ze 190 |
| Testy | 7853, 1 pominięty | **8055**, 1 pominięty (`tesseract`) |
| Pokrycie | 99%, 117 instrukcji niepokrytych | 99%, 116 |

Czas na regułach, najlepszy wynik z 3 procesów na przemian; pamięć to szczyt `tracemalloc`:

| Korpus | Przed | Po | Zmiana | MB przed / po |
|---|---:|---:|---:|---|
| czat | 6,38 ms | 6,41 ms | +0,6% | 1,28 / 1,31 |
| email | 24,9 ms | 25,0 ms | +0,3% | 0,21 / 0,21 |
| umowa | 241 ms | 242 ms | +0,3% | 1,80 / 1,81 |
| cv+zalacznik | 950 ms | 949 ms | -0,1% | 6,52 / 6,52 |
| 500 PESEL | 62,2 ms | 62,8 ms | +0,8% | 2,02 / 2,02 |
| 500 nazwisk | 70,1 ms | 69,8 ms | -0,3% | 4,05 / 4,05 |
| 2000 nazwisk | 325 ms | 322 ms | -0,8% | 14,47 / 14,47 |
| proza bez danych | 164 ms | 163 ms | -0,6% | 1,46 / 1,46 |
| `leaked_tokens`, duża treść | 1800 ms | 1808 ms | +0,5% | |
| `restore_data` | 6,54 ms | 6,59 ms | +0,9% | |
| `sweep`, 8 KB | 43,0 ms | 42,7 ms | -0,8% | |
| 1000 stałych tokenów | 4,91 ms | 5,07 ms | +3,2% | |

- `cv+zalacznik` i „2000 nazwisk” pokazały najpierw +2,9% i +1,8%. W tabeli jest powtórka z 6 par procesów, w której różnica znikła.
- Stały token kosztuje ok. 0,15 µs więcej: to dwa sprawdzenia typu.

`bash docs/audyt/poprzeczka.sh .venv312`: **kod wyjścia 0**, wszystkie kroki kod 0.

## 8. Otwarte i niesprawdzone

- **A346:** `restore_data` po cichu oddaje obiekt, którego nie czyta. To nie wyciek, a odmowa zepsułaby argumenty narzędzi z datą.
- **A347:** `polanon.anonymize` da się zaimportować, choć nie jest publiczne, i ma `existing_mapping`.
- **A250, A251, A333** bez zmian: różne wyjątki za tę samą pomyłkę, dwa słowniki jednego wyboru, odwrócone mapowanie.
- Komponentów Haystacka sonda nie objęła, przeszły tylko ich dotychczasowe testy.
- Nie uruchomiono Pythona 3.11 i 3.13, Windows, arbitra z FastPDN, `mutanty_audytu.py` ani pomiaru czasu ze spaCy.
