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
    monkeypatch.setattr(oracle, "_ssh", lambda remote, stem, timeout: {
        "exitCode": 1, "logs": ["a.stdout.log", "a.stderr.log"], "sha256": {}, "argv": []})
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
        return {"exitCode": 0, "logs": [out.name, err.name], "sha256": {}, "argv": []}

    monkeypatch.setattr(files, "_local", fake_local)
    monkeypatch.setattr(oracle, "_ssh", lambda remote, stem, timeout: {
        "exitCode": 0, "logs": ["s.stdout.log", "s.stderr.log"], "sha256": {}, "argv": []})
    receipt = tmp_path / "receipt.json"
    assert files.run(receipt) == 1
    assert json.loads(receipt.read_text())["results"]["a12"]["status"] == "FAIL"


def test_executors_import_when_run_by_path():
    for name in ("claude_r1_oracle.py", "claude_a12_files.py"):
        script = Path(__file__).with_name(name)
        result = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True, timeout=30, check=False)
        assert result.returncode == 0, result.stderr
