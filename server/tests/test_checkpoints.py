import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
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
            from connector.server.runtime_rpc import RuntimeRpcHandler

            session = await s.store.get_session(params["sessionId"])
            handler = object.__new__(RuntimeRpcHandler)
            handler._resolve_agent_runtime = lambda _: SimpleNamespace(
                get_session_state=AsyncMock(
                    return_value=SimpleNamespace(status=session.status)
                )
            )
            assert handler.supports(method)
            return await handler.dispatch(method, params)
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
        s.checkpoints.create_for_round(
            s.sid, "review-round-001", 1, loop_id="test-loop", user_id=s.user_id
        )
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


def ordinary_source(s, root):
    source = asyncio.run(s.store.get_session(s.sid, user_id=s.user_id))
    project = asyncio.run(
        s.store.create_project(
            user_id=s.user_id,
            connector_id=source.connectorId,
            name="source",
            workspace_path=str(root),
            manually_created=True,
        )
    )
    session = asyncio.run(
        s.store.create_session(
            connector_id=source.connectorId,
            project_id=project.id,
            user_id=s.user_id,
            runtime="codex",
            runtime_id="codex",
            external_session_id="ordinary-source",
            title="ordinary source",
            cwd=str(root),
            takeover=True,
        )
    )
    s.sid, s.workspace = session.id, root
    from connector.local import worktrees

    async def request(connector, method, params, **kwargs):
        s.rpc.calls.append(method)
        if method.startswith("checkpoint."):
            from connector.server.runtime_rpc import RuntimeRpcHandler

            session = await s.store.get_session(params["sessionId"])
            handler = object.__new__(RuntimeRpcHandler)
            handler._resolve_agent_runtime = lambda _: SimpleNamespace(
                get_session_state=AsyncMock(
                    return_value=SimpleNamespace(status=session.status)
                )
            )
            assert handler.supports(method)
            return await handler.dispatch(method, params)
        return await asyncio.to_thread(getattr(worktrees, method.split(".")[1]), params)

    s.rpc.request = request
    return session


@pytest.mark.parametrize("git", [True, False])
def test_ordinary_session_checkpoint_fork_then_normal_handoff_is_usable(
    setup, tmp_path, git
):
    from connector.local import worktrees

    from agent_server.services.task_groups import group_id

    s = setup
    root = s.repo if git else tmp_path / "plain-source"
    root.mkdir(exist_ok=True)
    (root / "file.txt").write_text("source snapshot")
    ordinary_source(s, root)
    cp = point(s)
    forked = s.client.post(
        f"/api/v2/sessions/{s.sid}/checkpoints/{cp['id']}/fork",
        headers=s.headers,
        json={
            "operationId": "regression-fork-001",
            "target": {"runtime": "claude", "runtimeId": "claude"},
        },
    )
    assert forked.status_code == 200, forked.text
    assert (
        Path(forked.json()["paths"][0]) / "file.txt"
    ).read_text() == "source snapshot"
    source_group = group_id(s.user_id, "source-session:" + s.sid)
    _, directory = worktrees.managed(str(root), source_group)
    assert (directory / "manifest.json").exists(), (
        "source DB record must have a real device manifest"
    )
    (root / "file.txt").write_text("after fork")
    body = {
        "operationId": "normal-after-fork-001",
        "slot": 0,
        "mode": "continue",
        "target": {"runtime": "claude", "runtimeId": "claude"},
    }
    normal = s.client.post(
        f"/api/v2/task-groups/from-session/{s.sid}/handoffs",
        headers=s.headers,
        json=body,
    )
    assert normal.status_code == 200, normal.text
    row = normal.json()
    assert Path(row["paths"][0]).is_dir()
    if git:
        assert (Path(row["paths"][0]) / "file.txt").read_text() == "after fork"
        assert worktrees.git(Path(row["paths"][0]), "rev-parse", "HEAD")
    else:
        assert row["base"] == "conversation" and row["handoffBrief"]
    started = s.client.post(
        f"/api/v2/task-groups/{row['id']}/candidates/0/start", headers=s.headers
    )
    assert (
        started.status_code == 200
        and started.json()["candidates"][0]["phase"] == "sent"
    )


