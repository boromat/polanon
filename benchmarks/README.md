# How well polanon detects

[`samples/`](samples/) holds thirteen synthetic documents. Ten are Polish: a CV, a VAT invoice, a
customer complaint, an IT support ticket, an employment contract, an internal IT note, chat
messages typed the way people type them, in lowercase and without Polish letters, a monthly
roster of surnames and periods, a hospital discharge summary, and chat lines with common
surnames after first names that are also words. Three are invoices from abroad:
British, Swedish and Swiss. [`gold/`](gold/) annotates the 190 values that
must be masked, and [`run.py`](run.py) reports whether each one was **fully** covered, because half
a masked PESEL is a leak rather than half a success. It scores the guards and the merging of
their findings, not the pass that masks every later occurrence of a value already found: through
`Anonymizer`, which also masks every later occurrence of a value it has found, the same documents
can only come out the same or better.

| Configuration | Fully masked | Partially masked | Missed | Over-masked spans |
|---|---:|---:|---:|---:|
| polanon, guards only, no model | 182 / 190 (96%) | 0 | 8 | 0 |
| polanon, guards + `pl_core_news_md` | **189 / 190 (99%)** | 0 | 1 | 6 |
| Presidio 2.2.366, set up for Polish with the same model | 127 / 190 (67%) | 28 | 35 | 53 |
| Presidio, phone recognizer at leniency 0 | 146 / 190 (77%) | 32 | 12 | 89 |

Presidio is the usual answer to "mask personal data before an LLM call", so it is the baseline.
[`compare_presidio.py`](compare_presidio.py) gives it the same Polish spaCy model, every offline recognizer it
ships switched to Polish, its own PESEL recognizer among them, and the corpus's phone regions, and
scores it in its favour: every finding counts whatever its score, coverage is the union of its
findings, and same-type findings separated by a space are joined as its anonymizer joins them. What
it misses is what it has no rule for: Polish names in their grammatical cases, companies by their
legal form, street addresses, Polish, Swedish and Swiss postcodes, Bankgiro and sort codes, and
secrets. At leniency 0 its phone recognizer gains 19 values, mostly postcodes and account numbers
read as telephone numbers. Most of its over-masked spans are findings at very low scores, which
count here because every finding does. A setup with an English or German model for the foreign
invoices was not tried and would find some of their names.

With polanon, identifiers, contact details, bank accounts, secrets and people are fully covered
without any model at all. Polish identifiers come from regex plus a checksum; foreign ones from the label or official
shape an invoice prints them in; people from `PersonNameGuard`, which knows Polish first names in
every grammatical case, and, on foreign letters, from a form of address, a label or a closing
formula. A town beside a Polish or a foreign postcode, in a form field or after "z siedzibą w" comes from a
rule as well. What the
model adds is the other places and company names without a legal form.

<details>
<summary>Per entity type, with the model</summary>

| Entity | Annotated | Masked | Partial | Missed | Right type |
|---|---:|---:|---:|---:|---:|
| `PERSON` | 42 | 42 | 0 | 0 | 42 |
| `LOCATION` | 25 | 24 | 0 | 1 | 24 |
| `ADDRESS` | 17 | 17 | 0 | 0 | 17 |
| `ORG` | 17 | 17 | 0 | 0 | 17 |
| `POSTAL_CODE` | 16 | 16 | 0 | 0 | 16 |
| `EMAIL` | 15 | 15 | 0 | 0 | 15 |
| `PHONE` | 15 | 15 | 0 | 0 | 15 |
| `NIP` | 6 | 6 | 0 | 0 | 6 |
| `BANK_ACCOUNT` | 5 | 5 | 0 | 0 | 5 |
| `IBAN` | 5 | 5 | 0 | 0 | 5 |
| `PESEL` | 5 | 5 | 0 | 0 | 5 |
| `IP_ADDRESS` | 3 | 3 | 0 | 0 | 3 |
| `REGON` | 3 | 3 | 0 | 0 | 3 |
| `SECRET` | 3 | 3 | 0 | 0 | 3 |
| `TAX_ID` | 3 | 3 | 0 | 0 | 3 |
| `COMPANY_ID` | 2 | 2 | 0 | 0 | 2 |
| `MAC_ADDRESS` | 2 | 2 | 0 | 0 | 2 |
| `PLATE` | 2 | 2 | 0 | 0 | 2 |
| `PL_ID` | 2 | 2 | 0 | 0 | 2 |
| `BIRTH_DATE` | 1 | 1 | 0 | 0 | 1 |
| `VIN` | 1 | 1 | 0 | 0 | 1 |

</details>

**Read the number honestly.** Thirteen short documents are a regression check, not a research
benchmark, and the corpus was written by the same person who wrote the guards, who tuned them
against it; Presidio was never tuned on it. The miss is
instructive: one *Zürich* on the Swiss invoice, where no postcode stands beside it, and a place
anywhere but beside a postcode, in a form field or in a contract's formulas comes from a
statistical model, not a rule. So do the over-masked spans:
*ksiegowosci* typed without Polish letters, which the model takes for a place, the hospital ward *Oddział Chorób Wewnętrznych*, read as a company, and on the
foreign invoices country names, a Swedish line item, the month *August*, which a Polish model reads
as names, and the label phrase *Company Registered in England and Wales*, read as a company. Without
the model the discharge summary loses nothing: the patient, her daughter and both doctors, the
PESEL, the birth date, the addresses with their towns, *Białystok* and *Choroszcz*, the phones and
the hospital's company name are all masked by rules.
[`tests/test_benchmark.py`](../tests/test_benchmark.py) turns these numbers into floors so they
cannot quietly get worse.

## Numbers and foreign addresses

[`samples/identifiers/`](samples/identifiers/) holds twelve more documents for what the thirteen
have little of: the numbers of contracts, policies, customers, claims, documents and cases,
company registers, firms without a legal form, and German, British and American addresses. They
are scored apart, with `run.py --set`, so the table above stays comparable with Presidio's.
Seven were used to write the rules. Two were written before the rules and scored once those were
done, and nothing was adjusted to them. Three hold nothing to mask, only text that reads like it:
"Wzór umowy nr 3", "Windows 11, 12345 users", "Wyrok TSUE C-311/18".

| Set | Configuration | Before: masked, partial, extra | Now: masked, partial, extra |
|---|---|---:|---:|
| `identifiers`, 7 documents, 112 values | no model | 33, 6, 0 | **112, 0, 0** |
| | `pl_core_news_md` | 48, 11, 9 | **112, 0, 9** |
| `blind`, 2 documents, 56 values | no model | 18, 3, 1 | **55, 0, 1** |
| | `pl_core_news_md` | 24, 4, 3 | **56, 0, 3** |
| `plain`, 3 documents, nothing to mask | no model | 0, 0, 0 | 0, 0, 0 |
| | `pl_core_news_md` | 0, 0, 8 | 0, 0, 8 |

