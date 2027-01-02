/**
 * Pure helpers for the #/tasks view: schedule summaries, next-run labels and
 * the preset → real schedule conversion used by the create/edit dialog.
 */

export type JobScheduleKind = "once" | "daily" | "weekly" | "interval"

export type JobSchedule = {
  kind: JobScheduleKind
  timezone: string
  startsAt: string
  intervalSeconds?: number | null
  weekday?: number | null
}

export type JobOccurrence = {
  id: string
  state: string
  scheduledAt: string
  sessionId?: string | null
  error?: string | null
}

export type ScheduledJob = {
  selections?: Record<string, string | null>
  id: string
  name?: string | null
  content: string
  enabled: boolean
  nextRunAt: string | null
  schedule: JobSchedule
  occurrences?: JobOccurrence[]
  sessionId?: string | null
  projectId?: string | null
  runtimeId?: string | null
  runtime?: string | null
  connectorId?: string | null
}

export type ScheduleParts =
  | { kind: "daily"; time: string }
  | { kind: "weekly"; weekday: number; time: string }
  | { kind: "interval"; unit: "hours" | "minutes" | "seconds"; count: number }
  | { kind: "once"; date: string; time: string }

export type NextRunParts =
  | { day: "today"; time: string }
  | { day: "tomorrow"; time: string }
  | { day: "date"; date: string; time: string }

type Translate = (key: string, values?: Record<string, string | number>) => string

function pad(value: number): string {
  return String(value).padStart(2, "0")
}

/** Local wall-clock parts of an instant in an IANA timezone. */
export function zonedParts(
  iso: string,
  timezone: string,
): { year: number; month: number; day: number; hour: number; minute: number } | null {
  const date = new Date(iso)
  if (!Number.isFinite(date.getTime())) return null
  try {
    const parts = new Intl.DateTimeFormat("en-US", {
      timeZone: timezone,
      hourCycle: "h23",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    }).formatToParts(date)
    const value = (type: string) => Number(parts.find((part) => part.type === type)?.value ?? NaN)
    const result = {
      year: value("year"),
      month: value("month"),
      day: value("day"),
      hour: value("hour"),
      minute: value("minute"),
    }
    return Object.values(result).every(Number.isFinite) ? result : null
  } catch {
    return null
  }
}

function clock(parts: { hour: number; minute: number }): string {
  return `${pad(parts.hour)}:${pad(parts.minute)}`
}

export function scheduleParts(schedule: JobSchedule): ScheduleParts {
  const local = zonedParts(schedule.startsAt, schedule.timezone)
  const time = local ? clock(local) : "--:--"
  if (schedule.kind === "interval") {
    const seconds = Math.max(1, Math.floor(schedule.intervalSeconds ?? 1))
    if (seconds % 3600 === 0) return { kind: "interval", unit: "hours", count: seconds / 3600 }
    if (seconds % 60 === 0) return { kind: "interval", unit: "minutes", count: seconds / 60 }
    return { kind: "interval", unit: "seconds", count: seconds }
  }
  if (schedule.kind === "weekly") {
    return {
      kind: "weekly",
      weekday: Math.min(6, Math.max(0, schedule.weekday ?? 0)),
      time,
    }
  }
  if (schedule.kind === "once") {
    return {
      kind: "once",
      date: local ? `${local.year}-${pad(local.month)}-${pad(local.day)}` : schedule.startsAt,
      time,
    }
  }
  return { kind: "daily", time }
}

/** Human summary used in rows and the edit dialog. */
export function scheduleLabel(schedule: JobSchedule, t: Translate): string {
  const parts = scheduleParts(schedule)
  switch (parts.kind) {
    case "daily":
      return t("schedule.daily", { time: parts.time })
    case "weekly":
      return t("schedule.weekly", {
        weekday: t(`schedule.weekdays.${parts.weekday}`),
        time: parts.time,
      })
    case "interval":
      return t(`schedule.${parts.unit}`, { count: parts.count })
    case "once":
      return t("schedule.once", { date: parts.date, time: parts.time })
  }
}

/**
 * Next-run label relative to the viewer's day in the job's timezone.
 * Returns null when the server has no next run.
 */
export function nextRunParts(
  iso: string | null | undefined,
  timezone: string,
  now: Date = new Date(),
): NextRunParts | null {
  if (!iso) return null
  const next = zonedParts(iso, timezone)
  const current = zonedParts(now.toISOString(), timezone)
  if (!next || !current) return null
  const time = clock(next)
  const nextKey = Date.UTC(next.year, next.month - 1, next.day)
  const currentKey = Date.UTC(current.year, current.month - 1, current.day)
  const dayDiff = Math.round((nextKey - currentKey) / 86_400_000)
  if (dayDiff === 0) return { day: "today", time }
  if (dayDiff === 1) return { day: "tomorrow", time }
  return { day: "date", date: `${pad(next.month)}-${pad(next.day)}`, time }
}

export function nextRunLabel(parts: NextRunParts | null, t: Translate): string {
  if (!parts) return ""
  if (parts.day === "today") return t("next.today", { time: parts.time })
  if (parts.day === "tomorrow") return t("next.tomorrow", { time: parts.time })
  return t("next.date", { date: parts.date, time: parts.time })
}

export function jobDisplayName(job: ScheduledJob): string {
  const name = job.name?.trim()
  if (name) return name
  const firstLine = job.content.split(/\r?\n/).find((line) => line.trim()) ?? ""
  const text = firstLine.replace(/\s+/g, " ").trim()
  if (!text) return job.id
  return text.length > 48 ? `${text.slice(0, 48)}…` : text
}

