# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project follows
[semantic versioning](https://semver.org/spec/v2.0.0.html); until 1.0, the second number goes up
only for a change that breaks something, as CONTRIBUTING.md describes.

## [Unreleased]

More is masked: a company named again without its legal form, a name written letter by letter or
with a scan's digits in it, a list of people with the surname first, and the number of an entry in
the civil registry. Less is masked where the model read a half of somebody's initials.

### Added

- **A PDF, a scan or a photo with its values blacked out for good.** `blackout_file("umowa.pdf",
  "umowa-zaczerniona.pdf", anonymizer)` in `polanon.docs`, the same method on `Anonymizer`, and
  `--blackout` with `--file` and `--out` write a copy to show to somebody else. Until now every copy
  was made to be restored, and a PDF came back as text without its layout. Here each page is drawn as
  a picture, the values are painted black in its pixels, and a new PDF is written from those pictures
  alone: it has no text, fonts, fields, notes, attachments or properties, so nothing in it gives a
  covered value back. The file is read as one text, so a surname alone on page 3 is covered when
  page 1 names the person in full. What is shown and cannot be read, such as a logo without OCR or a
  word OCR is unsure of, is covered too, and a scan without OCR is refused. The result counts what was
  covered by type and by page and names every place where more was covered; it holds no originals
  unless `with_mapping=True` asks for them. A value that was not found stays visible, so read the copy
  before you show it. It needs the new `blackout` extra, `pip install "polanon[blackout]"`: pypdfium2,
  pypdf and Pillow.
- **The number of an entry in the civil registry is a document's number.** "Akt urodzenia nr
  1465011/00/AU/2015/123456" went out as written. It is `<NR_DOKUMENTU_1>` now, of the type
  `DOCUMENT_NUMBER`, for births (AU), marriages (AM) and deaths (AZ), with words before it and
  without: seven digits, "00", the kind, a year and a number in this order are nothing else. An
  older and shorter number, "akt urodzenia nr 12/1987", stays readable.
- **`restore_file` puts the originals back into a masked file, also one a model has edited.** Until
  now they came back into text only, and a DOCX full of tokens had nothing to restore it with.
  `restore_file("odpowiedz.docx", "odpowiedz-przywrocona.docx", mapping)` from `polanon.docs`, or
  `Anonymizer.restore_file`, takes DOCX, XLSX, XLSM, TXT, MD, LOG, JSON, CSV and TSV, and restores a
  token as a text does: `<OSOBA_1:narzędnik>` gives "Janem Kowalskim". In a DOCX a token split across
  runs is found and its value takes the formatting of the first, in every part the masking reads. In a
  workbook a value is never a formula, whatever it starts with, and a JSON file stays valid. The
  result counts what was restored and names the tokens left, `unknown_tokens`: ones the mapping does
  not know and ones a model bent. The file is readable by its owner only where the system allows, and
  is never written over another. On the command line `--restore` takes `--out` now:
  `polanon --restore --file odpowiedz.docx --out odpowiedz-przywrocona.docx --mapping mapping.json`,
  or with `--key`; it ends with 4 when tokens are left, and lists them on stderr.
- **Masked copies can have names that say nothing.** "umowa Anna Nowak.docx" kept its name when it was
  masked, and the name went out with the copy. `mask_files(..., neutral_names=names)` writes the copies
  as `dokument-1.docx`, `dokument-2.txt`, numbered in the order given, and fills the dict `names` with
  the name each original had; `original_name` reads it back. On the command line
  `--neutral-names nazwy.key` keeps that table in a file, encrypted under the password of the case's
  key file where there is one, and with `--restore` gives the files their names back. No original name
  is printed. The table is as sensitive as the mapping. Without the option the names stay as they were,
  and `mask_files` returns what it did.

### Changed

- **A company's name without its legal form takes the company's token.** After "Zielony Dom sp. z
  o.o. zawarła umowę" the "Zielony Dom zapłaci karę" of the next sentence went out in the clear. It
  is `<FIRMA_1:nazwa>` now, one company to the model, and the mapping holds "Zielony Dom" under that
  token, so restoring gives the text back letter for letter. It is found before the whole name and
  in later messages as well, `mask_known_values` and `leaked_tokens` look for it, and
  `token_instructions()` tells the model what the word means. A name of two words or more counts with
  the capitals the company has or all in capitals, never as "zielony dom". One of a single word,
  "Budex", counts only where its capital tells a name and with a case ending glued on, "Budexu";
  a common word, a first name and a name everybody knows never do, so "Dom sp. z o.o." and "Bank
  S.A." leave every "Dom" and "Bank" as it was. Where two companies go by one name, in another
  letter case and with an ending the name takes a token of its own, and so it does with stable
  tokens. Left as they were: a longer name in another case, "Zielonego Domu", a name whose legal
  form stands in front, "Fundacja Zielony Dom", and "Kasztan" at the start of a sentence. Code that
  reads tokens with a pattern of its own needs the new form; `CASED_TOKEN_PATTERN` has it.
- The hint of the reason `image_too_large` speaks of a page as well as of a picture.

### Fixed

- **A person whose name is a word of the note about tokens no longer stops the call.** The gateway
  adds the note of `token_instructions` to the system message and then searches the whole request
  for every value of the mapping. The note was searched with the rest, so a conversation about
  "Jan Token" or "Anna Dane", or in English about "Jan Treat", was refused with
  `leak_prevented` and status 500 for a word of the gateway's own text, "Token z przypadkiem" or
  "Dane osobowe", and so was every later call of that conversation, since the name stays in its
  history. A lowercase word the language model took for a name did the same with more of the
  note's words. `leaked_tokens` now leaves the note out wherever it stands in the payload, word
  for word, in Polish and in English; what is written before and after it is searched as before,
  apart, so nothing is put together across it. A text that only resembles the note is searched
  like any other. Masking is unchanged.
- **A name written letter by letter is masked whole.** "P O Z W A N Y:  J A N   K O W A L S K I" had
  the name in the clear, and with the spaCy model a token on the "P O Z". Five letters or more
  with a space between each, in capitals or with a capital in front of each word, are read as the
  words they spell, and what is found is masked as written: "P O Z W A N Y:  `<OSOBA_1>`". Where a
  copy lost the wider gap, "J A N K O W A L S K I", a listed first name and a surname that agrees
  with it tell the two apart. Headings, "U M O W A", and lists of letters, "grupy A B C D", stay.
- **A name with digits a scan put in for letters is masked.** "Pozwany J0AN K0WALSKI nie stawił się"
  went out as written. In a word of capitals, 0 is read as O or as nothing, 1 as I or L, 5 as S and
  8 as B, but only where the word so read is a first name of the lists or a surname beside the
  other of the two, or, for zeros alone, has the ending of a surname, "pan K0WALSKI". The mapping
  holds the name as written. Serial numbers, postcodes, registrations, file names and what follows
  "hasło" stay as they were, and so does a word with more than three digits. "J0AN K0WALSKI" and a
  spaced name keep a token apart from "Jan Kowalski", so that each comes back as it was written.
- **The model no longer masks a half of somebody's initials.** "Powód J.K. oraz pozwana A.N." could
  go out as "J.`<OSOBA_1>`", with one token for every "K." of the text. Initials alone name nobody
  and stay readable whole; `mode="paranoid"` masks the whole run. "J. Kowalski" and "Jan K." are
  masked as before, and initials in front of a name are taken into it.
- **A list of people with the surname first gives each person one token.** Without the model,
  "KOWALSKI Jan, NOWAK Anna Maria" went out with "KOWALSKI" in the clear and "NOWAK" and "Anna
  Maria" as two people, and with it each surname and first name were two. Each
  person is one value now, also on lines of their own, under numbers, without commas and where only
  the capitals tell the surname, "ŻÓŁW Jan, LIS Piotr". A heading, "FAKTURA Jan", is no surname.

## [0.7.1] - 2026-12-31

One fix, for a text that is sent again.

### Fixed

- **A text sent again has a person's whole name masked in whatever case it stands.** 0.7.0 keeps a
  person in the nominative, "Piotr Wiśniewski" for a text that wrote "zawarta z Piotrem
  Wiśniewskim". `mask_known_values`, which hides in an earlier text the values a conversation
  already knows, looked for the name as the mapping holds it and for the surname in its cases, so
  that very sentence came back as "zawarta z Piotrem `<OSOBA_1:nazwisko:narzędnik>`", the first
  name readable. Before 0.7.0 the same happened to every form but the one first seen. The whole
  name is found in each case the rules decline it into and written as the masking writes it,
  "zawarta z `<OSOBA_1:narzędnik>`"; a stable token carries no case, as before. Masking itself
  was not affected: there the guards read the name. A first name alone, "Marka" beside "Marek",
  gets no forms.

## [0.7.0] - 2026-12-31

The second number goes up because masked text changes: a person first named in another case goes
out with the case after the token's number, and a few numbers that are nobody's are no longer
masked; "Changed" lists both. No call, option or file is refused that 0.6.0 took. More is masked:
phone numbers as other countries group them, keys joined to a name or written in pieces, and a key
with a zero-width space inside.

On the 1,000 texts of OpenPII that polanon was never tuned on, with the spaCy model, 4,048 of 5,255
values are masked whole where 0.6.0 masked 3,923, and 282 spans fall outside the annotated values
where there were 342; with the arbiter 4,269 and 260, with the arbiter and the judge 5,030 and 274.
No value 0.6.0 masked there is left, and on KPWr the numbers stay, 1,392 and 1,502 of 1,557.

### Changed

- **A person first named in another case is kept in the nominative, and the token alone gives it
  back.** "Umowa najmu zawarta z Piotrem Wiśniewskim" went out as "zawarta z `<OSOBA_1>`" and the
  mapping kept "Piotrem Wiśniewskim", so a model that wrote the token alone in a field, in a list or
  under a letter, `{"najemca": "<OSOBA_1>"}`, got the instrumental there. The name goes out as
  `<OSOBA_1:narzędnik>` now and the mapping keeps "Piotr Wiśniewski": the masked text restores letter
  for letter as before, and `<OSOBA_1>` alone is the nominative. This changes masked text and the
  values of a mapping for a first name with a surname that the rules decline for sure. A name of one
  word, one in capitals or in lowercase and one that only the vocative gives are kept as the text
  wrote them, and a mapping an older version made restores as it did. The note of
  `token_instructions()` asks for the nominative in fields, lists and signatures as well as in tool
  arguments.
- **Four kinds of numbers that are nobody's stay readable.** An address in the networks set aside
  for manuals, 192.0.2.0/24, 198.51.100.0/24 and 203.0.113.0/24 (RFC 5737), where no machine has
  one: "docs use 203.0.113.250" went out as an IP address, beside 127.0.0.1 and 0.0.0.0, which
  stayed already. A number of nine digits or more that are all zeros, "000-000-0000" or
  "(000) 000-0000" in a form or a manual: it passes the checksum of a NIP, a REGON and a card, and
  was masked as one. The digits after a decimal point, "Liczba pi to 3.1415926535", which were a
  phone or a NIP; "1.5260001246" at the start of a line may number a list and is read as before.
  And four numbers after "semver", or after "version", "wersja" or "semver" with a colon or an
  equals sign, "version: 11.22.33.44", as after "wersja 1.2.3.4" before. The address next to
  these is masked as it was: "host 203.0.114.9", "release 11.22.33.44", "tel. 000 000 001".

### Added

- **The README says at its top what is protected and what is not**, with where the evidence for
  each claim is and how to repeat it, and `examples/redact_offline.py` is masking as one function,
  `redact(text)`, on the rules alone.

### Fixed

- **A zero-width space inside a key no longer cuts it in two.** Between a lowercase letter and a
  capital the character is read as a space, since a text copied from a PDF has it between two
  words, "Jan" and "Kowalski". In "ghp_Zx81k" and "Qm20vTr57LpWn93sYbH" with one between them it
  did the same, and the second half went out in clear, written as the character or as `&#8203;`:
  at 15 of 128 places in five keys of GitHub, OpenAI, Stripe, Slack and AWS. Where a digit or a
  "_" stands in the run of characters on either side, the two are one value now.
- **A key with the prefix of a provider is masked where it is joined to a name, cut short or
  written in pieces.** "STAGING_sk_live_9fQ2mZ7xK1vB4nT8" and "old_ghp_Zx81kQm20vTr57LpWn93sYbH" went
  out in clear, because a "_" before the prefix read as the middle of a word. So did a key of
  Stripe with a "_" inside or shorter than sixteen characters, "sk_test_acme_shop_77b2", an AWS key
  of another length than twenty, "AKIAQ7ZT3MNB", a key that starts "sk-" with hyphens inside,
  "sk-lf-1b2c3d4e-55aa-4b1c-9f00", a JWT without a signature, "eyJhbGciOiJub25lIn0.eyJ1aWQiOjQyfQ.",
  and a key put together with "+", `"ghp_" + "Zx81kQm20vTr57LpWn93sYbH"`, which is one token from
  its first piece to its last now. "sk_live_key" in a manual and the name of a style,
  "sk-folding-cube-container-wide", stay.
- **A key or a token named in words is masked, and so is what follows `AWS_ACCESS_KEY_ID`.** "the
  API key is acme_tok_5521_ql", "secret key: acme_tok_5521_ql", "klucz API acme_tok_5521_ql" and
  "token acme_tok_5521_ql expired" went out in clear: a value was looked for after "api_key=" and
  the like, with a colon or an equals sign. After the words it has to hold letters and digits both,
  so "The API key format is documented" stays. `AWS_ACCESS_KEY_ID=`, `"accessKeyId":`,
  `passphrase=` and `passcode=` are labels of a secret as well.
- **A phone number grouped as North America writes one needs no word for a phone.**
  "ring 415-555-0133 ext 7", "(415) 555-0133", "415.555.0133" and "1-415-555-0133" went out in
  clear. Three digits, three and four with hyphens or dots, or with the first three in brackets,
  are a phone now where neither group of three starts with 0 or 1. The same digits that pass the
  checksum of a NIP stay a NIP, and after a word for an order, an invoice, a parcel or a part,
  "Zamówienie nr 415-555-0133", they stay as written.

- **A phone number grouped as another country writes it is masked after words that say it is one.**
  "pod numerem telefonu 0123.45678901", "zadzwoń pod numer (123).4567890", "SMS na numer 0123
  45678901" and "call us at (12).3456.7890" went out in clear: a dot between the groups, a prefix in
  brackets and groups of other lengths are no shape a rule reads as a phone on its own, since a
  date, an amount and an invoice's number are written with them too. Right after a word for a phone
  or for calling, a number of nine to fifteen digits is one now. After "pod numerem", "na numer"
  and "Kontakt:", which an entry of a register or an account follows as well, it is one only where
  it opens as a phone does, with a zero, a plus or a bracket, and has its groups apart. A date, an
  amount and digits written together without the prefix of a country stay. On OpenPII's test part
  388 of 437 phone numbers are masked whole where 0.6.0 masked 263.
- **With the spaCy model, the name of a form's field, a greeting and a word for a person's sex are
  no company and no person.** "E‑mail:" written with a word processor's hyphen, "Subject:", "Tax
  ID:" and "Miasto:" before their values, "Szanowny" and "Dear" at the head of a letter, "Mężczyzna"
  and "Kobieta" where a form says who a person is, and an English month with its day, "August 22",
  went out as tokens. On OpenPII's test part 282 spans fall outside the annotated values where 0.6.0
  had 342, and 260 instead of 301 with the arbiter; in `mode="paranoid"`, 569 instead of 899.

## [0.6.0] - 2026-12-28

The second number goes up because some calls, options and files 0.5.2 took are refused now, and some
settings do something else: "Changed" lists each. No public name is gone, and two have a better one.
More is masked, in papers of other countries, letters, forms and tables, and long conversations are
masked several times faster.

**Mask again every copy of a DOCX with tables that 0.5.2 or an older version made:** values that only
the heading of their column names went out in clear in it. The stable tokens are computed as before,
but a value only this version finds has none in an older index, and one that has another type now,
"Klient 600100200", has another token: index the documents again to search for those.

On the 1,000 texts of OpenPII that polanon was never tuned on, with the spaCy model, 3,923 of 5,255
values are masked whole where 0.5.2 masked 3,765, and none 0.5.2 masked is left; with the arbiter
4,144 where it masked 4,032, with the arbiter and the judge 4,992. More spans fall outside the
annotated values, 342 where there were 299: 43 of the new ones are dates of birth, which the
benchmark does not annotate. On KPWr the numbers stay, 1,392 and 1,502 of 1,557.


### Changed

- **The gateway does not start without the spaCy model unless `--rules-only` says so.** It masked with
  the rules alone, places and many names in clear, and said so in one line on the terminal.
  **Installed as `polanon[gateway]` alone, it now needs `--rules-only` or the model.** `/health` has
  `language_model`, true or false.
- **`MaskingUnavailableError` no longer has the error behind it as its cause.** A guard or a database
  driver often quotes the value it failed on, and `logger.exception` printed it. The message names
  the error's type and line; `__context__` still holds the error.
- **`repr` leaves the originals out** of `AnonymizationResult`, `MaskedChunks`, `StoredValue`,
  `JudgeFinding` and a replacement report, so `logger.info(result)` writes no value.
- **The log calls a document by its kind,** "a .pdf file", since files are named after people.
  `UnsupportedFileError.filename` has the name.
- **`extract_text` reads all that Word shows, in its order.** Headers, footers, notes, text boxes,
  content controls, tables in tables and text inserted with changes tracked were left out without a
  word, and tables came after all the paragraphs. **The text of a DOCX is longer for it, and in
  another order;** a chart, SmartArt or an `altChunk`, which are not read, are named in a warning.
- **A PDF is read as its reader sees it.** A page that is a picture is read by OCR beside pages with
  text, and marked and logged where there is no OCR; the fields of a form, the notes on a page and
  every page of a TIFF are read too. A word broken at the end of a line, a name in one of two columns
  and a number with its digits set apart are put together, so they are masked. A PDF of drawings
  alone no longer gives an empty copy: it is refused as `unreadable`. Reading a page takes about
  twice as long, some 7 ms.
- **A masked DOCX or workbook holds nothing that was not read.** `mask_file` listed the places to
  mask and copied the rest, so a form's list, SmartArt, a chart, an equation, a watermark, a mail
  merge query, a filter, a drop-down list, a scenario, a chart sheet and the cells of a linked
  workbook went out in clear. It now lists the markup that may pass: every other text and attribute
  is masked, and a part it cannot read is left out or has the file refused. The threat model has a
  table of both. **This changes what some files come to:**
  - a DOCX with an `altChunk`, or with a part of an unknown kind that the document uses, and a DOCX
    or workbook with a DTD raise `MaskingUnavailableError`; one with two parts of one name,
    `UnsupportedFileError`;
  - the copy of a DOCX has no embedded files, ActiveX controls, signatures, thumbnail or mail merge;
  - the copy of an .xlsm has no macros, form controls or ribbon, which a warning in the log says;
  - sheets, tables, columns and named cells are renamed when their names are masked, and the formulas
    that use them follow; a name a token made too long for Excel is cut, between tokens; a number of
    eight digits or more in a formula's code is masked as a string;
  - a link to another workbook loses its path.

- **The gateway limits what a client may take.** A request that does not come within 60 s gets a 408
  (`--request-timeout`), one with more than about 200,000 values in its JSON a 413, and a call past
  the 100 served at once (`--max-calls`), or past ten times `--max-body-mb` held at once, a 503.
  9 MB of empty arrays took 730 MB of memory and kept the other clients waiting for 5 s. A connection
  that sends no request in that time is closed. `GatewayConfig` has `max_calls` and
  `request_timeout`.
- **The gateway passes on the parameters of an address, or refuses them.** `?api-version=` and
  `?limit=` were dropped without a word. The ones the APIs read go on, and a call with any other gets a 400.
  Parameters in `--upstream` go with every call.
- **`--pass-unsupported` and `unknown_blocks="keep"` mask the text beside a file.** A document given
  as text, the results of a search, the output of an MCP call and the input of a custom tool went
  out in clear with the images the option is for. Files, their addresses and names pass as before,
  and so does a model's signed reasoning, a `thinking` block, which the provider refuses once its
  text is changed.
- **A stream the provider breaks off ends with an error event,** not as a whole answer would.
- **`--upstream` has to be an http or https address** when the gateway starts. A password with `/` or
  `#` in it as they are stopped it with an error that quoted a part of the password.
- **uvicorn's access log is off:** it held every call's parameters. The gateway logs each call itself.

- **An error says what to do, not only what failed.** `Anonymizer(default_guards)` without its
  parentheses, a single guard, a guard's class, a whole result in place of `result.mapping`, bytes or a
  record in place of a text, and a guard that returns None are told by name; `enabled={"PERSONS"}` and
  `{"OSOBA"}` get the type that was meant. A judge that fails says what to check, and `polanon --ner`
  without the model names an option, not a call of the library. **Some of these raised another error:**
  a result passed to `restore`, `leaked_tokens` or `mask_known_values` raised `AttributeError` and now
  `TypeError`, and a str passed as a mapping `ValueError` and now `TypeError`.
- **`Allowlist("ZUS")` and `DenylistGuard("Zorza")` raise `TypeError`,** as `default_guards(denylist=...)`
  did. Read letter by letter, the first allowed nothing and the second masked single letters.
- **Every call that takes a mapping is typed to take any `Mapping`,** not only a `dict`: `restore`,
  `sweep`, `turn`, `stream_restorer`, `mask_chunks`, `mask_query`, `mask_known_values`, `mask_file` and
  the rest. All of them read it and none modifies it. `StreamRestorer.mapping` is typed so too: to add
  to it, keep the `dict` you passed. A whole result or a str in its place is a `TypeError` that says
  what to pass, everywhere; some raised `'AnonymizationResult' object is not iterable`, or a
  `ValueError` for a str.
- **`mask_files` counts the files that clash,** "files 1 and 3 of the list", where its `ValueError`
  quoted their names: files are named after people.
- **A judge's class in place of a judge, `Anonymizer(judge=OllamaJudge)`, raises `TypeError`.** Every
  review failed, and with the default `judge_fallback` the text went on masked by stage 1 alone, with
  a warning in the log.
- **A guard with a single string as `entity_types` raises `TypeError`.** `"KOD"` was read letter by
  letter, so `KOD` was not enabled, and a guard that respects `enabled`, as the documents show it,
  masked nothing and said nothing. Write `frozenset({"KOD"})`.
- **More mistakes are told by name:** a guard with an `async` `detect` or tuples in place of `Span`, a
  judge that returns no findings, `None` fed to a `StreamRestorer`, a path in place of a text, one path
  given to `mask_files`, a copy named after a directory or in one that is not there, a list given to
  `enabled_entities`, and guards in place of an `Anonymizer` in `mask_file` and `Gateway`. **A dict or
  a class in place of a mapping store raises `TypeError`,** where `MaskingUnavailableError` said that
  the store had failed. What was taken before, such as a guard that yields its spans, is taken still.

- **A check that could not look says so, where it said that all was well.** These are deliberate
  breaks: each call below was taken by 0.5.2 and gave an answer that could not be trusted.
  - **`leaked_tokens` raises `TypeError` for an object it cannot read,** such as a client's message
    class, a date, a `Decimal` or a generator, once the mapping holds a value. It returned `[]`, "nothing
    leaks". Pass what will be sent, or `default=str`.
  - **`sweep` raises `ValueError` for an entity type none of its guards finds,** `{"PESLE"}`, a single
    string and an unknown `institutions`. It reported a clean answer. With no guards it checks the
    tokens alone, as before.
  - **`with_ner`, `arbiter`, `plain_input`, `lookup`, `as_held` and `originals` raise `TypeError` for
    None, a text, a list or a function.** `with_ner=None`, from a setting nobody read, masked with the
    rules alone, and `"false"` counted as True. True, False, 0, 1 and numpy's bool are taken as before.
  - **`Pseudonyms.token(value, "OSOBA")` raises `ValueError`:** the type is `"PERSON"`. The token it gave
    was none the index had, so a search for the passages to erase found nothing.
  - **`mask_chunks` and `index_chunks` raise `TypeError` for a dict,** of which they masked the keys.
  - **`extract_text(max_chars=-1)` raises `ValueError`;** it cut the last character off.
  - **`OllamaJudge` and `RemoteJudge` raise `TypeError` for a setting of None.** With a model of None
    every review failed, and each text went on masked by stage 1 alone.
  - **`GatewayConfig` raises `ValueError` for an unknown `unsupported`,** which refused every image without
    saying why, and `TypeError` for a limit, a switch or a key of a wrong type.
- **An argument of a wrong type is a `TypeError` that names it, from every public call,** where some
  said `'NoneType' object has no attribute 'replace'`. A few raised `AttributeError` before: a list of
  guards in `MaskedTurn`, None as `spacy_model`, `entity_type_named` and `masked_name`.
- **`polanon umowa.txt`, a file named without `--file`, is refused with status 2.** The command masked
  the name of the file, printed it and ended with 0, so `polanon umowa.txt > masked.txt` looked done.
  To mask those very words, pass them on standard input.
- An empty `--file` is named, "umowa.txt holds no text", where the advice was to use `--file`. A
  `--port` that is none is refused before the gateway starts, where 99999 ended in a traceback.

- **A setting that masked less, or nothing, is refused where it is given.** These are deliberate
  breaks with calls 0.5.2 took. The Haystack components refuse a `with_ner` that is None, which
  masked with the rules alone, and check the store, the key, `scope` and `digits` when they are
  built, not at the first document. `RemoteJudge` and `OllamaJudge` refuse an empty `model` or
  `api_key`, a `base_url` without `http://`, a `timeout` that is no number above zero and a `client`
  that is none: such a judge failed every time, and by default the text went on with stage 1 alone.
  `GatewayConfig` refuses NaN, which was no limit at all, a `timeout` of zero and an unknown
  language of `instructions`. `mask_files` refuses an empty `out_dir`, which put the copies into the
  current directory; write `"."` for it. `token_for` and `Pseudonyms.token` refuse a number below
  zero and a type that cannot label a token, which nothing read back. `default_guards(with_ner=False)`
  checks `ml_filter` too, and `MockJudge` its `fail`.
- **One mistake is one error.** A judge in a call that cannot wait for it was a `RuntimeError` from
  `anonymize_sync` and a `ValueError` elsewhere, and a single string for a list a `ValueError` for
  `enabled` and a `TypeError` elsewhere. Each is now both, so code that catches either keeps working.
- The guards called on their own, spans of wrong types, `InMemoryMappingStore`, `Allowlist` and the
  Haystack components name a wrong argument, where an `AttributeError` came from inside.

- **`polanon --spacy-model NAME` without `--ner` is refused with status 2.** It masked with the rules
  alone and ended with 0, though the model was named. `polanon-gateway --fastpdn-dir` without
  `--arbiter` is refused too: FastPDN was not read.
- A limit of the gateway that is none, `--max-body-mb 0`, is told by its option. The error named three
  fields of `GatewayConfig`, whichever was wrong; there too it now names the one. `--help` gives the
  defaults of `--timeout`, `--spacy-model` and `--instructions`.
- **Nine digits right after "klient" or "pacjent" are a customer's number,** `<NR_KLIENTA_1>`, also
  where they are a phone's: "Klient 600100200" was `<TELEFON_1>`, and "tel. 600 100 200" in the same
  text takes the customer's token too. The value is masked as before and restores as before.
- **Some words that name nobody are masked with the new rules:** "Nombre: Producto Nuevo" as a person,
  and "umowa (RODO/2016/679)" as a contract.

- `NerGuard` and `ArbiterGuard` refuse a `cache_texts` that is no number, a `spacy_model` or
  `fastpdn_dir` of a wrong type and `threads` that are no int when they are built. They failed on the
  first text. Every number is taken as before.

### Known limits of the new rules

- The rules that read a name from the words beside it, a closing formula, a greeting, "klient" or
  "Owner:", and the fields named `city`, `street` or `last_name`, take two capitalised words for a
  name where an English text has a product or a team: "Owner: Platform Engineering", "Hello
  Docker!". A title or a crowd after a greeting ("Szanowny Panie,", "Dear User,"), what somebody is
  of ("obywatel Unii Europejskiej", "klient Banku Spółdzielczego"), an office under a letter and a
  field filled with "All" or "Placeholder" are left alone.
- A number after a word that also names a paper, "Case #12345" or "Policy #12345", is masked as a
  case's or a contract's number whatever the text is about.
- More rules take more time where no model runs: `import polanon` takes about 0.7 s where 0.5.2
  took 0.4, the first text masked some 100 ms where it took 6, and a new text of 90 KB 0.8 s with
  the rules alone where it took 0.5. With the spaCy model the time is the model's, as before.

### Left as it was, on purpose

- `institutions="masked"` hides a court's or an office's name where the language model or a guard
  finds one. With the rules alone it leaves the name and its town as written, a town the default
  would mask too; the documentation says so now. Masking them would part the questions from an index
  masked before.
- The numbers of invoices and orders go out readable: they number a company's papers, and a model
  asked about an invoice needs them. That now holds for nine digits together right after the word,
  "Zamówienie 601234567 wysłano", which 0.5.2 masked as a phone or, one in ten, as a REGON. Where
  the line speaks of calling, "Kontakt w sprawie zamówienia: 600100200", the number is a phone as
  before.
- A mapping the wrong way round, `{"Jan Kowalski": "<OSOBA_1>"}`, gets a warning and no error, and a
  judge whose `review` is a plain `def` counts as one that failed, as before. Both were taken by
  0.5.2, and an error would stop a program that runs.

### Deprecated

- `MaskedTurn.counts()`: use the property `value_counts`. It counts each value once, where
  `AnonymizationResult.entity_counts` counts every place masked, and the old name did not say so.
- `polanon.docs.ocr.is_available()`: use `polanon.docs.ocr_available()`, named as `ner_available` and
  `arbiter_available` are. A test that patches the old name has to patch `ocr.ocr_available`.

Both old names work as before and raise a `DeprecationWarning`.

### Added

- **`mask(text)` and `restore(answer, mapping)`,** for one text with the default settings, and
  `result.restore(answer)`. `mask` builds its guards once for the process. Without the spaCy model it
  raises `NerModelUnavailableError`; `mask(text, with_ner=False)` uses the rules alone.
- `Anonymizer()` without guards takes `default_guards()`, so `Anonymizer(institutions="masked")` works
  as this file and the README wrote it.
- **A misspelt name gets the one probably meant:** `--skip EMIAL` and `enabled_entities("emial")` ask
  "Did you mean EMAIL?", and `polanon --maping` and `polanon-gateway --upsteam` name `--mapping` and
  `--upstream`. What is refused, and the exit status, are as before.
- Two examples that need nothing but polanon: `examples/own_guard_offline.py`, a detector and a type of
  your own, and `examples/json_offline.py`, records in JSON with an answer in JSON.
- `Anonymizer(allowlist=["Zorza"])` and `sweep` take a plain list of names, as `denylist` does; an
  `Allowlist` works as before.
- **The Haystack maskers take `enabled`, `allowlist`, `institutions`, `arbiter`, `fastpdn_dir` and
  `cache_texts`,** as `Anonymizer` and `default_guards` do, and a saved pipeline holds them. Left out,
  they mask as before, and a pipeline 0.5.2 saved loads as before; one saved now does not load in
  0.5.2.
- `default_guards(cache_texts=0)` remembers no text. The list of guards had to be written by hand for
  it, without the check that the model is there.
- `MaskedChunks.restore(answer)`, as on the result of one text, and `replacement_report` takes
  `MaskedChunks`, counting in every passage. A turn given to it, or a whole result given to
  `save_mapping`, is told to pass its `.mapping`.
- `Anonymizer.mask_file` and `Anonymizer.mask_files`, the functions of `polanon.docs` as methods.
- `leaked_tokens(payload, mapping, default=...)`, as in `mask_data`.
- `spacy_model` takes a `Path` as `fastpdn_dir` does, in the Haystack components too, and
  `masked_name` a `str`.
- `Mode`, `Institutions` and `UnknownBlocks` are exported from `polanon`, for type hints; a strict type
  checker refused the import.
- The tests compare the public API with that of 0.5.2, call by call.
- **A quick start, every option and every type in both READMEs:** the options of `polanon` and
  `polanon-gateway` with their defaults, the gateway's variables, and the 37 entity types with their
  tokens. The tests compare the tables with the code.
- `docs/EXTENSION_API.md` tells how to add a detector, an entity type, a policy, a judge and a
  mapping store in Python, with examples the tests run. `llms.txt` lists every public name, the
  types, the limits and the errors.
- Examples that need no key and no network: `tools_offline.py`, a turn with a tool,
  `streaming_offline.py`, `documents_offline.py` and `rag_offline.py`. The READMEs' examples of
  streaming and of Haystack run as they are copied, and the tests run every example there is.
- `examples/refusal_offline.py`: a call refused when a detector fails, and an answer held back when
  the model invents a person or an address.
- `examples/office_offline.py`: a Word contract and an Excel schedule masked with one mapping, and
  searched for leaked values before a model would read them. It needs `polanon[docs]`.
- `examples/mask_file_offline.py`: a file of your own masked with the network shut, the copy searched
  for leaked values, and the mapping kept for its owner only.
- Both READMEs have a table of what a new user meets first, a name left readable, a missing model, a
  token left in the answer, with what to do.
- `JudgeFallback` is named with the other type hints in the READMEs and `docs/EXTENSION_API.md`.
- A `UserWarning`, on the line that passed it, for a mapping that restores nothing: the wrong way
  round, or with tokens without their brackets. A judge with a plain `def review` is told to write
  `async def`, in the log or in the `JudgeError`.
- **An error says what it is about.** `MaskingUnavailableError` names the guard that failed, and
  `filename` the file; a note on the error, which a traceback shows, counts the file or the message
  among those given. `polanon --file a --file b --out DIR` names the file it could not mask.
- `dir(polanon)`, and so completion, lists the public names only, not what the package itself imports.
- `UnsupportedFileError.hint` says what to do about the file, and a traceback shows it as a note. The
  message is the reason's code, as before.
- **Three new types, on by default**, each read after its label in Polish, English and German:
  `CONTRACT_NUMBER` `<NR_UMOWY_1>` (contracts, annexes, insurance policies), `CUSTOMER_NUMBER`
  `<NR_KLIENTA_1>` (customers, patients, members, students, claims, the PPE of a power meter) and
  `DOCUMENT_NUMBER` `<NR_DOKUMENTU_1>` (residence cards, vehicle registration certificates, student
  and professional cards, foreign passports and IDs). Leave one out with `enabled=` or `--skip`. **A
  custom guard's type spelled `NR_UMOWY`, `NR_KLIENTA` or `NR_DOKUMENTU` is refused now: rename it.**
- Towns and streets beside a German, British or American postcode, also streets without a street's
  word, "Am Alten Markt 5", "12 The Green", house ranges, flats and suites; the town after any
  European postcode; ZIP codes after a state's full name and after "ZIP".
- US social security, British national insurance and German tax identification numbers as `TAX_ID`,
  Polish BDO numbers as `COMPANY_ID`, prosecutors' case numbers of 2016 and later
  ("4417-2.Ds.318.2025"), police "RSD" numbers, German and American case numbers.
- A company without a legal form right before its NIP, a company's seat ("z siedzibą w Kielcach")
  and the place a contract was made in, without the language model.
- **More numbers after their labels**, under types there were: prescriptions, referrals, EKUZ and
  large family cards, disability certificates, diplomas, professional licences and an IMEI as
  `DOCUMENT_NUMBER`; benefits, library, loyalty and city cards, employees, badges and meters as
  `CUSTOMER_NUMBER`; the personal numbers of Canada, Ireland, France, Spain, Italy, the Netherlands,
  Belgium, Switzerland, Sweden, Denmark and Czechia, NHS numbers and EINs as `TAX_ID`; EORI, LEI, RHB
  and RPWDL as `COMPANY_ID`. A contract after "Umowa:", a REGON in groups or with its branch, a land
  register number without its slashes.
- A customer's or a contract's number under its Polish key, `"nr_klienta": "7741-B"`, `nr_umowy`,
  `nr_licznika`, in JSON, in a column and in a turn, as after its label.
- **The same under its English and German key,** `"customer_id": 88120034`, `customerNumber`,
  `patient_id`, `employee_id`, `contract_number`, `policy_no`, `kundennummer`, and under
  `id_klienta` and `id_umowy`; in code, in a query's `WHERE` and in a line like
  `customer_id: 88120034` too. **An agent's tool gets the number back as a text,** `"88120034"`, as
  it does one under `pesel`. Fewer than five digits, a UUID, `client_id`, `user_id` and `request_id`
  stay. To leave them all, take `CUSTOMER_NUMBER` and `CONTRACT_NUMBER` out of `enabled`.
- **The `id` of a customer's own object,** `"customer": {"id": 88120034}`, `"klienci": [{"id": ...}]`,
  and of a patient's, a subscriber's, a student's and an employee's, in JSON, in code, in a turn and in
  Haystack's `meta`. A row's number from a database looks the same and is masked from five digits on.
  The `id` of an order, of `"client"` and `"user"`, and of an object inside the customer's stay.
- **The number of a customer, a policy or a contract without "nr", where its shape tells it:** "klient
  88140-227", "numer klienta: 7 041 883 26", "polisy na życie TZ/0044918/B", "umowę najmu
  (NAJ/2022/0319)", "nr zgłoszenia szkody (nasz: 0071-AC-662190)", under `klient`, `polisa`, `umowa` and
  "Nr karty", and the `id` of a `"kunde"` and a `"mitarbeiter"`. "o numerze kartoteki PC-20817" went out
  because "kartoteki" was read as the number.
- **A type for the numbers of invoices, orders, delivery notes and offers, `BUSINESS_DOCUMENT`,**
  `<DOKUMENT_HANDLOWY_1>`, off by default: `enabled=DEFAULT_ENABLED | {"BUSINESS_DOCUMENT"}`. They
  name nobody and a model asked about an invoice needs its number, so they stay readable as before.
- **Letters, chats and reports:** papers named in a sentence ("des Reisepasses ...", "legitka: s
  90417", a British NINO, a Czech or a German insurance number), references after "Nasz znak" and
  "Our ref" (`CASE_REFERENCE`), plates in lowercase or beside a make, birth dates after "geboren am"
  and "nar.", addresses as people say them ("na lipowej dwanaście", "mieszka w ..."), foreign
  headings of a table (`P. IVA`, `NIF`, `CAP`, `Comune`), who signs a letter or is greeted by it, and
  firms without a legal form in the middle of a sentence. Fewer numbers of invoices and orders are
  taken for a REGON or a phone, and "auto TAK 12345" is no plate.
- **A name on no list under a field for somebody,** `osoba`, `pracownik`, `klient`, `pacjent`, `uczeń`,
  `customer`, `employee`, in JSON, in a column and in a turn, and as the `name` inside
  `"customer": {...}`. It takes two or three capitalised words, so a firm there, "Agrożubr Maszyny", may
  be masked as a person. Any other `name` stays.
- A street with its number in words, "One Market Plaza, Suite 300", and a house with a name and no
  postcode, "Rose Cottage, Mill Lane", or on lines of their own.
- A postcode under `zip`, `plz` or `kod_pocztowy`, a street under `strasse`, a town under `ort`; the
  town of a British, American or German street with no postcode; a British house with a name and no
  number; "Straße des 17. Juni 435" and a Postfach in groups.
- A KRS number named by its register, not by "KRS", or written in groups; a REGON with a wrong check
  digit after its label; a VIN in groups or after "nr nadwozia"; a driving licence after "seria i
  numer" or its date.
- The number of an identity card, a passport or a driving licence with words between it and its label
  ("Dowód osobisty wydany przez wójta, nr CEF 330918", "The passport of the applicant, no. ..."),
  foreign passports and IDs after "Reisepass", "passeport" and "identity document", driving licences
  after "prawko", "Driver licence no." and "Führerscheinnummer lautet".
- Addresses in France, Spain, Italy, the Benelux, Austria, Switzerland, Czechia, Slovakia, the Nordic
  countries, Ireland and Canada with their postcodes and towns; German ones in capitals, with the
  postcode first or "w" before it; the town before a British county.
- "KRS/NIP: ... / ...", a KRS number after "KRS, numer" and "numer w rejestrze przedsiębiorców",
  "N I P", the file of a company at the register's court, "SPÓŁKA AKCYJNA" and the other legal forms
  in capitals, the seat and the address of a register's extract, the town in the date line of a letter
  and the firm at the top of a stamp.
- **More ways to write the papers there were types for:** claims ("szkoda", "roszczenie", "claim ref.",
  "Schadensnummer") as `CUSTOMER_NUMBER`; student, service and press cards and a doctor's, nurse's or
  pharmacist's PWZ as `DOCUMENT_NUMBER`; driving licences and land registers in groups, in the old form
  and in lists; contracts after a date, "umowa z dnia 3 maja 2026 r. nr ...". Under their keys too,
  `nr_szkody`, `nr_legitymacji`, `nr_pwz`, `kennzeichen`.
- **Letterheads, footers and papers from abroad:** firms beside their address and NIP or in a column of
  a table, everyone listed after "Geschäftsführer:", personal and register numbers of more countries,
  visas and permits, foreign birth dates ("née le", "nato il"), and addresses with a shortened street, a
  floor or a box. In "nr 12, 28995 Olmeda" the house number stays readable. The rules take 1-8% longer.
- **Numbers of customers and contracts as a sentence says them:** "Moja umowa ma numer ...",
  "Klient (nr ...)", "kod klienta: ...", "customer code: ...", a contract for telecommunications,
  energy or building works, every number of "umowy nr ... oraz ...", and digits in uneven groups,
  "12345 678", which were masked in part. `kod_klienta` and `nr_ubezpieczenia` are read as keys too.
- **A row of a table longer or shorter than its headings is read,** so a ";" at the end of a line no
  longer leaves its surname and town in clear. "Żółw, jun." in a field for a surname is masked.
- **Registration plates of other countries,** and a plate beside a car or in a list. A capital word and
  digits right after "auto" is now read as a plate, "auto TAK 12345" too.
- A street whose number is a word or that has none, "ul. Lipowa dwanaście", "Dorfstraße, 17291
  Prenzlau", "Via dei Tigli s.n.c.", and a house known by its name, "Leśniczówka Dębina, 14-200 Iława".
- A company without a legal form beside its REGON or KRS, not its NIP alone, where its name opens the
  line or follows a label such as "Wykonawca:". In the middle of a sentence the rules leave it in
  clear, and the language model finds most. The numbers of invoices and orders stay readable, as
  before.
- `ReplacementReport.save(path)` writes the report readable by its owner only. The README's example
  left it readable by everyone. `originals=False` in `save`, `to_csv` and `to_json`, and
  `--report-without-originals`, leave the originals out.
- `polanon-gateway --forget-texts` reads every text anew, for clients who share a key and an address.
- `enabled_entities` logs a warning for each name it drops, with the type that was probably meant:
  after `"pesel, emial, IBAN"` e-mails went out in clear without a word. The result is the same as
  before, and the warning gives the place in the list, not what was typed there.
- Warnings for a key file's password that is quick to guess, `password1234` and `qwertyuiop12` among
  them, for a key of `Pseudonyms` that is
  plainly not random, and in the log when a judge fails and stage 1 goes on alone.

### Fixed

- **A customer's number on a line of a form without quotes is masked,** "klient: 77310-452", "Osoba
  kontaktowa: 88140-519", "customer: CU-440918", and so is the number of a card that is no bank's, "Nr
  karty: 771034". They were read in JSON, in tables and in a sentence, and went out on such a line.
  "klient: 88140", a date, an amount, a range and a version stay.
- **A name no list knows is masked on such a line as well,** after "Osoba kontaktowa:", "Osoba:",
  "customer:", "person:", "employee:" and the like, when something in it says it is a name: a listed
  first name, a surname's ending, "Zbylut Mazgajski", or an old Slavic first name, "Ludomiła
  Pędziwiatr". "customer: Thorvald Quisenberry" still takes the spaCy model or a denylist, since
  "customer: High Priority" looks the same.
- A customer's number in a sentence, "Klient 88140-227", went out when the next line began with
  "Osoba", which was read as "osób", people that are counted.
- The word "NIP" on the line under an e-mail ending in ".pl" was masked as the name of a square.
- **A German passport after "Pass Nr." is masked;** only "Pass-Nr.", "Passnummer" and the longer words
  were looked for.
- **A table in a DOCX is read by its headings.** The cells of a row went to the guards one under
  another, so a masked copy kept a surname, a street, a town, a KRS or a customer's number in clear
  under its heading, also with the language model on, while the same table in XLSX and CSV was masked.
  Mask such files again.
- A British number under `nino`, `nino_number` or `national_insurance_number` in JSON, in a column, in
  code and in a turn, after "NI number:", and with hyphens.
- A customer's or a contract's number in `where customer_id = 88120034 and ...` in lowercase, after
  `==`, `!=` and `<>`, in the list of `customer_ids`, and in a header, `X-Customer-Id: 88120034`.
- A field of a JSON text that another JSON holds, `"body": "{\"nazwisko\": \"Lis\"}"`, in a plain text.
- An address under an English key, `"address": "Lipowa 5"`, went out in clear in a text that named no
  other field; so did a British number after "NINO number:".
- "NINO", the name of that number, is no longer masked as a person before it or after "her" and
  "podaj". A person called Nino still is.
- The READMEs say that a number found after its label is masked wherever the text repeats it, also
  where it means something else: after "umowa nr 12/2024", "raport 12/2024" too. This stays as it
  was: the number left in clear would tell what the token hides, and `leaked_tokens` reports it.
- **The READMEs' example of a detector puts your guard first.** After the built-in ones it lost its
  own type once they read a number after "Nr pracownika": `<NR_KLIENTA_1>`, not `<EMPLOYEE_ID_1>`.
- The READMEs give what the rules alone mask in the sample documents as 96%, 182 of 190 values, not
  93%. The tests compare it with the benchmark.
- The READMEs give the lead over Presidio on OpenPII as six points, not five: 3,765 values masked whole
  against 3,456, of 5,255.
- **Two changes of earlier releases were missing from this file.** Since 0.5.0 the gateway answers JSON
  nested deeper than Python parses with a 400, `invalid_json`; it was an unhandled error. Since 0.4.2
  `polanon.gateway.__main__.main`, called with an `environ` of its own, refuses `--workers` with exit
  status 2 when `POLANON_KEY` there is not the one of the process, which the workers read. The command
  itself never meets it.
- `CONTRIBUTING.md` names the two programs some tests need, tesseract and Node.js, and a test compares
  its table of extras with what the tests skip.
- **More places of a surname are read:** `INSERT ... SELECT 'Żółw'`, `= ANY(ARRAY['Żółw'])`,
  `'Żółw' = nazwisko`, `<div>Nazwisko</div><div>Żółw</div>`, and a table without headings whose cells
  have bold, a title or a bullet, `| **dr Szczepan** | **Żółw** |`.
- **A value a formula works out is masked in its code:** `SUBSTITUTE("508-101-12354","-","")`, pieces
  joined by `CHAR(32)` or `T()`, and ones cut inside a word, `"ABC"&"412345"`, `"Jan Kowal"&"ski"`.
- **A PESEL that lost its zero is masked in the result of a tool** under any key, as it is in a text:
  `{"osoba": 2270803624}`. It comes back as a string, with its zero.
- **`leaked_tokens` reads more of what is sent:** bytes, sets, both values of a JSON key written twice,
  a `name` that is a person's, a known phone written "601/234/567", a login with the surname first,
  "wichrowski.jan", and, after its label, a known KRS number without its zeros.
- **An argument of a wrong type is refused where it is given,** with a `TypeError` that says what was
  expected and quotes no value: a mapping with a number or `None` in it, or a list of pairs, and
  `known`, a denylist or an allowlist with anything but texts. They failed deep inside with an
  `AttributeError`; `MaskedTurn` took such a mapping and failed later.
- **`--mapping` and `--report` replace a file in one step.** A full disk left an empty file in place of
  the mapping that restores the conversation. The new file is complete before it takes the place.
- Reading a PDF no longer leaves the `pypdf` logger of the whole program at `ERROR`.
- The `docs` extra declares `lxml`, which it imports.
- `default_guards(denylist=None)` and `turn(known=None)` say to leave the argument out, and a turn or
  masked chunks passed as a mapping say to pass their `.mapping`. They failed with "'NoneType' object
  is not iterable" and "'MaskedTurn' object has no attribute 'get'".
- The rule for a driving licence took quadratic time on a long run of capitals after "kat.": 4 s for
  32 KB.
- "Via GitHub 2.0" is no street, and "Siedziba: kraj POLSKA" no longer masks "kraj".
- The source distribution holds `README.pl.md` and `llms.txt`, which its tests read, and its tests
  no longer look for the workflows, which it does not hold.
- **A release cannot go out untested.** Publishing waited only for the tag, the version and this file
  to agree. It now waits for every job of CI on the tagged commit, which has to be on `main`, and
  uploads the very wheel and sdist those jobs tested: with every extra, on Linux and Windows, with
  Python 3.11, 3.12 and 3.13. CI also runs every week, so a dependency's release that breaks a fresh
  install, as tokenizers 1.0 did, shows before a user meets it.
- **A test CI skips has to be one it is allowed to skip.** The skips of the unpacked sdist were read by
  nobody, those of the arbiter's packages neither, and the wheel's passed whenever the line had
  "tesseract" in it. `.github/skipped.py` lists the reasons, by system; any other stops the job, and
  so the release. The test of a real scan now runs from the wheel and the sdist on Linux; on Windows
  it is still left out.
- **A release stops while this file has entries under `[Unreleased]`.** They would have gone out with it,
  and its notes would not have said so.
- **The core is tried without any extra on every system it supports.** CI installs the wheel and the
  sdist, each in an environment of its own, on Linux and Windows with Python 3.11, 3.12 and 3.13, and
  masks and restores a sentence. Only the wheel was, on Linux with 3.12, and the tests ran with every
  extra installed, which hides a dependency the core should not have. `.github/smoke.py` does the same
  on your machine. The unpacked sdist runs the whole suite, not a list of files.
- **The `pre-commit` hooks check what CI checks.** mypy read only the changed files, so a commit could
  break a module that imports them; it reads the whole package now. The `dev` extra pins ruff and mypy
  to the releases of the hooks, so a new one no longer fails a commit the hooks passed. actionlint
  reads the workflows: `release.yml` runs on a tag alone, so a mistake in it showed during a release.
- **The gateway's image is built with the tools that build the wheel,** pinned by hash. It took the
  newest `build` in the job that may publish the image.
- **spaCy no longer keeps the words of the texts it read.** Its vocabulary held every surname, as
  written, until the process ended, and grew with every text. With spaCy 3.8 or later the words are
  freed once a text is read.
- **Masking takes about a quarter less time with the rules alone,** and a tenth less with spaCy on a
  long text: a rule runs only on a text that holds what every match of it does, and the tables of a
  text are read once for all the guards. What is found is the same.
- **The arbiter's tokenizer no longer keeps the words of the texts it read,** up to 10,000 of them as
  written until the process ended.
- **A phone cut in two after its label, "tel. 500 00", is put together** when the passages come out of
  order; without a label it is not.
- **A long text takes about 240 MB less memory with the spaCy model.** It is read in pieces of 25,000
  characters instead of 100,000, in the same time; a container limited to 512 MB no longer runs out.
- **The last check before a call leaves searches the text once when it finds something,** not once
  for every value: 50 KB against 200 people took seconds.
- **Tables are read faster,** and the rules for foreign companies run only where a text holds a legal
  form.
- **A chat's history is masked five times faster when it comes again with the next call.** The
  rules now remember what they found in a text, as the spaCy model's guard did, by a keyed digest and
  never as written: a call of 60 messages with one new takes 0.7 s where 0.5.2 took 3.3. The gateway remembers with `--rules-only`
  too. **A text read before is now masked some fifteen times faster than a new one, not three to five, so the
  time tells more to whoever shares an `Anonymizer`:** `cache_texts=0` and `--forget-texts` turn both
  memories off.
- **A long text with a no-break space or an escape in it takes a third of the memory:** 200 KB took
  21 MB with the rules alone, and takes 6.4.
- **A short message in a long conversation is masked over twenty times faster with 400 people
  known:** 0.8 ms where 0.5.2 took 22, with the rules alone. The values of a mapping are prepared
  once, not for each text, and a text is searched only for those whose first characters stand in it.
  A long text takes up to a quarter less memory. `leaked_tokens` takes 0.4 ms for each text where
  0.5.2 took 1.9, but some 70 ms for the first one with a new mapping of 400 people, where it took
  4: it looks for the forms of their names too.
- **The rules alone read a contract in a third less time than in 0.5.2, and prose without data in
  half:** a rule runs only on a text that holds what every match of it does, such as a piece of its
  label.
- **A number cut in two is put together when the passages come out of order,** in `index_chunks` and
  `mask_chunks`: a PESEL, a NIP, a REGON, a KRS, a card and an account, not a phone number or a name.
- **A label in bold or a value in backticks no longer hides what it names:** `**Hasło:** Zima2026!`,
  `**PIN**: 4321`, ``Data urodzenia: `12.03.1985` ``. Every rule that reads a label looks right after its
  colon, so in Markdown the password, the PIN, the birth date and the surname went out in clear, with the
  spaCy model too. The marks stay in the text and are no part of the masked value.
- **"Marek Żółw" and "Mikołaj Kozioł" are masked by the rules alone,** with a surname no ending tells.
  The brand, "nowych marek", stays.
- **A value written with codes or lookalike letters is masked:** `jan.kowalski%40firma.example`,
  `Pawe\xb3 Wi\xb6niewski` and an account whose "P" is a Cyrillic letter. A password written so comes
  back exactly as it was, also beside the same one written plainly.
- **Fewer ordinary words and numbers are masked:** the digits inside a hash or a UUID, "10-200 sztuk",
  "rozdział 1.2.3.4", the mask of a subnet and 127.0.0.1, "Mac OS X 10", a pair of sizes, a product's
  code after "SKU" or "EAN", "Pan Młody", "Zakład Pracy", "Umowa Spółki z o.o.", "twierdzenie Bayesa"
  and, with the spaCy model, the countries a Polish text names most.
- **More birth dates and towns are masked:** "urodzeni 12 V i 14 V 1985", "urodzeni między 12 a 14 maja
  1985", "12.03.1985 (ur.)", "On 12 March 1985 Jan Nowak was born", and "Miasto Nowy Sącz" alone on its
  line.
- **"Maja Żółw" is masked by the rules alone:** a first name that is also a word, Maja, Róża or Pola,
  counts as a name beside one of 332 surnames no ending tells. "Maja to imię" and "Pola Formularza" stay.
- **A text with thousands of people is masked in time that grows with it,** not with its square: 2000
  people and then their surnames, 74 KB, took 7 s and take 1.5 s.
- **More ways to write several birth dates are masked:** "urodzeni w dniach 12 i 14 maja 1985", "urodzeni:
  Anna – 12.03.1985, Jan – 14.05.1987", "a także", "/", "&", a list with letters, and "12.03.1985 na
  świat przyszła Anna".
- **More of SQL, markup and sentences about a password are read:** `INSERT` without `INTO`, `VALUE`,
  comments between the rows, `= lower('...')`, `&lt;pole nazwa="nazwisko"&gt;`, "Hasło do konta – ...", and
  a password on the line after "brzmi:".
- **JSON in the text blocks of a tool's result stays JSON,** the shape MCP returns. A masked number in it
  had no quotes.
- `leaked_tokens` finds a known phone written with dots, `unknown_tokens` reports `<OSOBA:1>` and
  `<OSOBA nr: 1>`, and the gateway takes the operator's key out where JSON inside JSON or a page of HTML
  writes it.
- **The operator's key does not come back in an answer that calls itself no error,** `{"detail": "bad key
  ..."}` with status 200, in a header of it, or written as an address has it, with `%2F`. A key shorter
  than 16 characters or without a digit is looked for in errors only.
- **A value a formula puts together is masked in its code:** `"508"&"101"&"12354"`, also with
  `CONCATENATE`, `CONCAT` and `TEXTJOIN`.
- **A town in a form without a colon is masked,** "Miasto Radom" on a line of its own or beside another
  field of a person. "Miasto Radom ogłosiło przetarg" is an office, and stays.
- **A text masked again with its own mapping comes out the same.** "Nowak" before "ANNĄ NOWAK" and
  "Anna Nowak" was `<OSOBA_1:nazwisko>` the first time and a person of its own the second.
- **A PESEL that lost the zeros in front is masked in any text,** a text file, a DOCX and a PDF
  included: "PESEL 2270803624", under "PESEL" in a pasted table, and without the word where ten digits
  give a birth in 2000-2009, are no NIP and nothing names them otherwise. **About one other ten-digit
  number in 350 is masked with them.** A stable token is one with the zeros and without.
- **`leaked_tokens` and `mask_known_values` find a known number written shorter:** a phone without its
  +48, an account or a NIP without its PL, a PESEL without its zeros, and the login "jan.kowalski" of a
  known Jan Kowalski. The masking finds the same, so the gateway refuses nothing it would have sent.
- **`<OSOBA1>`, `<OSOBĄ_1>` and `<Osoba nr 1>` are reported** by `unknown_tokens` and `sweep`, and "Panie
  Janku" is no news to `sweep` where the conversation holds Jan Kowalski.
- **A number of more than 4300 digits raises `MaskingUnavailableError`,** not `ValueError`, in `mask_data`,
  `mask_messages` and `leaked_tokens`.
- **A tool's JSON after a byte order mark stays JSON.** It was masked as plain text, and a masked number
  in it had no quotes. The mark is left out.
- **A value named by XML, HTML or SQL is masked:** `<nazwisko>Lis</nazwisko>`,
  `<pole nazwa="nazwisko">Lis</pole>`, `<td>KRS</td><td>0000123456</td>`, `<b>Nazwisko:</b> Lis`,
  `INSERT INTO k (nazwisko) VALUES ('Lis')` and `nazwisko LIKE 'Lis%'`. So is one under an attribute
  that names it in the `customXml` of a DOCX.
- **Rarer ways to name a value in markup and SQL are read:** a tag that never closes, `<nazwisko>Lis`; an
  `id`, `<span id="nazwisko">Lis</span>`; tags inside a string of JSON; an `INSERT` without columns,
  which takes them from the `CREATE TABLE` in the same text; `SELECT 'Lis' AS nazwisko`; and a surname
  beside a first name in the cells of HTML or the rows of such an `INSERT`. So are the rows of
  `COPY k (nazwisko) FROM stdin`, as `pg_dump` writes them, and `CAST('Lis' AS TEXT) AS nazwisko`.
- **An entity of HTML in a value no longer hides it:** `Wi&#347;niewska`, `601&nbsp;234&nbsp;567` and
  `jan&#64;example.com` are masked, and so are those with `&thinsp;`, `&#8239;`, `&shy;`, `&ndash;`,
  `&commat;` or `&period;`. Restoring writes the entities back.
- **JSON and SQL written with entities are read as JSON and SQL.** `{&quot;nazwisko&quot;:&quot;Żółw&quot;}`,
  as a page holds its data in an attribute, sent the surname and a password beside it in the clear.
  Quotes, colons, slashes and brackets written as `&quot;`, `&#39;`, `&#58;`, `&#x2F;` or `&#40;` are
  read now, and so is JSON in a link, `%7B%22nazwisko%22%3A...`.
- The rows of a `COPY` in CSV or with a delimiter of its own, and of `\copy`, are read by their columns.
- **A password with spaces in Polish quotes is masked whole:** of "Hasło: „zimowy sen”" only the first
  word was. In quotes a password of plain words is masked after a longer sentence too.
- **A password of one word without a digit is masked where a sentence gives it:** "Hasło tymczasowe do
  konta brzmi: ...", "Hasłem do panelu jest ...". In "brzmi następująco: ..." the word before the password
  was masked with it.
- **A password a longer sentence gives is masked:** "Hasło tymczasowe do konta brzmi: ...", "Hasło
  (tymczasowe): ...", "Password for the account is: ...".
- **A tag beside a password is no longer taken for it.** In `<b>Hasło:</b> Zima2026!` the `</b>` was
  masked and the password went out in clear.
- **A surname in the cell beside a first name is masked in a table without headings:** "Żółw" in
  "| Szczepan | Żółw |" and "Szczepan;Żółw;600". A heading, a list of towns, departments and trades,
  and the other cells of the column tell it from a town or a department. The lists hold every Polish
  town of one word, things, papers and remarks, but for those many people bear as a surname. **A word
  that is on none is masked too,** "| Szczepan | Laptop |", where there is no heading.
- **A birth date before the words that name it is masked,** "W dniu 12.03.1985 r. urodził się Jan",
  and so is every date of a list: "urodzeni 12.03.1985 i 14.05.1987", "Daty urodzenia: ..." and the
  lines with bullets under "Data urodzenia:". Days that share a month or a year, "urodzeni 12 i 14
  maja 1985", are masked as one value.
- **More forms of a masked person's surname are masked:** "Białej" after "Anna Biała", "Nowakowej"
  after "Nowakowa", and the family: "u Wężów", "Wężowie", "Kowalscy", "zaprosiliśmy Sokołów",
  "Sokołów nie było". "Odwiedziliśmy Sokołów" and "w Kurowie" stay, where a town reads the same.
  "DLA MARKA KOZŁA" is Marek, not a brand.
- **The same data written another way is masked:** a surname's form at the end of a line, a value on
  the line under its label, "seria i nr:", "data ur:", "12-go marca 1985", a birth date in three cells
  or in `DATEVALUE("12.03.1985")`, indented `customXml`, and numpy arrays and dates in Haystack's `meta`.
- **JSON in a fenced block of an answer stays JSON** when a value with a quote is put back into it.
- The gateway no longer closes a connection between two calls of a client that keeps using it.
- **The time an answer of the gateway takes no longer tells one client what another sent.** What the
  spaCy model found in a text was remembered for all: 5.5 ms for a text somebody had sent, 11.5 ms
  for a new one. It is remembered for each client apart, and under a digest with a key, where a plain
  SHA-256 of a PESEL could be undone.
- **Half an emoji in a value no longer stops a key file, a mapping, a report or a stable token.** The
  `UnicodeEncodeError` it raised held the whole value or the whole mapping.
- **`save_mapping` through a symbolic link replaces the file it points to.** It replaced the link, and
  the file kept the old mapping under the old password.
- **A PESEL that lost its zero is masked in CSV and JSON files,** as in a workbook, and in the `meta`
  of a Haystack document, where one kept as `Decimal`, bytes or a number of numpy is masked too. Ten
  digits that would be born after 2099, such as a moment in seconds, are no PESEL.
- **A number written one digit in a box is one value.** In a table of a DOCX, a workbook or a CSV file
  the digits went out one by one. The token goes into the first box and the others are emptied.
- **The cells an array formula fills hold nothing worked out from a masked cell.** `=RIGHT(A1:A2,4)`
  left "owak" in the cell under its own.
- **More small files that ask for much are refused:** a worksheet kept in `xl/media/`, and a long
  formula that thousands of cells share.
- **A formula that names a range of sheets of another workbook stays one Excel reads.** With a name
  masked in it, `[1]Kowalski:Nowak!B2` was written with its quote after the `[1]`.
- **More of an Office file is read:** a birth date in the code of a formula, a number spelled in a
  number format or as `_x0035_`, a value that the name of its element in custom XML names, a long
  number in an attribute for a size, and the name of a picture. A DTD is refused in any part and
  encoding, and a workbook that loses its shapes says so in the log.
- **A JSON file with a record in every line stays JSON,** each number that is masked a string.
- **A field of a call is masked in any shape and place.** An object in `arguments`, `output` or
  `content` of a Responses API item, a text in `reasoning.content`, `instructions` as a list, `prompt` as
  a text, and a field with a known name in a block that does not have it, such as `output` beside a
  `text`, went to the provider in clear.
- **A client that leaves stops a call without a stream too,** and one that left while it waited is
  not masked.
- **The operator's key does not come back in an error with status 200,** in an `event: error`, in a
  list `errors` or written with JSON's escapes. A client's key in `OpenAI-Api-Key` or
  `Anthropic-Api-Key` stays at a gateway that has a key of its own.
- **The gateway answers in JSON where it failed with an unhandled error:** for a header in Polish and
  a provider's JSON nested too deeply. A path with `%0A` cannot write a line of its own in the log.
- **`reasoning_details`, the input of custom tools, an event in several `data:` lines and plain JSON
  sent for a stream are restored,** and a value with a quotation mark keeps a JSON answer valid.
- **The Docker image's health check asks the port given with `--port`.** The image fixes the version of
  the spaCy model, and the Open WebUI stack runs the gateway read-only, without capabilities and
  with a memory limit.
- **A surname's case masked once is masked in the whole text.** "Wróbla" in "aneks dla Wróbla" was
  masked and went out in "Temat: Oferta Wróbla" two lines below, though the mapping held it, and so
  did "Wróbla" right after a masked name. `anonymize`, `turn.mask` and `mask_chunks` place what a
  form added once more, as `mask_messages` did.
- **`leaked_tokens` and `mask_known_values` find a known person's surname alone,** its cases, a login
  made of it and a profile's handle, as the masking does. "Dzwonił pan Kowalski" passed the
  gateway's last check after "Jan Kowalski" was masked.
- **The tool loop of the README masks the results of one request together.** Masked one by one, a
  surname in the first result went out when only the second told it was a name.
- **A tool's odd JSON is sent as it was or refused.** Half an emoji, `"\ud83d"`, gave text no request
  could carry, and an unhandled error in the gateway; `1e999` became `Infinity`, `1.50` became `1.5`,
  and JSON nested thousands of levels deep raised `RecursionError`, now `MaskingUnavailableError`.
- **A value with a quotation mark no longer breaks the JSON it is restored into.** `turn.restore` and
  `turn.restore_data` escape it in a text that is JSON, also in a JSON text inside another, and
  `stream_restorer` of a turn and of `Anonymizer` takes `escape`. A value masked out of a text that
  is JSON is held as the text wrote it, `\u0141ukasz` or `\"Wichura\"`, and is read before it is
  escaped, in the gateway's tool arguments as well. The JSON restored holds the same values; a
  string a value went back into may be written another way, `Ł` for `\u0141`.
- **`sweep` no longer reports the conversation's own data:** "Panie Janie", "J. Kowalski", a phone
  without its +48, an account without its PL, a birth date written another way.
- **A token the model bent is reported.** `<osoba_1>`, `<OSOBA 1>`, `&lt;OSOBA_1&gt;` or `OSOBA_1` stayed
  in the answer and nothing said so; `unknown_tokens` and `sweep` list it. A long number in a token
  nobody handed out, `<PESEL_44051401359>`, is left out of the report.
- **Threads that share a turn give two people two tokens.** The README and `Anonymizer` now say that
  the calls of one conversation go one after another.
- **`unknown_blocks="drop"` leaves out a message with nothing left in it,** which the APIs refuse, and
  what `default` returns goes through `default` again.
- **A stream restores what the whole text does.** A token with more than 21 characters after its
  number came back in one and not in the other, and a restorer taken before the masking left a
  token longer than 32 characters.
- **A field the gateway does not know in a block of a chat message is masked with the note about
  tokens on too.** The note was added to the messages from before it was masked, and the last check
  refused the call.
- **"Aa-Aa-Aa-..." is read in linear time,** 16 KB of it in under 0.2 s instead of 2.3 s.
- **Passages of 16 to 39 characters cut by length leave no piece of a number in the index.**
- **A value is read under the name of its field.** A rule looked for its label right before the
  value, so `{"lastName": "Lis"}`, `krs=0000123456`, "| Ulica | Lipowa 5 |" and the columns of a CSV
  file sent surnames, towns, streets, KRS numbers, registrations, ID cards and numbers with a typo
  in clear, and so did a `MaskedTurn` given a record. The same goes for "PESEL klienta:".
- **A birth date is found after "urodzonego", "urodziła się", "Data i miejsce urodzenia:" and
  "urodzony w Radomiu",** written `12.03.85`, `12 III 1985`, `1985/03/12` or in capitals, and under a
  heading that is wrapped in its cell, merged over two columns or alone in its table.
- **An ID card "serii ABC nr 123456", an address after "Adres zamieszkania:", after its town, in
  lowercase or in a block of flats** are masked, the house number too.
- **A labelled number is masked whatever parts its groups:** a dot, a slash, an em dash, a tab or a
  line break, when its check digit holds. So are phones written "22/123-45-67" and "601.234.567", and
  an IBAN, an ID card, an IP or a street address glued to a word with "_".
- **More of a surname's cases are masked:** "Dęba" after "Dąb", "Marca" after "Marzec", "Białemu"
  after "Biały", and in a line of capitals every case, "UMOWA DLA SZCZEPANA ŻÓŁWIA Z RADOMIA".
- **Keys of npm, Hugging Face, Azure and temporary AWS keys, the password of `curl -u`, "Hasło do
  poczty to ..." and the code of a BLIK payment** are masked as secrets.
- **A DOCX file saved as a "Strict Open XML Document" is refused, not copied unmasked.** Word
  names the elements of such a file in another namespace, so `mask_file` found no text in it and
  wrote a copy with everything in clear, an empty mapping and no error. It now raises
  `UnsupportedFileError` with `unreadable`, as `extract_text` did, also for a file with one such
  part or with no body. So does a file whose header, footer or notes are not marked as such, and a
  workbook saved as a "Strict Open XML Spreadsheet", whose copy was empty.
- **The label of coordinates is read in linear time.** `gps(geograficzn1` written 22 times, 352
  characters, took 5 s to mask and twice as long with every further repeat, and the gateway
  answered no one meanwhile. A pair glued to its label, "współrzędne geograficzne50,0413 21,9990",
  also no longer leaves its first digit in clear.
- **A label before a long run of spaces or blank lines is read in linear time.** "Contact" and 4 KB
  of spaces took 4 s to mask, and a table padded with spaces, as text from a PDF is, 1.5 s for 200
  rows. The same goes for a long run of backslashes and of "Dr Dr Dr ...". What is masked does not
  change.
- **A short message in a long conversation is masked four times faster.** The form of every person of
  the mapping was worked out again for each text: a sentence of 70 characters took 22 ms beside 400
  people and takes 6 ms, and a conversation of 200 messages that each name a person 1.8 s, not 4.2.
- **A streamed event with U+2028, U+2029 or U+0085 in it is not cut in two.** Its client got broken
  JSON and a token in place of the value. The gateway now sends the three as escapes.
- **The gateway's last check runs in a thread,** so a long request holds up the streams of other
  calls a third as long.
- **An amount is no phone number.** Nine digits before a currency, "osób", "mieszkańców" or "sztuk",
  such as "123 456 789 zł", stay as written, unless a phone label or a country code stands before
  them, a number after them or a tab, the next column of a table, between them and the currency.
- **`password: None`, `token: string` and "Hasło: minimum 8 znaków" hold no password.** The word was
  masked as one, there and in the rest of the conversation. So was a read of the environment,
  `password = os.environ["DB_PASSWORD"]`. In quotes, `password: "None"`, it still is, and so is
  the password such a read falls back on, `os.getenv("DB_PASSWORD", "Zima2026!")`.
- **`enabled_entities` reads types in any letter case, by their tokens' labels and between
  semicolons,** and raises `ValueError` for a list that names no type. "person,pesel" gave an empty
  set, and an `Anonymizer` that masked nothing without a word.
- **`Anonymizer` takes its guards from a generator too.** It read one to check it and then had no
  guards left, so nothing was masked.
- **The gateway masks the fields it does not know.** `documents` of a RAG call, a tool's
  `input_examples` or `user_location`, `stop`, `prompt_cache_key`, a custom tool's description and
  any field an API adds went to the provider as they came, with nothing in the log. They are now
  masked as data, also inside a message, a block of it, a tool call or `response_format`, and only
  a listed setting of the model or of a tool passes, such as `provider`, the address and headers of
  an MCP server or `guided_regex`. The citations (`annotations`) of an earlier chat
  answer are left out, as the Responses API's were.
- **Every text of `reasoning_details` is masked,** not only `text` and `summary`, also by
  `mask_messages`.
- **A birth date a database returned as an object is masked.** `mask_data(row, default=str)`, the
  way the README masks a tool's result, sent `{"data_urodzenia": date(1985, 3, 12)}` with the date
  in clear, though the same date as a text had a token: the key was read before `default` made the
  object a text. So was a list of birth dates, a date under a longer key,
  `data_urodzenia_klienta` or `patientBirthDate`, and one kept as 19850312.
- **A password or an API key under a quoted key is masked.** `"password": "Zima2026!"`,
  `{'haslo': '...'}`, `"api_key": "..."` and the same inside a JSON text went out in clear, since
  the rule wanted the colon right after the word. In a turn and in the gateway, where a tool's JSON
  is masked value by value, the key is now read with the value, however it is written: `"HASŁO"`,
  `"db_pass"`, `"password": {"value": "..."}`, a list of passwords. `null`, `"string"`, `"****"`,
  `"${VARIABLE}"` and keys such as `password_changed_at` or `next_page_token` stay.
- **A PESEL, a NIP or a phone kept as a number is masked.** `{"pesel": 44051401359}` in a tool's
  result left the turn and the gateway as it came, also when the same PESEL had a token already,
  and `leaked_tokens` reported nothing. A number is now masked when it is a PESEL, when its key
  names an identifier or when the turn already hides it, in any spelling, "(+48) 601 234 567" or
  "0048 601 234 567", and the last check reads numbers too. The
  token is a string, so the number comes back as one. Amounts, timestamps and ids stay numbers.
- **`GET /v1/models/../files` no longer reaches the provider.** Any path after `/v1/models/` was put
  into the provider's address, so a client of the gateway could read whatever the operator's key
  opens there with a GET, a file someone else uploaded say. A path with `.`, `..`, an empty segment,
  an escape, `?` or `#` in it is now answered with a 404 and nothing is sent; a model's id with
  slashes still works.
- **The gateway keeps no cookie of the provider.** One set in the answer to one client went out with
  the calls of every other, so the provider took them for one session. It does not go back to the
  client either, whose cookies never went on.
- **A password in `--upstream` is never logged.** Given `https://user:password@host/v1`, the gateway
  wrote it to its log with every call, and to the line it prints when it starts. It is still sent to
  the provider, as basic authentication, and is in no address the gateway shows.
- **The gateway passes on only the headers a provider's API reads.** Any header it did not know went
  to the provider in clear, `X-Forwarded-For` and `X-Real-IP` of a proxy and `X-User-Email` of a
  chat among them, and so did a client's key in `api-key` or `x-goog-api-key` beside
  `POLANON_GATEWAY_KEY`, and headers of the client's own connection. The README lists those that go
  on. **A tool whose provider needs another one now needs `--pass-header NAME`**
  (`GatewayConfig.pass_headers`), such as `--pass-header Helicone-Auth`. Headers of the provider's
  connection, such as `Upgrade`, no longer come back.
- **A gateway without a key does not answer under a domain's name.** A web page that points its own
  domain at `127.0.0.1` (DNS rebinding) sends no `Origin` with a GET, so it could read the list of
  models with the operator's key. Without `POLANON_GATEWAY_KEY` a call is now refused with
  `403 host_not_allowed` unless its `Host` is an IP address, `localhost`, a name without a dot or
  one in `.localhost` or `.internal`. **A reverse proxy that passes its own domain on in `Host`
  needs the key**, or `Host` rewritten. `/health` answers under any name, and the extension API
  with its token does too.
- **A client that goes away stops the answer it was streamed.** The gateway read the provider's
  stream to its end, and the operator paid for all of it. It now closes the provider's connection,
  before the first event too, and logs the call as 499.
- **The arguments of a streamed `function_call` are restored.** A tool still on `functions`, the
  form before `tools`, got `<OSOBA_1>` in place of the person when it streamed the answer.
- **A provider's error that quotes the operator's key comes back without it.** `Incorrect API key
  provided: ...` gave a client of the gateway the key in `POLANON_UPSTREAM_KEY`. The gateway writes
  `***` in its place, in an error's body, its headers and an error inside a stream.
- **A birth date under a heading is masked.** In a table whose cells are tabs apart, which is how
  `extract_text` reads a workbook or a CSV file, "Data urodzenia" stands rows above its dates, and
  they went out in clear. The dates of such a column are now birth dates, also as `12.03.85` and
  `1985/03/12`, up to a blank line or a heading of other dates in the same column.
- **A small Office file that fills the memory is refused.** One merged range over a whole sheet, 5 KB,
  or a DOCX table cell a billion columns wide took all the memory there was, and one long string
  that a thousand cells point to, 10 KB, came to 100 million characters to mask. Such a file now
  raises `UnsupportedFileError` with `unpacks_too_large`, unread. The README gives the limits;
  **a real workbook of over a million cells, or a file of over 20 million characters, is refused by
  them too.** `extract_text` with its `max_chars` still reads the beginning of the latter.
- **A PESEL in a cell formatted as a date is not printed in a warning.** openpyxl quoted the number to
  stderr, and to the log of an application that captures warnings. Such a cell reads as `#VALUE!`,
  in the masked copy too, as before.
- **A workbook's numbers and dates are read as Excel shows them.** A birth date in a date cell stayed
  in the masked copy, and so did the PESEL of anyone born in 2000-2009 when it was kept as a number:
  the number loses its zero, and ten digits are no PESEL. `extract_text` let the PESEL out as well.
  A number now gets the zeros and separators of its format, `00000000000` or `00-000`, and a PESEL
  its zero in any format. `extract_text` writes a date as `1985-03-12`, without ` 00:00:00`.
- **A masked workbook keeps the results of its formulas,** which a program that reads the copy,
  `extract_text` too, found empty. A result worked out from a masked cell, through other formulas
  too, is still left out unless it is a token: `=RIGHT(A1,4)` holds a piece of what A1 no longer
  does. The name a table keeps of each column now follows the masked heading, where it kept the
  original in clear.
- **A masked JSON file is still JSON.** `{"pesel": 44051401359}` became `{"pesel": <PESEL_1>}`, which
  no program reads. The token of a number is now a string.
- **A PDF with half an emoji in its text is refused with `MaskingUnavailableError`,** not with a bare
  `UnicodeEncodeError` that carried the text.
- **A value a splitter cut in two is masked in both passages.** Cut every 500 characters, a document
  left the end of a PESEL or of a surname, "2529245" or "owska", in the index. `index_chunks` and
  `mask_chunks` now lay passages that overlap over each other, and join those of one length where a
  value is recognised across the cut. Each piece gets the token of the whole value. A name or an
  address is put together so only where the document has it whole in another place: rows of a table
  have one length too, and the name that ends one and the word that begins the next are no name.
  Passages cut without an overlap take about twice as long to mask.
- **The Haystack masker reads a value of `meta` under the name of its field.** `{"nazwisko":
  "Wichrowski"}` and `{"data_urodzenia": "1985-03-12"}` went to the document store in clear, and so
  did a `Path`. They are masked, and so are a number and a date whose field says that they identify
  somebody. **`{"pesel": 44051401359}` is now stored as a token, which is a string,** and restored as
  one; other numbers and dates stay.
- **Masked text that names a person in lowercase can be indexed again.** The store kept "Wichrowski"
  for a "wichrowski" masked as a known value, took the two for a collision and refused the text.
- **Two Haystack documents that mask to one text are both stored.** "Dzwonił Jan Kowalski." and
  "Dzwonił Jana Kowalskiego." got one `id`, as did two `id`s that named one person, and a writer kept
  one document. In one batch, one of them now gets a keyed fingerprint for its `id`.
- **`polanon[ocr]` asks for pytesseract 0.3.9 or newer.** It allowed 0.3.0. Releases before 0.3.7
  cannot list tesseract's languages, so scans were refused as if OCR were not installed, and those
  before 0.3.9 do not import on Python 3.12 and newer without setuptools.
- The README's link to `deploy/open-webui` works on PyPI too.

## [0.5.2] - 2026-12-20

A patch release with fixes to what 0.5.1 masks, found in the text of a CV: an address took the
start of the next sentence, or of the next line, behind its token, a house number after the
street in a form's field went out as written, and with the list of well-known names a programming
language in a Polish case was masked as a place or a person. The `arbiter` extra also installs
again a `tokenizers` it can read with. No type is new and the tokens are those of 0.5.1. On
OpenPII's test part one value more, a house number, is masked whole in every configuration:
3,765 of 5,255 with `pl_core_news_md`, 4,032 with the arbiter and 4,969 with the arbiter and
its judge, with the false alarms 0.5.1 had, 299, 256 and 256. KPWr, the streets of TERYT, the 13
sample documents and the agent's calls score as in 0.5.1.

### Fixed

- **An address ends at the dot that ends its sentence.** "mieszkam przy ul. Lipowej 5. Od 5 lat
  pracuję jako księgowy" went out as "mieszkam przy <ADRES_1> lat pracuję jako księgowy", with
  "ul. Lipowej 5. Od 5" behind the token: the start of the next sentence was masked with the
  address, and the model never read it. The rule that reads a number with a dot in a street's
  name, "ul. 83. Pułku Strzelców", took the house number and its full stop for such a number,
  the capitalised word after it for the next word of the name, and the first number of the next
  sentence for the house number: "Od 2019 roku", "Mam 2 dzieci", "W 2019 roku", "Na 3 piętrze".
  A number with a dot now belongs to a street's name only before a word such a number counts:
  a military unit, with its adjective if any, or a month, which is what GUS's TERYT register has
  there: "ul. 83. Pułku Strzelców 7", "ul. Żołnierzy 8. Dywizji 5", "rondo 58. Lotniczego Pułku
  Szkolnego 3", "ul. Ofiar 13. Grudnia 5". The dot of a flat number is read as before, "ul.
  Lipowa 5 m. 3", "ul. Lipowa 5 lok. 2". Every street of the register, written with a house
  number in the benchmark's three ways, is masked as it was, and with a sentence after it none
  of those 151,536 addresses runs on into the sentence, where 40,787 did. No address changes in
  the 9,290 Polish texts of OpenPII's validation split or in KPWr, and the 13 sample documents
  score as they did.
- **An address ends where its line ends.** A CV has the address on a line of its own, and "ul.
  Lipowa 5" with "Od 2019 roku pracuję" on the next line went out as one address that ran on to
  the "2019". With "PESEL 44051401359" on the next line the whole PESEL was masked as part of
  the address, with "Tel 600 100 200" the first group of the phone number, and with "Kraków
  30-001" the town and the first two digits of the postcode. Here the house number was read as
  the day number of a name such as "3 Maja", the first word of the next line as the next word
  of the name, and the number after it as the house number. A day number that ends its line now
  belongs to the name only before the words a number counts, the same units and months as
  above, so a name a PDF breaks after its number is still read whole: "ul. Konstytucji 3" and
  "Maja 5" on the next line. On one line nothing changes. Of the register's 151,536 addresses
  with a line of text after them, none runs on into that line, where 67,306 did.
- **A house number after the street in a form's field is masked with it.** "Ulica: Lipowa 5"
  went out as "Ulica: <ADRES_1> 5": the field's rule read the street's name and stopped, and
  the number was masked only in a field of its own, "Numer domu: 5". It is read with the street
  now, with a flat number or "nr" if any: "Ulica: Lipowa 5A/3", "Ulica: Lipowa nr 5", "street:
  Lipowa 5". A number that runs on into a dotted one, "Ulica: Lipowa 5.2.1", is none. In the
  9,290 Polish texts of OpenPII's validation split eight streets gain their house number and
  nothing masked before goes out; on the 1,000 texts of the benchmark's test part one more
  value is masked whole in every configuration measured, 3,765 of 5,255 with `pl_core_news_md`
  where 0.5.1 had 3,764, with the same 299 spans outside the annotations. KPWr, the 13 sample
  documents and the agent's calls score as they did.
- **A programming language or a programmer's tool in a Polish case goes out as written.** With
  the spaCy model and the list of well-known names, as the gateway uses them, "Bibliotekę
  napisałem w Pythonie" went out as "w <MIEJSCE_1>", "dzięki Pythonowi" as "dzięki <OSOBA_1>",
  and so did "w Ruście", "w Djangu", "w Reakcie", "w Bashu", "w Postgresie", "na Kubernetesie"
  and "w PyTorchu": the model reads a declined foreign name as a place, a person or a company,
  and none of them was on the list. `WELL_KNOWN_NAMES` now holds 74 names of languages,
  frameworks, databases and tools, Python, Java, JavaScript, Rust, Django, React, PostgreSQL,
  Git, Kubernetes and AWS among them. Left out are those that name a person or a place in
  Poland in one of their forms: Kotlin is a village near Jarocin, Ruby, Pascal, Haskell and
  Julia are first names, Kafka and Jenkins surnames, "Perla" is a woman's name and "Fedora" the
  genitive of Fedor. A town in the same sentence is masked as before, "Programuję w Pythonie w
  <MIEJSCE_1>", and so is a person the name guard finds, "pan Python" or "Jan Rust". Without the
  list nothing changes.
- **An allowed name matches the forms a thing's name has.** `Allowlist` declined a name as a
  man's first name is declined, so "na Linuxie" stayed readable and "na Linuksie" was masked.
  A name in "-x" is now read with "ks" too ("Linuksa", "Wiksie", "Nginksie"), a name in "-o"
  after a consonant is declined ("Djanga", "Djangu", "Trellem"), a masculine name has its
  genitive in "-u" ("JavaScriptu") and "React" its "Reakcie", and of a name of several words the
  last one is declined: "do Home Assistanta" went out as "do <MIEJSCE_1>" and "z Hugging Face'a"
  as "z <OSOBA_1>". This holds for a caller's own names as well. The 13 sample documents and the
  agent's calls score as in 0.5.1, in every mode.
- **The `arbiter` extra installs a `tokenizers` the arbiter can read with.** `tokenizers` 1.0.0,
  out on 15 December 2026, no longer has the calls polanon reads FastPDN's tokenizer with, and
  `pip install "polanon[arbiter]"` took it, the extra asking only for 0.19 or later. The checks
  `default_guards(arbiter=True)` makes at the start passed, the package being there, and masking
  the first text failed with "'tokenizers.Tokenizer' object has no attribute
  'enable_truncation'"; the gateway's `--arbiter` builds the same guards. The extra now asks for
  `tokenizers>=0.19,<1`. An installation made before that day has an older `tokenizers` and
  reads as it did; one made since is mended by this release or by `pip install "tokenizers<1"`.

## [0.5.1] - 2026-12-15

A patch release with three fixes to what 0.5.0 masks, each found after it went out: a parcel's
number after "na działce" and "działek" went out as written, a court named in Polish quotation
marks went out as two companies, and with the spaCy model the label "KW" before a land register's
number went out as a company. No type is new and the tokens are those of 0.5.0; with stable
tokens, a name that 0.5.0 masked together with its quotation marks now has the token of the name
alone. On OpenPII's test part polanon masks what it masked, 3,764 of 5,255 values whole with
`pl_core_news_md`, 4,031 with the arbiter and 4,968 with the arbiter and its judge, with fewer
false alarms, since a label is no longer masked with its value: 299, 256 and 256, where 0.5.0 had
305, 262 and 276. KPWr, the 13 sample documents and the agent's calls score as in 0.5.0.

### Fixed

- **A parcel's number is masked after "działce" and "działek".** "Dom stoi na działce nr 123/4",
  "na działce 123/4", "na działce ewidencyjnej nr 123/4" and "sprzedaż działek nr 12/3 i 12/4"
  went out as written. The recognizer read the word as "działk" and an ending, and two of its
  forms have no "k" after the "ł": "działce", the dative and the locative, and "działek", the
  genitive of the plural. Both are read now, typed without the Polish letter too, "na dzialce nr
  123/4", and in the reversed order, "numery działek 45/6 i 45/7". What makes a number a parcel's
  is as in 0.5.0: the word for a number before it, or a slash in a number right after the word.
  A bare number is none, so "na działce 1200 m2", "na działce stoi 5 domów" and "z 20 działek 12
  jest zabudowanych" stay as written.
- **A parcel's number is masked in more of the ways it is written.** With the register next to
  the word for a number or to the word "działka": "działka o numerze ewidencyjnym 123/4",
  "działka nr ew. 123/4", "nr ewid.", "nr geod.", "na działce ew. nr 245", "działka oznaczona w
  ewidencji gruntów numerem 123/4". After more of the words that describe a parcel: "działka
  niezabudowana nr 123/4", "sąsiednia", "rekreacyjna", "inwestycyjna", "drogowa", "ogrodowa",
  "gminna". After a colon and in a bracket: "Działka: 123/4", "Działka: nr 123/4", "działka (nr
  123/4)". After the abbreviation with the register or without its dot, "dz. ewid. nr 123/4",
  "dz. nr ew. 123/4", "dz nr 123/4", and in the reversed order with the register, "numer
  ewidencyjny działki: 245", "nr ewid. działki: 123/4". And every number of a list, where 0.5.0
  took the first: "na działkach 12/3, 12/4 i 15/1", each with its slash, "działki nr 12/3, nr
  12/4 i nr 15/1", "między działkami 245/3 a 245/4" and, in capitals, "DZIAŁEK NR 12/3 I 12/4".
  Of the 40,414 texts kept for the benchmarks three are masked otherwise than by 0.5.0, each at
  a parcel's number in a public notice: "działce ew. nr" twice, "na działkach o nr geodezyjnym"
  once. OpenPII, KPWr, the 13 sample documents and the agent's calls score as they did.
- **What follows a parcel's number is not taken for one more parcel.** In "Działka nr 123/4,
  1500 m2, cena 250 000 zł" 0.5.0 read "1500" as the second parcel of a list, and in "pow. dz.
  800 m2" it read the area as a parcel. A masked value is masked wherever it appears again, so
  every "1500" and "800" further on went with them. A number that no word for a number
  announces, which is every number of a list but its first and a number right after "działka"
  or "dz.", is now read for what else it may be: an area ("1500 m2", "800 mkw"), an amount
  ("250 000 zł", "250 tys."), a year with its word ("2024 r."), a date with slashes
  ("15/03/2024"), a share ("1/2 udziału", "udział w działce 1/2"), a part of a hectare ("działka
  1/2 ha") and, alone after the word, "24/7" and "50/50". The number right after "nr", "numer"
  or "ozn." is a parcel's whatever follows it, as it was, and so is a number with a slash that
  is no part of a whole: "działka 123/4 567 m2".
- **A court, a prosecutor's office or a public authority named in quotation marks stays
  readable.** The Polish model reads a quotation mark as a letter of the name next to it: of
  "Pismo kieruję do sądu „Sąd Rejonowy, I Wydział Cywilny”." it found "„Sąd Rejonowy" and "I
  Wydział Cywilny”", each one character past the court's name, so the court went out as
  "<FIRMA_1>, <FIRMA_2>", and as "„Sąd Rejonowy, <FIRMA_1>" where the model found the department
  alone. The marks around a name, „…”, »…«, ‚…’ and the ways other languages and a keyboard write
  them, are now left out of what a guard found once the guard, its ML filter and the arbiter are
  done, so the name is read as it is without them: both sentences go out as written, the town of
  a quoted name is still masked as a place, "„Sądu Rejonowego w <MIEJSCE_1>, I Wydział Cywilny”",
  and with `institutions="masked"` the court is masked as one without the marks is, "„<FIRMA_1>,
  <FIRMA_2>”". A name in straight quotes was readable already, and so was one without any.
- **No quotation mark around a name goes into its token, and the name is masked where it stands
  without the marks too.** A value kept with its marks is another value than the name: of
  "Fakturę wystawiła firma „Zorzabud”. Zorzabud nie odpowiada na wezwania." the model found
  "„Zorzabud”", which went out as "<FIRMA_1>", and the "Zorzabud" after it went to the model as
  written. Both go out as "<FIRMA_1>" now, and the marks stay in the text, "„<FIRMA_1>”", so the
  answer restores to what was written. This holds for a person, an organisation, a place and the
  judge's context, from every guard, a custom one too, and for a finding the judge quotes with
  its marks. A mark stays in a name only with the one it pairs with: "Spółdzielnia Mieszkaniowa
  „Zorza”" and "„ABC” Sp. z o.o." are masked whole, as registers write them. An identifier, an
  address or a secret is masked as its guard found it, and what the denylist names or a mapping
  already holds letter for letter, as before. With stable tokens a quoted name gets the token it
  has without the marks. With the arbiter the same sentences went out worse, "Wyrok wydał
  <FIRMA_1>”." with the opening mark in the token and the closing one left behind; they go out
  the same way now.
- **A party of a contract defined in quotation marks is not masked as a company.** "zwany dalej
  „Wykonawcą”" went out as "zwany dalej <FIRMA_1>": the spaCy guard drops the parties of a
  contract, the labels of a form and a lowercase adjective that the model takes for names, and
  it read none of them through the marks. It does now, so "„Wykonawcą”", "(dalej: „Sprzedawca”)"
  and "„Zamawiającym”" go out as written. A quoted word that is on no list and that the model
  still takes for a company, "„Kredytobiorcą”", is masked as before, and now as the word alone,
  so the same form further down the text is masked with it. The three fixes for quotation marks
  change no score: on OpenPII's test part, KPWr, the 13 sample documents and the agent's calls
  each is the one of 0.5.0, with the arbiter too.
- **The label of a land register's number is not masked as a company.** With the spaCy guard
  "Nieruchomość, KW nr AB1C/00012345/4, jest obciążona hipoteką." went out as "Nieruchomość,
  <FIRMA_1> <KW_1>, jest obciążona hipoteką." and "Numer KW: AB1C/00012345/4." as "Numer
  <FIRMA_1>: <KW_1>.": the Polish model took "KW nr" and "KW" for a company, the mapping kept
  it as one, and the check of a model's answer reported the "KW" of the answer as personal data
  it had made up. "KW", "EKW", the word for a number in its cases and the section a register is
  cited with are read as labels now: "KW nr", "nr KW", "Numer KW:", "KW o numerze", "EKW nr" and
  "w dziale IV KW nr" go out as written, with the number masked as it was, "Nieruchomość, KW nr
  <KW_1>, jest obciążona hipoteką." and "Numer KW: <KW_1>.". So does a label written with the
  dash or the slash of a form, "KW – AB1C/00012345/4" and "KW/nr:", and the register's name
  written with capitals: of "Odpis z Księgi Wieczystej KW Nr AB1C/00012345/4" the model read a
  company from "Wieczystej" on, "Odpis z Księgi <FIRMA_1> <KW_1>", and "Księga Wieczysta nr"
  went out as a place. "Wieczysta" is a label only after "księga": alone it is the name of a
  street, and is masked as before. A company called KW is written with its legal form, and "KW
  sp. z o.o." and "KW S.A." are masked as they were, by the rules for companies; "KW Trans" and
  "Spółka KW" are companies still, and a bare "KW", in "Proszę o odpis z KW." or the cash
  voucher of "dokument KW 12/2026", is none. Of 2,800 sentences written around a register's
  number, 140 ways to write its label in twenty sentences, 0.5.0 masked a label in 1,024. None
  is masked now, in either mode, with the ML filter off or with the arbiter.
- **A label is not masked with the value a rule found next to it.** The Polish model reads a
  label and the value after it as one name. The rule that knows the value took it, and what the
  model's span covered besides, the label, went out as a token of its own. That is how "KW nr"
  became a company, and in the texts kept for the benchmarks it happened to other labels:
  "rachunek IBAN" before an account went out as "rachunek <FIRMA_1> <IBAN_1>", "Adres –" before
  an address as "<FIRMA_1> – <ADRES_1>", "e-mail" before a mailbox as "<FIRMA_1> <EMAIL_1>",
  "Numer NIP:" before the number as "<MIEJSCE_1>: <NIP_1>", the title "Inż" before a person as
  "<FIRMA_1> <OSOBA_1>". A span of which only the words of a form are left, once what a surer
  guard found in it as another type is taken out, is dropped now. The spaCy guard does so in
  every mode and with its ML filter off, and the arbiter does the same. The dash of a form is
  no word of a label either: "Nazwisko –" and "ulica –" were masked as a person and a place. A
  span that holds a name beside the value is masked as before, "Lindqvist PESEL 50810112354"
  still hides the person, and so is one that another guard read as the same type. Of the 40,071
  texts kept for the benchmarks, OpenPII's Polish rows, KPWr, WikiANN, three smaller sets and
  the 13 sample documents, 50 go out differently with the spaCy guard and 40 with the arbiter:
  in each a label is no longer masked, and every value is masked as it was. On
  OpenPII's 1,000 texts polanon masks every value it masked before, with 299 spans outside the
  values instead of 305, 425 instead of 433 with the ML filter off, 858 instead of 867 in
  paranoid mode and 256 instead of 262 with the arbiter; with the judge 287 and 256, where
  0.5.0 measured again beside it gives 306 and 276. KPWr, the 13 sample documents and the
  agent's calls score as before, and in paranoid mode the agent's calls carry 266 tokens that
  hide nothing instead of 267. The README's headline numbers, its chart and its demo are
  measured again for this release.

### Changed

- **`WELL_KNOWN_NAMES` holds "Word" and "MIT".** With the list, as the gateway uses it, "Word
  wraca zamaskowany" went out as "<OSOBA_1> wraca zamaskowany", "do Worda" as "do <FIRMA_1>" and
  "na licencji MIT" as "na licencji <FIRMA_1>", after which a "Mit" that opened a sentence, the
  myth, went out as the same company. Neither is a first name. A person of either name whom the
  name guard finds, "pani Word" or "Jan Mit", stays masked, as "pani Płatnik" does; a "Mita" or a
  "Word" that only the language model takes for somebody now goes out as written. "Claude" is
  still not on the list, since it is a first name too: "ChatGPT, Claude czy Gemini" goes out with
  "<OSOBA_1>" for the model, and "Claude Code" as written.

## [0.5.0] - 2026-12-14

A minor release, since masked text changes: six new types are masked by default and their labels
are built in, the names of courts, prosecutors' offices and public authorities stay readable, and a
surname written alone goes out as its person's token with a part, `<OSOBA_1:nazwisko:celownik>`.
"Upgrading to 0.5" in the README says what that means for code with a token pattern of its own, for
custom guards and for a search index built with 0.4; stable tokens are those of 0.4, and
`--institutions masked` and `--skip` bring the old masking back on the command line and in the
gateway. Documents come
in and go out in their own format with the `docs` and `ocr` extras, the mapping can be kept in a
key file encrypted under a password, a replacement report lists what was masked, and the gateway
answers the browsers and browser extensions its operator names. On OpenPII's test part polanon
masks 3,764 of 5,255 values whole with `pl_core_news_md`, 4,031 with the arbiter and 4,968 with the
arbiter and its judge, as 0.4.8 did, each with one false alarm fewer: 305, 262 and 276. KPWr scores
as in 0.4.8, and of the agent's calls, nine now with a court's summons, 2 of 284 values get through.

### Security

- **The gateway refuses a call from a web page it was not told to answer.** A request with an
  `Origin` header that `--cors-origin` does not name gets a 403, and nothing is sent. A page open
  in the operator's browser could send a call without a preflight, as `text/plain`, and spend the
  key the gateway holds for its provider, even though it could not read the answer. Clients that
  are not browsers send no origin, and are served as before.
- **The provider's CORS headers no longer reach the client.** OpenRouter, for one, answers with
  `access-control-allow-origin: *`, which the gateway passed on with every answer that was not
  streamed, and which would have doubled the gateway's own. The browser's `Origin` and `Referer`
  no longer go on to the provider either.

### Added

- **Land registers, land parcels and case numbers are masked**, as three new types on by default.
  `LAND_REGISTER`, token `<KW_1>`: a land register (księga wieczysta) number, "WA1M/00012345/1",
  found anywhere when its check digit is right (the court code and the eight digits weighted 1,
  3, 7 in turn, the sum modulo 10), in lowercase or with the slashes spaced too, and after "KW" or
  "księga wieczysta" with any check digit, since a typo still points at the property; a register
  from before the electronic one, a plain number, only after "księga wieczysta nr", because "KW nr
  1234" is also a cash voucher. `PARCEL`, token `<DZIALKA_1>`: a parcel's number after "działka
  nr", "działka ewidencyjna oznaczona numerem", "dz. ew." or "nr działki", every number of a list
  ("działki nr 12/3, 12/4 i 15/1"), a number with a slash right after "działka", and a parcel's
  full identifier from the land register, "146501_8.0101.123/4". A parcel number without a slash
  needs three digits: a masked value is masked wherever it appears again, and "działka nr 12"
  would take every later "12" with it. `CASE_NUMBER`, token `<SYGNATURA_1>`: a court case number
  with its department's Roman numeral, "I C 1234/25", "II AKa 12/24", "I Nc-e 1234/25", "II SA/Wa
  123/23"; after "sygn. akt" or "sygnatura" one without it as well, a bailiff's "Km 123/24" or the
  Constitutional Tribunal's "K 12/23"; a prosecutor's "PR 1 Ds. 1234.2024"; and a notarial deed's
  "Repertorium A nr 1234/2024". On OpenPII and KPWr, the 13 sample documents and the agent's calls
  nothing masked or left changes.

- **A bailiff's case number is masked without "sygn."**, as courts and lawyers often write it:
  "egzekucję w sprawie Km 1532/23", "sprawa egzekucyjna KM 1532/23" and "Kmp 12/20" go out as
  `<SYGNATURA_1>`, as they did only after "sygn.", "sygn. akt" or "sygnatura". The bailiff's
  registers that the regulation on bailiffs' offices names, "Km", "Kmp", "Kms", "GKm" and "Kmn",
  and the journal of the other letters, "Kmo", tell the number by themselves: written with their
  capital, the letters after it in either case, before a number and a year of two or four digits
  on the same line, and not right after a number, since "150 KM" is a car's power and "15 Km" a
  distance. In lowercase, "km" is a kilometre unless a word that names a case stands right before
  it: "sygn. km 1532/23", "w sprawie km 1532/23", "egzekucja km 1532/23", "komornik km 1532/23".
  "15 km/h", "120 Km/h", "Km 5/2", "150 KM 03/2021" and "str. 12/24" stay as written. OpenPII,
  KPWr, the 13 sample documents and the agent's calls are masked as before.

- **GPS coordinates, KSeF invoice numbers and offices' case references are masked**, as three new
  types on by default. `COORDINATES`, token `<GPS_1>`: a point's latitude and longitude to the
  third decimal or finer, about a hundred metres, which points at a house: a pair of decimals,
  "50.0413, 21.9990", with the hemispheres' letters or degree signs, "50.0413N 21.9990E", in
  degrees, minutes and seconds or in decimal minutes, "50°02'28.7"N 21°59'56.4"E", "N 50°02.478'
  E 021°59.940'", in a map's link, "maps?q=50.0413,21.9990", "@50.0413,21.9990,17z", and under
  keys of their own, `"lat": 50.0413, "lng": 21.9990`, where, as in "mlat=…&mlon=…", each number
  is masked apart and the keys stay readable. After "GPS", "współrzędne", "lokalizacja" or
  "lat/lng" a Polish decimal comma and a space alone between the numbers are taken too, "50,0413
  21,9990". A latitude is within 90 degrees and a longitude within 180; two decimals, degrees and
  minutes alone, a pair in a list of numbers, "0.1234, 0.5678, 0.9012", and a pair before a
  currency, "1.200, 3.400 zł", are no point. `KSEF`, token `<KSEF_1>`: an invoice's number in the
  National e-Invoice System, "5260000005-20250626-0A1B2C3D4E5F-F9", masked whole with the seller's
  NIP it starts with, found anywhere when its checksum is right (the CRC-8 of its first 32
  characters with the polynomial 0x07 and the initial value 0x00, as the Ministry of Finance
  documents the number) and after "KSeF" with any checksum. `CASE_REFERENCE`, token
  `<ZNAK_SPRAWY_1>`: an office's case reference in the shape the uniform filing plan (JRWA) gives
  it, the department's symbol, the class of three or four digits, the case's number, the year and
  the clerk's initials, "GK.6730.123.2024.AB", "OR.0012.3.2024", "ZP.271.1.2024", found anywhere,
  and after "znak sprawy", "nasz znak", "wasz znak" or "znak:" in lowercase, without the
  department or with a two-digit year as well. The 13 sample documents, the agent's calls and KPWr
  give the same results as before. On OpenPII one point its annotations leave out, "(50.061,
  19.938)", is masked as well: one more span outside the values in each configuration measured,
  307 with `pl_core_news_md` instead of 306.

- **The external benchmark measures polanon with its judge**: `benchmarks/run_external.py --judge
  URL` scores what the anonymized text hides, stage 1 and the judge's findings, as it scores every
  other configuration. On OpenPII's 1,000 texts never read, polanon masks 4,850 of 5,255 values
  whole (92.3%) with its judge and 4,968 (94.5%) with the arbiter as well, against 3,764 (71.6%)
  without, with 309 and 277 spans outside the values against 306; Presidio masks 3,456 (65.8%)
  with 2,641. On KPWr's 1,557 values it masks 1,495 (96.0%) with the judge, against 1,393 (89.5%)
  without and Presidio's 1,384 (88.9%).
- **The mapping in a file encrypted under a password**: `polanon.keyfile.save_mapping(mapping,
  path, password)` writes the mapping to a file encrypted with AES-256-GCM under a key that
  Argon2id derives from the password (64 MiB, 3 passes, 4 lanes, as RFC 9106 recommends), with a
  new salt and nonce in a header the encryption authenticates, and `load_mapping(path, password)`
  reads it back on any machine. A wrong password raises `WrongPasswordError`; a file that is no key
  file, is cut short or was changed raises `CorruptKeyFileError`, and one a newer polanon wrote
  `UnsupportedKeyFileError`, all three a `KeyFileError` and a `ValueError` whose message holds no
  value. A save replaces an existing file only once the new one is whole. It needs the new extra,
  `pip install "polanon[keyfile]"` (cryptography 44 or newer); `import polanon` still loads nothing
  but the standard library, and without the extra both functions say what to install. From the
  command line, `--save-key PATH` keeps the mapping in such a file instead of printing it, with the
  password from `POLANON_KEY_PASSWORD` or typed twice at the terminal, never from an argument.
- **A report of what was replaced, for data-protection records**:
  `polanon.report.replacement_report(result)`, or `(mapping, masked_text)`, lists each token with
  its entity type, the original and how many times the masked text holds it, a person's token in
  another case such as `<OSOBA_1:celownik>` counted with its token. A surname written alone has a
  row of its own, `<OSOBA_1:nazwisko:celownik>`, a `PERSON`: each token counts toward the token
  whose value restoring puts back for it. `to_csv()` writes it for a spreadsheet, a value that
  would run as a formula after an apostrophe, and `to_json()` exactly.
  `--report PATH` writes it from the command line, as JSON for a name ending in `.json` and as CSV
  with a byte order mark for Excel otherwise; with `--restore` it counts the tokens of the answer.
  The report holds the originals: keep it as safe as the mapping.
- **The gateway answers the browsers its operator names, such as Obsidian's window**:
  `--cors-origin ORIGIN`, once for each origin, such as `app://obsidian.md`, answers a browser's
  preflight from that origin without the gateway key, which the call that follows still needs,
  and names the origin in every answer, streamed or not, an error too. Copilot for Obsidian 4.1.2
  then streams its answers through the gateway; without it, it reported "Failed to fetch", and its
  own "Enable CORS" switch, which worked, gave each answer only once it was whole. `*` and `null`
  are refused. The README has a section on Obsidian, tested with Obsidian 1.15.1 and Copilot
  4.1.2 in front of OpenRouter, and with AI Providers 1.13.0.
- **Documents, with `pip install "polanon[docs]"`**: `polanon.docs.extract_text(path)` reads a PDF,
  DOCX or XLSX file, a CSV, JSON or plain text file, and with `polanon[ocr]` and tesseract's Polish
  data a scan or a photo, as plain text for a model, cut at `max_chars` (200,000 by default; None
  keeps it all). An Office file that declares it unpacks past 200 MB, or past 64 MB of XML read
  whole, is refused unread, a picture of more than 50 million pixels is not given to OCR, and a
  damaged file raises `UnsupportedFileError` with its `reason` and `filename`, never quoting it. A
  text file that is not UTF-8 as a whole is decoded line by line, and a CSV file's delimiter is the
  one its rows agree on, a quoted semicolon inside a field included. The core still needs nothing
  beyond the standard library.
- **Masked copies of files, in their own format**: `polanon.docs.mask_file(src, dst, anonymizer)`
  writes one and returns the `AnonymizationResult` of the file's text. A DOCX file keeps its
  formatting run by run, a value split across runs going into the first one's formatting, and
  its headers, footers, footnotes, comments, text boxes, properties, deleted text, field codes and
  link targets are masked as well; the authors of the file, its changes and comments are cleared.
  A workbook is masked cell by cell with one mapping, numbers and the text in formulas' quotes
  included, and so are its comments, headers and links; a pivot table, which keeps a copy of its
  source rows, is left out, its cells kept as values, and charts drop their copies of the cells.
  Text and CSV files stay text, a CSV cell by cell; a PDF or a picture is written as `.txt` or
  `.docx`. Each file is masked as one text, so a value recognised anywhere in it is masked
  everywhere in it. `mask_files(paths, out_dir, anonymizer)` masks the files of one case with one
  mapping, masking a file again when a later one taught the mapping a value, and returns the
  mapping.
- **The command line masks documents**: `polanon --file umowa.docx` prints the masked text of a
  PDF, DOCX or XLSX file or a scan; `--out PATH` writes a masked copy instead, and with several
  `--file`, `--out DIR` writes them all with one mapping. The mapping goes to `--mapping` or
  `--save-key` as for a text, and `--report` lists what was replaced in all the copies together.
  A `--mapping`, `--save-key` or `--report` that names a file the command reads or writes already
  is refused before anything is masked. The exit status is 3 when a file needs the `docs` extra
  or OCR that is not installed.
- **An API for browser extensions in the gateway**: `POST /polanon/mask` takes `{"text": ...,
  "mapping": {...}}` and answers the masked text, the thread's mapping grown by its values and
  the note about tokens for the model; `POST /polanon/restore` takes a text with tokens and the
  mapping and answers it restored, a person's name declined into the case the model wrote,
  `<OSOBA_1:wołacz>`, and a surname's token, `<OSOBA_1:nazwisko:celownik>`, as the surname
  alone. A mapping is taken with the keys the masking writes, a surname's among them. An
  extension masks what its user types into a web chat with the first and shows the chat's answer
  restored with the second, keeping each thread's mapping in its own storage: the gateway keeps
  nothing, and the full engine masks, the spaCy model and, with `--arbiter`, the arbiter. Every
  masked text is searched once more for every value of the mapping before it is answered.
  `--upstream` is now optional: without it the gateway serves this API and `/health` only, and
  every endpoint of a provider answers `404 no_upstream`. A browser calls it from the origins
  `--cors-origin` names, `chrome-extension://<id>` or `moz-extension://<uuid>`; other programs on
  the machine, which CORS does not stop, are kept out by `POLANON_EXTENSION_TOKEN`, sent as a
  bearer token, which opens this API and nothing else, and which `--token` requires. Without it
  the API takes the gateway key. `docs/EXTENSION_API.md` is the contract, versioned, with its
  errors, so a self-hosted server can serve the same endpoints and an extension changes only its
  URL; the README has a section with the calls an extension makes, and the threat model says what
  stays the extension's part.
- **The agent benchmark reads a court's summons**, a ninth call of `benchmarks/agent_corpus.py`:
  a client's summons read from a file names a district court and its civil department, a bailiff
  at another court with his case number, a city office's decision with its case reference and a
  prosecutor's office, around the defendant's name, address and PESEL and the company that sues
  him, and the model's answer is his pleading in reply, its names declined. The names should go
  out as written, and the towns in them may be masked or not. `benchmarks/run_agent.py` now counts
  a token whose value only holds values that may stay readable as hiding nothing, so "Sąd
  Rejonowy w Wejherowie" made one token does, and so does "Poland" in an English review, which
  passed for a part of "Ola": the eight calls before give 6 of 316 token uses for nothing instead
  of 5. With `pl_core_news_md` 2 of 284 marked occurrences reach the model, 6 of 361 token uses
  hide nothing and 46 of 47 lines come back exact; `institutions="masked"` hides the court, its
  department, the bailiff and his court, the office and the prosecutor's office behind 9 tokens
  used 12 times.
- **The command line and the gateway choose what is masked.** `--institutions` takes
  `readable`, the default, `readable_with_town` or `masked`, as `Anonymizer(institutions=...)`
  does, so an operator can keep the names of courts, prosecutors' offices and public authorities
  masked as before. `--skip TYPE`, given as many times as needed, leaves a type unmasked, named as
  a type or as its tokens' label in any case, `COORDINATES` or `GPS`: it takes types away from
  those masked by default, so `DATE` stays off and a custom guard's types stay on, and a name that
  is no type is refused with the list of those that are, before anything is masked or the gateway
  starts. In `polanon-gateway` both reach the provider's endpoints, the extension API and every
  process of `--workers`, and the line it prints when it starts names them: "names of courts and
  offices readable, their towns masked; COORDINATES left unmasked".
- **`--key PATH` reads a key file back on the command line.** `polanon --restore --key
  sprawa.key` restores an answer with the mapping `--save-key` wrote, which only Python could read
  before, and masking with `--key` starts from that mapping, so the next document of a case keeps
  the tokens of the first, with `--file` and `--out` too. `--save-key` then saves the grown mapping
  under the same password, to the same file too, which it replaces only once the new one is whole;
  masking with `--key` needs it, or `--mapping` for a copy in plain JSON, and is refused without
  either, since the mapping of a key file is never printed to the terminal or a log. The password
  comes from `POLANON_KEY_PASSWORD` or is asked for once at the terminal, never as an argument. A
  wrong password, or a file that is no key file, was cut short or was changed, stops the command
  with exit status 2 before anything is masked or written, and the message names the file and no
  value; without the `keyfile` extra the status is 3. `--restore` with both `--key` and `--mapping`
  is refused, and so is any option but `--save-key` that would write over the key file.

### Changed

- **`entity_type_for_token` reads a token with a case and a surname's token.**
  `<OSOBA_1:celownik>`, `<OSOBA_1:nazwisko>` and `<OSOBA_1:nazwisko:celownik>` give `PERSON`, as
  restoring reads them; a word after the colon that names no case still makes the string no
  token. A mapping holds a surname written alone under such a key, and an application that stored
  each key with its type got `UNKNOWN` for it, so erasing the person left the surname behind.
- **A surname written alone is its person, not a second one.** After "Jan Kowalski", a CRM
  note's "Kowalskiemu" went out as `<OSOBA_2>`, and the model read two people. A surname alone now
  takes its person's token with `nazwisko` and its case after it, `<OSOBA_1:nazwisko:celownik>`,
  or `<OSOBA_1:nazwisko>` for the surname as the person's kept form writes it. It goes to a person
  only where one person of the conversation has that surname in that form, declined as the first
  name tells: "Nowakowi" is Jan Nowak's, never Anna Nowak's, and a surname two people share, or
  one the rules cannot decline, keeps a token of its own, as does one that had a token of its own
  in an earlier turn. Once a second person with the surname joins the conversation, the surname
  written alone takes a token of its own from then on; the mapping then holds it under both, and
  `MaskedTurn.counts()` counts it once. A surname written before the person's name in the same
  text takes the number the person gets. The mapping keeps the surname under that token as the text
  wrote it, `{"<OSOBA_1:nazwisko:celownik>": "Kowalskiemu"}`, so restoring gives the text back
  exactly and the surname stays a value of the mapping: it is masked wherever it comes later and
  found by the last check before sending, as before, so nothing is masked less. A model may write
  such a token itself, and every restore, streams and the gateway included, gives the surname alone,
  declined; the token instructions say what it means. Masked text and mappings change shape:
  `CASED_TOKEN_PATTERN` matches the new token, its word in a new group, `part`, and a key of a
  mapping may now be such a token, which `TOKEN_PATTERN` does not match. Code that copied the
  pattern should take the new one. A stable token from a key carries no surname, as it carries no
  case.
- **The names of courts, prosecutors' offices and public authorities stay readable**, so a
  model drafting a letter knows where it goes: "Sąd Rejonowy w Rzeszowie, I Wydział Cywilny"
  went out as "<FIRMA_1>, <FIRMA_2>" and goes out as "Sąd Rejonowy w <MIEJSCE_1>, I Wydział
  Cywilny". `polanon.institutions` finds courts of every kind with their departments,
  prosecutors' offices, a bailiff at a court, tax, city and municipal offices, county offices,
  the self-government appeal boards, the police and the Zakład Ubezpieczeń Społecznych with its
  branches, in every grammatical case, in capitals and without Polish letters; every word of
  such a name but its town comes from a closed list, so a person written after the town ends the
  name. The pipeline, the judge's findings and the output sweep then leave readable what a guard
  took for an organisation or a place wholly inside one. A person next to it ("sędzia Jan
  Nowak", "komornik Anna Kowalska"), every identifier, a company whose name merely holds one
  ("Urząd Skarbowy Consulting Sp. z o.o."), the denylist and a value the conversation has already
  masked stay masked, a town masked as where somebody lives included. The town of a court or an
  office stays masked as a place, since a court sits where the parties live:
  `Anonymizer(institutions="readable_with_town")` leaves it readable too, and
  `institutions="masked"` masks the names as before. On OpenPII's 1,000 texts and KPWr's 1,557
  values polanon masks every value it masked before, with 305 spans outside the values instead of
  307 ("Urzędzie Miasta", "Ministerstwa Zdrowia"); with the town readable it leaves 3 of KPWr's
  437 towns in the clear, the towns of a prosecutor's office, a county office and a court that
  KPWr annotates as towns, which is why that is not the default. The 13 sample documents and the
  agent's other calls are masked as before; its court's summons, above, is where the names are.
  `benchmarks/run.py`, `run_external.py` and `run_agent.py` take `--institutions` to measure each
  choice.
- **The comparison chart and the terminal demo show polanon three ways next to Presidio**: with
  `pl_core_news_md`, with the arbiter, and with the arbiter and its judge, all from the run above.
  The chart had kept older numbers, 71% masked whole and 78% of places, and said 6× fewer false
  alarms where the run gave 8.6×; every number in it now comes from one measurement, and a share
  just short of 100% shows as 99.5%.

### Fixed

- **A surname's case that opens a sentence is masked.** With the rules alone, "Wróbla nie było"
  after "Paweł Wróbel", "Kozła nie było" after "Adam Kozieł" and "Dudzie wysłałem ofertę" after
  "Ewa Duda" went out in the clear: a case whose stem changes was masked only where a capital
  tells a name, and at the start of a sentence every word has one, so such a case joined the
  mapping only once a sentence had held it inside. It is now masked at the start of a sentence or
  a line as well, after quotes or a dash, in a case a sentence may open with, the genitive, the
  dative, the accusative and the instrumental, written as the surname declines, Polish letters and
  all, and it takes the token it takes inside a sentence: `<OSOBA_1:nazwisko:dopełniacz>` where
  the rules decline the name. The surname is declined from its stem, as inside a sentence, and
  with the person's first name where the rules read the name for sure, which gives "Stępnia" for
  "Jan Stępień". A locative needs a preposition and a surname is seldom called out, so "Kocie
  oczy" stays after "Jan Kot"; so do "Muszę" after "Ewa Mucha", spelled otherwise than "Musze",
  "Sowie Góry", a place, and "Marka" after "Jan Marek", whose Marek the guard reads as a first
  name. The cost: a case that is a word too is masked at the start of a sentence while a person
  of that surname is in the conversation, "Zimą jest zimno" after "Jan Zima" or "Kozła widziałem
  na łące" after "Adam Kozieł", as "Zima jest zimna" already was, and it comes back as written.
  On 12,707 documents, KPWr's, OpenPII's Polish rows, europriv, cee and pl-pii-bench, nothing
  more is masked: no sentence there opens with such a case of a surname the document names. Over
  the 47,569 sentence openers of KPWr and OpenPII, a man or a woman with one of 140 surnames that
  are words too in the conversation adds 6 words masked for nothing: "Prawdę" twice, "Wody",
  "Kawę", "Kiełbasą" and "Marszałka" after "im.". The 13 documents, the agent's calls and the
  external benchmark give the same numbers, and a turn of 120 notes takes as long as before.
- **`mask_chunks` without stable tokens masks a person named in a second case.** Without
  `pseudonyms=`, a person named again in another case is written with that case,
  `<OSOBA_1:dopełniacz>`, and cutting the passages apart looked for a token without one there, so
  "Jan Kowalski" in one passage and "Jana Kowalskiego" in the next failed with an `AssertionError`;
  so did a surname written alone, `<OSOBA_1:nazwisko:celownik>`. Each passage's mapping holds a
  token with a case under `<OSOBA_1>`, with the form its case is declined from, and a surname
  under its own token as the passage wrote it, so `Anonymizer.restore(texts[i], mappings[i])`
  gives the passage back exactly. `index_chunks` and `mask_query` need stable tokens, which carry
  neither, and were not affected.
- **A town masked as where somebody lives stays masked in a court's or an office's name in
  another case.** An address writes its town in the nominative, "84-230 Rumia", the town's office
  in the genitive, "Urząd Miasta Rumi", and a court in the locative, "Sąd Rejonowy w Wejherowie"
  for "84-200 Wejherowo". A known value is found only as written, so with
  `institutions="readable_with_town"` the town went out in the name, and with the rules alone it
  did by default too, since no rule finds a town there. A town in such a name that is a place
  masked in the text or the conversation, in its own case or another, is now masked as a place,
  with a token of its own that restores the case the name wrote: "Urząd Miasta <MIEJSCE_2>". The
  words of Polish towns' names are declined for it, nouns and adjectives, "Krakowie", "Łodzi",
  "Kartuzach", "Nowym Sączu", "Białymstoku", and two spellings are one town only where, word for
  word, they read as forms of one nominative: "Słupcy" is not "Słupsk", nor "Lublińcu" "Lublin",
  nor "Brzegu Dolnym" "Brzeg", while a district after a hyphen, "Łodzi-Śródmieścia", is its
  town's. `institutions="masked"` reads no names and is unchanged. On OpenPII's 1,000 texts,
  KPWr's 1,557 values and the 13 documents every number stays the same in every mode, with the
  model and without it. Among the agent's calls only the court's summons changes, whose city
  office is in the defendant's own town: with `"readable_with_town"` its "Rumi" is masked now,
  281 tokens and 354 token uses instead of 280 and 352, of which 6 still hide nothing, and with
  the rules alone, by default too, 249 and 318 instead of 248 and 316, none for nothing. As many
  marked occurrences reach the model as before, 2 of 284 with `pl_core_news_md` and 28 without.

## [0.4.8] - 2026-12-14

A release that changes no masking: polanon now has a Polish stage-2 judge of its own, a model on
Hugging Face that runs offline, and the README shows how to use it. The stable tokens and the
benchmarks are those of 0.4.7.

### Added

- **polanon's own judge, a Polish model that runs offline**:
  [polanon-judge-1.5B](https://huggingface.co/Boromat/polanon-judge-1.5B-GGUF) on Hugging Face,
  and the benchmarks that made it, `benchmarks/judge_*.py`. `judge_data.py` masks OpenPII's Polish
  rows, KPWr and pl-pii-bench with `default_guards()` and records every annotated value left in the
  clear, and `judge_eval.py` scores a stage-2 judge on those texts through `RemoteJudge` or
  `OllamaJudge`. `judge_train.py` teaches Bielik-1.5B-v3.0-Instruct (SpeakLeash, Apache-2.0) with
  LoRA to answer polanon's own judge prompt, and `judge_synth.py` writes invented documents full of
  numbers that identify no one for it to learn from. As Q4_K_M in llama.cpp, 973 MB, it names 90%
  of the leaks in the test part with 1.9 false alarms per 100 texts; Bielik as it is names 9 to
  12%. Served with `llama-server -hf Boromat/polanon-judge-1.5B-GGUF:Q4_K_M --no-jinja`, it works
  with `RemoteJudge` unchanged, in under 2 GB of memory on six CPU cores. `judge_tagger.py` tries a
  token-classification head instead. The benchmark notes have the numbers and the commands.

### Changed

- **The README's judge is polanon's own.** Its second opinion is now polanon-judge-1.5B, served by
  llama.cpp on your own machine and reached through `RemoteJudge`, in place of qwen2.5:1.5b in
  Ollama; `OllamaJudge` is unchanged. The threat model places a judge by where it runs: on your
  own machine it is trusted, on someone else's server it is a testing aid.
- **AInonim is listed under "Used by"**: an independent Chrome extension by Dariusz Koryto that
  runs polanon's rule-based guards in the browser, through Pyodide, before a chat or a form sends
  the text.

## [0.4.7] - 2026-12-07

A patch release for applications that mask with `MaskedTurn(plain_input=True)`, as PolCRM and
PolSales do: a name written after a token's colon went out in the clear there. Only text that
holds a token-shaped word in square brackets, `[OSOBA_4:Kubiak]`, reads differently; the stable
tokens and the benchmarks are those of 0.4.6.

### Security

- **With `plain_input=True`, a name after a token's colon went out in the clear.** 0.4.6 taught
  the guards to read `<OSOBA_4:Kubiak>` as a token and a surname, but a turn with `plain_input`
  writes token-shaped text in square brackets before the guards read it, `[OSOBA_4:Kubiak]`, and
  that form they still read as one word, so the surname reached the model on every request. They
  read it the same way now: `[OSOBA_4:<OSOBA_1>]`, restored as `[OSOBA_4:Kubiak]`. A case after
  the colon, `[OSOBA_4:celownik]`, stays as written. Of the 45 made-up sentences 0.4.6 measured
  with a name after a token's colon, 0 were masked through a `plain_input` turn and 39 are now (24
  of the 27 Polish, 15 of the 18 English), with the arbiter and without it; the default turn masks
  40 as in 0.4.6. A value the turn already knew was masked there before too. PolCRM and PolSales
  mask this way.

## [0.4.6] - 2026-12-02

A patch release that fixes the arbiter: 0.4.5 could leave in the clear a person or a place that the
spaCy guard masks. Upgrade if you use `arbiter=True` or the gateway's `--arbiter`; both are off by
default. The guards also read a word after a token's colon that names no case. Without the arbiter
the stable tokens and the benchmarks are otherwise those of 0.4.5; with it, a name the two models
read as different types may have another stable token than in 0.4.5.

### Security

- **With the arbiter, a name the spaCy guard masks could go out in the clear.** 0.4.5 said that a
  person or a place the spaCy guard masks stays masked with `arbiter=True`. It did not. FastPDN's
  "Wojnar razem" took in the spaCy model's "Wojnar", only the longer value was remembered, and the
  name on an English line or in the conversation's next message went out; and a person FastPDN
  read as a place was masked as one, or not at all with only people enabled. On the 1,000 texts of
  OpenPII's test part and KPWr's 4,323 test sentences, of what the spaCy guard masks as a person
  or a place and is named once more, where only the mapping protects it, 343 of 4,358 went out
  (OpenPII 229 of 1,623, KPWr 114 of 2,735); in the text itself 2 of 3,946, and with only people
  or only places enabled 88 of 2,191 and 43 of 1,936. Now none does, nor any of 8,031 in the worst
  order of messages, with what only the arbiter finds in the mapping already, nor of 8,027 with
  stable tokens. These keep one spelling of a person, and the arbiter now adds a person without the
  title in front: "Pani Lindqvist" took the place of "Lindqvist". Without `arbiter=True` nothing
  changes.

### Changed

- **What the arbiter only adds never takes the type or the place of another detection**, and a
  name that such a span takes in stays a known value and joins the mapping, so its token may
  not stand in the masked text. Spans it adds have the source `arbiter_added`. It masks 4,031
  values whole on OpenPII's test part instead of 4,036 and 1,502 on KPWr's instead of 1,503, with
  as many spans outside the values: over those 5,323 texts 6 letters fewer are masked than in
  0.4.5, the "i", "Do" and "al." before a street's name and a Tibetan sign. The 13 documents and the
  agent's calls give the same numbers.

### Fixed

- **A word written after a token's colon is read as text by the guards too.** After the colon of a
  token a model writes the case its sentence needs, `<OSOBA_1:celownik>`, and the token is masked
  text. Any other word there is text, as the pipeline already read it, but the guards did not:
  glued to `OSOBA_4:`, the Polish model found no surname in `<OSOBA_4:Kubiak>`, or found one it
  read as an identifier, and the surname went out in the clear. The guards now read the colon
  before such a word as a space, so a name they find there is masked, as `<OSOBA_4:<OSOBA_5>>`,
  and comes back on restore; a case after the colon stays part of the token. What they do not
  find still goes out: of 45 made-up sentences with a name after a token's colon, 0 were masked
  before and 40 are now, 24 of the 27 Polish ones and 16 of the 18 English ones, with the arbiter
  and without it. The arbiter also trims the `>` that FastPDN read onto the end of a name.

## [0.4.5] - 2026-11-28

A patch release with an option and a speed-up. The arbiter, off by default, reads Polish lines
with CLARIN-PL's FastPDN beside the spaCy model and masks more people and places with fewer false
alarms, never fewer than the spaCy guard; and the ML filter no longer reviews a text it reviewed
before. Without `arbiter=True` the stable tokens and the benchmarks are those of 0.4.4.

### Added

- **The arbiter: FastPDN beside the spaCy model, off by default.** `default_guards(arbiter=True)`,
  and `--arbiter` for the gateway, read the Polish lines with
  [FastPDN](https://huggingface.co/clarin-pl/FastPDN) too, CLARIN-PL's transformer for Polish
  names, and let a logistic regression decide between it and `pl_core_news_md`. On OpenPII's test
  part it masks 4,036 values whole instead of 3,764, with 263 spans outside the values instead of
  306; on a part held out until it was done, measured once, 5,229 instead of 4,916 and 346 instead
  of 401. On the 13 documents and the agent's calls it changes nothing. Three rules keep it from
  masking less than the spaCy guard: a person or a place the spaCy guard masks stays masked,
  organisations come from the spaCy model only, and a line that is not Polish is decided as the
  spaCy guard decides it. It needs `pip install "polanon[arbiter]"` (onnxruntime and tokenizers)
  and FastPDN exported once with `python -m polanon.fastpdn`, which needs torch, transformers and
  onnx for that run; polanon does not ship the model, which is CC-BY-4.0, and the export writes
  its notice. On Polish prose it takes about three times as long as the spaCy guard, on an agent's
  calls 1.7 times the first time and the same when the history comes again, and it holds about
  1 GB more. `arbiter_available()` says whether it would run. `benchmarks/arbiter_data.py`,
  `arbiter_train.py` and `arbiter_tune.py` rebuild it, and `run.py`, `run_agent.py` and
  `run_external.py` take `--arbiter`.

### Changed

- **The ML filter reviews a text once.** spaCy's findings in a text sent again were already
  remembered, but the filter computed the features and the probability of every span on every
  call, though a chat or an agent sends its whole history again each time. `NerGuard` now also
  remembers which spans it kept, for up to `cache_texts` texts (0 turns it off, as before), under
  the text's SHA-256 digest and a digest of where its spans and the other guards' spans stand,
  never a word of the text. Masking the calls of `benchmarks/run_agent.py` a second time with the
  same anonymizer spends 0.03 s in the filter instead of 0.13, and the benchmarks give the same
  numbers.

## [0.4.4] - 2026-11-24

A patch release with what the gateway in front of a live agent showed: the escapes an agent's
tools write out hid names from the guards, and once made the last check refuse calls. Each was
reproduced before it was fixed. The stable tokens are computed as before, and the benchmarks
give the numbers of 0.4.3.

### Fixed

- **A name right after an escape written out is masked.** An agent's tools print JSON once more,
  and logs and programs' strings, with their escapes written out: a line break as the two
  characters `\n`, "ś" as `\u015b`. The guards read the letter of the escape as part of the
  next word, so `\r\nKatarzyna Zielińska` and `\tMarek Wiśniewski` went out whole, and the
  rules took `Wi\u015bniewski` for no name. On an agent's recorded calls, 6 first names with a
  capitalised word after them went out in the clear after such an escape; none does now. The
  guards, the search for known values and the last check now read `\n`, `\r`, `\t`, `\"`, `\/` and
  `\uXXXX` as the characters they stand for, a run of backslashes as one, so JSON encoded twice
  reads alike. Spans still point to the text as written, so the mapping keeps the value with its
  escapes and the restore gives it back. A word is no longer taken to begin with the letter of
  an escape before it, so a known "Nowak" after `\n` keeps its token instead of becoming
  "nNowak". Neither does a piece merging leaves, trimmed to its letters and digits as the guards
  read them, nor a known value that a page whose tool lost its backslashes wrote with the letter
  glued on ("nAlfa"), where the escape is whole. Reading a text that needs this is faster too:
  the characters between the ones read differently are copied in one go, four times faster on a
  long text with no-break spaces.
- **A letter or two left over where two known values cross is no value.** A tool's JSON written
  out once more keeps its line breaks as the two characters "\n", so spaCy read a surname right
  after one with the "n" glued on, "nNowak". Its occurrence lost to a known company that
  started at the surname, and the "n" it kept became a person, masked from then on in every "\n"
  of the call. The gateway's last check found that value hundreds of times and refused the call
  three times in a row, twice on a live agent. The pieces merging leaves after the known values
  are found now follow the rule the guards' pieces already did: one with fewer than three letters
  and digits names nothing and stays as written.

## [0.4.3] - 2026-11-22

A patch release with the gaps the applications found once they moved onto 0.4.2: PolGate in the
core's last check, PolSales and PolCRM in `MaskedTurn`. Each was reproduced before it was fixed.
Nothing that worked stops working the same way, the stable tokens are computed as before, and the
benchmarks give the numbers of 0.4.2.

### Added

- **`MaskedTurn(plain_input=True)`**, also `anonymizer.turn(plain_input=True)`, for an application
  that keeps a conversation with its real values, the model's answers restored, and starts a turn
  per request. A turn reads token-shaped text in its input as its own masked text wherever the
  mapping holds its token, as in a model's answer sent back with the next call, so a `<FIRMA_1>`
  left from an earlier request, in a note or typed by a user, that came after this turn gave
  `<FIRMA_1>` to a company was restored as that company. With `plain_input=True` such text is
  written in square brackets, `[FIRMA_1]` or `[OSOBA_1:celownik]`, and reaches the model and comes
  back so. PolSales and PolCRM each wrote this by hand. The default is unchanged.

### Fixed

- **A word after a token's colon that names no case is masked and checked.** "<OSOBA_1:Kowalski>"
  typed after "Kowalski" was masked went out with the surname: the masking and the last check took
  every word after a colon for a case, which a model writes there, and left the whole token alone.
  Now only a case, "<OSOBA_1:celownik>" in any letter case and with or without Polish letters,
  makes the token one; any other word is read as text, and the token's frame is left alone, so
  the masking sends `<OSOBA_1:<OSOBA_2>>` and the restore gives the text back.
- **The last check reads a value inside a placeholder that stands for itself.** A password typed
  as "<ADMIN_2024>" went out past `leaked_tokens`, which left the placeholders that stand for
  themselves out of the mapping and so read "<ADMIN_2024>" as a token of another conversation.
  The masking itself masked it, so this mattered where the masking had missed one, which is what
  the last check is for.

## [0.4.2] - 2026-11-22

A patch release that gathers four changes. Nothing that worked stops working the same way, and
the stable tokens are computed as before, so an index needs no rebuilding. A surname is masked in
the cases it was not first masked in, one of three letters with a case ending too, and a search
index masks a lone surname in another case the first time a document is indexed, and finds its
person by it in a question. A town after a Polish postcode or in a form field is masked in
capitals and without a model. With the rules alone the sample documents are masked 93% whole
instead of 86%, and the agent's calls leak 26 values of 250 instead of 40, nothing masked for
nothing; with `pl_core_news_md`, 99% and 2 of 250. The gateway masks several calls at once with
`--workers N` and starts behind Open WebUI with one Compose file. Its last check before a call
leaves is in the core as `polanon.leaked_tokens`, next to `restore_data(as_held=True)` and a
denylist that forgives a legal form and a number's grouping: the gaps the apps built on polanon
worked around.

### Added

- **Open WebUI behind the gateway in one command**, for a team that already works in Open WebUI;
  a company choosing a chat is pointed to PolGate. `deploy/open-webui/` holds a Compose file
  that starts the gateway's image and Open WebUI together: the gateway keeps the provider's key and
  its port stays unpublished, Open WebUI gets the gateway's address and key, its Ollama connection
  is off, and port 3000 is on this machine alone. CI starts the stack with a stand-in provider and
  checks that a call leaves masked and comes back restored.
- **`polanon.leaked_tokens(payload, mapping)`**, the gateway's last check before a call leaves,
  in the core for any application: it returns the tokens whose values would still go out in a
  text or a request body, by the rules the masking follows, and never the values. It was in
  `polanon.gateway.payloads`, which still has it, so an application that builds its own payloads
  no longer copies the masking's thresholds by hand.
- **`MaskedTurn.restore_data(value, as_held=True)`** and `restore(text, as_held=True)`, for tool
  arguments a tool looks up in the records they were masked from: every value comes back as it
  was masked and a case the model added is dropped, so `<OSOBA_1:dopełniacz>` is "Jan Kowalski",
  as the records hold it, not "Jana Kowalskiego". The default still declines.
- **`polanon-gateway --workers N` masks N calls at once, on as many cores.** The gateway masked
  one call at a time in one thread, since the spaCy model is not shared safely between threads,
  so one process used one core, and with the default guards a second tool waited about 3 s for
  every 100 KB the first sent. With `--workers N` each call is masked in the next free of N
  processes of the gateway's own, each with its own anonymizer and model, and the gateway's
  process keeps serving, streaming and restoring; four calls at once took as long as one on a
  machine with 16 threads. A process gets the request through a pipe and sends back the masked
  request with the call's mapping, and forgets the values once it is masked. Each one builds its
  anonymizer from the gateway's options and reads `POLANON_KEY` from the environment it inherits,
  so the key is never pickled and stable tokens are the same in every process. The workers load
  the model before the gateway accepts calls, and a gateway whose workers cannot start does not
  start either. A worker that stops fails only the call it was masking, with a 503, and a new
  one takes its place, while the calls waiting for a worker go to the others or to the new one;
  the workers ignore Ctrl+C, Ctrl+Break and SIGTERM, which the gateway answers by finishing its
  calls first, and each ends with the gateway, also one killed outright. Every
  worker holds a model of its own, about 330 MB with `pl_core_news_md`, while the gateway's own
  process then loads none. The default stays one call at a time in the gateway's process, as
  before. `Gateway` takes `build`, which makes each worker's anonymizer, and `GatewayConfig`
  takes `workers`. uvicorn's own `--workers`, a whole gateway in each process, was measured too
  and left aside: its processes share one socket and take calls as they come, so a busy one
  still took a second call while another sat idle, and on Windows one of them failed to start
  on the shared socket.

### Fixed

- **A denylisted company is found without its legal form, and a number however it is grouped.**
  An e-mail says "Siłownia Testowa" where the list says "Siłownia Testowa Sp. z o.o.", and the
  short name went out; it is masked now, written as on the list or in capitals, when two words or
  more are left and they are not a person's name. One word alone, such as "Partner" or "Budex", is
  in too many sentences that do not name the company, a person named by a partnership, "Jan
  Kowalski Sp. j.", stays one person, and "moje biuro rachunkowe" is not "Biuro Rachunkowe Sp. z
  o.o.". A listed number of nine digits or more, such as a NIP, is found with or without spaces,
  hyphens, dots or slashes between its digits; a shorter one is matched as written, since grouped
  otherwise it is a date or an amount. `MaskedTurn(known=...)` gets both, since it masks known
  values with the denylist.
- **The sweep no longer reports a known person the restore declined.** "Janie Kowalski", restored
  from `<OSOBA_1:wołacz>` where the mapping held "Janowi Kowalskiemu", changes the stem, and every
  such answer was reported as naming a person nobody sent.
- **A surname alone in another case is masked the first time a document is indexed.** "Jan
  Wróbel" gave the store the surname, but "Wróblowi" and "Wróbla" further on went to the index in
  the clear until the document was indexed again. The document is now masked once more with what it
  is about to store, and only when that finds a value outside everything the first masking masked,
  also behind a soft hyphen. A document where it does takes about a fifth longer, one where it does
  not as long as before.
- **A surname of three letters is masked in its other cases.** After "Katarzyna Lis" and "Tomasz
  Kot" were masked in a turn, "Przekaż Lisowi notatkę." and "Przekaż Kotowi i Nowakowi." sent
  "Lisowi" and "Kotowi" in the clear, while "Nowakowi" was masked: a known value shorter than
  four letters is never masked inside a longer word, so that "Jan" leaves "Janusz" alone, and a
  case ending glued on made one. A person's one-word name of three letters is now masked with
  one person's case ending after it, "Lisa", "Lisowi", "Lisem", "Lisie", "Bąkiem", in a turn, in
  `mask_known_values` and in the gateway's last check, `leaked_tokens`. Only such an ending
  counts: "Lista", "Kotara" and "Lisowski" stay, and so does a case in lowercase, "lisowi", which
  is the animal's. The family's plural is left as it was, since "Kurów" and "w Kurowie" name a
  town as often as the Kurs. A name first masked in another case, "Grzegorzem Lisem", gave its
  surname in that case only, so "Lis" and "Lisowi" went out in the next message; the nominative,
  where the rules read it for sure, now gives the surname too, and "Kowalski" after "Jana
  Kowalskiego" is masked as well.
- **A surname's cases that its stem gives are masked where a capital tells a name.** After "Adam
  Kozieł", "Paweł Wróbel" or "Anna Duda" was masked, the surname alone was masked too, but not
  "Koziołowi", "Kozła", "Wróbla" or "Dudzie", which do not begin with it. A surname now gives
  such cases: with a vowel that drops ("Wróbla", "Kozła", "Krawca", "Bednarka"), "ie" written
  "io" ("Koziołowi"), "ó" written "o" ("Mroza"), a locative that softens the last consonant
  ("o Kocie"), and the cases of a surname in -a, for a man and a woman alike ("Dudy", "Dudzie",
  "Sową"). After a name in a case the rules cannot read, "Adama Kozieła", a first name in no
  nominative tells the surname's case, so "Kozieł" and "Koziołowi" are such cases too, of
  "Kozieł" or "Kozioł". These are declined, not read, and many are ordinary words as well, so
  each is masked as a whole word and only where a capital tells a name: inside a sentence, and
  not next to another capitalised word other than a first name or a form of address. "Przekaż
  Dudzie notatkę" and "Umowa Kozieła" are masked; "Zimą jest zimno", "Wody nie ma", "w Zielonej
  Górze", "Góry Sowie", "Sowieci" and "Sokołów Podlaski" stay, and so does a case opening a
  sentence, "Kozła nie było", as on 0.4.1. Lowercase "kozioł", "wróbla" and "o sowie" stay. A
  surname that declines as an adjective keeps its own forms, "Bielska" and "Bielskiej", whatever
  case the first name stands in, and one in -owa, "Nowakowa", gets no noun's cases. "Kamila
  Kozieła", whose first name may be a woman's in the nominative, gives no guess at the surname.
  A cost remains: a surname that declines as an adjective in another way gets a noun's cases all
  the same, so after "Anna Biała" a capitalised "Biały" inside a sentence is masked too.
- **In a search index, a surname's case the rules cannot read is masked and finds its person.**
  A capitalised word alone is looked up in the store by the nominatives it may come from, where
  its capital tells a name, so "Koziołowi", "Kozieła" or "Kozła" in a question is masked once
  "Adam Kozieł" was indexed; it went out in the clear without the spaCy model and as a company
  with it. It takes the stored surname's token, in a question and in a document, so a search for
  the person finds the passages that name him alone in any case. No rule can say whether "Kozła"
  is Kozieł's or Kozioł's, both being surnames, so a new pseudonym scheme could not join them
  without joining two people; the store can, holding one of them. Where it holds both, or the
  word's own spelling, or where the text or the conversation names another person the word is a
  case of, such as "Jan Kozioł", the word keeps the token its own spelling gives. Under one
  token a passage keeps one spelling, as for "Wróbel" and "Wróbla" before, so a passage that
  names both "Kozieł" and "Koziołowi" restores the second as the first. The store keeps the
  surname alone, not its cases, and no stable token is computed differently, so an index needs
  no rebuilding.

  The agent benchmark has these cases now, "Lisowi", "Lisa", "Dudkowi", "Koziołowi" and
  "Sowie" next to "Lista" and a goat, "kozioł". With the spaCy model its numbers do not change,
  2 leaks of 250 and 5 tokens for nothing; with the rules alone the 5 new surnames no longer leak
  and nothing is masked for nothing. The parts of a value and the cases of a surname are worked
  out once per call and forgotten with its other values, and a case is found by looking each
  word of a text up, so a turn of 400 people is masked as fast as before.
- **The town after a Polish postcode, and in a form field, is masked in capitals too.** Places
  came from the spaCy model alone, which reads a town written in capitals only when it knows it,
  so "UL. LIPOWA 5, 26-600 RADOM" and "MIEJSCE URODZENIA: RADOM" left the town in clear, as
  every address and town printed in capitals by a form or an OCR pass could. A rule now masks the
  town after a postcode on the same line and after "Miasto:", "Miejscowość:", "Miejsce urodzenia:",
  "City:" and the like, in any case and without a model, up to a label such as "NIP" or "tel."
  after it; a range such as "10-200 PLN" is no town. Without a model the sample documents are
  masked 93% whole instead of 86% and the agent's calls leak 26 values instead of 35, nothing
  masked for nothing in either; with `pl_core_news_md` the samples go from 98% to 99%, and on
  OpenPII's test part cities from 78% to 84% and all values from 3,733 to 3,764 masked whole,
  with the same 306 spans outside them. KPWr's real text, which writes no postcodes, is unchanged.
  The ML filter is now also checked to drop no name the model finds in hard cases: a long surname
  in the instrumental, small towns, surnames that are words, names from Ukraine and Turkey.

## [0.4.1] - 2026-11-19

A patch release: the fixes from an independent review of 0.4.0, each reproduced before it was
fixed, and a few additions. Nothing that worked stops working the same way, and the stable tokens
are computed as before, so an index needs no rebuilding. With the default guards a long text is
masked in time that grows with its length again, 100 KB in 2.9 s instead of 13 s, and a document
of 3,200 passages is cut in 1.5 s instead of 19 s. Numbered tokens take the spellings the stable
ones take for one value, and a value written with letters that only look Latin keeps its token.
The command line restores masked text with `--restore`, the gateway hands a client the call's
mapping when started with `--pii-map`, and CI runs on Windows too.

### Added

- **`polanon --restore` and `polanon --json`.** The command line masked but could not put the
  originals back: `--restore --mapping mapping.json` now restores masked text, such as a model's
  answer, from arguments, `--file` or standard input, a person named in another case included,
  and leaves a token the mapping does not hold as it is. `--json` writes one JSON object to
  stdout for a script, the text and the mapping unless `--mapping` takes it, instead of the text
  there and the mapping on stderr. A mapping file that is not one is refused without quoting it.
- **The gateway hands a client the call's mapping when the operator allows it.** Started with
  `--pii-map`, it answers a request with `"return_pii_map": true` with the mapping of the call,
  token to original, under `return_pii_map`: in the answer of chat completions, the Responses
  API, Anthropic's Messages API and embeddings, and in the last event of a stream, which for
  chat completions is a chunk of its own before `[DONE]`. A token the client wrote itself is left
  out. The provider never sees the field, a value that is not true or false is refused before
  anything is sent, and without `--pii-map` a request for the mapping is refused, since with
  stable tokens it tells which token stands for which value. Proposed by macieksonik in
  [#30](https://github.com/boromat/polanon/pull/30), with the reasons, the design and the first
  code; the request there to send the system prompt unmasked is answered by `--allow` and
  `--allow-file`, which leave the assistant's and its company's names readable.
- **The Haystack maskers take `mode` and `ml_filter`.** `PolanonDocumentMasker` and
  `PolanonQueryMasker` built the spaCy guard with its defaults only, so a pipeline could not ask
  for the paranoid mode or leave the decision to the hand-written filters. Both now pass them on
  as `default_guards` takes them, refuse a wrong value when they are built, and keep them in a
  saved pipeline; a pipeline saved before loads with the defaults.
- **CI runs the tests on Windows.** The package says it runs on any OS, and its command line
  reads Windows's code pages and UTF-16 and writes UTF-8 to the Windows console, but every job
  ran on Linux. A job on `windows-latest` now runs the whole suite with the spaCy model.

### Fixed

- **A long text is masked in time that grows with its length, not with its square.** The ML
  filter of 0.4.0 read the whole text again for every span the spaCy model found: whether the
  text is English, how often the span stands in it, and the language of the span's line, which
  in a text on one line, as a tool's JSON is, is the whole text. 100 KB of Polish prose took
  13 s to mask instead of 2.5 s without the filter, and the gateway masks one call at a time.
  Each of these is now read once per text and per line, and 100 KB takes 2.9 s. What is masked
  does not change.
- **A PESEL right after its label is masked whole however its digits are grouped.** Only the
  whole number, the birth date apart from the serial number and one digit per box were read as
  a PESEL. Grouped 3-3-3-2, "PESEL 508 101 123 54" went out as `PESEL <TELEFON_1> 54`, its last
  two digits in clear, and split after the fifth digit, "PESEL: 50810 112354", it was not masked
  at all. After a PESEL label eleven digits split by single spaces or dashes anywhere are one
  PESEL; without the label such groups still are not, since an order number has their shape.
- **The command line prints the masked text before the mapping.** Standard output is buffered
  and standard error is not, so in a terminal, or with both sent to one file, the mapping came
  first. The masked text is now flushed before the mapping is written.
- **`--mapping` narrows a file that already exists to its owner.** The mapping, which holds the
  originals, was created readable by its owner only, but a file already there kept its mode, so
  one left at 0644 by an earlier run or another tool stayed readable by everyone on the machine.
  It is now set to 0600 before anything is written to it, where the OS has such modes.
- **A document in many passages is cut in time that grows with its length.** `mask_chunks` and
  `index_chunks` mask the passages as one text and cut it apart again, and each passage read
  every masked range of the whole document: 800 passages took 1.4 s, 3,200 took 19 s. Each
  passage now finds its own ranges by halving, and 3,200 take 1.5 s. The test that guarded this
  with a limit of 5 s for 800 passages failed under `pytest --cov` on slower machines, and
  passed while the time still grew with the square; it now checks that four times the passages
  take less than eight times as long.
- **A value with a token is masked when written with letters that only look Latin.** "Jan
  Kowalski" with a Cyrillic a and o in it reads as the same name to a person and a model, but
  it went out in clear, in the next text and in the same one, and the gateway's last check
  before a call leaves did not see it either. The search for values with a token now reads the
  Cyrillic and Greek letters that look Latin as the Latin ones, and such a spelling keeps the
  value's token. The stable tokens are computed as before, so an index needs no rebuilding.
- **Two spellings of one value share a numbered token where they share a stable one.** With
  numbered tokens "jan.kowalski@example.com" and "jan.kowalski [at] example.com" were
  `<EMAIL_1>` and `<EMAIL_2>`, and so were a phone with and without +48 and an account with
  and without "PL", while the stable tokens took each pair for one value. A value now keeps its
  token in every spelling its stable token covers; a person named in another case still gets
  the token with that case. The keys behind this and the lookalike letters are worked out once
  per call and forgotten with the call's other values, so a call of 400 KB of an AI agent's
  history is masked as fast as in 0.4.0.
- **A KRS number after its label is a KRS number.** One ten-digit number in eleven passes the
  NIP checksum, and "KRS 0000012345" went out as `KRS <NIP_1>`: masked, under the wrong name. A
  number right after a KRS label is now left to the KRS rule, unless a NIP label stands before
  it.
- **The ML filter reviews spans only with the spaCy model it was fitted on.** Its weights read
  the word vectors of `pl_core_news_md`, but it ran with any Polish model: on the vectors of
  `pl_core_news_lg`, another space, and on `pl_core_news_sm`, which has none, where the weights
  of the vectors silently counted for nothing. With another model the hand-written filters now
  decide alone, as with `ml_filter=False`; with `pl_core_news_md` nothing changes.
- **A zero-width space between a first name and a surname reads as a space.** The guards drop
  invisible characters, so "Jan" and "Kowalski" with only a zero-width space between them were
  read as one word, which no rule takes for a person, and only the spaCy model masked them.
  Where such a space stands between a lowercase letter and a capital, it is now read as the
  space it stands for; inside a word it is still dropped.
- **The tests make no network calls with Haystack installed.** Haystack's telemetry, on by
  default, looked up its server four times during `tests/test_haystack.py`, while CONTRIBUTING
  promises tests without network. The tests now switch it off, and the README and the Haystack
  page say how to switch it off where nothing but the masked calls should leave the machine.
- **A stream the provider breaks off keeps its last words.** When the provider broke off a
  streamed answer with a connection error, the gateway ended the stream without the text it was
  still holding back in case it began a token, so an answer that stopped on "Tak, <OSOBA"
  reached the client as "Tak, ". It now sends that text first, as it already did for a stream
  that ends without finishing. Nothing leaked, since what is held back is still masked.

## [0.4.0] - 2026-11-18

A minor release, since masked text changes shape: a person named again in another case goes out
as `<OSOBA_1:celownik>`, which `TOKEN_PATTERN` does not match. Code that reads masked text for
its tokens should use the new `CASED_TOKEN_PATTERN`; restoring needs no change, as every restore
already understood such tokens. The spaCy guard gets an ML filter, on by default: on OpenPII's
test part polanon still masks 3,733 of 5,255 values whole and raises 306 false alarms instead of
434, eight times fewer than Presidio's 2,641, and `ml_filter=False` switches it off. Logins
written from a name are masked whole, with their surname, and English words that are forms of a
first name stay words.

### Added

- **An ML filter for the spaCy guard, on by default.** In the normal mode a logistic regression
  drops more of what the Polish model reads as a name; `default_guards(ml_filter=False)` or
  `NerGuard(ml_filter=False)` leaves the decision to the hand-written filters alone. It weighs the span's shape, its words and the words around
  it, their vectors in the spaCy model, and whether a rule found something there, once every
  guard has read the text. It was fitted on OpenPII's Polish rows and KPWr's train part, which
  no benchmark reads, chosen by cross-validation by document, and its thresholds were set end to
  end on dev parts, with a margin. On a part held out until it was done, measured once, it masks
  the same 4,878 values whole and leaves 400 spans outside the annotations instead of 539; on
  OpenPII's test part, 306 instead of 434, the same 3,733 values; KPWr, the agent's calls and the
  sample documents are unchanged. It costs about half a millisecond a text, against twelve for
  the spaCy model, and it learns nothing from the texts it masks. `benchmarks/ml_filter_data.py`,
  `ml_filter_train.py` and `ml_filter_tune.py` rebuild it, and `run.py`, `run_agent.py` and
  `run_external.py` take `--no-ml-filter` or `--without-ml-filter` to compare. The masking reads
  its weights in plain Python; numpy only fits them. With it, polanon has 306 false alarms on
  OpenPII's test part to Presidio's 2,641, eight times fewer.

### Changed

- **One person is one number in every case, also without a key.** Each case of a name went out
  as a token of its own: "Jan Kowalski złożył wniosek. Proszę odpisać Janowi Kowalskiemu" became
  `<OSOBA_1> złożył wniosek. Proszę odpisać <OSOBA_2>`, and the model read two people. A form of
  a person who already has a token now takes that token with its case after a colon,
  `<OSOBA_1:celownik>`, so the model sees one person in the case the text used. Restoring already
  understood such tokens and declines the name back; a case is written only where declining the
  kept form gives exactly the text's spelling, so restoring the masked text still gives the text
  back, and any other form, one in capitals for instance, keeps a token of its own. The mapping
  holds no new entries for the other cases. Masked text may now hold such tokens:
  `CASED_TOKEN_PATTERN`, new in the package, matches a token with a case or without, where
  `TOKEN_PATTERN` matches one without. Text masked before and sent again keeps them whole, the
  token instructions tell the model what they mean, and a stable token from a key carries no
  case, since an index searches for it as it is.

### Fixed

- **English words that are forms of a first name stay words.** Three of the names 0.3.9 took
  from the PESEL register have a form that reads as an English word once a chat drops its
  Polish letters: Alona's "Alonę" is "alone", Nika's "Nice" is "nice" and Maxim's "Maxima" is
  "maxima". In lowercase text, an agent's English tools and logs among it, "alone", every word
  holding it such as "standalone", and "nice" were masked as people. Nothing leaked, but the
  model read a token where a word stood. Such forms are now treated as "Kalina" is, a name next
  to its surname and a word on its own, and every form of the register's names was checked
  against the English of Python's documentation. No benchmark loses a value, and on OpenPII one
  span outside the values goes.
- **A login written from a name is masked whole, and so is the surname in it.** "jan.nowak",
  "anna.kowalczyk", "t.malinowski" or "jan_kowalski", the way an account, a home directory or an
  address book writes a person, went out as `<OSOBA_1>.nowak`: the first name was masked and the
  dot ended it, so the surname reached the model next to the person's token, and a check that
  looks for the masked values in the outgoing text could not see it. A lowercase login of a first
  name or an initial, one dot, "_" or "-", and a word that reads as a surname is now one person.
  The surname in it, and in the local part of an e-mail address shaped the same way,
  "anna.kowalczyk@example.com", joins the known values, so "Kowalczyk" further down and the other
  logins made of it, "akowalczyk", are masked as well. A surname of five letters now gives a
  login when a dot, "_" or "-" stands next to it, "nowak_j"; glued straight on it still takes
  six, so "nowakowie" stays a word.
- **The label of a field no longer goes inside a person's token.** The Polish spaCy model reads
  a word of software English before a surname as a first name: "Login Kowalski", "Email Nowaka"
  and "Admin: Ola Kowalska" came back as one person each, so the model saw `<OSOBA_1> nie
  działa` where the text said that a login does not work. Nothing leaked, but the label was
  hidden with the name. Such words at the front of a person are now cut off, and the rest of the
  span is masked as before. The list of those words leaves out every word that is also a first
  name or a surname, so "Grant Nowak" stays whole, and the paranoid mode keeps the span as the
  model found it.

## [0.3.9] - 2026-11-17

What public Polish data showed polanon missing, fixed, and a benchmark that keeps measuring on
data polanon was never tuned on. On 1,000 Polish texts of ai4privacy's OpenPII that no fix was
made from, the values masked whole with `pl_core_news_md` rise from 63.2% in 0.3.8 to 71.0%,
with 435 spans outside them instead of 432; Presidio, set up the same way, masks 65.8% with
2,641. Driving licence numbers are a new type, e-mail addresses, streets and identifiers with a
typo after their label are masked whole, and 630 first names of the PESEL register are known
without a model. Nothing that worked before stops working, so this is a patch release, as
CONTRIBUTING.md describes.

### Added

- **Driving licence numbers, after their label**, as the new type `DRIVING_LICENCE` with the
  token `<PRAWO_JAZDY_1>`: "Numer prawa jazdy: 01234/15/1234", "driver's license number:
  D1234-5678-9012". No rule knew them, and an HR record or a rental agreement sent them in
  clear. The shape differs by country, so the label is what makes a run of letters and digits
  one, and it must hold a digit: "prawo jazdy kategorii B" names no number. The number may
  stand in brackets or after a dash, after "kat. B" or a remark such as "(jeśli dotyczy)",
  and a tachograph's driver card, "karta kierowcy", is read the same way.
- **First names from the PESEL register**: the 630 names borne by at least 1 000 people in
  Poland that the hand-written lists lacked, from the register's lists of 22 January 2025 that
  the Ministry of Digital Affairs publishes on dane.gov.pl under CC0. The names polanon knows
  without a language model now cover about 98% of women and 96% of men in the register, up
  from 87% and 86%: Kazimiera, Sylwester, Marlena, and the Ukrainian and Belarusian names
  Poland's residents bear, Oleksandr, Tetiana, Nataliia, written as the register writes them.
  A form that is also an ordinary word, "inna", "melisa", "sylwestra", "idę", is treated as
  "Kalina" is, and Max, Mark, Frank, Roger, Pascal, Christian and Aurora are left out as the
  English words an agent's tools and logs are full of. Without the model, people found whole in
  the training part of CLARIN-PL's KPWr rise from 39% to 45%, and in the agent benchmark
  "Erik Holm" opening an English sentence no longer leaks: 2 of 243 values reach the model with
  `pl_core_news_md`, down from 3.
- **A benchmark on public Polish data polanon was never tuned on**, `benchmarks/run_external.py`.
  It downloads the Polish rows of ai4privacy's OpenPII (CC-BY-4.0), the test part of CLARIN-PL's
  KPWr (CC-BY-3.0) and GUS's TERYT street catalogue (CC-BY-4.0) on first use, keeps none of them
  in the repository, and scores polanon, and Presidio if asked, as `benchmarks/run.py` does.
  OpenPII is shuffled with a fixed seed: the first 1,000 Polish texts were read to find what the
  fixes above fix, the next 1,000 never were. On those, with `pl_core_news_md`, polanon masks 71%
  of 5,255 values whole with 435 spans outside them, and Presidio 66% with 2,641; on KPWr both
  find 90% of people.

### Changed

- **The README shows polanon at work and how it compares.** The terminal demo, now an animated
  SVG drawn by `benchmarks/terminal_demo.py`, shows the gateway in Docker next to the library
  and ends on the scores against Presidio. `benchmarks/comparison_chart.py` draws those scores
  as a chart under "How it compares", and a button at the top opens the demo that runs polanon
  in the browser, with nothing sent anywhere.

### Fixed

- **An e-mail address with letters from outside Polish is masked whole.** Only Polish letters
  were accepted next to the Latin ones, so `françois.dupont@example.com` was masked from its "ç"
  on and "franç" went to the model; a German, Czech or Scandinavian name in an address lost the
  same way, and one made of such letters alone was not masked at all. Every letter of any
  alphabet now counts, in the local part, the domain and the bracketed `[at]` form. Found by
  measuring on the Polish rows of ai4privacy's OpenPII, where 24 of 537 addresses leaked so.
- **A NIP, ID card or payment card number right after its label is masked with a typo in it**,
  as a PESEL already was. Without the label the checksum decides, and a number one keystroke
  off its real value after "NIP:", "numer dowodu osobistego:" or "numer karty kredytowej" went
  out in clear. "Numer ubezpieczenia społecznego", which a translated form writes for the PESEL,
  is read as a PESEL label too. The same numbers without a label are left as they were.
- **A street with "nr" before its house number, and a street in form fields, are masked.**
  "przy ulicy Długiej nr 36" or "al. Mickiewicza numer 228": the "nr" ended the street, and the
  street with its number went out in clear. A form or a CRM export writes the street and the
  number in fields of their own, "Ulica: Kwiatowa", "Numer domu: 8A", "house number: 5", with
  no "ul." and no postcode next to them; such a field is masked once it has its colon, so
  "ulica handlowa nr 1" in a sentence stays as it is.
- **A name with initials is one person**: "George W. Bush" went out as `<OSOBA_1> <OSOBA_2>`
  and "C. Alexander i S. Ishikawa" as four people, since one detector stopped at an initial and
  another started after it. Nothing leaked, but the model read two people where there was one.
  Two person spans one space apart are now joined when the space follows an initial or comes
  right before one; two names side by side without an initial stay two.
- **Streets as the TERYT register names them are masked whole.** Every one of the 50 449
  street names in GUS's TERYT catalogue of 16 November 2026, written with its house number,
  was run through the rules, and 91.4% came out masked whole. Missed were numbers in a name
  ("ul. 1000-lecia", "10-go Pułku Piechoty", "83. Pułku Strzelców"), initials ("ul. A.
  Słonimskiego"), titles beyond the usual few ("inż.", "mgr", "adw.", "kmdr"), small words and
  years ("Nad Stawem", "Bohaterów Wojny 1920 r."), a name in quotes or opened by "im.", and
  the kinds "Wybrzeże", "Nabrzeże", "Trakt", "Pasaż", "Zaułek" and "bulw.". Now 95.3% are,
  98.0% of those with "ul.", with no new span on any other benchmark.

## [0.3.8] - 2026-11-17

The gateway as a Docker image, for a tool that is already written: one command, and the tool
gets a base URL and a key. The library is the same as in 0.3.7, so this is a patch release, as
CONTRIBUTING.md describes. `docker run ghcr.io/boromat/polanon-gateway:0.3` starts the gateway
with the spaCy model inside, and the README now opens with it and with the library side by side.

### Added

- **The gateway as a Docker image**, `ghcr.io/boromat/polanon-gateway`, with the spaCy model
  inside, for Intel and ARM machines, published with every release and tagged with the version,
  the minor version and `latest`. In the container the gateway listens on every interface, so it
  starts only with `POLANON_GATEWAY_KEY`; it runs as a user without privileges and reports its
  health to Docker. CI builds the image and tries it on every change.
- **Two ways to start, at the top of the README**: the gateway in Docker for a tool that is
  already written, Claude Code among them, and the library for one's own code.

## [0.3.7] - 2026-11-17

Anthropic's Messages API in the gateway, names the operator leaves readable, an account number
that no longer comes out half a card, and a name a tool result gives late that is masked where
it came earlier too; nothing that worked before stops working, so this is a patch release, as
CONTRIBUTING.md describes. `polanon-gateway` now masks `/v1/messages` too, streamed or not, for
an app on Anthropic's SDK or Claude Code, `--allow` and `--allow-file` leave the assistant's
own name and its company readable while the rest of the prompt is masked, and an agent's call
the last check refused for such a name now goes out masked.

### Added

- **The gateway speaks Anthropic's Messages API.** `polanon-gateway --upstream
  https://api.anthropic.com/v1` serves `/v1/messages`, streamed or not, and
  `/v1/messages/count_tokens`, for an app on Anthropic's SDK or Claude Code pointed at it. The
  system prompt, the messages, the tools with their `input_schema` and the metadata are masked;
  a tool's input comes back restored, in a stream too, and the note about tokens joins the system
  prompt. A thinking block passes as the model wrote it both ways, since the provider checks its
  signature, and the last check still searches it. The client's key passes on as it came, as
  `x-api-key` or as a bearer token; the operator's `POLANON_UPSTREAM_KEY` goes as `x-api-key`
  instead, and a gateway key is accepted either way and never sent on. A base URL ending in
  `/v1`, the one an OpenAI client is given, works too, although Anthropic's SDKs add `/v1`
  themselves and asked for `/v1/v1/messages`. `mask_messages_request`,
  `restore_messages_response` and `MessagesStream` in `polanon.gateway.payloads` do it without
  a server.
- **`polanon-gateway --allow NAME` and `--allow-file PATH`** leave readable the names the model
  has to see as they are: an assistant that speaks for a company has its own name and the
  company's in its prompt, and masked they made it introduce itself as a token. Unlike the
  well-known names, the operator's own release a person the name guard found too; a denylist
  entry stays masked, and everything else in the prompt is masked as before. The banner counts
  them. Asked for in [#30](https://github.com/boromat/polanon/pull/30), in place of sending the
  whole system prompt unmasked.

### Fixed

- **A value recognised late in a message is masked where it came earlier in it too.** An
  agent's tool returned JSON naming a person first in a list of tags, where nothing recognised
  the name on its own, and then in a sentence that did. The tags had been masked before the
  name was known, so the gateway's last check found it there and refused the call, and the
  agent got an error three times; a surname alone in such a place, which the check does not
  look for, would have gone out. `MaskedTurn.mask_messages()` now masks a message once more
  when the mapping grew while it was masked, not only after, the Responses API's input items
  too, and `mask_data()` does the same for a whole value. The guards remember what they found
  in a text, so the second look costs little more than the rules.
- **A path the gateway refuses is named in its 404 as the client sent it**, with its `/v1`, not
  as the gateway read it: a client that asked for `/v1/v1/messages` was told the gateway does
  not serve `/v1/messages`, the one path it had just been told it serves.
- **An account number with a typo is masked whole as an IBAN, and never as a card.** A request
  typed "konto PL61 1090 1014 0000 0712 1921 2974", a digit or two off a real account: the IBAN
  failed its checksum, and sixteen digits from its middle passed Luhn, so they were masked as a
  card while the country, the check digits and the last eight digits went out in the clear.
  After an account label, "konto", "nr konta", "rachunek bankowy", "IBAN" or "account", a
  number of its country's registered length, or the 26 digits of a Polish account, is now an
  IBAN whatever its checksum, as eleven digits after "PESEL" are a PESEL. Without a label the
  checksum still decides, but a card is no longer read out of a number shaped as an account.

## [0.3.6] - 2026-11-15

Two modes for the language model, a benchmark of an AI agent's calls, and far fewer words masked
for nothing; nothing that worked before stops working, so this is a patch release, as
CONTRIBUTING.md describes. The spaCy guard now leaves out what it reads as a name in English
prose, code and identifiers, a place typed in lowercase among them, so an agent's prompt, tools
and results stay readable: in the benchmark's calls 5 of 307 token uses hide nothing, against 110
of 410 in 0.3.5. `mode="paranoid"`, `polanon-gateway --paranoid` and `polanon --ner --paranoid`
mask all of it instead. A birthday under a JSON key and a login made of a known surname are now
masked, and the gateway can send images and files on unmasked when told to.

### Added

- **`polanon --ner --paranoid`** masks with the spaCy guard in `mode="paranoid"`. Without `--ner`
  the flag is refused, since it changes nothing without the model.

- **`polanon-gateway --paranoid`** masks with the spaCy guard in `mode="paranoid"`, and the banner
  says so. Without the model the flag changes nothing, and the banner says that too.

- **`mode="paranoid"` masks every name the spaCy model finds.** The filters that keep an AI
  agent's English, code and identifiers readable let a little through by design: a name opening
  an English sentence, a word in inline code, a place typed in lowercase. `default_guards(mode=
  "paranoid")` and `NerGuard(mode="paranoid")` keep every span with a letter in it instead. On
  the agent's calls of the benchmark only what no guard finds leaks, 1 of 243 marked
  occurrences against 3 in the default `mode="normal"`, and 386 of 696 token uses hide nothing,
  against 5 of 307. On the sample
  documents it masks the same 187 values, with 8 over-masked spans instead of 6. The rules are
  the same in both modes. `benchmarks/run.py` and `benchmarks/run_agent.py` take `--paranoid`.

- **A benchmark of an AI agent's calls, and of what comes back.** `benchmarks/agent_corpus.py`
  holds eight invented calls of a personal assistant as its client sends them to a model, seven
  to Chat Completions and one to the Responses API: an English system prompt with a Polish memory
  of its user, sixteen tool definitions, and the JSON its tools return from a smart home, a web
  search, a shell, a mailbox, a contact book and a file, with code, a traceback, a system log,
  keys, a lease with two PESEL numbers, and mail in German and Ukrainian among it. The 103 values
  that must not reach the model are marked where they are written. `benchmarks/run_agent.py`
  masks each call as the gateway does and counts what still reaches the model and the tokens
  that hide nothing, with their uses. It then restores the model's answer to each call, written
  with the call's tokens and the cases the Polish note asks for, as text, as a whole response and
  as a stream cut at every place, and scores each line and argument against what a reader should
  get back. With `pl_core_news_md`, 3 of 243 occurrences reach the model and 5 of 307 uses hide
  nothing, against 5 and 110 of 410 in 0.3.5; 39 of 40 lines come back exact and none wrong.
  `tests/test_agent_benchmark.py` holds all of it as bounds, and CI prints the tables.

- **The gateway can send what it cannot mask, when told to.** `polanon-gateway
  --pass-unsupported` sends an image, a file or another part it cannot mask to the provider as it
  is, unmasked, and masks the text around it, for an operator who wants the model to see a photo
  or a document sent to an agent. The banner says so. `MaskedTurn(unknown_blocks="keep")` and
  `mask_responses_request(pass_unsupported=True)` do the same in code. Without the flag such a
  call is still refused, and `--drop-unsupported` still leaves the content out; the two flags
  exclude each other.

### Changed

- **`WELL_KNOWN_NAMES` holds hardware an agent names**: Dell, Lenovo, Samsung, Roborock and HACS,
  the store of Home Assistant's add-ons. In the agent's calls of the benchmark "Dell" was masked
  as a company eight times in one call, "Roborock" as a person and "HACS" as a place.
- **`WELL_KNOWN_NAMES` holds the platforms an AI agent names**: OpenRouter, DeepSeek, Hugging
  Face, Ollama, LM Studio, Claude Code, Hermes Agent, Nous Research, Home Assistant and its "HA",
  GitHub, GitLab, Docker, Linux and Ubuntu. An agent driving a smart home named "HA" 117 times in
  one call, and the Polish model took it for a place each time: the model saw a token in every
  tool description and result in place of Home Assistant. With the list, as the gateway uses it,
  they go out as written.

- **spaCy reads a text once.** A chat sends its whole history with every call, and an agent its
  system prompt and the descriptions of its tools too: masking an agent's call of 105 messages
  took 28 seconds, 20 of them in spaCy reading some two thousand texts it had read in the call
  before. `NerGuard` now remembers what it found in up to 20 000 texts (`cache_texts`, 0 turns it
  off), under each text's SHA-256 digest, never the text itself; the same call took 13 seconds.
- **The search for known values is prepared once per set of values.** Every text of a call is
  masked and checked against the whole mapping, and the search for its few hundred values, with
  each value's keys, was built anew for each of some 2,700 texts. It is now kept for the latest
  values, and the gateway drops it after each call (`polanon._matching.forget`), so a call's
  values stay in memory no longer than the call. Masking the agent's call of 105 messages now
  takes 8 seconds and its last check 1 instead of 13 and 3.5.

### Fixed

- **The gateway's last check no longer refuses an agent's history over names from code.** With
  Home Assistant's tools, a word of a tool's JSON result the masking took for a name, "service"
  or "text", also stood in a JSON key, a tool call's id, a type such as "reasoning.text", a
  tool's name or the parameters a tool requires, which the masking leaves as they are, and every
  call was refused. The check now reads the payload as the masking does: a JSON text value by
  value, and those names from code, written without a space, not at all. Every other text, every
  value and a key with a space in it are searched as before.
- **A value found while earlier messages are masked once more** is masked in all of them. A
  message masked before the mapping last grew is masked again with the whole mapping, and doing
  so can make the mapping grow once more: in an agent's history of 115 messages a piece left over
  from a losing detection became a new value then, a message re-masked just before kept it, and
  the gateway's last check refused the call. `MaskedTurn.mask_messages` and the gateway's
  Responses API masking now repeat the pass until the mapping stops growing, at most four times
  (`polanon.turn.MASKING_PASSES`).
- **A number, a quote, a literal of code and a small English word** are no longer names. In an
  agent's tool results the Polish model tagged "2026" as a company, `File "` of a Python
  traceback and Python's "None" as people, and "has" and "before" on lines it read as Polish. A
  span of digits alone, one with a double quote, a literal such as "None", "True" or "null", and
  one English function word in lowercase are now dropped on a line of any language; the rules
  still find the numbers that matter. The benchmark is unchanged.
- **A model's English with a Polish quote in it** is read as English. An agent's model reasons in
  English and quotes the user in Polish, and one Polish letter in the quote made the whole line
  Polish, so "The user asks" and "the model" went out as tokens. A line is now Polish by its
  Polish words, a word with a Polish letter counting as one, and what stands in quotation marks
  is left out of the count. In a text that is plainly English as a whole, a model's reasoning or a
  manual, a line too short to show a language, such as "Possible causes" or "Max", is read as
  English too; in a Polish text it stays as it was. The benchmark is unchanged.
- **A piece of a longer word, a Python traceback and more small English words** are no longer
  names: "service" of `ha_call_service` was a company, "File" of `File "/srv/app.py", line 12` a
  place, and "while" in a Polish sentence a place too. A span glued to a letter, a digit or a "_"
  is dropped, but not after a line break written out as `\n`, as an escaped JSON string has it,
  so `Kontakt:\nAnna Lindqvist` still names her. The benchmark is unchanged.
- **A span that opens with an English small word** is no name on a line that shows no language
  either: a tool's description "That's the limit" gave the person "That's", masked 64 times in
  one agent's call once it was known; "This Week" was a company. The benchmark is unchanged.
- **A place or a company of one word in lowercase** is no longer masked, on any line. Polish
  writes both with a capital letter, and in lowercase the Polish model found English words of
  the manuals in an agent's tool results instead: "text", "context" and "service", masked 54, 25
  and 38 times in one call once known. The price is a place or a company typed in lowercase in a
  chat, "jadę do gdyni" or "pracuję w orlenie", which now goes out as written; a person in
  lowercase is still masked. The benchmark masks what it did, with one stray span fewer.
- **An English small word ends a name on every line.** A span that opens with one is dropped on
  an English or a Polish line too: "That's" stood after a dash in mid-sentence on an English line
  and was masked 76 times in one agent's call once known, and a Polish manual quoting English gave
  "Before" and "the model". A span that holds one in lowercase is cut there, and a piece stays
  when it has two capitalised words or a Polish first name: "Maria Lindqvist at Northwind
  Traders" gives both names, "tokens and passwords" none. "Will" and "May" are first names too,
  so a span they open with a capital letter is read as before.
- **A word in inline code is no name.** An agent's Polish answers named a button `Uncheck`, and
  the Polish model took it for a person on line after line: masked 85 times in one call once
  known. A span between two backticks of its line, a line break written out as `\n` ending one
  too, is now dropped, unless it holds a Polish first name, as the login `anna.nowak` does.
- **A span without a letter is no name.** Under a Python traceback in an agent's tool results the
  Polish model took the carets for companies and places, a Markdown heading's "####" for a
  company and the offset of a timestamp, "808+00:00", for a place. What used to be dropped for
  digits alone is now dropped for having no letter at all.
- **The English name of a language is no place.** A Polish manual in an agent's tool results
  spoke of "Polish" and "English" texts, and the Polish model took both for places, "Polish
  names" and "Polish-first" for companies, masked 33 times in one call once known. A place or a
  company that opens with the English name of a language or a nation is now dropped; a real one,
  "British Airways" or "Czech Republic", is no secret either. A person is left alone: "German" is
  a Polish first name too.
- **A word after a model number is no person.** An agent's tool results listed a laptop's "M4
  Max" and a vacuum's "S8 Pro", and the Polish model took "Max" for a person, masked 44 times in
  one call once known. A person right after a word of letters and digits is now dropped, unless
  it holds a Polish first name: "12A Maja Nowak" is a house number and a woman.
- **A first name that is also a word, before a common surname in a chat,** is masked with it:
  `maja nowak` and `marek nowak`, typed in lowercase, went out with only the surname masked. Nowak,
  Wójcik, Woźniak, Kowalczyk, Kaczmarek, Krawczyk and Mazur in lowercase now settle the first
  name before them, in agreement with it, and `10 marek w ofercie` is left alone. In text that
  writes names with capitals they settle nothing, so `ani Kowalczyk` stays "nor Kowalczyk", and
  `maja` after a day, "od", "do", "końca" or "połowie" is May, not Maja: `od 1 maja nowak` keeps
  its month. Nor does such a surname claim a word in the next cell of a table. A thirteenth
  benchmark document, `common_surnames.txt`, holds the cases. Contributed by louisss1016 in
  [#28](https://github.com/boromat/polanon/pull/28), closing
  [#13](https://github.com/boromat/polanon/issues/13).
- **A product's tier, an identifier of code and a word with a digit are no names.** In the
  agent's calls of the benchmark the Polish model took a vacuum's fan speed "Max" for a person,
  masked 57 times once known, Python's `JSONDecodeError` and `HTTPError` too, and an invoice
  number for a place. A span of one word is dropped when it is a tier such as Max, Pro or Ultra,
  ends as the name of an error does, holds a digit without a Polish first name, or is written as
  code writes a name, with two capitals inside, `MediaPlayerEntity`, or an abbreviation run into
  a word, `HTTPServer`. One capital inside is not enough: a handle or a small company's name,
  "AnnaLis" or "ZielonyDom", is written so too, and so are MacLeod and DeVito. A span
  is cut at a semicolon, a pipe and a tab as at a line break, so a CSV row read as one company
  gives its cells apart. Token uses that hide nothing fall from 83 of 382 to 22 of 321, with the
  same values leaking, and the sample documents score as before.
- **The English of software is no name.** An agent's answers name buttons and settings in
  English inside Polish sentences, and the Polish model took "Uncheck" for a person, masked 48
  times in one call once known, "Authorization", "Scheduling" and "Privacy Policy" too. A span
  whose every word is a word of menus, settings and manuals, on a list of some 670 written for
  this library, is dropped unless it holds a Polish first name. Words that are also first names
  or surnames, such as Price, Grant or Page, are left off the list, so Hugh Grant is a person.
- **Chinese, Japanese and Korean text is no name.** A page in Chinese in the agent's calls of
  the benchmark gave the Polish model a "person" of six Chinese characters, and "Home
  Assistant。" with the full stop, which the list of well-known names no longer matched. A span
  whose every letter is Chinese, Japanese or Korean is now dropped, and the punctuation of those
  languages is trimmed off the ends of every span, in either mode, as a space is.
- **The parties of a contract are no names.** A Polish contract writes its parties with a
  capital letter, as defined terms, and in the lease of the benchmark the Polish model took
  "Najemcy" for a company. Najemca, Wynajmujący, Zleceniodawca, Zleceniobiorca, Zamawiający,
  Wykonawca, Sprzedający, Kupujący, Pracodawca, Pracownik, Strony and the like, in their cases,
  join the form words a span made only of is dropped; the person who is a party is still masked.
- **A birth date after "birthday", "birth_date" or "Geburtsdatum" is masked.** A contact book in
  the agent's calls of the benchmark gave the label "birthday", and the dates after it went out
  in the clear. The rule for birth dates now also reads "birthday", "birth date", "birth_date",
  "date_of_birth", "dateOfBirth", "Geburtsdatum" and "urodziny", with a quote or "=" between
  the label and the date, as code and JSON write them.
- **A date under a key that names a birthday is a birth date.** A tool's JSON is masked value
  by value, so the guards saw "1961-11-21" without the key "birthday" before it, and the date
  went out in the clear; in the agent's calls of the benchmark two birthdays of a contact book
  did. `MaskedTurn.mask_data`, `mask_messages` and the gateway now read a value under such a
  key, "birthday", "birth_date", "dateOfBirth", "dob" or "data_urodzenia", after the label of a
  birth date. A date under any other key stays readable.
- **A login made of a known surname is the person.** A backup's settings in the agent's calls of
  the benchmark held "user.name=Tomasz Malinowski" and the directory "/home/tmalinowski": the
  name was masked, the login went out. A word in lowercase that is a known surname of six
  letters or more with an initial, a dot, "_", "-" or digits around it, "tmalinowski",
  "t.malinowski" or "malinowski85", is now masked with the name. Letters after the surname count
  only after a dot, "_" or "-", so "malinowskie" stays the adjective it may be, and the surname
  alone in lowercase is still left as it is, since Zima, Kot or Wilk are ordinary words too.

## [0.3.5] - 2026-11-14

A new way back for names and fixes for agents, and nothing that worked before stops working: a
patch release, as CONTRIBUTING.md describes. The Polish note of `token_instructions` now asks the
model to write a person's case after a token; a token without one restores as before. Where the
Polish model read English as names it now finds less, so an agent's system prompt comes out with
fewer tokens, and the gateway masks the prose of tools it used to send as written.

### Added

- **A person comes back in the case the model asks for.** A token stood for the form the text
  wrote, so "wniosek pracownika Jana Kowalskiego" gave an answer "Szanowny Panie Jana
  Kowalskiego". The model may now write the case after a colon, `<OSOBA_1:wołacz>`, and the name
  comes back declined: "Szanowny Panie Janie Kowalski". The Polish note of `token_instructions`
  asks for it, with `<OSOBA_1:mianownik>` in a tool's arguments, and every restore understands
  it: `MaskedTurn.restore` and `restore_data`, `Anonymizer.restore`, `StreamRestorer` when a
  token and its case arrive cut apart, the Haystack components and both APIs of the gateway, a
  tool's arguments staying valid JSON. Declined are names of one or two words the rules read for
  sure, a listed first name and a surname such as Kowalski, Nowak, Bednarek, Mickiewicz or Duda,
  written in capitals, in lowercase or without Polish letters as the value was. A surname alone
  that may be a man's or a woman's, a foreign name, a company and a place come back as written,
  and the case is dropped. A token without a case restores as before, and an invented one with
  a case is reported by `unknown_tokens` and `sweep` as the token it declines.

### Fixed

- **Ordinary English words** are no longer masked as names by the Polish model. Reading an agent's
  English system prompt through the gateway, it tagged "result", "NOT", "Safety" and "the user's
  own" as companies, people and places: 89 tokens in one call, a prompt the model could hardly
  read, and, since the same words stood in the tool descriptions, a call the gateway's last check
  refused. On a plainly English line, one with English words, few Polish ones and no Polish
  letter, a span the Polish model finds is kept only as a capitalised name in mid-sentence, such as
  "Maria Lindqvist" in "ask Maria Lindqvist for it". A name that opens an
  English sentence is left to the rules, which find a Polish first name anywhere. Polish lines,
  in lowercase or without diacritics, and an English spaCy model are untouched; the benchmark is
  unchanged.
- **Names from code and lines with no language** are no longer taken for people. An agent's
  tools have parameters such as `replace_all`, which the Polish model tagged as a person: the tool
  schema holds the name as a key, which cannot be masked, so the gateway refused every call. A
  span with a backtick, or with a "_" and no Polish first name, is now code on any line, so
  "jan_kowalski" stays masked. On a line too short to show a language, such as "Max results" or
  "Skills for", a span with a word in lowercase is kept only when it holds a Polish first name.
  A line counts as Polish when its Polish words outnumber its English ones, and "ten", "pan",
  "pod" and "ale", English words too, no longer count; after a colon on an English line, a name
  is kept: "Contact: John Smith". The benchmark masks what it did, with one stray span fewer.
- **The gateway masks the prose of tools and answer formats.** Tool descriptions went out as
  written, so a value they held reached the provider, and a value the messages held was found
  there by the last check, which refused the call: an agent with 18 tools could not get a single
  call through. Now the descriptions and titles of the tools, the legacy `functions`, a JSON-schema
  `response_format` and the Responses API's `text.format` are masked, and so are the values of
  `enum`, `const`, `default` and `examples`; a model answering with such a token gets it back in
  the arguments. Tool names, types and the names of parameters stay, so the provider still checks
  answers against the schema. A value found in a tool is masked in the messages, and one found in
  the messages in every tool.

## [0.3.4] - 2026-11-14

A new extra and fixes, and nothing that worked before stops working: a patch release, as
CONTRIBUTING.md describes. The gateway comes with `pip install "polanon[gateway]"`; `pip install
polanon` alone is unchanged and still needs nothing beyond the standard library. Where detection
missed or mislabelled a value it now differs, so a text may come out with other tokens: a first
name alone gives way to the language model's place or company, and a stray word left over where
two detections overlapped stays readable.

### Added

- **A masking gateway for tools that speak the OpenAI API**, run by whoever needs it on their own
  machine: `pip install "polanon[gateway]"`, then `polanon-gateway --upstream
  https://api.openai.com/v1`, and Hermes Agent, n8n, Open WebUI or LibreChat point their base URL at
  `http://127.0.0.1:8787/v1`. It serves `/v1/chat/completions` and the Responses API,
  `/v1/responses`, streamed or not and with tool calls, `/v1/embeddings` and `/v1/models`, and
  refuses every other endpoint, images and audio. With the Responses API the whole conversation
  comes with every call, as Hermes Agent sends it with `store: false`, and encrypted reasoning
  passes as it is; a call that leaves the conversation at the provider is refused. Every call
  is masked, checked once more for any original value before it leaves, and restored on the way
  back, a tool call's arguments as valid JSON. It keeps nothing on disk, listens on 127.0.0.1 and
  needs a key every client sends to listen anywhere else, takes keys from the environment only, and
  logs counts, never values. The library still imports no web framework: the gateway is a plain
  ASGI application with httpx, served by uvicorn.

- **A twelfth benchmark document**, a hospital discharge summary, health data being the most
  sensitive kind (#4): a patient with her PESEL, birth date, address and phone, her daughter, two
  doctors behind their titles and the hospital's address. Every value is made up, and the patient
  was born in 1847, so her PESEL belongs to nobody. The rules alone mask all of it but its two
  places; with `pl_core_news_md` all 18 values are masked, and the ward's name is read as a company.
  The corpus now has 187 annotated values: 161 masked with the rules alone (86%) and 184 with the
  model (98%), with 8 over-masked spans, the ward one of them.

### Fixed

- **A model's reasoning sent back with its answer** is masked by `MaskedTurn.mask_messages`:
  OpenRouter returns the reasoning next to the answer, in `reasoning` and `reasoning_details`, and
  a client that kept the answer sent it back with the history, restored, in the clear. Now
  `reasoning`, `reasoning_content` and the text and summary of every item of `reasoning_details`
  are masked, and encrypted reasoning passes as it is. Found by the gateway's last check, which
  refused the call, in a test against OpenRouter.
- **A surname on the next line or in the next cell** is masked without the language model:
  "z panem Janem\nKowalskim" in a hard-wrapped e-mail, "Jan;Kowalski" in a CSV export and
  "| Jan | Kowalski |" in a Markdown table kept the surname in clear (#15). On the next line it
  joins the first name; in the next cell it is masked on its own, so the row keeps its columns.
  Across a line or a cell the word must read as a surname, so "Imię: Jan\nNazwisko:", "Jan;Anna",
  "Jan;Kraków" and "Kamil\nNowak Transport" under a signature stay apart.
- **A place spelled like a first name** keeps the language model's label: "Wakacje na Kubie" went
  to the model as a person, since a first name outranked the model wherever the two overlapped
  (#16). A first name alone, with no surname, initial or form of address, now scores 0.8, below
  the model's 0.85, and is still masked as a person without the model. "Asia" alone is the
  continent, as "Maja" is the month; "Asia Kowalska" and "pani Asia" stay people.
- **A piece left over from a losing detection** is treated alike in every turn (#20). Masked in
  place in the first turn, it was a known value in the next, so the bare "NIP" that an address
  rule left behind went to the model as an address in every sentence. A piece with no digit of a
  type whose values always carry one, or with fewer than three letters and digits, now stays as
  written; any other piece, such as the name of a loose span around an e-mail address, is masked
  wherever it stands from the first turn on.
- **An academic title alone** stays readable: the Polish model tagged the "n." of "dr n. med." as a
  person. A span the model finds made only of titles such as dr, n., med., hab., prof., mgr, inż.
  and lek. is dropped, as form labels are; "dr n. med. Ewa Zawadzka" keeps the name masked.

## [0.3.3] - 2026-11-12

Fixes only, and nothing that worked before stops working: a patch release, as CONTRIBUTING.md
describes. More is masked than under 0.3.2, so a text may carry more tokens, and with
`WELL_KNOWN_NAMES` the names of a few public institutions stay readable.

### Fixed

- **A token-shaped number longer than six digits** in the input, such as `<OSOBA_50810112354>`,
  no longer sets the number of every later token, and one of thousands of digits no longer stops
  masking with a `ValueError`. A new token still skips every token the mapping holds, so
  `<OSOBA_999999>` followed by a new person never hands out one token twice. Contributed by Sonike
  in [#24](https://github.com/boromat/polanon/pull/24).
- **A spaCy model named as pip writes it**, such as `pl-core-news-md`, loads, and a model directory
  without `meta.json` and `config.cfg` is reported when the guards are built, without a download
  command that could not work. An installed model still wins over a file or folder of the same
  name in the working directory. Contributed by Sonike in
  [#27](https://github.com/boromat/polanon/pull/27).
- **A password named by a word or two before its colon**, "Hasło administratora: Zima2025!Lod",
  "hasło użytkownika admin:", "Hasło do panelu klienta:", is masked: only "do", "dla" or "od" and
  one word could stand there, so the value went out in clear. With words in between, the value
  must look like a password, so "Hasło administratora zostało zmienione." and a date after "Hasło
  ważne do:" stay as they are.
- **A PESEL with a typo right after its label** is masked: "PESEL: 15501416181", with a wrong
  check digit, and "pesel 78059938421", with day 99, went out in clear, since the checksum was
  checked before the label. Without the label the checksum still decides, so an order number of
  eleven digits stays as it is.
- **A feminine surname in another case** is masked after the full name: once "Natalia Bielska"
  was masked, "Bielskiej" and "Bielską" went out in clear, in the same text and in the next turn,
  since no case of a surname in -ska, -cka or -dzka but the nominative begins with it. In
  lowercase, "w bielskiej firmie" stays an adjective.
- **A street without "ul." and without a postcode** is masked after an address label, "Adres:
  Japczaka 17", "zam. Długa 5", "mieszka przy Długiej 5", and after "z", "na", "przy" or "do"
  with a town right after the number, "z Długiej 17 w Białymstoku". Both went out in clear.
  "Windows 11 w Polsce", "na Windows 11 w firmie" and "Excel 365 w biurze" stay as they are.
- **An address is found in linear time** in a long run of capitalised words: each word started a
  street that ran to the end of the run, so 5,000 words such as "Ulica Ulica ..." or "I I ..."
  took several seconds, and ten times as many a hundred times longer. A street's name now takes
  at most eight words and three titles, more than any Polish street needs.
- **ZUS, Płatnik and the institutions staff name every day** are on `WELL_KNOWN_NAMES`: with the
  allowlist, "Jak to rozliczyć w ZUS?" and "zna program Płatnik" went out as `<FIRMA_1>`, since
  the language model reads them as organisations. Added: ZUS, PUE ZUS, eZUS, Płatnik, KRUS, NFZ,
  GUS, KSeF, ePUAP, CEIDG and PFRON. The list releases names only, so no identifier is unmasked,
  and "pani Płatnik" stays a person.

## [0.3.2] - 2026-11-12

New features and fixes, and nothing that worked before stops working: a patch release, as
CONTRIBUTING.md describes. Without a key, tokens are numbered as before.

### Added

- **Stable pseudonyms** for search indexes and RAG: `Anonymizer(guards, pseudonyms=Pseudonyms(key))`
  computes every new token with HMAC-SHA256 under a secret key of at least 32 bytes, such as
  `<OSOBA_482193047556>`, instead of numbering it per conversation. The same value gets the same
  token in every document, process and question, with no shared state. A person's name is read in
  the nominative where its first name and surname agree, so "Jan Kowalski", "Jana Kowalskiego" and
  "z Janem Kowalskim" share a token, and an identifier is one value with or without its separators
  and country prefix. Tokens keep the `<LABEL_number>` shape, with 12 digits by default. The key is
  never shown, pickled or copied; `key_id` and `settings` say what an index was built with, and
  `scope=` keeps two indexes under one key apart. A collision gets four digits more and is recorded
  in `Pseudonyms(collisions=...)`.
- **Masking for an index**: `anonymizer.index_chunks(passages, store)` masks the passages of a
  document with one mapping and puts what each token hides into a `MappingStore`, a two-method
  protocol over the application's own encrypted table (`InMemoryMappingStore` for tests and
  examples), with a person's name in the nominative and a fingerprint to tell a collision.
  `anonymizer.mask_query(question, store)` gives a question the documents' tokens, also for a
  surname written alone, which no rule reads and the store keeps for every indexed person. `mask_chunks`, `stored_mapping`
  and `tokens_in` mask without a store and restore found passages and answers, also while they
  stream; each passage also comes with its mapping as written, to restore it exactly.
- **Haystack 3 components**, with `pip install "polanon[haystack]"`: `PolanonDocumentMasker` masks
  documents before the splitter and the embedder of an indexing pipeline, `PolanonQueryMasker`
  gives a question the documents' tokens, `PolanonRestorer` restores the replies and the documents
  found, and `PolanonStreamRestorer` restores a streamed answer as a streaming callback. Nothing
  that names a value reaches the document store: not the content, not `meta`, and no `id` that is
  a plain hash of an original text. What the tokens stand for goes to the application's mapping
  store only. The key is a Haystack `Secret`, read from `POLANON_KEY` and saved by name only.
  `examples/haystack_rag.py` runs offline; `examples/haystack_openai.py` uses OpenAI and is paid.

### Fixed

- **A token the mapping holds is left whole** when masked text is masked again, such as a passage
  from an index or history sent back. The digits of `<OSOBA_50810112354>` read as a PESEL, a
  language model read `OSOBA_8` as a place, a PIN label took the token after it for the PIN, and a
  known company called "Firma" was found inside `<FIRMA_1>`; each corrupted the token so restore no
  longer gave the value back. A placeholder that stands for itself still shelters nothing.
- **Titles stay out of a foreign name after a label.** "z. Hd. Frau Wiśniewska" made "Frau" the
  first name, so every later "Frau" in the letter was masked as her, and "Attn: Mr Oliver Bennett"
  got a token apart from the "Oliver Bennett" of its sign-off. With two titles, as in "Frau Prof.
  Anna Schmidt", the second one was masked as the person wherever it stood.

## [0.3.1] - 2026-11-11

### Fixed

- **A known value that only partly overlaps a new detection** is masked whole: "Nowak z
  Kowalskich" known from an earlier turn met the name rule's "Anna Nowak", and "z Kowalskich" went
  out in the clear. The same holds for two known values that overlap.
- **Two findings of the judge that overlap** are both masked. A small model that quoted "Ngozi
  Okonkwo-Brzęczyszczykiewicz" and "Okonkwo-Brzęczyszczykiewicz z kancelarii ..." had its first
  name sent, while `judge_hits` reported success.
- **A PIN that equals a year** stays out of two dates joined by "-" or "/", a span of years such as
  `2024/2025` and a date ending in `2025r.`: in `01.01.<SEKRET_1>-31.12.<SEKRET_1>` the dates around
  the token gave it away.
- **A known short number in one long line of numbers**, such as a minified JSON array, no longer
  makes masking quadratic: 50 KB took most of a minute, and now takes under a second.

## [0.3.0] - 2026-11-11

### Added

- **`MaskedTurn`**, from `anonymizer.turn()`: one object for everything a call to a model sends and
  gets back. It masks the history, the question and the results of tools with one mapping, so a
  value keeps one token across them, restores the arguments of tool calls and the answer, also
  while it streams, and reports invented tokens. Values the caller already knows are sensitive,
  such as its clients' names, go in `known=` and are masked wherever they appear. When a detector
  fails, every `mask` method raises `MaskingUnavailableError` and returns nothing half masked.
  PolCRM and PolSales each kept a copy of this as a `Masker` of their own.
- **`MaskedTurn.mask_messages()`** masks a whole history written for the Anthropic or the OpenAI
  API: text, `tool_use` input, `tool_result` and `"tool"` content, the arguments of `tool_calls`.
  Tool results and arguments written as JSON stay valid JSON, and ids and tool names are left
  alone. A value first recognised in a later message is masked in the earlier ones too. A block
  nothing can mask, such as an image or a model's signed reasoning, is refused, or left out with
  `unknown_blocks="drop"`.
- **`token_instructions("pl" | "en")`**: a note for the system prompt that tells the model what the
  tokens are and to copy them exactly, the one both apps wrote out for themselves.
- **`MaskingUnavailableError`**, the one error an app catches to refuse sending text it could not
  mask, and **`NerModelUnavailableError`**, the one of them raised when spaCy or its model is
  missing. **`ner_available()`** runs the same check as `default_guards()` without loading
  anything, for a settings page.

### Changed

- `default_guards(with_ner=True)` without spaCy or its model raises `NerModelUnavailableError`
  instead of a plain `ModuleNotFoundError`. It is a subclass of `ModuleNotFoundError` with the same
  message, so `except ModuleNotFoundError` and `except ImportError` still catch it. Through
  `MaskingUnavailableError` it is also a `RuntimeError`, so an `except RuntimeError` around
  `default_guards()` now catches it too, and a check of the exact type, such as
  `type(exc) is ModuleNotFoundError`, no longer matches. Nothing else in the 0.2.2 API changed:
  every name and signature is still there, and every benchmark document masks to the same text,
  tokens and spans, with the language model and without it.

## [0.2.2] - 2026-11-08

Found by masking synthetic CVs, profiles written as JSON and lists of repositories with the rules
alone.

### Added

- **Links to a person's profile** are a new built-in type, `LINK` (tokens `<LINK_1>`): LinkedIn
  (`linkedin.com/in/...`), GitHub, GitLab, Bitbucket, Codeberg, GitHub and GitLab Pages, Stack
  Overflow, Kaggle, Behance, Dribbble, Medium, Instagram, Facebook, X, YouTube and a few more.
  Only the link up to the handle is masked, so `<LINK_1>/weather-app` still names the project.
  A LinkedIn link carried the person's name, and a GitHub login reappeared in every repository.
  The paths of a site's own pages (`github.com/features`, `facebook.com/groups/...`,
  `youtube.com/watch`) stay readable. A guard that declares `LINK` as its own type keeps working.
- **The surname of a masked person and the handle of a masked profile link are masked on their
  own** wherever they appear in the text: "Kowalski" alone after "Jan Kowalski", and
  `"login": "jkowalski"`, `@jkowalski` and `jkowalski.github.io` after `github.com/jkowalski`, went
  out in the clear. A lone surname in lowercase stays an ordinary word, as any known one-word name
  does; a name only the language model found gives its surname only next to a first name the rules
  know, and the handles of well-known brands (`github.com/microsoft/...`) stay readable.
- **Popular first names missing from the list**: Oliwier, Cyprian, Maurycy, Celina, Ksenia,
  Lilianna, Matylda, Melania and Otylia, with their surnames: "Oliwier Nowak" went out whole.

### Fixed

- **An e-mail address with its "@" written out** is masked whole: `jan.kowalski [at] example.com`,
  `(at)`, `(małpa)`, also with `[dot]`. Only "jan" was masked, as a first name.
- **A street written without "ul."** is masked when a postcode follows it: in
  `Długa 5 m. 4, 00-238 Warszawa` only the postcode was. A word and a number with no postcode
  after them, such as `Windows 11`, stay readable.
- **A birth date written in English** is masked after its label: `Date of birth: 15 March 1985`,
  `DOB: March 15, 1985` and `born 3rd May 1985` went out whole. With `DATE` turned on, such dates
  are dates too.

## [0.2.1] - 2026-11-08

### Added

- **`polanon --version`** prints the installed version. Contributed by barkya28 in
  [#29](https://github.com/boromat/polanon/pull/29).
- **An eleventh benchmark document**, a monthly roster of surnames and periods, which keeps names
  beside ordinary numbers masked without a language model. The corpus now has 169 annotated
  values: the rules alone fully mask 86% of them and the rules with `pl_core_news_md` 98%.

### Fixed

- **E-mail addresses with Polish letters** are masked whole: `zofia.żak@example.com` was masked
  as a name and half an address, and an address on an internationalised domain not at all.
  Contributed by ShahadatTest in [#14](https://github.com/boromat/polanon/pull/14).
- **A phone number after "tel." is labelled a phone**, not a REGON: one nine-digit number in ten
  passes the REGON checksum, and the model was told it was a company's register number.
  Contributed by ShahadatTest in [#22](https://github.com/boromat/polanon/pull/22); "kom."
  counts as a phone label as well, and "hotel" no longer does.
- **A phone number written with a bare 48 in front** is masked whole: `48123456789`, as SMS
  gateways and CRM exports write it, went out unmasked, and in `48 123 456 789` the country code
  stayed in the clear. A valid PESEL that starts with 48 keeps its type, and the minutes of a time
  such as `10:48` are not pulled into the phone. Contributed by Aaqibhafeezkhan in
  [#26](https://github.com/boromat/polanon/pull/26).
- **A restored name with a case ending is not reported as new**: "dla <OSOBA_1>a" restored as
  "Jan Kowalskia" was flagged by the output sweep as personal data the model made up. A person,
  company or place known from the conversation now covers its Polish case endings, while a longer
  different name, letters glued on the left, and other types such as an address with a letter
  added are still reported. Contributed by bfs2021 in
  [#25](https://github.com/boromat/polanon/pull/25).
- **A month spelled like a first name is left alone in a date** written with dashes, slashes or
  dots: "Jan" in `15-Jan-2024`, `2024/Jan/15` or `15.Jan.2024` was masked as a person. The same
  separator has to stand on both sides, so a name beside an ordinary number, as in
  `Nowak Anna 03/2024`, is still masked. Contributed by ShahadatTest in
  [#23](https://github.com/boromat/polanon/pull/23).

## [0.2.0] - 2026-11-03

Before this release a pre-release review went through the library looking for ways personal data
could get past it. Everything under *Fixed* is what it found; each fix comes with a test that
fails without it.

### Added

- `--file PATH` on the command line. polanon reads the file's bytes itself and tells UTF-8,
  UTF-16 and cp1250 apart, so Windows PowerShell 5.1 cannot garble Polish letters on the way in.
  Contributed by jay23606 in [#5](https://github.com/boromat/polanon/pull/5).
- `--mapping PATH` writes the mapping to a file as UTF-8 JSON, created readable by its owner
  only, instead of to stderr, which Windows PowerShell's `2>` wraps in error records.

### Fixed

- **A UTF-16 file went out unmasked.** Windows PowerShell 5.1 writes UTF-16 with `>`; decoded
  as cp1250 it was full of NUL characters that hid every value from the guards, and the command
  line printed it unmasked with exit status 0. Input is now decoded by its byte order mark,
  UTF-16 is recognised without one, a UTF-8 file with one cp1250 line is decoded line by line,
  and bytes that are none of these are refused with exit status 2.
- **The second of two IBANs went out whole** when they were grouped and written one per line or
  joined by "oraz".
- **A double surname was read by its last part only**, so "mają kowalską-nowak" went out where
  "mają kowalską" was masked.
- **A name on the cut of a long single-line text was missed by spaCy.** Text over 100,000
  characters with no line break was cut at exactly that length, through the middle of a name.
- **A card number after the year of a date**, "15.03.2024 4111 1111 1111 1111", went out whole.
- **Settings secrets named `SECRET_KEY`, `APP_KEY` or `DB_PASS`** were not recognised, and a
  labelled password containing "," or ";" was cut short with the rest sent.
- **A birth date with the year abbreviation glued on**, "ur. 15.03.1985r.", went out whole.
- **An address after a street word in an oblique case**, "przy ulicy Długiej 5", went out
  whole; KRS is now also found after "pod numerem" and "No.".
- **A denylist term copied from Word, a PDF or macOS** (an en dash, decomposed letters, a soft
  hyphen) matched nothing, not even the same text.
- **A judge error carried the HTTP error it came from**, so a logged traceback could show a
  proxy password or an API key. Judge replies with code fences inside their JSON, a brace in a
  sentence before it, or a quote that differs from the text only in its whitespace are now read
  instead of dropped, and a reply of a few thousand spaces no longer freezes the event loop.
- "Pana przesyłka została nadana" no longer masks the parcel as a person.
- Masked CRLF documents no longer come out as CR CR LF on Windows, and two rules that took
  quadratic time on long lines without spaces now run in linear time.

### Changed

- The README no longer recommends `Get-Content -Encoding UTF8 file | polanon` for Windows
  PowerShell 5.1: that pipe turns Polish letters into `?`. It recommends `--file` and
  `--mapping` instead.

## [0.1.1] - 2026-11-03

### Changed

- **Example data that belongs to nobody.** The PESEL numbers in the README, the examples, the tests
  and the benchmark had birth dates in the 1980s, 1990s and 2000s, so each could have been issued
  to a real person. They now carry birth dates before 1860, for which no PESEL was ever issued (the
  register started in 1979), or in the 2100s. Day, month, serial number and the checksum rule are
  unchanged, so detection is tested exactly as before, and the benchmark scores are the same.
  E-mail addresses and URLs on real domains (`firma.pl`, `b.pl`) moved to reserved ones
  (`example.com`, `.example`).

### Added

- A terminal recording at the top of the README, showing a document masked on the command line and
  an answer restored in Python.

## [0.1.0] - 2026-11-03

The first release.

### Added

- **Reversible masking.** `Anonymizer` replaces personal data with tokens such as `<OSOBA_1>` and
  `<PESEL_1>`, `Anonymizer.restore` puts the originals back, and `StreamRestorer` does it while an
  answer streams, never splitting a token across chunks. Tokens are stable for as long as the
  mapping is passed along, and a token is never reused for another value. `anonymize_sync` serves
  scripts, web views and notebooks; `await anonymize` does the work in a worker thread.
- **Polish identifiers with checksums**: PESEL, NIP, REGON, ID card, IBAN and payment cards, plus
  KRS numbers and passports next to their label. `is_valid_pesel`, `is_valid_iban` and the
  per-country `IBAN_LENGTHS` can be imported from `polanon.guards.recognizers_pl`.
- **Contacts, devices and secrets**: e-mail addresses, phone numbers, street addresses and postcodes,
  IPv4 and IPv6, MAC addresses, VINs, vehicle registrations, birth dates (`BIRTH_DATE`), API keys,
  JWTs, private keys and password assignments. A secret is masked whole, with whatever was found
  inside it.
- **`PersonNameGuard`.** Polish first names in all seven cases, in lowercase, in capitals and without
  Polish letters, with the surname that agrees with them or after "pan", "pani", "dr". No language
  model needed.
- **`CompanyGuard`.** Companies by their legal form (`Sp. z o.o.`, `S.A.`, `sp. j.`, `s.c.`,
  `Fundacja`, `Kancelaria`), not by guessing a name word by word.
- **`InternationalGuard`.** Foreign invoices: EU, UK, Swiss and Norwegian VAT numbers, company
  register numbers, Bankgiro, Plusgiro, sort codes and account numbers, international phone numbers,
  foreign addresses and postcodes, companies by foreign legal form (Ltd, Inc, GmbH, AB), and names
  after a form of address, a label or a closing formula.
- **An optional language model.** `NerGuard` reads the NKJP labels Polish spaCy models emit
  (`persName`, `placeName`, `orgName`), which a pipeline configured for English labels never finds.
- **Every occurrence of a known value**, in every spelling a person reads as the same: capitals,
  line breaks and runs of spaces, no-break spaces, invisible characters, decomposed accents, and an
  identifier's groups written apart or together. `mask_known_values` applies a mapping to text
  masked earlier.
- **An optional second stage.** A judge reviews the *masked* text for what still identifies someone
  by context: `OllamaJudge` locally, `RemoteJudge` for testing, `MockJudge` in tests, and
  `judge_fallback` to decide what happens when it is down.
- **`Allowlist`** with `WELL_KNOWN_NAMES`: platforms and tools a model takes for organisations stay
  readable, in every Polish case form, without ever releasing an identifier.
- **`sweep`**, which reports tokens a model invented and personal data its answer introduced.
- **Choosing what to mask.** `DEFAULT_ENABLED` (every type but `DATE`), `ENTITY_TYPES`, and types of
  your own declared in `Guard.entity_types`. A name that is not a type raises instead of quietly
  switching masking off.
- **`polanon` on the command line**: masked text to stdout, the mapping to stderr.
- **A benchmark.** Ten synthetic documents, seven Polish and three foreign, with 164 annotated values;
  `benchmarks/run.py` scores full, partial and missed coverage, and Microsoft Presidio is measured on
  the same documents in `benchmarks/compare_presidio.py`. The tests turn the current numbers into
  floors.
- **Recipes for the Anthropic and OpenAI SDKs** in `examples/`, tested offline against the real SDKs.
- Python 3.11 to 3.13, no dependencies in the core, `ner` and `judge` extras, and type information
  (`py.typed`).
