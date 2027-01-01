"""Conversations with an AI that sees labels in place of personal data.

A conversation has one register of labels from its first message to its last, so a label never
changes its value. What a person wrote and what the AI wrote are both kept masked, as they were
sent and as they came, and the real text is put together only to be shown. With every message the
whole conversation goes out again, masked, and what became known or was hidden since is covered in
the older messages too. Right before it is sent, :func:`polanon_desktop.evidence.leaks` looks once
more for every value that has to stay hidden, and nothing is sent when it finds one.

Attached files are read when they are added and deleted at once. Until the message is sent their
text is held in memory, and masked from the start whenever the words or the labels change: nothing
is ever put back into a text that was masked. After that only their masked text and their names
stay. Their names are not sent at all, for a surname alone in one is seen by no rule: the AI gets
"plik 1.txt".
"""

from __future__ import annotations

import logging
import re
import secrets
import shutil
import threading
import time
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from polanon import (
    CASED_TOKEN_PATTERN,
    Allowlist,
    Anonymizer,
    MaskingUnavailableError,
    StreamRestorer,
    leaked_tokens,
    token_instructions,
)
from polanon.docs import MASKABLE_SUFFIXES, UnsupportedFileError, mask_file, masked_name
from polanon.policy import LABEL_TO_ENTITY

from polanon_desktop import evidence
from polanon_desktop import provider as ai
from polanon_desktop.masker import (
    TOKEN_NAME,
    TOO_MANY,
    Masker,
    Register,
    folded,
    restored_segments,
    tokens_for,
    tokens_in,
    usable,
)
from polanon_desktop.session import (
    MAX_TERMS,
    MAX_TEXT_CHARS,
    Engine,
    bare_name,
    cleaned,
    has_too_much_text,
)
from polanon_desktop.storage import READY, History, Settings

logger = logging.getLogger(__name__)

MAX_ATTACHED = 10
MAX_TITLE_CHARS = 120
#: Times a message and its files are gone through when one gives away what another holds.
_SETTLING_PASSES = 4
_TYPED_TOKEN = re.compile(CASED_TOKEN_PATTERN)
_FILE_MARKS = {
    "pl": ("[Załączony plik: {}]", "[Koniec pliku]"),
    "en": ("[Attached file: {}]", "[End of file]"),
}
#: What the AI is told a file is called.
_FILE_NAME = {"pl": "plik {}{}", "en": "file {}{}"}
#: Reads the text out of a file as masking reads it, and finds nothing in it.
_READER = Anonymizer([])


class ChatError(Exception):
    """A request about a conversation that is refused, with its status and one word."""

    def __init__(self, status: int, word: str, said: str = "") -> None:
        """Say why."""
        super().__init__(word)
        self.status = status
        self.word = word
        self.said = said


@dataclass
class Attached:
    """A file added to the message that is being written."""

    id: str
    name: str
    #: What the AI is told it is called.
    label: str = ""
    text: evidence.Text = field(default_factory=lambda: evidence.Text(""))
    error: str = ""

    def view(self) -> dict[str, Any]:
        """What the page shows of it."""
        return {
            "id": self.id,
            "name": self.name,
            "label": self.label,
            "count": len(tokens_in(self.text.masked)),
            "chars": len(self.text.masked),
            "error": self.error,
        }


@dataclass
class Message:
    """One message, by the person or by the AI."""

    id: int
    role: str
    at: float
    #: What went to the AI the first time, or what came from it, with labels.
    sent: str
    #: What goes in its place since something in it was hidden later; "" while nothing was.
    again: str = ""
    #: What the person wrote, as they wrote it. An answer has none.
    text: str = ""
    files: list[dict[str, Any]] = field(default_factory=list)
    #: How an answer ended: "stop", "length", "refused", "stopped" by the person, or "cut".
    end: str = ""
    model: str = ""
    #: The address it was sent to, or came from.
    to: str = ""


@dataclass
class _Prepared:
    """A message as it would be sent. What the person looked at is what goes."""

    id: str
    text: str
    sent: str
    files: list[dict[str, Any]]
    count: int
    found: evidence.Found
    #: Who it is for, as the person was shown: the provider, its address and the model.
    to: tuple[str, str, str]


