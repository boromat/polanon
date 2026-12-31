# R26 - naprawy partii M: PESEL bez zera, tura, strumień i przecieki

Gałąź `audyt/0.5.2`, Python 3.12, `pl_core_news_md`. „Przed” to `39693c3`, „po” to `2b764b1`, „stary kod” to `main` (`014bdbc`);
„przed” i „stary kod” w osobnych worktree. Dane zmyślone, bez sieci.

## 1. Co zrobiono

| Znalezisko | Commit | Przyczyna i zmiana |
|---|---|---|
| A165 PESEL bez zera | `f0df5ea` | reguły znały tylko 11 cyfr. Teraz 8-10 cyfr po słowie „PESEL”, w jego kolumnie i polu, a 10 cyfr także bez etykiety, gdy nie mogą być niczym innym |
| A187 kontrola | `65e205b` | kontrola nie uruchamia detektorów, więc nie znała krótszego zapisu. Numer bez `+48`, `PL` lub zer jest teraz częścią znanej wartości, tak jak nazwisko osoby; tak samo login `jan.wichrowski` |
| A192 tura | `c1165a2` | za długa liczba daje `MaskingUnavailableError`, także w `mask_messages` i `leaked_tokens`; JSON po BOM jest czytany jako JSON, a BOM znika |
| A186 tokeny | `9544cfc` | etykieta bez `_`, w innym przypadku i z „nr” jest porównywana z tokenami mapowania. Token jest **zgłaszany, nie odtwarzany**, jak inne przekręcone |
| A188 zdrobnienia | `9544cfc`, `aeb86b1` | nowa lista `_diminutives.py`; służy tylko `sweep`, niczego nie maskuje |

Decyzje, które warto znać:

- **A187 zmienia obie strony naraz.** Bramka odmawia wywołania, gdy kontrola coś znajdzie, więc kontrola nie może widzieć więcej niż maskowanie.
- **PESEL z zerem i bez zera ma dwa tokeny numerowane**, żeby każdy zapis wrócił co do znaku. Token stały (`Pseudonyms`) jest jeden.
- **Bez etykiety liczą się tylko urodzeni w latach 2000-2009.** Inaczej `2023011106`, data z numerem, uchodziłaby za osobę z 1902 r.
- **Zmienia się granica obrony**, więc poprawiono `THREAT_MODEL.md`, oba README i `CHANGELOG.md`.

## 2. Testy dowodowe `[odtworzone]`

| Testy | Stary kod | Po |
|---|---|---|
| `test_pesel_without_zeros.py` (A165) | **26 failed, 28 passed** | **54 passed** |
| `test_docs_mask.py -k test_a165` (TXT i DOCX) | **2 failed** | **2 passed** |
| `test_bent_tokens_and_short_names.py` (A186, A188) | **21 failed, 12 passed** | **33 passed** |
| `test_leaks_of_numbers.py` (A187) | **15 failed, 5 passed** | **20 passed** |
| `test_turn_odd_values.py` (A192) | **6 failed** | **6 passed** |

Zielone na starym kodzie to kontrprzykłady: zamówienia, kwoty, znaczniki czasu, cudze nazwiska i zwykłe znaczniki HTML.

## 3. Wykrywanie `[odtworzone]`

| Pomiar | Przed | Po |
|---|---|---|
| `run.py --ner` | 188 ze 190, 6 nadmiarowych | wyjście identyczne |
| `run.py`, `run_agent.py`, `run_agent.py --ner` | - | wyjście identyczne |
| `proby` ze spaCy i wszystkie części bez niego | - | wyjście identyczne |
| `niezmienniki proby`, `bramka ksztalty`, `strumien` bez `pamiec` | - | wyjście identyczne |
| `weryfikacja3`: inny wynik niż ok | 9 ze 139 | **3** ze 139 (A98, A147, A152) |
| `weryfikacja`, `weryfikacja2 lekkie` | - | te same oceny |

Szóstą zamkniętą próbą jest A154: ustęp ucięty po 35 znakach zostawiał 10 cyfr PESEL-u. Przed: 6 z 6 przebiegów jawnych, po: 6 z 6 ok.

Te zbiory nie mają PESEL-i bez zera, więc nie mówią nic o A165. Osobny pomiar na liczbach losowych, same reguły.

PESEL-e urodzonych w latach 2001-2009, zostało jawnych z 2000:

| Zapis | Przed | Po |
|---|---|---|
| `PESEL: …` | 1836 | **0** |
| `Jan Kowalski, …, Radom` | 1801 | **0** |
| pod nagłówkiem `PESEL` w tabeli | 1810 | **0** |
| `Zamówienie nr … wysłane.` | 1848 | 1848, celowo |

