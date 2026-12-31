"""FastPDN, CLARIN-PL's Polish named-entity model, run from an ONNX file without torch.

`python -m polanon.fastpdn` exports the model once, from Hugging Face to a directory: the network
as ONNX, its tokenizer, and the labels. This module only reads that directory, with onnxruntime and
the `tokenizers` package. It reproduces what the Hugging Face pipeline the arbiter was fitted with
returns for a text, ``pipeline("token-classification", aggregation_strategy="first", stride=128)``:
the same chunks of 512 tokens overlapping by 128, the same rule for where a word goes on, the
label of a word's first piece, the same grouping of B- and I- labels, and the same choice between
entities two chunks both found. Nothing here is imported until a guard needs the model.

`tokenizers` below 1.0 cuts a long text into those chunks itself and says where in the text each
token stands. From 1.0 on it returns the ids of a text and nothing else, so the chunks are cut
here and the tokens placed here, to the same ids and the same places.

FastPDN (https://huggingface.co/clarin-pl/FastPDN) is CC-BY-4.0, by CLARIN-PL; the export writes
that attribution next to the model.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: The directory `python -m polanon.fastpdn` exports to unless told otherwise.
DEFAULT_DIRECTORY = Path.home() / ".cache" / "polanon" / "fastpdn"

#: The files an exported directory holds.
MODEL_FILE = "model.onnx"
TOKENIZER_FILE = "tokenizer.json"
CONFIG_FILE = "config.json"

#: The version of the directory's layout, written into its config.
FORMAT = 1


@dataclass(frozen=True)
class Entity:
    """One entity the model found: where it stands, its KPWr category and its mean score."""

    start: int
    end: int
    group: str
    score: float


def missing_files(directory: Path) -> list[str]:
    """The files an export would have written that `directory` lacks."""
    return [
        name
        for name in (MODEL_FILE, TOKENIZER_FILE, CONFIG_FILE)
        if not (directory / name).is_file()
    ]


@dataclass
class _Piece:
    """A token outside the special ones, with the scores of its labels."""

    start: int
    end: int
    scores: Any
    is_subword: bool


def pieces(
    text: str,
    ids: list[int],
    offsets: list[tuple[int, int]],
    special: list[int],
    scores: Any,
    *,
    token_of: Any,
    unknown_id: int,
    subword_prefix: str | None,
) -> list[_Piece]:
    """The tokens of one chunk, special ones left out, each marked as starting a word or not.

    A tokenizer that marks the pieces inside a word does so with a prefix; this one marks the end
    of a word instead, so the pipeline falls back on the text: a piece goes on the word before it
    unless a space stands on either side of where it starts.
    """
    found = []
    for index, token_id in enumerate(ids):
        if special[index]:
            continue
        start, end = offsets[index]
        if subword_prefix:
            is_subword = len(token_of(token_id)) != len(text[start:end])
        else:
            is_subword = start > 0 and " " not in text[start - 1 : start + 1]
        if token_id == unknown_id:
            is_subword = False
        found.append(_Piece(start, end, scores[index], is_subword))
    return found


def _argmax(row: Any) -> int:
    best = 0
    for index in range(1, len(row)):
        if row[index] > row[best]:
            best = index
    return best


def _tag(label: str) -> tuple[str, str]:
    if label.startswith("B-"):
        return "B", label[2:]
    if label.startswith("I-"):
        return "I", label[2:]
    return "I", label


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def entities_of(
    found: list[_Piece], labels: list[str], mean: Callable[[Sequence[float]], float] = _mean
) -> list[Entity]:
    """Label words by their first piece and group neighbours of one category, as the pipeline does.

    This is the pipeline's "first" aggregation, and the "O" groups are left out. `mean` averages
    the scores of a group's words; the model passes numpy's, in the precision of its scores, so a
    score comes out exactly as the pipeline's does.
    """
    words: list[tuple[int, int, str, Any]] = []
    group: list[_Piece] = []
    for piece in [*found, None]:
        if piece is not None and group and piece.is_subword:
            group.append(piece)
            continue
        if group:
            best = _argmax(group[0].scores)
            words.append((group[0].start, group[-1].end, labels[best], group[0].scores[best]))
        group = [piece] if piece is not None else []
    result: list[Entity] = []
    run: list[tuple[int, int, str, Any]] = []
    for word in [*words, None]:
        if word is not None and run:
            bi, tag = _tag(word[2])
            if tag == _tag(run[-1][2])[1] and bi != "B":
                run.append(word)
                continue
        if run:
            name = run[0][2].split("-", 1)[-1]
            if name != "O":
                result.append(
                    Entity(run[0][0], run[-1][1], name, float(mean([item[3] for item in run])))
                )
        run = [word] if word is not None else []
    return result


def overlapping(found: list[Entity]) -> list[Entity]:
    """Keep one of each pair of entities two overlapping chunks both found, as the pipeline does.

    The longer one stays, or the surer of two equally long.
    """
    if not found:
        return found
    ordered = sorted(found, key=lambda entity: entity.start)
    kept = []
    previous = ordered[0]
    for entity in ordered:
        if previous.start <= entity.start < previous.end:
            length, previous_length = entity.end - entity.start, previous.end - previous.start
            if length > previous_length or (
                length == previous_length and entity.score > previous.score
            ):
                previous = entity
        else:
            kept.append(previous)
            previous = entity
    kept.append(previous)
    return kept


@dataclass(frozen=True)
class _Chunk:
    """One chunk of a text as the network reads it: a token's id, place and kind at each index."""

    ids: list[int]
    attention_mask: list[int]
    offsets: list[tuple[int, int]]
    special: list[int]


