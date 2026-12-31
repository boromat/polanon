"""Masking for search indexes: the documents, the questions, and the store of what tokens hide.

A retrieval-augmented application masks its documents before they are embedded and stored, and
masks every question the same way, so the question finds the passages about the same person. That
takes stable tokens, from an :class:`~polanon.Anonymizer` built with
:class:`~polanon.pseudonyms.Pseudonyms`. The masked passages go to the embedder and the index; what
each token stands for goes to a :class:`MappingStore`, which the application keeps apart from the
index, encrypted. Nothing that names a value is written to the index.

A passage found later is restored with the store, or exactly as written with the mapping kept for
it, and so is a model's answer, also while it streams.
"""

from __future__ import annotations

import re
import threading
from bisect import bisect_left, bisect_right
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import pairwise
from typing import TYPE_CHECKING, NamedTuple, Protocol

from polanon import _canonical
from polanon._canonical import base_form
from polanon._known_parts import known_forms, known_parts
from polanon._matching import CASED_TOKEN_RE, Ranges, base_token, type_of
from polanon._view import detection_view
from polanon.guards.base import Guard
from polanon.guards.names_pl import capital_tells_a_name, noun_surname_nominatives
from polanon.policy import TOKEN_PATTERN
from polanon.pseudonyms import PseudonymCollisionError, Pseudonyms
from polanon.stream_restore import restored, restoring_key, tokens_written
from polanon.types import (
    AnonymizationResult,
    MaskingUnavailableError,
    SingleStringError,
    Span,
    check_flag,
    check_mapping,
    check_no_judge,
    check_text,
    failure_of,
)

if TYPE_CHECKING:
    from polanon import Anonymizer

_TOKEN_RE = re.compile(TOKEN_PATTERN)

#: Masking passes tried when the store reports collisions; each pass settles every one it reports.
_ATTEMPTS = 3

#: The types a text is looked up in the store for. Identifiers have checksums, labels and formats
#: the rules read anyway; a name in a question often has nothing but the store to go by.
_LOOKED_UP = ("PERSON", "ORG", "LOCATION")
#: The longest run of words looked up as one value.
_LONGEST = 4
_WORD = re.compile(r"[^\W\d_]+(?:['\u2019-][^\W\d_]+)*")
_GAP = re.compile(r"[ \t\u00a0]+")


@dataclass(frozen=True)
class StoredValue:
    """What a mapping store keeps for a token.

    Attributes:
        value: the value to show for the token: a person's name in the nominative, anything else
            as it was first written. Encrypt it at rest; it is the personal data, and ``repr``
            leaves it out.
        fingerprint: :meth:`Pseudonyms.fingerprint` of the value. It names nothing without the key,
            and two values with one token are told apart by it.
    """

    value: str = field(repr=False)
    fingerprint: str


class MappingStore(Protocol):
    """Where an application keeps what each token stands for, apart from its search index.

    Implement it over an encrypted table with a unique key on the token. ``add`` has to be atomic
    per token, so that two processes indexing at once cannot both claim a token for two values.
    """

    def get(self, tokens: Collection[str]) -> Mapping[str, StoredValue]:
        """Return what the store holds for each of `tokens` it has; leave the others out."""
        ...

    def add(self, entries: Mapping[str, StoredValue]) -> Mapping[str, StoredValue]:
        """Store each entry whose token is not held yet; return what is held for the others."""
        ...


class InMemoryMappingStore:
    """A :class:`MappingStore` in a dict, for tests, examples and a single process.

    It keeps the collision record too, so ``Pseudonyms(key, collisions=store.collisions)`` shares
    it. Everything is lost when the process ends.
    """

    def __init__(self) -> None:
        """Start empty."""
        self._entries: dict[str, StoredValue] = {}
        self._lock = threading.Lock()
        self.collisions: dict[str, str] = {}

    def get(self, tokens: Collection[str]) -> dict[str, StoredValue]:
        """Return what the store holds for each of `tokens` it has."""
        given: object = tokens
        if isinstance(given, str):  # read letter by letter, it was never found
            raise SingleStringError("get takes a list of tokens, not a single string: pass [token]")
        if not isinstance(given, Iterable):
            raise TypeError(f"get takes a list of tokens, not {type(given).__name__}")
        with self._lock:
            return {token: self._entries[token] for token in tokens if token in self._entries}

    def add(self, entries: Mapping[str, StoredValue]) -> dict[str, StoredValue]:
        """Store each entry whose token is not held yet; return what is held for the others."""
        given: object = entries
        if not isinstance(given, Mapping):
            raise TypeError(
                "add takes a dict of a token and its StoredValue, not " + type(given).__name__
            )
        for entry in given.values():
            if not hasattr(entry, "fingerprint"):
                raise TypeError(
                    "add takes a StoredValue(value, fingerprint) for each token, not "
                    f"{type(entry).__name__}"
                )
        held: dict[str, StoredValue] = {}
        with self._lock:
            for token, entry in entries.items():
                if token in self._entries:
                    held[token] = self._entries[token]
                else:
                    self._entries[token] = entry
        return held

    def __len__(self) -> int:
        """The number of tokens stored."""
        return len(self._entries)


@dataclass(frozen=True)
class MaskedChunks:
    """A document's passages, masked with one mapping. Its ``repr`` leaves the mappings out.

    Attributes:
        texts: the masked passages, in order: what goes to the embedder and the index.
        mappings: for each passage, token -> the value as written in that passage, a surname
            written alone under its own token, ``<OSOBA_1:nazwisko:celownik>``, too. Where the
            passage names a person first in another case, ``<OSOBA_1:dopełniacz>``, or only by
            the surname, the person's token holds the spelling `mapping` keeps, which restoring
            declines. Kept with the passage (encrypted, outside the index), it restores the
            passage as it was written, including the case a name stood in, but for one thing: a
            token holds one spelling. Where a passage writes a value in two, "Jan Kowalski" and
            "JAN KOWALSKI", or, with stable tokens, which carry no case, "Jan Kowalski" and
            "Jana Kowalskiego", both come back as the first.
        mapping: every token of the document -> its first spelling.
    """

    texts: list[str]
    mappings: list[dict[str, str]] = field(repr=False)
    mapping: dict[str, str] = field(repr=False)

    def restore(self, text: str) -> str:
        """Put the document's original values back into `text`, such as a model's answer about it.

        ``chunks.restore(answer)`` is ``Anonymizer.restore(answer, chunks.mapping)``, as
        :meth:`AnonymizationResult.restore` is for one text. To give one passage back as it was
        written, use the mapping of that passage: ``restore(passage, chunks.mappings[2])``.
        """
        check_text(text)
        return restored(text, self.mapping)


