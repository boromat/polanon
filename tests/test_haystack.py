"""The Haystack components: masked documents in the store, masked questions, restored answers.

They run where the haystack extra is installed and are skipped elsewhere. Nothing here uses the
network: the embedders and the generator are Haystack's own stand-ins.
"""

import asyncio
import copy
import dataclasses
import datetime
import importlib.util
import json
import sys
import uuid
from pathlib import Path

import pytest

haystack = pytest.importorskip("haystack")

from haystack import Document, Pipeline  # noqa: E402
from haystack.components.builders import ChatPromptBuilder  # noqa: E402
from haystack.components.embedders import MockDocumentEmbedder  # noqa: E402
from haystack.components.generators.chat import MockChatGenerator  # noqa: E402
from haystack.components.preprocessors import DocumentSplitter  # noqa: E402
from haystack.components.retrievers.in_memory import InMemoryBM25Retriever  # noqa: E402
from haystack.components.writers import DocumentWriter  # noqa: E402
from haystack.core.errors import PipelineRuntimeError, SerializationError  # noqa: E402
from haystack.dataclasses import ByteStream, ChatMessage, StreamingChunk  # noqa: E402
from haystack.document_stores.in_memory import InMemoryDocumentStore  # noqa: E402
from haystack.utils import Secret  # noqa: E402

from polanon import InMemoryMappingStore, Pseudonyms, StoredValue, tokens_in  # noqa: E402
from polanon.integrations.haystack import (  # noqa: E402
    PolanonDocumentMasker,
    PolanonQueryMasker,
    PolanonRestorer,
    PolanonStreamRestorer,
)

KEY = bytes(range(32))
CONTRACT = (
    "Umowę podpisał Jan Kowalski, PESEL 50810112354, mail jan.kowalski@example.com. "
    "Pełnomocnikiem Jana Kowalskiego jest Anna Nowak, tel. 600 100 200."
)
META = {"author": "Anna Nowak", "file": "umowa.txt", "tags": ["klient: Jan Kowalski"], "year": 2026}
#: Every value the documents name, in the spellings a leak could take.
RAW = [
    "Kowalsk",
    "KOWALSK",
    "kowalsk",
    "Anna Nowak",
    "Nowak",
    "50810112354",
    "jan.kowalski@example.com",
    "600 100 200",
    "600100200",
]


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("POLANON_KEY", KEY.hex())


@pytest.fixture
def mappings():
    return InMemoryMappingStore()


@pytest.fixture
def documents():
    return InMemoryDocumentStore(index=str(uuid.uuid4()))


def indexing(mappings, documents, splitter=None):
    pipeline = Pipeline()
    if splitter is not None:
        pipeline.add_component("split", splitter)
    pipeline.add_component("mask", PolanonDocumentMasker(store=mappings))
    pipeline.add_component("embed", MockDocumentEmbedder(dimension=8))
    pipeline.add_component("write", DocumentWriter(documents))
    if splitter is not None:
        pipeline.connect("split", "mask")
    pipeline.connect("mask", "embed")
    pipeline.connect("embed", "write")
    return pipeline


def index(mappings, documents, splitter=None, docs=None):
    pipeline = indexing(mappings, documents, splitter)
    first = "split" if splitter is not None else "mask"
    sources = docs or [Document(content=CONTRACT, meta=META)]
    pipeline.run({first: {"documents": sources}})
    return sources


def leaks(text):
    return [raw for raw in RAW if raw in text]


def test_haystack_s_telemetry_stays_off_in_the_tests():
    """The tests make no network calls, and Haystack's telemetry reached eu.i.posthog.com."""
    from haystack.telemetry import _telemetry

    assert _telemetry.telemetry is None


# --- what reaches the document store ---


def test_no_original_value_reaches_the_document_store(mappings, documents, tmp_path):
    splitter = DocumentSplitter(split_by="word", split_length=12, split_overlap=3)
    index(mappings, documents, splitter)
    stored = documents.filter_documents()
    assert len(stored) >= 2
    for document in stored:
        assert leaks(json.dumps(document.to_dict(), ensure_ascii=False)) == []
        assert document.embedding is not None  # embedded after masking, from masked text
    saved = tmp_path / "store.json"
    documents.save_to_disk(str(saved))
    assert leaks(saved.read_text(encoding="utf-8")) == []
    assert leaks(json.dumps(documents.to_dict(), ensure_ascii=False)) == []


