# R60 - weryfikacja XI (niezależna): ulepszenia z R55-R59

Stan na 27 grudnia 2026, gałąź `audyt/0.5.2`, Python 3.12.14, `pl_core_news_md`, dane zmyślone, bez sieci. „Przed” to `267a803` (koniec R54), „teraz” `76b4cd8`, `main` to `014bdbc` (= v0.5.2).
Osiem stanów kodu w osobnych katalogach, wszystkie na dzisiejszych skryptach. Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej.

## Wynik

- **Wszystkie ulepszenia R55-R59 działają.** Liczby wykrywania z raportów powtarzają się co do jednej, czasy z dokładnością do szumu.
- **Ślepa próba** (131 tekstów, autor nie widział kodu): same reguły maskują w całości 78 z 207 danych przed R55 i **138 teraz**, ze spaCy 104 i **160**. Na `main` 44 i 72. Nadmiar bez zmian.
- **Ta sama próba pokazała dwie nowe luki wagi B, otwarte:** zwykłe zapisy numerów, np. „klient 88140-227” (A417), i nazwiska pod nagłówkiem `osoba` albo `name` (A418). Obie są też w wydanej 0.5.2.
- **Dwie obietnice w CHANGELOG były nieścisłe i są poprawione:** przyspieszenia (A420) i firmy przy REGON-ie (A419).
- Otwartych A: żadnej znanej. Otwartych B: trzy (A287, A417, A418). Kodu biblioteki ta runda nie zmieniła.

## 1. Ulepszenie, kryterium, wynik

„Warianty” to `benchmarks/weryfikacja11_audytu.py`: 124 nowe próby. Oczekiwania zapisałem przed uruchomieniem, ale po przeczytaniu zmian.

| Ulepszenie | Kryterium odbioru | `main` | Przed | Teraz | Wynik niezależny |
|---|---|---|---|---|---|
| **R55** A364 krótkie teksty | 40 zdań przy 400 osobach | 951 ms | 500 ms | **143 ms** | działa; R55 podała 10,3 -> 1,8 ms na tekst, tu 9,9 -> 1,9 |
| A364 rozmowa | 100 wiadomości, każda z nową osobą | 1015 ms | 635 ms | **290 ms** | działa |
| A365 pamięć | szczyt, tekst 200 KB / 2000 nazwisk | 5,8 / 12,5 MB | 6,1 / 13,3 | **4,5 / 11,9** | działa |
| A366 lista 2000 nazwisk | czas | 968 ms | 853 ms | **742 ms** | działa |
| A363-A366 nic się nie zmienia w wyniku | 12 102 losowe wiadomości, skrót tekstu, mapowania, zakresów i `leaked_tokens` | - | wzór | identyczny skrót po R55 | działa |
| | warianty: mapowanie zmienione w miejscu, 20 rozmów na przemian, 8 wątków, granica 300 znaków, `PYTHONHASHSEED`, bramka po wywołaniu | 9 z 9 | 9 z 9 | **9 z 9** | działa |
| A125 progi | `progi_wydajnosci.py` | - | kod 1, 5 z 11 | **kod 0**, 11 z 11 | działa |
| **R56** A376 nowe zapisy | zbiór `papers`, 98 danych | - | 16 | **98** | działa |
| | `papers_blind`, 172 (dziś test regresji) | - | 92 | **134**, ze spaCy 121 -> 162 | działa |
| | warianty | 28 z 77 | 48 | **75 z 77** | działa; reszta A416 i dawne „Via Appia, 2000 lat” |
| | nadmiar we wszystkich zbiorach | - | wzór | bez zmian | działa |
| R56 firma przy REGON-ie i KRS | ślepa próba z poprawnymi numerami | 0 z 9 nazw | 1 | 1 | **niepełne:** A419 |
| **R57** A387, A388 pomyłki w poleceniach | warianty | 4 z 8 | 4 | **8 z 8** | działa |
| A333 mapowanie na odwrót | warianty | 2 z 4 | 2 | **4 z 4** | działa; wartości nie ma w ostrzeżeniu |
| A389 dokumentacja i przykłady | `dokumentacja_audytu.py`, 5 części; 6 przykładów `_offline` | - | - | 0 różnic; 6 razy kod 0 | działa |
| **R58** A394-A398 kontrole CI | 11 własnych usterek w kopii, inne niż w R58 poza jedną | - | - | złapane **11 z 11**, kontrola czysta | działa |
| A396 zawartość paczek | koło i sdist zbudowane lokalnie, `contents.py` | - | - | zgodne z gitem, rdzeń bez zależności | działa |
| A391 `pytesseract>=0.3.9` | `pyproject.toml` | 0.3 | 0.3 | 0.3.9 | `[z kodu]`: tesseracta tu nie ma |
| **R59** A250, A405-A411 | warianty | 7 z 26 | 6 | **26 z 26** | działa; żaden błąd nie cytuje klucza ani hasła |
| Zgodność nazw i domyślnych z 0.5.2 | `test_api_compatibility.py`, migawka z wydania | - | - | zielone | działa |
| Zgodność zachowania | 2971 testów z wydania 0.5.2 | - | 19 porażek | 21, te same przed R59 i po niej | patrz niżej |

