"""Exercise the production Web build against a disposable real Server/PostgreSQL.

No API interception. Fixture credentials remain in a private file outside Git.
Completion via real review/merge is covered by test_board_review_integration.py
and test_task_group_phase_integration.py; this check exercises live polling,
open-drawer synchronization and page reloads on actual HTTP responses.
"""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys

os.environ['AGENT_SERVER_DB_URL'] = 'postgresql+asyncpg://block34_test@127.0.0.1:56443/aa_block34_browser_test'
os.environ['AGENT_SERVER_DB_NULL_POOL'] = '1'
os.environ['AGENT_SERVER_FILES_LOCAL_ROOT'] = '/var/tmp/aa-block34-browser-files'
OUT = Path(__file__).resolve().parent
CREDENTIALS = Path('/var/tmp/aa-block34-browser-credentials.json')


async def advance(mode, auth):
    from agent_server.infra.repositories.facade import Store
    from agent_server.core.models import TimelineItemIn
    store = Store()
    try:
        sid, gid = auth['sessionId'], auth['groupId']
        if mode == 'reset':
            from sqlalchemy import delete
            from agent_server.infra.db.schema import timeline_items
            async with store._engine.begin() as conn:
                await conn.execute(delete(timeline_items).where(timeline_items.c.session_id == sid))
            await store.set_session_status(sid, 'idle')
            await store.change_task_group(gid, user_id=auth['userId'], patch={'candidates': [{'phase': 'pending', 'sessionId': None}]})
        elif mode == 'running':
            await store.set_session_status(sid, 'running')
            await store.change_task_group(gid, user_id=auth['userId'], patch={'candidates': [{'phase': 'sent', 'sessionId': sid}]})
        else:
            await store.upsert_timeline_item(session_id=sid, item=TimelineItemIn(
                id='browser-business-output', sessionId=sid, type='message', role='assistant', status='done',
                content={'text': '本轮真实工作记录已完成，等待审核'}, source={'runtime': 'codex'},
                orderSeq=0, contentHash='browser-work-result'), append=True)
            await store.set_session_status(sid, 'idle')
    finally:
        await store._engine.dispose()


def run(base):
    from playwright.sync_api import expect, sync_playwright
    auth = json.loads(CREDENTIALS.read_text())
    with sync_playwright() as p:
        browser = p.chromium.launch(args=['--no-sandbox'])
        context = browser.new_context(viewport={'width': 1440, 'height': 900}, locale='zh-CN', timezone_id='Asia/Shanghai')
        context.add_init_script("localStorage.setItem('aa.session.v1'," + json.dumps(json.dumps(auth)) + ");localStorage.setItem('NEXT_LOCALE','zh-CN')")
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(base + '/#/board')
        ids = [auth['sessionId'], auth['groupId']]
        def assert_cards(column):
            for identifier in ids:
                expect(page.locator(f'[data-column="{column}"] [data-card-id="{identifier}"]')).to_be_visible(timeout=20000)
            expect(page.locator('[data-slot="board-card"][draggable]')).to_have_count(0)
        def capture(stage):
            target = OUT/f'codex-block34-real-pg-board-final-{stage}-1440.png'
            assert not target.exists()
            page.screenshot(path=str(target))
        assert_cards('todo')
        assert '拖动卡片' not in page.locator('[data-slot="board-page"]').inner_text()
        capture('todo')
        page.locator(f'[data-card-id="{auth["sessionId"]}"]').click()
        expect(page.locator('[data-slot="board-detail"]')).to_be_visible()
        expect(page.locator('[data-slot="board-detail"] select')).to_have_count(0)
        expect(page.locator('[data-slot="board-detail-approve"]')).to_have_count(0)
        for mode, column in [('running', 'doing'), ('finished', 'review')]:
            subprocess.run([sys.executable, __file__, '--advance', mode], check=True, env=os.environ.copy())
            assert_cards(column)
            expected_status = '运行中' if mode == 'running' else '空闲'
            expect(page.locator('[data-slot="board-detail-status"]')).to_have_text(expected_status, timeout=20000)
            capture(column)
            response = context.request.get('http://127.0.0.1:18766/api/v2/task-groups/board', headers={'Authorization': 'Bearer '+auth['accessToken']})
            assert response.ok
            observed = {c['id']: c['automaticColumn'] for col in response.json()['columns'] for c in col['cards']}
            assert all(observed[i] == column for i in ids)
            print(json.dumps({'realHTTP': response.status, 'transition': mode, 'sessionColumn': observed[ids[0]], 'groupColumn': observed[ids[1]], 'drawerStatus': expected_status, 'manualControls': 0}), flush=True)
            page.reload()
            assert_cards(column)
            page.locator(f'[data-card-id="{auth["sessionId"]}"]').click()
        page.keyboard.press('Escape')
        page.set_viewport_size({'width': 390, 'height': 844})
        expect(page.locator('[data-slot="board-page"]')).to_be_visible()
        target=OUT/'codex-block34-real-pg-board-final-review-390.png'
        assert not target.exists()
        page.screenshot(path=str(target))
        assert not errors, errors
        print('Real PostgreSQL + HTTP polling, drawer updates, refresh and both card kinds: PASS', flush=True)
        browser.close()


if __name__ == '__main__':
    if sys.argv[1] == '--advance':
        asyncio.run(advance(sys.argv[2], json.loads(CREDENTIALS.read_text())))
    else:
        run(sys.argv[1])
