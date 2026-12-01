"""Explicit merge and receipted cleanup of a stopped task group's Git candidates."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from connector.local import worktrees as wt


def ref(repo, branch):
    return (
        wt.git(repo, "rev-parse", "--verify", "refs/heads/" + branch).decode().strip()
    )


def registrations(repo):
    rows, current = [], {}
    for field in wt.git(repo, "worktree", "list", "--porcelain", "-z").split(b"\0"):
        if not field:
            if current:
                rows.append(current)
                current = {}
        else:
            key, _, value = os.fsdecode(field).partition(" ")
            current[key] = value
    return rows


def candidate(repo, directory, slot, *, missing=False):
    path = directory / str(slot)
    branch = f"aa-fork/{directory.name}/{slot}"
    for item in (directory.parent, directory, path):
        if item.is_symlink() or item.is_junction():
            raise ValueError("拒绝清理链接或替换的工作区")
    if path.resolve() != directory.resolve() / str(slot):
        raise ValueError("工作区不在托管目录内")
    rows = [
        row
        for row in registrations(repo)
        if row.get("branch") == "refs/heads/" + branch
    ]
    if not path.exists():
        if missing and not rows:
            return path, branch
        raise ValueError("工作区丢失，请核查任务组状态")
    if len(rows) != 1 or Path(rows[0]["worktree"]).resolve() != path.resolve():
        raise ValueError("工作区分支身份不一致")
    if wt.current_branch(path) != branch:
        raise ValueError("工作区分支身份不一致")
    return path, branch


def git_path(repo, name):
    path = Path(wt.git(repo, "rev-parse", "--git-path", name).decode().strip())
    return path if path.is_absolute() else repo / path


def in_progress(repo):
    return any(
        git_path(repo, name).exists()
        for name in [
            "MERGE_HEAD",
            "CHERRY_PICK_HEAD",
            "REVERT_HEAD",
            "rebase-merge",
            "rebase-apply",
            "sequencer",
        ]
    )


def dirty(path):
    return bool(wt.git(path, "status", "--porcelain", "--untracked-files=all"))


def ignored_collisions(repo, winner_head):
    # Collapse ignored dependency trees rather than scanning every generated file.
    ignored = [
        os.fsdecode(name).rstrip("/")
        for name in wt.git(
            repo, "ls-files", "-oi", "--directory", "--exclude-standard", "-z"
        ).split(b"\0")
        if name
    ]
    incoming = {
        os.fsdecode(name)
        for name in wt.git(
            repo, "ls-tree", "-r", "--name-only", "-z", winner_head
        ).split(b"\0")
        if name
    }
    parents = {
        str(parent) for name in incoming for parent in PurePosixPath(name).parents
    }
    return [
        name
        for name in ignored
        if name in incoming
        or name in parents
        or any(str(parent) in incoming for parent in PurePosixPath(name).parents)
    ]


def rollback_winner(repo, directory, attempt):
    if not attempt.get("snapshot"):
        return
    path, branch = candidate(repo, directory, attempt["slot"])
    head = ref(repo, branch)
    if head == attempt["winnerBefore"]:
        return
    if head != attempt["winnerHead"]:
        raise ValueError("胜出分支已被其他操作改动，停止自动回滚，请人工核查")
    wt.git(path, "update-ref", "refs/heads/" + branch, attempt["winnerBefore"], head)
    wt.git(path, "read-tree", attempt["indexTree"])


def cleanup_losers(repo, directory, manifest):
    result = manifest["merge"]
    errors = []
    for item in manifest["mergeAttempt"]["losers"]:
        slot = item["slot"]
        if slot in manifest.get("cleanedSlots", []):
            continue
        try:
            path, branch = candidate(repo, directory, slot, missing=True)
            if path.exists():
                info = path.stat()
                if [info.st_dev, info.st_ino] != item["identity"] or ref(
                    repo, branch
                ) != item["head"]:
                    raise ValueError("落选工作区已被替换或分支已变化，保留并停止清理")
                wt.git(repo, "worktree", "remove", "--force", str(path))
            # CAS deletion protects a branch changed after the worktree was removed.
            full = "refs/heads/" + branch
            if not any(row.get("branch") == full for row in registrations(repo)):
                try:
                    head = ref(repo, branch)
                except ValueError:
                    head = None
                if head:
                    if head != item["head"]:
                        raise ValueError("落选分支已变化，保留分支")
                    wt.git(repo, "update-ref", "-d", full, head)
            else:
                raise ValueError("落选分支仍被工作区使用，保留分支")
            manifest.setdefault("cleanedSlots", []).append(slot)
            result["cleanedSlots"] = [
                slot for slot in manifest["cleanedSlots"] if slot != result["slot"]
            ]
            wt.save(directory / "manifest.json", manifest)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            errors.append(f"方案 {slot + 1}：{error}")
    result["cleanupPending"] = bool(errors)
    result["message"] = (
        "已合并；落选清理待重试：" + "；".join(errors)
        if errors
        else "已合并，落选工作区和分支已清理"
    )
    wt.save(directory / "manifest.json", manifest)
    return dict(result)


def merged_result(directory, manifest, attempt, commit):
    manifest["merge"] = {
        "status": "merged",
        "operationId": attempt["operationId"],
        "slot": attempt["slot"],
        "targetBranch": attempt["targetBranch"],
        "commit": commit,
        "mergedAt": datetime.now(UTC).isoformat(),
        "conflicts": [],
        "cleanupPending": True,
        "cleanedSlots": [
            slot for slot in manifest.get("cleanedSlots", []) if slot != attempt["slot"]
        ],
        "message": "已合并，待清理落选",
    }
    wt.save(directory / "manifest.json", manifest)


def merge_winner(params):
    operation = params.get("operationId")
    if not isinstance(operation, str) or not re.fullmatch(
        r"[A-Za-z0-9-]{8,80}", operation
    ):
        raise ValueError("Invalid merge operationId")
    repo, directory = wt.managed(params["root"], params["groupId"])
    # All groups of one repository serialize merges, in addition to the existing group lock.
    with wt.locked(directory.parent), wt.locked(directory):
        manifest = wt.load(directory)
        slot = params.get("slot")
        if type(slot) is not int or not 0 <= slot < manifest["count"]:
            raise ValueError("Invalid candidate")
        if manifest["base"] == "conversation":
            raise ValueError("普通会话没有 Git 分支，无法合并")
        target = manifest.get("baseBranch")
        if not target or "existingPath" in manifest:
            raise ValueError("任务组未记录可合并的基线分支，请重新创建 Git 任务组")
        if manifest.get("merge", {}).get("status") == "merged":
            return cleanup_losers(repo, directory, manifest)
        prior = manifest.get("mergeAttempt")
        if prior and prior["operationId"] == operation and prior["slot"] != slot:
            raise ValueError("合并操作标识已用于另一个胜出者")
        if wt.current_branch(repo) != target:
            raise ValueError("正本未检出基线分支，请手工切回 " + target)
        if prior and prior.get("stage") == "merging":
            head = wt.git(repo, "rev-parse", "HEAD").decode().strip()
            parents = wt.git(repo, "show", "-s", "--format=%P", "HEAD").decode().split()
            if head != prior["before"] and parents == [
                prior["before"],
                prior["winnerHead"],
            ]:
                merged_result(directory, manifest, prior, head)
                return cleanup_losers(repo, directory, manifest)
            if head != prior["before"]:
                raise ValueError("合并结果待核查，正本分支已变化，不重放操作")
            merge_head = Path(
                wt.git(repo, "rev-parse", "--git-path", "MERGE_HEAD").decode().strip()
            )
            if not merge_head.is_absolute():
                merge_head = repo / merge_head
            if merge_head.exists():
                wt.git(repo, "merge", "--abort")
            rollback_winner(repo, directory, prior)
        elif prior and prior.get("stage") == "snapshot":
            rollback_winner(repo, directory, prior)
        path, branch = candidate(repo, directory, slot)
        if in_progress(repo) or in_progress(path):
            raise ValueError("已有未完成的 Git 操作，请手工完成或取消后重试")
        before = wt.git(repo, "rev-parse", "HEAD").decode().strip()
        wt.git(
            repo,
            "merge-base",
            "--is-ancestor",
            manifest.get("targetBase", manifest["base"]),
            before,
        )
        losers = []
        for loser in range(manifest["count"]):
            if loser != slot:
                other, other_branch = candidate(repo, directory, loser)
                info = other.stat()
                losers.append(
                    {
                        "slot": loser,
                        "head": ref(repo, other_branch),
                        "identity": [info.st_dev, info.st_ino],
                    }
                )
        original = ref(repo, branch)
        attempt = {
            "operationId": operation,
            "root": str(repo),
            "slot": slot,
            "targetBranch": target,
            "before": before,
            "winnerBefore": original,
            "winnerHead": original,
            "snapshot": False,
            "stage": "snapshot",
            "losers": losers,
        }
        # Journal the snapshot before moving its branch, so retries can restore the original staging state.
        if dirty(path):
            attempt.update(
                snapshot=True,
                indexTree=wt.git(path, "write-tree").decode().strip(),
                winnerHead=wt.snapshot(path),
            )
        manifest["mergeAttempt"] = attempt
        wt.save(directory / "manifest.json", manifest)
        if attempt["snapshot"]:
            wt.git(
                path,
                "update-ref",
                "refs/heads/" + branch,
                attempt["winnerHead"],
                original,
            )
            wt.git(path, "read-tree", attempt["winnerHead"])
        result = {
            "operationId": operation,
            "slot": slot,
            "targetBranch": target,
            "conflicts": [],
            "cleanupPending": False,
            "cleanedSlots": [],
            "status": "blocked",
        }
        collisions = ignored_collisions(repo, attempt["winnerHead"])
        if (
            dirty(repo)
            or dirty(path)
            or collisions
            or wt.current_branch(repo) != target
        ):
            rollback_winner(repo, directory, attempt)
            result["message"] = (
                "正本或胜出工作区不干净，请手工保存改动后重试；不会自动 stash"
            )
        else:
            attempt["stage"] = "merging"
            wt.save(directory / "manifest.json", manifest)
            try:
                wt.git(
                    repo,
                    "-c",
                    "rerere.enabled=false",
                    "merge",
                    "--no-ff",
                    "--no-edit",
                    "--no-gpg-sign",
                    "--no-autostash",
                    "--no-overwrite-ignore",
                    branch,
                    "-m",
                    f"AA merge winner {directory.name} {operation}",
                    env={
                        "GIT_AUTHOR_NAME": "Agents Anywhere Fork",
                        "GIT_AUTHOR_EMAIL": "fork@localhost",
                        "GIT_COMMITTER_NAME": "Agents Anywhere Fork",
                        "GIT_COMMITTER_EMAIL": "fork@localhost",
                    },
                )
            except (ValueError, subprocess.SubprocessError) as error:
                conflicts = wt.git(
                    repo, "diff", "--name-only", "--diff-filter=U", "-z"
                ).split(b"\0")
                result.update(
                    status="conflict" if any(conflicts) else "blocked",
                    conflicts=[os.fsdecode(name) for name in conflicts if name],
                    message=str(error) + "\n请重开胜出会话手工处理后重新选择并合并。",
                )
                merge_head = Path(
                    wt.git(repo, "rev-parse", "--git-path", "MERGE_HEAD")
                    .decode()
                    .strip()
                )
                if not merge_head.is_absolute():
                    merge_head = repo / merge_head
                if merge_head.exists():
                    wt.git(repo, "merge", "--abort")
                if wt.git(
                    repo, "rev-parse", "HEAD"
                ).decode().strip() != before or dirty(repo):
                    raise ValueError(
                        "合并回滚未完成，请停止操作并人工核查正本"
                    ) from error
                rollback_winner(repo, directory, attempt)
            else:
                commit = wt.git(repo, "rev-parse", "HEAD").decode().strip()
                merged_result(directory, manifest, attempt, commit)
                return cleanup_losers(repo, directory, manifest)
        attempt["stage"] = "stopped"
        manifest["merge"] = result
        wt.save(directory / "manifest.json", manifest)
        return result


def winner_cleanup_plan(cwd, session_id):
    """Return proof only for the retained winner of a completed merge."""
    if not cwd or not Path(cwd).exists():
        return None
    path = Path(cwd)
    if path.parent.parent.name != "aa-fork-worktrees" or not wt.ID.fullmatch(
        path.parent.name
    ):
        return None
    if path.is_symlink() or path.is_junction() or not (path / ".git").is_file():
        return None
    common = Path(wt.git(path, "rev-parse", "--git-common-dir").decode().strip())
    common = (path / common).resolve()
    try:
        group, raw_slot = (
            path.absolute().relative_to(common / "aa-fork-worktrees").parts
        )
        slot = int(raw_slot)
    except (ValueError, TypeError):
        return None
    if (
        not wt.ID.fullmatch(group)
        or session_id
        != "sess_tg_" + hashlib.sha256(f"{group}:{slot}".encode()).hexdigest()[:32]
    ):
        return None
    directory = common / "aa-fork-worktrees" / group
    manifest = wt.load(directory)
    result = manifest.get("merge", {})
    if result.get("status") != "merged" or result.get("slot") != slot:
        return None
    target = manifest["mergeAttempt"]["root"]
    if not Path(target).is_dir():
        raise ValueError("找不到原始工作区，暂不回收胜出工作区")
    candidate(Path(target), directory, slot)
    info = path.stat()
    return {
        "root": target,
        "groupId": group,
        "slot": slot,
        "identity": [info.st_dev, info.st_ino],
    }


def cleanup_winner(proof):
    repo, directory = wt.managed(proof["root"], proof["groupId"])
    with wt.locked(directory.parent), wt.locked(directory):
        manifest = wt.load(directory)
        slot = proof["slot"]
        if slot in manifest.get("cleanedSlots", []):
            return
        if (
            manifest.get("merge", {}).get("status") != "merged"
            or manifest["merge"]["slot"] != slot
        ):
            raise ValueError("胜出工作区清理凭据不一致")
        path, branch = candidate(repo, directory, slot, missing=True)
        if path.exists():
            info = path.stat()
            if [info.st_dev, info.st_ino] != proof["identity"]:
                raise ValueError("胜出工作区已替换，拒绝清理")
            wt.git(repo, "worktree", "remove", "--force", str(path))
        try:
            head = ref(repo, branch)
        except ValueError:
            head = None
        if head == manifest["mergeAttempt"]["winnerHead"]:
            wt.git(repo, "update-ref", "-d", "refs/heads/" + branch, head)
        manifest.setdefault("cleanedSlots", []).append(slot)
        wt.save(directory / "manifest.json", manifest)
