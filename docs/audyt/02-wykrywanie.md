# R02 - wykrywanie: przecieki i nadmiarowe maskowanie (polanon 0.5.2)

Stan: gałąź `audyt/0.5.2`, kod biblioteki identyczny z `v0.5.2`. Python 3.12, `pl_core_news_md` 3.8.0.
Etykiety jak w [01-mapa.md](01-mapa.md); znaleziska A09-A28 w [ZNALEZISKA.md](ZNALEZISKA.md).

Harness: `.venv312/bin/python benchmarks/proby_audytu.py` (bez sieci, ok. 10 s; `--bez-ner` to same
reguły). „Domyślnie” znaczy dalej: `Anonymizer(default_guards(with_ner=True))`. Wszystkie dane są zmyślone.

## 1. Najważniejsze

1. **Etykieta działa w prozie, a zawodzi w danych.** Klucz JSON, `klucz=wartość`, komórka CSV i tabeli
   najczęściej nie liczą się jako etykieta. Z rekordu o 10 polach, który agent dostaje z narzędzia,
   7 wychodzi jawnie: nazwisko, hasło, ulica, KRS, rejestracja, dowód i PESEL (dwa ostatnie z błędną cyfrą).
2. **W turze i bramce poprawka samych wyrażeń nie wystarczy.** `turn.py:451` maskuje każdą wartość JSON
   osobno, bez klucza. Mechanizm „klucz jako etykieta” już istnieje (`turn.py:477`), ale zna tylko datę urodzenia.
3. **Zwykła polska proza też przecieka** przy dacie urodzenia („urodzonego 12.03.1985”), dowodzie
   („serii ABC nr 123456”) i adresie („Adres zamieszkania: Lipowa 5”).

Benchmarki repozytorium tego nie widzą: każda próbna poprawka z części 7 zostawiała `run.py --ner` bez zmian.

## 2. Punkt odniesienia `[odtworzone]`

| Pomiar | Domyślnie | Same reguły |
|---|---|---|
| `run.py`: 13 dokumentów, 190 wystąpień | 188 zamaskowanych (99%), 2 pominięte (`LOCATION`), 6 nadmiarowych | 177 (93%), 13 pominiętych, 0 nadmiarowych |
| `run_agent.py`: wyciekło z 284 | 2 (`sopotu`; nazwisko cyrylicą) | 28 |
| `run_agent.py`: tokeny na darmo z 284 | 6 (Echo Kuchnia, Poland, Frau, Ausstellung, Laden, Дякую) | 0 |
| `run_agent.py --ner`: odtwarzanie | 46 z 47 dokładnie, 1 „jak zapisano”, 0 błędnie; strumień 42 z 42 | - |

Poprzeczka: ruff, format, mypy czysto; `pytest` 3903 przeszły, 1 pominięty (brak `tesseract`); pokrycie 98%.

## 3. Wynik harnessu `[odtworzone]`

Próby dobrano tak, żeby szukać dziur, więc odsetki **nie są** skutecznością biblioteki na typowym tekście.

| Część | Domyślnie | Same reguły |
|---|---|---|
| Próby pojedyncze: przeciek / część / nadmiar / dobrze | 48 / 10 / 29 / 29 | 55 / 8 / 25 / 28 |
| Numer z poprawną sumą, 7 rodzajów x 13 separatorów: nieukryte | 52 z 91 | 52 z 91 |
| 12 etykiet x 10 zapisów: nieukryte | 73 z 120 | 79 z 120 |
| 11 rodzajów wartości x 13 otoczeń: nieukryte | 9 z 143 | 9 z 143 |
| Nazwisko samo w dalszym zdaniu, po pełnym: jawne | 8 z 144 | 52 z 144 |
| Imię i nazwisko w zdaniu wersalikami: nazwisko jawne | 81 z 144 | 101 z 144 |
| Rekord JSON, 10 pól: jawne wprost / w turze | 8 / 7 | 8 / 8 |
| Teksty źle odtworzone | 0 | 0 |

Każda konfiguracja ma też jedną próbę graniczną: nazwisko małą literą, opisane w `docs/THREAT_MODEL.md`.

Nazwisko obok imienia, ile z 24 wyszło jawnie:

