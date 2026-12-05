import json
import time

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from agent_server.infra.db import schema as db


class DeviceSystemRepositoryMixin:
    async def device_system(self, connector_id, payload=None):
        table = db.device_system_cache
        async with self._engine.begin() as conn:
            if payload is not None:
                await conn.execute(
                    insert(table)
                    .values(connector_id=connector_id, payload=json.dumps(payload))
                    .on_conflict_do_update(
                        index_elements=[table.c.connector_id],
                        set_={"payload": json.dumps(payload)},
                    )
                )
            value = (
                await conn.execute(
                    select(table.c.payload).where(table.c.connector_id == connector_id)
                )
            ).scalar_one_or_none()
        return json.loads(value) if value else None

    async def last_server_backup(self):
        async with self._engine.connect() as conn:
            row = (
                (
                    await conn.execute(
                        select(db.server_backups)
                        .order_by(db.server_backups.c.completed_at.desc())
                        .limit(1)
                    )
                )
                .mappings()
                .first()
            )
        return (
            {
                "id": row["id"],
                "completedAt": row["completed_at"],
                "sizeBytes": row["size_bytes"],
            }
            if row
            else None
        )

    async def pending_default_reviews(self):
        defaults, sessions, loops = db.session_ui_defaults, db.sessions, db.review_loops
        now = time.time()
        async with self._engine.begin() as conn:
            rows = (
                await conn.execute(
                    select(defaults.c.session_id, db.connectors.c.user_id)
                    .join(sessions, sessions.c.id == defaults.c.session_id)
                    .join(db.connectors, db.connectors.c.id == sessions.c.connector_id)
                    .where(
                        defaults.c.review_default.is_(True),
                        defaults.c.attempted_at < now - 300,
                        sessions.c.origin == "platform",
                        sessions.c.status == "idle",
                        sessions.c.takeover == 1,
                        sessions.c.archived == 0,
                        sessions.c.latest_turn_end_seq > 0,
                        ~select(loops.c.id)
                        .where(loops.c.session_id == sessions.c.id)
                        .exists(),
                    )
                    .limit(20)
                    .with_for_update(of=defaults, skip_locked=True)
                )
            ).all()
            for row in rows:
                await conn.execute(
                    update(defaults)
                    .where(defaults.c.session_id == row.session_id)
                    .values(attempted_at=now, error=None)
                )
        return [(r.session_id, r.user_id) for r in rows]

    async def review_default(self, session_id, error=None):
        table = db.session_ui_defaults
        async with self._engine.begin() as conn:
            if error is not None:
                await conn.execute(
                    update(table)
                    .where(table.c.session_id == session_id)
                    .values(error=error)
                )
            row = (
                (
                    await conn.execute(
                        select(table).where(table.c.session_id == session_id)
                    )
                )
                .mappings()
                .first()
            )
        return (
            {"enabled": row["review_default"], "error": row["error"]}
            if row
            else {"enabled": False, "error": None}
        )
