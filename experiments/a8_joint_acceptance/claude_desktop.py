"""Joint executor 'desktop' (categories desktop, owner_follower, websocket, goal). Author: Claude Code.

Runs only in the Windows joint window, inside the runner's isolated profile
(HOME/USERPROFILE/CODEX_HOME under the profile; official login already done by
the runner). Everything is real and owned by this executor:

- an owned Connector (this checkout) connected to the isolated test Server via
  the operator's SSH tunnel (AA_JOINT_SERVER_URL must be loopback);
- the official Codex desktop launched as an owned process in the profile
  workspace (AA_JOINT_DESKTOP_EXE), so it uses the same isolated CODEX_HOME;
- the AA-authorised session is this executor acting through the Server API with
  the dedicated test account (AA_JOINT_SERVER_CREDENTIALS, a JSON file outside
  the repository; never printed or written to evidence).

PASS needs directly observed facts; an operator pressing Enter is never a PASS:
  desktop        a desktop-started thread is imported by the owned Connector and
                 its turn finishes, while the IPC follower sees the desktop as owner
  owner_follower a Server-sent message runs in that desktop-owned thread (owner
                 unchanged, follower revision advanced, Server turn finished)
  goal           a Server Goal on that thread reaches a terminal outcome
  websocket      the native WebSocket compatibility suite passes against the
                 official binary on this host (synthetic model, real client)
Execution-account identity is recorded as NOT provable (A-7/A-8 plan 1).
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
if str(REPO / 'connector') not in sys.path:
    sys.path.insert(1, str(REPO / 'connector'))

CATEGORIES = ('desktop', 'owner_follower', 'websocket', 'goal')
LOOPBACK = re.compile(r'http://(127\.0\.0\.1|\[::1\]):[0-9]{2,5}\Z')
STATE = 'joint-session.json'  # in the profile; deleted by the faults driver's cleanup
TURN_LIMIT = 600


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Evidence:
    """Write-once evidence files next to the receipt; returns relative names."""

    def __init__(self, root):
        self.root = Path(root)

    def write(self, name, data):
        path = self.root / name
        with path.open('x', encoding='utf-8', newline='\n') as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False, default=str)
            stream.write('\n')
        return name


def config():
    url = os.environ.get('AA_JOINT_SERVER_URL', '')
    if not LOOPBACK.fullmatch(url):
        raise ValueError('AA_JOINT_SERVER_URL must be the loopback end of the SSH tunnel')
    credentials = Path(os.environ.get('AA_JOINT_SERVER_CREDENTIALS', ''))
    if not credentials.is_absolute() or not credentials.is_file() or credentials.resolve().is_relative_to(REPO):
        raise ValueError('AA_JOINT_SERVER_CREDENTIALS must be an absolute file outside the checkout')
    desktop = Path(os.environ.get('AA_JOINT_DESKTOP_EXE', ''))
    if not desktop.is_absolute() or not desktop.is_file():
        raise ValueError('AA_JOINT_DESKTOP_EXE must be the official desktop executable')
    native = shutil.which('codex', path=os.environ.get('PATH'))
    if native is None:
        raise ValueError('official codex.exe not on the isolated PATH')
    return url, credentials, desktop, Path(native).resolve()


class Server:
    """Minimal client for the isolated test Server; the token never leaves memory."""

    def __init__(self, url, credentials):
        import httpx

        self.http = httpx.Client(base_url=url + '/api/v2', timeout=30)
        data = json.loads(Path(credentials).read_text(encoding='utf-8'))
        response = self.http.post('/auth/login', json={'email': data['email'], 'password': data['password']})
        response.raise_for_status()
        self.http.headers['Authorization'] = 'Bearer ' + response.json()['accessToken']

    def get(self, path, **params):
        response = self.http.get(path, params=params)
        response.raise_for_status()
        return response.json()

    def post(self, path, body=None):
        response = self.http.post(path, json=body)
        response.raise_for_status()
        return response.json() if response.content else {}

    def session(self, sid):
        return self.get(f'/sessions/{sid}/meta')['session']

    def timeline_counts(self, sid):
        items = self.get(f'/sessions/{sid}/timeline', limit=500).get('items', [])
        kinds = {}
        for item in items:  # kinds only; never message text
            kind = f"{item.get('type') or 'unknown'}:{item.get('role') or '-'}"
            kinds[kind] = kinds.get(kind, 0) + 1
        return len(items), kinds


def load_state(profile):
    path = profile / STATE
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else None


def save_state(profile, state):
    path = profile / STATE
    path.write_text(json.dumps(state, indent=2), encoding='utf-8')
    if os.name != 'nt':
        path.chmod(0o600)


def ensure_connector(server, profile, url, run_id):
    """Create (once) the test device and write the Connector's private config in the profile."""
    state = load_state(profile)
    if state is None:
        created = server.post('/connectors', {'name': 'joint-' + run_id[:40]})
        state = {'serverUrl': url, 'connectorId': created['connector']['id'], 'runId': run_id}
        token = created['connectorToken']
        config_path = profile / 'connector' / 'connector.json'
        config_path.parent.mkdir(exist_ok=True)
        subprocess.run([sys.executable, '-m', 'connector.cli', 'configure', '--config', str(config_path),
                        '--server-url', url, '--connector-id', state['connectorId'], '--connector-token', token],
                       cwd=REPO / 'connector', env=dict(os.environ), check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        state['connectorConfig'] = str(config_path)
        save_state(profile, state)
    return state


def start_connector(state, log):
    from experiments.a8_joint_acceptance.owned_process import OwnedCommand

    env = dict(os.environ, PYTHONPATH=str(REPO / 'connector'))
    return OwnedCommand([sys.executable, '-m', 'connector.cli', 'start', '--config', state['connectorConfig']],
                        cwd=REPO / 'connector', env=env, stdout=log, stderr=subprocess.STDOUT)


def wait_online(server, connector_id, limit=90):
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        if server.get(f'/connectors/{connector_id}')['connector'].get('status') == 'online':
            return True
        time.sleep(2)
    return False


# ---- Official desktop identity (Appx package -> signed block map -> launched image) ----
# Pinned from the confirmed official installation (PS1 checks the same version).
EXPECTED_PACKAGE = {'Name': 'OpenAI.Codex', 'PublisherId': '2p2nqsd0c76g0'}
EXPECTED_VERSION = os.environ.get('AA_JOINT_DESKTOP_VERSION', '26.1201.5006.0')
TRUSTED_SIGNATURE_KINDS = frozenset({'Store'})
BLOCK = 64 * 1024


class DesktopIdentityError(ValueError):
    """The executable cannot be tied to the verified official package."""


def publisher_id(publisher):
    """Windows PublisherId: Crockford base32 of the first 64 bits of SHA-256(UTF-16LE DN)."""
    digest = hashlib.sha256(publisher.encode('utf-16-le')).digest()[:8]
    bits = ''.join(f'{b:08b}' for b in digest) + '0'
    alphabet = '0123456789abcdefghjkmnpqrstvwxyz'
    return ''.join(alphabet[int(bits[i:i + 5], 2)] for i in range(0, 65, 5))


def check_package(package, expected_version=None):
    """package: Get-AppxPackage fields. Returns the install location or raises."""
    expected_version = expected_version or EXPECTED_VERSION
    if not isinstance(package, dict):
        raise DesktopIdentityError('official package not installed for this account')
    for key, value in EXPECTED_PACKAGE.items():
        if package.get(key) != value:
            raise DesktopIdentityError(f'package {key} mismatch')
    if str(package.get('Version')) != expected_version:
        raise DesktopIdentityError('package version mismatch')
    publisher = package.get('Publisher')
    if not isinstance(publisher, str) or publisher_id(publisher) != EXPECTED_PACKAGE['PublisherId']:
        raise DesktopIdentityError('publisher does not derive the pinned PublisherId')
    if package.get('SignatureKind') not in TRUSTED_SIGNATURE_KINDS:
        raise DesktopIdentityError('package signature kind is not trusted')
    if package.get('Status') not in ('Ok', 0):
        raise DesktopIdentityError('package status is not Ok')
    location = package.get('InstallLocation')
    if not isinstance(location, str) or not location:
        raise DesktopIdentityError('install location missing')
    return Path(location)


# The official package declares several Application entries (main client, extension
# host, command runner); only the verified main client may be launched as "the desktop".
MAIN_EXECUTABLE = os.environ.get('AA_JOINT_DESKTOP_MAIN', 'app/ChatGPT.exe')


def manifest_applications(manifest_xml):
    """All (Id, Executable) Application entries; Executable normalised to '/' separators."""
    import xml.etree.ElementTree as ET

    root = ET.fromstring(manifest_xml)
    return [(node.get('Id'), node.get('Executable').replace('\\', '/'))
            for node in root.iter() if node.tag.endswith('}Application') and node.get('Executable')]


def main_application_entry(manifest_xml, relative):
    """The Application entry that is exactly this executable AND the pinned main program.

    Never "the first" entry: no match, several matches, or a match on a non-main
    entry (extension host, command runner, ...) all fail."""
    entries = manifest_applications(manifest_xml)
    matches = [(app_id, exe) for app_id, exe in entries if exe.casefold() == relative.casefold()]
    if not matches:
        raise DesktopIdentityError('executable is not a package application entry')
    if len(matches) > 1:
        raise DesktopIdentityError('executable matches more than one application entry')
    app_id, exe = matches[0]
    if exe.casefold() != MAIN_EXECUTABLE.casefold():
        raise DesktopIdentityError('executable is a package application entry but not the main desktop program')
    mains = [e for _i, e in entries if e.casefold() == MAIN_EXECUTABLE.casefold()]
    if len(mains) != 1:
        raise DesktopIdentityError('package does not declare exactly one main desktop program')
    return {'applicationId': app_id, 'executable': exe, 'declaredApplications': [i for i, _e in entries]}


def blockmap_entry(blockmap_xml, relative):
    import base64
    import xml.etree.ElementTree as ET

    wanted = relative.replace('/', '\\').casefold()
    for node in ET.fromstring(blockmap_xml).iter():
        if node.tag.endswith('}File') and node.get('Name', '').casefold() == wanted:
            hashes = [base64.b64decode(block.get('Hash')) for block in node if block.tag.endswith('}Block')]
            return int(node.get('Size')), hashes
    raise DesktopIdentityError('executable not covered by the signed block map')


def file_matches_blockmap(path, size, hashes):
    """Every 64 KiB block must match the package's signed block map (replaced file -> False)."""
    path = Path(path)
    if path.stat().st_size != size or len(hashes) != -(-size // BLOCK):
        return False
    with path.open('rb') as stream:
        return all(hashlib.sha256(stream.read(BLOCK)).digest() == expected for expected in hashes)


def verify_desktop_identity(package, manifest_xml, blockmap_xml, desktop_exe, signature=None):
    """Pure check, testable off Windows. Returns the evidence dict or raises DesktopIdentityError."""
    location = check_package(package).resolve()
    exe = Path(desktop_exe).resolve()
    if not exe.is_relative_to(location):
        raise DesktopIdentityError('executable is outside the official install location')
    relative = exe.relative_to(location).as_posix()
    entry = main_application_entry(manifest_xml, relative)
    size, hashes = blockmap_entry(blockmap_xml, relative)
    if not file_matches_blockmap(exe, size, hashes):
        raise DesktopIdentityError('executable bytes differ from the signed block map')
    if signature is not None and signature.get('Status') not in ('Valid', 'NotSigned'):
        raise DesktopIdentityError('Authenticode signature present but not valid')
    return {'package': {key: package.get(key) for key in ('Name', 'Version', 'Publisher', 'PublisherId',
                                                           'SignatureKind', 'Status', 'PackageFullName')},
            'installLocation': str(location), 'executable': str(exe), 'manifestEntry': relative,
            'application': entry,
            'blockMapVerified': True, 'blocks': len(hashes),
            'sha256': hashlib.sha256(exe.read_bytes()).hexdigest(),
            'authenticode': (signature or {}).get('Status', 'not checked')}


def read_windows_identity(desktop_exe):
    """Windows only: query the package and the file signature through PowerShell (no secrets)."""
    script = ("$p = Get-AppxPackage -Name 'OpenAI.Codex' | Select-Object -First 1; "
              "$s = Get-AuthenticodeSignature -LiteralPath $env:AA_IDENTITY_EXE; "
              "@{package = if ($p) { @{Name=$p.Name; Version=$p.Version.ToString(); Publisher=$p.Publisher; "
              "PublisherId=$p.PublisherId; SignatureKind=$p.SignatureKind.ToString(); Status=$p.Status.ToString(); "
              "InstallLocation=$p.InstallLocation; PackageFullName=$p.PackageFullName} } else { $null }; "
              "signature = @{Status=$s.Status.ToString(); Signer=if ($s.SignerCertificate) {$s.SignerCertificate.Subject} else {$null}}} "
              "| ConvertTo-Json -Depth 4 -Compress")
    output = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                            capture_output=True, text=True, timeout=60, check=False,
                            env=dict(os.environ, AA_IDENTITY_EXE=str(desktop_exe)))
    if output.returncode:
        raise DesktopIdentityError('package query failed')
    data = json.loads(output.stdout)
    package = data.get('package')
    if not package:
        raise DesktopIdentityError('official package not installed for this account')
    location = Path(package['InstallLocation'])
    return (package, (location / 'AppxManifest.xml').read_bytes(), (location / 'AppxBlockMap.xml').read_bytes(),
            data.get('signature'))


class DesktopIsolationBlocked(RuntimeError):
    """Safe isolation from the user's everyday Codex cannot be established; nothing was touched."""


IPC_PIPE = r'\\.\pipe\codex-ipc'


def running_package_processes(location, processes=None):
    """PIDs of any process whose image lives in the official install location (daily or not)."""
    import psutil

    location = Path(location).resolve()
    found = []
    for process in processes if processes is not None else psutil.process_iter(['pid', 'exe']):
        try:
            exe = process.info.get('exe') if hasattr(process, 'info') else process.get('exe')
            pid = process.info.get('pid') if hasattr(process, 'info') else process.get('pid')
            if exe and Path(exe).resolve().is_relative_to(location):
                found.append(pid)
        except (OSError, ValueError, psutil.Error):
            continue
    return found


def isolation_preflight(location, processes=None, pipe_exists=None):
    """Before launch: the user's everyday desktop/CLI must not be running and no Codex IPC
    router may exist, otherwise the test instance would share them. Never kills anything."""
    busy = running_package_processes(location, processes)
    if busy:
        raise DesktopIsolationBlocked(f'official Codex processes already running ({len(busy)}); '
                                      'close the everyday Codex yourself or authorise; nothing was terminated')
    if (pipe_exists if pipe_exists is not None else os.path.exists(IPC_PIPE)):
        raise DesktopIsolationBlocked('a Codex IPC router already exists for this account; refusing to share it')


def launched_codex_home(pid, expected_home, read_environ=None):
    """The launched instance must actually use the isolated CODEX_HOME (not the daily profile)."""
    import psutil

    try:
        environ = read_environ(pid) if read_environ else psutil.Process(pid).environ()
    except (psutil.Error, OSError) as error:
        raise DesktopIsolationBlocked('cannot confirm the launched desktop uses the isolated profile') from error
    actual = environ.get('CODEX_HOME')
    if not actual or Path(actual).resolve() != Path(expected_home).resolve():
        raise DesktopIsolationBlocked('launched desktop is not using the isolated CODEX_HOME')
    return actual


def start_desktop(desktop, profile, native, evidence=None):
    """Verify the official package identity, launch it, and bind the launched image to it."""
    from experiments.a8_joint_acceptance.desktop_observation import (
        ProcessIdentity,
        owned_host_candidates,
    )
    from experiments.a8_joint_acceptance.owned_process import OwnedCommand

    package, manifest, blockmap, signature = read_windows_identity(desktop)
    identity = verify_desktop_identity(package, manifest, blockmap, desktop, signature)
    isolation_preflight(identity['installLocation'])
    if not Path(native).resolve().is_relative_to(Path(identity['installLocation'])):
        raise DesktopIdentityError('native codex.exe is not part of the verified package')
    command = OwnedCommand([identity['executable']], cwd=profile / 'workspace', env=dict(os.environ),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    root = ProcessIdentity.read(command.process.pid)
    # The running image must be the verified file, and the file must still be unchanged.
    if Path(root.executable) != Path(identity['executable']) or \
            hashlib.sha256(Path(identity['executable']).read_bytes()).hexdigest() != identity['sha256']:
        command.terminate_tree()
        raise DesktopIdentityError('launched process is not the verified official executable')
    try:
        time.sleep(5)  # bounded settle: a single-instance hand-off makes our process exit
        if not root.current():
            raise DesktopIsolationBlocked('launch was handed to another (everyday) instance')
        identity['codexHome'] = launched_codex_home(root.pid, os.environ['CODEX_HOME'])
    except DesktopIsolationBlocked:
        command.terminate_tree()  # only our own launcher tree
        raise
    identity['launched'] = root.public()
    if evidence is not None:
        evidence.write(f'desktop-identity-{root.pid}.json', identity)
    deadline = time.monotonic() + 120
    hosts = []
    while time.monotonic() < deadline and not hosts:
        time.sleep(3)
        hosts = owned_host_candidates(root, native, profile)
    return command, root, hosts


def wait_turn(server, sid, before, limit=TURN_LIMIT, *, require_running=True):
    """A turn finished: the session (ran and) returned to a non-running state with new items.

    require_running=False only for a desktop turn that may already have ended
    before the Connector imported the thread; then a user and an assistant item
    must both be present."""
    deadline = time.monotonic() + limit
    seen_running = not require_running
    while time.monotonic() < deadline:
        status = server.session(sid).get('status')
        seen_running = seen_running or status == 'running'
        count, kinds = server.timeline_counts(sid)
        complete = require_running or (kinds.get('message:user', 0) and kinds.get('message:assistant', 0))
        if seen_running and complete and status not in {'running', 'starting', 'waiting'} and count > before:
            return {'status': status, 'items': count, 'kinds': kinds, 'sawRunning': require_running}
        time.sleep(3)
    return None


async def follow(thread_id, duration_s, samples):
    """Attach as IPC follower (never a router) and sample owner/revision."""
    from connector.runtimes.codex.ipc.client import CodexIpcClient
    from connector.runtimes.codex.ipc.follower import ThreadFollower

    client = CodexIpcClient(codex_home=Path(os.environ['CODEX_HOME']), allow_router=False)
    follower = ThreadFollower(client)
    follower.attach()
    try:
        await client.start()
        await client.wait_until_initialized(timeout=10)
        await follower.follow(thread_id)
        end = time.monotonic() + duration_s
        while time.monotonic() < end:
            thread = follower.get(thread_id)
            if thread is not None:
                samples.append({'t': time.monotonic(), 'status': thread.status,
                                'owner': thread.owner_client_id, 'revision': thread.revision})
            await asyncio.sleep(2)
    finally:
        follower.detach()
        await asyncio.wait_for(client.stop(), 10)


def session_ids(server):
    return {item['id'] for item in server.get('/sessions').get('sessions', [])}


def find_desktop_session(server, connector_id, known, limit=300):
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        for item in server.get('/sessions').get('sessions', []):
            if (item['id'] not in known and item.get('connectorId') == connector_id
                    and item.get('runtime') == 'codex' and item.get('externalSessionId')):
                return item
        time.sleep(3)
    return None


def websocket_suite(evidence, native):
    out = evidence.root / 'desktop-websocket.log'
    env = dict(os.environ, AA_BRIDGE_NATIVE_BINARY=str(native), PYTHONPATH=f'{REPO}{os.pathsep}{REPO / "connector"}')
    with out.open('xb') as stream:
        code = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', '-rs',
                               'experiments/a8_local_bridge/test_websocket.py'],
                              cwd=REPO, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=900, check=False).returncode
    text = out.read_text(errors='replace')
    skipped = bool(re.search(r'\bskipped\b', text))
    return code == 0 and not skipped, {'exitCode': code, 'skipped': skipped, 'sha256': digest(out)}, out.name


