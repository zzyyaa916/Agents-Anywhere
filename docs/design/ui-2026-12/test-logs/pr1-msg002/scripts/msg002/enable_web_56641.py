"""Enable existing de0 static-Web support; keep product API candidate unchanged."""
import asyncio, base64, datetime, hashlib, json, os, pathlib, re, secrets, signal, subprocess, time
from urllib.parse import urlsplit, parse_qs
import asyncpg, httpx, websockets

base = pathlib.Path(__file__).resolve().parent
root = base.parent
repo = root / 'ui-pr1-final-7865af22'
out = root / 'ui-pr1-final-codex-takeover/docs/design/ui-2026-12/test-logs/pr1-msg002'
private = base / 'private'
private.mkdir(mode=0o700, exist_ok=True)
private.chmod(0o700)
statefile = root / '.ui-pr1-takeover-tools/windows-link-private/state.json'
state = json.loads(statefile.read_text())
env = json.loads(pathlib.Path(state['candidateEnvironment']).read_text())
static = repo / 'web-next/out'
assert (static / 'index.html').is_file() and (static / 'login/index.html').is_file()
assert state['sourceHEAD'] == subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip() == 'de0ef02561665293c13890ffd17f64f80a16aeb4'
python = root / '.ui-pr0-tools/venv/bin/python'
pg = pathlib.Path('/tmp/aa280-verify.xuusHF/pkg/usr/lib/postgresql/18/bin')
sock = '/var/lib/ai-agents/codex/pr1-winlink-sockets'
db = 'aa_pr1_windows_link_test'
checks = []

def record(name, ok, **details):
    checks.append(dict(check=name, ok=bool(ok), **details))
    print(('PASS ' if ok else 'FAIL ') + name, json.dumps(details), flush=True)

async def query(sql, database=db):
    conn = await asyncpg.connect(user='codex_takeover_test', host=sock, port=56621, database=database)
    try:
        return [dict(x) for x in await conn.fetch(sql)]
    finally:
        await conn.close()

def q(sql, database=db):
    return asyncio.run(query(sql, database))

def fingerprints(database):
    return {x['tablename']: q('SELECT count(*) n,md5(coalesce(string_agg(row_to_json(t)::text,\'\' ORDER BY row_to_json(t)::text),\'\')) digest FROM "' + x['tablename'] + '" t', database)[0]
            for x in q("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename", database)}

def command(label, args):
    with (out / (label + '.log')).open('xb') as f:
        p = subprocess.run(list(map(str, args)), env=env, stdout=f, stderr=subprocess.STDOUT)
    record(label, p.returncode == 0, exitCode=p.returncode, command=list(map(str, args)),
           SHA256=hashlib.sha256((out / (label + '.log')).read_bytes()).hexdigest())
    assert p.returncode == 0

# Preserve all previous incident logs/state, without publishing secrets.
for name, source in [('before-web-state.json', statefile), ('before-web-server.log', pathlib.Path(state['candidateLog']))]:
    target = private / name
    target.write_bytes(source.read_bytes())
    target.chmod(0o600)
pid = state['serverPid']
assert pathlib.Path('/proc', str(pid)).stat().st_uid == os.getuid()
assert pathlib.Path('/proc', str(pid), 'cwd').resolve() == repo / 'server'
os.kill(pid, signal.SIGTERM)
for _ in range(120):
    if not pathlib.Path('/proc', str(pid)).exists():
        break
    time.sleep(.25)
else:
    raise RuntimeError('owned Server did not stop normally; no forced kill; preserved scene')
before = fingerprints(db)
dump = private / 'before-static-web.dump'
args = ['-h', sock, '-p', '56621', '-U', 'codex_takeover_test']
command('web-env-pg-backup', [pg / 'pg_dump', *args, '-Fc', '-f', dump, db])
dump.chmod(0o600)
restore = 'aa_pr1_web_restore_' + secrets.token_hex(4) + '_test'
q('CREATE DATABASE ' + restore, 'postgres')
command('web-env-pg-restore', [pg / 'pg_restore', *args, '--exit-on-error', '--no-owner', '--no-privileges', '-d', restore, dump])
record('pre-Web backup restores exact table fingerprints', before == fingerprints(restore), tables=len(before),
       backupSHA256=hashlib.sha256(dump.read_bytes()).hexdigest(), restoreDatabase=restore)
