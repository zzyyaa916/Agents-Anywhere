"""Only failed full-regression selectors, same environment, candidate vs baseline."""
import asyncio,datetime,hashlib,json,os,pathlib,subprocess
import asyncpg
base=pathlib.Path(__file__).resolve().parent;root=base.parent;candidate=root/'ui-pr1-final-7865af22';baseline=root/'ui-pr1-baseline-7865af22';audit=root/'ui-pr1-final-codex-takeover';out=audit/'docs/design/ui-2026-12/test-logs/pr1-final-regression-de0';python=root/'.ui-pr0-tools/venv/bin/python';sock='/var/lib/ai-agents/codex/pr1-winlink-sockets';records=[]
async def create(db):
 c=await asyncpg.connect(user='codex_takeover_test',host=sock,port=56621,database='postgres')
 try:
  if not await c.fetchval('select 1 from pg_database where datname=$1',db):await c.execute('CREATE DATABASE '+db)
 finally:await c.close()
for component in ['server','connector']:
 log=out/(component+'-full.log');assert log.exists(),component+' full suite has not produced log'
 targets=[]
 for line in log.read_text(errors='replace').splitlines():
  if line.startswith(('FAILED tests/','ERROR tests/')):
   target=line.split(' ',1)[1].split(' - ',1)[0].strip()
   if target not in targets:targets.append(target)
 unchanged=[];candidate_only=[]
 for t in targets:
  p=t.split('::',1)[0];old=baseline/component/p;new=candidate/component/p
  if old.exists():unchanged.append({'selector':t,'sameTestFile':old.read_bytes()==new.read_bytes(),'baselineFileSHA256':hashlib.sha256(old.read_bytes()).hexdigest(),'candidateFileSHA256':hashlib.sha256(new.read_bytes()).hexdigest()})
  else:candidate_only.append(t)
 for name,repo,selectors in [('baseline',baseline,[v['selector'] for v in unchanged]),('candidate',candidate,targets)]:
  if not selectors:continue
  db='aa_pr1_final_'+component+'_'+name+'_repro_test';asyncio.run(create(db))
  env=dict(os.environ,PATH='/opt/node24/bin:/usr/local/bin:/usr/bin:/bin',TZ='Asia/Shanghai',TMPDIR='/var/lib/ai-agents/codex/tmp/pr1-final28dd',PYTHONPATH=str(repo/'server')+':'+str(repo/'connector')+':'+str(repo/'server/tests'),PGHOST=sock,PGPORT='56621',PGUSER='codex_takeover_test',AGENT_SERVER_TEST_DB_URL='postgresql+asyncpg://codex_takeover_test@/'+db+'?host=%2Fvar%2Flib%2Fai-agents%2Fcodex%2Fpr1-winlink-sockets&port=56621',AUDIT_REDIS_URL='unix://'+sock+'/redis.sock?db=0');env.pop('AGENT_SERVER_REDIS_URL',None)
  label=component+'-failed-'+name;args=[str(python),'-m','pytest','-q','--tb=short',*selectors];start=datetime.datetime.now(datetime.UTC).isoformat()
  with (out/(label+'.log')).open('xb') as f:p=subprocess.run(args,cwd=repo/component,env=env,stdout=f,stderr=subprocess.STDOUT)
  v={'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'command':args,'cwd':str(repo/component),'startedUTC':start,'finishedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':p.returncode,'TZ':'Asia/Shanghai','node':subprocess.check_output(['/opt/node24/bin/node','--version'],text=True).strip(),'python':subprocess.check_output([python,'--version'],text=True).strip(),'SHA256':hashlib.sha256((out/(label+'.log')).read_bytes()).hexdigest(),'kind':'targeted failure comparison, not a substituted full suite'}
  (out/(label+'.json')).write_text(json.dumps(v,indent=2)+'\n');print(label,'exit='+str(p.returncode),flush=True)
 records.append({'component':component,'fullFailedSelectors':targets,'comparableSelectors':unchanged,'candidateOnlySelectors':candidate_only})
(out/'failed-selectors-comparison.json').write_text(json.dumps(records,indent=2)+'\n')
