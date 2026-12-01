"""Regressions found in review of bb52e1b6; each case failed before its fix."""

import asyncio
import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from connector.local import project_git as pg
from connector.local import worktrees as wt


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_CONNECTOR_DATA_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("AGENT_CONNECTOR_KV_FILE", str(tmp_path / "state/kv.json"))
    monkeypatch.setenv("AA_PROJECT_AUTO_GIT", "1")
    return tmp_path


def make_repo(root: Path) -> Path:
    root.mkdir(parents=True)
    wt.git(root, "init")
    wt.git(root, "config", "user.name", "Test")
    wt.git(root, "config", "user.email", "test@localhost")
    (root / "app.py").write_text("v1\n")
    wt.git(root, "add", ".")
    wt.git(root, "commit", "-m", "baseline")
    return root


def group(char):
    return {"groupId": char * 40}


@pytest.mark.parametrize("switch", ["0", "1"])
def test_switch_never_turns_an_existing_repository_into_empty_conversations(env, monkeypatch, switch):
    monkeypatch.setenv("AA_PROJECT_AUTO_GIT", switch)
    repo = make_repo(env / "repo")
    result = wt.prepare({"root": str(repo), **group("a"), "count": 2})
    assert result["base"] != "conversation"
    assert all((Path(path) / "app.py").read_text() == "v1\n" for path in result["paths"])


def test_dirty_repository_is_an_actionable_error_unless_conversation_was_accepted(env):
    repo = make_repo(env / "repo")
    (repo / "app.py").write_text("dirty\n")
    with pytest.raises(ValueError, match="Commit or save"):
        wt.prepare({"root": str(repo), **group("a"), "count": 3})
    accepted = wt.prepare({"root": str(repo), **group("b"), "count": 3, "conversationAcknowledged": True})
    assert accepted["base"] == "conversation"


def test_plain_folder_multi_agent_requires_acknowledgement_on_device(env):
    folder = env / "folder"
    folder.mkdir()
    with pytest.raises(ValueError, match="退回会话模式"):
        wt.prepare({"root": str(folder), **group("a"), "count": 2})
    assert wt.prepare({"root": str(folder), **group("a"), "count": 1})["base"] == "conversation"


def test_conversation_directory_identity_matches_pre_upgrade_canonical_path(env):
    real = env / "real" / "proj"
    real.mkdir(parents=True)
    (env / "alias").symlink_to(env / "real", target_is_directory=True)
    root = env / "alias" / "proj"
    expected = hashlib.sha256(str(real.resolve()).encode()).hexdigest()  # 6753cfda identity
    result = wt.prepare({"root": str(root), **group("c"), "count": 2, "conversationAcknowledged": True})
    assert all(Path(path).parent.parent.name == expected for path in result["paths"])
    forced = wt.managed(str(root), "c" * 40, conversation=True)[1]
    assert forced.parent.name == expected


def test_archive_works_when_user_git_defaults_to_sha256(env, monkeypatch):
    home = env / "home"
    home.mkdir()
    (home / ".gitconfig").write_text("[init]\n\tdefaultObjectFormat = sha256\n")
    monkeypatch.setenv("HOME", str(home))
    project = env / "project"
    project.mkdir()
    (project / "a.txt").write_text("a\n")
    preview = pg.dispatch("preview", {"root": str(project), "purpose": "baseline"})
    result = pg.dispatch("archive", {"root": str(project), "purpose": "baseline", "token": preview["token"]})
    assert pg.head(project) == result["commit"]


def test_failed_confirmation_rolls_back_created_metadata_and_ignore(env, monkeypatch):
    project = env / "project"
    project.mkdir()
    (project / "a.txt").write_text("a\n")
    (project / ".gitignore").write_text("mine\n")
    preview = pg.dispatch("preview", {"root": str(project), "purpose": "baseline"})
    original = pg.plan

    def failing(path, kv, purpose, *, expected_tree=None):
        if expected_tree is not None:
            raise ValueError("存档文件已变化，请重新预览并确认")
        return original(path, kv, purpose, expected_tree=expected_tree)

    monkeypatch.setattr(pg, "plan", failing)
    with pytest.raises(ValueError, match="重新预览"):
        pg.dispatch("archive", {"root": str(project), "purpose": "baseline", "token": preview["token"]})
    assert not (project / ".git").exists()
    assert (project / ".gitignore").read_text() == "mine\n"
    assert pg.dispatch("status", {"root": str(project)})["kind"] == "folder"


def test_staged_rename_is_parsed_without_mangling_the_source_path(env):
    project = env / "project"
    project.mkdir()
    (project / "a.txt").write_text("a\n")
    preview = pg.dispatch("preview", {"root": str(project), "purpose": "baseline"})
    pg.dispatch("archive", {"root": str(project), "purpose": "baseline", "token": preview["token"]})
    (project / ".env").write_text("SECRET=1\n")
    wt.git(project, "config", "user.name", "Test")
    wt.git(project, "config", "user.email", "test@localhost")
    wt.git(project, "add", "--force", ".env")
    wt.git(project, "commit", "-m", "user tracked secret")
    wt.git(project, "mv", ".env", "prod.env")
    # Only a sensitive path moved; it must not look like unarchived source.
    assert not pg.dispatch("status", {"root": str(project)})["needsBaseline"]