def tokens_in(*texts: str) -> set[str]:
    """Return every token that appears in `texts`, such as the passages a search found.

    A token a model wrote with a case, ``<OSOBA_1:wołacz>``, counts as the token it declines.
    """
    given: tuple[object, ...] = texts
    for text in given:
        if isinstance(text, list | tuple | set):
            raise TypeError(
                f"the texts are given one by one, not as a {type(text).__name__}: write a star "
                "before it, tokens_in(*passages)"
            )
        check_text(text)
    return {token for text in texts for token in tokens_written(text)}


def stored_mapping(store: MappingStore, *texts: str) -> dict[str, str]:
    """Return token -> value for every token in `texts` that the store holds, to restore them.

    Add the mapping of the question on the left, so a value only the question named restores too:
    ``question.mapping | stored_mapping(store, question.anonymized, *passages)``.
    """
    check_store(store, "get")
    return {token: entry.value for token, entry in _get(store, tokens_in(*texts)).items()}


def mask_chunks(
    anonymizer: Anonymizer, chunks: str | Sequence[str], mapping: Mapping[str, str] | None = None
) -> MaskedChunks:
    """Mask the passages of one document with one mapping; see :meth:`Anonymizer.mask_chunks`.

    The passages are masked as one text, joined by blank lines, and cut apart again: masking each
    against the mapping of all the others took time that grew with the square of their number, and
    a value first recognised in a later passage is masked in the earlier ones all the same. A value
    that runs across two passages is masked in both, each piece under the value's token. Passages
    that overlap, and ones cut in the middle of a value, are put back together first; see
    :func:`_laid_out`.
    """
    texts = _chunks(chunks)
    check_mapping(mapping)
    _no_judge(anonymizer, "mask_chunks")
    return _masked_chunks(anonymizer, _laid_out(anonymizer, texts), mapping)[0]


def _masked_chunks(
    anonymizer: Anonymizer, document: _Document, mapping: Mapping[str, str] | None
) -> tuple[MaskedChunks, AnonymizationResult]:
    """Mask the passages as one text; return them cut apart, and the result for the whole."""
    result = _mask(anonymizer, document.text, dict(mapping or {}))
    masked, mappings = [], []
    replaced = _replaced(result)
    for start, end in document.passages:
        piece, written = _cut(result, start, end, replaced)
        masked.append(piece)
        mappings.append(written)
    return MaskedChunks(texts=masked, mappings=mappings, mapping=dict(result.mapping)), result


def index_chunks(
    anonymizer: Anonymizer,
    chunks: str | Sequence[str],
    store: MappingStore,
    *,
    lookup: bool = True,
) -> MaskedChunks:
    """Mask a document for an index and store its tokens; see :meth:`Anonymizer.index_chunks`."""
    check_flag("lookup", lookup)
    return _index(anonymizer, _chunks(chunks), store, lookup=lookup)


def _index(
    anonymizer: Anonymizer,
    texts: list[str],
    store: MappingStore,
    *,
    apart: Sequence[str] = (),
    lookup: bool = True,
) -> MaskedChunks:
    """Do what :func:`index_chunks` does, and mask with the passages the texts of `apart`.

    Those are the fields of a document, not cut from its text; they come after the passages.
    """
    pseudonyms = _pseudonyms(anonymizer, "index_chunks")
    check_store(store, "get", "add")
    document = _laid_out(anonymizer, texts, apart)
    texts = [*texts, *apart]
    joined = [document.text]
    for _ in range(_ATTEMPTS):
        wanted = _wanted(pseudonyms, joined) if lookup else {}
        held = _get(store, list(wanted)) if lookup else {}
        # Tokens the passages hold already, as when masked text is indexed again, are known
        # values: left whole, and restored as the store has them.
        before = stored_mapping(store, *texts)
        found = _found(anonymizer, pseudonyms, wanted, held)
        masked, result, entries = _index_pass(found, pseudonyms, document, before)
        # A surname the document named by the full name is found alone in its other forms,
        # "Wróblowi" or "Wróbla", only by the lookup, which knew it only once it was stored. What
        # the document is about to store is looked up among the runs of words already read, and
        # where one lies outside everything masked, the document is masked once more with it.
        pending = {token: entry for token, entry in entries.items() if token in wanted}
        pending = {token: entry for token, entry in pending.items() if token not in held}
        if _left_in_the_clear(_hits(pseudonyms, wanted, pending)[0], result, joined[0]):
            found = _found(anonymizer, pseudonyms, wanted, {**held, **pending})
            masked, _, entries = _index_pass(found, pseudonyms, document, before)
        # Asked first, so a pass that meets a collision writes nothing: written and then masked
        # again, a value moved to a longer token left its personal data under one nothing uses.
        if _record_collisions(pseudonyms, entries, _get(store, list(entries))):
            continue
        # Another process may have stored one of these tokens since; that pass is done again.
        if not _record_collisions(pseudonyms, entries, _add(store, entries)):
            _record_local_collisions(pseudonyms, masked.mapping)
            return masked
    raise PseudonymCollisionError(_TOO_MANY)


