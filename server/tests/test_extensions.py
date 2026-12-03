import asyncio
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pydantic import BaseModel
from test_task_groups import api as api  # noqa: PLC0414
from test_task_groups import setup as task_setup_fixture

task_setup = task_setup_fixture


@pytest.fixture
def setup(task_setup):
    s = task_setup
    project = asyncio.run(
        s.store.get_project(s.request["projectId"], user_id=s.user_id)
    )
    s.connector = project.connectorId
    session = asyncio.run(
        s.store.create_session(
            connector_id=s.connector,
            project_id=project.id,
            user_id=s.user_id,
            runtime="codex",
            runtime_id="codex",
            external_session_id="native",
            title="Source",
            cwd=None,
            takeover=True,
        )
    )
    s.sid = session.id
    return s


def credential(s):
    response = s.client.post(
        "/api/v2/extensions/credentials", headers=s.headers, json={}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["token"]}


def tool(s, headers, operation="review-request-001"):
    return s.client.post(
        "/api/v2/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "request_review",
                "arguments": {
                    "sessionId": s.sid,
                    "content": "Please review",
                    "operationId": operation,
                },
            },
        },
    )


def test_mcp_scopes_add_remove_and_redaction(setup, monkeypatch, caplog):
    s = setup
    monkeypatch.setattr(
        s.store,
        "get_device_runtime",
        AsyncMock(
            return_value={
                "runtimeType": "codex",
                "capabilities": {"mcpManagement": True},
            }
        ),
    )
    for scope, secret in [(None, "global-secret"), ("codex", "runtime-secret")]:
        response = s.client.post(
            "/api/v2/extensions/mcp",
            headers=s.headers,
            json={
                "id": "docs",
                "connectorId": s.connector,
                "runtimeId": scope,
                "command": ["node", "server.js"],
                "env": {"API_KEY": secret},
            },
        )
        assert response.status_code == 200, response.text
        assert secret not in response.text
    rows = asyncio.run(s.store.runtime_mcp_entries(s.connector, "codex"))
    assert len(rows) == 1 and rows[0]["env"]["API_KEY"] == "runtime-secret"
    listing = s.client.get("/api/v2/extensions/mcp", headers=s.headers).json()[
        "servers"
    ]
    scoped = next(r for r in listing if r["runtimeId"] == "codex")
    assert (
        s.client.delete(
            "/api/v2/extensions/mcp/" + scoped["key"], headers=s.headers
        ).status_code
        == 200
    )
    assert (
        asyncio.run(s.store.runtime_mcp_entries(s.connector, "codex"))[0]["env"][
            "API_KEY"
        ]
        == "global-secret"
    )
    assert "global-secret" not in caplog.text and "runtime-secret" not in caplog.text


def test_invalid_configs_and_wrong_mcp_credentials_are_refused(setup):
    s = setup
    response = s.client.post(
        "/api/v2/extensions/mcp",
        headers=s.headers,
        json={"id": "bad", "connectorId": s.connector, "url": "file:///tmp/key"},
    )
    assert response.status_code == 422
    assert tool(s, {}).status_code == 401
    assert tool(s, {"Authorization": "Bearer aa_mcp_wrong"}).status_code == 401
    assert tool(s, s.headers).status_code == 401


