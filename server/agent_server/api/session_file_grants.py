"""A-12 grants API: the only way file access roots are created or revoked.

Only this user-facing API writes grants. The working-directory grant must
equal the session's recorded cwd at the moment the user confirms it; extra
roots must be absolute, and broad roots (filesystem/drive root, top-level
directories, HOME) require an explicit risk confirmation.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from agent_server.core.file_access import FileAccessDenied, is_broad_root, normalise_root
from agent_server.deps import current_user_id, get_store
from agent_server.infra.repositories.facade import Store

router = APIRouter(prefix="/sessions", tags=["session-file-grants"])


class FileGrantCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["workdir", "extra"]
    root: str = Field(min_length=1, max_length=4096)
    confirmBroad: bool = False


async def _session(store: Store, session_id: str, user_id: str):
    try:
        session = await store.get_session(session_id, user_id=user_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="session not found") from None
    connector = await store.get_connector(session.connectorId)
    return session, connector


@router.get("/{session_id}/file-grants")
async def list_file_grants(session_id: str, user_id: str = Depends(current_user_id),
                           store: Store = Depends(get_store)):
    session, _ = await _session(store, session_id, user_id)
    grants = await store.list_file_grants(session_id, user_id=user_id)
    return {"grants": grants, "sessionCwd": session.cwd,
            "workdirAuthorized": any(g["kind"] == "workdir" for g in grants)}


@router.post("/{session_id}/file-grants")
async def create_file_grant(session_id: str, payload: FileGrantCreate,
                            user_id: str = Depends(current_user_id), store: Store = Depends(get_store)):
    session, connector = await _session(store, session_id, user_id)
    windows = getattr(connector, "deviceOs", None) == "windows"
    try:
        root = normalise_root(payload.root, windows=windows)
    except FileAccessDenied as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_root", "message": str(exc)}) from None
    if payload.kind == "workdir":
        if not session.cwd:
            raise HTTPException(status_code=409, detail={"code": "no_working_directory",
                                                         "message": "this session has no reliable working directory"})
        if normalise_root(session.cwd, windows=windows) != root:
            raise HTTPException(status_code=409, detail={"code": "workdir_mismatch",
                                                         "message": "root must equal the session working directory"})
    if is_broad_root(root, windows=windows) and not payload.confirmBroad:
        raise HTTPException(status_code=428, detail={"code": "broad_root_confirmation_required",
                                                     "message": "this directory exposes a large part of the device"})
    try:
        grant = await store.grant_file_root(session_id, user_id=user_id, root=root, kind=payload.kind)
    except KeyError:
        raise HTTPException(status_code=404, detail="session not found") from None
    except ValueError as exc:
        raise HTTPException(status_code=409, detail={"code": "grant_limit", "message": str(exc)}) from None
    return {"grant": grant}


@router.delete("/{session_id}/file-grants/{grant_id}")
async def revoke_file_grant(session_id: str, grant_id: str, user_id: str = Depends(current_user_id),
                            store: Store = Depends(get_store)):
    await _session(store, session_id, user_id)
    if not await store.revoke_file_grant(session_id, grant_id, user_id=user_id):
        raise HTTPException(status_code=404, detail="grant not found")
    return {"revoked": True}
