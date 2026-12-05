"""No online/config inference: automatic debit requires native execution/account proof."""

import asyncio
from types import SimpleNamespace

import pytest
from connector.account_usage import identity
from connector.runtimes.codex.account_activity import (
    execution_account_key,
    running_executions,
)
from connector.runtimes.codex.usage_protocol import parse_codex_usage


class NativeClient:
    def thread_start(self):
        pass

    def turn_start(self):
        pass

    async def request(self, method, params, *, response_model):
        assert method == "account/read" and params == {"refreshToken": False}
        return response_model(
            account={"type": "chatgpt", "email": "native@example.invalid"}
        )


def wrapped(low):
    return SimpleNamespace(_client=SimpleNamespace(_client=low))


def test_native_account_and_unknown_old_runtime():
    assert (
        asyncio.run(execution_account_key(wrapped(NativeClient())))
        == identity("codex", "native@example.invalid")["account_key"]
    )
    assert asyncio.run(execution_account_key(SimpleNamespace())) is None
    assert asyncio.run(running_executions(SimpleNamespace(), "a" * 64)) == []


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
    assert asyncio.run(running_executions(native, key)) == (
        [{"sessionId": "sid", "turnId": "turn"}] if expected else []
    )
    assert asyncio.run(running_executions(native, "b" * 64)) == []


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
    monkeypatch.setattr(activity,'running_executions',live)
    params={'runtimeId':'codex','accountKey':key,'creditId':'isolated-card','idempotencyKey':'isolated-key',
            'automatic':True,'executions':[{'sessionId':'sid','turnId':'turn'}]}
    assert await rpc.dispatch('codexUsage.consume',params)=={'outcome':'unavailable'}
    broker.assert_not_awaited()
    live.return_value=[{'sessionId':'sid','turnId':'turn'}]
    assert (await rpc.dispatch('codexUsage.consume',params))['outcome']=='reset'
    assert broker.await_count==1
    live.return_value=[]
    await rpc.dispatch('codexUsage.consume',{k:v for k,v in params.items() if k not in {'automatic','executions'}})
    assert broker.await_count==2, 'manual legacy requests must remain usable'
    assert (await rpc.dispatch('codexUsage.read',{'runtimeId':'codex','accountKey':key,'includeRunning':True}))['runningExecutions']==[]
