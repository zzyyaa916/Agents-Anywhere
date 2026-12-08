from pathlib import Path
import datetime,hashlib,json,re,shutil,subprocess
w=Path(__file__).resolve().parents[2];repo=w/'ui-pr1-independent-codex';out=repo/'docs/design/ui-2026-12/test-logs/pr1-direct-rereview-20261208'
remote=subprocess.check_output(['git','ls-remote','origin','refs/heads/feat/pr1-final-claude','refs/heads/fix/pr1-b3-claude'],cwd=repo,text=True)
assert '963daec8ebfe0f75e7748bf8e04802061057919e' in remote and 'ec0a410dd4a3df4600e47d35816672e3c31ab768' in remote
heads={}
for name in ['ui-pr1-claude-final-audit','ui-pr1-b3-codex-audit']:
 r=w/name;assert not subprocess.check_output(['git','status','--porcelain'],cwd=r,text=True)
 heads[name]=subprocess.check_output(['git','rev-parse','HEAD'],cwd=r,text=True).strip()
results={}
for label in ['oracle','runner','original']:
 d=json.loads((out/(label+'.json')).read_text());assert d['exitCode']==0 and d['Node']=='v24.21.0' and d['TZ']=='Asia/Shanghai'
 assert hashlib.sha256((out/d['log']).read_bytes()).hexdigest()==d['SHA256']
 a=json.loads((out/(label+'-admission.json')).read_text());assert a['exitCode']==0
 assert hashlib.sha256((out/a['log']).read_bytes()).hexdigest()==a['SHA256']
 results[label]={'exitCode':d['exitCode'],'logSHA256':d['SHA256'],'admissionLogSHA256':a['SHA256']}
gd=json.loads((out/'guard-on-real.json').read_text());assert gd['exitCode']==98 and gd['expectedRefusal98']
assert hashlib.sha256((out/gd['log']).read_bytes()).hexdigest()==gd['SHA256']
shutil.copytree(Path(__file__).parent,out/'scripts',dirs_exist_ok=False)
jwt=re.compile(rb'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+')
for p in out.rglob('*'):
 if p.is_file():assert not jwt.search(p.read_bytes()),'possible complete JWT found; do not publish'
d={'UTC':datetime.datetime.now(datetime.UTC).isoformat(),'exitCode':0,'remoteHEADs':remote,'sourceHEADs':heads,'sourceWorktreesClean':True,'independentResults':results,'guardOnRefused98':True,'authorFileChecks':70,'tokenScan':'no complete JWT matches','scope':'report/evidence only; no product, Guard, cgroup, resource, production, deployment or history changes','realOomOffExecuted':False,'realWindowsExecuted':False,'GitIdentity':'per-command Codex identity already established in repository history; no shared config mutation'}
(out/'final-verification.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
report=repo/'docs/design/ui-2026-12/pr1-direct-targeted-rereview-20261208.md'
files=sorted([report]+[p for p in out.rglob('*') if p.is_file() and p.name!='SHA256SUMS'])
# Preserve the nested author's manifest itself in the outer integrity list.
files+=sorted(p for p in out.rglob('SHA256SUMS') if p.parent!=out)
manifest=out/'SHA256SUMS';manifest.write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+str(p.relative_to(repo))+'\n' for p in files))
print(json.dumps({'exitCode':0,'files':len(files),'manifestSHA256':hashlib.sha256(manifest.read_bytes()).hexdigest()}))
