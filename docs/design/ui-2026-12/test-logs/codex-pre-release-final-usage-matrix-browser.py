"""Every matrix stage uses actual usage writers, PG, HTTP and the production browser."""
import asyncio,json,os,time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,UTC
from pathlib import Path
from uuid import uuid4
from sqlalchemy import delete
from agent_server.infra.repositories.facade import Store
from agent_server.infra.db import schema as db
from agent_server.core.account_usage import ClaudeUsageEvent,ClaudeProbeResult,UsageWindow
from playwright.sync_api import sync_playwright,expect
os.environ['AGENT_SERVER_DB_URL']='postgresql+asyncpg://final_test@127.0.0.1:56445/aa_final_browser_test'
os.environ['AGENT_SERVER_DB_NULL_POOL']='1'
os.environ['AGENT_SERVER_FILES_LOCAL_ROOT']='/var/tmp/aa-pre-release-final-browser-files'
TZ=os.environ.get('AA_USAGE_BROWSER_TZ','Asia/Shanghai');TAG=TZ.replace('/','_')
A=json.loads(Path('/var/tmp/aa-pre-release-final-browser-credentials.json').read_text());OUT=Path(__file__).parent
async def ensure_runtime():
 from sqlalchemy.dialects.postgresql import insert
 s=Store();stamp=datetime.now(UTC).isoformat()
 try:
  async with s._engine.begin() as c:
   await c.execute(insert(db.connector_runtime_types).values(connector_id=A['connectorId'],runtime_type='claude',implementation_type='claude',display_name='Claude',discovery_json='{}',defaults_json='{}',capabilities_json='{}',metadata_json='{}',instance_policy='single',last_discovered_at=stamp,created_at=stamp,updated_at=stamp).on_conflict_do_nothing())
   await c.execute(insert(db.device_runtimes).values(connector_id=A['connectorId'],runtime_id='claude',runtime_type='claude',name='Claude',name_key='claude',config_json='{}',created_at=stamp,updated_at=stamp).on_conflict_do_nothing())
 finally: await s._engine.dispose()
asyncio.run(ensure_runtime())
async def seed(stage):
 s=Store();now=time.time();key='b'*64
 try:
  async with s._engine.begin() as conn:
   await conn.execute(delete(db.account_usage_snapshots).where(db.account_usage_snapshots.c.user_id==A['userId']))
   await conn.execute(delete(db.claude_usage_probe))
  five=UsageWindow(kind='five_hour',used_percent=71,remaining_percent=29,resets_at=datetime.fromtimestamp(now+14400,UTC),window_duration_mins=300)
  seven=UsageWindow(kind='seven_day',used_percent=28,remaining_percent=72,resets_at=datetime.fromtimestamp(now+86400*5,UTC),window_duration_mins=10080)
  if stage=='empty':return
  async def event(windows,at,event_id=None):
   await s.record_claude_usage_event(A['connectorId'],ClaudeUsageEvent(runtime_id='claude',account_key=key,event_id=event_id or uuid4().hex,windows=windows),received_at=at)
  async def probe(windows,at):
   token,state=await s.claim_claude_probe(at);assert token,state
   await s.finish_claude_probe(token,user_id=A['userId'],connector_id=A['connectorId'],runtime_id='claude',result=ClaudeProbeResult(runtime='claude_code',account_key=key,windows=windows),error_code=None,now=at)
  if stage=='same-time':await event([five,seven],now-300)
  elif stage=='probe-only':await probe([five,seven],now-600)
  elif stage=='one-window':await event([five],now-300)
  elif stage=='cache-retransmission':
   event_id=uuid4().hex
   await event([five],now-3600,event_id)
   await event([five],now,event_id)
  elif stage=='cross-date':
   boundary=int(now//86400)*86400
   await event([five],boundary-60);await probe([seven],boundary+60)
  elif stage=='refresh-new-event':await event([five,seven],now-10)
  else:await event([five],now-300);await probe([seven],now-1800)
 finally:await s._engine.dispose()

def run_seed(stage):
 with ThreadPoolExecutor(max_workers=1) as pool:pool.submit(asyncio.run,seed(stage)).result()
with sync_playwright() as p:
 b=p.chromium.launch(args=['--no-sandbox']);c=b.new_context(viewport={'width':1440,'height':900},timezone_id=TZ,locale='zh-CN')
 c.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps(A))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
 page=c.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 results=[]
 for stage in ['same-time','different-time-source','one-window','empty','probe-only','cache-retransmission','cross-date','refresh-new-event']:
  run_seed(stage);page.goto('http://127.0.0.1:18773/#/usage');page.reload()
  expect(page.get_by_role('heading',name='剩余额度',exact=True)).to_be_visible()
  response=c.request.get('http://127.0.0.1:18772/api/v2/account-usage',headers={'Authorization':'Bearer '+A['accessToken']});assert response.ok
  payload=response.json();windows=next((s['windows'] for s in payload['snapshots'] if s['accountKey']=='b'*64),[])
  expect(page.locator('[data-slot=usage-window]')).to_have_count(len(windows))
  for window in windows:
   row=page.locator(f'[data-window-kind="{window["kind"]}"]')
   stamp=page.evaluate("v=>new Date(v).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false})",window['receivedAt'])
   label='探针' if window['source']=='probe' else '缓存'
   expect(row.locator('[data-slot=usage-window-updated]')).to_have_text(stamp+' 更新 · '+label)
   assert label not in row.locator('[data-slot=usage-window-reset]').inner_text()
  if stage=='cache-retransmission':assert windows[0]['ageSeconds']>=3500,'retransmission changed original event collection time'
  if stage=='refresh-new-event':
   page.get_by_role('button',name='刷新额度',exact=True).click()
   expect(page.locator('[data-slot=usage-window]')).to_have_count(2)
  target=OUT/f'codex-pre-release-final-usage-matrix-{TAG}-{stage}.png';assert not target.exists();page.screenshot(path=str(target))
  results.append({'stage':stage,'http':response.status,'api':payload,'browserWindows':len(windows)})
  print(stage,'real PG/HTTP/browser verified',len(windows),flush=True)
 assert not errors,errors
 with (OUT/f'codex-pre-release-final-usage-matrix-{TAG}-api.json').open('x') as output:json.dump(results,output,ensure_ascii=False,indent=2);output.write('\n')
 b.close()
