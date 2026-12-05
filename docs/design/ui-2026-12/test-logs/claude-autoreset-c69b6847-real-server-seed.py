"""一次性库：注册测试用户（真实 Server 接口），凭据写在仓库外。"""
import json,os
from pathlib import Path
from fastapi.testclient import TestClient
from agent_server.app import create_app
from agent_server.infra.db.migrations import upgrade_database
upgrade_database(db_url=os.environ['AGENT_SERVER_DB_URL'])
app=create_app()
with TestClient(app) as client:
    r=client.post('/api/v2/auth/register',json={'email':'auto-reset@example.invalid','displayName':'自动重置卡测试','password':'local-browser-test-only','setupToken':app.state.setup_token.peek()})
    assert r.status_code==200,r.text
    a=r.json(); Path('/var/tmp/ar1-credentials.json').write_text(json.dumps({'accessToken':a['accessToken'],'userId':a['userId'],'role':a['role'],'email':'auto-reset@example.invalid','password':'local-browser-test-only'}))
    print('registered')
