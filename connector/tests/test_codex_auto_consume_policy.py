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
