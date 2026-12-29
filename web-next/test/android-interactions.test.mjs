import test from "node:test"
import assert from "node:assert/strict"
import { JSDOM } from "jsdom"
import { registerSource } from "./helpers/onboarding-source.mjs"

const source = registerSource()
const { handleBack } = await import("../src/components/android-interactions.tsx")
source.deregister()

function screen(t, html) {
  const { window } = new JSDOM(html)
  globalThis.document = window.document
  t.after(() => { delete globalThis.document; window.close() })
  const taps = []
  for (const element of document.querySelectorAll("*")) {
    element.getClientRects = () => element.hidden ? [] : [{}]
  }
  for (const button of document.querySelectorAll("button")) {
    button.onclick = () => taps.push(button.id)
  }
  return taps
}

test("Android Back ignores inactive and hidden dialogs and returns from chat", t => {
  const taps = screen(t, '<div role="dialog" aria-hidden="true" inert></div><div role="dialog" hidden></div><button id="back" data-slot="session-back"></button>')
  assert.equal(handleBack(), true)
  assert.deepEqual(taps, ["back"])
})

test("Android Back closes the active confirmation without touching submit or navigating", t => {
  const taps = screen(t, '<button id="back" data-slot="session-back"></button><div role="dialog"><button data-slot="session-dialog-cancel" id="cancel"></button><button id="delete"></button></div>')
  assert.equal(handleBack(), true)
  assert.deepEqual(taps, ["cancel"])
})

test("Android Back goes to the previous creation step and never submits a task", t => {
  const taps = screen(t, '<div data-slot="creation-actions"><button id="previous"></button><button id="send"></button></div>')
  assert.equal(handleBack(), true)
  document.getElementById("previous").disabled = true
  assert.equal(handleBack(), false)
  assert.deepEqual(taps, ["previous"])
})
