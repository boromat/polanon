"""Shared data types for the anonymization pipeline.

Keep this module stable: every other module depends on it.
"""

import os
import re
import sys
import warnings
from bisect import bisect_right, insort
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from operator import attrgetter
from pathlib import Path
from types import MappingProxyType
from typing import Any, SupportsFloat

#: What a token looks like, near enough to tell a mapping the wrong way round from a right one. The
#: exact pattern is in polanon.policy, which this module does not import.
_TOKEN_SHAPED = re.compile(r"<[A-Z][A-Z_]*_\d+(?::\w+)*>")


class JudgeFallback(StrEnum):
    """What to do when the stage-2 judge fails (timeout, transport error, bad JSON)."""

    SEND_STAGE1 = "send_stage1"  # continue with the stage-1 result, mark judge_failed=True
    BLOCK = "block"  # raise JudgeError to the caller; nothing is sent


class MaskingUnavailableError(RuntimeError):
    """Masking was asked for and cannot run, so nothing may be sent to the model.

    The message names the failure, with the type of the error behind it and the line of code that
    raised it, and never holds the text that was being masked. That error is not the cause of this
    one, so ``logger.exception`` does not print it: a guard or a database driver often quotes the
    value it failed on. ``__context__`` still holds it, for a debugger.

    Attributes:
        filename: the file that was being masked, named as it was given, where a file was. The
            message leaves it out, since files are named after people.
    """

    filename: str | None = None


#: How a note on an error starts when a guard raised it; the guard's name follows.
_IN_GUARD = "raised in the polanon guard "


def noted(exc: BaseException, note: str) -> None:
    """Add a note to an error, which a traceback shows under it, unless it has the note already."""
    if note not in getattr(exc, "__notes__", ()):
        exc.add_note(note)


def raised_in(exc: BaseException, guard: object) -> None:
    """Note which guard raised an error: its name, never what it was reading."""
    noted(exc, f"{_IN_GUARD}{getattr(guard, 'name', type(guard).__name__)!r}")


def failure_of(exc: BaseException) -> str:
    """Name an error for a message or a log: its type, where it was raised and in which guard.

    An error's own message may quote the text or the value it failed on, so it is left out. The
    name of the file of code and the line tell as much as a log needs to find the fault.
    """
    notes = [note for note in getattr(exc, "__notes__", ()) if note.startswith(_IN_GUARD)]
    guard = f" in guard {notes[0].removeprefix(_IN_GUARD)}" if notes else ""
    at = exc.__traceback__
    while at is not None and at.tb_next is not None:
        at = at.tb_next
    if at is None:
        return type(exc).__name__ + guard
    where = f"{Path(at.tb_frame.f_code.co_filename).name}:{at.tb_lineno}"
    return f"{type(exc).__name__} ({where}){guard}"


class NerModelUnavailableError(MaskingUnavailableError, ModuleNotFoundError):
    """spaCy or its language model is not installed.

    Still a ModuleNotFoundError, which is what ``default_guards`` raised for it before, so code that
    catches that keeps working.
    """


class JudgeNotRunError(RuntimeError, ValueError):
    """A call that cannot wait for a stage-2 judge was made with an Anonymizer that has one.

    ``anonymize_sync`` raised a RuntimeError for it, and turns, files and search indexes a
    ValueError. It is both, so code that catches either keeps working, for every call.
    """


class SingleStringError(TypeError, ValueError):
    """A single string was given for a list of them, and would have been read letter by letter.

    ``enabled`` raised a ValueError for it, and every other list a TypeError. It is both.
    """


