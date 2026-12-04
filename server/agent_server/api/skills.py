from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from starlette.requests import HTTPConnection

from agent_server.core.skills import (
    ResolveSkill,
    SessionSkillSettings,
    SkillDefault,
    SkillInstall,
    resolve_skill,
)
from agent_server.deps import current_user_id
from agent_server.infra.connector_rpc import ConnectorOfflineError, ConnectorRpcError
from agent_server.services.skills import SkillsService

router = APIRouter(tags=["skills"])
User = Annotated[str, Depends(current_user_id)]


def service(conn: HTTPConnection):
    return SkillsService(conn.app.state.store, conn.app.state.rpc)


Service = Annotated[SkillsService, Depends(service)]


async def invoke(action):
    try:
        return await action
    except KeyError:
        raise HTTPException(404, "Skill target not found") from None
    except ValueError as error:
        raise HTTPException(409, str(error)) from None
    except (ConnectorOfflineError, ConnectorRpcError):
        raise HTTPException(
            409, "Device skill operation unavailable; refresh device capabilities"
        ) from None


@router.post("/skills/resolve")
async def resolve(payload: ResolveSkill, user: User):
    return resolve_skill(payload.text)


@router.get("/skills")
async def listing(connectorId: str, runtimeId: str, svc: Service, user: User):
    return await invoke(svc.listing(user, connectorId, runtimeId))


@router.post("/skills/install")
async def install(payload: SkillInstall, conn: HTTPConnection, svc: Service, user: User):
    result = await invoke(svc.install(user, payload))
    if result.get("status") == "installed":
        await conn.app.state.timeline_broker.publish_dashboard(user, {"type": "skills.changed", "connectorId": payload.connectorId, "action": "installed"})
    return result


@router.patch("/skills/{name}")
async def default(name: str, payload: SkillDefault, conn: HTTPConnection, svc: Service, user: User):
    result = await invoke(svc.default(user, name, payload))
    await conn.app.state.timeline_broker.publish_dashboard(user, {"type": "skills.changed", "connectorId": payload.connectorId,
        "runtimeId": payload.runtimeId, "name": name, "action": "default_changed"})
    return result


@router.delete("/skills/{name}")
async def delete(name: str, connectorId: str, runtimeId: str, conn: HTTPConnection, svc: Service, user: User):
    result = await invoke(svc.delete(user, connectorId, runtimeId, name))
    await conn.app.state.timeline_broker.publish_dashboard(user, {"type": "skills.changed", "connectorId": connectorId,
        "runtimeId": None if result.get("scope") == "device" else runtimeId, "name": name, "action": "deleted"})
    return result


@router.get("/skills/recommendations")
async def recommendations(
    connectorId: str,
    runtimeId: str,
    svc: Service,
    user: User,
    projectId: str | None = None,
):
    return await invoke(svc.recommendations(user, connectorId, runtimeId, projectId))


@router.get("/sessions/{session_id}/skill-settings")
async def session_settings(session_id: str, conn: HTTPConnection, user: User):
    await invoke(conn.app.state.store.get_session(session_id, user_id=user))
    return await conn.app.state.store.session_skill_settings(session_id)


@router.patch("/sessions/{session_id}/skill-settings")
async def configure_session(
    session_id: str, payload: SessionSkillSettings, conn: HTTPConnection, user: User
):
    await invoke(conn.app.state.store.get_session(session_id, user_id=user))
    return await conn.app.state.store.session_skill_settings(
        session_id, payload.disabledSkills
    )
