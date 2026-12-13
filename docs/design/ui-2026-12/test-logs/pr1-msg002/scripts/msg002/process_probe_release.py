"""Real candidate process/PG backup/old-app tests on clone, never switch live56641."""
import asyncio,datetime,hashlib,httpx,json,os,pathlib,signal,subprocess,time,uuid
import asyncpg
base=pathlib.Path(__file__).resolve().parent;root=base.parent;repo=root/'ui-pr1-msg002';oldrepo=root/'ui-pr1-final-28dd7da7';audit=root/'ui-pr1-final-codex-takeover';out=audit/'docs/design/ui-2026-12/test-logs/pr1-msg002';private=base/'private/process-release';private.mkdir(mode=0o700,exist_ok=True);private.chmod(0o700)
python=root/'.ui-pr0-tools/venv/bin/python';pg=pathlib.Path('/tmp/aa280-verify.xuusHF/pkg/usr/lib/postgresql/18/bin');sock='/var/lib/ai-agents/codex/pr1-winlink-sockets';db='aa_pr1_process76_'+uuid.uuid4().hex[:8]+'_test';state=json.loads((root/'.ui-pr1-takeover-tools/windows-link-private/state.json').read_text());env=json.loads(pathlib.Path(state['candidateEnvironment']).read_text());env.update(PYTHONPATH=str(repo/'server')+':'+str(repo/'connector'),PATH='/opt/node24/bin:/usr/local/bin:/usr/bin:/bin',TZ='Asia/Shanghai',TMPDIR=str(private),AGENT_SERVER_REDIS_PREFIX='v76-process-'+uuid.uuid4().hex);env.pop('AGENT_SERVER_TEST_DB_URL',None)
checks=[];commands=[]
def record(name,ok,**detail):checks.append({'check':name,'ok':bool(ok),**detail});print(('PASS ' if ok else 'FAIL ')+name+' '+json.dumps(detail),flush=True)
def run(label,args,e=None,cwd=repo):
 label='release-'+label
 with (out/(label+'.log')).open('xb') as f:p=subprocess.run(list(map(str,args)),env=e or env,cwd=cwd,stdout=f,stderr=subprocess.STDOUT)
 commands.append({'label':label,'command':list(map(str,args)),'exitCode':p.returncode,'rawSHA256':hashlib.sha256((out/(label+'.log')).read_bytes()).hexdigest()});return p.returncode
async def query(sql,*args,database=db):
 c=await asyncpg.connect(user='codex_takeover_test',host=sock,port=56621,database=database,command_timeout=30)
 try:return [dict(r) for r in await c.fetch(sql,*args)]
 finally:await c.close()
def q(sql,*args,**kwargs):return asyncio.run(query(sql,*args,**kwargs))
def finger(database):
 rs={}
 for x in q("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename",database=database):
  t=x['tablename'];rs[t]=q('SELECT count(*) n,md5(coalesce(string_agg(row_to_json(t)::text,\'\' ORDER BY row_to_json(t)::text),\'\')) digest FROM "'+t+'" t',database=database)[0]
 return rs
