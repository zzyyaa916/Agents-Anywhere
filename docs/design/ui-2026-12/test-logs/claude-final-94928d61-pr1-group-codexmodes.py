"""Real repository -> PG -> HTTP -> browser projection, no board API interception.
Execution statuses are seeded fixture facts; this does not claim native model execution.
"""
import asyncio,json,os,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from agent_server.infra.repositories.facade import Store

os.environ['AGENT_SERVER_DB_URL']='postgresql+asyncpg://q1_test@127.0.0.1:56454/aa_q1_browser_test'
os.environ['AGENT_SERVER_DB_NULL_POOL']='1'
A=json.loads(Path('/var/tmp/q1-browser-credentials.json').read_text())
BASE='http://127.0.0.1:8773';OUT=Path('/var/lib/ai-agents/claude/work/q1-out/browser')
GID='claude-pr1-codex-modes'
async def seed():
 s=Store()
 try:
  candidates=[]
  for slot in range(2):
   session=await s.create_session(connector_id=A['connectorId'],project_id=A['projectId'],user_id=A['userId'],runtime='codex',external_session_id=f'claude-codex-modes-{slot}',title=f'PR-1 candidate {slot}',cwd=None)
   candidates.append({'slot':slot,'sessionId':session.id,'phase':'sent','status':'idle'})
  await s.put_task_group(GID,user_id=A['userId'],request={'projectId':A['projectId'],'content':'PR-1 错误与恢复聚合验证','candidates':[{'runtime':'codex','runtimeId':'codex'}]*2},state={'phase':'ready','selected':None,'candidates':candidates})
  return candidates
 finally: await s._engine.dispose()
C=asyncio.run(seed())
async def advance(mode):
 s=Store()
 try:
  for candidate in C:
   await s.cancel_auto_resume(candidate['sessionId'],stopped=True)
   await s.set_session_status(candidate['sessionId'],'error')
  if mode=='mixed-running': await s.set_session_status(C[1]['sessionId'],'running')
  if mode=='mixed-recovery':
   session=await s.get_session(C[1]['sessionId'])
   identifier=await s.register_auto_interruption(session,'quota',{},None,{'interruptedAt':time.time()},{'status':'running','startedAt':str(time.time())})
   assert identifier
   await s.release_auto_resume(identifier,3600,time.time())
  if mode=='recovery-failed':
   session=await s.get_session(C[1]['sessionId'])
   identifier=await s.register_auto_interruption(session,'quota',{},None,{'interruptedAt':time.time()},{'status':'running','startedAt':str(time.time())})
   assert identifier
   await s.finish_auto_resume(identifier,'capped')
 finally: await s._engine.dispose()
with sync_playwright() as p:
 b=p.chromium.launch();ctx=b.new_context(locale='zh-CN',timezone_id='Asia/Shanghai')
 ctx.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps({k:A[k] for k in ('accessToken','userId','role')}))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
 page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 for mode,column in [('all-errors','review'),('mixed-running','doing'),('mixed-recovery','doing'),('recovery-failed','review')]:
  with ThreadPoolExecutor(max_workers=1) as pool: pool.submit(asyncio.run,advance(mode)).result()
  result=ctx.request.get(BASE+'/api/v2/task-groups/board',headers={'Authorization':'Bearer '+A['accessToken']})
  assert result.status==200
  card=next(card for col in result.json()['columns'] for card in col['cards'] if card['id']==GID)
  assert card['automaticColumn']==column,(mode,card)
  for width,height in [(1440,900),(1440,768),(1280,720),(1440,600),(390,844)]:
   page.set_viewport_size({'width':width,'height':height});page.goto(BASE+'/#/board');page.reload()
   expect(page.locator(f'[data-column={column}] [data-card-id="{GID}"]')).to_be_visible(timeout=30000)
   assert not page.locator('[data-slot=board-card][draggable]').count()
   assert page.evaluate('document.body.scrollWidth<=innerWidth')
   page.screenshot(path=str(OUT/f'claude-q1-group-codexmodes-{mode}-{width}x{height}.png'))
   print(json.dumps({'mode':mode,'column':column,'viewport':[width,height],'realPGHTTPBrowser':True}),flush=True)
 assert not errors,errors
 print('PAGE_ERRORS',errors)
 b.close()