def mask_query(
    anonymizer: Anonymizer,
    text: str,
    store: MappingStore,
    mapping: Mapping[str, str] | None = None,
    *,
    lookup: bool = True,
) -> AnonymizationResult:
    """Mask a question to an index; see :meth:`Anonymizer.mask_query`."""
    pseudonyms = _pseudonyms(anonymizer, "mask_query")
    if not isinstance(text, str):
        raise TypeError(f"mask_query takes a str, not {type(text).__name__}")
    check_store(store, "get")
    check_mapping(mapping)
    check_flag("lookup", lookup)
    for _ in range(_ATTEMPTS):
        found = _with_store_hits(anonymizer, pseudonyms, [text], store) if lookup else None
        before = stored_mapping(store, text) | dict(mapping or {})
        result = _mask(found.masker if found else anonymizer, text, before)
        renamed = found.renames(result.mapping, before) if found else {}
        result = _renamed_result(result, renamed)
        # Tokens the conversation held before keep their values, collision or not: masking the
        # question again cannot change them, and refusing every later turn would help nobody.
        new = {t: v for t, v in result.mapping.items() if t not in before}
        entries = _entries(pseudonyms, new, _nominatives(renamed))
        held = _get(store, list(entries))
        if not _record_collisions(pseudonyms, entries, held):
            return result
    raise PseudonymCollisionError(_TOO_MANY)


_TOO_MANY = "the store kept reporting collisions; check that every process uses the same key"


def check_store(store: object, *methods: str) -> None:
    """Raise TypeError for what cannot be a store at all, which read as a store that is down."""
    if isinstance(store, type):
        raise TypeError(f"the store is an instance: pass {store.__name__}(), not the class")
    if type(store) is dict or not all(callable(getattr(store, name, None)) for name in methods):
        raise TypeError(
            f"the store is a MappingStore, not {type(store).__name__}: pass InMemoryMappingStore() "
            "to try it out, or an object of yours with get(tokens) and add(entries)"
        )


def _get(store: MappingStore, tokens: Collection[str]) -> Mapping[str, StoredValue]:
    """Ask the store, naming a failure by its type only: a driver's message may quote values."""
    try:
        return store.get(tokens)
    except Exception as exc:
        raise MaskingUnavailableError(_store_failure(exc)) from None


def _add(store: MappingStore, entries: Mapping[str, StoredValue]) -> Mapping[str, StoredValue]:
    """Write to the store, naming a failure by its type only."""
    try:
        return store.add(entries)
    except Exception as exc:
        raise MaskingUnavailableError(_store_failure(exc)) from None


def _store_failure(exc: Exception) -> str:
    return (
        f"the mapping store failed with {failure_of(exc)}, so nothing may be indexed, sent or "
        "shown from it"
    )


def _chunks(chunks: str | Sequence[str]) -> list[str]:
    given: object = chunks
    if isinstance(given, bytes | bytearray | Mapping) or not isinstance(given, Iterable):
        # A dictionary gave its keys, and the passages under them were lost without a word.
        hint = ": pass list(chunks.values())" if isinstance(given, Mapping) else ""
        raise TypeError(
            f"chunks is a list of passages, or one text, not {type(given).__name__}{hint}"
        )
    texts = [chunks] if isinstance(chunks, str) else list(chunks)
    for text in texts:
        if not isinstance(text, str):
            raise TypeError(f"a passage is a str, not {type(text).__name__}")
    return texts


def _no_judge(anonymizer: Anonymizer, method: str) -> None:
    check_no_judge(anonymizer.judge, method)


def _pseudonyms(anonymizer: Anonymizer, method: str) -> Pseudonyms:
    _no_judge(anonymizer, method)
    if anonymizer.pseudonyms is None:
        raise ValueError(
            f"{method} needs stable tokens: build the Anonymizer with pseudonyms=Pseudonyms(key), "
            "or a question would never match the tokens of the documents"
        )
    return anonymizer.pseudonyms


def _mask(anonymizer: Anonymizer, text: str, mapping: dict[str, str]) -> AnonymizationResult:
    """Mask one text, refusing with MaskingUnavailableError instead of returning it half masked."""
    from polanon.turn import _failure  # the turn names failures the same way

    try:
        return anonymizer.anonymize_sync(text, mapping)
    except MaskingUnavailableError:
        raise
    except Exception as exc:
        raise MaskingUnavailableError(_failure(exc)) from None


#: What the passages of a document are joined by to be masked as one text.
_PASSAGE_BREAK = "\n\n"


#: Characters two passages in a row have to share to be read as a splitter's overlap. Fewer are
#: shared by chance: "Kowalski" ending one passage and beginning the next.
_OVERLAP = 16
#: How many are enough where every one of three cuts or more shares them.
_REPEATED_OVERLAP = 3
#: How long passages of one length are when a splitter that counts characters may have cut them.
_SHORTEST_CUT = 16
#: How much of two passages is read to tell whether the cut between them runs through a value.
_AROUND_A_CUT = 80
#: How close to a cut a masked value lies for joining the passages to change how it is read.
_BY_A_CUT = 3
#: Values that are words, which joining two passages makes out of any two: a name that ends one row
#: of a table and the word that begins the next. A number, an e-mail address or a link has a shape
#: two pieces put together by chance do not have.
_WORDS = frozenset({"PERSON", "LOCATION", "ORG", "ADDRESS", "OTHER"})


#: How many digits the two pieces of a number cut in two have together: a NIP, a KRS or a REGON, a
#: PESEL, a card or an account. Not nine, as a phone number has: with no check digit, any two
#: amounts would make one. Nine count only where the first piece stands after a phone's label.
_CUT_NUMBERS = frozenset({10, 11, 14, 16, 26, 28})
_PHONE_DIGITS = 9
_ENDS_IN_A_LABELLED_PHONE = re.compile(
    r"(?<![^\W_])(?i:tel(?:efon(?:u|em)?)?|kom(?:[óo]rk[aęi])?|phone|fax|faks)\b\.?"
    r"(?:[ \t]++(?i:kom|nr|numer)\.?)?+[ \t]*+(?::[ \t]*+)?+(?:\d[ -]?)+\Z"
)
#: How many pairs of passages are read, at most, to put together numbers cut apart, and how many
#: are looked at for it: a longer document that comes out of order is read in the order given.
_MOST_PAIRS = 3_000
_MOST_LOOKED_AT = 1_000_000
#: How many passages have to end inside a number to tell by them whether they came in order.
_ENOUGH_CUTS = 4
_ENDS_IN_DIGITS = re.compile(r"(?:\d[ -]?)+\Z")
_BEGINS_WITH_DIGITS = re.compile(r"[ -]?\d(?:[ -]?\d)*")


