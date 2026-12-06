"""Real persisted PATCH with a delayed response, followed by an unfinished drag."""
import asyncio,json,os
from pathlib import Path
from playwright.async_api import async_playwright,expect
A=json.loads(Path('/var/tmp/aa-pre-release-final-browser-credentials.json').read_text())
BASE='http://127.0.0.1:18773'
async def main():
 async with async_playwright() as p:
  b=await p.chromium.launch();c=await b.new_context(viewport={'width':1440,'height':900},locale='zh-CN')
  await c.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps({k:A[k] for k in ['accessToken','userId','role']}))+ ");localStorage.setItem('NEXT_LOCALE','zh-CN')")
  r=await c.request.patch(BASE+'/api/v2/preferences/ai',headers={'Authorization':'Bearer '+A['accessToken']},data={'autoConsumeResetCredit':False,'autoResetWeeklyRemainingPercent':1,'autoResetMinHoursUntilWeeklyReset':48});assert r.status==200
  pg=await c.new_page();await pg.goto(BASE+'/#/usage')
  switch=pg.locator('[data-slot=auto-reset-switch]');await expect(switch).to_be_visible()
  async def delay(route):
   if route.request.method=='PATCH':
    response=await route.fetch();await asyncio.sleep(2);await route.fulfill(response=response)
   else: await route.continue_()
  await pg.route('**/api/v2/preferences/ai',delay)
  await switch.click()
  thumb=pg.locator('[data-slot=auto-reset-weekly] [role=slider]');await thumb.scroll_into_view_if_needed()
  box=await thumb.bounding_box();track=await pg.locator('[data-slot=auto-reset-weekly] [data-slot=slider-track]').bounding_box()
  await pg.mouse.move(box['x']+box['width']/2,box['y']+box['height']/2);await pg.mouse.down()
  await pg.mouse.move(track['x']+track['width']*.8,track['y']+track['height']/2,steps=10)
  before=await thumb.get_attribute('aria-valuenow');assert before=='8',before
  await asyncio.sleep(2.5)
  after=await thumb.get_attribute('aria-valuenow')
  print(json.dumps({'duringDragBeforeResponse':before,'duringDragAfterOldResponse':after,'realServerPATCH':True}),flush=True)
  await pg.screenshot(path=str(Path(__file__).parent/('codex-pre-release-final-slider-draft-race-'+os.environ.get('AA_SLIDER_RACE_STAGE','after')+'.png')))
  await pg.mouse.up()
  assert after=='8','an older save response overwrote the newer unsent drag value'
  await pg.wait_for_function("document.querySelector('[data-slot=auto-reset-status]')?.textContent.trim()===''")
  saved=await c.request.get(BASE+'/api/v2/preferences/ai',headers={'Authorization':'Bearer '+A['accessToken']})
  assert saved.status==200 and (await saved.json())['autoResetWeeklyRemainingPercent']==8
  print('NEW_DRAG_PERSISTED_AFTER_RELEASE',True,flush=True)
  await b.close()
asyncio.run(main())
