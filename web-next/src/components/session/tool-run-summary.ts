import type { TimelineItem } from "@/features/dashboard/types"

/** The design formats elapsed time as MM:SS (hours widen it to H:MM:SS). */
export function formatToolDuration(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000))
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const seconds = total % 60
  const pad = (value: number) => String(value).padStart(2, "0")
  return hours > 0 ? `${hours}:${pad(minutes)}:${pad(seconds)}` : `${pad(minutes)}:${pad(seconds)}`
}

/** A tool-run entry is a real tool call or file-change artifact, never a diff. */
export function isToolRunEntry(item: TimelineItem): boolean {
  if (item.type === "tool") return true
  if (item.type !== "artifact") return false
  return (item.content.kind ?? "artifact") !== "diff"
}

export function toolRunEntries(items: TimelineItem[]): TimelineItem[] {
  return items.filter(isToolRunEntry)
}

export function toolRunIsLive(items: TimelineItem[]): boolean {
  return items.some((item) => item.status === "pending" || item.status === "running" || item.status === "waiting_approval")
}

/**
 * Elapsed time for a tool run: from the first entry's creation until the last
 * completed entry, or until `now` while the run is still live.
 */
export function toolRunDurationMs(items: TimelineItem[], now = Date.now(), live = toolRunIsLive(items)): number {
  const times = items
    .map((item) => Date.parse(item.createdAt))
    .filter((value) => Number.isFinite(value))
  if (times.length === 0) return 0
  const started = Math.min(...times)
  if (live) return Math.max(0, now - started)
  const completed = items
    .map((item) => (item.completedAt ? Date.parse(item.completedAt) : Number.NaN))
    .filter((value) => Number.isFinite(value))
  const ended = completed.length > 0 ? Math.max(...completed) : started
  return Math.max(0, ended - started)
}

/** The exact frozen-design copy for a collapsed tool row. */
export function collapsedToolRunLabel(options: {
  count: number
  firstTitle: string
  duration: string
}): string {
  const more = options.count > 1 ? " 等" : ""
  const suffix = options.duration ? ` · 用时 ${options.duration}` : ""
  return `⚒ ${options.count} 次工具调用 · ${options.firstTitle}${more}${suffix}`
}

/** The exact frozen-design copy for a live tool row. */
export function liveToolRunLabel(options: {
  duration: string
  currentTitle: string
}): string {
  return `思考中 · 已用 ${options.duration} · 正在 ${options.currentTitle}`
}