source='aa_pr1_restore_350ad9e7_test';before=finger(source);dump=private/'live-v75-before-v76.dump'
args=['-h',sock,'-p','56621','-U','codex_takeover_test']
assert run('process-pg-dump75',[pg/'pg_dump',*args,'-Fc','-f',dump,source])==0;dump.chmod(0o600)
q('CREATE DATABASE '+db,database='postgres');assert run('process-pg-restore75',[pg/'pg_restore',*args,'--exit-on-error','--no-owner','--no-privileges','-d',db,dump])==0
record('real backup restore v75 all table fingerprints',before==finger(db),tableCount=len(before),backupSHA256=hashlib.sha256(dump.read_bytes()).hexdigest())
env['AGENT_SERVER_DB_URL']='postgresql+asyncpg://codex_takeover_test@/'+db+'?host=%2Fvar%2Flib%2Fai-agents%2Fcodex%2Fpr1-winlink-sockets&port=56621'
creds=json.loads((root/'.ui-pr1-takeover-tools/windows-dsh-handoff/test-server-account.json').read_text());port=56643
cmd=[str(python),'-m','uvicorn','agent_server.app:create_app','--factory','--host','127.0.0.1','--port',str(port),'--no-access-log']
def start(label,e,repo_):
 f=(private/(label+'.log')).open('xb');return subprocess.Popen(cmd,env=e,cwd=repo_/'server',stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
def ready(p):
 with httpx.Client(timeout=10) as c:
  url='http://127.0.0.1:'+str(port)+'/api/v2'
  for _ in range(100):
   if p.poll() is not None:raise RuntimeError('owned probe Server exited; private log retained')
   try:
    r=c.get(url+'/auth/config')
    if r.status_code==200:break
   except httpx.HTTPError:pass
   time.sleep(.15)
  else:raise RuntimeError('probe readiness timeout')
  rs={'authConfig':r.status_code};r=c.post(url+'/auth/login',json={k:creds[k] for k in ['email','password']});rs['login']=r.status_code;r.raise_for_status();c.headers['Authorization']='Bearer '+r.json()['accessToken']
  for name,path in [('identity','/auth/me'),('sessions','/sessions/list'),('target','/sessions/sess_5O07Lhbvu1lvCA/meta'),('runtimes','/connectors/conn_W1gXLGX1J_7A4A/runtimes')]:rs[name]=c.get(url+path).status_code
  return rs
def stop(p):
 p.terminate()
 try:p.wait(timeout=15)
 except subprocess.TimeoutExpired:p.kill();p.wait()
oldenv=dict(env,PYTHONPATH=str(oldrepo/'server')+':'+str(oldrepo/'connector'))
p=start('old28-restored75',oldenv,oldrepo)
try:
 rs=ready(p);record('actual old28 application on restored75 DB',all(x==200 for x in rs.values()),http=rs)
finally:stop(p)
assert run('process-upgrade76',[python,'-m','agent_server.infra.db.migrations','upgrade'])==0
code='import asyncio;from agent_server.infra.db.engine import build_engine;from agent_server.infra.db.migrations import require_current_database;asyncio.run(require_current_database(build_engine()))'
rc=run('old28-on76-rejected',[python,'-c',code],oldenv,oldrepo);record('old28 on v76 rejected; binary rollback alone unsupported',rc!=0,exitCode=rc)
p=start('candidate76-beforecrash',env,repo);rs=ready(p);record('actual candidate76 clone necessary business endpoints',all(x==200 for x in rs.values()),http=rs)
seed_initial_code = """import asyncio,json,sys
sys.path.insert(0,sys.argv[1])
class CreateSocket:
 def __init__(self,manager,device):self.manager=manager;self.device=device;self.sent=[]
 async def send_json(self,frame):
  self.sent.append(frame);p=frame['params'];self.manager.resolve_response(self.device,dict(id=frame['id'],ok=True,result=dict(sessionId=p['sessionId'],runtime=p['runtime'],runtimeId=p['runtimeId'],externalSessionId='synthetic-thread',created=True,messageAccepted=True)))
 async def close(self,**kwargs):pass
from agent_server.infra.repositories.facade import Store
from agent_server.infra.connector_rpc import ConnectorRpcManager
from agent_server.services.session_run import SessionRunService
from agent_server.core.models import SessionCreateAndStartRequest,MessageCreateRequest
async def main():
 store=Store();manager=ConnectorRpcManager()
 try:
  prior=await store.get_session('sess_5O07Lhbvu1lvCA');owner=(await store.get_connector(prior.connectorId)).userId
  session=await store.create_session(connector_id=prior.connectorId,project_id=prior.projectId,user_id=owner,runtime=prior.runtime,runtime_id=prior.runtimeId,external_session_id=None,title='initial process receipt',cwd=prior.cwd,takeover=True)
  payload=SessionCreateAndStartRequest(connectorId=prior.connectorId,projectId=prior.projectId,runtime=prior.runtime,runtimeId=prior.runtimeId,cwd=prior.cwd,content='initial process restart protocol probe',clientMessageId='initial-restart')
  sock=CreateSocket(manager,prior.connectorId);await manager.register(prior.connectorId,sock)
  result=await SessionRunService(store,manager,None)._dispatch_initial_message(session,payload,user_id=owner,runtime_id=prior.runtimeId)
  orphan=await store.create_session(connector_id=prior.connectorId,project_id=prior.projectId,user_id=owner,runtime=prior.runtime,runtime_id=prior.runtimeId,external_session_id=None,title='checkpoint preservation',cwd=prior.cwd,takeover=True)
  checkpoint=dict(request=payload.model_dump(mode='json',exclude={'attachments'}),attachments=[])
  await SessionRunService(store,manager,None)._claim_message_receipt(orphan.id,MessageCreateRequest(content=payload.content,clientMessageId=payload.clientMessageId),initial_payload=checkpoint)
  print(json.dumps(dict(checkpointSessionId=orphan.id,sessionId=session.id,content=payload.content,clientMessageId=payload.clientMessageId,result=result['connectorResult'],syntheticRPCFrames=len(sock.sent))),flush=True)
 finally:await manager.close();await store.close()
asyncio.run(main())
"""
seed = subprocess.run([str(python),'-c',seed_initial_code,str(repo/'server/tests')],env=env,cwd=repo,capture_output=True,text=True)
assert seed.returncode==0,seed.stderr
initial=json.loads(seed.stdout)
record('real PG initial receipt seeded via real manager and synthetic socket',initial['syntheticRPCFrames']==1)
def initial_http(label):
 with httpx.Client(base_url='http://127.0.0.1:'+str(port)+'/api/v2',timeout=15) as c:
  login=c.post('/auth/login',json={k:creds[k] for k in ['email','password']});login.raise_for_status();c.headers['Authorization']='Bearer '+login.json()['accessToken']
  path='/sessions/'+initial['sessionId']+'/runtime/messages';payload={k:initial[k] for k in ['content','clientMessageId']}
  replay=c.post(path,json=payload)
  conflict=c.post(path,json={**payload,'content':'different'})
  record(label,replay.status_code==200 and replay.json().get('result')==initial['result'] and conflict.status_code==409,replayStatus=replay.status_code,conflictStatus=conflict.status_code)
initial_http('initial receipt replay and conflict before real Server crash')
childcode="""import asyncio,os,json
from types import SimpleNamespace
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from agent_server.services.session_run import SessionRunService
async def main():
 e=create_async_engine(os.environ['AGENT_SERVER_DB_URL'],poolclass=NullPool);s=SessionRunService(SimpleNamespace(_engine=e),None,None)
 r=await s._claim_client_message('sess_5O07Lhbvu1lvCA',os.environ['PROBE_ID'],'d')
 if os.environ['PROBE_PHASE']=='sending':assert await s._start_client_dispatch('sess_5O07Lhbvu1lvCA',os.environ['PROBE_ID'],r['attemptId'])
 print(json.dumps(r),flush=True);await e.dispose()
asyncio.run(main());os._exit(73)
"""
claims={}
for phase in ['claimed','sending']:
 child=subprocess.run([str(python),'-c',childcode],env=dict(env,PROBE_ID='process-'+phase,PROBE_PHASE=phase),cwd=repo,capture_output=True,text=True);assert child.returncode==73,child.stderr;claims[phase]=json.loads(child.stdout);record('real independent '+phase+' process abnormal exit',True,exitCode=child.returncode)
q("UPDATE client_message_receipts SET lease_expires_at='2000-01-01T00:00:00Z' WHERE client_message_id IN ('process-claimed','process-sending')")
os.kill(p.pid,signal.SIGKILL);p.wait();record('actual candidate Server SIGKILL',p.returncode==-9,pid=p.pid,exitCode=p.returncode)
p=start('candidate76-aftercrash',env,repo)
try:
 rs=ready(p);record('candidate restart business endpoints',all(x==200 for x in rs.values()),http=rs,pid=p.pid)
 initial_http('initial receipt replay and conflict after real SIGKILL restart')
 async def recover():
  from sqlalchemy.ext.asyncio import create_async_engine
  from sqlalchemy.pool import NullPool
  from types import SimpleNamespace
  from agent_server.services.session_run import SessionRunService
  e=create_async_engine(env['AGENT_SERVER_DB_URL'],poolclass=NullPool);s=SessionRunService(SimpleNamespace(_engine=e),None,None)
  try:
   a=await s._claim_client_message('sess_5O07Lhbvu1lvCA','process-claimed','d');b=await s._claim_client_message('sess_5O07Lhbvu1lvCA','process-sending','d')
   oldfence=await s._start_client_dispatch('sess_5O07Lhbvu1lvCA','process-claimed',claims['claimed']['attemptId'])
   return a,b,oldfence
  finally:await e.dispose()
 a,b,f=asyncio.run(recover());record('crash expired pre-dispatch safely reclaim and old fenced',a['status']=='claimed' and not f,claim=a,oldDispatchAllowed=f);record('crash sending expires unknown and no blind retry',b['status']=='unknown',result=b)
finally:stop(p)
# Independent OS processes compete for the same durable qualification.
worker_code="""import asyncio,os,json
from types import SimpleNamespace
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from agent_server.services.session_run import SessionRunService
async def main():
 e=create_async_engine(os.environ['AGENT_SERVER_DB_URL'],poolclass=NullPool);s=SessionRunService(SimpleNamespace(_engine=e),None,None)
 r=await s._claim_client_message('sess_5O07Lhbvu1lvCA',os.environ['PROBE_ID'],'d')
 qualified=False
 if r['status']=='claimed':qualified=await s._start_client_dispatch('sess_5O07Lhbvu1lvCA',os.environ['PROBE_ID'],r['attemptId'])
 print(json.dumps({'status':r['status'],'qualified':qualified}),flush=True);await e.dispose()
asyncio.run(main())
"""
for scenario in ['fresh','expired']:
 mid='process-concurrent-'+scenario
 if scenario=='expired':
  q("INSERT INTO client_message_receipts(session_id,client_message_id,content_digest,state,phase,attempt_id,created_at,updated_at,lease_expires_at) VALUES('sess_5O07Lhbvu1lvCA',$1,'d','claimed','claimed','expired-owner','t','t','2000-01-01T00:00:00Z')",mid)
 workers=[subprocess.Popen([str(python),'-c',worker_code],env=dict(env,PROBE_ID=mid),cwd=repo,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for _ in range(4)]
 outcomes=[]
 for worker in workers:
  stdout,stderr=worker.communicate(timeout=30);assert worker.returncode==0,stderr;outcomes.append(json.loads(stdout))
 record('four real processes '+scenario+' claim and dispatch qualification',sum(x['qualified'] for x in outcomes)==1 and sum(x['status']=='claimed' for x in outcomes)==1,outcomes=outcomes)

# A binary rollback within schema76 preserves new writes (old application still
# has the known product bugs, so this proves data compatibility, not acceptance).
rollback76=root/'ui-pr1-baseline-7865af22'
rollbackenv=dict(env,PYTHONPATH=str(rollback76/'server')+':'+str(rollback76/'connector'))
checkpoint_before=q('SELECT * FROM client_message_receipts WHERE session_id=$1',initial['checkpointSessionId'])
p=start('baseline7865-on76-with-new-writes',rollbackenv,rollback76)
try:
 rs=ready(p);record('actual baseline7865 binary rollback on v76 after new writes',all(x==200 for x in rs.values()),http=rs)
finally:stop(p)
record('older v76 application startup preserves new initial checkpoint bytes; no write compatibility claimed',checkpoint_before==q('SELECT * FROM client_message_receipts WHERE session_id=$1',initial['checkpointSessionId']))

# Protect actual new v76 receipt rows in a v76 backup; not an old-schema conversion.
dump76=private/'post-v76-new-writes.dump';assert run('process-pg-dump76',[pg/'pg_dump',*args,'-Fc','-f',dump76,db])==0;dump76.chmod(0o600)
restore=db.replace('_test','_restored76_test');q('CREATE DATABASE '+restore,database='postgres');assert run('process-pg-restore76',[pg/'pg_restore',*args,'--exit-on-error','--no-owner','--no-privileges','-d',restore,dump76])==0
record('v76 backup preserves new writes when restored AS V76',finger(db)==finger(restore),restoreDatabase=restore,backupSHA256=hashlib.sha256(dump76.read_bytes()).hexdigest())
(out/'real-process-backup-result-release.json').write_text(json.dumps({'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'database':db,'source56641':'de0/schema76 remains running; probe uses restored pre-upgrade75 snapshot','commands':commands,'checks':checks,'modelExecution':False,'leaseExpiry':'time compressed by DB timestamp injection; real service-process exit73 and real Server kill/restart','rollbackBoundary':'preupgrade backup loses postupgrade writes; v76 dump preserves writes only for v76 restoration'},indent=2)+'\n')
raise SystemExit(0 if all(c['ok'] for c in checks) else 1)
