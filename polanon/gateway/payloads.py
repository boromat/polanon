"""The payloads of the OpenAI API, masked on the way out and restored on the way back.

Everything here works on plain dictionaries and needs nothing beyond the standard library, so it
is tested without a server. A :class:`~polanon.turn.MaskedTurn` does the masking: one turn per
call, so the history, the question and every tool result give a value the same token, and the
mapping that restores the answer is the one the request was masked with.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Collection, Mapping
from functools import partial
from typing import Any, Literal

# The last check lived here until 0.4.2 and moved to the core, where any application can run it.
from polanon._json import as_read, json_container, json_written, restored_in
from polanon.leaks import leaked_tokens as leaked_tokens
from polanon.pipeline import mask_known_values
from polanon.stream_restore import StreamRestorer, restored
from polanon.turn import SEALED_BLOCKS as _SEALED_BLOCKS
from polanon.turn import MaskedTurn, masked_strings, settled, without_emptied
from polanon.types import MaskingUnavailableError

#: Items of a Responses API input that carry nothing to mask: blobs the provider sealed from text
#: it got masked, which no one else can read or change.
_SEALED_ITEMS = frozenset({"compaction"})
#: Content parts of a Responses API message whose text is masked.
_TEXT_PARTS = frozenset({"input_text", "output_text", "text", "summary_text", "reasoning_text"})
#: Fields of a Responses API request that keep the conversation at the provider, so the next call
#: would bring back tokens of values the gateway no longer holds.
_PROVIDER_STATE = ("previous_response_id", "conversation")

#: Roles whose ``name`` field names a participant, which may be a person; for a ``tool`` or a
#: ``function`` message it names the function and stays.
_PARTICIPANT_ROLES = frozenset({"system", "developer", "user", "assistant"})

#: Fields of a chat completion request, other than the messages, that carry text the operator's
#: users wrote: an end user's identifier, the metadata stored with a completion, and the content a
#: predicted output is compared with. Tools and answer formats are masked apart, in their prose
#: only: see :func:`_schema`.
_TEXT_FIELDS = ("user", "safety_identifier", "metadata", "prediction")
#: The same fields of a Responses API request.
_RESPONSES_TEXT_FIELDS = ("user", "safety_identifier", "metadata")

#: Keys of a JSON schema whose string is prose somebody wrote, and keys whose value is an example
#: of the data itself. Everything else in a schema is its shape and passes as it is.
_SCHEMA_PROSE = frozenset({"description", "title"})
_SCHEMA_VALUES = frozenset({"enum", "const", "default", "examples", "example"})
#: Keys of a JSON schema that name schemas: the names are the shape, the schemas are walked.
_SCHEMA_MAPS = frozenset(
    {"properties", "patternProperties", "$defs", "definitions", "dependentSchemas"}
)

#: Fields of a request that tell the provider how to run the model, or carry the key it runs with:
#: they pass as they came. Every other field the gateway does not know is masked, so one an API
#: adds, or one only some servers read, such as the ``documents`` of a RAG call, never leaves in
#: clear because nobody listed it.
_SETTINGS = frozenset({
    "anthropic_beta", "anthropic_version", "api_base", "api_key", "audio", "background", "betas",
    "cache_control", "container", "conversation", "dimensions",
    "encoding_format", "frequency_penalty", "function_call", "grammar", "guided_decoding_backend",
    "guided_grammar", "guided_regex", "include", "inference_geo", "input_type", "keep_alive",
    "logit_bias", "logprobs", "max_completion_tokens", "max_output_tokens", "max_tokens",
    "max_tool_calls", "mcp_servers", "min_p", "modalities", "model", "models", "n",
    "parallel_tool_calls", "presence_penalty", "previous_response_id", "prompt_cache_retention",
    "provider", "reasoning", "reasoning_effort", "repetition_penalty", "route", "seed",
    "service_tier", "speed", "stop_token_ids", "store", "stream", "stream_options", "task",
    "temperature", "think", "thinking", "tool_choice", "top_a", "top_k", "top_logprobs", "top_p",
    "transforms", "truncation", "typical_p", "verbosity",
})  # fmt: skip
#: The same for a tool: its name and kind, where its server is and how to sign in there. A tool's
#: description and schemas are masked in their prose, and any other field of it as data.
_TOOL_SETTINGS = frozenset({
    "allowed_callers", "allowed_domains", "allowed_tools", "authorization", "background",
    "blocked_domains", "cache_control", "connector_id", "container", "defer_loading",
    "display_height_px", "display_number", "display_width_px", "eager_input_streaming",
    "environment", "file_ids", "headers", "max_characters", "max_num_results", "max_uses",
    "model", "name", "output_format", "quality", "ranking_options", "require_approval",
    "search_context_size", "server_label", "server_url", "size", "strict", "syntax", "type",
    "vector_store_ids",
})  # fmt: skip
#: Settings of a Responses API request's ``text`` and ``prompt`` and of Anthropic's
#: ``output_config``: what else stands beside them is masked as data.
_TEXT_SETTINGS = frozenset({"verbosity"})
_PROMPT_SETTINGS = frozenset({"id", "version"})
_OUTPUT_SETTINGS = frozenset({"effort", "task_budget"})
#: Fields of a chat message that :meth:`MaskedTurn.mask_messages` masks or that name something in
#: the API. ``annotations`` is left out of the request: it cites pages by a position in the text.
_MESSAGE_FIELDS = frozenset({
    "annotations", "audio", "cache_control", "content", "extra_content", "function_call", "id",
    "name", "partial",
    "prefix", "reasoning", "reasoning_content", "reasoning_details", "refusal", "role",
    "tool_call_id", "tool_calls", "type",
})  # fmt: skip

#: The same for the pieces of a message: a block of text, a call of a tool, what the tool gave
#: back, and an item of a Responses API input. ``extra_content`` and the signatures are the
#: provider's own, checked when they come back, so a mask would break them.
_PIECE_FIELDS = frozenset({
    "annotations", "arguments", "cache_control", "call_id", "caller", "citations", "content",
    "encrypted_content", "extra_content", "function", "id", "index", "input", "is_error", "name",
    "namespace", "output", "phase", "refusal", "role", "signature", "status", "summary", "text",
    "thought_signature", "tool_use_id", "type",
})  # fmt: skip
#: The kinds of pieces the gateway reads; any other is refused, left out or passed whole.
_PIECES = frozenset({
    None, "message", "text", "input_text", "output_text", "summary_text", "reasoning_text",
    "refusal", "tool_use", "tool_result", "function", "function_call", "function_call_output",
    "custom_tool_call", "custom_tool_call_output", "reasoning",
})  # fmt: skip

#: Those of them that hold data, and which of these a kind of piece has: it is masked by its kind.
#: One a kind does not have, such as the ``output`` of a text, is a field like any unknown one.
_PIECE_DATA = frozenset({
    "annotations", "arguments", "citations", "content", "input", "output", "refusal", "summary",
    "text",
})  # fmt: skip
_TEXT_DATA = frozenset({"text", "annotations", "citations"})
_KIND_DATA: dict[str | None, frozenset[str]] = {
    None: frozenset({"content"}),
    "message": frozenset({"content"}),
    **dict.fromkeys(_TEXT_PARTS, _TEXT_DATA),
    "refusal": frozenset({"refusal"}),
    "tool_use": frozenset({"input"}),
    "tool_result": frozenset({"content"}),
    "function_call": frozenset({"arguments"}),
    "function_call_output": frozenset({"output"}),
    "custom_tool_call": frozenset({"input"}),
    "custom_tool_call_output": frozenset({"output"}),
    "reasoning": frozenset({"summary", "content"}),
}

#: The fields of a call of a function in a chat.
_CALL_FIELDS = _PIECE_FIELDS - _PIECE_DATA | {"arguments"}

#: Fields with the texts that end an answer, and those of them that only name a role in a chat,
#: ``"\\n\\nHuman:"``: the Polish model reads that one as a company.
_STOPS = frozenset({"stop", "stop_sequences"})
_ROLE_MARK = re.compile(
    r"(?i)[\W_]*(?:human|user|assistant|system|ai|bot|tool|function|observation|thought|action"
    r"|question|answer|input|output|response|instruction)?[\W_]*"
)

_Text = Callable[[str], str]

#: What the gateway does with content it cannot mask, such as an image.
_Unsupported = Literal["refuse", "drop", "pass"]


class GatewayRequestError(ValueError):
    """A request the gateway refuses to forward, with a message for the client.

    The message names what is wrong and never quotes the payload, which may hold personal data.
    """


def mask_chat_request(
    turn: MaskedTurn, body: Mapping[str, Any], *, instructions: str | None = None
) -> dict[str, Any]:
    """Return a ``/chat/completions`` request with everything that carries data masked.

    The messages are masked by :meth:`MaskedTurn.mask_messages`: text, tool results and the
    arguments of earlier tool calls. A participant's ``name`` is left out, since it may be a
    person's and the API allows no token there. An end user's identifier, stored metadata and a
    predicted output are masked as well, and so is the prose of the tools, the legacy
    ``functions`` and a JSON-schema ``response_format``: descriptions, titles and the example
    values of ``enum``, ``const``, ``default`` and ``examples``, while names, types and property
    names stay, so the tools keep working. A value found in a tool is masked in the messages too,
    and one found in the messages in every tool. Any other field, of the request or of a message,
    is masked too, as data, unless it is a setting of the model such as ``temperature`` or
    ``provider``; the ``annotations`` of an earlier answer are left out. An answer in audio cannot
    be restored, so a request for one is refused.

    Args:
        turn: the turn of this call; its mapping restores the answer afterwards.
        body: the request as the client sent it; it is not modified.
        instructions: a note telling the model what the tokens are, added to the first system
            message or as a new one; None leaves the messages as they are.

    Raises:
        GatewayRequestError: for a request without a list of messages, or one asking for audio.
        MaskingUnavailableError: when masking fails, or for content that cannot be masked, such
            as an image, while the turn refuses it.
    """
    messages = body.get("messages")
    if not isinstance(messages, list) or not messages:
        raise GatewayRequestError("a chat completion needs a non-empty list of messages")
    modalities = body.get("modalities")
    if isinstance(modalities, list) and any(item != "text" for item in modalities):
        raise GatewayRequestError("the polanon gateway can restore text answers only, not audio")
    defined = _chat_definitions(body, turn.mask)
    known = {"messages", *defined, *_TEXT_FIELDS}
    _with_masked_pieces(turn, messages, messages=True)
    _masked_others(turn, body, messages, known)
    masked = [_without_participant(message) for message in turn.mask_each(messages)]
    out = {**body, **defined}
    for field in _TEXT_FIELDS:
        if body.get(field) is not None:
            out[field] = turn.mask_data(body[field])
    others, beside = _masked_others(turn, body, messages, known)
    masked = [{**message, **extra} for message, extra in zip(masked, beside, strict=True)]
    out.update(others)
    masked = _left_to_send(messages, _with_masked_pieces(turn, masked, messages=True))
    out["messages"] = masked
    if defined:
        out.update(_chat_definitions(out, _known_values(turn)))
    if instructions:
        out["messages"] = _with_instructions(masked, instructions)
    return out


def mask_embeddings_request(turn: MaskedTurn, body: Mapping[str, Any]) -> dict[str, Any]:
    """Return an ``/embeddings`` request with its input masked, one turn for every text.

    A field that is neither the input nor a setting of the model is masked as data.

    Raises:
        GatewayRequestError: for an input that is not text, such as token ids, which cannot be
            read and so cannot be masked.
        MaskingUnavailableError: when masking fails.
    """
    value = body.get("input")
    _masked_others(turn, body, [], {"input", "user"})
    if isinstance(value, str):
        masked: str | list[str] = turn.mask(value)
    elif isinstance(value, list) and all(isinstance(item, str) for item in value):
        masked = [turn.mask(item) for item in value]
    else:
        raise GatewayRequestError(
            "the polanon gateway embeds text only: input is a string or a list of strings"
        )
    out = {**body, "input": masked}
    if body.get("user") is not None:
        out["user"] = turn.mask_data(body["user"])
    return {**out, **_masked_others(turn, body, [], {"input", "user"})[0]}


def mask_responses_request(
    turn: MaskedTurn,
    body: Mapping[str, Any],
    *,
    instructions: str | None = None,
    drop_unsupported: bool = False,
    pass_unsupported: bool = False,
) -> dict[str, Any]:
    """Return a ``/responses`` request with everything that carries data masked.

    The instructions and every item of the input are masked: the text of messages, the arguments
    and the output of tool calls, and the summary of a model's reasoning, which the gateway
    restored on the way back. Encrypted reasoning and compaction pass as they are: the provider
    sealed them from text it got masked. A value first recognised in a later item is also masked
    in the earlier ones, as :meth:`MaskedTurn.mask_messages` does for chat messages. The prose of
    the tools and of a JSON-schema answer format in ``text.format`` is masked as
    :func:`mask_chat_request` masks it, and so is every field that is not a setting of the model.

    The gateway keeps nothing between calls, so the client sends the whole conversation, as
    Hermes Agent does with ``store: false``. A request that leaves it at the provider, with
    ``previous_response_id`` or ``conversation``, or asks for a ``background`` response to fetch
    later, would bring back tokens nobody can restore, and is refused.

    Args:
        turn: the turn of this call; its mapping restores the answer afterwards.
        body: the request as the client sent it; it is not modified.
        instructions: a note telling the model what the tokens are, added to the instructions;
            None leaves them as they are.
        drop_unsupported: leave out content that cannot be masked, such as an image, rather than
            refuse the call.
        pass_unsupported: send such content rather than refuse the call, its files unmasked and
            the text beside them masked.

    Raises:
        ValueError: when told both to drop and to pass what cannot be masked.
        GatewayRequestError: for a request that keeps state at the provider, asks for audio, or
            has an input or instructions that are neither text nor a list of items.
        MaskingUnavailableError: when masking fails, or for content that cannot be masked while
            neither `drop_unsupported` nor `pass_unsupported` is on.
    """
    if drop_unsupported and pass_unsupported:
        raise ValueError("content that cannot be masked is either left out or sent: drop or pass")
    unsupported: _Unsupported = (
        "drop" if drop_unsupported else "pass" if pass_unsupported else "refuse"
    )
    for field in _PROVIDER_STATE:
        if body.get(field):
            raise GatewayRequestError(
                f"the polanon gateway keeps nothing between calls, so it cannot restore a "
                f"conversation kept by {field}: send the whole conversation in input instead"
            )
    if body.get("background"):
        raise GatewayRequestError(
            "the polanon gateway cannot restore a response fetched later: background is not "
            "supported"
        )
    modalities = body.get("modalities")
    if isinstance(modalities, list) and any(item != "text" for item in modalities):
        raise GatewayRequestError("the polanon gateway can restore text answers only, not audio")
    value = body.get("input")
    if value is not None and not isinstance(value, str | list):
        raise GatewayRequestError("input is a string or a list of items")
    told = body.get("instructions")
    if told is not None and not isinstance(told, str | list):
        raise GatewayRequestError("instructions are a string or a list of items")
    defined = _responses_definitions(body, turn.mask)
    known = {"input", "instructions", *_RESPONSES_TEXT_FIELDS, *defined}
    if isinstance(body.get("prompt"), Mapping):
        known.add("prompt")
    _masked_others(turn, body, [], known)
    given = {"instructions": told, "input": value}
    pieces: list[tuple[str, Any]] = []
    for field, texts in given.items():
        _with_masked_pieces(turn, texts)
        if texts is not None:
            pieces.extend((field, item) for item in (texts if isinstance(texts, list) else [texts]))

    def mask(field: str, original: Any) -> Any:
        if isinstance(given[field], list):
            return _item(turn, original, unsupported)
        return turn.mask(original)

    done = settled(pieces, lambda piece: mask(*piece), lambda: len(turn.mapping))
    out = {**body, **defined}
    for field, texts in given.items():
        masked = [item for (of, _), item in zip(pieces, done, strict=True) if of == field]
        if isinstance(texts, str):
            out[field] = masked[0]
        elif isinstance(texts, list):
            items = [item for item in masked if item is not None]
            out[field] = _with_masked_pieces(turn, items)
    for field in _RESPONSES_TEXT_FIELDS:
        if body.get(field) is not None:
            out[field] = turn.mask_data(body[field])
    prompt = body.get("prompt")
    if isinstance(prompt, Mapping):
        out["prompt"] = _beside(turn.mask_data, prompt, _PROMPT_SETTINGS)
    out.update(_masked_others(turn, body, [], known)[0])
    if defined:
        out.update(_responses_definitions(out, _known_values(turn)))
    if instructions:
        before = out.get("instructions")
        if isinstance(before, list):
            out["instructions"] = [*before, {"role": "developer", "content": instructions}]
        else:
            out["instructions"] = f"{before}\n\n{instructions}" if before else instructions
    return out


def asks_for_json(body: Mapping[str, Any]) -> bool:
    """Whether a request of any of the APIs asks for an answer in JSON, by a schema or without.

    A value put back into such an answer as it streams is escaped, or a quotation mark in it
    would break the JSON. A whole answer shows by itself what it is.
    """
    text, config = body.get("text"), body.get("output_config")
    for held in (
        body.get("response_format"),
        body.get("output_format"),
        text.get("format") if isinstance(text, Mapping) else None,
        config.get("format") if isinstance(config, Mapping) else None,
    ):
        if isinstance(held, Mapping) and held.get("type") in ("json_object", "json_schema"):
            return True
    return isinstance(body.get("guided_json"), Mapping | str) or bool(body.get("format"))


def restore_chat_response(turn: MaskedTurn, body: Any) -> Any:
    """Put the original values back into a ``/chat/completions`` response.

    Every text in it is restored: the content, a refusal, a provider's reasoning text. The
    arguments of a tool call are JSON, so a value is written into them escaped, and they stay
    valid JSON whatever quotes or backslashes the value holds.
    """
    return _restored(body, turn.mapping)


def restore_responses_response(turn: MaskedTurn, body: Any) -> Any:
    """Put the original values back into a ``/responses`` response.

    Every text of every output item is restored, a reasoning summary included, and so is the
    echo of the instructions; the arguments of a function call stay valid JSON.
    """
    return _restored(body, turn.mapping)


#: The text of a ``content_block_delta``, by the delta's type.
_DELTA_TEXT = {"text_delta": "text", "input_json_delta": "partial_json"}


def mask_messages_request(
    turn: MaskedTurn, body: Mapping[str, Any], *, instructions: str | None = None
) -> dict[str, Any]:
    """Return an Anthropic ``/messages`` request with everything that carries data masked.

    The system prompt, a text or a list of text blocks, is masked as the first of the messages,
    and the messages as :meth:`MaskedTurn.mask_messages` masks them: their text, the input of a
    ``tool_use`` block and the content of a ``tool_result``. The prose of the tools and of their
    ``input_schema`` is masked as for the OpenAI API, and so are ``metadata``, the answer format
    and every other field that is not a setting of the model. A ``thinking`` or
    ``redacted_thinking`` block is the model's own, written from masked text, and the provider
    checks its signature, so it passes as it came; the gateway's last check still searches it.

    Args:
        turn: the turn of this call; its mapping restores the answer afterwards.
        body: the request as the client sent it; it is not modified.
        instructions: a note telling the model what the tokens are, added to the system prompt;
            None leaves it as it is.

    Raises:
        GatewayRequestError: for a request without a list of messages.
        MaskingUnavailableError: when masking fails, or for content that cannot be masked, such
            as an image, while the turn refuses it.
    """
    messages = body.get("messages")
    if not isinstance(messages, list) or not messages:
        raise GatewayRequestError("a message request needs a non-empty list of messages")
    defined = _messages_definitions(body, turn.mask)
    known = {"messages", "system", *defined}
    _masked_others(turn, body, messages, known)
    unsealed, sealed = _unsealed(messages)
    system = body.get("system")
    leading = [{"role": "system", "content": system}] if system is not None else []
    _with_masked_pieces(turn, [*leading, *unsealed], messages=True)
    masked = turn.mask_each([*leading, *unsealed])
    others, beside = _masked_others(turn, body, messages, known)
    masked = _with_masked_pieces(turn, masked, messages=True)
    asked = [
        {**_without_participant(message), **extra}
        for message, extra in zip(masked[len(leading) :], beside, strict=True)
    ]
    out = {
        **body,
        **defined,
        **others,
        "messages": _left_to_send(messages, _resealed(asked, sealed)),
    }
    if leading:
        out["system"] = masked[0]["content"]
    if defined:
        out.update(_messages_definitions(out, _known_values(turn)))
    if instructions:
        out["system"] = _system_with(out.get("system"), instructions)
    return out


def restore_messages_response(turn: MaskedTurn, body: Any) -> Any:
    """Put the original values back into an Anthropic ``/messages`` response.

    The text of every block is restored and the input of a ``tool_use`` block with it; a block
    the provider signed, thinking, stays as the model wrote it, so it can be sent back.
    """
    if not isinstance(body, dict):
        return _restored(body, turn.mapping)
    return _message_restored(body, turn.mapping)


class MessagesStream:
    """Restores the events of one streamed Anthropic ``/messages`` answer.

    Text arrives in ``content_block_delta`` events, as a ``text_delta`` or, for a tool's input,
    an ``input_json_delta``. Each block has its own restorer, and what it still holds goes out as
    one more delta right before the ``content_block_stop`` that closes the block. Thinking and
    signatures pass as they are; every other event is restored as it is.
    """

    def __init__(self, mapping: Mapping[str, str], *, json_answer: bool = False) -> None:
        """Start a stream restored with the mapping its request was masked with.

        With `json_answer` the text of the answer is JSON, and a value is escaped in it.
        """
        self._mapping = dict(mapping)
        self._json = json_answer
        self._blocks: dict[Any, tuple[dict[str, Any], str, StreamRestorer]] = {}

    def events(self, event: Any) -> list[Any]:
        """Return the events to send for one event of the provider, restored."""
        if not isinstance(event, dict):
            return [event]
        kind = event.get("type")
        delta = event.get("delta")
        if kind == "content_block_delta" and isinstance(delta, dict):
            field = _DELTA_TEXT.get(str(delta.get("type")))
            if field is None or not isinstance(delta.get(field), str):
                return [event]
            restorer = self._restorer(event, delta, field)
            return [{**event, "delta": {**delta, field: restorer.feed(delta[field])}}]
        if kind == "content_block_stop":
            return [*self._held(event.get("index")), event]
        if kind == "content_block_start":
            block = event.get("content_block")
            if isinstance(block, Mapping) and block.get("type") in _SEALED_BLOCKS:
                return [event]
        if kind == "message_start" and isinstance(event.get("message"), dict):
            message = event["message"]
            return [{**event, "message": _message_restored(message, self._mapping)}]
        return [_restored(event, self._mapping)]

    def rest(self) -> list[dict[str, Any]]:
        """Return a delta for every block the stream still holds back, for a stream cut short."""
        out: list[dict[str, Any]] = []
        for index in list(self._blocks):
            out.extend(self._held(index))
        return out

    def _restorer(self, event: dict[str, Any], delta: dict[str, Any], field: str) -> StreamRestorer:
        index = event.get("index")
        if index not in self._blocks:
            escape = _json_escaped if self._json or field == "partial_json" else None
            template = {**event, "delta": {**delta, field: ""}}
            self._blocks[index] = (template, field, StreamRestorer(self._mapping, escape=escape))
        return self._blocks[index][2]

    def _held(self, index: Any) -> list[dict[str, Any]]:
        """One more delta with what the block `index` still holds, or nothing."""
        found = self._blocks.pop(index, None)
        if found is None:
            return []
        template, field, restorer = found
        held = restorer.flush()
        if not held:
            return []
        return [{**template, "delta": {**template["delta"], field: held}}]


def _message_restored(body: dict[str, Any], mapping: Mapping[str, str]) -> dict[str, Any]:
    return {
        key: _blocks_restored(value, mapping) if key == "content" else _restored(value, mapping)
        for key, value in body.items()
    }


def _blocks_restored(content: Any, mapping: Mapping[str, str]) -> Any:
    if not isinstance(content, list):
        return _restored(content, mapping)
    return [
        block
        if isinstance(block, Mapping) and block.get("type") in _SEALED_BLOCKS
        else _restored(block, mapping)
        for block in content
    ]


def _unsealed(messages: list[Any]) -> tuple[list[Any], dict[int, list[Any]]]:
    """The messages without their signed blocks, and those blocks by the message they were in."""
    unsealed: list[Any] = []
    sealed: dict[int, list[Any]] = {}
    for index, message in enumerate(messages):
        content = message.get("content") if isinstance(message, Mapping) else None
        if isinstance(content, list):
            held = [
                b for b in content if isinstance(b, Mapping) and b.get("type") in _SEALED_BLOCKS
            ]
            if held:
                sealed[index] = held
                rest = [block for block in content if not any(block is item for item in held)]
                message = {**message, "content": rest}
        unsealed.append(message)
    return unsealed, sealed


def _resealed(masked: list[dict[str, Any]], sealed: dict[int, list[Any]]) -> list[dict[str, Any]]:
    """Put the signed blocks back first in their messages, where the API wants thinking."""
    out = []
    for index, message in enumerate(masked):
        held = sealed.get(index)
        if held:
            message = {**message, "content": [*held, *message.get("content", [])]}
        out.append(message)
    return out


def _system_with(system: Any, instructions: str) -> Any:
    """The system prompt with the note about tokens after it, a text or one more text block."""
    if system is None:
        return instructions
    if isinstance(system, list):
        return [*system, {"type": "text", "text": instructions}]
    return f"{system}\n\n{instructions}"


#: Where the two kinds of tool calls of a chat keep what the tool is called with.
_CALL_INPUT = {"function": "arguments", "custom": "input"}


class ChatStream:
    """Restores the chunks of one streamed ``/chat/completions`` answer.

    A provider cuts the answer anywhere, so a token can arrive as ``<OSO`` and ``BA_1>``. Every
    choice's text, and every tool call's arguments, has its own restorer, which holds back the
    start of a token until the rest arrives; what a choice still holds when it finishes goes out
    with its last chunk. So has each item of the ``reasoning_details`` OpenRouter streams.
    """

    def __init__(self, mapping: Mapping[str, str], *, json_answer: bool = False) -> None:
        """Start a stream restored with the mapping its request was masked with.

        With `json_answer` the content is JSON, and a value is escaped in it.
        """
        self._mapping = dict(mapping)
        self._json = json_answer
        self._texts: dict[tuple[int, str], StreamRestorer] = {}
        #: By the choice, the call's place in it, None for the one call of `function_call`, and
        #: the field its input is in: ``arguments``, or ``input`` of a custom tool.
        self._arguments: dict[tuple[int, int | None, str], StreamRestorer] = {}
        #: By the choice, the detail's place and its field, with what else the detail says.
        self._details: dict[tuple[int, int, str], tuple[dict[str, Any], StreamRestorer]] = {}
        self._template: dict[str, Any] | None = None

    def chunk(self, chunk: Any) -> Any:
        """Return one chunk with its text restored as far as the stream allows yet."""
        if not isinstance(chunk, dict):
            return chunk
        self._template = {key: value for key, value in chunk.items() if key != "choices"}
        for choice in chunk.get("choices") or []:
            if not isinstance(choice, dict):
                continue
            index = choice.get("index", 0)
            delta = choice.get("delta")
            if isinstance(delta, dict):
                self._delta(index, delta)
            if choice.get("finish_reason") is not None:
                choice["delta"] = self._finished(index, delta if isinstance(delta, dict) else {})
        return chunk

    def rest(self) -> dict[str, Any] | None:
        """Return a chunk with whatever the stream still holds back, or None when it holds nothing.

        For a stream that ended without saying a choice had finished.
        """
        indices = sorted(
            {key[0] for held in (self._texts, self._arguments, self._details) for key in held}
        )
        choices = []
        for index in indices:
            delta = self._finished(index, {})
            if delta:
                choices.append({"index": index, "delta": delta, "finish_reason": None})
        if not choices:
            return None
        return {**(self._template or {"object": "chat.completion.chunk"}), "choices": choices}

    def _delta(self, index: int, delta: dict[str, Any]) -> None:
        for field in ("content", "refusal", "reasoning_content", "reasoning"):
            if isinstance(delta.get(field), str):
                delta[field] = self._text(index, field).feed(delta[field])
        for place, detail in enumerate(delta.get("reasoning_details") or []):
            if isinstance(detail, dict):
                self._detail(index, detail.get("index", place), detail)
        for call in delta.get("tool_calls") or []:
            for kind, field in _CALL_INPUT.items():
                function = call.get(kind) if isinstance(call, dict) else None
                if isinstance(function, dict) and isinstance(function.get(field), str):
                    restorer = self._argument(index, call.get("index", 0), field)
                    function[field] = restorer.feed(function[field])
        function = delta.get("function_call")
        if isinstance(function, dict) and isinstance(function.get("arguments"), str):
            restorer = self._argument(index, None, "arguments")
            function["arguments"] = restorer.feed(function["arguments"])

    def _detail(self, index: int, place: int, detail: dict[str, Any]) -> None:
        """Restore the texts of one piece of an item of ``reasoning_details``."""
        for field in ("text", "summary"):
            if isinstance(detail.get(field), str):
                rest = {key: item for key, item in detail.items() if key not in ("text", "summary")}
                key = (index, place, field)
                _, restorer = self._details.get(key, (rest, StreamRestorer(self._mapping)))
                self._details[key] = (rest, restorer)
                detail[field] = restorer.feed(detail[field])

    def _finished(self, index: int, delta: dict[str, Any]) -> dict[str, Any]:
        """Add to `delta` whatever choice `index` still holds back, and forget the choice."""
        for text_key in [key for key in self._texts if key[0] == index]:
            held = self._texts.pop(text_key).flush()
            if held:
                delta[text_key[1]] = (delta.get(text_key[1]) or "") + held
        for detail_key in [key for key in self._details if key[0] == index]:
            rest, restorer = self._details.pop(detail_key)
            held = restorer.flush()
            if held:
                details = [*(delta.get("reasoning_details") or []), {**rest, detail_key[2]: held}]
                delta["reasoning_details"] = details
        for call_key in [key for key in self._arguments if key[0] == index]:
            held = self._arguments.pop(call_key).flush()
            if held and call_key[1] is None:
                function = delta.get("function_call") or {}
                arguments = (function.get("arguments") or "") + held
                delta["function_call"] = {**function, "arguments": arguments}
            elif held:
                kind = "custom" if call_key[2] == "input" else "function"
                call = {"index": call_key[1], kind: {call_key[2]: held}}
                delta["tool_calls"] = [*(delta.get("tool_calls") or []), call]
        return delta

    def _text(self, index: int, field: str) -> StreamRestorer:
        escape = _json_escaped if self._json and field == "content" else None
        return self._texts.setdefault((index, field), StreamRestorer(self._mapping, escape=escape))

    def _argument(self, index: int, call: int | None, field: str) -> StreamRestorer:
        """The restorer of a call's input: JSON, but for the free text a custom tool takes."""
        escape = _json_escaped if field == "arguments" else None
        restorer = StreamRestorer(self._mapping, escape=escape)
        return self._arguments.setdefault((index, call, field), restorer)


