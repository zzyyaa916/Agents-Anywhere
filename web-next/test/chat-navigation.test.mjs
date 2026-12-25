import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import { JSDOM } from 'jsdom'
import { registerSource } from './helpers/onboarding-source.mjs'

const dom = new JSDOM('<!doctype html><html><body></body></html>', { url: 'https://test.example/', pretendToBeVisual: true })
for (const name of ['window', 'document', 'navigator', 'HTMLElement', 'HTMLInputElement', 'HTMLButtonElement', 'Element', 'Node', 'NodeFilter', 'CustomEvent', 'MutationObserver', 'getComputedStyle', 'requestAnimationFrame', 'cancelAnimationFrame']) {
  Object.defineProperty(globalThis, name, { configurable: true, value: dom.window[name] })
}
globalThis.IS_REACT_ACT_ENVIRONMENT = true
const { createElement: h, act } = await import('react')
const { createRoot } = await import('react-dom/client')
const { NextIntlClientProvider } = await import('next-intl')
const source = registerSource()
const workspaceHook = registerHooks({ load(url, context, next) {
  if (url.endsWith('/components/workspace-context.tsx')) return { format: 'module', shortCircuit: true, source: 'export const useWorkspace = () => globalThis.navWorkspace' }
  if (url.endsWith('/components/auth/auth-context.tsx')) return { format: 'module', shortCircuit: true, source: 'export const useAuth = () => ({ session: null })' }
  return next(url, context)
}})
const { AppNav } = await import('../src/components/app-nav.tsx')
const { MobileNav } = await import('../src/components/mobile-nav.tsx')
workspaceHook.deregister()
source.deregister()
const messages = JSON.parse(readFileSync(new URL('../messages/zh-CN.json', import.meta.url), 'utf8'))

for (const Nav of [AppNav, MobileNav]) {
  test(Nav.name + ' opens home even with a stuck first session', async () => {
    const routes = []
    globalThis.navWorkspace = {
      page: 'session', sessions: [{ id: 'stuck', status: 'running' }],
      navigate: page => routes.push(page), openSession: id => routes.push(id),
    }
    const root = createRoot(document.body)
    try {
      await act(async () => root.render(h(NextIntlClientProvider, { locale: 'zh-CN', messages, timeZone: 'UTC' }, h(Nav))))
      const chat = [...document.querySelectorAll('button')].find(b => b.textContent.includes(messages.nav.chat))
      assert.ok(chat)
      await act(async () => chat.click())
      assert.deepEqual(routes, ['home'])
    } finally {
      await act(async () => root.unmount())
    }
  })
}
