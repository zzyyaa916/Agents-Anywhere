import asyncio
from types import SimpleNamespace

from connector.runtime_protocol.execution_lifecycle import ExecutionLifecycleReporter
from connector.runtimes.codex.notifications.turn_lifecycle import _native_outcome

BINDING = {"version": 1, "workId": "w1", "attemptId": "a1"}


def reporter():
    sent = []

    async def notify(method, payload):
        sent.append((method, payload))

    return ExecutionLifecycleReporter(notify), sent


def test_bound_execution_reports_start_terminal_drain_in_sequence():
    r, sent = reporter()

    async def run():
        r.bind("codex", "s1", BINDING)
        await r.started(runtime="codex", session_id="s1", native_execution_id="t1")
        await r.started(runtime="codex", session_id="s1", native_execution_id="t1")  # duplicate
        await r.terminal(runtime="codex", session_id="s1", native_execution_id="t1",
                         outcome="normal", normal_source="codex.turn.completed")
        await r.drained(runtime="codex", session_id="s1", native_execution_id="t1", local_work_pending=False)

    asyncio.run(run())
    events = [p["event"] for _, p in sent]
    assert events == ["started", "terminal", "drained"]
    seqs = [p["observationSeq"] for _, p in sent]
    assert seqs == sorted(seqs) and len(set(seqs)) == 3
    assert all(p["executionBinding"] == BINDING and p["hostEpoch"] == r.host_epoch for _, p in sent)
    assert sent[1][1]["outcome"] == "normal"


def test_unbound_native_execution_reports_terminal_and_drain_without_binding():
    # TA-02: Goal/IPC turns are bound by native identity on the trusted host.
    r, sent = reporter()

    async def run():
        await r.started(runtime="codex", session_id="s1", native_execution_id="goal-2", autonomous_source="goal")
        await r.terminal(runtime="codex", session_id="s1", native_execution_id="goal-2",
                         outcome="normal", normal_source="codex.turn.completed")
        await r.drained(runtime="codex", session_id="s1", native_execution_id="goal-2", local_work_pending=False)

    asyncio.run(run())
    assert [p["event"] for _, p in sent] == ["nativeStarted", "terminal", "drained"]
    assert sent[0][1]["source"] == "goal"
    assert all("executionBinding" not in p for _, p in sent)
    assert sent[1][1]["nativeExecutionId"] == sent[2][1]["nativeExecutionId"] == "goal-2"


def test_non_whitelisted_normal_degrades_and_pending_work_blocks_drain():
    r, sent = reporter()

    async def run():
        r.bind("codex", "s1", BINDING)
        await r.started(runtime="codex", session_id="s1", native_execution_id="t1")
        await r.terminal(runtime="codex", session_id="s1", native_execution_id="t1",
                         outcome="normal", normal_source="model.said.done")
        await r.drained(runtime="codex", session_id="s1", native_execution_id="t1", local_work_pending=True)

    asyncio.run(run())
    assert [p["event"] for _, p in sent] == ["started", "terminal"]
    assert sent[1][1]["outcome"] == "unknown" and sent[1][1]["normalSource"] is None


def test_discarded_binding_is_not_reused():
    r, sent = reporter()
    r.bind("codex", "s1", BINDING)
    r.discard_binding("codex", "s1", BINDING)
    asyncio.run(r.started(runtime="codex", session_id="s1", native_execution_id="t1"))
    assert sent[0][1]["event"] == "nativeStarted"


def test_invalid_binding_ignored():
    r, sent = reporter()
    r.bind("codex", "s1", {"version": 1, "workId": "w", "attemptId": "a", "extra": 1})
    asyncio.run(r.started(runtime="codex", session_id="s1", native_execution_id="t1"))
    assert sent[0][1]["event"] == "nativeStarted"


def test_codex_native_outcome_whitelist():
    assert _native_outcome("turn/completed", {"turn": {"status": "completed"}}) == ("normal", "codex.turn.completed")
    assert _native_outcome("turn/completed", {"turn": {"status": "completed", "error": {"m": 1}}})[0] == "unknown"
    assert _native_outcome("turn/completed", {})[0] == "unknown"
    assert _native_outcome("turn/completed", {"turn": {"status": "interrupted"}})[0] == "interrupted"
    assert _native_outcome("turn/cancelled", {"turn": {"status": "completed"}})[0] == "cancelled"
    assert _native_outcome("turn/interrupted", {}) == ("interrupted", None)


def test_codex_turn_lifecycle_reports_through_host():
    from connector.runtimes.codex.notifications.turn_lifecycle import (
        CodexTurnLifecycleHandler,
    )

    r, sent = reporter()

    class Host:
        execution_lifecycle = r

        async def session_turn_ended(self, **kwargs):
            pass

    class States:
        async def update(self, **kwargs):
            pass

    class Timeline:
        def begin_turn(self, *a):
            pass

        def end_turn(self, *a):
            pass

    class Notices:
        async def close_execution_errors_for_started_turn(self, *a):
            pass

        async def close_blocking_notices_for_terminal_turn(self, **k):
            pass

    handler = CodexTurnLifecycleHandler(Host(), States(), {}, Timeline(), Notices())

    def ev(kind, params):
        return SimpleNamespace(turn_id="t1", params=params, event_type=kind)

    async def run():
        r.bind("codex", "s1", BINDING)
        await handler.handle_turn_started("s1", "thread", ev("turn/started", {}))
        await handler.handle_turn_completed("s1", "thread", ev("turn/completed", {"turn": {"status": "completed"}}))

    asyncio.run(run())
    assert [p["event"] for _, p in sent] == ["started", "terminal", "drained"]
    assert sent[1][1]["outcome"] == "normal"


def test_claude_native_success_whitelist():
    from types import SimpleNamespace as M

    from connector.runtimes.claude.sdk.events import terminal_event_from_message as t

    def result(**kw):
        return M(type="result", **kw)

    assert t(result(subtype="success", is_error=False)).native_success
    assert not t(result(subtype="success")).native_success  # is_error missing
    assert not t(result(subtype="success", is_error=None)).native_success
    assert not t(result(subtype="error_max_turns", is_error=False)).native_success
    assert t(result(subtype="success", is_error=True)).status == "failed"
    assert not t(result(subtype="success", is_error=False, terminal_reason="aborted_tools")).native_success
