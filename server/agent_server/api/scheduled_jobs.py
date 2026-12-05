from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from starlette.requests import HTTPConnection

from agent_server.core.scheduled_jobs import JobCreate, JobUpdate
from agent_server.deps import get_session_run_service
from agent_server.services.scheduled_jobs import ScheduledJobsService

router = APIRouter(prefix="/scheduled-jobs", tags=["scheduled-jobs"])


async def user_credential(conn: HTTPConnection):
    import base64
    import binascii
    import json

    from agent_server.deps import user_id_from_authorization

    try:
        authorization = conn.headers.get("authorization")
        user = user_id_from_authorization(authorization)
        header, payload, _ = authorization[7:].split(".")

        def decode(part):
            return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))

        if decode(header) != {"alg": "HS256", "typ": "JWT"} or set(decode(payload)) != {
            "sub",
            "exp",
        }:
            raise ValueError("Not a user access credential")
        return user
    except (ValueError, UnicodeError, binascii.Error, TypeError, AttributeError):
        raise HTTPException(401, "User credential required") from None


User = Annotated[str, Depends(user_credential)]


def service(conn: HTTPConnection):
    if getattr(conn.app.state, "scheduled_jobs_factory", None):
        return conn.app.state.scheduled_jobs_factory()
    state = conn.app.state

    async def confirm(session, item):
        # Consume the closed recovery-confirmation API when the already-delivered
        # recovery/auto-resume components are installed together.
        try:
            from agent_server.api.auto_resume import service as resume_service
        except ImportError:
            item["error"] = "等待安装已交付的恢复确认组件"
            return False
        recovery = resume_service(conn)
        if session.runtime == "dsh":
            if recovery.balance is None or recovery.confirm_balance is None:
                item["error"] = "等待余额恢复确认组件"
                return False
            value = await recovery.balance.get(
                session.connectorId,
                session.runtimeId,
                user_id=(await state.store.get_connector(session.connectorId)).userId,
                force=True,
                session_id=session.id,
                external_session_id=session.externalSessionId,
            )
            previous = item.get("balanceAccountKey")
            account = value.get("accountKey")
            if previous and previous != account:
                item["error"] = "余额账号已变化，等待用户核查"
                return False
            if account:
                item["balanceAccountKey"] = account
            return (
                value.get("status") == "available"
                and bool(value.get("accountKey"))
                and await recovery.confirm_balance(session)
            )
        quota = session.quotaLimit
        if not quota:
            return False
        user_id = (await state.store.get_connector(session.connectorId)).userId
        available = (
            quota.get("state") in {"ready", "resumed"}
            or await recovery.fresh_usage(session, quota, user_id) is True
        )
        return bool(available and await recovery.confirm(session, quota))

    return ScheduledJobsService(
        state.store,
        state.rpc,
        get_session_run_service(conn),
        state.timeline_broker.publish,
        confirm_recovery=confirm,
    )


Service = Annotated[ScheduledJobsService, Depends(service)]


async def invoke(action):
    try:
        return await action
    except KeyError:
        raise HTTPException(404, "Target or job not found") from None
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@router.get("")
async def list_jobs(user: User, svc: Service):
    return {"jobs": await svc.store.list_scheduled_jobs(user)}


@router.post("")
async def create(payload: JobCreate, user: User, svc: Service):
    return await invoke(svc.create(payload, user))


@router.patch("/{identifier}")
async def update_job(identifier: str, payload: JobUpdate, user: User, svc: Service):
    await invoke(
        svc.store.update_scheduled_job(identifier, user, enabled=payload.enabled)
    )
    return {"ok": True}


@router.put("/{identifier}")
async def replace_job(identifier: str, payload: JobCreate, user: User, svc: Service):
    return await invoke(svc.replace(identifier, payload, user))


@router.post("/{identifier}/run")
async def run_job(identifier: str, user: User, svc: Service):
    return await invoke(svc.run_now(identifier, user))


@router.delete("/{identifier}")
async def delete_job(identifier: str, user: User, svc: Service):
    await invoke(svc.store.update_scheduled_job(identifier, user, deleted=True))
    return {"ok": True}


@router.post("/{identifier}/occurrences/{occurrence}/retry")
async def retry(identifier: str, occurrence: str, user: User, svc: Service):
    await invoke(
        svc.store.retry_scheduled_occurrence(identifier, occurrence, user, svc.clock())
    )
    return {"ok": True}
