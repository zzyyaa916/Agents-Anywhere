import assert from "node:assert/strict"
import test from "node:test"
import {readFileSync} from "node:fs"
import {createElement as h} from "react"
import {renderToStaticMarkup} from "react-dom/server"
import {NextIntlClientProvider} from "next-intl"
import {JSDOM} from "jsdom"
import {registerHooks} from 'node:module'
import {registerSource} from './helpers/onboarding-source.mjs'
registerSource()
registerHooks({resolve(s,c,next){return next(/^next\/[a-z-]+$/.test(s)?s+'.js':s,c)}})
const {TimelineGroupEntry,groupTimelineItems}=await import('../src/components/session-detail.tsx')
const messages = JSON.parse(readFileSync(new URL("../messages/zh-CN.json",import.meta.url),"utf8"))

function render(items, open=false, extra={}) {
  const group = groupTimelineItems(items, new Set()).at(-1)
  const props = {
    group, groupOpen: open, currentTurnRunning: true, interactionByTarget: new Map(), itemOpenById:{},
    session:{id:"s",runtime:"codex",runtimeName:"Codex"}, turnTime:{start:1000,end:null},...extra,
  }
  const markup = renderToStaticMarkup(h(NextIntlClientProvider,{locale:"zh-CN",messages,timeZone:"UTC"},
    h(TimelineGroupEntry, props)))
  return new JSDOM(markup).window.document.body
}

test("thinking becomes a single command disclosure, the next paragraph carries the live clock", () => {
  const reasoning = {type:"system",id:"r",content:{kind:"reasoning",summary:"检查目录"}}
  const command = {type:"tool",id:"c",status:"done",content:{kind:"command",command:"pwd",output:"/demo",exitCode:0}}
  const reply = {type:"message",role:"assistant",id:"a",content:{text:"继续检查"}}
  const pulse = render([reasoning])
  assert.equal(pulse.textContent,"正在思考")
  assert.match(pulse.querySelector("button").className,/motion-safe:animate-pulse/)
  const collapsed = render([reasoning,command])
  assert.equal(collapsed.textContent,"已运行 1 条命令")
  const details = render([reasoning,command],true)
  assert.match(details.textContent,/pwd\n已完成 · 退出码 0\n\/demo/)
  const paragraph = render([reasoning,command,reply])
  assert.match(paragraph.querySelector('[data-slot="assistant-name"]').textContent,/Codex.*用时/)
  assert.equal(paragraph.querySelectorAll('[data-slot="reply-time"]').length,1)
})

test("interleaved actions stay in order, update in place and restart after a reply or supplement", () => {
  const cmd = id => ({type:"tool",id,content:{kind:"command"},status:"done"})
  const image = id => ({type:"artifact",id,status:"done",content:{kind:"image",path:"/repo/"+id+".png"}})
  const staged = [cmd("a"),{...cmd("b"),status:"running"}]
  const active = render(staged)
  assert.equal(active.textContent,"正在执行 2 条命令")
  staged[1]=cmd("b")
  assert.equal(render(staged).textContent,"已运行 2 条命令")
  staged.push(image("p1"),image("p2"))
  assert.equal(render(staged).textContent,"已查看 2 张图像")
  const owned={session:{id:"s",connectorId:"dev",cwd:"/repo"}}
  assert.equal(render(staged,true,owned).querySelectorAll('[aria-label="加载图像"]').length,2)
  assert.equal(render(staged,true,{...owned,readOnly:true}).querySelectorAll('[aria-label="加载图像"]').length,0)
  const reply={type:"message",role:"assistant",id:"r",content:{text:"继续"}}
  staged.push({type:"tool",id:"tool",content:{kind:"mcp"}},cmd("c"),reply,cmd("d"),
    {...reply,id:"u",role:"user"},{...cmd("e"),status:"running"})
  const groups=groupTimelineItems(staged,new Set())
  assert.deepEqual(groups.map(g=>g.items?.map(i=>i.id) ?? g.item.id),[["a","b"],["p1","p2"],["tool"],["c"],"r",["d"],"u",["e"]])
  assert.equal(render(staged).textContent,"正在执行 1 条命令")
})

test("image previews request only a relative path in the session workspace", async () => {
  const {viewedImagePath,imageViewInfo}=await import("../src/components/session/tool-run-summary.ts")
  assert.equal(viewedImagePath("C:\\Code","c:\\code\\screens\\a.jpg"),"screens/a.jpg")
  assert.equal(viewedImagePath("/repo","/repo/preview.jpg"),"preview.jpg")
  for(const bad of ["../other.png","/repo2/img.png","https://example.org/a.png","/repo/.env","/repo/../img.png"])
    assert.equal(viewedImagePath("/repo",bad),undefined)
  const info=imageViewInfo({content:{tool:"view_image",arguments:'{"path":"chart.png"}'}})
  assert.equal(info.path,"chart.png")
})

