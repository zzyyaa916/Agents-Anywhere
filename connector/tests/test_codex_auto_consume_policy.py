"""A-7/A-8 plan 1 (user ruling 2026-12-08): without a trusted per-execution
account proof no execution is eligible for automatic reset-credit consumption.

The revocation-layer binding (`bound_running_executions`) is shown to accept
cases it cannot distinguish (un-notified A->B->A); the public eligibility check
(`running_executions`) must refuse every one of them. Manual consumption stays.
"""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from connector.account_usage import identity
from connector.runtimes.codex.account_activity import (
    bound_running_executions,
    running_executions,
    trusted_execution_proof_available,
)
from connector.runtimes.codex.sdk.client import CodexSdkClient
from connector.runtimes.codex.turns.actions import CodexTurnActions


class SwitchableNative:
    """Native client whose logged-in account can change without any notification."""

    def __init__(self, email="a@example.invalid"):
        from openai_codex.client import MessageRouter

        self.email = email
        self._sync = SimpleNamespace(_router=MessageRouter(), _write_message=self.write_message)

    def thread_start(self):
        pass

    def turn_start(self):
        pass

    def write_message(self, message):
        account = None if self.email is None else {"type": "chatgpt", "email": self.email}
        self._sync._router.route_response({"id": message["id"], "result": {"account": account}})


def key(email):
    return identity("codex", email)["account_key"]


def context(email="a@example.invalid"):
    native = SwitchableNative(email)
    client = CodexSdkClient(SimpleNamespace(_client=native))
    actions = CodexTurnActions(host=None, client=client,
        session_states={"sid": SimpleNamespace(status="running")}, source_states=None,
        active_turn_ids={"sid": "turn"}, notices=None, ensure_started=AsyncMock(), pending_messages=None)
    runtime = SimpleNamespace(client=client, _turns=SimpleNamespace(actions=actions),
        _active_turn_ids=actions.active_turn_ids, _session_states=actions.session_states)
    return native, client, actions, runtime


def test_no_execution_path_supplies_trusted_proof():
    assert trusted_execution_proof_available() is False


@pytest.mark.anyio
async def test_unnotified_a_b_a_switch_is_refused():
    native, _client, actions, runtime = context()
    await actions._bind_account("sid", "turn", key("a@example.invalid"))
    native.email = "b@example.invalid"   # the turn may now run on B; no notification
    native.email = "a@example.invalid"   # back to A; no notification
    # The revocation layer cannot tell this apart from a clean A execution ...
    assert await bound_running_executions(runtime, key("a@example.invalid")) == [{"sessionId": "sid", "turnId": "turn"}]
    # ... so it is never accepted as proof.
    assert await running_executions(runtime, key("a@example.invalid")) == []


@pytest.mark.anyio
async def test_same_account_before_and_after_is_not_proof():
    _native, _client, actions, runtime = context()
    await actions._bind_account("sid", "turn", key("a@example.invalid"))
    assert await bound_running_executions(runtime, key("a@example.invalid"))
    assert await running_executions(runtime, key("a@example.invalid")) == []


@pytest.mark.anyio
async def test_unknown_execution_account_is_refused():
    native, _client, actions, runtime = context(email=None)
    await actions._bind_account("sid", "turn", None)
    assert await running_executions(runtime, key("a@example.invalid")) == []
    native.email = "a@example.invalid"   # a late read of the current login cannot adopt the turn
    assert await bound_running_executions(runtime, key("a@example.invalid")) == []
    assert await running_executions(runtime, key("a@example.invalid")) == []


@pytest.mark.anyio
@pytest.mark.parametrize("event", ["logout-relogin", "transport"])
async def test_logout_relogin_and_transport_rebuild_are_refused(event):
    _native, client, actions, runtime = context()
    await actions._bind_account("sid", "turn", key("a@example.invalid"))
    if event == "transport":
        client._clear_native_ownership()
    else:
        await client._emit({"method": "account/updated", "params": {"authMode": None}})
        await client._emit({"method": "account/updated", "params": {"authMode": "chatgpt"}})
    assert await bound_running_executions(runtime, key("a@example.invalid")) == []
    assert await running_executions(runtime, key("a@example.invalid")) == []


@pytest.mark.anyio
async def test_late_identity_read_cannot_bind(monkeypatch):
    import connector.runtimes.codex.account_activity as activity

    _native, client, actions, runtime = context()
    gate = asyncio.Event()

    async def late(_client):
        await gate.wait()
        return key("a@example.invalid")

    monkeypatch.setattr(activity, "execution_account_key", late)
    task = asyncio.create_task(actions._bind_account("sid", "turn", key("a@example.invalid")))
    await asyncio.sleep(0)
    await client._emit({"method": "account/updated", "params": {"authMode": None}})
    gate.set()
    await task
    assert actions.turn_accounts == {}
    assert await running_executions(runtime, key("a@example.invalid")) == []


