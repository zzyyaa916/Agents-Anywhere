"""Operator-run acceptance kit: dedicated official profile, no credential reads or product wiring."""
import argparse
import asyncio
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import time
from pathlib import Path

from experiments.a8_local_bridge.bridge import MODEL_ORIGIN, LocalBridge
from experiments.a8_local_bridge.native import Native
from experiments.a8_local_bridge.support import serve
from experiments.a8_local_bridge.websocket import install_websocket

MARKER = 'aa-a8-acceptance-v1'
REPO = Path(__file__).resolve().parents[2]


def isolated_env(root, binary):
    env = {'HOME': str(root / 'home'), 'USERPROFILE': str(root / 'home'),
           'CODEX_HOME': str(root / 'codex'), 'TZ': 'Asia/Shanghai',
           'PATH': str(binary.parent) + os.pathsep + os.defpath, 'PYTHONUTF8': '1'}
    if os.name == 'nt':
        system = os.environ['SystemRoot']
        env.update(SystemRoot=system, WINDIR=system, TEMP=str(root / 'home'), TMP=str(root / 'home'),
                   LOCALAPPDATA=str(root / 'home/AppData/Local'), APPDATA=str(root / 'home/AppData/Roaming'))
        env['PATH'] += os.pathsep + str(Path(system) / 'System32')
    for helper, variable in [('codex-exec-server', 'CODEX_EXEC_SERVER_PATH'),
                             ('codex-code-mode-host', 'CODEX_CODE_MODE_HOST_PATH')]:
        path = binary.with_name(helper + ('.exe' if os.name == 'nt' else ''))
        if path.is_file():
            env[variable] = str(path)
    return env


def load_root(root):
    root = root.resolve()
    data = json.loads((root / 'acceptance.json').read_text())
    if data.get('marker') != MARKER:
        raise ValueError('not an isolated acceptance directory')
    binary = Path(data['binary']).resolve()
    if hashlib.sha256(binary.read_bytes()).hexdigest() != data['binarySHA256']:
        raise ValueError('official binary changed; prepare a new acceptance directory')
    return root, binary


def prepare(root, binary):
    binary = binary.resolve(strict=True)
    if binary.suffix.lower() in {'.cmd', '.bat', '.ps1'}:
        raise ValueError('select the official native executable, not a shell wrapper')
    version = subprocess.check_output([str(binary), '--version'], text=True, timeout=10).strip()
    if not re.fullmatch(r'codex-cli \d+\.\d+\.\d+(?:[-+][\w.]+)?', version):
        raise ValueError('unexpected official CLI version output')
    root.mkdir(parents=True, exist_ok=False)  # Never adopt or modify a daily profile.
    for name in ('home', 'codex', 'workspace', 'evidence'):
        (root / name).mkdir()
    data = {'marker': MARKER, 'binary': str(binary), 'binarySHA256': hashlib.sha256(binary.read_bytes()).hexdigest(),
            'nativeVersion': version, 'system': platform.system(), 'release': platform.release(),
            'architecture': platform.machine(), 'python': platform.python_version(),
            'scope': 'isolated official profile; no existing settings, production connector or reset credits'}
    (root / 'acceptance.json').write_text(json.dumps(data, indent=2) + '\n')
    return data


