"""A-9: real repository/HTTP → PG → board API → browser (no board interception). Queue rows created through the real
PUT /sessions/{id}/auto-resume/queue API where possible. States are seeded facts, not native executions."""
import asyncio,json,os,sys,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from sqlalchemy import text
os.environ['AGENT_SERVER_DB_URL']='postgresql+asyncpg://s1_test@127.0.0.1:56457/aa_s1_live_test'; os.environ['AGENT_SERVER_DB_NULL_POOL']='1'
from agent_server.infra.repositories.facade import Store
from agent_server.core.models import TimelineItemIn
A=json.load(open('/var/tmp/s1-live-cred.json')); BASE=sys.argv[1]; API='http://127.0.0.1:18797/api/v2'; OUT=Path(sys.argv[2]); OUT.mkdir(parents=True,exist_ok=True)
H={'Authorization':'Bearer '+A['accessToken']}
def run(c):
  with ThreadPoolExecutor(1) as p: return p.submit(asyncio.run,c).result()
async def mk(tag,status='idle',review=None,work=True,active=None,queue_state=None):
  s=Store()
  try:
    async with s._engine.begin() as c: pid=(await c.execute(text("select id from projects limit 1"))).scalar()
    x=await s.create_session(connector_id=A['connectorId'],project_id=pid,user_id=A['userId'],runtime='codex',external_session_id='a9-'+tag,title='A9 '+tag,cwd=A['root'])
    await s.set_takeover(x.id,True) if hasattr(s,'set_takeover') else None
    if work: await s.upsert_timeline_item(session_id=x.id,item=TimelineItemIn(id='w-'+tag,sessionId=x.id,type='message',role='assistant',status='done',content={'text':'done work'},source={'runtime':'codex'},orderSeq=0,contentHash='w'+tag),append=True)
    await s.set_session_status(x.id,status)
    async with s._engine.begin() as c:
      if review: await c.execute(text("update sessions set review_state=:r where id=:i"),{'r':review,'i':x.id})
      if active: await c.execute(text("insert into session_active_runs(session_id,runtime,runtime_id,external_session_id,status,params_json,started_at,updated_at) select id,runtime,runtime_id,:e,'running','{}','t','t' from sessions where id=:i"),{'i':x.id,'e':active})
    return x.id,pid
  finally: await s._engine.dispose()
async def set_queue_state(sid,state):
  s=Store()
  try:
    async with s._engine.begin() as c: await c.execute(text("update session_resume_queue set state=:s where session_id=:i"),{'s':state,'i':sid})
  finally: await s._engine.dispose()
async def group(gid,pid,cands):
  s=Store()
  try: await s.put_task_group(gid,user_id=A['userId'],request={'projectId':pid,'content':gid,'candidates':[{'runtime':'codex','runtimeId':'codex'}]*len(cands)},state={'phase':'ready','selected':None,'candidates':cands})
  finally: await s._engine.dispose()
import httpx
api=httpx.Client(base_url=API,headers=H,timeout=30)
def put_queue(sid,tag):
  r=api.put(f'/sessions/{sid}/auto-resume/queue',json={'origin':'claude-a9-'+tag,'revision':int(time.time()*1000),'items':[{'id':'q-'+tag,'content':'queued follow-up'}]}); return r.status_code
plan=[]
sid,pid=run(mk('idle-queued')); plan.append(('session',sid,'idle + client queue item (PUT API), no auto-resume event, no tab','doing',put_queue(sid,'iq')))
sid,_=run(mk('idle-queued-error',status='error')); plan.append(('session',sid,'stopped error + queued item (R2)','review',put_queue(sid,'eq')))
sid,_=run(mk('sending-match',active='a9-sending-match')); q=put_queue(sid,'sm'); run(set_queue_state(sid,'sending')); plan.append(('session',sid,'queue sending + matching running activeRun','doing',q))
sid,_=run(mk('sending-mismatch',active='other-native-id')); q=put_queue(sid,'sx'); run(set_queue_state(sid,'sending')); plan.append(('session',sid,'queue sending + activeRun for different native id','review',q))
sid,_=run(mk('own-review-queued',review='pending_review')); plan.append(('session',sid,'own pending_review + queued item','review',put_queue(sid,'rq')))
c1,_=run(mk('g1-review',review='pending_review')); c2,_=run(mk('g1-queued')); qq=put_queue(c2,'g1')
run(group('a9-g1',pid,[{'slot':0,'sessionId':c1,'phase':'sent','status':'idle'},{'slot':1,'sessionId':c2,'phase':'sent','status':'idle'}])); plan.append(('group','a9-g1','candidate A own review, candidate B queued','doing',qq))
d1,_=run(mk('g2-review-queued',review='pending_review')); qq=put_queue(d1,'g2')
run(group('a9-g2',pid,[{'slot':0,'sessionId':d1,'phase':'sent','status':'idle'}])); plan.append(('group','a9-g2','single candidate in own review + queued','review',qq))
e1,_=run(mk('g3-error',status='error')); qq=put_queue(e1,'g3')
run(group('a9-g3',pid,[{'slot':0,'sessionId':e1,'phase':'sent','status':'error'}])); plan.append(('group','a9-g3','candidate stopped error + queued (R2)','review',qq))
time.sleep(8)
r=api.get('/task-groups/board'); assert r.status_code==200
cards={c['id']:c for col in r.json()['columns'] for c in col['cards']}
idle_after=api.get(f'/sessions/{plan[0][1]}').json() if api.get(f'/sessions/{plan[0][1]}').status_code==200 else {}
log=[];bad=0
with sync_playwright() as p:
  b=p.chromium.launch(); ctx=b.new_context(locale='zh-CN',timezone_id='Asia/Shanghai',viewport={'width':1440,'height':900})
  ctx.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps({k:A[k] for k in ('accessToken','userId','role')}))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
  pg=ctx.new_page(); errs=[]; pg.on('pageerror',lambda e: errs.append(str(e)))
  pg.goto(BASE+'/#/board'); pg.reload(); pg.wait_for_timeout(3000)
  for kind,cid,desc,exp,qstatus in plan:
    got=cards.get(cid,{}).get('automaticColumn')
    try: expect(pg.locator(f'[data-column={got}] [data-card-id="{cid}"]')).to_be_visible(timeout=15000); ui=True
    except Exception: ui=False
    line={'kind':kind,'case':desc,'queuePUT':qstatus,'codexTableExpected':exp,'api':got,'apiMatchesTable':got==exp,'uiMatchesApi':ui}
    bad+=not(got==exp and ui); print(json.dumps(line,ensure_ascii=False),flush=True); log.append(line)
  for w,h in [(1440,900),(1440,768),(1280,720),(1440,600),(390,844)]:
    pg.set_viewport_size({'width':w,'height':h}); pg.wait_for_timeout(500); ov=pg.evaluate('document.body.scrollWidth<=innerWidth'); bad+=not ov
    pg.screenshot(path=str(OUT/f'claude-unified-75e88fe0-a9-board-{w}x{h}.png')); print(json.dumps({'viewport':[w,h],'noOverflow':ov}),flush=True)
  print('PAGE_ERRORS',errs); bad+=len(errs); b.close()
print(json.dumps({'stuckCheck':'idle+queued after 8s','sessionStatus':idle_after.get('session',idle_after).get('status') if isinstance(idle_after,dict) else None,'boardColumn':cards.get(plan[0][1],{}).get('automaticColumn')}))
print('BAD',bad); sys.exit(1 if bad else 0)