@pytest.mark.parametrize(
    "forged",
    [
        {"reviewRound": 2, "loopId": "forged-loop"},
        {"source": "review", "reviewRound": 2},
        {"source": {"untrusted": "review"}, "reviewRound": "forged"},
    ],
)
def test_client_cannot_impersonate_review_source_or_round(setup, forged):
    s = setup
    result = s.client.post(
        f"/api/v2/sessions/{s.sid}/checkpoints",
        headers=s.headers,
        json={
            "operationId": "forged-review-001",
            **forged,
        },
    )
    assert result.status_code == 200, result.text
    assert result.json()["source"] == "manual" and result.json()["reviewRound"] is None
    assert result.json()["loopId"] is None
    assert (
        asyncio.run(
            s.checkpoints.list_for_round(s.sid, loop_id="test-loop", user_id=s.user_id)
        )
        == []
    )


def test_review_round_create_query_and_middle_restore_are_internal_and_idempotent(
    setup,
):
    s = setup
    points = []
    for round in range(1, 4):
        (s.workspace / "file.txt").write_text(f"round {round}")
        cp = asyncio.run(
            s.checkpoints.create_for_round(
                s.sid,
                f"review-cycle-{round:03}",
                round,
                loop_id="test-loop",
                user_id=s.user_id,
            )
        )
        assert cp["source"] == "review" and cp["reviewRound"] == round
        points.append(cp)
    (s.workspace / "file.txt").write_text("after review")
    retry = asyncio.run(
        s.checkpoints.create_for_round(
            s.sid, "review-cycle-002", 2, loop_id="test-loop", user_id=s.user_id
        )
    )
    assert retry == points[1]
    assert (
        len(
            asyncio.run(
                s.checkpoints.list_for_round(
                    s.sid, loop_id="test-loop", user_id=s.user_id
                )
            )
        )
        == 3
    )
    assert (
        asyncio.run(
            s.checkpoints.get_for_round(
                s.sid, 2, loop_id="test-loop", user_id=s.user_id
            )
        )
        == points[1]
    )
    assert asyncio.run(
        s.checkpoints.list_for_round(s.sid, 2, loop_id="test-loop", user_id=s.user_id)
    ) == [points[1]]
    restored = asyncio.run(
        s.checkpoints.restore_for_round(
            s.sid, 2, "review-restore-002", loop_id="test-loop", user_id=s.user_id
        )
    )
    assert (
        restored["status"] == "complete"
        and (s.workspace / "file.txt").read_text() == "round 2"
    )
    (s.workspace / "file.txt").write_text("new work")
    asyncio.run(
        s.checkpoints.restore_for_round(
            s.sid, 2, "review-restore-002", loop_id="test-loop", user_id=s.user_id
        )
    )
    assert (s.workspace / "file.txt").read_text() == "new work"
    s.runs.send_message.assert_awaited_once()
    assert (
        len(
            asyncio.run(
                s.checkpoints.list_for_round(
                    s.sid, loop_id="test-loop", user_id=s.user_id
                )
            )
        )
        == 3
    )
    for suffix in ["create_for_round", "get_for_round", "restore_for_round"]:
        response = s.client.post(
            f"/api/v2/sessions/{s.sid}/checkpoints/{suffix}",
            headers=s.headers,
            json={"reviewRound": 2, "loopId": "forged-loop"},
        )
        assert response.status_code in {404, 405}


