"""Fail-closed behaviour of the Claude desktop/faults drivers and of the joint gate inputs.

Real Windows behaviour is only established in the Windows joint window; these
tests pin what must hold everywhere: no PASS off Windows, no unsafe inputs, no
old default hosts, credentials only as file paths.
"""
import json
import sys
from pathlib import Path

import pytest

from experiments.a8_joint_acceptance import (
    claude_desktop,
    claude_faults,
    claude_r1_oracle,
    runner,
)

REPO = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(sys.platform == 'win32', reason='off-Windows behaviour')
@pytest.mark.parametrize('module', [claude_desktop, claude_faults])
def test_drivers_never_pass_off_windows(tmp_path, module):
    receipt = tmp_path / 'receipt.json'
    assert module.run(tmp_path, receipt, 'run') == 1
    results = json.loads(receipt.read_text())['results']
    assert set(results) == set(module.CATEGORIES)
    assert all(item['status'] == 'FAIL' and item['provenance'] == 'unproved' for item in results.values())


def test_desktop_receipt_never_claims_execution_identity(tmp_path):
    claude_desktop.run(tmp_path, tmp_path / 'r.json', 'run')
    assert json.loads((tmp_path / 'r.json').read_text())['executionAccountProved'] is False


@pytest.mark.parametrize('url', ['http://10.0.0.5:56541', 'https://127.0.0.1:56541', 'http://localhost:56541',
                                 'http://127.0.0.1:56541/x', ''])
def test_server_must_be_tunnel_loopback(monkeypatch, tmp_path, url):
    monkeypatch.setenv('AA_JOINT_SERVER_URL', url)
    monkeypatch.setenv('AA_JOINT_SERVER_CREDENTIALS', str(tmp_path / 'c.json'))
    with pytest.raises(ValueError):
        claude_desktop.config()


def test_credentials_inside_checkout_are_refused(monkeypatch):
    monkeypatch.setenv('AA_JOINT_SERVER_URL', 'http://127.0.0.1:56541')
    monkeypatch.setenv('AA_JOINT_SERVER_CREDENTIALS', str(REPO / 'README.md'))
    with pytest.raises(ValueError):
        claude_desktop.config()


def test_server_preflight_fails_closed_without_inputs(monkeypatch, capsys):
    monkeypatch.delenv('AA_JOINT_SERVER_URL', raising=False)
    assert claude_desktop.server_preflight() == 2
    out = json.loads(capsys.readouterr().out)
    assert out['serverPreflight'] == 'FAIL' and 'password' not in json.dumps(out)


def test_cleanup_without_state_reports_restored_and_touches_nothing(tmp_path):
    receipt = tmp_path / 'restoration.json'
    assert claude_faults.cleanup(tmp_path, receipt) == 0
    assert json.loads(receipt.read_text())['restored'] is True


def test_runner_has_no_default_oracle_host(monkeypatch, tmp_path):
    monkeypatch.delenv('AA_JOINT_ORACLE_TARGET', raising=False)
    monkeypatch.delenv('AA_JOINT_ORACLE_ROOT', raising=False)
    monkeypatch.setattr(sys, 'argv', ['runner', '--output', str(tmp_path / 'out')])
    assert runner.main() == 2
    result = json.loads((tmp_path / 'out' / 'result.json').read_text())
    assert result['decision'] == 'NO-GO'
    assert any('explicitly' in reason for reason in result['reasons'])


def test_oracle_has_no_built_in_target(monkeypatch):
    monkeypatch.setattr(claude_r1_oracle, 'TARGET', '')
    monkeypatch.setattr(claude_r1_oracle, 'TRANSPORT', 'ssh')
    with pytest.raises(ValueError):
        claude_r1_oracle._safe_inputs()


def test_passfile_path_crosses_admission_but_never_a_password(monkeypatch):
    monkeypatch.setattr(claude_r1_oracle, 'PGPASSFILE', '/home/tester/.pgpass')
    argv = claude_r1_oracle._env_argv('aajoint-test')
    assert 'PGPASSFILE=/home/tester/.pgpass' in argv
    assert not any('password' in item.lower() for item in argv)
    monkeypatch.setattr(claude_r1_oracle, 'PGPASSFILE', 'relative; rm -rf /')
    with pytest.raises(ValueError):
        claude_r1_oracle._safe_inputs()


