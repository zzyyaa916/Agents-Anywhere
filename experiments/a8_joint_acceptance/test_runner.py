"""Control-flow safety only. These tests never certify Windows/Oracle/desktop acceptance."""
import json
import sys

import pytest

from experiments.a8_joint_acceptance import runner


def test_command_receipt_retains_failure_exit_and_both_raw_streams(tmp_path):
    evidence = runner.Evidence(tmp_path / 'evidence')
    record = evidence.run('failed', [sys.executable, '-c',
        'import sys; print("raw-out"); print("raw-error",file=sys.stderr); sys.exit(7)'])
    assert record['exitCode'] == 7 and record['ownedPid'] > 0
    assert (evidence.root / record['stdout']).read_bytes() == b'raw-out\n'
    assert (evidence.root / record['stderr']).read_bytes() == b'raw-error\n'
    assert record['stdoutSHA256'] == runner.digest(evidence.root / record['stdout'])
    result = evidence.summary(runner.blocked(), ['dependency failed'])
    assert result['decision'] == 'NO-GO'
    with pytest.raises(FileExistsError):
        evidence.summary(runner.blocked(), [])


def test_timeout_terminates_exact_owned_command_and_is_not_success(tmp_path):
    evidence = runner.Evidence(tmp_path / 'evidence')
    record = evidence.run('timeout', [sys.executable, '-c', 'import time; time.sleep(30)'], timeout=0.05)
    assert record['timedOut'] is True and record['exitCode'] == 124
    assert record['ownedPid'] > 0


def test_missing_real_materials_cannot_become_optional_or_oauth(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, 'REPO', tmp_path)
    monkeypatch.setattr(runner, 'baseline', lambda _evidence: True)
    monkeypatch.setattr(sys, 'argv', ['runner', '--oracle-preflight', '--output', str(tmp_path / 'evidence')])
    monkeypatch.setattr(runner, 'execute_driver', lambda *_args: pytest.fail('real stage entered without materials'))
    assert runner.main() == 2
    data = json.loads((tmp_path / 'evidence/result.json').read_text())
    assert data['decision'] == 'NO-GO'
    assert all(item['status'] == 'BLOCKED' for item in data['results'].values())
    assert data['commands'] == []


def test_arbitrary_remote_shell_input_is_rejected_without_execution(tmp_path):
    evidence = runner.Evidence(tmp_path / 'evidence')
    assert runner.oracle_preflight(evidence, 'ubuntu@host; touch /tmp/not-allowed', '/safe') is False
    assert runner.oracle_preflight(evidence, '-oProxyCommand=bad', '/safe') is False
    assert not evidence.records


def test_malformed_materials_stay_blocked(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, 'REPO', tmp_path)
    directory = tmp_path / 'experiments/a8_joint_acceptance'
    directory.mkdir(parents=True)
    (directory / 'joint-materials.json').write_text(json.dumps({'version': 1, 'reviewer': 'Claude Code'}))
    evidence = runner.Evidence(tmp_path / 'evidence')
    data, reasons = runner.materials(evidence)
    assert data is None and reasons


def test_executed_driver_failure_is_fail_not_blocked_or_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, 'owned_env', lambda *_args: None)
    monkeypatch.setattr(runner, 'REPO', tmp_path)
    driver = tmp_path / 'failure.py'
    driver.write_text('raise SystemExit(9)\n')
    evidence = runner.Evidence(tmp_path / 'evidence')
    results = runner.blocked()
    assert runner.execute_driver(evidence, {'drivers': {'files': {'path': 'failure.py'}}}, 'files', tmp_path, tmp_path, results) is False
    assert results['a12']['status'] == 'FAIL' and results['permissions']['status'] == 'FAIL'
    assert results['oauth']['status'] == 'BLOCKED'
    assert evidence.records[0]['exitCode'] == 9