One author wrote the documents and the rules, the blind ones too, so the blind score shows that
the rules reach past the exact wording they were written on, and no more than that. The extra spans
with the model are the model's: "Vertragsnummer" as a person, "BDO" as a company. The one without
it is "NINO", the name of the British number, which is also a first name.

## Papers of identity, addresses abroad and company paperwork

[`samples/documents/`](samples/documents/) holds eight more: passports, driving licences and identity
cards in letters and chats, addresses in nineteen countries, and letterheads, stamps and register
extracts of companies. Two of the eight hold nothing to mask. They are scored with `run.py --set` as
well.

| Set | Configuration | Before: masked, partial, extra | Now: masked, partial, extra |
|---|---|---:|---:|
| `documents`, 3 documents, 189 values | no model | 121, 1, 1 | **189, 0, 0** |
| | `pl_core_news_md` | 136, 6, 18 | **189, 0, 18** |
| `documents_blind`, 3 documents, 257 values | no model | 181, 10, 1 | **250, 3, 1** |
| | `pl_core_news_md` | 210, 13, 29 | **252, 3, 18** |
| `documents_plain`, 2 documents, nothing to mask | no model | 0, 0, 2 | 0, 0, 1 |
| | `pl_core_news_md` | 0, 0, 17 | 0, 0, 16 |

The blind documents, one of the two without data among them, were written by another language model
that did not see the rules, and no rule was adjusted to them until 27
December 2026: 224 without a model and 241 with it were the last results before that. The rest came
from reading what was missed, so the set is a regression check now.

## Numbers of people, cards, meters and other countries

[`samples/numbers/`](samples/numbers/) holds six more: prescriptions, certificates, professional
licences, library cards, meters, contracts without "nr", what other countries number people and
companies by, and addresses with no postcode or with their parts in separate fields. Two of the six
hold nothing to mask.

| Set | Configuration | Before: masked, partial, extra | Now: masked, partial, extra |
|---|---|---:|---:|
| `numbers`, 2 documents, 106 values | no model | 34, 3, 0 | **106, 0, 0** |
| | `pl_core_news_md` | 41, 6, 10 | **106, 0, 10** |
| `numbers_other`, 2 documents, 256 values | no model | 150, 12, 1 | **224, 4, 1** |
| | `pl_core_news_md` | 168, 17, 22 | **234, 6, 23** |
| `numbers_plain`, 2 documents, nothing to mask | no model | 0, 0, 3 | 0, 0, 3 |
| | `pl_core_news_md` | 0, 0, 15 | 0, 0, 15 |

`numbers_other` and one of the two without data were written by another language model that did not
see the rules. Rules written before those documents were read masked **175** of the 256 values without
a model and 189 with it, which is the blind result. The rest came from reading what was missed, so the
set is a regression check now, and no longer blind. What it still misses are mostly names in foreign
sentences and a number whose label stands in another sentence.

## Customers and contracts under their keys

[`samples/keys/`](samples/keys/) holds two: numbers under `customer_id`, `contract_number`, `id_klienta`
and the like, in JSON, code, a query and a table, and what a program numbers, `request_id`,
`client_id` of OAuth, a UUID, the columns of a CREATE. Both were written by the author of the rules,
before them, so they are a regression check and no measure of what other texts give.

| Set | Before: masked, partial, extra | Now: masked, partial, extra |
|---|---:|---:|
| `keys`, 29 values, no model | 1, 0, 3 | **29, 0, 3** |
| `keys_plain`, nothing to mask, no model | 0, 0, 2 | 0, 0, 2 |

The extra ones are `"order_id": 600700800` and the like, nine digits a Polish phone may have. Had every
name in "id" counted, `client_id`, `member_id`, `user_id` and `policy_id` among them, `keys_plain`
would have 8. [`klucze_audytu.py`](klucze_audytu.py) counts the same for the results of an agent's tools.

[`samples/objects/`](samples/objects/) holds the same question one level up: the `id` inside
`"customer": {...}`, and the ids of orders, users, tasks and of what a customer's object holds. Written
by the same author before the rule, so a regression check as well.

| Set | Before: masked, partial, extra | Now: masked, partial, extra |
|---|---:|---:|
| `objects`, 20 values, no model | 0, 0, 0 | **20, 0, 0** |
| `objects_plain`, nothing to mask, no model | 0, 0, 0 | 0, 0, 0 |

Had every `id` counted, `objects_plain` would have 34 extra, and with the objects of `client`, `user`,
`member` and `account` 4. A number a database gave a customer's row is masked, as it is under
`customer_id`: nothing in the text tells the two apart.

## Numbers without "nr" and names under "osoba"

[`samples/bare/`](samples/bare/) holds the numbers of customers, policies, contracts and claims written
without "nr", and the versions, dates, amounts and keys that read like them.
[`samples/people/`](samples/people/) holds names on no list under `osoba`, `pracownik`, `klient` or
inside `"customer": {...}`, and the firms, programs, files and remarks that stand under the same fields
or under `name`. The author of the rules wrote both, the texts with nothing to mask before the rules but
for a few lines, so they are a regression check.

| Set | Before: masked, partial, extra | Now: masked, partial, extra |
|---|---:|---:|
| `bare`, 28 values, no model | 3, 0, 0 | **28, 0, 0** |
| `bare_plain`, nothing to mask, no model | 0, 0, 0 | 0, 0, 0 |
| `people`, 23 values, no model | 7, 0, 0 | **23, 0, 0** |
| `people_plain`, nothing to mask, no model | 0, 0, 0 | 0, 0, 1 |

[`samples/forms/`](samples/forms/) holds the same numbers on a line of a form without quotes,
"klient: 77310-452" and "Nr karty: 771034", and the dates, amounts, ranges, versions and counts that
stand after the same words. The author of the rule wrote both, so they are a regression check too.

| Set | Before: masked, partial, extra | Now: masked, partial, extra |
|---|---:|---:|
| `forms`, 20 values, no model | 0, 0, 0 | **20, 0, 0** |
| `forms_plain`, nothing to mask, no model | 0, 0, 0 | 0, 0, 0 |

[`samples/form_names/`](samples/form_names/) holds people on such a line, "Osoba kontaktowa: Sędzimir
Ogórkowicz", "customer: ...", and the roles, remarks and states that stand there, "Inspektor Nadzoru",
"High Priority". The names left are those nothing tells from such words, "Thorvald Quisenberry".

| Set | Before: masked, partial, extra | Now: masked, partial, extra |
|---|---:|---:|
| `form_names`, 52 values, no model | 19, 0, 0 | **37, 0, 0** |
| `form_names_plain`, nothing to mask, no model | 0, 0, 0 | 0, 0, 0 |

The extra one in `people_plain` is a firm, "Zefirtech Montage". Had every `name` counted, `people_plain` would have 7
extra, and 20 without the lists of words that are no part of a name.

## Claims, cards, plates and streets without a number