def test_conversation_access_failure_still_blocks_session_like_6753cfda(env, monkeypatch):
    from connector.core import fork_profile
    from connector.runtime_protocol import RuntimeOperationResult
    from connector.server.runtime_turn_rpc import dispatch_session_create

    monkeypatch.setenv("AA_FORK_RUNTIME_BROKER", "1")
    monkeypatch.setattr(fork_profile, "fork_enabled", lambda: True)

    def denied(*args, **kwargs):
        raise PermissionError("acl share failed")

    monkeypatch.setattr(fork_profile, "share_runtime_path", denied)
    started = []

    async def create(*args, **kwargs):
        started.append(True)
        return RuntimeOperationResult(ok=True)

    runtime = SimpleNamespace(identity=SimpleNamespace(runtime="codex"), create_and_start_session=create)
    cwd = env / "state" / "conversations" / ("a" * 64) / ("b" * 40) / "0"
    cwd.mkdir(parents=True)
    with pytest.raises(PermissionError):
        asyncio.run(dispatch_session_create(runtime, {"sessionId": "sess_1", "content": "x", "cwd": str(cwd)}))
    assert not started


def test_managed_git_workspace_access_failure_never_blocks_session(env, monkeypatch):
    from connector.core import fork_profile

    monkeypatch.setenv("AA_FORK_RUNTIME_BROKER", "1")
    monkeypatch.setattr(fork_profile, "fork_enabled", lambda: True)
    worktree = env / "wt"
    worktree.mkdir()
    (worktree / ".git").write_text("gitdir: /nonexistent\n")
    wt.prepare_runtime_workspace(str(worktree), "codex", git_enabled=True)


@pytest.mark.parametrize("name", ["*", "[ab].txt", ":(glob)x", ":!secret"])
def test_archive_treats_file_names_literally(env, name):
    project = env / "project"
    project.mkdir()
    (project / name).write_text("x\n")
    (project / "app.py").write_text("a\n")
    (project / ".env").write_text("SECRET=1\n")
    preview = pg.dispatch("preview", {"root": str(project), "purpose": "baseline"})
    assert {item["path"] for item in preview["files"]} == {".gitignore", "app.py", name}
    pg.dispatch("archive", {"root": str(project), "purpose": "baseline", "token": preview["token"]})
    tree = wt.git(project, "ls-tree", "-r", "--name-only", "-z", "HEAD").split(b"\0")
    assert {item.decode() for item in tree if item} == {".gitignore", "app.py", name}


# ⑦ Protected path prefixes: C:\Windows, iCloud-synced Desktop/Documents, /opt, /srv, /root.
@pytest.mark.parametrize("path", ["/opt", "/opt/tool", "/srv/www/site", "/root", "/root/project"])
def test_posix_system_prefixes_are_not_eligible(env, path):
    assert pg.eligible(Path(path)) == (False, "protected_directory")


@pytest.mark.parametrize("path", ["/optional/app", "/srvx/app", "/rooted/app"])
def test_prefix_match_is_per_component(path):
    assert not any(pg.under_prefix(path, prefix, windows=False) for prefix in pg.protected_prefixes(windows=False, platform="linux"))


@pytest.mark.parametrize(
    "path, protected",
    [
        ("C:\\Windows", True),
        ("c:\\windows\\System32\\app", True),
        ("C:/Windows/Temp/x", True),
        ("D:\\WinNT\\x", True),
        ("C:\\WindowsApps\\x", False),
        ("C:\\Users\\me\\code\\app", False),
    ],
)
def test_windows_system_directory_prefixes(path, protected):
    prefixes = pg.protected_prefixes(windows=True, platform="win32", environ={"SystemRoot": "D:\\WinNT"})
    assert any(pg.under_prefix(path, prefix, windows=True) for prefix in prefixes) is protected


def test_macos_icloud_synced_desktop_and_documents_are_protected(tmp_path):
    home = tmp_path / "home"
    cloud = home / "Library" / "Mobile Documents" / "com~apple~CloudDocs"
    assert pg.protected_prefixes(windows=False, platform="darwin", home=home) == list(pg.POSIX_PROTECTED_PREFIXES)
    (cloud / "Desktop").mkdir(parents=True)
    (cloud / "Documents").mkdir()
    prefixes = pg.protected_prefixes(windows=False, platform="darwin", home=home)
    for path, protected in [
        (home / "Desktop", True),
        (home / "Documents" / "project", True),
        (home / "Developer" / "project", False),
        (home / "DocumentsArchive", False),
    ]:
        assert any(pg.under_prefix(str(path), prefix, windows=False) for prefix in prefixes) is protected


def test_protected_prefix_blocks_preview_and_archive(env, monkeypatch):
    project = env / "system" / "app"
    project.mkdir(parents=True)
    (project / "a.txt").write_text("a\n")
    monkeypatch.setattr(pg, "protected_prefixes", lambda: [str(env / "system")])
    state = pg.dispatch("status", {"root": str(project)})
    assert state["eligible"] is False and state["reason"] == "protected_directory" and not state["needsBaseline"]
    with pytest.raises(ValueError):
        pg.dispatch("preview", {"root": str(project), "purpose": "baseline"})
    assert not (project / ".git").exists()
