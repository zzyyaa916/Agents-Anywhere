import json,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
auth=json.loads(Path('/var/tmp/m1-browser-credentials.json').read_text()); OUT=Path('/var/lib/ai-agents/claude/work/m1-out/board'); base=sys.argv[1]
with sync_playwright() as p:
    b=p.chromium.launch()
    for vw,vh in ((1440,900),(390,844)):
        ctx=b.new_context(viewport={'width':vw,'height':vh},locale='zh-CN',timezone_id='Asia/Shanghai')
        ctx.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps(auth))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
        pg=ctx.new_page(); errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
        reqs=[]; pg.on('response',lambda r: reqs.append((r.status,r.url.split('/api/v2')[-1])) if '/api/v2/account-usage' in r.url else None)
        pg.goto(base+'/#/usage'); pg.wait_for_timeout(5000)
        txt=pg.locator('main').first.inner_text() if pg.locator('main').count() else pg.inner_text('body')
        pg.screenshot(path=str(OUT/f'm1-usage-real-{vw}x{vh}.png'),full_page=True)
        print(json.dumps({'viewport':f'{vw}x{vh}','accountUsageResponses':reqs,'pageErrors':errs,'text':txt[:900]},ensure_ascii=False))
        ctx.close()
    b.close()
