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
import re
import shlex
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


def _directive_values(config: str, name: str) -> list[list[str]]:
    """Every value list of `name` written in the config, tokenised like OpenSSH (quotes kept
    together). Include files are not followed: such directives are simply not found."""
    found = []
    for line in Path(config).read_text(encoding='utf-8').splitlines():
        text = line.strip()
        if not text or text.startswith('#'):
            continue
        key, rest = re.match(r'([^\s=]+)\s*(?:=\s*|\s+|$)(.*)', text).groups()
        if key.lower() == name:
            found.append(_split(rest))
    return found


def _split(text: str) -> list[str]:
    """OpenSSH argv_split rules: whitespace separates, single/double quotes group, a backslash
    escapes only a quote, a backslash, or (unquoted) a space, so Windows paths stay intact."""
    args, current, quote, started, i = [], [], None, False, 0
    while i < len(text):
        char = text[i]
        follow = text[i + 1] if i + 1 < len(text) else ''
        if char == '\\' and (follow in {"'", '"', '\\'} or (quote is None and follow == ' ')):
            current.append(follow)
            started, i = True, i + 2
            continue
        if quote is None and char in ' \t':
            if started:
                args.append(''.join(current))
                current, started = [], False
        elif quote is None and char == '#' and not started:
            break
        elif quote is None and char in {"'", '"'}:
            quote, started = char, True
        elif char == quote:
            quote = None
        else:
            current.append(char)
            started = True
        i += 1
    if quote is not None:
        raise SshTrustError('config-invalid')
    if started:
        args.append(''.join(current))
    return args


def _known_hosts_paths(config: str, effective: str) -> list[str]:
    """`ssh -G` prints several known_hosts files on one line, space separated and unquoted, so
    a path containing spaces cannot be recovered from it. Take the explicit, quoted directive
    from the config and require that it is exactly what ssh resolved; otherwise fail closed."""
    candidates = _directive_values(config, 'userknownhostsfile')
    if not candidates:
        raise SshTrustError('known-hosts-missing')
    for tokens in candidates:
        if tokens and all(Path(token).is_absolute() for token in tokens) and ' '.join(tokens) == effective:
            return tokens
    raise SshTrustError('config-invalid')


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
        values.setdefault(key.lower(), []).append(value)
    if values.get('stricthostkeychecking', [''])[0] not in {'true', 'yes'}:
        raise SshTrustError('host-key-checking-not-strict')
    if values.get('identitiesonly', [''])[0] != 'yes':
        raise SshTrustError('agent-identity-not-pinned')
    identities = [path for path in values.get('identityfile', []) if Path(path).is_file()]  # one per line
    if not identities:
        raise SshTrustError('identity-missing')
    if values.get('knownhostscommand'):
        raise SshTrustError('known-hosts-command-forbidden')  # would bypass the pinned files
    known = [path for path in _known_hosts_paths(config, values.get('userknownhostsfile', [''])[0])
             if Path(path).is_file()]
    if not known:
        raise SshTrustError('known-hosts-missing')
    return {'config': config, 'ssh': ssh, 'identityFiles': identities, 'knownHostsFiles': known,
            'strictHostKeyChecking': 'yes', 'keyMaterialRead': False}


def argv(target: str, remote: str, env=None) -> list[str]:
    facts = resolve(target, env)
    env = os.environ if env is None else env
    # The acceptance account on the Windows side reaches the host through the
    # approved ai-ssh helper (ubuntu -> ai-dsh).  This does not weaken the SSH
    # trust check: the same explicit config, strict host key and pinned key are
    # still validated above; only the already-authorised local helper selects
    # the target account for the remote shell.
    if env.get('AA_JOINT_SSH_AS_DSH') == '1':
        remote = 'ai-ssh --as dsh arm ' + shlex.quote(remote)
    return [facts['ssh'], '-F', facts['config'], *FORCED, '-T', target, remote]
