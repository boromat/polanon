r"""Restore original values inside a streamed response without breaking tokens across chunks.

A provider streams arbitrary fragments, so ``<OSOBA_1>`` can arrive as ``<OSO`` + ``BA_1>``. The
restorer buffers any trailing fragment that could still grow into a token and emits the rest.

A model may write a person's token with the case the sentence needs after a colon, as in
``<OSOBA_1:wołacz>``; the name then comes back declined, as :func:`restored` describes. A
surname's token, ``<OSOBA_1:nazwisko:celownik>``, gives the surname alone, and a company's
``<FIRMA_1:nazwa>`` the name without its legal form.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import Protocol

from polanon._company_names import company_name
from polanon._inflection import CASE_NAMES, case_of, inflected, surname
from polanon.policy import CASED_TOKEN_PATTERN, COMPANY_NAME, LABEL_TO_ENTITY, SURNAME
from polanon.types import check_function, check_mapping

#: A token as an answer may hold it: ``<OSOBA_1>``, or with a case after a colon,
#: ``<OSOBA_1:wołacz>``, or a surname's, ``<OSOBA_1:nazwisko>`` or ``<OSOBA_1:nazwisko:celownik>``.
RESTORED_TOKEN_PATTERN = CASED_TOKEN_PATTERN
_TOKEN_RE = re.compile(RESTORED_TOKEN_PATTERN)
#: A trailing fragment that may still become a token, e.g. "<", "<OSOB", "<OSOBA_1", "<OSOBA_1:wo",
#: "<OSOBA_1:nazwisko:cel".
_PARTIAL_RE = re.compile(r"<[A-Z_]*\d*(?::[^\W\d_]*){0,2}$")
#: Longest fragment held back for the built-in labels; beyond this it cannot be a token any more.
#: A custom entity type can have a longer label, so a mapping with longer tokens raises the limit.
_MAX_PARTIAL = 32
#: The longest a token's colon and what follows it may be. The longest a case adds is
#: ":nazwisko:miejscownik"; a model may write a longer word there, "dopełniaczliczbypojedynczej",
#: and up to this length its token is restored without a case. A longer one stays as written, in a
#: whole text as in a stream, which cannot hold a fragment back for ever.
_CASE_ROOM = 64
#: The Polish name of a case, as a mapping's key writes it, by the case.
_CASE_NAMED = {case: name for name, case in CASE_NAMES.items()}


class _Values(Protocol):
    def get(self, token: str, /) -> str | None: ...


def restored(
    text: str,
    mapping: _Values,
    *,
    escape: Callable[[str], str] | None = None,
    as_held: bool = False,
) -> str:
    """Put the original values back in place of the tokens `mapping` knows; others stay.

    A token with a case, ``<OSOBA_1:wołacz>``, gives a person's name declined into it: "Janie
    Kowalski" for "Jana Kowalskiego". A value that cannot be declined for sure, and a case Polish
    does not have, give the value as written, and the case is dropped.

    A surname's token gives the surname alone: what the mapping holds for it where it holds the
    token, as the masking wrote it, and otherwise the surname of the person's value, declined into
    the case after it: ``<OSOBA_1:nazwisko:celownik>`` is "Kowalskiemu" for "Jan Kowalski". A name
    whose surname cannot be told for sure gives the whole value, declined if it can be. So does a
    company's bare name, ``<FIRMA_1:nazwa>``: what the mapping holds for it, or the company's name
    without its legal form, or the whole of it.

    Args:
        text: an answer, or any text with tokens.
        mapping: token -> original value; anything with ``get``.
        escape: applied to every value put back, such as escaping it for a JSON string.
        as_held: give every value as the mapping holds it and drop the case, for a value that
            code compares rather than a person reads, such as a name a tool looks up in the
            records it was masked from. A surname's token gives the surname as the person's
            value writes it.
    """

    def value(match: re.Match[str]) -> str:
        if not within_room(match):
            return match[0]
        original = _original(match, mapping, as_held=as_held)
        if original is None:
            return match[0]  # unknown, or a placeholder typed as it is: it stays as written
        return original if escape is None else escape(original)

    return _TOKEN_RE.sub(value, text)


def within_room(match: re.Match[str]) -> bool:
    """Return whether what follows the colon of a token is short enough to be restored."""
    return match.end() - 1 - match.end("n") <= _CASE_ROOM


def restoring_key(match: re.Match[str], mapping: _Values, *, as_held: bool = False) -> str | None:
    """Return the key of `mapping` whose value a token puts back, or None when it stays as written.

    `match` is a match of :data:`RESTORED_TOKEN_PATTERN`. A token with a case puts back its
    person's value: ``<OSOBA_1:celownik>`` the value of ``<OSOBA_1>``. A surname's token puts back
    what the mapping holds under the token itself where it holds it, and otherwise its person's
    value: ``<OSOBA_1:nazwisko:biernik>`` that of ``<OSOBA_1>`` when the mapping holds only
    ``<OSOBA_1:nazwisko:celownik>``. With `as_held`, as :func:`restored` takes it, a surname's
    token puts back its person's value wherever the mapping holds one. A token the mapping does
    not hold stays as written, and so does a placeholder typed as it is, which holds itself.
    """
    source = _source(match, mapping, as_held=as_held)
    return None if source is None else source[0]


def _source(match: re.Match[str], mapping: _Values, *, as_held: bool) -> tuple[str, str] | None:
    """Return the key whose value a token puts back, and the value; see :func:`restoring_key`."""
    token = f"<{match['label']}_{match['n']}>"
    original = _held(mapping, token)
    if match["part"] is not None and (not as_held or original is None):
        key = _surname_key(match)
        held = None if key is None else _held(mapping, key)
        if key is not None and held is not None:
            return key, held
    return None if original is None else (token, original)


def _held(mapping: _Values, key: str) -> str | None:
    """Return what `mapping` holds under `key`; None for nothing or a placeholder holding itself."""
    value = mapping.get(key)
    return None if value == key else value


def _original(match: re.Match[str], mapping: _Values, *, as_held: bool) -> str | None:
    """Return what a token in a text puts back, or None when it is to stay as written."""
    source = _source(match, mapping, as_held=as_held)
    if source is None:
        return None
    key, original = source
    if key != f"<{match['label']}_{match['n']}>":
        return original  # a surname or a bare name as the masking wrote it
    entity_type = LABEL_TO_ENTITY.get(match["label"], match["label"])
    case = None if as_held else match["case"]
    if match["part"] is not None and match["part"].lower() == COMPANY_NAME:
        return company_name(original) or original
    if match["part"] is not None:
        return _surname_of(original, entity_type, case)
    if case is not None:
        return inflected(original, entity_type, case) or original
    return original


def _surname_of(original: str, entity_type: str, case: str | None) -> str:
    """Return the surname of a person's value, declined into `case`; see :func:`restored`."""
    if case is None or case_of(case) is None:
        return surname(original) or original
    return surname(original, case) or inflected(original, entity_type, case) or original


