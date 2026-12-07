"""The only writer of sessions.execution_lifecycle_json (R1).

Every write is a compare-and-set on the exact stored text; the database, not the
caller, assigns serverRevision = expected + 1. A zero-row UPDATE means another
writer won: the transition is re-evaluated against the fresh value, never replayed.
Redis locks elsewhere only reduce contention; correctness rests on this CAS.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from sqlalchemy import text

from agent_server.core import execution_lifecycle as lc

log = logging.getLogger(__name__)

_MAX_ATTEMPTS = 8

_CAS = text("""
UPDATE sessions s
   SET execution_lifecycle_json =
       jsonb_set(CAST(:next AS jsonb), '{serverRevision}', to_jsonb(CAST(:next_revision AS bigint)))::text
 WHERE s.id = :session_id
   AND s.execution_lifecycle_json IS NOT DISTINCT FROM :expected
   AND EXISTS (SELECT 1 FROM connectors c
                WHERE c.id = s.connector_id AND c.revoked = 0
                  AND (CAST(:connector_id AS text) IS NULL OR c.id = :connector_id)
                  AND (CAST(:instance AS text) IS NULL OR c.presence_instance_id = :instance))
RETURNING s.execution_lifecycle_json
""")

_READ = text("""
SELECT s.execution_lifecycle_json, c.presence_instance_id FROM sessions s
  JOIN connectors c ON c.id = s.connector_id
 WHERE s.id = :session_id AND c.revoked = 0
   AND (CAST(:connector_id AS text) IS NULL OR c.id = :connector_id)
""")


class LifecycleConflict(RuntimeError):
    """CAS kept losing; caller must treat the lifecycle as unknown."""


async def transition_lifecycle(conn, session_id: str, fn: Callable[[dict | None], dict | None], *,
                               connector_id: str | None = None,
                               repair_invalid: bool = False,
                               required_instance: str | None = None) -> dict | None:
    """Apply fn to the current register under raw-value CAS on an open connection.

    fn returns the next register, the same object for a no-op, or None for no
    change. LifecycleRejected propagates (stale/forged events are dropped by the
    caller). An unreadable stored value is only replaced when repair_invalid is
    set, i.e. on acceptance of new work.
    """
    for _ in range(_MAX_ATTEMPTS):
        row = (await conn.execute(_READ, {"session_id": session_id, "connector_id": connector_id})).first()
        if row is None:
            raise KeyError(session_id)
        raw = row[0]
        if required_instance is not None and row[1] != required_instance:
            # R1-CX-02: the reporting host must be the live registered instance at
            # write time; the CAS below re-checks it in the same UPDATE.
            raise lc.LifecycleRejected("reporting host is not the current live instance")
        try:
            current = lc.parse(raw)
        except lc.LifecycleInvalid:
            if not repair_invalid:
                log.warning("unreadable execution lifecycle for session %s; not completing", session_id)
                raise lc.LifecycleRejected("stored lifecycle unreadable") from None
            current = None
        nxt = fn(current)
        if nxt is None or nxt is current:
            return current
        revision = (current["serverRevision"] if current else 0)
        if revision >= lc.MAX_REVISION:
            raise LifecycleConflict("serverRevision exhausted")
        stored = (await conn.execute(_CAS, {
            "next": lc.encode(lc.validate(nxt)), "next_revision": revision + 1,
            "session_id": session_id, "expected": raw, "connector_id": connector_id,
            "instance": required_instance,
        })).scalar_one_or_none()
        if stored is not None:
            return lc.parse(stored)
    raise LifecycleConflict(f"lifecycle CAS contention for session {session_id}")


class ExecutionLifecycleRepositoryMixin:
    async def transition_execution_lifecycle(self, session_id, fn, *, connector_id=None,
                                             repair_invalid=False, required_instance=None):
        async with self._engine.begin() as conn:
            return await transition_lifecycle(conn, session_id, fn, connector_id=connector_id,
                                              repair_invalid=repair_invalid,
                                              required_instance=required_instance)

    async def read_execution_lifecycle(self, session_id):
        async with self._engine.connect() as conn:
            row = (await conn.execute(_READ, {"session_id": session_id, "connector_id": None})).first()
        return lc.parse_or_unknown(row[0] if row else None)
