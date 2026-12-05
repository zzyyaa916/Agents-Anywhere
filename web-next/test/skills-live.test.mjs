import assert from 'node:assert/strict'
import test from 'node:test'
import { registerHooks } from 'node:module'
import { JSDOM } from 'jsdom'
import { registerSource } from './helpers/onboarding-source.mjs'
const dom = new JSDOM('<!doctype html><body></body>', { url: 'https://test.invalid/' })
for (const key of ['window','document','HTMLElement','CustomEvent','Event','StorageEvent']) Object.defineProperty(globalThis,key,{configurable:true,value:dom.window[key]})
globalThis.IS_REACT_ACT_ENVIRONMENT = true
const { createElement: h, act } = await import('react')
const { createRoot } = await import('react-dom/client')
const source = registerSource()
let items, requests, failure
const hook = registerHooks({ load(url,context,next) {
 if (url.endsWith('/lib/api/index.ts')) return { format:'module',shortCircuit:true,source:'export const apiClient={get:()=>globalThis.skillLiveRead()}' }
 return next(url,context)
}})
globalThis.skillLiveRead = async () => { requests++; if (failure) throw Error('offline'); return { skills: structuredClone(items) } }
const { useInstalledSkills } = await import('../src/features/skills/use-installed-skills.ts')
const { publishSkillChange } = await import('../src/features/skills/changes.ts')
hook.deregister();source.deregister()
const skill = (name,isDefault=false) => ({ name,isDefault,useCount:1 })
function List() { const rows=useInstalledSkills('token','device','codex');return h('p',{},rows.map(x=>x.name+(x.isDefault?':default':'')).join(',')) }
async function render(t) {
 items=[skill('pdf',true),skill('review')];requests=0;failure=false
 const container=document.createElement('div');document.body.append(container);const root=createRoot(container)
 await act(async()=>root.render(h(List)))
 t.after(async()=>{await act(async()=>root.unmount());container.remove()})
 return container
}
test('deletion updates slash/common/default sources immediately and crosses runtime scope',async t=>{
 const container=await render(t);assert.match(container.textContent,/pdf:default/)
 items=[skill('review')]
 await act(async()=>publishSkillChange({ connectorId:'device',runtimeId:null,name:'pdf',action:'deleted' }))
 assert.equal(container.textContent,'review');assert.equal(requests,2)
})
test('another device never invalidates the current skill inventory',async t=>{
 const container=await render(t)
 await act(async()=>publishSkillChange({connectorId:'other',name:'pdf',action:'deleted'}))
 assert.match(container.textContent,/pdf:default/);assert.equal(requests,1)
})
test('dashboard invalidation rereads changed defaults and transient failures keep valid data',async t=>{
 const container=await render(t)
 items=[skill('pdf',false),skill('review')]
 await act(async()=>publishSkillChange({}))
 assert.equal(container.textContent,'pdf,review')
 failure=true
 await act(async()=>publishSkillChange({}))
 assert.equal(container.textContent,'pdf,review')
})
test('another tab storage event refreshes the mounted list',async t=>{
 const container=await render(t);items=[]
 await act(async()=>window.dispatchEvent(new StorageEvent('storage',{key:'aa.skills.changed',newValue:JSON.stringify({connectorId:'device',runtimeId:null,name:'pdf',action:'deleted'})})))
 assert.equal(container.textContent,'')
})
