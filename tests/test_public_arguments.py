"""R51: what the public calls do with a wrong argument, and that one thing has one name in them.

A wrong argument is refused where it is given, by the name of the parameter, and quotes no value.
The worst of them used to pass: a switch that was never read, a check that looked for nothing.
"""

import asyncio
import datetime
import decimal
import inspect
import os
import re
from pathlib import Path

import pytest

import polanon
from polanon import (
    Allowlist,
    Anonymizer,
    InMemoryMappingStore,
    MaskedTurn,
    MockJudge,
    Pseudonyms,
    Span,
    StreamRestorer,
    default_guards,
    docs,
    keyfile,
    leaked_tokens,
    mask,
    mask_known_values,
    merge_spans,
    ner_available,
    policy,
    report,
    stored_mapping,
    sweep,
    token_for,
    token_instructions,
    tokens_in,
)
from polanon.docs import extract_text, mask_file, mask_files, masked_name

VALUE = "Wichrowski"
MAPPING = {"<OSOBA_1>": "Jan Kowalski", "<PESEL_1>": "50810112354"}
RULES = Anonymizer(default_guards(with_ner=False))
KEYED = Anonymizer(RULES.guards, pseudonyms=Pseudonyms(os.urandom(32)))
STORE = InMemoryMappingStore()


class Message:
    """What a provider's client returns: an object, not JSON."""

    def __init__(self, content):
        self.content = content


# ---------- a check that looks at nothing says so ----------


@pytest.mark.parametrize(
    "unread",
    [
        Message("Jan Kowalski"),
        decimal.Decimal("50810112354"),
        datetime.date(1950, 1, 1),
        {"a": 1}.values(),
        (text for text in ["Jan Kowalski"]),
    ],
    ids=lambda value: type(value).__name__,
)
def test_a_leak_check_refuses_what_it_cannot_read(unread):
    for payload in (unread, [unread], {"messages": [{"content": unread}]}):
        with pytest.raises(TypeError, match=type(unread).__name__) as error:
            leaked_tokens(payload, MAPPING)
        assert "Kowalski" not in str(error.value)
        assert "5081" not in str(error.value)


def test_a_leak_check_reads_an_object_through_default():
    assert leaked_tokens([Message("Jan Kowalski")], MAPPING, default=vars) == ["<OSOBA_1>"]
    assert leaked_tokens({"x": decimal.Decimal("50810112354")}, MAPPING, default=str) == [
        "<PESEL_1>"
    ]
    assert leaked_tokens({"on": datetime.date(2020, 1, 2)}, MAPPING, default=str) == []
    with pytest.raises(TypeError, match="default returned the date it was given"):
        leaked_tokens(datetime.date(2020, 1, 2), MAPPING, default=lambda value: value)


def test_a_leak_check_takes_every_payload_of_json_as_before():
    clean = {"a": None, "b": True, "c": [1, 2.5, "tekst"], "d": ("x", {"y"}), "e": b"bajty"}
    assert leaked_tokens(clean, MAPPING) == []
    assert leaked_tokens({**clean, "f": "Jan Kowalski"}, MAPPING) == ["<OSOBA_1>"]


def test_a_sweep_refuses_types_and_modes_nothing_would_find():
    text = "Anna Wichura, PESEL 50810112354"
    with pytest.raises(ValueError, match="'PESEL' for 'PESLE'"):
        sweep(text, {}, RULES.guards, {"PESLE"})
    with pytest.raises(ValueError, match="not a single string"):
        sweep(text, {}, RULES.guards, "PESEL")
    with pytest.raises(ValueError, match="institutions"):
        sweep(text, {}, RULES.guards, {"PESEL"}, institutions="maskd")
    with pytest.raises(TypeError, match="call it, default_guards"):
        sweep(text, {}, default_guards, {"PESEL"})
    for enabled in ({"PESEL"}, frozenset({"PESEL"}), ["PESEL"]):
        assert [one.entity_type for one in sweep(text, {}, RULES.guards, enabled).new_spans] == [
            "PESEL"
        ]


def test_a_sweep_without_guards_still_checks_the_tokens_alone():
    assert sweep("<OSOBA_9>", {}, [], {"KOD_PROJEKTU"}).unknown_tokens == ["<OSOBA_9>"]


