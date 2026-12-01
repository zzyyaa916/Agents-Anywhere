import assert from 'node:assert/strict'
import test from 'node:test'
import { registerHooks } from 'node:module'
import { JSDOM } from 'jsdom'
import { registerSource } from './helpers/onboarding-source.mjs'
const dom = new JSDOM('<!doctype html><html><body></body></html>', { url: 'https://test.example/' })
for (const name of ['window', 'document', 'navigator', 'HTMLElement', 'Element', 'Node']) Object.defineProperty(globalThis, name, { configurable: true, value: dom.window[name] })
globalThis.IS_REACT_ACT_ENVIRONMENT = true
const { createElement: h, act } = await import('react')
const { createRoot } = await import('react-dom/client')
const source = registerSource()
const calls = []
let interrupted = false
let quota = { state: 'limited', resetsAt: null }
globalThis.quotaRequest = async (method, path) => { calls.push([method, path]); if (path.endsWith("/runtime/interrupt")) { interrupted = true; quota = { state: "stopped", resetsAt: null }; return { ok: true } } return { quotaLimit: quota } }
const hook = registerHooks({ load(url, context, next) {
  if (url.endsWith('/components/account-usage.tsx')) return { format: 'module', shortCircuit: true, source: 'export const localTime=value=>new Date(value).toLocaleTimeString()' }
  if (url.endsWith('/lib/api/index.ts')) return { format: 'module', shortCircuit: true, source: 'export const apiClient={get:p=>globalThis.quotaRequest("GET",p),post:p=>globalThis.quotaRequest("POST",p)}' }
  return next(url, context)
}})
const { SessionQuotaNotice } = await import('../src/components/session-quota.tsx')
hook.deregister(); source.deregister()

test('unknown quota deadline can be checked on the same session and ready state dismisses the wait without requiring manual continuation', async () => {
  const container = document.createElement('div'); document.body.append(container)
  const root = createRoot(container)
  let recoveries = 0
  await act(async () => root.render(h(SessionQuotaNotice, {token:'synthetic-app-token',sessionId:'original',onReady:()=>recoveries++})))
  assert.match(container.textContent, /恢复时间未知/)
  assert.deepEqual(calls, [['GET','/sessions/original/quota']])
  quota = { state:'ready', resetsAt:'2030-01-01T00:00:00Z' }
  await act(async () => container.querySelector('button').click())
  assert.deepEqual(calls.at(-1), ['POST','/sessions/original/quota/recheck'])
  assert.equal(container.textContent, "")
  assert.equal(recoveries, 1)
  assert.equal(container.querySelector('button'), null)
  assert.ok(calls.every(([,path])=>!path.includes('messages') && !path.includes('create')))
  await act(async () => root.unmount()); container.remove()
})


test('unknown deadline offers explicit stop and refreshes the original chat without sending a model task', async () => {
  calls.length = 0
  quota = { state: 'limited', resetsAt: null }
  const container = document.createElement('div'); document.body.append(container)
  const root = createRoot(container)
  let recoveries = 0
  await act(async () => root.render(h(SessionQuotaNotice, { token: 'test', sessionId: 'same/id', onReady: () => recoveries++ })))
  const stop = [...container.querySelectorAll('button')].find(button => button.textContent === '结束等待')
  assert.ok(stop)
  await act(async () => stop.click())
  assert.equal(interrupted, true)
  assert.equal(container.textContent, '')
  assert.equal(recoveries, 1)
  assert.deepEqual(calls, [['GET', '/sessions/same%2Fid/quota'], ['POST', '/sessions/same%2Fid/runtime/interrupt'], ['GET', '/sessions/same%2Fid/quota']])
  await act(async () => root.unmount()); container.remove()
})

