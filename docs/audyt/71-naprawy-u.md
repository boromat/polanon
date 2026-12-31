# R71 - naprawy U: liczby po etykiecie i tabela CSV

Gałąź `audyt/0.5.2`, Python 3.12.14, spaCy 3.8, `pl_core_news_md`. „Przed” to `bce9183` (koniec R56). Dane zmyślone, bez sieci.
Wszystkie liczby `[odtworzone]`, o ile nie zaznaczono inaczej. Testy: `tests/test_detection_r71.py`.

**Najkrócej:** A255 i A260 są zamknięte. Po drodze wyszła i też jest zamknięta A377: jeden nierówny wiersz pliku z przecinkami wyłączał czytanie wszystkich następnych.
Żaden dotychczasowy zbiór nie zmienił wyniku, nadmiar nie wzrósł, czas zmienił się o najwyżej ok. 1%.

## 1. Odtworzenie

`anonymize_sync`, same reguły:

| Tekst | `main` | Przed (`bce9183`) | Po |
|---|---|---|---|
| „Klient (nr 88120034)” | jawne | jawne | `Klient (nr <NR_KLIENTA_1>)` |
| „Nr klienta 12345 678” | jawne w całości | `<NR_KLIENTA_1> 678` | `<NR_KLIENTA_1>` |
| „imie;nazwisko;pesel;miasto” i wiersz „Szczepan;Żółw;50810112354;Karlino;” | „Żółw” i „Karlino” jawne | to samo | `<OSOBA_1>;<OSOBA_2>;<PESEL_1>;<MIEJSCE_1>;` |

| Kryterium | `main` | Przed | Po |
|---|---|---|---|
| `tests/test_detection_r71.py`, 106 testów | **78 czerwonych** | **60 czerwonych** | 106 zielonych |
| Zbiór gold `labels`, wartości jawne w całości, z 52 | 46 | 40 | **0** |
| 100 własnych zapisów numeru po etykiecie: jawne lub częściowe | 97 | 67 | **3** |
| `weryfikacja5 A222 A225 A226`, z 48: inne niż ok | - | 9 | **0** |

`main` nie zna typów `CONTRACT_NUMBER` i `CUSTOMER_NUMBER`, więc `run.py` nie przyjmie na nim tego gold; liczone jest to, czy wartość została w tekście.
Zlecenie podaje 11 z 48 (stan po R52); R56 zmniejszyło to do 9.

## 2. Co zmieniono

| Pozycja | Zmiana | Commit |
|---|---|---|
| A255 | „ma numer”, „nadano nr”, „zarejestrowana pod numerem”; numer w nawiasie, także po nazwisku; „kod klienta”, „symbol klienta”, „customer code”, „customer ref.”; „nr ubezpieczenia”, „seria AB numer ...”, „dow. rej.”; więcej rodzajów umów | `1075bdc` |
| A255 | cyfry w nierównych grupach maskowane w całości; każdy numer z „umowy nr ... oraz ...”; klucze `kod_klienta`, `nr_ubezpieczenia` | `1075bdc` |
| A260 | puste komórki na końcu wiersza albo nagłówka niczego nie przesuwają (`;`, `,`, `\|`, tabulator, HTML); „Żółw, jun.”, „Żółw, dr” w polu nazwiska | `4378832` |
| A377 | wiersz krótszy albo dłuższy od nagłówka czytany od lewej; w pliku z przecinkami nie zatrzymuje następnych | `4378832` |
| gold | zbiory `labels` (2 dokumenty, 52 wartości) i `labels_plain` (same kontrprzykłady) | `8e0cceb` |
| czas | wzorce modułu kompilowane przy pierwszym użyciu | `e3ec7d3` |

**Granice, żeby nie maskować zwykłych liczb.** Rodzaj umowy musi być na liście: „umowa o świadczenie usług w lokalu nr 12045” zostaje. Grupa cyfr nie wchodzi do numeru, gdy po niej stoi kwota, jednostka, miesiąc albo godzina („88120 15 maja”).
Dziewięć cyfr w kształcie telefonu w nawiasie zostaje telefonem, a PESEL po „numer ubezpieczenia” PESEL-em. „Client (id 12045)” i rok szkolny „(nr 2024/2025)” zostają jawne.

## 3. Pomiary wykrywania

Zamaskowane w całości / częściowo / nadmiarowe:

| Zbiór | Same reguły: przed | po | Ze spaCy: przed | po |
|---|---|---|---|---|
| `core`, 190 wartości | 182 / 0 / 0 | bez zmian | 189 / 0 / 6 | bez zmian |
| `identifiers`, 112 | 112 / 0 / 0 | bez zmian | 112 / 0 / 9 | bez zmian |
| `blind`, 56 | 55 / 0 / 0 | bez zmian | 56 / 0 / 2 | bez zmian |
| `plain`, 0 | 0 nadmiarowych | bez zmian | 8 | bez zmian |
| **nowy** `labels`, 52 | 10 / 2 / 0 | **52 / 0 / 0** | 14 / 3 / 1 | **52 / 0 / 1** |
| **nowy** `labels_plain`, 0 | 0 nadmiarowych | 0 | 1 | 1 |

