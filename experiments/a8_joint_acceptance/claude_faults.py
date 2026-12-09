"""Joint executor 'faults' (categories recovery, connector, compatibility). Author: Claude Code.

Runs in the Windows joint window after the desktop driver, reusing its test
device and desktop-owned session (profile/joint-session.json). It only acts on
processes it launched itself (OwnedCommand / OwnedFaultTarget), never on PIDs
from files.

  recovery       the owned Connector is killed while a Server-sent turn runs in
                 the desktop-owned thread; after restart the turn ends and the
                 request is not replayed (exactly one copy of the marker).
                 Then the operator switches the official account; afterwards the
                 Server must still report automatic credits restricted and no
                 automatic reset notification may exist (A-7/A-8 plan 1).
  connector      after the restart the device is online again and a new
                 Server-sent turn completes through the reconnected Connector.
  compatibility  the real AA 2.8.0 Connector -> candidate wheel -> rollback cycle
                 (experiments.a8_local_bridge.package_acceptance) passes here.

--cleanup-only: revoke the test device, remove the private session state and
verify that no process launched from this profile remains; writes
{"restored": bool} to --receipt. Used by the runner's safe-cleanup step.
"""
from __future__ import annotations

import argparse
import json
import os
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

from experiments.a8_joint_acceptance import claude_desktop as desktop

CATEGORIES = ('recovery', 'connector', 'compatibility')


# ---- Account-state verification (no fixed waits, no Enter, no credentials) ----
ACCOUNT_STEP_TIMEOUT = 600   # seconds the operator has for each official-client step
ACCOUNT_POLL = 5


def login_state(native, timeout=20):
    """Official CLI on the same isolated CODEX_HOME: True / False / None (unknown or failed)."""
    try:
        out = subprocess.run([str(native), 'login', 'status'], capture_output=True, text=True,
                             timeout=timeout, check=False, env=dict(os.environ))
    except (OSError, subprocess.TimeoutExpired):
        return None
    text = (out.stdout + out.stderr).casefold()
    if 'not logged in' in text:
        return False
    if 'logged in' in text and out.returncode == 0:
        return True
    return None


def server_account(server, connector_id):
    """Account key the owned Connector reports to the Server for this device (product chain)."""
    try:
        accounts = server.get('/quota/codex/reset-credits').get('accounts', [])
    except Exception:  # noqa: BLE001 -- an unreadable state is unknown, never a transition
        return 'unknown'
    keys = {a.get('accountKey') for a in accounts
            if a.get('connectorId') == connector_id and a.get('status') == 'available' and a.get('accountKey')}
    return keys.pop() if len(keys) == 1 else (None if not keys else 'unknown')


def sample_account(server, connector_id, native):
    return {'loggedIn': login_state(native), 'accountKey': server_account(server, connector_id),
            't': time.monotonic()}


def wait_for(sampler, predicate, timeout=ACCOUNT_STEP_TIMEOUT, poll=ACCOUNT_POLL, clock=time.monotonic, sleep=time.sleep):
    """Poll real state until predicate holds; bounded. Returns (ok, samples)."""
    samples, deadline = [], clock() + timeout
    while True:
        sample = sampler()
        samples.append(sample)
        if predicate(sample):
            return True, samples
        if clock() >= deadline:
            return False, samples
        sleep(poll)


def logged_in_as(key):
    return lambda s: s['loggedIn'] is True and s['accountKey'] == key


ACCOUNT_MODES = ('single', 'dual')
NOT_RUN_REASON = 'single-account-user-exception'   # user ruling 2026-12-09, real-machine items only
SINGLE_NOT_RUN = ('account-switch-other', 'account-restore')


def account_mode():
    mode = os.environ.get('AA_JOINT_ACCOUNT_MODE', '')
    if mode not in ACCOUNT_MODES:
        raise ValueError('AA_JOINT_ACCOUNT_MODE must be set explicitly to single or dual')
    return mode


