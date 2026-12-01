import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from connector.local import checkpoints
from test_task_groups import api as api  # noqa: PLC0414 - re-export pytest fixture
from test_task_groups import create
from test_task_groups import setup as task_setup_fixture

from agent_server.api.checkpoints import service as checkpoint_service
from agent_server.services.checkpoints import CheckpointService

task_setup = task_setup_fixture


@pytest.fixture
def setup(task_setup, monkeypatch, tmp_path):
    s = task_setup
    monkeypatch.setenv("AGENT_CONNECTOR_DATA_DIR", str(tmp_path / "connector-data"))
    row = create(s)
    row = asyncio.run(s.svc.start(row["id"], 0, user_id=s.user_id))
    original = s.rpc.request

    async def request(connector, method, params, **kwargs):
        if method.startswith("checkpoint."):
            return await asyncio.to_thread(
                checkpoints.dispatch, method.removeprefix("checkpoint."), params
            )
        return await original(connector, method, params, **kwargs)

    s.rpc.request = request
    s.runs.send_message = AsyncMock(return_value=SimpleNamespace(ok=True))
    svc = CheckpointService(s.store, s.rpc, s.runs)
    s.client.app.dependency_overrides[checkpoint_service] = lambda: svc
    s.sid, s.workspace, s.checkpoints = (
        row["candidates"][0]["sessionId"],
        Path(row["paths"][0]),
        svc,
    )
    return s