class ResponsesStream:
    """Restores the events of one streamed ``/responses`` answer.

    Text arrives in ``.delta`` events, each text of each output item in its own sequence, so each
    has its own restorer; the ``.done`` event that closes a sequence carries the whole text, and
    what the restorer still holds goes out first, as one more delta. Every other event, such as
    ``response.completed`` with the whole response, is restored as it is. The events the client
    gets are numbered anew, since a held-back delta adds one.
    """

    def __init__(self, mapping: Mapping[str, str], *, json_answer: bool = False) -> None:
        """Start a stream restored with the mapping its request was masked with.

        With `json_answer` the text of the answer is JSON, and a value is escaped in it.
        """
        self._mapping = dict(mapping)
        self._json = json_answer
        self._texts: dict[tuple[Any, ...], tuple[dict[str, Any], StreamRestorer]] = {}
        self._sequence = 0

    def events(self, event: Any) -> list[Any]:
        """Return the events to send for one event of the provider, restored and numbered."""
        if not isinstance(event, dict):
            return [event]
        kind = str(event.get("type", ""))
        out: list[dict[str, Any]] = []
        if kind.endswith(".delta") and isinstance(event.get("delta"), str):
            restorer = self._restorer(event)
            out.append({**event, "delta": restorer.feed(event["delta"])})
        else:
            if kind.endswith(".done"):
                held = self._held(event)
                if held is not None:
                    out.append(held)
            out.append(_restored(event, self._mapping))
        return [self._numbered(item) for item in out]

    def rest(self) -> list[dict[str, Any]]:
        """Return a delta for every text the stream still holds back, for a stream cut short."""
        out = []
        for template, restorer in self._texts.values():
            held = restorer.flush()
            if held:
                out.append(self._numbered({**template, "delta": held}))
        self._texts.clear()
        return out

    def _restorer(self, event: dict[str, Any]) -> StreamRestorer:
        key = _sequence_key(event, ".delta")
        if key not in self._texts:
            in_json = "arguments" in key[0] or (self._json and key[0].endswith("output_text"))
            escape = _json_escaped if in_json else None
            template = {name: value for name, value in event.items() if name != "delta"}
            self._texts[key] = (template, StreamRestorer(self._mapping, escape=escape))
        return self._texts[key][1]

    def _held(self, event: dict[str, Any]) -> dict[str, Any] | None:
        """One more delta with what the sequence `event` closes still holds, or None."""
        found = self._texts.pop(_sequence_key(event, ".done"), None)
        if found is None:
            return None
        template, restorer = found
        held = restorer.flush()
        return {**template, "delta": held} if held else None

    def _numbered(self, event: dict[str, Any]) -> dict[str, Any]:
        if "sequence_number" in event:
            event = {**event, "sequence_number": self._sequence}
            self._sequence += 1
        return event


