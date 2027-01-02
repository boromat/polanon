"""A company named again without its legal form takes the company's token."""

from __future__ import annotations

import pytest

from polanon import Anonymizer, StreamRestorer, default_guards, token_instructions
from polanon._company_names import company_name
from polanon.leaks import leaked_tokens
from polanon.pipeline import mask_known_values


@pytest.fixture(scope="module")
def anonymizer() -> Anonymizer:
    return Anonymizer(default_guards(with_ner=False))


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        (
            "Zielony Dom sp. z o.o. zawarła umowę. Zielony Dom zapłaci karę.",
            "<FIRMA_1> zawarła umowę. <FIRMA_1:nazwa> zapłaci karę.",
        ),
        (
            "Umowa z Zielony Dom. Strona: Zielony Dom sp. z o.o.",
            "Umowa z <FIRMA_1:nazwa>. Strona: <FIRMA_1>",
        ),
        (
            "„Zielony Dom” sp. z o.o. zapłaci, a „Zielony Dom” odda.",
            "<FIRMA_1> zapłaci, a „<FIRMA_1:nazwa>” odda.",
        ),
        ("Budex S.A. zapłaci. Budex nie.", "<FIRMA_1> zapłaci. <FIRMA_1:nazwa> nie."),
        ("Muster Handel GmbH i Muster Handel.", "<FIRMA_1> i <FIRMA_1:nazwa>."),
        (
            "Zielony Dom Plus S.A. i Zielony Dom sp. z o.o.: Zielony Dom Plus płaci.",
            "<FIRMA_1> i <FIRMA_2>: <FIRMA_1:nazwa> płaci.",
        ),
        # another spelling and an ending take a token of their own, so each comes back as written
        (
            "Zielony Dom S.A. i Zielony Dom, czyli ZIELONY DOM.",
            "<FIRMA_1> i <FIRMA_1:nazwa>, czyli <FIRMA_2>.",
        ),
        ("Budex S.A. płaci, wobec Budexu nic.", "<FIRMA_1> płaci, wobec <FIRMA_2> nic."),
        # two companies of one name: nobody's in particular
        (
            "Zielony Dom sp. z o.o. i Zielony Dom S.A., a Zielony Dom płaci.",
            "<FIRMA_1> i <FIRMA_2>, a <FIRMA_3> płaci.",
        ),
    ],
)
def test_the_bare_name_is_masked_and_comes_back_as_written(anonymizer, text, masked):
    result = anonymizer.anonymize_sync(text)
    assert result.anonymized == masked
    assert anonymizer.restore(masked, result.mapping) == text
    assert anonymizer.anonymize_sync(text, result.mapping).anonymized == masked
    assert mask_known_values(text, result.mapping) == masked


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        (
            "Dom sp. z o.o. kupiła dom. Dom stoi w lesie, a przez Dom płaciła.",
            "<FIRMA_1> kupiła dom. Dom stoi w lesie, a przez Dom płaciła.",
        ),
        ("Bank S.A. i Bank oraz bank.", "<FIRMA_1> i Bank oraz bank."),
        (
            "Zielony Dom sp. z o.o. kupiła zielony dom.",
            "<FIRMA_1> kupiła zielony dom.",
        ),
        (
            "Kasztan sp. z o.o. płaci. Kasztan zakwitł, kasztan też.",
            "<FIRMA_1> płaci. Kasztan zakwitł, kasztan też.",
        ),
    ],
)
def test_ordinary_words_stay_readable(anonymizer, text, masked):
    assert anonymizer.anonymize_sync(text).anonymized == masked


def test_a_later_message_names_the_company_bare(anonymizer):
    first = anonymizer.anonymize_sync("Zielony Dom sp. z o.o. zawarła umowę.")
    second = anonymizer.anonymize_sync("Ile zapłaci Zielony Dom?", first.mapping)
    assert second.anonymized == "Ile zapłaci <FIRMA_1:nazwa>?"
    assert second.mapping["<FIRMA_1:nazwa>"] == "Zielony Dom"
    assert leaked_tokens("Ile zapłaci Zielony Dom?", first.mapping) == ["<FIRMA_1>"]
    assert leaked_tokens("Kupił zielony dom.", second.mapping) == []


def test_a_model_may_write_the_token_itself(anonymizer):
    mapping = {"<FIRMA_1>": "Zielony Dom sp. z o.o.", "<FIRMA_2>": "Fundacja Zielony Dom"}
    assert anonymizer.restore("<FIRMA_1:nazwa> płaci", mapping) == "Zielony Dom płaci"
    assert anonymizer.restore("<FIRMA_2:nazwa> płaci", mapping) == "Fundacja Zielony Dom płaci"
    restorer = StreamRestorer(mapping)
    pieces = [restorer.feed(piece) for piece in ("płaci <FIR", "MA_1:na", "zwa> dziś")]
    assert "".join(pieces) + restorer.flush() == "płaci Zielony Dom dziś"


@pytest.mark.parametrize("language", ["pl", "en"])
def test_the_note_for_the_model_tells_of_it(language):
    assert "nazwa" in token_instructions(language)


@pytest.mark.parametrize(
    ("value", "name"),
    [
        ("Zielony Dom sp. z o.o.", "Zielony Dom"),
        ("Zielony Dom spółka z ograniczoną odpowiedzialnością", "Zielony Dom"),
        ("Pozwana Budex sp. z o.o.", "Budex"),
        ("Budex S.A.", "Budex"),
        ("Dom sp. z o.o.", None),
        ("Partner S.A.", None),
        ("Jan sp. z o.o.", None),
        ("Zielony Dom", None),
    ],
)
def test_the_name_without_the_legal_form(value, name):
    assert company_name(value) == name
