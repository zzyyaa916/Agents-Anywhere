import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import { JSDOM } from 'jsdom'
import { registerSource } from './helpers/onboarding-source.mjs'

const dom = new JSDOM('<!doctype html><html><body></body></html>', { url: 'https://test.example/', pretendToBeVisual: true })
for (const name of ['window', 'document', 'navigator', 'HTMLElement', 'Element', 'Node', 'NodeFilter', 'MutationObserver', 'CustomEvent', 'Event', 'KeyboardEvent', 'PointerEvent', 'MouseEvent', 'FocusEvent', 'HTMLFormElement', 'HTMLInputElement', 'HTMLButtonElement', 'DocumentFragment', 'getComputedStyle']) {
  if (dom.window[name]) Object.defineProperty(globalThis, name, { configurable: true, value: dom.window[name] })
}
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} }
dom.window.ResizeObserver ??= globalThis.ResizeObserver
globalThis.IS_REACT_ACT_ENVIRONMENT = true
const { createElement: h, act } = await import('react')
const { createRoot } = await import('react-dom/client')
const source = registerSource()

// 受控的"Server"：保存在内存里，按 PATCH 合并；可让下一次请求失败或挂起。
let server, requests, failNext, holdNext
globalThis.autoResetRequest = async (method, path, body) => {
  requests.push([method, path, body && structuredClone(body)])
  if (path !== '/preferences/ai') throw new Error('unexpected ' + path)
  if (holdNext) { const gate = holdNext; holdNext = null; await gate }
  if (failNext) { failNext = false; throw new Error('422') }
  if (method === 'PATCH') server = { ...server, ...body }
  return structuredClone(server)
}
const hook = registerHooks({ load(url, context, next) {
  if (url.endsWith('/lib/api/index.ts')) return { format: 'module', shortCircuit: true, source:
    'export const apiClient={get:(p)=>globalThis.autoResetRequest("GET",p),patch:(p,b)=>globalThis.autoResetRequest("PATCH",p,b)}' }
  return next(url, context)
}})
const model = await import('../src/features/codex-credits/auto-reset.ts')
const { CodexAutoResetSettings } = await import('../src/components/codex-auto-reset-settings.tsx')
const { NextIntlClientProvider } = await import('next-intl')
hook.deregister(); source.deregister()
const messages = JSON.parse(readFileSync(new URL('../messages/zh-CN.json', import.meta.url), 'utf8'))

async function render(t, initial, preview = []) {
  server = structuredClone(initial); requests = []; failNext = false; holdNext = null
  const container = document.createElement('div'); document.body.append(container)
  const root = createRoot(container)
  t.after(async () => { await act(async () => root.unmount()); container.remove() })
  await act(async () => root.render(h(NextIntlClientProvider, { locale: 'zh-CN', messages }, h(CodexAutoResetSettings, { token: 'synthetic', preview }))))
  return container
}
const q = (c, slot) => c.querySelector(`[data-slot="${slot}"]`)
const thumb = (c, slot) => q(c, slot).querySelector('[role="slider"]')
const text = (c, slot) => q(c, slot).textContent
async function key(c, slot, k) {
  await act(async () => { thumb(c, slot).dispatchEvent(new window.KeyboardEvent('keydown', { key: k, bubbles: true })) })
  await act(async () => {})
}
const patches = () => requests.filter(([m]) => m === 'PATCH').map(([, , b]) => b)

// ---------- 模型 ----------
test('field contract, ranges and defaults are the ruled values', () => {
  assert.deepEqual(model.AUTO_RESET_FIELDS, { enabled: 'autoConsumeResetCredit', weekly: 'autoResetWeeklyRemainingPercent', hours: 'autoResetMinHoursUntilWeeklyReset' })
  assert.deepEqual([model.WEEKLY.min, model.WEEKLY.max, model.WEEKLY.step, model.WEEKLY.defaultValue], [0, 10, 1, 1])
  assert.deepEqual([model.HOURS.min, model.HOURS.max, model.HOURS.step, model.HOURS.defaultValue], [0, 120, 1, 48])
  assert.deepEqual([...model.WEEKLY.ticks], [0, 2, 4, 6, 8, 10])
  assert.deepEqual([...model.HOURS.ticks], [0, 24, 48, 72, 96, 120])
  assert.deepEqual(model.DEFAULT_CONFIG, { enabled: false, weekly: 1, hours: 48 })
})

