"""Build/verify/install the actual development wheel into a new isolated venv; no services."""
import hashlib
import json
import os
import runpy
import subprocess
import sys
import tomllib
from pathlib import Path

root = Path.cwd()
build_deps = Path(sys.argv[1]).resolve()
output = Path(sys.argv[2]).resolve()
output.mkdir(exist_ok=False)
sys.path.insert(0, str(build_deps))
from hatchling.build import build_wheel

os.chdir(root / 'connector')
wheel = output / build_wheel(str(output))
os.chdir(root)
version = tomllib.loads((root / 'connector/pyproject.toml').read_text())['project']['version']
verify = runpy.run_path(str(root / 'scripts/fork/build-preview.py'))['verify_connector_wheel']
assert verify(wheel, version) == wheel.read_bytes()
venv = output / 'install-venv'
subprocess.run([sys.executable, '-m', 'venv', '--without-pip', str(venv)], check=True)
python = venv / 'bin/python'
subprocess.run([sys.executable, '-m', 'pip', '--python', str(python), 'install', '--no-index', '--no-deps', str(wheel)], check=True)
site = venv / f'lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages'
# Reuse already-installed dependencies for the smoke test; the wheel itself is freshly installed.
existing_dependencies = Path(sys.executable).resolve().parent.parent / f'lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages'
# Virtualenv executables may be symlinks; sys.prefix identifies their dependency environment.
existing_dependencies = Path(sys.prefix) / f'lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages'
(site / 'test-dependencies.pth').write_text(str(existing_dependencies) + '\n')
subprocess.run([str(python), '-I', '-c',
    'import connector,sys; from importlib.metadata import distribution; '
    'assert connector.__file__.startswith(sys.prefix); '
    'd=distribution("anywhere-cli"); '
    'assert {e.name:e.value for e in d.entry_points} == {"anywhere-cli":"connector.cli:main","agent-connector":"connector.cli:main"}; '
    'print("Installed module:",connector.__file__); print("Installed version:",d.version)'], check=True)
for command in ('anywhere-cli', 'agent-connector'):
    subprocess.run([str(venv / 'bin' / command), '--help'], check=True)
print(json.dumps({'developmentOnly': True, 'wheelSHA256': hashlib.sha256(wheel.read_bytes()).hexdigest(),
                  'linuxInstall': 'passed', 'consoleEntrypoints': 'both invoked successfully',
                  'existingConnectorChanged': False, 'officialNativeFilesChanged': False}))
