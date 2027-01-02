"""Native execution-account proof for automatic credits; never forwards credentials."""

from contextlib import contextmanager
from contextvars import ContextVar

from pydantic import BaseModel, ConfigDict

from connector.runtimes.codex.sdk.account_query import read_account
from connector.runtimes.codex.sdk.client import codex_low_level_client

_account_binding_enabled = ContextVar("auto_reset_account_binding", default=False)


_resume_account = ContextVar("codex_resume_account", default=None)


def resume_account():
    return _resume_account.get()


@contextmanager
def account_binding_scope(enabled, *, resume=None):
    token = _account_binding_enabled.set(enabled is True)
    expected = _resume_account.set(resume)
    try:
        yield
    finally:
        _resume_account.reset(expected)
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


def execution_scope(client):
    """Observed transport/auth invalidation scope; never an execution-account proof."""
    low = codex_low_level_client(getattr(client, "_client", None))
    if low is None:
        return None
    return (low, getattr(client, "_generation", 0), getattr(client, "_account_generation", 0))


PROOF = "linux-file-turn-v1"


class LoginState(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    restartRequired: bool
    loginIntact: bool = False


async def login_changed(native):
    from connector.core.fork_profile import broker_executable
    from connector.runtimes.codex.sdk.account_query import bounded_query

    try:
        low = codex_low_level_client(native)
        if low is None or not broker_executable("codex"):
            return False
        state = await bounded_query(low, LoginState, 0.25, "aa/codexLoginState", {})
        return state is not None and state.restartRequired
    except Exception:  # Older brokers do not support this local-only query.
        return False


async def resume_login_matches(client, expected, *, transport=None):
    """Use the executing SDK, not the separate CLI collector, for the final check."""
    from connector.core.fork_profile import broker_executable
    from connector.runtimes.codex.sdk.account_query import bounded_query

    scope = execution_scope(client)
    if (not scope or not expected or getattr(client, "_model_gateway", None)
            or (transport is not None and transport is not scope[0])):
        return False
    try:
        if await execution_account_key(client) != expected:
            return False
        if broker_executable("codex"):
            state = await bounded_query(scope[0], LoginState, 1, "aa/codexLoginState", {})
            if not state or not state.loginIntact or state.restartRequired:
                return False
        return execution_scope(client) == scope
    except Exception:
        return False


class ObservedTurn(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirmed: bool


def trusted_execution_proof_available(stamp=None) -> bool:
    return isinstance(stamp, list) and len(stamp) == 4 and all(type(i) is int and i >= 0 for i in stamp)


async def running_executions(runtime, account_key, stamp=None):
    """Require the execution host to attest a direct, metered and still-active turn."""
    from connector.runtimes.codex.sdk.account_query import bounded_query

    if not trusted_execution_proof_available(stamp):
        return []
    native = getattr(runtime, "native_runtime", runtime)
    actions = getattr(getattr(native, "_turns", None), "actions", None)
    client = getattr(native, "client", None)
    scope = execution_scope(client)
    if actions is None or scope is None or getattr(client, "_model_gateway", None):
        return []
    eligible = []
    for sid, (turn, original) in actions.turn_account_scopes.copy().items():
        if original != scope or actions.active_turn_ids.get(sid) != turn:
            continue
        state = actions.session_states.get(sid)
        thread = getattr(state, "external_session_id", None)
        if not thread or state.status != "running":
            continue
        try:
            if await execution_account_key(client) != account_key or execution_scope(client) != scope:
                return []
            proof = await bounded_query(scope[0], ObservedTurn, 1, "aa/observedCodexTurn",
                                        {"threadId": thread, "turnId": turn, "stamp": stamp})
        except Exception:  # An old, closed or incompatible transport cannot attest a turn.
            continue
        if (proof and proof.confirmed and execution_scope(client) == scope
                and actions.turn_account_scopes.get(sid) == (turn, scope)
                and actions.active_turn_ids.get(sid) == turn
                and actions.session_states.get(sid) is state and state.status == "running"):
            eligible.append({"sessionId": sid, "turnId": turn, "proof": PROOF})
    return eligible


async def bound_running_executions(runtime, account_key):
    """Revocation-only binding check; never sufficient on its own (see above)."""
    native = getattr(runtime, "native_runtime", runtime)
    actions = getattr(getattr(native, "_turns", None), "actions", None)
    bound = getattr(actions, "turn_accounts", {})
    active = getattr(native, "_active_turn_ids", {})
    states = getattr(native, "_session_states", None)
    client = getattr(native, "client", None)
    scope = execution_scope(client)
    scopes = getattr(actions, "turn_account_scopes", {})
    if (
        not states or scope is None
        or not any(scopes.get(sid) == (turn, scope) for sid, turn in active.copy().items())
        or await execution_account_key(client) != account_key
        or execution_scope(client) != scope
    ):
        return []
    return [
        {"sessionId": sid, "turnId": turn}
        for sid, turn in active.copy().items()
        if bound.get(sid) == (turn, account_key)
        and scopes.get(sid) == (turn, scope)
        and (state := states.get(sid)) is not None
        and state.status == "running"
    ]
