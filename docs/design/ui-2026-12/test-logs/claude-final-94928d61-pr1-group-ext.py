"""Claude 独立 PR-1 扩展：真实 repository → PG → HTTP → 浏览器，不拦截看板 API。执行状态为种子事实，不代表原生模型执行。"""
import asyncio, json, os, time, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from sqlalchemy import text
from agent_server.infra.repositories.facade import Store
os.environ['AGENT_SERVER_DB_URL']='postgresql+asyncpg://q1_test@127.0.0.1:56454/aa_q1_browser_test'; os.environ['AGENT_SERVER_DB_NULL_POOL']='1'
A=json.loads(Path('/var/tmp/q1-browser-credentials.json').read_text()); BASE=sys.argv[1]; OUT=Path(sys.argv[2])
def run(coro):
    with ThreadPoolExecutor(max_workers=1) as pool: return pool.submit(asyncio.run, coro).result()
async def mk_group(gid, n, ext):
    s=Store()
    try:
        cands=[]
        for slot in range(n):
            sess=await s.create_session(connector_id=A['connectorId'],project_id=A['projectId'],user_id=A['userId'],runtime='codex',external_session_id=f'{ext}-{slot}',title=f'{gid} c{slot}',cwd=None)
            cands.append({'slot':slot,'sessionId':sess.id,'phase':'sent','status':'idle'})
        await s.put_task_group(gid,user_id=A['userId'],request={'projectId':A['projectId'],'content':gid,'candidates':[{'runtime':'codex','runtimeId':'codex'}]*n},state={'phase':'ready','selected':None,'candidates':cands})
        return cands
    finally: await s._engine.dispose()
async def apply(gid, cands, mode):
    s=Store()
    try:
        async def recover(sid):
            sess=await s.get_session(sid)
            ident=await s.register_auto_interruption(sess,'quota',{},None,{'interruptedAt':time.time()},{'status':'running','startedAt':str(time.time())}); assert ident
            await s.release_auto_resume(ident,3600,time.time()); return ident
        for c in cands:
            await s.cancel_auto_resume(c['sessionId'],stopped=True)
        if mode=='single-error': await s.set_session_status(cands[0]['sessionId'],'error')
        elif mode=='all-stopped-idle':
            for c in cands: await s.set_session_status(c['sessionId'],'idle')
        elif mode in ('stale-generation','recovery-disabled'):
            for c in cands: await s.set_session_status(c['sessionId'],'error')
            await recover(cands[1]['sessionId'])
            async with s._engine.begin() as conn:
                if mode=='stale-generation':
                    await conn.execute(text("UPDATE sessions SET auto_resume_json=(COALESCE(auto_resume_json,'{}')::jsonb || jsonb_build_object('generation', COALESCE((auto_resume_json::jsonb->>'generation')::int,0)+1))::text WHERE id=:i"),{'i':cands[1]['sessionId']})
                else:
                    await conn.execute(text("UPDATE sessions SET auto_resume_json=(COALESCE(auto_resume_json,'{}')::jsonb || '{\"enabled\": false}'::jsonb)::text WHERE id=:i"),{'i':cands[1]['sessionId']})
        elif mode in ('merge-conflict','merge-blocked','merged'):
            for c in cands: await s.set_session_status(c['sessionId'],'idle')
            status={'merge-conflict':'conflict','merge-blocked':'blocked','merged':'merged'}[mode]
            await s.change_task_group(gid,user_id=A['userId'],patch={'merge':{'status':status,'message':mode}})
        elif mode=='merged-then-new-work':
            await s.set_session_status(cands[0]['sessionId'],'running')
        elif mode=='manualPhase-ignored':
            await s.change_task_group(gid,user_id=A['userId'],patch={'merge':None})
            for c in cands: await s.set_session_status(c['sessionId'],'error')
            async with s._engine.begin() as conn:
                await conn.execute(text("UPDATE task_groups SET state_json=(state_json::jsonb || '{\"manualPhase\":\"done\"}')::text WHERE id=:i"),{'i':gid})
                for c in cands: await conn.execute(text("UPDATE sessions SET manual_phase='done' WHERE id=:i"),{'i':c['sessionId']})
    finally: await s._engine.dispose()
log=[]
with sync_playwright() as p:
    b=p.chromium.launch(); ctx=b.new_context(locale='zh-CN',timezone_id='Asia/Shanghai',viewport={'width':1440,'height':900})
    ctx.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps({k:A[k] for k in ('accessToken','userId','role')}))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
    page=ctx.new_page(); errors=[]; page.on('pageerror',lambda e: errors.append(str(e)))
    one=run(mk_group('claude-pr1-single',1,'cl-single')); two=run(mk_group('claude-pr1-pair',2,'cl-pair'))
    plan=[('claude-pr1-single',one,'single-error','review')]+[('claude-pr1-pair',two,m,c) for m,c in
          [('all-stopped-idle','review'),('stale-generation','review'),('recovery-disabled','review'),('merge-conflict','review'),('merge-blocked','review'),
           ('merged','done'),('merged-then-new-work','done'),('manualPhase-ignored','review')]]
    for gid,cands,mode,col in plan:
        run(apply(gid,cands,mode))
        r=ctx.request.get(BASE+'/api/v2/task-groups/board',headers={'Authorization':'Bearer '+A['accessToken']}); assert r.status==200
        card=next(c for colm in r.json()['columns'] for c in colm['cards'] if c['id']==gid)
        ok=card['automaticColumn']==col
        page.goto(BASE+'/#/board'); page.reload()
        uiok=True
        try: expect(page.locator(f'[data-column={col}] [data-card-id="{gid}"]')).to_be_visible(timeout=20000)
        except Exception: uiok=False
        assert not page.locator('[data-slot=board-card][draggable]').count()
        line={'group':gid,'mode':mode,'expected':col,'api':card['automaticColumn'],'apiOk':ok,'uiAfterReload':uiok}; print(json.dumps(line,ensure_ascii=False),flush=True); log.append(line)
    for w,h in [(1440,900),(1440,768),(1280,720),(1440,600),(390,844)]:
        page.set_viewport_size({'width':w,'height':h}); page.goto(BASE+'/#/board'); page.reload(); page.wait_for_timeout(1500)
        ov=page.evaluate('document.body.scrollWidth<=innerWidth'); page.screenshot(path=str(OUT/f'claude-q1-group-final-{w}x{h}.png'))
        log.append({'viewport':[w,h],'noHorizontalOverflow':ov}); print(json.dumps(log[-1]),flush=True)
    print('PAGE_ERRORS',errors); b.close()
(OUT/'claude-q1-group-ext.log').write_text('\n'.join(json.dumps(x,ensure_ascii=False) for x in log)+'\n')
bad=[x for x in log if x.get('apiOk') is False or x.get('uiAfterReload') is False or x.get('noHorizontalOverflow') is False]
sys.exit(1 if bad or errors else 0)
