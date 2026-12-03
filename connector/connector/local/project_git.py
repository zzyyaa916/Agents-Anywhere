"""Consent-based Git archives, exclusively for folders initialized by this Connector."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import stat
import sys
import tempfile
from pathlib import Path

from connector.core.json_kv import JsonKeyValueStore
from connector.local.worktrees import git, locked, repository_root
from connector.logging import logger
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
id_ecdsa*
id_dsa*
.git-credentials
.pgpass
.kube/
.docker/config.json
service-account*.json
*.tfstate
*.tfstate.*
*.tfvars
.htpasswd
*.ppk
*.ovpn
.gnupg/
*.env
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


POSIX_PROTECTED_PREFIXES = ("/opt", "/srv", "/root")
WINDOWS_PROTECTED_PREFIXES = ("C:\\Windows",)
ICLOUD_SYNCED_HOME_FOLDERS = ("Desktop", "Documents")


def protected_prefixes(*, windows=None, platform=None, environ=None, home=None):
    """Path prefixes that are never initialized by default; the project and its children are protected."""
    windows = os.name == "nt" if windows is None else windows
    platform = sys.platform if platform is None else platform
    environ = os.environ if environ is None else environ
    prefixes = []
    if windows:
        prefixes.extend(WINDOWS_PROTECTED_PREFIXES)
        if environ.get("SystemRoot"):
            prefixes.append(environ["SystemRoot"])
    else:
        prefixes.extend(POSIX_PROTECTED_PREFIXES)
    if platform == "darwin":
        home = Path.home() if home is None else Path(home)
        cloud = home / "Library" / "Mobile Documents" / "com~apple~CloudDocs"
        # iCloud "Desktop & Documents" keeps these folders inside iCloud Drive; they are sync roots.
        for name in ICLOUD_SYNCED_HOME_FOLDERS:
            if (cloud / name).exists():
                prefixes.append(str(home / name))
                prefixes.append(str(home.resolve() / name))
    return prefixes


def under_prefix(path_text, prefix, *, windows):
    def normalize(value):
        value = value.replace("\\", "/") if windows else value
        value = value.rstrip("/") or "/"
        return value.casefold() if windows else value

    path_value, prefix_value = normalize(path_text), normalize(prefix)
    return path_value == prefix_value or path_value.startswith(prefix_value.rstrip("/") + "/")


def eligible(path):
    windows = os.name == "nt"
    if (
        path == Path(path.anchor)
        or str(path) in {"/tmp", "/var", "/home", "/Users", "/Volumes"}
        or path == Path.home().resolve()
        or path.is_relative_to(connector_data_dir(create=False).resolve())
        or any(under_prefix(str(path), prefix, windows=windows) for prefix in protected_prefixes())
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
    needs_baseline = repo is None and allowed and enabled(kv)
    if own:
        try:
            git(path, "rev-parse", "--verify", "HEAD")
        except ValueError:
            needs_baseline = True
        if not needs_baseline:
            records = git(path, "status", "--porcelain", "--untracked-files=all", "-z", env={"GIT_OPTIONAL_LOCKS": "0"}).split(b"\0")
            names, index = [], 0
            while index < len(records):
                record = records[index]
                if record:
                    names.append(os.fsdecode(record[3:]))
                    if record[:1] in {b"R", b"C"}:
                        index += 1  # skip the original path of a staged rename/copy
                index += 1
            needs_baseline = any(not sensitive(name) for name in names)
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
    # The initial preview hashes with SHA-1; a user default of SHA-256 must not change the tree.
    git(path, "init", "--template=", "--object-format=sha1")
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


def excluded_path(name, exclusions):
    return any(
        name == item.rstrip("/") or name.startswith(item.rstrip("/") + "/")
        for item in exclusions
    )


def sensitive(name):
    parts = Path(name).as_posix().casefold().split("/")
    rules = [
        rule.rstrip("/")
        for rule in IGNORE.splitlines()
        if rule and not rule.startswith("#")
    ]
    return any(
        fnmatch.fnmatchcase(part, rule) for part in parts for rule in rules
    ) or any(
        fnmatch.fnmatchcase("/".join(parts[index:]), rule)
        for index in range(len(parts))
        for rule in rules
    )


def head(path):
    try:
        return git(path, "rev-parse", "--verify", "HEAD").decode().strip()
    except ValueError:
        return None


def plan(path, kv, purpose, *, expected_tree=None):
    """All planning writes are confined to a disposable private temporary directory."""
    current = status(path, kv)
    initial = current["kind"] == "folder"
    if (
        not current["enabled"]
        or (initial and not current["eligible"])
        or (not initial and not current["managed"])
    ):
        raise ValueError(
            "只有安全普通目录及 AA 管理的仓库可存档；已有仓库请使用自己的 Git 流程"
        )
    base = None if initial else head(path)
    if purpose == "accepted" and base is None:
        raise ValueError("请先确认会话基线存档")
    ignore = path / ".gitignore"
    if (
        ignore.is_symlink()
        or ignore.is_junction()
        or (
            ignore.exists()
            and (not ignore.is_file() or ignore.stat().st_size > 1024 * 1024)
        )
    ):
        raise ValueError("Invalid ignore file or size exceeds 1 MiB")
    ignore_content = ignore.read_bytes() if ignore.exists() else b""
    if IGNORE.encode() not in ignore_content:
        ignore_content += (b"\n" if ignore_content else b"") + IGNORE.encode()
    with tempfile.TemporaryDirectory(prefix="aa-archive-preview-") as temp:
        directory = Path(temp)
        metadata = directory / "metadata"
        metadata.mkdir()
        object_format = (
            "sha1"
            if initial
            else git(path, "rev-parse", "--show-object-format").decode().strip()
        )
        git(
            metadata,
            "init",
            "--bare",
            "--template=",
            "--object-format=" + object_format,
        )
        args = ("--git-dir=" + str(metadata), "--work-tree=" + str(path))
        # File names are data: never pathspec magic (":(glob)", ":!") or wildcards ("*", "[ab]").
        env = {"GIT_INDEX_FILE": str(directory / "index"), "GIT_LITERAL_PATHSPECS": "1"}
        if not initial:
            env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = json.dumps(
                str(path / ".git" / "objects"), ensure_ascii=False
            )

        def command(*values, input=None):
            return git(path, *args, *values, env=env, input=input)

        command("read-tree", base if base else "--empty")
        defaults = directory / "exclusions"
        defaults.write_text(IGNORE, encoding="utf-8")
        flags = ("--exclude-standard", "--exclude-from=" + str(defaults), "-z")
        names = sorted(
            {
                os.fsdecode(name)
                for name in command("ls-files", "-co", *flags).split(b"\0")
                if name
            }
        )
        excluded = {
            os.fsdecode(name)
            for name in command("ls-files", "-oi", "--directory", *flags).split(b"\0")
            if name
        }
        excluded.update(
            os.fsdecode(name)
            for name in command("ls-files", "-ci", *flags).split(b"\0")
            if name and os.fsdecode(name) != ".gitignore"
        )
        if len(names) > MAX_FILES:
            raise ValueError("Archive exceeds 10000 files")
        selected, total = [], 0
        extra_ignored = set()
        for name in names:
            if name == ".gitignore":
                continue
            file = path / name
            if (
                sensitive(name)
                or excluded_path(name, excluded)
                or any(
                    part.is_symlink() or part.is_junction()
                    for part in (
                        file,
                        *(path / parent for parent in file.relative_to(path).parents),
                    )
                )
            ):
                excluded.add(name)
                continue
            try:
                info = file.lstat()
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE:
                excluded.add(name)
                extra_ignored.add(name)
                continue
            total += info.st_size
            selected.append(name)
        if total > MAX_TOTAL:
            raise ValueError("Archive exceeds 64 MiB")
        existing_lines = ignore_content.decode("utf-8").splitlines()
        for name in sorted(extra_ignored):
            if "\n" in name or "\r" in name:
                raise ValueError("Unsupported archive filename")
            escaped = "".join(
                "\\" + char if char in "\\*?[]#! " else char for char in name
            )
            line = "/" + escaped
            if line not in existing_lines:
                ignore_content += (line + "\n").encode()
        # Start empty and add only the approved paths. Nested negations cannot revive exclusions.
        command("read-tree", "--empty")
        for start in range(0, len(selected), 100):
            command("add", "--force", "--", *selected[start : start + 100])
        ignore_hash = (
            command("hash-object", "-w", "--stdin", input=ignore_content)
            .decode()
            .strip()
        )
        command(
            "update-index",
            "--add",
            "--cacheinfo",
            "100644," + ignore_hash + ",.gitignore",
        )
        tree = command("write-tree").decode().strip()
        entries = []
        total = 0
        for entry in command("ls-tree", "-rlz", tree).split(b"\0"):
            if not entry:
                continue
            header, raw_name = entry.split(b"\t", 1)
            mode, kind, _, size = header.split()
            name = os.fsdecode(raw_name)
            if excluded_path(name, excluded) or (
                name != ".gitignore" and sensitive(name)
            ):
                raise ValueError("Excluded path in final archive tree: " + name)
            if (
                kind != b"blob"
                or mode not in {b"100644", b"100755"}
                or int(size) > MAX_FILE
            ):
                raise ValueError("存档文件类型或大小已变化，请重新预览")
            total += int(size)
            entries.append((name, int(size)))
        # Assert every exclusion against the final tree, including excluded directory prefixes.
        for name in excluded:
            if any(excluded_path(file, [name]) for file, _ in entries):
                raise ValueError("Excluded path in final archive tree: " + name)
        if total > MAX_TOTAL or len(entries) > MAX_FILES:
            raise ValueError("Archive exceeds 64 MiB or 10000 files")
        raw = command(
            "diff",
            "--cached",
            "--name-status",
            "--no-renames",
            "-z",
            *([base] if base else []),
        ).split(b"\0")
        changes = {
            os.fsdecode(raw[index + 1]): raw[index].decode()
            for index in range(0, len(raw) - 1, 2)
        }
        files = [
            {"path": name, "status": changes.get(name, "="), "bytes": size}
            for name, size in entries
        ]
        files += [
            {"path": name, "status": "D", "bytes": 0}
            for name, change in changes.items()
            if change == "D"
        ]
        token = hashlib.sha256(
            json.dumps(
                [
                    str(path),
                    identity(path),
                    None if initial else identity(path / ".git"),
                    purpose,
                    base,
                    tree,
                    sorted(excluded),
                ]
            ).encode()
        ).hexdigest()
        if expected_tree is not None:
            if tree != expected_tree:
                raise ValueError("存档文件已变化，请重新预览并确认")
            for object_file in (metadata / "objects").glob("*/*"):
                target = (
                    path
                    / ".git/objects"
                    / object_file.relative_to(metadata / "objects")
                )
                if target.parent.is_symlink() or target.is_symlink():
                    raise ValueError("Invalid Git object directory")
                target.parent.mkdir(exist_ok=True)
                try:
                    with target.open("xb") as stream:
                        stream.write(object_file.read_bytes())
                except FileExistsError:
                    pass
        return {
            "files": files,
            "excluded": sorted(excluded),
            "purpose": purpose,
            "token": token,
            "tree": tree,
            "base": base,
            "ignore": ignore_content,
            "changed": bool(changes),
        }


def preview(path, kv, purpose):
    result = plan(path, kv, purpose)
    return {key: result[key] for key in ("files", "excluded", "purpose", "token")}


def archive(path, kv, params):
    last = (kv.get(key(path)) or {}).get("lastArchive")
    if (
        last
        and managed(path, kv)
        and last["token"] == params.get("token")
        and last["purpose"] == params["purpose"]
    ):
        return last["result"]
    original = plan(path, kv, params["purpose"])
    if original["token"] != params.get("token"):
        raise ValueError("存档文件已变化或未确认，请重新预览并确认")
    directory = connector_data_dir() / "project-git-locks" / key(path).split("/")[-1]
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with locked(directory):
        current = plan(path, kv, params["purpose"])
        if current["token"] != original["token"]:
            raise ValueError("存档文件已变化，请重新预览并确认")
        writer = JsonKeyValueStore(kv.path)
        ignore = path / ".gitignore"
        previous_ignore = ignore.read_bytes() if ignore.is_file() else None
        created = repository_root(path) is None
        try:
            if created:
                initialize(path, writer)
            ignore.write_bytes(current["ignore"])
            plan(path, writer, params["purpose"], expected_tree=current["tree"])
        except BaseException:
            _rollback(path, writer, created, previous_ignore)
            raise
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
                current["tree"],
                *(["-p", current["base"]] if current["base"] else []),
                "-m",
                "AA session " + params["purpose"],
                env=env,
            )
            .decode()
            .strip()
        )
        git(path, "update-ref", "HEAD", commit, current["base"] or "0" * len(commit))
        git(path, "read-tree", commit)
        result = {"commit": commit, "changed": current["changed"]}
        state = dict(writer.get(key(path)))
        state["lastArchive"] = {
            "token": params["token"],
            "purpose": params["purpose"],
            "result": result,
        }
        writer.set(key(path), state)
        return result


def _rollback(path, kv, created, previous_ignore):
    """Undo writes of a confirmed archive that failed before HEAD moved."""
    try:
        ignore = path / ".gitignore"
        if not ignore.is_symlink():
            if previous_ignore is None:
                ignore.unlink(missing_ok=True)
            else:
                ignore.write_bytes(previous_ignore)
        marker = path / ".git"
        state = kv.get(key(path)) or {}
        if (
            created
            and marker.is_dir()
            and not marker.is_symlink()
            and state.get("gitIdentity") == identity(marker)
            and head(path) is None
        ):
            from connector.server.history_cleanup import remove_tree

            remove_tree(marker)  # Only the metadata this call created; Windows read-only safe.
            kv.delete(key(path))
    except Exception as error:  # noqa: BLE001 - Report the original archive failure.
        logger.warning("Git archive rollback incomplete ({})", type(error).__name__)


def ordinary(root, *, enabled=False, reason=None):
    return {
        "kind": "folder",
        "root": root,
        "managed": False,
        "enabled": enabled,
        "eligible": False,
        "needsBaseline": enabled,
        "reason": reason,
    }


def readonly_store(kv=None):
    return (
        JsonKeyValueStore(kv.path, read_only=True)
        if kv is not None
        else JsonKeyValueStore.default(read_only=True)
    )


def ensure(root, kv=None, session_id=None):
    # A disabled switch does not even inspect the project path or allocate a KV lock.
    if os.environ.get("AA_PROJECT_AUTO_GIT", "1").lower() in {"0", "false", "off"}:
        return ordinary(root)
    try:
        store = readonly_store(kv)
        if not enabled(store):
            return ordinary(root)
        current = status(root_path(root), store)
        if current["needsBaseline"]:
            logger.info("Git baseline pending; session continues in ordinary mode")
            return {**current, "kind": "folder", "reason": "baseline_pending"}
        return current
    except Exception as error:  # noqa: BLE001 - Git must never block Native session creation.
        logger.warning(
            "Git check failed; session continues in ordinary mode ({})",
            type(error).__name__,
        )
        return ordinary(root, enabled=True, reason="git_check_failed")


def dispatch(action, params, *, kv=None):
    if action == "ensure":
        return ensure(params.get("root"), kv, params.get("sessionId"))
    store = readonly_store(kv)
    path = root_path(params["root"])
    if action == "status":
        return status(path, store)
    if params.get("purpose") not in {"baseline", "accepted"} and action in {
        "preview",
        "archive",
    }:
        raise ValueError("Invalid archive purpose")
    if action == "preview":
        return preview(path, store, params["purpose"])
    if action == "archive":
        return archive(path, store, params)
    if action == "settings":
        if type(params.get("enabled")) is not bool:
            raise ValueError("enabled must be a boolean")
        writer = JsonKeyValueStore(store.path)
        writer.set("project-git-enabled", {"enabled": params["enabled"]})
        return status(path, writer)
    if action == "initialize":
        current = status(path, store)
        if current["kind"] == "repository":
            return current
        if not current["eligible"]:
            raise ValueError("受保护的目录不能初始化")
        raise ValueError("请先预览并确认基线清单")
    raise ValueError("Unknown project Git action")
