# Threat model

What polanon protects against, and what it does not. Read it before relying on the library for
anything that matters. It is engineering documentation, not legal advice.

## What the library is for

An application wants a cloud language model to work on text that holds personal data. polanon
replaces that data with tokens such as `<OSOBA_1>` inside the application's own process, so only
tokens reach the provider, and puts the originals back into the answer, also while it streams.

## Trust boundaries

| Zone | Holds | Trusted? |
|---|---|---|
| Your process | the original text, the mapping, restored answers | yes |
| The mapping, wherever you keep it | token to original value | yes, and as sensitive as the documents |
| A file from `restore_file` | the originals, back in the document | yes, and as sensitive as the original document |
| The table of neutral file names | the name each original had, often a person's | yes, and as sensitive as the mapping |
| A replacement report from `polanon.report` | every token with the original it replaced | yes, and as sensitive as the mapping |
| A key file from `polanon.keyfile` | the mapping, encrypted under a password | as safe as its password: whoever has the file can guess passwords offline |
| The LLM provider | masked text only | **no**, this is the boundary the library exists for |
| A stage-2 judge on your own machine: polanon's own in llama.cpp, or a model in Ollama | masked text, on your own machine | yes |
| A judge on someone else's server, through `RemoteJudge` | masked text, sent to their API | **no**, a testing aid only |
| The key of `Pseudonyms` | what turns a guessed value into its stable token | yes, and as sensitive as the mapping |
| A search index with stable tokens | masked passages and their embeddings | **no** more than the provider: it is masked text |
| `polanon-gateway` | the calls of the tools that use it, in the clear, and their keys | yes: it runs on the operator's machine, and the operator answers for it |
| A browser extension's storage | the mapping of each chat thread it masks, and its token for the gateway | yes, and as sensitive as the mapping: it is where the mapping lives |
| A web chat: its servers and its page | the masked messages; the page also holds what is typed into it and what an extension writes into it | **no**, as the provider |

## What is protected

- **Deterministic identifiers.** PESEL, NIP, REGON, ID card numbers, IBAN and payment cards are
  matched by pattern and confirmed by checksum, so detection is near-certain and false positives are
  rare. KRS numbers and passports are recognised next to their label, and so are the numbers of
  contracts, customers, foreign documents and social insurance.
- **Contact details and devices.** E-mail addresses, also with "[at]" written out, phone numbers,
  street addresses and postcodes, links to a person's profile (LinkedIn, GitHub and GitHub Pages,
  GitLab, social media) up to the handle, IPv4 and IPv6, MAC addresses, VINs, vehicle registrations
  after their label, birth dates after theirs, in Polish or English.
- **Credentials.** API keys, JWTs, private key blocks and `password=` style assignments, masked whole
  with whatever was found inside them, so pasted logs and configuration files do not leak secrets.
- **People and companies by rule.** Polish first names in all seven cases, in any letter case and
  without Polish letters, with the surname that agrees with them; companies by their legal form
  (`Sp. z o.o.`, `S.A.`, `Ltd`, `GmbH`); names on foreign documents after a form of address, a label
  or a closing formula; and whatever you put on a denylist.
- **Every later occurrence of a masked value.** Pass the mapping from the latest result to the next
  call and a value keeps its token wherever it appears again: in capitals, across a line break or a run of
  spaces, with a no-break space, an invisible character or a decomposed accent in it, after or with
  an escape written out (`\n` before it, `\u015b` for "ś"), with Cyrillic
  or Greek letters that look Latin in place of Latin ones, and with an identifier's groups written
  apart or together. The surname of a masked person and the handle of a
  masked profile link count as masked values of their own, so "Kowalski" after "Jan Kowalski" and
  "jkowalski" after "github.com/jkowalski" are masked too. `mask_known_values` does the same for
  text masked earlier, such as conversation history sent again.
- **Your own placeholders.** A token such as `<PESEL_1>` already in your text is never handed to real
  data.
- **The answer.** `StreamRestorer` never splits a token across chunks, and `sweep` reports tokens the
  model invented and personal data it introduced.
- **The library's own output.** Errors and log lines name types, counts, lengths and guards, not
  values; a judge that fails says how, without quoting what it was sent or the key it used. The
  error behind a `MaskingUnavailableError`, which a guard or a database driver may have raised with
  the value in it, is named by its type and line and not chained, so `logger.exception` does not
  print it. The `repr` of a result, of masked passages, of a stored value and of a report leaves
  the originals and the mapping out. A file is called in the log by its kind, "a .pdf file": its
  name is in the error the caller gets, `UnsupportedFileError.filename`, and in a `KeyFileError`.

## What is not protected

- **An identifier that fails its checksum, with no label beside it.** A PESEL, NIP, IBAN or ID card
  number with a wrong check digit, a mistyped one or one an OCR pass misread, is masked right after
  its label, "PESEL: ", or under it in JSON, code or a table, and goes out as written anywhere else. The checksum is what keeps random
  digits from being masked, and the price is this. A REGON is masked
  so right after its label alone.