Brakujące 10% „przed” to numery z poprawną sumą NIP. Rocznik 2000 traci dwa zera i był już maskowany jako telefon.

Inne liczby 10-cyfrowe wzięte za PESEL, z 20 000 (przed: 0 wszędzie):

| Liczby | W zdaniu | Po „Zamówienie nr” | Przed „zł” | Po „PESEL:” |
|---|---|---|---|---|
| losowe | 56 (0,28%) | 0 | 0 | 362 (1,8%) |
| znacznik czasu 2024-2027 | 0 | 0 | 0 | 176 |
| znacznik czasu 2008-2012 | 550 (2,8%) | 0 | 0 | 593 |
| `RRRRMMDDnn`, 2010-2030 | 0 | 0 | 0 | 670 |
| `RRMMDDnnnn`, 2010-2030 | 119 (0,6%) | 0 | 0 | 685 |

Dla porównania: dotychczasowa reguła bierze za PESEL 1,72% losowych liczb 11-cyfrowych.

## 4. Czas, pamięć, mutanty `[odtworzone]`

R09 to liczby z [09-wydajnosc.md](09-wydajnosc.md). Reguły: najlepszy z 7, dwa przebiegi na wersję. SpaCy: `wydajnosc pomiar --ner`.

| Tekst | Reguły R09 | przed | po | Pamięć przed | po | spaCy R09 | przed | po |
|---|---|---|---|---|---|---|---|---|
| e-mail, 5 KB | 38 ms | 38 ms | 39 ms | 0,16 MB | 0,16 MB | 97 ms | 105 ms | 104 ms |
| umowa, 50 KB | 363 ms | 378 ms | 379 ms | 1,57 MB | 1,58 MB | 982 ms | 1035 ms | 1041 ms |
| 500 PESEL-i | 88 ms | 91 ms | 92 ms | 1,85 MB | 1,80 MB | 281 ms | 292 ms | 290 ms |
| 2000 nazwisk | 1,12 s | 0,97 s | 0,97 s | 14,1 MB | 14,2 MB | 2,19 s | 2,22 s | 2,19 s |
| proza bez danych | 322 ms | 312 ms | 307 ms | 1,46 MB | 1,46 MB | 817 ms | 858 ms | 879 ms |

- Ta runda nie zmienia czasu ani pamięci ponad rozrzut pomiaru. Umowa jest 4-6% powyżej R09 **już na kodzie sprzed rundy**.
- Rozmowa z 400 osobami: 9,0 ms na tekst przed i po, `leaked_tokens` 4,8 ms przed i po.
- Szczytu pamięci ze spaCy nie mierzono.

Mutanty w `output_sweep`, `leaks`, `_known_parts` i `_json`, testy dziesięciu plików, po 75 s: przed ocalało 31 ze 129 (24%), po
**36 ze 160 (22%)**. To nie jest porównywalne z 16% z [08-jakosc.md](08-jakosc.md), gdzie działał cały zestaw. Regułę A165 zepsułem ręcznie na 10 sposobów:
9 wykryły testy od razu, dziesiąty (pole `pesel` ze złą sumą) po dopisaniu kontrprzykładu; powtórka: 10 z 10.

## 5. Poprzeczka `[odtworzone]`

`docs/audyt/poprzeczka.sh` na `2b764b1`: `ruff check .`, `ruff format --check .`, `mypy polanon` i sześć torów pytest z kodem 0;
**5593 passed, 1 skipped** (brak `tesseract`), pokrycie **98%** (9680 instrukcji, 134 pominięte; po R25 było 9592 i 140).

## 6. Otwarte i niesprawdzone

- **A199 (C, nowe):** `mask_data({"osoba": 2270803624})`: liczba, nie tekst, pod kluczem bez „pesel” zostaje jawna. Ta sama w pliku JSON jest maskowana.
- Świadoma granica: PESEL bez zera po „nr zamówienia”, `=`, `/` lub przed „zł” wychodzi; zapis w grupach („227080 3624”) też, bo liczba z Excela grup nie ma.
- Zdrobnienia działają w jedną stronę: gdy rozmowa zna „Janka”, „Panie Janie” jest dalej zgłaszane.
- Nie uruchomiono: `weryfikacja2 ciezkie`, `niezmienniki losowe`, pozostałych części `bramka` i `wydajnosc`, zbiorów zewnętrznych, FastPDN,
  Pythona 3.11 i 3.13.
- `narzedzia/test-naglowki.py` usunięto: to samo sprawdza `bramka_audytu.py naglowki`, A01 jest naprawione i ma testy, a plik zatrzymywał `ruff check .`.
