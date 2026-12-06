def main():
 import browser_env
 import os
 os.environ['AGENT_SERVER_DB_NULL_POOL']='1'
 os.environ['AGENT_SERVER_EVENT_WORKERS']='0'
 import asyncio,json,os,time
 from pathlib import Path
 from datetime import datetime,UTC
 from fastapi.testclient import TestClient
 from agent_server.app import create_app
 from agent_server.infra.db.migrations import upgrade_database
 from agent_server.core.models import TimelineItemIn
 from agent_server.core.account_usage import UsageWindow

 upgrade_database(db_url=os.environ['AGENT_SERVER_DB_URL'])
 project_root=Path('/var/tmp/aa-pre-release-final-browser-project');project_root.mkdir(exist_ok=True)
 (project_root/'example.ts').write_text('export const message = "'+'preview-width-check-'*20+'"\n')
 app=create_app()
 with TestClient(app) as client:
  r=client.post('/api/v2/auth/login',json={'email':'release-defects@example.invalid','password':'disposable-test-password'});assert r.status_code==200,r.text
  auth=r.json();headers={'Authorization':'Bearer '+auth['accessToken']}
  r=client.post('/api/v2/connectors',headers=headers,json={'name':'本地文件预览测试设备'});assert r.status_code==200,r.text
  connector=r.json()['connector']['id'];store=app.state.store
  async def seed():
   project=await store.create_project(user_id=auth['userId'],connector_id=connector,name='发版前真实 PG 验证',workspace_path=str(project_root),manually_created=True)
   session=await store.create_session(connector_id=connector,project_id=project.id,user_id=auth['userId'],runtime='codex',external_session_id='native-release-test',title='文件预览真实浏览器验证',cwd=None)
   await store.upsert_timeline_item(session_id=session.id,item=TimelineItemIn(id='release-initial',sessionId=session.id,type='message',role='assistant',status='done',content={'text':'[example.ts]('+str(project_root)+'/example.ts)'},source={'runtime':'codex'},orderSeq=0,contentHash='initial'),append=True)
   now=time.time()
   w5=UsageWindow(kind='five_hour',used_percent=71,remaining_percent=29,resets_at=datetime.fromtimestamp(now+4*3600,UTC),window_duration_mins=300)
   w7=UsageWindow(kind='seven_day',used_percent=28,remaining_percent=72,resets_at=datetime.fromtimestamp(now+5*86400,UTC),window_duration_mins=10080)
   async with store._engine.begin() as connection:
    await store._merge_claude_windows(connection,auth['userId'],'b'*64,'event',[w5],now-3600,'a'*32)
    await store._merge_claude_windows(connection,auth['userId'],'b'*64,'probe',[w7],now-5400,None)
   return project.id,session.id
  project,session=asyncio.run(seed())
  credentials={**{k:auth[k] for k in ['accessToken','userId','role']},'connectorId':connector,'projectId':project,'sessionId':session,'root':str(project_root)}
  target=Path('/var/tmp/aa-pre-release-final-browser-credentials.json');target.write_text(json.dumps(credentials));target.chmod(0o600)
  print('Actual _merge_claude_windows writes committed on disposable PG; credentials retained outside Git')

if __name__ == '__main__':
 main()
