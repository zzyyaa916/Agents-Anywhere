import math

from agent_server.api.ui_settings import _iso_timestamp, _reset_credit_account


def test_connector_millisecond_timestamps_are_normalized_to_iso():
    assert _iso_timestamp(1791272640000) == "2026-10-06T07:44:00Z"
    assert _iso_timestamp("2026-12-26T00:00:00Z") == "2026-12-26T00:00:00Z"
    assert _iso_timestamp(None) is None
    assert math.isnan(_iso_timestamp(float("nan")))


def test_reset_credit_account_normalizes_credits_and_fetched_at():
    account = _reset_credit_account(
        {
            "accountKey": "a" * 64,
            "connectorId": "connector",
            "runtimeId": "codex",
            "status": "available",
            "available": 2,
            "credits": [
                {"id": "card-1", "expiresAt": 1791272640000, "status": "available"},
                {"id": "card-2", "expiresAt": None, "status": "available"},
            ],
            "windows": [],
            "fetchedAt": 1791272640000,
        }
    )
    assert account["credits"][0]["expiresAt"] == "2026-10-06T07:44:00Z"
    assert account["credits"][1]["expiresAt"] is None
    assert account["fetchedAt"] == "2026-10-06T07:44:00Z"
    assert account["accountKey"] == "a" * 64



def test_manual_reset_hint_requires_fresh_matching_usage_identity():
    import time
    now = time.time()
    row = {"accountKey": "a" * 64, "status": "available",
           "consumptionIdentity": {"accountKey": "a"*64, "accountId": "workspace", "userId": "account"},
           "freshness": {"receivedAt": now, "sampleAgeSeconds": 0},
           "windows": [{"kind": "weekly", "remainingPercent": 1, "resetTimeSource": "provider",
                        "resetsAt": (now + 72*3600)*1000}]}
    value = _reset_credit_account(row)
    assert value["usageIdentityConfirmed"] and value["resetThresholdReached"]
    assert "consumptionIdentity" not in value and "freshness" not in value
    assert not _reset_credit_account(row, {"autoResetWeeklyRemainingPercent": 0})["resetThresholdReached"]
    row["accountKey"] = "b"*64
    assert not _reset_credit_account(row)["usageIdentityConfirmed"]
    assert not _reset_credit_account(row)["resetThresholdReached"]
