import os,pathlib,subprocess,json,hashlib,datetime,socket
base=pathlib.Path(__file__).resolve().parent
root=base.parent; repo=root/'ui-pr1-final-codex-takeover'
out=repo/'docs/design/ui-2026-12/test-logs/pr1-codex-takeover-175a87ea';out.mkdir(parents=True,exist_ok=True)
pg=pathlib.Path('/tmp/aa280-verify.xuusHF/pkg/usr/lib/postgresql/18/bin')
python=root/'.ui-pr0-tools/venv/bin/python';data=base/'pg';port=56621
libs=str(root/'.ui-pr0-tools/pg-libs')+':'+str(root/'.ui-pr0-tools/venv/lib/python3.12/site-packages/psycopg_binary.libs')+':/tmp/aa280-verify.xuusHF/pkg/usr/lib/aarch64-linux-gnu'
env=dict(os.environ,PATH='/opt/node24/bin:/usr/local/bin:/usr/bin:/bin',TZ='Asia/Shanghai',LD_LIBRARY_PATH=libs,PYTHONPATH=str(repo/'server')+':'+str(repo/'connector'),AGENT_SERVER_TEST_DB_URL=f'postgresql+asyncpg://codex_takeover_test@127.0.0.1:{port}/aa_pr1_takeover_test')
def run(label,command,cwd=repo):
 start=datetime.datetime.now(datetime.UTC).isoformat()
 with (out/(label+'.log')).open('xb') as f:r=subprocess.run(list(map(str,command)),cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT)
 meta={'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'command':list(map(str,command)),'cwd':str(cwd),'started':start,'exitCode':r.returncode,'TZ':env['TZ'],'node':subprocess.check_output(['/opt/node24/bin/node','--version'],text=True).strip(),'python':subprocess.check_output([python,'--version'],text=True).strip(),'environment':'ARM ai-codex owned isolated PostgreSQL; aa-task-run; no model authentication or production data','sha256':hashlib.sha256((out/(label+'.log')).read_bytes()).hexdigest()}
 (out/(label+'.json')).write_text(json.dumps(meta,indent=2)+'\n');print(label,r.returncode,flush=True)
 return r.returncode
sock=base/'sockets';sock.mkdir(exist_ok=True)
env['TMPDIR']=str(base)

assert run('pg-dual-start',[pg/'pg_ctl','-D',data,'-l',base/'postgres.private.log','-o',f'-h 127.0.0.1 -p {port} -k {sock} -c timezone=Asia/Shanghai -c shared_buffers=16MB','start'])==0
env['LD_LIBRARY_PATH']=str(base/'redis-deps/usr/lib/aarch64-linux-gnu')+':'+env['LD_LIBRARY_PATH']
redis=pathlib.Path('/tmp/aa280-verify.xuusHF/pkg/usr/bin/redis-server')
with (out/'dual-redis-start.log').open('xb') as log:
 process=subprocess.Popen([str(redis),'--bind','127.0.0.1','--port','56622','--save','','--appendonly','no','--dir',str(base)],env=env,stdout=log,stderr=subprocess.STDOUT)
 try:
  import time
  time.sleep(.5)
  assert process.poll() is None
  env.update(TA03_PG='postgresql://codex_takeover_test@127.0.0.1:56621',TA03_REDIS='redis://127.0.0.1:56622/0',TA03_PORT_A='56631',TA03_PORT_B='56632')
  run('dual-server',[python,repo/'experiments/pr1_integrated/ta03_dual_server.py',base/'dual-server-private'],repo/'server')
 finally:
  if process.poll() is None:process.terminate()
  process.wait(timeout=10)
  run('pg-dual-stop',[pg/'pg_ctl','-D',data,'stop','-m','fast'])
