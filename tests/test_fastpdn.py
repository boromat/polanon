"""FastPDN's runtime: the same entities as the Hugging Face pipeline the arbiter was fitted with.

These tests need neither onnxruntime nor the model. The pipeline's own steps are checked on made-up
tokens and scores; reading a whole text, with a tokenizer and a session that stand in for the
real ones. That the runtime returns what the pipeline returns on real texts was checked on 3,140
of the benchmarks' texts, long ones among them, with no difference.

`tokenizers` from 1.0 on returns the ids of a text and nothing else, so the chunks and the places
of the tokens are worked out in the runtime. That they are what `tokenizers` 0.23.3 returns was
checked with FastPDN's tokenizer on the 13,613 texts of OpenPII's validation split and KPWr's
test part, on long texts of up to 14 chunks, on texts of every length around the chunks' edges
and on every code point between two words and inside one, with no difference.
"""

import json
import re
import sys
import threading
import types

import pytest

from polanon import fastpdn as export_command
from polanon.guards import _fastpdn as fp
from polanon.guards._fastpdn import Entity, FastPDN, entities_of, missing_files, overlapping, pieces

LABELS = ["O", "B-nam_liv_person", "I-nam_liv_person", "B-nam_loc_gpe_city", "I-nam_loc_gpe_city"]


def one_hot(label, score=0.9):
    row = [0.01] * len(LABELS)
    row[LABELS.index(label)] = score
    return row


def test_special_tokens_are_left_out_and_a_piece_after_no_space_goes_on_its_word():
    text = "Jan Kowalski"
    found = pieces(
        text,
        ids=[0, 10, 11, 12, 2],
        offsets=[(0, 0), (0, 3), (4, 8), (8, 12), (0, 0)],
        special=[1, 0, 0, 0, 1],
        scores=[None, "a", "b", "c", None],
        token_of=lambda _id: "",
        unknown_id=3,
        subword_prefix=None,
    )
    assert [(p.start, p.end, p.is_subword) for p in found] == [
        (0, 3, False),
        (4, 8, False),
        (8, 12, True),
    ]


def test_an_unknown_token_starts_a_word_and_a_prefix_marks_the_pieces_where_there_is_one():
    text = "ab"
    unknown = pieces(
        text,
        [3, 3],
        [(0, 1), (1, 2)],
        [0, 0],
        ["x", "y"],
        token_of=str,
        unknown_id=3,
        subword_prefix=None,
    )
    assert [p.is_subword for p in unknown] == [False, False]
    marked = pieces(
        "Kowalski",
        [1, 2],
        [(0, 4), (4, 8)],
        [0, 0],
        ["x", "y"],
        token_of={1: "Kowa", 2: "##lski"}.get,
        unknown_id=3,
        subword_prefix="##",
    )
    assert [p.is_subword for p in marked] == [False, True]


def piece(start, end, label, subword=False, score=0.9):
    return fp._Piece(start, end, one_hot(label, score), subword)


def test_a_word_takes_its_first_piece_s_label_and_neighbours_of_one_category_join():
    found = [
        piece(0, 3, "B-nam_liv_person"),
        piece(4, 8, "I-nam_liv_person"),
        piece(8, 12, "B-nam_loc_gpe_city", subword=True),  # a piece inside "Kowalski"
        piece(13, 14, "O"),
        piece(15, 21, "B-nam_loc_gpe_city", score=0.7),
    ]
    assert entities_of(found, LABELS) == [
        Entity(0, 12, "nam_liv_person", 0.9),
        Entity(15, 21, "nam_loc_gpe_city", 0.7),
    ]


def test_two_beginnings_of_one_category_stay_two_entities():
    found = [piece(0, 3, "B-nam_liv_person"), piece(4, 7, "B-nam_liv_person")]
    assert [(e.start, e.end) for e in entities_of(found, LABELS)] == [(0, 3), (4, 7)]


def test_of_what_two_chunks_both_found_the_longer_or_the_surer_stays():
    found = [
        Entity(0, 5, "nam_liv_person", 0.9),
        Entity(2, 9, "nam_liv_person", 0.5),
        Entity(20, 25, "nam_loc_gpe_city", 0.6),
        Entity(20, 25, "nam_loc_gpe_city", 0.8),
        Entity(30, 32, "nam_liv_person", 0.9),
    ]
    assert overlapping(found) == [found[1], found[3], found[4]]
    assert overlapping([]) == []


