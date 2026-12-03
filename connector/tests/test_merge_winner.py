import concurrent.futures
import hashlib
from pathlib import Path

import pytest
import test_worktrees
from test_project_git import confirm as confirm_project_baseline
from test_project_git import project as project_fixture

from connector.local import worktrees as wt
from connector.local.merge_winner import cleanup_winner, winner_cleanup_plan


project = project_fixture


@pytest.fixture
def repo(tmp_path):
    return test_worktrees.repo.__wrapped__(tmp_path)


def group(repo, **options):
    params = {"root": str(repo), "groupId": "a" * 40, "count": 3, **options}
    return params, wt.prepare(params)


def merge(params, **values):
    return wt.merge({**params, "slot": 0, "operationId": "merge-test-001", **values})


def commit(repo, text):
    (repo / "file.txt").write_text(text)
    wt.git(repo, "add", ".")
    wt.git(repo, "commit", "-m", text)


def test_prepare_records_branch_and_merge_preserves_winner_and_deletes_losers(repo):
    params, prepared = group(repo)
    target = wt.current_branch(repo)
    assert prepared["baseBranch"] == target
    winner = Path(prepared["paths"][0])
    (winner / "new.txt").write_text("winner")
    result = merge(params)
    assert result["status"] == "merged" and result["targetBranch"] == target
    assert result["commit"] == wt.git(repo, "rev-parse", "HEAD").decode().strip()
    assert result["mergedAt"] and not result["cleanupPending"]
    assert (repo / "new.txt").read_text() == "winner"
    assert winner.is_dir() and not wt.git(winner, "status", "--porcelain")
    for slot in [1, 2]:
        assert not Path(prepared["paths"][slot]).exists()
        with pytest.raises(ValueError):
            wt.git(
                repo,
                "rev-parse",
                "--verify",
                f"refs/heads/aa-fork/{params['groupId']}/{slot}",
            )
        with pytest.raises(ValueError, match="已清理"):
            wt.diff({**params, "slot": slot})


def test_conflict_aborts_original_and_restores_dirty_winner_branch_and_staging(repo):
    params, prepared = group(repo)
    winner = Path(prepared["paths"][0])
    commit(repo, "original change")
    (winner / "file.txt").write_text("staged change")
    wt.git(winner, "add", ".")
    (winner / "file.txt").write_text("unstaged winner change")
    before = wt.git(repo, "rev-parse", "HEAD")
    winner_before = wt.git(winner, "rev-parse", "HEAD")
    index = wt.git(winner, "diff", "--cached")
    work = wt.git(winner, "diff")
    result = merge(params)
    assert result["status"] == "conflict" and result["conflicts"] == ["file.txt"]
    assert "重开胜出会话" in result["message"]
    assert wt.git(repo, "rev-parse", "HEAD") == before
    assert wt.git(winner, "rev-parse", "HEAD") == winner_before
    assert wt.git(winner, "diff", "--cached") == index
    assert wt.git(winner, "diff") == work
    assert not wt.git(repo, "status", "--porcelain")
    assert (repo / "file.txt").read_text() == "original change"
    assert all(Path(p).is_dir() for p in prepared["paths"])
    with pytest.raises(ValueError):
        wt.git(repo, "rev-parse", "--verify", "MERGE_HEAD")


def test_dirty_original_is_rejected_without_stash_or_winner_ref_changes(repo):
    params, prepared = group(repo)
    winner = Path(prepared["paths"][0])
    (winner / "file.txt").write_text("winner dirty")
    (repo / "new.txt").write_text("untracked original")
    before = wt.git(repo, "rev-parse", "HEAD")
    winner_before = wt.git(winner, "rev-parse", "HEAD")
    result = merge(params)
    assert result["status"] == "blocked" and "不干净" in result["message"]
    assert wt.git(repo, "rev-parse", "HEAD") == before
    assert wt.git(winner, "rev-parse", "HEAD") == winner_before
    assert (winner / "file.txt").read_text() == "winner dirty"
    assert (repo / "new.txt").read_text() == "untracked original"
    assert not wt.git(repo, "stash", "list")