def test_no_identifier_in_the_store_is_a_plain_hash_of_the_original_text(mappings, documents):
    """A splitter writes the original's id and its neighbours' ids into meta: SHA-256 of text."""
    sources = [Document(content=CONTRACT, meta=META)]
    passages = DocumentSplitter(split_by="word", split_length=12, split_overlap=3).run(
        documents=sources
    )["documents"]
    originals = {document.id for document in sources + passages}
    index(mappings, documents, docs=passages)
    stored = documents.filter_documents()
    dumped = json.dumps([document.to_dict() for document in stored])
    assert not [identifier for identifier in originals if identifier in dumped]
    ids = {document.id for document in stored}
    for document in stored:
        for overlap in document.meta.get("_split_overlap", []):
            assert overlap["doc_id"] in ids
    assert len({document.meta["source_id"] for document in stored}) == 1


def test_the_mapping_goes_to_the_mapping_store_and_never_into_meta(mappings, documents):
    index(mappings, documents)
    (stored,) = documents.filter_documents()
    tokens = tokens_in(stored.content)
    held = mappings.get(list(tokens))
    assert set(held) == tokens
    assert held[Pseudonyms(KEY).token("Jan Kowalski", "PERSON")].value == "Jan Kowalski"
    meta = json.dumps(stored.meta, ensure_ascii=False)
    for entry in held.values():
        assert entry.value not in meta
        assert entry.fingerprint not in meta


def test_strings_in_meta_are_masked_with_the_tokens_of_the_content(mappings, documents):
    index(mappings, documents)
    (stored,) = documents.filter_documents()
    attorney = Pseudonyms(KEY).token("Anna Nowak", "PERSON")
    assert stored.meta["author"] == attorney
    assert attorney in stored.content
    assert stored.meta["file"] == "umowa.txt"
    assert stored.meta["year"] == 2026


def test_the_documents_given_are_not_changed(mappings):
    given = Document(content=CONTRACT, meta=dict(META))
    before = given.to_dict()
    PolanonDocumentMasker(store=mappings).run(documents=[given])
    assert given.to_dict() == before


def test_known_values_given_at_run_time_are_masked(mappings):
    masker = PolanonDocumentMasker(store=mappings)
    (masked,) = masker.run(
        documents=[Document(content="Faktura dla Klub Orlik.")], known=["Klub Orlik"]
    )["documents"]
    assert "Orlik" not in masked.content


@pytest.mark.parametrize(
    "document",
    [
        Document(content="tekst", blob=ByteStream(b"PESEL 50810112354")),
        Document(content="Jan Kowalski", embedding=[0.1, 0.2]),
    ],
)
def test_a_document_made_from_the_original_in_another_form_is_refused(mappings, document):
    with pytest.raises(ValueError, match="document 0") as raised:
        PolanonDocumentMasker(store=mappings).run(documents=[document])
    assert "Kowalski" not in str(raised.value)
    assert "50810112354" not in str(raised.value)


# --- the question and the answer ---


def answer_from_passages(messages):
    """A stand-in model: names the tokens of the first passage in the prompt."""
    prompt = messages[-1].text
    passage = prompt.split("Fragmenty:", 1)[1]
    names = [token for token in sorted(tokens_in(passage)) if token.startswith("<OSOBA_")]
    return ChatMessage.from_assistant(f"Pełnomocnikiem jest {names[0]}.")


TEMPLATE = [
    ChatMessage.from_user(
        "Pytanie: {{ query }}\nFragmenty:\n{% for d in documents %}{{ d.content }}\n{% endfor %}"
    )
]


def asking(mappings, documents, generator=None):
    pipeline = Pipeline()
    pipeline.add_component("mask", PolanonQueryMasker(store=mappings))
    pipeline.add_component("retrieve", InMemoryBM25Retriever(documents, top_k=1))
    pipeline.add_component("prompt", ChatPromptBuilder(template=TEMPLATE))
    pipeline.add_component("llm", generator or MockChatGenerator(response_fn=answer_from_passages))
    pipeline.add_component("restore", PolanonRestorer(store=mappings))
    pipeline.connect("mask.query", "retrieve.query")
    pipeline.connect("mask.query", "prompt.query")
    pipeline.connect("retrieve.documents", "prompt.documents")
    pipeline.connect("retrieve.documents", "restore.documents")
    pipeline.connect("prompt.prompt", "llm.messages")
    pipeline.connect("llm.replies", "restore.replies")
    pipeline.connect("mask.mapping", "restore.mapping")
    return pipeline


QUESTION = "Kto jest pełnomocnikiem Jana Kowalskiego?"