test('old config without thresholds keeps the switch and uses 1% / 48h', () => {
  assert.deepEqual(model.parseAutoReset({ autoConsumeResetCredit: true, autoResume: true }), { config: { enabled: true, weekly: 1, hours: 48 }, invalid: [] })
  assert.deepEqual(model.parseAutoReset(null).config, { enabled: false, weekly: 1, hours: 48 })
})

test('legal boundary values including 0 are kept, never replaced by defaults', () => {
  for (const weekly of [0, 1, 8, 10]) for (const hours of [0, 48, 120]) {
    const { config, invalid } = model.parseAutoReset({ autoConsumeResetCredit: false, autoResetWeeklyRemainingPercent: weekly, autoResetMinHoursUntilWeeklyReset: hours })
    assert.deepEqual([config.weekly, config.hours, invalid.length], [weekly, hours, 0])
  }
})

test('illegal thresholds from the server fall back to defaults and are reported', () => {
  for (const bad of [-1, 11, 1.5, '8', true, Number.NaN]) {
    const { config, invalid } = model.parseAutoReset({ autoResetWeeklyRemainingPercent: bad })
    assert.equal(config.weekly, 1); assert.deepEqual(invalid, ['autoResetWeeklyRemainingPercent'])
  }
  for (const bad of [-1, 121, 47.5, '48']) {
    const { config, invalid } = model.parseAutoReset({ autoResetMinHoursUntilWeeklyReset: bad })
    assert.equal(config.hours, 48); assert.deepEqual(invalid, ['autoResetMinHoursUntilWeeklyReset'])
  }
  assert.equal(model.validThreshold(0, model.WEEKLY), true)
  assert.equal(model.validThreshold(10, model.WEEKLY), true)
  assert.equal(model.validThreshold(11, model.WEEKLY), false)
  assert.equal(model.validThreshold(120, model.HOURS), true)
  assert.equal(model.validThreshold(121, model.HOURS), false)
})

test('patch body only carries changed fields with contract names, including 0', () => {
  assert.deepEqual(model.patchBody({ weekly: 0 }), { autoResetWeeklyRemainingPercent: 0 })
  assert.deepEqual(model.patchBody({ hours: 0, enabled: false }), { autoConsumeResetCredit: false, autoResetMinHoursUntilWeeklyReset: 0 })
})

test('ticks follow the in-bounds thumb geometry at both ends', () => {
  assert.equal(model.tickLeft(0, model.WEEKLY), 'calc(8px + (100% - 16px) * 0)')
  assert.equal(model.tickLeft(10, model.WEEKLY), 'calc(8px + (100% - 16px) * 1)')
  assert.equal(model.tickLeft(48, model.HOURS), 'calc(8px + (100% - 16px) * 0.4)')
})

test('save queue keeps one request in flight and sends the newest value last', async () => {
  const sent = []; const gates = []; const confirmed = []
  const queue = model.createSaveQueue((b) => { sent.push(b); return new Promise((resolve) => gates.push(() => resolve(b))) }, {
    onConfirmed: (raw, idle) => confirmed.push([raw, idle]), onFailed: () => assert.fail('no failure expected'),
  })
  queue.save({ weekly: 3 }); queue.save({ weekly: 5 }); queue.save({ weekly: 8 }); queue.save({ hours: 72 })
  assert.deepEqual(sent, [{ autoResetWeeklyRemainingPercent: 3 }])
  gates.shift()(); await new Promise((r) => setTimeout(r, 0))
  assert.deepEqual(sent[1], { autoResetWeeklyRemainingPercent: 8, autoResetMinHoursUntilWeeklyReset: 72 })
  gates.shift()(); await new Promise((r) => setTimeout(r, 0))
  assert.equal(sent.length, 2)
  assert.deepEqual(confirmed.map(([, idle]) => idle), [false, true])
  assert.equal(queue.busy, false)
})

test('a failed save reports the merged unsaved change and drops queued ones', async () => {
  const sent = []; let reject; const failures = []
  const queue = model.createSaveQueue((b) => { sent.push(b); return new Promise((_, r) => { reject = r }) }, {
    onConfirmed: () => assert.fail('no confirmation expected'), onFailed: (p) => failures.push(p),
  })
  queue.save({ weekly: 8 }); queue.save({ hours: 0 })
  reject(new Error('422')); await new Promise((r) => setTimeout(r, 0))
  assert.deepEqual(failures, [{ weekly: 8, hours: 0 }])
  assert.equal(sent.length, 1); assert.equal(queue.busy, false)
})

