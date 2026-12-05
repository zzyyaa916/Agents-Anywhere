// Pure presentation helpers for the 联立/讨论 block. They contain no API calls
// and are covered by node:test so the design rules stay deterministic.

export type SpeakMode = "silent" | "mention_only" | "active"

export type TeamGroupKind = "committee" | "task" | "group"

export type TeamGroupMember = {
  runtime: string
  runtimeId: string
  name?: string | null
}

export type TeamGroupSummaryEntry = {
  key: string
  kind: TeamGroupKind
  id: string
  name: string
  projectName: string
  projectId: string | null
  members: TeamGroupMember[]
  fuse: boolean
  pendingCount: number
  lastMessage: string
  lastActivityAt: string | null
}

export type ConclusionDisagreement = { sender: string; content: string }

export type TeamConclusion = {
  text: string
  consensus: string[]
  disagreements: ConclusionDisagreement[]
}

export const SPEAK_MODES: SpeakMode[] = ["silent", "mention_only", "active"]

export type SkillEntry = {
  name: string
  description?: string | null
  isDefault?: boolean
  useCount?: number | null
}

/** The four most-used installed skills; ties fall back to the real skill name. */
export function commonSkillsByUse<T extends SkillEntry>(skills: readonly T[], limit = 4): T[] {
  return [...skills]
    .sort((left, right) => (right.useCount ?? 0) - (left.useCount ?? 0) || left.name.localeCompare(right.name))
    .slice(0, limit)
}

/** Skill search matches the name and the real description returned by the device. */
export function filterSkills<T extends SkillEntry>(skills: readonly T[], query: string): T[] {
  const needle = query.trim().toLowerCase()
  if (!needle) return [...skills]
  return skills.filter((skill) =>
    skill.name.toLowerCase().includes(needle)
    || (skill.description ?? "").toLowerCase().includes(needle),
  )
}

/** Locate the trailing `/query` token that should open the skill menu. */
export function slashSkillQuery(value: string): { query: string; start: number } | null {
  const match = /(?:^|\s)\/([\w.-]*)$/.exec(value)
  if (!match) return null
  const start = (match.index ?? 0) + match[0].lastIndexOf("/")
  return { query: match[1] ?? "", start }
}

/** Replace the trailing `/query` token with the exact installed skill name. */
export function replaceSlashSkill(value: string, start: number, name: string, end = value.length): string {
  return `${value.slice(0, start)}/${name} ${value.slice(end)}`
}

/**
 * A member's own runtime session. Missing/archived sessions have a precise
 * reason so the avatar menu can disable the action instead of inventing one.
 */
export type MemberSessionLike = { id: string; runtimeId?: string | null; archived?: boolean | null }

export function memberSessionLookup<T extends MemberSessionLike>(
  member: { runtimeId?: string | null },
  sessions: readonly T[],
): { session: T | null; reason: "unknownRuntime" | "missing" | "archived" | null } {
  const runtimeId = member.runtimeId?.trim()
  if (!runtimeId) return { session: null, reason: "unknownRuntime" }
  const live = sessions.find((session) => session.runtimeId === runtimeId && !session.archived)
  if (live) return { session: live, reason: null }
  const archived = sessions.some((session) => session.runtimeId === runtimeId && session.archived)
  return { session: null, reason: archived ? "archived" : "missing" }
}

/** Red list badge: only 熔断/待拍板 decisions, never ordinary queued candidates. */
export function teamGroupNeedsDecision(entry: Pick<TeamGroupSummaryEntry, "fuse" | "pendingCount">): boolean {
  return entry.fuse || entry.pendingCount > 0
}

/** Map the server's legacy activity value to the 3-state speak mode. */
export function activityToSpeakMode(activity: string | null | undefined): SpeakMode {
  if (activity === "silent") return "silent"
  if (activity === "active") return "active"
  return "mention_only"
}

