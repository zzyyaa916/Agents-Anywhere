"""Genuine admission queue: blocker A holds the heavy slot; B must be detected while queued and never start."""
import json, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from experiments.a8_joint_acceptance import claude_r1_oracle as o
o.TRANSPORT, o.TARGET, o.ROOT = "ai-ssh", "arm", sys.argv[1]
o.DATABASE, o.PG_URL_HOST, o.PG_USER, o.REDIS_PORT = "aa_joint_test_probe", "127.0.0.1:10", "aa_joint_probe", "10"
o.KILL_AFTER, o.ADMISSION_WAIT = 3, 20
out = Path(sys.argv[2]); marker = out / "B-started.marker"
marker.unlink(missing_ok=True)
a = o._new_token()
blocker = subprocess.Popen(o._transport(o._remote(["sleep", "45"], admitted=True, token=a, limit=60)),
                           stdout=open(out / "A.stdout.log", "wb"), stderr=open(out / "A.stderr.log", "wb"))
time.sleep(6)  # let A take the heavy slot
b = o._new_token(); start = time.monotonic()
r = o._ssh(o._remote(["sh", "-c", f"touch {marker}; sleep 60"], admitted=True, token=b, limit=8), out / "B", 3)
early = o._confirm_remote_gone(b, None)
late = o._confirm_remote_gone(b, int(start) + 8 + 20 + 3)
blocker.wait(timeout=120)
print(json.dumps({"A_exit": blocker.returncode, "B_localExit": r["exitCode"], "B_earlyState": early,
                  "B_afterDeadlineState": late, "B_everStarted": marker.exists(),
                  "elapsed": round(time.monotonic() - start, 1)}, indent=2))
