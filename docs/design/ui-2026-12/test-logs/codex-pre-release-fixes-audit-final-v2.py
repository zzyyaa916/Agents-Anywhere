"""Read-only integrity audit; outputs counts and hashes, never credential contents."""
import hashlib,json,subprocess
from pathlib import Path
BASE='d3a9836b22b6884bc39b4d347aac2a66d7b6cb69'
root=Path.cwd();logs=root/'docs/design/ui-2026-12/test-logs'
for manifest in ['SHA256SUMS','codex-block34-SHA256SUMS','claude-8e614762-SHA256SUMS','claude-cad67768-SHA256SUMS']:
 good=0
 for line in (logs/manifest).read_text().splitlines():
  if not line.strip():continue
  expected,name=line.split(maxsplit=1)
  assert hashlib.sha256((logs/name).read_bytes()).hexdigest()==expected,(manifest,name)
  good+=1
 print(manifest,good,'raw-byte hashes matched')
protected=subprocess.check_output(['git','ls-tree','-r','--name-only',BASE,'--',
 'docs/design/ui-2026-12/test-logs','docs/design/ui-2026-12/evidence','server/migrations',
 'server/agent_server/infra/db','docs/design/ui-2026-12/aa-fork-ui-design.html'],text=True).splitlines()
for name in protected:
 original=subprocess.check_output(['git','show',f'{BASE}:{name}'])
 assert (root/name).read_bytes()==original,name
print('Protected historical files identical:',len(protected))
expected='01670204df1f3f563236097aa7c6f3db0646061f63645fcfaa20a9a380ddefd7'
assert hashlib.sha256((logs.parent/'aa-fork-ui-design.html').read_bytes()).hexdigest()==expected
print('Frozen design SHA-256:',expected)
for area in ['web-next','server/agent_server']:
 differences=subprocess.check_output(['git','diff','32e70409','HEAD','--',area],text=True)
 assert not differences,area
 print(area,'matches accepted Web/browser build product source 32e70409')
print('No v2_73:',not (root/'server/migrations/versions/v2_73.py').exists())
assert not (root/'server/migrations/versions/v2_73.py').exists()
paths=subprocess.check_output(['git','grep','-l','-E','AccountUsagePanel|AccountUsageDetails','f4ef9b67','--','web-next'],text=True).splitlines()
print('Old component references at takeover:',json.dumps(paths,ensure_ascii=False))
assert not subprocess.check_output(['git','diff','HEAD','--','connector','server','web-next/src','web-next/messages','web-next/test'],text=True)
print('Tracked product and tests clean at audit time')
print('Checkout/test harness HEAD:',subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip())

import re
for file in logs.iterdir():
    if not file.is_file() or not file.name.startswith(('codex-pre-release-fixes-', 'codex-d1-d4-')):
        continue
    data = file.read_bytes()
    assert not re.search(rb'eyJ[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}', data), file.name
    if file.suffix == '.py':
        continue  # Regex source is not a credential literal.
    for value in re.findall(rb'setup-token:[ \t]*([^\s\r\n]+)', data):
        assert value == b'[REDACTED_TEMP_SETUP_TOKEN]', file.name
print('New evidence: no JWT or unredacted temporary setup-token patterns')
