"""Claude 独立看板真实链路检查：真实 Server + 一次性 PostgreSQL，不拦截任何 API。
在 Codex 原有 todo/doing/review 三阶段基础上，增加：历史 manualPhase 注入、合并完成、未知状态。"""
import asyncio, json, os, subprocess, sys
from pathlib import Path
DB='postgresql+asyncpg://m1_test@127.0.0.1:56451/aa_m1_browser_test'
os.environ.update(AGENT_SERVER_DB_URL=DB, AGENT_SERVER_DB_NULL_POOL='1', AGENT_SERVER_FILES_LOCAL_ROOT='/var/tmp/m1-browser-files')
CRED=Path('/var/tmp/m1-browser-credentials.json'); OUT=Path('/var/lib/ai-agents/claude/work/m1-out/board'); API='http://127.0.0.1:18780/api/v2'

async def advance(mode, auth):
    from agent_server.infra.repositories.facade import Store
    from agent_server.core.models import TimelineItemIn
    from sqlalchemy import text
    store=Store(); sid,gid,uid=auth['sessionId'],auth['groupId'],auth['userId']
    try:
        if mode=='legacy-manual':
            async with store._engine.begin() as c:
                await c.execute(text("UPDATE sessions SET manual_phase='done' WHERE id=:i"),{'i':sid})
                await c.execute(text("UPDATE task_groups SET state_json=(state_json::jsonb || '{\"manualPhase\":\"done\"}')::text WHERE id=:i"),{'i':gid})
        elif mode=='running':
            await store.set_session_status(sid,'running')
            await store.change_task_group(gid,user_id=uid,patch={'candidates':[{'phase':'sent','sessionId':sid}]})
        elif mode=='finished':
            await store.upsert_timeline_item(session_id=sid,item=TimelineItemIn(id='m1-business-output',sessionId=sid,type='message',role='assistant',status='done',content={'text':'真实工作记录'},source={'runtime':'codex'},orderSeq=0,contentHash='m1-work'),append=True)
            await store.set_session_status(sid,'idle')
        elif mode=='merged':
            await store.change_task_group(gid,user_id=uid,patch={'merge':{'status':'merged','message':'ok'}})
        elif mode=='unknown':
            async with store._engine.begin() as c:
                await c.execute(text("UPDATE task_groups SET state_json=(state_json::jsonb || CAST(:patch AS jsonb))::text WHERE id=:i"),{'i':gid,'patch':json.dumps({'phase':'mystery-state','merge':None})})
    finally:
        await store._engine.dispose()

SERVER_PY='/var/lib/ai-agents/claude/tmp/rv5/sv/bin/python'
def db_snapshot(auth):
    r=subprocess.run([SERVER_PY,__file__,'--snapshot','x'],check=True,capture_output=True,text=True,env=os.environ.copy())
    return json.loads(r.stdout.strip().splitlines()[-1])
def _db_snapshot(auth):
    async def q():
        from sqlalchemy import text
        from agent_server.infra.repositories.facade import Store
        s=Store()
        try:
            async with s._engine.connect() as c:
                mp=(await c.execute(text("SELECT status, manual_phase FROM sessions WHERE id=:i"),{'i':auth['sessionId']})).one()
                st=(await c.execute(text("SELECT state_json FROM task_groups WHERE id=:i"),{'i':auth['groupId']})).scalar_one()
            st=json.loads(st); return {'sessionStatus':mp[0],'sessionManualPhaseColumn':mp[1],'groupPhase':st.get('phase'),'groupTopManualPhase':st.get('manualPhase'),'groupMerge':st.get('merge')}
        finally: await s._engine.dispose()
    return asyncio.run(q())

def run(base):
    from playwright.sync_api import expect, sync_playwright
    auth=json.loads(CRED.read_text()); ids={'session':auth['sessionId'],'group':auth['groupId']}
    with sync_playwright() as p:
        b=p.chromium.launch(); ctx=b.new_context(viewport={'width':1440,'height':900},locale='zh-CN',timezone_id='Asia/Shanghai')
        ctx.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps(auth))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
        pg=ctx.new_page(); errors=[]; pg.on('pageerror',lambda e:errors.append(str(e)))
        pg.goto(base+'/#/board')
        def ui(kind,col): expect(pg.locator(f'[data-column="{col}"] [data-card-id="{ids[kind]}"]')).to_be_visible(timeout=25000)
        def api():
            r=ctx.request.get(API+'/task-groups/board',headers={'Authorization':'Bearer '+auth['accessToken']}); assert r.ok
            return {c['kind']:{'automaticColumn':c['automaticColumn'],'rawState':col['state']} for col in r.json()['columns'] for c in col['cards']}
        def stage(name, expect_session, expect_group):
            ui('session',expect_session); ui('group',expect_group)
            assert pg.locator('[data-slot="board-card"][draggable]').count()==0
            a=api(); assert a['sessions']['automaticColumn']==expect_session and a['groups']['automaticColumn']==expect_group, a
            pg.screenshot(path=str(OUT/f'm1-board-{name}-1440.png'))
            pg.reload(); ui('session',expect_session); ui('group',expect_group)
            print(json.dumps({'stage':name,'ui':{'session':expect_session,'group':expect_group},'api':a,'db':db_snapshot(auth),'afterReload':'same'},ensure_ascii=False),flush=True)
        if os.environ.get('ONLY_UNKNOWN'):
            subprocess.run([SERVER_PY,__file__,'--advance','unknown'],check=True,env=os.environ.copy()); stage('unknown','review','todo')
            assert not errors, errors; print('UNKNOWN STAGE PASS; pageerrors=0',flush=True); b.close(); return
        stage('todo','todo','todo')
        pg.locator(f'[data-card-id="{ids["session"]}"]').click()
        expect(pg.locator('[data-slot="board-detail"]')).to_be_visible()
        print(json.dumps({'drawer':{'select':pg.locator('[data-slot="board-detail"] select').count(),'approve':pg.locator('[data-slot="board-detail-approve"]').count(),'text':pg.locator('[data-slot="board-detail"]').inner_text()[:300]}},ensure_ascii=False),flush=True)
        pg.screenshot(path=str(OUT/'m1-board-drawer-1440.png')); pg.keyboard.press('Escape')
        print(json.dumps({'pageText':pg.locator('[data-slot="board-page"]').inner_text()[:200]},ensure_ascii=False),flush=True)
        for mode,s,g in [('legacy-manual','todo','todo'),('running','doing','doing'),('finished','review','review'),('merged','review','done'),('unknown','review','todo')]:
            subprocess.run([SERVER_PY,__file__,'--advance',mode],check=True,env=os.environ.copy()); stage(mode,s,g)
        pg.set_viewport_size({'width':390,'height':844}); pg.wait_for_timeout(800); pg.screenshot(path=str(OUT/'m1-board-final-390.png'))
        assert not errors, errors; print('ALL STAGES PASS; pageerrors=0',flush=True); b.close()

if __name__=='__main__':
    if sys.argv[1]=='--advance': asyncio.run(advance(sys.argv[2],json.loads(CRED.read_text())))
    elif sys.argv[1]=='--snapshot': print(json.dumps(_db_snapshot(json.loads(CRED.read_text())),ensure_ascii=False))
    else: run(sys.argv[1])