- **A number whose label is missing or unknown.** The numbers of contracts, policies, customers,
  patients, claims and most documents have no checksum and no shape of their own, so only the words
  right before them tell: "umowa nr NL/2025/0417" is masked, and the same number in "wracam do
  NL/2025/0417" only where the text or the mapping has it with its label. Read are Polish, English
  and German labels, and for the personal and company numbers of a dozen more European countries and
  Canada the names those numbers have there, "Codice fiscale", "BSN", "personnummer". A number of fewer than four digits, or of four digits alone, "umowa nr 1204",
  goes out, and so do the numbers of invoices and orders, on purpose. Under a key in JSON or a column
  of a table it is masked where the key says that it is a customer's or a contract's,
  `"nr_klienta": "88120034"`, `nr_umowy`, `"customer_id": 88120034`, `contract_number`, and under
  the `id` of an object that is a customer, a patient, a subscriber, a student or an employee,
  `"customer": {"id": 88120034}`, `"klienci": [{"id": 88120034}]`. A number a database gave its own
  row looks the same there, so from five digits on it is masked too, and an agent's tool gets it back
  as a text. Under any other `id`, of an order, of `"client"`, `"user"`, `"member"` or `"account"`, of
  an object inside the customer's, or beside `"type": "customer"`, and under `client_id`, `member_id`,
  `user_id`, `account_id` and `policy_id`, which name an application, an account of a chat or a rule
  of access as often, it goes out. So does the `id` of a customer in YAML and XML,
  `<customer id="88120034">`, or one level deeper, `"customer": {"data": {"id": 88120034}}`, their
  `"number"`, one of fewer than five digits alone, a UUID and a mixed value like `cus_Nffr...`: add
  those to a denylist or write a guard. Without "nr" a number is read by its shape. After "klient",
  "pacjent" or "abonent" in the singular it is one with a dash, "88140-227", with letters,
  "PC-20933", or of seven to nine digits; after "polisa" and in brackets after "umowa" one of parts,
  "TZ/0044918/B". Under `klient`, `polisa` and `umowa` as a key or a heading it needs letters or a
  sign and five digits, or seven digits. "klient 88140", "polisa 12000" and `"klient": 88140` go out,
  as a count, an amount and a row look the same. On a line of a form or of YAML, "klient: 77310-452",
  "Osoba kontaktowa: 88140-519", "customer: CU-440918", the shape is the same, and "Nr karty: 771034"
  takes five to eleven digits. An invoice's number there, "klient: FV/2026/12/0044", is masked too.
- **A name no list knows under a field called `name`.** "Sędzimir Ogórkowicz" is masked under
  `nazwisko`, and as two or three capitalised words under `osoba`, `pracownik`, `klient`, `pacjent`,
  `uczeń`, `person`, `customer`, `employee` and the like, and under the `name` of an object that is a
  customer or an employee, `"customer": {"name": ...}`. Under any other `name` or `Name` it goes out,
  since tools, files, tasks and products are called so, and so does one word under `osoba`. All of
  these are read in JSON, code, columns and tags. On a line of a form or of YAML without quotes the
  rules mask a name after "Pracownik:", "Klient:", "Pacjent:" and "Uczeń:". After "Osoba:", "Osoba
  kontaktowa:", "customer:", "person:", "employee:" and the like they mask one that shows it is a
  name, by a listed first name, a surname's ending, "-ski" or "-wicz", or an old Slavic first name,
  "Ludomiła Pędziwiatr". "Osoba: Zbylut Strzępek" and "customer: Thorvald Quisenberry" go out, as
  "Osoba: Starsza Samotna" and "customer: High Priority" look the same, and take the spaCy model,
  which finds most, or a denylist. So does a name on the line below its label. The other side of it: a firm or a
  remark under these fields, `"klient": "Agrożubr Maszyny"`, may be masked as a person, and a name with a word on the lists that tell remarks from names, "Corwin Price", may not be.
- **A password that looks like a word, where the sentence does not say so.** "Hasło do konta brzmi:
  zimowysen" is masked, since the sentence names what the password opens and ends with it. The same
  word goes out after "to" or "is" without a colon, in the middle of a sentence, or as several words
  without quotes, where it cannot be told from "hasło do poczty to podstawa".
- **A field that markup or SQL names in a way of its own.** The name of an element, its `name`, `id`
  and the like, a label, a heading and a column are read. A `class`, an attribute without quotes, an
  `id` on a heading, `<nazwisko> Żółw` with a space and no closing tag, `SELECT UPPER('Żółw') AS
  nazwisko`, `SELECT 'Żółw' nazwisko` without "AS" and a lone surname in an `INSERT` whose columns
  the text does not give are not. A byte of a link is read once as well, not from `%2540`, and
  neither `=40` of an e-mail's source nor a "+" for a space, `tel=601+234+567`, is read. An entity
  is read with its semicolon and written once: `&#347`
  and `&amp;#347;` hide the letter they stand for.
- **What `Anonymizer` passes on from your own guard.** `anonymize` and `anonymize_sync` let the error
  of a custom guard through as it is, with whatever it quotes; `MaskedTurn`, `mask_file` and the
  index refuse with an error of their own.
- **What the memory of the process holds.** With spaCy, the model's guard and the rules remember what
  they found in the last 20,000 texts, places in the text and types, each text under an HMAC-SHA256 with a key drawn when the process starts, so a digest alone
  names no text. This stays by design after the call, as a chat's history comes back with every
  call: `cache_texts=0`, or the gateway's `--forget-texts`, turns it off. The rules alone remember
  nothing in the library, and in the gateway, `--rules-only`, as much. Whoever reads the memory
  of the process finds the key beside the digests and can test guesses. A call being
  masked is there as written. spaCy forgets the words of a text once it is read, or once every thread
  reading beside it is done; before spaCy 3.8 it keeps every word, as written, until the process
  ends. The arbiter's tokenizer keeps none, where the `tokenizers` package lets its cache be turned
  off. Freed memory is not overwritten, so a dump may hold pieces of it for a while.
