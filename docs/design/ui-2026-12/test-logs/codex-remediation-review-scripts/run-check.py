from pathlib import Path
import datetime,hashlib,json,os,secrets,subprocess,sys
workspace=Path(__file__).resolve().parents[2]
label=sys.argv[1]; repo=workspace/('ui-pr1-final-codex' if label.startswith('own-preparation') else 'ui-pr1-claude-final-audit')
commands={
 'own-preparation-v2':('.',['-m','pytest','-q','experiments/a8_joint_acceptance/test_runner.py']),
 'own-preparation':('.',['-m','pytest','-q','experiments/a8_joint_acceptance/test_runner.py']),
 'unit':('server',['-m','pytest','-q','unit_tests/test_execution_lifecycle.py','unit_tests/test_codex_independent_r1_review.py']),
 'reporter':('connector',['-m','pytest','-q','tests/test_execution_lifecycle_reporter.py']),
 'drivers':('.',['-m','pytest','-q','experiments/a8_joint_acceptance/test_claude_executors.py']),
}
cwd,args=commands[label]; out=workspace/'ui-pr1-final-codex/docs/design/ui-2026-12/test-logs'; log=out/f'codex-remediation-review-{label}-v1.log'
env={'PATH':'/opt/node24/bin:/usr/local/bin:/usr/bin:/bin','HOME':str(workspace/'.ui-final-codex-tools/home'),'TZ':'Asia/Shanghai','LANG':'C.UTF-8','PYTHONPATH':str(repo/'server')+':'+str(repo/'connector')+':'+str(repo),'AGENT_SERVER_SECRET':secrets.token_hex(32),'NO_COLOR':'1'}
cmd=[str(workspace/'.ui-pr0-tools/venv/bin/python'),*args];start=datetime.datetime.now(datetime.UTC).isoformat()
with log.open('xb') as f:r=subprocess.run(cmd,cwd=repo/cwd,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=600)
d={'command':cmd,'cwd':str(repo/cwd),'sourceHead':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'diffSHA256':hashlib.sha256(subprocess.check_output(['git','diff','HEAD'],cwd=repo)).hexdigest(),'startedUTC':start,'finishedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':r.returncode,'log':log.name,'SHA256':hashlib.sha256(log.read_bytes()).hexdigest(),'TZ':env['TZ'],'randomTestSigningKey':True,'admission':'ai-ssh arm -> aa-task-run --class heavy; this script runs inside the admitted scope','limits':'unit/fixture checks only; not PG, real Redis, Windows or native Goal/IPC'}
(log.with_suffix('.json')).write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');print(json.dumps(d,ensure_ascii=False));print('\n'.join(log.read_text().splitlines()[-5:]));sys.exit(r.returncode)
