"""Real SDK + isolated native app-server identity read; no supplier request/debit."""
import asyncio
import json
import tempfile
from pathlib import Path

from openai_codex import AsyncCodex, CodexConfig

from connector.runtimes.codex.account_activity import AccountReply
from connector.runtimes.codex.sdk.account_query import read_account


async def main():
    with tempfile.TemporaryDirectory(prefix="aa-final-a7-") as directory:
        home = Path(directory)
        codex_home = home / "codex"
        codex_home.mkdir()
        config = CodexConfig(
            codex_bin="/opt/ai-runtimes/codex", cwd=directory,
            env={"PATH": "/usr/bin:/bin", "HOME": directory,
                 "CODEX_HOME": str(codex_home), "TZ": "Asia/Shanghai"},
        )
        async with AsyncCodex(config) as sdk:
            low = sdk._client
            result = await read_account(low, AccountReply, 2)
            assert result is not None
            assert result.account is None, "isolated HOME must not contain a real account"
            assert low._sync._router._response_waiters == {}
            # Drop actual account replies at the real SDK router, not at an async mock.
            router = low._sync._router
            original = router.route_response
            captured = []

            def delayed(message):
                captured.append(message)

            router.route_response = delayed
            assert await read_account(low, AccountReply, 0.02) is None
            await asyncio.sleep(0.03)
            assert router._response_waiters == {}
            router.route_response = original
            for message in captured:
                original(message)
            assert await read_account(low, AccountReply, 2) is not None
            assert router._response_waiters == {}
            print(json.dumps({"realNativeIdentityQuery": "passed", "realSDKTimeoutCleanup": "passed",
                              "lateReplyAndRecovery": "passed", "supplierExecution": False,
                              "realAccount": False, "debit": False}))


asyncio.run(main())
