"""R59: the arguments the earlier rounds did not try: Haystack, judges, stores, guards and spans.

As in ``test_public_arguments.py``, a wrong one is refused where it is given and by its name. The
calls 0.5.2 took are taken still, and an error whose type changed is still of the type it was.
"""

import asyncio
import inspect
import os
from pathlib import Path

import pytest

from polanon import (
    Allowlist,
    Anonymizer,
    CompanyGuard,
    DenylistGuard,
    Guard,
    InMemoryMappingStore,
    InternationalGuard,
    JudgeFallback,
    MockJudge,
    PersonNameGuard,
    Pseudonyms,
    RegexGuard,
    SecretsGuard,
    Span,
    StoredValue,
    default_guards,
    token_for,
)
from polanon.docs import mask_file, mask_files

VALUE = "Wichrowski"
TEXT = "Jan Kowalski, PESEL 50810112354"
GUARDS = default_guards(with_ner=False)
KEYED = Anonymizer(GUARDS, pseudonyms=Pseudonyms(os.urandom(32)))
JUDGED = Anonymizer(GUARDS, judge=MockJudge(), pseudonyms=KEYED.pseudonyms)


# ---------- one mistake, one error ----------


@pytest.mark.parametrize(
    "call",
    [
        lambda note: JUDGED.anonymize_sync(TEXT),
        lambda note: JUDGED.turn(),
        lambda note: JUDGED.mask_chunks([TEXT]),
        lambda note: JUDGED.index_chunks([TEXT], InMemoryMappingStore()),
        lambda note: JUDGED.mask_query(TEXT, InMemoryMappingStore()),
        lambda note: mask_file(note, note.with_name("kopia.txt"), JUDGED),
        lambda note: mask_files([note], note.parent / "kopie", JUDGED),
    ],
    ids=["sync", "turn", "chunks", "index", "query", "file", "files"],
)
def test_a_judge_no_call_can_wait_for_is_one_error(call, tmp_path):
    """Code of 0.5.2 caught RuntimeError around one of them, and ValueError around the others."""
    note = tmp_path / "notatka.txt"
    note.write_text(TEXT, encoding="utf-8")
    for released in (RuntimeError, ValueError):
        with pytest.raises(released, match="judge 'mock'"):
            call(note)


@pytest.mark.parametrize(
    "call",
    [
        lambda: Anonymizer(GUARDS, enabled="PESEL"),
        lambda: default_guards(denylist=VALUE, with_ner=False),
        lambda: Anonymizer(GUARDS).turn(known=VALUE),
        lambda: InMemoryMappingStore().get("<OSOBA_1>"),
    ],
    ids=["enabled", "denylist", "known", "get"],
)
def test_a_single_string_for_a_list_is_one_error(call):
    for released in (TypeError, ValueError):
        with pytest.raises(released, match="not a single string") as error:
            call()
        assert VALUE not in str(error.value)


# ---------- settings that would have masked less, or nothing ----------


@pytest.mark.parametrize("wrong", [None, "false"])
def test_ml_filter_is_checked_without_the_model_too(wrong):
    """It was found out only where the model is installed: mostly, in production."""
    with pytest.raises(TypeError, match="ml_filter is True or False"):
        default_guards(with_ner=False, ml_filter=wrong)


SETTINGS = {"base_url": "https://sedzia.example/v1", "api_key": "klucz", "model": "m"}


@pytest.mark.parametrize(
    ("setting", "error", "says"),
    [
        ({"model": ""}, ValueError, "model is empty"),
        ({"api_key": " \n"}, ValueError, "api_key is empty"),
        ({"base_url": ""}, ValueError, "base_url is an address"),
        ({"base_url": "sedzia.example/v1"}, ValueError, "base_url is an address"),
        ({"timeout": "20"}, TypeError, "timeout is a number of seconds"),
        ({"timeout": [20]}, TypeError, "timeout is a number of seconds"),
        ({"timeout": 0}, ValueError, "timeout is more than zero"),
        ({"timeout": float("nan")}, ValueError, "timeout is more than zero"),
        ({"client": "https://sedzia.example"}, TypeError, "client is an httpx.AsyncClient"),
    ],
)
def test_a_judge_that_would_fail_every_time_is_not_built(setting, error, says):
    """By default a judge that fails lets the text go on with stage 1 alone."""
    pytest.importorskip("httpx")
    from polanon.judge import OllamaJudge, RemoteJudge

    with pytest.raises(error, match=says) as refused:
        RemoteJudge(**{**SETTINGS, **setting})
    assert "sedzia" not in str(refused.value)
    if "api_key" not in setting:
        with pytest.raises(error, match=says):
            OllamaJudge(**setting)


