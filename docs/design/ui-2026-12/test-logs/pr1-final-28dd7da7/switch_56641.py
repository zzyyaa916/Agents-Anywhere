"""Authorized candidate switch. Backup/restore evidence is private; no product edits."""
import asyncio,datetime,hashlib,httpx,json,os,pathlib,signal,subprocess,time,uuid
import asyncpg
base=pathlib.Path(__file__).resolve().parent;root=base.parent;repo=root/'ui-pr1-final-28dd7da7';oldrepo=root/'ui-pr1-old-175a87ea';audit=root/'ui-pr1-final-codex-takeover';out=audit/'docs/design/ui-2026-12/test-logs/pr1-final-28dd7da7';private=base/'private';private.mkdir(mode=0o700,exist_ok=True);private.chmod(0o700)
python=root/'.ui-pr0-tools/venv/bin/python';pg=pathlib.Path('/tmp/aa280-verify.xuusHF/pkg/usr/lib/postgresql/18/bin');sock='/var/lib/ai-agents/codex/pr1-winlink-sockets';db='aa_pr1_windows_link_test';previous=root/'.ui-pr1-takeover-tools/windows-link-private';state=json.loads((previous/'state.json').read_text());env=json.loads((previous/'process-env.private.json').read_text());env.update(PYTHONPATH=str(repo/'server')+':'+str(repo/'connector'),PATH='/opt/node24/bin:/usr/local/bin:/usr/bin:/bin',TZ='Asia/Shanghai',TMPDIR=str(private));env.pop('AGENT_SERVER_TEST_DB_URL',None)
checks=[]
def record(name,ok,**detail):checks.append({'check':name,'ok':bool(ok),**detail});print(('PASS ' if ok else 'FAIL ')+name+' '+json.dumps(detail,default=str),flush=True)
def run(label,args,appenv=env,cwd=repo):
 start=datetime.datetime.now(datetime.UTC).isoformat()
 with (out/(label+'.log')).open('xb') as f:p=subprocess.run(list(map(str,args)),env=appenv,cwd=cwd,stdout=f,stderr=subprocess.STDOUT)
 (out/(label+'.json')).write_text(json.dumps({'candidateHEAD':'28dd7da70c33f8534cadc614148367d59fda4f38','command':list(map(str,args)),'startedUTC':start,'exitCode':p.returncode,'TZ':'Asia/Shanghai','node':subprocess.check_output(['/opt/node24/bin/node','--version'],text=True).strip(),'python':subprocess.check_output([python,'--version'],text=True).strip(),'SHA256':hashlib.sha256((out/(label+'.log')).read_bytes()).hexdigest()},indent=2)+'\n');return p.returncode
async def query(sql,database=db):
 c=await asyncpg.connect(user='codex_takeover_test',host=sock,port=56621,database=database,command_timeout=30)
 try:return [dict(r) for r in await c.fetch(sql)]
 finally:await c.close()
def q(sql,**kwargs):return asyncio.run(query(sql,**kwargs))
def fingerprint(database):
 result={}
 for t in q("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename",database=database):
  name=t['tablename'];row=q('SELECT count(*) n,md5(coalesce(string_agg(row_to_json(t)::text,\'\' ORDER BY row_to_json(t)::text),\'\')) digest FROM "'+name+'" t',database=database)[0];result[name]=row
 return result
# Preserve newest old application logs before any stop, in addition to prior fault snapshot.
for n in ['state.json','server.private.log','postgres.private.log','redis.private.log']:(private/('pre-switch-'+n)).write_bytes((previous/n).read_bytes())
pid=state['serverPid'];assert pathlib.Path('/proc',str(pid)).stat().st_uid==os.getuid();assert pathlib.Path('/proc',str(pid),'cwd').resolve()==root/'ui-pr1-final-codex-takeover/server'
os.kill(pid,signal.SIGTERM)
for _ in range(80):
 if not pathlib.Path('/proc',str(pid)).exists():break
 time.sleep(.25)
else:
 os.kill(pid,signal.SIGKILL);record('old owned Server needed forced shutdown',False,pid=pid)
