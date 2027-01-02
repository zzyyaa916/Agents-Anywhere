import hashlib
import math
import time

from loguru import logger

from agent_server.core.ui_settings import CreditOutcome, auto_reset_due

EXECUTION_MODE = "linux-file-turn-v1"
AUTO_CONSUME_RESTRICTION = "execution_identity_unverified"


def trusted_execution_proof(reading) -> bool:
    """Only the execution host can attest usage. Legacy login snapshots never qualify."""
    rows = reading.get("runningExecutions") if isinstance(reading, dict) else None
    return isinstance(rows, list) and bool(rows) and all(
        isinstance(row, dict) and row.get("proof") == EXECUTION_MODE
        and all(isinstance(row.get(k), str) and 0 < len(row[k].strip()) <= 256
                for k in ("sessionId", "turnId"))
        for row in rows
    )


def auto_consume_restriction() -> str | None:
    return AUTO_CONSUME_RESTRICTION if not trusted_execution_proof(None) else None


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
            if source["runtime_type"] != "codex" or not key or not await self.rpc.is_online(source["connector_id"]):
                continue
            if key not in selected:
                selected[key] = {**source, "alternatives": []}
            else:
                selected[key]["alternatives"].append(source)
        return selected

    async def _read_source(self, key, primary):
        # Fallback is read-only. No quota or credential evidence is combined across devices.
        for source in (primary, *primary.get("alternatives", ())):
            started = self.monotonic()
            try:
                reading = await self.rpc.request(
                    source["connector_id"],
                    "codexUsage.read",
                    {"runtimeId": source["runtime_id"], "accountKey": key, "includeRunning": True},
                    timeout=70,
                )
            except Exception:  # credentials/upstream errors stay on the device
                continue
            if isinstance(reading, dict) and reading.get("status") == "available":
                return source, started, reading
        return primary, self.monotonic(), {"status": "unavailable"}

    async def readings(self, user_id):
        rows = []
        for key, primary in (await self.sources(user_id)).items():
            source, started, reading = await self._read_source(key, primary)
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
                    "runningExecutions": reading.get("runningExecutions", []),
                    "consumptionIdentity": reading.get("consumptionIdentity"),
                    **freshness,
                    "available": (reading.get("resetCredits") or {}).get("available"),
                    "credits": (reading.get("resetCredits") or {}).get("credits", []),
                }
            )
        return rows

    async def consume(self, user_id, account_key, credit_id, key, *, automatic=False, context=None):
        saved = await self.store.codex_reset_receipt(
            user_id, key, account_key, credit_id
        )
        if saved is not None:
            return saved
        source = (await self.sources(user_id)).get(account_key)
        if source is None:
            raise KeyError(account_key)
        expected = None
        if not automatic and source.get("alternatives"):
            # A manual request identifies the card, never a device to try debiting in turn.
            source, _, reading = await self._read_source(account_key, source)
            if not any(c.get("id") == credit_id for c in (reading.get("resetCredits") or {}).get("credits", [])):
                return {"outcome": "unavailable"}
        if automatic:
            if not context or context.get("accountKey") != account_key:
                return {"outcome": "unavailable"}
            source = next((s for s in (source, *source.get("alternatives", ()))
                           if (s["connector_id"], s["runtime_id"]) ==
                           (context.get("connectorId"), context.get("runtimeId"))), None)
            if source is None:
                return {"outcome": "unavailable"}
            identity = context.get("consumptionIdentity")
            if not isinstance(identity, dict) or identity.get("accountKey") != account_key:
                return {"outcome": "unavailable"}
            expected = await self._automatic_config(user_id, context)
            if expected is None:
                return {"outcome": "unavailable"}
            if not any(c.get("id") == credit_id for c in self._usable_credits(context, self.clock())):
                return {"outcome": "unavailable"}
            weekly = next((w for w in context["windows"] if auto_reset_due(
                {**context, "windows": [w]}, self.clock(), expected["autoResetWeeklyRemainingPercent"],
                expected["autoResetMinHoursUntilWeeklyReset"])), None)
            if weekly is None:
                return {"outcome": "unavailable"}
            guard = {"resetsAt": weekly["resetsAt"], "remainingPercent": expected["autoResetWeeklyRemainingPercent"],
                     "minHours": expected["autoResetMinHoursUntilWeeklyReset"]}
        existing = await self.store.begin_codex_reset(
            user_id, account_key, credit_id, key, automatic=automatic, expected_preferences=expected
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
                    **({"automatic": True, "executions": context["runningExecutions"], "weeklyGuard": guard,
                       "expectedConsumptionIdentity": context["consumptionIdentity"]} if automatic else {}),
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

    @staticmethod
    def _usable_credits(reading, now):
        available = reading.get("available")
        if type(available) not in {int, float} or not math.isfinite(available) or available < 1:
            return []
        return [c for c in reading.get("credits", []) if isinstance(c, dict)
                and isinstance(c.get("id"), str) and c["id"] and c.get("status") == "available"
                and (c.get("expiresAt") is None or (type(c["expiresAt"]) in {int, float}
                     and math.isfinite(c["expiresAt"]) and c["expiresAt"] > now * 1000))]

    async def _automatic_config(self, user_id, reading):
        # First gate, before preferences or any other evidence is considered.
        if not trusted_execution_proof(reading):
            return None
        prefs = await self.store.ai_preferences(user_id)
        if prefs.get("autoConsumeResetCredit") is not True or reading.get("status") != "available":
            return None
        identity = reading.get("consumptionIdentity")
        if (not isinstance(identity, dict) or set(identity) != {"accountKey", "accountId", "userId"}
                or identity["accountKey"] != reading.get("accountKey")
                or any(not isinstance(identity[key], str) or not identity[key] or len(identity[key]) > 512
                       or identity[key].strip() != identity[key] for key in ("accountId", "userId"))):
            return None
        if not self._usable_credits(reading, self.clock()):
            return None
        if not await self.store.has_running_codex(user_id, reading["accountKey"], reading["connectorId"],
                                                  reading["runtimeId"], reading.get("runningExecutions", [])):
            return None
        if not auto_reset_due(reading, self.clock(), prefs.get("autoResetWeeklyRemainingPercent"),
                              prefs.get("autoResetMinHoursUntilWeeklyReset")):
            return None
        return {key: prefs[key] for key in ("autoConsumeResetCredit", "autoResetWeeklyRemainingPercent",
                                           "autoResetMinHoursUntilWeeklyReset")}

    async def automatic(self, user_id):
        if (await self.store.ai_preferences(user_id)).get("autoConsumeResetCredit") is not True:
            return
        for reading in await self.readings(user_id):
            config = await self._automatic_config(user_id, reading)
            if config is None:
                continue
            credits = self._usable_credits(reading, self.clock())
            weekly = next((w for w in reading["windows"] if auto_reset_due(
                {**reading, "windows": [w]}, self.clock(), config["autoResetWeeklyRemainingPercent"],
                config["autoResetMinHoursUntilWeeklyReset"])), None)
            if weekly is None:
                continue
            key = "auto-" + hashlib.sha256(f"{reading['accountKey']}:{int(weekly['resetsAt'])}".encode()).hexdigest()
            if await self.store.codex_reset_receipt(user_id, key):
                continue
            await self.consume(user_id, reading["accountKey"], credits[0]["id"], key, automatic=True, context=reading)
