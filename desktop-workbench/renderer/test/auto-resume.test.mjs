import assert from 'node:assert/strict'
import test from 'node:test'
import {registerHooks} from 'node:module'
import {JSDOM} from 'jsdom'
import {registerSource} from './helpers/onboarding-source.mjs'
const dom=new JSDOM('<html><body></body></html>',{url:'https://test.example/'})
for(const n of ['window','document','navigator','HTMLElement','Element','Node','localStorage','Event'])Object.defineProperty(globalThis,n,{configurable:true,value:dom.window[n]})
globalThis.IS_REACT_ACT_ENVIRONMENT=true
const {createElement:h,act}=await import('react'),{createRoot}=await import('react-dom/client')
let value={enabled:true,available:true,reason:null,pending:null,queue:[]},calls=[],queueHandler=async()=>value
const source=registerSource(),hooks=registerHooks({load(url,ctx,next){if(url.endsWith('/features/auto-resume/api.ts'))return{format:'module',shortCircuit:true,source:'export const autoResumeApi=globalThis.resumeTestApi'};return next(url,ctx)}})
globalThis.resumeTestApi={get:async()=>value,set:async(t,id,enabled)=>{calls.push({kind:'set',id,enabled});value={...value,enabled};return value},queue:async(t,id,body)=>{calls.push({kind:'queue',id,body});return queueHandler(body)}}
const {AutoResumeControl}=await import('../src/components/auto-resume-control.tsx')
const {useSessionMessageQueue}=await import('../src/components/session/use-session-message-queue.ts')
hooks.deregister();source.deregister()
async function mount(t,child){const node=document.createElement('div');document.body.append(node);const root=createRoot(node);t.after(async()=>{await act(async()=>root.unmount());node.remove()});await act(async()=>root.render(child));return node}
test('unconnected dependency and DSH never display an available enabled switch',async t=>{
 value={enabled:true,available:false,reason:'DSH 余额恢复未接通',pending:null,queue:[]};calls=[]
 const node=await mount(t,h(AutoResumeControl,{token:'t',sessionId:'s'}))
 assert.equal(node.querySelector('input').checked,false);assert.equal(node.querySelector('input').disabled,true);assert.match(node.textContent,/未接通/);assert.equal(calls.length,0)
})
test('available session defaults on and user can disable without any model call',async t=>{
 value={enabled:true,available:true,reason:null,pending:null,queue:[]};calls=[]
 const node=await mount(t,h(AutoResumeControl,{token:'t',sessionId:'s'}))
 assert.equal(node.querySelector('input').checked,true)
 await act(async()=>node.querySelector('input').click())
 assert.deepEqual(calls,[{kind:'set',id:'s',enabled:false}]);assert.equal(node.querySelector('input').checked,false)
})
test('local queue waits for synchronization; server-consumed message is removed without duplicate send',async t=>{
 calls=[];value={enabled:true,available:true,reason:null,pending:null,queue:[]}
 let resolve,queue,sends=0
 queueHandler=async body=>body.items.length?new Promise(r=>{resolve=()=>r({...value,queue:body.items.map(i=>({id:i.id,state:'sent',origin:body.origin}))})}):value
 function Host(){queue=useSessionMessageQueue({scope:'auto-resume-queue-sync',remote:{token:'t',sessionId:'s'},canSend:true,canSteer:false,onSend:async()=>{sends++;return true}});return h('span',{},queue.items.length)}
 await mount(t,h(Host))
 await act(async()=>queue.enqueue('用户原话\n原样保留',[]))
 assert.equal(sends,0);assert.equal(queue.items.length,1);assert.equal(queue.syncing,true)
 const item=calls.find(c=>c.kind==='queue'&&c.body.items.length).body.items[0]
 assert.equal(item.content,'用户原话\n原样保留')
 await act(async()=>resolve())
 assert.equal(sends,0);assert.equal(queue.items.length,0)
})
