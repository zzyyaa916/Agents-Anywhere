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
raise SystemExit(run('initial-final-d8520cd8',[python,'-m','pytest','-q','--tb=short','tests/test_initial_message_receipts.py','tests/test_client_message_dispatch.py','tests/test_client_message_dispatch_recovery.py','tests/test_backend_mvp.py::test_session_create_and_start_preallocates_session_and_passes_selections','tests/test_backend_mvp.py::test_claude_session_create_without_external_session_uses_create_and_start','tests/test_backend_mvp.py::test_steer_routes_running_codex_session_without_turn_id','tests/test_backend_mvp.py::test_running_dsh_steer_is_routed_by_capability','tests/test_dispatch_account_binding.py','tests/test_backend_mvp.py::test_send_message_and_display_use_live_capabilities_when_cache_disagrees','tests/test_backend_mvp.py::test_send_message_persists_runtime_source_failure_and_clears_run'],repo/'server'))
