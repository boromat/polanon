import pytest

from polanon.types import Span, merge_spans


def test_merge_spans_keeps_longer_on_overlap():
    spans = [Span(0, 5, "EMAIL"), Span(0, 20, "SECRET"), Span(25, 30, "PESEL")]
    merged = merge_spans(spans)
    assert [(s.start, s.end, s.entity_type) for s in merged] == [
        (0, 20, "SECRET"),
        (25, 30, "PESEL"),
    ]


def test_merge_spans_labels_by_confidence_and_keeps_the_rest_masked():
    """A loose NER span around an e-mail: the address keeps its label and the name stays masked.

    The previous rule kept only the more confident span, which unmasked "Jan Kowalski" here.
    """
    text = "Kontakt: Jan Kowalski <jan.k@firma.example>"
    ner = Span(text.index("Jan"), len(text), "PERSON", 0.85, "spacy_ner")
    email = Span(text.index("jan.k"), text.index(">"), "EMAIL", 1.0, "regex_pl")
    merged = merge_spans([ner, email], text)
    assert [(text[s.start : s.end], s.entity_type) for s in merged] == [
        ("Jan Kowalski", "PERSON"),
        ("jan.k@firma.example", "EMAIL"),
    ]


def test_merge_spans_without_the_text_keeps_leftovers_as_they_are():
    ner = Span(0, 40, "PERSON", 0.85, "spacy_ner")
    email = Span(8, 30, "EMAIL", 1.0, "regex_pl")
    assert merge_spans([ner, email]) == [
        Span(0, 8, "PERSON", 0.85, "spacy_ner"),
        email,
        Span(30, 40, "PERSON", 0.85, "spacy_ner"),
    ]


def test_merge_spans_joins_overlapping_detections_of_the_same_type():
    """Two detectors that disagree on where a name ends found one person, not a shorter one."""
    text = "z panem kamilem bednarkiem"
    guard = Span(8, 26, "PERSON", 0.9, "names_pl")
    model = Span(8, 15, "PERSON", 0.85, "spacy_ner")
    assert merge_spans([model, guard], text) == [guard]

    left = Span(0, 10, "PERSON", 0.85, "spacy_ner")
    right = Span(5, 20, "PERSON", 0.9, "names_pl")
    assert merge_spans([left, right]) == [Span(0, 20, "PERSON", 0.9, "names_pl")]


def test_merge_spans_breaks_a_complete_tie_by_detection_order():
    """Nine digits with a valid REGON checksum also look like a phone number; the guard's order
    of patterns decides, not the alphabetical order of the type names."""
    regon = Span(0, 9, "REGON", 1.0, "regex_pl")
    phone = Span(0, 9, "PHONE", 1.0, "regex_pl")
    assert merge_spans([regon, phone]) == [regon]
    assert merge_spans([phone, regon]) == [phone]


def test_merge_spans_keeps_touching_detections_apart():
    first = Span(0, 5, "PESEL")
    second = Span(5, 10, "PESEL")
    assert merge_spans([second, first]) == [first, second]


def test_merge_spans_uses_length_only_to_break_confidence_ties():
    short = Span(0, 5, "EMAIL", 1.0, "regex_pl")
    long = Span(0, 20, "SECRET", 1.0, "secrets")
    assert merge_spans([short, long]) == [long]


def test_merge_spans_keeps_non_overlapping_detections():
    first = Span(0, 5, "EMAIL", 1.0)
    second = Span(10, 20, "PESEL", 1.0)
    assert merge_spans([second, first]) == [first, second]


def test_a_string_that_is_not_a_token_has_no_entity_type():
    from polanon.policy import entity_type_for_token

    assert entity_type_for_token("<OSOBA_1>") == "PERSON"
    assert entity_type_for_token("zwykły tekst") == "UNKNOWN"
    assert entity_type_for_token("<NIEZNANY_1>") == "UNKNOWN"


