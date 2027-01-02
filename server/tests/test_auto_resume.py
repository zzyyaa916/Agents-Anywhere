import asyncio
import json
import os
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import update
from test_account_usage import KEY, seed
from test_connector_deletion import api as api_fixture
from test_connector_deletion import create_device, create_project

from agent_server.api.auto_resume import service as factory
from agent_server.core.auto_resume import QueueSync
from agent_server.core.models import MessageCreateRequest, TimelineItemIn
from agent_server.infra.db import schema as db
from agent_server.services.auto_resume.service import AutoResumeService
from agent_server.services.connector_notifications import (
    SessionStateNotificationHandler,
    TimelineNotificationHandler,
)
from agent_server.services.session_run import SessionRunService

api = api_fixture


@pytest.fixture(autouse=True)
def disable_worker(monkeypatch):
    # Start the lifespan task but gate its sweeps. Each test owns its clock.
    async def paused_worker(factory):
        await asyncio.Event().wait()

    monkeypatch.setenv("AGENT_SERVER_AUTO_RESUME_POLLING", "1")
    monkeypatch.setattr("agent_server.services.auto_resume.service.run_auto_resumes", paused_worker)


@pytest.fixture
def setup(api, monkeypatch):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "auto-resume")
    store = client.app.state.store
    now = [time.time()]
    usage = SimpleNamespace(
        refresh=AsyncMock(), manual_refresh=AsyncMock(), snapshot=AsyncMock(),
        codex_resume_usage=AsyncMock(return_value=None),
    )
    rpc = SimpleNamespace(
        is_online=AsyncMock(return_value=True),
        expire_stale=AsyncMock(return_value=[]),
        close=AsyncMock(),
        request=AsyncMock(return_value={"ok": True}),
    )
    runs = SessionRunService(store, rpc, None)
    runs._ensure_session_runtime_running = AsyncMock()
    runs._require_session_capability = AsyncMock()
    runs._read_runtime_status = AsyncMock(return_value="error")

    async def confirm(session, quota):
        await runs.finish_quota(session.id, expected=quota)
        return True

    confirm_spy = AsyncMock(side_effect=confirm)
    svc = AutoResumeService(
        store, rpc, runs, usage, confirm_spy, available=True, clock=lambda: now[0]
    )
    return SimpleNamespace(
        client=client,
        headers=headers,
        device=device,
        project=project,
        store=store,
        clock=now,
        usage=usage,
        rpc=rpc,
        runs=runs,
        svc=svc,
        confirm=confirm_spy,
    )


def prepare(s, runtime="codex"):
    async def go():
        await seed(s.store, s.device, runtime)
        session = await s.store.create_session(
            connector_id=s.device,
            project_id=s.project,
            runtime=runtime,
            runtime_id=runtime,
            external_session_id="native-original",
            title="working",
            cwd=None,
            takeover=True,
        )
        return session

    session = asyncio.run(go())
    s.sid = session.id
    s.user = asyncio.run(s.store.get_session_user_id(s.sid))
    s.runtime = runtime
    from connector.runtimes.codex.domain.notices import CodexNoticeRegistry
    from connector.runtimes.codex.runtime import CodexRuntime
    from connector.server.runtime_session_rpc import read_session_notices

    s.registry = CodexNoticeRegistry()
    native = SimpleNamespace(
        _notices=s.registry, host=SimpleNamespace(notice_upsert=AsyncMock())
    )
    native.get_session_notices = AsyncMock(
        side_effect=lambda *args: s.registry.current_for_session(s.sid)
    )

    async def recover(*args, **kwargs):
        return (
            await CodexRuntime.recover_quota_notices(native, *args, **kwargs)
            if runtime == "codex"
            else ()
        )

    native.recover_quota_notices = recover
    s.native = native
    s.ack = True

    async def request(connector, method, params, **kwargs):
        if method == "session.notices":
            if not s.ack:
                return {"notices": [], "quotaRecoveryApplied": False}
            return await read_session_notices(native, params)
        return {"ok": True}

    s.rpc.request.side_effect = request
    s.client.app.state.rpc = s.rpc
    actual = factory(SimpleNamespace(app=s.client.app))
    assert actual.available
    s.confirm = AsyncMock(wraps=actual.confirm)
    s.svc.confirm = s.confirm
    return session


