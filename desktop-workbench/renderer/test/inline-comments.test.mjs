import assert from 'node:assert/strict'
import test from 'node:test'
import { readFileSync } from 'node:fs'
import { registerHooks } from 'node:module'
import { JSDOM } from 'jsdom'
import { registerSource } from './helpers/onboarding-source.mjs'
const fixture = JSON.parse(readFileSync(new URL('../../../contracts/inline-comments/1.0/fixture.json', import.meta.url)))
const calls = [], deliveries = new Map()
let failOnce = false, available = true
const mock = {
 get: async () => ({ available, deliveryAvailable:true, reason:available?null:'没有可评论的文本差异', diff:{base:fixture.base,files:available?[{path:fixture.path,patch:fixture.patch,lines:fixture.lines,rows:fixture.rows}]:[]},batches:[] }),
 post: async (path,body) => {
  calls.push({path,body:structuredClone(body)})
  if(path.endsWith('/prepare')) return {feedback:{operationId:body.operationId,source:'inline',content:JSON.stringify(body.comments)},batch:body}
  assert.match(path,/\/sessions\/session-1\/review-feedback$/)
  if(!deliveries.has(body.operationId)) deliveries.set(body.operationId,body)
  if(failOnce){failOnce=false;throw new Error('response lost')}
  return {status:'sent',message:'已投递'}
 }
}
globalThis.inlineTestApi=mock
const reactUrl = import.meta.resolve("react")
registerSource()
registerHooks({resolve(specifier,context,next){
 if(specifier==='@/lib/api') return {url:'inline-test:api',shortCircuit:true}
 if(specifier==='@/components/ui/button') return {url:'inline-test:button',shortCircuit:true}
 return next(specifier,context)
},load(url,context,next){
 if(url==='inline-test:api') return {format:'module',shortCircuit:true,source:'export const apiClient=globalThis.inlineTestApi'}
 if(url==='inline-test:button') return {format:'module',shortCircuit:true,source:`import React from "${reactUrl}"; export function Button({size,variant,...props}){return React.createElement("button",props)}`}
 return next(url,context)
}})
const {sendInlineBatch}=await import('../src/features/inline-comments/api.ts')
test('single and batch retry preserve operation and payload on the shared channel',async()=>{
 for(const count of [1,3]){
  const request={operationId:`operation-${count}`,comments:Array.from({length:count},(_,i)=>({id:`comment-${i}`,anchor:fixture.lines[0],body:'改这里'}))}
  failOnce=true
  await assert.rejects(sendInlineBatch('token','session-1',request),/response lost/)
  await sendInlineBatch('token','session-1',request)
  const sent=calls.filter(c=>c.path.endsWith('/review-feedback')&&c.body.operationId===request.operationId)
  assert.equal(sent.length,2);assert.deepEqual(sent[0].body,sent[1].body)
  assert.equal(JSON.parse(deliveries.get(request.operationId).content).length,count)
 }
 assert.equal(deliveries.size,2)
})
test('shared Unicode old/new anchor fixture passes through unchanged',()=>{
 assert.equal(fixture.lines[0].side,'old');assert.equal(fixture.lines[1].side,'new')
 assert.equal(fixture.lines[1].line,4);assert.equal(fixture.lines[1].originalLine,'新 value')
 for(const anchor of fixture.lines) assert.match(anchor.fingerprint,/^[a-f0-9]{64}$/)
 const api=readFileSync(new URL('../src/features/inline-comments/api.ts',import.meta.url),'utf8')
 assert.match(api,/source: "inline"/);assert.match(api,/\/review-feedback/);assert.doesNotMatch(api,/\/messages/)
})
test('empty diff disables comments without a crash',async()=>{
 available=false
 const dom=new JSDOM('<html><body></body></html>',{url:'https://example.test'})
 for(const key of ['window','document','navigator','HTMLElement','Element','Node','Event']) Object.defineProperty(globalThis,key,{configurable:true,value:dom.window[key]})
 globalThis.IS_REACT_ACT_ENVIRONMENT=true
 const {createElement,act}=await import('react'),{createRoot}=await import('react-dom/client')
 const {InlineDiffComments}=await import('../src/components/inline-diff-comments.tsx')
 const host=document.createElement('div');document.body.append(host);const root=createRoot(host)
 await act(async()=>{root.render(createElement(InlineDiffComments,{token:'token',sessionId:'session-1',initiallyOpen:true}));await new Promise(r=>setTimeout(r,10))})
 assert.match(host.textContent,/没有可评论的文本差异/);assert.equal(host.querySelector('textarea'),null)
 assert.equal([...host.querySelectorAll('button')].find(b=>b.textContent.includes('一次发回')).disabled,true)
 await act(async()=>root.unmount())
})

test('clicking a rendered diff line sends the identical server anchor', async () => {
 available=true
 const {createElement,act}=await import('react'),{createRoot}=await import('react-dom/client')
 const {InlineDiffComments}=await import('../src/components/inline-diff-comments.tsx')
 const host=document.createElement('div');document.body.append(host);const root=createRoot(host)
 try {
  await act(async()=>{root.render(createElement(InlineDiffComments,{token:'token',sessionId:'session-1',initiallyOpen:true}));await new Promise(r=>setTimeout(r,10))})
  const target=[...host.querySelectorAll('button')].find(b=>b.getAttribute('aria-label')===`评论 ${fixture.path} new:4`)
  assert.ok(target)
  await act(async()=>target.click())
  const textarea=host.querySelector('textarea')
  const win=host.ownerDocument.defaultView
  await act(async()=>{
   Object.getOwnPropertyDescriptor(win.HTMLTextAreaElement.prototype,'value').set.call(textarea,'请修改这里')
   textarea.dispatchEvent(new win.Event('input',{bubbles:true}))
  })
  const add=[...host.querySelectorAll('button')].find(b=>b.textContent==='加入待发送')
  assert.equal(add.disabled,false)
  await act(async()=>add.click())
  const send=[...host.querySelectorAll('button')].find(b=>b.textContent==='发送此条')
  await act(async()=>{send.click();await new Promise(r=>setTimeout(r,10))})
  const prepared=calls.filter(c=>c.path.endsWith('/prepare')).at(-1)
  assert.deepEqual(prepared.body.comments[0].anchor,fixture.lines[1])
 } finally { await act(async()=>root.unmount()) }
})
