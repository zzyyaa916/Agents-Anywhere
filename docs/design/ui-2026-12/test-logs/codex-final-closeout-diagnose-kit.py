import asyncio,pytest,sys
from pathlib import Path
sys.path[:0]=[str(Path.cwd()),str(Path.cwd()/'connector')]
from experiments.a8_local_bridge import client_acceptance as kit
original=kit.LiveNative.rpc
async def traced(self,method,params):
 print('RPC_START',method,flush=True)
 result=await original(self,method,params)
 print('RPC_END',method,flush=True)
 return result
kit.LiveNative.rpc=traced
original_live=kit.live
async def live(*args):
 async def diagnostic():
  await asyncio.sleep(50)
  for task in asyncio.all_tasks():
   frames=[f'{f.f_code.co_filename}:{f.f_lineno}:{f.f_code.co_name}'for f in task.get_stack()]
   print('TASK_STACK',frames,flush=True)
 async with asyncio.timeout(80):
  watcher=asyncio.create_task(diagnostic())
  try:return await original_live(*args)
  finally:watcher.cancel();await asyncio.gather(watcher,return_exceptions=True)
kit.live=live
raise SystemExit(pytest.main(['-q','-s','experiments/a8_local_bridge/test_client_acceptance.py','-k','live_runner']))
