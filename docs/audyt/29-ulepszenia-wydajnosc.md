# R29 - ulepszenia: wydajność i pamięć

Gałąź `audyt/0.5.2`, Python 3.12.14, spaCy 3.8.21, `pl_core_news_md`, Ryzen 5 4500U. „Przed” to `e4f334f`, „po” to `1c05903`.
Dane zmyślone, bez sieci. Pomiary czasu szły pojedynczo, przed i po na tej samej maszynie. Wszystkie liczby `[odtworzone]`, o ile nie zaznaczono inaczej.

Powtórzenie: `.venv312/bin/python benchmarks/ulepszenia_audytu.py CZĘŚĆ [--kod KATALOG]`, dalej `ulepszenia CZĘŚĆ`; stan sprzed zmian daje
`git archive e4f334f | tar x -C KATALOG`. Testy: `tests/test_performance_r29.py` (12), liczą pracę, nie sekundy, więc nie zależą od maszyny.

## 1. Wynik

| Pozycja | Kryterium odbioru | Przed | Po |
|---|---|---|---|
| A168 słownik spaCy | słowa 1500 tekstów, które zostają w `vocab.strings` (`ulepszenia slownik`) | 59 892 z 59 892 | **0** |
| A168 | przyrost RSS w tym samym przebiegu | +39 MB | +21 MB |
| A122 pamięć | szczyt RSS przy tekście 200 KB (`wydajnosc kawalek`) | 653 MB | **411 MB** |
| A123 ostatnia kontrola | 50 KB, 200 osób, jedno nazwisko jawne (`wydajnosc rozmowa`) | 3,39 s | **0,09 s** |
| A159 tabele | strażnicy regułowi, 3000 wierszy (`ulepszenia tabele`) | 551-1057 ms | **384-808 ms** |
| A124 reguły firm | dwie reguły ORG na umowie 50 KB | 34 ms | 1,4 ms |
| A154 ustępy nie po kolei | kawałki numerów w 66 podziałach, odwrotnie / potasowane (`ulepszenia ustepy`) | 88 / 71 | **0 / 1** |

### Czego nie pogorszono

| Pomiar | Przed | Po |
|---|---|---|
| `run.py` | 177 ze 190 | identyczny plik wyniku |
| `run.py --ner` | 188 ze 190, 6 nadmiarowych | identyczny plik wyniku |
| `run_agent.py`, `run_agent.py --ner` | 2 wycieki z 284 (ze spaCy) | identyczne pliki wyniku |
| pokrycie testami | 98% | 98% |
| maski w ustępach z samych liczb, po kolei | 303 na 3814 ustępów | 313 (koszt A154) |

Mutantów z R08 nie uruchomiono ponownie.

### Czas maskowania korpusów z R09

| Korpus | Reguły: przed | po | zmiana | Ze spaCy: przed | po | zmiana |
|---|---|---|---|---|---|---|
| czat | 11 ms | 10 ms | -9% | 30 ms | 31 ms | +3% |
| email | 41 ms | 38 ms | -7% | 105 ms | 106 ms | +1% |
| umowa | 403 ms | 369 ms | -8% | 1025 ms | 1028 ms | +0% |
| cv+zalacznik | 1602 ms | 1455 ms | -9% | 4182 ms | 4171 ms | -0% |
| 500 PESEL | 92 ms | 88 ms | -4% | 290 ms | 311 ms | +7% |
| 500 nazwisk | 236 ms | 226 ms | -4% | 501 ms | 464 ms | -7% |
| 2000 nazwisk | 978 ms | 967 ms | -1% | 2207 ms | 2037 ms | -8% |
| proza bez danych | 330 ms | 299 ms | -9% | 878 ms | 854 ms | -3% |

**Jedno pogorszenie:** 500 krótkich wierszy z PESEL-em ze spaCy trwa ok. 7% dłużej (290 -> 311 ms). Przyczyna
`[z kodu]`, nie zmierzona osobno: pomiar czyta ten sam tekst trzy razy, a przed zmianą tokenizer pamiętał numery z poprzedniego przebiegu (A219). Zostawiam to świadomie: w zamian
numery i nazwiska nie zostają w pamięci procesu. Wątki: 60 tekstów w 1 wątku 4,63-4,76 -> 4,66-4,75 s, w 4 wątkach 4,84-4,88 -> 4,91-5,07 s.

## 2. A168 - spaCy pamięta każde słowo

- **Hipoteza:** `nlp.memory_zone()` ze spaCy 3.8 zwalnia słowa po bloku, a wyniki strażnika są już zwykłymi liczbami i flagami.
- **Zmiana:** model i filtr ML czytają w `NerGuard.words_forgotten_after`. Filtr też musi, bo samo pytanie o wektor zapisuje słowo w słowniku.
- **Pierwsza wersja była zła i została cofnięta:** blokada „jeden wątek naraz” dawała 9,7 -> 19 s przy 4 wątkach. Teraz wątki dzielą jedną
  strefę, którą zamyka ostatni; po 64 wejściach nowe czekają na zamknięcie, żeby strefa nie trwała wiecznie.
