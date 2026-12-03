import assert from 'node:assert/strict'
import test from 'node:test'
import { registerHooks } from 'node:module'
import { JSDOM } from 'jsdom'
import { registerSource } from './helpers/onboarding-source.mjs'
const dom = new JSDOM('<html><body></body></html>', {url:'https://app.example.test/'})
for (const name of ['window','document','navigator','HTMLElement','Element','Node','Event']) Object.defineProperty(globalThis,name,{configurable:true,value:dom.window[name]})
globalThis.IS_REACT_ACT_ENVIRONMENT=true
const {createElement:h,act}=await import('react')
const {createRoot}=await import('react-dom/client')
const source=registerSource()
const stub=registerHooks({resolve(specifier,context,next){
 if(specifier==='@/components/workspace-context') return {url:'data:text/javascript,export function useWorkspace(){return {connectors:[],runtimes:[],openSession(){}}}',shortCircuit:true}
 return next(specifier,context)
}})
const {apiClient}=await import('../src/lib/api/index.ts')
const {CommitteePanel}=await import('../src/components/committee.tsx')
stub.deregister();source.deregister()
test('committee renders signed summary, bounded controls and unknown receipts without dispatch',async t=>{
 const rows=[{id:'c',topic:'Question',members:[{runtimeId:'a',name:'Alice'}],status:'result_unknown',round:2,group:1,maxRounds:2,messages:[{sender:'a',mentions:['b'],content:'signed opinion',round:1,group:1}],summary:{text:'各方观点\nAlice: opinion\n共识\n共同检查\n分歧\n方案不同'},usageLinks:[]}]
 t.mock.method(apiClient,'get',async()=>({committees:rows}))
 const post=t.mock.method(apiClient,'post',async()=>{throw Error('must be manual')})
 const container=document.createElement('div');document.body.append(container);const root=createRoot(container)
 try{
 await act(async()=>root.render(h(CommitteePanel,{token:'user',close(){}})))
 assert.match(container.textContent,/Alice.*→ b/s);assert.match(container.textContent,/共识.*分歧/s)
 assert.match(container.textContent,/执行结果待核查/)
 assert.match(container.textContent,/仅原生 OAuth 成员暂不可参加/)
 const rounds=container.querySelector('input[type=number]');assert.equal(rounds.max,'5');assert.equal(rounds.value,'2')
 assert.match(container.textContent,/发言并授权新轮次组/)
 assert.equal(post.mock.callCount(),0)
 }finally{await act(async()=>root.unmount());container.remove()}
})