/** Map the 3-state speak mode back to the value the committee API accepts. */
export function speakModeToActivity(mode: SpeakMode): "silent" | "mentioned" | "active" {
  if (mode === "silent") return "silent"
  if (mode === "active") return "active"
  return "mentioned"
}

export function speakModeLabelKey(mode: SpeakMode): string {
  return `members.modes.${mode}.label`
}

export function speakModeDescriptionKey(mode: SpeakMode): string {
  return `members.modes.${mode}.description`
}

/** Resolve a translated label through a next-intl-compatible lookup callback. */
export function speakModeLabel(mode: SpeakMode, translate: (key: string) => string): string {
  return translate(speakModeLabelKey(mode))
}

export function encodeGroupKey(kind: TeamGroupKind, id: string): string {
  const prefix = kind === "committee" ? "c" : kind === "task" ? "t" : "g"
  return `${prefix}:${id}`
}

export function decodeGroupKey(key: string): { kind: TeamGroupKind; id: string } | null {
  const match = /^(c|t|g):(.+)$/.exec(key)
  if (!match) return null
  return { kind: match[1] === "c" ? "committee" : match[1] === "t" ? "task" : "group", id: match[2]! }
}

/** Local clock time for a bubble; empty when the server sent no real time. */
export function formatClockTime(iso: string | null | undefined, locale?: string): string {
  if (!iso) return ""
  const timestamp = Date.parse(iso)
  if (!Number.isFinite(timestamp)) return ""
  return new Intl.DateTimeFormat(locale, { hour: "2-digit", minute: "2-digit", hour12: false }).format(timestamp)
}

/** Newest real message timestamp, falling back to the committee's own clock. */
export function committeeActivityAt(committee: {
  createdAt?: string | null
  lastActivityAt?: string | null
  messages?: { createdAt?: string | null }[]
}): string | null {
  const stamps = [
    committee.lastActivityAt,
    ...(committee.messages ?? []).map((message) => message.createdAt),
    committee.createdAt,
  ].filter((value): value is string => typeof value === "string" && value.length > 0)
  if (stamps.length === 0) return null
  return stamps.reduce((latest, value) => (Date.parse(value) > Date.parse(latest) ? value : latest))
}

export function groupSortAt(entry: Pick<TeamGroupSummaryEntry, "lastActivityAt">): number {
  const value = entry.lastActivityAt ? Date.parse(entry.lastActivityAt) : NaN
  return Number.isFinite(value) ? value : 0
}

/**
 * 熔断/待拍板的组永远置顶；其余按最后活动时间倒序。没有服务端时间的记录
 * （当前委员会 payload 没有时间字段）排在最后，绝不猜一个时间。
 */
export function sortTeamGroups(entries: TeamGroupSummaryEntry[]): TeamGroupSummaryEntry[] {
  return [...entries].sort((left, right) => {
    const priority = (row: TeamGroupSummaryEntry) => row.fuse ? 2 : row.pendingCount > 0 ? 1 : 0
    const leftPending = priority(left)
    const rightPending = priority(right)
    if (leftPending !== rightPending) return rightPending - leftPending
    const timeDiff = groupSortAt(right) - groupSortAt(left)
    if (timeDiff !== 0) return timeDiff
    return left.name.localeCompare(right.name) || left.key.localeCompare(right.key)
  })
}

export type RelativeTimeParts =
  | { unit: "justNow" }
  | { unit: "minutes" | "hours" | "days"; count: number }

/** Relative time parts for next-intl; null when the server sent no timestamp. */
export function relativeTimeParts(iso: string | null | undefined, now = Date.now()): RelativeTimeParts | null {
  if (!iso) return null
  const timestamp = Date.parse(iso)
  if (!Number.isFinite(timestamp)) return null
  const diff = Math.max(0, now - timestamp)
  if (diff < 60_000) return { unit: "justNow" }
  if (diff < 3_600_000) return { unit: "minutes", count: Math.floor(diff / 60_000) }
  if (diff < 86_400_000) return { unit: "hours", count: Math.floor(diff / 3_600_000) }
  return { unit: "days", count: Math.floor(diff / 86_400_000) }
}

