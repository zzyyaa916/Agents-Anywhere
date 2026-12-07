import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from connector.local.inline_comments import inspect
from connector.local.worktrees import git
from sqlalchemy import text
from test_connector_deletion import api as api_fixture
from test_connector_deletion import create_device

from agent_server.api.inline_comments import service as inline_service
from agent_server.core.inline_comments import (
    Anchor,
    feedback_digest,
    feedback_id,
)
from agent_server.core.models import TimelineItemIn
from agent_server.services.inline_comments import InlineCommentService

api = api_fixture


@pytest.fixture
def setup(api, tmp_path):
    client, headers = api
    git(tmp_path, "init")
    git(tmp_path, "config", "user.name", "Test")
    git(tmp_path, "config", "user.email", "test@localhost")
    (tmp_path / "test.txt").write_text("baseline\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "base")
    (tmp_path / "test.txt").write_text("modified\n")
    device = create_device(client, headers)
    store = client.app.state.store
    user = asyncio.run(store.get_connector(device)).userId
    project = asyncio.run(
        store.create_project(
            user_id=user,
            connector_id=device,
            name="inline",
            workspace_path=str(tmp_path),
            manually_created=True,
        )
    )
    session = asyncio.run(
        store.create_session(
            connector_id=device,
            project_id=project.id,
            user_id=user,
            runtime="codex",
            external_session_id="inline-native",
            title="inline",
            cwd=str(tmp_path),
            takeover=True,
        )
    )

    class Rpc:
        async def request(self, connector_id, method, params, *, timeout):
            assert method == "inline.diff"
            return await asyncio.to_thread(inspect, params)

    svc = InlineCommentService(store, Rpc(), True)
    client.app.dependency_overrides[inline_service] = lambda: svc
    return SimpleNamespace(
        client=client,
        headers=headers,
        store=store,
        user=user,
        session=session.id,
        svc=svc,
        root=tmp_path,
        path=f"/sessions/{session.id}/inline-comments",
    )


def request(s, count=1, operation="inline-operation-001"):
    lines = inspect({"root": str(s.root)})["files"][0]["lines"]
    return {
        "operationId": operation,
        "comments": [
            {"id": f"comment-{i:08}", "anchor": lines[-1], "body": f"Please fix {i}"}
            for i in range(count)
        ],
    }


def prepare(s, body):
    result = s.client.post(s.path + "/prepare", headers=s.headers, json=body)
    assert result.status_code == 200, result.text
    return result.json()


@pytest.mark.parametrize("count", [1, 3])
def test_single_batch_prepare_retry_is_immutable_and_delivery_owned_by_shared_channel(
    setup, count
):
    s = setup
    body = request(s, count)
    first = prepare(s, body)
    (s.root / "test.txt").write_text("changed again\n")
    assert prepare(s, body) == first
    assert (
        first["feedback"]["source"] == "inline"
        and len(first["batch"]["comments"]) == count
    )
    assert len(asyncio.run(s.store.list_inline_batches(s.session))) == 1
    body["comments"][0]["body"] = "different"
    assert (
        s.client.post(s.path + "/prepare", headers=s.headers, json=body).status_code
        == 409
    )
    # No alternate delivery endpoint is registered by this branch.
    # Delivery count is checked against the real shared service in the combination suite.


def test_comment_id_cannot_be_reused_in_another_batch(setup):
    s = setup
    prepare(s, request(s))
    assert (
        s.client.post(
            s.path + "/prepare",
            headers=s.headers,
            json=request(s, operation="different-operation-001"),
        ).status_code
        == 409
    )


def test_changed_line_expired_and_original_is_in_feedback(setup):
    s = setup
    body = request(s)
    (s.root / "test.txt").write_text("moved\nmodified\n")
    result = prepare(s, body)
    assert result["batch"]["comments"][0]["expired"]
    assert (
        "已过期" in result["feedback"]["content"]
        and "原行内容是 'modified'" in result["feedback"]["content"]
    )
    view = s.client.get(s.path, headers=s.headers).json()
    assert view["batches"][0]["comments"][0]["anchor"]["line"] == 1


def test_standalone_dependency_explicit_and_empty_diff_disabled(setup):
    s = setup
    s.svc.delivery_available = False
    view = s.client.get(s.path, headers=s.headers).json()
    assert not view["deliveryAvailable"]
    assert (
        s.client.post(
            s.path + "/prepare", headers=s.headers, json=request(s)
        ).status_code
        == 503
    )
    (s.root / "test.txt").write_text("baseline\n")
    view = s.client.get(s.path, headers=s.headers).json()
    assert not view["available"] and view["diff"]["files"] == []


def test_receipt_and_response_use_authoritative_shared_record_and_stable_echo(setup):
    s = setup
    result = prepare(s, request(s))
    identifier = feedback_id(s.session, result["feedback"]["operationId"])

    async def seed():
        async with s.store._engine.begin() as conn:
            # Standalone test fixture for the dependency-owned table. Production never creates it here.
            await conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS review_feedback(id text PRIMARY KEY,session_id text NOT NULL,digest text NOT NULL,status text NOT NULL)"
                )
            )
            await conn.execute(
                text("INSERT INTO review_feedback VALUES(:id,:session,:digest,'sent')"),
                {
                    "id": identifier,
                    "session": s.session,
                    "digest": feedback_digest(result["feedback"]["content"]),
                },
            )
        for seq, role, item_id in [(1, "user", "echo"), (2, "assistant", "reply")]:
            await s.store.upsert_timeline_item(
                session_id=s.session,
                item=TimelineItemIn(
                    id=item_id,
                    sessionId=s.session,
                    type="message",
                    status="done",
                    role=role,
                    orderSeq=seq,
                    content={
                        "text": "feedback"
                        if role == "user"
                        else "I accept the suggestion"
                    },
                    contentHash=item_id,
                    source={
                        "runtime": "codex",
                        "clientMessageId": identifier if role == "user" else None,
                    },
                ),
            )

    asyncio.run(seed())
    view = s.client.get(s.path, headers=s.headers).json()
    assert view["batches"][0]["status"] == "responded"
    assert view["batches"][0]["responseItemId"] == "reply"
    (s.root / "test.txt").write_text("changed after response\n")
    after = s.client.get(s.path, headers=s.headers).json()["batches"][0]
    assert after["status"] == "responded"
    assert not after["comments"][0]["expired"]
    assert (
        asyncio.run(s.store.list_inline_batches(s.session))[0]["terminalResponseItemId"]
        == "reply"
    )
    async def compact_reply():
        async with s.store._engine.begin() as conn:
            await conn.execute(text("DELETE FROM timeline_items WHERE session_id=:sid AND id='reply'"), {"sid":s.session})
    asyncio.run(compact_reply())
    terminal=s.client.get(s.path, headers=s.headers).json()["batches"][0]
    assert terminal["status"]=="responded" and not terminal["comments"][0]["expired"]
    items, _ = asyncio.run(
        s.store.list_timeline_latest(session_id=s.session, limit=100)
    )
    markers = [i for i in items if i.source.event == "inline_comments"]
    assert len(markers) == 1 and "原行内容" in markers[0].content["text"]


