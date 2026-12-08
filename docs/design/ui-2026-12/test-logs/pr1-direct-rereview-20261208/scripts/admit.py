from pathlib import Path
import datetime,hashlib,json,shlex,subprocess,sys
w=Path(__file__).resolve().parents[2]; label=sys.argv[1]
out=w/'ui-pr1-independent-codex/docs/design/ui-2026-12/test-logs/pr1-direct-rereview-20261208';out.mkdir(exist_ok=True)
argv=['ai-ssh','arm',shlex.join(['aa-task-run','--class','heavy','--','/usr/bin/python3',str(Path(__file__).with_name('run.py')),label])]
log=out/(label+'-admission.log'); start=datetime.datetime.now(datetime.UTC).isoformat()
with log.open('xb') as f:r=subprocess.run(argv,stdout=f,stderr=subprocess.STDOUT,timeout=1800)
d={'command':argv,'startUTC':start,'endUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':r.returncode,'log':log.name,'SHA256':hashlib.sha256(log.read_bytes()).hexdigest()}
log.with_suffix('.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');print(json.dumps(d,ensure_ascii=False)); print('\n'.join(log.read_text().splitlines()[-8:]));sys.exit(r.returncode)
