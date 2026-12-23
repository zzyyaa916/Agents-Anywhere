import asyncio
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.requests import HTTPConnection

from agent_server.api.connector_common import require_owned_connector
from agent_server.core.device_system import DeviceSystem
from agent_server.core.models import UserView
from agent_server.deps import current_user, current_user_id, require_admin
from agent_server.infra.connector_rpc import ConnectorOfflineError, ConnectorRpcError
from agent_server.infra.database_backup import (
    BackupBusy,
    BackupUnavailable,
    create_backup,
)

router = APIRouter(tags=["devices"])


@router.get("/connectors/{connector_id}/system")
async def system(
    connector_id: str,
    conn: HTTPConnection,
    user: Annotated[str, Depends(current_user_id)],
):
    store, rpc = conn.app.state.store, conn.app.state.rpc
    await require_owned_connector(connector_id, user, store)
    if await rpc.is_online(connector_id):
        try:
            data = DeviceSystem.model_validate(
                await rpc.request(connector_id, "system.info", {}, timeout=10)
            ).model_dump()
            await store.device_system(connector_id, data)
            return {**data, "status": "live", "stale": False}
        except (
            ConnectorOfflineError,
            ConnectorRpcError,
            TimeoutError,
            ValidationError,
        ):
            pass
    cached = await store.device_system(connector_id)
    return {
        **(cached or {}),
        "status": "cached" if cached else "unavailable",
        "stale": True,
    }


@router.get("/service/status")
async def service_status(
    conn: HTTPConnection, user: Annotated[UserView, Depends(current_user)]
):
    store, rpc = conn.app.state.store, conn.app.state.rpc
    connectors = await store.list_connectors(user_id=user.userId)
    health, statuses = await asyncio.gather(
        conn.app.state.readiness(),
        asyncio.gather(*(rpc.is_online(c.id) for c in connectors)),
    )
    online = sum(statuses)
    return {
        "version": conn.app.version,
        "health": "ok" if health.status_code == 200 else "error",
        "healthStatus": health.status_code,
        "online": online,
        "total": len(connectors),
        "lastBackup": await store.last_server_backup()
        if user.role == "admin"
        else None,
        "canBackup": user.role == "admin",
    }


@router.post("/service/backups")
async def backup(
    conn: HTTPConnection, user: Annotated[UserView, Depends(require_admin)]
):
    try:
        return await create_backup(conn.app.state.store.engine)
    except BackupBusy:
        raise HTTPException(409, "备份正在进行，请稍后刷新") from None
    except BackupUnavailable:
        raise HTTPException(
            503, "备份失败，请检查服务器备份目录、pg_dump 与数据库配置"
        ) from None


class LogLevel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    level: Literal["DEBUG", "INFO", "WARNING"]


async def connector_logs(connector_id, conn, user, params):
    await require_owned_connector(connector_id, user, conn.app.state.store)
    try:
        return await conn.app.state.rpc.request(
            connector_id, "system.logs", params, timeout=15
        )
    except (ConnectorOfflineError, ConnectorRpcError, TimeoutError):
        raise HTTPException(503, "设备日志暂不可用，请确认连接器在线且已升级") from None


@router.get("/connectors/{connector_id}/logs")
async def logs(
    connector_id: str,
    conn: HTTPConnection,
    user: Annotated[str, Depends(current_user_id)],
    limit: int = Query(default=200, ge=1, le=1000),
):
    return await connector_logs(connector_id, conn, user, {"limit": limit})


@router.patch("/connectors/{connector_id}/logs")
async def log_level(
    connector_id: str,
    payload: LogLevel,
    conn: HTTPConnection,
    user: Annotated[str, Depends(current_user_id)],
):
    return await connector_logs(connector_id, conn, user, payload.model_dump())