def test_a_judge_takes_what_httpx_takes():
    httpx = pytest.importorskip("httpx")
    from polanon.judge import OllamaJudge, RemoteJudge

    for timeout in (None, 5, 0.5, (1, 2, 3, 4), httpx.Timeout(5)):
        assert RemoteJudge(**SETTINGS, timeout=timeout).timeout == timeout
    assert OllamaJudge("HTTP://localhost:11434/").base_url == "HTTP://localhost:11434"

    async def answer(request):
        assert request.url == "http://sedzia.example/api/chat"
        return httpx.Response(200, json={"message": {"content": '{"findings": []}'}})

    async def review():  # the client may have the address, and the judge none
        transport = httpx.MockTransport(answer)
        async with httpx.AsyncClient(transport=transport, base_url="http://sedzia.example") as one:
            return await OllamaJudge(base_url="", client=one).review("tekst")

    assert asyncio.run(review()) == []


def test_a_mock_judge_fails_only_when_told_to():
    with pytest.raises(TypeError, match="fail is True or False"):
        MockJudge(fail="false")
    assert MockJudge(fail=True).fail is True


def test_the_gateway_has_no_limit_that_limits_nothing():
    pytest.importorskip("httpx")
    from polanon.gateway.app import Gateway, GatewayConfig, cors_origin, provider_address

    for name in ("max_body", "max_calls", "request_timeout", "timeout"):
        with pytest.raises(ValueError, match="more than zero"):
            GatewayConfig(**{name: float("nan")})
    with pytest.raises(ValueError, match="timeout is more than zero"):
        GatewayConfig(timeout=0)
    with pytest.raises(ValueError, match="written in pl and en"):
        GatewayConfig(instructions="polski")
    for none in (None, ""):
        assert GatewayConfig(instructions=none).instructions == none
    for call, says in (
        (lambda: cors_origin(None), "a CORS origin is a str"),
        (lambda: GatewayConfig(cors_origins=[5]), "a CORS origin is a str"),
        (lambda: GatewayConfig(pass_headers=[b"Helicone-Auth"]), "a header to pass on is a str"),
        (lambda: provider_address(None), "upstream is a str"),
        (lambda: Gateway(KEYED, GatewayConfig(), transport="x"), "transport is an httpx"),
        (lambda: Gateway(KEYED, GatewayConfig(), build=KEYED), "build is a function"),
    ):
        with pytest.raises(TypeError, match=says):
            call()


def test_copies_are_not_put_where_the_program_runs(tmp_path, monkeypatch):
    """``out_dir`` from a setting that was not there wrote the copies into the current directory."""
    monkeypatch.chdir(tmp_path)
    note = tmp_path / "in" / "notatka.txt"
    note.parent.mkdir()
    note.write_text(TEXT, encoding="utf-8")
    with pytest.raises(ValueError, match="out_dir is empty"):
        mask_files([note], "", KEYED)
    assert not (tmp_path / "notatka.txt").exists()
    mask_files([note], ".", KEYED)
    assert (tmp_path / "notatka.txt").exists()


# ---------- tokens nothing would read back ----------


def test_a_token_is_made_only_if_it_can_be_read_back():
    for n in (-1, True):
        with pytest.raises((TypeError, ValueError), match="number"):
            token_for("PERSON", n)
    for wrong in ("", "person", f"{VALUE} Jan"):
        for call in (lambda one: token_for(one, 1), lambda one: KEYED.pseudonyms.token("Jan", one)):
            with pytest.raises(ValueError, match="entity type") as error:
                call(wrong)
            assert VALUE not in str(error.value)  # the value and its type may be swapped
    assert token_for("KOD_PROJEKTU", 0) == "<KOD_PROJEKTU_0>"


# ---------- guards, spans and stores ----------


@pytest.mark.parametrize(
    "guard",
    [
        RegexGuard(),
        CompanyGuard(),
        PersonNameGuard(),
        InternationalGuard(),
        SecretsGuard(),
        DenylistGuard(["Zorza"]),
    ],
    ids=lambda guard: guard.name,
)
def test_a_guard_called_on_its_own_names_a_wrong_argument(guard):
    for wrong in (None, 5, VALUE.encode()):
        with pytest.raises(TypeError, match="the text is a str"):
            guard.detect(wrong, {"PERSON"})
    for wrong in (None, 5, "PESEL"):
        with pytest.raises(TypeError, match="enabled is a set of entity types"):
            guard.detect(TEXT, wrong)
    for enabled in ({"PESEL"}, frozenset({"PESEL"}), ["PESEL"]):
        assert isinstance(guard.detect(TEXT, enabled), list)


