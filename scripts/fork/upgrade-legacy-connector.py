#!/usr/bin/env python3
"""Upgrade a legacy Fork Connector in a separate venv; keep the original for rollback."""
import errno
import hashlib
import stat
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

SERVICE = 'agents-anywhere-fork.service'
VENV = Path('/home/aa-fork/.venv')
VERSION = '2.9.5'
# Every published version an installed Connector may come from. Spelling out
# the list keeps each release that adds a version from dropping the previous
# one, which a trailing VERSION could never cover.
SUPPORTED_SOURCE_VERSIONS = (
    '2.6.0', '2.6.1', '2.6.2', '2.6.3',
    '2.6.4', '2.6.5', '2.6.6', '2.6.7',
    '2.7.0', '2.7.1', '2.7.2', '2.7.3', '2.8.0', '2.9.1', '2.9.2', '2.9.3', '2.9.4',
    VERSION,
)


def run(args):
    return subprocess.check_output([str(x) for x in args], text=True).strip()


def switch(venv, new, backup, command=run, validate=lambda: None):
    # Keep the old venv at its original name until the service has stopped.
    command(['systemctl', 'stop', SERVICE])
    moved = False
    try:
        venv.rename(backup)
        moved = True
        venv.symlink_to(new, target_is_directory=True)
        command(['systemctl', 'start', SERVICE])
        time.sleep(8)
        command(['systemctl', 'is-active', '--quiet', SERVICE])
        validate()
    except BaseException:
        if moved:
            try:
                command(['systemctl', 'stop', SERVICE])
            except Exception:
                pass
            if venv.is_symlink():
                venv.unlink()
            backup.rename(venv)
        command(['systemctl', 'start', SERVICE])
        raise


def install_package(root, manifest, uv, python, command=subprocess.run):
    wheel = root / f'anywhere_cli-{VERSION}-py3-none-any.whl'
    local_wheel = wheel.name in manifest['files']
    command([uv, 'pip', 'install', '--python', str(python), '--no-deps',
             '--reinstall-package', 'anywhere-cli',
             *(['--no-index'] if local_wheel else []),
             str(wheel if local_wheel else root / 'connector')], check=True)


def restore_package_access(old, new):
    """Preserve only existing public program permissions, never credential ACLs.

    Wheel extraction can replace the old package with 0700 directories under
    the maintenance umask. Copy modes and POSIX ACLs, but not timestamps or
    contents (old timestamps could make Python reuse stale bytecode).
    """
    sites = list(old.glob('lib/python*/site-packages'))
    if len(sites) != 1:
        raise RuntimeError('无法确认旧环境程序目录')
    old_site = sites[0]
    new_site = new / old_site.relative_to(old)
    old_infos = list(old_site.glob('anywhere_cli-*.dist-info'))
    if len(old_infos) != 1:
        raise RuntimeError('无法确认旧安装包元数据')
    pairs = [(old_site / 'connector', new_site / 'connector'),
             (old_infos[0], new_site / f'anywhere_cli-{VERSION}.dist-info')]
    for source, target in pairs:
        for path in [target, *target.rglob('*')]:
            if path.is_symlink():
                raise RuntimeError('新版程序目录不应包含链接')
            template = source / path.relative_to(target)
            if not template.exists():
                template = source if path.is_dir() else source / ('__init__.py' if target.name == 'connector' else 'METADATA')
            os.chmod(path, stat.S_IMODE(template.stat().st_mode))
            for attribute in ['system.posix_acl_access', 'system.posix_acl_default']:
                if attribute.endswith('_default') and not path.is_dir():
                    continue
                try:
                    value = os.getxattr(template, attribute)
                except OSError as error:
                    if error.errno not in {errno.ENODATA, errno.ENOTSUP}:
                        raise
                    try:
                        os.removexattr(path, attribute)
                    except OSError as missing:
                        if missing.errno not in {errno.ENODATA, errno.ENOTSUP}:
                            raise
                else:
                    os.setxattr(path, attribute, value)


def prepare_environment(root, manifest, uv, venv, new):
    try:
        subprocess.run(['cp', '-a', '--reflink=auto', str(venv) + '/.', str(new)], check=True)
        install_package(root, manifest, uv, new / 'bin/python')
        subprocess.run([uv, 'pip', 'check', '--python', str(new / 'bin/python')], check=True)
        # The import check pins the installed distribution to the version this
        # release ships; a hardcoded literal silently drifted from the wheel.
        run([new / 'bin/python', '-c', 'import connector.cli; from connector.local import worktrees; from connector.server import local_rpc; from importlib.metadata import version; assert version("anywhere-cli") == "' + VERSION + '"; print("import check OK")'])
        owner = venv.stat()
        subprocess.run(['chown', '-R', f'{owner.st_uid}:{owner.st_gid}', str(new)], check=True)
        restore_package_access(venv, new)
    except BaseException:
        shutil.rmtree(new)
        raise