@pytest.mark.parametrize("git", [True, False])
def test_legacy_source_record_without_manifest_self_heals_on_normal_handoff(
    setup, tmp_path, git
):
    from connector.local import worktrees

    from agent_server.services.task_groups import group_id

    s = setup
    root = s.repo if git else tmp_path / "legacy-plain"
    root.mkdir(exist_ok=True)
    ordinary_source(s, root)
    cp = point(s)
    frozen = asyncio.run(
        s.checkpoints.request(
            asyncio.run(s.store.get_session(s.sid, user_id=s.user_id)),
            "get",
            checkpointId=cp["id"],
        )
    )
    identifier = group_id(s.user_id, "source-session:" + s.sid)
    asyncio.run(
        s.store.put_task_group(
            identifier,
            user_id=s.user_id,
            request={
                "operationId": "source-session:" + s.sid,
                "projectId": frozen.get("projectId")
                or asyncio.run(s.store.get_session(s.sid, user_id=s.user_id)).projectId,
                "content": "legacy source",
                "attachments": [],
                "candidates": [
                    {"runtime": "codex", "runtimeId": "codex", "selections": {}}
                ],
            },
            state={
                "phase": "ready",
                "selected": None,
                "workspaceRoot": str(root),
                "base": frozen["commit"],
                "paths": [str(root)],
                "candidates": [{"phase": "sent", "sessionId": s.sid}],
            },
        )
    )
    response = s.client.post(
        f"/api/v2/task-groups/from-session/{s.sid}/handoffs",
        headers=s.headers,
        json={
            "operationId": "legacy-forward-001",
            "slot": 0,
            "mode": "continue",
            "target": {"runtime": "claude", "runtimeId": "claude"},
        },
    )
    assert response.status_code == 200, response.text
    _, directory = worktrees.managed(str(root), identifier)
    assert (directory / "manifest.json").exists()
    row = asyncio.run(s.store.get_task_group(identifier, user_id=s.user_id))
    assert row["base"] == worktrees.load(directory)["base"]
    assert Path(response.json()["paths"][0]).is_dir()


def test_candidate_checkpoint_fork_keeps_original_group_handoff_usable(setup):
    s = setup
    groups_before = asyncio.run(
        s.store.list_task_groups(
            asyncio.run(s.store.get_session(s.sid, user_id=s.user_id)).projectId,
            user_id=s.user_id,
        )
    )
    original = next(
        group for group in groups_before if group["candidates"][0]["sessionId"] == s.sid
    )
    cp = point(s)
    forked = s.client.post(
        f"/api/v2/sessions/{s.sid}/checkpoints/{cp['id']}/fork",
        headers=s.headers,
        json={
            "operationId": "candidate-fork-001",
            "target": {"runtime": "claude", "runtimeId": "claude"},
        },
    )
    assert forked.status_code == 200, forked.text
    handed = s.client.post(
        f"/api/v2/task-groups/{original['id']}/handoffs",
        headers=s.headers,
        json={
            "operationId": "candidate-handoff-001",
            "slot": 0,
            "mode": "continue",
            "target": {"runtime": "claude", "runtimeId": "claude"},
        },
    )
    assert handed.status_code == 200, handed.text
    assert (Path(handed.json()["paths"][0]) / "file.txt").read_text() == "base\n"
    current = asyncio.run(s.store.get_task_group(original["id"], user_id=s.user_id))
    assert current["paths"] == original["paths"] and current["base"] == original["base"]


