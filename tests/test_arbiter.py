"""The arbiter between pl_core_news_md and FastPDN, and the rules that keep it from doing worse.

The spaCy model reads for real, so the tests that run a guard are marked slow; FastPDN is stood in
for by an object that returns the entities each test needs, so neither onnxruntime nor the model
is needed. That the guard masks what the experiment it was fitted in masked was checked on 1,900
of the benchmarks' texts, with the real FastPDN, with no difference.
"""

from types import SimpleNamespace

import pytest

import polanon
from polanon import (
    Anonymizer,
    NerModelUnavailableError,
    Pseudonyms,
    arbiter_available,
    default_guards,
    ner_available,
)
from polanon._detection import detect
from polanon._view import detection_view
from polanon.guards import _arbiter_weights as fitted
from polanon.guards._fastpdn import Entity
from polanon.guards.arbiter import (
    ArbiterGuard,
    _Index,
    _Reading,
    describe,
    fastpdn_type,
    polish_runs,
)
from polanon.guards.ner import NerGuard
from polanon.policy import ENTITY_TYPES
from polanon.types import ADDED_SOURCE, Span

ALL = set(ENTITY_TYPES)


@pytest.fixture(autouse=True)
def _model_for_the_slow_ones(request):
    if request.node.get_closest_marker("slow") and not ner_available():
        pytest.skip("pl_core_news_md is not installed")


class FastPDN:
    """Stands in for FastPDN: entities as (word, category, score), found wherever they stand."""

    def __init__(self, *found):
        self.found = found
        self.read = []

    def entities(self, text):
        self.read.append(text)
        hits = []
        for word, group, score in self.found:
            at = text.find(word)
            if at >= 0:
                hits.append(Entity(at, at + len(word), group, score))
        return hits


def masked(guard, text):
    rules = default_guards(with_ner=False)
    spans = detect(text, detection_view(text), ALL, [*rules, guard])
    own = {guard.name, ADDED_SOURCE}
    return sorted((text[s.start : s.end], s.entity_type) for s in spans if s.source in own)


def test_fastpdn_s_categories_become_polanon_s_types():
    assert fastpdn_type("nam_liv_person") == "PERSON"
    assert fastpdn_type("nam_loc_gpe_city") == "LOCATION"
    assert fastpdn_type("nam_fac_road") == "LOCATION"
    assert fastpdn_type("nam_org_company") == "ORG"
    assert fastpdn_type("nam_org_nation") is None
    assert fastpdn_type("nam_pro_software") is None


def test_fastpdn_reads_only_the_runs_of_polish_lines():
    text = (
        "The chat app renders a subset of Markdown.\nPisała do mnie wczoraj, że przyjedzie.\n---\n"
    )
    runs = polish_runs(text)
    assert [text[a:b] for a, b in runs] == ["Pisała do mnie wczoraj, że przyjedzie.\n"]


def test_the_settings_it_was_not_fitted_for_are_refused():
    with pytest.raises(ValueError, match="with_ner=True"):
        default_guards(arbiter=True, with_ner=False)
    with pytest.raises(ValueError, match="normal mode"):
        default_guards(arbiter=True, mode="paranoid")
    with pytest.raises(ValueError, match="ML filter"):
        default_guards(arbiter=True, ml_filter=False)
    with pytest.raises(ValueError, match="pl_core_news_md"):
        default_guards(arbiter=True, spacy_model="pl_core_news_lg")


def test_without_its_packages_or_the_export_it_says_what_to_run(tmp_path, monkeypatch):
    installed = {"spacy", "pl_core_news_md"}
    monkeypatch.setattr(
        "importlib.util.find_spec", lambda name: object() if name in installed else None
    )
    with pytest.raises(NerModelUnavailableError, match=r"onnxruntime.*python -m polanon\.fastpdn"):
        default_guards(arbiter=True, fastpdn_dir=tmp_path)
    installed |= {"onnxruntime", "tokenizers"}
    with pytest.raises(NerModelUnavailableError, match=r"missing model\.onnx"):
        default_guards(arbiter=True, fastpdn_dir=tmp_path)
    assert not arbiter_available(tmp_path)
    for name in ("model.onnx", "tokenizer.json", "config.json"):
        (tmp_path / name).write_bytes(b"")
    assert arbiter_available(tmp_path)
    guards = default_guards(arbiter=True, fastpdn_dir=tmp_path)
    assert isinstance(guards[-1], ArbiterGuard)
    assert guards[-1].fastpdn_dir == tmp_path
    assert not any(isinstance(guard, NerGuard) for guard in guards)


