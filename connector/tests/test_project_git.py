from pathlib import Path

import pytest

from connector.local import project_git as pg
from connector.local import worktrees as wt


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_CONNECTOR_DATA_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("AA_PROJECT_AUTO_GIT", "1")
    monkeypatch.setenv("AGENT_CONNECTOR_KV_FILE", str(tmp_path / "state/kv.json"))
    root = tmp_path / "source"
    root.mkdir()
    (root / "app.py").write_text("print('safe')\n")
    return root


def call(root, action, **kwargs):
    return pg.dispatch(action, {"root": str(root), **kwargs})


def confirm(root, purpose="baseline"):
    preview = call(root, "preview", purpose=purpose)
    return call(root, "archive", purpose=purpose, token=preview["token"])


def test_status_is_readonly_and_initialization_has_no_commit(project):
    assert call(project, "status")["kind"] == "folder"
    assert not (project / ".git").exists()
    state = call(project, "initialize")
    assert state["managed"] and state["needsBaseline"]
    assert pg.head(project) is None
    assert "*.pem" in (project / ".gitignore").read_text()


def test_preview_consent_and_exactly_two_archive_points(project):
    for name in (".env", "private.key", "movie.mp4"):
        (project / name).write_text("hidden")
    (project / "large.data").write_bytes(b"a" * (pg.MAX_FILE + 1))
    preview = call(project, "preview", purpose="baseline")
    assert {item["path"] for item in preview["files"]} == {"app.py", ".gitignore"}
    assert preview["excluded"] == ["large.data"]
    assert pg.head(project) is None
    result = call(project, "archive", purpose="baseline", token=preview["token"])
    (project / "app.py").write_text("changed")
    assert pg.head(project) == result["commit"]
    confirm(project, "accepted")
    assert wt.git(project, "rev-list", "--count", "HEAD").strip() == b"2"
    assert call(project, "ensure")["managed"]
    assert confirm(project)["changed"] is False
    assert b"private.key" not in wt.git(project, "ls-tree", "-r", "--name-only", "HEAD")


def test_changed_preview_cannot_commit(project):
    preview = call(project, "preview", purpose="baseline")
    (project / "app.py").write_text("new version")
    with pytest.raises(ValueError, match="变化"):
        call(project, "archive", purpose="baseline", token=preview["token"])
    assert pg.head(project) is None
    with pytest.raises(ValueError, match="确认"):
        call(project, "archive", purpose="accepted", token=preview["token"])
    confirm(project)


def test_existing_repository_readonly_and_no_nested_init(project):
    wt.git(project, "init")
    (project / ".gitignore").write_text("custom\n")
    files = {
        p.relative_to(project): p.read_bytes()
        for p in project.rglob("*")
        if p.is_file()
    }
    for action in ("status", "ensure", "initialize"):
        result = call(project, action)
        assert result["kind"] == "repository" and not result["managed"]
    with pytest.raises(ValueError, match="已有仓库"):
        call(project, "preview", purpose="baseline")
    assert files == {
        p.relative_to(project): p.read_bytes()
        for p in project.rglob("*")
        if p.is_file()
    }
    child = project / "child"
    child.mkdir()
    assert call(child, "initialize")["root"] == str(project)
    assert not (child / ".git").exists()


@pytest.mark.parametrize(
    "name", ["OneDrive", "Dropbox", "Photos", "AppData", ".config", "Google Drive"]
)
def test_protected_directories_never_initialize(project, name):
    child = project / name / "workspace"
    child.mkdir(parents=True)
    assert call(child, "ensure")["kind"] == "folder"
    with pytest.raises(ValueError, match="受保护"):
        call(child, "initialize")
    assert not (child / ".git").exists()


def test_global_switch_and_baseline_gate(project):
    assert not call(project, "settings", enabled=False)["enabled"]
    assert call(project, "ensure")["kind"] == "folder"
    assert not (project / ".git").exists()
    call(project, "settings", enabled=True)
    with pytest.raises(ValueError, match="基线"):
        call(project, "ensure")
    assert (project / ".git").is_dir() and pg.head(project) is None
    with pytest.raises(ValueError, match="boolean"):
        call(project, "settings", enabled="false")
    confirm(project)
    result = wt.prepare({"root": str(project), "groupId": "a" * 40, "count": 2})
    assert len(result["paths"]) == 2 and result["base"] != "conversation"
    (project / "app.py").write_text("not archived")
    with pytest.raises(ValueError, match="基线"):
        call(project, "ensure")