def install_native_cleanup(root, manifest, unit, command=run, *, broker=Path('/usr/local/libexec/aa-fork-runtime-broker'), helper=Path('/opt/agents-anywhere-fork-connector/bin/native-history-cleanup.py')):
    if 'AA_FORK_RUNTIME_BROKER=1' not in unit:
        return
    # Old bundles do not introduce native deletion and keep their old broker untouched.
    if 'runtime-broker.py' not in manifest['files'] or 'native-history-cleanup.py' not in manifest['files']:
        return
    if broker.is_symlink() or broker.stat().st_uid != 0:
        raise RuntimeError('固定身份代理来源不匹配；未修改代理。')
    if str(broker) not in command(['systemctl', 'show', 'aa-fork-runtime.service', '-p', 'ExecStart', '--value']):
        raise RuntimeError('固定身份代理服务不匹配；未修改代理。')
    probe_helper = helper.with_name('claude-usage-probe.py')
    include_probe = 'claude-usage-probe.py' in manifest['files']
    codex_helper = helper.with_name('codex-usage.py')
    execution_helper = helper.with_name('codex-execution.py')
    include_execution = 'codex-execution.py' in manifest['files']
    include_codex = 'codex-usage.py' in manifest['files']
    targets = [(root / 'native-history-cleanup.py', helper), (root / 'runtime-broker.py', broker)]
    if include_probe:
        targets.append((root / 'claude-usage-probe.py', probe_helper))
    if include_execution:
        targets.append((root / 'codex-execution.py', execution_helper))
    if include_codex:
        targets.append((root / 'codex-usage.py', codex_helper))
    if all(target.is_file() and not target.is_symlink() and target.stat().st_uid == 0
           and not target.stat().st_mode & 0o022 and source.read_bytes() == target.read_bytes()
           for source, target in targets):
        return  # Identical helpers must not restart the broker and interrupt native conversations.
    previous = broker.read_bytes()
    broker_changed = (root / "runtime-broker.py").read_bytes() != previous
    saved = root / 'runtime-broker.before.py'
    saved.write_bytes(previous)
    saved.chmod(0o600)
    old_helper = helper.read_bytes() if helper.exists() else None
    old_probe = probe_helper.read_bytes() if include_probe and probe_helper.exists() else None
    old_execution = execution_helper.read_bytes() if include_execution and execution_helper.exists() else None
    old_codex = codex_helper.read_bytes() if include_codex and codex_helper.exists() else None
    try:
        for source, target in targets:
            temporary = target.with_suffix('.update.tmp')
            temporary.write_bytes(source.read_bytes())
            os.chown(temporary, 0, 0)
            temporary.chmod(0o755)
            temporary.replace(target)
        # Helpers are exec'ed afresh on each request; replacing just a helper
        # must not restart the unchanged broker and interrupt native sessions.
        if broker_changed:
            command(['systemctl', 'restart', 'aa-fork-runtime.service'])
        command(['systemctl', 'is-active', '--quiet', 'aa-fork-runtime.service'])
    except BaseException:
        broker.write_bytes(previous)
        broker.chmod(0o755)
        if old_helper is None:
            helper.unlink(missing_ok=True)
        else:
            helper.write_bytes(old_helper)
        if include_probe:
            if old_probe is None:
                probe_helper.unlink(missing_ok=True)
            else:
                probe_helper.write_bytes(old_probe)
        if include_execution:
            if old_execution is None:
                execution_helper.unlink(missing_ok=True)
            else:
                execution_helper.write_bytes(old_execution)
        if include_codex:
            if old_codex is None:
                codex_helper.unlink(missing_ok=True)
            else:
                codex_helper.write_bytes(old_codex)
        if broker_changed:
            command(['systemctl', 'restart', 'aa-fork-runtime.service'])
        raise


