import assert from 'node:assert/strict'
import test from 'node:test'
import { execFileSync } from 'node:child_process'
import ts from 'typescript'
import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import { JSDOM } from 'jsdom'
import { registerSource } from './helpers/onboarding-source.mjs'

const dom = new JSDOM('<html><body></body></html>', { url: 'https://test.invalid' })
for (const name of ['window', 'document', 'navigator', 'HTMLElement', 'Element', 'Node', 'MutationObserver', 'Event', 'CustomEvent', 'getComputedStyle', 'HTMLFormElement', 'HTMLInputElement', 'HTMLButtonElement']) {
  Object.defineProperty(globalThis, name, { configurable: true, value: dom.window[name] })
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true
const { createElement: h, act } = await import('react')
const { createRoot } = await import('react-dom/client')
const deferred = () => { let resolve, reject; const promise = new Promise((a, b) => { resolve = a; reject = b }); return { promise, resolve, reject } }
let sliders, calls, saved
const raw = (weekly = 1, hours = 48) => ({ autoConsumeResetCredit: true, autoResetWeeklyRemainingPercent: weekly, autoResetMinHoursUntilWeeklyReset: hours })
globalThis.draftSlider = (props) => {
  sliders.set(props.max, props)
  return h('input', { type: 'range', min: props.min, max: props.max, value: props.value[0], disabled: props.disabled, readOnly: true })
}
globalThis.draftRequest = (method, body, token) => {
  const gate = deferred()
  calls.push({ method, body, token, ...gate })
  return gate.promise
}
const source = registerSource()
const hook = registerHooks({ load(url, context, next) {
  if (process.env.AA_DRAFT_BASELINE && url.endsWith('/components/codex-auto-reset-settings.tsx')) {
    const original = execFileSync('git', ['show', `${process.env.AA_DRAFT_BASELINE}:web-next/src/components/codex-auto-reset-settings.tsx`], { encoding: 'utf8' })
    return { format: 'module', shortCircuit: true, source: ts.transpileModule(original, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX } }).outputText }
  }
  if (url.endsWith('/lib/api/index.ts')) return { format: 'module', shortCircuit: true, source: 'export const apiClient={get:(p,o)=>globalThis.draftRequest("GET",null,o.token),patch:(p,b,o)=>globalThis.draftRequest("PATCH",b,o.token)}' }
  // Unit tests exercise the real component and save queue; controlled Slider callbacks
  // isolate unsent drafts from browser pointer geometry. Real Radix has separate tests.
  if (url.endsWith('/components/ui/slider.tsx')) return { format: 'module', shortCircuit: true, source: 'export const Slider=(p)=>globalThis.draftSlider(p)' }
  return next(url, context)
}})
const { CodexAutoResetSettings } = await import('../src/components/codex-auto-reset-settings.tsx')
const { NextIntlClientProvider } = await import('next-intl')
hook.deregister(); source.deregister()
const messages = JSON.parse(readFileSync(new URL('../messages/zh-CN.json', import.meta.url)))
async function setup(t, { load = true } = {}) {
  sliders = new Map(); calls = []; saved = raw()
  const container = document.createElement('div'); document.body.append(container)
  const root = createRoot(container)
  const render = async (token = 'first', identity = 'account-A') => act(async () => root.render(h(NextIntlClientProvider, { locale: 'zh-CN', messages }, token === null ? null : h(CodexAutoResetSettings, { token, identity }))))
  t.after(async () => { await act(async () => root.unmount()); container.remove() })
  await render()
  if (load) await act(async () => calls[0].resolve(saved))
  return { container, render }
}
const change = async (max, value) => act(async () => sliders.get(max).onValueChange([value]))
const commit = async (max, value) => act(async () => sliders.get(max).onValueCommit([value]))
async function success(call) { saved = { ...saved, ...call.body }; await act(async () => call.resolve(structuredClone(saved))) }
const value = max => sliders.get(max).value[0]

test('late success preserves uncommitted drag; alternating sliders persist the final values in order', async t => {
  await setup(t)
  await change(10, 2); await commit(10, 2)
  for (const next of [3, 4, 8]) await change(10, next)
  await change(120, 0)
  assert.equal(calls.length, 2, 'no request is sent before release')
  await success(calls[1])
  assert.equal(value(10), 8); assert.equal(value(120), 0)
  await commit(10, 8); await commit(120, 0)
  assert.equal(calls.length, 3, 'only one PATCH may be in flight; response reordering is prevented')
  await success(calls[2]); assert.equal(calls.length, 4)
  await success(calls[3])
  assert.deepEqual(saved, raw(8, 0)); assert.equal(value(10), 8); assert.equal(value(120), 0)
})