- **Testy z wydania 0.5.2.** Dwie nowe porażki od R54 podmieniają wnętrze, które R55 przebudowała (`test_inflection.py`, `test_pipeline.py`). Pozostałe 19 to świadome zmiany wcześniejszych rund, np. `/health` z polem `language_model`, albo brak tesseracta. Pominąłem pliki, które potrzebują modelu, stąd 2971, a nie 3675 testów z R59.
- **Moje pomyłki.** Pięć wariantów A364 i A365 oczekiwało maskowania samego nazwiska małą literą, które z zasady zostaje. Poprawiłem próby, nie kod. Jeden wariant porównywał zły numer tokenu.
- **A391:** wyniku z R58 na prawdziwym tesserakcie nie powtórzyłem.

## 2. Ślepa próba

`benchmarks/slepa_audytu.py`. Teksty napisał osobny model, który dostał tylko listę rodzajów danych; reguł po pomiarze nie zmieniano. Wyniku R56 (117 ze 172) nie da się powtórzyć, bo reguły dopisano po przeczytaniu braków. Ta próba go zastępuje.

| Dane zamaskowane w całości, z 207 | `main` | Przed | Po R55 | Po R56 | Po R71-R73 i teraz |
|---|---|---|---|---|---|
| same reguły | 44 | 78 | 78 | 113 | **138** (67%) |
| ze spaCy | 72 | 104 | - | - | **160** (77%) |
| naruszone fragmenty z 259, które mają zostać: reguły / spaCy | 3 / 9 | 3 / 9 | 3 / - | 3 / - | 3 / 8 |

| Rodzaj, teraz | Danych | Reguły | Ze spaCy | | Rodzaj, teraz | Danych | Reguły | Ze spaCy |
|---|---|---|---|---|---|---|---|---|
| szkody | 12 | 7 | 8 | | umowy | 15 | 8 | 8 |
| legitymacje, PWZ | 13 | 8 | 9 | | numery klientów | 12 | **5** | **5** |
| prawa jazdy | 15 | 10 | 12 | | firmy | 20 | 10 | 17 |
| księgi wieczyste | 10 | 9 | 9 | | tabele | 43 | 29 | 35 |
| tablice | 14 | 10 | 10 | | obiekty JSON | 19 | 15 | 15 |
| adresy bez numeru | 34 | 27 | 32 | | | | | |

- 131 tekstów jednego autora to mała próba: pokazuje kierunek i luki, a nie skuteczność w produkcji.
- Autor wpisał NIP-y z błędną sumą kontrolną, więc część firm mogła odpaść przez to. Z poprawnymi numerami wynik jest prawie ten sam: 12 z 20.
- Trzy numery KRS i trzy telefony zamieniłem po pomiarze na takie, których nikt nie ma. Wynik się nie zmienił.

## 3. Nowe znaleziska

| ID | Waga | Co | Stan |
|---|---|---|---|
| **A417** | B | jawne, także ze spaCy: „klient 88140-227”, „numer klienta: 7 041 883 26”, „polisy na życie TZ/0044918/B”, „umowę najmu (NAJ/2022/0319)”, „nr zgłoszenia szkody (nasz: ...)”, kolumna „Nr karty”, `{"kunde": {"id": ...}}` | otwarte |
| **A418** | B | imię i nazwisko spoza list pod `osoba`, `Pracownik`, `klient`, `name` w CSV i JSON-ie; pod `nazwisko` maskowane | otwarte |
| A416 | C | drugi numer w „szkody nr X i Y”, tak samo legitymacje i PWZ | otwarte |
| A419 | C | firma przy REGON-ie, KRS albo NIP-ie w środku zdania | opis w CHANGELOG poprawiony, kod bez zmian |
| A420 | C | przyspieszenia w CHANGELOG liczone nie wobec 0.5.2 | poprawione |

Nie naprawiałem A417 i A418 w tej rundzie: każda z tych reguł może dodać zbędne maski, a żaden pomiar tego jeszcze nie sprawdził.

