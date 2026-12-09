"""Joint executor 'files' (categories a12, permissions). Author: Claude Code.

a12: runs the Connector file boundary suites on THIS host (the Windows joint
  window, real NTFS): junction / reparse-point escape, root replaced by a
  junction, case and prefix handling, write escape, plus the generic
  file_ops and handle-based boundary tests. Windows-only tests must actually
  execute here; any skip of them fails the category.
permissions: runs the A-12 Server authorization suite on Oracle over SSH
  against the dedicated aa_joint_test_* database (grants, revocation, tokens,
  transfers, cross-user/session isolation, legacy Connector closure).

PASS requires an exit code of 0 and, for a12 on Windows, zero skipped
Windows boundary tests. Evidence is raw stdout/stderr with SHA-256.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:  # executed by path from the joint runner
    sys.path.insert(0, str(REPO))

from experiments.a8_joint_acceptance import claude_r1_oracle as oracle

# test_secure_fs.py is the Linux (openat) implementation suite; Windows runs its own suite.
CONNECTOR_TESTS = ["tests/test_secure_fs_windows.py", "tests/test_file_ops.py"]
SERVER_TESTS = ["tests/test_file_access_integration.py", "unit_tests/test_file_access.py"]


def _local(argv, stem: Path, cwd: Path, timeout: int) -> dict:
    out, err = stem.with_suffix(".stdout.log"), stem.with_suffix(".stderr.log")
    with out.open("xb") as so, err.open("xb") as se:
        try:
            code = subprocess.run(argv, cwd=cwd, stdout=so, stderr=se, timeout=timeout, check=False).returncode
        except subprocess.TimeoutExpired:
            code = 124
    digest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (out, err)}
    return {"argv": [str(a) for a in argv], "exitCode": code, "logs": [out.name, err.name], "sha256": digest,
            "inProcess": True}


def _admitted_connector(log_stem: Path) -> dict:
    import shlex

    command = ["timeout", "-k", str(oracle.KILL_AFTER), "900", oracle.CONNECTOR_PYTHON, "-m", "pytest", "-q",
               "-p", "no:cacheprovider", "-rs", *CONNECTOR_TESTS]
    remote = "set -eu; cd " + shlex.quote(oracle.ROOT + "/connector") + "; " + oracle._governed(command, 900)
    record = oracle._ssh(remote, log_stem, 900 + oracle.ADMISSION_WAIT + 2 * oracle.KILL_AFTER + 60)
    return {"argv": record["argv"] + ["<stdin: governed connector tests>"], "exitCode": record["exitCode"],
            "logs": record["logs"], "sha256": record["sha256"]}


def _connector_stage(evidence: Path) -> dict:
    """The Windows window is itself the target of the Windows boundary tests, so it runs them
    in-process there. On every other platform the stage goes to the explicitly configured
    target under the configured admission mode; there is no local fallback (d646c299 TA-01)."""
    if sys.platform == "win32" and oracle.TRANSPORT != "ai-ssh":
        return _local([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rs", *CONNECTOR_TESTS],
                      evidence / "files-connector-boundary", REPO / "connector", 900)
    return _admitted_connector(evidence / "files-connector-boundary")


def run(receipt: Path) -> int:
    evidence = receipt.parent
    oracle._safe_inputs()  # missing/invalid parameters stop here, before anything is launched
    connector = _connector_stage(evidence)
    output = (evidence / connector["logs"][0]).read_text(errors="replace")
    windows_skipped = bool(re.search(r"SKIPPED.*test_secure_fs_windows", output))
    a12_ok = connector["exitCode"] == 0 and sys.platform == "win32" and not windows_skipped
    import time

    token = oracle._new_token()
    remote = oracle._remote([oracle.SERVER_PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider", *SERVER_TESTS],
                            admitted=True, token=token)
    deadline = int(time.monotonic()) + oracle.REMOTE_LIMIT + oracle.ADMISSION_WAIT + oracle.KILL_AFTER
    server = oracle._ssh(remote, evidence / "files-server-authorization", oracle.REMOTE_LIMIT + oracle.ADMISSION_WAIT + 2 * oracle.KILL_AFTER + 60,
                         token=token, remote_deadline=deadline)
    perm_ok = server["exitCode"] == 0
    payload = {"driver": "files", "author": "Claude Code", "results": {
        "a12": {"status": "PASS" if a12_ok else "FAIL", "provenance": "real" if a12_ok else "unproved",
                "platform": "Windows" if sys.platform == "win32" else sys.platform,
                "evidence": connector["logs"], "exitCode": connector["exitCode"],
                "windowsBoundaryTestsSkipped": windows_skipped, "sha256": connector["sha256"],
                "execution": ({"target": "this Windows window", "transport": "in-process", "admission": "none"}
                              if connector.get("inProcess") else oracle.execution_record()),
                "scope": "Connector file boundary on this host's real filesystem"},
        "permissions": {"status": "PASS" if perm_ok else "FAIL", "provenance": "real" if perm_ok else "unproved",
                        "evidence": server["logs"], "exitCode": server["exitCode"], "sha256": server["sha256"],
                        "remoteCleanup": server["remoteCleanup"], "execution": oracle.execution_record(),
                        "scope": ("single-process Server authorization suites on Oracle real PostgreSQL; "
                                  "Connector side covered by the a12 category on this host")},
    }}
    with receipt.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, indent=2)
        stream.write("\n")
    return 0 if a12_ok and perm_ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--run-id")
    args = parser.parse_args()
    try:
        return run(args.receipt)
    except (ValueError, OSError) as error:
        print(json.dumps({"error": type(error).__name__, "detail": str(error)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