@dataclass(frozen=True, order=True)
class Span:
    """A detected sensitive span in the ORIGINAL text.

    Attributes:
        start: where the span starts, counted in characters of the original text.
        end: where it ends, exclusive: ``original[span.start:span.end]`` is the value.
        entity_type: the canonical type, a key of ``polanon.ENTITY_TYPES`` or a custom guard's own.
        score: how sure the detector is, up to 1.0; it decides between types that overlap.
        source: the name of the guard that found it, or ``"judge"``.
    """

    start: int
    end: int
    entity_type: str
    score: float = 1.0
    source: str = "guard"

    @property
    def length(self) -> int:
        """Number of characters covered by the span."""
        return self.end - self.start


#: The source of a span that a guard only adds to what would be masked without it, as the arbiter
#: adds names to the spaCy guard's. Such a span may take a name in and make a longer value of it,
#: and the pipeline then remembers the name as well: the longer value would not find it elsewhere.
ADDED_SOURCE = "arbiter_added"

#: Below every rule, list and model, so that a span only added never takes the type or the place
#: of one that would be masked without it, and above the judge (0.5).
ADDED_SCORE = 0.75


@dataclass
class AnonymizationResult:
    """What masking one text gave.

    Its ``repr`` leaves out the original text and the mapping, so a log of the result holds what is
    safe to send and nothing else.

    Attributes:
        original: the text as it was given.
        anonymized: the text with tokens, safe to send.
        spans: every span that was replaced, in coordinates of the original text.
        mapping: token -> original value, ``{"<OSOBA_1>": "Jan Kowalski"}``: the whole
            conversation's, the one given with the text included. Pass it with the next text.
        judge_hits: how many of the spans the stage-2 judge added.
        judge_failed: True when the judge failed and the result is stage 1's alone.
        entity_counts: entity type -> how many spans of it were replaced.
    """

    original: str = field(repr=False)
    anonymized: str
    spans: list[Span]
    mapping: dict[str, str] = field(repr=False)
    judge_hits: int = 0
    judge_failed: bool = False
    entity_counts: dict[str, int] = field(default_factory=dict)

    def restore(self, text: str) -> str:
        """Put this result's original values back into `text`, such as the model's answer.

        ``result.restore(answer)`` is ``Anonymizer.restore(answer, result.mapping)``: a token the
        mapping does not hold stays, and a person's token with a case comes back declined.
        """
        from polanon.stream_restore import restored  # it reads types, so it imports this module

        check_text(text)
        return restored(text, self.mapping)


def check_text(text: object) -> None:
    """Raise TypeError for anything but a str, saying what to call instead."""
    if isinstance(text, str):
        return
    kind = type(text).__name__
    if isinstance(text, bytes | bytearray):
        raise TypeError(f"the text is a str, not {kind}: decode it first, text.decode('utf-8')")
    if isinstance(text, AnonymizationResult):
        raise TypeError(f"the text is a str, not {kind}: pass result.anonymized")
    if hasattr(text, "__fspath__"):
        raise TypeError(
            f"the text is a str, not {kind}: read the file first, with "
            "polanon.docs.extract_text(path), or write a masked copy with "
            "anonymizer.mask_file(path, copy)"
        )
    raise TypeError(
        f"the text is a str, not {kind}: for a record or a list of messages use "
        "anonymizer.turn() with its mask_data, mask_messages and restore_data"
    )


def check_flag(name: str, value: object) -> None:
    """Raise TypeError for a switch given something that is neither on nor off.

    None, from a setting that was never read, counted as False and masked with less than was asked
    for, and the text "false" counted as True. A number and numpy's own bool are taken as before.
    """
    if value is not None and hasattr(type(value), "__bool__"):
        return
    problem = f"{name} is True or False, not {'None' if value is None else type(value).__name__}"
    if value is None:
        raise TypeError(f"{problem}: was the setting it comes from read?")
    if isinstance(value, str):
        raise TypeError(f"{problem}: any text, 'false' too, would count as True")
    if callable(value) and hasattr(value, "__name__"):
        raise TypeError(f"{problem}: call it, {value.__name__}()")
    raise TypeError(problem)