@pytest.mark.parametrize("wrong", ["OSOBA", "person", " PERSON "])
def test_a_stable_token_is_not_made_under_a_label(wrong):
    """Another token came back, and a search for it found no passage to delete."""
    with pytest.raises(ValueError, match="'PERSON'"):
        KEYED.pseudonyms.token("Jan Kowalski", wrong)
    assert KEYED.pseudonyms.token("Jan Kowalski", "KOD_PROJEKTU").startswith("<KOD_PROJEKTU_")


# ---------- switches ----------

SWITCHES = {
    "with_ner": lambda on: default_guards(with_ner=on),
    "with_ner of mask": lambda on: mask("tekst", with_ner=on),
    "arbiter": lambda on: default_guards(with_ner=False, arbiter=on),
    "plain_input": lambda on: RULES.turn(plain_input=on),
    "as_held": lambda on: RULES.turn(mapping=MAPPING).restore("<OSOBA_1>", as_held=on),
    "lookup": lambda on: KEYED.mask_query("tekst", STORE, lookup=on),
    "lookup of index_chunks": lambda on: KEYED.index_chunks(["tekst"], STORE, lookup=on),
    "originals": lambda on: report.replacement_report(MAPPING).to_csv(originals=on),
    "originals of to_json": lambda on: report.replacement_report(MAPPING).to_json(originals=on),
}


@pytest.mark.parametrize("name", SWITCHES)
@pytest.mark.parametrize(
    ("wrong", "says"),
    [
        (None, "was the setting"),
        ("false", "'false' too, would count as True"),
        (ner_available, r"call it, ner_available\(\)"),
        ([], "not list"),
    ],
    ids=["None", "text", "function", "list"],
)
def test_a_switch_is_on_or_off(name, wrong, says):
    with pytest.raises(TypeError, match=f"{name.split()[0]} is True or False.*{says}"):
        SWITCHES[name](wrong)


@pytest.mark.parametrize("name", [name for name in SWITCHES if name != "arbiter"])
def test_a_switch_takes_zero_as_before(name):
    SWITCHES[name](0)


# ---------- every other argument ----------

TEXTS = {
    "anonymize": lambda v: asyncio.run(
        polanon.anonymize(v, enabled=set(), guards=[], judge=None, existing_mapping={})
    ),
    "mask_known_values": lambda v: mask_known_values(v, MAPPING),
    "stored_mapping": lambda v: stored_mapping(STORE, v),
    "tokens_in": tokens_in,
    "unknown_tokens": lambda v: RULES.turn().unknown_tokens(v),
    "allows": lambda v: Allowlist(["Zorza"]).allows(v),
    "report": lambda v: report.replacement_report(MAPPING, v or 0),
    "merge_spans": lambda v: merge_spans([Span(0, 3, "PERSON")], v or 0),
    "token": lambda v: KEYED.pseudonyms.token(v, "PERSON"),
    "fingerprint": lambda v: KEYED.pseudonyms.fingerprint(v, "PERSON"),
    "entity_type_for_token": policy.entity_type_for_token,
    "entity_type_named": policy.entity_type_named,
    "token_instructions": token_instructions,
}
PATHS = {
    "src": lambda v: RULES.mask_file(v, "kopia.txt"),
    "dst": lambda v: mask_file("notatka.txt", v, RULES),
    "out_dir": lambda v: RULES.mask_files([], v),
    "each of the files": lambda v: mask_files([v], "kopie", RULES),
    "path": extract_text,
    "path, masked_name": masked_name,
    "path, save": lambda v: report.replacement_report(MAPPING).save(v),
    "path, save_mapping": lambda v: keyfile.save_mapping(MAPPING, v, "zielony rower na strychu"),
    "path, load_mapping": lambda v: keyfile.load_mapping(v, "zielony rower na strychu"),
    "fastpdn_dir": lambda v: polanon._require_arbiter(v),
}
#: What Python says of a wrong type found out deep inside, without the name of the argument.
FROM_INSIDE = re.compile(
    r"has no attribute|object is not|not iterable|expected str|not subscriptable|unhashable"
    r"|sequence item|bytes-like|not supported between|__fspath__"
)


@pytest.mark.parametrize("wrong", [None, 5, VALUE.encode(), [VALUE], object()], ids=repr)
@pytest.mark.parametrize("call", TEXTS)
def test_a_text_is_a_str(call, wrong):
    with pytest.raises(TypeError) as error:
        TEXTS[call](wrong)
    assert not FROM_INSIDE.search(str(error.value)), error.value
    assert VALUE not in str(error.value)


