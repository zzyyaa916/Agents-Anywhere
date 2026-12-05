"""在一次性库里经真实写入函数 _merge_claude_windows 写入 Claude 两个窗口（event + probe），打印北京时间期望值。"""
import asyncio, json, time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from agent_server.infra.repositories.facade import Store
from agent_server.core.account_usage import UsageWindow
CRED=json.loads(Path('/var/tmp/m1-browser-credentials.json').read_text()); SH=timezone(timedelta(hours=8))
async def main():
    s=Store(); now=time.time(); key='b'*64
    ev_at=now-3600; pr_at=now-5400
    w5=UsageWindow(kind='five_hour',used_percent=71,remaining_percent=29,resets_at=datetime.fromtimestamp(now+4*3600,timezone.utc),window_duration_mins=300)
    w7=UsageWindow(kind='seven_day',used_percent=28,remaining_percent=72,resets_at=datetime.fromtimestamp(now+5*86400,timezone.utc),window_duration_mins=10080)
    try:
        async with s._engine.begin() as c:
            await s._merge_claude_windows(c,CRED['userId'],key,'event',[w5],ev_at,'a'*32)
            await s._merge_claude_windows(c,CRED['userId'],key,'probe',[w7],pr_at,None)
    finally: await s._engine.dispose()
    f=lambda t: datetime.fromtimestamp(t,SH).strftime('%m/%d %H:%M')
    print(json.dumps({'five_hour':{'remaining':29,'source':'event(缓存)','receivedAtUTC':datetime.fromtimestamp(ev_at,timezone.utc).isoformat(),'expectShanghai':f(ev_at)+' 更新 · 缓存','resetsShanghai':f(now+4*3600)},
                      'seven_day':{'remaining':72,'source':'probe(探针)','receivedAtUTC':datetime.fromtimestamp(pr_at,timezone.utc).isoformat(),'expectShanghai':f(pr_at)+' 更新 · 探针','resetsShanghai':f(now+5*86400)}},ensure_ascii=False))
asyncio.run(main())
