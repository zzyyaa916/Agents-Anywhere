"""Official slider contract, provider absolute deadlines and real PG consumption gates."""

import asyncio
from types import SimpleNamespace

import pytest
from auto_reset_support import running_codex
from test_ui_backend import api, device

from agent_server.core.ui_settings import auto_reset_due
from agent_server.services.codex_credits import CodexCreditsService


@pytest.fixture(autouse=True)
def _assume_trusted_execution_proof(monkeypatch):
    """These tests cover the gates behind the execution-proof gate, as if a trusted
    per-execution proof existed. The real default (no proof -> never automatic)
    is covered by test_auto_consume_restriction.py (A-7/A-8 plan 1)."""
    from agent_server.services import codex_credits

    monkeypatch.setattr(codex_credits, "trusted_execution_proof", lambda reading: True)


__all__ = ["api", "device"]
NOW = 1796464984.1246083


def reading(remaining=8, hours=48, **window):
    return {
        "freshness": {"receivedAt": NOW, "sampleAgeSeconds": 0},
        "windows": [
            {
                "kind": "weekly",
                "remainingPercent": remaining,
                "resetsAt": NOW * 1000 + hours * 3600000,
                "resetTimeSource": "provider",
                **window,
            }
        ],
    }


@pytest.mark.parametrize(
    "remaining,hours,quota,minimum,expected",
    [
        (8, 48, 8, 48, True),
        (5, 60, 8, 48, True),
        (9, 72, 8, 48, False),
        (1, 47, 8, 48, False),
        (0, 48, 8, 48, True),
        (0, 48, 0, 48, True),
        (0.001, 48, 0, 48, False),
        (1, 120, 10, 120, True),
        (1, 119.999999, 10, 120, False),
        (1, 48 - 1 / 3600000, 1, 48, False),
        (1, 48 + 1 / 3600000, 1, 48, True),
        (0, 0.000001, 0, 0, True),
        (0, 0, 0, 0, False),
        (0, -1, 0, 0, False),
        (0, 120, 0, 120, True),
        (10, 48, 10, 48, True),
        (10.001, 48, 10, 48, False),
        (-1, 48, 1, 48, False),
        (True, 48, 1, 48, False),
        (float("nan"), 48, 1, 48, False),
    ],
)
def test_exact_business_thresholds(remaining, hours, quota, minimum, expected):
    assert auto_reset_due(reading(remaining, hours), NOW, quota, minimum) is expected


@pytest.mark.parametrize(
    "patch",
    [
        {"resetsAt": None},
        {"resetsAt": float("nan")},
        {"resetsAt": float("inf")},
        {"resetsAt": True},
        {"resetsAt": "1799999999999"},
        {"resetTimeSource": None},
        {"resetTimeSource": "device"},
        {"kind": "five_hour"},
    ],
)
def test_invalid_or_unproven_deadline_cannot_consume(patch):
    assert not auto_reset_due(reading(**patch), NOW, 10, 0)


@pytest.mark.parametrize(
    "field,invalid",
    [
        ("autoResetWeeklyRemainingPercent", -1),
        ("autoResetWeeklyRemainingPercent", 11),
        ("autoResetMinHoursUntilWeeklyReset", -1),
        ("autoResetMinHoursUntilWeeklyReset", 121),
        *[
            (f, v)
            for f in (
                "autoResetWeeklyRemainingPercent",
                "autoResetMinHoursUntilWeeklyReset",
            )
            for v in (None, True, False, 1.5, "1", [], {}, float("inf"), float("nan"))
        ],
        ("autoConsumeResetCredit", None),
        ("autoConsumeResetCredit", 1),
    ],
)
def test_http_rejects_invalid_values_without_saving(device, field, invalid):
    d = device
    before = d.client.get("/api/v2/preferences/ai", headers=d.headers).json()
    # JSON cannot encode NaN/Infinity; raw request verifies the server's boundary too.
    import json

    response = d.client.patch(
        "/api/v2/preferences/ai",
        headers={**d.headers, "Content-Type": "application/json"},
        content=json.dumps({field: invalid}),
    )
    assert response.status_code == 422, response.text
    assert d.client.get("/api/v2/preferences/ai", headers=d.headers).json() == before