def test_the_question_finds_the_passage_and_the_answer_comes_back_restored(mappings, documents):
    index(mappings, documents)
    result = asking(mappings, documents).run(
        {"mask": {"query": QUESTION}}, include_outputs_from={"llm", "prompt"}
    )
    prompt = result["prompt"]["prompt"][-1].text
    assert leaks(prompt) == []
    assert Pseudonyms(KEY).token("Jan Kowalski", "PERSON") in prompt
    (reply,) = result["restore"]["replies"]
    assert reply.text in {"Pełnomocnikiem jest Jan Kowalski.", "Pełnomocnikiem jest Anna Nowak."}
    assert leaks(result["llm"]["replies"][0].text) == []
    (found,) = result["restore"]["documents"]
    assert "Jan Kowalski" in found.content
    assert found.meta["author"] == "Anna Nowak"


def test_a_value_only_the_question_named_is_restored_from_its_mapping(mappings, documents):
    index(mappings, documents)
    masker = PolanonQueryMasker(store=mappings)
    question = masker.run(query="Czy Piotr Zieliński też podpisał?")
    stranger = Pseudonyms(KEY).token("Piotr Zieliński", "PERSON")
    assert stranger in question["query"]
    assert mappings.get([stranger]) == {}  # a question writes nothing to the store
    restored = PolanonRestorer(store=mappings).run(
        replies=[ChatMessage.from_assistant(f"Nie wiem nic o {stranger}.")],
        mapping=question["mapping"],
    )
    assert restored["replies"][0].text == "Nie wiem nic o Piotr Zieliński."


def test_tool_arguments_and_messages_from_others_are_handled(mappings, documents):
    index(mappings, documents)
    person = Pseudonyms(KEY).token("Jan Kowalski", "PERSON")
    from haystack.dataclasses import ToolCall

    call = ToolCall(tool_name="find", arguments={"who": person, "n": 3}, id="1")
    replies = [ChatMessage.from_assistant(tool_calls=[call]), ChatMessage.from_user(person)]
    restored = PolanonRestorer(store=mappings).run(replies=replies)["replies"]
    assert restored[0].tool_calls[0].arguments == {"who": "Jan Kowalski", "n": 3}
    assert restored[1].text == person  # only a model's reply is restored


# --- streaming ---


def test_a_streamed_answer_is_restored_through_the_callback(mappings, documents):
    index(mappings, documents)
    shown = []
    stream = PolanonStreamRestorer(mappings, on_text=shown.append)
    asking(mappings, documents).run(
        {"mask": {"query": QUESTION, "stream": stream}, "llm": {"streaming_callback": stream}}
    )
    text = "".join(shown)
    assert text in {"Pełnomocnikiem jest Jan Kowalski.", "Pełnomocnikiem jest Anna Nowak."}


def test_a_token_cut_between_chunks_is_held_back_and_restored(mappings, documents):
    index(mappings, documents)
    person = Pseudonyms(KEY).token("Anna Nowak", "PERSON")
    answer = f"Pełnomocnikiem jest {person}, potwierdzam."
    for cut in range(1, len(answer)):
        shown = []
        stream = PolanonStreamRestorer(mappings, on_text=shown.append)
        stream(StreamingChunk(content=answer[:cut]))
        stream(StreamingChunk(content=answer[cut:], finish_reason="stop"))
        assert "".join(shown) == "Pełnomocnikiem jest Anna Nowak, potwierdzam."


def test_pipeline_stream_can_be_restored_by_feeding_the_chunks(mappings, documents):
    index(mappings, documents)
    stream = PolanonStreamRestorer(mappings)

    async def run():
        handle = asking(mappings, documents).stream({"mask": {"query": QUESTION, "stream": stream}})
        shown = [stream.feed(chunk.content) async for chunk in handle]
        return "".join(shown) + stream.flush()

    assert asyncio.run(run()) in {
        "Pełnomocnikiem jest Jan Kowalski.",
        "Pełnomocnikiem jest Anna Nowak.",
    }


def test_an_unknown_token_streams_through_unchanged(mappings):
    shown = []
    stream = PolanonStreamRestorer(mappings, on_text=shown.append)
    stream(StreamingChunk(content="Nie znam <OSOBA_999999999999>.", finish_reason="stop"))
    assert shown == ["Nie znam <OSOBA_999999999999>."]


# --- the key and serialization ---


class RemoteStore(InMemoryMappingStore):
    """A store that serializes where it connects to, as an application's own would."""

    def __init__(self, url="postgresql://vault"):
        super().__init__()
        self.url = url

    def to_dict(self):
        return {"type": f"{__name__}.RemoteStore", "init_parameters": {"url": self.url}}

    @classmethod
    def from_dict(cls, data):
        return cls(**data["init_parameters"])


