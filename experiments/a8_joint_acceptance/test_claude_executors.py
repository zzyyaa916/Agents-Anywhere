"""Safety gates of Claude's joint executors (no network, no services)."""
import json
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
    monkeypatch.setattr(oracle, "_ssh", lambda remote, stem, timeout, **kwargs: {
        "exitCode": 0, "logs": ["s.stdout.log", "s.stderr.log"], "sha256": {}, "argv": [], "remoteCleanup": "not_needed"})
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


def test_driver_on_oracle_checkout_runs_locally(monkeypatch):
    monkeypatch.setattr(oracle, "ROOT", str(oracle.REPO))
    assert oracle._transport("true")[:2] == ["bash", "-c"]
    monkeypatch.setattr(oracle, "TRANSPORT", "ai-ssh")  # explicit admitted transport is never bypassed
    assert oracle._transport("true")[0] == "ai-ssh"
    monkeypatch.setattr(oracle, "TRANSPORT", "ssh")
    monkeypatch.setattr(oracle, "ROOT", "/elsewhere")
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
