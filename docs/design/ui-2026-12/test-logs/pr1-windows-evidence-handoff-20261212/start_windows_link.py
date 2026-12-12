"""Start only Codex-owned isolated services for DSH's API-only SSH tunnel.
No production data, no model login, no regression suite. Secrets stay outside git.
"""
import asyncio, json, os, pathlib, secrets, socket, subprocess, time
import asyncpg, httpx, redis
base=pathlib.Path(__file__).resolve().parent;root=base.parent
repo=root/'ui-pr1-final-codex-takeover';python=root/'.ui-pr0-tools/venv/bin/python'
private=base/'windows-link-private';private.mkdir(mode=0o700,exist_ok=True);private.chmod(0o700)
share=base/'windows-dsh-handoff';share.mkdir(mode=0o700,exist_ok=True)
# ACL only on these newly created handoff artifacts, never on accounts/old evidence.
subprocess.run(['setfacl','-b',str(share)],check=True)
subprocess.run(['setfacl','-m','u:ai-dsh:r-x',str(share)],check=True)
sockets=pathlib.Path('/var/lib/ai-agents/codex/pr1-winlink-sockets');sockets.mkdir(mode=0o700,exist_ok=True)
pg=pathlib.Path('/tmp/aa280-verify.xuusHF/pkg/usr/lib/postgresql/18/bin');data=base/'pg';port=56621;server_port=56641
libs=str(base/'redis-deps/usr/lib/aarch64-linux-gnu')+':'+str(root/'.ui-pr0-tools/pg-libs')+':'+str(root/'.ui-pr0-tools/venv/lib/python3.12/site-packages/psycopg_binary.libs')+':/tmp/aa280-verify.xuusHF/pkg/usr/lib/aarch64-linux-gnu'
env=dict(os.environ,PATH='/opt/node24/bin:/usr/local/bin:/usr/bin:/bin',TZ='Asia/Shanghai',LD_LIBRARY_PATH=libs,PYTHONPATH=str(repo/'server')+':'+str(repo/'connector'),TMPDIR=str(private))
env.pop('AGENT_SERVER_TEST_DB_URL',None);env.pop('AGENT_SERVER_INSECURE_DEV_SECRET',None)
assert not (data/'postmaster.pid').exists(),'Existing PG is running: do not touch it'
with socket.socket() as s:s.bind(('127.0.0.1',server_port))
def run(args):
 with (private/'startup.private.log').open('ab') as f:subprocess.run(list(map(str,args)),env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
run([pg/'pg_ctl','-D',data,'-l',private/'postgres.private.log','-o',f"-h '' -p {port} -k {sockets} -c timezone=Asia/Shanghai -c shared_buffers=16MB",'start'])
children=[]
try:
 async def create():
  c=await asyncpg.connect(user='codex_takeover_test',host=str(sockets),port=port,database='postgres')
  try:
   if not await c.fetchval("select 1 from pg_database where datname='aa_pr1_windows_link_test'"):
    await c.execute('CREATE DATABASE aa_pr1_windows_link_test')
  finally:await c.close()
 asyncio.run(create())
 sock=sockets/'redis.sock'
 redislog=(private/'redis.private.log').open('ab')
 rp=subprocess.Popen(['/tmp/aa280-verify.xuusHF/pkg/usr/bin/redis-server','--port','0','--unixsocket',str(sock),'--unixsocketperm','700','--save','','--appendonly','no','--dir',str(private)],env=env,stdout=redislog,stderr=subprocess.STDOUT,start_new_session=True);children.append(rp)
 red=redis.Redis(unix_socket_path=str(sock),decode_responses=True)
 for _ in range(60):
  try:
   if red.ping():break
  except redis.RedisError:time.sleep(.1)
 else:raise RuntimeError('Own Redis failed readiness')
 env.update(AGENT_SERVER_DB_URL=f'postgresql+asyncpg://codex_takeover_test@/aa_pr1_windows_link_test?host={sockets}&port={port}',AGENT_SERVER_REDIS_URL=f'unix://{sock}?db=0',AGENT_SERVER_REDIS_PREFIX='pr1-windows-dsh-link',AGENT_SERVER_SECRET=secrets.token_hex(32),AGENT_SERVER_FILES_LOCAL_ROOT=str(private/'files'),AGENT_SERVER_ACCOUNT_USAGE_POLLING='0',AGENT_SERVER_EVENT_WORKERS='0')
 run([python,'-m','agent_server.infra.db.migrations','upgrade'])
 saved={k:v for k,v in env.items() if k.startswith('AGENT_SERVER_') or k in {'PATH','PYTHONPATH','TZ','LD_LIBRARY_PATH','TMPDIR'}}
 fd=os.open(private/'process-env.private.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'w') as f:json.dump(saved,f)
 log=(private/'server.private.log').open('ab')
 sp=subprocess.Popen([str(python),'-m','uvicorn','agent_server.app:create_app','--factory','--host','127.0.0.1','--port',str(server_port),'--no-access-log'],cwd=repo/'server',env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True);children.append(sp)
 url=f'http://127.0.0.1:{server_port}'
 with httpx.Client(base_url=url+'/api/v2',timeout=10) as c:
  for _ in range(180):
   if sp.poll() is not None:raise RuntimeError('Own Server exited; inspect private log')
   try:
    if c.get('/auth/config').status_code==200:break
   except httpx.HTTPError:pass
   time.sleep(.5)
  else:raise RuntimeError('Own Server readiness timeout')
  raw=red.get('pr1-windows-dsh-link:setup-token');assert raw
  credentials={'serverUrl':url,'email':'dsh-pr1-windows@test.invalid','password':secrets.token_urlsafe(32),'scope':'Dedicated disposable Server API account for DSH; not a Codex/OS credential'}
  p=c.post('/auth/register',json={**{k:credentials[k] for k in ['email','password']},'displayName':'DSH isolated Windows acceptance','setupToken':json.loads(raw)['value']});assert p.status_code==200, p.status_code
  p=c.post('/auth/login',json={k:credentials[k] for k in ['email','password']});assert p.status_code==200,p.status_code
  c.headers['Authorization']='Bearer '+p.json()['accessToken'];assert c.get('/auth/me').status_code==200
  path=share/'test-server-account.json'
  fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
  with os.fdopen(fd,'w') as f:json.dump(credentials,f)
  subprocess.run(['setfacl','-b',str(path)],check=True);subprocess.run(['setfacl','-m','u:ai-dsh:r--',str(path)],check=True)
 state={'serverUrl':url,'sourceHEAD':'175a87ea1213d1a3d9dfd82a5e524c3f2c7df1b9','checkoutHEAD':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'serverPid':sp.pid,'redisPid':rp.pid,'pgData':str(data),'pgSocket':str(sockets),'database':'aa_pr1_windows_link_test','credentialFile':str(path),'owner':'ai-codex','TZ':'Asia/Shanghai','authConfigHTTP':200,'loginHTTP':200,'authMeHTTP':200,'postgresRedis':'private Unix sockets, no TCP listeners','newAccountOnly':True}
 (private/'state.json').write_text(json.dumps(state,indent=2)+'\n')
 print(json.dumps(state,ensure_ascii=False),flush=True)
except BaseException:
 for p in reversed(children):
  if p.poll() is None:p.terminate();p.wait(timeout=15)
 run([pg/'pg_ctl','-D',data,'stop','-m','fast'])
 raise
