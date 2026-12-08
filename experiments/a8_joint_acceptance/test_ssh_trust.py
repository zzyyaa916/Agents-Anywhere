"""B3-03: explicit SSH trust source against a real throwaway sshd. Author: Claude Code.

Every key here is generated per test in tmp_path; no user key, known_hosts or
config is read. Scenarios: normal connection, missing config, missing identity,
missing known_hosts, mismatched host key, unknown host, and an attempt to relax
host key checking from the config.
"""
import getpass
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest

from experiments.a8_joint_acceptance import ssh_trust

SSHD = shutil.which('sshd') or '/usr/sbin/sshd'
pytestmark = pytest.mark.skipif(not (Path(SSHD).is_file() and shutil.which('ssh-keygen')),
                                reason='OpenSSH server/keygen not installed')


def keygen(path):
    subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-f', str(path)], check=True)


@pytest.fixture
def lab(tmp_path):
    for name in ('host', 'other_host', 'client'):
        keygen(tmp_path / name)
    (tmp_path / 'authorized_keys').write_text((tmp_path / 'client.pub').read_text())
    os.chmod(tmp_path, 0o700)
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    (tmp_path / 'sshd_config').write_text(
        f'Port {port}\nListenAddress 127.0.0.1\nHostKey {tmp_path}/host\nPidFile {tmp_path}/sshd.pid\n'
        f'AuthorizedKeysFile {tmp_path}/authorized_keys\nPasswordAuthentication no\n'
        'KbdInteractiveAuthentication no\nUsePAM no\nStrictModes no\n')
    server = subprocess.Popen([SSHD, '-D', '-e', '-f', str(tmp_path / 'sshd_config')],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        with socket.socket() as attempt:
            if attempt.connect_ex(('127.0.0.1', port)) == 0:
                break
        time.sleep(0.1)
    else:
        server.kill()
        pytest.skip('unprivileged sshd could not listen here')
    host_pub = (tmp_path / 'host.pub').read_text().split()
    (tmp_path / 'known_hosts').write_text(f'[127.0.0.1]:{port} {host_pub[0]} {host_pub[1]}\n')
    other = (tmp_path / 'other_host.pub').read_text().split()
    (tmp_path / 'wrong_known_hosts').write_text(f'[127.0.0.1]:{port} {other[0]} {other[1]}\n')
    (tmp_path / 'empty_known_hosts').write_text('')
    home = tmp_path / 'isolated-home'  # mimics the runner's isolated HOME/USERPROFILE
    home.mkdir()
    yield {'dir': tmp_path, 'port': port, 'home': home}
    server.terminate()
    server.wait(10)


def config(lab, *, identity='client', known='known_hosts', extra=''):
    path = lab['dir'] / ('ssh_config-' + identity + '-' + known)
    path.write_text(f'Host aa-joint-test\n  HostName 127.0.0.1\n  Port {lab["port"]}\n  User {getpass.getuser()}\n'
                    f'  IdentityFile {lab["dir"]}/{identity}\n  IdentitiesOnly yes\n'
                    f'  UserKnownHostsFile {lab["dir"]}/{known}\n  GlobalKnownHostsFile /dev/null\n{extra}')
    return path


def env(lab, cfg):
    result = {'PATH': os.environ['PATH'], 'HOME': str(lab['home']), 'USERPROFILE': str(lab['home'])}
    if cfg is not None:
        result[ssh_trust.VARIABLE] = str(cfg)
    return result


def connect(lab, cfg):
    argv = ssh_trust.argv('aa-joint-test', 'echo trust-ok', env(lab, cfg))
    return subprocess.run(argv, capture_output=True, text=True, timeout=30, env=env(lab, cfg), check=False)


def test_normal_connection_uses_only_the_named_config(lab):
    facts = ssh_trust.resolve('aa-joint-test', env(lab, config(lab)))
    assert facts['keyMaterialRead'] is False and facts['strictHostKeyChecking'] == 'yes'
    argv = ssh_trust.argv('aa-joint-test', 'true', env(lab, config(lab)))
    assert 'StrictHostKeyChecking=yes' in argv and '-F' in argv
    result = connect(lab, config(lab))
    assert result.returncode == 0 and result.stdout.strip() == 'trust-ok'


@pytest.mark.parametrize('cfg', [None, 'relative/ssh_config', '/nonexistent/ssh_config'])
def test_config_missing_is_refused_before_connecting(lab, cfg):
    with pytest.raises(ssh_trust.SshTrustError, match='config-missing'):
        ssh_trust.argv('aa-joint-test', 'true', env(lab, cfg))


def test_identity_missing_is_refused(lab):
    with pytest.raises(ssh_trust.SshTrustError, match='identity-missing'):
        ssh_trust.argv('aa-joint-test', 'true', env(lab, config(lab, identity='absent')))


def test_known_hosts_missing_is_refused(lab):
    with pytest.raises(ssh_trust.SshTrustError, match='known-hosts-missing'):
        ssh_trust.argv('aa-joint-test', 'true', env(lab, config(lab, known='absent')))


def test_agent_identity_must_be_pinned(lab):
    cfg = config(lab)
    cfg.write_text(cfg.read_text().replace('IdentitiesOnly yes', 'IdentitiesOnly no'))
    with pytest.raises(ssh_trust.SshTrustError, match='agent-identity-not-pinned'):
        ssh_trust.argv('aa-joint-test', 'true', env(lab, cfg))


def test_host_key_mismatch_is_refused_and_not_learned(lab):
    before = (lab['dir'] / 'wrong_known_hosts').read_bytes()
    result = connect(lab, config(lab, known='wrong_known_hosts'))
    assert result.returncode == 255 and 'trust-ok' not in result.stdout
    assert 'host key' in result.stderr.lower()
    assert (lab['dir'] / 'wrong_known_hosts').read_bytes() == before


def test_unknown_host_is_not_trusted_automatically(lab):
    result = connect(lab, config(lab, known='empty_known_hosts'))
    assert result.returncode == 255 and 'trust-ok' not in result.stdout
    assert (lab['dir'] / 'empty_known_hosts').read_bytes() == b''


def test_config_cannot_disable_host_key_checking(lab):
    cfg = config(lab, known='empty_known_hosts', extra='  StrictHostKeyChecking no\n')
    assert ssh_trust.resolve('aa-joint-test', env(lab, cfg))['strictHostKeyChecking'] == 'yes'
    result = connect(lab, cfg)
    assert result.returncode == 255 and (lab['dir'] / 'empty_known_hosts').read_bytes() == b''
