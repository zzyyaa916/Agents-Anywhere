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
