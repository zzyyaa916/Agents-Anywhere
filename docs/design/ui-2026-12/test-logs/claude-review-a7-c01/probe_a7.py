import asyncio, threading, time, json, sys
from types import SimpleNamespace
from openai_codex.client import MessageRouter
from connector.runtimes.codex.account_activity import AccountReply, execution_account_key
from connector.runtimes.codex.sdk.account_query import read_account
R={}
class T:
    def __init__(s, delay=None, result=None, block=None):
        s._router=MessageRouter(); s.delay=delay; s.result=result or {"account":{"type":"chatgpt","email":"a@example.invalid"}}; s.block=block; s.writes=[]
    def _write_message(s,m):
        s.writes.append(m["id"])
        if s.block: s.block.wait()
        if s.delay is None: return
        def reply(): time.sleep(s.delay); s._router.route_response({"id":m["id"],"result":s.result})
        threading.Thread(target=reply,daemon=True).start()
def low(t): return SimpleNamespace(_sync=t)
def nq(): return sum(x.name=="codex-account-query" for x in threading.enumerate())
async def settle():
    for _ in range(500):
        if nq()==0: return True
        await asyncio.sleep(0.002)
    return False
async def main():
    # 1 budget: unresponsive, 50ms
    ts=[]
    for _ in range(20):
        t=T(); s=time.perf_counter(); r=await read_account(low(t),AccountReply,0.05); ts.append((time.perf_counter()-s)*1000); assert r is None
    await settle(); R["unresponsive50ms_wall_ms_max"]=round(max(ts),2); R["unresponsive50ms_wall_ms_min"]=round(min(ts),2)
    # 2 healthy concurrency: reader replies after 5ms; 10 concurrent sessions
    t=T(delay=0.005); rs=await asyncio.gather(*(read_account(low(t),AccountReply,0.05) for _ in range(10)))
    R["healthy5ms_10concurrent_succeeded"]=sum(r is not None for r in rs); await settle()
    # 2b dispatch while post-start _bind_account (2s timeout) is in flight on a slow-but-healthy host (30ms)
    t=T(delay=0.03); bind=asyncio.create_task(read_account(low(t),AccountReply,2)); await asyncio.sleep(0.001)
    other=T(delay=0.001); r=await read_account(low(other),AccountReply,0.05); R["dispatch_during_other_bind_result"]=None if r is None else "ok"
    R["bind_result"]="ok" if await bind else None; await settle()
    # 3 malformed list result through caller
    t=T(delay=0.0,result=[1,2]); 
    try: r=await read_account(low(t),AccountReply,0.05); R["malformed_list_read_account"]=repr(r)
    except Exception as e: R["malformed_list_read_account"]="raises "+type(e).__name__
    await settle()
    # 4 late reply not delivered to next request
    t=T(); await read_account(low(t),AccountReply,0.01); await settle(); late=t.writes[-1]
    t._router.route_response({"id":late,"result":{"account":{"type":"chatgpt","email":"LATE@example.invalid"}}})
    t.delay=0.002; t.result={"account":{"type":"chatgpt","email":"fresh@example.invalid"}}
    r=await read_account(low(t),AccountReply,0.05); R["after_late_reply_email"]=r.account["email"]; R["waiters_after"]=len(t._router._response_waiters); await settle()
    # 5 stuck write: global cap, other runtime fail latency, executor unaffected
    ev=threading.Event(); stuck=T(block=ev); await read_account(low(stuck),AccountReply,0.01)
    s=time.perf_counter(); rs=await asyncio.gather(*(read_account(low(T(delay=0.001)),AccountReply,0.05) for _ in range(200))); R["stuck_other_runtime_200_all_none"]=all(r is None for r in rs); R["stuck_other_runtime_wall_ms"]=round((time.perf_counter()-s)*1000,2); R["stuck_threads"]=nq()
    import tempfile,os; d=tempfile.mkdtemp(); 
    s=time.perf_counter(); await asyncio.gather(*(asyncio.to_thread(open(os.path.join(d,f"f{i}"),"w").write,"x") for i in range(200))); R["file_ops_200_during_stuck_ms"]=round((time.perf_counter()-s)*1000,2)
    ev.set(); R["stuck_released"]=await settle(); R["stuck_waiters_left"]=len(stuck._router._response_waiters)
    r=await read_account(low(T(delay=0.001)),AccountReply,0.05); R["recovered_after_unstick"]=r is not None; await settle()
    # 6 cancel latency with 60s timeout
    t=T(); task=asyncio.create_task(read_account(low(t),AccountReply,60)); await asyncio.sleep(0.005); s=time.perf_counter(); task.cancel()
    try: await task
    except asyncio.CancelledError: pass
    await settle(); R["cancel_worker_release_ms"]=round((time.perf_counter()-s)*1000,2); R["cancel_waiters"]=len(t._router._response_waiters)
    # 7 1000 sequential timeouts thread/waiter bound
    t=T(); mx=0
    for _ in range(1000): await read_account(low(t),AccountReply,0.001); mx=max(mx,nq())
    await settle(); R["seq1000_max_threads"]=mx; R["seq1000_waiters_left"]=len(t._router._response_waiters)
    print(json.dumps(R,indent=1))
asyncio.run(main())