def _sequence_key(event: Mapping[str, Any], suffix: str) -> tuple[Any, ...]:
    """What tells one text's sequence of deltas from another: its kind and where it stands."""
    kind = str(event.get("type", ""))[: -len(suffix)]
    return (
        kind,
        event.get("item_id"),
        event.get("output_index"),
        event.get("content_index"),
        event.get("summary_index"),
    )


#: The kinds of items the gateway reads.
_ITEMS = frozenset({
    None, "message", "function_call", "custom_tool_call", "function_call_output",
    "custom_tool_call_output", "reasoning",
})  # fmt: skip


def _item(turn: MaskedTurn, item: Any, unsupported: _Unsupported) -> dict[str, Any] | None:
    """One item of a Responses API input, masked, or None when it is left out."""
    if not isinstance(item, Mapping):
        raise TypeError(f"an input item is a dictionary, not {type(item).__name__}")
    kind = item.get("type")
    if kind in _SEALED_ITEMS:
        return dict(item)
    if kind not in _ITEMS:
        return _unsupported(turn, item, f"a {kind!r} item", unsupported)
    out = dict(item)
    for field in _KIND_DATA[kind] & item.keys():
        value = item[field]
        if isinstance(value, list) and field in ("content", "output", "summary"):
            # What a tool returned may be JSON, in parts as well as in one text.
            read = partial(_json_masked, turn) if field == "output" else turn.mask
            parts = (_part(turn, part, unsupported, read) for part in value)
            out[field] = [part for part in parts if part is not None]
        elif field == "content" and isinstance(value, Mapping):
            out[field] = _part(turn, value, unsupported)
            if out[field] is None:
                out[field] = ""
        elif isinstance(value, str) and field in ("arguments", "input", "output"):
            out[field] = _json_masked(turn, value)
        else:
            out[field] = turn.mask_data(value)
    return out


