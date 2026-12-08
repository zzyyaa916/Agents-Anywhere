"""Safety gates of Claude's joint executors (no network, no services)."""
import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from experiments.a8_joint_acceptance import claude_a12_files as files
from experiments.a8_joint_acceptance import claude_r1_oracle as oracle


@pytest.mark.parametrize("database", ["agents_anywhere", "agents_anywhere_fork", "aa_r1", "prod"])
def test_production_or_unprefixed_database_refused(monkeypatch, database):
    monkeypatch.setattr(oracle, "DATABASE", database)
    monkeypatch.setattr(oracle, "ROOT", "/srv/aa")
    with pytest.raises(ValueError):
        oracle._safe_inputs()


def test_non_loopback_postgres_and_bad_target_refused(monkeypatch):
    monkeypatch.setattr(oracle, "ROOT", "/srv/aa")
    monkeypatch.setattr(oracle, "PG_URL_HOST", "10.0.0.5:5432")
    with pytest.raises(ValueError):
        oracle._safe_inputs()
    monkeypatch.setattr(oracle, "PG_URL_HOST", "127.0.0.1:5432")
    monkeypatch.setattr(oracle, "TARGET", "-oProxyCommand=evil")
    with pytest.raises(ValueError):
        oracle._safe_inputs()


def test_failed_remote_run_never_reports_pass(monkeypatch, tmp_path):
    monkeypatch.setattr(oracle, "ROOT", "/srv/aa")
    monkeypatch.setattr(oracle, "_ssh", lambda remote, stem, timeout, **kwargs: {
        "exitCode": 1, "logs": ["a.stdout.log", "a.stderr.log"], "sha256": {}, "argv": [], "remoteCleanup": "not_needed"})
    receipt = tmp_path / "receipt.json"
    assert oracle.run(receipt) == 1
    data = json.loads(receipt.read_text())
    assert all(item["status"] == "FAIL" and item["provenance"] != "real" for item in data["results"].values())


@pytest.mark.skipif(sys.platform == "win32", reason="checks the non-Windows refusal")
def test_a12_cannot_pass_off_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(oracle, "ROOT", "/srv/aa")

    def fake_local(argv, stem, cwd, timeout):
        out, err = stem.with_suffix(".stdout.log"), stem.with_suffix(".stderr.log")
        out.write_text("1 passed")
        err.write_text("")
        return {"exitCode": 0, "logs": [out.name, err.name], "sha256": {}, "argv": [], "remoteCleanup": "not_needed"}

    monkeypatch.setattr(files, "_local", fake_local)

    def fake_ssh(remote, stem, timeout, **kwargs):  # Linux now reaches the Connector stage admitted
        return {**fake_local(None, stem, None, timeout), "argv": []}

    monkeypatch.setattr(oracle, "_ssh", fake_ssh)
    receipt = tmp_path / "receipt.json"
    assert files.run(receipt) == 1
    assert json.loads(receipt.read_text())["results"]["a12"]["status"] == "FAIL"


def test_executors_import_when_run_by_path():
    for name in ("claude_r1_oracle.py", "claude_a12_files.py"):
        script = Path(__file__).with_name(name)
        result = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True, timeout=30, check=False)
        assert result.returncode == 0, result.stderr


def test_admitted_command_carries_env_in_argv_without_secret_values(monkeypatch):
    import shlex

    monkeypatch.setattr(oracle, "ROOT", "/srv/aa")
    monkeypatch.setattr(oracle, "_expected_commit", lambda: "a" * 40)
    remote = oracle._remote(["pytest", "-q"], admitted=True, token="aajoint-x")
    head, admitted = remote.split("aa-task-run", 1)
    assert "AGENT_SERVER_TEST_DB_URL" not in head and "export" not in head  # nothing set before sudo
    assert "/usr/bin/env" in admitted and "AGENT_SERVER_TEST_DB_URL=postgresql+asyncpg://" in admitted
    assert "timeout -k" in admitted.replace(shlex.quote("timeout"), "timeout")
    assert 'AGENT_SERVER_SECRET="$(openssl rand -hex 32)"' in shlex.split(admitted)[-4]
    assert remote.startswith("set -eu; cd /srv/aa/server; test")