def test_runner_forwards_only_paths_for_driver_inputs():
    import inspect

    source = inspect.getsource(runner.owned_env)
    for name in ('AA_JOINT_SERVER_URL', 'AA_JOINT_SERVER_CREDENTIALS', 'AA_JOINT_DESKTOP_EXE', 'AA_JOINT_PGPASSFILE'):
        assert name in source
    assert 'PASSWORD' not in source


def _capture_preflight(monkeypatch, tmp_path):
    from experiments.a8_joint_acceptance import ssh_trust
    seen = {}
    monkeypatch.setattr(ssh_trust, 'resolve', lambda target, env=None: {'config': '/c'})
    monkeypatch.setattr(ssh_trust, 'argv', lambda target, remote, env=None: seen.setdefault('remote', remote) and ['ssh'])

    class Evidence:
        root = tmp_path

        def run(self, label, argv, **kwargs):
            return {'exitCode': 0}
    return Evidence(), seen


def test_remote_preflight_forwards_service_parameters_not_defaults(monkeypatch, tmp_path):
    for name, value in {'AA_JOINT_TEST_DATABASE': 'aa_joint_test_int', 'AA_JOINT_PG_HOSTPORT': '127.0.0.1:56501',
                        'AA_JOINT_PG_USER': 'aa_joint', 'AA_JOINT_PGPASSFILE': '/home/op/.pgpass',
                        'AA_JOINT_REDIS_PORT': '56502', 'AA_JOINT_REMOTE_PATH': '/opt/tools/bin'}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv('AA_JOINT_ADMISSION', raising=False)
    evidence, seen = _capture_preflight(monkeypatch, tmp_path)
    assert runner.oracle_preflight(evidence, 'arm-target', '/srv/aa') is True
    for fragment in ('AA_JOINT_TEST_DATABASE=aa_joint_test_int', 'AA_JOINT_PG_USER=aa_joint',
                     'AA_JOINT_PGPASSFILE=/home/op/.pgpass', 'AA_JOINT_REDIS_PORT=56502',
                     'AA_JOINT_ORACLE_ROOT=/srv/aa', 'PATH=/opt/tools/bin:'):
        assert fragment in seen['remote']


@pytest.mark.parametrize('bad', ['x; rm -rf /', 'a b', '$(id)'])
def test_remote_preflight_refuses_unsafe_parameter_values(monkeypatch, tmp_path, bad):
    monkeypatch.setenv('AA_JOINT_TEST_DATABASE', bad)
    evidence, _seen = _capture_preflight(monkeypatch, tmp_path)
    assert runner.oracle_preflight(evidence, 'arm-target', '/srv/aa') is False


# ---------------- desktop: official package identity (logic; Windows proves the real thing) ----
DN = 'CN=Test Publisher, O=Test, C=US'


# Real official structure (2026-12-09): three Application entries; ChatGPT.exe is the main client.
OFFICIAL_APPS = (('App', 'app\\ChatGPT.exe'), ('ExtensionHost', 'app\\resources\\extension-host.exe'),
                 ('CommandRunner', 'app\\resources\\codex-command-runner.exe'))


def _blockmap_file(location, relative, data):
    import base64
    import hashlib

    path = location / relative.replace('\\', '/')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    blocks = ''.join(f'<Block Hash="{base64.b64encode(hashlib.sha256(data[i:i + 65536]).digest()).decode()}" Size="1"/>'
                     for i in range(0, len(data), 65536))
    return path, f'<File Name="{relative}" Size="{len(data)}" LfhSize="1">{blocks}</File>'


def _manifest(apps):
    entries = ''.join(f'<Application Id="{app_id}" Executable="{exe}"/>' for app_id, exe in apps)
    return (f'<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10">'
            f'<Applications>{entries}</Applications></Package>').encode()