// ---------- 组件 ----------
test('default: switch off, sliders disabled, defaults shown, rules dimmed with the off footer', async t => {
  const c = await render(t, { autoConsumeResetCredit: false, autoResume: true })
  assert.equal(q(c, 'auto-reset-switch').getAttribute('aria-checked'), 'false')
  assert.equal(text(c, 'auto-reset-weekly-value'), '1%')
  assert.equal(text(c, 'auto-reset-hours-value'), '48 小时')
  assert.equal(q(c, 'auto-reset-weekly').dataset.disabled, 'true')
  assert.ok(thumb(c, 'auto-reset-weekly').hasAttribute('data-disabled'))
  assert.equal(q(c, 'auto-reset-rules').dataset.enabled, 'false')
  assert.equal(text(c, 'auto-reset-rules-footer'), '自动使用已关闭，系统不会自动消耗重置卡。')
  assert.match(text(c, 'auto-reset-rules'), /周额度剩余 ≤ 1%。/)
  assert.match(text(c, 'auto-reset-rules'), /距离周额度重置 ≥ 48 小时。/)
  assert.deepEqual(patches(), [])
})

test('existing switch state and saved thresholds are read from the server, 0 included', async t => {
  const c = await render(t, { autoConsumeResetCredit: true, autoResetWeeklyRemainingPercent: 0, autoResetMinHoursUntilWeeklyReset: 0 })
  assert.equal(q(c, 'auto-reset-switch').getAttribute('aria-checked'), 'true')
  assert.equal(text(c, 'auto-reset-weekly-value'), '0%')
  assert.equal(text(c, 'auto-reset-hours-value'), '0 小时')
  assert.equal(text(c, 'auto-reset-weekly-description'), '当周额度剩余不超过 0% 时，满足额度条件。')
  assert.equal(text(c, 'auto-reset-hours-description'), '距离周额度重置至少 0 小时时，满足时间条件。')
  assert.equal(text(c, 'auto-reset-rules-footer'), '以上条件全部满足时，自动使用一张重置卡。')
})

test('keyboard adjusts within limits, updates text live and saves the committed value', async t => {
  const c = await render(t, { autoConsumeResetCredit: true, autoResetWeeklyRemainingPercent: 8, autoResetMinHoursUntilWeeklyReset: 48 })
  await key(c, 'auto-reset-weekly', 'ArrowRight')
  assert.equal(text(c, 'auto-reset-weekly-value'), '9%')
  assert.equal(text(c, 'auto-reset-weekly-description'), '当周额度剩余不超过 9% 时，满足额度条件。')
  await key(c, 'auto-reset-weekly', 'End')
  await key(c, 'auto-reset-weekly', 'ArrowRight')
  assert.equal(text(c, 'auto-reset-weekly-value'), '10%')
  await key(c, 'auto-reset-hours', 'Home')
  assert.equal(text(c, 'auto-reset-hours-value'), '0 小时')
  await key(c, 'auto-reset-hours', 'ArrowLeft')
  assert.equal(text(c, 'auto-reset-hours-value'), '0 小时')
  await key(c, 'auto-reset-hours', 'End')
  assert.equal(text(c, 'auto-reset-hours-value'), '120 小时')
  assert.equal(server.autoResetWeeklyRemainingPercent, 10)
  assert.equal(server.autoResetMinHoursUntilWeeklyReset, 120)
  for (const body of patches()) for (const [k, v] of Object.entries(body)) {
    if (k === 'autoResetWeeklyRemainingPercent') assert.ok(Number.isInteger(v) && v >= 0 && v <= 10)
    if (k === 'autoResetMinHoursUntilWeeklyReset') assert.ok(Number.isInteger(v) && v >= 0 && v <= 120)
  }
  assert.match(text(c, 'auto-reset-rules'), /周额度剩余 ≤ 10%。[\s\S]*距离周额度重置 ≥ 120 小时。/)
})

