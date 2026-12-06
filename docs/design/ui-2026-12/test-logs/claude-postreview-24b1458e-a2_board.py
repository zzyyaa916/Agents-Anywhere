"""Claude A-2: real repository → PG → HTTP → browser (no board API interception). Group/candidate states are seeded facts."""
import asyncio,json,os,sys,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from sqlalchemy import text
os.environ['AGENT_SERVER_DB_URL']='postgresql+asyncpg://r1_test@127.0.0.1:56455/aa_r1_live_test'; os.environ['AGENT_SERVER_DB_NULL_POOL']='1'
from agent_server.infra.repositories.facade import Store
A=json.load(open(os.environ['R1_LIVE_CRED'])); BASE=sys.argv[1]; OUT=Path(sys.argv[2]); OUT.mkdir(parents=True,exist_ok=True)
def run(c):
  with ThreadPoolExecutor(1) as p: return p.submit(asyncio.run,c).result()
# (mode, group reviewState, [(candidate phase, session status, session review_state)], expected column)
PLAN=[('current-review+dispatching','reviewing',[('dispatching','idle',None)],'doing'),
 ('historical-review+dispatching','needs_changes',[('dispatching','idle',None),('sent','idle',None)],'doing'),
 ('dispatching-candidate-own-review(table row10 fallback)',None,[('dispatching','idle','pending_review')],'todo'),
 ('dispatching-error','reviewing',[('dispatching','error',None)],'review'),
 ('dispatching-error-noreview',None,[('dispatching','error',None)],'review'),
 ('unknown-phase',None,[('unknown','idle',None)],'review'),
 ('unknown+running',None,[('unknown','idle',None),('sent','running',None)],'doing'),
 ('review+running','reviewing',[('sent','running',None)],'doing'),
 ('review+all-sent-idle','reviewing',[('sent','idle',None)],'review'),
 ('no-review+all-sent-idle',None,[('sent','idle',None),('sent','idle',None)],'review')]
async def seed(i,mode,grev,cands):
  s=Store()
  try:
    async with s._engine.begin() as c: pid=(await c.execute(text("select id from projects limit 1"))).scalar()
    gid=f'a2v2-{i}'; out=[]
    for k,(ph,st,rv) in enumerate(cands):
      x=await s.create_session(connector_id=A['connectorId'],project_id=pid,user_id=A['userId'],runtime='codex',external_session_id=f'a2v2-{i}-{k}',title=f'{mode} c{k}',cwd=None)
      await s.set_session_status(x.id,st); out.append({'slot':k,'sessionId':x.id,'phase':ph,'status':st})
      if rv:
        async with s._engine.begin() as c: await c.execute(text("update sessions set review_state=:r where id=:i"),{'r':rv,'i':x.id})
    state={'phase':'ready','selected':None,'candidates':out}
    if grev: state['reviewState']=grev
    await s.put_task_group(gid,user_id=A['userId'],request={'projectId':pid,'content':mode,'candidates':[{'runtime':'codex','runtimeId':'codex'}]*len(out)},state=state)
    return gid
  finally: await s._engine.dispose()
log=[]; bad=0
with sync_playwright() as p:
  b=p.chromium.launch(); ctx=b.new_context(locale='zh-CN',timezone_id='Asia/Shanghai',viewport={'width':1440,'height':900})
  ctx.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps({k:A[k] for k in ('accessToken','userId','role')}))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
  pg=ctx.new_page(); errs=[]; pg.on('pageerror',lambda e: errs.append(str(e)))
  gids=[(run(seed(i,m,g,c)),m,col) for i,(m,g,c,col) in enumerate(PLAN)]
  r=ctx.request.get(BASE+'/api/v2/task-groups/board',headers={'Authorization':'Bearer '+A['accessToken']}); assert r.status==200
  cards={c['id']:c for col in r.json()['columns'] for c in col['cards']}
  pg.goto(BASE+'/#/board'); pg.reload(); pg.wait_for_timeout(3000)
  for gid,m,col in gids:
    api=cards[gid]['automaticColumn']
    try: expect(pg.locator(f'[data-column={col}] [data-card-id="{gid}"]')).to_be_visible(timeout=15000); ui=True
    except Exception: ui=False
    line={'mode':m,'expected':col,'api':api,'apiOk':api==col,'ui':ui}; bad+= not(line['apiOk'] and ui); print(json.dumps(line,ensure_ascii=False),flush=True); log.append(line)
  assert not pg.locator('[data-slot=board-card][draggable]').count()
  for w,h in [(1440,900),(1440,768),(1280,720),(1440,600),(390,844)]:
    pg.set_viewport_size({'width':w,'height':h}); pg.wait_for_timeout(600); ov=pg.evaluate('document.body.scrollWidth<=innerWidth'); bad+=not ov
    pg.screenshot(path=str(OUT/f'claude-postreview-24b1458e-a2-board-{w}x{h}.png')); print(json.dumps({'viewport':[w,h],'noOverflow':ov}),flush=True)
  print('PAGE_ERRORS',errs); bad+=len(errs); b.close()
print('BAD',bad); sys.exit(1 if bad else 0)
