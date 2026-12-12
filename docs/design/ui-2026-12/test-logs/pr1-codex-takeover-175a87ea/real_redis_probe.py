"""Real isolated Redis coordinator checks; not Windows incident reproduction."""
import asyncio, json, os
from agent_server.infra.redis_coordinator import RedisCoordinator

async def main():
    url=os.environ['AUDIT_REDIS_URL'];a=RedisCoordinator(url,prefix='pr1-codex-takeover');b=RedisCoordinator(url,prefix='pr1-codex-takeover');checks=[]
    await a.start();await b.start()
    try:
        async with a.lock('connector-lifecycle:test-only',timeout_seconds=1,lease_seconds=.3):
            await asyncio.sleep(.7)
            assert await a.client.pttl(a.key('lock','connector-lifecycle:test-only')) > 0
            checks.append('lease-renewed-past-initial-ttl')
            try:
                async with b.lock('connector-lifecycle:test-only',timeout_seconds=.15):
                    raise AssertionError('second coordinator acquired held lock')
            except TimeoutError: checks.append('second-coordinator-excluded')
        async with b.lock('connector-lifecycle:test-only',timeout_seconds=1):
            checks.append('release-allows-next-owner')
        entered=asyncio.Event()
        async def holder():
            async with a.lock('cancel-test',timeout_seconds=1):
                entered.set();await asyncio.Event().wait()
        task=asyncio.create_task(holder());await entered.wait();task.cancel()
        try:await task
        except asyncio.CancelledError:pass
        async with b.lock('cancel-test',timeout_seconds=1):checks.append('cancel-releases-lock')
        async with a.lock('reentry-test',timeout_seconds=.2):
            try:
                async with a.lock('reentry-test',timeout_seconds=.1):raise AssertionError('unexpected reentry')
            except TimeoutError:checks.append('same-task-reentry-rejected-as-source-specifies')
        print(json.dumps({'passed':len(checks),'failed':0,'skipped':0,'checks':checks,'scope':'real isolated Redis; two coordinator objects, not two Server processes'}))
    finally:await a.close();await b.close()
asyncio.run(main())
