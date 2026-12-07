from pathlib import Path
import datetime,hashlib,json,runpy,shlex,subprocess
workspace=Path(__file__).resolve().parents[2];repo=workspace/'ui-pr1-claude-final-audit';out=workspace/'ui-pr1-final-codex/docs/design/ui-2026-12/test-logs'
module=runpy.run_path(str(repo/'experiments/a8_joint_acceptance/claude_r1_oracle.py'))
module['_remote'].__globals__['ROOT']=str(repo)
# No database is opened. We test only whether the actual driver exports survive the existing admission.
code="import os,json; d={'dbURLPresent':bool(os.getenv('AGENT_SERVER_TEST_DB_URL')),'redisURLPresent':bool(os.getenv('AGENT_SERVER_REDIS_URL')),'TZ':os.getenv('TZ')}; print(json.dumps(d)); raise SystemExit(0 if d['dbURLPresent'] and d['redisURLPresent'] else 3)"
body=shlex.join(['/usr/bin/python3','-c',code]);remote=module['_remote'](body,admitted=True)
argv=['ai-ssh','arm',remote];log=out/'codex-remediation-review-driver-env-v1.log';start=datetime.datetime.now(datetime.UTC).isoformat()
with log.open('xb') as f:r=subprocess.run(argv,stdout=f,stderr=subprocess.STDOUT,timeout=1800)
d={'command':argv,'startedUTC':start,'finishedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':r.returncode,'log':log.name,'SHA256':hashlib.sha256(log.read_bytes()).hexdigest(),'sourceCommit':'45205570523dc6c045e9d0a651eff0980b6ec575','scope':'actual Claude _remote builder + lawful existing admission; presence-only synthetic transport probe; no PG/Redis connection, writes, secrets or service operations'}
log.with_suffix('.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');print(json.dumps(d,ensure_ascii=False));print(log.read_text());raise SystemExit(r.returncode)
