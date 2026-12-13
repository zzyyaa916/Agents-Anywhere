"""Real browser, real isolated service; no route mocks, TLS or auth bypass."""
import datetime,hashlib,json,os,pathlib,subprocess
from playwright.sync_api import sync_playwright
base=pathlib.Path(__file__).resolve().parent;root=base.parent
out=root/'ui-pr1-final-codex-takeover/docs/design/ui-2026-12/test-logs/pr1-final-compat-d852'
result={'UTC':datetime.datetime.now(datetime.UTC).isoformat(),'kind':'real Chromium against isolated56641; no model or Windows claim','routes':[]}
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/var/tmp/aa-block5-browser/chromium_headless_shell-1255/chrome-headless-shell-linux-arm64/chrome-headless-shell',chromium_sandbox=True)
    context=browser.new_context(locale='zh-CN',timezone_id='Asia/Shanghai',ignore_https_errors=False)
    for path in ['/','/login']:
        page=context.new_page();item={'path':path,'errors':[],'consoleErrors':[],'requestsFailed':[],'responses':[]}
        page.on('pageerror',lambda e:item['errors'].append(str(e)))
        page.on('console',lambda m:item['consoleErrors'].append(m.text) if m.type=='error' else None)
        page.on('requestfailed',lambda q:item['requestsFailed'].append({'URL':q.url,'failure':q.failure}))
        page.on('response',lambda r:item['responses'].append({'URL':r.url,'status':r.status,'contentType':r.headers.get('content-type')}))
        page.goto('http://127.0.0.1:56641'+path,wait_until='domcontentloaded',timeout=30000)
        page.wait_for_timeout(4000)
        item['finalURL']=page.url;item['body']=page.locator('body').inner_text()[:4000]
        page.screenshot(path=str(out/('browser-root.png' if path=='/' else 'browser-login.png')))
        result['routes'].append(item);page.close()
    browser.close()
(out/'browser-observation-before-update.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps([{'path':r['path'],'body':r['body'][:200],'errors':r['errors'],'failed':r['requestsFailed']} for r in result['routes']],ensure_ascii=False),flush=True)
