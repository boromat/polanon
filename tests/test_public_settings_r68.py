"""R68: one setting has one name wherever it is taken, and does the same there.

The Haystack maskers take what an ``Anonymizer`` and ``default_guards`` take, the memory of the
language model's guard is a setting of ``default_guards``, and masked chunks restore and are
reported as one masked text is. Calls written for 0.5.2, and pipelines it saved, work as they did.
"""

import inspect
from pathlib import Path

import pytest

import polanon
from polanon import (
    WELL_KNOWN_NAMES,
    Allowlist,
    Anonymizer,
    Guard,
    InMemoryMappingStore,
    NerModelUnavailableError,
    Pseudonyms,
    default_guards,
    restore,
)
from polanon.guards import ner
from polanon.guards.arbiter import ArbiterGuard
from polanon.guards.ner import NerGuard
from polanon.keyfile import save_mapping
from polanon.report import replacement_report

TEXT = "Jan Kowalski, PESEL 50810112354"
VALUE = "Wichrowski"
RULES = Anonymizer(default_guards(with_ner=False))


# ---------- the memory of the language model's guard ----------


def test_default_guards_sets_how_many_texts_are_remembered(monkeypatch, tmp_path):
    """To turn it off, the list of guards had to be written out by hand, without the checks."""
    monkeypatch.setattr(polanon, "_require_spacy", lambda model: None)
    monkeypatch.setattr(polanon, "_require_arbiter", lambda directory: None)
    for options, kind in (({}, NerGuard), ({"arbiter": True}, ArbiterGuard)):
        assert type(default_guards(**options)[-1]) is kind
        assert default_guards(**options)[-1].cache_texts == ner.CACHE_TEXTS
        assert default_guards(cache_texts=0, **options)[-1].cache_texts == 0


def test_the_memory_is_the_same_by_default_wherever_it_is_set():
    for taker in (default_guards, NerGuard, ArbiterGuard):
        assert inspect.signature(taker).parameters["cache_texts"].default == ner.CACHE_TEXTS


@pytest.mark.parametrize("wrong", [None, "0", [0]])
def test_a_memory_that_is_no_number_is_refused_where_it_is_given(wrong):
    """The guard failed on the first text, comparing it with a number."""
    for taker in (
        lambda one: default_guards(with_ner=False, cache_texts=one),
        lambda one: NerGuard(cache_texts=one),
        lambda one: ArbiterGuard(cache_texts=one),
    ):
        with pytest.raises(TypeError, match="cache_texts is how many texts to remember"):
            taker(wrong)


def test_every_number_the_release_took_is_taken():
    for number in (0, -1, 2.5, False, float("inf")):
        assert NerGuard(cache_texts=number).cache_texts == number
        assert ArbiterGuard(cache_texts=number).cache_texts == number


def test_a_guard_of_a_model_names_a_wrong_argument_when_it_is_built():
    for wrong in (None, 5, b"pl_core_news_md"):
        with pytest.raises(TypeError, match="spacy_model is the name of a model's package"):
            NerGuard(spacy_model=wrong)
    for wrong in (5, b"fastpdn"):
        with pytest.raises(TypeError, match="fastpdn_dir is a path"):
            ArbiterGuard(fastpdn_dir=wrong)
    for wrong in ("4", 2.5):
        with pytest.raises(TypeError, match="threads is an int, or None"):
            ArbiterGuard(threads=wrong)
    assert NerGuard("pl-core-news-md").spacy_model == "pl-core-news-md"
    assert NerGuard(Path("model")).spacy_model == Path("model")
    assert ArbiterGuard("fastpdn", threads=2).fastpdn_dir == Path("fastpdn")


# ---------- masked chunks, as one masked text ----------


def test_masked_chunks_restore_an_answer_as_a_result_does():
    chunks = RULES.mask_chunks(["Dzień dobry.", TEXT, "Kowalski mieszka w innym mieście."])
    answer = "Szanowny Panie <OSOBA_1:wołacz>, PESEL <PESEL_1> i <OSOBA_9>."
    assert chunks.restore(answer) == restore(answer, chunks.mapping)
    assert chunks.restore(answer) == RULES.anonymize_sync(TEXT).restore(answer)
    assert chunks.restore(chunks.texts[1]) == TEXT
    with pytest.raises(TypeError, match="the text is a str"):
        chunks.restore(chunks.texts)


def test_masked_chunks_are_reported_with_every_passage_counted():
    chunks = RULES.mask_chunks([TEXT, "Pisze Jan Kowalski.", "Bez danych."])
    counts = {row.token: row.occurrences for row in replacement_report(chunks).rows}
    assert counts == {"<OSOBA_1>": 2, "<PESEL_1>": 1}
    joined = "\n".join(chunks.texts)
    assert replacement_report(chunks) == replacement_report(chunks.mapping, joined)
    answer = replacement_report(chunks, "<PESEL_1> <PESEL_1>")
    assert {row.token: row.occurrences for row in answer.rows} == {"<OSOBA_1>": 0, "<PESEL_1>": 2}


