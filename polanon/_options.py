"""Reading a command's options, with the option probably meant beside one that is not there."""

from __future__ import annotations

import argparse
import re
from collections.abc import Sequence

from polanon.policy import _closest


def parsed(parser: argparse.ArgumentParser, argv: Sequence[str] | None) -> argparse.Namespace:
    """Parse the arguments as ``parser.parse_args`` does, and stop at an option it does not know.

    The message is argparse's own, "unrecognized arguments: --maping", which left the reader to look
    the option up, with the closest option after it.
    """
    args, unknown = parser.parse_known_args(argv)
    if unknown:
        known = dict.fromkeys(re.findall(r"--[a-z][a-z-]*", parser.format_usage()))
        # "--maping=x" is one argument; what follows the "=" is a value.
        written = [argument.split("=", 1)[0] for argument in unknown if argument.startswith("--")]
        close = [_closest(option.lower(), known) for option in written]
        meant = ", ".join(dict.fromkeys(option for option in close if option is not None))
        hint = f"; did you mean {meant}?" if meant else ""
        parser.error(f"unrecognized arguments: {' '.join(unknown)}{hint}")
    return args
