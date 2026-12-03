import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from connector.server.client import BackendRpcClient


def test_heartbeat_only_reports_probed_running_instances():
    async def check():
        entries = {
            "alive": SimpleNamespace(
                status="running",
                runtime=SimpleNamespace(probe_health=AsyncMock()),
            ),
            "dead": SimpleNamespace(
                status="running",
                runtime=SimpleNamespace(
                    probe_health=AsyncMock(side_effect=RuntimeError("dead"))
                ),
            ),
            "stopped": SimpleNamespace(status="stopped", runtime=None),
        }
        client = object.__new__(BackendRpcClient)
        client.agent_runtime_supervisor = SimpleNamespace(
            runtimes=tuple(entries), entry_or_none=entries.get
        )
        client.config = SimpleNamespace(heartbeat_seconds=1)
        received = []

        async def send(method, params):
            received.append((method, params))
            raise asyncio.CancelledError()

        client.send_notification = send
        try:
            await client._heartbeat_loop()
        except asyncio.CancelledError:
            pass
        assert received == [("connector.heartbeat", {"runtimeIds": ["alive"]})]

    asyncio.run(check())


def test_codex_heartbeat_reads_backend_instead_of_static_capabilities():
    from connector.runtimes.codex.runtime import CodexRuntime

    async def check():
        runtime = object.__new__(CodexRuntime)
        runtime.client = SimpleNamespace(list_models=AsyncMock())
        await runtime.probe_health()
        runtime.client.list_models.assert_awaited_once()
        runtime.client.list_models.side_effect = RuntimeError("backend exited")
        try:
            await runtime.probe_health()
        except RuntimeError as error:
            assert str(error) == "backend exited"
        else:
            raise AssertionError("a dead backend must not emit a heartbeat")

    asyncio.run(check())
