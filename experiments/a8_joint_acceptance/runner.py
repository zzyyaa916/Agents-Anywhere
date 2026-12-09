"""One-window joint acceptance coordinator. Missing real executors produce NO-GO before OAuth."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

from experiments.a8_joint_acceptance.owned_process import OwnedCommand

BASE = 'b34f865b6d8353f91c94b8ea439bf0176ffda52c'
REPO = Path(__file__).resolve().parents[2]
DOCS = ['docs/design/ui-2026-12/pr1-a8-real-client-user-test-steps.md',
        'docs/design/ui-2026-12/pr1-a8-real-client-kit-report.md']
CATEGORIES = ('windows', 'oracle_server', 'connector', 'desktop', 'oauth', 'owner_follower',
              'websocket', 'goal', 'recovery', 'r1', 'a12', 'permissions', 'compatibility', 'restoration')
# All four executors are required, reviewed, committed joint materials, not optional plugins.
DRIVERS = {
    'oracle': ('oracle_server', 'r1'),
    'files': ('a12', 'permissions'),
    'desktop': ('desktop', 'owner_follower', 'websocket', 'goal'),
    'faults': ('recovery', 'connector', 'compatibility'),
}

REVIEWERS = ('Codex', 'Claude Code', 'DSH')
# User ruling 2026-12-09: the acceptance runs under this exact account (DOMAIN\\user, whoami
# form); the dedicated CodexTest account is no longer required. Any other account is refused.
AUTHORIZED_WINDOWS_ACCOUNT = 'CIRCLEPC\\Circl'
ADMISSIONS = ('aa-task-run', 'direct')  # OOM protection on / off on the Oracle target
# B3-02: git author names each agent commits under. Shared or unknown identities
# (for example the account owner's own name, or GitHub web merges) are NOT mapped:
# such commits cannot attribute authorship and therefore fail closed.
GIT_IDENTITIES = {'Claude': 'Claude Code', 'Codex': 'Codex', 'DSH': 'DSH', 'ai-dsh': 'DSH'}


def now():
    return dt.datetime.now(dt.UTC).isoformat()


def digest(path):
    with Path(path).open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


class Evidence:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=False)
        self.records = []
        self.owned_commands = []
        self.not_run = []
        self.automated = {}

    def run(self, label, argv, *, env=None, interactive=False, timeout=180):
        started = now()
        output = self.root / (label + '.stdout.log')
        error = self.root / (label + '.stderr.log')
        code = 125
        owned_pid = None
        timed_out = False
        with output.open('xb') as out, error.open('xb') as err:
            if interactive:
                out.write(b'Official interactive output intentionally not captured; it may contain login secrets.\n')
            try:
                owned = OwnedCommand(argv, cwd=REPO, env=env,
                                           stdout=None if interactive else out, stderr=None if interactive else err)
                self.owned_commands.append(owned)
                process = owned.process
                owned_pid = process.pid
                try:
                    process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    if not owned.terminate_tree():
                        raise OSError("owned process tree cleanup unproved")
                    raise
                code = process.returncode
            except subprocess.TimeoutExpired:
                timed_out, code = True, 124
                err.write(b'Owned command timed out; the registered executor process tree was terminated.\n')
            except OSError as failure:
                err.write(('launch failed: ' + type(failure).__name__ + '\n').encode())
        record = {'label': label, 'argv': list(argv), 'cwd': str(REPO), 'startedUTC': started,
                  'finishedUTC': now(), 'exitCode': code, 'timedOut': timed_out, 'ownedPid': owned_pid,
                  'interactiveOutputExcluded': interactive, 'stdout': output.name, 'stderr': error.name,
                  'stdoutSHA256': digest(output), 'stderrSHA256': digest(error)}
        self.records.append(record)
        with (self.root / 'commands.jsonl').open('a', encoding='utf-8', newline='\n') as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + '\n')
        return record

    def cleanup_owned(self):
        restored = True
        for owned in self.owned_commands:
            try:
                restored = owned.terminate_tree() and restored
            except OSError:
                restored = False
        return restored

    def summary(self, results, reasons):
        if not self.cleanup_owned():
            reasons.append('registered command tree cleanup failed')
            results['restoration'] = {'status': 'FAIL', 'reason': 'owned descendants remain or cleanup unproved'}
        classification = {name: ('real PASS' if item.get('status') == 'PASS' and item.get('provenance') == 'real'
                                 else item.get('status', 'FAIL')) for name, item in results.items()}
        data = {'decision': 'NO-GO' if reasons else 'GO', 'timeUTC': now(), 'reasons': reasons,
                'results': results, 'classification': classification,
                'notRun': self.not_run, 'automated': self.automated,
                'commands': self.records, 'baseline': BASE,
                'scope': 'joint acceptance; never deployment or reset-credit consumption'}
        with (self.root / 'result.json').open('x', encoding='utf-8', newline='\n') as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.write('\n')
        files = sorted(path for path in self.root.iterdir() if path.is_file())
        with (self.root / 'SHA256SUMS').open('x', newline='\n') as stream:
            for path in files:
                stream.write(digest(path) + '  ' + path.name + '\n')
        return data


def blocked():
    return {key: {'status': 'BLOCKED', 'reason': 'mandatory real prerequisites not established'} for key in CATEGORIES}


def baseline(evidence):
    record = evidence.run('baseline', ['git', 'diff', '--exit-code', BASE, '--',
                                      *DOCS])
    clean = evidence.run('checkout-clean', ['git', 'status', '--porcelain', '--untracked-files=normal'])
    status = (evidence.root / clean['stdout']).read_bytes()
    return record['exitCode'] == 0 and clean['exitCode'] == 0 and not status.strip()


def materials(evidence):
    path = REPO / 'experiments/a8_joint_acceptance/joint-materials.json'
    if not path.is_file():
        return None, ['stable reviewed Oracle/R1/A-12/desktop/fault executors and service manifest are missing']
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if data.get('version') != 1:
            raise ValueError('independent review metadata missing')
        for key in DRIVERS:
            item = data['drivers'][key]
            # B3-01: every driver names its own author, reviewer and review evidence; no
            # top-level, default or empty value can stand in for a missing field.
            if not isinstance(item, dict):
                raise TypeError('driver entry malformed')
            author, reviewer = item.get('author'), item.get('reviewer')
            if (not isinstance(author, str) or not isinstance(reviewer, str)
                    or author not in REVIEWERS or reviewer not in REVIEWERS or author == reviewer):
                raise ValueError('driver review must be by a declared non-author')
            if not isinstance(item.get('reviewEvidenceCommit'), str) or not re.fullmatch(
                    r'[a-f0-9]{40}', item['reviewEvidenceCommit']):
                raise ValueError('independent review evidence missing')
            relative = Path(item['path'])
            candidate = (REPO / relative).resolve()
            if relative.is_absolute() or not candidate.is_relative_to(REPO) or candidate.suffix != '.py':
                raise ValueError('driver must be a committed Python file in this checkout')
            if digest(candidate) != item['sha256'] or not re.fullmatch(r'[a-f0-9]{40}', item['sourceCommit']):
                raise ValueError('driver hash or source commit mismatch')
            source = evidence.run('driver-source-' + key,
                ['git', 'show', item['sourceCommit'] + ':' + relative.as_posix()])
            if source['exitCode'] or digest(evidence.root / source['stdout']) != item['sha256']:
                raise ValueError('driver does not match declared committed bytes')
            if not git_identity(evidence, key, item, relative):
                raise ValueError('declared author/reviewer not supported by git records')
        service = data['service']
        if (not re.fullmatch(r'aa_joint_test_[a-z0-9_]+', service['database'])
                or service['redisScope'] != 'dedicated-test-instance'
                or service['database'] in {'agents_anywhere', 'agents_anywhere_fork'}
                or service['listenHost'] not in {'127.0.0.1', '::1'}):
            raise ValueError('dedicated database/Redis/loopback proof missing')
        if not data.get('protocolFields'):
            raise ValueError('independent review or R1 exact field material missing')
        return data, []
    except (OSError, ValueError, KeyError, TypeError):
        return None, ['joint material manifest incomplete or immutable artifact validation failed']


def git_identity(evidence, key, item, relative):
    """B3-02: compare the declared author/reviewer with git records.

    Git author fields are self-declared, so agreement is necessary but never proves
    the real operator. Commit records, the execution record and the declared review
    identities are kept apart in identity-<key>.json; insufficient evidence fails.
    """
    history = evidence.run('driver-history-' + key, ['git', 'log', '--format=%H%x09%an', item['sourceCommit'], '--', relative.as_posix()])
    review = evidence.run('review-commit-' + key, ['git', 'log', '-1', '--format=%H%x09%an', item['reviewEvidenceCommit']])
    def rows(record):
        if record['exitCode']:
            return None
        text = (evidence.root / record['stdout']).read_text(encoding='utf-8', errors='replace')
        return [line.split('\t', 1) for line in text.splitlines() if line.strip()]
    commits, reviewed = rows(history), rows(review)
    mapped = [GIT_IDENTITIES.get(name) for _sha, name in commits or []]
    reasons = []
    if not commits:
        reasons.append('no git history for driver path at sourceCommit')
    if None in mapped:
        reasons.append('shared or unmapped git identity touched the driver; authorship unattributable')
    if item['author'] not in mapped:
        reasons.append('declared author has no commit on the driver path')
    if item['reviewer'] in mapped:
        reasons.append('declared reviewer also modified the driver')
    if not reviewed or len(reviewed) != 1 or GIT_IDENTITIES.get(reviewed[0][1]) != item['reviewer']:
        reasons.append('review evidence commit missing or not recorded under the reviewer identity')
    record = {
        'commitRecord': [{'commit': sha, 'gitAuthor': name, 'mappedAgent': GIT_IDENTITIES.get(name)} for sha, name in commits or []],
        'reviewCommitRecord': [{'commit': sha, 'gitAuthor': name} for sha, name in reviewed or []],
        'executionRecord': {'localUser': os.environ.get('USERNAME') or os.environ.get('USER'),
                            'platform': sys.platform, 'timeUTC': now()},
        'declaredReview': {'author': item['author'], 'reviewer': item['reviewer']},
        'operatorProven': False,
        'note': 'git author is self-declared; consistency only, not proof of the real operator',
        'consistent': not reasons, 'reasons': reasons}
    with (evidence.root / ('identity-' + key + '.json')).open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(record, stream, indent=2, ensure_ascii=False)
        stream.write('\n')
    return not reasons


def oracle_preflight(evidence, target, root):
    if not re.fullmatch(r'[A-Za-z0-9_.@:\[\]-]+', target) or target.startswith('-') or not root.startswith('/'):
        return False
    admission = os.environ.get('AA_JOINT_ADMISSION', 'aa-task-run')
    if admission not in ADMISSIONS:
        return False
    # DIRECT-02: direct mode never relies on a built-in or entry-script default target. The
    # operator names it in AA_JOINT_ORACLE_TARGET, and it must be the host we connect to.
    if admission == 'direct' and os.environ.get('AA_JOINT_ORACLE_TARGET') != target:
        return False
    # The Oracle side is told explicitly that it is the target (no implicit local switch),
    # and which resource-admission mode applies there (d646c299 TA-01).
    # Non-secret service parameters travel explicitly; the target never falls back to
    # built-in DB/Redis defaults. Passwords stay in the target account's passfile.
    forwarded = []
    for name in ('AA_JOINT_TEST_DATABASE', 'AA_JOINT_PG_HOSTPORT', 'AA_JOINT_PG_USER', 'AA_JOINT_PGPASSFILE',
                 'AA_JOINT_REDIS_PORT', 'AA_JOINT_SERVER_PYTHON', 'AA_JOINT_CONNECTOR_PYTHON',
                 'AA_JOINT_EXPERIMENTS_PYTHON'):
        value = os.environ.get(name)
        if value is not None:
            if not re.fullmatch(r'[A-Za-z0-9_./:@\[\]-]{1,200}', value):
                return False
            forwarded.append(name + '=' + value)
    remote_path = os.environ.get('AA_JOINT_REMOTE_PATH')  # optional extra tool directory on the target
    if remote_path is not None:
        if not re.fullmatch(r'/[^\0:]{1,300}', remote_path):
            return False
        forwarded.append('PATH=' + remote_path + ':/usr/local/bin:/usr/bin:/bin')
    command = shlex.join(['env', 'AA_JOINT_TRANSPORT=local', 'AA_JOINT_ADMISSION=' + admission,
                          'AA_JOINT_ORACLE_TARGET=' + target, 'AA_JOINT_ORACLE_ROOT=' + root, *forwarded,
                          'python3', '-m', 'experiments.a8_joint_acceptance.runner',
                          '--oracle-preflight', '--output'])
    # Evidence on the target goes to the accepting account's own disk cache, never /tmp.
    output = '"$HOME/.cache/aa-joint-preflight/' + str(time.time_ns()) + '"'
    remote = ('cd ' + shlex.quote(root) + ' && mkdir -p "$HOME/.cache/aa-joint-preflight" && '
              + command + ' ' + output)
    from experiments.a8_joint_acceptance import ssh_trust
    trust = {'variable': ssh_trust.VARIABLE}
    try:
        trust.update(ssh_trust.resolve(target))  # B3-03: explicit config, strict host keys
        argv = ssh_trust.argv(target, remote)
    except ssh_trust.SshTrustError as error:
        argv, trust['refused'] = None, str(error)
    with (evidence.root / 'ssh-trust.json').open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(trust, stream, indent=2, ensure_ascii=False)
    if argv is None:
        return False
    record = evidence.run('oracle-preflight', argv, timeout=45)
    return record['exitCode'] == 0


def owned_env(profile, binary):
    # Import the existing kit only after all material gates and dependency checks.
    from experiments.a8_local_bridge.client_acceptance import isolated_env
    env = isolated_env(profile, binary)
    for name in ('AA_JOINT_ORACLE_TARGET', 'AA_JOINT_ORACLE_ROOT', 'AA_JOINT_TEST_DATABASE',
                 'AA_JOINT_PG_HOSTPORT', 'AA_JOINT_PG_USER', 'AA_JOINT_PGPASSFILE', 'AA_JOINT_REDIS_PORT', 'AA_JOINT_SSH_CONFIG',
                 'AA_JOINT_SERVER_PYTHON', 'AA_JOINT_CONNECTOR_PYTHON', 'AA_JOINT_EXPERIMENTS_PYTHON',
                 'AA_JOINT_SSH_AS_DSH',
                 'AA_JOINT_ACCOUNT_MODE',
                 'AA_JOINT_TRANSPORT', 'AA_JOINT_ADMISSION',
                 # desktop/faults drivers: tunnel URL, credential FILE path (never the secret), desktop exe
                 'AA_JOINT_SERVER_URL', 'AA_JOINT_SERVER_CREDENTIALS', 'AA_JOINT_DESKTOP_EXE'):
        if name in os.environ:
            env[name] = os.environ[name]
    return env


# User ruling 2026-12-09: with a single Codex account, only these real-machine items may be
# NOT RUN, only in explicit single-account mode, and only if the automated account
# regression passed on this host. Any other NOT RUN, or a failing automation, is NO-GO.
NOT_RUN_ALLOWED = {'faults': {'account-switch-other', 'account-restore'}}
NOT_RUN_REASON = 'single-account-user-exception'


def accept_exceptions(evidence, key, payload):
    not_run = payload.get('notRun') or []
    automated = payload.get('automated')
    if automated is not None:
        evidence.automated[key] = automated
    if not not_run:
        return True
    items = {item.get('item') for item in not_run if isinstance(item, dict)}
    if (os.environ.get('AA_JOINT_ACCOUNT_MODE') != 'single'
            or not items or not items <= NOT_RUN_ALLOWED.get(key, set())
            or any(item.get('reason') != NOT_RUN_REASON for item in not_run)
            or not isinstance(automated, dict) or automated.get('status') != 'PASS'
            or automated.get('provenance') != 'automated'):
        return False
    evidence.not_run.extend({'driver': key, **item} for item in not_run)
    return True


def execute_driver(evidence, data, key, profile, binary, results):
    for category in DRIVERS[key]:
        results[category] = {'status': 'FAIL', 'reason': 'executed stage lacks a complete passing real receipt', 'command': 'real-' + key}
    driver = REPO / data['drivers'][key]['path']
    receipt = evidence.root / ('receipt-' + key + '.json')
    record = evidence.run('real-' + key, [sys.executable, str(driver), '--profile', str(profile),
        '--receipt', str(receipt), '--run-id', evidence.root.parent.name], env=owned_env(profile, binary), interactive=key in {'desktop', 'faults'}, timeout=1800)
    if record['exitCode'] or not receipt.is_file():
        return False
    try:
        payload = json.loads(receipt.read_text())
        for category in DRIVERS[key]:
            item = payload['results'][category]
            # Acknowledgements, probes and synthetic sources can never satisfy a real category.
            if item['status'] != 'PASS' or item['provenance'] != 'real' or not item['evidence']:
                return False
            for relative in item['evidence']:
                path = (evidence.root / relative).resolve()
                if not path.is_relative_to(evidence.root.resolve()) or not path.is_file():
                    return False
            if category in {'desktop', 'owner_follower'} and item.get('platform') != 'Windows':
                return False
        if not accept_exceptions(evidence, key, payload):
            return False
        results.update({key: payload['results'][key] for key in DRIVERS[key]})
        return True
    except (ValueError, KeyError, TypeError, OSError):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--oracle-preflight', action='store_true')
    # No built-in host or checkout: an old default must never be used silently.
    parser.add_argument('--oracle-target', default=os.environ.get('AA_JOINT_ORACLE_TARGET'))
    parser.add_argument('--oracle-root', default=os.environ.get('AA_JOINT_ORACLE_ROOT'))
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--full', action='store_true')
    parser.add_argument('--profile-ready', action='store_true')
    args = parser.parse_args()
    evidence = Evidence(args.output)
    try:
        return run_acceptance(args, evidence)
    except (Exception, KeyboardInterrupt) as error:  # noqa: BLE001 -- final evidence boundary, no exception text.
        restored = evidence.cleanup_owned()
        results = blocked()
        results["restoration"] = {"status": "BLOCKED" if restored else "FAIL", "reason": "unexpected controller failure; restoration not established"}
        if not (evidence.root / "result.json").exists():
            evidence.summary(results, ["unexpected controller failure: " + type(error).__name__])
        return 2


def run_acceptance(args, evidence):
    results, reasons = blocked(), []
    if not baseline(evidence):
        reasons.append('baseline drift or checkout not clean')
    data, missing = materials(evidence)
    reasons += missing
    if not args.oracle_preflight and (not args.oracle_target or not args.oracle_root):
        reasons.append('Oracle target and checkout root must be given explicitly (no defaults)')
    if args.oracle_preflight:
        if data is not None:
            # The driver needs asyncpg/redis.  A bare remote `python3` is the
            # system interpreter without the isolated venv packages.
            driver_python = (os.environ.get('AA_JOINT_EXPERIMENTS_PYTHON')
                             or os.environ.get('AA_JOINT_SERVER_PYTHON') or sys.executable)
            probe_env = dict(os.environ)
            # This probe runs ON the target; never let an inherited remote
            # transport turn it into a second SSH hop.
            probe_env['AA_JOINT_TRANSPORT'] = 'local'
            # Keep driver logs inside a fresh, owned subdirectory; a reused
            # evidence path could make the write-once driver fail.
            probe_dir = evidence.root / 'oracle-readiness'
            probe_dir.mkdir(exist_ok=False)
            probe_env['AA_JOINT_EVIDENCE_DIR'] = str(probe_dir)
            probe = evidence.run('oracle-real-readiness', [driver_python,
                str(REPO / data['drivers']['oracle']['path']), '--preflight-only'], timeout=90, env=probe_env)
            if probe['exitCode']:
                reasons.append('isolated Oracle Server/R1 readiness failed')
        print(json.dumps(evidence.summary(results, reasons), ensure_ascii=False))
        return 2 if reasons else 0
    if sys.platform != 'win32':
        reasons.append('Windows real execution is unavailable; Linux cannot satisfy Windows results')
    if not args.binary or not args.binary.is_file():
        reasons.append('actual official Windows codex.exe not verified')
    if sys.platform == 'win32':
        account = evidence.run('account', ['whoami'])
        account_name = (evidence.root / account['stdout']).read_text(errors='replace').strip()
        if account['exitCode'] or account_name.casefold() != AUTHORIZED_WINDOWS_ACCOUNT.casefold():
            reasons.append('must run under the user-authorised Windows account')
        if not (args.oracle_target and args.oracle_root) or not oracle_preflight(evidence, args.oracle_target, args.oracle_root):
            reasons.append('Oracle SSH or isolated-service preflight did not establish readiness')
    if reasons or not args.full:
        if not reasons:
            results['windows'] = {'status': 'PASS', 'provenance': 'real', 'platform': 'Windows', 'scope': 'preflight only'}
        print(json.dumps(evidence.summary(results, reasons), ensure_ascii=False))
        return 2 if reasons else 0
    profile = evidence.root.parent / 'profile'
    failure = None
    try:
        from experiments.a8_local_bridge.client_acceptance import load_root
        if args.profile_ready:
            actual_profile, actual_binary = load_root(profile)
            if actual_profile != profile.resolve() or actual_binary != args.binary.resolve():
                raise RuntimeError('prepared profile or native binary mismatch')
        else:
            prepared = evidence.run('profile', [sys.executable, '-m', 'experiments.a8_local_bridge.client_acceptance',
                'prepare', '--directory', str(profile), '--binary', str(args.binary)])
            if prepared['exitCode']:
                raise RuntimeError('profile initialization failed')
        if args.profile_ready:
            kernel = json.loads((profile / 'evidence/source-checks.json').read_text())
            if (kernel['exitCode'] != 0 or kernel['windows_actual'] is not True
                    or digest(profile / 'evidence/source-checks.log') != kernel['logSHA256']):
                raise RuntimeError('prepared Windows kernel receipt is not valid')
        else:
            checks = evidence.run('windows-kernel', [sys.executable, '-m', 'experiments.a8_local_bridge.client_acceptance',
                'checks', '--directory', str(profile)], env=owned_env(profile, args.binary))
            if checks['exitCode']:
                results['windows'] = {'status': 'FAIL', 'reason': 'actual Windows kernel checks failed'}
                raise RuntimeError('Windows kernel source checks failed')
        results['windows'] = {'status': 'PASS', 'platform': 'Windows', 'scope': 'real OS local kernel checks; synthetic model fixtures'}
        # Real Oracle/R1 and file authorization must succeed BEFORE the first OAuth interaction.
        for key in ('oracle', 'files'):
            if not execute_driver(evidence, data, key, profile, args.binary, results):
                raise RuntimeError(key + ' real prerequisite failed')
        print('请只在随后打开的官方流程本人登录；预期账号/workspace正确。不向脚本输入凭据。', flush=True)
        login = evidence.run('official-login', [sys.executable, '-m', 'experiments.a8_local_bridge.client_acceptance',
            'login', '--directory', str(profile)], env=owned_env(profile, args.binary), interactive=True, timeout=900)
        if login['exitCode']:
            results['oauth'] = {'status': 'FAIL', 'reason': 'official login command failed'}
            raise RuntimeError('official login failed')
        results['oauth'] = {'status': 'BLOCKED', 'reason': 'login exit alone does not prove real model authentication'}
        live = evidence.run('official-cli', [sys.executable, '-m', 'experiments.a8_local_bridge.client_acceptance',
            'live', '--directory', str(profile)], env=owned_env(profile, args.binary), timeout=900)
        if live['exitCode']:
            results['oauth'] = {'status': 'FAIL', 'reason': 'real authenticated CLI execution did not pass'}
            raise RuntimeError('real CLI account/execution test failed')
        results['oauth'] = {'status': 'PASS', 'provenance': 'real', 'scope': 'official login and real CLI authenticated request'}
        print('桌面执行器将先建立观测，再提示owner/follower操作；操作确认本身不算通过。', flush=True)
        if not execute_driver(evidence, data, 'desktop', profile, args.binary, results):
            raise RuntimeError('real desktop owner/follower test failed')
        print('故障执行器将提示必要的官方账号切换；仅操作登记的测试进程。', flush=True)
        if not execute_driver(evidence, data, 'faults', profile, args.binary, results):
            raise RuntimeError('real fault/account/version test failed')
    except (Exception, KeyboardInterrupt) as error:  # noqa: BLE001 -- stop dependent real phases, never retain secret exception text.
        failure = type(error).__name__
        reasons.append('dependent phases stopped: ' + failure)
    finally:
        restored = False
        try:
            cleanup = evidence.run('safe-cleanup', [sys.executable,
                str(REPO / data['drivers']['faults']['path']), '--cleanup-only', '--profile', str(profile),
                '--receipt', str(evidence.root / 'restoration.json')], env=owned_env(profile, args.binary), timeout=90)
            restoration = json.loads((evidence.root / 'restoration.json').read_text())
            restored = cleanup['exitCode'] == 0 and restoration['restored'] is True
        except Exception as error:  # noqa: BLE001 -- cleanup must continue to job termination and official logout.
            reasons.append('delegated cleanup failed: ' + type(error).__name__)
        trees_restored = evidence.cleanup_owned()
        logout = {'restored': False, 'reason': 'official logout did not complete'}
        try:
            from experiments.a8_local_bridge.client_acceptance import cleanup_login
            logout = cleanup_login(profile)
        except Exception as error:  # noqa: BLE001 -- persist restoration failure without authentication exception text.
            logout['failureType'] = type(error).__name__
        (evidence.root / 'official-logout.json').write_text(json.dumps(logout, indent=2) + '\n')
        restored = restored and trees_restored and logout['restored']
        results['restoration'] = {'status': 'PASS' if restored else 'FAIL', 'provenance': 'real' if restored else 'unproved'}
        if not restored:
            reasons.append('restoration failed or is unproved; environment is NOT declared restored')
    if any(item['status'] != 'PASS' for item in results.values()):
        reasons.append('one or more required result categories did not pass')
    print(json.dumps(evidence.summary(results, reasons), ensure_ascii=False))
    return 2 if reasons else 0


if __name__ == '__main__':
    raise SystemExit(main())