def account_transitions(sampler, prompt, mode='dual', **wait):
    """Observed account transitions; every step needs BOTH the official login state and the
    account the Connector reports to the Server. Unknown/failed reads never satisfy a step.

    dual:   logout -> same-account relogin -> different account -> back to the first.
    single: logout (eligibility revoked: the device reports no account) -> same-account
            relogin -> sustained agreement of client and Server. The two-account steps
            are recorded NOT RUN (user-approved exception), never as PASS.
    """
    if mode not in ACCOUNT_MODES:
        raise ValueError('unknown account mode')
    report = {'mode': mode, 'steps': {}, 'verdict': 'FAIL', 'notRun': []}
    ok, samples = wait_for(sampler, lambda s: s['loggedIn'] is True and isinstance(s['accountKey'], str)
                           and s['accountKey'] != 'unknown', timeout=60, **{k: v for k, v in wait.items() if k != 'timeout'})
    report['steps']['baseline'] = {'ok': ok, 'samples': len(samples)}
    if not ok:
        report['reason'] = 'no logged-in baseline account'
        return report
    first = samples[-1]['accountKey']
    steps = [
        ('logout', '请在官方桌面中退出登录（Sign out）。', lambda s: s['loggedIn'] is False and s['accountKey'] is None),
        ('relogin-same', '请用同一账号重新登录。', logged_in_as(first)),
    ]
    if mode == 'dual':
        steps.append(('switch-other', '请退出并改用另一个测试账号登录。', lambda s: s['loggedIn'] is True
                      and isinstance(s['accountKey'], str) and s['accountKey'] not in (first, 'unknown')))
    for name, text, predicate in steps:
        prompt(f'【账号{name}】{text}本执行器自动检测，无需回车。')
        ok, samples = wait_for(sampler, predicate, **wait)
        report['steps'][name] = {'ok': ok, 'samples': len(samples),
                                 'last': {k: (v[:12] if isinstance(v, str) else v) for k, v in samples[-1].items() if k != 't'}}
        if not ok:
            report['reason'] = f'{name} not observed within the time limit'
            return report
    if mode == 'single':
        # Client and Server must keep agreeing on the same account (two consecutive reads).
        streak = {'n': 0}

        def agreeing(sample):
            streak['n'] = streak['n'] + 1 if logged_in_as(first)(sample) else 0
            return streak['n'] >= 2
        ok, samples = wait_for(sampler, agreeing, timeout=60, **{k: v for k, v in wait.items() if k != 'timeout'})
        report['steps']['consistency'] = {'ok': ok, 'samples': len(samples)}
        report['notRun'] = [{'item': item, 'reason': NOT_RUN_REASON} for item in SINGLE_NOT_RUN]
        report['verdict'] = 'PASS' if ok else 'FAIL'
        if not ok:
            report['reason'] = 'client and Server do not agree on the relogged account'
        return report
    other = samples[-1]['accountKey']
    prompt('【账号恢复】请切回最初的测试账号。本执行器自动检测。')
    ok, samples = wait_for(sampler, logged_in_as(first), **wait)
    report['steps']['restore'] = {'ok': ok, 'samples': len(samples)}
    report['distinctAccounts'] = first != other
    report['verdict'] = 'PASS' if ok else 'FAIL'
    if not ok:
        report['reason'] = 'original account not restored within the time limit'
    return report


AUTOMATED_ACCOUNT_TESTS = ('connector/tests/test_codex_auto_consume_policy.py',
                           'connector/tests/test_codex_account_scope.py',
                           'connector/tests/test_a8_account_proof_investigation.py',
                           'connector/tests/test_codex_consumption_identity.py')


def automated_account_regression(out_dir):
    """A->B, A->B->A, un-notified change, late identity, revocation and cross-account debit
    stay covered by automated tests, run here on this host. Their result is reported as
    automated, never as a real account switch."""
    log = Path(out_dir) / 'faults-automated-account-tests.log'
    env = dict(os.environ, PYTHONPATH=f'{REPO}{os.pathsep}{REPO / "connector"}')
    with log.open('xb') as stream:
        code = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', *AUTOMATED_ACCOUNT_TESTS],
                              cwd=REPO / 'connector', env=env, stdout=stream, stderr=subprocess.STDOUT,
                              timeout=600, check=False).returncode
    return {'status': 'PASS' if code == 0 else 'FAIL', 'provenance': 'automated', 'exitCode': code,
            'tests': list(AUTOMATED_ACCOUNT_TESTS), 'log': log.name, 'sha256': desktop.digest(log)}


def marker_count(server, sid, marker):
    items = server.get(f'/sessions/{sid}/timeline', limit=500).get('items', [])
    return sum(1 for item in items if item.get('type') == 'message' and item.get('role') == 'user'
               and marker in json.dumps(item.get('content'), ensure_ascii=False))


def wait_running(server, sid, limit=120):
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        if server.session(sid).get('status') == 'running':
            return True
        time.sleep(1)
    return False


