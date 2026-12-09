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

TARGET = os.environ.get("AA_JOINT_ORACLE_TARGET", "")  # no built-in host; must be named
# DIRECT-02: direct mode never uses the built-in default; the operator must name the target.
TARGET_EXPLICIT = "AA_JOINT_ORACLE_TARGET" in os.environ
ROOT = os.environ.get("AA_JOINT_ORACLE_ROOT", "")
DATABASE = os.environ.get("AA_JOINT_TEST_DATABASE", "aa_joint_test_r1")
PG_URL_HOST = os.environ.get("AA_JOINT_PG_HOSTPORT", "127.0.0.1:5432")
PG_USER = os.environ.get("AA_JOINT_PG_USER", "aa_joint")
REDIS_PORT = os.environ.get("AA_JOINT_REDIS_PORT", "6390")
PGPASSFILE = os.environ.get("AA_JOINT_PGPASSFILE", "")
# Interpreters on the target, owned by the accepting account (build_accept_env.sh). The
# relative default only fits an operator's own in-checkout venvs; never another account's.
SERVER_PYTHON = os.environ.get("AA_JOINT_SERVER_PYTHON", ".venv/bin/python")
CONNECTOR_PYTHON = os.environ.get("AA_JOINT_CONNECTOR_PYTHON", ".venv/bin/python")
R1_TESTS = ["unit_tests/test_execution_lifecycle.py", "unit_tests/test_codex_independent_r1_review.py",
            "tests/test_execution_lifecycle_integration.py", "tests/test_board_queue_dispatch.py",
            "tests/test_task_board.py", "tests/test_board_review_integration.py"]


def _new_token() -> str:
    import secrets

    return "aajoint-" + secrets.token_hex(16)


def _safe_modes():
    if TRANSPORT not in TRANSPORTS:
        raise ValueError("AA_JOINT_TRANSPORT must be one of " + ", ".join(TRANSPORTS))
    if ADMISSION not in ADMISSIONS:
        raise ValueError("AA_JOINT_ADMISSION must be one of " + ", ".join(ADMISSIONS))


def _safe_inputs():
    """Called first by preflight() and by both drivers' run(), before anything is launched."""
    _safe_modes()
    if ADMISSION == "direct" and TRANSPORT != "local" and not TARGET_EXPLICIT:  # DIRECT-02
        raise ValueError("direct mode requires AA_JOINT_ORACLE_TARGET to be set explicitly")
    if not re.fullmatch(r"aa_joint_test_[a-z0-9_]+", DATABASE) or DATABASE in {"agents_anywhere", "agents_anywhere_fork"}:
        raise ValueError("a dedicated aa_joint_test_* database is required")
    # Remote transports need an explicitly named target; there is no built-in host.
    if TRANSPORT != "local" and (not re.fullmatch(r"[A-Za-z0-9_.@:\[\]-]+", TARGET) or TARGET.startswith("-")):
        raise ValueError("invalid Oracle SSH target")
    if not ROOT.startswith("/"):
        raise ValueError("AA_JOINT_ORACLE_ROOT must be the absolute checkout path on Oracle")
    if not re.fullmatch(r"(127\.0\.0\.1|\[::1\]):[0-9]{2,5}", PG_URL_HOST):
        raise ValueError("PostgreSQL must be reached on Oracle loopback")
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", PG_USER):
        raise ValueError("invalid PostgreSQL role name")
    for interpreter in (SERVER_PYTHON, CONNECTOR_PYTHON):
        if interpreter != ".venv/bin/python" and not re.fullmatch(r"/[A-Za-z0-9_./-]{1,200}/bin/python3?", interpreter):
            raise ValueError("AA_JOINT_SERVER_PYTHON/AA_JOINT_CONNECTOR_PYTHON must be absolute venv interpreters")
    if PGPASSFILE and not re.fullmatch(r"/[A-Za-z0-9_./-]{1,200}", PGPASSFILE):
        raise ValueError("AA_JOINT_PGPASSFILE must be an absolute plain path")
    if not re.fullmatch(r"[0-9]{2,5}", REDIS_PORT):
        raise ValueError("invalid Redis port")


