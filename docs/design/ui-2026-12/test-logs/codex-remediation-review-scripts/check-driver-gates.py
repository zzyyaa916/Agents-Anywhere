from pathlib import Path
import datetime,hashlib,json,runpy,subprocess
workspace=Path(__file__).resolve().parents[2];repo=workspace/'ui-pr1-claude-final-audit';out=workspace/'ui-pr1-final-codex/docs/design/ui-2026-12/test-logs'
mod=runpy.run_path(str(repo/'experiments/a8_joint_acceptance/claude_r1_oracle.py'));g=mod['_remote'].__globals__;rows=[]
for label in ['wrong-head','missing-root','failed-step']:
 g['ROOT']=str(repo) if label!='missing-root' else '/nonexistent-aa-joint-readonly-probe'
 g['_expected_commit']=(lambda:'0'*40) if label=='wrong-head' else mod['_expected_commit']
 cmd=mod['_remote']("false; printf 'UNEXPECTED_BODY_EXECUTED'" if label=='failed-step' else "printf 'UNEXPECTED_BODY_EXECUTED'",admitted=False)
 argv=['ai-ssh','arm',cmd];log=out/f'codex-remediation-review-{label}-v1.log'
 with log.open('xb') as f:r=subprocess.run(argv,stdout=f,stderr=subprocess.STDOUT,timeout=30)
 okay=r.returncode!=0 and b'UNEXPECTED_BODY_EXECUTED' not in log.read_bytes()
 rows.append({'label':label,'argv':argv,'exitCode':r.returncode,'correctlyAborted':okay,'log':log.name,'SHA256':hashlib.sha256(log.read_bytes()).hexdigest()})
assert all(r['correctlyAborted'] for r in rows)
(out/'codex-remediation-review-driver-gates-v1.json').write_text(json.dumps({'sourceCommit':'45205570523dc6c045e9d0a651eff0980b6ec575','verifiedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'scope':'readonly intentional gate faults; no services, DB connections, writes or tests started','exitCode':0,'cases':rows},ensure_ascii=False,indent=2)+'\n');print(json.dumps(rows,ensure_ascii=False))
