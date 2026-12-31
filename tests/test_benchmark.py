"""The annotated sample corpus, used as a regression check on detection quality.

The short synthetic documents are not a research benchmark, so the thresholds here are floors
rather than targets: they exist to make a drop in coverage fail the build instead of quietly
shipping. `benchmarks/run.py` prints the same numbers in a readable table.
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "benchmarks"))

from run import EVALUATED, SAMPLES, SETS, guards_for, load_gold, run  # noqa: E402

#: Types found by regex, checksum or label alone; a miss here is a bug, not a model being a model.
DETERMINISTIC = {
    "EMAIL",
    "PHONE",
    "POSTAL_CODE",
    "ADDRESS",
    "NIP",
    "PESEL",
    "REGON",
    "IBAN",
    "PL_ID",
    "SECRET",
    "IP_ADDRESS",
    "MAC_ADDRESS",
    "PLATE",
    "VIN",
    "TAX_ID",
    "COMPANY_ID",
    "BANK_ACCOUNT",
}


def _model_available() -> bool:
    try:
        import spacy

        spacy.load("pl_core_news_md")
    except (ImportError, OSError):
        return False
    return True


needs_model = pytest.mark.skipif(not _model_available(), reason="pl_core_news_md is not installed")


@pytest.fixture(scope="module")
def model_free():
    return run(guards_for(with_ner=False, spacy_model=""))


def test_the_annotations_are_consistent_with_the_documents():
    """load_gold raises on a value that moved or on two annotations that overlap."""
    for path in sorted((ROOT / "benchmarks" / "samples").glob("*.txt")):
        text, gold = load_gold(path.name)
        assert gold, f"{path.name} has no annotations"
        for entity in gold:
            assert text[entity.start : entity.end] == entity.value
            assert entity.entity_type in EVALUATED


def test_no_annotation_is_ever_masked_only_halfway(model_free):
    """Half a masked PESEL is a leak, so a partial cover counts as a failure everywhere."""
    totals, _, _ = model_free
    partial = {name: score.partial for name, score in totals.items() if score.partial}
    assert not partial


def test_every_deterministic_type_is_fully_covered_without_a_model(model_free):
    totals, _, _ = model_free
    missed = {
        name: (score.missed, score.gold)
        for name, score in totals.items()
        if name in DETERMINISTIC and score.masked != score.gold
    }
    assert not missed


def test_every_person_is_masked_without_a_model(model_free):
    """The chat sample is lowercase on purpose: there the Polish model stops seeing people. On the
    foreign invoices every name stands after a label, a form of address or a closing formula."""
    totals, _, _ = model_free
    assert totals["PERSON"].masked == totals["PERSON"].gold


def test_the_guards_without_a_model_cover_nine_tenths_of_the_corpus(model_free):
    totals, extra, documents = model_free
    gold = sum(score.gold for score in totals.values())
    masked = sum(score.masked for score in totals.values())
    assert documents >= 10
    assert masked / gold >= 0.9
    assert extra == 0


def test_the_town_after_a_polish_postcode_is_masked_without_a_model(model_free):
    """Places came from the model alone, and without one the discharge summary lost "Białystok"
    and "Choroszcz", the towns of its addresses. The towns of the foreign invoices and the seat of
    the contract's company are found as well. Those left are places in prose."""
    totals, _, _ = model_free
    assert totals["LOCATION"].masked >= 18


@pytest.fixture(scope="module")
def identifiers():
    """The scores of the documents with contracts, customers, cases, registers and addresses."""
    guards = guards_for(with_ner=False, spacy_model="")
    return {name: run(guards, documents_of=name) for name in SETS if name != "core"}


@pytest.mark.parametrize(
    "folder",
    [
        "identifiers",
        "documents",
        "numbers",
        "papers",
        "labels",
        "keys",
        "objects",
        "bare",
        "forms",
        "form_names",
        "people",
        "paperwork",
        "letters",
        "trade",
    ],
)
def test_the_sets_hold_every_document_of_the_folder_once(folder):
    names = [path.name for path in (SAMPLES / folder).glob("*.txt")]
    assert names
    for name in names:
        assert sum(belongs(name) for of, belongs in SETS.values() if of == folder) == 1
        load_gold(f"{folder}/{name}")


def test_every_labelled_number_and_foreign_address_is_masked_without_a_model(identifiers):
    totals, extra, _ = identifiers["identifiers"]
    assert {name: score for name, score in totals.items() if score.right_type != score.gold} == {}
    assert extra == 0


def test_the_documents_written_before_the_rules_are_masked_too(identifiers):
    """All but one: "w oddziale w Olsztynie" is a place in prose, which only the model finds."""
    totals, extra, _ = identifiers["blind"]
    missed = {name: score.gold - score.masked for name, score in totals.items()}
    assert {name: count for name, count in missed.items() if count} == {"LOCATION": 1}
    assert extra == 0


