"""Build and exercise genuine old/new wheels inside an operator-owned acceptance directory only."""
import argparse
import hashlib
import json
import os
import runpy
import shutil
import site
import subprocess
import sys
import tomllib
from pathlib import Path

from experiments.a8_local_bridge.client_acceptance import REPO, isolated_env, load_root

LEGACY = '60bc4697adbdace34af1d3ef036ac5d0b7b92cad'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    args = parser.parse_args()
    root, _binary = load_root(args.directory)
    output = root / 'package-acceptance'
    output.mkdir(exist_ok=False)
    legacy, wheels = output / 'legacy-source', output / 'development-wheels'
    wheels.mkdir()
    env = isolated_env(root, Path(sys.executable))
    env['PYTHONPATH'] = str(REPO) + os.pathsep + str(REPO / 'connector')
    git = shutil.which('git')
    if git is None:
        raise ValueError('Git executable is required')
    env['PATH'] = str(Path(git).parent) + os.pathsep + env['PATH']
    command = [git, '-C', str(REPO), 'worktree', 'add', '--detach', str(legacy), LEGACY]
    build = [sys.executable, '-c',
             'from hatchling.build import build_wheel; import sys; print(build_wheel(sys.argv[1]))', str(wheels)]
    log = root / 'evidence/package-cycle.log'
    with log.open('xb') as evidence:
        subprocess.run(command, env=env, stdout=evidence, stderr=subprocess.STDOUT, check=True)
        subprocess.run(build, cwd=REPO / 'connector', env=env, stdout=evidence, stderr=subprocess.STDOUT, check=True)
        wheel, = wheels.glob('*.whl')
        verify = runpy.run_path(str(REPO / 'scripts/fork/build-preview.py'))['verify_connector_wheel']
        version = tomllib.loads((REPO / 'connector/pyproject.toml').read_text())['project']['version']
        verify(wheel, version)
        cycle = [sys.executable, str(REPO / 'docs/design/ui-2026-12/test-logs/codex-next-legacy-wheel-cycle-v1.py'),
                 site.getsitepackages()[0], str(legacy), str(wheel), str(output / 'cycle')]
        subprocess.run(cycle, cwd=REPO, env=env, stdout=evidence, stderr=subprocess.STDOUT, check=True)
    result = {'sourceCommit': subprocess.check_output(['git', '-C', str(REPO), 'rev-parse', 'HEAD'], text=True).strip(),
              'legacyCommit': LEGACY, 'actualPlatform': sys.platform,
              'newWheelSHA256': hashlib.sha256(wheel.read_bytes()).hexdigest(),
              'logSHA256': hashlib.sha256(log.read_bytes()).hexdigest(),
              'productionConnectorChanged': False, 'realNetworkCompatibilityTested': False,
              'artifactStatus': 'development acceptance only; not final integrated release', 'exitCode': 0}
    with (root / 'evidence/package-cycle.json').open('x') as target:
        json.dump(result, target, indent=2)
        target.write('\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