def _package_fixture(tmp_path, monkeypatch, *, size=200_000, apps=OFFICIAL_APPS):
    import os

    monkeypatch.setattr(claude_desktop, 'EXPECTED_PACKAGE',
                        {'Name': 'OpenAI.Codex', 'PublisherId': claude_desktop.publisher_id(DN)})
    monkeypatch.setattr(claude_desktop, 'EXPECTED_VERSION', '26.1201.5006.0')
    location = tmp_path / 'WindowsApps' / 'OpenAI.Codex_x64'
    files = {}
    xml = []
    for _app_id, relative in {(a, e) for a, e in apps}:
        if relative in files:
            continue
        files[relative], entry = _blockmap_file(location, relative, os.urandom(size))
        xml.append(entry)
    blockmap = ('<BlockMap xmlns="http://schemas.microsoft.com/appx/2010/blockmap" HashMethod="sha256">'
                + ''.join(xml) + '</BlockMap>').encode()
    package = {'Name': 'OpenAI.Codex', 'Version': '26.1201.5006.0', 'Publisher': DN,
               'PublisherId': claude_desktop.publisher_id(DN), 'SignatureKind': 'Store', 'Status': 'Ok',
               'InstallLocation': str(location), 'PackageFullName': 'OpenAI.Codex_26.1201.5006.0_x64__x'}
    return package, _manifest(apps), blockmap, files.get('app\\ChatGPT.exe'), files


def test_publisher_id_matches_windows_derivation():
    assert claude_desktop.publisher_id(
        'CN=Microsoft Corporation, O=Microsoft Corporation, L=Redmond, S=Washington, C=US') == '8wekyb3d8bbwe'
    assert claude_desktop.EXPECTED_PACKAGE['PublisherId'] == '2p2nqsd0c76g0'


def test_verified_official_package_passes_and_records_evidence(tmp_path, monkeypatch):
    package, manifest, blockmap, exe, _files = _package_fixture(tmp_path, monkeypatch)
    report = claude_desktop.verify_desktop_identity(package, manifest, blockmap, exe, {'Status': 'Valid'})
    assert report['blockMapVerified'] and report['manifestEntry'] == 'app/ChatGPT.exe' and len(report['sha256']) == 64
    assert report['application']['applicationId'] == 'App'
    assert report['application']['declaredApplications'] == ['App', 'ExtensionHost', 'CommandRunner']


@pytest.mark.parametrize('field,value', [
    ('Name', 'Evil.Codex'), ('Version', '26.1201.5005.0'), ('Publisher', 'CN=Someone Else'),
    ('PublisherId', 'aaaaaaaaaaaaa'), ('SignatureKind', 'Developer'), ('SignatureKind', 'None'),
    ('Status', 'Modified'), ('InstallLocation', ''),
])
def test_wrong_package_identity_fails(tmp_path, monkeypatch, field, value):
    package, manifest, blockmap, exe, _files = _package_fixture(tmp_path, monkeypatch)
    package[field] = value
    with pytest.raises(claude_desktop.DesktopIdentityError):
        claude_desktop.verify_desktop_identity(package, manifest, blockmap, exe)


def test_missing_package_fails():
    with pytest.raises(claude_desktop.DesktopIdentityError):
        claude_desktop.check_package(None)


def test_arbitrary_exe_outside_install_location_fails(tmp_path, monkeypatch):
    package, manifest, blockmap, exe, _files = _package_fixture(tmp_path, monkeypatch)
    other = tmp_path / 'ChatGPT.exe'
    other.write_bytes(exe.read_bytes())          # identical bytes, wrong place
    with pytest.raises(claude_desktop.DesktopIdentityError, match='outside'):
        claude_desktop.verify_desktop_identity(package, manifest, blockmap, other)


def test_other_file_inside_package_is_not_the_application(tmp_path, monkeypatch):
    package, manifest, blockmap, exe, _files = _package_fixture(tmp_path, monkeypatch)
    helper = exe.parent / 'helper.exe'
    helper.write_bytes(b'x')
    with pytest.raises(claude_desktop.DesktopIdentityError, match='not a package application entry'):
        claude_desktop.verify_desktop_identity(package, manifest, blockmap, helper)


@pytest.mark.parametrize('change', ['flip-byte', 'truncate', 'append'])
def test_replaced_or_modified_file_fails_block_map(tmp_path, monkeypatch, change):
    package, manifest, blockmap, exe, _files = _package_fixture(tmp_path, monkeypatch)
    data = bytearray(exe.read_bytes())
    if change == 'flip-byte':
        data[100_000] ^= 1
    elif change == 'truncate':
        data = data[:-1]
    else:
        data += b'\0'
    exe.write_bytes(bytes(data))
    with pytest.raises(claude_desktop.DesktopIdentityError, match='block map'):
        claude_desktop.verify_desktop_identity(package, manifest, blockmap, exe)