def windows(count: int, room: int, stride: int) -> list[tuple[int, int]]:
    """Where the chunks of `count` tokens begin and end, as `tokenizers` below 1.0 cuts them.

    A chunk holds `room` tokens, the first `stride` of them the last of the chunk before it; the
    last chunk ends with the text and may be shorter. A text of at most `room` tokens is one chunk.
    """
    found = []
    start = 0
    while True:
        end = min(start + room, count)
        found.append((start, end))
        if end == count:
            return found
        start += room - stride


def placed(
    text: str,
    ids: Sequence[int],
    *,
    token_of: Callable[[int], str | None],
    keeps: Callable[[str], bool],
    unknown_id: int,
    word_end: str,
    later_piece: str = "",
    read: Callable[[str], Sequence[int]] | None = None,
) -> list[tuple[int, int]]:
    """Where in `text` each of its tokens stands, as `tokenizers` below 1.0 reports it.

    A token is the characters it was made of, with `word_end` after them when it ends a word or
    `later_piece` before them when it goes on one, and the tokenizer leaves a character of the
    text as it is or drops it: white space, and what `keeps` says no to. So the tokens are found
    by walking the text. The unknown token stands for one character, or for its own name written
    in the text. A dropped character inside a token is within its place, one between two tokens
    is in neither.

    A vocabulary of words has the unknown token for a whole word, and how long the word is the
    tokens do not say. With `read`, which gives the ids of a piece of text, the word ends at the
    first place from which the rest of the text reads as the tokens after it.

    Raises:
        RuntimeError: when a token is not what the text has next, which no text should cause.
    """
    unknown = token_of(unknown_id) or ""
    found = []
    at = 0
    for index, token_id in enumerate(ids):
        token = token_of(token_id) or ""
        if token_id == unknown_id:
            while at < len(text) and not keeps(text[at]):
                at += 1
            if read is not None:
                after = list(ids[index + 1 :])
                end = next(
                    (
                        end
                        for end in range(at + 1, len(text) + 1)
                        if list(read(text[end:])) == after
                    ),
                    0,
                )
                if end:
                    found.append((at, end))
                    at = end
                    continue
                token = ""
            elif not (unknown and text.startswith(unknown, at)):
                token = text[at : at + 1]
        elif word_end and len(token) > len(word_end) and token.endswith(word_end):
            token = token[: -len(word_end)]
        elif later_piece and len(token) > len(later_piece) and token.startswith(later_piece):
            token = token[len(later_piece) :]
        start = -1
        for char in token:
            while at < len(text) and not keeps(text[at]):
                at += 1
            if text[at : at + 1] != char:
                break
            start = at if start < 0 else start
            at += 1
        else:
            if start >= 0:
                found.append((start, at))
                continue
        raise RuntimeError(
            f"FastPDN's tokenizer returned a token the text does not have at character {at}, so "
            'its tokens cannot be placed; pip install "tokenizers<1" places them itself'
        )
    return found