| Zapis | Domyślnie | Same reguły |
|---|---:|---:|
| zdanie | 0 | 0 |
| nazwisko pierwsze | 4 | 16 |
| „Nazwisko, Imię” | 6 | 23 |
| JSON, klucze polskie | 18 | 23 |
| JSON, klucze angielskie | 23 (także Kowalski, Nowak) | 23 |
| CSV ze średnikiem | 16 | 16 |
| tabela Markdown | 6 | 16 |
| formularz „Imię: / Nazwisko:” | 9 | 23 |
| przypisania w kodzie | 23 | 23 |
| samo pole „Nazwisko:” | 10 | 23 |

`mode="paranoid"` i `ml_filter=False` prawie nie pomagają: JSON nadal 18 i 23, CSV 16. Model na takim
tekście zwykle nic nie zwraca (JSON angielski i CSV: 24 z 24), więc filtr nie ma czego przepuścić.

## 4. Przecieki: tabela przypadków

Ścieżki względem `polanon/`; `rec` = `guards/recognizers_pl.py`, `sec` = `guards/secrets.py`,
`nam` = `guards/names_pl.py`. Wyniki domyślne, `[odtworzone]`. Przyczyny z dopiskiem „kf” potwierdza
kontrfaktyk z części 7, pozostałe są `[z kodu]`.

| ID | Wejście | Oczekiwane | Faktyczne | Przyczyna | Waga |
|---|---|---|---|---|---|
| A09 | `"password": "Zima2026!"`, `{'haslo': '...'}`, `"api_key": "..."`, JSON w JSON-ie (`\"password\"`) | SEKRET | jawne, 5 z 5 | sec:86: po nazwie nie ma miejsca na cudzysłów zamykający (kf); w turze też turn.py:451 | A |
| A10 | „urodzonego / urodzoną / urodzonym 12.03.1985”, „Urodziła się 12 marca 1985” | DATA_URODZENIA | jawne | rec:472: brak przypadków zależnych i formy „urodził(a) się” (kf) | A |
| A10 | „Data i miejsce urodzenia: ...”, „urodzony w Radomiu ...”, „ur. dn. ...”, „data urodzenia pacjenta: ...”, komórka tabeli i CSV | DATA_URODZENIA | jawne | rec:472: data musi stać tuż za etykietą | A |
| A10 | `12.03.85`, `12 III 1985`, `1985/03/12`, `12 MARCA 1985` po „data urodzenia:” | DATA_URODZENIA | jawne | rec:463: brak tych zapisów daty | A |
| A11 | „dowodem osobistym serii ABC nr 123456”, „seria ABC, numer 123456” | DOWÓD | jawne | rec:849: między serią a numerem najwyżej jedna spacja (kf) | A |
| A11 | „o numerze ABC 123456”, „nr ABC-123456”, „dow. os. ABC123456”, „paszport EH-1234567” | DOWÓD, PASZPORT | jawne | rec:509 (etykieta), rec:849-850 (myślnik) | A |
| A12 | `"krs": "0000123456"`, `"nr_rej": "WX12345"`, `"street": "Lipowa 5"`, `"city": "Radom"`; te same po `=`, `;`, w tabeli | KRS, REJESTRACJA, ADRES, MIEJSCE | jawne (miasto zależnie od zapisu) | rec:524, 545, 335, 360: etykieta kończy się na `:` lub spacji (kf); w turze turn.py:477 | A |
| A12 | PESEL, NIP, rachunek, karta, dowód z błędną cyfrą w JSON, `k=w`, CSV, tabeli albo „PESEL klienta:” | numer | jawne, choć po „PESEL:” są ukryte | rec:509-529, 1225 (kf) | A |
| A13 | `{"lastName": "Kowalski"}`, `Szczepan;Żółw`, `nazwisko = "..."` | OSOBA | imię ukryte, nazwisko jawne | nam:444 nie zna granicy pola JSON; nam:1433 żąda w następnej komórce końcówki nazwiska; w turze turn.py:451 | A |
| A16 | „Adres zamieszkania: Lipowa 5”, „Adres korespondencyjny: ...” | ADRES | jawne | rec:323: przydawka po „Adres” nieznana (kf) | A |
| A16 | „Adres: 26-600 Radom, Lipowa 5”, „przy Lipowej 5”, „na Lipowej 5 m. 3” | cały ADRES | numer domu jawny | rec:289, 323: bez „ul.” reguła nie czyta tego układu, spaCy bierze samą nazwę | A |
| A16 | „ul. lipowej 5 m 3”, „os. Kolorowe bl. 3 m. 5”, „ul. Lipowa 5 mieszkania 7” | cały ADRES | jawne lub część | rec:289: wymaga wielkiej litery, nie zna „bl.” i „mieszkania” | A |
| A14 | poprawny PESEL, NIP, REGON, IBAN, karta z kropką, `/`, pauzą, tabulatorem, 2 spacjami lub złamaniem wiersza między grupami | numer | jawne, 52 z 91 pól macierzy | rec:817-881 dopuszcza spację i myślnik; `_view.py:21, 25` nie sprowadza reszty do spacji | B |
| A14 | „22/123-45-67”, „022 123 45 67”, „601.234.567” bez etykiety | TELEFON | jawne | rec:898 | B |
| A15 | IBAN, rachunek, IP, dowód sklejone z `_` lub literą, adres po `_` (nazwy plików i pól) | numer | jawne, 9 z 143 | rec:849, 869, 910: `\b` nie ma granicy między `_` a znakiem słowa | B |
| A17 | po „Paweł Dąb ...” samo „Dęba”; „Marzec”, „Kwiecień”, „Biały”, „Linde” w przypadkach zależnych | ten sam OSOBA | 8 z 144 jawne; 52 bez spaCy | nam:518, 540: jest wymiana ó:o, brak ą:ę; nazwiska równe zwykłym słowom | B |
| A18 | „Dotyczy: SZCZEPANA ŻÓŁWIA”, „UMOWA DLA SZCZEPANA ŻÓŁWIA Z RADOMIA” | całe OSOBA | nazwisko jawne: 39 i 81 z 144 | nam:1194: wersaliki tylko w mianowniku (kf dla pola); nam:1200: tekst wersalikami po nazwisku | B |
| A21 | `npm_...`, `hf_...`, `ASIA...`, `AccountKey=...`, `pass: ...`, „hasło brzmi ...”, „Hasło do poczty to ...”, `curl -u user:hasło`, „kod BLIK: 123456” | SEKRET | jawne, 9 z 9 | sec:20 i sec:61: brak tych wzorców i etykiet | B |
| A19 | `РL57...` z cyrylickim Р, pierwsze wystąpienie | IBAN | jawne | podobne litery czyta tylko `_matching.py:232` przy znanych wartościach | C |
| A20 | `Pawe&#322; Wi&#347;niewski`, `Pawe\xb3`, `jan.kowalski%40firma.example` | OSOBA, EMAIL | jawne; e-mail w części | `_view.py:41` rozwija tylko `\n`, `\uXXXX` i pokrewne | C |

