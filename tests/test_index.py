"""Masking for a search index: documents, the questions after them, and the store of tokens."""

import re
import threading

import pytest

from polanon import (
    CASED_TOKEN_PATTERN,
    TOKEN_PATTERN,
    Anonymizer,
    InMemoryMappingStore,
    MaskingUnavailableError,
    MockJudge,
    Pseudonyms,
    RegexGuard,
    StoredValue,
    default_guards,
    stored_mapping,
    tokens_in,
)
from polanon import index as index_module
from polanon.guards.base import Guard
from polanon.types import Span

KEY = bytes(range(32))
TOKEN = re.compile(TOKEN_PATTERN)
CASED = re.compile(CASED_TOKEN_PATTERN)

#: Two documents that name the same people in other cases, and identifiers written differently.
CONTRACT = [
    "Umowa zawarta między Firmą Kot Sp. z o.o. a Janem Kowalskim, PESEL 50810112354.",
    "Pełnomocnikiem Jana Kowalskiego jest Anna Nowak, tel. +48 600 100 200.",
]
NOTE = ["Notatka: Jan Kowalski dzwonił, prosi o kontakt pod 600-100-200. Anna Nowak też."]


def stable(store=None, digits=12):
    collisions = None if store is None else store.collisions
    pseudonyms = Pseudonyms(KEY, digits=digits, collisions=collisions)
    return Anonymizer(default_guards(with_ner=False), pseudonyms=pseudonyms)


def originals(store):
    return {entry.value for entry in store.get(list(store._entries)).values()}


# --- the store ---


def test_the_store_keeps_the_first_value_of_a_token_and_reports_it_after():
    store = InMemoryMappingStore()
    first = StoredValue("Jan Kowalski", "aa")
    assert store.add({"<OSOBA_1>": first}) == {}
    assert store.add({"<OSOBA_1>": StoredValue("Anna Nowak", "bb")}) == {"<OSOBA_1>": first}
    assert store.get(["<OSOBA_1>", "<OSOBA_2>"]) == {"<OSOBA_1>": first}
    assert len(store) == 1


