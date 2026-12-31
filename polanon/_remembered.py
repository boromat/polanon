"""What a guard remembers a text by: a digest under a key of this process, apart for each client.

The spaCy guard and the arbiter remember what they found in a text, since a chat sends its whole
history with every call, and :class:`RulesMemory` remembers beside them what the rules found. Two
things follow from remembering, and this module narrows both:

- A plain SHA-256 of a short text names it: every PESEL can be hashed in under a second. The digest
  is an HMAC under a key drawn when the process starts, so one that got out of the process, into a
  crash report say, cannot be matched against guesses. Whoever reads the whole memory of the process
  finds the key there too.
- A text read before is answered sooner, which tells whoever shares the memory that somebody sent
  it. What one client sent is remembered for that client alone: see :func:`remembered_for`.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import secrets
import threading
from collections import OrderedDict
from collections.abc import Iterator
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Protocol

from polanon.types import Span

_KEY = secrets.token_bytes(32)

_client: ContextVar[str] = ContextVar("polanon_client", default="")


@contextlib.contextmanager
def remembered_for(client: str) -> Iterator[None]:
    """Remember the texts masked inside for `client` alone, and find only what it sent before.

    It holds for the calling thread and for what :func:`asyncio.to_thread` starts from it.
    """
    before = _client.set(client)
    try:
        yield
    finally:
        _client.reset(before)


def text_digest(text: str) -> str:
    """The digest a text is remembered by, for the client it is masked for."""
    # The client is hashed first, to one length, so no client and text read as another pair.
    client = hashlib.sha256(_client.get().encode("utf-8", "surrogatepass")).digest()
    return hmac.new(_KEY, client + text.encode("utf-8", "surrogatepass"), "sha256").hexdigest()


#: How many spans of the rules are remembered at most, about 17 MB of them: a text is a digest, but
#: a list of thousands of people is thousands of spans.
SPANS_KEPT = 100_000

#: Guards the memory of every anonymizer, as the guards of a model share one lock of theirs.
_LOCK = threading.Lock()


class HasCacheTexts(Protocol):
    """What tells how many texts to remember: the guard of a language model."""

    cache_texts: int


@dataclass
class TextsKept:
    """How many texts to remember where no guard of a model tells: a gateway of rules alone."""

    cache_texts: int


class RulesMemory:
    """What the rules found in the latest texts, for a chat's history that comes with every call.

    A guard of rules reads nothing but the text and the entity types, so the same two give the
    same spans. Those are kept, places in the text and types, under the digest of the text and the
    set of types: a type switched on or off since is another key. What decides after the guards,
    the allowlist, the values of the conversation and `institutions`, is no part of what is
    remembered and is asked anew each time.

    It remembers as many texts as the guard of the language model does, asked at every text, so
    ``cache_texts = 0`` there turns both off, and at most :data:`SPANS_KEPT` spans.
    """

    def __init__(self, limit: HasCacheTexts) -> None:
        """Remember as many texts as `limit` says when a text is read."""
        self._limit = limit
        #: The types asked for last, one set for all the texts: a set for each took 2 KB of each.
        self._enabled: frozenset[str] = frozenset()
        self._clear()

    def _clear(self) -> None:
        self._texts: OrderedDict[tuple[str, frozenset[str]], dict[str, tuple[Span, ...]]]
        self._texts = OrderedDict()
        self._spans = 0

    def __getstate__(self) -> dict[str, object]:
        """Copy the limit alone: what one process read is under a key another does not have."""
        return {"limit": self._limit}

    def __setstate__(self, state: dict[str, HasCacheTexts]) -> None:
        """Start empty, with the limit copied."""
        self.__init__(state["limit"])  # type: ignore[misc]

    def key(self, text: str, enabled: set[str]) -> tuple[str, frozenset[str]] | None:
        """The key of a text read for `enabled`, or None, and nothing kept, when it is off."""
        if self._limit.cache_texts > 0:
            # Read once: another thread may ask for other types meanwhile, and their set in this
            # key would give what was found for them.
            types = self._enabled
            if enabled != types:
                types = self._enabled = frozenset(enabled)
            return text_digest(text), types
        with _LOCK:
            self._clear()
        return None

    def found(self, key: tuple[str, frozenset[str]], guard: str) -> list[Span] | None:
        """What `guard` found in a text read before, or None."""
        with _LOCK:
            by_guard = self._texts.get(key)
            if by_guard is None or guard not in by_guard:
                return None
            self._texts.move_to_end(key)
            return list(by_guard[guard])

    def keep(self, key: tuple[str, frozenset[str]], guard: str, spans: list[Span]) -> None:
        """Remember what `guard` found, and drop the oldest texts beyond the limits."""
        with _LOCK:
            by_guard = self._texts.setdefault(key, {})
            self._spans += len(spans) - len(by_guard.get(guard, ()))
            by_guard[guard] = tuple(spans)
            self._texts.move_to_end(key)
            while self._texts and (
                len(self._texts) > self._limit.cache_texts or self._spans > SPANS_KEPT
            ):
                _, dropped = self._texts.popitem(last=False)
                self._spans -= sum(map(len, dropped.values()))