def test_request_only_pending_then_explicit_user_approval(setup, monkeypatch):
    s = setup
    work = credential(s)
    calls = []

    async def enable(sid, payload, *, user_id):
        calls.append((sid, payload, user_id))
        assert (
            payload.authorization == "button"
            and payload.reviewer["runtimeId"] == "claude"
        )
        return {"id": "authorized-loop"}

    class Enable(BaseModel):
        operationId: str
        authorization: str
        reviewer: dict
        tests: list

    monkeypatch.setitem(
        sys.modules, "agent_server.core.review_loop", SimpleNamespace(Enable=Enable)
    )
    monkeypatch.setitem(
        sys.modules,
        "agent_server.api.review_loop",
        SimpleNamespace(service=lambda _: SimpleNamespace(enable=enable)),
    )
    response = tool(s, work)
    assert response.status_code == 200, response.text
    saved = s.client.get(
        "/api/v2/extensions/review-requests", headers=s.headers
    ).json()["requests"]
    assert len(saved) == 1 and saved[0]["status"] == "pending" and calls == []
    tool(s, work)
    assert (
        len(
            s.client.get(
                "/api/v2/extensions/review-requests", headers=s.headers
            ).json()["requests"]
        )
        == 1
    )
    path = "/api/v2/extensions/review-requests/" + saved[0]["id"] + "/approve"
    body = {
        "reviewer": {"runtime": "claude", "runtimeId": "claude"},
        "tests": [{"command": "true", "timeoutSeconds": 10}],
    }
    assert s.client.post(path, headers=work, json=body).status_code == 401
    same_author = {**body, "reviewer": {"runtime": "codex", "runtimeId": "codex"}}
    assert s.client.post(path, headers=s.headers, json=same_author).status_code == 409
    assert calls == []
    approved = s.client.post(path, headers=s.headers, json=body)
    assert approved.status_code == 200, approved.text
    assert len(calls) == 1
    assert (
        s.client.post(path, headers=s.headers, json=body).status_code == 200
        and len(calls) == 1
    )
    assert (
        s.client.delete("/api/v2/extensions/credentials", headers=s.headers).status_code
        == 200
    )
    assert tool(s, work, "request-after-revoke").status_code == 401


def test_missing_authorization_dependency_keeps_request_pending(setup, monkeypatch):
    from agent_server.api import review_loop

    monkeypatch.delattr(review_loop, "service")
    s = setup
    work = credential(s)
    assert tool(s, work).status_code == 200
    saved = s.client.get(
        "/api/v2/extensions/review-requests", headers=s.headers
    ).json()["requests"][0]
    response = s.client.post(
        "/api/v2/extensions/review-requests/" + saved["id"] + "/approve",
        headers=s.headers,
        json={
            "reviewer": {"runtime": "claude", "runtimeId": "claude"},
            "tests": [{"command": "true"}],
        },
    )
    assert response.status_code == 503
    assert "dependency_unavailable" in response.text
    assert (
        s.client.get("/api/v2/extensions/review-requests", headers=s.headers).json()[
            "requests"
        ][0]["status"]
        == "pending"
    )


@pytest.mark.parametrize("capable", [True, False])
def test_server_projects_mcp_at_real_runtime_start_by_capability(tmp_path, capable):
    from test_runtime_instances_lifecycle import (
        _discover_types,
        _make_client,
        _v2_discovery,
    )

    discovery = _v2_discovery(runtime_type="stub-cli" if capable else "codex")
    discovery["runtimeTypes"][0]["capabilities"]["mcpManagement"] = capable
    client, rpc, connector, headers = _make_client(tmp_path, discovery)
    _discover_types(client, connector, headers)
    response = client.post(
        "/api/v2/extensions/mcp",
        headers=headers,
        json={
            "id": "docs",
            "connectorId": connector,
            "command": ["node", "server.js"],
            "env": {"KEY": "startup-private"},
        },
    )
    assert response.status_code == 200, response.text
    created = client.post(
        f"/connectors/{connector}/runtimes",
        headers=headers,
        json={
            "runtimeType": "stub-cli" if capable else "codex",
            "name": "Managed startup",
            "config": {"home": "/tmp/stub"},
            "active": True,
        },
    )
    assert created.status_code == 201, created.text
    params = next(
        p for _, method, p in reversed(rpc.requests) if method == "runtime.start"
    )
    if capable:
        assert params["mcpServers"][0]["env"]["KEY"] == "startup-private"
    else:
        assert "mcpServers" not in params
