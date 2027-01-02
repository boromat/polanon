# polanon

[![CI](https://github.com/boromat/polanon/actions/workflows/ci.yml/badge.svg)](https://github.com/boromat/polanon/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://github.com/boromat/polanon/blob/main/pyproject.toml)
[![Licencja: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/boromat/polanon/blob/main/LICENSE)

[English](https://github.com/boromat/polanon/blob/main/README.md) | **Polski**

**Odwracalne maskowanie danych osobowych w zapytaniach do LLM, przede wszystkim dla języka polskiego.**
Zamaskuj dane osobowe, zanim prompt opuści twoją sieć, wyślij do modelu same tokeny, a oryginały
wstaw z powrotem do jego odpowiedzi, nawet wtedy, gdy przychodzi strumieniowo. Czysty Python: rdzeń
nie potrzebuje niczego poza biblioteką standardową.

**Nie programujesz?** Użyj [PolAnon w przeglądarce](https://boromat.pl/polanon/): za darmo, bez
instalacji i bez konta. Wklej tekst albo dodaj pliki Word, Excel, PDF, CSV, TXT lub JSON, skopiuj
albo pobierz zamaskowaną wersję, a potem wklej odpowiedź AI, żeby zobaczyć w niej prawdziwe dane.
Maskowanie działa na twoim urządzeniu, a tekst nie jest nigdzie wysyłany. Narzędzie nie czyta skanów
ani zdjęć i używa samych reguł, bez modelu językowego: na publicznych polskich tekstach maskują one
w całości 60% wartości, a z modelem spaCy 77%. Przeczytaj wynik, zanim go wyślesz, i ukryj ręcznie
to, co reguły pominęły.

[Pisali o nas](#pisali-o-polanon)

<p align="center"><a href="https://boromat.pl/polanon/"><img src="https://raw.githubusercontent.com/boromat/polanon/main/docs/try-demo.pl.svg" alt="Wypróbuj polanon w przeglądarce"></a></p>

**Bez pisania kodu**, z bramką w Dockerze. Claude Code, n8n, Open WebUI, LibreChat, Hermes Agent
i każde inne narzędzie, które mówi API OpenAI albo Anthropic, działają jak dotąd, a każde
wywołanie jest maskowane, zanim wyjdzie:

```bash
export POLANON_UPSTREAM_KEY=sk-...                 # klucz twojego dostawcy
export POLANON_GATEWAY_KEY=$(openssl rand -hex 16)  # klucz, który wyślą twoje narzędzia
docker run --rm -p 127.0.0.1:8787:8787 -e POLANON_UPSTREAM_KEY -e POLANON_GATEWAY_KEY \
    ghcr.io/boromat/polanon-gateway:0.7 --upstream https://api.openai.com/v1
```

Potem ustaw w narzędziu adres bazowy `http://127.0.0.1:8787/v1`, a jako klucz API wartość
`POLANON_GATEWAY_KEY`. Jedna bramka obsługuje jednego dostawcę: dla Claude Code uruchom drugą,
z `--upstream https://api.anthropic.com/v1`, kluczem Anthropic i `-p 127.0.0.1:8788:8787`, a potem
`ANTHROPIC_BASE_URL=http://127.0.0.1:8788 ANTHROPIC_API_KEY=$POLANON_GATEWAY_KEY claude`.
Wszystkie narzędzia, bramkę bez Dockera i to, co robi z wywołaniem, opisuje
[rozdział o bramce](#bramka-dla-każdego-narzędzia-zgodnego-z-api-openai).

**W Pythonie**, we własnym kodzie: zamaskuj tekst, wyślij go, przywróć odpowiedź.

<p align="center"><img src="https://raw.githubusercontent.com/boromat/polanon/main/docs/demo.pl.svg" alt="polanon w terminalu: maskowanie polskiego tekstu w Pythonie i przywracanie odpowiedzi, bramka w Dockerze przed narzędziem i wyniki wobec Presidio"></p>

```bash
pip install polanon
```

```python
from polanon import Anonymizer, default_guards

anonymizer = Anonymizer(default_guards(with_ner=False))

result = anonymizer.anonymize_sync(
    "Proszę o korektę faktury dla Jana Kowalskiego, PESEL 50810112354, "
    "konto PL61109010140000071219812874, mail jan.kowalski@example.com."
)
print(result.anonymized)
# Proszę o korektę faktury dla <OSOBA_1:dopełniacz>, PESEL <PESEL_1>, konto <IBAN_1>, mail <EMAIL_1>.

answer = "Korekta dla <OSOBA_1:dopełniacz> jest gotowa. Klient: <OSOBA_1>"  # tak odpowiedział model
print(Anonymizer.restore(answer, result.mapping))
# Korekta dla Jana Kowalskiego jest gotowa. Klient: Jan Kowalski
```

Model widzi wyłącznie `<OSOBA_1>`: z przypadkiem po dwukropku tam, gdzie tekst odmienił imię
i nazwisko, a sam token tam, gdzie stoją w mianowniku. Mapowanie, które zamienia ten token
z powrotem na imię i nazwisko, nigdy nie opuszcza twojego procesu. `anonymize_sync` działa w skryptach, widokach Django
i Flaska, zadaniach Celery i notatnikach; w kodzie asynchronicznym `await anonymizer.anonymize(...)`
wykonuje tę samą pracę w wątku roboczym.

## Co chroni, a czego nie

PolAnon maskuje dane osobowe i sekrety na twoim komputerze, dla każdego, kto wysyła do modelu
językowego dokumenty, rozmowy albo wywołania agenta: dostawca dostaje tokeny, a odpowiedź jest
przywracana lokalnie. To pseudonimizacja, a nie anonimizacja: kto ma mapowanie, może ją cofnąć.

| Gdzie są dowody | W skrócie |
|---|---|
| Skuteczność | Z 5255 wartości w [publicznych polskich danych, na których nie był strojony](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#on-data-polanon-was-never-tuned-on), zamaskowane w całości: 60% samymi regułami, 77% z modelem spaCy, 96% z arbitrem i sędzią; Presidio 66% |
| Testy i próby obejścia | Pierwsze wyniki na tekstach modelu językowego, który nie widział reguł, z modelem spaCy: [189 z 256](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#numbers-of-people-cards-meters-and-other-countries), [146 z 172](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#claims-cards-plates-and-streets-without-a-number), [279 z 322](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#company-paperwork-and-papers-from-abroad) i [213 z 278](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#letters-chats-reports-and-the-numbers-of-trade) wartości. [CI](https://github.com/boromat/polanon/blob/main/.github/workflows/ci.yml) uruchamia testy na Linuksie i Windowsie |
| Użycie w praktyce | [Trzy aplikacje](#kto-korzysta-z-polanon), które na nim działają, i [bramka](#bramka-dla-każdego-narzędzia-zgodnego-z-api-openai) dla narzędzi, których nie piszesz samodzielnie; w [dziewięciu zmyślonych wywołaniach agenta AI](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#an-ai-agents-calls) z modelem spaCy wyciekły 2 z 284 oznaczonych wystąpień |
| Powtórzenie i ponowne użycie | 68 zmyślonych [tekstów](https://github.com/boromat/polanon/tree/main/benchmarks/samples) z [adnotacjami](https://github.com/boromat/polanon/tree/main/benchmarks/gold), [skrypty](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#running-it), [przykłady do uruchomienia](#przykłady-do-uruchomienia); licencja MIT |
| Ograniczenia | [Model zagrożeń](https://github.com/boromat/polanon/blob/main/docs/THREAT_MODEL.md#what-is-not-protected) i to, [czego benchmark nie dowodzi](https://github.com/boromat/polanon/blob/main/benchmarks/README.md) |

**Chronione.** Klucze API i tokeny w znanych formatach, także doklejone do nazwy znakiem „_” albo
zapisane w kawałkach łączonych znakiem „+”; klucze i tokeny nazwane słowami albo etykietą; tokeny
JWT, podpisane i niepodpisane; klucze prywatne; hasła po etykiecie. Karty płatnicze i numery IBAN
z poprawną sumą kontrolną, adresy IPv4 i IPv6, adresy e-mail, polskie i międzynarodowe numery
telefonów, północnoamerykańskie także bez etykiety. PESEL, NIP, REGON i polskie dowody osobiste oraz
krajowe numery z innych państw po ich etykiecie. Polskie imiona z listy razem z nazwiskami, a z modelem
spaCy także inne osoby, miejsca i organizacje w polskim tekście. Sekwencje ucieczki, encje HTML i znaki
zerowej szerokości w środku wartości jej nie ukryją. Cała lista jest w rozdziale
[Co wykrywa](#co-wykrywa).

**Niechronione.** Sekrety rozdzielone spacjami albo końcami wierszy; sekrety zapisane od tyłu albo
w base64, bez etykiety; numery z błędną sumą kontrolną i bez etykiety; nazwy, których nie zna żadna
reguła ani model; osoby rozpoznawalne tylko z kontekstu. Obrazy: bramka domyślnie je odrzuca, a OCR,
z dodatkiem `ocr`, czyta tylko [dokumenty](#dokumenty-pdf-docx-xlsx-i-skany). Celowo zostają czytelne:
daty inne niż daty urodzenia, numery faktur, maski podsieci, 127.0.0.1 i 0.0.0.0, adresy zarezerwowane
dla dokumentacji (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24), numery z samych zer bez etykiety
i numery wersji zapisane jako wersje, „v1.2.3”. PolAnon nie zezwala na wywołania narzędzi przez agenta
ani ich nie blokuje: bramka wstawia prawdziwe wartości z powrotem do argumentów narzędzia, a o tym,
dokąd narzędzie je potem wyśle, decyduje aplikacja.

**Wypróbuj.** `pip install polanon`, a potem, na zmyślonych danych:

```console
$ polanon "Jan Kowalski, PESEL 50810112354, jan.kowalski@example.com"
<OSOBA_1>, PESEL <PESEL_1>, <EMAIL_1>
{
  "<OSOBA_1>": "Jan Kowalski",
  "<PESEL_1>": "50810112354",
  "<EMAIL_1>": "jan.kowalski@example.com"
}
```

**Jako jedna funkcja**, [`examples/redact_offline.py`](https://github.com/boromat/polanon/blob/main/examples/redact_offline.py):
same reguły, bez pobierania modelu, gotowe po sekundzie lub dwóch:

```python
from polanon import mask


def redact(text: str) -> str:
    return mask(text, with_ner=False).anonymized


redact("Jan Kowalski, PESEL 50810112354")  # "<OSOBA_1>, PESEL <PESEL_1>"
```

**Powtórz z klonu repozytorium.** `pip install -e ".[dev,ner]"`
i `python -m spacy download pl_core_news_md`, a potem `pytest` dla testów,
`python benchmarks/run.py --ner` dla przykładowych dokumentów, `python benchmarks/run_agent.py --ner`
dla wywołań agenta i `python benchmarks/run_external.py` dla danych publicznych, które skrypt pobiera.
Presidio i sędzia wymagają [kilku poleceń więcej](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#running-it).

## Szybki start

Trzy kroki. Wystarczy zainstalować `polanon`, bez klucza i bez sieci. Wszystkie dane są zmyślone.

**1. Zobacz, jak działa.** `pip install polanon`, a potem w terminalu. Zamaskowany tekst trafia na
stdout, a mapowanie, które cofa maskowanie, na stderr:

```console
$ polanon "Jan Kowalski, PESEL 50810112354"
<OSOBA_1>, PESEL <PESEL_1>
{
  "<OSOBA_1>": "Jan Kowalski",
  "<PESEL_1>": "50810112354"
}
```

**2. Zamaskuj rozmowę.** Przekazuj mapowanie każdego wyniku do następnego wywołania, żeby osoba
zachowała jeden token. Model widzi same tokeny, a odpowiedź wraca z nazwiskami, w przypadku, o który
poprosił:

```python
from polanon import Anonymizer, default_guards

anonymizer = Anonymizer(default_guards(with_ner=False))

first = anonymizer.anonymize_sync("Jan Kowalski, PESEL 50810112354, prosi o fakturę.")
print(first.anonymized)
# <OSOBA_1>, PESEL <PESEL_1>, prosi o fakturę.

# Następna wiadomość tej samej rozmowy, z mapowaniem poprzedniej.
second = anonymizer.anonymize_sync(
    "Odpisz Janowi Kowalskiemu, że Anna Nowak ją wysłała.", first.mapping
)
print(second.anonymized)
# Odpisz <OSOBA_1:celownik>, że <OSOBA_2> ją wysłała.

answer = "Szanowny Panie <OSOBA_1:wołacz>, fakturę wysłała <OSOBA_2>."  # tak odpowiedział model
print(Anonymizer.restore(answer, second.mapping))
# Szanowny Panie Janie Kowalski, fakturę wysłała Anna Nowak.
```

**3. Zobacz całą turę z narzędziem.** Z klonu tego repozytorium, z atrapą w miejscu modelu:
[`examples/tools_offline.py`](https://github.com/boromat/polanon/blob/main/examples/tools_offline.py)
wypisuje, co dostał model, a co widzi czytelnik.

```bash
python examples/tools_offline.py
```

```text
What the model received:
  user: Czy <OSOBA_1>, PESEL <PESEL_1>, zapłacił fakturę? Odpisz mu krótko.
  assistant: {'name': 'find_invoice', 'arguments': '{"pesel": "<PESEL_1>"}'}
  tool: {"klient": "<OSOBA_1>", "email": "<EMAIL_1>", "opiekun": "<OSOBA_2>", "kwota": 1230.5, "zaplacona": true}
What the reader gets:
  Szanowny Panie Janie Kowalski, faktura na 1230.5 zł jest zapłacona. W razie pytań proszę pisać do Anny Nowak.
```

| Co dalej | Gdzie |
|---|---|
| Co chroni, gdzie są dowody i jakie są ograniczenia | [Co chroni, a czego nie](#co-chroni-a-czego-nie) |
| Miejsca oraz nazwy, których nie wychwyci żadna reguła | dodatek `ner`, w rozdziale [Instalacja](#instalacja) |
| Claude, GPT albo model lokalny, strumieniowo | [Z Claude'em, GPT albo modelem lokalnym](#z-claudeem-gpt-albo-modelem-lokalnym) |
| Skrypt dla twojego przypadku | [Przykłady do uruchomienia](#przykłady-do-uruchomienia) |
| Rozmowy z narzędziami | [Tura rozmowy z narzędziami](#tura-rozmowy-z-narzędziami) |
| Narzędzie, którego nie piszesz samodzielnie | [bramka](#bramka-dla-każdego-narzędzia-zgodnego-z-api-openai) |
| Pliki PDF, Word i Excel | [Dokumenty](#dokumenty-pdf-docx-xlsx-i-skany) |
| Co jest maskowane i jak to zmienić | [Wszystkie typy](#wszystkie-typy), [Co maskować](#co-maskować) |
| Wartość własnego rodzaju | [Dodawanie detektora](#dodawanie-detektora) |
| Przed czym nie chroni | [Zanim zaczniesz na tym polegać](#zanim-zaczniesz-na-tym-polegać) |

### Jeden tekst, jedno wywołanie

Do jednego tekstu z ustawieniami domyślnymi wystarczy `mask`, bez `Anonymizer`, a wynik sam
przywraca dane w odpowiedzi:

```python
from polanon import mask, restore

result = mask("Jan Kowalski prosi o fakturę.", with_ner=False)
print(result.anonymized)
# <OSOBA_1> prosi o fakturę.
print(result.restore("Faktura dla <OSOBA_1:dopełniacz> jest gotowa."))
# Faktura dla Jana Kowalskiego jest gotowa.
print(restore("Dzień dobry <OSOBA_1>", result.mapping))  # to samo, z zachowanego mapowania
# Dzień dobry Jan Kowalski
```

Samo `mask(text)` czyta tekst także modelem spaCy, a gdy nie jest on zainstalowany, zgłasza
`NerModelUnavailableError`, zamiast bez słowa zamaskować mniej; `with_ner=False` używa samych reguł.
Detektory powstają raz i zostają na czas życia procesu. Z następnym tekstem rozmowy przekaż
`result.mapping` jako drugi argument. Do każdego innego ustawienia zbuduj `Anonymizer`: bez
detektorów `Anonymizer()` bierze `default_guards()`. Do adnotacji typów `polanon` eksportuje `Mode`,
`Institutions`, `UnknownBlocks` i `JudgeFallback`, czyli wartości, które przyjmują `mode`,
`institutions`, `unknown_blocks` i `judge_fallback`.

### Gdy działa inaczej, niż oczekujesz

| Co widzisz | Dlaczego i co zrobić |
|---|---|
| Nazwisko albo miejscowość zostaje czytelna | Reguły znają imiona z listy i wartości stojące przy etykiecie. Dodaj model przez `default_guards()` albo `--ner`, albo podaj słowo wprost: `default_guards(denylist=["Zorza"])` |
| `NerModelUnavailableError` | Brakuje modelu spaCy. Wykonaj dwa polecenia z komunikatu albo użyj `with_ner=False` |
| „Facebook” albo inna publiczna nazwa zmienia się w token | `Anonymizer(guards, allowlist=WELL_KNOWN_NAMES)` albo własna lista |
| Daty zostają czytelne | Tak jest domyślnie, poza datami urodzenia: `enabled=DEFAULT_ENABLED \| {"DATE"}` |
| Numer faktury albo zamówienia zostaje czytelny | Tak jest domyślnie: `enabled=DEFAULT_ENABLED \| {"BUSINESS_DOCUMENT"}` |
| Wartość z pliku JSON wraca jako `\u017baneta` albo z `\"` w środku | `mask_file` trzyma ją tak, jak zapisał ją plik, dla kopii przywracanej w całości. Zamaskuj zamiast tego rekordy: `anonymizer.turn().mask_data(json.loads(text))` |
| W przywróconej odpowiedzi został `<OSOBA_2>` | Mapowanie pochodzi z wcześniejszego wywołania albo model zmyślił token: przywracaj ostatnim `result.mapping` i zobacz `anonymizer.sweep` |
| Dwie osoby dostają ten sam `<OSOBA_1>` | Każde wywołanie zaczęło od nowa: przekaż `result.mapping` do następnego |
| `anonymize_sync` odrzuca anonimizator z sędzią | Sędzia jest asynchroniczny: `await anonymizer.anonymize(text)` |
| `MaskingUnavailableError` | Maskowanie zawiodło, więc nic nie wysyłaj. Komunikat podaje strażnika, który zawiódł, i wiersz kodu |
| Bramka odrzuca wywołanie z obrazem | Nie umie go zamaskować: `--drop-unsupported` pomija obrazy |
| Bramka startuje, a każde wywołanie kończy się błędem 404 od dostawcy | Większość dostawców wymaga `/v1` na końcu `--upstream` |

## Po co kolejna biblioteka do danych osobowych

Narzędzia ogólnego przeznaczenia powstają z myślą o języku angielskim. Polskie dane wymagają trzech
rzeczy, których te narzędzia nie zapewniają od razu po instalacji:

- **Sumy kontrolne.** PESEL, NIP, REGON, numer dowodu osobistego, IBAN czy numer karty płatniczej
  jest walidowany, a nie tylko dopasowywany do wzorca: suma kontrolna odrzuca większość przypadkowych
  ciągów cyfr (w przypadku PESEL-u, razem z datą urodzenia, około 98% z nich), a prawidłowy numer
  jest zawsze akceptowany. Numery KRS, które nie mają publicznej sumy kontrolnej, oraz paszporty też
  są rozpoznawane, gdy występują obok swojej etykiety. Jedenaście cyfr tuż po słowie PESEL jest
  maskowanych nawet z literówką. PESEL, który stracił zera na początku, tak jak zostawia go Excel,
  jest maskowany po tym słowie i pod nim w tabeli; dziesięć cyfr bez takiego słowa jest maskowanych,
  gdy dają datę urodzenia z lat 2000-2009, nie są NIP-em i nic nie mówi, że numerują coś innego,
  na przykład „nr zamówienia” albo „zł”.
- **Siedem przypadków gramatycznych.** „Jan Kowalski”, „Jana Kowalskiego” i „z Janem Kowalskim” to
  ta sama osoba. Polskie imiona są rozpoznawane w każdym z nich, także pisane małymi literami i bez
  polskich znaków, razem z nazwiskiem, które się z nimi zgadza, bez żadnego modelu językowego.
- **Polskie etykiety w modelach.** Polskie modele spaCy oznaczają osoby jako `persName`, a nie
  `PERSON`. Pipeline skonfigurowany dla angielskich etykiet nie znajduje żadnych imion ani nazwisk
  i w żaden sposób o tym nie informuje.

Radzi sobie też z zagranicznymi fakturami: numery VAT z UE, Wielkiej Brytanii i Szwajcarii, numery
rejestrowe spółek, Bankgiro, Plusgiro i sort code, międzynarodowe numery telefonów, adresy i kody
pocztowe.

## Na tle innych

<p align="center"><img src="https://raw.githubusercontent.com/boromat/polanon/main/docs/comparison.pl.svg" alt="polanon i Presidio na polskich danych, na których polanon nie był strojony: wartości zamaskowane w całości, fałszywe alarmy, rodzaje danych i osoby w prawdziwych tekstach"></p>

|  | polanon | [Presidio](https://github.com/data-privacy-stack/presidio) | [pii-veil](https://pypi.org/project/pii-veil/) | [piimask](https://pypi.org/project/piimask/) |
|---|---|---|---|---|
| Przywracanie danych w odpowiedzi modelu | Tak, ze stabilnych tokenów takich jak `<OSOBA_1>`, także strumieniowo | Nie jest wbudowane: jego deanonymizer odszyfrowuje fragmenty na znanych pozycjach; dokumentacja zawiera przykład, który przywraca dane w odpowiedzi LLM | Tak, ze stabilnych tokenów i zapisanego mapowania | Tak, ze stabilnych tokenów |
| Polskie identyfikatory z sumą kontrolną | PESEL, NIP, REGON, dowód osobisty, IBAN, karty płatnicze | PESEL; IBAN i karty płatnicze w wersji ogólnej | PESEL, NIP, REGON, IBAN, karty płatnicze; dowód osobisty i paszport tylko według wzorca | Brak; IBAN i karty płatnicze w wersji ogólnej |
| Polskie imiona i nazwiska w każdym przypadku gramatycznym | Dla imion z listy i zgodnych z nimi nazwisk, bez modelu językowego; resztę dokłada spaCy | Z polskim modelem spaCy i zmapowaną etykietą `persName` | Nie są wykrywane | Nie są wykrywane; jego README sugeruje dodanie modelu NER |
| Czego potrzebuje rdzeń | Niczego poza biblioteką standardową | spaCy, numpy, pydantic i kilku innych pakietów; modelu językowego tylko do imion i nazwisk oraz miejsc | pii-core i typer | Niczego poza biblioteką standardową |
| Na polskich danych, na których żadne nie było strojone ([OpenPII, KPWr](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#on-data-polanon-was-never-tuned-on)) | 77% z 5255 wartości zamaskowanych w całości z `pl_core_news_md`, 282 fałszywe alarmy; z [arbitrem](#więcej-nazw-arbiter) 81% przy 260; z arbitrem i [jej sędzią](#druga-opinia-sędzia) 96% przy 274; 90% osób w prawdziwych tekstach, 98% z arbitrem i sędzią | 66%, 2640 fałszywych alarmów; 90% osób (presidio-analyzer 2.2.366, ten sam model) | Nie mierzono | Nie mierzono |
| Na własnych [przykładowych dokumentach](https://github.com/boromat/polanon/blob/main/benchmarks/README.md) biblioteki polanon, na których była strojona | 99% zamaskowanych w całości z `pl_core_news_md`, 96% przy samych regułach | 67% z tym samym modelem | Nie mierzono | Nie mierzono |
| Licencja | MIT | MIT | Apache-2.0 | MIT |

Porównanie na podstawie własnej dokumentacji i kodu źródłowego każdego z projektów, stan na
3 listopada 2026 r.; pomiary z 17 listopada 2026 r., powtórzone 30 grudnia 2026 r. dla polanonu
po wydaniu 0.6.0, z jego sędzią. Uruchomiono tylko Presidio, skryptami z `benchmarks/`.
Trzynaście własnych dokumentów biblioteki polanon nie jest neutralnym terenem:
napisał je jej autor i dostrajał na nich reguły, a Presidio dostał tylko polski model, także do
trzech faktur z zagranicy. Neutralne są polskie wiersze OpenPII od ai4privacy i KPWr od CLARIN-PL:
na mierzonych częściach polanon nigdy nie był strojony, a różnica maleje tam do jedenastu punktów
i ponad dziewięciu razy mniej fałszywych alarmów, z remisem na osobach, gdzie pracuje ten sam model spaCy.
Presidio wygrywa na losowych kodach bez etykiety, które czyta wzorcami o niskiej pewności,
oznaczającymi też kody produktów i numery zamówień. Własny sędzia polanon, model czytający
zamaskowany tekst na twoim komputerze, rozpoznaje takie kody po kontekście: z arbitrem i sędzią
polanon maskuje 96% tych wartości przy 274 fałszywych alarmach i 98% osób, kosztem ok. 1,3 s więcej
na tekst na sześciu rdzeniach CPU. Każde z tych narzędzi ma swoje miejsce. Presidio
służy do wielu języków, danych ustrukturyzowanych i integracji z Azure, pii-veil do polskich
identyfikatorów na licencji Apache-2.0, gdy imiona i nazwiska nie mają znaczenia, a piimask do
identyfikatorów niezależnych od języka (e-mail, numery telefonów, karty płatnicze, IBAN, adresy IP,
adresy URL) i amerykańskich numerów ubezpieczenia społecznego, ze strategiami podstawiania
fałszywych wartości, haszowania i częściowego maskowania oraz zaszyfrowanym sejfem. polanon jest dla
polskiego tekstu wysyłanego do modelu, gdy imiona i nazwiska w nim zawarte oraz przywrócona
odpowiedź liczą się tak samo jak numery.

## Instalacja

| Czego potrzebujesz | Co zainstalować |
|---|---|
| Identyfikatory, dane kontaktowe, sekrety, polskie imiona i nazwiska, nazwy firm rozpoznawane po formie prawnej | `pip install polanon` |
| Dodatkowo miejsca oraz imiona, nazwiska i organizacje, których nie wychwyci żadna reguła | `pip install "polanon[ner]"`, a potem `python -m spacy download pl_core_news_md` |
| Więcej osób i miejsc, z FastPDN obok modelu spaCy ([arbiter](#więcej-nazw-arbiter)) | `pip install "polanon[arbiter]"`, model spaCy, a potem raz `python -m polanon.fastpdn` |
| Sędziowie etapu 2 ([własny sędzia polanon](#druga-opinia-sędzia) w llama.cpp albo inny model) | `pip install "polanon[judge]"` |
| Mapowanie w [pliku klucza](#przechowywanie-mapowania-plik-klucza-i-raport) zaszyfrowanym hasłem | `pip install "polanon[keyfile]"` |
| Komponenty do potoków [Haystacka 3](#z-haystackiem) | `pip install "polanon[haystack]"` |
| [Bramka](#bramka-dla-każdego-narzędzia-zgodnego-z-api-openai) dla narzędzi korzystających z API OpenAI | `pip install "polanon[gateway,ner]"` |
| Tekst z plików PDF, DOCX i XLSX oraz ich [zamaskowane kopie](#dokumenty-pdf-docx-xlsx-i-skany) | `pip install "polanon[docs]"` |
| Do tego skany i zdjęcia, odczytywane przez OCR | `pip install "polanon[docs,ocr]"` oraz tesseract z polskimi danymi |
| PDF z wartościami [zaczernionymi na trwałe](#trwałe-zaczernienie) | `pip install "polanon[blackout]"`, a do skanów także `ocr` z tesseractem |
| Bramka jako obraz Dockera, z modelem spaCy w środku | `docker pull ghcr.io/boromat/polanon-gateway:0.7` |

Następnie użyj `default_guards()` z modelem albo `default_guards(with_ner=False)` bez niego.
Inny model spaCy to kwestia jednego argumentu: `default_guards(spacy_model="pl_core_news_lg")`, albo
katalog modelu jako `str` lub `Path`. `with_ner` równe None albo będące tekstem, jak z ustawienia,
którego nikt nie wczytał, to `TypeError`, a nie ciche `False`.
Działają też nazwy pakietów skopiowane z pip (`pl-core-news-lg`). Model z lokalnego katalogu można
podać jako ścieżkę; katalog musi zawierać `meta.json` i `config.cfg`. Brak pakietu albo katalogu
z modelem jest zgłaszany już przy budowaniu detektorów, a sam model ładuje się przy pierwszym użyciu.
Zainstalowany pakiet modelu ma pierwszeństwo przed lokalną ścieżką o tej samej nazwie.

## Aktualizacja do 0.5

0.5 domyślnie maskuje więcej, zostawia czytelne nazwy sądów i urzędów, a samo nazwisko zapisuje
tokenem jego osoby. Poza tym API się nie zmieniło.

- **Sześć nowych typów, włączonych domyślnie**: księgi wieczyste `<KW_1>`, działki ewidencyjne
  `<DZIALKA_1>`, sygnatury `<SYGNATURA_1>` (sądowe, komornicze, także bez „sygn.”,
  prokuratorskie i numery aktów notarialnych), współrzędne GPS `<GPS_1>`, numery faktur KSeF
  `<KSEF_1>` i znaki spraw urzędów `<ZNAK_SPRAWY_1>`. Wybrany typ wyłącza się przez `enabled=`, jak
  każdy inny, albo przez `--skip` w wierszu poleceń i w bramce. Ich etykiety są teraz wbudowane,
  więc typ własnego detektora nazwany `KW`, `DZIALKA`, `SYGNATURA`, `GPS`, `KSEF` albo
  `ZNAK_SPRAWY` zostanie odrzucony: trzeba go przemianować.
- **Nazwy sądów, prokuratur i urzędów zostają czytelne**: „Sąd Rejonowy w `<MIEJSCE_1>`, I Wydział
  Cywilny” zamiast „`<FIRMA_1>`, `<FIRMA_2>`”. Miejscowość w nazwie zostaje zamaskowana;
  `Anonymizer(institutions="readable_with_town")` zostawia czytelną także ją, a
  `institutions="masked"`, w wierszu poleceń i w bramce `--institutions masked`, maskuje całą nazwę,
  jak 0.4.
- **Samo nazwisko zachowuje token swojej osoby**: „Kowalskiemu” po „Jan Kowalski” wychodzi jako
  `<OSOBA_1:nazwisko:celownik>`, a nie jako druga osoba. Rozumie to każde przywracanie. Kod, który
  czyta zamaskowany tekst własnym wzorcem tokenu, powinien użyć `CASED_TOKEN_PATTERN`, który ma
  teraz na to grupę `part`.
- **Stałe tokeny są takie jak w 0.4**, więc klucz i tokeny, które dał, zachowują znaczenie. Indeks
  zbudowany na 0.4 ma jednak sądy jako tokeny, a nowe typy jawnie, podczas gdy 0.5 maskuje pytanie
  odwrotnie: trzeba go przebudować albo do tego czasu maskować z `institutions="masked"`.
- Obraz Dockera z bramką przechodzi na tag `0.5`; `0.4` zostaje na 0.4.8.

## Z wiersza poleceń

Tekst jest czytany z argumentów, z pliku podanego w `--file` albo ze standardowego wejścia.
Zamaskowany tekst trafia na stdout, a mapowanie na stderr albo do pliku podanego w `--mapping`:

```bash
polanon --version  # wypisuje zainstalowaną wersję
polanon "Jan Kowalski, PESEL 50810112354"
polanon --file umowa.txt --ner --mapping mapping.json > masked.txt
cat umowa.txt | polanon --ner > masked.txt 2> mapping.json
polanon --restore --mapping mapping.json --file answer.txt  # przywrócona odpowiedź modelu
polanon --json "Jan Kowalski, PESEL 50810112354"  # {"text": "...", "mapping": {...}}
polanon --file umowa.docx --out umowa-zamaskowana.docx --mapping mapping.json  # zamaskowana kopia
polanon --restore --file answer.docx --out answer-restored.docx --mapping mapping.json  # przywrócony plik
polanon --file umowa.pdf --out umowa-zaczerniona.pdf --blackout  # czarne pola, nic do przywrócenia
polanon --ner --institutions masked --file pismo.txt  # sądy i urzędy także zamaskowane
polanon --skip GPS --skip KW --file pismo.txt  # współrzędne GPS i księgi wieczyste zostają jawne
```

Tekst podany jako argument służy do wypróbowania polecenia: inni użytkownicy komputera widzą
argumenty na liście procesów, a powłoka zapisuje je w swojej historii. Prawdziwe dane podawaj przez
`--file` albo potokiem. Nazwa pliku podana bez `--file` jest odrzucana: zamaskowana zostałaby ona,
a nie to, co jest w pliku.

`--restore` wstawia oryginały z powrotem do zamaskowanego tekstu, na przykład odpowiedzi modelu,
z mapowaniem zapisanym przez `--mapping`, także osobę w innym przypadku; token, którego mapowanie
nie zna, zostaje bez zmian. Z `--out` zapisuje zamiast tego
[przywrócony plik](#dokumenty-pdf-docx-xlsx-i-skany) w jego własnym formacie. `--json` wypisuje zamiast tego jeden obiekt JSON na stdout, dla
skryptów: tekst, a także mapowanie, chyba że trafia do pliku z `--mapping` albo `--save-key`.
`--save-key` zapisuje mapowanie w pliku zaszyfrowanym hasłem, `--key` odczytuje je z takiego
pliku, żeby nim przywracać albo zamaskować kolejny dokument tej samej sprawy tymi samymi tokenami,
a `--report` zapisuje, co zostało zastąpione: zobacz
[Przechowywanie mapowania](#przechowywanie-mapowania-plik-klucza-i-raport).

Nazwy sądów, prokuratur i urzędów zostają czytelne poza miejscowością, która zostaje zamaskowana
jako miejsce, tak jak opisuje [Nazwy, które mają zostać czytelne](#nazwy-które-mają-zostać-czytelne).
`--institutions readable_with_town` zostawia czytelną także miejscowość, a `--institutions masked`
maskuje te nazwy jak każdą organizację, tak jak wcześniejsze wersje; to model spaCy rozpoznaje
taką nazwę jako organizację, więc różnicę widać z `--ner`. `--skip TYP` zostawia jeden typ
niezamaskowany, podany tak jak w [`ENTITY_TYPES`](#co-maskować), na przykład `COORDINATES`, albo
etykietą jego tokenów, `GPS`, małymi lub wielkimi literami. Można go podać wiele razy i odejmuje
typy od tych maskowanych domyślnie, więc `DATE` dalej jest wyłączone; każdy inny typ jest
maskowany jak dotąd, a nazwa, która nie jest typem, jest odrzucana razem z listą tych, które nimi
są.

Niezerowy kod wyjścia oznacza, że coś poszło nie tak, a komunikat na stderr wyjaśnia, co. `--file`
sam czyta bajty pliku i odróżnia od siebie UTF-8, UTF-16 (tak zapisuje Windows PowerShell 5.1
przy `>`) i cp1250; tekst, którego nie da się jednoznacznie zdekodować, jest odrzucany, zamiast być
maskowany po omacku. `--ner --paranoid` maskuje każdą nazwę, którą znajdzie model, także
w angielskim tekście i w kodzie, tak jak [`mode="paranoid"`](#co-maskować).

W systemie Windows zamiast potoków i przekierowań lepiej używać `--file` i `--mapping`. Windows
PowerShell 5.1 przekodowuje tekst przekazywany potokiem do programu na ASCII, więc polskie litery
docierają jako `?`, a zniekształcone imię i nazwisko nie zostaje rozpoznane; do tego jego `2>`
opakowuje stderr w rekordy błędów. Jeśli mimo to używasz potoku, najpierw wykonaj
`$OutputEncoding = [System.Text.UTF8Encoding]::new($false)`; w `cmd.exe` wykonaj `chcp 65001`.

### Wszystkie opcje

| Opcja | Co robi |
|---|---|
| `TEXT` | tekst do zamaskowania; bez niego i bez `--file` standardowe wejście |
| `--file PATH` | czyta tekst z pliku; wiele razy z `--out` |
| `--out PATH` | zapisuje zamaskowaną kopię pliku w jego formacie albo, z `--restore`, plik z oryginałami; przy kilku `--file` to katalog na nie |
| `--neutral-names PATH` | nazywa kopie `dokument-1.docx`, `dokument-2.txt`, a nazwy oryginałów zapisuje w tym pliku; z `--restore` przywraca je |
| `--blackout` | robi z kopii `--out` pliku PDF albo obrazu taką, której [nie da się cofnąć](#trwałe-zaczernienie): obrazy stron z wartościami zamalowanymi na czarno |
| `--mapping PATH` | zapisuje mapowanie do tego pliku zamiast na stderr; z `--restore` czyta je stamtąd |
| `--restore` | wstawia oryginały do zamaskowanego tekstu, z `--mapping` albo `--key` |
| `--save-key PATH` | zapisuje mapowanie w pliku klucza zaszyfrowanym hasłem |
| `--key PATH` | czyta mapowanie z pliku klucza, żeby przywracać albo maskować kolejny dokument sprawy |
| `--report PATH` | zapisuje, co zostało zastąpione, jako CSV albo JSON dla nazwy z końcówką `.json` |
| `--report-without-originals` | pomija oryginały w raporcie |
| `--json` | wypisuje na stdout jeden obiekt JSON: tekst i mapowanie |
| `--ner` | wczytuje też model spaCy, dla miejsc i większej liczby nazw |
| `--spacy-model NAME` | model wczytywany przez `--ner`; domyślnie `pl_core_news_md`; bez `--ner` odrzucana |
| `--paranoid` | z `--ner` maskuje każdą nazwę, którą znajdzie model |
| `--institutions MODE` | nazwy sądów i urzędów: `readable` (domyślnie), `readable_with_town` albo `masked` |
| `--skip TYPE` | zostawia typ niezamaskowany, po nazwie albo etykiecie tokenu; wiele razy |
| `--version` | wypisuje wersję |
| `--help` | wypisuje opcje |

Kod wyjścia to 0, gdy wszystko się udało, 2 przy złej opcji albo pliku, którego nie da się odczytać,
i 3, gdy brakuje czegoś, o co poproszono; stderr mówi czego i co zrobić. Kod 4 oznacza, że
`--restore` zapisał plik z `--out`, ale zostały w nim tokeny, które wypisuje stderr. `--save-key` i `--key` biorą
hasło z `POLANON_KEY_PASSWORD` albo o nie pytają.

## Dokumenty: PDF, DOCX, XLSX i skany

Z dodatkiem `docs` moduł `polanon.docs` czyta dokumenty jako tekst dla modelu i zapisuje ich
zamaskowane kopie w ich własnym formacie:

```python
from polanon import Anonymizer, default_guards
from polanon.docs import extract_text, mask_file, mask_files

anonymizer = Anonymizer(default_guards(with_ner=False))

text = extract_text("umowa.pdf")  # zwykły tekst, ucięty po 200 000 znaków
text = extract_text("umowa.pdf", max_chars=None)  # cały

result = mask_file("umowa.docx", "umowa-zamaskowana.docx", anonymizer)
result.mapping  # {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": "50810112354", ...}

# Pliki jednej sprawy z jednym mapowaniem: osoba ma ten sam token we wszystkich.
mapping = mask_files(["umowa.docx", "aneks.pdf", "klienci.xlsx"], "zamaskowane", anonymizer)
```

`Anonymizer` ma obie także jako metody, bez importu z `polanon.docs`:
`anonymizer.mask_file("umowa.docx", "umowa-zamaskowana.docx")` oraz
`anonymizer.mask_files(paths, "zamaskowane")`. Każda przyjmuje dalej `mapping`, od którego ma zacząć.

W wierszu poleceń `--file` czyta dokument jako tekst, a `--out` zapisuje zamiast tego jego
zamaskowaną kopię; przy kilku `--file` `--out` to katalog na kopie, maskowane jednym mapowaniem.
[`--save-key` i `--report`](#przechowywanie-mapowania-plik-klucza-i-raport) biorą to jedno
mapowanie dla całej sprawy, a raport liczy tokeny we wszystkich kopiach:

```bash
polanon --file umowa.docx  # zamaskowany tekst na stdout, jak dla pliku .txt
polanon --file umowa.docx --out umowa-zamaskowana.docx --mapping mapping.json
polanon --file umowa.docx --file aneks.pdf --file klienci.xlsx --out zamaskowane \
    --save-key sprawa.key --report sprawa.csv
```

| Plik | Jego zamaskowana kopia |
|---|---|
| DOCX | Plik DOCX z formatowaniem. Tabela jest czytana razem z nagłówkami, więc samo nazwisko albo miasto w komórce jest maskowane pod swoim. Wartość rozpięta na kilku fragmentach (runach) trafia do pierwszego z nich, z jego formatowaniem, a pozostałe tracą ten tekst. Maskowany jest każdy tekst w pliku, także to, co Word przechowuje, choć tego nie pokazuje: tekst usunięty przy śledzeniu zmian, kody pól, adresy linków, listy formularza, SmartArt, wykresy, znaki wodne, właściwości. Osadzone pliki, formanty, podpisy, miniatura i źródło korespondencji seryjnej są pomijane. Plik z częścią, którą Word pokazuje, a biblioteka nie umie jej przeczytać (`altChunk`), albo z DTD jest odrzucany z `MaskingUnavailableError`, a „Dokument Strict Open XML” jako `unreadable`: zapisz go najpierw jako zwykły DOCX. |
| XLSX, XLSM | Skoroszyt maskowany komórka po komórce jednym mapowaniem. Liczba i data są czytane tak, jak pokazuje je Excel, więc maskowany jest PESEL zapisany jako liczba, także bez zgubionego zera, i data urodzenia obok etykiety albo pod nagłówkiem. Formuła zachowuje kod; maskowany jest tekst w jej cudzysłowach, liczby od ośmiu cyfr i data urodzenia, także wartość, którą formuła składa z kawałków albo wylicza, `"508"&"101"&"12354"`, `PODSTAW("508-101-12354";"-";"")`. Jej ostatni wynik zostaje dla programów, które czytają kopię, chyba że policzono go z zamaskowanej komórki: `=LEWY(A1;3)` zdradziłby kawałek nazwiska, więc taki wynik znika, i to z każdej komórki, którą wypełnia formuła tablicowa, aż Excel otworzy kopię i policzy go od nowa. Maskowane są też filtry, listy rozwijane, formatowanie warunkowe, scenariusze, arkusze wykresów, komentarze i linki, a także nazwy arkuszy, tabel, kolumn i komórek, za którymi idą formuły. **Kopia pliku .xlsm nie ma makr, formantów ani wstążki, a żadna kopia nie ma kształtów i pól tekstowych;** mówi o tym ostrzeżenie w logu. „Arkusz Strict Open XML” jest odrzucany jako `unreadable`. |
| TXT, MD, LOG, JSON, CSV, TSV | Ten sam plik w UTF-8, zamaskowany jak tekst; CSV komórka po komórce, z jego separatorem. JSON zostaje poprawny: zamaskowana liczba staje się tekstem, `"<PESEL_1>"`, także w pliku z osobnym rekordem w każdym wierszu. Mapowanie trzyma wartość tak, jak zapisał ją plik, razem z sekwencjami ucieczki, więc przywracaj kopię w całości; dla odpowiedzi pisanej zdaniami zobacz [`json_offline.py`](https://github.com/boromat/polanon/blob/main/examples/json_offline.py). PESEL, który stracił zero, jest maskowany w CSV i JSON tak samo jak w skoroszycie, a w pozostałych plikach tak jak w każdym tekście. |
| PDF oraz obrazy przez OCR | Tekst, `.txt` albo `.docx`: układ strony nie jest odtwarzany. Wyrazy podzielone na końcu wiersza są łączone, a dwie kolumny czytane jedna po drugiej. Pola formularza i notatki na stronie stoją po jej tekście. |

Każdy plik jest maskowany jako jeden tekst, więc wartość rozpoznana w dowolnym miejscu jest
maskowana wszędzie, także przed miejscem, w którym ją rozpoznano. Numer wpisany po jednej cyfrze w
kratki tabeli jest w każdym z tych plików jedną wartością: token trafia do pierwszej kratki, a
pozostałe są opróżniane. Kto napisał, zmienił albo
skomentował dokument, jest usuwane, a nie maskowane. Tabela przestawna przechowuje kopię wszystkich
wierszy źródłowych, więc w zamaskowanym skoroszycie jej nie ma, a jej komórki zostają jako
wartości; wykres porzuca swoje kopie komórek i przy otwarciu pliku czyta zamaskowane. Łącze do innego
skoroszytu traci ścieżkę i zachowane z niego komórki. Obrazy w dokumencie zostają bez
zmian; obraz nazwany czyimś nazwiskiem dostaje w kopii pliku DOCX inną nazwę. Wszystko inne jest maskowane, pomijane albo powoduje odrzucenie pliku, a nigdy nie jest
kopiowane bez czytania: co dzieje się z którą częścią, mówi
[model zagrożeń](https://github.com/boromat/polanon/blob/main/docs/THREAT_MODEL.md#masked-copies-of-office-files).

`restore_file` wstawia oryginały z powrotem do zamaskowanej kopii, także po tym, jak pracował na niej
model albo człowiek, i mówi, które tokeny w niej zostały:

```python
from polanon.docs import restore_file

done = restore_file("odpowiedz.docx", "odpowiedz-przywrocona.docx", result.mapping)
done.restored  # ile tokenów odzyskało wartość
done.unknown_tokens  # tokeny, które zostały: wymyślone przez model albo przez niego zniekształcone
```

Przyjmuje to, co `mask_file` zapisuje we własnym formacie: DOCX, XLSX, XLSM, TXT, MD, LOG, JSON, CSV
i TSV, ale nie PDF. Token jest przywracany tak jak w tekście: `<OSOBA_1:narzędnik>` to „Janem
Kowalskim”, a `<OSOBA_1:nazwisko>` to „Kowalski”. W pliku DOCX token jest znajdowany także wtedy, gdy
jest podzielony między fragmenty (runy), a wartość dostaje formatowanie pierwszego z nich: w treści,
tabelach, nagłówkach, stopkach, przypisach, komentarzach, polach tekstowych, właściwościach i adresach
linków.

- **Przywrócony plik zawiera oryginały.** Tam, gdzie system na to pozwala, czyta go tylko właściciel.
  Nigdy nie jest zapisywany w miejsce istniejącego pliku, bo mógłby to być oryginał: podaj nową nazwę.
- **Skoroszyt dostaje każdą wartość jako tekst.** Wartość zaczynająca się od `=`, `+`, `-` albo `@` nie
  jest w nim formułą, a Excel zostawia ją tekstem także po edycji komórki. PESEL, który był liczbą,
  wraca jako tekst. Wyniki formuł, które czytają przywróconą komórkę, Excel liczy od nowa po otwarciu.
- **CSV dostaje każdą wartość taką, jaka była**, bo nie umie zapisać, że komórka jest tekstem. Komórka,
  która zaczyna się jak formuła, a nie jest liczbą taką jak „+48 601 234 567”, daje ostrzeżenie w
  logu: zaimportuj wtedy plik jako tekst, zamiast otwierać go w arkuszu.
- **W JSON `"<PESEL_1>"` wraca jako tekst**, także gdy oryginał był liczbą: mapowanie ich nie odróżnia,
  a liczba straciłaby zero na początku. Plik zostaje poprawnym JSON-em.
- **To, co maskowanie usunęło, nie wraca**: autorzy, makra, osadzone pliki i kratki formularza opróżnione
  obok pierwszej. Nazwa komórki albo tabeli zostaje jako `OSOBA_1` i jest w `unknown_tokens`, a tytuł
  arkusza wraca w mianowniku.

Plik często nazywa się tak jak osoba, której dotyczy, a nazwa trafia wszędzie tam, gdzie kopia. Gdy
`mask_files` dostanie słownik do wypełnienia, zapisuje kopie pod nazwami, które nic nie mówią,
numerowanymi w kolejności plików, a `original_name` odczytuje ten słownik:

```python
from polanon.docs import mask_files, original_name

names = {}
mapping = mask_files(["umowa Anna Nowak.docx"], "kopie", anonymizer, neutral_names=names)
names  # {"dokument-1.docx": "umowa Anna Nowak.docx"}
original_name("dokument-1.docx", names)  # "umowa Anna Nowak.docx"
```

**Przechowuj tę tabelę tak jak mapowanie**: są w niej nazwy, których kopie już nie pokazują. Podana
ponownie z kolejnymi plikami sprawy jest kontynuowana, a kopia, która już istnieje, nigdy nie zostaje
nadpisana. W wierszu poleceń `--neutral-names` wskazuje plik na tę tabelę: zaszyfrowany tym samym
hasłem, gdy polecenie używa pliku klucza, a w innym razie zwykły JSON. `--out` jest wtedy zawsze
katalogiem. Z `--restore` plik o neutralnej nazwie odzyskuje nazwę oryginału, która nie jest
wypisywana: stdout podaje tylko katalog, do którego plik trafił.

```bash
polanon --file "umowa Anna Nowak.docx" --out kopie --save-key sprawa.key --neutral-names nazwy.key
polanon --restore --file kopie/dokument-1.docx --out gotowe --key sprawa.key --neutral-names nazwy.key
```

W wierszu poleceń to samo robi `--restore` z `--out`. Na stdout trafia miejsce zapisu pliku, a na
stderr to, ile tokenów przywrócono i które zostały:

```bash
polanon --restore --file odpowiedz.docx --out odpowiedz-przywrocona.docx --mapping mapping.json
polanon --restore --file odpowiedz.xlsx --out odpowiedz-przywrocona.xlsx --key sprawa.key
```

`extract_text` podaje DOCX w jego własnej kolejności: tabele tam, gdzie stoją, pola tekstowe,
kontrolki i tekst wstawiony przy śledzeniu zmian, a nagłówki, stopki i przypisy na końcu.
Komentarzy, właściwości i usuniętego tekstu w nim nie ma. O tym, co plik pokazuje, a czego
biblioteka nie czyta, mówi ostrzeżenie w logu: o wykresie i SmartArt w DOCX, o formularzu XFA w PDF
i o stronie PDF, która jest obrazem, gdy nie ma OCR; taką stronę oznacza też sam tekst. PDF bez
tekstu i bez obrazów, na przykład z literami narysowanymi jako linie, jest odrzucany jako
`unreadable`, gdy OCR jest zainstalowany, a bez niego jako `ocr_unavailable`.

Plik dostaje te same zabezpieczenia co plik przesłany na serwer: plik Office, który deklaruje, że
rozpakuje się do ponad 200 MB albo ponad 64 MB XML czytanego w całości, jest odrzucany bez
czytania, obraz większy niż 50 milionów pikseli nie trafia do OCR, a uszkodzony plik jest zgłaszany
jako nieczytelny bez cytowania jego treści. OCR potrzebuje dodatku `ocr` oraz programu tesseract
z polskimi danymi, których pip nie zainstaluje: `apt install tesseract-ocr tesseract-ocr-pol` na
Debianie i Ubuntu albo instalator tesseracta dla Windows z zaznaczonym językiem polskim.

Tak samo z powodem `unpacks_too_large` odrzucany jest plik, który każe zbudować dużo więcej, niż sam
zawiera: maskowany skoroszyt z ponad 1 000 000 komórek albo ze scaleniami i linkami na ponad 250 000
komórek, albo z formułą wspólną, która we wszystkich komórkach daje ponad 10 milionów znaków, DOCX z ponad 2 000 000 elementów XML, DOCX czytany jako tekst z komórką szerszą niż 16 384
kolumny oraz każdy z tych plików, gdy jego tekst ma ponad 20 milionów znaków.

### Trwałe zaczernienie

Zamaskowana kopia powstaje po to, żeby ją cofnąć: przywraca ją mapowanie. Dla dokumentu, który ma
zobaczyć ktoś inny albo który ma być opublikowany, jest `blackout_file`: zakrywa wartości czarnymi
polami i nie zostawia niczego, z czego dałoby się je przywrócić. Przyjmuje PDF albo obraz i
potrzebuje dodatku `blackout`:

```python
from polanon import Anonymizer, default_guards
from polanon.docs import blackout_file

anonymizer = Anonymizer(default_guards(with_ner=False))

result = blackout_file("umowa.pdf", "umowa-zaczerniona.pdf", anonymizer)
result.entity_counts  # {"PERSON": 1, "PESEL": 1}
result.page_counts  # {1: {"PERSON": 1, "PESEL": 1}}
result.widened  # co zakryto, bo nie dało się tego odczytać
result.ocr_pages  # strony odczytane przez OCR: im przyjrzyj się najuważniej
```

`anonymizer.blackout_file("umowa.pdf", "umowa-zaczerniona.pdf")` to ta sama funkcja jako metoda, a
w wierszu poleceń jest `--blackout`, które wypisuje liczby na stderr:

```console
$ polanon --file umowa.pdf --out umowa-zaczerniona.pdf --blackout
umowa-zaczerniona.pdf
page 1: PERSON 1, PESEL 1
a value that was not found is still visible: read the copy before you show it
```

Czarne pole narysowane na tekście, który dalej jest w pliku, niczego nie ukrywa przed programem,
który ten plik czyta. Tutaj każda strona jest rysowana jako obraz, pola są zamalowywane w jego
pikselach, a nowy PDF powstaje z samych tych obrazów. Nie ma w nim tekstu, czcionek, pól formularza,
notatek, linków, załączników ani właściwości, więc zakrytych wartości nie ma w nim w żadnej postaci.
Ceną jest to, że tekstu kopii nie da się zaznaczyć ani przeszukać, a czytnik ekranu go nie znajdzie.

Plik jest czytany jako jeden tekst, tak jak w `mask_file`: osoba nazwana w pełni na stronie 1 jest
zakryta na stronie 3, gdzie stoi samo nazwisko. `mapping=` przyjmuje mapowanie z innych plików
sprawy, których wartości też zostaną zakryte. Wynik zawiera liczby, a nie oryginały;
`with_mapping=True` dodaje mapowanie do twojej własnej dokumentacji: chroń je tak jak sam dokument.

**Przeczytaj kopię, zanim ją pokażesz.** Wartość, której maskowanie nie znalazło, zostaje widoczna.
Widoczny może zostać też kod do zeskanowania, na przykład QR, twarz oraz to, co OCR źle odczytał.
Pole jest tak szerokie jak to, co zakrywa, więc jego szerokość i słowa wokół niego dalej mogą
wskazywać osobę. Zaczernienie to narzędzie, a nie obietnica, że dokument spełnia wymagania prawa.

To, czego nie da się odczytać, też jest zakrywane albo powoduje odrzucenie pliku, a
`result.widened` mówi o tym razem z numerem strony:

| Na stronie | Bez OCR | Z OCR |
|---|---|---|
| Obraz albo rysunek, który może być literami, na przykład logo | zakryty w całości, `picture_not_read` | strona jest czytana, a wartości na niej zakrywane |
| To samo na ponad połowie strony: skan, także z warstwą tekstu pod spodem | plik jest odrzucany, `ocr_unavailable` | tak samo |
| Słowo, którego OCR nie jest pewien | | zakryte, `ocr_unsure` |
| Strona, na której OCR nie odczytał żadnego słowa | | zakryte jej obrazy, a gdy nie ma tekstu, cała strona, `ocr_read_nothing` |
| Znaki, o których czcionka nie mówi, jakie to litery | zakryty ich wiersz, `unreadable_text` | tak samo, chyba że odczyta je OCR |
| Wartość, której miejsca nie da się ustalić | zakryty jej wiersz albo cała strona, `value_not_located` | tak samo |

Strony są rysowane z rozdzielczością 200 punktów na cal; `dpi=` przyjmuje od 72 do 600. Strona
tekstu zajmuje około 0,1 do 0,2 MB. Plik dłuższy niż 500 stron jest odrzucany jako
`unpacks_too_large`, strona większa niż 50 milionów pikseli jako `image_too_large`, a plik
uszkodzony albo z hasłem jako `unreadable`. Nic nie jest wtedy zapisywane. Strony pliku PDF rysuje
PDFium, które obsługuje jeden wątek naraz, więc zaczernienia uruchomione jednocześnie idą po kolei.

## Strumieniowanie

Dostawca modelu przesyła odpowiedź strumieniowo w dowolnych fragmentach, więc `<OSOBA_1>` może
przyjść jako `<OSO` i `BA_1>`. Obiekt przywracający przytrzymuje wszystko, co może się jeszcze
okazać częścią tokenu:

```python
from polanon import Anonymizer, default_guards

anonymizer = Anonymizer(default_guards(with_ner=False))
result = anonymizer.anonymize_sync("Umowę podpisał Jan Kowalski, PESEL 50810112354.")

# Odpowiedź modelu, w kawałkach, w jakich przyszła.
stream = ["Dzień dobry <OSO", "BA_1:wołacz>, PESEL <PESEL", "_1> zweryfikowany."]
restorer = Anonymizer.stream_restorer(result.mapping)
for chunk in stream:
    print(restorer.feed(chunk), end="")
print(restorer.flush())
# Dzień dobry Janie Kowalski, PESEL 50810112354 zweryfikowany.
```

[`examples/streaming_offline.py`](https://github.com/boromat/polanon/blob/main/examples/streaming_offline.py)
wypisuje, co czytelnik widzi po każdym fragmencie.

## Z Claude'em, GPT albo modelem lokalnym

Maskuj przed wywołaniem, przywracaj w trakcie strumieniowania odpowiedzi. Z SDK Anthropic:

```python
import anthropic
from polanon import Anonymizer, default_guards

anonymizer = Anonymizer(default_guards(with_ner=False))
question = "Napisz krótką odpowiedź do Jana Kowalskiego, że korekta faktury jest gotowa."
masked = anonymizer.anonymize_sync(question)
restorer = Anonymizer.stream_restorer(masked.mapping)

with anthropic.Anthropic().messages.stream(
    model="claude-opus-5-5",
    max_tokens=64000,
    system="Dane osobowe zastąpiono tokenami takimi jak <OSOBA_1>. Przepisuj token dokładnie tak, jak go zapisano.",
    messages=[{"role": "user", "content": masked.anonymized}],
) as stream:
    for text in stream.text_stream:
        print(restorer.feed(text), end="")
print(restorer.flush())
```

Gdy powiesz modelowi, czym są tokeny, nie będzie ich przerabiał.

### Przykłady do uruchomienia

Po jednym skrypcie na typowy przypadek, w katalogu
[`examples/`](https://github.com/boromat/polanon/tree/main/examples). Testy uruchamiają każdy z nich,
z atrapami płatnych usług:

| Przypadek | Skrypt | Czego trzeba poza `polanon` |
|---|---|---|
| Maskowanie jako jedna funkcja, `redact(text)` | [`redact_offline.py`](https://github.com/boromat/polanon/blob/main/examples/redact_offline.py) | nic |
| Tura rozmowy z narzędziem | [`tools_offline.py`](https://github.com/boromat/polanon/blob/main/examples/tools_offline.py) | nic |
| Odpowiedź przywracana w trakcie strumieniowania | [`streaming_offline.py`](https://github.com/boromat/polanon/blob/main/examples/streaming_offline.py) | nic |
| Odmowa wysłania, gdy maskowanie zawiedzie, i sprawdzenie odpowiedzi przed pokazaniem | [`refusal_offline.py`](https://github.com/boromat/polanon/blob/main/examples/refusal_offline.py) | nic |
| Własny plik, przy odciętej sieci i ze sprawdzeniem kopii | [`mask_file_offline.py`](https://github.com/boromat/polanon/blob/main/examples/mask_file_offline.py) | nic |
| Pliki jednej sprawy z jednym mapowaniem | [`documents_offline.py`](https://github.com/boromat/polanon/blob/main/examples/documents_offline.py) | nic |
| Rekordy w JSON-ie i odpowiedź w JSON-ie, którą przeczyta program | [`json_offline.py`](https://github.com/boromat/polanon/blob/main/examples/json_offline.py) | nic |
| Własny detektor i własny typ: w tekście, w pliku CSV i w wyniku narzędzia | [`own_guard_offline.py`](https://github.com/boromat/polanon/blob/main/examples/own_guard_offline.py) | nic |
| Umowa w Wordzie i harmonogram w Excelu z jednym mapowaniem | [`office_offline.py`](https://github.com/boromat/polanon/blob/main/examples/office_offline.py) | `polanon[docs]` |
| Indeks wyszukiwania, w którym są same tokeny | [`rag_offline.py`](https://github.com/boromat/polanon/blob/main/examples/rag_offline.py) | nic |
| Ten sam indeks w potoku Haystacka 3 | [`haystack_rag.py`](https://github.com/boromat/polanon/blob/main/examples/haystack_rag.py) | `polanon[haystack]` |
| Rozmowa z Claude'em, której historia zawiera wyłącznie zamaskowany tekst | [`anthropic_chat.py`](https://github.com/boromat/polanon/blob/main/examples/anthropic_chat.py) | `anthropic` i klucz |
| Dowolny endpoint zgodny z OpenAI: OpenAI, OpenRouter, Azure, vLLM, lokalna Ollama | [`openai_chat.py`](https://github.com/boromat/polanon/blob/main/examples/openai_chat.py) | `openai`, klucz do płatnego endpointu |
| Potok Haystacka z modelami OpenAI | [`haystack_openai.py`](https://github.com/boromat/polanon/blob/main/examples/haystack_openai.py) | `polanon[haystack]` i klucz; każde uruchomienie jest płatne |

## Tura rozmowy z narzędziami

Tura rozmowy z narzędziami wysyła więcej niż samo pytanie: także historię i wynik każdego
narzędzia, które wywoła model. `anonymizer.turn()` maskuje to wszystko jednym mapowaniem, wstawia
oryginały z powrotem do argumentów narzędzi i do odpowiedzi, a gdy czegoś nie da się zamaskować,
odmawia, zamiast to wysłać:

```python
import json
from typing import Any

import anthropic
from polanon import Anonymizer, MaskingUnavailableError, default_guards, token_instructions

anonymizer = Anonymizer(default_guards(with_ner=False))
client = anthropic.Anthropic()


def chat(history: list[dict[str, Any]], clients: list[str]) -> None:
    """Jedna tura. `history` kończy się pytaniem; SYSTEM, TOOLS i run_tool są twoje."""
    try:
        turn = anonymizer.turn(known=clients, unknown_blocks="drop")
        exchange: list[Any] = []  # Any: SDK ma osobny typ na każdy rodzaj wiadomości
        while True:
            messages: list[Any] = turn.mask_messages(history)
            restorer = turn.stream_restorer()
            with client.messages.stream(
                model="claude-opus-5-5",
                max_tokens=64000,
                system=SYSTEM + "\n\n" + token_instructions("pl"),
                tools=TOOLS,
                messages=messages + exchange,
            ) as stream:
                for text in stream.text_stream:
                    print(restorer.feed(text), end="")
                response = stream.get_final_message()
            print(restorer.flush())
            exchange.append({"role": "assistant", "content": response.content})
            if response.stop_reason != "tool_use":
                return
            results = []
            for block in response.content:
                if block.type == "tool_use":
                    result = run_tool(block.name, turn.restore_data(block.input))
                    content = json.dumps(result, default=str, ensure_ascii=False)
                    results.append(
                        {"type": "tool_result", "tool_use_id": block.id, "content": content}
                    )
            exchange += turn.mask_messages([{"role": "user", "content": results}])
    except MaskingUnavailableError:
        print("Maskowanie jest włączone, ale nie działa, więc nic więcej nie trafiło do modelu.")
```

`turn.stream_restorer()` wstawia oryginały, gdy każda odpowiedź spływa strumieniem, także token
przecięty między dwoma zdarzeniami, tak jak w sekcji [Strumieniowanie](#strumieniowanie). Odpowiedź
ucięta przez `max_tokens` i dokończona następnym wywołaniem to jedna odpowiedź: podaj resztę temu
samemu obiektowi, a `flush()` wywołaj dopiero na końcu. Dla odpowiedzi w JSON podaj
`escape=lambda value: json.dumps(value)[1:-1]`, bo wartość z cudzysłowem ją zepsuje; `turn.restore`
robi to samo dla tekstu, który jest JSON-em. Testy uruchamiają ten przykład dokładnie w tej postaci z prawdziwym SDK `anthropic`, offline, więc nie
rozjedzie się z biblioteką.

**Tura czy niższe API.** Sięgnij po turę zawsze, gdy model dostaje listę wiadomości, z narzędziami
albo bez: trzyma jedno mapowanie dla nich wszystkich, maskuje wartość znalezioną w późniejszej
wiadomości także we wcześniejszych i odmawia przy każdym błędzie, a bez niej to wszystko piszesz
sam. `anonymize_sync()`, `Anonymizer.restore()` i `StreamRestorer` wywołuj bezpośrednio dla
pojedynczego tekstu, na przykład dokumentu albo promptu, który składasz sam, gdy potrzebujesz
pozycji wykrytych wartości albo gdy ma działać sędzia drugiego etapu, którego tura nie przyjmuje.

**Jedno mapowanie na turę.** Klient w historii, w pytaniu i w wyniku narzędzia to ten sam
`<FIRMA_1>`. Żeby tokeny przechodziły z tury na turę, zacznij następną od
`anonymizer.turn(mapping=turn.mapping)`. Wątki mogą dzielić jedną turę, ale wywołania `anonymize()`
jednej rozmowy idą po kolei, każde z mapowaniem, które zwróciło poprzednie: dwa naraz, zaczęte od
tego samego mapowania, dają dwóm osobom ten sam token.

**Maskuj razem to, co razem wychodzi.** Narzędzie może zwrócić nazwisko, którego nie zna żadna
reguła, a następne, w tym samym żądaniu, pełne imię i nazwisko, które je zdradza. Dlatego przykład
maskuje wszystkie wyniki jednego żądania w jednym wywołaniu, a historię ponownie przed każdym
żądaniem; maskowane po kolei, nazwisko z pierwszego wyniku wyszłoby jawnie. Tego, co wysłało już
wcześniejsze żądanie, nie da się cofnąć.

**Co maskuje `mask_messages`.** Wiadomości w formacie Anthropic albo OpenAI: ich tekst, `input`
bloku `tool_use`, wyniki narzędzi i argumenty `tool_calls`; JSON zostaje poprawny, a identyfikatory
i nazwy narzędzi bez zmian. Wartość rozpoznana dopiero w pytaniu jest maskowana także tam, gdzie
wcześniej w historii nikt jej nie rozpoznał. Blok, którego nie da się zamaskować, na przykład obraz
albo podpisane rozumowanie modelu, powoduje odmowę albo jest pomijany przy
`unknown_blocks="drop"`, a z nim wiadomość, w której nie było nic więcej. `mask_data` maskuje teksty wewnątrz wartości, a hasło i datę urodzenia
rozpoznaje po kluczu, pod którym stoją; obiekt taki jak data potrzebuje `default=str`. Liczba
staje się tokenem, gdy jest PESEL-em, gdy jej klucz nazywa identyfikator (`nip`, `telefon`,
`card_number`) albo gdy tura już ją ukrywa, i wraca jako tekst. Klucze i inne liczby zostają bez
zmian.

**Wartości, które już znasz.** `known=` przyjmuje to, o czym wiesz, że jest wrażliwe, na przykład
nazwy klientów z bazy. Są maskowane wszędzie, gdzie się pojawią, także gdy są na allowliście.

**Historia z prawdziwymi wartościami.** Tura czyta token na wejściu jako swój zamaskowany tekst,
tak jak w odpowiedzi modelu odesłanej z następnym wywołaniem. Aplikacja, która trzyma rozmowę
z prawdziwymi wartościami i zaczyna turę na każde żądanie, podaje `plain_input=True`: tekst
w kształcie tokenu, który został z wcześniejszego żądania albo wpisał go użytkownik, jest wtedy
zapisany jako `[FIRMA_1]` i nigdy nie wraca jako ten, komu ta tura dała `<FIRMA_1>`. Nazwisko
wpisane po dwukropku takiego tokenu jest i tak maskowane: `<OSOBA_4:Kubiak>` wychodzi jako
`[OSOBA_4:<OSOBA_1>]`.

**Odmowa zamiast wycieku.** Każdy błąd maskowania kończy się `MaskingUnavailableError` i nic
zamaskowanego tylko w części nie wraca. `default_guards()` zgłasza `NerModelUnavailableError`, który
też nim jest, gdy brakuje spaCy albo modelu, a `ner_available()` pozwala stronie ustawień sprawdzić,
czy są zainstalowane. Gdy przyjdzie odpowiedź, `turn.unknown_tokens(answer)` wypisuje tokeny
wymyślone przez model i te, które zapisał tak, że nic ich nie przywróci, na przykład `<osoba_1>`,
`<OSOBĄ_1>` albo `OSOBA_1`, a `turn.sweep(restored)` szuka też danych osobowych, które dodała odpowiedź. Wartość
z rozmowy nie jest dla `sweep` niczym nowym; czy model podał ją bez tokenu, mówi
`leaked_tokens(answer, turn.mapping)` na odpowiedzi sprzed przywrócenia.

## Maskowanie dla RAG i indeksów wyszukiwania

Tokeny numerowane w każdym wywołaniu od nowa nic nie znaczą poza swoją rozmową: umowa zamaskowana
do indeksu wyszukiwania i pytanie zamaskowane tydzień później mogą nazwać `<OSOBA_1>` dwie różne
osoby, a wyszukiwanie nic nie znajdzie. Daj anonimizatorowi tajny klucz, a każdy token będzie
obliczany: z HMAC-SHA256 wartości pod tym kluczem, taki sam w każdym dokumencie, każdym procesie
i każdym pytaniu, bez żadnego wspólnego stanu. „Jan Kowalski”, „Jana Kowalskiego” i „z Janem
Kowalskim” dostają jeden token, tak samo NIP zapisany z myślnikami i bez nich.

```python
import os

from polanon import Anonymizer, InMemoryMappingStore, Pseudonyms, default_guards, stored_mapping

key = bytes.fromhex(os.environ["POLANON_KEY"])  # 32 losowe bajty na firmę, z magazynu sekretów
store = InMemoryMappingStore()  # w produkcji twoja zaszyfrowana tabela, poza indeksem
pseudonyms = Pseudonyms(key, collisions=store.collisions)
anonymizer = Anonymizer(default_guards(with_ner=False), pseudonyms=pseudonyms)

document = anonymizer.index_chunks(
    [
        "Umowę z Firmą Kot Sp. z o.o. podpisał Jan Kowalski.",
        "Pełnomocnikiem Jana Kowalskiego jest Anna Nowak, tel. 600 100 200.",
    ],
    store,
)
for text in document.texts:  # same tokeny: to idzie do embeddera i do indeksu
    index.add(text, embed(text))  # index i embed są twoje

question = anonymizer.mask_query("Kto jest pełnomocnikiem Jana Kowalskiego?", store)
passages = index.search(embed(question.anonymized))  # pytanie ma tokeny fragmentów

mapping = question.mapping | stored_mapping(store, question.anonymized, *passages)
restorer = Anonymizer.stream_restorer(mapping)  # przywraca odpowiedź, jak w Strumieniowaniu
```

Testy uruchamiają ten przykład dokładnie w tej postaci, z zastępczym indeksem i embedderem. Po
kolei:

**Nic w indeksie nie nazywa wartości.** `document.texts` zawiera tokeny w miejscu wartości, a to,
co każdy token oznacza, trafia do magazynu. Nigdy nie kopiuj mapowania do metadanych fragmentu,
które są zapisywane i przeszukiwane razem z nim. `document.mappings[i]` przywraca fragment `i`
tak, jak został napisany, „Jana Kowalskiego” w dopełniaczu; trzymaj je przy fragmencie,
zaszyfrowane, poza indeksem. Token stały nie niesie przypadku, więc gdy jeden fragment ma i „Jan
Kowalski”, i „Jana Kowalskiego”, obie formy wracają w tej, którą zapisał pierwszą.

**Ustępy pocięte przez splitter.** Tnij na granicach zdań albo akapitów lub podaj cały dokument. Gdy
splitter liczący znaki przeciął wartość, `index_chunks` i `mask_chunks` składają ustępy z powrotem
przed maskowaniem i każdy kawałek dostaje token całej wartości: po tekście wspólnym dla dwóch ustępów,
od 16 znaków, a gdy jest krótszy, tam, gdzie co najmniej dwa ustępy z rzędu mają tę samą długość, a
wartość jest rozpoznawana w poprzek cięcia; nazwisko albo adres tylko wtedy, gdy dokument ma je
także w całości, bo tę samą długość mają też wiersze tabeli. Dwa ustępy różnej długości, przecięte w środku wartości i z
krótszą częścią wspólną, są maskowane osobno i kawałek może zostać. Podawaj ustępy po kolei. W innej
kolejności przecięty PESEL, NIP, REGON, KRS, numer karty albo rachunku też zostanie złożony, o ile
ustępy cięto na równą długość, a nazwisko i telefon już nie.

**Własny magazyn.** `MappingStore` ma dwie metody: `get(tokens)` i `add(entries)`, która zapisuje
tylko tokeny, których jeszcze nie ma, atomowo dla każdego tokenu, jak robi to unikalny klucz na
tokenie. Dla pozostałych zwraca to, co już ma. Szyfruj `StoredValue.value`, bo to są dane osobowe;
`fingerprint` bez klucza niczego nie zdradza. Trzymaj obok `store.collisions` i przekazuj go do
każdego `Pseudonyms`: są tam tylko tokeny i odciski, nic więcej.

**W jakiej formie wraca nazwisko.** Jeden token oznacza „Jan Kowalski” i „Jana Kowalskiego”.
Magazyn trzyma mianownik, bo model wpisuje token we własne zdanie, a „Umowę podpisał Jana
Kowalskiego” byłoby błędem bez względu na to, który dokument trafił do indeksu pierwszy. Fragment
przywrócony własnym mapowaniem zachowuje przypadek, w którym go napisano.

**Nazwiska, które magazyn już zna.** Samo nazwisko, jak w „Co podpisał Kowalczyk?”, to nazwa,
której nie odczyta żadna reguła. `index_chunks` zapisuje w magazynie nazwisko każdej osoby, której
imię znają reguły, obok pełnego imienia i nazwiska, a `mask_query` i `index_chunks` sprawdzają w
magazynie każdy ciąg do czterech słów i maskują te, dla których ma token. Pytanie dostaje wtedy
token nazwiska, a nazwisko zamaskowane w jednym dokumencie pozostaje zamaskowane w następnym.
Nazwisko w przypadku, którego reguły nie odczytują, „Koziołowi” albo „Kozła” po „Adam Kozieł”, jest
sprawdzane w magazynie przez mianowniki, od których może pochodzić, też zostaje zamaskowane i
dostaje token nazwiska: magazyn odróżnia „Kozieł” od „Kozioł”, czego nie potrafi żadna reguła. Gdy
ma oba albo gdy tekst lub rozmowa wymienia inną osobę, której przypadkiem może być to słowo, jak
„Jan Kozioł”, słowo zachowuje token, który daje jego własny zapis. Przy magazynie, który jest na to
za wolny, przekaż `lookup=False`.

**Klucz.** Co najmniej 32 losowe bajty (klucz, który wyraźnie nie jest losowy, na przykład powtórzone
słowo, daje ostrzeżenie), jeden klucz na firmę i osobny `scope=` dla indeksu, którego
nie wolno powiązać z innym. Trzymaj go w menedżerze sekretów, poza indeksem, kodem i logami;
`Pseudonyms` nigdy go nie pokazuje, nie serializuje ani nie kopiuje. Nowy klucz, zakres albo liczba
cyfr zmienia każdy token, więc indeks trzeba zbudować od nowa: zapisz `pseudonyms.settings` razem z
indeksem i porównuj je przy starcie. Żeby usunąć dane osoby, usuń fragmenty zawierające
`pseudonyms.token(name, "PERSON")`, a także te z tokenem jej nazwiska, jeśli w indeksie nie ma
nikogo innego o tym nazwisku. Samo usunięcie wpisów z magazynu nie zrywa powiązania, bo klucz
zamienia odgadniętą wartość z powrotem w token.

**Kolizje.** Przy dwunastu cyfrach dwie wartości jednego typu dzielą token z szansą około 1 do
20 000 przy 10 000 wartości i 1 do 200 przy 100 000. Gdziekolwiek takie dwie wartości się spotkają,
w magazynie albo w jednym tekście, ta, która przyszła druga, dostaje cztery cyfry więcej. Zostaw
`digits=` na 12: przy 6 dwie z 1000 wartości dzielą token z szansą 39%, a przy 8 dwie z 10 000.
W dokumentach maskowanych osobno, bez wspólnego magazynu, nikt tego nie zauważy i dwie osoby
czyta się jak jedną.

**Ograniczenia.** Imię albo nazwisko, którego reguły nie umieją odmienić, na przykład rzadkie imię
albo „Jana Krawca” od „Jan Krawiec”, i nazwa firmy w innym przypadku, „Firmą Kot” obok „Firma
Kot”, mają token na każdą formę, co kosztuje chybione wyszukiwanie, ale niczego nie ujawnia.
Samotne słowo pisane małą literą nigdy nie jest sprawdzane w magazynie. A jeden token wszędzie to
cel i zarazem cena: kto czyta wiele zamaskowanych fragmentów, widzi, które dotyczą tej samej osoby.
Co to oznacza, opisuje
[model zagrożeń](https://github.com/boromat/polanon/blob/main/docs/THREAT_MODEL.md#stable-pseudonyms-for-search-indexes).

## Z Haystackiem

`pip install "polanon[haystack]"` dodaje komponenty, które wpinają maskowanie w potok
[Haystacka 3](https://haystack.deepset.ai/). Klucz jest czytany ze zmiennej `POLANON_KEY`: 32
losowe bajty zapisane szesnastkowo. Z zastępczym embedderem i modelem Haystacka ten kod działa bez
sieci:

```python
from haystack import Document, Pipeline
from haystack.components.builders import ChatPromptBuilder
from haystack.components.embedders import MockDocumentEmbedder, MockTextEmbedder
from haystack.components.generators.chat import MockChatGenerator
from haystack.components.preprocessors import DocumentSplitter
from haystack.components.retrievers.in_memory import InMemoryEmbeddingRetriever
from haystack.components.writers import DocumentWriter
from haystack.dataclasses import ChatMessage
from haystack.document_stores.in_memory import InMemoryDocumentStore
from polanon import InMemoryMappingStore, token_instructions
from polanon.integrations.haystack import (
    PolanonDocumentMasker,
    PolanonQueryMasker,
    PolanonRestorer,
    PolanonStreamRestorer,
)

document_store = InMemoryDocumentStore()
mappings = InMemoryMappingStore()  # w produkcji twoja zaszyfrowana tabela

indexing = Pipeline()
indexing.add_component("mask", PolanonDocumentMasker(store=mappings))
indexing.add_component("split", DocumentSplitter(split_by="period"))
indexing.add_component("embed", MockDocumentEmbedder())  # dowolny: widzi same tokeny
indexing.add_component("write", DocumentWriter(document_store))
indexing.connect("mask", "split")
indexing.connect("split", "embed")
indexing.connect("embed", "write")
indexing.run({"mask": {"documents": [Document(content="Pełnomocnikiem firmy jest Anna Nowak.")]}})

template = [
    ChatMessage.from_system(token_instructions("pl")),
    ChatMessage.from_user(
        "{% for document in documents %}{{ document.content }}\n{% endfor %}Pytanie: {{ query }}"
    ),
]
asking = Pipeline()
asking.add_component("mask", PolanonQueryMasker(store=mappings))  # pierwszy
asking.add_component("embed", MockTextEmbedder())
asking.add_component("retrieve", InMemoryEmbeddingRetriever(document_store))
asking.add_component("prompt", ChatPromptBuilder(template=template, required_variables="*"))
asking.add_component("llm", MockChatGenerator())  # dowolny generator: ten powtarza prompt
asking.add_component("restore", PolanonRestorer(store=mappings))  # po generatorze
asking.connect("mask.query", "embed.text")
asking.connect("mask.query", "prompt.query")
asking.connect("embed.embedding", "retrieve.query_embedding")
asking.connect("retrieve.documents", "prompt.documents")
asking.connect("retrieve.documents", "restore.documents")
asking.connect("prompt.prompt", "llm.messages")
asking.connect("llm.replies", "restore.replies")
asking.connect("mask.mapping", "restore.mapping")

question = "Kim jest Anna Nowak?"
stream = PolanonStreamRestorer(mappings, on_text=lambda text: print(text, end=""))
asking.run({"mask": {"query": question, "stream": stream}, "llm": {"streaming_callback": stream}})
```

[`examples/haystack_rag.py`](https://github.com/boromat/polanon/blob/main/examples/haystack_rag.py)
idzie dalej: model odpowiada z podanych mu fragmentów, a skrypt wypisuje, co widzi każda ze stron.
[`examples/haystack_openai.py`](https://github.com/boromat/polanon/blob/main/examples/haystack_openai.py)
to samo z embedderem i modelem OpenAI: jest płatny, więc testy uruchamiają go z atrapą dostawcy.

**Najpierw maskowanie.** Maskownik dokumentów stoi przed splitterem, więc czyta cały dokument i
maskuje firmę czy adres tam, gdzie stoją: pocięta najpierw na kropkach „Firmą Kot Sp. z o.o.”
rozpadła się i poszła niezamaskowana. Fragmenty, które przychodzą już pocięte, są maskowane razem,
gdy wskazują jedno źródło w `source_id`, `parent_id` albo `__parent_id`. Tnij po słowach, zdaniach,
kropkach albo akapitach: splitter liczący znaki przecina tokeny na pół, a połówka niczego nie trafia.

**Nic w magazynie dokumentów nie nazywa wartości.** Zamaskowane dokumenty są nowe: tokeny w treści
i w każdym tekście `meta`, także w kluczach zagnieżdżonych słowników, w elementach zbiorów i w
ścieżce. Wartość jest czytana pod nazwą swojego pola, więc `{"nazwisko": "Wichrowski"}` i
`{"data_urodzenia": "1985-03-12"}` są maskowane, tak samo liczba albo data, o której pole mówi, że
kogoś identyfikuje, `{"pesel": 44051401359}`; wraca ona jako tekst. Inne liczby i daty zostają. `id`
dokumentu to zwykły SHA-256 jego tekstu, więc każdy napis w `meta` w tym kształcie, czyli to, co
zapisują tam splittery, wskazuje na zamaskowany odpowiednik swojego dokumentu albo staje się
odciskiem z kluczem. `id` policzone przez Haystacka jest liczone od nowa z zamaskowanego dokumentu, a
nadane przez ciebie jest maskowane jak tekst i zostaje, więc upsert i usuwanie po `id` dalej działają.
Z dwóch dokumentów jednej partii, które wyszłyby z tym samym `id`, jeden je zachowuje, a drugi dostaje
odcisk z kluczem.
To, co oznaczają tokeny, trafia wyłącznie do magazynu mapowań, nigdy do `meta`. Dokument z `blob` albo z
embeddingiem jest odrzucany, bo oba powstały z oryginału. Testy sprawdzają każdy dokument w
magazynie i zapisany przez niego plik pod kątem każdej oryginalnej wartości.

**Odpowiedź dla czytelnika.** `PolanonQueryMasker` wysyła zamaskowane pytanie do embeddera i do
budowniczego promptu, a swoje `mapping` do `PolanonRestorer`, który przywraca odpowiedzi i
znalezione dokumenty. Jego dokumenty służą tylko do wyświetlenia: nigdy nie zapisuj ich do magazynu
i nie wysyłaj do modelu. `PolanonStreamRestorer` przywraca odpowiedź w strumieniu jako
`streaming_callback` generatora; przy `Pipeline.stream()` podawaj mu fragmenty sam:
`stream.feed(chunk.content)`. Wartości, o których wiesz, że są wrażliwe, na przykład nazwy klientów,
podajesz w czasie uruchomienia, `{"mask": {"known": clients}}`, więc nigdy nie trafiają do zapisanego
potoku.

**Ustawienia.** Oba maskowniki używają samych reguł, chyba że dostaną `with_ner=True`; wtedy
`spacy_model`, `mode`, `ml_filter`, `arbiter`, `fastpdn_dir` i `cache_texts` działają tak jak w
`default_guards`: `PolanonDocumentMasker(store=mappings, with_ner=True, mode="paranoid")`.
`enabled`, `allowlist` i `institutions` są takie jak w `Anonymizer`:
`PolanonQueryMasker(store=mappings, allowlist=["Allegro"])`. Daj obu maskownikom te same ustawienia,
bo inaczej pytanie zamaskuje to, co w dokumentach zostało czytelne, i niczego nie znajdzie. Po
zmianie ustawień, które decydują o maskowaniu, zamaskuj i zaindeksuj dokumenty od nowa. Złe
ustawienie, jak `with_ner` równe None albo klucz podany jako tekst, jest odrzucane przy budowie
komponentu, a nie przy pierwszym dokumencie.

**Zapisywanie potoku.** Klucz to `Secret` Haystacka, a zapisany potok zawiera tylko nazwę jego
zmiennej. Magazyn mapowań zapisuje się przez własne `to_dict`, które powinno mówić, dokąd się łączy,
a nigdy, co przechowuje; `InMemoryMappingStore` go nie ma, więc potok z nim budujesz w kodzie.
Nazwy z `allowlist` są zapisywane, bo i tak trafiają do modelu czytelne; obiektu `Allowlist` podanego
zamiast listy zapisać się nie da.
Haystack 3 wczytuje klasy tylko z własnych modułów, więc dopuść ten moduł i moduł swojego magazynu:
`Pipeline.loads(text, allowed_modules=["polanon.integrations.haystack", "myapp.vault"])`.

**Content tracing zostaw wyłączony.** Przy `HAYSTACK_CONTENT_TRACING_ENABLED` Haystack zapisuje
to, co dostaje każdy komponent, a maskownik dostaje oryginały. Nieudane uruchomienie zachowuje swoje
wejścia w snapshocie błędu, zapisywanym na dysk przy `HAYSTACK_PIPELINE_SNAPSHOT_SAVE_ENABLED`. Oba
są domyślnie wyłączone.

**Telemetria samego Haystacka jest domyślnie włączona.** Haystack wysyła na własne serwery dane o
tym, jak używane są jego potoki, chyba że ustawisz `HAYSTACK_TELEMETRY_ENABLED=False`; polanon nie
wysyła niczego. Tam, gdzie z maszyny mają wychodzić tylko zamaskowane zapytania, ustaw tę zmienną.

## Bramka dla każdego narzędzia zgodnego z API OpenAI

Narzędzia takie jak Hermes Agent, n8n, Open WebUI czy LibreChat rozmawiają z modelem przez API
OpenAI. `polanon-gateway` staje między takim narzędziem a dostawcą, na komputerze tego, kto ją
uruchamia: każda wiadomość jest maskowana, zanim wyjdzie, a odpowiedź wraca z oryginalnymi
wartościami, strumieniowo albo nie, razem z wywołaniami narzędzi.

```bash
pip install "polanon[gateway,ner]"
python -m spacy download pl_core_news_md
polanon-gateway --upstream https://api.openai.com/v1
```

Potem ustaw w narzędziu adres bazowy `http://127.0.0.1:8787/v1` i zostaw jego klucz API: bramka
przekazuje go dostawcy. Model lokalny działa tak samo, dla Ollamy `--upstream
http://localhost:11434/v1`.

Albo w Dockerze, z modelem spaCy w środku, tak samo na komputerach z procesorem Intel i ARM:

```bash
docker run --rm -p 127.0.0.1:8787:8787 -e POLANON_UPSTREAM_KEY -e POLANON_GATEWAY_KEY \
    ghcr.io/boromat/polanon-gateway:0.7 --upstream https://api.openai.com/v1
```

W kontenerze bramka słucha na wszystkich interfejsach, więc startuje tylko
z `POLANON_GATEWAY_KEY`, kluczem, który każde narzędzie wysyła potem jako swój klucz API,
i potrzebuje `POLANON_UPSTREAM_KEY`, klucza dostawcy, który wysyła zamiast niego.
`-p 127.0.0.1:8787:8787` zostawia port na tym komputerze. Każda opcja `polanon-gateway` idzie
po nazwie obrazu. Model na tym samym komputerze, na przykład Ollama, to `--upstream
http://host.docker.internal:11434/v1`, a na Linuksie dodatkowo
`--add-host=host.docker.internal:host-gateway`. Obraz ma tagi z wersją, na przykład `0.7.0`,
z wersją pomniejszą, `0.7`, i `latest`.

| Narzędzie | Gdzie wpisać adres bazowy |
|---|---|
| Hermes Agent | `base_url` modelu albo nazwanego dostawcy w `config.yaml` |
| n8n | Base URL w poświadczeniach OpenAI |
| Open WebUI | adres połączenia z API OpenAI; zespół, który już go używa, uruchomi oba naraz z [deploy/open-webui](https://github.com/boromat/polanon/tree/main/deploy/open-webui), a ten, który dopiero wybiera czat, ma [PolGate](#kto-korzysta-z-polanon) |
| LibreChat | `baseURL` własnego endpointu w `librechat.yaml` |
| aplikacja na SDK Anthropic, Claude Code | `base_url` albo `ANTHROPIC_BASE_URL` jako `http://127.0.0.1:8787` |
| Obsidian z Copilotem albo AI Providers | Base URL dostawcy we wtyczce, a bramka uruchomiona z `--cors-origin app://obsidian.md`: [Obsidian](#obsidian) |
| rozszerzenie przeglądarki dla czatu w przeglądarce | adres serwera, `http://127.0.0.1:8787`, a bramka uruchomiona z `--cors-origin chrome-extension://<id> --token`: [Rozszerzenie przeglądarki](#rozszerzenie-przeglądarki) |

Narzędzie, które mówi Messages API Anthropic, potrzebuje osobnej bramki, uruchomionej
z `--upstream https://api.anthropic.com/v1`; jego klucz, wysłany jako `x-api-key` albo token
bearer, idzie dalej tak jak klucz OpenAI, a adres bazowy z `/v1` na końcu też działa.

Co robi z jednym wywołaniem:

- Obsługuje `/v1/chat/completions`, Responses API, `/v1/responses`, i Messages API Anthropic,
  `/v1/messages`, strumieniowo albo nie, z `/v1/messages/count_tokens`, oraz `/v1/embeddings`
  i `/v1/models`, a każdy inny endpoint odrzuca, więc nic, czego nie umie zamaskować, nie
  wychodzi w postaci, w jakiej przyszło. `/polanon/mask` i `/polanon/restore` obsługują
  [rozszerzenie przeglądarki](#rozszerzenie-przeglądarki) i niczego dalej nie wysyłają.
- Przy Messages API maskowane są prompt systemowy, wiadomości, narzędzia i metadane, a notatka
  o tokenach trafia do promptu systemowego. Blok myślenia (`thinking`) przechodzi tak, jak
  napisał go model, z zamaskowanego tekstu: dostawca sprawdza jego podpis. Ostatnia kontrola
  i tak go przeszukuje.
- Przy Responses API cała rozmowa przychodzi z każdym wywołaniem, tak jak wysyła ją Hermes Agent
  ze `store: false`. Wywołanie, które zostawia ją u dostawcy, przez `previous_response_id` albo
  `conversation`, albo prosi o odpowiedź `background` do odebrania później, przyniosłoby tokeny,
  których nikt nie umie przywrócić, więc jest odrzucane. Zaszyfrowane rozumowanie przechodzi bez
  zmian: dostawca zapieczętował je z zamaskowanego tekstu.
- Maskuje każdą wiadomość, wynik narzędzia i wcześniejsze wywołanie narzędzia, a także tekst
  w opisach narzędzi i formatu odpowiedzi: opisy, tytuły i przykładowe wartości. Nazwy narzędzi,
  typy i nazwy parametrów zostają, więc narzędzia dalej działają. Pole `name` uczestnika pomija.
- Każde inne pole wywołania maskuje jak dane, także takie, którego nie zna, na przykład
  `documents` z RAG, `input_examples` narzędzia, `stop` albo pole obok tekstu wiadomości. Bez zmian
  przechodzą tylko ustawienia modelu i jego narzędzi: `temperature`, `provider`, `tool_choice`,
  adres i nagłówki serwera MCP oraz wzorzec, do którego ma pasować odpowiedź (`guided_regex`,
  `guided_grammar`, `pattern` w schemacie): token we wzorcu zmieniłby to, co do niego pasuje.
  Ostatnia kontrola nadal odrzuca wywołanie, które ma w nim wartość z rozmowy, ale nowej wartości
  nic tam nie szuka, więc nie wpisuj tam danych osobowych.
- Nagłówków nie maskuje, więc dalej idą tylko te, które czyta API dostawcy: klucz, `Accept`,
  `User-Agent`, `Idempotency-Key`, `X-Client-Request-Id`, `HTTP-Referer`, `X-Title`, `X-App` oraz
  zaczynające się od `OpenAI-`, `Anthropic-`, `X-OpenRouter-` albo `X-Stainless-`. Każdy inny, na
  przykład `X-Forwarded-For` od proxy albo `X-User-Email` od czatu, zostaje w bramce.
  `--pass-header NAZWA`, podane tyle razy, ile trzeba, przekazuje jeszcze jeden, na przykład
  `Helicone-Auth`; ciasteczka nigdy nie idą dalej, a ciasteczka dostawcy nie wracają.
- Obrazu, pliku ani dźwięku nie da się zamaskować, więc takie wywołanie jest odrzucane;
  `--drop-unsupported` pomija taką treść i wysyła resztę, a `--pass-unsupported` wysyła plik do
  dostawcy taki, jaki jest, bez maskowania, razem z jego adresem i nazwą, gdy chcesz, żeby model go
  widział. Tekst w tym samym bloku, na przykład dokument podany jako tekst albo wyniki
  wyszukiwania, jest maskowany. Plik, którego nazwa albo adres zawiera wartość zamaskowaną w tym
  samym wywołaniu, na przykład `Kowalski_umowa.pdf` obok „Jan Kowalski” w tekście, nie zostanie
  wysłany: wywołanie odrzuci ostatnie sprawdzenie opisane niżej.
- Zanim cokolwiek wyjdzie, przeszukuje całe zapytanie jeszcze raz pod kątem każdej oryginalnej
  wartości i odmawia wysyłki, jeśli któraś wciąż tam jest. Nie przeszukuje nazw z kodu, których
  maskowanie nie rusza, takich jak nazwy pól, identyfikatory i nazwy narzędzi.
- Do wiadomości systemowej dopisuje notatkę, która mówi modelowi, czym są tokeny: `--instructions
  en` albo `none`, żeby jej nie dodawać.
- `--paranoid` maskuje każdą nazwę, którą znajdzie model spaCy, tak jak `mode="paranoid"`.
  Domyślnie pomija to, co znajdzie w angielskim tekście, w kodzie i identyfikatorach, bo prompt,
  narzędzia i logi agenta są pełne angielskich słów, które polski model bierze za nazwy.
- `--arbiter` czyta polskie linie także FastPDN, tak jak `default_guards(arbiter=True)`
  ([arbiter](#więcej-nazw-arbiter)); `--fastpdn-dir` mówi, dokąd go wyeksportowano. Gdy jest
  zamówiony, a nie zainstalowany, bramka nie startuje i podaje polecenia, które go instalują,
  zamiast maskować mniej, niż miała. Tak samo jest z modelem spaCy: bez niego bramka startuje tylko
  z `--rules-only`, które zostawia jawne miejsca i wiele nazwisk. `/health` odpowiada wtedy
  `"language_model": false`.
- To, co znalazła w tekście, bramka pamięta dla klienta, który go wysłał, rozpoznanego po
  kluczu, adresie i stronie, więc czas odpowiedzi nie zdradza jednemu klientowi, co wysłał inny.
  Klienci ze wspólnym kluczem i adresem, na przykład użytkownicy jednego serwera czatu, są dla bramki
  jednym klientem: `--forget-texts` czyta dla nich każdy tekst od nowa, co spowalnia długą rozmowę.
- `--allow NAZWA`, podane tyle razy, ile trzeba, i `--allow-file ŚCIEŻKA`, plik z jedną nazwą
  w linii, zostawiają czytelne nazwy, które model musi widzieć takimi, jakie są, na przykład
  imię asystenta i firmę, w imieniu której mówi; tak podana osoba też zostaje czytelna.
  Reszta promptu jest maskowana jak dotąd.
- Nazwy sądów, prokuratur i urzędów wychodzą czytelne, a ich miejscowości zamaskowane jako
  miejsca, tak jak opisuje [Nazwy, które mają zostać czytelne](#nazwy-które-mają-zostać-czytelne).
  `--institutions readable_with_town` wysyła także miejscowości tak, jak są napisane,
  a `--institutions masked` maskuje te nazwy jak każdą organizację, tak jak wcześniejsze wersje.
  `--skip TYP`, podane tyle razy, ile trzeba, wysyła dany typ niezamaskowany, podany jako typ,
  `COORDINATES`, albo etykietą jego tokenów, `GPS`, małymi lub wielkimi literami; każdy inny typ
  jest maskowany jak dotąd, a nazwa, która nie jest typem, zatrzymuje bramkę, zanim wystartuje.
  Oba ustawienia działają na każdym endpoincie, w API rozszerzenia i w każdym workerze, a linia,
  którą bramka wypisuje na starcie, je podaje.
- `--pii-map` pozwala klientowi, który prowadzi własny rejestr, audyt albo magazyn mapowań,
  poprosić o mapowanie wywołania: z `"return_pii_map": true` w żądaniu odpowiedź niesie
  `"return_pii_map": {"<OSOBA_1>": "Jan Kowalski"}`, a strumień niesie je w ostatnim zdarzeniu.
  Dostawca nigdy nie widzi tego pola. Bez tej opcji takie żądanie jest odrzucane.
- `--cors-origin ORIGIN`, podane raz dla każdego originu, pozwala przeglądarce wołać bramkę
  z tego originu, na przykład z `app://obsidian.md`, okna, w którym działają wtyczki Obsidiana:
  zapytanie wstępne (preflight) dostaje odpowiedź bez klucza bramki, którego samo wywołanie i tak
  potrzebuje, a każda odpowiedź podaje ten origin. Wywołanie z każdej innej strony internetowej
  jest odrzucane kodem 403, zanim bramka je przeczyta, a nagłówki CORS dostawcy nigdy nie
  przechodzą. `*` i `null` są odrzucane: z nich może wołać każda strona.
- Klient, który rozłączy się, zanim dostanie całą odpowiedź, przerywa ją, w strumieniu i bez
  niego: bramka zamyka połączenie z dostawcą, zamiast czytać resztę odpowiedzi i za nią płacić.
- Strumień zerwany przez dostawcę kończy się zdarzeniem błędu w postaci, jakiej używa dane API,
  więc połowa odpowiedzi nie uchodzi za całość. Odpowiedź w JSON-ie zostaje poprawnym JSON-em, gdy
  wraca do niej wartość z cudzysłowem.
- Z parametrów adresu dalej idą `api-version`, `beta`, `limit`, `order`, `after`, `before`,
  `after_id` i `before_id`, z wersją, liczbą albo identyfikatorem jako wartością; wywołanie
  z każdym innym jest odrzucane kodem 400. Parametry z `--upstream`, na przykład
  `?api-version=1`, idą z każdym wywołaniem.
- Żądanie ma 60 s na dotarcie (`--request-timeout`), najwyżej 10 MB (`--max-body-mb`) i jedną
  wartość JSON-a na każde 50 bajtów tego limitu, czyli około 200 000; większe dostaje 413. Bramka
  obsługuje naraz 100 wywołań (`--max-calls`), których żądania zajmują razem najwyżej dziesięć
  razy tyle, co największe; kolejne dostaje 503, a SDK OpenAI i Anthropic ponawiają taki błąd.
- Niczego nie zapisuje na dysku. Narzędzie wysyła całą rozmowę przy każdym wywołaniu, a każde
  wywołanie jest maskowane i przywracane osobno. Z `POLANON_KEY` ustawionym na 64 znaki
  szesnastkowe dana osoba ma jeden token w każdym wywołaniu i w każdym przypadku gramatycznym.

Domyślnie bramka maskuje jedno wywołanie naraz, we własnym procesie. Wątki mogą dzielić jeden
`Anonymizer` i jego model spaCy, ale Python wykonuje naraz jeden wątek procesu, więc drugi nic by
nie przyspieszył.
Z domyślnymi strażnikami zamaskowanie 100 KB trwa około 3 s, więc drugie narzędzie czeka na
pierwsze. `--workers N` maskuje N wywołań naraz, każde w osobnym procesie z własną kopią modelu,
na tylu rdzeniach, a własny proces bramki dalej obsługuje połączenia, strumienie i przywracanie;
na komputerze z 16 wątkami cztery wywołania naraz trwały tyle co jedno. Więcej workerów niż
rdzeni nic nie daje.

Każdy worker trzyma własny model spaCy: z `pl_core_news_md` to około 330 MB na każdego workera,
do około 420 MB, gdy maskuje tekst od 25 KB wzwyż,
a własny proces bramki nie wczytuje wtedy modelu i zostaje przy około 55 MB. Jeden proces zajmuje
około 340 MB, `--workers 2` około 710 MB, a `--workers 4` około 1,4 GB. W Dockerze opcja idzie po nazwie obrazu, a limit pamięci,
na przykład `docker run --memory`, musi zostawić miejsce dla każdego workera. Workery wczytują
model, zanim bramka zacznie przyjmować wywołania, i kończą pracę razem z nią. Wywołanie trafia
do workera i wraca zamaskowane, razem z mapowaniem, przez potok na tym samym komputerze, a worker
zapomina mapowanie, gdy tylko zamaskuje wywołanie. Każdy worker czyta `POLANON_KEY` ze środowiska, które
dziedziczy, więc stabilne tokeny są takie same, niezależnie od tego, który worker zamaskował
wywołanie. Worker, który przestanie działać, na przykład zabity z braku pamięci, psuje tylko
wywołanie, które właśnie maskował, a to ono mogło zająć tę pamięć: jest odrzucane z kodem 503
i nic nie zostaje wysłane, a SDK OpenAI i Anthropic ponawiają taki błąd. Jego miejsce od razu
zajmuje nowy worker, a wywołania czekające na workera albo wysłane do takiego, który przestał
działać, zanim je zaczął, maskują pozostałe workery albo nowy. Ctrl+C, Ctrl+Break i SIGTERM,
który systemd wysyła każdemu procesowi usługi, docierają też do workerów: workery je ignorują,
a bramka kończy maskowane wywołania, zanim je zatrzyma.

Klucze zostają u tego, kto uruchamia bramkę, i są brane wyłącznie ze zmiennych środowiskowych.
Domyślnie bramka przekazuje dalej klucz narzędzia, także wysłany jako `api-key` albo
`x-goog-api-key`; `POLANON_UPSTREAM_KEY` wysyła zamiast niego inny, jako token bearer albo, do
Anthropic, jako `x-api-key`. Błąd dostawcy, który cytuje ten klucz, wraca z `***` w jego miejscu,
niezależnie od kodu odpowiedzi, a tak samo każda inna odpowiedź, gdy klucz ma co najmniej 16 znaków
i cyfrę; krótszy, na przykład `ollama`, może być słowem odpowiedzi. Hasło ani parametr z adresu `--upstream` nigdy nie trafia do logu;
hasło, w którym jest `/`, `#`, `?` albo `@`, zapisuje się tam z `%2F`, `%23`, `%3F` albo `%40`. Bramka słucha na `127.0.0.1`.
Żeby była dostępna z innego komputera, ustaw `--host` i `POLANON_GATEWAY_KEY`, który każdy
klient musi wtedy wysyłać, jako token bearer albo jako `x-api-key`: bez tego klucza bramka odmawia
startu. Bez klucza odpowiada tylko na wywołania pod adresem IP, `localhost`, nazwą bez kropki,
na przykład `gateway`, albo nazwą w `.localhost` lub `.internal`, bo strona internetowa mogłaby
skierować na bramkę własną domenę; proxy, które zostawia domenę w `Host`, wymaga klucza.
Log podaje ścieżkę, status, czas i liczbę zamaskowanych wartości każdego typu, nigdy samą wartość.

Nie ma żadnej usługi w chmurze: bramka działa tam, gdzie ją zainstalowano, a kto ją uruchamia,
odpowiada za ten komputer, swoje klucze i dostawcę, do którego idą wywołania.
[Model zagrożeń](https://github.com/boromat/polanon/blob/main/docs/THREAT_MODEL.md#the-gateway)
opisuje, przed czym bramka chroni, a przed czym nie.

### Wszystkie opcje bramki

| Opcja | Domyślnie | Co robi |
|---|---|---|
| `--upstream URL` | brak | adres API dostawcy; bez niego działa tylko API rozszerzenia |
| `--host HOST` | `127.0.0.1` | adres, na którym słucha; każdy inny wymaga klucza |
| `--port PORT` | `8787` | port, na którym słucha |
| `--rules-only` | wyłączone | maskuje samymi regułami, bez modelu spaCy; miejsca i wiele nazw zostaje jawnych |
| `--spacy-model NAME` | `pl_core_news_md` | wczytywany model spaCy |
| `--paranoid` | wyłączone | maskuje każdą nazwę, którą znajdzie model spaCy |
| `--arbiter` | wyłączone | czyta polskie wiersze także przez FastPDN |
| `--fastpdn-dir DIR` | `~/.cache/polanon/fastpdn` | gdzie wyeksportowano FastPDN; bez `--arbiter` odrzucana |
| `--forget-texts` | wyłączone | czyta każdy tekst od nowa, dla klientów ze wspólnym kluczem i adresem |
| `--no-well-known-names` | wyłączone | maskuje też nazwy z `WELL_KNOWN_NAMES`, na przykład Facebook, Excel czy ZUS |
| `--allow NAME` | brak | zostawia nazwę czytelną; wiele razy |
| `--allow-file PATH` | brak | to samo z pliku, jedna nazwa w wierszu |
| `--institutions MODE` | `readable` | nazwy sądów i urzędów: `readable`, `readable_with_town` albo `masked` |
| `--skip TYPE` | brak | zostawia [typ](#wszystkie-typy) niezamaskowany; wiele razy |
| `--instructions LANG` | `pl` | język notatki o tokenach dla modelu: `pl`, `en` albo `none` |
| `--cors-origin ORIGIN` | brak | adres, spod którego może wołać przeglądarka; wiele razy |
| `--pass-header NAME` | brak | przekazuje dalej jeszcze jeden nagłówek, bez maskowania; wiele razy |
| `--token` | wyłączone | odmawia startu bez `POLANON_EXTENSION_TOKEN` |
| `--pii-map` | wyłączone | pozwala klientowi poprosić o mapowanie jego wywołania |
| `--drop-unsupported` | wyłączone | pomija obrazy i pliki; nie razem z `--pass-unsupported` |
| `--pass-unsupported` | wyłączone | wysyła obrazy i pliki dalej **bez maskowania** |
| `--max-body-mb MB` | `10` | największe żądanie |
| `--max-calls N` | `100` | wywołania obsługiwane naraz |
| `--request-timeout SECONDS` | `60` | czas klienta na wysłanie żądania |
| `--timeout SECONDS` | `600` | czas oczekiwania na dostawcę |
| `--workers N` | `1` | wywołania maskowane naraz, każde w osobnym procesie |

Klucze są brane tylko ze zmiennych środowiskowych, nigdy z wiersza poleceń:

| Zmienna | Co zawiera |
|---|---|
| `POLANON_UPSTREAM_KEY` | klucz dostawcy, wysyłany zamiast klucza klienta |
| `POLANON_GATEWAY_KEY` | klucz, który musi wysłać każdy klient; wymagany poza tym komputerem |
| `POLANON_EXTENSION_TOKEN` | token API rozszerzenia |
| `POLANON_KEY` | 64 znaki szesnastkowe: stabilne tokeny, te same w każdym wywołaniu |

### Obsidian

Wtyczki AI Obsidiana wysyłają modelowi otwartą notatkę razem z pytaniem: przez bramkę wychodzi ona
zamaskowana, a odpowiedź wraca już z prawdziwymi danymi. Własna wtyczka polanon nie jest potrzebna.
Sprawdzone z Obsidianem 1.15.1 i Copilot for Obsidian 4.1.2 przed OpenRouterem, a także z AI
Providers 1.13.0:

```bash
polanon-gateway --upstream https://openrouter.ai/api/v1 --cors-origin app://obsidian.md --allow Obsidian
```

`--cors-origin app://obsidian.md` pozwala oknu Obsidiana wołać bramkę. `--allow Obsidian` zostawia
czytelną nazwę aplikacji: prompt systemowy Copilota ją wymienia, a polski model bierze ją za firmę.
W Copilocie: Settings → Copilot → BYOK → Add a provider → Add a custom provider:

| Pole | Wartość |
|---|---|
| Base URL | `http://127.0.0.1:8787/v1` |
| API key | klucz dostawcy, który bramka przekazuje dalej, albo `POLANON_GATEWAY_KEY`, gdy bramka go ma, jak w Dockerze |
| Enable CORS | wyłączone |
| Model ID | nazwa modelu u dostawcy, na przykład `anthropic/claude-haiku-5.5` |

Potem wybierz model w Quick Chat Copilota, poleceniem „Copilot: Open Copilot Quick Chat window”:
otwarta notatka idzie z pytaniem zamaskowana, a odpowiedź spływa strumieniem już przywrócona. Tytuł
rozmowy, o który Copilot prosi model, jest maskowany tak samo.

- Bez `--cors-origin` Copilot zgłasza „Connection error … Failed to fetch”: okno Obsidiana najpierw
  pyta bramkę zapytaniem wstępnym CORS i nie dostaje odpowiedzi, którą przyjmie.
- Własny przełącznik Copilota „Enable CORS” działa bez `--cors-origin`, bo wywołanie wychodzi wtedy
  przez Obsidiana, a nie przez jego okno, ale odpowiedź pojawia się dopiero w całości, bez
  strumienia.
- AI Providers przyjmuje dostawcę typu OpenAI z Provider URL `http://127.0.0.1:8787/v1`. Jego
  wywołania wychodzą przez Electron i nie potrzebują `--cors-origin`, chyba że włączysz opcję
  deweloperską „Use native Fetch”. Jego „Check” sprawdza obsługę obrazów obrazkiem, który bramka
  odrzuca, jeśli nie uruchomiono jej z `--drop-unsupported` albo `--pass-unsupported`.
- Smart Connections 4.7.2 liczy embeddingi notatek własnym modelem lokalnym; embeddingi przez API
  są w jego wersji Pro, której nie sprawdzaliśmy.
- Każda wtyczka w Obsidianie woła z `app://obsidian.md`, więc ten origin pozwala używać bramki
  każdej z nich. Strona w przeglądarce nie może: jej wywołanie jest odrzucane.

### Rozszerzenie przeglądarki

Czatu w przeglądarce, takiego jak ChatGPT, Claude czy Gemini, nie da się skierować na adres
bazowy. Rozszerzenie może jednak zamaskować to, co wpisuje użytkownik, zanim czat to wyśle,
i przywrócić odpowiedź czatu na ekranie użytkownika. Bramka daje mu cały silnik, razem z modelem
spaCy i, z `--arbiter`, arbitrem, przez dwa endpointy, `POST /polanon/mask`
i `POST /polanon/restore`:
[docs/EXTENSION_API.md](https://github.com/boromat/polanon/blob/main/docs/EXTENSION_API.md)
opisuje ich kontrakt, który może obsłużyć też serwer we własnej infrastrukturze. Uruchomiona bez
`--upstream` bramka obsługuje tylko je i `/health`, i niczego nigdzie nie wysyła:

```bash
export POLANON_EXTENSION_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
polanon-gateway --cors-origin chrome-extension://abcdefghijklmnopabcdefghijklmnop --token
```

W PowerShellu pierwsza linia to:

```powershell
$env:POLANON_EXTENSION_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Rozszerzenie dostaje ten sam token dostępu w swoich ustawieniach. Woła bramkę ze skryptu w tle
albo service workera, którego origin to `chrome-extension://<id>`, a w Firefoksie
`moz-extension://<uuid>`, inny w każdej instalacji: to „Internal UUID” z `about:debugging`.
Wywołanie z każdego innego originu, także ze strony samego czatu, jest odrzucane, zanim bramka je
przeczyta. Inne programy na komputerze nie wysyłają originu, więc CORS ich nie zatrzymuje:
zatrzymuje je token dostępu rozszerzenia, wysyłany jako token bearer, a `--token` nie pozwala
bramce wystartować bez niego. Rozszerzenie samo trzyma mapowanie każdego wątku i wysyła je przy
każdym wywołaniu:

```js
const BASE = "http://127.0.0.1:8787";
async function polanon(path, body) {
  const response = await fetch(`${BASE}/polanon/${path}`, {
    method: "POST",
    headers: { "content-type": "application/json", authorization: `Bearer ${TOKEN}` },
    body: JSON.stringify(body),
  });
  const answer = await response.json();
  if (!response.ok) throw new Error(answer.error.code); // nic nie idzie do czatu
  return answer;
}

// Użytkownik wysyła „Jan Kowalski, PESEL 50810112354, prosi o fakturę.”
const masked = await polanon("mask", { text: typed, mapping: thread.mapping ?? {} });
thread.mapping = masked.mapping; // w chrome.storage.local, pod identyfikatorem wątku
// Czat dostaje masked.text, „<OSOBA_1>, PESEL <PESEL_1>, prosi o fakturę.”, a przed pierwszą
// wiadomością wątku masked.instructions, notatkę, która mówi modelowi, czym są tokeny.

// Czat odpowiada „Dzień dobry <OSOBA_1:wołacz>, …”: przywrócone tylko dla oczu użytkownika.
const shown = await polanon("restore", { text: answer, mapping: thread.mapping });
// shown.text to „Dzień dobry Janie Kowalski, …”
```

- Wartość zachowuje token przez cały wątek: każda wiadomość jest maskowana mapowaniem, z którym
  wróciła poprzednia. Wiadomości jednego wątku maskuj po kolei, nie naraz.
- Mapowanie odwraca maskowanie. Trzymaj je w `storage.local` rozszerzenia, nigdy w `storage.sync`
  ani tam, gdzie może je przeczytać strona czatu, i usuwaj razem z wątkiem. Co jeszcze należy do
  rozszerzenia, opisuje
  [model zagrożeń](https://github.com/boromat/polanon/blob/main/docs/THREAT_MODEL.md#the-extension-api).
- Bramka uruchomiona z `--upstream` też obsługuje API rozszerzeń, więc jedna bramka służy
  narzędziom i rozszerzeniu; token dostępu rozszerzenia otwiera tylko to API. Bez niego API
  rozszerzeń przyjmuje klucz bramki.

## Co wykrywa

Polskie identyfikatory walidowane sumą kontrolną (PESEL, NIP, REGON, dowód osobisty, IBAN, karty
płatnicze), numery KRS obok swojej etykiety, adresy e-mail i numery telefonów, adresy, kody
pocztowe i miejscowość po kodzie, linki do profilu osoby (LinkedIn, GitHub, GitHub Pages, GitLab,
media społecznościowe) aż po nazwę użytkownika, IPv4 i IPv6, adresy MAC, polskie i zagraniczne numery rejestracyjne pojazdów
po etykiecie („nr rej.”) albo obok samochodu, numery VIN, numery paszportów, numery praw jazdy po etykiecie, numery ksiąg
wieczystych sprawdzane cyfrą kontrolną, numery działek ewidencyjnych po etykiecie i pełne
identyfikatory działek, sygnatury akt sądowych, komorniczych i prokuratorskich oraz numery
repertorium A, znaki spraw urzędów („GK.6730.123.2024.AB”), po polskiej, angielskiej lub niemieckiej etykiecie
numery umów i polis `<NR_UMOWY_1>`, klientów, pacjentów, studentów i szkód `<NR_KLIENTA_1>` oraz
dokumentów: kart pobytu, dowodów rejestracyjnych, legitymacji, prawa wykonywania zawodu (PWZ), recept,
orzeczeń o niepełnosprawności, dyplomów, uprawnień zawodowych, IMEI telefonu,
zagranicznych paszportów i dowodów `<NR_DOKUMENTU_1>`, numery aktów stanu cywilnego, ze słowami przed
numerem i bez nich („1465011/00/AU/2015/123456”), numery kart bibliotecznych i lojalnościowych,
pracowników i liczników `<NR_KLIENTA_1>`, osobiste numery podatkowe i ubezpieczenia z USA, Kanady,
Wielkiej Brytanii, Irlandii, Niemiec, Francji, Hiszpanii, Włoch, Holandii, Belgii, Szwajcarii,
Szwecji, Danii, Czech, Finlandii, Portugalii, Rumunii, Bułgarii, Chorwacji, Grecji, Węgier i Ukrainy, adresy w dużej części Europy, Stanach Zjednoczonych i Kanadzie
razem z miastem, czytane od kodu pocztowego, ulicę z numerem zapisanym słownie albo bez numeru („ul. Lipowa dwanaście”,
„Dorfstraße, 17291 Prenzlau”), siedzibę firmy („z siedzibą w ...”), numery faktur w KSeF sprawdzane sumą
kontrolną, współrzędne GPS punktu z dokładnością do stu metrów lub lepszą, także w linku do mapy,
daty urodzenia, klucze API, tokeny i hasła, polskie
imiona razem z nazwiskami oraz nazwy firm rozpoznawane po formie prawnej („Sp. z o.o.”, „S.A.”,
„Ltd”, „GmbH”), po numerze NIP, REGON albo KRS tuż za nimi („Nabywca: Zielona Spiżarnia, NIP ...”)
albo po adresie i NIP-ie pod nimi, jak na pieczęci. Numer
faktury i zamówienia zostaje czytelny, dopóki nie [włączysz](#co-maskować) `BUSINESS_DOCUMENT`,
tak samo identyfikator z programu, `"request_id"`,
`"client_id"`; numer klienta i umowy jest maskowany, `"customer_id": 88120034`, a numer klienta także
jako `id` jego własnego obiektu, `"customer": {"id": 88120034}`. Bez „nr” taki numer jest maskowany,
gdy zdradza go kształt: „klient 88140-227”, „polisa na życie TZ/0044918/B”, także w linii
formularza: „klient: 77310-452”, „Nr karty: 771034”. Wartość raz znaleziona
jest maskowana wszędzie, gdzie tekst ją powtarza, także gdy znaczy tam co innego: po „umowa nr
12/2024” również „12/2024” w „raport 12/2024”. Gdy zamaskowana zostanie osoba albo link do profilu, wszędzie w tym samym tekście
maskowane jest też samo nazwisko albo sama nazwa użytkownika: „Kowalski” po „Jan Kowalski”, także
w innym przypadku, „Lisowi” po „Katarzyna Lis”, „Dudzie” po „Anna Duda” i „Koziołowi” albo „Kozła”
po „Adam Kozieł”, oraz „jkowalski” w polu JSON po „github.com/jkowalski”. Przypadek, w którym
zmienia się temat, „Kozła” albo „Dudzie”, jest maskowany jako całe słowo tam, gdzie wielka litera
wskazuje imię lub nazwisko: wewnątrz zdania i nie w nazwie miejsca, więc „w Zielonej Górze”
zostaje po „Michał Góra”. Na początku zdania, gdzie wielką literę ma każde słowo, jest maskowany
w przypadku, od którego zdanie może się zacząć, zapisany tak, jak odmienia się nazwisko: „Kozła nie
było” i „Dudzie wysłałem ofertę” są maskowane, tak samo „Zimą jest zimno” po „Jan Zima”, a „Kocie
oczy” po „Jan Kot” zostają.
Firma jest rozpoznawana także po nazwie bez formy prawnej: po „Zielony Dom sp. z o.o.” samo
„Zielony Dom” idzie jako `<FIRMA_1:nazwa>`. Nazwa z co najmniej dwóch słów liczy się tam, gdzie ma
wielkie litery firmy albo stoi cała wielkimi, więc „zielony dom” zostaje; nazwa z jednego słowa,
„Budex”, tylko tam, gdzie wielka litera wskazuje nazwę, i nigdy, gdy jest zwykłym słowem, imieniem
albo nazwą znaną wszystkim: po „Dom sp. z o.o.” żadne „Dom” nie jest maskowane. Nazwisko
rozstrzelone, „J A N   K O W A L S K I”, i takie, w którym skan wstawił cyfry zamiast liter, „J0AN
K0WALSKI”, są czytane jak nazwisko i wracają tak, jak były zapisane. Same inicjały, „powód J.K.”,
zostają czytelne, chyba że model czyta w trybie paranoid. Z dodatkiem `ner` model spaCy dokłada
miejsca poza adresem i polem formularza oraz nazwy, których nie wykrywa nic innego. Opcjonalny
drugi etap pozwala małemu lokalnemu modelowi przejrzeć *zamaskowany* tekst pod kątem tego, co
z kontekstu wciąż pozwala kogoś zidentyfikować. Pozostałe daty też są rozpoznawane, ale zostają
czytelne, chyba że poprosisz o ich maskowanie; czytelne zostają też nazwy sądów, prokuratur
i urzędów, jak opisuje rozdział
[Nazwy, które mają zostać czytelne](#nazwy-które-mają-zostać-czytelne).

Etykietą jest też nazwa pola. Nazwisko, miejscowość, ulica, data urodzenia, numer KRS, numer
rejestracyjny, dowód osobisty albo numer z błędną cyfrą kontrolną są maskowane pod swoją nazwą w
JSON-ie (`"lastName": "Lis"`), w kodzie i adresie URL (`krs=0000123456`), w wierszu tabeli i pod
nagłówkiem kolumny w pliku CSV. Tak samo w XML-u i HTML-u (`<nazwisko>Lis</nazwisko>`,
`<td>KRS</td><td>0000123456</td>`), także gdy znacznik się nie zamyka albo tylko jego `id` mówi,
co w nim jest, oraz pod nazwą kolumny w SQL-u (`INSERT INTO k (nazwisko) VALUES ('Lis')`), a gdy
`INSERT` nie wymienia kolumn, są one brane z `CREATE TABLE` w tym samym tekście. Czytane są też
wiersze `COPY k (nazwisko) FROM stdin`, jak zapisuje je `pg_dump`. Imię z nazwiskiem, także spoza
list, jest maskowane pod `osoba`, `pracownik`, `klient`, `customer` albo `employee` oraz jako `name` w
`"customer": {"name": ...}`. Firma w takim polu może zostać wzięta za osobę, a każde inne `name`
zostaje czytelne: tak nazywają się też narzędzia, pliki i produkty.

Tekst skopiowany z PDF-ów, Worda albo macOS jest czytany tak, jak przeczytałby go człowiek: litery
zapisane jako litera bazowa plus znak diakrytyczny, spacje niełamiące i półpauzy wewnątrz liczb oraz
niewidoczne znaki o zerowej szerokości nie ukrywają wartości. Tak samo sekwencje ucieczki zapisane
dosłownie, jak w JSON-ie i logach wypisywanych przez narzędzia agenta: nazwisko po `\n` albo z `\u015b`
zamiast „ś” jest czytane jako nazwisko, podobnie jak zapisane w HTML-u z `&#347;` albo
`&nbsp;`. JSON w atrybucie strony, `{&quot;nazwisko&quot;:&quot;Lis&quot;}`, jest czytany jak JSON.
Mapowanie przechowuje każdą wartość w postaci, w jakiej została zapisana za pierwszym razem.

Na oznaczonych przykładowych dokumentach z repozytorium same reguły maskują w całości 96% wartości,
a reguły z `pl_core_news_md` 99%, przy czym nic nie zostaje zamaskowane tylko w części. Trzynaście
krótkich dokumentów to test regresji, a nie benchmark badawczy:
[notatki z benchmarku](https://github.com/boromat/polanon/blob/main/benchmarks/README.md) opisują,
co zostaje przeoczone i dlaczego, i podają wynik Presidio na nich z tym samym modelem: 67%
zamaskowanych w całości, 77% przy najłagodniejszym sposobie liczenia. Dziewięć
wymyślonych wywołań agenta AI, z jego angielskim promptem, narzędziami i ich JSON-em, kodem,
logami, umową najmu, wezwaniem z sądu i pocztą w trzech językach, mierzy, ile kosztuje ruch
agenta: z `pl_core_news_md` do modelu trafiają 2 z 284 oznaczonych wystąpień, a 6 z 361 użyć
tokenów nic nie ukrywa, tylko zasłania słowo, którego model nie może przeczytać. Odpowiedzi modelu
wracają ze wszystkimi tokenami przywróconymi, jako tekst, jako odpowiedź i jako strumień, a 46 z
ich 47 linii brzmi dokładnie tak, jak napisałby je człowiek.

### Wszystkie typy

Nazwy, które przyjmują `enabled=` i `--skip`, z tokenem, którym staje się każda wartość. Domyślnie
maskowane są wszystkie oprócz `DATE` i `BUSINESS_DOCUMENT`:

| Typ | Token | Co to jest |
|---|---|---|
| `PERSON` | `<OSOBA_1>` | osoby: imiona z nazwiskami; więcej z modelem spaCy |
| `ORG` | `<FIRMA_1>` | firmy po formie prawnej albo obok NIP-u, denylista; więcej z modelem spaCy |
| `LOCATION` | `<MIEJSCE_1>` | miejscowości w adresie, polu formularza i siedzibie firmy; inne miejsca z modelem spaCy |
| `PESEL` | `<PESEL_1>` | numer PESEL |
| `NIP` | `<NIP_1>` | numer NIP |
| `REGON` | `<REGON_1>` | numer REGON |
| `KRS` | `<KRS_1>` | numer KRS, po etykiecie |
| `PL_ID` | `<DOWOD_1>` | dowód osobisty |
| `PL_PASSPORT` | `<PASZPORT_1>` | paszport |
| `DRIVING_LICENCE` | `<PRAWO_JAZDY_1>` | prawo jazdy, po etykiecie |
| `IBAN` | `<IBAN_1>` | numer konta IBAN |
| `CREDIT_CARD` | `<KARTA_1>` | karta płatnicza |
| `EMAIL` | `<EMAIL_1>` | adres e-mail |
| `LINK` | `<LINK_1>` | link do profilu osoby albo sama nazwa użytkownika |
| `PHONE` | `<TELEFON_1>` | numer telefonu |
| `POSTAL_CODE` | `<KOD_POCZTOWY_1>` | kod pocztowy |
| `SECRET` | `<SEKRET_1>` | hasło, klucz API albo token |
| `IP_ADDRESS` | `<IP_1>` | adres IPv4 albo IPv6 |
| `MAC_ADDRESS` | `<MAC_1>` | adres MAC |
| `ADDRESS` | `<ADRES_1>` | ulica z numerem |
| `PLATE` | `<REJESTRACJA_1>` | numer rejestracyjny pojazdu, polski albo zagraniczny, po etykiecie albo obok samochodu |
| `VIN` | `<VIN_1>` | numer VIN |
| `DATE` | `<DATA_1>` | każda inna data; **domyślnie wyłączona** |
| `BIRTH_DATE` | `<DATA_URODZENIA_1>` | data urodzenia, obok etykiety |
| `TAX_ID` | `<NR_PODATKOWY_1>` | zagraniczny numer VAT, podatkowy, ubezpieczenia albo osobowy |
| `COMPANY_ID` | `<NR_REJESTROWY_1>` | zagraniczny numer rejestrowy firmy, EORI, LEI, polski BDO |
| `BANK_ACCOUNT` | `<KONTO_1>` | konto inne niż IBAN: Bankgiro, Plusgiro, sort code |
| `LAND_REGISTER` | `<KW_1>` | numer księgi wieczystej |
| `PARCEL` | `<DZIALKA_1>` | działka ewidencyjna |
| `CASE_NUMBER` | `<SYGNATURA_1>` | sygnatura sądowa, komornicza, prokuratorska albo notarialna |
| `COORDINATES` | `<GPS_1>` | współrzędne GPS |
| `KSEF` | `<KSEF_1>` | numer faktury w KSeF |
| `CASE_REFERENCE` | `<ZNAK_SPRAWY_1>` | znak sprawy urzędu albo znak pisma po „Nasz znak” czy „Our ref” |
| `CONTRACT_NUMBER` | `<NR_UMOWY_1>` | umowa albo polisa, po etykiecie albo pod kluczem |
| `CUSTOMER_NUMBER` | `<NR_KLIENTA_1>` | klient, pacjent, student, szkoda, karta albo licznik, po etykiecie albo pod kluczem |
| `DOCUMENT_NUMBER` | `<NR_DOKUMENTU_1>` | karta pobytu, legitymacja, PWZ, dowód rejestracyjny, recepta, dyplom, zagraniczny dowód i inne, po etykiecie |
| `BUSINESS_DOCUMENT` | `<DOKUMENT_HANDLOWY_1>` | numer faktury, zamówienia, dokumentu dostawy albo oferty; **domyślnie wyłączony** |
| `OTHER` | `<INNE_1>` | kontekst wskazujący osobę, znajduje go tylko [sędzia](#druga-opinia-sędzia) |

## Warto wiedzieć

**Tokeny są stabilne w obrębie rozmowy, a nie globalnie**, chyba że podasz klucz, jak dla
[indeksu wyszukiwania](#maskowanie-dla-rag-i-indeksów-wyszukiwania). Przekaż mapowanie z ostatniego
wyniku do kolejnego wywołania: ta sama wartość zachowuje ten sam token, a token nigdy nie zostaje
ponownie użyty dla innej wartości. Przekazane mapowanie jest tylko odczytywane, a nie zmieniane, więc
zachowuj to, które zwraca każdy wynik:

```python
mapping = result.mapping
second = anonymizer.anonymize_sync("Ten sam PESEL 50810112354", mapping)
second.anonymized  # "Ten sam PESEL <PESEL_1>"
mapping = second.mapping  # wszystko do tej pory, na kolejną turę rozmowy
```

**Sam token osoby to imię i nazwisko w mianowniku, a przypadek po dwukropku je odmienia.** Osoba,
którą tekst najpierw wymienia w innym przypadku, „faktura dla Jana Kowalskiego”, idzie jako
`<OSOBA_1:dopełniacz>`, a mapowanie trzyma „Jan Kowalski”. Zamaskowany tekst nadal wraca litera
w literę, a model, który wpisze `<OSOBA_1>` w pole, na listę albo pod pismem, dostaje tam „Jan
Kowalski”, a nie „Jana Kowalskiego”. Imię albo nazwisko z jednego słowa, zapisane wielkimi albo
małymi literami i takie, które daje tylko wołacz („Dario Nowak” to może być Daria w wołaczu albo
mężczyzna o imieniu Dario), zostają w mapowaniu tak, jak zapisał je tekst, podobnie jak każda
wartość, która nie jest osobą, i sam ich token przywraca tę formę; tak samo działa mapowanie
zrobione przez wersję 0.6 albo starszą. Model może dopisać po dwukropku przypadek, którego wymaga
jego zdanie, a imię
i nazwisko wróci odmienione: `Szanowny Panie <OSOBA_1:wołacz>` daje „Szanowny Panie Janie
Kowalski” tam, gdzie tekst mówił „Jana Kowalskiego”. Prosi o to `token_instructions("pl")`,
a rozumie to każde przywracanie, także strumień i bramka. Odmieniane są imiona i nazwiska z jednego
lub dwóch słów, które reguły czytają na pewno: imię z listy i nazwisko w rodzaju Kowalski, Nowak,
Bednarek, Mickiewicz albo Duda. Samo nazwisko, które może należeć do mężczyzny albo kobiety, obce
nazwisko, firma i miejsce wracają tak, jak były zapisane, a przypadek znika. Inne przypadki osoby,
która ma już token, dostają jej numer i swój przypadek: po „Jan Kowalski” forma „Janowi
Kowalskiemu” idzie jako `<OSOBA_1:celownik>`, więc model widzi jedną osobę, a przywracanie odmienia
imię i nazwisko z powrotem dokładnie do formy z tekstu. Forma, której odmiana nie odtwarza litera
w literę, na przykład zapisana wielkimi literami, dostaje własny token, a stały token z kluczem nie
ma przypadku. Samo nazwisko też dostaje token swojej osoby, z dopiskiem `nazwisko` i swoim
przypadkiem: po „Jan Kowalski” forma „Kowalskiemu” idzie jako `<OSOBA_1:nazwisko:celownik>`, a
„Kowalski” jako `<OSOBA_1:nazwisko>`. Dzieje się tak tylko wtedy, gdy tę formę nazwiska ma jedna
osoba w rozmowie, a o rodzaju decyduje imię: „Nowakowi” to Jan Nowak, nigdy Anna Nowak, a nazwisko
wspólne dla dwóch osób dostaje własny token, także od chwili, gdy druga osoba o tym nazwisku pojawi
się w rozmowie. Mapowanie trzyma nazwisko pod tym tokenem tak, jak zapisał je tekst,
`{"<OSOBA_1:nazwisko:celownik>": "Kowalskiemu"}`, więc przywracanie oddaje je dokładnie, a nazwisko
jest maskowane wszędzie, gdzie pojawi się później. Model może sam napisać taki token i dostanie samo
nazwisko, odmienione. Nazwa firmy bez formy prawnej dostaje token firmy z dopiskiem `nazwa`,
`<FIRMA_1:nazwa>`, a mapowanie trzyma ją tak, jak zapisał ją tekst; nazwa wspólna dla dwóch firm,
zapisana innymi literami niż pierwsza albo z końcówką, „Budexu”, dostaje własny token, tak jak
przy stałych tokenach. `CASED_TOKEN_PATTERN` rozpoznaje token z przypadkiem i bez, token
nazwiska oraz token firmy z `nazwa`. Zapisy różniące się
tylko wielkością liter, rodzajem białych znaków (spacja
niełamiąca, podział wiersza, kilka spacji z rzędu) albo niewidocznymi znakami to ta sama wartość;
tak samo identyfikator, którego grupy zapisano osobno albo razem: wszystkie te zapisy dzielą jeden
token, a przywracanie wstawia ten, który pojawił się jako pierwszy. Wyjątkiem są hasła i typy
własne, bo dwa hasła różniące się wielkością liter to dwa różne hasła, a hasło nigdy nie dzieli
tokenu z podobnie wyglądającą nazwą. Jednowyrazowa nazwa znaleziona w zapisie samymi małymi
literami też dostaje własny token, z powodu opisanego niżej.

**Każde wystąpienie zamaskowanej wartości jest maskowane**, także tam, gdzie żaden detektor nie
rozpoznałby jej samodzielnie: w oryginalnym zapisie, wielkimi literami, rozdzielona podziałem
wiersza, ze znakiem o zerowej szerokości w środku, z literami cyrylicy albo greki, które wyglądają
jak łacińskie, z inaczej rozdzielonymi grupami oraz w całości,
razem z tym, co detektor znalazł w jej wnętrzu. Trzy wyjątki sprawiają, że zwykłe słowa pozostają
czytelne. Jednowyrazowa nazwa pisana wielką literą nie jest dopasowywana, gdy występuje zapisana
samymi małymi literami, bo Zima, Kot i Wilk to nazwiska, a „zima” to pora roku; identyfikatory
takie jak VIN czy adres e-mail są dopasowywane bez względu na wielkość liter. Wartość krótsza niż
cztery litery nie jest dopasowywana wewnątrz dłuższego słowa, więc „Jan” nie zabiera „Janusza”;
trzyliterowe nazwisko jest dopasowywane z doklejoną końcówką przypadku, „Lisowi” albo „Lisem” od
Lis, a „Lista” zostaje. Liczba krótsza niż
sześć cyfr, na przykład PIN, nie jest dopasowywana wewnątrz dłuższej liczby, daty, godziny ani
kwoty: „15.04.2025”, „2024-2025”, „2025,50” i „20250” zostają czytelne, gdy PIN to 2025,
a „w 2025 roku” i „PIN/PUK 2025/36912874” już nie.

**Token, który sam wpiszesz, pozostaje twój.** Znacznik taki jak `<PESEL_1>` w twoim własnym
tekście nigdy nie zostanie przydzielony prawdziwym danym. Trafia do mapowania jako odpowiadający
samemu sobie, więc ta rezerwacja obowiązuje także w kolejnych turach.

**Mapowanie to wrażliwa połowa.** `result.anonymized` zawiera token w miejscu wszystkiego, co
znalazły detektory, a jawnym tekstem tylko to, co przeoczyły; `result.mapping` to klucz, który to
odwraca. Przechowuj mapowanie tak samo jak oryginalny dokument;
[plik klucza](#przechowywanie-mapowania-plik-klucza-i-raport) trzyma je zaszyfrowane hasłem.

**Wysyłasz rozmowę ponownie?** `mask_known_values(text, mapping)` maskuje w tekście zamaskowanym
wcześniej każdą wartość, którą mapowanie już zawiera, na przykład w historii wysyłanej ponownie po
tym, jak nowa wartość dostała swój token. Samo nazwisko osoby z mapowania też jest maskowane, jako
`<OSOBA_1:nazwisko>`. To samo wywołanie sprawdza treść przed wysłaniem:
`mask_known_values(payload, mapping) == payload` oznacza, że żadna wartość z mapowania nie została
w miejscu, w którym biblioteka by ją zamaskowała. Telefon zapisany w mapowaniu z +48 jest znajdowany
także bez niego, polski rachunek i NIP także bez PL, a numer KRS, po swojej etykiecie, także bez
zer. Dla całego ciała żądania, tekstu, bajtów albo wartości jak w JSON-ie,
`leaked_tokens(body, mapping)` podaje tokeny, których wartości nadal by wyszły, nigdy same
wartości, więc wynik można zapisać w logu; bramka sprawdza tak każde wywołanie. Obiekt, który nie
jest JSON-em, na przykład data, `Decimal` albo własna klasa wiadomości klienta API, to `TypeError`, bo
pusta lista mówiłaby, że nic z niego nie wycieka: podaj `default=str` albo funkcję, którą zapisujesz
ciało żądania jako JSON.

**Własne słowa.** Wewnętrzne nazwy, których żadna reguła nie może znać, takie jak kryptonim projektu
albo nazwa klienta, trafiają na denylistę i są maskowane wszędzie, gdzie się pojawią, bez względu na
wielkość liter, także rozdzielone podziałem wiersza:

```python
guards = default_guards(denylist=["Projekt Wichura", "Zakład Nowak"], with_ner=False)
```

Firma wpisana z formą prawną, „Siłownia Testowa Sp. z o.o.”, zostanie znaleziona także bez niej,
jeśli zostają co najmniej dwa słowa, zapisane jak na liście albo wielkimi literami, a wpisany numer
z co najmniej dziewięciu cyfr, na przykład NIP, bez względu na to, jak pogrupowano jego cyfry.

**Sprawdzanie odpowiedzi.** Po przywróceniu `anonymizer.sweep(restored, mapping)` zgłasza tokeny
wymyślone przez model i dane osobowe, które dodała jego odpowiedź: `report.is_clean`, a jeśli
chcesz się im przyjrzeć, `report.unknown_tokens` i `report.new_spans`.

## Przechowywanie mapowania: plik klucza i raport

Mapowanie zamienia tokeny z powrotem na imiona i nazwiska, więc trzeba je przechowywać tak samo
starannie jak oryginalny dokument. `pip install "polanon[keyfile]"` dodaje dla niego plik
zaszyfrowany hasłem, który można przechowywać, archiwizować albo przenieść na inny komputer:

```python
from polanon.keyfile import load_mapping, save_mapping

save_mapping(result.mapping, "umowa.key", password)
mapping = load_mapping("umowa.key", password)  # na dowolnym komputerze, z tym samym hasłem
print(Anonymizer.restore(answer, mapping))
```

Mapowanie jest szyfrowane AES-256-GCM kluczem, który Argon2id wyprowadza z hasła przy 64 MiB
pamięci, 3 przebiegach i 4 torach, jak zaleca RFC 9106. Sól i nonce są nowe przy każdym zapisie
i leżą w nagłówku pliku, który szyfrowanie uwierzytelnia razem z mapowaniem. Błędne hasło zgłasza
`WrongPasswordError`; plik, który nie jest plikiem klucza, jest ucięty albo został zmieniony po
zapisaniu, zgłasza `CorruptKeyFileError`, a plik zapisany przez nowszą wersję polanon
`UnsupportedKeyFileError`. Wszystkie trzy są `KeyFileError`, czyli `ValueError`, i żaden komunikat
nie zawiera wartości ani hasła. Kto zdobędzie plik, może próbować haseł, płacąc za każde jednym
przebiegiem Argon2id, więc długie hasło chroni plik, a krótkie nie: cztery cyfry padają w około
dwadzieścia minut. Hasło krótsze niż 12 znaków, liczba krótsza niż 16 cyfr, kilka powtarzanych
znaków oraz popularne słowo albo rząd klawiszy z małym dodatkiem, `password1234` czy
`qwertyuiop12`, dają ostrzeżenie, także w wierszu poleceń. Zapis zastępuje istniejący plik dopiero wtedy, gdy
nowy jest w całości na dysku, a przez dowiązanie symboliczne zastępuje plik, na który ono wskazuje.

`replacement_report` wypisuje, co maskowanie zastąpiło tokenami, do dokumentacji, której wymaga
ochrona danych osobowych: każdy token, jego typ, oryginał i to, ile razy występuje w zamaskowanym
tekście, także jako token osoby w innym przypadku, na przykład `<OSOBA_1:celownik>`. Samo nazwisko
ma własny wiersz z tokenem, pod którym trzyma je mapowanie, na przykład
`<OSOBA_1:nazwisko:celownik>` dla „Kowalskiemu”, i typem `PERSON`. Każdy token w tekście liczy się
przy tym kluczu mapowania, z którego przywracanie bierze dla niego wartość, więc liczby zgadzają
się z tym, co przywracanie zastępuje. Nie wymaga żadnego extra:

```python
from polanon.report import replacement_report

report = replacement_report(result)  # albo replacement_report(mapping, masked_text)
report.save("zamiany.csv")  # otwiera się w Excelu; czyta go tylko właściciel
report.save("ewidencja.csv", originals=False)  # tokeny, typy i liczby, bez oryginałów
report.to_json()  # [{"token": "<OSOBA_1>", "entity_type": "PERSON", "original": ..., "occurrences": 1}]
```

**Raport zawiera oryginały.** Przechowuj go, przesyłaj i usuwaj tak samo jak mapowanie albo pomiń je
przez `originals=False`, gdy ewidencja potrzebuje tylko tego, co i ile razy zastąpiono. `save`
zapisuje JSON dla nazwy kończącej się na `.json`, a CSV dla każdej innej. W CSV
wartość, którą arkusz kalkulacyjny odczytałby jako formułę, na przykład numer telefonu zaczynający
się od „+”, jest poprzedzona apostrofem, więc arkusz ją pokazuje i niczego nie uruchamia; JSON
zawiera każdą wartość dokładnie. Znacznik wpisany przez ciebie, który w mapowaniu odpowiada samemu
sobie, niczego nie zastąpił i nie ma wiersza.

Z wiersza poleceń `--save-key` zapisuje mapowanie w pliku klucza, zamiast je wypisywać, a `--report`
zapisuje raport: jako JSON dla nazwy kończącej się na `.json`, a jako CSV dla każdej innej,
z `--report-without-originals` bez oryginałów.
`--key` odczytuje plik klucza: `--restore` przywraca z jego mapowaniem, a maskowanie zaczyna od
niego, więc kolejny dokument tej samej sprawy dostaje tokeny z pierwszego. Maskowanie z `--key`
wymaga `--save-key`, który zapisuje powiększone mapowanie, także do tego samego pliku, albo
`--mapping`, który zapisuje jego kopię jako zwykły JSON: mapowanie z pliku klucza nigdy nie jest
wypisywane, więc pominięcie jednej opcji nigdy nie wyrzuci go do terminala ani do logu.

```bash
polanon --file umowa.txt --save-key sprawa.key --report umowa.csv > masked.txt
polanon --file aneks.txt --key sprawa.key --save-key sprawa.key > aneks-masked.txt
polanon --restore --key sprawa.key --file answer.txt  # przywrócone tokeny z obu dokumentów
```

Odpowiedź, która jest plikiem, na przykład DOCX zmieniony przez model, przywraca się do pliku z `--out`,
tak jak opisują [Dokumenty](#dokumenty-pdf-docx-xlsx-i-skany).

Hasło pochodzi ze zmiennej środowiskowej `POLANON_KEY_PASSWORD` albo jest pytane w terminalu: dwa
razy dla samego `--save-key`, a raz z `--key`, bo plik klucza sam rozpoznaje błędne hasło;
`--save-key` zapisuje wtedy z tym samym hasłem. Nigdy nie jest argumentem, bo argumenty mogą
odczytać inni użytkownicy komputera z listy procesów. Błędne hasło albo plik, który nie jest
plikiem klucza, jest ucięty albo został zmieniony, zatrzymuje polecenie, zanim cokolwiek zostanie
zamaskowane czy zapisane, z komunikatem, który podaje nazwę pliku, ale żadnej wartości. Plik
klucza jest zastępowany dopiero wtedy, gdy nowy jest w całości na dysku, a plik, który czyta
`--key`, może nadpisać tylko `--save-key`. `--restore` bierze mapowanie z `--mapping` albo
z `--key`, nigdy z obu naraz, a `--report` liczy wtedy tokeny przywracanego zamaskowanego tekstu,
na przykład odpowiedzi modelu.

## Co maskować

`Anonymizer(guards)` maskuje `DEFAULT_ENABLED`: każdy typ z `ENTITY_TYPES` oprócz `DATE`
i `BUSINESS_DOCUMENT`. Data rzadko kogoś identyfikuje, a po zamaskowaniu każdego terminu model nie
jest w stanie odpowiedzieć; numer faktury albo zamówienia nikogo nie nazywa, ale kto ma system firmy,
znajdzie po nim kupującego, więc włącz go tam, gdzie to ważne.
Data urodzenia natomiast kogoś identyfikuje, więc data po „ur.”, „data urodzenia”, „DOB” albo
„geb.” ma własny typ, `BIRTH_DATE`, i pozostaje zamaskowana. Przekaż `enabled`, żeby wybrać
samodzielnie:

```python
from polanon import DEFAULT_ENABLED, ENTITY_TYPES, Anonymizer, default_guards

guards = default_guards(with_ner=False)
Anonymizer(guards, enabled=DEFAULT_ENABLED | {"DATE"})  # także daty
Anonymizer(guards, enabled=DEFAULT_ENABLED | {"BUSINESS_DOCUMENT"})  # także faktury i zamówienia
Anonymizer(guards, enabled={"PESEL", "NIP", "IBAN"})  # tylko identyfikatory
list(ENTITY_TYPES)  # wszystkie nazwy, których można użyć
```

Nazwa, która nie jest ani wbudowana, ani zadeklarowana w `entity_types` któregoś detektora,
powoduje wyjątek `ValueError`, więc literówka w rodzaju `"PERSONS"` nie może po cichu wyłączyć
maskowania. `polanon.policy.enabled_entities`, które czyta typy z pola ustawień,
`"pesel, emial, IBAN"`, pomija taką nazwę i zapisuje w logu ostrzeżenie z jej miejscem na liście
i typem, o który pewnie chodziło, `EMAIL`.

Z modelem spaCy `mode` ustala, ile z tego, co model uznaje za nazwę, zostaje zamaskowane. Polski
model bierze angielskie słowa za nazwy, a prompt, narzędzia, kod i logi agenta AI są ich pełne:
„return”, „message” czy „Uncheck” z przycisku stają się tokenami, których model nie przeczyta.
Domyślny `mode="normal"` pomija to, co model znajdzie w angielskim tekście, w kodzie
i identyfikatorach, oraz miejsce zapisane małą literą; ceną jest nazwisko otwierające angielskie
zdanie albo „jadę do gdyni”, które wychodzą bez zmian. `mode="paranoid"` maskuje wszystko:

```python
guards = default_guards(mode="paranoid")
```

Na wywołaniach agenta AI z `benchmarks/` tryb „normal” przepuszcza 2 z 284 oznaczonych wystąpień,
a 2% użyć tokenów nic nie ukrywa; „paranoid” przepuszcza 1, imię zapisane cyrylicą, którego nie
znajduje żaden strażnik, ale nic nie ukrywa ponad połowa użyć. Reguły są w obu trybach te same, więc bez modelu
tryb niczego nie zmienia.

W trybie normalnym filtr ML odrzuca więcej z tego, co model uznaje za nazwę: to regresja
logistyczna, która waży fragment, jego słowa i słowa wokół niego, ich wektory oraz to, co
znalazły tam reguły, dopasowana na publicznych polskich danych. Na każdym benchmarku maskuje
w całości te same wartości, a fragmentów, które niczego nie ukrywają, zostawia mniej więcej
o jedną czwartą mniej: na części OpenPII odłożonej do samego końca 400 zamiast 539. Dokłada około
pół milisekundy do tekstu, który model czyta dwanaście, i niczego nie uczy się z maskowanych
tekstów: trafia do paczki jako gotowe wagi. Jego wagi czytają wektory `pl_core_news_md`, więc
przy innym modelu spaCy decydują same ręczne filtry. Jest domyślnie włączony; jak go dopasowano
i zmierzono, opisują
[notatki z benchmarku](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#the-ml-filter),
a tak zostawia się decyzję samym ręcznym filtrom:

```python
guards = default_guards(ml_filter=False)
```

## Więcej nazw: arbiter

Model spaCy przeoczy nazwę, której nie widział zapisanej w ten sposób: ulicę bez „ul.”, obce
nazwisko po imieniu, dzielnicę po nazwie miasta. `arbiter=True` czyta polskie linie także
[FastPDN](https://huggingface.co/clarin-pl/FastPDN), transformerem CLARIN-PL do polskich nazw
własnych, a między oboma modelami rozstrzyga arbiter, czyli regresja logistyczna:

```python
guards = default_guards(arbiter=True)
```

Potrzebuje `pip install "polanon[arbiter]"`, modelu spaCy i jednorazowego eksportu FastPDN:

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install transformers onnx
python -m polanon.fastpdn        # zapisuje ~/.cache/polanon/fastpdn, około 500 MB
```

torch jest potrzebny tylko do tego jednego uruchomienia; potem arbiter czyta FastPDN samym
onnxruntime. polanon nie rozprowadza FastPDN: model należy do CLARIN-PL, jest na licencji
CC-BY-4.0, a eksport zapisuje tę informację obok modelu.

Trzy reguły ograniczają to, co może zmienić. Osoba albo miejsce, które strażnik spaCy maskuje,
zostaje zamaskowane i znane w dalszej rozmowie: arbiter może je tylko dodawać. Na częściach
testowych OpenPII i KPWr, 5 323 tekstach, nie zostawił jawnie żadnego z 3 946, także wtedy, gdy
padają ponownie; wersja 0.4.5 zostawiała 2, a z nazwanych ponownie 343 z 4 358. To pomiar, nie
dowód; wyszedł tak samo przy najgorszej kolejności wiadomości i przy stałych tokenach. Firm może
być mniej. Organizacje proponuje
wyłącznie model spaCy, więc marka, którą FastPDN zobaczy w polskim zdaniu o giełdzie, zostaje
czytelna, a arbiter może odrzucić organizację modelu spaCy, która nikogo nie nazywa. Linię, która
nie jest polska, czyli angielski tekst, kod albo JSON, rozstrzyga się tak jak u strażnika spaCy.

| Benchmark | Strażnik spaCy | Arbiter |
|---|---:|---:|
| OpenPII, część testowa: wartości zamaskowane w całości, z 5 255 | 4 048 | **4 269** |
| to samo: fragmenty poza wartościami | 282 | **260** |
| OpenPII, część odłożona do samego końca, zmierzona raz, na 0.4.5: wartości w całości | 4 916 | **5 229** |
| to samo: fragmenty poza wartościami | 401 | **346** |
| KPWr, część testowa: osoby, miasta, ulice i firmy w całości, z 1 557 | 1 392 | 1 502 |
| 13 dokumentów z `benchmarks/samples/`: ze 190 wartości, i fragmenty nad niczym | 189, 6 | 188, 6 w 0.5.2, później nie mierzono |
| Wywołania agenta: z 284 wystąpień przepuszczone, i użycia tokenów nad niczym | 2, 6 | 2, 6 |

FastPDN uczył się na części treningowej KPWr, więc wyniki na KPWr są dla niego zbyt łaskawe,
a arbitra dopasowano na wierszach OpenPII podobnych do tych, na których jest mierzony, tak jak
filtr ML. Na zwykłym komputerze 1 000 tekstów OpenPII, wszystkie po polsku, zajmuje 54 s zamiast
17. Wywołania agenta, głównie angielski, kod i JSON, zajmują za pierwszym razem 3,6 s zamiast 2,1,
a gdy historia przychodzi ponownie, w obu wersjach 0,9 s. Zajmuje około 1 GB więcej pamięci. Jak go
dopasowano i zmierzono, opisują
[notatki z benchmarku](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#the-arbiter).
Bramka przyjmuje go jako `--arbiter`.

## Druga opinia: sędzia

Reguły i model językowy przeoczają to, co pozwala kogoś zidentyfikować wyłącznie z kontekstu:
„dyrektor finansowy jedynej huty w mieście”. Sędzia to mały model, który czyta *zamaskowany* tekst
po etapie 1 i oznacza takie fragmenty. polanon ma własnego, do polskiego:
[polanon-judge-1.5B](https://huggingface.co/Boromat/polanon-judge-1.5B-GGUF), czyli Bielika 1.5B
wytrenowanego na tym, co strażnicy zostawiają jawnym tekstem. Uruchom go na własnym komputerze w
llama.cpp, a przegląd nigdy nie opuści twojej sieci:

```bash
llama-server -hf Boromat/polanon-judge-1.5B-GGUF:Q4_K_M --no-jinja -c 2048
```

```python
import asyncio

from polanon import Anonymizer, JudgeError, default_guards
from polanon.judge import RemoteJudge

anonymizer = Anonymizer(
    default_guards(),
    judge=RemoteJudge(base_url="http://127.0.0.1:8080/v1", api_key="local", model="polanon-judge"),
    judge_fallback="block",  # nie idź dalej, gdy sędzia nie działa
)


async def main(text: str) -> None:
    try:
        result = await anonymizer.anonymize(text)
    except JudgeError:
        ...  # sędzia nie działał, a "block" oznacza, że nic nie wychodzi


asyncio.run(main("..."))
```

`RemoteJudge` i `OllamaJudge` odrzucają już przy budowie ustawienie, z którym żadna ocena się nie
uda: pusty model lub klucz, adres bez `http://`, limit czasu, który nie jest większy od zera. Bez
`judge_fallback="block"` taki sędzia zawodził za każdym razem, a każdy tekst szedł dalej po samym
etapie 1.

Potrzebne są `pip install "polanon[ner,judge]"`, model spaCy i `llama-server` z llama.cpp, który
przy pierwszym uruchomieniu pobiera model (973 MB). Nie pomijaj `--no-jinja`: z szablonami Jinja
w llama.cpp każde zapytanie o JSON kończy się na tym modelu błędem. Na publicznych danych
testowych, których nie widział w treningu, wskazuje 90% tego, co domyślni strażnicy zostawiają
jawnym tekstem, przy 1,9 fałszywego alarmu na 100 tekstów. Na sześciu rdzeniach CPU potrzebuje
ok. 1,3 s na tekst i mniej niż 2 GB pamięci. Jak go wytrenowano i zmierzono, opisują
[notatki z benchmarków](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#a-judge-of-what-is-left).
Z `judge_fallback="send_stage1"` wywołanie idzie dalej, gdy sędzia nie działa, a
`result.judge_failed` informuje, że tekst wyszedł po samym etapie 1, tak samo jak ostrzeżenie w logu.

Sędziowie są asynchroniczni, więc `anonymize_sync` odmawia pracy z anonimizatorem, który ma
sędziego. `RemoteJudge` przyjmuje dowolny endpoint zgodny z OpenAI, a `OllamaJudge` model w
Ollamie. Gdy sędzia działa na serwerze poza twoją siecią, zamaskowany tekst ją opuszcza, przez co
jest to narzędzie do testów, a nie mechanizm ochrony prywatności.

## Nazwy, które mają zostać czytelne

Model językowy oznacza „Facebook” czy „Google Ads” jako organizację, przez co maskuje dokładnie to,
czego dotyczy pytanie. Przekaż allowlistę, a te wykrycia zostaną odrzucone przed przydzieleniem
tokenów:

```python
from polanon import WELL_KNOWN_NAMES, Anonymizer, default_guards

anonymizer = Anonymizer(default_guards(), allowlist=WELL_KNOWN_NAMES)
```

Wystarczy dowolna lista nazw: `allowlist=[*WELL_KNOWN_NAMES, "Zorza"]`. Zbudowany z niej `Allowlist`,
którego wymagały wcześniejsze wersje, działa jak dotąd i powstaje raz, gdy dzieli go wiele obiektów
`Anonymizer`.

`WELL_KNOWN_NAMES` zawiera platformy i narzędzia biurowe, urzędy i programy do rozliczeń, takie
jak ZUS, Płatnik, NFZ czy KSeF, oraz modele i narzędzia, które wymienia agent AI, takie jak
OpenRouter, DeepSeek i Home Assistant ze skrótem „HA”, sprzęt, taki jak Dell czy Roborock,
a także języki i narzędzia programistów, takie jak Python, Django, PostgreSQL czy Kubernetes.
Nazwa pasuje też do swoich polskich form
fleksyjnych („Facebooku”, „Canvie”, „ZUS-ie”, „Pythonie”, „Linuksie”, „Home Assistanta”). Odrzucane są tylko wykrycia nazw i tylko wtedy, gdy każde ich słowo jest na liście; identyfikatory,
wpisy z denylisty i wartości zamaskowane już wcześniej w rozmowie pozostają zamaskowane.

Nazwy sądów, prokuratur i urzędów zostają czytelne bez żadnej listy: sąd, jego wydział czy urząd
skarbowy nikogo nie identyfikują, a model piszący do nich pismo potrzebuje ich nazwy. Miejscowość
w takiej nazwie domyślnie zostaje zamaskowana jako miejsce, bo sąd jest tam, gdzie mieszkają
strony, a jego miejscowość podpowiada, gdzie ich szukać:

```python
from polanon import Anonymizer, default_guards

text = "Sąd Rejonowy w Rzeszowie, I Wydział Cywilny, sygn. akt I C 1234/25, sędzia Anna Nowak"
Anonymizer(default_guards()).anonymize_sync(text).anonymized
# "Sąd Rejonowy w <MIEJSCE_1>, I Wydział Cywilny, sygn. akt <SYGNATURA_1>, sędzia <OSOBA_1>"
Anonymizer(default_guards(), institutions="readable_with_town")  # "Sąd Rejonowy w Rzeszowie, ..."
Anonymizer(default_guards(), institutions="masked")  # "<FIRMA_1>, <FIRMA_2>, ...", jak dotąd
```

Rozpoznawane są sądy wszystkich rodzajów razem z wydziałami, „Sąd Rejonowy dla
Krakowa-Śródmieścia w Krakowie, XI Wydział Gospodarczy Krajowego Rejestru Sądowego”, „Naczelny
Sąd Administracyjny”, „Trybunał Konstytucyjny”, a także prokuratury, komornik przy sądzie, urzędy
skarbowe, miast i gmin, starostwa, samorządowe kolegia odwoławcze, policja i Zakład Ubezpieczeń
Społecznych, we wszystkich przypadkach, wielkimi literami i bez polskich znaków. Czytelne zostaje
tylko to, co detektor albo sędzia uznał za organizację lub miejsce w całości wewnątrz takiej
nazwy. Cudzysłów wokół nazwy do niej nie należy: „Sąd Rejonowy w Rzeszowie” w cudzysłowie jest
czytany jak ta sama nazwa bez niego, a znaki cudzysłowu zostają w tekście. Osoba obok niej
(„sędzia Anna Nowak”, „komornik Jan Kowalski”), sygnatura, każdy inny
identyfikator, firma, której nazwa tylko zawiera taką nazwę („Urząd Skarbowy Consulting Sp. z
o.o.”), wpisy z denylisty i każda wartość zamaskowana już wcześniej w rozmowie zostają
zamaskowane. Miejscowość zamaskowana jako czyjeś miejsce zamieszkania jest zamaskowana także
w nazwie sądu czy urzędu, również odmieniona przez przypadki: przy „84-230 Rumia” w adresie
„Urząd Miasta Rumi” wychodzi jako „Urząd Miasta <MIEJSCE_2>”, także
z `"readable_with_town"`. Na OpenPII i KPWr ustawienie domyślne maskuje każdą wartość, którą
maskowało wcześniej, przy 2 fałszywych alarmach mniej; `"readable_with_town"` zostawia jawnymi
3 z 437 miejscowości KPWr, miejscowości sądów i urzędów, które KPWr oznacza jako miejscowości,
i dlatego nie jest domyślne. W wezwaniu z sądu wśród wywołań agenta w `benchmarks/` ustawienie
`"masked"` zasłania sąd, jego wydział, komornika i jego sąd, urząd miasta i prokuraturę
9 tokenami, które nic nie ukrywają, użytymi 12 razy; ustawienie domyślne wysyła każdą z tych
nazw tak, jak jest napisana, poza jej miejscowością. `"masked"` zasłania to, co model
językowy albo twój detektor czyta jako organizację: przy samych regułach sądy i urzędy zostają
takie, jak je zapisano, razem ze swoimi miastami.

## Z czego się składa

| Moduł | Do czego służy |
|---|---|
| `guards/` | deterministyczne detektory. Każdy zwraca obiekty `Span` we współrzędnych oryginalnego tekstu |
| `fastpdn.py` | jednorazowy eksport FastPDN dla arbitra z `guards/arbiter.py` |
| `pipeline.py` | uruchamia detektory w wątku, rozstrzyga nakładające się wykrycia, przydziela stabilne tokeny |
| `policy.py` | taksonomia typów encji i nazewnictwo tokenów (`<OSOBA_1>`, `<PESEL_1>`) |
| `institutions.py` | znajduje nazwy sądów, prokuratur i urzędów, które zostają czytelne |
| `judge/` | opcjonalny drugi etap: model przegląda zamaskowany tekst pod kątem tego, co wciąż pozwala kogoś zidentyfikować |
| `stream_restore.py` | wstawia oryginały z powrotem do odpowiedzi przesyłanej strumieniowo, nie rozcinając tokenu |
| `turn.py` | maskuje jednym mapowaniem wszystko, co wysyła jedno wywołanie modelu, i przywraca to, co wraca |
| `pseudonyms.py` | oblicza stałe tokeny z tajnego klucza, takie same w każdym dokumencie i procesie |
| `index.py` | maskuje dokumenty i pytania dla indeksu wyszukiwania, z magazynem tego, co kryją tokeny |
| `integrations/haystack.py` | komponenty Haystacka, które maskują dokumenty i pytania i przywracają odpowiedzi |
| `gateway/` | bramka zgodna z API OpenAI, uruchamiana na własnym komputerze |
| `output_sweep.py` | oznacza wymyślone tokeny i dane osobowe, które wprowadziła odpowiedź |
| `keyfile.py` | zapisuje mapowanie do pliku zaszyfrowanego hasłem i odczytuje je z powrotem (`polanon[keyfile]`) |
| `report.py` | wypisuje, co zostało zastąpione, token po tokenie, jako CSV albo JSON, do dokumentacji ochrony danych |

## Dodawanie detektora

Utwórz podklasę `Guard`, zwracaj fragmenty we współrzędnych oryginalnego tekstu i uwzględniaj zbiór
`enabled`. Własny typ trafia do `entity_types`, co domyślnie go włącza; staje się etykietą jego
tokenów, więc zapisuje się go wielkimi literami i znakami podkreślenia:

```python
import re

from polanon import Anonymizer, Guard, Span, default_guards


class EmployeeIdGuard(Guard):
    name = "employee_id"
    entity_types = frozenset({"EMPLOYEE_ID"})

    def detect(self, text: str, enabled: set[str]) -> list[Span]:
        if "EMPLOYEE_ID" not in enabled:
            return []
        return [
            Span(m.start(), m.end(), "EMPLOYEE_ID", 1.0, self.name)
            for m in re.finditer(r"\bEMP-\d{5}\b", text)
        ]


anonymizer = Anonymizer([EmployeeIdGuard(), *default_guards(with_ner=False)])  # własny pierwszy
anonymizer.anonymize_sync("Nr pracownika: EMP-11111").anonymized  # "Nr pracownika: <EMPLOYEE_ID_1>"
```

Za wbudowanymi strażnikami własny przegrałby taki remis: one też czytają numer po „Nr pracownika”,
jako `<NR_KLIENTA_1>`.

Gdy wykrycia się nakładają, o tym, które wygrywa, decyduje wynik (score): 1.0 dla wartości, za którą
ręczy suma kontrolna, etykieta albo oficjalny format, 0.85 dla statystycznego przypuszczenia;
znaleziska sędziego mają wynik 0.5. Polskie imię z nazwiskiem ma wynik 0.9, a samo imię 0.8, więc
przypuszczenie, że to miejsce, wygrywa z nim. Sekret jest maskowany w całości, razem ze wszystkim,
co wykryto w jego wnętrzu. Znak cudzysłowu na końcu nazwy, czyli fragmentu typu `PERSON`, `ORG`,
`LOCATION` albo `OTHER`, zostaje w tekście, poza tokenem, czyli „<FIRMA_1>”, chyba że jego para
stoi wewnątrz nazwy, jak w nazwie Spółdzielnia „Zorza”; fragment każdego innego typu jest
maskowany tak, jak zwrócił go twój detektor. Fragment wychodzący poza tekst, typ zapisany
w jakikolwiek inny sposób
albo zapisany tak jak etykieta wbudowanego tokenu (`OSOBA`, `DATA`) powoduje wyjątek `ValueError` z
nazwą twojego detektora. Przy remisie wygrywa detektor stojący wcześniej na liście, więc postaw swój
na początku, żeby zachować jego typ.

Więcej opisuje
[Extending polanon in Python](https://github.com/boromat/polanon/blob/main/docs/EXTENSION_API.md#extending-polanon-in-python):
własny typ, politykę i to, jaki wyjątek daje każda pomyłka.
[`examples/own_guard_offline.py`](https://github.com/boromat/polanon/blob/main/examples/own_guard_offline.py)
to cały skrypt, od którego można zacząć: strażnik sprawdzający cyfrę kontrolną, przy pracy w tekście,
w pliku CSV i w turze.

## Zanim zaczniesz na tym polegać

Maskowanie to pseudonimizacja, a nie anonimizacja w rozumieniu prawa, i żaden detektor nie wyłapuje
wszystkiego. [Model zagrożeń](https://github.com/boromat/polanon/blob/main/docs/THREAT_MODEL.md)
opisuje, co jest objęte ochroną, a co nie, i co pozostaje zadaniem twojej aplikacji, począwszy od
bezpiecznego przechowywania mapowania.

Biblioteka polanon powstała jako silnik maskowania dla [PolGate](https://github.com/boromat/polgate),
samodzielnie hostowanego huba, dzięki któremu zespół może pracować z Claude'em albo GPT na
prawdziwych dokumentach bez wysyłania danych osobowych do dostawcy modelu. Biblioteka nic o nim nie
wie: nie ma w niej HTTP, bazy danych ani ustawień, a jeśli kiedykolwiek zacznie, jeden
z testów nie przejdzie.

## Kto korzysta z polanon

[PolGate](https://github.com/boromat/polgate) to samodzielnie hostowany czat firmowy dla Claude'a
i GPT, zbudowany na bibliotece polanon: każda wiadomość i każdy przesłany dokument są maskowane na
serwerze, zanim dotrą do modelu, a odpowiedź wraca strumieniowo z oryginałami na swoich miejscach.
Dodaje to, czego zespół potrzebuje poza samą biblioteką: zaszyfrowany sejf na mapowanie, retencję,
która usuwa dane, dziennik audytu z typami i liczbą wystąpień oraz panel administratora do
zarządzania polityką, w tym allowlistą i denylistą.

[PolCV](https://github.com/boromat/polcv) pisze CV do polskich ogłoszeń o pracę i potrafi za pomocą
polanon zamaskować imię i nazwisko kandydata, dane kontaktowe i nazwy firm, zanim jakikolwiek tekst
trafi do modelu, a potem wstawić je z powrotem do odpowiedzi. Dodaje własny detektor dla tego, co
już wiadomo z profilu, na przykład dla linku do LinkedIna z imieniem i nazwiskiem, tak jak opisuje
to sekcja [Dodawanie detektora](https://github.com/boromat/polanon/blob/main/README.pl.md#dodawanie-detektora). polanon jest
tam opcjonalny: aplikacja instaluje go na żądanie, komunikuje się z nim przez niewielki most
JSON-lines i nie wysyła zupełnie nic, gdy maskowanie jest włączone, a polanon nie działa.

[AInonim](https://chromewebstore.google.com/detail/ainonim/amodncdmbdpdoljgebacpdhccmphlmgd) to
niezależne rozszerzenie Chrome (autor: Dariusz Koryto, [kod źródłowy](https://github.com/dkoryto/ainonim)),
które maskuje polskie dane osobowe w czatach AI, takich jak ChatGPT, Claude i Gemini, oraz w
formularzach na stronach, zanim tekst zostanie wysłany. Uruchamia detektory regułowe polanon
w samej przeglądarce przez Pyodide (WebAssembly), bez serwera i bez konta, a w odpowiedziach czatu
pokazuje z powrotem oryginały, we właściwym przypadku, tylko na ekranie użytkownika.

## Pisali o polanon

- [unknowNews](https://news.mrugalski.pl/post/833420581541117952/13-listopada-2026), newsletter Jakuba Mrugalskiego, 13 listopada 2026: „polanon -
  zamaskuj polskie dane osobowe przed wysłaniem ich do LLM-a”.
- [blog.prokulski.science](https://blog.prokulski.science/2026/11/16/pamiec-agentow-ai-polskie-pesel-e-w-promptach-i-wykresy-gestosci-w-power-bi/),
  cotygodniowy przegląd Łukasza Prokulskiego, 16 listopada 2026: jak polanon odwracalnie maskuje
  PESEL, NIP i IBAN, także imiona i nazwiska w każdym przypadku, zanim tekst trafi do modelu
  językowego.

## Współtworzenie

Mile widziane są zgłoszenia błędów i przeoczonych wartości oraz nowe detektory: zobacz
[CONTRIBUTING.md](https://github.com/boromat/polanon/blob/main/CONTRIBUTING.md). Sposób na
przemycenie oryginalnej wartości przez maskowanie to problem bezpieczeństwa: zgłoś go prywatnie, tak
jak opisuje [SECURITY.md](https://github.com/boromat/polanon/blob/main/SECURITY.md).

Licencja MIT.
