"""Authorized isolated candidate update after inherited independent PASS; no product edits."""
import datetime,hashlib,httpx,json,os,pathlib,shutil,signal,subprocess,time
base=pathlib.Path(__file__).resolve().parent;root=base.parent;repo=root/'ui-pr1-msg002'
out=root/'ui-pr1-final-codex-takeover/docs/design/ui-2026-12/test-logs/pr1-final-compat-d852';private=base/'private'
statefile=root/'.ui-pr1-takeover-tools/windows-link-private/state.json';state=json.loads(statefile.read_text())
env=json.loads(pathlib.Path(state['candidateEnvironment']).read_text());head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()
assert head=='d8520cd83d68f2de2b3bcb85659647daa03f9510'
assert not subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=repo,text=True)
for name,source in [('before-update-state.json',statefile),('before-update-server.log',pathlib.Path(state['candidateLog']))]:
    target=private/name;assert not target.exists();shutil.copyfile(source,target);target.chmod(0o600)
pid=state['serverPid'];procpath=pathlib.Path('/proc')/str(pid)
assert procpath.stat().st_uid==os.getuid()
assert (procpath/'cwd').resolve()==root/'ui-pr1-final-7865af22/server'
os.kill(pid,signal.SIGTERM)
for _ in range(120):
    if not procpath.exists():break
    time.sleep(.25)
else:raise RuntimeError('owned stage did not stop normally; scene preserved, no forced kill')
pg='/tmp/aa280-verify.xuusHF/pkg/usr/lib/postgresql/18/bin/pg_dump';dump=private/'before-d852-candidate.dump'
args=[pg,'-h','/var/lib/ai-agents/codex/pr1-winlink-sockets','-p','56621','-U','codex_takeover_test','-Fc','-f',str(dump),'aa_pr1_windows_link_test']
backup=subprocess.run(args,env=env,capture_output=True,text=True);assert backup.returncode==0,'backup failed; private diagnostics only'
dump.chmod(0o600)
env.update(PYTHONPATH=str(repo/'server')+':'+str(repo/'connector'),PATH='/opt/node24/bin:/usr/local/bin:/usr/bin:/bin',TZ='Asia/Shanghai',AGENT_SERVER_STATIC_DIR=str(repo/'web-next/out'))
env.pop('AGENT_SERVER_TEST_DB_URL',None)
envfile=private/'d852-process-env.private.json';envfile.write_text(json.dumps(env));envfile.chmod(0o600)
logpath=private/'d852-server.private.log'
with logpath.open('xb') as log:
    process=subprocess.Popen([str(root/'.ui-pr0-tools/venv/bin/python'),'-m','uvicorn','agent_server.app:create_app','--factory','--host','127.0.0.1','--port','56641','--no-access-log'],cwd=repo/'server',env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
logpath.chmod(0o600)
state.update(serverPid=process.pid,sourceHEAD=head,checkoutHEAD=head,schemaRevision='v2_76',candidateEnvironment=str(envfile),candidateLog=str(logpath),staticDir=str(repo/'web-next/out'))
statefile.write_text(json.dumps(state,indent=2)+'\n')
creds=json.loads((root/'.ui-pr1-takeover-tools/windows-dsh-handoff/test-server-account.json').read_text())
checks=[]
with httpx.Client(base_url='http://127.0.0.1:56641',timeout=15) as client:
    for _ in range(120):
        if process.poll() is not None:raise RuntimeError('candidate exited; private log retained')
        try:
            if client.get('/api/v2/auth/config').status_code==200:break
        except httpx.HTTPError:pass
        time.sleep(.25)
    else:raise RuntimeError('candidate business startup timeout')
    for path in ['/','/login','/app','/dashboard','/api/v2/health','/api/v2/auth/config']:
        r=client.get(path);checks.append({'path':path,'status':r.status_code,'contentType':r.headers.get('content-type')})
    r=client.post('/api/v2/auth/login',json={k:creds[k] for k in ['email','password']});checks.append({'path':'POST auth/login','status':r.status_code});r.raise_for_status()
    client.headers['Authorization']='Bearer '+r.json()['accessToken']
    for path in ['/auth/me','/sessions/list','/sessions/sess_CTp8ST1Rev_QQw/meta','/sessions/sess_CTp8ST1Rev_QQw/timeline','/sessions/sess_CTp8ST1Rev_QQw/runtime/state','/connectors/conn_W1gXLGX1J_7A4A/runtimes','/task-groups/board']:
        r=client.get('/api/v2'+path);checks.append({'path':path,'status':r.status_code})
    connector=client.get('/api/v2/connectors/conn_W1gXLGX1J_7A4A').json()
result=dict(HEAD=head,serverPID=process.pid,staticBuildHEAD=head,UTC=datetime.datetime.now(datetime.UTC).isoformat(),checks=checks,
    database='aa_pr1_windows_link_test',backupSHA256=hashlib.sha256(dump.read_bytes()).hexdigest(),backupCommand=args,backupExitCode=backup.returncode,
    connectorVersion='Windows exact commit not yet supplied; do not infer from online or runtime status',
    node=subprocess.check_output(['/opt/node24/bin/node','--version'],text=True).strip(),python=subprocess.check_output([str(root/'.ui-pr0-tools/venv/bin/python'),'--version'],text=True).strip(),TZ='Asia/Shanghai',modelExecution=False)
(out/'candidate-update.json').write_text(json.dumps(result,indent=2)+'\n')
assert all(c['status']==200 for c in checks)
print('PASS isolated56641 Server and Web now d852; business interfaces200; no model/Windows compatibility conclusion',flush=True)
