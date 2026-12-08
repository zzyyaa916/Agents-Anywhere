import asyncio,json,tempfile
from pathlib import Path
from openai_codex import AsyncCodex, CodexConfig
from connector.runtimes.codex.account_activity import AccountReply
from connector.runtimes.codex.sdk.account_query import read_account
async def main():
    with tempfile.TemporaryDirectory() as d:
        (Path(d)/"c").mkdir()
        cfg=CodexConfig(codex_bin="/opt/ai-runtimes/codex",cwd=d,env={"PATH":"/usr/bin:/bin","HOME":d,"CODEX_HOME":d+"/c"})
        async with AsyncCodex(cfg) as sdk:
            low=sdk._client; await read_account(low,AccountReply,2)
            out=[]
            for _ in range(5):
                rs=await asyncio.gather(*(read_account(low,AccountReply,0.05) for _ in range(5)))
                out.append(sum(r is not None for r in rs)); await asyncio.sleep(0.05)
            print(json.dumps({"realNative_5concurrent_50ms_successes_per_round":out}))
asyncio.run(main())