def result(status, evidence_files, **fields):
    return {'status': status, 'provenance': 'real' if status == 'PASS' else 'unproved',
            'platform': 'Windows' if os.name == 'nt' else sys.platform, 'evidence': evidence_files, **fields}


def run(profile, receipt, run_id):
    evidence = Evidence(receipt.parent)
    results = {key: result('FAIL', [], reason='not reached') for key in CATEGORIES}
    owned = []
    try:
        if os.name != 'nt':
            raise RuntimeError('the desktop driver runs only in the Windows joint window')
        url, credentials, desktop, native = config()
        server = Server(url, credentials)
        state = ensure_connector(server, profile, url, run_id)
        connector_log = (receipt.parent / 'desktop-connector.log').open('xb')
        owned.append(start_connector(state, connector_log))
        if not wait_online(server, state['connectorId']):
            raise RuntimeError('owned Connector did not come online on the test Server')
        known = session_ids(server)
        desktop_cmd, _root, hosts = start_desktop(desktop, profile, native, evidence)
        owned.append(desktop_cmd)
        if not hosts:
            raise RuntimeError('official desktop did not start its native host inside the owned profile')

        print('【桌面】请在刚打开的官方桌面中新建对话，在测试工作区发送：只回复 DESKTOP-OK。'
              '本执行器会自动检测，无需回车确认。', flush=True)
        session = find_desktop_session(server, state['connectorId'], known)
        if session is None:
            raise RuntimeError('no desktop-started thread was imported by the owned Connector')
        sid, thread = session['id'], session['externalSessionId']
        state.update(sessionId=sid, threadId=thread)
        save_state(profile, state)
        samples = []
        first = wait_turn(server, sid, 0, require_running=False)
        asyncio.run(follow(thread, 10, samples))
        owner = next((s['owner'] for s in reversed(samples) if s['status'] == 'following' and s['owner']), None)
        name = evidence.write('desktop-observation.json', {'sessionId': sid, 'threadId': thread, 'turn': first,
                                                           'follower': samples, 'nativeHosts': hosts,
                                                           'executionAccountProved': False})
        results['desktop'] = result('PASS' if first and owner else 'FAIL', [name],
                                    reason=None if first and owner else 'desktop turn or desktop ownership not observed')

        # owner_follower: AA-authorised session -> Server -> owned Connector -> IPC -> desktop owner.
        server.post(f'/sessions/{sid}/takeover')
        before_rev = samples[-1]['revision'] if samples else None
        count, _kinds = server.timeline_counts(sid)
        server.post(f'/sessions/{sid}/runtime/messages', {'content': '只回复 FOLLOWER-OK', 'clientMessageId': str(uuid.uuid4())})
        second = wait_turn(server, sid, count)
        after = []
        asyncio.run(follow(thread, 10, after))
        same_owner = bool(after) and after[-1]['owner'] == owner and after[-1]['status'] == 'following'
        advanced = before_rev is not None and after and isinstance(after[-1]['revision'], int) and after[-1]['revision'] > before_rev
        ok = bool(second) and same_owner and advanced
        name = evidence.write('desktop-owner-follower.json', {'turn': second, 'ownerBefore': owner, 'follower': after,
                                                              'revisionBefore': before_rev})
        results['owner_follower'] = result('PASS' if ok else 'FAIL', [name],
                                           reason=None if ok else 'follower turn not executed by the unchanged desktop owner')

        # goal: Server Goal on the desktop-owned thread reaches an ended outcome.
        goal = server.get(f'/sessions/{sid}/goal')
        operation = str(uuid.uuid4())
        applied = server.post(f'/sessions/{sid}/goal', {'operationId': operation, 'expectedRevision': goal['revision'],
                                                         'action': 'set', 'objective': '回复 GOAL-OK 后即完成目标'})
        ended = None
        deadline = time.monotonic() + TURN_LIMIT
        while time.monotonic() < deadline and ended is None:
            time.sleep(5)
            current = server.get(f'/sessions/{sid}/goal')
            last = current.get('lastOutcome') or {}
            if current.get('goal') is None and last.get('status') in {'complete', 'failed'}:
                ended = last.get('status')
        name = evidence.write('desktop-goal.json', {'request': applied.get('outcome'), 'ended': ended})
        results['goal'] = result('PASS' if ended == 'complete' else 'FAIL', [name],
                                 reason=None if ended == 'complete' else 'goal did not complete')

        ok, detail, log = websocket_suite(evidence, native)
        name = evidence.write('desktop-websocket.json', detail)
        results['websocket'] = result('PASS' if ok else 'FAIL', [name, log],
                                      scope='official native client WebSocket protocol against the local bridge; synthetic model')
    except Exception as error:  # noqa: BLE001 -- evidence boundary; no secret-bearing exception text.
        name = evidence.write('desktop-failure.json', {'failure': type(error).__name__, 'detail': str(error)[:300]})
        status = 'BLOCKED' if isinstance(error, DesktopIsolationBlocked) else 'FAIL'
        for key in CATEGORIES:
            if results[key]['status'] != 'PASS':
                results[key] = result(status, [name], reason='driver stopped: ' + type(error).__name__)
    finally:
        for command in reversed(owned):
            try:
                command.terminate_tree()
            except OSError:
                pass
    payload = {'driver': 'desktop', 'author': 'Claude Code', 'results': results,
               'executionAccountProved': False,
               'executionIdentityNote': 'A-7/A-8 plan 1: no path proves the executing account; automatic credits stay disabled'}
    with receipt.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(payload, stream, indent=2, ensure_ascii=False)
        stream.write('\n')
    return 0 if all(item['status'] == 'PASS' for item in results.values()) else 1


