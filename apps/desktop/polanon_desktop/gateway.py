"""The gateway for other tools: ``polanon.gateway``, run inside the app while the person wants it.

Claude Code, or any tool that speaks as OpenAI or Anthropic do, is pointed at an address of this
computer. What it sends is masked there and goes on to one AI the person connected in the app, and
the answer comes back with the real data.

It is off until it is switched on, and off again once the app closes. It listens on 127.0.0.1 alone
and answers nobody without its key, which is random and kept where the keys of the AIs are. The key
of the AI is added on the way out: no tool gets it, and neither does the page. ``polanon.gateway``
refuses every call that a web page makes.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import secrets
import socket
import sys
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
import uvicorn
from polanon.gateway.app import Gateway, GatewayConfig

from polanon_desktop import _connections
from polanon_desktop import provider as ai
from polanon_desktop.accounts import Accounts
from polanon_desktop.chat import ChatError
from polanon_desktop.session import Engine
from polanon_desktop.storage import Settings
from polanon_desktop.vault import Vault, VaultError

logger = logging.getLogger(__name__)

#: The port it takes unless another program has it. The one it got is remembered, because it is
#: written into the settings of the tools.
USUAL_PORT = 8788
#: The name of its key in the credential store.
_KEY = "gateway-key"
#: Seconds for the server to start, for answers under way when it stops, and for the whole stop.
_START_SECONDS = 15.0
_FINISH_SECONDS = 1
_STOP_SECONDS = 6.0
#: Threads that mask and look names up. The gateway masks one call at a time.
_THREADS = 4


class _Counted:
    """The gateway, counting the calls it answers. Nothing of a call is looked at or kept."""

    def __init__(self, app: Gateway) -> None:
        self.app = app
        self.answered = 0
        self.failed = 0

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return

        async def counting(message: Any) -> None:
            if message["type"] == "http.response.start":
                if message["status"] < 400:
                    self.answered += 1
                else:
                    self.failed += 1
            await send(message)

        await self.app(scope, receive, counting)


def _listen(port: int) -> socket.socket:
    """Take a port of 127.0.0.1, for this program alone."""
    taken = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform == "win32":
            taken.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            taken.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        taken.bind(("127.0.0.1", port))
    except OSError:
        taken.close()
        raise
    return taken


class _Running:
    """One gateway that runs, in a thread with an event loop of its own."""

    def __init__(
        self, engine: Engine, to: ai.Connection, key: str, language: str, taken: socket.socket
    ) -> None:
        self.provider = to.provider.id
        self.port: int = taken.getsockname()[1]
        self._to = to
        self._socket = taken
        config = GatewayConfig(
            upstream=to.at.text, upstream_key=to.key or None, gateway_key=key, instructions=language
        )
        # A transport of its own leaves the proxies of the system out, and no redirect is followed.
        transport = httpx.AsyncHTTPTransport(
            verify=ai.trusted() if to.at.secure else True, trust_env=False
        )
        self._gateway = Gateway(engine.anonymizer((), ()), config, transport=transport)
        self.counted = _Counted(self._gateway)
        self._server = uvicorn.Server(
            uvicorn.Config(
                self.counted,
                # The loop and the protocols are named, so that none is picked by what is installed.
                loop="asyncio",
                http="h11",
                ws="none",
                lifespan="off",
                # Nothing of a call is logged: its address may hold a key.
                log_config=None,
                access_log=False,
                proxy_headers=False,
                server_header=False,
                timeout_graceful_shutdown=_FINISH_SECONDS,
            )
        )
        self._thread = threading.Thread(target=self._run, daemon=True, name="polanon-gateway")

    def start(self) -> bool:
        """Start to serve, and return whether it does."""
        self._thread.start()
        pause = threading.Event()
        for _ in range(int(_START_SECONDS / 0.02)):
            if self._server.started or not self._thread.is_alive():
                break
            pause.wait(0.02)
        return self.alive

    @property
    def alive(self) -> bool:
        return self._server.started and self._thread.is_alive()

    def stop(self) -> None:
        """Take no more calls, and break off those that do not end at once."""
        self._server.should_exit = True
        self._thread.join(_STOP_SECONDS)

    def _run(self) -> None:
        place = (self._to.at.host, self._to.at.port)
        try:
            # This thread and its helpers may reach the one AI, and no other computer.
            with _connections.expected(*place):
                asyncio.run(self._serve(place))
        except Exception as exc:
            logger.warning("the gateway stopped (%s)", type(exc).__name__)
        finally:
            self._socket.close()

    async def _serve(self, place: tuple[str, int]) -> None:
        helpers = ThreadPoolExecutor(_THREADS, initializer=_connections.allow, initargs=place)
        asyncio.get_running_loop().set_default_executor(helpers)
        try:
            await self._server.serve(sockets=[self._socket])
        finally:
            await self._gateway.aclose()


class ToolsGateway:
    """The switch of the gateway, and what the page shows of it."""

    def __init__(
        self, settings: Settings, vault: Vault, accounts: Accounts, engine: Callable[[], Engine]
    ) -> None:
        """Start switched off. `engine` gives the engine, or refuses while it loads."""
        self._settings = settings
        self._vault = vault
        self._accounts = accounts
        self._engine = engine
        self._lock = threading.RLock()
        self._running: _Running | None = None
        self._language = "pl"
        self._moved = 0
        self._closed = False

    def view(self) -> dict[str, Any]:
        """Whether it runs, where, and what a tool needs. Nothing of the key of the AI."""
        with self._lock:
            running = self._running
            on = running is not None and running.alive
            return {
                "on": on,
                "provider": running.provider if running and on else self._last(),
                "port": running.port if running and on else self._port(),
                "key": self._key(),
                "keeps_key": self._vault.lasting,
                "answered": running.counted.answered if running and on else 0,
                "failed": running.counted.failed if running and on else 0,
                # The port it had before, when another program took that.
                "moved": self._moved if on else 0,
            }

    def _last(self) -> str:
        return str(self._settings.get("gateway_provider", ""))

    def _port(self) -> int:
        port = self._settings.get("gateway_port", USUAL_PORT)
        return port if 1024 <= port <= 65535 else USUAL_PORT

    def _key(self) -> str:
        try:
            return self._vault.get(_KEY) or ""
        except VaultError:
            raise ChatError(500, "store") from None

    def _new_key(self) -> str:
        key = f"polanon-{secrets.token_urlsafe(32)}"
        try:
            self._vault.set(_KEY, key)
        except VaultError:
            raise ChatError(500, "store") from None
        return key

    def start(self, provider: str, language: str) -> None:
        """Serve the tools with an AI that is connected. One that runs already is replaced.

        Raises:
            ChatError: when the AI is not connected, PolAnon still loads, or nothing could start.
        """
        with self._lock:
            if self._closed:
                raise ChatError(503, "closed")
            to, engine = self._accounts.saved(provider), self._engine()
            key = self._key() or self._new_key()
            self.stop()
            wanted = self._port()
            try:
                taken = _listen(wanted)
            except OSError:
                taken = self._any_port()
            running = None
            try:
                running = _Running(engine, to, key, language, taken)
                works = running.start()
            except Exception as exc:
                logger.warning("the gateway did not start (%s)", type(exc).__name__)
                works = False
            if running is None or not works:
                if running is not None:
                    running.stop()
                taken.close()
                raise ChatError(500, "gateway")
            self._running, self._language = running, language
            self._moved = wanted if running.port != wanted else 0
            # What cannot be written down is only asked for again the next time.
            with contextlib.suppress(OSError):
                self._settings.set("gateway_provider", provider)
                self._settings.set("gateway_port", running.port)

    @staticmethod
    def _any_port() -> socket.socket:
        try:
            return _listen(0)
        except OSError:
            raise ChatError(500, "gateway") from None

    def stop(self) -> None:
        """Switch it off. One that is off stays so."""
        with self._lock:
            running, self._running = self._running, None
            if running is not None:
                running.stop()

    def change_key(self) -> None:
        """Make a new key. The one before opens nothing from then on."""
        with self._lock:
            self._new_key()
            self._again()

    def account_changed(self, provider: str) -> None:
        """Go on with the new key of an AI, or stop when it was disconnected."""
        with self._lock:
            if self._running is not None and self._running.provider == provider:
                self._again()

    def _again(self) -> None:
        running = self._running
        if running is None:
            return
        self.stop()
        try:
            self.start(running.provider, self._language)
        except ChatError as exc:
            if exc.word != "not_connected":
                raise

    def forget(self) -> None:
        """Switch it off and delete its key."""
        with self._lock:
            self.stop()
            try:
                self._vault.delete(_KEY)
            except VaultError:
                raise ChatError(500, "store") from None

    def close(self) -> None:
        """Switch it off for good: the app closes."""
        with self._lock:
            self._closed = True
            self.stop()
