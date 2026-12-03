from datetime import UTC, datetime, timedelta

import pytest
from agent_server.core.scheduled_jobs import Schedule, missed_action


def test_once_has_one_occurrence():
    start = datetime(2026, 12, 2, tzinfo=UTC)
    schedule = Schedule(kind="once", startsAt=start)
    assert schedule.next_after(None) == start
    assert schedule.next_after(start) is None


@pytest.mark.parametrize(("kind", "days"), [("daily", 1), ("weekly", 7)])
def test_calendar_schedule_advances_once(kind, days):
    start = datetime(2026, 12, 2, 2, tzinfo=UTC)
    schedule = Schedule(kind=kind, startsAt=start, weekday=2)
    assert schedule.next_after(None) == start
    assert schedule.next_after(start) == start + timedelta(days=days)


def test_interval_and_catchup_boundary():
    start = datetime(2026, 12, 2, tzinfo=UTC)
    schedule = Schedule(kind="interval", startsAt=start, intervalSeconds=90)
    assert schedule.next_after(start) == start + timedelta(seconds=90)
    assert missed_action(start, start + timedelta(hours=1)) == "run"
    assert missed_action(start, start + timedelta(hours=1, microseconds=1)) == "skip"


def test_daily_preserves_local_time_across_dst():
    schedule = Schedule(
        kind="daily", timezone="America/New_York", startsAt="2026-03-07T09:00:00-05:00"
    )
    first = schedule.next_after(None)
    second = schedule.next_after(first)
    assert second - first == timedelta(hours=23)
    assert (
        second.astimezone(__import__("zoneinfo").ZoneInfo(schedule.timezone)).hour == 9
    )


def test_invalid_timezone_or_naive_time_is_rejected():
    with pytest.raises(ValueError):
        Schedule(kind="daily", timezone="unknown", startsAt="2026-12-02T10:00:00Z")
    with pytest.raises(ValueError):
        Schedule(kind="once", startsAt="2026-12-02T10:00:00")


def test_heartbeat_and_stuck_thresholds_clear_on_event():
    from agent_server.core.runtime_health import recently_alive, suspected_stuck

    now = datetime(2026, 12, 3, tzinfo=UTC)
    assert recently_alive((now - timedelta(seconds=89)).isoformat(), now)
    assert not recently_alive((now - timedelta(seconds=90)).isoformat(), now)
    start = (now - timedelta(minutes=11)).isoformat()
    assert suspected_stuck("running", start, start, now)
    assert not suspected_stuck("running", start, now.isoformat(), now)
    assert not suspected_stuck("idle", start, start, now)
