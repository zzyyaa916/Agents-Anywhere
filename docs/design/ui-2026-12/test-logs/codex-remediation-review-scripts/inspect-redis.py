from pathlib import Path
import datetime,hashlib,json,subprocess
import redis
root=Path(__file__).resolve().parents[2];out=root/'ui-pr1-final-codex/docs/design/ui-2026-12/test-logs/codex-remediation-review-redis-readonly-v1.json'
r={'observedUTC':datetime.datetime.now(datetime.UTC).isoformat(),'operation':'read-only PING CONFIG GET bind/protected-mode/requirepass and ACL GETUSER default; values of secrets and password hashes never output','port':56502}
try:
 c=redis.Redis(host='127.0.0.1',port=56502,socket_timeout=3,decode_responses=True)
 r['ping']=c.ping()
 for key in ['bind','protected-mode']:
  r[key]=c.config_get(key).get(key)
 r['requirepassConfigured']=bool(c.config_get('requirepass').get('requirepass'))
 acl=c.acl_getuser('default');r['defaultACL']={'enabled':acl.get('enabled'),'nopass':'nopass' in acl.get('flags',[]),'passwordConfigured':bool(acl.get('passwords')),'allowedCommands':acl.get('commands'), 'allKeysAllowed':'~*' in acl.get('keys',[]) or acl.get('keys')=='~*'}
 r['exitCode']=0
except Exception as e:r.update(exitCode=1,errorType=type(e).__name__)
r['listenerEvidence']=subprocess.check_output(['ss','-ltn'],text=True).splitlines();r['externalConnectivity']='not tested; no firewall/root changes and no public probes'
out.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:v for k,v in r.items() if k!='listenerEvidence'},ensure_ascii=False))
