import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from agent_server.api.scheduled_jobs import service
from agent_server.core.scheduled_jobs import JobCreate
from agent_server.services.scheduled_jobs import ScheduledJobsService
from test_task_groups import api as api  # noqa: PLC0414
from test_task_groups import setup as task_setup_fixture

task_setup = task_setup_fixture


@pytest.fixture(autouse=True)
def disable_worker(monkeypatch):
    monkeypatch.setenv("AGENT_SERVER_SCHEDULED_JOBS", "0")


@pytest.fixture
def setup(task_setup, monkeypatch):
    s = task_setup
    s.now = datetime(2026, 12, 3, 0, 0, tzinfo=UTC)
    session = asyncio.run(
        s.store.create_session(
            connector_id=s.request.get("connectorId")
            or asyncio.run(
                s.store.get_project(s.request["projectId"], user_id=s.user_id)
            ).connectorId,
            project_id=s.request["projectId"],
            user_id=s.user_id,
            runtime="codex",
            runtime_id="codex",
            external_session_id="native",
            title="Scheduled",
            cwd=None,
            takeover=True,
        )
    )
    s.sid = session.id
    monkeypatch.setattr(
        s.store,
        "get_device_runtime",
        AsyncMock(
            return_value={
                "runtimeType": "codex",
                "status": "running",
                "available": True,
            }
        ),
    )
    s.rpc = SimpleNamespace(
        is_online=AsyncMock(return_value=True),
        request=AsyncMock(return_value={"state": {"status": "idle"}}),
    )
    s.runs = SimpleNamespace(
        send_message=AsyncMock(return_value=SimpleNamespace(ok=True)),
        finish_quota=AsyncMock(),
    )
    s.jobs = ScheduledJobsService(
        s.store,
        s.rpc,
        s.runs,
        clock=lambda: s.now,
        confirm_recovery=AsyncMock(return_value=True),
    )
    s.client.app.dependency_overrides[service] = lambda: s.jobs
    return s


def create(s, kind="once", **schedule):
    return asyncio.run(
        s.jobs.create(
            JobCreate(
                sessionId=s.sid,
                content="do work",
                schedule={"kind": kind, "startsAt": s.now.isoformat(), **schedule},
            ),
            s.user_id,
        )
    )


def jobs(s):
    return asyncio.run(s.store.list_scheduled_jobs(s.user_id))


def tick(s, count=1):
    for _ in range(count):
        asyncio.run(s.jobs.step())


@pytest.mark.parametrize("kind", ["once", "daily", "weekly", "interval"])
def test_fake_clock_trigger_restart_and_disable(setup, kind):
    s = setup
    row = create(
        s,
        kind,
        **(
            {"weekday": 3}
            if kind == "weekly"
            else {"intervalSeconds": 60}
            if kind == "interval"
            else {}
        ),
    )
    tick(s, 2)
    assert s.runs.send_message.await_count == 1
    s.jobs = ScheduledJobsService(
        s.store,
        s.rpc,
        s.runs,
        clock=lambda: s.now,
        confirm_recovery=AsyncMock(return_value=True),
    )
    tick(s)
    assert s.runs.send_message.await_count == 1
    asyncio.run(s.store.update_scheduled_job(row["id"], s.user_id, enabled=False))
    s.now += timedelta(days=8)
    tick(s)
    assert s.runs.send_message.await_count == 1
    assert len(jobs(s)[0]["occurrences"]) == 1


@pytest.mark.parametrize(
    ("delay", "state", "calls"), [(3600, "succeeded", 1), (3601, "skipped", 0)]
)
def test_missed_run_leaves_timeline(setup, delay, state, calls):
    s = setup
    create(s)
    s.now += timedelta(seconds=delay)
    tick(s)
    assert jobs(s)[0]["occurrences"][0]["state"] == state
    assert s.runs.send_message.await_count == calls
    page = asyncio.run(s.store.list_timeline_latest(session_id=s.sid, limit=100))
    assert "定时任务" in str(page)


