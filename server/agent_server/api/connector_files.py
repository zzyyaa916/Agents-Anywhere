from __future__ import annotations

import urllib.parse
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query
from fastapi.responses import StreamingResponse

from agent_server.api.connector_common import (
    connector_scope_id,
    raise_connector_service_error,
    require_owned_connector,
    require_owned_online_connector,
)
from agent_server.core.api_namespace import api_v2_path
from agent_server.core.auth import (
    create_signed_token,
    verify_signed_token,
    verify_user_access_token,
)
from agent_server.core.file_access import FileAccessDenied, authorize
from agent_server.core.models import (
    FsPreviewReadRequest,
    FsPreviewReadTextRequest,
    FsPreviewSessionRequest,
    FsPreviewSessionResponse,
    FsPreviewTokenCreateResponse,
    FsReadRequest,
    FsReadTextRequest,
    FsReadTextResponse,
    FsWriteRequest,
    RpcResponsePayload,
)
from agent_server.core.utc import utc_now
from agent_server.deps import (
    current_user_id,
    get_connector_file_service,
    get_fs_downloads,
    get_rpc,
    get_store,
)
from agent_server.infra.connector_rpc import ConnectorRpcManager
from agent_server.infra.fs_downloads import FsDownloadRelayManager
from agent_server.infra.repositories.facade import Store
from agent_server.services.connector_files import ConnectorFileService
from agent_server.services.connector_rpc import ConnectorServiceError
from agent_server.services.file_access import FileAccessUnavailable, gate
from agent_server.services.workspace import request_connector, resolve_workspace_path

router = APIRouter(prefix="/connectors", tags=["connector-files"])

FS_PREVIEW_OPEN_TOKEN_KIND = "fs_preview_open"
FS_PREVIEW_ACCESS_TOKEN_KIND = "fs_preview_access"
FS_PREVIEW_OPEN_EXPIRES_IN = 5 * 60
FS_PREVIEW_ACCESS_EXPIRES_IN = 15 * 60


@router.post("/{connector_id}/fs/list", response_model=RpcResponsePayload)
async def connector_fs_list(
    connector_id: str,
    payload: dict[str, Any] = Body(default_factory=dict),
    root: str | None = Query(default=None, min_length=1),
    sessionId: str | None = Query(default=None, min_length=1),
    user_id: str = Depends(current_user_id),
    store: Store = Depends(get_store),
    manager: ConnectorRpcManager = Depends(get_rpc),
) -> RpcResponsePayload:
    connector = await require_owned_online_connector(
        connector_id, user_id, store, manager
    )
    session_id = sessionId or payload.get("sessionId")
    root_value = root or payload.get("root")
    raw_path = payload.get("path", ".")
    if not isinstance(raw_path, str):
        raise HTTPException(status_code=422, detail="path must be a string")
    if not session_id:
        # Workspace picker (no session yet): subdirectory names only.
        if not isinstance(root_value, str) or not root_value.strip():
            raise HTTPException(status_code=422, detail="root is required")
        if connector.deviceOs == "windows" and raw_path == "":
            target = ""  # Windows top level: the Connector lists drives
        else:
            target = root_value if raw_path in ("", ".") else resolve_workspace_path(root_value, raw_path)
        result = await _picker_listing(manager, connector_id, target)
        return RpcResponsePayload(ok=True, result=result)
    if raw_path in ("", "."):
        raw_path = ""
    decision = await _gate(store, manager, user_id, connector, session_id,
                           raw_path or ".", allow_workdir_default=True)
    result = await request_connector(
        manager,
        connector_id,
        "fs.readDir",
        {"sessionId": session_id, "fileAccess": decision.policy,
         "path": decision.path if raw_path else ""},
        timeout=30,
    )
    return RpcResponsePayload(ok=True, result=result)


