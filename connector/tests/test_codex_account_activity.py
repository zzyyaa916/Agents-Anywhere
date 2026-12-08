"""No online/config inference: automatic debit requires native execution/account proof."""

import asyncio
from types import SimpleNamespace

import pytest

from connector.account_usage import identity
from connector.runtimes.codex.account_activity import (
    bound_running_executions,
    execution_account_key,
)
from connector.runtimes.codex.usage_protocol import parse_codex_usage


class NativeClient:
    def thread_start(self):
        pass

    def turn_start(self):
        pass

    def __init__(self):
        from openai_codex.client import MessageRouter

        self._sync = SimpleNamespace(
            _router=MessageRouter(), _write_message=self.write_message,
        )

    def write_message(self, message):
        assert message["method"] == "account/read"
        assert message["params"] == {"refreshToken": False}
        self._sync._router.route_response({
            "id": message["id"],
            "result": {"account": {"type": "chatgpt", "email": "native@example.invalid"}},
        })


def wrapped(low):
    return SimpleNamespace(_client=SimpleNamespace(_client=low))


def test_native_account_and_unknown_old_runtime():
    assert (
        asyncio.run(execution_account_key(wrapped(NativeClient())))
        == identity("codex", "native@example.invalid")["account_key"]
    )
    assert asyncio.run(execution_account_key(SimpleNamespace())) is None
    assert asyncio.run(bound_running_executions(SimpleNamespace(), "a" * 64)) == []


@pytest.mark.parametrize(
    "state,binding,active,expected",
    [
        ("running", "same", True, True),
        ("idle", "same", True, False),
        ("waiting_approval", "same", True, False),
        ("error", "same", True, False),
        ("limited", "same", True, False),
        ("running", "other", True, False),
        ("running", "wrong_turn", True, False),
        ("running", "same", False, False),
    ],
)
def test_execution_must_be_live_and_bound_to_native_account(
    state, binding, active, expected
):
    key = identity("codex", "native@example.invalid")["account_key"]
    bound = (
        "turn" if binding != "wrong_turn" else "old-turn",
        key if binding != "other" else "b" * 64,
    )
    native = SimpleNamespace(
        client=wrapped(NativeClient()),
        _turns=SimpleNamespace(actions=SimpleNamespace(turn_accounts={"sid": bound})),
        _active_turn_ids={"sid": "turn"} if active else {},
        _session_states={"sid": SimpleNamespace(status=state)},
    )
    from connector.runtimes.codex.account_activity import execution_scope
    native._turns.actions.turn_account_scopes = {"sid": (bound[0], execution_scope(native.client))}
    assert asyncio.run(bound_running_executions(native, key)) == (
        [{"sessionId": "sid", "turnId": "turn"}] if expected else []
    )
    assert asyncio.run(bound_running_executions(native, "b" * 64)) == []


@pytest.mark.parametrize("clock", [-1000000, 0, 1000000])
def test_reset_deadline_is_supplier_epoch_not_device_time(monkeypatch, clock):
    import time

    monkeypatch.setattr(time, "time", lambda: 1796464984 + clock)
    result = parse_codex_usage(
        {
            "rate_limit": {
                "secondary_window": {"used_percent": 100, "reset_at": 1797000000}
            }
        }
    )
    assert result["windows"][0]["resetsAt"] == 1797000000000
    assert result["windows"][0]["resetTimeSource"] == "provider"
    assert (
        parse_codex_usage({"rate_limit": {"secondary_window": {"used_percent": 100}}})[
            "windows"
        ][0]["resetTimeSource"]
        is None
    )