#: What cites sources by a position in a text, which masking moves, and may quote personal data.
_CITED = frozenset({"annotations", "citations"})


def _part(
    turn: MaskedTurn,
    part: Any,
    unsupported: _Unsupported,
    read: Callable[[str], str] | None = None,
) -> dict[str, Any] | None:
    """One content part, masked, its text by `read` if given, or None when it is left out.

    The annotations of an output text are left out: they point into the text by position, and
    what they quote may be personal data.
    """
    if not isinstance(part, Mapping):
        raise TypeError(f"a content part is a dictionary, not {type(part).__name__}")
    kind = part.get("type")
    if kind in _TEXT_PARTS:
        out = {key: value for key, value in part.items() if key not in _CITED}
        out["text"] = (read or turn.mask)(part.get("text") or "")
        return out
    if kind == "refusal":
        return {**part, "refusal": turn.mask(part.get("refusal") or "")}
    return _unsupported(turn, part, f"a {kind!r} part", unsupported)


def _unsupported(
    turn: MaskedTurn, value: Mapping[str, Any], what: str, unsupported: _Unsupported
) -> dict[str, Any] | None:
    """Content that cannot be masked: refused, left out (None), or passed, its texts masked."""
    if unsupported == "refuse":
        raise MaskingUnavailableError(
            f"{what} cannot be masked; pass unknown_blocks='drop' to leave such blocks out"
        )
    return turn.mask_around_files(value) if unsupported == "pass" else None


