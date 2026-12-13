import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from agent_server.services.dsh_balance import DshBalanceService


def test_slow_balance_source_does_not_block_other_sources_or_mix_session_cache():
    async def scenario():
        started, release = asyncio.Event(), asyncio.Event()

        async def request(connector, method, params, *, timeout):
            if connector == "slow":
                started.set()
                await release.wait()
            return {
                "status": "available",
                "accountKey": "a" * 64,
                "balances": [{"currency": "CNY", "total": "12" if params.get("externalSessionId") else "1"}],
            }

        store = SimpleNamespace(dsh_balance_sources=AsyncMock(return_value=[
            {"connectorId": "slow", "runtimeId": "dsh"},
            {"connectorId": "fast", "runtimeId": "dsh"},
        ]))
        rpc = SimpleNamespace(is_online=AsyncMock(return_value=True), request=AsyncMock(side_effect=request))
        service = DshBalanceService(store, rpc)
        slow = asyncio.create_task(service.get("slow", "dsh", user_id="owner"))
        try:
            await asyncio.wait_for(started.wait(), 1)
            fast = await asyncio.wait_for(service.get("fast", "dsh", user_id="owner"), 1)
            scoped = await service.get("fast", "dsh", user_id="owner", session_id="session", external_session_id="native")
            assert fast["balances"][0]["total"] == "1"
            assert scoped["balances"][0]["total"] == "12"
            assert not slow.done()
        finally:
            release.set()
            await slow

    asyncio.run(scenario())