export function relativeTimeText(
  parts: RelativeTimeParts | null,
  translate: (key: string, values?: Record<string, string | number>) => string,
): string {
  if (!parts) return ""
  if (parts.unit === "justNow") return translate("time.justNow")
  return translate(`time.${parts.unit}`, { count: parts.count })
}

export function parseDiffStat(stat: string | null | undefined): {
  files: number
  additions: number
  deletions: number
} {
  const text = (stat ?? "").trim()
  if (!text) return { files: 0, additions: 0, deletions: 0 }
  const summary = text.split(/\r?\n/).reverse().find((line) => /changed|insertion|deletion/.test(line))
  const source = summary ?? ""
  const files = Number(/(\d+)\s+files?\s+changed/.exec(source)?.[1] ?? 0)
  const additions = Number(/(\d+)\s+insertions?\(\+\)/.exec(source)?.[1] ?? 0)
  const deletions = Number(/(\d+)\s+deletions?\(-\)/.exec(source)?.[1] ?? 0)
  return {
    files: Number.isFinite(files) ? files : 0,
    additions: Number.isFinite(additions) ? additions : 0,
    deletions: Number.isFinite(deletions) ? deletions : 0,
  }
}

export function extractConclusion(committee: {
  summary?: { text?: string; consensus?: string[]; disagreements?: { sender: string; content: string }[] } | null
}): TeamConclusion | null {
  const summary = committee.summary
  if (!summary) return null
  const text = typeof summary.text === "string" ? summary.text.trim() : ""
  const consensus = Array.isArray(summary.consensus)
    ? summary.consensus.filter((item): item is string => typeof item === "string" && item.trim().length > 0)
    : []
  const disagreements = Array.isArray(summary.disagreements)
    ? summary.disagreements.filter((item): item is ConclusionDisagreement =>
        Boolean(item && typeof item.sender === "string" && typeof item.content === "string"),
      )
    : []
  if (!text && consensus.length === 0 && disagreements.length === 0) return null
  return { text, consensus, disagreements }
}

export type MessageToken =
  | { type: "text"; value: string }
  | { type: "mention"; value: string }
  | { type: "skill"; value: string }

/**
 * Split a committee message into text / @mention / /skill tokens for the
 * WhatsApp-like feed. Mentions match the real member names and runtime ids.
 */
