"""五视口设计验收截图（非真实链路）：/preferences/ai 与 /quota/codex/reset-credits 由按草案契约工作的内存桩返回；
其他接口仍走真实 Server。检查刻度重叠/溢出、卡片是否超出视口、文字截断。"""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
BASE=sys.argv[1]; OUT=Path(sys.argv[2]); CRED=json.loads(Path('/var/tmp/ar1-credentials.json').read_text())
CREDITS={"accounts":[{"accountKey":"c"*64,"connectorId":"dev","runtimeId":"codex","status":"available","available":2,"credits":[{"id":"rc_1","expiresAt":"2026-12-26T00:00:00Z","status":"available"},{"id":"rc_2","expiresAt":"2026-12-26T00:00:00Z","status":"available"}],"fetchedAt":"2026-12-05T08:00:00Z"}],"status":"available","autoConsumeResetCredit":False}
STATES=[("off-default",{"autoConsumeResetCredit":False}),("on-default",{"autoConsumeResetCredit":True}),
        ("on-8-48",{"autoConsumeResetCredit":True,"autoResetWeeklyRemainingPercent":8,"autoResetMinHoursUntilWeeklyReset":48}),
        ("on-0-0",{"autoConsumeResetCredit":True,"autoResetWeeklyRemainingPercent":0,"autoResetMinHoursUntilWeeklyReset":0}),
        ("on-10-120",{"autoConsumeResetCredit":True,"autoResetWeeklyRemainingPercent":10,"autoResetMinHoursUntilWeeklyReset":120})]
VPS=[(1440,900),(1440,768),(1280,720),(1440,600),(390,844)]
CHECK="""()=>{const r=e=>e.getBoundingClientRect();const box=document.querySelector('[data-slot="auto-reset-settings"]');const b=r(box);
 const out={card:{x:b.x,w:b.width,h:b.height,inViewportX:b.left>=0&&b.right<=innerWidth},sliders:{}};
 for(const s of ['auto-reset-weekly','auto-reset-hours']){const el=document.querySelector(`[data-slot="${s}"]`);
  const ticks=[...el.querySelectorAll('[aria-hidden="true"] > span')].filter(t=>getComputedStyle(t).display!=='none').map(t=>{const q=r(t);return {text:t.textContent,l:q.left,r:q.right}});
  let overlap=false;for(let i=1;i<ticks.length;i++) if(ticks[i].l<ticks[i-1].r) overlap=true;
  const row=r(el); const overflow=ticks.some(t=>t.l<row.left-1||t.r>row.right+1);
  const trunc=[...el.querySelectorAll('span,div')].some(n=>n.children.length===0&&n.scrollWidth>n.clientWidth+1&&getComputedStyle(n).overflow!=='visible');
  out.sliders[s]={visibleTicks:ticks.map(t=>t.text),overlap,overflow,truncated:trunc,thumb:r(el.querySelector('[role="slider"]')).width}}
 return out}"""
with sync_playwright() as p:
    b=p.chromium.launch(); lines=[]
    for name,prefs in STATES:
        for vw,vh in VPS:
            c=b.new_context(viewport={'width':vw,'height':vh},locale='zh-CN',timezone_id='Asia/Shanghai',has_touch=vw<500)
            c.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps(CRED))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
            full={"autoResume":True,"defaultRuntime":None,"enterMode":"queue","committeeMaxRounds":10,"reviewLoopDefault":False,**prefs}
            c.route('**/api/v2/preferences/ai', lambda r,req=None,full=full: r.fulfill(status=200,content_type='application/json',body=json.dumps(full)))
            c.route('**/api/v2/quota/codex/reset-credits', lambda r: r.fulfill(status=200,content_type='application/json',body=json.dumps(CREDITS)))
            pg=c.new_page(); errs=[]; pg.on('pageerror',lambda e: errs.append(str(e)))
            pg.goto(BASE+'/#/usage'); el=pg.locator('[data-slot="auto-reset-settings"]'); el.wait_for(timeout=60000); pg.wait_for_timeout(600)
            el.scroll_into_view_if_needed(); pg.wait_for_timeout(200)
            m=pg.evaluate(CHECK); vals={'weekly':pg.locator('[data-slot="auto-reset-weekly-value"]').inner_text(),'hours':pg.locator('[data-slot="auto-reset-hours-value"]').inner_text()}
            shot=f'design-{name}-{vw}x{vh}.png'; pg.screenshot(path=str(OUT/shot))
            line=json.dumps({'state':name,'viewport':f'{vw}x{vh}','values':vals,'measure':m,'pageErrors':errs,'screenshot':shot},ensure_ascii=False); print(line,flush=True); lines.append(line); c.close()
    (OUT/'design-five-viewports.log').write_text('\n'.join(lines)+'\n'); b.close()
