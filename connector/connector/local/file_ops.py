from __future__ import annotations

import hashlib
import mimetypes
import os
from typing import IO, Any

from connector.local import secure_fs
from connector.local.common import (
    MAX_DIR_ENTRIES,
    MAX_READ_TEXT_BYTES,
    StaleFileError,
    encoding,
    required_string,
    required_text,
)
from connector.local.secure_fs import AccessDenied, Grant

# A-12: every file-channel operation must carry the Server-issued grant set.
# Requests without it (older Servers, forged direct RPC without a policy) are
# refused rather than falling back to unbounded path resolution.
FILE_ACCESS_VERSION = 1
MAX_DOWNLOAD_BYTES = 512 * 1024 * 1024


def _policy(params: dict[str, Any]) -> tuple[list[Grant], str | None]:
    policy = params.get("fileAccess")
    if not isinstance(policy, dict) or policy.get("version") != FILE_ACCESS_VERSION:
        raise AccessDenied("file access authorization is required")
    roots = policy.get("grants")
    workdir = policy.get("workdir")
    if not isinstance(roots, list) or not all(secure_fs.is_absolute_root(r) for r in roots):
        raise AccessDenied("invalid file access grants")
    if workdir is not None and workdir not in roots:
        raise AccessDenied("working directory is not an authorized root")
    return [Grant(r) for r in roots], workdir


def _default(workdir: str | None) -> str:
    return workdir or "\x00no-workdir"


class FileOps:
    async def prepare_download(self, params: dict[str, Any]) -> dict[str, Any]:
        grants, workdir = _policy(params)
        raw = required_string(params, "path")
        with secure_fs.open_beneath(grants, raw, default_root=_default(workdir), want="file") as (fd, display):
            size = os.fstat(fd).st_size
            if size > MAX_DOWNLOAD_BYTES:
                raise ValueError("file is too large to download")
            data = secure_fs.read_all(fd, MAX_DOWNLOAD_BYTES)
        name = os.path.basename(display)
        return {
            "path": display,
            "name": name,
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "mediaType": mimetypes.guess_type(name)[0] or "application/octet-stream",
        }

    def open_prepared_download(self, params: dict[str, Any]) -> IO[bytes]:
        """Open the authorized file once; the upload streams from this handle."""
        grants, workdir = _policy(params)
        raw = required_string(params, "path")
        with secure_fs.open_beneath(grants, raw, default_root=_default(workdir), want="file") as (fd, _):
            return os.fdopen(os.dup(fd), "rb")

    async def write_file(self, params: dict[str, Any]) -> dict[str, Any]:
        grants, workdir = _policy(params)
        raw = required_string(params, "path")
        content_encoding = encoding(params)
        content = required_text(params, "content")
        if_match = params.get("ifMatch")
        if if_match is not None and not isinstance(if_match, str):
            raise ValueError("ifMatch must be a sha256 hex string")
        data = content.encode(content_encoding)
        default = _default(workdir)
        try:
            ctx = secure_fs.open_beneath(grants, raw, default_root=default, want="file", write_flags=os.O_RDWR)
            fd_ctx = ctx.__enter__()
            existed = True
        except FileNotFoundError:
            if if_match:
                raise StaleFileError(f"file disappeared (expected sha256={if_match})") from None
            ctx = secure_fs.open_beneath(grants, raw, default_root=default, want="file",
                                         write_flags=os.O_RDWR | os.O_CREAT | os.O_EXCL)
            fd_ctx = ctx.__enter__()
            existed = False
        try:
            fd, display = fd_ctx
            if existed and if_match:
                current_hash = hashlib.sha256(secure_fs.read_all(fd, MAX_DOWNLOAD_BYTES)).hexdigest()
                if current_hash != if_match:
                    raise StaleFileError(
                        f"file changed on disk (expected sha256={if_match}, found sha256={current_hash})"
                    )
            os.lseek(fd, 0, os.SEEK_SET)
            os.ftruncate(fd, 0)
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
        except BaseException as exc:
            ctx.__exit__(type(exc), exc, exc.__traceback__)
            raise
        ctx.__exit__(None, None, None)
        return {
            "path": display,
            "encoding": "utf8",
            "bytesWritten": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }

    async def read_text(self, params: dict[str, Any]) -> dict[str, Any]:
        grants, workdir = _policy(params)
        raw = required_string(params, "path")
        raw_max = params.get("maxBytes", 1_048_576)
        if not isinstance(raw_max, int):
            raise ValueError("maxBytes must be an integer")
        max_bytes = min(max(raw_max, 1), MAX_READ_TEXT_BYTES)
        with secure_fs.open_beneath(grants, raw, default_root=_default(workdir), want="file") as (fd, display):
            size = os.fstat(fd).st_size
            digest = hashlib.sha256()
            clipped = b""
            while True:
                chunk = os.read(fd, 1 << 20)
                if not chunk:
                    break
                digest.update(chunk)
                if len(clipped) < max_bytes:
                    clipped += chunk[: max_bytes - len(clipped)]
        truncated = size > max_bytes
        binary = b"\x00" in clipped
        content = "" if binary else clipped.decode("utf-8", errors="replace")
        return {
            "path": display,
            "name": os.path.basename(display),
            "size": size,
            "sha256": digest.hexdigest(),
            "encoding": "utf8",
            "content": content,
            "truncated": truncated,
            "binary": binary,
        }

    async def read_dir(self, params: dict[str, Any]) -> dict[str, Any]:
        grants, workdir = _policy(params)
        raw = params.get("path")
        if raw is None or raw == "":
            if workdir is None:
                raise AccessDenied("session working directory is not authorized")
            raw = workdir
        if not isinstance(raw, str):
            raise ValueError("path must be a string")  # noqa: TRY004 - maps to invalid params
        default = _default(workdir)
        target_type, display = "directory", None
        try:
            with secure_fs.open_beneath(grants, raw, default_root=default, want="any") as (fd, display):
                pass
        except NotADirectoryError:
            target_type = "file"
        except FileNotFoundError:
            target_type = "missing"
        if target_type == "file":
            # Distinguish a regular file from a symlink/other: only regular files are shown as files.
            with secure_fs.open_beneath(grants, raw, default_root=default, want="file") as (_fd, display):
                pass
        grant, parts = secure_fs.relative_to_root(grants, raw, default_root=default)
        target_display = display or os.path.join(grant.root, *parts)
        # Nearest existing directory beneath the same grant (never above its root).
        listing = parts if target_type == "directory" else parts[:-1]
        while True:
            try:
                with secure_fs.open_beneath(grants, os.path.join(grant.root, *listing), default_root=default,
                                            want="dir") as (fd, path):
                    listing_entries = secure_fs.list_dir(fd, path)
                    names = [name for name, _, _ in listing_entries]
                    by_name = {name: (kind, size) for name, kind, size in listing_entries}
                    visible = names[:MAX_DIR_ENTRIES]
                    target_name = parts[-1] if parts and target_type == "file" and listing == parts[:-1] else None
                    if target_name and target_name in names and target_name not in visible and visible:
                        visible[-1] = target_name
                    entries: list[dict[str, Any]] = [
                        {"name": name, "path": os.path.join(path, name), "type": by_name[name][0],
                         "size": by_name[name][1]}
                        for name in visible
                    ]
                break
            except (FileNotFoundError, NotADirectoryError):
                if not listing:
                    raise
                listing = listing[:-1]
        return {
            "path": path,
            "entries": entries,
            "truncated": len(names) > MAX_DIR_ENTRIES,
            "targetPath": target_display,
            "targetType": target_type,
        }


