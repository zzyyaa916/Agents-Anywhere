from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from agent_server.deps import current_user_id, get_group_service
from agent_server.infra.connector_rpc import (
    ConnectorOfflineError,
    ConnectorRpcError,
)
from agent_server.services.groups import GroupLinkService

router = APIRouter(prefix="/groups", tags=["groups"])
User = Annotated[str, Depends(current_user_id)]
Service = Annotated[GroupLinkService, Depends(get_group_service)]


async def invoke(action):
    try:
        return await action
    except KeyError:
        raise HTTPException(404, "Group not found") from None
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    except (ConnectorOfflineError, ConnectorRpcError, TimeoutError) as error:
        raise HTTPException(
            503,
            {
                "code": "connector_unavailable",
                "message": str(error),
                "queryBeforeRetry": True,
            },
        ) from error


@router.get("")
async def list_groups(user: User, svc: Service):
    return {"groups": await svc.list_groups(user)}


@router.delete("/{identifier}")
async def delete_group(identifier: str, user: User, svc: Service):
    return await invoke(svc.delete_group(identifier, user_id=user))


@router.get("/{identifier}")
async def get_group(identifier: str, user: User, svc: Service):
    return await invoke(svc.resolve(identifier, user_id=user))


@router.post("/{identifier}/committee")
async def ensure_committee(identifier: str, user: User, svc: Service):
    resolved = await invoke(svc.resolve(identifier, user_id=user))
    task_group_id = resolved["taskGroupId"]
    if not task_group_id:
        raise HTTPException(409, "这个组没有任务组，无法创建讨论")
    committee = await invoke(svc.ensure_committee(task_group_id, user_id=user))
    return {"committee": committee, "committeeId": committee["id"]}


@router.post("/{identifier}/task-group")
async def ensure_task_group(identifier: str, user: User, svc: Service):
    resolved = await invoke(svc.resolve(identifier, user_id=user))
    committee_id = resolved["committeeId"]
    if not committee_id:
        raise HTTPException(409, "这个组没有讨论，无法创建任务组")
    task_group = await invoke(svc.ensure_task_group(committee_id, user_id=user))
    return {"taskGroup": task_group, "taskGroupId": task_group["id"]}
