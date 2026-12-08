from pathlib import Path
import datetime,hashlib,json,os,secrets,subprocess,sys
w=Path(__file__).resolve().parents[2];label=sys.argv[1];repo=w/('ui-pr1-b3-codex-audit' if label=='b3' else 'ui-pr1-claude-final-audit')
out=w/'ui-pr1-independent-codex/docs/design/ui-2026-12/test-logs/pr1-last-two-review-20261208';out.mkdir(exist_ok=True)
args={
'b3':['experiments/a8_joint_acceptance/test_ssh_trust.py','experiments/a8_joint_acceptance/test_runner.py::test_owned_env_passes_only_the_joint_service_settings','experiments/a8_joint_acceptance/test_runner.py::test_oracle_preflight_states_target_and_admission_explicitly','experiments/a8_joint_acceptance/test_runner.py::test_oracle_preflight_unknown_admission_mode_refused_before_connecting'],
 'ta01':['experiments/a8_joint_acceptance/test_claude_executors.py'],
 'residual':[str(out/'residual_checks.py')],
 'original-ta01':[str(w/'ui-pr1-independent-codex/docs/design/ui-2026-12/test-logs/pr1-independent-20261208/audit_regressions.py'),'-k','ta01_linux'],
}
cmd=[str(w/'.ui-pr0-tools/venv/bin/python'),'-m','pytest','-q','-ra',*args[label]];log=out/(label+'-v1.log');start=datetime.datetime.now(datetime.UTC).isoformat()
env={'PATH':'/opt/node24/bin:/usr/bin:/bin','HOME':str(w/'.ui-final-codex-tools/home'),'TZ':'Asia/Shanghai','LANG':'C.UTF-8','PYTHONPATH':str(repo)+':'+str(repo/'connector')+':'+str(repo/'server'),'AGENT_SERVER_SECRET':secrets.token_hex(32)}
with log.open('xb') as f:r=subprocess.run(cmd,cwd=repo,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=600)
d={'command':cmd,'HEAD':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'sourceClean':subprocess.check_output(['git','status','--porcelain'],cwd=repo,text=True)=='','startedUTC':start,'finishedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':r.returncode,'Node':subprocess.check_output(['/opt/node24/bin/node','--version'],text=True).strip(),'Python':sys.version.split()[0],'testPython':subprocess.check_output([cmd[0],'--version'],text=True).strip(),'TZ':env['TZ'],'log':log.name,'SHA256':hashlib.sha256(log.read_bytes()).hexdigest(),'admission':'existing ai-ssh arm -> aa-task-run heavy','scope':'independent source/fixture regression on Linux; real Windows and actual OOM-off target NOT executed; fake guard tests do not disable actual guard'}
log.with_suffix('.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');print(json.dumps(d,ensure_ascii=False));print('\n'.join(log.read_text().splitlines()[-10:]));sys.exit(r.returncode)
