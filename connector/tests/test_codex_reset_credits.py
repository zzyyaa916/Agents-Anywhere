"""Antumi usage-parsing/auth test vectors, ported under Apache-2.0.

All HTTP uses MockTransport and all credentials are fake files. No real cards.
"""

import asyncio
import json

import httpx
import pytest

from connector.core.json_kv import JsonKeyValueStore
from connector.runtimes.codex.usage import (
    CREDITS_URL,
    USAGE_URL,
    CodexUsage,
    CodexUsageUnavailable,
    consume_request,
    parse_codex_usage,
    parse_consume_outcome,
    parse_reset_credits,
)


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setenv("AA_CONNECTOR_PROFILE", "")
    home = tmp_path / "account"
    home.mkdir()
    return home, JsonKeyValueStore(tmp_path / "state.json")


def test_antumi_window_vectors():
    result = parse_codex_usage(
        {
            "plan_type": "plus",
            "rate_limit": {
                "primary_window": {
                    "used_percent": 30,
                    "limit_window_seconds": 604800,
                    "reset_at": 1790000000,
                },
                "secondary_window": {
                    "used_percent": 8,
                    "limit_window_seconds": 18000,
                    "reset_at": 1789000000,
                },
            },
        }
    )
    assert result["plan"] == "plus"
    assert [
        (w["kind"], w["usedPercent"], w["resetsAt"]) for w in result["windows"]
    ] == [("weekly", 30, 1790000000000), ("five_hour", 8, 1789000000000)]
    result = parse_codex_usage(
        {
            "rate_limit": {
                "primary_window": {"used_percent": 130},
                "secondary_window": {"used_percent": -5, "limit_window_seconds": 7},
            }
        }
    )
    assert [w["usedPercent"] for w in result["windows"]] == [100, 0]
    assert parse_codex_usage({"rate_limit": "none"})["windows"] == []
    assert (
        parse_codex_usage({"rate_limit": {"primary_window": {"used_percent": True}}})[
            "windows"
        ]
        == []
    )


def test_antumi_credit_vectors():
    result = parse_reset_credits(
        {
            "available_count": 3,
            "credits": [
                {"status": "available", "expires_at": "2026-10-23T05:07:00+08:00"},
                {"status": "redeemed", "expires_at": "2026-09-01T00:00:00Z"},
                {
                    "id": "card-1",
                    "status": "AVAILABLE",
                    "expires_at": 1791272640,
                    "title": "Full reset (Weekly + 5 hr)",
                },
                {"status": "available", "expires_at": None},
            ],
        }
    )
    assert result["available"] == 3 and len(result["credits"]) == 3
    assert result["credits"][0]["expiresAt"] == 1791272640000
    assert (
        result["credits"][0]["id"] == "card-1"
        and result["credits"][-1]["expiresAt"] is None
    )
    assert (
        parse_reset_credits(
            {"credits": [{"status": "available", "expires_at": 1791272640000}]}
        )["available"]
        == 1
    )
    assert parse_reset_credits({}) is None and parse_reset_credits("nope") is None
    assert parse_reset_credits({"available_count": 0, "credits": []}) == {
        "available": 0,
        "credits": [],
    }


@pytest.mark.parametrize(
    "code,outcome",
    [
        ("reset", "reset"),
        ("nothing_to_reset", "nothing_to_reset"),
        ("no_credit", "no_credit"),
        ("already_redeemed", "already_used"),
    ],
)
def test_antumi_outcomes(code, outcome):
    assert parse_consume_outcome({"code": code}) == outcome
    assert consume_request("request-1", "RateLimitResetCredit_2c5c") == {
        "redeem_request_id": "request-1",
        "credit_id": "RateLimitResetCredit_2c5c",
        "credit_type": "usage_limit",
    }


def test_unknown_outcome_never_exposes_upstream_body():
    with pytest.raises(
        CodexUsageUnavailable, match="unrecognized_consume_result"
    ) as result:
        parse_consume_outcome({"code": "secret-account-value"})
    assert "secret-account-value" not in str(result.value)


@pytest.mark.parametrize(
    "auth,config",
    [
        ({"OPENAI_API_KEY": "fake-api-key"}, ""),
        (
            {"tokens": {"access_token": "fake-oauth"}},
            'model_provider="relay"\n[model_providers.relay]\nbase_url="https://relay.invalid/v1"\n',
        ),
        ({}, ""),
    ],
)
def test_api_key_and_native_relay_do_not_call_wham(local, auth, config):
    home, kv = local
    (home / "auth.json").write_text(json.dumps(auth))
    (home / "config.toml").write_text(config)

    def reject(request):
        pytest.fail("API key/native relay must not make a quota or consume request")

    usage = CodexUsage(kv, home=home, transport=httpx.MockTransport(reject))
    assert asyncio.run(usage.read())["status"] == "unavailable"
    assert asyncio.run(usage.consume("account", "card-1", "request-1")) == {
        "outcome": "unavailable"
    }