class _Document(NamedTuple):
    """The passages of a document as one text, and where each of them lies in it."""

    text: str
    passages: list[tuple[int, int]]


def _laid_out(anonymizer: Anonymizer, texts: list[str], apart: Sequence[str] = ()) -> _Document:
    """Put the passages of a document together the way they were cut, in whatever order they came.

    See :func:`_joined`, which reads them in one order: the one given, but for passages that hold
    the two pieces of one number, which :func:`_order_cut_in` puts next to each other.
    """
    order = _order_cut_in(anonymizer, texts)
    if order is None:
        return _joined(anonymizer, texts, apart)
    document = _joined(anonymizer, [texts[index] for index in order], apart)
    passages = list(document.passages)
    for place, index in enumerate(order):
        passages[index] = document.passages[place]
    return _Document(document.text, passages)


def _order_cut_in(anonymizer: Anonymizer, texts: list[str]) -> list[int] | None:
    """Return the order that puts the pieces of numbers cut in two together, or None for as given.

    Passages from a search, a set or several threads do not come as they were cut, and half a
    PESEL has no neighbour to be read with. Only passages as long as the longest, two of them at
    least, are taken for cut by length; a number is put together when its two pieces, joined, are
    one the rules find. Passages that hold no such piece stay where they are.
    """
    length = max(map(len, texts), default=0)
    if length < _SHORTEST_CUT or sum(len(text) == length for text in texts) < 2:
        return None
    ends = {
        index: _digits(found[0])
        for index, text in enumerate(texts)
        if len(text) == length
        and (found := _ENDS_IN_DIGITS.search(text, max(0, length - _AROUND_A_CUT)))
    }
    begins = {
        index: _digits(found[0])
        for index, text in enumerate(texts)
        if (found := _BEGINS_WITH_DIGITS.match(text))
    }
    # In the order they were cut, a passage that ends inside a number is followed by the rest of
    # it, whatever number it is. Amounts of a table put together by chance would be masked.
    in_place = [index for index in ends if index + 1 in begins]
    if len(ends) >= _ENOUGH_CUTS and 2 * len(in_place) >= len(ends):
        return None
    if in_place:
        cuts = [(texts[index], texts[index + 1]) for index in in_place]
        for at in _cuts_through_values(anonymizer, cuts, 0):
            del ends[in_place[at]], begins[in_place[at] + 1]
    if len(ends) * len(begins) > _MOST_LOOKED_AT:
        return None
    phones = {
        index
        for index in ends
        if _ENDS_IN_A_LABELLED_PHONE.search(texts[index], max(0, length - _AROUND_A_CUT))
    }
    pairs = [
        (end, begin)
        for end, before in ends.items()
        for begin, after in begins.items()
        if end != begin
        and (before + after in _CUT_NUMBERS or (before + after == _PHONE_DIGITS and end in phones))
    ]
    # Of two passages that both fit, the one whose piece is no whole number by itself, "508101" and
    # not "50810112354", and then the nearer one: a list turned round keeps its neighbours.
    pairs.sort(
        key=lambda pair: (
            ends[pair[0]] in _CUT_NUMBERS or begins[pair[1]] in _CUT_NUMBERS,
            abs(pair[0] - pair[1]),
        )
    )
    del pairs[_MOST_PAIRS:]
    follows: dict[int, int] = {}
    led: set[int] = set()
    found_in = (
        _cuts_through_values(anonymizer, [(texts[end], texts[begin]) for end, begin in pairs], 0)
        if pairs
        else {}
    )
    for at in sorted(found_in):
        end, begin = pairs[at]
        if end not in follows and begin not in led:
            follows[end] = begin
            led.add(begin)
    if not follows:
        return None
    order: list[int] = []
    placed: set[int] = set()
    # From each passage that follows no other, then from what is left, a ring of them.
    for first in (*(index for index in range(len(texts)) if index not in led), *range(len(texts))):
        following: int | None = first
        while following is not None and following not in placed:
            order.append(following)
            placed.add(following)
            following = follows.get(following)
    return order


def _digits(text: str) -> int:
    return sum(map(str.isdigit, text))


def _joined(anonymizer: Anonymizer, texts: list[str], apart: Sequence[str]) -> _Document:
    """Put the passages of a document together the way they were cut.

    A splitter that counts characters cuts a PESEL in two and gives the end of one passage again
    at the start of the next. Joined by blank lines, the piece at each end was a number no rule
    knows, and "2529245" went to the index. Passages that overlap are laid over each other, so a
    piece lies inside its value and gets the value's token. Passages of one length in a row, as such
    a splitter makes them, are joined without an overlap too, as they are or by a space, where a
    value is then found across the cut and nothing masked otherwise is lost. All others stay a blank
    line apart, and so do the texts of `apart`, which are no passages.
    """
    joins = [_overlap(before, after) for before, after in pairwise(texts)]
    unsure = [
        index
        for index, shared in enumerate(joins)
        if shared < _OVERLAP
        and _cut_by_length(texts, index)
        and texts[index].strip()
        and texts[index + 1].strip()
    ]
    # A short overlap is one only when every cut has it: "PESEL 5" before "5831..." shares a digit.
    shortest = min((joins[index] for index in unsure), default=0) if len(unsure) > 2 else 0
    if shortest >= _REPEATED_OVERLAP:
        glued = dict.fromkeys(unsure, (shortest, ""))
    else:
        cuts = [(texts[index], texts[index + 1]) for index in unsure]
        found = _cuts_through_values(anonymizer, cuts, shortest, texts) if unsure else {}
        glued = {unsure[at]: way for at, way in found.items()}
    pieces: list[str] = list(texts[:1])
    passages = [(0, len(text)) for text in texts[:1]]
    end = len(texts[0]) if texts else 0
    for index, text in enumerate(texts[1:]):
        shared, between = joins[index], ""
        if shared < _OVERLAP:
            shared, between = glued.get(index, (0, _PASSAGE_BREAK))
        pieces += [between, text[shared:]]
        start = end + len(between) - shared
        end = start + len(text)
        passages.append((start, end))
    for text in apart:
        between = _PASSAGE_BREAK if passages else ""
        pieces += [between, text]
        start = end + len(between)
        end = start + len(text)
        passages.append((start, end))
    return _Document("".join(pieces), passages)


