import os,pathlib,subprocess,json,hashlib,datetime,asyncio
import asyncpg
base=pathlib.Path(__file__).resolve().parent;root=base.parent;repo=root/'ui-pr1-msg002';audit=root/'ui-pr1-final-codex-takeover';out=audit/'docs/design/ui-2026-12/test-logs/pr1-msg002';out.mkdir(parents=True,exist_ok=True)
python=root/'.ui-pr0-tools/venv/bin/python';sock='/var/lib/ai-agents/codex/pr1-winlink-sockets';db='aa_pr1_msg002_release_full_test'
env=dict(os.environ,PATH='/opt/node24/bin:/usr/local/bin:/usr/bin:/bin',TZ='Asia/Shanghai',TMPDIR=str(base),PYTHONPATH=str(repo/'server')+':'+str(repo/'connector')+':'+str(repo/'server/tests'),AGENT_SERVER_TEST_DB_URL='postgresql+asyncpg://codex_takeover_test@/'+db+'?host=%2Fvar%2Flib%2Fai-agents%2Fcodex%2Fpr1-winlink-sockets&port=56621',AUDIT_REDIS_URL='unix://'+sock+'/redis.sock?db=0')
env.pop('AGENT_SERVER_REDIS_URL',None)
async def create():
 c=await asyncpg.connect(user='codex_takeover_test',host=sock,port=56621,database='postgres')
 try:
  if not await c.fetchval('select 1 from pg_database where datname=$1',db):await c.execute('CREATE DATABASE '+db)
 finally:await c.close()
asyncio.run(create())
def run(label,args,cwd=repo):
 start=datetime.datetime.now(datetime.UTC).isoformat()
 with (out/(label+'.log')).open('xb') as f:p=subprocess.run(list(map(str,args)),cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT)
 meta={'sourceClean':not bool(subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=repo,text=True).strip()),'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'command':list(map(str,args)),'cwd':str(cwd),'startedUTC':start,'finishedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':p.returncode,'node':subprocess.check_output(['/opt/node24/bin/node','--version'],text=True).strip(),'python':subprocess.check_output([python,'--version'],text=True).strip(),'TZ':'Asia/Shanghai','SHA256':hashlib.sha256((out/(label+'.log')).read_bytes()).hexdigest(),'environment':'ARM; own disposable test DB only; guarded scope; synthetic runtime/socket facts unless log says otherwise'}
 (out/(label+'.json')).write_text(json.dumps(meta,indent=2)+'\n');print(label,'exit='+str(p.returncode),flush=True);return p.returncode
env.update(PGHOST=sock,PGPORT='56621',PGUSER='codex_takeover_test',TMPDIR='/var/lib/ai-agents/codex/tmp/pr1-final28dd')


assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()=='d8520cd83d68f2de2b3bcb85659647daa03f9510'
assert not subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=repo,text=True).strip()
core=run('release-core-runner-d8520cd8',[python,base/'run_release_core.py'])
process=run('process-release-d8520cd8',[python,base/'process_probe_release.py'])
env.update(TA03_PG='postgresql://codex_takeover_test@',TA03_REDIS='unix://'+sock+'/redis.sock?db=0',TA03_PORT_A='56631',TA03_PORT_B='56632')
dual=run('dual-initial-release-d8520cd8',[python,base/'dual_initial_probe.py',base/'private/dual-initial-release'],repo/'server')
if not any([core,process,dual]):
 full=run('server-full-d8520cd8',[python,'-m','pytest','-q','--tb=short','--durations=15','tests'],repo/'server')
else:
 full=1
 print('Core gate failed; final full suite not started; raw failures retained.',flush=True)
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()=='d8520cd83d68f2de2b3bcb85659647daa03f9510'
raise SystemExit(1 if any([core,process,dual,full]) else 0)
