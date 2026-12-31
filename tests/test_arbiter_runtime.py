"""FastPDN's runtime on the real onnxruntime and tokenizers, with a model of a few bytes.

The other tests of the arbiter stand in for both packages, so a release of either that no longer
has what polanon calls went unnoticed: tokenizers 1.0 lost ``enable_truncation``, and the first
text of a fresh install failed. Here a directory as ``python -m polanon.fastpdn`` writes it is made
on the spot, without torch, the network or FastPDN: a tokenizer of six words, and a network that
looks up each word's label in a table.
"""

import json
import struct
import sys
import types
from pathlib import Path

import pytest

pytest.importorskip("onnxruntime")
tokenizers = pytest.importorskip("tokenizers")

from polanon import fastpdn as export_command  # noqa: E402
from polanon import ner_available  # noqa: E402
from polanon.guards import _fastpdn as fp  # noqa: E402
from polanon.guards.arbiter import ArbiterGuard  # noqa: E402

WORDS = ["[UNK]", "[PAD]", "Jan", "Kowalski", "mieszka", "Gdynia"]
LABELS = ["O", "B-nam_liv_person", "I-nam_liv_person", "B-nam_loc_gpe_city"]
#: The label of each word, in the order of WORDS.
LABEL_OF_WORD = [0, 0, 1, 2, 0, 3]


def _field(number: int, value: int | bytes | str) -> bytes:
    """One field of a protobuf message, the format of an ONNX file; every number here is < 128."""
    if isinstance(value, int):
        return bytes([number << 3, value])
    data = value.encode() if isinstance(value, str) else value
    assert len(data) < 1 << 14
    length = [len(data)] if len(data) < 128 else [len(data) & 127 | 128, len(data) >> 7]
    return bytes([number << 3 | 2, *length]) + data


def _onnx_model() -> bytes:
    """``logits = Gather(table, input_ids)``, with the inputs and the output of the export."""
    float32, int64 = 1, 7

    def tensor_info(name: str, kind: int, axes: list[str]) -> bytes:
        shape = b"".join(_field(1, _field(2, axis)) for axis in axes)
        return _field(1, name) + _field(2, _field(1, _field(1, kind) + _field(2, shape)))

    rows = [[5.0 if i == label else 0.0 for i in range(len(LABELS))] for label in LABEL_OF_WORD]
    values = [value for row in rows for value in row]
    table = (
        _field(1, len(rows))
        + _field(1, len(LABELS))
        + _field(2, float32)
        + _field(8, "table")
        + _field(9, struct.pack(f"<{len(values)}f", *values))
    )
    node = _field(1, "table") + _field(1, "input_ids") + _field(2, "logits") + _field(4, "Gather")
    graph = (
        _field(1, node)
        + _field(2, "labels")
        + _field(5, table)
        + _field(11, tensor_info("input_ids", int64, ["batch", "tokens"]))
        + _field(11, tensor_info("attention_mask", int64, ["batch", "tokens"]))
        + _field(12, tensor_info("logits", float32, ["batch", "tokens", "labels"]))
    )
    return _field(1, 8) + _field(7, graph) + _field(8, _field(2, 17))


@pytest.fixture
def exported(tmp_path):
    tokenizer = tokenizers.Tokenizer(
        tokenizers.models.WordLevel({word: i for i, word in enumerate(WORDS)}, unk_token="[UNK]")
    )
    tokenizer.pre_tokenizer = tokenizers.pre_tokenizers.Whitespace()
    tokenizer.save(str(tmp_path / fp.TOKENIZER_FILE))
    (tmp_path / fp.MODEL_FILE).write_bytes(_onnx_model())
    config = {
        "format": fp.FORMAT,
        "labels": LABELS,
        "max_length": 8,
        "stride": 2,
        "unknown_id": 0,
        "pad_id": 1,
        "pad_token": "[PAD]",
        "subword_prefix": None,
    }
    (tmp_path / fp.CONFIG_FILE).write_text(json.dumps(config), encoding="utf-8")
    return tmp_path


def _found(model, text):
    return [(text[e.start : e.end], e.group) for e in model.entities(text)]


def test_an_exported_directory_is_loaded_and_read_by_the_real_packages(exported):
    model = fp.FastPDN(exported, threads=1)
    assert _found(model, "Jan Kowalski mieszka tutaj Gdynia") == [
        ("Jan Kowalski", "nam_liv_person"),
        ("Gdynia", "nam_loc_gpe_city"),
    ]


def test_a_text_longer_than_the_model_reads_is_cut_into_chunks_and_read_to_its_end(exported):
    model = fp.FastPDN(exported)
    text = "Jan Kowalski mieszka Gdynia " * 5
    assert (
        _found(model, text)
        == [
            ("Jan Kowalski", "nam_liv_person"),
            ("Gdynia", "nam_loc_gpe_city"),
        ]
        * 5
    )


def test_a_vocabulary_whose_later_pieces_are_marked_is_read_by_the_real_packages(exported):
    """ "Janek" is "Jan" and "##ek", and a word the vocabulary lacks is one token of its length."""
    words = ["[UNK]", "[PAD]", "Jan", "##ek", "mieszka", "Gdynia"]
    tokenizer = tokenizers.Tokenizer(
        tokenizers.models.WordPiece(
            {word: i for i, word in enumerate(words)},
            unk_token="[UNK]",
            continuing_subword_prefix="##",
        )
    )
    tokenizer.pre_tokenizer = tokenizers.pre_tokenizers.Whitespace()
    tokenizer.save(str(exported / fp.TOKENIZER_FILE))
    config = json.loads((exported / fp.CONFIG_FILE).read_text(encoding="utf-8"))
    (exported / fp.CONFIG_FILE).write_text(
        json.dumps({**config, "subword_prefix": "##"}), encoding="utf-8"
    )
    assert _found(fp.FastPDN(exported), "Janek mieszka gdzieś, Gdynia") == [
        ("Janek", "nam_liv_person"),
        ("Gdynia", "nam_loc_gpe_city"),
    ]
    text = "Janek mieszka nigdzie Gdynia Janek mieszka gdzieś, hen, Gdynia"
    assert (
        _found(fp.FastPDN(exported), text)
        == [
            ("Janek", "nam_liv_person"),
            ("Gdynia", "nam_loc_gpe_city"),
        ]
        * 2
    )