test('first ready snapshot also refreshes capabilities; identical polling does not refresh repeatedly', async () => {
  quota = { state: 'ready', resetsAt: null }
  const container = document.createElement('div'); document.body.append(container)
  const root = createRoot(container)
  let recoveries = 0
  await act(async () => root.render(h(SessionQuotaNotice, { token: 'test', sessionId: 'already-ready', onReady: () => recoveries++ })))
  assert.equal(recoveries, 1)
  await act(async () => root.render(h(SessionQuotaNotice, { token: 'test', sessionId: 'already-ready', onReady: () => recoveries++ })))
  assert.equal(recoveries, 1)
  await act(async () => root.unmount()); container.remove()
})


test('deadline polling refreshes send capabilities once when waiting becomes ready', async (t) => {
  t.mock.timers.enable({ apis: ['setInterval'] })
  quota = { state: 'limited', resetsAt: '2030-01-01T00:00:00Z' }
  const container = document.createElement('div'); document.body.append(container)
  const root = createRoot(container)
  let recoveries = 0
  await act(async () => root.render(h(SessionQuotaNotice, { token: 'test', sessionId: 'timer', onReady: () => recoveries++ })))
  assert.equal(recoveries, 0)
  quota = { state: 'ready', resetsAt: '2030-01-01T00:00:00Z' }
  await act(async () => t.mock.timers.tick(15_000))
  assert.equal(recoveries, 1)
  quota = { ...quota }
  await act(async () => t.mock.timers.tick(15_000))
  assert.equal(recoveries, 1)
  await act(async () => root.unmount()); container.remove()
})


test('ready without native identity hides the wait without creating another session', async () => {
  quota={state:'ready',resetsAt:null};calls.length=0
  const container=document.createElement('div');document.body.append(container);const root=createRoot(container);let recovered=0
  await act(async()=>root.render(h(SessionQuotaNotice,{token:'test',sessionId:'missing-native-id',onReady:()=>recovered++})))
  assert.equal(container.textContent,'');assert.equal(recovered,1)
  assert.ok(calls.every(([method])=>method==='GET'))
  await act(async()=>root.unmount());container.remove()
})


test('automatic polls preserve future/unknown/invalid limits and dismiss only Server ready', async (t) => {
  t.mock.timers.enable({ apis: ['setInterval'] })
  const container = document.createElement('div'); document.body.append(container)
  const root = createRoot(container)
  let allowed = false
  let recoveries = 0
  quota = { state: 'limited', resetsAt: '2099-01-01T00:00:00Z' }
  await act(async () => root.render(h(SessionQuotaNotice, {token:'test',sessionId:'automatic',onReady:()=>{ recoveries++; allowed=true }})))
  for (const reset of [null, 'bad', '2000-01-01T00:00:00Z']) {
    quota = {state:'limited',resetsAt:reset}
    await act(async () => t.mock.timers.tick(15_000))
    assert.match(container.textContent, /因限额中断/)
    assert.equal(allowed,false)
  }
  quota = {state:'ready',resetsAt:'2000-01-01T00:00:00Z'}
  await act(async () => t.mock.timers.tick(15_000))
  assert.equal(container.textContent,'')
  assert.equal(allowed,true)
  assert.equal(recoveries,1)
  await act(async () => root.unmount()); container.remove()
})

test('failed automatic snapshot refresh is retried on the next poll', async (t) => {
  t.mock.timers.enable({ apis: ['setInterval'] })
  const container=document.createElement('div');document.body.append(container)
  const root=createRoot(container);let attempts=0
  quota={state:'ready',resetsAt:null}
  await act(async()=>root.render(h(SessionQuotaNotice,{token:'test',sessionId:'retry',onReady:async()=>++attempts>1})))
  assert.equal(attempts,1)
  quota={...quota}
  await act(async()=>t.mock.timers.tick(15_000))
  assert.equal(attempts,2)
  quota={...quota}
  await act(async()=>t.mock.timers.tick(15_000))
  assert.equal(attempts,2)
  await act(async()=>root.unmount());container.remove()
})
