# polanon

[![CI](https://github.com/boromat/polanon/actions/workflows/ci.yml/badge.svg)](https://github.com/boromat/polanon/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://github.com/boromat/polanon/blob/main/pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/boromat/polanon/blob/main/LICENSE)

**English** | [Polski](https://github.com/boromat/polanon/blob/main/README.pl.md)

**Reversible PII masking for LLM calls, Polish-first.** Mask personal data before a prompt leaves
your network, send only tokens to the model, and put the originals back into its answer, even
while it streams. Pure Python: the standard library is the whole core.

[Written about us](https://github.com/boromat/polanon#written-about)

<p align="center"><a href="https://boromat.pl/en/demo/"><img src="https://raw.githubusercontent.com/boromat/polanon/main/docs/try-demo.svg" alt="Try polanon in your browser"></a></p>

**Without writing code**, with the gateway in Docker. Claude Code, n8n, Open WebUI, LibreChat,
Hermes Agent and any other tool that speaks the OpenAI or Anthropic API keep working as they did,
and every call is masked before it leaves:

```bash
export POLANON_UPSTREAM_KEY=sk-...                 # your provider's key
export POLANON_GATEWAY_KEY=$(openssl rand -hex 16)  # the key your tools will send
docker run --rm -p 127.0.0.1:8787:8787 -e POLANON_UPSTREAM_KEY -e POLANON_GATEWAY_KEY \
    ghcr.io/boromat/polanon-gateway:0.5 --upstream https://api.openai.com/v1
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
# Proszę o korektę faktury dla <OSOBA_1>, PESEL <PESEL_1>, konto <IBAN_1>, mail <EMAIL_1>.

answer = "Korekta dla <OSOBA_1> (PESEL <PESEL_1>) jest gotowa."  # what the model replied
print(Anonymizer.restore(answer, result.mapping))
# Korekta dla Jana Kowalskiego (PESEL 50810112354) jest gotowa.
```

The model only ever sees `<OSOBA_1>`. The mapping that turns it back into a name never leaves your
process. `anonymize_sync` works in scripts, Django and Flask views, Celery tasks and notebooks; in
async code, `await anonymizer.anonymize(...)` does the same work in a worker thread.

## Why another PII library

General-purpose tools are built around English. Polish data needs three things they do not do out
of the box:

- **Checksums.** A PESEL, NIP, REGON, ID card number, IBAN or payment card is validated, not just
  pattern-matched: the checksum rejects most random digit strings (for a PESEL, together with the
  birth date, about 98% of them), while a valid number always passes. KRS numbers, which have no
  public checksum, and passports are recognised next to their label as well. Eleven digits right
  after the word PESEL are masked even with a typo in them.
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
| On Polish data neither was tuned on ([OpenPII, KPWr](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#on-data-polanon-was-never-tuned-on)) | 72% of 5,255 values masked whole with `pl_core_news_md`, 299 false alarms; 77% and 256 with the [arbiter](#more-names-the-arbiter); 95% and 256 with the arbiter and [its judge](#a-second-opinion-the-judge); 90% of people in real text, 98% with both | 66%, 2,640 false alarms; 90% of people (presidio-analyzer 2.2.366, same model) | Not measured | Not measured |
| On polanon's own [sample documents](https://github.com/boromat/polanon/blob/main/benchmarks/README.md), tuned on | 99% fully masked with `pl_core_news_md`, 93% with rules alone | 67% with the same model | Not measured | Not measured |
| License | MIT | MIT | Apache-2.0 | MIT |

Compared from each project's own documentation and source on 3 November 2026; measured on 17
November 2026, and again on 20 December 2026 for polanon 0.5.2, with its judge added.
Only Presidio was run, with the scripts in `benchmarks/`. polanon's own thirteen
documents are not neutral ground: its author wrote them and tuned its rules on them, and Presidio
had only the Polish model, also for the three invoices from abroad. The Polish rows of ai4privacy's
OpenPII and CLARIN-PL's KPWr are: polanon was never tuned on the parts measured, and on them the
gap narrows to five points and eight times fewer false alarms, with a tie on people, where the same
spaCy model does the work. Presidio wins on random codes written without a label, which it reads
with low-score patterns that also mark product codes and order numbers. polanon's own judge, a model
that reads the masked text on your machine, takes such codes from their context instead: with the
arbiter and the judge, polanon masks 95% of those values with 256 false alarms and 98% of the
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
| A [gateway](#a-gateway-for-any-openai-compatible-tool) for tools that use the OpenAI API | `pip install "polanon[gateway]"` |
| Text out of PDF, DOCX and XLSX files, and [masked copies](#documents-pdf-docx-xlsx-and-scans) of them | `pip install "polanon[docs]"` |
| Scans and photos too, read by OCR | `pip install "polanon[docs,ocr]"` and tesseract with its Polish data |
| The gateway as a Docker image, with the spaCy model inside | `docker pull ghcr.io/boromat/polanon-gateway:0.5` |

Then use `default_guards()` with the model, or `default_guards(with_ner=False)` without it.
Another spaCy model is one argument away: `default_guards(spacy_model="pl_core_news_lg")`.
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
polanon --ner --institutions masked --file pismo.txt  # courts and offices masked as well
polanon --skip GPS --skip KW --file pismo.txt  # GPS coordinates and land registers left readable
```

`--restore` puts the originals back into masked text, such as the model's answer, with the mapping
`--mapping` wrote, a person named in another case included; a token the mapping does not hold
stays as it is. `--json` writes one JSON object to stdout instead, for a script: the text, and the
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
| DOCX | A DOCX file with its formatting. A value that runs across several runs goes into the first run's formatting, and the others lose that text. The body, tables, text boxes, headers, footers, footnotes, comments and properties are masked, and so is what Word keeps without showing it: text deleted with changes tracked, field codes, link targets. |
| XLSX, XLSM | A workbook masked cell by cell with one mapping, a PESEL kept as a number too. A formula keeps its code and the text in its quotes is masked; comments, headers, footers and links are masked as well. |
| TXT, MD, LOG, JSON, CSV, TSV | The same file in UTF-8, masked as text; a CSV cell by cell, with its delimiter. |
| PDF, and pictures by OCR | Text, `.txt` or `.docx`: the layout is not rebuilt. |

Each file is masked as one text, so a value recognised anywhere in it is masked everywhere in it,
also before the place it was recognised. Who wrote, changed or commented on a document is cleared
rather than masked. A pivot table keeps a copy of all its source rows, so it is left out of the
masked workbook and its cells stay as values; a chart drops its copies of the cells and reads the
masked ones when the file is opened. Pictures inside a document, the names of sheets, which
formulas refer to, and file names stay as they are.

A file gets the safeguards an upload to a server would: an Office file that declares it unpacks
past 200 MB, or past 64 MB of XML read whole, is refused unread, a picture of more than 50 million
pixels is not given to OCR, and a damaged file is reported as unreadable without quoting it. OCR
needs the `ocr` extra and the tesseract program with its Polish data, which pip cannot install:
`apt install tesseract-ocr tesseract-ocr-pol` on Debian and Ubuntu, or tesseract's installer for
Windows with Polish ticked.

## Streaming

A provider streams arbitrary fragments, so `<OSOBA_1>` can arrive as `<OSO` and `BA_1>`. The
restorer holds back anything that could still grow into a token:

```python
restorer = Anonymizer.stream_restorer(result.mapping)
for chunk in stream:  # "Dzień dobry <OSO", "BA_1>, PESEL <PESEL", "_1> zweryfikowany."
    print(restorer.feed(chunk), end="")
print(restorer.flush())
# Dzień dobry Jana Kowalskiego, PESEL 50810112354 zweryfikowany.
```

## With Claude, GPT or a local model

Mask before the call, restore while the answer streams. With the Anthropic SDK:

```python
import anthropic
from polanon import Anonymizer, default_guards

anonymizer = Anonymizer(default_guards(with_ner=False))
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

Telling the model what the tokens are keeps it from rewriting them. The
[examples](https://github.com/boromat/polanon/tree/main/examples) go further:
`openai_chat.py` does the same for any OpenAI-compatible endpoint (OpenAI, OpenRouter, Azure, vLLM,
a local Ollama), and `anthropic_chat.py` holds a conversation whose history keeps masked text only,
so an answer restored for the reader is never sent back in the clear. Both are tested in CI against
the real SDKs, offline.

## A chat turn with tools

A turn of a chat with tools sends more than the question: the history, and the result of every tool
the model calls. `anonymizer.turn()` masks all of it with one mapping, puts the originals back into
the tool arguments and the answer, and refuses instead of sending anything it could not mask:

```python
import json

import anthropic
from polanon import Anonymizer, MaskingUnavailableError, default_guards, token_instructions

anonymizer = Anonymizer(default_guards(with_ner=False))
client = anthropic.Anthropic()


def chat(history: list[dict], clients: list[str]) -> None:
    """One turn. `history` ends with the question; SYSTEM, TOOLS and run_tool are your own."""
    try:
        turn = anonymizer.turn(known=clients, unknown_blocks="drop")
        messages = turn.mask_messages(history)
        while True:
            restorer = turn.stream_restorer()
            with client.messages.stream(
                model="claude-opus-5-5",
                max_tokens=64000,
                system=SYSTEM + "\n\n" + token_instructions("en"),
                tools=TOOLS,
                messages=messages,
            ) as stream:
                for text in stream.text_stream:
                    print(restorer.feed(text), end="")
                response = stream.get_final_message()
            print(restorer.flush())
            messages.append({"role": "assistant", "content": response.content})
            if response.stop_reason != "tool_use":
                return
            results = []
            for block in response.content:
                if block.type == "tool_use":
                    result = run_tool(block.name, turn.restore_data(block.input))
                    masked = json.dumps(turn.mask_data(result, default=str), ensure_ascii=False)
                    results.append(
                        {"type": "tool_result", "tool_use_id": block.id, "content": masked}
                    )
            messages.append({"role": "user", "content": results})
    except MaskingUnavailableError:
        print("Masking is on but not working, so nothing more was sent to the model.")
```

`turn.stream_restorer()` puts the originals back as each response streams in, also a token cut
between two events, as in [Streaming](#streaming). The tests run this example as written here
against the real `anthropic` SDK, offline, so it cannot drift from the library.

**A turn or the lower API.** Take a turn whenever a model gets a list of messages, with tools or
without: it keeps one mapping for all of them, masks a value found in a later message in the
earlier ones too, and refuses on any failure, all of which you would otherwise write yourself. Call
`anonymize_sync()`, `Anonymizer.restore()` and `StreamRestorer` directly for a single text, such as
a document or a prompt you build yourself, when you need the spans of the result, or when the
stage-2 judge must run, which a turn does not take.

**One mapping for the turn.** A client in the history, in the question and in a tool result is the
same `<FIRMA_1>`. To keep the tokens from one turn to the next, start the next one with
`anonymizer.turn(mapping=turn.mapping)`.

**What `mask_messages` masks.** Messages in the Anthropic or the OpenAI format: their text, the
input of `tool_use`, tool results and the arguments of `tool_calls`, with JSON kept valid and ids
and tool names left alone. A value recognised only in the question is masked where it stood earlier
in the history, unrecognised. A block nothing can mask, such as an image or a model's signed
reasoning, is refused, or left out with `unknown_blocks="drop"`. `mask_data` masks the strings in a
value; keys and numbers stay as they are, so keep personal data in string values, and an object
such as a date needs `default=str`.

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
installed. Once the answer is in, `turn.unknown_tokens(answer)` lists the tokens the model made up,
and `turn.sweep(restored)` also looks for personal data the answer added.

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
stored and searched with it. `document.mappings[i]` restores passage `i` exactly as it was written,
"Jana Kowalskiego" in the genitive; keep it with the passage, encrypted, outside the index.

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

**The key.** At least 32 random bytes, one key per company and a `scope=` per index that must not be
linked to another. Keep it in a secret manager, out of the index, the code and the logs;
`Pseudonyms` never shows, pickles or copies it. A new key, scope or number of digits changes every
token, so the index has to be built again: store `pseudonyms.settings` with the index and compare
them at startup. To erase a person, delete the passages holding `pseudonyms.token(name, "PERSON")`,
and those holding the surname's token where nobody else with that surname is indexed. Deleting the
store's entries alone does not unlink them, since the key turns a guess back into the token.

**Collisions.** Twelve digits make two values of one type share a token with a chance of about 1 in
20,000 at 10,000 values, and 1 in 200 at 100,000. Wherever two such values meet, in the store or in
one text, the one that came second gets four digits more.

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
random bytes in hexadecimal:

```python
from haystack import Pipeline
from haystack.components.preprocessors import DocumentSplitter
from haystack.components.writers import DocumentWriter
from polanon import InMemoryMappingStore
from polanon.integrations.haystack import (
    PolanonDocumentMasker,
    PolanonQueryMasker,
    PolanonRestorer,
    PolanonStreamRestorer,
)

mappings = InMemoryMappingStore()  # in production, an encrypted table of yours

indexing = Pipeline()
indexing.add_component("mask", PolanonDocumentMasker(store=mappings))
indexing.add_component("split", DocumentSplitter(split_by="period"))
indexing.add_component("embed", document_embedder)  # any embedder: it gets masked text
indexing.add_component("write", DocumentWriter(document_store))
indexing.connect("mask", "split")
indexing.connect("split", "embed")
indexing.connect("embed", "write")

asking = Pipeline()  # with an embedder, a retriever, a prompt builder and a generator of yours
asking.add_component("mask", PolanonQueryMasker(store=mappings))  # first
asking.add_component("restore", PolanonRestorer(store=mappings))  # after the generator
asking.connect("mask.query", "embed.text")
asking.connect("mask.query", "prompt.query")
asking.connect("retrieve.documents", "restore.documents")
asking.connect("llm.replies", "restore.replies")
asking.connect("mask.mapping", "restore.mapping")

stream = PolanonStreamRestorer(mappings, on_text=lambda text: print(text, end=""))
asking.run({"mask": {"query": question, "stream": stream}, "llm": {"streaming_callback": stream}})
```

[`examples/haystack_rag.py`](https://github.com/boromat/polanon/blob/main/examples/haystack_rag.py)
is the whole of it, offline, with Haystack's stand-in embedder and generator, and the tests run it.
[`examples/haystack_openai.py`](https://github.com/boromat/polanon/blob/main/examples/haystack_openai.py)
is the same with OpenAI's embedder and model: it is paid, so the tests only build it.

**Mask first.** The document masker comes before the splitter, so a whole document is read and a
company or an address is masked where it stands: cut at full stops first, "Firmą Kot Sp. z o.o."
fell apart and went out unmasked. Passages that come split already are masked together when they
name one source in `source_id`, `parent_id` or `__parent_id`. Split by word, sentence, period or
passage: a splitter that counts characters cuts tokens in two, and a half matches nothing.

**Nothing in the document store names a value.** The masked documents are new ones: tokens in the
content and in every string of `meta`, nested keys and the members of sets included. A document's
`id` is a plain SHA-256 of its text, so every string of `meta` shaped like one, which is what
splitters write there, points to the masked twin of its document or becomes a keyed fingerprint.
An `id` Haystack computed is computed again from the masked document; one you chose is masked like
text and kept, so upserts and deleting by `id` still work. What the tokens stand for goes to the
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

**The detectors.** Both maskers use the rules alone unless given `with_ner=True`, and then
`spacy_model`, `mode` and `ml_filter` work as they do in `default_guards`:
`PolanonDocumentMasker(store=mappings, with_ner=True, mode="paranoid")`.

**Saving a pipeline.** The key is a Haystack `Secret`, and a saved pipeline holds the name of its
variable only. A mapping store is saved through its own `to_dict`, which should say where it
connects and never what it holds; `InMemoryMappingStore` has none, so a pipeline with it is built
in code. Haystack 3 loads classes from its own modules only, so allow this one and your store's:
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
    ghcr.io/boromat/polanon-gateway:0.5 --upstream https://api.openai.com/v1
```

Inside a container the gateway listens on every interface, so it starts only with
`POLANON_GATEWAY_KEY`, the key every tool then sends as its API key, and needs
`POLANON_UPSTREAM_KEY`, the provider's key it sends on instead. `-p 127.0.0.1:8787:8787`
keeps the port on this machine. Every option of `polanon-gateway` goes after the image's
name. A model on the same machine, such as Ollama, is `--upstream
http://host.docker.internal:11434/v1`, on Linux with `--add-host=host.docker.internal:host-gateway`.
The image is tagged with the version, such as `0.5.2`, the minor version, `0.5`, and `latest`.

| Tool | Where the base URL goes |
|---|---|
| Hermes Agent | `base_url` of the model or of a named provider in `config.yaml` |
| n8n | the Base URL of the OpenAI credential |
| Open WebUI | the URL of an OpenAI API connection; a team already on it can start both with [deploy/open-webui](deploy/open-webui/), and one choosing a chat now has [PolGate](#used-by) |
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
- An image, a file or audio cannot be masked, so the call is refused; `--drop-unsupported` leaves
  such content out and sends the rest, and `--pass-unsupported` sends it to the provider as it is,
  unmasked, with a file's name, for an operator who wants the model to see it.
- Before anything leaves, the payload is searched once more for every original value, and the call
  is refused if one is still there. Names from code the masking leaves as they are, such as field
  names, ids and tools' names, are not searched.
- A note telling the model what the tokens are joins the system message: `--instructions en`, or
  `none` to leave it out.
- `--paranoid` masks every name the spaCy model finds, as `mode="paranoid"` does. By default
  what it finds in English prose, code and identifiers is left out, since an agent's prompt,
  tools and logs are full of English words the Polish model takes for names.
- `--arbiter` reads the Polish lines with FastPDN too, as `default_guards(arbiter=True)` does
  ([the arbiter](#more-names-the-arbiter)); `--fastpdn-dir` says where it was exported. Asked for
  and not installed, it stops the gateway with the commands that install it, rather than masking
  less than it was started to.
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
- It keeps nothing on disk. A tool sends the whole conversation with every call, and each call is
  masked and restored on its own. With `POLANON_KEY` set to 64 hexadecimal characters, a person
  keeps one token in every call and in every grammatical case.

By default the gateway masks one call at a time, in its own process: the spaCy model is not
shared safely between threads, and Python runs one thread of a process at a time anyway. With
the default guards 100 KB takes about 3 s to mask, so a second tool waits for the first.
`--workers N` masks N calls at once, each in a process of its own with its own copy of the model,
on as many cores, while the gateway's own process keeps serving, streaming and restoring; on a
machine with 16 threads four calls at once took as long as one. More workers than cores gain
nothing.

Each worker holds its own spaCy model: with `pl_core_news_md` about 330 MB for every worker,
while the gateway's own process then loads no model and stays near 55 MB. One process takes
about 340 MB, `--workers 2` about 710 MB and `--workers 4` about 1.4 GB. In Docker the option goes after the image's name, and a
memory limit such as `docker run --memory` has to leave room for every worker. The workers load
the model before the gateway accepts calls, and stop with it. A call goes to a worker and comes
back masked, with its mapping, through a pipe on the same machine, and the worker forgets the
values once the call is masked. Each worker reads `POLANON_KEY` from the environment it inherits,
so stable tokens are the same whichever worker masked a call. A worker that stops, killed for
lack of memory say, fails only the call it was masking, which may be what took the memory: it is
refused with a 503 and nothing is sent, the error OpenAI's and Anthropic's SDKs send again. A new
worker takes its place at once, and the calls waiting for a worker, or sent to one that stopped
before it began them, go to the others or to the new one. Ctrl+C, Ctrl+Break and the SIGTERM
systemd sends every process of a service reach the workers too: they ignore them, and the
gateway finishes the calls it is masking before it stops them.

Keys stay with whoever runs the gateway, and come from the environment only. By default the
tool's own key is passed on; `POLANON_UPSTREAM_KEY` sends another one instead, as a bearer
token or, to Anthropic, as `x-api-key`. The gateway listens on `127.0.0.1`. To reach it from
another machine, set `--host` and `POLANON_GATEWAY_KEY`, which every client must then send,
as a bearer token or as `x-api-key`: without the key it refuses to start. The log names the path, the
status, the time and how many values of each type were masked, never a value.

There is no hosted service: the gateway runs where it is installed, and whoever runs it answers
for that machine, its keys and the provider the calls go to. The
[threat model](https://github.com/boromat/polanon/blob/main/docs/THREAT_MODEL.md#the-gateway) says
what the gateway protects and what it does not.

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
and IPv6, MAC addresses, vehicle registrations after their label ("nr rej."), VINs, passport
numbers, driving licence numbers after their label, land register (księga wieczysta) numbers
checked by their check digit, land parcel numbers after their label and parcels' full
identifiers, court, bailiff and prosecutor case numbers and notarial deed numbers, offices' case
references (znak sprawy, "GK.6730.123.2024.AB"), KSeF invoice numbers checked by their
checksum, GPS coordinates of a point to a hundred metres or closer, in a map's link too, birth
dates, API keys, tokens and passwords, Polish first names with their surnames, and
company names anchored on a legal form ("Sp. z o.o.", "S.A.", "Ltd", "GmbH"). Once a person or a
profile link is masked, the surname or the handle alone is masked wherever it appears in the same
text: "Kowalski" after "Jan Kowalski", in another case too, "Lisowi" after "Katarzyna Lis",
"Dudzie" after "Anna Duda" and "Koziołowi" or "Kozła" after "Adam Kozieł", and "jkowalski" in a
JSON field after "github.com/jkowalski". A case whose stem changes, "Kozła" or "Dudzie", is
masked as a whole word where its capital tells a name: inside a sentence and not in a place's
name, so "w Zielonej Górze" stays after "Michał Góra". At the start of a sentence, where every
word has a capital, it is masked in a case a sentence may open with, written as the surname
declines: "Kozła nie było" and "Dudzie wysłałem ofertę" are masked, and so is "Zimą jest zimno"
after "Jan Zima", while "Kocie oczy" stays after "Jan Kot".
With the `ner` extra, a spaCy model adds the places outside an address or a form field and the
names nothing else marks. An optional second stage lets a small local model review the *masked*
text for what still identifies someone
by context. Other dates are recognised too, but left readable unless you ask for them, and so are
the names of courts, prosecutors' offices and public authorities, as
[Names that should stay readable](#names-that-should-stay-readable) describes.

Text copied from PDFs, Word or macOS is read as a person would read it: letters written as a base
letter plus an accent, no-break spaces and en dashes inside numbers, and invisible zero-width
characters do not hide a value. Neither do escapes written out, as an agent's tools print JSON
and logs: a name after `\n`, or with `\u015b` for "ś", is read as the name. The mapping keeps
each value as it was first written.

On the annotated sample documents in the repository, the rules alone fully mask 93% of the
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

**A token restores the form it replaced, unless the model names a case.** Masking happens on the
text as written, so a name masked in the genitive comes back in the genitive. The model may write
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
declined. `CASED_TOKEN_PATTERN` matches a token with a case or without, and a surname's token.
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
The same call checks a payload before it leaves: `mask_known_values(payload, mapping) == payload`
means no value the mapping holds is left where the library would mask it. For a whole request
body, `leaked_tokens(body, mapping)` names the tokens whose values would still go out, never the
values, so the result may be logged; the gateway runs it on every call.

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
Argon2id run each, so a long passphrase keeps it shut and a short one does not. A save replaces an
existing file only once the new one is whole on disk.

`replacement_report` lists what the masking replaced, for the records data protection asks you to
keep: each token, its entity type, the original, and how many times the masked text holds it, a
person's token in another case such as `<OSOBA_1:celownik>` included. A surname written alone has a
row of its own under the token the mapping holds it with, `<OSOBA_1:nazwisko:celownik>` for
"Kowalskiemu", as a `PERSON`. Each token in the text counts toward the token whose value restoring
puts back for it, so the counts are what restoring replaces. It needs no extra:

```python
from pathlib import Path

from polanon.report import replacement_report

report = replacement_report(result)  # or replacement_report(mapping, masked_text)
Path("zamiany.csv").write_text(report.to_csv(), encoding="utf-8-sig")  # opens in Excel
report.to_json()  # [{"token": "<OSOBA_1>", "entity_type": "PERSON", "original": ..., "occurrences": 1}]
```

**The report holds the originals.** Keep it, send it and delete it as you would the mapping. In the
CSV, a value a spreadsheet would read as a formula, such as a phone number starting with "+", is
written after an apostrophe, so the spreadsheet shows it and runs nothing; the JSON holds every
value exactly. A placeholder you wrote yourself, which stands for itself in the mapping, replaced
nothing and has no row.

From the command line, `--save-key` keeps the mapping in a key file instead of printing it, and
`--report` writes the report, as JSON for a name ending in `.json` and as CSV for any other.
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

`Anonymizer(guards)` masks `DEFAULT_ENABLED`: every type in `ENTITY_TYPES` except `DATE`, because a
date rarely identifies anyone and masking every deadline leaves the model unable to answer. A birth
date does identify someone, so a date after "ur.", "data urodzenia", "DOB" or "geb." is its own
type, `BIRTH_DATE`, and stays masked. Pass `enabled` to choose for yourself:

```python
from polanon import DEFAULT_ENABLED, ENTITY_TYPES, Anonymizer, default_guards

guards = default_guards(with_ner=False)
Anonymizer(guards, enabled=DEFAULT_ENABLED | {"DATE"})  # dates too
Anonymizer(guards, enabled={"PESEL", "NIP", "IBAN"})  # identifiers only
list(ENTITY_TYPES)  # every name you can use
```

A name that is neither built in nor declared in a guard's `entity_types` raises `ValueError`, so a
typo such as `"PERSONS"` cannot quietly switch masking off.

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
| OpenPII test part: values masked whole, of 5,255 | 3,765 | **4,032** |
| the same: spans outside the values | 299 | **256** |
| OpenPII, a part held out until it was done, measured once, with 0.4.5: values masked whole | 4,916 | **5,229** |
| the same: spans outside the values | 401 | **346** |
| KPWr test part: people, cities, streets and companies masked whole, of 1,557 | 1,393 | 1,502 |
| The 13 documents of `benchmarks/samples/`: of 190 values, and spans over nothing | 188, 6 | 188, 6 |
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

It needs `pip install "polanon[ner,judge]"`, the spaCy model and llama.cpp's `llama-server`, which
downloads the model, 973 MB, on its first start. Keep `--no-jinja`: with llama.cpp's Jinja
templates, every request for JSON fails on this model. On public test data it never saw, it names
90% of what the default guards leave in the clear, with 1.9 false alarms per 100 texts. On six CPU
cores it takes about 1.3 s a text and under 2 GB of memory. The
[benchmark notes](https://github.com/boromat/polanon/blob/main/benchmarks/README.md#a-judge-of-what-is-left)
tell how it was trained and measured. With `judge_fallback="send_stage1"` the call goes on when the
judge is down, and `result.judge_failed` says that stage 1 went out alone.

Judges are asynchronous, so `anonymize_sync` refuses an anonymizer that has one. `RemoteJudge`
takes any OpenAI-compatible endpoint, and `OllamaJudge` a model in Ollama. Pointed at a server
outside your network, a judge sends the masked text out of it, which makes it a testing aid rather
than a privacy control.

## Names that should stay readable

A language model flags "Facebook" or "Google Ads" as an organisation, which masks the very thing a
question is about. Pass an allowlist and those detections are dropped before tokens are assigned:

```python
from polanon import WELL_KNOWN_NAMES, Allowlist, Anonymizer, default_guards

anonymizer = Anonymizer(default_guards(), allowlist=Allowlist(WELL_KNOWN_NAMES))
```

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
every one of them as written but for its town.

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


anonymizer = Anonymizer([*default_guards(with_ner=False), EmployeeIdGuard()])
anonymizer.anonymize_sync("Wniosek EMP-11111").anonymized  # "Wniosek <EMPLOYEE_ID_1>"
```

The score decides who wins where detections overlap: 1.0 for a value a checksum, a label or an
official format vouches for, 0.85 for a statistical guess; the judge's findings score 0.5. A Polish
name with its surname scores 0.9 and a first name alone 0.8, so a guess of a place wins over it. A
secret is masked whole, with whatever was detected inside it. A quotation mark at an end of a
name, a span of the type `PERSON`, `ORG`, `LOCATION` or `OTHER`, stays in the text, outside the
token, "„<FIRMA_1>”", unless the mark it pairs with is inside the name, as in "Spółdzielnia
„Zorza”"; a span of any other type is masked as your guard returned it. A span outside the text,
a type spelled any other way, or one spelled like a built-in token label (`OSOBA`, `DATA`) raises
`ValueError` naming your guard.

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