def test_a_pipeline_saves_the_key_by_its_variable_only_and_loads_back():
    pipeline = Pipeline()
    pipeline.add_component("mask", PolanonDocumentMasker(store=RemoteStore(), scope="kb"))
    pipeline.add_component("restore", PolanonRestorer(store=RemoteStore()))
    saved = pipeline.dumps()
    assert KEY.hex() not in saved
    assert "POLANON_KEY" in saved
    loaded = Pipeline.loads(saved, allowed_modules=["polanon.integrations.haystack", __name__])
    masker = loaded.get_component("mask")
    assert masker.scope == "kb"
    assert isinstance(masker.store, RemoteStore)


def test_the_spacy_mode_and_the_ml_filter_reach_the_guards_and_a_saved_pipeline(monkeypatch):
    """The maskers built the spaCy guard with its defaults only: no paranoid mode for a team
    that wants every span masked, and no way to leave the decision to the hand-written filters."""
    import polanon.integrations.haystack as integration

    built = {}
    monkeypatch.setattr(integration, "default_guards", lambda **kwargs: built.update(kwargs) or [])
    masker = PolanonDocumentMasker(
        store=RemoteStore(), with_ner=True, mode="paranoid", ml_filter=False
    )
    masker.warm_up()
    assert (built["mode"], built["ml_filter"]) == ("paranoid", False)
    pipeline = Pipeline()
    pipeline.add_component("mask", masker)
    saved = pipeline.dumps()
    loaded = Pipeline.loads(saved, allowed_modules=["polanon.integrations.haystack", __name__])
    assert (loaded.get_component("mask").mode, loaded.get_component("mask").ml_filter) == (
        "paranoid",
        False,
    )


@pytest.mark.parametrize(("setting", "value"), [("mode", "strict"), ("ml_filter", "no")])
def test_a_wrong_mode_or_ml_filter_is_refused_when_the_masker_is_built(mappings, setting, value):
    with pytest.raises((ValueError, TypeError)):
        PolanonQueryMasker(store=mappings, **{setting: value})


def test_a_store_that_cannot_be_saved_says_so(mappings):
    pipeline = Pipeline()
    pipeline.add_component("mask", PolanonQueryMasker(store=mappings))
    with pytest.raises(SerializationError, match="InMemoryMappingStore"):
        pipeline.dumps()


def test_a_missing_key_is_reported_when_masking_starts(mappings, monkeypatch):
    monkeypatch.delenv("POLANON_KEY")
    masker = PolanonQueryMasker(
        store=mappings, key=Secret.from_env_var("POLANON_KEY", strict=False)
    )
    with pytest.raises(ValueError, match="not set"):
        masker.warm_up()


def test_a_key_that_is_not_hexadecimal_is_refused_without_quoting_it(mappings):
    secret = "to-nie-jest-szesnastkowe-haslo"
    masker = PolanonQueryMasker(store=mappings, key=Secret.from_token(secret))
    with pytest.raises(ValueError, match="hexadecimal") as raised:
        masker.warm_up()
    assert secret not in str(raised.value)


def test_a_failure_in_the_store_stops_the_pipeline_without_quoting_the_document(documents):
    class Broken(InMemoryMappingStore):
        def get(self, tokens):
            raise RuntimeError("the vault is down")

    with pytest.raises(PipelineRuntimeError) as raised:
        index(Broken(), documents)
    assert leaks(str(raised.value)) == []
    assert documents.count_documents() == 0


def test_the_restorer_reads_a_stored_value_it_did_not_write(mappings):
    token = Pseudonyms(KEY).token("Firma Kot", "ORG")
    mappings.add({token: StoredValue("Firma Kot", "fingerprint")})
    restored = PolanonRestorer(store=mappings).run(documents=[Document(content=f"Klient {token}.")])
    assert restored["documents"][0].content == "Klient Firma Kot."


def test_the_question_s_own_values_restore_in_the_stream_and_nothing_else_is_shown_twice(mappings):
    stream = PolanonStreamRestorer(mappings)
    stream.remember({"<OSOBA_123456789012>": "Piotr Zieliński"})
    stream(StreamingChunk(content="Nie znam <OSOBA_1234"))  # no on_text: nothing to show it with
    assert stream.feed("56789012>.") == "Piotr Zieliński."
    lookup = stream._lookup
    assert copy.copy(stream) is stream  # one object through every copy Haystack makes
    assert copy.deepcopy(stream) is stream
    assert copy.deepcopy(lookup) is lookup
    assert len(lookup) == 1
    assert list(lookup) == ["<OSOBA_123456789012>"]
    assert lookup["<OSOBA_123456789012>"] == "Piotr Zieliński"
    with pytest.raises(KeyError):
        lookup["<OSOBA_999999999999>"]
    assert lookup.get("<OSOBA_999999999999>") is None  # asked once, remembered as unknown


