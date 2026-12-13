import os,pathlib,subprocess,json,hashlib,datetime,asyncio
import asyncpg
base=pathlib.Path(__file__).resolve().parent;root=base.parent;repo=root/'ui-pr1-msg002';audit=root/'ui-pr1-final-codex-takeover';out=audit/'docs/design/ui-2026-12/test-logs/pr1-msg002';out.mkdir(parents=True,exist_ok=True)
python=root/'.ui-pr0-tools/venv/bin/python';sock='/var/lib/ai-agents/codex/pr1-winlink-sockets';db='aa_pr1_msg002_test'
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

env['PYTHONPATH']=str(base)+':'+env['PYTHONPATH']
rc=run('connector-enospc-retest-d8520cd8',[python,'-m','pytest','-q','--tb=short','-p','short_tmp_plugin','tests/test_codex_ipc_attachments.py::test_controller_materialises_attachments_for_ipc_turns','tests/test_codex_ipc_follower.py::test_candidate_thread_ids_prefers_locks_then_recent_sessions','tests/test_codex_ipc_follower.py::test_service_scans_candidates_and_follows_announced_threads'],repo/'connector')
raise SystemExit(rc)
