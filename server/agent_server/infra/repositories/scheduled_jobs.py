import json
from datetime import datetime
from uuid import uuid4

from sqlalchemy import cast, delete, func, select, update
from sqlalchemy.dialects.postgresql import JSONB, insert

from agent_server.core.scheduled_jobs import Schedule, missed_action
from agent_server.infra.db.schema import (
    client_message_receipts,
    runtime_heartbeats,
)
from agent_server.infra.db.schema import (
    scheduled_jobs as jobs,
)
from agent_server.infra.db.schema import (
    scheduled_occurrences as occurrences,
)


class ScheduledJobsRepositoryMixin:
    async def create_scheduled_job(self, job):
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(jobs).values(
                    id=job["id"],
                    user_id=job["userId"],
                    payload=json.dumps(job),
                    next_at=job["nextRunAt"],
                    enabled=True,
                )
            )

    async def list_scheduled_jobs(self, user_id):
        async with self._engine.connect() as conn:
            rows = (
                (
                    await conn.execute(
                        select(jobs).where(
                            jobs.c.user_id == user_id, jobs.c.deleted.is_(False)
                        )
                    )
                )
                .mappings()
                .all()
            )
            result = []
            for row in rows:
                history = (
                    (
                        await conn.execute(
                            select(occurrences)
                            .where(occurrences.c.job_id == row["id"])
                            .order_by(occurrences.c.scheduled_at.desc())
                            .limit(50)
                        )
                    )
                    .mappings()
                    .all()
                )
                result.append(
                    {
                        **json.loads(row["payload"]),
                        "enabled": row["enabled"],
                        "nextRunAt": row["next_at"],
                        "occurrences": [
                            {**json.loads(item["payload"]), "state": item["state"]}
                            for item in history
                        ],
                    }
                )
            return result

    async def get_scheduled_job(self, identifier, user_id):
        async with self._engine.connect() as conn:
            row = (
                (
                    await conn.execute(
                        select(jobs).where(
                            jobs.c.id == identifier,
                            jobs.c.user_id == user_id,
                            jobs.c.deleted.is_(False),
                        )
                    )
                )
                .mappings()
                .first()
            )
        if row is None:
            raise KeyError(identifier)
        return {
            **json.loads(row["payload"]),
            "enabled": row["enabled"],
            "nextRunAt": row["next_at"],
        }

    async def replace_scheduled_job(self, job):
        """Replace the editable payload after validating the new target."""
        async with self._engine.begin() as conn:
            result = await conn.execute(
                update(jobs)
                .where(
                    jobs.c.id == job["id"],
                    jobs.c.user_id == job["userId"],
                    jobs.c.deleted.is_(False),
                )
                .values(payload=json.dumps(job), next_at=job["nextRunAt"])
            )
            if not result.rowcount:
                raise KeyError(job["id"])
            # A pending occurrence still carries the old schedule/content
            # snapshot. Drop only not-yet-started rows; in-flight recovery
            # attempts keep their audit trail.
            await conn.execute(
                delete(occurrences).where(
                    occurrences.c.job_id == job["id"],
                    occurrences.c.state.in_(["pending", "skip_notice_pending"]),
                )
            )

    async def create_manual_scheduled_occurrence(self, job, now):
        """Insert one immediate occurrence; the normal worker claims it."""
        identifier = f"{job['id']}-manual-{uuid4().hex[:12]}"
        snapshot = {
            key: value
            for key, value in job.items()
            if key not in {"occurrences", "enabled", "nextRunAt"}
        }
        payload = {
            "id": identifier,
            "jobId": job["id"],
            "scheduledAt": now.isoformat(),
            "job": snapshot,
            "attempt": 0,
            "manual": True,
        }
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(occurrences).values(
                    id=identifier,
                    job_id=job["id"],
                    scheduled_at=now.isoformat(),
                    payload=json.dumps(payload),
                    state="pending",
                    lease_until=0,
                )
            )
        return payload

    async def update_scheduled_job(
        self, identifier, user_id, *, enabled=False, deleted=False
    ):
        async with self._engine.begin() as conn:
            result = await conn.execute(
                update(jobs)
                .where(
                    jobs.c.id == identifier,
                    jobs.c.user_id == user_id,
                    jobs.c.deleted.is_(False),
                )
                .values(enabled=enabled, deleted=deleted)
            )
            if not result.rowcount:
                raise KeyError(identifier)

    async def materialize_scheduled_jobs(self, now):
        async with self._engine.begin() as conn:
            rows = (
                (
                    await conn.execute(
                        select(jobs)
                        .where(
                            jobs.c.enabled.is_(True),
                            jobs.c.deleted.is_(False),
                            jobs.c.next_at <= now.isoformat(),
                        )
                        .with_for_update(skip_locked=True)
                    )
                )
                .mappings()
                .all()
            )
            for row in rows:
                job = json.loads(row["payload"])
                schedule = Schedule.model_validate(job["schedule"])
                due = datetime.fromisoformat(row["next_at"])
                earliest = due
                due = schedule.latest_due(due, now)
                await conn.execute(
                    update(occurrences)
                    .where(
                        occurrences.c.job_id == row["id"],
                        occurrences.c.scheduled_at < due.isoformat(),
                        occurrences.c.state == "pending",
                    )
                    .values(state="skip_notice_pending")
                )
                identifier = row["id"] + "-" + str(int(due.timestamp()))
                payload = {
                    "id": identifier,
                    "jobId": row["id"],
                    "scheduledAt": due.isoformat(),
                    "job": job,
                    "attempt": 0,
                    **(
                        {
                            "skippedBefore": due.isoformat(),
                            "coalescedFrom": earliest.isoformat(),
                            "skipAudit": "较早执行点已跳过，仅补最近一个执行点",
                        }
                        if earliest < due
                        else {}
                    ),
                }
                await conn.execute(
                    insert(occurrences)
                    .values(
                        id=identifier,
                        job_id=row["id"],
                        scheduled_at=due.isoformat(),
                        payload=json.dumps(payload),
                        state="skip_notice_pending"
                        if missed_action(due, now) == "skip"
                        else "pending",
                    )
                    .on_conflict_do_nothing()
                )
                due = schedule.next_after(due)
                await conn.execute(
                    update(jobs)
                    .where(jobs.c.id == row["id"])
                    .values(next_at=due.isoformat() if due else None)
                )

    async def claim_scheduled_occurrence(self, now):
        async with self._engine.begin() as conn:
            row = (
                (
                    await conn.execute(
                        select(occurrences, jobs.c.enabled, jobs.c.deleted)
                        .join(jobs, jobs.c.id == occurrences.c.job_id)
                        .where(
                            occurrences.c.state.in_(
                                [
                                    "pending",
                                    "waiting_recovery",
                                    "waiting_runtime",
                                    "dispatching",
                                    "skip_notice_pending",
                                ]
                            ),
                            occurrences.c.lease_until < now.timestamp(),
                        )
                        .order_by(occurrences.c.scheduled_at)
                        .with_for_update(skip_locked=True)
                        .limit(1)
                    )
                )
                .mappings()
                .first()
            )
            if not row:
                return None
            payload = json.loads(row["payload"])
            payload["claimToken"] = uuid4().hex
            await conn.execute(
                update(occurrences)
                .where(occurrences.c.id == row["id"])
                .values(lease_until=now.timestamp() + 900, payload=json.dumps(payload))
            )
            return {
                **payload,
                "state": row["state"],
                "disabled": row["deleted"] or (not row["enabled"] and not payload.get("manual")),
            }

    async def reserve_scheduled_dispatch(self, item, now):
        async with self._engine.begin() as conn:
            row = (
                await conn.execute(
                    select(jobs.c.enabled, jobs.c.deleted)
                    .where(jobs.c.id == item["jobId"])
                    .with_for_update()
                )
            ).one()
            if row.deleted or (not row.enabled and not item.get("manual")):
                return False
            result = await conn.execute(
                update(occurrences)
                .where(
                    occurrences.c.id == item["id"],
                    cast(occurrences.c.payload, JSONB)["claimToken"].astext
                    == item["claimToken"],
                )
                .values(
                    payload=json.dumps(item),
                    state="dispatching",
                    lease_until=now.timestamp() + 900,
                )
            )
            if not result.rowcount:
                raise ValueError("Execution lease was superseded")
            return True

    async def save_scheduled_occurrence(self, item, now, *, delay=5):
        async with self._engine.begin() as conn:
            result = await conn.execute(
                update(occurrences)
                .where(
                    occurrences.c.id == item["id"],
                    cast(occurrences.c.payload, JSONB)["claimToken"].astext
                    == item["claimToken"],
                )
                .values(
                    payload=json.dumps(item),
                    state=item["state"],
                    lease_until=now.timestamp() + delay,
                )
            )
            if not result.rowcount:
                raise ValueError("Execution lease was superseded")

    @staticmethod
    async def _dispatch_receipt(conn, item):
        sid = item.get("sessionId")
        if not sid:
            return None
        mid = f"scheduled-{item['id']}-{item.get('attempt', 0)}"
        table = client_message_receipts
        return (await conn.execute(select(table.c.phase).where(
            table.c.session_id == sid, table.c.client_message_id == mid
        ))).scalar_one_or_none()

    async def reconcile_scheduled_dispatch(self, now):
        # Lock the same row as manual retry. Never send a message during reconciliation.
        async with self._engine.begin() as conn:
            row = (await conn.execute(
                select(occurrences).join(jobs, jobs.c.id == occurrences.c.job_id)
                .where(occurrences.c.state == "outcome_unknown", jobs.c.deleted.is_(False),
                       occurrences.c.lease_until < now.timestamp())
                .order_by(occurrences.c.lease_until)
                .with_for_update(skip_locked=True).limit(1)
            )).mappings().first()
            if row is None:
                return None
            item = json.loads(row["payload"])
            phase = await self._dispatch_receipt(conn, item)
            if phase == "dispatched":
                item.update(state="succeeded", error=None)
            elif phase == "not_dispatched":
                item.update(state="failed", error="设备确认未派发")
            else:
                await conn.execute(update(occurrences).where(occurrences.c.id == row["id"])
                                   .values(lease_until=now.timestamp() + 120))
                return None
            await conn.execute(update(occurrences).where(occurrences.c.id == row["id"])
                               .values(payload=json.dumps(item), state=item["state"]))
            return item

    async def retry_scheduled_occurrence(self, job_id, identifier, user_id, now):
        async with self._engine.begin() as conn:
            row = (
                (
                    await conn.execute(
                        select(occurrences)
                        .join(jobs, jobs.c.id == occurrences.c.job_id)
                        .where(
                            occurrences.c.id == identifier,
                            jobs.c.id == job_id,
                            jobs.c.user_id == user_id,
                            jobs.c.enabled.is_(True),
                            jobs.c.deleted.is_(False),
                        )
                        .with_for_update()
                    )
                )
                .mappings()
                .one_or_none()
            )
            if row is None:
                raise KeyError(identifier)
            if row["state"] != "outcome_unknown":
                raise ValueError("Only an unknown execution can be manually retried")
            payload = json.loads(row["payload"])
            if await self._dispatch_receipt(conn, payload) == "dispatched":
                raise ValueError("设备已确认派发，不可重复执行")
            payload.update(
                attempt=payload.get("attempt", 0) + 1, retryAuthorizedAt=now.isoformat()
            )
            await conn.execute(
                update(occurrences)
                .where(occurrences.c.id == identifier)
                .values(state="pending", payload=json.dumps(payload), lease_until=0)
            )

    async def record_runtime_heartbeats(self, connector_id, runtime_ids, now):
        async with self._engine.begin() as conn:
            for identifier in runtime_ids:
                await conn.execute(
                    insert(runtime_heartbeats)
                    .values(
                        connector_id=connector_id,
                        runtime_id=identifier,
                        received_at=now.isoformat(),
                    )
                    .on_conflict_do_update(
                        index_elements=["connector_id", "runtime_id"],
                        set_={
                            "received_at": func.greatest(
                                runtime_heartbeats.c.received_at, now.isoformat()
                            )
                        },
                    )
                )

    async def runtime_heartbeat_times(self, connector_ids):
        async with self._engine.connect() as conn:
            rows = (
                await conn.execute(
                    select(runtime_heartbeats).where(
                        runtime_heartbeats.c.connector_id.in_(connector_ids)
                    )
                )
            ).mappings()
            return {
                (r["connector_id"], r["runtime_id"]): r["received_at"] for r in rows
            }

    async def touch_scheduled_session_event(self, connector_id, session_id):
        from datetime import UTC

        from agent_server.infra.db.schema import session_event_activity, sessions

        async with self._engine.begin() as conn:
            exists = (
                await conn.execute(
                    select(sessions.c.id).where(
                        sessions.c.id == session_id,
                        sessions.c.connector_id == connector_id,
                    )
                )
            ).first()
            if exists:
                now = datetime.now(UTC).isoformat()
                await conn.execute(
                    insert(session_event_activity)
                    .values(session_id=session_id, received_at=now)
                    .on_conflict_do_update(
                        index_elements=["session_id"],
                        set_={
                            "received_at": func.greatest(
                                session_event_activity.c.received_at, now
                            )
                        },
                    )
                )

    async def scheduled_session_activity(self, session_ids):
        from agent_server.infra.db.schema import (
            session_active_runs,
            session_event_activity,
            sessions,
        )

        async with self._engine.connect() as conn:
            rows = (
                await conn.execute(
                    select(
                        sessions.c.id,
                        session_event_activity.c.received_at,
                        session_active_runs.c.started_at,
                    )
                    .join(
                        session_active_runs,
                        session_active_runs.c.session_id == sessions.c.id,
                    )
                    .outerjoin(
                        session_event_activity,
                        session_event_activity.c.session_id == sessions.c.id,
                    )
                    .where(sessions.c.id.in_(session_ids))
                )
            ).mappings()
            return {
                r["id"]: {"startedAt": r["started_at"], "lastEventAt": r["received_at"]}
                for r in rows
            }