def test_other_user_message_does_not_count_as_comment_response(setup):
    s = setup
    prepare(s, request(s))
    # Service must not let client-provided status or forged receipt fields through.
    forged = request(s, operation="new-operation-001")
    forged["status"] = "responded"
    assert (
        s.client.post(s.path + "/prepare", headers=s.headers, json=forged).status_code
        == 422
    )
    assert (
        s.client.get(s.path, headers=s.headers).json()["batches"][0]["status"]
        == "pending"
    )


def test_shared_anchor_fixture_and_path_validation():
    fixture = json.loads(
        (
            Path(__file__).parents[2] / "contracts/inline-comments/1.0/fixture.json"
        ).read_text()
    )
    for value in fixture["lines"]:
        assert Anchor.model_validate(value).model_dump() == value
    for path in ["../escape", "/absolute", ".git/config", "dir\\escape"]:
        with pytest.raises(ValueError):
            Anchor.model_validate({**fixture["lines"][0], "path": path})


@pytest.mark.parametrize("count", [1, 3])
def test_combined_real_review_feedback_route_delivers_exactly_once(setup, count):
    """Run in the temporary combination tree, against the actual dependency router/service."""
    import importlib.util

    if importlib.util.find_spec("agent_server.core.review_loop") is None:
        pytest.skip(
            "requires the unmerged feat/review/loop dependency; run combination suite"
        )
    from agent_server.services.review.loop import ReviewLoopService

    s = setup
    calls = []

    class Runs:
        async def send_message(self, session_id, payload, *, user_id, automation, lifecycle_source="user"):
            calls.append(payload)
            assert session_id == s.session and automation
            for seq, role, identifier in [
                (1, "user", "feedback-echo"),
                (2, "assistant", "normal-ai-reply"),
            ]:
                await s.store.upsert_timeline_item(
                    session_id=session_id,
                    item=TimelineItemIn(
                        id=identifier,
                        sessionId=session_id,
                        type="message",
                        role=role,
                        status="done",
                        orderSeq=seq,
                        content={
                            "text": payload.content
                            if role == "user"
                            else "逐条回应：接受，将正常修改"
                        },
                        contentHash=identifier,
                        source={
                            "runtime": "codex",
                            "clientMessageId": payload.clientMessageId
                            if role == "user"
                            else None,
                        },
                    ),
                )
            return SimpleNamespace(ok=True)

    s.client.app.state.review_factory = lambda: ReviewLoopService(
        s.store, s.svc.rpc, Runs()
    )
    body = request(s, count)
    if count == 3:
        (s.root / "test.txt").write_text("later code\n")
    prepared = prepare(s, body)
    path = f"/sessions/{s.session}/review-feedback"
    for _ in range(3):
        response = s.client.post(path, headers=s.headers, json=prepared["feedback"])
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "sent"
    assert len(calls) == 1
    if count == 3:
        assert (
            "已过期" in calls[0].content and "原行内容是 'modified'" in calls[0].content
        )
    assert calls[0].clientMessageId == feedback_id(s.session, body["operationId"])
    view = s.client.get(s.path, headers=s.headers).json()
    assert view["batches"][0]["status"] == "responded"
    assert view["batches"][0]["responseItemId"] == "normal-ai-reply"
    assert len(view["batches"][0]["comments"]) == count


