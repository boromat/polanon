"""The jobs of the chat, as the page asks for them: names, and what goes in and comes out.

:mod:`polanon_desktop.server` has checked the token, the host and the origin before any of these
runs, and reads the bodies. A job returns what becomes JSON, or an iterator of events, which the
server writes out one by one as they come.
"""

from __future__ import annotations

import time
import webbrowser
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from polanon import token_instructions

from polanon_desktop import provider as ai
from polanon_desktop.accounts import Accounts
from polanon_desktop.chat import ChatError, Chats, Conversation
from polanon_desktop.gateway import ToolsGateway
from polanon_desktop.masker import tokens_in
from polanon_desktop.session import Engine
from polanon_desktop.storage import History, Settings, remove_folder
from polanon_desktop.vault import Vault

Body = dict[str, Any]
Events = Iterator[dict[str, Any]]


class ChatApi:
    """Everything the chat does, for one run of the program."""

    def __init__(
        self,
        folder: Path,
        vault: Vault,
        language: str,
        engine: Callable[[], Engine],
        speak: Callable[[str], None] = lambda language: None,
    ) -> None:
        """Open what is kept in `folder`.

        `engine` gives the engine, or refuses while it loads. `speak` changes the language of the
        page, which shows once it is loaded again.
        """
        self._speak = speak
        self._folder = folder
        self._engine = engine
        self.settings = Settings(folder)
        self.accounts = Accounts(self.settings, vault)
        self.chats = Chats(self.settings, History(folder, vault), language)
        self.gateway = ToolsGateway(self.settings, vault, self.accounts, engine)

    def close(self) -> None:
        """Break off what is being written, keep what came of it, and close the history.

        The gateway stops as well, so no tool is served by a program without a window.
        """
        self.gateway.close()
        self.chats.stop_all()
        until = time.monotonic() + 3
        while self.chats.writing() and time.monotonic() < until:
            time.sleep(0.02)
        self.chats.history.close()

    def run(self, job: str, body: Body) -> dict[str, Any] | Events:
        """Run one job.

        Raises:
            ChatError: with the status and the word the page gets.
        """
        handler = JOBS.get(job)
        if handler is None:
            raise ChatError(404, "unknown_job")
        return handler(self, body)

    # ---------- What goes in ----------

    @staticmethod
    def _word(body: Body, name: str, longest: int = 1000) -> str:
        value = body.get(name, "")
        if not isinstance(value, str) or len(value) > longest:
            raise ChatError(400, "json")
        return value

    @staticmethod
    def _words(body: Body, name: str) -> list[object]:
        value = body.get(name)
        if not isinstance(value, list):
            raise ChatError(400, "json")
        return value

    def _chat(self, body: Body) -> tuple[str, Conversation]:
        name = self._word(body, "id")
        return name, self.chats.get(name, self._engine())

    def _view(self, name: str, chat: Conversation) -> dict[str, Any]:
        with chat.lock:
            return {
                "id": name,
                **chat.head(),
                "choice": chat.choice,
                "messages": [chat.show(message) for message in chat.messages],
                "busy": chat.call is not None,
                **self._working(chat),
            }

    @staticmethod
    def _working(chat: Conversation) -> dict[str, Any]:
        """What changes while a message is written: its files, the words and the labels."""
        with chat.lock:
            return {
                "attached": [file.view() for file in chat.attached],
                "hidden": list(chat.masker.hidden),
                "kept": list(chat.masker.kept),
                "still": chat.still(),
                "table": chat.table(),
            }

    # ---------- Settings ----------

    def _state(self, body: Body) -> dict[str, Any]:
        return {
            "ai": self.accounts.view(),
            "review": self.settings.get("review", True),
            "history": self.settings.get("history", True),
            "history_state": self.chats.history.state,
            "keeps": self.chats.keeps(),
            "folder": str(self._folder),
            "chats": self.chats.listed(),
        }

    def _set(self, body: Body) -> dict[str, Any]:
        for name, good in (
            ("review", (True, False)),
            ("history", (True, False)),
            ("language", ("pl", "en")),
        ):
            if name in body:
                if body[name] not in good or isinstance(body[name], int) != (name != "language"):
                    raise ChatError(400, "json")
                try:
                    self.settings.set(name, body[name])
                except OSError:
                    raise ChatError(500, "disk") from None
        if "language" in body:
            self._speak(body["language"])
            self.chats.language = body["language"]
        return self._state({})

    def _check(self, body: Body) -> dict[str, Any]:
        provider, base = self._word(body, "provider"), self._word(body, "base")
        return {"models": self.accounts.check(provider, self._word(body, "key"), base)}

    def _save(self, body: Body) -> dict[str, Any]:
        self.accounts.save(
            self._word(body, "provider"),
            self._word(body, "key"),
            self._word(body, "base"),
            self._word(body, "model"),
        )
        self.gateway.account_changed(self._word(body, "provider"))
        return self._state({})

    def _use(self, body: Body) -> dict[str, Any]:
        self.accounts.use(self._word(body, "provider"), self._word(body, "model"))
        return self._state({})

    def _forget(self, body: Body) -> dict[str, Any]:
        self.accounts.forget(self._word(body, "provider"))
        self.gateway.account_changed(self._word(body, "provider"))
        return self._state({})

    def _detect(self, body: Body) -> dict[str, Any]:
        """Whether Ollama or LM Studio runs here. Asked only when the person opens that choice."""
        provider = ai.PROVIDERS.get(self._word(body, "provider"))
        if provider is None or not provider.local:
            raise ChatError(400, "no_provider")
        return {"running": ai.found_here(provider)}

    @classmethod
    def forget_data(cls, folder: Path, vault: Vault) -> None:
        """Delete the conversations, the settings and the keys kept for a folder.

        Raises:
            ChatError: when something of it is still there.
        """

        def no_engine() -> Engine:
            raise ChatError(503, "loading")

        api = cls(folder, vault, "pl", no_engine)
        try:
            api.run("forgetEverything", {})
        finally:
            api.close()

    def _forget_everything(self, body: Body) -> dict[str, Any]:
        self.gateway.forget()
        self.chats.clear()
        self.accounts.forget_all()
        if not remove_folder(self._folder):
            raise ChatError(500, "not_deleted")
        self.settings.forget()
        return self._state({})

    # ---------- The gateway for other tools ----------

    def _gateway_view(self, body: Body) -> dict[str, Any]:
        return self.gateway.view()

    def _gateway_start(self, body: Body) -> dict[str, Any]:
        self.gateway.start(self._word(body, "provider"), self.chats.language)
        return self.gateway.view()

    def _gateway_stop(self, body: Body) -> dict[str, Any]:
        self.gateway.stop()
        return self.gateway.view()

    def _gateway_key(self, body: Body) -> dict[str, Any]:
        self.gateway.change_key()
        return self.gateway.view()

    # ---------- Conversations ----------

    def _list(self, body: Body) -> dict[str, Any]:
        return {"chats": self.chats.listed(self._word(body, "wanted"))}

    def _new(self, body: Body) -> dict[str, Any]:
        name = self.chats.new(self._engine())
        return self._view(name, self.chats.get(name, self._engine()))

    def _open(self, body: Body) -> dict[str, Any]:
        return self._view(*self._chat(body))

    def _rename(self, body: Body) -> dict[str, Any]:
        self.chats.rename(self._word(body, "id"), self._word(body, "title"), self._engine())
        return self._list({})

    def _delete(self, body: Body) -> dict[str, Any]:
        self.chats.delete(self._word(body, "id"))
        return self._list({})

    def _clear(self, body: Body) -> dict[str, Any]:
        self.chats.clear()
        return self._state({})

    def _export(self, body: Body) -> dict[str, Any]:
        masked = body.get("masked")
        if not isinstance(masked, bool):
            raise ChatError(400, "json")
        name = self._word(body, "id")
        return {"text": self.chats.export(name, self._engine(), masked=masked)}

    def _seen(self, body: Body) -> dict[str, Any]:
        """What the AI got, or wrote, in one message, and the instructions that went along."""
        _, chat = self._chat(body)
        with chat.lock:
            labelled = False
            for message in chat.messages:
                labelled = labelled or bool(tokens_in(message.sent))
                if message.id == body.get("message"):
                    told = labelled and message.role == "user"
                    instructions = token_instructions(self.chats.language) if told else ""
                    return {
                        "sent": message.sent,
                        "again": message.again,
                        "instructions": instructions,
                    }
        raise ChatError(404, "no_message")

    def attach(self, name: str, file_name: str, upload: Path) -> dict[str, Any]:
        """Mask a file the page sent, for the message that is being written."""
        engine = self._engine()
        chat = self.chats.get(name, engine)
        chat.attach(file_name, upload, ocr=engine.ocr)
        return self._working(chat)

    def _detach(self, body: Body) -> dict[str, Any]:
        _, chat = self._chat(body)
        chat.detach(self._word(body, "file"))
        return self._working(chat)

    def _set_words(self, body: Body) -> dict[str, Any]:
        _, chat = self._chat(body)
        said = chat.set_words(self._words(body, "hidden"), self._words(body, "kept"))
        name = self._word(body, "id")
        self.chats.keep(name, chat)
        return {**self._working(chat), **said}

    def _prepare(self, body: Body) -> dict[str, Any]:
        """Mask the message, and say whether the person should look at it before it goes."""
        text = body.get("text")
        if not isinstance(text, str):
            raise ChatError(400, "json")
        _, chat = self._chat(body)
        to, _ = self._destination(body)
        with chat.lock:
            ready = chat.prepare(text, to, self._word(body, "model"))
            first = ready.count > 0 and not chat.reviewed
            return {
                **self._working(chat),
                "prepared": ready.id,
                "sent": ready.sent,
                "count": ready.count,
                "to": to.at.origin,
                "here": to.at.here,
                "review": self.settings.get("review", True) and (first or bool(ready.files)),
            }

    def _destination(self, body: Body) -> tuple[ai.Connection, int]:
        return self.accounts.connection(self._word(body, "provider"), self._word(body, "model"))

    def _send(self, body: Body) -> Events:
        name, chat = self._chat(body)
        to, most = self._destination(body)
        prepared, model = self._word(body, "prepared"), self._word(body, "model")
        return self.chats.send(name, chat, prepared, to, model, most)

    def _again(self, body: Body) -> Events:
        name, chat = self._chat(body)
        to, most = self._destination(body)
        return self.chats.again(name, chat, to, self._word(body, "model"), most)

    def _stop(self, body: Body) -> dict[str, Any]:
        _, chat = self._chat(body)
        call = chat.call
        if call is not None:
            call.cancel()
        return {}

    def _link(self, body: Body) -> dict[str, Any]:
        """Open an address in the default browser, after the person saw it whole and agreed."""
        link = self._word(body, "url", 4000)
        try:
            parts = urlsplit(link)
            good = parts.scheme in ("http", "https") and bool(parts.hostname)
        except ValueError:
            good = False
        # One written with a space or a quote could become two arguments of the browser.
        if not good or not link.isascii() or not link.isprintable() or set(link) & set(" \"'<>`\\"):
            raise ChatError(400, "address")
        webbrowser.open(link)
        return {}


JOBS: dict[str, Callable[[ChatApi, Body], dict[str, Any] | Events]] = {
    "state": ChatApi._state,
    "set": ChatApi._set,
    "check": ChatApi._check,
    "save": ChatApi._save,
    "use": ChatApi._use,
    "forget": ChatApi._forget,
    "forgetEverything": ChatApi._forget_everything,
    "detect": ChatApi._detect,
    "gateway": ChatApi._gateway_view,
    "gatewayStart": ChatApi._gateway_start,
    "gatewayStop": ChatApi._gateway_stop,
    "gatewayKey": ChatApi._gateway_key,
    "list": ChatApi._list,
    "new": ChatApi._new,
    "open": ChatApi._open,
    "rename": ChatApi._rename,
    "delete": ChatApi._delete,
    "clear": ChatApi._clear,
    "export": ChatApi._export,
    "seen": ChatApi._seen,
    "detach": ChatApi._detach,
    "words": ChatApi._set_words,
    "prepare": ChatApi._prepare,
    "send": ChatApi._send,
    "again": ChatApi._again,
    "stop": ChatApi._stop,
    "link": ChatApi._link,
}