def interrupt(s, *, quota=True, code=None):
    async def go():
        await s.store.start_active_run(
            session_id=s.sid,
            runtime=s.runtime,
            params={"clientMessageId": "initial-user-message"},
        )
        q = {
            "state": "limited",
            "accountKey": KEY,
            "windows": ["five_hour"],
            "resetsAt": datetime.fromtimestamp(s.clock[0] + 120, UTC).isoformat(),
            "interruptedAt": datetime.fromtimestamp(s.clock[0], UTC).isoformat(),
            "externalSessionId": "native-original",
        }
        async with s.store._engine.begin() as conn:
            await conn.execute(
                update(db.sessions)
                .where(db.sessions.c.id == s.sid)
                .values(quota_json=json.dumps(q) if quota else None)
            )
        from connector.runtime_protocol import SessionNotice

        q.update(noticeId="native-quota", episode="episode-" + str(s.clock[0]))
        if s.runtime == "codex":
            s.registry.upsert(
                SessionNotice(
                    notice_id="native-quota",
                    session_id=s.sid,
                    runtime="codex",
                    type="interaction",
                    title="Quota",
                    message="You've hit your usage limit. Upgrade to Pro",
                    interaction_type="execution_error",
                    blocking={"scope": "session", "targetId": s.sid},
                    metadata={"quotaEpisode": q["episode"]},
                )
            )
        async with s.store._engine.begin() as conn:
            await conn.execute(
                update(db.sessions)
                .where(db.sessions.c.id == s.sid)
                .values(quota_json=json.dumps(q) if quota else None)
            )
        original = s.store.record_session_quota
        s.store.record_session_quota = AsyncMock(return_value=q)
        try:
            await SessionStateNotificationHandler(s.store).apply(
                connector_id=s.device,
                method="session.state.updated",
                params={
                    "sessionId": s.sid,
                    "runtime": s.runtime,
                    "runtimeId": s.runtime,
                    "externalSessionId": "native-original",
                    "status": "error",
                    "error": {
                        "code": code
                        or ("usage_limit_exceeded" if quota else "ordinary_error")
                    },
                    "metadata": {"quotaLimited": quota},
                },
            )
        finally:
            s.store.record_session_quota = original
        return (await s.store.auto_resume_view(s.sid))["pending"]

    return asyncio.run(go())


def positive(s, remaining=100):
    now = datetime.fromtimestamp(s.clock[0] + 1, UTC)
    s.usage.snapshot.return_value = SimpleNamespace(
        snapshots=[
            SimpleNamespace(
                runtime="claude_code" if s.runtime == "claude" else "codex",
                account_key=KEY,
                stale=False,
                fetched_at=now,
                bindings=[SimpleNamespace(connector_id=s.device, runtime_id=s.runtime)],
                windows=[
                    SimpleNamespace(
                        kind="five_hour",
                        remaining_percent=remaining,
                        resets_at=now + timedelta(hours=5),
                        received_at=now,
                    )
                ],
            )
        ]
    )


    if s.runtime == "codex":
        sample = s.usage.snapshot.return_value.snapshots[0]
        sample.error_code = None
        sample.windows[0].model_scope = None
        s.usage.codex_resume_usage.return_value = sample


def advance(s, event, seconds=301):
    s.clock[0] += seconds
    positive(s)
    asyncio.run(s.svc.step(event["id"]))
    return asyncio.run(s.store.auto_resume_view(s.sid))


