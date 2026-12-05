import assert from 'node:assert/strict'
import test from 'node:test'
import { registerHooks } from 'node:module'
import { JSDOM } from 'jsdom'
import { registerSource } from './helpers/onboarding-source.mjs'
const dom=new JSDOM('<!doctype html><body></body>',{url:'https://test.invalid/'})
for(const key of ['window','document','Event']) Object.defineProperty(globalThis,key,{configurable:true,value:dom.window[key]})
globalThis.IS_REACT_ACT_ENVIRONMENT=true
const {createElement:h,act}=await import('react')
const {createRoot}=await import('react-dom/client')
const source=registerSource()
const hook=registerHooks({load(url,context,next){
 if(url.endsWith('/lib/api/index.ts')) return {format:'module',shortCircuit:true,source:'export const apiClient={get:()=>globalThis.preferenceRead(),patch:async()=>({enterMode:"steer"})}'}
 return next(url,context)
}})
const {useAiPreferences}=await import('../src/features/ai-preferences.ts')
hook.deregister();source.deregister()
test('an older preference read cannot overwrite a completed save',async t=>{
 const reads=[];globalThis.preferenceRead=()=>new Promise(resolve=>reads.push(resolve))
 let state
 function Host(){state=useAiPreferences('token');return h('p',{},state.preferences.enterMode)}
 const container=document.createElement('div');document.body.append(container);const root=createRoot(container)
 t.after(async()=>{await act(async()=>root.unmount());container.remove();delete globalThis.preferenceRead})
 await act(async()=>root.render(h(Host)))
 await act(async()=>reads[0]({enterMode:'queue'}))
 await act(async()=>window.dispatchEvent(new Event('aa:ai-preferences')))
 await act(async()=>state.save({enterMode:'steer'}))
 assert.equal(container.textContent,'steer')
 await act(async()=>reads[1]({enterMode:'queue'}))
 assert.equal(container.textContent,'steer')
 await act(async()=>reads[2]({enterMode:'steer'}))
 assert.equal(container.textContent,'steer')
 assert.equal(state.busy,false)
})
