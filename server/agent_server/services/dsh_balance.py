from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation


def normalized(value):
    try:
        if value.get("status") not in {"available", "insufficient"}:
            raise ValueError("unknown")
        key = value["accountKey"]
        if (
            not isinstance(key, str)
            or len(key) != 64
            or any(c not in "0123456789abcdef" for c in key)
        ):
            raise ValueError("account")
        balances = []
        for row in value["balances"]:
            total = Decimal(row["total"])
            if row["currency"] not in {"USD", "CNY"} or not total.is_finite():
                raise ValueError("balance")
            balances.append({"currency": row["currency"], "total": str(total)})
        if not balances:
            raise ValueError("empty balance")
        positive = any(Decimal(r["total"]) > 0 for r in balances) and all(
            Decimal(r["total"]) >= 0 for r in balances
        )
        return {
            "status": value["status"] if positive else "insufficient",
            "accountKey": key,
            "balances": balances,
        }
    except (ValueError, TypeError, KeyError, AttributeError, InvalidOperation):
        return {"status": "unknown", "accountKey": None, "balances": []}


class DshBalanceService:
    def __init__(self, store, rpc):
        self.store, self.rpc = store, rpc
        self.cache = {}
        self.pending = {}

    async def get(
        self,
        connector_id,
        runtime_id,
        *,
        user_id,
        force=False,
        session_id=None,
        external_session_id=None,
    ):
        sources = await self.store.dsh_balance_sources(user_id)
        if (connector_id, runtime_id) not in {
            (r["connectorId"], r["runtimeId"]) for r in sources
        }:
            raise KeyError("runtime not owned")
        key = (user_id, connector_id, runtime_id, session_id, external_session_id)
        cached = self.cache.get(key)
        if not force and cached and cached[0] > time.monotonic():
            return cached[1]
        task = self.pending.get(key)
        if task is None:
            task = asyncio.create_task(self._read(key))
            self.pending[key] = task
        return await asyncio.shield(task)

    async def _read(self, key):
        _, connector_id, runtime_id, session_id, external_session_id = key
        try:
            value = {"status": "unknown"}
            try:
                if await asyncio.wait_for(self.rpc.is_online(connector_id), 3):
                    value = await asyncio.wait_for(
                        self.rpc.request(
                            connector_id,
                            "accountUsage.balance",
                            {
                                "runtimeId": runtime_id,
                                **(
                                    {
                                        "sessionId": session_id,
                                        "externalSessionId": external_session_id,
                                    }
                                    if external_session_id
                                    else {}
                                ),
                            },
                            timeout=12,
                        ),
                        13,
                    )
            except Exception:  # noqa: BLE001 - never retain positive recovery on failed reads
                value = {"status": "unknown"}
            result = {
                **normalized(value),
                "connectorId": connector_id,
                "runtimeId": runtime_id,
                "checkedAt": datetime.now(UTC).isoformat(),
            }
            if len(self.cache) >= 512:
                self.cache.clear()
            self.cache[key] = (time.monotonic() + 60, result)
            return result
        finally:
            self.pending.pop(key, None)

    async def list(self, user_id, *, force=False):
        sources = await self.store.dsh_balance_sources(user_id)
        return await asyncio.gather(
            *(
                self.get(r["connectorId"], r["runtimeId"], user_id=user_id, force=force)
                for r in sources
            )
        )