test('old failed save cannot erase either newer uncommitted draft', async t => {
  await setup(t)
  await change(10, 2); await commit(10, 2)
  await change(10, 0); await change(120, 120)
  await act(async () => calls[1].reject(new Error('synthetic delayed failure')))
  assert.equal(value(10), 0); assert.equal(value(120), 120)
  await commit(10, 0); await commit(120, 120)
  await success(calls[2]); await success(calls[3])
  assert.deepEqual(saved, raw(0, 120))
})

test('failed save without newer draft rolls back and can be retried', async t => {
  const { container } = await setup(t)
  await commit(10, 8)
  await act(async () => calls[1].reject(new Error('synthetic failure')))
  assert.equal(value(10), 1)
  const retry = container.querySelector('[data-slot="auto-reset-status"] button')
  assert.ok(retry)
  await act(async () => retry.click()); await success(calls[2])
  assert.equal(value(10), 8); assert.equal(saved.autoResetWeeklyRemainingPercent, 8)
})

test('switch saves serialize behind dragging; zero values survive disable and enable', async t => {
  const { container } = await setup(t)
  await change(10, 0); await commit(10, 0)
  await change(120, 0); await commit(120, 0)
  await act(async () => container.querySelector('[role="switch"]').click())
  await success(calls[1]); await success(calls[2])
  assert.equal(sliders.get(10).disabled, true)
  assert.deepEqual(saved, { ...raw(0, 0), autoConsumeResetCredit: false })
  await act(async () => container.querySelector('[role="switch"]').click())
  await success(calls[3]); assert.deepEqual(saved, raw(0, 0))
})

test('late GET for an old token cannot replace a newer loaded config and draft', async t => {
  const { render } = await setup(t, { load: false })
  await render('second')
  await act(async () => calls[1].resolve(raw(8, 48)))
  await change(10, 10)
  await act(async () => calls[0].resolve(raw(1, 48)))
  assert.equal(value(10), 10)
  await commit(10, 10); await success(calls[2])
  assert.equal(calls[2].token, 'second'); assert.equal(saved.autoResetWeeklyRemainingPercent, 10)
})


test('a newer draft equal to the failed submitted value is still a newer edit', async t => {
  await setup(t)
  await commit(10, 2)
  await change(10, 3); await change(10, 2)
  await act(async () => calls[1].reject(new Error('old failure')))
  assert.equal(value(10), 2)
  await commit(10, 2); await success(calls[2])
  assert.equal(saved.autoResetWeeklyRemainingPercent, 2)
})

// DSH independent reproduction retained as a permanent regression.
test('review: old-token PATCH response must not overwrite the new account', async t => {
  const { render } = await setup(t)
  await commit(10, 2)
  await render('second')
  await act(async () => calls[2].resolve(raw(8, 72)))
  assert.equal(value(10), 8)
  await success(calls[1])
  assert.equal(value(10), 8, 'new account draft must survive the old PATCH success')
  assert.equal(value(120), 72)
})

test('old PATCH rejection and finally cannot roll back a new draft or end its saving', async t => {
  const { render, container } = await setup(t)
  await commit(10, 2)
  await render('second'); await act(async () => calls[2].resolve(raw(8, 72)))
  await commit(120, 100)
  await act(async () => calls[1].reject(new Error('old account failure')))
  assert.equal(value(10), 8); assert.equal(value(120), 100)
  const status = container.querySelector('[data-slot="auto-reset-status"]')
  assert.match(status.textContent, /保存中/); assert.doesNotMatch(status.textContent, /失败/)
  await success(calls[3]); assert.equal(value(120), 100); assert.equal(status.textContent, '')
})

test('A to B to A creates a new lifecycle even when the token string is reused', async t => {
  const { render } = await setup(t)
  await commit(10, 2)
  await render('second'); await act(async () => calls[2].resolve(raw(8, 72)))
  await render('first'); await act(async () => calls[3].resolve(raw(10, 120)))
  await success(calls[1]); assert.equal(value(10), 10); assert.equal(value(120), 120)
})

test('disposing old queue drops unsent patches and never sends them with new authentication', async t => {
  const { render } = await setup(t)
  await commit(10, 2); await commit(120, 100)
  assert.equal(calls.length, 2)
  await render('second'); await act(async () => calls[2].resolve(raw(8, 72)))
  await success(calls[1])
  assert.equal(calls.length, 3, 'old pending patch must not be dispatched after switching')
  await commit(120, 0)
  assert.equal(calls[3].token, 'second'); assert.deepEqual(calls[3].body, {autoResetMinHoursUntilWeeklyReset:0})
  await act(async () => calls[3].resolve(raw(8, 0))); assert.equal(value(10), 8)
})