def check_cache_texts(value: object) -> None:
    """Raise TypeError for a number of texts to remember that is no number.

    It was found out at the first text, as a comparison that failed inside a guard. Any number is
    taken as before, one below zero as zero.
    """
    if not isinstance(value, SupportsFloat):
        raise TypeError(
            "cache_texts is how many texts to remember, a number, 0 for none, not "
            f"{type(value).__name__}"
        )


def mapping_hint(given: object) -> str:
    """Say what to pass where a whole result, a turn or masked chunks stand for their mapping."""
    if not hasattr(given, "mapping"):
        return ""
    return f": pass the .mapping of the {type(given).__name__}"


def check_function(name: str, value: object, example: str) -> None:
    """Raise TypeError for anything but a function, or None for none."""
    if value is not None and not callable(value):
        raise TypeError(f"{name} is a function, such as {example}, not {type(value).__name__}")


def as_path(name: str, path: object) -> Path:
    """Return the path the caller gave as `name`, or raise TypeError for what is none.

    The path is not quoted: files are named after people.
    """
    if isinstance(path, str | os.PathLike):
        return Path(path)
    hint = ": decode it with os.fsdecode" if isinstance(path, bytes) else ""
    raise TypeError(f"{name} is a path, a str or a Path, not {type(path).__name__}{hint}")


def check_anonymizer(anonymizer: object, taker: str) -> None:
    """Raise TypeError for a class, a list of guards or a mapping in place of an Anonymizer."""
    if not hasattr(anonymizer, "guards") and not hasattr(anonymizer, "judge"):
        given = "the class" if isinstance(anonymizer, type) else type(anonymizer).__name__
        raise TypeError(
            f"{taker} takes an Anonymizer, not {given}: pass Anonymizer(default_guards())"
        )


def check_no_judge(judge: Any, taker: str) -> None:
    """Raise JudgeNotRunError for a judge where nothing can await its review."""
    if judge is not None:
        raise JudgeNotRunError(
            f"{taker} masks without an event loop, so it cannot run the stage-2 judge "
            f"{judge.name!r}: use an Anonymizer without a judge"
        )


def check_items(name: str, items: object, *, one: str, attribute: str) -> list[Any]:
    """Return `items` as a list, or raise TypeError unless they are objects with `attribute`.

    What comes back is read from then on: a generator is empty once it has been checked.

    Args:
        name: the parameter, as the message calls it.
        items: what the caller passed.
        one: what each of them is, "Document".
        attribute: what tells one from anything else.
    """
    if hasattr(items, attribute) and not isinstance(items, type):
        raise TypeError(f"{name} is a list of {one}, not a single one: pass [{one}(...)]")
    if isinstance(items, str | bytes | Mapping) or not isinstance(items, Iterable):
        raise TypeError(f"{name} is a list of {one}, not {type(items).__name__}")
    listed = list(items)
    for item in listed:
        if not hasattr(item, attribute) or isinstance(item, type):
            raise TypeError(f"{name} is a list of {one}, not of {type(item).__name__}")
    return listed


