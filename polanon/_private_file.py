"""Files that hold originals, written whole or not at all, for their owner alone to read."""

from __future__ import annotations

import contextlib
import errno
import os
import stat
import tempfile
from collections.abc import Callable
from pathlib import Path

#: Why no file can be made beside the one to write, or take its place, though that one can be
#: written: a directory of somebody else's, a read-only one, a single file mounted in a container.
_NO_ROOM_BESIDE = frozenset({errno.EACCES, errno.EPERM, errno.EROFS, errno.EBUSY, errno.EXDEV})


def write_private(path: str | os.PathLike[str], text: str, *, encoding: str = "utf-8") -> None:
    r"""Write text readable by its owner only where the OS allows, lines ending in "\n".

    A file that is there already is replaced in one step, see :func:`write_whole`: a full disk left
    half of a mapping, or none, in place of the one that restores the conversation. Only where
    that cannot be done is it written in place: what is no file, such as ``/dev/stdout``, a file
    of another owner, who keeps it, and one in a directory that takes no new file.

    Half a character, a surrogate without its pair, has no bytes in UTF-8 and is written as its
    escape, ``\ud83d``, which JSON reads back as it was. Refused, it raised an error that carried
    the whole text.
    """
    data = text.encode(encoding, "backslashreplace")
    target = os.path.realpath(path)  # a link stays one, and what it points to is written
    if _may_be_replaced(target):
        try:
            write_whole(target, data)
        except OSError as exc:
            if exc.errno not in _NO_ROOM_BESIDE or not os.path.exists(target):
                raise
        else:
            return
    _write_in_place(target, data)


def _may_be_replaced(target: str) -> bool:
    """Whether another file may take the place of `target`: nothing there, or a file of ours."""
    try:
        found = os.stat(target)
    except OSError:
        return True  # nothing there; anything else fails again when it is written
    ours = not hasattr(os, "geteuid") or found.st_uid == os.geteuid()
    # One its owner made read-only is refused, as it is when written in place.
    return ours and stat.S_ISREG(found.st_mode) and os.access(target, os.W_OK)


def _write_in_place(target: str, data: bytes) -> None:
    """Write over a file, narrowed to its owner first.

    The mode given to `os.open` applies only to a file it creates, and one left at 0644 by an
    earlier run let anyone on the machine read the originals.
    """
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    if hasattr(os, "fchmod"):
        with contextlib.suppress(OSError):  # not the file's owner: it keeps what its owner set
            os.fchmod(descriptor, 0o600)
    with open(descriptor, "wb") as handle:
        handle.write(data)


def write_whole(path: str | os.PathLike[str], data: bytes) -> None:
    """Write `data` to `path` in one step, readable by its owner only where the OS allows.

    The bytes go to a new file beside `path` first, created for its owner alone, and that file
    then takes the place of `path`: a crash or a full disk leaves either the old file or the new
    one, never half of either. Its name is short, whatever that of `path`: with a few characters
    added, a name as long as the disk takes is one it refuses.
    """
    write_whole_with(path, lambda beside: beside.write_bytes(data))


def write_whole_with(
    path: str | os.PathLike[str], write: Callable[[Path], object], *, suffix: str = ""
) -> None:
    """Have `write` write a file, and put it at `path` as :func:`write_whole` does.

    `write` gets the path of an empty file beside `path`, its owner's alone, and writes over it:
    for a library that writes an Office file only to a path. `suffix` ends that file's name.
    """
    path = Path(path)
    descriptor, temporary = tempfile.mkstemp(prefix=".polanon.", suffix=suffix, dir=path.parent)
    try:
        os.close(descriptor)
        write(Path(temporary))
        with open(temporary, "r+b") as handle:
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise
