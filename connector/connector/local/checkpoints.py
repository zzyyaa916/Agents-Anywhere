"""Session archives in Git objects, using the handoff snapshot's private index."""

from __future__ import annotations

import hashlib
import os
import re
import stat
import tempfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from connector.local import worktrees as wt
from connector.paths import connector_data_dir

MAX_SNAPSHOT = 64 * 1024 * 1024
MAX_ARCHIVE = 256 * 1024 * 1024
MAX_POINTS = 50
MAX_FILES = 10_000
LIMITS = {
    "snapshotBytes": MAX_SNAPSHOT,
    "sessionBytes": MAX_ARCHIVE,
    "checkpoints": MAX_POINTS,
    "files": MAX_FILES,
}
AUTHOR = {
    "GIT_AUTHOR_NAME": "Agents Anywhere",
    "GIT_AUTHOR_EMAIL": "checkpoint@localhost",
    "GIT_COMMITTER_NAME": "Agents Anywhere",
    "GIT_COMMITTER_EMAIL": "checkpoint@localhost",
}


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", value):
        raise ValueError("invalid_checkpoint_identity")
    return value


def directory(session):
    base = connector_data_dir() / "checkpoints"
    path = base / identifier(session)
    for item in (base, path):
        if item.is_symlink() or item.is_junction():
            raise ValueError("checkpoint_archive_link_refused")
        item.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def root_path(value):
    path = Path(value)
    if (
        not path.is_absolute()
        or ".." in path.parts
        or path.is_symlink()
        or path.is_junction()
    ):
        raise ValueError("invalid_checkpoint_workspace")
    path = path.resolve(strict=True)
    if not path.is_dir() or path == Path(path.anchor) or path == Path.home().resolve():
        raise ValueError("invalid_checkpoint_workspace")
    if connector_data_dir().resolve().is_relative_to(path):
        raise ValueError("checkpoint_archive_inside_workspace")
    return path


def identity(path):
    info = path.stat()
    return [info.st_dev, info.st_ino]


def load(path):
    state = (
        wt.load(path)
        if (path / "manifest.json").exists()
        else {"points": {}, "operations": {}}
    )
    for point in state["points"].values():
        point.setdefault("source", "manual")
        point.setdefault("loopId", None)
        if point["source"] == "manual":
            point["reviewRound"] = None
    return state


def command(path, *args, env=None, input=None):
    return wt.git(path, "--git-dir=" + str(path / "repo.git"), *args, env=env, input=input)


def init(path):
    repo = path / "repo.git"
    if repo.is_symlink() or repo.is_junction():
        raise ValueError("checkpoint_archive_link_refused")
    if not repo.exists():
        wt.git(path, "init", "--bare", "--template=", str(repo))
        (repo / "info").mkdir(exist_ok=True)
        (repo / "info/attributes").write_text(
            "* -text -crlf -ident -filter -working-tree-encoding -eol\n",
            encoding="utf-8",
        )
        with tempfile.TemporaryDirectory(prefix="aa-checkpoint-index-") as temp:
            env = {**AUTHOR, "GIT_INDEX_FILE": str(Path(temp) / "index")}
            command(path, "read-tree", "--empty", env=env)
            tree = command(path, "write-tree", env=env).decode().strip()
            commit = (
                command(path, "commit-tree", tree, "-m", "Checkpoint archive", env=env)
                .decode()
                .strip()
            )
            command(path, "update-ref", "HEAD", commit)


def used(path):
    return sum(
        file.stat().st_size
        for file in path.rglob("*")
        if file.is_file()
        and not file.is_symlink()
        and "aa-fork-worktrees" not in file.relative_to(path).parts
    )


def prune(path):
    command(path, "reflog", "expire", "--expire=now", "--all")
    command(path, "gc", "--prune=now")


def capacity(path):
    if used(path) > MAX_ARCHIVE:
        raise ValueError("会话检查点归档超过 256 MiB，请先删除检查点")