def test_candidate_session_diff_keeps_group_baseline_after_candidate_commit(setup):
    from connector.local.worktrees import prepare as prepare_worktree

    s = setup
    (s.root / "test.txt").write_text("baseline\n")
    prepared = prepare_worktree({"root": str(s.root), "groupId": "c" * 40, "count": 1})
    (s.root / "test.txt").write_text("modified\n")
    candidate = Path(prepared["paths"][0])
    (candidate / "test.txt").write_text("candidate committed\n")
    git(candidate, "add", ".")
    git(candidate, "commit", "-m", "candidate")

    async def seed():
        original = await s.store.get_session(s.session, user_id=s.user)
        identifier = "sess_tg_" + "c" * 32
        await s.store.put_task_group(
            "c" * 40,
            user_id=s.user,
            request={"projectId": original.projectId},
            state={
                "base": prepared["base"],
                "paths": prepared["paths"],
                "candidates": [{"sessionId": identifier}],
            },
        )
        return await s.store.create_session(
            connector_id=original.connectorId,
            project_id=original.projectId,
            user_id=s.user,
            runtime="codex",
            external_session_id="candidate-inline",
            title="candidate",
            cwd=str(candidate),
            session_id=identifier,
            takeover=True,
        )

    session = asyncio.run(seed())
    response = s.client.get(
        f"/sessions/{session.id}/inline-comments", headers=s.headers
    )
    assert response.status_code == 200, response.text
    view = response.json()
    assert view["available"] and view["diff"]["base"] == prepared["base"]
    assert "candidate committed" in view["diff"]["files"][0]["patch"]
    assert (s.root / "test.txt").read_text() == "modified\n"


