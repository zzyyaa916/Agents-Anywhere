import type { TimelineItem } from "@/features/dashboard/types"

export type TurnTime = { start: number; end: number | null }

export function isTiming(item: TimelineItem): boolean {
  return (item.type === "system" || item.type === "marker") &&
    (item.content.kind === "turn_timing" || item.source?.itemType === "turn_timing")
}

// A resumed turn need not have a user echo. Only the dispatch marker is a
// boundary: its delivery receipt can race the first native reply.
export function isResumeStart(item: TimelineItem): boolean {
  return item.type === "system" && item.content.code === "auto_resume" && item.content.state === "sending"
}

export function timestamp(value: unknown): number | null {
  const ms = typeof value === "number" ? value : typeof value === "string" && value.trim()
    ? (/^\d+$/.test(value) ? Number(value) : Date.parse(value)) : NaN
  return Number.isSafeInteger(ms) && ms >= 0 ? ms : null
}

// Snapshot metadata carries just the timer before a truncated page. Never add
// it to the stored list: history requests must still use the real first row.
export function timingRows(items: TimelineItem[], prior: unknown): TimelineItem[] {
  if (!items.length || !prior || typeof prior !== "object") return items
  const row = prior as Record<string, unknown>
  const startedAt = timestamp(row.startedAt)
  const completedAt = timestamp(row.completedAt)
  if (typeof row.id !== "string" || typeof row.orderSeq !== "number" || startedAt === null ||
      (row.completedAt != null && (completedAt === null || completedAt < startedAt))) return items
  const index = items.findIndex(item => item.id === row.id)
  const content = {kind:"turn_timing", startedAt, completedAt}
  if (index >= 0) {
    const old = items[index]!
    if (!isTiming(old) || old.content.completedAt != null || completedAt === null) return items
    const copy = [...items]
    copy[index] = {...old, content}
    return copy
  }
  const first = items[0]!
  const at = timestamp(first.createdAt)
  if (row.orderSeq >= first.orderSeq || (completedAt !== null && at !== null && at > completedAt)) return items
  return [{...first, type:"system", role:"system", source:{}, id:row.id, orderSeq:row.orderSeq, content}, ...items]
}

// Connector updates the same timing row in place. It can precede the user echo,
// and native turn IDs are not always forwarded. Keep original rows for paging.
export function replyTimes(items: TimelineItem[], running = false, liveStart?: number) {
  const times = new Map<string, TurnTime>()
  let reply: TimelineItem | undefined
  let timing: TimelineItem | undefined
  let awaitingUserEcho = true
  // A supplement can arrive after any number of interim assistant messages.
  // Its echo belongs to the same measured interval, unlike a new idle send.
  function supplement(user: TimelineItem) {
    if (!timing) return false
    const start = timestamp(timing.content.startedAt)
    const end = timestamp(timing.content.completedAt)
    const at = timestamp(user.createdAt)
    if (start === null) return false
    if (end === null) return timing.content.completedAt == null && running
    return at !== null && at >= start && at <= end
  }
  function finish(live: boolean) {
    if (!reply) {
      // When a limit interrupts before the first text, retain just the AI heading.
      if (timing?.content.interrupted === true) {
        const start = timestamp(timing.content.startedAt)
        const end = timestamp(timing.content.completedAt)
        if (start !== null && end !== null && end >= start) times.set(timing.id, { start, end })
      }
      return
    }
    if (!timing) {
      if (live && liveStart !== undefined) times.set(reply.id, {start: liveStart, end: null})
      return
    }
    const start = timestamp(timing.content.startedAt)
    const end = timestamp(timing.content.completedAt)
    const turn = timing.content.turnId ?? timing.source?.turnId
    const replyTurn = reply.source?.turnId ?? reply.content.turnId
    if (turn && replyTurn && turn !== replyTurn) return
    if (start === null || (end === null ? !live || timing.content.completedAt != null : end < start)) return
    times.set(reply.id, { start: end === null ? liveStart ?? start : start, end })
  }
  for (const item of items) {
    if (isResumeStart(item)) {
      finish(false)
      reply = undefined
      timing = undefined
      awaitingUserEcho = true
    } else if (isTiming(item)) {
      const start = timestamp(item.content.startedAt)
      const priorEnd = reply ? timestamp(reply.completedAt) : null
      if ((timing && timing.id !== item.id) || (priorEnd !== null && start !== null && start > priorEnd)) {
        finish(false)
        reply = undefined
        awaitingUserEcho = true
      }
      timing = item
    } else if (item.type === "message" && item.role === "user") {
      if (!awaitingUserEcho && supplement(item)) continue
      const carry = timing && !reply && awaitingUserEcho
      if (!carry) finish(false)
      reply = undefined
      if (!carry) timing = undefined
      awaitingUserEcho = false
    } else if (item.type === "message" && item.role === "assistant" &&
      (["text","content","message","rawText"].some(k => typeof item.content[k] === "string" && item.content[k].trim()) ||
        (Array.isArray(item.content.attachments) && item.content.attachments.length))) {
      reply = item
      awaitingUserEcho = false
    }
  }
  finish(running)
  return times
}