record('old Server stopped after preservation',True,pid=pid)
before=fingerprint(db);dump=private/'pre-v75-live.dump'
assert run('live-pg-dump',[pg/'pg_dump','-h',sock,'-p','56621','-U','codex_takeover_test','-Fc','-f',dump,db])==0;dump.chmod(0o600)
restore='aa_pr1_restore_'+uuid.uuid4().hex[:8]+'_test';q('CREATE DATABASE '+restore,database='postgres')
assert run('backup-pg-restore',[pg/'pg_restore','-h',sock,'-p','56621','-U','codex_takeover_test','--exit-on-error','--no-owner','--no-privileges','-d',restore,dump])==0
restored=fingerprint(restore);record('real backup restore all table data fingerprints match',before==restored,tables=len(before),restoreDatabase=restore)
cred=json.loads((root/'.ui-pr1-takeover-tools/windows-dsh-handoff/test-server-account.json').read_text())
def ready(port,process,label):
 result={};url='http://127.0.0.1:'+str(port)+'/api/v2'
 with httpx.Client(timeout=15) as c:
  for _ in range(120):
   if process.poll() is not None:raise RuntimeError(label+' process exited; inspect private log')
   try:
    r=c.get(url+'/auth/config')
    if r.status_code==200:break
   except httpx.HTTPError:pass
   time.sleep(.25)
  else:raise RuntimeError(label+' auth/config not ready')
  result['authConfig']=r.status_code
  r=c.post(url+'/auth/login',json={k:cred[k] for k in ['email','password']});r.raise_for_status();result['login']=r.status_code;c.headers['Authorization']='Bearer '+r.json()['accessToken']
  for name,path in [('identity','/auth/me'),('sessions','/sessions/list'),('targetSession','/sessions/sess_5O07Lhbvu1lvCA/meta'),('runtimes','/connectors/conn_W1gXLGX1J_7A4A/runtimes')]:
   r=c.get(url+path);result[name]=r.status_code
 return result
oldenv=dict(env,PYTHONPATH=str(oldrepo/'server')+':'+str(oldrepo/'connector'),AGENT_SERVER_DB_URL='postgresql+asyncpg://codex_takeover_test@/'+restore+'?host=%2Fvar%2Flib%2Fai-agents%2Fcodex%2Fpr1-winlink-sockets&port=56621',AGENT_SERVER_REDIS_PREFIX='pr1-rollback-28dd-'+uuid.uuid4().hex)
with (private/'rollback-old-server.private.log').open('xb') as f:
 old=subprocess.Popen([str(python),'-m','uvicorn','agent_server.app:create_app','--factory','--host','127.0.0.1','--port','56643','--no-access-log'],env=oldenv,cwd=oldrepo/'server',stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
 try:result=ready(56643,old,'old binary/restored DB');record('actual 175a application works on restored v74 DB',all(v==200 for v in result.values()),http=result)
 finally:
  old.terminate()
  try:old.wait(timeout=15)
  except subprocess.TimeoutExpired:old.kill();old.wait()
assert run('live-upgrade-v75',[python,'-m','agent_server.infra.db.migrations','upgrade'],cwd=repo/'server')==0
checkold=dict(oldenv,AGENT_SERVER_DB_URL=env['AGENT_SERVER_DB_URL'])
code='import asyncio;from agent_server.infra.db.engine import build_engine;from agent_server.infra.db.migrations import require_current_database;asyncio.run(require_current_database(build_engine()))'
rc=run('old-binary-on-v75-rejected',[python,'-c',code],appenv=checkold,cwd=oldrepo/'server');record('old binary alone cannot roll back against v75 (rejection verified)',rc!=0,exitCode=rc)
post=fingerprint(db);record('v75 preserves all pre-upgrade non-version table data',all(post.get(t)==v for t,v in before.items() if t!='alembic_version'))
(private/'candidate-process-env.private.json').write_text(json.dumps(env));(private/'candidate-process-env.private.json').chmod(0o600)
log=(private/'candidate-server.private.log').open('xb');proc=subprocess.Popen([str(python),'-m','uvicorn','agent_server.app:create_app','--factory','--host','127.0.0.1','--port','56641','--no-access-log'],env=env,cwd=repo/'server',stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
new={**state,'sourceHEAD':'28dd7da70c33f8534cadc614148367d59fda4f38','checkoutHEAD':'28dd7da70c33f8534cadc614148367d59fda4f38','serverPid':proc.pid,'schemaRevision':'v2_75','previousServerPid':pid,'candidateEnvironment':str(private/'candidate-process-env.private.json'),'candidateLog':str(private/'candidate-server.private.log')}
(previous/'state.json').write_text(json.dumps(new,indent=2)+'\n')
result=ready(56641,proc,'candidate28dd');record('56641 candidate required business HTTP readiness',all(v==200 for v in result.values()),http=result,pid=proc.pid)
(out/'candidate-environment.json').write_text(json.dumps({'sourceHEAD':new['sourceHEAD'],'schemaRevision':'v2_75','serverPid':proc.pid,'serverURL':'http://127.0.0.1:56641','checks':checks,'preUpgradeBackupPrivate':str(dump),'backupSHA256':hashlib.sha256(dump.read_bytes()).hexdigest(),'restoreDatabase':restore,'allTableFingerprintsBefore':before,'allTableFingerprintsRestored':restored,'modelAcceptance':False,'windowsTunnel':'Existing DSH forwarding target unchanged; Windows end-to-end reconfirmation required'},indent=2)+'\n')
print('Candidate server remains running; no product code changed; backup kept private.',flush=True)