class Returns(Guard):
    """Reports one span of the test's."""

    name = "własny"

    def __init__(self, *span):
        self.span = Span(*span)

    def detect(self, text, enabled):
        return [self.span]


@pytest.mark.parametrize(
    ("span", "says"),
    [
        ((None, 3, "PERSON"), "start is of type NoneType"),
        ((0, "3", "PERSON"), "end is of type str"),
        ((0, 3.0, "PERSON"), "end is of type float"),
        ((0, 3, "PERSON", None), "score is of type NoneType"),
        ((0, 3, ["PERSON"]), "entity_type is of type list"),
    ],
)
def test_a_span_of_wrong_types_names_the_guard(span, says):
    with pytest.raises(TypeError, match=f"guard 'własny' returned a span whose {says}"):
        Anonymizer([Returns(*span)]).anonymize_sync(TEXT)


def test_a_span_with_numbers_of_numpy_is_taken_as_before():
    numpy = pytest.importorskip("numpy")
    for span in (
        (numpy.int64(0), numpy.int32(12), "PERSON", numpy.float32(0.5)),
        (0, 12, "PERSON", 1),
    ):
        assert Anonymizer([Returns(*span)]).anonymize_sync(TEXT).anonymized.startswith("<OSOBA_1>,")


def test_a_store_tells_what_it_takes():
    store = InMemoryMappingStore()
    for call, says in (
        (lambda: store.get(None), "get takes a list of tokens"),
        (lambda: store.add(None), "add takes a dict of a token"),
        (lambda: store.add({"<OSOBA_1>": VALUE}), "add takes a StoredValue"),
        (lambda: KEYED.pseudonyms.allocate("a", "PERSON", None), "taken is a function"),
        (lambda: KEYED.pseudonyms.record_collision(None, "a"), "a collision is recorded"),
    ):
        with pytest.raises(TypeError, match=says) as error:
            call()
        assert VALUE not in str(error.value)
    assert len(store) == 0
    assert store.add({"<OSOBA_1>": StoredValue("a", "b")}) == {}
    assert list(store.get({"<OSOBA_1>": 1}.keys())) == ["<OSOBA_1>"]


def test_an_allowlist_drops_no_span_it_was_not_asked_about():
    names = Allowlist(["Zorza"])
    spans = [Span(0, 3, "PERSON"), Span(4, 9, "ORG", 0.85, "ner")]
    assert names.drop_allowed(spans, "Jan Zorza") == spans[:1]
    assert names.drop_allowed(iter(spans), "Jan Zorza") == spans[:1]  # read once, and not lost
    for call, says in (
        (lambda: names.drop_allowed(None, "x"), "spans is a list of Span"),
        (lambda: names.drop_allowed([(0, 3)], "x"), "not of tuple"),
        (lambda: names.drop_allowed(spans[0], "x"), "not a single one"),
        (lambda: names.drop_allowed(spans, None), "the text is a str"),
        (lambda: names.exempts(None, "Zorza"), "exempts takes"),
    ):
        with pytest.raises(TypeError, match=says):
            call()


# ---------- Haystack ----------

haystack = pytest.importorskip("haystack")

from haystack import Document  # noqa: E402
from haystack.dataclasses import ChatMessage  # noqa: E402
from haystack.utils import Secret  # noqa: E402

from polanon.integrations.haystack import (  # noqa: E402
    PolanonDocumentMasker,
    PolanonQueryMasker,
    PolanonRestorer,
    PolanonStreamRestorer,
)

KEY = Secret.from_token("0123456789abcdef" * 4)
MASKERS = [PolanonDocumentMasker, PolanonQueryMasker]


@pytest.mark.parametrize("masker", MASKERS)
@pytest.mark.parametrize(
    ("setting", "error", "says"),
    [
        ({"with_ner": None}, TypeError, "with_ner is True or False.*was the setting"),
        ({"with_ner": "false"}, TypeError, "with_ner is True or False"),
        ({"with_ner": True, "spacy_model": None}, TypeError, "spacy_model is the name"),
        ({"key": VALUE}, TypeError, "key is a Secret, not str.*POLANON_KEY"),
        ({"key": None}, TypeError, "key is a Secret, not NoneType"),
        ({"scope": None}, TypeError, "scope is a str"),
        ({"digits": "12"}, TypeError, "digits is an int"),
        ({"digits": 5}, ValueError, "digits is from 6 to 24"),
        ({"store": {}}, TypeError, "the store is a MappingStore"),
        ({"store": InMemoryMappingStore}, TypeError, "the store is an instance"),
    ],
)
def test_a_masker_is_refused_when_it_is_built(masker, setting, error, says):
    """Most of these came out at the first document, and with_ner=None never: rules alone."""
    with pytest.raises(error, match=says) as refused:
        masker(**{"store": InMemoryMappingStore(), "key": KEY, **setting})
    assert VALUE not in str(refused.value)