@pytest.mark.parametrize("wrong", [None, 5, VALUE.encode(), [VALUE]], ids=repr)
@pytest.mark.parametrize("name", PATHS)
def test_a_path_is_a_str_or_a_path(name, wrong, monkeypatch):
    if name == "fastpdn_dir":
        monkeypatch.setattr("importlib.util.find_spec", lambda package: package)
        wrong = 5 if wrong is None else wrong  # None is the default directory
    parameter = name.partition(",")[0]
    with pytest.raises(TypeError, match=f"{parameter} is a path, a str or a Path") as e:
        PATHS[name](wrong)
    assert VALUE not in str(e.value)


@pytest.mark.parametrize(
    ("call", "says"),
    [
        (lambda: RULES.mask_chunks({"a": VALUE}), r"list\(chunks.values\(\)\)"),
        (lambda: RULES.mask_chunks(None), "chunks is a list of passages"),
        (lambda: tokens_in(["<OSOBA_1>"]), r"tokens_in\(\*passages\)"),
        (lambda: RULES.turn().mask_messages(None), "mask_messages takes a list of messages"),
        (lambda: RULES.turn().mask_each(None), "mask_each takes a list of messages"),
        (
            lambda: RULES.turn().mask_messages([{"role": "assistant", "tool_calls": 5}]),
            "tool_calls of a message are a list",
        ),
        (lambda: RULES.turn().mask_around_files(None), "a content block is a dictionary"),
        (lambda: RULES.turn().mask_data([], default="str"), "default is a function"),
        (lambda: leaked_tokens([], MAPPING, default="str"), "default is a function"),
        (lambda: StreamRestorer(MAPPING, escape="json"), "escape is a function"),
        (lambda: MaskedTurn(default_guards(with_ner=False)), "a MaskedTurn takes an Anonymizer"),
        (lambda: default_guards(spacy_model=None), "spacy_model is the name of a model"),
        (lambda: Anonymizer([], enabled=5), "enabled takes a set of entity types"),
        (lambda: Anonymizer([], allowlist=Allowlist), "allowlist takes a list of names"),
        (lambda: Anonymizer([], pseudonyms=Pseudonyms), "pass Pseudonyms"),
        (lambda: Allowlist(None), "an Allowlist takes a list of names"),
        (lambda: Pseudonyms(os.urandom(32), collisions=STORE), "pass store.collisions"),
        (lambda: KEYED.pseudonyms.token(VALUE, None), "the type of a stable token is a str"),
        (lambda: merge_spans(None), "merge_spans takes a list of Span"),
        (lambda: merge_spans([(0, 3)]), "merge_spans takes a list of Span, not of tuple"),
        (lambda: token_for("PERSON", "1"), "token_for takes an entity type and a number"),
        (lambda: mask_files(5, "kopie", RULES), "mask_files takes a list of files"),
        (lambda: extract_text("notatka.txt", max_chars="5"), "max_chars is a number"),
        (lambda: keyfile.password_weakness(None), "the password is text or bytes"),
        (lambda: MockJudge(["notariusz"]), "phrases is a dict"),
    ],
)
def test_a_slip_is_told_by_name(call, says):
    with pytest.raises(TypeError, match=says) as error:
        call()
    assert VALUE not in str(error.value)


def test_a_limit_below_zero_and_an_unknown_format_are_refused(tmp_path):
    note = tmp_path / "notatka.txt"
    note.write_text("abcdef")
    with pytest.raises(ValueError, match="zero or more"):
        extract_text(note, max_chars=-1)  # gave "abcde" and a mark that the rest was cut
    with pytest.raises(ValueError, match="'txt' or 'docx'"):
        masked_name("umowa.pdf", "odt")
    assert masked_name("umowa.pdf") == masked_name(Path("umowa.pdf")) == "umowa.txt"


def test_a_model_directory_may_be_a_path(tmp_path):
    assert ner_available(tmp_path) is ner_available(str(tmp_path)) is False


def test_a_judge_is_not_built_from_a_setting_that_is_not_there():
    """With a model of None every review failed, and each text went on masked by stage 1 alone."""
    pytest.importorskip("httpx")
    from polanon.judge import OllamaJudge, RemoteJudge

    settings = {"base_url": "https://sedzia.example/v1", "api_key": "klucz", "model": "m"}
    for name in settings:
        with pytest.raises(TypeError, match=f"{name} is a str, not NoneType.*was the setting"):
            RemoteJudge(**{**settings, name: None})
    with pytest.raises(TypeError, match="model is a str"):
        OllamaJudge(model=None)


