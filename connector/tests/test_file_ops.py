from __future__ import annotations

import asyncio
import os

import pytest

from connector.local.common import MAX_DIR_ENTRIES
from connector.local.file_ops import FileOps


def read_dir(root, path: str):
    root = str(root.resolve())
    policy = {"version": 1, "grants": [root], "workdir": root}
    return asyncio.run(FileOps().read_dir({"fileAccess": policy, "path": path}))


def test_read_dir_reports_canonical_target_before_directory_fallback(tmp_path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    main_file = source / "main.ts"
    main_file.write_text("export {}\n")

    directory_result = read_dir(tmp_path, "src")
    assert directory_result["targetPath"] == str(source.resolve())
    assert directory_result["targetType"] == "directory"
    assert directory_result["path"] == str(source.resolve())

    file_result = read_dir(tmp_path, "src/main.ts")
    assert file_result["targetPath"] == str(main_file.resolve())
    assert file_result["targetType"] == "file"
    assert file_result["path"] == str(source.resolve())

    missing_target = tmp_path / "missing" / "deep" / "main.ts"
    missing_result = read_dir(tmp_path, "missing/deep/main.ts")
    assert missing_result["targetPath"] == str(missing_target.resolve())
    assert missing_result["targetType"] == "missing"
    assert missing_result["path"] == str(tmp_path.resolve())


def test_read_dir_keeps_the_requested_file_visible_when_its_parent_is_truncated(tmp_path) -> None:
    large_directory = tmp_path / "large"
    large_directory.mkdir()
    for index in range(MAX_DIR_ENTRIES):
        (large_directory / f"a-{index:04d}.txt").touch()
    target = large_directory / "zz-target.txt"
    target.write_text("target\n")

    result = read_dir(tmp_path, "large/zz-target.txt")

    assert result["targetType"] == "file"
    assert result["truncated"] is True
    assert len(result["entries"]) == MAX_DIR_ENTRIES
    assert any(entry["path"] == str(target.resolve()) for entry in result["entries"])


@pytest.mark.skipif(os.name == "nt", reason="symlink creation is not reliably available on Windows CI")
def test_read_dir_refuses_symlinks_under_a12(tmp_path) -> None:
    # A-12 first version: file channels never follow symbolic links.
    from connector.local.secure_fs import AccessDenied

    real_directory = tmp_path / "real" / "docs"
    real_directory.mkdir(parents=True)
    real_file = real_directory / "README.md"
    real_file.write_text("# Docs\n")
    (tmp_path / "linked-docs").symlink_to(real_directory, target_is_directory=True)
    (tmp_path / "readme-link").symlink_to(real_file)
    for link in ("linked-docs", "readme-link", "linked-docs/README.md"):
        with pytest.raises(AccessDenied):
            read_dir(tmp_path, link)
    listing = read_dir(tmp_path, "")
    assert {e["name"]: e["type"] for e in listing["entries"]}["readme-link"] == "other"


def test_unauthorized_request_is_refused(tmp_path) -> None:
    from connector.local.secure_fs import AccessDenied

    with pytest.raises(AccessDenied):
        asyncio.run(FileOps().read_dir({"root": str(tmp_path), "path": "."}))
    with pytest.raises(AccessDenied):
        asyncio.run(FileOps().read_text({"root": str(tmp_path), "path": "x"}))
