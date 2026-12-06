"""A8 investigation gates; synthetic identity replies are not native account proof."""

import asyncio
from types import SimpleNamespace

import pytest

from connector.account_usage import identity
from connector.runtimes.codex.account_activity import (
    execution_account_key,
    running_executions,
)


class ControlledNative:
    def __init__(self, email="a@example.invalid"):
        self.email = email
        self.gate = None
        self.cancelled = False

    def thread_start(self):
        pass

    def turn_start(self):
        pass

    async def request(self, method, params, *, response_model):
        assert method == "account/read"
        try:
            if self.gate is not None:
                await self.gate.wait()
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        return response_model(account={"type": "chatgpt", "email": self.email})


def runtime(low, binding=None):
    return SimpleNamespace(
        client=SimpleNamespace(_client=SimpleNamespace(_client=low)),
        _turns=SimpleNamespace(actions=SimpleNamespace(turn_accounts=binding or {})),
        _active_turn_ids={"session": "native-turn"},
        _session_states={"session": SimpleNamespace(status="running")},
    )


@pytest.mark.anyio
async def test_50ms_timeout_cancels_query_not_a_recoverable_pending_proof():
    low = ControlledNative()
    low.gate = asyncio.Event()
    rt = runtime(low)
    assert await execution_account_key(rt.client, timeout=0.05) is None
    assert low.cancelled
    low.gate.set()
    key = await execution_account_key(rt.client)
    assert key == identity("codex", "a@example.invalid")["account_key"]
    assert await running_executions(rt, key) == [], "late login read is not execution binding"


@pytest.mark.anyio
@pytest.mark.parametrize("source", ["nativeGoal", "ipcFollower", "ipcOwnerQueue"])
async def test_unbound_real_running_state_is_not_enough_for_any_origin(source):
    low = ControlledNative()
    rt = runtime(low)
    rt._session_states["session"].source = source
    key = identity("codex", low.email)["account_key"]
    assert await running_executions(rt, key) == []


@pytest.mark.anyio
async def test_late_read_after_account_switch_cannot_bind_the_old_execution():
    low = ControlledNative()
    rt = runtime(low)
    execution_account = identity("codex", low.email)["account_key"]
    low.email = "b@example.invalid"
    now = await execution_account_key(rt.client)
    assert now != execution_account
    # A naive post-only binder would now debit B for A's running turn.
    assert await running_executions(rt, now) == []


@pytest.mark.anyio
@pytest.mark.parametrize("state", ["idle", "waiting_approval", "waiting", "error", "limited"])
async def test_existing_binding_is_rechecked_during_execution(state):
    low = ControlledNative()
    key = identity("codex", low.email)["account_key"]
    rt = runtime(low, {"session": ("native-turn", key)})
    assert await running_executions(rt, key) == [{"sessionId": "session", "turnId": "native-turn"}]
    rt._session_states["session"].status = state
    assert await running_executions(rt, key) == []


@pytest.mark.anyio
async def test_existing_proof_does_not_follow_new_turn_or_new_account():
    low = ControlledNative()
    key = identity("codex", low.email)["account_key"]
    rt = runtime(low, {"session": ("native-turn", key)})
    rt._active_turn_ids["session"] = "new-turn"
    assert await running_executions(rt, key) == []
    rt._active_turn_ids["session"] = "native-turn"
    low.email = "b@example.invalid"
    assert await running_executions(rt, key) == []
