"""A-12 real browser acceptance: real Server + real Connector + Chromium.

Operator flow only through visible UI controls; the only out-of-band step is
injecting the already-issued access token into localStorage (no password in
the browser). Every assertion failure is recorded, never skipped.
"""
import json
import sys
import time

from playwright.sync_api import sync_playwright

P = "/tmp/aa-claude-final/e2e"
WEB = "http://127.0.0.1:56512"
VIEWPORTS = [(1440, 900), (1440, 768), (1280, 720), (1440, 600), (390, 844)]
at = open(P + "/.at").read().strip()
sid = open(P + "/.sid").read().strip()
user = sys.argv[1]
extra = P + "/ws/extra"
results = []


def check(name, ok, detail=""):
    results.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (" :: " + detail if detail else ""), flush=True)


def open_session(page):
    page.goto(WEB + "/")
    page.evaluate("s => localStorage.setItem('aa.session.v1', s)",
                  json.dumps({"accessToken": at, "userId": user, "role": "admin"}))
    page.goto(f"{WEB}/#/session/{sid}")
    page.wait_for_timeout(5000)
    skip = page.get_by_role("button", name="Skip for now")
    if skip.count():
        skip.click()
        page.wait_for_timeout(500)
        page.goto(f"{WEB}/#/session/{sid}")
        page.wait_for_timeout(4000)
    toggle = page.locator('[data-slot="session-files-toggle"]')
    if toggle.count() and not page.get_by_role("button", name="All files").count():
        toggle.first.click()
        page.wait_for_timeout(1500)
    page.get_by_role("button", name="All files").first.click()
    page.wait_for_timeout(3000)


with sync_playwright() as p:
    browser = p.chromium.launch(args=["--no-sandbox"])
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    open_session(page)
    grants = page.locator('[data-slot="file-access-grants"]')
    check("grants panel visible in session files panel", grants.count() > 0)
    page.screenshot(path=P + "/shots/01-workdir-not-authorized-1440x900.png")
    missing = page.locator('[data-slot="file-access-workdir-missing"]')
    check("historical session shows working directory not authorized", missing.count() > 0)
    listing_before = page.locator('text=src').count()
    check("no file listing before authorization", listing_before == 0, f"src nodes={listing_before}")
    if missing.count():
        missing.get_by_role("button").first.click()
        page.wait_for_timeout(3000)
    check("working directory grant row shown after explicit click",
          page.locator('[data-slot="file-access-grant"]').count() == 1)
    page.screenshot(path=P + "/shots/02-workdir-authorized-1440x900.png")
    check("authorized listing shows Chinese/space directory", page.get_by_text("中文 目录").count() > 0)
    check("authorized listing shows src", page.get_by_text("src", exact=True).count() > 0)

    # Extra directory: broad root needs explicit confirmation, then cancel.
    add = grants.get_by_role("button", name="授权其他目录")
    if not add.count():
        add = grants.get_by_role("button", name="Authorize another directory")
    add.first.click()
    field = grants.locator("input")
    field.fill("/home")
    field.press("Enter")
    page.wait_for_timeout(1500)
    broad = page.locator('[data-slot="file-access-broad"]')
    check("broad directory requires explicit risk confirmation", broad.count() > 0)
    page.screenshot(path=P + "/shots/03-broad-root-warning-1440x900.png")
    if broad.count():
        broad.get_by_role("button").nth(1).click()  # cancel
        page.wait_for_timeout(800)
    check("cancelled broad grant not created", page.locator('[data-slot="file-access-grant"]').count() == 1)
    if not grants.locator("input").count():
        add.first.click()
    grants.locator("input").fill(extra)
    grants.locator("input").press("Enter")
    page.wait_for_timeout(2000)
    check("extra directory granted by explicit user action",
          page.locator('[data-slot="file-access-grant"]').count() == 2)
    page.wait_for_timeout(2500)
    check("file tree reloads after grant change (not stuck loading)",
          page.get_by_text("src", exact=True).count() > 0)
    page.screenshot(path=P + "/shots/04-extra-granted-1440x900.png")

    for width, height in VIEWPORTS:
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(1200)
        page.screenshot(path=P + f"/shots/05-viewport-{width}x{height}.png")
        overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth + 1")
        check(f"no horizontal overflow at {width}x{height}", not overflow)
    page.set_viewport_size({"width": 1440, "height": 900})
    page.wait_for_timeout(800)

    # Revoke the extra grant from the UI.
    rows = page.locator('[data-slot="file-access-grant"]')
    rows.nth(1).get_by_role("button").click()
    page.wait_for_timeout(2000)
    check("extra grant revoked from UI", page.locator('[data-slot="file-access-grant"]').count() == 1)
    page.screenshot(path=P + "/shots/06-extra-revoked-1440x900.png")
    browser.close()

json.dump({"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "session": sid, "results": results},
          open(P + "/a12-browser-result.json", "w"), ensure_ascii=False, indent=2)
sys.exit(0 if all(r["pass"] for r in results) else 1)
