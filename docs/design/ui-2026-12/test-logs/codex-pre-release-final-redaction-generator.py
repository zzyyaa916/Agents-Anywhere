import datetime,hashlib,json,pathlib,re
base=pathlib.Path(__file__).resolve().parent
out=base.parent/'ui-pr1-release-defects/docs/design/ui-2026-12/test-logs'
rules=[('setup-token',rb'(setup-token:[ \t]*)([^\s\r\n]+)',rb'\1[REDACTED_TEMP_SETUP_TOKEN]'),
       ('Authorization',rb'''(["']Authorization["']\s*:\s*["']Bearer\s+)([^"']+)(["'])''',rb'\1[REDACTED_TEST_AUTHORIZATION]\3')]
rows={}
for p in out.glob('codex-pre-release-final-*.log'):
 raw_path=base/(p.name+'.raw')
 original=raw_path.read_bytes() if raw_path.exists() else p.read_bytes()
 red=original;counts={}
 for label,pattern,replacement in rules:
  red,n=re.subn(pattern,replacement,red,flags=re.I)
  if n:counts[label]=n
 if not counts:continue
 if not raw_path.exists():raw_path.write_bytes(original);raw_path.chmod(0o600)
 expiries=[v.decode() for v in re.findall(rb'Expires at:\s*(\S+)',original)]
 assert all(datetime.datetime.fromisoformat(v.replace('Z','+00:00'))<datetime.datetime.now(datetime.UTC) for v in expiries)
 auth=re.findall(rules[1][1],original,re.I)
 assert all(b'...' in match[1] for match in auth),'Do not disclose a complete unexpired access credential'
 p.write_bytes(red)
 mpath=base/(p.name.removeprefix('codex-pre-release-final-').removesuffix('.log')+'.json')
 if mpath.exists():
  m=json.loads(mpath.read_text());m['sha256']=hashlib.sha256(red).hexdigest();m['redaction']={'originalSHA256':hashlib.sha256(original).hexdigest(),'counts':counts,'privateRawPath':str(raw_path),'scope':'expired setup tokens and truncated Authorization representations only'};mpath.write_text(json.dumps(m,indent=2)+'\n')
 rows[p.name]={'originalSHA256':hashlib.sha256(original).hexdigest(),'committedSHA256':hashlib.sha256(red).hexdigest(),'counts':counts,'privateRawPath':str(raw_path),'setupExpiryUTC':expiries,'authorizationWasTruncated':bool(auth),'resultBytesOtherwiseUnchanged':True}
(out/'codex-pre-release-final-redactions.json').write_text(json.dumps(rows,indent=2)+'\n')
print('Verified/redacted',len(rows),'raw captures; test output otherwise unchanged')
