"""A-7/A-8 plan 1 (user ruling 2026-12-08), real default with no stubs:
without a trusted per-execution account proof the Server never consumes a
reset credit automatically, whatever the Connector reports; manual consumption
and the saved automatic settings keep working.
"""

import asyncio
from types import SimpleNamespace

from auto_reset_support import running_codex
from test_ui_backend import api, device

from agent_server.services import codex_credits
from agent_server.services.codex_credits import CodexCreditsService

__all__ = ["api", "device"]

NOW = 1796464984.1246083
IDENTITY_A = {"accountKey": "a" * 64, "accountId": "workspace-a", "userId": "user-a"}


def perfect_reading(executions, identity=IDENTITY_A, **extra):
    """Every gate other than execution proof would pass with this reading."""
    return {"status": "available", "ageSeconds": 0, "consumptionIdentity": identity,
            "runningExecutions": executions,
            "windows": [{"kind": "weekly", "resetTimeSource": "provider", "remainingPercent": 0,
                         "resetsAt": (NOW + 4 * 86400) * 1000}],
            "resetCredits": {"available": 1, "credits": [{"id": "card", "status": "available"}]}, **extra}


def service_for(d, reply):
    calls = []

    async def sources(user):
        return {"a" * 64: {"connector_id": d.connector, "runtime_id": "codex"}}

    async def request(connector, method, params, **kwargs):
        calls.append((method, params))
        if method == "codexUsage.consume":
            return {"outcome": "reset"}
        return reply

    service = CodexCreditsService(d.store, SimpleNamespace(request=request), clock=lambda: NOW)
    service.sources = sources
    return service, calls


def consumes(calls):
    return [p for m, p in calls if m == "codexUsage.consume"]


def test_no_trusted_execution_proof_exists():
    assert codex_credits.trusted_execution_proof(perfect_reading([{"sessionId": "s", "turnId": "t"}])) is False
    assert codex_credits.auto_consume_restriction() == "execution_identity_unverified"


def test_bound_execution_with_matching_identity_is_still_refused(device):
    # Covers: same account before/after, un-notified A->B->A (indistinguishable
    # from this reading), late identity reads and reconnects: all report a
    # bound, matching execution, none is execution proof.
    async def run():
        d = device
        executions = await running_codex(d)
        service, calls = service_for(d, perfect_reading(executions))
        await d.store.set_ai_preferences(d.user, {"autoConsumeResetCredit": True})
        await service.automatic(d.user)
        assert consumes(calls) == []
        assert await d.store.notifications(d.user) == []
    asyncio.run(run())


def test_unknown_or_cross_account_and_legacy_readings_are_refused(device):
    async def run():
        d = device
        executions = await running_codex(d)
        await d.store.set_ai_preferences(d.user, {"autoConsumeResetCredit": True})
        for reply in (
            perfect_reading(executions, identity=None),                                  # unknown
            perfect_reading(executions, identity={**IDENTITY_A, "accountKey": "b" * 64}),  # other account
            {k: v for k, v in perfect_reading(executions).items() if k != "consumptionIdentity"},  # old Connector
            perfect_reading([]),                                                         # no execution
        ):
            service, calls = service_for(d, reply)
            await service.automatic(d.user)
            assert consumes(calls) == []
    asyncio.run(run())


def test_direct_automatic_consume_call_is_refused_before_any_rpc(device):
    async def run():
        d = device
        executions = await running_codex(d)
        await d.store.set_ai_preferences(d.user, {"autoConsumeResetCredit": True})
        context = {"connectorId": d.connector, "runtimeId": "codex", "consumptionIdentity": IDENTITY_A,
                   **perfect_reading(executions), "available": 1,
                   "credits": [{"id": "card", "status": "available"}]}
        service, calls = service_for(d, perfect_reading(executions))
        result = await service.consume(d.user, "a" * 64, "card", "auto-direct", automatic=True, context=context)
        assert result == {"outcome": "unavailable"}
        assert consumes(calls) == []
    asyncio.run(run())


def test_concurrent_automatic_runs_never_consume(device):
    async def run():
        d = device
        executions = await running_codex(d)
        await d.store.set_ai_preferences(d.user, {"autoConsumeResetCredit": True})
        service, calls = service_for(d, perfect_reading(executions))
        await asyncio.gather(*(service.automatic(d.user) for _ in range(8)))
        assert consumes(calls) == []
    asyncio.run(run())


def test_manual_consume_still_works(device):
    async def run():
        d = device
        await running_codex(d)
        service, calls = service_for(d, perfect_reading([]))
        assert await service.consume(d.user, "a" * 64, "card", "manual-key") == {"outcome": "reset"}
        sent = consumes(calls)
        assert len(sent) == 1 and "automatic" not in sent[0]
    asyncio.run(run())


def test_settings_persist_and_report_the_restriction(device):
    d = device
    saved = d.client.patch("/api/v2/preferences/ai", headers=d.headers, json={
        "autoConsumeResetCredit": True, "autoResetWeeklyRemainingPercent": 5,
        "autoResetMinHoursUntilWeeklyReset": 72})
    assert saved.status_code == 200, saved.text
    body = d.client.get("/api/v2/preferences/ai", headers=d.headers).json()
    assert body["autoConsumeResetCredit"] is True
    assert body["autoResetWeeklyRemainingPercent"] == 5
    assert body["autoResetMinHoursUntilWeeklyReset"] == 72
    assert body["autoConsumeRestriction"] == "execution_identity_unverified"
    assert saved.json()["autoConsumeRestriction"] == "execution_identity_unverified"
    # The read-only field cannot be written.
    assert d.client.patch("/api/v2/preferences/ai", headers=d.headers,
                          json={"autoConsumeRestriction": None}).status_code == 422