def _left_to_send(messages: list[Any], masked: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The masked messages but for those left with nothing; refused when no other is there."""
    kept = without_emptied(messages, masked)
    if not kept:
        raise GatewayRequestError("nothing is left to send without the content left out")
    return kept


def _json_masked(turn: MaskedTurn, text: str) -> str:
    """Mask a text that may be a JSON object or array, keeping the JSON valid."""
    parsed = json_container(text)
    return turn.mask(text) if parsed is None else json_written(turn.mask_data(parsed))


def _masked_others(
    turn: MaskedTurn, body: Mapping[str, Any], messages: list[Any], known: Collection[str]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The fields of a request, and of each of its messages, that nothing else masks, masked.

    They are masked before the messages, so that a person a document names is known when the
    question about them is masked, and again after, with what the messages added. The detectors
    remember what they found in a text, so the second time costs little.
    """
    others = {
        key: value for key, value in body.items() if key not in known and key not in _SETTINGS
    }
    beside = [
        {key: value for key, value in message.items() if key not in _MESSAGE_FIELDS}
        if isinstance(message, Mapping)
        else {}
        for message in messages
    ]
    masked = {
        key: _masked_stops(turn, value) if key in _STOPS else turn.mask_data({key: value})[key]
        for key, value in others.items()
    }
    return masked, turn.mask_data(beside)


def _beside(mask: Callable[[Any], Any], value: Mapping[str, Any], known: Collection[str]) -> Any:
    """A mapping with every field outside `known` masked as data, read under its key."""
    others = mask({key: item for key, item in value.items() if key not in known})
    return {key: others.get(key, item) for key, item in value.items()}


def _with_masked_pieces(turn: MaskedTurn, pieces: Any, *, messages: bool = False) -> Any:
    """Messages, blocks, items or calls with the fields nothing else masks masked in each.

    Their known fields are the business of :meth:`MaskedTurn.mask_messages` and :func:`_item` and
    stay as they are here, so this runs before them, for what it finds, and after them, for what
    they found. The own fields of chat `messages` are masked by :func:`_masked_others`.
    """
    if not isinstance(pieces, list):
        return pieces
    return [_with_masked_piece(turn, piece, message=messages) for piece in pieces]


def _with_masked_piece(turn: MaskedTurn, piece: Any, *, message: bool) -> Any:
    if not isinstance(piece, Mapping):
        return piece
    out = dict(piece)
    if message:
        known: Collection[str] = piece.keys()
    elif piece.get("type") in _PIECES:
        known = _PIECE_FIELDS - _PIECE_DATA | _KIND_DATA.get(piece.get("type"), frozenset())
    else:
        return out
    out = _beside(turn.mask_data, out, known)
    for field in ("content", "output", "summary", "tool_calls"):
        if isinstance(out.get(field), list):
            out[field] = _with_masked_pieces(turn, out[field])
    for field in ("function", "function_call"):
        if isinstance(out.get(field), Mapping):
            out[field] = _beside(turn.mask_data, out[field], _CALL_FIELDS)
    return out


def _masked_stops(turn: MaskedTurn, stops: Any) -> Any:
    """The texts that end an answer, masked but for the names of a chat's roles."""
    if isinstance(stops, list):
        return [_masked_stops(turn, stop) for stop in stops]
    if isinstance(stops, str) and _ROLE_MARK.fullmatch(stops):
        return stops
    return turn.mask_data(stops)


def _messages_definitions(body: Mapping[str, Any], text: _Text) -> dict[str, Any]:
    """The tools and answer format of an Anthropic request, their prose through `text`."""
    out: dict[str, Any] = {}
    if isinstance(body.get("tools"), list):
        out["tools"] = [_tool(tool, text) for tool in body["tools"]]
    if isinstance(body.get("output_format"), Mapping):
        out["output_format"] = _answer_format(body["output_format"], text)
    if isinstance(body.get("output_config"), Mapping):
        out["output_config"] = _answer_format(body["output_config"], text, _OUTPUT_SETTINGS)
    out.update(_context_edits(body, text))
    return out


def _context_edits(body: Mapping[str, Any], text: _Text) -> dict[str, Any]:
    """How the provider is to shorten a long conversation, with the instructions for it masked."""
    edits = body.get("context_management")
    if edits is None:
        return {}
    return {"context_management": _answer_format(edits, text, {"exclude_tools"})}


def _chat_definitions(body: Mapping[str, Any], text: _Text) -> dict[str, Any]:
    """The tools, legacy functions and answer format of a chat request, prose through `text`."""
    out: dict[str, Any] = {}
    if isinstance(body.get("tools"), list):
        out["tools"] = [_tool(tool, text) for tool in body["tools"]]
    if isinstance(body.get("functions"), list):
        out["functions"] = [_definition(function, text) for function in body["functions"]]
    if body.get("response_format") is not None:
        out["response_format"] = _answer_format(body["response_format"], text)
    for field in ("guided_json", "format"):  # the answer's schema as vLLM and Ollama take it
        if isinstance(body.get(field), Mapping):
            out[field] = _schema(body[field], text)
    out.update(_context_edits(body, text))
    return out


def _responses_definitions(body: Mapping[str, Any], text: _Text) -> dict[str, Any]:
    """The tools and answer format of a Responses API request, their prose through `text`."""
    out: dict[str, Any] = {}
    if isinstance(body.get("tools"), list):
        out["tools"] = [_tool(tool, text) for tool in body["tools"]]
    if isinstance(body.get("text"), Mapping):
        out["text"] = _answer_format(body["text"], text, _TEXT_SETTINGS)
    out.update(_context_edits(body, text))
    return out


def _known_values(turn: MaskedTurn) -> _Text:
    """Replace in a text every value the turn has found so far, without detecting anew.

    The tools are masked before the messages, so a value found in a tool is known when the
    messages are masked; this pass then masks in the tools a value found later, in the messages or
    in another tool. It follows the rules :func:`leaked_tokens` checks by.
    """
    mapping = turn.mapping
    return lambda text: mask_known_values(text, mapping)


def _tool(tool: Any, text: _Text) -> Any:
    """A tool of either API: chat nests it in ``function`` or ``custom``, the others do not."""
    if isinstance(tool, Mapping):
        for kind in ("function", "custom"):
            if isinstance(tool.get(kind), Mapping):
                rest = {key: value for key, value in tool.items() if key != kind}
                return {**_definition(rest, text), kind: _definition(tool[kind], text)}
    return _definition(tool, text)


def _definition(definition: Any, text: _Text) -> Any:
    """A function, a custom tool or an answer format: its schema's prose and its other texts.

    Its settings, such as the name and the address of its server, stay; anything else, such as
    the description, the ``input_examples`` or a search's ``user_location``, is data.
    """
    if not isinstance(definition, Mapping):
        return masked_strings(definition, text)
    out: dict[str, Any] = {}
    for field, value in definition.items():
        if field in ("parameters", "schema", "input_schema"):
            out[field] = _schema(value, text)
        elif field in _TOOL_SETTINGS:
            out[field] = value
        else:
            out[field] = masked_strings(value, text)
    return out


def _answer_format(value: Any, text: _Text, settings: Collection[str] = ()) -> Any:
    """What says how the answer is written, in any shape a server takes it: its texts masked.

    A schema at any depth keeps its shape, as :func:`_schema` leaves it, and a name, a type and
    the other settings stay; every other text may hold data, such as the ``begin`` of a
    ``structural_tag`` or the instructions a conversation is to be summed up by.
    """
    if isinstance(value, list):
        return [_answer_format(item, text, settings) for item in value]
    if not isinstance(value, Mapping):
        return masked_strings(value, text)
    out: dict[str, Any] = {}
    for field, item in value.items():
        if field in ("schema", "parameters", "input_schema"):
            out[field] = _schema(item, text)
        elif field in settings or (field in _TOOL_SETTINGS and not isinstance(item, Mapping)):
            out[field] = item
        elif field == "grammar" and isinstance(item, str):
            out[field] = item  # GBNF, as llama.cpp reads it: a token in it is no rule
        else:
            out[field] = _answer_format(item, text, settings)
    return out


def _schema(schema: Any, text: _Text) -> Any:
    """A JSON schema with its prose and example values through `text` and its shape untouched.

    Descriptions and titles are prose; ``enum``, ``const``, ``default`` and ``examples`` hold
    values of the data, and a model that answers with a token there gets it restored in the
    arguments. Types, formats, patterns, required fields and the names of properties are the shape
    the provider checks an answer against, and stay.
    """
    if isinstance(schema, list):
        return [_schema(item, text) for item in schema]
    if not isinstance(schema, Mapping):
        return schema
    out: dict[str, Any] = {}
    for key, value in schema.items():
        if key in _SCHEMA_PROSE and isinstance(value, str):
            out[key] = text(value)
        elif key in _SCHEMA_VALUES:
            out[key] = _strings(value, text)
        elif key in _SCHEMA_MAPS and isinstance(value, Mapping):
            out[key] = {name: _schema(item, text) for name, item in value.items()}
        else:
            out[key] = _schema(value, text)
    return out


def _strings(value: Any, text: _Text) -> Any:
    """Every string of a JSON-like value through `text`; keys and numbers stay."""
    if isinstance(value, str):
        return text(value)
    if isinstance(value, Mapping):
        return {key: _strings(item, text) for key, item in value.items()}
    if isinstance(value, list):
        return [_strings(item, text) for item in value]
    return value


def _without_participant(message: dict[str, Any]) -> dict[str, Any]:
    """A chat message without its participant's name, and without the citations of an answer."""
    left_out = {"annotations"}
    if message.get("role") in _PARTICIPANT_ROLES:
        left_out.add("name")
    return {key: value for key, value in message.items() if key not in left_out}


def _with_instructions(messages: list[dict[str, Any]], instructions: str) -> list[dict[str, Any]]:
    """Add the note about tokens to the first system message, or before the first message.

    Some chat templates allow one system message only and only first, so the note joins the one
    the client wrote rather than adding a second.
    """
    first = messages[0]
    if first.get("role") in ("system", "developer"):
        content = first.get("content")
        if isinstance(content, str):
            return [{**first, "content": f"{content}\n\n{instructions}"}, *messages[1:]]
        if isinstance(content, list):
            note = {"type": "text", "text": instructions}
            return [{**first, "content": [*content, note]}, *messages[1:]]
    return [{"role": "system", "content": instructions}, *messages]


def _restored(value: Any, mapping: Mapping[str, str], *, arguments: bool = False) -> Any:
    if isinstance(value, str):
        if arguments:
            return restored(value, mapping, escape=_json_escaped)
        return restored_in(
            value,
            lambda part: restored(part, mapping),
            lambda part: restored(part, mapping, escape=as_read),
        )
    if isinstance(value, dict):
        return {
            key: _restored(item, mapping, arguments=arguments or key == "arguments")
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_restored(item, mapping, arguments=arguments) for item in value]
    return value


def _json_escaped(value: str) -> str:
    r"""The value as it is written inside a JSON string: quotes, backslashes and controls escaped.

    One masked out of a JSON text is held as that text wrote it, and is read first: escaped again,
    a tool got ``\\u0141ukasz`` for a name.
    """
    return json.dumps(as_read(value), ensure_ascii=False)[1:-1]
