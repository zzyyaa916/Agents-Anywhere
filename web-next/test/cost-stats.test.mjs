import assert from 'node:assert/strict'
import test from 'node:test'
import {registerHooks} from 'node:module'
import {JSDOM} from 'jsdom'
import {registerSource} from './helpers/onboarding-source.mjs'
const dom=new JSDOM('<html><body></body></html>',{url:'https://test.example/'})
for(const n of ['window','document','navigator','HTMLElement','Element','Node'])Object.defineProperty(globalThis,n,{configurable:true,value:dom.window[n]})
globalThis.IS_REACT_ACT_ENVIRONMENT=true
const {createElement:h,act}=await import('react'),{createRoot}=await import('react-dom/client')
const data={currency:'USD',totals:{units:0,tokens:0,cost:'0',unpricedTokens:0},byDay:[],byAI:[],byProject:[],categories:[]}
const source=registerSource(),hook=registerHooks({load(url,ctx,next){if(url.endsWith('/components/auth/auth-context.tsx'))return{format:'module',shortCircuit:true,source:'export const useAuth=()=>({session:{accessToken:"test"}})'};if(url.endsWith('/lib/api/index.ts'))return{format:'module',shortCircuit:true,source:'export const apiClient={get:async p=>p.startsWith("/cost-stats")?globalThis.costTestData:{balances:[]}}'};return next(url,ctx)}})
globalThis.costTestData=data
const {CostSummary,UsagePages,costCsv}=await import('../src/components/usage-pages.tsx')
hook.deregister();source.deregister()
async function mount(t,component){const node=document.createElement('div');document.body.append(node);const root=createRoot(node);t.after(async()=>{await act(async()=>root.unmount());node.remove()});await act(async()=>root.render(component));return node}
test('second usage page is empty safely and first page remains visible',async t=>{
 const node=await mount(t,h(UsagePages,{},h('p',{},'existing quotas')))
 assert.match(node.textContent,/existing quotas/);assert.match(node.textContent,/暂无消耗记录/);assert.match(node.textContent,/DeepSeek Harness 余额/)
 assert.equal(node.querySelectorAll('nav button').length,2)
 await act(async()=>node.querySelectorAll('nav button')[1].click());assert.equal(node.querySelectorAll('nav button')[1].getAttribute('aria-current'),'page')
})
test('unpriced tokens are unknown and review is separate',async t=>{
 const node=await mount(t,h(CostSummary,{data:{...data,totals:{units:1,tokens:10,cost:null,unpricedTokens:10},categories:[{key:'review',tokens:10,cost:null,unpricedTokens:10}]}}))
 assert.match(node.textContent,/价格未配置/);assert.match(node.textContent,/审核闭环/);assert.match(node.textContent,/未定价 Token：10/)
})
test('CSV protects project labels from formula injection',()=>{
 const text=costCsv({...data,byProject:[{key:'=1+1',tokens:10,cost:'0.1',unpricedTokens:0}]})
 assert.match(text,/'=1\+1/);assert.match(text,/estimated_cost/)
})

test('first load and a new range show loading; only rejection shows unavailable',async t=>{
 let resolveFirst
 globalThis.costTestData=new Promise(resolve=>{resolveFirst=resolve})
 const node=await mount(t,h(UsagePages,{},h('p',{},'quotas')))
 assert.match(node.textContent,/加载中/)
 assert.doesNotMatch(node.textContent,/统计暂不可用/)
 await act(async()=>resolveFirst(data))
 assert.match(node.textContent,/暂无消耗记录/)
 let rejectNext
 globalThis.costTestData=new Promise((resolve,reject)=>{rejectNext=reject})
 const range=node.querySelector('select')
 await act(async()=>{range.value='today';range.dispatchEvent(new window.Event('change',{bubbles:true}))})
 assert.match(node.textContent,/加载中/)
 assert.doesNotMatch(node.textContent,/统计暂不可用/)
 await act(async()=>rejectNext(new Error('request failed')))
 assert.match(node.textContent,/统计暂不可用/)
 assert.doesNotMatch(node.textContent,/加载中/)
 globalThis.costTestData=data
})

test('three separate AI rows keep their unpriced tokens in CSV',()=>{
 const byAI=['codex','claude','dsh'].map((key,i)=>({key,tokens:i+1,cost:null,unpricedTokens:i+1}))
 const csv=costCsv({...data,byAI})
 for(const row of byAI)assert.ok(csv.includes('"byAI","'+row.key+'","'+row.tokens+'","","USD","'+row.tokens+'"'))
})
