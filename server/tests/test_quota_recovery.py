import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from agent_server.api.session_quota import cached_usage_recheck, recovery_response
from agent_server.core.session_quota import effective_quota, quota_recovery_directive


@pytest.mark.parametrize("reset", [None, "broken", 42, {}, "2026-01-01T00:00:00"])
def test_unknown_or_invalid_deadline_never_unlocks(reset):
    q = effective_quota({"state": "limited", "resetsAt": reset})
    assert q["state"] == "limited"
    assert quota_recovery_directive(q) is None


def test_real_usage_reset_is_only_deadline_authority():
    now = datetime.now(UTC)
    for delta, expected in [(-1, "ready"), (1, "limited")]:
        q = effective_quota(
            {
                "state": "limited",
                "resetsAt": (now + timedelta(seconds=delta)).isoformat(),
            },
            now=now,
        )
        assert q["state"] == expected
        assert bool(quota_recovery_directive(q)) == (expected == "ready")


def test_recovery_handshake_failure_is_explicit_and_retried(monkeypatch):
    async def exercise():
        from agent_server.api import sessions

        rpc = AsyncMock(side_effect=[HTTPException(503), []])
        monkeypatch.setattr(sessions, "read_session_notices_from_connector", rpc)
        conn = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(rpc=object())))
        session = SimpleNamespace(model_copy=lambda **kw: kw)
        q = {"state": "ready", "noticeId": "native", "episode": "one"}
        assert (await recovery_response(conn, session, q))["quotaLimit"][
            "recoveryPending"
        ]
        assert not (await recovery_response(conn, session, q))["quotaLimit"][
            "recoveryPending"
        ]
        assert rpc.await_count == 2

    asyncio.run(exercise())


def test_fresh_account_cache_can_correct_missing_reset_without_manual_refresh():
    async def exercise():
        now = datetime.now(UTC)
        q = {
            "state": "limited",
            "interruptedAt": (now - timedelta(minutes=1)).isoformat(),
            "resetsAt": None,
            "accountKey": "key",
            "episode": "one",
        }
        session = SimpleNamespace(id="s", connectorId="device", runtimeId="codex")
        window = SimpleNamespace(
            remaining_percent=0, resets_at=now + timedelta(hours=1)
        )
        snapshot = SimpleNamespace(
            account_key="key",
            bindings=[SimpleNamespace(connector_id="device", runtime_id="codex")],
            stale=False,
            fetched_at=now,
            windows=[window],
            runtime="codex",
        )
        store = SimpleNamespace(
            record_session_quota=AsyncMock(
                return_value={**q, "resetsAt": window.resets_at.isoformat()}
            )
        )
        state = SimpleNamespace(
            store=store,
            account_usage_service=SimpleNamespace(
                snapshot=AsyncMock(
                    return_value=SimpleNamespace(server_time=now, snapshots=[snapshot])
                )
            ),
        )
        result = await cached_usage_recheck(
            SimpleNamespace(app=SimpleNamespace(state=state)),
            session,
            q,
            SimpleNamespace(finish_quota=AsyncMock()),
            "u",
        )
        assert result["resetsAt"] == window.resets_at.isoformat()
        store.record_session_quota.assert_awaited_once_with(
            session, notice_id=None, episode="one", expected=q
        )
        snapshot.stale = True
        assert (
            await cached_usage_recheck(
                SimpleNamespace(app=SimpleNamespace(state=state)), session, q, None, "u"
            )
            == q
        )
        assert store.record_session_quota.await_count == 1

    asyncio.run(exercise())


import json

from sqlalchemy import update
from test_connector_deletion import add_session, create_device, create_project
from test_connector_deletion import api as api_fixture

from agent_server.infra.db import schema as db

api = api_fixture


def test_http_poll_recovers_native_notice_and_keeps_future_or_unknown_limits(api):
    from connector.runtime_protocol import SessionNotice
    from connector.runtimes.codex.domain.notices import CodexNoticeRegistry
    from connector.runtimes.codex.runtime import CodexRuntime
    from connector.server.runtime_session_rpc import read_session_notices

    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "quota-poll")
    sid = add_session(client, device, project, "native-poll")
    registry = CodexNoticeRegistry()
    registry.upsert(
        SessionNotice(
            notice_id="native-limit",
            session_id=sid,
            runtime="codex",
            type="interaction",
            title="Error",
            message="You've hit your usage limit. Upgrade to Pro",
            interaction_type="execution_error",
            blocking={"scope": "session", "targetId": sid},
            metadata={"quotaEpisode": "one"},
        )
    )
    native = SimpleNamespace(
        _notices=registry, host=SimpleNamespace(notice_upsert=AsyncMock())
    )
    native.get_session_notices = AsyncMock(
        side_effect=lambda *args: registry.current_for_session(sid)
    )

    async def recover(*args, **kwargs):
        return await CodexRuntime.recover_quota_notices(native, *args, **kwargs)

    native.recover_quota_notices = recover

    async def request(connector, method, params, **kwargs):
        assert method == "session.notices"
        return await read_session_notices(native, params)

    client.app.state.rpc.request = AsyncMock(side_effect=request)
    now = datetime.now(UTC)

    async def save(reset):
        async with client.app.state.store._engine.begin() as conn:
            await conn.execute(
                update(db.sessions)
                .where(db.sessions.c.id == sid)
                .values(
                    quota_json=json.dumps(
                        {
                            "state": "limited",
                            "resetsAt": reset,
                            "interruptedAt": now.isoformat(),
                            "noticeId": "native-limit",
                            "episode": "one",
                        }
                    )
                )
            )

    # GET polling alone, without a send/reopen/manual-recheck operation.
    for reset in [(now + timedelta(hours=1)).isoformat(), None, "invalid"]:
        asyncio.run(save(reset))
        result = client.get(f"/sessions/{sid}/quota", headers=headers)
        assert result.status_code == 200
        assert result.json()["quotaLimit"]["state"] == "limited"
        assert registry.get("native-limit").status == "open"
    asyncio.run(save((now - timedelta(seconds=1)).isoformat()))
    result = client.get(f"/sessions/{sid}/quota", headers=headers)
    assert result.status_code == 200
    assert result.json()["quotaLimit"]["state"] == "ready"
    assert not result.json()["quotaLimit"]["recoveryPending"]
    assert registry.get("native-limit").status == "closed"
    assert not registry.open_blocking_for_session(sid)