def test_text_that_only_reads_like_identifiers_is_left_alone(identifiers):
    _, extra, _ = identifiers["plain"]
    assert extra == 0


def test_papers_of_identity_foreign_addresses_and_companies_are_masked(identifiers):
    totals, extra, _ = identifiers["documents"]
    assert {name: score for name, score in totals.items() if score.right_type != score.gold} == {}
    assert extra == 0


def test_the_documents_of_another_author_are_masked_as_far_as_they_were(identifiers):
    """Written without a look at the rules, which were not adjusted to them: 181 before R36."""
    totals, extra, _ = identifiers["documents_blind"]
    assert sum(score.gold for score in totals.values()) == 257
    assert sum(score.masked for score in totals.values()) >= 250
    assert extra <= 1


def test_text_that_only_reads_like_documents_is_left_alone(identifiers):
    """The one extra span is "WKR 604218", the shape of an identity card."""
    _, extra, _ = identifiers["documents_plain"]
    assert extra <= 1


def test_numbers_of_people_cards_and_other_countries_are_masked(identifiers):
    totals, extra, _ = identifiers["numbers"]
    assert {name: score for name, score in totals.items() if score.right_type != score.gold} == {}
    assert extra == 0


def test_the_numbers_of_another_author_are_masked_as_far_as_they_were(identifiers):
    """150 before R48 and 175 with rules written before these documents were read; the rest came
    from reading them. The one extra span is "Finch", a name the author did not mark."""
    totals, extra, _ = identifiers["numbers_other"]
    assert sum(score.gold for score in totals.values()) == 256
    assert sum(score.masked for score in totals.values()) >= 224
    assert extra <= 1


def test_text_that_only_reads_like_such_numbers_is_left_alone(identifiers):
    """The three were there before R48: a catalogue symbol "UK-50-116-3" and the word "alle"."""
    _, extra, _ = identifiers["numbers_plain"]
    assert extra <= 3


def test_claims_plates_papers_and_streets_without_a_number_are_masked(identifiers):
    totals, extra, _ = identifiers["papers"]
    assert {name: score for name, score in totals.items() if score.masked != score.gold} == {}
    assert extra == 0


def test_the_papers_of_another_author_are_masked_as_far_as_they_were(identifiers):
    """92 before R56 and 117 with rules written before the document was read; the rest came from
    reading it. A Czech invoice's number with a REGON's check digit was one extra span
    until R75."""
    totals, extra, _ = identifiers["papers_blind"]
    assert sum(score.gold for score in totals.values()) == 172
    assert sum(score.masked for score in totals.values()) >= 153
    assert extra == 0


def test_technical_numbers_and_invoices_are_left_alone(identifiers):
    """Versions, error codes, request ids, standards, invoices, orders and amounts."""
    _, extra, _ = identifiers["papers_plain"]
    assert extra == 0


def test_numbers_in_sentences_and_tables_with_uneven_rows_are_masked(identifiers):
    totals, extra, _ = identifiers["labels"]
    assert {name: score for name, score in totals.items() if score.masked != score.gold} == {}
    assert extra == 0
    assert identifiers["labels_plain"][1] == 0


def test_customers_and_contracts_are_masked_under_their_keys_and_other_ids_are_not(identifiers):
    """Two extra spans of each are "order_id": 600700800, nine digits a phone may have; the third
    is the same number in a column."""
    totals, extra, _ = identifiers["keys"]
    assert {name: score for name, score in totals.items() if score.right_type != score.gold} == {}
    assert extra <= 3
    assert identifiers["keys_plain"][1] <= 2


def test_the_id_of_a_customers_object_is_masked_and_the_ids_of_other_objects_are_not(identifiers):
    totals, extra, _ = identifiers["objects"]
    assert {name: score for name, score in totals.items() if score.right_type != score.gold} == {}
    assert sum(score.gold for score in totals.values()) == 20
    assert extra == 0
    assert identifiers["objects_plain"][1] == 0


def test_numbers_without_nr_are_masked_and_versions_dates_and_rows_are_not(identifiers):
    totals, extra, _ = identifiers["bare"]
    assert {name: score for name, score in totals.items() if score.right_type != score.gold} == {}
    assert sum(score.gold for score in totals.values()) == 28
    assert extra == 0
    assert identifiers["bare_plain"][1] == 0


def test_numbers_on_a_line_of_a_form_are_masked_and_what_else_stands_there_is_not(identifiers):
    """None of the 20 before R77."""
    totals, extra, _ = identifiers["forms"]
    assert {name: score for name, score in totals.items() if score.right_type != score.gold} == {}
    assert sum(score.gold for score in totals.values()) == 20
    assert extra == 0
    assert identifiers["forms_plain"][1] == 0


