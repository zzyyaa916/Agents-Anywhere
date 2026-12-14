import assert from 'node:assert/strict'
import test from 'node:test'
import {readFileSync} from 'node:fs'
import {registerHooks} from 'node:module'
import {JSDOM} from 'jsdom'
import {registerSource} from './helpers/onboarding-source.mjs'
const dom=new JSDOM('<!doctype html><body></body>',{url:'https://test.invalid/',pretendToBeVisual:true})
for(const key of ['window','document','navigator','HTMLElement','Element','Node','Event','MutationObserver','getComputedStyle','CustomEvent']) Object.defineProperty(globalThis,key,{configurable:true,value:dom.window[key]})
globalThis.IS_REACT_ACT_ENVIRONMENT=true
const {createElement:h,act}=await import('react')
const {createRoot}=await import('react-dom/client')
const {NextIntlClientProvider}=await import('next-intl')
const source=registerSource()
const hook=registerHooks({load(url,context,next){
 if(url.endsWith('/components/workspace-context.tsx')) return {format:'module',shortCircuit:true,source:'export const useWorkspace=()=>globalThis.defaultAiWorkspace'}
 if(url.endsWith('/components/auth/auth-context.tsx')) return {format:'module',shortCircuit:true,source:'export const useAuth=()=>({session:{accessToken:"test"}})'}
 if(url.endsWith('/lib/api/index.ts')) return {format:'module',shortCircuit:true,source:'export const apiClient={get:()=>globalThis.defaultAiRead()}; export const apiPath=path=>path; export class ApiError extends Error {}'}
 return next(url,context)
}})
const {NewSessionPage}=await import('../src/components/pages/new-session-page.tsx')
const {dashboardApi}=await import('../src/features/dashboard/api.ts')
hook.deregister();source.deregister()
const messages=JSON.parse(readFileSync(new URL('../messages/zh-CN.json',import.meta.url),'utf8'))
async function mount(t,fromTeam=false){
 let resolve
 globalThis.defaultAiRead=()=>new Promise(done=>{resolve=done})
 const runtimes=['codex','claude'].map(runtimeType=>({connectorId:'device',runtimeId:runtimeType,runtimeType,present:true,displayName:runtimeType}))
 globalThis.defaultAiWorkspace={connectors:[{id:'device',status:'online'}],projects:[],runtimes}
 t.mock.method(dashboardApi,'getConnectorRuntimes',async()=>({runtimes}))
 t.mock.method(dashboardApi,'getConnectorRuntimeModelCatalog',async()=>({catalog:{models:[]}}))
 const host=document.createElement('div');document.body.append(host);const root=createRoot(host)
 t.after(async()=>{await act(async()=>root.unmount());host.remove();delete globalThis.defaultAiRead;delete globalThis.defaultAiWorkspace})
 await act(async()=>root.render(h(NextIntlClientProvider,{locale:'zh-CN',messages,timeZone:'Asia/Shanghai'},h(NewSessionPage,{fromTeam}))))
 return {host,load:async()=>act(async()=>resolve({defaultRuntime:'codex'})),selected:()=>[...host.querySelectorAll('[data-slot="new-session-ai"][aria-pressed="true"]')].map(x=>x.dataset.ai)}
}
test('the global AI default preselects the new multi-select page',async t=>{
 const view=await mount(t);assert.deepEqual(view.selected(),[])
 await view.load();assert.deepEqual(view.selected(),['codex'])
})
test('a late preference never replaces a manual selection or a deliberate deselection',async t=>{
 const view=await mount(t)
 const claude=view.host.querySelector('[data-ai="claude"]')
 await act(async()=>claude.click());await act(async()=>claude.click())
 await view.load();assert.deepEqual(view.selected(),[])
})
test('discussion entry retains DSH all-members selection instead of the single default',async t=>{
 const view=await mount(t,true);await view.load();assert.deepEqual(view.selected(),['codex','claude'])
})

const sample = (runtime, id=runtime) => ({catalog:{runtime,models:[{id,displayName:id,selectionId:'sel-'+id,reasoningItems:[],metadata:{}}]}})
test('replacement catalog wins even if the cancelled request completes last',async t=>{
 const view=await mount(t)
 const pending=[]
 dashboardApi.getConnectorRuntimeModelCatalog.mock.mockImplementation((_,device,runtime,signal)=>new Promise(resolve=>pending.push({resolve,signal,runtime})))
 const toggle=ai=>act(async()=>view.host.querySelector('[data-slot="new-session-ai"][data-ai="'+ai+'"]').click())
 await toggle('codex');await toggle('codex');await toggle('claude')
 assert.ok(pending[0].signal.aborted)
 await act(async()=>pending.at(-1).resolve(sample('claude','new-model')))
 await act(async()=>pending[0].resolve(sample('codex','stale')))
 assert.equal(view.host.querySelector('select').value,'new-model')
 assert.doesNotMatch(view.host.textContent,/stale|读取模型…/)
})
test('empty, disabled, wrong provider, offline and timeout recover through refresh',async t=>{
 const view=await mount(t)
 const disabled=sample('codex');disabled.catalog.models[0].enabled=false
 const answers=[{catalog:{models:[]}},disabled,sample('claude'),Error('offline'),Error('timeout'),sample('codex','recovered')]
 dashboardApi.getConnectorRuntimeModelCatalog.mock.mockImplementation(async()=>{
   const answer=answers.shift()
   if(answer instanceof Error)throw answer
   return answer
 })
 await view.load()
 for(let i=0;i<5;i++){
   assert.equal(view.host.querySelector('select').disabled,true)
   assert.doesNotMatch(view.host.textContent,/读取模型…/)
   await act(async()=>[...view.host.querySelectorAll('button')].find(b=>b.textContent==='刷新模型').click())
 }
 assert.equal(view.host.querySelector('select').value,'recovered')
})
