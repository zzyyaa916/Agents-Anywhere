"""Real HTTP/PG configuration; server credit inventory only uses a native-provider substitute.
No real account/card consumed. Only the intentional save-failure case intercepts preferences.
"""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

BASE='http://127.0.0.1:18777'
OUT=Path(__file__).resolve().parent
AUTH=json.loads((Path(__file__).resolve().parents[5]/'.ui-unified-r6-tools/credentials.json').read_text())
HEADERS={'Authorization':'Bearer '+AUTH['accessToken']}
VIEWPORTS=[(1440,900),(1440,768),(1280,720),(1440,600),(390,844)]

def report(step,**data):
    print(json.dumps({'step':step,**data},ensure_ascii=False),flush=True)

with sync_playwright() as p:
    browser=p.chromium.launch()
    for width,height in VIEWPORTS:
        ctx=browser.new_context(viewport={'width':width,'height':height},locale='zh-CN',timezone_id='Asia/Shanghai',has_touch=True)
        ctx.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps({k:AUTH[k] for k in ('accessToken','userId','role')}))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
        page=ctx.new_page(); errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        network={'active':0,'max':0,'requests':0}
        def started(request):
            if request.method=='PATCH' and request.url.endswith('/api/v2/preferences/ai'):
                network['active']+=1;network['requests']+=1
                network['max']=max(network['max'],network['active'])
        def finished(response):
            if response.request.method=='PATCH' and response.url.endswith('/api/v2/preferences/ai'):
                network['active']-=1
        page.on('request',started);page.on('response',finished)
        def saved():
            response=ctx.request.get(BASE+'/api/v2/preferences/ai',headers=HEADERS)
            assert response.status==200
            return response.json()
        def expect_saved(enabled,weekly,hours):
            page.wait_for_function("document.querySelector('[data-slot=auto-reset-status]')?.textContent.trim()===''",timeout=15000)
            actual=saved()
            assert (actual['autoConsumeResetCredit'],actual['autoResetWeeklyRemainingPercent'],actual['autoResetMinHoursUntilWeeklyReset'])==(enabled,weekly,hours),actual
        def open_usage():
            page.goto(BASE+'/#/usage')
            expect(page.locator('[data-slot=auto-reset-settings]')).to_be_visible(timeout=90000)
        response=ctx.request.patch(BASE+'/api/v2/preferences/ai',headers=HEADERS,data={
            'autoConsumeResetCredit':False,'autoResetWeeklyRemainingPercent':1,'autoResetMinHoursUntilWeeklyReset':48})
        assert response.status==200
        open_usage()
        switch=page.locator('[data-slot=auto-reset-switch]')
        weekly=page.locator('[data-slot=auto-reset-weekly] [role=slider]')
        hours=page.locator('[data-slot=auto-reset-hours] [role=slider]')
        expect(switch).to_have_attribute('aria-checked','false')
        assert weekly.get_attribute('data-disabled') is not None
        assert hours.get_attribute('data-disabled') is not None
        page.screenshot(path=str(OUT/f'codex-unified-r6-production-v2-sliders-sliders-off-{width}x{height}.png'))
        switch.click(); expect(switch).to_have_attribute('aria-checked','true'); expect_saved(True,1,48)
        for tag,q,h in [('default',1,48),('8-48',8,48),('0-0',0,0),('10-120',10,120)]:
            for slider,value in [(weekly,q),(hours,h)]:
                slider.focus();slider.press('Home')
                for _ in range(value): slider.press('ArrowRight')
            expect_saved(True,q,h)
            expect(weekly).to_have_attribute('aria-valuenow',str(q))
            expect(hours).to_have_attribute('aria-valuenow',str(h))
            rules=page.locator('[data-slot=auto-reset-rules]').inner_text()
            assert str(q)+'%' in rules and str(h) in rules
            assert page.evaluate('document.body.scrollWidth<=innerWidth')
            bounds=page.locator('[data-slot=auto-reset-settings]').bounding_box()
            assert bounds['x']>=0 and bounds['x']+bounds['width']<=width+1
            page.screenshot(path=str(OUT/f'codex-unified-r6-production-v2-sliders-sliders-{tag}-{width}x{height}.png'))
            report('configuration',viewport=[width,height],enabled=True,weekly=q,hours=h,realServer=True)
        switch.click();expect_saved(False,10,120)
        page.reload();expect(page.locator('[data-slot=auto-reset-settings]')).to_be_visible()
        expect(weekly).to_have_attribute('aria-valuenow','10');expect(hours).to_have_attribute('aria-valuenow','120')
        switch.click();expect_saved(True,10,120)
        # Real mouse + touch commits, then verify saved values agree with displayed values.
        weekly.scroll_into_view_if_needed()
        track=page.locator('[data-slot=auto-reset-weekly] [data-slot=slider-track]').bounding_box()
        thumb=weekly.bounding_box();requests_before=network['requests']
        page.mouse.move(thumb['x']+thumb['width']/2,thumb['y']+thumb['height']/2);page.mouse.down()
        page.mouse.move(track['x']+track['width']*.5,track['y']+track['height']/2,steps=10)
        assert int(weekly.get_attribute('aria-valuenow'))!=10
        assert network['requests']==requests_before, 'dragging must not save until release'
        page.mouse.up()
        q=int(weekly.get_attribute('aria-valuenow'));assert q!=10, 'mouse must change value';expect_saved(True,q,120)
        hours.scroll_into_view_if_needed()
        box=page.locator('[data-slot=auto-reset-hours] [data-slot=slider-track]').bounding_box()
        page.touchscreen.tap(box['x']+box['width']*.5,box['y']+box['height']/2)
        h=int(hours.get_attribute('aria-valuenow'));assert h!=120, 'touch must change value';expect_saved(True,q,h)
        before=saved()
        # One injected network failure verifies rollback; all successful saves above reached real PG.
        page.route('**/api/v2/preferences/ai',lambda route: route.fulfill(status=503,json={'detail':'intentional test save failure'}) if route.request.method=='PATCH' else route.continue_(),times=1)
        weekly.focus();weekly.press('ArrowRight' if q<10 else 'ArrowLeft')
        expect(page.locator('[data-slot=auto-reset-status]')).to_contain_text('失败',timeout=15000)
        assert saved()==before
        expect(weekly).to_have_attribute('aria-valuenow',str(q))
        page.screenshot(path=str(OUT/f'codex-unified-r6-production-v2-sliders-sliders-save-failed-{width}x{height}.png'))
        assert not errors,errors
        assert network['max']==1 and network['active']==0,network
        report('reload-disable-preservation-mouse-touch-save-failure',viewport=[width,height],pageErrors=errors,saveQueue=network)
        ctx.close()
    # Fresh browser context: actual login form, no local session preload.
    ctx=browser.new_context(locale='zh-CN',timezone_id='Asia/Shanghai')
    page=ctx.new_page();page.goto(BASE)
    page.get_by_placeholder('name@example.com').fill(AUTH['loginEmail'])
    page.locator('input[type=password]').fill(AUTH['loginPassword']);page.keyboard.press('Enter')
    expect(page.locator('input[type=password]')).to_have_count(0,timeout=30000)
    page.wait_for_timeout(3000)
    if page.get_by_role('button',name='稍后添加',exact=True).count():
        page.get_by_role('button',name='稍后添加',exact=True).click()
    page.goto(BASE+'/#/usage');expect(page.locator('[data-slot=auto-reset-settings]')).to_be_visible(timeout=30000)
    expect(page.locator('[data-slot=auto-reset-weekly] [role=slider]')).to_have_attribute('aria-valuenow',str(q))
    expect(page.locator('[data-slot=auto-reset-hours] [role=slider]')).to_have_attribute('aria-valuenow',str(h))
    report('real-login-new-context',weekly=page.locator('[data-slot=auto-reset-weekly] [role=slider]').get_attribute('aria-valuenow'),hours=page.locator('[data-slot=auto-reset-hours] [role=slider]').get_attribute('aria-valuenow'))
    page.screenshot(path=str(OUT/'codex-unified-r6-production-v2-sliders-sliders-relogin.png'))
    browser.close()