def test_quota_wait_recovery_exactly_once(setup):
    s = setup
    create(s)
    s.rpc.request.return_value = {"state": {"status": "limited"}}
    tick(s)
    assert jobs(s)[0]["occurrences"][0]["state"] == "waiting_recovery"
    assert not s.runs.send_message.await_count
    s.now += timedelta(seconds=31)
    s.rpc.request.return_value = {"state": {"status": "idle"}}
    tick(s, 3)
    assert s.runs.send_message.await_count == 1


def test_unknown_receipt_stays_unknown_until_user_retry(setup):
    s = setup
    row = create(s)
    s.runs.send_message.side_effect = TimeoutError("lost")
    tick(s)
    occurrence = jobs(s)[0]["occurrences"][0]
    assert occurrence["state"] == "outcome_unknown"
    s.now += timedelta(hours=2)
    tick(s, 3)
    assert s.runs.send_message.await_count == 1
    asyncio.run(
        s.store.retry_scheduled_occurrence(
            row["id"], occurrence["id"], s.user_id, s.now
        )
    )
    s.runs.send_message.side_effect = None
    tick(s)
    assert s.runs.send_message.await_count == 2


def test_connector_and_runtime_credentials_cannot_mutate(setup):
    from agent_server.core.auth import create_signed_token

    s = setup
    row = create(s)
    for kind in ("connector", "runtime"):
        token = create_signed_token(kind, {"sub": s.user_id}, 300)
        headers = {"Authorization": "Bearer " + token}
        for method, path, body in [
            (
                "post",
                "/api/v2/scheduled-jobs",
                {
                    "sessionId": s.sid,
                    "content": "bad",
                    "schedule": {"kind": "once", "startsAt": s.now.isoformat()},
                },
            ),
            ("patch", "/api/v2/scheduled-jobs/" + row["id"], {"enabled": False}),
            ("delete", "/api/v2/scheduled-jobs/" + row["id"], None),
        ]:
            response = s.client.request(method, path, headers=headers, json=body)
            assert response.status_code == 401, response.text


def test_restart_with_dispatch_fence_never_replays(setup):
    s = setup
    create(s)
    asyncio.run(s.store.materialize_scheduled_jobs(s.now))
    occurrence = asyncio.run(s.store.claim_scheduled_occurrence(s.now))
    occurrence["state"] = "dispatching"
    asyncio.run(s.store.reserve_scheduled_dispatch(occurrence, s.now))
    s.now += timedelta(seconds=901)
    s.jobs = ScheduledJobsService(s.store, s.rpc, s.runs, clock=lambda: s.now)
    tick(s, 3)
    assert jobs(s)[0]["occurrences"][0]["state"] == "outcome_unknown"
    assert not s.runs.send_message.await_count


def test_multiple_workers_claim_only_once(setup):
    s = setup
    create(s)

    async def claims():
        await s.store.materialize_scheduled_jobs(s.now)
        return await asyncio.gather(
            *(s.store.claim_scheduled_occurrence(s.now) for _ in range(4))
        )

    assert sum(row is not None for row in asyncio.run(claims())) == 1


def test_real_connector_access_token_is_rejected(setup):
    from agent_server.core.auth import create_connector_access_token

    s = setup
    token = create_connector_access_token("connector", credential_hash="working-token")
    response = s.client.post(
        "/api/v2/scheduled-jobs",
        headers={"Authorization": "Bearer " + token},
        json={
            "sessionId": s.sid,
            "content": "bad",
            "schedule": {"kind": "once", "startsAt": s.now.isoformat()},
        },
    )
    assert response.status_code == 401, response.text


