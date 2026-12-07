"""Two independent browser contexts and real Server/PG preferences; no provider calls."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
base=Path(__file__).resolve().parent;auth=json.loads((base/'credentials.json').read_text());url='http://127.0.0.1:18877'
with sync_playwright()as p:
 browser=p.chromium.launch()
 contexts=[]
 try:
  for _ in range(2):
   ctx=browser.new_context(viewport={'width':1440,'height':900},locale='zh-CN',timezone_id='Asia/Shanghai');contexts.append(ctx)
   ctx.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps({k:auth[k]for k in('accessToken','userId','role')}))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
  headers={'Authorization':'Bearer '+auth['accessToken']}
  r=contexts[0].request.patch(url+'/api/v2/preferences/ai',headers=headers,data={'autoConsumeResetCredit':True,'autoResetWeeklyRemainingPercent':1,'autoResetMinHoursUntilWeeklyReset':48});assert r.status==200
  a,b=[c.new_page()for c in contexts]
  for page in(a,b):
   page.goto(url+'/#/usage');expect(page.locator('[data-slot=auto-reset-weekly] [role=slider]')).to_have_attribute('aria-valuenow','1',timeout=30000)
  a.locator('[data-slot=auto-reset-weekly] [role=slider]').press('End')
  a.wait_for_function("document.querySelector('[data-slot=auto-reset-status]').textContent.trim()===''")
  b.reload();expect(b.locator('[data-slot=auto-reset-weekly] [role=slider]')).to_have_attribute('aria-valuenow','10')
  b.locator('[data-slot=auto-reset-hours] [role=slider]').press('Home')
  b.wait_for_function("document.querySelector('[data-slot=auto-reset-status]').textContent.trim()===''")
  a.reload();expect(a.locator('[data-slot=auto-reset-hours] [role=slider]')).to_have_attribute('aria-valuenow','0')
  r=contexts[1].request.get(url+'/api/v2/preferences/ai',headers=headers);assert r.status==200
  values=r.json();assert values['autoResetWeeklyRemainingPercent']==10 and values['autoResetMinHoursUntilWeeklyReset']==0
  a.screenshot(path=str(base/'codex-closeout-two-contexts-device-a.png'));b.screenshot(path=str(base/'codex-closeout-two-contexts-device-b.png'))
  print(json.dumps({'browserContexts':2,'physicalDevices':False,'realServer':True,'realPG':True,'refreshReadsLatest':True,'weekly':10,'hours':0,'supplierDebit':False}))
 finally:
  for ctx in contexts:ctx.close()
  browser.close()
