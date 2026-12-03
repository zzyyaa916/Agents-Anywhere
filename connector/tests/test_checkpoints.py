from pathlib import Path

import pytest

from connector.local import checkpoints as cp
from connector.local import worktrees as wt


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_CONNECTOR_DATA_DIR", str(tmp_path / "state"))
    root = tmp_path / "project"
    root.mkdir()
    (root / "one.txt").write_bytes(b"original\x00\xff")
    (root / "nested").mkdir()
    (root / "nested/gone.txt").write_bytes(b"restorable")
    return root


def call(root, action, **values):
    return cp.dispatch(
        action, {"root": str(root), "sessionId": "sess_original", **values}
    )


def create(root, operation="checkpoint-op-001"):
    return call(
        root,
        "create",
        operationId=operation,
        name="baseline",
        position={"itemId": "message", "orderSeq": 0, "updatedSeq": 1},
        context="[user] original",
    )


def files(root):
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in root.rglob("*")
        if p.is_file() and ".git" not in p.relative_to(root).parts
    }


@pytest.mark.parametrize("git", [False, True])
def test_restore_is_byte_exact_including_untracked_additions_and_deletions(setup, git):
    root = setup
    if git:
        wt.git(root, "init")
        wt.git(root, "config", "user.name", "Test")
        wt.git(root, "config", "user.email", "test@localhost")
        wt.git(root, "add", ".")
        wt.git(root, "commit", "-m", "initial")
        (root / "untracked.txt").write_bytes(b"untracked")
    before = files(root)
    index = (root / ".git/index").read_bytes() if git else None
    head = wt.git(root, "rev-parse", "HEAD") if git else None
    checkpoint = create(root)
    (root / "one.txt").write_bytes(b"changed")
    (root / "nested/gone.txt").unlink()
    (root / "added.txt").write_bytes(b"new")
    result = call(
        root, "restore", checkpointId=checkpoint["id"], operationId="restore-op-001"
    )
    assert result["status"] == "restored"
    assert files(root) == before
    if git:
        assert (root / ".git/index").read_bytes() == index
        assert wt.git(root, "rev-parse", "HEAD") == head
    else:
        assert not (root / ".git").exists()


def test_fork_has_independent_files_and_survives_source_checkpoint_deletion(setup):
    point = create(setup)
    (setup / "one.txt").write_text("after checkpoint")
    fork = call(
        setup,
        "fork",
        checkpointId=point["id"],
        targetSessionId="sess_fork",
        groupId="a" * 40,
        targetRuntime="codex",
    )
    target = Path(fork["paths"][0])
    assert (target / "one.txt").read_bytes() == b"original\x00\xff"
    (target / "one.txt").write_text("fork change")
    assert (setup / "one.txt").read_text() == "after checkpoint"
    call(setup, "delete", checkpointId=point["id"])
    assert (target / "one.txt").read_text() == "fork change"
    assert wt.git(target, "rev-parse", "HEAD")


def test_delete_and_rename_one_point_preserve_others(setup):
    one = create(setup)
    (setup / "one.txt").write_text("two")
    two = create(setup, "checkpoint-op-002")
    assert (
        call(setup, "rename", checkpointId=two["id"], name="second")["name"] == "second"
    )
    call(setup, "delete", checkpointId=one["id"])
    assert [p["id"] for p in call(setup, "list")["checkpoints"]] == [two["id"]]
    call(setup, "restore", checkpointId=two["id"], operationId="restore-two-001")
    assert (setup / "one.txt").read_text() == "two"


def test_candidate_worktree_restore_does_not_touch_main_or_other_candidate(setup):
    root = setup
    wt.git(root, "init")
    wt.git(root, "config", "user.name", "Test")
    wt.git(root, "config", "user.email", "test@localhost")
    wt.git(root, "add", ".")
    wt.git(root, "commit", "-m", "initial")
    prepared = wt.prepare({"root": str(root), "groupId": "b" * 40, "count": 2})
    candidate = Path(prepared["paths"][0])
    other = Path(prepared["paths"][1])
    point = create(candidate)
    (candidate / "one.txt").write_text("candidate change")
    call(
        candidate,
        "restore",
        checkpointId=point["id"],
        operationId="restore-candidate-001",
    )
    assert files(candidate) == files(root) == files(other)