@pytest.mark.anyio
async def test_rpc_revalidates_activity_before_automatic_debit_and_preserves_legacy_manual(monkeypatch):
    from unittest.mock import AsyncMock

    import connector.account_usage as module
    import connector.runtimes.codex.account_activity as activity
    from connector.runtimes.codex import usage
    key='a'*64
    native=object()
    rpc=module.AccountUsageRpc(SimpleNamespace(entry_or_none=lambda _:SimpleNamespace(
        runtime_type='codex',requested_values={},runtime=native)),None)
    rpc.collector=SimpleNamespace(identify=AsyncMock(return_value={'account_key':key}),kv=SimpleNamespace(delete=lambda _:None))
    monkeypatch.setattr(module,'broker_executable',lambda _: '/isolated/broker')
    broker=AsyncMock(return_value={'outcome':'reset','status':'available','ageSeconds':0})
    monkeypatch.setattr(usage,'broker_request',broker)
    live=AsyncMock(return_value=[])
    monkeypatch.setattr(activity,'bound_running_executions',live)
    params={'runtimeId':'codex','accountKey':key,'creditId':'isolated-card','idempotencyKey':'isolated-key',
            'automatic':True,'executions':[{'sessionId':'sid','turnId':'turn'}]}
    assert await rpc.dispatch('codexUsage.consume',params)=={'outcome':'unavailable'}
    broker.assert_not_awaited()
    live.return_value=[{'sessionId':'sid','turnId':'turn'}]
    # A-7/A-8 plan 1: a matching revocation-layer binding is not execution proof.
    assert await rpc.dispatch('codexUsage.consume',params)=={'outcome':'unavailable'}
    broker.assert_not_awaited()
    live.return_value=[]
    await rpc.dispatch('codexUsage.consume',{k:v for k,v in params.items() if k not in {'automatic','executions'}})
    assert broker.await_count==1, 'manual legacy requests must remain usable'
    assert (await rpc.dispatch('codexUsage.read',{'runtimeId':'codex','accountKey':key,'includeRunning':True}))['runningExecutions']==[]


def test_binding_scope_is_strict_and_restored():
    from connector.runtimes.codex.account_activity import (
        account_binding_enabled,
        account_binding_scope,
    )

    assert not account_binding_enabled()
    for invalid in (None, False, 1, 'true'):
        with account_binding_scope(invalid):
            assert not account_binding_enabled()
    with account_binding_scope(True):
        assert account_binding_enabled()
        with account_binding_scope(False):
            assert not account_binding_enabled()
        assert account_binding_enabled()
    assert not account_binding_enabled()


@pytest.mark.anyio
async def test_delayed_binding_requires_current_running_turn(monkeypatch):
    from unittest.mock import AsyncMock

    import connector.runtimes.codex.account_activity as activity
    from connector.runtimes.codex.turns.actions import CodexTurnActions

    gate = asyncio.Event()
    async def read(_):
        await gate.wait()
        return 'account'
    monkeypatch.setattr(activity, 'execution_account_key', read)
    actions = CodexTurnActions(host=None, client=None, session_states={'sid': SimpleNamespace(status='running')},
        source_states=None, active_turn_ids={'sid': 'turn'}, notices=None, ensure_started=AsyncMock(), pending_messages=None)
    task = asyncio.create_task(actions._bind_account('sid', 'turn', 'account'))
    actions.active_turn_ids['sid'] = 'new-turn'
    gate.set()
    await task
    assert actions.turn_accounts == {}, 'old account replies cannot bind new work'
    await actions._bind_account('sid', 'new-turn', 'account')
    assert actions.turn_accounts == {'sid': ('new-turn', 'account')}
    actions.turn_accounts.clear()
    actions.session_states['sid'].status = 'idle'
    await actions._bind_account('sid', 'new-turn', 'account')
    assert actions.turn_accounts == {}
    actions.session_states['sid'].status = 'running'
    await actions._bind_account('sid', 'new-turn', 'different-account')
    assert actions.turn_accounts == {}
    pending = asyncio.create_task(asyncio.sleep(60))
    actions.account_binding_tasks.add(pending)
    await actions.close_account_bindings()
    assert pending.cancelled()


@pytest.mark.anyio
async def test_binding_contexts_are_isolated():
    from connector.runtimes.codex.account_activity import (
        account_binding_enabled,
        account_binding_scope,
    )

    async def read(enabled):
        with account_binding_scope(enabled):
            await asyncio.sleep(0)
            return account_binding_enabled()
    assert await asyncio.gather(read(True), read(False), read(None)) == [True, False, False]


@pytest.mark.anyio
async def test_slow_dispatch_identity_is_unknown_not_a_cached_or_post_start_identity():
    class Slow(NativeClient):
        def write_message(self, message):
            pass

    assert await execution_account_key(wrapped(Slow()), timeout=0.01) is None
