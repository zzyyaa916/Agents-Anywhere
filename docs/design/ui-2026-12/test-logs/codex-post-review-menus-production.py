"""Local browser checks; menu fixtures are isolated, board checks use real HTTP/PG.

Usage: python codex-post-review-production-menu-menus-browser-check.py BASE_URL [--menus|--board]
Needs Playwright Chromium. Evidence is written alongside this script without
replacing prior artifacts. Menu geometry is compared to the untouched design.
"""
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

OUT = Path(__file__).resolve().parent
DESIGN = OUT.parent / 'aa-fork-ui-design.html'
BASE = sys.argv[1]
NOW = '2026-12-05T00:00:00Z'
VIEWS = [(1440, 900), (1440, 768), (1280, 720), (1440, 600), (390, 844)]
MEMBERS = [dict(connectorId='c1', runtimeId=r, runtime=r, name=n, activity=a, speakMode=m,
                model=model, effort='high', available=True)
           for r, n, a, m, model in [('claude', 'Claude Code', 'silent', 'silent', 'claude-opus-4'),
                                     ('codex', 'Codex', 'mentioned', 'mention_only', 'gpt-5-codex'),
                                     ('dsh', 'DeepSeek Harness', 'active', 'active', 'deepseek-v4')]]
COMMITTEE = dict(id='cm1', connectorId='c1', projectId='p1', topic='一键合并 worktree', members=MEMBERS,
                 status='finished', round=2, group=1, maxRounds=2, summary=None, createdAt=NOW,
                 lastActivityAt=NOW, messages=[dict(sender='user', mentions=[], content='这个合并脚本你们各写一版', round=0, group=1, createdAt=NOW),
                 dict(sender='claude', senderName='Claude Code', senderRuntime='claude', mentions=[], content='我的方案用 git merge-tree 先预演', round=1, group=1, createdAt=NOW)])
GROUP = dict(key='g1', committeeId='cm1', taskGroupId=None, projectId='p1', name=COMMITTEE['topic'], lastActivityAt=NOW, committee=COMMITTEE, taskGroup=None)
SKILLS = [dict(name=n, description=d, source='device', installedAt=NOW, canDelete=False, isDefault=False, useCount=u)
          for n,d,u in [('code-review','审一遍当前改动',9),('ponytail','用最小改动解决',7),('simplify','清理冗余代码',4),('security-review','做一次安全检查',2),('init','生成项目说明 CLAUDE.md',1),('pdf','读写和合并 PDF',0)]]


def fixtures(route, unknown):
    path = urlsplit(route.request.url).path.removeprefix('/api/v2')
    connector = dict(id='c1', userId='test-user', name='测试设备', status='online', createdAt=NOW, updatedAt=NOW, lastSeenAt=NOW, deviceOs='linux')
    data = {
        '/auth/config': dict(needsBootstrap=False, registrationOpen=False, oauthEnabled=False),
        '/auth/me': dict(userId='test-user', role='admin', displayName='测试管理员', email='test@example.invalid', emailVerified=True, disabled=False, avatar=None, createdAt=NOW, updatedAt=NOW),
        '/connectors': dict(connectors=[connector], serverTime=NOW),
        '/connectors/c1/runtimes': dict(runtimes=[dict(connectorId='c1', runtimeId=m['runtimeId'], runtimeType=m['runtime'], displayName=m['name'], typeDisplayName=m['name'], present=True, available=True, configured=True, active=True, status='running', discovery={}, metadata={}, schema=None, uiSchema={}, config={}, error=None, lastDiscoveredAt=NOW, updatedAt=NOW) for m in MEMBERS], serverTime=NOW),
        '/projects': dict(projects=[dict(id='p1', connectorId='c1', name='Agents-Anywhere', workspacePath='/work/project', createdAt=NOW, updatedAt=NOW)], serverTime=NOW),
        '/sessions/list': dict(sessions=[dict(id='s-'+m['runtime'], connectorId='c1', projectId='p1', connectorStatus='online', runtime=m['runtime'], runtimeId=m['runtime'], title=m['name'], status='idle', takeover=True, archived=False, pinned=False, updatedSeq=1, lastActivityAt=NOW, lastItemAt=NOW, createdAt=NOW, lastSyncedAt=NOW) for m in MEMBERS], serverTime=NOW, hasMore=False, nextCursor=None),
        '/groups': dict(groups=[GROUP]), '/groups/g1': GROUP, '/committees/cm1': COMMITTEE,
        '/skills': dict(skills=SKILLS, capabilities=dict(list=True)),
        '/task-groups/board': dict(columns=[]), '/scheduled-jobs': dict(jobs=[]),
        '/ws-ticket': dict(ticket='fixture-ticket', expiresAt='2099-01-01T00:00:00Z', serverTime=NOW),
        '/preferences/ai': dict(autoResume=False, reviewLoopDefault=False, committeeMaxRounds=10, defaultRuntime='codex', enterMode='queue', autoConsumeResetCredit=False),
        '/announcements': dict(announcements=[]), '/announcement': dict(announcement=None), '/notifications': dict(notifications=[]),
        '/account-usage': dict(snapshots=[], unavailable=[], refresh=dict(status='idle'), serverTime=NOW),
    }.get(path)
    if data is None:
        unknown.add((route.request.method, path))
        data = dict(detail='Browser fixture has no handler for ' + path)
    route.fulfill(status=200 if 'detail' not in data else 404, content_type='application/json', body=json.dumps(data, ensure_ascii=False))