def test_restore_retry_does_not_repeat_file_changes(setup):
    point = create(setup)
    call(setup, "restore", checkpointId=point["id"], operationId="restore-once-001")
    (setup / "one.txt").write_text("later work")
    call(setup, "restore", checkpointId=point["id"], operationId="restore-once-001")
    assert (setup / "one.txt").read_text() == "later work"


def test_archive_limits_refuse_without_losing_existing_point(setup, monkeypatch):
    import os

    point = create(setup)
    archive = cp.directory("sess_original")
    (setup / "random.bin").write_bytes(os.urandom(8192))
    with monkeypatch.context() as patch:
        patch.setattr(cp, "MAX_ARCHIVE", cp.used(archive) + 32)
        with pytest.raises(ValueError, match="256 MiB"):
            create(setup, "quota-point-001")
    assert [p["id"] for p in call(setup, "list")["checkpoints"]] == [point["id"]]
    call(
        setup,
        "restore",
        checkpointId=point["id"],
        operationId="restore-after-quota-001",
    )
    assert not (setup / "random.bin").exists()


def test_snapshot_skips_links_and_nested_repositories_without_touching_them(setup):
    nested = setup / "embedded"
    nested.mkdir()
    wt.git(nested, "init")
    (nested / "child").write_bytes(b"untouched")
    link = setup / "link"
    link.symlink_to(setup / "one.txt")
    point = create(setup)
    assert point["skippedPaths"] == [
        {"path": "embedded", "reason": "nestedGit"},
        {"path": "link", "reason": "symlink"},
    ]
    (setup / "one.txt").write_bytes(b"changed")
    call(setup, "restore", checkpointId=point["id"], operationId="skip-restore-001")
    assert (setup / "one.txt").read_bytes() != b"changed"
    assert link.is_symlink()
    assert (nested / "child").read_bytes() == b"untouched"
    assert not (setup / ".git").exists()


def test_restore_skips_link_that_replaced_a_saved_regular_file(setup):
    point = create(setup)
    saved = setup / "one.txt"
    saved.unlink()
    saved.symlink_to(setup / "nested" / "gone.txt")
    call(setup, "restore", checkpointId=point["id"], operationId="skip-restore-002")
    assert saved.is_symlink()


def test_fork_survives_source_archive_deletion_and_normal_handoff_is_independent(setup):
    import hashlib
    import shutil

    point = create(setup)
    fork = call(
        setup,
        "fork",
        checkpointId=point["id"],
        targetSessionId="sess_fork",
        groupId="c" * 40,
        targetRuntime="codex",
    )
    target = Path(fork["paths"][0])
    next_group = "d" * 40
    handed = wt.handoff(
        {
            "root": str(target),
            "groupId": "c" * 40,
            "slot": 0,
            "targetGroupId": next_group,
        }
    )
    next_path = Path(handed["paths"][0])
    shutil.rmtree(cp.directory("sess_original"))
    assert wt.git(target, "rev-parse", "HEAD")
    shutil.rmtree(cp.directory("sess_fork"))
    assert wt.git(next_path, "rev-parse", "HEAD")
    assert (next_path / "one.txt").read_bytes() == b"original\x00\xff"
    expected = "sess_tg_" + hashlib.sha256(f"{next_group}:0".encode()).hexdigest()[:32]
    assert next_path.is_relative_to(cp.directory(expected))


