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

export function isReasoning(item: TimelineItem): boolean {
  return ["system","marker","tool"].includes(item.type) &&
    (item.content.kind === "reasoning" || item.source?.itemType === "reasoning")
}

export function reasoningSummary(item: TimelineItem) {
  const summaries = Array.isArray(item.content.summaries) ? item.content.summaries : []
  return summaries.map(s => typeof s === "string" ? s : s?.text).filter(t => typeof t === "string" && t.trim()).join("\n")
    || [item.content.summary, item.content.text].find((t): t is string => typeof t === "string" && !!t.trim()) || ""
}

/** A tool-run entry is a real tool call or file-change artifact, never a diff. */
export function isToolRunEntry(item: TimelineItem): boolean {
  if (isReasoning(item)) return false
  if (item.type === "tool" || (["system","marker"].includes(item.type) && (item.content.kind === "command" || isImageView(item)))) return true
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

export function isCommand(item: TimelineItem) {
  const body = item.content
  const tool = [body.tool, body.toolName, body.name, body.function].find(t => typeof t === "string")
  return !isReasoning(item) && (body.kind === "command" || item.source?.itemType === "commandExecution" ||
    (typeof tool === "string" && /^(bash|shell|exec_command|shell_command|powershell|pwsh|run_command)$/i.test(tool)))
}

export function isImageView(item: TimelineItem) {
  const body = item.content
  const tool = [body.tool,body.toolName,body.name,body.function].find(t => typeof t === "string")
  return ["image","image_view","imageView"].some(k => k === body.kind) ||
    item.source?.rawType === "imageView" || item.source?.itemType === "imageView" ||
    (typeof tool === "string" && (/^(view_image|image_view)$/i.test(tool) ||
      (/^(read|read_file)$/i.test(tool) && /\.(png|jpe?g|webp|gif|avif|bmp)$/i.test(imageViewInfo(item).path))))
}

export function activityKind(item: TimelineItem) {
  if (isReasoning(item)) return null
  return isImageView(item) ? "image" : isCommand(item) ? "command" : "tool"
}

export function activityLabel(items: TimelineItem[], live: boolean) {
  const entries = toolRunEntries(items)
  const commands = entries.filter(isCommand).length
  const images = entries.filter(isImageView).length
  const tools = entries.length - commands - images
  // Never infer execution from elapsed time. Only the tail group may still be
  // live, and its provider must report an outstanding call.
  const active = live && entries.some(item => !activityFailed(item) &&
    (item.status === "running" || item.status === "pending"))
  return [
    tools && (active ? "正在调用 " : "调用了 ") + tools + " 次工具",
    commands && (active ? "正在执行 " : "已运行 ") + commands + " 条命令",
    images && (active ? "正在查看 " : "已查看 ") + images + " 张图像",
  ].filter(Boolean).join(" · ") || (live ? "正在思考" : "查看摘要")
}

// Only pass relative image paths to the existing session-scoped file service.
export function viewedImagePath(root: string, raw: string) {
  if (!root.trim() || !raw.trim() || raw.includes("\0")) return undefined
  const base = root.replaceAll("\\","/").replace(/\/+$/,"") + "/"
  const path = raw.replaceAll("\\","/").replace(/^\.\//,"")
  const inside = base[1] === ":" ? path.toLowerCase().startsWith(base.toLowerCase()) : path.startsWith(base)
  const relative = inside ? path.slice(base.length) : path
  if (relative.includes(":") || relative.split("/").some(part => !part || part === "." || part === "..")) return undefined
  return /\.(png|jpe?g|webp|gif|avif|bmp)$/i.test(relative) ? relative : undefined
}

export function imageViewInfo(item: TimelineItem) {
  const body = item.content
  const input = toolInput(item)
  const path = [body.path, input?.path, input?.file_path].find((v): v is string => typeof v === "string") ?? ""
  const id = typeof body.fileId === "string" && /^[a-zA-Z0-9_-]+$/.test(body.fileId) ? body.fileId : undefined
  return {path, id, name:path.split(/[\\/]/).at(-1) || "图像"}
}

export function activityFailed(item: TimelineItem) {
  return item.status === "failed" || item.content.isError === true || (isCommand(item) && typeof item.content.exitCode === "number" && item.content.exitCode !== 0)
}

function commandLine(value: unknown): string {
  if (typeof value === "string") return value
  return Array.isArray(value) ? value.filter(arg => typeof arg === "string").join(" ") : ""
}

// Only display the command and the reported result. Never dump other tool arguments.
function toolInput(item: TimelineItem) {
  const body = item.content
  let args: unknown = body.input ?? body.arguments
  if (typeof args === "string") {
    try { args = JSON.parse(args) } catch { args = null }
  }
  return args as Record<string, unknown> | null
}

export function commandDetails(item: TimelineItem) {
  const body = item.content
  const input = toolInput(item)
  const line = [body.command, body.cmd, input?.command, input?.cmd].map(commandLine).find(Boolean) || "命令"
  const code = typeof body.exitCode === "number" ? body.exitCode : null
  const states: Record<string, string> = {
    cancelled: "已中止", canceled: "已中止", interrupted: "已中止",
    running: "执行中", waiting_approval: "等待批准", pending: "等待执行",
  }
  const status = states[item.status] ?? (activityFailed(item) ? "执行失败"
    : code === 0 || ["done","completed"].includes(item.status) ? "已完成" : "状态未知")
  const result = [body.output, body.aggregatedOutput, body.outputText, body.stdout, body.result, body.outputPreview].find(t => typeof t === "string" && t.trim())
  const output = [result, body.stderr, body.error].filter((t): t is string => typeof t === "string" && !!t.trim())
  return [line, status + (code === null ? "" : " · 退出码 " + code), ...new Set(output)].join("\n")
}