def test_real_pg_settings_merge_zero_close_and_reopen(device):
    d = device
    path = "/api/v2/preferences/ai"
    original = d.client.get(path, headers=d.headers).json()
    assert original["autoConsumeResetCredit"] is False
    assert original["autoResetWeeklyRemainingPercent"] == 1
    assert original["autoResetMinHoursUntilWeeklyReset"] == 48
    for patch in [
        {
            "autoConsumeResetCredit": True,
            "autoResetWeeklyRemainingPercent": 0,
            "autoResetMinHoursUntilWeeklyReset": 0,
        },
        {"autoConsumeResetCredit": False},
        {"autoResume": False},
        {"autoConsumeResetCredit": True},
    ]:
        result = d.client.patch(path, headers=d.headers, json=patch)
        assert result.status_code == 200, result.text
        assert result.json()["autoResetWeeklyRemainingPercent"] == 0
        assert result.json()["autoResetMinHoursUntilWeeklyReset"] == 0
    assert d.client.get(path, headers=d.headers).json()["autoResume"] is False

    async def concurrent():
        await asyncio.gather(
            d.store.set_ai_preferences(d.user, {"autoResetWeeklyRemainingPercent": 8}),
            d.store.set_ai_preferences(
                d.user, {"autoResetMinHoursUntilWeeklyReset": 120}
            ),
        )

    asyncio.run(concurrent())
    saved = d.client.get(path, headers=d.headers).json()
    assert (
        saved["autoResetWeeklyRemainingPercent"],
        saved["autoResetMinHoursUntilWeeklyReset"],
    ) == (8, 120)
    assert d.client.get(path).status_code == 401


@pytest.mark.parametrize(
    "scenario,expected",
    [
        ("running", 1),
        ("external_running", 0),  # No AA active run to authorize a debit.
        ("idle", 0),
        ("stopped", 0),
        ("waiting_approval", 0),
        ("limited", 0),
        ("missing_execution", 0),
        ("other_account", 0),
        ("old_protocol", 0),
        ("missing_consumption_identity", 0),
        ("wrong_consumption_identity", 0),
        ("stale", 0),
        ("no_card", 0),
        ("used_card", 0),
        ("expired_card", 0),
        ("quota_above", 0),
        ("too_soon", 0),
        ("disabled", 0),
        ("missing_time", 0),
        ("unknown_time_source", 0),
        ("unknown_outcome", 1),
        ("consume_failure", 1),
    ],
)
def test_real_pg_runtime_account_and_all_gates(device, scenario, expected):
    async def run():
        d = device
        executions = await running_codex(d)
        sid = executions[0]["sessionId"]
        if scenario in {"idle", "waiting_approval", "limited"}:
            await d.store.set_session_status(sid, scenario)
        if scenario in {"stopped", "external_running"}:
            await d.store.clear_active_run(sid)
        if scenario == "stopped":
            await d.store.set_session_status(sid, "idle")
        calls = []

        async def sources(user):
            return {"a" * 64: {"connector_id": d.connector, "runtime_id": "codex"}}

        async def request(connector, method, params, **kwargs):
            if method == "codexUsage.consume":
                calls.append(params)
                assert (
                    params["automatic"] is True and params["executions"] == executions
                    and params["expectedConsumptionIdentity"]["accountKey"] == "a" * 64
                )
                if scenario == "consume_failure":
                    raise ConnectionError("synthetic ambiguous response")
                return {
                    "outcome": "result_unknown"
                    if scenario == "unknown_outcome"
                    else "reset"
                }
            window = reading(
                9 if scenario == "quota_above" else 8,
                47 if scenario == "too_soon" else 48,
            )["windows"]
            if scenario == "missing_time":
                window[0]["resetsAt"] = None
            if scenario == "unknown_time_source":
                window[0].pop("resetTimeSource")
            return {
                "status": "available",
                "ageSeconds": 121 if scenario == "stale" else 0,
                "consumptionIdentity": None if scenario == "missing_consumption_identity" else {
                    "accountKey": ("b" if scenario == "wrong_consumption_identity" else "a") * 64,
                    "accountId": "workspace-a", "userId": "user-a"},
                "runningExecutions": []
                if scenario == "missing_execution"
                else executions,
                "windows": window,
                "resetCredits": {
                    "available": 0 if scenario == "no_card" else 1,
                    "credits": [
                        {
                            "id": "safe-card",
                            "status": "used"
                            if scenario == "used_card"
                            else "available",
                            "expiresAt": (NOW - 1) * 1000
                            if scenario == "expired_card"
                            else None,
                        }
                    ],
                },
                **({"ageSeconds": None} if scenario == "old_protocol" else {}),
            }

        if scenario == "other_account":
            from sqlalchemy import update

            from agent_server.infra.db import schema as db

            async with d.store._engine.begin() as conn:
                await conn.execute(
                    update(db.account_usage_sources).values(account_key="b" * 64)
                )
        service = CodexCreditsService(
            d.store, SimpleNamespace(request=request), clock=lambda: NOW
        )
        service.sources = sources
        await d.store.set_ai_preferences(
            d.user,
            {
                "autoConsumeResetCredit": scenario != "disabled",
                "autoResetWeeklyRemainingPercent": 8,
                "autoResetMinHoursUntilWeeklyReset": 48,
            },
        )
        await asyncio.gather(service.automatic(d.user), service.automatic(d.user))
        await service.automatic(d.user)
        assert len(calls) == expected
        notes = await d.store.notifications(d.user)
        assert len(notes) == (
            expected if scenario not in {"unknown_outcome", "consume_failure"} else 0
        )

    asyncio.run(run())