def test_two_threads_adding_one_token_store_one_value():
    store = InMemoryMappingStore()
    held = []
    barrier = threading.Barrier(8)

    def add(number):
        barrier.wait()
        held.append(store.add({"<OSOBA_1>": StoredValue(f"value {number}", str(number))}))

    threads = [threading.Thread(target=add, args=(number,)) for number in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(store) == 1
    assert sum(1 for result in held if not result) == 1


# --- indexing ---


def test_the_passages_of_a_document_share_one_mapping():
    masked = stable().mask_chunks(CONTRACT)
    person = Pseudonyms(KEY).token("Jan Kowalski", "PERSON")
    assert person in masked.texts[0]
    assert person in masked.texts[1]
    assert masked.mapping[person] == "Janem Kowalskim"


def test_a_value_found_in_a_later_passage_is_masked_in_an_earlier_one():
    """The surname alone is recognised only once the full name has been read."""
    masked = stable().mask_chunks(["Kowalski spóźnił się.", "Jan Kowalski przeprasza."])
    assert "Kowalski" not in masked.texts[0]


def test_each_passage_restores_exactly_as_it_was_written():
    masked = stable().mask_chunks(CONTRACT)
    for text, mapping, original in zip(masked.texts, masked.mappings, CONTRACT, strict=True):
        assert Anonymizer.restore(text, mapping) == original


def test_a_whole_document_may_be_given_as_one_text():
    masked = stable().mask_chunks(NOTE[0])
    assert len(masked.texts) == 1


def numbered():
    """Without stable tokens the tokens are numbered, and a person in another case gets its case."""
    return Anonymizer(default_guards(with_ner=False))


def test_a_person_named_in_another_case_is_masked_without_stable_tokens():
    """Cutting the passages apart took "<OSOBA_1:dopełniacz>" for no token and failed."""
    masked = numbered().mask_chunks(
        ["Jan Kowalski podpisał umowę.", "Umowa Jana Kowalskiego jest ważna."]
    )
    assert masked.texts == ["<OSOBA_1> podpisał umowę.", "Umowa <OSOBA_1:dopełniacz> jest ważna."]
    assert masked.mapping == {"<OSOBA_1>": "Jan Kowalski"}
    # The second passage keeps the form its case is declined from, under the token without one.
    assert masked.mappings == [{"<OSOBA_1>": "Jan Kowalski"}, {"<OSOBA_1>": "Jan Kowalski"}]


@pytest.mark.parametrize(
    ("passages", "mapping"),
    [
        (["Jan Kowalski podpisał umowę.", "Umowa Jana Kowalskiego jest ważna."], None),
        # The document keeps the genitive; the words as written would restore the nominative twice.
        (["Umowa Jana Kowalskiego.", "Jan Kowalski podpisał umowę Jana Kowalskiego."], None),
        (["Anna Nowak podpisała.", "Umowa Anny Nowak jest ważna. Annie Nowak dano aneks."], None),
        # The form the case is declined from comes from an earlier turn of the conversation.
        (["Umowa Jana Kowalskiego jest ważna."], {"<OSOBA_1>": "Jan Kowalski"}),
    ],
)
def test_each_passage_with_a_case_restores_exactly_with_its_own_mapping(passages, mapping):
    masked = numbered().mask_chunks(passages, mapping)
    assert any(match["case"] for text in masked.texts for match in CASED.finditer(text))
    for text, written, original in zip(masked.texts, masked.mappings, passages, strict=True):
        assert all(TOKEN.fullmatch(token) for token in written)  # a case is never in a key
        assert Anonymizer.restore(text, written) == original


#: A person named in full, and in the next passage by the surname alone, in another case.
SURNAME_LATER = ["Jan Kowalski podpisał umowę.", "Aneks przekazano Kowalskiemu wczoraj."]


@pytest.mark.parametrize("anonymizer", [numbered, stable])
def test_a_surname_alone_in_another_case_is_masked_and_each_passage_restores(anonymizer):
    """Numbered tokens write it "<OSOBA_1:nazwisko:celownik>", which cutting took for no token."""
    masked = anonymizer().mask_chunks(SURNAME_LATER)
    assert "Kowalski" not in masked.texts[1]
    for text, written, original in zip(masked.texts, masked.mappings, SURNAME_LATER, strict=True):
        assert Anonymizer.restore(text, written) == original


def test_a_surname_alone_is_kept_under_its_own_token_as_the_passage_wrote_it():
    """Read through the person's "Jan Kowalski", it would come back "Kowalskiemu"."""
    passages = ["Jan Kowalski podpisał umowę.", "Aneks przekazano KOWALSKIEMU wczoraj."]
    masked = numbered().mask_chunks(passages)
    assert masked.texts[1] == "Aneks przekazano <OSOBA_1:nazwisko:celownik> wczoraj."
    assert masked.mappings[1]["<OSOBA_1:nazwisko:celownik>"] == "KOWALSKIEMU"
    assert Anonymizer.restore(masked.texts[1], masked.mappings[1]) == passages[1]


def test_indexing_writes_nothing_that_names_a_value_to_the_passages():
    store = InMemoryMappingStore()
    masked = stable(store).index_chunks(CONTRACT, store)
    for value in originals(store) | set(masked.mapping.values()):
        for text in masked.texts:
            assert value not in text


def test_the_store_gets_a_name_in_the_nominative_and_a_fingerprint():
    store = InMemoryMappingStore()
    masked = stable(store).index_chunks(CONTRACT, store)
    pseudonyms = Pseudonyms(KEY)
    person = pseudonyms.token("Jan Kowalski", "PERSON")
    assert store.get([person]) == {
        person: StoredValue("Jan Kowalski", pseudonyms.fingerprint("Jan Kowalski", "PERSON"))
    }
    assert set(store.get(list(masked.mapping))) == set(masked.mapping)


def test_the_question_meets_the_tokens_of_every_document_that_names_the_same_people():
    store = InMemoryMappingStore()
    anonymizer = stable(store)
    contract = anonymizer.index_chunks(CONTRACT, store)
    note = anonymizer.index_chunks(NOTE, store)
    question = anonymizer.mask_query("Co podpisał Jan Kowalski i jaki ma numer 600 100 200?", store)
    asked = tokens_in(question.anonymized)
    assert len(asked) == 2
    assert asked <= tokens_in(*contract.texts)
    assert asked <= tokens_in(*note.texts)


def test_a_found_passage_and_the_answer_restore_from_the_store_also_while_streaming():
    store = InMemoryMappingStore()
    anonymizer = stable(store)
    contract = anonymizer.index_chunks(CONTRACT, store)
    question = anonymizer.mask_query("Kto jest pełnomocnikiem Jana Kowalskiego?", store)
    passage = contract.texts[1]
    mapping = question.mapping | stored_mapping(store, question.anonymized, passage)
    assert Anonymizer.restore(passage, mapping) == (
        "Pełnomocnikiem Jan Kowalski jest Anna Nowak, tel. +48 600 100 200."
    )
    person = Pseudonyms(KEY).token("Anna Nowak", "PERSON")
    answer = f"Pełnomocnikiem jest {person}."
    for cut in range(1, len(answer)):
        restorer = Anonymizer.stream_restorer(mapping)
        shown = restorer.feed(answer[:cut]) + restorer.feed(answer[cut:]) + restorer.flush()
        assert shown == "Pełnomocnikiem jest Anna Nowak."


def test_a_passage_from_the_index_masked_again_keeps_its_tokens():
    """A found passage put into a turn is masked again; its tokens must come through whole."""
    store = InMemoryMappingStore()
    anonymizer = stable(store)
    passage = anonymizer.index_chunks(CONTRACT, store).texts[0]
    turn = anonymizer.turn(mapping=stored_mapping(store, passage))
    assert turn.mask(passage) == passage


# --- collisions ---


class Numbers(Guard):
    """Reports every run of eleven digits as a PESEL, checksum or not."""

    name = "numbers"

    def detect(self, text, enabled):
        return [
            Span(m.start(), m.end(), "PESEL", 1.0, self.name) for m in re.finditer(r"\d{11}", text)
        ]


def colliding_pair(pseudonyms):
    seen = {}
    for serial in range(100_000):
        value = f"{serial:011d}"
        token = pseudonyms.token(value, "PESEL")
        if token in seen:
            return seen[token], value, token
        seen[token] = value
    raise AssertionError("no collision found")


def short_tokens(store):
    pseudonyms = Pseudonyms(KEY, digits=6, collisions=store.collisions)
    return Anonymizer([Numbers()], enabled={"PESEL"}, pseudonyms=pseudonyms), pseudonyms


def test_a_collision_with_a_stored_value_gives_the_newcomer_a_longer_token():
    store = InMemoryMappingStore()
    anonymizer, pseudonyms = short_tokens(store)
    first, second, token = colliding_pair(Pseudonyms(KEY, digits=6))
    assert tokens_in(*anonymizer.index_chunks([f"Numer {first}."], store).texts) == {token}
    later = tokens_in(*anonymizer.index_chunks([f"Numer {second}."], store).texts)
    (longer,) = later
    assert len(longer) == len(token) + 4
    assert store.collisions == {token: pseudonyms.fingerprint(first, "PESEL")}
    assert store.get([token])[token].value == first
    assert store.get([longer])[longer].value == second


def test_a_question_about_a_value_that_collides_finds_nothing_of_the_other():
    store = InMemoryMappingStore()
    anonymizer, _ = short_tokens(store)
    first, second, token = colliding_pair(Pseudonyms(KEY, digits=6))
    anonymizer.index_chunks([f"Numer {first}."], store)
    question = anonymizer.mask_query(f"Czyj jest numer {second}?", store)
    assert token not in question.anonymized
    assert anonymizer.mask_query(f"Czyj jest numer {first}?", store).anonymized == (
        f"Czyj jest numer {token}?"
    )


def test_a_later_turn_of_a_conversation_that_holds_a_colliding_token_is_not_refused():
    """The question gave the second value the token before the first was indexed under it."""
    store = InMemoryMappingStore()
    anonymizer, _ = short_tokens(store)
    first, second, token = colliding_pair(Pseudonyms(KEY, digits=6))
    asked = anonymizer.mask_query(f"Czyj jest numer {second}?", store)
    assert token in asked.anonymized
    anonymizer.index_chunks([f"Numer {first}."], store)
    later = anonymizer.mask_query("A co dalej?", store, asked.mapping)
    assert later.anonymized == "A co dalej?"
    again = anonymizer.mask_query(f"A {first}?", store, asked.mapping)
    assert token not in again.anonymized
    assert Anonymizer.restore(again.anonymized, again.mapping) == f"A {first}?"


def test_a_pass_that_meets_a_collision_leaves_nothing_in_the_store():
    """A value moved to a longer token on the next pass left its data under the first one."""
    store = InMemoryMappingStore()
    anonymizer, _ = short_tokens(store)
    first, second, _ = colliding_pair(Pseudonyms(KEY, digits=6))
    one = anonymizer.index_chunks([f"Numer {first}."], store)
    two = anonymizer.index_chunks([f"Numery {second} i {first}."], store)
    assert set(store._entries) == tokens_in(*one.texts, *two.texts)


def test_a_collision_inside_one_document_is_recorded_for_the_texts_after_it():
    store = InMemoryMappingStore()
    anonymizer, pseudonyms = short_tokens(store)
    first, second, token = colliding_pair(Pseudonyms(KEY, digits=6))
    masked = anonymizer.index_chunks([f"Numery {first} i {second}."], store)
    longer = TOKEN.findall(masked.texts[0])  # groups: label and number
    assert len(longer) == 2
    assert store.collisions == {token: pseudonyms.fingerprint(first, "PESEL")}
    question = anonymizer.mask_query(f"Numer {second}?", store)
    assert tokens_in(question.anonymized) <= tokens_in(masked.texts[0])
    assert token not in question.anonymized


# --- refusals ---


def test_indexing_needs_stable_tokens():
    store = InMemoryMappingStore()
    plain = Anonymizer(default_guards(with_ner=False))
    with pytest.raises(ValueError, match="pseudonyms"):
        plain.index_chunks(CONTRACT, store)
    with pytest.raises(ValueError, match="pseudonyms"):
        plain.mask_query("Co podpisał Jan Kowalski?", store)


def test_indexing_refuses_a_judge():
    judged = Anonymizer([RegexGuard()], judge=MockJudge({}), pseudonyms=Pseudonyms(KEY))
    with pytest.raises(ValueError, match="judge"):
        judged.mask_chunks(CONTRACT)


@pytest.mark.parametrize("chunks", [[b"bytes"], [None], ["tekst", 7]])
def test_a_passage_that_is_not_text_is_refused(chunks):
    with pytest.raises(TypeError, match="str"):
        stable().mask_chunks(chunks)


def test_a_question_that_is_not_text_is_refused():
    with pytest.raises(TypeError, match="str"):
        stable().mask_query(["Kto?"], InMemoryMappingStore())


class Broken(Guard):
    name = "broken"

    def detect(self, text, enabled):
        raise RuntimeError(f"cannot read {text}")


def test_a_failing_detector_refuses_the_document_without_quoting_it():
    anonymizer = Anonymizer([Broken()], pseudonyms=Pseudonyms(KEY))
    with pytest.raises(MaskingUnavailableError) as raised:
        anonymizer.index_chunks(["Jan Kowalski, PESEL 50810112354."], InMemoryMappingStore())
    assert "50810112354" not in str(raised.value)


class FickleStore(InMemoryMappingStore):
    """Claims to hold every token for some other value, as a store shared under two keys would."""

    def get(self, tokens):
        return {token: StoredValue("someone else", "other") for token in tokens}

    def add(self, entries):
        return {token: StoredValue("someone else", "other") for token in entries}


def test_collisions_that_never_settle_are_refused():
    from polanon import PseudonymCollisionError

    with pytest.raises(PseudonymCollisionError, match="same key"):
        stable().index_chunks(["PESEL 50810112354."], FickleStore())
    with pytest.raises(PseudonymCollisionError, match="same key"):
        stable().mask_query("PESEL 50810112354?", FickleStore())


class Unavailable(Guard):
    name = "unavailable"

    def detect(self, text, enabled):
        raise MaskingUnavailableError("the model is not installed")


def test_a_refusal_from_a_detector_comes_through_as_it_was_raised():
    anonymizer = Anonymizer([Unavailable()], pseudonyms=Pseudonyms(KEY))
    with pytest.raises(MaskingUnavailableError, match="not installed"):
        anonymizer.mask_chunks(["PESEL 50810112354."])


def test_a_placeholder_in_a_passage_stands_for_itself_and_is_not_stored():
    store = InMemoryMappingStore()
    masked = stable(store).index_chunks(["Szablon: <PESEL_1>. Klient Jan Kowalski."], store)
    assert masked.mappings[0]["<PESEL_1>"] == "<PESEL_1>"
    assert store.get(["<PESEL_1>"]) == {}
    assert Anonymizer.restore(masked.texts[0], masked.mappings[0]) == (
        "Szablon: <PESEL_1>. Klient Jan Kowalski."
    )


# --- names the store knows ---

APPLICATION = ["Wniosek złożył Tomasz Kowalczyk. Kowalczyk prosi o szybką odpowiedź."]


def indexed():
    store = InMemoryMappingStore()
    anonymizer = stable(store)
    anonymizer.index_chunks(APPLICATION, store)
    return anonymizer, store, Pseudonyms(KEY).token("Kowalczyk", "PERSON")


@pytest.mark.parametrize(
    ("question", "masked"),
    [
        ("Co podpisał Kowalczyk?", "Co podpisał {}?"),
        ("Umowy Kowalczyka z 2025 roku", "Umowy {} z 2025 roku"),
        ("Czy Kowalczykiem ktoś się zajął?", "Czy {} ktoś się zajął?"),
    ],
)
def test_a_surname_alone_in_a_question_gets_the_token_the_store_holds(question, masked):
    """No rule reads a lone surname: without the store it went out and found nothing."""
    anonymizer, store, surname = indexed()
    assert anonymizer.mask_query(question, store).anonymized == masked.format(surname)
    assert anonymizer.mask_query(question, store, lookup=False).anonymized == question


@pytest.mark.parametrize(
    "question", ["Co podpisał Kowalczyk?", "Faktura dla Kowalczyka.", "Kowalczykowi wysłano"]
)
def test_a_surname_alone_is_found_once_the_full_name_was_indexed(question):
    """The store held only "Jan Kowalczyk", so the surname alone went out and found nothing."""
    store = InMemoryMappingStore()
    anonymizer = stable(store)
    anonymizer.index_chunks(["Umowę podpisał Jan Kowalczyk."], store)
    surname = Pseudonyms(KEY).token("Kowalczyk", "PERSON")
    assert surname in anonymizer.mask_query(question, store).anonymized
    assert store.get([surname])[surname].value == "Kowalczyk"


def test_a_name_a_language_model_guessed_gives_no_surname_to_the_store():
    """Without a first name the rules know, the other word may be anything, such as "Ads"."""

    class Guess(Guard):
        name = "guess"

        def detect(self, text, enabled):
            start = text.find("Google Ads")
            return [Span(start, start + 10, "PERSON", 0.85, self.name)] if start >= 0 else []

    store = InMemoryMappingStore()
    anonymizer = Anonymizer([Guess()], pseudonyms=Pseudonyms(KEY))
    anonymizer.index_chunks(["Kampania w Google Ads ruszyła."], store)
    assert len(store) == 1


def test_a_surname_alone_in_another_case_is_masked_the_first_time_a_document_is_indexed():
    """PolGate indexed every document twice: "Wróblowi" and "Wróbla" went to the index in the
    clear until the store held the surname "Jan Wróbel" gave it, which only the first pass wrote."""
    store = InMemoryMappingStore()
    anonymizer = stable(store)
    chunks = [
        "Umowę podpisał Jan Wróbel.",
        "Wróblowi przekazano klucze, a Wróbla poproszono o podpis. Wróbel się zgodził.",
    ]
    masked = anonymizer.index_chunks(chunks, store)
    assert "Wróbl" not in masked.texts[1]
    assert "Wróbel" not in masked.texts[1]
    assert anonymizer.index_chunks(chunks, store).texts == masked.texts


@pytest.mark.parametrize("hidden", ["Wró­blowi", "Wróblowi"])
def test_a_surname_in_another_case_behind_a_soft_hyphen_is_masked_the_first_time(hidden):
    """The guards read past a soft hyphen or a combining accent, and so does the check."""
    store = InMemoryMappingStore()
    masked = stable(store).index_chunks(
        ["Umowę podpisał Jan Wróbel.", f"{hidden} przekazano klucze."], store
    )
    assert masked.texts[1].endswith(" przekazano klucze.")
    assert "blowi" not in masked.texts[1]


def test_a_document_with_nothing_left_in_the_clear_is_masked_once(monkeypatch):
    """The second masking runs only where the lookup finds a value the first one left out."""
    calls = []
    original = index_module._masked_chunks

    def counted(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(index_module, "_masked_chunks", counted)
    store = InMemoryMappingStore()
    stable(store).index_chunks(["Umowę podpisał Jan Wróbel, PESEL 50810112354."], store)
    assert len(calls) == 1


def test_a_document_of_many_people_is_checked_in_time_that_grows_with_its_length():
    """The check for a lone surname searched the whole document once per name it knew: 2,000
    passages of 2,000 people took 30 s where indexing them had taken 6 s. Four times the passages,
    and four times the people, must take about four times as long, as in the test above."""
    import time

    first = ["Jan", "Piotr", "Tomasz", "Marek", "Paweł", "Adam", "Michał", "Krzysztof"]
    parts = ["Bar", "Cel", "Dom", "Fil", "Gor", "Hal", "Jar", "Kal", "Lip", "Mar", "Nor", "Pol"]
    people = [
        f"{first[n % 8]} {parts[n // 12 % 12]}{parts[n % 12].lower()}{'ski' if n % 2 else 'cki'}"
        for n in range(800)
    ]

    def fastest(count: int) -> float:
        times = []
        for _ in range(2):
            store = InMemoryMappingStore()
            passages = [f"Protokół {n}: podpisał {people[n]}." for n in range(count)]
            began = time.perf_counter()
            stable(store).index_chunks(passages, store)
            times.append(time.perf_counter() - began)
        return min(times)

    assert fastest(800) < 8 * fastest(200)


@pytest.mark.parametrize(
    "question", ["Przekaż Koziołowi umowę.", "Umowa Kozieła.", "Nie ma Kozła.", "O Koziele."]
)
def test_a_stored_surname_is_masked_in_a_case_the_rules_cannot_read(question):
    """The store held "Kozieł" with "Adam Kozieł", and "Koziołowi" in a question went out in the
    clear: no rule reads a case of a surname it does not list, and this stem changes its vowel.
    It takes the surname's token, so the question finds the passages that name him alone."""
    store = InMemoryMappingStore()
    anonymizer = stable(store)
    anonymizer.index_chunks(["Umowę podpisał Adam Kozieł."], store)
    surname = Pseudonyms(KEY).token("Kozieł", "PERSON")
    masked = anonymizer.mask_query(question, store)
    assert [match[0] for match in TOKEN.finditer(masked.anonymized)] == [surname]
    assert Anonymizer.restore(masked.anonymized, masked.mapping) == question
    assert anonymizer.mask_query(question, store, lookup=False).anonymized == question


def test_a_document_names_a_stored_surname_in_its_cases_with_the_surname_s_token():
    """The rules cannot tell "Kozła" as Kozieł's from Kozioł's; the store can, holding one."""
    store = InMemoryMappingStore()
    anonymizer = stable(store)
    anonymizer.index_chunks(["Umowę podpisał Adam Kozieł."], store)
    surname = Pseudonyms(KEY).token("Kozieł", "PERSON")
    passages = ["Aneks wysłano Koziołowi.", "Na spotkaniu nie było Kozła."]
    masked = anonymizer.index_chunks(passages, store)
    assert masked.texts == [f"Aneks wysłano {surname}.", f"Na spotkaniu nie było {surname}."]
    restored = map(Anonymizer.restore, masked.texts, masked.mappings)
    assert list(restored) == passages
    assert len(store) == 2
    assert store.get([surname])[surname].value == "Kozieł"


def test_a_case_that_could_be_of_two_stored_surnames_keeps_a_token_of_its_own():
    """ "Koziołowi" is a case of "Kozieł" and of "Kozioł"; with both stored, it names neither."""
    store = InMemoryMappingStore()
    anonymizer = stable(store)
    anonymizer.index_chunks(["Umowę podpisali Adam Kozieł i Piotr Kozioł."], store)
    pseudonyms = Pseudonyms(KEY)
    masked = anonymizer.mask_query("Przekaż Koziołowi umowę.", store)
    assert [match[0] for match in TOKEN.finditer(masked.anonymized)] == [
        pseudonyms.token("Koziołowi", "PERSON")
    ]


def test_a_case_the_store_holds_as_written_keeps_its_token():
    """Passages indexed with the word's own token are still found by it."""
    store = InMemoryMappingStore()
    pseudonyms = Pseudonyms(KEY)
    anonymizer = stable(store)
    anonymizer.index_chunks(["Umowę podpisał Adam Kozieł."], store)
    own = pseudonyms.token("Koziołowi", "PERSON")
    store.add({own: StoredValue("Koziołowi", pseudonyms.fingerprint("Koziołowi", "PERSON"))})
    masked = anonymizer.mask_query("Przekaż Koziołowi umowę.", store)
    assert [match[0] for match in TOKEN.finditer(masked.anonymized)] == [own]


def test_a_case_keeps_the_token_the_conversation_gave_it():
    store = InMemoryMappingStore()
    anonymizer = stable(store)
    anonymizer.index_chunks(["Umowę podpisał Adam Kozieł."], store)
    first = anonymizer.mask_query("Przekaż Koziołowi umowę.", store, lookup=False)
    assert first.anonymized == "Przekaż Koziołowi umowę."
    held = {"<OSOBA_1>": "Koziołowi"}
    again = anonymizer.mask_query("Czy Koziołowi wysłano?", store, held)
    assert again.anonymized == "Czy <OSOBA_1> wysłano?"


def test_the_store_keeps_a_surname_and_not_its_cases():
    """The cases are found by declining what the store holds, so it keeps nothing more of anyone."""
    store = InMemoryMappingStore()
    stable(store).index_chunks(["Umowę podpisał Adam Kozieł."], store)
    surname = Pseudonyms(KEY).token("Kozieł", "PERSON")
    assert len(store) == 2
    assert store.get([surname])[surname].value == "Kozieł"


@pytest.mark.parametrize("question", ["Na łące stał kozioł.", "Kozioł stał na łące."])
def test_an_animal_spelled_like_a_stored_surname_is_not_masked(question):
    store = InMemoryMappingStore()
    anonymizer = stable(store)
    anonymizer.index_chunks(["Umowę podpisał Adam Kozieł."], store)
    assert anonymizer.mask_query(question, store).anonymized == question


def test_a_surname_alone_in_another_document_is_masked_through_the_store():
    anonymizer, store, surname = indexed()
    later = anonymizer.index_chunks(["Kowalczyk dzwonił w sprawie terminu."], store)
    assert later.texts == [f"{surname} dzwonił w sprawie terminu."]
    alone = anonymizer.index_chunks(["Kowalczyk dzwonił."], store, lookup=False)
    assert alone.texts == ["Kowalczyk dzwonił."]


@pytest.mark.parametrize(
    "question",
    [
        "co wiemy o kowalczyku",  # a lowercase word alone is never read as a name
        "Kowalczykowska pisała",  # another word that starts the same way
    ],
)
def test_the_store_is_not_asked_about_words_that_are_no_names_of_its_values(question):
    anonymizer, store, _ = indexed()
    assert anonymizer.mask_query(question, store).anonymized == question


def test_a_title_in_front_of_a_stored_name_stays_in_the_text():
    anonymizer, store, _ = indexed()
    surname = Pseudonyms(KEY).token("Kowalczyk", "PERSON")
    masked = anonymizer.index_chunks(["Pani Kowalczyk podpisała aneks."], store)
    assert masked.texts == [f"Pani {surname} podpisała aneks."]


def test_a_first_name_alone_is_not_looked_up():
    """Every Anna would share one token with the one Anna somebody wrote alone once."""
    store = InMemoryMappingStore()
    pseudonyms = Pseudonyms(KEY)
    store.add(
        {
            pseudonyms.token("Anna", "PERSON"): StoredValue(
                "Anna", pseudonyms.fingerprint("Anna", "PERSON")
            )
        }
    )
    plain = Anonymizer([RegexGuard()], pseudonyms=pseudonyms)
    assert plain.mask_query("Anna pisała wczoraj.", store).anonymized == "Anna pisała wczoraj."


def test_a_stored_value_is_masked_even_where_the_allowlist_would_release_it():
    """A client masked through known= stays masked in a question that names it alone."""
    from polanon import Allowlist

    store = InMemoryMappingStore()
    pseudonyms = Pseudonyms(KEY)
    token = pseudonyms.token("Orange", "ORG")
    store.add({token: StoredValue("Orange", pseudonyms.fingerprint("Orange", "ORG"))})
    anonymizer = Anonymizer(
        default_guards(with_ner=False), allowlist=Allowlist(["Orange"]), pseudonyms=pseudonyms
    )
    assert anonymizer.mask_query("Faktura dla Orange", store).anonymized == f"Faktura dla {token}"


def test_a_token_the_store_holds_for_another_value_is_no_hit():
    store = InMemoryMappingStore()
    pseudonyms = Pseudonyms(KEY)
    store.add({pseudonyms.token("Kowalczyk", "PERSON"): StoredValue("Nowak", "someone else")})
    plain = Anonymizer([RegexGuard()], pseudonyms=pseudonyms)
    assert plain.mask_query("Co podpisał Kowalczyk?", store, lookup=True).anonymized == (
        "Co podpisał Kowalczyk?"
    )


def test_a_run_of_words_broken_by_punctuation_is_not_looked_up_as_one_value():
    store = InMemoryMappingStore()
    pseudonyms = Pseudonyms(KEY)
    token = pseudonyms.token("Kot Nowak", "ORG")
    store.add({token: StoredValue("Kot Nowak", pseudonyms.fingerprint("Kot Nowak", "ORG"))})
    plain = Anonymizer([RegexGuard()], pseudonyms=pseudonyms)
    assert plain.mask_query("Firma Kot Nowak", store).anonymized == f"Firma {token}"
    assert plain.mask_query("Kot. Nowak", store).anonymized == "Kot. Nowak"


def test_a_long_document_in_many_passages_is_masked_in_linear_time():
    """Each passage masked against the mapping of all the others took 27 s for 800 of them.

    Four times the passages must take about four times as long, not sixteen. A limit in seconds
    failed under `pytest --cov` on a slower machine, which runs both sizes slower alike.
    """
    import time

    passages = [
        f"Pismo nr {n}: Jan Kowalski{n} i Anna Nowak{n}, tel. 600 100 {n % 1000:03d}."
        for n in range(800)
    ]

    def fastest(count: int) -> float:
        times = []
        for _ in range(2):
            began = time.perf_counter()
            stable().mask_chunks(passages[:count])
            times.append(time.perf_counter() - began)
        return min(times)

    assert fastest(800) < 8 * fastest(200)
    masked = stable().mask_chunks(passages)
    assert len(masked.texts) == 800
    assert all("600 100" not in text for text in masked.texts)
    for text, mapping, original in zip(masked.texts, masked.mappings, passages, strict=True):
        assert Anonymizer.restore(text, mapping) == original


def test_passages_are_cut_apart_where_they_were_joined():
    passages = ["", "Jan Kowalski", "", "PESEL 50810112354", "Zwykły tekst."]
    masked = stable().mask_chunks(passages)
    assert masked.texts[0] == ""
    assert masked.texts[2] == ""
    assert masked.texts[4] == "Zwykły tekst."
    for text, mapping, original in zip(masked.texts, masked.mappings, passages, strict=True):
        assert Anonymizer.restore(text, mapping) == original


class RacingStore(InMemoryMappingStore):
    """Another process stores the first token asked about between this one's get and add."""

    def __init__(self):
        super().__init__()
        self.raced = False

    def add(self, entries):
        if not self.raced:
            self.raced = True
            token = sorted(entries)[0]
            super().add({token: StoredValue("someone else", "another process")})
        return super().add(entries)


def test_a_token_another_process_stored_meanwhile_is_settled_on_the_next_pass():
    store = RacingStore()
    masked = stable(store).index_chunks(["PESEL 50810112354, NIP 526-000-00-05."], store)
    assert store.collisions
    for token in tokens_in(*masked.texts):
        assert store.get([token])[token].value != "someone else"


class ReadsInsideTokens(Guard):
    """A language model that takes the label of a token for a place, as spaCy did."""

    name = "reads_inside"

    def detect(self, text, enabled):
        return [
            Span(m.start(), m.end(), "LOCATION", 0.85, self.name)
            for m in re.finditer(r"OSOBA_\d+", text)
        ]


def test_masked_text_indexed_again_keeps_its_tokens():
    """Re-indexing passages taken from the document store turned "<OSOBA_1...>" into a place."""
    store = InMemoryMappingStore()
    pseudonyms = Pseudonyms(KEY, collisions=store.collisions)
    anonymizer = Anonymizer(
        [*default_guards(with_ner=False), ReadsInsideTokens()], pseudonyms=pseudonyms
    )
    first = anonymizer.index_chunks(["Umowę podpisał Jan Kowalski."], store)
    size = len(store)
    again = anonymizer.index_chunks(first.texts, store)
    assert again.texts == first.texts
    assert len(store) == size
    asked = anonymizer.mask_query(f"Co znaczy: {first.texts[0]}", store)
    assert first.texts[0] in asked.anonymized
    assert Pseudonyms(KEY).token("Jan Kowalski", "PERSON") in asked.mapping


class Leaky(InMemoryMappingStore):
    """A store whose driver quotes the values it was given, as SQL drivers do."""

    def get(self, tokens):
        raise RuntimeError("insert failed [parameters: ('Jan Kowalski', '50810112354')]")


def test_a_failing_store_is_named_without_the_values_its_error_quotes():
    with pytest.raises(MaskingUnavailableError) as raised:
        stable().index_chunks(["Umowę podpisał Jan Kowalski, PESEL 50810112354."], Leaky())
    assert "Kowalski" not in str(raised.value)
    assert "50810112354" not in str(raised.value)
    assert "RuntimeError" in str(raised.value)
    # Not the cause, which logger.exception prints; a debugger still finds it.
    assert raised.value.__cause__ is None
    assert isinstance(raised.value.__context__, RuntimeError)
    with pytest.raises(MaskingUnavailableError):
        stored_mapping(Leaky(), "<OSOBA_123456789012>")


class Unwritable(InMemoryMappingStore):
    def add(self, entries):
        raise OSError("disk full")


def test_a_store_that_cannot_write_refuses_the_document():
    with pytest.raises(MaskingUnavailableError, match="OSError"):
        stable().index_chunks(["Umowę podpisał Jan Kowalski."], Unwritable())


def _indexed_kozieł():
    store = InMemoryMappingStore()
    anonymizer = stable(store)
    anonymizer.index_chunks(["Aneks podpisał Adam Kozieł; Kozieł zapłaci 5000 zł kary."], store)
    return anonymizer, store, Pseudonyms(KEY).token("Kozieł", "PERSON")


def test_a_case_of_a_person_the_conversation_names_keeps_a_token_of_its_own():
    """After "Jan Kozioł", "Koziołowi" took the token of the stored Kozieł, Adam: a search for
    one found the other, and the store restored "Czy Kozieł przysługuje zwrot?"."""
    anonymizer, store, kozieł = _indexed_kozieł()
    first = anonymizer.mask_query("Mój klient Jan Kozioł pyta o umowę.", store)
    second = anonymizer.mask_query("Czy Koziołowi przysługuje zwrot?", store, first.mapping)
    assert "Koz" not in second.anonymized
    assert kozieł not in second.anonymized


def test_a_case_of_a_person_the_document_names_keeps_a_token_of_its_own():
    anonymizer, store, kozieł = _indexed_kozieł()
    masked = anonymizer.index_chunks(
        ["Pełnomocnik Jan Kozioł prosi przekazać Koziołowi aneks."], store
    )
    assert "Koz" not in masked.texts[0]
    assert kozieł not in masked.texts[0]


def test_a_case_next_to_the_stored_person_s_own_name_takes_the_stored_token():
    anonymizer, store, kozieł = _indexed_kozieł()
    masked = anonymizer.mask_query("Adam Kozieł pyta, czy przekazać Koziołowi aneks.", store)
    assert kozieł in masked.anonymized


@pytest.mark.parametrize("question", ["Kozła widziałem na łące.", "Byliśmy w Sokołów Podlaski."])
def test_a_word_that_opens_a_sentence_or_a_place_s_name_is_not_looked_up_as_a_case(question):
    """ "Kozła" opening a sentence is a goat as often as Kozieł's genitive."""
    store = InMemoryMappingStore()
    anonymizer = stable(store)
    anonymizer.index_chunks(["Umowę podpisali Adam Kozieł i Jan Sokół."], store)
    assert anonymizer.mask_query(question, store).anonymized == question


# --- passages a splitter cut by counting characters ---


NUMBERS = ["50810112354", "55831212340", "44051401359"]


def _contract(lines=24):
    people = [("Jan Kowalski", "jan.kowalski@example.pl"), ("Anna Wichrowska", "a.wich@example.pl")]
    return "\n".join(
        f"Umowę nr {n} podpisał(a) {people[n % 2][0]}, PESEL {NUMBERS[n % 3]}, e-mail "
        f"{people[n % 2][1]}, a strony ustaliły termin zapłaty na trzydzieści dni."
        for n in range(lines)
    )


def _pieces_left(texts):
    """Every piece of a value, four characters or longer, that still stands in a passage."""
    values = [*NUMBERS, "Kowalski", "Wichrowska", "jan.kowalski@example", "a.wich@example"]
    left = []
    for text in texts:
        plain = CASED.sub(" ", text)
        for value in values:
            pieces = {value[:n] for n in range(4, len(value) + 1)}
            pieces |= {value[-n:] for n in range(4, len(value) + 1)}
            left += [piece for piece in pieces if re.search(rf"\b{re.escape(piece)}\b", plain)]
    return left


@pytest.mark.parametrize("length", [90, 200, 333, 500])
@pytest.mark.parametrize("overlap", [40, 20, 5, 0])
def test_no_piece_of_a_value_a_splitter_cut_reaches_the_index(length, overlap):
    text = _contract()
    chunks = [text[at : at + length] for at in range(0, len(text), length - overlap)]
    masked = stable().index_chunks(chunks, InMemoryMappingStore())
    assert _pieces_left(masked.texts) == []
    for piece, mapping, original in zip(masked.texts, masked.mappings, chunks, strict=True):
        restored = Anonymizer.restore(piece, mapping)
        # A value the edge cut may come back whole, where the passage writes it whole as well.
        assert original.strip() in restored or original[12:-24] in restored


def test_a_piece_of_a_value_gets_the_token_of_the_value():
    text = _contract(2)
    at = text.index(NUMBERS[0]) + 6
    chunks = [text[:at], text[at - 30 :]]
    masked = stable().index_chunks(chunks, InMemoryMappingStore())
    token = Pseudonyms(KEY).token(NUMBERS[0], "PESEL")
    assert masked.texts[0].endswith(f"PESEL {token}")
    assert masked.mappings[0][token] == NUMBERS[0][:6]
    assert masked.mappings[1][token] == NUMBERS[0]


def test_only_passages_a_value_was_cut_between_are_read_as_one():
    ends = f"Klient na liście, numer sprawy 1234567, PESEL {NUMBERS[0]}"
    cut = [ends[:-5], f"{ends[-5:]}, reszta umowy bez danych, strona dalsza i ostatnia"[:48]]
    cut = [cut[0], cut[1][: len(cut[0])].ljust(len(cut[0]), "."), "Koniec."]
    masked = stable().index_chunks(cut, InMemoryMappingStore())
    assert _pieces_left(masked.texts) == []
    for passages in (
        ["Umowę podpisała Anna Nowak", "umowa.txt"],
        ["PESEL 50810112354", "1985"],
        ["Klient: Jan Kowalski", "Kowalski dzwonił."],
        NUMBERS,
        [
            f"Numer sprawy {n:03d}, klient na liście, PESEL {number}"
            for n, number in enumerate(NUMBERS)
        ],
    ):
        masked = stable().index_chunks(passages, InMemoryMappingStore())
        for text, mapping, original in zip(masked.texts, masked.mappings, passages, strict=True):
            assert Anonymizer.restore(text, mapping) == original
        assert not any(number in text for number in NUMBERS for text in masked.texts)
    assert masked.texts[0].startswith("Numer sprawy 000, klient na liście, PESEL <PESEL_")


ROWS = [
    ["klient nr 100; Jan Kowalski", "klient nr 101; Ewa Kamińska", "klient nr 102; Iga Majewska"],
    [
        "Jan Kowalski - wspólnik spółki",
        "Ewa Kamińska - wspólnik spółki",
        "Iga Majewska - wspólnik spółki",
    ],
    ["Umowę podpisał Jan Kowalski", "Ewa Kamińska odebrała towar", "Iga Majewska zgłosiła szkodę"],
]


@pytest.mark.parametrize("rows", ROWS)
def test_rows_of_one_length_are_not_read_as_one_text(rows):
    """Joined, a name that ended a row and the word that began the next were one name.

    "Jan Kowalskiklient" went to the mapping and under the stable token, the next row began
    with the token, and a name in the row after it could stay in clear.
    """
    names = [" ".join(re.findall(r"[A-ZŁ]\w+", row)[-2:]) for row in rows]
    store = InMemoryMappingStore()
    masked = stable(store).index_chunks(rows, store)
    tokens = [Pseudonyms(KEY).token(name, "PERSON") for name in names]
    for row, text, mapping, name, token in zip(
        rows, masked.texts, masked.mappings, names, tokens, strict=True
    ):
        assert text == row.replace(name, token)
        assert mapping == {token: name}
    assert all(original in " ".join(names) for original in originals(store))
    plain = Anonymizer(default_guards(with_ner=False)).mask_chunks(rows)
    assert sorted(plain.mapping.values()) == sorted(names)


def test_a_name_a_splitter_cut_is_put_together_where_the_document_has_it_whole():
    """What tells a cut name from two words of two rows: the name stands whole elsewhere."""
    rules = Anonymizer(default_guards(with_ner=False))
    twice = "Wniosek składa Jan Kowalski. Potem Jan Kowalski podpisał umowę przy świadkach."
    chunks = [twice[start : start + 24] for start in range(0, len(twice), 24)]
    assert chunks[:2] == ["Wniosek składa Jan Kowal", "ski. Potem Jan Kowalski "]
    masked = rules.mask_chunks(chunks)
    assert masked.texts[:2] == ["Wniosek składa <OSOBA_1>", "<OSOBA_1>. Potem <OSOBA_1> "]
    assert masked.mapping == {"<OSOBA_1>": "Jan Kowalski"}
    # Named once, the pieces stay apart, as they did before 0.6.0: nothing tells them from rows.
    once = "Wniosek składa Jan Kowalski. Potem jego wspólnik podpisał umowę przy świadkach."
    apart = rules.mask_chunks([once[start : start + 24] for start in range(0, len(once), 24)])
    assert apart.texts[:2] == ["Wniosek składa <OSOBA_1>", "ski. Potem jego wspólnik"]
    assert apart.mapping == {"<OSOBA_1>": "Jan Kowal"}


@pytest.mark.parametrize(
    ("before", "after", "shared"),
    [("abcab", "abd", 2), ("aaaa", "aaaab", 4), ("xyz", "abc", 0), ("", "a", 0), ("ab", "ab", 2)],
)
def test_the_overlap_of_two_passages_is_the_longest_they_share(before, after, shared):
    assert index_module._overlap(before, after) == shared