A13 częściowo leży na granicy z `THREAT_MODEL.md` („nazwisko tam, gdzie pełne nie pada, zależy od modelu”).
Zostaje znaleziskiem, bo pole samo nazywa wartość, więc da się ją ukryć bez modelu. Podobnie numery
z błędną cyfrą w A12: dokument je wyłącza, ale kod już ich broni (A28).

## 5. Tura i bramka `[odtworzone]`

Ten sam rekord (`--czesc tura`), domyślna konfiguracja:

| Droga | Jawne pola |
|---|---|
| `anonymize_sync(json)` | 8 z 10: lastName, password, city, street, krs, nr_rej, dowod, pesel |
| `MaskedTurn.mask_messages`, wynik narzędzia | 7 z 10: te same bez city |
| `MaskedTurn.mask_data(dict)` | 7 z 10: te same bez city |

PESEL ma tu błędną cyfrę kontrolną; poprawny jest ukrywany. `mask_chat_request` bramki dał na bliźniaczym
rekordzie ten sam wynik dla hasła, ulicy, KRS, rejestracji i dowodu. Po próbnej poprawce wyrażenia z A09
`anonymize_sync` hasło ukrywa, a bramka **nadal wysyła je jawnie**.

## 6. Nadmiarowe maskowanie

### Próby `[odtworzone]`

