"""重新登录：新浏览器上下文（无本地会话），经真实登录页登录，再读取 Server 保存的开关。"""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
BASE=sys.argv[1]; OUT=Path(sys.argv[2]); CRED=json.loads(Path('/var/tmp/ar1-credentials.json').read_text())
CREDITS={"accounts":[{"accountKey":"c"*64,"connectorId":"dev","runtimeId":"codex","status":"available","available":1,"credits":[{"id":"rc_1","expiresAt":"2026-12-26T00:00:00Z","status":"available"}],"fetchedAt":"2026-12-05T08:00:00Z"}],"status":"available","autoConsumeResetCredit":False}
with sync_playwright() as p:
    b=p.chromium.launch(); c=b.new_context(viewport={'width':1440,'height':900},locale='zh-CN',timezone_id='Asia/Shanghai')
    c.route('**/api/v2/quota/codex/reset-credits', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(CREDITS)))
    pg=c.new_page(); logins=[]
    pg.on('response', lambda r: logins.append((r.request.method, r.url.split('/api/v2')[-1], r.status)) if '/api/v2/auth/' in r.url else None)
    pg.goto(BASE+'/'); pg.wait_for_selector('input[type=password]', timeout=120000)
    pg.get_by_placeholder('name@example.com').fill(CRED['email']); pg.locator('input[type=password]').fill(CRED['password']); pg.keyboard.press('Enter')
    pg.wait_for_selector('input[type=password]', state='detached', timeout=30000)
    pg.wait_for_timeout(3000); pg.screenshot(path=str(OUT/"dbg-after-login.png")); print(json.dumps({"auth":logins,"url":pg.url}))
    pg.goto(BASE+"/#/usage"); pg.wait_for_timeout(4000); pg.screenshot(path=str(OUT/"dbg-usage.png")); pg.locator("[data-slot=\"auto-reset-settings\"]").wait_for(timeout=60000); pg.wait_for_timeout(800)
    s={'switch':pg.locator('[data-slot="auto-reset-switch"]').get_attribute('aria-checked'),'weekly':pg.locator('[data-slot="auto-reset-weekly-value"]').inner_text(),'hours':pg.locator('[data-slot="auto-reset-hours-value"]').inner_text()}
    pg.screenshot(path=str(OUT/'real-9-after-relogin.png'))
    line=json.dumps({'step':'9 fresh context, real login form, settings read from server','authCalls':logins,'state':s},ensure_ascii=False); print(line)
    with open(OUT/'real-chain.log','a') as f: f.write(line+'\n')
    b.close()