def server_preflight():
    """Real, read-only check of tunnel + test account + Server policy; creates nothing."""
    report = {'login': False}
    try:
        url = os.environ.get('AA_JOINT_SERVER_URL', '')
        credentials = Path(os.environ.get('AA_JOINT_SERVER_CREDENTIALS', ''))
        if not LOOPBACK.fullmatch(url) or not credentials.is_absolute() or credentials.resolve().is_relative_to(REPO):
            raise ValueError('loopback URL and an absolute credential file outside the checkout are required')
        server = Server(url, credentials)
        report.update(login=True,
                      autoConsumeRestriction=server.get('/preferences/ai').get('autoConsumeRestriction'),
                      sessionsListed=isinstance(server.get('/sessions').get('sessions'), list),
                      devices=len(server.get('/connectors').get('connectors', [])))
    except Exception as error:  # noqa: BLE001 -- never echo credential-bearing text
        report['failure'] = type(error).__name__
    ok = report['login'] and report.get('sessionsListed') and report.get('autoConsumeRestriction') == 'execution_identity_unverified'
    print(json.dumps({'serverPreflight': 'PASS' if ok else 'FAIL', **report}))
    return 0 if ok else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', type=Path)
    parser.add_argument('--receipt', type=Path)
    parser.add_argument('--run-id')
    parser.add_argument('--server-preflight', action='store_true')
    args = parser.parse_args()
    if args.server_preflight:
        return server_preflight()
    if not (args.profile and args.receipt and args.run_id):
        parser.error('--profile, --receipt and --run-id are required')
    return run(args.profile.resolve(), args.receipt, args.run_id)


if __name__ == '__main__':
    raise SystemExit(main())
