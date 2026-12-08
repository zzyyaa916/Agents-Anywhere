from pathlib import Path
import datetime,hashlib,json,os,shutil,subprocess
w=Path(__file__).resolve().parents[2]; ta=w/'ui-pr1-claude-final-audit'; b3=w/'ui-pr1-b3-codex-audit'; review=w/'ui-pr1-independent-codex'
out=review/'docs/design/ui-2026-12/test-logs/pr1-direct-rereview-20261208'; out.mkdir(exist_ok=True)
root=ta/'docs/design/ui-2026-12/test-logs/claude-64ad-fix-20261208'
checks=[]
for line in (root/'SHA256SUMS').read_text().splitlines():
 sha,name=line.split(None,1); p=root/name.strip(); assert p.resolve().is_relative_to(root.resolve())
 actual=hashlib.sha256(p.read_bytes()).hexdigest();assert actual==sha,name
 checks.append({'file':name.strip(),'SHA256':sha,'matches':True})
assert len(checks)==70
receipts=[]
for p in root.rglob('receipt-*.json'):
 d=json.loads(p.read_text());results={}
 for key,v in d['results'].items():
  for name,sha in v.get('sha256',{}).items():assert hashlib.sha256((p.parent/name).read_bytes()).hexdigest()==sha
  results[key]={k:v.get(k) for k in ['status','exitCode','execution','remoteCleanup','windowsBoundaryTestsSkipped']}
 receipts.append({'file':str(p.relative_to(root)),'SHA256':hashlib.sha256(p.read_bytes()).hexdigest(),'results':results,'evidenceType':'author executed; independently inspected, not independently rerun'})
metas=[]
for p in root.rglob('run.meta'):
 lines=p.read_text().splitlines()
 metas.append({'file':str(p.relative_to(root)),'exit':next((l for l in lines if l.startswith('exit:')),None),'Node':next((l for l in lines if l.startswith('node:')),None),'SHA256':hashlib.sha256(p.read_bytes()).hexdigest()})
old=review/'docs/design/ui-2026-12/test-logs/pr1-last-two-review-20261208/residual_checks.py'
assert old.read_bytes()==(root/'scripts/codex-64ad6903-residual_checks.py').read_bytes()
changed={};heads={};product={}
for repo,base in [(ta,'35e8e8e'),(b3,'3a9a9f65')]:
 heads[repo.name]=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()
 changed[repo.name]=subprocess.check_output(['git','diff','--name-only',base+'..HEAD'],cwd=repo,text=True).splitlines()
 product[repo.name]=[p for p in changed[repo.name] if not p.startswith(('experiments/a8_joint_acceptance/','docs/'))];assert not product[repo.name]
 assert not subprocess.check_output(['git','status','--porcelain'],cwd=repo,text=True)
trust='experiments/a8_joint_acceptance/ssh_trust.py';assert (ta/trust).read_bytes()==(b3/trust).read_bytes()
result={'verifiedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':0,'authorFiles':checks,'authorReceipts':receipts,'authorMeta':metas,'HEADs':heads,'changedFiles':changed,'unexpectedProductChanges':product,'sshTrustByteIdentical':True,'sshTrustSHA256':hashlib.sha256((ta/trust).read_bytes()).hexdigest(),'originalResidualUnchanged':True,'realOomOffExecuted':False,'realWindowsExecuted':False}
(out/'evidence-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
shutil.copytree(root,out/'author-originals',dirs_exist_ok=False)
shutil.copyfile(ta/'docs/design/ui-2026-12/pr1-64ad6903-claude-fix-report.md',out/'author-fix-report.md')
print(json.dumps({'exitCode':0,'filesVerified':len(checks),'receipts':len(receipts),'unexpectedProductChanges':product}))
