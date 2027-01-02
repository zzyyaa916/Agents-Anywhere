import assert from "node:assert/strict"
import test from "node:test"
import { registerSource } from "./helpers/onboarding-source.mjs"
registerSource()
const { isTiming, replyTimes } = await import("../src/components/session/turn-timing.ts")
const { formatToolDuration } = await import("../src/components/session/tool-run-summary.ts")
const { isVisibleTimelineItem } = await import("../src/components/session/session-utils.ts")
const msg = (id, role="assistant") => ({ id, type:"message", role, content:{text:id}, source:{} })
const clock = (completedAt,id="clock") => ({
  id, type:"system", role:"system", source:{itemType:"turn_timing"},
  content:{kind:"turn_timing", startedAt:1000, completedAt, text:"本轮用时"},
})

test("timing can precede the user echo or follow the final reply", () => {
  const items=[clock(9000),msg("q","user"),msg("a"),msg("b"),msg("q2","user"),msg("c"),clock(75000,"clock2")]
  const times=replyTimes(items)
  assert.deepEqual([...times.keys()],["b","c"])
  assert.deepEqual([...times.values()].map(t=>formatToolDuration(t.end-t.start)),["00:08","01:14"])
  assert.equal(formatToolDuration(3661000),"1:01:01")
  assert.equal(items.filter(isTiming).length,2)
  assert.equal(isTiming(msg("turn_timing")),false)
})

test("no fabricated or stale duration on adjacent, incomplete or unmatched turns", () => {
  assert.equal(replyTimes([msg("q","user"),clock(1500),msg("q2","user"),msg("b")]).size,0)
  assert.equal(replyTimes([clock(500),msg("a")]).size,0)
  assert.equal(replyTimes([clock(null),msg("a")]).size,0)
  assert.deepEqual(replyTimes([clock(null),msg("a")],true).get("a"),{ start:1000,end:null })
  const old=clock(2500)
  old.content.turnId="old"
  assert.equal(replyTimes([old,{...msg("new"),source:{turnId:"new"}}]).size,0)
  assert.equal(replyTimes([clock("invalid"),msg("a")],true).size,0)
})

test("empty transport markers are suppressed while scheduled tasks and failures stay visible", () => {
  const marker={type:"marker",status:"done",content:{kind:"marker"},source:{}}
  assert.equal(isVisibleTimelineItem(marker),false)
  assert.equal(isVisibleTimelineItem({...marker,content:{label:"计划任务"}}),true)
  assert.equal(isVisibleTimelineItem({...marker,status:"failed"}),true)
})

test("interim replies and in-turn supplements keep the same timer until the final reply", () => {
  const echo = { ...msg("more","user"), createdAt: "1970-01-01T00:00:06Z" }
  for (const end of [null, 9000]) {
    const rows=[msg("q","user"),clock(end),msg("a"),echo,msg("b"),msg("c")]
    const times=replyTimes(rows,end===null)
    assert.deepEqual([...times], [["c",{start:1000,end}]])
  }
})

test("command and reasoning rows share a disclosure without counting summaries as calls",async()=>{
  const {isReasoning, toolRunEntries, reasoningSummary}=await import("../src/components/session/tool-run-summary.ts")
  const summary={type:"system",content:{kind:"reasoning",summaries:[{text:"准备检查文件"}]}}
  assert.equal(isReasoning(summary),true)
  assert.equal(reasoningSummary(summary),"准备检查文件")
  assert.equal(toolRunEntries([summary,{type:"tool",content:{kind:"command"}}, {type:"marker",content:{kind:"command"}}]).length,2)
})

test("a turn starting before the last 100 rows restores its final duration without shifting the cursor",async()=>{
  const {timingRows}=await import("../src/components/session/turn-timing.ts")
  const prior={id:"timing_1",orderSeq:3,startedAt:1000,completedAt:75000}
  const rows=Array.from({length:100},(_,i)=>({...msg(String(i)),orderSeq:100+i}))
  assert.deepEqual([...replyTimes(timingRows(rows,prior))],[["99",{start:1000,end:75000}]])
  assert.equal(rows[0].orderSeq,100)
  const cached=[clock(null,"timing_1"),...rows]
  assert.equal(replyTimes(timingRows(cached,prior)).get("99").end,75000)
  rows[0].createdAt=82000
  assert.equal(replyTimes(timingRows(rows,prior)).size,0)
})

test("one live heading migrates after each paragraph and ignores prior completed turns", () => {
  const prior = [msg("q","user"),msg("a"),clock(9000),msg("next","user")]
  const items = [...prior,msg("b"),msg("c")]
  assert.deepEqual([...replyTimes(prior,true,12000)], [["a",{start:1000,end:9000}]])
  assert.deepEqual([...replyTimes(items,true,12000)], [["a",{start:1000,end:9000}],["c",{start:12000,end:null}]])
  assert.equal(replyTimes(items,false,12000).has("c"),false)
})

test("commands replace breathing, expose reported results and never count as generic tools", async () => {
  const {activityLabel, commandDetails, activityFailed}=await import("../src/components/session/tool-run-summary.ts")
  const summary={type:"system",content:{kind:"reasoning"}}
  const cmd={type:"tool",status:"done",content:{kind:"command",command:["git","status"],exitCode:0,output:"ok"}}
  const bash={type:"tool",status:"failed",content:{tool:"Bash",arguments:'{"command":"pwd","other":"hidden"}',exitCode:1,stderr:"failed"}}
  assert.equal(activityLabel([summary],true),"正在思考")
  assert.equal(activityLabel([summary,cmd,bash],true),"已运行 2 条命令")
  assert.equal(activityLabel([summary,cmd,bash],false),"已运行 2 条命令")
  assert.equal(commandDetails(cmd),"git status\n已完成 · 退出码 0\nok")
  assert.equal(commandDetails(bash),"pwd\n执行失败 · 退出码 1\nfailed")
  assert.equal(activityFailed(bash),true)
})

test("automatic continuation without a user echo starts a new clock and ignores late delivery receipts", () => {
  const marker = state => ({id:state,type:"system",role:"system",source:{runtime:"platform"},content:{code:"auto_resume",state}})
  const old = [msg("q","user"),msg("prior"),clock(9000)]
  const waiting = [...old,marker("waiting"),marker("sending")]
  const live = replyTimes(waiting,true,15000)
  assert.deepEqual(live.get("prior"),{start:1000,end:9000})
  assert.equal(live.size,1)
  const output = [...waiting,msg("continuation"),marker("sent")]
  assert.deepEqual(replyTimes(output,true,15000).get("continuation"),{start:15000,end:null})
  const finished = {...clock(18000,"new"),content:{kind:"turn_timing",startedAt:15000,completedAt:18000}}
  const result = replyTimes([...output,finished],false)
  assert.deepEqual(result.get("prior"),{start:1000,end:9000})
  assert.deepEqual(result.get("continuation"),{start:15000,end:18000})
})

test("quota before the first reply keeps one frozen heading through a silent resume", () => {
  const paused = clock(9000)
  paused.content.interrupted = true
  const prior = [paused, msg("q","user")]
  const sending = {type:"system",content:{code:"auto_resume",state:"sending"}}
  const next = clock(null,"next")
  next.content.startedAt = 610000
  assert.deepEqual([...replyTimes(prior)], [["clock",{start:1000,end:9000}]])
  assert.deepEqual([...replyTimes([...prior,msg("a")])], [["a",{start:1000,end:9000}]])
  assert.deepEqual([...replyTimes([...prior,sending,next,msg("b")],true)], [
    ["clock",{start:1000,end:9000}], ["b",{start:610000,end:null}],
  ])
})
