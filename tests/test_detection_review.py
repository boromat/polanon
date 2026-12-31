"""What a review of 0.6.0 before its release found the new rules masking, and nobody's name is.

The rules read who signs a letter, whom it greets and who "klient" or "obywatel" is from the words
beside a name. The same words stand before a title, a crowd, an office and a remark.
"""

import pytest

from polanon import Anonymizer, default_guards

RULES_ONLY = Anonymizer(default_guards(with_ner=False))


def masked(text: str) -> str:
    return RULES_ONLY.anonymize_sync(text).anonymized


@pytest.mark.parametrize(
    "text",
    [
        "Szanowny Panie,\nw odpowiedzi na pismo, Panie Dyrektorze, prosimy o termin.",
        "Szanowny Kliencie,\ndziękujemy za zamówienie.",
        "Szanowny Użytkowniku,\nTwoje hasło wygasa.",
        "Szanowna Redakcjo,\nprzesyłam sprostowanie.",
        "Dear User,\nplease read the terms.",
        "Dear Applicant,\nthank you for applying.",
        "Hi Guys,\nthe build is green.",
        "Cześć Kochani!\nJutro wyjeżdżamy.",
    ],
)
def test_a_greeting_of_a_title_or_a_crowd_names_nobody(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("Bonjour Clothilde,\nmerci pour votre message.", "Clothilde"),
        ("Cześć Dobromir,\nco słychać?", "Dobromir"),
        ("Dear Hedwig,\nthank you.", "Hedwig"),
    ],
)
def test_a_greeting_by_a_first_name_is_still_masked(text, name):
    assert masked(text) == text.replace(name, "<OSOBA_1>")


@pytest.mark.parametrize(
    "text",
    [
        "Obywatel Unii Europejskiej ma prawo pobytu.",
        "Jest obywatelem Unii Europejskiej.",
        "obywatel Stanów Zjednoczonych",
        "pracownik Lasów Państwowych",
        "Był pracownikiem Straży Granicznej.",
        "klient Banku Spółdzielczego",
        "uczeń Liceum Ogólnokształcącego",
        "Notariusz Rzeczypospolitej Polskiej",
        "Syndyk Masy Upadłościowej",
    ],
)
def test_what_somebody_is_of_is_not_who_they_are(text):
    assert masked(text) == text


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("Świadek Sędzimir Ogórkowicz zeznał.", "Sędzimir Ogórkowicz"),
        ("Jest klientem Zenobiuszem Kartaczem.", "Zenobiuszem Kartaczem"),
        ("umowa klienta Zenobiusza Kartacza", "Zenobiusza Kartacza"),
        ("pełnomocnik Jana Kowalskiego", "Jana Kowalskiego"),
        ("Pacjent Andrzej Maciej", "Andrzej Maciej"),
        ("Kierowca Zenobiusz Kartacz", "Zenobiusz Kartacz"),
    ],
)
def test_who_somebody_is_is_still_masked(text, name):
    assert masked(text) == text.replace(name, "<OSOBA_1>")


@pytest.mark.parametrize(
    "text",
    [
        "Z poważaniem\nInspektor Ochrony Danych",
        "Z poważaniem\nAdministrator Systemu",
        "Z poważaniem\nTwój Bank",
        "Kontakt: Infolinia Całodobowa",
    ],
)
def test_an_office_under_a_letter_signs_as_nobody(text):
    assert masked(text) == text


def test_a_name_under_a_letter_is_still_masked():
    assert masked("Z poważaniem\nZenobiusz Kartacz") == "Z poważaniem\n<OSOBA_1>"


@pytest.mark.parametrize(
    "text",
    [
        '{"city": "All"}',
        '{"city": "Remote"}',
        '{"miasto": "Wszystkie"}',
        '{"last_name": "Placeholder"}',
        '{"last_name": "Anonymous"}',
        '{"nazwisko": "Anonim"}',
        '{"street": "Default"}',
    ],
)
def test_a_field_filled_with_no_value_holds_nobody(text):
    assert masked(text) == text


def test_a_field_filled_with_a_name_is_still_masked():
    assert masked('{"city": "Radom", "last_name": "Ogórkowicz"}') == (
        '{"city": "<MIEJSCE_1>", "last_name": "<OSOBA_1>"}'
    )