def test_unexpected_controller_exception_still_writes_no_go_and_hashes(tmp_path, monkeypatch):
    def broken(_evidence):
        raise AttributeError('synthetic unexpected failure; do not expose this text')
    monkeypatch.setattr(runner, 'baseline', broken)
    monkeypatch.setattr(sys, 'argv', ['runner', '--oracle-preflight', '--output', str(tmp_path / 'evidence')])
    assert runner.main() == 2
    result = json.loads((tmp_path / 'evidence/result.json').read_text())
    assert result['decision'] == 'NO-GO'
    assert (tmp_path / 'evidence/SHA256SUMS').is_file()
    assert 'do not expose this text' not in (tmp_path / 'evidence/result.json').read_text()


def test_timeout_cleans_registered_child_tree(tmp_path):
    import os
    import time

    import psutil

    childfile = tmp_path / 'child.pid'
    code = 'import subprocess,sys,time,pathlib; p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"]); pathlib.Path(sys.argv[1]).write_text(str(p.pid)); time.sleep(60)'
    evidence = runner.Evidence(tmp_path / 'evidence')
    record = evidence.run('tree-timeout', [sys.executable, '-c', code, str(childfile)], timeout=0.8)
    assert record['exitCode'] == 124
    pid = int(childfile.read_text())
    try:
        alive = psutil.pid_exists(pid) and psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
        if alive:
            process = psutil.Process(pid)
            created = process.create_time()
            try:
                assert not alive, 'owned descendant survived its executor timeout'
            finally:
                if process.is_running() and process.create_time() == created:
                    process.kill()
        time.sleep(0.02)
        assert not (psutil.pid_exists(pid) and psutil.Process(pid).status() != psutil.STATUS_ZOMBIE)
    finally:
        if os.name == 'nt' and psutil.pid_exists(pid):
            process = psutil.Process(pid)
            if process.status() != psutil.STATUS_ZOMBIE:
                process.kill()


def test_baseline_freezes_user_criteria_not_authorized_prototype_repairs(tmp_path):
    class FakeEvidence:
        root = tmp_path
        def __init__(self):
            self.calls = []
        def run(self, label, argv):
            self.calls.append(argv)
            path = tmp_path / (label + '.log')
            path.write_bytes(b'')
            return {'exitCode': 0, 'stdout': path.name}
    evidence = FakeEvidence()
    assert runner.baseline(evidence)
    assert evidence.calls[0][-len(runner.DOCS):] == runner.DOCS
    assert 'experiments/a8_local_bridge' not in evidence.calls[0]


def test_windows_job_assigns_suspended_executor_before_resume(monkeypatch):
    import types

    from experiments.a8_joint_acceptance import owned_process as owned
    events = []
    class Function:
        def __init__(self, name): self.name = name
        def __call__(self, *args):
            events.append(self.name)
            return 99 if self.name == 'CreateJobObjectW' else 1
    api = types.SimpleNamespace(**{name: Function(name) for name in (
        'CreateJobObjectW', 'SetInformationJobObject', 'AssignProcessToJobObject',
        'TerminateJobObject', 'QueryInformationJobObject', 'CloseHandle',
        'CreateToolhelp32Snapshot', 'Thread32First', 'Thread32Next', 'OpenThread', 'ResumeThread')})
    monkeypatch.setattr(owned, 'os', types.SimpleNamespace(name='nt'))
    monkeypatch.setattr(owned.c, 'WinDLL', lambda *_a, **_k: api, raising=False)
    def popen(*_args, **kwargs):
        assert kwargs['creationflags'] == 4
        events.append('suspended-launch')
        return types.SimpleNamespace(pid=123, _handle=123)
    monkeypatch.setattr(owned.subprocess, 'Popen', popen)
    monkeypatch.setattr(owned.OwnedCommand, '_resume_owned_threads', lambda _self: events.append('resume'))
    command = owned.OwnedCommand(['synthetic.exe'])
    assert command.job == 99
    assert events == ['CreateJobObjectW', 'SetInformationJobObject', 'suspended-launch',
                      'AssignProcessToJobObject', 'resume']
