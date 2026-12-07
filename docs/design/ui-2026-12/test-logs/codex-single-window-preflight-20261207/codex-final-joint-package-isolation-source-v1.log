"""Real tagged 2.8.0 package -> current development wheel -> rollback, isolated only."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

build_deps, legacy_source, current_wheel, output = map(lambda value: Path(value).resolve(), sys.argv[1:])
output.mkdir(exist_ok=False)
sys.path.insert(0, str(build_deps))
from hatchling.build import build_wheel

legacy_commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=legacy_source, text=True).strip()
assert legacy_commit == '60bc4697adbdace34af1d3ef036ac5d0b7b92cad'
os.chdir(legacy_source / 'connector')
legacy_wheel = output / build_wheel(str(output))
venv = output / 'isolated-venv'
subprocess.run([sys.executable, '-m', 'venv', '--without-pip', str(venv)], check=True)
windows = os.name == 'nt'
python = venv / ('Scripts/python.exe' if windows else 'bin/python')
version_dir = f'lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages'
site = venv / ('Lib/site-packages' if windows else version_dir)
existing = Path(sys.prefix) / ('Lib/site-packages' if windows else version_dir)
(site / 'test-dependencies.pth').write_text(str(existing) + '\n')
fixtures = {output / '.config/agents-anywhere-fork/connector.json': b'{"synthetic":"preserve-device-config"}',
            output / 'workspace/user-file.txt': b'preserve-user-file',
            output / '.codex/sessions/synthetic-fixture.json': b'{"synthetic":"not-a-real-native-session"}'}
for path, data in fixtures.items():
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
results = []
for label, wheel, version in [('install-old', legacy_wheel, '2.8.0'),
                               ('upgrade-current', current_wheel, '2.9.0'),
                               ('rollback-old', legacy_wheel, '2.8.0')]:
    subprocess.run([sys.executable, '-m', 'pip', '--python', str(python), 'install', '--no-index', '--no-deps',
                    '--force-reinstall', str(wheel)], check=True)
    subprocess.run([str(python), '-I', '-c',
        'import connector,sys; from pathlib import Path; from importlib.metadata import version; '
        'assert Path(connector.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()); '
        f'assert version("anywhere-cli")=="{version}"; print("Installed real Connector version:",version("anywhere-cli"))'], check=True)
    command = venv / ('Scripts/anywhere-cli.exe' if windows else 'bin/anywhere-cli')
    subprocess.run([str(command), '--help'], check=True)
    assert all(path.read_bytes() == data for path, data in fixtures.items())
    results.append({'stage': label, 'version': version, 'syntheticExternalStateUnchanged': True})
print(json.dumps({'platform': sys.platform, 'taggedLegacySource': legacy_commit,
                  'legacyWheelSHA256': hashlib.sha256(legacy_wheel.read_bytes()).hexdigest(),
                  'currentWheelSHA256': hashlib.sha256(current_wheel.read_bytes()).hexdigest(),
                  'results': results, 'realServerConnectionTested': False, 'runningConnectorChanged': False,
                  'scope': 'actual package install/upgrade/rollback; synthetic state fixtures, no actual native session or production data'}))
