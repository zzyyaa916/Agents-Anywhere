"""Claude 独立 D4：真实 Server/HTTP；仅 connector 文件系统 RPC（fs/list、fs/read）由本地目录桩返回（测试环境无在线 connector）。
严格模式：入口不存在即失败；键盘/鼠标/上下限/焦点/窄屏/关闭重开逐项断言。"""
import json, sys, os
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect
BASE=sys.argv[1]; OUT=Path(sys.argv[2]); A=json.loads(Path('/var/tmp/aa-pre-release-final-browser-credentials.json').read_text())
log=[]
def P(k,v): s=json.dumps({k:v},ensure_ascii=False); print(s,flush=True); log.append(s)
with sync_playwright() as p:
    b=p.chromium.launch(); c=b.new_context(viewport={'width':1440,'height':900},locale='zh-CN',timezone_id='Asia/Shanghai')
    c.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps({k:A[k] for k in ('accessToken','userId','role')}))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
    fsCalls=[]
    def fs(route):
        body=route.request.post_data_json or {}; path=body.get('path') or A['root']; local=Path(path)
        if not local.is_absolute(): local=Path(A['root'])/local
        fsCalls.append(urlsplit(route.request.url).path.rsplit('/',1)[-1])
        if urlsplit(route.request.url).path.endswith('/list'):
            if local.is_file(): local=local.parent
            data={'result':{'path':str(local),'entries':[{'path':str(x),'name':x.name,'type':'directory' if x.is_dir() else 'file','size':x.stat().st_size} for x in local.iterdir()]}}
        else: data={'binary':False,'path':str(local),'name':local.name,'content':local.read_text(),'sha256':'fixture','size':local.stat().st_size,'truncated':False}
        route.fulfill(status=200,content_type='application/json',body=json.dumps(data))
    c.route('**/connectors/*/fs/**',fs)
    pg=c.new_page(); errs=[]; pg.on('pageerror',lambda e: errs.append(str(e)))
    pg.goto(BASE+'/#/session/'+A['sessionId']); pg.wait_for_timeout(4000)
    link=(pg.locator(os.environ['AA_PREVIEW_ENTRY_SELECTOR']) if os.environ.get('AA_PREVIEW_ENTRY_SELECTOR') else pg.get_by_role('button',name='example.ts',exact=True)); assert link.count()>=1, 'Required preview entry missing: refusing empty pass'
    P('entryFound', True)
    link.first.click(); pg.wait_for_timeout(1500)
    pg.get_by_role('button',name='全屏显示工具侧栏',exact=True).click(); pg.wait_for_timeout(600)
    h=pg.locator('.aa-fs-tree-resize-handle').first; h.wait_for(timeout=5000)
    tree=lambda: pg.locator('#files-tree').bounding_box()['width']; group=pg.locator('[data-slot=resizable-panel-group]').first.bounding_box()['width']
    P('initial',{'group':group,'tree':tree(),'ariaNow':h.get_attribute('aria-valuenow'),'ariaMin':h.get_attribute('aria-valuemin'),'ariaMax':h.get_attribute('aria-valuemax')})
    h.focus(); assert pg.evaluate("document.activeElement.classList.contains('aa-fs-tree-resize-handle')"), 'focus'
    t0=tree(); h.press('ArrowLeft'); pg.wait_for_timeout(250); t1=tree(); h.press('ArrowRight'); pg.wait_for_timeout(250); t2=tree()
    P('keyboard',{'before':t0,'afterArrowLeft':t1,'afterArrowRight':t2}); assert t1>t0 and abs(t2-t0)<2, 'keyboard both directions'
    box=h.bounding_box(); pg.mouse.move(box['x']+box['width']/2,box['y']+40); pg.mouse.down(); pg.mouse.move(box['x']-120,box['y']+40,steps=8); pg.mouse.up(); pg.wait_for_timeout(300); t3=tree()
    P('mouseDragLeft120',{'before':t2,'after':t3}); assert t3>t2+60, 'mouse drag widens tree'
    h.focus()
    for _ in range(40): h.press('ArrowLeft')
    pg.wait_for_timeout(250); tmax=tree()
    for _ in range(60): h.press('ArrowRight')
    pg.wait_for_timeout(250); tmin=tree()
    P('limits',{'group':group,'max':tmax,'maxRatio':round(tmax/group,4),'min':tmin}); assert tmax<=group*0.65+2 and tmax>t3, 'max limit'; assert tmin<2 or 158<=tmin<=162, 'min limit'
    pg.screenshot(path=str(OUT/'codex-pre-release-final-preview-prod-limits-1440.png'))
    toggle=pg.locator('.aa-fs-tree-toggle')
    if toggle.get_attribute('aria-expanded')=='false': toggle.click(); pg.wait_for_timeout(250)
    h.focus(); [h.press('ArrowLeft') for _ in range(5)]; pg.wait_for_timeout(250); keep=tree()
    toggle.click(); pg.wait_for_timeout(250); collapsed=tree(); toggle.click(); pg.wait_for_timeout(250); restored=tree()
    P('collapseReopen',{'before':keep,'collapsed':collapsed,'restored':restored}); assert collapsed<2 and abs(restored-keep)<2
    pg.set_viewport_size({'width':390,'height':844}); pg.wait_for_timeout(600)
    ov=pg.evaluate("({sw:document.body.scrollWidth,iw:innerWidth})"); P('narrow390',ov); assert ov['sw']<=ov['iw']
    pg.screenshot(path=str(OUT/'codex-pre-release-final-preview-prod-narrow-390.png'))
    pg.set_viewport_size({'width':1440,'height':900}); pg.wait_for_timeout(400)
    pg.get_by_role('button',name='退出全屏',exact=True).click(); pg.wait_for_timeout(300)
    pg.get_by_role('button',name='关闭“example.ts”',exact=True).click(); pg.wait_for_timeout(300)
    pg.get_by_role('button',name='example.ts',exact=True).first.click(); pg.wait_for_timeout(800)
    h=pg.locator('.aa-fs-tree-resize-handle').first; h.focus(); r0=tree(); h.press('ArrowLeft'); pg.wait_for_timeout(250); r1=tree()
    P('afterCloseReopenKeyboard',{'before':r0,'after':r1}); assert r1>r0
    assert pg.locator('.monaco-editor').count()>=1
    pg.screenshot(path=str(OUT/'codex-pre-release-final-preview-prod-reopened-1440.png'))
    P('fsCalls',sorted(set(fsCalls))); P('pageErrors',errs); assert not errs
    print('D4 ALL CHECKS PASSED',flush=True); b.close()
(OUT/'codex-pre-release-final-preview-prod-steps.jsonl').write_text('\n'.join(log)+'\n')
