"""Stage 2: an LLM 'judge' that reads ALREADY MASKED text and flags remaining identifying spans.

Contract:
- Input: text after stage 1 (contains <OSOBA_1> style tokens, never raw PII that stage 1 caught).
- Output: list of JudgeFinding(text=exact substring of the input, entity_type, reason).
The pipeline verifies each `text` occurs verbatim in the input; anything else is dropped.
- Must raise JudgeError on transport/timeouts/unparseable output; the pipeline applies the
Anonymizer's judge_fallback.

The prompt every LLM-backed judge shares lives in `judge/prompt.py`. The model answers ONLY with
JSON: {"findings":[{"text":"...","type":"PERSON|ORG|LOCATION|OTHER","reason":"..."}]}, and
`judge/parsing.py` drops anything that is not a verbatim quote of the reviewed text.
"""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field


class JudgeError(RuntimeError):
    """Raised when a judge cannot produce a usable answer."""


@dataclass(frozen=True)
class JudgeFinding:
    """One fragment the judge believes still identifies a person or an organisation.

    The fragment is what the masking missed, so ``repr`` leaves it out, and the reason with it.
    """

    text: str = field(repr=False)
    entity_type: str  # PERSON | ORG | LOCATION | OTHER (OTHER maps to token label INNE)
    reason: str = field(default="", repr=False)


class Judge(ABC):
    """Reviews already-masked text and reports what still identifies someone."""

    name: str = "judge"

    @abstractmethod
    async def review(self, masked_text: str) -> list[JudgeFinding]:
        """Return additional identifying spans. Raise JudgeError on failure."""


def check_settings(*, timeout: object, client: object, **settings: object) -> None:
    """Refuse the settings of a judge that no review could work with, such as a missing variable.

    A model of None made every review fail, and each text went on masked by stage 1 alone. So did
    an empty one, an address without ``http://`` and a timeout given as text. Only the setting is
    named: one of them is a key, and an address may hold a password.

    Args:
        timeout: seconds, None for no limit, or what httpx takes in its place.
        client: None, or an ``httpx.AsyncClient``, which may have a base address of its own.
        settings: the texts, by their names.

    Raises:
        TypeError: for a setting of another type.
        ValueError: for an empty text, an address that is none, or a timeout that is not above zero.
    """
    for name, value in settings.items():
        if not isinstance(value, str):
            unread = ": was the setting it comes from read?" if value is None else ""
            raise TypeError(f"{name} is a str, not {type(value).__name__}{unread}")
        if name == "base_url":
            if client is None and not value.lower().startswith(("http://", "https://")):
                raise ValueError("base_url is an address that starts with http:// or https://")
        elif not value.strip():
            raise ValueError(f"{name} is empty: was the setting it comes from read?")
    if isinstance(timeout, bool | str | bytes | list | Mapping):
        raise TypeError(f"timeout is a number of seconds, or None, not {type(timeout).__name__}")
    if isinstance(timeout, int | float) and not timeout > 0:
        raise ValueError(f"timeout is more than zero seconds, or None for no limit, not {timeout}")
    if client is not None and (isinstance(client, type) or not hasattr(client, "post")):
        raise TypeError(f"client is an httpx.AsyncClient, not {type(client).__name__}")
