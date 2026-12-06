import asyncio,datetime,json,os,pathlib,shutil,signal,socket,subprocess,time
base=pathlib.Path(__file__).resolve().parent;repo=base.parent/'ui-pr1-release-defects'
record={'startedAtUTC':datetime.datetime.now(datetime.UTC).isoformat(),'processes':[],'removed':[],'preserved':['other projects and worktrees','/var/tmp/aa-review-997','private raw evidence','specific ACL read-only expired raw captures until independent review']}
for pid,kind in [(3775770,'browser-api-18772'),(3913866,'web-production-18773')]:
 proc=pathlib.Path('/proc')/str(pid)
 if not proc.exists():continue
 cmd=(proc/'cmdline').read_bytes();cwd=(proc/'cwd').resolve()
 assert (kind.startswith('browser-api') and b'uvicorn' in cmd and b'18772' in cmd and cwd==repo) or (kind.startswith('web') and b'next-server' in cmd and cwd==repo/'web-next')
 record['processes'].append({'pid':pid,'kind':kind,'cwd':str(cwd),'signal':'SIGTERM'})
 os.kill(pid,signal.SIGTERM)
for _ in range(100):
 busy=[]
 for port in [18772,18773]:
  with socket.socket() as s:
   s.settimeout(.05)
   if s.connect_ex(('127.0.0.1',port))==0:busy.append(port)
 if not busy:break
 time.sleep(.1)
assert not busy,busy
async def inspect():
 import asyncpg
 c=await asyncpg.connect('postgresql://final_test@127.0.0.1:56445/postgres')
 try:return [dict(r) for r in await c.fetch('SELECT datname FROM pg_database WHERE NOT datistemplate ORDER BY datname')]
 finally:await c.close()
record['databasesBeforeCleanup']=asyncio.run(inspect())
assert {r['datname'] for r in record['databasesBeforeCleanup']}=={'postgres','aa_final_test','aa_final_browser_test','aa_final_migrations_test'}
env={**os.environ,'LD_LIBRARY_PATH':str(base.parent/'.ui-pr0-tools/pg-libs')+':'+str(base.parent/'.ui-pr0-tools/venv/lib/python3.12/site-packages/psycopg_binary.libs')+':/tmp/aa280-verify.xuusHF/pkg/usr/lib/aarch64-linux-gnu'}
cluster=pathlib.Path('/dev/shm/aa-pre-release-final-pg')
pg='/tmp/aa280-verify.xuusHF/pkg/usr/lib/postgresql/18/bin/pg_ctl'
r=subprocess.run([pg,'-D',str(cluster),'-m','fast','-w','stop'],env=env,capture_output=True,text=True,check=True)
record['postgresStop']={'exitCode':r.returncode,'stdout':r.stdout,'stderr':r.stderr}
log=pathlib.Path('/dev/shm/aa-pre-release-final-pg.log')
if log.exists():shutil.copyfile(log,base/'pg-cluster.private.log');(base/'pg-cluster.private.log').chmod(0o600)
paths=[cluster,log,pathlib.Path('/var/tmp/aa-pre-release-final-tests'),pathlib.Path('/var/tmp/aa-pre-release-final-browser-project'),pathlib.Path('/var/tmp/aa-pre-release-final-browser-files'),pathlib.Path('/var/tmp/aa-pre-release-final-browser-credentials.json'),repo/'agent-server-aa_final_browser_test.files',repo/'agent-server-aa_final_test.files',repo/'server/agent-server-aa_final_test.files',repo/'server/agent-server-aa_final_migrations_test.files']
for p in paths:
 if not p.exists():continue
 assert not p.is_symlink(),p
 if p.is_dir():shutil.rmtree(p)
 else:p.unlink()
 record['removed'].append(str(p))
record['ports']={}
for port in [18772,18773,56445]:
 with socket.socket() as s:
  s.settimeout(.1);record['ports'][str(port)]=s.connect_ex(('127.0.0.1',port))==0
assert not any(record['ports'].values())
record['finishedAtUTC']=datetime.datetime.now(datetime.UTC).isoformat()
(repo/'docs/design/ui-2026-12/test-logs/codex-pre-release-final-cleanup.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n')
print('Stopped only owned services; removed only final-round disposable databases/files; ports closed')
