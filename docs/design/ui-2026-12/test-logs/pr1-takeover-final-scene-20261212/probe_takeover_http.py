import asyncio,json,datetime,time
from pathlib import Path
import httpx
base=Path(__file__).resolve().parent;dest=Path((base/'latest-takeover-snapshot.path').read_text().strip());url='http://127.0.0.1:56641/api/v2';sid='sess_5O07Lhbvu1lvCA'
async def main():
 async with httpx.AsyncClient(timeout=4) as c:
  async def request(path,method='GET',**kwargs):
   t=time.monotonic()
   try:
    r=await c.request(method,url+path,**kwargs)
    return {'path':path,'status':r.status_code,'elapsedMs':round((time.monotonic()-t)*1000,1)}
   except Exception as e:return {'path':path,'error':type(e).__name__,'detail':str(e),'elapsedMs':round((time.monotonic()-t)*1000,1)}
  acct=json.loads((base/'windows-dsh-handoff/test-server-account.json').read_text())
  results=await asyncio.gather(request('/health'),request('/auth/config'),request('/auth/login','POST',json={k:acct[k] for k in ['email','password']}))
  # Login body/tokens are never written or printed.
  print(json.dumps(results));(dest/'http-local-probes.json').write_text(json.dumps({'timeUTC':datetime.datetime.now(datetime.UTC).isoformat(),'results':results,'notRegressionTests':True,'noTakeoverOrMessageSent':True},indent=2)+'\n')
asyncio.run(main())
