# R27 - naprawy partii N: bramka, plik klucza, formuły, pole „Miasto” i token osoby

Gałąź `audyt/0.5.2`, Python 3.12, `pl_core_news_md`. „Przed” to `00f540b`, „po” to `3b311ae`, „stary kod” to `main` (`014bdbc`);
„przed” i „stary kod” w osobnych worktree. Dane zmyślone, bez sieci.

## 1. Co zrobiono

| Znalezisko | Commit | Przyczyna i zmiana |
|---|---|---|
| A189 klucz operatora | `36f90de` | klucz był szukany tylko w błędach. Teraz znika z każdej odpowiedzi, z jej nagłówków i ze strumienia, także zapisany jak w adresie (`%2F`, `%252F`) |
| A191 hasła | `053670f`, `7b50324` | popularne słowa, rzędy klawiszy i lata nie liczą się do siły hasła; ostrzeżenie, gdy zostaje mniej niż 5 znaków |
| A190 formuły | `e170c63` | kawałki łączone przez `&`, `CONCATENATE`, `CONCAT` i `TEXTJOIN` są czytane jak jeden tekst; token staje w pierwszym, reszta jest pusta |
| A158 miasto | `c6468c6` | „Miasto Radom” bez dwukropka to pole, gdy stoi samo w wierszu i miasto jest na liście albo gdy obok jest inne pole osoby |
| A162 drugi token | `8ea4e77`, `ca2f8b6`, `dbc614d`, `e9ddb77` | „ANNĄ NOWAK” i „Anna Nowak” liczyły się przy samym „Nowak” jako dwie osoby. Teraz to jedna, a jej najstarszy token wyznacza numer |
| A166 trzy kolumny PDF | - | **odrzucone**, uzasadnienie niżej |
| A167 nazwa czcionki | - | **odrzucone**, uzasadnienie niżej |

Decyzje, które warto znać:

- **Klucz krótszy niż 16 znaków lub bez cyfry znika nadal tylko z błędów.** Serwery lokalne przyjmują „ollama” albo „sk-no-key-required”,
  a takie słowo może być częścią zwykłej odpowiedzi.
- **Klucz znika przed odtworzeniem wartości**, więc tekst, który klient sam wysłał, wraca do niego bez zmian.
- **Dodatkowy błąd:** w `C:\sk-...` znikała połowa ukośnika i odpowiedź przestawała być poprawnym JSON-em. Naprawione w `36f90de`.
- **„Miasto Radom” obok NIP-u, urzędu, prezydenta lub „reprezentowane” to urząd** i zostaje; tak samo „Miasto Kobiet”.
- **Kawałki nie są łączone tam, gdzie połączenie ukryłoby wartość**: „Jan Kowalski” i numer tuż obok, dwa pełne numery obok siebie.

Odrzucone `[odtworzone]`:

- **A166.** Trzy kolumny prozy mają w PDF ten sam układ co tabela `Imię | Nazwisko | PESEL`, a tabela jest dziś maskowana w całości, bo jej wiersze
  czyta się w poprzek. Czytana w dół rozdzieliłaby imię od nazwiska i numer od etykiety. Między stronami stoją stopka i nagłówek.
- **A167.** Czcionki noszą nazwiska („Adobe Garamond”), a zamaskowana nazwa zmienia wygląd całej kopii. Word nie trzyma tam tekstu.
  PESEL i e-mail w nazwie czcionki są maskowane.

Oba uzasadnienia są też w `THREAT_MODEL.md`. Granicę obrony zmienia tam tylko A189 i A190.

## 2. Testy dowodowe `[odtworzone]`

| Testy, `-k a...` | Stary kod | Przed (R26) | Po |
|---|---|---|---|
| `test_gateway_hardening.py` (A189) | **20 failed, 1 passed** | 19 failed, 2 passed | **21 passed** |
| `test_docs_joined_texts.py` (A190) | **20 failed, 12 passed** | 20 failed, 12 passed | **32 passed** |
| `test_keyfile.py` (A191) | **22 failed** | 14 failed, 8 passed | **22 passed** |
| `test_recognizers_pl.py` (A158) | **7 failed, 12 passed** | 7 failed, 12 passed | **19 passed** |
| `test_pipeline.py` (A162) | **4 failed, 2 passed** | 4 failed, 2 passed | **6 passed** |

Zielone na starym kodzie to kontrprzykłady. Część czerwonych pada, bo brakuje samej funkcji: `password_weakness` nie ma na `main`
(wszystkie 22), a `joined_texts` ani tam, ani w R26 (10 z 20). O zachowaniu mówią więc kolumna R26 i pozostałe 10.

## 3. Wykrywanie `[odtworzone]`

| Pomiar | Przed | Po |
|---|---|---|
| `run.py --ner` | 188 ze 190, 6 nadmiarowych | wyjście identyczne |
| `run.py`, `run_agent.py`, `run_agent.py --ner` | - | wyjście identyczne |
| `proby macierze` ze spaCy, nieukryte | 1 ze 120 | **0** ze 120 |
| `proby macierze`, same reguły, nieukryte | 3 ze 120 | **2** ze 120 (zostaje „miasto Radom” w zdaniu) |
| `weryfikacja3`: inny wynik niż ok | 3 ze 139 | **0** ze 139 |
| `weryfikacja`, `weryfikacja2 lekkie`, `bramka ksztalty`, `niezmienniki proby` | - | te same oceny |
| `niezmienniki losowe 1/2/3`, inna maska za drugim razem (A162) | 3 / 1 / 9 | **0 / 0 / 0** |
| to samo, wynik zależny od kolejności kluczy (A38) | 1 / 1 / 1 | **0 / 0 / 0** |

