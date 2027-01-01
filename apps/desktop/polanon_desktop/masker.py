"""Masking with one register of labels: what a case of files and a conversation have in common.

A register only grows. A label that was shown or sent once stands for the same value for as long as
the case or the conversation lives, whatever is added, hidden, uncovered or removed, so whatever
comes back with that label is restored right.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, Any, TypeVar

from polanon import (
    Allowlist,
    AnonymizationResult,
    Anonymizer,
    DenylistGuard,
    mask_known_values,
)
from polanon.policy import LABEL_TO_ENTITY

if TYPE_CHECKING:
    from polanon_desktop.session import Engine

_Result = TypeVar("_Result", bound=AnonymizationResult)

#: A token as PolAnon and a model write it: <OSOBA_1>, <OSOBA_1:celownik> for a name in another
#: case, <OSOBA_1:nazwisko> and <OSOBA_1:nazwisko:celownik> for the surname alone.
TOKEN = re.compile(r"<[A-Z_]+_\d+(?::[a-ząćęłńóśźż]+){0,2}>")
#: The token alone, as the mapping names it, and its label.
TOKEN_NAME = re.compile(r"<([A-Z_]+)_\d+")

#: The longest word a person may hide or leave.
MAX_TERM_CHARS = 200
#: The types an allowlist may release; see polanon.allowlist for why there are no others.
_NAME_TYPES = frozenset({"PERSON", "ORG", "LOCATION", "OTHER"})

#: Why a word named under "Don't hide this" stays hidden. The page has a sentence for each.
INVALID = "invalid"  # one character, or a label in place of a word
YOURS = "yours"  # on the person's own list of words to hide
IDENTIFIER = "identifier"  # a number, an address, an e-mail: never released
PERSON = "person"  # the name rules have evidence that this is somebody
PART = "part"  # only a piece of a longer hidden name
NOT_HIDDEN = "not_hidden"  # nothing hides it
STILL_HIDDEN = "still_hidden"  # any other reason the engine keeps it
TOO_MANY = "too_many"  # the list is full


class Register:
    """Every label of the case with its value, and which of the values are masked at present.

    A label is never given to a second value. A value that is no longer masked, such as a word
    taken off the person's list, keeps its label: the engine is told the label stands for itself,
    which is how it reserves one, and the value gets the same label should it be found again.
    """

    def __init__(self) -> None:
        """Start with no labels."""
        self.values: dict[str, str] = {}
        self._retired: set[str] = set()
        #: Labels that never rest, for the engine found their values by itself.
        self.pinned: set[str] = set()
        #: Goes up with each change of what is masked.
        self.version = 0

    def saved(self) -> dict[str, Any]:
        """Everything in it, to be written down."""
        return {"values": dict(self.values), "retired": sorted(self._retired)}

    @classmethod
    def from_saved(cls, saved: Any) -> Register:
        """The register :meth:`saved` gave."""
        register = cls()
        register.values = {str(token): str(value) for token, value in saved["values"].items()}
        register._retired = {str(token) for token in saved["retired"]}
        return register

    def reserve(self, tokens: Iterable[str]) -> None:
        """Give these labels to nobody: a model made them up, and an old answer would change."""
        for token in tokens:
            self.values.setdefault(token, token)

    def active(self, allowed: Allowlist | None, back: Iterable[str] = ()) -> dict[str, str]:
        """The mapping to mask with, without the names `allowed` leaves, except those in `back`."""
        returned = set(back)
        return {
            token: token if self._resting(token, value, allowed, returned) else value
            for token, value in self.values.items()
            # A surname's label belongs to its person's, which reserves the number.
            if _base(token) == token or not self._resting(token, value, allowed, returned)
        }

    def _resting(self, token: str, value: str, allowed: Allowlist | None, back: set[str]) -> bool:
        base = _base(token)
        if token in back or base in back or base in self.pinned:
            return False
        if token in self._retired or base in self._retired:
            return True
        return allowed is not None and (
            allowed.allows(value) or allowed.allows(self.values.get(base, value))
        )

    def known_again(self, mapping: dict[str, str], given: dict[str, str]) -> set[str]:
        """The resting labels whose values masking just found again and gave new ones."""
        fresh = {
            (_label(token), folded(value))
            for token, value in mapping.items()
            if token not in given and value != token
        }
        return {
            token
            for token, value in self.values.items()
            if ":" not in token
            and given[token] == token
            and value != token
            and (_label(token), folded(value)) in fresh
        }

    def take(self, mapping: dict[str, str], back: Iterable[str]) -> None:
        """Take over the labels masking added."""
        returned = {token for token in back if token in self._retired}
        added = {token: value for token, value in mapping.items() if token not in self.values}
        self._retired -= returned
        self.values.update(added)
        if returned or added:
            self.version += 1

    def pin(self, tokens: Iterable[str]) -> None:
        """Let exactly these labels never rest."""
        pinned = set(tokens)
        if pinned != self.pinned:
            self.pinned = pinned
            self.version += 1

    def add(self, label: str, value: str) -> None:
        """Give a value a label of its own."""
        taken = [
            int(token[1:-1].rpartition("_")[2])
            for token in self.values
            if ":" not in token and _label(token) == label
        ]
        self.values[f"<{label}_{max(taken, default=0) + 1}>"] = value
        self.version += 1

    def may_rest(self, allowed: Allowlist | None) -> dict[str, str]:
        """The labels that would rest if none were pinned, with their values."""
        return {
            token: value
            for token, value in self.values.items()
            if ":" not in token
            and value != token
            and (token in self._retired or (allowed is not None and allowed.allows(value)))
        }

    def retire(self, tokens: Iterable[str]) -> None:
        """Stop masking the values of these labels, unless masking finds them by itself."""
        given = {token for token in tokens if token in self.values} - self._retired
        if given:
            self._retired |= given
            self.version += 1

    def retire_none(self) -> None:
        """Mask the value of every label again."""
        self._retired.clear()
        self.version += 1


class Masker:
    """An engine with one register, and the words a person hides or leaves. Not for two threads."""

    def __init__(
        self,
        engine: Engine,
        hidden: Iterable[str] = (),
        kept: Iterable[str] = (),
        register: Register | None = None,
    ) -> None:
        """Start with an empty register, or go on with an earlier one."""
        self._engine = engine
        self.register = Register() if register is None else register
        #: Goes up with each change of the words.
        self.words = 0
        self.set_words(hidden, kept)

    def set_words(self, hidden: Iterable[str], kept: Iterable[str]) -> None:
        """Replace the words to hide and those to leave. Their labels stay their own."""
        self.hidden, self.kept = list(hidden), list(kept)
        self.words += 1
        self.allowed = Allowlist(self.kept) if self.kept else None
        self.anonymizer = self._engine.anonymizer(self.hidden, self.kept)
        self._for_names = self._engine.anonymizer(self.hidden, self.kept, with_ner=False)
        #: The engine without the words the person hides.
        self.alone = self._engine.anonymizer((), self.kept)
        self._by_hand = Anonymizer([DenylistGuard(self.hidden)]) if self.hidden else None

    def active(self) -> dict[str, str]:
        """The mapping to mask with now: a label that rests stands for itself in it."""
        return self.register.active(self.allowed)

    def with_register(
        self, run: Callable[[dict[str, str]], _Result], check: Callable[[], None] = lambda: None
    ) -> _Result:
        """Mask with the register's labels, and take the new ones into it.

        A value that rested and was found again would get a second label. It is masked once more
        with its own. `check` may raise before each pass, and before anything is taken over.
        """
        back: set[str] = set()
        while True:
            check()
            given = self.register.active(self.allowed, back)
            result = run(given)
            again = self.register.known_again(result.mapping, given) - back
            if not again:
                check()
                self.register.take(result.mapping, back)
                return result
            back |= again

    def mask(self, text: str, check: Callable[[], None] = lambda: None) -> str:
        """Mask one text."""
        return self.with_register(
            lambda mapping: self.anonymizer.anonymize_sync(text, mapping), check
        ).anonymized

    def mask_name(self, stem: str, check: Callable[[], None] = lambda: None) -> str:
        """Mask the name of a file, without its ending. With nothing to hide it stays as it is."""
        plain = readable(stem)
        masked = self.with_register(
            lambda mapping: self._for_names.anonymize_sync(plain, mapping), check
        ).anonymized
        return stem if masked == plain else masked

    def cover(self, text: str) -> str:
        """Hide in a text that was masked before what is known, or hidden by hand, only since."""
        covered = mask_known_values(text, self.active())
        by_hand = self._by_hand
        if by_hand is None:
            return covered
        return self.with_register(
            lambda mapping: by_hand.anonymize_sync(covered, mapping)
        ).anonymized

    def retire_words(self, words: Iterable[str]) -> None:
        """Let the labels of words taken off the list rest, unless the engine finds them itself."""
        gone = {folded(word) for word in words}
        self.register.retire(
            [t for t, value in self.register.values.items() if folded(value) in gone]
        )

    def hides_by_hand(self, text: str) -> bool:
        """Whether a word of the person's own list is in `text`."""
        return self._by_hand is not None and bool(self._by_hand.anonymize_sync(text).mapping)

    def is_hidden_by_hand(self, word: str) -> bool:
        """Whether the person's own list hides `word`."""
        allowed = Allowlist([word])
        return any(allowed.allows(term) for term in self.hidden)

    def refusal(
        self,
        word: str,
        kept: list[str],
        texts: Iterable[str],
        check: Callable[[], None] = lambda: None,
    ) -> str:
        """Why leaving `word` would uncover nothing in `texts`, or "" when it uncovers it."""
        allowed = Allowlist([word])
        if not usable(word) or not allowed:
            return INVALID
        if self.is_hidden_by_hand(word):
            return YOURS
        texts = list(texts)
        before = self._trial(kept, texts, check)
        whole = tokens_for(allowed, before)
        alone = self._tokens_alone(word, kept, before)
        if not whole and not alone:
            return _reason_for_a_part(word, before) or NOT_HIDDEN
        after = self._trial([*kept, word], texts, check)
        left = tokens_for(allowed, after) | self._tokens_alone(word, [*kept, word], after)
        if left:
            return reason(left)
        return "" if whole else _reason_for_a_part(word, after)

    def _trial(
        self, kept: list[str], texts: list[str], check: Callable[[], None]
    ) -> dict[str, str]:
        """The labels `texts` would show if `kept` were left; nothing is remembered."""
        anonymizer = self._engine.anonymizer(self.hidden, kept)
        mapping = self.register.active(Allowlist(kept) if kept else None)
        used: set[str] = set()
        for text in texts:
            check()
            result = anonymizer.anonymize_sync(text, mapping)
            mapping = dict(result.mapping)
            used |= tokens_in(result.anonymized)
        return {token: mapping[token] for token in mapping if _base(token) in used}

    def _tokens_alone(self, word: str, kept: list[str], mapping: dict[str, str]) -> set[str]:
        """The tokens `word` becomes by itself: a form the mapping has under another one."""
        anonymizer = self._engine.anonymizer(self.hidden, kept)
        masked = anonymizer.anonymize_sync(word, mapping).anonymized
        return {match.group() for match in TOKEN.finditer(masked)}