def test_real_pg_manual_and_automatic_share_credit_lock(device):
    async def run():
        d = device
        executions = await running_codex(d)
        calls = []

        async def sources(user):
            return {"a" * 64: {"connector_id": d.connector, "runtime_id": "codex"}}

        async def request(connector, method, params, **kwargs):
            if method == "codexUsage.consume":
                calls.append(params)
                await asyncio.sleep(0.05)
                return {"outcome": "reset"}
            return {
                "status": "available",
                "ageSeconds": 0,
                "consumptionIdentity": {"accountKey": "a" * 64, "accountId": "workspace-a", "userId": "user-a"},
                "runningExecutions": executions,
                "windows": reading(0, 120)["windows"],
                "resetCredits": {
                    "available": 1,
                    "credits": [{"id": "shared-card", "status": "available"}],
                },
            }

        svc = CodexCreditsService(
            d.store, SimpleNamespace(request=request), clock=lambda: NOW
        )
        svc.sources = sources
        await d.store.set_ai_preferences(d.user, {"autoConsumeResetCredit": True})
        await asyncio.gather(
            svc.automatic(d.user),
            svc.consume(d.user, "a" * 64, "shared-card", "manual-shared-card"),
        )
        await svc.consume(d.user, "a" * 64, "shared-card", "manual-another-key")
        await svc.automatic(d.user)
        assert len(calls) == 1, (
            "same card must not be debited twice under different request keys"
        )
        assert len(await d.store.notifications(d.user)) <= 1

    asyncio.run(run())


def test_real_pg_two_accounts_can_consume_their_own_identically_named_cards(device):
    from test_connector_deletion import create_device

    async def run():
        d = device
        second = SimpleNamespace(
            store=d.store,
            user=d.user,
            connector=create_device(d.client, d.headers, "Second isolated Codex"),
        )
        first_runs = await running_codex(d, "a" * 64)
        second_runs = await running_codex(second, "b" * 64)
        identities = {
            d.connector: ("a" * 64, first_runs),
            second.connector: ("b" * 64, second_runs),
        }
        calls = []

        async def sources(user):
            return {
                key: {"connector_id": connector, "runtime_id": "codex"}
                for connector, (key, _) in identities.items()
            }

        async def request(connector, method, params, **kwargs):
            key, executions = identities[connector]
            assert params["accountKey"] == key
            if method == "codexUsage.consume":
                assert params["executions"] == executions
                calls.append((connector, key))
                return {"outcome": "reset"}
            return {
                "status": "available",
                "ageSeconds": 0,
                "consumptionIdentity": {"accountKey": key, "accountId": "workspace-" + key[0], "userId": "user-" + key[0]},
                "runningExecutions": executions,
                "windows": reading(0, 120)["windows"],
                "resetCredits": {
                    "available": 1,
                    "credits": [{"id": "same-provider-card-id", "status": "available"}],
                },
            }

        svc = CodexCreditsService(
            d.store, SimpleNamespace(request=request), clock=lambda: NOW
        )
        svc.sources = sources
        await d.store.set_ai_preferences(d.user, {"autoConsumeResetCredit": True})
        await asyncio.gather(svc.automatic(d.user), svc.automatic(d.user))
        assert sorted(calls) == sorted(
            (connector, key) for connector, (key, _) in identities.items()
        )
        assert len(await d.store.notifications(d.user)) == 2

    asyncio.run(run())


def test_consumption_identity_is_internal_and_not_in_public_account_payload():
    from agent_server.api.ui_settings import _reset_credit_account

    value = _reset_credit_account({"accountKey": "a" * 64, "consumptionIdentity": {
        "accountKey": "a" * 64, "accountId": "private-workspace", "userId": "private-user"}})
    assert "consumptionIdentity" not in value
    assert "private-workspace" not in str(value)
