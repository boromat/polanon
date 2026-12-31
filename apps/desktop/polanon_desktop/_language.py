"""The language of the interface: Polish, or English where the system speaks something else."""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from typing import Any

#: The primary language of a Windows LANGID that is Polish.
_WINDOWS_POLISH = 0x15


def of_system() -> str:
    """Return "pl" or "en". A system that does not say gets Polish."""
    named = _windows() if sys.platform == "win32" else _elsewhere()
    return "pl" if not named or named.lower().startswith("pl") else "en"


def _elsewhere() -> str:
    return _environment() or (_macos() if platform.system() == "Darwin" else "")


def _windows() -> str:
    import ctypes

    library: Any = ctypes  # windll is there on Windows alone
    language = library.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
    return "pl" if language == _WINDOWS_POLISH else "en"


def _environment() -> str:
    for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(name, "")
        if value and value.split(".")[0] not in ("C", "POSIX"):
            return value
    return ""


def _macos() -> str:
    """A program started from the Finder has no LANG; the system's own setting has the language."""
    try:
        listed = subprocess.run(
            ["/usr/bin/defaults", "read", "-g", "AppleLanguages"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    words = listed.replace('"', " ").replace(",", " ").split()
    return next((word for word in words if word[:1].isalpha()), "")
