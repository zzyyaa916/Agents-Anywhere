"""Hash historical evidence using original bytes; never normalizes protected logs."""
import hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
DIR=Path(__file__).resolve().parent
results=[]
for manifest in sorted(DIR.glob('*SHA256SUMS*')):
 if manifest.name.startswith('codex-pre-release-final-'): continue
 checked=0
 for line in manifest.read_text().splitlines():
  if not line.strip(): continue
  expected,name=line.split(None,1); target=DIR/name.lstrip('*')
  assert hashlib.sha256(target.read_bytes()).hexdigest()==expected,(manifest.name,name)
  checked+=1
 results.append({'manifest':manifest.name,'verifiedOriginalByteEntries':checked})
frozen=ROOT/'docs/design/ui-2026-12/aa-fork-ui-design.html'
sha=hashlib.sha256(frozen.read_bytes()).hexdigest()
assert sha=='01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7'
old_names=subprocess.check_output(['git','ls-tree','-rz','--name-only','75daca22','docs/design/ui-2026-12'],cwd=ROOT,text=True).rstrip('\0').split('\0')
for name in old_names:
 old=subprocess.check_output(['git','show','75daca22:'+name],cwd=ROOT)
 assert (ROOT/name).read_bytes()==old,name
print(json.dumps({'frozenSHA256':sha,'unchangedBaselineDesignAndEvidenceFiles':len(old_names),
                  'historicalManifests':results,'historicalRegisteredEntries':sum(x['verifiedOriginalByteEntries'] for x in results)},indent=2))
