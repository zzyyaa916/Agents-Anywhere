"""Control-flow safety only. These tests never certify Windows/Oracle/desktop acceptance."""
import json
import sys

import pytest

from experiments.a8_joint_acceptance import runner


def test_owned_env_passes_only_the_joint_service_settings(tmp_path, monkeypatch):
    settings = {
        'AA_JOINT_ORACLE_TARGET': 'fixture@oracle', 'AA_JOINT_ORACLE_ROOT': '/fixture/checkout',
        'AA_JOINT_TEST_DATABASE': 'aa_joint_test_fixture', 'AA_JOINT_PG_HOSTPORT': '127.0.0.1:6543',
        'AA_JOINT_PG_USER': 'fixture', 'AA_JOINT_REDIS_PORT': '6390',
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv('AGENT_SERVER_SECRET', 'synthetic-not-for-propagation')
    monkeypatch.setenv('AA_JOINT_UNRELATED', 'synthetic-not-for-propagation')
    env = runner.owned_env(tmp_path, tmp_path / 'codex.exe')
    for name, value in {'AA_JOINT_SSH_CONFIG': '/fixture/ssh_config', 'AA_JOINT_TRANSPORT': 'ai-ssh',
                        'AA_JOINT_ADMISSION': 'direct'}.items():
        monkeypatch.setenv(name, value)
        settings[name] = value
    env = runner.owned_env(tmp_path, tmp_path / 'codex.exe')
    assert all(env[name] == value for name, value in settings.items())
    assert 'AGENT_SERVER_SECRET' not in env and 'AA_JOINT_UNRELATED' not in env
    assert env['CODEX_HOME'] == str(tmp_path / 'codex')


@pytest.mark.parametrize('mode', ['independent', 'self', 'legacy-self'])
def test_materials_checks_independent_review_per_driver(tmp_path, monkeypatch, mode):
    monkeypatch.setattr(runner, 'REPO', tmp_path)
    directory = tmp_path / 'experiments/a8_joint_acceptance'
    directory.mkdir(parents=True)
    drivers = {}
    for key in runner.DRIVERS:
        script = directory / (key + '.py')
        script.write_text('# synthetic material fixture; never an executable acceptance driver\n')
        author = 'Claude Code' if key in {'oracle', 'files'} else 'Codex'
        reviewer = 'Codex' if author == 'Claude Code' else 'Claude Code'
        drivers[key] = {'path': str(script.relative_to(tmp_path)), 'sha256': runner.digest(script),
                        'sourceCommit': 'a' * 40, 'author': author,
                        'reviewer': author if mode == 'self' else reviewer, 'reviewEvidenceCommit': 'b' * 40}
    data = {'version': 1, 'drivers': drivers, 'protocolFields': ['workId'],
            'service': {'database': 'aa_joint_test_fixture', 'redisScope': 'dedicated-test-instance',
                        'listenHost': '127.0.0.1'}}
    if mode == 'legacy-self':
        data['reviewer'] = 'Claude Code'
        for item in drivers.values():
            item.pop('reviewer')
    (directory / 'joint-materials.json').write_text(json.dumps(data))
    monkeypatch.setattr(runner, 'git_identity', lambda *_a: True)  # git records: see test_b3_review_identity

    class Evidence:
        root = tmp_path
        def run(self, label, argv):
            script = tmp_path / argv[-1].split(':', 1)[1]
            output = tmp_path / (label + '.log')
            output.write_bytes(script.read_bytes())
            return {'exitCode': 0, 'stdout': output.name}

    actual, reasons = runner.materials(Evidence())
    assert (actual is None) is (mode != 'independent')
    assert bool(reasons) is (mode != 'independent')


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
    import psutil

    childfile = tmp_path / 'child.json'
    code = 'import subprocess,sys,time,pathlib,json,psutil; p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"]); owned=psutil.Process(p.pid); pathlib.Path(sys.argv[1]).write_text(json.dumps({"pid":p.pid,"created":owned.create_time(),"exe":owned.exe()})); time.sleep(60)'
    evidence = runner.Evidence(tmp_path / 'evidence')
    record = evidence.run('tree-timeout', [sys.executable, '-c', code, str(childfile)], timeout=0.8)
    assert record['exitCode'] == 124
    identity = json.loads(childfile.read_text())
    def owned_alive():
        try:
            process = psutil.Process(identity['pid'])
            return (process.create_time() == identity['created'] and process.exe() == identity['exe']
                    and process.status() != psutil.STATUS_ZOMBIE)
        except psutil.NoSuchProcess:
            return False
    try:
        assert not owned_alive(), 'owned descendant survived its executor timeout'
    finally:
        if owned_alive():
            process = psutil.Process(identity['pid'])
            if process.create_time() == identity['created'] and process.exe() == identity['exe']:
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


@pytest.mark.parametrize('mode', ['aa-task-run', 'direct'])
def test_oracle_preflight_states_target_and_admission_explicitly(tmp_path, monkeypatch, mode):
    from experiments.a8_joint_acceptance import ssh_trust
    monkeypatch.setenv('AA_JOINT_ADMISSION', mode)
    monkeypatch.setenv('AA_JOINT_ORACLE_TARGET', 'user@host')  # direct requires the named target
    monkeypatch.setattr(ssh_trust, 'resolve', lambda target, env=None: {'config': '/c'})
    monkeypatch.setattr(ssh_trust, 'argv', lambda target, remote, env=None: ['ssh', target, remote])
    seen = []
    class Evidence:
        root = tmp_path
        def run(self, label, argv, **kwargs):
            seen.append(argv)
            return {'exitCode': 0}
    assert runner.oracle_preflight(Evidence(), 'user@host', '/srv/aa') is True
    assert ('env AA_JOINT_TRANSPORT=local AA_JOINT_ADMISSION=' + mode
            + ' AA_JOINT_ORACLE_TARGET=user@host AA_JOINT_ORACLE_ROOT=/srv/aa') in seen[0][-1]


@pytest.mark.parametrize('mode', ['', 'none', 'off'])
def test_oracle_preflight_unknown_admission_mode_refused_before_connecting(tmp_path, monkeypatch, mode):
    monkeypatch.setenv('AA_JOINT_ADMISSION', mode)
    evidence = runner.Evidence(tmp_path / 'evidence')
    assert runner.oracle_preflight(evidence, 'user@host', '/srv/aa') is False
    assert not evidence.records


@pytest.mark.parametrize('named', [None, '', 'other@host', ' user@host'])
def test_direct_preflight_requires_the_explicitly_named_target(tmp_path, monkeypatch, named):
    """DIRECT-02: the entry script's default --oracle-target is not an operator choice."""
    monkeypatch.setenv('AA_JOINT_ADMISSION', 'direct')
    if named is None:
        monkeypatch.delenv('AA_JOINT_ORACLE_TARGET', raising=False)
    else:
        monkeypatch.setenv('AA_JOINT_ORACLE_TARGET', named)
    evidence = runner.Evidence(tmp_path / 'evidence')
    assert runner.oracle_preflight(evidence, 'user@host', '/srv/aa') is False
    assert not evidence.records and not (evidence.root / 'ssh-trust.json').exists()


def test_admission_mode_preflight_keeps_entry_default_target(tmp_path, monkeypatch):
    from experiments.a8_joint_acceptance import ssh_trust
    monkeypatch.delenv('AA_JOINT_ADMISSION', raising=False)
    monkeypatch.delenv('AA_JOINT_ORACLE_TARGET', raising=False)
    monkeypatch.setattr(ssh_trust, 'resolve', lambda target, env=None: {'config': '/c'})
    monkeypatch.setattr(ssh_trust, 'argv', lambda target, remote, env=None: ['ssh', target, remote])
    class Evidence:
        root = tmp_path
        def run(self, label, argv, **kwargs):
            return {'exitCode': 0}
    assert runner.oracle_preflight(Evidence(), 'ubuntu@161.33.165.197', '/srv/aa') is True