def test_receipt_does_not_associate_reply_after_another_user_message(setup):
    s = setup
    result = prepare(s, request(s))
    identifier = feedback_id(s.session, result["feedback"]["operationId"])

    async def seed():
        async with s.store._engine.begin() as conn:
            await conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS review_feedback(id text PRIMARY KEY,session_id text NOT NULL,digest text NOT NULL,status text NOT NULL)"
                )
            )
            await conn.execute(
                text("INSERT INTO review_feedback VALUES(:id,:session,:digest,'sent')"),
                {
                    "id": identifier,
                    "session": s.session,
                    "digest": feedback_digest(result["feedback"]["content"]),
                },
            )
        for seq, role, item_id, client_id in [
            (1, "user", "comment-echo", identifier),
            (2, "user", "other-question", "other-client-id"),
            (3, "assistant", "unrelated-reply", None),
        ]:
            await s.store.upsert_timeline_item(
                session_id=s.session,
                item=TimelineItemIn(
                    id=item_id,
                    sessionId=s.session,
                    type="message",
                    status="done",
                    role=role,
                    orderSeq=seq,
                    content={"text": item_id},
                    contentHash=item_id,
                    source={"runtime": "codex", "clientMessageId": client_id},
                ),
            )

    asyncio.run(seed())
    batch = s.client.get(s.path, headers=s.headers).json()["batches"][0]
    assert (
        batch["receipt"] == "sent"
        and batch["status"] == "pending"
        and batch["responseItemId"] is None
    )


def test_platform_marker_is_published_once_and_anchor_change_updates_it(setup):
    s = setup
    prepare(s, request(s))
    s.store.inline_receipt = AsyncMock(return_value=("sent", None))
    s.svc.publish = AsyncMock()
    s.client.get(s.path, headers=s.headers)
    s.client.get(s.path, headers=s.headers)
    assert s.svc.publish.await_count == 1
    (s.root / "test.txt").write_text("later change\n")
    view = s.client.get(s.path, headers=s.headers).json()
    assert view["batches"][0]["comments"][0]["expired"]
    assert s.svc.publish.await_count == 2
    assert "已过期" in s.svc.publish.call_args.args[1]["item"]["content"]["text"]


def test_default_api_adapter_detects_shared_delivery_route_without_fallback(setup):
    s = setup
    s.client.app.dependency_overrides.pop(inline_service)
    from agent_server.deps import get_rpc

    s.client.app.dependency_overrides[get_rpc] = lambda: s.svc.rpc
    response = s.client.get(s.path, headers=s.headers)
    assert response.status_code == 200, response.text
    registered = any(
        getattr(route, "path", "").endswith("/review-feedback")
        for route in s.client.app.routes
    )
    assert response.json()["deliveryAvailable"] == registered
    if not registered:
        assert (
            s.client.post(
                s.path + "/prepare", headers=s.headers, json=request(s)
            ).status_code
            == 503
        )


def test_chinese_path_comment_displays_original_header_and_anchor(setup):
    s = setup
    path = "中文目录/修改.txt"
    file = s.root / path
    file.parent.mkdir()
    file.write_text("原文新增\n")
    diff = inspect({"root": str(s.root)})
    entry = next(f for f in diff["files"] if f["path"] == path)
    assert path in entry["patch"]
    body = {
        "operationId": "chinese-comment-001",
        "comments": [
            {
                "id": "chinese-line-001",
                "anchor": entry["lines"][-1],
                "body": "修改这一行",
            }
        ],
    }
    result = prepare(s, body)
    assert result["batch"]["comments"][0]["anchor"]["path"] == path
    assert path in result["feedback"]["content"]
