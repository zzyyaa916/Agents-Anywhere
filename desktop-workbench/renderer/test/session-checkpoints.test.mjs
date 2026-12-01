import assert from 'node:assert/strict'
import test from 'node:test'
import { registerHooks } from 'node:module'
import { JSDOM } from 'jsdom'
import { registerSource } from './helpers/onboarding-source.mjs'
const dom=new JSDOM('<html><body></body></html>',{url:'https://test.example/'})
for(const name of ['window','document','navigator','HTMLElement','Element','Node','Event'])Object.defineProperty(globalThis,name,{configurable:true,value:dom.window[name]})
globalThis.IS_REACT_ACT_ENVIRONMENT=true
const {createElement:h,act}=await import('react');const {createRoot}=await import('react-dom/client')
const point={id:'point-1',sessionId:'session',name:'baseline',createdAt:'2026-12-01T00:00:00Z',bytes:12,position:{itemId:'first',orderSeq:0,updatedSeq:1}}
let calls,points,partial
const api=globalThis.checkpointTestApi={
 list:async()=>{calls.push(['list']);return {checkpoints:structuredClone(points)}},
 create:async(...args)=>{calls.push(['create',...args]);points.push({...point,id:'point-new'});return point},
 rename:async(...args)=>{calls.push(['rename',...args]);return point},
 delete:async(...args)=>{calls.push(['delete',...args]);points=[]},
 restore:async(...args)=>{calls.push(['restore',...args]);return {status:partial?'partial':'complete',message:partial?'文件已回退；提示未确认送达':'文件已回退，对话保留'}},
 fork:async(...args)=>{calls.push(['fork',...args]);return {candidates:[{phase:'sent',sessionId:'fork-session'}]}},
}
const source=registerSource();const hook=registerHooks({load(url,ctx,next){
 if(url.endsWith('/features/session-checkpoints/api.ts'))return {format:'module',shortCircuit:true,source:'export const checkpointsApi=globalThis.checkpointTestApi'}
 if(url.endsWith('/components/ui/dialog.tsx'))return {format:'module',shortCircuit:true,source:`import {createElement as h} from 'react';export const Dialog=({open,children})=>open?h('div',null,children):null;export const DialogContent=({children})=>h('div',null,children);export const DialogHeader=DialogContent;export const DialogTitle=DialogContent;export const DialogDescription=DialogContent;export const DialogFooter=DialogContent`}
 return next(url,ctx)
}})
const {SessionCheckpoints}=await import('../src/components/session-checkpoints.tsx');hook.deregister();source.deregister()
async function render(t,idle=true){calls=[];points=[structuredClone(point)];partial=false;const host=document.createElement('div');document.body.append(host);const root=createRoot(host);const opened=[];t.after(async()=>{await act(async()=>root.unmount());host.remove()});await act(async()=>root.render(h(SessionCheckpoints,{token:'test',sessionId:'session',idle,target:{runtime:'codex',runtimeId:'codex-1',selections:{}},onFork:id=>opened.push(id)})));return {host,opened}}
async function click(host,text){const button=[...host.querySelectorAll('button')].find(b=>b.textContent===text);assert.ok(button,text);await act(async()=>button.click());return button}
test('timeline checkpoint list is read-only on mount and preserves zero sequence',async t=>{const {host}=await render(t);assert.equal(host.querySelector('[aria-label="检查点 point-1 名称"]').value,"baseline");assert.match(host.textContent,/时间线 0/);assert.deepEqual(calls,[['list']])})
test('running session disables file operations and explains waiting',async t=>{const {host}=await render(t,false);assert.match(host.textContent,/本轮结束/);assert.equal((await click(host,'打检查点')).disabled,true);assert.equal((await click(host,'回退文件')).disabled,true);assert.equal(calls.filter(c=>c[0]==='create'||c[0]==='restore').length,0)})
test('explicit create uses an operation ID and reloads the ordered list',async t=>{const {host}=await render(t);await click(host,'打检查点');const request=calls.find(c=>c[0]==='create');assert.equal(request[2],'session');assert.ok(request[3].length>=8);assert.ok(calls.filter(c=>c[0]==='list').length>=2)})
test('restore requires confirmation, preserves dialog history, and cancellation writes nothing',async t=>{const {host}=await render(t);await click(host,'回退文件');assert.match(host.textContent,/全部对话保留/);assert.match(host.textContent,/系统提示/);assert.equal(calls.filter(c=>c[0]==='restore').length,0);await click(host,'取消');assert.equal(calls.filter(c=>c[0]==='restore').length,0);await click(host,'回退文件');await click(host,'确认');assert.match(host.textContent,/文件已回退，对话保留/)})
test('uncertain notification retry keeps the same restore operation instead of replaying a new rollback',async t=>{const {host}=await render(t);partial=true;for(let i=0;i<2;i++){await click(host,'回退文件');await click(host,'确认')}const requests=calls.filter(c=>c[0]==='restore');assert.equal(requests.length,2);assert.equal(requests[0][4],requests[1][4]);assert.match(host.textContent,/未确认送达/)})
test('delete is scoped to one checkpoint and fork opens an independent new session',async t=>{const {host,opened}=await render(t);await click(host,'从此点分叉');await click(host,'确认');assert.deepEqual(opened,['fork-session']);assert.equal(calls.find(c=>c[0]==='fork')[3],'point-1');await click(host,'删除检查点');await click(host,'确认');assert.equal(calls.find(c=>c[0]==='delete')[3],'point-1')})
