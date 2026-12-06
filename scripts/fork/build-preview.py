#!/usr/bin/env python3
"""Package committed Fork Server/Connector sources and the freshly exported Web build."""
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from email.parser import BytesParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def verify_connector_wheel(wheel, version):
    """Reject an old same-version wheel or files outside committed package sources."""
    tracked = subprocess.check_output(
        ['git', 'ls-files', '-z', 'connector/connector', 'connector/licenses'], cwd=ROOT,
    ).decode().split('\0')
    expected = {}
    for name in filter(None, tracked):
        path = ROOT / name
        if path.is_symlink():
            raise ValueError('Connector wheel sources cannot be links: ' + name)
        member = name.removeprefix('connector/') if name.startswith('connector/connector/') else name
        expected[member] = path.read_bytes()
    project = tomllib.loads((ROOT / 'connector/pyproject.toml').read_text())['project']
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError('Connector wheel contains duplicate entries')
        packaged = {name for name in names if name.startswith('connector/') and not name.endswith('/')}
        if packaged != set(expected) or any(archive.read(name) != data for name, data in expected.items()):
            raise ValueError('Connector wheel does not match committed package sources; rebuild it')
        metadata_files = [name for name in names if name.endswith('.dist-info/METADATA')]
        if len(metadata_files) != 1:
            raise ValueError('Connector wheel metadata is missing or ambiguous')
        metadata = BytesParser().parsebytes(archive.read(metadata_files[0]))
        def normalize(value):
            return re.sub(r"\s+", "", value).replace('"', "'").casefold()
        if (metadata['Name'] != project.get('name', 'anywhere-cli')
                or metadata['Version'] != version
                or {normalize(value) for value in metadata.get_all('Requires-Dist', [])}
                != {normalize(value) for value in project.get('dependencies', [])}
                or metadata.get('Requires-Python') != project.get('requires-python')):
            raise ValueError('Connector wheel metadata does not match pyproject.toml; rebuild it')


def build(destination):
    if subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT).strip():
        raise RuntimeError('Commit the reviewed source before packaging')
    version = tomllib.loads((ROOT / 'connector/pyproject.toml').read_text())['project']['version']
    source = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    web = ROOT / 'web-next/out'
    if not (web / 'index.html').is_file():
        raise RuntimeError('Run NEXT_OUTPUT=export next build in web-next first')
    tracked_web = subprocess.check_output(['git', 'ls-files', '-z', 'web-next'], cwd=ROOT).decode().split('\0')
    if any((ROOT / name).stat().st_mtime > (web / 'index.html').stat().st_mtime for name in filter(None, tracked_web)):
        raise RuntimeError('Web export predates the committed source; rebuild before packaging')
    files = {}
    tracked = subprocess.check_output(['git', 'ls-files', '-z', 'server', 'connector'], cwd=ROOT).decode().split('\0')
    for name in filter(None, tracked):
        path = Path(name)
        if any(part in {'tests', '_reference', '_deprecated'} for part in path.parts) or path.name.startswith('.'):
            continue
        files[name] = ROOT / path
    for path in web.rglob('*'):
        if path.is_file():
            files['web-static/' + str(path.relative_to(web))] = path
    wheel = ROOT / 'connector/dist' / f'anywhere_cli-{version}-py3-none-any.whl'
    if not wheel.is_file():
        raise RuntimeError('Build the matching Connector wheel before packaging')
    verify_connector_wheel(wheel, version)
    files[wheel.name] = wheel
    files['deploy.py'] = ROOT / 'scripts/fork/update-preview.py'
    files['upgrade-legacy-connector.py'] = ROOT / 'scripts/fork/upgrade-legacy-connector.py'
    files['runtime-broker.py'] = ROOT / 'scripts/fork/runtime-broker.py'
    files['claude-usage-probe.py'] = ROOT / 'connector/connector/runtimes/claude/usage_probe.py'
    files['codex-usage.py'] = ROOT / 'connector/connector/runtimes/codex/usage_protocol.py'
    files['antumi-LICENSE'] = ROOT / 'connector/licenses/antumi-LICENSE'
    files['antumi-NOTICE'] = ROOT / 'connector/licenses/antumi-NOTICE'
    files['native-history-cleanup.py'] = ROOT / 'connector/connector/runtimes/claude/history/deletion.py'
    payload = {}
    for name, path in files.items():
        if path.is_symlink():
            raise ValueError('Release files cannot be links: ' + name)
        payload[name] = path.read_bytes()
    payload['Dockerfile'] = b'''ARG BASE_IMAGE
FROM ${BASE_IMAGE}
RUN rm -rf /app/server /app/web-static
COPY server /app/server
COPY *.whl /app/connector-dist/
COPY web-static /app/web-static
WORKDIR /app/server
CMD ["/opt/venv/bin/python", "-m", "agent_server.main"]
'''
    manifest = {'version': version, 'source': source, 'files': {name: hashlib.sha256(data).hexdigest() for name, data in payload.items()}}
    payload['manifest.json'] = json.dumps(manifest, sort_keys=True, indent=2).encode()
    destination = Path(destination)
    with destination.open('xb') as stream, tarfile.open(fileobj=stream, mode='w:gz') as archive:
        for name, data in sorted(payload.items()):
            info = tarfile.TarInfo(name)
            info.size = len(data); info.mode = 0o644
            archive.addfile(info, io.BytesIO(data))
    print(hashlib.sha256(destination.read_bytes()).hexdigest(), destination)


if __name__ == '__main__':
    build(sys.argv[1])
