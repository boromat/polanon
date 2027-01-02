# polanon

[![CI](https://github.com/boromat/polanon/actions/workflows/ci.yml/badge.svg)](https://github.com/boromat/polanon/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://github.com/boromat/polanon/blob/main/pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/boromat/polanon/blob/main/LICENSE)

**English** | [Polski](https://github.com/boromat/polanon/blob/main/README.pl.md)

**Reversible PII masking for LLM calls, Polish-first.** Mask personal data before a prompt leaves
your network, send only tokens to the model, and put the originals back into its answer, even
while it streams. Pure Python: the standard library is the whole core.

**Not a developer?** Use [PolAnon in your browser](https://boromat.pl/en/polanon/): free, nothing to
install, no account. Paste a text or add Word, Excel, PDF, CSV, TXT or JSON files, copy or download
the masked version, and paste the AI's answer back to see the real data in it. The masking runs on
your own device and your text is not sent anywhere. It does not read scans or photos, and it runs the
rules alone, without the language model: on public Polish text they mask 60% of values whole, against
77% with the spaCy model. Read the result before you send it, and hide by hand what the rules missed.

[Written about us](https://github.com/boromat/polanon#written-about)

<p align="center"><a href="https://boromat.pl/en/polanon/"><img src="https://raw.githubusercontent.com/boromat/polanon/main/docs/try-demo.svg" alt="Try polanon in your browser"></a></p>

**Without writing code**, with the gateway in Docker. Claude Code, n8n, Open WebUI, LibreChat,
Hermes Agent and any other tool that speaks the OpenAI or Anthropic API keep working as they did,
and every call is masked before it leaves:

```bash
export POLANON_UPSTREAM_KEY=sk-...                 # your provider's key
export POLANON_GATEWAY_KEY=$(openssl rand -hex 16)  # the key your tools will send
docker run --rm -p 127.0.0.1:8787:8787 -e POLANON_UPSTREAM_KEY -e POLANON_GATEWAY_KEY \
    ghcr.io/boromat/polanon-gateway:0.7 --upstream https://api.openai.com/v1
```

Then give the tool `http://127.0.0.1:8787/v1` as its base URL and the value of
`POLANON_GATEWAY_KEY` as its API key. One gateway serves one provider: for Claude Code start
another with `--upstream https://api.anthropic.com/v1`, an Anthropic key and
`-p 127.0.0.1:8788:8787`, then run
`ANTHROPIC_BASE_URL=http://127.0.0.1:8788 ANTHROPIC_API_KEY=$POLANON_GATEWAY_KEY claude`. Every
tool, the gateway without Docker, and what it does with a call are in
[the gateway's section](#a-gateway-for-any-openai-compatible-tool).

**In Python**, in your own code: mask a text, send it, restore the answer.

<p align="center"><img src="https://raw.githubusercontent.com/boromat/polanon/main/docs/demo.svg" alt="polanon in a terminal: masking a Polish text in Python and restoring the answer, the gateway in Docker in front of a tool, and the scores against Presidio"></p>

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

answer = "Korekta dla <OSOBA_1:dopełniacz> jest gotowa. Klient: <OSOBA_1>"  # what the model replied
print(Anonymizer.restore(answer, result.mapping))
# Korekta dla Jana Kowalskiego jest gotowa. Klient: Jan Kowalski
```

The model only ever sees `<OSOBA_1>`: with the case after a colon where the text declined the name,
and alone where a name stands in the nominative. The mapping that turns it back into a name never
leaves your process. `anonymize_sync` works in scripts, Django and Flask views, Celery tasks and notebooks; in
async code, `await anonymizer.anonymize(...)` does the same work in a worker thread.

## What it protects, and what it does not

PolAnon masks personal data and secrets on your machine, for anyone who sends documents, chats or an
agent's calls to a language model: the provider gets tokens, and the answer is restored locally.
This is pseudonymisation, not anonymisation: whoever holds the mapping can undo it.

| Where the evidence is | In short |
|---|---|
| Effectiveness | On 5,255 values of [public Polish data it was never tuned on](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#on-data-polanon-was-never-tuned-on), masked whole: 60% by the rules alone, 77% with the spaCy model, 96% with the arbiter and the judge; Presidio 66% |
| Tests and attempts to get around it | First results on texts by a language model that had not seen the rules, with the spaCy model: [189 of 256](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#numbers-of-people-cards-meters-and-other-countries), [146 of 172](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#claims-cards-plates-and-streets-without-a-number), [279 of 322](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#company-paperwork-and-papers-from-abroad) and [213 of 278](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#letters-chats-reports-and-the-numbers-of-trade) values. [CI](https://github.com/boromat/polanon/blob/main/.github/workflows/ci.yml) runs the tests on Linux and Windows |
| Use in practice | [Three applications](#used-by) built on it, and [the gateway](#a-gateway-for-any-openai-compatible-tool) for tools you do not write; in [nine invented calls of an AI agent](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#an-ai-agents-calls) 2 of 284 marked occurrences leaked with the spaCy model |
| Repeating it and reusing it | 68 invented [texts](https://github.com/boromat/polanon/tree/main/benchmarks/samples) with their [annotations](https://github.com/boromat/polanon/tree/main/benchmarks/gold), [the scripts](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#running-it), [examples to run](#examples-to-run); MIT license |
| Limits | The [threat model](https://github.com/boromat/polanon/blob/main/docs/THREAT_MODEL.md#what-is-not-protected), and [what the benchmark does not prove](https://github.com/boromat/polanon/blob/main/benchmarks/README.md) |

**Protected.** API keys and tokens in known formats, also joined to a name with "_" or written in
pieces joined with "+"; keys and tokens named in words or by a label; JWTs, signed or not; private
keys; passwords after a label. Payment cards and IBANs with a valid checksum, IPv4 and IPv6
addresses, e-mail addresses, Polish and international phone numbers, North American ones also without
a label. PESEL, NIP, REGON and Polish ID cards, and other countries' national numbers after their
label. Listed Polish first names with their surnames; with the spaCy model, more people, places and
organisations in Polish text. Escapes, HTML entities and zero-width characters inside a value do not
hide it. The whole list is in [What it detects](#what-it-detects).

**Not protected.** Secrets split by spaces or line breaks; secrets reversed or base64-encoded, with no
label; numbers that fail their checksum and have no label; names no rule or model knows; people
identified by context alone. Images: the gateway refuses them by default, and only
[documents](#documents-pdf-docx-xlsx-and-scans) are read by OCR, with the `ocr` extra. Left readable
on purpose: dates other than birth dates, invoice numbers, subnet masks, 127.0.0.1 and 0.0.0.0, the
addresses reserved for documentation (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24), numbers of
zeros alone with no label, and version numbers written as such, "v1.2.3". PolAnon does not allow or
block an agent's tool calls: the gateway puts the real values back into a tool's arguments, and where
the tool then sends them is the application's decision.

**Try it.** `pip install polanon`, then, with invented data:

```console
$ polanon "Jan Kowalski, PESEL 50810112354, jan.kowalski@example.com"
<OSOBA_1>, PESEL <PESEL_1>, <EMAIL_1>
{
  "<OSOBA_1>": "Jan Kowalski",
  "<PESEL_1>": "50810112354",
  "<EMAIL_1>": "jan.kowalski@example.com"
}
```

**As one function**, [`examples/redact_offline.py`](https://github.com/boromat/polanon/blob/main/examples/redact_offline.py):
the rules alone, with no model to download, ready in a second or two:

```python
from polanon import mask


def redact(text: str) -> str:
    return mask(text, with_ner=False).anonymized


redact("Jan Kowalski, PESEL 50810112354")  # "<OSOBA_1>, PESEL <PESEL_1>"
```

**Repeat it from a clone.** `pip install -e ".[dev,ner]"` and
`python -m spacy download pl_core_news_md`, then `pytest` for the tests, `python benchmarks/run.py --ner`
for the sample documents, `python benchmarks/run_agent.py --ner` for the agent's calls and
`python benchmarks/run_external.py` for the public data, which it downloads. Presidio and the judge
need [a few commands more](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#running-it).

## Quick start

Three steps, with nothing to install but `polanon`, no key and no network. All the data is invented.

**1. See it work.** `pip install polanon`, then in a terminal. The masked text goes to stdout, the
mapping, which undoes the masking, to stderr:

```console
$ polanon "Jan Kowalski, PESEL 50810112354"
<OSOBA_1>, PESEL <PESEL_1>
{
  "<OSOBA_1>": "Jan Kowalski",
  "<PESEL_1>": "50810112354"
}
```

**2. Mask a conversation.** Pass the mapping of each result to the next call, so a person keeps one
token. The model sees tokens only, and the answer comes back with the names, in the case it asks for:

```python
from polanon import Anonymizer, default_guards

anonymizer = Anonymizer(default_guards(with_ner=False))

first = anonymizer.anonymize_sync("Jan Kowalski, PESEL 50810112354, prosi o fakturę.")
print(first.anonymized)
# <OSOBA_1>, PESEL <PESEL_1>, prosi o fakturę.

# The next message of the same conversation, with the mapping of the last one.
second = anonymizer.anonymize_sync(
    "Odpisz Janowi Kowalskiemu, że Anna Nowak ją wysłała.", first.mapping
)
print(second.anonymized)
# Odpisz <OSOBA_1:celownik>, że <OSOBA_2> ją wysłała.

answer = "Szanowny Panie <OSOBA_1:wołacz>, fakturę wysłała <OSOBA_2>."  # what the model replied
print(Anonymizer.restore(answer, second.mapping))
# Szanowny Panie Janie Kowalski, fakturę wysłała Anna Nowak.
```

**3. See a whole turn with a tool.** From a clone of this repository, with a stand-in for the model:
[`examples/tools_offline.py`](https://github.com/boromat/polanon/blob/main/examples/tools_offline.py)
prints what the model received and what the reader gets.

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

| What next | Where |
|---|---|
| What it protects, the evidence and the limits | [What it protects, and what it does not](#what-it-protects-and-what-it-does-not) |
| Places, and names no rule can see | the `ner` extra, in [Install](#install) |
| Claude, GPT or a local model, streamed | [With Claude, GPT or a local model](#with-claude-gpt-or-a-local-model) |
| A script for your case | [Examples to run](#examples-to-run) |
| Chats with tools | [A chat turn with tools](#a-chat-turn-with-tools) |
| A tool you do not write yourself | [the gateway](#a-gateway-for-any-openai-compatible-tool) |
| PDF, Word and Excel files | [Documents](#documents-pdf-docx-xlsx-and-scans) |
| What is masked, and how to change it | [Every type](#every-type), [Choosing what to mask](#choosing-what-to-mask) |
| A value of your own kind | [Adding a detector](#adding-a-detector) |
| What it does not protect | [Before you rely on it](#before-you-rely-on-it) |

### One text, one call

For one text with the default settings, `mask` needs no `Anonymizer`, and the result restores the
answer itself:

```python
from polanon import mask, restore

result = mask("Jan Kowalski prosi o fakturę.", with_ner=False)
print(result.anonymized)
# <OSOBA_1> prosi o fakturę.
print(result.restore("Faktura dla <OSOBA_1:dopełniacz> jest gotowa."))
# Faktura dla Jana Kowalskiego jest gotowa.
print(restore("Dzień dobry <OSOBA_1>", result.mapping))  # the same, from a mapping you kept
# Dzień dobry Jan Kowalski
```

`mask(text)` alone reads the text with the spaCy model too, and raises `NerModelUnavailableError`
where it is not installed, rather than mask less without a word; `with_ner=False` uses the rules
alone. The guards are built once and kept for the process. Pass `result.mapping` as the second
argument with the next text of a conversation. For any other setting build an `Anonymizer`:
without guards, `Anonymizer()` takes `default_guards()`. For type hints, `polanon` exports `Mode`,
`Institutions`, `UnknownBlocks` and `JudgeFallback`, the values `mode`, `institutions`,
`unknown_blocks` and `judge_fallback` take.

### When it does not do what you expect

| What you see | Why, and what to do |
|---|---|
| A name or a town stays readable | The rules know listed first names, and values beside a label. Add the model with `default_guards()` or `--ner`, or name the term: `default_guards(denylist=["Zorza"])` |
| `NerModelUnavailableError` | The spaCy model is missing. Run the two commands the message gives, or take `with_ner=False` |
| "Facebook" or another public name becomes a token | `Anonymizer(guards, allowlist=WELL_KNOWN_NAMES)`, or a list of your own |
| Dates stay readable | They do by default, birth dates apart: `enabled=DEFAULT_ENABLED \| {"DATE"}` |
| The number of an invoice or an order stays readable | It does by default: `enabled=DEFAULT_ENABLED \| {"BUSINESS_DOCUMENT"}` |
| A value from a JSON file comes back as `\u017baneta` or with `\"` in it | `mask_file` keeps it as the file spells it, for the copy restored as a whole. Mask the records instead: `anonymizer.turn().mask_data(json.loads(text))` |
| The restored answer still holds `<OSOBA_2>` | The mapping is of an earlier call, or the model made the token up: restore with the last `result.mapping`, and see `anonymizer.sweep` |
| Two people get the same `<OSOBA_1>` | Each call started anew: pass `result.mapping` to the next one |
| `anonymize_sync` refuses an anonymizer with a judge | A judge is asynchronous: `await anonymizer.anonymize(text)` |
| `MaskingUnavailableError` | Masking failed, so send nothing. The message names the guard that failed and its line |
| The gateway refuses a call with an image | It cannot mask one: `--drop-unsupported` leaves images out |
| The gateway starts, and every call ends in a 404 from the provider | Most providers want `/v1` at the end of `--upstream` |

## Why another PII library

General-purpose tools are built around English. Polish data needs three things they do not do out
of the box:

- **Checksums.** A PESEL, NIP, REGON, ID card number, IBAN or payment card is validated, not just
  pattern-matched: the checksum rejects most random digit strings (for a PESEL, together with the
  birth date, about 98% of them), while a valid number always passes. KRS numbers, which have no
  public checksum, and passports are recognised next to their label as well. Eleven digits right
  after the word PESEL are masked even with a typo in them. A PESEL that lost the zeros in front, as
  Excel leaves it, is masked after that word and under it in a table; ten digits with no such word
  are masked where they give a birth in 2000-2009, are no NIP and nothing says they number something
  else, "nr zamówienia" or "zł".
- **Seven grammatical cases.** "Jan Kowalski", "Jana Kowalskiego" and "z Janem Kowalskim" are the
  same person. Polish first names are recognised in every case, in lowercase and typed without
  Polish letters, together with the surname that agrees with them, without any language model.
- **Polish model labels.** Polish spaCy models tag people as `persName`, not `PERSON`. A pipeline
  configured for English labels finds no names at all, and says nothing about it.

It also reads foreign invoices: EU, UK and Swiss VAT numbers, company register numbers, Bankgiro,
Plusgiro and sort codes, international phone numbers, street addresses and postcodes.

## How it compares

<p align="center"><img src="https://raw.githubusercontent.com/boromat/polanon/main/docs/comparison.svg" alt="polanon and Presidio on Polish data polanon was never tuned on: values masked whole, false alarms, by kind of value, and people in real Polish text"></p>

|  | polanon | [Presidio](https://github.com/data-privacy-stack/presidio) | [pii-veil](https://pypi.org/project/pii-veil/) | [piimask](https://pypi.org/project/piimask/) |
|---|---|---|---|---|
| Restores the model's answer | Yes, from stable tokens such as `<OSOBA_1>`, also while it streams | Not built in: its deanonymizer decrypts spans at known positions; its docs include a sample that restores an LLM answer | Yes, from stable tokens and a saved mapping | Yes, from stable tokens |
| Polish identifiers with a checksum | PESEL, NIP, REGON, ID card, IBAN, payment cards | PESEL; IBAN and payment cards in general | PESEL, NIP, REGON, IBAN, payment cards; ID card and passport by pattern only | None; IBAN and payment cards in general |
| Polish names in every grammatical case | For listed first names and the surnames that agree with them, without a language model; spaCy adds the rest | With a Polish spaCy model and its `persName` label mapped | Not detected | Not detected; its README suggests adding an NER model |
| What the core needs | Nothing beyond the standard library | spaCy, numpy, pydantic and a few more; a language model only for names and places | pii-core and typer | Nothing beyond the standard library |
| On Polish data neither was tuned on ([OpenPII, KPWr](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#on-data-polanon-was-never-tuned-on)) | 77% of 5,255 values masked whole with `pl_core_news_md`, 282 false alarms; 81% and 260 with the [arbiter](#more-names-the-arbiter); 96% and 274 with the arbiter and [its judge](#a-second-opinion-the-judge); 90% of people in real text, 98% with both | 66%, 2,640 false alarms; 90% of people (presidio-analyzer 2.2.366, same model) | Not measured | Not measured |
| On polanon's own [sample documents](https://github.com/boromat/polanon/blob/main/benchmarks/README.md), tuned on | 99% fully masked with `pl_core_news_md`, 96% with rules alone | 67% with the same model | Not measured | Not measured |
| License | MIT | MIT | Apache-2.0 | MIT |

Compared from each project's own documentation and source on 3 November 2026; measured on 17
November 2026, and again on 30 December 2026 for polanon after 0.6.0, with its judge.
Only Presidio was run, with the scripts in `benchmarks/`. polanon's own thirteen
documents are not neutral ground: its author wrote them and tuned its rules on them, and Presidio
had only the Polish model, also for the three invoices from abroad. The Polish rows of ai4privacy's
OpenPII and CLARIN-PL's KPWr are: polanon was never tuned on the parts measured, and on them the
gap narrows to eleven points and over nine times fewer false alarms, with a tie on people, where the same
spaCy model does the work. Presidio wins on random codes written without a label, which it reads
with low-score patterns that also mark product codes and order numbers. polanon's own judge, a model
that reads the masked text on your machine, takes such codes from their context instead: with the
arbiter and the judge, polanon masks 96% of those values with 274 false alarms and 98% of the
people, at about 1.3 s a text more on six CPU cores. Each has its place:
Presidio for many languages, structured data and its Azure integration; pii-veil for Polish
identifiers under Apache-2.0 when names do not matter; piimask for language-neutral identifiers
(e-mail, phone numbers, payment cards, IBAN, IP addresses, URLs) and US social security numbers,
with fake-value, hashing and partial strategies and an encrypted vault. polanon is for Polish text
on its way to a model, where the names in it
and the restored answer matter as much as the numbers.

## Install

| You want | Install |
|---|---|
| Identifiers, contacts, secrets, Polish names, companies by legal form | `pip install polanon` |
| Also places, and names and organisations no rule can see | `pip install "polanon[ner]"` then `python -m spacy download pl_core_news_md` |
| More people and places, with FastPDN beside the spaCy model ([the arbiter](#more-names-the-arbiter)) | `pip install "polanon[arbiter]"`, the spaCy model, then `python -m polanon.fastpdn` once |
| The stage-2 judges ([polanon's own](#a-second-opinion-the-judge) in llama.cpp, or another model) | `pip install "polanon[judge]"` |
| The mapping in a [key file](#keeping-the-mapping-a-key-file-and-a-report) encrypted under a password | `pip install "polanon[keyfile]"` |
| Components for [Haystack 3](#with-haystack) pipelines | `pip install "polanon[haystack]"` |
| A [gateway](#a-gateway-for-any-openai-compatible-tool) for tools that use the OpenAI API | `pip install "polanon[gateway,ner]"` |
| Text out of PDF, DOCX and XLSX files, and [masked copies](#documents-pdf-docx-xlsx-and-scans) of them | `pip install "polanon[docs]"` |
| Scans and photos too, read by OCR | `pip install "polanon[docs,ocr]"` and tesseract with its Polish data |
| A PDF with its values [blacked out for good](#blacked-out-for-good) | `pip install "polanon[blackout]"`, and `ocr` with tesseract for scans |
| The gateway as a Docker image, with the spaCy model inside | `docker pull ghcr.io/boromat/polanon-gateway:0.7` |

Then use `default_guards()` with the model, or `default_guards(with_ner=False)` without it.
Another spaCy model is one argument away: `default_guards(spacy_model="pl_core_news_lg")`, or a
model's directory as a `str` or a `Path`. A `with_ner` that is None or a text, as a setting nobody
read gives, is a `TypeError`, not a quiet `False`.
Package names copied from pip work too (`pl-core-news-lg`). A local model directory can be passed
as a path; it must contain `meta.json` and `config.cfg`. Missing packages or model directories are
reported when the guards are built, while the model itself loads on first use.
An installed model package takes priority over a local path with the same name.

## Upgrading to 0.5

0.5 masks more by default, leaves the names of courts and offices readable, and writes a surname
alone with its person's token. Nothing else in the API changed.

- **Six new types, on by default**: land registers `<KW_1>`, land parcels `<DZIALKA_1>`, case
  numbers `<SYGNATURA_1>` (courts, bailiffs, also without "sygn.", prosecutors and notarial
  deeds), GPS coordinates `<GPS_1>`, KSeF invoice numbers `<KSEF_1>` and offices' case
  references `<ZNAK_SPRAWY_1>`. Leave one out with `enabled=`, as for any type, or with `--skip`
  on the command line and in the gateway. Their labels are built in now, so a custom guard's type
  spelled `KW`, `DZIALKA`, `SYGNATURA`, `GPS`, `KSEF` or `ZNAK_SPRAWY` is refused: rename it.
- **Courts, prosecutors' offices and public authorities stay readable**: "Sąd Rejonowy w
  `<MIEJSCE_1>`, I Wydział Cywilny" instead of "`<FIRMA_1>`, `<FIRMA_2>`". The town in the name
  stays masked; `Anonymizer(institutions="readable_with_town")` leaves it readable too, and
  `institutions="masked"`, `--institutions masked` on the command line and in the gateway, masks
  the whole name as 0.4 did.
- **A surname written alone keeps its person's token**: "Kowalskiemu" after "Jan Kowalski" goes out
  as `<OSOBA_1:nazwisko:celownik>`, not as a second person. Every restore understands it. Code that
  reads masked text with a token pattern of its own should use `CASED_TOKEN_PATTERN`, which now has
  a `part` group for it.
- **Stable tokens are those of 0.4**, so a key and the tokens it gave keep their meaning. An index
  built with 0.4 holds courts as tokens and the new types in clear, though, while 0.5 masks a
  question the other way round: rebuild it, or mask with `institutions="masked"` until you do.
- The gateway's Docker image moves to the `0.5` tag; `0.4` stays on 0.4.8.

## From the command line

Text comes from the arguments, from a file with `--file`, or from standard input. Masked text goes
to stdout and the mapping to stderr, or to a file with `--mapping`:

```bash
polanon --version  # print the installed version
polanon "Jan Kowalski, PESEL 50810112354"
polanon --file umowa.txt --ner --mapping mapping.json > masked.txt
cat umowa.txt | polanon --ner > masked.txt 2> mapping.json
polanon --restore --mapping mapping.json --file answer.txt  # the model's answer, restored
polanon --json "Jan Kowalski, PESEL 50810112354"  # {"text": "...", "mapping": {...}}
polanon --file umowa.docx --out umowa-zamaskowana.docx --mapping mapping.json  # a masked copy
polanon --restore --file answer.docx --out answer-restored.docx --mapping mapping.json  # a file restored
polanon --file umowa.pdf --out umowa-zaczerniona.pdf --blackout  # black boxes, nothing to restore
polanon --ner --institutions masked --file pismo.txt  # courts and offices masked as well
polanon --skip GPS --skip KW --file pismo.txt  # GPS coordinates and land registers left readable
```

Text given as an argument is for trying the command out: other users of the machine see arguments
in the list of processes, and the shell keeps them in its history. Give real data with `--file` or
through a pipe. The name of a file given without `--file` is refused: its name would be masked, not
what is in it.

`--restore` puts the originals back into masked text, such as the model's answer, with the mapping
`--mapping` wrote, a person named in another case included; a token the mapping does not hold
stays as it is. With `--out` it writes [a restored file](#documents-pdf-docx-xlsx-and-scans) in the
file's own format instead. `--json` writes one JSON object to stdout instead, for a script: the text, and the
mapping unless `--mapping` or `--save-key` takes it. `--save-key` keeps the mapping in a file
encrypted under a password, `--key` reads one back, to restore with it or to mask the next
document of the same case with the same tokens, and `--report` writes what was replaced: see
[Keeping the mapping](#keeping-the-mapping-a-key-file-and-a-report).

The names of courts, prosecutors' offices and public authorities stay readable but for their town,
which stays masked as a place, as [Names that should stay readable](#names-that-should-stay-readable)
describes. `--institutions readable_with_town` leaves the town readable too, and `--institutions
masked` masks the names as any organisation, as earlier versions did; the spaCy model is what reads
such a name as an organisation, so the choice shows with `--ner`. `--skip TYPE` leaves one type
unmasked, named as in [`ENTITY_TYPES`](#choosing-what-to-mask), such as `COORDINATES`, or by its
tokens' label, `GPS`, in any case. It may be given many times and takes types away from those
masked by default, so `DATE` stays off; every other type is masked as before, and a name that is no
type is refused with the list of those that are.

A non-zero exit status means something went wrong and stderr says what. `--file` reads the file's
bytes itself and tells UTF-8, UTF-16 (what Windows PowerShell 5.1 writes with `>`) and cp1250
apart; text it cannot decode for certain is refused rather than masked half-blind. `--ner
--paranoid` masks every name the model finds, also in English prose and code, as
[`mode="paranoid"`](#choosing-what-to-mask) does.

On Windows, prefer `--file` and `--mapping` to pipes and redirection. Windows PowerShell 5.1
re-encodes text piped into a program as ASCII, so Polish letters arrive as `?` and a garbled name
is not recognised, and its `2>` wraps stderr in error records. If you do pipe, run
`$OutputEncoding = [System.Text.UTF8Encoding]::new($false)` first; in `cmd.exe`, run `chcp 65001`.

### Every option

| Option | What it does |
|---|---|
| `TEXT` | text to mask; without it and without `--file`, standard input |
| `--file PATH` | read the text from a file; many times with `--out` |
| `--out PATH` | write a masked copy of the file in its own format, or with `--restore` the file with its originals; with several `--file`, the directory for them |
| `--neutral-names PATH` | name the copies `dokument-1.docx`, `dokument-2.txt`, and write the names of the originals to this file; with `--restore`, give them back |
| `--blackout` | make the `--out` copy of a PDF or a picture one that [cannot be undone](#blacked-out-for-good): pictures of its pages, the values painted black |
| `--mapping PATH` | write the mapping to this file, not to stderr; with `--restore`, read it from there |
| `--restore` | put the originals back into masked text, with `--mapping` or `--key` |
| `--save-key PATH` | write the mapping to a key file encrypted under a password |
| `--key PATH` | read the mapping from a key file, to restore or to mask the next document of a case |
| `--report PATH` | write what was replaced, as CSV, or JSON for a name ending in `.json` |
| `--report-without-originals` | leave the originals out of the report |
| `--json` | write one JSON object to stdout: the text and the mapping |
| `--ner` | also load the spaCy model, for places and more names |
| `--spacy-model NAME` | the model `--ner` loads; `pl_core_news_md` by default; refused without `--ner` |
| `--paranoid` | with `--ner`, mask every name the model finds |
| `--institutions MODE` | names of courts and offices: `readable` (the default), `readable_with_town` or `masked` |
| `--skip TYPE` | leave a type unmasked, by its name or its token's label; many times |
| `--version` | print the version |
| `--help` | print the options |

The exit status is 0 when all went well, 2 for a wrong option or a file that cannot be read, and 3
when something asked for is not installed; stderr says which and what to do. It is 4 when
`--restore` wrote a file with `--out` and tokens are left in it, which stderr lists. `--save-key` and
`--key` take the password from `POLANON_KEY_PASSWORD` or ask for it.

## Documents: PDF, DOCX, XLSX and scans

With the `docs` extra, `polanon.docs` reads documents as text for a model, and writes masked copies
of them in their own format:

```python
from polanon import Anonymizer, default_guards
from polanon.docs import extract_text, mask_file, mask_files

anonymizer = Anonymizer(default_guards(with_ner=False))

text = extract_text("umowa.pdf")  # plain text, cut at 200,000 characters
text = extract_text("umowa.pdf", max_chars=None)  # all of it

result = mask_file("umowa.docx", "umowa-zamaskowana.docx", anonymizer)
result.mapping  # {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": "50810112354", ...}

# The files of one case, with one mapping: a person keeps one token in all of them.
mapping = mask_files(["umowa.docx", "aneks.pdf", "klienci.xlsx"], "zamaskowane", anonymizer)
```

The anonymizer has both as methods too, with no import from `polanon.docs`:
`anonymizer.mask_file("umowa.docx", "umowa-zamaskowana.docx")` and
`anonymizer.mask_files(paths, "zamaskowane")`. Each takes a `mapping` to go on with next.

From the command line, `--file` reads a document as text, and `--out` writes a masked copy of it
instead; with several `--file`, `--out` is the directory for their copies, masked with one mapping.
[`--save-key` and `--report`](#keeping-the-mapping-a-key-file-and-a-report) take that one mapping
for the whole case, the report counting the tokens of every copy:

```bash
polanon --file umowa.docx  # the masked text on stdout, as for a .txt file
polanon --file umowa.docx --out umowa-zamaskowana.docx --mapping mapping.json
polanon --file umowa.docx --file aneks.pdf --file klienci.xlsx --out zamaskowane \
    --save-key sprawa.key --report sprawa.csv
```

| File | Its masked copy |
|---|---|
| DOCX | A DOCX file with its formatting. A table is read by its headings, so a surname or a town alone in a cell is masked under its own. A value that runs across several runs goes into the first run's formatting, and the others lose that text. Every text in the file is masked, also what Word keeps without showing it: text deleted with changes tracked, field codes, link targets, the lists of a form, SmartArt, charts, watermarks, properties. Embedded files, controls, signatures, the thumbnail and the mail merge source are left out. A file with a part that Word shows and this library cannot read (`altChunk`), or with a DTD, is refused with `MaskingUnavailableError`; a "Strict Open XML Document" as `unreadable`: save it as an ordinary DOCX first. |
| XLSX, XLSM | A workbook masked cell by cell with one mapping. A number and a date are read as Excel shows them, so a PESEL kept as a number is masked, also one that lost its zero, and so is a birth date beside its label or under its heading. A formula keeps its code; the text in its quotes, its numbers of eight digits or more and a birth date in it are masked, also a value it puts together or works out, `"508"&"101"&"12354"`, `SUBSTITUTE("508-101-12354","-","")`. Its last result stays for programs that read the copy, unless it was worked out from a masked cell: `=LEFT(A1,3)` would give away a piece of the name, so it is left out, in every cell an array formula fills, until Excel opens the copy and works it out again. Filters, drop-down lists, conditional formatting, scenarios, chart sheets, comments and links are masked as well, and so are the names of sheets, tables, columns and cells, which the formulas follow. **The copy of an .xlsm has no macros, controls or ribbon, and no copy has shapes or text boxes;** a warning in the log says so. A "Strict Open XML Spreadsheet" is refused as `unreadable`. |
| TXT, MD, LOG, JSON, CSV, TSV | The same file in UTF-8, masked as text; a CSV cell by cell, with its delimiter. JSON stays valid: a number that is masked becomes a string, `"<PESEL_1>"`, also in a file with a record in every line. The mapping keeps a value as the file spells it, with its escapes, so restore the copy as a whole; for an answer in words see [`json_offline.py`](https://github.com/boromat/polanon/blob/main/examples/json_offline.py). A PESEL that lost its zero is masked in CSV and JSON as it is in a workbook, and in the other files as in any text. |
| PDF, and pictures by OCR | Text, `.txt` or `.docx`: the layout is not rebuilt. Words broken at the end of a line are joined, and two columns are read one after the other. The fields of a form and the notes on a page follow its text. |

Each file is masked as one text, so a value recognised anywhere in it is masked everywhere in it,
also before the place it was recognised. A number written one digit in a box, in a table of any of
these files, is one value: its token goes into the first box and the others are emptied. Who wrote, changed or commented on a document is cleared
rather than masked. A pivot table keeps a copy of all its source rows, so it is left out of the
masked workbook and its cells stay as values; a chart drops its copies of the cells and reads the
masked ones when the file is opened. A link to another workbook loses its path and the cells kept
from it. Pictures inside a document stay as they are; one named after a person gets another name in
the copy of a DOCX. Everything else is masked, left
out or has the file refused, never copied unread: the
[threat model](https://github.com/boromat/polanon/blob/main/docs/THREAT_MODEL.md#masked-copies-of-office-files)
says which, part by part.

`restore_file` puts the originals back into a masked copy, also after a model or a person has worked
on it, and says which tokens are left:

```python
from polanon.docs import restore_file

done = restore_file("odpowiedz.docx", "odpowiedz-przywrocona.docx", result.mapping)
done.restored  # how many tokens got their value back
done.unknown_tokens  # the tokens left: made up by the model, or bent so that they are none
```

It takes what `mask_file` writes in its own format: DOCX, XLSX, XLSM, TXT, MD, LOG, JSON, CSV and TSV;
not a PDF. A token is restored as in a text, `<OSOBA_1:narzędnik>` to "Janem Kowalskim" and
`<OSOBA_1:nazwisko>` to "Kowalski". In a DOCX a token is found also where it is split across runs,
and its value takes the formatting of the first, in the body, tables, headers, footers, notes,
comments, text boxes, properties and the addresses of links.

- **The restored file holds the originals.** It is readable by its owner only where the system allows,
  and is never written over a file that is there, which could be the original: choose a new name.
- **A workbook gets every value as text.** One that starts with `=`, `+`, `-` or `@` is not a formula
  there, and Excel keeps it as text when the cell is edited. A PESEL that was a number comes back
  as text. Results of formulas that read a restored cell are worked out again when Excel opens the file.
- **A CSV file gets every value as it was**, since it cannot say that a cell is text. A cell that starts
  as a formula does, and is no number such as "+48 601 234 567", gets a warning in the log: import
  such a file as text rather than open it in a spreadsheet.
- **JSON gets a string for `"<PESEL_1>"`**, also where the original was a number: the mapping does not
  tell the two apart, and a number would lose a zero in front. The file stays valid JSON.
- **What the masking took out does not come back**: authors, macros, embedded files, and the boxes of a
  form that were emptied beside the first. The name of a cell or a table stays `OSOBA_1`, and is
  listed in `unknown_tokens`; the title of a sheet comes back in the nominative.

A file is often named after the person it is about, and its name goes wherever the copy goes. Given a
dict to fill, `mask_files` writes the copies under names that say nothing, numbered in the order of
the files, and `original_name` reads the dict back:

```python
from polanon.docs import mask_files, original_name

names = {}
mapping = mask_files(["umowa Anna Nowak.docx"], "kopie", anonymizer, neutral_names=names)
names  # {"dokument-1.docx": "umowa Anna Nowak.docx"}
original_name("dokument-1.docx", names)  # "umowa Anna Nowak.docx"
```

**Keep this table as you keep the mapping**: it holds the names the copies no longer show. Passed
again with the next files of the case, it is gone on with, and a copy that is there already is never
written over. On the command line `--neutral-names` names the file for it, encrypted under the same
password when the command uses a key file, and otherwise plain JSON. `--out` is then always a
directory. With `--restore` a file under its neutral name gets the original's back, and the name is
not printed: stdout says only which directory the file went to.

```bash
polanon --file "umowa Anna Nowak.docx" --out kopie --save-key sprawa.key --neutral-names nazwy.key
polanon --restore --file kopie/dokument-1.docx --out gotowe --key sprawa.key --neutral-names nazwy.key
```

From the command line, `--restore` with `--out` does the same. Where the file goes is printed on
stdout, and how many tokens were restored and which are left on stderr:

```bash
polanon --restore --file odpowiedz.docx --out odpowiedz-przywrocona.docx --mapping mapping.json
polanon --restore --file odpowiedz.xlsx --out odpowiedz-przywrocona.xlsx --key sprawa.key
```

`extract_text` gives a DOCX in its own order, with tables where they stand, text boxes, controls and
text inserted with changes tracked, and its headers, footers and notes at the end. Comments,
properties and deleted text are not in it. What a file shows and this does not read is said in a
warning in the log: a chart or SmartArt in a DOCX, an XFA form in a PDF, and a page of a PDF that is
a picture where OCR is not installed, which the text marks as well. A PDF with neither text nor
pictures, such as one with its letters drawn as lines, is refused as `unreadable` where OCR is
installed, and as `ocr_unavailable` where it is not.

A file gets the safeguards an upload to a server would: an Office file that declares it unpacks
past 200 MB, or past 64 MB of XML read whole, is refused unread, and so is one that asks for far more
than it holds: a masked workbook with over 1,000,000 cells, or merged ranges and links over 250,000
of them, or a formula that cells share when it comes to over 10 million characters in them, a DOCX of over 2,000,000 XML elements, a DOCX read as text with a cell 16,384 columns wide,
and either file when its text comes to over 20 million characters. The reason is
`unpacks_too_large`. A picture of more than 50 million
pixels is not given to OCR, and a damaged file is reported as unreadable without quoting it. OCR
needs the `ocr` extra and the tesseract program with its Polish data, which pip cannot install:
`apt install tesseract-ocr tesseract-ocr-pol` on Debian and Ubuntu, or tesseract's installer for
Windows with Polish ticked.

### Blacked out for good

A masked copy is made to be undone: its mapping restores it. For a document to be shown to somebody
else or published there is `blackout_file`, which covers the values with black boxes and keeps
nothing to restore them from. It takes a PDF or a picture and needs the `blackout` extra:

```python
from polanon import Anonymizer, default_guards
from polanon.docs import blackout_file

anonymizer = Anonymizer(default_guards(with_ner=False))

result = blackout_file("umowa.pdf", "umowa-zaczerniona.pdf", anonymizer)
result.entity_counts  # {"PERSON": 1, "PESEL": 1}
result.page_counts  # {1: {"PERSON": 1, "PESEL": 1}}
result.widened  # what was covered because it could not be read
result.ocr_pages  # the pages OCR read: look at these most closely
```

`anonymizer.blackout_file("umowa.pdf", "umowa-zaczerniona.pdf")` is the same as a method, and
`--blackout` on the command line, which prints the counts to stderr:

```console
$ polanon --file umowa.pdf --out umowa-zaczerniona.pdf --blackout
umowa-zaczerniona.pdf
page 1: PERSON 1, PESEL 1
a value that was not found is still visible: read the copy before you show it
```

A box drawn over a text that is still in the file hides nothing from a program that reads the file.
Here each page is drawn as a picture, the boxes are painted into its pixels, and a new PDF is
written from those pictures alone. It has no text, fonts, form fields, notes, links, attachments or
properties, so the covered values are not in it in any form. The price is that the text of the copy
cannot be selected or searched, and that a screen reader finds none.

The file is read as one text, as for `mask_file`: a person named in full on page 1 is covered on
page 3 by the surname alone. `mapping=` takes the mapping of other files of the case, whose values
are covered too. The result holds counts and no originals; `with_mapping=True` adds the mapping for
your own record, to be kept as safe as the document.

**Read the copy before you show it.** A value the masking did not find stays visible. So may a code
to be scanned, such as a QR code, a face, and what OCR misread. A box is as wide as what it covers,
so its width, and the words around it, can still point to a person. Blacking out is a tool, not a
promise that the document meets any law.

What cannot be read is covered as well, or has the file refused, and `result.widened` says so with
the number of the page:

| On the page | Without OCR | With OCR |
|---|---|---|
| A picture, or a drawing that may be letters, such as a logo | covered whole, `picture_not_read` | the page is read, and the values in it covered |
| The same, over more than half of the page: a scan, also one with a text layer under it | the file is refused, `ocr_unavailable` | likewise |
| A word OCR is not sure of | | covered, `ocr_unsure` |
| A page OCR reads no word of | | its pictures are covered, and the whole page where it has no text, `ocr_read_nothing` |
| Characters whose font does not say which letters they are | their line is covered, `unreadable_text` | the same, unless OCR reads them |
| A value whose place cannot be told | its line is covered, or else the page, `value_not_located` | likewise |

Pages are drawn with 200 dots per inch; `dpi=` takes 72 to 600. A page of text takes about 0.1 to
0.2 MB. A file of more than 500 pages is refused as `unpacks_too_large`, a page of more than 50
million pixels as `image_too_large`, and a damaged file or one with a password as `unreadable`.
Nothing is written then. A PDF's pages are drawn by PDFium, which serves one thread at a time, so
blackouts started at once run one after another.

## Streaming

A provider streams arbitrary fragments, so `<OSOBA_1>` can arrive as `<OSO` and `BA_1>`. The
restorer holds back anything that could still grow into a token:

```python
from polanon import Anonymizer, default_guards

anonymizer = Anonymizer(default_guards(with_ner=False))
result = anonymizer.anonymize_sync("Umowę podpisał Jan Kowalski, PESEL 50810112354.")

# The model's answer, in the pieces it came in.
stream = ["Dzień dobry <OSO", "BA_1:wołacz>, PESEL <PESEL", "_1> zweryfikowany."]
restorer = Anonymizer.stream_restorer(result.mapping)
for chunk in stream:
    print(restorer.feed(chunk), end="")
print(restorer.flush())
# Dzień dobry Janie Kowalski, PESEL 50810112354 zweryfikowany.
```

[`examples/streaming_offline.py`](https://github.com/boromat/polanon/blob/main/examples/streaming_offline.py)
prints what the reader is shown for each fragment.

## With Claude, GPT or a local model

Mask before the call, restore while the answer streams. With the Anthropic SDK:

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
    system="Personal data is replaced by tokens such as <OSOBA_1>. Copy a token exactly as written.",
    messages=[{"role": "user", "content": masked.anonymized}],
) as stream:
    for text in stream.text_stream:
        print(restorer.feed(text), end="")
print(restorer.flush())
```

Telling the model what the tokens are keeps it from rewriting them.

### Examples to run

One script for each common case, in
[`examples/`](https://github.com/boromat/polanon/tree/main/examples). The tests run every one of
them, with stand-ins for the paid services:

| Case | Script | Needs beyond `polanon` |
|---|---|---|
| Masking as one function, `redact(text)` | [`redact_offline.py`](https://github.com/boromat/polanon/blob/main/examples/redact_offline.py) | nothing |
| A chat turn with a tool | [`tools_offline.py`](https://github.com/boromat/polanon/blob/main/examples/tools_offline.py) | nothing |
| An answer restored while it streams | [`streaming_offline.py`](https://github.com/boromat/polanon/blob/main/examples/streaming_offline.py) | nothing |
| A call refused when the masking fails, an answer checked before it is shown | [`refusal_offline.py`](https://github.com/boromat/polanon/blob/main/examples/refusal_offline.py) | nothing |
| A file of your own, with the network shut and the copy checked | [`mask_file_offline.py`](https://github.com/boromat/polanon/blob/main/examples/mask_file_offline.py) | nothing |
| The files of one case, with one mapping | [`documents_offline.py`](https://github.com/boromat/polanon/blob/main/examples/documents_offline.py) | nothing |
| Records in JSON, with an answer in JSON a program can read | [`json_offline.py`](https://github.com/boromat/polanon/blob/main/examples/json_offline.py) | nothing |
| A detector and a type of your own, in a text, a CSV file and a tool's result | [`own_guard_offline.py`](https://github.com/boromat/polanon/blob/main/examples/own_guard_offline.py) | nothing |
| A Word contract and an Excel schedule, with one mapping | [`office_offline.py`](https://github.com/boromat/polanon/blob/main/examples/office_offline.py) | `polanon[docs]` |
| A search index that holds tokens only | [`rag_offline.py`](https://github.com/boromat/polanon/blob/main/examples/rag_offline.py) | nothing |
| The same index in a Haystack 3 pipeline | [`haystack_rag.py`](https://github.com/boromat/polanon/blob/main/examples/haystack_rag.py) | `polanon[haystack]` |
| A conversation with Claude whose history holds masked text only | [`anthropic_chat.py`](https://github.com/boromat/polanon/blob/main/examples/anthropic_chat.py) | `anthropic` and a key |
| Any OpenAI-compatible endpoint: OpenAI, OpenRouter, Azure, vLLM, a local Ollama | [`openai_chat.py`](https://github.com/boromat/polanon/blob/main/examples/openai_chat.py) | `openai`, a key for a paid endpoint |
| The Haystack pipeline with OpenAI's models | [`haystack_openai.py`](https://github.com/boromat/polanon/blob/main/examples/haystack_openai.py) | `polanon[haystack]` and a key; every run is paid |

## A chat turn with tools

A turn of a chat with tools sends more than the question: the history, and the result of every tool
the model calls. `anonymizer.turn()` masks all of it with one mapping, puts the originals back into
the tool arguments and the answer, and refuses instead of sending anything it could not mask:

```python
import json
from typing import Any

import anthropic
from polanon import Anonymizer, MaskingUnavailableError, default_guards, token_instructions

anonymizer = Anonymizer(default_guards(with_ner=False))
client = anthropic.Anthropic()


def chat(history: list[dict[str, Any]], clients: list[str]) -> None:
    """One turn. `history` ends with the question; SYSTEM, TOOLS and run_tool are your own."""
    try:
        turn = anonymizer.turn(known=clients, unknown_blocks="drop")
        exchange: list[Any] = []  # Any: the SDK has a type of its own for each message
        while True:
            messages: list[Any] = turn.mask_messages(history)
            restorer = turn.stream_restorer()
            with client.messages.stream(
                model="claude-opus-5-5",
                max_tokens=64000,
                system=SYSTEM + "\n\n" + token_instructions("en"),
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
        print("Masking is on but not working, so nothing more was sent to the model.")
```

`turn.stream_restorer()` puts the originals back as each response streams in, also a token cut
between two events, as in [Streaming](#streaming). An answer cut short by `max_tokens` and carried
on by another call is one answer: feed the rest to the same restorer and call `flush()` only at the
end. For an answer in JSON pass `escape=lambda value: json.dumps(value)[1:-1]`, or a value with a
quotation mark breaks it; `turn.restore` does so itself for a text that is JSON. The tests run this example as written here
against the real `anthropic` SDK, offline, so it cannot drift from the library.

**A turn or the lower API.** Take a turn whenever a model gets a list of messages, with tools or
without: it keeps one mapping for all of them, masks a value found in a later message in the
earlier ones too, and refuses on any failure, all of which you would otherwise write yourself. Call
`anonymize_sync()`, `Anonymizer.restore()` and `StreamRestorer` directly for a single text, such as
a document or a prompt you build yourself, when you need the spans of the result, or when the
stage-2 judge must run, which a turn does not take.

**One mapping for the turn.** A client in the history, in the question and in a tool result is the
same `<FIRMA_1>`. To keep the tokens from one turn to the next, start the next one with
`anonymizer.turn(mapping=turn.mapping)`. Threads may share a turn, but the calls of one
conversation to `anonymize()` go one after another, each with the mapping the one before returned:
two at once, started from one mapping, give two people the same token.

**Mask together what goes out together.** A tool may return a surname no rule knows, and the next
one, in the same request, the full name that tells it is one. So the example masks all the results
of a request in one call, and the history again before each request; masked one by one, the
surname in the first result would go out. What an earlier request already sent cannot be taken back.

**What `mask_messages` masks.** Messages in the Anthropic or the OpenAI format: their text, the
input of `tool_use`, tool results and the arguments of `tool_calls`, with JSON kept valid and ids
and tool names left alone. A value recognised only in the question is masked where it stood earlier
in the history, unrecognised. A block nothing can mask, such as an image or a model's signed
reasoning, is refused, or left out with `unknown_blocks="drop"`, and so is a message with nothing
else in it. `mask_data` masks the strings in a
value, and a password or a birth date by the key it stands under; an object such as a date needs
`default=str`. A number becomes a token when it is a PESEL, when its key names an identifier
(`nip`, `telefon`, `card_number`) or when the turn already hides it, and comes back as a string.
Keys and other numbers stay as they are.

**Values you already know.** `known=` takes what you know is sensitive, such as your clients' names
from the database. They are masked wherever they appear, also when they are on the allowlist.

**History kept with the real values.** A turn reads a token in its input as its own masked text,
as in a model's answer sent back with the next call. An application that keeps the conversation
with real values and starts a turn per request passes `plain_input=True`: token-shaped text in its
input, left from an earlier request or typed by a user, is then written `[FIRMA_1]` and never
restored as whoever this turn gave `<FIRMA_1>`. A name written after such a token's colon is still
masked: `<OSOBA_4:Kubiak>` goes out as `[OSOBA_4:<OSOBA_1>]`.

**Refusing instead of leaking.** Whatever fails while masking raises `MaskingUnavailableError`, and
nothing half masked comes back. `default_guards()` raises `NerModelUnavailableError`, which is one,
when spaCy or the model is missing, and `ner_available()` tells a settings page whether they are
installed. Once the answer is in, `turn.unknown_tokens(answer)` lists the tokens the model made up
and those it wrote so that nothing restores them, such as `<osoba_1>`, `<OSOBĄ_1>` or `OSOBA_1`, and
`turn.sweep(restored)` also looks for personal data the answer added. A value of the conversation
is no news to `sweep`; `leaked_tokens(answer, turn.mapping)`, on the answer before it is restored,
tells whether the model wrote one without its token.

## Masking for RAG and search indexes

Tokens numbered per call mean nothing outside their conversation: a contract masked for a search
index and a question masked a week later can each call a different person `<OSOBA_1>`, and the
search finds nothing. Give the anonymizer a secret key and every token is computed instead, from
HMAC-SHA256 of the value under the key: the same in every document, every process and every
question, with no shared state. "Jan Kowalski", "Jana Kowalskiego" and "z Janem Kowalskim" get one
token, and so does a NIP with its dashes or without them.

```python
import os

from polanon import Anonymizer, InMemoryMappingStore, Pseudonyms, default_guards, stored_mapping

key = bytes.fromhex(os.environ["POLANON_KEY"])  # 32 random bytes per company, from a secret store
store = InMemoryMappingStore()  # in production, an encrypted table of yours, apart from the index
pseudonyms = Pseudonyms(key, collisions=store.collisions)
anonymizer = Anonymizer(default_guards(with_ner=False), pseudonyms=pseudonyms)

document = anonymizer.index_chunks(
    [
        "Umowę z Firmą Kot Sp. z o.o. podpisał Jan Kowalski.",
        "Pełnomocnikiem Jana Kowalskiego jest Anna Nowak, tel. 600 100 200.",
    ],
    store,
)
for text in document.texts:  # tokens only: these go to the embedder and the index
    index.add(text, embed(text))  # index and embed are your own

question = anonymizer.mask_query("Kto jest pełnomocnikiem Jana Kowalskiego?", store)
passages = index.search(embed(question.anonymized))  # the question has the passages' tokens

mapping = question.mapping | stored_mapping(store, question.anonymized, *passages)
restorer = Anonymizer.stream_restorer(mapping)  # restores the answer, as in Streaming
```

The tests run this example as written here, with a stand-in index and embedder. Each part:

**Nothing in the index names a value.** `document.texts` holds tokens where the values were; what
each token stands for goes to the store. Never copy a mapping into a passage's metadata, which is
stored and searched with it. `document.mappings[i]` restores passage `i` as it was written,
"Jana Kowalskiego" in the genitive; keep it with the passage, encrypted, outside the index. A stable
token carries no case, so where one passage has both "Jan Kowalski" and "Jana Kowalskiego", both
come back in the form it wrote first.

**Passages cut by a splitter.** Cut at sentences or paragraphs, or give the whole document. Where a
splitter that counts characters cut a value in two, `index_chunks` and `mask_chunks` put the
passages together again before they mask them, and each piece gets the value's token: by the text
two passages share, 16 characters or more, and, without that much, where at least two passages in a
row have one length and the value is recognised across the cut; a name or an address only when the
document also has it whole, since the rows of a table have one length too. Two passages of different lengths cut
through a value, with less in common, are masked apart, and a piece may stay. Give the passages in
their order. In another one, a PESEL, a NIP, a REGON, a KRS, a card or an account cut in two is still
put together, among passages cut to one length; a name or a phone number is not.

**A store of your own.** `MappingStore` has two methods: `get(tokens)` and `add(entries)`, which
stores only the tokens it does not hold yet, atomically per token, as a unique key on the token
does. It returns what it already holds for the others. Encrypt `StoredValue.value`, which is the
personal data; its `fingerprint` names nothing without the key. Keep `store.collisions` next to it
and pass it to every `Pseudonyms`: it holds tokens and fingerprints, nothing else.

**Which form a name comes back in.** One token stands for "Jan Kowalski" and "Jana Kowalskiego".
The store keeps the nominative, because the model writes the token in a sentence of its own, and
"Umowę podpisał Jana Kowalskiego" would be wrong whichever document came first. A passage restored
with its own mapping keeps the case it was written in.

**Names the store already holds.** A surname on its own, as in "Co podpisał Kowalczyk?", is a name
no rule reads. `index_chunks` stores the surname of every person whose first name the rules know,
next to the full name, and `mask_query` and `index_chunks` look up every run of up to four words in
the store and mask the ones it holds a token for. A question then gets the surname's token, and a
surname masked in one document stays masked in the next. A surname in a case the rules cannot
read, "Koziołowi" or "Kozła" after "Adam Kozieł", is looked up by the nominatives it may come from,
masked as well, and given the surname's token: the store tells "Kozieł" from "Kozioł", which no
rule can. Where it holds both, or where the text or the conversation names another person the
word is a case of, such as "Jan Kozioł", the word keeps the token its own spelling gives. Pass
`lookup=False` for a store too slow for that.

**The key.** At least 32 random bytes (one that plainly is not random, such as a word repeated, gets
a warning), one key per company and a `scope=` per index that must not be
linked to another. Keep it in a secret manager, out of the index, the code and the logs;
`Pseudonyms` never shows, pickles or copies it. A new key, scope or number of digits changes every
token, so the index has to be built again: store `pseudonyms.settings` with the index and compare
them at startup. To erase a person, delete the passages holding `pseudonyms.token(name, "PERSON")`,
and those holding the surname's token where nobody else with that surname is indexed. Deleting the
store's entries alone does not unlink them, since the key turns a guess back into the token.

**Collisions.** Twelve digits make two values of one type share a token with a chance of about 1 in
20,000 at 10,000 values, and 1 in 200 at 100,000. Wherever two such values meet, in the store or in
one text, the one that came second gets four digits more. Leave `digits=` at 12: with 6, two of
1,000 values share a token with a chance of 39%, and with 8 two of 10,000 do. In documents masked
apart, with no store between them, nothing notices, and two people read as one.

**Limits.** A name the rules cannot decline, such as a rare first name or "Jana Krawca" from "Jan
Krawiec", and a company name in another case, "Firmą Kot" beside "Firma Kot", keep a token per
form, which costs a missed search but leaks nothing. A word alone in lowercase is never looked up
in the store.
And one token everywhere is the point and the price: whoever reads many masked passages can tell
which of them are about the same person. The
[threat model](https://github.com/boromat/polanon/blob/main/docs/THREAT_MODEL.md#stable-pseudonyms-for-search-indexes)
says what that means.

## With Haystack

`pip install "polanon[haystack]"` adds components that put the masking into a
[Haystack 3](https://haystack.deepset.ai/) pipeline. The key is read from `POLANON_KEY`, 32
random bytes in hexadecimal. With Haystack's stand-ins for the embedder and the model, this runs
without a network:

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
mappings = InMemoryMappingStore()  # in production, an encrypted table of yours

indexing = Pipeline()
indexing.add_component("mask", PolanonDocumentMasker(store=mappings))
indexing.add_component("split", DocumentSplitter(split_by="period"))
indexing.add_component("embed", MockDocumentEmbedder())  # any embedder: it sees tokens only
indexing.add_component("write", DocumentWriter(document_store))
indexing.connect("mask", "split")
indexing.connect("split", "embed")
indexing.connect("embed", "write")
indexing.run({"mask": {"documents": [Document(content="Pełnomocnikiem firmy jest Anna Nowak.")]}})

template = [
    ChatMessage.from_system(token_instructions("en")),
    ChatMessage.from_user(
        "{% for document in documents %}{{ document.content }}\n{% endfor %}Question: {{ query }}"
    ),
]
asking = Pipeline()
asking.add_component("mask", PolanonQueryMasker(store=mappings))  # first
asking.add_component("embed", MockTextEmbedder())
asking.add_component("retrieve", InMemoryEmbeddingRetriever(document_store))
asking.add_component("prompt", ChatPromptBuilder(template=template, required_variables="*"))
asking.add_component("llm", MockChatGenerator())  # any generator: this one repeats the prompt
asking.add_component("restore", PolanonRestorer(store=mappings))  # after the generator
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
goes further, with a model that answers from the passages it is given, and prints what each side sees.
[`examples/haystack_openai.py`](https://github.com/boromat/polanon/blob/main/examples/haystack_openai.py)
is the same with OpenAI's embedder and model: it is paid, so the tests run it against a stand-in.

**Mask first.** The document masker comes before the splitter, so a whole document is read and a
company or an address is masked where it stands: cut at full stops first, "Firmą Kot Sp. z o.o."
fell apart and went out unmasked. Passages that come split already are masked together when they
name one source in `source_id`, `parent_id` or `__parent_id`. Split by word, sentence, period or
passage: a splitter that counts characters cuts tokens in two, and a half matches nothing.

**Nothing in the document store names a value.** The masked documents are new ones: tokens in the
content and in every string of `meta`, nested keys and the members of sets included, and in a path.
A value is read under the name of its field, so `{"nazwisko": "Wichrowski"}` and
`{"data_urodzenia": "1985-03-12"}` are masked, and so is a number or a date whose field says that it
identifies somebody, `{"pesel": 44051401359}`, and comes back as text. Other numbers and dates stay.
A document's
`id` is a plain SHA-256 of its text, so every string of `meta` shaped like one, which is what
splitters write there, points to the masked twin of its document or becomes a keyed fingerprint.
An `id` Haystack computed is computed again from the masked document; one you chose is masked like
text and kept, so upserts and deleting by `id` still work. Of two documents in one batch that come
out with one `id`, one keeps it and the other gets a keyed fingerprint. What the tokens stand for goes to the
mapping store only, never into `meta`. A document with
a `blob` or an embedding is refused, since both were made from the original. The tests check every
document in the store, and the file it saves, for each original value.

**The answer, for the reader.** `PolanonQueryMasker` sends the masked question to the embedder and
the prompt builder, and its `mapping` to `PolanonRestorer`, which restores the replies and the
documents found. Its documents are for display only: never write them to a store or send them to a
model. `PolanonStreamRestorer` restores a streamed answer as the generator's `streaming_callback`;
with `Pipeline.stream()`, feed it the chunks instead: `stream.feed(chunk.content)`. Values you know
are sensitive, such as client names, go in at run time, `{"mask": {"known": clients}}`, so they
never end up in a saved pipeline.

**The settings.** Both maskers use the rules alone unless given `with_ner=True`, and then
`spacy_model`, `mode`, `ml_filter`, `arbiter`, `fastpdn_dir` and `cache_texts` work as they do in
`default_guards`: `PolanonDocumentMasker(store=mappings, with_ner=True, mode="paranoid")`.
`enabled`, `allowlist` and `institutions` are those of `Anonymizer`:
`PolanonQueryMasker(store=mappings, allowlist=["Allegro"])`. Give both maskers the same settings, or
a question masks what the documents left readable and finds nothing. Settings that change what is
masked need the documents masked and indexed again. A wrong setting, such as a
`with_ner` that is None or a key given as text, is refused when the component is built, not at the
first document.

**Saving a pipeline.** The key is a Haystack `Secret`, and a saved pipeline holds the name of its
variable only. A mapping store is saved through its own `to_dict`, which should say where it
connects and never what it holds; `InMemoryMappingStore` has none, so a pipeline with it is built
in code. The names of `allowlist` are saved, as they go to the model readable anyway; an `Allowlist`
in place of the list cannot be saved. Haystack 3 loads classes from its own
modules only, so allow this one and your store's:
`Pipeline.loads(text, allowed_modules=["polanon.integrations.haystack", "myapp.vault"])`.

**Keep content tracing off.** With `HAYSTACK_CONTENT_TRACING_ENABLED`, Haystack records what every
component receives, and the masker receives the originals. A run that fails keeps its inputs in
the error's snapshot, written to disk with `HAYSTACK_PIPELINE_SNAPSHOT_SAVE_ENABLED`. Both are off
by default.

**Haystack's own telemetry is on by default.** Haystack reports how its pipelines are used to its
own servers unless `HAYSTACK_TELEMETRY_ENABLED=False` is set; polanon sends nothing. Where nothing
but the masked calls should leave the machine, set it.

## A gateway for any OpenAI-compatible tool

Tools such as Hermes Agent, n8n, Open WebUI or LibreChat talk to a model through the OpenAI API.
`polanon-gateway` stands between such a tool and the provider, on the machine of whoever runs it:
every message is masked before it leaves, and the answer comes back with the original values,
streamed or not, tool calls included.

```bash
pip install "polanon[gateway,ner]"
python -m spacy download pl_core_news_md
polanon-gateway --upstream https://api.openai.com/v1
```

Then point the tool's base URL at `http://127.0.0.1:8787/v1` and keep its API key: the gateway
passes it on to the provider. A local model works the same way, `--upstream
http://localhost:11434/v1` for Ollama.

Or in Docker, with the spaCy model inside, on Intel and ARM machines alike:

```bash
docker run --rm -p 127.0.0.1:8787:8787 -e POLANON_UPSTREAM_KEY -e POLANON_GATEWAY_KEY \
    ghcr.io/boromat/polanon-gateway:0.7 --upstream https://api.openai.com/v1
```

Inside a container the gateway listens on every interface, so it starts only with
`POLANON_GATEWAY_KEY`, the key every tool then sends as its API key, and needs
`POLANON_UPSTREAM_KEY`, the provider's key it sends on instead. `-p 127.0.0.1:8787:8787`
keeps the port on this machine. Every option of `polanon-gateway` goes after the image's
name. A model on the same machine, such as Ollama, is `--upstream
http://host.docker.internal:11434/v1`, on Linux with `--add-host=host.docker.internal:host-gateway`.
The image is tagged with the version, such as `0.7.0`, the minor version, `0.7`, and `latest`.

| Tool | Where the base URL goes |
|---|---|
| Hermes Agent | `base_url` of the model or of a named provider in `config.yaml` |
| n8n | the Base URL of the OpenAI credential |
| Open WebUI | the URL of an OpenAI API connection; a team already on it can start both with [deploy/open-webui](https://github.com/boromat/polanon/tree/main/deploy/open-webui), and one choosing a chat now has [PolGate](#used-by) |
| LibreChat | the `baseURL` of a custom endpoint in `librechat.yaml` |
| an app on Anthropic's SDK, Claude Code | `base_url`, or `ANTHROPIC_BASE_URL`, as `http://127.0.0.1:8787` |
| Obsidian, with Copilot or AI Providers | the Base URL of the plugin's provider, with the gateway started with `--cors-origin app://obsidian.md`: [Obsidian](#obsidian) |
| a browser extension for a web chat | its server address, `http://127.0.0.1:8787`, with the gateway started with `--cors-origin chrome-extension://<id> --token`: [A browser extension](#a-browser-extension) |

A tool that speaks Anthropic's Messages API needs a gateway of its own, started with
`--upstream https://api.anthropic.com/v1`; its key, sent as `x-api-key` or as a bearer token, is
passed on as the OpenAI key is, and a base URL ending in `/v1` works for it too.

What it does with a call:

- It serves `/v1/chat/completions`, the Responses API, `/v1/responses`, and Anthropic's
  Messages API, `/v1/messages`, streamed or not, with `/v1/messages/count_tokens`,
  `/v1/embeddings` and `/v1/models`, and refuses every other endpoint, so nothing it cannot
  mask leaves as it came. `/polanon/mask` and `/polanon/restore` serve
  [a browser extension](#a-browser-extension) and send nothing on.
- With the Messages API the system prompt, the messages, the tools and the metadata are
  masked, and the note about tokens joins the system prompt. A thinking block passes as the
  model wrote it, from masked text: the provider checks its signature. The last check still
  searches it.
- With the Responses API the whole conversation comes with every call, as Hermes Agent sends it
  with `store: false`. A call that leaves it at the provider, with `previous_response_id` or
  `conversation`, or asks for a `background` response to fetch later, would bring back tokens no
  one can restore, and is refused. Encrypted reasoning passes as it is: the provider sealed it from
  masked text.
- Every message, tool result and earlier tool call is masked, and so is the prose of the tools and
  of an answer format: descriptions, titles and example values. Tool names, types and parameter
  names stay, so the tools keep working. A participant's `name` is left out.
- Every other field of a call is masked as data, also one the gateway does not know, such as the
  `documents` of a RAG call, a tool's `input_examples`, `stop` or a field beside the text of a
  message. Only the settings of the model and of its tools pass as they came: `temperature`,
  `provider`, `tool_choice`, the address and the headers of an MCP server, and the pattern an
  answer must match (`guided_regex`, `guided_grammar`, a schema's `pattern`): a token in a pattern
  would change what it matches. The last check still refuses a call with a value of the
  conversation in one, but nothing looks for a new value there, so keep personal data out.
- Headers are not masked, so only those a provider's API reads go on: the key, `Accept`,
  `User-Agent`, `Idempotency-Key`, `X-Client-Request-Id`, `HTTP-Referer`, `X-Title`, `X-App` and
  those that start with `OpenAI-`, `Anthropic-`, `X-OpenRouter-` or `X-Stainless-`. Every other
  one, such as a proxy's `X-Forwarded-For` or a chat's `X-User-Email`, stays at the gateway.
  `--pass-header NAME`, given as many times as needed, passes one more on, such as
  `Helicone-Auth`; cookies never go on, and neither do the provider's come back.
- An image, a file or audio cannot be masked, so the call is refused; `--drop-unsupported` leaves
  such content out and sends the rest, and `--pass-unsupported` sends the file to the provider as
  it is, unmasked, with its address and name, for an operator who wants the model to see it. Text
  in the same block, such as a document given as text or the results of a search, is masked. A
  file whose name or address holds a value masked in the same call, `Kowalski_umowa.pdf` beside
  "Jan Kowalski" in the text, is not sent: the last check below refuses the call.
- Before anything leaves, the payload is searched once more for every original value, and the call
  is refused if one is still there. Names from code the masking leaves as they are, such as field
  names, ids and tools' names, are not searched.
- A note telling the model what the tokens are joins the system message: `--instructions en`, or
  `none` to leave it out. The note is the gateway's own text, so the search above leaves it out:
  a client whose name is a word of it, Token or Dane, gets an answer like anyone else.
- `--paranoid` masks every name the spaCy model finds, as `mode="paranoid"` does. By default
  what it finds in English prose, code and identifiers is left out, since an agent's prompt,
  tools and logs are full of English words the Polish model takes for names.
- `--arbiter` reads the Polish lines with FastPDN too, as `default_guards(arbiter=True)` does
  ([the arbiter](#more-names-the-arbiter)); `--fastpdn-dir` says where it was exported. Asked for
  and not installed, it stops the gateway with the commands that install it, rather than masking
  less than it was started to. So does the spaCy model: without it the gateway starts only with
  `--rules-only`, which leaves places and many names in the clear. `/health` answers
  `"language_model": false` then.
- What was found in a text is remembered for the client that sent it, told by its key,
  its address and its page, so the time an answer takes does not tell one client what another one
  sent. Clients who share a key and an address, such as the users of one chat server, are one client
  to the gateway: `--forget-texts` reads every text anew for them, which makes a long chat slower.
- `--allow NAME`, given as many times as needed, and `--allow-file PATH`, a file with one name
  per line, leave readable the names the model has to see as they are, such as the assistant's
  own and the company it speaks for; a person named so stays readable too. Everything else in
  the prompt is masked as before.
- The names of courts, prosecutors' offices and public authorities go out readable, their towns
  masked as places, as [Names that should stay readable](#names-that-should-stay-readable)
  describes. `--institutions readable_with_town` sends the towns as written too, and
  `--institutions masked` masks the names as any organisation, as earlier versions did.
  `--skip TYPE`, given as many times as needed, sends a type unmasked, named as a type,
  `COORDINATES`, or as its tokens' label, `GPS`, in any case; every other type is masked as
  before, and a name that is no type stops the gateway before it starts. Both reach every
  endpoint, the extension API and every worker, and the line the gateway prints when it starts
  names them.
- `--pii-map` lets a client that keeps its own records, an audit or a store of mappings, ask for
  the call's mapping: with `"return_pii_map": true` in the request, the answer carries
  `"return_pii_map": {"<OSOBA_1>": "Jan Kowalski"}`, and a stream carries it in its last event.
  The provider never sees the field. Without the switch such a request is refused.
- `--cors-origin ORIGIN`, given once for each origin, lets a browser call the gateway from that
  origin, such as `app://obsidian.md`, the window Obsidian's plugins run in: its preflight is
  answered without the gateway key, which the call itself still needs, and every answer names the
  origin. A call from any other web page is refused with a 403 before it is read, and the
  provider's own CORS headers never pass. `*` and `null` are refused: any page can call from them.
- A client that leaves before its answer is whole stops it, streamed or not: the gateway closes
  the provider's connection rather than read, and pay for, the rest.
- A stream the provider breaks off ends with an error event in the shape the API uses, so half an
  answer is not taken for the whole. An answer in JSON stays valid JSON when a value with a
  quotation mark is put back into it.
- Of the parameters of an address `api-version`, `beta`, `limit`, `order`, `after`, `before`,
  `after_id` and `before_id` go on, with a version, a number or an id as the value; a call with
  any other is refused with a 400. Those in `--upstream`, such as `?api-version=1`, go with every
  call.
- A request has 60 s to arrive (`--request-timeout`), 10 MB at most (`--max-body-mb`) and one
  value of its JSON for every 50 bytes of that, about 200,000; a larger one gets a 413. The gateway
  serves 100 calls at once (`--max-calls`), whose requests take ten times the largest one at
  most; one more gets a 503, which OpenAI's and Anthropic's SDKs send again.
- It keeps nothing on disk. A tool sends the whole conversation with every call, and each call is
  masked and restored on its own. With `POLANON_KEY` set to 64 hexadecimal characters, a person
  keeps one token in every call and in every grammatical case.

By default the gateway masks one call at a time, in its own process. Threads may share an
`Anonymizer` and its spaCy model, but Python runs one thread of a process at a time, so a second
one would gain nothing. With the default guards 100 KB takes about 3 s to mask, so a second tool
waits for the first. `--workers N` masks N calls at once, each in a process of its own with its own
copy of the model, on as many cores, while the gateway's own process keeps serving, streaming and
restoring; on a machine with 16 threads four calls at once took as long as one. More workers than
cores gain nothing.

Each worker holds its own spaCy model: with `pl_core_news_md` about 330 MB for every worker, up to
about 420 MB while it masks a text of 25 KB or more,
while the gateway's own process then loads no model and stays near 55 MB. One process takes
about 340 MB, `--workers 2` about 710 MB and `--workers 4` about 1.4 GB. In Docker the option goes after the image's name, and a
memory limit such as `docker run --memory` has to leave room for every worker. The workers load
the model before the gateway accepts calls, and stop with it. A call goes to a worker and comes
back masked, with its mapping, through a pipe on the same machine, and the worker forgets the
mapping once the call is masked. Each worker reads `POLANON_KEY` from the environment it inherits,
so stable tokens are the same whichever worker masked a call. A worker that stops, killed for
lack of memory say, fails only the call it was masking, which may be what took the memory: it is
refused with a 503 and nothing is sent, the error OpenAI's and Anthropic's SDKs send again. A new
worker takes its place at once, and the calls waiting for a worker, or sent to one that stopped
before it began them, go to the others or to the new one. Ctrl+C, Ctrl+Break and the SIGTERM
systemd sends every process of a service reach the workers too: they ignore them, and the
gateway finishes the calls it is masking before it stops them.

Keys stay with whoever runs the gateway, and come from the environment only. By default the
tool's own key is passed on, also one sent as `api-key` or `x-goog-api-key`;
`POLANON_UPSTREAM_KEY` sends another one instead, as a bearer token or, to Anthropic, as
`x-api-key`. A provider's error that quotes that key comes back with `***` in its place, whatever
its status, and so does any other answer when the key has 16 characters or more and a digit; a
shorter one, such as `ollama`, may be a word of the answer. A password or a parameter in `--upstream` is never logged; a password with `/`,
`#`, `?` or `@` in it is written there with `%2F`, `%23`, `%3F` or `%40`. The gateway listens on `127.0.0.1`. To reach it from
another machine, set `--host` and `POLANON_GATEWAY_KEY`, which every client must then send,
as a bearer token or as `x-api-key`: without the key it refuses to start. Without the key it
answers only calls to an IP address, `localhost`, a name without a dot, such as `gateway`, or one in
`.localhost` or `.internal`, since a web page could point a domain of its own at the gateway; a
proxy in front of it that keeps the domain in `Host` needs the key. The log names the path, the
status, the time and how many values of each type were masked, never a value.

There is no hosted service: the gateway runs where it is installed, and whoever runs it answers
for that machine, its keys and the provider the calls go to. The
[threat model](https://github.com/boromat/polanon/blob/main/docs/THREAT_MODEL.md#the-gateway) says
what the gateway protects and what it does not.

### Every option of the gateway

| Option | Default | What it does |
|---|---|---|
| `--upstream URL` | none | the provider's API root; without it, only the extension API is served |
| `--host HOST` | `127.0.0.1` | address to listen on; any other needs a key |
| `--port PORT` | `8787` | port to listen on |
| `--rules-only` | off | mask with the rules alone, without the spaCy model; places and many names stay in clear |
| `--spacy-model NAME` | `pl_core_news_md` | the spaCy model to load |
| `--paranoid` | off | mask every name the spaCy model finds |
| `--arbiter` | off | read Polish lines with FastPDN too |
| `--fastpdn-dir DIR` | `~/.cache/polanon/fastpdn` | where FastPDN was exported; refused without `--arbiter` |
| `--forget-texts` | off | read every text anew, for clients who share a key and an address |
| `--no-well-known-names` | off | also mask the names of `WELL_KNOWN_NAMES`, such as Facebook, Excel or ZUS |
| `--allow NAME` | none | leave a name readable; many times |
| `--allow-file PATH` | none | the same from a file, one name per line |
| `--institutions MODE` | `readable` | names of courts and offices: `readable`, `readable_with_town` or `masked` |
| `--skip TYPE` | none | leave a [type](#every-type) unmasked; many times |
| `--instructions LANG` | `pl` | language of the note on tokens for the model: `pl`, `en` or `none` |
| `--cors-origin ORIGIN` | none | an origin a browser may call from; many times |
| `--pass-header NAME` | none | pass one more header on, unmasked; many times |
| `--token` | off | refuse to start without `POLANON_EXTENSION_TOKEN` |
| `--pii-map` | off | let a client ask for its call's mapping |
| `--drop-unsupported` | off | leave out images and files; not with `--pass-unsupported` |
| `--pass-unsupported` | off | send images and files on **unmasked** |
| `--max-body-mb MB` | `10` | the largest request |
| `--max-calls N` | `100` | calls served at once |
| `--request-timeout SECONDS` | `60` | time a client has to send its request |
| `--timeout SECONDS` | `600` | time to wait for the provider |
| `--workers N` | `1` | calls masked at once, each in its own process |

Keys come from the environment only, never from the command line:

| Variable | What it holds |
|---|---|
| `POLANON_UPSTREAM_KEY` | the provider's key, sent in place of the client's |
| `POLANON_GATEWAY_KEY` | the key every client must send; required beyond this machine |
| `POLANON_EXTENSION_TOKEN` | the token of the extension API |
| `POLANON_KEY` | 64 hexadecimal characters: stable tokens, the same in every call |

### Obsidian

Obsidian's AI plugins send the open note to the model with the question: through the gateway it
leaves masked, and the answer comes back with the real names in it. No plugin of polanon's own is
needed. Tested with Obsidian 1.15.1 and Copilot for Obsidian 4.1.2 in front of OpenRouter, and
with AI Providers 1.13.0:

```bash
polanon-gateway --upstream https://openrouter.ai/api/v1 --cors-origin app://obsidian.md --allow Obsidian
```

`--cors-origin app://obsidian.md` lets Obsidian's window call the gateway. `--allow Obsidian`
keeps the app's name readable: Copilot's system prompt names it, and the Polish model takes it for
a company. In Copilot, Settings → Copilot → BYOK → Add a provider → Add a custom provider:

| Field | Value |
|---|---|
| Base URL | `http://127.0.0.1:8787/v1` |
| API key | the provider's key, which the gateway passes on, or `POLANON_GATEWAY_KEY` when the gateway has one, as in Docker |
| Enable CORS | off |
| Model ID | the provider's name for the model, such as `anthropic/claude-haiku-5.5` |

Then pick the model in Copilot's Quick Chat, the command "Copilot: Open Copilot Quick Chat window":
the open note goes with the question, masked, and the answer streams back restored. The title
Copilot asks the model for is masked the same way.

- Without `--cors-origin` Copilot reports "Connection error … Failed to fetch": Obsidian's window
  asks the gateway first, with a CORS preflight, and gets no answer it accepts.
- Copilot's own "Enable CORS" works without `--cors-origin`, since the call then leaves through
  Obsidian rather than its window, but the answer appears only once it is whole, not streamed.
- AI Providers takes a provider of the type OpenAI with the Provider URL
  `http://127.0.0.1:8787/v1`. Its calls leave through Electron and need no `--cors-origin`, unless
  its developer option "Use native Fetch" is on. Its "Check" asks about vision with an image, which
  the gateway refuses unless started with `--drop-unsupported` or `--pass-unsupported`.
- Smart Connections 4.7.2 embeds notes with its own local model; embedding through an API is in
  its Pro version, which was not tested.
- Every plugin in Obsidian calls from `app://obsidian.md`, so naming it lets each of them use the
  gateway. A page in a web browser cannot: its call is refused.

### A browser extension

A web chat in the browser, such as ChatGPT, Claude or Gemini, cannot be pointed at a base URL.
An extension can still mask what the user types before the chat sends it, and restore the
chat's answer on the user's screen. The gateway gives it the whole engine, the spaCy model and,
with `--arbiter`, the arbiter, through two endpoints, `POST /polanon/mask` and
`POST /polanon/restore`:
[docs/EXTENSION_API.md](https://github.com/boromat/polanon/blob/main/docs/EXTENSION_API.md) is
their contract, which a self-hosted server can serve as well. Started without `--upstream`, the
gateway serves them and `/health` alone, and sends nothing anywhere:

```bash
export POLANON_EXTENSION_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
polanon-gateway --cors-origin chrome-extension://abcdefghijklmnopabcdefghijklmnop --token
```

In PowerShell the first line is:

```powershell
$env:POLANON_EXTENSION_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(32))"
```

The extension gets the same token in its options. It calls from its background script or
service worker, whose origin is `chrome-extension://<id>`, or `moz-extension://<uuid>` in
Firefox, which gives every installation a UUID of its own, the "Internal UUID" of
`about:debugging`. A call that names any other origin, the chat's own page among them, is refused
before it is read. Other programs on the machine send no origin, so CORS does not stop them: the
extension token does, sent as a bearer token, and `--token` keeps the gateway from starting
without it. The extension keeps the mapping of each thread itself and sends it with every call:

```js
const BASE = "http://127.0.0.1:8787";
async function polanon(path, body) {
  const response = await fetch(`${BASE}/polanon/${path}`, {
    method: "POST",
    headers: { "content-type": "application/json", authorization: `Bearer ${TOKEN}` },
    body: JSON.stringify(body),
  });
  const answer = await response.json();
  if (!response.ok) throw new Error(answer.error.code); // send nothing to the chat
  return answer;
}

// The user sends "Jan Kowalski, PESEL 50810112354, prosi o fakturę."
const masked = await polanon("mask", { text: typed, mapping: thread.mapping ?? {} });
thread.mapping = masked.mapping; // in chrome.storage.local, under the thread's id
// The chat gets masked.text, "<OSOBA_1>, PESEL <PESEL_1>, prosi o fakturę.", and before the
// first message of a thread masked.instructions, the note that tells the model what tokens are.

// The chat answers "Dzień dobry <OSOBA_1:wołacz>, …": restored for the user's eyes only.
const shown = await polanon("restore", { text: answer, mapping: thread.mapping });
// shown.text is "Dzień dobry Janie Kowalski, …"
```

- A value keeps its token through the thread: each message is masked with the mapping the one
  before came back with. Mask the messages of a thread one at a time, not at once.
- The mapping undoes the masking. Keep it in the extension's `storage.local`, never in
  `storage.sync` or where the chat's page can read it, and delete it with the thread. What else
  is the extension's part is in the
  [threat model](https://github.com/boromat/polanon/blob/main/docs/THREAT_MODEL.md#the-extension-api).
- A gateway started with `--upstream` serves the extension API too, so one gateway serves the
  tools and the extension; the extension token opens that API and nothing else. Without one the
  extension API takes the gateway key.

## What it detects

Checksum-validated Polish identifiers (PESEL, NIP, REGON, ID card, IBAN, payment cards), KRS numbers
next to their label, e-mail addresses and phone numbers, street addresses, postcodes and the town
after one, links to a person's profile (LinkedIn, GitHub, GitHub Pages, GitLab, social media) up to the handle, IPv4
and IPv6, MAC addresses, vehicle registrations of Poland and other countries after their label ("nr rej.") or
beside a car, VINs, passport
numbers, driving licence numbers after their label, land register (księga wieczysta) numbers
checked by their check digit, land parcel numbers after their label and parcels' full
identifiers, court, bailiff and prosecutor case numbers and notarial deed numbers, offices' case
references (znak sprawy, "GK.6730.123.2024.AB"), after their labels in Polish, English and German
the numbers of contracts and insurance policies `<NR_UMOWY_1>`, of customers, patients, students and
claims `<NR_KLIENTA_1>`, and of documents: residence cards, vehicle registration certificates,
student and professional cards, prescriptions, disability certificates, diplomas, professional
licences, a doctor's PWZ, a telephone's IMEI, foreign passports and IDs `<NR_DOKUMENTU_1>`, the number of an
entry in the civil registry, with words before it or without ("1465011/00/AU/2015/123456"), the numbers of library and
loyalty cards, employees and meters `<NR_KLIENTA_1>`, the personal tax and insurance numbers of the
US, Canada, the UK, Ireland, Germany, France, Spain, Italy, the Netherlands, Belgium, Switzerland,
Sweden, Denmark, Czechia, Finland, Portugal, Romania, Bulgaria, Croatia, Greece, Hungary and Ukraine, addresses in much of Europe, the United States and Canada
with their towns, read from the postcode, a street whose number is a word or that has none ("ul. Lipowa dwanaście",
"Dorfstraße, 17291 Prenzlau"), the seat of a company ("z siedzibą w ..."), KSeF invoice numbers checked by their
checksum, GPS coordinates of a point to a hundred metres or closer, in a map's link too, birth
dates, API keys, tokens and passwords, Polish first names with their surnames, and
company names anchored on a legal form ("Sp. z o.o.", "S.A.", "Ltd", "GmbH"), on the NIP, REGON or KRS right
after them ("Nabywca: Zielona Spiżarnia, NIP ...") or on the address and the NIP below them, as in a
stamp. The number of an invoice or an order stays
readable unless `BUSINESS_DOCUMENT` is [turned on](#choosing-what-to-mask), and so does an identifier of a program, `"request_id"`, `"client_id"`; a customer's and a
contract's are masked, `"customer_id": 88120034`, a customer's also as the `id` of their own object,
`"customer": {"id": 88120034}`. Without "nr" such a number is masked where its shape tells it, "klient
88140-227", "polisa na życie TZ/0044918/B", and on a line of a form, "klient: 77310-452", "Nr karty:
771034". A value found once is masked wherever the text
repeats it, also where it means something else: after "umowa nr 12/2024" the "12/2024" of "raport
12/2024" too. Once a person or a
profile link is masked, the surname or the handle alone is masked wherever it appears in the same
text: "Kowalski" after "Jan Kowalski", in another case too, "Lisowi" after "Katarzyna Lis",
"Dudzie" after "Anna Duda" and "Koziołowi" or "Kozła" after "Adam Kozieł", and "jkowalski" in a
JSON field after "github.com/jkowalski". A case whose stem changes, "Kozła" or "Dudzie", is
masked as a whole word where its capital tells a name: inside a sentence and not in a place's
name, so "w Zielonej Górze" stays after "Michał Góra". At the start of a sentence, where every
word has a capital, it is masked in a case a sentence may open with, written as the surname
declines: "Kozła nie było" and "Dudzie wysłałem ofertę" are masked, and so is "Zimą jest zimno"
after "Jan Zima", while "Kocie oczy" stays after "Jan Kot".
A company is known by its name without the legal form too: after "Zielony Dom sp. z o.o.", "Zielony
Dom" goes out as `<FIRMA_1:nazwa>`. A name of two words or more counts where it has the company's
capitals or is all in capitals, so "zielony dom" stays; a name of one word, "Budex", only where its
capital tells a name, and never one that is a common word, a first name or a name everybody knows:
after "Dom sp. z o.o." no "Dom" is masked. A name written letter by letter,
"J A N   K O W A L S K I", and one with digits a scan put in for letters, "J0AN K0WALSKI", are read
as the name and come back as written. Initials alone, "powód J.K.", stay readable, unless the model
reads in paranoid mode.
With the `ner` extra, a spaCy model adds the places outside an address or a form field and the
names nothing else marks. An optional second stage lets a small local model review the *masked*
text for what still identifies someone
by context. Other dates are recognised too, but left readable unless you ask for them, and so are
the names of courts, prosecutors' offices and public authorities, as
[Names that should stay readable](#names-that-should-stay-readable) describes.

The name of a field is a label too. A surname, a town, a street, a birth date, a KRS number, a
registration, an ID card or a number with a wrong check digit is masked under its name in JSON
(`"lastName": "Lis"`), in code and a query string (`krs=0000123456`), in a table's row and under
the heading of its column in a CSV file. So it is in XML and HTML (`<nazwisko>Lis</nazwisko>`,
`<td>KRS</td><td>0000123456</td>`), also when the tag never closes or only its `id` says what it
holds, and under its column in SQL (`INSERT INTO k (nazwisko) VALUES ('Lis')`), with the columns
taken from the `CREATE TABLE` in the same text when the `INSERT` names none, and in the rows of a
`COPY k (nazwisko) FROM stdin`, as `pg_dump` writes them. A first name with a surname, on no list
either, is masked under `osoba`, `pracownik`, `klient`, `customer` or `employee`, and as the `name` in
`"customer": {"name": ...}`. A firm there may be taken for a person, and any other `name` stays
readable: tools, files and products are called so.

Text copied from PDFs, Word or macOS is read as a person would read it: letters written as a base
letter plus an accent, no-break spaces and en dashes inside numbers, and invisible zero-width
characters do not hide a value. Neither do escapes written out, as an agent's tools print JSON
and logs: a name after `\n`, or with `\u015b` for "ś", is read as the name, and so is one with
`&#347;` or `&nbsp;` in it, as HTML writes them. JSON in an attribute of a page,
`{&quot;nazwisko&quot;:&quot;Lis&quot;}`, is read as JSON. The mapping keeps
each value as it was first written.

On the annotated sample documents in the repository, the rules alone fully mask 96% of the
values and the rules with `pl_core_news_md` mask 99%, with nothing left half-masked. Thirteen short
documents are a regression check, not a research benchmark: see the
[benchmark notes](https://github.com/boromat/polanon/blob/main/benchmarks/README.md) for what is
missed and why, and for Presidio on them with the same model: 67% fully masked, 77% at its
most lenient. Nine invented calls of an AI agent, with its English prompt,
its tools and their JSON, code, logs, a lease, a court's summons and mail in three languages,
measure what an agent's traffic costs: with `pl_core_news_md`, 2 of the 284 marked occurrences
reach the model, and 6 of 361 uses of a token hide nothing, a word the model could not read. The
model's answers to them come back with every token restored, as text, as a response and as a
stream, and 46 of their 47 lines read exactly as a person would write them.

### Every type

The names `enabled=` and `--skip` take, with the token each becomes. All are masked by default but
`DATE` and `BUSINESS_DOCUMENT`:

| Type | Token | What it is |
|---|---|---|
| `PERSON` | `<OSOBA_1>` | people: first names with their surnames; more with the spaCy model |
| `ORG` | `<FIRMA_1>` | companies by legal form or beside a NIP, the denylist; more with the spaCy model |
| `LOCATION` | `<MIEJSCE_1>` | towns in an address, a form field or a company's seat; other places with the spaCy model |
| `PESEL` | `<PESEL_1>` | Polish personal number |
| `NIP` | `<NIP_1>` | Polish tax number |
| `REGON` | `<REGON_1>` | Polish business register number |
| `KRS` | `<KRS_1>` | Polish court register number, after its label |
| `PL_ID` | `<DOWOD_1>` | Polish ID card |
| `PL_PASSPORT` | `<PASZPORT_1>` | Polish passport |
| `DRIVING_LICENCE` | `<PRAWO_JAZDY_1>` | driving licence, after its label |
| `IBAN` | `<IBAN_1>` | IBAN account number |
| `CREDIT_CARD` | `<KARTA_1>` | payment card |
| `EMAIL` | `<EMAIL_1>` | e-mail address |
| `LINK` | `<LINK_1>` | link to a person's profile, or its handle |
| `PHONE` | `<TELEFON_1>` | phone number |
| `POSTAL_CODE` | `<KOD_POCZTOWY_1>` | postcode |
| `SECRET` | `<SEKRET_1>` | password, API key or token |
| `IP_ADDRESS` | `<IP_1>` | IPv4 or IPv6 address |
| `MAC_ADDRESS` | `<MAC_1>` | MAC address |
| `ADDRESS` | `<ADRES_1>` | street and number |
| `PLATE` | `<REJESTRACJA_1>` | vehicle registration, Polish or foreign, after its label or beside a car |
| `VIN` | `<VIN_1>` | vehicle identification number |
| `DATE` | `<DATA_1>` | any other date; **off by default** |
| `BIRTH_DATE` | `<DATA_URODZENIA_1>` | birth date, beside its label |
| `TAX_ID` | `<NR_PODATKOWY_1>` | foreign VAT, tax, social security or national number |
| `COMPANY_ID` | `<NR_REJESTROWY_1>` | foreign company register number, EORI, LEI, Polish BDO |
| `BANK_ACCOUNT` | `<KONTO_1>` | account that is no IBAN: Bankgiro, Plusgiro, sort code |
| `LAND_REGISTER` | `<KW_1>` | land register number |
| `PARCEL` | `<DZIALKA_1>` | land parcel |
| `CASE_NUMBER` | `<SYGNATURA_1>` | court, bailiff, prosecutor or notarial case number |
| `COORDINATES` | `<GPS_1>` | GPS coordinates |
| `KSEF` | `<KSEF_1>` | KSeF invoice number |
| `CASE_REFERENCE` | `<ZNAK_SPRAWY_1>` | the reference of an office's case, or of a letter after "Nasz znak" or "Our ref" |
| `CONTRACT_NUMBER` | `<NR_UMOWY_1>` | contract or policy, after its label or under its key |
| `CUSTOMER_NUMBER` | `<NR_KLIENTA_1>` | customer, patient, student, claim, card or meter, after its label or under its key |
| `DOCUMENT_NUMBER` | `<NR_DOKUMENTU_1>` | residence card, student or service card, doctor's PWZ, vehicle papers, prescription, diploma, foreign ID and others, after its label |
| `BUSINESS_DOCUMENT` | `<DOKUMENT_HANDLOWY_1>` | number of an invoice, order, delivery note or offer; **off by default** |
| `OTHER` | `<INNE_1>` | context that identifies someone, found by the [judge](#a-second-opinion-the-judge) only |

## Worth knowing

**Tokens are stable per conversation, not global**, unless you give a key, as for a
[search index](#masking-for-rag-and-search-indexes). Pass the mapping from the latest result to
the next call: the same value keeps the same token, and a token is never reused for another
value. The mapping you pass in is read, not changed, so keep the one each result returns:

```python
mapping = result.mapping
second = anonymizer.anonymize_sync("Ten sam PESEL 50810112354", mapping)
second.anonymized  # "Ten sam PESEL <PESEL_1>"
mapping = second.mapping  # everything so far, for the next turn
```

**A person's token alone is the name in the nominative, and a case after the colon declines it.**
A person the text first names in another case, "faktura dla Jana Kowalskiego", goes out as
`<OSOBA_1:dopełniacz>`, and the mapping keeps "Jan Kowalski". The masked text still restores letter
for letter, and a model that writes `<OSOBA_1>` in a field, in a list or under a letter gets "Jan
Kowalski" there, not "Jana Kowalskiego". A name of one word, one in capitals or in lowercase, and
one that only the vocative gives ("Dario Nowak" may be Daria called by name, or a man called Dario)
are kept as the text wrote them, as is every value that is no person, and their token alone restores
that form; so does a mapping made by 0.6 or older. The model may write
the case its own sentence needs after a colon, and a person's name comes back declined:
`Szanowny Panie <OSOBA_1:wołacz>` gives "Szanowny Panie Janie Kowalski" where the text said "Jana
Kowalskiego". `token_instructions("pl")` asks for it, and every restore understands it, streams and
the gateway included. Declined are names of one or two words the rules read for sure: a listed
first name and a surname such as Kowalski, Nowak, Bednarek, Mickiewicz or Duda. A surname alone
that may be a man's or a woman's, a foreign name, a company and a place come back as written, and
the case is dropped. The other cases of a person who already has a token keep the person's
number and carry their case: after "Jan Kowalski", "Janowi Kowalskiemu" goes out as
`<OSOBA_1:celownik>`, so the model sees one person, and restoring declines the name back into
exactly the form the text wrote. A form that declining does not give back letter for letter, such as
one in capitals, keeps a token of its own, and a stable token from a key carries no case. A surname
written alone takes its person's token as well, with `nazwisko` and its case after it: after "Jan
Kowalski", "Kowalskiemu" goes out as `<OSOBA_1:nazwisko:celownik>` and "Kowalski" as
`<OSOBA_1:nazwisko>`. It does so only where one person of the conversation has that surname in that
form, the first name telling the gender: "Nowakowi" is Jan Nowak's, never Anna Nowak's, and a
surname two people share keeps a token of its own, also from the moment a second person with it
joins the conversation. The mapping keeps the surname under that token as the text wrote it,
`{"<OSOBA_1:nazwisko:celownik>": "Kowalskiemu"}`, so restoring gives it back exactly and the surname
is masked wherever it comes later. A model may write such a token itself and gets the surname alone,
declined. A company's name without its legal form takes the company's token with `nazwa`,
`<FIRMA_1:nazwa>`, and the mapping holds it as written; where two companies go by one name, in
another letter case than the first and with an ending, "Budexu", it keeps a token of its own, as it
does with stable tokens. `CASED_TOKEN_PATTERN` matches a token with a case or without, a surname's
token and a company's with `nazwa`.
Spellings that differ only in letter
case, in the kind of whitespace (a no-break space, a line break, a run of spaces) or in invisible
characters are the same value, and so are an identifier's groups written apart or together: they
share its token, and restore writes the spelling seen first. Passwords and custom types are the
exception, since two passwords that differ in case are two passwords, and a password never shares
a token with a name that reads alike. A one-word name found in all lowercase keeps a token of its
own too, for the reason below.

**Every occurrence of a masked value is masked**, also where no detector would recognise it on its
own: as written, in capitals, across a line break, with a zero-width character in it, with
Cyrillic or Greek letters that look Latin in it, with its groups spaced differently, and around
whatever a detector found inside it. Three exceptions keep ordinary words readable. A capitalised
one-word name is not matched in all lowercase, because Zima, Kot and Wilk are surnames and "zima"
is winter; identifiers such as a VIN or an e-mail address are matched in any case. A value shorter
than four letters is not matched inside a longer word, so "Jan" leaves "Janusz" alone; a surname
of three letters is matched with a case ending glued on, "Lisowi" or "Lisem" for Lis, and "Lista"
stays. A number shorter
than six digits, such as a PIN, is not matched inside a longer number, a date, a time or an
amount: "15.04.2025", "2024-2025", "2025,50" and "20250" stay readable when the PIN is 2025, while
"w 2025 roku" and "PIN/PUK 2025/36912874" do not.

**A token you write stays yours.** A placeholder such as `<PESEL_1>` in your own text is never handed
to real data. It joins the mapping as standing for itself, so the reservation holds in later turns
too.

**The mapping is the sensitive half.** `result.anonymized` holds a token for everything the
detectors found, and only what they missed in the clear; `result.mapping` is the key that undoes
it. Store the mapping the way you would store the original document; a
[key file](#keeping-the-mapping-a-key-file-and-a-report) keeps it encrypted under a password.

**Replaying a conversation?** `mask_known_values(text, mapping)` masks every value a mapping already
holds in text that was masked earlier, such as history sent again after a new value got its token.
The surname of a person it holds is masked on its own as well, as `<OSOBA_1:nazwisko>`.
The same call checks a payload before it leaves: `mask_known_values(payload, mapping) == payload`
means no value the mapping holds is left where the library would mask it. A phone number held with
its +48 is found without it, and so is a Polish account or NIP without its PL, and, after its label,
a KRS number without its zeros. For a whole request body, a text, bytes or JSON-like,
`leaked_tokens(body, mapping)` names the tokens whose values would still go out, never the values,
so the result may be logged; the gateway runs it on every call. An object that is not JSON, such as
a date, a `Decimal` or a client's own message class, is a `TypeError`, since an empty list would say
that nothing leaks from it: pass `default=str`, or the function you write the body as JSON with.

**Words of your own.** In-house names no rule can know, such as a project codename or a client,
go on a denylist and are masked wherever they appear, in any case and across line breaks:

```python
guards = default_guards(denylist=["Projekt Wichura", "Zakład Nowak"], with_ner=False)
```

A company listed with its legal form, "Siłownia Testowa Sp. z o.o.", is found without it too when
two words or more are left, written as on the list or in capitals, and a listed number of nine
digits or more, such as a NIP, however its digits are grouped.

**Checking the answer.** After restoring, `anonymizer.sweep(restored, mapping)` reports tokens the
model invented and personal data its answer added: `report.is_clean`, or `report.unknown_tokens`
and `report.new_spans` to look at.

## Keeping the mapping: a key file and a report

The mapping is what turns the tokens back into names, so it has to be kept as safely as the
original document. `pip install "polanon[keyfile]"` adds a file for it, encrypted under a password,
to keep, to back up or to move to another machine:

```python
from polanon.keyfile import load_mapping, save_mapping

save_mapping(result.mapping, "umowa.key", password)
mapping = load_mapping("umowa.key", password)  # on any machine, with the same password
print(Anonymizer.restore(answer, mapping))
```

The mapping is encrypted with AES-256-GCM under a key that Argon2id derives from the password, with
64 MiB of memory, 3 passes and 4 lanes, as RFC 9106 recommends. The salt and the nonce are new for
every save and sit in the file's header, which the encryption authenticates along with the mapping.
A wrong password raises `WrongPasswordError`; a file that is not a key file, is cut short or was
changed after it was saved raises `CorruptKeyFileError`, and one a newer polanon wrote
`UnsupportedKeyFileError`. All three are `KeyFileError`, a `ValueError`, and no message holds a
value or the password. Whoever gets the file can try passwords against it at the cost of one
Argon2id run each, so a long passphrase keeps it shut and a short one does not: four digits fall in
about twenty minutes. A password shorter than 12 characters, a number shorter than 16 digits, a
few characters repeated and a common word or a row of keys with little added, `password1234` or
`qwertyuiop12`, get a warning, on the command line too. A save replaces an existing file
only once the new one is whole on disk, and through a symbolic link it replaces the file the link
points to.

`replacement_report` lists what the masking replaced, for the records data protection asks you to
keep: each token, its entity type, the original, and how many times the masked text holds it, a
person's token in another case such as `<OSOBA_1:celownik>` included. A surname written alone has a
row of its own under the token the mapping holds it with, `<OSOBA_1:nazwisko:celownik>` for
"Kowalskiemu", as a `PERSON`. Each token in the text counts toward the token whose value restoring
puts back for it, so the counts are what restoring replaces. It needs no extra:

```python
from polanon.report import replacement_report

report = replacement_report(result)  # or replacement_report(mapping, masked_text)
report.save("zamiany.csv")  # opens in Excel; readable by its owner only
report.save("ewidencja.csv", originals=False)  # tokens, types and counts, no originals
report.to_json()  # [{"token": "<OSOBA_1>", "entity_type": "PERSON", "original": ..., "occurrences": 1}]
```

**The report holds the originals.** Keep it, send it and delete it as you would the mapping, or
leave them out with `originals=False` where the record needs only what was replaced and how often.
`save` writes JSON for a name ending in `.json` and CSV for any other. In the
CSV, a value a spreadsheet would read as a formula, such as a phone number starting with "+", is
written after an apostrophe, so the spreadsheet shows it and runs nothing; the JSON holds every
value exactly. A placeholder you wrote yourself, which stands for itself in the mapping, replaced
nothing and has no row.

From the command line, `--save-key` keeps the mapping in a key file instead of printing it, and
`--report` writes the report, as JSON for a name ending in `.json` and as CSV for any other, without
the originals with `--report-without-originals`.
`--key` reads a key file back: `--restore` restores with its mapping, and masking starts from it,
so the next document of the same case keeps the tokens of the first. Masking with `--key` needs
`--save-key`, which saves the grown mapping, to the same file too, or `--mapping` for a copy in
plain JSON: the mapping of a key file is never printed, so leaving out an option never puts it on
the terminal or in a log.

```bash
polanon --file umowa.txt --save-key sprawa.key --report umowa.csv > masked.txt
polanon --file aneks.txt --key sprawa.key --save-key sprawa.key > aneks-masked.txt
polanon --restore --key sprawa.key --file answer.txt  # tokens of both documents restored
```

An answer that is a file, a DOCX the model edited, is restored into a file with `--out`, as
[Documents](#documents-pdf-docx-xlsx-and-scans) describes.

The password comes from the `POLANON_KEY_PASSWORD` environment variable, or is asked for at the
terminal: twice for `--save-key` alone, and once with `--key`, since the key file tells a wrong
one; `--save-key` then saves under that password too. It is never an argument, which other users
of the machine could read in the list of processes. A wrong password, or a file that is no key
file, was cut short or was changed, stops the command before anything is masked or written, with
a message that names the file and no value. The key file is replaced only once the new one is
whole on disk, and nothing but `--save-key` may write over the file `--key` reads. `--restore`
takes its mapping from `--mapping` or from `--key`, never from both, and `--report` then counts
the tokens of the masked text it restores, such as the model's answer.

## Choosing what to mask

`Anonymizer(guards)` masks `DEFAULT_ENABLED`: every type in `ENTITY_TYPES` except `DATE` and
`BUSINESS_DOCUMENT`. A date rarely identifies anyone, and masking every deadline leaves the model
unable to answer; the number of an invoice or an order names nobody, but finds the buyer for whoever
has the firm's system, so turn it on where that matters. A birth
date does identify someone, so a date after "ur.", "data urodzenia", "DOB" or "geb." is its own
type, `BIRTH_DATE`, and stays masked. Pass `enabled` to choose for yourself:

```python
from polanon import DEFAULT_ENABLED, ENTITY_TYPES, Anonymizer, default_guards

guards = default_guards(with_ner=False)
Anonymizer(guards, enabled=DEFAULT_ENABLED | {"DATE"})  # dates too
Anonymizer(guards, enabled=DEFAULT_ENABLED | {"BUSINESS_DOCUMENT"})  # invoices and orders too
Anonymizer(guards, enabled={"PESEL", "NIP", "IBAN"})  # identifiers only
list(ENTITY_TYPES)  # every name you can use
```

A name that is neither built in nor declared in a guard's `entity_types` raises `ValueError`, so a
typo such as `"PERSONS"` cannot quietly switch masking off. `polanon.policy.enabled_entities`, which
reads the types from a settings field, `"pesel, emial, IBAN"`, drops such a name and logs a warning
with its place in the list and the type that was probably meant, `EMAIL`.

With the spaCy model, `mode` sets how much of what it reads as a name is masked. The Polish model
takes English words for names, and an AI agent's prompt, tools, code and logs are full of them:
"return", "message" or a button's "Uncheck" become tokens the model cannot read. The default,
`mode="normal"`, leaves out what the model finds in English prose, in code and identifiers, and a
place written in lowercase; the price is a name opening an English sentence, or "jadę do gdyni",
which go out as written. `mode="paranoid"` masks all of it:

```python
guards = default_guards(mode="paranoid")
```

On the calls of an AI agent in `benchmarks/`, "normal" lets 2 of 284 marked occurrences through,
and 2% of the token uses hide nothing; "paranoid" lets 1 through, a name in Cyrillic no guard
finds, and more than half of the token uses hide nothing. The rules are the same in both, so without the model
the mode changes nothing.

In the normal mode, an ML filter drops more of what the model reads as a name: a logistic
regression that weighs the span, its words and the words around it, their vectors and what the
rules found there, fitted on public Polish data. It masks the same values whole on every
benchmark and leaves about a quarter fewer spans that hide nothing: on a part of OpenPII held out
until it was done, 400 instead of 539. It adds about half a millisecond to a text the model takes
twelve to read, and it learns nothing from the texts it masks: it ships as fixed weights. Its
weights read the vectors of `pl_core_news_md`, so with another spaCy model the hand-written
filters decide alone. It is on by default; the
[benchmark notes](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#the-ml-filter)
tell how it was fitted and measured, and this leaves the decision to the hand-written filters:

```python
guards = default_guards(ml_filter=False)
```

## More names: the arbiter

The spaCy model misses names it has not seen written that way: a street without "ul.", a foreign
surname after a first name, a district after a town. `arbiter=True` reads the Polish lines with
[FastPDN](https://huggingface.co/clarin-pl/FastPDN) too, CLARIN-PL's transformer for Polish
named entities, and lets the arbiter, a logistic regression, decide between the two models:

```python
guards = default_guards(arbiter=True)
```

It needs `pip install "polanon[arbiter]"`, the spaCy model, and FastPDN exported once:

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install transformers onnx
python -m polanon.fastpdn        # writes ~/.cache/polanon/fastpdn, about 500 MB
```

torch is needed for that one run only; the arbiter then reads FastPDN with onnxruntime. polanon
does not ship FastPDN: it is CLARIN-PL's, licensed CC-BY-4.0, and the export writes that notice
next to the model.

Three rules limit what it may change. A person or a place the spaCy guard masks stays masked, and
known to the rest of the conversation: the arbiter only adds them. On OpenPII's and KPWr's test
parts, 5,323 texts, it left none of 3,946 in the clear, nor any of them when named again; 0.4.5
left 2, and 343 of 4,358 when named again. That is a measurement, not a proof; it also held in the
worst order of messages and with stable tokens. Companies may be fewer. Organisations come from the spaCy model alone, so
a brand FastPDN sees in a Polish sentence about the stock market stays readable, and the arbiter
may drop one of the spaCy model's that names nobody. A line that is not Polish, English prose,
code or JSON, is decided as the spaCy guard decides it.

| Benchmark | spaCy guard | Arbiter |
|---|---:|---:|
| OpenPII test part: values masked whole, of 5,255 | 4,048 | **4,269** |
| the same: spans outside the values | 282 | **260** |
| OpenPII, a part held out until it was done, measured once, with 0.4.5: values masked whole | 4,916 | **5,229** |
| the same: spans outside the values | 401 | **346** |
| KPWr test part: people, cities, streets and companies masked whole, of 1,557 | 1,392 | 1,502 |
| The 13 documents of `benchmarks/samples/`: of 190 values, and spans over nothing | 189, 6 | 188, 6 with 0.5.2, not measured since |
| An agent's calls: of 284 occurrences let through, and uses of tokens over nothing | 2, 6 | 2, 6 |

FastPDN learned KPWr's train part, so its KPWr numbers flatter it, and the arbiter was fitted on
OpenPII rows like those it is measured on, as the ML filter was. On an ordinary desktop the 1,000
OpenPII texts, all of them Polish, take 54 s instead of 17. The agent's calls, mostly English, code
and JSON, take 3.6 s instead of 2.1 the first time, and 0.9 s either way when the history comes
again. It holds about 1 GB more in memory. The
[benchmark notes](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#the-arbiter)
tell how it was fitted and measured. The gateway takes it as `--arbiter`.

## A second opinion: the judge

Rules and a language model miss what identifies someone only by context: "the finance director of
the only steelworks in town". A judge is a small model that reads the *masked* text after stage 1
and flags such fragments. polanon has its own, for Polish:
[polanon-judge-1.5B](https://huggingface.co/Boromat/polanon-judge-1.5B-GGUF), Bielik 1.5B trained
on what the guards leave in the clear. Serve it on your own machine with llama.cpp, so the review
never leaves your network:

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
    judge_fallback="block",  # refuse to go on if the judge is down
)


async def main(text: str) -> None:
    try:
        result = await anonymizer.anonymize(text)
    except JudgeError:
        ...  # the judge was down, and "block" means nothing goes out


asyncio.run(main("..."))
```

`RemoteJudge` and `OllamaJudge` refuse, when they are built, a setting no review could work with: an
empty model or key, an address without `http://`, a timeout that is not above zero. Without
`judge_fallback="block"` such a judge failed every time, and every text went on with stage 1 alone.

It needs `pip install "polanon[ner,judge]"`, the spaCy model and llama.cpp's `llama-server`, which
downloads the model, 973 MB, on its first start. Keep `--no-jinja`: with llama.cpp's Jinja
templates, every request for JSON fails on this model. On public test data it never saw, it names
90% of what the default guards leave in the clear, with 1.9 false alarms per 100 texts. On six CPU
cores it takes about 1.3 s a text and under 2 GB of memory. The
[benchmark notes](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#a-judge-of-what-is-left)
tell how it was trained and measured. With `judge_fallback="send_stage1"` the call goes on when the
judge is down; `result.judge_failed` says that stage 1 went out alone, and so does a warning in the
log.

Judges are asynchronous, so `anonymize_sync` refuses an anonymizer that has one. `RemoteJudge`
takes any OpenAI-compatible endpoint, and `OllamaJudge` a model in Ollama. Pointed at a server
outside your network, a judge sends the masked text out of it, which makes it a testing aid rather
than a privacy control.

## Names that should stay readable

A language model flags "Facebook" or "Google Ads" as an organisation, which masks the very thing a
question is about. Pass an allowlist and those detections are dropped before tokens are assigned:

```python
from polanon import WELL_KNOWN_NAMES, Anonymizer, default_guards

anonymizer = Anonymizer(default_guards(), allowlist=WELL_KNOWN_NAMES)
```

Any list of names will do: `allowlist=[*WELL_KNOWN_NAMES, "Zorza"]`. An `Allowlist` made of one, as
earlier versions asked for, works as before, and is built once when many anonymizers share it.

`WELL_KNOWN_NAMES` holds platforms and office tools, public institutions and filing programs
such as ZUS, Płatnik, NFZ and KSeF, and the models and tools an AI agent names, such as
OpenRouter, DeepSeek and Home Assistant with its "HA", hardware such as Dell or Roborock, and
the languages and tools a programmer names, such as Python, Django, PostgreSQL or Kubernetes.
A name also matches its Polish case forms
("Facebooku", "Canvie", "ZUS-ie", "Pythonie", "Linuksie", "Home Assistanta"). Only detections of names are dropped, and only when every word in them is on the list; identifiers, the denylist and
values a conversation has already masked stay masked.

The names of courts, prosecutors' offices and public authorities stay readable without any list:
a court, its department or a tax office identifies nobody, and a model drafting a letter to one
needs its name. The town in such a name stays masked as a place by default, because a court sits
where the parties live and its town tells where to look for them:

```python
from polanon import Anonymizer, default_guards

text = "Sąd Rejonowy w Rzeszowie, I Wydział Cywilny, sygn. akt I C 1234/25, sędzia Anna Nowak"
Anonymizer(default_guards()).anonymize_sync(text).anonymized
# "Sąd Rejonowy w <MIEJSCE_1>, I Wydział Cywilny, sygn. akt <SYGNATURA_1>, sędzia <OSOBA_1>"
Anonymizer(default_guards(), institutions="readable_with_town")  # "Sąd Rejonowy w Rzeszowie, ..."
Anonymizer(default_guards(), institutions="masked")  # "<FIRMA_1>, <FIRMA_2>, ...", as before
```

Courts of every kind are recognised with their departments, "Sąd Rejonowy dla
Krakowa-Śródmieścia w Krakowie, XI Wydział Gospodarczy Krajowego Rejestru Sądowego", "Naczelny
Sąd Administracyjny", "Trybunał Konstytucyjny", and so are prosecutors' offices, a bailiff at a
court, tax, city and municipal offices, county offices (starostwa), the self-government appeal
boards, the police and the social insurance office (Zakład Ubezpieczeń Społecznych), in every
grammatical case, in capitals and without Polish letters.
Only what a guard or the judge took for an organisation or a place wholly inside such a name is
left readable. Quotation marks around a name are no part of it: "„Sąd Rejonowy w Rzeszowie”" is
read as the name between them, and the marks stay in the text. A person next to one ("sędzia
Anna Nowak", "komornik Jan Kowalski"), a case
number, any other identifier, a company whose name merely holds one ("Urząd Skarbowy Consulting
Sp. z o.o."), the denylist and every value the conversation has already masked stay masked. A
town masked as where somebody lives is masked in a court's or an office's name too, in whichever
grammatical case the name writes it: with "84-230 Rumia" in an address, "Urząd Miasta Rumi" goes
out as "Urząd Miasta <MIEJSCE_2>", with `"readable_with_town"` too. On OpenPII and KPWr the
default masks every value it masked before, with 2 fewer false alarms; `"readable_with_town"`
leaves 3 of KPWr's 437 towns in the clear, towns of courts and offices that KPWr annotates as
towns, and so is not the default. In the court's summons among the agent's calls in
`benchmarks/`, `"masked"` hides the court, its department, a bailiff and his court, a city office
and a prosecutor's office behind 9 tokens that hide nothing, used 12 times; the default sends
every one of them as written but for its town. `"masked"` hides what the language model or a guard of
yours reads as an organisation: with the rules alone, courts and offices stay as written, and their
towns too.

## The pieces

| Module | What it is for |
|---|---|
| `guards/` | deterministic detectors. Each returns `Span`s in original-text coordinates |
| `fastpdn.py` | exports FastPDN once, for the arbiter in `guards/arbiter.py` |
| `pipeline.py` | runs the guards in a thread, resolves overlaps, assigns stable tokens |
| `policy.py` | the entity taxonomy and the token naming (`<OSOBA_1>`, `<PESEL_1>`) |
| `institutions.py` | finds the names of courts, prosecutors' offices and public authorities, left readable |
| `judge/` | the optional second stage: a model reviews the masked text for what still identifies |
| `stream_restore.py` | puts originals back into a streamed reply without splitting a token |
| `turn.py` | masks everything one call to a model sends, with one mapping, and restores what it gets back |
| `pseudonyms.py` | computes stable tokens from a secret key, the same in every document and process |
| `index.py` | masks documents and questions for a search index, with the store of what tokens hide |
| `integrations/haystack.py` | Haystack components that mask documents and questions and restore answers |
| `gateway/` | a gateway compatible with the OpenAI API, run on the operator's own machine |
| `output_sweep.py` | flags invented tokens and personal data the answer introduced |
| `keyfile.py` | saves the mapping to a file encrypted under a password, and reads it back (`polanon[keyfile]`) |
| `report.py` | lists what was replaced, token by token, as CSV or JSON, for data-protection records |

## Adding a detector

Subclass `Guard`, return spans in original-text coordinates and respect the `enabled` set. A type of
your own goes in `entity_types`, which turns it on by default; it becomes the label of its tokens,
so it is written in uppercase letters and underscores:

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


anonymizer = Anonymizer([EmployeeIdGuard(), *default_guards(with_ner=False)])  # yours first
anonymizer.anonymize_sync("Nr pracownika: EMP-11111").anonymized  # "Nr pracownika: <EMPLOYEE_ID_1>"
```

After the built-in guards, yours would lose such a tie: they read a number after "Nr pracownika" too,
as `<NR_KLIENTA_1>`.

The score decides who wins where detections overlap: 1.0 for a value a checksum, a label or an
official format vouches for, 0.85 for a statistical guess; the judge's findings score 0.5. A Polish
name with its surname scores 0.9 and a first name alone 0.8, so a guess of a place wins over it. A
secret is masked whole, with whatever was detected inside it. A quotation mark at an end of a
name, a span of the type `PERSON`, `ORG`, `LOCATION` or `OTHER`, stays in the text, outside the
token, "„<FIRMA_1>”", unless the mark it pairs with is inside the name, as in "Spółdzielnia
„Zorza”"; a span of any other type is masked as your guard returned it. A span outside the text,
a type spelled any other way, or one spelled like a built-in token label (`OSOBA`, `DATA`) raises
`ValueError` naming your guard. Where two guards tie, the one earlier in the list wins, so put
yours first to have its type kept.

[Extending polanon in Python](https://github.com/boromat/polanon/blob/main/docs/EXTENSION_API.md#extending-polanon-in-python)
goes further: a type of your own, a policy, and what each mistake raises.
[`examples/own_guard_offline.py`](https://github.com/boromat/polanon/blob/main/examples/own_guard_offline.py)
is a whole script to start from: a guard that checks a check digit, at work in a text, a CSV file and
a turn.

## Before you rely on it

Masking is pseudonymisation, not anonymisation in the legal sense, and no detector catches
everything. The [threat model](https://github.com/boromat/polanon/blob/main/docs/THREAT_MODEL.md) says what is covered, what is
not, and what stays your application's job, starting with keeping the mapping safe.

polanon was built as the masking engine of [PolGate](https://github.com/boromat/polgate), a
self-hosted hub that lets a team use Claude or GPT on real documents without sending personal data
to the provider. The library knows nothing about it, with no HTTP, no database and no settings,
and a test fails if it ever starts to.

## Used by

[PolGate](https://github.com/boromat/polgate) is a self-hosted company chat for Claude and GPT
built on polanon: every message and uploaded document is masked on the server before it reaches the
model, and the answer streams back with the originals in place. It adds what a team needs around
the library: an encrypted vault for the mapping, retention that deletes, an audit log of types and
counts, and an admin panel for the policy, including the allowlist and denylist.

[PolCV](https://github.com/boromat/polcv) writes CVs for Polish job postings and can mask the
candidate's name, contact details and company names with polanon before any text reaches the
model, then put them back into the answer. It adds a guard of its own for what the profile already
knows, such as a LinkedIn link with the name in it, as
[Adding a detector](https://github.com/boromat/polanon#adding-a-detector) describes. polanon stays optional there: the app installs it on request, talks to it through a
small JSON-lines bridge, and sends nothing at all while masking is on but polanon is not working.

[AInonim](https://chromewebstore.google.com/detail/ainonim/amodncdmbdpdoljgebacpdhccmphlmgd), an
independent Chrome extension by Dariusz Koryto ([source](https://github.com/dkoryto/ainonim)),
masks Polish personal data in AI chats such as ChatGPT, Claude and Gemini, and in web forms, before
the text is sent. It runs polanon's rule-based guards inside the browser through Pyodide
(WebAssembly), with no server and no account, and shows the originals back in the chat's answers,
in the right grammatical case, on the user's screen only.

## Written about

- [unknowNews](https://news.mrugalski.pl/post/833420581541117952/13-listopada-2026), Jakub Mrugalski's newsletter, 13 November 2026: "polanon -
  zamaskuj polskie dane osobowe przed wysłaniem ich do LLM-a".
- [blog.prokulski.science](https://blog.prokulski.science/2026/11/16/pamiec-agentow-ai-polskie-pesel-e-w-promptach-i-wykresy-gestosci-w-power-bi/),
  Łukasz Prokulski's weekly review, 16 November 2026: how polanon masks PESEL, NIP and IBAN
  reversibly, names in every case, before a text reaches a language model.

## Contributing

Bug reports, missed values and new detectors are welcome: see
[CONTRIBUTING.md](https://github.com/boromat/polanon/blob/main/CONTRIBUTING.md). A way to get an original value past the
masking is a security report, made privately as [SECURITY.md](https://github.com/boromat/polanon/blob/main/SECURITY.md)
describes.

MIT licensed.