def restored_segments(text: str, mapping: dict[str, str]) -> list[list[str | None]]:
    """Put the real values back into an answer, as [text, token or None] segments.

    polanon restores each token itself, so the page can highlight what came back. Should the
    pieces ever disagree with restoring the whole text, the whole text wins, without highlights.
    """
    whole = Anonymizer.restore(text, mapping)
    segments: list[list[str | None]] = []
    last = 0
    for match in TOKEN.finditer(text):
        value = Anonymizer.restore(match.group(), mapping)
        if value == match.group():
            continue
        segments.append([text[last : match.start()], None])
        segments.append([value, match.group()])
        last = match.end()
    segments.append([text[last:], None])
    if "".join(piece or "" for piece, _ in segments) != whole:
        return [[whole, None]]
    return segments


def tokens_in(masked: str) -> set[str]:
    """The labels in a masked text, each as the mapping names it."""
    return {f"{match.group()}>" for match in TOKEN_NAME.finditer(masked)}


def _base(token: str) -> str:
    """<OSOBA_1> for <OSOBA_1:nazwisko:celownik>."""
    return f"{token.partition(':')[0]}>" if ":" in token else token


def _label(token: str) -> str:
    return token[1:].rpartition("_")[0]


def folded(value: str) -> str:
    """A value for comparing: without regard to case and to how many spaces are in it."""
    return " ".join(value.split()).casefold()


