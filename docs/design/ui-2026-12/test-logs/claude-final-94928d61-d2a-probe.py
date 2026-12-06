"""Claude 独立探针：D2-A 阈值判断（auto_reset_due）与字段校验（AiPreferencesPatch）。不连账号、不消费。"""
import json, math
from pydantic import ValidationError
from agent_server.core.ui_settings import auto_reset_due, AiPreferencesPatch
now=1_800_000_000.0; H=3600_000
fresh={"receivedAt":now,"sampleAgeSeconds":0.0}
def rd(rem, reset_ms, source="provider", kind="weekly", extra=()):
    w={"kind":kind,"remainingPercent":rem,"resetsAt":reset_ms,"resetTimeSource":source}
    return {"freshness":fresh,"windows":[w,*extra]}
out=[]
def chk(name, got, exp): out.append({"case":name,"expected":exp,"got":got,"ok":got==exp})
for th in (0,1,8,10):
    chk(f"weekly={th} at threshold", auto_reset_due(rd(th, now*1000+49*H), now, th, 48), True)
    if th>0: chk(f"weekly={th} below", auto_reset_due(rd(th-0.5, now*1000+49*H), now, th, 48), True)
    chk(f"weekly={th} above (+0.01)", auto_reset_due(rd(th+0.01, now*1000+49*H), now, th, 48), False)
for hrs in (0,48,120):
    chk(f"hours={hrs} exact ms", auto_reset_due(rd(0, now*1000+hrs*H if hrs else now*1000+1), now, 1, hrs), True)
    if hrs: chk(f"hours={hrs} minus 1ms", auto_reset_due(rd(0, now*1000+hrs*H-1), now, 1, hrs), False)
    chk(f"hours={hrs} plus 1h", auto_reset_due(rd(0, now*1000+(hrs+1)*H), now, 1, hrs), True)
chk("hours=0 but reset already passed", auto_reset_due(rd(0, now*1000-1), now, 1, 0), False)
chk("hours=0 reset exactly now", auto_reset_due(rd(0, now*1000), now, 1, 0), False)
chk("reset missing", auto_reset_due(rd(0, None), now, 1, 0), False)
chk("reset NaN", auto_reset_due(rd(0, math.nan), now, 1, 0), False)
chk("no provider source (legacy connector)", auto_reset_due(rd(0, now*1000+49*H, source=None), now, 1, 48), False)
chk("only 5h exhausted, weekly 50%", auto_reset_due(rd(50, now*1000+49*H, extra=[{"kind":"five_hour","remainingPercent":0,"resetsAt":now*1000+49*H,"resetTimeSource":"provider"}]), now, 10, 48), False)
chk("five_hour kind alone at 0%", auto_reset_due(rd(0, now*1000+49*H, kind="five_hour"), now, 10, 0), False)
chk("weekly missing (no windows)", auto_reset_due({"freshness":fresh,"windows":[]}, now, 10, 0), False)
chk("quota ok, time short", auto_reset_due(rd(0, now*1000+47*H), now, 1, 48), False)
chk("time ok, quota high", auto_reset_due(rd(5, now*1000+100*H), now, 1, 48), False)
chk("both fail", auto_reset_due(rd(50, now*1000+1*H), now, 1, 48), False)
chk("stale freshness 121s", auto_reset_due({**rd(0, now*1000+49*H),"freshness":{"receivedAt":now-121,"sampleAgeSeconds":0}}, now, 1, 48), False)
chk("bad threshold types (bool/float/None)", [auto_reset_due(rd(0, now*1000+49*H), now, a, b) for a,b in ((True,48),(1.0,48),(None,48),(1,48.0),(1,None),(11,48),(1,121),(-1,48))], [False]*8)
for body,exp in [({"autoResetWeeklyRemainingPercent":0},True),({"autoResetWeeklyRemainingPercent":10},True),({"autoResetMinHoursUntilWeeklyReset":0},True),({"autoResetMinHoursUntilWeeklyReset":120},True),
                 ({"autoResetWeeklyRemainingPercent":-1},False),({"autoResetWeeklyRemainingPercent":11},False),({"autoResetWeeklyRemainingPercent":1.5},False),({"autoResetWeeklyRemainingPercent":1.0},False),
                 ({"autoResetWeeklyRemainingPercent":"8"},False),({"autoResetWeeklyRemainingPercent":True},False),({"autoResetWeeklyRemainingPercent":None},False),
                 ({"autoResetMinHoursUntilWeeklyReset":-1},False),({"autoResetMinHoursUntilWeeklyReset":121},False),({"autoResetMinHoursUntilWeeklyReset":48.5},False),({"autoResetMinHoursUntilWeeklyReset":"48"},False),({"autoResetMinHoursUntilWeeklyReset":False},False),
                 ({"autoConsumeResetCredit":1},False),({"autoConsumeResetCredit":"true"},False),({"autoConsumeResetCredit":None},False),({"autoResetWeekly":1},False)]:
    try: AiPreferencesPatch.model_validate(body); got=True
    except ValidationError: got=False
    chk("patch "+json.dumps(body), got, exp)
for raw in ('{"autoResetWeeklyRemainingPercent": NaN}','{"autoResetMinHoursUntilWeeklyReset": Infinity}'):
    try: AiPreferencesPatch.model_validate_json(raw); got=True
    except ValidationError: got=False
    chk("patch json "+raw, got, False)
print(json.dumps(out,ensure_ascii=False)); bad=[o for o in out if not o["ok"]]; print("ALL_OK" if not bad else f"MISMATCH {len(bad)}")
