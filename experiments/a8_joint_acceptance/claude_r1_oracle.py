"""Joint executor 'oracle' (categories oracle_server, r1). Author: Claude Code.

Runs from the Windows joint window. All Server work happens on the Oracle
host over SSH against a DEDICATED aa_joint_test_* PostgreSQL database and a
dedicated Redis instance on loopback. Never touches agents_anywhere or
agents_anywhere_fork, never starts or stops other services.

--preflight-only: read-only readiness (dedicated DB reachable, Redis PING,
  migration head v2_74 present in source); no writes.
default: run the R1 unit and real-PG lifecycle/board suites; receipt PASS only
  when the remote command actually ran and exited 0. Evidence files are raw
  stdout/stderr with exit codes, saved in this run's evidence directory.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

TARGET = os.environ.get("AA_JOINT_ORACLE_TARGET", "ubuntu@161.33.165.197")
ROOT = os.environ.get("AA_JOINT_ORACLE_ROOT", "")
DATABASE = os.environ.get("AA_JOINT_TEST_DATABASE", "aa_joint_test_r1")
PG_URL_HOST = os.environ.get("AA_JOINT_PG_HOSTPORT", "127.0.0.1:5432")
PG_USER = os.environ.get("AA_JOINT_PG_USER", "aa_joint")
REDIS_PORT = os.environ.get("AA_JOINT_REDIS_PORT", "6390")
R1_TESTS = ["unit_tests/test_execution_lifecycle.py", "unit_tests/test_codex_independent_r1_review.py",
            "tests/test_execution_lifecycle_integration.py", "tests/test_board_queue_dispatch.py",
            "tests/test_task_board.py", "tests/test_board_review_integration.py"]


def _safe_inputs():
    if not re.fullmatch(r"aa_joint_test_[a-z0-9_]+", DATABASE) or DATABASE in {"agents_anywhere", "agents_anywhere_fork"}:
        raise ValueError("a dedicated aa_joint_test_* database is required")
    if not re.fullmatch(r"[A-Za-z0-9_.@:\[\]-]+", TARGET) or TARGET.startswith("-"):
        raise ValueError("invalid Oracle SSH target")
    if not ROOT.startswith("/"):
        raise ValueError("AA_JOINT_ORACLE_ROOT must be the absolute checkout path on Oracle")
    if not PG_URL_HOST.startswith(("127.0.0.1:", "[::1]:")):
        raise ValueError("PostgreSQL must be reached on Oracle loopback")


def _ssh(remote: str, log_stem: Path, timeout: int) -> dict:
    argv = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", TARGET, remote]
    out, err = log_stem.with_suffix(".stdout.log"), log_stem.with_suffix(".stderr.log")
    with out.open("xb") as so, err.open("xb") as se:
        try:
            code = subprocess.run(argv, stdout=so, stderr=se, timeout=timeout, check=False).returncode
        except subprocess.TimeoutExpired:
            code = 124
    digest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (out, err)}
    return {"argv": argv, "exitCode": code, "logs": [out.name, err.name], "sha256": digest}


def _expected_commit() -> str:
    """The Oracle checkout must be exactly the commit this Windows checkout runs."""
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=Path(__file__).resolve().parents[2],
                          capture_output=True, text=True, timeout=30, check=False).stdout.strip()
    if not re.fullmatch(r"[0-9a-f]{40}", head):
        raise ValueError("local checkout commit unavailable")
    return head


def _remote(body: str, *, admitted: bool) -> str:
    """Strict remote shell: any failure aborts; checkout and baseline are verified first.

    Heavy test work goes through the existing aa-task-run admission (no new scheduler);
    if admission is unavailable the step fails instead of bypassing it.
    """
    runner = "aa-task-run --class heavy -- " if admitted else ""
    return ("set -eu; cd " + shlex.quote(ROOT + "/server") + "; "
            "test \"$(git rev-parse HEAD)\" = " + shlex.quote(_expected_commit()) + "; "
            + _remote_env() + runner + body)


def _remote_env() -> str:
    url = f"postgresql+asyncpg://{PG_USER}@{PG_URL_HOST}/{DATABASE}"
    return (f"export AGENT_SERVER_TEST_DB_URL={shlex.quote(url)} "
            f"AGENT_SERVER_REDIS_URL=redis://127.0.0.1:{REDIS_PORT}/0 TZ=Asia/Shanghai; ")


def preflight(evidence: Path) -> int:
    _safe_inputs()
    remote = _remote("grep -q 'CURRENT_SCHEMA_REVISION = \"v2_74\"' agent_server/infra/db/migrations.py && "
              "redis-cli -p " + shlex.quote(REDIS_PORT) + " PING | grep -q PONG && "
              ".venv/bin/python -c \"import asyncio,os,asyncpg;"
              "u=os.environ['AGENT_SERVER_TEST_DB_URL'].replace('+asyncpg','');"
              "asyncio.run(asyncpg.connect(u)).is_closed() is False or exit(1)\"", admitted=False)
    record = _ssh(remote, evidence / "oracle-preflight", 60)
    print(json.dumps({"preflight": record["exitCode"] == 0}))
    return 0 if record["exitCode"] == 0 else 2


def run(receipt: Path) -> int:
    _safe_inputs()
    evidence = receipt.parent
    remote = _remote(".venv/bin/python -m pytest -q -p no:cacheprovider " + " ".join(map(shlex.quote, R1_TESTS)),
                     admitted=True)
    record = _ssh(remote, evidence / "oracle-r1-suite", 1800)
    ok = record["exitCode"] == 0
    item = {"status": "PASS" if ok else "FAIL", "provenance": "real" if ok else "unproved",
            "evidence": record["logs"], "exitCode": record["exitCode"], "sha256": record["sha256"],
            "scope": ("single-process Server test suites (TestClient + handler) on Oracle real PostgreSQL; "
                      "NOT dual-Server/Redis interleaving (TA-03) and NOT desktop/runtime execution")}
    payload = {"driver": "oracle", "author": "Claude Code",
               "results": {"oracle_server": dict(item), "r1": dict(item)}}
    with receipt.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, indent=2)
        stream.write("\n")
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-only", action="store_true")
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--run-id")
    args = parser.parse_args()
    try:
        if args.preflight_only:
            target = Path(os.environ.get("AA_JOINT_EVIDENCE_DIR") or Path.cwd())
            return preflight(target)
        if args.receipt is None:
            raise ValueError("--receipt is required")
        return run(args.receipt)
    except (ValueError, OSError) as error:
        print(json.dumps({"error": type(error).__name__, "detail": str(error)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
