"""Real repository recovery schedule -> real PG -> HTTP -> browser; no routing mocks."""
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright, expect
from agent_server.infra.repositories.facade import Store

os.environ['AGENT_SERVER_DB_URL']='postgresql+asyncpg://r1_test@127.0.0.1:56455/aa_r1_live_test'
os.environ['AGENT_SERVER_DB_NULL_POOL']='1'
os.environ['AGENT_SERVER_FILES_LOCAL_ROOT']='/var/tmp/r1-live-files'
A=json.loads(Path('/var/tmp/r1-browser-cred.json').read_text())
OUT=Path('/var/lib/ai-agents/claude/work/r1-out/r2')
async def create():
    s=Store()
    try:
        row=await s.create_session(connector_id=A['connectorId'], project_id=A['projectId'],
            user_id=A['userId'], runtime='codex', external_session_id='claude-r1-r2-native-b',
            title='R2 真实恢复状态验证', cwd=None)
        return row.id
    finally: await s._engine.dispose()
async def advance(sid, state):
    s=Store()
    try:
        session=await s.get_session(sid)
        if state=='stopped': await s.set_session_status(sid,'error');return
        if state=='running': await s.set_session_status(sid,'running');return
        if state=='waiting':
            identifier=await s.register_auto_interruption(session,'quota',{},None,
                {'interruptedAt':time.time()}, {'status':'running','startedAt':str(time.time())})
            assert identifier
            A['recoveryId']=identifier
        elif state=='cancelled': await s.cancel_auto_resume(sid,stopped=True)
        elif state in ('stale-generation','disabled-config','sending'):
            from sqlalchemy import text
            identifier=await s.register_auto_interruption(session,'quota',{},None,{'interruptedAt':time.time()},{'status':'running','startedAt':str(time.time())})
            assert identifier; A['recoveryId']=identifier
            async with s._engine.begin() as c:
                if state=='stale-generation':
                    await c.execute(text("UPDATE sessions SET auto_resume_json=(COALESCE(auto_resume_json,'{}')::jsonb || jsonb_build_object('generation', COALESCE((auto_resume_json::jsonb->>'generation')::int,0)+1))::text WHERE id=:i"),{'i':sid})
                elif state=='disabled-config':
                    await c.execute(text("UPDATE sessions SET auto_resume_json=(COALESCE(auto_resume_json,'{}')::jsonb || '{\"enabled\": false}'::jsonb)::text WHERE id=:i"),{'i':sid})
                else:
                    await c.execute(text("UPDATE session_auto_resumes SET state='sending' WHERE id=:r"),{'r':identifier})
        else: await s.finish_auto_resume(A['recoveryId'],state)
        await s.set_session_status(sid,'error')
    finally: await s._engine.dispose()

sid=asyncio.run(create())
with sync_playwright() as p:
    b=p.chromium.launch(args=['--no-sandbox'])
    c=b.new_context(viewport={'width':1440,'height':900}, locale='zh-CN',timezone_id='Asia/Shanghai')
    c.add_init_script("localStorage.setItem('aa.session.v1',"+json.dumps(json.dumps(A))+");localStorage.setItem('NEXT_LOCALE','zh-CN')")
    page=c.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    for state,column in [('stopped','review'),('waiting','doing'),('claimed','doing'),('sent','review'),
                         ('running','doing'),('expired','review'),('capped','review'),('cancelled','review'),
                         ('sending','doing'),('cancelled','review'),('stale-generation','review'),('cancelled','review'),('disabled-config','review')]:
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(asyncio.run, advance(sid,state)).result()
        response=c.request.get('http://127.0.0.1:18795/api/v2/task-groups/board',headers={'Authorization':'Bearer '+A['accessToken']})
        assert response.ok
        card=next(card for col in response.json()['columns'] for card in col['cards'] if card['id']==sid)
        assert card['automaticColumn']==column,(state,card)
        page.goto('http://127.0.0.1:3795/#/board');page.reload()
        expect(page.locator(f'[data-column="{column}"] [data-card-id="{sid}"]')).to_be_visible(timeout=20000)
        assert not page.locator('[data-slot="board-card"][draggable]').count()
        if state in {'stopped','waiting','stale-generation','sending'}:
            path=OUT/f'claude-r2-{state}.png';page.screenshot(path=str(path))
        print(json.dumps({'state':state,'column':column,'card':card,'reloadVerified':True},ensure_ascii=False),flush=True)
    assert not errors,errors
    print('No page errors; no API interception; real register_auto_interruption/finish/cancel methods')
    b.close()