export function latestOccurrence(job: ScheduledJob): JobOccurrence | null {
  const rows = [...(job.occurrences ?? [])]
  if (rows.length === 0) return null
  rows.sort((left, right) => Date.parse(right.scheduledAt) - Date.parse(left.scheduledAt))
  return rows[0] ?? null
}

/** Occurrences that deserve a row capsule rather than silent history. */
export function occurrenceNeedsAttention(state: string | null | undefined): boolean {
  return (
    state === "outcome_unknown" ||
    state === "waiting_recovery" ||
    state === "waiting_runtime" ||
    state === "failed"
  )
}

export type SchedulePresetKey =
  | "daily-0900"
  | "daily-2330"
  | "weekly-mon-1000"
  | "interval-2h"
  | "interval-1h"

export type SchedulePreset = {
  key: SchedulePresetKey
  kind: "daily" | "weekly" | "interval"
  hour?: number
  minute?: number
  weekday?: number
  intervalSeconds?: number
}

/** The five frozen-design presets; the dialog never invents other controls. */
export const SCHEDULE_PRESETS: readonly SchedulePreset[] = [
  { key: "daily-0900", kind: "daily", hour: 9, minute: 0 },
  { key: "daily-2330", kind: "daily", hour: 23, minute: 30 },
  { key: "weekly-mon-1000", kind: "weekly", weekday: 0, hour: 10, minute: 0 },
  { key: "interval-2h", kind: "interval", intervalSeconds: 7200 },
  { key: "interval-1h", kind: "interval", intervalSeconds: 3600 },
] as const

export function presetForSchedule(schedule: JobSchedule): SchedulePresetKey | null {
  const parts = scheduleParts(schedule)
  for (const preset of SCHEDULE_PRESETS) {
    if (preset.kind === "interval") {
      if (parts.kind === "interval") {
        const seconds = parts.unit === "hours" ? parts.count * 3600
          : parts.unit === "minutes" ? parts.count * 60
          : parts.count
        if (seconds === preset.intervalSeconds) return preset.key
      }
      continue
    }
    if (preset.kind === "daily" && parts.kind === "daily") {
      if (parts.time === `${pad(preset.hour ?? 0)}:${pad(preset.minute ?? 0)}`) return preset.key
      continue
    }
    if (
      preset.kind === "weekly" &&
      parts.kind === "weekly" &&
      parts.weekday === preset.weekday &&
      parts.time === `${pad(preset.hour ?? 0)}:${pad(preset.minute ?? 0)}`
    ) {
      return preset.key
    }
  }
  return null
}

function timezoneOffsetMs(date: Date, timezone: string): number {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: timezone,
    hourCycle: "h23",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).formatToParts(date)
  const value = (type: string) => Number(parts.find((part) => part.type === type)?.value ?? 0)
  const asUtc = Date.UTC(
    value("year"),
    value("month") - 1,
    value("day"),
    value("hour"),
    value("minute"),
    value("second"),
  )
  return asUtc - date.getTime()
}

function wallTimeToUtc(
  year: number,
  month: number,
  day: number,
  hour: number,
  minute: number,
  timezone: string,
): Date {
  const guess = Date.UTC(year, month - 1, day, hour, minute, 0)
  let utc = guess - timezoneOffsetMs(new Date(guess), timezone)
  // Second pass resolves the offset across a DST boundary.
  utc = guess - timezoneOffsetMs(new Date(utc), timezone)
  return new Date(utc)
}

function addDays(year: number, month: number, day: number, days: number) {
  const date = new Date(Date.UTC(year, month - 1, day))
  date.setUTCDate(date.getUTCDate() + days)
  return {
    year: date.getUTCFullYear(),
    month: date.getUTCMonth() + 1,
    day: date.getUTCDate(),
  }
}

/** Build the real API schedule for a design preset, in the viewer's timezone. */
export function buildPresetSchedule(
  preset: SchedulePreset,
  timezone: string,
  now: Date = new Date(),
): JobSchedule {
  if (preset.kind === "interval") {
    return {
      kind: "interval",
      timezone,
      startsAt: now.toISOString(),
      intervalSeconds: preset.intervalSeconds ?? 3600,
    }
  }
  const current = zonedParts(now.toISOString(), timezone)
  if (!current) {
    return { kind: preset.kind, timezone, startsAt: now.toISOString() }
  }
  const hour = preset.hour ?? 0
  const minute = preset.minute ?? 0
  let date = { year: current.year, month: current.month, day: current.day }
  const nowMinutes = current.hour * 60 + current.minute
  if (preset.kind === "daily") {
    if (nowMinutes >= hour * 60 + minute) date = addDays(date.year, date.month, date.day, 1)
  } else {
    const weekday = (new Date(Date.UTC(date.year, date.month - 1, date.day)).getUTCDay() + 6) % 7
    let delta = ((preset.weekday ?? 0) - weekday + 7) % 7
    if (delta === 0 && nowMinutes >= hour * 60 + minute) delta = 7
    date = addDays(date.year, date.month, date.day, delta)
  }
  const utc = wallTimeToUtc(date.year, date.month, date.day, hour, minute, timezone)
  return {
    kind: preset.kind,
    timezone,
    startsAt: utc.toISOString(),
    ...(preset.kind === "weekly" ? { weekday: preset.weekday ?? 0 } : {}),
  }
}

export function browserTimezone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Shanghai"
  } catch {
    return "Asia/Shanghai"
  }
}

/** Compare a job's target with the current form target. */
export function jobSessionTarget(job: ScheduledJob | null | undefined): boolean {
  return Boolean(job?.sessionId)
}
