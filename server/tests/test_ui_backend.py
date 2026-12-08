import asyncio
import time
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select
from test_connector_deletion import add_session, create_device, create_project
from test_connector_deletion import api as api_fixture
from test_task_groups import Runs

from agent_server.core.auto_resume import QueueSync
from agent_server.core.forwarding import ForwardMessage
from agent_server.infra.db import schema as db
from agent_server.services.codex_credits import CodexCreditsService
from agent_server.services.forwarding import ForwardingService


@pytest.fixture(autouse=True)
def _assume_trusted_execution_proof(monkeypatch):
    """These tests cover the gates behind the execution-proof gate, as if a trusted
    per-execution proof existed. The real default (no proof -> never automatic)
    is covered by test_auto_consume_restriction.py (A-7/A-8 plan 1)."""
    from agent_server.services import codex_credits

    monkeypatch.setattr(codex_credits, "trusted_execution_proof", lambda reading: True)


api = api_fixture


@pytest.fixture
def device(api):
    client, headers = api
    connector = create_device(client, headers)
    store = client.app.state.store
    owner = asyncio.run(store.get_connector(connector)).userId
    return SimpleNamespace(
        client=client, headers=headers, store=store, connector=connector, user=owner
    )


def test_reset_credits_http_returns_iso_timestamps(device, monkeypatch):
    async def readings(user):
        assert user == device.user
        return [
            {
                "accountKey": "a" * 64,
                "connectorId": device.connector,
                "runtimeId": "codex",
                "status": "available",
                "available": 1,
                "credits": [
                    {
                        "id": "card-1",
                        "expiresAt": 1791272640000,
                        "label": "Reset",
                        "status": "available",
                    }
                ],
                "windows": [],
                "fetchedAt": 1791272640000,
            }
        ]

    monkeypatch.setattr(device.client.app.state.codex_credits, "readings", readings)
    response = device.client.get("/quota/codex/reset-credits", headers=device.headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["accounts"][0]["credits"][0]["expiresAt"] == "2026-10-06T07:44:00Z"
    assert body["accounts"][0]["fetchedAt"] == "2026-10-06T07:44:00Z"
    assert body["autoConsumeResetCredit"] is False


def test_reset_idempotency_is_durable_and_conflicting_replays_are_rejected(device):
    async def run():
        d = device
        calls = []
        source = {"connector_id": d.connector, "runtime_id": "codex"}

        async def sources(user):
            return {"a" * 64: source} if user == d.user else {}

        async def request(connector, method, params, **kwargs):
            assert method == "codexUsage.consume"
            calls.append(params)
            return {"outcome": "already_used"}

        svc = CodexCreditsService(d.store, SimpleNamespace(request=request))
        svc.sources = sources
        result = await svc.consume(d.user, "a" * 64, "fake-card", "request-key-001")
        assert result == {"outcome": "already_used"}

        async def offline(user):
            return {}

        svc.sources = offline
        assert (
            await svc.consume(d.user, "a" * 64, "fake-card", "request-key-001")
            == result
        )
        assert len(calls) == 1
        with pytest.raises(ValueError, match="idempotency_conflict"):
            await svc.consume(d.user, "a" * 64, "another-card", "request-key-001")
        with pytest.raises(KeyError):
            await svc.consume(
                "different-owner", "a" * 64, "fake-card", "request-key-001"
            )

    asyncio.run(run())


def test_auto_reset_default_off_weekly_gate_and_single_notification(device):
    async def run():
        d = device
        now = time.time()
        from auto_reset_support import running_codex
        executions = await running_codex(d)
        calls = []
        source = {
            "connector_id": d.connector,
            "runtime_id": "codex",
            "runtime_type": "codex",
            "account_key": "a" * 64,
        }

        async def sources(user):
            return {"a" * 64: source}

        async def request(connector, method, params, **kwargs):
            calls.append(method)
            if method == "codexUsage.read":
                return {
                    "status": "available",
                    "fetchedAt": now * 1000,
                    "ageSeconds": 0,
                    # A-8a (67e476dc): automatic consumption needs the verified credential identity.
                    "consumptionIdentity": {
                        "accountKey": "a" * 64, "accountId": "workspace-a", "userId": "user-a",
                    },
                    "runningExecutions": executions,
                    "windows": [
                        {
                            "kind": "weekly",
                            "resetTimeSource": "provider",
                            "remainingPercent": 0,
                            "resetsAt": (now + 4 * 86400) * 1000,
                        }
                    ],
                    "resetCredits": {
                        "available": 1,
                        "credits": [
                            {"id": "fake-card", "status": "available", "expiresAt": (now + 5 * 86400) * 1000}
                        ],
                    },
                }
            return {"outcome": "reset"}

        svc = CodexCreditsService(
            d.store, SimpleNamespace(request=request), clock=lambda: now
        )
        svc.sources = sources
        await svc.automatic(d.user)
        assert calls == []
        await d.store.set_ai_preferences(d.user, {"autoConsumeResetCredit": True})
        await svc.automatic(d.user)
        await svc.automatic(d.user)
        assert calls.count("codexUsage.consume") == 1
        notifications = await d.store.notifications(d.user)
        assert (
            len(notifications) == 1
            and notifications[0]["type"] == "codex.reset_credit_consumed"
        )

    asyncio.run(run())


def test_enrollment_single_use_expiry_ownership_and_rename(
    device, monkeypatch, tmp_path
):
    d = device
    wheel = tmp_path / "anywhere_cli-2.9.0-py3-none-any.whl"
    wheel.write_bytes(b"test-artifact-not-installed")
    monkeypatch.setenv("AGENT_SERVER_CONNECTOR_WHEEL_PATH", str(wheel))
    issued = d.client.post("/connectors/enrollment-tokens", headers=d.headers)
    assert issued.status_code == 200, issued.text
    enrollment = issued.json()
    assert "--token " + enrollment["token"] in enrollment["installCommand"]
    identifier = enrollment["enrollmentId"]
    status_url = "/connectors/enrollment-tokens/" + identifier
    assert d.client.get(status_url, headers=d.headers).json()["status"] == "waiting"
    assert d.client.get(status_url).status_code == 401
    body = {"token": enrollment["token"], "installationId": str(uuid4())}
    enrolled = d.client.post("/connectors/enroll", json=body)
    assert enrolled.status_code == 200, enrolled.text
    assert d.client.post("/connectors/enroll", json=body).status_code == 409
    status = d.client.get(status_url, headers=d.headers).json()
    assert status["status"] == "registered" and not status["online"]
    connector = enrolled.json()["connectorId"]
    renamed = d.client.patch(
        "/connectors/" + connector, headers=d.headers, json={"name": "My server"}
    )
    assert (
        renamed.status_code == 200
        and renamed.json()["connector"]["name"] == "My server"
    )
    expired = asyncio.run(d.store.create_enrollment(d.user, now=time.time() - 601))
    assert (
        d.client.post(
            "/connectors/enroll",
            json={"token": expired["token"], "installationId": str(uuid4())},
        ).status_code
        == 409
    )

    async def digest_only():
        async with d.store.engine.connect() as conn:
            row = (
                (
                    await conn.execute(
                        select(db.connector_enrollments).where(
                            db.connector_enrollments.c.id == identifier
                        )
                    )
                )
                .mappings()
                .one()
            )
            assert enrollment["token"] not in str(dict(row))

    asyncio.run(digest_only())
    script = d.client.get("/install.sh")
    assert script.status_code == 200
    assert "anywhere_cli-2.9.0-py3-none-any.whl" in script.text
    assert "__AA_" not in script.text


def test_skill_counts_queue_and_session_defaults_survive_roundtrip(device):
    async def run():
        d = device
        await d.store.set_ai_preferences(d.user, {"autoResume": False})
        project = await d.store.create_project(
            user_id=d.user,
            connector_id=d.connector,
            name="Skills",
            workspace_path="/work/Skills",
        )
        session = await d.store.create_session(
            connector_id=d.connector,
            project_id=project.id,
            runtime="codex",
            external_session_id="native",
            title="Skill task",
            cwd=None,
            takeover=True,
        )
        assert not (await d.store.auto_resume_view(session.id))["enabled"]
        await d.store.set_ai_preferences(d.user, {"autoResume": True})
        assert not (await d.store.auto_resume_view(session.id))["enabled"]
        await d.store.set_skill_default(d.user, d.connector, "codex", "ponytail", True)
        await d.store.record_skill_usage(session, "message-1", ["ponytail"], d.user)
        await d.store.record_skill_usage(session, "message-1", ["ponytail"], d.user)
        assert (await d.store.skill_preferences(d.user, d.connector, "codex"))[
            "ponytail"
        ] == {"isDefault": True, "useCount": 1}
        await d.store.session_skill_settings(session.id, ["ponytail"])
        request = QueueSync(
            origin="test-origin",
            revision=1,
            items=[{"id": "message-2", "content": "work", "skills": ["ponytail"]}],
        )
        await d.store.sync_resume_queue(session.id, request)
        assert (
            await d.store.claim_manual_resume_queue(
                session.id, request.items[0].message()
            )
            == "claimed"
        )
        await d.store.delete_skill_preferences(d.user, d.connector, "codex", "ponytail")
        assert await d.store.skill_preferences(d.user, d.connector, "codex") == {}
        assert (await d.store.session_skill_settings(session.id))[
            "disabledSkills"
        ] == []

    asyncio.run(run())


def test_forward_to_empty_project_creates_once_and_rejects_wrong_project(device):
    d = device
    source_project = create_project(d.client, d.headers, d.connector, "Source")
    target_project = create_project(d.client, d.headers, d.connector, "Empty")
    source = add_session(d.client, d.connector, source_project, "source-native")
    runs = Runs(d.store)
    svc = ForwardingService(d.store, runs)
    request = ForwardMessage(
        projectId=target_project,
        content="A reply",
        note="Please review",
        operationId="forward-op-001",
    )
    result = asyncio.run(svc.forward(source, request, d.user))
    assert result["created"] and result["projectId"] == target_project
    assert asyncio.run(svc.forward(source, request, d.user)) == result
    assert len(runs.calls) == 1 and "Please review" in runs.calls[0].content
    with pytest.raises(ValueError, match="forward_target_unavailable"):
        asyncio.run(
            svc.forward(
                source,
                ForwardMessage(
                    projectId=source_project,
                    targetSessionId=result["sessionId"],
                    content="Another",
                    operationId="forward-op-002",
                ),
                d.user,
            )
        )
