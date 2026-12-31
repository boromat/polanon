"""R69: the pool of masking processes at its edges, without starting one, and httpx's log."""

import asyncio
import logging

import pytest

httpx = pytest.importorskip("httpx")

from polanon.gateway import app, workers  # noqa: E402
from polanon.gateway.payloads import MessagesStream  # noqa: E402
from polanon.gateway.workers import MaskingPool  # noqa: E402


class _Executor:
    def __init__(self):
        self.stopped = False

    def shutdown(self, *, wait, cancel_futures):
        self.stopped = True


class _Worker:
    """Stands in for a process: the pool asks it only for its executor when it replaces it."""

    def __init__(self, build):
        self.executor = _Executor()


@pytest.fixture
def pool(monkeypatch):
    monkeypatch.setattr(workers, "_Worker", _Worker)
    return MaskingPool(lambda: None, 2)


def test_a_process_that_stopped_is_replaced_once_and_only_in_its_own_place(pool):
    first, second = pool._running()
    pool._replace(0, first)
    replacement = pool._running()[0]
    assert replacement is not first
    assert first.executor.stopped
    # Another call that met the same stopped process: the new one is not thrown away.
    pool._replace(0, first)
    assert pool._running() == [replacement, second]
    assert not replacement.executor.stopped


def test_no_process_is_started_in_a_pool_that_is_closed(pool, monkeypatch):
    """A process started then would hold a model in memory with nothing left to stop it."""
    first, _ = pool._running()
    pool.close()
    monkeypatch.setattr(workers, "_Worker", lambda build: pytest.fail("a process was started"))
    pool._replace(0, first)
    assert pool._slots is None


async def _all_taken(pool):
    return [await pool._take() for _ in range(pool.workers)]


async def test_a_call_given_up_while_it_waits_is_passed_over(pool):
    first, _ = await _all_taken(pool)
    gone, waiting = (asyncio.create_task(pool._take()) for _ in range(2))
    await asyncio.sleep(0)
    gone.cancel()
    await asyncio.gather(gone, return_exceptions=True)
    pool._give(first)
    assert await asyncio.wait_for(waiting, 5) == first


async def test_a_process_given_to_a_call_that_is_gone_goes_back_to_the_others(pool):
    """Lost, it would leave the gateway with one process fewer until it is started again."""
    first, second = await _all_taken(pool)
    gone = asyncio.create_task(pool._take())
    await asyncio.sleep(0)
    pool._give(first)
    gone.cancel()
    await asyncio.gather(gone, return_exceptions=True)
    assert gone.cancelled()
    assert list(pool._free) == [first]
    pool._give(second)
    assert sorted(await _all_taken(pool)) == [0, 1]


@pytest.mark.parametrize(("serving", "logged"), [(True, ""), (False, "?key=tajny")])
def test_only_the_address_of_a_gateway_s_own_call_loses_its_parameters_in_the_log(serving, logged):
    url = httpx.URL("https://provider.test/v1/models?key=tajny")
    record = logging.LogRecord("httpx", logging.INFO, "", 0, "%s %s", ("GET", url), None)
    held = app._serving.set(serving)
    try:
        assert app._without_parameters(record)
    finally:
        app._serving.reset(held)
    assert record.getMessage() == f"GET https://provider.test/v1/models{logged}"


async def test_a_client_is_gone_only_when_the_server_says_so():
    told = iter([{"type": "http.request"}, {"type": "http.request"}, {"type": "http.disconnect"}])

    async def receive():
        return next(told)

    await app._disconnected(receive)
    assert next(told, None) is None


def test_a_text_held_back_waits_for_the_end_of_its_own_block():
    """Sent with the next event of any kind, half of a token would reach the user as it is."""
    stream = MessagesStream({"<EMAIL_1>": "jan.testowy@example.com"})
    where = {"type": "content_block_delta", "index": 0}
    stop = {"type": "content_block_stop", "index": 0}
    stream.events({**where, "delta": {"type": "text_delta", "text": "o <EMA"}})
    ping, other = {"type": "ping", "index": 0}, {"type": "content_block_stop", "index": 1}
    assert stream.events(ping) == [ping]
    assert stream.events(other) == [other]
    rest = {**where, "delta": {"type": "text_delta", "text": "IL_1> dziś <EMA"}}
    [told] = stream.events(rest)
    assert told["delta"]["text"] == "jan.testowy@example.com dziś "
    assert stream.events(stop) == [{**where, "delta": {"type": "text_delta", "text": "<EMA"}}, stop]