@router.post("/{connector_id}/fs/read", response_model=RpcResponsePayload)
async def connector_fs_read(
    connector_id: str,
    payload: FsReadRequest,
    sessionId: str | None = Query(default=None, min_length=1),
    user_id: str = Depends(current_user_id),
    store: Store = Depends(get_store),
    manager: ConnectorRpcManager = Depends(get_rpc),
    files: ConnectorFileService = Depends(get_connector_file_service),
) -> RpcResponsePayload:
    connector = await require_owned_online_connector(connector_id, user_id, store, manager)
    decision = await _gate(store, manager, user_id, connector, sessionId, payload.path)
    try:
        prepared = await files.prepare_download(
            connector_id=connector_id,
            scope_id=decision.session_id,
            root=decision.session_id,
            path=decision.path,
            file_access=decision.policy,
        )
    except ConnectorServiceError as exc:
        raise_connector_service_error(exc)
    result = prepared.result
    transfer = prepared.transfer
    return RpcResponsePayload(
        ok=True,
        result={
            **result,
            "transferId": transfer.transfer_id,
            "token": transfer.token,
            "downloadUrl": f"{api_v2_path(f'/connectors/{connector_id}/fs/transfers/{transfer.transfer_id}')}?token={transfer.token}&sessionId={urllib.parse.quote(decision.session_id)}",
        },
    )


@router.post(
    "/{connector_id}/fs/preview-token", response_model=FsPreviewTokenCreateResponse
)
async def create_connector_fs_preview_token(
    connector_id: str,
    payload: FsReadRequest,
    sessionId: str | None = Query(default=None, min_length=1),
    user_id: str = Depends(current_user_id),
    store: Store = Depends(get_store),
    manager: ConnectorRpcManager = Depends(get_rpc),
) -> FsPreviewTokenCreateResponse:
    connector = await require_owned_connector(connector_id, user_id, store)
    decision = await _gate(store, manager, user_id, connector, sessionId, payload.path)
    path = decision.path
    root = decision.root  # authorized root (display/compat); grants are re-checked at every use
    expires_at = _utc_now_plus_seconds(FS_PREVIEW_OPEN_EXPIRES_IN)
    preview_token = create_signed_token(
        FS_PREVIEW_OPEN_TOKEN_KIND,
        {
            "user_id": user_id,
            "connector_id": connector_id,
            "root": root,
            "path": path,
            "session_id": decision.session_id,
        },
        FS_PREVIEW_OPEN_EXPIRES_IN,
    )
    await store.record_fs_preview_token(
        token=preview_token,
        user_id=user_id,
        connector_id=connector_id,
        root=root,
        path=path,
        expires_at=expires_at,
    )
    return FsPreviewTokenCreateResponse(
        previewToken=preview_token,
        expiresAt=expires_at,
        serverTime=utc_now(),
    )


@router.post("/fs/preview-session", response_model=FsPreviewSessionResponse)
async def create_connector_fs_preview_session(
    payload: FsPreviewSessionRequest,
    store: Store = Depends(get_store),
) -> FsPreviewSessionResponse:
    token_payload = verify_signed_token(
        FS_PREVIEW_OPEN_TOKEN_KIND, payload.previewToken
    )
    if token_payload is None:
        raise HTTPException(status_code=400, detail="invalid preview token")
    user_id = str(token_payload.get("user_id") or "")
    connector_id = str(token_payload.get("connector_id") or "")
    root = str(token_payload.get("root") or "")
    path = str(token_payload.get("path") or "")
    session_id = str(token_payload.get("session_id") or "")
    if not user_id or not connector_id or not root or not path or not session_id:
        raise HTTPException(status_code=400, detail="invalid preview token")
    consumed = await store.consume_fs_preview_token(
        token=payload.previewToken,
        user_id=user_id,
        connector_id=connector_id,
        root=root,
        path=path,
    )
    if not consumed:
        raise HTTPException(
            status_code=400, detail="preview token was already used or expired"
        )
    expires_at = _utc_now_plus_seconds(FS_PREVIEW_ACCESS_EXPIRES_IN)
    access_token = create_signed_token(
        FS_PREVIEW_ACCESS_TOKEN_KIND,
        {
            "user_id": user_id,
            "connector_id": connector_id,
            "root": root,
            "path": path,
            "session_id": session_id,
        },
        FS_PREVIEW_ACCESS_EXPIRES_IN,
    )
    return FsPreviewSessionResponse(
        previewAccessToken=access_token,
        expiresAt=expires_at,
        connectorId=connector_id,
        root=root,
        path=path,
        serverTime=utc_now(),
    )