def test_native_balance_error_waits_for_confirmation(setup):
    s = setup
    create(s)
    s.rpc.request.return_value = {
        "state": {"status": "error", "error": {"code": "ACCOUNT_QUOTA"}}
    }
    tick(s)
    assert jobs(s)[0]["occurrences"][0]["state"] == "waiting_recovery"
    s.now += timedelta(seconds=31)
    s.rpc.request.return_value = {"state": {"status": "idle"}}
    s.jobs.confirm_recovery.return_value = False
    tick(s)
    assert not s.runs.send_message.await_count
    s.now += timedelta(seconds=31)
    s.jobs.confirm_recovery.return_value = True
    tick(s, 2)
    assert s.runs.send_message.await_count == 1


def test_health_api_uses_server_clock_and_clears_stuck(setup, monkeypatch):
    from agent_server.api import runtime_health

    s = setup

    async def runtimes(**kw):
        return [
            {"connectorId": "c", "runtimeId": "r", "name": "Codex", "status": "running"}
        ]

    monkeypatch.setattr(s.store, "list_user_device_runtimes", runtimes)
    monkeypatch.setattr(
        s.store,
        "runtime_heartbeat_times",
        AsyncMock(return_value={("c", "r"): s.now.isoformat()}),
    )
    monkeypatch.setattr(
        runtime_health, "datetime", SimpleNamespace(now=lambda _: s.now)
    )
    monkeypatch.setattr(
        s.store,
        "scheduled_session_activity",
        AsyncMock(
            return_value={
                s.sid: {
                    "startedAt": s.now.isoformat(),
                    "lastEventAt": s.now.isoformat(),
                }
            }
        ),
    )
    response = s.client.get("/api/v2/runtime-health", headers=s.headers)
    assert response.status_code == 200, response.text
    assert response.json()["runtimes"][0]["online"]
    s.now += timedelta(seconds=90)
    assert not s.client.get("/api/v2/runtime-health", headers=s.headers).json()[
        "runtimes"
    ][0]["online"]


def test_template_allocates_one_session_and_preserves_model(setup, monkeypatch):
    s = setup
    project = asyncio.run(
        s.store.get_project(s.request["projectId"], user_id=s.user_id)
    )
    monkeypatch.setattr(
        s.store,
        "get_device_runtime",
        AsyncMock(
            return_value={
                "runtimeType": "codex",
                "status": "running",
                "available": True,
            }
        ),
    )
    calls = []

    async def start(payload, *, user_id, reserved_session_id):
        calls.append((payload, reserved_session_id))
        return {"session": await s.store.get_session(reserved_session_id), "connectorResult": {"ok": True}}

    s.runs.create_and_start_session = start
    row = asyncio.run(
        s.jobs.create(
            JobCreate(
                projectId=project.id,
                runtimeId="codex",
                selections={"model": "selected/low"},
                content="new task",
                schedule={"kind": "once", "startsAt": s.now.isoformat()},
            ),
            s.user_id,
        )
    )
    tick(s, 3)
    assert len(calls) == 1
    assert calls[0][0].selections == {"model": "selected/low"}
    occurrence = jobs(s)[0]["occurrences"][0]
    assert occurrence["state"] == "succeeded" and occurrence["sessionId"] == calls[0][1]
    assert occurrence["sessionId"] != s.sid
    items, _ = asyncio.run(
        s.store.list_timeline_latest(session_id=occurrence["sessionId"], limit=100)
    )
    assert items[0].content["scheduledJobId"] == row["id"]


def test_skip_template_does_not_allocate_empty_session(setup, monkeypatch):
    s = setup
    monkeypatch.setattr(
        s.store,
        "get_device_runtime",
        AsyncMock(
            return_value={
                "runtimeType": "codex",
                "status": "running",
                "available": True,
            }
        ),
    )
    asyncio.run(
        s.jobs.create(
            JobCreate(
                projectId=s.request["projectId"],
                runtimeId="codex",
                content="skip",
                schedule={"kind": "once", "startsAt": s.now.isoformat()},
            ),
            s.user_id,
        )
    )
    before = asyncio.run(s.store.list_session_inventory(user_id=s.user_id))
    s.now += timedelta(hours=2)
    tick(s)
    assert len(asyncio.run(s.store.list_session_inventory(user_id=s.user_id))) == len(
        before
    )
    occurrence = jobs(s)[0]["occurrences"][0]
    assert occurrence["state"] == "skipped"
    assert not s.runs.send_message.await_count
    assert not occurrence.get("sessionId")
    assert "已跳过" in occurrence["error"]


