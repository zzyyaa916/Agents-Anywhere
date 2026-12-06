"""Build a development wheel and check current/old source matching; no install."""
import hashlib
import json
import os
import runpy
import sys
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from hatchling.build import build_wheel

output = Path(sys.argv[2]).resolve()
old = Path(sys.argv[3]).resolve()
os.chdir(root / 'connector')
wheel = output / build_wheel(str(output))
os.chdir(root)
verify = runpy.run_path(str(root / 'scripts/fork/build-preview.py'))['verify_connector_wheel']
verify(wheel, '2.9.0')
try:
    verify(old, '2.9.0')
except ValueError as error:
    assert 'does not match committed' in str(error)
else:
    raise AssertionError('stale same-version wheel accepted')
print(json.dumps({'scope': 'development artifact only; no installation or release',
                  'currentWheelMatches': True, 'oldSameVersionWheelRejected': True,
                  'wheelSHA256': hashlib.sha256(wheel.read_bytes()).hexdigest(),
                  'oldWheelSHA256': hashlib.sha256(old.read_bytes()).hexdigest()}))