def test_other_shapes_of_meta_and_reasoning_are_kept_and_restored(mappings):
    masker = PolanonDocumentMasker(store=mappings)
    (masked,) = masker.run(
        documents=[Document(content="Pismo.", meta={"people": ("Jan Kowalski",), "source_id": 7})]
    )["documents"]
    person = Pseudonyms(KEY).token("Jan Kowalski", "PERSON")
    assert masked.meta == {"people": (person,), "source_id": 7}
    reply = ChatMessage.from_assistant("Gotowe.", reasoning=f"Pytano o {person}.")
    (restored,) = PolanonRestorer(store=mappings).run(replies=[reply])["replies"]
    assert restored.reasoning.reasoning_text == "Pytano o Jan Kowalski."


# --- the order in a pipeline, and the examples ---


def test_masking_before_the_splitter_keeps_a_company_whole(mappings, documents):
    """Cut at full stops first, "Firmą Kot Sp. z o.o." fell apart and went out unmasked."""
    pipeline = Pipeline()
    pipeline.add_component("mask", PolanonDocumentMasker(store=mappings))
    pipeline.add_component("split", DocumentSplitter(split_by="period", split_length=1))
    pipeline.add_component("write", DocumentWriter(documents))
    pipeline.connect("mask", "split")
    pipeline.connect("split", "write")
    pipeline.run({"mask": {"documents": [Document(content="Umowa z Firmą Kot Sp. z o.o. trwa.")]}})
    stored = " ".join(document.content for document in documents.filter_documents())
    assert "Kot" not in stored
    assert "Sp." not in stored


EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def load_example(name):
    spec = importlib.util.spec_from_file_location(name, EXAMPLES / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(EXAMPLES))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(EXAMPLES))
    return module


def test_the_offline_example_sends_tokens_only_and_restores_the_answer(capsys):
    outcome = load_example("haystack_rag").main()
    for document in outcome["stored"]:
        assert leaks(json.dumps(document.to_dict(), ensure_ascii=False)) == []
        assert "Kot" not in document.content
    assert leaks(outcome["prompt"]) == []
    assert outcome["answer"] == "Pełnomocnikiem jest Anna Nowak."
    assert "Pełnomocnikiem jest Anna Nowak." in capsys.readouterr().out
    assert any("Jan Kowalski" in document.content for document in outcome["passages"])


