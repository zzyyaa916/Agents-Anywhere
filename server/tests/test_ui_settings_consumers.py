import asyncio
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import update
from test_committee import create, tick
from test_committee import setup as committee_fixture
from test_connector_deletion import api as api_fixture
from test_connector_deletion import create_device, create_project
from test_review_loop import setup as review_fixture
from test_task_groups import setup as task_setup_fixture

from agent_server.infra.db import schema as db

api = api_fixture
task_setup = task_setup_fixture
committee_setup = committee_fixture
review_setup = review_fixture


@pytest.fixture(autouse=True)
def no_workers(monkeypatch):
    monkeypatch.setenv("AGENT_SERVER_COMMITTEES", "0")
    monkeypatch.setenv("AGENT_SERVER_REVIEW_POLLING", "0")


def test_preferences_persist_and_new_sessions_snapshot_review_default(api):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "defaults-test")
    store = client.app.state.store
    response = client.patch(
        "/api/v2/preferences/ai",
        headers=headers,
        json={
            "reviewLoopDefault": True,
            "committeeMaxRounds": 5,
            "enterMode": "steer",
            "defaultRuntime": "codex",
        },
    )
    assert response.status_code == 200, response.text
    assert (
        client.get("/api/v2/preferences/ai", headers=headers).json()[
            "committeeMaxRounds"
        ]
        == 5
    )
    assert (
        client.patch(
            "/api/v2/preferences/ai", headers=headers, json={"committeeMaxRounds": 7}
        ).status_code
        == 422
    )

    async def run():
        first = await store.create_session(
            connector_id=device,
            project_id=project,
            runtime="codex",
            external_session_id="first",
            title="first",
            cwd="/work/defaults-test",
            takeover=True,
        )
        assert (await store.review_default(first.id))["enabled"] is True
        owner = (await store.get_connector(device)).userId
        await store.set_ai_preferences(owner, {"reviewLoopDefault": False})
        second = await store.create_session(
            connector_id=device,
            project_id=project,
            runtime="codex",
            external_session_id="second",
            title="second",
            cwd="/work/defaults-test",
            takeover=True,
        )
        assert (await store.review_default(second.id))["enabled"] is False
        assert (await store.review_default(first.id))["enabled"] is True
        # A created-but-never-run session must not trigger automatic review.
        assert await store.pending_default_reviews() == []
        async with store.engine.begin() as conn:
            await conn.execute(
                update(db.sessions)
                .where(db.sessions.c.id == first.id)
                .values(latest_turn_end_seq=1)
            )
        assert await store.pending_default_reviews() == [(first.id, owner)]
        assert (
            await store.pending_default_reviews() == []
        )  # Lease prevents repeated initializations.

    asyncio.run(run())


def test_discussion_engine_reads_changed_global_threshold(committee_setup):
    s = committee_setup
    asyncio.run(s.store.set_ai_preferences(s.user_id, {"committeeMaxRounds": 5}))
    s.response_mentions = ["codex", "claude"]
    state = create(s, activities={"codex": "active", "claude": "active"}, max_rounds=20)
    row = tick(s, state, count=30)
    assert row["status"] == "decision_required" and row["round"] == 5
    count = len(row["messages"])
    row = tick(s, row, count=3)
    assert len(row["messages"]) == count


def test_auto_review_uses_existing_loop_and_still_waits_for_tests(review_setup):
    s = review_setup
    asyncio.run(s.store.set_ai_preferences(s.user_id, {"committeeMaxRounds": 20}))
    result = asyncio.run(s.loop.apply_session_default(s.sid, user_id=s.user_id))
    assert result["authorization"]["mode"] == "settings"
    assert (
        result["stage"] == "awaiting_tests" and result["config"]["maxExchanges"] == 20
    )
    asyncio.run(s.loop.step(result["id"], user_id=s.user_id))
    saved = asyncio.run(s.loop.get(s.sid, user_id=s.user_id))
    assert saved["stage"] == "awaiting_tests"
    assert not s.ai.calls


def test_mcp_toggle_keeps_private_values_and_disables_runtime_delivery(api):
    client, headers = api
    connector = create_device(client, headers)
    store = client.app.state.store
    owner = asyncio.run(store.get_connector(connector)).userId
    asyncio.run(
        store.put_extension_config(
            "mcp-test",
            owner,
            {
                "key": "mcp-test",
                "id": "test",
                "connectorId": connector,
                "runtimeId": None,
                "command": ["tool"],
                "env": {"PRIVATE_VALUE": "test-secret-value"},
                "headers": {},
            },
        )
    )
    response = client.patch(
        "/api/v2/extensions/mcp/mcp-test", headers=headers, json={"enabled": False}
    )
    assert response.status_code == 200 and "test-secret-value" not in response.text
    assert asyncio.run(store.runtime_mcp_entries(connector, "codex")) == []
    assert (
        asyncio.run(store.extension_configs(owner))[0]["env"]["PRIVATE_VALUE"]
        == "test-secret-value"
    )
    assert (
        client.patch(
            "/api/v2/extensions/mcp/mcp-test", headers=headers, json={"enabled": True}
        ).status_code
        == 200
    )
    assert len(asyncio.run(store.runtime_mcp_entries(connector, "codex"))) == 1