def test_the_arbiter_needs_no_model_until_it_reads():
    guard = ArbiterGuard(fastpdn=FastPDN())
    assert guard.detect("", ALL) == []
    assert guard._review("tekst", [], []) == []
    assert polanon.default_guards is default_guards


@pytest.mark.slow
def test_a_person_the_spacy_guard_masks_stays_masked_whatever_the_arbiter_thinks(monkeypatch):
    monkeypatch.setitem(fitted.THRESHOLDS, "PERSON", 1.01)  # the arbiter would drop every person
    text = "Wczoraj pisała do mnie Renata Kubiak w sprawie umowy najmu."
    guard = ArbiterGuard(fastpdn=FastPDN())
    assert ("Renata Kubiak", "PERSON") in masked(guard, text)


def both(fastpdn, **options):
    """The spaCy guard's anonymizer and the arbiter's, with the same rules."""
    rules = default_guards(with_ner=False)
    arbiter = Anonymizer(guards=[*rules, ArbiterGuard(fastpdn=fastpdn)], **options)
    return Anonymizer(guards=[*rules, NerGuard()], **options), arbiter


@pytest.mark.slow
@pytest.mark.parametrize("category", ["nam_liv_person", "nam_loc_gpe_city"])
def test_a_longer_span_of_fastpdn_s_never_hides_the_name_the_spacy_guard_masks(
    monkeypatch, category
):
    """FastPDN's "Wojnar razem" took in md's "Wojnar", and the longer value was all polanon knew:
    the name on an English line, and in the conversation's next message, went out in the clear."""
    monkeypatch.setitem(fitted.THRESHOLDS, "PERSON", 0.0)
    monkeypatch.setitem(fitted.THRESHOLDS, "LOCATION", 0.0)
    text = (
        "Umowę podpisał wczoraj Wojnar razem z działem kadr.\n"
        "Return the keys Wojnar and value as JSON with the tool."
    )
    later = "key: Wojnar ;"
    for anonymizer in both(FastPDN(("Wojnar razem", category, 0.99))):
        result = anonymizer.anonymize_sync(text, {})
        assert "Wojnar" not in result.anonymized
        assert Anonymizer.restore(result.anonymized, result.mapping) == text
        first = text.splitlines()[0]
        known = anonymizer.anonymize_sync(first, {}).mapping
        silent = Anonymizer(guards=[])
        assert "Wojnar" not in silent.anonymize_sync(later, known).anonymized


@pytest.mark.slow
def test_a_person_fastpdn_reads_as_a_place_stays_the_person_the_spacy_guard_masks(monkeypatch):
    """Masked as a place, its parts and forms were not known; with only people enabled, not at
    all."""
    monkeypatch.setitem(fitted.THRESHOLDS, "LOCATION", 0.0)
    text = "Umowę podpisał wczoraj Wojnar razem z działem kadr."
    found = FastPDN(("Wojnar", "nam_loc_gpe_city", 0.99))
    for enabled in (None, {"PERSON"}):
        spacy, arbiter = both(found, enabled=enabled)
        expected = spacy.anonymize_sync(text, {})
        assert expected.mapping == {"<OSOBA_1>": "Wojnar"}
        assert arbiter.anonymize_sync(text, {}).mapping == expected.mapping
    # Asked for places alone, the spaCy guard masks nothing here, and the place is FastPDN's to add.
    spacy, arbiter = both(found, enabled={"LOCATION"})
    assert spacy.anonymize_sync(text, {}).mapping == {}
    assert arbiter.anonymize_sync(text, {}).mapping == {"<MIEJSCE_1>": "Wojnar"}


