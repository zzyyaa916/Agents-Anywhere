import asyncio
import os
import shutil
import subprocess
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import text
from test_connector_deletion import api as api_fixture
from test_connector_deletion import create_device

from agent_server.infra.database_backup import BackupBusy, create_backup

api = api_fixture
SAMPLE = {
    "sampledAt": "2026-12-04T00:00:00Z",
    "connectorVersion": "2.9.0",
    "cpuCount": 4,
    "cpuPercent": 15,
    "memory": {"total": 100, "used": 20, "percent": 20},
}


def test_device_telemetry_ownership_live_cache_and_old_connector(api, monkeypatch):
    client, headers = api
    device = create_device(client, headers)
    rpc = client.app.state.rpc
    monkeypatch.setattr(rpc, "is_online", AsyncMock(return_value=True))
    request = AsyncMock(return_value=SAMPLE)
    monkeypatch.setattr(rpc, "request", request)
    path = f"/api/v2/connectors/{device}/system"
    assert client.get(path).status_code == 401
    assert (
        client.get("/api/v2/connectors/missing/system", headers=headers).status_code
        == 404
    )
    data = client.get(path, headers=headers).json()
    assert data["status"] == "live" and data["cpuPercent"] == 15
    monkeypatch.setattr(rpc, "is_online", AsyncMock(return_value=False))
    data = client.get(path, headers=headers).json()
    assert data["status"] == "cached" and data["stale"] is True
    assert data["connectorVersion"] == "2.9.0" and request.await_count == 1
    empty = create_device(client, headers)
    data = client.get(f"/api/v2/connectors/{empty}/system", headers=headers).json()
    assert data == {"status": "unavailable", "stale": True}
    monkeypatch.setattr(rpc, "is_online", AsyncMock(return_value=True))
    request.side_effect = TimeoutError()
    assert client.get(path, headers=headers).json()["status"] == "cached"


def test_invalid_telemetry_does_not_overwrite_previous_sample(api, monkeypatch):
    client, headers = api
    device = create_device(client, headers)
    monkeypatch.setattr(client.app.state.rpc, "is_online", AsyncMock(return_value=True))
    monkeypatch.setattr(
        client.app.state.rpc,
        "request",
        AsyncMock(return_value={**SAMPLE, "cpuPercent": 999}),
    )
    data = client.get(f"/api/v2/connectors/{device}/system", headers=headers).json()
    assert data["status"] == "unavailable" and "cpuPercent" not in data


def test_backup_errors_do_not_leak_credentials_or_leave_files(
    api, tmp_path, monkeypatch
):
    client, headers = api
    monkeypatch.setenv("AGENT_SERVER_BACKUP_DIR", str(tmp_path))
    monkeypatch.setenv("AGENT_SERVER_PG_DUMP", str(tmp_path / "missing-tool"))
    response = client.post("/api/v2/service/backups", headers=headers)
    assert response.status_code == 503
    assert not list(tmp_path.iterdir())
    data = client.get("/api/v2/service/status", headers=headers).json()
    assert data["lastBackup"] is None and data["canBackup"] is True


def test_backup_lock_is_shared_across_requests(api):
    client, _ = api
    engine = client.app.state.store.engine

    async def run():
        async with engine.begin() as conn:
            await conn.execute(text("SELECT pg_advisory_xact_lock(4141474505)"))
            with pytest.raises(BackupBusy):
                await create_backup(engine)

    asyncio.run(run())


def test_real_backup_restores_database(api, fresh_database_url, tmp_path, monkeypatch):
    dump = os.environ.get("AGENT_SERVER_PG_DUMP", shutil.which("pg_dump"))
    restore = os.environ.get("AGENT_SERVER_TEST_PG_RESTORE", shutil.which("pg_restore"))
    if not dump or not restore:
        pytest.skip(
            "PostgreSQL client tools are required for the real backup/restore check"
        )
    client, headers = api
    monkeypatch.setenv("AGENT_SERVER_BACKUP_DIR", str(tmp_path))
    monkeypatch.setenv("AGENT_SERVER_PG_DUMP", dump)
    device = create_device(client, headers, "backup-round-trip")
    result = client.post("/api/v2/service/backups", headers=headers)
    assert result.status_code == 200, result.text
    row = result.json()
    saved = tmp_path / (row["id"] + ".dump")
    assert (
        row["sizeBytes"] == saved.stat().st_size
        and saved.stat().st_mode & 0o777 == 0o600
    )
    assert (
        client.get("/api/v2/service/status", headers=headers).json()["lastBackup"]["id"]
        == row["id"]
    )
    subprocess.run(
        [
            restore,
            "--exit-on-error",
            "--no-owner",
            "--dbname",
            fresh_database_url.replace("postgresql+asyncpg:", "postgresql:"),
            str(saved),
        ],
        check=True,
        capture_output=True,
    )

    async def verify():
        import asyncpg

        conn = await asyncpg.connect(
            fresh_database_url.replace("postgresql+asyncpg:", "postgresql:")
        )
        try:
            assert (
                await conn.fetchval("SELECT name FROM connectors WHERE id = $1", device)
                == "backup-round-trip"
            )
        finally:
            await conn.close()

    asyncio.run(verify())


def test_service_card_uses_real_readiness_without_returning_diagnostics(
    api, monkeypatch
):
    from starlette.responses import JSONResponse

    client, headers = api
    monkeypatch.setattr(
        client.app.state,
        "readiness",
        AsyncMock(
            return_value=JSONResponse(
                status_code=503, content={"error": "private-diagnostic"}
            )
        ),
    )
    response = client.get("/api/v2/service/status", headers=headers)
    assert response.status_code == 200
    assert (
        response.json()["health"] == "error" and response.json()["healthStatus"] == 503
    )
    assert "private-diagnostic" not in response.text


def test_backup_database_errors_are_unavailable_and_leave_no_partial_file(
    tmp_path, monkeypatch
):
    from contextlib import asynccontextmanager

    from sqlalchemy.exc import SQLAlchemyError

    from agent_server.infra.database_backup import BackupUnavailable, create_backup

    class UnavailableEngine:
        @asynccontextmanager
        async def begin(self):
            raise SQLAlchemyError("private connection details")
            yield

    monkeypatch.setenv("AGENT_SERVER_BACKUP_DIR", str(tmp_path))
    with pytest.raises(BackupUnavailable):
        asyncio.run(create_backup(UnavailableEngine()))
    assert list(tmp_path.iterdir()) == []
