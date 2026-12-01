from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from weakref import WeakValueDictionary

from connector.local import checkpoints

METHODS = {
    "checkpoint." + action
    for action in [
        "create",
        "begin_review",
        "preflight",
        "list",
        "get",
        "rename",
        "delete",
        "restore",
        "fork",
        "notification.claim",
        "notification.finish",
        "operation",
    ]
}
_LOCKS = WeakValueDictionary()


@asynccontextmanager
async def session_operation(session_id):
    lock = _LOCKS.setdefault(session_id, asyncio.Lock())
    async with lock:
        yield


async def dispatch(runtime, method, params):
    action = method.removeprefix("checkpoint.")
    if action in {"create", "restore", "fork", "delete", "preflight"}:
        state = await runtime.get_session_state(
            params["sessionId"], params.get("externalSessionId")
        )
        if state is None or state.status != "idle":
            raise ValueError("请等待本轮结束并在会话空闲后操作检查点")
    task = asyncio.create_task(asyncio.to_thread(checkpoints.dispatch, action, params))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        # Do not unlock a workspace while its filesystem thread is still restoring files.
        await task
        raise
