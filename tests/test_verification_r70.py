"""What the check of R64-R69 found no test held: each of these fails with its condition undone."""

import pytest

from polanon import Anonymizer, _matching, default_guards
from polanon._view import detection_view

ANONYMIZER = Anonymizer(default_guards(with_ner=False))


def masked(text):
    return ANONYMIZER.anonymize_sync(text).anonymized


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # The rule for a street with a number, and the one for a street without.
        ("biuro@kasztan.pl\nNIP 5250007738", "<EMAIL_1>\nNIP <NIP_1>"),
        ("biuro@kasztan.pl\nTel 7", "<EMAIL_1>\nTel 7"),
        ("kasztan.pl\nOferta 2026", "kasztan.pl\nOferta 2026"),
        (
            "kasztan.pl Nowości, 25-001 Karlino",
            "kasztan.pl Nowości, <KOD_POCZTOWY_1> <MIEJSCE_1>",
        ),
    ],
)
def test_a434_the_end_of_a_domain_is_no_square_in_either_rule_for_streets(text, expected):
    """The example of R65, "NIP 525 000 77 38", was masked right before the fix as well."""
    assert masked(text) == expected


def test_a430_a_value_is_indexed_as_it_is_written_and_not_only_as_it_is_read():
    """The marks after a password read as spaces in the text, and stay in the password itself."""
    value, text = "\uff14**", "**Hasło:** \uff14**\n"
    known = _matching.needles([(value, "SECRET")])
    haystack = _matching.Haystack.of(text, detection_view(text))
    assert _matching._find(text, haystack, known).holds(0)
    assert known[0].folded not in haystack.folded
    assert _matching.NeedleIndex(known).may_stand_in(text, haystack) == known


def test_a435_a_count_after_a_number_is_no_town():
    assert masked("nr 12, 28995 Olmeda") == "nr 12, <KOD_POCZTOWY_1> <MIEJSCE_1>"
    for counted in ("Downloads", "Habitants", "Januar"):
        assert masked(f"nr 12, 28995 {counted}") == f"nr 12, 28995 {counted}"


@pytest.mark.parametrize("none", ["s/n", "S/N"])
def test_a435_a_street_that_says_it_has_no_number_needs_no_postcode(none):
    assert masked(f"Oficina: Avda. de la Estación {none}") == "Oficina: <ADRES_1>"


def test_a435_a_seller_and_a_buyer_need_the_word_for_the_number_and_the_number():
    """Two columns with "Sprzedawca" and "Nabywca" over plain words name no firm."""
    without = "Sprzedawca | Nabywca\nHala Północ | Hala Druga\nNIP brak | NIP brak\n123456789 | -"
    assert "Hala Północ" in masked(without)