def _surname_key(match: re.Match[str]) -> str | None:
    """Return the key a mapping holds a surname's token under, or None for no such key.

    The masking writes the word and the case in lowercase, as :data:`CASE_NAMES` spells them; a
    model may write them otherwise. A word after the second colon that names no case is no key.
    """
    token = f"<{match['label']}_{match['n']}"
    if match["part"].lower() == COMPANY_NAME:
        return f"{token}:{COMPANY_NAME}>" if match["case"] is None else None
    if match["case"] is None:
        return f"{token}:{SURNAME}>"
    case = case_of(match["case"])
    return None if case is None else f"{token}:{SURNAME}:{_CASE_NAMED[case]}>"


def tokens_written(text: str) -> list[str]:
    """Return the tokens in `text`, each as the mapping holds it: ``<OSOBA_1>`` for a cased one."""
    return [f"<{match['label']}_{match['n']}>" for match in _TOKEN_RE.finditer(text)]


class StreamRestorer:
    """Incrementally replaces tokens with their original values in a stream of text chunks."""

    def __init__(
        self, mapping: Mapping[str, str], *, escape: Callable[[str], str] | None = None
    ) -> None:
        """Create a restorer for one conversation's token mapping.

        An answer cut short by a limit of tokens and carried on by another call is one stream: feed
        the rest to the same restorer and call :meth:`flush` only at the end. A new one for the
        rest leaves a token cut between the two calls in both of its halves.

        Args:
            mapping: token -> original value. It is read as it grows, never copied or modified.
            escape: applied to every value put back. For a stream of JSON, such as a tool's
                arguments, ``lambda value: json.dumps(value)[1:-1]``.

        Raises:
            TypeError: for a whole result in place of its mapping.
        """
        check_mapping(mapping, required=True)
        check_function("escape", escape, "html.escape")
        self.mapping = mapping
        self.buffer = ""
        self._escape = escape
        self._max_partial = max([_MAX_PARTIAL, *(len(token) for token in mapping)])

    def _substitute(self, text: str) -> str:
        return restored(text, self.mapping, escape=self._escape)

    def feed(self, chunk: str) -> str:
        """Consume one chunk and return the text that is safe to emit now.

        Raises:
            TypeError: for anything but a str. The SDKs give None for a chunk that brings no text,
                such as one with a tool call.
        """
        try:  # a check of the type before every chunk made a stream 2% slower
            self.buffer += chunk
        except TypeError:
            raise TypeError(
                f"feed takes a str, not {type(chunk).__name__}: skip a chunk that brings no text, "
                'or feed it as text or ""'
            ) from None
        partial = _PARTIAL_RE.search(self.buffer)
        if partial is None or self._too_long(partial[0]):
            emitted, self.buffer = self.buffer, ""
        else:
            emitted, self.buffer = self.buffer[: partial.start()], self.buffer[partial.start() :]
        return self._substitute(emitted)

    def _too_long(self, fragment: str) -> bool:
        """Whether a fragment held back has grown past any token, with a case or without."""
        token, colon, case = fragment.partition(":")
        if len(token) > self._max_partial:  # the mapping may have grown a longer token since
            self._max_partial = max([self._max_partial, *map(len, list(self.mapping))])
        return len(token) > self._max_partial or len(colon + case) > _CASE_ROOM

    def flush(self) -> str:
        """Emit whatever is still buffered at the end of the stream."""
        emitted, self.buffer = self.buffer, ""
        return self._substitute(emitted)