@pytest.mark.parametrize('status', ['HashMismatch', 'NotTrusted', 'UnknownError'])
def test_untrusted_authenticode_fails(tmp_path, monkeypatch, status):
    package, manifest, blockmap, exe, _files = _package_fixture(tmp_path, monkeypatch)
    with pytest.raises(claude_desktop.DesktopIdentityError, match='Authenticode'):
        claude_desktop.verify_desktop_identity(package, manifest, blockmap, exe, {'Status': status})


def test_launch_path_always_goes_through_identity_verification():
    import inspect

    source = inspect.getsource(claude_desktop.start_desktop)
    assert source.index('verify_desktop_identity') < source.index('OwnedCommand(')
    assert "identity['executable']" in source and 'launched process is not the verified official executable' in source


# ---------------- faults: real account transitions, bounded, no Enter ----------------
class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def _run_transitions(states, timeout=30):
    clock, prompts, it = FakeClock(), [], iter(states)
    last = {'value': None}

    def sampler():
        last['value'] = next(it, last['value'])
        return dict(last['value'])
    report = claude_faults.account_transitions(sampler, prompts.append, timeout=timeout, poll=5,
                                               clock=clock, sleep=clock.sleep)
    return report, prompts


A = {'loggedIn': True, 'accountKey': 'a' * 64}
B = {'loggedIn': True, 'accountKey': 'b' * 64}
OUT = {'loggedIn': False, 'accountKey': None}


def test_full_observed_sequence_passes():
    report, prompts = _run_transitions([A, A, OUT, OUT, A, B, A])
    assert report['verdict'] == 'PASS' and report['distinctAccounts'] is True
    assert set(report['steps']) == {'baseline', 'logout', 'relogin-same', 'switch-other', 'restore'}
    assert len(prompts) == 4


@pytest.mark.parametrize('states,failed', [
    ([A], 'logout'),                                        # nothing happened: account unchanged
    ([A, {'loggedIn': None, 'accountKey': 'unknown'}], 'logout'),  # auth/status failure never counts
    ([A, {'loggedIn': False, 'accountKey': 'a' * 64}], 'logout'),  # client says out, Server still sees A
    ([A, OUT, B], 'relogin-same'),                          # "same account" relogin landed on B
    ([A, OUT, A, A], 'switch-other'),                       # "switch" never changed the account
    ([A, OUT, A, {'loggedIn': True, 'accountKey': 'unknown'}], 'switch-other'),
    ([A, OUT, A, B, B], 'original account not restored'),
])
def test_unobserved_or_wrong_transition_fails(states, failed):
    report, _ = _run_transitions(states)
    assert report['verdict'] == 'FAIL' and failed in report['reason']


def test_no_logged_in_baseline_fails():
    report, prompts = _run_transitions([OUT])
    assert report['verdict'] == 'FAIL' and report['reason'] == 'no logged-in baseline account' and not prompts


def test_wait_is_bounded():
    clock = FakeClock()
    ok, samples = claude_faults.wait_for(lambda: OUT, lambda s: False, timeout=60, poll=5, clock=clock, sleep=clock.sleep)
    assert ok is False and clock.now <= 65 and len(samples) <= 14


def test_faults_driver_has_no_fixed_wait_or_enter():
    import inspect

    source = inspect.getsource(claude_faults)
    assert 'sleep(120)' not in source and 'input(' not in source


def test_login_state_never_reports_unknown_output_as_logged_in(tmp_path):
    script = tmp_path / 'codex'
    script.write_text('#!/bin/sh\necho "error: token refresh failed"\nexit 1\n')
    script.chmod(0o755)
    assert claude_faults.login_state(script) is None
    script.write_text('#!/bin/sh\necho "Not logged in"\nexit 1\n')
    assert claude_faults.login_state(script) is False
    script.write_text('#!/bin/sh\necho "Logged in using ChatGPT"\n')
    assert claude_faults.login_state(script) is True


# ---------------- P0: no other account's private paths; explicit interpreters ----------------
def test_drivers_and_tools_reference_no_private_account_paths():
    files = [REPO / 'experiments/a8_joint_acceptance' / name for name in
             ('claude_r1_oracle.py', 'claude_a12_files.py', 'claude_desktop.py', 'claude_faults.py', 'runner.py')]
    files += [REPO / 'experiments/pr1_integrated' / name for name in ('arm_readiness.sh', 'build_accept_env.sh', 'run_dsh_plugin_tests.sh')]
    for path in files:
        text = path.read_text(encoding='utf-8')
        for forbidden in ('/var/lib/ai-agents', '.ui-final-claude', 'aa-claude', 'redis-cli'):
            assert forbidden not in text, (path.name, forbidden)