def test_a_directory_without_the_export_says_which_files_are_missing(tmp_path):
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    assert missing_files(tmp_path) == ["model.onnx", "tokenizer.json"]
    with pytest.raises(
        RuntimeError, match=r"missing model\.onnx, tokenizer\.json.*python -m polanon\.fastpdn"
    ):
        FastPDN(tmp_path)


def test_a_long_text_is_cut_where_the_older_tokenizers_cut_it():
    # 510 tokens beside the two that frame a text, 128 of them shared with the chunk before.
    assert fp.windows(0, 510, 128) == [(0, 0)]
    assert fp.windows(510, 510, 128) == [(0, 510)]
    assert fp.windows(511, 510, 128) == [(0, 510), (382, 511)]
    assert fp.windows(892, 510, 128) == [(0, 510), (382, 892)]
    assert fp.windows(893, 510, 128) == [(0, 510), (382, 892), (764, 893)]
    assert fp.windows(7, 4, 0) == [(0, 4), (4, 7)]


#: A vocabulary in the manner of FastPDN's: a piece that ends a word says so.
PIECES = ["<s>", "<pad>", "</s>", "<unk>", "Jan</w>", "Kowal", "ski</w>", "z</w>", "Gdy", "ni</w>"]
PIECES += [",</w>", "w</w>"]
FRAME, PAD, UNKNOWN = (0, 2), 1, 3
DROPPED = "\u200b"


def read(text):
    """A small tokenizer in the manner of FastPDN's: (id, start, end) of each token of `text`.

    Words end at a space, a comma is a word of its own, a zero-width space is dropped, a
    character no piece has is the unknown token, and so is that token's name written in the text.
    """
    found = []
    at = 0
    while at < len(text):
        if text.startswith("<unk>", at):
            found.append((UNKNOWN, at, at + 5))
            at += 5
            continue
        end = at + 1
        if text[at] in " " + DROPPED:
            at = end
            continue
        while text[at] != "," and end < len(text) and text[end] not in " ,<":
            end += 1
        kept = [index for index in range(at, end) if text[index] != DROPPED]
        first = 0
        while first < len(kept):
            for last in range(len(kept), first, -1):
                piece = "".join(text[index] for index in kept[first:last])
                piece += "</w>" if last == len(kept) else ""
                if piece in PIECES:
                    found.append((PIECES.index(piece), kept[first], kept[last - 1] + 1))
                    first = last
                    break
            else:
                found.append((UNKNOWN, kept[first], kept[first] + 1))
                first += 1
        at = end
    return found


def keeps(char):
    return char not in " " + DROPPED


def places(text):
    return fp.placed(
        text,
        [token for token, _, _ in read(text)],
        token_of=PIECES.__getitem__,
        keeps=keeps,
        unknown_id=UNKNOWN,
        word_end="</w>",
    )


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("Jan Kowalski z Gdyni", [(0, 3), (4, 9), (9, 12), (13, 14), (15, 18), (18, 20)]),
        # A dropped character inside a token is within its place, one between two is in neither.
        (f"Jan Ko{DROPPED}wal{DROPPED}ski{DROPPED} z", [(0, 3), (4, 10), (11, 14), (16, 17)]),
        # A character the vocabulary lacks is the unknown token, one for each.
        ("Jan Śś, z", [(0, 3), (4, 5), (5, 6), (6, 7), (8, 9)]),
        # The unknown token's name in the text is that token too, five characters wide; so is
        # the mark of a word's end written out, read as the characters it is.
        ("Jan<unk>z <unk>", [(0, 3), (3, 8), (8, 9), (10, 15)]),
        ("Jan w</w> z", [(0, 3), (4, 5), (5, 6), (6, 7), (7, 8), (8, 9), (10, 11)]),
        (f" {DROPPED} ", []),
    ],
)
def test_tokens_are_placed_in_the_text_they_were_read_from(text, want):
    assert [(start, end) for _, start, end in read(text)] == want
    assert places(text) == want


def test_a_token_the_text_does_not_have_is_an_error_rather_than_a_wrong_place():
    def place(text, ids):
        return fp.placed(
            text, ids, token_of=PIECES.__getitem__, keeps=keeps, unknown_id=UNKNOWN, word_end="</w>"
        )

    assert place("Jan z", [4, 7]) == [(0, 3), (4, 5)]
    for ids in ([4, 5], [4, 7, 7], [4, 7, UNKNOWN]):
        with pytest.raises(RuntimeError, match="a token the text does not have at character"):
            place("Jan z", ids)


#: A vocabulary of words: a later piece of a word says so, and a word it lacks is one token.
WORDS = ["[UNK]", "Jan", "Kowal", "##ski", "z", "Gdyni", ","]


