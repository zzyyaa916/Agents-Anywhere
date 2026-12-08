from pathlib import Path
import datetime,hashlib,json,subprocess,sys
w=Path(__file__).resolve().parents[2];repo=w/'ui-pr1-claude-final-audit';sys.path.insert(0,str(repo))
from experiments.a8_joint_acceptance import claude_r1_oracle as o
o.ADMISSION,o.TRANSPORT,o.TARGET='direct','ai-ssh','arm'
out=w/'ui-pr1-independent-codex/docs/design/ui-2026-12/test-logs/pr1-last-two-review-20261208';log=out/'guard-on-real-v1.log';command=o._governed(['/usr/bin/true'],2);argv=o._transport(o.STDIN_SHELL)
with log.open('xb') as f:r=subprocess.run(argv,input=command.encode(),stdout=f,stderr=subprocess.STDOUT,timeout=30)
d={'observedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'sourceHEAD':o._expected_commit(),'command':argv,'stdin':command,'exitCode':r.returncode,'expectedRefusal98':r.returncode==98,'log':log.name,'SHA256':hashlib.sha256(log.read_bytes()).hexdigest(),'scope':'read-only actual-Guard-on refusal probe on explicitly stated arm target; dummy true body, no pytest/DB/OOM changes; not an OOM-off positive execution'}
(out/'guard-on-real-v1.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');print(json.dumps(d,ensure_ascii=False));print(log.read_text());sys.exit(0 if d['expectedRefusal98'] else 1)