test('legal 0 values are saved and read back after a reload', async t => {
  const c = await render(t, { autoConsumeResetCredit: true })
  await key(c, 'auto-reset-weekly', 'Home'); await key(c, 'auto-reset-hours', 'Home')
  assert.deepEqual([server.autoResetWeeklyRemainingPercent, server.autoResetMinHoursUntilWeeklyReset], [0, 0])
  const saved = structuredClone(server)
  const again = await render(t, saved)
  assert.equal(text(again, 'auto-reset-weekly-value'), '0%')
  assert.equal(text(again, 'auto-reset-hours-value'), '0 小时')
})

test('turning the switch off and on keeps the saved thresholds', async t => {
  const c = await render(t, { autoConsumeResetCredit: true, autoResetWeeklyRemainingPercent: 8, autoResetMinHoursUntilWeeklyReset: 72 })
  await act(async () => { q(c, 'auto-reset-switch').click() }); await act(async () => {})
  assert.deepEqual(patches().at(-1), { autoConsumeResetCredit: false })
  assert.equal(text(c, 'auto-reset-weekly-value'), '8%')
  assert.equal(q(c, 'auto-reset-hours').dataset.disabled, 'true')
  await act(async () => { q(c, 'auto-reset-switch').click() }); await act(async () => {})
  assert.deepEqual(patches().at(-1), { autoConsumeResetCredit: true })
  assert.deepEqual([server.autoResetWeeklyRemainingPercent, server.autoResetMinHoursUntilWeeklyReset], [8, 72])
  assert.equal(text(c, 'auto-reset-hours-value'), '72 小时')
  assert.equal(q(c, 'auto-reset-hours').dataset.disabled, 'false')
})

test('a failed save restores the last server-confirmed value, says so and allows retry', async t => {
  const c = await render(t, { autoConsumeResetCredit: true, autoResetWeeklyRemainingPercent: 1, autoResetMinHoursUntilWeeklyReset: 48 })
  failNext = true
  await key(c, 'auto-reset-weekly', 'ArrowRight')
  assert.equal(text(c, 'auto-reset-weekly-value'), '1%')
  assert.match(text(c, 'auto-reset-rules'), /周额度剩余 ≤ 1%。/)
  assert.match(text(c, 'auto-reset-status'), /保存失败，设置未生效/)
  assert.equal(server.autoResetWeeklyRemainingPercent, 1)
  const retry = q(c, 'auto-reset-status').querySelector('button')
  await act(async () => { retry.click() }); await act(async () => {})
  assert.equal(server.autoResetWeeklyRemainingPercent, 2)
  assert.equal(text(c, 'auto-reset-weekly-value'), '2%')
  assert.doesNotMatch(text(c, 'auto-reset-status'), /保存失败/)
})

test('rapid changes while a save is pending end with the newest value on the server', async t => {
  const c = await render(t, { autoConsumeResetCredit: true, autoResetWeeklyRemainingPercent: 1, autoResetMinHoursUntilWeeklyReset: 48 })
  let open; holdNext = new Promise((r) => { open = r })
  await key(c, 'auto-reset-weekly', 'ArrowRight')
  assert.match(text(c, 'auto-reset-status'), /保存中/)
  await key(c, 'auto-reset-weekly', 'ArrowRight'); await key(c, 'auto-reset-weekly', 'ArrowRight')
  assert.equal(text(c, 'auto-reset-weekly-value'), '4%')
  await act(async () => { open() }); await act(async () => {}); await act(async () => {})
  assert.equal(server.autoResetWeeklyRemainingPercent, 4)
  assert.deepEqual(patches().map((b) => b.autoResetWeeklyRemainingPercent), [2, 4])
  assert.equal(text(c, 'auto-reset-weekly-value'), '4%')
  assert.equal(text(c, 'auto-reset-status'), '')
})

test('other preferences in the response are left untouched', async t => {
  await render(t, { autoConsumeResetCredit: true, autoResume: false, enterMode: 'steer', committeeMaxRounds: 20 })
  const c = document.body.lastElementChild
  await key(c, 'auto-reset-hours', 'ArrowRight')
  assert.deepEqual(patches(), [{ autoResetMinHoursUntilWeeklyReset: 49 }])
  assert.deepEqual([server.autoResume, server.enterMode, server.committeeMaxRounds], [false, 'steer', 20])
})

