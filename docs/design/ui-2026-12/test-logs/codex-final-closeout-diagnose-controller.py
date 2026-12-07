import asyncio,sys,pytest
from pathlib import Path
sys.path[:0]=[str(Path.cwd()),str(Path.cwd()/'connector')]
import experiments.a8_local_bridge.test_crash as tests
original=tests.test_sigkill_connector_role_controller_leaves_no_bridge_override
async def wrapped(tmp_path):
 async def diagnostic():
  await asyncio.sleep(25)
  for task in asyncio.all_tasks():
   print('TASK_STACK',[f'{f.f_code.co_filename}:{f.f_lineno}:{f.f_code.co_name}'for f in task.get_stack()],flush=True)
 watcher=asyncio.create_task(diagnostic())
 try:
  async with asyncio.timeout(70):await original(tmp_path)
 finally:
  watcher.cancel();await asyncio.gather(watcher,return_exceptions=True)
tests.test_sigkill_connector_role_controller_leaves_no_bridge_override=pytest.mark.anyio(wrapped)
raise SystemExit(pytest.main(['-q','-s','experiments/a8_local_bridge/test_crash.py','-k','sigkill_connector_role']))
