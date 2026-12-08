from pathlib import Path
import datetime,hashlib,json,subprocess
w=Path(__file__).resolve().parents[2];b3=w/'ui-pr1-b3-codex-audit';ta=w/'ui-pr1-claude-final-audit';out=w/'ui-pr1-independent-codex/docs/design/ui-2026-12/test-logs/pr1-independent-20261208'
checks=[];bad=[]
for repo,folder in [(b3,'b3-claude-20261208'),(ta,'b3-claude-20261208'),(ta,'claude-final-ta01-real')]:
 root=repo/'docs/design/ui-2026-12/test-logs'/folder
 if not root.exists():continue
 for manifest in root.rglob('SHA256SUMS'):
  for line in manifest.read_text().splitlines():
   if not line.strip():continue
   sha,name=line.split(None,1);f=manifest.parent/name.strip();okay=f.is_file() and hashlib.sha256(f.read_bytes()).hexdigest()==sha
   row={'checkout':repo.name,'manifest':str(manifest.relative_to(repo)),'file':name.strip(),'SHA256':sha,'matches':okay};checks.append(row)
   if not okay:bad.append(row)
receipts={}
for label,folder,receipt,source in [('R1-run6','oracle-run6-20261208','receipt-oracle.json','2bbd1428'),('files-run4','files-run4-20261208','receipt-files.json','0df5eb04')]:
 root=ta/'docs/design/ui-2026-12/test-logs/claude-final-ta01-real'/folder;data=json.loads((root/receipt).read_text())
 for result in data['results'].values():
  for name,sha in result['sha256'].items():assert hashlib.sha256((root/name).read_bytes()).hexdigest()==sha
 path='experiments/a8_joint_acceptance/'+('claude_r1_oracle.py' if label=='R1-run6' else 'claude_a12_files.py')
 committed=subprocess.check_output(['git','show',source+':'+path],cwd=ta);assert committed==(ta/path).read_bytes()
 receipts[label]={'receiptSHA256':hashlib.sha256((root/receipt).read_bytes()).hexdigest(),'results':{k:{field:v.get(field) for field in ['status','exitCode','scope','platform','windowsBoundaryTestsSkipped']} for k,v in data['results'].items()},'sourceBytesUnchangedSinceRun':True,'sourceCommit':subprocess.check_output(['git','rev-parse',source],cwd=ta,text=True).strip(),'interpretation':'author-executed logs independently checked; NOT a new independently executed 112/33 test run'}
unchanged=subprocess.check_output(['git','diff','--name-only','45205570..HEAD','--','server/agent_server','connector/connector','server/migrations','web-next/src'],cwd=ta,text=True).splitlines();assert unchanged==[]
shared=(b3/'experiments/a8_joint_acceptance/ssh_trust.py').read_bytes()==(ta/'experiments/a8_joint_acceptance/ssh_trust.py').read_bytes();assert shared
r={'verifiedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':0 if not bad else 1,'manifestEntries':checks,'mismatches':bad,'receipts':receipts,'inheritedProductFilesChangedSince45205570':unchanged,'B3AndOracleSshTrustByteIdentical':shared,'selfAuthored735a0612':'excluded from independent review; inherited Claude9f14b372 conclusions and B3 reported corrections only','HEADs':{p.name:subprocess.check_output(['git','rev-parse','HEAD'],cwd=p,text=True).strip() for p in (b3,ta)}}
(out/'evidence-verification-v1.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'exitCode':r['exitCode'],'entries':len(checks),'mismatches':bad,'receipts':receipts},ensure_ascii=False));raise SystemExit(r['exitCode'])
