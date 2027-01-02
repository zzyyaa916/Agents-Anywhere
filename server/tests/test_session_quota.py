import asyncio
import json
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from agent_server.core.models import (
    MessageCreateRequest,
    SessionRuntimeState,
    TimelineItemIn,
)
from agent_server.core.session_quota import project_quota_state
from agent_server.infra.db import schema as db
from agent_server.services.connector_notifications import (
    SessionStateNotificationHandler,
)
from agent_server.services.session_run import SessionRunConflictError, SessionRunService
from sqlalchemy import update
from test_account_usage import KEY, seed
from test_connector_deletion import add_session, create_device, create_project
from test_connector_deletion import api as api_fixture

api = api_fixture


@pytest.mark.parametrize("runtime", ["codex", "claude"])
def test_limit_cache_expiry_original_identity_and_deletion(api, runtime):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "quota-project")
    store = client.app.state.store
    asyncio.run(seed(store, device, runtime))

    async def exercise():
        session = await store.create_session(
            connector_id=device,
            project_id=project,
            runtime=runtime,
            external_session_id="original-native",
            title="Quota",
            cwd=None,
        )
        now = datetime.now(UTC)
        async with store._engine.begin() as conn:
            await conn.execute(
                update(db.sessions)
                .where(db.sessions.c.id == session.id)
                .values(takeover=1)
            )
        source = next(
            s
            for s in await store.account_usage_sources()
            if s["connector_id"] == device
        )
        await store.claim_usage_discovery(source, now.timestamp())
        from agent_server.core.account_usage import UsageCollection, UsageIdentity

        name = "claude_code" if runtime == "claude" else runtime
        await store.save_usage_identity(
            source, UsageIdentity(runtime=name, account_key=KEY)
        )
        row = (await store.account_usage_rows())[0]
        token = await store.claim_account_usage(row, now.timestamp())
        resets = [
            (now + timedelta(minutes=5)).isoformat(),
            (now + timedelta(days=1)).isoformat(),
        ]
        await store.finish_account_usage(
            row,
            token,
            UsageCollection(
                runtime=name,
                account_key=KEY,
                stale=False,
                fetched_at=now,
                windows=[
                    {
                        "kind": kind,
                        "usedPercent": 100,
                        "remainingPercent": 0,
                        "resetsAt": reset,
                        "windowDurationMins": minutes,
                    }
                    for kind, minutes, reset in [
                        ("five_hour", 300, resets[0]),
                        ("weekly", 10080, resets[1]),
                    ]
                ],
            ),
            now.timestamp(),
        )
        await store.upsert_timeline_item(
            session_id=session.id,
            item=TimelineItemIn.model_validate({
                "id": "seed_timeline_item",
                "sessionId": session.id,
                "type": "message",
                "status": "done",
                "role": "assistant",
                "content": {"kind": "markdown", "format": "markdown", "text": "seed"},
                "source": {
                    "runtime": runtime,
                    "sessionId": "original-native",
                    "itemType": "agentMessage",
                },
                "orderSeq": 9,
                "revision": 1,
                "contentHash": "sha256:seed",
            }),
        )
        params = {
            "sessionId": session.id,
            "runtime": runtime,
            "runtimeId": runtime,
            "externalSessionId": "original-native",
            "status": "error",
            "error": {"code": "usage_limit_reached"},
            "metadata": {"quotaLimited": True},
        }
        handler = SessionStateNotificationHandler(store)
        effect = await handler.apply(
            connector_id=device, method="session.state.updated", params=params
        )
        assert (
            effect.runtime_state["status"] == "limited"
            and effect.notices[0].title == "因限额中断"
        )
        assert effect.item["content"]["code"] == "usage_limit"
        assert effect.item["orderSeq"] == 10
        again = await handler.apply(connector_id=device, method="session.state.updated", params=params)
        assert again.item["id"] == effect.item["id"]
        await store.replace_timeline_snapshot(session_id=session.id, items=[])
        items, _ = await store.list_timeline_since(session_id=session.id, after_seq=0, limit=100)
        assert sum(item.source.itemType == "usage_limit" for item in items) == 1
        session = await store.get_session(session.id)
        assert session.status == "limited" and datetime.fromisoformat(
            session.quotaLimit["resetsAt"]
        ) == datetime.fromisoformat(resets[1])
        # A late runtime idle/error and a warm cache cannot remove the durable wait.
        await store.set_session_status(session.id, "idle")
        assert (await store.get_session(session.id)).status == "limited"
        state = SessionRuntimeState(
            sessionId=session.id,
            runtime=runtime,
            status="error",
            externalSessionId="original-native",
            updatedSeq=1,
            createdAt=now.isoformat(),
            updatedAt=now.isoformat(),
        )
        assert project_quota_state(session, state).status == "limited"
        manager = type(
            "Rpc",
            (),
            {
                "is_online": AsyncMock(return_value=True),
                "request": AsyncMock(return_value={}),
            },
        )()
        service = SessionRunService(store, manager, None)
        service._ensure_session_runtime_running = AsyncMock()
        service._require_session_capability = AsyncMock()
        service._read_runtime_status = AsyncMock(return_value="error")
        owner = await store.get_session_user_id(session.id)
        with pytest.raises(SessionRunConflictError, match="session_usage_limited"):
            await service._send_message_admitted(
                session, MessageCreateRequest(content="continue"), user_id=owner
            )
        assert not manager.request.called
        # Advance the durable deadline without sleeping or accessing vendor services.
        quota = dict(
            session.quotaLimit, resetsAt=(now - timedelta(seconds=1)).isoformat()
        )
        async with store._engine.begin() as conn:
            await conn.execute(
                update(db.sessions)
                .where(db.sessions.c.id == session.id)
                .values(quota_json=json.dumps(quota))
            )
        session = await store.get_session(session.id)
        assert session.status == "idle" and session.quotaLimit["state"] == "ready"
        assert project_quota_state(session, state).status == "idle"
        await service._send_message_admitted(
            session, MessageCreateRequest(content="continue"), user_id=owner
        )
        calls = [
            call
            for call in manager.request.call_args_list
            if call.args[1] == "session.send_message"
        ]
        assert (
            len(calls) == 1
            and calls[0].args[2]["externalSessionId"] == "original-native"
        )
        assert all(
            call.args[1] != "session.create" for call in manager.request.call_args_list
        )
        assert (await store.get_session(session.id)).quotaLimit["state"] == "resumed"
        # A ready continuation still requires its original native identity.
        quota["state"] = "ready"
        async with store._engine.begin() as conn:
            await conn.execute(update(db.sessions).where(db.sessions.c.id == session.id).values(quota_json=json.dumps(quota)))
        # Native identity loss can never turn a continuation into creation.
        async with store._engine.begin() as conn:
            await conn.execute(
                update(db.sessions)
                .where(db.sessions.c.id == session.id)
                .values(external_session_id=None)
            )
        with pytest.raises(
            SessionRunConflictError, match="session_resume_identity_missing"
        ):
            await service._send_message_admitted(
                session, MessageCreateRequest(content="continue"), user_id=owner
            )
        await store.clear_active_run(session.id)
        return session.id

    session_id = asyncio.run(exercise())
    response = client.get(f"/sessions/{session_id}/quota", headers=headers)
    assert (
        response.status_code == 200
        and response.json()["quotaLimit"]["state"] == "ready"
    )
    assert client.delete(f"/sessions/{session_id}", headers=headers).status_code == 204
    assert (
        client.get(f"/sessions/{session_id}/quota", headers=headers).status_code == 404
    )