- **How long masking takes.** A text read before is masked some fifteen times faster. In a
  service of your own whose users share one `Anonymizer`, the time tells one user whether another
  sent a text they can guess word for word. Pass `default_guards(cache_texts=0)` there. The gateway
  keeps its clients apart itself, as far as "The gateway" below says.
- **Names and places are found partly by rule, partly statistically.** A surname on its own in
  lowercase ("napisz do kowalskiego") or in a text where the full name never appears, a rare or
  foreign first name and every place but the town after a Polish postcode or in a form field
  depend on the spaCy model, which leans on capital letters: it misses what people type in
  lowercase, and a town in capitals it does not know. A miss
  is a detection gap, not a bypass, but the value still reaches the provider. The stage-2 judge
  exists to narrow this gap, not to close it, and so does the arbiter (`arbiter=True`), which
  reads Polish lines with FastPDN too and finds many of the names the spaCy model misses. It is made
  to mask no fewer people and places than the spaCy guard, which was measured and not proved. It
  may drop a company that guard masks, and it misses names too. In 0.4.5 it could leave a person or a place in the clear that the spaCy
  guard masks: use 0.4.6 or later with `arbiter=True`.
- **A one-word name later written in lowercase.** A capitalised one-word name is not matched in all
  lowercase, because many Polish surnames are also ordinary words (Zima, Kot, Wilk): "kowalska
  dzwoniła" after "Pani Kowalska" goes out unless a detector recognises it on its own. Once one
  does, that spelling has a token of its own.
- **A handle or a personal domain on its own.** A login is recognised inside a link to a profile
  on a known site, and from there wherever it stands. A login with no such link anywhere in the
  text ("mój GitHub to jkowalski") and a personal domain ("jankowalski.dev") are ordinary words to
  the rules: put them on the denylist, or report them from a guard of your own, when you know them.
- **A short number inside a longer one.** A PIN or another number under six digits is not masked
  inside a date, an amount or a longer number ("15.04.2025" when the PIN is 2025), so the model does
  not learn which numbers look like it. Where it stands alone it is masked.
- **Foreign documents are read by their labels and formats.** Tax and company numbers, accounts,
  phones, addresses and postcodes are found where a document prints them next to a label or in an
  official shape. The town and the street beside a postcode are found for Germany, Britain and the
  United States, and the town after a postcode for the rest of Europe; a house with a name but no
  number, "Rose Cottage, Mill Lane", is not. A name in running English or German prose, a city and any format the rules have
  never seen depend on the Polish language model, which reads those languages poorly. On a plainly
  English line, such as the system prompt of an agent, it took ordinary words for names, so there
  only a capitalised name in mid-sentence is kept: one that opens an English sentence is left to
  the rules, which find a Polish first name, and nothing else of it. On a line too short to show
  a language, a name in lowercase is kept only with a Polish first name in it, and a name with a
  "_" only then too. A place or a company of one word typed in lowercase is not masked on any
  line, "jadę do gdyni" or "pracuję w orlenie": in lowercase the model mostly found English words
  of manuals and code. A person in lowercase still is. A word in inline code and a span that
  opens with an English small word are dropped too. `mode="paranoid"` turns all of this off and
  masks every span the model finds with a letter in it: on the calls of an AI agent in
  `benchmarks/`, only what no guard finds leaks, 1 of 284 marked occurrences against 2, and more
  than half of the token uses hide an ordinary word, against 2%. Nothing finds a name written in
  Cyrillic.
- **Identification by context.** "The finance director of the only steelworks in Stalowa Wola" names
  a person without naming them. The judge is asked to catch exactly this; a small local model will
  not catch all of it.
- **Polish inflection of tokens.** A model may write `<OSOBA_1>a`. Restoration matches tokens
  exactly, so the suffix survives and the sentence reads oddly. It does not leak anything.
- **The mapping.** It is the key that undoes the masking. The library keeps it in memory and hands it
  to you; `polanon.keyfile` saves it to a file encrypted under a password when asked, and that file
  is as safe as the password. Where the mapping is kept, when it expires and keeping it out of logs
  is your application's job, and so is a replacement report made from it, which holds the originals
  in the clear.
- **What you send yourself.** The library masks the text you pass it. A system prompt, a file name,
  tool arguments or metadata built from unmasked data are outside it. Before a call,
  `mask_known_values(payload, mapping) == payload` confirms that no value the mapping holds is left
  where the library would mask it.
