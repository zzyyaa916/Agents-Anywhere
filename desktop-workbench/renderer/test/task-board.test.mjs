import assert from 'node:assert/strict'
import test from 'node:test'
import { registerHooks } from 'node:module'
import { JSDOM } from 'jsdom'
import { registerSource } from './helpers/onboarding-source.mjs'

test('board renders empty columns and opens the session directly', async () => {
  const dom = new JSDOM('<div id="app"></div>')
  globalThis.window = dom.window
  globalThis.document = dom.window.document
  globalThis.IS_REACT_ACT_ENVIRONMENT = true
  const hooks = registerSource()
  let opened
  globalThis.boardWorkspace = {openSession(id) { opened = id }}
  const mock = registerHooks({load(url, ctx, next) {
    if (url.endsWith('/workspace-context.tsx')) return {format:'module', shortCircuit:true, source:'export const useWorkspace = () => globalThis.boardWorkspace'}
    return next(url, ctx)
  }})
  const { TaskBoard } = await import('../src/components/task-board.tsx')
  const { apiClient } = await import('../src/lib/api/index.ts')
  mock.deregister(); hooks.deregister()
  const { act, createElement } = await import('react')
  const { createRoot } = await import('react-dom/client')
  const root = createRoot(document.getElementById('app'))
  const original = apiClient.get
  apiClient.get = async () => ({projects:{}, runtimes:[], columns:[
    {state:'reviewing', label:'审中', sessions:0, groups:0, cards:[]},
    {state:'merge_blocked',label:'合并受阻',sessions:0,groups:1,cards:[]},
    {state:'blocked',label:'受阻',sessions:1,groups:0,cards:[]},
    {state:'idle', label:'空闲', sessions:1, groups:0, cards:[{id:'s', sessionId:'s', kind:'sessions', title:'会话标题', project:'p', runtimes:['r']}]},
  ]})
  try {
    await act(async () => { root.render(createElement(TaskBoard, {token:'test', close() {}})) })
    assert.match(document.querySelector('h2').textContent, /审中（0 会话 · 0 组）/)
    assert.match(document.body.textContent,/合并受阻（0 会话 · 1 组）/)
    assert.match(document.body.textContent,/受阻（1 会话 · 0 组）/)
    const card = document.querySelector('article button')
    await act(() => card.click())
    assert.equal(opened, 's')
  } finally {
    await act(() => root.unmount())
    apiClient.get = original
    dom.window.close()
  }
})