def test_the_gateway_refuses_a_setting_no_field_takes():
    pytest.importorskip("httpx")
    from polanon.gateway.app import GatewayConfig

    for given, here in {"raise": "refuse", "keep": "pass"}.items():
        with pytest.raises(ValueError, match=f"a turn's '{given}' is '{here}' here"):
            GatewayConfig(unsupported=given)
    with pytest.raises(ValueError, match="'refuse', 'drop' or 'pass', not 'refused'"):
        GatewayConfig(unsupported="refused")
    with pytest.raises(TypeError, match="pii_map is True or False"):
        GatewayConfig(pii_map="false")
    for name in ("max_body", "max_calls", "timeout", "request_timeout"):
        with pytest.raises(TypeError, match=f"{name} is a number, not str"):
            GatewayConfig(**{name: "5"})
    for name in ("cors_origins", "pass_headers"):
        with pytest.raises(ValueError, match=f"{name} is a tuple"):
            GatewayConfig(**{name: None})
    for name in ("upstream", "upstream_key", "gateway_key"):
        with pytest.raises(TypeError, match=f"{name} is a str or None") as error:
            GatewayConfig(**{name: VALUE.encode()})
        assert VALUE not in str(error.value)
    assert GatewayConfig(timeout=None, max_body=1e6, unsupported="drop").timeout is None


def test_a_turn_told_the_gateways_word_names_its_own():
    for given, here in {"refuse": "raise", "pass": "keep"}.items():
        with pytest.raises(ValueError, match=f"the gateway's '{given}' is '{here}' here"):
            RULES.turn(unknown_blocks=given)


# ---------- one name for one thing ----------


def public_calls():
    """Every public function and method, by its name."""
    for module in (polanon, docs, keyfile, report):
        for name, value in inspect.getmembers(module):
            listed = getattr(module, "__all__", None)
            its_own = getattr(value, "__module__", None) == module.__name__
            if name.startswith("_") or not (its_own if listed is None else name in listed):
                continue
            if inspect.isfunction(value) and value.__module__.startswith("polanon"):
                yield name, value
            elif inspect.isclass(value) and value.__module__.startswith("polanon"):
                for method, _ in inspect.getmembers(value, inspect.isfunction):
                    if not method.startswith("_") and method in vars(value):
                        yield f"{name}.{method}", getattr(value, method)


def test_a_mapping_and_a_text_have_one_name():
    """The exceptions say which text is meant: `sweep` wants the answer once it is restored."""
    texts = {"text", "restored_text", "masked_text"}
    calls = dict(public_calls())
    assert {"Anonymizer.anonymize", "MaskedTurn.mask_messages", "mask_file"} <= set(calls)
    for name, call in calls.items():
        for parameter in inspect.signature(call).parameters.values():
            kind = str(parameter.annotation).replace("collections.abc.", "")
            if parameter.name == "neutral_names":  # a copy's name -> its original's, no token
                continue
            if kind.removesuffix(" | None") == "Mapping[str, str]":
                assert parameter.name == "mapping", name
            if parameter.name == "mapping":
                assert kind.removesuffix(" | None") == "Mapping[str, str]", name
            if parameter.name.endswith("text"):
                assert parameter.name in texts, name


@pytest.mark.parametrize(
    ("one", "other"),
    [
        (Anonymizer.anonymize, Anonymizer.anonymize_sync),
        (Anonymizer.turn, MaskedTurn.__init__),
        (Anonymizer.mask_file, mask_file),
        (Anonymizer.mask_files, mask_files),
        (Anonymizer.restore, polanon.restore),
        (Anonymizer.restore_file, docs.restore_file),
        (Anonymizer.stream_restorer, StreamRestorer.__init__),
        (Anonymizer.sweep, sweep),
        (Anonymizer.index_chunks, polanon.index.index_chunks),
        (Anonymizer.mask_query, polanon.index.mask_query),
        (Anonymizer.mask_chunks, polanon.index.mask_chunks),
    ],
    ids=lambda call: call.__qualname__,
)
def test_two_ways_to_one_thing_take_the_same_arguments(one, other):
    """The function takes the anonymizer, or what of it the call needs; the rest is the same."""
    of_the_anonymizer = {"self", "anonymizer", "guards", "enabled", "allowlist", "institutions"}

    def taken(call):
        return [
            (name, parameter.kind, parameter.default)
            for name, parameter in inspect.signature(call).parameters.items()
            if name not in of_the_anonymizer
        ]

    assert taken(one) == taken(other)