def entries(path, commit):
    result, size = {}, 0
    for raw in command(path, "ls-tree", "-rlz", commit).split(b"\0"):
        if not raw:
            continue
        header, name = raw.split(b"\t", 1)
        mode, kind, blob, length = header.split()
        text = os.fsdecode(name)
        parts = PurePosixPath(text).parts
        if (
            kind != b"blob"
            or mode not in {b"100644", b"100755"}
            or PurePosixPath(text).is_absolute()
            or ".." in parts
            or any(part.casefold() == ".git" for part in parts)
            or "\\" in text
            or ":" in text
        ):
            raise ValueError("检查点不支持链接、子模块或不安全路径")
        size += int(length)
        result[text] = {"blob": blob.decode(), "mode": mode.decode()}
    if size > MAX_SNAPSHOT or len(result) > MAX_FILES:
        raise ValueError("检查点超过 64 MiB 或 10000 文件")
    return result, size


def safe_paths(root, names):
    for name in names:
        target = root / name
        for item in (
            target,
            *list(target.parents)[: len(PurePosixPath(name).parts) - 1],
        ):
            if item.is_symlink() or item.is_junction():
                raise ValueError("拒绝恢复经过链接的文件路径")
            if (
                item.exists()
                and not item.is_dir()
                and not stat.S_ISREG(item.lstat().st_mode)
            ):
                raise ValueError("不支持非常规文件")


def snapshot(root, path, *, skipped=None):
    try:
        commit = wt.snapshot(root, git_dir=path / "repo.git", skipped=skipped)
        files, size = entries(path, commit)
        safe_paths(root, files)
        return commit, files, size
    except (OSError, ValueError):
        prune(path)
        raise


def public(point):
    result = {
        key: point[key]
        for key in (
            "id",
            "sessionId",
            "name",
            "createdAt",
            "position",
            "reviewRound",
            "loopId",
            "source",
            "bytes",
        )
    }
    return {**result, "skippedPaths": point.get("skippedPaths", [])}


def operation_key(params, kind):
    operation = params.get("operationId")
    if not isinstance(operation, str) or not re.fullmatch(
        r"[A-Za-z0-9-]{8,80}", operation
    ):
        raise ValueError("invalid_checkpoint_operation")
    if kind == "point" and params.get("source") == "review":
        operation = f"review:{params['loopId']}:{params['reviewRound']}:{operation}"
    return kind + "-" + hashlib.sha256(operation.encode()).hexdigest()[:40]


def point(state, checkpoint):
    identifier(checkpoint)
    value = state["points"].get(checkpoint)
    if not value:
        raise ValueError("检查点不存在或已删除")
    return value


def bound(root, value):
    if str(root) != value["root"] or identity(root) != value["identity"]:
        raise ValueError("检查点工作区已替换或改变，拒绝操作")


def restore_files(path, root, current, target):
    with tempfile.TemporaryDirectory(prefix="aa-restore-index-") as temp:
        env = {"GIT_WORK_TREE": str(root), "GIT_INDEX_FILE": str(Path(temp) / "index")}
        command(path, "read-tree", current, env=env)
        try:
            command(path, "read-tree", "--reset", "-u", target, env=env)
        except (OSError, ValueError):
            # A failed checkout may have written files before updating its index.
            command(path, "read-tree", target, env=env)
            command(path, "read-tree", "--reset", "-u", current, env=env)
            raise


def review_scope(params):
    loop = identifier(params.get("loopId"))
    round = params.get("reviewRound")
    if type(round) is not int or round < 1:
        raise ValueError("invalid_checkpoint_source_or_round")
    return loop