@pytest.mark.parametrize(
    ("token", "entity_type"),
    [
        ("<OSOBA_1:celownik>", "PERSON"),
        ("<OSOBA_1:narzednik>", "PERSON"),  # without Polish letters, as restoring reads it
        ("<OSOBA_1:nazwisko>", "PERSON"),
        ("<OSOBA_1:nazwisko:celownik>", "PERSON"),
        ("<KW_2>", "LAND_REGISTER"),
        ("<OSOBA_1:Kowalski>", "UNKNOWN"),  # a word that names no case is text
        ("<OSOBA_1:nazwisko:Kowalski>", "UNKNOWN"),
    ],
)
def test_a_token_with_a_case_or_a_surname_part_has_its_persons_type(token, entity_type):
    """A mapping holds a surname written alone as <OSOBA_1:nazwisko:celownik>; an application that
    stores each key with its type got UNKNOWN for it, and lost it when it erased the person."""
    from polanon.policy import entity_type_for_token

    assert entity_type_for_token(token) == entity_type


def test_the_facade_sweeps_a_restored_answer():
    from polanon import Anonymizer, RegexGuard
    from polanon.policy import ENTITY_TYPES

    anonymizer = Anonymizer([RegexGuard()], enabled=set(ENTITY_TYPES))
    mapping = {"<PESEL_1>": "50810112354"}

    # A value that came back from the mapping is expected and says nothing.
    assert anonymizer.sweep("Sprawa 50810112354 zamknięta.", mapping).is_clean

    # A token nobody allocated means the model invented a reference.
    invented = anonymizer.sweep("Sprawa <PESEL_9> zamknięta.", mapping)
    assert invented.unknown_tokens == ["<PESEL_9>"]

    # Personal data in the answer that was never in the question is worth a warning.
    surprise = anonymizer.sweep("Sprawa 50810112354 i 45831523452.", mapping)
    assert [s.entity_type for s in surprise.new_spans] == ["PESEL"]
    assert not surprise.is_clean


def test_merge_spans_breaks_a_tie_by_the_first_report_of_a_value_seen_twice():
    """Two guards reporting the same REGON must not hand the tie to the phone rule between them."""
    regon = Span(0, 9, "REGON", 1.0, "regex_pl")
    phone = Span(0, 9, "PHONE", 1.0, "regex_pl")
    regon_again = Span(0, 9, "REGON", 1.0, "custom")
    assert [s.entity_type for s in merge_spans([regon, phone, regon_again])] == ["REGON"]


def test_a_secret_is_masked_whole_with_what_was_detected_inside_it():
    """'hasło: "jan.kowalski@example.com#!"' went out as "<EMAIL_1>#!", most of the password."""
    text = 'hasło: "jan.kowalski@example.com#!"'
    secret = Span(8, 31, "SECRET", 0.9)
    email = Span(8, 29, "EMAIL", 1.0)
    assert merge_spans([email, secret], text) == [secret]


def test_a_detection_reaching_out_of_a_secret_keeps_its_own_part():
    secret = Span(0, 10, "SECRET", 0.9)
    phone = Span(5, 20, "PHONE", 1.0)
    merged = merge_spans([secret, phone])
    assert [(span.start, span.end, span.entity_type) for span in merged] == [
        (0, 5, "SECRET"),
        (5, 20, "PHONE"),
    ]


def test_a_stored_list_of_types_keeps_only_real_ones():
    from polanon.policy import enabled_entities

    assert enabled_entities("PESEL, EMAIL,,PERSONS ,IBAN") == {"PESEL", "EMAIL", "IBAN"}


@pytest.mark.parametrize(
    "stored", ["person,pesel", "PERSON;PESEL", "Person ; PESEL;", "osoba, Pesel", "PERSON;pesel,"]
)
def test_a_stored_list_of_types_is_read_in_any_case_and_with_semicolons(stored):
    """It gave an empty set, and an anonymizer that masked nothing without a word."""
    from polanon.policy import enabled_entities

    assert enabled_entities(stored) == {"PERSON", "PESEL"}


@pytest.mark.parametrize("stored", ["PERSONS", "PERSON PESEL", "PERSON|PESEL"])
def test_a_stored_list_that_names_no_type_is_refused_and_an_empty_one_is_not(stored):
    from polanon.policy import enabled_entities

    assert enabled_entities("") == enabled_entities(" , ") == set()
    with pytest.raises(ValueError, match="nothing would be masked"):
        enabled_entities(stored)


