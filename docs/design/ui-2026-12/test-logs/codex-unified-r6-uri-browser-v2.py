"""Real stored Markdown -> Web -> Server -> online Connector. No file RPC substitute.
Only the separate empty-credit inventory fixture remains; no provider debit occurs.
"""
import asyncio,json,os
from pathlib import Path
from urllib.parse import quote,urlsplit
from playwright.sync_api import sync_playwright,expect
from agent_server.core.models import TimelineItemIn
from agent_server.infra.repositories.facade import Store

OUT=Path(__file__).parent
PRIVATE=Path(__file__).resolve().parents[5]/'.ui-unified-r6-tools'
a=json.loads((PRIVATE/'credentials.json').read_text());root=Path(a['root'])
assert root.resolve().is_relative_to(PRIVATE.resolve())
os.environ['AGENT_SERVER_DB_URL']=os.environ['AGENT_SERVER_TEST_DB_URL'];os.environ['AGENT_SERVER_DB_NULL_POOL']='1'
files=[('r6-literal%20.ts','literal_percent_marker'),('r6-question?hash#.ts','question_hash_marker')]
for name,marker in files:
 path=root/name
 if path.exists():assert path.read_text()==f'export const marker="{marker}"\n'
 else:path.write_text(f'export const marker="{marker}"\n')
text='\n\n'.join([
 f'[r6-query]({quote(str(root/"example.ts"),safe="/")}?raw=1#L7)',
 f'[r6-encoded-name]({quote(str(root/files[1][0]),safe="/")}#L1)',
 '`'+str(root/files[0][0])+'`',
 '[./r6-danger.ts](javascript:window.__r6Executed=1)',
 '[./r6-file-uri.ts](file:///not-authorized/fixture.ts)',
])
async def seed():
 s=Store()
 try:
  session=await s.get_session(a['sessionId'],user_id=a['userId']);assert session.connectorId==a['connectorId']
  await s.upsert_timeline_item(session_id=session.id,item=TimelineItemIn(id='r6-uri-links',sessionId=session.id,type='message',role='assistant',status='done',content={'text':text},source={'runtime':'codex'},orderSeq=0,contentHash='r6-uri-links'),append=True)
 finally:await s._engine.dispose()
asyncio.run(seed())
with sync_playwright()as p:
 b=p.chromium.launch();c=b.new_context(viewport={'width':1440,'height':900},locale='zh-CN',timezone_id='Asia/Shanghai')
 c.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps({k:a[k]for k in('accessToken','userId','role')}))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
 page=c.new_page();errors=[];reads=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.on('popup',lambda popup:popup.close())
 def request(r):
  if r.method=='POST' and urlsplit(r.url).path.endswith('/fs/readText'):reads.append(r.post_data_json['path'])
 page.on('request',request)
 page.goto('http://127.0.0.1:18777/#/session/'+a['sessionId'])
 for label,path,marker in [('r6-query',root/'example.ts','real-connector-preview-'),('r6-encoded-name',root/files[1][0],files[1][1]),(str(root/files[0][0]),root/files[0][0],files[0][1])]:
  button=page.get_by_role('button',name=label,exact=True);expect(button).to_be_visible(timeout=30000);button.click()
  expect(page.locator('.monaco-editor:visible .view-lines')).to_contain_text(marker,timeout=20000)
  assert str(path) in reads,(label,reads)
  print(json.dumps({'scenario':label,'actualReadPath':str(path),'contentVerified':True,'realConnectorRPC':True,'lineNavigationSupported':False},ensure_ascii=False),flush=True)
 for label in ['./r6-danger.ts','./r6-file-uri.ts']:
  assert page.get_by_role('button',name=label,exact=True).count()==0
  link=page.get_by_role('link',name=label,exact=True);expect(link).to_be_visible()
  href=link.get_attribute('href') or '';assert not href.lower().startswith(('javascript:','file:'))
  before=len(reads);link.click();page.wait_for_timeout(300)
  assert len(reads)==before and page.evaluate('window.__r6Executed') is None
  print(json.dumps({'scenario':label,'filePreviewEntry':False,'additionalFileRPCs':0,'scriptExecuted':False}),flush=True)
 assert not errors,errors
 page.screenshot(path=str(OUT/'codex-unified-r6-uri-v2-production-1440x900.png'))
 print(json.dumps({'pageErrors':errors}),flush=True);b.close()