def test_v2_60_tables_survive_database_reopen(setup):
    from agent_server.infra.repositories.facade import Store

    s = setup
    row = create(s)
    import os

    new = Store(db_url=os.environ["AGENT_SERVER_TEST_DB_URL"])
    # Existing worker instances may be recreated without changing the durable cursor.
    assert asyncio.run(new.list_scheduled_jobs(s.user_id))[0]["id"] == row["id"]
    asyncio.run(new.close())


def test_actual_event_clears_stuck_without_dispatch(setup):
    from agent_server.infra.db.schema import session_active_runs
    from sqlalchemy import update

    s = setup

    async def make_stuck():
        await s.store.set_session_status(s.sid, "running")
        await s.store.start_active_run(
            session_id=s.sid, runtime="codex", runtime_id="codex"
        )
        async with s.store.engine.begin() as conn:
            await conn.execute(
                update(session_active_runs)
                .where(session_active_runs.c.session_id == s.sid)
                .values(
                    started_at=(datetime.now(UTC) - timedelta(minutes=11)).isoformat()
                )
            )

    asyncio.run(make_stuck())
    response = s.client.get("/api/v2/runtime-health", headers=s.headers)
    assert response.status_code == 200, response.text
    assert next(
        row for row in response.json()["sessions"] if row["sessionId"] == s.sid
    )["suspectedStuck"]
    session = asyncio.run(s.store.get_session(s.sid))
    asyncio.run(s.store.touch_scheduled_session_event(session.connectorId, s.sid))
    response = s.client.get("/api/v2/runtime-health", headers=s.headers)
    assert not next(
        row for row in response.json()["sessions"] if row["sessionId"] == s.sid
    )["suspectedStuck"]
    assert not s.runs.send_message.await_count


def test_heartbeat_ingestion_records_connector_and_known_instances_only(
    setup, monkeypatch
):
    from agent_server.services.connector_notifications import (
        ConnectorProtocolNotificationHandler,
    )

    s = setup
    session = asyncio.run(s.store.get_session(s.sid))
    monkeypatch.setattr(
        s.store,
        "list_device_runtimes",
        AsyncMock(return_value=[{"runtimeId": "codex"}]),
    )
    asyncio.run(
        ConnectorProtocolNotificationHandler(s.store).apply(
            connector_id=session.connectorId,
            method="connector.heartbeat",
            params={"runtimeIds": ["codex", "unowned"]},
        )
    )
    values = asyncio.run(s.store.runtime_heartbeat_times([session.connectorId]))
    assert (session.connectorId, "") in values
    assert (session.connectorId, "codex") in values
    assert (session.connectorId, "unowned") not in values


def test_recovery_adapter_reuses_confirmed_quota_and_balance(setup, monkeypatch):
    import sys

    from agent_server.api import scheduled_jobs

    s = setup
    session = asyncio.run(s.store.get_session(s.sid))
    recovery = SimpleNamespace(
        confirm=AsyncMock(return_value=True),
        fresh_usage=AsyncMock(return_value=True),
        balance=SimpleNamespace(
            get=AsyncMock(
                return_value={"status": "available", "accountKey": "account-one"}
            )
        ),
        confirm_balance=AsyncMock(return_value=True),
    )
    monkeypatch.setitem(
        sys.modules,
        "agent_server.api.auto_resume",
        SimpleNamespace(service=lambda _: recovery),
    )
    monkeypatch.setattr(scheduled_jobs, "get_session_run_service", lambda _: s.runs)
    conn = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                store=s.store,
                rpc=s.rpc,
                timeline_broker=SimpleNamespace(publish=AsyncMock()),
            )
        )
    )
    adapter = scheduled_jobs.service(conn)
    quota_session = session.model_copy(
        update={"quotaLimit": {"state": "limited", "accountKey": "account-one"}}
    )
    assert asyncio.run(adapter.confirm_recovery(quota_session, {}))
    recovery.confirm.assert_awaited_once_with(quota_session, quota_session.quotaLimit)
    dsh = session.model_copy(update={"runtime": "dsh"})
    item = {}
    assert asyncio.run(adapter.confirm_recovery(dsh, item))
    assert item["balanceAccountKey"] == "account-one"
    recovery.balance.get.return_value = {
        "status": "available",
        "accountKey": "account-two",
    }
    assert not asyncio.run(adapter.confirm_recovery(dsh, item))


