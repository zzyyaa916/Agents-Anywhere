import assert from 'node:assert/strict'
import test from 'node:test'
import { registerHooks } from 'node:module'
import { JSDOM } from 'jsdom'
import { registerSource } from './helpers/onboarding-source.mjs'
const dom = new JSDOM('<!doctype html><html><body></body></html>', { url: 'https://test.example/', pretendToBeVisual: true })
for (const name of ['window', 'document', 'navigator', 'HTMLElement', 'Element', 'Node', 'NodeFilter', 'MutationObserver', 'CustomEvent', 'Event', 'KeyboardEvent', 'getComputedStyle']) Object.defineProperty(globalThis, name, { configurable: true, value: dom.window[name] })
globalThis.IS_REACT_ACT_ENVIRONMENT = true
const { createElement: h, act } = await import('react')
const { createRoot } = await import('react-dom/client')
let state, calls, archiveFails, requestFails, consent, outcome
const preview = { purpose: 'baseline', token: 'a'.repeat(64), files: [{ path: 'src/a.ts', status: 'A', bytes: 10 }, { path: 'src/b.ts', status: 'M', bytes: 20 }], excluded: ['large.data'] }
globalThis.projectGitRequest = async (method, path, body) => {
  calls.push({ method, path, body })
  if (requestFails && path.endsWith(requestFails)) throw new Error("Git unavailable")
  if (path.endsWith('/preview')) return structuredClone(preview)
  if (path.endsWith('/archive')) {
    if (archiveFails) throw new Error('存档文件已变化，请重新预览并确认')
    state = { ...state, kind: 'repository', managed: true, needsBaseline: false }
    return { commit: 'b'.repeat(40), changed: true }
  }
  return structuredClone(state)
}
const source = registerSource()
const hook = registerHooks({ load(url, context, next) {
  if (url.endsWith('/components/auth/auth-context.tsx')) return { format: 'module', shortCircuit: true, source: 'export const useAuth = () => ({session:{accessToken:"test-token"}})' }
  if (url.endsWith('/lib/api/index.ts')) return { format: 'module', shortCircuit: true, source: 'export const apiClient={get:p=>globalThis.projectGitRequest("GET",p),post:(p,b)=>globalThis.projectGitRequest("POST",p,b)}' }
  return next(url, context)
}})
const { useProjectGitConsent, ProjectGitControls } = await import('../src/components/project-git.tsx')
hook.deregister(); source.deregister()
function Harness() { consent = useProjectGitConsent(); return consent.dialog }
async function render(t, controls = false) {
  state = { kind: 'folder', managed: false, enabled: true, eligible: true, needsBaseline: false, root: '/source', reason: null }
  calls = []; archiveFails = false; requestFails = null; outcome = undefined
  const container = document.createElement('div'); document.body.append(container)
  const root = createRoot(container)
  t.after(async () => { await act(async () => root.unmount()); container.remove() })
  await act(async () => root.render(controls ? h(ProjectGitControls, { projectId: 'project-1' }) : h(Harness)))
  return container
}
async function click(text) {
  const button = [...document.querySelectorAll('button')].find(button => button.textContent === text)
  assert.ok(button, `missing button ${text}`)
  await act(async () => button.click())
}
test('project Git badge reads only and does not initialize on mount', async t => {
  const container = await render(t, true)
  assert.match(container.textContent, /普通文件夹/)
  assert.ok(calls.length && calls.every(call => call.method === 'GET'))
})
test('session baseline shows the full list and never archives before explicit consent', async t => {
  await render(t)
  await act(async () => { void consent.prepare('test-token', 'project-1', true).then(value => { outcome = value }) })
  assert.match(document.body.textContent, /src\/a.ts/)
  assert.match(document.body.textContent, /src\/b.ts/)
  assert.equal(calls.filter(call => call.path.endsWith('/archive')).length, 0)
  assert.equal(outcome, undefined)
  await click('确认清单并存档')
  assert.equal(outcome, false)
  assert.equal(calls.filter(call => call.path.endsWith('/archive')).length, 1)
  assert.deepEqual(calls.find(call => call.path.endsWith('/archive')).body, { purpose: 'baseline', token: preview.token })
})
test('archive failure falls back and does not block single-AI creation', async t => {
  await render(t); archiveFails = true
  await act(async () => { void consent.prepare('test-token', 'project-1', false).then(value => { outcome = value }) })
  await click('确认清单并存档')
  assert.equal(outcome, false)
})
test('skipping baseline leaves ordinary single-AI creation available without writes', async t => {
  await render(t)
  await act(async () => { void consent.prepare('test-token', 'project-1', false).then(value => { outcome = value }) })
  assert.match(document.body.textContent, /敏感文件/)
  await click('跳过存档')
  assert.equal(outcome, false)
  assert.ok(calls.every(call => call.method === 'GET' || call.path.endsWith('/preview')))
})
test('plain multi-agent fallback requires a separate confirmation and existing Git never archives', async t => {
  await render(t); state.enabled = false
  await act(async () => { void consent.prepare('test-token', 'project-1', true).then(value => { outcome = value }) })
  assert.match(document.body.textContent, /无文件隔离/)
  await click('确认继续')
  assert.equal(outcome, true)
  state.kind = 'repository'; state.managed = false; state.enabled = true
  assert.equal(await consent.prepare('test-token', 'project-1', true), false)
  assert.ok(calls.every(call => call.method === 'GET'))
})

test('status and preview failures never prevent single-AI creation', async t => {
  await render(t)
  for (const endpoint of ['/git', '/preview']) {
    requestFails = endpoint
    assert.equal(await consent.prepare('test-token', 'project-1', false), false)
  }
  assert.equal(calls.filter(call => call.path.endsWith('/archive') || call.path.endsWith('/initialize')).length, 0)
})

test('unknown Git state still asks before several AIs share no isolation', async t => {
  await render(t); requestFails = '/git'
  await act(async () => { void consent.prepare('test-token', 'project-1', true).then(value => { outcome = value }) })
  assert.equal(outcome, undefined)
  assert.match(document.body.textContent, /无文件隔离/)
  await click('确认继续')
  assert.equal(outcome, true)
})