def rpc_for(monkeypatch, bound):
    import connector.account_usage as module
    import connector.runtimes.codex.account_activity as activity
    from connector.runtimes.codex import usage

    rpc = module.AccountUsageRpc(SimpleNamespace(entry_or_none=lambda _: SimpleNamespace(
        runtime_type="codex", requested_values={}, runtime=object())), None)
    rpc.collector = SimpleNamespace(identify=AsyncMock(return_value={"account_key": "a" * 64}),
                                    kv=SimpleNamespace(delete=lambda _: None))
    monkeypatch.setattr(module, "broker_executable", lambda _: "/isolated/broker")
    broker = AsyncMock(return_value={"outcome": "reset", "status": "available", "ageSeconds": 0})
    monkeypatch.setattr(usage, "broker_request", broker)
    monkeypatch.setattr(activity, "bound_running_executions", AsyncMock(return_value=bound))
    return rpc, broker


def consume_params(account="a" * 64, **extra):
    return {"runtimeId": "codex", "accountKey": account, "creditId": "isolated-card",
            "idempotencyKey": "isolated-key", **extra}


@pytest.mark.anyio
@pytest.mark.parametrize("bound", [[], [{"sessionId": "sid", "turnId": "turn"}]])
async def test_automatic_debit_refused_for_every_caller_including_legacy_payloads(monkeypatch, bound):
    rpc, broker = rpc_for(monkeypatch, bound)
    payloads = [
        consume_params(automatic=True, executions=[{"sessionId": "sid", "turnId": "turn"}]),
        consume_params(automatic=True, executions=[{"sessionId": "sid", "turnId": "turn"}],
                       expectedConsumptionIdentity={"accountKey": "a" * 64, "accountId": "w", "userId": "u"}),
    ]
    for params in payloads:
        assert await rpc.dispatch("codexUsage.consume", params) == {"outcome": "unavailable"}
    broker.assert_not_awaited()
    read = await rpc.dispatch("codexUsage.read", {"runtimeId": "codex", "accountKey": "a" * 64, "includeRunning": True})
    assert read["runningExecutions"] == [], "no Server (new or old) is told an execution is eligible"


@pytest.mark.anyio
async def test_cross_account_automatic_debit_refused(monkeypatch):
    rpc, broker = rpc_for(monkeypatch, [{"sessionId": "sid", "turnId": "turn"}])
    params = consume_params(account="b" * 64, automatic=True, executions=[{"sessionId": "sid", "turnId": "turn"}])
    assert (await rpc.dispatch("codexUsage.consume", params))["outcome"] == "unavailable"
    broker.assert_not_awaited()


@pytest.mark.anyio
async def test_concurrent_automatic_debits_never_reach_upstream(monkeypatch):
    rpc, broker = rpc_for(monkeypatch, [{"sessionId": "sid", "turnId": "turn"}])
    params = consume_params(automatic=True, executions=[{"sessionId": "sid", "turnId": "turn"}])
    results = await asyncio.gather(*(rpc.dispatch("codexUsage.consume", dict(params)) for _ in range(8)))
    assert all(r == {"outcome": "unavailable"} for r in results)
    broker.assert_not_awaited()


@pytest.mark.anyio
async def test_manual_debit_still_works(monkeypatch):
    rpc, broker = rpc_for(monkeypatch, [])
    assert (await rpc.dispatch("codexUsage.consume", consume_params()))["outcome"] == "reset"
    assert broker.await_count == 1


@pytest.mark.anyio
async def test_actual_sdk_router_requires_metered_turn_and_current_login_file(monkeypatch):
    from connector.runtimes.codex.account_activity import PROOF

    native, client, actions, runtime = context()
    actions.session_states["sid"].external_session_id = "thread-1"
    await actions._bind_account("sid", "turn", key(native.email))
    actual_stamp = [1, 2, 3, 4]
    proof = {"sessionId": "sid", "turnId": "turn", "proof": PROOF}

    def write(message):
        if message["method"] == "account/read":
            return native.write_message(message)
        assert message["method"] == "aa/observedCodexTurn"
        yes = message["params"] == {"threadId": "thread-1", "turnId": "turn", "stamp": actual_stamp}
        native._sync._router.route_response({"id": message["id"], "result": {"confirmed": yes}})

    native._sync._write_message = write
    assert await running_executions(runtime, key(native.email), actual_stamp) == [proof]
    assert await running_executions(runtime, key(native.email), [1, 2, 3, 5]) == []
    client._account_generation += 1
    assert await running_executions(runtime, key(native.email), actual_stamp) == []