@pytest.mark.slow
@pytest.mark.parametrize("numbered", [True, False])
def test_a_title_the_arbiter_adds_never_takes_the_place_of_the_name(monkeypatch, numbered):
    """Stable tokens keep one spelling of a person: FastPDN's "Pani Lindqvist" in one message
    took the place of the "Lindqvist" the spaCy guard masks in the next, and named once more,
    "Lindqvist" went out in the clear."""
    monkeypatch.setitem(fitted.THRESHOLDS, "PERSON", 0.0)
    options = {} if numbered else {"pseudonyms": Pseudonyms(bytes(range(32)))}
    messages = [
        "Wczoraj w sprawie umowy dzwoniła Pani Lindqvist z działu kadr.",
        "Odpisała nam wczoraj Lindqvist w sprawie umowy.",
    ]
    found = FastPDN(("Pani Lindqvist", "nam_liv_person", 0.99))
    silent = Anonymizer(guards=[], **options)
    for anonymizer in both(found, **options):
        mapping: dict[str, str] = {}
        for text in messages:
            mapping = anonymizer.anonymize_sync(text, mapping).mapping
        assert "Lindqvist" not in silent.anonymize_sync("key: Lindqvist ;", mapping).anonymized


@pytest.mark.slow
def test_only_what_the_spacy_guard_would_not_mask_is_marked_as_added(monkeypatch):
    monkeypatch.setitem(fitted.THRESHOLDS, "PERSON", 0.0)
    text = "Wczoraj pisała do mnie Renata Kubiak, a zgłoszenie przyjął pomidorek z działu obsługi."
    guard = ArbiterGuard(fastpdn=FastPDN(("pomidorek", "nam_liv_person", 0.99)))
    for _ in range(2):  # decided, and remembered
        spans = detect(text, None, ALL, [guard])
        sources = {text[s.start : s.end]: s.source for s in spans}
        assert sources == {"Renata Kubiak": guard.name, "pomidorek": ADDED_SOURCE}


@pytest.mark.slow
def test_a_person_only_fastpdn_finds_on_a_polish_line_is_the_arbiter_s_to_add(monkeypatch):
    text = "Zgłoszenie przyjął wczoraj pomidorek z działu obsługi klienta."
    found = FastPDN(("pomidorek", "nam_liv_person", 0.999))
    monkeypatch.setitem(fitted.THRESHOLDS, "PERSON", 0.0)
    assert ("pomidorek", "PERSON") in masked(ArbiterGuard(fastpdn=found), text)
    monkeypatch.setitem(fitted.THRESHOLDS, "PERSON", 1.01)
    assert ("pomidorek", "PERSON") not in masked(ArbiterGuard(fastpdn=found), text)


@pytest.mark.slow
def test_an_organisation_only_fastpdn_finds_is_never_a_candidate():
    """FastPDN's reading holds it, so nothing but the rule keeps it from the arbiter. The text
    here named it in small letters once, and a filter before the rule had dropped it."""
    text = "Codziennie rano słucham muzyki, a Kwadracik gra do południa."
    guard = ArbiterGuard(fastpdn=FastPDN(("Kwadracik", "nam_org_company", 0.99)))
    spans = guard.detect(text, ALL)
    (reading,) = guard._read.values()
    if reading.md_kept:
        # The model made for spaCy 3.7 reads the name as a company too, and then it is masked.
        pytest.skip("this spaCy model finds the organisation itself, so FastPDN is not alone")
    assert spans == []
    assert [text[s.start : s.end] for s in reading.fp_kept] == ["Kwadracik"]


@pytest.mark.slow
def test_the_label_of_a_number_a_rule_found_is_no_candidate(monkeypatch):
    """Both models read "KW nr AB1C/00012345/4" as one name. The rule for land registers takes
    the number, and what is left of the candidate, "KW nr", is the number's label: it went out
    as a company with the spaCy guard, and as a place when FastPDN's reading was added."""
    monkeypatch.setitem(fitted.THRESHOLDS, "LOCATION", 0.0)
    text = "Nieruchomość, KW nr AB1C/00012345/4, jest obciążona hipoteką."
    found = FastPDN(("KW nr AB1C/00012345/4", "nam_loc_gpe_city", 0.99))
    assert masked(ArbiterGuard(fastpdn=found), text) == []
    for anonymizer in both(found):
        result = anonymizer.anonymize_sync(text, {})
        assert result.anonymized == "Nieruchomość, KW nr <KW_1>, jest obciążona hipoteką."
        assert result.mapping == {"<KW_1>": "AB1C/00012345/4"}