# Execution target and path, always explicit: "ssh" (explicit trust config), "ai-ssh"
# (verified Linux), or "local" (the operator states that this machine is the target).
# Nothing ever switches to local execution on its own (d646c299 TA-01).
TRANSPORT = os.environ.get("AA_JOINT_TRANSPORT", "ssh")
TRANSPORTS = ("ssh", "ai-ssh", "local")
# Resource admission on the target, independent of the transport and of product code:
# "aa-task-run" (OOM protection on; default, strictest) or "direct" (protection off; must be
# stated explicitly). The test command itself is identical in both modes.
ADMISSION = os.environ.get("AA_JOINT_ADMISSION", "aa-task-run")
ADMISSIONS = ("aa-task-run", "direct")
GUARD_PROCESS = "ai-task-guard"  # OOM protection daemon whose presence forbids direct mode
GUARD_QUERY_TIMEOUT = 10  # seconds; a hung query is "state unknown", never "absent"
GUARD_VISIBILITY_PROBE = "/proc/1/cmdline"  # unreadable when /proc hides other users' processes
REMOTE_LIMIT = 1200  # hard deadline for the admitted test itself (seconds)
ADMISSION_WAIT = 300  # additional bound for waiting in the heavy admission queue
KILL_AFTER = 15
STDIN_SHELL = "bash -s"
CLEANUP_GRACE = 30


REPO = Path(__file__).resolve().parents[2]