## 4. Wykrywanie w zbiorach

Zamaskowane / nadmiarowe. 19 zbiorów i agent, każdy na pięciu stanach (ze spaCy na czterech).

| Zbiór | Reguły: przed | teraz | Ze spaCy: przed | teraz |
|---|---|---|---|---|
| `core`, 190 | 182 / 0 | 182 / 0 | 189 / 6 | 189 / 6 |
| `documents_blind`, 257 | 215 / 1 | 216 / 1 | 234 / 18 | 235 / 18 |
| `numbers_other`, 256 | 213 / 1 | 214 / 1 | 227 / 23 | 228 / 23 |
| `papers`, 98 | 16 / 0 | **98** / 0 | 27 / 8 | **98** / 8 |
| `papers_blind`, 172 | 92 / 1 | **134** / 1 | 121 / 16 | **162** / 16 |
| `labels`, 52 (R71) | 10 / 0 | **52** / 0 | 14 / 1 | **52** / 1 |
| `objects`, 20 (R72) | 0 / 0 | **20** / 0 | 0 / 0 | **20** / 0 |
| pozostałe 12 | wzór | te same liczby | wzór | te same liczby |
| `run_agent.py` | wzór | identyczny plik | wzór | identyczny plik |

R55 nie zmieniła żadnej liczby, a R57, R58 i R59 żadnego z porównanych plików.

## 5. Skrypty audytu: jawne i nadmiarowe

| Skrypt | `main` | Przed | Teraz |
|---|---|---|---|
| `proby --bez-ner`: jawne / w części / nadmiar | 55 / 8 / 25 | 0 / 1 / 3 | 0 / 1 / 3 |
| `proby` ze spaCy | - | 0 / 1 / 6 | 0 / 1 / 6 |
| `klucze`: jawne w `keys` / `objects` | 16 / 15 | 0 / 15 | 0 / **0** |
| `komorki`, reguły i `--ner` | - | wzór | identyczne |
| `weryfikacja`: jawne | 111 | 2 | 2 |
| `weryfikacja2 lekkie`: jawne, ze 146 | 105 | 2 | 2 |
| `weryfikacja3`: jawne, ze 139 | nie ruszył | 0 | 0 |
| `weryfikacja4`: jawne / błąd, z 251 | 176 / 32 | 7 / 2 | 7 / 2 |
| `weryfikacja5`: jawne / nadmiar, ze 195 | 88 / 3 | 24 / 14 | **13** / 14 |
| `weryfikacja6`: jawne / nadmiar, ze 170 | 118 / 3 | 22 / 3 | 22 / 3 |
| `weryfikacja7`: jawne / nadmiar / błąd, z 273 | 150 / 17 / 10 | 14 / 2 / 4 | 14 / 2 / 4 |
| `weryfikacja8`: jawne / błąd, ze 142 | 60 / 21 | 4 / 3 | 4 / **1** |
| `weryfikacja9`: jawne, ze 114 | 92 | 8 | **1** |
| `weryfikacja10`: jawne / nadmiar / błąd, ze 130 | 93 / 0 / 7 | 80 / 0 / 6 | **3 / 1 / 0** |
| `weryfikacja11` (nowy), ze 124: inne niż ok | 74 | 55 | **2** |
| `niezmienniki proby`, `formy`, `watki` | - | wzór | identyczne |
| `bramka`: 7 części bez `serwer` i `pamiec` | - | wzór | identyczne |
| `dokumenty docx`, `xlsx`, `pdf`, `struktura`, `ocr`, `rag` | - | wzór | identyczne |
| `dokumenty wrogie`, `prywatnosc klucz`, `pseudonimy`, `czas` | - | wzór | identyczne poza czasem i losowością |
| `prywatnosc komunikaty`, `polityka` | - | wzór | inna tylko nazwa błędu: `SingleStringError` (A250) |
| `prywatnosc raport`, `strumien`: 5 części | - | wzór | identyczne |
| `niezmienniki losowe 60` | - | bez wyjątku | bez wyjątku |
| `bramka serwer` | - | nie uruchomiono | 0 błędnych z 1000 żądań, RSS 50 MB, 0 danych w logu |
| `weryfikacja2 ciezkie` (bomby) | - | nie uruchomiono | 7 z 7 ok |
| `dokumenty bomby`, `strumien pamiec`, `niezmienniki wzrost`, `koszt` | - | nie uruchomiono | odmowy, najwyżej +390 MB, wzrost liniowy |

„-” znaczy: nie uruchamiano na `main`. `weryfikacja3` potrzebuje tam pomocnika z dzisiejszych testów; R73 miała na `main` 68 jawnych.