class Conversation:
    """One conversation. Its methods may be called from any thread."""

    def __init__(self, engine: Engine, language: str, saved: dict[str, Any] | None = None) -> None:
        """Start an empty one, or go on with one :meth:`state` wrote down."""
        given = saved or {}
        self.lock = threading.RLock()
        self._language = language
        self.title = str(given.get("title", ""))
        self.created = float(given.get("created", time.time()))
        self.updated = float(given.get("updated", self.created))
        self.choice: dict[str, str] = dict(given.get("choice", {}))
        #: Whether the person was shown what goes out, as they are once in every conversation.
        self.reviewed = bool(given.get("reviewed", False))
        self.messages = [Message(**message) for message in given.get("messages", [])]
        register = Register.from_saved(given["register"]) if saved else None
        self.masker = Masker(engine, given.get("hidden", ()), given.get("kept", ()), register)
        #: What PolAnon found by itself in all that was sent, and the words taken off the list.
        self.found: evidence.Found = dict(given.get("found", {}))
        if saved and "found" not in given:
            # Written before that was kept: nobody can say what may rest, so nothing does.
            self.masker.register.retire_none()
        self.uncovered: set[str] = set(given.get("uncovered", ()))
        self.attached: list[Attached] = []
        self.prepared: _Prepared | None = None
        self.call: ai.Call | None = None
        self.deleted = False
        self._pin()

    def head(self) -> dict[str, Any]:
        """What the list of conversations shows."""
        return {"title": self.title, "created": self.created, "updated": self.updated}

    def state(self) -> dict[str, Any]:
        """All of it that is kept: no file and nothing of a message that was not sent."""
        return {
            **self.head(),
            "choice": self.choice,
            "reviewed": self.reviewed,
            "messages": [asdict(message) for message in self.messages],
            "register": self.masker.register.saved(),
            "hidden": self.masker.hidden,
            "kept": self.masker.kept,
            "found": self.found,
            "uncovered": sorted(self.uncovered),
        }

    # ---------- Shown ----------

    def segments(self, text: str) -> list[list[str | None]]:
        """A text with labels as the person reads it: [text, label or None] pieces."""
        return restored_segments(text, self.masker.register.values)

    def real(self, text: str) -> str:
        """A text with labels, with the real data in it."""
        return Anonymizer.restore(text, self.masker.register.values)

    def show(self, message: Message) -> dict[str, Any]:
        """A message for the page."""
        shown = {
            "id": message.id,
            "role": message.role,
            "at": message.at,
            "count": len(tokens_in(message.sent)),
            "files": message.files,
            "end": message.end,
            "model": message.model,
            "to": message.to,
        }
        if message.role == "user":
            return {**shown, "text": message.text}
        return {**shown, "segments": self.segments(message.sent)}

    def table(self) -> list[dict[str, str]]:
        """The labels that were sent, or are about to be, with their values."""
        texts = [message.again or message.sent for message in self.messages]
        texts += [file.text.masked for file in self.attached]
        if self.prepared is not None:
            texts.append(self.prepared.sent)
        used = {token for text in texts for token in tokens_in(text)}
        return [
            {"token": token, "value": value}
            for token, value in self.masker.register.values.items()
            if token in used and value != token
        ]

    def still(self) -> list[str]:
        """The words the person uncovered that stay hidden, for they surely name a person here."""
        found = self._all_found()
        return [w for w in self.masker.kept if any(Allowlist([w]).allows(v) for v in found)]

    # ---------- Files ----------

    def attach(self, name: str, upload: Path, *, ocr: bool) -> None:
        """Read the file written at `upload`, mask its text, and delete it.

        Raises:
            ChatError: when the message has as many files as it may.
        """
        folder = upload.with_name(f"{upload.name}-chat")
        try:
            with self.lock:
                self._check_idle()
                if len(self.attached) >= MAX_ATTACHED:
                    raise ChatError(409, "too_many")
                shown = bare_name(name)
                file = Attached(secrets.token_urlsafe(8), shown)
                suffix = Path(shown).suffix.lower()
                if suffix not in MASKABLE_SUFFIXES:
                    file.error = "unsupported"
                else:
                    folder.mkdir()
                    source = upload.replace(folder / f"source{suffix}")
                    self._read_file(file, source, folder / masked_name(f"masked{suffix}"), ocr)
                self.attached.append(file)
                self._name_files()
                self.prepared = None
        finally:
            upload.unlink(missing_ok=True)
            shutil.rmtree(folder, ignore_errors=True)

    def _read_file(self, file: Attached, source: Path, target: Path, ocr: bool) -> None:
        try:
            if has_too_much_text(source, ocr=ocr):
                file.error = "too_much_text"
                return
            held = mask_file(source, target, _READER).original
            file.text = evidence.Text(_without_labels(held))
            self._mask(file.text)
            self._pin()
        except UnsupportedFileError as exc:
            file.error = exc.reason
        except Exception as exc:
            # A parser's message can hold a piece of the document, so only its type is logged.
            logger.warning("a file could not be masked (%s)", type(exc).__name__)
            file.error = "failed"

    def _good_files(self) -> list[Attached]:
        return [file for file in self.attached if not file.error]

    def _name_files(self) -> None:
        """Number the files through the whole conversation: a real name may be a person's."""
        before = sum(len(message.files) for message in self.messages)
        for number, file in enumerate(self._good_files(), before + 1):
            suffix = Path(file.name).suffix.lower()
            file.label = _FILE_NAME[self._language].format(number, suffix)

    def detach(self, file_id: str) -> None:
        """Leave a file out of the message. Its labels stay as they are."""
        with self.lock:
            self.attached = [file for file in self.attached if file.id != file_id]
            self._name_files()
            self.prepared = None
            self._pin()

    # ---------- Masking ----------

    def _check_idle(self) -> None:
        if self.deleted:
            raise ChatError(404, "no_chat")
        if self.call is not None:
            raise ChatError(409, "busy")

    def _all_found(self) -> evidence.Found:
        """What PolAnon found by itself in all that was sent or is about to be."""
        found = dict(self.found)
        for file in self._good_files():
            found |= file.text.found
        if self.prepared is not None:
            found |= self.prepared.found
        return found

    def _pin(self, *more: evidence.Text) -> None:
        """Keep the labels in use whose values PolAnon found, whatever the person uncovered."""
        found = self._all_found()
        for text in more:
            found |= text.found
        register = self.masker.register
        register.pin(
            token
            for token, value in register.may_rest(self.masker.allowed).items()
            if evidence.names(found, value)
        )

    def _mask(self, text: evidence.Text) -> None:
        """Mask a text from the start, with the words and the labels as they are now."""
        text.masked = self.masker.mask(text.original)
        text.found = evidence.found_in(self.masker, text.original, text.masked)
        text.seen = (self.masker.words, self.masker.register.version)

    def _is_stale(self, text: evidence.Text) -> bool:
        """Whether the words changed since a text was masked, or a value in it became known."""
        now = (self.masker.words, self.masker.register.version)
        if text.seen == now:
            return False
        if text.seen[0] != now[0] or self.masker.cover(text.masked) != text.masked:
            return True
        text.seen = now
        return False

    def _settle(self, texts: list[evidence.Text]) -> None:
        """Mask the texts until none of them holds what another one gave away."""
        for _ in range(_SETTLING_PASSES):
            stale = [text for text in texts if self._is_stale(text)]
            for text in stale:
                self._mask(text)
            self._pin(*texts)
            if not stale:
                return

    def prepare(self, text: str, to: ai.Connection, model: str) -> _Prepared:
        """Mask a message and its files, as they would be sent to that model.

        Raises:
            ChatError: for a message that is empty or too long, while an answer is being written,
                and when masking did not work: then nothing may be sent.
        """
        # Half of an emoji is no text the engine can read.
        text = text.encode("utf-8", "replace").decode()
        with self.lock:
            self._check_idle()
            if len(text) > MAX_TEXT_CHARS:
                raise ChatError(413, "text_too_long")
            good = self._good_files()
            if not text.strip() and not good:
                raise ChatError(400, "empty")
            # A label the person typed is their text, not the person behind that label.
            typed = evidence.Text(_without_labels(text))
            self.prepared = None
            try:
                sent = self._put_together(typed, good)
            except ChatError:
                raise
            except Exception as exc:
                logger.warning("a message could not be masked (%s)", type(exc).__name__)
                raise ChatError(500, "masking") from None
            self.prepared = _Prepared(
                id=secrets.token_urlsafe(12),
                text=text,
                sent=sent,
                files=[file.view() for file in good],
                count=len(tokens_in(sent)),
                found=typed.found,
                to=_destination(to, model),
            )
            self._pin()
            return self.prepared

    def _put_together(self, typed: evidence.Text, files: list[Attached]) -> str:
        """The message with its files in it, each without the values the others gave away."""
        texts = [typed, *(file.text for file in files)]
        opening, closing = _FILE_MARKS[self._language]
        whole = ""
        for _ in range(_SETTLING_PASSES):
            self._settle(texts)
            parts = [typed.masked] if typed.masked.strip() else []
            for file in files:
                parts.append(f"{opening.format(file.label)}\n{file.text.masked}\n{closing}")
            before, whole = whole, self.masker.cover("\n\n".join(parts))
            if whole == before and not self._give_labels(whole, texts):
                break
        return whole

    def _give_labels(self, whole: str, texts: list[evidence.Text]) -> bool:
        """Give a label to each value PolAnon found that has none and would go out as it is.

        It has one under another form, as a rule. Here the last check would only refuse to send.
        """
        found = self._all_found()
        for text in texts:
            found |= text.found
        wanted = evidence.as_mapping(found)
        sent = [self.masker.cover(message.sent) for message in self.messages]
        bare = leaked_tokens([*sent, whole], wanted)
        known = {folded(value) for value in self.masker.active().values()}
        new = [wanted[token] for token in bare if folded(wanted[token]) not in known]
        for value in new:
            self.masker.register.add(found[value], value)
        return bool(new)

    def _outgoing(
        self, messages: list[Message], found: evidence.Found | None = None
    ) -> list[dict[str, str]]:
        """The messages as the AI gets them now, checked once more.

        Raises:
            ChatError: when a value that should be masked is in them. Nothing may be sent then.
        """
        every = {**self._all_found(), **(found or {})}
        try:
            # Twice: covering a later message can give a label to a value an earlier one holds.
            texts = [self.masker.cover(message.sent) for message in messages]
            texts = [self.masker.cover(text) for text in texts]
            known = evidence.still_known(self.masker, every, self.uncovered)
            leaked = evidence.leaks(texts, known, every)
        except MaskingUnavailableError:
            leaked = ["?"]
        if leaked:
            logger.error("refused to send: values of %s are still in the message", leaked)
            raise ChatError(500, "leak")
        turns: list[dict[str, str]] = []
        for message, text in zip(messages, texts, strict=True):
            message.again = text if text != message.sent else ""
            if not text.strip():
                continue
            # A message that got no answer is followed by another: some models refuse two in a row.
            if turns and turns[-1]["role"] == message.role:
                turns[-1]["content"] += f"\n\n{text}"
            else:
                turns.append({"role": message.role, "content": text})
        return turns

    # ---------- The person's own words ----------

    def set_words(self, hidden: Iterable[object], kept: Iterable[object]) -> dict[str, Any]:
        """Replace the words to hide and those to leave, from the next message on.

        `refused` says why a word stays hidden; :meth:`Masker.refusal` has the reasons.
        """
        with self.lock:
            masker = self.masker
            wanted = [word for word in cleaned(hidden) if usable(word)]
            gone = [word for word in masker.hidden if word not in wanted[:MAX_TERMS]]
            masker.retire_words(gone)
            masker.set_words(wanted[:MAX_TERMS], masker.kept)
            self.uncovered |= {folded(word) for word in gone}
            self.uncovered -= {folded(word) for word in masker.hidden}
            asked = cleaned(kept)
            left = [w for w in masker.kept if w in asked and not masker.is_hidden_by_hand(w)]
            before = list(left)
            refused = []
            for word in asked:
                if word in left:
                    continue
                why = TOO_MANY if len(left) >= MAX_TERMS else self._refusal(word, left)
                if why:
                    refused.append({"word": word, "reason": why})
                else:
                    left.append(word)
            self.prepared = None
            if left != masker.kept:
                masker.set_words(masker.hidden, left)
            new = [word for word in left if word not in before]
            if new:
                # No text so far is sure that they name a person: that was asked just now.
                self.found = evidence.without(self.found, new)
                for file in self.attached:
                    file.text.found = evidence.without(file.text.found, new)
            self._pin()
            self._settle([file.text for file in self._good_files()])
            return {"refused": refused, "dropped": wanted[MAX_TERMS:]}

    def _refusal(self, word: str, kept: list[str]) -> str:
        """Why `word` stays hidden. Only the texts it is in are read again: all would take long."""
        tokens = tokens_for(Allowlist([word]), self.masker.register.values)
        texts = [message.sent for message in self.messages if message.role == "user"]
        if self.prepared is not None:
            texts.append(self.prepared.sent)
        real = [(text, self.real(text)) for text in dict.fromkeys(texts)]
        real += [(file.text.masked, file.text.original) for file in self._good_files()]
        holding = [
            whole
            for text, whole in real
            if tokens & tokens_in(text) or word.casefold() in whole.casefold()
        ]
        return self.masker.refusal(word, kept, holding)