@pytest.mark.parametrize("runtime", ["codex", "claude"])
def test_quota_confirmed_then_resume_exactly_once(runtime, setup):
    s = setup
    prepare(s, runtime)
    event = interrupt(s)
    work = {"native-original": "interrupted"}
    transport = s.rpc.request.side_effect

    async def resume_work(connector, method, params, **kwargs):
        if method == "session.send_message":
            assert work[params["externalSessionId"]] == "interrupted"
            work[params["externalSessionId"]] = "finished"
        if transport:
            return await transport(connector, method, params, **kwargs)
        return {"ok": True}

    s.rpc.request.side_effect = resume_work
    s.clock[0] += 301
    positive(s, 0)
    asyncio.run(s.svc.step(event["id"]))
    s.rpc.request.assert_not_awaited()
    s.confirm.assert_not_awaited()
    data = advance(s, event)
    assert data["pending"]["state"] == "sent", data
    assert (
        len(
            [
                c
                for c in s.rpc.request.call_args_list
                if c.args[1] == "session.send_message"
            ]
        )
        == 1
    )
    assert s.rpc.request.call_args.args[2]["externalSessionId"] == "native-original"
    assert "被限额打断的工作" in s.rpc.request.call_args.args[2]["content"]
    assert work["native-original"] == "finished"
    advance(s, event)
    assert (
        len(
            [
                c
                for c in s.rpc.request.call_args_list
                if c.args[1] == "session.send_message"
            ]
        )
        == 1
    )
    items, _ = asyncio.run(
        s.store.list_timeline_since(session_id=s.sid, after_seq=0, limit=100)
    )
    assert any(
        i.role == "system" and i.content.get("text") == "限额恢复后自动续跑"
        for i in items
    )


def test_original_queue_takes_priority_and_manual_retry_dedupes(setup):
    s = setup
    prepare(s)
    event = interrupt(s)
    payload = QueueSync(
        origin="test-origin",
        revision=1,
        items=[
            {
                "id": "queued-user-id",
                "content": "用户原话：先检查测试，保留中文\n第二行",
                "attachments": [],
            }
        ],
    )
    asyncio.run(s.store.sync_resume_queue(s.sid, payload))
    data = advance(s, event)
    params = s.rpc.request.call_args.args[2]
    assert (
        params["content"] == payload.items[0].content
        and params["clientMessageId"] == "queued-user-id"
    )
    assert data["queue"][0]["state"] == "sent"
    asyncio.run(s.store.clear_active_run(s.sid))
    result = asyncio.run(
        s.runs.send_message(s.sid, payload.items[0].message(), user_id=s.user)
    )
    assert (
        result.ok
        and result.result["queueConsumed"]
        and len(
            [
                c
                for c in s.rpc.request.call_args_list
                if c.args[1] == "session.send_message"
            ]
        )
        == 1
    )


@pytest.mark.parametrize("action", ["message", "stop", "disable", "native"])
def test_user_intervention_cancels_pending(setup, action):
    s = setup
    prepare(s)
    event = interrupt(s)

    async def go():
        if action == "message":
            try:
                await s.runs.send_message(
                    s.sid, MessageCreateRequest(content="新指令"), user_id=s.user
                )
            except Exception as exc:  # noqa: BLE001 - assert the existing quota rejection
                assert (
                    "quota" in str(exc).lower()
                    or getattr(exc, "status_code", None) == 409
                )
        elif action == "stop":
            await s.runs.interrupt_session(s.sid, user_id=s.user)
        elif action == "disable":
            await s.store.cancel_auto_resume(s.sid, enabled=False)
        else:
            await s.store.upsert_timeline_item(
                session_id=s.sid,
                item=TimelineItemIn(
                    id="native-user-interruption",
                    sessionId=s.sid,
                    type="message",
                    role="user",
                    status="done",
                    content={"text": "外部 CLI 用户插话"},
                    source={"runtime": "codex"},
                    orderSeq=0,
                    contentHash="native",
                ),
                append=True,
            )

    asyncio.run(go())
    data = advance(s, event)
    assert data["pending"]["state"] == "cancelled", data
    assert not any(
        c.args[1] == "session.send_message" for c in s.rpc.request.call_args_list
    )


def test_three_continuations_then_cap_and_notification(setup):
    s = setup
    prepare(s)
    for _ in range(3):
        event = interrupt(s)
        assert advance(s, event)["pending"]["state"] == "sent"
    event = interrupt(s)
    assert event["state"] == "capped"
    advance(s, event)
    assert (
        len(
            [
                c
                for c in s.rpc.request.call_args_list
                if c.args[1] == "session.send_message"
            ]
        )
        == 3
    )
    items, _ = asyncio.run(
        s.store.list_timeline_since(session_id=s.sid, after_seq=0, limit=100)
    )
    assert any("已达 3 次" in i.content.get("text", "") for i in items)


