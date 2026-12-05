"""Real-PostgreSQL integration tests for manual session board phases.

Run against a disposable PostgreSQL database (its name must contain ``test``)
through ``AGENT_SERVER_TEST_DB_URL``; see tests/conftest.py.
"""

from __future__ import annotations

import asyncio
import os
from types import SimpleNamespace

import pytest
from alembic import command
from sqlalchemy import create_engine, inspect
from test_connector_deletion import api as api_fixture
from test_connector_deletion import create_device, create_project
from test_database_migrations import _alembic_config, _sync_url

from agent_server.infra.repositories.facade import Store

api = api_fixture


def _create_session(client, device, project):
    async def create():
        return await client.app.state.store.create_session(
            connector_id=device,
            project_id=project,
            runtime="codex",
            external_session_id="native-session-phase",
            title="Session phase",
            cwd=None,
        )

    return asyncio.run(create())


@pytest.fixture
def session_setup(api):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "SessionPhase")
    session = _create_session(client, device, project)
    return SimpleNamespace(
        client=client,
        headers=headers,
        store=client.app.state.store,
        device=device,
        project=project,
        session=session,
    )


def _board_entry(client, headers, identifier):
    board = client.get("/api/v2/task-groups/board", headers=headers)
    assert board.status_code == 200, board.text
    for column in board.json()["columns"]:
        for card in column["cards"]:
            if card["id"] == identifier:
                return column["state"], card
    raise AssertionError(f"board card {identifier!r} not found")


def _board_card(client, headers, identifier):
    return _board_entry(client, headers, identifier)[1]


def test_session_phase_patch_persists_and_reaches_the_board(session_setup):
    s = session_setup
    path = f"/api/v2/sessions/{s.session.id}/phase"

    patched = s.client.patch(path, headers=s.headers, json={"phase": "done"})
    assert patched.status_code == 200, patched.text
    assert patched.json()["session"]["manualPhase"] == "done"

    meta = s.client.get(f"/api/v2/sessions/{s.session.id}/meta", headers=s.headers)
    assert meta.status_code == 200, meta.text
    assert meta.json()["session"]["manualPhase"] == "done"

    card = _board_card(s.client, s.headers, s.session.id)
    assert card["kind"] == "sessions"
    assert card["boardColumn"] == "done"

    # A new repository/engine reads the durable column, not process memory.
    reopened = Store(
        db_url=os.environ["AGENT_SERVER_DB_URL"],
        file_storage=s.store.files,
    )

    async def read_back():
        try:
            return await reopened.get_session(s.session.id)
        finally:
            await reopened._engine.dispose()

    assert asyncio.run(read_back()).manualPhase == "done"

    latest = s.client.get(f"/api/v2/sessions/{s.session.id}/meta", headers=s.headers)
    assert latest.json()["session"]["manualPhase"] == "done"


def test_manual_phase_wins_over_automatic_session_state(session_setup):
    s = session_setup
    path = f"/api/v2/sessions/{s.session.id}/phase"

    todo = s.client.patch(path, headers=s.headers, json={"phase": "todo"})
    assert todo.status_code == 200, todo.text
    assert todo.json()["session"]["manualPhase"] == "todo"

    # An automatic connector state change must not move the manual card.
    asyncio.run(s.store.set_session_status(s.session.id, "running"))
    column_state, card = _board_entry(s.client, s.headers, s.session.id)
    assert column_state == "running"
    assert card["boardColumn"] == "todo"

    done = s.client.patch(path, headers=s.headers, json={"phase": "done"})
    assert done.status_code == 200, done.text
    assert _board_card(s.client, s.headers, s.session.id)["boardColumn"] == "done"

    # Explicit PATCH is the only writer; it can also move to another column.
    review = s.client.patch(path, headers=s.headers, json={"phase": "review"})
    assert review.status_code == 200, review.text
    assert _board_card(s.client, s.headers, s.session.id)["boardColumn"] == "review"

    # 审核通过 is just the same explicit PATCH with phase=done.
    approved = s.client.patch(path, headers=s.headers, json={"phase": "done"})
    assert approved.status_code == 200, approved.text
    assert _board_card(s.client, s.headers, s.session.id)["boardColumn"] == "done"

    with pytest.raises(KeyError):
        asyncio.run(
            s.store.set_session_phase(
                s.session.id, "done", user_id="other-user"
            )
        )
    missing = s.client.patch(
        "/api/v2/sessions/sess_missing/phase",
        headers=s.headers,
        json={"phase": "done"},
    )
    assert missing.status_code == 404
    invalid = s.client.patch(path, headers=s.headers, json={"phase": "later"})
    assert invalid.status_code == 422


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
