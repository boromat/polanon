"""What has to stay hidden in a conversation, whatever its labels are said to do at the moment.

The register of :mod:`polanon_desktop.masker` says which labels are in use, and that changes as a
person hides and uncovers words. This is the other account: the values PolAnon itself found in each
text, with the person's own list of words to hide left out. Taking a word off that list uncovers
nothing that is in here, and the last check before sending reads it and not the register's state.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from polanon import Allowlist, leaked_tokens

from polanon_desktop.masker import Masker, folded, tokens_in

#: The numbers of the labels the check makes up, far from those of any conversation.
_FIRST = 1_000_000

#: A value PolAnon found, and the word of its label, such as OSOBA.
Found = dict[str, str]


@dataclass
class Text:
    """A text before it is sent: as it is, in memory alone, and as it would go out now."""

    original: str
    masked: str = ""
    #: What PolAnon finds in it by itself.
    found: Found = field(default_factory=dict)
    #: The words and the register it was masked with.
    seen: tuple[int, int] = (-1, -1)


def found_in(masker: Masker, text: str, masked: str) -> Found:
    """The values PolAnon hides in `text` by itself, which is `masked` with the person's words."""
    if masker.hides_by_hand(text):
        # Whether it finds them without being told can only be seen without telling it.
        mapping = masker.alone.anonymize_sync(text).mapping
        used: Iterable[str] = mapping
    else:
        mapping = masker.register.values
        used = tokens_in(masked)
    return {
        mapping[token]: token[1:].rpartition("_")[0]
        for token in used
        if ":" not in token and token in mapping and mapping[token] != token
    }


def as_mapping(found: Mapping[str, str]) -> dict[str, str]:
    """The values as a mapping :func:`polanon.leaked_tokens` takes, with labels of nobody."""
    return {
        f"<{label}_{number}>": value
        for number, (value, label) in enumerate(sorted(found.items()), _FIRST)
    }


def names(found: Mapping[str, str], value: str) -> bool:
    """Whether `value` is one of those found, in any form, or a part of one."""
    return any(folded(value) == folded(one) for one in found) or bool(
        leaked_tokens([value], as_mapping(found))
    )


def still_known(
    masker: Masker, found: Mapping[str, str], uncovered: Iterable[str]
) -> dict[str, str]:
    """Every label of the conversation with its value, but for what the person uncovered.

    It follows from the person's own lists and from `found`, and not from which labels rest.
    """
    gone = set(uncovered)

    def is_free(value: str) -> bool:
        released = folded(value) in gone or (
            masker.allowed is not None and masker.allowed.allows(value)
        )
        return released and not masker.is_hidden_by_hand(value) and not names(found, value)

    free = {
        token
        for token, value in masker.register.values.items()
        if ":" not in token and value != token and is_free(value)
    }
    return {
        token: token if token in free else value
        for token, value in masker.register.values.items()
        if ":" not in token or f"{token.partition(':')[0]}>" not in free
    }


def leaks(texts: list[str], known: Mapping[str, str], found: Mapping[str, str]) -> list[str]:
    """The labels of the values that are in `texts` and must not be: none, when it may be sent."""
    return [*leaked_tokens(texts, known), *leaked_tokens(texts, as_mapping(found))]


def without(found: Found, words: Iterable[str]) -> Found:
    """What was found, without the names the person uncovered with the engine's leave."""
    allowed = Allowlist(list(words))
    return {value: label for value, label in found.items() if not allowed.allows(value)}
