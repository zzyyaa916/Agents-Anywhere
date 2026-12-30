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
