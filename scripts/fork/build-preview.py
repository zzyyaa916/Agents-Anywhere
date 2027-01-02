#!/usr/bin/env python3
"""Package committed Fork Server/Connector sources and the freshly exported Web build."""
import configparser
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
    wheel_bytes = Path(wheel).read_bytes()
    with zipfile.ZipFile(io.BytesIO(wheel_bytes)) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError('Connector wheel contains duplicate entries')
        packaged = {name for name in names if name.startswith('connector/') and not name.endswith('/')}
        if packaged != set(expected) or any(archive.read(name) != data for name, data in expected.items()):
            raise ValueError('Connector wheel does not match committed package sources; rebuild it')
        metadata_files = [name for name in names if name.endswith('.dist-info/METADATA')]
        if len(metadata_files) != 1:
            raise ValueError('Connector wheel metadata is missing or ambiguous')
        distribution = re.sub(r"[-_.]+", "_", project.get('name', 'anywhere-cli')).lower()
        dist_info = f'{distribution}-{version}.dist-info/'
        if metadata_files[0] != dist_info + 'METADATA':
            raise ValueError('Connector wheel metadata directory does not match the project')
        required = {dist_info + name for name in ('METADATA', 'WHEEL', 'RECORD')}
        if not required.issubset(names):
            raise ValueError('Connector wheel is missing required metadata')
        # These are the metadata files emitted by the current Hatchling configuration.
        allowed = set(expected) | required | {dist_info + 'entry_points.txt'}
        if any(name not in allowed and not (name.endswith('/') and any(member.startswith(name) for member in allowed))
               for name in names):
            raise ValueError('Connector wheel contains unexpected members')
        metadata = BytesParser().parsebytes(archive.read(metadata_files[0]))
        def normalize(value):
            return re.sub(r"\s+", "", value).replace('"', "'").casefold()
        if (metadata['Name'] != project.get('name', 'anywhere-cli')
                or metadata['Version'] != version
                or {normalize(value) for value in metadata.get_all('Requires-Dist', [])}
                != {normalize(value) for value in project.get('dependencies', [])}
                or metadata.get('Requires-Python') != project.get('requires-python')):
            raise ValueError('Connector wheel metadata does not match pyproject.toml; rebuild it')
        expected_groups = dict(project.get('entry-points', {}))
        for field, group in (('scripts', 'console_scripts'), ('gui-scripts', 'gui_scripts')):
            if project.get(field):
                expected_groups[group] = project[field]
        parser = configparser.ConfigParser(interpolation=None, strict=True)
        parser.optionxform = str
        try:
            if dist_info + 'entry_points.txt' in names:
                parser.read_string(archive.read(dist_info + 'entry_points.txt').decode('utf-8'))
        except (configparser.Error, UnicodeDecodeError) as error:
            raise ValueError('Connector wheel entry points are malformed') from error
        actual_groups = {group: dict(parser.items(group, raw=True)) for group in parser.sections()}
        if parser.defaults() or actual_groups != expected_groups:
            raise ValueError('Connector wheel entry points do not match pyproject.toml; rebuild it')
    return wheel_bytes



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
    verified_wheel = verify_connector_wheel(wheel, version)
    files[wheel.name] = wheel
    files['deploy.py'] = ROOT / 'scripts/fork/update-preview.py'
    files['upgrade-legacy-connector.py'] = ROOT / 'scripts/fork/upgrade-legacy-connector.py'
    files['runtime-broker.py'] = ROOT / 'scripts/fork/runtime-broker.py'
    files['claude-usage-probe.py'] = ROOT / 'connector/connector/runtimes/claude/usage_probe.py'
    files['codex-execution.py'] = ROOT / 'scripts/fork/codex-execution.py'
    files['codex-usage.py'] = ROOT / 'connector/connector/runtimes/codex/usage_protocol.py'
    files['antumi-LICENSE'] = ROOT / 'connector/licenses/antumi-LICENSE'
    files['antumi-NOTICE'] = ROOT / 'connector/licenses/antumi-NOTICE'
    files['native-history-cleanup.py'] = ROOT / 'connector/connector/runtimes/claude/history/deletion.py'
    payload = {}
    for name, path in files.items():
        if path.is_symlink():
            raise ValueError('Release files cannot be links: ' + name)
        payload[name] = verified_wheel if name == wheel.name else path.read_bytes()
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
