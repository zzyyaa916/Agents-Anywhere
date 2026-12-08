"""Independent negative checks; no product edits, DB access or unadmitted heavy execution.

Run with the B3 or TA-01 source checkout first on PYTHONPATH. The admission
case intercepts the dispatch BEFORE any command is launched. It is evidence
of the source branch, not a real bypass or acceptance result.
"""
import sys

import pytest


def test_b3_explicit_known_hosts_path_with_spaces(tmp_path):
    from experiments.a8_joint_acceptance import ssh_trust

    directory = tmp_path / 'SSH Trust Files'
    directory.mkdir()
    identity = directory / 'identity'
    known = directory / 'known_hosts'
    identity.write_text('placeholder only; never used for authentication')
    known.write_text('')
    config = directory / 'ssh_config'
    config.write_text(f'Host audit-host\n  HostName 127.0.0.1\n  IdentitiesOnly yes\n'
                      f'  IdentityFile "{identity}"\n  UserKnownHostsFile "{known}"\n')
    facts = ssh_trust.resolve('audit-host', {'PATH': '/usr/bin:/bin', 'AA_JOINT_SSH_CONFIG': str(config)})
    assert facts['knownHostsFiles'] == [str(known)]


def test_ta01_linux_default_transport_must_not_dispatch_unadmitted_tests(tmp_path, monkeypatch):
    from experiments.a8_joint_acceptance import claude_a12_files as files
    from experiments.a8_joint_acceptance import claude_r1_oracle as oracle

    if sys.platform == 'win32':
        pytest.skip('this case inspects the Linux admission boundary')
    monkeypatch.setattr(oracle, 'TRANSPORT', 'ssh')
    monkeypatch.setattr(oracle, 'ROOT', str(oracle.REPO))

    def forbidden(*args, **kwargs):
        pytest.fail('Linux default ssh path dispatched local pytest without aa-task-run; intercepted before launch')

    def admitted(stem):
        out, err = stem.with_suffix('.stdout.log'), stem.with_suffix('.stderr.log')
        out.write_text('fixture; Windows boundary tests not executed')
        err.write_text('')
        return {'exitCode': 0, 'logs': [out.name, err.name], 'sha256': {}, 'argv': []}

    monkeypatch.setattr(files, '_local', forbidden)
    monkeypatch.setattr(files, '_admitted_connector', admitted)
    monkeypatch.setattr(oracle, '_ssh', lambda *a, **k: {
        'exitCode': 1, 'logs': [], 'sha256': {}, 'argv': [], 'remoteCleanup': 'not_needed'})
    assert files.run(tmp_path / 'receipt.json') == 1  # no actual network, PG, or Connector process
