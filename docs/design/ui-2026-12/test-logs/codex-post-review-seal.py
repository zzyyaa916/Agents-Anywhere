"""Read-only final evidence checks. Run from any cwd; never edits protected files."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[4]
FOLDER=Path(__file__).resolve().parent
protected=json.loads((FOLDER/'codex-post-review-protected-baseline.json').read_text())
changed=[name for name,sha in protected.items()if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=sha]
assert not changed,changed
paths=set(subprocess.check_output(['git','diff','--name-only','448fde9e','HEAD'],cwd=ROOT,text=True).splitlines())
paths.update(subprocess.check_output(['git','diff','--name-only'],cwd=ROOT,text=True).splitlines())
paths.update(str(p.relative_to(ROOT))for p in FOLDER.glob('codex-post-review-*'))
paths.update(['docs/design/ui-2026-12/pr1-post-review-remediation-report.md','docs/design/ui-2026-12/pr1-post-review-frontend-independent-audit.md'])
patterns=[rb'eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}',rb'setup-token:[ \t]+(?!\[)[A-Za-z0-9_-]{16,}',rb'"(?:accessToken|connectorToken)"\s*:\s*"(?!\[)[A-Za-z0-9_.-]{20,}"',rb'\?token=(?!\[)[A-Za-z0-9_-]{24,}']
findings=[];cr=[]
for name in sorted(paths):
    p=ROOT/name
    if not p.is_file()or p.suffix in {'.png','.bin'}:continue
    data=p.read_bytes()
    if b'\r'in data:cr.append(name)
    for index,pattern in enumerate(patterns):
        if re.search(pattern,data):findings.append({'file':name,'pattern':index})
assert not findings,findings
assert not cr,cr
assert subprocess.run(['git','diff','--exit-code','9685076b','--','server','connector','web-next/src','web-next/test','docs/api'],cwd=ROOT,stdout=subprocess.PIPE).returncode==0
migrations=subprocess.check_output(['git','diff','--name-only','448fde9e','--','server/migrations','server/agent_server/infra/db'],cwd=ROOT,text=True).strip()
assert not migrations,migrations
entries=0
for manifest in sorted(FOLDER.glob('*SHA256SUMS')):
    if manifest.name.startswith('codex-post-review-'):continue
    for line in manifest.read_text().splitlines():
        if not line.strip() or line.startswith('#'):continue
        expected,name=line.split(None,1)
        rel=(FOLDER/name.lstrip('*')).resolve().relative_to(ROOT)
        raw=subprocess.check_output(['git','show','448fde9e:'+str(rel)],cwd=ROOT)
        assert hashlib.sha256(raw).hexdigest()==expected,(manifest.name,name)
        entries+=1
assert entries==json.loads((FOLDER/'codex-post-review-history-baseline.json').read_text())['entries']
print(json.dumps({'protectedBaseline':'448fde9eb0b0ee8518d94ec7761af63390a955c1','unchangedProtectedFiles':len(protected),'changedProtectedFiles':changed,'historicalRegisteredEntriesVerified':entries,'frozenSHA256':hashlib.sha256((FOLDER.parent/'aa-fork-ui-design.html').read_bytes()).hexdigest(),'credentialPatternFindings':findings,'textFilesContainingCR':cr,'productSourceCommit':'9685076b580f00564ba6a1d2ebed90281a7b9769','productDirectoriesUnchangedSinceFinalTests':True,'noNewMigrations':True},indent=2))