def test_the_paid_example_builds_its_pipelines_without_calling_anyone(monkeypatch):
    """It is not run: that would cost money. Building it needs neither a key nor the network."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    example = load_example("haystack_openai")
    indexing, asking = example.build(InMemoryDocumentStore(index="paid"), InMemoryMappingStore())
    assert list(indexing.graph.nodes) == ["split", "mask", "embed", "write"]
    assert "restore" in asking.graph.nodes


# --- what the review of the integration found ---


@pytest.mark.parametrize("splitter", ["recursive", "hierarchical"])
def test_no_splitter_leaves_a_plain_hash_of_the_original_in_meta(mappings, documents, splitter):
    """parent_id, __parent_id and __children_ids held the SHA-256 of the original text."""
    from haystack.components.preprocessors import (
        HierarchicalDocumentSplitter,
        RecursiveDocumentSplitter,
    )

    source = Document(content=CONTRACT, meta={"title": "Umowa"})
    cutter = (
        RecursiveDocumentSplitter(split_length=60, split_unit="char", separators=[". "])
        if splitter == "recursive"
        else HierarchicalDocumentSplitter(block_sizes={20, 6}, split_overlap=0, split_by="word")
    )
    passages = cutter.run(documents=[source])["documents"]
    originals = {document.id for document in [source, *passages]}
    index(mappings, documents, docs=passages)
    stored = documents.filter_documents()
    dumped = json.dumps([document.to_dict() for document in stored])
    assert not [identifier for identifier in originals if identifier in dumped]
    ids = {document.id for document in stored}
    for document in stored:
        for field in ("parent_id", "__parent_id"):
            pointer = document.meta.get(field)
            if pointer is not None:  # the root of a hierarchy has no parent
                assert pointer in ids or pointer.startswith("polanon:")
        for child in document.meta.get("__children_ids", []):
            assert child in ids


def test_an_id_the_caller_chose_is_kept_masked_so_upserts_still_work(mappings, documents):
    from haystack.document_stores.types import DuplicatePolicy

    masker = PolanonDocumentMasker(store=mappings)
    first = masker.run(documents=[Document(id="umowa-17", content="Wersja 1, Jan Kowalski.")])
    second = masker.run(documents=[Document(id="umowa-17", content="Wersja 2, Jan Kowalski.")])
    documents.write_documents(first["documents"])
    documents.write_documents(second["documents"], policy=DuplicatePolicy.OVERWRITE)
    (stored,) = documents.filter_documents()
    assert stored.id == "umowa-17"
    assert stored.content.startswith("Wersja 2")
    named = masker.run(documents=[Document(id="Umowa Jana Kowalskiego", content="Tekst.")])
    assert "Kowalskiego" not in named["documents"][0].id


def test_documents_the_masker_wrote_come_out_the_same_when_indexed_again(mappings):
    splitter = DocumentSplitter(split_by="word", split_length=12, split_overlap=3)
    passages = splitter.run(documents=[Document(content=CONTRACT, meta=META)])["documents"]
    masker = PolanonDocumentMasker(store=mappings)
    once = masker.run(documents=passages)["documents"]
    twice = masker.run(documents=once)["documents"]
    assert [document.to_dict() for document in twice] == [document.to_dict() for document in once]


@pytest.mark.parametrize("masker", [PolanonDocumentMasker, PolanonQueryMasker])
def test_known_values_given_as_one_string_are_refused(mappings, masker):
    """Read letter by letter, "Klub Orlik" masked nothing and said nothing."""
    component = masker(store=mappings)
    given = (
        {"documents": [Document(content="Klub Orlik.")]}
        if masker is PolanonDocumentMasker
        else {"query": "Klub Orlik?"}
    )
    with pytest.raises(TypeError, match="list"):
        component.run(**given, known="Klub Orlik")


def test_keys_of_nested_meta_and_members_of_sets_are_masked_and_restored(mappings):
    masker = PolanonDocumentMasker(store=mappings)
    meta = {"signatories": {"Jan Kowalski": "klient"}, "people": {"PESEL 50810112354"}}
    (masked,) = masker.run(documents=[Document(content="Umowa.", meta=meta)])["documents"]
    assert leaks(repr(masked.meta)) == []
    assert list(masked.meta) == ["signatories", "people"]
    (restored,) = PolanonRestorer(store=mappings).run(documents=[masked])["documents"]
    assert restored.meta == meta


class PlainStore:
    """A store without a lock, which Haystack can deep-copy as it copies every input."""

    def __init__(self):
        self.entries = {}

    def get(self, tokens):
        return {token: self.entries[token] for token in tokens if token in self.entries}

    def add(self, entries):
        held = {token: self.entries[token] for token in entries if token in self.entries}
        self.entries.update({t: e for t, e in entries.items() if t not in held})
        return held


def unknown_person(messages):
    """A stand-in model that repeats the token of the person the question asks about."""
    question = messages[-1].text.split("Fragmenty:", 1)[0]
    person = next(token for token in tokens_in(question) if token.startswith("<OSOBA_"))
    return ChatMessage.from_assistant(f"Nie wiem nic o {person}.")


def test_the_question_s_values_reach_the_stream_through_haystack_s_copies(documents):
    """Haystack deep-copies the inputs, so the masker and the callback held two restorers."""
    store = PlainStore()
    index(store, documents)
    shown = []
    stream = PolanonStreamRestorer(store, on_text=shown.append)
    generator = MockChatGenerator(response_fn=unknown_person)
    asking(store, documents, generator).run(
        {
            "mask": {"query": "Czy Piotr Zieliński podpisał?", "stream": stream},
            "llm": {"streaming_callback": stream},
        }
    )
    assert "".join(shown) == "Nie wiem nic o Piotr Zieliński."


def test_the_stream_shows_a_name_as_the_restorer_does(mappings, documents):
    """The stream wrote the question's genitive where the restorer wrote the nominative."""
    index(mappings, documents)
    shown = []
    stream = PolanonStreamRestorer(mappings, on_text=shown.append)
    question = PolanonQueryMasker(store=mappings).run(query=QUESTION, stream=stream)
    person = Pseudonyms(KEY).token("Jan Kowalski", "PERSON")
    stream(StreamingChunk(content=f"{person} podpisał.", finish_reason="stop"))
    restored = PolanonRestorer(store=mappings).run(
        replies=[ChatMessage.from_assistant(f"{person} podpisał.")], mapping=question["mapping"]
    )
    assert "".join(shown) == restored["replies"][0].text == "Jan Kowalski podpisał."