def readable(stem: str) -> str:
    """A file's name as words: in "Umowa_Jan-Kowalski" no rule sees the name through the marks."""
    return re.sub(r"(?<=[^\W\d_])[-.](?=[^\W\d_])", " ", stem.replace("_", " "))


def usable(word: str) -> bool:
    """A label is no word of the text, and one character would match half of it."""
    return len(word) >= 2 and not TOKEN_NAME.search(word)


def tokens_for(allowed: Allowlist, mapping: dict[str, str]) -> set[str]:
    """The tokens of the values that `allowed` names."""
    return {token for token, value in mapping.items() if allowed.allows(value)}


def _types(tokens: Iterable[str]) -> set[str]:
    labels = (TOKEN_NAME.match(token) for token in tokens)
    return {LABEL_TO_ENTITY.get(match.group(1), "") for match in labels if match}


def reason(tokens: set[str]) -> str:
    """Why the values of these tokens stay hidden."""
    types = _types(tokens)
    if types - _NAME_TYPES:
        return IDENTIFIER
    return PERSON if "PERSON" in types else STILL_HIDDEN


def _reason_for_a_part(word: str, mapping: dict[str, str]) -> str:
    """Why a word that is only a piece of hidden values stays, or "" when it is in none."""
    piece = re.compile(rf"(?<!\w){re.escape(word)}(?!\w)", re.IGNORECASE)
    holders = {token for token, value in mapping.items() if piece.search(value)}
    if not holders:
        return ""
    return IDENTIFIER if _types(holders) - _NAME_TYPES else PART