def point(s):
    response = s.client.post(
        f"/api/v2/sessions/{s.sid}/checkpoints",
        headers=s.headers,
        json={"operationId": "checkpoint-api-001", "name": "baseline"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_api_restore_preserves_conversation_and_sends_system_notice_once(setup):
    s = setup
    cp = point(s)
    (s.workspace / "file.txt").write_text("changed")
    url = f"/api/v2/sessions/{s.sid}/checkpoints/{cp['id']}/restore"
    result = s.client.post(
        url, headers=s.headers, json={"operationId": "restore-api-001"}
    )
    assert result.status_code == 200, result.text
    assert result.json()["notificationStatus"] == "delivered"
    assert (s.workspace / "file.txt").read_text() == "base\n"
    s.runs.send_message.assert_awaited_once()
    assert "对话历史没有回退" in s.runs.send_message.call_args.args[1].content
    items, _ = asyncio.run(
        s.store.list_timeline_since(session_id=s.sid, after_seq=0, limit=100)
    )
    assert any(
        item.role == "system"
        and "已回退到检查点 baseline" in item.content.get("text", "")
        for item in items
    )
    assert (
        s.client.post(
            url, headers=s.headers, json={"operationId": "restore-api-001"}
        ).status_code
        == 200
    )
    assert s.runs.send_message.await_count == 1


def test_busy_session_refuses_checkpoint(setup):
    s = setup
    asyncio.run(
        s.store.start_active_run(session_id=s.sid, runtime="codex", status="running")
    )
    response = s.client.post(
        f"/api/v2/sessions/{s.sid}/checkpoints",
        headers=s.headers,
        json={"operationId": "busy-point-001"},
    )
    assert response.status_code == 409 and "本轮结束" in response.text


def test_round_entry_rename_delete_and_ownership(setup):
    s = setup
    cp = asyncio.run(
        s.checkpoints.create_for_round(s.sid, "review-round-001", 1, user_id=s.user_id)
    )
    assert cp["reviewRound"] == 1
    url = f"/api/v2/sessions/{s.sid}/checkpoints/{cp['id']}"
    assert (
        s.client.patch(url, headers=s.headers, json={"name": "renamed"}).json()["name"]
        == "renamed"
    )
    assert s.client.get(f"/api/v2/sessions/{s.sid}/checkpoints").status_code == 401
    with pytest.raises(KeyError):
        asyncio.run(s.checkpoints.list(s.sid, user_id="other"))
    assert s.client.delete(url, headers=s.headers).json()["deleted"]
    assert (
        s.client.get(f"/api/v2/sessions/{s.sid}/checkpoints", headers=s.headers).json()[
            "checkpoints"
        ]
        == []
    )


def test_fork_uses_frozen_context_and_independent_session(setup):
    from agent_server.core.models import TimelineItemIn

    s = setup

    def message(identifier, text):
        return TimelineItemIn(
            id=identifier,
            sessionId=s.sid,
            type="message",
            status="done",
            role="user",
            content={"text": text},
            source={"runtime": "codex"},
            orderSeq=0,
            contentHash=identifier,
        )

    asyncio.run(
        s.store.upsert_timeline_item(
            session_id=s.sid, item=message("before", "before checkpoint"), append=True
        )
    )
    cp = point(s)
    asyncio.run(
        s.store.upsert_timeline_item(
            session_id=s.sid, item=message("after", "AFTER_SECRET_CONTEXT"), append=True
        )
    )
    (s.workspace / "file.txt").write_text("source later")
    response = s.client.post(
        f"/api/v2/sessions/{s.sid}/checkpoints/{cp['id']}/fork",
        headers=s.headers,
        json={
            "operationId": "checkpoint-fork-001",
            "target": {"runtime": "claude", "runtimeId": "claude", "selections": {}},
        },
    )
    assert response.status_code == 200, response.text
    group = response.json()
    assert group["candidates"][0]["phase"] == "sent"
    assert group["candidates"][0]["sessionId"] != s.sid
    assert (
        "before checkpoint" in s.runs.calls[-1].content
        and "AFTER_SECRET_CONTEXT" not in s.runs.calls[-1].content
    )
    target = Path(group["paths"][0])
    assert (target / "file.txt").read_text() == "base\n"
    (target / "file.txt").write_text("fork later")
    assert (s.workspace / "file.txt").read_text() == "source later"


def test_notification_timeout_is_partial_and_never_paid_replayed(setup):
    s = setup
    cp = point(s)
    s.runs.send_message.side_effect = TimeoutError("response lost")
    url = f"/api/v2/sessions/{s.sid}/checkpoints/{cp['id']}/restore"
    result = s.client.post(
        url, headers=s.headers, json={"operationId": "notice-lost-001"}
    )
    assert result.status_code == 200 and result.json()["status"] == "partial"
    assert result.json()["notificationStatus"] == "unknown"
    (s.workspace / "file.txt").write_text("later work")
    asyncio.run(
        s.store.start_active_run(session_id=s.sid, runtime="codex", status="running")
    )
    again = s.client.post(
        url, headers=s.headers, json={"operationId": "notice-lost-001"}
    )
    assert again.status_code == 200 and again.json()["status"] == "partial"
    assert (s.workspace / "file.txt").read_text() == "later work"
    assert s.runs.send_message.await_count == 1


def test_plain_folder_end_to_end_create_restore_fork_delete(setup, tmp_path):
    s = setup
    root = tmp_path / "ordinary"
    root.mkdir()
    (root / "raw").write_bytes(b"plain\x00\xff")
    source = asyncio.run(s.store.get_session(s.sid, user_id=s.user_id))
    project = asyncio.run(
        s.store.create_project(
            user_id=s.user_id,
            connector_id=source.connectorId,
            name="ordinary",
            workspace_path=str(root),
            manually_created=True,
        )
    )
    ordinary = asyncio.run(
        s.store.create_session(
            connector_id=source.connectorId,
            project_id=project.id,
            user_id=s.user_id,
            runtime="codex",
            runtime_id="codex",
            external_session_id="ordinary-native",
            title="plain folder",
            cwd=str(root),
            takeover=True,
        )
    )
    s.sid = ordinary.id
    cp = point(s)
    url = f"/api/v2/sessions/{s.sid}/checkpoints/{cp['id']}"
    (root / "raw").unlink()
    (root / "new").write_text("new")
    result = s.client.post(
        url + "/restore", headers=s.headers, json={"operationId": "plain-restore-001"}
    )
    assert result.status_code == 200, result.text
    assert (root / "raw").read_bytes() == b"plain\x00\xff" and not (
        root / "new"
    ).exists()
    result = s.client.post(
        url + "/fork",
        headers=s.headers,
        json={
            "operationId": "plain-fork-001",
            "target": {"runtime": "claude", "runtimeId": "claude", "selections": {}},
        },
    )
    assert result.status_code == 200, result.text
    assert (Path(result.json()["paths"][0]) / "raw").read_bytes() == b"plain\x00\xff"
    assert s.client.delete(url, headers=s.headers).status_code == 200
    assert not (root / ".git").exists()