def test_restart_wait_and_concurrent_workers_only_one_delivery(setup):
    s = setup
    prepare(s)
    event = interrupt(s)
    # Fresh repository/engine and service share only durable database state.
    reopened = type(s.store)(
        db_url=os.environ["AGENT_SERVER_TEST_DB_URL"], file_storage=s.store.files
    )
    other = AutoResumeService(
        reopened,
        s.rpc,
        s.runs,
        s.usage,
        s.confirm,
        available=True,
        clock=lambda: s.clock[0],
    )
    s.clock[0] += 301
    positive(s)

    async def go():
        await asyncio.gather(s.svc.step(event["id"]), other.step(event["id"]))

    asyncio.run(go())
    assert (
        len(
            [
                c
                for c in s.rpc.request.call_args_list
                if c.args[1] == "session.send_message"
            ]
        )
        == 1
    )
    s.svc = other
    advance(s, event)
    assert (
        len(
            [
                c
                for c in s.rpc.request.call_args_list
                if c.args[1] == "session.send_message"
            ]
        )
        == 1
    )


@pytest.mark.parametrize("runtime", ["codex", "claude", "dsh"])
def test_ordinary_errors_never_mark_or_resume(setup, runtime):
    s = setup
    prepare(s, runtime)
    assert interrupt(s, quota=False) is None
    assert asyncio.run(s.store.due_auto_resumes(s.clock[0] + 1000)) == []
    s.rpc.request.assert_not_awaited()


def test_dsh_account_quota_marked_but_balance_detector_unconnected(setup):
    s = setup
    prepare(s, "dsh")
    event = interrupt(s, quota=False, code="ACCOUNT_QUOTA")
    assert event["state"] == "waiting" and event["type"] == "balance"
    assert advance(s, event)["pending"]["state"] == "unsupported"
    assert not asyncio.run(s.svc.view(s.sid, user_id=s.user))["available"]
    s.usage.refresh.assert_not_awaited()
    s.rpc.request.assert_not_awaited()


@pytest.mark.parametrize("recovery_available", [True, False])
def test_recovery_availability_and_queue_owner_checks(setup, monkeypatch, recovery_available):
    s = setup
    prepare(s)
    if not recovery_available:
        monkeypatch.setattr("agent_server.core.session_quota.quota_recovery_directive", None)
    service = factory(SimpleNamespace(app=s.client.app))
    assert service.available is recovery_available
    data = s.client.get(f"/sessions/{s.sid}/auto-resume", headers=s.headers)
    assert data.status_code == 200 and data.json()["available"] == service.available
    assert (
        s.client.patch(
            f"/sessions/{s.sid}/auto-resume", headers=s.headers, json={"enabled": False}
        ).json()["enabled"]
        is False
    )
    assert (
        s.client.get("/sessions/unknown/auto-resume", headers=s.headers).status_code
        == 404
    )


def test_ready_server_deadline_still_requires_recovery_ack(setup):
    s = setup
    prepare(s)
    event = interrupt(s)

    async def ready():
        session = await s.store.get_session(s.sid)
        value = {
            **session.quotaLimit,
            "resetsAt": (datetime.now(UTC) - timedelta(seconds=1)).isoformat(),
        }
        async with s.store._engine.begin() as conn:
            await conn.execute(
                update(db.sessions)
                .where(db.sessions.c.id == s.sid)
                .values(quota_json=json.dumps(value))
            )

    asyncio.run(ready())
    s.usage.snapshot.return_value = SimpleNamespace(snapshots=[])
    s.ack = False
    s.clock[0] += 301
    asyncio.run(s.svc.step(event["id"]))
    assert not any(
        c.args[1] == "session.send_message" for c in s.rpc.request.call_args_list
    )
    s.ack = True
    s.clock[0] += 301
    asyncio.run(s.svc.step(event["id"]))
    assert not any(c.args[1] == "session.send_message" for c in s.rpc.request.call_args_list)
    s.ack = False
    advance(s, event)
    assert not any(c.args[1] == "session.send_message" for c in s.rpc.request.call_args_list)
    s.ack = True
    advance(s, event)
    assert (
        len(
            [
                c
                for c in s.rpc.request.call_args_list
                if c.args[1] == "session.send_message"
            ]
        )
        == 1
    )