def test_read_supplements_credits_and_consume_replays_without_second_debit(local):
    home, kv = local
    (home / "auth.json").write_text(
        json.dumps(
            {"tokens": {"access_token": "fake-token", "account_id": "fake-account"}}
        )
    )
    calls = []

    def respond(request):
        calls.append(str(request.url))
        assert request.headers["Authorization"] == "Bearer fake-token"
        assert request.headers["ChatGPT-Account-Id"] == "fake-account"
        assert request.headers["originator"] == "Codex Desktop"
        if str(request.url) == USAGE_URL:
            return httpx.Response(
                200,
                json={
                    "plan_type": "plus",
                    "rate_limit_reset_credits": {"available_count": 1},
                },
            )
        if str(request.url) == CREDITS_URL:
            return httpx.Response(
                200, json={"credits": [{"id": "card-1", "status": "available"}]}
            )
        assert request.method == "POST" and str(request.url) == CREDITS_URL + "/consume"
        assert json.loads(request.content) == consume_request("request-1", "card-1")
        return httpx.Response(200, json={"code": "reset"})

    usage = CodexUsage(kv, home=home, transport=httpx.MockTransport(respond))
    assert asyncio.run(usage.read())["resetCredits"]["credits"][0]["id"] == "card-1"
    assert (
        asyncio.run(usage.consume("account", "card-1", "request-1"))["outcome"]
        == "reset"
    )
    restarted = CodexUsage(kv, home=home, transport=httpx.MockTransport(respond))
    assert (
        asyncio.run(restarted.consume("account", "card-1", "request-1"))["outcome"]
        == "reset"
    )
    assert calls.count(CREDITS_URL + "/consume") == 1
    with pytest.raises(CodexUsageUnavailable, match="idempotency_conflict"):
        asyncio.run(restarted.consume("account", "card-2", "request-1"))


def test_timeout_is_durable_unknown_and_never_retried(local):
    home, kv = local
    (home / "auth.json").write_text('{"tokens":{"access_token":"fake-token"}}')
    calls = []

    def timeout(request):
        calls.append(request)
        raise httpx.ReadTimeout("simulated-after-upstream-debit", request=request)

    usage = CodexUsage(kv, home=home, transport=httpx.MockTransport(timeout))
    for _ in range(2):
        assert asyncio.run(usage.consume("account", "card-1", "request-1")) == {
            "outcome": "result_unknown"
        }
    assert len(calls) == 1


def test_standalone_fixed_identity_helper_keeps_auth_local_and_replays_receipt(local):
    import os
    from unittest.mock import patch

    from connector.runtimes.codex.usage_protocol import run

    home, _ = local
    (home / "auth.json").write_text('{"tokens":{"access_token":"fake-native-token"}}')
    calls = []
    def fetch(url, tokens, payload=None):
        assert tokens["access_token"] == "fake-native-token"
        calls.append((url, payload))
        if url == USAGE_URL:
            return {"rate_limit_reset_credits": {"available_count": 1, "credits": [{"id": "fake-card", "status": "available"}]}}
        assert payload == consume_request("request-broker-1", "fake-card")
        return {"code": "already_redeemed"}
    reading = run({"action": "read"}, home=home, fetch=fetch)
    assert reading["resetCredits"]["available"] == 1
    assert "fake-native-token" not in json.dumps(reading)
    command = {"action": "consume", "creditId": "fake-card", "idempotencyKey": "request-broker-1"}
    receipt = home / ".aa-reset-receipts.sqlite3"
    with patch.object(os, "open", wraps=os.open) as opened:
        assert run(command, home=home, fetch=fetch) == {"outcome": "already_used"}
    opened.assert_any_call(receipt, os.O_CREAT | os.O_RDWR, 0o600)
    assert run(command, home=home, fetch=fetch) == {"outcome": "already_used"}
    assert len(calls) == 2
    assert receipt.is_file()
    if os.name == "posix":
        assert receipt.stat().st_mode & 0o077 == 0


def test_fixed_identity_helper_runs_without_connector_imports_or_real_credentials(local):
    import os
    import subprocess
    import sys
    from pathlib import Path

    from connector.runtimes.codex import usage_protocol

    home, _ = local
    (home / "auth.json").write_text('{"OPENAI_API_KEY":"fake-api-key"}')
    process = subprocess.run([sys.executable, "-I", str(Path(usage_protocol.__file__))],
        input='{"action":"read"}', text=True, capture_output=True, check=True,
        env={**os.environ, "CODEX_HOME": str(home)})
    assert json.loads(process.stdout)["status"] == "unavailable"
    assert "fake-api-key" not in process.stdout + process.stderr


def test_cached_age_uses_monotonic_time_despite_device_clock_changes(local):
    home, kv = local
    (home / "auth.json").write_text(json.dumps({"tokens": {"access_token": "fake-token", "account_id": "fake-account"}}))
    wall, elapsed, requests = [1796464984.1246083], [100.0], []
    def respond(request):
        requests.append(str(request.url))
        return httpx.Response(200, json={"rate_limit_reset_credits": {"available_count": 0}})
    usage = CodexUsage(kv, home=home, transport=httpx.MockTransport(respond),
                       clock=lambda: wall[0], monotonic=lambda: elapsed[0])
    first = asyncio.run(usage.read())
    assert first['ageSeconds'] == 0
    count = len(requests)
    wall[0] += 1000000
    elapsed[0] += 30
    cached = asyncio.run(usage.read())
    assert cached['ageSeconds'] == 30
    assert cached['fetchedAt'] == first['fetchedAt']
    assert len(requests) == count
    wall[0] -= 2000000
    elapsed[0] += 31
    renewed = asyncio.run(usage.read())
    assert renewed['ageSeconds'] == 0
    assert len(requests) > count


@pytest.mark.parametrize('invalid', ['bad-date', float('nan'), float('inf'), True])
def test_invalid_credit_expiry_is_not_repackaged_as_never_expiring(invalid):
    reading=parse_reset_credits({'available_count':1,'credits':[{'id':'invalid-card','status':'available','expires_at':invalid}]})
    assert not reading or not reading['credits']