def _cut_by_length(texts: list[str], index: int) -> bool:
    """Whether a passage is as long as one next to it, and the one after it no longer."""
    length = len(texts[index])
    beside = texts[max(index - 1, 0) : index] + texts[index + 1 : index + 2]
    return (
        length >= _SHORTEST_CUT
        and len(texts[index + 1]) <= length
        and any(len(text) == length for text in beside)
    )


def _overlap(before: str, after: str) -> int:
    """Return how many characters end `before` and begin `after`, in time linear in their length."""
    if not before or not after:
        return 0
    if len(after) >= _OVERLAP and after[:_OVERLAP] not in before:
        before = before[1 - _OVERLAP :]  # only a shorter one is possible
    before = before[-len(after) :]
    # Knuth, Morris and Pratt: how much of the beginning of `after` ends at each character.
    borders = [0] * len(after)
    matched = 0
    for index in range(1, len(after)):
        while matched and after[index] != after[matched]:
            matched = borders[matched - 1]
        matched += after[index] == after[matched]
        borders[index] = matched
    matched = 0
    for char in before:
        while matched and (matched == len(after) or char != after[matched]):
            matched = borders[matched - 1]
        matched += char == after[matched]
    return matched


def _cuts_through_values(
    anonymizer: Anonymizer,
    cuts: Sequence[tuple[str, str]],
    overlap: int,
    passages: Sequence[str] = (),
) -> dict[int, tuple[int, str]]:
    """Return, for each cut that runs through a value, what the passages share and are joined by.

    A cut is given as the passage before it and the one after it, and returned by its position.

    The text around every cut is masked as it stands, in two passages, and joined. A way of joining
    counts when a value lies across the cut in it and it masks all that the two passages did beside
    the cut, so it never lets out what was masked without it.

    A name or an address across a cut counts only when one of `passages` holds it whole. Rows of a
    table are of one length as well, and joined, the name that ends a row and the word that begins
    the next read as one name, "Jan Kowalskiklient": that went to the mapping and under the stable
    token, and a name in the row after it could stay in clear. A document a splitter cut names its
    people more than once; where it does not, the two pieces stay apart, as before 0.6.0.
    """
    around = [(before[-_AROUND_A_CUT:], after[:_AROUND_A_CUT]) for before, after in cuts]
    apart = _masked_around(anonymizer, around, (0, _PASSAGE_BREAK))
    found: dict[int, tuple[int, str]] = {}
    ways = [(overlap, "")] * bool(overlap) + [(0, ""), (0, " ")]
    for way in ways:
        joined = _masked_around(anonymizer, around, way)
        for index, ((_, before), (crossing, after)) in enumerate(zip(apart, joined, strict=True)):
            if (
                crossing
                and before <= after
                and all(_stands(*value, passages) for value in crossing)
            ):
                found.setdefault(index, way)
    return found


def _stands(kind: str, value: str, passages: Sequence[str]) -> bool:
    """Whether a value found across a cut is one: not a word, or whole in one of the passages."""
    if kind not in _WORDS:
        return True
    whole = re.compile(rf"(?<!\w){re.escape(value)}(?!\w)")
    return any(whole.search(passage) for passage in passages)


def _masked_around(
    anonymizer: Anonymizer, around: Sequence[tuple[str, str]], way: tuple[int, str]
) -> list[tuple[list[tuple[str, str]], set[int]]]:
    """Mask the text around each cut, joined one way, all of them as one text.

    Returns:
        For each cut, the values that lie across it, each as its type and its text, and which
        characters of the two sides are masked, counted from the start of the first side. With the
        passages apart, only the values that reach the cut count: joining changes how those are
        read, and no others.
    """
    shared, between = way
    joined = [left + between + right[shared:] for left, right in around]
    whole = _PASSAGE_BREAK.join(joined)
    spans = sorted(
        (span.start, span.end, span.entity_type) for span in _mask(anonymizer, whole, {}).spans
    )
    starts, ends = [start for start, _, _ in spans], [end for _, end, _ in spans]
    found = []
    base = 0
    for text, (left, right) in zip(joined, around, strict=True):
        cut = base + len(left)
        crossing: list[tuple[str, str]] = []
        masked: set[int] = set()
        within = slice(bisect_right(ends, base), bisect_left(starts, base + len(text)))
        for start, end, kind in spans[within]:
            if start < cut and end > cut + len(between):
                crossing.append((kind, whole[start:end]))
            if between == _PASSAGE_BREAK and (
                end < cut - _BY_A_CUT or start > cut + len(between) + _BY_A_CUT
            ):
                continue
            masked.update(range(max(start, base) - base, min(end, cut) - base))
            # The characters of the right side, those both sides share counted in each.
            first = cut + len(between) - shared
            masked.update(
                len(left) + at - first
                for at in range(max(start, first), min(end, first + len(right)))
            )
        found.append((crossing, masked))
        base += len(text) + len(_PASSAGE_BREAK)
    return found


class _Replaced(NamedTuple):
    """Every masked range of a document, in order, with the token written in its place.

    Each range is (start, end, the token as written, the key of the mapping restoring reads it
    by). The key is the token itself for a plain token and for a surname's,
    ``<OSOBA_1:nazwisko:celownik>``, which the mapping holds as the text wrote it, and the
    person's for a token with a case: ``<OSOBA_1>`` for ``<OSOBA_1:dopełniacz>``.
    """

    ranges: list[tuple[int, int, str, str]]
    starts: list[int]
    ends: list[int]

    def within(self, start: int, end: int) -> list[tuple[int, int, str, str]]:
        """Return the ranges that overlap `start`..`end`, found by halving, not by reading all."""
        return self.ranges[bisect_right(self.ends, start) : bisect_left(self.starts, end)]