def test_unknown_dispatch_after_restart_is_not_replayed(setup):
    s = setup
    prepare(s)
    event = interrupt(s)
    s.clock[0] += 301
    positive(s)
    # Persist the dispatch intent, then simulate a process dying before receiving its result.
    assert asyncio.run(s.store.authorize_auto_resume(event["id"]))
    asyncio.run(s.svc.step(event["id"]))
    assert asyncio.run(s.store.auto_resume_view(s.sid))["pending"]["state"] == "unknown"
    s.rpc.request.assert_not_awaited()


def test_wait_is_bounded_and_poll_interval_is_enforced(setup):
    s = setup
    prepare(s, "claude")
    event = interrupt(s)
    positive(s, 0)
    asyncio.run(s.svc.step(event["id"]))
    assert asyncio.run(s.store.due_auto_resumes(s.clock[0] + 299)) == []
    s.clock[0] = event["createdAt"] + 8 * 86400 + 1
    asyncio.run(s.svc.step(event["id"]))
    assert asyncio.run(s.store.auto_resume_view(s.sid))["pending"]["state"] == "expired"
    s.rpc.request.assert_not_awaited()


def test_disable_during_confirmation_wins_before_dispatch(setup):
    s = setup
    prepare(s)
    event = interrupt(s)

    async def cancel(session, quota):
        await s.store.cancel_auto_resume(s.sid, enabled=False)
        return True

    s.svc.confirm = cancel
    assert advance(s, event)["pending"]["state"] == "cancelled"
    s.rpc.request.assert_not_awaited()


def test_queue_revision_content_and_ownership_are_checked(setup):
    s = setup
    prepare(s)
    path = f"/sessions/{s.sid}/auto-resume/queue"
    body = {
        "origin": "test-origin",
        "revision": 1,
        "items": [{"id": "stable-message", "content": "original", "attachments": []}],
    }
    assert s.client.put(path, headers=s.headers, json=body).status_code == 200
    bad = {**body, "items": [{**body["items"][0], "content": "changed"}]}
    assert s.client.put(path, headers=s.headers, json=bad).status_code == 409
    assert (
        s.client.put(path, headers=s.headers, json={**bad, "revision": 2}).status_code
        == 409
    )
    # Stale requests cannot resurrect an explicitly removed queued message.
    assert (
        s.client.put(
            path, headers=s.headers, json={**body, "revision": 2, "items": []}
        ).status_code
        == 200
    )
    assert (
        s.client.put(path, headers=s.headers, json=body).json()["queue"][0]["state"]
        == "cancelled"
    )
    assert (
        s.client.put(
            "/sessions/unknown/auto-resume/queue", headers=s.headers, json=body
        ).status_code
        == 404
    )


def test_real_signal_keeps_c3_notice_episode_and_closes_native_blocker(setup):
    from connector.runtime_protocol import SessionNotice

    from agent_server.core.account_usage import UsageCollection, UsageIdentity

    s = setup
    prepare(s)

    async def go():
        source = next(
            x
            for x in await s.store.account_usage_sources(s.user)
            if x["connector_id"] == s.device
        )
        await s.store.claim_usage_discovery(source, s.clock[0])
        await s.store.save_usage_identity(
            source, UsageIdentity(runtime="codex", account_key=KEY)
        )
        row = (await s.store.account_usage_rows(s.user))[0]
        token = await s.store.claim_account_usage(row, s.clock[0])
        data = UsageCollection(
            runtime="codex",
            account_key=KEY,
            windows=[
                {
                    "kind": "five_hour",
                    "usedPercent": 100,
                    "remainingPercent": 0,
                    "resetsAt": datetime.fromtimestamp(
                        s.clock[0] + 120, UTC
                    ).isoformat(),
                    "windowDurationMins": 300,
                }
            ],
            fetched_at=datetime.fromtimestamp(s.clock[0], UTC),
            stale=False,
        )
        await s.store.finish_account_usage(row, token, data, s.clock[0])
        await s.store.start_active_run(
            session_id=s.sid,
            runtime="codex",
            params={"clientMessageId": "initial-user-message"},
        )
        s.registry.upsert(
            SessionNotice(
                notice_id="wire-limit",
                session_id=s.sid,
                runtime="codex",
                type="interaction",
                title="Quota",
                message="You've hit your usage limit",
                interaction_type="execution_error",
                blocking={"scope": "session", "targetId": s.sid},
                metadata={"quotaEpisode": "wire-episode"},
            )
        )
        await SessionStateNotificationHandler(s.store).apply(
            connector_id=s.device,
            method="session.state.updated",
            params={
                "sessionId": s.sid,
                "runtime": "codex",
                "runtimeId": "codex",
                "externalSessionId": "native-original",
                "status": "error",
                "error": {"code": "usage_limit_exceeded"},
                "metadata": {
                    "quotaLimited": True,
                    "notice_id": "wire-limit",
                    "quota_episode": "wire-episode",
                },
            },
        )
        return (await s.store.auto_resume_view(s.sid))["pending"]

    event = asyncio.run(go())
    assert (
        event["quota"]["episode"] == "wire-episode"
        and event["quota"]["noticeId"] == "wire-limit"
    )
    data = advance(s, event)
    assert data["pending"]["state"] == "sent", json.dumps(data, default=str)
    assert s.registry.get("wire-limit").status == "closed"


