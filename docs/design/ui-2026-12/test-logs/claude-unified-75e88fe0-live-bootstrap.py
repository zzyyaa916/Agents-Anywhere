"""Claude A-6 live fixture: disposable test PG; registers user + connector (token kept in 0600 file, never printed);
project with Chinese dir/file names, literal %20 name; timeline links for each case."""
import asyncio,json,os,secrets
from pathlib import Path
from uuid import uuid4
from sqlalchemy.engine import make_url
url=make_url(os.environ['AGENT_SERVER_DB_URL']); assert url.host=='127.0.0.1' and 'test' in url.database
for k in ['AGENT_SERVER_EVENT_WORKERS','AGENT_SERVER_ACCOUNT_USAGE_POLLING','AGENT_SERVER_REVIEW_POLLING','AGENT_SERVER_AUTO_RESUME_POLLING']: os.environ[k]='0'
from urllib.parse import quote
from fastapi.testclient import TestClient
from agent_server.app import create_app
from agent_server.infra.db.migrations import upgrade_database
from agent_server.core.models import TimelineItemIn
cred=Path(os.environ['R1_LIVE_CRED']); assert not cred.exists()
root=Path(os.environ['R1_LIVE_ROOT']); (root/'中文目录').mkdir(parents=True)
(root/'中文目录'/'设计 说明.md').write_text('# 真实连接器中文预览\nlive-chinese-preview-ok\n')
(root/'中文目录'/'说明.md').write_text('inline-chinese-ok\n')
(root/'a%20b.md').write_text('literal-percent20-ok\n')
(root/'example.ts').write_text('export const x = "real-connector-preview-ok"\n')
(root/'what?.md').write_text('question-mark-name-ok\n'); (root/'issue#1.md').write_text('hash-name-ok\n'); (root/'a.md').write_text('query-fragment-target-ok\n')
(root/'gone').mkdir(); 
upgrade_database(db_url=os.environ['AGENT_SERVER_DB_URL'])
app=create_app(); app.state.setup_token._log=lambda _b: None
links={'chineseEncoded':'['+'设计 说明.md'+']('+quote(str(root/'中文目录'/'设计 说明.md'))+')',
       'literalPercent20':'[a%20b.md]('+quote(str(root/'a%20b.md'))+')',
       'example':'[example.ts]('+str(root/'example.ts')+')',
       'questionName':'[what?.md]('+quote(str(root/'what?.md'))+')','hashName':'[issue#1.md]('+quote(str(root/'issue#1.md'))+')',
       'queryFragment':'[a.md?raw#L2]('+quote(str(root/'a.md'))+'?raw=1#L2)',
       'javascript':'[js-link](javascript:alert(1))','fileUri':'[file-link](file://'+quote(str(root/'a.md'))+')',
       'inlineCode':'`'+str(root/'中文目录'/'说明.md')+'`'}
with TestClient(app) as c:
  r=c.post('/api/v2/auth/register',json={'email':f'r1-live-{uuid4().hex}@example.invalid','displayName':'A-6 真实连接器夹具','password':secrets.token_urlsafe(32),'setupToken':app.state.setup_token.peek()}); assert r.status_code==200
  auth=r.json(); h={'Authorization':'Bearer '+auth['accessToken']}
  r=c.post('/api/v2/connectors',headers=h,json={'name':'A-6 隔离连接器'}); assert r.status_code==200; con=r.json()
  store=app.state.store
  async def seed():
    p=await store.create_project(user_id=auth['userId'],connector_id=con['connector']['id'],name='A-6 中文路径',workspace_path=str(root),manually_created=True)
    s=await store.create_session(connector_id=con['connector']['id'],project_id=p.id,user_id=auth['userId'],runtime='codex',external_session_id='r1-live',title='中文路径真实预览',cwd=str(root))
    for i,(k,t) in enumerate(links.items()):
      await store.upsert_timeline_item(session_id=s.id,item=TimelineItemIn(id='l-'+k,sessionId=s.id,type='message',role='assistant',status='done',content={'text':t},source={'runtime':'codex'},orderSeq=i,contentHash='h'+k),append=True)
    return s.id
  sid=asyncio.run(seed())
fd=os.open(cred,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,'w') as o: json.dump({**{k:auth[k] for k in ['accessToken','userId','role']},'connectorId':con['connector']['id'],'connectorToken':con['connectorToken'],'sessionId':sid,'root':str(root),'links':links},o,ensure_ascii=False)
print('fixture created; links:',json.dumps(links,ensure_ascii=False))