def _replaced(result: AnonymizationResult) -> _Replaced:
    """Return every masked range of the original text with the token written in its place.

    Without pseudonyms, a person named in another case than the form the mapping keeps is written
    with that case, ``<OSOBA_1:dopełniacz>``, and a surname written alone with the person's token,
    ``<OSOBA_1:nazwisko:celownik>``. Looked for as a token without either, neither was found where
    its span was, and a document that named a person so failed to mask.

    Read once per document: each passage reading them all made a document of 3,200 passages
    take 19 s to cut where 800 took 1.4 s.
    """
    ranges: list[tuple[int, int, str, str]] = []
    shift = 0
    for span in result.spans:
        match = CASED_TOKEN_RE.match(result.anonymized, span.start + shift)
        if match is None:  # pragma: no cover - every span was replaced by a token
            raise AssertionError("a masked span is not where its token is")
        key = restoring_key(match, result.mapping) or base_token(match)
        ranges.append((span.start, span.end, match.group(0), key))
        shift += len(match.group(0)) - (span.end - span.start)
    return _Replaced(ranges, [first for first, *_ in ranges], [last for _, last, *_ in ranges])


def _cut(
    result: AnonymizationResult, start: int, end: int, replaced: _Replaced
) -> tuple[str, dict[str, str]]:
    """Return one passage of a masked document, and token -> the value as the passage wrote it."""
    original = result.original
    pieces: list[str] = []
    written: dict[str, str] = {}
    cursor = start
    cut_off: set[str] = set()
    for first, last, token, key in replaced.within(start, end):
        whole = (first, last)
        first, last = max(first, start), min(last, end)
        if first >= last or not original[first:last].strip():
            continue  # outside the passage, or only the blank line between two
        pieces.append(original[cursor:first])
        pieces.append(token)
        # A token read by its own key, a surname's as well, is put back as held: the words
        # written. One with a case, "<OSOBA_1:dopełniacz>", is read by its person's token, whose
        # value restoring declines, and masking writes the case only where declining the form the
        # document's mapping keeps gives exactly the words written. So the passage keeps that form
        # there and comes back as written. Kept as written, the words would stand for the plain
        # token after them too: "<OSOBA_1:mianownik> podpisał umowę <OSOBA_1>", where the document
        # keeps "Jana Kowalskiego", would give "Jan Kowalski" twice.
        value = original[first:last] if key == token else result.mapping[key]
        # A value cut off at the edge of the passage gives way to the same value written whole.
        if key not in written or (key in cut_off and len(value) > len(written[key])):
            written[key] = value
            cut_off.discard(key)
            if key == token and (first, last) != whole:
                cut_off.add(key)
        cursor = last
    pieces.append(original[cursor:end])
    passage = "".join(pieces)
    for token in tokens_in(passage):
        held = result.mapping.get(token)
        if token not in written and held is not None:
            # A token the passage held already, a placeholder, or the person whose surname the
            # passage names alone, for an answer that writes the person's token.
            written[token] = held
    return passage, written


def _entries(
    pseudonyms: Pseudonyms, mapping: Mapping[str, str], nominatives: Mapping[str, str]
) -> dict[str, StoredValue]:
    """Return what the store keeps for each token of a mapping; placeholders are left out.

    A token a surname's case took from the store, as in `nominatives`, is kept for the surname
    it stands for, as the store holds it: "Kozieł", not "Koziołowi".
    """
    entries: dict[str, StoredValue] = {}
    for token, value in mapping.items():
        entity_type = type_of(token)
        if entity_type is None or value == token:
            continue
        value = nominatives.get(token, value)
        fingerprint = pseudonyms.fingerprint(value, entity_type)
        shown = base_form(value, entity_type)
        # The form shown is read back as a value of its token when masked text is indexed again:
        # "Wichrowski" for a "wichrowski" written small is another value, and met as a collision.
        if shown != value and pseudonyms.fingerprint(shown, entity_type) != fingerprint:
            shown = value
        entries[token] = StoredValue(shown, fingerprint)
    return entries


class _Renamed(NamedTuple):
    """The token a lone surname's case takes from the store, and the surname it stands for."""

    token: str
    surname: str


def _nominatives(renamed: Mapping[str, _Renamed]) -> dict[str, str]:
    return {new.token: new.surname for new in renamed.values()}


def _swap_tokens(text: str, renamed: Mapping[str, _Renamed]) -> str:
    return _TOKEN_RE.sub(lambda match: _token_for(match[0], renamed), text)


def _token_for(token: str, renamed: Mapping[str, _Renamed]) -> str:
    new = renamed.get(token)
    return token if new is None else new.token


def _swap_keys(mapping: Mapping[str, str], renamed: Mapping[str, _Renamed]) -> dict[str, str]:
    """Return `mapping` with the tokens renamed; where two meet, the first spelling stays."""
    swapped: dict[str, str] = {}
    for token, value in mapping.items():
        swapped.setdefault(_token_for(token, renamed), value)
    return swapped


def _renamed_result(
    result: AnonymizationResult, renamed: Mapping[str, _Renamed]
) -> AnonymizationResult:
    if not renamed:
        return result
    return replace(
        result,
        anonymized=_swap_tokens(result.anonymized, renamed),
        mapping=_swap_keys(result.mapping, renamed),
    )


def _renamed_chunks(masked: MaskedChunks, renamed: Mapping[str, _Renamed]) -> MaskedChunks:
    if not renamed:
        return masked
    return MaskedChunks(
        texts=[_swap_tokens(text, renamed) for text in masked.texts],
        mappings=[_swap_keys(mapping, renamed) for mapping in masked.mappings],
        mapping=_swap_keys(masked.mapping, renamed),
    )


