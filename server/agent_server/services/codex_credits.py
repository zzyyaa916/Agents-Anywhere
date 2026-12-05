import hashlib
import math
import time

from loguru import logger

from agent_server.core.ui_settings import CreditOutcome, auto_reset_due


class CodexCreditsService:
    def __init__(self, store, rpc, *, notify=None, refresh=None, clock=time.time, monotonic=time.monotonic):
        self.store, self.rpc, self.clock = store, rpc, clock
        self.notify, self.refresh = notify, refresh
        self.monotonic = monotonic

    async def sources(self, user_id):
        sources = await self.store.account_usage_sources(user_id)
        selected = {}
        for source in sources:
            key = source.get("account_key")
            if (
                source["runtime_type"] == "codex"
                and key
                and key not in selected
                and await self.rpc.is_online(source["connector_id"])
            ):
                selected[key] = source
        return selected

    async def readings(self, user_id):
        rows = []
        for key, source in (await self.sources(user_id)).items():
            started = self.monotonic()
            try:
                reading = await self.rpc.request(
                    source["connector_id"],
                    "codexUsage.read",
                    {"runtimeId": source["runtime_id"], "accountKey": key},
                    timeout=70,
                )
            except Exception:  # noqa: BLE001 -- credentials/upstream errors stay on the device.
                reading = {"status": "unavailable"}
            # Only this service stamps receipt time; never trust a remote receipt.
            freshness = {}
            if "ageSeconds" in reading:
                age = reading["ageSeconds"]
                elapsed = self.monotonic() - started
                valid = (type(age) in {int, float} and math.isfinite(age) and age >= 0
                         and math.isfinite(elapsed) and elapsed >= 0)
                freshness = {"freshness": {"receivedAt": self.clock(),
                             "sampleAgeSeconds": age + elapsed if valid else None}}
            rows.append(
                {
                    "accountKey": key,
                    "connectorId": source["connector_id"],
                    "runtimeId": source["runtime_id"],
                    "status": reading.get("status", "unavailable"),
                    "windows": reading.get("windows", []),
                    "fetchedAt": reading.get("fetchedAt"),
                    "plan": reading.get("plan"),
                    **freshness,
                    "available": (reading.get("resetCredits") or {}).get("available"),
                    "credits": (reading.get("resetCredits") or {}).get("credits", []),
                }
            )
        return rows

    async def consume(self, user_id, account_key, credit_id, key, *, automatic=False):
        saved = await self.store.codex_reset_receipt(
            user_id, key, account_key, credit_id
        )
        if saved is not None:
            return saved
        source = (await self.sources(user_id)).get(account_key)
        if source is None:
            raise KeyError(account_key)
        existing = await self.store.begin_codex_reset(
            user_id, account_key, credit_id, key, automatic=automatic
        )
        if existing is not None:
            return existing
        try:
            upstream_key = hashlib.sha256(
                f"{user_id}:{account_key}:{key}".encode()
            ).hexdigest()
            response = await self.rpc.request(
                source["connector_id"],
                "codexUsage.consume",
                {
                    "runtimeId": source["runtime_id"],
                    "accountKey": account_key,
                    "creditId": credit_id,
                    "idempotencyKey": upstream_key,
                },
                timeout=60,
            )
            outcome = CreditOutcome.model_validate(
                {"outcome": response.get("outcome", "unavailable")}
            ).outcome
        except Exception:  # noqa: BLE001 -- ambiguous debit is never retried with a new key.
            outcome = "result_unknown"
        await self.store.finish_codex_reset(user_id, key, outcome, automatic=automatic)
        try:
            if outcome in {"reset", "already_used", "no_credit"} and self.refresh:
                await self.store.invalidate_codex_usage(user_id, account_key)
                await self.refresh(user_id)
            if automatic and outcome == "reset" and self.notify:
                await self.notify(user_id)
        except Exception as error:  # noqa: BLE001 -- a known debit result must survive optional refresh failures.
            logger.debug("Codex reset refresh/notification unavailable: {}", type(error).__name__)
        return {"outcome": outcome}

    async def automatic(self, user_id):
        if not (await self.store.ai_preferences(user_id))["autoConsumeResetCredit"]:
            return
        for reading in await self.readings(user_id):
            now = self.clock()
            if reading["status"] != "available" or not auto_reset_due(reading, now):
                continue
            credits = [
                c
                for c in reading["credits"]
                if c.get("id")
                and (c.get("expiresAt") is None or c["expiresAt"] / 1000 > now)
            ]
            if not credits:
                continue
            weekly = next(w for w in reading["windows"] if w["kind"] == "weekly")
            key = (
                "auto-"
                + hashlib.sha256(
                    f"{reading['accountKey']}:{int(weekly['resetsAt'])}".encode()
                ).hexdigest()
            )
            if await self.store.codex_reset_receipt(user_id, key):
                continue
            await self.consume(
                user_id, reading["accountKey"], credits[0]["id"], key, automatic=True
            )