def test_ordinary_error_does_not_create_limit(api):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "ordinary")
    sid = add_session(client, device, project, "native")

    async def exercise():
        effect = await SessionStateNotificationHandler(client.app.state.store).apply(
            connector_id=device,
            method="session.state.updated",
            params={
                "sessionId": sid,
                "runtime": "codex",
                "runtimeId": "codex",
                "status": "error",
                "error": {"code": 429, "message": "rate limited"},
            },
        )
        assert effect.runtime_state["status"] == "error"
        assert (await client.app.state.store.get_session(sid)).quotaLimit is None

    asyncio.run(exercise())


@pytest.mark.parametrize("stop", [False, True])
def test_unknown_deadline_recheck_and_stop(api, stop, monkeypatch):
    from agent_server.core.account_usage import UsageResponse, UsageSnapshot

    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "unknown")
    sid = add_session(client, device, project, "original")
    store = client.app.state.store
    published = AsyncMock()
    monkeypatch.setattr(client.app.state.timeline_broker, "publish", published)
    now = datetime.now(UTC)
    quota = {
        "state": "limited",
        "accountKey": KEY,
        "windows": [],
        "resetsAt": None,
        "externalSessionId": "original",
        "interruptedAt": (now - timedelta(seconds=1)).isoformat(),
    }

    async def persist():
        async with store._engine.begin() as conn:
            await conn.execute(
                update(db.sessions)
                .where(db.sessions.c.id == sid)
                .values(quota_json=json.dumps(quota), status="limited", takeover=1)
            )

    asyncio.run(persist())
    if stop:
        response = client.post(f"/sessions/{sid}/runtime/interrupt", headers=headers)
        assert response.status_code == 200, response.text
        assert (
            client.get(f"/sessions/{sid}/quota", headers=headers).json()["quotaLimit"][
                "state"
            ]
            == "stopped"
        )
        assert any(n.get("noticeId") == f"quota_limit_{sid}" and n["status"] == "closed" for call in published.call_args_list for n in call.args[1].get("notices", []))
        assert client.delete(f"/sessions/{sid}", headers=headers).status_code == 204
        return
    snapshot = UsageSnapshot(
        runtime="codex",
        account_key=KEY,
        account_label="aaa",
        windows=[
            {
                "kind": "five_hour",
                "usedPercent": 50,
                "remainingPercent": 50,
                "resetsAt": (now + timedelta(hours=1)).isoformat(),
                "windowDurationMins": 300,
            }
        ],
        fetched_at=now,
        stale=True,
        next_attempt_at=now.timestamp() + 60,
        bindings=[{"connectorId": device, "runtimeId": "codex"}],
    )
    service = type(
        "Usage",
        (),
        {
            "refresh": AsyncMock(),
            "snapshot": AsyncMock(
                return_value=UsageResponse(
                    snapshots=[snapshot], unavailable=[], server_time=now.isoformat()
                )
            ),
        },
    )()
    client.app.state.account_usage_service = service
    response = client.post(f"/sessions/{sid}/quota/recheck", headers=headers)
    assert response.json()["quotaLimit"]["state"] == "limited"
    snapshot.stale = False
    snapshot.account_key = "b" * 64
    assert (
        client.post(f"/sessions/{sid}/quota/recheck", headers=headers).json()[
            "quotaLimit"
        ]["state"]
        == "limited"
    )
    snapshot.account_key = KEY
    assert (
        client.post(f"/sessions/{sid}/quota/recheck", headers=headers).json()[
            "quotaLimit"
        ]["state"]
        == "ready"
    )
    assert service.refresh.call_count == 3
    assert any(n.get("noticeId") == f"quota_limit_{sid}" and n["status"] == "closed" for call in published.call_args_list for n in call.args[1].get("notices", []))



