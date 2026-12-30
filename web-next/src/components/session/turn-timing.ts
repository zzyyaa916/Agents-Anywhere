import type { TimelineItem } from "@/features/dashboard/types"

export type TurnTime = { start: number; end: number | null }

export function isTiming(item: TimelineItem): boolean {
  return (item.type === "system" || item.type === "marker") &&
    (item.content.kind === "turn_timing" || item.source?.itemType === "turn_timing")
}

function timestamp(value: unknown): number | null {
  const ms = typeof value === "number" ? value : typeof value === "string" && value.trim()
    ? (/^\d+$/.test(value) ? Number(value) : Date.parse(value)) : NaN
  return Number.isSafeInteger(ms) && ms >= 0 ? ms : null
}

// Connector updates the same timing row in place. It can precede the user echo,
// and native turn IDs are not always forwarded. Keep original rows for paging.
export function replyTimes(items: TimelineItem[], running = false) {
  const times = new Map<string, TurnTime>()
  let reply: TimelineItem | undefined
  let timing: TimelineItem | undefined
  let awaitingUserEcho = true
  function finish(live: boolean) {
    if (!reply || !timing) return
    const start = timestamp(timing.content.startedAt)
    const end = timestamp(timing.content.completedAt)
    const turn = timing.content.turnId ?? timing.source?.turnId
    const replyTurn = reply.source?.turnId ?? reply.content.turnId
    if (turn && replyTurn && turn !== replyTurn) return
    if (start === null || (end === null ? !live || timing.content.completedAt != null : end < start)) return
    times.set(reply.id, { start, end })
  }
  for (const item of items) {
    if (isTiming(item)) {
      const start = timestamp(item.content.startedAt)
      const priorEnd = reply ? timestamp(reply.completedAt) : null
      if (reply && ((timing && timing.id !== item.id) || (priorEnd !== null && start !== null && start > priorEnd))) {
        finish(false)
        reply = undefined
        awaitingUserEcho = true
      }
      timing = item
    } else if (item.type === "message" && item.role === "user") {
      const carry = timing && !reply && awaitingUserEcho
      finish(false)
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
