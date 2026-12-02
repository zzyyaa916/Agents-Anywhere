import asyncio
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from test_auto_resume import advance, interrupt, prepare
from test_auto_resume import api as api_fixture
from test_auto_resume import disable_worker as disable_worker_fixture
from test_auto_resume import setup as setup_fixture

from agent_server.api.auto_resume import service as factory
from agent_server.core.auto_resume import QueueSync

setup = setup_fixture
api = api_fixture
disable_worker = disable_worker_fixture


def connect(s):
    s.balance = {
        "status": "insufficient",
        "accountKey": "b" * 64,
        "balances": [{"currency": "CNY", "total": "0"}],
    }
    s.work = "interrupted"

    async def request(connector, method, params, **kwargs):
        if method == "accountUsage.balance":
            assert params.get("externalSessionId") in {None, "native-original"}
            return s.balance
        if method == "session.notices":
            return {"notices": []}
        if method == "session.send_message":
            assert s.work == "interrupted"
            s.work = "finished"
        return {"ok": True}

    s.rpc.request.side_effect = request
    if os.environ.get("AA_COST_DSH_COMBO") == "1":
        from agent_server.services.dsh_balance import DshBalanceService

        s.svc.balance = DshBalanceService(s.store, s.rpc)
        s.client.app.state.rpc = s.rpc
        s.client.app.state.dsh_balance_service = s.svc.balance
        s.svc.confirm_balance = factory(
            SimpleNamespace(app=s.client.app)
        ).confirm_balance
    else:

        async def get(*args, **kwargs):
            return s.balance

        s.svc.balance = SimpleNamespace(get=AsyncMock(side_effect=get))
        s.svc.confirm_balance = AsyncMock(return_value=True)


def sends(s):
    return [
        call
        for call in s.rpc.request.call_args_list
        if call.args[1] == "session.send_message"
    ]


@pytest.mark.parametrize("queue", [False, True])
def test_dsh_insufficient_unknown_then_positive_resumes_original_once(setup, queue):
    s = setup
    prepare(s, "dsh")
    connect(s)
    event = interrupt(s, quota=False, code="ACCOUNT_QUOTA")
    if os.environ.get("AA_COST_DSH_COMBO") == "1":
        shown = s.client.get("/api/v2/dsh-balances", headers=s.headers).json()[
            "balances"
        ]
        assert shown[0]["status"] == "insufficient"
        assert asyncio.run(s.svc.view(s.sid, user_id=s.user))["available"]

    if queue:
        asyncio.run(
            s.store.sync_resume_queue(
                s.sid,
                QueueSync(
                    origin="dsh-user-queue",
                    revision=1,
                    items=[
                        {
                            "id": "dsh-queued",
                            "content": "用户原话：继续修复\n不要改范围",
                        }
                    ],
                ),
            )
        )
    assert advance(s, event)["pending"]["state"] == "waiting"
    assert sends(s) == [] and s.work == "interrupted"
    s.balance = {"status": "unknown"}
    advance(s, event)
    assert sends(s) == []
    s.balance = {
        "status": "available",
        "accountKey": "b" * 64,
        "balances": [{"currency": "CNY", "total": "12.50"}],
    }
    assert advance(s, event)["pending"]["state"] == "sent"
    advance(s, event)
    assert len(sends(s)) == 1 and s.work == "finished"
    params = sends(s)[0].args[2]
    assert params["externalSessionId"] == "native-original"
    assert (
        params["content"] == "用户原话：继续修复\n不要改范围"
        if queue
        else "余额" in params["content"]
    )
    items, _ = asyncio.run(
        s.store.list_timeline_since(session_id=s.sid, after_seq=0, limit=100)
    )
    assert any(
        i.role == "system" and "自动续跑" in i.content.get("text", "") for i in items
    )


@pytest.mark.parametrize("action", ["user", "stop", "account", "blocked"])
def test_dsh_cancel_or_block_never_dispatches(setup, action):
    s = setup
    prepare(s, "dsh")
    connect(s)
    event = interrupt(s, quota=False, code="ACCOUNT_QUOTA")
    advance(s, event)
    if action == "user":
        asyncio.run(s.store.cancel_auto_resume(s.sid))
    elif action == "stop":
        asyncio.run(s.runs.interrupt_session(s.sid, user_id=s.user))
    elif action == "blocked":
        s.svc.confirm_balance = AsyncMock(return_value=False)
    s.balance = {
        "status": "available",
        "accountKey": ("c" if action == "account" else "b") * 64,
        "balances": [{"currency": "CNY", "total": "1"}],
    }
    advance(s, event)
    assert sends(s) == []


def test_dsh_three_continuations_cap_and_24_hour_bound(setup):
    s = setup
    prepare(s, "dsh")
    connect(s)
    for n in range(4):
        s.work = "interrupted"
        event = interrupt(s, quota=False, code="ACCOUNT_QUOTA")
        s.balance = {
            "status": "available",
            "accountKey": "b" * 64,
            "balances": [{"currency": "CNY", "total": "1"}],
        }
        data = advance(s, event)
        assert data["pending"]["state"] == ("sent" if n < 3 else "capped")
    assert len(sends(s)) == 3
    asyncio.run(s.store.cancel_auto_resume(s.sid))
    event = interrupt(s, quota=False, code="ACCOUNT_QUOTA")
    s.clock[0] = event["createdAt"] + 86401
    asyncio.run(s.svc.step(event["id"]))
    assert asyncio.run(s.store.auto_resume_view(s.sid))["pending"]["state"] == "expired"
    assert len(sends(s)) == 3


def test_dsh_restart_and_concurrent_workers_do_not_duplicate(setup):
    from agent_server.services.auto_resume.service import AutoResumeService

    s = setup
    prepare(s, "dsh")
    connect(s)
    event = interrupt(s, quota=False, code="ACCOUNT_QUOTA")
    advance(s, event)
    reopened = type(s.store)(
        db_url=os.environ["AGENT_SERVER_TEST_DB_URL"], file_storage=s.store.files
    )
    other = AutoResumeService(
        reopened,
        s.rpc,
        s.runs,
        s.usage,
        s.confirm,
        available=False,
        balance=s.svc.balance,
        confirm_balance=s.svc.confirm_balance,
        clock=lambda: s.clock[0],
    )
    s.balance = {
        "status": "available",
        "accountKey": "b" * 64,
        "balances": [{"currency": "CNY", "total": "1"}],
    }
    s.clock[0] += 301

    async def go():
        await asyncio.gather(s.svc.step(event["id"]), other.step(event["id"]))

    asyncio.run(go())
    assert len(sends(s)) == 1 and s.work == "finished"
