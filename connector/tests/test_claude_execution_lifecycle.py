"""R1: Claude reports a bound start, whitelisted terminal, and drain after release."""
import asyncio
from types import SimpleNamespace

from test_claude_runtime import _FakeClaudeClient, _RecordingHost, _runtime

from connector.runtime_protocol.execution_lifecycle import ExecutionLifecycleReporter

BINDING = {"version": 1, "workId": "w1", "attemptId": "a1"}


def run_turn(message):
    host = _RecordingHost()
    sent = []

    async def notify(method, payload):
        host.lifecycle_events.append(f"lc:{payload['event']}")
        sent.append(payload)

    host.execution_lifecycle = ExecutionLifecycleReporter(notify)
    runtime = _runtime(host=host, client=_FakeClaudeClient(messages=[message]))

    async def go():
        host.execution_lifecycle.bind("claude", "sess_lc", BINDING)
        result = await runtime.start_turn("sess_lc", None, "hello")
        assert result.ok
        await runtime._sessions["sess_lc"].active_task
        assert runtime._sessions["sess_lc"].execution is None

    asyncio.run(go())
    return host, sent


def test_success_result_reports_normal_and_drains_after_idle():
    host, sent = run_turn(SimpleNamespace(type="result", subtype="success", is_error=False,
                                          session_id="claude_lc"))
    assert [p["event"] for p in sent] == ["started", "terminal", "drained"]
    assert sent[1]["outcome"] == "normal" and sent[1]["normalSource"] == "claude.result.success"
    events = host.lifecycle_events
    # Drain is observed only after the slot was released and idle published.
    assert events.index("state:idle") < events.index("lc:drained")
    assert all(p["executionBinding"] == BINDING for p in sent)


def test_result_without_explicit_is_error_is_unknown():
    _host, sent = run_turn(SimpleNamespace(type="result", subtype="success", session_id="claude_lc"))
    assert sent[1]["outcome"] == "unknown" and sent[1]["normalSource"] is None


def test_error_result_reports_failed():
    _host, sent = run_turn(SimpleNamespace(type="result", is_error=True, error="boom", session_id="claude_lc"))
    assert sent[1]["outcome"] == "failed"