@pytest.mark.parametrize(
    ("stored", "said"),
    [
        ("pesel, emial, IBAN", ["name 2 of 3", "Did you mean EMAIL?"]),
        ("PERSONS;pesel", ["name 1 of 2", "Did you mean PERSON?"]),
        ("pesel, OSOBY", ["name 2 of 2", "Did you mean OSOBA?"]),
    ],
)
def test_a236_a_misspelt_type_in_a_stored_list_is_a_warning_with_the_one_meant(
    caplog, stored, said
):
    """The e-mails went out in clear, and nobody who filled the field in was told."""
    from polanon.policy import enabled_entities

    with caplog.at_level("WARNING", logger="polanon.policy"):
        assert "PESEL" in enabled_entities(stored)
    (record,) = caplog.records
    assert all(part in record.getMessage() for part in said)


def test_a236_the_warning_does_not_quote_what_was_typed(caplog):
    from polanon.policy import enabled_entities

    assert enabled_entities("PESEL, Szczepan Wichrowski") == {"PESEL"}
    (record,) = caplog.records
    assert "Wichrowski" not in record.getMessage()
    assert "Did you mean" not in record.getMessage()


@pytest.mark.parametrize("stored", ["pesel, OSOBA; GPS", "", " , ", "PESEL,,IBAN,"])
def test_a236_a_list_of_real_types_is_read_without_a_warning(caplog, stored):
    from polanon.policy import enabled_entities

    enabled_entities(stored)
    assert caplog.records == []


def test_a_type_is_named_as_itself_or_as_its_tokens_label_in_any_case():
    from polanon.policy import entity_type_named

    assert entity_type_named("COORDINATES") == "COORDINATES"
    assert entity_type_named(" gps ") == "COORDINATES"
    assert entity_type_named("Osoba") == "PERSON"
    assert entity_type_named("znak_sprawy") == "CASE_REFERENCE"
    assert entity_type_named("pesel") == "PESEL"
    with pytest.raises(ValueError, match=r"^'GSP' is no entity type; .* COORDINATES \(GPS\), "):
        entity_type_named("GSP")


def _people(text, *names):
    """Person spans over the given pieces of the text, each at its first place after the last."""
    spans, at = [], 0
    for name in names:
        start = text.index(name, at)
        spans.append(Span(start, start + len(name), "PERSON", 0.85, "spacy_ner"))
        at = start + len(name)
    return spans


def test_a_person_s_initials_and_the_rest_of_the_name_are_one_person():
    """ "George W. Bush" went out as "<OSOBA_1> <OSOBA_2>" and "C. Alexander i S. Ishikawa" as
    four people: one detector stopped at the initial, another started after it."""
    cases = [
        ("Wypowiedział się George W. Bush.", ("George W.", "Bush"), ["George W. Bush"]),
        ("Wypowiedział się George W. Bush.", ("George", "W. Bush"), ["George W. Bush"]),
        (
            "Autorzy: C. Alexander i S. Ishikawa.",
            ("C.", "Alexander", "S.", "Ishikawa"),
            ["C. Alexander", "S. Ishikawa"],
        ),
        ("Cytuje J. G. Ballarda.", ("J.", "G.", "Ballarda"), ["J. G. Ballarda"]),
    ]
    for text, pieces, expected in cases:
        merged = merge_spans(_people(text, *pieces), text)
        assert [text[s.start : s.end] for s in merged] == expected


def test_two_people_side_by_side_without_an_initial_stay_two():
    text = "Byli tam Jan Kowalski Anna Nowak, a także Ł. Ż."
    merged = merge_spans(_people(text, "Jan Kowalski", "Anna Nowak"), text)
    assert [text[s.start : s.end] for s in merged] == ["Jan Kowalski", "Anna Nowak"]
    text = "Spotkał Kowalskiego. Nowak przyszedł później."
    merged = merge_spans(_people(text, "Kowalskiego", "Nowak"), text)
    assert [text[s.start : s.end] for s in merged] == ["Kowalskiego", "Nowak"]
