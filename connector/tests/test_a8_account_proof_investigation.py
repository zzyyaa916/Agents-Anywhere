"""A8 investigation gates; synthetic identity replies are not native account proof."""

from types import SimpleNamespace

import pytest

from connector.account_usage import identity
from connector.runtimes.codex.account_activity import (
    bound_running_executions,
    execution_account_key,
    execution_scope,
)


class ControlledNative:
    """Native client on the SDK sync transport used since A-7a (account_query)."""

    def __init__(self, email="a@example.invalid"):
        from openai_codex.client import MessageRouter

        self.email = email
        self.hold = False
        self.pending = []
        self.cancelled = False
        router = MessageRouter()
        discard = router.discard_response_waiter

        def discard_waiter(request_id):
            if request_id in self.pending:
                self.cancelled = True  # the timed-out query was abandoned, not kept pending
            return discard(request_id)

        router.discard_response_waiter = discard_waiter
        self._sync = SimpleNamespace(_router=router, _write_message=self.write_message)

    def thread_start(self):
        pass

    def turn_start(self):
        pass

    def write_message(self, message):
        assert message["method"] == "account/read"
        if self.hold:
            self.pending.append(message["id"])
            return
        self._sync._router.route_response({
            "id": message["id"],
            "result": {"account": {"type": "chatgpt", "email": self.email}},
        })


def runtime(low, binding=None):
    client = SimpleNamespace(_client=SimpleNamespace(_client=low))
    binding = binding or {}
    # Bind the way turn actions do since 89d221d6: account plus transport/auth scope.
    scopes = {sid: (turn, execution_scope(client)) for sid, (turn, _key) in binding.items()}
    return SimpleNamespace(
        client=client,
        _turns=SimpleNamespace(actions=SimpleNamespace(turn_accounts=binding, turn_account_scopes=scopes)),
        _active_turn_ids={"session": "native-turn"},
        _session_states={"session": SimpleNamespace(status="running")},
    )


@pytest.mark.anyio
async def test_50ms_timeout_cancels_query_not_a_recoverable_pending_proof():
    low = ControlledNative()
    low.hold = True
    rt = runtime(low)
    assert await execution_account_key(rt.client, timeout=0.05) is None
    assert low.cancelled
    low.hold = False
    key = await execution_account_key(rt.client)
    assert key == identity("codex", "a@example.invalid")["account_key"]
    assert await bound_running_executions(rt, key) == [], "late login read is not execution binding"


@pytest.mark.anyio
@pytest.mark.parametrize("source", ["nativeGoal", "ipcFollower", "ipcOwnerQueue"])
async def test_unbound_real_running_state_is_not_enough_for_any_origin(source):
    low = ControlledNative()
    rt = runtime(low)
    rt._session_states["session"].source = source
    key = identity("codex", low.email)["account_key"]
    assert await bound_running_executions(rt, key) == []


@pytest.mark.anyio
async def test_late_read_after_account_switch_cannot_bind_the_old_execution():
    low = ControlledNative()
    rt = runtime(low)
    execution_account = identity("codex", low.email)["account_key"]
    low.email = "b@example.invalid"
    now = await execution_account_key(rt.client)
    assert now != execution_account
    # A naive post-only binder would now debit B for A's running turn.
    assert await bound_running_executions(rt, now) == []


@pytest.mark.anyio
@pytest.mark.parametrize("state", ["idle", "waiting_approval", "waiting", "error", "limited"])
async def test_existing_binding_is_rechecked_during_execution(state):
    low = ControlledNative()
    key = identity("codex", low.email)["account_key"]
    rt = runtime(low, {"session": ("native-turn", key)})
    assert await bound_running_executions(rt, key) == [{"sessionId": "session", "turnId": "native-turn"}]
    rt._session_states["session"].status = state
    assert await bound_running_executions(rt, key) == []


@pytest.mark.anyio
async def test_existing_proof_does_not_follow_new_turn_or_new_account():
    low = ControlledNative()
    key = identity("codex", low.email)["account_key"]
    rt = runtime(low, {"session": ("native-turn", key)})
    rt._active_turn_ids["session"] = "new-turn"
    assert await bound_running_executions(rt, key) == []
    rt._active_turn_ids["session"] = "native-turn"
    low.email = "b@example.invalid"
    assert await bound_running_executions(rt, key) == []