class Chats:
    """Every conversation of this computer, and the one place they are sent from."""

    def __init__(self, settings: Settings, history: History, language: str) -> None:
        """Know what was kept; nothing is read but the titles."""
        self._settings = settings
        self.history = history
        self.language = language
        self._lock = threading.RLock()
        self._open: dict[str, Conversation] = {}
        self._heads = history.heads()

    # ---------- The list ----------

    def listed(self, wanted: str = "") -> list[dict[str, Any]]:
        """The conversations, the last one first: all, or those that hold `wanted`."""
        with self._lock:
            heads = {**self._heads}
            for name, chat in self._open.items():
                if chat.messages:
                    heads[name] = chat.head()
            kept = set(self._heads)
        wanted = " ".join(wanted.split()).casefold()
        found = [
            {"id": name, **head, "kept": name in kept}
            for name, head in heads.items()
            if not wanted or wanted in head["title"].casefold() or self._holds(name, wanted)
        ]
        return sorted(found, key=lambda entry: -float(entry["updated"]))

    def _holds(self, name: str, wanted: str) -> bool:
        chat = self._open.get(name)
        if chat is not None:
            with chat.lock:
                messages = [(m.text or chat.real(m.sent)) for m in chat.messages]
        else:
            body = self.history.body(name)
            if body is None:
                return False
            values = body["register"]["values"]
            messages = [
                m["text"] or Anonymizer.restore(m["sent"], values) for m in body["messages"]
            ]
        return any(wanted in " ".join(text.split()).casefold() for text in messages)

    def new(self, engine: Engine) -> str:
        """Start a conversation. Until a message is sent it is on no list and not on the disk."""
        with self._lock:
            for name in [n for n, chat in self._open.items() if not chat.messages]:
                del self._open[name]
            name = secrets.token_urlsafe(12)
            self._open[name] = Conversation(engine, self.language)
            return name

    def get(self, name: str, engine: Engine) -> Conversation:
        """An open conversation, or one out of the history.

        Raises:
            ChatError: when there is none of that name, or it cannot be read.
        """
        with self._lock:
            chat = self._open.get(name)
            if chat is not None:
                return chat
            if name not in self._heads:
                raise ChatError(404, "no_chat")
            body = self.history.body(name)
            if body is None:
                raise ChatError(500, "unreadable")
            try:
                chat = Conversation(engine, self.language, body)
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                logger.warning("a conversation is not as it was written (%s)", type(exc).__name__)
                raise ChatError(500, "unreadable") from None
            self._open[name] = chat
            return chat

    def rename(self, name: str, title: str, engine: Engine) -> None:
        """Give a conversation another title."""
        chat = self.get(name, engine)
        title = _title(title)
        if title:
            with chat.lock:
                chat.title = title
                self.keep(name, chat)

    def delete(self, name: str) -> None:
        """Delete a conversation here and on the disk.

        Raises:
            ChatError: when the disk refused; it stays on the list.
        """
        with self._lock:
            if name in self._heads and not self.history.delete(name):
                raise ChatError(500, "not_deleted")
            chat = self._open.get(name)
            if chat is not None:
                chat.deleted = True
                if chat.call is not None:
                    chat.call.cancel()
            self._heads.pop(name, None)
            self._open.pop(name, None)

    def clear(self) -> None:
        """Delete every conversation, and the key the history was encrypted with.

        Raises:
            ChatError: when the disk or the credential store refused. Every chat stays then.
        """
        with self._lock:
            if not self.history.clear():
                raise ChatError(500, "not_deleted")
            self.stop_all(deleted=True)
            self._open.clear()
            self._heads.clear()

    def stop_all(self, *, deleted: bool = False) -> None:
        """Break off every answer that is being written."""
        with self._lock:
            for chat in self._open.values():
                chat.deleted = chat.deleted or deleted
                if chat.call is not None:
                    chat.call.cancel()

    def writing(self) -> bool:
        """Whether an answer is being written."""
        with self._lock:
            return any(chat.call is not None for chat in self._open.values())

    def keeps(self) -> bool:
        """Whether conversations are written to the disk."""
        return self._settings.get("history", True) and self.history.state == READY

    def keep(self, name: str, chat: Conversation) -> None:
        """Write a conversation to the disk, unless the person wants none there."""
        with self._lock:
            if chat.deleted or not chat.messages or not self.keeps():
                return
            if self.history.save(name, chat.head(), chat.state()):
                self._heads[name] = chat.head()

    # ---------- Sending ----------

    def send(
        self, name: str, chat: Conversation, prepared: str, to: ai.Connection, model: str, most: int
    ) -> Iterator[dict[str, Any]]:
        """Send the message the person looked at, and yield the answer as it is written.

        Raises:
            ChatError: before anything was sent, when it may not be.
        """
        with chat.lock:
            chat._check_idle()
            ready = chat.prepared
            if ready is None or not secrets.compare_digest(
                ready.id.encode(), prepared.encode("utf-8", "replace")
            ):
                raise ChatError(409, "changed")
            if ready.to != _destination(to, model):
                raise ChatError(409, "changed")
            message = Message(
                id=_next_id(chat),
                role="user",
                at=time.time(),
                sent=ready.sent,
                text=ready.text,
                files=ready.files,
                to=to.at.origin,
                model=model,
            )
            turns = chat._outgoing([*chat.messages, message], ready.found)
            chat.found = chat._all_found()
            chat.messages.append(message)
            chat.prepared = None
            chat.attached = []
            chat.reviewed = chat.reviewed or ready.count > 0
            if not chat.title:
                named = ready.text if ready.text.strip() else ready.files[0]["name"]
                chat.title = _title(named, 60)
            call = self._begin(name, chat, to, model)
        return self._answer(name, chat, turns, to, model, most, call, message, None)

    def again(
        self, name: str, chat: Conversation, to: ai.Connection, model: str, most: int
    ) -> Iterator[dict[str, Any]]:
        """Ask for another answer to the last message. The one before stays until this one is there.

        Raises:
            ChatError: when there is nothing to answer, or it may not be sent.
        """
        with chat.lock:
            chat._check_idle()
            old = chat.messages[-1] if chat.messages else None
            if old is not None and old.role == "user":
                old = None
            asked = chat.messages if old is None else chat.messages[:-1]
            if not asked:
                raise ChatError(409, "nothing_to_answer")
            turns = chat._outgoing(asked)
            call = self._begin(name, chat, to, model)
        return self._answer(name, chat, turns, to, model, most, call, None, old)

    def _begin(self, name: str, chat: Conversation, to: ai.Connection, model: str) -> ai.Call:
        chat.call = ai.Call()
        chat.choice = {"provider": to.provider.id, "model": model}
        chat.updated = time.time()
        self.keep(name, chat)
        return chat.call

    def _answer(
        self,
        name: str,
        chat: Conversation,
        turns: list[dict[str, str]],
        to: ai.Connection,
        model: str,
        most: int,
        call: ai.Call,
        asked: Message | None,
        old: Message | None,
    ) -> Iterator[dict[str, Any]]:
        """Yield what the page draws. However it ends, what came is kept and the chat is free."""
        labelled = any(TOKEN_NAME.search(turn["content"]) for turn in turns)
        instructions = token_instructions(self.language) if labelled else ""
        with chat.lock:  # words hidden while it is written add labels
            restoring = _Restoring(dict(chat.masker.register.values))
        raw: list[str] = []
        end, problem = "cut", None
        finished = False
        try:
            yield {"type": "start", "message": chat.show(asked) if asked else None}
            body = ai.payload(to.provider, model, instructions, turns, most)
            thinking = False
            for piece in ai.written(to, body, call):
                if piece.thinking and not raw and not thinking:
                    thinking = True
                    yield {"type": "thinking"}
                if piece.text:
                    raw.append(piece.text)
                    segments = restoring.feed(piece.text)
                    if segments:
                        yield {"type": "text", "segments": segments}
                end = piece.end or end
            finished = True
        except ai.ProviderError as exc:
            end = "stopped" if exc.word == "cancelled" else "cut"
            problem = None if exc.word == "cancelled" else exc
            finished = True
        finally:
            # Not finished: the page went away in the middle.
            if not finished:
                call.cancel()
                end = "stopped"
            answer = self._keep_answer(name, chat, "".join(raw), end, to, model, old)
        if problem is not None:
            yield {"type": "error", "word": problem.word, "said": problem.said}
        rest = restoring.flush()
        if rest:
            yield {"type": "text", "segments": rest}
        yield {"type": "end", "message": chat.show(answer) if answer else None, "stop": end}

    def _keep_answer(
        self,
        name: str,
        chat: Conversation,
        raw: str,
        end: str,
        to: ai.Connection,
        model: str,
        old: Message | None,
    ) -> Message | None:
        with chat.lock:
            chat.call = None
            if not raw.strip():
                return None
            chat.masker.register.reserve(
                token
                for token in sorted(tokens_in(raw))
                if token[1:].rpartition("_")[0] in LABEL_TO_ENTITY
            )
            if old is not None and old in chat.messages:
                chat.messages.remove(old)
            answer = Message(
                id=_next_id(chat),
                role="assistant",
                at=time.time(),
                sent=raw,
                end=end,
                model=model,
                to=to.at.origin,
            )
            chat.messages.append(answer)
            chat.updated = time.time()
            self.keep(name, chat)
            return answer

    # ---------- Taken out ----------

    def export(self, name: str, engine: Engine, *, masked: bool) -> str:
        """A conversation as a text: with the real data, or as the AI saw it."""
        chat = self.get(name, engine)
        you, model = ("Ty", "AI") if self.language == "pl" else ("You", "AI")
        with chat.lock:
            lines = [] if masked else [f"# {chat.title}", ""]
            names = {f["label"]: f["name"] for m in chat.messages for f in m.files}
            for message in chat.messages:
                when = time.strftime("%Y-%m-%d %H:%M", time.localtime(message.at))
                lines += [f"## {you if message.role == 'user' else model}, {when}", ""]
                if masked:
                    lines += [chat.masker.cover(message.sent), ""]
                    continue
                lines += [message.text or _with_names(chat.real(message.sent), names), ""]
                lines += [f"- {file['name']}" for file in message.files]
                lines += [""] if message.files else []
            return "\n".join(lines)