def test_round_restore_preserves_ignored_file_and_rejects_wrong_scope(setup):
    s = setup
    cp = asyncio.run(
        s.checkpoints.create_for_round(
            s.sid, "review-protected-001", 1, loop_id="test-loop", user_id=s.user_id
        )
    )
    (s.workspace / ".gitignore").write_text("file.txt\n")
    # The original Git repository still tracks file.txt, so remove it from the
    # index to model user data that became ignored after the checkpoint.
    from connector.local import worktrees

    worktrees.git(s.workspace, "rm", "--cached", "file.txt")
    (s.workspace / "file.txt").write_text("ignored user data")
    with pytest.raises(ValueError, match="忽略文件冲突"):
        asyncio.run(
            s.checkpoints.restore_for_round(
                s.sid,
                1,
                "review-protected-restore",
                loop_id="test-loop",
                user_id=s.user_id,
            )
        )
    assert (s.workspace / "file.txt").read_text() == "ignored user data"
    s.runs.send_message.assert_not_awaited()
    with pytest.raises(ValueError, match="不存在"):
        asyncio.run(
            s.checkpoints.get_for_round(
                s.sid, 2, loop_id="test-loop", user_id=s.user_id
            )
        )
    with pytest.raises(KeyError):
        asyncio.run(
            s.checkpoints.get_for_round(s.sid, 1, loop_id="test-loop", user_id="other")
        )
    with pytest.raises(ValueError, match="已有检查点"):
        asyncio.run(
            s.checkpoints.create_for_round(
                s.sid,
                "review-different-operation",
                1,
                loop_id="test-loop",
                user_id=s.user_id,
            )
        )
    for invalid in [0, True, "2"]:
        with pytest.raises(ValueError):
            asyncio.run(
                s.checkpoints.get_for_round(
                    s.sid, invalid, loop_id="test-loop", user_id=s.user_id
                )
            )
    assert (
        asyncio.run(
            s.checkpoints.get_for_round(
                s.sid, 1, loop_id="test-loop", user_id=s.user_id
            )
        )
        == cp
    )


def test_internal_loop_scope_query_restore_and_preflight(setup):
    s = setup
    points = {}
    for loop in ["loop-a", "loop-b"]:
        asyncio.run(s.checkpoints.begin_review(s.sid, loop, user_id=s.user_id))
        for n in [1, 2]:
            (s.workspace / "file.txt").write_text(f"{loop}-{n}")
            assert asyncio.run(
                s.checkpoints.preflight_for_round(
                    s.sid, f"same-review-op-{n:03}", n, loop_id=loop, user_id=s.user_id
                )
            )["ready"]
            points[loop, n] = asyncio.run(
                s.checkpoints.create_for_round(
                    s.sid, f"same-review-op-{n:03}", n, loop_id=loop, user_id=s.user_id
                )
            )
        found = asyncio.run(
            s.checkpoints.list_for_round(s.sid, loop_id=loop, user_id=s.user_id)
        )
        assert len(found) == 2 and all(p["loopId"] == loop for p in found)
    assert len({p["id"] for p in points.values()}) == 4
    for loop in ["loop-a", "loop-b"]:
        asyncio.run(
            s.checkpoints.restore_for_round(
                s.sid, 1, "same-restore-001", loop_id=loop, user_id=s.user_id
            )
        )
        assert (s.workspace / "file.txt").read_text() == f"{loop}-1"
    for name in ["begin_review", "preflight_for_round"]:
        assert s.client.post(
            f"/api/v2/sessions/{s.sid}/checkpoints/{name}", headers=s.headers, json={}
        ).status_code in {404, 405}


def test_opening_baseline_can_freeze_before_author_finishes_but_preflight_waits(setup):
    from sqlalchemy import update

    from agent_server.infra.db import schema as db

    s = setup

    async def status(value):
        async with s.store._engine.begin() as conn:
            await conn.execute(
                update(db.sessions)
                .where(db.sessions.c.id == s.sid)
                .values(status=value)
            )

    asyncio.run(status("running"))
    asyncio.run(s.checkpoints.begin_review(s.sid, "busy-loop", user_id=s.user_id))
    with pytest.raises(ValueError, match="空闲"):
        asyncio.run(
            s.checkpoints.preflight_for_round(
                s.sid, "busy-review-001", 1, loop_id="busy-loop", user_id=s.user_id
            )
        )
    asyncio.run(status("idle"))
    assert asyncio.run(
        s.checkpoints.preflight_for_round(
            s.sid, "busy-review-001", 1, loop_id="busy-loop", user_id=s.user_id
        )
    )["ready"]
