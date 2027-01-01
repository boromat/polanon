"""One call to a model, masked: everything it sends and everything it gets back.

A call is rarely one text. A chat turn sends the history, the new question and the results of the
tools the model asks for, and it gets back an answer, often streamed, and the arguments of those
tool calls. :class:`MaskedTurn` masks all of it with one mapping, so a person keeps one token from
the history to the last tool result, and it refuses with
:class:`~polanon.types.MaskingUnavailableError` instead of letting anything out unmasked.
"""

from __future__ import annotations

import re
import threading
import warnings
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, TypeVar

from polanon._json import as_read, json_container, json_written, restored_in
from polanon._matching import CASED_TOKEN_RE, held_type
from polanon.guards._fields import (
    field_in,
    kind_of,
    may_count_rows,
    names_a_card,
    names_a_customer,
    names_a_street,
    names_somebody,
    needs_a_telling_number,
)
from polanon.guards.denylist import DenylistGuard
from polanon.guards.recognizers_pl import is_valid_pesel, pesel_with_its_zeros
from polanon.guards.secrets import credential_kind, key_words, says_about_a_value
from polanon.leaks import digits_of, known_numbers
from polanon.output_sweep import SweepReport, unknown_tokens
from polanon.stream_restore import StreamRestorer, restored
from polanon.types import (
    MaskingUnavailableError,
    check_anonymizer,
    check_flag,
    check_function,
    check_mapping,
    check_no_judge,
    check_text,
    check_texts,
    failure_of,
    noted,
)

if TYPE_CHECKING:
    from polanon import Anonymizer

#: What :meth:`MaskedTurn.mask_messages` does with a block no text mask reaches, such as an image,
#: a document or a model's signed reasoning: refuse the whole list, leave the block out, or keep it
#: with its files unmasked, for a caller who accepts that the model sees them.
UnknownBlocks = Literal["raise", "drop", "keep"]
#: The gateway's words for the same choice, ``GatewayConfig.unsupported``, and what they are here.
_GATEWAYS_WORDS = {"refuse": "raise", "pass": "keep"}

_Text = Callable[[str], str]
#: The numbers a turn already masks: their digits -> the token and the value it stands for.
_KnownNumbers = Callable[[], Mapping[str, tuple[str, str]]]

#: How many times, at most, the items of one call are masked. Masking an item again with a grown
#: mapping can make it grow once more: a piece left over from a losing detection becomes a value
#: of its own. Each pass masks again only what was masked before the mapping last grew.
MASKING_PASSES = 4

_Item = TypeVar("_Item")
_Masked = TypeVar("_Masked")


def settled(
    originals: list[_Item], mask: Callable[[_Item], _Masked], size: Callable[[], int]
) -> list[_Masked]:
    """Mask every item, then mask again each one the mapping grew during or after.

    An item is masked once more when the mapping grew while it was masked, not only after: a tool
    result held a name first in a list of tags, where nothing recognised it, and then in a sentence
    that did, so the tags had been masked before the name was known. The guards remember what they
    found in a text, so masking an item again costs little more than the rules.

    Args:
        originals: the items, oldest first; they are not modified.
        mask: masks one item from its original with the turn's whole mapping as it is now.
        size: how many values the turn's mapping holds now.
    """
    masked, sizes = [], []
    for original in originals:
        sizes.append(size())
        masked.append(mask(original))
    for _ in range(MASKING_PASSES - 1):
        final = size()
        stale = [index for index, before in enumerate(sizes) if before < final]
        if not stale:
            break
        for index in stale:
            sizes[index] = size()
            masked[index] = mask(originals[index])
    return masked


#: What the model is told about the tokens, in the language it is asked to answer in.
_INSTRUCTIONS = {
    "pl": (
        "Dane osobowe w tej rozmowie, także w wynikach narzędzi, są zastąpione tokenami "
        "w nawiasach ostrych, takimi jak <OSOBA_1>, <EMAIL_1> albo <FIRMA_1>. Traktuj token jak "
        "prawdziwą wartość. Gdy przekazujesz go do narzędzia albo cytujesz w odpowiedzi, przepisz "
        "go dokładnie tak, jak jest zapisany: bez odmiany, bez zmiany liter i bez spacji w środku. "
        "Token z przypadkiem po dwukropku, taki jak <OSOBA_1:celownik>, to ta sama osoba co "
        "<OSOBA_1>, wymieniona w tym przypadku. Token z dopiskiem :nazwisko, taki jak "
        "<OSOBA_1:nazwisko> albo <OSOBA_1:nazwisko:celownik>, to samo nazwisko tej osoby, bez "
        "imienia, a <FIRMA_1:nazwa> to sama nazwa tej firmy, bez formy prawnej. "
        "Do tokenu osoby dopisz po dwukropku przypadek, w jakim osoba stoi w Twoim zdaniu, "
        "a imię i nazwisko wrócą odmienione: „Szanowny Panie <OSOBA_1:wołacz>”, „wniosek "
        "<OSOBA_1:dopełniacz>”, „rozmawiałem z <OSOBA_1:narzędnik>”. W argumentach narzędzi, "
        "w polach, na listach i w podpisach pisz <OSOBA_1:mianownik>. "
        "Nie twórz nowych tokenów i nie zgaduj, co się pod nimi kryje."
    ),
    "en": (
        "Personal data in this conversation, tool results included, is replaced by tokens in "
        "angle brackets, such as <OSOBA_1>, <EMAIL_1> or <FIRMA_1>. Treat a token as the real "
        "value. A person's token may carry a Polish grammatical case after a colon: it is the "
        "same person as the token without it. One that carries the word nazwisko after the colon "
        "stands for that person's surname alone, and a company's token with the word nazwa for "
        "that company's name without its legal form. When you pass one to a tool or quote it "
        "in your answer, copy it exactly as written: do not inflect it, change its letters or put "
        "spaces inside. Where a person's name stands alone, as in a tool argument, a field, a "
        "list or a signature, write the token without a case. Do not create new tokens, and "
        "never guess the value behind one."
    ),
}