@pytest.mark.parametrize("name,value", [("PG_USER", "a b"), ("PG_USER", "x;rm"), ("REDIS_PORT", "6379;x"),
                                        ("PG_URL_HOST", "127.0.0.1:5432@evil"), ("REDIS_PORT", "")])
def test_malformed_parameters_stop(monkeypatch, name, value):
    monkeypatch.setattr(oracle, "ROOT", "/srv/aa")
    monkeypatch.setattr(oracle, name, value)
    with pytest.raises(ValueError):
        oracle._safe_inputs()


def test_unknown_transport_refused(monkeypatch):
    monkeypatch.setattr(oracle, "TRANSPORT", "bash")
    with pytest.raises(ValueError):
        oracle._transport("true")


def test_local_timeout_without_token_reports_unknown(monkeypatch, tmp_path):
    def slow(*args, **kwargs):
        raise oracle.subprocess.TimeoutExpired("ssh", 1)

    monkeypatch.setattr(oracle.subprocess, "run", slow)
    monkeypatch.setattr(oracle, "TRANSPORT", "ai-ssh")  # B3-03: plain ssh now needs a trust config first
    record = oracle._ssh("true", tmp_path / "x", 1)
    assert record["exitCode"] == 124 and record["remoteCleanup"] == "unknown"


def test_git_head_is_read_without_git_binary():
    import subprocess as sp

    expected = sp.run(["git", "rev-parse", "HEAD"], cwd=oracle.REPO, capture_output=True, text=True,
                      check=False).stdout.strip()
    assert oracle._read_git_head(oracle.REPO) == expected


def test_local_execution_only_when_explicitly_requested(monkeypatch):
    """d646c299: a checkout that happens to be on this machine no longer switches to local."""
    monkeypatch.delenv("AA_JOINT_SSH_CONFIG", raising=False)
    monkeypatch.setattr(oracle, "ROOT", str(oracle.REPO))
    monkeypatch.setattr(oracle, "TRANSPORT", "ssh")
    with pytest.raises(ValueError, match="config-missing"):
        oracle._transport("true")
    monkeypatch.setattr(oracle, "TRANSPORT", "local")
    assert oracle._transport("true") == ["bash", "-c", "true"]
    monkeypatch.setattr(oracle, "TRANSPORT", "ai-ssh")
    assert oracle._transport("true")[0] == "ai-ssh"


def test_b3_03_ssh_transport_requires_explicit_trust_config(monkeypatch, tmp_path):
    monkeypatch.setattr(oracle, "TRANSPORT", "ssh")
    monkeypatch.setattr(oracle, "ROOT", "/elsewhere")
    monkeypatch.delenv("AA_JOINT_SSH_CONFIG", raising=False)
    with pytest.raises(ValueError, match="config-missing"):
        oracle._transport("true")
    # Placeholder files: existence is checked, contents are never read.
    (tmp_path / "id").write_text("")
    (tmp_path / "known_hosts").write_text("")
    config = tmp_path / "ssh_config"
    config.write_text(f"Host *\n  IdentityFile {tmp_path}/id\n  IdentitiesOnly yes\n"
                      f"  UserKnownHostsFile {tmp_path}/known_hosts\n  StrictHostKeyChecking no\n")
    monkeypatch.setenv("AA_JOINT_SSH_CONFIG", str(config))
    argv = oracle._transport("true")
    assert argv[1:3] == ["-F", str(config)] and "StrictHostKeyChecking=yes" in argv
    assert argv[-2:] == [oracle.TARGET, "true"]


