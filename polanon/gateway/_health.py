"""The health check of the Docker image: asks ``/health`` on the gateway's port.

``docker run IMAGE --port 9000`` comes after the ``--port 8787`` of the image's entry point and
wins, so the check reads the arguments of the container's first process rather than assume a port.
"""

from __future__ import annotations

import sys
import urllib.request
from collections.abc import Sequence
from pathlib import Path

_COMMAND = Path("/proc/1/cmdline")
#: Addresses that stand for every interface, this machine's own among them.
_EVERY_INTERFACE = ("0.0.0.0", "::", "")  # noqa: S104 - compared, never listened on


def address(command: Sequence[str]) -> str:
    """The address of the health check of a gateway started with this command line."""
    from polanon.gateway.__main__ import _parser

    names = [number for number, part in enumerate(command) if part.endswith("polanon-gateway")]
    args, _ = _parser().parse_known_args(command[names[-1] + 1 :] if names else [])
    host = "127.0.0.1" if args.host in _EVERY_INTERFACE else args.host
    return f"http://{f'[{host}]' if ':' in host else host}:{args.port}/health"


def main() -> int:
    """Exit with 0 when the gateway answers, with 1 when it does not."""
    try:
        command = _COMMAND.read_text(encoding="utf-8", errors="replace").rstrip("\0").split("\0")
        with urllib.request.urlopen(address(command), timeout=4):  # noqa: S310 - always http
            return 0
    except OSError:
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