def check_mapping(mapping: object, *, required: bool = False) -> None:
    """Raise TypeError for anything but a mapping of text tokens and text values.

    The message names what is often passed in its place, a whole result or a text, and never quotes
    a value. A mapping of the caller's own kind may fetch each value it is asked for, so only one
    that holds them all, a dict, is read through.

    A dict the wrong way round restores nothing and says nothing, so it gets a warning; not an
    error, since it was taken before.

    Args:
        mapping: what the caller passed as one.
        required: whether None, which starts a conversation, is refused as well.
    """
    if mapping is None and not required:
        return
    if isinstance(mapping, AnonymizationResult):
        raise TypeError("the mapping is a dict of tokens and values: pass result.mapping")
    if hasattr(mapping, "mapping") and not isinstance(mapping, Mapping):  # a turn, masked chunks
        raise TypeError(
            "the mapping is a dict of tokens and values: pass the .mapping of the "
            f"{type(mapping).__name__}"
        )
    if isinstance(mapping, str):
        raise TypeError(
            "the mapping is a dict of tokens and values, not a str: read a saved one with "
            "json.loads, or a key file with polanon.keyfile.load_mapping"
        )
    if not isinstance(mapping, Mapping):
        raise TypeError(
            f"the mapping is a dict of tokens and values, not {type(mapping).__name__}"
            + (": pass {} for none" if mapping is None else "")
        )
    if isinstance(mapping, dict | MappingProxyType):
        for token, value in mapping.items():
            if not isinstance(token, str) or not isinstance(value, str):
                what, wrong = ("value", value) if isinstance(token, str) else ("token", token)
                raise TypeError(
                    "a mapping holds text tokens and text values only, "
                    f"not a {what} of type {type(wrong).__name__}"
                )
        # The first one tells: a mapping is written by the library, or by hand.
        if mapping and next(iter(mapping))[:1] != "<":
            _warn_of_no_token(*next(iter(mapping.items())))


def _warn_of_no_token(token: str, value: str) -> None:
    """Warn that a mapping's first key is no token, where it is plain what went wrong with it."""
    if _TOKEN_SHAPED.fullmatch(value):
        slip = "the wrong way round: it gives the value for each token, {token: value}"
    elif _TOKEN_SHAPED.fullmatch(f"<{token}>"):
        slip = "missing the brackets of its tokens, which are a part of them, as in <OSOBA_1>"
    else:
        return
    # The line of the caller's own code, however deep in the library the mapping was checked.
    level, frame = 1, sys._getframe()
    inside = ("polanon", "asyncio")  # asyncio.run(anonymizer.anonymize(...)) has its frames between
    while frame.f_back and frame.f_globals.get("__name__", "").split(".")[0] in inside:
        level, frame = level + 1, frame.f_back
    warnings.warn(
        f"the mapping is {slip}. As it is, it restores nothing", UserWarning, stacklevel=level
    )


def check_texts(name: str, texts: object, *, one: str) -> list[str]:
    """Return a list of texts the caller gave as `name`, or raise TypeError for anything else.

    No text is quoted: what is given so is mostly what the caller wants kept hidden.

    Args:
        name: the parameter, as the message calls it.
        texts: what the caller passed.
        one: what each of them is, "value" or "term".
    """
    if texts is None:
        raise TypeError(f"{name} takes a list of {one}s, not None: leave it out for none")
    if isinstance(texts, str):
        raise SingleStringError(f"{name} takes a list of {one}s, not a single string: pass [{one}]")
    if isinstance(texts, bytes | bytearray | memoryview) or not isinstance(texts, Iterable):
        raise TypeError(f"{name} takes a list of {one}s, not {type(texts).__name__}")
    listed = list(texts)
    for text in listed:
        if not isinstance(text, str):
            raise TypeError(
                f"{name} takes a list of {one}s that are str, not {type(text).__name__}"
            )
    return listed


