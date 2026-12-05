import pytest
from agent_server.core.ui_settings import auto_reset_due


@pytest.mark.parametrize(
    "kind,remaining,days,age,expected",
    [
        ("weekly", 0, 3, 0, True),
        ("weekly", 0, 4, 60, True),
        ("weekly", 1, 4, 0, False),
        ("weekly", 0, 2.999, 0, False),
        ("five_hour", 0, 7, 0, False),
        ("weekly", 0, 4, 121, False),
        ("weekly", 0, 4, -30, False),
    ],
)
def test_auto_reset_only_fresh_exhausted_weekly_at_least_three_days(
    kind, remaining, days, age, expected
):
    now = 1790000000
    reading = {
        "fetchedAt": (now - age) * 1000,
        "freshness": {"receivedAt": now, "sampleAgeSeconds": age},
        "windows": [
            {
                "kind": kind,
                "resetTimeSource": "provider",
                "remainingPercent": remaining,
                "resetsAt": (now + days * 86400) * 1000,
            }
        ],
    }
    assert auto_reset_due(reading, now, weekly_threshold=0, min_hours=72) is expected
