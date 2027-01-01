"""Where the files of a run lie, and what becomes of those an earlier run could not delete.

Each run has a directory of its own among the system's temporary files, with a file the run keeps
locked while it lives. The system lets go of the lock however the program ends, so the next start
knows a directory nobody uses any more from that of a second program running beside it.
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import IO, Any

logger = logging.getLogger(__name__)

PREFIX = "polanon-desktop-run-"
_LOCK = "run.lock"
#: What the lock file says. A directory without it is not this program's, whatever its name.
_MARKER = b"PolAnon Desktop: temporary files of one run\n"


def try_lock(file: IO[bytes]) -> bool:
    """Lock the file for this process, or return False when another one has it."""
    system: Any
    try:
        if sys.platform == "win32":
            import msvcrt

            system = msvcrt
            # A byte past the marker: Windows does not let others read what is locked.
            file.seek(4096)
            system.locking(file.fileno(), system.LK_NBLCK, 1)
        else:
            import fcntl

            system = fcntl
            system.flock(file.fileno(), system.LOCK_EX | system.LOCK_NB)
    except OSError:
        return False
    return True


class Workspace:
    """The directory of this run."""

    def __init__(self, parent: Path | None = None) -> None:
        """Delete what earlier runs left, and make a directory only this user can open."""
        parent = Path(tempfile.gettempdir()) if parent is None else parent
        sweep(parent)
        self.folder = Path(tempfile.mkdtemp(prefix=PREFIX, dir=parent))
        self._lock = (self.folder / _LOCK).open("w+b")
        # Locked before it is marked: a run starting now takes it for nobody's, not for a dead one.
        try_lock(self._lock)
        self._lock.seek(0)
        self._lock.write(_MARKER)
        self._lock.flush()

    def close(self) -> None:
        """Delete the directory. A second call does nothing."""
        self._lock.close()
        for _ in range(20):
            shutil.rmtree(self.folder, ignore_errors=True)
            if not self.folder.exists():
                return
            time.sleep(0.1)
        logger.warning("a temporary directory could not be deleted: %s", self.folder)


def sweep(parent: Path) -> None:
    """Delete the directories of runs that were killed; leave everything else alone."""
    for folder in parent.glob(f"{PREFIX}*"):
        try:
            if _is_abandoned(folder):
                _delete(folder)
        except OSError:
            continue


def _delete(folder: Path) -> None:
    """Delete an abandoned directory, its lock last: what fails now, the next start finds again."""
    for _ in range(10):
        for entry in folder.iterdir():
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry, ignore_errors=True)
            elif entry.name != _LOCK:
                entry.unlink(missing_ok=True)
        if [entry.name for entry in folder.iterdir()] == [_LOCK]:
            break
        time.sleep(0.05)  # Windows closes the files of a program a moment after it was killed
    else:
        return
    shutil.rmtree(folder, ignore_errors=True)


def _is_abandoned(folder: Path) -> bool:
    if folder.is_symlink() or not folder.is_dir():
        return False
    # /tmp is everybody's: only what this user made is looked into.
    if sys.platform != "win32" and folder.stat().st_uid != os.getuid():
        return False
    lock = folder / _LOCK
    if lock.is_symlink() or not lock.is_file():
        return False
    with lock.open("r+b") as file:
        return file.read(len(_MARKER)) == _MARKER and try_lock(file)
