from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from starlette.requests import HTTPConnection

from agent_server.core.session_quota import quota_deadline, recheck_window_usable
from agent_server.deps import current_user_id, get_session_run_service
from agent_server.services.session_run import SessionRunService

router = APIRouter(prefix="/sessions", tags=["sessions"])


async def owned(conn, session_id, user_id):
    try:
        return await conn.app.state.store.get_session(session_id, user_id=user_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="session not found") from None


async def cached_usage_recheck(conn, session, quota, run_service, user_id):
    interrupted = quota_deadline(quota.get("interruptedAt"))
    if interrupted is None:
        return quota
    usage = await conn.app.state.account_usage_service.snapshot(user_id)
    server_time = quota_deadline(usage.server_time)
    if server_time is None:
        return quota
    snapshot = next(
        (
            s
            for s in usage.snapshots
            if s.account_key == quota.get("accountKey")
            and any(
                b.connector_id == session.connectorId
                and b.runtime_id == session.runtimeId
                for b in s.bindings
            )
        ),
        None,
    )
    if (
        not snapshot
        or snapshot.stale
        or not snapshot.fetched_at
        or snapshot.fetched_at <= interrupted
        or not snapshot.windows
    ):
        return quota
    if all(
        w.remaining_percent > 0
        and w.resets_at is not None
        and w.resets_at.tzinfo is not None
        and w.resets_at > server_time
        for w in snapshot.windows
    ) and (
        snapshot.runtime != "claude_code"
        or all(
            recheck_window_usable(w, interrupted, server_time) for w in snapshot.windows
        )
    ):
        result = await run_service.finish_quota(session.id, expected=quota)
        await conn.app.state.session_runtime_state_cache.discard(session.id)
        return result
    if quota_deadline(quota.get("resetsAt")) is None:
        return await conn.app.state.store.record_session_quota(
            session,
            notice_id=quota.get("noticeId"),
            episode=quota.get("episode"),
            expected=quota,
        )
    return quota


async def recovery_response(conn, session, quota):
    pending = False
    if quota and quota.get("state") in {"ready", "stopped", "resumed"}:
        from agent_server.api.sessions import read_session_notices_from_connector

        try:
            await read_session_notices_from_connector(
                conn.app.state.rpc,
                session.model_copy(update={"quotaLimit": quota}),
                require_recovery=True,
            )
        except HTTPException:
            pending = True
    return {"quotaLimit": {**quota, "recoveryPending": pending} if quota else None}


@router.get("/{session_id}/quota")
async def quota_state(
    session_id: str,
    conn: HTTPConnection,
    user_id: Annotated[str, Depends(current_user_id)],
    run_service: Annotated[SessionRunService, Depends(get_session_run_service)],
):
    session = await owned(conn, session_id, user_id)
    quota = session.quotaLimit
    if quota and quota.get("state") == "ready":
        quota = await run_service.finish_quota(session_id, expected=quota)
    deadline = quota_deadline(quota.get("resetsAt")) if quota else None
    if quota and quota.get("state") == "limited" and (
        deadline is None or deadline <= datetime.now(UTC)
    ):
        quota = await cached_usage_recheck(conn, session, quota, run_service, user_id)
    return await recovery_response(conn, session, quota)


@router.post("/{session_id}/quota/recheck")
async def recheck_quota(
    session_id: str,
    conn: HTTPConnection,
    user_id: Annotated[str, Depends(current_user_id)],
    run_service: Annotated[SessionRunService, Depends(get_session_run_service)],
):
    session = await owned(conn, session_id, user_id)
    quota = session.quotaLimit
    if quota and quota.get("state") == "ready":
        quota = await run_service.finish_quota(session_id, expected=quota)
    if quota and quota.get("state") == "limited":
        await conn.app.state.account_usage_service.refresh(user_id)
        quota = await cached_usage_recheck(conn, session, quota, run_service, user_id)
    return await recovery_response(conn, session, quota)