@pytest.mark.anyio
async def test_runtime_rejects_running_checkpoint_before_filesystem_call(
    setup, monkeypatch
):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from connector.server import checkpoint_rpc

    runtime = SimpleNamespace(
        get_session_state=AsyncMock(return_value=SimpleNamespace(status="running"))
    )

    def forbidden(*args):
        raise AssertionError("must not archive while running")

    monkeypatch.setattr(cp, "dispatch", forbidden)
    with pytest.raises(ValueError, match="本轮结束"):
        await checkpoint_rpc.dispatch(
            runtime,
            "checkpoint.create",
            {"sessionId": "sess_original", "root": str(setup)},
        )


@pytest.mark.anyio
async def test_cancelled_restore_keeps_session_lock_until_files_thread_finishes(
    setup, monkeypatch
):
    import asyncio
    import threading
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from connector.server import checkpoint_rpc

    entered, finish = threading.Event(), threading.Event()

    def blocking(*args):
        entered.set()
        assert finish.wait(5)
        return {}

    monkeypatch.setattr(cp, "dispatch", blocking)
    runtime = SimpleNamespace(
        get_session_state=AsyncMock(return_value=SimpleNamespace(status="idle"))
    )

    async def restore():
        async with checkpoint_rpc.session_operation("sess_original"):
            return await checkpoint_rpc.dispatch(
                runtime, "checkpoint.restore", {"sessionId": "sess_original"}
            )

    async def next_turn():
        async with checkpoint_rpc.session_operation("sess_original"):
            return True

    task = asyncio.create_task(restore())
    await asyncio.to_thread(entered.wait, 2)
    task.cancel()
    waiting = asyncio.create_task(next_turn())
    await asyncio.sleep(0)
    assert not waiting.done()
    finish.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert await waiting


def test_restore_preserves_ignored_files_and_refuses_ignored_collision(setup):
    (setup / ".gitignore").write_text("secret\ncache/\n")
    (setup / "secret").write_bytes(b"private")
    (setup / "cache").mkdir()
    (setup / "cache/keep").write_bytes(b"private cache")
    point = create(setup)
    (setup / "one.txt").write_text("changed")
    call(setup, "restore", checkpointId=point["id"], operationId="ignored-restore-001")
    assert (setup / "secret").read_bytes() == b"private"
    assert (setup / "cache/keep").read_bytes() == b"private cache"
    (setup / ".gitignore").write_text("one.txt\n")
    (setup / "one.txt").write_text("now ignored")
    with pytest.raises(ValueError, match="忽略文件冲突"):
        call(
            setup,
            "restore",
            checkpointId=point["id"],
            operationId="ignored-restore-002",
        )
    assert (setup / "one.txt").read_text() == "now ignored"


def test_tracked_ignored_files_are_captured_without_touching_staging(setup):
    wt.git(setup, "init")
    (setup / ".gitignore").write_text("one.txt\n")
    wt.git(setup, "add", "-f", "one.txt")
    original_index = (setup / ".git/index").read_bytes()
    point = create(setup)
    (setup / "one.txt").write_text("changed")
    call(setup, "restore", checkpointId=point["id"], operationId="tracked-restore-001")
    assert (setup / "one.txt").read_bytes() == b"original\x00\xff"
    assert (setup / ".git/index").read_bytes() == original_index


def test_file_directory_transitions_restore_exactly(setup):
    import shutil

    (setup / "file_to_dir").write_text("file")
    (setup / "dir_to_file").mkdir()
    (setup / "dir_to_file/child").write_text("child")
    before = files(setup)
    point = create(setup)
    (setup / "file_to_dir").unlink()
    (setup / "file_to_dir").mkdir()
    (setup / "file_to_dir/child").write_text("new child")
    shutil.rmtree(setup / "dir_to_file")
    (setup / "dir_to_file").write_text("changed type")
    call(setup, "restore", checkpointId=point["id"], operationId="types-restore-001")
    assert files(setup) == before