def test_every_part_of_a_reply_is_kept_in_its_order(mappings, documents):
    from haystack.dataclasses import ImageContent, TextContent, ToolCall

    index(mappings, documents)
    person = Pseudonyms(KEY).token("Jan Kowalski", "PERSON")
    image = ImageContent(base64_image="iVBORw0KGgo=", mime_type="image/png")
    call = ToolCall(tool_name="find", arguments={"who": person})
    parts = [TextContent(f"Pierwsza: {person}."), image, call, TextContent("Druga.")]
    reply = dataclasses.replace(ChatMessage.from_assistant("x"), _content=parts)
    (restored,) = PolanonRestorer(store=mappings).run(replies=[reply])["replies"]
    assert restored.texts == ["Pierwsza: Jan Kowalski.", "Druga."]
    assert restored.images == [image]
    assert restored.tool_calls[0].arguments == {"who": "Jan Kowalski"}
    assert [type(part).__name__ for part in restored._content] == [
        "TextContent",
        "ImageContent",
        "ToolCall",
        "TextContent",
    ]


# --- what a field of meta is called ---


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("nazwisko", "Wichrowski"),
        ("client_last_name", "wichrowski"),
        ("imie_i_nazwisko", "Wichrowski Żelisław"),
        ("data_urodzenia", "1985-03-12"),
        ("data_urodzenia", datetime.date(1985, 3, 12)),
        ("birth_date", datetime.datetime(1985, 3, 12)),
        ("klient", {"data_urodzenia": {"value": "1985-03-12"}, "nazwisko": ["Wichrowski"]}),
        ("pesel", 50810112354),
        ("pesel", 2270803624),
        ("numer", 50810112354),
        ("telefon", 601234567),
        ("haslo", "zielony rower\n1985"),
        ("sciezka", Path("/dane/Jan Kowalski 1985-03-12/50810112354.pdf")),
    ],
)
def test_a_value_only_its_field_tells_of_is_masked_in_meta(mappings, field, value):
    masker = PolanonDocumentMasker(store=mappings)
    (masked,) = masker.run(documents=[Document(content="Umowa.", meta={field: value})])["documents"]
    left = repr(masked.meta).casefold()
    for original in ("wichrowski", "50810112354", "2270803624", "601234567", "zielony", "kowalski"):
        assert original not in left
    if not isinstance(value, Path):  # a date in a file's name is no birth date
        assert "1985" not in left
    assert list(masked.meta) == [field]
    (again,) = masker.run(documents=[masked])["documents"]
    assert again.to_dict() == masked.to_dict()
    (restored,) = PolanonRestorer(store=mappings).run(documents=[masked])["documents"]
    if isinstance(value, str | dict | Path):
        assert restored.meta == {field: value}


def test_what_a_field_says_nothing_of_stays_as_it_is(mappings):
    meta = {
        "page_number": 3,
        "year": 1985,
        "score": 0.5,
        "indexed_at": datetime.datetime(2026, 1, 2, 3, 4),
        "nazwisko_length": 7,
        "password_changed_at": "2026-01-02",
        "file": "umowa.txt",
        "ok": True,
        "none": None,
    }
    masker = PolanonDocumentMasker(store=mappings)
    given = Document(content="Umowa.", meta={**meta, "nazwisko": "Wichrowski"})
    (masked,) = masker.run(documents=[given])["documents"]
    assert masked.meta.pop("nazwisko") != "Wichrowski"
    assert masked.meta == meta


def test_a_surname_in_a_field_is_masked_in_the_content_with_the_same_token(mappings):
    masker = PolanonDocumentMasker(store=mappings)
    document = Document(content="Dzwonił Wichrowski.", meta={"nazwisko": "Wichrowski"})
    (masked,) = masker.run(documents=[document])["documents"]
    assert masked.content == f"Dzwonił {masked.meta['nazwisko']}."
    assert "Wichrowski" not in masked.content


def test_a_field_is_not_read_as_the_rest_of_the_content(mappings):
    documents = [
        Document(content="Umowę z dnia pierwszego maja podpisała Anna Nowak", meta={"a": "umowa"}),
        Document(
            content="PESEL 50810112354", meta={"rok": "1985", "ur": {"data_ur": "1985-03-12"}}
        ),
    ]
    masked = PolanonDocumentMasker(store=mappings).run(documents=documents)["documents"]
    assert masked[0].meta == {"a": "umowa"}
    assert masked[1].meta["rok"] == "1985"
    assert masked[1].meta["ur"]["data_ur"].startswith("<DATA_URODZENIA_")