[`samples/papers/`](samples/papers/) holds four: claims, student and service cards, the PWZ of doctors,
driving licences and land registers in groups, plates of Poland and of other countries, contracts in
several formats, firms beside their NIP, REGON or KRS, and streets whose number is a word or that have none.
Two of the four hold nothing to mask: versions, request ids, error codes, and the numbers of invoices and
orders, which stay readable on purpose.

| Set | Configuration | Before: masked, partial, extra | Now: masked, partial, extra |
|---|---|---:|---:|
| `papers`, 1 document, 98 values | no model | 16, 3, 0 | **98, 0, 0** |
| | `pl_core_news_md` | 27, 14, 8 | **98, 0, 8** |
| `papers_blind`, 1 document, 172 values | no model | 92, 1, 1 | **153, 0, 0** |
| | `pl_core_news_md` | 121, 14, 16 | **169, 0, 15** |
| `papers_plain`, 2 documents, nothing to mask | no model | 0, 0, 0 | 0, 0, 0 |
| | `pl_core_news_md` | 0, 0, 23 | 0, 0, 23 |

`papers` was written with the rules, so its 100% says nothing about other texts. `papers_blind` and one of
the two without data were written by another language model that did not see the rules. Rules frozen before
those were read masked **117** of the 172 values without a model and **146** with it, and that is the blind
result. The rest came from reading what was missed, so the set is a regression check now. Before the
scoring a few invented numbers in it were changed, because one stood inside another, and 15 numbers of
invoices and orders were taken out of the values. Of the 19 it still misses without a model, most are names
of people and towns in sentences.

## Company paperwork and papers from abroad

[`samples/paperwork/`](samples/paperwork/) holds four: letterheads, footers, stamps and invoice tables,
personal, tax and register numbers of other countries, and foreign addresses with shortened streets,
floors and boxes. Two of the four hold nothing to mask.

| Set | Configuration | Before: masked, partial, extra | Now: masked, partial, extra |
|---|---|---:|---:|
| `paperwork`, 1 document, 196 values | no model | 63, 8, 0 | **196, 0, 0** |
| | `pl_core_news_md` | 89, 16, 20 | **196, 0, 20** |
| `paperwork_blind`, 1 document, 322 values | no model | 259, 12, 12 | **322, 0, 13** |
| | `pl_core_news_md` | 271, 21, 44 | **322, 0, 46** |
| `paperwork_plain`, 2 documents, nothing to mask | no model | 0, 0, 4 | 0, 0, 5 |
| | `pl_core_news_md` | 0, 0, 32 | 0, 0, 33 |

`paperwork` was written with the rules, so its 100% says nothing about other texts. `paperwork_blind` was
written by another language model that did not see the rules. Rules frozen before it was read masked
**270** of the 322 values without a model and **279** with it, and that is the blind result. The rest came
from reading what was missed, so the set is a regression check now. A few annotations and one invented
number were corrected, and every version is scored on the corrected set. The 13 extra spans are first
names and signatures its author did not write down.

## Letters, chats, reports and the numbers of trade

[`samples/letters/`](samples/letters/) holds four: papers named inside a sentence, plates in lowercase,
addresses as people say them, foreign headings of a table, references and who signs. Two of the four hold
nothing to mask. [`samples/trade/`](samples/trade/) holds two with the numbers of invoices, orders and
delivery notes, scored with `BUSINESS_DOCUMENT`, a type off by default, turned on.

| Set | Configuration | Before: masked, partial, extra | Now: masked, partial, extra |
|---|---|---:|---:|
| `letters`, 1 document, 114 values | no model | 56, 2, 0 | **114, 0, 0** |
| | `pl_core_news_md` | 72, 7, 12 | **114, 0, 12** |
| `letters_blind`, 1 document, 278 values | no model | 179, 6, 0 | **237, 4, 0** |
| | `pl_core_news_md` | 205, 11, 28 | **250, 5, 27** |
| `letters_plain`, 2 documents, nothing to mask | no model | 0, 0, 6 | 0, 0, 4 |
| | `pl_core_news_md` | 0, 0, 33 | 0, 0, 31 |
| `trade`, 1 document, 26 values | no model | 0, 0, 0 | **26, 0, 0** |
| `trade_blind`, 1 document, 35 values | no model | 0, 0, 0 | **34, 0, 0** |

`letters` and `trade` were written with the rules, so their 100% says nothing about other texts. The blind
ones were written by another language model that did not see the rules. Rules frozen before they were read
masked **193** of the 278 values without a model and **213** with it, and **30** of the 35: that is the
blind result. The rest came from reading what was missed, so the sets are a regression check now.

## Numbers in a sentence and uneven tables

[`samples/labels/`](samples/labels/) holds three: numbers after "ma numer", "(nr ...)" and "kod klienta:",
several after one label, digits in uneven groups, and tables whose rows are longer or shorter than their
headings. One of the three holds nothing to mask. The author of the rules wrote them, so they are a
regression check and no measure of what other texts give.

| Set | Configuration | Before: masked, partial, extra | Now: masked, partial, extra |
|---|---|---:|---:|
| `labels`, 2 documents, 52 values | no model | 10, 2, 0 | **52, 0, 0** |
| | `pl_core_news_md` | 14, 3, 1 | **52, 0, 1** |
| `labels_plain`, 1 document, nothing to mask | no model | 0, 0, 0 | 0, 0, 0 |
| | `pl_core_news_md` | 0, 0, 1 | 0, 0, 1 |

## An AI agent's calls

The documents above are what a person writes. An AI agent sends something else, and
[`agent_corpus.py`](agent_corpus.py) holds ten calls of an invented one, a personal assistant
on a home server, as its client sends them to a model: an English system prompt with a Polish
memory of its user, sixteen tool definitions, Polish questions and Markdown answers, and the JSON
its tools return from a smart home, a web search, a shell, a mailbox, a contact book and files.
English stands next to Polish on one line, there is code, a traceback, a system log, a
configuration file with keys in it, a lease with two PESEL numbers, a court's summons, mail in
German and Ukrainian, a page in Chinese, identifiers such as `notify.mobile_app_pixel_7_tomka`,
and every call sends the history again. All but one use Chat Completions, that one the Responses
API. The tenth call, a contractor's papers, came later and has its own table below; the numbers up to
there are of the first nine. The 125 values that must not reach the model are marked where they are written, and stand 284
times in the nine calls; 31 more, such as a first name alone, the byline of a published review
or the town in a court's name, may be masked or not.

[`run_agent.py`](run_agent.py) masks each call as the gateway does and counts what still reaches
the model and the tokens that hide nothing, with the number of times the masked calls use them.
The second number is what over-masking costs the model: a button's "Uncheck" or a chip's "Max"
made a token is a word it cannot read, and a value masked once is masked wherever it stands. A
value that may be masked or not excuses a token over itself, never one over the words around it:
"Sąd Rejonowy w Wejherowie" made one token hides the court for the sake of a town that could
have gone out as written.