@router.post("/fs/preview/readText", response_model=FsReadTextResponse)
async def connector_fs_preview_read_text(
    payload: FsPreviewReadTextRequest,
    store: Store = Depends(get_store),
    manager: ConnectorRpcManager = Depends(get_rpc),
) -> FsReadTextResponse:
    preview = _fs_preview_access_payload(payload.previewAccessToken)
    connector_id = preview["connector_id"]
    connector = await require_owned_online_connector(
        connector_id, preview["user_id"], store, manager
    )
    # Grants are re-read now: a revoked grant invalidates outstanding tokens.
    decision = await _gate(store, manager, preview["user_id"], connector, preview["session_id"], preview["path"])
    result = await request_connector(
        manager,
        connector_id,
        "fs.readText",
        {
            "sessionId": decision.session_id,
            "fileAccess": decision.policy,
            "path": decision.path,
            "maxBytes": payload.maxBytes,
        },
        timeout=30,
    )
    return FsReadTextResponse(**result, serverTime=utc_now())


@router.post("/fs/preview/read", response_model=RpcResponsePayload)
async def connector_fs_preview_read(
    payload: FsPreviewReadRequest,
    store: Store = Depends(get_store),
    manager: ConnectorRpcManager = Depends(get_rpc),
    files: ConnectorFileService = Depends(get_connector_file_service),
) -> RpcResponsePayload:
    preview = _fs_preview_access_payload(payload.previewAccessToken)
    connector_id = preview["connector_id"]
    connector = await require_owned_online_connector(
        connector_id, preview["user_id"], store, manager
    )
    decision = await _gate(store, manager, preview["user_id"], connector, preview["session_id"], preview["path"])
    try:
        prepared = await files.prepare_download(
            connector_id=connector_id,
            scope_id=decision.session_id,
            root=decision.session_id,
            path=decision.path,
            file_access=decision.policy,
        )
    except ConnectorServiceError as exc:
        raise_connector_service_error(exc)
    result = prepared.result
    transfer = prepared.transfer
    return RpcResponsePayload(
        ok=True,
        result={
            **result,
            "transferId": transfer.transfer_id,
            "token": transfer.token,
            "downloadUrl": (
                api_v2_path(
                    f"/connectors/{connector_id}/fs/transfers/{transfer.transfer_id}"
                )
                + f"?token={transfer.token}&previewAccessToken={urllib.parse.quote(payload.previewAccessToken)}"
            ),
        },
    )


