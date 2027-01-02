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


def test_metered_file_turn_consumes_once_and_keeps_proof_internal(device):
    async def run():
        d = device
        executions = await running_codex(d)
        executions[0]["proof"] = "linux-file-turn-v1"
        service, calls = service_for(d, perfect_reading(executions))
        await service.automatic(d.user)
        assert not consumes(calls)
        await d.store.set_ai_preferences(d.user, {"autoConsumeResetCredit": True})
        await service.automatic(d.user)
        await service.automatic(d.user)
        assert len(consumes(calls)) == 1
        debit = consumes(calls)[0]
        assert debit["expectedConsumptionIdentity"] == IDENTITY_A
        assert debit["executions"] == executions
        assert debit["weeklyGuard"] == {
            "resetsAt": (NOW + 4 * 86400) * 1000, "remainingPercent": 1, "minHours": 48,
        }
        from agent_server.api.ui_settings import _reset_credit_account
        view = _reset_credit_account((await service.readings(d.user))[0])
        assert view["executionConfirmed"] is True
        assert not {"runningExecutions", "consumptionIdentity", "freshness"} & view.keys()
    asyncio.run(run())


def test_metered_turn_with_incorrect_device_session_or_legacy_evidence_is_refused(device):
    async def run():
        d = device
        executions = await running_codex(d)
        await d.store.set_ai_preferences(d.user, {"autoConsumeResetCredit": True})
        for change in ({"turnId": ""}, {"sessionId": "wrong"}, {"proof": "unknown"}):
            row = {**executions[0], "proof": "linux-file-turn-v1", **change}
            service, calls = service_for(d, perfect_reading([row]))
            await service.automatic(d.user)
            assert not consumes(calls)
        await d.store.clear_active_run(executions[0]["sessionId"])
        executions[0]["proof"] = "linux-file-turn-v1"
        service, calls = service_for(d, perfect_reading(executions))
        await service.automatic(d.user)
        assert not consumes(calls)
    asyncio.run(run())


def test_real_saved_sliders_drive_automatic_use(device):
    d = device
    executions = asyncio.run(running_codex(d))
    executions[0]["proof"] = "linux-file-turn-v1"
    sample = perfect_reading(executions)
    sample["windows"][0].update(remainingPercent=5, resetsAt=(NOW + 48 * 3600) * 1000)
    service, calls = service_for(d, sample)

    def configure(**settings):
        response = d.client.patch("/api/v2/preferences/ai", headers=d.headers, json=settings)
        assert response.status_code == 200
        asyncio.run(service.automatic(d.user))

    configure(autoConsumeResetCredit=True, autoResetWeeklyRemainingPercent=4, autoResetMinHoursUntilWeeklyReset=49)
    assert not consumes(calls)
    configure(autoResetWeeklyRemainingPercent=5)
    assert not consumes(calls)
    configure(autoResetMinHoursUntilWeeklyReset=48)
    assert len(consumes(calls)) == 1
    assert consumes(calls)[0]["weeklyGuard"]["remainingPercent"] == 5
    assert consumes(calls)[0]["weeklyGuard"]["minHours"] == 48
    configure(autoResetWeeklyRemainingPercent=10)
    assert len(consumes(calls)) == 1


def test_remote_account_falls_back_on_read_only_and_never_needs_windows():
    async def run():
        key = "a" * 64
        calls = []

        async def sources(user):
            return [{"account_key": key, "connector_id": node, "runtime_id": "codex", "runtime_type": "codex"}
                    for node in ("windows", "instabox", "tokyo")]

        async def online(node):
            return node != "windows"

        async def request(node, method, params, **kwargs):
            calls.append((node, method))
            if node == "instabox":
                return {"status": "unavailable"}
            return perfect_reading([])

        svc = CodexCreditsService(SimpleNamespace(account_usage_sources=sources),
                                  SimpleNamespace(is_online=online, request=request))
        rows = await svc.readings("user")
        assert calls == [("instabox", "codexUsage.read"), ("tokyo", "codexUsage.read")]
        assert len(rows) == 1 and rows[0]["connectorId"] == "tokyo" and rows[0]["available"] == 1

    asyncio.run(run())


def test_auto_reset_switched_same_device_rechecks_account_and_rejects_late_result(device):
    from agent_server.core.account_usage import UsageIdentity
    from agent_server.services.account_usage import AccountUsageService
    from agent_server.services.session_run import SessionRunService

    async def run():
        d = device
        executions = await running_codex(d)
        executions[0]["proof"] = "linux-file-turn-v1"
        source = next(s for s in await d.store.account_usage_sources(d.user)
                      if s["connector_id"] == d.connector and s["runtime_id"] == "codex")
        pending = await d.store.claim_usage_discovery(source, NOW)
        assert pending
        identity_b = {"accountKey": "b" * 64, "userId": "user-b", "accountId": "workspace-b"}
        calls = []

        async def online(connector):
            return connector == d.connector

        async def request(connector, method, params, **kwargs):
            calls.append((method, params))
            if method == "accountUsage.identify":
                return {"runtime": "codex", "accountKey": identity_b["accountKey"]}
            if method == "accountUsage.collect":
                return {"runtime": "codex", "accountKey": identity_b["accountKey"], "errorCode": "unavailable"}
            if method == "codexUsage.consume":
                return {"outcome": "reset"}
            assert method == "codexUsage.read"
            return perfect_reading(executions, identity_b)

        rpc = SimpleNamespace(is_online=online, request=request)
        dispatch = SessionRunService(d.store, rpc, None)
        # Cached A cannot authorize an observed B login on the same connector.
        await d.store.set_ai_preferences(d.user, {"autoConsumeResetCredit": True})
        credits = CodexCreditsService(d.store, rpc, clock=lambda: NOW + 1)
        await credits.automatic(d.user)
        assert not consumes(calls)
        assert await dispatch._codex_account_binding(d.user, d.connector, "codex")
        await AccountUsageService(d.store, rpc, clock=lambda: NOW + 1).refresh(d.user)
        assert [k for k, _ in calls].count("accountUsage.identify") == 1
        await d.store.save_usage_identity(
            source, UsageIdentity(runtime="codex", account_key="a" * 64), claim=pending,
        )
        assert list(await credits.sources(d.user)) == [identity_b["accountKey"]]
        await credits.automatic(d.user)
        await credits.automatic(d.user)
        assert len(consumes(calls)) == 1
        debit = consumes(calls)[0]
        assert debit["accountKey"] == identity_b["accountKey"]
        assert debit["expectedConsumptionIdentity"] == identity_b
        assert debit["executions"] == executions

    asyncio.run(run())
