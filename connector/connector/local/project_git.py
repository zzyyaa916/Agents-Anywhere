"""Consent-based Git archives, exclusively for folders initialized by this Connector."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path

from connector.core.json_kv import JsonKeyValueStore
from connector.local.worktrees import git, locked, repository_root
from connector.paths import connector_data_dir

MAX_FILE = 10 * 1024 * 1024
MAX_TOTAL = 64 * 1024 * 1024
MAX_FILES = 10_000
IGNORE = """# Agents Anywhere: source archives only
.env
.env.*
*.pem
*.key
*.p12
*.pfx
*.keystore
*.jks
id_rsa*
id_ed25519*
credentials*
secrets*
.npmrc
.pypirc
.netrc
.ssh/
.aws/
.azure/
.gcloud/
.claude/
.codex/
.dsh/
.agents-anywhere/
node_modules/
.venv/
venv/
__pycache__/
.cache/
.next/
build/
dist/
.gradle/
.DS_Store
*.db
*.sqlite*
*.log
*.zip
*.tar
*.gz
*.7z
*.mp4
*.mov
*.mkv
*.avi
*.mp3
*.wav
*.flac
*.iso
*.dmg
*.exe
*.dll
*.bin
*.psd
*.raw
*.heic
"""
BLOCKED = {
    "onedrive",
    "dropbox",
    "google drive",
    "googledrive",
    "icloud drive",
    "mobile documents",
    "cloudstorage",
    "synologydrive",
    "syncthing",
    "appdata",
    "application support",
    "library",
    ".config",
    ".cache",
    ".npm",
    ".gradle",
    ".venv",
    "venv",
    "programdata",
    "program files",
    "com~apple~clouddocs",
    ".local",
    ".ssh",
    ".aws",
    ".codex",
    ".claude",
    ".dsh",
    "node_modules",
    "pictures",
    "photos",
    "videos",
    "movies",
    "music",
    "照片",
    "视频",
    "音乐",
}


def root_path(value):
    if not isinstance(value, str) or not value or "\0" in value:
        raise ValueError("invalid_project_git_path")
    path = Path(value).expanduser()
    if (
        not path.is_absolute()
        or ".." in path.parts
        or path.is_symlink()
        or path.is_junction()
    ):
        raise ValueError("invalid_project_git_path")
    path = path.resolve(strict=True)
    if not path.is_dir():
        raise ValueError("Select a project directory")
    return path


def eligible(path):
    if (
        path == Path(path.anchor)
        or str(path) in {"/tmp", "/var", "/home", "/Users", "/Volumes"}
        or path == Path.home().resolve()
        or path.is_relative_to(connector_data_dir().resolve())
    ):
        return False, "protected_directory"
    if os.name != "nt" and path.parts[1] in {
        "etc",
        "usr",
        "bin",
        "sbin",
        "boot",
        "dev",
        "proc",
        "sys",
    }:
        return False, "protected_directory"
    if any(
        part.casefold() in BLOCKED or part.casefold().startswith("onedrive")
        for part in path.parts
    ):
        return False, "sync_media_or_application_directory"
    if (
        any(
            (parent / marker).exists()
            for parent in (path, *path.parents)
            for marker in (".stfolder", ".dropbox")
        )
        or (path / ".git").exists()
    ):
        return False, "existing_directory_metadata"
    media_count, file_count, media_bytes = 0, 0, 0
    for index, entry in enumerate(path.iterdir()):
        if index >= 256:
            break
        if entry.is_file() and not entry.is_symlink():
            file_count += 1
            if entry.suffix.casefold() in {
                ".mp4",
                ".mov",
                ".mkv",
                ".avi",
                ".mp3",
                ".wav",
                ".flac",
                ".raw",
                ".psd",
                ".heic",
            }:
                media_count += 1
                media_bytes += entry.stat().st_size
    if (
        media_count
        and media_count * 2 >= file_count
        and (media_bytes > MAX_FILE or media_count >= 16)
    ):
        return False, "large_media_directory"
    return True, None


def key(path):
    return "project-git/" + hashlib.sha256(os.fsencode(path)).hexdigest()


def identity(path):
    info = path.stat()
    return [info.st_dev, info.st_ino]


def managed(path, kv):
    value = kv.get(key(path))
    if not value:
        return False
    marker = path / ".git"
    if marker.is_symlink() or not marker.is_dir():
        return False
    return value.get("identity") == identity(path) and value.get(
        "gitIdentity"
    ) == identity(marker)


def enabled(kv):
    return os.environ.get("AA_PROJECT_AUTO_GIT", "1").lower() not in {
        "0",
        "false",
        "off",
    } and (kv.get("project-git-enabled") or {}).get("enabled", True)


def status(path, kv):
    repo = repository_root(path)
    own = repo == path and managed(path, kv)
    allowed, reason = eligible(path) if repo is None else (False, "existing_repository")
    needs_baseline = False
    if own:
        try:
            git(path, "rev-parse", "--verify", "HEAD")
        except ValueError:
            needs_baseline = True
        if not needs_baseline:
            needs_baseline = bool(git(path, "status", "--porcelain"))
    return {
        "kind": "repository" if repo else "folder",
        "managed": own,
        "enabled": enabled(kv),
        "eligible": allowed,
        "reason": reason,
        "root": str(repo or path),
        "needsBaseline": needs_baseline,
    }


def initialize(path, kv):
    current = status(path, kv)
    if current["kind"] == "repository":
        return current  # Never init/configure/commit an existing repository.
    if not current["enabled"] or not current["eligible"]:
        raise ValueError("项目默认 Git 化已关闭或目录受保护：" + str(current["reason"]))
    # Respect existing ignore files in ordinary folders; append protective defaults after init.
    ignore = path / ".gitignore"
    if ignore.is_symlink() or (ignore.exists() and not ignore.is_file()):
        raise ValueError("Invalid ignore file")
    if ignore.exists() and ignore.stat().st_size > 1024 * 1024:
        raise ValueError("Ignore file exceeds 1 MiB")
    previous = ignore.read_bytes() if ignore.exists() else b""
    (path / ".git").mkdir(
        mode=0o700
    )  # Atomic reservation: never reinitialize another repository.
    git(path, "init", "--template=")
    ignore.write_bytes(previous + (b"\n" if previous else b"") + IGNORE.encode())
    from connector.core.fork_profile import fork_enabled, share_runtime_path

    if fork_enabled() and os.environ.get("AA_FORK_RUNTIME_BROKER") == "1":
        for runtime in ("codex", "claude", "dsh"):
            for item in (path / ".git", *(path / ".git").rglob("*")):
                share_runtime_path(
                    item,
                    "rwx" if item.is_dir() else "rw-",
                    runtime=runtime,
                    inherit=item.is_dir(),
                )
    kv.set(
        key(path), {"identity": identity(path), "gitIdentity": identity(path / ".git")}
    )
    return status(path, kv)


def candidates(path):
    entries = git(path, "ls-files", "-co", "--exclude-standard", "-z").split(b"\0")
    names = sorted({os.fsdecode(name) for name in entries if name})
    if len(names) > MAX_FILES:
        raise ValueError(
            "Archive exceeds 10000 files; choose a smaller source directory"
        )
    ignore = path / ".gitignore"
    if (
        ignore.is_symlink()
        or not ignore.is_file()
        or ignore.stat().st_size > 1024 * 1024
    ):
        raise ValueError("Invalid ignore file or size exceeds 1 MiB")
    tracked_ignored = {
        os.fsdecode(name)
        for name in git(path, "ls-files", "-ci", "--exclude-standard", "-z").split(
            b"\0"
        )
        if name and os.fsdecode(name) != ".gitignore"
    }
    total, excluded = 0, sorted(tracked_ignored)
    rules = [
        rule.rstrip("/")
        for rule in IGNORE.splitlines()
        if rule and not rule.startswith("#")
    ]
    previous_ignore = ignore.read_text(encoding="utf-8")
    for name in names:
        if name in tracked_ignored:
            continue
        if any(
            fnmatch.fnmatchcase(part.casefold(), rule)
            for part in Path(name).parts
            for rule in rules
        ):
            excluded.append(name)
            continue
        file = path / name
        # Refuse symlink ancestors as well as symlink files.
        if any(
            p.is_symlink() or p.is_junction()
            for p in (file, *(path / p for p in file.relative_to(path).parents))
        ):
            excluded.append(name)
            continue
        try:
            info = file.lstat()
        except FileNotFoundError:
            continue
        if (
            stat.S_ISLNK(info.st_mode)
            or not stat.S_ISREG(info.st_mode)
            or info.st_size > MAX_FILE
        ):
            excluded.append(name)
        else:
            total += info.st_size
    if total > MAX_TOTAL:
        raise ValueError(
            "Archive exceeds 64 MiB; exclude generated data before archiving"
        )
    if excluded:
        # Only Connector-created repositories reach this function.
        with (path / ".gitignore").open("a", encoding="utf-8") as stream:
            for name in excluded:
                # Ignore syntax uses escaping, never allow a filename to inject a rule.
                escaped = "".join("\\" + c if c in "\\*?[]#! " else c for c in name)
                if "\n" in name or "\r" in name:
                    raise ValueError("Unsupported archive filename")
                line = "/" + escaped
                if line not in previous_ignore.splitlines():
                    stream.write(line + "\n")
    return excluded


def head(path):
    try:
        return git(path, "rev-parse", "--verify", "HEAD").decode().strip()
    except ValueError:
        return None


def build_tree(path, excluded, *, expected_tree=None):
    with tempfile.TemporaryDirectory(prefix="aa-archive-index-") as temp:
        objects = Path(temp) / "objects"
        objects.mkdir()
        env = {
            "GIT_INDEX_FILE": str(Path(temp) / "index"),
            "GIT_OBJECT_DIRECTORY": str(objects),
            "GIT_ALTERNATE_OBJECT_DIRECTORIES": json.dumps(
                str(path / ".git" / "objects"), ensure_ascii=False
            ),
        }

        base = head(path)
        git(path, "read-tree", base if base else "--empty", env=env)
        for name in excluded:
            git(path, "update-index", "--force-remove", "--", name, env=env)
        git(path, "add", "-A", "--", ".", env=env)
        git(path, "add", "--force", "--", ".gitignore", env=env)
        tree = git(path, "write-tree", env=env).decode().strip()
        total, count = 0, 0
        for entry in git(path, "ls-tree", "-rlz", tree, env=env).split(b"\0"):
            if not entry:
                continue
            mode, kind, _, size = entry.split(b"\t", 1)[0].split()
            if (
                kind != b"blob"
                or mode not in {b"100644", b"100755"}
                or int(size) > MAX_FILE
            ):
                raise ValueError("存档文件类型或大小已变化，请重新预览")
            total += int(size)
            count += 1
        if total > MAX_TOTAL or count > MAX_FILES:
            raise ValueError(
                "Archive exceeds 64 MiB or 10000 files; choose a smaller source directory"
            )
        raw = git(
            path,
            "diff",
            "--cached",
            "--name-status",
            "--no-renames",
            "-z",
            *([base] if base else []),
            env=env,
        ).split(b"\0")
        files = []
        for index in range(0, len(raw) - 1, 2):
            name = os.fsdecode(raw[index + 1])
            file = path / name
            files.append(
                {
                    "path": name,
                    "status": raw[index].decode(),
                    "bytes": file.stat().st_size if file.is_file() else 0,
                }
            )
        if expected_tree is not None:
            if tree != expected_tree:
                raise ValueError("存档文件已变化，请重新预览并确认")
            # Previews keep blobs in temporary storage; only confirmed bytes enter the repository.
            for object_file in objects.glob("*/*"):
                target = path / ".git" / "objects" / object_file.relative_to(objects)
                if target.parent.is_symlink() or target.is_symlink():
                    raise ValueError("Invalid Git object directory")
                target.parent.mkdir(exist_ok=True)
                try:
                    with target.open("xb") as stream:
                        stream.write(object_file.read_bytes())
                except FileExistsError:
                    pass
        return base, tree, files


def preview(path, kv, purpose):
    current = status(path, kv)
    if current["kind"] == "folder":
        initialize(path, kv)
    if not enabled(kv) or not managed(path, kv):
        raise ValueError(
            "只有 AA 新建且启用存档的仓库可自动存档；已有仓库请使用自己的 Git 流程"
        )
    if purpose == "accepted" and head(path) is None:
        raise ValueError("请先确认会话基线存档")
    excluded = candidates(path)
    base, tree, files = build_tree(path, excluded)
    token = hashlib.sha256(
        json.dumps(
            [str(path), identity(path / ".git"), purpose, base, tree, enabled(kv)]
        ).encode()
    ).hexdigest()
    kv.set(
        key(path) + "/preview",
        {"token": token, "purpose": purpose, "head": base, "tree": tree},
    )
    return {"files": files, "excluded": excluded, "purpose": purpose, "token": token}


def archive(path, kv, params):
    last = (kv.get(key(path)) or {}).get("lastArchive")
    if (
        last
        and managed(path, kv)
        and last["token"] == params.get("token")
        and last["purpose"] == params["purpose"]
    ):
        return last["result"]
    old = kv.get(key(path) + "/preview")
    if (
        not old
        or old["purpose"] != params["purpose"]
        or old["token"] != params.get("token")
    ):
        raise ValueError("请先展示存档清单并确认")
    current = preview(path, kv, params["purpose"])
    if current["token"] != old["token"]:
        raise ValueError("存档文件已变化，请重新预览并确认")
    build_tree(path, current["excluded"], expected_tree=old["tree"])
    env = {
        "GIT_AUTHOR_NAME": "Agents Anywhere",
        "GIT_AUTHOR_EMAIL": "archive@localhost",
        "GIT_COMMITTER_NAME": "Agents Anywhere",
        "GIT_COMMITTER_EMAIL": "archive@localhost",
    }
    commit = (
        git(
            path,
            "commit-tree",
            old["tree"],
            *(["-p", old["head"]] if old["head"] else []),
            "-m",
            "AA session " + params["purpose"],
            env=env,
        )
        .decode()
        .strip()
    )
    # Compare-and-swap protects against an external Git process moving HEAD.
    git(path, "update-ref", "HEAD", commit, old["head"] or "0" * len(commit))
    git(
        path, "read-tree", commit
    )  # Synchronize the index; never overwrite working files.
    state = dict(kv.get(key(path)))
    state["preparedBaseline"] = commit if params["purpose"] == "baseline" else None
    state["lastArchive"] = {
        "token": params["token"],
        "purpose": params["purpose"],
        "result": {"commit": commit, "changed": bool(current["files"])},
    }
    kv.set(key(path), state)
    kv.delete(key(path) + "/preview")
    return {"commit": commit, "changed": bool(current["files"])}


def ensure(path, kv, session_id=None):
    current = status(path, kv)
    if current["kind"] == "folder" and current["enabled"] and current["eligible"]:
        current = initialize(path, kv)
    session_key = None
    if session_id is not None:
        if not isinstance(session_id, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{1,160}", session_id
        ):
            raise ValueError("Invalid archive session identity")
        session_key = "project-git-session/" + session_id
        previous = kv.get(session_key)
        if previous:
            if (
                not current["managed"]
                or previous["root"] != str(path)
                or previous["identity"] != identity(path)
            ):
                raise ValueError("Archive session identity conflict")
            return {**current, "baselineCommit": previous["baselineCommit"]}
    if current["managed"] and current["enabled"] and current["needsBaseline"]:
        raise ValueError("会话开始前请预览并确认 Git 基线存档清单")
    if current["managed"] and current["enabled"] and session_key:
        state = dict(kv.get(key(path)))
        baseline = head(path)
        message = "AA session baseline " + session_id
        subject = git(path, "log", "-1", "--format=%s").decode().strip()
        if state.get("preparedBaseline") != baseline and subject != message:
            # A clean new session gets its own baseline point, never a per-turn commit.
            env = {
                "GIT_AUTHOR_NAME": "Agents Anywhere",
                "GIT_AUTHOR_EMAIL": "archive@localhost",
                "GIT_COMMITTER_NAME": "Agents Anywhere",
                "GIT_COMMITTER_EMAIL": "archive@localhost",
            }
            tree = git(path, "rev-parse", "HEAD^{tree}").decode().strip()
            commit = (
                git(
                    path,
                    "commit-tree",
                    tree,
                    "-p",
                    baseline,
                    "-m",
                    message,
                    env=env,
                )
                .decode()
                .strip()
            )
            git(path, "update-ref", "HEAD", commit, baseline)
            baseline = commit
        kv.set(
            session_key,
            {"root": str(path), "identity": identity(path), "baselineCommit": baseline},
        )
        state["preparedBaseline"] = None
        kv.set(key(path), state)
        return {**current, "baselineCommit": baseline}
    return current


def dispatch(action, params, *, kv=None):
    path = root_path(params["root"])
    repository_root(path)  # Fail inaccessible metadata before creating local state.
    kv = kv if kv is not None else JsonKeyValueStore.default()
    directory = connector_data_dir() / "project-git-locks" / key(path).split("/")[-1]
    for parent in (directory.parent, directory):
        if parent.is_symlink():
            raise ValueError("Invalid project Git lock")
        parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with locked(directory):
        if action == "status":
            return status(path, kv)
        if action == "settings":
            if type(params.get("enabled")) is not bool:
                raise ValueError("enabled must be a boolean")
            kv.set("project-git-enabled", {"enabled": params["enabled"]})
            return status(path, kv)
        if action == "initialize":
            return initialize(path, kv)
        if action == "ensure":
            return ensure(path, kv, params.get("sessionId"))
        if params.get("purpose") not in {"baseline", "accepted"}:
            raise ValueError("Invalid archive purpose")
        if action == "preview":
            return preview(path, kv, params["purpose"])
        if action == "archive":
            return archive(path, kv, params)
        raise ValueError("Unknown project Git action")
