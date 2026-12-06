"""Strict preview through actual online Connector filesystem RPC; no request substitution."""
import json, sys, os
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect
BASE=sys.argv[1]; OUT=Path(sys.argv[2]); A=json.loads((Path(__file__).resolve().parents[5]/'.ui-unified-r6-tools/credentials.json').read_text())
log=[]
def P(k,v): s=json.dumps({k:v},ensure_ascii=False); print(s,flush=True); log.append(s)
with sync_playwright() as p:
    b=p.chromium.launch(); c=b.new_context(viewport={'width':1440,'height':900},locale='zh-CN',timezone_id='Asia/Shanghai')
    c.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps({k:A[k] for k in ('accessToken','userId','role')}))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
    fsCalls=[]
    c.on('request',lambda request: fsCalls.append(urlsplit(request.url).path) if '/fs/' in request.url else None)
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
    pg.screenshot(path=str(OUT/'codex-unified-r6-production-preview-v3-limits-1440.png'))
    toggle=pg.locator('.aa-fs-tree-toggle')
    if toggle.get_attribute('aria-expanded')=='false': toggle.click(); pg.wait_for_timeout(250)
    h.focus(); [h.press('ArrowLeft') for _ in range(5)]; pg.wait_for_timeout(250); keep=tree()
    toggle.click(); pg.wait_for_timeout(250); collapsed=tree(); toggle.click(); pg.wait_for_timeout(250); restored=tree()
    P('collapseReopen',{'before':keep,'collapsed':collapsed,'restored':restored}); assert collapsed<2 and abs(restored-keep)<2
    pg.set_viewport_size({'width':390,'height':844}); pg.wait_for_timeout(600)
    ov=pg.evaluate("({sw:document.body.scrollWidth,iw:innerWidth})"); P('narrow390',ov); assert ov['sw']<=ov['iw']
    pg.screenshot(path=str(OUT/'codex-unified-r6-production-preview-v3-narrow-390.png'))
    pg.set_viewport_size({'width':1440,'height':900}); pg.wait_for_timeout(400)
    pg.get_by_role('button',name='退出全屏',exact=True).click(); pg.wait_for_timeout(300)
    pg.get_by_role('button',name='关闭“example.ts”',exact=True).click(); pg.wait_for_timeout(300)
    pg.get_by_role('button',name='example.ts',exact=True).first.click(); pg.wait_for_timeout(800)
    h=pg.locator('.aa-fs-tree-resize-handle').first; h.focus(); r0=tree(); h.press('ArrowLeft'); pg.wait_for_timeout(250); r1=tree()
    P('afterCloseReopenKeyboard',{'before':r0,'after':r1}); assert r1>r0
    expect(pg.locator('.monaco-editor')).to_be_visible(timeout=20000)
    expect(pg.locator('.monaco-editor .view-lines')).to_contain_text('real-connector-preview-',timeout=20000)
    assert any(path.endswith('/fs/list') for path in fsCalls)
    assert any(path.endswith('/fs/readText') for path in fsCalls)
    for width,height in [(1440,900),(1440,768),(1280,720),(1440,600),(390,844)]:
        pg.set_viewport_size({'width':width,'height':height});pg.wait_for_timeout(250)
        assert pg.evaluate('document.body.scrollWidth<=innerWidth')
        h=pg.locator('.aa-fs-tree-resize-handle').first
        toggle=pg.locator('.aa-fs-tree-toggle')
        if toggle.get_attribute('aria-expanded')=='false':toggle.click();pg.wait_for_timeout(300)
        h.focus();assert pg.evaluate("document.activeElement.classList.contains('aa-fs-tree-resize-handle')")
        handle_box=h.bounding_box(); vertical_panels=handle_box['width']>handle_box['height']
        dimension='height' if vertical_panels else 'width'
        grow='ArrowUp' if vertical_panels else 'ArrowLeft'
        shrink='ArrowDown' if vertical_panels else 'ArrowRight'
        size=lambda:pg.locator('#files-tree').bounding_box()[dimension]
        current_group=pg.locator('[data-slot=resizable-panel-group]').first.bounding_box()[dimension]
        h.press(grow);h.press(grow);pg.wait_for_timeout(300)
        before=size();h.press(shrink);pg.wait_for_timeout(300);smaller=size()
        h.press(grow);pg.wait_for_timeout(300);larger=size()
        assert smaller<before and larger>smaller,(width,dimension,before,smaller,larger)
        for _ in range(40):h.press(grow)
        pg.wait_for_timeout(300);maximum=size();assert maximum<=current_group*.65+2
        for _ in range(60):h.press(shrink)
        pg.wait_for_timeout(300);minimum=size()
        assert minimum<2 or (abs(minimum-current_group*.2)<2 if vertical_panels else 158<=minimum<=162)
        if toggle.get_attribute('aria-expanded')=='false':toggle.click();pg.wait_for_timeout(300)
        P('responsiveAxis',{'viewport':[width,height],'dimension':dimension,'growKey':grow,'shrinkKey':shrink})
        P('viewportKeyboardAndLimits',{'viewport':[width,height],'before':before,'smaller':smaller,'larger':larger,'group':current_group,'maximum':maximum,'minimum':minimum})
        expect(pg.locator('.monaco-editor')).to_be_visible()
        pg.screenshot(path=str(OUT/f'codex-unified-r6-production-preview-v3-{width}x{height}.png'))
        P('realContentAndViewport',{'viewport':[width,height],'fileContentVisible':True})
    pg.screenshot(path=str(OUT/'codex-unified-r6-production-preview-v3-reopened-1440.png'))
    P('fsCalls',sorted(set(fsCalls))); P('pageErrors',errs); assert not errs
    print('D4 ALL CHECKS PASSED',flush=True); b.close()
(OUT/'codex-unified-r6-production-preview-v3-steps.jsonl').write_text('\n'.join(log)+'\n')