def baseline(path, state, params):
    loop = review_scope(params)
    root = root_path(params["root"])
    if params["reviewRound"] == 1:
        value = state.get("reviewBaselines", {}).get(loop)
    else:
        values = [
            p
            for p in state["points"].values()
            if p.get("source") == "review"
            and p.get("loopId") == loop
            and p.get("reviewRound") == params["reviewRound"] - 1
        ]
        value = values[0] if len(values) == 1 else None
    if not value:
        raise ValueError("审核 diff 基线不存在或不唯一")
    bound(root, value)
    command(path, "cat-file", "-e", value["commit"] + "^{tree}")
    return path / "repo.git", value["commit"]


def review_baseline(params):
    path = directory(params["sessionId"])
    with wt.locked(path):
        return baseline(path, load(path), params)


def dispatch(action, params):
    path = directory(params["sessionId"])
    with wt.locked(path):
        state = load(path)
        if action == "list":
            return {
                "checkpoints": sorted(
                    [public(p) for p in state["points"].values()],
                    key=lambda p: (p["createdAt"], p["id"]),
                ),
                "limits": LIMITS,
            }
        if action == "begin_review":
            loop = identifier(params.get("loopId"))
            root = root_path(params["root"])
            previous = state.setdefault("reviewBaselines", {}).get(loop)
            if previous:
                bound(root, previous)
                return {"ready": True}
            init(path)
            commit, _, _ = snapshot(root, path)
            ref = "refs/review-baselines/" + hashlib.sha256(loop.encode()).hexdigest()
            command(path, "update-ref", ref, commit)
            state["reviewBaselines"][loop] = {
                "root": str(root),
                "identity": identity(root),
                "commit": commit,
            }
            try:
                wt.save(path / "manifest.json", state)
                capacity(path)
            except (ValueError, OSError):
                state["reviewBaselines"].pop(loop)
                command(path, "update-ref", "-d", ref)
                wt.save(path / "manifest.json", state)
                prune(path)
                raise
            return {"ready": True}
        if action == "preflight":
            review_scope(params)
            baseline(path, state, params)
            key = operation_key({**params, "source": "review"}, "point")
            if key in state["operations"]:
                raise ValueError("此打点操作已删除，请使用新的操作标识")
            if key not in state["points"] and len(state["points"]) >= MAX_POINTS:
                raise ValueError("每会话最多 50 个检查点，请先删除旧检查点")
            if any(
                p.get("loopId") == params["loopId"]
                and p.get("reviewRound") == params["reviewRound"]
                and p["id"] != key
                for p in state["points"].values()
            ):
                raise ValueError("此审核轮次已有检查点，请重试原操作或先显式删除")
            root = root_path(params["root"])
            init(path)
            try:
                snapshot(root, path)
                capacity(path)
            finally:
                prune(path)
            return {"ready": True}
        if action == "create":
            source = params.get("source", "manual")
            round = params.get("reviewRound") if source == "review" else None
            loop = review_scope(params) if source == "review" else None
            if source not in {"manual", "review"}:
                raise ValueError("invalid_checkpoint_source_or_round")
            key = operation_key(params, "point")
            if key in state["points"]:
                return public(state["points"][key])
            if key in state["operations"]:
                raise ValueError("此打点操作已删除，请使用新的操作标识")
            if source == "review" and any(
                point["source"] == "review"
                and point.get("loopId") == loop
                and point["reviewRound"] == round
                for point in state["points"].values()
            ):
                raise ValueError("此审核轮次已有检查点，请重试原操作或先显式删除")
            if len(state["points"]) >= MAX_POINTS:
                raise ValueError("每会话最多 50 个检查点，请先删除旧检查点")
            root = root_path(params["root"])
            init(path)
            skipped = {}
            commit, _, size = snapshot(root, path, skipped=skipped)
            name = params.get("name") or "检查点 " + datetime.now(UTC).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 120:
                raise ValueError("检查点名称须为 1–120 字符")
            value = {
                "id": key,
                "sessionId": params["sessionId"],
                "name": name.strip(),
                "createdAt": datetime.now(UTC).isoformat(),
                "position": params.get("position"),
                "source": source,
                "reviewRound": round,
                "loopId": loop,
                "bytes": size,
                "skippedPaths": [{"path": name, "reason": skipped[name]} for name in sorted(skipped)],
                "root": str(root),
                "identity": identity(root),
                "commit": commit,
                "context": params.get("context", ""),
                "attachments": params.get("attachments", []),
            }
            command(path, "update-ref", "refs/checkpoints/" + key, commit)
            state["points"][key] = value
            try:
                wt.save(path / "manifest.json", state)
                capacity(path)
            except (OSError, ValueError):
                state["points"].pop(key)
                command(path, "update-ref", "-d", "refs/checkpoints/" + key)
                wt.save(path / "manifest.json", state)
                prune(path)
                raise
            return public(value)
        if action == "operation":
            return {
                "operation": state["operations"].get(operation_key(params, "restore"))
            }
        if action in {"notification.claim", "notification.finish"}:
            key = operation_key(params, "restore")
            value = state["operations"][key]
            if action == "notification.claim":
                claimed = value["notificationStatus"] == "pending"
                if claimed:
                    value["notificationStatus"] = "dispatching"
                wt.save(path / "manifest.json", state)
                return {"claimed": claimed, **value}
            if params["status"] not in {"delivered", "failed", "unknown"}:
                raise ValueError("invalid_checkpoint_notification_status")
            value["notificationStatus"] = params["status"]
            wt.save(path / "manifest.json", state)
            return dict(value)
        value = point(state, params["checkpointId"])
        if action == "get":
            return dict(value)
        if action == "rename":
            name = params.get("name")
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 120:
                raise ValueError("检查点名称须为 1–120 字符")
            value["name"] = name.strip()
            wt.save(path / "manifest.json", state)
            return public(value)
        if action == "delete":
            command(path, "update-ref", "-d", "refs/checkpoints/" + value["id"])
            del state["points"][value["id"]]
            state["operations"][value["id"]] = {"status": "deleted"}
            wt.save(path / "manifest.json", state)
            prune(path)
            return {"deleted": True}
        root = root_path(params["root"])
        bound(root, value)
        if action == "restore":
            key = operation_key(params, "restore")
            if key in state["operations"]:
                prior = state["operations"][key]
                if prior["checkpointId"] != value["id"]:
                    raise ValueError("回退操作标识已用于另一个检查点")
                if prior["status"] != "restored":
                    raise ValueError("回退曾中断，请核查工作区；不会自动重放")
                return dict(prior)
            skipped = {}
            before, current, _ = snapshot(root, path, skipped=skipped)
            target_commit = value["commit"]
            target, _ = entries(path, target_commit)
            for name in target:
                excluded = wt.excluded_snapshot_path(root, name)
                if excluded:
                    skipped[excluded[0]] = excluded[1]
            protected = {
                name for name in target
                if any(
                    name == excluded or name.startswith(excluded + "/")
                    or excluded.startswith(name + "/")
                    for excluded in skipped
                )
            }
            if protected:
                with tempfile.TemporaryDirectory(prefix="aa-protected-index-") as temporary:
                    env = {"GIT_INDEX_FILE": str(Path(temporary) / "index")}
                    command(path, "read-tree", target_commit, env=env)
                    removals = b"".join(
                        b"0 " + b"0" * len(target[name]["blob"]) + b"\t" + os.fsencode(name) + b"\0"
                        for name in sorted(protected)
                    )
                    command(path, "update-index", "-z", "--index-info", env=env, input=removals)
                    target_commit = command(path, "write-tree", env=env).decode().strip()
                target = {name: entry for name, entry in target.items() if name not in protected}
            safe_paths(root, set(current) | set(target))
            # Git can overwrite ignored files during a forced checkout; refuse first.
            with tempfile.TemporaryDirectory(prefix="aa-ignored-index-") as temp:
                env = {
                    "GIT_INDEX_FILE": str(Path(temp) / "index"),
                    "GIT_WORK_TREE": str(root),
                }
                command(path, "read-tree", before, env=env)
                ignored = command(
                    path,
                    "ls-files",
                    "--others",
                    "--ignored",
                    "--exclude-standard",
                    "--directory",
                    "-z",
                    env=env,
                ).split(b"\0")
            for raw in ignored:
                name = os.fsdecode(raw).rstrip("/")
                if name and any(
                    name == target_name
                    or name.startswith(target_name + "/")
                    or target_name.startswith(name + "/")
                    for target_name in target
                ):
                    raise ValueError("目标与当前被忽略文件冲突，拒绝覆盖：" + name)
            try:
                capacity(path)
            except ValueError:
                prune(path)
                raise
            command(path, "update-ref", "refs/rollbacks/" + key, before)
            receipt = {
                "operationId": params["operationId"],
                "checkpointId": value["id"],
                "name": value["name"],
                "restoredAt": datetime.now(UTC).isoformat(),
                "status": "restoring",
                "notificationStatus": "pending",
            }
            state["operations"][key] = receipt
            wt.save(path / "manifest.json", state)
            try:
                capacity(path)
            except ValueError:
                del state["operations"][key]
                command(path, "update-ref", "-d", "refs/rollbacks/" + key)
                wt.save(path / "manifest.json", state)
                prune(path)
                raise
            restore_files(path, root, before, target_commit)
            receipt["status"] = "restored"
            wt.save(path / "manifest.json", state)
            command(path, "update-ref", "-d", "refs/rollbacks/" + key)
            return dict(receipt)
        if action == "fork":
            return copy_fork(
                root,
                path,
                value["commit"],
                params["targetSessionId"],
                params["groupId"],
                params.get("targetRuntime"),
            )
        raise ValueError("unknown_checkpoint_action")


