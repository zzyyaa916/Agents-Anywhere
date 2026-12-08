"""Measurement-only pytest plugin (TA-07): records event-loop lag of every asyncio loop.
Does not change tests, timeouts or assertions. Output: JSON lines to $TA07_LAG_FILE."""
import asyncio
import json
import os
import threading
import time

_PATH = os.environ.get('TA07_LAG_FILE')
_INTERVAL = 0.05
_lock = threading.Lock()
_original = asyncio.base_events.BaseEventLoop.run_forever


def _heartbeat(loop, expected):
    now = time.monotonic()
    lag = now - expected
    if lag > 0.1 and _PATH:
        with _lock, open(_PATH, 'a') as out:
            out.write(json.dumps({'t': time.time(), 'lagMs': round(lag * 1000, 1),
                                  'thread': threading.current_thread().name}) + '\n')
    if not loop.is_closed():
        loop.call_later(_INTERVAL, _heartbeat, loop, now + _INTERVAL)


def _run_forever(self):
    self.call_later(_INTERVAL, _heartbeat, self, time.monotonic() + _INTERVAL)
    return _original(self)


asyncio.base_events.BaseEventLoop.run_forever = _run_forever