| Configuration | Leaked | Tokens that hide nothing | Their uses |
|---|---:|---:|---:|
| polanon, guards only, no model | 26 of 284 | 0 | 0 of 320 |
| polanon 0.3.5, guards + `pl_core_news_md` | 5 of 243 | 37 | 110 of 410 |
| polanon, guards + `pl_core_news_md` | **2 of 284** | 6 | **6 of 361** |
| the same, `institutions="readable_with_town"` | 2 of 284 | 6 | 6 of 354 |
| the same, `institutions="masked"` | 2 of 284 | 15 | 18 of 365 |
| the same, `mode="paranoid"` | 1 of 284 | 266 | 423 of 784 |

Without a model the places, the companies without a legal form and the foreign names leak, and
nothing is masked for nothing. With the model one value leaks by design: "sopotu", a place typed
in lowercase in a chat, dropped since a place in lowercase stopped being one, so that "text" and
"service" of a manual are not. "Erik Holm" opening an English sentence, where a capitalised word
is read as English, leaked too until Erik joined the first names of the PESEL register. No guard
finds the second in any mode, a name written in Cyrillic.
Two birthdays under a contact's `birthday` key and a login made of a surname in a path,
`/home/tmalinowski`, leaked too until a key that names a birthday was read as its label and a
login made of a known surname was masked with the person. `mode="paranoid"` takes every name the
model finds and wastes more than half of the token uses, on "return", "message", "notify" and
"That's". On the thirteen documents it masks the same 189 values as the default, with 8
over-masked spans instead of 6. What the default still masks for nothing, six uses in all, is
three German nouns, "Poland" in an English review, the name of a speaker in a smart home and
"thanks" in Ukrainian; before the filters for products, code, the English of software, Chinese
and the parties of a contract it was 83 uses, 57 of them "Max". "Poland" passed for a part of
"Ola", a first name that may be masked, until such a value stopped excusing more than itself.

The tenth call holds a company's extract from the court register, a driver's form with an ID card, a
passport and a licence, and addresses in Prague and The Hague:

| Tenth call, 33 occurrences | Leaked before | Leaked now | Uses that hide nothing |
|---|---:|---:|---:|
| guards only, no model | 17 | 1 | 0 of 34 |
| guards + `pl_core_news_md` | 13 | **0** | 1 of 37 |

`run_agent.py` prints the sum of all ten: 2 of 317 leaked with the model and 7 of 398 uses over
nothing, 18 of 317 and none without it.

The court's summons is what a lawyer's mail holds: a district court and its civil department, a
bailiff at another court with his case number, a city office's decision with its case reference
and a prosecutor's office, around the defendant's name, address and PESEL and the company that
sues him. polanon leaves every one of those names readable and masks the four towns in them as
places; `institutions="readable_with_town"` sends three of them too, 3 tokens and 7 uses fewer.
The fourth is the defendant's own town, the office's, written in another case, "Urząd Miasta
Rumi" next to "Rumia": a town masked where somebody lives stays masked in a court's or an
office's name in any case. With `institutions="masked"`, as polanon masked them before, 9 tokens
used 12 times hide the court, its department, the bailiff's title and court, the office and the
prosecutor's office, and a model drafting the reply could not tell which court it goes to.

Each call also has the model's answer, in
[`agent_corpus.ANSWERS`](agent_corpus.py): Polish lines and a tool call written with the call's
tokens, many with the case the Polish note of `token_instructions` asks for,
`<OSOBA_3:wołacz>`, and with the text a reader should get back written by hand, "Szanowna Pani
Renato Kubiak". The answer is put back three ways: as text, as a whole response, and as a stream
cut into pieces of 1 to 21 characters, so a token arrives cut at every place. Each of its 47
lines and arguments is exact, comes back as the call wrote it instead of in the case asked for,
or is wrong:

| Configuration | Text | Response | Stream (42, Chat Completions) |
|---|---:|---:|---:|
| polanon 0.3.5, guards + `pl_core_news_md` | 38 / 2 / 0 | 38 / 2 / 0 | 34 / 1 / 0 |
| polanon, guards + `pl_core_news_md` | **46 / 1 / 0** | **46 / 1 / 0** | **42 / 0 / 0** |
| the same, `mode="paranoid"` | 45 / 2 / 0 | 45 / 2 / 0 | 41 / 1 / 0 |

Nothing comes back wrong, and no token is left in an answer. What comes back as written is a
name polanon cannot decline for sure, "Olena Kovalenko" asked for in the genitive. A value that
leaked reached the model as it is, so the model writes its case itself and the line counts as
exact: the rules alone score 46 of 47, which says little. The rows of 0.3.5 count the first eight
calls as they were then.
[`tests/test_agent_benchmark.py`](../tests/test_agent_benchmark.py) holds these numbers as
bounds both ways.

## On data polanon was never tuned on

Documents written by the author of the guards say what the guards were tuned to do.
[`run_external.py`](run_external.py) measures polanon, and Presidio set up as above, on public
Polish data instead, downloaded on first use and never kept in this repository:

- the Polish rows of ai4privacy's
  [OpenPII](https://huggingface.co/datasets/ai4privacy/pii-masking-openpii-1m) (CC-BY-4.0),
  texts written by a language model with their values annotated. Shuffled with a fixed seed, the
  first 1,000 were read to find what polanon missed and fix it; the next 1,000, measured here,
  never were;
- the test part of CLARIN-PL's [KPWr](https://huggingface.co/datasets/clarin-pl/kpwr-ner)
  (CC-BY-3.0), 4,323 sentences of real Polish text, where people, cities, streets and companies
  are read;
- every street of GUS's [TERYT](https://eteryt.stat.gov.pl/) catalogue (CC-BY-4.0).

On the 1,000 OpenPII texts never read, with 5,255 values:

| Configuration | Masked whole | Spans outside the values |
|---|---:|---:|
| polanon, guards only, no model | 3,045 (58%) | 153 |
| polanon, guards + `pl_core_news_md` | **3,923 (75%)** | **342** |
| the same with its ML filter off | 3,923 (75%) | 462 |
| the same, `mode="paranoid"` | 3,963 (75%) | 899 |
| guards + the [arbiter](#the-arbiter) | 4,144 (79%) | 301 |
| guards + `pl_core_news_md` + polanon's [judge](#a-judge-of-what-is-left) | 4,881 (93%) | 333 |
| guards + the arbiter + the judge | 4,992 (95%) | 302 |
| Presidio 2.2.366, set up for Polish with the same model | 3,456 (66%) | 2,640 |

| Value | Annotated | polanon, with the model | the same with the judge | Presidio |
|---|---:|---:|---:|---:|
| People | 1,558 | 83% | 93% | 70% |
| Streets with their house numbers | 701 | 69% | 84% | 33% |
| E-mail addresses | 554 | 99% | 99% | 99% |
| Cities | 503 | 85% | 87% | 81% |
| Phone numbers | 437 | 60% | 83% | 34% |
| Postcodes | 300 | 98% | 99% | 0% |
| Driving licences | 189 | 52% | 100% | 89% |
| Passports | 145 | 99% | 100% | 100% |
| PESEL, NIP, ID card and payment card numbers that pass their checksum | 74 | 100% | 100% | 85% |
| The same that fail it | 794 | 37% | 100% | 82% |

Most of OpenPII's numbers are random digits. A real PESEL, NIP, ID card or card number always
passes its checksum, so the two are counted apart: polanon masks every valid one, and one that
fails only after its label, where a typo is likely. Presidio reads random codes without a label
too, which wins it the driving licences, with patterns of low score that also take product codes
and order numbers. A span outside the values is not always an error: dates and ages are left out
of the values, so a masked date of birth counts there for both. 0.6.0 masks more of them: with the
model it has 45 spans outside the values in places where 0.5.2 had none, 43 of them dates of
birth, and it masks 159 values 0.5.2 left and leaves none 0.5.2 masked. Presidio's spans are scored as
polanon's are, after the step that since 0.5.1 leaves the quotation marks around a name out of
it. One of its spans was a closing mark and the line break after it, read as a place, so it has
2,640 spans outside the values and not the 2,641 of before.

polanon's judge, the model that reads the masked text after the guards, takes those codes from
their context instead. With it polanon masks every driving licence and 792 of the 794 numbers
that fail their checksum, and about as many spans fall outside the values as without it. That
costs time: about 250 seconds for the 1,000 texts on an RTX 4070 Ti, against 15 without the judge
and 22 for Presidio, and about 1.3 s a text on six CPU cores. The judge's rows do not repeat to
the digit and move by a few values between runs and machines: 0.5.2, measured twice, gave 4,851
values with 287 and with 290 spans outside them in the row without the arbiter, and 4,969 with
256 and with 255 in the row with it. For 0.6.0 they were measured once, on the GPU, and on KPWr
the same run gave 1,494 and 1,523. The judge learned from the other parts of OpenPII and
KPWr, never these, but OpenPII's texts all come from one generator, so its gain there flatters.
On pl-pii-bench, which nothing here learned from, the judge names 78.1% of what 0.5.0's guards
leave, 548 of 702 leaks, with 4.5 false alarms per 100 texts; with 0.4.8's guards it named 77.5%,
the number the comparisons of judges below were made on.

On KPWr only recall counts, since it names much more than these four kinds. Rules alone find 46%
of the people; with the same spaCy model both find 90% of 949, and of the 1,557 values polanon
masks 1,392 (89.4%) and Presidio 1,384 (88.9%), ahead on streets, 66 of 95 against 56, and
behind on companies, 63 of 76 against 65. With the judge polanon masks 1,494 (96.0%), 910 of the
949 people; with the arbiter and the judge, 1,523 (97.8%).

Of the 50,512 streets in TERYT, written with a house number in a form, before a postcode and in a
sentence, the rules mask 95.6% whole in all three, 98.3% of those with "ul.".

## The ML filter

The normal mode drops what the Polish model reads as a name in English, code and identifiers by
rules written one at a time. The ML filter, on by default, adds a logistic regression that weighs,
for every span those rules keep, its shape, its words and the words around it, their vectors in the spaCy
model, and whether a rule of polanon found something there. It is fitted on data the benchmarks
above never use, and measured on data nothing else read:

- [`ml_filter_data.py`](ml_filter_data.py) runs the model over OpenPII's Polish rows and KPWr's
  train part and writes every span it finds with its features and a label taken from the
  annotations. OpenPII's rows after the two parts above are split into 6,000 that train and
  1,290 held out; KPWr's train part is split by document, a tenth held out and a tenth for
  tuning. A first name OpenPII left unannotated teaches nothing.
- [`ml_filter_train.py`](ml_filter_train.py) chooses the inputs and the penalty by five-fold
  cross-validation, the folds cut by document, and writes the weights to
  `polanon/guards/_ml_filter_weights.py`.
- [`ml_filter_tune.py`](ml_filter_tune.py) sets the threshold of each type end to end on the dev
  parts, the highest with which no value is masked whole less often than with the filters alone,
  times 0.75, and measures the held-out part once.

| | Masked whole | Spans outside the values |
|---|---:|---:|
| OpenPII held out, 1,290 texts: the hand-written filters alone | 4,878 | 539 |
| the same with the ML filter | 4,878 | **400** |
| OpenPII test part above: the hand-written filters alone | 3,923 | 462 |
| the same with the ML filter | 3,923 | **342** |

On KPWr's test part and its held-out documents it masks the same values whole, and on the sample
documents it changes nothing. On the agent's calls it drops one token, "Przewodniczącego", the
presiding judge in whose name the court's summons is signed, read as a person; what wastes
tokens there otherwise, the English of software, the hand-written filters already drop. In
cross-validation the word vectors and the context counted most; a network with one hidden layer
did 3% better than the regression and is not worth what it would cost to read and to run in plain
Python. The filter costs about half a millisecond a text,
against twelve for the spaCy model, and it remembers what the model read in the words of the
names it reviews, never the words themselves.

## The arbiter

The ML filter can only drop what the spaCy model finds. On OpenPII's test part, of the people the
pipeline did not mask whole, the model had found nothing at all in about seven of ten; the filters
dropped one in thirty. The arbiter, `default_guards(arbiter=True)`, brings a second model:
[FastPDN](https://huggingface.co/clarin-pl/FastPDN), CLARIN-PL's HerBERT fine-tuned on KPWr for
82 categories of Polish names, run from ONNX by `polanon/guards/_fastpdn.py`. Of the 3,140
benchmark texts it was checked on, long ones among them, it returns exactly what Hugging Face's
pipeline returns. What either model finds goes through the hand-written filters; what is left is
a candidate, and a logistic regression weighs it with the ML filter's signs and with what the two
models said of it: which found it, with the same bounds or not, FastPDN's score, and its
category, a street, a town, a company, a country or a piece of software.

- [`arbiter_data.py`](arbiter_data.py) reads every text of OpenPII's Polish rows and of KPWr
  with both models and writes every candidate with its signs and a label, with
  ml_filter_data.py's parts. For training, FastPDN reads every line and proposes organisations
  too.
- [`arbiter_train.py`](arbiter_train.py) chooses the L2 penalty by five-fold cross-validation, the
  folds cut by document, on the train parts of both, and writes
  `polanon/guards/_arbiter_weights.py`. KPWr's train part trains too: trained on OpenPII alone,
  the arbiter scored KPWr's names so low that no threshold lost none of them on dev, since FastPDN
  learned that part and is right there more often than elsewhere.
- [`arbiter_tune.py`](arbiter_tune.py) sets the threshold of each type end to end on the dev
  parts, the highest with which no value is masked whole less often than with every candidate
  kept, times 0.75, and measures the final part once.

When it masks, three rules come after the regression. A person or a place the spaCy guard keeps
stays, as what that guard reads it as: the arbiter only adds them, and a name that a longer span
of FastPDN's takes in is a known value all the same. In 0.4.5 it was not. On the 1,000 texts of
OpenPII's test part and KPWr's 4,323 test sentences, of the people and places the spaCy guard
masks, named once more in a text no guard reads and masked by the conversation's mapping alone,
0.4.5 left 229 of 1,623 and 114 of 2,735 in the clear; in the text itself, 2 of 3,946, and with
only people or only places enabled 88 of 2,191 and 43 of 1,936. Now none. Nor in the worst order of
messages, when what only the arbiter finds is in the mapping before the text comes: 0 of 8,031 on
those texts and 3,000 sentences of WikiANN; with stable tokens and the gateway's allowlist, 0 of
8,027. Stable tokens keep one spelling of a person, and the arbiter adds a person without the title
in front: "Pani Lindqvist" otherwise took the place of "Lindqvist". Organisations come from md only, and the arbiter may drop
them: FastPDN masked public companies in Polish sentences about the news. FastPDN reads only the
lines `_language()` calls Polish, and every other line is decided as the spaCy guard decides it:
FastPDN reads the English of software as companies, and the spaCy guard's filters were written
for that. On the final part, measured once, with 0.4.5:

| | Values masked whole | Spans outside the values |
|---|---:|---:|
| OpenPII, 1,290 texts: the spaCy guard | 4,916 | 401 |
| the same with the arbiter | **5,229** | **346** |
| KPWr, 316 sentences with values: the spaCy guard | 380 | 188 |
| the same with the arbiter | 430 | 188 |

On OpenPII's test part it masks 4,144 values whole instead of 3,923, with 301 spans outside the
values instead of 342: 1,471 of 1,558 people instead of 1,300, 501 of 701 streets instead of
481, 456 of 503 cities instead of 426. On KPWr's test part, 1,502 of 1,557 instead of 1,392: 920
people instead of 855, 89 streets of 95 instead of 66. (0.4.5 masked 5 and 1 more whole: what is
only added no longer takes the type or the place of what the spaCy guard masks.) FastPDN learned KPWr's train part, so the
KPWr numbers flatter it. On the 13 documents and on the agent's calls it changes nothing: their
names the spaCy guard already masks, and the agent's English, code and JSON are decided as the
spaCy guard decides them. It costs time where the text is Polish: on a desktop the 1,000 OpenPII
texts take 54 s instead of 17, the agent's calls 3.6 s instead of 2.1 the first time and 0.9 s
either way when the history comes again.

## A judge of what is left

What every guard above misses stays in the clear. polanon's stage-2 judge (`polanon.judge`)
reads the text the guards already masked and lists what still identifies someone. Here it is
measured, and a Polish one trained, on what the default guards leave in public data:

- [`judge_data.py`](judge_data.py) masks every text of OpenPII's Polish rows, KPWr and
  pl-pii-bench with `default_guards()`. For each text it records, in the masked text, every
  annotated value left in the clear, whole or in part: 28,173 texts in all.
  - The parts are ml_filter_data.py's; pl-pii-bench (CC-BY-4.0) is for testing only.
  - A piece made only of words like "ul." or "Sp. z o.o." is no leak.
  - A piece too short to quote is left out of the score.
- [`judge_eval.py`](judge_eval.py) sends every text of a part to a judge through `RemoteJudge` or
  `OllamaJudge`. It counts the leaks a finding falls on, and the findings that fall on nothing
  annotated.
  - The test part is OpenPII's 1,000 texts, KPWr's 121 sentences with a leak and 400 without,
    and pl-pii-bench's 601.
  - [`judge_prompts.py`](judge_prompts.py) holds a second prompt to try.
- [`judge_train.py`](judge_train.py) teaches Bielik-1.5B-v3.0-Instruct (SpeakLeash, Apache-2.0)
  to answer polanon's own prompt with those leaks.
  - LoRA on the train parts: 7,742 texts, 77 minutes on an RTX 4070 Ti.
  - The adapter is merged into the official GGUF and quantized to Q4_K_M (0.97 GB).
  - The result works with `RemoteJudge` unchanged.

On the test part, each model as Q4_K_M in llama.cpp on the GPU:

| | Leaks named | False alarms / 100 texts | s / text |
|---|---:|---:|---:|
| Bielik 1.5B as it is, polanon's prompt | 9% | 4.0 | 0.21 |
| the same, judge_prompts.py's prompt | 12% | 2.8 | 0.06 |
| **fine-tuned** | **88%** | **3.7** | 0.07 |
| fine-tuned, OpenPII | 98% | 0.9 | |
| fine-tuned, KPWr | 75% | 0.4 | |
| fine-tuned, pl-pii-bench | 72% | 11.1 | |

How to read the fine-tuned numbers:
- OpenPII's test part comes from the same generator as its train part, so 98% flatters.
  pl-pii-bench, which nothing here learned from, is the fairer number.
- Most of pl-pii-bench's false alarms are document numbers ("F/1000/2024") and numbers with a
  wrong checksum. OpenPII counts such numbers as leaks; pl-pii-bench does not.
- On pl-pii-bench it misses every registration plate and birth date. No training text has either
  as a leak.
- KPWr's misses are mostly rare names and organisations ("Tonik", "WAiP"). Some are words its
  annotators marked as names: "Profesor", "Cesarz", a doll.
- On six cores of a Ryzen 7 5700X it takes 0.8 s a text (3.7 s at the 95th percentile). With a
  4,096-token context it uses 2.0 GB: 1.2 GB of its own, the rest the mapped model file. On 148 of
  150 texts its findings are the same as on the GPU.

Two things to know about the GGUF:
- **Serve the official GGUF with `--no-jinja`.** The file puts a space before the text after each
  special token, and that is how Bielik was trained. With `--jinja`, llama-server b13171 fails on
  that space for every request that asks for JSON. Its built-in ChatML template gives the same
  tokens.
- **Measure on the official file.** The community GGUF of second-state has flat token scores, so
  it splits Polish words differently from what the model learned. The base model's loss is a
  third higher on it.

### On a small server

The auditor is meant for a server with about 2 GB of memory free, six cores and no GPU. Anything
smaller than the fine-tuned model has to clear the maintainer's bar on the test part: at least 85%
of leaks named, and at most 5 false alarms per 100 texts. Each variant below was measured on that
part, the CPU figures with llama.cpp's CPU build and six threads of this PC.

- **The server's flags count first.** By default llama.cpp repacks the weights for its CPU kernels
  and keeps the mapped file as well. Here that costs 0.65 GB, and the mean time a text stays the
  same (1.3 s). With `--no-repack` and a 2,048-token context, the 973 MB Q4_K_M runs in 1.3 GB
  instead of 2.0 GB.
- **Fewer bits.** The importance matrix comes from 400 train texts. Below four bits, every type
  but Q3_K_M with that matrix names fewer than 85% of the leaks. Without the matrix, Q2_K falls
  apart.
- **Fewer blocks.** The run of blocks that changes the hidden state least
  ([Gromov et al., 2024](https://arxiv.org/abs/2403.17887)) sits in the middle, not at the end:
  blocks 11–18 for eight, 15–18 for four. Just after the cut the model answers nothing usable; one
  epoch of LoRA on the train part heals it.

| | Size | Leaks named | False alarms / 100 texts | the same without the ledgers |
|---|---:|---:|---:|---:|
| **Q4_K_M** | 973 MB | **88.0%** | **3.7** | 2.2 |
| Q4_K_M, importance matrix | 973 MB | 88.1% | 5.6 | 2.5 |
| IQ4_XS | 877 MB | 88.7% | 5.7 | 3.0 |
| IQ4_XS, importance matrix | 868 MB | 88.7% | 6.6 | 2.6 |
| Q3_K_M, importance matrix | 783 MB | 85.1% | 5.9 | 3.0 |
| Q3_K_M | 783 MB | 80.7% | 8.5 | 3.9 |
| IQ3_XXS, importance matrix | 633 MB | 78.8% | 1.5 | 1.4 |
| Q2_K, importance matrix | 607 MB | 80.3% | 4.9 | 4.6 |
| Q2_K | 607 MB | 15.3% | 7.0 | 7.1 |
| 28 blocks (15–18 cut), healed, Q4_K_M | 860 MB | 84.9% | 6.3 | 4.1 |
| 24 blocks (11–18 cut), healed, Q4_K_M | 747 MB | 76.3% | 7.1 | 4.2 |

A cut costs most on the data nothing here learned from. After the 4-block cut, pl-pii-bench
falls from 72% named to 66%; after the 8-block cut, to 50%.

On the first 50 test texts of each source, 150 in all:

| On the CPU, `--no-repack`, ctx 2,048 | Memory | s / text (median, mean) |
|---|---:|---:|
| Q4_K_M | 1.33 GB | 0.89, 1.32 |
| IQ4_XS | 1.24 GB | 0.95, 1.37 |
| Q3_K_M, importance matrix | 1.15 GB | 0.82, 1.25 |
| 28 blocks, Q4_K_M | 1.20 GB | 0.79, 1.26 |
| 24 blocks, Q4_K_M | 0.98 GB | 0.64, 0.98 |
| Q4_K_M, repacked (the default) | 1.98 GB | 0.81, 1.33 |

The false alarms turn on 33 KPiR ledgers of pl-pii-bench, 1.6% of the texts. The model lists their
invoice numbers ("F/1000/2024"), from one of them to a hundred depending on the variant. Without the
ledgers every variant but the broken Q2_K stays under 5.

So against the bar as set, only the full model as Q4_K_M without an importance matrix passes, and
that is what goes on the server. Read without the ledgers, the other 4-bit variants and Q3_K_M
with the importance matrix would pass too, the last by 0.1 point. No cut passes either way.

```bash
llama-server -m epoch-2-Q4_K_M.gguf --no-jinja -c 2048 -t 6 --no-repack
```

### A token tagger instead of generation

[`judge_tagger.py`](judge_tagger.py) puts a linear head on the fine-tuned model's hidden states.
Every token of the masked text gets O, PERSON, ORG, LOCATION or OTHER, and a run of tokens with one
label is a finding.

- The model reads the text twice, with a newline between, and labels the second copy. That way each
  token has seen the whole text.
- llama.cpp serves the backbone (`--embedding --pooling none --embd-normalize -1`), and the head
  runs in numpy. On this GGUF the server's states match transformers' to a cosine of 0.9996.
- The threshold was chosen on the dev part before the test part was read: the most leaks named
  with at most 1 false alarm per 100 texts.

| On the test part | Size | Leaks named | False alarms / 100 texts | CPU: s / text (median, mean) | Memory |
|---|---:|---:|---:|---:|---:|
| the generative judge, Q4_K_M | 973 MB | 88.0% | 3.7 | 0.89, 1.32 | 1.33 GB |
| tagger, 32 blocks | 973 MB | 95.0% | 25.3 | 0.85, 1.39 | 1.63 GB |
| tagger, the first 20 blocks | 634 MB | 94.1% | 25.6 | 0.64, 1.00 | 1.26 GB |

The tagger finds more: 88% of pl-pii-bench's leaks against 72%, and 88% of KPWr's against 75%.
But it takes numbers for identifiers, because OpenPII taught it that nearly every number is one.
- pl-pii-bench's negative documents hold serials, order numbers and product codes, and no leak.
  The tagger raises 21 to 58 false alarms in each, where the generative judge raises almost none.
- No threshold brings it under the bar. At the strictest it still raises 13 false alarms per 100
  texts and names only 88% of the leaks.
- It is not faster on the CPU either. Reading the text twice costs what the generative judge saves
  by reusing its cached prompt.

It would need training texts with numbers that identify no one.

### Numbers that identify no one

Both judges raise most of their false alarms on numbers that look like data.
[`judge_synth.py`](judge_synth.py) writes 2,000 invented Polish documents full of such numbers, for
the judges to learn from:

- Invoices, KPiR ledgers, orders, official letters, service reports, catalogues, minutes and IT
  tickets.
- Their numbers identify no one: invoice, order and case numbers, court signatures, serials,
  product codes, EAN-13s, standards, dates and amounts.
- They also hold invented people, companies, addresses, phones, e-mails and valid NIPs, masked with
  `default_guards()`. What it leaves in the clear is a leak, as in the public texts: here company
  names and towns.
- 1,800 documents join the train part and 200 the dev part. None is in the test part.
- Bare ten- and eleven-digit numbers are left out. OpenPII counts one with a wrong checksum as a
  PESEL or a NIP, and pl-pii-bench counts it as harmless.

The fine-tune was run again with the same recipe on the train part and these documents. The epoch
was chosen on the original dev part by a rule fixed beforehand: the most leaks named with at most
1 false alarm per 100 texts. Then the test part was read once.

| On the test part, Q4_K_M | Leaks named | False alarms / 100 texts | the same without the ledgers |
|---|---:|---:|---:|
| fine-tuned | 88.0% | 3.7 | 2.2 |
| **fine-tuned with the invented documents** | **90.0%** | **1.9** | **1.3** |
| the same, OpenPII | 98.2% | 0.9 | |
| the same, KPWr | 76.7% | 0.8 | |
| the same, pl-pii-bench | 77.5% | 4.7 | 2.6 |

- On pl-pii-bench, false alarms fell from 67 to 28. 25 of those left are in its deliberately
  garbled copies of forms: amounts read by OCR as "l00,00", digits set apart by spaces, "SP J" in a
  ledger.
- It also names more there: 77% of the leaks against 72%, with every NIP and more company names.
  The invented documents teach company names as leaks.
- OpenPII and KPWr lose nothing: 1,280 and 112 leaks named against 1,274 and 110. On KPWr it
  raises 4 false alarms where it raised 2.
- The kinds of numbers were picked after reading pl-pii-bench's false alarms, so part of its gain
  is aimed at it.
- On the 200 invented dev documents, the earlier model names 65% of the leaks and raises 545 false
  alarms per 100; 28 of its replies run out of tokens. The new one names all 43 and raises none.
  Those documents come from the same generator as the training ones, so this shows only that the
  lesson took.

The file is the same size, so on the server it takes the earlier model's place.

The tagger was trained again the same way on the new fine-tune, with the same documents. Its
threshold came from the dev part by the same rule, 0.5, and the test part was decoded once:

| On the test part | Size | Leaks named | False alarms / 100 texts | pl-pii-bench: named, false alarms |
|---|---:|---:|---:|---:|
| the generative judge, with the invented documents | 973 MB | 90.0% | 1.9 | 77.5%, 4.7 |
| tagger, the first 20 blocks | 634 MB | 94.1% | 25.6 | 86.0%, 85.9 |
| **the same, with the invented documents** | 634 MB | **90.6%** | **3.4** | 74.5%, 8.2 |

- Both now clear the bar. On the 411 texts of pl-pii-bench with no leak left, the tagger raises
  20 false alarms where it raised 396. Most of those left anywhere are words on forms:
  "MAŁŻONEK" in tax returns, "Consulting", "SP J".
- But it learned the lesson too broadly. On pl-pii-bench it no longer names any passport, VIN or
  registration plate, and it names fewer NIPs and REGONs (100 of 126, 33 of 43). Some invented
  codes even have the shape of an ID card number, three letters and six digits ("REQ123456"). The
  generative judge kept its passports, VINs, NIPs and REGONs.
- It names more of KPWr than the generative judge: 85.6% against 76.7%.

So the generative judge stays the server's: fewer false alarms, the numbers the tagger dropped
still named, and it works with `RemoteJudge` as it is. The tagger is smaller, and with its 20 blocks a quarter faster on the CPU. But
polanon would need a judge class for it, and since it reads each text twice, long texts would have
to be split.

## Running it

```bash
python benchmarks/run.py                 # the rules alone
python benchmarks/run.py --ner           # with pl_core_news_md
python benchmarks/run.py --ner --markdown
python benchmarks/demo.py --ner          # print the masked documents
python benchmarks/run_agent.py --ner --show 20   # an agent's calls, and what hides nothing
python benchmarks/run_agent.py --ner --paranoid  # the same with mode="paranoid"
```

The Presidio comparison needs Presidio, which is not a dependency of this project:

```bash
pip install presidio-analyzer
python benchmarks/compare_presidio.py [--lenient-phones] [--markdown]
```

The data polanon was never tuned on is downloaded into `~/.cache/polanon/benchmarks`:

```bash
python benchmarks/run_external.py              # OpenPII and KPWr
python benchmarks/run_external.py --presidio   # and Presidio
python benchmarks/run_external.py --teryt      # and every TERYT street
llama-server -hf Boromat/polanon-judge-1.5B-GGUF:Q4_K_M --no-jinja -c 8192 -n 512 -ngl 99
python benchmarks/run_external.py --arbiter --judge http://127.0.0.1:8080/v1   # and polanon's judge
```

The arbiter needs `pip install "polanon[arbiter]"` and FastPDN exported once (see the README):

```bash
python benchmarks/run.py --ner --arbiter
python benchmarks/run_agent.py --ner --arbiter
python benchmarks/run_external.py --arbiter
python benchmarks/arbiter_data.py              # rebuild it: about an hour on a desktop
python benchmarks/arbiter_train.py --module polanon/guards/_arbiter_weights.py
python benchmarks/arbiter_tune.py --write polanon/guards/_arbiter_weights.py
python benchmarks/arbiter_tune.py --final      # once
```

The judge's data, a measure of a model served by llama.cpp, and the fine-tune. The fine-tune runs
in a venv with transformers, peft and gguf: `--system-site-packages` brings torch and spaCy.

```bash
python benchmarks/judge_data.py                  # the leaks, about 5 minutes
llama-server -m model.gguf -c 8192 -n 512 -ngl 99 --no-jinja
python benchmarks/judge_eval.py --name bielik    # rerun to resume; --prompt audit for the other
python benchmarks/judge_eval.py --name bielik --score
python benchmarks/judge_train.py check           # the ids it trains on are llama.cpp's
python benchmarks/judge_train.py train --name r16-e2
python benchmarks/judge_train.py merge --adapter ~/.cache/polanon/judge/lora/r16-e2/epoch-2 --out merged-f16.gguf
llama-quantize merged-f16.gguf merged-Q4_K_M.gguf Q4_K_M
```

For a small server, an importance matrix from train texts, and a cut healed with LoRA:

```bash
python benchmarks/judge_train.py calibration --out calibration.txt
llama-imatrix -m merged-f16.gguf -f calibration.txt -o imatrix.gguf --parse-special -c 512
llama-quantize --imatrix imatrix.gguf merged-f16.gguf merged-Q3_K_M.gguf Q3_K_M
python benchmarks/judge_train.py distances --base merged-f16.gguf      # which blocks to cut
python benchmarks/judge_train.py train --name cut4 --base merged-f16.gguf --drop 15:4 --epochs 1
python benchmarks/judge_train.py merge --base merged-f16.gguf --drop 15:4 --adapter ~/.cache/polanon/judge/lora/cut4/epoch-1 --out cut4-f16.gguf
llama-server -m merged-Q4_K_M.gguf --no-jinja -c 2048 -t 6 --no-repack   # the server's
```

The invented documents, and the fine-tune with them:

```bash
python benchmarks/judge_synth.py                 # ~/.cache/polanon/judge/synth.jsonl
cd ~/.cache/polanon/judge && cat leaks.jsonl synth.jsonl > leaks-synth.jsonl && cd -
python benchmarks/judge_train.py train --name r16-e2-synth --data ~/.cache/polanon/judge/leaks-synth.jsonl
python benchmarks/judge_eval.py --name synth-dev --part dev --data ~/.cache/polanon/judge/synth.jsonl
python benchmarks/judge_tagger.py train --name tagger-20-synth --base merged-f16.gguf --keep 20 --data ~/.cache/polanon/judge/leaks-synth.jsonl
```

The token tagger, on the merged fine-tune:

```bash
python benchmarks/judge_tagger.py check                  # the ids it trains on are llama.cpp's
python benchmarks/judge_tagger.py train --name tagger-20 --base merged-f16.gguf --keep 20
python benchmarks/judge_train.py merge --base merged-f16.gguf --adapter ~/.cache/polanon/judge/lora/tagger-20/epoch-2 --drop 20:12 --out tagger-f16.gguf
llama-server -m tagger-Q4_K_M.gguf -c 16384 -ub 8192 -b 8192 -fa on --embedding --pooling none --embd-normalize -1
python benchmarks/judge_tagger.py ask --name tagger-20-dev --part dev --head ~/.cache/polanon/judge/lora/tagger-20/epoch-2/head.npz
python benchmarks/judge_tagger.py decode --name tagger-20-dev --part dev --thresholds 0.5,0.3,0.7,0.9
```

A document worth keeping is welcome: put the text in `samples/`, its annotations in `gold/` with
the same name, and synthetic values only, with valid checksums where the type has one.