- Pliki wyników wszystkich 15 dotychczasowych zbiorów (z modelem i bez), `run_agent.py --ner`, `proby_audytu.py` (z modelem i bez) i `klucze_audytu.py` są przed i po **identyczne co do bajtu**.
- `proby_audytu.py` nie ma więc mniej jawnych: nie zawiera zapisów z tej rundy. Spadek pokazują `labels` i `weryfikacja5`.
- `weryfikacja5`: inne niż ok 37 -> **27** ze 195. Doszło dziewięć prób A222 i jedna A159 („pusta komórka i średnik na końcu”). `weryfikacja9`: 3 ze 114 przed i po.
- `niezmienniki_audytu.py` (losowe, watki, proby, formy) i `bramka_audytu.py` (naglowki, sciezki, pola, ksztalty, bledy, klucze, strumien): te same wyniki; różni się tylko liczba tekstów, które `losowe` zdąży przejść, i ścieżki w ostrzeżeniach.
- **Szeroka próba:** 40 420 napisów z testów, kodu i dokumentacji, stary kod wobec nowego. Zmieniło się 14, wszystkie zgodnie z zamiarem.

`labels` pisał autor reguł, a 100 zapisów z części 1 powstało przed regułami, lecz reguły były do nich dopasowywane. To testy regresji, **nie miara skuteczności na obcym tekście**. Ślepej próby w tej rundzie nie było.

## 4. Mutacje

- **Celowane:** 16 zepsutych warunków tej rundy, po jednym w kopii, `pytest tests/test_detection_r71.py`: złapane wszystkie 16. Dwa z nich przeżyły pierwszą wersję testów (komórka HTML na kilka wierszy, lista numerów o innym kształcie), więc testy uzupełniono.
- **Losowe:** `mutanty_audytu.py DANE --seed 71 --only guards/_tables guards/_fields guards/_labelled_numbers guards/_personal_numbers`: przeżyło 20 ze 108. Dane pokrycia nie obejmowały testów modelu, dokumentów i bramki, więc to górna granica, nieporównywalna z 08.
  Żaden ocalały nie dotyczy warunku dopisanego w tej rundzie. Dwa to stary warunek `len(heading) > 2`, którego linię przepisałem; ma teraz test (`5cc11d7`), który łapie obie zmiany.

## 5. Czas i pamięć

Same reguły, najlepszy z 4 procesów na przemian, ms:

| Korpus | Przed | Po | Zmiana |
|---|---|---|---|
| czat | 6,95 | 7,01 | +1,0% |
| email | 25,83 | 25,90 | +0,3% |
| umowa | 244,3 | 245,9 | +0,7% |
| 500 PESEL | 73,0 | 72,9 | -0,1% |
| 500 nazwisk | 172,6 | 173,3 | +0,4% |
| 2000 nazwisk | 729,6 | 739,0 | +1,3% |
| proza bez danych | 155,6 | 156,3 | +0,4% |
| tabela CSV, 500 wierszy | 244,3 | 245,6 | +0,6% |
| `import polanon` | 332 | **311** | -6% |

Wcześniejszy przebieg z 5 procesów dał od -0,2 do +0,6%, więc to granica szumu. Szczyt `tracemalloc` identyczny z dokładnością do 0,1 MB. `progi_wydajnosci.py`: kod 0, 11 z 11.

- Pierwsza wersja kosztowała 2-3% i 22 ms importu. Pomógł tani warunek przed nową regułą i przed starą regułą sygnatur prokuratorskich, która uruchamiała się na każdym słowie z „ds”.
- Czas nowych reguł rośnie liniowo: `test_a255_the_rules_are_read_in_linear_time` i ciągi 4 i 16 tysięcy spacji po 12 etykietach.

## 6. Otwarte

- **A378-A381**, wszystkie C, w [ZNALEZISKA.md](ZNALEZISKA.md): reszta zapisów A255, reszta nierównych wierszy, typ z ostatniego nagłówka, imię spoza listy w kolumnie „imie”.
- **Otwarte B:** w wykrywaniu tylko A360 (R72), a w testach A287. Zostaje też A236 (`policy.py`, literówka w nazwie typu pomijana bez słowa): to nie wykrywanie, ale zlecenie jej nie wymienia.
- Czasu ze spaCy, Pythona 3.11 i 3.13 oraz zbiorów zewnętrznych nie sprawdzano.

## 7. Poprzeczka

`bash docs/audyt/poprzeczka.sh .venv312 KATALOG` z `TMPDIR` na dysku, na końcowym kodzie: **kod 0**. Haki, `ruff check .`, `ruff format --check .`, `mypy polanon`;
8452 testy zielone, 1 pominięty (brak `tesseract`), pokrycie 99% (11 825 instrukcji, 117 niepokrytych; po R56: 11 778 i 118).
`/tmp` był pełny od plików dawnych rund (A368), stąd obejście z `TMPDIR`.
