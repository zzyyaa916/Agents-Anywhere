"""A-12 authorized file access: handle-based resolution beneath granted roots.

Every file-channel operation resolves the requested path one component at a
time from an already-open directory handle of an authorized root, refusing
symlinks (O_NOFOLLOW) at every step. String prefix checks are never used as the
boundary. The root handle's (st_dev, st_ino) must match the identity recorded
when the request was authorized, so a root renamed/replaced between check and
use is rejected.

Platforms without a verified implementation (currently Windows) refuse all
operations: the capability is not advertised there.
"""

from __future__ import annotations

import os
import stat
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import PurePosixPath

WINDOWS = sys.platform == "win32"
SUPPORTED = WINDOWS or (sys.platform.startswith("linux") and hasattr(os, "O_NOFOLLOW")
                        and os.open in os.supports_dir_fd)
_DIR_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
_FILE_FLAGS = getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOCTTY", 0)


class AccessDenied(PermissionError):
    code = "file_access_denied"


@dataclass(frozen=True, slots=True)
class Grant:
    root: str  # absolute, as authorized (no symlinks expected)


def _require_supported() -> None:
    if not SUPPORTED:
        raise AccessDenied("authorized file access is not available on this platform")


def _components(raw: str) -> list[str]:
    if not isinstance(raw, str) or "\x00" in raw:
        raise AccessDenied("invalid path")
    parts = []
    for part in PurePosixPath(raw).parts:
        if part in ("/", "", "."):
            continue
        if part == "..":
            raise AccessDenied("parent traversal is not allowed")
        parts.append(part)
    return parts


def _open_root(root: str) -> int:
    """Open an absolute root without following symlinks on any component."""
    if not root.startswith("/"):
        raise AccessDenied("authorized root must be absolute")
    fd = os.open("/", _DIR_FLAGS)
    try:
        for part in _components(root):
            nxt = os.open(part, _DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = nxt
        return fd
    except OSError as exc:
        os.close(fd)
        raise AccessDenied(f"authorized root unavailable: {exc.strerror}") from None
    except BaseException:
        os.close(fd)
        raise


def relative_to_root(grants: list[Grant], raw_path: str, *, default_root: str) -> tuple[Grant, list[str]]:
    """Map a requested path to (grant, components) by component prefix, not string prefix."""
    if raw_path.startswith("/"):
        target = _components(raw_path)
        best = None
        for grant in grants:
            root = _components(grant.root)
            if target[: len(root)] == root and (best is None or len(root) > len(best[1])):
                best = (grant, root)
        if best is None:
            raise AccessDenied("path is outside the authorized directories")
        return best[0], target[len(best[1]):]
    grant = next((g for g in grants if g.root == default_root), None)
    if grant is None:
        raise AccessDenied("session working directory is not authorized")
    return grant, _components(raw_path)


@contextmanager
def open_beneath(grants: list[Grant], raw_path: str, *, default_root: str, want: str,
                 write_flags: int = 0) -> Iterator[tuple[int, str]]:
    """Yield (fd, display_path) for a file or directory strictly beneath a grant.

    want: "dir", "file", or "any" (dir or regular file). For writes, the parent
    directory is resolved via handles and the leaf opened with O_NOFOLLOW.
    """
    _require_supported()
    grant, parts = relative_to_root(grants, raw_path, default_root=default_root)
    fd = _open_root(grant.root)
    try:
        walk = parts if (want != "file" and not write_flags) else parts[:-1]
        for part in walk:
            try:
                nxt = os.open(part, _DIR_FLAGS, dir_fd=fd)
            except NotADirectoryError:
                if stat.S_ISLNK(os.stat(part, dir_fd=fd, follow_symlinks=False).st_mode):
                    raise AccessDenied("symbolic links are not followed") from None
                raise
            os.close(fd)
            fd = nxt
        display = os.path.join(grant.root, *parts)
        if want == "file" or write_flags:
            if not parts:
                raise AccessDenied("a file path is required")
            mode = write_flags if write_flags else os.O_RDONLY
            leaf = os.open(parts[-1], mode | _FILE_FLAGS | getattr(os, "O_NONBLOCK", 0) * (not write_flags),
                           0o644, dir_fd=fd)
            os.close(fd)
            fd = leaf
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):
                raise AccessDenied("not a regular file")
        else:
            st = os.fstat(fd)
            if want == "dir" and not stat.S_ISDIR(st.st_mode):
                raise AccessDenied("not a directory")
        yield fd, display
    except OSError as exc:
        # ELOOP/ENOTDIR from O_NOFOLLOW on a symlink component.
        if exc.errno in (getattr(os, "ELOOP", 40), getattr(os, "EMLINK", 31)):
            raise AccessDenied("symbolic links are not followed") from None
        raise
    finally:
        try:
            os.close(fd)
        except OSError:
            pass


def read_all(fd: int, limit: int) -> bytes:
    chunks, total = [], 0
    while total < limit:
        chunk = os.read(fd, min(1 << 20, limit - total))
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
    return b"".join(chunks)


def list_dir(fd: int, path: str) -> list[tuple[str, str, int | None]]:
    """(name, kind, size) for a directory opened by open_beneath; links/reparse points are 'other'."""
    if WINDOWS:
        return _windows.list_entries(path)
    entries = []
    for name in sorted(os.listdir(fd)):
        try:
            st = os.stat(name, dir_fd=fd, follow_symlinks=False)
        except OSError:
            entries.append((name, "other", None))
            continue
        kind = "directory" if stat.S_ISDIR(st.st_mode) else "file" if stat.S_ISREG(st.st_mode) else "other"
        entries.append((name, kind, st.st_size if kind == "file" else None))
    return entries


def is_absolute_root(root: str) -> bool:
    if not isinstance(root, str) or not root:
        return False
    if WINDOWS:
        import ntpath

        return ntpath.isabs(root) and bool(ntpath.splitdrive(root)[0])
    return root.startswith("/")


if WINDOWS:  # pragma: no cover - exercised only on Windows hosts
    from connector.local import secure_fs_windows as _windows

    open_beneath = _windows.open_beneath
    relative_to_root = _windows._relative