def upgrade(root):
    if os.geteuid() != 0:
        raise RuntimeError('请使用 sudo python3 upgrade-legacy-connector.py 更新包目录')
    root = Path(root).resolve()
    manifest = json.loads((root / 'manifest.json').read_text())
    if manifest.get('version') != VERSION:
        raise RuntimeError('更新包版本不匹配；未修改服务。')
    for name, digest in manifest['files'].items():
        p = root / name
        if p.is_symlink() or not p.resolve().is_relative_to(root) or hashlib.sha256(p.read_bytes()).hexdigest() != digest:
            raise RuntimeError('文件校验失败: ' + name)
    if run(['systemctl', 'show', SERVICE, '-p', 'User', '--value']) != 'aa-fork':
        raise RuntimeError('服务运行用户不匹配；未修改服务。')
    executable = run(['systemctl', 'show', SERVICE, '-p', 'ExecStart', '--value'])
    if 'path=/home/aa-fork/.venv/bin/' not in executable:
        raise RuntimeError('服务启动方式不匹配；未修改服务。')
    unit = run(['systemctl', 'cat', SERVICE])
    config = Path('/home/aa-fork/.agents-anywhere-fork/connector.json')
    for required in [str(config), 'AA_CONNECTOR_PROFILE=fork', 'AGENT_CONNECTOR_DATA_DIR=' + str(config.parent)]:
        if required not in unit:
            raise RuntimeError('Fork 服务配置不匹配；未修改服务。')
    binding_digest = hashlib.sha256(config.read_bytes()).hexdigest()
    if run(['systemctl', 'show', SERVICE, '-p', 'ActiveState', '--value']) != 'inactive':
        raise RuntimeError('请先确认没有运行任务并在维护连接中停止 Fork Connector；本脚本不停止在线任务。')
    python = VENV / 'bin/python'
    current = run([python, '-c', 'from importlib.metadata import version; print(version("anywhere-cli"))'])
    if current not in ('2.5.4', '2.5.5', *SUPPORTED_SOURCE_VERSIONS):
        raise RuntimeError('Connector 来源版本未经验证；未修改服务。')
    if VENV.is_symlink() and (not VENV.resolve().is_relative_to(VENV.parent) or not VENV.resolve().name.startswith('.venv')):
        raise RuntimeError('Connector 环境链接目标未经验证；未修改服务。')
    uv = shutil.which('uv') or '/opt/agents-anywhere-fork-connector/bin/uv'
    if not Path(uv).is_file():
        raise RuntimeError('未找到 uv；未修改服务。')
    stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    new = VENV.with_name('.venv-fork-' + VERSION + '-' + stamp)
    backup = VENV.with_name('.venv-before-' + VERSION + '-' + stamp)
    new.mkdir(mode=0o700)
    print('正在复制原环境并安装新版，原环境保留用于回滚。', flush=True)
    prepare_environment(root, manifest, uv, VENV, new)
    def validate():
        if run(['systemctl', 'cat', SERVICE]) != unit or hashlib.sha256(config.read_bytes()).hexdigest() != binding_digest:
            raise RuntimeError('Fork 配对或服务配置发生变化')
        run([VENV / 'bin/python', '-c', 'from importlib.metadata import version; assert version("anywhere-cli") == "' + VERSION + '"'])
        if 'AA_FORK_RUNTIME_BROKER=1' in unit:
            run(['runuser', '-u', 'aa-fork', '--', 'env', 'HOME=/home/aa-fork',
                 'AA_CONNECTOR_PROFILE=fork', 'AA_FORK_RUNTIME_BROKER=1',
                 'CODEX_HOME=/home/aa-fork/.agents-anywhere-fork/native/codex',
                 'CLAUDE_CONFIG_DIR=/home/aa-fork/.agents-anywhere-fork/native/claude',
                 'CLAUDE_SECURESTORAGE_CONFIG_DIR=/home/aa-fork/.agents-anywhere-fork/native/claude',
                 str(VENV / 'bin/python'), '-c',
                 'from connector.core.fork_profile import validate_fork_environment, broker_executable; validate_fork_environment(); assert broker_executable("claude") and broker_executable("codex")'])
    try:
        install_native_cleanup(root, manifest, unit)
        switch(VENV, new, backup, validate=validate)
    except BaseException:
        if VENV.resolve() != new:
            shutil.rmtree(new)
            run(['systemctl', 'start', SERVICE])
        print('新版启动失败，已尝试恢复原环境和原服务。', file=sys.stderr)
        raise
    print(json.dumps({'status': 'ok', 'release': VERSION + '-fork', 'connectorVersion': VERSION, 'previousVersion': current, 'backup': str(backup), 'environment': str(new)}, ensure_ascii=False))


if __name__ == '__main__':
    upgrade(sys.argv[1])