def test_limited_events_use_new_version_and_ready_events_keep_legacy_delivery():
    from agent_server.core.events import protocol_event
    limited = protocol_event("same", sequence=1, event_type="runtime.state.updated", payload={"runtimeState": {"status": "limited"}})
    ready = protocol_event("same", sequence=2, event_type="runtime.state.updated", payload={"runtimeState": {"status": "idle", "metadata": {"quotaLimit": {"state":"ready"}}}})
    assert limited.protocolVersion == "1.2" and ready.protocolVersion == "1.0"



def test_deleting_limited_session_never_recreates_it(api):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "delete-limited")
    sid = add_session(client, device, project, "original")
    async def mark():
        store = client.app.state.store
        session = await store.get_session(sid)
        await store.record_session_quota(session)
        assert (await store.get_session(sid)).status == "limited"
    asyncio.run(mark())
    assert client.delete(f"/sessions/{sid}", headers=headers).status_code == 204
    assert client.get(f"/sessions/{sid}/quota", headers=headers).status_code == 404


@pytest.mark.parametrize("quota_state", ["ready", "stopped", "resumed"])
def test_only_ready_limits_require_the_saved_native_identity(api, quota_state):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "old-quota")
    sid = add_session(client, device, project, "current-native")
    store = client.app.state.store

    async def exercise():
        now = datetime.now(UTC).isoformat()
        quota = {"state": quota_state, "externalSessionId": None, "interruptedAt": now, "resetsAt": None}
        async with store._engine.begin() as conn:
            await conn.execute(update(db.sessions).where(db.sessions.c.id == sid).values(quota_json=json.dumps(quota), takeover=1))
        session = await store.get_session(sid)
        manager = type("Rpc", (), {"request": AsyncMock(return_value={})})()
        closed = AsyncMock()
        service = SessionRunService(store, manager, None, quota_finished=closed)
        service._ensure_session_runtime_running = AsyncMock()
        service._require_session_capability = AsyncMock()
        service._read_runtime_status = AsyncMock(return_value="error")
        owner = await store.get_session_user_id(sid)
        if quota_state == "ready":
            with pytest.raises(SessionRunConflictError, match="session_resume_identity_missing"):
                await service._send_message_admitted(session, MessageCreateRequest(content="continue"), user_id=owner)
            assert not manager.request.called
        else:
            await service._send_message_admitted(session, MessageCreateRequest(content="continue"), user_id=owner)
            assert manager.request.call_args.args[1] == "session.send_message"
            assert manager.request.call_args.args[2]["externalSessionId"] == "current-native"
            if quota_state == "stopped":
                closed.assert_awaited_once()
            else:
                closed.assert_not_awaited()
    asyncio.run(exercise())