def merge_spans(spans: list[Span], text: str | None = None) -> list[Span]:
    """Resolve overlapping detections without unmasking anything a detector flagged.

    Detections of the same type that overlap are one entity seen by two detectors, so they become
    their union: a guard that read "kamilem bednarkiem" and a model that stopped at "kamilem" found
    one person, and keeping either extent alone would leave part of the name in the clear.

    Where types disagree, confidence picks the label — a checksum-validated identifier scores 1.0,
    a statistical NER hit 0.85, a judge finding 0.5 — and length breaks ties. The detection that
    loses keeps what it covered outside the winner, under its own type, so a loose name span around
    an e-mail address leaves both the address and the name masked. Given the `text`, such leftovers
    are trimmed to their first and last letter or digit, and one with neither is dropped.

    A secret is the exception: it is masked whole, together with anything detected inside it. A
    password built from an e-mail address and "#!" otherwise went out as "<EMAIL_1>#!", which tells
    the model most of the password, and with no SECRET token left to say it was one.

    Args:
        spans: detections in original coordinates, in any order.
        text: the text the spans point into, used only to trim leftovers.

    Returns:
        Non-overlapping spans sorted by position.

    Raises:
        TypeError: for anything but a list of spans, and a `text` that is not a str.
    """
    if text is not None:
        check_text(text)
    given: object = spans
    if not isinstance(given, Iterable):
        raise TypeError(f"merge_spans takes a list of Span, not {type(given).__name__}")
    spans = list(spans)
    for span in spans:
        if not hasattr(span, "entity_type"):
            raise TypeError(f"merge_spans takes a list of Span, not of {type(span).__name__}")
    kept: list[Span] = []
    for group in _groups(_join_same_type(_without_parts_of_secrets(spans))):
        if len(group) == 1:
            alone = group[0][1]  # as nearly every detection does
            kept.append(alone if type(alone) is Span else _uncovered_parts(alone, [], text)[0])
            continue
        settled: list[Span] = []
        group.sort(key=lambda item: (-item[1].score, -item[1].length, item[1].start, item[0]))
        for _, candidate in group:
            for piece in _uncovered_parts(candidate, settled, text):
                insort(settled, piece)
        kept += settled
    return _with_initials_joined(kept, text)


def _groups(ordered: list[tuple[int, Span]]) -> Iterator[list[tuple[int, Span]]]:
    """Part detections into groups that overlap within and not between, in order of position.

    Only those of one group can cut each other, so each is settled by itself. An empty detection
    covers nothing and is left out.
    """
    group: list[tuple[int, Span]] = []
    reached = 0
    for item in sorted(ordered, key=lambda item: item[1].start):
        span = item[1]
        if span.start >= span.end:
            continue
        if group and span.start >= reached:
            yield group
            group = []
        group.append(item)
        reached = max(reached, span.end)
    if group:
        yield group


def _with_initials_joined(spans: list[Span], text: str | None) -> list[Span]:
    """Join a person's initials to the rest of the name across the one space between them.

    "George W. Bush" went out as "<OSOBA_1> <OSOBA_2>" and "C. Alexander i S. Ishikawa" as four
    people: one detector stopped at an initial, another started after it, and the model read two
    people where there was one. Two person spans one space apart are one person when the space
    follows an initial or comes right before one; side by side without an initial they stay two.
    """
    if text is None:
        return spans
    joined: list[Span] = []
    for span in spans:
        previous = joined[-1] if joined else None
        if (
            previous is not None
            and previous.entity_type == span.entity_type == "PERSON"
            and text[previous.end : span.start] == " "
            and (
                _ends_with_initial(text[previous.start : previous.end])
                or _starts_with_initial(text[span.start : span.end])
            )
        ):
            score = max(previous.score, span.score)
            joined[-1] = Span(previous.start, span.end, "PERSON", score, previous.source)
            continue
        joined.append(span)
    return joined


def _ends_with_initial(name: str) -> bool:
    """Whether a name ends with an initial: a capital letter and its dot, alone, as in "W."."""
    return (
        len(name) >= 2
        and name[-1] == "."
        and name[-2].isupper()
        and (len(name) == 2 or not name[-3].isalnum())
    )


def _starts_with_initial(name: str) -> bool:
    """Whether a name starts with an initial followed by more of it: "W. Bush"."""
    return len(name) >= 4 and name[0].isupper() and name[1] == "." and name[2] == " "


#: Types masked whole, with every detection inside them.
_WHOLE_TYPES = frozenset({"SECRET"})