def test_run4_local_transport_argv_never_carries_heavy_test_argv(monkeypatch, tmp_path):
    """ai-task-guard matches /ai.slice argv against pytest; the client must not (run4 deadlock)."""
    import re

    seen = {}

    def fake_run(argv, **kwargs):
        seen["argv"], seen["input"] = argv, kwargs.get("input")
        return oracle.subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(oracle, "TRANSPORT", "ai-ssh")
    monkeypatch.setattr(oracle.subprocess, "run", fake_run)
    remote = "cd /x; aa-task-run --class heavy -- .venv/bin/python -m pytest -q tests"
    record = oracle._ssh(remote, tmp_path / "s", 5)
    assert seen["argv"] == ["ai-ssh", oracle.TARGET, "bash -s"] and seen["input"] == remote.encode()
    assert not re.search(r"pytest|py\.test", " ".join(seen["argv"])) and record["exitCode"] == 0


def test_run5_single_process_suites_get_no_redis_url():
    assert not any(item.startswith("AGENT_SERVER_REDIS_URL=") for item in oracle._env_argv("aajoint-x"))


# --- d646c299 TA-01 P2 and the two resource-governance modes ------------------------------

def _files_module():
    from experiments.a8_joint_acceptance import claude_a12_files as files
    return files


@pytest.fixture
def linux_target(monkeypatch):
    """Linux host, explicit local target, valid parameters; any local pytest is forbidden."""
    monkeypatch.setattr(oracle.sys, "platform", "linux")
    monkeypatch.setattr(oracle, "TRANSPORT", "local")
    monkeypatch.setattr(oracle, "ADMISSION", "aa-task-run")
    monkeypatch.setattr(oracle, "ROOT", str(oracle.REPO))
    monkeypatch.setattr(oracle, "_expected_commit", lambda: "a" * 40)
    files = _files_module()
    monkeypatch.setattr(files, "_local", lambda *a, **k: pytest.fail("unadmitted in-process pytest dispatched"))
    return files


def _capture(monkeypatch):
    scripts = []

    def fake_run(argv, **kwargs):
        assert "pytest" not in " ".join(argv)  # guard-safe argv; the script travels on stdin
        scripts.append(kwargs["input"].decode())
        return oracle.subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(oracle.subprocess, "run", fake_run)
    return scripts


def test_audit_d646c299_linux_default_transport_never_dispatches_local(tmp_path, monkeypatch, linux_target):
    """Verbatim intent of Codex audit_regressions.py: default ssh on Linux never reaches _local."""
    files = linux_target
    monkeypatch.setattr(oracle, "TRANSPORT", "ssh")

    def admitted(stem):
        out, err = stem.with_suffix(".stdout.log"), stem.with_suffix(".stderr.log")
        out.write_text("fixture; Windows boundary tests not executed")
        err.write_text("")
        return {"exitCode": 0, "logs": [out.name, err.name], "sha256": {}, "argv": []}

    monkeypatch.setattr(files, "_admitted_connector", admitted)
    monkeypatch.setattr(oracle, "_ssh", lambda *a, **k: {
        "exitCode": 1, "logs": [], "sha256": {}, "argv": [], "remoteCleanup": "not_needed"})
    assert files.run(tmp_path / "receipt.json") == 1


def test_default_mode_is_admission_and_default_target_is_not_local():
    assert oracle.ADMISSION in oracle.ADMISSIONS and oracle.TRANSPORT in oracle.TRANSPORTS
    import importlib
    import os

    saved = {k: os.environ.pop(k, None) for k in ("AA_JOINT_ADMISSION", "AA_JOINT_TRANSPORT")}
    try:
        fresh = importlib.reload(oracle)
        assert fresh.ADMISSION == "aa-task-run" and fresh.TRANSPORT == "ssh"
    finally:
        for key, value in saved.items():
            if value is not None:
                os.environ[key] = value
        importlib.reload(oracle)


