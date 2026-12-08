"""Real bounded verification of TA-01 through ai-ssh arm -> aa-task-run (no DB connection)."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from experiments.a8_joint_acceptance import claude_r1_oracle as o

o.TRANSPORT, o.TARGET, o.ROOT = "ai-ssh", "arm", sys.argv[1]
o.DATABASE, o.PG_URL_HOST, o.PG_USER, o.REDIS_PORT = "aa_joint_test_probe", "127.0.0.1:10", "aa_joint_probe", "10"
o._safe_inputs()
out = Path(sys.argv[2]); results = {}
# 1. env visibility inside the admitted task (booleans only; secret never printed)
token = o._new_token()
check = ("import os,json;print(json.dumps({k: bool(os.environ.get(k)) for k in "
         "['AGENT_SERVER_TEST_DB_URL','AGENT_SERVER_REDIS_URL','AGENT_SERVER_SECRET','AA_JOINT_RUN_TOKEN']}|"
         "{'secretLen': len(os.environ.get('AGENT_SERVER_SECRET',''))}))")
r = o._ssh(o._remote(["python3", "-c", check], admitted=True, token=token, limit=30), out / "env", 120, token=token)
results["env"] = {"exitCode": r["exitCode"], "stdoutTail": (out / "env.stdout.log").read_text().strip().splitlines()[-3:]}
# 2. local timeout while the admitted remote task keeps running -> bounded and verified gone
token = o._new_token(); o.KILL_AFTER = 3
start = time.monotonic()
r = o._ssh(o._remote(["sleep", "60"], admitted=True, token=token, limit=8), out / "timeout", 3,
           token=token, remote_deadline=int(start) + 8)
results["timeout"] = {"exitCode": r["exitCode"], "remoteCleanup": r["remoteCleanup"],
                      "elapsed": round(time.monotonic() - start, 1)}
print(json.dumps(results, ensure_ascii=False, indent=2))
# 3. negative control: the detector must see a live task before its deadline, then see it gone
token = o._new_token(); o.KILL_AFTER = 3
start = time.monotonic()
r = o._ssh(o._remote(["sleep", "60"], admitted=True, token=token, limit=25), out / "control", 3)
early = o._confirm_remote_gone(token, None)
late = o._confirm_remote_gone(token, int(start) + 25)
results2 = {"control": {"earlyState": early, "afterDeadlineState": late, "elapsed": round(time.monotonic() - start, 1)}}
print(json.dumps(results2, indent=2))
# 4. queued admission waiter: detected while queued, reclaimed by the outer bound
token = o._new_token(); o.KILL_AFTER = 3; o.ADMISSION_WAIT = 20
start = time.monotonic()
r = o._ssh(o._remote(["sleep", "60"], admitted=True, token=token, limit=8), out / "queued", 3)
early = o._confirm_remote_gone(token, None)
late = o._confirm_remote_gone(token, int(start) + 8 + 20 + 3)
print(json.dumps({"queued": {"earlyState": early, "afterDeadlineState": late,
                             "elapsed": round(time.monotonic() - start, 1)}}, indent=2))