env.update(AGENT_SERVER_STATIC_DIR=str(static), TZ='Asia/Shanghai')
envfile = private / 'de0-static-env.private.json'
envfile.write_text(json.dumps(env))
envfile.chmod(0o600)
logpath = private / 'de0-static-server.private.log'
with logpath.open('xb') as log:
    process = subprocess.Popen([str(python), '-m', 'uvicorn', 'agent_server.app:create_app', '--factory',
        '--host', '127.0.0.1', '--port', '56641', '--no-access-log'], env=env, cwd=repo / 'server',
        stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
logpath.chmod(0o600)
state.update(serverPid=process.pid, candidateEnvironment=str(envfile), candidateLog=str(logpath), staticDir=str(static))
statefile.write_text(json.dumps(state, indent=2) + '\n')
creds = json.loads((root / '.ui-pr1-takeover-tools/windows-dsh-handoff/test-server-account.json').read_text())
url = 'http://127.0.0.1:56641'
with httpx.Client(base_url=url, timeout=15) as client:
    for _ in range(120):
        if process.poll() is not None:
            raise RuntimeError('de0 Web-enabled Server exited; private log retained')
        try:
            if client.get('/api/v2/auth/config').status_code == 200:
                break
        except httpx.HTTPError:
            pass
        time.sleep(.25)
    else:
        raise RuntimeError('business startup timeout')
    for path in ['/', '/login', '/app', '/dashboard']:
        response = client.get(path)
        record('complete exported Web ' + path, response.status_code == 200 and 'text/html' in response.headers.get('content-type', ''),
               status=response.status_code, SHA256=hashlib.sha256(response.content).hexdigest())
    html = client.get('/').text
    assets = sorted(set(re.findall(r'(?:src|href)="(/_next/[^"?]+)', html)))
    asset_results = []
    for path in assets:
        response = client.get(path)
        asset_results.append(dict(path=path, status=response.status_code, SHA256=hashlib.sha256(response.content).hexdigest()))
    record('real exported root JS/CSS assets reachable', bool(assets) and all(x['status'] == 200 for x in asset_results), assets=asset_results)
    r = client.post('/api/v2/auth/login', json={k: creds[k] for k in ['email', 'password']})
    record('test account login', r.status_code == 200, status=r.status_code)
    r.raise_for_status()
    client.headers['Authorization'] = 'Bearer ' + r.json()['accessToken']
    statuses = {path: client.get('/api/v2' + path).status_code for path in [
        '/auth/me', '/sessions/list', '/sessions/sess_CTp8ST1Rev_QQw/meta',
        '/sessions/sess_CTp8ST1Rev_QQw/timeline', '/sessions/sess_CTp8ST1Rev_QQw/runtime/state',
        '/connectors/conn_W1gXLGX1J_7A4A/runtimes', '/task-groups/board']}
    record('API business interfaces remain available', all(x == 200 for x in statuses.values()), statuses=statuses)
    for client_id in ['agents-anywhere-fork-desktop', 'agents-anywhere-desktop']:
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        redirect = client_id + '://oauth/callback'
        response = client.post('/api/v2/oauth/authorize', json=dict(response_type='code', client_id=client_id,
            redirect_uri=redirect, code_challenge=challenge, code_challenge_method='S256', scope='profile', state=secrets.token_urlsafe(24)))
        record('desktop OAuth authorize ' + client_id, response.status_code == 200, status=response.status_code)
        response.raise_for_status()
        code = parse_qs(urlsplit(response.json()['redirectUrl']).query)['code'][0]
        response = client.post('/api/v2/oauth/token', data=dict(grant_type='authorization_code', code=code,
            client_id=client_id, redirect_uri=redirect, code_verifier=verifier))
        record('desktop OAuth PKCE token exchange ' + client_id, response.status_code == 200, status=response.status_code)
    ticket = client.post('/api/v2/ws-ticket', json={'clientId': 'msg002-Web-proof', 'scope': {'dashboard': True}})
    ticket.raise_for_status()

    async def ws_check():
        async with websockets.connect('ws://127.0.0.1:56641/api/v2/dashboard/ws?ticket=' + ticket.json()['ticket']) as ws:
            return isinstance(json.loads(await asyncio.wait_for(ws.recv(), 10)), dict)
    record('same-port authenticated dashboard WebSocket', asyncio.run(ws_check()))
    summary = []
    for sid in ['sess_CTp8ST1Rev_QQw', 'sess_kaAis-97SV03_g']:
        session = client.get('/api/v2/sessions/' + sid + '/meta').json()['session']
        summary.append({k: session.get(k) for k in ['id', 'status', 'connectorStatus', 'lastActivityAt']})
    record('Windows native completion is not inferred from stored running', True, sessions=summary,
           requirement='Windows Connector reconnect and actual model/desktop verification remain required')
files = [p for p in static.rglob('*') if p.is_file()]
result = dict(sourceHEAD=state['sourceHEAD'], schemaRevision='v2_76', checks=checks,
    serverURL=url, serverPid=process.pid, tunnelTargetUnchanged=True, rootHashRoute='/#/desktop-oauth',
    staticBuildFileCount=len(files), staticBuildTreeSHA256=hashlib.sha256(''.join(
        str(p.relative_to(static)) + ':' + hashlib.sha256(p.read_bytes()).hexdigest() + '\n' for p in sorted(files)).encode()).hexdigest(),
    browserOrWindowsAcceptance=False, TZ='Asia/Shanghai',
    node=subprocess.check_output(['/opt/node24/bin/node', '--version'], text=True).strip(),
    python=subprocess.check_output([str(python), '--version'], text=True).strip())
(out / 'web-environment-de0.json').write_text(json.dumps(result, indent=2) + '\n')
raise SystemExit(0 if all(c['ok'] for c in checks) else 1)