def test_plain_multi_agent_requires_fallback_confirmation(project):
    call(project, "settings", enabled=False)
    params = {"root": str(project), "groupId": "a" * 40, "count": 2}
    with pytest.raises(ValueError, match="无文件隔离"):
        wt.prepare(params)
    assert (
        wt.prepare({**params, "conversationAcknowledged": True})["base"]
        == "conversation"
    )


def test_symlinks_and_replaced_git_metadata_not_adopted(project, tmp_path):
    link = tmp_path / "link"
    link.symlink_to(project, target_is_directory=True)
    with pytest.raises(ValueError, match="path"):
        call(link, "initialize")
    (project / "secret-link").symlink_to(tmp_path / "outside")
    preview = call(project, "preview", purpose="baseline")
    assert "secret-link" not in {item["path"] for item in preview["files"]}
    confirm(project)
    call(project, "ensure", sessionId="replaced-repository")
    (project / ".git").rename(project / ".git-old")
    wt.git(project, "init")
    assert not call(project, "status")["managed"]
    with pytest.raises(ValueError):
        call(project, "archive", purpose="baseline", token=preview["token"])
    with pytest.raises(ValueError, match="identity conflict"):
        call(project, "ensure", sessionId="replaced-repository")


def test_wrong_token_and_purpose_cannot_commit(project):
    call(project, "initialize")
    with pytest.raises(ValueError):
        call(project, "archive", purpose="baseline", token="a" * 64)
    with pytest.raises(ValueError, match="purpose"):
        call(project, "preview", purpose="turn")
    assert pg.head(project) is None


def test_media_folder_detected_by_contents_and_case_insensitive_secrets(project):
    (project / "video.MP4").write_bytes(b"a" * (pg.MAX_FILE + 1))
    (project / "app.py").unlink()
    assert call(project, "ensure")["kind"] == "folder"
    assert not (project / ".git").exists()
    (project / "video.MP4").unlink()
    (project / "app.py").write_text("safe")
    call(project, "initialize")
    (project / "SECRET.PEM").write_text("hidden")
    (project / "large.txt").write_text("original")
    confirm(project)
    # Even a previously tracked file becoming too large is removed from the archive.
    (project / "large.txt").write_bytes(b"a" * (pg.MAX_FILE + 1))
    confirm(project, "accepted")
    names = wt.git(project, "ls-tree", "-r", "--name-only", "HEAD")
    assert b"SECRET.PEM" not in names and b"large.txt" not in names


def test_preview_does_not_persist_file_blobs_before_consent(project):
    preview = call(project, "preview", purpose="baseline")
    assert preview["files"]
    assert not [p for p in (project / ".git/objects").glob("*/*") if p.is_file()]
    confirm(project)
    assert [p for p in (project / ".git/objects").glob("*/*") if p.is_file()]


@pytest.mark.skipif(pg.os.name == "nt", reason="Unix broker ACLs")
def test_broker_shares_only_new_git_metadata_and_selected_managed_worktree(
    project, monkeypatch
):
    from connector.core import fork_profile

    calls = []
    monkeypatch.setenv("AA_CONNECTOR_PROFILE", "fork")
    monkeypatch.setenv("AA_FORK_RUNTIME_BROKER", "1")
    monkeypatch.setattr(
        fork_profile,
        "share_runtime_path",
        lambda path, permission, **kwargs: calls.append((path, permission, kwargs)),
    )
    confirm(project)
    assert calls and all(path.is_relative_to(project / ".git") for path, _, _ in calls)
    assert {kwargs["runtime"] for _, _, kwargs in calls} == {"codex", "claude", "dsh"}
    prepared = wt.prepare({"root": str(project), "groupId": "a" * 40, "count": 2})
    selected = Path(prepared["paths"][0])
    calls.clear()
    wt.prepare_runtime_workspace(str(selected), "claude")
    assert any(
        path == selected / "app.py" and permission == "rw-"
        for path, permission, _ in calls
    )
    assert all(kwargs["runtime"] == "claude" for _, _, kwargs in calls)
    assert not any(
        path.is_relative_to(Path(prepared["paths"][1])) for path, _, _ in calls
    )