def read_words(text):
    """The ids of `text` by a vocabulary of words: a word is its letters, or one other sign."""
    ids = []
    for word in re.findall(r"\w+|[^\w\s]", text):
        ids.extend([2, 3] if word == "Kowalski" else [WORDS.index(word) if word in WORDS else 0])
    return ids


def place_words(text, ids):
    return fp.placed(
        text,
        ids,
        token_of=WORDS.__getitem__,
        keeps=lambda char: not char.isspace(),
        unknown_id=0,
        word_end="",
        later_piece="##",
        read=read_words,
    )


def test_a_word_the_vocabulary_lacks_is_one_token_as_long_as_the_word():
    text = "Jan Kowalski, mieszkaniec  Gdyni [UNK] z nikąd"
    places = place_words(text, read_words(text))
    assert [text[start:end] for start, end in places] == [
        "Jan",
        "Kowal",
        "ski",
        ",",
        "mieszkaniec",
        "Gdyni",
        # The unknown token's name is three words to a vocabulary that reads sign by sign.
        "[",
        "UNK",
        "]",
        "z",
        "nikąd",
    ]
    assert place_words("nikt", [0]) == [(0, 4)]
    for ids in ([1, 0], [1, 0, 1], [1, 4]):
        with pytest.raises(RuntimeError, match="a token the text does not have at character"):
            place_words("Jan nikt" if len(ids) > 2 else "Jan", ids)


class Encoding:
    def __init__(self, ids, offsets, special, overflowing=()):
        self.ids = ids
        self.offsets = offsets
        self.special_tokens_mask = special
        self.attention_mask = [1] * len(ids)
        self.overflowing = list(overflowing)


