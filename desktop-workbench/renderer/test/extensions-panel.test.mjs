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
 if(specifier==='@/components/workspace-context') return {url:'data:text/javascript,export function useWorkspace(){return {connectors:[{id:"device",name:"Device"}],runtimes:[{runtimeId:"r1",name:"Capable custom",runtimeType:"custom",connectorId:"device",capabilities:{mcpManagement:true}},{runtimeId:"r2",name:"Legacy Codex",runtimeType:"codex",connectorId:"device",capabilities:{}}],openSession(){}}}',shortCircuit:true}
 return next(specifier,context)
}})
const {apiClient}=await import('../src/lib/api/index.ts')
const {ExtensionsPanel}=await import('../src/components/extensions.tsx')
stub.deregister();source.deregister()
test('MCP inbox requires explicit approval and configuration stays masked',async t=>{
 t.mock.method(apiClient,'get',async path=>path==='/extensions/mcp'?{servers:[{key:'s',id:'docs',connectorId:'c',runtimeId:null,envKeys:['API_KEY'],headerKeys:[],commandConfigured:true,urlConfigured:false}]}:{requests:[{id:'r',sessionId:'s',content:'Please review',status:'pending'}]})
 const post=t.mock.method(apiClient,'post',async()=>{throw Error('must be manual')})
 const container=document.createElement('div');document.body.append(container);const root=createRoot(container)
 try{
 await act(async()=>root.render(h(ExtensionsPanel,{token:'user',close(){}})))
 assert.match(container.textContent,/待用户批准/);assert.match(container.textContent,/API_KEY/)
 assert.ok([...container.querySelectorAll('button')].find(b=>b.textContent==='选择审核方'))
 assert.equal(container.querySelectorAll('input[type=password]').length,2)
 const device=container.querySelector('select')
 await act(async()=>{device.value='device';device.dispatchEvent(new Event('change',{bubbles:true}))})
 const options=[...container.querySelectorAll('option')].map(o=>o.textContent).join(' ')
 assert.match(options,/Capable custom/);assert.doesNotMatch(options,/Legacy Codex/)
 assert.equal(post.mock.callCount(),0)
 }finally{await act(async()=>root.unmount());container.remove()}
})
