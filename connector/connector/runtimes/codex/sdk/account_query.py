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


async def read_account(low, response_model, timeout):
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
    output = queue.Queue(maxsize=1)

    def query():
        try:
            waiter = router.create_response_waiter(request_id)
            if cancelled.is_set():
                return
            sync._write_message({
                "id": request_id, "method": "account/read",
                "params": {"refreshToken": False},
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
                transport_worker.release()
                _workers.release()

    try:
        # Each admitted caller gets a fresh RPC; never share a sample taken before it arrived.
        while time.monotonic() < deadline:
            if transport_worker.acquire(blocking=False):
                if _workers.acquire(blocking=False):
                    break
                transport_worker.release()
            await asyncio.sleep(min(0.001, max(0, deadline - time.monotonic())))
        else:
            return None
        try:
            worker = threading.Thread(target=query, name="codex-account-query", daemon=True)
            worker.start()
        except BaseException:
            transport_worker.release()
            _workers.release()
            raise
        while time.monotonic() < deadline:
            try:
                result = output.get_nowait()
            except queue.Empty:
                await asyncio.sleep(min(0.001, max(0, deadline - time.monotonic())))
                continue
            if isinstance(result, BaseException) or not isinstance(result, dict):
                return None
            return response_model.model_validate(result)
        return None
    finally:
        cancelled.set()
        try:
            router.discard_response_waiter(request_id)
        finally:
            transport_callers.release()
            _callers.release()
