"""Real PG/Server/Web identities. Only PATCH response delivery is delayed/faulted.
Credit inventory is an isolated empty provider substitute; no debit is performed.
"""
import asyncio
import traceback
import json
from pathlib import Path

import httpx
from playwright.async_api import async_playwright, expect

OUT = Path(__file__).resolve().parent
PRIVATE = Path(__file__).resolve().parents[5] / '.ui-unified-r6-tools'
BASE = 'http://127.0.0.1:18777'
API = 'http://127.0.0.1:18776/api/v2'
VIEWPORTS = [(1440,900),(1440,768),(1280,720),(1440,600),(390,844)]

async def main():
    a = json.loads((PRIVATE / 'credentials.json').read_text())
    async with httpx.AsyncClient(base_url=API) as http:
        http.headers['Authorization'] = 'Bearer ' + a['accessToken']
        response = await http.patch('/admin/settings', json={'registrationOpen': True})
        response.raise_for_status()
        bfile = PRIVATE / 'account-b.json'
        if bfile.exists():
            b = json.loads(bfile.read_text())
        else:
            response = await http.post('/auth/register',json={'email':'unified-r6-b@example.invalid','displayName':'Isolated account B','password':__import__('os').environ['AA_TEST_ACCOUNT_B_PASSWORD']})
            response.raise_for_status(); b = response.json()
            b.update(loginEmail='unified-r6-b@example.invalid',loginPassword=__import__('os').environ['AA_TEST_ACCOUNT_B_PASSWORD'])
            bfile.write_text(json.dumps(b)); bfile.chmod(0o600)
        response = await http.patch('/admin/settings',json={'registrationOpen':False}); response.raise_for_status()
        if not b.get('connectorId'):
            response = await http.post('/connectors',headers={'Authorization':'Bearer '+b['accessToken']},json={'name':'Isolated account B device'})
            response.raise_for_status();b['connectorId']=response.json()['connector']['id'];bfile.write_text(json.dumps(b));bfile.chmod(0o600)
        async def preferences(auth, values=None):
            headers={'Authorization':'Bearer '+auth['accessToken']}
            response = await (http.patch('/preferences/ai',headers=headers,json=values) if values is not None else http.get('/preferences/ai',headers=headers))
            response.raise_for_status(); return response.json()
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            try:
                for width,height in VIEWPORTS:
                    for outcome in ['success','failure']:
                        await preferences(a,{'autoConsumeResetCredit':True,'autoResetWeeklyRemainingPercent':2,'autoResetMinHoursUntilWeeklyReset':48})
                        await preferences(b,{'autoConsumeResetCredit':True,'autoResetWeeklyRemainingPercent':8,'autoResetMinHoursUntilWeeklyReset':72})
                        context = await browser.new_context(viewport={'width':width,'height':height},locale='zh-CN',timezone_id='Asia/Shanghai')
                        await context.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps({k:a[k]for k in('accessToken','userId','role')}))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
                        page = await context.new_page(); errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
                        sent = asyncio.Event(); release = asyncio.Event(); delivered = asyncio.Event(); requests=[]
                        async def delayed(route):
                            if route.request.method!='PATCH':
                                await route.continue_();return
                            assert route.request.headers['authorization']=='Bearer '+a['accessToken'], 'old queue must retain A authentication'
                            requests.append(route.request.post_data_json)
                            result = await route.fetch()  # Real Server commits A while its reply is held.
                            assert result.status==200
                            raw = await result.body(); response_headers = result.headers
                            sent.set(); await release.wait()
                            if outcome=='success':await route.fulfill(status=200,headers=response_headers,body=raw)
                            else:await route.fulfill(status=503,content_type='application/json',body='{"detail":"controlled delayed response failure"}')
                            delivered.set()
                        try:
                            await page.route('**/api/v2/preferences/ai',delayed)
                            await page.goto(BASE+'/#/usage')
                            weekly=page.locator('[data-slot=auto-reset-weekly] [role=slider]')
                            hours=page.locator('[data-slot=auto-reset-hours] [role=slider]')
                            await expect(weekly).to_have_attribute('aria-valuenow','2',timeout=60000)
                            await weekly.focus();await page.keyboard.press('ArrowRight')
                            await asyncio.wait_for(sent.wait(),15)
                            print(json.dumps({'step':'A-patch-committed-held','viewport':[width,height],'outcome':outcome}),flush=True)
                            await page.evaluate("location.hash='/login'")
                            await page.get_by_placeholder('name@example.com').fill(b['loginEmail'])
                            await page.locator('input[type=password]').fill(b['loginPassword']);await page.keyboard.press('Enter')
                            await page.wait_for_function("id => JSON.parse(localStorage.getItem('aa.session.v1') || '{}').userId === id", arg=b['userId'], timeout=30000)
                            later=page.get_by_role('button',name='稍后添加',exact=True)
                            await later.wait_for(state='visible',timeout=15000)
                            await later.click()
                            print(json.dumps({'step':'B-login-completed','hash':await page.evaluate('location.hash')}),flush=True)
                            await page.evaluate("location.hash='/usage'")
                            await expect(weekly).to_have_attribute('aria-valuenow','8',timeout=30000)
                            await expect(hours).to_have_attribute('aria-valuenow','72')
                            release.set();await asyncio.wait_for(delivered.wait(),15)
                            await page.wait_for_timeout(250)
                            await expect(weekly).to_have_attribute('aria-valuenow','8')
                            await expect(hours).to_have_attribute('aria-valuenow','72')
                            assert await page.locator('[data-sonner-toast][data-type=error]').count()==0,'disposed A must not toast in B'
                            saved_b=await preferences(b);saved_a=await preferences(a)
                            assert saved_b['autoResetWeeklyRemainingPercent']==8 and saved_b['autoResetMinHoursUntilWeeklyReset']==72
                            assert saved_a['autoResetWeeklyRemainingPercent']==3,'already committed A result is retained'
                            assert len(requests)==1 and not errors
                            await page.screenshot(path=str(OUT/f'codex-unified-r6-production-v2-two-account-{outcome}-{width}x{height}.png'))
                            print(json.dumps({'viewport':[width,height],'outcome':outcome,'realHTTP':True,'realPG':True,'A':{'weekly':3,'hours':48},'B':{'weekly':8,'hours':72},'oldAccountPATCHRequests':len(requests),'pageErrors':errors,'injection':'response delivery held after actual A commit; optional response-only 503','authTransition':'real login form in same SPA; unit suite separately tests prop lifecycle A-B-A/token refresh'},ensure_ascii=False),flush=True)
                        except Exception:
                            traceback.print_exc()
                            await page.screenshot(path=str(OUT/f'codex-unified-r6-production-v2-two-account-error-{width}x{height}.png'))
                            raise
                        finally:
                            release.set()
                            await page.unroute_all(behavior='wait')
                            await context.close()
            finally:await browser.close()

asyncio.run(main())