- Każde ziarno to ok. 7-8 tys. tekstów, pomiar „po” na `3b311ae`. Osobny, szybszy przebieg po poprawce `8ea4e77`: 0 różnic A162 w 41 840 tekstach.
- **Po drodze był regres:** `8ea4e77` sam podnosił A38 z 1 do 10-14 na ziarno, bo najstarszy token brał z kolejności słownika.
  Wykrył to ten pomiar, a `ca2f8b6` naprawia; ma własny test.
- Ze spaCy „Miasto Radom ogłosiło przetarg” ma Radom maskowany przez model, przed i po. Reguła tego nie zmienia.
- Hasła: 0 ostrzeżeń na 60 000 losowych haseł z 12-16 liter i cyfr oraz na 5000 zdań z czterech słów.
  Z losowych liczb 16-cyfrowych ostrzeżenie dostaje 10 z 20 000 (przed: 1).

## 4. Czas, pamięć, mutanty `[odtworzone]`

R09 to liczby z [09-wydajnosc.md](09-wydajnosc.md). Reguły: najlepszy z 7, niższy z dwóch przebiegów. SpaCy: mediana z 3.

| Tekst | Reguły R09 | przed | po | Pamięć przed | po | spaCy R09 | przed | po |
|---|---|---|---|---|---|---|---|---|
| e-mail, 5 KB | 38 ms | 39 ms | 39 ms | 0,19 MB | 0,19 MB | 97 ms | 106 ms | 104 ms |
| umowa, 50 KB | 363 ms | 380 ms | 381 ms | 1,72 MB | 1,72 MB | 982 ms | 1027 ms | 1015 ms |
| 500 PESEL-i | 88 ms | 91 ms | 91 ms | 2,10 MB | 2,11 MB | 281 ms | 291 ms | 289 ms |
| 2000 nazwisk | 1,12 s | 0,97 s | 0,97 s | 14,3 MB | 14,3 MB | 2,19 s | 2,26 s | 2,23 s |
| proza bez danych | 322 ms | 306 ms | 328 ms | 1,46 MB | 1,46 MB | 817 ms | 854 ms | 850 ms |

- Proza: pojedyncze przebiegi to 306 i 327 ms przed, 331 i 328 ms po, więc rozrzut jest tak duży jak różnica.
- **Krótki tekst w rozmowie z 400 osobami: 9,0 -> 9,2 ms (2-3%)**, w trzech parach przebiegów. To sortowanie mapowania po numerze tokenu.
- Szukanie klucza w odpowiedzi: 41 ms na 9,3 MB liczb z `/embeddings`, 0,7 µs na wiersz strumienia. Nowe wzorce rosną liniowo.
- Tabelę zmierzono na `b8b7d87`, a rozmowę i e-mail powtórzono na kodzie z `e9ddb77`, który zmienia tylko odczyt numeru tokenu.

Mutanty tylko w liniach zmienionych w tej rundzie, testy danego modułu: najpierw przeżyło 25 ze 101, po dopisaniu testów **10 z 97 (10%)**.
Dwa z tych dziesięciu zamyka `3b311ae`. Reszta w większości nie zmienia wyniku, np. `len(part) > 1` na `>= 1`. To nie jest porównywalne
z 16% z [08-jakosc.md](08-jakosc.md), gdzie losowano z całej biblioteki.

## 5. Poprzeczka `[odtworzone]`

`docs/audyt/poprzeczka.sh` na `3b311ae`: `ruff check .`, `ruff format --check .`, `mypy polanon` i sześć torów pytest z kodem 0;
**5693 passed, 1 skipped** (brak `tesseract`), pokrycie **98%** (9760 instrukcji, 133 pominięte; po R26 było 9680 i 134).
Commit `ca2f8b6` sam w sobie nie przechodzi `mypy` (jeden błąd typu); poprawia go następny, `dbc614d`.

## 6. Otwarte i niesprawdzone

- **A200 (C, nowe):** samo „Miasto Karlino”, miasto spoza listy i bez pola obok, zostaje jawne.
- **A201 (C, nowe):** wartość sklejana w formule na granicy litery (`"ABC"&"412345"`, `"Kowal"&"ski"`) zostaje w kodzie.
- **A38 zamknięte w części:** kolejność kluczy nie zmienia już wyniku, ale nazwisko z twardą spacją dalej dostaje drugi token.
- Świadoma granica A189: część klucza oraz klucz rozłożony na kilka zdarzeń strumienia nie są znajdowane.
- Kopii z tokenem w formule nie otwarto w prawdziwym Excelu.
- Nie uruchomiono: `weryfikacja2 ciezkie`, pozostałych części `bramka` i `wydajnosc`, zbiorów zewnętrznych, FastPDN, Pythona 3.11 i 3.13.
