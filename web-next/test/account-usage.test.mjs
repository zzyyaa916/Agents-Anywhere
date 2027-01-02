import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import { JSDOM } from 'jsdom'
import { registerSource } from './helpers/onboarding-source.mjs'
const dom = new JSDOM('<!doctype html><html><body></body></html>', { url: 'https://test.example/', pretendToBeVisual: true })
for (const name of ['window', 'document', 'navigator', 'HTMLElement', 'Element', 'Node', 'NodeFilter', 'MutationObserver', 'CustomEvent', 'Event', 'KeyboardEvent', 'PointerEvent', 'MouseEvent', 'HTMLFormElement', 'HTMLInputElement', 'HTMLButtonElement', 'DocumentFragment', 'getComputedStyle']) Object.defineProperty(globalThis, name, { configurable: true, value: dom.window[name] })
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} }
dom.window.ResizeObserver ??= globalThis.ResizeObserver
globalThis.IS_REACT_ACT_ENVIRONMENT = true
const { createElement: h, act } = await import('react')
const { createRoot } = await import('react-dom/client')
const source = registerSource()
let body, fail, requests
function initial() {
  return { serverTime: '2033-05-18T03:33:20Z', refresh: { status: 'idle' }, snapshots: [{ runtime: 'claude_code', accountKey: 'a'.repeat(64), accountLabel: 'aaaaaaaa', fetchedAt: '2033-05-18T03:21:20Z', stale: false,
    bindings: [{ connectorId: 'device', runtimeId: 'claude' }], windows: [
      { kind: 'five_hour', remainingPercent: 29, resetsAt: '2033-05-18T14:30:00Z', windowDurationMins: 300, source: 'event', receivedAt: '2033-05-18T03:21:20Z', ageSeconds: 720 },
      { kind: 'seven_day', remainingPercent: 72, resetsAt: '2033-05-25T14:30:00Z', windowDurationMins: 10080, source: 'probe', receivedAt: '2033-05-18T02:43:20Z', ageSeconds: 3000 }
    ] }], unavailable: [] }
}
globalThis.usageTestRequest = async (method, path) => { requests.push([method, path]); if (fail) throw Error('offline'); if (path === '/quota/codex/reset-credits') return body.cards ?? {accounts:[],autoConsumeResetCredit:false}; if(path==='/preferences/ai')return {autoConsumeResetCredit:true,autoConsumeMode:'linux-file-turn-v1'}; if (path === '/dsh-balances') return {balances:[]}; if (path === '/cost-stats') return {totals:{tokens:0,cost:'0'},byAI:[],byProject:[],byDay:[],categories:[]}; return structuredClone(body) }
const hook = registerHooks({ load(url, context, next) {
  if (url.endsWith('/components/auth/auth-context.tsx')) return { format: 'module', shortCircuit: true, source: 'export const useAuth = () => ({session:{accessToken:"synthetic-app-session"}})' }
  if (url.endsWith('/lib/api/index.ts')) return { format: 'module', shortCircuit: true, source: 'export const apiClient={get:p=>globalThis.usageTestRequest("GET",p),post:p=>globalThis.usageTestRequest("POST",p)}' }
  return next(url, context)
}})
const { AccountUsageProvider, useAccountUsage } = await import('../src/components/account-usage.tsx')
const { NextIntlClientProvider } = await import('next-intl')
const { UsagePage } = await import('../src/components/pages/usage-page.tsx')
hook.deregister(); source.deregister()
const messages = JSON.parse(readFileSync(new URL('../messages/zh-CN.json',import.meta.url),'utf8'))
let state
function UsageProbe() { state=useAccountUsage(); return null }
const stamp = iso => new Intl.DateTimeFormat('zh-CN', {month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false}).format(new Date(iso))
const has = (panel,text) => assert.ok(panel.textContent.includes(text), `Missing ${text}: ${panel.textContent}`)
async function render(t, configure = () => {}) {
  body = initial(); fail = false; requests = []; configure()
  const container = document.createElement('div'); document.body.append(container)
  const root = createRoot(container)
  t.after(async () => { await act(async () => root.unmount()); container.remove() })
  await act(async () => root.render(h(NextIntlClientProvider, { locale: 'zh-CN', messages }, h(AccountUsageProvider, {}, h(UsagePage), h(UsageProbe)))))
  return container.firstElementChild
}
const refresh = () => document.querySelector('button[aria-label="刷新额度"]')

