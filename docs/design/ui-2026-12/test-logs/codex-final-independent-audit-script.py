from pathlib import Path
import base64,datetime,hashlib,hmac,json,re,socket,subprocess
root=Path(__file__).resolve().parents[2]
audit=root/'ui-pr1-claude-final-audit'; dest=root/'ui-pr1-final-codex/docs/design/ui-2026-12/test-logs';prefix=dest/'codex-final-independent-audit'
records=[]; tokens=set();locations=[];setup_files=[];timing=[]
for folder in ['claude-final-r1-stage1','claude-final-r1-stage2-a9']:
 for f in (audit/'docs/design/ui-2026-12/test-logs'/folder).rglob('*'):
  if not f.is_file() or f.suffix not in {'.log','.json'}:continue
  text=f.read_text(errors='replace'); found=set(re.findall(r'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+',text))
  if found: locations.append({'file':str(f.relative_to(audit)),'jwtCount':len(found),'fileSHA256':hashlib.sha256(f.read_bytes()).hexdigest()});tokens.update(found)
  if 'setupToken' in text:setup_files.append(str(f.relative_to(audit)))
for tok in sorted(tokens):
 parts=tok.split('.')
 try:
  payload=json.loads(base64.urlsafe_b64decode(parts[1]+'='*(-len(parts[1])%4)))
  signature=base64.urlsafe_b64decode(parts[2]+'='*(-len(parts[2])%4))
  matches=[]
  for label,key in [('public-dev-default','agent-server-dev-secret'),('public-test-fixture','test-server-secret-0123456789abcdef')]:
   if hmac.compare_digest(signature,hmac.new(key.encode(),'.'.join(parts[:2]).encode(),hashlib.sha256).digest()):matches.append(label)
  records.append({'tokenSHA256':hashlib.sha256(tok.encode()).hexdigest(),'expiredAtAudit':payload.get('exp',0)<datetime.datetime.now(datetime.UTC).timestamp(),'expiresUTC':datetime.datetime.fromtimestamp(payload.get('exp',0),datetime.UTC).isoformat(),'publicKnownSigningKeyMatches':matches,'subjectPresent':bool(payload.get('sub'))})
 except (ValueError,TypeError):records.append({'tokenSHA256':hashlib.sha256(tok.encode()).hexdigest(),'decodeFailed':True})
for f in (audit/'docs/design/ui-2026-12/test-logs').rglob('*.log'):
 text=f.read_text(errors='replace')
 if 'test_session_metadata_update_does_not_clear_unread_turn_end' in text:
  timing.append({'file':str(f.relative_to(audit)),'fileSHA256':hashlib.sha256(f.read_bytes()).hexdigest(),'matchingLineNumbers':[i for i,line in enumerate(text.splitlines(),1) if 'test_session_metadata_update_does_not_clear_unread_turn_end' in line]})
checks=[]
for argv in [['aa-task-run','--class','light','--','/bin/true'],['ss','-ltn'],['/opt/node24/bin/node','--version'],['git','ls-remote','origin','refs/heads/feat/pr1-final-codex','refs/heads/feat/pr1-final-claude','refs/heads/review/pr1-final-codex-claude-b','refs/heads/review/auto-reset-third-party-closeout']]:
 p=subprocess.run(argv,cwd=root/'ui-pr1-final-codex',text=True,capture_output=True,timeout=30);checks.append({'argv':argv,'exitCode':p.returncode,'stdout':p.stdout,'stderr':p.stderr})
redis={}
try:
 with socket.create_connection(('127.0.0.1',56502),timeout=2) as s:
  s.sendall(b'*1\r\n$4\r\nPING\r\n');redis['ping']=s.recv(128).decode().strip()
except OSError as e:redis['errorType']=type(e).__name__
payload={'auditedCommit':'086b89a159d61a584d6c4e1183613e070eb0dfc7','auditedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'operation':'read-only artifact, signature and readiness inspection; no credentials submitted to any service; no production settings read','historicalJWTs':records,'JWTLocations':locations,'setupTokenMentionFiles':setup_files,'TA07HistoricalMatches':timing,'readinessCommands':checks,'existingRedis56502':redis,'oracleParameters':{'AA_JOINT_ORACLE_TARGET':{'candidate':'ubuntu@161.33.165.197','basis':'existing entry and Claude driver default; Windows SSH access unverified'},'AA_JOINT_ORACLE_ROOT':{'candidate':str(root/'ui-pr1-final-codex'),'basis':'existing entry; not final integrated source and no server/.venv'},'AA_JOINT_TEST_DATABASE':{'value':None,'basis':'no verified aa_joint_test_* DB; prior Codex aa_final_a8a_test is a different name and cluster is stopped'},'AA_JOINT_PG_HOSTPORT':{'candidate':'127.0.0.1:56501','basis':'existing Claude PostgreSQL listener, no authorization inferred to truncate current DBs'},'AA_JOINT_PG_USER':{'value':None,'basis':'not supplied in stable materials; no credential/config read or guessed login'},'AA_JOINT_REDIS_PORT':{'candidate':'56502','basis':'existing Redis PING; listens on 0.0.0.0 and ::, dedicated-instance suitability not proved'}},'exitCode':0,'limitations':['Does not verify actual deployment signing secret','Does not prove historical JWT can authenticate against any live deployment','No true root cause proved for TA07 by timing speculation','Admission unavailable, no heavy regression or service writes performed']}
prefix.with_suffix('.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'exitCode':0,'uniqueJWTs':len(records),'unexpired':sum(not r.get('expiredAtAudit',True) for r in records),'matchesPublicKeys':sum(bool(r.get('publicKnownSigningKeyMatches')) for r in records),'TA07logs':len(timing),'redisPing':redis,'admissionExitCode':checks[0]['exitCode']}))
