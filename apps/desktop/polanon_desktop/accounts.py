"""The AI providers a person connected: which, with which model, and where their keys are.

A key is given in once and never given out: the page learns that there is one, and its last four
characters. It is kept together with the address it was entered for, and goes to no other.
"""

from __future__ import annotations

import json
import threading
from typing import Any

from polanon_desktop import provider as ai
from polanon_desktop.chat import ChatError
from polanon_desktop.storage import Settings
from polanon_desktop.vault import Vault, VaultError

#: A key shorter than this has no end to show that would not give much of it away.
_SHORT_KEY = 16


class Accounts:
    """The providers that are set up."""

    def __init__(self, settings: Settings, vault: Vault) -> None:
        """Read which there are. No key is read before it is used."""
        self._settings = settings
        self._vault = vault
        self._lock = threading.RLock()
        #: What a check found, until it is saved: by provider, the address and the models.
        self._checked: dict[str, tuple[str, list[dict[str, Any]]]] = {}

    def _all(self) -> dict[str, Any]:
        kept = self._settings.get("providers", {})
        return {n: v for n, v in kept.items() if n in ai.PROVIDERS and isinstance(v, dict)}

    @staticmethod
    def _provider(name: str) -> ai.Provider:
        provider = ai.PROVIDERS.get(name)
        if provider is None:
            raise ChatError(400, "no_provider")
        return provider

    def _key(self, name: str, at: ai.Address) -> str:
        """The key kept for a provider at this address, or ""."""
        try:
            kept = self._vault.get(f"key-{name}")
        except VaultError:
            raise ChatError(500, "store") from None
        try:
            found = json.loads(kept or "{}")
        except ValueError:
            return ""
        good = isinstance(found, dict) and found.get("at") == at.text
        return str(found.get("key", "")) if good else ""

    def _at(self, provider: ai.Provider, base: str) -> ai.Address:
        """The address of a provider: its own, or the one the person gave where it has none."""
        try:
            return ai.address(provider.base or base)
        except ai.ProviderError as exc:
            raise ChatError(400, exc.word) from None

    def view(self) -> dict[str, Any]:
        """What the page shows: nothing of a key but its end."""
        kept = self._all()
        shown = []
        for provider in ai.PROVIDERS.values():
            mine = kept.get(provider.id)
            entry: dict[str, Any] = {
                "id": provider.id,
                "local": provider.local,
                "needs_key": provider.needs_key,
                "base": provider.base or str((mine or {}).get("base", "")),
                "connected": mine is not None,
            }
            if mine is not None:
                entry |= {"model": str(mine.get("model", "")), "models": mine.get("models", [])}
                try:
                    at = self._at(provider, entry["base"])
                    key = self._key(provider.id, at)
                    entry |= {"origin": at.origin, "here": at.here, "has_key": bool(key)}
                    entry["key_end"] = key[-4:] if len(key) >= _SHORT_KEY else ""
                except ChatError as exc:
                    entry |= {"origin": "", "here": False, "has_key": False, "problem": exc.word}
            shown.append(entry)
        active = self._settings.get("active", "")
        return {
            "providers": shown,
            "active": active if active in kept else next(iter(kept), ""),
            "keeps_keys": self._vault.lasting,
        }

    def check(self, name: str, key: str, base: str) -> list[dict[str, Any]]:
        """Ask a provider for its models with the key given, or with the one that is kept.

        Raises:
            ChatError: with the word for what is wrong.
        """
        provider = self._provider(name)
        connection = self._connection(provider, key, base)
        try:
            models = ai.models(connection)
        except ai.ProviderError as exc:
            raise ChatError(502, exc.word, exc.said) from None
        if not models:
            raise ChatError(502, "no_models")
        with self._lock:
            self._checked[name] = (connection.at.text, models)
        return models

    def _connection(self, provider: ai.Provider, key: str, base: str) -> ai.Connection:
        at = self._at(provider, base)
        key = key.strip()
        if key and not ai.usable_key(key):
            raise ChatError(400, "bad_key")
        key = key or self._key(provider.id, at)
        if provider.needs_key and not key:
            raise ChatError(400, "no_key")
        return ai.Connection(provider, at, key)

    def save(self, name: str, key: str, base: str, model: str) -> None:
        """Connect a provider that was checked, and use it from now on.

        Raises:
            ChatError: when it was not checked, or the credential store refused the key.
        """
        provider = self._provider(name)
        connection = self._connection(provider, key, base)
        with self._lock:
            at, models = self._checked.get(name, ("", []))
            if at != connection.at.text or model not in [entry["id"] for entry in models]:
                raise ChatError(409, "not_checked")
            try:
                if connection.key:
                    secret = json.dumps({"at": connection.at.text, "key": connection.key})
                    self._vault.set(f"key-{name}", secret)
                else:
                    self._vault.delete(f"key-{name}")
            except VaultError:
                raise ChatError(500, "store") from None
            mine = {"base": "" if provider.base else base.strip(), "model": model, "models": models}
            self._write("providers", {**self._all(), name: mine})
            self._write("active", name)

    def use(self, name: str, model: str) -> None:
        """Start new conversations with this provider and this model of it."""
        with self._lock:
            kept = self._all()
            known = [entry.get("id") for entry in kept.get(name, {}).get("models", [])]
            if model not in known:
                raise ChatError(400, "no_model")
            self._write("providers", {**kept, name: {**kept[name], "model": model}})
            self._write("active", name)

    def forget(self, name: str) -> None:
        """Disconnect a provider and delete its key."""
        self._provider(name)
        with self._lock:
            try:
                self._vault.delete(f"key-{name}")
            except VaultError:
                raise ChatError(500, "store") from None
            self._checked.pop(name, None)
            if name in self._all():
                self._write("providers", {n: v for n, v in self._all().items() if n != name})

    def forget_all(self) -> None:
        """Delete every key."""
        for name in ai.PROVIDERS:
            self.forget(name)

    def connection(self, name: str, model: str) -> tuple[ai.Connection, int]:
        """What to send a message with, and the longest answer the model gives, 0 when unknown.

        Raises:
            ChatError: for a provider that is not connected, or a model it does not have.
        """
        self._provider(name)
        mine = self._all().get(name)
        if mine is None:
            raise ChatError(409, "not_connected")
        known = {entry.get("id"): entry.get("max") for entry in mine.get("models", [])}
        if model not in known:
            raise ChatError(400, "no_model")
        return self.saved(name), int(known[model] or 0)

    def saved(self, name: str) -> ai.Connection:
        """A provider as it was connected, with its key.

        Raises:
            ChatError: for a provider that is not connected, or whose key is gone.
        """
        provider, mine = self._provider(name), self._all().get(name)
        if mine is None:
            raise ChatError(409, "not_connected")
        return self._connection(provider, "", str(mine.get("base", "")))

    def _write(self, name: str, value: Any) -> None:
        try:
            self._settings.set(name, value)
        except OSError:
            raise ChatError(500, "disk") from None
