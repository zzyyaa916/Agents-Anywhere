"""Bound identity reads without using the SDK's unbounded default-pool wait."""

import asyncio
import queue
import threading
import time
import uuid

# One worker per transport, eight globally; callers also have finite admission.
_workers = threading.BoundedSemaphore(8)
_callers = threading.BoundedSemaphore(64)
_state_lock = threading.Lock()
_waiting = set()


def _wake(loop, event):
    try:
        loop.call_soon_threadsafe(event.set)
    except RuntimeError:
        pass  # The caller already shut down its event loop.


def _release_worker(transport_worker):
    with _state_lock:
        transport_worker.release()
        _workers.release()
        waiting = tuple(_waiting)
    for loop, event in waiting:
        _wake(loop, event)


async def _acquire_worker(transport_worker, deadline):
    # Polling every millisecond can cost a full scheduler tick per waiter on
    # Windows. Register atomically with the claim and wake on actual release.
    event = asyncio.Event()
    signal = (asyncio.get_running_loop(), event)
    try:
        while time.monotonic() < deadline:
            with _state_lock:
                if transport_worker.acquire(blocking=False):
                    if _workers.acquire(blocking=False):
                        return True
                    transport_worker.release()
                event.clear()
                _waiting.add(signal)
            await asyncio.wait_for(event.wait(), max(0, deadline - time.monotonic()))
    except TimeoutError:
        return False
    finally:
        with _state_lock:
            _waiting.discard(signal)
    return False


async def read_account(low, response_model, timeout):
    return await bounded_query(low, response_model, timeout, "account/read", {"refreshToken": False})


async def bounded_query(low, response_model, timeout, method, params):
    sync = getattr(low, "_sync", None)
    router = getattr(sync, "_router", None)
    if not all(callable(fn) for fn in (
        getattr(sync, "_write_message", None),
        getattr(router, "create_response_waiter", None),
        getattr(router, "discard_response_waiter", None),
    )) or timeout <= 0:
        return None

    deadline = time.monotonic() + timeout
    with _state_lock:
        slots = getattr(sync, "_aa_account_query_slots", None)
        if slots is None:
            slots = (threading.BoundedSemaphore(1), threading.BoundedSemaphore(16))
            sync._aa_account_query_slots = slots
    transport_worker, transport_callers = slots
    if not _callers.acquire(blocking=False):
        return None
    if not transport_callers.acquire(blocking=False):
        _callers.release()
        return None

    request_id = str(uuid.uuid4())
    cancelled = threading.Event()
    loop = asyncio.get_running_loop()
    ready = asyncio.Event()
    output = queue.Queue(maxsize=1)

    def query():
        try:
            waiter = router.create_response_waiter(request_id)
            if cancelled.is_set():
                return
            sync._write_message({
                "id": request_id, "method": method, "params": params,
            })
            while not cancelled.is_set():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                try:
                    output.put_nowait(waiter.get(timeout=min(remaining, 0.01)))
                    return
                except queue.Empty:
                    continue
        except Exception as exc:  # noqa: BLE001 -- a failed identity read never stops dispatch.
            output.put_nowait(exc)
        finally:
            try:
                router.discard_response_waiter(request_id)
            finally:
                _release_worker(transport_worker)
                _wake(loop, ready)

    try:
        # Each admitted caller gets a fresh RPC; never share a sample taken before it arrived.
        if not await _acquire_worker(transport_worker, deadline):
            return None
        try:
            worker = threading.Thread(target=query, name="codex-account-query", daemon=True)
            worker.start()
        except BaseException:
            _release_worker(transport_worker)
            raise
        try:
            await asyncio.wait_for(ready.wait(), max(0, deadline - time.monotonic()))
            # A thread-safe wake can reach the loop before the worker has
            # returned from it. Yield through that final handoff only.
            while worker.is_alive() and time.monotonic() < deadline:
                await asyncio.sleep(0)
            result = output.get_nowait()
        except (TimeoutError, queue.Empty):
            return None
        if time.monotonic() > deadline or not isinstance(result, dict):
            return None
        return response_model.model_validate(result)
    finally:
        cancelled.set()
        try:
            router.discard_response_waiter(request_id)
        finally:
            transport_callers.release()
            _callers.release()
