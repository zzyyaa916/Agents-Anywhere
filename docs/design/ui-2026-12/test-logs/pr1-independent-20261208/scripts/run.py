from pathlib import Path
import datetime,hashlib,json,os,secrets,subprocess,sys
w=Path(__file__).resolve().parents[2]; label=sys.argv[1]
repo=w/('ui-pr1-b3-codex-audit' if label in {'b3','b3-compat','b3-negative'} else 'ui-pr1-claude-final-audit')
cmd=[str(w/'.ui-pr0-tools/venv/bin/python'),'-m','pytest','-q','-ra']
cmd+=['experiments/a8_joint_acceptance/test_b3_review_identity.py','experiments/a8_joint_acceptance/test_ssh_trust.py'] if label in {'b3','b3-compat','b3-negative'} else ['experiments/a8_joint_acceptance/test_claude_executors.py']
if label=='b3-compat': cmd=[str(w/'.ui-pr0-tools/venv/bin/python'),'-m','pytest','-q','experiments/a8_joint_acceptance/test_runner.py','-k','owned_env_passes_only_the_joint_service_settings']
if label in {'b3-negative','ta01-negative'}:
 cmd=[str(w/'.ui-pr0-tools/venv/bin/python'),'-m','pytest','-q',str(w/'ui-pr1-independent-codex/docs/design/ui-2026-12/test-logs/pr1-independent-20261208/audit_regressions.py'),'-k','b3_explicit' if label=='b3-negative' else 'ta01_linux']
out=w/'ui-pr1-independent-codex/docs/design/ui-2026-12/test-logs/pr1-independent-20261208';out.mkdir(exist_ok=True)
log=out/(label+'-v1.log');env={'PATH':'/usr/bin:/bin','HOME':str(w/'.ui-final-codex-tools/home'),'LANG':'C.UTF-8','TZ':'Asia/Shanghai','PYTHONPATH':str(repo)+':'+str(repo/'connector')+':'+str(repo/'server'),'AGENT_SERVER_SECRET':secrets.token_hex(32)}
start=datetime.datetime.now(datetime.UTC).isoformat()
with log.open('xb') as f:r=subprocess.run(cmd,cwd=repo,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=600)
d={'command':cmd,'sourceHEAD':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'sourceClean':subprocess.check_output(['git','status','--porcelain'],cwd=repo,text=True)=='','startedUTC':start,'finishedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':r.returncode,'TZ':env['TZ'],'admission':'ai-ssh arm -> aa-task-run heavy','randomSigningKeyGeneratedInsideScope':True,'log':log.name,'SHA256':hashlib.sha256(log.read_bytes()).hexdigest(),'scope':'independent targeted tests, no production settings or reset card use; Linux SSH fixture is not actual Windows'}
log.with_suffix('.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');print(json.dumps(d,ensure_ascii=False));print('\n'.join(log.read_text().splitlines()[-10:]));sys.exit(r.returncode)