def test_what_holds_a_mapping_is_told_to_give_it(tmp_path):
    turn = RULES.turn()
    turn.mask(TEXT)
    with pytest.raises(TypeError, match=r"not MaskedTurn: pass the \.mapping of the MaskedTurn"):
        replacement_report(turn)
    for given in (turn, RULES.anonymize_sync(TEXT), RULES.mask_chunks([TEXT])):
        with pytest.raises(TypeError, match=r"pass the \.mapping of the") as error:
            save_mapping(given, tmp_path / "klucz", "synthetic password 68")
        assert "Kowalski" not in str(error.value)
    with pytest.raises(TypeError, match=r"not NoneType$"):
        replacement_report(None)
    assert not (tmp_path / "klucz").exists()


# ---------- Haystack: the settings of an Anonymizer ----------

haystack = pytest.importorskip("haystack")

from haystack import Document, Pipeline  # noqa: E402
from haystack.core.errors import SerializationError  # noqa: E402

import polanon.integrations.haystack as integration  # noqa: E402
from polanon.integrations.haystack import (  # noqa: E402
    PolanonDocumentMasker,
    PolanonQueryMasker,
)

KEY = bytes(range(32))
MASKERS = [PolanonDocumentMasker, PolanonQueryMasker]
NOTE = (
    "Do: Sąd Rejonowy w Rzeszowie, 35-001 Rzeszów. Firma Allegro, NIP 5252674798: "
    "Jan Kowalski, PESEL 50810112354."
)


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("POLANON_KEY", KEY.hex())


class RemoteStore(InMemoryMappingStore):
    """A store that can be saved."""

    def to_dict(self):
        return {"type": f"{__name__}.RemoteStore", "init_parameters": {}}

    @classmethod
    def from_dict(cls, data):
        return cls()


def masked(masker, text=NOTE):
    if isinstance(masker, PolanonQueryMasker):
        return masker.run(text)["query"]
    return masker.run([Document(content=text)])["documents"][0].content


def saved_and_loaded(masker):
    pipeline = Pipeline()
    pipeline.add_component("mask", masker)
    allowed = ["polanon.integrations.haystack", __name__]
    return Pipeline.loads(pipeline.dumps(), allowed_modules=allowed).get_component("mask")


def test_a_masker_has_every_setting_of_the_anonymizer_by_its_name():
    """A setting added to one of them, and forgotten here, is found out by this test."""
    default = {
        name: one.default
        for taker in (default_guards, Anonymizer)
        for name, one in inspect.signature(taker).parameters.items()
    }
    # Names to mask are `known` of run, never saved; a judge cannot be waited for; the guards and
    # the pseudonyms are built from the settings.
    for elsewhere in ("denylist", "judge", "judge_fallback", "guards", "pseudonyms"):
        del default[elsewhere]
    taken = inspect.signature(PolanonDocumentMasker.__init__).parameters
    differs = {name for name in default if taken[name].default != default[name]}
    assert differs == {"with_ner"}  # A413: off here, as in 0.5.2


@pytest.mark.parametrize("masker", MASKERS)
@pytest.mark.parametrize(
    "settings",
    [
        {},
        {"enabled": {"PESEL"}},
        {"allowlist": ["Allegro"]},
        {"allowlist": WELL_KNOWN_NAMES},
        {"institutions": "masked"},
    ],
    ids=["none", "enabled", "allowlist", "well known", "institutions"],
)
def test_a_setting_masks_as_it_does_in_an_anonymizer_also_once_saved(masker, settings):
    wanted = Anonymizer(
        default_guards(with_ner=False), pseudonyms=Pseudonyms(KEY), **settings
    ).anonymize_sync(NOTE)
    component = masker(RemoteStore(), **settings)
    assert masked(component) == wanted.anonymized
    assert masked(saved_and_loaded(component)) == wanted.anonymized
    if settings:
        assert wanted.anonymized != masked(masker(RemoteStore()))


@pytest.mark.parametrize("masker", MASKERS)
def test_known_values_are_masked_whatever_the_settings_leave_readable(masker):
    component = masker(RemoteStore(), enabled=["PESEL"], allowlist=["Allegro"])
    given = NOTE if masker is PolanonQueryMasker else [Document(content=NOTE)]
    out = component.run(given, known=["Allegro"])
    text = out["query"] if "query" in out else out["documents"][0].content
    assert "Allegro" not in text
    assert "Jan Kowalski" in text


