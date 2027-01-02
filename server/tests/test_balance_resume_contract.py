"""Run on the cost + auto-resume combination; isolated cost branch reports dependency skip."""

from types import SimpleNamespace

import pytest

pytest.importorskip("agent_server.api.auto_resume")
from agent_server.api.auto_resume import service as resume_factory
from agent_server.services.dsh_balance import DshBalanceService
from test_auto_resume import advance, interrupt, prepare
from test_auto_resume import (
    api as api_fixture,
)
from test_auto_resume import (
    disable_worker as worker_fixture,
)
from test_auto_resume import (
    setup as setup_fixture,
)

setup = setup_fixture
api = api_fixture
disable_worker = worker_fixture


@pytest.mark.parametrize(
    "amount,state,sent",
    [
        ("0", "insufficient", False),
        ("1.50", "available", True),
        (None, "unknown", False),
    ],
)
def test_same_balance_for_usage_display_and_resume_gate(setup, amount, state, sent):
    s = setup
    prepare(s, "dsh")

    async def request(connector, method, params, **kw):
        if method == "accountUsage.balance":
            if amount is None:
                raise TimeoutError("read failed")
            return {
                "status": "available",
                "accountKey": "b" * 64,
                "balances": [{"currency": "CNY", "total": amount}],
            }
        if method == "session.state":
            return {"state": {"sessionId": s.sid, "runtime": "dsh", "runtimeId": "dsh",
                              "externalSessionId": "native-original", "status": "error"}}
        if method == "session.notices":
            return {"notices": []}
        return {"ok": True}

    s.rpc.request.side_effect = request
    s.svc.balance = DshBalanceService(s.store, s.rpc)
    s.client.app.state.rpc = s.rpc
    s.client.app.state.dsh_balance_service = s.svc.balance
    s.svc.confirm_balance = resume_factory(
        SimpleNamespace(app=s.client.app)
    ).confirm_balance
    event = interrupt(s, quota=False, code="ACCOUNT_QUOTA")
    shown = s.client.get("/api/v2/dsh-balances", headers=s.headers).json()["balances"][
        0
    ]
    assert shown["status"] == state
    advance(s, event)
    calls = [
        c for c in s.rpc.request.call_args_list if c.args[1] == "session.send_message"
    ]
    assert bool(calls) == sent
    advance(s, event)
    assert len(
        [c for c in s.rpc.request.call_args_list if c.args[1] == "session.send_message"]
    ) == int(sent)

def test_balance_manual_refresh_bypasses_unknown_cache():
    import asyncio
    from unittest.mock import AsyncMock

    async def run():
        store = SimpleNamespace(dsh_balance_sources=AsyncMock(return_value=[{"connectorId":"c","runtimeId":"d"}]))
        rpc = SimpleNamespace(is_online=AsyncMock(side_effect=[False, True]), request=AsyncMock(return_value={
            "status":"available", "accountKey":"a"*64, "balances":[{"currency":"CNY","total":"10.25"}],
        }))
        service = DshBalanceService(store, rpc)
        assert (await service.list("u"))[0]["status"] == "unknown"
        assert (await service.list("u"))[0]["status"] == "unknown"
        assert (await service.list("u", force=True))[0]["balances"][0]["total"] == "10.25"
        rpc.request.assert_awaited_once()

    asyncio.run(run())