def test_concurrent_and_new_operation_retries_do_not_repeat_merge_or_delete(repo):
    params, prepared = group(repo)
    (Path(prepared["paths"][0]) / "file.txt").write_text("winner")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: merge(params), range(4)))
    head = wt.git(repo, "rev-parse", "HEAD")
    assert len({result["commit"] for result in results}) == 1
    assert (
        merge(params, operationId="another-merge-001")["commit"] == results[0]["commit"]
    )
    assert wt.git(repo, "rev-parse", "HEAD") == head
    assert wt.git(repo, "rev-list", "--count", "HEAD").strip() == b"3"


def test_conversation_groups_require_confirmation_and_cannot_merge(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_CONNECTOR_DATA_DIR", str(tmp_path / "state"))
    plain = tmp_path / "plain"
    plain.mkdir()
    with pytest.raises(ValueError, match="请先确认"):
        group(plain)

    params, prepared = group(plain, conversationAcknowledged=True)
    assert prepared["baseBranch"] is None
    with pytest.raises(ValueError, match="普通会话"):
        merge(params)


def test_confirmed_git_group_can_merge_selected_winner(project):
    with pytest.raises(ValueError, match="请先确认"):
        group(project)
    baseline = confirm_project_baseline(project)

    params, prepared = group(project)
    target = wt.current_branch(project)
    assert prepared["base"] == baseline["commit"]
    assert prepared["baseBranch"] == target

    winner = Path(prepared["paths"][1])
    (winner / "confirmed.txt").write_text("selected candidate")
    result = merge(params, slot=1)

    assert result["status"] == "merged"
    assert result["targetBranch"] == target
    assert result["commit"] == wt.git(project, "rev-parse", "HEAD").decode().strip()
    assert (project / "confirmed.txt").read_text() == "selected candidate"
    assert winner.is_dir()
    assert all(not Path(prepared["paths"][slot]).exists() for slot in (0, 2))


@pytest.mark.parametrize("legacy", [True, False])
def test_missing_baseline_branch_never_guesses_target(repo, legacy):
    if not legacy:
        wt.git(repo, "checkout", "--detach")
    params, prepared = group(repo)
    _, directory = wt.managed(params["root"], params["groupId"])
    state = wt.load(directory)
    if legacy:
        state.pop("baseBranch")
        wt.save(directory / "manifest.json", state)
    with pytest.raises(ValueError, match="未记录"):
        merge(params)
    assert all(Path(p).exists() for p in prepared["paths"])


def test_symlink_loser_is_never_deleted(repo, tmp_path):
    params, prepared = group(repo)
    loser = Path(prepared["paths"][1])
    saved = loser.with_name("saved-loser")
    loser.rename(saved)
    outside = repo / "outside"
    outside.mkdir()
    (outside / "keep").write_text("keep")
    loser.symlink_to(outside, target_is_directory=True)
    result = merge(params)
    assert result["status"] == "blocked" and "链接" in result["message"]
    assert (outside / "keep").read_text() == "keep"


def test_cleanup_failure_retains_merge_receipt_and_retry_only_cleans(repo, monkeypatch):
    params, prepared = group(repo)
    (Path(prepared["paths"][0]) / "file.txt").write_text("winner")
    original = wt.git

    def fail(root, *args, **kwargs):
        if args[:2] == ("worktree", "remove"):
            raise ValueError("locked by OS")
        return original(root, *args, **kwargs)

    monkeypatch.setattr(wt, "git", fail)
    result = merge(params)
    assert result["status"] == "merged" and result["cleanupPending"]
    head = original(repo, "rev-parse", "HEAD")
    monkeypatch.setattr(wt, "git", original)
    assert not merge(params)["cleanupPending"]
    assert wt.git(repo, "rev-parse", "HEAD") == head


def test_recovery_after_merge_commit_before_receipt_does_not_merge_again(
    repo, monkeypatch
):
    params, prepared = group(repo)
    (Path(prepared["paths"][0]) / "file.txt").write_text("winner")
    original = wt.save

    def fail(path, value):
        if value.get("merge", {}).get("status") == "merged":
            raise OSError("simulated process failure")
        return original(path, value)

    monkeypatch.setattr(wt, "save", fail)
    with pytest.raises(OSError):
        merge(params)
    head = wt.git(repo, "rev-parse", "HEAD")
    monkeypatch.setattr(wt, "save", original)
    assert merge(params)["status"] == "merged"
    assert wt.git(repo, "rev-parse", "HEAD") == head


def test_winner_is_reclaimed_only_for_its_session_and_new_commits_are_retained(repo):
    params, prepared = group(repo)
    winner = Path(prepared["paths"][0])
    (winner / "file.txt").write_text("winner")
    merge(params)
    sid = (
        "sess_tg_" + hashlib.sha256(f"{params['groupId']}:0".encode()).hexdigest()[:32]
    )
    assert winner_cleanup_plan(str(winner), "other-session") is None
    proof = winner_cleanup_plan(str(winner), sid)
    assert proof
    commit(winner, "continued work")
    branch = wt.current_branch(winner)
    head = wt.git(winner, "rev-parse", "HEAD")
    cleanup_winner(proof)
    cleanup_winner(proof)
    assert not winner.exists()
    assert wt.git(repo, "rev-parse", "refs/heads/" + branch) == head


def test_preexisting_merge_is_not_aborted(repo):
    params, prepared = group(repo)
    head = wt.git(repo, "rev-parse", "HEAD")
    (repo / ".git/MERGE_HEAD").write_bytes(head)
    result = merge(params)
    assert result["status"] == "blocked" and "未完成" in result["message"]
    assert (repo / ".git/MERGE_HEAD").read_bytes() == head
    assert all(Path(path).exists() for path in prepared["paths"])


@pytest.mark.anyio
async def test_existing_history_cleanup_receipt_reclaims_only_deleted_winner(repo):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from connector.core.json_kv import JsonKeyValueStore
    from connector.server.history_cleanup import HistoryCleanup

    params, prepared = group(repo)
    winner = Path(prepared["paths"][0])
    (winner / "file.txt").write_text("winner")
    merge(params)
    sid = (
        "sess_tg_" + hashlib.sha256(f"{params['groupId']}:0".encode()).hexdigest()[:32]
    )
    data = repo.parent / (repo.name + "-state")
    home = repo.parent / (repo.name + "-home")
    home.mkdir()
    native = SimpleNamespace(
        prepare_history_deletion=AsyncMock(), delete_session_history=AsyncMock()
    )
    worker = HistoryCleanup(
        "conn",
        lambda _: native,
        kv=JsonKeyValueStore(data / "kv.json"),
        data_dir=data,
        home=home,
    )
    body = {
        "connectorId": "conn",
        "operationId": "e" * 32,
        "sessions": [
            {
                "sessionId": sid,
                "cwd": str(winner),
                "projectPath": str(repo),
                "externalSessionId": "native",
            }
        ],
        "projectPath": None,
        "protectedPaths": [str(repo)],
    }
    receipt = await worker.prepare(body)
    assert winner.is_dir()
    plan = {"request": body, "receipt": receipt["receipt"]}
    assert (await worker.commit(plan))["complete"]
    await worker.commit(plan)
    assert not winner.exists()
    assert (repo / "file.txt").read_text() == "winner"
    native.delete_session_history.assert_awaited_once()


def test_clean_committed_winner_merges_without_an_extra_snapshot(repo):
    params, prepared = group(repo)
    winner = Path(prepared["paths"][0])
    commit(winner, "committed winner")
    head = wt.git(winner, "rev-parse", "HEAD")
    assert merge(params)["status"] == "merged"
    assert wt.git(winner, "rev-parse", "HEAD") == head
    assert wt.git(repo, "rev-list", "--count", "HEAD").strip() == b"3"


def test_changed_checkout_never_switches_or_merges_a_guessed_target(repo):
    params, _ = group(repo)
    wt.git(repo, "checkout", "-b", "another-branch")
    before = wt.git(repo, "rev-parse", "HEAD")
    result = merge(params)
    assert result["status"] == "blocked" and "手工切回" in result["message"]
    assert wt.current_branch(repo) == "another-branch"
    assert wt.git(repo, "rev-parse", "HEAD") == before


@pytest.mark.anyio
async def test_project_deletion_does_not_reclaim_a_worktree_after_its_git_root_is_gone(
    repo,
):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from connector.core.json_kv import JsonKeyValueStore
    from connector.server.history_cleanup import HistoryCleanup

    params, prepared = group(repo)
    winner = Path(prepared["paths"][0])
    merge(params)
    sid = (
        "sess_tg_" + hashlib.sha256(f"{params['groupId']}:0".encode()).hexdigest()[:32]
    )
    data = repo.parent / (repo.name + "-state")
    home = repo.parent / (repo.name + "-home")
    home.mkdir()
    native = SimpleNamespace(
        prepare_history_deletion=AsyncMock(), delete_session_history=AsyncMock()
    )
    worker = HistoryCleanup(
        "conn",
        lambda _: native,
        kv=JsonKeyValueStore(data / "kv.json"),
        data_dir=data,
        home=home,
    )
    body = {
        "connectorId": "conn",
        "operationId": "e" * 32,
        "sessions": [
            {
                "sessionId": sid,
                "cwd": str(winner),
                "projectPath": str(repo),
                "externalSessionId": "native",
            }
        ],
        "projectPath": str(repo),
        "protectedPaths": [],
    }
    receipt = await worker.prepare(body)
    assert (await worker.commit({"request": body, "receipt": receipt["receipt"]}))[
        "complete"
    ]
    assert not repo.exists()


def test_multi_handoff_keeps_original_target_branch_and_can_merge_snapshot_descendants(
    repo,
):
    params, prepared = group(repo)
    original_branch = prepared["baseBranch"]
    (Path(prepared["paths"][0]) / "file.txt").write_text("first winner")
    second = wt.handoff({**params, "slot": 0, "targetGroupId": "b" * 40})
    (Path(second["paths"][0]) / "second.txt").write_text("second winner")
    third = wt.handoff(
        {**params, "groupId": "b" * 40, "slot": 0, "targetGroupId": "c" * 40}
    )
    assert second["baseBranch"] == third["baseBranch"] == original_branch
    result = merge({**params, "groupId": "c" * 40})
    assert result["status"] == "merged" and result["targetBranch"] == original_branch
    assert (repo / "file.txt").read_text() == "first winner"
    assert (repo / "second.txt").read_text() == "second winner"


def test_merge_never_overwrites_an_ignored_file_in_original(repo):
    (repo / ".gitignore").write_text("*.local\n")
    wt.git(repo, "add", ".gitignore")
    wt.git(repo, "commit", "-m", "ignore local data")
    params, prepared = group(repo)
    winner = Path(prepared["paths"][0])
    (winner / "config.local").write_text("candidate version")
    wt.git(winner, "add", "-f", "config.local")
    wt.git(winner, "commit", "-m", "candidate tracks config")
    (repo / "config.local").write_text("private local data")
    original = wt.git(repo, "rev-parse", "HEAD")
    result = merge(params)
    assert result["status"] == "blocked"
    assert (repo / "config.local").read_text() == "private local data"
    assert wt.git(repo, "rev-parse", "HEAD") == original
    assert all(Path(path).exists() for path in prepared["paths"])


def test_loser_cleanup_can_resume_after_winner_session_was_deleted(repo, monkeypatch):
    params, prepared = group(repo)
    winner = Path(prepared["paths"][0])
    original = wt.git

    def fail(root, *args, **kwargs):
        if args[:2] == ("worktree", "remove"):
            raise ValueError("temporary file lock")
        return original(root, *args, **kwargs)

    monkeypatch.setattr(wt, "git", fail)
    assert merge(params)["cleanupPending"]
    monkeypatch.setattr(wt, "git", original)
    sid = (
        "sess_tg_" + hashlib.sha256(f"{params['groupId']}:0".encode()).hexdigest()[:32]
    )
    cleanup_winner(winner_cleanup_plan(str(winner), sid))
    result = merge(params)
    assert not result["cleanupPending"]
    assert sorted(result["cleanedSlots"]) == [1, 2]
    assert not any(Path(path).exists() for path in prepared["paths"])


@pytest.mark.parametrize(
    "case",
    [
        "rewritten_history",
        "winner_branch",
        "original_git_operation",
        "winner_git_operation",
    ],
)
def test_clear_business_failure_is_persisted_as_blocked_and_retry_can_recover(
    repo, case
):
    params, prepared = group(repo)
    winner = Path(prepared["paths"][0])
    branch = wt.current_branch(winner)
    original = wt.git(repo, "rev-parse", "HEAD")
    marker = None
    if case == "rewritten_history":
        wt.git(repo, "checkout", "--orphan", "rewritten")
        wt.git(repo, "add", ".")
        wt.git(repo, "commit", "-m", "unrelated root")
        wt.git(repo, "branch", "-M", prepared["baseBranch"])
    elif case == "winner_branch":
        wt.git(winner, "checkout", "-b", "unexpected-winner")
    else:
        root = repo if case == "original_git_operation" else winner
        marker = Path(
            wt.git(root, "rev-parse", "--git-path", "MERGE_HEAD").decode().strip()
        )
        if not marker.is_absolute():
            marker = root / marker
        marker.write_bytes(original)
    before = wt.git(repo, "rev-parse", "HEAD")
    for _ in range(2):
        result = merge(params)
        assert result["status"] == "blocked" and result["message"]
        _, directory = wt.managed(params["root"], params["groupId"])
        assert wt.load(directory)["merge"] == result
        assert wt.git(repo, "rev-parse", "HEAD") == before
        assert all(Path(path).exists() for path in prepared["paths"])
    if case == "rewritten_history":
        wt.git(repo, "reset", "--hard", original.decode().strip())
    elif case == "winner_branch":
        wt.git(winner, "checkout", branch)
    else:
        assert marker.read_bytes() == original
        marker.unlink()
    assert merge(params)["status"] == "merged"


@pytest.mark.parametrize("bad_slot", [0, "0", "1", None, True, 1.5, [], {}, -1, 3])
def test_cleanup_rejects_winner_and_noninteger_slots_before_any_deletion(
    repo, monkeypatch, bad_slot
):
    params, prepared = group(repo)
    original_git = wt.git

    def locked(root, *args, **kwargs):
        if args[:2] == ("worktree", "remove"):
            raise ValueError("temporary lock")
        return original_git(root, *args, **kwargs)

    monkeypatch.setattr(wt, "git", locked)
    assert merge(params)["cleanupPending"]
    monkeypatch.setattr(wt, "git", original_git)
    winner = Path(prepared["paths"][0])
    _, directory = wt.managed(params["root"], params["groupId"])
    manifest = wt.load(directory)
    info = winner.stat()
    head = wt.git(winner, "rev-parse", "HEAD").decode().strip()
    # All other proof is genuine, and the injected entry comes after valid losers.
    manifest["mergeAttempt"]["losers"].append(
        {"slot": bad_slot, "head": head, "identity": [info.st_dev, info.st_ino]}
    )
    wt.save(directory / "manifest.json", manifest)

    def no_delete(root, *args, **kwargs):
        assert args[:2] not in [("worktree", "remove"), ("update-ref", "-d")]
        return original_git(root, *args, **kwargs)

    monkeypatch.setattr(wt, "git", no_delete)
    result = merge(params)
    assert result["status"] == "merged" and result["cleanupPending"]
    assert "拒绝清理" in result["message"]
    if type(bad_slot) is int and bad_slot == 0:
        assert "胜出" in result["message"]
    assert all(Path(path).is_dir() for path in prepared["paths"])
    assert wt.git(winner, "rev-parse", "HEAD").decode().strip() == head


def test_snapshot_business_error_returns_blocked_before_moving_winner(
    repo, monkeypatch
):
    params, prepared = group(repo)
    winner = Path(prepared["paths"][0])
    (winner / "file.txt").write_text("unsaved change")
    before = wt.git(winner, "rev-parse", "HEAD")

    def too_large(path):
        raise ValueError("Snapshot exceeds 64 MiB")

    monkeypatch.setattr(wt, "snapshot", too_large)
    result = merge(params)
    assert result["status"] == "blocked" and "64 MiB" in result["message"]
    assert wt.git(winner, "rev-parse", "HEAD") == before
    assert (winner / "file.txt").read_text() == "unsaved change"


def test_check_failure_after_snapshot_rolls_back_then_returns_blocked(
    repo, monkeypatch
):
    from connector.local import merge_winner

    params, prepared = group(repo)
    winner = Path(prepared["paths"][0])
    (winner / "file.txt").write_text("unsaved change")
    before = wt.git(winner, "rev-parse", "HEAD")

    def failed_check(*args):
        raise ValueError("Cannot inspect ignored paths")

    monkeypatch.setattr(merge_winner, "ignored_collisions", failed_check)
    result = merge(params)
    assert result["status"] == "blocked" and "ignored paths" in result["message"]
    assert wt.git(winner, "rev-parse", "HEAD") == before
    assert (winner / "file.txt").read_text() == "unsaved change"