def run(profile, receipt, run_id):
    from experiments.a8_joint_acceptance.fault_actions import OwnedFaultTarget

    evidence = desktop.Evidence(receipt.parent)
    results = {key: desktop.result('FAIL', [], reason='not reached') for key in CATEGORIES}
    not_run, automated_result = [], {}
    owned = []
    try:
        if os.name != 'nt':
            raise RuntimeError('the faults driver runs only in the Windows joint window')
        url, credentials, desktop_exe, native = desktop.config()
        server = desktop.Server(url, credentials)
        state = desktop.load_state(profile)
        if not state or not state.get('sessionId'):
            raise RuntimeError('desktop driver state missing; faults depend on the desktop stage')
        sid, connector_id = state['sessionId'], state['connectorId']
        log = (receipt.parent / 'faults-connector-1.log').open('xb')
        connector = desktop.start_connector(state, log)
        owned.append(connector)
        command, _root, hosts = desktop.start_desktop(desktop_exe, profile, native, evidence)
        owned.append(command)
        if not hosts or not desktop.wait_online(server, connector_id):
            raise RuntimeError('owned desktop or Connector not ready')

        # recovery: kill the owned Connector mid-turn, restart, no replay.
        marker = 'FAULT-' + uuid.uuid4().hex[:8]
        count, _ = server.timeline_counts(sid)
        server.post(f'/sessions/{sid}/runtime/messages',
                    {'content': f'逐行输出 1 到 30，最后一行写 {marker}', 'clientMessageId': str(uuid.uuid4())})
        running = wait_running(server, sid)
        # The launcher handle is ours; the expected executable is that process's own image
        # (on Windows a venv python.exe may be a redirector).
        from experiments.a8_joint_acceptance.desktop_observation import ProcessIdentity
        image = Path(ProcessIdentity.read(connector.process.pid).executable)
        kill = OwnedFaultTarget(connector, image).kill() if running else {'status': 'FAIL'}
        owned.remove(connector)
        log2 = (receipt.parent / 'faults-connector-2.log').open('xb')
        restarted = desktop.start_connector(state, log2)
        owned.append(restarted)
        online = desktop.wait_online(server, connector_id)
        ended = desktop.wait_turn(server, sid, count, require_running=False)
        copies = marker_count(server, sid, marker)
        recovered = running and kill.get('status') == 'PASS' and online and bool(ended) and copies == 1

        mode = account_mode()
        account = account_transitions(lambda: sample_account(server, connector_id, native),
                                      lambda text: print(text, flush=True), mode)
        automated = automated_account_regression(receipt.parent)
        # A normal task must run after the relogin (real, through the reconnected chain).
        count, _ = server.timeline_counts(sid)
        server.post(f'/sessions/{sid}/runtime/messages', {'content': '只回复 RELOGIN-OK', 'clientMessageId': str(uuid.uuid4())})
        relogin_turn = desktop.wait_turn(server, sid, count) if account['verdict'] == 'PASS' else None
        prefs = server.get('/preferences/ai')
        notices = server.get('/notifications').get('notifications', [])
        auto_notices = [n for n in notices if 'reset' in json.dumps(n, ensure_ascii=False).lower()]
        # Recorded, but never evidence that a switch happened (automatic credits are always refused).
        restricted = prefs.get('autoConsumeRestriction') == 'execution_identity_unverified' and not auto_notices
        name = evidence.write('faults-recovery.json', {
            'sawRunning': running, 'kill': kill, 'onlineAfterRestart': online, 'turnAfterRestart': ended,
            'markerCopies': copies, 'accountTransitions': account, 'postReloginTurn': relogin_turn,
            'automatedAccountRegression': automated,
            'creditRestriction': {'autoConsumeRestriction': prefs.get('autoConsumeRestriction'),
                                  'automaticResetNotifications': len(auto_notices)},
            'executionAccountProved': False})
        restricted = (restricted and account['verdict'] == 'PASS' and bool(relogin_turn)
                      and automated['status'] == 'PASS')
        not_run.extend(account.get('notRun', []))
        automated_result.update(automated)
        ok = recovered and restricted
        results['recovery'] = desktop.result('PASS' if ok else 'FAIL', [name],
                                             reason=None if ok else 'crash recovery, replay or credit restriction check failed')

        # connector: a fresh Server-sent turn completes through the reconnected Connector.
        count, _ = server.timeline_counts(sid)
        server.post(f'/sessions/{sid}/runtime/messages', {'content': '只回复 RECONNECT-OK', 'clientMessageId': str(uuid.uuid4())})
        after = desktop.wait_turn(server, sid, count)
        device = server.get(f'/connectors/{connector_id}')['connector'].get('status')
        name = evidence.write('faults-connector.json', {'turn': after, 'deviceStatus': device})
        ok = bool(after) and device == 'online'
        results['connector'] = desktop.result('PASS' if ok else 'FAIL', [name],
                                              reason=None if ok else 'reconnected Connector did not complete a turn')

        # compatibility: real 2.8.0 package cycle on this host.
        out = receipt.parent / 'faults-package-cycle.log'
        env = dict(os.environ, PYTHONPATH=f'{REPO}{os.pathsep}{REPO / "connector"}')
        with out.open('xb') as stream:
            code = subprocess.run([sys.executable, '-m', 'experiments.a8_local_bridge.package_acceptance',
                                   '--directory', str(profile)], cwd=REPO, env=env, stdout=stream,
                                  stderr=subprocess.STDOUT, timeout=1800, check=False).returncode
        cycle = profile / 'evidence/package-cycle.json'
        data = json.loads(cycle.read_text()) if cycle.is_file() else {}
        ok = code == 0 and data.get('exitCode') == 0 and data.get('actualPlatform') == 'win32'
        name = evidence.write('faults-compatibility.json', {'exitCode': code, 'packageCycle': data,
                                                            'logSHA256': desktop.digest(out)})
        results['compatibility'] = desktop.result('PASS' if ok else 'FAIL', [name, out.name],
                                                  scope='real 2.8.0 -> candidate wheel -> rollback on Windows')
    except Exception as error:  # noqa: BLE001 -- evidence boundary; no secret-bearing exception text.
        name = evidence.write('faults-failure.json', {'failure': type(error).__name__, 'detail': str(error)[:300]})
        status = 'BLOCKED' if isinstance(error, desktop.DesktopIsolationBlocked) else 'FAIL'
        for key in CATEGORIES:
            if results[key]['status'] != 'PASS':
                results[key] = desktop.result(status, [name], reason='driver stopped: ' + type(error).__name__)
    finally:
        for command in reversed(owned):
            try:
                command.terminate_tree()
            except OSError:
                pass
    with receipt.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump({'driver': 'faults', 'author': 'Claude Code', 'results': results,
                   'notRun': not_run, 'automated': automated_result or None}, stream, indent=2, ensure_ascii=False)
        stream.write('\n')
    return 0 if all(item['status'] == 'PASS' for item in results.values()) else 1


