# 独立复量：讨论页 ＋号菜单 / 头像菜单（实现 vs 冻结设计稿），视口 1440×900
import sys,json,os
sys.path.insert(0,'/var/lib/ai-agents/claude/work/pwcheck')
import harness,fixtures
from playwright.sync_api import sync_playwright
harness.BASE=sys.argv[1]; DESIGN=sys.argv[2]; OUT=sys.argv[3]; TAG=sys.argv[4]
NOW=fixtures.NOW
M=[{"connectorId":"c1","runtimeId":"claude","runtime":"claude","name":"Claude Code","activity":"silent","speakMode":"silent","model":"claude-opus-4","effort":"high","available":True},
   {"connectorId":"c1","runtimeId":"codex","runtime":"codex","name":"Codex","activity":"mentioned","speakMode":"mention_only","model":"gpt-5-codex","effort":"medium","available":True},
   {"connectorId":"c1","runtimeId":"dsh","runtime":"dsh","name":"DeepSeek Harness","activity":"active","speakMode":"active","model":"deepseek-v4","effort":"high","available":True}]
C={"id":"cm1","connectorId":"c1","projectId":"p1","topic":"一键合并 worktree","members":M,"status":"finished","round":2,"group":1,"maxRounds":2,
   "messages":[{"sender":"user","mentions":[],"content":"这个合并脚本你们各写一版","round":0,"group":1,"createdAt":NOW},
               {"sender":"claude","senderName":"Claude Code","senderRuntime":"claude","mentions":[],"content":"我的方案用 git merge-tree 先预演","round":1,"group":1,"createdAt":NOW}],
   "summary":None,"createdAt":NOW,"lastActivityAt":NOW}
G={"key":"g1","committeeId":"cm1","taskGroupId":None,"projectId":"p1","name":"一键合并 worktree","lastActivityAt":NOW,"committee":C,"taskGroup":None}
SK=[("code-review","审一遍当前改动",9),("ponytail","用最小改动解决",7),("simplify","清理冗余代码",4),("security-review","做一次安全检查",2),("init","生成项目说明 CLAUDE.md",1),("pdf","读写和合并 PDF",0)]
SKILLS={"skills":[{"name":n,"description":d,"source":"device","installedAt":NOW,"canDelete":False,"isDefault":False,"useCount":u} for n,d,u in SK],"capabilities":{"list":True}}
def rect(pg,sel):
    el=pg.locator(sel).last; el.wait_for(state='visible',timeout=15000); b=el.bounding_box()
    return {k:round(b[k],4) for k in ('x','y','width','height')}
def rows(pg,sel):
    return pg.locator(sel).last.evaluate("""e=>[...e.querySelectorAll('button,[class*=mlab],div.text-\\\\[11px\\\\],.msep')].map(x=>(x.innerText||'').replace(/\\s+/g,' ').trim()).filter(Boolean)""")
log=[]
def P(*a): s=' '.join(str(x) for x in a); print(s); log.append(s)
with sync_playwright() as pw:
    br=pw.chromium.launch()
    # 实现
    pg=br.new_page(viewport={'width':1440,'height':900},locale='zh-CN')
    fixtures.install(harness.EXTRA)
    harness.EXTRA.update({('GET','/groups/g1'):G,('GET','/groups'):{"groups":[G]},('GET','/committees/cm1'):C,('GET','/skills'):SKILLS})
    errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
    harness.login(pg); pg.goto(harness.BASE+"#/team/g1"); pg.wait_for_selector('[data-slot="team-group-title"]',timeout=60000); pg.wait_for_timeout(1500)
    P("IMPL",TAG,"VIEWPORT",json.dumps(pg.viewport_size))
    pg.locator('[data-slot="team-composer-plus"]').click(); pg.wait_for_timeout(700)
    sel='[data-radix-popper-content-wrapper] > *'
    P("IMPL",TAG,"PLUS",json.dumps(rect(pg,sel))); P("IMPL",TAG,"PLUS_ROWS",json.dumps(rows(pg,sel),ensure_ascii=False))
    pg.screenshot(path=f"{OUT}/menu-plus-1440-{TAG}.png"); pg.keyboard.press('Escape'); pg.wait_for_timeout(400)
    pg.locator('[data-slot="team-ai-avatar"]').first.click(); pg.wait_for_timeout(700)
    P("IMPL",TAG,"AVATAR",json.dumps(rect(pg,sel))); P("IMPL",TAG,"AVATAR_ROWS",json.dumps(rows(pg,sel),ensure_ascii=False))
    pg.screenshot(path=f"{OUT}/menu-avatar-1440-{TAG}.png")
    P("IMPL",TAG,"PAGEERRORS",json.dumps(errs)); P("IMPL",TAG,"UNMOCKED",json.dumps(sorted(set(harness.unknown))))
    pg.close()
    # 冻结设计稿
    pg=br.new_page(viewport={'width':1440,'height':900}); pg.goto("file://"+DESIGN); pg.wait_for_timeout(800)
    pg.click('#nav button[data-v="team"]'); pg.wait_for_timeout(300); pg.click('#gList [data-g="g2"]'); pg.wait_for_timeout(500)
    pg.click('#gPlus'); pg.wait_for_timeout(400)
    P("DESIGN PLUS",json.dumps(rect(pg,'#pop'))); P("DESIGN PLUS_ROWS",json.dumps(pg.locator('#pop').evaluate("e=>[...e.children].map(x=>x.className==='msep'?'---':(x.innerText||'').replace(/\\s+/g,' ').trim())"),ensure_ascii=False))
    pg.screenshot(path=f"{OUT}/design-plus-1440.png"); pg.close()
    pg=br.new_page(viewport={'width':1440,'height':900}); pg.goto("file://"+DESIGN); pg.wait_for_timeout(800)
    pg.click('#nav button[data-v="team"]'); pg.wait_for_timeout(300); pg.click('#gList [data-g="g2"]'); pg.wait_for_timeout(500)
    pg.locator('#feed [data-av]').first.click(); pg.wait_for_timeout(400)
    P("DESIGN AVATAR",json.dumps(rect(pg,'#pop'))); P("DESIGN AVATAR_ROWS",json.dumps(pg.locator('#pop').evaluate("e=>[...e.children].map(x=>x.className==='msep'?'---':(x.innerText||'').replace(/\\s+/g,' ').trim())"),ensure_ascii=False))
    pg.screenshot(path=f"{OUT}/design-avatar-1440.png")
    br.close()
open(f"{OUT}/measure-{TAG}.log","w").write("\n".join(log)+"\n")