def token_instructions(language: str = "pl") -> str:
    """Return a note for the system prompt that tells the model what the tokens are.

    A model that is not told tends to inflect a token, translate its label or make one up, and the
    answer then restores with a value missing.

    Args:
        language: ``"pl"`` or ``"en"``, the language the model is asked to answer in.

    Raises:
        TypeError: for a `language` that is not a str.
        ValueError: for any other language.
    """
    given: object = language
    if not isinstance(given, str):
        raise TypeError(f"language is 'pl' or 'en', not {type(given).__name__}")
    try:
        return _INSTRUCTIONS[language]
    except KeyError:
        raise ValueError(
            f"the token instructions are written in {' and '.join(_INSTRUCTIONS)}, not {language!r}"
        ) from None


class MaskedTurn:
    """Masks everything one call to a model sends and restores everything it gets back.

    One mapping serves the whole turn, so the history, the question and every tool result give a
    value the same token. The mapping grows in place: a restorer taken before a tool result was
    masked still knows that result's tokens. Start one turn per call to the model, or keep one per
    conversation together with its mapping. Threads may share a turn: it masks one text at a time,
    so tools that run at once cannot give one token to two people.

    Every ``mask`` method refuses with :class:`~polanon.types.MaskingUnavailableError` when a
    detector fails, and returns nothing half masked.
    """

    def __init__(
        self,
        anonymizer: Anonymizer,
        *,
        known: Iterable[str] = (),
        mapping: Mapping[str, str] | None = None,
        unknown_blocks: UnknownBlocks = "raise",
        plain_input: bool = False,
    ) -> None:
        """Start a turn.

        Args:
            anonymizer: the guards and the policy to mask with. Build it once per process: loading
                the language model is the expensive part, and every turn reuses its guards.
            known: values the caller already knows are sensitive, such as its clients' names. They
                are masked wherever they appear, as ``ORG``, also when the anonymizer's allowlist
                holds them or its enabled types leave ``ORG`` out.
            mapping: token -> original value from earlier turns of the same conversation. It is
                read, never modified.
            unknown_blocks: what :meth:`mask_messages` does with a block it cannot mask:
                ``"raise"`` refuses, ``"drop"`` leaves the block out, ``"keep"`` sends it with
                its files as they are, unmasked: an image, a PDF, their addresses and names. What
                the block holds as text, such as a document given as text, is masked. A model's
                signed reasoning, a ``thinking`` block, is sent as it is: changed, the provider
                refuses it.
            plain_input: every text the turn masks is plain, as somebody wrote it or a record
                holds it, and none is text a turn masked: an application that keeps a
                conversation with its real values, the model's answers restored, and starts a turn
                per request. Token-shaped text in it, from an earlier request, a note or what the
                user typed, is then written in square brackets, ``[OSOBA_1]`` or
                ``[OSOBA_1:celownik]``, and reaches the model and comes back so. By default it is
                the turn's own masked text wherever the mapping holds its token, as in a model's
                answer sent back with the next call: a ``<FIRMA_1>`` left from an earlier request
                and coming after this turn gave ``<FIRMA_1>`` to a company is restored as that
                company. Leave it off when the model's own messages are sent back masked.

        Raises:
            TypeError: for a list of guards or a class in place of an `anonymizer`, for a
                `plain_input` that is not True or False, when `known` is no list of texts, such as
                None or a single string, which would be read letter by letter, and for a `mapping`
                that is not one of texts, such as a whole result in its place.
            ValueError: when the anonymizer has a stage-2 judge, which needs an event loop, or
                for an `unknown_blocks` that is not "raise", "drop" or "keep".
            MaskingUnavailableError: when the known values cannot be made into a guard.
        """
        check_anonymizer(anonymizer, "a MaskedTurn")
        listed = check_texts("known", known, one="value")
        check_flag("plain_input", plain_input)
        check_mapping(mapping)
        check_no_judge(anonymizer.judge, "a MaskedTurn")
        given: object = unknown_blocks
        if given not in ("raise", "drop", "keep"):
            here = _GATEWAYS_WORDS.get(str(given))
            raise ValueError(
                f"unknown_blocks is 'raise', 'drop' or 'keep', not {given!r}"
                + (f": the gateway's {given!r} is {here!r} here" if here else "")
            )
        terms = [term for term in listed if term.strip()]
        self._anonymizer = _with_known_values(anonymizer, terms) if terms else anonymizer
        self._mapping: dict[str, str] = dict(mapping or {})
        self._unknown_blocks = unknown_blocks
        self._plain_input = plain_input
        self._lock = threading.Lock()
        self._numbers: tuple[int, dict[str, tuple[str, str]]] = (-1, {})

    @property
    def mapping(self) -> dict[str, str]:
        """A copy of the turn's token -> original value mapping, to keep for the next turn."""
        return dict(self._mapping)

    def mask(self, text: str) -> str:
        """Mask one text and add the tokens it needed to the turn's mapping.

        Raises:
            TypeError: when `text` is not a string; :meth:`mask_data` takes structured values.
            MaskingUnavailableError: when masking fails. Nothing of the text may be sent then.
        """
        if not isinstance(text, str):
            raise TypeError(f"mask takes a str, not {type(text).__name__}: use mask_data")
        if not text:
            return text
        if self._plain_input:
            text = _defused(text)
        with self._lock:  # a token is new until it is in the mapping
            try:
                result = self._anonymizer.anonymize_sync(text, self._mapping)
            except MaskingUnavailableError:
                raise
            except Exception as exc:
                raise MaskingUnavailableError(_failure(exc)) from None
            self._mapping.update(result.mapping)
        return result.anonymized

    def mask_data(self, value: Any, *, default: Callable[[Any], Any] | None = None) -> Any:
        """Mask every string inside a JSON-like value, such as the result of a tool.

        Strings are masked, dictionaries value by value, lists and tuples item by item. Keys,
        booleans and None stay as they are. A number becomes a token, a string, when it is a
        PESEL, also one that lost its zero as a number, when its key says it is an identifier,
        ``nip``, ``telefon`` or ``card_number``, or when the turn already hides it; it is restored
        as a string too, a PESEL with its zero. Any other number stays.
        Any other object goes through `default` first, as with :func:`json.dumps`.

        Args:
            value: the value to mask; it is not modified.
            default: turns an object that is not JSON-like into one, such as ``str`` for dates.
                What it returns goes through it again where it holds such an object itself.

        Raises:
            TypeError: for a `default` that is no function, and for an object that is not JSON-like
                when none is given. Converted to text after masking, it would reach the model
                unmasked.
            MaskingUnavailableError: when masking fails, and for a number with more digits than
                Python writes out, 4300 by default.

        A value recognised in one string is masked in every other one, also in a string that
        comes before it, such as a name in a list of tags ahead of the sentence that names it. A
        value masked in an earlier call is not masked again, so mask the results of all the tools
        one request answers together, as a list or by :meth:`mask_messages`: masked one by one, a
        surname only the second result tells for a name goes out in the first.
        """
        check_function("default", default, "str")
        with _not_too_deep():
            return settled(
                [value],
                lambda item: masked_strings(item, self.mask, default, self._known_numbers),
                self._size,
            )[0]

    def mask_messages(self, messages: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
        """Mask a list of chat messages written for the Anthropic or the OpenAI API.

        The text of every message is masked, and so are the input of a ``tool_use`` block, the
        content of a ``tool_result`` block or of a ``"tool"`` message, the arguments of
        ``tool_calls``, a ``refusal``, and the reasoning a provider such as OpenRouter returns next
        to an answer: ``reasoning``, ``reasoning_content`` and every text of an item of
        ``reasoning_details``, whose encrypted data passes as it is. A tool result or arguments
        written as JSON stay valid JSON. Roles, ids, tool names and every other field are copied
        as they are, and the citations of a text block are left out, since what they quote may be
        personal data. A block no text mask reaches, such as an image, a document or a model's
        signed reasoning, is refused, left out or kept as it is, as `unknown_blocks` says.

        A value first recognised in a later message, such as the question, is also masked in the
        earlier ones, where nothing recognised it on its own, and so is one recognised late in a
        message, such as a tool result naming somebody in its tags before a sentence does: a
        message the mapping grew during or after is masked once more, from its original, with the
        whole mapping, until the mapping stops growing or :data:`MASKING_PASSES` passes are done.

        With ``unknown_blocks="drop"``, a message whose every block is left out is left out too,
        since the APIs refuse one with no content; one that calls tools or answers a call stays.

        Args:
            messages: plain dictionaries, oldest first. They are not modified.

        Raises:
            MaskingUnavailableError: when masking fails, and for a block that cannot be masked
                while `unknown_blocks` is "raise". Nothing of the list may be sent then.
        """
        originals = _listed(messages, "mask_messages")
        return without_emptied(originals, self.mask_each(originals))

    def mask_each(self, messages: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
        """Mask messages as :meth:`mask_messages` does, and return one for each, emptied ones too.

        For a caller that pairs them with the originals; :func:`without_emptied` takes the emptied
        ones out afterwards.
        """
        with _not_too_deep():
            listed = list(enumerate(_listed(messages, "mask_each"), 1))

            def masked(numbered: tuple[int, Mapping[str, Any]]) -> dict[str, Any]:
                number, message = numbered
                try:
                    return self._message(message, self.mask)
                except Exception as exc:
                    noted(exc, f"in message {number} of the {len(listed)} given")
                    raise

            return settled(listed, masked, self._size)

    def _size(self) -> int:
        return len(self._mapping)

    def _known_numbers(self) -> dict[str, tuple[str, str]]:
        """The numbers the mapping holds, read anew only when it has grown."""
        if self._numbers[0] != len(self._mapping):
            self._numbers = (len(self._mapping), known_numbers(self._mapping))
        return self._numbers[1]

    def restore(self, text: str, *, as_held: bool = False) -> str:
        """Put the original values back in place of the turn's tokens; unknown tokens stay.

        A person's token with a case after a colon, as the Polish note asks for, comes back
        declined: ``<OSOBA_1:wołacz>`` is "Janie Kowalski" where the text said "Jana Kowalskiego".
        A name the rules cannot decline for sure comes back as written, and so does any other
        value; the case is dropped.

        A text that is a JSON object or array stays one: a value is put into its strings escaped,
        `Zakład "Wichura"` with its quotes, also in a JSON text inside another and in a fenced
        block of a longer answer. A stream cannot tell, so :meth:`stream_restorer` takes `escape`.

        Args:
            text: an answer, or any text with the turn's tokens.
            as_held: give every value as it was masked, the case dropped, as
                :meth:`restore_data` describes.
        """
        check_text(text)
        check_flag("as_held", as_held)
        return restored_in(
            text,
            lambda part: restored(part, self._mapping, as_held=as_held),
            lambda part: restored(part, self._mapping, escape=as_read, as_held=as_held),
        )

    def restore_data(self, value: Any, *, as_held: bool = False) -> Any:
        """Restore every string inside a JSON-like value, such as the arguments of a tool call.

        Keys and values that are not strings are left as they are, and so is the value itself.

        Args:
            value: the value to restore; it is not modified.
            as_held: give every value as it was masked, and drop a case the model added. A tool
                that looks a name up in the records it was masked from needs it written as those
                records hold it: ``<OSOBA_1:dopełniacz>`` is then "Jan Kowalski" when the records
                said "Jan Kowalski", not "Jana Kowalskiego". A value first written in a message,
                not in the records, is held in that message's case: after "Umów mnie z Janem
                Kowalskim" it is "Janem Kowalskim". For such a value leave `as_held` off: the
                Polish note asks for ``<OSOBA_1:mianownik>`` in tool arguments, which the
                default restores as "Jan Kowalski".
        """
        if isinstance(value, str):
            return self.restore(value, as_held=as_held)
        if isinstance(value, Mapping):
            return {key: self.restore_data(item, as_held=as_held) for key, item in value.items()}
        if isinstance(value, list):
            return [self.restore_data(item, as_held=as_held) for item in value]
        if isinstance(value, tuple):
            return tuple(self.restore_data(item, as_held=as_held) for item in value)
        return value

    def stream_restorer(self, *, escape: Callable[[str], str] | None = None) -> StreamRestorer:
        """Return a restorer for one streamed answer, which keeps a token split across chunks whole.

        Take a new one for every answer the model streams. One answer cut short by a limit of
        tokens and carried on by another call keeps its restorer: feed it the rest, and call
        ``flush()`` only at the end, or a token cut between the two calls stays in halves.

        Args:
            escape: applied to every value put back. An answer in JSON or a tool's arguments
                streamed as text need ``lambda value: json.dumps(value)[1:-1]``, or a value with
                a quotation mark in it breaks the JSON.
        """
        return StreamRestorer(self._mapping, escape=escape)

    def unknown_tokens(self, text: str) -> list[str]:
        """Return the tokens in `text` that restoring leaves in it, as the model wrote them.

        They are the ones the turn never handed out, which the model made up, and those of the
        turn it wrote in a way that is no token any more: ``<osoba_1>``, ``<OSOBA 1>``,
        ``<OSOBĄ_1>``, ``&lt;OSOBA_1&gt;``, ``OSOBA_1``. Those are reported, not
        restored: what looks like one may be a tag or a name in code, where a person's data has no
        place. A long number in a token the turn does not know may be an identifier, so it is left
        out: ``<PESEL_…>``.

        It runs no detector, so it is cheap enough for every answer; :meth:`sweep` also looks for
        personal data the answer added.
        """
        check_text(text)
        return self._not_its_own(unknown_tokens(text, dict(self._mapping)))

    def _not_its_own(self, tokens: list[str]) -> list[str]:
        """Leave out what the turn wrote itself: ``[OSOBA_1]``, typed text of a plain input."""
        return [token for token in tokens if not (self._plain_input and token.startswith("["))]

    def sweep(self, restored_text: str) -> SweepReport:
        """Check a restored answer for invented tokens and personal data nobody sent.

        It runs the turn's detectors on the answer, the language model included. A value of the
        conversation is no news to it, however the model came by it; to learn whether the model
        wrote one without its token, run :func:`~polanon.leaked_tokens` on the answer before it is
        restored.
        """
        report = self._anonymizer.sweep(restored_text, self._mapping)
        return SweepReport(self._not_its_own(report.unknown_tokens), report.new_spans)

    @property
    def value_counts(self) -> dict[str, int]:
        """How many values of each type the turn masked, such as ``{"PERSON": 2, "NIP": 1}``.

        A value counts once however often it was written, where
        :attr:`AnonymizationResult.entity_counts` counts every place masked in one text.
        A placeholder the caller wrote, which stands for itself in the mapping, is not counted.
        A surname written alone is a value of its own, ``<OSOBA_1:nazwisko:celownik>`` a
        ``PERSON``, as it was when it had a token of its own, and counts once where the mapping
        holds it twice: under its person's token, and under one of its own from when a second
        person with the surname joined the conversation.
        """
        values = {
            (held_type(token) or token, value)
            for token, value in self._mapping.items()
            if value != token
        }
        return dict(Counter(kind for kind, _ in values))

    def counts(self) -> dict[str, int]:
        """Return :attr:`value_counts`, under its name up to 0.5.2. Deprecated."""
        warnings.warn(
            "MaskedTurn.counts() is deprecated: use the property MaskedTurn.value_counts",
            DeprecationWarning,
            stacklevel=2,
        )
        return self.value_counts

    def _message(self, message: Mapping[str, Any], text: _Text) -> dict[str, Any]:
        """Copy one message with `text` applied to everything in it that carries data."""
        if not isinstance(message, Mapping):
            raise TypeError(f"a message is a dictionary, not {type(message).__name__}")
        out = dict(message)
        content = message.get("content")
        if content is not None:
            tool = message.get("role") == "tool"
            out["content"] = (
                self._tool_content(content, text) if tool else self._content(content, text)
            )
        if message.get("tool_calls"):
            if not isinstance(message["tool_calls"], Iterable):
                kind = type(message["tool_calls"]).__name__
                raise TypeError(f"the tool_calls of a message are a list, not {kind}")
            calls = (self._tool_call(call, text) for call in message["tool_calls"])
            out["tool_calls"] = [call for call in calls if call is not None]
        if isinstance(message.get("function_call"), Mapping):
            out["function_call"] = self._arguments_of(message["function_call"], text)
        elif message.get("function_call") is not None:
            out["function_call"] = masked_strings(message["function_call"], text)
        for field in ("refusal", *_REASONING_FIELDS):
            if message.get(field) is not None:
                out[field] = masked_strings(message[field], text, known=self._known_numbers)
        details = message.get("reasoning_details")
        if isinstance(details, list):
            out["reasoning_details"] = [_reasoning_detail(detail, text) for detail in details]
        elif details is not None:
            out["reasoning_details"] = _reasoning_detail(details, text)
        if message.get("audio") is not None:  # an earlier answer in audio, named by its id
            out["audio"] = self.mask_around_files({"audio": message["audio"]})["audio"]
        return out

    def _content(self, content: Any, text: _Text) -> Any:
        """A message's content: a text, or a list of blocks."""
        if isinstance(content, str):
            return text(content)
        if isinstance(content, list):
            blocks = (self._block(block, text) for block in content)
            return [block for block in blocks if block is not None]
        raise TypeError(f"message content is a str or a list, not {type(content).__name__}")

    def _block(self, block: Any, text: _Text) -> dict[str, Any] | None:
        """One content block, or None when it is left out."""
        if not isinstance(block, Mapping):
            raise TypeError(f"a content block is a dictionary, not {type(block).__name__}")
        kind = block.get("type")
        if kind == "text":
            left_out = ("citations", "annotations")
            out = {key: item for key, item in block.items() if key not in left_out}
            out["text"] = text(block.get("text", ""))
            return out
        if kind == "tool_use":
            return {
                **block,
                "input": masked_strings(block.get("input") or {}, text, known=self._known_numbers),
            }
        if kind == "tool_result":
            out = dict(block)
            if block.get("content") is not None:
                out["content"] = self._tool_content(block["content"], text)
            return out
        return self._unmaskable(block, f"a {kind!r} block")

    def _tool_content(self, content: Any, text: _Text) -> Any:
        """What a tool returned: a text, often JSON, or a list of blocks, as MCP returns it."""

        def read(held: str) -> str:
            return _json_text(held, text, self._known_numbers)

        if isinstance(content, str):
            return read(content)
        return self._content(content, read)

    def _tool_call(self, call: Any, text: _Text) -> dict[str, Any] | None:
        """One OpenAI tool call, with its arguments masked."""
        if not isinstance(call, Mapping) or not isinstance(call.get("function"), Mapping):
            return self._unmaskable(call, "a tool call that is not a function call")
        return {**call, "function": self._arguments_of(call["function"], text)}

    def _arguments_of(self, function: Mapping[str, Any], text: _Text) -> dict[str, Any]:
        """A function call with its arguments masked, as JSON text or as a value."""
        out = dict(function)
        arguments = function.get("arguments")
        if isinstance(arguments, str):
            out["arguments"] = _json_text(arguments, text, self._known_numbers)
        elif arguments is not None:
            out["arguments"] = masked_strings(arguments, text, known=self._known_numbers)
        return out

    def _unmaskable(self, value: Any, what: str) -> dict[str, Any] | None:
        """Something no text mask reaches: refused, left out (None), or kept as it is."""
        if self._unknown_blocks == "raise":
            raise MaskingUnavailableError(
                f"{what} cannot be masked; pass unknown_blocks='drop' to leave such blocks out"
            )
        if self._unknown_blocks == "keep" and isinstance(value, Mapping):
            if value.get("type") in SEALED_BLOCKS:
                return dict(value)
            return self.mask_around_files(value)
        return None

    def mask_around_files(self, block: Mapping[str, Any]) -> dict[str, Any]:
        """Mask the texts of a block of a kind the turn does not know, and leave its files.

        A file is what no text mask reads: data in base64, the address of an image, an id and a
        file's name. Everything else, a document given as text, the results of a search, what a
        tool answered, is text as in any other block.
        """
        given: object = block
        if not isinstance(given, Mapping):
            raise TypeError(f"a content block is a dictionary, not {type(given).__name__}")
        with _not_too_deep():
            return {key: self._around_files(key, item, block) for key, item in block.items()}

    def _around_files(self, key: Any, item: Any, block: Mapping[str, Any]) -> Any:
        if isinstance(item, Mapping):
            return self.mask_around_files(item)
        if isinstance(item, list | tuple):
            return [self._around_files(key, one, block) for one in item]
        if isinstance(item, str) and _is_file(key, item, block):
            return item
        if isinstance(item, str) and json_container(item) is not None:
            return _json_text(item, self.mask, self._known_numbers)
        return self.mask_data({key: item})[key]


#: Content blocks of Anthropic's Messages API the provider signs: the model wrote them from masked
#: text, and a changed one fails its signature, so one that is kept is kept as it is.
SEALED_BLOCKS = frozenset({"thinking", "redacted_thinking"})

#: Fields in which a provider such as OpenRouter or DeepSeek returns a model's reasoning as text,
#: next to the answer. A client that keeps the answer sends them back with the history.
_REASONING_FIELDS = ("reasoning", "reasoning_content")
#: Fields of an item of ``reasoning_details`` that say what it is or that the provider sealed.
_SEALED_DETAIL_FIELDS = frozenset({"type", "id", "format", "index", "signature", "data"})


#: Fields of a block that hold a file's address or its name, which go with the file.
_FILE_FIELDS = frozenset({"url", "image_url", "file_url", "audio_url", "video_url", "filename"})
#: Fields that hold a file itself, and fields sealed by the provider.
_FILE_DATA = frozenset({"data", "file_data", "encrypted_content", "encrypted_index", "signature"})
#: Fields that name something in the API, when they are written as a name is.
_BLOCK_NAMES = frozenset(
    {"type", "id", "name", "role", "status", "format", "detail", "media_type", "mime_type", "index"}
    | {"call_id", "tool_use_id", "tool_call_id", "file_id", "container_id", "approval_request_id"}
    | {"server_label", "server_name"}
)
_NAME_IN_CODE = re.compile(r"[\w.:/+-]+")
#: A file in base64, alone or as a ``data:`` address; any other such address holds text.
_BASE64 = re.compile(r"(?:data:[^,\s]*;base64,)?[A-Za-z0-9+/_\-\r\n]*={0,2}\s*")


def _is_file(key: Any, item: str, block: Mapping[str, Any]) -> bool:
    """Whether a text under `key` of a block is a file, or names one, rather than says anything."""
    if key in _BLOCK_NAMES:
        return _NAME_IN_CODE.fullmatch(item) is not None
    if key in _FILE_FIELDS:
        return item.lstrip()[:5].lower() != "data:" or _BASE64.fullmatch(item) is not None
    kind = str(block.get("media_type") or block.get("mime_type") or "")
    as_text = block.get("type") == "text" or kind.startswith("text/")
    if key == "data" and as_text and block.get("type") != "base64":
        return False
    return key in _FILE_DATA and _BASE64.fullmatch(item) is not None


def without_emptied(
    originals: Sequence[Mapping[str, Any]], masked: Sequence[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Leave out the masked messages whose every block was left out, which no API takes.

    One that calls tools keeps the calls, without content, and the result of a tool stays, empty,
    since the call it answers is there.
    """
    kept: list[dict[str, Any]] = []
    for original, message in zip(originals, masked, strict=True):
        if message.get("content") == [] and original.get("content"):
            if message.get("tool_calls") or message.get("function_call"):
                message = {**message, "content": None}
            elif message.get("role") == "tool":
                message = {**message, "content": ""}
            else:
                continue
        kept.append(message)
    return kept


@contextmanager
def _not_too_deep() -> Iterator[None]:
    """Refuse a value nested deeper than Python reads, as anything else that cannot be masked."""
    try:
        yield
    except RecursionError:
        raise MaskingUnavailableError(
            "a value nested too deeply was not masked, so nothing may be sent to the model"
        ) from None


def _reasoning_detail(detail: Any, text: _Text) -> Any:
    """One item of ``reasoning_details``: its text masked, encrypted data and its kind as it is."""
    if not isinstance(detail, Mapping):
        return masked_strings(detail, text)
    out = dict(detail)
    for field, value in detail.items():
        if field not in _SEALED_DETAIL_FIELDS:
            out[field] = masked_strings(value, text)
    return out


def masked_strings(
    value: Any,
    text: _Text,
    default: Callable[[Any], Any] | None = None,
    known: _KnownNumbers = dict,
) -> Any:
    """Apply `text` to every string in a JSON-like value, and to each number that identifies.

    Args:
        value: the value to mask; it is not modified.
        text: masks one text.
        default: turns an object that is not JSON-like into one.
        known: gives the numbers already masked, as :func:`~polanon.leaks.known_numbers` does.
    """
    return _Walk(text, default, known).value(value)


@dataclass(frozen=True)
class _Label:
    """What a key says about its value, written the way the guards read it before a value."""

    before: str
    #: Written as a JSON string between quotes, so a password with a space in it is read whole.
    quoted: bool = False
    #: Whether a text under the key is read after the label, or only a number.
    texts: bool = True
    #: How many digits a number under the key has, in a number that may have lost its zeros.
    digits: range = range(0)
    #: How many it has with those zeros: the first of these it fits in.
    widths: tuple[int, ...] = ()


#: Keys that name a birth date, written without spaces, "_" or "-" and in lowercase.
_BIRTH_DATE_KEYS = frozenset(
    {"birthday", "birthdate", "dateofbirth", "dob", "dataurodzenia", "urodziny", "geburtsdatum"}
)
#: The same inside a longer key, "data_urodzenia_klienta", "patientBirthDate", its words joined.
_BIRTH_DATE_IN_A_KEY = re.compile(
    r"dataurodz|dataur$|birthda(?:te|y)|dateofbirth|geburtsdatum|^born$|^urodzon[aey]$"
)
#: A rule masks a date after this label as a birth date, eight digits together too.
_BIRTH_DATE = _Label("data urodzenia: ", digits=range(8, 9))
#: Keys that only hold the value the key above them names: ``{"telefon": {"numer": 601234567}}``.
_VALUE_KEYS = frozenset(
    {"value", "wartosc", "number", "numer", "nr", "date", "data", "current", "new", "old"}
)
#: Keys that hold a Polish tax number under a foreign name.
_TAX_ID_KEYS = re.compile(r"(?:vat|tax)(?:id|no|nr|number|identifier)$")
_NIP = _Label("NIP: ", digits=range(10, 11))
#: Words of a key that say which identifier a number under it is. Without one, nine digits are an
#: amount or an order as often as a phone, and one number in eleven has the checksum of a NIP.
_NUMBER_LABELS = (
    (re.compile(r"pesel\w*"), _Label("PESEL: ", digits=range(8, 12), widths=(11,))),
    (re.compile(r"nip"), _NIP),
    (re.compile(r"regon"), _Label("REGON: ", texts=False, digits=range(7, 15), widths=(9, 14))),
    (
        re.compile(r"telefon\w*|komork\w*|\w*phones?|tel|kom|mobile|fax|msisdn"),
        _Label("tel. ", texts=False, digits=range(9, 16)),
    ),
    (
        re.compile(r"kont[oa]|rachun\w*|nrb|iban|account"),
        _Label("nr konta: ", digits=range(24, 27), widths=(26,)),
    ),
    # "nr karty: " alone may be a patient's, and a key like "nr_karty_sieciowej" is nobody's.
    (re.compile(r"kart[ay]|card"), _Label("nr karty kredytowej: ", digits=range(12, 20))),
)
#: The label of a key that says what it holds in the same words a table or a text's JSON does. The
#: guards read the value as they read ``"ulica": "Lipowa 5"`` in a text.
_FIELD_LABELS = {
    "KRS": _Label("KRS: ", digits=range(5, 11), widths=(10,)),
    "PL_ID": _Label('"dowod": ', quoted=True),
    "PL_PASSPORT": _Label('"paszport": ', quoted=True),
    "PLATE": _Label('"nr_rej": ', quoted=True),
    "LAND_REGISTER": _Label('"nr_kw": ', quoted=True),
    "DRIVING_LICENCE": _Label('"nr_prawa_jazdy": ', quoted=True),
    "DOCUMENT_NUMBER": _Label('"nr_legitymacji": ', quoted=True, digits=range(5, 19)),
    "LOCATION": _Label('"miasto": ', quoted=True),
    "PERSON": _Label('"nazwisko": ', quoted=True),
    "POSTAL_CODE": _Label('"kod_pocztowy": ', quoted=True, digits=range(4, 6)),
    "TAX_ID": _Label('"ssn": ', quoted=True, digits=range(9, 12)),
    "CUSTOMER_NUMBER": _Label('"nr_klienta": ', quoted=True, digits=range(5, 19)),
    "CONTRACT_NUMBER": _Label('"nr_umowy": ', quoted=True, digits=range(5, 19)),
}
#: And for one that says who or what its value is and not that it is a name or a number.
_OTHER_LABELS = {
    "PERSON": _Label('"osoba": ', quoted=True),
    "CUSTOMER_NUMBER": _Label('"klient": ', quoted=True, digits=range(7, 19)),
    "CONTRACT_NUMBER": _Label('"umowa": ', quoted=True, digits=range(7, 19)),
    "CREDIT_CARD": _Label('"nr_karty": ', quoted=True, digits=range(5, 20)),
}
#: The same for a key that may hold the number of a row as well, ``"customer_id": 42``.
_ROW_LABELS = {
    "CUSTOMER_NUMBER": _Label('"customer_id": ', quoted=True, digits=range(5, 19)),
    "CONTRACT_NUMBER": _Label('"contract_id": ', quoted=True, digits=range(5, 19)),
}
_STREET = _Label('"ulica": ', quoted=True)
_ADDRESS = _Label('"adres": ', quoted=True)


def _label_of(key: Any) -> _Label | None:
    """The label the guards read a value under `key` after, or None for a key that says nothing."""
    if not isinstance(key, str):
        return None
    words = key_words(key)
    name = "".join(words)
    if "dob" in words or name in _BIRTH_DATE_KEYS or _BIRTH_DATE_IN_A_KEY.search(name):
        return _BIRTH_DATE
    kind = credential_kind(key)
    if kind:
        return _Label(f'"{kind}": ', quoted=True, digits=range(4, 21))
    if _TAX_ID_KEYS.search(name):
        return _NIP
    field = kind_of(key)
    if field == "ADDRESS":
        return _STREET if names_a_street(key) else _ADDRESS
    if field == "PERSON" and names_somebody(key):
        return _OTHER_LABELS["CUSTOMER_NUMBER" if names_a_customer(key) else field]
    if field == "CREDIT_CARD" and names_a_card(key):
        return _OTHER_LABELS[field]
    if field == "CONTRACT_NUMBER" and needs_a_telling_number(key):
        return _OTHER_LABELS[field]
    if field in _ROW_LABELS and may_count_rows(key):
        return _ROW_LABELS[field]
    if field in _FIELD_LABELS:
        return _FIELD_LABELS[field]
    if says_about_a_value(words):
        return None
    for pattern, label in _NUMBER_LABELS:
        if any(pattern.fullmatch(word) for word in words):
            return label
    return None


def _label_in(key: Any, holder: Any) -> _Label | None:
    """The label of a key of the object under the key `holder`: a customer's "id" numbers them."""
    if isinstance(key, str) and isinstance(holder, str):
        key = field_in(key, of_a_customer=names_a_customer(holder))
    return _label_of(key)


def _only_holds(key: Any) -> bool:
    """Whether a key says nothing but that the value named above it is here."""
    return isinstance(key, str) and "".join(key_words(key)) in _VALUE_KEYS


@dataclass(frozen=True)
class _Walk:
    """One pass over a JSON-like value, with what it masks a text and a number by."""

    text: _Text
    default: Callable[[Any], Any] | None
    known: _KnownNumbers

    def value(self, item: Any, label: _Label | None = None, holder: Any = None) -> Any:
        """Mask one value, read after the label its key gave it, and so each item of a list.

        A contact book an agent read held a birthday under the key "birthday", and the guards,
        shown the value alone, let the date go out: a date is no birth date without its label,
        and a password is a word like any other. An object goes through `default` first: a
        database returns a birth date as a ``date``, which is a text only after that. `holder` is
        the key an object or a list of objects stands under.
        """
        if isinstance(item, str):
            return self._after(item, label) if label and label.texts else self.text(item)
        if item is None or isinstance(item, bool):
            return item
        if isinstance(item, int | float):
            return self._number(item, label)
        if isinstance(item, Mapping):
            return {
                key: self.value(
                    one, _label_in(key, holder) or (label if _only_holds(key) else None), key
                )
                for key, one in item.items()
            }
        if isinstance(item, list):
            return [self.value(one, label, holder) for one in item]
        if isinstance(item, tuple):
            return tuple(self.value(one, label, holder) for one in item)
        if self.default is None:
            raise TypeError(
                f"cannot mask a {type(item).__name__}: convert it first, or pass default=str"
            )
        converted = self.default(item)
        if converted is item:
            raise TypeError(f"default returned the {type(item).__name__} it was given")
        return self.value(converted, label, holder)

    def _number(self, number: float, label: _Label | None) -> Any:
        """The token of a number that identifies somebody, or the number as it is.

        It is masked when the conversation already hides it, when its key says what it is, and
        when it is a PESEL by its checksum and its date, with the zero a number loses put back.
        """
        digits = digits_of(number)
        if digits is None:
            return number
        held = self.known().get(digits)
        if held is not None:
            return self.text(held[1])
        if label is not None and len(digits) in label.digits:
            width = next((width for width in label.widths if len(digits) <= width), 0)
            written = digits.zfill(width)
            masked = self._after(written, label)
        else:
            written = digits
            # As in a text: somebody born in 2000-2009. A month without the 20 added for this
            # century is of 1900-1909, and twice as many orders and ids would pass for a PESEL.
            if len(digits) == 10 and int(digits[1:3]) > 12:
                written = pesel_with_its_zeros(digits, labelled=False)
            masked = self.text(written) if is_valid_pesel(written) else written
        return number if masked == written else masked

    def _after(self, value: str, label: _Label) -> str:
        """Mask a text after its label, or alone if the masking ever touched the label.

        A password over several lines is masked line by line: a quoted value ends with its line.
        """
        if "\n" in value and label.before == '"password": ':
            return "\n".join(self._after(line, label) for line in value.split("\n"))
        after = ("'" if '"' in value else '"') if label.quoted and not value.isdigit() else ""
        before = label.before + after
        masked = self.text(f"{before}{value}{after}")
        if masked.startswith(before) and masked.endswith(after):
            return masked[len(before) : len(masked) - len(after)]
        return self.text(value)


def _json_text(content: str, text: _Text, known: _KnownNumbers) -> str:
    """Mask a text that may be a JSON object or array, keeping the JSON valid."""
    parsed = json_container(content)
    if parsed is None:
        return text(content)
    return json_written(masked_strings(parsed, text, known=known))


def _with_known_values(anonymizer: Anonymizer, terms: list[str]) -> Anonymizer:
    """The anonymizer's own guards, so the language model is not loaded again, plus a denylist."""
    from polanon import Anonymizer as Facade  # the facade imports this module

    try:
        denylist = DenylistGuard(terms)
    except Exception as exc:
        raise MaskingUnavailableError(_failure(exc, "the known values")) from None
    return Facade(
        [*anonymizer.guards, denylist],
        enabled=anonymizer.enabled | {"ORG"},
        allowlist=anonymizer.allowlist,
        pseudonyms=anonymizer.pseudonyms,
        institutions=anonymizer.institutions,
    )


def _listed(messages: object, taker: str) -> list[Any]:
    """The messages as a list, or a TypeError for one message, a text or no list at all."""
    if isinstance(messages, str | Mapping) or not isinstance(messages, Iterable):
        kind = type(messages).__name__
        raise TypeError(
            f"{taker} takes a list of messages, not a {kind}: pass [message], or a text "
            "to turn.mask"
        )
    return list(messages)


def _defused(text: str) -> str:
    """Write every token-shaped text in square brackets, ``[OSOBA_1]``: no turn reads it as one."""
    return CASED_TOKEN_RE.sub(lambda match: f"[{match[0][1:-1]}]", text)


def _failure(exc: Exception, what: str = "the text") -> str:
    """Name a failure without quoting anything: an error's own message may carry the text."""
    return (
        f"masking {what} failed with {failure_of(exc)}, so nothing may be sent to the model; the "
        "error itself may quote the text and is left out: to read it, mask an invented text of the "
        "same shape with anonymize_sync()"
    )
