"""A-12 on real PostgreSQL: grants API, every file endpoint, and the real
Connector FileOps boundary (the fake transport forwards to connector code)."""

import asyncio
import os

import pytest
from test_backend_mvp import seed_codex_model_catalog, seed_runtime_capabilities
from test_connector_deletion import api as api_fixture
from test_connector_deletion import create_device

from connector.local.file_ops import FileOps, list_directories

api = api_fixture


class Device:
    """Routes Server RPCs to the real Connector file implementation."""

    def __init__(self, connector, *, legacy=False):
        self.connector = connector
        self.legacy = legacy
        self.calls = []
        self.ops = FileOps()

    async def is_online(self, cid):
        return True

    async def request(self, cid, method, params, *, timeout=30):
        from agent_server.infra.connector_rpc import ConnectorRpcError

        try:
            return await self._request(cid, method, params)
        except (PermissionError, OSError, ValueError) as exc:
            # Like the real transport: Connector errors arrive as RPC errors.
            raise ConnectorRpcError(getattr(exc, "code", exc.__class__.__name__), str(exc)) from None

    async def _request(self, cid, method, params):
        self.calls.append((method, dict(params)))
        if method == "fs.accessInfo":
            if self.legacy:
                raise RuntimeError("unsupported local method: fs.accessInfo")
            return {"fileAccessAuthorizationV1": True}
        if method == "fs.readDir":
            return await self.ops.read_dir(params)
        if method == "fs.readText":
            return await self.ops.read_text(params)
        if method == "fs.writeFile":
            return await self.ops.write_file(params)
        if method == "fs.prepareDownload":
            return await self.ops.prepare_download(params)
        if method == "fs.listDirectories":
            return list_directories(params)
        if method == "session.capabilities":
            return {"capabilitySet": {"revision": 1, "capabilities": [{
                "capabilityId": "session.send_message", "scope": "session", "runtime": "codex",
                "sessionId": params["sessionId"], "supported": True, "available": True, "allowed": True}]}}
        return {"sessionId": params.get("sessionId"), "externalSessionId": "native-" + str(params.get("sessionId")),
                "turnId": "t"}


@pytest.fixture
def env(api, tmp_path, monkeypatch):
    client, headers = api
    base = tmp_path.resolve()
    work = base / "project"
    (work / "src").mkdir(parents=True)
    (work / "src" / "a.txt").write_text("inside")
    (base / "outside").mkdir()
    (base / "outside" / "secret.txt").write_text("secret")
    (base / "project-evil").mkdir()
    (base / "project-evil" / "x.txt").write_text("evil")
    (base / "extra").mkdir()
    (base / "extra" / "b.txt").write_text("extra")
    os.symlink(base / "outside" / "secret.txt", work / "link.txt")
    connector = create_device(client, headers)
    async def seed_project():
        store = client.app.state.store
        owner = (await store.get_connector(connector)).userId
        return (await store.create_project(user_id=owner, connector_id=connector, name="a12",
                                           workspace_path=str(work), manually_created=True)).id
    project = asyncio.run(seed_project())
    seed_codex_model_catalog(client.app, connector)
    seed_runtime_capabilities(client.app, connector, "codex", "catalog.model", "session.send_message")
    device = Device(connector)
    monkeypatch.setattr(client.app.state.rpc, "is_online", device.is_online)
    monkeypatch.setattr(client.app.state.rpc, "request", device.request)
    response = client.post("/api/v2/sessions/create-and-start", headers=headers, json={
        "connectorId": connector, "projectId": project, "runtime": "codex", "content": "go", "cwd": str(work)})
    assert response.status_code == 200, response.text
    sid = response.json()["session"]["id"]
    return client, headers, connector, sid, base, work, device


def read_text(client, headers, connector, sid, path):
    return client.post(f"/api/v2/connectors/{connector}/fs/readText", headers=headers,
                       params={"sessionId": sid}, json={"path": path, "maxBytes": 4096})


def test_created_session_has_workdir_grant_and_reads_inside(env):
    client, headers, connector, sid, base, work, _ = env
    grants = client.get(f"/api/v2/sessions/{sid}/file-grants", headers=headers).json()
    assert grants["workdirAuthorized"] and grants["grants"][0]["root"] == str(work)
    r = read_text(client, headers, connector, sid, "src/a.txt")
    assert r.status_code == 200, r.text
    assert r.json()["content"] == "inside"


