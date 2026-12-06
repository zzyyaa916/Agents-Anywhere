"""A-7 mechanism probe: production execution_account_key(timeout=0.05) against a low-level client whose request()
has the same shape as openai_codex AsyncCodexClient.request (asyncio.to_thread + blocking waiter.get() without timeout).
Native reply is withheld (hung app-server). Measures default-executor threads and latency of an unrelated asyncio.to_thread
call (Connector fs/worktree RPCs use asyncio.to_thread)."""
import asyncio,json,os,queue,threading,time
from connector.runtimes.codex import account_activity as aa
import connector.runtimes.codex.sdk.client as sc
gate=queue.Queue()
class Low:
    def thread_start(self):...
    def turn_start(self):...
    async def request(self,method,params,*,response_model):
        def blocking():
            item=gate.get()   # same as client.py:_request_raw waiter.get() with no timeout
            return response_model.model_validate(item)
        return await asyncio.to_thread(blocking)
class Wrapper: _client=Low()
class Client: _client=Wrapper()
sc_orig=aa.codex_low_level_client
aa.codex_low_level_client=lambda c: Low() if c is not None else None
async def unrelated():
    t=time.monotonic(); await asyncio.to_thread(lambda: None); return round((time.monotonic()-t)*1000,3)
async def main():
    workers=min(32,(os.cpu_count() or 1)+4); out={'cpu':os.cpu_count(),'defaultExecutorMax':workers,'steps':[]}
    base=threading.active_count()
    for n in (1,4,workers-1,workers,workers+8):
        while len([t for t in threading.enumerate() if t.name.startswith('asyncio_')])<n:
            r=await aa.execution_account_key(Client(),timeout=0.05); assert r is None
        try: lat=await asyncio.wait_for(unrelated(),timeout=3)
        except TimeoutError: lat='>3000 (starved)'
        out['steps'].append({'hungAccountReads':n,'blockedThreads':threading.active_count()-base,'unrelatedToThreadMs':lat}); print(out['steps'][-1],file=__import__('sys').stderr,flush=True)
    for _ in range(200): gate.put({'account':{'type':'chatgpt','email':'late@example.invalid'}})
    await asyncio.sleep(0.5)
    try: lat=await asyncio.wait_for(unrelated(),timeout=3)
    except TimeoutError: lat='>3000'
    out['afterLateReplies']={'blockedThreads':threading.active_count()-base,'unrelatedToThreadMs':lat,
        'note':'late replies are consumed by abandoned threads and discarded; no state written'}
    print(json.dumps(out,ensure_ascii=False,indent=1),flush=True); os._exit(0)
asyncio.run(main())
