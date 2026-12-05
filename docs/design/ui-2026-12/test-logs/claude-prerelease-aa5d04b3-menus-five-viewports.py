# 独立复量：讨论页 ＋号菜单 / 头像菜单，5 个视口（与 measure_g1 同一 fixture）
import sys,json
sys.path.insert(0,'/var/lib/ai-agents/claude/work/pwcheck'); sys.path.insert(0,'/var/lib/ai-agents/claude/work/pwmeasure')
import harness,fixtures
from playwright.sync_api import sync_playwright
harness.BASE=sys.argv[1]; OUT=sys.argv[2]; TAG=sys.argv[3]
src=open('/var/lib/ai-agents/claude/work/pwmeasure/measure_g1.py').read()
ns={}; exec(src[src.index('NOW=fixtures.NOW'):src.index('def rect')],{'fixtures':fixtures},ns)
G,C,SKILLS=ns['G'],ns['C'],ns['SKILLS']
VPS=[(1440,900),(1440,768),(1280,720),(1440,600),(390,844)]
SEL='[data-radix-popper-content-wrapper] > *'
def m(pg):
    el=pg.locator(SEL).last; el.wait_for(state='visible',timeout=15000); b=el.bounding_box()
    t=el.evaluate("e=>getComputedStyle(e).transform"); sc=el.get_attribute('data-menu-scale')
    return {k:round(b[k],4) for k in ('x','y','width','height')}|{"transform":t,"dataMenuScale":sc}
log=[]
def P(s): print(s); log.append(s)
with sync_playwright() as pw:
    br=pw.chromium.launch()
    fixtures.install(harness.EXTRA)
    harness.EXTRA.update({('GET','/groups/g1'):G,('GET','/groups'):{"groups":[G]},('GET','/committees/cm1'):C,('GET','/skills'):SKILLS})
    for vw,vh in VPS:
        pg=br.new_page(viewport={'width':vw,'height':vh},locale='zh-CN'); errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
        harness.login(pg); pg.goto(harness.BASE+"#/team/g1"); pg.wait_for_selector('[data-slot="team-group-title"]',timeout=60000); pg.wait_for_timeout(1500)
        pg.locator('[data-slot="team-composer-plus"]').click(); pg.wait_for_timeout(700)
        p=m(pg); P(f"{TAG} {vw}x{vh} PLUS {json.dumps(p)} HEIGHT_PCT {round(p['height']/vh*100,2)} WIDTH_PCT {round(p['width']/vw*100,2)}")
        pg.screenshot(path=f"{OUT}/k1-plus-{vw}x{vh}.png"); pg.keyboard.press('Escape'); pg.wait_for_timeout(400)
        pg.locator('[data-slot="team-ai-avatar"]').first.click(); pg.wait_for_timeout(700)
        a=m(pg); P(f"{TAG} {vw}x{vh} AVATAR {json.dumps(a)} HEIGHT_PCT {round(a['height']/vh*100,2)}")
        pg.screenshot(path=f"{OUT}/k1-avatar-{vw}x{vh}.png"); P(f"{TAG} {vw}x{vh} PAGEERRORS {json.dumps(errs)}"); pg.close()
    br.close()
P(f"{TAG} UNMOCKED {json.dumps(sorted(set(harness.unknown)))}")
open(f"{OUT}/measure-{TAG}.log","w").write("\n".join(log)+"\n")
