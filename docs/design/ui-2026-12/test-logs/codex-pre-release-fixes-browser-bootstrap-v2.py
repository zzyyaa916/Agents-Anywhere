"""Independent-review bootstrap. Only a local disposable *test* PostgreSQL database.

Set AGENT_SERVER_DB_URL, AGENT_SERVER_DB_NULL_POOL=1 and PYTHONPATH=server:connector.
Credentials are generated at runtime, mode 0600, outside Git; never printed.
"""
import asyncio,json,os,secrets,time
from pathlib import Path
from uuid import uuid4
from sqlalchemy.engine import make_url
url=make_url(os.environ['AGENT_SERVER_DB_URL'])
assert url.host in {'127.0.0.1','localhost'} and 'test' in url.database.lower()
for key in ['AGENT_SERVER_EVENT_WORKERS','AGENT_SERVER_ACCOUNT_USAGE_POLLING','AGENT_SERVER_REVIEW_POLLING','AGENT_SERVER_AUTO_RESUME_POLLING']:
 os.environ[key]='0'
from fastapi.testclient import TestClient
from agent_server.app import create_app
from agent_server.infra.db.migrations import upgrade_database
from agent_server.core.models import TimelineItemIn

credentials=Path(os.environ.get('AA_RELEASE_BROWSER_AUTH_FILE','/var/tmp/aa-release-browser-credentials.json'))
assert not credentials.exists(),'refusing to overwrite existing private credentials'
project_root=Path('/var/tmp/aa-release-browser-project');project_root.mkdir(exist_ok=True)
(project_root/'example.ts').write_text('export const message = "'+'preview-width-check-'*20+'"\n')
upgrade_database(db_url=os.environ['AGENT_SERVER_DB_URL'])
app=create_app()
app.state.setup_token._log=lambda _banner: None  # Never print runtime-generated setup credentials.
with TestClient(app) as client:
 response=client.post('/api/v2/auth/register',json={'email':f'release-{uuid4().hex}@example.invalid',
  'displayName':'发版前独立复审夹具','password':secrets.token_urlsafe(32),'setupToken':app.state.setup_token.peek()})
 assert response.status_code==200,'bootstrap registration failed; inspect private test server'
 auth=response.json();headers={'Authorization':'Bearer '+auth['accessToken']}
 response=client.post('/api/v2/connectors',headers=headers,json={'name':'一次性浏览器测试设备'})
 assert response.status_code==200
 connector=response.json()['connector']['id'];store=app.state.store
 async def seed():
  project=await store.create_project(user_id=auth['userId'],connector_id=connector,name='发版前真实 PG 验证',workspace_path=str(project_root),manually_created=True)
  row=await store.create_session(connector_id=connector,project_id=project.id,user_id=auth['userId'],runtime='codex',external_session_id='release-browser-native',title='文件预览真实浏览器验证',cwd=str(project_root))
  await store.upsert_timeline_item(session_id=row.id,item=TimelineItemIn(id='preview-link',sessionId=row.id,
   type='message',role='assistant',status='done',content={'text':'[example.ts]('+str(project_root)+'/example.ts)'},
   source={'runtime':'codex'},orderSeq=0,contentHash='file-link'),append=True)
  return project.id,row.id
 project,session=asyncio.run(seed())
 descriptor=os.open(credentials,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(descriptor,'w') as output:json.dump({**{k:auth[k] for k in ['accessToken','userId','role']},'connectorId':connector,'projectId':project,'sessionId':session,'root':str(project_root)},output)
 print('Created isolated real-PG browser fixture; private credentials file:',credentials)
 print('No credentials printed; run usage-seed.py and start Server/Web against this same DB.')
