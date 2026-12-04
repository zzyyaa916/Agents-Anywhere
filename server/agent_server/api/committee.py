from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from starlette.requests import HTTPConnection

from agent_server.core.committee import Create, MemberPatch, Message
from agent_server.deps import current_user_id
from agent_server.services.committee import CommitteeService

router = APIRouter(prefix="/committees", tags=["committee"])
User = Annotated[str, Depends(current_user_id)]


def service(conn: HTTPConnection):
    return CommitteeService(conn.app.state.store, conn.app.state.rpc)


Service = Annotated[CommitteeService, Depends(service)]


async def invoke(action):
    try:
        return await action
    except KeyError:
        raise HTTPException(404, "Committee target not found") from None
    except ValueError as error:
        raise HTTPException(409, str(error)) from error


@router.get("")
async def list_items(user: User, svc: Service):
    return {"committees": await svc.store.list_committees(user)}


@router.get("/members/{connector}")
async def members(connector: str, user: User, svc: Service):
    return {"members": await invoke(svc.members(connector, user))}


@router.post("")
async def create(payload: Create, user: User, svc: Service):
    return await invoke(svc.create(payload, user))


@router.post("/{identifier}/messages")
async def message(identifier: str, payload: Message, user: User, svc: Service):
    return await invoke(svc.message(identifier, payload, user))


@router.get("/{identifier}")
async def get(identifier: str, user: User, svc: Service):
    row = next(
        (r for r in await svc.store.list_committees(user) if r["id"] == identifier),
        None,
    )
    if row is None:
        raise HTTPException(404, "Committee not found")
    return row


@router.patch("/{identifier}/members/{runtime_id}")
async def configure_member(
    identifier: str, runtime_id: str, payload: MemberPatch, user: User, svc: Service
):
    return await invoke(svc.configure_member(identifier, runtime_id, payload, user))