## 6. Czas

Same reguły, najlepszy z 3 procesów na przemian po 3 przebiegi (`main` z 1), bez innego obciążenia. Ze spaCy najlepszy z 2.

| Praca | `main`, ms | Przed | Po R55 | Po R56 | Teraz | Teraz wobec przed | Ze spaCy |
|---|---|---|---|---|---|---|---|
| czat | 8,1 | 7,2 | 6,9 | 7,1 | 7,2 | 0% | -2% |
| e-mail | 34,4 | 26,8 | 25,3 | 26,4 | 26,0 | -3% | +3% |
| umowa | 322 | 249 | 239 | 244 | 246 | -1% | -1% |
| 500 PESEL | 78,0 | 73,7 | 70,4 | 72,8 | 72,9 | -1% | - |
| 500 nazwisk | 230 | 200 | 170 | 173 | 174 | -13% | -5% |
| 2000 nazwisk | 968 | 853 | 731 | 738 | 742 | -13% | - |
| proza bez danych | 270 | 171 | 152 | 154 | 154 | -10% | - |
| tabela CSV, 500 wierszy | 75,9 | 88,9 | 88,3 | 92,0 | 92,1 | +4% | - |
| JSON, 500 klientów | 151 | 112 | 108 | 112 | 150 | **+34%** | - |
| 40 zdań przy 400 osobach | 951 | 500 | 138 | 142 | 143 | **-71%** | -46% |
| rozmowa | 1015 | 635 | 272 | 290 | 290 | **-54%** | -23% |
| `restore`, 10 000 razy | 16,8 | 23,4 | 23,9 | 23,0 | 25,6 | +10% | - |
| `token_for`, 20 000 razy | 3,7 | 4,5 | 4,5 | 4,5 | 5,5 | +22% | - |

- JSON z klientami jest wolniejszy od R72: maskuje 500 numerów, które wychodziły jawnie.
- `restore` i `token_for` to koszt sprawdzeń z R57 i R59: 0,2 i 0,05 µs na wywołanie.
- **`leaked_tokens` przy 400 osobach:** następne teksty 1,9 ms w 0.5.2, 5,0 przed R55, 1,3 teraz. Pierwszy tekst z nowym mapowaniem: 4, 94 i 72 ms. Dziś funkcja znajduje też „Wichrowskiego”, samo „Wichrowski” i login z e-maila, których 0.5.2 nie widziała (A420).

## 7. Dokumentacja i repozytorium

| Sprawdzenie | Wynik |
|---|---|
| `CHANGELOG.md` | R55-R59 mają wpisy w `[Unreleased]`; od `[0.5.2]` w dół bez zmian względem `main` |
| Wersja | `0.5.2`; zbudowane koło nazywa się `polanon-0.5.2` |
| Koło w pustym środowisku, Python 3.11 i 3.13 | `.github/smoke.py` kod 0, polecenie `polanon` działa |
| `main`, `origin/main`, `v0.5.2` | ten sam commit `014bdbc`; nowych tagów nie ma |
| `polanon-audyt.{bundle,diff,patch}` w drzewie | brak, są w `/tmp` |

## 8. Poprzeczka

`PO_KOLEI=1 bash docs/audyt/poprzeczka.sh .venv312 KATALOG`, tory jeden po drugim: **kod 0** `[policzone]`, ok. 9 minut.

| Krok | Wynik |
|---|---|
| 12 haków pre-commit, `ruff check .`, `ruff format --check .`, `mypy polanon` | kod 0 |
| `pytest`, 6 torów po kolei | **8653 zaliczone**, 0 porażek, 1 pominięty (brak `tesseract`) |
| Pokrycie | **99%** (12 004 instrukcje, 117 niepokrytych), jak w R59 |

Skrypt uruchamia cały `pytest` z pokryciem w torach, więc osobnego, jednotorowego przebiegu nie było. Później zmieniły się tylko pliki w `docs/audyt`.

## 9. Czego nie sprawdziłem

- CI na GitHubie, Windows, obrazu Dockera, prawdziwego tesseracta, FastPDN, dostawców, zbiorów zewnętrznych, pełnego zestawu testów na 3.11 i 3.13.
- Najstarszych pakietów z zadania `oldest` i 58 usterek z R59: wyniki przyjmuję za raportami.
- Części `bramka pamiec` i `niezmienniki pamiec`, a z `wydajnosc_audytu.py` wszystkiego poza korpusami i rozmowami. Jego korpusy mierzy własny skrypt tej rundy i `progi_wydajnosci.py`.