test('unsubmitted drag is not shown as a network save', async t => {
  const { container } = await setup(t)
  await change(10, 8); await change(120, 0)
  assert.equal(calls.length, 1)
  assert.doesNotMatch(container.querySelector('[data-slot="auto-reset-status"]').textContent, /保存中/)
  await commit(10, 8)
  assert.match(container.querySelector('[data-slot="auto-reset-status"]').textContent, /保存中/)
  await success(calls[1]); assert.equal(value(120), 0)
})

test('late GET failure from a disposed authentication lifecycle cannot hide current settings', async t => {
  const { render, container } = await setup(t, {load:false})
  await render('second'); await act(async () => calls[1].resolve(raw(8, 72)))
  await act(async () => calls[0].reject(new Error('old GET failure')))
  assert.ok(container.querySelector('[data-slot="auto-reset-settings"]')); assert.equal(container.querySelector('[role="alert"]'), null)
})

for (const transition of ['refresh', 'identity', 'logout']) {
  test(`authentication lifecycle isolates late success and failure after ${transition}`, async t => {
    const { render, container } = await setup(t)
    await commit(10, 2); await commit(120, 100)
    if (transition === 'logout') {
      await render(null)
      await act(async () => calls[1].reject(new Error('after logout')))
      assert.equal(container.textContent, '')
      await render('first')
    } else {
      await render(transition === 'refresh' ? 'refreshed-A' : 'first', transition === 'identity' ? 'account-B' : 'account-A')
      await act(async () => calls[1].resolve(raw(2, 48)))
    }
    assert.equal(calls.length, 3, 'old queued save must remain discarded')
    await act(async () => calls[2].resolve(raw(0, 0)))
    assert.equal(value(10), 0); assert.equal(value(120), 0)
  })
}

for (const outcome of ['resolve', 'reject']) {
  test(`unmount disposes pending queue after in-flight ${outcome}`, async t => {
    const { render, container } = await setup(t)
    await commit(10, 2); await commit(120, 100)
    await render(null)
    await act(async () => calls[1][outcome](outcome === 'resolve' ? raw(2, 48) : new Error('after unmount')))
    assert.equal(calls.length, 2); assert.equal(container.textContent, '')
  })
}

// Final closeout: toggle edits must keep their authentication and merged retry ownership.
test('failed slider save retries the latest queued switch and zero thresholds, then reloads server values', async t => {
  const { container, render } = await setup(t)
  await commit(10, 0)
  await change(120, 0); await commit(120, 0)
  await act(async () => container.querySelector('[role="switch"]').click())
  assert.equal(calls.length, 2, 'toggle must wait behind the in-flight slider PATCH')
  await act(async () => calls[1].reject(new Error('controlled network failure')))
  assert.equal(value(10), 1); assert.equal(value(120), 48)
  await act(async () => container.querySelector('[data-slot="auto-reset-status"] button').click())
  assert.equal(calls[2].token, 'first')
  assert.deepEqual(calls[2].body, {
    autoConsumeResetCredit: false, autoResetWeeklyRemainingPercent: 0, autoResetMinHoursUntilWeeklyReset: 0,
  })
  await success(calls[2])
  assert.deepEqual(saved, { ...raw(0, 0), autoConsumeResetCredit: false })
  await render(null); await render('first')
  await act(async () => calls[3].resolve(structuredClone(saved)))
  assert.equal(value(10), 0); assert.equal(value(120), 0)
  assert.equal(sliders.get(10).disabled, true)
})

test('old account rejection cannot disturb the new account slider and queued switch transaction', async t => {
  const { container, render } = await setup(t)
  await commit(10, 2)
  await render('second', 'account-B'); await act(async () => calls[2].resolve(raw(8, 72)))
  await commit(10, 0)
  await act(async () => container.querySelector('[role="switch"]').click())
  await act(async () => calls[1].reject(new Error('old account delayed network failure')))
  assert.equal(value(10), 0); assert.equal(value(120), 72)
  assert.equal(sliders.get(10).disabled, true)
  assert.doesNotMatch(container.querySelector('[data-slot="auto-reset-status"]').textContent, /失败/)
  await act(async () => calls[3].resolve(raw(0, 72)))
  assert.equal(calls[4].token, 'second')
  assert.deepEqual(calls[4].body, { autoConsumeResetCredit: false })
  await act(async () => calls[4].resolve({ ...raw(0, 72), autoConsumeResetCredit: false }))
  assert.equal(container.querySelector('[data-slot="auto-reset-status"]').textContent, '')
})