class LiveNative(Native):
    """Reuse only native event/RPC handling. Official native owns login storage; this class never reads it."""
    def __init__(self, root, binary, bridge=None):
        super().__init__(root / 'workspace', MODEL_ORIGIN, bridge)
        self.root, self.binary = root, binary

    async def __aenter__(self):
        command = [str(self.binary), '-c', 'cli_auth_credentials_store="file"']
        if self.bridge:
            base = f'http://127.0.0.1:{self.bridge.port}/aa/{self.bridge.nonce}'
            command += ['-c', 'openai_base_url=' + json.dumps(base)]
        command += ['app-server']
        self.process = await asyncio.create_subprocess_exec(*command, cwd=self.directory,
            env=isolated_env(self.root, self.binary), stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        self.reader = asyncio.create_task(self._read())
        try:
            if self.bridge:
                self.bridge.register_host(self.process.pid)
            await self.rpc('initialize', {'clientInfo': {'name': 'aa-isolated-live-acceptance', 'version': '1'},
                                          'capabilities': {'experimentalApi': True}})
            self.process.stdin.write(b'{"method":"initialized"}\n')
            await self.process.stdin.drain()
        except BaseException:
            await self.close()
            raise
        return self

    async def close(self):
        if self.process and self.process.returncode is None:
            self.process.terminate()
            try:
                await asyncio.wait_for(self.process.wait(), 10)
            except TimeoutError:
                self.process.kill()
                await self.process.wait()
        if self.reader:
            self.reader.cancel()
            await asyncio.gather(self.reader, return_exceptions=True)
        if self.bridge and self.bridge.epoch == self.epoch:
            await self.bridge.reset_host()
        self.live.clear()


async def live(root, binary):
    results = {'mode': 'operator_live_runner', 'desktop_ipc': 'not tested by this CLI runner',
               'production_connector': 'not installed', 'reset_credit_calls': 0,
               'windows_actual': os.name == 'nt', 'real_account_switch_tested': False}
    config = root / 'codex/config.toml'
    before = hashlib.sha256(config.read_bytes()).hexdigest() if config.exists() else None
    for label in ('direct', 'bridge'):
        bridge = LocalBridge(binary)
        install_websocket(bridge)
        async with serve(bridge.app) as (_, port):
            bridge.port = port
            async with LiveNative(root, binary, bridge if label == 'bridge' else None) as native:
                account = await native.rpc('account/read', {'refreshToken': False})
                authenticated = (account.get('account') or {}).get('type') == 'chatgpt'
                del account
                if not authenticated:
                    raise ValueError('official subscription login not confirmed')
                thread = await native.thread()
                started = time.monotonic()
                status = await native.wait(await native.start(thread), timeout=90)
                if status != 'completed':
                    raise ValueError('native turn failed; no automatic replay')
                result = {'completed': True, 'elapsed_ms': round((time.monotonic() - started) * 1000),
                          'verified_running_identity_count': bridge.metrics['verified']}
                if label == 'bridge':
                    if bridge.candidates:
                        raise ValueError('execution proof survived native completion')
                    result['terminal_proof_cleared'] = True
                    goal_requests_before = bridge.metrics['requests'] + bridge.metrics['ws_requests']
                    await native.rpc('thread/goal/set', {'threadId': thread,
                        'objective': 'For this isolated test reply ready, then finish this goal.', 'status': 'active',
                        'tokenBudget': 1000})
                    try:
                        async with asyncio.timeout(30):
                            while len(native.completed) < 2:
                                await asyncio.sleep(0.01)
                    finally:
                        await native.rpc('thread/goal/set', {'threadId': thread, 'status': 'paused'})
                        if thread in native.live:
                            await native.rpc('turn/interrupt', {'threadId': thread, 'turnId': native.live[thread]})
                        async with asyncio.timeout(15):
                            while thread in native.live:
                                await asyncio.sleep(0.01)
                    result['goal_native_turn_observed'] = len(native.starts) >= 2
                    result['goal_completed_turn_observed'] = sum(status == 'completed' for status in native.completed.values()) >= 2
                    result['goal_model_request_observed'] = bridge.metrics['requests'] + bridge.metrics['ws_requests'] > goal_requests_before
                    result['direct_restore'] = await native.restore_direct_when_idle(thread)
                    count = bridge.metrics['requests'] + bridge.metrics['ws_requests']
                    result['restored_turn_completed'] = await native.wait(await native.start(thread), timeout=90) == 'completed'
                    result['restored_turn_bypassed_bridge'] = count == bridge.metrics['requests'] + bridge.metrics['ws_requests']
                    result['ws_connections'] = bridge.metrics['ws_connections']
                    result['verified_running_identity_count'] = bridge.metrics['verified']
                results[label] = result
    after = hashlib.sha256(config.read_bytes()).hexdigest() if config.exists() else None
    results['config_unchanged'] = before == after
    results['cli_passed'] = (results['config_unchanged']
        and results['bridge']['verified_running_identity_count'] > 0
        and results['bridge']['ws_connections'] > 0
        and results['bridge']['goal_completed_turn_observed']
        and results['bridge']['goal_model_request_observed']
        and results['bridge']['restored_turn_completed']
        and results['bridge']['restored_turn_bypassed_bridge'])
    results['complete_acceptance'] = False  # Desktop/Windows operator results are separate evidence.
    return results


def synthetic_checks(root):
    command = [sys.executable, '-m', 'pytest', '-q', 'experiments/a8_local_bridge/test_bridge.py',
               'experiments/a8_local_bridge/test_websocket.py', 'experiments/a8_local_bridge/test_client_acceptance.py',
               '-k', 'not native_websocket_turn and not live_runner and not real_native_logout and not prepare_refuses and not existing_live_evidence']
    env = isolated_env(root, Path(sys.executable))
    env['PYTHONPATH'] = str(REPO) + os.pathsep + str(REPO / 'connector')
    target = root / 'evidence/source-checks.log'
    with target.open('xb') as output:
        result = subprocess.run(command, cwd=REPO, env=env, stdout=output, stderr=subprocess.STDOUT, check=False)
    report = {'command': command, 'exitCode': result.returncode, 'system': platform.system(),
              'windows_actual': platform.system() == 'Windows',
              'logSHA256': hashlib.sha256(target.read_bytes()).hexdigest()}
    (root / 'evidence/source-checks.json').write_text(json.dumps(report, indent=2) + '\n')
    return report



def cleanup_login(directory):
    """Use official logout in the owned file-store profile; never inspect credentials."""
    root, binary = load_root(directory)
    home = root / 'codex'
    if home.resolve() != home.absolute() or not home.is_dir():
        raise ValueError('owned credential directory was redirected')
    auth = home / 'auth.json'
    if not auth.exists() and not auth.is_symlink():
        return {'cleanupStatus': 'not_required', 'officialLogoutExitCode': None,
                'credentialFileAbsent': True, 'restored': True, 'credentialContentsRead': False}
    result = subprocess.run([str(binary), '-c', 'cli_auth_credentials_store="file"', 'logout'],
        cwd=root, env=isolated_env(root, binary), stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, timeout=30, check=False)
    absent = not auth.exists() and not auth.is_symlink()
    restored = result.returncode == 0 and absent
    return {'cleanupStatus': 'succeeded' if restored else 'failed',
            'officialLogoutExitCode': result.returncode, 'credentialFileAbsent': absent,
            'restored': restored, 'credentialContentsRead': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'login', 'checks', 'desktop-probe', 'live', 'restore', 'cleanup'])
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--binary', type=Path)
    args = parser.parse_args()
    if args.action == 'prepare':
        if args.binary is None:
            parser.error('--binary requires the actual official executable')
        print(json.dumps(prepare(args.directory, args.binary), indent=2))
        return
    root, binary = load_root(args.directory)
    if args.action == 'login':
        # Official interactive login goes to the user's terminal, never an evidence file or AI input.
        raise SystemExit(subprocess.run([str(binary), '-c', 'cli_auth_credentials_store="file"', 'login'],
                                       env=isolated_env(root, binary), check=False).returncode)
    if args.action == 'checks':
        report = synthetic_checks(root)
        print(json.dumps(report))
        raise SystemExit(report['exitCode'])
    if args.action == 'desktop-probe':
        from experiments.a8_local_bridge.windows_probe import probe
        report = probe()
        with (root / 'evidence/desktop-probe.json').open('x') as output:
            json.dump(report, output, indent=2)
            output.write('\n')
        print(json.dumps(report, indent=2))
        return
    if args.action == 'cleanup':
        report = cleanup_login(args.directory)
        print(json.dumps(report))
        raise SystemExit(0 if report['restored'] else 1)
    if args.action == 'restore':
        print('No persistent bridge configuration was written. Close the owned test runner; keep official session data.')
        return
    target = root / 'evidence/live.json'
    # Reserve evidence before any billable native model request; never rerun into existing evidence.
    with target.open('x', newline='\n') as output:
        try:
            report = asyncio.run(live(root, binary))
        except (OSError, RuntimeError, TimeoutError, ValueError, KeyError) as error:
            # Vendor exception text can contain URLs or secrets; only the type is retained.
            report = {'complete_acceptance': False, 'failureType': type(error).__name__,
                      'result': 'live native check failed; no replay; credentials not captured'}
        json.dump(report, output, indent=2)
        output.write('\n')
    print(json.dumps(report, indent=2))
    if not report.get('cli_passed'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
