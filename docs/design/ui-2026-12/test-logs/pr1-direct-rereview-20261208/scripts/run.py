from pathlib import Path
import datetime, hashlib, json, os, secrets, subprocess, sys
w=Path(__file__).resolve().parents[2]
out=w/'ui-pr1-independent-codex/docs/design/ui-2026-12/test-logs/pr1-direct-rereview-20261208'
out.mkdir(exist_ok=True)
label=sys.argv[1]
repo=w/('ui-pr1-b3-codex-audit' if label=='runner' else 'ui-pr1-claude-final-audit')
args={
 'oracle':['experiments/a8_joint_acceptance/test_claude_executors.py'],
 'runner':['experiments/a8_joint_acceptance/test_runner.py','-k','direct_preflight or admission_mode_preflight or oracle_preflight_states_target or oracle_preflight_unknown'],
 'original':[str(w/'ui-pr1-independent-codex/docs/design/ui-2026-12/test-logs/pr1-last-two-review-20261208/residual_checks.py')],
}
cmd=[str(w/'.ui-pr0-tools/venv/bin/python'),'-m','pytest','-q','-ra','-p','no:cacheprovider',*args[label]]
env={'PATH':'/opt/node24/bin:/usr/bin:/bin','HOME':str(w/'.ui-final-codex-tools/home'),'TZ':'Asia/Shanghai','LANG':'C.UTF-8','PYTHONPATH':str(repo)+':'+str(repo/'connector')+':'+str(repo/'server'),'AGENT_SERVER_SECRET':secrets.token_hex(32)}
start=datetime.datetime.now(datetime.UTC).isoformat(); log=out/(label+'.log')
with log.open('xb') as f:
 r=subprocess.run(cmd,cwd=repo,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=600)
d={'command':cmd,'sourceHEAD':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'sourceClean':not subprocess.check_output(['git','status','--porcelain'],cwd=repo,text=True),'startUTC':start,'endUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':r.returncode,'Node':subprocess.check_output(['/opt/node24/bin/node','--version'],text=True).strip(),'Python':subprocess.check_output([cmd[0],'--version'],text=True).strip(),'TZ':env['TZ'],'admission':'ai-ssh arm -> aa-task-run --class heavy','log':log.name,'SHA256':hashlib.sha256(log.read_bytes()).hexdigest(),'realOomOffExecuted':False,'realWindowsExecuted':False}
log.with_suffix('.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(d,ensure_ascii=False)); print(log.read_text());sys.exit(r.returncode)