@pytest.mark.parametrize("masker", MASKERS)
def test_a_masker_takes_a_model_directory_as_a_path(masker, tmp_path):
    built = masker(InMemoryMappingStore(), key=KEY, spacy_model=tmp_path)
    assert built.spacy_model == str(tmp_path)  # a saved pipeline holds text


def test_what_a_component_reads_is_named():
    store = InMemoryMappingStore()
    documents, question = (one(store, key=KEY) for one in MASKERS)
    restorer, stream = PolanonRestorer(store), PolanonStreamRestorer(store)
    result = Anonymizer(GUARDS).anonymize_sync(TEXT)
    for call, says in (
        (lambda: documents.run(None), "documents is a list of Document"),
        (lambda: documents.run(Document(content=VALUE)), "not a single one"),
        (lambda: documents.run([VALUE]), "documents is a list of Document, not of str"),
        (lambda: question.run(TEXT, stream=print), "stream is a PolanonStreamRestorer"),
        (lambda: question.run(TEXT, mapping=result), "pass result.mapping"),
        (lambda: restorer.run(replies=[VALUE]), "replies is a list of ChatMessage, not of str"),
        (lambda: restorer.run(documents=[VALUE]), "documents is a list of Document"),
        (lambda: restorer.run(mapping=result), "pass result.mapping"),
        (lambda: PolanonRestorer({}), "the store is a MappingStore"),
        (lambda: PolanonStreamRestorer({}), "the store is a MappingStore"),
        (lambda: PolanonStreamRestorer(store, on_text="print"), "on_text is a function"),
        (lambda: stream.remember(result), "pass result.mapping"),
        (lambda: stream(VALUE), "the callback takes a StreamingChunk"),
    ):
        with pytest.raises(TypeError, match=says) as error:
            call()
        assert VALUE not in str(error.value)


def test_a_component_reads_a_generator_once_and_whole():
    store = InMemoryMappingStore()
    masked = PolanonDocumentMasker(store, key=KEY).run(Document(content=TEXT) for _ in "ab")
    assert ["Kowalski" in one.content for one in masked["documents"]] == [False, False]
    shown = PolanonRestorer(store).run(
        replies=(ChatMessage.from_assistant(one.content) for one in masked["documents"]),
        documents=iter(masked["documents"]),
    )
    assert [one.text for one in shown["replies"]] == [TEXT, TEXT]
    assert [one.content for one in shown["documents"]] == [TEXT, TEXT]


#: The parameters of the components in v0.5.2, in order: those after "*" by name only.
RELEASED = {
    (PolanonDocumentMasker, "run"): "documents known=None",
    (PolanonQueryMasker, "run"): "query mapping=None known=None stream=None",
    (PolanonRestorer, "__init__"): "store",
    (PolanonRestorer, "run"): "replies=None documents=None mapping=None",
    (PolanonStreamRestorer, "__init__"): "store on_text=None",
    (PolanonStreamRestorer, "remember"): "mapping",
    (PolanonStreamRestorer, "feed"): "text",
    (PolanonStreamRestorer, "flush"): "",
} | {
    (masker, "__init__"): "store * key scope='' digits=12 with_ner=False "
    "spacy_model='pl_core_news_md' mode='normal' ml_filter=True"
    for masker in MASKERS
}


@pytest.mark.parametrize(("component", "method"), RELEASED, ids=str)
def test_the_components_take_every_call_of_the_release(component, method):
    written = []
    for name, one in inspect.signature(getattr(component, method)).parameters.items():
        if name == "self":
            continue
        if one.kind is one.KEYWORD_ONLY and "*" not in written:
            written.append("*")
        written.append(
            name if one.default is one.empty or name == "key" else f"{name}={one.default!r}"
        )
    released = RELEASED[component, method].split()
    assert written[: len(released)] == released
    # What came later is left out by a call of the release: by keyword only, with a default.
    later = written[len(released) :]
    assert not later or "*" in released
    assert all("=" in one for one in later)


def test_every_way_to_name_a_fallback_is_taken():
    for given in ("block", JudgeFallback.BLOCK):
        assert Anonymizer(GUARDS, judge_fallback=given).judge_fallback is JudgeFallback.BLOCK


def test_a_saved_path_is_text():
    assert isinstance(
        PolanonQueryMasker(InMemoryMappingStore(), key=KEY, spacy_model=Path("m")).spacy_model, str
    )