@pytest.mark.anyio
async def test_usage_rpc_keeps_stamp_local_and_rechecks_before_automatic_debit(monkeypatch):
    from connector.runtimes.codex import account_activity as activity

    rpc, broker = rpc_for(monkeypatch, [])
    verified = {"accountKey": "a" * 64, "accountId": "workspace", "userId": "user"}
    reading = {"status": "available", "ageSeconds": 0, "consumptionIdentity": verified, "_loginStamp": [1, 2, 3, 4]}
    evidence = [{"sessionId": "sid", "turnId": "turn", "proof": activity.PROOF}]
    broker.side_effect = [reading, {"outcome": "reset"}]
    observer = AsyncMock(side_effect=[evidence, [], evidence])
    monkeypatch.setattr(activity, "running_executions", observer)
    result = await rpc.dispatch("codexUsage.read", consume_params(includeRunning=True))
    assert "_loginStamp" not in result and result["runningExecutions"] == evidence
    params = consume_params(automatic=True, executions=evidence, weeklyGuard={"remainingPercent": 1},
                            expectedConsumptionIdentity=verified)
    assert (await rpc.dispatch("codexUsage.consume", params))["outcome"] == "unavailable"
    assert broker.await_count == 1
    assert (await rpc.dispatch("codexUsage.consume", params))["outcome"] == "reset"
    assert broker.await_count == 2
    assert broker.await_args.args[1]["_loginStamp"] == [1, 2, 3, 4]


class BrokerSession:
    def __init__(self, email, stamp):
        self._client = SwitchableNative(email)
        self._client._sync._write_message = self.route
        self.stamp = stamp
        self.changed = False
        self.metered = False
        self.stopped = False
        self.queries = 0

    async def start(self, handler):
        self.handler = handler

    async def stop(self):
        self.stopped = True

    def route(self, message):
        if message["method"] == "account/read":
            return self._client.write_message(message)
        if message["method"] == "aa/codexLoginState":
            self.queries += 1
            result = {"restartRequired": self.changed, "loginIntact": not self.changed}
        else:
            assert message["method"] == "aa/observedCodexTurn"
            result = {"confirmed": self.metered and not self.changed and message["params"]["stamp"] == self.stamp}
        self._client._sync._router.route_response({"id": message["id"], "result": result})


@pytest.mark.anyio
async def test_new_dispatch_replaces_only_idle_login_and_needs_fresh_proof(monkeypatch):
    from connector.runtimes.codex.account_activity import PROOF, account_binding_scope, execution_scope

    monkeypatch.setattr("connector.core.fork_profile.broker_executable", lambda _: "isolated-broker")
    first = BrokerSession("a@example.invalid", [1, 2, 3, 4])
    second = BrokerSession("b@example.invalid", [1, 2, 3, 5])
    client = CodexSdkClient(first, client_factory=lambda: second)
    await client.start(AsyncMock())
    _, _, actions, runtime = context()
    actions.client = runtime.client = client
    original = execution_scope(client)
    actions.turn_account_scopes["sid"] = ("turn", original)
    actions.session_states["sid"].external_session_id = "old"
    first.metered = True
    assert await running_executions(runtime, key(first._client.email), first.stamp)
    first.changed = True
    assert not await running_executions(runtime, key(first._client.email), first.stamp)
    with account_binding_scope(True):
        async with client.dispatch_login(actions.active_turn_ids):
            assert first.queries == 0 and not first.stopped
    actions.active_turn_ids.clear()
    with account_binding_scope(False):
        async with client.dispatch_login(actions.active_turn_ids):
            assert not first.stopped and first.queries == 0
    with account_binding_scope(True):
        async with client.dispatch_login(actions.active_turn_ids):
            assert first.stopped and not second.stopped and first.queries == 1
            assert execution_scope(client) != original
            actions.active_turn_ids.update(sid="turn", new="turn-b")
            actions.turn_account_scopes["new"] = ("turn-b", execution_scope(client))
            actions.session_states["new"] = SimpleNamespace(status="running", external_session_id="thread-b")
    account_b = key(second._client.email)
    assert not await running_executions(runtime, account_b, second.stamp)
    second.metered = True
    assert not await running_executions(runtime, key(first._client.email), second.stamp)
    assert not await running_executions(runtime, account_b, first.stamp)
    assert await running_executions(runtime, account_b, second.stamp) == [
        {"sessionId": "new", "turnId": "turn-b", "proof": PROOF}
    ]
    await client.stop()
    assert second.stopped