#: The models of `tokenizers` whose unknown token is a whole word.
_VOCABULARIES_OF_WORDS = frozenset({"WordLevel", "WordPiece"})


class _Legacy:
    """`tokenizers` below 1.0: it cuts a text into chunks and places their tokens itself."""

    def __init__(
        self, tokenizer: Any, *, max_length: int, stride: int, pad_id: int, pad_token: str
    ) -> None:
        tokenizer.enable_truncation(max_length=max_length, stride=stride)
        tokenizer.enable_padding(pad_id=pad_id, pad_token=pad_token)
        self._tokenizer = tokenizer
        self.token_of: Callable[[int], str | None] = tokenizer.id_to_token

    def chunks(self, text: str) -> list[_Chunk]:
        encoding = self._tokenizer.encode_batch([text])[0]
        return [
            _Chunk(chunk.ids, chunk.attention_mask, chunk.offsets, chunk.special_tokens_mask)
            for chunk in (encoding, *encoding.overflowing)
        ]


class _Compiled:
    """`tokenizers` from 1.0 on: it returns a text's ids, and the rest is worked out here.

    The chunks come out as `_Legacy` returns them, index for index: the same windows over the
    text's tokens, each between the tokens that begin and end a text, the shorter last one padded
    to the length of the first, and every token at the same place in the text.
    """

    def __init__(
        self, tokenizer: Any, *, max_length: int, stride: int, pad_id: int, unknown_id: int
    ) -> None:
        tokenizer.truncation = None
        tokenizer.padding = None
        self._compiled = tokenizer.compile()
        self.token_of: Callable[[int], str | None] = self._compiled.id_to_token
        self._word_end = getattr(tokenizer.model, "end_of_word_suffix", None) or ""
        self._later_piece = getattr(tokenizer.model, "continuing_subword_prefix", None) or ""
        # FastPDN's vocabulary is of pieces, and a character it lacks is the unknown token. One
        # of words has that token for a word, so the word's end is asked of the tokenizer.
        self._of_words = type(tokenizer.model).__name__ in _VOCABULARIES_OF_WORDS
        self._unknown_id = unknown_id
        self._pad_id = pad_id
        self._stride = stride
        # The tokens that begin and end a text, read off a text of one token.
        inner = self._ids(".")
        framed: list[int] = self._compiled.encode(".").ids
        at = next(
            (i for i in range(len(framed)) if framed[i : i + len(inner)] == inner), len(framed)
        )
        self._before, self._after = framed[:at], framed[at + len(inner) :]
        self._room = max_length - len(self._before) - len(self._after)
        if not inner or not 0 <= stride < self._room:
            raise RuntimeError(
                f"FastPDN's export cannot be read in chunks of {max_length} tokens that overlap "
                f"by {stride}: run python -m polanon.fastpdn again"
            )
        # Whether the tokenizer keeps a character, asked of the tokenizer once for each.
        self._kept: dict[str, bool] = {}

    def _ids(self, text: str) -> list[int]:
        ids: list[int] = self._compiled.encode(text, add_special_tokens=False).ids
        return ids

    def _keeps(self, char: str) -> bool:
        kept = self._kept.get(char)
        if kept is None:
            kept = self._kept[char] = bool(self._ids(char))
        return kept

    def chunks(self, text: str) -> list[_Chunk]:
        ids = self._ids(text)
        offsets = placed(
            text,
            ids,
            token_of=self.token_of,
            keeps=self._keeps,
            unknown_id=self._unknown_id,
            word_end=self._word_end,
            later_piece=self._later_piece,
            read=self._ids if self._of_words else None,
        )
        before, after = len(self._before), len(self._after)
        spans = windows(len(ids), self._room, self._stride)
        longest = spans[0][1] - spans[0][0]
        found = []
        for start, end in spans:
            size, padding = end - start, longest - (end - start)
            found.append(
                _Chunk(
                    [*self._before, *ids[start:end], *self._after, *[self._pad_id] * padding],
                    [1] * (before + size + after) + [0] * padding,
                    [*[(0, 0)] * before, *offsets[start:end], *[(0, 0)] * (after + padding)],
                    [1] * before + [0] * size + [1] * (after + padding),
                )
            )
        return found


