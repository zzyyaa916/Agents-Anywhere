"""Historical v2_72 stays compatible; retired phase endpoints cannot write data."""
import asyncio
from types import SimpleNamespace

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect
from test_connector_deletion import api as api_fixture
from test_connector_deletion import create_device, create_project
from test_database_migrations import _alembic_config, _sync_url

api = api_fixture


@pytest.fixture
def session_setup(api):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "AutomaticBoard")
    session = asyncio.run(client.app.state.store.create_session(
        connector_id=device, project_id=project, runtime="codex",
        external_session_id="native-auto-board", title="Automatic board", cwd=None,
    ))
    return SimpleNamespace(client=client, headers=headers, store=client.app.state.store,
                           session=session, device=device, project=project)


def _board_card(s):
    response = s.client.get("/api/v2/task-groups/board", headers=s.headers)
    assert response.status_code == 200, response.text
    return next(card for col in response.json()["columns"] for card in col["cards"]
                if card["id"] == s.session.id)


@pytest.mark.parametrize("status,expected", [
    ("idle", "todo"), ("pending", "todo"), ("waiting", "todo"),
    ("running", "doing"), ("stopping", "doing"), ("waiting_approval", "review"),
    ("blocked", "todo"), ("error", "todo"), ("limited", "todo"),
])
def test_real_session_status_projects_after_refresh(session_setup, status, expected):
    s = session_setup
    if status == "limited":
        asyncio.run(s.store.record_session_quota(s.session))
    asyncio.run(s.store.set_session_status(s.session.id, status))
    for _ in range(2):
        card = _board_card(s)
        assert card["automaticColumn"] == expected
        assert "boardColumn" not in card


def test_retired_session_phase_endpoint_and_legacy_value(session_setup):
    from agent_server.infra.db.schema import sessions
    from sqlalchemy import update
    s = session_setup
    async def legacy():
        async with s.store._engine.begin() as conn:
            await conn.execute(update(sessions).where(sessions.c.id == s.session.id)
                               .values(manual_phase="done"))
    asyncio.run(legacy())
    response = s.client.patch(f"/api/v2/sessions/{s.session.id}/phase", headers=s.headers,
                              json={"phase": "done"})
    assert response.status_code in {404, 405}
    assert _board_card(s)["automaticColumn"] == "todo"
    assert "manualPhase" not in s.client.get(f"/sessions/{s.session.id}/meta", headers=s.headers).json()["session"]
    asyncio.run(s.store.set_session_status(s.session.id, "running"))
    assert _board_card(s)["automaticColumn"] == "doing"


def test_v2_72_manual_phase_migration_round_trip(fresh_database_url):
    config = _alembic_config(fresh_database_url)
    command.upgrade(config, "v2_71")
    engine = create_engine(_sync_url(fresh_database_url))
    try:
        assert "manual_phase" not in {
            column["name"] for column in inspect(engine).get_columns("sessions")
        }
        command.upgrade(config, "v2_72")
        assert "manual_phase" in {
            column["name"] for column in inspect(engine).get_columns("sessions")
        }
        command.downgrade(config, "v2_71")
        assert "manual_phase" not in {
            column["name"] for column in inspect(engine).get_columns("sessions")
        }
        command.upgrade(config, "v2_72")
        assert "manual_phase" in {
            column["name"] for column in inspect(engine).get_columns("sessions")
        }
    finally:
        engine.dispose()


@pytest.mark.parametrize("recovery_state,expected", [
    ("waiting", "doing"), ("claimed", "doing"), ("sending", "doing"),
    ("sent", "todo"), ("cancelled", "todo"), ("expired", "todo"),
    ("capped", "todo"), ("unknown", "todo"), ("unsupported", "todo"),
])
def test_error_recovery_uses_durable_schedule(session_setup, recovery_state, expected):
    import json
    from sqlalchemy import insert
    from agent_server.infra.db.schema import session_auto_resumes
    s = session_setup
    async def seed():
        await s.store.set_session_status(s.session.id, "error")
        async with s.store._engine.begin() as conn:
            await conn.execute(insert(session_auto_resumes).values(
                id="board-recovery", session_id=s.session.id, state=recovery_state,
                payload=json.dumps({"generation": 0, "externalSessionId": s.session.externalSessionId,
                                    "runtimeId": s.session.runtimeId}),
                next_check_at=0, lease_until=0))
    asyncio.run(seed())
    for _ in range(2):
        assert _board_card(s)["automaticColumn"] == expected
    assert asyncio.run(s.store.get_session(s.session.id)).status == "error"
    asyncio.run(s.store.cancel_auto_resume(s.session.id, stopped=True))
    assert _board_card(s)["automaticColumn"] == "todo"
    asyncio.run(s.store.set_session_status(s.session.id, "running"))
    assert _board_card(s)["automaticColumn"] == "doing"


@pytest.mark.parametrize("mismatch", ["generation", "runtime", "binding", "disabled"])
def test_stale_recovery_never_keeps_error_in_progress(session_setup, mismatch):
    import json
    from sqlalchemy import insert, update
    from agent_server.infra.db.schema import session_auto_resumes, sessions
    s = session_setup
    async def seed():
        await s.store.set_session_status(s.session.id, "error")
        payload = {"generation": 1 if mismatch == "generation" else 0,
                   "externalSessionId": "old" if mismatch == "binding" else s.session.externalSessionId,
                   "runtimeId": "old" if mismatch == "runtime" else s.session.runtimeId}
        async with s.store._engine.begin() as conn:
            await conn.execute(insert(session_auto_resumes).values(
                id="stale-recovery", session_id=s.session.id, state="waiting",
                payload=json.dumps(payload), next_check_at=0, lease_until=0))
            if mismatch == "disabled":
                await conn.execute(update(sessions).where(sessions.c.id == s.session.id)
                                   .values(auto_resume_json=json.dumps({"enabled": False})))
    asyncio.run(seed())
    assert _board_card(s)["automaticColumn"] == "todo"


def test_idle_replies_do_not_require_an_acknowledgement(session_setup):
    from agent_server.core.models import TimelineItemIn
    s = session_setup

    def append(key, role):
        asyncio.run(s.store.upsert_timeline_item(session_id=s.session.id, item=TimelineItemIn(
            id=key, sessionId=s.session.id, type="message", role=role, status="done",
            content={"text": key}, source={"runtime": "codex"}, orderSeq=0, contentHash=key), append=True))

    for turn in range(2):
        append(f"user-{turn}", "user")
        assert _board_card(s)["automaticColumn"] == "todo"
        asyncio.run(s.store.set_session_status(s.session.id, "waiting_approval"))
        assert _board_card(s)["automaticColumn"] == "review"
        asyncio.run(s.store.set_session_status(s.session.id, "running"))
        assert _board_card(s)["automaticColumn"] == "doing"
        append(f"answer-{turn}", "assistant")
        asyncio.run(s.store.set_session_status(s.session.id, "idle"))
        assert _board_card(s)["automaticColumn"] == "done"
