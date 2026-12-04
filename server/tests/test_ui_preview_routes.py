"""Exercise the nine HTTP paths listed in the PR-1 preview handoff."""

import pytest
from test_connector_deletion import add_session, create_device, create_project
from test_connector_deletion import api as api_fixture

api = api_fixture


@pytest.mark.parametrize(
    "suffix,expected",
    [
        ("checkpoints", 409),
        ("auto-resume", 200),
        ("goal", 200),
        ("planning", 200),
        ("quota", 200),
        ("review-loop", 200),
    ],
)
def test_preview_session_routes_exist_and_missing_sessions_are_404(
    api, suffix, expected
):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "preview-test")
    session = add_session(client, device, project, "preview-test")
    response = client.get(f"/sessions/{session}/{suffix}", headers=headers)
    assert response.status_code == expected, response.text
    assert client.get(f"/sessions/missing/{suffix}", headers=headers).status_code == 404


def test_preview_project_git_route_exists(api):
    client, headers = api
    device = create_device(client, headers)
    project = create_project(client, headers, device, "preview-test")
    response = client.get(f"/projects/{project}/git", headers=headers)
    assert response.status_code == 503, response.text  # Connector deliberately offline.
    assert client.get("/projects/missing/git", headers=headers).status_code == 404


def test_preview_fs_route_exists(api):
    client, headers = api
    device = create_device(client, headers)
    response = client.post(
        f"/connectors/{device}/fs/list", json={"root": "/work"}, headers=headers
    )
    assert response.status_code == 409, response.text
    assert (
        client.post(
            "/connectors/missing/fs/list", json={"root": "/work"}, headers=headers
        ).status_code
        == 404
    )


def test_preview_ws_ticket_route_exists(api):
    client, headers = api
    response = client.post(
        "/ws-ticket",
        json={"clientId": "preview-test", "scope": {"dashboard": True}},
        headers=headers,
    )
    assert response.status_code == 200, response.text
