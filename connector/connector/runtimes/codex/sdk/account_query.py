"""Bound identity reads without using the SDK's unbounded default-pool wait."""

import asyncio
import queue
import threading
import time
import uuid

# No queue, and at most one identity worker across all runtime generations.
# A stuck transport write must not accumulate workers after reconnects.
_slot = threading.BoundedSemaphore(1)


async def read_account(low, response_model, timeout):
    sync = getattr(low, "_sync", None)
    router = getattr(sync, "_router", None)
    if not all(callable(fn) for fn in (
        getattr(sync, "_write_message", None),
        getattr(router, "create_response_waiter", None),
        getattr(router, "discard_response_waiter", None),
    )) or timeout <= 0 or not _slot.acquire(blocking=False):
        return None

    deadline = time.monotonic() + timeout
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
            router.discard_response_waiter(request_id)
            _slot.release()

    worker = threading.Thread(target=query, name="codex-account-query", daemon=True)
    try:
        worker.start()
    except BaseException:
        _slot.release()
        raise
    try:
        while time.monotonic() < deadline:
            try:
                result = output.get_nowait()
            except queue.Empty:
                await asyncio.sleep(min(0.001, max(0, deadline - time.monotonic())))
                continue
            if isinstance(result, BaseException):
                return None
            return response_model.model_validate(result)
        return None
    finally:
        cancelled.set()
        router.discard_response_waiter(request_id)