@pytest.mark.anyio
async def test_concurrent_dispatch_approval_and_failed_start_keep_old_router(monkeypatch):
    from connector.runtimes.codex.account_activity import account_binding_scope

    monkeypatch.setattr("connector.core.fork_profile.broker_executable", lambda _: "isolated-broker")
    first = BrokerSession("a@example.invalid", [1, 2, 3, 4])
    broken = BrokerSession("b@example.invalid", [1, 2, 3, 5])
    broken.start = AsyncMock(side_effect=OSError("fixture"))
    client = CodexSdkClient(first, client_factory=lambda: broken)
    await client.start(AsyncMock())
    with account_binding_scope(True):
        async with client.dispatch_login({}):
            first.changed = True
            async with client.dispatch_login({}):
                assert first.queries == 1
        client._pending_approval_responses["question"] = object()
        async with client.dispatch_login({}):
            assert first.queries == 1
        client._pending_approval_responses.clear()
        with monkeypatch.context() as broken_launcher:
            def missing(_):
                raise RuntimeError("missing fixed-identity launcher")
            broken_launcher.setattr("connector.core.fork_profile.broker_executable", missing)
            async with client.dispatch_login({}):
                assert first.queries == 1
        async with client.dispatch_login({}):
            assert first.queries == 2
            assert broken.stopped and not first.stopped and client._client is first
    await client.stop()


@pytest.mark.anyio
async def test_login_switch_during_credit_read_never_caches_b_as_a(monkeypatch):
    rpc, broker = rpc_for(monkeypatch, [])
    broker.return_value = {"status": "available", "consumptionIdentity": {
        "accountKey": "b" * 64, "accountId": "workspace-b", "userId": "user-b",
    }}
    result = await rpc.dispatch("codexUsage.read", consume_params(includeRunning=True))
    assert result["status"] == "unavailable" and "consumptionIdentity" not in result
    assert rpc.codex_broker_read_cache is None


@pytest.mark.anyio
async def test_resume_reopens_switched_login_without_enabling_auto_credits(monkeypatch):
    from datetime import UTC, datetime, timedelta
    from connector.account_usage import AccountUsageRpc
    from connector.runtimes.codex.account_activity import account_binding_enabled, account_binding_scope
    from connector.runtimes.codex.sdk.runtime_client import CodexStartTurnRequest
    from connector.runtime_protocol import RuntimeInvalidRequestError

    monkeypatch.setattr("connector.core.fork_profile.broker_executable", lambda _: "isolated-broker")
    first = BrokerSession("a@example.invalid", [1, 2, 3, 4])
    second = BrokerSession("b@example.invalid", [1, 2, 3, 5])
    first.changed = True
    client = CodexSdkClient(first, client_factory=lambda: second)
    await client.start(AsyncMock())
    runtime = SimpleNamespace(client=client, _active_turn_ids={}, _session_states={
        "session": SimpleNamespace(external_session_id="thread"),
    })
    entry = SimpleNamespace(runtime_type="codex", requested_values={}, runtime=runtime)
    rpc = AccountUsageRpc(SimpleNamespace(entry_or_none=lambda _: entry), None)
    account = key(second._client.email)
    now = datetime.now(UTC)
    rpc.collector = SimpleNamespace(
        identify=AsyncMock(return_value={"account_key": account}),
        collect=AsyncMock(return_value={"account_key": account, "runtime": "codex", "stale": False,
            "fetched_at": now.isoformat(), "windows": [{"kind": "weekly","remaining_percent": 25,
            "used_percent": 75, "resets_at": (now + timedelta(days=2)).isoformat(),
            "window_duration_mins": 10080}]}),
    )
    params = {"runtimeId": "codex", "sessionId": "session", "externalSessionId": "thread"}
    runtime._active_turn_ids["other"] = "running"
    assert (await rpc.dispatch("accountUsage.resume", params))["stale"]
    assert not first.stopped
    runtime._active_turn_ids.clear()
    assert (await rpc.dispatch("accountUsage.resume", {**params, "externalSessionId": "wrong"}))["stale"]
    sample = await rpc.dispatch("accountUsage.resume", params)
    assert first.stopped and sample["accountKey"] == account and sample["windows"][0]["remainingPercent"] == 25
    assert not account_binding_enabled()
    low = second._client
    low.turn_start = AsyncMock(return_value={"ok": True})
    request = CodexStartTurnRequest(thread_id="thread", content="continue")
    with account_binding_scope(False, resume=account):
        assert not account_binding_enabled()
        await client.start_low_level_turn_with_resume_retry(low, request)
        assert low.turn_start.await_count == 1
        second.changed = True
        with pytest.raises(RuntimeInvalidRequestError):
            await client.start_low_level_turn_with_resume_retry(low, request)
        second.changed = False
        second._client.email = "c@example.invalid"
        with pytest.raises(RuntimeInvalidRequestError):
            await client.start_low_level_turn_with_resume_retry(low, request)
        assert low.turn_start.await_count == 1
    await client.stop()
