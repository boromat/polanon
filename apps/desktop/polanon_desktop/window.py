"""What shows the page: a window of the system's own web view, or the default browser."""

from __future__ import annotations

import importlib.util
import logging
import webbrowser

logger = logging.getLogger(__name__)

TITLE = "PolAnon"


def available() -> bool:
    """Whether pywebview, the optional extra ``window``, is installed."""
    return importlib.util.find_spec("webview") is not None


def show(url: str) -> bool:
    """Open the window and wait until it is closed. False when this system cannot show one."""
    try:
        import webview

        # Without it the web view drops a download without a word; with it, it asks where to save.
        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.create_window(
            TITLE, url, width=1080, height=900, min_size=(400, 560), text_select=True
        )
        # Private: no cookies, no storage and no cache are left behind.
        webview.start(private_mode=True)
    except Exception as exc:
        # The message is left out: the address in it holds the secrets of the run.
        logger.warning("the window could not be opened (%s)", type(exc).__name__)
        return False
    return True


def show_in_browser(url: str) -> bool:
    """Open the page in the default browser.

    The address becomes an argument of the browser's process, where other programs of this computer
    can read it: give it :meth:`~polanon_desktop.server.Server.browser_url`, never ``url``.
    """
    return webbrowser.open(url)