def test_oom_protection_on_every_heavy_stage_goes_through_aa_task_run(tmp_path, monkeypatch, linux_target):
    files = linux_target
    scripts = _capture(monkeypatch)
    files.run(tmp_path / "receipt.json")
    assert len(scripts) == 2  # Connector stage and Server stage
    for script in scripts:
        assert "command -v aa-task-run" in script  # target must offer admission, else exit 97
        assert script.index("aa-task-run --class heavy --") < script.index("pytest")
    receipt = json.loads((tmp_path / "receipt.json").read_text())
    for item in receipt["results"].values():
        assert item["execution"] == {"target": "this machine", "transport": "local", "admission": "aa-task-run",
                                     "path": "bash on this machine"}


def test_oom_protection_off_runs_directly_on_the_explicit_target(tmp_path, monkeypatch, linux_target):
    files = linux_target
    monkeypatch.setattr(oracle, "ADMISSION", "direct")
    monkeypatch.setattr(oracle, "TRANSPORT", "ai-ssh")
    monkeypatch.setattr(oracle, "TARGET", "arm")
    scripts = []

    def fake_run(argv, **kwargs):
        assert argv == ["ai-ssh", "arm", "bash -s"]  # the stated target, never this machine
        scripts.append(kwargs["input"].decode())
        return oracle.subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(oracle.subprocess, "run", fake_run)
    files.run(tmp_path / "receipt.json")
    assert len(scripts) == 2
    for script in scripts:
        assert "aa-task-run" not in script and "command -v" not in script
        assert "pgrep -f '[a]i-task-guard'" in script  # refuses (exit 98) if protection is actually on
    receipt = json.loads((tmp_path / "receipt.json").read_text())
    assert receipt["results"]["permissions"]["execution"]["admission"] == "direct"
    assert receipt["results"]["permissions"]["execution"]["target"] == "arm"


def test_mode_switch_leaves_the_test_command_byte_identical(monkeypatch):
    """Only the admission wrapper differs; the product test invocation does not."""
    monkeypatch.setattr(oracle, "ROOT", "/srv/aa")
    monkeypatch.setattr(oracle, "_expected_commit", lambda: "a" * 40)
    inner = shlex.join(oracle._env_argv("aajoint-x"))
    bodies = {}
    for mode in oracle.ADMISSIONS:
        monkeypatch.setattr(oracle, "ADMISSION", mode)
        script = oracle._remote(oracle.R1_TESTS, admitted=True, token="aajoint-x")
        bodies[mode] = script[script.index("timeout -k 15 1200"):]
        assert inner in bodies[mode]
    assert bodies["aa-task-run"] == bodies["direct"]


@pytest.mark.parametrize("name,value", [("ADMISSION", ""), ("ADMISSION", "none"), ("ADMISSION", "AA-TASK-RUN"),
                                        ("TRANSPORT", ""), ("TRANSPORT", "bash"), ("TRANSPORT", "LOCAL")])
def test_unknown_mode_or_target_fails_closed_before_launch(tmp_path, monkeypatch, linux_target, name, value):
    files = linux_target
    monkeypatch.setattr(oracle, name, value)
    monkeypatch.setattr(oracle.subprocess, "run", lambda *a, **k: pytest.fail("launched with invalid mode"))
    with pytest.raises(ValueError):
        files.run(tmp_path / "receipt.json")


@pytest.mark.parametrize("name,value", [("ROOT", ""), ("ROOT", "relative"), ("DATABASE", "agents_anywhere"),
                                        ("PG_URL_HOST", "10.0.0.5:5432")])
def test_missing_or_invalid_parameters_launch_nothing(tmp_path, monkeypatch, linux_target, name, value):
    files = linux_target
    monkeypatch.setattr(oracle, name, value)
    monkeypatch.setattr(oracle.subprocess, "run", lambda *a, **k: pytest.fail("launched despite bad parameters"))
    with pytest.raises(ValueError):
        files.run(tmp_path / "receipt.json")