def geometry(page, selector):
    el = page.locator(selector).last
    expect(el).to_be_visible()
    page.wait_for_timeout(300)
    box = el.bounding_box()
    return {**box, 'transform': el.evaluate('e=>getComputedStyle(e).transform'),
            'scaleAttribute': el.get_attribute('data-menu-scale'),
            'rows': el.locator('button').all_text_contents()}


def capture(page, name):
    target = OUT / name
    assert not target.exists(), target
    page.screenshot(path=str(target))


def menus(browser):
    results = []
    for width, height in VIEWS:
        context = browser.new_context(viewport=dict(width=width, height=height), locale='zh-CN', timezone_id='Asia/Shanghai')
        context.add_init_script("localStorage.setItem('aa.session.v1',JSON.stringify({accessToken:'fixture-session',userId:'test-user',role:'admin'}));localStorage.setItem('NEXT_LOCALE','zh-CN')")
        unknown = set()
        context.route('**/api/v2/**', lambda route: fixtures(route, unknown))
        context.route_web_socket('**/api/v2/dashboard/ws**', lambda ws: None)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(BASE + '/#/team/g1', timeout=120000)
        expect(page.locator('[data-slot="team-group-title"]')).to_be_visible(timeout=60000)
        for kind, trigger, selector, expected in [
            ('plus', '[data-slot="team-composer-plus"]', '[data-slot="composer-plus-menu"]', (280, 417.5625)),
            ('avatar', '[data-slot="team-ai-avatar"]', '[data-slot="member-avatar-menu"]', (None, 234)),
        ]:
            page.locator(trigger).first.click()
            measurement = geometry(page, selector)
            if expected[0] is not None: assert abs(measurement['width'] - expected[0]) < .05, measurement
            assert abs(measurement['height'] - expected[1]) < .05, measurement
            assert measurement['transform'] == 'none', measurement
            assert measurement['scaleAttribute'] is None
            assert measurement['x'] >= 0 and measurement['x'] + measurement['width'] <= width + 1
            assert measurement['y'] >= 0 and measurement['y'] + measurement['height'] <= height + 1
            capture(page, f'codex-post-review-production-menu-menus-fixed-v3-{kind}-{width}x{height}.png')
            # Open the original design in its own fresh page (shared popover has inline widths).
            design = context.new_page()
            design.goto(DESIGN.as_uri())
            design.locator('button[data-v="team"]:visible').first.click()
            design.click('#gList [data-g="g2"]')
            design.click('#gPlus' if kind == 'plus' else '#feed [data-av]')
            reference = geometry(design, '#pop')
            capture(design, f'codex-post-review-production-menu-menus-fixed-v3-design-{kind}-{width}x{height}.png')
            assert abs(measurement['height'] / reference['height'] - 1) < .001
            if kind == 'plus': assert abs(measurement['width'] / reference['width'] - 1) < .001
            result = dict(viewport=[width,height], menu=kind, actual=measurement, design=reference,
                          widthRatio=measurement['width']/reference['width'], heightRatio=measurement['height']/reference['height'],
                          viewportWidthPercent=measurement['width']/width*100, viewportHeightPercent=measurement['height']/height*100)
            print(json.dumps(result, ensure_ascii=False), flush=True)
            results.append(result)
            design.close()
            page.keyboard.press('Escape')
        assert not errors, errors
        assert not unknown, sorted(unknown)
        context.close()
    target = OUT/'codex-post-review-production-menu-menus-menu-measurements-20261205.json'
    assert not target.exists()
    target.write_text(json.dumps(results, ensure_ascii=False, indent=2)+'\n')


if __name__ == '__main__':
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=['--no-sandbox'])
        menus(browser)
        browser.close()
