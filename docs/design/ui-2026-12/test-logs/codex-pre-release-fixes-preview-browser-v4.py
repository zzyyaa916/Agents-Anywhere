import json,os
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright,expect
A=json.loads(Path('/var/tmp/aa-release-browser-credentials.json').read_text())
with sync_playwright() as p:
 b=p.chromium.launch(args=['--no-sandbox'])
 c=b.new_context(viewport={'width':1440,'height':900},locale='zh-CN',timezone_id='Asia/Shanghai')
 c.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps(A))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
 def fs(route):
  body=route.request.post_data_json;path=body.get('path') or A['root'];local=Path(path)
  if not local.is_absolute():local=Path(A['root'])/local
  if urlsplit(route.request.url).path.endswith('/list'):
   if local.is_file():local=local.parent
   entries=[{'path':str(x),'name':x.name,'type':'directory' if x.is_dir() else 'file','size':x.stat().st_size} for x in local.iterdir()]
   data={'result':{'path':str(local),'entries':entries}}
  else:data={'binary':False,'path':str(local),'name':local.name,'content':local.read_text(),'sha256':'fixture-sha','size':local.stat().st_size,'truncated':False}
  route.fulfill(status=200,content_type='application/json',body=json.dumps(data))
 # Deterministic local filesystem fixture for browser geometry only; no claim of live Connector RPC.
 c.route('**/connectors/*/fs/**',fs)
 pg=c.new_page();errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
 pg.goto('http://127.0.0.1:18771/#/session/'+A['sessionId']);pg.wait_for_timeout(3500)
 print('BUTTONS',pg.locator('button').evaluate_all("es=>es.map(e=>({text:e.innerText,label:e.getAttribute('aria-label'),title:e.title,disabled:e.disabled})).filter(x=>x.label||x.title)"),flush=True)
 print('TEXT',pg.locator('main').first.inner_text()[:1200],flush=True)
 pass # transient exploration screenshot omitted
 button=pg.get_by_role('button',name='example.ts',exact=True)
 print('LINKS',pg.locator('body').inner_text()[-1000:],flush=True)
 if button.count():
  button.first.click();pg.wait_for_timeout(1500)
  pg.get_by_role('button',name='全屏显示工具侧栏',exact=True).click();pg.wait_for_timeout(500)
  pg.screenshot(path=str(Path(__file__).parent/'codex-pre-release-fixes-preview-v4-open.png'));print('AFTER_OPEN',pg.locator('body').inner_text()[-1600:],flush=True)
  print('HANDLES',pg.locator('[data-slot=resizable-handle]').count(),flush=True)
  handle=pg.locator('.aa-fs-tree-resize-handle').first
  tree=pg.locator('#files-tree')
  print('PANELS',pg.locator('[data-panel]').evaluate_all("es=>es.map(e=>({id:e.id,width:e.getBoundingClientRect().width,style:e.style.cssText}))"),flush=True)
  handle.wait_for(timeout=3000);handle.focus();before=handle.get_attribute('aria-valuenow');handle.press('ArrowLeft');pg.wait_for_timeout(300)
  after=handle.get_attribute('aria-valuenow');print('KEYBOARD',before,after,flush=True)
  assert before!=after
  left_width=pg.locator('#files-preview').bounding_box()['width']
  handle.press('ArrowRight');pg.wait_for_timeout(200)
  assert pg.locator('#files-preview').bounding_box()['width']>left_width
  handle.press('ArrowLeft');pg.wait_for_timeout(200)
  box=handle.bounding_box();pg.mouse.move(box['x'],box['y']+30);pg.mouse.down();pg.mouse.move(box['x']-80,box['y']+30,steps=5);pg.mouse.up();pg.wait_for_timeout(300)
  print('MOUSE',handle.get_attribute('aria-valuenow'),flush=True)
  handle.focus()
  assert pg.evaluate("document.activeElement.classList.contains('aa-fs-tree-resize-handle')")
  initial_tree = pg.locator('#files-tree').bounding_box()['width']
  for _ in range(20):handle.press('ArrowLeft')
  pg.wait_for_timeout(200)
  group = pg.locator('[data-slot=resizable-panel-group]').bounding_box()
  maximum = pg.locator('#files-tree').bounding_box()['width']
  assert maximum <= group['width'] * .65 + 2
  assert maximum > initial_tree
  for _ in range(30):handle.press('ArrowRight')
  pg.wait_for_timeout(200)
  minimum = pg.locator('#files-tree').bounding_box()['width']
  assert minimum < 2 or minimum >= 158
  toggle = pg.locator('.aa-fs-tree-toggle')
  if toggle.get_attribute('aria-expanded') == 'false':
   toggle.click();pg.wait_for_timeout(250)
  expect(pg.locator('#files-tree')).to_be_visible()
  before_close=pg.locator('#files-tree').bounding_box()['width']
  toggle.click();pg.wait_for_timeout(250);toggle.click();pg.wait_for_timeout(250)
  print('RESTORED_WIDTH',before_close,pg.locator('#files-tree').bounding_box()['width'],flush=True)
  assert abs(pg.locator('#files-tree').bounding_box()['width']-before_close)<2
  pg.screenshot(path=str(Path(__file__).parent/'codex-pre-release-fixes-preview-v4-resized.png'))
  pg.set_viewport_size({'width':390,'height':844});pg.wait_for_timeout(500)
  handle=pg.locator('.aa-fs-tree-resize-handle')
  handle.focus();handle.press('ArrowUp');handle.press('ArrowDown')
  assert pg.evaluate("document.body.scrollWidth <= innerWidth")
  assert pg.locator('.monaco-editor').count() >= 1
  pg.screenshot(path=str(Path(__file__).parent/'codex-pre-release-fixes-preview-v4-narrow.png'))
  pg.set_viewport_size({'width':1440,'height':900});pg.wait_for_timeout(300)
  pg.get_by_role('button',name='退出全屏',exact=True).click();pg.wait_for_timeout(300)
  pg.get_by_role('button',name='关闭“example.ts”',exact=True).click();pg.wait_for_timeout(300)
  pg.get_by_role('button',name='example.ts',exact=True).first.click();pg.wait_for_timeout(500)
  expect(pg.locator('.aa-fs-tree-resize-handle')).to_be_visible()
  assert pg.locator('.monaco-editor').count()>=1
  print('PREVIEW_CLOSE_AND_REOPEN',True,flush=True)
  print('FINAL_BUTTONS',pg.locator('button').evaluate_all("es=>es.map(e=>e.getAttribute('aria-label')).filter(Boolean)"),flush=True)
  print('BOUNDS',{'minimum':minimum,'maximum':maximum,'groupWidth':group['width'],'focus':True,'collapseReopen':True,'narrowNoPageOverflow':True},flush=True)
 print('ERRORS',errors,flush=True)
 b.close()
