"""A-12 write alias: same missing boundary on fs/write (isolated outside dir only; file created then verified)."""
import json,httpx,os,sys
a=json.load(open('/var/tmp/s1-live-cred.json')); R=a['root']; tgt='/var/tmp/s1-live-outside/written-by-fs-write.txt'
c=httpx.Client(base_url='http://127.0.0.1:18797/api/v2',headers={'Authorization':'Bearer '+a['accessToken']},timeout=40)
r=c.post(f"/connectors/{a['connectorId']}/fs/write",params={'root':R},json={'path':'../s1-live-outside/written-by-fs-write.txt','content':'written-outside-root\n'})
print(json.dumps({'case':'fs/write parent-relative outside root','expected':'deny','http':r.status_code,'fileCreated':os.path.exists(tgt),
  'content':open(tgt).read() if os.path.exists(tgt) else None}))
sys.exit(1 if os.path.exists(tgt) else 0)
