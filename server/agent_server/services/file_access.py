"""A-12 file channel gate shared by every file endpoint.

Server responsibilities: user/session/device ownership, active grants (read
from PG at every use, so revocation applies to the next request, token use and
transfer start), lexical containment, and Connector capability. The Connector
then enforces the same grants with handle-based resolution.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agent_server.core.file_access import FileAccessDenied, authorize

CAPABILITY = "fileAccessAuthorizationV1"


class FileAccessUnavailable(RuntimeError):
    """The Connector cannot guarantee authorized file access (old or unsupported)."""

    code = "file_access_unavailable"


@dataclass(frozen=True, slots=True)
class FileAccessDecision:
    session_id: str
    path: str
    policy: dict[str, Any]
    root: str = ""


async def connector_supports_file_access(manager, connector_id: str) -> bool:
    try:
        info = await manager.request(connector_id, "fs.accessInfo", {}, timeout=10)
    except Exception:  # noqa: BLE001 - unknown method on old Connectors => unsupported
        return False
    return isinstance(info, dict) and info.get(CAPABILITY) is True


async def gate(store, manager, *, user_id: str, connector_id: str, session_id: str | None,
               path: str, windows: bool) -> FileAccessDecision:
    if not session_id:
        raise FileAccessDenied("file access requires a session")
    try:
        session = await store.get_session(session_id, user_id=user_id)
    except KeyError:
        raise FileAccessDenied("session not found") from None
    if session.connectorId != connector_id:
        raise FileAccessDenied("session does not belong to this device")
    grants = await store.list_file_grants(session_id, user_id=user_id)
    roots = [g["root"] for g in grants if g["connectorId"] == connector_id]
    workdir = next((g["root"] for g in grants if g["kind"] == "workdir"), None)
    base = workdir or (roots[0] if roots else None)
    if base is not None and path not in ("", "."):
        # Reuse the established client path normalisation (e.g. "/C:/..." from
        # Markdown links, mixed separators); containment is decided afterwards.
        from agent_server.services.workspace import (
            WorkspaceServiceError,
            _looks_like_windows_path,
            resolve_workspace_path,
        )

        windows = windows or _looks_like_windows_path(base)
        try:
            path = resolve_workspace_path(base, path)
        except WorkspaceServiceError as exc:
            raise FileAccessDenied(str(exc)) from None
    authorized = authorize(roots, path, default_root=workdir, windows=windows)
    if not await connector_supports_file_access(manager, connector_id):
        raise FileAccessUnavailable("this Connector must be upgraded to use file access")
    return FileAccessDecision(
        session_id=session_id,
        path=authorized.path,
        root=authorized.root,
        policy={"version": 1, "grants": roots, "workdir": workdir},
    )
