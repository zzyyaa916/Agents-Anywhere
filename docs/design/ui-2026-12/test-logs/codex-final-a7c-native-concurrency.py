"""Real SDK/native concurrent reads, empty isolated HOME; no supplier executions."""
import asyncio
import json
import tempfile
import time
from pathlib import Path

from openai_codex import AsyncCodex, CodexConfig

from connector.runtimes.codex.account_activity import AccountReply
from connector.runtimes.codex.sdk.account_query import read_account


async def main():
    with tempfile.TemporaryDirectory(prefix="aa-a7c-native-") as directory:
        home = Path(directory)
        (home / "codex").mkdir()
        config = CodexConfig(codex_bin="/opt/ai-runtimes/codex", cwd=directory,
                             env={"PATH": "/usr/bin:/bin", "HOME": directory,
                                  "CODEX_HOME": str(home / "codex"), "TZ": "Asia/Shanghai"})
        async with AsyncCodex(config) as sdk:
            low = sdk._client
            assert await read_account(low, AccountReply, 2) is not None
            rounds = []
            for _ in range(5):
                started = time.monotonic()
                results = await asyncio.gather(*(read_account(low, AccountReply, 0.05) for _ in range(5)))
                row = {"successes": sum(result is not None for result in results),
                       "elapsedMs": (time.monotonic() - started) * 1000}
                rounds.append(row)
                print(json.dumps(row), flush=True)
                assert row["successes"] == 5, "healthy concurrent identity reads were dropped"
                assert all(result.account is None for result in results), "must remain an isolated empty account"
                await asyncio.sleep(0.02)
            assert low._sync._router._response_waiters == {}
            (home / "second-codex").mkdir()
            second_config = CodexConfig(codex_bin="/opt/ai-runtimes/codex", cwd=directory,
                env={"PATH": "/usr/bin:/bin", "HOME": directory,
                     "CODEX_HOME": str(home / "second-codex"), "TZ": "Asia/Shanghai"})
            async with AsyncCodex(second_config) as second:
                router = low._sync._router
                original = router.route_response
                router.route_response = lambda message: None
                blocked = asyncio.create_task(read_account(low, AccountReply, 2))
                try:
                    await asyncio.sleep(0.005)
                    healthy = await asyncio.gather(*(read_account(second._client, AccountReply, 0.05) for _ in range(5)))
                    assert all(result is not None for result in healthy)
                    print(json.dumps({"unresponsiveNativeConnection": 1, "otherNativeConnectionSuccesses": 5}), flush=True)
                finally:
                    blocked.cancel()
                    await asyncio.gather(blocked, return_exceptions=True)
                    router.route_response = original
                    await asyncio.sleep(0.02)
            print(json.dumps({"rounds": rounds, "realNative": True, "realAccount": False, "supplierDebit": False}))


asyncio.run(main())
