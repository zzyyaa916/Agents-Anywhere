"""Independent direct-mode boundary checks. No heavy direct tasks or network connections.

The shell runs inside existing aa-task-run admission. A fake pgrep returns an
ERROR, not 'guard absent'; the real Guard is never stopped or modified.
"""
import os
import runpy
import subprocess
from pathlib import Path

import pytest

from experiments.a8_joint_acceptance import claude_r1_oracle as oracle


def test_guard_detection_error_must_refuse_direct(tmp_path, monkeypatch):
    monkeypatch.setattr(oracle, 'ADMISSION', 'direct')
    fake = tmp_path / 'pgrep'
    fake.write_text('#!/bin/sh\nexit 2\n')
    fake.chmod(0o700)
    marker = tmp_path / 'body-executed'
    script = oracle._governed(['/usr/bin/touch', str(marker)], 2)
    env = {'PATH': str(tmp_path) + os.pathsep + '/usr/bin:/bin'}
    result = subprocess.run(['/bin/bash', '-c', 'set -eu; ' + script], env=env,
                            capture_output=True, text=True, timeout=5, check=False)
    assert result.returncode != 0 and not marker.exists(), (
        'pgrep ERROR was treated as guard absent: direct marker executed despite unproved governance state')


def test_direct_requires_operator_to_name_remote_target(monkeypatch):
    monkeypatch.setenv('AA_JOINT_ADMISSION', 'direct')
    monkeypatch.setenv('AA_JOINT_TRANSPORT', 'ssh')
    monkeypatch.setenv('AA_JOINT_ORACLE_ROOT', '/fixture/no-connection')
    monkeypatch.delenv('AA_JOINT_ORACLE_TARGET', raising=False)
    fresh = runpy.run_path(str(Path(oracle.__file__)))
    with pytest.raises(ValueError):
        fresh['_safe_inputs']()  # No network or work is started, even if validation erroneously accepts.
