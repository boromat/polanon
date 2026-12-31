"""Counts the connections this program makes to other computers, for the page to show. It is zero.

Python tells an audit hook of every socket that connects and every name that is looked up, whatever
package does it, so this is a measurement and not a promise. It sees the program's own Python; the
page counts the requests of the browser it runs in.
"""

from __future__ import annotations

import ipaddress
import sys
from typing import Any

_WATCHED = frozenset({"socket.connect", "socket.getaddrinfo", "socket.sendto"})
_state = {"count": 0, "watching": 0}


def _is_here(address: Any) -> bool:
    """Whether an address, or a name to look up, is this computer."""
    host = address[0] if isinstance(address, tuple) and address else address
    if host is None or host in ("localhost", ""):
        return True
    if not isinstance(host, str):  # a local socket that has no host, or a name given as bytes
        return not isinstance(host, bytes) or host == b"localhost"
    if host.startswith("/") or host.startswith("\0"):  # a Unix socket is a file
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _hook(event: str, arguments: tuple[Any, ...]) -> None:
    if event not in _WATCHED:
        return
    address = arguments[0] if event == "socket.getaddrinfo" else arguments[1]
    if not _is_here(address):
        _state["count"] += 1


def watch() -> None:
    """Start counting. Python has no way to take an audit hook back, so it is added once."""
    if not _state["watching"]:
        _state["watching"] = 1
        sys.addaudithook(_hook)


def count() -> int:
    """How many times the program has turned to another computer since :func:`watch`."""
    return _state["count"]
