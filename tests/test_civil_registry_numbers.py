"""The number of an entry in the civil registry: a document's number, told by its shape alone."""

from __future__ import annotations

import pytest

from polanon import Anonymizer, default_guards


@pytest.fixture(scope="module")
def anonymizer() -> Anonymizer:
    return Anonymizer(default_guards(with_ner=False))


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("Akt urodzenia nr 1465011/00/AU/2015/123456.", "Akt urodzenia nr <NR_DOKUMENTU_1>."),
        ("Odpis 1465011/00/AM/2019/004521, dwie strony", "Odpis <NR_DOKUMENTU_1>, dwie strony"),
        ("1465011/00/AZ/2020/12", "<NR_DOKUMENTU_1>"),
        ("akt zgonu 1465011 / 00 / az / 2020 / 77", "akt zgonu <NR_DOKUMENTU_1>"),
    ],
)
def test_the_number_is_masked_with_words_before_it_and_without(anonymizer, text, masked):
    result = anonymizer.anonymize_sync(text)
    assert result.anonymized == masked
    assert [span.entity_type for span in result.spans] == ["DOCUMENT_NUMBER"]
    assert anonymizer.restore(result.anonymized, result.mapping) == text


@pytest.mark.parametrize(
    "text",
    [
        "Plik 1465011/00/AB/2015/123456 gotowy",  # no kind of an entry
        "Plik 1465011/01/2015 gotowy",
        "Strona a/1465011/00/AU/2015/123456 w menu",  # a piece of a path
        "Kwota 1465011/00/AU/3015/1 nieznana",  # no year
    ],
)
def test_other_numbers_with_slashes_stay_readable(anonymizer, text):
    assert anonymizer.anonymize_sync(text).anonymized == text