def test_interpreters_are_explicit_absolute_venvs(monkeypatch):
    monkeypatch.setattr(claude_r1_oracle, 'TARGET', 'arm')
    monkeypatch.setattr(claude_r1_oracle, 'ROOT', '/srv/aa')
    for bad in ('python3', '../other/.venv/bin/python', '/home/x/venv/bin/python;id', '/usr/bin/env'):
        monkeypatch.setattr(claude_r1_oracle, 'SERVER_PYTHON', bad)
        with pytest.raises(ValueError):
            claude_r1_oracle._safe_inputs()
    monkeypatch.setattr(claude_r1_oracle, 'SERVER_PYTHON', '/home/op/aa-pr1-accept/venv-server/bin/python')
    claude_r1_oracle._safe_inputs()


def test_suite_commands_use_the_named_interpreter(monkeypatch):
    import inspect

    from experiments.a8_joint_acceptance import claude_a12_files
    for module in (claude_r1_oracle, claude_a12_files):
        source = inspect.getsource(module)
        assert '".venv/bin/python", "-m"' not in source and '".venv/bin/python", "-c"' not in source


# ---------------- build_accept_env.sh: argument checks, verify and safe cleanup ----------------
def _build_script(*args):
    import subprocess

    script = REPO / 'experiments/pr1_integrated/build_accept_env.sh'
    return subprocess.run(['bash', str(script), *args], capture_output=True, text=True, timeout=60, check=False)


def test_build_requires_a_full_commit_and_absolute_dir(tmp_path):
    assert _build_script('build', 'main', str(tmp_path / 'env')).returncode != 0
    assert _build_script('build', 'a' * 40, 'relative/env').returncode != 0


def test_build_refuses_an_existing_foreign_directory(tmp_path):
    target = tmp_path / 'env'
    target.mkdir()
    (target / 'keep.txt').write_text('user data')
    result = _build_script('build', 'a' * 40, str(target))
    assert result.returncode != 0 and (target / 'keep.txt').exists()


def test_verify_refuses_incomplete_environment(tmp_path):
    target = tmp_path / 'env'
    target.mkdir()
    (target / '.aa-pr1-accept-env').touch()
    (target / 'env.json').write_text('{"complete": false}')
    result = _build_script('verify', str(target))
    assert result.returncode != 0 and 'incomplete' in result.stdout


def test_clean_only_removes_marked_environments(tmp_path):
    foreign = tmp_path / 'foreign'
    foreign.mkdir()
    assert _build_script('clean', str(foreign)).returncode != 0 and foreign.exists()
    ours = tmp_path / 'ours'
    ours.mkdir()
    (ours / '.aa-pr1-accept-env').touch()
    assert _build_script('clean', str(ours)).returncode == 0 and not ours.exists()



# ---------------- desktop: multi-entry official manifest ----------------
@pytest.mark.parametrize('relative', ['app\\resources\\extension-host.exe', 'app\\resources\\codex-command-runner.exe'])
def test_extension_host_and_command_runner_are_never_the_desktop(tmp_path, monkeypatch, relative):
    package, manifest, blockmap, _exe, files = _package_fixture(tmp_path, monkeypatch)
    with pytest.raises(claude_desktop.DesktopIdentityError, match='not the main desktop program'):
        claude_desktop.verify_desktop_identity(package, manifest, blockmap, files[relative])


def test_main_entry_is_matched_not_taken_first(tmp_path, monkeypatch):
    apps = (OFFICIAL_APPS[1], OFFICIAL_APPS[2], OFFICIAL_APPS[0])   # main declared last
    package, manifest, blockmap, exe, _files = _package_fixture(tmp_path, monkeypatch, apps=apps)
    assert claude_desktop.verify_desktop_identity(package, manifest, blockmap, exe)['application']['applicationId'] == 'App'


