"""Use the real SDK response router; never access a supplier or production card."""

import asyncio
import threading
from types import SimpleNamespace

import pytest
from openai_codex.client import MessageRouter

from connector.runtimes.codex.account_activity import AccountReply
from connector.runtimes.codex.sdk.account_query import read_account


class Transport:
    def __init__(self):
        self._router = MessageRouter()
        self.writes = []
        self.reply = True

    def _write_message(self, message):
        self.writes.append(message)
        if self.reply:
            self.respond(message["id"])

    def respond(self, request_id):
        self._router.route_response({
            "id": request_id,
            "result": {"account": {"type": "chatgpt", "email": "test@example.invalid"}},
        })

    async def read(self, timeout=0.05):
        return await read_account(SimpleNamespace(_sync=self), AccountReply, timeout)


async def workers_released():
    for _ in range(100):
        if not any(t.name == "codex-account-query" for t in threading.enumerate()):
            return
        await asyncio.sleep(0.002)
    pytest.fail("identity worker did not release")


@pytest.mark.anyio
async def test_normal_timeout_late_reply_and_recovery():
    transport = Transport()
    assert (await transport.read()).account["email"] == "test@example.invalid"
    transport.reply = False
    assert await transport.read(timeout=0.01) is None
    await workers_released()
    assert transport._router._response_waiters == {}
    transport.respond(transport.writes[-1]["id"])
    assert transport._router._response_waiters == {}
    transport.reply = True
    assert (await transport.read()).account["type"] == "chatgpt"
    await workers_released()


@pytest.mark.anyio
async def test_100_concurrent_sessions_bounded_admission_and_no_default_executor_use(monkeypatch, tmp_path):
    transport = Transport()
    transport.reply = False
    loop = asyncio.get_running_loop()
    original = loop.run_in_executor

    def forbidden(*args, **kwargs):
        raise AssertionError("identity used the default executor")

    monkeypatch.setattr(loop, "run_in_executor", forbidden)
    requests = [asyncio.create_task(transport.read(0.05)) for _ in range(100)]
    await asyncio.sleep(0.005)
    assert len(transport.writes) == 1
    assert sum(t.name == "codex-account-query" for t in threading.enumerate()) <= 1
    monkeypatch.setattr(loop, "run_in_executor", original)
    path = tmp_path / "file.txt"
    await asyncio.wait_for(asyncio.to_thread(path.write_text, "normal file operation"), 0.5)
    assert await asyncio.wait_for(asyncio.to_thread(path.read_text), 0.5) == "normal file operation"
    assert await asyncio.gather(*requests) == [None] * 100
    await workers_released()
    assert transport._router._response_waiters == {}


@pytest.mark.anyio
async def test_100_sequential_timeouts_do_not_accumulate_threads_or_waiters():
    transport = Transport()
    transport.reply = False
    for _ in range(100):
        assert await transport.read(0.002) is None
        assert sum(t.name == "codex-account-query" for t in threading.enumerate()) <= 1
        assert len(transport._router._response_waiters) <= 1
    await workers_released()
    assert transport._router._response_waiters == {}
    transport.reply = True
    assert await transport.read() is not None
    await workers_released()


@pytest.mark.anyio
async def test_cancel_on_task_end_releases_waiter_and_worker():
    transport = Transport()
    transport.reply = False
    task = asyncio.create_task(transport.read(60))
    await asyncio.sleep(0.005)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await workers_released()
    assert transport._router._response_waiters == {}


@pytest.mark.anyio
async def test_stuck_host_is_bounded_and_other_hosts_remain_usable():
    transport = Transport()
    entered = threading.Event()
    release = threading.Event()
    original = transport._write_message

    def blocked(message):
        entered.set()
        release.wait()
        original(message)

    transport._write_message = blocked
    try:
        assert await transport.read(0.01) is None
        assert entered.is_set()
        assert all(result is not None for result in await asyncio.gather(*(Transport().read(0.05) for _ in range(3))))
        assert sum(t.name == "codex-account-query" for t in threading.enumerate()) == 1
    finally:
        release.set()
        await workers_released()
    assert transport._router._response_waiters == {}
    assert await Transport().read() is not None
    await workers_released()


@pytest.mark.anyio
@pytest.mark.parametrize("failure", [RuntimeError("closed"), {"bad": "shape"}])
async def test_transport_errors_and_malformed_identity_release_resources(failure):
    transport = Transport()

    def write(message):
        if isinstance(failure, Exception):
            raise failure
        transport._router.route_response({"id": message["id"], "result": failure})

    transport._write_message = write
    result = await transport.read()
    assert result is None or result.account is None
    await workers_released()
    assert transport._router._response_waiters == {}


@pytest.mark.anyio
async def test_unknown_sdk_fails_closed_without_falling_back_to_unbounded_request():
    async def forbidden(*args, **kwargs):
        raise AssertionError("unsafe SDK fallback")

    assert await read_account(SimpleNamespace(request=forbidden), AccountReply, 0.01) is None


@pytest.mark.anyio
async def test_healthy_concurrent_queries_all_succeed_and_each_gets_a_fresh_response():
    import time

    transport = Transport()
    original = transport._write_message

    def slow(message):
        time.sleep(0.005)
        original(message)

    transport._write_message = slow
    results = await asyncio.gather(*(transport.read(0.05) for _ in range(5)))
    assert all(result is not None for result in results)
    assert len(transport.writes) == 5, "no shared or cached identity sample"
    assert len({message["id"] for message in transport.writes}) == 5
    await workers_released()
    assert transport._router._response_waiters == {}


@pytest.mark.anyio
async def test_multiple_blocked_hosts_cannot_exceed_global_worker_limit():
    transports = [Transport() for _ in range(100)]
    for transport in transports:
        transport.reply = False
    tasks = [asyncio.create_task(transport.read(0.03)) for transport in transports]
    await asyncio.sleep(0.005)
    assert sum(t.name == "codex-account-query" for t in threading.enumerate()) <= 8
    assert sum(len(transport._router._response_waiters) for transport in transports) <= 8
    assert await asyncio.gather(*tasks) == [None] * 100
    await workers_released()
    assert all(not transport._router._response_waiters for transport in transports)
    assert await Transport().read() is not None
    await workers_released()


@pytest.mark.anyio
async def test_cancelled_waiting_caller_does_not_send_or_receive_an_old_query():
    transport = Transport()
    transport.reply = False
    first = asyncio.create_task(transport.read(0.05))
    await asyncio.sleep(0.005)
    waiting = asyncio.create_task(transport.read(0.05))
    await asyncio.sleep(0.005)
    waiting.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiting
    assert await first is None
    await workers_released()
    assert len(transport.writes) == 1
    transport.respond(transport.writes[0]["id"])
    transport.reply = True
    assert await transport.read() is not None
    assert len(transport.writes) == 2
    await workers_released()


@pytest.mark.anyio
async def test_worker_creation_failure_releases_both_limits(monkeypatch):
    transport = Transport()
    original = threading.Thread

    def fail(*args, **kwargs):
        raise RuntimeError("synthetic thread creation failure")

    monkeypatch.setattr(threading, "Thread", fail)
    with pytest.raises(RuntimeError, match="synthetic thread creation failure"):
        await transport.read()
    monkeypatch.setattr(threading, "Thread", original)
    assert await transport.read() is not None
    await workers_released()