# --- two documents that come out alike ---


def _alike(chosen):
    ids = ({"id": "Jan Kowalski"}, {"id": "Jana Kowalskiego"}) if chosen else ({}, {})
    return [
        Document(content="Dzwonił Jan Kowalski.", **ids[0]),
        Document(content="Dzwonił Jana Kowalskiego.", **ids[1]),
    ]


@pytest.mark.parametrize("chosen", [False, True])
def test_two_documents_that_come_out_alike_are_both_stored(mappings, documents, chosen):
    from haystack.document_stores.types import DuplicatePolicy

    masker = PolanonDocumentMasker(store=mappings)
    once = masker.run(documents=_alike(chosen))["documents"]
    documents.write_documents(once, policy=DuplicatePolicy.OVERWRITE)
    assert documents.count_documents() == 2
    assert not any("Kowalsk" in document.id for document in once)
    # The same two in another order, and the ones it wrote, all of them or one, keep their ids.
    turned = masker.run(documents=_alike(chosen)[::-1])["documents"]
    assert [document.id for document in turned[::-1]] == [document.id for document in once]
    for given in (once, once[:1], once[1:]):
        again = masker.run(documents=given)["documents"]
        assert [document.id for document in again] == [document.id for document in given]
    twice = masker.run(documents=[_alike(chosen)[1]] * 2)["documents"]  # one document, one id
    assert twice[0].id == twice[1].id


@pytest.mark.parametrize("kind", ["decimal", "bytes", "numpy", "text without its zero"])
def test_a150_a_pesel_of_another_type_in_meta_is_masked(mappings, kind):
    import decimal

    value = {
        "decimal": decimal.Decimal("50810112354"),
        "bytes": b"50810112354",
        "text without its zero": "2270803624",
    }.get(kind)
    if value is None:
        value = pytest.importorskip("numpy").int64(50810112354)
    meta = {"pesel": value, "strona": decimal.Decimal("7"), "ulamek": decimal.Decimal("0.5")}
    masker = PolanonDocumentMasker(store=mappings)
    found = masker.run([Document(content="Notatka", meta=meta)])["documents"][0].meta
    text = found["pesel"].decode() if kind == "bytes" else found["pesel"]
    assert [text] == list(tokens_in(text))
    assert text.startswith("<PESEL_")
    assert (found["strona"], found["ulamek"]) == (meta["strona"], meta["ulamek"])


def _meta_after(mappings, meta):
    masker = PolanonDocumentMasker(store=mappings)
    return masker.run([Document(content="Notatka", meta=meta)])["documents"][0].meta


@pytest.mark.parametrize(
    "value",
    [
        lambda np: np.array(["Klient: Żółw", "PESEL 44051401359"]),
        lambda np: np.array([44051401359]),
        lambda np: bytearray(b"PESEL 44051401359"),
        lambda np: memoryview(b"PESEL 44051401359"),
        lambda np: "Hasło: Żółć2026! PESEL 44051401359".encode("cp1250"),
        lambda np: {44051401359: "x"},
        lambda np: [np.array([["PESEL 44051401359"]])],
    ],
)
def test_a174_values_a_loader_of_tables_leaves_in_meta_are_masked(mappings, value):
    np = pytest.importorskip("numpy")
    held = _meta_after(mappings, {"dane": value(np)})["dane"]
    if isinstance(held, bytearray | memoryview):
        held = bytes(held)
    assert "44051401359" not in repr(held)


@pytest.mark.parametrize("unit", ["D", "s", "ns"])
def test_a174_a_birth_date_of_numpy_is_masked(mappings, unit):
    np = pytest.importorskip("numpy")
    meta = _meta_after(mappings, {"data_urodzenia": np.datetime64("1985-03-12", unit)})
    assert "1985" not in str(meta["data_urodzenia"])


def test_a174_what_is_no_text_stays(mappings):
    picture = b"\x89PNG\r\n\x1a\n\x00\x01\x02"
    meta = _meta_after(mappings, {"obraz": picture, "strony": {1: "b"}})
    assert meta["obraz"] == picture
    assert meta["strony"] == {1: "b"}


def test_a360_the_id_of_a_customer_in_meta_is_masked_and_an_order_s_is_not(mappings, documents):
    meta = {
        "customer": {"id": 88120034},
        "customers": [{"id": 88120035}],
        "order": {"id": 71120034},
    }
    index(mappings, documents, docs=[Document(content="Pismo.", meta=meta)])
    (stored,) = documents.filter_documents()
    assert "8812003" not in json.dumps(stored.meta)
    assert stored.meta["order"] == {"id": 71120034}
