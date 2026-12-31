"""Tokens a model bends and short forms of known names in an answer: A186 and A188 of the audit.

Invented data only.
"""

import pytest

from polanon import Anonymizer, default_guards

ANONYMIZER = Anonymizer(default_guards(with_ner=False))

HELD = {
    "<OSOBA_1>": "Jan Wichrowski",
    "<TELEFON_1>": "601 234 567",
    "<DATA_URODZENIA_1>": "12.03.1985",
    "<NIP_1>": "5260000005",
}


def unknown(answer):
    return ANONYMIZER.sweep(answer, HELD).unknown_tokens


@pytest.mark.parametrize(
    "token",
    [
        "<OSOBA1>",
        "<OSOBĄ_1>",
        "<Osoba nr 1>",
        "<OSOBA nr. 1>",
        "<osobę 1>",
        "[OSOBA #1]",
        "&lt;OSOBA1&gt;",
        "OSOBĄ_1",
        "<telefonem 1>",
        "<telefonami 1>",
        "<Data urodzenia nr 1>",
        "<nip1>",
    ],
)
def test_a186_a_bent_token_is_reported_as_written(token):
    assert unknown(f"Pan {token} prosi.") == [token]


@pytest.mark.parametrize(
    "text",
    [
        "<h1>",
        "<OSOBA2>",
        "<Osobowość 1>",
        "<nipel 1>",
        "<telefoniczny 1>",
        "<Osoba mr 1>",
        "<b1>",
        "<Data 1>",
        "OSOBA1",
    ],
)
def test_a186_what_is_no_token_of_the_mapping_is_not_reported(text):
    assert unknown(f"Tu {text} jest.") == []


@pytest.mark.parametrize(
    "held", ["Jan Kowalski", "Jana Kowalskiego", "Jan Wichura", "Janem Wichurą"]
)
@pytest.mark.parametrize("answer", ["Panie Janku, proszę o kontakt", "Rozmawiałem z Jankiem"])
def test_a188_the_short_form_of_a_known_name_is_no_news(held, answer):
    assert ANONYMIZER.sweep(answer, {"<OSOBA_1>": held}).is_clean


def test_a188_a_woman_s_short_form_is_no_news():
    mapping = {"<OSOBA_1>": "Katarzyna Nowak"}
    assert ANONYMIZER.sweep("Pani Kasiu, dziękuję. Kaśka Nowak", mapping).is_clean


@pytest.mark.parametrize("answer", ["Panie Tomku, proszę", "Janek Nowak dzwonił", "Pani Kasiu"])
def test_a188_somebody_else_s_is_reported(answer):
    assert ANONYMIZER.sweep(answer, {"<OSOBA_1>": "Jan Kowalski"}).new_spans
