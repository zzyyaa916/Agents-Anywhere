import os,pathlib,subprocess,json,hashlib,datetime,asyncio
import asyncpg
base=pathlib.Path(__file__).resolve().parent;root=base.parent;repo=root/'ui-pr1-final-28dd7da7';audit=root/'ui-pr1-final-codex-takeover';out=audit/'docs/design/ui-2026-12/test-logs/pr1-final-28dd7da7';out.mkdir(parents=True,exist_ok=True)
python=root/'.ui-pr0-tools/venv/bin/python';sock='/var/lib/ai-agents/codex/pr1-winlink-sockets';db='aa_pr1_final_28dd_test'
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
 meta={'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'command':list(map(str,args)),'cwd':str(cwd),'startedUTC':start,'finishedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':p.returncode,'node':subprocess.check_output(['/opt/node24/bin/node','--version'],text=True).strip(),'python':subprocess.check_output([python,'--version'],text=True).strip(),'TZ':'Asia/Shanghai','SHA256':hashlib.sha256((out/(label+'.log')).read_bytes()).hexdigest(),'environment':'ARM; own disposable test DB only; guarded scope; synthetic runtime/socket facts unless log says otherwise'}
 (out/(label+'.json')).write_text(json.dumps(meta,indent=2)+'\n');print(label,'exit='+str(p.returncode),flush=True);return p.returncode

env.update(PGHOST=sock,PGPORT='56621',PGUSER='codex_takeover_test',TMPDIR='/var/lib/ai-agents/codex/tmp/pr1-final28dd')
run('a12-owned-temp-retry',[python,'-m','pytest','-q','--tb=short','tests/test_file_access_integration.py','-k','created_session_has_workdir_grant_and_reads_inside or write_list_and_download_bounded or picker_lists_directory_names_only or extra_grant_then_revoke_and_preview_token_dies'],repo/'server')
run('lifecycle-attempt-fence',[python,'-m','pytest','-q','--tb=short',base/'test_candidate_contract.py','-k','stale_attempt_control'])
