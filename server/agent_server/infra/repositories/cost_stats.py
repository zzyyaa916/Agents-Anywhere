from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from agent_server.core.cost_stats import (
    FIELDS,
    estimate,
    price_table,
    start_date,
    tokens,
)
from agent_server.infra.db import schema as db


class CostStatsRepositoryMixin:
    async def record_token_usage(self, session_id, item):
        content = item.content
        if (
            not isinstance(content, dict)
            or content.get("kind") != "token_usage"
            or item.source.itemType != "token_usage"
        ):
            return
        try:
            usage = tokens(content.get("usage"))
        except ValueError:
            return
        session = await self.get_session(session_id)
        if item.source.runtime != session.runtime:
            return
        client = content.get("clientMessageId") or item.source.clientMessageId
        if client is not None and (not isinstance(client, str) or len(client) > 256):
            client = None
        model = content.get("model")
        model = model if isinstance(model, str) and len(model) <= 256 else "unknown"
        stamp = (
            content.get("occurredAt") or item.createdAt or datetime.now(UTC).isoformat()
        )
        try:
            date = datetime.fromisoformat(stamp)
            if date.tzinfo is None:
                return
            stamp = date.astimezone(UTC).isoformat()
        except (ValueError, TypeError):
            return
        row = {
            "session_id": session_id,
            "unit_id": item.id,
            "user_id": await self.get_session_user_id(session_id),
            "connector_id": session.connectorId,
            "project_id": session.projectId,
            "runtime": session.runtime,
            "model": model,
            "occurred_at": stamp,
            "client_message_id": client,
            "usage_json": json.dumps(usage),
            "revision": item.revision,
        }
        async with self._engine.begin() as conn:
            statement = insert(db.token_usage).values(**row)
            await conn.execute(
                statement.on_conflict_do_update(
                    index_elements=["session_id", "unit_id"],
                    set_={
                        "usage_json": statement.excluded.usage_json,
                        "model": statement.excluded.model,
                        "revision": statement.excluded.revision,
                    },
                    where=db.token_usage.c.revision < statement.excluded.revision,
                )
            )

    async def link_usage(
        self,
        *,
        loopId,
        round,
        role,
        authorSessionId,
        reviewerSessionId,
        clientMessageId,
    ):
        if (
            not loopId
            or type(round) is not int
            or round < 1
            or role not in {"author", "reviewer"}
            or not clientMessageId
        ):
            raise ValueError("invalid usageLinks")
        session_id = authorSessionId if role == "author" else reviewerSessionId
        owner = await self.get_session_user_id(session_id)
        if owner != await self.get_session_user_id(authorSessionId):
            raise ValueError("usageLinks ownership mismatch")
        row = {
            "session_id": session_id,
            "client_message_id": clientMessageId,
            "loop_id": loopId,
            "round": round,
            "role": role,
            "user_id": owner,
        }
        async with self._engine.begin() as conn:
            await conn.execute(
                insert(db.token_usage_links).values(**row).on_conflict_do_nothing()
            )
            found = (
                (
                    await conn.execute(
                        select(db.token_usage_links).where(
                            db.token_usage_links.c.session_id == session_id,
                            db.token_usage_links.c.client_message_id == clientMessageId,
                        )
                    )
                )
                .mappings()
                .one()
            )
            if any(found[k] != v for k, v in row.items()):
                raise ValueError("conflicting usageLinks")

    async def cost_stats(
        self, user_id, period="7d", session_id=None, project_id=None, loop_id=None
    ):
        start = start_date(period)
        query = select(db.token_usage).where(
            db.token_usage.c.user_id == user_id,
            db.token_usage.c.occurred_at >= start,
            db.token_usage.c.occurred_at
            < (datetime.now(UTC).date() + timedelta(days=1)).isoformat(),
        )
        if session_id:
            query = query.where(db.token_usage.c.session_id == session_id)
        if project_id:
            query = query.where(db.token_usage.c.project_id == project_id)
        async with self._engine.connect() as conn:
            rows = (await conn.execute(query)).mappings().all()
            names = dict(
                (
                    await conn.execute(
                        select(db.projects.c.id, db.projects.c.name).where(
                            db.projects.c.user_id == user_id
                        )
                    )
                ).all()
            )
            links = {
                (r.session_id, r.client_message_id): r.loop_id
                for r in (
                    await conn.execute(
                        select(db.token_usage_links).where(
                            db.token_usage_links.c.user_id == user_id
                        )
                    )
                )
            }
        table = price_table()
        rates = table.rates

        def empty():
            return {
                "tokens": 0,
                "inputTokens": 0,
                "outputTokens": 0,
                "cachedInputTokens": 0,
                "cacheWriteTokens": 0,
                "cost": 0,
                "unpricedTokens": 0,
                "units": 0,
            }

        groups = {k: {} for k in ["byDay", "byAI", "byProject", "categories"]}
        total = empty()
        from decimal import Decimal

        def add(target, usage, cost):
            count = usage["inputTokens"] + usage["outputTokens"]
            target["tokens"] += count
            target["units"] += 1
            for key in FIELDS:
                target[key] += usage[key]
            if cost is None:
                target["unpricedTokens"] += count
                target["cost"] = None
            elif target["cost"] is not None:
                target["cost"] = Decimal(target["cost"]) + cost

        for row in rows:
            if (
                loop_id is not None
                and links.get((row["session_id"], row["client_message_id"])) != loop_id
            ):
                continue
            usage = json.loads(row["usage_json"])
            cost = estimate(usage, row["runtime"], row["model"], rates)
            if cost is not None and table.factor is not None:
                cost *= table.factor
            add(total, usage, cost)
            keys = {
                "byDay": row["occurred_at"][:10],
                "byAI": row["runtime"],
                "byProject": row["project_id"] or "unassigned",
                "categories": "review"
                if (row["session_id"], row["client_message_id"]) in links
                else "ordinary",
            }
            for group, key in keys.items():
                add(groups[group].setdefault(key, empty()), usage, cost)

        def wire(value):
            return {
                **value,
                "cost": str(value["cost"]) if value["cost"] is not None else None,
            }

        return {
            "currency": table.output_currency,
            "priceCurrency": table.currency,
            "exchangeRate": (
                str(table.factor) if table.factor is not None else None
            ),
            "exchangeRateSource": table.exchange_rate_source,
            "estimated": True,
            "range": period,
            "totals": wire(total),
            **{
                name: [
                    {
                        "key": key,
                        **(
                            {"label": names.get(key, key)}
                            if name == "byProject"
                            else {}
                        ),
                        **wire(value),
                    }
                    for key, value in sorted(values.items())
                ]
                for name, values in groups.items()
            },
        }

    async def dsh_balance_sources(self, user_id):
        async with self._engine.connect() as conn:
            rows = (
                await conn.execute(
                    select(
                        db.device_runtimes.c.connector_id,
                        db.device_runtimes.c.runtime_id,
                    )
                    .join(
                        db.connectors,
                        db.connectors.c.id == db.device_runtimes.c.connector_id,
                    )
                    .where(
                        db.connectors.c.user_id == user_id,
                        db.connectors.c.revoked == 0,
                        db.device_runtimes.c.runtime_type == "dsh",
                        db.device_runtimes.c.config_json.is_not(None),
                    )
                )
            ).all()
        return [{"connectorId": row[0], "runtimeId": row[1]} for row in rows]