def test_user_api_create_disable_delete_and_owner_isolation(setup):
    s = setup
    response = s.client.post(
        "/api/v2/scheduled-jobs",
        headers=s.headers,
        json={
            "sessionId": s.sid,
            "content": "user command",
            "schedule": {"kind": "once", "startsAt": s.now.isoformat()},
        },
    )
    assert response.status_code == 200, response.text
    identifier = response.json()["id"]
    assert response.json()["schedule"]["timezone"] == "Asia/Shanghai"
    assert (
        s.client.patch(
            "/api/v2/scheduled-jobs/" + identifier,
            headers=s.headers,
            json={"enabled": False},
        ).status_code
        == 200
    )
    tick(s)
    assert not s.runs.send_message.await_count
    with pytest.raises(KeyError):
        asyncio.run(
            s.store.update_scheduled_job(identifier, "someone-else", deleted=True)
        )
    assert (
        s.client.delete(
            "/api/v2/scheduled-jobs/" + identifier, headers=s.headers
        ).status_code
        == 200
    )
    assert (
        s.client.get("/api/v2/scheduled-jobs", headers=s.headers).json()["jobs"] == []
    )


def test_restart_across_due_time_and_next_calendar_occurrence(setup):
    s = setup
    create(s, "daily")
    s.now += timedelta(minutes=30)
    s.jobs = ScheduledJobsService(s.store, s.rpc, s.runs, clock=lambda: s.now)
    tick(s, 2)
    assert s.runs.send_message.await_count == 1
    s.now += timedelta(days=1)
    tick(s, 2)
    assert s.runs.send_message.await_count == 2
    assert len(jobs(s)[0]["occurrences"]) == 2


def test_stopped_runtime_waits_before_paid_dispatch(setup):
    s = setup
    create(s)
    s.store.get_device_runtime.return_value = {
        "runtimeType": "codex",
        "status": "stopped",
        "available": False,
    }
    tick(s)
    assert jobs(s)[0]["occurrences"][0]["state"] == "waiting_runtime"
    assert not s.runs.send_message.await_count
    s.now += timedelta(seconds=31)
    s.store.get_device_runtime.return_value = {
        "runtimeType": "codex",
        "status": "running",
        "available": True,
    }
    tick(s, 2)
    assert s.runs.send_message.await_count == 1


def test_recovery_requirement_survives_connector_reconnect(setup):
    s = setup
    create(s)
    s.rpc.request.return_value = {"state": {"status": "limited"}}
    tick(s)
    s.now += timedelta(seconds=31)
    s.rpc.is_online.return_value = False
    tick(s)
    s.now += timedelta(seconds=31)
    s.rpc.is_online.return_value = True
    s.rpc.request.return_value = {"state": {"status": "idle"}}
    s.jobs.confirm_recovery.return_value = False
    tick(s)
    assert not s.runs.send_message.await_count
    s.now += timedelta(seconds=31)
    s.jobs.confirm_recovery.return_value = True
    tick(s, 2)
    assert s.runs.send_message.await_count == 1