def _surnames(pseudonyms: Pseudonyms, mapping: Mapping[str, str]) -> dict[str, StoredValue]:
    """Return a store entry for the surname of every person in a mapping, written alone or not.

    A question names a person by the surname alone more often than a document does: "Co podpisał
    Kowalczyk?" after "Umowę podpisał Jan Kowalczyk." found nothing and sent the surname, since the
    store held only the full name. Only a surname next to a first name the rules know counts, as a
    guess of a language model is no evidence that the other word is a surname.
    """
    entries: dict[str, StoredValue] = {}
    for token, value in mapping.items():
        if type_of(token) != "PERSON" or value == token:
            continue
        for part in known_parts(value, "PERSON", trusted=False):
            entries.setdefault(
                pseudonyms.token(part, "PERSON"),
                StoredValue(base_form(part, "PERSON"), pseudonyms.fingerprint(part, "PERSON")),
            )
    return entries


def _record_collisions(
    pseudonyms: Pseudonyms, entries: Mapping[str, StoredValue], held: Mapping[str, StoredValue]
) -> bool:
    """Record every token the store holds for another value; return whether there was one."""
    found = False
    for token, entry in held.items():
        if token in entries and entry.fingerprint != entries[token].fingerprint:
            pseudonyms.record_collision(token, entry.fingerprint)
            found = True
    return found


def _record_local_collisions(pseudonyms: Pseudonyms, mapping: Mapping[str, str]) -> None:
    """Record the collisions one document settled itself, so every other text settles them alike.

    Two values of one document with one token were told apart there: the second got a longer token.
    Without a record, a question naming the second value alone would get the shorter one.
    """
    for token, value in mapping.items():
        entity_type = type_of(token)
        if entity_type is None or value == token:
            continue
        expected = pseudonyms.token(value, entity_type)
        owner = mapping.get(expected)
        if expected != token and owner is not None and owner != expected:
            pseudonyms.record_collision(expected, pseudonyms.fingerprint(owner, entity_type))


class _StoreHits(Guard):
    """Reports the values a text names that the mapping store already holds a token for."""

    name = "mapping_store"

    def __init__(self, hits: Mapping[str, list[Span]]) -> None:
        self._hits = hits

    def detect(self, text: str, enabled: set[str]) -> list[Span]:
        """Return the hits found in this text, whatever types are enabled: they are known values."""
        return list(self._hits.get(text, ()))


@dataclass(frozen=True)
class _Found:
    """What the store knows of a text: the anonymizer to mask it with, and the surnames' cases.

    `surnames` holds each lone word in a case the rules cannot read, lowercase, with the token of
    the one surname the store holds that it is a case of.
    """

    masker: Anonymizer
    surnames: Mapping[str, _Renamed]

    def renames(self, mapping: Mapping[str, str], before: Mapping[str, str]) -> dict[str, _Renamed]:
        """Return the new tokens of a masked mapping that take a stored surname's token instead.

        A word that is a case of a person the text or the conversation names, other than the one
        the store holds, stays that person's: after "Jan Kozioł", "Koziołowi" is his, not the
        stored Adam Kozieł's, and taking Kozieł's token joined the two in every search.
        """
        if not self.surnames:
            return {}
        people = [_Person.of(value) for token, value in mapping.items() if _named(token, value)]
        renamed: dict[str, _Renamed] = {}
        for token, value in mapping.items():
            word = value.strip().lower()
            new = self.surnames.get(word)
            if new is None or token in before or token == new.token or type_of(token) != "PERSON":
                continue
            surname = new.surname.lower()
            if all(surname in person.words for person in people if person.names(word)):
                renamed[token] = new
        return renamed


def _named(token: str, value: str) -> bool:
    """Whether a mapping holds a person's name of two words or more for `token`."""
    return type_of(token) == "PERSON" and value != token and len(value.split()) > 1


@dataclass(frozen=True)
class _Person:
    """A person a text names: the parts of the name and the forms of its surname, lowercase."""

    parts: frozenset[str]
    words: frozenset[str]

    @classmethod
    def of(cls, value: str) -> _Person:
        parts = {part.lower() for part in known_parts(value, "PERSON", trusted=False)}
        forms = {form.lower() for form in known_forms(value, "PERSON", trusted=False)}
        return cls(frozenset(parts), frozenset(parts | forms))

    def names(self, word: str) -> bool:
        """Whether a lowercase word is one of the person's words or a part with an ending."""
        return word in self.words or any(
            len(part) >= _SHORTEST_PART and word.startswith(part) for part in self.parts
        )


#: A part this long or longer names its person with an ending glued on: "Lisowi" is Lis's.
_SHORTEST_PART = 3


def _with_store_hits(
    anonymizer: Anonymizer, pseudonyms: Pseudonyms, texts: Sequence[str], store: MappingStore
) -> _Found:
    """Return the anonymizer with one more guard: the values of `texts` the store knows.

    A surname written alone, "Co podpisał Kowalczyk?", is a name no rule reads, and a question
    that sent it in the clear also found nothing. Its token is computed for every run of up to four
    words that could be a name, and the ones the store holds for the same value are masked like
    any detection, so the question gets the token the documents have. A capitalised word alone
    counts only when it is no bare first name, as a lowercase one never does.

    A surname in a case the rules cannot read, "Koziołowi" or "Kozieła" after "Adam Kozieł" was
    stored, is looked up by the nominatives it may come from, so it is masked as well, and it
    takes the stored surname's token, so a search for the person finds it: the store tells which
    of "Kozieł" and "Kozioł" the word is, where no rule could. Where the store holds two of them,
    or the word's own spelling, the word keeps the token that spelling gives.
    """
    wanted = _wanted(pseudonyms, texts)
    return _found(anonymizer, pseudonyms, wanted, _get(store, list(wanted)))


def _found(
    anonymizer: Anonymizer, pseudonyms: Pseudonyms, wanted: _Wanted, held: Mapping[str, StoredValue]
) -> _Found:
    """Return what `held` tells of the runs of `wanted`: the anonymizer, and the surnames' cases."""
    hits, surnames = _hits(pseudonyms, wanted, held)
    return _Found(_with_hits(anonymizer, hits), surnames)