def test_the_arbiter_and_the_memory_reach_the_guards_also_once_saved(monkeypatch):
    built = []
    monkeypatch.setattr(integration, "default_guards", lambda **given: built.append(given) or [])
    component = PolanonDocumentMasker(
        RemoteStore(), with_ner=True, arbiter=True, fastpdn_dir=Path("fastpdn"), cache_texts=0
    )
    component.warm_up()
    saved_and_loaded(component).warm_up()
    assert built[0] == built[1]
    assert {name: built[0][name] for name in ("arbiter", "fastpdn_dir", "cache_texts")} == {
        "arbiter": True,
        "fastpdn_dir": "fastpdn",
        "cache_texts": 0,
    }


@pytest.mark.parametrize("masker", MASKERS)
@pytest.mark.parametrize(
    ("setting", "error", "says"),
    [
        ({"enabled": ["PESLE"]}, ValueError, "Did you mean 'PESEL'"),
        ({"enabled": "PESEL"}, TypeError, "not a single string"),
        ({"enabled": 5}, TypeError, "enabled takes a set"),
        ({"allowlist": VALUE}, TypeError, "not a single string"),
        ({"allowlist": 5}, TypeError, "allowlist takes a list"),
        ({"allowlist": Allowlist}, TypeError, "allowlist takes a list"),
        ({"allowlist": [None]}, TypeError, "allowlist takes a list"),
        ({"institutions": "hidden"}, ValueError, "institutions"),
        ({"arbiter": None}, TypeError, "arbiter is True or False"),
        ({"arbiter": True}, ValueError, "pass with_ner=True"),
        ({"arbiter": True, "with_ner": True, "mode": "paranoid"}, ValueError, 'pass mode="normal"'),
        ({"fastpdn_dir": "fastpdn"}, ValueError, "pass arbiter=True"),
        ({"cache_texts": None}, TypeError, "cache_texts is how many"),
    ],
    ids=lambda value: str(value) if isinstance(value, dict) else "",
)
def test_a_wrong_setting_is_refused_when_the_masker_is_built(masker, setting, error, says):
    with pytest.raises(error, match=says) as refused:
        masker(InMemoryMappingStore(), **setting)
    assert VALUE not in str(refused.value)


def test_settings_given_as_generators_are_kept():
    component = PolanonQueryMasker(
        RemoteStore(),
        enabled=(one for one in ("PESEL", "ORG")),
        allowlist=(one for one in ("Allegro",)),
    )
    assert (component.enabled, component.allowlist) == (["ORG", "PESEL"], ["Allegro"])
    for one in (component, saved_and_loaded(component)):
        assert "Allegro" in masked(one)
        assert "50810112354" not in masked(one)


def test_an_allowlist_that_cannot_be_saved_masks_and_says_so():
    component = PolanonQueryMasker(RemoteStore(), allowlist=Allowlist(["Allegro"]))
    assert "Allegro" in masked(component)
    with pytest.raises(SerializationError, match="give the masker the list of names itself"):
        component.to_dict()


def test_a_custom_type_is_refused_as_no_guard_of_a_masker_finds_it():
    class Project(Guard):
        name = "project"
        entity_types = frozenset({"KOD_PROJEKTU"})

        def detect(self, text, enabled):
            return []

    assert "KOD_PROJEKTU" in Anonymizer([Project()]).enabled
    with pytest.raises(ValueError, match="KOD_PROJEKTU"):
        PolanonQueryMasker(InMemoryMappingStore(), enabled=["KOD_PROJEKTU"])


@pytest.mark.parametrize("masker", MASKERS)
def test_a_pipeline_the_release_saved_loads_and_masks_the_same(masker):
    """What ``to_dict`` of 0.5.2 wrote, setting by setting: it knows nothing of the newer ones."""
    released = {
        "type": f"polanon.integrations.haystack.{masker.__name__}",
        "init_parameters": {
            "store": RemoteStore().to_dict(),
            "key": {"type": "env_var", "env_vars": ["POLANON_KEY"], "strict": True},
            "scope": "kb",
            "digits": 12,
            "with_ner": False,
            "spacy_model": "pl_core_news_md",
            "mode": "normal",
            "ml_filter": True,
        },
    }
    saved = Pipeline()
    saved.add_component("mask", masker(RemoteStore(), scope="kb"))
    given = saved.to_dict()
    given["components"]["mask"] = released
    allowed = ["polanon.integrations.haystack", __name__]
    loaded = Pipeline.from_dict(given, allowed_modules=allowed).get_component("mask")
    rules = Anonymizer(default_guards(with_ner=False), pseudonyms=Pseudonyms(KEY, scope="kb"))
    assert masked(loaded) == rules.anonymize_sync(NOTE).anonymized


def test_the_model_that_is_missing_is_named_before_the_first_document(monkeypatch):
    def missing(model):
        raise ModuleNotFoundError("spaCy is not installed")

    monkeypatch.setattr(polanon, "_require_spacy", missing)
    with pytest.raises(NerModelUnavailableError):
        PolanonQueryMasker(InMemoryMappingStore(), with_ner=True).warm_up()