// ---------- A-7/A-8 方案一：执行身份限制提示 ----------
test('restriction field is read-only info; old servers without it are unrestricted', () => {
  assert.equal(model.autoConsumeRestriction({ autoConsumeRestriction: 'execution_identity_unverified' }), 'execution_identity_unverified')
  for (const raw of [{}, null, { autoConsumeRestriction: null }, { autoConsumeRestriction: '' }, { autoConsumeRestriction: 1 }]) {
    assert.equal(model.autoConsumeRestriction(raw), null)
  }
  assert.deepEqual(model.patchBody({ enabled: true }), { autoConsumeResetCredit: true }, 'never sent back to the server')
})

test('restricted server: clear notice, switch still saves, footer never promises automatic use', async (t) => {
  const c = await render(t, { autoConsumeResetCredit: false, autoResetWeeklyRemainingPercent: 1, autoResetMinHoursUntilWeeklyReset: 48, autoConsumeRestriction: 'execution_identity_unverified' })
  const notice = q(c, 'auto-reset-restriction')
  assert.ok(notice, 'restriction notice is shown')
  assert.match(notice.textContent, /不会自动扣卡/)
  await act(async () => { q(c, 'auto-reset-switch').click() })
  await act(async () => {})
  assert.deepEqual(patches(), [{ autoConsumeResetCredit: true }])
  assert.equal(server.autoConsumeResetCredit, true)
  assert.ok(q(c, 'auto-reset-restriction'), 'notice stays after enabling')
  assert.equal(text(c, 'auto-reset-rules-footer'), messages.dashboard.accountUsage.resetCredits.autoRules.rulesFooterRestricted)
})

test('unrestricted server shows no notice and the original footer', async (t) => {
  const c = await render(t, { autoConsumeResetCredit: true, autoResetWeeklyRemainingPercent: 1, autoResetMinHoursUntilWeeklyReset: 48 })
  assert.equal(q(c, 'auto-reset-restriction'), null)
  assert.equal(text(c, 'auto-reset-rules-footer'), messages.dashboard.accountUsage.resetCredits.autoRules.rulesFooterOn)
})

test('verified execution policy can be armed before a task starts', async (t) => {
  const c = await render(t, { autoConsumeResetCredit: true, autoResetWeeklyRemainingPercent: 1,
    autoResetMinHoursUntilWeeklyReset: 48, autoConsumeMode: 'linux-file-turn-v1',
    autoConsumeRestriction: 'execution_identity_unverified' })
  assert.equal(q(c, 'auto-reset-restriction'), null)
  assert.equal(text(c, 'auto-reset-rules-footer'), messages.dashboard.accountUsage.resetCredits.autoRules.rulesFooterOn)
})

test('weekly preview uses exact remaining and reset time, rejecting stale and expired observations', () => {
  const cfg = { enabled:true, weekly:5, hours:48 }
  const sample = { remaining:5, untilReset:48*3600000, stale:false }
  assert.equal(model.matchesWeeklyThresholds(sample, cfg), true)
  assert.equal(model.matchesWeeklyThresholds(sample, {...cfg,weekly:4}), false)
  assert.equal(model.matchesWeeklyThresholds(sample, {...cfg,hours:49}), false)
  assert.equal(model.matchesWeeklyThresholds({...sample,remaining:5.01}, cfg), false)
  assert.equal(model.matchesWeeklyThresholds({...sample,untilReset:sample.untilReset-1}, cfg), false)
  assert.equal(model.matchesWeeklyThresholds({...sample,untilReset:0}, {...cfg,hours:0}), null)
  assert.equal(model.matchesWeeklyThresholds({...sample,stale:true}, cfg), null)
})

test('changing each real slider changes the preview and saved thresholds', async t => {
  const c = await render(t, { autoConsumeResetCredit:true, autoResetWeeklyRemainingPercent:4,
    autoResetMinHoursUntilWeeklyReset:49 }, [{label:"remote", remaining:5, untilReset:48*3600000, stale:false}])
  assert.match(text(c, 'auto-reset-preview'), /未同时满足两个阈值/)
  await key(c, 'auto-reset-weekly', 'ArrowRight')
  assert.equal(server.autoResetWeeklyRemainingPercent,5)
  assert.match(text(c, 'auto-reset-preview'), /未同时满足两个阈值/)
  await key(c, 'auto-reset-hours', 'ArrowLeft')
  assert.equal(server.autoResetMinHoursUntilWeeklyReset,48)
  assert.match(text(c, 'auto-reset-preview'), /已满足两个阈值/)
})
