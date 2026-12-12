import asyncio,json,datetime,time
from pathlib import Path
import httpx
base=Path(__file__).resolve().parent;dest=Path((base/'latest-takeover-snapshot.path').read_text().strip());url='http://127.0.0.1:56641/api/v2';sid='sess_5O07Lhbvu1lvCA'
async def main():
 async with httpx.AsyncClient(timeout=5) as c:
  acct=json.loads((base/'windows-dsh-handoff/test-server-account.json').read_text())
  login=await c.post(url+'/auth/login',json={k:acct[k] for k in ['email','password']});login.raise_for_status();c.headers['Authorization']='Bearer '+login.json()['accessToken']
  async def request(path):
   start=time.monotonic()
   try:
    q=await c.get(url+path);row={'path':path,'status':q.status_code,'elapsedMs':round((time.monotonic()-start)*1000,1)}
    if q.status_code==200 and path.endswith('/meta'):
     b=q.json().get('session',{});row['state']={k:b.get(k) for k in ['id','status','takeover','externalSessionId','connectorStatus','updatedSeq']}
    return row
   except Exception as e:return {'path':path,'error':type(e).__name__,'elapsedMs':round((time.monotonic()-start)*1000,1)}
  paths=['/sessions/list',f'/sessions/{sid}/meta',f'/sessions/{sid}/timeline?limit=10',f'/sessions/{sid}/runtime/state']
  results=await asyncio.gather(*(request(p) for p in paths));print(json.dumps(results))
  (dest/'http-business-probes.json').write_text(json.dumps({'timeUTC':datetime.datetime.now(datetime.UTC).isoformat(),'results':results,'noTakeoverOrMessageSent':True,'purpose':'Existing incident diagnostics, not rerun of prior acceptance'},indent=2)+'\n')
asyncio.run(main())
