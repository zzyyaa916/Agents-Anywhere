"""Native execution-account proof for automatic credits; never forwards credentials."""

from contextlib import contextmanager
from contextvars import ContextVar

from pydantic import BaseModel, ConfigDict

from connector.runtimes.codex.sdk.account_query import read_account
from connector.runtimes.codex.sdk.client import codex_low_level_client

_account_binding_enabled = ContextVar("auto_reset_account_binding", default=False)


@contextmanager
def account_binding_scope(enabled):
    token = _account_binding_enabled.set(enabled is True)
    try:
        yield
    finally:
        _account_binding_enabled.reset(token)


def account_binding_enabled():
    return _account_binding_enabled.get()


class AccountReply(BaseModel):
    model_config = ConfigDict(extra="allow")
    account: dict | None = None


async def execution_account_key(client, *, timeout=2):
    from connector.account_usage import identity

    low = codex_low_level_client(getattr(client, "_client", None))
    if low is None:
        return None
    try:
        result = await read_account(low, AccountReply, timeout)
        if result is None or codex_low_level_client(getattr(client, "_client", None)) is not low:
            return None
        account = result.account or {}
        return (
            identity("codex", account.get("email"))["account_key"]
            if account.get("type") == "chatgpt"
            else None
        )
    except Exception:  # noqa: BLE001 -- unknown native identity disables automatic debit, not execution.
        return None


async def running_executions(runtime, account_key):
    native = getattr(runtime, "native_runtime", runtime)
    actions = getattr(getattr(native, "_turns", None), "actions", None)
    bound = getattr(actions, "turn_accounts", {})
    active = getattr(native, "_active_turn_ids", {})
    states = getattr(native, "_session_states", None)
    if (
        not states
        or await execution_account_key(getattr(native, "client", None)) != account_key
    ):
        return []
    return [
        {"sessionId": sid, "turnId": turn}
        for sid, turn in active.copy().items()
        if bound.get(sid) == (turn, account_key)
        and (state := states.get(sid)) is not None
        and state.status == "running"
    ]
