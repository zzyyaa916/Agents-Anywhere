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


# --- d646c299 P3: known_hosts / identity paths containing spaces -------------------------

def spaced(lab, *, known_name='known_hosts', extra_known='', quote=True, extra=''):
    """Copy the lab's trust files into a directory whose name contains spaces."""
    directory = lab['dir'] / 'SSH Trust Files'
    directory.mkdir(exist_ok=True)
    for name in ('client', 'known_hosts', 'wrong_known_hosts', 'empty_known_hosts'):
        target = directory / name
        if not target.exists():
            target.write_bytes((lab['dir'] / name).read_bytes())
            os.chmod(target, 0o600)
    q = '"' if quote else ''
    path = directory / ('ssh_config-' + known_name + ('-q' if quote else '-u'))
    path.write_text(f'Host aa-joint-test\n  HostName 127.0.0.1\n  Port {lab["port"]}\n  User {getpass.getuser()}\n'
                    f'  IdentityFile "{directory}/client"\n  IdentitiesOnly yes\n'
                    f'  UserKnownHostsFile {extra_known}{q}{directory}/{known_name}{q}\n'
                    f'  GlobalKnownHostsFile /dev/null\n{extra}')
    return path, directory


def test_spaced_paths_resolve_and_connect(lab):
    cfg, directory = spaced(lab)
    facts = ssh_trust.resolve('aa-joint-test', env(lab, cfg))
    assert facts['knownHostsFiles'] == [str(directory / 'known_hosts')]
    assert facts['identityFiles'] == [str(directory / 'client')]
    result = connect(lab, cfg)
    assert result.returncode == 0 and result.stdout.strip() == 'trust-ok'


def test_spaced_path_among_several_known_hosts_files(lab):
    cfg, directory = spaced(lab, extra_known=f'"{lab["dir"]}/absent known_hosts" ')
    assert ssh_trust.resolve('aa-joint-test', env(lab, cfg))['knownHostsFiles'] == [str(directory / 'known_hosts')]
    assert connect(lab, cfg).returncode == 0


def test_unquoted_spaced_path_is_two_files_for_ssh_and_is_refused(lab):
    cfg, _ = spaced(lab, quote=False)
    # ssh reads three words; 'Trust' is not absolute, so the directive is refused outright.
    with pytest.raises(ssh_trust.SshTrustError, match='config-invalid|known-hosts-missing'):
        ssh_trust.resolve('aa-joint-test', env(lab, cfg))


def test_spaced_path_host_key_mismatch_is_refused(lab):
    cfg, directory = spaced(lab, known_name='wrong_known_hosts')
    before = (directory / 'wrong_known_hosts').read_bytes()
    result = connect(lab, cfg)
    assert result.returncode == 255 and 'trust-ok' not in result.stdout
    assert (directory / 'wrong_known_hosts').read_bytes() == before


def test_spaced_path_unknown_host_is_not_trusted(lab):
    cfg, directory = spaced(lab, known_name='empty_known_hosts')
    result = connect(lab, cfg)
    assert result.returncode == 255 and (directory / 'empty_known_hosts').read_bytes() == b''


def test_spaced_path_config_cannot_disable_checking(lab):
    cfg, directory = spaced(lab, known_name='empty_known_hosts', extra='  StrictHostKeyChecking no\n')
    assert connect(lab, cfg).returncode == 255 and (directory / 'empty_known_hosts').read_bytes() == b''


def test_known_hosts_command_is_forbidden(lab):
    cfg, _ = spaced(lab, extra='  KnownHostsCommand /bin/echo %H\n')
    with pytest.raises(ssh_trust.SshTrustError, match='known-hosts-command-forbidden'):
        ssh_trust.resolve('aa-joint-test', env(lab, cfg))


@pytest.mark.parametrize('value', ['~/known_hosts', 'relative/known_hosts'])
def test_non_absolute_known_hosts_is_refused(lab, value):
    cfg = config(lab)
    cfg.write_text(cfg.read_text().replace(f'UserKnownHostsFile {lab["dir"]}/known_hosts', f'UserKnownHostsFile {value}'))
    with pytest.raises(ssh_trust.SshTrustError, match='config-invalid|known-hosts-missing'):
        ssh_trust.resolve('aa-joint-test', env(lab, cfg))


def test_directive_resolved_by_ssh_must_match_the_written_one(lab, monkeypatch):
    """If ssh -G reports something other than what the config names, fail closed."""
    cfg, _ = spaced(lab)
    real = ssh_trust.subprocess.run

    def tampered(argv, **kwargs):
        result = real(argv, **kwargs)
        result.stdout = '\n'.join('userknownhostsfile /elsewhere/known_hosts' if line.startswith('userknownhostsfile ')
                                  else line for line in result.stdout.splitlines())
        return result

    monkeypatch.setattr(ssh_trust.subprocess, 'run', tampered)
    with pytest.raises(ssh_trust.SshTrustError, match='config-invalid'):
        ssh_trust.resolve('aa-joint-test', env(lab, cfg))


@pytest.mark.parametrize('text,expected', [
    ('"/a b/kh" /c', ['/a b/kh', '/c']),
    (r'C:\Users\x\kh', [r'C:\Users\x\kh']),
    (r'"C:\Program Files\ssh\kh"', [r'C:\Program Files\ssh\kh']),
    (r'/a\ b/kh  # comment', ['/a b/kh']),
])
def test_openssh_tokenisation(text, expected):
    assert ssh_trust._split(text) == expected


def test_unterminated_quote_is_invalid():
    with pytest.raises(ssh_trust.SshTrustError, match='config-invalid'):
        ssh_trust._split('"/a b/kh')


def test_audit_d646c299_known_hosts_path_with_spaces(tmp_path):
    """Verbatim reproduction from Codex d646c299 audit_regressions.py (placeholders, ssh -G only)."""
    directory = tmp_path / 'SSH Trust Files'
    directory.mkdir()
    identity = directory / 'identity'
    known = directory / 'known_hosts'
    identity.write_text('placeholder only; never used for authentication')
    known.write_text('')
    cfg = directory / 'ssh_config'
    cfg.write_text(f'Host audit-host\n  HostName 127.0.0.1\n  IdentitiesOnly yes\n'
                   f'  IdentityFile "{identity}"\n  UserKnownHostsFile "{known}"\n')
    facts = ssh_trust.resolve('audit-host', {'PATH': '/usr/bin:/bin', 'AA_JOINT_SSH_CONFIG': str(cfg)})
    assert facts['knownHostsFiles'] == [str(known)]