- **Koszt i jego odrobienie:** w strefie tokenizer spaCy nie zapamiętuje pociętych słów (12 -> 314 ms na 60 tekstów po 3 KB). Odrabiają to
  wektory filtra ML liczone przez numpy (403 -> 262 ms), reguły firm i 2000 najczęstszych słów modelu wczytanych na starcie (ok. 40 ms raz).
  Lista pochodzi z modelu, więc nic nie mówi o tekstach.
- **Granice:** spaCy starsze niż 3.8 dalej pamięta słowa. Zwolniona pamięć nie jest zerowana. Opisane w `docs/THREAT_MODEL.md`.

## 3. A122 - mniejszy kawałek dla modelu

`CHUNK_CHARS` 100 000 -> 25 000. Obawa z R09 dotyczyła wykrywania na granicach kawałków, więc sprawdziłem 8 dokumentów po 110 KB z próbek
benchmarku (połowa w jednym wierszu), 12 066 wartości wzorca:

| Kawałek | Zakresy zniknęły | Doszły | Nowe jawne wartości |
|---|---|---|---|
| 25 000 | 0 | 0 | 0 |
| 10 000 | 0 | 8 (zbędne „Wypisana”) | 0 |

10 000 oszczędza jeszcze ok. 50 MB, ale zmienia wynik, więc zostało 25 000. README podaje teraz ok. 420 MB na proces przy długim tekście.

## 4. A123 - jedno przejście

Wszystkich wartości szuka jedno przejście, a dopiero miejsca trafień są sprawdzane osobno dla każdego tokenu, tymi samymi regułami.
Porównanie z kodem sprzed zmiany: 6000 losowych tekstów i mapowań, 5806 zgłoszonych tokenów, ten sam skrót wyniku.

## 5. A159 i A124 - tabele i reguły firm

Profil: `key_words` rozkładał każdą komórkę przez NFKD, `kind_of` sprawdzał ją 11 wzorcami, a powtarzające się komórki były czytane co wiersz.
Teraz polskie litery zmienia tabela znaków, jeden wzorzec odsiewa zwykłe wartości, a odpowiedzi są pamiętane w obrębie jednego tekstu.
Skróty zakresów są te same na 7 tekstach, tak jak 300 tys. losowych nazw pól i 120 tys. losowych tabel.

| Tekst, sami strażnicy regułowi | Przed | Po | Zmiana |
|---|---|---|---|
| CSV ze średnikiem | 556 ms | 385 ms | -31% |
| CSV z przecinkiem | 551 ms | 384 ms | -30% |
| CSV z osobami | 1057 ms | 808 ms | -24% |
| Markdown | 956 ms | 676 ms | -29% |
| tabulatory bez nagłówka | 931 ms | 778 ms | -16% |
| umowa | 336 ms | 283 ms | -16% |
| proza bez danych | 320 ms | 264 ms | -18% |

Wzrost z R18 jest zmniejszony, nie usunięty: tabele nadal czyta osobno trzech strażników (A220).

## 6. A154 - ustępy w innej kolejności

- **Zmiana:** wśród ustępów ciętych na równą długość końcówki i początki z cyfr są dobierane w pary, jeśli razem tworzą numer, który reguły
  rozpoznają.
- **Dwie próby odrzucone:** pierwsza wersja dawała 610 zamiast 217 masek w tekście z samych liczb. Dlatego kolejność, w której cyfry stykają
  się z cyframi, uznaję za dobrą, a telefonów nie sklejam (brak sumy kontrolnej).
- **Czas:** bez istotnej zmiany (100 KB w 100 ustępach: 3,29 i 3,34 s, mierzone równolegle z testami). Zapowiadanego spadku kosztu nie ma.

## 7. Co zostaje

- A218 telefon i nazwisko przecięte w ustępach nie po kolei; A219 tokenizer w strefie pamięci; A220 tabele czytane kilka razy.
- A221 arbiter: zmieniony tak samo, ale FastPDN nie jest wyeksportowany, więc sprawdziły go tylko testy na atrapach.
- Nie sprawdzono: spaCy 3.7, `--workers` pod obciążeniem, Pythona 3.11 i 3.13, zbiorów zewnętrznych.

## 8. Poprzeczka

`bash docs/audyt/poprzeczka.sh`: 5946 testów przeszło, 1 pominięty (brak `tesseract`), pokrycie 98%, `ruff check`, `ruff format` i `mypy` bez uwag.
