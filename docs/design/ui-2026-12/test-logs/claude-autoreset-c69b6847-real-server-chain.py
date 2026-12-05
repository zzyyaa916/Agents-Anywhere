"""真实 Server 联调：/preferences/ai 全走真实 Server（不拦截）；只拦截 /quota/codex/reset-credits（手动重置卡读数，
测试环境无 Codex 账号会返回读不到，导致整个设置区隐藏）。"""
import json, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
BASE=sys.argv[1]; OUT=Path(sys.argv[2]); CRED=json.loads(Path('/var/tmp/ar1-credentials.json').read_text())
CREDITS={"accounts":[{"accountKey":"c"*64,"connectorId":"dev","runtimeId":"codex","status":"available","available":2,
  "credits":[{"id":"rc_1","expiresAt":"2026-12-26T00:00:00Z","status":"available"},{"id":"rc_2","expiresAt":"2026-12-26T00:00:00Z","status":"available"}],"fetchedAt":"2026-12-05T08:00:00Z"}],
  "status":"available","autoConsumeResetCredit":False}
log=[]
def P(**k): s=json.dumps(k,ensure_ascii=False); print(s,flush=True); log.append(s)
def ctx_for(b, auth, vw=1440, vh=900):
    c=b.new_context(viewport={'width':vw,'height':vh},locale='zh-CN',timezone_id='Asia/Shanghai',has_touch=True)
    c.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps(auth))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
    c.route('**/api/v2/quota/codex/reset-credits', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(CREDITS)))
    return c
def open_page(c, tag):
    pg=c.new_page(); net=[]; errs=[]
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('response', lambda r: net.append({'tag':tag,'method':r.request.method,'status':r.status,'body':r.request.post_data}) if r.url.endswith('/api/v2/preferences/ai') else None)
    pg.goto(BASE+'/#/usage'); pg.locator('[data-slot="auto-reset-settings"]').wait_for(timeout=60000); pg.wait_for_timeout(500)
    return pg, net, errs
def state(pg):
    g=lambda s: pg.locator(f'[data-slot="{s}"]').inner_text()
    return {'switch':pg.locator('[data-slot="auto-reset-switch"]').get_attribute('aria-checked'),'weekly':g('auto-reset-weekly-value'),'hours':g('auto-reset-hours-value'),
            'weeklyDisabled':pg.locator('[data-slot="auto-reset-weekly"]').get_attribute('data-disabled'),'footer':g('auto-reset-rules-footer'),'status':g('auto-reset-status')}
with sync_playwright() as p:
    b=p.chromium.launch()
    c=ctx_for(b, CRED); pg,net,errs=open_page(c,'first-load')
    P(step='1 real GET defaults (old config without thresholds)', state=state(pg)); pg.screenshot(path=str(OUT/'real-1-default-off.png'))
    pg.locator('[data-slot="auto-reset-switch"]').click(); pg.wait_for_timeout(1200)
    P(step='2 switch on -> real PATCH', state=state(pg), network=net[-1:]); pg.screenshot(path=str(OUT/'real-2-switch-on.png'))
    pg.reload(); pg.locator('[data-slot="auto-reset-settings"]').wait_for(); pg.wait_for_timeout(800)
    P(step='3 after reload (server persisted)', state=state(pg))
    # 鼠标拖动：按下-移动-读实时值-松开
    th=pg.locator('[data-slot="auto-reset-weekly"] [role="slider"]'); tb=th.bounding_box(); track=pg.locator('[data-slot="auto-reset-weekly"] [data-slot="slider-track"]').bounding_box()
    pg.mouse.move(tb['x']+tb['width']/2, tb['y']+tb['height']/2); pg.mouse.down()
    pg.mouse.move(track['x']+track['width']*0.8, tb['y']+tb['height']/2, steps=12); live=state(pg)
    n_before_up=len([x for x in net if x['method']=='PATCH'])
    pg.mouse.up(); pg.wait_for_timeout(1500)
    P(step='4 mouse drag: live value during drag, single PATCH after release, server rejects -> rollback', liveDuringDrag=live['weekly'], patchesDuringDrag=n_before_up-1, after=state(pg), network=[x for x in net if x['method']=='PATCH'][-1:])
    pg.screenshot(path=str(OUT/'real-4-save-rejected-rollback.png'))
    # 点击滑轨
    pg.mouse.click(track['x']+track['width']*0.5, track['y']+track['height']/2); pg.wait_for_timeout(1500)
    P(step='5 click on track -> commit -> server 422 -> rollback', after=state(pg), network=[x for x in net if x['method']=='PATCH'][-1:])
    # 键盘
    th.focus(); pg.keyboard.press('ArrowRight'); pg.wait_for_timeout(1500)
    P(step='6 keyboard ArrowRight -> 422 -> rollback', after=state(pg), network=[x for x in net if x['method']=='PATCH'][-1:])
    # 触摸
    hb=pg.locator('[data-slot="auto-reset-hours"] [data-slot="slider-track"]').bounding_box()
    pg.touchscreen.tap(hb['x']+hb['width']*0.9, hb['y']+hb['height']/2); pg.wait_for_timeout(1500)
    P(step='7 touch tap on hours track -> 422 -> rollback', after=state(pg), network=[x for x in net if x['method']=='PATCH'][-1:])
    # 手动重置卡不受影响：打开确认框后取消（不核销）
    pg.get_by_role('button', name='使用').first.click(); pg.wait_for_timeout(500)
    dialog=pg.locator('[role="alertdialog"]').inner_text(); pg.get_by_role('button', name='取消').click()
    P(step='8 manual reset card list + confirm dialog unaffected', dialog=dialog[:120])
    c.close()
    # 重新登录：真实 /auth/login 拿新 token，新上下文读取
    import urllib.request
    salt=None
    c2=b.new_context(viewport={'width':1440,'height':900},locale='zh-CN'); r=c2.request.post(BASE+'/api/v2/auth/password-salt', data={'email':CRED['email']})
    c2.close()
    P(step='9 re-login note', saltStatus=r.status)
    b.close()
    P(pageErrors=errs, preferencesRequests=net)
Path(OUT/'real-chain.log').write_text('\n'.join(log)+'\n')
