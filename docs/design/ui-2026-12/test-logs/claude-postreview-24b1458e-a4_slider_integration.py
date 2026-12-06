"""Claude 集成验证（非源码审核；共同作者组件需第三方审核）：真实 Server/PG 的 /preferences/ai，每步同时核对界面与 Server 保存值。"""
import asyncio, json, sys
from pathlib import Path
from playwright.async_api import async_playwright, expect
BASE=sys.argv[1]; OUT=Path(sys.argv[2]); A=json.loads(Path('/var/tmp/r1-live-cred.json').read_text())
H={'Authorization':'Bearer '+A['accessToken']}; log=[]
def P(**k): s=json.dumps(k,ensure_ascii=False); print(s,flush=True); log.append(s)
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); c=await b.new_context(viewport={'width':1440,'height':900},locale='zh-CN',timezone_id='Asia/Shanghai')
        await c.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps({k:A[k] for k in ['accessToken','userId','role']}))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
        server=lambda: c.request.get(BASE+'/api/v2/preferences/ai',headers=H)
        async def sv(): return {k:(await (await server()).json())[k] for k in ('autoConsumeResetCredit','autoResetWeeklyRemainingPercent','autoResetMinHoursUntilWeeklyReset','autoResume')}
        r=await c.request.patch(BASE+'/api/v2/preferences/ai',headers=H,data={'autoConsumeResetCredit':False,'autoResetWeeklyRemainingPercent':1,'autoResetMinHoursUntilWeeklyReset':48,'autoResume':True}); assert r.status==200
        pg=await c.new_page(); errs=[]; pg.on('pageerror',lambda e: errs.append(str(e)))
        await pg.goto(BASE+'/#/usage'); sw=pg.locator('[data-slot=auto-reset-switch]'); await expect(sw).to_be_visible(timeout=60000)
        ui=lambda s: pg.locator(f'[data-slot={s}] [role=slider]').get_attribute('aria-valuenow')
        idle=lambda: pg.wait_for_function("document.querySelector('[data-slot=auto-reset-status]')?.textContent.trim()===''",timeout=15000)
        mode={'delay':0,'fail':False}
        async def handler(route):
            if route.request.method=='PATCH':
                if mode['fail']: mode['fail']=False; return await route.fulfill(status=503,body='{"detail":"injected"}',content_type='application/json')
                resp=await route.fetch()
                if mode['delay']: await asyncio.sleep(mode['delay'])
                return await route.fulfill(response=resp)
            await route.continue_()
        await pg.route('**/api/v2/preferences/ai',handler)
        # 1 草稿竞争：开关保存响应延迟 2s，期间拖到 8% 不松手
        mode['delay']=2; await sw.click()
        th=pg.locator('[data-slot=auto-reset-weekly] [role=slider]'); await th.scroll_into_view_if_needed(); box=await th.bounding_box(); tr=await pg.locator('[data-slot=auto-reset-weekly] [data-slot=slider-track]').bounding_box()
        await pg.mouse.move(box['x']+box['width']/2,box['y']+box['height']/2); await pg.mouse.down(); await pg.mouse.move(tr['x']+tr['width']*.8,tr['y']+tr['height']/2,steps=10)
        during=await ui('auto-reset-weekly'); await asyncio.sleep(2.6); afterOld=await ui('auto-reset-weekly'); await pg.mouse.up(); await idle()
        P(step='1 draft race',duringDrag=during,afterOldResponse=afterOld,ui=await ui('auto-reset-weekly'),server=await sv(),ok=during=='8' and afterOld=='8' and (await sv())['autoResetWeeklyRemainingPercent']==8)
        # 2 两个滑块连续键盘调整，每次保存延迟 1s
        mode['delay']=1; ht=pg.locator('[data-slot=auto-reset-hours] [role=slider]')
        await th.focus(); [await pg.keyboard.press('ArrowLeft') for _ in range(3)]; await ht.focus(); [await pg.keyboard.press('ArrowRight') for _ in range(5)]; await th.focus(); await pg.keyboard.press('ArrowRight')
        uiNow=(await ui('auto-reset-weekly'),await ui('auto-reset-hours')); await idle(); await asyncio.sleep(0.5)
        s=await sv(); P(step='2 rapid both sliders with delayed saves',ui=uiNow,uiAfter=(await ui('auto-reset-weekly'),await ui('auto-reset-hours')),server=s,ok=uiNow==('6','53') and s['autoResetWeeklyRemainingPercent']==6 and s['autoResetMinHoursUntilWeeklyReset']==53)
        # 3 保存失败回滚
        mode['delay']=0; mode['fail']=True; await th.focus(); await pg.keyboard.press('ArrowRight'); await pg.wait_for_timeout(1200)
        s=await sv(); st=await pg.locator('[data-slot=auto-reset-status]').inner_text(); P(step='3 injected 503',ui=await ui('auto-reset-weekly'),status=st,server=s,ok=(await ui('auto-reset-weekly'))=='6' and s['autoResetWeeklyRemainingPercent']==6 and '保存失败' in st)
        # 4 合法 0 值 + 刷新
        await th.focus(); await pg.keyboard.press('Home'); await idle(); await ht.focus(); await pg.keyboard.press('Home'); await idle()
        s=await sv(); await pg.reload(); await expect(sw).to_be_visible(); await pg.wait_for_timeout(800)
        P(step='4 zeros persisted and after reload',server=s,uiAfterReload=(await ui('auto-reset-weekly'),await ui('auto-reset-hours')),ok=s['autoResetWeeklyRemainingPercent']==0 and s['autoResetMinHoursUntilWeeklyReset']==0 and (await ui('auto-reset-weekly'),await ui('auto-reset-hours'))==('0','0'))
        # 5 开关关闭保留阈值
        await pg.locator('[data-slot=auto-reset-switch]').click(); await idle(); s=await sv()
        P(step='5 switch off keeps thresholds',server=s,disabled=await pg.locator('[data-slot=auto-reset-weekly]').get_attribute('data-disabled'),ok=s['autoConsumeResetCredit'] is False and s['autoResetWeeklyRemainingPercent']==0)
        # 6 非法值经真实 HTTP：422 且不落库
        before=await sv(); res=[]
        for body in ({'autoResetWeeklyRemainingPercent':-1},{'autoResetWeeklyRemainingPercent':11},{'autoResetWeeklyRemainingPercent':1.5},{'autoResetWeeklyRemainingPercent':'8'},{'autoResetWeeklyRemainingPercent':True},{'autoResetWeeklyRemainingPercent':None},
                     {'autoResetMinHoursUntilWeeklyReset':121},{'autoResetMinHoursUntilWeeklyReset':-1},{'autoResetMinHoursUntilWeeklyReset':48.0},{'autoConsumeResetCredit':'true'}):
            r=await c.request.patch(BASE+'/api/v2/preferences/ai',headers=H,data=body); res.append((json.dumps(body),r.status))
        for raw in ('{"autoResetWeeklyRemainingPercent": NaN}','{"autoResetMinHoursUntilWeeklyReset": Infinity}'):
            r=await c.request.patch(BASE+'/api/v2/preferences/ai',headers={**H,'Content-Type':'application/json'},data=raw); res.append((raw,r.status))
        after=await sv(); P(step='6 invalid values via real HTTP',results=res,unchanged=before==after,ok=all(st==422 for _,st in res) and before==after)
        # 7 旧客户端只保存其他字段
        r=await c.request.patch(BASE+'/api/v2/preferences/ai',headers=H,data={'autoResume':False}); s=await sv()
        P(step='7 old client saves autoResume only',status=r.status,server=s,ok=r.status==200 and s['autoResume'] is False and s['autoResetWeeklyRemainingPercent']==0 and s['autoResetMinHoursUntilWeeklyReset']==0)
        await pg.screenshot(path=str(OUT/'claude-postreview-24b1458e-a4-slider-integration-final.png'))
        P(pageErrors=errs); await b.close()
asyncio.run(main())
(OUT/'claude-postreview-24b1458e-a4-slider-integration.log').write_text('\n'.join(log)+'\n')
bad=[l for l in log if '"ok": false' in l]; print('ALL_OK' if not bad else f'FAILED {len(bad)}'); sys.exit(1 if bad else 0)
