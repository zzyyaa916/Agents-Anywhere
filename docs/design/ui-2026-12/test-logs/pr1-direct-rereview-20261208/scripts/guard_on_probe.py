from pathlib import Path
import datetime,hashlib,json,os,subprocess,sys
w=Path(__file__).resolve().parents[2];repo=w/'ui-pr1-claude-final-audit';sys.path.insert(0,str(repo))
os.environ.update(AA_JOINT_ADMISSION='direct',AA_JOINT_TRANSPORT='ai-ssh',AA_JOINT_ORACLE_TARGET='arm',AA_JOINT_ORACLE_ROOT=str(repo))
from experiments.a8_joint_acceptance import claude_r1_oracle as o
o._safe_inputs()
out=w/'ui-pr1-independent-codex/docs/design/ui-2026-12/test-logs/pr1-direct-rereview-20261208';log=out/'guard-on-real.log';command=o._governed(['/usr/bin/true'],2);argv=o._transport(o.STDIN_SHELL)
with log.open('xb') as f:r=subprocess.run(argv,input=command.encode(),stdout=f,stderr=subprocess.STDOUT,timeout=30)
d={'UTC':datetime.datetime.now(datetime.UTC).isoformat(),'sourceHEAD':o._expected_commit(),'command':argv,'stdin':command,'execution':o.execution_record(),'exitCode':r.returncode,'expectedRefusal98':r.returncode==98,'log':log.name,'SHA256':hashlib.sha256(log.read_bytes()).hexdigest(),'scope':'actual Guard-on refusal on explicitly named arm; dummy true body; no heavy task, no DB access or protection change; not an OOM-off positive execution'}
(out/'guard-on-real.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');print(json.dumps(d,ensure_ascii=False));sys.exit(0 if d['expectedRefusal98'] else 1)
