"""Server to Connector continuation with real quota parsing, RPCs and SDK guards.

Only the Codex app-server, credentials, clock and network boundary are simulated.
"""
import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import test_auto_resume as scenario
from test_auto_resume import api, disable_worker, setup  # noqa: F401 - pytest fixtures

from agent_server.services.account_usage import AccountUsageService


class NativeLogin:
    def __init__(self, email):
        from openai_codex.client import MessageRouter

        self.email = email
        self.changed = False
        self.start = AsyncMock()
        self.stop = AsyncMock()
        self._client = SimpleNamespace(
            _sync=SimpleNamespace(_router=MessageRouter(), _write_message=self.reply),
            thread_start=AsyncMock(), turn_start=AsyncMock(return_value={"ok": True}),
        )

    def reply(self, message):
        if message["method"] == "account/read":
            result = {"account": {"type": "chatgpt", "email": self.email}}
        else:
            assert message["method"] == "aa/codexLoginState"
            result = {"restartRequired": self.changed, "loginIntact": not self.changed}
        self._client._sync._router.route_response({"id": message["id"], "result": result})


@pytest.mark.parametrize("mode", [
    "recovery", "switch", "switch_with_auto_credit", "switch_again", "plan", "plan_switch_again",
])
def test_codex_resume_pipeline(setup, monkeypatch, mode):
    from connector.account_usage import AccountUsageRpc, LocalAccountUsage, identity
    from connector.runtime_protocol import RuntimeOperationResult, SessionState
    from connector.runtimes.codex.sdk.client import CodexSdkClient
    from connector.runtimes.codex.sdk.runtime_client import CodexStartTurnRequest
    from connector.planning.infrastructure.submission import submit
    from connector.server.dispatch import ConnectorRequestSession
    from connector.server.runtime_rpc import RuntimeRpcHandler
    from connector.server.runtime_session_rpc import read_session_state
    from connector.server.runtime_turn_rpc import dispatch_session_send_message

    s = setup
    queued_plan = mode.startswith("plan")
    switch_again = mode.endswith("switch_again")
    first = NativeLogin("a@example.invalid")
    second = NativeLogin("b@example.invalid")
    monkeypatch.setattr("connector.core.fork_profile.broker_executable", lambda _: "fixture")
    monkeypatch.setattr(scenario, "KEY", identity("codex", first.email)["account_key"])
    scenario.prepare(s)
    event = scenario.interrupt(s)
    s.svc.usage = AccountUsageService(s.store, s.rpc, clock=lambda: s.clock[0])
    # Use the real status checks, including the second one inside admission.
    del s.runs._read_runtime_status
    client = CodexSdkClient(first, client_factory=lambda: second)
    login = SimpleNamespace(email=first.email, left=0)
    thread = "native-original"
    state = SessionState(s.sid, thread, "codex", "error", runtime_id="codex")

    @asynccontextmanager
    async def provider(executable):
        async def read(method, params=None):
            if method == "account/read":
                account = {"type": "chatgpt", "email": login.email} if login.email else None
                return {"account": account}
            assert method == "account/rateLimits/read"
            return {"rateLimits": {
                "primary": {"usedPercent": 100 - login.left, "windowDurationMins": 300,
                            "resetsAt": int(s.clock[0]) + 3600},
                "secondary": {"usedPercent": 10, "windowDurationMins": 10080,
                              "resetsAt": int(s.clock[0]) + 86400},
            }}
        yield read

    async def start_turn(sid, external, content, *args, **kwargs):
        if switch_again:
            second.changed = True
        await client.start_low_level_turn_with_resume_retry(
            client._client._client, CodexStartTurnRequest(thread_id=external, content=content)
        )
        return RuntimeOperationResult(result={"turnId": "continued"})

    runtime = SimpleNamespace(
        identity=SimpleNamespace(runtime="codex"), client=client, _active_turn_ids={},
        _session_states={s.sid: state}, start_turn=start_turn,
        get_session_state=AsyncMock(return_value=state),
    )
    entry = SimpleNamespace(runtime_type="codex", requested_values={}, runtime=runtime)
    async def execute_plan(sid, external, request):
        assert request["command"] == "submit_task"
        assert "resumeAccountKey" not in request and "autoResetAccountBinding" not in request
        result = await submit(runtime, sid, external, request)
        return {"operationId": request["operationId"], "ok": True,
                "outcome": result.outcome, "execution": result.execution}

    runtime.planning = SimpleNamespace(execute=execute_plan)
    handler = RuntimeRpcHandler(None, None, history_cleanup=object())
    handler._resolve_agent_runtime = lambda params: runtime
    dispatcher = ConnectorRequestSession(handler, None)
    rpc = AccountUsageRpc(SimpleNamespace(entry_or_none=lambda _: entry), None)
    cache = {}
    rpc.collector = LocalAccountUsage(
        SimpleNamespace(get=cache.get, set=cache.__setitem__), clock=lambda: s.clock[0],
        codex_factory=provider,
    )
    dispatcher.account_usage_rpc = rpc
    previous = s.rpc.request.side_effect
    host = SimpleNamespace(session_state_update=AsyncMock())

    async def route(device, method, params, **kwargs):
        assert device == s.device
        if method in {"accountUsage.resume", "session.planning.execute"}:
            return await dispatcher.dispatch(method, params)
        if method == "session.state":
            return await read_session_state(runtime, host, params)
        if method == "session.send_message":
            return await dispatch_session_send_message(runtime, params)
        return await previous(device, method, params, **kwargs)

    s.rpc.request.side_effect = route

    async def tick(seconds=61):
        s.clock[0] += seconds
        await s.svc.step(event["id"])
        return (await s.store.auto_resume_view(s.sid))["pending"]["state"]

    async def exercise():
        if queued_plan:
            await s.store.sync_resume_queue(s.sid, scenario.QueueSync(
                origin="test-origin", revision=1,
                items=[{"id": "queued-plan", "content": "/plan verify continuation"}],
            ))
        auto_credit = mode == "switch_with_auto_credit"
        if auto_credit:
            await s.store.set_ai_preferences(s.user, {"autoConsumeResetCredit": True})
        await client.start(AsyncMock())
        try:
            assert await tick(301) == "waiting"  # A still has no quota.
            target = first
            if mode != "recovery":
                target = second
                first.changed = True
                login.email = None
                assert await tick() == "waiting"  # logged out
                login.email = second.email
                assert await tick() == "waiting"  # B also has no quota
                first.stop.assert_not_awaited()
                login.left = 80
                runtime._active_turn_ids["other"] = "still-active"
                assert await tick() == "waiting"
                first.stop.assert_not_awaited()
                runtime._active_turn_ids.clear()
            login.left = 80
            runtime.get_session_state.return_value = None
            assert await tick() == "waiting"
            runtime.get_session_state.return_value = SessionState(s.sid, "other-thread", "codex", "idle")
            assert await tick() == "waiting"
            runtime.get_session_state.return_value = state
            s.confirm.assert_not_awaited()
            expected = "unknown" if switch_again else "sent"
            assert await tick() == expected
            assert await tick() == expected
            host.session_state_update.assert_not_awaited()
            method = "session.planning.execute" if queued_plan else "session.send_message"
            sends = [c.args[2] for c in s.rpc.request.call_args_list if c.args[1] == method]
            assert len(sends) == 1
            assert sends[0]["sessionId"] == s.sid and sends[0]["externalSessionId"] == thread
            assert sends[0]["resumeAccountKey"] == identity("codex", target.email)["account_key"]
            assert sends[0]["autoResetAccountBinding"] is auto_credit
            assert not any(c.args[1] in {"session.create", "codexUsage.consume"} for c in s.rpc.request.call_args_list)
            calls = first._client.turn_start.await_args_list + second._client.turn_start.await_args_list
            if switch_again:
                assert second.changed and not calls
            else:
                assert len(calls) == 1 and target._client.turn_start.await_args.args[0] == thread
        finally:
            await client.stop()

    asyncio.run(exercise())
