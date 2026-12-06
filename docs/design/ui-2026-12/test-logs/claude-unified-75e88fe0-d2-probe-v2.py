"""v2 (24b1458e): fixtures add resetTimeSource=provider (PR-4) and use D2-A default 48h boundary. Claude 独立探针：auto_reset_due 新鲜度边界 + CodexCreditsService 对远端伪造字段的处理（不连真实账号，不消费）。"""
import asyncio, json, math, time
from agent_server.core.ui_settings import auto_reset_due
from agent_server.services.codex_credits import CodexCreditsService
now=1_800_000_000.0
win=[{"kind":"weekly","remainingPercent":0,"resetsAt":(now+4*86400)*1000,"resetTimeSource":"provider"}]
def r(fr): return {"windows":win, **({"freshness":fr} if fr is not ...  else {})}
cases=[("age 0 just received",{"receivedAt":now,"sampleAgeSeconds":0.0},True),
 ("age 120 exact",{"receivedAt":now,"sampleAgeSeconds":120.0},True),
 ("age 120+1e-9",{"receivedAt":now,"sampleAgeSeconds":120.000000001},False),
 ("age 60 + 60 since receipt",{"receivedAt":now-60,"sampleAgeSeconds":60.0},True),
 ("age 60 + 61 since receipt",{"receivedAt":now-61,"sampleAgeSeconds":60.0},False),
 ("receivedAt in future",{"receivedAt":now+5,"sampleAgeSeconds":0.0},False),
 ("negative age",{"receivedAt":now,"sampleAgeSeconds":-1e-7},False),
 ("NaN age",{"receivedAt":now,"sampleAgeSeconds":math.nan},False),
 ("inf age",{"receivedAt":now,"sampleAgeSeconds":math.inf},False),
 ("bool age",{"receivedAt":now,"sampleAgeSeconds":True},False),
 ("None age (invalid upstream)",{"receivedAt":now,"sampleAgeSeconds":None},False),
 ("legacy: no freshness",...,False)]
out=[]
for name,fr,exp in cases:
    got=auto_reset_due(r(fr),now); out.append({"case":name,"expected":exp,"got":got,"ok":got==exp})
# 周额度未耗尽 / 不足 3 天 仍按原规则拒绝
out.append({"case":"weekly 2% (> default 1%)","expected":False,"got":auto_reset_due({"windows":[{"kind":"weekly","remainingPercent":2,"resetsAt":(now+4*86400)*1000,"resetTimeSource":"provider"}],"freshness":{"receivedAt":now,"sampleAgeSeconds":0}},now)})
out.append({"case":"resets in 1.99d (<48h default)","expected":False,"got":auto_reset_due({"windows":[{"kind":"weekly","remainingPercent":0,"resetsAt":(now+1.99*86400)*1000,"resetTimeSource":"provider"}],"freshness":{"receivedAt":now,"sampleAgeSeconds":0}},now)})
# 远端伪造：reading 自带 freshness / resetCredits 里夹带 freshness
class Store:
    async def account_usage_sources(self,u): return [{"connector_id":"c","runtime_id":"codex","account_key":"a"*64,"user_id":u}]
class Rpc:
    def __init__(self,reading): self.reading=reading
    async def request(self,*a,**k): return self.reading
async def forged(reading):
    s=CodexCreditsService(Store(),Rpc(reading),clock=lambda: now)
    s.sources=lambda u: asyncio.sleep(0,{"a"*64:{"connector_id":"c","runtime_id":"codex"}})
    rows=await s.readings("u"); return rows[0]
base={"status":"available","windows":win,"resetCredits":{"available":1,"credits":[{"id":"x"}],"freshness":{"receivedAt":now,"sampleAgeSeconds":0}}}
row=asyncio.run(forged({**base,"freshness":{"receivedAt":now,"sampleAgeSeconds":0}}))
out.append({"case":"forged freshness, no ageSeconds","freshnessKept":"freshness" in row,"due":auto_reset_due(row,now),"expected":False})
row=asyncio.run(forged({**base,"ageSeconds":5.0}))
out.append({"case":"valid ageSeconds 5","freshness":row.get("freshness"),"due":auto_reset_due(row,now),"expected":True})
row=asyncio.run(forged({**base,"ageSeconds":-3}))
out.append({"case":"negative ageSeconds from device","freshness":row.get("freshness"),"due":auto_reset_due(row,now),"expected":False})
for o in out:
    if "ok" not in o: o["ok"]=(o.get("due",o.get("got"))==o["expected"])
print(json.dumps(out,ensure_ascii=False,indent=0)); print("ALL_OK" if all(o["ok"] for o in out) else "MISMATCH")