@router.get("/{connector_id}/fs/transfers/{transfer_id}")
async def connector_fs_transfer_download(
    connector_id: str,
    transfer_id: str,
    token: str,
    previewAccessToken: str | None = Query(default=None),
    sessionId: str | None = Query(default=None, min_length=1),
    authorization: str | None = Header(None, alias="Authorization"),
    store: Store = Depends(get_store),
    manager: ConnectorRpcManager = Depends(get_rpc),
    downloads: FsDownloadRelayManager = Depends(get_fs_downloads),
    files: ConnectorFileService = Depends(get_connector_file_service),
) -> StreamingResponse:
    transfer = await downloads.get(transfer_id, token)
    if previewAccessToken:
        preview = _fs_preview_access_payload(previewAccessToken)
        if (
            transfer is None
            or transfer.connector_id != connector_id
            or preview["connector_id"] != connector_id
            or preview["session_id"] != transfer.root
            or preview["path"] != transfer.path
        ):
            raise HTTPException(status_code=404, detail="transfer not found")
        user_id = preview["user_id"]
        session_id = preview["session_id"]
    else:
        user_id = _user_id_from_authorization(authorization)
        session_id = sessionId
    connector = await require_owned_online_connector(connector_id, user_id, store, manager)
    if transfer is None or transfer.connector_id != connector_id or transfer.root != session_id:
        raise HTTPException(status_code=404, detail="transfer not found")
    # Transfer start re-checks grants; a revoked root cannot start new bytes.
    decision = await _gate(store, manager, user_id, connector, session_id, transfer.path)
    try:
        await files.request_upload(
            connector_id=connector_id,
            scope_id=decision.session_id,
            file_access=decision.policy,
            transfer=transfer,
            upload_url=api_v2_path(f"/connector/fs/transfers/{transfer.transfer_id}"),
        )
    except ConnectorServiceError as exc:
        raise_connector_service_error(exc)
    return StreamingResponse(
        _revocable(downloads.stream(transfer_id=transfer_id, token=token), store, user_id,
                   decision.session_id, decision.path, getattr(connector, "deviceOs", None) == "windows"),
        media_type=transfer.media_type or "application/octet-stream",
        headers={
            "Content-Disposition": _content_disposition(
                "attachment",
                transfer.name or transfer_id,
            ),
            "X-File-Name": _safe_header_value(transfer.name or transfer_id),
            "X-File-Sha256": transfer.sha256,
            "X-File-Size": str(transfer.size),
        },
    )


@router.post("/{connector_id}/fs/readText", response_model=FsReadTextResponse)
async def connector_fs_read_text(
    connector_id: str,
    payload: FsReadTextRequest,
    sessionId: str | None = Query(default=None, min_length=1),
    user_id: str = Depends(current_user_id),
    store: Store = Depends(get_store),
    manager: ConnectorRpcManager = Depends(get_rpc),
) -> FsReadTextResponse:
    connector = await require_owned_online_connector(connector_id, user_id, store, manager)
    decision = await _gate(store, manager, user_id, connector, sessionId, payload.path)
    result = await request_connector(
        manager,
        connector_id,
        "fs.readText",
        {
            "sessionId": decision.session_id,
            "fileAccess": decision.policy,
            "path": decision.path,
            "maxBytes": payload.maxBytes,
        },
        timeout=30,
    )
    return FsReadTextResponse(**result, serverTime=utc_now())


@router.post("/{connector_id}/fs/write", response_model=RpcResponsePayload)
async def connector_fs_write(
    connector_id: str,
    payload: FsWriteRequest,
    sessionId: str | None = Query(default=None, min_length=1),
    user_id: str = Depends(current_user_id),
    store: Store = Depends(get_store),
    manager: ConnectorRpcManager = Depends(get_rpc),
) -> RpcResponsePayload:
    connector = await require_owned_online_connector(connector_id, user_id, store, manager)
    decision = await _gate(store, manager, user_id, connector, sessionId, payload.path)
    params: dict = {
        "sessionId": decision.session_id,
        "fileAccess": decision.policy,
        "path": decision.path,
        "content": payload.content,
        "encoding": payload.encoding,
    }
    if payload.ifMatch is not None:
        params["ifMatch"] = payload.ifMatch
    result = await request_connector(
        manager, connector_id, "fs.writeFile", params, timeout=30
    )
    return RpcResponsePayload(ok=True, result=result)


def _content_disposition(disposition: str, filename: str) -> str:
    ascii_name = _ascii_filename_fallback(filename)
    utf8_name = urllib.parse.quote(filename, safe="")
    return f"{disposition}; filename={_quoted_filename(ascii_name)}; filename*=UTF-8''{utf8_name}"