@pytest.mark.parametrize("path", [
    "../outside/secret.txt", "{base}/outside/secret.txt", "{base}/project-evil/x.txt",
    "{base}/project/../outside/secret.txt", "src/../../outside/secret.txt",
])
def test_outside_paths_rejected_by_server(env, path):
    client, headers, connector, sid, base, _, device = env
    r = read_text(client, headers, connector, sid, path.format(base=base))
    assert r.status_code == 403, r.text
    assert not [c for c in device.calls if c[0] == "fs.readText"]


def test_symlink_escape_rejected_by_connector(env):
    client, headers, connector, sid, *_ = env
    r = read_text(client, headers, connector, sid, "link.txt")
    assert r.status_code == 403 and "secret" not in r.text  # Connector refusal maps to 403


def test_write_list_and_download_bounded(env):
    client, headers, connector, sid, base, work, _ = env
    w = client.post(f"/api/v2/connectors/{connector}/fs/write", headers=headers, params={"sessionId": sid},
                    json={"path": "src/new.txt", "content": "ok"})
    assert w.status_code == 200, w.text
    assert (work / "src" / "new.txt").read_text() == "ok"
    bad = client.post(f"/api/v2/connectors/{connector}/fs/write", headers=headers, params={"sessionId": sid},
                      json={"path": "../outside/pwn.txt", "content": "x"})
    assert bad.status_code == 403 and not (base / "outside" / "pwn.txt").exists()
    listing = client.post(f"/api/v2/connectors/{connector}/fs/list", headers=headers, params={"sessionId": sid},
                          json={"path": "src"})
    assert listing.status_code == 200, listing.text
    assert {e["name"] for e in listing.json()["result"]["entries"]} >= {"a.txt", "new.txt"}
    out = client.post(f"/api/v2/connectors/{connector}/fs/list", headers=headers, params={"sessionId": sid},
                      json={"path": str(base)})
    assert out.status_code == 403
    dl = client.post(f"/api/v2/connectors/{connector}/fs/read", headers=headers, params={"sessionId": sid},
                     json={"path": "../outside/secret.txt"})
    assert dl.status_code == 403
    tok = client.post(f"/api/v2/connectors/{connector}/fs/preview-token", headers=headers,
                      params={"sessionId": sid}, json={"path": "../outside/secret.txt"})
    assert tok.status_code == 403


def test_root_query_and_missing_session_cannot_bypass(env):
    client, headers, connector, sid, base, *_ = env
    r = client.post(f"/api/v2/connectors/{connector}/fs/readText", headers=headers,
                    params={"root": str(base / "outside")}, json={"path": "secret.txt", "maxBytes": 100})
    assert r.status_code == 403
    # A client-supplied root is ignored: the relative path resolves inside the
    # session working directory, where no such file exists.
    r = client.post(f"/api/v2/connectors/{connector}/fs/readText", headers=headers,
                    params={"sessionId": sid, "root": str(base / "outside")},
                    json={"path": "secret.txt", "maxBytes": 100})
    assert r.status_code != 200 and "secret" not in r.text.replace("secret.txt", "")


def test_picker_lists_directory_names_only(env):
    client, headers, connector, sid, base, *_ = env
    r = client.post(f"/api/v2/connectors/{connector}/fs/list", headers=headers,
                    json={"root": str(base / "project"), "path": "."})
    assert r.status_code == 200, r.text
    entries = r.json()["result"]["entries"]
    assert {e["name"] for e in entries} == {"src"} and all(e["type"] == "directory" for e in entries)


def test_extra_grant_then_revoke_and_preview_token_dies(env):
    client, headers, connector, sid, base, *_ = env
    target = str(base / "extra" / "b.txt")
    assert read_text(client, headers, connector, sid, target).status_code == 403
    g = client.post(f"/api/v2/sessions/{sid}/file-grants", headers=headers,
                    json={"kind": "extra", "root": str(base / "extra")})
    assert g.status_code == 200, g.text
    assert read_text(client, headers, connector, sid, target).json()["content"] == "extra"
    tok = client.post(f"/api/v2/connectors/{connector}/fs/preview-token", headers=headers,
                      params={"sessionId": sid}, json={"path": target})
    assert tok.status_code == 200, tok.text
    sess = client.post("/api/v2/connectors/fs/preview-session", json={"previewToken": tok.json()["previewToken"]})
    assert sess.status_code == 200, sess.text
    access = sess.json()["previewAccessToken"]
    ok = client.post("/api/v2/connectors/fs/preview/readText", json={"previewAccessToken": access, "maxBytes": 100})
    assert ok.status_code == 200 and ok.json()["content"] == "extra"
    rv = client.delete(f"/api/v2/sessions/{sid}/file-grants/{g.json()['grant']['id']}", headers=headers)
    assert rv.status_code == 200
    assert read_text(client, headers, connector, sid, target).status_code == 403
    late = client.post("/api/v2/connectors/fs/preview/readText", json={"previewAccessToken": access, "maxBytes": 100})
    assert late.status_code == 403  # outstanding token cannot outlive the grant


