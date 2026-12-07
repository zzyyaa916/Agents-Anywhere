from pathlib import Path
import datetime,hashlib,json,runpy,shlex,time,subprocess
import psutil
workspace=Path(__file__).resolve().parents[2];repo=workspace/'ui-pr1-claude-final-audit';out=workspace/'ui-pr1-final-codex/docs/design/ui-2026-12/test-logs'
identity=Path(__file__).with_name('timeout-target.json');finished=Path(__file__).with_name('timeout-target.finished')
assert not identity.exists() and not finished.exists()
mod=runpy.run_path(str(repo/'experiments/a8_joint_acceptance/claude_r1_oracle.py'));g=mod['_remote'].__globals__;g['ROOT']=str(repo);mod['_ssh'].__globals__['TARGET']='arm'
code="import json,pathlib,psutil,time; p=psutil.Process(); pathlib.Path("+repr(str(identity))+").write_text(json.dumps({'pid':p.pid,'created':p.create_time(),'exe':p.exe()})); time.sleep(5); pathlib.Path("+repr(str(finished))+").write_text('natural completion')"
remote=mod['_remote'](shlex.join([str(workspace/'.ui-pr0-tools/venv/bin/python'),'-c',code]),admitted=True)
actual_transports=[]
original_run=subprocess.run
def fixed_identity(argv, *args, **kwargs):
 if argv[0]=='ssh':
  argv=['ai-ssh','arm',argv[-1]];actual_transports.append(argv)
 return original_run(argv,*args,**kwargs)
mod['subprocess'].run=fixed_identity
record=mod['_ssh'](remote,out/'codex-remediation-review-remote-timeout-v2',2)
result={'observedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'sourceCommit':'45205570523dc6c045e9d0a651eff0980b6ec575','record':record,'actualTransports':actual_transports,'transportNote':'source _ssh timeout logic exercised using the existing UID-bound ai-ssh transport; no host-key policy changes (initial ordinary ssh probe failed strict host-key verification)' ,'scope':'owned synthetic 5-second sleeper in existing admitted test scope; no PG/Redis/model request or production operation; child exits naturally, no PID-based killing','inconclusive':not identity.exists()}
if identity.exists():
 d=json.loads(identity.read_text());result['registeredIdentity']=d
 try:
  p=psutil.Process(d['pid']);result['sameRemoteProcessStillAliveAfterSSHTimeout']=p.create_time()==d['created'] and p.exe()==d['exe'] and p.status()!=psutil.STATUS_ZOMBIE
 except psutil.Error:result['sameRemoteProcessStillAliveAfterSSHTimeout']=False
 time.sleep(6)
 result['naturalCompletionRecorded']=finished.read_text()=='natural completion' if finished.exists() else False
 try:
  p=psutil.Process(d['pid']);result['sameRemoteProcessRemaining']=p.create_time()==d['created'] and p.status()!=psutil.STATUS_ZOMBIE
 except psutil.NoSuchProcess:result['sameRemoteProcessRemaining']=False
 result['exitCode']=0 if not result['sameRemoteProcessRemaining'] else 1
else:result['exitCode']=2
(out/'codex-remediation-review-remote-timeout-v2.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False))
