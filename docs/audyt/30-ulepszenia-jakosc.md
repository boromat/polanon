# R30 - ulepszenia: jakość wykrywania

Gałąź `audyt/0.5.2`, Python 3.12.14, spaCy 3.8.21, `pl_core_news_md`. „Przed” to `26a0cdb`, „po” to e85c5d2. Dane zmyślone, bez sieci.
Wszystkie liczby `[odtworzone]`, o ile nie zaznaczono inaczej. Znaleziska A222-A231 w [ZNALEZISKA.md](ZNALEZISKA.md).

Powtórzenie: `.venv312/bin/python benchmarks/run.py --set core|identifiers|blind|plain [--ner]`; stan sprzed zmian daje
`git archive 26a0cdb polanon | tar x -C KATALOG` i `PYTHONPATH=KATALOG` (starej wersji trzeba dopisać trzy nowe typy do `ENTITY_TYPES`).

## 1. Wynik

Liczby: wartości zamaskowane w całości / tylko częściowo / zakresy nadmiarowe.

| Zbiór | Same reguły: przed | po | Ze spaCy: przed | po |
|---|---|---|---|---|
| `core`: 13 dotychczasowych dokumentów, 190 wartości | 177 / 0 / 0 | **182 / 0 / 0** | 188 / 0 / 6 | **189 / 0 / 6** |
| `identifiers`: 7 nowych, 112 wartości | 33 / 6 / 0 | **112 / 0 / 0** | 48 / 11 / 9 | **112 / 0 / 9** |
| `blind`: 2 nowe, 56 wartości | 18 / 3 / 1 | **55 / 0 / 1** | 24 / 4 / 3 | **56 / 0 / 3** |
| `plain`: 3 nowe, same kontrprzykłady | 0 nadmiarowych | 0 | 8 | 8 |
| agent, 284 wystąpienia: wycieki / zbędne tokeny | 28 / 0 | **26 / 0** | 2 / 6 | 2 / 6 (ten sam plik wyniku) |
| `proby_audytu.py`: zbędne maski w próbkach | 0 | 0 | 7 | 7 |

Żaden zbiór nie stracił pokrycia i w żadnym nie przybyło nadmiaru. Osiem nadmiarowych w `plain` i dziewięć w `identifiers` pochodzi z modelu,
nie z reguł („Vertragsnummer” jako osoba, „BDO” jako firma); tak samo było przed zmianą.

**Jak czytać `blind`:** oba dokumenty powstały przed regułami, zmierzyłem je dopiero po ich napisaniu i nic pod nie nie poprawiałem.
Reguły i dokumenty mają jednak jednego autora, więc wynik mówi tylko, że reguły sięgają poza dosłowne zapisy, na których powstały. To nie jest skuteczność
na prawdziwych pismach.

### Według typu, same reguły, `identifiers` + `blind`

| Typ | Przed | Po | Typ | Przed | Po |
|---|---|---|---|---|---|
| `ADDRESS` | 4 z 22 | 22 | `KRS` | 2 z 4 | 4 |
| `LOCATION` | 2 z 27 | 26 | `ORG` | 2 z 7 | 7 |
| `CUSTOMER_NUMBER` | 0 z 16 | 16 | `DRIVING_LICENCE` | 2 z 5 | 5 |
| `CONTRACT_NUMBER` | 2 z 15 | 15 | `TAX_ID` | 0 z 5 | 5 |
| `CASE_NUMBER` | 1 z 11 | 11 | `VIN` | 0 z 3 | 3 |
| `DOCUMENT_NUMBER` | 2 z 10 | 10 | `POSTAL_CODE` | 14 z 23 | 23 |

## 2. Co doszło

| Zmiana | Gdzie |
|---|---|
| Trzy nowe typy, domyślnie włączone: `CONTRACT_NUMBER` `<NR_UMOWY_1>`, `CUSTOMER_NUMBER` `<NR_KLIENTA_1>`, `DOCUMENT_NUMBER` `<NR_DOKUMENTU_1>` | `polanon/policy.py` |
| Numery po etykiecie polskiej, angielskiej i niemieckiej; sprawy, VIN w grupach, prawo jazdy, SSN, NINO, Steuer-ID, BDO, REGON z literówką, KRS po nazwie rejestru | `polanon/guards/_labelled_numbers.py` |
| Adresy niemieckie, brytyjskie i amerykańskie czytane od kodu pocztowego, miasto po każdym europejskim kodzie | `polanon/guards/_foreign_addresses.py` |
| Firma bez formy prawnej tuż przed NIP-em | `polanon/guards/company_pl.py` |
| Siedziba firmy i miejsce zawarcia umowy | `polanon/guards/recognizers_pl.py` |

Dlaczego osobne zbiory: 190 wartości jest podstawą porównania z Presidio, którego tu nie ma. Dopisanie nowych dokumentów do tej tabeli unieważniłoby je.

