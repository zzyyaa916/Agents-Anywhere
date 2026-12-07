import asyncio,pytest,sys
from pathlib import Path
sys.path[:0]=[str(Path.cwd()),str(Path.cwd()/'connector')]
class Diagnostics:
 @pytest.fixture(autouse=True)
 async def diagnostic(self,anyio_backend):
  async def snapshot():
   await asyncio.sleep(35)
   for task in asyncio.all_tasks():
    chain=[];coroutine=task.get_coro()
    while coroutine is not None:
     frame=getattr(coroutine,'cr_frame',None)or getattr(coroutine,'ag_frame',None)
     if frame:chain.append(f'{frame.f_code.co_filename}:{frame.f_lineno}:{frame.f_code.co_name}')
     coroutine=getattr(coroutine,'cr_await',None)or getattr(coroutine,'ag_await',None)
    print('AWAIT_STACK',chain,flush=True)
  watcher=asyncio.create_task(snapshot())
  try:yield
  finally:watcher.cancel();await asyncio.gather(watcher,return_exceptions=True)
raise SystemExit(pytest.main(['-v','-s','experiments/a8_local_bridge/test_crash.py','experiments/a8_local_bridge/test_websocket.py','experiments/a8_local_bridge/test_client_acceptance.py'],plugins=[Diagnostics()]))
