# Synthetic samples

Fictional Polish documents used for demos, manual end-to-end checks and the annotated benchmark:
a CV, a VAT invoice, a customer complaint, an IT support ticket, an employment contract, an
internal IT note, a hospital discharge summary, and a handful of chat messages typed the way
people type them, in lowercase and without Polish letters, with a few sentences whose words only
look like names. Three invoices come from abroad, addressed to the same Polish companies: a
British one in English, a Swedish one
with Bankgiro and Plusgiro accounts, and a Swiss one in German.

Every name, address and identifier is made up. The identifiers carry valid checksums so the guards
treat them as real, and the same fictional people and companies recur across documents the way they
would in one company's paperwork. No data about an actual person belongs in this directory.

`../gold/*.json` annotates each document with the values that must be masked and their entity type.
`../run.py` scores the guards against those annotations; `../demo.py` just prints the masked text.

`common_surnames.txt` keeps chat lines in lowercase where a first name that is also a word,
`maja` or `marek`, comes before a common surname, beside `10 marek w ofercie`, which names
nobody.

`monthly_roster.txt` keeps surname-first monthly periods and names beside ordinary numbers
masked without a language model. The separate name-guard tests cover punctuated date formats.

`karta_wypisowa.txt` is a hospital discharge summary, health data being the most sensitive kind:
a patient with her PESEL, birth date, address and phone, a daughter authorised to hear about her,
two doctors behind their titles ("lek.", "dr n. med."), and the hospital's own address and phone.
The patient was born in 1847, before the register began, so her PESEL belongs to nobody.

`numbers/` holds the numbers of patients, professions, cards, meters and contracts, and those of other
countries, with addresses that have no postcode or stand in separate fields. The files named `obcy_`
were written by another language model that did not see the rules. Everything in them
is made up.

`labels/` holds numbers of customers and contracts in the words of a sentence, in brackets, lists and
uneven groups, and tables whose rows end with a separator their headings do not have. `niczyje.txt`
holds only text that reads like them.

`objects/` holds the `id` of a customer inside the customer's own object, in JSON and code, and
`obiekty_techniczne.txt` the ids of orders, users, tasks and other things a program numbers.

`bare/` holds the numbers of customers, policies, contracts and claims without "nr" before them, and
`bez_nr_nic.txt` the versions, dates, amounts and keys that read like them. `people/` holds names on no
list under a field for somebody, and `osoby_nic.txt` the firms, programs, files and remarks there.
Everything in them is made up.

`papers/` holds the numbers of claims, cards, doctors' licences, land registers and contracts, plates of
several countries, and streets whose number is a word or that have none. `pisma_niczyje.txt` and
`slepy_pisma_nic.txt` hold only text that reads like them. The files named `slepy_` were written by
another language model that did not see the rules. Everything in them is made up.
