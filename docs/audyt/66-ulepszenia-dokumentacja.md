# R66 - ulepszenia V: dokumentacja i DX

Gałąź `audyt/0.5.2`, Python 3.12. „Przed” to `91c1c36` (koniec R65). Dane zmyślone, bez sieci i bez prawdziwych modeli.
Wszystko `[odtworzone]`, o ile nie zaznaczono inaczej. Znaleziska A443-A448 w [ZNALEZISKA.md](ZNALEZISKA.md).

**Najkrócej:** dokumenty zgadzały się z kodem. Poprawki dotyczą tego, czego nowy użytkownik nie zauważy: opcji, które nic nie robiły, i błędów,
które nie nazywały opcji. Doszedł przykład maskujący własny plik przy odciętej sieci oraz tabela „co zrobić, gdy”.

## 1. Zakres i kryteria odbioru

| Punkt | Zastane | Zrobione | Kryterium odbioru |
|---|---|---|---|
| 1. README: opcje | te same opcje i wartości domyślne co w parserach | dwie opcje mają dopisek, kiedy są odrzucane | nowy test: README i `--help` nazywają wartość tak samo |
| 1. README: szybki start, typy | zgodne | tabela „Gdy działa inaczej, niż oczekujesz”, 10 wierszy, w obu językach | test uruchamia zachowanie z wierszy o Pythonie; o bramce sprawdza tylko nazwy opcji |
| 2. `docs/EXTENSION_API.md` | trzy przykłady Pythona działają | bez zmian | uruchomione, wynik w części 3 |
| 3. `examples/` | żaden przykład nie brał pliku użytkownika | `mask_file_offline.py` | 5 testów: brak wartości na wyjściu, prawa 0600, nic nie nadpisuje, kasuje kopię z przeciekiem, sieć odcięta |
| 4. `llms.txt` | nazwy, typy i sygnatury zgodne | nowy przykład, warunek `--spacy-model` | istniejące testy nazw, typów i przykładów |
| 5. Komunikaty | część 2 | A443, A444, A445 | testy każdego; `mypy polanon` czysty |
| 6. `CHANGELOG.md` | brak dwóch skutków nowych reguł | wpisy w `[Unreleased]` | porównanie z `main`, część 4 |

Na kodzie i dokumentach sprzed rundy każdy z nowych testów pada albo nie ma czego uruchomić, poza testem, że `--ner` ładuje wskazany model (zabezpiecza dotychczasowe zachowanie).

## 2. Komunikaty przed i po

34 wywołania `polanon` w środowisku bez żadnej zależności i 23 wywołania bramki. Większość miała już jasną odpowiedź.

| Pomyłka | Przed | Po |
|---|---|---|
| `polanon --spacy-model pl_core_news_lg "..."` | same reguły, kod 0, cisza | kod 2: „--spacy-model needs --ner, which loads the model: add --ner” |
| `polanon-gateway --fastpdn-dir X` | bramka rusza bez arbitra | kod 2: „--fastpdn-dir says where --arbiter reads FastPDN: add --arbiter” |
| `polanon-gateway --max-body-mb 0` | „max_calls, max_body and request_timeout are more than zero” | „argument --max-body-mb: '0' is no limit: give a whole number, 1 or more” |
| `GatewayConfig(max_calls=0)` | to samo zdanie o trzech polach | „max_calls is more than zero, not 0” |

**Zgodność wstecz.** Sygnatury i typy bez zmian. Dwa pierwsze wiersze to świadome złamanie zgodności: skrypt z taką opcją stanie, zamiast maskować mniej, niż prosi. Tak samo działa już `--paranoid` bez `--ner`.

## 3. Co uruchomiłem

`python examples/mask_file_offline.py`:

```text
The masked copy, all that a chat would get:
  <OSOBA_1>, PESEL <PESEL_1>
  <ADRES_1>, <KOD_POCZTOWY_1> <MIEJSCE_1>

  Proszę o rozłożenie zaległości na raty. Kontakt: <EMAIL_1>.
  Z poważaniem, <OSOBA_1:nazwisko>
What the reader gets, restored with the mapping kept on this machine:
  Szanowny Panie Janie Kowalski, zgadzamy się na raty. Odpowiedź wysłano na jan.kowalski@example.com.
```

Z własnym plikiem, `python examples/mask_file_offline.py umowa.txt x.txt` (sprawdzone też na DOCX):