@pytest.mark.slow
def test_lines_fastpdn_does_not_read_are_decided_as_the_spacy_guard_decides():
    text = (
        "Use the tool to read the calendar of Anna Lindqvist and reply to Henrik.\n"
        "Return the result as JSON with the keys name, city and date."
    )
    stand_in = FastPDN(("Anna Lindqvist", "nam_liv_person", 0.99))
    arbiter = ArbiterGuard(fastpdn=stand_in)
    rules = default_guards(with_ner=False)
    spacy = [s for s in detect(text, None, ALL, [*rules, NerGuard()]) if s.source == "spacy_ner"]
    assert masked(arbiter, text) == sorted((text[s.start : s.end], s.entity_type) for s in spacy)
    assert stand_in.read == []


@pytest.mark.slow
def test_what_fastpdn_s_pieces_carry_at_an_edge_is_trimmed(monkeypatch):
    monkeypatch.setitem(fitted.THRESHOLDS, "LOCATION", 0.0)
    text = "Paczkę odbierzemy jutro w Gdyni.\nDo zobaczenia."
    guard = ArbiterGuard(fastpdn=FastPDN(("Gdyni.\nDo", "nam_loc_gpe_city", 0.99)))
    found = masked(guard, text)
    assert ("Gdyni", "LOCATION") in found
    assert all(not value.endswith(".") and value != "Do" for value, _ in found)


@pytest.mark.slow
def test_a_name_after_a_token_s_colon_is_masked_without_the_token_s_bracket(monkeypatch):
    monkeypatch.setitem(fitted.THRESHOLDS, "PERSON", 0.0)
    text = "Umowę podpisał <OSOBA_1:Kowalski> w imieniu zarządu."
    found = masked(ArbiterGuard(fastpdn=FastPDN(("Kowalski>", "nam_liv_person", 0.99))), text)
    assert ("Kowalski", "PERSON") in found
    assert all(">" not in value for value, _ in found)


@pytest.mark.slow
def test_a_text_read_before_is_neither_read_nor_decided_again_and_never_remembered_as_written(
    monkeypatch,
):
    text = "Wczoraj pisała do mnie Renata Kubiak z Gdyni w sprawie umowy."
    stand_in = FastPDN(
        ("Renata Kubiak", "nam_liv_person", 0.99), ("Gdyni", "nam_loc_gpe_city", 0.99)
    )
    guard = ArbiterGuard(fastpdn=stand_in)
    decided = []
    original = guard._decide
    monkeypatch.setattr(guard, "_decide", lambda *args: decided.append(1) or original(*args))
    first = masked(guard, text)
    assert masked(guard, text) == first
    assert len(stand_in.read) == 1
    assert len(decided) == 1
    remembered = repr([vars(reading) for reading in guard._read.values()]) + repr(guard._decided)
    assert "Kubiak" not in remembered
    assert "Gdyni" not in remembered
    forgetful = ArbiterGuard(fastpdn=stand_in, cache_texts=0)
    masked(forgetful, text)
    masked(forgetful, text)
    assert len(stand_in.read) == 3


# --- R61: what coverage and mutants showed no test held ---


def test_consecutive_polish_lines_are_one_run_and_another_line_ends_it():
    polish = "Pisała do mnie wczoraj, że przyjedzie.\n"
    text = polish * 2 + "The chat app renders a subset of Markdown.\n" + polish
    assert [text[a:b] for a, b in polish_runs(text)] == [polish * 2, polish]


def test_ranges_over_a_span_are_found_past_shorter_ones_that_end_before_it():
    """A long range starts first and reaches over the span; the short ones after it do not."""
    index = _Index([(12, 14, "za"), (0, 20, "długi"), (2, 4, "krótki"), (5, 6, "krótszy")])
    assert [name for _, _, name in index.over(10, 12)] == ["długi"]
    assert [name for _, _, name in index.over(3, 13)] == ["długi", "krótki", "krótszy", "za"]
    assert index.over(20, 30) == []
    assert index.any(10, 12)
    assert not index.any(20, 30)
    # Ranges that only touch are not over each other.
    short = _Index([(2, 4, "krótki")])
    assert not short.any(4, 6)
    assert not short.any(0, 2)


@pytest.mark.slow
def test_the_name_of_a_piece_of_software_is_no_company(monkeypatch):
    monkeypatch.setitem(fitted.THRESHOLDS, "LOCATION", 0.0)
    text = "Notatkę zapisałam wczoraj w formacie Markdown, a potem wysłałam ją do działu."
    found = FastPDN(("Markdown", "nam_loc_gpe_city", 0.99))
    guard = ArbiterGuard(fastpdn=found)
    guard.detect(text, ALL)
    (reading,) = guard._read.values()
    assert [text[s.start : s.end] for s in reading.fp_raw] == ["Markdown"]
    assert reading.fp_kept == []