def test_one_baseline_per_new_session_retries_and_no_per_turn_commits(project):
    first = confirm(project)
    result = call(project, "ensure", sessionId="session-1")
    assert result["baselineCommit"] == first["commit"]
    assert wt.git(project, "rev-list", "--count", "HEAD").strip() == b"1"
    (project / "app.py").write_text("first session changes")
    # A retried create binds to its original baseline even if the runtime has begun writing.
    assert (
        call(project, "ensure", sessionId="session-1")["baselineCommit"]
        == first["commit"]
    )
    assert pg.head(project) == first["commit"]
    confirm(project, "accepted")
    baseline = call(project, "ensure", sessionId="session-2")["baselineCommit"]
    assert baseline != first["commit"]
    assert wt.git(project, "rev-list", "--count", "HEAD").strip() == b"3"
    assert call(project, "ensure", sessionId="session-2")["baselineCommit"] == baseline
    assert wt.git(project, "rev-list", "--count", "HEAD").strip() == b"3"


def test_acceptance_cannot_replace_the_initial_baseline(project):
    call(project, "initialize")
    with pytest.raises(ValueError, match="基线"):
        call(project, "preview", purpose="accepted")
    assert pg.head(project) is None


def test_successful_archive_retry_is_idempotent_even_after_later_edits(project):
    preview = call(project, "preview", purpose="baseline")
    result = call(project, "archive", purpose="baseline", token=preview["token"])
    (project / "app.py").write_text("later edits")
    assert (
        call(project, "archive", purpose="baseline", token=preview["token"]) == result
    )
    assert wt.git(project, "rev-list", "--count", "HEAD").strip() == b"1"


def test_session_baseline_recovers_after_receipt_write_failure(project, monkeypatch):
    confirm(project)
    call(project, "ensure", sessionId="first")
    confirm(project, "accepted")
    original = pg.JsonKeyValueStore.set
    failed = False

    def fail_once(store, key, value):
        nonlocal failed
        if key == "project-git-session/second" and not failed:
            failed = True
            raise OSError("simulated receipt write failure")
        return original(store, key, value)

    monkeypatch.setattr(pg.JsonKeyValueStore, "set", fail_once)
    with pytest.raises(OSError, match="simulated"):
        call(project, "ensure", sessionId="second")
    baseline = pg.head(project)
    assert call(project, "ensure", sessionId="second")["baselineCommit"] == baseline
    assert wt.git(project, "rev-list", "--count", "HEAD").strip() == b"3"


def test_large_ignore_is_rejected_before_reading_or_initializing(project, monkeypatch):
    ignore = project / ".gitignore"
    ignore.write_bytes(b"x" * (1024 * 1024 + 1))
    original = Path.read_bytes

    def guarded(path):
        assert path != ignore
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", guarded)
    with pytest.raises(ValueError, match="1 MiB"):
        call(project, "initialize")
    assert not (project / ".git").exists()


def test_unicode_and_path_list_separator_in_project_name(project):
    root = project / ("中文;项目" if pg.os.name == "nt" else "中文:项目")
    root.mkdir()
    (root / "源码.txt").write_text("safe source", encoding="utf-8")
    confirm(root)
    (root / "源码.txt").write_text("accepted source", encoding="utf-8")
    confirm(root, "accepted")
    assert wt.git(root, "show", "HEAD:源码.txt").decode() == "accepted source"


@pytest.mark.parametrize("marker", [".stfolder", ".dropbox"])
def test_sync_marker_in_renamed_parent_prevents_nested_initialization(project, marker):
    (project / marker).mkdir()
    root = project / "workspace"
    root.mkdir()
    assert call(root, "ensure")["kind"] == "folder"
    assert not call(root, "status")["eligible"]
    assert not (root / ".git").exists()


def test_inherited_git_context_cannot_reinitialize_an_existing_repository(
    project, monkeypatch
):
    outside = project.parent / "existing"
    outside.mkdir()
    wt.git(outside, "init")
    before = {
        p.relative_to(outside): p.read_bytes()
        for p in outside.rglob("*")
        if p.is_file()
    }
    for name, value in {
        "GIT_DIR": str(outside / ".git"),
        "GIT_WORK_TREE": str(outside),
        "GIT_COMMON_DIR": str(outside / ".git"),
        "GIT_INDEX_FILE": str(outside / "index-trap"),
        "GIT_OBJECT_DIRECTORY": str(outside / ".git/objects"),
    }.items():
        monkeypatch.setenv(name, value)
    assert call(project, "initialize")["managed"]
    confirm(project)
    assert before == {
        p.relative_to(outside): p.read_bytes()
        for p in outside.rglob("*")
        if p.is_file()
    }
