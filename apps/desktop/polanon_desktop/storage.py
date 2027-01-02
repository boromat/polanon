r"""What stays on this computer between two runs: the settings, and the conversations, encrypted.

Both lie in the data folder of the person's own account, ``%LOCALAPPDATA%\PolAnon`` on Windows. The
settings hold no secret. A conversation holds real data and the table of its labels, so all of it is
encrypted with AES-GCM under a random key that is in the credential store of the system and not in
the folder. Without the key nobody reads the file, and neither does this program: it then leaves the
file as it is, says so, and keeps new conversations in memory.

Nothing is made on the disk before there is something to keep.
"""

from __future__ import annotations

import base64
import binascii
import contextlib
import hashlib
import json
import logging
import os
import secrets
import shutil
import sqlite3
import sys
import threading
import time
from pathlib import Path
from typing import IO, Any

from polanon_desktop._workspace import try_lock
from polanon_desktop.vault import Vault, VaultError, system_store

logger = logging.getLogger(__name__)

_SETTINGS = "settings.json"
_DATABASE = "history.sqlite3"
_LOCK = "history.lock"
_KEY = "history-key"
#: What every sealed piece begins with, and is sealed together with.
_FORMAT = b"PolAnon1"

#: Whether conversations can be kept, as the page says it.
READY = "ready"
NO_STORE = "no_store"  # the system has no credential store, so the key would have no safe place
LOCKED = "locked"  # there are conversations, and the key to them is missing or another one
DAMAGED = "damaged"  # the file is no database any more
BUSY = "busy"  # another PolAnon has them open
FAILED = "failed"  # the disk or the store refused


def usual_folder() -> Path:
    """The data folder of this account."""
    import platformdirs

    return Path(platformdirs.user_data_dir("PolAnon", appauthor=False))


def vault_for(folder: Path) -> Vault:
    """The secrets that belong to a data folder. Another folder has secrets of its own."""
    service = "PolAnon"
    if folder.resolve() != usual_folder().resolve():
        mark = hashlib.sha256(str(folder.resolve()).encode("utf-8", "replace")).hexdigest()[:12]
        service = f"PolAnon {mark}"
    return Vault(service, system_store())


def _make(folder: Path) -> None:
    """Make the data folder, for this account alone."""
    folder.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32":  # there a folder in the profile is the person's own already
        folder.chmod(0o700)


class Settings:
    """The choices of the person: plain JSON, with nothing secret in it."""

    def __init__(self, folder: Path) -> None:
        """Read what was saved. A file that cannot be read counts as none."""
        self._file = folder / _SETTINGS
        self._lock = threading.Lock()
        self._values: dict[str, Any] = {}
        with contextlib.suppress(OSError, ValueError, RecursionError):
            found = json.loads(self._file.read_text(encoding="utf-8"))
            if isinstance(found, dict):
                self._values = found

    def get(self, name: str, default: Any) -> Any:
        """A setting, when it is of the kind of its default; otherwise the default."""
        with self._lock:
            value = self._values.get(name, default)
        return value if isinstance(value, type(default)) else default

    def forget(self) -> None:
        """Go back to the defaults. The file is deleted with its folder."""
        with self._lock:
            self._values = {}

    def set(self, name: str, value: Any) -> None:
        """Change a setting and write them all.

        Raises:
            OSError: when the disk refuses; the change holds until the program ends.
        """
        with self._lock:
            self._values[name] = value
            _make(self._file.parent)
            fresh = self._file.with_suffix(".new")
            fresh.write_text(
                json.dumps(self._values, ensure_ascii=False, indent=1), encoding="utf-8"
            )
            os.replace(fresh, self._file)


