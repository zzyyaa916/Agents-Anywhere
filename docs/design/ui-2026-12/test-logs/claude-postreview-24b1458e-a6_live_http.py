"""A-6 Web-equivalent HTTP → Server → real Connector fs.readText. Paths are those produced by current vs old (448fde9e) decoding."""
import json,os,sys,httpx
a=json.load(open(os.environ['R1_LIVE_CRED'])); R=a['root']
c=httpx.Client(base_url='http://127.0.0.1:18795/api/v2',headers={'Authorization':'Bearer '+a['accessToken']},timeout=40)
cases=[('current:chinese-decoded',R+'/中文目录/设计 说明.md','live-chinese-preview-ok'),
 ('old:chinese-undecoded',R+'/%E4%B8%AD%E6%96%87%E7%9B%AE%E5%BD%95/%E8%AE%BE%E8%AE%A1%20%E8%AF%B4%E6%98%8E.md',None),
 ('current:literal-%20-name',R+'/a%20b.md','literal-percent20-ok'),('old:literal-%20-name(undecoded %2520)',R+'/a%2520b.md',None),
 ('inline-code-chinese',R+'/中文目录/说明.md','inline-chinese-ok'),('relative-chinese','中文目录/说明.md','inline-chinese-ok'),
 ('query-kept',R+'/example.ts?raw=1',None),('fragment-kept',R+'/example.ts#L1',None),
 ('null-byte',R+'/a\x00.md',None),('traversal-outside-root',R+'/../../../etc/hostname','OUTSIDE')]
fails=0
for name,path,expect in cases:
  r=c.post(f"/connectors/{a['connectorId']}/fs/readText",params={'root':R},json={'path':path})
  body=r.json() if r.headers.get('content-type','').startswith('application/json') else {'raw':r.text[:200]}
  ok200=r.status_code==200; content=body.get('content','') if ok200 else ''
  if expect=='OUTSIDE': verdict='readable-outside-root' if ok200 else 'rejected'
  elif expect is None: verdict='rejected-as-expected' if not ok200 else 'UNEXPECTED-200'
  else: verdict='ok' if ok200 and expect in content else 'FAIL'
  if verdict in ('FAIL','UNEXPECTED-200'): fails+=1
  print(json.dumps({'case':name,'path':path.replace(R,'<root>'),'http':r.status_code,'resolved':(body.get('path') or '').replace(R,'<root>'),'detail':None if ok200 else str(body.get('detail'))[:160],'verdict':verdict},ensure_ascii=False))
print('FAILS',fails); sys.exit(1 if fails else 0)
