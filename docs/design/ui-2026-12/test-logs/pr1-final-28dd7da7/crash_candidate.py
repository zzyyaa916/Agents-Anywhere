"""Owned process crash/restart and real cross-process receipt claims; no model send."""
import asyncio,datetime,json,os,pathlib,signal,subprocess,time,uuid
import asyncpg,httpx
root=pathlib.Path(__file__).resolve().parent.parent;base=root/'.ui-pr1-final-28dd-tools';repo=root/'ui-pr1-final-28dd7da7';out=root/'ui-pr1-final-codex-takeover/docs/design/ui-2026-12/test-logs/pr1-final-28dd7da7';private=base/'private';statefile=root/'.ui-pr1-takeover-tools/windows-link-private/state.json';state=json.loads(statefile.read_text());env=json.loads((private/'candidate-process-env.private.json').read_text());python=root/'.ui-pr0-tools/venv/bin/python';sid='sess_5O07Lhbvu1lvCA';mid='audit-crash-'+uuid.uuid4().hex
async def q(sql,*args):
 c=await asyncpg.connect(user='codex_takeover_test',host='/var/lib/ai-agents/codex/pr1-winlink-sockets',port=56621,database='aa_pr1_windows_link_test',command_timeout=10)
 try:return [dict(r) for r in await c.fetch(sql,*args)]
 finally:await c.close()
assert asyncio.run(q('select count(*) n from session_active_runs'))[0]['n']==0,'Active work exists; do not interrupt it'
code="""import asyncio,json,os
from types import SimpleNamespace
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from agent_server.services.session_run import SessionRunService
async def m():
 e=create_async_engine(os.environ['AGENT_SERVER_DB_URL'],poolclass=NullPool)
 r=await SessionRunService(SimpleNamespace(_engine=e),None,None)._claim_client_message(os.environ['AUDIT_SESSION'],os.environ['AUDIT_MESSAGE'],'audit-digest')
 print(json.dumps(r),flush=True);await e.dispose()
asyncio.run(m())
if os.environ.get('AUDIT_CRASH')=='1':os._exit(73)
"""
ce=dict(env,AUDIT_SESSION=sid,AUDIT_MESSAGE=mid,AUDIT_CRASH='1');c=subprocess.run([str(python),'-c',code],env=ce,capture_output=True,text=True);assert c.returncode==73,c.stderr
claim=json.loads(c.stdout);assert claim['status']=='claimed'
asyncio.run(q("update client_message_receipts set updated_at='2000-01-01T00:00:00Z' where session_id=$1 and client_message_id=$2",sid,mid))
pid=state['serverPid'];assert pathlib.Path('/proc',str(pid)).stat().st_uid==os.getuid();assert pathlib.Path('/proc',str(pid),'cwd').resolve()==repo/'server'
(private/'pre-crash-candidate-server.private.log').write_bytes(pathlib.Path(state['candidateLog']).read_bytes())
os.kill(pid,signal.SIGKILL)
for _ in range(80):
 if not pathlib.Path('/proc',str(pid)).exists():break
 time.sleep(.1)
logpath=private/'candidate-after-crash.private.log';log=logpath.open('xb');p=subprocess.Popen([str(python),'-m','uvicorn','agent_server.app:create_app','--factory','--host','127.0.0.1','--port','56641','--no-access-log'],env=env,cwd=repo/'server',stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
state.update(serverPid=p.pid,candidateLog=str(logpath));statefile.write_text(json.dumps(state,indent=2)+'\n')
with httpx.Client(timeout=5) as h:
 for _ in range(120):
  assert p.poll() is None,'Candidate restart failed; private log retained'
  try:
   if h.get('http://127.0.0.1:56641/api/v2/auth/config').status_code==200:break
  except httpx.HTTPError:pass
  time.sleep(.2)
 else:raise RuntimeError('Candidate restart timeout')
ce.pop('AUDIT_CRASH');r=subprocess.run([str(python),'-c',code],env=ce,capture_output=True,text=True);assert r.returncode==0,r.stderr;after=json.loads(r.stdout)
# Actual independent Python service processes sharing PostgreSQL, no native runtime.
concurrent='audit-process-'+uuid.uuid4().hex;pe=dict(env,AUDIT_SESSION=sid,AUDIT_MESSAGE=concurrent)
children=[subprocess.Popen([str(python),'-c',code],env=pe,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for _ in range(4)]
results=[]
for child in children:
 so,se=child.communicate(timeout=15);assert child.returncode==0,se;results.append(json.loads(so))
rows=asyncio.run(q('select client_message_id,state,attempt_id,updated_at from client_message_receipts where session_id=$1 and client_message_id=$2',sid,mid))
report={'head':'28dd7da70c33f8534cadc614148367d59fda4f38','timeUTC':datetime.datetime.now(datetime.UTC).isoformat(),'oldServerPid':pid,'newServerPid':p.pid,'claimOwnerProcessReallyExited':73,'realServerSIGKILLAndRestart':True,'claimMadeBySeparateServiceProcessNotHTTP':True,'historicalAgeInjected':True,'initialClaim':claim,'afterRestartClaim':after,'persistedReceipt':rows,'fourServiceProcesses':results,'concurrentOneWinner':sum(x['status']=='claimed' for x in results)==1,'crashClaimRecoveryPassed':after['status']=='unknown','modelMessagesSent':0,'scope':'Real PostgreSQL and real process crash; NOT model execution or dropped-ACK acceptance'}
(out/'real-process-crash.json').write_text(json.dumps(report,default=str,indent=2)+'\n');print(json.dumps(report,default=str),flush=True)
raise SystemExit(0 if report['crashClaimRecoveryPassed'] and report['concurrentOneWinner'] else 1)