test("expansion reads scoped device images, then releases previews on collapse", async t => {
  const dom = new JSDOM("<!doctype html><div id='root'></div>",{pretendToBeVisual:true})
  const globals = {window:dom.window,document:dom.window.document,IS_REACT_ACT_ENVIRONMENT:true}
  for (const [key,value] of Object.entries(globals)) {
    const prev = Object.getOwnPropertyDescriptor(globalThis,key)
    Object.defineProperty(globalThis,key,{value, configurable:true})
    t.after(()=>{if(prev)Object.defineProperty(globalThis,key,prev);else delete globalThis[key]})
  }
  const {act}=await import("react")
  const {createRoot}=await import("react-dom/client")
  const {ActivityImages}=await import("../src/components/session/message-attachments.tsx")
  const {dashboardApi}=await import("../src/features/dashboard/api.ts")
  const calls=[]
  t.mock.method(dashboardApi,"connectorFsRead",async (...args)=>{
    calls.push(args.slice(1))
    return {result:{name:"screen.png",size:3,mediaType:"image/png",downloadUrl:"internal"}}
  })
  t.mock.method(dashboardApi,"downloadBlob",async ()=>new Blob(["png"],{type:"image/png"}))
  const revoke=t.mock.method(URL,"revokeObjectURL")
  const root=createRoot(document.getElementById("root"))
  const props={session:{id:"s",connectorId:"dev",cwd:"/repo"},items:[
    {id:"p1",status:"done",content:{path:"/repo/screen.png"}},
    {id:"p2",status:"done",content:{path:"/outside/private.png"}},
  ]}
  await act(async()=>root.render(h(ActivityImages,props)))
  assert.deepEqual(calls,[["dev","/repo","screen.png","s"]])
  assert.match(document.querySelector("img").src,/^blob:/)
  assert.match(document.body.textContent,/无法预览/)
  await act(async()=>root.unmount())
  assert.equal(revoke.mock.callCount(),1)
  dom.window.close()
})

test("Codex, Claude Code and DSH use provider status, never a timer, for command transitions",async () => {
  const {activityLabel,commandDetails,activityKind}=await import("../src/components/session/tool-run-summary.ts")
  for(const [runtime,content] of [
    ["codex",{kind:"command",command:"pwd"}],
    ["claude",{kind:"command",toolName:"Bash",input:{command:"pwd"}}],
    ["dsh",{kind:"tool_call",toolName:"pwsh",input:{command:"pwd"}}],
  ]) {
    const event={id:"a",source:{runtime},type:"tool",status:"running",content}
    assert.equal(activityLabel([event],true),"正在执行 1 条命令")
    assert.equal(activityLabel([event],false),"已运行 1 条命令")
    event.status="done"
    event.content.outputText="/repo"
    assert.equal(activityLabel([event],true),"已运行 1 条命令")
    assert.equal(commandDetails(event),"pwd\n已完成\n/repo")
    assert.equal(activityKind({...event,content:{toolName:"Read",input:{file_path:"a.png"}}}),"image")
    assert.equal(activityKind({...event,content:{toolName:"read",input:{file_path:"a.txt"}}}),"tool")
  }
})

test("resumed agents show live work and their reply without another user bubble", () => {
  const start = {type:"system",id:"start",role:"system",source:{runtime:"platform"},content:{kind:"notice",code:"auto_resume",state:"sending",text:"限额恢复后自动续跑"}}
  for (const runtime of ["codex","claude","dsh"]) {
    const extra={session:{id:"original",runtime,runtimeName:runtime}}
    const steps=[start,{type:"system",id:"r",source:{runtime},content:{kind:"reasoning"}}]
    assert.match(render(steps,false,extra).textContent,/正在思考/)
    steps.push({type:"tool",id:"t",status:"running",source:{runtime},content:{kind:"command",command:"pwd"}})
    assert.match(render(steps,false,extra).textContent,/正在执行 1 条命令/)
    steps[2].status="done"
    steps.push({type:"message",role:"assistant",id:"a",source:{runtime},content:{text:"已继续处理原任务"}})
    assert.match(render(steps,false,extra).textContent,/已继续处理原任务/)
  }
})
