from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from agent_server.core.checkpoints import (
    CheckpointCreate,
    CheckpointFork,
    CheckpointOperation,
    CheckpointRename,
)
from agent_server.deps import (
    current_user_id,
    get_rpc,
    get_session_run_service,
    get_store,
    get_timeline_broker,
)
from agent_server.infra.connector_rpc import ConnectorOfflineError, ConnectorRpcError
from agent_server.services.checkpoints import CheckpointService
from agent_server.services.session_run import SessionRunError

router = APIRouter(prefix="/sessions/{session_id}/checkpoints", tags=["checkpoints"])


def service(
    store: Annotated[Any, Depends(get_store)],
    rpc: Annotated[Any, Depends(get_rpc)],
    sessions: Annotated[Any, Depends(get_session_run_service)],
    broker: Annotated[Any, Depends(get_timeline_broker)],
):
    return CheckpointService(store, rpc, sessions, broker.publish)


Service = Annotated[CheckpointService, Depends(service)]
User = Annotated[str, Depends(current_user_id)]


async def invoke(action):
    try:
        return await action
    except KeyError:
        raise HTTPException(404, "会话或检查点不存在") from None
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    except SessionRunError as error:
        raise HTTPException(error.status_code, error.detail) from error
    except (ConnectorOfflineError, ConnectorRpcError, TimeoutError) as error:
        raise HTTPException(
            503, {"message": str(error), "queryBeforeRetry": True}
        ) from error


@router.get("")
async def list_points(session_id: str, service: Service, user_id: User):
    return await invoke(service.list(session_id, user_id=user_id))


@router.post("")
async def create(
    session_id: str, payload: CheckpointCreate, service: Service, user_id: User
):
    return await invoke(service.create(session_id, payload, user_id=user_id))


@router.patch("/{checkpoint_id}")
async def rename(
    session_id: str,
    checkpoint_id: str,
    payload: CheckpointRename,
    service: Service,
    user_id: User,
):
    return await invoke(
        service.rename(session_id, checkpoint_id, payload.name, user_id=user_id)
    )


@router.delete("/{checkpoint_id}")
async def delete(session_id: str, checkpoint_id: str, service: Service, user_id: User):
    return await invoke(service.delete(session_id, checkpoint_id, user_id=user_id))


@router.post("/{checkpoint_id}/restore")
async def restore(
    session_id: str,
    checkpoint_id: str,
    payload: CheckpointOperation,
    service: Service,
    user_id: User,
):
    return await invoke(
        service.restore(session_id, checkpoint_id, payload.operationId, user_id=user_id)
    )


@router.post("/{checkpoint_id}/fork")
async def fork(
    session_id: str,
    checkpoint_id: str,
    payload: CheckpointFork,
    service: Service,
    user_id: User,
):
    return await invoke(
        service.fork(session_id, checkpoint_id, payload, user_id=user_id)
    )