class _TheTokenizer:
    """What the export asks of a tokenizer of transformers, around one of tokenizers' own."""

    model_max_length = 512
    unk_token_id, pad_token_id, pad_token = 0, 1, "[PAD]"

    def __init__(self, backend):
        self.backend_tokenizer = backend

    def __call__(self, text, return_tensors):
        assert return_tensors == "pt"
        return {"input_ids": [[2, 3]], "attention_mask": [[1, 1]]}


@pytest.fixture
def tools(monkeypatch, exported):
    """Stand-ins for torch and transformers: nothing is downloaded, and the network is ours.

    What the original model reads in a sentence is `read`, which a test may change.
    """
    backend = tokenizers.Tokenizer.from_file(str(exported / fp.TOKENIZER_FILE))
    asked = []

    class Model:
        config = types.SimpleNamespace(id2label=dict(enumerate(LABELS)))

        def eval(self):
            return self

        def __call__(self, input_ids, attention_mask):
            return types.SimpleNamespace(logits=(input_ids, attention_mask))

    def loaded(what):
        def from_pretrained(source, revision):
            asked.append((source, revision))
            return what

        return types.SimpleNamespace(from_pretrained=from_pretrained)

    def read(sentence):
        at = sentence.find("Jan Kowalski")
        return [] if at < 0 else [{"start": at, "end": at + 12, "entity_group": "nam_liv_person"}]

    def write_onnx(network, sample, path, *, input_names, output_names, **_):
        # The network is traced with the sample, and gives its logits alone.
        assert network.forward(*sample) == sample
        assert (input_names, output_names) == (["input_ids", "attention_mask"], ["logits"])
        Path(path).write_bytes(_onnx_model())

    torch = types.ModuleType("torch")
    torch.nn = types.SimpleNamespace(Module=type("Module", (), {}))
    torch.onnx = types.SimpleNamespace(export=write_onnx)
    transformers = types.ModuleType("transformers")
    tokenizer = _TheTokenizer(backend)
    transformers.AutoTokenizer = loaded(tokenizer)
    transformers.AutoModelForTokenClassification = loaded(Model())
    transformers.pipeline = lambda *_, **__: lambda sentence: made.read(sentence)
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    made = types.SimpleNamespace(read=read, asked=asked, tokenizer=tokenizer)
    return made


def test_the_export_writes_what_the_arbiter_reads_with_the_licence_beside_it(
    tools, tmp_path, capsys
):
    where = tmp_path / "nowy" / "fastpdn"
    assert export_command.main(["--dir", str(where), "--revision", "abc123"]) == 0
    assert str(where) in capsys.readouterr().out
    assert set(tools.asked) == {("clarin-pl/FastPDN", "abc123")}

    assert fp.missing_files(where) == []
    assert _found(fp.FastPDN(where), "Jan Kowalski mieszka Gdynia") == [
        ("Jan Kowalski", "nam_liv_person"),
        ("Gdynia", "nam_loc_gpe_city"),
    ]
    config = json.loads((where / fp.CONFIG_FILE).read_text(encoding="utf-8"))
    assert config["labels"] == LABELS
    assert (config["max_length"], config["unknown_id"], config["pad_id"]) == (512, 0, 1)
    assert config["subword_prefix"] is None
    notice = (where / "NOTICE.txt").read_text(encoding="utf-8")
    assert "CC-BY-4.0" in notice
    assert "abc123" in notice


def test_the_export_keeps_the_mark_of_a_word_s_later_pieces(tools, tmp_path):
    """Without it the pieces "Kowal" and "##ski" would be read as two words."""
    tools.tokenizer.backend_tokenizer.model = tokenizers.models.WordPiece(
        {word: i for i, word in enumerate(WORDS)},
        unk_token="[UNK]",
        continuing_subword_prefix="##",
    )
    assert export_command.main(["--dir", str(tmp_path)]) == 0
    assert (
        json.loads((tmp_path / fp.CONFIG_FILE).read_text(encoding="utf-8"))["subword_prefix"]
        == "##"
    )


def test_an_export_that_reads_otherwise_than_the_original_is_refused(tools, tmp_path, capsys):
    tools.read = lambda sentence: [{"start": 0, "end": 3, "entity_group": "nam_org_company"}]
    assert export_command.main(["--dir", str(tmp_path)]) == 1
    assert "reads a check sentence otherwise" in capsys.readouterr().err


@pytest.mark.slow
def test_the_arbiter_loads_the_export_once_on_its_first_text(exported):
    if not ner_available():
        pytest.skip("pl_core_news_md is not installed")
    guard = ArbiterGuard(exported, threads=1)
    assert guard._fastpdn is None
    text = "Jan Kowalski mieszka tutaj od wczoraj, a pracuje w dziale umów."
    found = guard.detect(text, {"PERSON"})
    assert "Jan Kowalski" in {text[span.start : span.end] for span in found}
    loaded = guard._fastpdn
    assert isinstance(loaded, fp.FastPDN)
    guard.detect(f"{text} Do jutra.", {"PERSON"})
    assert guard._fastpdn is loaded