def test_backup_and_device_logs_are_authorized(api, monkeypatch):
    client, headers = api
    connector = create_device(client, headers)
    rpc = client.app.state.rpc
    request = AsyncMock(return_value={"level": "INFO", "items": []})
    monkeypatch.setattr(rpc, "request", request)
    assert (
        client.get(f"/api/v2/connectors/{connector}/logs", headers=headers).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v2/connectors/{connector}/logs",
            headers=headers,
            json={"level": "TRACE"},
        ).status_code
        == 422
    )
    assert (
        client.get("/api/v2/connectors/missing/logs", headers=headers).status_code
        == 404
    )
    assert request.await_count == 1
    store = client.app.state.store
    owner = asyncio.run(store.get_connector(connector)).userId

    async def demote():
        async with store.engine.begin() as conn:
            await conn.execute(
                update(db.users).where(db.users.c.id == owner).values(role="member")
            )

    asyncio.run(demote())
    assert client.post("/api/v2/service/backups", headers=headers).status_code == 403
    assert (
        client.get("/api/v2/service/status", headers=headers).json()["canBackup"]
        is False
    )


def test_mcp_text_command_uses_existing_argv_and_does_not_serialize_original():
    from agent_server.core.extensions import McpConfig

    config = McpConfig(
        id="example", connectorId="device", commandText='npx -y "package with spaces"'
    )
    assert config.command == ["npx", "-y", "package with spaces"]
    assert "commandText" not in config.model_dump()
    for value in ['"unterminated', " ".join(["arg"] * 41)]:
        with pytest.raises(ValueError):
            McpConfig(id="example", connectorId="device", commandText=value)
    with pytest.raises(ValueError):
        McpConfig(
            id="example", connectorId="device", command=["tool"], commandText="other"
        )


def test_skill_delete_reaches_dashboard_before_refreshed_snapshot(api, monkeypatch):
    from agent_server.services.skills import SkillsService

    client, headers = api
    device = create_device(client, headers)
    monkeypatch.setattr(
        SkillsService, "delete", AsyncMock(return_value={"ok": True, "scope": "device"})
    )
    ticket = client.post(
        "/ws-ticket",
        headers=headers,
        json={"clientId": "block5-browser", "scope": {"dashboard": True}},
    )
    assert ticket.status_code == 200
    with client.websocket_connect(
        f"/dashboard/ws?ticket={ticket.json()['ticket']}"
    ) as socket:
        assert socket.receive_json()["type"] == "dashboard.snapshot"
        response = client.delete(
            f"/api/v2/skills/pdf?connectorId={device}&runtimeId=codex", headers=headers
        )
        assert response.status_code == 200
        assert socket.receive_json() == {"type": "skills.changed"}
        assert socket.receive_json()["type"] == "dashboard.snapshot"


@pytest.mark.parametrize("threshold", [5, 10, 20])
def test_merged_committee_fuse_then_conclude_is_durable_and_idempotent(committee_setup, threshold):
    s = committee_setup
    asyncio.run(s.store.set_ai_preferences(s.user_id, {"committeeMaxRounds": 20}))
    s.response_mentions = ["codex", "claude"]
    state = create(s, activities={"codex": "active", "claude": "active"}, max_rounds=20)
    tick(s, state, count=3)
    asyncio.run(s.store.set_ai_preferences(s.user_id, {"committeeMaxRounds": threshold}))
    fused = tick(s, state, count=threshold * 3)
    assert fused["status"] == "decision_required" and fused["round"] == threshold
    calls = len(s.calls)
    concluded = asyncio.run(s.committee.conclude(state["id"], s.user_id))
    assert concluded["status"] == "finished" and concluded["endedAt"]
    assert concluded["queue"] == [] and concluded["nextMentions"] == []
    assert concluded["summary"]["consensus"] == ["review carefully"]
    assert {row["sender"] for row in concluded["summary"]["views"]} == {"codex", "claude"}
    assert concluded["summary"]["disagreements"]
    repeated = asyncio.run(s.committee.conclude(state["id"], s.user_id))
    assert repeated["summary"] == concluded["summary"]
    assert repeated["endedAt"] == concluded["endedAt"]
    tick(s, state, count=3)
    assert len(s.calls) == calls
