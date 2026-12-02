import assert from 'node:assert/strict'
import test from 'node:test'
import {registerHooks} from 'node:module'
import {JSDOM} from 'jsdom'
import {registerSource} from './helpers/onboarding-source.mjs'
const dom=new JSDOM('<html><body></body></html>',{url:'https://test.example/'})
for(const name of ['window','document','navigator','HTMLElement','Element','Node','Event'])Object.defineProperty(globalThis,name,{configurable:true,value:dom.window[name]})
globalThis.IS_REACT_ACT_ENVIRONMENT=true
const {createElement:h,act}=await import('react'),{createRoot}=await import('react-dom/client')
let calls=[],loop=null,partial=false
const states={pending_review:'待审',reviewing:'审中',needs_changes:'待改',decision_required:'熔断待拍板'}
globalThis.reviewTestApi={get:async()=>({loop,states,reviewers:[{runtime:'claude',runtimeId:'claude',label:'Claude'}]}),enable:async(...args)=>{calls.push(['enable',...args]);return {}},control:async(...args)=>{calls.push(['control',...args]);return {}},restore:async(...args)=>{calls.push(['restore',...args]);return {status:partial?'partial':'complete',message:'文件已回退，对话保留'}}}
const source=registerSource(),hook=registerHooks({load(url,ctx,next){if(url.endsWith('/features/review-loop/api.ts'))return {format:'module',shortCircuit:true,source:'export const reviewApi=globalThis.reviewTestApi'};if(url.endsWith('/components/ui/dialog.tsx'))return {format:'module',shortCircuit:true,source:`import {createElement as h} from 'react';export const Dialog=({open,children})=>open?h('div',null,children):null;export const DialogContent=({children})=>h('div',null,children);export const DialogHeader=DialogContent;export const DialogTitle=DialogContent;export const DialogDescription=DialogContent;export const DialogFooter=DialogContent`};return next(url,ctx)}})
const {ReviewLoopControls}=await import('../src/components/review-loop-controls.tsx');hook.deregister();source.deregister()
async function render(t,value=null){calls=[];loop=value;partial=false;const host=document.createElement('div');document.body.append(host);const root=createRoot(host);t.after(async()=>{await act(async()=>root.unmount());host.remove()});await act(async()=>root.render(h(ReviewLoopControls,{token:'test',sessionId:'session'})));return host}
async function click(host,text){const button=[...host.querySelectorAll('button')].find(node=>node.textContent===text);assert.ok(button,text);await act(async()=>button.click())}
test('read-only initial load has no paid enable call and uses server state labels',async t=>{const host=await render(t,{state:'reviewing',enabled:true,round:1,exchanges:1,history:[]});assert.match(host.textContent,/审中/);assert.equal(calls.length,0);await click(host,'停止自动审核');assert.equal(calls[0][3].action,'stop')})
test('pass shows consensus and never offers merge',async t=>{const host=await render(t,{state:'pending_review',outcome:'pass',enabled:false,round:2,exchanges:4,history:[{round:1,checkpointId:'cp',summary:'done',report:{verdict:'pass',issues:[]},consensus:['accepted'],disputes:[]}]});assert.match(host.textContent,/PASS（未合并）/);assert.match(host.textContent,/共识/);assert.ok(![...host.querySelectorAll('button')].some(node=>node.textContent.includes('合并')));await click(host,'回退本轮文件');assert.match(host.textContent,/全部对话保留/);await click(host,'取消');assert.equal(calls.length,0)})
test('partial rollback retry keeps operation ID',async t=>{const host=await render(t,{state:'pending_review',outcome:'pass',enabled:false,round:2,exchanges:4,history:[{round:1,checkpointId:'cp',report:{verdict:'pass',issues:[]},consensus:[],disputes:[]}]});partial=true;for(let n=0;n<2;n++){await click(host,'回退本轮文件');await click(host,'确认回退')}assert.equal(calls.length,2);assert.equal(calls[0][4],calls[1][4])})


test('only DSH offers a stronger other family and never sends modelRank',async t=>{
 const row={state:'decision_required',enabled:false,round:12,segmentRounds:0,exchanges:0,history:[],reviewer:{runtime:'claude',runtimeId:'claude'}}
 const host=await render(t,row)
 assert.match(host.textContent,/连续完整轮数 0 · 连续自动往返 0 · 本周期轮次序号 12/)
 assert.ok(!host.textContent.includes('换更强一家继续'))
 assert.equal(host.querySelector('[aria-label="更强审核模型"]'),null)
 loop={...row,reviewer:{runtime:'dsh',runtimeId:'dsh'}}
 // Remount to consume the new authoritative loop.
 const second=await render(t,loop)
 await click(second,'换更强一家继续')
 const body=calls[0][3]
 assert.equal(body.reviewer.runtime,'claude')
 assert.equal('modelRank' in body,false)
 assert.deepEqual(body.reviewer.selections,{})
})

test('quota interruption requires an explicit replacement or pause',async t=>{
 const host=await render(t,{state:'decision_required',stage:'reviewer',enabled:false,round:3,segmentRounds:1,exchanges:4,history:[],reviewer:{runtime:'dsh'},interruption:{role:'reviewer',kind:'quota'},question:'换哪个 AI 继续审？'})
 assert.match(host.textContent,/换哪个 AI/)
 assert.ok(!host.textContent.includes('明确继续本次审核'))
 await click(host,'暂停本轮')
 assert.equal(calls[0][3].action,'stop')
})