def test_duplicate_matching_entries_fail(tmp_path, monkeypatch):
    apps = OFFICIAL_APPS + (('App2', 'app\\ChatGPT.exe'),)
    package, manifest, blockmap, exe, _files = _package_fixture(tmp_path, monkeypatch, apps=apps)
    with pytest.raises(claude_desktop.DesktopIdentityError, match='more than one'):
        claude_desktop.verify_desktop_identity(package, manifest, blockmap, exe)


def test_package_without_the_main_program_fails(tmp_path, monkeypatch):
    package, manifest, blockmap, _exe, files = _package_fixture(tmp_path, monkeypatch, apps=OFFICIAL_APPS[1:])
    with pytest.raises(claude_desktop.DesktopIdentityError):
        claude_desktop.verify_desktop_identity(package, manifest, blockmap, files['app\\resources\\extension-host.exe'])


def test_main_program_name_is_pinned():
    assert claude_desktop.MAIN_EXECUTABLE == 'app/ChatGPT.exe'


# ---------------- desktop: isolation from the user's everyday Codex ----------------
def test_running_everyday_desktop_blocks_and_kills_nothing(tmp_path):
    location = tmp_path / 'pkg'
    (location / 'app').mkdir(parents=True)
    procs = [{'pid': 41, 'exe': str(location / 'app' / 'ChatGPT.exe')}, {'pid': 7, 'exe': '/usr/bin/other'}]
    assert claude_desktop.running_package_processes(location, procs) == [41]
    with pytest.raises(claude_desktop.DesktopIsolationBlocked, match='nothing was terminated'):
        claude_desktop.isolation_preflight(location, procs, pipe_exists=False)


def test_existing_ipc_router_blocks(tmp_path):
    with pytest.raises(claude_desktop.DesktopIsolationBlocked, match='IPC router'):
        claude_desktop.isolation_preflight(tmp_path, [], pipe_exists=True)
    claude_desktop.isolation_preflight(tmp_path, [], pipe_exists=False)


def test_launched_instance_must_use_isolated_codex_home(tmp_path):
    home = tmp_path / 'codex'
    home.mkdir()
    assert claude_desktop.launched_codex_home(1, home, lambda pid: {'CODEX_HOME': str(home)})
    for environ in ({}, {'CODEX_HOME': str(tmp_path / 'daily')}):
        with pytest.raises(claude_desktop.DesktopIsolationBlocked):
            claude_desktop.launched_codex_home(1, home, lambda pid, e=environ: e)

    def unreadable(pid):
        raise PermissionError
    with pytest.raises(claude_desktop.DesktopIsolationBlocked):
        claude_desktop.launched_codex_home(1, home, unreadable)


@pytest.mark.parametrize('module', [claude_desktop, claude_faults])
def test_isolation_failure_is_reported_blocked_not_fail(tmp_path, monkeypatch, module):
    import os

    class WindowsOs:  # only the drivers' view of os.name changes; pathlib is untouched
        name = 'nt'

        def __getattr__(self, attr):
            return getattr(os, attr)

    def blocked():
        raise claude_desktop.DesktopIsolationBlocked('everyday desktop running')
    monkeypatch.setattr(claude_desktop, 'os', WindowsOs())
    monkeypatch.setattr(claude_faults, 'os', WindowsOs())
    monkeypatch.setattr(claude_desktop, 'config', blocked)
    receipt = tmp_path / 'r.json'
    assert module.run(tmp_path, receipt, 'run') == 1
    results = json.loads(receipt.read_text())['results']
    assert all(item['status'] == 'BLOCKED' for item in results.values())


# ---------------- Windows account: authorised account only ----------------
def test_authorised_account_is_pinned_identically_in_runner_and_ps1():
    ps1 = (REPO / 'experiments/a8_joint_acceptance/windows-full-acceptance.ps1').read_text(encoding='utf-8')
    assert runner.AUTHORIZED_WINDOWS_ACCOUNT == 'CIRCLEPC\\Circl'
    assert "$AuthorizedAccount = 'CIRCLEPC\\Circl'" in ps1 and '-ine $AuthorizedAccount' in ps1
    assert "[ValidateSet('Single','Dual')][string]$AccountMode" in ps1


def test_no_codextest_requirement_remains():
    for path in (REPO / 'experiments/a8_joint_acceptance').glob('*'):
        if path.suffix in {'.py', '.ps1'} and path.name != 'test_claude_joint_drivers.py':
            text = path.read_text(encoding='utf-8')
            assert "'CodexTest'" not in text and "'codextest'" not in text, path.name