def test_native_user_intervention_during_confirmation_cancels_dispatch(setup):
    s = setup
    prepare(s)
    event = interrupt(s)

    async def intervene(session, quota):
        item = TimelineItemIn(
            id="native-user-during-confirm",
            sessionId=s.sid,
            type="message",
            role="user",
            status="done",
            content={"text": "换一个任务"},
            source={"runtime": "codex", "sessionId": "native-original"},
            orderSeq=1,
            contentHash="user-change",
        )
        await TimelineNotificationHandler(s.store).apply(
            connector_id=s.device,
            method="timeline.itemUpsert",
            params={
                "sessionId": s.sid,
                "runtime": "codex",
                "runtimeId": "codex",
                "item": item.model_dump(mode="json"),
            },
        )
        return True

    s.svc.confirm = intervene
    assert advance(s, event)["pending"]["state"] == "cancelled"
    assert not any(
        c.args[1] == "session.send_message" for c in s.rpc.request.call_args_list
    )


def test_reenable_rearms_disabled_interruption_but_not_explicit_stop(setup):
    s = setup
    prepare(s)
    event = interrupt(s)
    asyncio.run(s.store.cancel_auto_resume(s.sid, enabled=False))
    assert asyncio.run(s.store.auto_resume_view(s.sid))["pending"]["state"] == "cancelled"
    asyncio.run(s.store.cancel_auto_resume(s.sid, enabled=True))
    rearmed = asyncio.run(s.store.auto_resume_view(s.sid))["pending"]
    assert rearmed["id"] == event["id"]
    assert rearmed["state"] == "waiting"
    assert asyncio.run(s.store.authorize_auto_resume(
        rearmed["id"], expected_generation=event["generation"],
    )) is None
    asyncio.run(s.store.cancel_auto_resume(s.sid, enabled=False))
    asyncio.run(s.store.cancel_auto_resume(s.sid, stopped=True))
    asyncio.run(s.store.cancel_auto_resume(s.sid, enabled=True))
    assert asyncio.run(s.store.auto_resume_view(s.sid))["pending"]["state"] == "cancelled"