class FastPDN:
    """An exported FastPDN, ready to read texts: entities with their KPWr category and score."""

    def __init__(
        self, directory: str | Path = DEFAULT_DIRECTORY, *, threads: int | None = None
    ) -> None:
        """Load the model and the tokenizer from an exported directory.

        Args:
            directory: where `python -m polanon.fastpdn` exported the model.
            threads: how many threads onnxruntime may use for one text; its default otherwise.

        Raises:
            RuntimeError: when onnxruntime or tokenizers is not installed, or the directory lacks
                a file of the export.
        """
        self.directory = Path(directory)
        missing = missing_files(self.directory)
        if missing:
            raise RuntimeError(
                f"FastPDN is not exported to {self.directory} (missing {', '.join(missing)}): "
                "run python -m polanon.fastpdn"
            )
        try:
            import onnxruntime
            from tokenizers import Tokenizer
        except ImportError as exc:  # pragma: no cover - only without the dependencies
            raise RuntimeError(
                'the arbiter needs onnxruntime and tokenizers: pip install "polanon[arbiter]"'
            ) from exc
        config = json.loads((self.directory / CONFIG_FILE).read_text(encoding="utf-8"))
        self.labels: list[str] = list(config["labels"])
        self.unknown_id = int(config["unknown_id"])
        self.subword_prefix: str | None = config.get("subword_prefix") or None
        tokenizer: Any = Tokenizer.from_file(str(self.directory / TOKENIZER_FILE))
        # A BPE model remembers how it cut up to 10,000 words, for as long as the process runs: the
        # surnames of every text. spaCy's words are forgotten after each, so these are not kept.
        resize = getattr(getattr(tokenizer, "model", None), "_resize_cache", None)
        if resize is not None:  # tokenizers before 0.21 and from 1.0 on has no such switch
            resize(0)
        max_length, stride = int(config["max_length"]), int(config["stride"])
        pad_id = int(config["pad_id"])
        self._reader: _Legacy | _Compiled
        if hasattr(tokenizer, "enable_truncation"):
            self._reader = _Legacy(
                tokenizer,
                max_length=max_length,
                stride=stride,
                pad_id=pad_id,
                pad_token=str(config["pad_token"]),
            )
        else:
            self._reader = _Compiled(
                tokenizer,
                max_length=max_length,
                stride=stride,
                pad_id=pad_id,
                unknown_id=self.unknown_id,
            )
        options = onnxruntime.SessionOptions()
        if threads:
            options.intra_op_num_threads = threads
        self._session = onnxruntime.InferenceSession(
            str(self.directory / MODEL_FILE), options, providers=["CPUExecutionProvider"]
        )
        # One session reads one text at a time: onnxruntime allows concurrent runs, but a lock
        # keeps the memory of a long text's chunks from being held twice.
        self._lock = threading.Lock()

    def entities(self, text: str) -> list[Entity]:
        """The entities FastPDN finds in `text`, as the pipeline returns them."""
        if not text.strip():
            return []
        import numpy as np

        chunks = self._reader.chunks(text)
        found: list[Entity] = []
        for chunk in chunks:
            feed = {
                "input_ids": np.array([chunk.ids], dtype=np.int64),
                "attention_mask": np.array([chunk.attention_mask], dtype=np.int64),
            }
            with self._lock:
                logits = self._session.run(["logits"], feed)[0][0]
            shifted = np.exp(logits - logits.max(axis=-1, keepdims=True))
            scores = shifted / shifted.sum(axis=-1, keepdims=True)
            precision = scores.dtype

            def mean(values: Sequence[float], precision: Any = precision) -> float:
                return float(np.mean(np.array(values, dtype=precision)))

            found.extend(
                entities_of(
                    pieces(
                        text,
                        chunk.ids,
                        chunk.offsets,
                        chunk.special,
                        scores,
                        token_of=self._reader.token_of,
                        unknown_id=self.unknown_id,
                        subword_prefix=self.subword_prefix,
                    ),
                    self.labels,
                    mean,
                )
            )
        return overlapping(found) if len(chunks) > 1 else found
