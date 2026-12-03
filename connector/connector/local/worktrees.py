"""Small Git-backed workspaces; native sessions remain owned by existing runtimes."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import stat
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from connector.paths import connector_data_dir

ID = re.compile(r"[a-f0-9]{40}")
MAX_DIFF = 512_000


def git(root: Path, *args: str, env: dict[str, str] | None = None, input: bytes | None = None, timeout: int = 60) -> bytes:
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update({key: value for key, value in (env or {}).items() if not key.startswith("GIT_CONFIG_")})
    result = subprocess.run(
        [
            "git",
            "-c",
            "core.hooksPath=/dev/null" if os.name != "nt" else "core.hooksPath=NUL",
            *args,
        ],
        cwd=root,
        env=environment,
        capture_output=True,
        input=input,
        timeout=timeout,
        check=False,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace")[:2000])
    return result.stdout


def identifier(value: Any) -> str:
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError("Invalid task group identity")
    return value


def repository_root(repo: Path) -> Path | None:
    # Ordinary conversations never inspect or copy the selected directory's files.
    has_git = False
    for parent in (repo, *repo.parents):
        marker = parent / ".git"
        try:
            if marker.is_symlink() or marker.is_junction():
                raise ValueError(
                    f"Invalid Git metadata at {marker}; symbolic links are not supported"
                )
            marker_stat = marker.stat()
            mode = marker_stat.st_mode
            if stat.S_ISDIR(mode):
                try:
                    (marker / "HEAD").stat()
                except FileNotFoundError:
                    real_metadata = False
                    for name in ("objects", "config"):
                        try:
                            (marker / name).stat()
                            real_metadata = True
                        except FileNotFoundError:
                            pass
                    if real_metadata:
                        raise ValueError(f"Invalid Git metadata at {marker}; select an accessible Git repository")
                    # A directory with no HEAD and no objects/config is an empty
                    # placeholder, not a usable repository. This includes the
                    # empty ancestor .git left in a shared workspaces root.
                    continue
                except PermissionError:
                    # Inaccessible metadata is not proof of a placeholder. Keep
                    # the explicit error; an operator must verify and clean the
                    # real empty .git instead of silently downgrading a repo.
                    raise ValueError(
                        f"Cannot access Git metadata at {marker}; check Connector identity and directory permissions"
                    ) from None
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise ValueError(f"Cannot inspect Git metadata at {marker}; check Connector directory permissions") from exc
        has_git = True
        break
    if not has_git:
        return None
    try:
        top = Path(git(repo, "rev-parse", "--show-toplevel").decode().strip()).resolve()
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        raise ValueError(
            f"Cannot inspect Git workspace at {repo}; check Connector directory permissions: {exc}"
        ) from exc
    return top


def managed(root: str, group_id: str, *, conversation: bool = False) -> tuple[Path, Path]:
    requested = Path(root).expanduser()
    identifier(group_id)
    # Keep the pre-upgrade identity (canonical path) so retries reuse existing conversation data.
    canonical = requested.resolve(strict=False)
    conversation_dir = connector_data_dir(create=False) / "conversations" / hashlib.sha256(str(canonical).encode()).hexdigest() / group_id
    if conversation or (conversation_dir / "manifest.json").is_file():
        connector_data_dir()  # Create the data directory with its private mode before any child.
        for item in (conversation_dir.parent.parent, conversation_dir.parent, conversation_dir):
            if item.is_symlink() or item.is_junction():
                raise ValueError("Managed workspaces cannot contain symbolic links")
            item.mkdir(parents=True, exist_ok=True, mode=0o700)
        return canonical, conversation_dir
    try:
        repo = requested.resolve(strict=True)
    except FileNotFoundError:
        raise ValueError("Select an existing workspace directory") from None
    except OSError as exc:
        raise ValueError(
            f"Cannot access workspace at {requested}; check Connector identity and directory permissions"
        ) from exc
    if not repo.is_dir():
        raise ValueError("Select a workspace directory")
    identifier(group_id)
    top = repository_root(repo)
    if top is None:
        base = connector_data_dir() / "conversations"
        root_id = hashlib.sha256(str(repo).encode()).hexdigest()
        directory = base / root_id / group_id
        for path in (base, directory.parent, directory):
            if path.is_symlink():
                raise ValueError("Managed workspaces cannot contain symbolic links")
            path.mkdir(parents=True, exist_ok=True, mode=0o700)
        return repo, directory
    if top != repo:
        raise ValueError("Select the Git repository root")
    try:
        common = Path(git(repo, "rev-parse", "--git-common-dir").decode().strip())
        common = (repo / common).resolve()
        directory = common / "aa-fork-worktrees" / identifier(group_id)
        for path in (directory.parent, directory):
            if path.is_symlink():
                raise ValueError("Managed workspaces cannot contain symbolic links")
            path.mkdir(exist_ok=True, mode=0o700)
    except OSError as exc:
        raise ValueError(
            f"Cannot create worktree directory for {repo}; check Connector directory permissions"
        ) from exc
    return repo, directory


@contextlib.contextmanager
def locked(directory: Path):
    path = directory / "operation.lock"
    if path.is_symlink():
        raise ValueError("Invalid workspace lock")
    with path.open("a+b") as stream:
        if os.name == "nt":
            import msvcrt

            stream.write(b"0")
            stream.flush()
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def save(path: Path, value: dict[str, Any]) -> None:
    if path.is_symlink():
        raise ValueError("Invalid workspace metadata")
    descriptor, name = tempfile.mkstemp(prefix="manifest-", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(value, stream)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def load(directory: Path) -> dict[str, Any]:
    path = directory / "manifest.json"
    if path.is_symlink():
        raise ValueError("Invalid workspace metadata")
    return json.loads(path.read_text())


def workspace(repo: Path, directory: Path, slot: int, base: str) -> Path:
    path = directory / str(slot)
    branch = f"aa-fork/{directory.name}/{slot}"
    if path.is_symlink():
        raise ValueError("Invalid workspace link")
    if base == "conversation":
        path.mkdir(exist_ok=True, mode=0o700)
        return path
    state = load(directory)
    if slot in state.get("cleanedSlots", []) or (state.get("merge", {}).get("status") == "merged" and slot != state["merge"]["slot"]):
        raise ValueError("落选或已删除会话的工作区已清理，不会重新创建")
    if not path.exists():
        git(repo, "worktree", "add", "-b", branch, str(path), base)
    actual = Path(git(path, "rev-parse", "--show-toplevel").decode().strip()).resolve()
    if (
        actual != path
        or git(path, "branch", "--show-current").decode().strip() != branch
    ):
        raise ValueError("Workspace identity conflict")
    return path


def prepare(params: dict[str, Any]) -> dict[str, Any]:
    count = params["count"]
    if type(count) is not int or not 1 <= count <= 3:
        raise ValueError("Choose one to three AI agents")
    identifier(params["groupId"])
    acknowledged = params.get("conversationAcknowledged") is True
    # The Git switch only governs AA initialization/archives; existing repositories keep
    # their isolated candidates, exactly as before this feature.
    try:
        return _prepare(params, False, acknowledged)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        # Only a user who accepted conversation mode (no isolation, no project files)
        # may be downgraded; otherwise the actionable Git error is shown.
        if not acknowledged or "identity conflict" in str(error).lower() or "退回会话模式" in str(error):
            raise
        from connector.logging import logger
        logger.warning("Git candidate preparation failed; using acknowledged conversation mode ({})", type(error).__name__)
        return _prepare(params, True, acknowledged)


def _prepare(params, conversation, acknowledged):
    count = params["count"]
    repo, directory = managed(params["root"], params["groupId"], conversation=conversation)
    with locked(directory):
        if (directory / "manifest.json").exists():
            manifest = load(directory)
            if manifest["count"] != count:
                raise ValueError("Task group identity conflict")
        else:
            conversation = (
                directory.parent.parent == connector_data_dir() / "conversations"
            )
            if conversation and count > 1 and not acknowledged:
                raise ValueError("普通文件夹将退回会话模式（无文件隔离），请先确认")
            if not conversation and git(repo, "status", "--porcelain"):
                raise ValueError(
                    "Commit or save repository changes before starting independent candidates"
                )
            base = (
                "conversation"
                if conversation
                else git(repo, "rev-parse", "--verify", "HEAD^{commit}")
                .decode()
                .strip()
            )
            manifest = {"base": base, "count": count, "baseBranch": current_branch(repo) if not conversation else None}
            save(directory / "manifest.json", manifest)
        paths = [
            str(workspace(repo, directory, n, manifest["base"])) for n in range(count)
        ]
        return {"base": manifest["base"], "paths": paths, "baseBranch": manifest.get("baseBranch")}


def adopt(params: dict[str, Any]) -> dict[str, Any]:
    repo, directory = managed(params["root"], params["groupId"])
    with locked(directory):
        if (directory / "manifest.json").exists():
            manifest = load(directory)
            if manifest.get("existingPath") != str(repo):
                raise ValueError("Source workspace identity conflict")
        else:
            conversation = directory.parent.parent == connector_data_dir() / "conversations"
            manifest = {
                "base": "conversation" if conversation else git(repo, "rev-parse", "HEAD^{commit}").decode().strip(),
                "count": 1,
                "existingPath": str(repo),
                "baseBranch": current_branch(repo) if not conversation else None,
            }
            save(directory / "manifest.json", manifest)
        return {"base": manifest["base"], "paths": [str(repo)], "baseBranch": manifest.get("baseBranch")}


def source(params: dict[str, Any]) -> tuple[Path, Path, dict[str, Any], Path]:
    repo, directory = managed(params["root"], params["groupId"])
    manifest = load(directory)
    slot = params["slot"]
    if type(slot) is not int or not 0 <= slot < manifest["count"]:
        raise ValueError("Invalid candidate")
    if "existingPath" in manifest:
        if manifest["existingPath"] != str(repo) or slot != 0:
            raise ValueError("Source workspace identity conflict")
        return repo, directory, manifest, repo
    return repo, directory, manifest, workspace(repo, directory, slot, manifest["base"])


def excluded_snapshot_path(root: Path, name: str) -> tuple[str, str] | None:
    current = root
    for part in Path(name).parts:
        current /= part
        if current.is_symlink() or current.is_junction():
            return current.relative_to(root).as_posix(), "symlink"
        if current.is_dir():
            marker = current / ".git"
            if marker.exists() or marker.is_symlink():
                return current.relative_to(root).as_posix(), "nestedGit"
    return None


def snapshot(
    path: Path, *, git_dir: Path | None = None,
    skipped: dict[str, str] | None = None, raw: bool = False,
) -> str:
    # A private index includes new/binary files without staging or committing in the user's index.
    scope = {"GIT_DIR": str(git_dir), "GIT_WORK_TREE": str(path)} if git_dir else {}
    tracked = []
    if git_dir:
        try:
            tracked = git(path, "ls-files", "-c", "-z").split(b"\0")
        except ValueError:
            pass  # Ordinary folders use only the private Git object store.
    files = git(path, "ls-files", "-co", "--exclude-standard", "-z", env=scope).split(b"\0")
    files = (set(files) | set(tracked)) - {b""}
    raw_files = set()
    total = 0
    for name in files:
        relative = os.fsdecode(name)
        file = path / relative
        if git_dir or raw:
            excluded = excluded_snapshot_path(path, relative)
            if excluded:
                if skipped is not None:
                    skipped[excluded[0]] = excluded[1]
                continue
            if file.exists() and not stat.S_ISREG(file.lstat().st_mode):
                raise ValueError("检查点不支持非常规文件")
            if file.is_file():
                raw_files.add(name)
        if file.is_file() and not file.is_symlink():
            total += file.stat().st_size
        if total > 64 * 1024 * 1024:
            raise ValueError(
                "Snapshot exceeds 64 MiB; exclude generated files before handoff"
            )
    with tempfile.TemporaryDirectory(prefix="aa-index-") as temporary:
        env = {**scope, "GIT_INDEX_FILE": str(Path(temporary) / "index")}
        if git_dir or raw:
            git(path, "read-tree", "--empty", env=env)
            index_entries = []
            existing = sorted(raw_files)
            for start in range(0, len(existing), 100):
                batch = existing[start:start + 100]
                blobs = git(path, "hash-object", "--no-filters", "-w", "--", *[os.fsdecode(name) for name in batch], env=env).splitlines()
                for name, blob in zip(batch, blobs, strict=True):
                    mode = b"100755" if (path / os.fsdecode(name)).stat().st_mode & stat.S_IXUSR else b"100644"
                    index_entries.append(mode + b" " + blob + b"\t" + name + b"\0")
            git(path, "update-index", "-z", "--index-info", env=env, input=b"".join(index_entries))
        else:
            git(path, "read-tree", "HEAD", env=env)
            git(path, "add", "-A", "--", ".", env=env)
        tree = git(path, "write-tree", env=env).decode().strip()
        head = git(path, "rev-parse", "HEAD", env=env).decode().strip()
        env.update(
            GIT_AUTHOR_NAME="Agents Anywhere Fork",
            GIT_AUTHOR_EMAIL="fork@localhost",
            GIT_COMMITTER_NAME="Agents Anywhere Fork",
            GIT_COMMITTER_EMAIL="fork@localhost",
        )
        return (
            git(
                path,
                "commit-tree",
                tree,
                "-p",
                head,
                "-m",
                "Fork candidate snapshot",
                env=env,
            )
            .decode()
            .strip()
        )


def diff(params: dict[str, Any]) -> dict[str, Any]:
    _, directory, manifest, path = source(params)
    archive = None
    if manifest["base"] != "conversation":
        common = (path / git(path, "rev-parse", "--git-common-dir").decode().strip()).resolve()
        if common.is_relative_to((connector_data_dir() / "checkpoints").resolve()): archive = common.parent
    with (locked(archive) if archive else contextlib.nullcontext()), locked(directory):
        if manifest["base"] == "conversation":
            return {
                "base": "conversation",
                "head": "conversation",
                "stat": "普通对话没有代码差异。",
                "diff": "",
            }
        head = snapshot(path)
        data = git(
            path,
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--stat",
            manifest["base"],
            head,
        )
        patch = git(
            path, "diff", "--no-ext-diff", "--no-textconv", manifest["base"], head
        )
        if len(patch) > MAX_DIFF:
            raise ValueError(
                "Diff exceeds 512 KiB; inspect this candidate in its session"
            )
        return {
            "base": manifest["base"],
            "head": head,
            "stat": data.decode(errors="replace"),
            "diff": patch.decode(errors="replace"),
        }


def handoff(params: dict[str, Any]) -> dict[str, Any]:
    repo, directory, manifest, path = source(params)
    target_id = identifier(params["targetGroupId"])
    if target_id == directory.name:
        raise ValueError("Handoff requires a new group")
    common = (repo / git(repo, "rev-parse", "--git-common-dir").decode().strip()).resolve() if manifest["base"] != "conversation" else None
    archives = connector_data_dir() / "checkpoints"
    if common is not None and common.is_relative_to(archives.resolve()):
        from connector.local.checkpoints import copy_fork
        archive = common.parent
        with locked(archive), locked(directory):
            target_session = "sess_tg_" + hashlib.sha256(f"{target_id}:0".encode()).hexdigest()[:32]
            result = copy_fork(repo, archive, snapshot(repo), target_session, target_id)
            return {**result, "originalBase": manifest["base"]}
    _, target = managed(str(repo), target_id)
    with locked(directory), locked(target):
        if (target / "manifest.json").exists():
            value = load(target)
            if value.get("source") != [directory.name, params["slot"]]:
                raise ValueError("Handoff identity conflict")
        else:
            value = {
                "base": "conversation"
                if manifest["base"] == "conversation"
                else snapshot(path),
                "count": 1,
                "source": [directory.name, params["slot"]],
                "originalBase": manifest["base"],
                "baseBranch": manifest.get("baseBranch"),
                "targetBase": manifest.get("targetBase", manifest["base"]),
            }
            save(target / "manifest.json", value)
        destination = workspace(repo, target, 0, value["base"])
        return {
            "base": value["base"],
            "paths": [str(destination)],
            "originalBase": value["originalBase"],
            "baseBranch": value.get("baseBranch"),
        }


def prepare_runtime_workspace(cwd: str | None, runtime: str, *, git_enabled: bool = True) -> None:
    """Share only a managed conversation; other project permissions stay user-owned."""
    from connector.local.review_loop import require_reader_workspace
    if cwd and require_reader_workspace(cwd, runtime):
        return
    from connector.core.fork_profile import fork_enabled, share_runtime_path

    if (
        runtime not in {"codex", "claude", "dsh"}
        or not cwd
        or not fork_enabled()
        or os.environ.get("AA_FORK_RUNTIME_BROKER") != "1"
    ):
        return
    base = connector_data_dir(create=False)
    path = Path(cwd).absolute()
    try:
        parts = path.relative_to(base / "conversations").parts
    except ValueError:
        if not git_enabled:
            return
        try:
            _share_managed_git_workspace(path, runtime, share_runtime_path)
        except Exception as error:  # noqa: BLE001 - Git must never block Native session creation.
            from connector.logging import logger
            logger.warning("Git workspace access skipped; native session continues ({})", type(error).__name__)
        return
    _share_conversation(base, path, parts, runtime, share_runtime_path)


def _share_managed_git_workspace(path, runtime, share_runtime_path):
    # Only AA-created Git worktrees receive permissions; existing repositories stay user-owned.
    from connector.core.json_kv import JsonKeyValueStore
    from connector.local.project_git import managed as managed_project

    marker = path / ".git"
    if marker.is_symlink() or not marker.is_file():
        return
    common = (path / git(path, "rev-parse", "--git-common-dir").decode().strip()).resolve()
    if not managed_project(common.parent, JsonKeyValueStore.default(read_only=True)):
        return
    try:
        git_parts = path.relative_to(common / "aa-fork-worktrees").parts
    except ValueError:
        return
    if len(git_parts) != 2 or not ID.fullmatch(git_parts[0]) or git_parts[1] not in {"0", "1", "2"}:
        raise ValueError("Invalid managed Git workspace")
    for parent in (common / "aa-fork-worktrees", path.parent):
        share_runtime_path(parent, "--x", runtime=runtime)
    for entry in (path, *path.rglob("*")):
        if not entry.is_symlink() and not entry.is_junction() and entry.stat().st_uid == os.getuid():
            share_runtime_path(entry, "rwx" if entry.is_dir() else "rw-", runtime=runtime, inherit=entry.is_dir())


def _share_conversation(base, path, parts, runtime, share_runtime_path):
    if (
        len(parts) != 3
        or not re.fullmatch(r"[a-f0-9]{64}", parts[0])
        or not ID.fullmatch(parts[1])
        or parts[2] not in {"0", "1", "2"}
    ):
        raise ValueError("Invalid managed conversation directory")
    parents = list(reversed(path.relative_to(base).parents))
    # Traverse metadata directories without exposing their contents or native credentials.
    for parent in parents:
        share_runtime_path(base / parent, "--x", runtime=runtime)
    share_runtime_path(path, "rwx", runtime=runtime, inherit=True)


def current_branch(repo: Path) -> str | None:
    try:
        return git(repo, "symbolic-ref", "--quiet", "--short", "HEAD").decode().strip()
    except ValueError:
        return None


def merge(params: dict[str, Any]) -> dict[str, Any]:
    from connector.local.merge_winner import merge_winner
    return merge_winner(params)
