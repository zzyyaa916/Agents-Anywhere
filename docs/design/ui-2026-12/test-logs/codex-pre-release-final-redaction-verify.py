"""Read only three expired logs from a specifically ACL-granted audit directory; never prints tokens."""
import datetime
import hashlib
import json
import re
from pathlib import Path

ROOT = Path('/var/tmp/aa-pre-release-final-log-audit')
OUT = Path(__file__).resolve().parent
rows = json.loads((OUT/'codex-pre-release-fixes-redactions.json').read_text())
results = []
for name, row in rows.items():
    raw = (ROOT/(name+'.raw')).read_bytes()
    redacted = (OUT/name).read_bytes()
    actual, count = re.subn(rb'(setup-token:[ \t]*)([^\s\r\n]+)',
                            rb'\1[REDACTED_TEMP_SETUP_TOKEN]', raw)
    expiry = re.search(rb'Expires at:\s*(\S+)', raw).group(1).decode()
    assert datetime.datetime.fromisoformat(expiry.replace('Z','+00:00')) < datetime.datetime.now(datetime.UTC)
    assert hashlib.sha256(raw).hexdigest() == row['originalSHA256']
    assert hashlib.sha256(redacted).hexdigest() == row['committedSHA256']
    assert count == row['count'] == 1 and actual == redacted
    results.append({'file':name,'originalSHA256':row['originalSHA256'],
        'redactedSHA256':row['committedSHA256'],'exactOnlyTokenReplacement':True,
        'replacements':count,'expiredAtUTC':expiry,
        'testResultBytesPreserved':True})
print(json.dumps({'verifiedBy':'current process user; not a claim of independent review',
                  'logs':results},ensure_ascii=False,indent=2))