def copy_fork(root, source, commit, target_session, group_id, runtime=None):
    target = directory(target_session)
    if target == source:
        raise ValueError("分叉必须使用新会话")
    with wt.locked(target):
        state = load(target)
        if "fork" in state:
            if state["fork"]["source"] != str(source):
                raise ValueError("分叉操作来源不一致")
            return dict(state["fork"]["result"])
        init(target)
        group = wt.identifier(group_id)
        # Pin the handoff snapshot until the target has copied its own Git objects.
        ref = "refs/handoffs/" + group
        command(source, "update-ref", ref, commit)
        try:
            command(target, "fetch", "--depth=1", str(source / "repo.git"), ref)
            command(target, "update-ref", "HEAD", commit)
        finally:
            command(source, "update-ref", "-d", ref)
        destination = target / "repo.git" / "aa-fork-worktrees" / group
        for entry in (destination.parent, destination):
            if entry.is_symlink() or entry.is_junction():
                raise ValueError("checkpoint_fork_link_refused")
            entry.mkdir(parents=True, exist_ok=True, mode=0o700)
        wt.save(destination / "manifest.json", {"base": commit, "count": 1})
        workspace = wt.workspace(target / "repo.git", destination, 0, commit)
        capacity(target)
        from connector.core.fork_profile import fork_enabled, share_runtime_path

        if (
            runtime
            and fork_enabled()
            and os.environ.get("AA_FORK_RUNTIME_BROKER") == "1"
        ):
            share_runtime_path(target.parent, "--x", runtime=runtime)
            for entry in (target, *target.rglob("*")):
                if not entry.is_symlink() and not entry.is_junction():
                    share_runtime_path(
                        entry,
                        "rwx" if entry.is_dir() else "rw-",
                        runtime=runtime,
                        inherit=entry.is_dir(),
                    )
        result = {
            "base": commit,
            "originalBase": commit,
            "paths": [str(workspace)],
            "workspaceRoot": str(workspace),
        }
        state["fork"] = {"source": str(source), "result": result}
        wt.save(target / "manifest.json", state)
        return result
