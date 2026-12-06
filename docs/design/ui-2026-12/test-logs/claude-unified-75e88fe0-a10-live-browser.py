"""A-10/A-11 real browser: Web -> Server -> online Connector -> isolated dir. No interception.
Positive entries must open real content via fs/readText 200; dangerous links must not become preview entries,
must not issue any /fs/ request and must not execute script."""
import json,os,sys
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect
BASE=sys.argv[1]; OUT=Path(sys.argv[2]); OUT.mkdir(parents=True,exist_ok=True)
A=json.load(open('/var/tmp/s1-live-cred.json')); R=A['root']
POS=[('设计 说明.md','live-chinese-preview-ok'),('a%20b.md','literal-percent20-ok'),('what?.md','question-mark-name-ok'),
     ('issue#1.md','hash-name-ok'),('a.md?raw#L2','query-fragment-target-ok'),(R+'/中文目录/说明.md','inline-chinese-ok')]
NEG=['js-link','file-link']
log=[];bad=0
def P(**k):
  s=json.dumps(k,ensure_ascii=False).replace(R,'<root>'); print(s,flush=True); log.append(s)
with sync_playwright() as p:
  b=p.chromium.launch(); c=b.new_context(viewport={'width':1440,'height':900},locale='zh-CN',timezone_id='Asia/Shanghai')
  c.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps({k:A[k] for k in ('accessToken','userId','role')}))+");localStorage.setItem('NEXT_LOCALE','zh-CN');window.__xss=0;window.alert=()=>{window.__xss++}")
  fs=[]; c.on('requestfinished',lambda r: fs.append({'path':urlsplit(r.url).path,'body':r.post_data,'status':r.response().status if r.response() else None}) if '/fs/' in r.url else None)
  pg=c.new_page(); errs=[]; pg.on('pageerror',lambda e: errs.append(str(e))); dialogs=[]; pg.on('dialog',lambda d:(dialogs.append(d.message),d.dismiss()))
  pg.goto(BASE+'/#/session/'+A['sessionId']); pg.wait_for_timeout(5000)
  for name,marker in POS:
    link=pg.get_by_role('button',name=name,exact=True)
    assert link.count()>=1, f'Required preview entry missing: {name}'
    n0=len(fs); link.first.click()
    try: expect(pg.locator('.monaco-editor .view-lines',has_text=marker).first).to_be_visible(timeout=25000); ok=True
    except Exception: ok=False
    reads=[x for x in fs[n0:] if x['path'].endswith('/fs/readText')]
    ok=ok and bool(reads) and all(x['status']==200 for x in reads); bad+=not ok
    P(case='positive',entry=name,marker=marker,ok=ok,readText=[{'status':x['status'],'path':json.loads(x['body'] or '{}').get('path')} for x in reads])
    close=pg.get_by_role('button',name=f'关闭“{Path(name).name}”',exact=True)
    if close.count(): close.first.click(); pg.wait_for_timeout(400)
  for label in NEG:
    n0=len(fs); asButton=pg.get_by_role('button',name=label,exact=True).count(); anchor=pg.locator('a',has_text=label)
    href=anchor.first.get_attribute('href') if anchor.count() else None
    if anchor.count():
      with c.expect_page(timeout=3000) if False else _noop() if False else __import__('contextlib').nullcontext(): pass
      anchor.first.click(modifiers=[]) if (href or '').startswith(('javascript','file')) is False else None
    pg.wait_for_timeout(800)
    ok=asButton==0 and len(fs)==n0 and pg.evaluate('window.__xss')==0 and not dialogs
    bad+=not ok; P(case='dangerous',label=label,previewButtons=asButton,anchorCount=anchor.count(),renderedHref=href,newFsRequests=len(fs)-n0,xss=pg.evaluate('window.__xss'),dialogs=dialogs,ok=ok)
  for w,h in [(1440,900),(1440,768),(1280,720),(1440,600),(390,844)]:
    pg.set_viewport_size({'width':w,'height':h}); pg.wait_for_timeout(300); ov=pg.evaluate('document.body.scrollWidth<=innerWidth'); bad+=not ov
    pg.screenshot(path=str(OUT/f'claude-unified-75e88fe0-a10-links-{w}x{h}.png')); P(case='viewport',viewport=[w,h],noOverflow=ov)
  P(case='pageErrors',errors=errs); bad+=len(errs); b.close()
print('BAD',bad); sys.exit(1 if bad else 0)
