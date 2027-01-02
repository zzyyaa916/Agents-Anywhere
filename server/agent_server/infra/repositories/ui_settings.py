import json
from uuid import uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

from agent_server.core.utc import utc_now
from agent_server.infra.db import schema as db


class UiSettingsRepositoryMixin:
    async def claim_cleanup_notices(self, user_id: str):
        """Deliver pending cleanup warnings once per account, without touching cleanup."""
        tasks = db.history_cleanup_tasks
        devices = db.connectors
        settings = db.ui_user_settings
        pending = (
            select(tasks)
            .join(devices, devices.c.id == tasks.c.connector_id)
            .where(
                tasks.c.user_id == user_id,
                devices.c.user_id == user_id,
                devices.c.revoked == 0,
                tasks.c.phase.not_in(["complete", "abandoned", "cancelled"]),
            )
            .order_by(tasks.c.updated_at.desc())
        )
        async with self._engine.begin() as conn:
            if not (await conn.execute(pending.limit(1))).first():
                return []
            # Serialize tabs and devices with the existing preferences writer.
            await conn.execute(
                insert(settings).values(user_id=user_id, payload="{}").on_conflict_do_nothing()
            )
            payload = json.loads((await conn.execute(
                select(settings.c.payload).where(settings.c.user_id == user_id).with_for_update()
            )).scalar_one())
            rows = (await conn.execute(pending)).mappings().all()
            delivered = set(payload.get("_cleanupNotices", []))
            current = {row["operation_id"] for row in rows}
            if current != delivered:
                payload["_cleanupNotices"] = sorted(current)
                await conn.execute(
                    update(settings).where(settings.c.user_id == user_id)
                    .values(payload=json.dumps(payload))
                )
        return [
            {
                "id": row["object_id"],
                "project": row["object_type"] == "project",
                "connectorId": row["connector_id"],
                "phase": row["phase"],
                "reason": row["reason"],
                "notify": row["operation_id"] not in delivered,
            }
            for row in rows
        ]

    async def begin_forward(self, user_id, operation_id, fingerprint):
        table = db.session_forwards
        async with self._engine.begin() as conn:
            inserted = await conn.execute(
                insert(table)
                .values(
                    user_id=user_id, operation_id=operation_id, fingerprint=fingerprint
                )
                .on_conflict_do_nothing()
                .returning(table.c.operation_id)
            )
            if inserted.scalar_one_or_none() is not None:
                return None
            row = (
                (
                    await conn.execute(
                        select(table).where(
                            table.c.user_id == user_id,
                            table.c.operation_id == operation_id,
                        )
                    )
                )
                .mappings()
                .one()
            )
            if row["fingerprint"] != fingerprint:
                raise ValueError("forward_idempotency_conflict")
            return (
                json.loads(row["result_json"])
                if row["result_json"]
                else {"status": "result_unknown"}
            )

    async def finish_forward(self, user_id, operation_id, result):
        table = db.session_forwards
        async with self._engine.begin() as conn:
            await conn.execute(
                update(table)
                .where(table.c.user_id == user_id, table.c.operation_id == operation_id)
                .values(result_json=json.dumps(result))
            )

    async def ai_preferences(self, user_id):
        async with self._engine.connect() as conn:
            payload = (
                await conn.execute(
                    select(db.ui_user_settings.c.payload).where(
                        db.ui_user_settings.c.user_id == user_id
                    )
                )
            ).scalar_one_or_none()
        preferences = json.loads(payload) if payload else {}
        preferences.pop("_cleanupNotices", None)
        return {
            "autoConsumeResetCredit": False,
            "autoResetWeeklyRemainingPercent": 1,
            "autoResetMinHoursUntilWeeklyReset": 48,
            "autoResume": True,
            "defaultRuntime": None,
            "enterMode": "queue",
            "committeeMaxRounds": 10,
            "reviewLoopDefault": False,
            **preferences,
        }

    async def set_ai_preferences(self, user_id, values):
        async with self._engine.begin() as conn:
            table = db.ui_user_settings
            await conn.execute(
                insert(table)
                .values(user_id=user_id, payload="{}")
                .on_conflict_do_nothing()
            )
            previous = (
                await conn.execute(
                    select(table.c.payload)
                    .where(table.c.user_id == user_id)
                    .with_for_update()
                )
            ).scalar_one()
            merged = json.loads(previous) | values
            await conn.execute(
                update(table)
                .where(table.c.user_id == user_id)
                .values(payload=json.dumps(merged))
            )
        return await self.ai_preferences(user_id)

    async def has_running_codex(self, user_id, account_key, connector_id, runtime_id, executions):
        ids = [row.get("sessionId") for row in executions or [] if isinstance(row, dict)
               and isinstance(row.get("sessionId"), str) and isinstance(row.get("turnId"), str)]
        if not ids:
            return False
        # Native live/account proof is required independently of who dispatched the task.
        async with self._engine.connect() as conn:
            found = await conn.execute(select(db.sessions.c.id)
                .join(db.session_active_runs, (db.session_active_runs.c.session_id == db.sessions.c.id)
                      & (db.session_active_runs.c.runtime_id == db.sessions.c.runtime_id)
                      & (db.session_active_runs.c.runtime == "codex")
                      & (db.session_active_runs.c.status == "running"))
                .join(db.connectors, db.connectors.c.id == db.sessions.c.connector_id)
                .join(db.account_usage_sources, (db.account_usage_sources.c.connector_id == db.sessions.c.connector_id)
                      & (db.account_usage_sources.c.runtime_id == db.sessions.c.runtime_id))
                .where(db.connectors.c.user_id == user_id, db.connectors.c.revoked == 0,
                       db.sessions.c.connector_id == connector_id, db.sessions.c.runtime_id == runtime_id,
                       db.sessions.c.runtime == "codex", db.sessions.c.status == "running",
                       db.account_usage_sources.c.account_key == account_key, db.sessions.c.id.in_(ids)).limit(1))
            return found.first() is not None

    async def begin_codex_reset(self, user_id, account_key, credit_id, key, *, automatic=False, expected_preferences=None):
        table = db.codex_reset_receipts
        async with self._engine.begin() as conn:
            if automatic:
                value = (await conn.execute(select(db.ui_user_settings.c.payload).where(
                    db.ui_user_settings.c.user_id == user_id).with_for_update())).scalar_one_or_none()
                config = {"autoResetWeeklyRemainingPercent": 1, "autoResetMinHoursUntilWeeklyReset": 48,
                          **(json.loads(value) if value else {})}
                if config.get("autoConsumeResetCredit") is not True or (expected_preferences is not None
                        and any(config.get(key) != value for key, value in expected_preferences.items())):
                    return {"outcome": "unavailable"}
            await conn.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(
                f"codex-credit:{user_id}:{account_key}:{credit_id}", 0))))
            receipt = (await conn.execute(select(table).where(
                table.c.user_id == user_id, table.c.idempotency_key == key
            ))).mappings().first()
            if receipt is not None:
                if receipt["account_key"] != account_key or receipt["credit_id"] != credit_id:
                    raise ValueError("idempotency_conflict")
                return {"outcome": receipt["outcome"]}
            prior = (await conn.execute(select(table.c.outcome).where(
                table.c.user_id == user_id, table.c.account_key == account_key,
                table.c.credit_id == credit_id,
                table.c.outcome.in_(["reset", "already_used", "result_unknown", "no_credit"])
            ).limit(1))).scalar_one_or_none()
            if prior is not None:
                return {"outcome": "already_used" if prior == "reset" else prior}
            inserted = await conn.execute(
                insert(table)
                .values(
                    user_id=user_id,
                    account_key=account_key,
                    credit_id=credit_id,
                    idempotency_key=key,
                    outcome="result_unknown",
                    created_at=utc_now(),
                )
                .on_conflict_do_nothing()
                .returning(table.c.outcome)
            )
            if inserted.scalar_one_or_none() is not None:
                return None
            row = (
                (
                    await conn.execute(
                        select(table).where(
                            table.c.user_id == user_id, table.c.idempotency_key == key
                        )
                    )
                )
                .mappings()
                .one()
            )
            if row["account_key"] != account_key or row["credit_id"] != credit_id:
                raise ValueError("idempotency_conflict")
            return {"outcome": row["outcome"]}

    async def codex_reset_receipt(self, user_id, key, account_key=None, credit_id=None):
        table = db.codex_reset_receipts
        async with self._engine.connect() as conn:
            row = (
                (
                    await conn.execute(
                        select(table).where(
                            table.c.user_id == user_id, table.c.idempotency_key == key
                        )
                    )
                )
                .mappings()
                .first()
            )
        if row is None:
            return None
        if (account_key is not None and row["account_key"] != account_key) or (
            credit_id is not None and row["credit_id"] != credit_id
        ):
            raise ValueError("idempotency_conflict")
        return {"outcome": row["outcome"]}

    async def invalidate_codex_usage(self, user_id, account_key):
        async with self._engine.begin() as conn:
            await conn.execute(
                update(db.account_usage_snapshots)
                .where(
                    db.account_usage_snapshots.c.runtime == "codex",
                    db.account_usage_snapshots.c.account_key == account_key,
                )
                .values(next_attempt_at=0)
            )

    async def finish_codex_reset(self, user_id, key, outcome, *, automatic=False):
        async with self._engine.begin() as conn:
            table = db.codex_reset_receipts
            await conn.execute(
                update(table)
                .where(table.c.user_id == user_id, table.c.idempotency_key == key)
                .values(outcome=outcome)
            )
            if automatic and outcome == "reset":
                await conn.execute(
                    insert(db.user_notifications).values(
                        id=uuid4().hex,
                        user_id=user_id,
                        created_at=utc_now(),
                        payload=json.dumps(
                            {
                                "type": "codex.reset_credit_consumed",
                                "message": "已自动使用 Codex 重置卡，额度已重置",
                                "idempotencyKey": key,
                            }
                        ),
                    )
                )

    async def notifications(self, user_id):
        async with self._engine.connect() as conn:
            rows = (
                await conn.execute(
                    select(db.user_notifications)
                    .where(db.user_notifications.c.user_id == user_id)
                    .order_by(db.user_notifications.c.created_at.desc())
                    .limit(100)
                )
            ).mappings()
            return [
                {
                    "id": r["id"],
                    "createdAt": r["created_at"],
                    **json.loads(r["payload"]),
                }
                for r in rows
            ]

    async def skill_preferences(self, user_id, connector_id, runtime_id):
        table = db.skill_preferences
        async with self._engine.connect() as conn:
            rows = (
                await conn.execute(
                    select(table).where(
                        table.c.user_id == user_id,
                        table.c.connector_id == connector_id,
                        table.c.runtime_id == runtime_id,
                    )
                )
            ).mappings()
            return {
                r["name"]: {"isDefault": r["is_default"], "useCount": r["use_count"]}
                for r in rows
            }

    async def set_skill_default(self, user_id, connector_id, runtime_id, name, enabled):
        table = db.skill_preferences
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(table)
                .values(
                    user_id=user_id,
                    connector_id=connector_id,
                    runtime_id=runtime_id,
                    name=name,
                    is_default=enabled,
                )
                .on_conflict_do_update(
                    index_elements=["user_id", "connector_id", "runtime_id", "name"],
                    set_={"is_default": enabled},
                )
            )

    async def delete_skill_preferences(
        self, user_id, connector_id, runtime_id, name, *, shared=False
    ):
        table = db.skill_preferences
        async with self._engine.begin() as conn:
            conditions = [
                table.c.user_id == user_id,
                table.c.connector_id == connector_id,
                table.c.name == name,
            ]
            if not shared:
                conditions.append(table.c.runtime_id == runtime_id)
            await conn.execute(delete(table).where(*conditions))
            # Session exclusions become harmless when the installed skill disappears;
            # removing them permits a future reinstall to use its new defaults.
            query = select(db.sessions.c.id).where(
                db.sessions.c.connector_id == connector_id
            )
            if not shared:
                query = query.where(db.sessions.c.runtime_id == runtime_id)
            sessions = (await conn.execute(query)).scalars().all()
            for session in sessions:
                row = (
                    await conn.execute(
                        select(db.session_skill_settings.c.disabled_json)
                        .where(db.session_skill_settings.c.session_id == session)
                        .with_for_update()
                    )
                ).scalar_one_or_none()
                if row:
                    await conn.execute(
                        update(db.session_skill_settings)
                        .where(db.session_skill_settings.c.session_id == session)
                        .values(
                            disabled_json=json.dumps(
                                [n for n in json.loads(row) if n != name]
                            )
                        )
                    )

    async def record_skill_usage(self, session, message_id, names, user_id):
        if not names:
            return
        table = db.skill_preferences
        async with self._engine.begin() as conn:
            for name in dict.fromkeys(names):
                accepted = await conn.execute(
                    insert(db.skill_usage_receipts)
                    .values(session_id=session.id, message_id=message_id, name=name)
                    .on_conflict_do_nothing()
                    .returning(db.skill_usage_receipts.c.name)
                )
                if accepted.scalar_one_or_none() is None:
                    continue
                await conn.execute(
                    insert(table)
                    .values(
                        user_id=user_id,
                        connector_id=session.connectorId,
                        runtime_id=session.runtimeId or session.runtime,
                        name=name,
                        use_count=1,
                    )
                    .on_conflict_do_update(
                        index_elements=[
                            "user_id",
                            "connector_id",
                            "runtime_id",
                            "name",
                        ],
                        set_={"use_count": table.c.use_count + 1},
                    )
                )

    async def record_committee_skill_usage(self, state, member):
        table = db.skill_preferences
        async with self._engine.begin() as conn:
            for name in dict.fromkeys(state.get("currentSkills", [])):
                receipt = await conn.execute(
                    insert(db.committee_skill_receipts)
                    .values(
                        committee_id=state["id"],
                        runtime_id=member["runtimeId"],
                        operation_id=state["operations"][-1],
                        name=name,
                    )
                    .on_conflict_do_nothing()
                    .returning(db.committee_skill_receipts.c.name)
                )
                if receipt.scalar_one_or_none() is not None:
                    await conn.execute(
                        insert(table)
                        .values(
                            user_id=state["userId"],
                            connector_id=member["connectorId"],
                            runtime_id=member["runtimeId"],
                            name=name,
                            use_count=1,
                        )
                        .on_conflict_do_update(
                            index_elements=[
                                "user_id",
                                "connector_id",
                                "runtime_id",
                                "name",
                            ],
                            set_={"use_count": table.c.use_count + 1},
                        )
                    )

    async def session_skill_settings(self, session_id, disabled=None):
        table = db.session_skill_settings
        async with self._engine.begin() as conn:
            if disabled is not None:
                await conn.execute(
                    insert(table)
                    .values(session_id=session_id, disabled_json=json.dumps(disabled))
                    .on_conflict_do_update(
                        index_elements=["session_id"],
                        set_={"disabled_json": json.dumps(disabled)},
                    )
                )
            value = (
                await conn.execute(
                    select(table.c.disabled_json).where(
                        table.c.session_id == session_id
                    )
                )
            ).scalar_one_or_none()
            return {"disabledSkills": json.loads(value) if value else []}
