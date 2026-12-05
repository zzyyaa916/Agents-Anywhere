"""Usage-page browser evidence against real HTTP/PostgreSQL, without interception."""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

BASE, STAGE = sys.argv[1:3]
OUT = Path(__file__).resolve().parent
AUTH = json.loads(Path('/var/tmp/aa-release-browser-credentials.json').read_text())
with sync_playwright() as pw:
    browser = pw.chromium.launch(args=['--no-sandbox'])
    for timezone in ['UTC','Asia/Shanghai']:
        for width,height in [(1440,900),(390,844)]:
            context=browser.new_context(viewport={'width':width,'height':height},locale='zh-CN',timezone_id=timezone)
            context.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps(AUTH))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
            page=context.new_page();errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(BASE+'/#/usage')
            expect(page.get_by_role('heading',name='剩余额度',exact=True)).to_be_visible(timeout=30000)
            expect(page.get_by_text('5 小时',exact=True)).to_be_visible()
            response=context.request.get('http://127.0.0.1:18770/api/v2/account-usage',headers={'Authorization':'Bearer '+AUTH['accessToken']})
            assert response.ok
            if timezone == 'UTC' and width == 1440:
                api_file = OUT / 'codex-pre-release-fixes-usage-api.json'
                with api_file.open('x') as output: json.dump(response.json(), output, ensure_ascii=False, indent=2);output.write('\n')
            account=next(s for s in response.json()['snapshots'] if s['runtime']=='claude_code')
            label=timezone.replace('/','-')
            target=OUT/f'codex-pre-release-fixes-usage-{STAGE}-{label}-{width}.png';assert not target.exists();page.screenshot(path=str(target),full_page=True)
            if STAGE!='before':
                for window in account['windows']:
                    row=page.locator('[data-slot="usage-window"]').filter(has=page.locator(f'[data-window-kind="{window["kind"]}"]'))
                    if not row.count(): row=page.locator(f'[data-slot="usage-window"][data-window-kind="{window["kind"]}"]')
                    expect(row).to_have_count(1)
                    stamp=page.evaluate("v=>new Date(v).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false})",window['receivedAt'])
                    source='探针' if window['source']=='probe' else '缓存'
                    expect(row.locator('[data-slot="usage-window-updated"]')).to_have_text(stamp+' 更新 · '+source)
                    assert source not in row.locator('[data-slot="usage-window-reset"]').inner_text()
            assert not errors,errors
            print(json.dumps({'stage':STAGE,'timezone':timezone,'viewport':[width,height],'httpStatus':response.status,'windows':account['windows'],'pageText':page.locator('main').first.inner_text()[:1800],'pageErrors':errors},ensure_ascii=False),flush=True)
            context.close()
    browser.close()
