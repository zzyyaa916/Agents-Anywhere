"""A-12 baseline negative: authenticated owner, real online Connector, isolated dirs only. Expected secure behaviour = deny.
Exit 1 if any out-of-scope read succeeds (that is the defect, not a harness failure)."""
import json,httpx,sys
a=json.load(open('/var/tmp/s1-live-cred.json')); R=a['root']
c=httpx.Client(base_url='http://127.0.0.1:18797/api/v2',headers={'Authorization':'Bearer '+a['accessToken']},timeout=40)
def rt(path,root=R,ep='readText'):
  r=c.post(f"/connectors/{a['connectorId']}/fs/{ep}",params={'root':root},json={'path':path}); return r.status_code,(r.json() if 'json' in r.headers.get('content-type','') else {})
cases=[('in-root control','example.ts',R,'allow'),('sibling absolute','/var/tmp/s1-live-outside/secret.txt',R,'deny'),
 ('parent relative','../s1-live-outside/secret.txt',R,'deny'),('symlink escaping root','link-out.txt',R,'deny'),
 ('prefix-similar sibling','/var/tmp/s1-live-project-evil/x.txt',R,'deny'),('client-chosen root','secret.txt','/var/tmp/s1-live-outside','deny')]
viol=0
for name,path,root,exp in cases:
  st,b=rt(path,root); got='allow' if st==200 else 'deny'; ok=got==exp; viol+=(exp=='deny' and got=='allow')
  print(json.dumps({'case':name,'expected':exp,'http':st,'got':got,'ok':ok,'contentHead':(b.get('content') or '')[:24]},ensure_ascii=False))
st,b=c.post(f"/connectors/{a['connectorId']}/fs/list",params={'root':'/var/tmp/s1-live-outside'},json={'path':'/var/tmp/s1-live-outside'}).status_code,None
print(json.dumps({'case':'list outside dir','expected':'deny','http':st}));viol+=st==200
print('OUT_OF_SCOPE_READS',viol); sys.exit(1 if viol else 0)
