import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from connector.local import review_loop as review
from connector.local import worktrees as wt


@pytest.fixture
def setup(monkeypatch):
    # Redirect both review-root lookups; keep the real ACL and reader checks.
    review_parent = Path(tempfile.mkdtemp(prefix="aa-review-fixture-", dir="/var/tmp"))
    review_parent.chmod(0o755)
    monkeypatch.setattr(review, "Path", lambda value: review_parent if value == "/var/tmp" else Path(value))
    source = Path(tempfile.mkdtemp(prefix="aa-review-public-", dir=review_parent))
    for args in [
        ("init",),
        ("config", "user.name", "Test"),
        ("config", "user.email", "test@localhost"),
    ]:
        wt.git(source, *args)
    (source / "file.txt").write_text("base\n")
    wt.git(source, "add", ".")
    wt.git(source, "commit", "-m", "base")
    original = wt.git(source, "rev-parse", "HEAD").decode().strip()
    monkeypatch.setitem(
        sys.modules,
        "connector.local.checkpoints",
        SimpleNamespace(review_baseline=lambda params: (source / ".git", original)),
    )
    (source / "file.txt").write_text("changed\n")
    monkeypatch.setattr(review, "account", lambda runtime: "65534")
    params = {
        "loopId": os.urandom(20).hex(),
        "round": 1,
        "reviewRound": 1,
        "sessionId": "source",
        "root": str(source),
        "reviewer": "claude",
    }
    yield source, params
    review.dispatch("cleanup", params)
    shutil.rmtree(source)
    shutil.rmtree(review_parent)


def test_courier_snapshot_safe_directory_acl_and_cleanup_leave_author_untouched(setup):
    source, params = setup
    index = (source / ".git/index").read_bytes()
    head = wt.git(source, "rev-parse", "HEAD")
    prior = subprocess.run(
        ["getfacl", "-cp", str(source), str(source / ".git")],
        capture_output=True,
        check=True,
    ).stdout
    result = review.dispatch("prepare", params)
    root = Path(result["path"])
    assert (root / "file.txt").read_text() == "changed\n" and "changed" in result[
        "diff"
    ]
    assert f"safe.directory={root}" in result["gitCommand"]
    assert review.dispatch("prepare", params) == result
    assert (source / ".git/index").read_bytes() == index and wt.git(
        source, "rev-parse", "HEAD"
    ) == head
    assert (
        subprocess.run(
            ["getfacl", "-cp", str(source), str(source / ".git")],
            capture_output=True,
            check=True,
        ).stdout
        == prior
    )
    for path in [
        root,
        root / "file.txt",
        root.parent / "repo.git/objects",
        root.parent / "repo.git/HEAD",
    ]:
        text = subprocess.run(
            ["getfacl", "-cnp", str(path)], capture_output=True, text=True, check=True
        ).stdout
        assert "user:65534:r-x" in text if path.is_dir() else "user:65534:r--" in text
    review.dispatch(
        "verify",
        {**params, "issues": [{"file": "file.txt", "line": 1, "evidence": "changed"}]},
    )
    with pytest.raises(ValueError, match="evidence"):
        review.dispatch(
            "verify",
            {
                **params,
                "issues": [{"file": "file.txt", "line": 1, "evidence": "invented"}],
            },
        )
    review.dispatch("cleanup", params)
    assert not root.exists()
    acl = subprocess.run(
        ["getfacl", "-cnp", str(review.base())],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "user:65534:" not in acl


@pytest.mark.skipif(
    os.getuid() != 0,
    reason="real UID drop requires root test container; ARM fixed-account gate was separately verified by Claude Code",
)
def test_real_reader_can_read_but_not_write_delete_commit_or_chmod(setup):
    _source, params = setup
    result = review.dispatch("prepare", params)
    root = Path(result["path"])

    def reader():
        os.setgroups([])
        os.setgid(65534)
        os.setuid(65534)

    def run(code):
        return subprocess.run(
            ["/usr/bin/python3", "-c", code, str(root)],
            preexec_fn=reader,
            capture_output=True,
            check=False,
        )

    assert (
        run(
            'import sys,pathlib;print((pathlib.Path(sys.argv[1])/"file.txt").read_text())'
        ).returncode
        == 0
    )
    for code in [
        '(p/"new").write_text("x")',
        '(p/"file.txt").write_text("x")',
        '(p/"file.txt").unlink()',
        "p.chmod(0o777)",
    ]:
        assert (
            run("import sys,pathlib;p=pathlib.Path(sys.argv[1]);" + code).returncode
            != 0
        )
    commit = subprocess.run(
        [
            "git",
            "-c",
            f"safe.directory={root}",
            "-C",
            str(root),
            "-c",
            "user.name=Reader",
            "-c",
            "user.email=r@localhost",
            "commit",
            "--allow-empty",
            "-m",
            "forbidden",
        ],
        preexec_fn=reader,
        capture_output=True,
        check=False,
    )
    assert commit.returncode != 0
    review.dispatch("cleanup", params)
    assert (
        run(
            'import sys,pathlib;print((pathlib.Path(sys.argv[1])/"file.txt").read_text())'
        ).returncode
        != 0
    )


def test_normal_workspace_share_cannot_escalate_review_acl(setup, monkeypatch):
    _, params = setup
    result = review.dispatch("prepare", params)

    def forbidden(*args, **kwargs):
        raise AssertionError("must not grant writable ACL")

    monkeypatch.setattr("connector.core.fork_profile.share_runtime_path", forbidden)
    wt.prepare_runtime_workspace(result["path"], "claude")
    with pytest.raises(ValueError, match="not_ready"):
        wt.prepare_runtime_workspace(result["path"], "codex")


def test_diff_includes_committed_and_uncommitted_changes_against_frozen_tree(setup):
    root, params = setup
    wt.git(root, "add", "file.txt")
    wt.git(root, "commit", "-m", "author committed changes")
    (root / "untracked.txt").write_text("uncommitted addition\n")
    before = wt.git(root, "rev-parse", "HEAD")
    result = review.dispatch("prepare", params)
    assert "-base" in result["diff"] and "+changed" in result["diff"]
    assert (
        "untracked.txt" in result["diff"] and "+uncommitted addition" in result["diff"]
    )
    assert wt.git(root, "rev-parse", "HEAD") == before


def test_opening_source_validation_refuses_runtime_account_before_snapshot(
    setup, monkeypatch
):
    import pwd
    from types import SimpleNamespace

    root, params = setup
    monkeypatch.setattr(
        pwd, "getpwnam", lambda name: SimpleNamespace(pw_dir=str(root.parent))
    )
    before = (root / ".git/index").read_bytes()
    with pytest.raises(ValueError, match="runtime_account"):
        review.dispatch("check_source", params)
    assert (root / ".git/index").read_bytes() == before
    assert not review.directory(params).exists()


def test_paused_snapshot_survives_reader_replacement_and_rejects_stale_repair(setup):
    source, params = setup
    first = review.dispatch("prepare", params)
    frozen = review.dispatch("freeze", params)
    review.dispatch("cleanup", params)
    replacement = review.dispatch("prepare", {**params, "reviewer":"dsh", "resumeSnapshot": frozen["snapshot"]})
    assert replacement["snapshot"] == first["snapshot"]
    (source / "file.txt").write_text("user edit\n")
    with pytest.raises(ValueError, match="原目录"):
        review.dispatch("apply_repair", {**params, "patch": "--- a/file.txt\n+++ b/file.txt\n@@ -1 +1 @@\n-changed\n+fixed\n"})
    assert (source / "file.txt").read_text() == "user edit\n"
    review.dispatch("release_snapshot", params)