test('opening only reads cache, windows show individual sources and server ages', async t => {
  const panel = await render(t)
  assert.ok(requests.length >= 1 && requests.every(([method]) => method === 'GET'))
  has(panel, stamp('2033-05-18T03:21:20Z')+' 更新 · 缓存')
  assert.match(panel.textContent, /更新 · 探针/)
  assert.equal(refresh().textContent, '刷新')
})
test('only refresh posts; successful data starts at server age zero', async t => {
  const panel = await render(t)
  body.refresh.status = 'success'; body.refresh.completedAt = body.serverTime; body.snapshots[0].windows[0].source = 'probe'; body.snapshots[0].windows[0].ageSeconds = 0; body.snapshots[0].windows[0].receivedAt = body.serverTime
  await act(async () => refresh().click())
  assert.deepEqual(requests.filter(([method]) => method === 'POST'), [['POST', '/account-usage/refresh']])
  assert.match(panel.textContent, /更新 · 探针/)
  assert.equal(refresh().textContent, '刷新')
})
test('Codex errors, parse warnings and inactive window reset are explicit', async t => {
  const panel = await render(t, () => {
    body.snapshots[0].runtime = 'codex'
    body.snapshots[0].errorCode = 'account_changed'
    body.snapshots[0].windows[0].resetsAt = null
    body.refresh.parseWarnings = [{ field: 'seven_day.utilization', reason: 'TypeError' }]
  })
  assert.match(panel.textContent, /Codex 用量不可用：account_changed/)
  assert.match(panel.textContent, /部分用量窗口解析失败：seven_day.utilization: TypeError/)
  assert.equal(state.data.snapshots[0].windows[0].resetsAt, null)
  assert.doesNotMatch(panel.textContent, /Invalid Date|1970/)
})
test('a disabled Claude probe does not disable the Codex refresh', async t => {
  const panel = await render(t, () => { body.refresh = { status: 'disabled', errorCode: 'probe_not_configured' } })
  assert.equal(refresh().disabled, false)
  assert.equal(refresh().textContent, '刷新')
  assert.match(panel.textContent, /未配置 Claude 探针，刷新仅更新 Codex/)
  await act(async () => refresh().click())
  assert.deepEqual(requests.filter(([method]) => method === 'POST'), [['POST', '/account-usage/refresh']])
})
test('transport failure keeps the exact prior values, source and age', async t => {
  const panel = await render(t)
  fail = true
  await act(async () => refresh().click())
  assert.match(refresh().textContent, /稍后重试/)
  has(panel, stamp('2033-05-18T03:21:20Z')+' 更新 · 缓存')
  assert.match(panel.textContent, /剩余 29%/)
  assert.match(panel.textContent, /原有数据保留/)
})
for (const status of ['retry', 'offline', 'circuit']) {
  test(`${status} disables refresh until server retry time without discarding data`, async t => {
    const panel = await render(t, () => { body.refresh = { status, nextAllowedAt: '2033-05-19T00:00:00Z' } })
    assert.equal(refresh().disabled, true)
    await act(async () => refresh().click())
    assert.ok(requests.every(([method]) => method === 'GET'))
    assert.match(panel.textContent, /剩余 29%/)
    assert.match(panel.textContent, /可重试时间/)
    if (status === 'offline') assert.match(panel.textContent, /探针节点离线/)
    if (status === 'circuit') assert.match(refresh().textContent, /今日探针已熔断，明日恢复/)
  })
}


test('device wall-clock skew does not bypass server retry time or change data age', async t => {
  const original = Date.now
  Date.now = () => Date.parse('2099-01-01T00:00:00Z')
  t.after(() => { Date.now = original })
  const panel = await render(t, () => { body.refresh = { status: 'retry', nextAllowedAt: '2033-05-19T00:00:00Z' } })
  assert.equal(refresh().disabled, true)
  has(panel, stamp('2033-05-18T03:21:20Z')+' 更新 · 缓存')
})


test('usage stays compact and shows each Claude window update', async t => {
  const panel = await render(t, () => {
    for (const window of body.snapshots[0].windows) { window.source = 'probe'; window.receivedAt = '2033-05-18T03:33:20Z' }
  })
  assert.equal(refresh().textContent, '刷新')
  assert.doesNotMatch(panel.textContent, /已用|报告重置|分钟前|只有点击刷新/)
  assert.equal([...panel.querySelectorAll('[data-slot="usage-window-updated"]')].filter(row=>row.textContent.includes(stamp('2033-05-18T03:33:20Z')+' 更新 · 探针')).length, 2)
  assert.match(panel.textContent, /重置时间/)
})


test('each Claude window preserves its own update source', async t => {
  let panel = await render(t, () => { body.snapshots[0].windows[1].receivedAt = '2033-05-18T03:30:00Z' })
  has(panel, stamp('2033-05-18T03:30:00Z')+' 更新 · 探针')
  assert.match(panel.textContent, /更新 · 缓存/)
  body.snapshots[0].windows[0].receivedAt = '2033-05-18T03:33:20Z'
  await act(async () => refresh().click())
  has(panel, stamp('2033-05-18T03:33:20Z')+' 更新 · 缓存')
  assert.match(panel.textContent, /更新 · 探针/)
})

for (const [code, label] of [["auth_expired", "登录令牌已过期"], ["parse_error", "用量数据解析失败"]]) {
  test(`inactive window and ${code} preserve cached data`, async t => {
    const panel = await render(t, () => {
      body.snapshots[0].windows[0].resetsAt = null
      body.snapshots[0].windows[0].remainingPercent = 100
      body.refresh = {status: "retry", errorCode: code}
    })
    const row=panel.querySelector('[data-window-kind="five_hour"]')
    assert.match(row.textContent, /5 小时/)
    assert.match(row.textContent, /剩余 100%/)
    assert.equal(state.data.snapshots[0].windows[0].resetsAt, null)
    assert.doesNotMatch(panel.textContent, /Invalid Date|1970/)
    has(panel, label)
    assert.doesNotMatch(panel.textContent, /Invalid Date|1970/)
  })
}


