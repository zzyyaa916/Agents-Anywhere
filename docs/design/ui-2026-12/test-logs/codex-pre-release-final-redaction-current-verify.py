"""Independent reviewer can rerun this read-only; no credentials printed."""
import hashlib,json,re,datetime
from pathlib import Path
OUT=Path(__file__).parent;ROOT=Path('/var/tmp/aa-pre-release-final-log-audit')
rows=json.loads((OUT/'codex-pre-release-final-redactions.json').read_text())
for name,row in rows.items():
 raw=(ROOT/(name+'.raw')).read_bytes()
 assert hashlib.sha256(raw).hexdigest()==row['originalSHA256']
 red,n=re.subn(rb'(setup-token:[ \t]*)([^\s\r\n]+)',rb'\1[REDACTED_TEMP_SETUP_TOKEN]',raw,flags=re.I)
 red,a=re.subn(rb'''(["']Authorization["']\s*:\s*["']Bearer\s+)([^"']+)(["'])''',rb'\1[REDACTED_TEST_AUTHORIZATION]\3',red,flags=re.I)
 assert n==row['counts'].get('setup-token',0) and a==row['counts'].get('Authorization',0)
 assert red==(OUT/name).read_bytes()
 assert hashlib.sha256(red).hexdigest()==row['committedSHA256']
 for expiry in row['setupExpiryUTC']:
  assert datetime.datetime.fromisoformat(expiry.replace('Z','+00:00'))<datetime.datetime.now(datetime.UTC)
 print(name,'exact declared redactions only; hashes verified')
print('CURRENT PROCESS verification; not a claim that independent reviewer already ran it')