def _without_parts_of_secrets(spans: list[Span]) -> list[Span]:
    """Drop every detection that lies inside a longer secret, which masks it along with the rest.

    A detection with the secret's exact extent is no part of it: "smtp_login: serwis@firma.example"
    is an e-mail address, and confidence picks its label as it does anywhere else.
    """
    secrets = sorted(
        (span for span in spans if span.entity_type in _WHOLE_TYPES), key=attrgetter("start")
    )
    starts: list[int] = []
    ends: list[int] = []
    for secret in secrets:
        if starts and secret.start <= ends[-1]:
            ends[-1] = max(ends[-1], secret.end)
        else:
            starts.append(secret.start)
            ends.append(secret.end)
    if not starts:
        return spans

    def inside_a_secret(span: Span) -> bool:
        index = bisect_right(starts, span.start) - 1
        if index < 0 or span.end > ends[index]:
            return False
        return (span.start, span.end) != (starts[index], ends[index])

    return [span for span in spans if span.entity_type in _WHOLE_TYPES or not inside_a_secret(span)]


def _join_same_type(spans: list[Span]) -> list[tuple[int, Span]]:
    """Replace every group of overlapping same-type spans with their union.

    Each result carries the position of the earliest detection it came from. A complete tie — same
    confidence, same extent — goes to whichever guard reported first, which is how a nine-digit
    number with a valid REGON checksum stays a REGON rather than becoming a phone number.
    """
    joined: list[tuple[int, Span]] = []
    by_type = sorted(enumerate(spans), key=lambda item: (item[1].entity_type, item[1].start))
    for order, span in by_type:
        if joined:
            first, previous = joined[-1]
            if previous.entity_type == span.entity_type and span.start < previous.end:
                best = previous if previous.score >= span.score else span
                union = Span(
                    previous.start,
                    max(previous.end, span.end),
                    span.entity_type,
                    best.score,
                    best.source,
                )
                joined[-1] = (min(first, order), union)
                continue
        joined.append((order, span))
    return joined


def _uncovered_parts(candidate: Span, kept: list[Span], text: str | None) -> list[Span]:
    """Return the pieces of `candidate` that no kept span covers yet.

    `kept` never overlaps itself and is sorted by position, so it is sorted by `end` too and the
    first span that can touch the candidate is found by bisection.
    """
    ranges: list[tuple[int, int]] = []
    cursor = candidate.start
    index = bisect_right(kept, candidate.start, key=attrgetter("end"))
    while index < len(kept) and kept[index].start < candidate.end:
        blocker = kept[index]
        if blocker.start > cursor:
            ranges.append((cursor, blocker.start))
        cursor = max(cursor, blocker.end)
        index += 1
    if cursor < candidate.end:
        ranges.append((cursor, candidate.end))

    pieces: list[Span] = []
    for start, end in ranges:
        whole = (start, end) == (candidate.start, candidate.end)
        if not whole and text is not None:
            start, end = _trim(text, start, end)
        if start < end:
            pieces.append(
                Span(start, end, candidate.entity_type, candidate.score, candidate.source)
            )
    return pieces


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    r"""Shrink a range to its first and last letter or digit; empty when it has neither.

    Letters and digits are counted as the guards read them. A piece that began at the "\n" of
    "\nParis", written out in a tool's JSON, was trimmed to "nParis", a value of its own, and an
    escape that stands for a letter, the "ś" of "Wiśniewski", is one character of it.
    """
    from polanon._view import detection_view  # the view reads spans, so it imports this module

    # An escape the range starts inside of is read whole, from its first backslash.
    origin = start
    while origin > 0 and text[origin - 1] == "\\":
        origin -= 1
    view = detection_view(text[origin:end])
    if view is None:
        while start < end and not text[start].isalnum():
            start += 1
        while end > start and not text[end - 1].isalnum():
            end -= 1
        return start, end
    kept = [
        at
        for at, char in enumerate(view.text)
        if char.isalnum() and origin + view.starts[at] >= start
    ]
    if not kept:
        return start, start
    return origin + view.starts[kept[0]], origin + view.ends[kept[-1]]