| ID | Wejście | Faktyczne | Przyczyna | Waga |
|---|---|---|---|---|
| A23 | `password: None`, `token: string`, `interface A { token: string; name: string; ... }`, `password = os.environ[...]`, „Hasło: minimum 8 znaków” | SEKRET | sec:153: wartość po etykiecie bez kontroli wiarygodności | B |
| A22 | „Budżet wynosi 123 456 789 zł”, „Populacja: 123 456 789 osób”, `order_id: 600700800`, `x = 123456789`, `3.141592653` | TELEFON | rec:898: każde 9 cyfr; kontrola kwoty jest tylko w `guards/international.py:108` | B |
| A24 | `abcdef0123456789abcdef` | NIP wycięty ze środka hasza | rec:824: granicą jest tylko brak cyfry | C |
| A25 | „10-200 sztuk”, „50-100 osób” | KOD_POCZTOWY | rec:909: sam kształt | C |
| A25 | „rozdziałem 1.2.3.4”, `255.255.255.0`, `127.0.0.1` | IP | rec:910 | C |
| A25 | „Mac Os X 10”, „Aleja Gwiazd 5 gwiazdek”, „wymiary 12.345, 23.456” | ADRES, ADRES, WSPÓŁRZĘDNE | rec:289, rec:982 | C |
| A26 | „SKU AB1234567”, „EAN 5901234123457” | PASZPORT, KARTA | rec:850, rec:881 | C |
| A27 | „Twierdzenie Bayesa”, „w Niemczech”, „ZUS”, „Pan Młody”, „Pana Paczka”, „Zakład Pracy”, „Umowa Spółki z o.o.” | OSOBA, MIEJSCE, FIRMA | pierwsze trzy z spaCy; reszta z reguł tytułu i formy prawnej (`names_pl`, `company_pl`) | C |

**A23 psuje dalszą rozmowę**, bo sekret staje się znaną wartością. Po `password: None` następna wiadomość
brzmi „return <SEKRET_1> if x is <SEKRET_1> else x”, a po „Hasło: minimum 8 znaków” - „Napisz <SEKRET_1> trzy zdania”.

### Losowe ciągi, same reguły `[policzone]`

Udział ciągów, w których powstała maska (n = 2000 na rodzaj, ziarno 1):

| Ciąg | Z maską |
|---|---:|
| liczba 9-cyfrowa, 100-999 mln | 100% |
| SHA-256 / SHA-1 / UUID | 13,1% / 9,3% / 3,7% |
| timestamp w ms / w s | 10,7% / 8,4% |
| EAN-13 | 9,9% |
| liczba 11-cyfrowa | 2,6% |

### Teksty z repozytorium `[policzone]`

- **Złoty zbiór:** 7 z 195 masek poza adnotacjami, bez reguł w roli sprawcy: 6 z spaCy (Sweden,
  Konsulttimmar, United Kingdom, Poland, Oddział Chorób Wewnętrznych, August), 1 ze znanej wartości
  (August). Same reguły: 0 ze 180. `run.py` liczy 6, bo zlicza inaczej niż harness.
- **Negatywy z `tests/`:** 233 teksty, przy których test oczekuje pustego wyniku jednego strażnika,
  czytane całą konfiguracją: 64 maski, z tego 26 zostaje bez spaCy. Część jest słuszna, bo tekst zawiera
  dane innego typu. Wyraźnie błędne: „Jan 15, 2024” w dacie jako osoba, `Rozchód RW`, `WZ`, `SAP`, `UE`,
  „prawo jazdy”, „kod ab12 abcd”, `Pascalu`, „10-200 PLN” i „50-100 MB” jako kod pocztowy.
  Test strażnika przechodzi, a cała biblioteka i tak maskuje.

## 7. Czy przyczyny są trafne: kontrfaktyki `[odtworzone]`

Podmiany wyrażeń w pamięci, bez zmian w repozytorium. Po każdej `run.py --ner` dawał 188 ukrytych i 6 nadmiarowych.