@pytest.mark.anyio
async def test_session_cleanup_removes_only_its_archive(setup):
    call(setup, "begin_review", loopId="cleanup-loop")
    from connector.core.json_kv import JsonKeyValueStore
    from connector.server.history_cleanup import HistoryCleanup

    point = create(setup)
    fork = call(
        setup,
        "fork",
        checkpointId=point["id"],
        targetSessionId="sess_keep",
        groupId="e" * 40,
    )
    data = cp.directory("sess_original").parent.parent
    cleanup = HistoryCleanup(
        "conn",
        lambda _: None,
        kv=JsonKeyValueStore(data / "kv.json"),
        data_dir=data,
        home=setup.parent / "home",
    )
    request = {
        "operationId": "f" * 32,
        "connectorId": "conn",
        "sessions": [{"sessionId": "sess_original"}],
    }
    receipt = await cleanup.prepare(request)
    await cleanup.commit({"request": request, "receipt": receipt["receipt"]})
    assert not (data / "checkpoints/sess_original").exists()
    assert wt.git(Path(fork["paths"][0]), "rev-parse", "HEAD")
    assert (setup / "one.txt").read_bytes() == b"original\x00\xff"


@pytest.mark.parametrize("eol", ["lf", "crlf"])
def test_snapshot_preserves_raw_bytes_despite_git_text_attributes(setup, eol):
    (setup / ".gitattributes").write_text(f"*.txt text eol={eol}\n")
    (setup / "one.txt").write_bytes(
        b"CRLF\r\nsecond\r\n" if eol == "lf" else b"LF\nsecond\n"
    )
    expected = files(setup)
    point = create(setup)
    (setup / "one.txt").write_bytes(b"changed\n")
    call(
        setup, "restore", checkpointId=point["id"], operationId="raw-bytes-restore-001"
    )
    assert files(setup) == expected


def test_failed_checkout_rolls_back_current_bytes_and_refuses_blind_retry(
    setup, monkeypatch
):
    point = create(setup)
    (setup / "one.txt").write_bytes(b"before restore")
    (setup / "added").write_bytes(b"new work")
    before = files(setup)
    original = cp.command
    failed = False

    def interrupted(path, *args, **kwargs):
        nonlocal failed
        if args[:3] == ("read-tree", "--reset", "-u") and not failed:
            failed = True
            (setup / "one.txt").write_bytes(b"partial checkout")
            raise ValueError("checkout interrupted")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(cp, "command", interrupted)
    with pytest.raises(ValueError, match="checkout interrupted"):
        call(
            setup, "restore", checkpointId=point["id"], operationId="failed-restore-001"
        )
    assert files(setup) == before
    with pytest.raises(ValueError, match="中断"):
        call(
            setup, "restore", checkpointId=point["id"], operationId="failed-restore-001"
        )


def test_review_round_namespace_and_retry_do_not_duplicate_manual_point(setup):
    manual = create(setup, "shared-operation-001")
    review = call(
        setup,
        "create",
        operationId="shared-operation-001",
        source="review",
        reviewRound=2,
        loopId="test-loop",
    )
    assert manual["source"] == "manual" and manual["reviewRound"] is None
    assert (
        review["source"] == "review"
        and review["reviewRound"] == 2
        and review["id"] != manual["id"]
    )
    (setup / "one.txt").write_text("later")
    assert (
        call(
            setup,
            "create",
            operationId="shared-operation-001",
            source="review",
            reviewRound=2,
            loopId="test-loop",
        )
        == review
    )
    assert len(call(setup, "list")["checkpoints"]) == 2
    with pytest.raises(ValueError, match="已有检查点"):
        call(
            setup,
            "create",
            operationId="different-operation-001",
            source="review",
            reviewRound=2,
            loopId="test-loop",
        )


def test_legacy_untrusted_round_is_manual_and_invalid_internal_source_is_rejected(
    setup,
):
    point = create(setup)
    archive = cp.directory("sess_original")
    state = wt.load(archive)
    state["points"][point["id"]].pop("source")
    state["points"][point["id"]]["reviewRound"] = 2
    wt.save(archive / "manifest.json", state)
    listed = call(setup, "list")["checkpoints"][0]
    assert listed["source"] == "manual" and listed["reviewRound"] is None
    for source, round in [
        ("forged", 1),
        ("review", 0),
        ("review", True),
        ("review", "2"),
    ]:
        with pytest.raises(ValueError, match="invalid_checkpoint_source_or_round"):
            call(
                setup,
                "create",
                operationId="invalid-source-001",
                source=source,
                reviewRound=round,
                loopId="test-loop",
            )


