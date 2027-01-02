"""Lets the program connect to the AI a person set up, and to no other computer.

Python tells an audit hook of every socket that connects or sends, and of every name or address that
is looked up, whatever package does it. This hook refuses all of them but those to this computer and
the one :func:`expected` names, and counts what it refused for the page to show, so it is a
measurement and not a promise. It sees what goes through Python's own sockets. A compiled library
that opened one by itself, and the system's web view, are outside it; the page counts the requests
of the browser it runs in.
"""

from __future__ import annotations

import ipaddress
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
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
#: The host and port this thread may connect to at the moment.
_allowed = threading.local()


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


def _is_expected(event: str, address: Any) -> bool:
    wanted = getattr(_allowed, "place", None)
    if wanted is None:
        return False
    if event == "socket.getaddrinfo":
        return bool(address == wanted[0])
    # The address the name was just looked up as: the port is what can still be compared.
    return event == "socket.connect" and isinstance(address, tuple) and address[1] == wanted[1]


def _hook(event: str, arguments: tuple[Any, ...]) -> None:
    place = _WATCHED.get(event)
    if place is None or _is_here(arguments[place]) or _is_expected(event, arguments[place]):
        return
    _state["count"] += 1
    raise PermissionError("PolAnon connects to no other computer than the AI you set up")


def allow(host: str, port: int) -> None:
    """Let this thread reach `host` at `port` for as long as it lives."""
    _allowed.place = (host, port)


@contextmanager
def expected(host: str, port: int) -> Iterator[None]:
    """Let this thread look up `host` and connect to `port` of it."""
    allow(host, port)
    try:
        yield
    finally:
        _allowed.place = None


def watch() -> None:
    """Start refusing and counting. Python cannot take an audit hook back, so it is added once."""
    if not _state["watching"]:
        _state["watching"] = 1
        sys.addaudithook(_hook)


def count() -> int:
    """How many times the program has tried to reach a computer it should not."""
    return _state["count"]