def test_names_on_a_line_of_a_form_are_masked_and_roles_and_remarks_are_not(identifiers):
    """17 of the 50 before A486. Nothing about the 15 left says they are names."""
    totals, extra, _ = identifiers["form_names"]
    assert totals["PERSON"].gold == 50
    assert totals["PERSON"].right_type >= 35
    assert extra == 0
    assert identifiers["form_names_plain"][1] == 0


def test_names_no_list_knows_are_masked_under_a_field_for_somebody(identifiers):
    """The one extra span is a firm, "Zefirtech Montage", under the name of a "kunde"."""
    totals, extra, _ = identifiers["people"]
    assert {name: score for name, score in totals.items() if score.right_type != score.gold} == {}
    assert sum(score.gold for score in totals.values()) == 23
    assert extra == 0
    assert identifiers["people_plain"][1] <= 1


def test_letterheads_footers_tables_and_foreign_papers_are_masked(identifiers):
    """63 of 196 before R65."""
    totals, extra, _ = identifiers["paperwork"]
    assert {name: score for name, score in totals.items() if score.right_type != score.gold} == {}
    assert sum(score.gold for score in totals.values()) == 196
    assert extra == 0


def test_the_paperwork_of_another_author_is_masked_as_far_as_it_was(identifiers):
    """259 before R65 and 270 with rules written before the document was read; the rest came from
    reading it. The extra spans are first names and signatures its author did not write down, since
    R75 "Hi Tom," and "Beste Femke," too."""
    totals, extra, _ = identifiers["paperwork_blind"]
    assert sum(score.gold for score in totals.values()) == 322
    assert sum(score.masked for score in totals.values()) == 322
    assert extra <= 13


def test_text_that_only_reads_like_paperwork_is_left_alone(identifiers):
    _, extra, _ = identifiers["paperwork_plain"]
    assert extra <= 5


def test_letters_chats_and_reports_are_masked(identifiers):
    """56 of 114 before R75."""
    totals, extra, _ = identifiers["letters"]
    assert {name: score for name, score in totals.items() if score.masked != score.gold} == {}
    assert sum(score.gold for score in totals.values()) == 114
    assert extra == 0


def test_the_letters_of_another_author_are_masked_as_far_as_they_were(identifiers):
    """179 before R75 and 193 with rules written before the document was read; the rest came from
    reading it. Left are nicknames of a chat, a firm's "w likwidacji" and names without a label."""
    totals, extra, _ = identifiers["letters_blind"]
    assert sum(score.gold for score in totals.values()) == 278
    assert sum(score.masked for score in totals.values()) >= 237
    assert extra == 0


def test_text_that_only_reads_like_letters_is_left_alone(identifiers):
    """All four were there before R75: a playground "Plac Zabaw 60", the standards "NF C 15-100"
    and "10204-2005", and the Italian "alle"."""
    _, extra, _ = identifiers["letters_plain"]
    assert extra <= 4


def test_the_numbers_of_trade_are_masked_once_they_are_asked_for(identifiers):
    """30 of the 35 by another author with rules written before they were read."""
    totals, extra, _ = identifiers["trade"]
    assert (totals["BUSINESS_DOCUMENT"].right_type, extra) == (26, 0)
    totals, extra, _ = identifiers["trade_blind"]
    assert sum(score.gold for score in totals.values()) == 35
    assert sum(score.masked for score in totals.values()) >= 34
    assert extra == 0


@needs_model
@pytest.mark.slow
def test_adding_the_polish_model_covers_almost_everything():
    totals, extra, _ = run(guards_for(with_ner=True, spacy_model="pl_core_news_md"))
    gold = sum(score.gold for score in totals.values())
    masked = sum(score.masked for score in totals.values())
    partial = sum(score.partial for score in totals.values())
    assert masked / gold >= 0.95
    assert partial == 0
    # The model still reads "ksiegowosci", typed without Polish letters, as a place, the hospital
    # ward "Oddział Chorób Wewnętrznych" as a company, and on the foreign invoices it tags country
    # names, "Company Registered in England and Wales", a Swedish line item and the month "August".
    assert extra <= 8


@needs_model
@pytest.mark.slow
def test_places_and_companies_are_what_the_model_adds():
    totals, _, _ = run(guards_for(with_ner=True, spacy_model="pl_core_news_md"))
    assert totals["ORG"].masked == totals["ORG"].gold
    # The model misses one "Zürich" on the Swiss invoice, where no postcode stands beside it.
    assert totals["LOCATION"].masked >= totals["LOCATION"].gold - 1
    assert totals["PERSON"].masked == totals["PERSON"].gold
