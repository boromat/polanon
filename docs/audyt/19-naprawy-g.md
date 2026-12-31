# R19 - naprawy partii G: tura, strumień, przecieki i rdzeń

Gałąź `audyt/0.5.2`, Python 3.12, `pl_core_news_md`. „Przed” to `203fe19`, „po” to `5220d83`, „stary kod” to `main`
(`014bdbc`) w osobnym worktree z nowym plikiem testów skopiowanym obok. Dane zmyślone, bez sieci.
`niezmienniki` i `strumien` oznaczają `.venv312/bin/python benchmarks/niezmienniki_audytu.py` i `.../strumien_audytu.py`.

## 1. Co zrobiono

Testy są w `tests/test_turn_and_answers.py`; nazwa każdego zaczyna się od numeru znaleziska (`test_a29_...`).

| Znalezisko | Commit | Dowód: przed -> po | Czerwone na `main` |
|---|---|---|---|
| A29 forma nazwiska jawna obok maski | `2211564` | `niezmienniki formy`: 47 -> 0 z 396, z `--ner` 5 -> 0 | 5 |
| A62 ostatnia kontrola nie zna nazwiska | `2211564` | `strumien przecieki`: przepuszczone 4 -> 0 z 4 | 6 |
| A65 pętla narzędzi z README | `3f1f458` | `strumien tura`: nazwisko jawne -> token | 2 |
| A35 nietypowy JSON | `3f1f458` | urwane emoji, `1e999`, 3000 poziomów: wyjątek lub zmiana -> wysłane albo odmowa | 12 |
| A66 JSON po odtworzeniu | `3f1f458` | `strumien tura`: niepoprawny -> poprawny, też w głąb i w strumieniu | 3 |
| A64 fałszywe alarmy `sweep` | `b034e14` | `strumien kontrola`: 11 -> 0 z 15; 9 zmyślonych danych dalej zgłoszone | 12 |
| A60 przekręcony token | `b034e14`, `3f1f458` | `strumien tokeny`: milczenie -> zgłoszone wszystkie poza `<OSOBA_>` | 20 |
| A70 numer w zgłoszonym tokenie | `b034e14` | `<PESEL_02070803628>` -> `<PESEL_…>` | 1 |
| A33 wątki na jednej turze | `3f1f458` | `niezmienniki proby`: cudze nazwisko 15 -> 0 z 48 | 1 |
| A39 `Aa-Aa-...` | `abd4940` | 16 KB: 2,28 -> 0,13 s, liniowo | 2 |
| A68 `content: []`, `default` | `3f1f458` | `strumien tura`: pusta wiadomość i `TypeError` -> brak | 4 |
| A69 długi dopisek w strumieniu | `b034e14` | `strumien podzialy`: 853 -> 0 różnic | 3 |
| A34 wcześnie wzięty odtwarzacz | `b034e14` | `niezmienniki proby`: token zostaje -> wraca | 1 |
| A154 krótkie ustępy | `5220d83` | `weryfikacja2 A83`: 5 -> 0 kawałków; inna kolejność dalej 18 | 2 |
| A04 pamięć po `forget()` | `b034e14` | bufor form po `forget()`: 1 -> 0 | 1 |
| A160 pole bloku a dopisek o tokenach | `3f1f458` | bramka odmawiała, bo pole wracało niezamaskowane -> wysłane z maską | 1 |
| A32, A67 | `5220d83`, `3f1f458` | dokumentacja obiecywała więcej, niż robi kod | - |

A29 i A62 miały jedną przyczynę: maskowanie, ostatnia kontrola i `mask_known_values` miały trzy różne pojęcia „znanej
wartości”. Teraz wszystkie trzy korzystają z `known_values_in` w `pipeline.py`.

## 2. Testy dowodowe `[odtworzone]`

Ten sam plik, 104 przypadki: na `main` **76 failed, 28 passed**, na nowym kodzie **104 passed**. Zielone na `main` to
kontrprzykłady (teksty, które mają zostać bez zmian) i A67, które poprawia dokumentację.

Zmieniły się dwa stare testy w `test_stream_restore.py`: opisywały granicę 21 znaków dopisku, którą A69 przesunęło do 64.