@pytest.mark.parametrize("switch", [False, True])
def test_codex_resume_same_thread_after_weekly_wait_or_account_change(setup, switch):
    from agent_server.services.account_usage import AccountUsageService

    s = setup
    prepare(s)
    event = interrupt(s)
    s.svc.usage = AccountUsageService(s.store, s.rpc, clock=lambda: s.clock[0])
    previous = s.rpc.request.side_effect
    account = KEY
    remaining = 0

    async def request(connector, method, params, **kwargs):
        if method == "accountUsage.resume":
            assert connector == s.device and params["sessionId"] == s.sid
            assert params["runtimeId"] == "codex" and params["externalSessionId"] == "native-original"
            return {
                "runtime": "codex", "accountKey": account, "stale": False,
                "fetchedAt": datetime.fromtimestamp(s.clock[0], UTC).isoformat(),
                "windows": [{
                    "kind": kind, "remainingPercent": left, "usedPercent": 100 - left,
                    "resetsAt": datetime.fromtimestamp(s.clock[0] + minutes * 60, UTC).isoformat(),
                    "windowDurationMins": minutes,
                } for kind, minutes, left in (("five_hour", 300, 80), ("weekly", 10080, remaining))],
            }
        return await previous(connector, method, params, **kwargs)

    s.rpc.request.side_effect = request
    assert advance(s, event, 121)["pending"]["state"] == "waiting"
    if switch:
        account = "b" * 64
        assert advance(s, event, 61)["pending"]["state"] == "waiting"
    remaining = 90
    result = advance(s, event, 61 if switch else 6 * 86400)
    assert result["pending"]["state"] == "sent"
    advance(s, event)
    sends = [c.args[2] for c in s.rpc.request.call_args_list if c.args[1] == "session.send_message"]
    assert len(sends) == 1
    assert sends[0]["resumeAccountKey"] == account
    assert sends[0]["externalSessionId"] == "native-original"
    assert sends[0]["autoResetAccountBinding"] is False
    assert not any(c.args[1] in {"session.create", "codexUsage.consume"} for c in s.rpc.request.call_args_list)


@pytest.mark.parametrize("cause", ["stale", "old", "future", "before", "expired", "unknown", "busy", "missing"])
def test_codex_resume_does_not_guess_after_switch(setup, cause):
    s = setup
    prepare(s)
    event = interrupt(s)
    s.clock[0] += 301
    positive(s)
    sample = s.usage.codex_resume_usage.return_value
    sample.account_key = "b" * 64
    if cause == "stale":
        sample.stale = True
    elif cause in {"old", "future", "before"}:
        sample.fetched_at = datetime.fromtimestamp(s.clock[0] + {"old": -121, "future": 60, "before": -301}[cause], UTC)
    elif cause == "expired":
        sample.windows[0].resets_at = datetime.fromtimestamp(s.clock[0] - 1, UTC)
    elif cause == "unknown":
        sample.error_code = "unsupported_auth"
    elif cause == "busy":
        s.runs._read_runtime_status.return_value = "running"
    elif cause == "missing":
        sample.account_key = None
    asyncio.run(s.svc.step(event["id"]))
    s.confirm.assert_not_awaited()
    assert not any(c.args[1] == "session.send_message" for c in s.rpc.request.call_args_list)


def test_late_confirmation_cannot_undo_explicit_stop(setup):
    s = setup
    prepare(s)
    event = interrupt(s)
    confirm = s.svc.confirm

    async def stop_then_confirm(session, quota):
        await s.runs.interrupt_session(session.id, user_id=s.user)
        return await confirm(session, quota)

    s.svc.confirm = stop_then_confirm
    assert advance(s, event)["pending"]["state"] == "cancelled"
    assert asyncio.run(s.store.get_session(s.sid)).quotaLimit["state"] == "stopped"
    assert not any(c.args[1] == "session.send_message" for c in s.rpc.request.call_args_list)

def test_claude_weekly_recovery_waits_for_limited_window_and_idle_device(setup):
    s = setup
    prepare(s, "claude")
    event = interrupt(s)

    async def weekly():
        session = await s.store.get_session(s.sid)
        quota = {**session.quotaLimit, "windows": ["seven_day"], "resetsAt": None}
        async with s.store._engine.begin() as conn:
            await conn.execute(update(db.sessions).where(db.sessions.c.id == s.sid)
                               .values(quota_json=json.dumps(quota)))

    asyncio.run(weekly())
    # Five-hour quota alone cannot clear a blocked seven-day window.
    assert advance(s, event, 6 * 86400)["pending"]["state"] == "waiting"
    for status, key, expected in [
        ("idle", "b" * 64, "waiting"),
        ("running", KEY, "waiting"),
        ("idle", KEY, "sent"),
    ]:
        s.clock[0] += 301
        positive(s)
        sample = s.usage.snapshot.return_value.snapshots[0]
        sample.account_key = key
        sample.windows[0].kind = "seven_day"
        s.runs._read_runtime_status.return_value = status
        asyncio.run(s.svc.step(event["id"]))
        assert asyncio.run(s.store.auto_resume_view(s.sid))["pending"]["state"] == expected
    assert sum(c.args[1] == "session.send_message" for c in s.rpc.request.call_args_list) == 1
