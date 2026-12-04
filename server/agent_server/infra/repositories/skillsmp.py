from contextlib import asynccontextmanager

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from agent_server.infra.db import schema as db


class SkillsMpCacheRepositoryMixin:
    @asynccontextmanager
    async def skillsmp_cache_lock(self, key):
        # One transaction serializes misses across workers without exhausting the pool.
        async with self._engine.begin() as conn:
            await conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                {"key": key},
            )
            yield conn

    async def skillsmp_cache_get(self, key, *, connection):
        row = (
            (
                await connection.execute(
                    select(db.skillsmp_cache).where(db.skillsmp_cache.c.key == key)
                )
            )
            .mappings()
            .first()
        )
        return dict(row) if row else None

    async def skillsmp_cache_put(self, key, payload, fetched_at, *, connection):
        await connection.execute(
            insert(db.skillsmp_cache)
            .values(key=key, payload=payload, fetched_at=fetched_at)
            .on_conflict_do_update(
                index_elements=[db.skillsmp_cache.c.key],
                set_={"payload": payload, "fetched_at": fetched_at},
            )
        )
