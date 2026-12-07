from pathlib import Path
import datetime,hashlib,json,os,psutil,socket,subprocess
import redis
workspace=Path(__file__).resolve().parents[2];repo=workspace/'ui-pr1-claude-final-audit';out=workspace/'ui-pr1-final-codex/docs/design/ui-2026-12/test-logs/codex-remediation-review-prerequisites-v1.json'
r={'observedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'scope':'read-only source, process existence, environment classification and Redis access-control metadata; no secret/token/config values printed, no authentication attempts, no writes or restarts'}
# Production backend is not inferred from a running Connector or test process.
candidates=[]
for p in psutil.process_iter(['pid','name','cmdline','username']):
 try:
  args=p.info.get('cmdline') or []
  if not any('agent_server.app' in a or a=='agent_server' for a in args):continue
  d={'pid':p.pid,'username':p.info['username'],'productionStatus':'unverified'}
  try:
   env=p.environ(); value=env.get('AGENT_SERVER_SECRET')
   d.update(secretPresent=bool(value),matchesPublicDevelopmentDefault=value=='agent-server-dev-secret',minimum32Characters=bool(value and len(value)>=32))
  except (psutil.AccessDenied,PermissionError):d['secretClassification']='permission-denied; no bypass'
  candidates.append(d)
 except psutil.Error:pass
r['backendCandidates']=candidates
r['productionSecretConclusion']='no verified production backend/secret attestation available in current authorized process view; cannot prove deployed independent key'
r['sourceStartupFacts']={'authFallbackExists':'server/agent_server/core/auth.py::_secret uses public dev default when env absent','forkComposeRequiresSeparateSecret':'docker/docker-compose.fork.yml uses required FORK_AUTH_SECRET','localLaunchersRejectDefault':'local-up.sh and desktop-local-up.sh generate or reject unsafe secrets','globalAuthStartupGuard':'SecretBox protects stored-key operations, not a universal startup guard for auth; bare app startup may use fallback','futureTestKeys':'own admitted runner generates random key inside scope; Claude declares runner random but local scripts not readable; server tests/conftest.py still has public optional server_secret fixture, no universal random fixture'}
c=redis.Redis(host='127.0.0.1',port=56502,socket_timeout=3,decode_responses=True)
try:
 acl=c.acl_getuser('default')
 r['testRedis']={'running':c.ping(),'port':56502,'bind':c.config_get('bind').get('bind'),'protectedMode':c.config_get('protected-mode').get('protected-mode'),'passwordConfigured':bool(c.config_get('requirepass').get('requirepass')),'defaultUserFlags':acl.get('flags'),'allowedCategories':acl.get('categories'),'allKeysAllowed':'~*' in acl.get('keys',[]),'externalConnectionTest':'not performed; protected-mode and firewall not bypassed; listening on all interfaces is not proof of public authenticated access','changeRequiredForJoint':'resource owner approval to restrict existing instance to loopback or provide verified dedicated test instance; not done'}
except Exception as e:r['testRedis']={'errorType':type(e).__name__}
r['parameters']={
 'AA_JOINT_ORACLE_TARGET':{'candidate':'arm','basis':'existing UID-bound SSH alias, heavy admission verified from current Linux session; Windows alias/auth not established'},
 'AA_JOINT_ORACLE_ROOT':{'candidate':str(workspace/'ui-pr1-final-codex'),'basis':'current checkout; no final integrated HEAD or server/.venv, so not ready'},
 'AA_JOINT_TEST_DATABASE':{'value':None,'basis':'no verified exclusively available aa_joint_test_* DB; do not guess or truncate other test workloads'},
 'AA_JOINT_PG_HOSTPORT':{'candidate':'127.0.0.1:56501','basis':'existing Claude PG18.6 listener; role/database availability not established'},
 'AA_JOINT_PG_USER':{'value':None,'basis':'owner scripts under /tmp/aa-claude-final/bin inaccessible to current UID; no bypass'},
 'AA_JOINT_REDIS_PORT':{'candidate':56502,'basis':'existing test instance responds; all-interface binding and isolation approval unresolved'}}
r['exitCode']=0
out.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'exitCode':0,'backendCandidateCount':len(candidates),'productionSecretProvenIndependent':False,'testRedis':r['testRedis']},ensure_ascii=False))
