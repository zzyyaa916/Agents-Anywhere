"""Claude 独立 D1 验证：真实写入函数 → PostgreSQL → HTTP → 浏览器。不拦截任何 API。
每阶段从浏览器上下文读真实 /account-usage，按页面时区格式化期望值，与页面逐窗口比对；上海 1440 与 UTC 390 两套；刷新复核。"""
import asyncio, json, os, subprocess, sys, time
from pathlib import Path
SERVER_PY='/var/lib/ai-agents/claude/tmp/rv5/sv/bin/python'
CRED=Path('/var/tmp/p1-browser-credentials.json'); OUT=Path(sys.argv[2]) if len(sys.argv)>2 else None

async def seed(stage):
    from datetime import UTC, datetime
    from uuid import uuid4
    from sqlalchemy.dialects.postgresql import insert
    from agent_server.infra.repositories.facade import Store
    from agent_server.infra.db import schema as db
    from agent_server.core.account_usage import ClaudeUsageEvent, ClaudeProbeResult, UsageWindow
    A=json.loads(CRED.read_text()); s=Store(); now=time.time(); st=Path('/var/tmp/p1-d1-state.json')
    state=json.loads(st.read_text()) if st.exists() else {}
    W=lambda kind,rem,secs: UsageWindow(kind=kind,used_percent=100-rem,remaining_percent=rem,resets_at=datetime.fromtimestamp(now+secs,UTC),window_duration_mins=300 if kind=='five_hour' else 10080)
    try:
        if stage=='runtime':
            stamp=datetime.now(UTC).isoformat()
            async with s._engine.begin() as c:
                await c.execute(insert(db.connector_runtime_types).values(connector_id=A['connectorId'],runtime_type='claude',implementation_type='claude',display_name='Claude',discovery_json='{}',defaults_json='{}',capabilities_json='{}',metadata_json='{}',instance_policy='single',last_discovered_at=stamp,created_at=stamp,updated_at=stamp).on_conflict_do_nothing())
                await c.execute(insert(db.device_runtimes).values(connector_id=A['connectorId'],runtime_id='claude',runtime_type='claude',name='Claude',name_key='claude',config_json='{}',created_at=stamp,updated_at=stamp).on_conflict_do_nothing())
        elif stage=='one-window':   # 只有 5 小时窗口（event）
            eid=uuid4().hex; state['eid']=eid; state['t1']=now-3600
            await s.record_claude_usage_event(A['connectorId'],ClaudeUsageEvent(runtime_id='claude',account_key='b'*64,event_id=eid,windows=[W('five_hour',29,4*3600)]),received_at=now-3600)
        elif stage=='different':    # 7 天窗口由探针在另一时刻写入
            tok,_=await s.claim_claude_probe(now-5400); assert tok
            await s.finish_claude_probe(tok,user_id=A['userId'],connector_id=A['connectorId'],runtime_id='claude',result=ClaudeProbeResult(runtime='claude_code',account_key='b'*64,windows=[W('seven_day',72,5*86400)]),error_code=None,now=now-5400)
        elif stage=='replay':       # 同一 event_id 在现在重传：采集时间不得刷新
            await s.record_claude_usage_event(A['connectorId'],ClaudeUsageEvent(runtime_id='claude',account_key='b'*64,event_id=state['eid'],windows=[W('five_hour',29,4*3600)]),received_at=now)
        elif stage=='same-time':    # 新 event 同时带两个窗口、同一时刻
            await s.record_claude_usage_event(A['connectorId'],ClaudeUsageEvent(runtime_id='claude',account_key='b'*64,event_id=uuid4().hex,windows=[W('five_hour',40,3*3600),W('seven_day',60,5*86400)]),received_at=now-60)
        st.write_text(json.dumps(state))
    finally:
        await s._engine.dispose()

def run(base):
    from playwright.sync_api import sync_playwright
    auth=json.loads(CRED.read_text()); lines=[]
    def P(**k): s=json.dumps(k,ensure_ascii=False); print(s,flush=True); lines.append(s)
    with sync_playwright() as p:
        b=p.chromium.launch()
        ctxs={}
        for tz,vw,vh in (('Asia/Shanghai',1440,900),('UTC',390,844)):
            c=b.new_context(viewport={'width':vw,'height':vh},locale='zh-CN',timezone_id=tz)
            c.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps({k:auth[k] for k in ('accessToken','userId','role')}))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
            pg=c.new_page(); errs=[]; pg.on('pageerror',lambda e,errs=errs: errs.append(str(e)))
            intercepted=[]; pg.on('request',lambda r,i=intercepted: None)
            ctxs[tz]=(c,pg,errs,vw,vh)
        def check(stage):
            for tz,(c,pg,errs,vw,vh) in ctxs.items():
                for attempt in ('load','reload'):
                    if attempt=='load': pg.goto(base+'/#/usage')
                    else: pg.reload()
                    pg.wait_for_timeout(3500)
                    api=c.request.get(base+'/api/v2/account-usage',headers={'Authorization':'Bearer '+auth['accessToken']}).json()
                    result=pg.evaluate("""(api)=>{const f=v=>v&&Number.isFinite(Date.parse(v))?new Date(v).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}):'—';
                      const snap=(api.snapshots||[]).find(s=>s.runtime==='claude_code'); const rows=[...document.querySelectorAll('[data-slot="usage-window"]')];
                      const out={uiWindows:rows.length,noData:document.body.innerText.includes('暂无数据'),checks:[]};
                      if(!snap) return out;
                      snap.windows.forEach((w,i)=>{const row=rows.find(r=>r.dataset.windowKind===w.kind); const ui=row?row.querySelector('[data-slot="usage-window-updated"]').innerText.trim():null;
                        const src=w.source==='probe'?'探针':(w.source==='event'||w.source==='cache')?'缓存':null;
                        const exp=w.receivedAt?`${f(w.receivedAt)} 更新${src?' · '+src:''}`:null;
                        const reset=row?row.querySelector('[data-slot="usage-window-reset"]').innerText.trim():null;
                        out.checks.push({kind:w.kind,apiReceivedAt:w.receivedAt,apiSource:w.source,expected:exp,ui,match:!!(ui&&exp&&ui.endsWith(exp)),resetUi:reset,resetExpected:'重置时间：'+f(w.resetsAt),resetMatch:reset==='重置时间：'+f(w.resetsAt)})});
                      return out}""",api)
                    ok=all(x['match'] and x['resetMatch'] for x in result['checks'])
                    if OUT and attempt=='reload': pg.screenshot(path=str(OUT/f'd1-{stage}-{tz.replace("/","_")}-{vw}x{vh}.png'),full_page=True)
                    P(stage=stage,tz=tz,viewport=f'{vw}x{vh}',attempt=attempt,ok=ok if result['checks'] else result['noData'],result=result,pageErrors=list(errs))
        check('no-data')
        for st in ('runtime','one-window','different','replay','same-time'):
            subprocess.run([SERVER_PY,__file__,'--seed',st],check=True,env=os.environ.copy())
            if st!='runtime': check(st)
        b.close()
    (OUT/'d1-real-chain.log').write_text('\n'.join(lines)+'\n')
if __name__=='__main__':
    if sys.argv[1]=='--seed': asyncio.run(seed(sys.argv[2]))
    else: run(sys.argv[1])