def test_expired_quota_poll_closes_notice_without_repeated_revision_bumps(api, monkeypatch):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "expired")
    sid = add_session(client, device, project, "native")
    store = client.app.state.store
    published = AsyncMock()
    monkeypatch.setattr(client.app.state.timeline_broker, "publish", published)
    async def persist():
        quota = {"state": "limited", "externalSessionId": "native", "interruptedAt": datetime.now(UTC).isoformat(), "resetsAt": (datetime.now(UTC)-timedelta(seconds=1)).isoformat()}
        async with store._engine.begin() as conn:
            await conn.execute(update(db.sessions).where(db.sessions.c.id == sid).values(quota_json=json.dumps(quota)))
    asyncio.run(persist())
    assert client.get(f"/sessions/{sid}/quota", headers=headers).json()["quotaLimit"]["state"] == "ready"
    first = asyncio.run(store.get_session_seq(sid))
    from contextvars import ContextVar
    from sqlalchemy import event
    # Background workers share this engine and may take unrelated outbox locks.
    polling = ContextVar("quota_poll_test", default=False)
    statements = []
    def capture(conn, cursor, statement, parameters, context, executemany):
        if polling.get():
            statements.append(statement.upper())
    event.listen(store._engine.sync_engine, "before_cursor_execute", capture)
    token = polling.set(True)
    try:
        assert client.get(f"/sessions/{sid}/quota", headers=headers).status_code == 200
    finally:
        polling.reset(token)
        event.remove(store._engine.sync_engine, "before_cursor_execute", capture)
    assert any("SESSIONS" in query for query in statements), statements
    assert not any("FOR UPDATE" in query or "UPDATE SESSIONS" in query for query in statements), [query for query in statements if "FOR UPDATE" in query or "UPDATE SESSIONS" in query]
    assert asyncio.run(store.get_session_seq(sid)) == first
    assert published.await_count == 1
    assert published.call_args.args[1]["notices"][0]["status"] == "closed"


def test_finishing_an_old_quota_never_closes_a_new_limit_notice():
    from types import SimpleNamespace
    async def exercise():
        old = {"state": "ready", "interruptedAt": "old"}
        newer = {"state": "limited", "interruptedAt": "new"}
        store = SimpleNamespace(finish_session_quota=AsyncMock(return_value=(old, True)), get_session=AsyncMock(return_value=SimpleNamespace(quotaLimit=newer)))
        closed = AsyncMock()
        service = SessionRunService(store, None, None, quota_finished=closed)
        assert await service.finish_quota("session", expected=old) == old
        closed.assert_not_awaited()
    asyncio.run(exercise())


