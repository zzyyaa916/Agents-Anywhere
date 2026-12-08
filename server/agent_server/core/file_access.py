"""A-12 Server-side file channel authorization (first layer).

The Server decides *which* authorized root a request targets and rejects
anything that is not lexically beneath one of the session's active grants.
Comparison is per path component, never string prefix. Symlinks, junctions
and replaced roots are the Connector's job (handle-based resolution); the
Server never trusts a client-supplied root.

Paths are taken as already decoded by the client; they are not URL-decoded
again here (a literal '%' is a valid filename character).
"""

from __future__ import annotations

import ntpath
import posixpath
from dataclasses import dataclass

MAX_PATH_BYTES = 4096


class FileAccessDenied(PermissionError):
    code = "file_access_denied"


@dataclass(frozen=True, slots=True)
class AuthorizedPath:
    root: str
    path: str  # absolute, normalised, beneath root


def _flavour(windows: bool):
    return ntpath if windows else posixpath


def _parts(path: str, *, windows: bool) -> list[str]:
    mod = _flavour(windows)
    drive, rest = mod.splitdrive(path)
    sep = "\\" if windows else "/"
    if windows:
        rest = rest.replace("/", "\\")
    parts = [p for p in rest.split(sep) if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise FileAccessDenied("parent traversal is not allowed")
    head = drive.lower() if windows else ""
    return [head, *[(p.lower() if windows else p) for p in parts]]


def normalise_root(root: str, *, windows: bool) -> str:
    if not isinstance(root, str) or not root or "\x00" in root or len(root.encode()) > MAX_PATH_BYTES:
        raise FileAccessDenied("invalid root")
    mod = _flavour(windows)
    if not mod.isabs(root) or (windows and root.startswith(("\\\\?\\", "\\\\.\\"))):
        raise FileAccessDenied("root must be an absolute local path")
    _parts(root, windows=windows)
    return mod.normpath(root)


def authorize(grant_roots: list[str], requested: str, *, default_root: str | None,
              windows: bool = False) -> AuthorizedPath:
    if not isinstance(requested, str) or "\x00" in requested or len(requested.encode()) > MAX_PATH_BYTES:
        raise FileAccessDenied("invalid path")
    mod = _flavour(windows)
    if mod.isabs(requested):
        absolute = requested
    else:
        if default_root is None:
            raise FileAccessDenied("session working directory is not authorized")
        absolute = mod.join(default_root, requested)
    target = _parts(absolute, windows=windows)
    best: tuple[str, int] | None = None
    for root in grant_roots:
        root_parts = _parts(root, windows=windows)
        if target[: len(root_parts)] == root_parts and (best is None or len(root_parts) > best[1]):
            best = (root, len(root_parts))
    if best is None:
        raise FileAccessDenied("path is outside the authorized directories")
    return AuthorizedPath(root=best[0], path=mod.normpath(absolute))


def is_broad_root(root: str, *, windows: bool, home: str | None = None) -> bool:
    """Roots that warrant an explicit risk confirmation in the UI."""
    parts = _parts(root, windows=windows)
    if len(parts) <= 2:  # filesystem root, drive root, or a top-level directory like /home
        return True
    if len(parts) == 3 and parts[1] in ({"users"} if windows else {"home", "Users"}):
        return True  # a user's home directory
    return home is not None and _parts(home, windows=windows) == parts
