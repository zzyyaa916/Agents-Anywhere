from datetime import datetime, timedelta


def recently_alive(received_at, now, threshold=90):
    return bool(
        received_at
        and timedelta(0)
        <= now - datetime.fromisoformat(received_at)
        < timedelta(seconds=threshold)
    )


def suspected_stuck(status, started_at, last_event_at, now, threshold=600):
    if status != "running" or not started_at:
        return False
    last = max(
        datetime.fromisoformat(value) for value in (started_at, last_event_at) if value
    )
    return now - last >= timedelta(seconds=threshold)
