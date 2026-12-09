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


def _package_fixture(tmp_path, monkeypatch, *, size=200_000):
    import base64
    import hashlib
    import os

    monkeypatch.setattr(claude_desktop, 'EXPECTED_PACKAGE',
                        {'Name': 'OpenAI.Codex', 'PublisherId': claude_desktop.publisher_id(DN)})
    monkeypatch.setattr(claude_desktop, 'EXPECTED_VERSION', '26.1201.5006.0')
    location = tmp_path / 'WindowsApps' / 'OpenAI.Codex_x64'
    (location / 'app').mkdir(parents=True)
    exe = location / 'app' / 'Codex.exe'
    exe.write_bytes(os.urandom(size))
    data = exe.read_bytes()
    blocks = ''.join(f'<Block Hash="{base64.b64encode(hashlib.sha256(data[i:i + 65536]).digest()).decode()}" Size="1"/>'
                     for i in range(0, len(data), 65536))
    blockmap = (f'<BlockMap xmlns="http://schemas.microsoft.com/appx/2010/blockmap" HashMethod="sha256">'
                f'<File Name="app\\Codex.exe" Size="{len(data)}" LfhSize="1">{blocks}</File></BlockMap>').encode()
    manifest = (b'<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10">'
                b'<Applications><Application Id="App" Executable="app\\Codex.exe"/></Applications></Package>')
    package = {'Name': 'OpenAI.Codex', 'Version': '26.1201.5006.0', 'Publisher': DN,
               'PublisherId': claude_desktop.publisher_id(DN), 'SignatureKind': 'Store', 'Status': 'Ok',
               'InstallLocation': str(location), 'PackageFullName': 'OpenAI.Codex_26.1201.5006.0_x64__x'}
    return package, manifest, blockmap, exe


def test_publisher_id_matches_windows_derivation():
    assert claude_desktop.publisher_id(
        'CN=Microsoft Corporation, O=Microsoft Corporation, L=Redmond, S=Washington, C=US') == '8wekyb3d8bbwe'
    assert claude_desktop.EXPECTED_PACKAGE['PublisherId'] == '2p2nqsd0c76g0'


def test_verified_official_package_passes_and_records_evidence(tmp_path, monkeypatch):
    package, manifest, blockmap, exe = _package_fixture(tmp_path, monkeypatch)
    report = claude_desktop.verify_desktop_identity(package, manifest, blockmap, exe, {'Status': 'Valid'})
    assert report['blockMapVerified'] and report['manifestEntry'] == 'app/Codex.exe' and len(report['sha256']) == 64


@pytest.mark.parametrize('field,value', [
    ('Name', 'Evil.Codex'), ('Version', '26.1201.5005.0'), ('Publisher', 'CN=Someone Else'),
    ('PublisherId', 'aaaaaaaaaaaaa'), ('SignatureKind', 'Developer'), ('SignatureKind', 'None'),
    ('Status', 'Modified'), ('InstallLocation', ''),
])
def test_wrong_package_identity_fails(tmp_path, monkeypatch, field, value):
    package, manifest, blockmap, exe = _package_fixture(tmp_path, monkeypatch)
    package[field] = value
    with pytest.raises(claude_desktop.DesktopIdentityError):
        claude_desktop.verify_desktop_identity(package, manifest, blockmap, exe)


def test_missing_package_fails():
    with pytest.raises(claude_desktop.DesktopIdentityError):
        claude_desktop.check_package(None)


def test_arbitrary_exe_outside_install_location_fails(tmp_path, monkeypatch):
    package, manifest, blockmap, exe = _package_fixture(tmp_path, monkeypatch)
    other = tmp_path / 'Codex.exe'
    other.write_bytes(exe.read_bytes())          # identical bytes, wrong place
    with pytest.raises(claude_desktop.DesktopIdentityError, match='outside'):
        claude_desktop.verify_desktop_identity(package, manifest, blockmap, other)


def test_other_file_inside_package_is_not_the_application(tmp_path, monkeypatch):
    package, manifest, blockmap, exe = _package_fixture(tmp_path, monkeypatch)
    helper = exe.parent / 'helper.exe'
    helper.write_bytes(b'x')
    with pytest.raises(claude_desktop.DesktopIdentityError, match='application entry'):
        claude_desktop.verify_desktop_identity(package, manifest, blockmap, helper)


@pytest.mark.parametrize('change', ['flip-byte', 'truncate', 'append'])
def test_replaced_or_modified_file_fails_block_map(tmp_path, monkeypatch, change):
    package, manifest, blockmap, exe = _package_fixture(tmp_path, monkeypatch)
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
    package, manifest, blockmap, exe = _package_fixture(tmp_path, monkeypatch)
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
    files += [REPO / 'experiments/pr1_integrated' / name for name in ('arm_readiness.sh', 'build_accept_env.sh')]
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