- **What a masked Office file still keeps.** `polanon.docs.mask_file` goes by a list of what may
  pass, and masks, leaves out or refuses the rest: see
  [Masked copies of Office files](#masked-copies-of-office-files), which also names what stays. A
  scan is masked as well as OCR reads it: a PESEL it misreads fails its checksum and goes out as
  read, unless its label stands right before it. A copy nobody can restore is another function: see
  [Blacked-out copies](#blacked-out-copies).
- **A PESEL that lost its zero, with no label beside it.** Excel drops the zeros in front of a PESEL it
  reads as a number. After the word "PESEL" or under it in a table such a number is masked. Without
  the word ten digits are masked only when they give a birth in 2000-2009, are no NIP and do not
  follow a word for another number, "nr zamówienia", or a sign such as "=" or "/": after those the
  PESEL goes out. About one ten-digit number in 350 that is no PESEL is masked as one, and so it is
  among the numbers of a tool's result, where `{"osoba": 2270803624}` is masked whatever its key
  says; it comes back as a string, with its zero. Eight or nine digits need a key that says "pesel".
- **A value the layout of a PDF takes apart in other ways.** Two columns, words broken at the end of a
  line and digits set apart are put together. Three columns, and a word broken at the end of a page,
  are not, on purpose: three columns of prose look like a table of three, whose rows are read across,
  and read down it would part a first name from the surname beside it and a number from its label.
  Between two pages stand their footers and headers. The rest of a surname goes out there unless the
  document has the whole name elsewhere.
- **An allowlist that is too generous.** A name on the allowlist reaches the provider whenever a
  model or the judge takes it for a name. The list cannot release an identifier, an e-mail address,
  a denylisted word or a value that already has a token; a client's name added to it is sent.
- **The names of courts and offices.** They go out as written, departments included, and a
  department of a small court or an office of a few clerks narrows down who handled a case. The
  town in such a name stays masked unless `institutions="readable_with_town"`, since a court
  sits where its parties live; `institutions="masked"` masks the names as any organisation, where the
  language model or a guard of yours finds one: **with the rules alone it hides neither the names nor
  their towns**, not even a town masked in an address beside them. With the town readable, a place the text or the conversation masks elsewhere stays masked in such a
  name in whichever case either writes it, as far as the rules decline Polish towns: a town named
  only in such names goes out, and so does one known by fewer words than the name writes
  ("Gorzów" for "Gorzowie Wielkopolskim") or written in a form the rules do not give, such as the
  genitive "Tychów".
- **A country named often, and what is the same on every machine.** Poland, its neighbours and some
  twenty other countries go out as written where the language model reads a place or an organisation:
  "W Niemczech obowiązuje inna stawka" is about a law. So do the masks of a subnet, 127.0.0.1,
  0.0.0.0, the addresses of the three networks set aside for manuals (192.0.2.0/24, 198.51.100.0/24
  and 203.0.113.0/24), a number of nine digits or more that are all zeros, and four numbers after
  "wersja", "version" or "semver". Next to other facts a country still narrows down who somebody is; put it on the denylist, or
  use the guard's `mode="paranoid"`, where that matters.
- **The provider's side.** Masked text and its context are still processed and probably logged by
  the provider, and message sizes and timing are visible to it.
- **The law.** Masking is pseudonymisation, not anonymisation in the GDPR sense: whoever holds the
  mapping holds personal data. So does whoever holds stable tokens and the key that made them.

## Stable pseudonyms for search indexes

With `Anonymizer(pseudonyms=Pseudonyms(key))` a token is no longer numbered per conversation: it is
computed from the value with HMAC-SHA256 under a key, so the same person has the same token in
every document of an index, in every question and in every conversation that uses the key. That
is what lets a masked question find the masked passages, and it changes the risks.

- **Linking.** Whoever reads masked text can tell which passages, questions and conversations are
  about the same person, without knowing who it is. The provider sees it across every call, and so
  does anyone with the index. Tokens numbered per conversation hid that between conversations.
  Use stable tokens only where the linking is the purpose, as for an index, and leave ordinary
  chats numbered per conversation. Give each company its own key, and an index that must not be
  linked to another its own `scope=`: the same value then gets unrelated tokens.
- **Frequency.** The most frequent token of a sales index is probably the biggest client, and a
  token that turns up with a known date, amount or place can be matched to a person by someone who
  knows those. Masking hides names, not the shape of the data around them.
- **The key.** With the key, anyone holding the index can compute the token of a guess and look
  for it. Identifiers fall first: all PESEL numbers of people born from 1900 to 2025 are about
  4.6×10⁸ guesses, which one CPU core computes in a quarter of an hour and a graphics card in well
  under a second. Common first names with common surnames follow. A leaked key is close to a leaked
  mapping for everything that can be enumerated: keep it in a secret manager or a KMS, apart from
  the index and the mapping store, out of the code and the logs. The library never writes it to a
  message, a representation or a pickle. It cannot tell a random key from another one: a key of
  few different bytes or a word repeated gets a warning, and is used, since refusing it would close
  the index built with it. A long sentence passes without a word and can still be guessed.
- **Why not a plain hash.** A hash with no key is the same computation without the secret: anyone
  holding the index can hash every PESEL, phone number or name from a list and read the tokens
  back. HMAC needs the key for each guess. A slow password hash on top of the key would delay
  enumeration after a leak, but every question and every passage computes hundreds of tokens, and
  the key is the protection that has to hold anyway.
- **A masking service is an oracle.** Whatever masks chosen text with the key confirms guesses:
  type a candidate PESEL into a question, read its token in the masked preview, look for it in the
  index. Restrict who can call it, rate-limit it and log it, as one would for the key itself.
- **Erasure.** Deleting a person's entry from the mapping store does not unlink them. The token is
  still in the index, and the key turns a guessed value back into it. To erase a person, delete or
  mask again every passage that holds `pseudonyms.token(value, type)`, and the surname's token
  where nobody else with that surname is indexed; retention that only deletes the mapping leaves
  the index linkable.
- **A new key.** Changing the key, the scope or the number of digits changes every token, so an
  index built before no longer matches the questions: build it again from the sources, or map the
  tokens one to one through the store. `pseudonyms.settings`, stored with the index, tells the
  two apart, and `key_id` names a key without revealing it.
- **Collisions.** Two values of one type can share a twelve-digit token, with a chance of about 1
  in 20,000 at 10,000 values and 1 in 200 at 100,000. Where they meet, in the store or in one text,
  the second gets four digits more and the collision is recorded; a question that collides with an
  indexed value finds nothing instead of the other person's passages. Two processes that index the
  two values at once are kept apart by the store's unique key on the token. Where they never meet,
  in texts masked apart with no store, two people share a token and nothing notices. With fewer
  digits that is common: `digits=6` gives 39% at 1,000 values, `digits=8` 0.5%.
- **What the index holds.** The masked passages and their embeddings: an embedding can be inverted
  into an approximation of its text, so treat it as the masked text itself. A value no detector
  found is in both in the clear, as it would be in a prompt. The mapping store holds the originals
  and must be encrypted and kept apart from the index; a mapping copied into a passage's metadata
  is stored and searched with it.
- **Passages cut through a value.** A splitter that counts characters leaves "440514" at the end of
  one passage and "01359" at the start of the next, and no rule knows either. Passages that share 16
  characters or more, or that were cut to one length, are read together, so both pieces get the
  token of the PESEL. Two passages of different lengths with less in common are not, and neither
  are the pieces of a name or an address that the document does not hold whole elsewhere, since
  rows of a table have one length too: cut at sentences or paragraphs, or mask the whole document
  first.
- **Names the store already holds.** The store keeps the surname of every indexed person whose
  first name the rules know, and a question or a passage is looked up in it for every run of up to
  four words that could be a name. That masks a surname written alone, which no rule would, and it
  never releases one: the allowlist does not apply to a value the store holds. One surname is one
  token, so two people who share it are linked by it, as they are by the surname itself. A word
  that names no stored value, and a lone word in lowercase, are not masked this way.

## Haystack pipelines

The components in `polanon.integrations.haystack` keep the document store and the embeddings to
masked text: tokens in the content and in every string of `meta`, read under its field's name, an `id` computed from the masked
text, and in place of every string of `meta` shaped like a SHA-256, which is what splitters write
there and a plain hash of an original text, the `id` of its masked twin or a keyed fingerprint. A
document with a `blob` or an embedding is refused. What the pipeline around them does is the
application's part:

- **Content tracing.** With `HAYSTACK_CONTENT_TRACING_ENABLED`, Haystack sends what every component
  receives to the tracing backend, and the maskers receive the originals. It is off by default;
  keep it off, or the tracer holds the documents and the questions in the clear.
- **Failure snapshots.** A run that fails attaches a snapshot of the inputs to its
  `PipelineRuntimeError`, and writes it to disk with `HAYSTACK_PIPELINE_SNAPSHOT_SAVE_ENABLED`.
  Do not log the snapshot. The error's message names what failed, not the values.
- **What is not masked.** A number or a date in `meta` is masked where its field says that it
  identifies somebody, `pesel`, `telefon` or `data_urodzenia`, and a number that is a PESEL in any
  field; others stay as they are, and so do objects that are no text, number, date or path. A lone
  surname is masked under a field for one, `nazwisko` or `last_name`; under `author` only when the
  rules, the store or the content know it. Unmasked, too, are the positions a
  splitter records, which tell where a passage stood and how long it was, not what it said. Put
  personal data in strings, as everywhere in this library.
- **What comes out of `PolanonRestorer`.** Restored replies and documents are originals. Never
  write them back to a document store or send them to a model.
- **Order.** Masking after a splitter reads each passage alone, and a value cut in two by the
  splitter may not be recognised. Mask whole documents, before the splitter, and split by words,
  sentences or passages: a splitter that counts characters cuts tokens in two.
- **Two documents that differ only in a value written differently**, such as "Jan Kowalski" and
  "JAN KOWALSKI", mask to one text. In one batch each keeps an `id` of its own, the second a keyed
  fingerprint. Indexed in two batches they get one `id`, and a writer keeps one of them.
- **An `id` you choose** is masked like text and stays in the store; keep personal data out of it
  where you can.
- **A saved pipeline** holds the name of the key's variable, never the key, and the mapping store
  only as its own `to_dict` describes it.

## Masked copies of Office files

A DOCX file and a workbook keep text in dozens of places nobody sees. A list of the ones to mask is
never complete, so `mask_file` works the other way round: it lists the markup that may pass, and
every other text and attribute is read by the guards, also in a place it has never heard of. A part
of the file that it cannot read is left out of the copy, or has the whole file refused with
`MaskingUnavailableError` where leaving it out would lose text the reader sees.

| Part of a DOCX | In the copy |
|---|---|
| Body, headers, footers, notes, comments, glossary | masked, every text and attribute |
| Charts, SmartArt, equations, settings, styles, theme, custom XML, properties and any other XML | masked, every text and attribute; a masked point of a chart's numbers is removed |
| Authors, initials, logins of editors, the date a date picker keeps | cleared |
| Targets of links | masked |
| Pictures, embedded fonts | copied as they are; a picture whose name is masked gets another one |
| SVG pictures | left out; Word shows the PNG kept beside each |
| Embedded files and OLE objects, a chart's workbook, ActiveX controls, macros, printer settings | left out; the picture of an embedded object stays |
| Thumbnail, digital signatures, path of the template, mail merge source and query, binary data of fields and properties | left out |
| `altChunk`, a file Word shows as text; a part of an unknown kind the document uses | the file is refused |
| A part nothing refers to that is not XML | left out |
| A DTD in any part; two parts of one name | the file is refused, the latter as `unreadable` |

| Part of a workbook | In the copy |
|---|---|
| Cells, comments, headers, footers, links | masked |
| Formulas | texts in quotes, numbers of eight digits or more, both also where the code puts them together from pieces with `&`, `CONCATENATE`, `CONCAT` or `TEXTJOIN`, or works them out with `SUBSTITUTE`, `CHAR`, `T`, `TRIM`, `UPPER`, `LOWER` or `PROPER` from texts in it, and a date that its row, its column or another cell tells is a birth date are masked; the rest of the code stays |
| Results of formulas, also in the cells an array formula fills beside its own | left out when worked out from a masked cell |
| Titles of sheets, names of cells and tables, columns of tables | masked, and the formulas that use them follow; the name of a cell or a table cannot hold a `<`, so it becomes `OSOBA_1`, which restoring leaves as it is |
| Filters, drop-down lists, conditional formatting, scenarios, chart sheets, number formats, cell styles, theme, properties | masked, every text |
| Authors, users of scenarios, code names, filters by date and of a column of birth dates | cleared |
| Links to other workbooks | the path and the cells kept from them are left out |
| Pivot tables, a chart's copies of cells | left out |
| Macros, form controls, ActiveX, the ribbon | left out, with a warning in the log; an .xlsm stays an .xlsm |
| Pictures | copied as they are |
| Shapes and text boxes | left out, with a warning in the log |
| Anything else openpyxl does not write, such as slicers | not in the copy |

What stays in the clear, or may:

- **Pictures**, with whatever is written in their files: a photographed ID card stays a photograph,
  and the picture of an embedded table still shows it.
- **What no guard recognises.** Every place is read, but by the same rules as any text: a login in
  the title of a control or a surname alone in a drop-down list may go out, as it would in a letter.
- **A value that looks like markup.** In an attribute of Word's own that is not known to hold text,
  one word in lowercase, a number of up to eight digits, a colour and a moment pass unread, and so
  do the names of fonts, the ids of styles and the ids of nine and ten digits Word draws at random.
  Word keeps no text there; a file made to hide some can. The name of a font is let through on
  purpose: many are named after people, as Garamond is, and a masked one would change how the whole
  copy looks. One that holds nine digits or an e-mail address is read all the same.
- **File names**, unless the copies get neutral ones, `neutral_names` or `--neutral-names`, and the
  names of the XML parts inside the archive.
- **Short numbers in the code of a formula, and a date nothing says is a birth date**: a
  `=DATE(1985,3,12)` with no label in its row or column, and a rule for a date no cell holds.
- **A value the code of a formula makes in another way**, with `MID`, `REPLACE` or `REPT`, and a
  surname cut in two that neither its ending nor a list tells, `"Jan Wich"&"ura"`.

### A copy with its originals back

`restore_file` writes a file as sensitive as the original document: readable by its owner only where
the operating system allows, and never over a file that is there. It reads every text and attribute of
the parts that are XML, with the limits on size and the refusal of a DTD and of `altChunk` that masking
has. Since a model or a person may have put something into the copy on purpose, nothing is cleared or
left out of a DOCX: embedded files and SVG pictures are copied unread, so a token inside one stays and
is not reported. A workbook is written by openpyxl, without the macros, shapes and text boxes somebody
added to the copy, and a warning in the log says so.

A file that came back from outside may ask for values where nobody expects them: a model, or whoever
can change the file, can write a known token into the address of a link, and the value stands there
once the file is restored. Look at the links of a file you do not trust before you follow one. A
restored value is never a formula in a workbook; in a CSV file, which cannot say that a cell is text,
a spreadsheet may read one as a formula, and a warning in the log says when.

## Blacked-out copies

`polanon.docs.blackout_file` and `--blackout` write a copy for somebody who must never have the
values. What is promised is about the file: **a value that was covered is not in the copy**, in no
form. That holds by the way the copy is made, and no step has to find and remove what would give a
value away. Each page is drawn as a picture, the boxes are painted black in its pixels, and a new
PDF is written from those pixels alone. The code that writes it is given nothing else, so the copy
cannot hold a text layer, a font, a form field, a note, a link, an attachment, a script, an earlier
version of the file, or a property such as its author. A picture given as the source loses the notes
of its camera or program the same way.

The place of a value comes from PDFium, which also draws the page, so a character is covered where
it is drawn. The text is read a second time by pypdf, as `mask_file` reads it: a value only that
reading finds is looked up on the page, and the page is black where it is not there. What the page
shows that is no character of its text is read by OCR, or covered whole, or has the file refused:
pictures, letters drawn as lines, text drawn through a pattern or a mask, characters whose font does
not say which letters they are. The README lists [what becomes of
each](https://github.com/boromat/polanon/blob/main/README.md#blacked-out-for-good), and the result
names every place where more was covered than a value.

What the copy can still show:

- **A value no guard recognised**, as in any masked text. Read the copy before it is shown.
- **What OCR misread or passed over.** A word it is unsure of is covered. One it misread and is sure
  of is not, nor is handwriting beside print it did read. The result lists the pages OCR read.
- **What is no text**: a face, a stamp's shape, and a bar code or a QR code, which a phone reads.
  Without OCR a picture of one is covered with every other picture; one drawn as plain squares is
  not, and with OCR neither is.
- **Characters a font gives wrong letters for.** A PDF can show "Kowalski" and say it is
  "Lpxbmtlj". No guard recognises that, and a page that gives a letter for every character is not
  read by OCR.
- **The width and the place of a box**, and the words around it. A short box after "Pan" is a short
  name. A box covers a whole line of a value and its font's full height, so the letters' own shapes
  do not show.
- **The name of the file** you give the copy.

The mapping is not kept unless `with_mapping=True` asks for it, and is never written to the copy.

## The gateway

`polanon-gateway` masks the calls of tools that speak the OpenAI API or Anthropic's Messages
API and restores their answers.
It is software the operator runs on their own machine, not a service: nobody else holds the
calls, the keys or the logs. What it protects:

- **What reaches the provider.** Every message, tool result and earlier tool call is masked, and
  so are the descriptions, titles and example values of the tools and of an answer format; a
  participant's `name` is left out, every field the gateway does not know is masked as data, and
  only a listed setting of the model or of a tool passes as it came. Among them, by design, is the
  pattern an answer must match, `guided_regex`, `guided_grammar` and a schema's `pattern`: with a
  token in it the pattern would match other answers. A value already masked in the call is found there
  by the last check, and the call refused; a new one, written nowhere else, goes out. Before a call leaves, its
  whole payload is searched once more for every original value, by the rules the masking follows;
  a call that still holds one is not sent. It reads the payload as the masking does: a JSON text value by value, and names from
  code, which the masking leaves as they are, not at all: field names, ids, types, roles, models,
  tools' names and the parameters a tool requires, written without a space. A value someone put
  into one of those, a login as a JSON key, goes out unchecked. Endpoints other than chat completions, the Responses API, embeddings and the list of
  models are refused rather than passed on, and so are images, files and audio, unless
  `--drop-unsupported` leaves them out or `--pass-unsupported` sends them unmasked, the text beside them masked. A Responses API call that keeps the conversation at the
  provider, with `previous_response_id` or `conversation`, is refused: the gateway holds no mapping
  between calls to restore it with. Encrypted reasoning and compaction pass unread; the provider
  sealed them from masked text, so they hold tokens, not values.
- **Who can use it.** It listens on `127.0.0.1`. On any other address it refuses to start without
  `POLANON_GATEWAY_KEY`, which every client must then send, compared in constant time. A web page
  open in the operator's browser reaches `127.0.0.1` too, so a call that names a page's origin is
  refused before it is read, unless `--cors-origin` names that origin: a page cannot spend the key
  the gateway holds for its provider, not even with a call a browser sends without a preflight.
  A page that points its own domain at `127.0.0.1` (DNS rebinding) sends no origin with a GET, but
  its `Host` names the domain: a call that needs no key is refused under any name that could be one.
  The provider's own CORS headers are dropped, so a provider's `*` lets no page read an answer,
  and the browser's `Origin` and `Referer` do not go on to the provider.
- **What the headers say.** They are not masked. Only those a provider's API reads go on, and those
  the operator names with `--pass-header`; a proxy's `X-Forwarded-For`, a chat's `X-User-Email`
  and cookies stay at the gateway. The parameters of an address are not masked either: a few that
  the APIs read go on, with no more than a version, a number or an id in them, and a call with any
  other is refused. The client's key goes on only where neither
  `POLANON_GATEWAY_KEY` nor `POLANON_UPSTREAM_KEY` is set.
- **What it keeps.** Nothing on disk: each call is masked and restored with a mapping that lives as
  long as the call. The log holds the path without its parameters, the status, the time and counts
  of masked types; a path the gateway does not serve is logged as the client wrote it. What the
  guards found is remembered as "What the memory of the process holds" above says. With
  `--workers` a call goes to one of the gateway's own processes and comes back masked, with its
  mapping, through a pipe on the same machine; the process forgets the mapping once the call is
  masked, and builds its own `Pseudonyms` from `POLANON_KEY` in the environment it inherits, so
  the key is never pickled or sent to it.

- **What one client learns of the others.** A text read before is masked sooner, so what the guards
  found in one is remembered for the client that sent it, told by its key, its address and the page
  it calls from. Those who share all three, such as the users of one chat server or of a proxy, are
  one client: start the gateway with `--forget-texts` for them.
- **Whether names are found at all.** Without the spaCy model the gateway does not start unless
  `--rules-only` says so, and `/health`, which anyone who reaches the port may ask, then answers
  `"language_model": false`.
- **What one client can take from the others.** A request has a limit of time, of size and of the
  values in its JSON, and so have the calls at once and the connections. Within the limits one
  client can still keep the others waiting: masking 1 MB of text takes several seconds, one call at
  a time without `--workers`.

What it does not protect, and is the operator's part:

- **What `--pass-unsupported` lets through.** An image, a scan, a file and its name reach the
  provider as they are: a face, a signature or a PESEL in a photo of a document is not masked. The
  last check still searches the text around them and a file's name by the rules of the masking,
  so a value glued into a name with underscores, as in "umowa_Jan_Kowalski.pdf", goes out.

- **The machine.** Calls arrive in the clear and answers leave restored. Anyone who can read the
  gateway's memory or its workers', or a tool's own history, reads them; so can anything the
  operator puts in front of it, such as a reverse proxy that logs bodies.
- **The keys.** By default the client's key is passed on to the provider; `POLANON_UPSTREAM_KEY`
  and `POLANON_GATEWAY_KEY` are read from the environment and never printed. A provider's error
  that quotes the operator's key comes back without it, and so does any other answer when the key has
  16 characters or more and a digit, as a key drawn at random has. A part of the key, and a key spread
  over several events of a stream, are not found. Keep them out of shell history and out of files
  others can read.
- **Encryption on the network.** The gateway speaks plain HTTP. Beyond `127.0.0.1`, put it behind
  TLS, or keep it on a network the operator trusts.
- **Every page of an origin it names.** `--cors-origin app://obsidian.md` lets every plugin in
  Obsidian call the gateway, not only the one the operator set up, and with the provider's key
  the gateway holds when it holds one. Name only origins whose code may use that key.
- **Names the operator leaves readable.** A name given with `--allow` or `--allow-file` goes to
  the provider as it is, wherever it stands, a person's too: the assistant's own name or the
  company it speaks for are meant for the model, and so is whatever the operator lists there.
- **The mapping handed back with `--pii-map`.** A client that asks gets the originals it sent,
  next to their tokens, in the answer: whatever reads the client's answers, its logs or a proxy
  in front of it, reads them too. With stable tokens the mapping also tells which token stands
  for which value, so a client that can send a name it guesses learns its token, and can find
  that person in an index or a log masked with the same key. Turn it on only for clients that
  may know that. The provider never sees the field.
- **Detection.** The gateway masks what the guards find, no more: run it with the spaCy model, and
  read "Residual risk" below. The stage-2 judge is not used.
- **What the provider learns anyway.** The structure of the conversation, its length and timing,
  the shape of the tools (their names, types and parameter names), and whatever the tokens' context
  gives away.

## The extension API

`POST /polanon/mask` and `POST /polanon/restore`, the [extension API](EXTENSION_API.md), let a
browser extension mask what its user types into a web chat and restore the chat's answers on the
user's screen. The gateway keeps nothing between the calls: **the mapping lives in the
extension's storage**, one for each thread, and travels with every call. What the gateway
protects:

- **What it answers.** The masked text is searched once more for every value of the thread's
  mapping, as a provider's call is, and not answered while one is still there. The log names the
  path, the status, the time and how many values of each type were masked; never a text, a
  mapping or the token.
- **Who can call it.** It listens on `127.0.0.1`. A call that names a web page's origin, the
  chat's own page among them, is refused unless `--cors-origin` names that origin, so no page can
  use it. Other programs on the machine send no origin, and the token keeps them out:
  `POLANON_EXTENSION_TOKEN`, which `--token` requires, sent as a bearer token and compared in
  constant time. It opens the extension API and nothing else, and the gateway key does not open
  that API in its place. With neither the token nor the gateway key, any program that reaches
  the port can mask and restore.
- **Nothing to send through.** Started without `--upstream`, the gateway reaches no provider: a
  call it gets cannot go anywhere.

What it does not protect, and is the extension's part or the user's:

- **The mapping in the extension's storage.** It undoes the masking of the whole thread.
  `storage.local` is a file in the browser's profile, not encrypted, so whatever reads the
  profile reads it: a program running as the user, a backup. Keep it out of `storage.sync`, which
  the browser copies to its maker's servers, and out of anything the chat's page can read, and
  delete it with the thread. The token kept next to it keeps out the programs of other users,
  not one that runs as the user.
- **What the chat's page sees.** A page reads its own input box as the user types, and some save
  drafts before a message is sent: text typed there is in the page before the extension masks
  it. An extension that takes the message in a box of its own, its popup or side panel, and puts
  only the masked text into the chat keeps it from the page. A restored answer written into the
  chat's page is there for the page's scripts to read, too; one shown in the extension's own
  panel is not.
- **A thread masked out of order, or with its mapping lost.** Masked from an empty mapping, a
  thread's next message gives its tokens to other values, and two messages masked at once from
  one mapping can give two values one token: the model then mixes the people up, and restoring
  shows the wrong names. Mask a thread's messages one at a time, and start a new thread when its
  mapping is gone.
- **Attachments.** The API masks text. A file or an image attached in the chat reaches it as it
  is.
- **Stable tokens.** With `POLANON_KEY` a value has the same token in every thread, so the chat
  can tell which threads are about one person, and whoever can call `/polanon/mask` learns the
  token of any value they guess. Leave the key unset for an extension unless that linking is the
  point, and keep the token.
- **The web chat itself.** It gets masked messages, the note about tokens, and whatever the
  tokens' context gives away, as a provider does.

## Residual risk to accept consciously

Detection is imperfect, so the right mental model is "much less personal data leaves, not none".
Measure on documents like yours before you rely on it: `benchmarks/run.py` scores the library on
annotated documents and shows what it misses.

## Reporting

See `SECURITY.md`. A way to get a value that has a token past the masking, or into a log or an
error, is a security bug and we want to hear about it privately.