## 3. Nadmiar: czego reguły nie ruszają

- Liczba po etykiecie musi mieć 4 cyfry, a złożona z samych cyfr 5, i nie być rokiem, datą ani kwotą. Bez tego „umowa nr 1204” zapamiętana jako wartość
  maskowałaby potem też cenę 1204 zł.
- Słowa między „umowa” a „nr” są wyliczone, więc „umowa dotyczy pokoju nr 12045” zostaje.
- Numery faktur i zamówień zostają czytelne: model ich potrzebuje, a osoby nie wskazują.
- Sprawy TSUE („C-311/18”) zostają: są publiczne.
- **Szeroka próba:** 16 749 napisów z testów, kodu i dokumentacji, stary kod wobec nowego, same reguły. Zmieniło się 28, wszystkie zgodnie z zamiarem. Próba znalazła po drodze trzy
  błędy, już poprawione: „BILLING AB4 1TX” i „Kod WA 12345” jako miasta oraz „Samochód WA 12345”, czyli tablica, jako adres w stanie Waszyngton.
- Osobna lista ok. 80 trudnych zdań złapała ucięte słowo: „Siedziba: Lipowa 5” dawało `<MIEJSCE_1>a 5`. Poprawione, jest test.

## 4. Czas

Pierwsza wersja była wolniejsza o 8-20%. Dwie poprawki to odrobiły: nowe reguły najpierw szukają kawałka etykiety w tekście, a pięć kosztownych starych reguł zagranicznych
dostało takie samo wstępne sito. Test `test_the_quick_look_before_a_rule_never_loses_a_match` pilnuje, że sito nie gubi trafień.

Korpusy z R09, dwa przebiegi na przemian, ms:

| Korpus | Reguły: przed | po | Ze spaCy: przed | po |
|---|---|---|---|---|
| czat | 8,9-9,1 | 8,2-8,3 | | |
| email | 34,7-37,1 | 34,1-34,6 | | |
| umowa | 342-351 | 335-337 | 1012-1013 | 1000-1027 |
| cv+zalacznik | 1354-1413 | 1330-1418 | | |
| 500 PESEL | 77-78 | 75 | | |
| 500 nazwisk | 95-98 | 91-92 | | |
| 2000 nazwisk | 405-420 | 390-394 | | |
| proza bez danych | 280-297 | 284 | 861-863 | 841-845 |

Puste pola: ze spaCy zmierzyłem tylko dwa korpusy.

## 5. Zmienione oczekiwania w starych testach

| Test | Zmiana | Dlaczego |
|---|---|---|
| `test_institutions.py`, firma w cudzysłowie | „z siedzibą w Rzeszowie” daje `<MIEJSCE_1>` | nowa reguła siedziby; ze spaCy było tak już wcześniej |
| `test_pesel_without_zeros.py`, A165 | przypadek „nr klienta 2270803624” przeniesiony do `test_identifiers_r30.py` | nadal nie jest PESEL-em, ale jest teraz numerem klienta |
| `test_performance_r29.py`, A124 | sito mają też inne reguły niż ORG | patrz część 4 |

## 6. Zgodność

Nowe typy są domyślnie włączone, więc 0.5.x maskuje więcej niż dotąd. **Własny strażnik z typem `NR_UMOWY`, `NR_KLIENTA` lub `NR_DOKUMENTU` zostanie odrzucony przy starcie**, tak jak
przy sześciu typach z 0.5. Według zasad z `CHANGELOG.md` to powód do wydania 0.6, nie 0.5.3; decyzja należy do właściciela. Wersji nie podnosiłem.

## 7. Odrzucone

| Pomysł | Powód |
|---|---|
| Umowa bez „nr”: „umowa 12/2024” | wygląda jak miesiąc i rok |
| Numer faktury, zamówienia, zgłoszenia | nie wskazuje osoby, a model go potrzebuje |
| Każda para „Słowo 5, 12345 Słowo” jako adres niemiecki | niemieckie rzeczowniki mają wielką literę: „Kapitel 7, 28195 Wörter” |
| Goły dowód rejestracyjny lub PWZ bez etykiety | siedem cyfr to cokolwiek |
| Ulica bez numeru: „Rose Cottage, Mill Lane” | bez numeru nic jej nie odróżnia od nazwy (A229) |
| KIO i TSUE | orzecznictwo publiczne |

## 8. Czego nie sprawdzono

- Presidio i arbitra (FastPDN): nie ma ich w środowisku. W README przy arbitrze stoi, że 188 pochodzi z 0.5.2.
- `run_external.py` (OpenPII, KPWr): zbiorów nie ma lokalnie, a pobranie wymaga sieci.
- Prawdziwych dokumentów: z zasady.