```text
PERSON: 1
PESEL: 1
The masked copy: x.txt. Read it before you send it: no detector finds all.
To restore: polanon --restore --mapping x.txt.mapping.json --file ANSWER.txt
```

Strażnik, typ i polityka z `docs/EXTENSION_API.md`, wynik zgodny z dokumentem co do znaku:

```text
<OSOBA_1>, tel. <TELEFON_1>, prowadzi <KOD_PROJEKTU_1>, klient <FIRMA_1>, od 12.03.2024.
Zamykam PRJ-0417.
<OSOBA_1>, tel. 600 100 200, prowadzi <KOD_PROJEKTU_1>, klient <FIRMA_1>, od 12.03.2024.
<OSOBA_1>, tel. <TELEFON_1>, prowadzi <KOD_PROJEKTU_1>, klient <FIRMA_1>, od <DATA_1>.
Jan Kowalski, tel. 600 100 200, prowadzi <KOD_PROJEKTU_1>, klient Zakład Wichura, od 12.03.2024.
```

- **Zdania z prozy README o tym, co jest maskowane, a co zostaje:** 54 sprawdzone samymi regułami, 54 zgodne.
- **Obie wersje README, sekcja po sekcji:** tyle samo sekcji i bloków kodu, te same liczby; różnice to zapis („5,255” i „5255”) i przekład.
- **`mypy --strict` na blokach Pythona z README, `EXTENSION_API.md` i `llms.txt` oraz na przykładach `*_offline.py`:** poza brakiem adnotacji i nazw, które wnosi czytelnik, 3 błędy w jednym przykładzie (A447).

## 4. CHANGELOG wobec `main`

| Tekst, same reguły | `main` (0.5.2) | Gałąź |
|---|---|---|
| `Klient 600100200, tel. 600 100 200.` | `Klient <TELEFON_1>, tel. <TELEFON_1>.` | `Klient <NR_KLIENTA_1>, tel. <NR_KLIENTA_1>.` |
| `umowa (RODO/2016/679)` | bez zmian | `umowa (<NR_UMOWY_1>)` |
| `Nombre: Producto Nuevo` | bez zmian | `Nombre: <OSOBA_1>` |

## 5. Liczby przed i po

Reguły wykrywania i potok maskowania nie zmieniły się: w `polanon/` są tylko wiersz poleceń i ustawienia bramki.

| Pomiar | Przed | Po |
|---|---|---|
| `benchmarks/run.py`, same reguły | 182 ze 190, 0 zbędnych | wyjście identyczne co do bajtu |
| `progi_wydajnosci.py` | wzorzec z R64 | kod 0, 13 z 13 w progu |
| `ruff check`, `ruff format --check`, `mypy polanon` | czysto (wg R65) | czysto |
| `pytest`, 6 torów po kolei | R65 nie podała sumy | **9125** zaliczonych, 1 pominięty (brak `tesseract`) |
| Pokrycie | 99% (R57), R65 nie zmierzyła całości | 99%, 70 instrukcji niepokrytych |
| haki `pre-commit` | kod 1 (A448) | kod 0 |

`PO_KOLEI=1 bash docs/audyt/poprzeczka.sh` w całości uruchomiłem raz: wszystko z kodem 0 poza hakami, przez A448. Po poprawce powtórzyłem haki
oraz testy dokumentacji, przepływów CI, bramki z wiersza poleceń i benchmarku, a nie cały skrypt.

## 6. Otwarte i niesprawdzone

- **A390:** bramka dalej przyjmuje `--upstream` bez `/v1`. Tabela w README mówi, skąd bierze się 404, ale log nadal nie podpowiada.
- **A428, A437, A429:** opisane w CHANGELOG-u, reguły nietknięte.
- **A447:** decyzja, czy zawężać typ wyniku `mask_messages`.
- Środowisko bez zależności czytało pakiet z repozytorium przez plik `.pth`, nie z koła: `build` nie jest tu zainstalowany.
- Odcięcie sieci w przykładzie dotyczy połączeń otwieranych z Pythona. Nie obejmuje procesów potomnych, takich jak tesseract.
- Nie uruchomiono: Dockera, Pythona 3.11 i 3.13, Windows, arbitra, mutantów z R08 ani benchmarków ze spaCy poza testami.
