"""Secrets: the keys to the AI providers, and the one the history is encrypted with.

They go to the credential store of the operating system and nowhere else: Windows Credential
Manager, the macOS Keychain, or the Secret Service and KWallet on Linux. Where there is none, a
secret stays in memory until the program ends, and :attr:`Vault.lasting` says so.

Only these stores are used, by name. ``keyring`` takes any backend that is installed, and some of
those write passwords to a file.
"""

from __future__ import annotations

import logging
import threading
from typing import Any, Protocol

logger = logging.getLogger(__name__)

#: The modules of ``keyring`` that hand a secret to the operating system.
_SYSTEM_STORES = (
    "keyring.backends.Windows",
    "keyring.backends.macOS",
    "keyring.backends.SecretService",
    "keyring.backends.libsecret",
    "keyring.backends.kwallet",
)


class VaultError(RuntimeError):
    """The credential store is there, and refused. The message never holds the secret."""


class Store(Protocol):
    """What is used of a keyring backend."""

    def get_password(self, service: str, username: str) -> str | None:
        """Return the secret, or None."""

    def set_password(self, service: str, username: str, password: str) -> None:
        """Keep the secret."""

    def delete_password(self, service: str, username: str) -> None:
        """Forget the secret."""


def system_store() -> Store | None:
    """The credential store of this system, or None where there is none that can be used."""
    try:
        from keyring.backend import get_all_keyring

        found: list[Any] = [
            store
            for store in get_all_keyring()
            if type(store).__module__ in _SYSTEM_STORES and store.priority >= 1
        ]
        best = max(found, key=lambda store: store.priority, default=None)
        if best is not None and hasattr(best, "persist"):
            # Windows would carry them to the other computers of a company's account.
            best.persist = "local machine"
    except Exception as exc:
        logger.warning("no credential store could be used (%s)", type(exc).__name__)
        return None
    store: Store | None = best
    return store


class Vault:
    """The secrets of one installation, by name."""

    def __init__(self, service: str = "PolAnon", store: Store | None = None) -> None:
        """Keep secrets in `store`, or in memory when it is None.

        Each has an entry of its own, `service` and the name: under one service for all, the store
        of Windows moves them about when a second one comes.
        """
        self._service = service
        self._store = store
        self._memory: dict[str, str] = {}
        self._lock = threading.Lock()

    @property
    def lasting(self) -> bool:
        """Whether a secret is still there after the program ends."""
        return self._store is not None

    def get(self, name: str) -> str | None:
        """Return a secret, or None when there is none.

        Raises:
            VaultError: when the store does not answer, which is not the same as having none.
        """
        with self._lock:
            if self._store is None:
                return self._memory.get(name)
            try:
                return self._store.get_password(f"{self._service}/{name}", name)
            except Exception as exc:
                raise VaultError(type(exc).__name__) from None

    def set(self, name: str, secret: str) -> None:
        """Keep a secret in place of the one before.

        Raises:
            VaultError: when the store refuses it. It is kept nowhere then.
        """
        with self._lock:
            if self._store is None:
                self._memory[name] = secret
                return
            try:
                self._store.set_password(f"{self._service}/{name}", name, secret)
            except Exception as exc:
                raise VaultError(type(exc).__name__) from None

    def delete(self, name: str) -> None:
        """Forget a secret. One that is not there is no error.

        Raises:
            VaultError: when the store still has it afterwards.
        """
        with self._lock:
            self._memory.pop(name, None)
            if self._store is None:
                return
            try:
                if self._store.get_password(f"{self._service}/{name}", name) is not None:
                    self._store.delete_password(f"{self._service}/{name}", name)
            except Exception as exc:
                raise VaultError(type(exc).__name__) from None