def _ssh_trust():
    """B3-03: the shared explicit SSH trust source (AA_JOINT_SSH_CONFIG, strict host keys)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import ssh_trust
    finally:
        sys.path.pop(0)
    return ssh_trust


def _transport(remote: str) -> list[str]:
    if TRANSPORT == "local":
        return ["bash", "-c", remote]
    if TRANSPORT == "ssh":
        return _ssh_trust().argv(TARGET, remote)
    if TRANSPORT == "ai-ssh":
        return ["ai-ssh", TARGET, remote]
    raise ValueError("unsupported transport")


def _ssh(remote: str, log_stem: Path, timeout: int, *, token: str | None = None,
         remote_deadline: int | None = None) -> dict:
    """Run one remote step; on local timeout/cancel, prove the remote task ended.

    The remote task is bounded by its own `timeout -k` deadline, so it ends even if
    this transport dies. After a local timeout we wait past that deadline and look
    for processes of our own UID carrying this run's unique token; the receipt says
    'terminated', 'still_running' or 'unknown' — never assumed.
    """
    # The remote script travels on stdin: ai-task-guard treats any /ai.slice process whose
    # argv mentions pytest as a heavy task and takes the heavy slot for it, so a local ssh
    # client carrying the test argv would hold the very lock aa-task-run waits for (run4).
    argv = _transport(STDIN_SHELL)
    out, err = log_stem.with_suffix(".stdout.log"), log_stem.with_suffix(".stderr.log")
    cleanup = "not_needed"
    with out.open("xb") as so, err.open("xb") as se:
        try:
            code = subprocess.run(argv, input=remote.encode(), stdout=so, stderr=se, timeout=timeout,
                                  check=False).returncode
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            code = 124
            cleanup = _confirm_remote_gone(token, remote_deadline) if token else "unknown"
    digest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (out, err)}
    return {"argv": argv, "stdin": "<remote command>", "exitCode": code,
            "logs": [out.name, err.name], "sha256": digest, "remoteCleanup": cleanup}


def _confirm_remote_gone(token: str, remote_deadline: int | None) -> str:
    import time

    if remote_deadline is not None:
        time.sleep(max(0, remote_deadline + KILL_AFTER + 5 - time.monotonic()))
    # Exact match on the run token in the environment of OUR OWN processes only; the
    # probe itself does not carry the variable, so it can never match itself.
    # The token arrives on stdin (never in the probe's argv), so the probe cannot
    # match itself. cmdline of every process catches a queued root-owned admission
    # waiter; environ of our own processes catches the running task.
    scan = ("import os,sys\n"
            "want=sys.stdin.readline().strip().encode()\n"
            "me=str(os.getpid());uid=os.getuid();hits=0\n"
            "for pid in filter(str.isdigit, os.listdir('/proc')):\n"
            "    if pid==me: continue\n"
            "    try:\n"
            "        if want in open('/proc/'+pid+'/cmdline','rb').read(): hits+=1; continue\n"
            "        if os.stat('/proc/'+pid).st_uid==uid and b'AA_JOINT_RUN_TOKEN='+want in "
            "open('/proc/'+pid+'/environ','rb').read().split(b'\\0'): hits+=1\n"
            "    except OSError: continue\n"
            "print('still_running' if hits else 'terminated')\n")
    probe = shlex.join(["python3", "-c", scan])
    for _ in range(3):
        try:
            result = subprocess.run(_transport(probe), input=token + "\n", capture_output=True, text=True,
                                    timeout=CLEANUP_GRACE, check=False)
        except subprocess.TimeoutExpired:
            continue
        state = result.stdout.strip().splitlines()[-1:] if result.returncode == 0 else []
        if state and state[0] in {"terminated", "still_running"}:
            return state[0]
    return "unknown"


def _expected_commit() -> str:
    """The Oracle checkout must be exactly the commit this Windows checkout runs."""
    head = _read_git_head(REPO)
    if not re.fullmatch(r"[0-9a-f]{40}", head or ""):
        raise ValueError("local checkout commit unavailable")
    return head


def _read_git_head(repo: Path) -> str | None:
    """Resolve HEAD from .git files (the runner's isolated PATH may not contain git)."""
    git = repo / ".git"
    if git.is_file():  # worktree: "gitdir: <path>"
        text = git.read_text().strip()
        if not text.startswith("gitdir:"):
            return None
        git = (repo / text.split(":", 1)[1].strip()).resolve()
    head = (git / "HEAD").read_text().strip()
    if not head.startswith("ref:"):
        return head
    ref = head.split(":", 1)[1].strip()
    common = git
    if (git / "commondir").is_file():
        common = (git / (git / "commondir").read_text().strip()).resolve()
    for base in (git, common):
        if (base / ref).is_file():
            return (base / ref).read_text().strip()
    packed = common / "packed-refs"
    if packed.is_file():
        for line in packed.read_text().splitlines():
            if line.endswith(" " + ref):
                return line.split(" ", 1)[0]
    return None


def _env_argv(token: str) -> list[str]:
    """Non-secret parameters travel inside the admitted argv (aa-task-run's sudo drops
    the caller environment); the test signing secret is generated inside the task."""
    url = f"postgresql+asyncpg://{PG_USER}@{PG_URL_HOST}/{DATABASE}"
    return ["/usr/bin/env", f"AGENT_SERVER_TEST_DB_URL={url}",
            # No AGENT_SERVER_REDIS_URL: these single-process suites reuse one app across event
            # loops and are not Redis-capable (run5); real Redis stays TA-03. Preflight PINGs it.
            "TZ=Asia/Shanghai",
            f"AA_JOINT_RUN_TOKEN={token}",
            # Password auth: only the passfile PATH crosses (never the password itself).
            *([f"PGPASSFILE={PGPASSFILE}"] if PGPASSFILE else [])]


def _governance_check() -> str:
    """Runs on the target before any heavy work; a mismatch exits (97/98/99), never falls back."""
    if ADMISSION == "aa-task-run":
        return ('command -v aa-task-run >/dev/null || { echo "AA_JOINT_GOVERNANCE refused: '
                'aa-task-run unavailable on target" >&2; exit 97; }; ')
    # DIRECT-01: three outcomes only. pgrep exit 0 = guard active (98). Guard confirmed absent
    # requires a full process view, pgrep exit 1 and empty output. Anything else (pgrep or
    # timeout missing, hidden /proc, query timeout, other exit codes, unexpected output) is
    # "state unknown" and refused (99); nothing is inferred from errors or empty defaults.
    # "[a]i-task-guard" matches the daemon but not this script's own command line.
    pattern = "[" + GUARD_PROCESS[0] + "]" + GUARD_PROCESS[1:]
    return ('_aa_refuse() { echo "AA_JOINT_GOVERNANCE refused: $2" >&2; exit "$1"; }; '
            'command -v pgrep >/dev/null 2>&1 || _aa_refuse 99 "guard state unknown: pgrep unavailable"; '
            'command -v timeout >/dev/null 2>&1 || _aa_refuse 99 "guard state unknown: timeout unavailable"; '
            '{ [ -r ' + shlex.quote(GUARD_VISIBILITY_PROBE) + ' ] && [ -n "$(tr -d \'\\000\' < '
            + shlex.quote(GUARD_VISIBILITY_PROBE) + ' 2>/dev/null)" ]; } '
            '|| _aa_refuse 99 "guard state unknown: process table not fully visible"; '
            '_aa_rc=0; _aa_out=$(timeout ' + str(GUARD_QUERY_TIMEOUT) + ' pgrep -f ' + shlex.quote(pattern)
            + ' 2>&1) || _aa_rc=$?; '
            'case "$_aa_rc" in '
            '0) _aa_refuse 98 "direct mode but the OOM guard is active on target";; '
            '1) [ -z "$_aa_out" ] || _aa_refuse 99 "guard state unknown: unexpected pgrep output";; '
            '*) _aa_refuse 99 "guard state unknown: pgrep query failed with exit $_aa_rc";; '
            'esac; echo "AA_JOINT_GOVERNANCE guard=confirmed-absent" >&2; ')


def _governed(command: list[str], limit: int) -> str:
    """Shell text running `command` on the target under the configured admission mode."""
    _safe_modes()
    banner = ('echo "AA_JOINT_GOVERNANCE target=$(hostname) transport=' + TRANSPORT + ' admission='
              + ADMISSION + '" >&2; ')
    prefix = (["timeout", "-k", str(KILL_AFTER), str(limit + ADMISSION_WAIT), "aa-task-run", "--class", "heavy",
               "--"] if ADMISSION == "aa-task-run" else [])
    return _governance_check() + banner + shlex.join(prefix + command)


def execution_record() -> dict:
    """Target, admission state and actual path are recorded separately in every receipt."""
    return {"target": "this machine" if TRANSPORT == "local" else TARGET,
            "targetSource": "local (explicit transport)" if TRANSPORT == "local" else
            "AA_JOINT_ORACLE_TARGET",
            "transport": TRANSPORT,
            "admission": ADMISSION, "path": {"local": "bash on this machine", "ssh": "OpenSSH (explicit config)",
                                             "ai-ssh": "ai-ssh"}[TRANSPORT]}


def _remote(test_argv: list[str], *, admitted: bool, token: str, limit: int = REMOTE_LIMIT) -> str:
    """Strict remote shell: checkout and baseline verified first; any failure aborts.

    Heavy work runs through the existing aa-task-run admission (failing, never
    bypassing, if unavailable) under a hard `timeout -k` deadline.
    """
    if admitted is not True:
        raise ValueError("heavy remote work must go through the configured admission mode")
    inner = _env_argv(token) + ["sh", "-c",
                                ('AGENT_SERVER_SECRET="$(openssl rand -hex 32)"; export AGENT_SERVER_SECRET; '
                                'exec "$@"'), "aa-joint"] + test_argv
    bounded = ["timeout", "-k", str(KILL_AFTER), str(limit)] + inner
    # In aa-task-run mode the outer bound also covers admission queueing: a queued waiter
    # (sudo keeps the caller's real UID, so the caller may signal it) can never start the
    # task after this run has been given up.
    return ("set -eu; cd " + shlex.quote(ROOT + "/server") + "; "
            "test \"$(git rev-parse HEAD)\" = " + shlex.quote(_expected_commit()) + "; "
            + _governed(bounded, limit))


def preflight(evidence: Path) -> int:
    _safe_inputs()
    token = _new_token()
    probe = ("import asyncio,os,asyncpg,pathlib,sys\n"
             "assert 'CURRENT_SCHEMA_REVISION = \"v2_74\"' in pathlib.Path('agent_server/infra/db/migrations.py').read_text()\n"
             "u=os.environ['AGENT_SERVER_TEST_DB_URL'].replace('+asyncpg','')\n"
             "async def main():\n"
             "    c=await asyncpg.connect(u)\n"
             "    await c.execute('SET default_transaction_read_only = on')\n"
             "    await c.close()\n"
             "asyncio.run(main())\n"
             # Redis through the same interpreter: no Redis CLI binary from any other account.
             "import redis\n"
             "assert redis.Redis(host='127.0.0.1', port=" + str(int(REDIS_PORT)) + ", socket_timeout=5).ping()\n")
    remote = _remote([SERVER_PYTHON, "-c", probe], admitted=True, token=token, limit=60)
    record = _ssh(remote, evidence / "oracle-preflight", 120, token=token)
    print(json.dumps({"preflight": record["exitCode"] == 0}))
    return 0 if record["exitCode"] == 0 else 2


def run(receipt: Path) -> int:
    _safe_inputs()
    evidence = receipt.parent
    import time

    token = _new_token()
    remote = _remote([SERVER_PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider", *R1_TESTS],
                     admitted=True, token=token)
    deadline = int(time.monotonic()) + REMOTE_LIMIT + ADMISSION_WAIT + KILL_AFTER
    record = _ssh(remote, evidence / "oracle-r1-suite", REMOTE_LIMIT + ADMISSION_WAIT + 2 * KILL_AFTER + 60, token=token, remote_deadline=deadline)
    ok = record["exitCode"] == 0
    item = {"status": "PASS" if ok else "FAIL", "provenance": "real" if ok else "unproved",
            "evidence": record["logs"], "exitCode": record["exitCode"], "sha256": record["sha256"],
            "remoteCleanup": record["remoteCleanup"], "execution": execution_record(),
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
