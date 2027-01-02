import inspect
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from starlette.requests import HTTPConnection

from agent_server.core.auto_resume import QueueSync, Settings
from agent_server.deps import current_user_id, get_session_run_service
from agent_server.services.auto_resume.service import AutoResumeService

router = APIRouter(prefix="/sessions/{session_id}/auto-resume", tags=["sessions"])


def service(conn: HTTPConnection):
    from agent_server.api.sessions import read_session_notices_from_connector
    from agent_server.core import session_quota

    state = conn.app.state
    runs = get_session_run_service(conn)
    available = (
        callable(getattr(session_quota, "quota_recovery_directive", None))
        and "require_recovery"
        in inspect.signature(read_session_notices_from_connector).parameters
    )

    async def confirm(session, quota):
        if not available:
            return False
        current = await state.store.get_session(session.id)
        if current.quotaLimit != quota:
            return False
        ready = await runs.finish_quota(session.id, expected=quota)
        if not ready or ready.get("state") != "ready":
            return False
        await state.session_runtime_state_cache.discard(session.id)
        try:
            notices = await read_session_notices_from_connector(
                state.rpc,
                current.model_copy(update={"quotaLimit": ready}),
                require_recovery=True,
            )
        except HTTPException:
            return False
        return not any(
            n.status
            in {"open", "responding", "failed", "response_accepted", "resolving"}
            and n.blocking is not None
            for n in notices
        )

    async def confirm_balance(session):
        current = await state.store.get_session(session.id)
        if (
            current.runtime != "dsh"
            or current.externalSessionId != session.externalSessionId
        ):
            return False
        status = await runs._read_runtime_status(current, resume_probe=True)
        if status not in {"idle", "error"}:
            return False
        try:
            notices = await read_session_notices_from_connector(state.rpc, current)
        except HTTPException:
            return False
        return not any(
            n.blocking is not None
            and n.status
            in {"open", "responding", "failed", "response_accepted", "resolving"}
            for n in notices
        )

    worker = getattr(state, "auto_resume_task", None)
    return AutoResumeService(
        state.store,
        state.rpc,
        runs,
        state.account_usage_service,
        confirm,
        available=available,
        worker_running=worker is not None and not worker.done(),
        balance=getattr(state, "dsh_balance_service", None),
        confirm_balance=confirm_balance,
        publish=state.timeline_broker.publish,
    )


Service = Annotated[AutoResumeService, Depends(service)]
User = Annotated[str, Depends(current_user_id)]


async def own(svc, session_id, user_id):
    try:
        return await svc.store.get_session(session_id, user_id=user_id)
    except KeyError:
        raise HTTPException(404, "session not found") from None


@router.get("")
async def read(session_id: str, svc: Service, user_id: User):
    await own(svc, session_id, user_id)
    return await svc.view(session_id, user_id=user_id)


@router.patch("")
async def configure(session_id: str, payload: Settings, svc: Service, user_id: User):
    await own(svc, session_id, user_id)
    await svc.store.cancel_auto_resume(session_id, enabled=payload.enabled)
    return await svc.view(session_id, user_id=user_id)


@router.put("/queue")
async def queue(session_id: str, payload: QueueSync, svc: Service, user_id: User):
    session = await own(svc, session_id, user_id)
    if session.archived or not session.takeover:
        raise HTTPException(409, "session is not writable")
    try:
        await svc.store.sync_resume_queue(session_id, payload)
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return await svc.view(session_id, user_id=user_id)