class History:
    """The conversations on the disk. Everything about them is sealed, their titles and dates too.

    What can be seen without the key is how many there are and how long.
    """

    def __init__(self, folder: Path, vault: Vault) -> None:
        """Open what there is, and make nothing."""
        self._folder = folder
        self._vault = vault
        self._guard = threading.RLock()
        self._database: sqlite3.Connection | None = None
        self._lock_file: IO[bytes] | None = None
        self._key = b""
        self._closed = False
        self.state = READY if vault.lasting else NO_STORE
        if (folder / _DATABASE).exists() and self.state == READY:
            self._open()

    # ---------- Opening ----------

    def _open(self) -> None:
        """Open the database, or make it. Sets :attr:`state`, and raises nothing."""
        try:
            _make(self._folder)
            if not self._take_lock():
                self.state = BUSY
                return
            database = sqlite3.connect(
                self._folder / _DATABASE, check_same_thread=False, isolation_level=None
            )
            self._database = database
            # What is deleted is overwritten in the file.
            database.execute("PRAGMA secure_delete = ON")
            database.execute("CREATE TABLE IF NOT EXISTS meta (name TEXT PRIMARY KEY, sealed BLOB)")
            database.execute(
                "CREATE TABLE IF NOT EXISTS chats (id TEXT PRIMARY KEY, head BLOB, body BLOB)"
            )
            self.state = self._find_key(database)
        except sqlite3.DatabaseError as exc:
            logger.warning("the history could not be opened (%s)", type(exc).__name__)
            self.state = FAILED if isinstance(exc, sqlite3.OperationalError) else DAMAGED
        except OSError as exc:
            logger.warning("the history could not be opened (%s)", type(exc).__name__)
            self.state = FAILED
        if self.state != READY:
            self._let_go()

    def _take_lock(self) -> bool:
        if self._lock_file is not None:
            return True
        # Two programs that write the same conversation would give one label to two people.
        file = (self._folder / _LOCK).open("a+b")
        if not try_lock(file):
            file.close()
            return False
        self._lock_file = file
        return True

    def _find_key(self, database: sqlite3.Connection) -> str:
        """Take the key out of the store, or make one for a history that is still empty."""
        proof = database.execute("SELECT sealed FROM meta WHERE name = 'proof'").fetchone()
        if proof is None:
            if database.execute("SELECT 1 FROM chats LIMIT 1").fetchone():
                return LOCKED
            self._key = secrets.token_bytes(32)
            try:
                self._vault.set(_KEY, base64.b64encode(self._key).decode())
            except VaultError as exc:
                logger.warning("the key of the history could not be kept (%s)", exc)
                return NO_STORE
            database.execute(
                "INSERT INTO meta VALUES ('proof', ?)", (self._seal(b"proof", "meta", "proof"),)
            )
            return READY
        try:
            kept = self._vault.get(_KEY)
        except VaultError as exc:
            logger.warning("the key of the history could not be read (%s)", exc)
            return LOCKED
        try:
            self._key = base64.b64decode(kept or "", validate=True)
            self._unseal(proof[0], "meta", "proof")
        except (ValueError, binascii.Error):
            self._key = b""
            return LOCKED
        return READY

    def _let_go(self) -> None:
        if self._database is not None:
            self._database.close()
            self._database = None
        if self._lock_file is not None:
            self._lock_file.close()
            self._lock_file = None

    def close(self) -> None:
        """Close the file for good. A second call does nothing."""
        with self._guard:
            self._closed = True
            self._let_go()

    # ---------- Sealing ----------

    def _seal(self, data: bytes, *place: str) -> bytes:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        nonce = secrets.token_bytes(12)
        return _FORMAT + nonce + AESGCM(self._key).encrypt(nonce, data, _bound(place))

    def _unseal(self, sealed: Any, *place: str) -> bytes:
        """Open a sealed piece.

        Raises:
            ValueError: for another key, a piece that was changed, or one from another place.
        """
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        if not isinstance(sealed, bytes) or not sealed.startswith(_FORMAT):
            raise ValueError("not a sealed piece")
        start = len(_FORMAT)
        nonce, rest = sealed[start : start + 12], sealed[start + 12 :]
        try:
            return AESGCM(self._key).decrypt(nonce, rest, _bound(place))
        except InvalidTag:
            raise ValueError("it does not open") from None

    # ---------- Conversations ----------

    def heads(self) -> dict[str, dict[str, Any]]:
        """The title and the dates of every conversation that can be read, by its id."""
        with self._guard:
            if self._database is None:
                return {}
            found = {}
            try:
                rows = self._database.execute("SELECT id, head FROM chats").fetchall()
            except sqlite3.DatabaseError as exc:
                logger.warning("the history could not be read (%s)", type(exc).__name__)
                self.state = DAMAGED
                self._let_go()
                return {}
            for name, sealed in rows:
                try:
                    found[str(name)] = json.loads(self._unseal(sealed, "head", str(name)))
                except ValueError:
                    logger.warning("a conversation in the history does not open")
            return found

    def body(self, name: str) -> dict[str, Any] | None:
        """A whole conversation, or None when it is not there or does not open."""
        with self._guard:
            if self._database is None:
                return None
            try:
                row = self._database.execute(
                    "SELECT body FROM chats WHERE id = ?", (name,)
                ).fetchone()
                found = json.loads(self._unseal(row[0], "body", name)) if row else None
            except (ValueError, sqlite3.DatabaseError) as exc:
                logger.warning("a conversation could not be read (%s)", type(exc).__name__)
                return None
            return found if isinstance(found, dict) else None

    def save(self, name: str, head: dict[str, Any], body: dict[str, Any]) -> bool:
        """Write a conversation. False when it could not be, and :attr:`state` says why."""
        with self._guard:
            if self._database is None and self.state == READY and not self._closed:
                self._open()
            if self._database is None:
                return False
            sealed_head = self._seal(_written(head), "head", name)
            sealed_body = self._seal(_written(body), "body", name)
            try:
                self._database.execute(
                    "INSERT OR REPLACE INTO chats VALUES (?, ?, ?)",
                    (name, sealed_head, sealed_body),
                )
            except sqlite3.Error as exc:
                logger.warning("a conversation could not be saved (%s)", type(exc).__name__)
                return False
            return True

    def delete(self, name: str) -> bool:
        """Delete a conversation and shrink the file, so that nothing of it is left in there."""
        with self._guard:
            if self._database is None:
                return self.state == READY
            try:
                self._database.execute("DELETE FROM chats WHERE id = ?", (name,))
                self._database.execute("VACUUM")
            except sqlite3.Error as exc:
                logger.warning("a conversation could not be deleted (%s)", type(exc).__name__)
                return False
            return True

    def clear(self) -> bool:
        """Delete the file and the key to it, also when it cannot be read.

        Without the key a copy of the file that is somewhere, in a backup or in the free space of
        the disk, can be read by nobody.
        """
        with self._guard:
            if self.state == BUSY:
                return False
            self._let_go()
            self._key = b""
            try:
                for name in (_DATABASE, f"{_DATABASE}-journal", _LOCK):
                    _remove(self._folder / name)
                self._vault.delete(_KEY)
            except (OSError, VaultError) as exc:
                logger.warning("the history could not be deleted (%s)", type(exc).__name__)
                return False
            self.state = READY if self._vault.lasting else NO_STORE
            return True


def _written(value: dict[str, Any]) -> bytes:
    return json.dumps(value, ensure_ascii=False).encode("utf-8", "surrogatepass")


def _bound(place: tuple[str, ...]) -> bytes:
    """What a piece is sealed together with, so that none can be put in another's place."""
    return _FORMAT + "\0".join(place).encode()


def _remove(file: Path) -> None:
    """Delete a file, and wait a moment for a virus scanner that holds it."""
    for attempt in range(20):
        try:
            file.unlink(missing_ok=True)
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.1)
        else:
            return


def remove_folder(folder: Path) -> bool:
    """Delete the data folder, when it holds nothing but what this program makes."""
    ours = {_SETTINGS, "settings.new", _DATABASE, f"{_DATABASE}-journal", _LOCK}
    try:
        if not folder.exists():
            return True
        for name in ours:
            _remove(folder / name)
        if not any(folder.iterdir()):
            shutil.rmtree(folder)
    except OSError as exc:
        logger.warning("the data folder could not be deleted (%s)", type(exc).__name__)
        return False
    return True