@pytest.mark.slow
def test_an_entity_of_nothing_but_marks_is_dropped_and_a_blank_text_is_not_read(monkeypatch):
    monkeypatch.setitem(fitted.THRESHOLDS, "PERSON", 0.0)
    text = "Pisała do mnie wczoraj ( ... ), że przyjedzie jutro rano."
    found = FastPDN(("( ... )", "nam_liv_person", 0.99))
    guard = ArbiterGuard(fastpdn=found)
    assert masked(guard, text) == []
    assert guard.detect(" \n ", ALL) == []
    assert found.read == [text]


@pytest.mark.slow
def test_a_span_the_arbiter_never_proposed_stays_masked():
    """More masked rather than something let through: the span is not one it can judge."""
    text = "Pisała do mnie wczoraj, że przyjedzie jutro rano."
    guard = ArbiterGuard(fastpdn=FastPDN())
    stranger = Span(0, 6, "PERSON", 0.8, guard.name)
    assert guard._review(text, [stranger], []) == [stranger]


@pytest.mark.slow
def test_no_more_decisions_are_remembered_than_texts():
    guard = ArbiterGuard(fastpdn=FastPDN(("Renata Kubiak", "nam_liv_person", 0.99)), cache_texts=2)
    for day in ("wczoraj", "dzisiaj", "rano", "wieczorem"):
        text = f"Pisała do mnie {day} Renata Kubiak w sprawie umowy."
        assert ("Renata Kubiak", "PERSON") in masked(guard, text)
    assert len(guard._decided) == 2


# --- R69: what coverage showed no test held ---


@pytest.mark.slow
def test_no_more_readings_are_kept_than_texts_to_review(monkeypatch):
    monkeypatch.setattr("polanon.guards.ner._WORDS_KEPT", 2)
    guard = ArbiterGuard(fastpdn=FastPDN(), cache_texts=0)
    for day in ("wczoraj", "dzisiaj", "rano"):
        guard.detect(f"Pisała do mnie {day} w sprawie umowy.", ALL)
    assert len(guard._read) == 2


@pytest.mark.slow
def test_a_part_of_a_long_text_that_is_blank_is_not_read(monkeypatch):
    monkeypatch.setattr(
        "polanon.guards.ner._chunks", lambda text, size: [(0, "  \n"), (3, text[3:])]
    )
    found = FastPDN()
    text = "  \nPisała do mnie wczoraj, że przyjedzie jutro rano."
    ArbiterGuard(fastpdn=found).detect(text, ALL)
    assert found.read == [text[3:]]


def _signs(md, fp, scores):
    """The signs of a person at 0-12 that both models found, with these bounds and scores."""
    reading = _Reading()
    reading.md_kept = [Span(*bounds, "PERSON", 0.8, "md") for bounds in md]
    reading.fp_kept = [Span(*bounds, "PERSON", 0.8, "fp") for bounds in fp]
    reading.details = [(0, 12, "nam_liv_person", score) for score in scores]
    reading.index()
    text = SimpleNamespace(reading=reading, features=lambda span: {})
    both = {"type": "PERSON", "md": "PERSON", "fp": "PERSON"}
    return set(describe(Span(0, 12, "PERSON", 0.8, "arbiter"), both, text)[0]) - {"src_both"}


def test_the_arbiter_is_told_how_sure_fastpdn_was_and_where_a_model_read_other_bounds():
    """The regression weighs these signs, so a wrong one changes what is masked."""
    same, longer = [(0, 12)], [(0, 20)]
    assert _signs(same, same, []) == {"fp_silent"}
    assert _signs(same, same, [0.5]) == {"fp_score_low"}
    assert _signs(same, same, [0.5, 0.7]) == {"fp_score_70"}
    assert _signs(same, same, [0.9]) == {"fp_score_90"}
    assert _signs(same, same, [0.99]) == {"fp_score_99"}
    assert _signs(longer, same, [0.99]) == {"fp_score_99", "md_other_bounds"}
    assert _signs(same, longer, [0.99]) == {"fp_score_99", "fp_other_bounds"}
