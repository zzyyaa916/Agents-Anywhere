"""Real HTTP route and real PG user settings; only provider reading is synthetic."""
import asyncio,json,os
from pathlib import Path
from fastapi.testclient import TestClient
from agent_server.app import create_app

os.environ['AGENT_SERVER_DB_URL']='postgresql+asyncpg://final_test@127.0.0.1:56445/aa_final_browser_test'
os.environ['AGENT_SERVER_DB_NULL_POOL']='1'
os.environ['AGENT_SERVER_EVENT_WORKERS']='0'
os.environ['AGENT_SERVER_ACCOUNT_USAGE_POLLING']='0'
auth=json.loads(Path('/var/tmp/aa-pre-release-final-browser-credentials.json').read_text())
app=create_app()
async def synthetic_provider(user):
 assert user==auth['userId']
 return [{'accountKey':'c'*64,'status':'available','available':1,'credits':[],
          'freshness':{'receivedAt':1796485999,'sampleAgeSeconds':1},
          'runningExecutions':[{'sessionId':auth['sessionId'],'turnId':'isolated'}],
          'windows':[{'kind':'weekly','remainingPercent':1,'resetsAt':1797000000000,'resetTimeSource':'provider'}]}]
app.state.codex_credits.readings=synthetic_provider
with TestClient(app) as client:
 response=client.get('/api/v2/quota/codex/reset-credits',headers={'Authorization':'Bearer '+auth['accessToken']})
 assert response.status_code==200,response.text
 for internal in ['freshness','runningExecutions','resetTimeSource']:
  assert internal not in response.text,internal
 print(json.dumps({'httpStatus':200,'internalFieldsAbsent':True,'realPG':'aa_final_browser_test','providerReading':'synthetic; no debit'},indent=2))
