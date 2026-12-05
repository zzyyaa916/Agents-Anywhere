import assert from "node:assert/strict"
import test from "node:test"

import { registerSource } from "./helpers/onboarding-source.mjs"

const source = registerSource()
const {
  buildPresetSchedule,
  jobDisplayName,
  nextRunLabel,
  nextRunParts,
  presetForSchedule,
  scheduleLabel,
  scheduleParts,
} = await import("../src/features/scheduled-jobs/model.ts")
source.deregister()

const messages = {
  "schedule.daily": "每天 {time}",
  "schedule.weekly": "每周{weekday} {time}",
  "schedule.weekdays.0": "一",
  "schedule.weekdays.6": "日",
  "schedule.hours": "每 {count} 小时",
  "schedule.minutes": "每 {count} 分钟",
  "schedule.seconds": "每 {count} 秒",
  "schedule.once": "一次性 {date} {time}",
  "next.today": "今天 {time}",
  "next.tomorrow": "明天 {time}",
  "next.date": "{date} {time}",
}

function t(key, values = {}) {
  const template = messages[key] ?? key
  return template.replace(/\{(\w+)\}/g, (_, name) => String(values[name] ?? `{${name}}`))
}

const daily = {
  kind: "daily",
  timezone: "Asia/Shanghai",
  startsAt: "2026-12-05T01:00:00Z",
}
const weekly = {
  kind: "weekly",
  timezone: "Asia/Shanghai",
  startsAt: "2026-12-07T02:00:00Z",
  weekday: 0,
}
const interval = {
  kind: "interval",
  timezone: "Asia/Shanghai",
  startsAt: "2026-12-05T00:00:00Z",
  intervalSeconds: 7200,
}

test("schedule parts render wall-clock times in the job timezone", () => {
  assert.deepEqual(scheduleParts(daily), { kind: "daily", time: "09:00" })
  assert.deepEqual(scheduleParts(weekly), { kind: "weekly", weekday: 0, time: "10:00" })
  assert.deepEqual(scheduleParts(interval), { kind: "interval", unit: "hours", count: 2 })
  assert.equal(
    scheduleParts({ ...interval, intervalSeconds: 90 }).kind,
    "interval",
  )
  assert.deepEqual(scheduleLabel(daily, t), "每天 09:00")
  assert.deepEqual(scheduleLabel(weekly, t), "每周一 10:00")
  assert.deepEqual(scheduleLabel(interval, t), "每 2 小时")
})

test("next run labels switch between today, tomorrow and an explicit date", () => {
  const now = new Date("2026-12-05T00:00:00Z") // 08:00 in Shanghai
  assert.deepEqual(nextRunParts("2026-12-05T01:00:00Z", "Asia/Shanghai", now), {
    day: "today",
    time: "09:00",
  })
  assert.deepEqual(nextRunParts("2026-12-06T01:00:00Z", "Asia/Shanghai", now), {
    day: "tomorrow",
    time: "09:00",
  })
  assert.deepEqual(nextRunParts("2026-12-08T01:00:00Z", "Asia/Shanghai", now), {
    day: "date",
    date: "12-08",
    time: "09:00",
  })
  assert.equal(nextRunParts(null, "Asia/Shanghai", now), null)
  assert.equal(nextRunLabel({ day: "tomorrow", time: "09:00" }, t), "明天 09:00")
})

test("design presets convert to the real schedule shape", () => {
  const now = new Date("2026-12-05T00:00:00Z") // Saturday 08:00 in Shanghai
  const dailyPreset = buildPresetSchedule(
    { key: "daily-0900", kind: "daily", hour: 9, minute: 0 },
    "Asia/Shanghai",
    now,
  )
  assert.equal(dailyPreset.startsAt, "2026-12-05T01:00:00.000Z")
  assert.equal(dailyPreset.kind, "daily")

  const later = new Date("2026-12-05T02:00:00Z") // Saturday 10:00
  const nextDaily = buildPresetSchedule(
    { key: "daily-0900", kind: "daily", hour: 9, minute: 0 },
    "Asia/Shanghai",
    later,
  )
  assert.equal(nextDaily.startsAt, "2026-12-06T01:00:00.000Z")

  const monday = buildPresetSchedule(
    { key: "weekly-mon-1000", kind: "weekly", weekday: 0, hour: 10, minute: 0 },
    "Asia/Shanghai",
    now,
  )
  assert.equal(monday.startsAt, "2026-12-07T02:00:00.000Z")
  assert.equal(monday.weekday, 0)

  const hourly = buildPresetSchedule(
    { key: "interval-1h", kind: "interval", intervalSeconds: 3600 },
    "Asia/Shanghai",
    now,
  )
  assert.equal(hourly.intervalSeconds, 3600)
  assert.equal(hourly.startsAt, now.toISOString())

  assert.equal(presetForSchedule(daily), "daily-0900")
  assert.equal(presetForSchedule(weekly), "weekly-mon-1000")
  assert.equal(presetForSchedule(interval), "interval-2h")
  assert.equal(
    presetForSchedule({ ...daily, startsAt: "2026-12-05T02:15:00Z" }),
    null,
  )
})

test("row name falls back to the instruction without inventing data", () => {
  assert.equal(
    jobDisplayName({ id: "j", name: " 舰队巡检 ", content: "do work", enabled: true, nextRunAt: null, schedule: daily }),
    "舰队巡检",
  )
  assert.equal(
    jobDisplayName({ id: "j", name: "", content: "  first line\nsecond ", enabled: true, nextRunAt: null, schedule: daily }),
    "first line",
  )
})