def _with_hits(anonymizer: Anonymizer, hits: Mapping[str, list[Span]]) -> Anonymizer:
    """The anonymizer with the store's hits as one more guard, or as it is without any."""
    from polanon import Anonymizer as Facade  # the facade imports this module

    if not hits:
        return anonymizer
    return Facade(
        [*anonymizer.guards, _StoreHits(hits)],
        enabled=anonymizer.enabled,
        allowlist=anonymizer.allowlist,
        pseudonyms=anonymizer.pseudonyms,
        institutions=anonymizer.institutions,
    )


def _index_pass(
    found: _Found, pseudonyms: Pseudonyms, document: _Document, before: Mapping[str, str]
) -> tuple[MaskedChunks, AnonymizationResult, dict[str, StoredValue]]:
    """Mask a document's passages; return them, the result for the whole, and what to store."""
    masked, result = _masked_chunks(found.masker, document, before)
    renamed = found.renames(masked.mapping, before)
    masked = _renamed_chunks(masked, renamed)
    entries = _entries(pseudonyms, masked.mapping, _nominatives(renamed))
    return masked, result, _surnames(pseudonyms, masked.mapping) | entries


def _left_in_the_clear(
    hits: Mapping[str, list[Span]], result: AnonymizationResult, text: str
) -> bool:
    """Whether a hit lies anywhere outside the ranges `result` masked in `text`.

    The hits are spans of the text as the guards read it, so a soft hyphen or a combining accent
    inside a surname does not hide it; each is taken back to the original and looked up among the
    masked ranges by halving, so a document of thousands of names costs no more than reading them.
    """
    if not hits:
        return False
    view = detection_view(text)
    masked = sorted((span.start, span.end) for span in result.spans)
    starts = [start for start, _ in masked]
    for spans in hits.values():
        for span in spans:
            hit = span if view is None else view.to_original(span)
            at = bisect_right(starts, hit.start) - 1
            if at < 0 or masked[at][1] < hit.end:
                return True
    return False


#: Token -> every run of words of a text that would get it: (the text as read, start, end, type,
#: and the value the token is of: the run as written, or a nominative it may be a case of).
_Wanted = dict[str, list[tuple[str, int, int, str, str]]]


def _wanted(pseudonyms: Pseudonyms, texts: Sequence[str]) -> _Wanted:
    """Return the token of every run of words in `texts` that could be a name, of each type.

    A lone word in a case the rules cannot read is wanted by the nominatives it may come from as
    well. The expensive part of a lookup, a keyed hash per run and type, so it is done once per
    text.
    """
    wanted: _Wanted = {}
    for text in texts:
        view = detection_view(text)
        seen = text if view is None else view.text
        for start, end in _candidates(seen):
            written = seen[start:end]
            for entity_type in _LOOKED_UP:
                token = pseudonyms.token(written, entity_type)
                wanted.setdefault(token, []).append((seen, start, end, entity_type, written))
            nominatives = _surnames_declined(written)
            # "Kozła widziałem" opens a sentence, "Sokołów Podlaski" is a town.
            if nominatives and capital_tells_a_name(seen, start, end):
                for surname in nominatives:
                    token = pseudonyms.token(surname, "PERSON")
                    wanted.setdefault(token, []).append((seen, start, end, "PERSON", surname))
    return wanted


def _hits(
    pseudonyms: Pseudonyms, wanted: _Wanted, held: Mapping[str, StoredValue]
) -> tuple[dict[str, list[Span]], dict[str, _Renamed]]:
    """Return the runs of `wanted` whose token `held` has for the same value, as spans per text.

    Also return each lone word found as a case of one stored surname only, lowercase, with that
    surname's token: a word found as written too, or as a case of two, keeps its own.
    """
    hits: dict[str, set[Span]] = {}
    as_written: set[str] = set()
    declined: dict[str, set[_Renamed]] = {}
    # A name is written many times in a document; its fingerprint is a keyed hash, taken once.
    fingerprints: dict[tuple[str, str], str] = {}
    for token, entry in held.items():
        for seen, start, end, entity_type, value in wanted.get(token, ()):
            key = (value, entity_type)
            if key not in fingerprints:
                fingerprints[key] = pseudonyms.fingerprint(*key)
            if fingerprints[key] != entry.fingerprint:
                continue
            hits.setdefault(seen, set()).add(Span(start, end, entity_type, 0.9, _StoreHits.name))
            word = seen[start:end].lower()
            if value == seen[start:end]:
                as_written.add(word)
            else:
                declined.setdefault(word, set()).add(_Renamed(token, value))
    surnames = {
        word: next(iter(found))
        for word, found in declined.items()
        if word not in as_written and len({new.token for new in found}) == 1
    }
    return {seen: sorted(spans) for seen, spans in hits.items()}, surnames


def _candidates(text: str) -> list[tuple[int, int]]:
    """Return every run of one to four words of `text` that could be a name, outside its tokens."""
    tokens = Ranges(match.span() for match in _TOKEN_RE.finditer(text))
    words = [
        match for match in _WORD.finditer(text) if not tokens.overlaps(match.start(), match.end())
    ]
    runs: list[tuple[int, int]] = []
    for first, word in enumerate(words):
        if _canonical._is_title(word.group(0)):
            continue  # "Pani Nowak" is looked up as "Nowak", so the title stays in the text
        for last in range(first, min(first + _LONGEST, len(words))):
            gap = text[words[last - 1].end() : words[last].start()]
            if last > first and _GAP.fullmatch(gap) is None:
                break
            if last > first or _could_be_named_alone(word.group(0)):
                runs.append((word.start(), words[last].end()))
    return runs


def _surnames_declined(written: str) -> list[str]:
    """Return the nominatives a lone word may be a case of, when the rules cannot read it.

    "Wróbla" or "Kowalczykowi" give their surname's token anyway, since the rules read them;
    "Koziołowi" gives "Kozieł", "Kozioł" and "Koziół" to look up.
    """
    if _WORD.fullmatch(written) is None or _canonical._surname(written):
        return []
    return noun_surname_nominatives(written)


def _could_be_named_alone(word: str) -> bool:
    """Whether one word on its own could be a value: capitalised, and no bare first name."""
    if len(word) < 3 or not word[0].isupper():
        return False
    return bool(_canonical._surname(word)) or not _canonical._first_name(word)