| Podmiana | Skutek w harnessie |
|---|---|
| opcjonalny cudzysłów po kluczu w `_ASSIGNMENT` | A09: 5 błędów -> 0 (bez skutku w bramce) |
| luźniejszy koniec etykiet PESEL, NIP, dowód, karta, rachunek | macierz etykiet: 72 -> 43 |
| „urodzon\*”, „urodził(a) się”, luźniejszy łącznik | A10: 14 -> 7 |
| „seria ABC nr 123456” | A11: 6 -> 4 |
| „adres zamieszkania / korespondencyjny / dostawy” | A16: 8 -> 6 |
| wersaliki także w przypadkach zależnych (nam:1194) | A18, pole: 39 -> 0; całe zdanie wersalikami bez zmian (81) |

Macierz etykiet startowała tu z 72, bo pomiar robiono na wcześniejszej wersji harnessu; dziś jest 73.
`run_agent.py` i zbiorów zewnętrznych po podmianach **nie** mierzono, więc koszt w nadmiarze jest nieznany.

## 8. Klasy błędów

1. **Etykieta zakotwiczona tuż przed wartością**, bez wiedzy o strukturze danych: A09, A10, A12, A13, A16.
2. **Klucz ginie przed wykrywaniem** w `turn.py`: te same znaleziska w turze i bramce.
3. **Brak wspólnej normalizacji** białych znaków, pauzy i encji: A14, A19, A20.
4. **Wyliczone formy zamiast odmiany:** A10, A17, A18.
5. **`\b` wobec podkreślnika:** A15.
6. **Kształt bez kontekstu:** A22, A24, A25, A26.
7. **Sekret bez kontroli wiarygodności, a potem pamiętany:** A23.
8. **Testy strażników w izolacji** nie mówią, co robi całość; benchmarki prawie nie mają JSON, CSV i odmiany etykiet.

## 9. Propozycje napraw (R10-R12), w kolejności

1. **Klucz jako etykieta w `turn.py`:** rozszerzyć `_under_key` z daty urodzenia na hasło, nazwisko, ulicę,
   miasto, KRS, rejestrację, dowód i numery. Domyka A09, A12 i A13 w turze i bramce. Ryzyko: klucze ogólne
   (`name`, `token`, `city`), więc najpierw wąska lista.
2. **Jeden wspólny koniec etykiety** dla `_LOCATORS` i `_ASSIGNMENT`: cudzysłów, `=`, `;`, `|`, znany dopełniacz
   („klienta”, „pacjenta”). Nagłówek CSV wymaga osobnego czytania kolumn.
3. **Data urodzenia, dowód, adres:** formy z tabeli w części 4; tanie i wąskie.
4. **A23:** nie brać za sekret `None`, `null`, `string`, `os.environ` ani zwykłego słowa. To jedyna poprawka,
   która może **stworzyć** przeciek (hasło będące słowem), więc potrzebuje własnych prób.
5. **Separatory:** szerszy zbiór tylko przy poprawnej sumie albo etykiecie. Złamanie wiersza osobno, bo może
   skleić dwie kolumny liczb.
6. **Granice:** `(?<![^\W_])` zamiast `\b` tam, gdzie wartość ma sumę kontrolną; dla NIP i telefonu brak
   litery szesnastkowej obok.
7. **Telefon:** przenieść kontrolę kwoty z `international.py`. Liczba bez kontekstu to kompromis, zostawić decyzję właścicielowi.
8. **Odmiana:** ą:ę w `_noun_surname_forms`, wersaliki w przypadkach zależnych.
9. **Dokumentacja (A28)** po ustaleniu, które zachowanie jest zamierzone.

Każdą zmianę mierzyć harnessem oraz `run.py --ner` i `run_agent.py --ner`, przed i po.

## 10. Czego nie sprawdzono

- Arbiter i FastPDN (brak modelu) oraz sędzia etapu 2: mogą domykać część luk w nazwiskach.
- DOCX, XLSX, PDF i OCR jako pliki: próby są na tekście. Złamania wierszy z PDF odtwarza tylko macierz separatorów.
- `mode="paranoid"` poza zapisami nazwisk; denylista, allowlista i `institutions` tylko pobieżnie.
- Dokumenty zagraniczne poza złotym zbiorem; rozmowy wieloturowe poza A23.
- Częstość tych zapisów w prawdziwym ruchu: waga opiera się na ocenie, nie na danych.
- Czas i pamięć.
