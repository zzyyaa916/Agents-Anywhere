"""Explicit, non-secret SSH trust source for the joint executors (B3-03). Author: Claude Code.

The joint runner isolates HOME/USERPROFILE, so OpenSSH's default lookup of
~/.ssh identities and known_hosts cannot be relied on. The operator names ONE
ssh_config file through AA_JOINT_SSH_CONFIG; it must pin the identity file and
the known_hosts file. Resolution uses `ssh -G` (no network, no key material).
Identity and known_hosts files are checked for existence only and are never
opened. Host key checking is always forced to `yes`: unknown and mismatched
host keys are refused, never trusted automatically.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

VARIABLE = 'AA_JOINT_SSH_CONFIG'
FORCED = ['-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'UpdateHostKeys=no',
          '-o', 'ConnectTimeout=10']


class SshTrustError(ValueError):
    """Stable, secret-free reason code: config-missing, config-invalid, identity-missing,
    known-hosts-missing, agent-identity-not-pinned, host-key-checking-not-strict, ssh-missing."""


def ssh_binary(env=None) -> str:
    env = os.environ if env is None else env
    found = shutil.which('ssh', path=env.get('PATH'))
    if found:
        return found
    system_root = env.get('SystemRoot') or env.get('WINDIR')
    candidate = Path(system_root, 'System32', 'OpenSSH', 'ssh.exe') if system_root else None
    if candidate is not None and candidate.is_file():
        return str(candidate)
    raise SshTrustError('ssh-missing')


def resolve(target: str, env=None) -> dict:
    """Validate the explicit trust configuration; return the secret-free facts used."""
    env = dict(os.environ if env is None else env)
    config = env.get(VARIABLE, '')
    if not config or not Path(config).is_absolute() or not Path(config).is_file():
        raise SshTrustError('config-missing')
    ssh = ssh_binary(env)
    try:
        process = subprocess.run([ssh, '-G', '-F', config, *FORCED, target], capture_output=True,
                                 text=True, timeout=20, env=env, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SshTrustError('config-invalid') from error
    if process.returncode:
        raise SshTrustError('config-invalid')
    values: dict[str, list[str]] = {}
    for line in process.stdout.splitlines():
        key, _, value = line.partition(' ')
        values.setdefault(key.lower(), []).append(value.strip().strip('"'))
    if values.get('stricthostkeychecking', [''])[0] not in {'true', 'yes'}:
        raise SshTrustError('host-key-checking-not-strict')
    if values.get('identitiesonly', [''])[0] != 'yes':
        raise SshTrustError('agent-identity-not-pinned')
    identities = [path for path in values.get('identityfile', []) if Path(path).is_file()]
    if not identities:
        raise SshTrustError('identity-missing')
    known = [path for item in values.get('userknownhostsfile', []) for path in item.split()
             if Path(path).is_file()]
    if not known:
        raise SshTrustError('known-hosts-missing')
    return {'config': config, 'ssh': ssh, 'identityFiles': identities, 'knownHostsFiles': known,
            'strictHostKeyChecking': 'yes', 'keyMaterialRead': False}


def argv(target: str, remote: str, env=None) -> list[str]:
    facts = resolve(target, env)
    return [facts['ssh'], '-F', facts['config'], *FORCED, '-T', target, remote]
