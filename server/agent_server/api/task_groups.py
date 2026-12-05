from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from agent_server.api.sessions import list_session_inventory
from agent_server.core.task_groups import (
    TaskGroupBoardPhase,
    TaskGroupCreate,
    TaskGroupHandoff,
    TaskGroupMerge,
    TaskGroupSelection,
    TaskGroupTestResult,
)
from agent_server.deps import (
    current_user_id,
    get_group_service,
    get_rpc,
    get_session_run_service,
    get_store,
)
from agent_server.infra.connector_rpc import (
    ConnectorOfflineError,
    ConnectorRpcError,
    ConnectorRpcManager,
)
from agent_server.infra.repositories.facade import Store
from agent_server.services.session_run import SessionRunService
from agent_server.services.task_board import task_board
from agent_server.services.task_groups import TaskGroupService

router = APIRouter(prefix="/task-groups", tags=["task-groups"])


def service(
    store: Annotated[Store, Depends(get_store)],
    rpc: Annotated[ConnectorRpcManager, Depends(get_rpc)],
    sessions: Annotated[SessionRunService, Depends(get_session_run_service)],
):
    return TaskGroupService(store, rpc, sessions)


Service = Annotated[TaskGroupService, Depends(service)]
User = Annotated[str, Depends(current_user_id)]


async def invoke(action):
    try:
        result = await action
        def public(value):
            if isinstance(value, dict):
                return {key: public(item) for key, item in value.items() if key != "contentBase64"}
            if isinstance(value, list):
                return [public(item) for item in value]
            return value
        return public(result)
    except KeyError:
        raise HTTPException(404, "任务组或来源项目不存在。") from None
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


@router.post("")
async def create(payload: TaskGroupCreate, service: Service, user_id: User):
    return await invoke(service.create(payload, user_id=user_id))


@router.get("")
async def list_groups(
    service: Service, user_id: User, projectId: str = Query(min_length=1)
):
    await invoke(service.store.get_project(projectId, user_id=user_id))
    return {
        "groups": await invoke(
            service.store.list_task_groups(projectId, user_id=user_id)
        )
    }


@router.get("/board")
async def board(service: Service, user_id: User, inventory: Annotated[dict, Depends(list_session_inventory)],
                projectId: str | None = None, runtimeId: str | None = None):
    projects = await service.store.list_projects(user_id=user_id)
    groups = await service.store.board_task_groups(user_id=user_id)
    return task_board(inventory["sessions"], groups, projects, projectId, runtimeId)


@router.get("/{identifier}")
async def get(identifier: str, service: Service, user_id: User):
    return await invoke(service.get(identifier, user_id=user_id))


@router.patch("/{identifier}/phase")
async def set_phase(identifier: str, payload: TaskGroupBoardPhase, service: Service, user_id: User):
    return await invoke(service.set_board_phase(identifier, payload.phase, user_id=user_id))


@router.post("/{identifier}/candidates/{slot}/start")
async def start(identifier: str, slot: int, service: Service, user_id: User):
    return await invoke(service.start(identifier, slot, user_id=user_id))


@router.get("/{identifier}/candidates/{slot}/diff")
async def diff(identifier: str, slot: int, service: Service, user_id: User):
    return await invoke(service.diff(identifier, slot, user_id=user_id))


@router.post("/{identifier}/select")
async def select(
    identifier: str, payload: TaskGroupSelection, service: Service, user_id: User
):
    return await invoke(service.select(identifier, payload.slot, user_id=user_id))


@router.post("/{identifier}/handoffs")
async def handoff(
    identifier: str, payload: TaskGroupHandoff, service: Service, user_id: User
):
    return await invoke(service.handoff(identifier, payload, user_id=user_id))


@router.post("/from-session/{session_id}/handoffs")
async def handoff_session(session_id: str, payload: TaskGroupHandoff, service: Service, user_id: User):
    return await invoke(service.handoff_session(session_id, payload, user_id=user_id))


@router.post("/{identifier}/merge")
async def merge(identifier: str, payload: TaskGroupMerge, service: Service, user_id: User):
    return await invoke(service.merge(identifier, payload.operationId, user_id=user_id))


@router.post("/{identifier}/committee")
async def ensure_committee(
    identifier: str,
    user_id: User,
    groups: Annotated[object, Depends(get_group_service)],
):
    resolved = await invoke(groups.resolve(identifier, user_id=user_id))
    if not resolved["taskGroupId"]:
        raise HTTPException(409, "This group has no work face")
    committee = await invoke(
        groups.ensure_committee(resolved["taskGroupId"], user_id=user_id)
    )
    return {
        "taskGroupId": resolved["taskGroupId"],
        "committee": committee,
        "committeeId": committee["id"],
    }


@router.put("/{identifier}/candidates/{slot}/tests")
async def record_tests(
    identifier: str,
    slot: int,
    payload: TaskGroupTestResult,
    service: Service,
    user_id: User,
):
    return await invoke(service.record_tests(identifier, slot, payload, user_id=user_id))