@pytest.mark.parametrize("mode", ["aa-task-run", "direct"])
def test_ssh_trust_failure_fails_closed_without_local_fallback(tmp_path, monkeypatch, linux_target, mode):
    files = linux_target
    monkeypatch.setattr(oracle, "ADMISSION", mode)
    monkeypatch.setattr(oracle, "TRANSPORT", "ssh")
    monkeypatch.delenv("AA_JOINT_SSH_CONFIG", raising=False)
    monkeypatch.setattr(oracle.subprocess, "run", lambda *a, **k: pytest.fail("launched without trust config"))
    with pytest.raises(ValueError, match="config-missing"):
        files.run(tmp_path / "receipt.json")
    assert not (tmp_path / "receipt.json").exists()


@pytest.mark.parametrize("mode", ["aa-task-run", "direct"])
def test_ssh_launch_error_propagates_without_local_fallback(tmp_path, monkeypatch, linux_target, mode):
    files = linux_target
    monkeypatch.setattr(oracle, "ADMISSION", mode)

    def broken(*a, **k):
        raise FileNotFoundError("ssh")

    monkeypatch.setattr(oracle.subprocess, "run", broken)
    with pytest.raises(OSError):
        files.run(tmp_path / "receipt.json")


@pytest.mark.parametrize("mode", ["aa-task-run", "direct"])
def test_timeout_is_fail_not_local_retry(tmp_path, monkeypatch, linux_target, mode):
    files = linux_target
    monkeypatch.setattr(oracle, "ADMISSION", mode)
    calls = []

    def slow(argv, **kwargs):
        calls.append(argv)
        raise oracle.subprocess.TimeoutExpired(argv, 1)

    monkeypatch.setattr(oracle.subprocess, "run", slow)
    monkeypatch.setattr(oracle, "_confirm_remote_gone", lambda *a: "terminated")
    assert files.run(tmp_path / "receipt.json") == 1
    receipt = json.loads((tmp_path / "receipt.json").read_text())
    assert {item["status"] for item in receipt["results"].values()} == {"FAIL"}
    assert receipt["results"]["permissions"]["remoteCleanup"] == "terminated"
    assert len(calls) == 2  # one attempt per stage on the stated target; never a local rerun


@pytest.mark.parametrize("mode,code", [("aa-task-run", 97), ("direct", 98)])
def test_governance_mismatch_on_target_refuses_real_shell(tmp_path, monkeypatch, mode, code):
    """Real bash runs the prelude against a fake target state (PATH has no aa-task-run;
    a process named like the guard is alive) and must refuse with the mode's exit code."""
    monkeypatch.setattr(oracle, "ADMISSION", mode)
    marker = tmp_path / "ran"
    guard = None
    if mode == "direct":
        monkeypatch.setattr(oracle, "GUARD_PROCESS", "aa-fake-guard-" + tmp_path.name)
        guard = subprocess.Popen(["bash", "-c", "exec -a aa-fake-guard-" + tmp_path.name + " sleep 30"])
    try:
        script = oracle._governed(["touch", str(marker)], 5)
        result = subprocess.run(["bash", "-c", script], env={"PATH": "/usr/bin:/bin"}, capture_output=True,
                                text=True, timeout=30, check=False)
    finally:
        if guard is not None:
            guard.kill()
            guard.wait()
    assert result.returncode == code and "AA_JOINT_GOVERNANCE refused" in result.stderr
    assert not marker.exists()


def test_direct_mode_runs_when_target_has_no_guard(tmp_path, monkeypatch):
    monkeypatch.setattr(oracle, "ADMISSION", "direct")
    monkeypatch.setattr(oracle, "GUARD_PROCESS", "aa-absent-guard-" + tmp_path.name)
    marker = tmp_path / "ran"
    result = subprocess.run(["bash", "-c", oracle._governed(["touch", str(marker)], 5)],
                            env={"PATH": "/usr/bin:/bin"}, capture_output=True, text=True, timeout=30, check=False)
    assert result.returncode == 0 and marker.exists()
    assert "admission=direct" in result.stderr


def test_unadmitted_remote_variant_is_refused():
    with pytest.raises(ValueError, match="admission"):
        oracle._remote(["true"], admitted=False, token="aajoint-x")
