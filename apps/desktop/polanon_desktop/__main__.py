"""Start PolAnon Desktop: ``python -m polanon_desktop``."""

from __future__ import annotations

import argparse
import atexit
import os
import platform
import signal
import sys
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from polanon_desktop import _connections, _language, storage, window
from polanon_desktop.chat import ChatError
from polanon_desktop.chat_api import ChatApi
from polanon_desktop.server import Server


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m polanon_desktop",
        description="Mask personal data in text and files on this computer, before an AI sees it.",
    )
    how = parser.add_mutually_exclusive_group()
    how.add_argument(
        "--browser", action="store_true", help="open the default browser instead of a window"
    )
    how.add_argument(
        "--no-window", action="store_true", help="only serve the page, and print its address"
    )
    how.add_argument(
        "--self-test",
        action="store_true",
        help="mask an invented text and file, chat with an invented AI, and report",
    )
    how.add_argument(
        "--delete-data",
        action="store_true",
        help="delete the conversations, the settings and the keys kept on this computer",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        metavar="FOLDER",
        help="keep the conversations and the settings there; its keys are separate too",
    )
    parser.add_argument(
        "--lang", choices=("pl", "en"), help="the language of the page; the system's by default"
    )
    return parser


def _say(text: str) -> None:
    # A program without a console, as a packaged one on Windows, has nowhere to print.
    if sys.stdout is not None:
        encoding = sys.stdout.encoding or "utf-8"
        print(text.encode(encoding, "replace").decode(encoding), flush=True)


def _wait_for_a_signal(stop: threading.Event) -> None:
    # Windows delivers Ctrl+C between two waits, not during one.
    while not stop.wait(0.5):
        pass


def _when_the_console_ends(close: Callable[[], None], *, also_ctrl_c: bool) -> None:
    """On Windows, delete the files when Ctrl+Break is pressed or the console is closed.

    Python's own handlers run between two instructions of the main thread, and a window keeps that
    thread away from Python until it is closed. Windows calls this one on a thread of its own.
    """
    if platform.system() != "Windows":
        return
    import ctypes

    library: Any = ctypes  # the parts for Windows are there on Windows alone

    def handler(event: int) -> bool:
        if event == 0 and not also_ctrl_c:  # CTRL_C_EVENT, which Python hands on
            return False
        close()
        os._exit(0)

    _kept_alive.append(library.WINFUNCTYPE(library.c_int, library.c_ulong)(handler))
    library.windll.kernel32.SetConsoleCtrlHandler(_kept_alive[-1], True)


#: Windows holds no reference to the function it was given.
_kept_alive: list[Any] = []


def _delete_data(folder: Path) -> int:
    """Delete everything the program keeps. The uninstaller asks for it, when the person agrees."""
    try:
        ChatApi.forget_data(folder, storage.vault_for(folder))
    except ChatError as exc:
        _say(f"The data could not be deleted ({exc.word}). Close PolAnon and try again.")
        return 1
    _say("The conversations, the settings and the keys of PolAnon were deleted.")
    return 0


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the app until its window is closed, or until Ctrl+C where there is none."""
    options = _parser().parse_args(arguments)
    _connections.watch()
    if options.self_test:
        from polanon_desktop import self_test

        return self_test.run()

    folder = (options.data_dir or storage.usual_folder()).absolute()
    if options.delete_data:
        return _delete_data(folder)

    language = options.lang or storage.Settings(folder).get("language", "")
    if language not in ("pl", "en"):
        language = _language.of_system()
    stop = threading.Event()

    def on_signal(number: int, frame: Any) -> None:
        stop.set()

    with Server(language=language, data=folder, vault=storage.vault_for(folder)) as server:
        # However the program ends, the files of the case go with it.
        atexit.register(server.close)
        windowed = not (options.no_window or options.browser) and window.available()
        _when_the_console_ends(server.close, also_ctrl_c=windowed)
        if options.no_window:
            signal.signal(signal.SIGINT, on_signal)
            signal.signal(signal.SIGTERM, on_signal)
            _say(server.url)
            _wait_for_a_signal(stop)
            return 0
        if windowed:
            # A signal ends the wait below only; while the window is open, it closes the program.
            signal.signal(signal.SIGTERM, lambda number, frame: sys.exit(0))
            if window.show(server.url):
                return 0
        signal.signal(signal.SIGINT, on_signal)
        signal.signal(signal.SIGTERM, on_signal)
        window.show_in_browser(server.browser_url())
        _say(
            "PolAnon działa w przeglądarce. Ctrl+C kończy pracę i usuwa pliki."
            if language == "pl"
            else "PolAnon is open in your browser. Ctrl+C stops it and deletes the files."
        )
        _wait_for_a_signal(stop)
    return 0


if __name__ == "__main__":
    sys.exit(main())