def test_expired_worker_cannot_cross_dispatch_fence(setup):
    s = setup
    create(s)
    asyncio.run(s.store.materialize_scheduled_jobs(s.now))
    stale = asyncio.run(s.store.claim_scheduled_occurrence(s.now))
    s.now += timedelta(seconds=901)
    fresh = asyncio.run(s.store.claim_scheduled_occurrence(s.now))
    assert stale["claimToken"] != fresh["claimToken"]
    stale["state"] = "dispatching"
    with pytest.raises(ValueError, match="superseded"):
        asyncio.run(s.store.reserve_scheduled_dispatch(stale, s.now))
    with pytest.raises(ValueError, match="superseded"):
        asyncio.run(s.store.save_scheduled_occurrence(stale, s.now))
    fresh["state"] = "dispatching"
    assert asyncio.run(s.store.reserve_scheduled_dispatch(fresh, s.now))


@pytest.mark.parametrize("proof", [False, True])
def test_quota_refusal_needs_explicit_nonexecution_evidence(setup, proof):
    from agent_server.services.session_run import SessionRunConflictError

    s = setup
    create(s)
    detail = {"code": "ACCOUNT_QUOTA", "resultUnknown": True}
    if proof:
        detail.update(created=False, messageAccepted=False)
    s.runs.send_message.side_effect = SessionRunConflictError(detail)
    tick(s)
    assert jobs(s)[0]["occurrences"][0]["state"] == (
        "waiting_recovery" if proof else "outcome_unknown"
    )
    s.now += timedelta(seconds=31)
    s.runs.send_message.side_effect = None
    tick(s)
    assert s.runs.send_message.await_count == (2 if proof else 1)


def test_lost_success_commit_does_not_authorize_replay(setup, monkeypatch):
    s = setup
    create(s)
    save = s.store.save_scheduled_occurrence
    failed = False

    async def lose_commit(item, now, **kwargs):
        nonlocal failed
        if item["state"] == "succeeded" and not failed:
            failed = True
            raise OSError("lost database acknowledgement")
        return await save(item, now, **kwargs)

    monkeypatch.setattr(s.store, "save_scheduled_occurrence", lose_commit)
    tick(s)
    assert jobs(s)[0]["occurrences"][0]["state"] == "outcome_unknown"
    s.now += timedelta(seconds=60)
    tick(s, 2)
    assert s.runs.send_message.await_count == 1


@pytest.mark.parametrize(
    "kind,span,extra",
    [
        ("interval", timedelta(minutes=45), {"intervalSeconds": 60}),
        ("daily", timedelta(days=3), {}),
        ("weekly", timedelta(weeks=3), {"weekday": 3}),
    ],
)
def test_outage_only_catches_latest_interval_point(setup, kind, span, extra):
    s = setup
    create(s, kind=kind, **extra)
    s.now += span + timedelta(seconds=20)
    tick(s, 5)
    history = jobs(s)[0]["occurrences"]
    assert len(history) == 1
    assert s.runs.send_message.await_count == 1
    assert history[0]["scheduledAt"] == (s.now - timedelta(seconds=20)).isoformat()
    assert "coalescedFrom" in history[0]


@pytest.mark.parametrize("kind", ["connector", "runtime", "refresh"])
def test_signed_jwt_with_nonuser_category_is_rejected(setup, kind):
    import hashlib, hmac
    from agent_server.core.auth import _b64_bytes, _b64_json, _secret
    import time

    s = setup
    header = _b64_json({"alg": "HS256", "typ": "JWT"})
    body = _b64_json({"sub": s.user_id, "exp": int(time.time()) + 300, "kind": kind})
    token = (
        header
        + "."
        + body
        + "."
        + _b64_bytes(
            hmac.new(_secret(), (header + "." + body).encode(), hashlib.sha256).digest()
        )
    )
    row = create(s)
    headers = {"Authorization": "Bearer " + token}
    for method, path, payload in [
        ("post", "/api/v2/scheduled-jobs", {}),
        ("patch", "/api/v2/scheduled-jobs/" + row["id"], {"enabled": False}),
        ("delete", "/api/v2/scheduled-jobs/" + row["id"], None),
    ]:
        response = s.client.request(
            method,
            path,
            headers=headers,
            **({"json": payload} if payload is not None else {}),
        )
        assert response.status_code == 401