def _ascii_filename_fallback(value: str) -> str:
    fallback = value.encode("ascii", errors="ignore").decode("ascii").strip()
    return fallback or "attachment"


def _quoted_filename(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', r"\"")
    return f'"{escaped}"'


def _safe_header_value(value: str) -> str:
    return value.encode("latin-1", errors="replace").decode("latin-1")


def _user_id_from_authorization(authorization: str | None) -> str:
    prefix = "Bearer "
    if authorization is None or not authorization.startswith(prefix):
        raise HTTPException(status_code=401, detail="missing user access token")
    user_id = verify_user_access_token(authorization[len(prefix) :])
    if user_id is None:
        raise HTTPException(status_code=401, detail="invalid user access token")
    return user_id


def _fs_preview_access_payload(token: str) -> dict[str, str]:
    payload = verify_signed_token(FS_PREVIEW_ACCESS_TOKEN_KIND, token)
    if payload is None:
        raise HTTPException(status_code=401, detail="invalid preview access token")
    user_id = str(payload.get("user_id") or "")
    connector_id = str(payload.get("connector_id") or "")
    root = str(payload.get("root") or "")
    path = str(payload.get("path") or "")
    session_id = str(payload.get("session_id") or "")
    if not user_id or not connector_id or not root or not path or not session_id:
        raise HTTPException(status_code=401, detail="invalid preview access token")
    return {
        "user_id": user_id,
        "connector_id": connector_id,
        "root": root,
        "path": path,
        "session_id": session_id,
    }


def _utc_now_plus_seconds(seconds: int) -> str:
    return (
        (datetime.now(UTC) + timedelta(seconds=seconds))
        .isoformat()
        .replace("+00:00", "Z")
    )


async def _gate(store, manager, user_id, connector, session_id, path, *, allow_workdir_default=False):
    try:
        return await gate(store, manager, user_id=user_id, connector_id=connector.id,
                          session_id=session_id, path=path,
                          windows=getattr(connector, "deviceOs", None) == "windows")
    except FileAccessDenied as exc:
        raise HTTPException(status_code=403, detail={"code": "file_access_denied", "message": str(exc)}) from None
    except FileAccessUnavailable as exc:
        raise HTTPException(status_code=409, detail={"code": "file_access_unavailable",
                                                     "message": str(exc)}) from None


async def _picker_listing(manager, connector_id: str, path: str) -> dict:
    """Directory names only, for choosing a working directory before a session exists."""
    from agent_server.services.file_access import connector_supports_file_access

    if await connector_supports_file_access(manager, connector_id):
        return await request_connector(manager, connector_id, "fs.listDirectories", {"path": path}, timeout=30)
    # Older Connector: reuse its listing but never return files or contents.
    result = await request_connector(manager, connector_id, "fs.readDir",
                                     {"sessionId": connector_scope_id(connector_id), "root": path, "path": path},
                                     timeout=30)
    entries = [e for e in result.get("entries", []) if isinstance(e, dict) and e.get("type") == "directory"]
    return {**result, "entries": entries, "targetType": "directory"}


GRANT_RECHECK_SECONDS = 1.0


async def _revocable(chunks, store, user_id, session_id, path, windows):
    """A-12: an in-flight transfer stops once the grant it relied on is revoked.

    Grants are re-read at most once per second while streaming. Bytes already
    delivered to the browser cannot be recalled; the remainder is not sent and
    the response is aborted so the client sees an incomplete download.
    """
    import time

    checked = time.monotonic()
    async for chunk in chunks:
        now = time.monotonic()
        if now - checked >= GRANT_RECHECK_SECONDS:
            checked = now
            active = [g["root"] for g in await store.list_file_grants(session_id, user_id=user_id)]
            try:
                authorize(active, path, default_root=None, windows=windows)
            except FileAccessDenied:
                await chunks.aclose()
                raise RuntimeError("file access grant revoked during transfer") from None
        yield chunk
