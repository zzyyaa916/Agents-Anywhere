from pathlib import Path
import subprocess,hashlib,json,datetime
w=Path(__file__).resolve().parents[2];b3=w/'ui-pr1-b3-codex-audit';ta=w/'ui-pr1-claude-final-audit';out=w/'ui-pr1-independent-codex/docs/design/ui-2026-12/test-logs/pr1-last-two-review-20261208'
root=ta/'docs/design/ui-2026-12/test-logs/claude-d646-fix-20261208';checks=[]
for line in (root/'SHA256SUMS').read_text().splitlines():
 if not line.strip():continue
 sha,name=line.split(None,1);p=root/name.strip();okay=p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==sha;assert okay,name;checks.append({'file':name.strip(),'SHA256':sha,'matches':okay})
trust='experiments/a8_joint_acceptance/ssh_trust.py';assert (ta/trust).read_bytes()==(b3/trust).read_bytes()
paths=['server/','connector/','web-next/','desktop-workbench/','server/migrations/'];diff=subprocess.check_output(['git','diff','--name-only','e2903ac3..HEAD','--',*paths],cwd=ta,text=True).splitlines();assert not diff
new_after_fix=subprocess.check_output(['git','diff','--name-only','a80c0703..HEAD'],cwd=ta,text=True).splitlines();assert all(p.startswith('docs/') for p in new_after_fix)
receipts=[]
for p in root.rglob('*.json'):
 try:d=json.loads(p.read_text())
 except (ValueError,UnicodeDecodeError):continue
 if not isinstance(d,dict) or 'results' not in d:continue
 for result in d['results'].values():
  if not isinstance(result,dict):continue
  for name,sha in result.get('sha256',{}).items():assert hashlib.sha256((p.parent/name).read_bytes()).hexdigest()==sha
 receipts.append({'file':str(p.relative_to(root)),'SHA256':hashlib.sha256(p.read_bytes()).hexdigest(),'results':{k:{key:v.get(key) for key in ['status','exitCode','execution','windowsBoundaryTestsSkipped','platform']} for k,v in d['results'].items()},'status':'author-executed receipt independently checked, NOT an independent rerun'})
r={'verifiedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':0,'authorSHAEntries':checks,'authorReceipts':receipts,'sshTrustByteIdentical':True,'sshTrustSHA256':hashlib.sha256((ta/trust).read_bytes()).hexdigest(),'productChangesSinceLastAudit':diff,'postA80ChangesDocsOnly':new_after_fix,'HEADs':{p.name:subprocess.check_output(['git','rev-parse','HEAD'],cwd=p,text=True).strip() for p in [ta,b3]},'NODE':'author22.22.1; independent24.21.0; Python executors and fixtures only; no JavaScript/product changes, no need to re-run unrelated Web suite in this narrow audit','WindowsRealRun':'BLOCKED/not executed','OomOffRealRun':'BLOCKED/not executed; actual Guard must remain enabled'}
(out/'evidence-verification-v1.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'exitCode':0,'authorSHAEntries':len(checks),'receipts':len(receipts),'sshTrustSHA256':r['sshTrustSHA256'],'productChanges':diff}))