export function tokenizeCommitteeMessage(content: string, members: TeamGroupMember[]): MessageToken[] {
  const mentions = new Set<string>()
  for (const member of members) {
    if (member.name) mentions.add(member.name)
    mentions.add(member.runtimeId)
  }
  const escaped = [...mentions]
    .filter(Boolean)
    .sort((left, right) => right.length - left.length)
    .map((value) => value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
  const mentionPattern = escaped.length > 0 ? `@(?:${escaped.join("|")})(?![\\w.-])` : ""
  // A skill is a leading/mid-sentence slash word; absolute file paths like
  // /tmp/a.ts keep their slash segments as plain text.
  const skillPattern = "(?<![\\w/])/([\\w.-]+)(?![\\w/])"
  const pattern = [mentionPattern, skillPattern].filter(Boolean).join("|")
  if (!pattern) return [{ type: "text", value: content }]
  const matcher = new RegExp(pattern, "g")
  const tokens: MessageToken[] = []
  let cursor = 0
  for (const match of content.matchAll(matcher)) {
    const index = match.index ?? 0
    if (index > cursor) tokens.push({ type: "text", value: content.slice(cursor, index) })
    if (match[0]?.startsWith("@")) tokens.push({ type: "mention", value: match[0] })
    else tokens.push({ type: "skill", value: match[0] })
    cursor = index + match[0].length
  }
  if (cursor < content.length) tokens.push({ type: "text", value: content.slice(cursor) })
  return tokens.length > 0 ? tokens : [{ type: "text", value: content }]
}

export function stripSkillPrefix(content: string, skills: string[] | undefined): string {
  if (!skills || skills.length === 0) return content
  const prefix = `按 ${skills.map((skill) => `/${skill}`).join("、")} 处理：`
  return content.startsWith(prefix) ? content.slice(prefix.length).replace(/^\s+/, "") : content
}

export function memberDisplayName(member: TeamGroupMember): string {
  return member.name?.trim() || member.runtimeId || member.runtime
}

/** Presentational fallback for the known runtime types; real names always win. */
export function runtimeDisplayName(runtimeId: string, runtime?: string | null): string {
  const type = `${runtimeId} ${runtime ?? ""}`.toLowerCase().replace(/[\s_-]/g, "")
  if (type.includes("claude")) return "Claude Code"
  if (type.includes("codex")) return "Codex"
  if (type.includes("deepseek") || type.includes("dsh")) return "DeepSeek Harness"
  if (type.startsWith("pi")) return "Pi"
  return runtimeId || runtime || "AI"
}

export function committeeSubtitle(
  projectName: string,
  members: {
    runtime: string
    runtimeId: string
    name?: string | null
    model?: string | null
    effort?: string | null
    activity?: string | null
    speakMode?: SpeakMode | null
  }[],
  translate: (key: string, values?: Record<string, string | number>) => string,
): string {
  const memberText = members.map((member) => {
    const name = memberDisplayName(member)
    const model = member.model?.trim() || translate("header.defaultModel")
    const effort = member.effort?.trim() || translate("header.defaultEffort")
    const mode = member.speakMode ?? activityToSpeakMode(member.activity)
    const suffix = mode === "active" ? "" : `（${speakModeLabel(mode, translate)}）`
    return `${name} ${model}·${effort}${suffix}`
  }).join("、")
  return `${projectName} · ${memberText}`
}

/** Roles follow the frozen design's slot order. */
export function candidateRole(index: number, translate: (key: string) => string): string {
  const key = index === 0 ? "work.roles.writer" : index === 1 ? "work.roles.control" : "work.roles.reviewer"
  return translate(key)
}

export function candidateStatusKey(phase: string, status?: string | null): string {
  if (phase === "pending") return "work.status.pending"
  if (phase === "dispatching") return "work.status.dispatching"
  if (phase === "unknown") return "work.status.unknown"
  if (phase === "discarded") return "work.status.discarded"
  if (status === "running" || status === "waiting" || status === "waiting_approval") return "work.status.running"
  if (status === "limited") return "work.status.limited"
  if (status === "error") return "work.status.error"
  if (status === "idle") return "work.status.idle"
  return "work.status.unknown"
}

export type CandidateTestStatus = "passed" | "failed" | "not_run"

/**
 * Human label for a candidate's real test record. A missing record is an
 * explicit 未跑, never a fabricated pass and never an em dash.
 */
export function candidateTestsText(
  tests: { status?: CandidateTestStatus | string | null; counts?: Record<string, number> } | null | undefined,
  translate: (key: string, values?: Record<string, string | number>) => string,
): string {
  const status = tests?.status
  const counts = tests?.counts ?? {}
  const suffix = [
    typeof counts.passed === "number" ? translate("work.testsPassedCount", { count: counts.passed }) : "",
    typeof counts.failed === "number" ? translate("work.testsFailedCount", { count: counts.failed }) : "",
  ].filter(Boolean).join(" · ")
  if (status === "passed") return suffix ? `${translate("work.testsPassed")} · ${suffix}` : translate("work.testsPassed")
  if (status === "failed") return suffix ? `${translate("work.testsFailed")} · ${suffix}` : translate("work.testsFailed")
  return translate("work.testsNotRun")
}
