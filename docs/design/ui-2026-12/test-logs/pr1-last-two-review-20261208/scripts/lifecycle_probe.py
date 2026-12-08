"""Independent bounded lifecycle probe; controller is light, children use real heavy admission."""
from pathlib import Path
import datetime,hashlib,json,subprocess,sys,time
w=Path(__file__).resolve().parents[2];repo=w/'ui-pr1-claude-final-audit'
sys.path.insert(0,str(repo))
from experiments.a8_joint_acceptance import claude_r1_oracle as o
out=w/'ui-pr1-independent-codex/docs/design/ui-2026-12/test-logs/pr1-last-two-review-20261208'
o.TRANSPORT,o.TARGET,o.ROOT='ai-ssh','arm',str(repo)
o.KILL_AFTER,o.ADMISSION_WAIT=1,3
results={'sourceHEAD':o._expected_commit(),'startedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'scope':'independent synthetic sleep/marker lifecycle only; all children under real aa-task-run heavy; no database or production operations','cases':{}}
# Running stage: actual limiter reclaims the child despite transport timeout.
mark=out/'running.started';assert not mark.exists()
token=o._new_token();start=time.monotonic()
command=[sys.executable,'-c',f'from pathlib import Path;import time;Path({str(mark)!r}).write_text("started");time.sleep(30)']
r=o._ssh(o._remote(command,admitted=True,token=token,limit=3),out/'running-timeout',2,token=token,remote_deadline=int(start)+3+o.ADMISSION_WAIT+o.KILL_AFTER)
results['cases']['running']={'record':r,'admittedChildStarted':mark.exists(),'postState':o._confirm_remote_gone(token,None)}
# Queue stage: only our own bounded blocker occupies the slot; B must expire without starting.
a_started=out/'blocker.started';b_started=out/'queued.started';assert not a_started.exists() and not b_started.exists()
a=o._new_token();b=o._new_token();so=(out/'blocker.stdout.log').open('xb');se=(out/'blocker.stderr.log').open('xb')
body=[sys.executable,'-c',f'from pathlib import Path;import time;Path({str(a_started)!r}).write_text("started");time.sleep(10)']
p=subprocess.Popen(o._transport(o.STDIN_SHELL),stdin=subprocess.PIPE,stdout=so,stderr=se)
p.stdin.write(o._remote(body,admitted=True,token=a,limit=12).encode());p.stdin.close()
try:
 for _ in range(100):
  if a_started.exists() or p.poll() is not None:break
  time.sleep(.1)
 if not a_started.exists():
  results['cases']['queue']={'inconclusive':'owned blocker never obtained admission'}
 else:
  body=[sys.executable,'-c',f'from pathlib import Path;Path({str(b_started)!r}).write_text("unexpected")']
  start=time.monotonic();r=o._ssh(o._remote(body,admitted=True,token=b,limit=2),out/'queued-timeout',1,token=b)
  early=o._confirm_remote_gone(b,None);late=o._confirm_remote_gone(b,int(start)+2+o.ADMISSION_WAIT+o.KILL_AFTER)
  results['cases']['queue']={'record':r,'earlyState':early,'postDeadlineState':late,'childEverStarted':b_started.exists()}
finally:
 p.wait(timeout=30);so.close();se.close()
results['blockerExitCode']=p.returncode;results['blockerPostState']=o._confirm_remote_gone(a,None)
results['finishedUTC']=datetime.datetime.now(datetime.UTC).isoformat()
results['exitCode']=0 if (results['cases']['running']['record']['exitCode']==124 and results['cases']['running']['admittedChildStarted'] and results['cases']['running']['postState']=='terminated' and results['cases']['queue'].get('earlyState')=='still_running' and results['cases']['queue'].get('postDeadlineState')=='terminated' and not results['cases']['queue'].get('childEverStarted',True) and results['blockerPostState']=='terminated') else 1
results['logSHA256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.glob('*timeout.*.log')}
results['logSHA256'].update({p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.glob('blocker.*.log')})
(out/'lifecycle-probe-v1.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n');print(json.dumps(results,ensure_ascii=False));sys.exit(results['exitCode'])