def test_loop_scope_isolates_same_round_and_operation_and_accepts_round_eleven(setup):
    a = call(
        setup,
        "create",
        source="review",
        loopId="loop-a",
        reviewRound=1,
        operationId="same-operation-001",
    )
    b = call(
        setup,
        "create",
        source="review",
        loopId="loop-b",
        reviewRound=1,
        operationId="same-operation-001",
    )
    assert a["id"] != b["id"] and a["loopId"] == "loop-a" and b["loopId"] == "loop-b"
    c = call(
        setup,
        "create",
        source="review",
        loopId="loop-a",
        reviewRound=11,
        operationId="round-eleven-001",
    )
    assert c["reviewRound"] == 11


def test_review_preflight_checks_capacity_and_keeps_points_unchanged(
    setup, monkeypatch
):
    call(setup, "begin_review", loopId="loop-a")
    params = {"loopId":"loop-a", "reviewRound":1, "operationId":"review-preflight-001"}
    assert call(setup, "preflight", **params)["ready"]
    assert call(setup, "list")["checkpoints"] == []
    monkeypatch.setattr(cp, "MAX_POINTS", 0)
    with pytest.raises(ValueError, match="50"):
        call(setup, "preflight", **params)
    monkeypatch.setattr(cp, "MAX_POINTS", 50)
    monkeypatch.setattr(cp, "MAX_ARCHIVE", 1)
    with pytest.raises(ValueError, match="256"):
        call(setup, "preflight", **params)
    assert call(setup, "list")["checkpoints"] == []


def test_review_baseline_is_opening_tree_then_previous_round_tree(setup):
    call(setup, "begin_review", loopId="loop-a")
    params = {
        "sessionId": "sess_original",
        "root": str(setup),
        "loopId": "loop-a",
        "reviewRound": 1,
    }
    repo, original = cp.review_baseline(params)
    (setup / "one.txt").write_bytes(b"round-one")
    p = call(
        setup,
        "create",
        source="review",
        loopId="loop-a",
        reviewRound=1,
        operationId="round-one-001",
    )
    _, previous = cp.review_baseline({**params, "reviewRound": 2})
    assert original != previous
    assert cp.command(repo.parent, "show", original + ":one.txt") == b"original\x00\xff"
    assert cp.command(repo.parent, "show", previous + ":one.txt") == b"round-one"
    call(setup, "delete", checkpointId=p["id"])
    with pytest.raises(ValueError, match="基线"):
        call(
            setup,
            "preflight",
            loopId="loop-a",
            reviewRound=2,
            operationId="round-two-001",
        )


@pytest.mark.anyio
async def test_new_internal_entries_route_through_runtime_dispatch_and_idle_guard(
    setup,
):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from connector.server.runtime_rpc import RuntimeRpcHandler

    handler = object.__new__(RuntimeRpcHandler)
    runtime = SimpleNamespace(
        get_session_state=AsyncMock(return_value=SimpleNamespace(status="running"))
    )
    handler._resolve_agent_runtime = lambda params: runtime
    params = {
        "sessionId": "sess_original",
        "root": str(setup),
        "loopId": "routed-loop",
        "reviewRound": 1,
        "operationId": "routed-review-001",
    }
    assert handler.supports("checkpoint.begin_review") and handler.supports(
        "checkpoint.preflight"
    )
    assert (await handler.dispatch("checkpoint.begin_review", params))["ready"]
    runtime.get_session_state.assert_not_awaited()
    with pytest.raises(ValueError, match="空闲"):
        await handler.dispatch("checkpoint.preflight", params)
    runtime.get_session_state.return_value = SimpleNamespace(status="idle")
    assert (await handler.dispatch("checkpoint.preflight", params))["ready"]
