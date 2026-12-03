import asyncio
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from connector.core.json_kv import JsonKeyValueStore
from connector.local import project_git as pg
from connector.local import worktrees as wt
from connector.server.runtime_turn_rpc import dispatch_session_create


def baseline_create():
    spec = importlib.util.spec_from_file_location("baseline_create", Path(__file__).with_name("session_create_6753cfda.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.dispatch_session_create


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("case", ["plain", "missing", "symlink", "unreadable_parent_git"])
def test_native_create_matches_6753_for_all_git_failures(tmp_path, monkeypatch, enabled, case):
    root = tmp_path / "project"
    if case != "missing":
        root.mkdir()
    if case == "symlink":
        target = tmp_path / "target"
        target.mkdir()
        root.rmdir()
        root.symlink_to(target, target_is_directory=True)
    monkeypatch.setenv("AA_PROJECT_AUTO_GIT", "1" if enabled else "0")
    monkeypatch.setenv("AGENT_CONNECTOR_DATA_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("AGENT_CONNECTOR_KV_FILE", str(tmp_path / "state/kv.json"))
    original = Path.stat
    def guarded(path, *args, **kwargs):
        if case == "unreadable_parent_git" and path == tmp_path / ".git":
            raise PermissionError("unreadable ancestor .git")
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, "stat", guarded)
    monkeypatch.setenv("AA_CONNECTOR_PROFILE", "fork")
    monkeypatch.setenv("AA_FORK_RUNTIME_BROKER", "1")
    payload = {"sessionId": "session", "content": "hello", "cwd": str(root)}
    calls = []
    for create in [baseline_create(), dispatch_session_create]:
        runtime = SimpleNamespace(identity=SimpleNamespace(runtime="codex"), create_and_start_session=AsyncMock(return_value=SimpleNamespace(ok=True, message=None, code=None, result={}, source_observation=None)))
        assert asyncio.run(create(runtime, payload)) == {}
        calls.append(runtime.create_and_start_session.call_args)
    assert calls[0] == calls[1]
    assert not (tmp_path / "state").exists()
    if not root.is_symlink() and root.exists():
        assert list(root.iterdir()) == []


def test_disabled_ensure_never_checks_or_writes(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_PROJECT_AUTO_GIT", "0")
    def forbidden(*args, **kwargs):
        raise AssertionError("disabled ensure touched Git/path/KV")
    monkeypatch.setattr(pg, "root_path", forbidden)
    monkeypatch.setattr(pg, "readonly_store", forbidden)
    monkeypatch.setattr(pg, "git", forbidden)
    assert pg.ensure("/nonexistent/link")["kind"] == "folder"


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def setup_project(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_PROJECT_AUTO_GIT", "1")
    monkeypatch.setenv("AGENT_CONNECTOR_DATA_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("AGENT_CONNECTOR_KV_FILE", str(tmp_path / "state/kv.json"))
    root = tmp_path / "project"
    root.mkdir()
    (root / "safe.txt").write_text("safe")
    return root


def test_preview_skip_and_stale_confirmation_are_readonly(tmp_path, monkeypatch):
    root = setup_project(tmp_path, monkeypatch)
    before = snapshot(tmp_path)
    preview = pg.dispatch("preview", {"root": str(root), "purpose": "baseline"})
    assert pg.dispatch("preview", {"root": str(root), "purpose": "baseline"}) == preview
    assert pg.ensure(str(root))["needsBaseline"]
    assert snapshot(tmp_path) == before
    assert not (tmp_path / "state").exists()
    with pytest.raises(ValueError):
        pg.dispatch("archive", {"root": str(root), "purpose": "baseline", "token": "stale"})
    assert snapshot(tmp_path) == before
    assert not (tmp_path / "state").exists()
    result = pg.dispatch("archive", {"root": str(root), "purpose": "baseline", "token": preview["token"]})
    assert result["commit"]
    assert not pg.ensure(str(root))["needsBaseline"]


def test_nested_negations_cannot_resurrect_sensitive_paths_and_list_matches_tree(tmp_path, monkeypatch):
    root = setup_project(tmp_path, monkeypatch)
    names = [".env", "secret.pem", ".git-credentials", "id_ecdsa", "id_dsa", ".pgpass", ".kube/config", ".docker/config.json", "service-account-prod.json", "infra.tfstate", "infra.tfvars", ".htpasswd", "key.ppk", "vpn.ovpn", ".gnupg/private", "prod.env"]
    for directory in [root, root / "nested"]:
        directory.mkdir(exist_ok=True)
        (directory / ".gitignore").write_text("!.env\n!*.pem\n!*\n")
        for name in names:
            path = directory / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("must not archive")
    before = snapshot(tmp_path)
    preview = pg.dispatch("preview", {"root": str(root), "purpose": "baseline"})
    assert snapshot(tmp_path) == before
    assert not (root / ".git").exists()
    listed = {item["path"] for item in preview["files"] if item["status"] != "D"}
    assert listed == {"safe.txt", ".gitignore", "nested/.gitignore"}
    pg.dispatch("archive", {"root": str(root), "purpose": "baseline", "token": preview["token"]})
    actual = set(wt.git(root, "ls-tree", "-r", "--name-only", "HEAD").decode().splitlines())
    assert actual == listed
    for excluded in preview["excluded"]:
        assert not any(path == excluded.rstrip("/") or path.startswith(excluded.rstrip("/") + "/") for path in actual)
    assert not any(pg.sensitive(path) for path in actual)
    assert not pg.ensure(str(root))["needsBaseline"]


def test_readonly_kv_does_not_create_directory_or_lock(tmp_path):
    target = tmp_path / "absent/kv.json"
    store = JsonKeyValueStore(target, read_only=True)
    assert store.get("missing") is None
    assert not target.parent.exists()
    with pytest.raises(RuntimeError):
        store.set("a", {})


def test_legacy_initialize_cannot_bypass_list_consent(tmp_path, monkeypatch):
    root = setup_project(tmp_path, monkeypatch)
    before = snapshot(tmp_path)
    with pytest.raises(ValueError, match="确认"):
        pg.dispatch("initialize", {"root": str(root)})
    assert snapshot(tmp_path) == before
    assert not (tmp_path / "state").exists()


def test_git_strips_all_config_environment_sources(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.worktree")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "/outside")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/outside/config")
    recorded = {}
    def run(*args, **kwargs):
        recorded.update(kwargs["env"])
        return SimpleNamespace(returncode=0, stdout=b"ok")
    monkeypatch.setattr(wt.subprocess, "run", run)
    assert wt.git(tmp_path, "status", env={"GIT_CONFIG_SYSTEM": "/outside"}) == b"ok"
    assert not any(name.startswith("GIT_CONFIG_") for name in recorded)


def test_persisted_off_switch_never_checks_project_or_writes(tmp_path, monkeypatch):
    root = setup_project(tmp_path, monkeypatch)
    writer = JsonKeyValueStore.default()
    writer.set("project-git-enabled", {"enabled": False})
    before = snapshot(tmp_path)
    def forbidden(*args, **kwargs):
        raise AssertionError("disabled ensure checked project")
    monkeypatch.setattr(pg, "root_path", forbidden)
    monkeypatch.setattr(pg, "git", forbidden)
    assert not pg.ensure(str(root))["enabled"]
    assert snapshot(tmp_path) == before