def leftovers(profile):
    """Processes of this user whose command line or cwd points into the profile."""
    import psutil

    me = psutil.Process().username()
    marker = str(profile)
    found = []
    for process in psutil.process_iter(['pid', 'username', 'cmdline', 'cwd']):
        try:
            if process.pid == os.getpid() or process.info['username'] != me:
                continue
            text = ' '.join(process.info['cmdline'] or []) + ' ' + str(process.info['cwd'] or '')
            if marker in text:
                found.append(process.pid)
        except (psutil.Error, OSError):
            continue
    return found


def cleanup(profile, receipt):
    report = {'restored': False}
    try:
        state = desktop.load_state(profile)
        revoked = True
        if state:
            url, credentials, _exe, _native = desktop.config()
            server = desktop.Server(url, credentials)
            server.post(f"/connectors/{state['connectorId']}/revoke")
            revoked = True
        (profile / desktop.STATE).unlink(missing_ok=True)
        config = profile / 'connector' / 'connector.json'
        config.unlink(missing_ok=True)
        remaining = leftovers(profile)
        report = {'restored': revoked and not remaining and not config.exists(), 'deviceRevoked': revoked,
                  'remainingProfileProcesses': remaining,
                  'scope': 'test device revoked, private state removed; processes are never killed by PID here'}
    except Exception as error:  # noqa: BLE001
        report = {'restored': False, 'failure': type(error).__name__}
    with receipt.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    return 0 if report['restored'] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', type=Path, required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--run-id')
    parser.add_argument('--cleanup-only', action='store_true')
    args = parser.parse_args()
    if args.cleanup_only:
        return cleanup(args.profile.resolve(), args.receipt)
    return run(args.profile.resolve(), args.receipt, args.run_id or 'joint')


if __name__ == '__main__':
    raise SystemExit(main())
