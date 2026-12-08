"""R1 executionLifecycleV1 host reporter.

One reporter per Connector process. It owns the host epoch (random per process
start) and a strictly increasing observation sequence shared by every session,
so the Server can reject stale or replayed facts after reconnects/restarts.

Adapters report only native facts:
- ``bind``: Server dispatch carried an ``executionBinding`` for this session.
- ``started``: a native execution (Codex turn / Claude query) actually began.
- ``terminal``: the native execution ended; ``normal_source`` is set only from the
  adapter's native success whitelist, never from AI text or idle/turnEnded alone.
- ``drained``: after the run slot was released and finally/queue hand-off ran,
  the host observed no local running, queued, approval-pending or scheduled work.

The reporter never claims completion; the Server derives it.
"""

from __future__ import annotations

import base64
import itertools
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

CAPABILITY_ID = "executionLifecycleV1"
METHOD = "session.executionLifecycle"
NORMAL_SOURCES = frozenset({"codex.turn.completed", "claude.result.success"})
OUTCOMES = frozenset({"normal", "failed", "interrupted", "cancelled", "unknown"})

Notifier = Callable[[str, dict[str, Any]], Awaitable[None]]


def _token() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(16)).rstrip(b"=").decode()


def parse_binding(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict) or value.get("version") != 1 or set(value) != {"version", "workId", "attemptId"}:
        return None
    for key in ("workId", "attemptId"):
        item = value.get(key)
        if not isinstance(item, str) or not 1 <= len(item.encode()) <= 256:
            return None
    return dict(value)


@dataclass(slots=True)
class _Active:
    binding: dict[str, Any] | None
    native_execution_id: str
    runtime_id: str
    terminal_reported: bool = False


class ExecutionLifecycleReporter:
    def __init__(self, notify: Notifier, *, instance_id: str | None = None) -> None:
        self._notify = notify
        # One random identity per process. The Server only trusts the instance
        # registered by the current live connection, so a retired process's
        # buffered or replayed facts are rejected.
        self.instance_id = instance_id or _token()
        self.host_epoch = self.instance_id
        self._seq = itertools.count(1)
        # Keyed by Server session id (globally unique); runtimeId is remembered
        # from the dispatch so reports carry the Server's session binding.
        self._pending: dict[str, tuple[dict[str, Any], str]] = {}
        self._active: dict[str, _Active] = {}

    def bind(self, runtime_id: str, session_id: str, binding: Any) -> None:
        parsed = parse_binding(binding)
        if parsed is not None and isinstance(runtime_id, str) and runtime_id:
            self._pending[session_id] = (parsed, runtime_id)

    def discard_binding(self, runtime_id: str, session_id: str, binding: Any) -> None:
        """Dispatch failed before any native execution started."""
        pending = self._pending.get(session_id)
        if pending is not None and pending[0] == parse_binding(binding):
            self._pending.pop(session_id, None)

    async def started(self, *, runtime: str, session_id: str, native_execution_id: str,
                      runtime_id: str | None = None, autonomous_source: str = "native") -> None:
        active = self._active.get(session_id)
        if active and active.native_execution_id == native_execution_id:
            return
        binding, bound_runtime_id = self._pending.pop(session_id, (None, None))
        runtime_id = bound_runtime_id or runtime_id or runtime
        self._active[session_id] = _Active(binding, native_execution_id, runtime_id)
        base = self._base(runtime, runtime_id, session_id, native_execution_id)
        if binding is not None:
            await self._send({**base, "event": "started", "executionBinding": binding})
        else:
            # Host-originated work (Goal continuation, desktop IPC, CLI): the Server
            # opens a new generation and invalidates any prior completion.
            await self._send({**base, "event": "nativeStarted",
                              "source": "goal" if autonomous_source == "goal" else "native"})

    async def terminal(self, *, runtime: str, session_id: str, native_execution_id: str,
                       outcome: str, normal_source: str | None) -> None:
        active = self._active.get(session_id)
        if active is None or active.native_execution_id != native_execution_id:
            # Unbound (autonomous) executions are reported to the Server as
            # nativeStarted only; they cannot be completed without a binding.
            return
        if outcome not in OUTCOMES:
            outcome = "unknown"
        if outcome != "normal" or normal_source not in NORMAL_SOURCES:
            outcome, normal_source = ("unknown" if outcome == "normal" else outcome), None
        active.terminal_reported = True
        await self._send({**self._base(runtime, active.runtime_id, session_id, native_execution_id),
                          "event": "terminal", **_binding(active),
                          "outcome": outcome, "normalSource": normal_source})

    async def drained(self, *, runtime: str, session_id: str, native_execution_id: str,
                      local_work_pending: bool) -> None:
        """Call after slot release, finally and queue hand-off for this execution."""
        active = self._active.get(session_id)
        if active is None or active.native_execution_id != native_execution_id:
            return
        if local_work_pending or not active.terminal_reported:
            return
        self._active.pop(session_id, None)
        await self._send({**self._base(runtime, active.runtime_id, session_id, native_execution_id),
                          "event": "drained", **_binding(active)})

    def _base(self, runtime, runtime_id, session_id, native_execution_id):
        return {"sessionId": session_id, "runtime": runtime, "runtimeId": runtime_id,
                "instanceId": self.instance_id, "hostEpoch": self.host_epoch,
                "nativeExecutionId": native_execution_id, "observationSeq": next(self._seq)}

    async def _send(self, payload: dict[str, Any]) -> None:
        await self._notify(METHOD, payload)


def _binding(active: _Active) -> dict[str, Any]:
    # Host-originated executions (Goal continuation, IPC) have no Server binding;
    # the Server binds them by nativeExecutionId + hostEpoch + trusted instance.
    return {"executionBinding": active.binding} if active.binding is not None else {}
