import assert from 'node:assert/strict'
import test from 'node:test'
import { registerHooks } from 'node:module'
import { JSDOM } from 'jsdom'
import { registerSource } from './helpers/onboarding-source.mjs'
const dom = new JSDOM('<html><body></body></html>', { url: 'https://test.example/' })
for (const name of ['window', 'document', 'navigator', 'HTMLElement', 'Element', 'Node', 'Event']) Object.defineProperty(globalThis, name, { configurable: true, value: dom.window[name] })
globalThis.IS_REACT_ACT_ENVIRONMENT = true
const { createElement: h, act } = await import('react')
const { createRoot } = await import('react-dom/client')
const source = registerSource()
const hook = registerHooks({ load(url, context, next) {
  if (url.endsWith('/components/ui/dialog.tsx')) return { format: 'module', shortCircuit: true, source: `import {createElement as h} from 'react';export const Dialog=({open,children})=>open?h('div',null,children):null;export const DialogContent=({children})=>h('div',null,children);export const DialogHeader=DialogContent;export const DialogTitle=DialogContent;export const DialogDescription=DialogContent;export const DialogFooter=DialogContent` }
  return next(url, context)
}})
const { TaskGroupMerge } = await import('../src/components/task-group-merge.tsx')
hook.deregister(); source.deregister()
const base = { id:'group', base:'abcdef', baseBranch:'main', selected:0, candidates:[], phase:'ready' }
async function render(t, group) {
 const host=document.createElement('div');document.body.append(host);const root=createRoot(host);let merges=0,opens=0
 t.after(async()=>{await act(async()=>root.unmount());host.remove()})
 await act(async()=>root.render(h(TaskGroupMerge,{group,pending:false,onMerge:()=>merges++,onOpenWinner:()=>opens++})))
 return { host, merges:()=>merges, opens:()=>opens }
}
async function click(host,text) { const button=[...host.querySelectorAll('button')].find(b=>b.textContent===text);assert.ok(button,text);await act(async()=>button.click());return button }
test('conversation mode hides merge and explains why',async t=>{const r=await render(t,{...base,base:'conversation',baseBranch:null});assert.match(r.host.textContent,/普通会话没有 Git 分支/);assert.equal(r.host.querySelectorAll('button').length,0)})
test('unselected or legacy group never offers a guessed target',async t=>{const r=await render(t,{...base,selected:null});assert.equal(r.host.querySelectorAll('button').length,0);const old=await render(t,{...base,baseBranch:null});assert.match(old.host.textContent,/未记录基线分支/);assert.equal(old.host.querySelectorAll('button').length,0)})
test('explicit confirmation explains losing data and cancellation never merges',async t=>{const r=await render(t,base);await click(r.host,'合并胜出方案');assert.match(r.host.textContent,/main/);assert.match(r.host.textContent,/含未提交改动/);assert.equal(r.merges(),0);await click(r.host,'取消');assert.equal(r.merges(),0);await click(r.host,'合并胜出方案');await click(r.host,'确认合并并清理落选');assert.equal(r.merges(),1)})
test('conflict reports exact files and reopens winner',async t=>{const r=await render(t,{...base,merge:{status:'conflict',message:'已回滚，请手工处理',conflicts:['src/conflict.txt'],cleanupPending:false}});assert.match(r.host.textContent,/src\/conflict.txt/);await click(r.host,'重开胜出会话');assert.equal(r.opens(),1)})
test('merged group displays commit and disables repeat merge',async t=>{const r=await render(t,{...base,merge:{status:'merged',message:'已合并',commit:'commit-123',mergedAt:'2026-12-01',conflicts:[],cleanupPending:false}});assert.match(r.host.textContent,/commit-123/);const button=await click(r.host,'已合并');assert.equal(button.disabled,true);assert.equal(r.merges(),0)})
test('partial cleanup is explicitly retriable without a new merge label',async t=>{const r=await render(t,{...base,merge:{status:'merged',message:'已合并，清理待重试',conflicts:[],cleanupPending:true}});await click(r.host,'重试落选清理');await click(r.host,'确认合并并清理落选');assert.equal(r.merges(),1)})