test('an in-flight manual refresh polls cache, survives a transient failure, then stops', async t => {
  t.mock.timers.enable({apis:['setInterval']})
  await render(t,()=>{body.refresh={status:'running',nextAllowedAt:'2033-05-18T03:35:20Z'}})
  const initialReads=requests.filter(([,path])=>path==='/account-usage').length
  fail=true
  await act(async()=>t.mock.timers.tick(1500))
  fail=false;body.refresh={status:'success'}
  await act(async()=>t.mock.timers.tick(1500))
  const count=requests.length
  await act(async()=>t.mock.timers.tick(4500))
  assert.equal(requests.length,count)
  assert.equal(requests.filter(([,path])=>path==='/account-usage').length,initialReads+2)
  assert.ok(requests.every(([method])=>method==='GET'))
  assert.equal(refresh().disabled,false)
})

test('the usage page refresh posts once and preserves each Claude source on failure', async t => {
  body=initial();fail=false;requests=[]
  const container=document.createElement('div');document.body.append(container)
  const root=createRoot(container)
  t.after(async()=>{await act(async()=>root.unmount());container.remove()})
  const allMessages=JSON.parse(readFileSync(new URL('../messages/zh-CN.json',import.meta.url),'utf8'))
  await act(async()=>root.render(h(NextIntlClientProvider,{locale:'zh-CN',messages:allMessages,timeZone:'UTC'},h(AccountUsageProvider,{},h(UsagePage)))))
  const button=container.querySelector('button[aria-label="刷新额度"]')
  assert.ok(button)
  assert.match(container.textContent,/· 缓存/)
  assert.match(container.textContent,/· 探针/)
  fail=true
  await act(async()=>button.click())
  assert.deepEqual(requests.filter(([method])=>method==='POST'),[['POST','/account-usage/refresh']])
  assert.match(container.textContent,/· 缓存/)
  assert.match(container.textContent,/· 探针/)
  assert.match(button.textContent,/稍后重试/)
})

for (const variant of ['one-window', 'empty', 'missing-metadata', 'cross-date', 'codex']) {
  test(`current usage page handles ${variant} without borrowing another sample`, async t => {
    const panel = await render(t, () => {
      if (variant === 'one-window') body.snapshots[0].windows.splice(1)
      if (variant === 'empty') body.snapshots = []
      if (variant === 'missing-metadata') {
        delete body.snapshots[0].windows[0].receivedAt
        delete body.snapshots[0].windows[0].source
      }
      if (variant === 'cross-date') body.snapshots[0].windows[0].receivedAt = '2033-05-18T23:59:00Z'
      if (variant === 'codex') {
        body.snapshots[0].runtime = 'codex'
        for (const window of body.snapshots[0].windows) { delete window.receivedAt; delete window.source }
      }
    })
    const rows = [...panel.querySelectorAll('[data-slot="usage-window"]')]
    assert.equal(rows.length, variant === 'empty' ? 0 : variant === 'one-window' ? 1 : 2)
    if (variant === 'missing-metadata') {
      assert.match(rows[0].textContent, /更新时间未知/)
      assert.doesNotMatch(rows[0].querySelector('[data-slot="usage-window-updated"]').textContent, /缓存|探针/)
    }
    if (variant === 'cross-date') has(rows[0], stamp('2033-05-18T23:59:00Z'))
    if (variant === 'codex') for (const row of rows) has(row, stamp(body.snapshots[0].fetchedAt))
    assert.doesNotMatch(panel.textContent, /Invalid Date|1970/)
  })
}

test('online remote Codex quota keeps auto controls even with no reset information', async t => {
  const panel = await render(t, () => {
    body.snapshots = [{ runtime: 'codex', accountLabel:'remote', accountKey:'c'.repeat(64), stale:false,
      bindings:[{connectorId:'tokyo',runtimeId:'codex'}], windows:[{
        kind:'weekly', remainingPercent:1, windowDurationMins:10080, modelScope:null, resetsAt:'2033-05-21T03:33:20Z'
      }] }]
  })
  assert.ok(panel.querySelector('[data-slot="auto-reset-switch"]'))
  has(panel,'已读取 Codex 额度')
  has(panel,'周额度剩余 1%')
  has(panel,'已满足两个阈值')
  assert.doesNotMatch(panel.textContent,/不是 ChatGPT|设备离线/)
  body.cards={accounts:[{accountKey:'c'.repeat(64),status:'available',available:0,credits:[]}]}
  await act(async()=>refresh().click())
  has(panel,'暂无重置卡')
  assert.ok(panel.querySelector('[data-slot="auto-reset-hours"]'))
  assert.equal(requests.filter(([,p])=>p==='/quota/codex/reset-credits').length,2)
})
