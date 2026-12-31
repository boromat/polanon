"""Counts the connections this program makes to other computers, for the page to show. It is zero.

Python tells an audit hook of every socket that connects or sends, and of every name or address that
is looked up, whatever package does it, so this is a measurement and not a promise. It sees what
goes through Python's own sockets. A compiled library that opened one by itself, and the system's
web view, are outside it; the page counts the requests of the browser it runs in.
"""

from __future__ import annotations

import ipaddress
import sys
from typing import Any

#: The events of Python's socket module, and which of their arguments is the address or the name.
#: gethostbyname_ex raises the event of gethostbyname.
_WATCHED = {
    "socket.connect": 1,
    "socket.sendto": 1,
    "socket.sendmsg": 1,
    "socket.getaddrinfo": 0,
    "socket.gethostbyname": 0,
    "socket.gethostbyaddr": 0,
    "socket.getnameinfo": 0,
}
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
    place = _WATCHED.get(event)
    if place is not None and not _is_here(arguments[place]):
        _state["count"] += 1


def watch() -> None:
    """Start counting. Python has no way to take an audit hook back, so it is added once."""
    if not _state["watching"]:
        _state["watching"] = 1
        sys.addaudithook(_hook)


def count() -> int:
    """How many times the program has turned to another computer since :func:`watch`."""
    return _state["count"]