def test_closed_quota_notice_uses_the_original_id_and_live_protocol():
    from types import SimpleNamespace

    from agent_server.core.events import events_from_invalidation
    from agent_server.core.models import NoticeIn
    from agent_server.core.session_quota import closed_quota_notice
    session = SimpleNamespace(id="original", runtime="codex", updatedSeq=15, quotaLimit={"state": "resumed"})
    notice = closed_quota_notice(session)
    assert NoticeIn.model_validate(notice).status == "closed"
    events = events_from_invalidation({"sessionId": session.id, "nextSeq": 15, "notices": [notice]})
    assert len(events) == 1 and events[0].type == "runtime.notice.updated"
    assert events[0].payload["notice"]["noticeId"] == "quota_limit_original"
    assert events[0].payload["notice"]["status"] == "closed"


def test_ready_limit_without_saved_identity_can_be_explicitly_stopped_and_sent(api):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "ready-escape")
    sid = add_session(client, device, project, "native-now")
    store = client.app.state.store
    async def exercise():
        quota = {"state": "ready", "externalSessionId": None, "resetsAt": None, "interruptedAt": datetime.now(UTC).isoformat()}
        async with store._engine.begin() as conn:
            await conn.execute(update(db.sessions).where(db.sessions.c.id == sid).values(quota_json=json.dumps(quota), takeover=1))
        manager = type("Rpc", (), {"request": AsyncMock(return_value={})})()
        service = SessionRunService(store, manager, None)
        service._ensure_session_runtime_running = AsyncMock()
        service._require_session_capability = AsyncMock()
        service._read_runtime_status = AsyncMock(return_value="idle")
        owner = await store.get_session_user_id(sid)
        session = await store.get_session(sid)
        with pytest.raises(SessionRunConflictError, match="session_resume_identity_missing"):
            await service._send_message_admitted(session, MessageCreateRequest(content="continue"), user_id=owner)
        assert (await service.interrupt_session(sid, user_id=owner)).ok
        assert (await store.get_session(sid)).quotaLimit["state"] == "stopped"
        manager.request.assert_not_awaited()
        await service._send_message_admitted(session, MessageCreateRequest(content="continue"), user_id=owner)
        assert manager.request.call_args.args[2]["externalSessionId"] == "native-now"
        assert (await store.get_session(sid)).quotaLimit["state"] == "resumed"
    asyncio.run(exercise())


def test_concurrent_quota_completion_publishes_only_one_close(api):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "concurrent-ready")
    sid = add_session(client, device, project, "native")
    store = client.app.state.store
    async def exercise():
        quota = {"state": "limited", "externalSessionId": "native", "resetsAt": None, "interruptedAt": datetime.now(UTC).isoformat()}
        async with store._engine.begin() as conn:
            await conn.execute(update(db.sessions).where(db.sessions.c.id == sid).values(quota_json=json.dumps(quota)))
        closed = AsyncMock()
        service = SessionRunService(store, None, None, quota_finished=closed)
        result = await asyncio.gather(service.finish_quota(sid, expected=quota), service.finish_quota(sid, expected=quota))
        assert all(value["state"] == "ready" for value in result)
        closed.assert_awaited_once()
    asyncio.run(exercise())


def test_ready_quota_does_not_bypass_interrupting_an_active_runtime(api):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "ready-running")
    sid = add_session(client, device, project, "native")
    store = client.app.state.store
    async def exercise():
        quota = {"state": "ready", "externalSessionId": "native", "resetsAt": None, "interruptedAt": datetime.now(UTC).isoformat()}
        async with store._engine.begin() as conn:
            await conn.execute(update(db.sessions).where(db.sessions.c.id == sid).values(quota_json=json.dumps(quota), status="running", takeover=1))
        manager = type("Rpc", (), {"request": AsyncMock(return_value={})})()
        service = SessionRunService(store, manager, None)
        service._ensure_session_runtime_running = AsyncMock()
        service._require_session_capability = AsyncMock()
        owner = await store.get_session_user_id(sid)
        assert (await service.interrupt_session(sid, user_id=owner)).ok
        assert manager.request.call_args.args[1] == "session.interrupt"
        assert (await store.get_session(sid)).quotaLimit["state"] == "ready"
    asyncio.run(exercise())
