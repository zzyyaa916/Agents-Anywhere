from pathlib import Path
import datetime,hashlib,json,shlex,subprocess,sys
workspace=Path(__file__).resolve().parents[2];label=sys.argv[1]
cmd=['ai-ssh','arm',shlex.join(['aa-task-run','--class','heavy','--','/usr/bin/python3',str(Path(__file__).with_name('run-check.py')),label])]
log=workspace/'ui-pr1-final-codex/docs/design/ui-2026-12/test-logs'/f'codex-remediation-review-{label}-admission-v1.log'
start=datetime.datetime.now(datetime.UTC).isoformat()
with log.open('xb') as f:r=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=1800)
record={'argv':cmd,'startedUTC':start,'finishedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':r.returncode,'log':log.name,'SHA256':hashlib.sha256(log.read_bytes()).hexdigest()}
log.with_suffix('.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n');print(json.dumps(record,ensure_ascii=False));print('\n'.join(log.read_text().splitlines()[-8:]));sys.exit(r.returncode)
