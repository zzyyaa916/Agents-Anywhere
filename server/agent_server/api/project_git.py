from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from agent_server.core.project_git import (
    ProjectGitArchive,
    ProjectGitPreview,
    ProjectGitSettings,
)
from agent_server.deps import current_user_id, get_rpc, get_store
from agent_server.infra.connector_rpc import (
    ConnectorOfflineError,
    ConnectorRpcError,
    ConnectorRpcManager,
)
from agent_server.infra.repositories.facade import Store
from agent_server.services.project_git import project_git_request

router = APIRouter()
User = Annotated[str, Depends(current_user_id)]
Repository = Annotated[Store, Depends(get_store)]
Rpc = Annotated[ConnectorRpcManager, Depends(get_rpc)]


# Git lifecycle remains on the work device; Server never opens project files.


async def _git_request(store, manager, project_id, user_id, action, payload=None):
    try:
        return await project_git_request(
            store, manager, project_id, user_id, action, payload
        )
    except KeyError:
        raise HTTPException(404, "project not found") from None
    except PermissionError:
        raise HTTPException(403, "forbidden") from None
    except ConnectorRpcError as error:
        raise HTTPException(
            409, {"code": "project_git_failed", "message": str(error)}
        ) from None
    except (ConnectorOfflineError, TimeoutError):
        raise HTTPException(503, "请连接工作设备后操作 Git") from None


@router.get("/{project_id}/git")
async def project_git_status(
    project_id: str, user_id: User, store: Repository, manager: Rpc
):
    return await _git_request(store, manager, project_id, user_id, "status")


@router.post("/{project_id}/git/initialize")
async def project_git_initialize(
    project_id: str, user_id: User, store: Repository, manager: Rpc
):
    return await _git_request(store, manager, project_id, user_id, "initialize")


@router.post("/{project_id}/git/settings")
async def project_git_settings(
    project_id: str,
    payload: ProjectGitSettings,
    user_id: User,
    store: Repository,
    manager: Rpc,
):
    return await _git_request(
        store, manager, project_id, user_id, "settings", payload.model_dump()
    )


@router.post("/{project_id}/git/preview")
async def project_git_preview(
    project_id: str,
    payload: ProjectGitPreview,
    user_id: User,
    store: Repository,
    manager: Rpc,
):
    return await _git_request(
        store, manager, project_id, user_id, "preview", payload.model_dump()
    )


@router.post("/{project_id}/git/archive")
async def project_git_archive(
    project_id: str,
    payload: ProjectGitArchive,
    user_id: User,
    store: Repository,
    manager: Rpc,
):
    return await _git_request(
        store, manager, project_id, user_id, "archive", payload.model_dump()
    )