def test_broad_and_invalid_roots(env):
    client, headers, connector, sid, *_ = env
    for root in ("/", "/home", "/home/alice"):
        r = client.post(f"/api/v2/sessions/{sid}/file-grants", headers=headers, json={"kind": "extra", "root": root})
        assert r.status_code == 428, (root, r.text)
    r = client.post(f"/api/v2/sessions/{sid}/file-grants", headers=headers,
                    json={"kind": "extra", "root": "/", "confirmBroad": True})
    assert r.status_code == 200
    for root in ("relative", "/a/../b"):
        r = client.post(f"/api/v2/sessions/{sid}/file-grants", headers=headers, json={"kind": "extra", "root": root})
        assert r.status_code == 422
    r = client.post(f"/api/v2/sessions/{sid}/file-grants", headers=headers, json={"kind": "workdir", "root": "/tmp"})
    assert r.status_code == 409


def test_other_user_and_other_session_isolated(env, api):
    client, headers, connector, sid, base, work, device = env
    other = client.post("/api/v2/sessions/create-and-start", headers=headers, json={
        "connectorId": connector, "projectId": None, "runtime": "codex", "content": "go2",
        "cwd": str(base / "extra")})
    if other.status_code == 200:
        sid2 = other.json()["session"]["id"]
        # Session 2's workdir grant does not extend session 1.
        assert read_text(client, headers, connector, sid, str(base / "extra" / "b.txt")).status_code == 403
        assert read_text(client, headers, connector, sid2, str(base / "extra" / "b.txt")).status_code == 200
    from agent_server.core.auth import create_user_access_token

    stranger = asyncio.run(client.app.state.store.create_user(
        user_id="stranger", password_hash="x"))
    h2 = {"Authorization": f"Bearer {create_user_access_token(stranger.userId)}"}
    assert client.get(f"/api/v2/sessions/{sid}/file-grants", headers=h2).status_code == 404
    r = read_text(client, h2, connector, sid, "src/a.txt")
    assert r.status_code in (403, 404) and "inside" not in r.text
    g = client.post(f"/api/v2/sessions/{sid}/file-grants", headers=h2, json={"kind": "extra", "root": "/srv/x"})
    assert g.status_code == 404


def test_legacy_connector_file_channels_closed(env):
    client, headers, connector, sid, *_ = env
    device = env[-1]
    device.legacy = True
    r = read_text(client, headers, connector, sid, "src/a.txt")
    assert r.status_code == 409 and "file_access_unavailable" in r.text
    assert not [c for c in device.calls if c[0] == "fs.readText"]


def test_session_deletion_removes_grants(env):
    client, headers, connector, sid, *_ = env
    store = client.app.state.store

    async def count():
        from sqlalchemy import text
        async with store._engine.connect() as conn:
            return (await conn.execute(text("SELECT count(*) FROM session_file_grants WHERE session_id=:s"),
                                       {"s": sid})).scalar_one()

    assert asyncio.run(count()) == 1

    async def delete():
        from sqlalchemy import text
        async with store._engine.begin() as conn:
            await conn.execute(text("DELETE FROM sessions WHERE id=:s"), {"s": sid})

    asyncio.run(delete())
    assert asyncio.run(count()) == 0


def test_in_flight_transfer_stops_after_revocation(monkeypatch):
    from agent_server.api import connector_files

    monkeypatch.setattr(connector_files, "GRANT_RECHECK_SECONDS", 0.0)
    grants = [{"root": "/data/extra"}]

    class Store:
        async def list_file_grants(self, session_id, *, user_id):
            return list(grants)

    closed = []

    async def chunks():
        try:
            for index in range(5):
                if index == 2:
                    grants.clear()  # user revokes mid-transfer
                yield b"x"
        finally:
            closed.append(True)

    async def consume():
        received = []
        with pytest.raises(RuntimeError):
            async for chunk in connector_files._revocable(chunks(), Store(), "u", "s", "/data/extra/f.bin", False):
                received.append(chunk)
        return received

    received = asyncio.run(consume())
    assert len(received) == 2 and closed == [True]  # bytes already sent cannot be recalled
