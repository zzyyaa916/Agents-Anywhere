"""Observed authentication/transport changes revoke old execution eligibility, never establish it."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from connector.account_usage import identity
from connector.runtimes.codex.account_activity import bound_running_executions
from connector.runtimes.codex.sdk.client import CodexSdkClient
from connector.runtimes.codex.turns.actions import CodexTurnActions
from tests.test_codex_account_activity import NativeClient


def context():
    client = CodexSdkClient(SimpleNamespace(_client=NativeClient()))
    key = identity('codex', 'native@example.invalid')['account_key']
    actions = CodexTurnActions(host=None, client=client,
        session_states={'sid': SimpleNamespace(status='running')}, source_states=None,
        active_turn_ids={'sid': 'turn'}, notices=None, ensure_started=AsyncMock(), pending_messages=None)
    runtime = SimpleNamespace(client=client, _turns=SimpleNamespace(actions=actions),
        _active_turn_ids=actions.active_turn_ids, _session_states=actions.session_states)
    return client, actions, runtime, key


@pytest.mark.anyio
@pytest.mark.parametrize('event', ['account/updated', 'transport'])
async def test_changed_scope_does_not_requalify_old_execution(event):
    client, actions, runtime, key = context()
    await actions._bind_account('sid', 'turn', key)
    assert await bound_running_executions(runtime, key) == [{'sessionId': 'sid', 'turnId': 'turn'}]
    if event == 'transport':
        client._clear_native_ownership()
    else:
        await client._emit({'method': event, 'params': {'authMode': None}})
        await client._emit({'method': event, 'params': {'authMode': 'chatgpt'}})
    assert await bound_running_executions(runtime, key) == [], 'same current account cannot revive a retired execution'


@pytest.mark.anyio
async def test_auth_change_while_binding_response_is_late_cannot_bind(monkeypatch):
    import connector.runtimes.codex.account_activity as activity
    client, actions, _runtime, key = context()
    gate = asyncio.Event()
    async def read(_client):
        await gate.wait()
        return key
    monkeypatch.setattr(activity, 'execution_account_key', read)
    task = asyncio.create_task(actions._bind_account('sid', 'turn', key))
    await asyncio.sleep(0)
    await client._emit({'method': 'account/updated', 'params': {'authMode': None}})
    gate.set()
    await task
    assert actions.turn_accounts == {}
