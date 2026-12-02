import hashlib
import json
from pathlib import Path

import pytest
from test_worktrees import repo as repo_fixture

from connector.local.inline_comments import anchors, inspect, run

repo = repo_fixture


def test_untracked_changed_deleted_anchors_leave_index_and_head_intact(repo):
    head = run(repo, "rev-parse", "HEAD")
    before = (repo / ".git/index").read_bytes()
    (repo / "file.txt").write_text("modified\n")
    (repo / "new.txt").write_text("new\n")
    view = inspect({"root": str(repo)})
    assert view["available"]
    lines = [line for file in view["files"] for line in file["lines"]]
    assert {
        (line["path"], line["side"], line["line"], line["originalLine"])
        for line in lines
    } == {
        ("file.txt", "old", 1, "baseline"),
        ("file.txt", "new", 1, "modified"),
        ("new.txt", "new", 1, "new"),
    }
    assert (
        head == run(repo, "rev-parse", "HEAD")
        and before == (repo / ".git/index").read_bytes()
    )
    assert all(
        line["fingerprint"] == hashlib.sha256(line["originalLine"].encode()).hexdigest()
        for line in lines
    )


def test_changed_or_moved_line_never_matches_previous_anchor(repo):
    (repo / "file.txt").write_text("first\nsecond\n")
    original = inspect({"root": str(repo)})["files"][0]["lines"][-1]
    (repo / "file.txt").write_text("second\nfirst\n")
    current = inspect({"root": str(repo), "base": original["base"]})
    assert original not in current["files"][0]["lines"]


def test_empty_diff_and_ordinary_folder_have_no_commentable_lines(repo, tmp_path):
    assert not inspect({"root": str(repo)})["available"]
    folder = tmp_path.parent / "ordinary-inline-test"
    folder.mkdir()
    assert inspect({"root": str(folder)})["files"] == []


def test_candidate_uses_prepare_base_even_after_commits(repo):
    from connector.local.worktrees import prepare

    result = prepare({"root": str(repo), "groupId": "b" * 40, "count": 1})
    candidate = Path(result["paths"][0])
    (candidate / "file.txt").write_text("committed change\n")
    run(candidate, "add", ".")
    run(candidate, "commit", "-m", "candidate")
    view = inspect({"root": str(candidate), "base": result["base"]})
    assert view["available"] and view["base"] == result["base"]
    assert (repo / "file.txt").read_text() == "baseline\n"


def test_git_environment_cannot_redirect_diff(repo, monkeypatch):
    monkeypatch.setenv("GIT_INDEX_FILE", "/not-existing-index")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "invalid")
    monkeypatch.setenv("GIT_DIR", "/not-existing-repository")
    assert not inspect({"root": str(repo)})["available"]


def test_symlink_file_rejected(repo, tmp_path):
    (repo / "link").symlink_to(tmp_path / "outside")
    with pytest.raises(ValueError, match="Symbolic"):
        inspect({"root": str(repo)})


def test_shared_contract_fixture():
    fixture = json.loads(
        (
            Path(__file__).parents[2] / "contracts/inline-comments/1.0/fixture.json"
        ).read_text()
    )
    assert (
        anchors(fixture["path"], fixture["patch"], fixture["base"]) == fixture["lines"]
    )