class _Restoring:
    """Puts the real values into an answer as it comes, and says which pieces they are.

    The engine's restorer holds back the beginning of a label until the rest is there. How much it
    holds is how much of the answer is not shown yet.
    """

    def __init__(self, values: dict[str, str]) -> None:
        self._values = values
        self._restorer = StreamRestorer(values)

    def feed(self, piece: str) -> list[list[str | None]]:
        text = self._restorer.buffer + piece
        self._restorer.feed(piece)
        return self._pieces(text[: len(text) - len(self._restorer.buffer)])

    def flush(self) -> list[list[str | None]]:
        rest = self._restorer.buffer
        self._restorer.flush()
        return self._pieces(rest)

    def _pieces(self, text: str) -> list[list[str | None]]:
        return [piece for piece in restored_segments(text, self._values) if piece[0]]


def _without_labels(text: str) -> str:
    """A text in which nothing reads as a label: one that was there is no person's in this chat."""
    return _TYPED_TOKEN.sub(lambda match: f"[{match[0][1:-1]}]", text)


def _destination(to: ai.Connection, model: str) -> tuple[str, str, str]:
    return to.provider.id, to.at.text, model


def _with_names(text: str, names: dict[str, str]) -> str:
    """An answer with the real names of the files in place of those the AI was told."""
    if not names:
        return text
    told = "|".join(re.escape(label) for label in names)
    real = {label.casefold(): name for label, name in names.items()}
    pattern = re.compile(rf"(?<!\w)(?:{told})(?!\w)", re.IGNORECASE)
    return pattern.sub(lambda match: real[match[0].casefold()], text)


def _next_id(chat: Conversation) -> int:
    return max((message.id for message in chat.messages), default=0) + 1


def _title(text: str, longest: int = MAX_TITLE_CHARS) -> str:
    line = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    return line if len(line) <= longest else f"{line[: longest - 1].rstrip()}…"