def list_directories(params: dict[str, Any]) -> dict[str, Any]:
    """Workspace picker: subdirectory names only (no files, no contents, no links).

    Used to choose a working directory before a session exists. It never reads
    or writes file data and never follows symbolic links.
    """
    raw = params.get("path")
    if raw == "" and secure_fs.WINDOWS:
        drives = [{"name": f"{letter}:", "path": f"{letter}:\\", "type": "directory", "size": None}
                  for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if os.path.isdir(f"{letter}:\\")]
        return {"path": "", "entries": drives, "truncated": False, "targetPath": "", "targetType": "directory"}
    if raw in (None, "", "~"):
        raw = os.path.expanduser("~")
    if not secure_fs.is_absolute_root(raw) or "\x00" in raw:
        raise AccessDenied("an absolute directory path is required")
    if not secure_fs.SUPPORTED:
        raise AccessDenied("directory listing is not available on this platform")
    if secure_fs.WINDOWS:
        import ntpath

        boundary = ntpath.splitdrive(raw)[0] + "\\"  # drive or UNC share root
    else:
        boundary = "/"
    with secure_fs.open_beneath([Grant(boundary)], raw, default_root=boundary, want="dir") as (fd, path):
        dirs = [{"name": name, "path": os.path.join(path, name), "type": "directory", "size": None}
                for name, kind, _ in secure_fs.list_dir(fd, path) if kind == "directory"]
    return {"path": path, "entries": dirs[:MAX_DIR_ENTRIES], "truncated": len(dirs) > MAX_DIR_ENTRIES,
            "targetPath": path, "targetType": "directory"}
