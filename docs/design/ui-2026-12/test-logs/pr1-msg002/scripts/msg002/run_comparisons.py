import os,pathlib,subprocess,json,hashlib,datetime,asyncio
import asyncpg
base=pathlib.Path(__file__).resolve().parent;root=base.parent;repo=root/'ui-pr1-msg002';audit=root/'ui-pr1-final-codex-takeover';out=audit/'docs/design/ui-2026-12/test-logs/pr1-msg002';out.mkdir(parents=True,exist_ok=True)
python=root/'.ui-pr0-tools/venv/bin/python';sock='/var/lib/ai-agents/codex/pr1-winlink-sockets';db='aa_pr1_msg002_baseline_test'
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
 meta={'sourceClean':not bool(subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=repo,text=True).strip()),'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'command':list(map(str,args)),'cwd':str(cwd),'startedUTC':start,'finishedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':p.returncode,'node':subprocess.check_output(['/opt/node24/bin/node','--version'],text=True).strip(),'python':subprocess.check_output([python,'--version'],text=True).strip(),'TZ':env['TZ'],'SHA256':hashlib.sha256((out/(label+'.log')).read_bytes()).hexdigest(),'environment':'ARM; own disposable test DB only; guarded scope; synthetic runtime/socket facts unless log says otherwise'}
 (out/(label+'.json')).write_text(json.dumps(meta,indent=2)+'\n');print(label,'exit='+str(p.returncode),flush=True);return p.returncode
env.update(PGHOST=sock,PGPORT='56621',PGUSER='codex_takeover_test',TMPDIR='/var/lib/ai-agents/codex/tmp/pr1-final28dd')

import shutil
# Keep the new regression assertion unchanged; exercise it against old de0 source.
probe=base/'test_initial_baseline.py'
probe.write_bytes((repo/'server/tests/test_initial_message_receipts.py').read_bytes())
newrepo=repo
repo=root/'ui-pr1-final-7865af22'
env['PYTHONPATH']=str(repo/'server')+':'+str(repo/'connector')+':'+str(repo/'server/tests')
old=run('msg002-before-fix-de0',[python,'-m','pytest','-q','--tb=short',str(probe)+'::test_initial_receipt_and_completed_message_replay_and_conflict'],repo/'server')
assert old==1,'old candidate must fail the unmodified regression assertion'
assert "'NoneType' object is not subscriptable" in (out/'msg002-before-fix-de0.log').read_text(), 'baseline must fail because the initial receipt is absent'
repo=root/'ui-pr1-baseline-7865af22'
node_modules=repo/'desktop-workbench/node_modules'
cache=root/'integration-2.8.0/desktop-workbench/node_modules'
assert cache.stat().st_uid==os.getuid()
if not node_modules.exists():node_modules.symlink_to(cache,target_is_directory=True)
assert node_modules.is_symlink() and node_modules.resolve()==cache.resolve()
args=['/opt/node24/bin/node','--test','test/account-usage.test.mjs','test/file-preview-lifecycle.test.mjs']
run('desktop-six-failures-baseline-shanghai',args,repo/'desktop-workbench/renderer')
env['TZ']='UTC'
# Diagnostic only: never substitutes for required Asia/Shanghai regression.
run('desktop-failure-timezone-diagnostic-utc',args,repo/'desktop-workbench/renderer')
