from __future__ import annotations

import json
import time

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from agent_server.core.auto_resume import ACTIVE, RESUME_POLICIES, fingerprint, wait_seconds
from agent_server.infra.db import schema as db


def settings(value):
    return {
        "enabled": True,
        "generation": 0,
        "chainCount": 0,
        "queueRevisions": {},
        **(json.loads(value) if value else {}),
    }


class AutoResumeRepositoryMixin:
    async def _resume_settings(self, conn, session_id):
        value = (
            await conn.execute(
                select(db.sessions.c.auto_resume_json)
                .where(db.sessions.c.id == session_id)
                .with_for_update()
            )
        ).scalar_one()
        return settings(value)

    async def _save_resume_settings(self, conn, session_id, value):
        await conn.execute(
            update(db.sessions)
            .where(db.sessions.c.id == session_id)
            .values(auto_resume_json=json.dumps(value))
        )

    async def auto_resume_view(self, session_id):
        async with self._engine.connect() as conn:
            config = settings(
                (
                    await conn.execute(
                        select(db.sessions.c.auto_resume_json).where(
                            db.sessions.c.id == session_id
                        )
                    )
                ).scalar_one()
            )
            events = (
                (
                    await conn.execute(
                        select(db.session_auto_resumes).where(
                            db.session_auto_resumes.c.session_id == session_id
                        )
                    )
                )
                .mappings()
                .all()
            )
            queue = (
                (
                    await conn.execute(
                        select(db.session_resume_queue)
                        .where(db.session_resume_queue.c.session_id == session_id)
                        .order_by(db.session_resume_queue.c.position)
                    )
                )
                .mappings()
                .all()
            )
        latest = max(
            events,
            key=lambda row: json.loads(row["payload"])["createdAt"],
            default=None,
        )
        return {
            "enabled": config["enabled"],
            "pending": {
                "id": latest["id"],
                "state": latest["state"],
                **json.loads(latest["payload"]),
            }
            if latest
            else None,
            "queue": [
                {"id": r["id"], "state": r["state"], "origin": r["origin"]}
                for r in queue
            ],
        }

    async def cancel_auto_resume(self, session_id, *, stopped=False, enabled=None):
        async with self._engine.begin() as conn:
            config = await self._resume_settings(conn, session_id)
            if enabled is not None and config["enabled"] == enabled:
                return
            config["generation"] += 1
            if enabled is None:
                config["chainCount"] = 0
            else:
                config["enabled"] = enabled
            if stopped:
                config["stoppedRun"] = (
                    await conn.execute(
                        select(db.session_active_runs.c.started_at).where(
                            db.session_active_runs.c.session_id == session_id
                        )
                    )
                ).scalar_one_or_none()
            await self._save_resume_settings(conn, session_id, config)
            events = db.session_auto_resumes
            rows = (await conn.execute(
                select(events).where(
                    events.c.session_id == session_id,
                    events.c.state.in_(ACTIVE | {"cancelled"}),
                ).with_for_update()
            )).mappings().all()
            for row in rows:
                payload = json.loads(row["payload"])
                if row["state"] == "cancelled" and not payload.get("disabledBySetting"):
                    continue
                state = "cancelled"
                payload.pop("disabledBySetting", None)
                if enabled is False:
                    payload["disabledBySetting"] = True
                elif enabled is True and time.time() - payload["createdAt"] < wait_seconds(payload["runtime"]):
                    state = "waiting"
                    payload["generation"] = config["generation"]
                await conn.execute(update(events).where(events.c.id == row["id"]).values(
                    state=state, payload=json.dumps(payload), next_check_at=0,
                ))

    async def register_auto_interruption(
        self, session, kind, metadata, error, quota, active
    ):
        if not active or active.get("status") != "running":
            return None
        identity = [
            session.id,
            session.runtimeId,
            session.externalSessionId,
            kind,
            quota.get("interruptedAt")
            if quota
            else [
                active.get("startedAt"),
                metadata.get("turn_id") or metadata.get("turnId") or fingerprint(error),
            ],
        ]
        identifier = fingerprint(identity)[:40]
        async with self._engine.begin() as conn:
            config = await self._resume_settings(conn, session.id)
            if config.get("stoppedRun") and config["stoppedRun"] == active.get(
                "startedAt"
            ):
                return None
            previous = (
                await conn.execute(
                    select(db.session_auto_resumes.c.id).where(
                        db.session_auto_resumes.c.id == identifier
                    )
                )
            ).first()
            if previous:
                return identifier
            state = "waiting" if config["enabled"] else "cancelled"
            if config["chainCount"] >= 3:
                state = "capped"
            cursor = await self.get_session_seq(session.id)
            payload = {
                "type": kind,
                "runtime": session.runtime,
                "runtimeId": session.runtimeId,
                "connectorId": session.connectorId,
                "projectId": session.projectId,
                "cwd": session.cwd,
                "externalSessionId": session.externalSessionId,
                "resetsAt": quota.get("resetsAt") if quota else None,
                "quota": quota,
                "createdAt": time.time(),
                "generation": config["generation"],
                **({"disabledBySetting": True} if not config["enabled"] and state == "cancelled" else {}),
                "cursor": cursor,
                "attempt": config["chainCount"],
                "originalMessageId": (active.get("params") or {}).get(
                    "clientMessageId"
                ),
            }
            await conn.execute(
                insert(db.session_auto_resumes).values(
                    id=identifier,
                    session_id=session.id,
                    state=state,
                    payload=json.dumps(payload),
                    next_check_at=0,
                    lease_until=0,
                )
            )
        return identifier

    async def due_auto_resumes(self, now):
        async with self._engine.connect() as conn:
            return (
                (
                    await conn.execute(
                        select(db.session_auto_resumes.c.id)
                        .where(
                            db.session_auto_resumes.c.next_check_at <= now,
                            db.session_auto_resumes.c.lease_until <= now,
                        )
                        .limit(50)
                    )
                )
                .scalars()
                .all()
            )

    async def claim_auto_resume(self, identifier, now, interval):
        async with self._engine.begin() as conn:
            row = (
                (
                    await conn.execute(
                        update(db.session_auto_resumes)
                        .where(
                            db.session_auto_resumes.c.id == identifier,
                            db.session_auto_resumes.c.lease_until <= now,
                            db.session_auto_resumes.c.next_check_at <= now,
                        )
                        .values(lease_until=now + 600, next_check_at=now + interval)
                        .returning(db.session_auto_resumes)
                    )
                )
                .mappings()
                .first()
            )
        return {**dict(row), "payload": json.loads(row["payload"])} if row else None

    async def finish_auto_resume(
        self, identifier, state=None, *, release=True, **payload
    ):
        async with self._engine.begin() as conn:
            row = (
                (
                    await conn.execute(
                        select(db.session_auto_resumes)
                        .where(db.session_auto_resumes.c.id == identifier)
                        .with_for_update()
                    )
                )
                .mappings()
                .first()
            )
            if not row:
                return
            data = {**json.loads(row["payload"]), **payload}
            values = {"payload": json.dumps(data)}
            if release:
                values["lease_until"] = 0
            if state is not None and row["state"] not in {"cancelled"}:
                values["state"] = state
            target = values.get("state", row["state"])
            if target not in ACTIVE and target != "sending":
                values["next_check_at"] = 1e30
            await conn.execute(
                update(db.session_auto_resumes)
                .where(db.session_auto_resumes.c.id == identifier)
                .values(**values)
            )
            queue_id = data.get("queueId")
            if queue_id and target in {"sent", "unknown"}:
                await conn.execute(
                    update(db.session_resume_queue)
                    .where(
                        db.session_resume_queue.c.session_id == row["session_id"],
                        db.session_resume_queue.c.id == queue_id,
                    )
                    .values(state=target)
                )

    async def authorize_auto_resume(self, identifier, *, expected_generation=None):
        async with self._engine.begin() as conn:
            original = (
                (
                    await conn.execute(
                        select(db.session_auto_resumes).where(
                            db.session_auto_resumes.c.id == identifier
                        )
                    )
                )
                .mappings()
                .one()
            )
            config = await self._resume_settings(conn, original["session_id"])
            row = (
                (
                    await conn.execute(
                        select(db.session_auto_resumes)
                        .where(db.session_auto_resumes.c.id == identifier)
                        .with_for_update()
                    )
                )
                .mappings()
                .one()
            )
            payload = json.loads(row["payload"])
            if (
                row["state"] not in ACTIVE
                or not config["enabled"]
                or payload["generation"] != config["generation"]
                or (expected_generation is not None and payload["generation"] != expected_generation)
                or config["chainCount"] >= 3
            ):
                return None
            if (
                await conn.execute(
                    select(db.session_active_runs.c.session_id).where(
                        db.session_active_runs.c.session_id == row["session_id"]
                    )
                )
            ).first():
                return None
            policy = RESUME_POLICIES.get(payload.get("runtime"))
            if not policy or policy.kind != payload.get("type"):
                return None
            # The session row is locked by _resume_settings. Recheck after slow probes.
            current = (await conn.execute(select(db.sessions).where(
                db.sessions.c.id == row["session_id"]
            ))).mappings().one()
            original = payload.get("quota") or {}
            quota = json.loads(current["quota_json"] or "{}")
            if (current["archived"] or not current["takeover"]
                    or current["connector_id"] != payload.get("connectorId", current["connector_id"])
                    or current["runtime"] != payload["runtime"]
                    or current["runtime_id"] != payload["runtimeId"]
                    or current["external_session_id"] != payload["externalSessionId"]
                    or current["project_id"] != payload.get("projectId")
                    or current["cwd"] != payload.get("cwd")):
                return None
            if payload["type"] == "quota" and (
                    quota.get("state") not in {"limited", "ready"}
                    or quota.get("interruptedAt") != original.get("interruptedAt")
                    or quota.get("episode") != original.get("episode")):
                return None
            queued = (
                (
                    await conn.execute(
                        select(db.session_resume_queue)
                        .where(
                            db.session_resume_queue.c.session_id == row["session_id"],
                            db.session_resume_queue.c.state == "queued",
                        )
                        .order_by(db.session_resume_queue.c.position)
                        .limit(1)
                        .with_for_update()
                    )
                )
                .mappings()
                .first()
            )
            message = (
                json.loads(queued["payload"])
                if queued
                else {
                    "content": "[AA 系统续跑] 余额已由服务端确认恢复，请继续本会话被余额不足打断的工作，先核对现状，勿重复已完成的操作。"
                    if payload["type"] == "balance"
                    else "[AA 系统续跑] 额度已由服务端确认恢复，请继续本会话被限额打断的工作，先核对现状，勿重复已完成的操作。",
                    "attachments": [],
                    "clientMessageId": "auto-resume-" + identifier,
                }
            )
            if queued:
                await conn.execute(
                    update(db.session_resume_queue)
                    .where(
                        db.session_resume_queue.c.session_id == row["session_id"],
                        db.session_resume_queue.c.id == queued["id"],
                    )
                    .values(state="sending")
                )
                payload["queueId"] = queued["id"]
            config["chainCount"] += 1
            payload.update(attempt=config["chainCount"], message=message)
            await self._save_resume_settings(conn, row["session_id"], config)
            await conn.execute(
                update(db.session_auto_resumes)
                .where(db.session_auto_resumes.c.id == identifier)
                .values(state="sending", payload=json.dumps(payload))
            )
            return payload

    async def sync_resume_queue(self, session_id, request):
        messages = [
            (item.id, item.message().model_dump(mode="json")) for item in request.items
        ]
        if len({id for id, _ in messages}) != len(messages):
            raise ValueError("duplicate queue id")
        async with self._engine.begin() as conn:
            config = await self._resume_settings(conn, session_id)
            revisions = config["queueRevisions"]
            digest = fingerprint(messages)
            previous = revisions.get(request.origin)
            if previous and request.revision <= previous["revision"]:
                if (
                    request.revision == previous["revision"]
                    and previous["digest"] != digest
                ):
                    raise ValueError("queue revision changed")
                return
            if request.origin not in revisions and len(revisions) >= 256:
                raise ValueError("queue origin limit")
            known = (
                (
                    await conn.execute(
                        select(db.session_resume_queue).where(
                            db.session_resume_queue.c.session_id == session_id
                        )
                    )
                )
                .mappings()
                .all()
            )
            known = {r["id"]: r for r in known}
            for id, message in messages:
                encoded = json.dumps(message)
                hashed = fingerprint(message)
                if id in known:
                    if known[id]["digest"] != hashed:
                        raise ValueError("queue message id changed")
                    continue
                await conn.execute(
                    insert(db.session_resume_queue).values(
                        session_id=session_id,
                        id=id,
                        origin=request.origin,
                        state="queued",
                        payload=encoded,
                        digest=hashed,
                    )
                )
            keep = [id for id, _ in messages]
            query = update(db.session_resume_queue).where(
                db.session_resume_queue.c.session_id == session_id,
                db.session_resume_queue.c.origin == request.origin,
                db.session_resume_queue.c.state == "queued",
            )
            if keep:
                query = query.where(db.session_resume_queue.c.id.not_in(keep))
            await conn.execute(query.values(state="cancelled"))
            revisions[request.origin] = {"revision": request.revision, "digest": digest}
            await self._save_resume_settings(conn, session_id, config)

    async def resume_queue_sent(self, session_id, message):
        # A saved message receipt can short-circuit the normal queue claim.
        # Report completed delivery without claiming or modifying any item.
        table = db.session_resume_queue
        async with self._engine.connect() as conn:
            return (await conn.execute(select(table.c.id).where(
                table.c.session_id == session_id, table.c.id == message.clientMessageId,
                table.c.digest == fingerprint(message.model_dump(mode="json")),
                table.c.state == "sent",
            ))).first() is not None

    async def claim_manual_resume_queue(self, session_id, message):
        if not message.clientMessageId:
            return "unmanaged"
        async with self._engine.begin() as conn:
            await self._resume_settings(conn, session_id)
            row = (
                (
                    await conn.execute(
                        select(db.session_resume_queue)
                        .where(
                            db.session_resume_queue.c.session_id == session_id,
                            db.session_resume_queue.c.id == message.clientMessageId,
                        )
                        .with_for_update()
                    )
                )
                .mappings()
                .first()
            )
            if not row:
                return "unmanaged"
            if row["digest"] != fingerprint(message.model_dump(mode="json")):
                raise ValueError("queue message id changed")
            if row["state"] == "sent":
                return "sent"
            if row["state"] != "queued":
                raise ValueError(
                    "queued delivery already claimed or unknown; inspect timeline"
                )
            await conn.execute(
                update(db.session_resume_queue)
                .where(
                    db.session_resume_queue.c.session_id == session_id,
                    db.session_resume_queue.c.id == message.clientMessageId,
                )
                .values(state="sending")
            )
            return "claimed"

    async def finish_manual_resume_queue(self, session_id, message_id, state):
        async with self._engine.begin() as conn:
            await conn.execute(
                update(db.session_resume_queue)
                .where(
                    db.session_resume_queue.c.session_id == session_id,
                    db.session_resume_queue.c.id == message_id,
                    db.session_resume_queue.c.state == "sending",
                )
                .values(state=state)
            )

    async def release_auto_resume(self, identifier, interval, now):
        async with self._engine.begin() as conn:
            await conn.execute(
                update(db.session_auto_resumes)
                .where(db.session_auto_resumes.c.id == identifier)
                .values(lease_until=0)
            )
            await conn.execute(
                update(db.session_auto_resumes)
                .where(
                    db.session_auto_resumes.c.id == identifier,
                    db.session_auto_resumes.c.state.in_(ACTIVE),
                )
                .values(next_check_at=now + interval)
            )

    async def observe_resume_user_items(self, session_id, items):
        from datetime import datetime

        users = [
            item for item in items if item.role == "user" and item.type == "message"
        ]
        if not users:
            return
        async with self._engine.begin() as conn:
            config = await self._resume_settings(conn, session_id)
            rows = (
                (
                    await conn.execute(
                        select(db.session_auto_resumes.c.payload).where(
                            db.session_auto_resumes.c.session_id == session_id
                        )
                    )
                )
                .scalars()
                .all()
            )
            if not rows:
                return
            records = [json.loads(raw) for raw in rows]
            latest = max(record["createdAt"] for record in records)
            own_ids = {
                record.get("message", {}).get("clientMessageId") for record in records
            }
            own_ids.update(record.get("originalMessageId") for record in records)
            own_ids.discard(None)
            for item in users:
                if item.source.clientMessageId in own_ids:
                    continue
                try:
                    parsed = (
                        datetime.fromisoformat(item.createdAt)
                        if item.createdAt
                        else None
                    )
                    if parsed and parsed.tzinfo and parsed.timestamp() < latest:
                        continue
                except (ValueError, TypeError):
                    pass
                config.update(generation=config["generation"] + 1, chainCount=0)
                await self._save_resume_settings(conn, session_id, config)
                await conn.execute(
                    update(db.session_auto_resumes)
                    .where(
                        db.session_auto_resumes.c.session_id == session_id,
                        db.session_auto_resumes.c.state.in_(ACTIVE),
                    )
                    .values(state="cancelled", next_check_at=0)
                )
                return
