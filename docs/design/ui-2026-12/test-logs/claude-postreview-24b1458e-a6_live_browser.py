"""A-6 real browser: Web → Server → real online Connector → isolated dir. No route interception.
Strict: each required entry missing => non-zero exit. Viewports x5."""
import json,os,sys
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect
BASE=sys.argv[1]; OUT=Path(sys.argv[2]); OUT.mkdir(parents=True,exist_ok=True)
A=json.load(open(os.environ['R1_LIVE_CRED'])); entries=json.loads(os.environ.get('A6_ENTRIES') or '[["设计 说明.md","live-chinese-preview-ok"],["a%20b.md","literal-percent20-ok"],["'+A['root']+'/中文目录/说明.md","inline-chinese-ok"]]')
log=[]
def P(k,v): s=json.dumps({k:v},ensure_ascii=False); print(s,flush=True); log.append(s)
with sync_playwright() as p:
  b=p.chromium.launch(); c=b.new_context(viewport={'width':1440,'height':900},locale='zh-CN',timezone_id='Asia/Shanghai')
  c.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps({k:A[k] for k in ('accessToken','userId','role')}))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
  fs=[]
  c.on('requestfinished',lambda r: fs.append({'path':urlsplit(r.url).path,'body':r.post_data,'status':r.response().status if r.response() else None}) if '/fs/' in r.url else None)
  pg=c.new_page(); errs=[]; pg.on('pageerror',lambda e: errs.append(str(e)))
  pg.goto(BASE+'/#/session/'+A['sessionId']); pg.wait_for_timeout(5000)
  for name,marker in entries:
    link=pg.get_by_role('button',name=name,exact=True)
    assert link.count()>=1, f'Required preview entry missing: {name}: refusing empty pass'
    n0=len(fs); link.first.click()
    expect(pg.locator('.monaco-editor .view-lines').first).to_contain_text(marker,timeout=25000)
    reads=[x for x in fs[n0:] if x['path'].endswith('/fs/readText')]
    assert reads and all(x['status']==200 for x in reads), reads
    P('preview',{'entry':name.replace(A['root'],'<root>'),'marker':marker,'readText':[{'status':x['status'],'path':json.loads(x['body'] or '{}').get('path','').replace(A['root'],'<root>')} for x in reads]})
    for w,h in [(1440,900),(1440,768),(1280,720),(1440,600),(390,844)]:
      pg.set_viewport_size({'width':w,'height':h}); pg.wait_for_timeout(300)
      ov=pg.evaluate('document.body.scrollWidth<=innerWidth'); assert ov
      if name==entries[0][0]: pg.screenshot(path=str(OUT/f'claude-postreview-24b1458e-a6-live-preview-{w}x{h}.png'))
    P('viewports',{'entry':name.replace(A['root'],'<root>'),'noOverflow5':True})
    pg.set_viewport_size({'width':1440,'height':900}); pg.wait_for_timeout(300)
    close=pg.get_by_role('button',name=f'关闭“{Path(name).name}”',exact=True)
    if close.count(): close.first.click(); pg.wait_for_timeout(400)
  P('pageErrors',errs); assert not errs
  print('A6 LIVE ALL CHECKS PASSED',flush=True); b.close()
(OUT/'claude-postreview-24b1458e-a6-live-steps.jsonl').write_text('\n'.join(log)+'\n')
