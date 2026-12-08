"""A-12 per-session file access grants.

Grants are bound to (user, connector, session) and cascade on deletion of any
of them. Only explicit user actions through the grants API create them; file
contents, AI output, Markdown links and inventory sync never do.
"""

from __future__ import annotations

import secrets

from sqlalchemy import and_, insert, select, update

from agent_server.core.utc import utc_now
from agent_server.infra.db.schema import connectors, session_file_grants, sessions

MAX_GRANTS_PER_SESSION = 64


class FileGrantRepositoryMixin:
    async def list_file_grants(self, session_id: str, *, user_id: str) -> list[dict]:
        async with self._engine.connect() as conn:
            rows = (await conn.execute(
                select(session_file_grants)
                .join(sessions, sessions.c.id == session_file_grants.c.session_id)
                .join(connectors, connectors.c.id == session_file_grants.c.connector_id)
                .where(session_file_grants.c.session_id == session_id,
                       session_file_grants.c.user_id == user_id,
                       session_file_grants.c.revoked_at.is_(None),
                       sessions.c.connector_id == session_file_grants.c.connector_id,
                       connectors.c.user_id == user_id, connectors.c.revoked == 0)
                .order_by(session_file_grants.c.created_at)
            )).mappings().all()
        return [{"id": r["id"], "root": r["root"], "kind": r["kind"], "createdAt": r["created_at"],
                 "connectorId": r["connector_id"], "sessionId": r["session_id"]} for r in rows]

    async def grant_file_root(self, session_id: str, *, user_id: str, root: str, kind: str) -> dict:
        async with self._engine.begin() as conn:
            owner = (await conn.execute(
                select(sessions.c.connector_id)
                .join(connectors, connectors.c.id == sessions.c.connector_id)
                .where(sessions.c.id == session_id, connectors.c.user_id == user_id,
                       connectors.c.revoked == 0)
                .with_for_update(of=sessions)
            )).first()
            if owner is None:
                raise KeyError(session_id)
            active = (await conn.execute(
                select(session_file_grants.c.id, session_file_grants.c.root, session_file_grants.c.kind)
                .where(session_file_grants.c.session_id == session_id,
                       session_file_grants.c.revoked_at.is_(None))
            )).all()
            for grant_id, existing_root, existing_kind in active:
                if existing_root == root:
                    return {"id": grant_id, "root": root, "kind": existing_kind}
            if len(active) >= MAX_GRANTS_PER_SESSION:
                raise ValueError("too many file grants for this session")
            grant_id = "fg_" + secrets.token_urlsafe(16)
            await conn.execute(insert(session_file_grants).values(
                id=grant_id, user_id=user_id, connector_id=owner[0], session_id=session_id,
                root=root, kind=kind, created_at=utc_now(), revoked_at=None))
            return {"id": grant_id, "root": root, "kind": kind}

    async def revoke_file_grant(self, session_id: str, grant_id: str, *, user_id: str) -> bool:
        async with self._engine.begin() as conn:
            result = await conn.execute(
                update(session_file_grants)
                .where(and_(session_file_grants.c.id == grant_id,
                            session_file_grants.c.session_id == session_id,
                            session_file_grants.c.user_id == user_id,
                            session_file_grants.c.revoked_at.is_(None)))
                .values(revoked_at=utc_now()))
            return result.rowcount == 1
