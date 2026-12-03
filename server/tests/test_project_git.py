import asyncio
from unittest.mock import AsyncMock

import pytest
from connector.local import project_git
from test_connector_deletion import api as api_fixture
from test_connector_deletion import create_device, create_project

from agent_server.infra.connector_rpc import ConnectorOfflineError, ConnectorRpcError

api = api_fixture


@pytest.fixture
def setup(api, tmp_path, monkeypatch):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "GitProject")
    root = tmp_path / "source"
    root.mkdir()
    (root / "app.py").write_text("safe")
    monkeypatch.setenv("AGENT_CONNECTOR_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("AGENT_CONNECTOR_KV_FILE", str(tmp_path / "kv.json"))
    monkeypatch.setenv("AA_PROJECT_AUTO_GIT", "1")
    calls = []

    async def request(connector_id, method, params, **kwargs):
        calls.append((connector_id, method, params))
        try:
            return await asyncio.to_thread(
                project_git.dispatch,
                method.rsplit(".", 1)[1],
                {**params, "root": str(root)},
            )
        except (ValueError, OSError) as error:
            raise ConnectorRpcError(type(error).__name__, str(error)) from error

    rpc = AsyncMock(side_effect=request)
    monkeypatch.setattr(client.app.state.rpc, "request", rpc)
    return client, headers, device, project, root, calls, rpc


def test_readonly_status_preview_and_confirmed_archive(setup):
    client, headers, device, project, root, calls, _ = setup
    path = f"/projects/{project}/git"
    response = client.get(path, headers=headers)
    assert response.status_code == 200 and response.json()["kind"] == "folder"
    assert not (root / ".git").exists()
    assert calls[0] == (device, "project.git.status", {"root": "/work/GitProject"})
    preview = client.post(
        path + "/preview", headers=headers, json={"purpose": "baseline"}
    )
    assert preview.status_code == 200, preview.text
    assert project_git.head(root) is None
    result = client.post(
        path + "/archive",
        headers=headers,
        json={"purpose": "baseline", "token": preview.json()["token"]},
    )
    assert result.status_code == 200 and result.json()["changed"]
    assert project_git.head(root) == result.json()["commit"]


def test_invalid_payload_and_missing_auth_never_reach_connector(setup):
    client, headers, _, project, _, calls, _ = setup
    path = f"/projects/{project}/git"
    assert client.get(path).status_code == 401
    assert client.get("/projects/missing/git", headers=headers).status_code == 404
    for route, body in [
        ("preview", {"purpose": "turn"}),
        ("preview", {"purpose": "baseline", "root": "/etc"}),
        ("archive", {"purpose": "accepted", "token": "wrong"}),
        ("settings", {"enabled": "false"}),
    ]:
        assert (
            client.post(path + "/" + route, headers=headers, json=body).status_code
            == 422
        )
    assert calls == []


def test_changed_preview_and_disabled_global_switch(setup):
    client, headers, _, project, root, _, _ = setup
    path = f"/projects/{project}/git"
    response = client.post(
        path + "/preview", headers=headers, json={"purpose": "baseline"}
    )
    (root / "app.py").write_text("changed")
    stale = client.post(
        path + "/archive",
        headers=headers,
        json={"purpose": "baseline", "token": response.json()["token"]},
    )
    assert stale.status_code == 409 and project_git.head(root) is None
    disabled = client.post(path + "/settings", headers=headers, json={"enabled": False})
    assert disabled.status_code == 200 and not disabled.json()["enabled"]
    assert (
        client.post(
            path + "/preview", headers=headers, json={"purpose": "baseline"}
        ).status_code
        == 409
    )


def test_offline_is_not_reported_as_plain_folder(setup):
    client, headers, _, project, _, _, rpc = setup
    rpc.side_effect = ConnectorOfflineError("offline")
    result = client.get(f"/projects/{project}/git", headers=headers)
    assert result.status_code == 503