`docs/audyt/poprzeczka.sh` na czystym worktree `5220d83`: ruff, format i mypy kod 0; testy 182 + 886 + 859 + 2797 + 17 + 2
zielone, 1 pominięty (brak tesseracta); pokrycie 98%. Cztery wcześniejsze commity sprawdzone osobno: ruff, format,
mypy i dziesięć plików testów tych modułów.

## 3. Odtwarzanie bez nowego wycieku `[odtworzone]`

- `strumien podzialy`: wszystkie podziały odpowiedzi, także po bajtach, i 11 264 wyczerpujące układy krótkich
  odpowiedzi: 0 różnic między strumieniem a całością, 0 w wariancie z ucieczką JSON.
- Przekręcony token jest zgłaszany, nie odtwarzany. `<pesel_1>` może być znacznikiem XML, a wstawienie tam danych byłoby
  wyciekiem.
- Szersza ostatnia kontrola nie może odmawiać dobrych żądań: na ok. 8400 losowych tekstach po zamaskowaniu 0 alarmów
  (pierwsza wersja miała 18, stąd `Haystack.without`).

## 4. Pomiary `[odtworzone]`

| Pomiar | Przed | Po |
|---|---|---|
| `run.py --ner` | 188 z 190, 6 nadmiarowych | bez zmian, wyjście identyczne |
| `run_agent.py --ner` | 2 z 284 jawne, 6 na darmo | bez zmian, wyjście identyczne |
| `proby_audytu.py`, `bramka_audytu.py`, `weryfikacja_audytu.py` | - | te same wyniki |
| `weryfikacja2_audytu.py`: wyniki inne niż ok | 40 z 153 | 39 z 153, żaden gorszy |
| `losowe 1/2/3`: znana wartość jawnie (A29) | 0 / 0 / 1 | 0 / 0 / 0 |
| `losowe 1/2/3`: ten sam tekst drugi raz, inna maska | 6 / 3 / 10 | 2 / 2 / 10 (A162) |
| `losowe 1/2/3`: kolejność kluczy (A38) | 3 / 2 / 1 | 3 / 1 / 1 |

`losowe` działa przez stały czas, więc liczba tekstów różni się między przebiegami (9016 / 9059 / 9247 przed, 8013 / 7056 / 8465 po); to porównanie częstości, a
nie tych samych tekstów.

Koszt: proza przy 500, 1000 i 2000 znanych osób 1,23 / 1,82 / 3,02 -> 0,88 / 1,14 / 1,79 s. Lista 2000 osób
6,95 -> 7,10 s (A30 otwarte). Rozmowa 120 wiadomości i 200 osób: `mask_messages` 1,53 -> 1,49 s, ale
`leaked_tokens` 0,14 -> 0,27 s, bo szuka też form nazwisk.

## 5. Świadome granice

- Tego, co wyszło w poprzednim żądaniu, nie da się cofnąć: jeśli dopiero późniejszy wynik zdradza, że słowo jest
  nazwiskiem, wcześniejsze żądanie poszło z nim jawnie. README każe maskować całą historię przed każdym żądaniem.
- Tura ma teraz blokadę, ale `anonymize` z tym samym mapowaniem w kilku wątkach nadal nie. README i docstring
  `Anonymizer` mówią, że wywołania jednej rozmowy idą po kolei.
- `sweep` nie wie, że model podał prawdziwą wartość bez tokenu (druga połowa A70): wartość jest w rozmowie, więc jest
  znana. Do tego służy `leaked_tokens`; README to rozróżnia.
- `mappings[i]` z tokenami stałymi oddaje jedną pisownię na osobę i ustęp (A32). Opisane, nie zmienione.
- JSON głębszy, niż Python umie przeczytać, jest odrzucany, nie maskowany jak tekst.

## 6. Otwarte

Nowe: A161 (JSON jako treść odpowiedzi przez bramkę) i A162 (inny token przy powtórnym maskowaniu). Częściowo domknięte:
A154, zostają ustępy podane w innej kolejności niż w dokumencie.
Nie sprawdzano: `strumien kontrola --ner` po zmianie, `run_external.py`, modelu FastPDN, Pythona 3.11 i 3.13.
