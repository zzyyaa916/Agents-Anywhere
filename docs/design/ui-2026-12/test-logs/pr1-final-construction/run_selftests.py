import os,pathlib,subprocess,json,hashlib,datetime,asyncio
import asyncpg
base=pathlib.Path(__file__).resolve().parent;root=base.parent;repo=root/'ui-pr1-final-7865af22';audit=repo;out=audit/'docs/design/ui-2026-12/test-logs/pr1-final-construction';out.mkdir(parents=True,exist_ok=True)
python=root/'.ui-pr0-tools/venv/bin/python';sock='/var/lib/ai-agents/codex/pr1-winlink-sockets';db='aa_pr1_final_construction_test'
env=dict(os.environ,PATH='/opt/node24/bin:/usr/local/bin:/usr/bin:/bin',TZ='Asia/Shanghai',TMPDIR=str(base),PYTHONPATH=str(repo/'server')+':'+str(repo/'connector')+':'+str(repo/'server/tests'),AGENT_SERVER_TEST_DB_URL='postgresql+asyncpg://codex_takeover_test@/'+db+'?host=%2Fvar%2Flib%2Fai-agents%2Fcodex%2Fpr1-winlink-sockets&port=56621',AUDIT_REDIS_URL='unix://'+sock+'/redis.sock?db=0')
env.pop('AGENT_SERVER_REDIS_URL',None)
async def create():
 c=await asyncpg.connect(user='codex_takeover_test',host=sock,port=56621,database='postgres')
 try:
  if not await c.fetchval('select 1 from pg_database where datname=$1',db):await c.execute('CREATE DATABASE '+db)
 finally:await c.close()
asyncio.run(create())
runs=[]
def run(label,args,cwd=repo):
 start=datetime.datetime.now(datetime.UTC).isoformat()
 with (out/(label+'.log')).open('xb') as f:p=subprocess.run(list(map(str,args)),cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT)
 meta={'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'command':list(map(str,args)),'cwd':str(cwd),'startedUTC':start,'finishedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':p.returncode,'node':subprocess.check_output(['/opt/node24/bin/node','--version'],text=True).strip(),'python':subprocess.check_output([python,'--version'],text=True).strip(),'TZ':'Asia/Shanghai','SHA256':hashlib.sha256((out/(label+'.log')).read_bytes()).hexdigest(),'environment':'ARM; own disposable test DB only; guarded scope; synthetic runtime/socket facts unless log says otherwise'}
 (out/(label+'.json')).write_text(json.dumps(meta,indent=2)+'\n');print(label,'exit='+str(p.returncode),flush=True);runs.append(p.returncode);return p.returncode
env.update(PGHOST=sock,PGPORT='56621',PGUSER='codex_takeover_test',TMPDIR='/var/lib/ai-agents/codex/tmp/pr1-final28dd')
run('contract-final',[python,'-m','pytest','-q','--tb=short','tests/test_client_message_dispatch.py','tests/test_client_message_dispatch_recovery.py'],repo/'server')
run('deadline-cleanup-final',[python,'-m','pytest','-q','--tb=short','tests/test_dispatch_deadlines.py'],repo/'server')
run('server-targeted-final',[python,'-m','pytest','-q','--tb=short','tests/test_connector_rpc_manager.py','tests/test_execution_lifecycle_integration.py','tests/test_database_migrations.py','tests/test_architecture_boundaries.py','tests/test_auto_consume_restriction.py','tests/test_redis_infrastructure.py'],repo/'server')
run('queue-r2-commands-final',[python,'-m','pytest','-q','--tb=short','tests/test_board_queue_dispatch.py','tests/test_task_group_phase_integration.py','tests/test_session_commands_contract.py'],repo/'server')
run('connector-compat-final',[python,'-m','pytest','-q','--tb=short','tests/test_codex_account_activity.py','tests/test_codex_account_scope.py','tests/test_codex_ipc_attach_race.py','tests/test_codex_sdk_client.py','-k','not configured_codex_binary and not login_shell'],repo/'connector')
env.update(TA03_PG='postgresql://codex_takeover_test@',TA03_REDIS='unix://'+sock+'/redis.sock?db=0',TA03_PORT_A='56631',TA03_PORT_B='56632')
run('multi-server-final',[python,repo/'experiments/pr1_integrated/ta03_dual_server.py',base/'private/ta03'],repo/'server')
raise SystemExit(1 if any(runs) else 0)