def test_older_unclaimed_pending_point_is_skipped_before_latest_dispatch(setup):
    s = setup
    create(s, kind="interval", intervalSeconds=60)
    asyncio.run(s.store.materialize_scheduled_jobs(s.now))
    s.now += timedelta(minutes=30)
    tick(s, 5)
    history = jobs(s)[0]["occurrences"]
    assert {r["state"] for r in history} == {"skipped", "succeeded"}
    assert s.runs.send_message.await_count == 1


@pytest.mark.parametrize("manual", [True, False])
def test_real_scheduled_template_dispatch(setup, manual):
    from agent_server.services.session_run import SessionRunService

    s = setup
    s.jobs.sessions = SessionRunService(s.store, s.rpc, SimpleNamespace(ensure_session_routable=AsyncMock()))
    calls = []

    async def dispatch(connector, method, params, **kwargs):
        calls.append(method)
        assert method == "session.create"
        return {"ok": True, "sessionId": params["sessionId"], "runtimeId": "codex",
                "runtime": "codex", "externalSessionId": "scheduled-native", "messageAccepted": True}

    s.rpc.request.side_effect = dispatch
    start = s.now + timedelta(hours=int(manual))
    job = asyncio.run(s.jobs.create(JobCreate(projectId=s.request["projectId"], runtimeId="codex",
        content="new task", schedule={"kind": "once", "startsAt": start.isoformat()}), s.user_id))
    if manual:
        asyncio.run(s.jobs.run_now(job["id"], s.user_id))
    tick(s, 3)
    occurrence = jobs(s)[0]["occurrences"][0]
    assert calls == ["session.create"]
    assert occurrence["state"] == "succeeded"
    assert asyncio.run(s.store.get_session(occurrence["sessionId"])).externalSessionId == "scheduled-native"


def test_scheduled_refusal_does_not_report_unknown_or_retry(setup):
    from agent_server.services.session_run import SessionRunConflictError
    s = setup
    create(s)
    s.runs.send_message.side_effect = SessionRunConflictError({"code":"not_dispatched", "resultUnknown":False})
    tick(s, 2)
    assert jobs(s)[0]["occurrences"][0]["state"] == "failed"
    assert s.runs.send_message.await_count == 1


def test_paused_job_can_run_once_without_enabling(setup):
    s = setup
    job = create(s)
    asyncio.run(s.store.update_scheduled_job(job["id"], s.user_id, enabled=False))
    asyncio.run(s.jobs.run_now(job["id"], s.user_id))
    tick(s, 3)
    assert s.runs.send_message.await_count == 1
    assert jobs(s)[0]["enabled"] is False


def test_late_receipt_blocks_manual_duplicate_and_reconciles(setup):
    from sqlalchemy import insert
    from agent_server.infra.db.schema import client_message_receipts

    s = setup
    job = create(s)
    s.runs.send_message.side_effect = TimeoutError()
    tick(s)
    occurrence = jobs(s)[0]["occurrences"][0]
    assert occurrence["state"] == "outcome_unknown"

    async def acknowledge():
        async with s.store.engine.begin() as conn:
            await conn.execute(insert(client_message_receipts).values(
                session_id=s.sid, client_message_id="scheduled-"+occurrence["id"]+"-0",
                content_digest="test", state="dispatched", phase="dispatched", attempt_id="test",
                created_at=s.now.isoformat(), updated_at=s.now.isoformat()))
    asyncio.run(acknowledge())
    with pytest.raises(ValueError, match="已确认派发"):
        asyncio.run(s.store.retry_scheduled_occurrence(job["id"], occurrence["id"], s.user_id, s.now))
    s.now += timedelta(seconds=31)
    tick(s, 2)
    assert jobs(s)[0]["occurrences"][0]["state"] == "succeeded"
    assert s.runs.send_message.await_count == 1