class Before1:
    """Stands in for `tokenizers` below 1.0: it cuts the chunks and places the tokens."""

    def enable_truncation(self, max_length, stride):
        self.room, self.stride = max_length - len(FRAME), stride

    def enable_padding(self, pad_id, pad_token):
        assert (pad_id, pad_token) == (PAD, PIECES[PAD])

    def id_to_token(self, token_id):
        return PIECES[token_id]

    def encode_batch(self, texts):
        (text,) = texts
        tokens = read(text)
        step = self.room - self.stride
        more = -(-max(len(tokens) - self.room, 0) // step)  # the chunks after the first
        chunks = []
        for start in range(0, (more + 1) * step, step):
            part = tokens[start : start + self.room]
            padding = min(self.room, len(tokens)) - len(part)
            chunk = Encoding(
                [FRAME[0], *[token for token, _, _ in part], FRAME[1], *[PAD] * padding],
                [(0, 0), *[(start, end) for _, start, end in part], *[(0, 0)] * (padding + 1)],
                [1, *[0] * len(part), *[1] * (padding + 1)],
            )
            chunk.attention_mask = [1] * (len(part) + 2) + [0] * padding
            chunks.append(chunk)
        chunks[0].overflowing = chunks[1:]
        return chunks[:1]


class From1:
    """Stands in for `tokenizers` from 1.0 on: the ids of a text, once compiled."""

    model = types.SimpleNamespace(end_of_word_suffix="</w>")
    truncation = padding = "as the file has them"

    def compile(self):
        assert self.truncation is None
        assert self.padding is None
        return self

    def id_to_token(self, token_id):
        return PIECES[token_id]

    def encode(self, text, add_special_tokens=True):
        ids = [token for token, _, _ in read(text)]
        return types.SimpleNamespace(ids=[FRAME[0], *ids, FRAME[1]] if add_special_tokens else ids)


#: Six tokens to a chunk with the two that frame it, two shared with the chunk before.
SETTINGS = {"max_length": 6, "stride": 2, "pad_id": PAD}
LONG = f"Jan Kowalski z Gdyni, Jan Ko{DROPPED}walski Ż <unk> z Gdyni"


def readers():
    older = fp._Legacy(Before1(), **SETTINGS, pad_token=PIECES[PAD])
    newer = fp._Compiled(From1(), **SETTINGS, unknown_id=UNKNOWN)
    return older, newer


@pytest.mark.parametrize("text", ["Jan", "Jan Kowalski z", "Jan Kowalski z Gdyni", LONG, DROPPED])
def test_either_tokenizers_gives_the_same_chunks(text):
    older, newer = readers()
    assert newer.chunks(text) == older.chunks(text)
    assert newer.token_of(5) == older.token_of(5) == "Kowal"


def test_a_long_text_s_chunks_overlap_and_the_last_is_padded_to_the_first():
    chunks = readers()[1].chunks(LONG)
    assert [chunk.ids for chunk in chunks] == [
        [0, 4, 5, 6, 7, 2],
        [0, 6, 7, 8, 9, 2],
        [0, 8, 9, 10, 4, 2],
        [0, 10, 4, 5, 6, 2],
        [0, 5, 6, 3, 3, 2],
        [0, 3, 3, 7, 8, 2],
        [0, 7, 8, 9, 2, 1],
    ]
    last = chunks[-1]
    assert last.attention_mask == [1, 1, 1, 1, 1, 0]
    assert last.special == [1, 0, 0, 0, 1, 1]
    assert last.offsets == [(0, 0), (44, 45), (46, 49), (49, 51), (0, 0), (0, 0)]
    assert [LONG[start:end] for start, end in chunks[4].offsets[1:5]] == [
        f"Ko{DROPPED}wal",
        "ski",
        "Ż",
        "<unk>",
    ]


def test_an_export_that_cannot_be_cut_into_chunks_is_refused():
    with pytest.raises(
        RuntimeError, match=r"chunks of 6 tokens that overlap by 4.*polanon\.fastpdn"
    ):
        fp._Compiled(From1(), max_length=6, stride=4, pad_id=PAD, unknown_id=UNKNOWN)


class Session:
    """Returns, for each chunk, the logits its token ids stand for."""

    def __init__(self, logits_of):
        self.logits_of = logits_of
        self.fed = []

    def run(self, names, feed):
        np = pytest.importorskip("numpy")
        ids = [int(i) for i in feed["input_ids"][0]]
        self.fed.append(ids)
        return [np.array([[self.logits_of(i) for i in ids]], dtype=np.float32)]


def reading(encoding, logits_of):
    model = object.__new__(FastPDN)
    model.labels = LABELS
    model.unknown_id = 3
    model.subword_prefix = None
    tokenizer = type(
        "Tokenizer",
        (Before1,),
        {"encode_batch": lambda self, texts: [encoding], "id_to_token": lambda self, i: ""},
    )()
    model._reader = fp._Legacy(tokenizer, **SETTINGS, pad_token=PIECES[PAD])
    model._session = Session(logits_of)
    model._lock = threading.Lock()
    return model


def logits(label):
    return [5.0 if name == label else 0.0 for name in LABELS]


def test_a_text_is_read_chunk_by_chunk_and_what_two_chunks_found_is_kept_once():
    pytest.importorskip("numpy")
    text = "Jan Kowalski z Gdyni"
    by_id = {10: "B-nam_liv_person", 11: "I-nam_liv_person", 12: "O", 13: "B-nam_loc_gpe_city"}
    first = Encoding(
        [0, 10, 11, 12, 2], [(0, 0), (0, 3), (4, 12), (13, 14), (0, 0)], [1, 0, 0, 0, 1]
    )
    second = Encoding(
        [0, 11, 12, 13, 2], [(0, 0), (4, 12), (13, 14), (15, 20), (0, 0)], [1, 0, 0, 0, 1]
    )
    first.overflowing = [second]
    model = reading(first, lambda i: logits(by_id.get(i, "O")))
    found = model.entities(text)
    assert [(e.start, e.end, e.group) for e in found] == [
        (0, 12, "nam_liv_person"),
        (15, 20, "nam_loc_gpe_city"),
    ]
    assert all(0.9 < e.score <= 1.0 for e in found)
    assert len(model._session.fed) == 2
    assert model.entities("   ") == []


@pytest.mark.parametrize("tokenizer", [Before1, From1])
def test_the_model_reads_with_whichever_tokenizers_is_installed(monkeypatch, tmp_path, tokenizer):
    pytest.importorskip("numpy")
    labels = ["O", "B-nam_liv_person", "I-nam_liv_person", "B-nam_loc_gpe_city"]
    config = {**SETTINGS, "labels": labels, "unknown_id": UNKNOWN, "pad_token": PIECES[PAD]}
    (tmp_path / fp.CONFIG_FILE).write_text(json.dumps(config), encoding="utf-8")
    (tmp_path / fp.TOKENIZER_FILE).write_text("{}", encoding="utf-8")
    (tmp_path / fp.MODEL_FILE).write_bytes(b"")
    by_id = {4: "B-nam_liv_person", 5: "I-nam_liv_person", 8: "B-nam_loc_gpe_city"}
    session = Session(lambda i: [5.0 if name == by_id.get(i, "O") else 0.0 for name in labels])
    options = types.SimpleNamespace()
    runtime = types.SimpleNamespace(
        SessionOptions=lambda: options, InferenceSession=lambda path, options, providers: session
    )
    monkeypatch.setitem(sys.modules, "onnxruntime", runtime)
    library = types.SimpleNamespace(
        Tokenizer=types.SimpleNamespace(from_file=lambda path: tokenizer())
    )
    monkeypatch.setitem(sys.modules, "tokenizers", library)

    model = FastPDN(tmp_path, threads=2)
    assert options.intra_op_num_threads == 2
    assert isinstance(model._reader, fp._Legacy if tokenizer is Before1 else fp._Compiled)
    found = model.entities(LONG)
    assert [(LONG[e.start : e.end], e.group) for e in found] == [
        ("Jan Kowalski", "nam_liv_person"),
        ("Gdyni,", "nam_loc_gpe_city"),  # no space before the comma, so it goes on the word
        (f"Jan Ko{DROPPED}walski", "nam_liv_person"),
        ("Gdyni", "nam_loc_gpe_city"),
    ]
    assert session.fed == [
        [0, 4, 5, 6, 7, 2],
        [0, 6, 7, 8, 9, 2],
        [0, 8, 9, 10, 4, 2],
        [0, 10, 4, 5, 6, 2],
        [0, 5, 6, 3, 3, 2],
        [0, 3, 3, 7, 8, 2],
        [0, 7, 8, 9, 2, 1],
    ]


def test_the_installed_tokenizers_reads_fastpdn_s_export_as_0_23_3_does():
    """With the real tokenizer, where FastPDN is exported: what `tokenizers` 0.23.3 returned."""
    library = pytest.importorskip("tokenizers")
    if missing_files(fp.DEFAULT_DIRECTORY):
        pytest.skip("FastPDN is not exported here")
    config = json.loads((fp.DEFAULT_DIRECTORY / fp.CONFIG_FILE).read_text(encoding="utf-8"))
    if (config["max_length"], config["stride"]) != (512, 128):
        pytest.skip("an export with other chunks than these were recorded with")
    tokenizer = library.Tokenizer.from_file(str(fp.DEFAULT_DIRECTORY / fp.TOKENIZER_FILE))
    settings = {"max_length": 512, "stride": 128, "pad_id": config["pad_id"]}
    if hasattr(tokenizer, "enable_truncation"):
        reader = fp._Legacy(tokenizer, **settings, pad_token=config["pad_token"])
    else:
        reader = fp._Compiled(tokenizer, **settings, unknown_id=config["unknown_id"])

    text = "Jan Kowal\u200bski z\u00a0Gdyni, tel. 600 100 200 \u2603 <unk>"
    (chunk,) = reader.chunks(text)
    assert chunk.ids == [0, 3650, 11627, 1046, 9740, 1947, 4130, 1899, 7569, 3486, 3820, 3, 3, 2]
    assert chunk.offsets[:7] == [(0, 0), (0, 3), (4, 13), (14, 15), (16, 21), (21, 22), (23, 26)]
    assert chunk.offsets[7:] == [(26, 27), (28, 31), (32, 35), (36, 39), (40, 41), (42, 47), (0, 0)]
    assert chunk.special == [1, *[0] * 12, 1]
    assert chunk.attention_mask == [1] * 14

    first, second = reader.chunks(" ".join(["Jan Kowalski z Gdyni."] * 150))
    assert (len(first.ids), len(second.ids)) == (512, 512)
    assert (sum(first.attention_mask), sum(second.attention_mask)) == (512, 370)
    assert (first.offsets[1], first.offsets[510]) == ((0, 3), (2242, 2243))
    assert (second.offsets[1], second.offsets[368]) == ((1685, 1686), (3298, 3299))
    assert second.ids[1:129] == first.ids[383:511]
    assert second.ids[369:] == [2, *[config["pad_id"]] * 142]
    assert second.special[369:] == [1] * 143


def test_the_export_command_reports_what_failed_and_where_it_wrote(monkeypatch, tmp_path, capsys):
    def refused(directory, revision):
        raise RuntimeError("the export needs torch")

    monkeypatch.setattr(export_command, "export", refused)
    assert export_command.main(["--dir", str(tmp_path)]) == 1
    assert "the export needs torch" in capsys.readouterr().err
    monkeypatch.setattr(export_command, "export", lambda directory, revision: directory)
    assert export_command.main(["--dir", str(tmp_path)]) == 0
    assert str(tmp_path) in capsys.readouterr().out


def test_the_export_writes_the_attribution_fastpdn_s_licence_asks_for():
    assert "CC-BY-4.0" in export_command.NOTICE
    assert "CLARIN-PL" in export_command.NOTICE
    assert "{revision}" in export_command.NOTICE
    assert json.dumps(export_command.REVISION)
