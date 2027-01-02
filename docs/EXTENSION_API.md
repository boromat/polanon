# The extension API

This file holds two things: the contract a **browser extension** calls, up to
[A minimal client](#a-minimal-client), and how to **extend the library in Python** with a detector,
an entity type, a policy, a judge and a mapping store of your own: [Extending polanon in Python](#extending-polanon-in-python).

A web chat in the browser, such as ChatGPT, Claude or Gemini, cannot be pointed at a gateway's
base URL. A browser extension can still keep personal data out of it: it masks what the user
types before the chat sends it, and restores the chat's answer on the user's screen. The two
endpoints below are what such an extension calls, so the full engine does the work, rules, the
spaCy model, the arbiter where the operator turned it on, rather than rules re-written in
JavaScript.

`polanon-gateway` serves them on the user's own machine. A self-hosted server, with its own users,
vault and audit, can serve the same two endpoints; an extension written against this contract then
only changes its base URL. The sections up to *A minimal client* are the contract: version 1.

## How an extension uses it

```
user types a message ──▶ POST /polanon/mask {text, mapping} ──▶ {text, mapping, instructions}
                                                                      │
          the chat gets the masked text; the extension keeps the mapping of the thread
                                                                      │
the chat answers ─────▶ POST /polanon/restore {text, mapping} ──▶ {text}, shown to the user only
```

1. A thread starts with an empty mapping, `{}`.
2. When the user sends a message, the extension posts its text with the thread's mapping to
   `/polanon/mask`, puts the masked text into the chat in place of what was typed, and stores the
   mapping the answer carries in place of the one it sent. Before the first message of a thread it
   adds the `instructions` of the answer, which tell the model what the tokens are.
3. When the chat answers, the extension posts the answer's text with the thread's mapping to
   `/polanon/restore`, and shows the restored text to the user. It never puts restored text back
   into the chat.
4. The next message of the thread is masked with the stored mapping, so a person keeps the token
   they got in the first message.

The server keeps nothing between calls: the mapping lives in the extension, which sends it with
every call.

## Transport

- **Base URL.** `http://127.0.0.1:8787` for `polanon-gateway` on the user's machine (`--host` and
  `--port` change it); a server's own HTTPS address otherwise. The paths below follow it, so the
  gateway's mask endpoint is `http://127.0.0.1:8787/polanon/mask`.
- **Requests.** `POST`, a JSON object in UTF-8, `Content-Type: application/json`. Any other
  method or path is answered with `404 unsupported_endpoint`.
- **Answers.** A JSON object, `Content-Type: application/json`, with status 200, or an error as
  below.
- **Size.** A server limits the size of a request's body; `polanon-gateway` takes up to 10 MB,
  `--max-body-mb` changes that. A larger body is answered with `413 too_large`.
- **Authentication.** `Authorization: Bearer <token>`. `polanon-gateway` takes the token in
  `POLANON_EXTENSION_TOKEN` (`--token` refuses to start without one), or, when it has none, its
  gateway key, `POLANON_GATEWAY_KEY`; with neither it takes calls without a token. A server
  gives each of its users a token of their own.
- **Origins.** A browser sends the extension's origin with its calls:
  `chrome-extension://<id>` in Chrome and the browsers built on Chromium, where the id is the 32
  letters `chrome://extensions` shows in developer mode, and `moz-extension://<uuid>` in Firefox,
  where every installation has a UUID of its own, which `about:debugging` shows as the "Internal
  UUID". A server answers the preflight of an origin it was told to serve, `--cors-origin` for
  the gateway, and names it in every answer; a call that names any other origin is refused with
  `403 origin_not_allowed` before it is read. A call that names no origin is served as any
  other program's, which is why the token matters. Call from the extension's background script
  or service worker: a content script calls with the chat page's own origin, and a server told
  to serve that origin would serve every script of the chat's page.

## POST /polanon/mask

Masks one text, with the mapping of the thread it belongs to.

| Field | Type | |
|---|---|---|
| `text` | string | required: what the user typed |
| `mapping` | object | the thread's mapping, as the last mask of the thread answered it; leave it out, or send `null` or `{}`, for the first message of a thread |

The answer:

| Field | Type | |
|---|---|---|
| `text` | string | the masked text, to send to the chat |
| `mapping` | object | the thread's whole mapping, grown by the values of this text: store it in place of the one sent |
| `instructions` | string or null | a note for the model on what the tokens are, which the extension puts before the first message of a thread; `null` when the server has none (`--instructions none`) |

```json
{"text": "Jan Kowalski, PESEL 50810112354, prosi o fakturę.", "mapping": {}}
```

```json
{
  "text": "<OSOBA_1>, PESEL <PESEL_1>, prosi o fakturę.",
  "mapping": {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": "50810112354"},
  "instructions": "Dane osobowe w tej rozmowie, także w wynikach narzędzi, są zastąpione tokenami…"
}
```

The next message of the same thread:

```json
{
  "text": "Anna Nowak pyta, czy Jan Kowalski dostał fakturę.",
  "mapping": {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": "50810112354"}
}
```

```json
{
  "text": "<OSOBA_2> pyta, czy <OSOBA_1> dostał fakturę.",
  "mapping": {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": "50810112354", "<OSOBA_2>": "Anna Nowak"},
  "instructions": "Dane osobowe w tej rozmowie…"
}
```

- A value the mapping holds keeps its token, also in another letter case or with its spaces
  written otherwise; a new value gets a new token, never one the mapping holds.
- A person named in another grammatical case than the form the mapping keeps may be written with
  the case after a colon, `<OSOBA_1:narzędnik>`: the model reads one person, and restoring
  declines the name back.
- A person's surname written alone takes the person's token with `nazwisko` after the colon, and
  its case after that when it needs one: "Kowalskiemu" after "Jan Kowalski" is
  `<OSOBA_1:nazwisko:celownik>`. The mapping keeps such a surname under that token. So does a
  company's name without its legal form, with `nazwa`: "Zielony Dom" after "Zielony Dom sp. z
  o.o." is `<FIRMA_1:nazwa>`.
- A token the mapping holds, written in the text, stays as it is: the user copied it from the
  chat. Token-shaped text the mapping does not hold, such as `<PESEL_7>`, is the user's own
  placeholder: it stays as it is and joins the mapping standing for itself,
  `"<PESEL_7>": "<PESEL_7>"`. Keep such entries: they stop a later value from getting that token.
- Before it answers, the server searches the masked text once more for every value of the
  mapping. When one is still there it answers `500 leak_prevented`, and no text.
- Mask the messages of one thread one at a time, each with the mapping the previous one
  answered. Two calls made at once from the same mapping can give two values the same new token.

## POST /polanon/restore

Puts the thread's values back into a text, such as the chat's answer.

| Field | Type | |
|---|---|---|
| `text` | string | required: the text with tokens |
| `mapping` | object | the thread's mapping |

The answer:

| Field | Type | |
|---|---|---|
| `text` | string | the text with the values back in it, to show to the user |

```json
{
  "text": "Dzień dobry <OSOBA_1:wołacz>, faktura dla <OSOBA_1:dopełniacz> jest gotowa.",
  "mapping": {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": "50810112354"}
}
```

```json
{"text": "Dzień dobry Janie Kowalski, faktura dla Jana Kowalskiego jest gotowa."}
```

- Every token the mapping holds is replaced by its value. A person's token with a Polish case
  after a colon, which the Polish note asks the model to write, comes back declined into that
  case when the rules can decline the name for sure, and as the mapping holds it otherwise. A
  surname's token gives the surname alone: `<OSOBA_1:nazwisko:celownik>` is "Kowalskiemu" for
  "Jan Kowalski".
- A token the mapping does not hold, one the model made up, and a placeholder standing for itself
  stay as they are written.
- A token cut short, `<OSOBA_1` at the end of an answer that is still streaming, stays as it is:
  restore the whole text again once it has grown. Calls to restore change nothing and may be made
  at once.

## The mapping

A JSON object of tokens and the values they stand for. A key is a token without a case: `<`, a
label in capital letters and `_`, `_`, a number, `>`, such as `<OSOBA_1>`, or
`<OSOBA_482193047556>` from a server that gives stable tokens; or a person's surname written
alone, under the person's token with `:nazwisko` and the surname's case if it has one,
`<OSOBA_1:nazwisko>` or `<OSOBA_1:nazwisko:celownik>`; or a company's name without its legal form,
under the company's token with `:nazwa`, `<FIRMA_1:nazwa>`. A value is the text the token stands for,
never empty. A server refuses any other mapping with `400 invalid_request`. A client need not read
the keys: it keeps them as they came and sends them back.

The mapping undoes the masking, so it is as sensitive as what the user typed. Keep it in the
extension's own storage, `chrome.storage.local` or `browser.storage.local`, one per thread, and
send it back as the server answered it: an entry left out lets its token go to another value. Do
not keep it in `storage.sync`, which the browser copies to its maker's servers, or anywhere the
chat's page can read it, and delete it with the thread. A thread whose mapping is lost cannot be
continued: its tokens would be given to other values. Start a new thread instead.

## Errors

An error is a JSON object with a status other than 200:

```json
{
  "error": {
    "code": "invalid_token",
    "message": "the extension token is missing or wrong: send it as Authorization: Bearer <token>",
    "type": "polanon_gateway_error"
  }
}
```

`code` is the contract; `message` is for people, and never quotes the text, the mapping or a
value; `type` may differ between servers. On any error the extension sends nothing to the chat:
the user's message stays where it was typed.

| Status | `code` | When |
|---|---|---|
| 400 | `invalid_json` | the body is not a JSON object |
| 400 | `invalid_request` | `text` is missing or not a string, the mapping is not one of tokens and non-empty values, or the request has a field the API does not take |
| 401 | `invalid_token` | the token is missing or wrong |
| 403 | `origin_not_allowed` | the call names an origin the server does not serve |
| 403 | `host_not_allowed` | `polanon-gateway` without a token or a key was called by a domain's name, not by an IP address or as `localhost` |
| 404 | `unsupported_endpoint` | another path or method |
| 413 | `too_large` | the body is larger than the server takes |
| 429 | `rate_limited` | a server's own limit, with `Retry-After`; `polanon-gateway` has none |
| 500 | `leak_prevented` | the masked text still held a value of the mapping; no text is answered |
| 500 | `restore_failed` | restoring failed; no text is answered |
| 503 | `masking_failed` | a detector failed; nothing was masked, and the call may be made again |

A client treats a code it does not know by its status.

## Versioning

This is version 1, served at `/polanon/mask` and `/polanon/restore`.

- Within version 1 a server may add fields to its answers, error codes and endpoints, and give
  tokens of a new form, as `<OSOBA_1:nazwisko>` and `<FIRMA_1:nazwa>` came in. A client ignores fields it does not
  know, and keeps and sends back a mapping's keys whatever their form.
- A server refuses a request field it does not know with `400 invalid_request`, so a client
  never takes a field it sent for one that took effect: a field that changes what is masked,
  ignored by an older server, would let a value out. A field added later is optional, and a
  client that sends it to a server that predates it learns so from that error.
- A change that would break a version-1 client, a field removed, a field that means something
  else, a mapping that is no longer an object of strings, comes under new paths,
  `/polanon/v2/mask` and `/polanon/v2/restore`, served next to these for at least one minor
  release, and the changelog says when.

## Serving it from your own server

A self-hosted server serves the same paths, fields, statuses and codes, and the same rules for
the mapping and its tokens. What it adds is its own:

- **Users.** A token for each user, sent as `Authorization: Bearer <token>`, and the extension
  origins it serves.
- **Vault.** A copy of each thread's mapping, kept encrypted, if users are to restore a thread on
  another machine. The extension still sends the mapping with every call, so it works the same
  against a server that keeps nothing.
- **Audit.** Who masked how many values of which type, and when; never a text, a value or a
  mapping, as `polanon-gateway` logs.
- **Limits.** `429 rate_limited` with `Retry-After`. With stable tokens a mask endpoint tells
  whoever calls it the token of any value they guess, so a server limits who may call it and how
  often.

## A minimal client

What an extension's background script or service worker runs:

```js
const BASE = "http://127.0.0.1:8787";      // or the address of a self-hosted server
const TOKEN = "…";                          // from the extension's options, in storage.local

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

// The user sends a message in a thread whose mapping is stored under its id.
const stored = await chrome.storage.local.get(threadId);
const first = stored[threadId] === undefined;
const masked = await polanon("mask", { text: typed, mapping: stored[threadId] ?? {} });
await chrome.storage.local.set({ [threadId]: masked.mapping });
const outgoing =
  first && masked.instructions ? `${masked.instructions}\n\n${masked.text}` : masked.text;
// …put `outgoing` into the chat in place of what the user typed.

// The chat answers.
const shown = await polanon("restore", { text: answerText, mapping: masked.mapping });
// …show shown.text to the user; never put it back into the chat.
```

What the server protects and what stays the extension's part is in the
[threat model](THREAT_MODEL.md#the-extension-api).

## Extending polanon in Python

A detector is a *guard*: a class that finds values in a text. An entity type names what it finds and
labels the tokens. The policy is what an `Anonymizer` does with it all: which types are masked, and
which names stay readable. This script has all three; the tests run it as written here:

```python
import re

from polanon import Anonymizer, Guard, Span, default_guards


class ProjectGuard(Guard):
    """The company's project codes: "PRJ-0417", in any letter case."""

    name = "project"
    entity_types = frozenset({"KOD_PROJEKTU"})  # the type, and the label of its tokens

    def detect(self, text: str, enabled: set[str]) -> list[Span]:
        if "KOD_PROJEKTU" not in enabled:
            return []
        return [
            Span(match.start(), match.end(), "KOD_PROJEKTU", 1.0, self.name)
            for match in re.finditer(r"\bPRJ-\d{4}\b", text, re.IGNORECASE)
        ]


guards = [ProjectGuard(), *default_guards(denylist=["Zakład Wichura"], with_ner=False)]
text = "Jan Kowalski, tel. 600 100 200, prowadzi PRJ-0417, klient Zakład Wichura, od 12.03.2024."

defaults = Anonymizer(guards)  # every built-in type but the two off by default, and the guard's own
result = defaults.anonymize_sync(text)
print(result.anonymized)
print(Anonymizer.restore("Zamykam <KOD_PROJEKTU_1>.", result.mapping))

looser = Anonymizer(guards, enabled=defaults.enabled - {"PHONE"})  # phone numbers stay
print(looser.anonymize_sync(text).anonymized)

stricter = Anonymizer(guards, enabled=defaults.enabled | {"DATE"})  # every date goes
print(stricter.anonymize_sync(text).anonymized)

narrow = Anonymizer(guards, enabled={"KOD_PROJEKTU"})  # project codes and nothing else
print(narrow.anonymize_sync(text).anonymized)
```

It prints:

```text
<OSOBA_1>, tel. <TELEFON_1>, prowadzi <KOD_PROJEKTU_1>, klient <FIRMA_1>, od 12.03.2024.
Zamykam PRJ-0417.
<OSOBA_1>, tel. 600 100 200, prowadzi <KOD_PROJEKTU_1>, klient <FIRMA_1>, od 12.03.2024.
<OSOBA_1>, tel. <TELEFON_1>, prowadzi <KOD_PROJEKTU_1>, klient <FIRMA_1>, od <DATA_1>.
Jan Kowalski, tel. 600 100 200, prowadzi <KOD_PROJEKTU_1>, klient Zakład Wichura, od 12.03.2024.
```

[`examples/own_guard_offline.py`](../examples/own_guard_offline.py) is a whole script to copy and
change. Its guard takes a number only when the check digit is right, and its type goes through a text,
a CSV file, a tool's result and the answer. `python examples/own_guard_offline.py` prints:

```text
A text:
  <OSOBA_1> zgłasza awarię drukarki <NR_INWENTARZOWY_1>. Wzór numeru: INW-000000-7.
A CSV file, with the same tokens:
  osoba;sprzet
  <OSOBA_1>;<NR_INWENTARZOWY_1>
  <OSOBA_2>;<NR_INWENTARZOWY_2>
A tool's result:
  {'sprzet': '<NR_INWENTARZOWY_1>', 'opiekun': '<OSOBA_2>', 'naprawy': 2}
What the reader gets:
  Sprzęt INW-204417-8 był naprawiany 2 razy. Proszę pytać Annę Nowak.
With the type switched off:
  <OSOBA_1> zgłasza awarię drukarki INW-204417-8. Wzór numeru: INW-000000-7.
```

### A guard

- Subclass `Guard`, give it a `name`, which error messages quote, and write `detect(text, enabled)`.
  It returns a list of `Span(start, end, entity_type, score, source)`, `[]` for none.
- Count `start` and `end` in the text `detect` is given, `end` exclusive. It may differ from what the
  caller wrote: an invisible character or an escape is read as a person would read it, and the spans
  are carried back to the original.
- Return only types in `enabled`. Keep no state between calls, since threads share a guard, call no
  network and log no text.
- `score` decides between overlapping spans of two types: 1.0 for a checksum, a label or an official
  format, 0.85 for a statistical guess. **On a tie the guard earlier in the list wins,** so put yours
  first: a built-in rule that reads the same characters otherwise keeps its own type.
- A value found once is masked wherever the text repeats it, so `detect` need not find every place.

### An entity type

- Declare it in the guard's `entity_types`. It is then on by default, and `enabled=` takes it.
- Its name is the label of its tokens, `<KOD_PROJEKTU_1>`: capital letters `A` to `Z` and
  underscores. A label a built-in type has, such as `OSOBA`, is refused.
- To find more values of a built-in type, return that type and declare nothing.
- Restoring, streams, turns, reports, `leaked_tokens` and stable tokens take it as they take the
  built-in ones. `polanon` and `polanon-gateway` on the command line load the built-in guards only;
  in Python, `polanon.gateway.app.Gateway(anonymizer, GatewayConfig(upstream=...))` is an ASGI
  application that masks with the anonymizer you give it.

### A policy

| To | Pass |
|---|---|
| mask more or fewer types | `Anonymizer(guards, enabled=...)`, starting from `DEFAULT_ENABLED` or from `anonymizer.enabled`, which holds your own types too |
| read the types from a settings field | `polanon.policy.enabled_entities("pesel, OSOBA; GPS")`; it knows the built-in types only and drops any other name, with a warning in the log |
| always mask a term | `default_guards(denylist=["Zakład Wichura"])` |
| leave public names readable | `Anonymizer(guards, allowlist=["Zorza"])`, or an `Allowlist` made once and shared; [`WELL_KNOWN_NAMES`](../README.md#names-that-should-stay-readable) is a ready list |
| choose what courts and offices become | `Anonymizer(guards, institutions="readable_with_town")` |
| mask every name the language model finds | `default_guards(mode="paranoid")` |
| refuse when the judge is down | `Anonymizer(guards, judge=..., judge_fallback="block")` |

### A judge

A judge reads the text once the guards have masked it, and names what still tells who it is about.
Subclass `Judge`, give it a `name` and write `review`:

```python
import asyncio

from polanon import Anonymizer, Judge, JudgeFinding, default_guards


class RoleJudge(Judge):
    """Flags a role only one person holds. One that asks a model does so in `review` too."""

    name = "role"
    roles = ("jedyny notariusz w gminie",)

    async def review(self, masked_text: str) -> list[JudgeFinding]:
        found = [role for role in self.roles if role in masked_text]
        return [JudgeFinding(role, "OTHER", "one person holds it") for role in found]


judged = Anonymizer(default_guards(with_ner=False), judge=RoleJudge(), judge_fallback="block")
result = asyncio.run(judged.anonymize("Akt sporządził Jan Kowalski, jedyny notariusz w gminie."))
print(result.anonymized)
print(result.judge_hits)
```

It prints:

```text
Akt sporządził <OSOBA_1>, <INNE_1>.
1
```

- `review` gets the masked text, never an original the guards found, and returns a list of
  `JudgeFinding(text, entity_type, reason)`. A `text` that does not stand in the masked text word
  for word is dropped. The type is `PERSON`, `ORG`, `LOCATION` or `OTHER`.
- It is asynchronous, so only `await anonymizer.anonymize(text)` takes a judge: `anonymize_sync`, a
  turn, files and a search index refuse one.
- Raise `JudgeError` when it cannot answer. With `judge_fallback="block"` the caller gets the error;
  with `"send_stage1"`, the default, the text goes on as the guards masked it and
  `result.judge_failed` is true.
- `OllamaJudge` and `RemoteJudge`, in `polanon.judge`, are ready ones, and `MockJudge` is for tests.

### A mapping store

`index_chunks`, `mask_query` and `stored_mapping` keep what stable tokens stand for in a
`MappingStore`: any object with `get` and `add`, no base class needed. This one is a table in SQLite:

```python
import os
import sqlite3
from collections.abc import Collection, Mapping

from polanon import Anonymizer, Pseudonyms, StoredValue, default_guards, stored_mapping


class SqliteStore:
    """What the tokens stand for, in a table. Encrypt `value` before it is written in production."""

    def __init__(self, path: str) -> None:
        self.db = sqlite3.connect(path)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS tokens (token TEXT PRIMARY KEY, value TEXT, fingerprint TEXT)"
        )

    def get(self, tokens: Collection[str]) -> dict[str, StoredValue]:
        held = {}
        for token in tokens:
            query = "SELECT value, fingerprint FROM tokens WHERE token = ?"
            row = self.db.execute(query, (token,)).fetchone()
            if row is not None:
                held[token] = StoredValue(value=row[0], fingerprint=row[1])
        return held

    def add(self, entries: Mapping[str, StoredValue]) -> dict[str, StoredValue]:
        taken = []
        with self.db:  # one transaction; the primary key lets a token be claimed once
            for token, entry in entries.items():
                row = (token, entry.value, entry.fingerprint)
                added = self.db.execute("INSERT OR IGNORE INTO tokens VALUES (?, ?, ?)", row)
                if added.rowcount == 0:
                    taken.append(token)
        return self.get(taken)


store = SqliteStore(":memory:")
indexer = Anonymizer(default_guards(with_ner=False), pseudonyms=Pseudonyms(os.urandom(32)))
(passage,) = indexer.index_chunks(["Umowę podpisał Jan Kowalski."], store).texts
question = indexer.mask_query("Co podpisał Jan Kowalski?", store)
print("Kowalski" in passage, "Kowalski" in question.anonymized)
print(Anonymizer.restore(passage, stored_mapping(store, passage)))
```

It prints:

```text
False False
Umowę podpisał Jan Kowalski.
```

- `get(tokens)` returns a `StoredValue` for each token it has, and leaves the others out.
- `add(entries)` stores the tokens it does not have yet and returns what it holds for the others. It
  has to be atomic for each token, or two processes could claim one token for two values.
- `StoredValue.value` is the personal data: encrypt it, and keep the store apart from the index.
  `StoredValue.fingerprint` names nothing without the key.
- An error of the store comes out as `MaskingUnavailableError`, without the error's own words.
- Several processes also share the record of collisions: `Pseudonyms(key, collisions=...)` takes any
  mutable mapping, such as one over a second table.

### Names and types to rely on

- What `polanon.__all__` lists is the public API; `dir(polanon)` shows the same names, and
  [llms.txt](../llms.txt) has a line on each. It comes with the modules the README imports from:
  `polanon.docs`, `polanon.judge`, `polanon.keyfile`, `polanon.policy`, `polanon.report`,
  `polanon.gateway.app` and `polanon.integrations.haystack`. Import from those.
- An argument that is only read is typed by what is read: a `mapping` is a
  `collections.abc.Mapping[str, str]` in every call but the Haystack components', and none modifies
  it. What comes back, `result.mapping`, is a `dict` of your own.
- One thing has one name: `text` is what a call reads, `mapping` the conversation's tokens and
  values, `default` a function for objects that are not JSON, in `mask_data` and `leaked_tokens`
  alike. `sweep` says `restored_text`, since it wants the answer once it is restored. A method of
  `Anonymizer` and the function of the same name take the same arguments, and the Haystack maskers
  take the settings of `Anonymizer` and `default_guards` by the same names. The tests hold them to it.
- For annotations: `Mode`, `Institutions`, `UnknownBlocks` and `JudgeFallback` are the values of
  `mode=`, `institutions=`, `unknown_blocks=` and `judge_fallback=`; `TextFormat`, in `polanon.docs`, that of `text_format=`;
  `MappingStore` is the protocol a store of your own follows, `Guard` and `Judge` the classes to
  subclass. The package has a `py.typed`, so mypy and pyright read these types.
- `Anonymizer()` has the guards of `default_guards()`. A guard of your own needs the list:
  `Anonymizer([ProjectGuard(), *default_guards()])`.
- The tests compare the signatures of these modules, and of the Haystack components, with those of
  0.5.2, so a call written for it is taken still.

### What a mistake raises

| Mistake | Error |
|---|---|
| a type in `enabled` that no guard has | `ValueError` when the `Anonymizer` is built, with the type probably meant |
| a type spelled otherwise, or like a built-in label | `ValueError` naming the guard |
| a span outside the text | `ValueError` naming the guard, on the text that shows it |
| `detect` without a `return` | `TypeError` naming the guard |
| an error inside `detect` | the same error, with a note naming the guard |
| `detect` that is `async`, or returns tuples in place of `Span` | `TypeError` naming the guard |
| `entity_types = "KOD"`, a string in place of `frozenset({"KOD"})` | `TypeError` naming the guard, when the `Anonymizer` is built |
| a class or one guard in place of a list of guards | `TypeError` when the `Anonymizer` is built |
| a judge's class in place of a judge | `TypeError` when the `Anonymizer` is built |
| `review` that returns something else than findings | `TypeError` naming the judge, whatever `judge_fallback` says |
| `review` written as a plain `def` | the judge counts as failed: `JudgeError` with `"block"`, else a warning in the log; both say to write `async def` |
| a dict or a class in place of a mapping store | `TypeError` from `index_chunks`, `mask_query` and `stored_mapping` |
| a whole result in place of `result.mapping` | `TypeError` that says so, from every call that takes a mapping |
| a mapping the wrong way round, `{"Jan Kowalski": "<OSOBA_1>"}`, or with tokens without their brackets | a `UserWarning`, on the line that passed it: it restores nothing |
| an Anonymizer with a judge in a call that cannot wait for one: `anonymize_sync`, a turn, files, a search index | one error that is both a `RuntimeError` and a `ValueError` |
| a single string in place of a list: `enabled`, `denylist`, `known`, an `Allowlist` | one error that is both a `TypeError` and a `ValueError` |
| a span whose `start`, `end`, `score` or `entity_type` is of a wrong type | `TypeError` naming the guard and the field |
| None, a text or a function for a switch: `with_ner`, `arbiter`, `ml_filter`, `plain_input`, `lookup`, `as_held`, `originals` | `TypeError` naming the switch: None counted as off, and the text "false" as on |
| an object that is not JSON-like in `mask_data` or `leaked_tokens` | `TypeError`, unless `default=` turns it into one |
| a type no guard has, or an unknown `institutions`, in `sweep` | `ValueError`: nothing would be looked for, and the answer would look clean |
| the label `"OSOBA"` in place of the type `"PERSON"` in `Pseudonyms.token` | `ValueError` naming the type |
| a mapping store in place of its record in `Pseudonyms(collisions=...)` | `TypeError` that says to pass `store.collisions` |
| None in place of a judge's `base_url`, `api_key` or `model`, a `timeout` given as text, a `client` that is none | `TypeError` when the judge is built |
| an empty `api_key` or `model`, a `base_url` without `http://`, a `timeout` that is not above zero | `ValueError` when the judge is built: it would fail every time, and the default lets the text go on |
| a wrong setting of a Haystack component: `with_ner=None`, a key as text, a dict in place of a store | `TypeError` when the component is built |
| `fastpdn_dir` without `arbiter=True`, or a type no guard has in `enabled`, in a Haystack masker | `ValueError` when the component is built |
| `cache_texts` that is no number, a `spacy_model` that is no name, given to a guard of a model | `TypeError` when the guard is built |
| an empty text for `out_dir` of `mask_files` | `ValueError`: it was the current directory |
| a negative number in `token_for`, or a type that cannot label a token there or in `Pseudonyms.token` | `ValueError`: nothing would read that token back |
| the gateway's word for a turn, `unknown_blocks="pass"`, or a turn's for the gateway, `GatewayConfig(unsupported="keep")` | `ValueError` with the word used there |
| any other argument of a wrong type | `TypeError` naming the argument; none quotes a value |

`anonymize` and `anonymize_sync` let an error of your guard through as it is. A turn, `mask_file`,
`mask_chunks` and `index_chunks` raise `MaskingUnavailableError` in its place: send nothing then. Its
message names the guard, the type of the error and the line that raised it, and quotes nothing of
the text: "masking the text failed with KeyError (guards.py:12) in guard 'project', ...".

Where the call was given several things, a note on the error, which a traceback shows under it, says
which one it was: "in file 2 of the 3 to mask", "in message 4 of the 12 given". Files are named after
people, so these messages leave a document's name out; `error.filename` has it, on
`UnsupportedFileError` and on `MaskingUnavailableError`. The `OSError` of a file that cannot be
opened is Python's own, and names it. Test a guard with `anonymize_sync` and
invented text.

[`examples/refusal_offline.py`](../examples/refusal_offline.py) has a guard that reads a database, and
shows the call refused when the database is down.