# ---------------- faults: single-account mode ----------------
def _run_single(states, timeout=30):
    clock, prompts, it = FakeClock(), [], iter(states)
    last = {'value': None}

    def sampler():
        last['value'] = next(it, last['value'])
        return dict(last['value'])
    report = claude_faults.account_transitions(sampler, prompts.append, 'single', timeout=timeout, poll=5,
                                               clock=clock, sleep=clock.sleep)
    return report, prompts


def test_single_account_flow_passes_with_explicit_not_run_items():
    report, prompts = _run_single([A, OUT, A, A, A])
    assert report['verdict'] == 'PASS' and report['mode'] == 'single'
    assert set(report['steps']) == {'baseline', 'logout', 'relogin-same', 'consistency'}
    assert [n['item'] for n in report['notRun']] == ['account-switch-other', 'account-restore']
    assert all(n['reason'] == 'single-account-user-exception' for n in report['notRun'])
    assert len(prompts) == 2 and not any('另一个' in p for p in prompts)


@pytest.mark.parametrize('states,failed', [
    ([A], 'logout'),
    ([A, {'loggedIn': None, 'accountKey': 'unknown'}], 'logout'),
    ([A, OUT, B], 'relogin-same'),
    ([A, OUT, A, {'loggedIn': True, 'accountKey': 'unknown'}], 'do not agree'),
])
def test_single_account_unobserved_or_wrong_steps_fail(states, failed):
    report, _ = _run_single(states)
    assert report['verdict'] == 'FAIL' and failed in report['reason']


def test_dual_mode_never_reports_not_run():
    report, _ = _run_transitions([A, A, OUT, OUT, A, B, A])
    assert report['verdict'] == 'PASS' and report['notRun'] == []


def test_account_mode_must_be_explicit(monkeypatch):
    monkeypatch.delenv('AA_JOINT_ACCOUNT_MODE', raising=False)
    with pytest.raises(ValueError):
        claude_faults.account_mode()
    monkeypatch.setenv('AA_JOINT_ACCOUNT_MODE', 'none')
    with pytest.raises(ValueError):
        claude_faults.account_mode()
    monkeypatch.setenv('AA_JOINT_ACCOUNT_MODE', 'single')
    assert claude_faults.account_mode() == 'single'


# ---------------- gate: real PASS vs automated vs NOT RUN ----------------
class _Ev:
    def __init__(self):
        self.not_run, self.automated = [], {}


NR = [{'item': 'account-switch-other', 'reason': 'single-account-user-exception'},
      {'item': 'account-restore', 'reason': 'single-account-user-exception'}]
AUTO = {'status': 'PASS', 'provenance': 'automated'}


def test_gate_accepts_single_account_exception_only_with_passing_automation(monkeypatch):
    monkeypatch.setenv('AA_JOINT_ACCOUNT_MODE', 'single')
    ev = _Ev()
    assert runner.accept_exceptions(ev, 'faults', {'notRun': NR, 'automated': AUTO}) is True
    assert len(ev.not_run) == 2 and ev.automated['faults'] == AUTO


@pytest.mark.parametrize('mode,key,not_run,automated', [
    ('dual', 'faults', NR, AUTO),                                                  # exception outside single mode
    ('single', 'desktop', NR, AUTO),                                               # other driver
    ('single', 'faults', [{'item': 'recovery', 'reason': 'single-account-user-exception'}], AUTO),
    ('single', 'faults', [{'item': 'account-restore', 'reason': 'skipped'}], AUTO),  # wrong reason
    ('single', 'faults', NR, {'status': 'FAIL', 'provenance': 'automated'}),       # automation failed
    ('single', 'faults', NR, None),                                                # automation missing
    ('single', 'faults', NR, {'status': 'PASS', 'provenance': 'real'}),            # automation passed off as real
])
def test_gate_refuses_any_other_not_run(monkeypatch, mode, key, not_run, automated):
    monkeypatch.setenv('AA_JOINT_ACCOUNT_MODE', mode)
    assert runner.accept_exceptions(_Ev(), key, {'notRun': not_run, 'automated': automated}) is False


def test_gate_without_exceptions_is_unchanged(monkeypatch):
    monkeypatch.delenv('AA_JOINT_ACCOUNT_MODE', raising=False)
    assert runner.accept_exceptions(_Ev(), 'oracle', {}) is True
