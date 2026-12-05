import asyncio,json,os
from pathlib import Path
from fastapi.testclient import TestClient
from agent_server.app import create_app
from agent_server.infra.db.migrations import upgrade_database

upgrade_database(db_url=os.environ['AGENT_SERVER_DB_URL'])
app=create_app()
with TestClient(app) as client:
 response=client.post('/api/v2/auth/register',json={'email':'board-browser@example.invalid','displayName':'自动看板测试','password':'local-browser-test-only','setupToken':app.state.setup_token.peek()})
 assert response.status_code==200,response.text
 auth=response.json();headers={'Authorization':'Bearer '+auth['accessToken']}
 r=client.post('/api/v2/connectors',headers=headers,json={'name':'本地一次性看板设备'});assert r.status_code==200,r.text
 device=r.json()['connector']['id'];store=app.state.store
 async def seed():
  project=await store.create_project(user_id=auth['userId'],connector_id=device,name='自动状态真实 PG 测试',workspace_path='/var/tmp/aa-block34-browser-project',manually_created=True)
  session=await store.create_session(connector_id=device,project_id=project.id,user_id=auth['userId'],runtime='codex',external_session_id='browser-native-test',title='真实 PG 自动换列会话',cwd=None)
  group=await store.put_task_group('tg_browser_auto',user_id=auth['userId'],request={'projectId':project.id,'content':'真实 PG 自动换列任务组','candidates':[{'runtime':'codex','runtimeId':'codex'}]},state={'phase':'ready','candidates':[{'phase':'pending','sessionId':None}],'selected':None,'paths':[]})
  return session.id,group['id']
 sid,gid=asyncio.run(seed())
 Path('/var/tmp/aa-block34-browser-credentials.json').write_text(json.dumps({'accessToken':auth['accessToken'],'userId':auth['userId'],'role':auth['role'],'sessionId':sid,'groupId':gid}))
 print('Created disposable real-PG browser fixtures; credentials kept outside repository')
