"""A108: conditions outside polanon.docs that could be turned round without a test noticing."""

from polanon import Span, _known_parts
from polanon.guards import _fields, arbiter
from polanon.guards.company_pl import _overlaps
from polanon.guards.denylist import DenylistGuard


def test_the_surname_declined_with_the_first_name_leaves_what_begins_with_the_surname():
    """ "Stępnia" may open a sentence and no stem gives it; "Kowalskiemu" is masked as a part."""
    assert "Stępnia" in _known_parts._declined_surname("Jan Stępień", ["Stępień"])
    assert _known_parts._declined_surname("Jan Kowalski", ["Kowalski"]) == []


def test_only_an_e_mail_address_gives_the_parts_of_the_name_in_it():
    address = "anna.kowalczyk@example.com"
    assert _known_parts.person_parts(address, "EMAIL")
    assert _known_parts.person_parts(address, "LINK") == []


def test_spans_overlap_only_where_they_share_a_letter():
    span = Span(10, 20, "ORG", 0.9, "test")
    beside = [Span(0, 10, "ORG", 0.9, "test"), Span(20, 30, "ORG", 0.9, "test")]
    assert not _overlaps(span, beside)
    assert _overlaps(span, [*beside, Span(19, 30, "ORG", 0.9, "test")])


def test_a_listed_number_of_nine_digits_is_found_however_its_groups_are_written():
    guard = DenylistGuard(["601 234 567"])
    text = "Tel. 601-234-567"
    assert [text[s.start : s.end] for s in guard.detect(text, {"ORG"})] == ["601-234-567"]


def test_the_edges_of_a_fragment_lose_blanks_and_marks_alike():
    text = " „Jan Żółw”, "
    start, end = arbiter._trim(text, 0, len(text))
    assert text[start:end] == "Jan Żółw"


def test_a_surname_of_two_letters_fills_its_field():
    assert _fields.is_a_surname("Li")
    assert not _fields.is_a_surname("L")
