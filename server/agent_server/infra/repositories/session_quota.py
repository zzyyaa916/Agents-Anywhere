from __future__ import annotations

import json
from datetime import UTC, datetime

from sqlalchemy import case, select, update

from agent_server.core.account_usage import UsageWindow, merged_claude_windows
from agent_server.core.session_quota import (
    effective_quota,
    limited_quota_windows,
    quota_deadline,
)
from agent_server.infra.db import schema as db
from agent_server.infra.db.engine import read_connection


class SessionQuotaRepositoryMixin:
    async def session_quota(self, session_id):
        async with read_connection(self._engine) as conn:
            row = (
                await conn.execute(
                    select(db.sessions.c.quota_json).where(
                        db.sessions.c.id == session_id
                    )
                )
            ).first()
        if row is None:
            raise KeyError(session_id)
        return effective_quota(json.loads(row[0]) if row[0] else None)

    async def record_session_quota(self, session, *, notice_id=None, episode=None, expected=None):
        original = None
        if expected is not None:
            async with read_connection(self._engine) as conn:
                original = (await conn.execute(select(db.sessions.c.quota_json).where(db.sessions.c.id==session.id))).scalar_one()
            current = json.loads(original) if original else None
            if not current or current.get('interruptedAt') != expected.get('interruptedAt') or current.get('episode') != expected.get('episode'):
                return effective_quota(current)
        owner = await self.get_session_user_id(session.id)
        sources = await self.account_usage_sources(owner)
        source = next(
            (
                s
                for s in sources
                if s["connector_id"] == session.connectorId
                and s["runtime_id"] == session.runtimeId
            ),
            None,
        )
        key = source["account_key"] if source else None
        runtime = "claude_code" if session.runtime == "claude" else session.runtime
        rows = await self.account_usage_rows(owner)
        row = next(
            (r for r in rows if r["runtime"] == runtime and r["account_key"] == key),
            None,
        )
        now = datetime.now(UTC)
        values = json.loads(row["snapshot_json"]).get("windows", []) if row and row["snapshot_json"] else []
        if row and runtime == "claude_code":
            values = [w.model_dump(mode="json", by_alias=True) for w in merged_claude_windows(
                json.loads(row.get("claude_windows_json") or "{}"), [UsageWindow.model_validate(w) for w in values], now.timestamp())]
        windows = [w for w in limited_quota_windows(values, now) if quota_deadline(w.get("resetsAt")) is not None]
        previous = await self.session_quota(session.id)
        quota = {
            "state": "limited",
            'noticeId':notice_id,
            'episode':episode,
            "accountKey": key,
            "windows": [w["kind"] for w in windows],
            "resetsAt": max((datetime.fromisoformat(w["resetsAt"]).astimezone(UTC) for w in windows),default=None).isoformat() if windows and len(windows)==sum(w.get('remainingPercent')==0 for w in values) else None,
            "externalSessionId": session.externalSessionId,
            "interruptedAt": previous["interruptedAt"]
            if previous and previous.get("state") == "limited" and previous.get("episode") == episode
            else now.isoformat(),
        }
        async with self._engine.begin() as conn:
            statement = update(db.sessions).where(db.sessions.c.id == session.id)
            if expected is not None:
                statement = statement.where(db.sessions.c.quota_json==original)
            result = await conn.execute(statement.values(quota_json=json.dumps(quota), status="limited"))
            if not result.rowcount:
                if expected is not None:
                    return await self.session_quota(session.id)
                raise KeyError(session.id)
            await self._bump_session(conn, session.id)
        return quota

    async def finish_session_quota(
        self, session_id, *, stopped=False, resumed=False, expected=None
    ):
        # Polling an already-finished quota must not take a row lock or publish again.
        async with read_connection(self._engine) as conn:
            row = (await conn.execute(select(db.sessions.c.quota_json).where(db.sessions.c.id == session_id))).first()
        if row is None:
            raise KeyError(session_id)
        if not row[0]:
            return None, False
        original = row[0]
        quota = json.loads(original)
        if expected and (quota.get("interruptedAt") != expected.get("interruptedAt") or quota.get("episode") != expected.get("episode")):
            return effective_quota(quota), False
        target = "stopped" if stopped else "resumed" if resumed else "ready"
        if (quota.get("state") == target
                or (target == "ready" and quota.get("state") in {"stopped", "resumed"})):
            return effective_quota(quota), False
        quota["state"] = target
        async with self._engine.begin() as conn:
            result = await conn.execute(
                update(db.sessions)
                .where(db.sessions.c.id == session_id, db.sessions.c.quota_json == original)
                .values(quota_json=json.dumps(quota), status=case(
                    (db.sessions.c.status == "limited", "idle"), else_=db.sessions.c.status,
                ))
            )
            changed = bool(result.rowcount)
            if changed:
                await self._bump_session(conn, session_id)
        if not changed:
            # Another completion or a new limit won; only its writer emits the notice.
            return await self.session_quota(session_id), False
        return quota, True
